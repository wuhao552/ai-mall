"""统一的模型调用外观。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage

from commerce_agent.core.llm.base import (
    LLMConfigurationError,
    LLMError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)


def classify_llm_error(exc: Exception) -> LLMError:
    """将供应商 SDK 异常映射为稳定的领域错误，不把上游原文交给调用方。"""

    if isinstance(exc, LLMError):
        return exc

    name = type(exc).__name__.lower()
    status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        raw_status = getattr(exc, "status", None)
        status = raw_status if isinstance(raw_status, int) else None

    if isinstance(exc, TimeoutError) or "timeout" in name or status == 408:
        return LLMTimeoutError()
    if status == 429 or "ratelimit" in name or "rate_limit" in name:
        return LLMRateLimitError()
    if status in (401, 403):
        return LLMConfigurationError("模型服务认证失败，请检查 LLM_API_KEY 与 LLM_BASE_URL。")
    if status is not None and 400 <= status < 500:
        return LLMInvalidRequestError()
    if status is not None and status >= 500:
        return LLMUnavailableError()
    if "connection" in name or "unavailable" in name or "overloaded" in name:
        return LLMUnavailableError()
    return LLMError()


class LLMService:
    """对 LangChain `BaseChatModel` 的薄封装，供 Agent 运行时复用。"""

    def __init__(self, model: BaseChatModel, *, provider: str, model_name: str) -> None:
        self._model = model
        self.provider = provider
        self.model_name = model_name

    async def ainvoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        try:
            return await self._model.ainvoke(list(messages), **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc

    async def astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        try:
            async for chunk in self._model.astream(list(messages), **kwargs):
                yield chunk
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> Any:
        try:
            return self._model.bind_tools(tools, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        try:
            return self._model.with_structured_output(schema, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc
