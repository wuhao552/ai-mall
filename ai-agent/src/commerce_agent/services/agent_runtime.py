"""共享会话运行时：模型工具循环、SSE 事件、持久化与护栏接入。

导购与商家 Agent 复用同一套运行时；每个回合的当前主体只来自会话绑定。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel

from commerce_agent.agents.registry import build_agent_definitions
from commerce_agent.clients import ActorLike, BackendClient, BackendError, BackendUnavailable
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import (
    GuardrailError,
    UntrustedBlock,
    validate_sse_event,
    validate_tool_arguments,
    validate_tool_output,
)
from commerce_agent.core.llm import (
    LLMConfigurationError,
    LLMError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMService,
    LLMTimeoutError,
    LLMUnavailableError,
)
from commerce_agent.core.llm.service import classify_llm_error
from commerce_agent.core.logging import get_request_id
from commerce_agent.db.models import Conversation, Message
from commerce_agent.memory.service import MemoryService
from commerce_agent.schemas.ui import UI_PAYLOAD_MODELS
from commerce_agent.services.agent_definition import AgentDefinition
from commerce_agent.services.conversation_store import ConversationStore
from commerce_agent.services.prompting import build_system_prompt
from commerce_agent.services.timefmt import utcnow
from commerce_agent.services.tooling import (
    ToolCallResult,
    ToolContext,
    ToolError,
    actor_scope,
    stable_json,
)

_LOGGER = logging.getLogger("commerce_agent.runtime")


class _ToolLoopLimitError(Exception):
    """模型在允许的步数内没有给出最终回答。"""


class _EmptyReplyError(Exception):
    """模型结束了回合，但没有产生可展示的文本或展示块。"""

    def __init__(self, *, finish_reason: str | None) -> None:
        self.finish_reason = finish_reason
        super().__init__(finish_reason or "")


_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens"})


def _finish_reason_of(chunk: Any) -> str | None:
    """读取供应商/LangChain 归一化后的结束原因，缺失时返回 None。"""

    metadata = getattr(chunk, "response_metadata", None)
    if not isinstance(metadata, Mapping):
        return None
    for key in ("normalized_finish_reason", "finish_reason", "stop_reason"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _is_truncated(finish_reason: str | None) -> bool:
    return finish_reason in _TRUNCATED_FINISH_REASONS


def _has_visible_answer(parts: Sequence[Mapping[str, Any]]) -> bool:
    """空文本或只有 thinking 的回合不能当作成功回复。"""

    for part in parts:
        if part.get("type") == "ui":
            return True
        if part.get("type") == "text" and str(part.get("text") or "").strip():
            return True
    return False


def _content_text(content: Any) -> str:
    """从 LangChain 消息内容中只提取可见文本，忽略 thinking/tool_use 等块。"""

    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for block in content:
            if isinstance(block, str):
                chunks.append(block)
            elif isinstance(block, Mapping) and block.get("type") in {"text", "text_delta"}:
                value = (
                    block.get("text") if isinstance(block.get("text"), str) else block.get("delta")
                )
                if isinstance(value, str):
                    chunks.append(value)
        return "".join(chunks)
    return ""


def _usage_of(message: Any) -> tuple[int, int]:
    metadata = getattr(message, "usage_metadata", None)
    if not isinstance(metadata, Mapping):
        return 0, 0
    try:
        input_tokens = max(0, int(metadata.get("input_tokens") or 0))
        output_tokens = max(0, int(metadata.get("output_tokens") or 0))
    except (TypeError, ValueError):
        return 0, 0
    return input_tokens, output_tokens


def _message_text(message: Message) -> str:
    parts = message.parts if isinstance(message.parts, list) else []
    return "".join(
        str(part.get("text") or "")
        for part in parts
        if isinstance(part, Mapping) and part.get("type") == "text"
    )


def _append_text_part(parts: list[dict[str, Any]], text: str) -> None:
    if not text:
        return
    last = parts[-1] if parts else None
    if isinstance(last, dict) and last.get("type") == "text":
        last["text"] = str(last.get("text") or "") + text
    else:
        parts.append({"type": "text", "text": text})


def _merge_consecutive(messages: list[BaseMessage]) -> list[BaseMessage]:
    merged: list[BaseMessage] = []
    for message in messages:
        previous = merged[-1] if merged else None
        if isinstance(message, HumanMessage) and isinstance(previous, HumanMessage):
            merged[-1] = HumanMessage(content=f"{previous.content}\n\n{message.content}")
        elif isinstance(message, AIMessage) and isinstance(previous, AIMessage):
            merged[-1] = AIMessage(content=f"{previous.content}\n\n{message.content}")
        else:
            merged.append(message)
    return merged


def _history_messages(history: Sequence[Message]) -> list[BaseMessage]:
    converted: list[BaseMessage] = []
    for message in history:
        parts = message.parts if isinstance(message.parts, list) else []
        text = "".join(
            str(part.get("text") or "")
            for part in parts
            if isinstance(part, Mapping) and part.get("type") == "text"
        )
        if message.role == "user":
            if text.strip():
                converted.append(HumanMessage(content=text))
            continue
        ui_types = [
            str(part.get("blockType"))
            for part in parts
            if isinstance(part, Mapping)
            and part.get("type") == "ui"
            and isinstance(part.get("blockType"), str)
        ]
        content = text
        if ui_types:
            note = f"[已向用户展示界面块：{', '.join(ui_types)}]"
            content = f"{content}\n{note}" if content else note
        if content.strip():
            converted.append(AIMessage(content=content))
    return _merge_consecutive(converted)


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", by_alias=True)
    return value


class AgentRuntime:
    def __init__(
        self,
        *,
        llm: LLMService,
        backend: BackendClient,
        settings: Settings,
        agents: Mapping[str, AgentDefinition] | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._llm = llm
        self._backend = backend
        self._settings = settings
        self._agents = dict(agents) if agents is not None else build_agent_definitions()
        self._clock = clock
        self._allowed_origins = (settings.frontend_origin,)

    def agent_for(self, channel: str) -> AgentDefinition | None:
        return self._agents.get(channel)

    def _sse_event(self, event: str, data: Mapping[str, Any]) -> str:
        validate_sse_event(
            event,
            data,
            allowed_origins=self._allowed_origins,
            ui_payload_models=UI_PAYLOAD_MODELS,
        )
        return (
            f"event: {event}\n"
            f"data: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
        )

    def _sse_error(self, code: str, message: str, retryable: bool) -> str:
        return self._sse_event("error", {"code": code, "message": message, "retryable": retryable})

    async def stream_turn(
        self,
        *,
        actor: ActorLike,
        conversation: Conversation,
        user_message: Message,
        store: ConversationStore,
        memory_service: MemoryService | None = None,
        trace_id: str | None = None,
    ) -> AsyncIterator[str]:
        agent = self._agents.get(conversation.channel)
        if agent is None or agent.role != actor.role:
            yield self._sse_error("SERVICE_UNAVAILABLE", "当前频道的助手尚未启用。", False)
            return

        trace = trace_id or get_request_id() or uuid4().hex
        user_text = _message_text(user_message).strip()
        try:
            now = self._clock()
            memory_blocks: list[UntrustedBlock] = []
            if memory_service is not None and agent.memory_enabled:
                try:
                    facts = await memory_service.context_facts(actor)
                except Exception:  # noqa: BLE001 - 记忆是附加上下文，失败不阻塞主回复
                    _LOGGER.warning("memory_context_failed", extra={"traceId": trace})
                    facts = []
                if facts:
                    memory_blocks.append(
                        UntrustedBlock(
                            source="customer_memory",
                            content=json.dumps(facts, ensure_ascii=False),
                        )
                    )

            system_prompt = build_system_prompt(
                agent.system_prompt,
                now=now,
                channel=agent.channel,
                untrusted_blocks=memory_blocks,
            )
            history = await store.recent_messages(
                conversation.id,
                limit=self._settings.agent_history_limit,
                exclude_message_id=user_message.id,
            )
            model_messages: list[BaseMessage] = [
                SystemMessage(content=system_prompt),
                *_history_messages(history),
                HumanMessage(content=user_text),
            ]
            model_messages = _merge_consecutive(model_messages)

            ctx = ToolContext(
                actor=actor,
                conversation=conversation,
                user_message=user_message,
                backend=self._backend,
                settings=self._settings,
                memory_service=memory_service,
                now=now,
            )
            authorizer = agent.tools.authorizer()
            scope = actor_scope(actor)
            # 只暴露代码注册表中的工具；主体作用域由会话绑定，不能由模型参数切换。
            bound = self._llm.bind_tools(agent.tools.langchain_tools())
            deadline = time.monotonic() + self._settings.agent_turn_timeout_seconds

            parts: list[dict[str, Any]] = []
            tool_trace: list[dict[str, Any]] = []
            total_input_tokens = 0
            total_output_tokens = 0
            finished = False
            turn_finish_reason: str | None = None

            for iteration in range(self._settings.agent_max_tool_iterations):
                full: Any = None
                iteration_finish_reason: str | None = None
                async for chunk in self._stream_model(bound, model_messages, deadline):
                    full = chunk if full is None else full + chunk
                    delta = _content_text(chunk.content)
                    if delta:
                        _append_text_part(parts, delta)
                        yield self._sse_event("text_delta", {"delta": delta})
                    reason = _finish_reason_of(chunk)
                    if reason is not None:
                        iteration_finish_reason = reason
                if full is None:
                    raise LLMUnavailableError("模型没有返回内容，请稍后重试。")
                input_tokens, output_tokens = _usage_of(full)
                total_input_tokens += input_tokens
                total_output_tokens += output_tokens

                raw_tool_calls = list(getattr(full, "tool_calls", None) or [])
                if not raw_tool_calls:
                    finished = True
                    turn_finish_reason = iteration_finish_reason
                    break
                if iteration == self._settings.agent_max_tool_iterations - 1:
                    raise _ToolLoopLimitError()

                final_text = _content_text(full.content)
                tool_calls: list[dict[str, Any]] = []
                for raw_call in raw_tool_calls:
                    call = dict(raw_call) if isinstance(raw_call, Mapping) else {}
                    call["id"] = str(call.get("id") or f"call_{uuid4().hex}")
                    tool_calls.append(call)
                model_messages.append(AIMessage(content=final_text, tool_calls=tool_calls))

                for call in tool_calls:
                    name = str(call.get("name") or "")
                    raw_args = call.get("args")
                    call_id = str(call["id"])
                    if name:
                        yield self._sse_event("tool_call", {"toolName": name, "phase": "started"})
                    result, cached = await self._execute_tool(
                        agent, ctx, authorizer, scope, name, raw_args
                    )
                    if name:
                        yield self._sse_event(
                            "tool_call",
                            {
                                "toolName": name,
                                "phase": "completed" if result.ok else "failed",
                            },
                        )

                    if result.ok and result.outcome is not None:
                        outcome = result.outcome
                        if not cached:
                            for block_type, payload in outcome.ui_blocks:
                                yield self._sse_event(
                                    "ui", {"blockType": block_type, "payload": payload}
                                )
                                parts.append(
                                    {
                                        "type": "ui",
                                        "blockType": block_type,
                                        "payload": payload,
                                    }
                                )
                            if outcome.cart is not None:
                                yield self._sse_event("cart_update", {"cart": outcome.cart})
                            if outcome.change is not None:
                                yield self._sse_event("change_update", {"change": outcome.change})
                        tool_content = json.dumps(
                            {"ok": True, "data": _jsonable(outcome.data)},
                            ensure_ascii=False,
                            default=str,
                        )
                    else:
                        tool_content = json.dumps(
                            {
                                "ok": False,
                                "error": {
                                    "code": result.error_code,
                                    "message": result.error_message,
                                },
                            },
                            ensure_ascii=False,
                        )
                    tool_trace.append(
                        {
                            "toolName": name or "unknown",
                            "status": "completed" if result.ok else "failed",
                            **({"errorCode": result.error_code} if result.error_code else {}),
                        }
                    )
                    model_messages.append(ToolMessage(content=tool_content, tool_call_id=call_id))

            if not finished:
                raise _ToolLoopLimitError()

            if not _has_visible_answer(parts):
                # 思考型模型可能在输出可见回答前就耗尽 max_tokens；此时必须返回
                # error，而不是保存一条空 assistant 消息并发送 turn_complete。
                raise _EmptyReplyError(finish_reason=turn_finish_reason)

            final_finish_reason = "length" if _is_truncated(turn_finish_reason) else "stop"
            created_at = self._clock()
            if created_at <= user_message.created_at:
                created_at = user_message.created_at + timedelta(microseconds=1)
            meta: dict[str, object] = {
                "provider": self._llm.provider,
                "model": self._llm.model_name,
                "finishReason": final_finish_reason,
                "usage": {
                    "inputTokens": total_input_tokens,
                    "outputTokens": total_output_tokens,
                },
                "traceId": trace,
                "tools": tool_trace,
            }
            assistant = await store.add_assistant_message(
                conversation,
                parts=parts,
                meta=meta,
                created_at=created_at,
            )
            await store.commit()

            if memory_service is not None and agent.memory_enabled and user_text:
                try:
                    await memory_service.extract_after_message(actor, user_text, user_message.id)
                    await memory_service.commit()
                except Exception:  # noqa: BLE001 - 提取失败不影响已完成的回复
                    _LOGGER.warning("memory_extraction_failed", extra={"traceId": trace})
                    with suppress(Exception):
                        await memory_service.rollback()

            yield self._sse_event(
                "turn_complete",
                {
                    "messageId": str(assistant.id),
                    "finishReason": final_finish_reason,
                    "usage": {
                        "inputTokens": total_input_tokens,
                        "outputTokens": total_output_tokens,
                    },
                },
            )
            return
        except asyncio.CancelledError:
            raise
        except _ToolLoopLimitError:
            _LOGGER.info("agent_tool_loop_limit", extra={"traceId": trace})
            yield self._sse_error("TOOL_LOOP_LIMIT", "这个问题需要太多步骤，请换个问法再试。", True)
            return
        except _EmptyReplyError as exc:
            truncated = _is_truncated(exc.finish_reason)
            code = "LLM_RESPONSE_TRUNCATED" if truncated else "LLM_EMPTY_RESPONSE"
            message = (
                "回答超出模型输出上限，没有生成可展示的内容。请稍后重试，或把问题拆小一些再问。"
                if truncated
                else "模型没有生成可展示的回答，请稍后重试。"
            )
            _LOGGER.warning(
                "agent_empty_reply",
                extra={
                    "traceId": trace,
                    "finishReason": exc.finish_reason or "unknown",
                    "code": code,
                },
            )
            yield self._sse_error(code, message, True)
            return
        except LLMError as exc:
            code, message, retryable = self._map_llm_error(exc)
            _LOGGER.warning(
                "agent_llm_failed",
                extra={"traceId": trace, "errorCode": exc.code},
            )
            yield self._sse_error(code, message, retryable)
            return
        except Exception as exc:  # noqa: BLE001 - 流内错误转成安全的 error 事件
            _LOGGER.warning(
                "agent_turn_failed",
                extra={"traceId": trace, "errorType": type(exc).__name__},
            )
            yield self._sse_error("INTERNAL_ERROR", "助手没能完成这次回答。", False)
            return

    async def _stream_model(
        self, bound: Any, model_messages: Sequence[BaseMessage], deadline: float
    ) -> AsyncIterator[Any]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LLMTimeoutError()
        try:
            async with asyncio.timeout(remaining):
                async for chunk in bound.astream(model_messages):
                    yield chunk
        except TimeoutError:
            raise LLMTimeoutError() from None
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - 统一映射模型层错误
            raise classify_llm_error(exc) from exc

    async def _execute_tool(
        self,
        agent: AgentDefinition,
        ctx: ToolContext,
        authorizer: Any,
        scope: Any,
        name: str,
        raw_args: Any,
    ) -> tuple[ToolCallResult, bool]:
        if not name:
            return (
                ToolCallResult(
                    error_code="TOOL_NOT_ALLOWED",
                    error_message="模型没有给出有效的工具名。",
                ),
                False,
            )
        try:
            authorizer.require(scope, name, raw_args)
        except GuardrailError as exc:
            return self._tool_error(name, exc.code, "该工具调用未通过安全策略。"), False

        spec = agent.tools.get(name)
        if spec is None:
            return self._tool_error(
                name, "TOOL_NOT_ALLOWED", "该工具不在当前助手的权限清单中。"
            ), False

        try:
            parsed = validate_tool_arguments(name, raw_args, spec.args_model)
        except GuardrailError as exc:
            return self._tool_error(name, exc.code, "工具参数不符合要求。"), False

        cache_key = f"{name}:{stable_json(parsed.model_dump(mode='json'))}" if spec.mutating else ""
        if spec.mutating and cache_key in ctx.write_cache:
            return ctx.write_cache[cache_key], True

        result: ToolCallResult
        try:
            outcome = await asyncio.wait_for(
                spec.handler(ctx, parsed),
                timeout=self._settings.agent_tool_timeout_seconds,
            )
            if spec.output_model is not None:
                outcome.data = validate_tool_output(name, outcome.data, spec.output_model)
            result = ToolCallResult(outcome=outcome)
        except ToolError as exc:
            result = ToolCallResult(error_code=exc.code, error_message=exc.message)
        except GuardrailError as exc:
            result = ToolCallResult(
                error_code=exc.code,
                error_message="工具参数或结果没有通过安全校验。",
            )
        except BackendUnavailable:
            result = ToolCallResult(
                error_code="SERVICE_UNAVAILABLE",
                error_message="后端服务暂时不可用，请稍后重试。",
            )
        except BackendError as exc:
            code, message = self._map_backend_error(exc)
            result = ToolCallResult(error_code=code, error_message=message)
        except TimeoutError:
            result = ToolCallResult(
                error_code="TOOL_TIMEOUT",
                error_message="工具执行超时，请稍后重试。",
            )
        except Exception as exc:  # noqa: BLE001 - 工具失败不终止回合
            _LOGGER.warning(
                "tool_execution_failed",
                extra={
                    "traceId": get_request_id(),
                    "toolName": name,
                    "errorType": type(exc).__name__,
                },
            )
            result = ToolCallResult(
                error_code="TOOL_FAILED",
                error_message="工具执行失败，请稍后重试或先重新读取最新数据。",
            )

        if not result.ok:
            _LOGGER.info(
                "tool_call_failed",
                extra={
                    "traceId": get_request_id(),
                    "toolName": name,
                    "errorCode": result.error_code,
                },
            )
        if spec.mutating:
            ctx.write_cache[cache_key] = result
        return result, False

    @staticmethod
    def _tool_error(name: str, code: str, message: str) -> ToolCallResult:
        _LOGGER.info(
            "tool_call_failed",
            extra={"traceId": get_request_id(), "toolName": name, "errorCode": code},
        )
        return ToolCallResult(error_code=code, error_message=message)

    @staticmethod
    def _map_llm_error(exc: LLMError) -> tuple[str, str, bool]:
        if isinstance(exc, LLMRateLimitError):
            return "RATE_LIMITED", "提问太频繁了，请稍等片刻再试。", True
        if isinstance(exc, (LLMConfigurationError, LLMInvalidRequestError)):
            return "SERVICE_UNAVAILABLE", "助手暂时不可用，请稍后重试。", False
        retryable = bool(getattr(exc, "retryable", False))
        return "SERVICE_UNAVAILABLE", "助手暂时不可用，请稍后重试。", retryable

    @staticmethod
    def _map_backend_error(exc: BackendError) -> tuple[str, str]:
        messages = {
            "NOT_FOUND": "没有找到对应的数据，可能已下架或不属于当前店铺。",
            "CONFLICT": "当前状态不允许这项操作，没有生效。",
            "STALE_TARGET_VERSION": "目标数据已经变化，请重新读取最新版本后再提交。",
            "IDEMPOTENCY_CONFLICT": "请求与已有记录冲突，没有重复执行。",
            "VALIDATION_FAILED": "后端校验未通过，请检查提交的字段和取值。",
            "FORBIDDEN": "当前身份无权执行这项操作。",
            "UNAUTHENTICATED": "身份校验失败，无法执行这项操作。",
        }
        if exc.code in messages:
            return exc.code, messages[exc.code]
        return "UPSTREAM_ERROR", "后端服务返回了错误，请稍后重试。"
