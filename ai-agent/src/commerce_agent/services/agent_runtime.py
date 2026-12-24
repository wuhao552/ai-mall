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
        """校验事件及数据后，按 SSE 协议格式化成 ``event: ...\\ndata: ...\\n\\n``。"""
        # 所有事件（包括错误事件）都经过这里统一校验：事件类型、数据字段、UI payload 等。
        # allowed_origins 限制展示链接来源，UI_PAYLOAD_MODELS 校验各类 UI 块的数据结构。
        validate_sse_event(
            event,
            data,
            allowed_origins=self._allowed_origins,
            ui_payload_models=UI_PAYLOAD_MODELS,
        )
        # 尾部两个换行是 SSE 消息边界；separators 去掉 JSON 多余空格以减小传输体积。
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
        """执行一轮模型—工具循环，并以 SSE 字符串流的形式返回事件。

        整体顺序：
        1. 根据会话频道选择已注册的 Agent，并校验角色；
        2. 读取历史消息与可用记忆，组装发给模型的消息列表；
        3. 绑定当前 Agent 允许的工具，反复执行“模型生成 -> 工具执行 -> 结果回传”；
        4. 将最终回复写入会话存储，发送 turn_complete；失败则发送稳定的 error 事件。

        安全边界：actor 由调用方会话上下文传入，工具执行时复用该主体，模型不能指定其他客户或商家。
        """
        # 1. 会话频道决定使用导购 Agent 还是商家 Agent；角色不一致时拒绝进入运行时。
        agent = self._agents.get(conversation.channel)
        if agent is None or agent.role != actor.role:
            yield self._sse_error("SERVICE_UNAVAILABLE", "当前频道的助手尚未启用。", False)
            return

        trace = trace_id or get_request_id() or uuid4().hex
        user_text = _message_text(user_message).strip()
        try:
            now = self._clock()
            # 2. 读取记忆作为附加背景。记忆属于不可信数据，必须放入 UntrustedBlock 隔离。
            # 读取失败时降级为“不使用记忆”，不能让附加功能阻塞主对话。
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
            # 历史窗口只取最近 N 条，并排除刚写入的当前用户消息，避免当前问题重复出现两次。
            history = await store.recent_messages(
                conversation.id,
                limit=self._settings.agent_history_limit,
                exclude_message_id=user_message.id,
            )
            # 发给模型的顺序：系统规则 -> 历史对话 -> 当前用户问题。
            model_messages: list[BaseMessage] = [
                SystemMessage(content=system_prompt),
                *_history_messages(history),
                HumanMessage(content=user_text),
            ]
            model_messages = _merge_consecutive(model_messages)

            # 3. ToolContext 保存本次回合共享的数据：当前主体、会话、后端客户端、设置等。
            # 工具函数只能使用这里准备好的 ctx，不接受模型传入 customer_id/merchant_id 来切换主体。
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
            # deadline 是整个回合共享的模型调用总截止时间，避免多次模型调用无限延长回合。
            deadline = time.monotonic() + self._settings.agent_turn_timeout_seconds

            # parts 保存最终需要落库的文本和 UI 块；tool_trace 只记录工具名与状态，不记录敏感参数。
            parts: list[dict[str, Any]] = []
            tool_trace: list[dict[str, Any]] = []
            total_input_tokens = 0
            total_output_tokens = 0
            finished = False
            turn_finish_reason: str | None = None

            # 4. 模型—工具循环：每次迭代都是一次模型请求，但给模型的消息会包含上一轮工具结果。
            for iteration in range(self._settings.agent_max_tool_iterations):
                full: Any = None
                iteration_finish_reason: str | None = None
                async for chunk in self._stream_model(bound, model_messages, deadline):
                    # full 把流式分片合并成完整 AIMessage，用于读取 tool_calls 和 token 用量。
                    # 同时把可见文字增量实时发给浏览器，不必等整段回答生成完。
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

                # 模型没有提出工具调用，说明本轮已进入最终文本回答，可以结束工具循环。
                raw_tool_calls = list(getattr(full, "tool_calls", None) or [])
                if not raw_tool_calls:
                    finished = True
                    turn_finish_reason = iteration_finish_reason
                    break
                # 到达允许的最大步数仍有工具请求时，明确报错，不伪造“已经完成”。
                if iteration == self._settings.agent_max_tool_iterations - 1:
                    raise _ToolLoopLimitError()

                # 先把模型的工具请求原样放入模型消息，随后用相同 tool_call_id 回填工具结果。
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
                    # SSE 工具进度只暴露名称和阶段，不向前端发送原始参数或内部结果。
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
                        # cached=True 表示本次是重复写请求，复用上次结果，不再重复推送 UI 副作用。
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
                        # 成功时把工具数据交给模型；模型只负责解释，具体数据以工具结果为准。
                        tool_content = json.dumps(
                            {"ok": True, "data": _jsonable(outcome.data)},
                            ensure_ascii=False,
                            default=str,
                        )
                    else:
                        # 工具失败也会转成结构化结果交给模型，让模型说明失败或改查其他数据。
                        # 这样一次加购失败不会直接终止整段对话，同时绝不把失败伪装成成功。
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
                    # tool_call_id 必须和上面的 AI 工具请求对应，LangChain 才能正确配对下一轮输入。
                    model_messages.append(ToolMessage(content=tool_content, tool_call_id=call_id))
                # 循环自然进入下一轮：模型读取 ToolMessage 后决定继续调工具还是给出最终回答。

            if not finished:
                raise _ToolLoopLimitError()

            # 5. 回合收尾：只有存在可见文本或 UI 块，才允许保存为正常 assistant 消息。
            if not _has_visible_answer(parts):
                # 思考型模型可能在输出可见回答前就耗尽 max_tokens；此时必须返回
                # error，而不是保存一条空 assistant 消息并发送 turn_complete。
                raise _EmptyReplyError(finish_reason=turn_finish_reason)

            final_finish_reason = "length" if _is_truncated(turn_finish_reason) else "stop"
            # 确保回复时间严格晚于当前用户消息，避免时钟精度导致历史排序颠倒。
            created_at = self._clock()
            if created_at <= user_message.created_at:
                created_at = user_message.created_at + timedelta(microseconds=1)
            # meta 只保存模型、用量、traceId 和工具名/状态摘要，便于排障且不写入原始工具参数。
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

            # 助手回复提交后，再做白名单记忆抽取。抽取失败只回滚记忆事务，不影响已回复内容。
            if memory_service is not None and agent.memory_enabled and user_text:
                try:
                    await memory_service.extract_after_message(actor, user_text, user_message.id)
                    await memory_service.commit()
                except Exception:  # noqa: BLE001 - 提取失败不影响已完成的回复
                    _LOGGER.warning("memory_extraction_failed", extra={"traceId": trace})
                    with suppress(Exception):
                        await memory_service.rollback()

            # turn_complete 放在持久化成功之后发送；前端收到它时可认为消息已经保存。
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
            # 客户端断开或任务被取消时保留取消语义，不转换成普通业务错误。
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
            # 上游供应商异常经过映射后变成稳定错误码，不向前端泄露供应商原始响应。
            code, message, retryable = self._map_llm_error(exc)
            _LOGGER.warning(
                "agent_llm_failed",
                extra={"traceId": trace, "errorCode": exc.code},
            )
            yield self._sse_error(code, message, retryable)
            return
        except Exception as exc:  # noqa: BLE001 - 流内错误转成安全的 error 事件
            # 未预期错误只记录异常类型和 traceId，不记录提示词、工具参数或堆栈到用户响应。
            _LOGGER.warning(
                "agent_turn_failed",
                extra={"traceId": trace, "errorType": type(exc).__name__},
            )
            yield self._sse_error("INTERNAL_ERROR", "助手没能完成这次回答。", False)
            return

    async def _stream_model(
        self, bound: Any, model_messages: Sequence[BaseMessage], deadline: float
    ) -> AsyncIterator[Any]:
        """在剩余回合时间内流式调用模型，并统一映射供应商错误。"""
        # remaining 随多次模型调用持续缩短，确保整个回合不会反复重置超时时间。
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
            # 已经是运行时/模型层定义的稳定错误，直接保留类型向上传递。
            raise
        except Exception as exc:  # noqa: BLE001 - 统一映射模型层错误
            # 第三方 SDK 的异常统一交给 classify_llm_error 分类。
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
        """校验并执行一次工具调用。

        返回值是 ``(执行结果, 是否命中缓存)``。权限、参数或业务执行失败都转换为
        ``ToolCallResult``，由上层交给模型处理，避免一次失败直接打断整个 SSE 回合。
        """
        # 1. 空工具名直接拒绝。
        if not name:
            return (
                ToolCallResult(
                    error_code="TOOL_NOT_ALLOWED",
                    error_message="模型没有给出有效的工具名。",
                ),
                False,
            )
        try:
            # 2. 授权检查：结合当前主体作用域和工具调用参数执行安全策略。
            authorizer.require(scope, name, raw_args)
        except GuardrailError as exc:
            return self._tool_error(name, exc.code, "该工具调用未通过安全策略。"), False

        # 3. 从当前 Agent 的工具注册表取定义；即使模型编造了一个工具名，也不会执行任意代码。
        spec = agent.tools.get(name)
        if spec is None:
            return self._tool_error(
                name, "TOOL_NOT_ALLOWED", "该工具不在当前助手的权限清单中。"
            ), False

        try:
            # 4. 使用工具自己的 args_model 做 schema 校验，模型参数在这里变成强类型对象。
            parsed = validate_tool_arguments(name, raw_args, spec.args_model)
        except GuardrailError as exc:
            return self._tool_error(name, exc.code, "工具参数不符合要求。"), False

        # 5. 只对写工具（mutating=True）做回合内去重。
        # 缓存键由“工具名 + 规范化参数”组成；同参数写请求再次出现时直接复用上次结果。
        # 失败结果也会缓存：网络超时等情况可能已经触发过写动作，不盲目重放更安全。
        cache_key = f"{name}:{stable_json(parsed.model_dump(mode='json'))}" if spec.mutating else ""
        if spec.mutating and cache_key in ctx.write_cache:
            return ctx.write_cache[cache_key], True

        result: ToolCallResult
        try:
            # ########################################################################
            # AI 商品查询工具的实际执行落点：在这里真正调用工具 handler
            # 商品工具位置：agents/shopping/tools.py 中的 search_products / get_product
            # 调用来源：spec.handler 来自 agent.tools 注册表；此调用点通用执行所有已注册工具
            # 传入内容：parsed 为已校验的参数，ctx 提供当前主体和 Java BackendClient
            # ########################################################################
            # 单次工具调用有独立超时，避免一个工具永久占住整个回合。
            outcome = await asyncio.wait_for(
                spec.handler(ctx, parsed),
                timeout=self._settings.agent_tool_timeout_seconds,
            )
            # 工具返回给模型前先校验 output_model，保证结构符合约定。
            if spec.output_model is not None:
                outcome.data = validate_tool_output(name, outcome.data, spec.output_model)
            result = ToolCallResult(outcome=outcome)
        except ToolError as exc:
            # 工具主动抛出的业务错误（例如 TARGET_NOT_READ）保留原始错误码供模型理解。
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
            # Java 返回的业务错误统一映射为面向用户/模型的稳定中文说明。
            code, message = self._map_backend_error(exc)
            result = ToolCallResult(error_code=code, error_message=message)
        except TimeoutError:
            result = ToolCallResult(
                error_code="TOOL_TIMEOUT",
                error_message="工具执行超时，请稍后重试。",
            )
        except Exception as exc:  # noqa: BLE001 - 工具失败不终止回合
            # 未预期异常只在服务端日志记录异常类型，详细原因不返回给模型或用户。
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

        # 失败摘要用于服务端排查；日志字段不含工具原始参数。
        if not result.ok:
            _LOGGER.info(
                "tool_call_failed",
                extra={
                    "traceId": get_request_id(),
                    "toolName": name,
                    "errorCode": result.error_code,
                },
            )
        # 写入缓存发生在回合内存中，不额外持久化到数据库；新回合会重新创建 ToolContext。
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
