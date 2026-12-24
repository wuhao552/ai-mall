"""统一的模型调用外观。"""

from __future__ import annotations

import logging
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

_LOGGER = logging.getLogger("commerce_agent.llm")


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


def _log_fallback(primary_label: str, fallback_label: str, error: LLMError) -> None:
    # 只记录供应商、模型名与稳定错误码，不记录提示词、请求体或密钥。
    _LOGGER.warning(
        "llm_fallback_used",
        extra={
            "primaryProvider": primary_label,
            "fallbackProvider": fallback_label,
            "errorCode": error.code,
        },
    )


async def _ainvoke_with_fallback(
    primary: Any,
    fallback: Any | None,
    *,
    primary_label: str,
    fallback_label: str | None,
    messages: Sequence[BaseMessage],
    kwargs: dict[str, Any],
) -> Any:
    payload = list(messages)
    try:
        return await primary.ainvoke(payload, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一映射供应商异常
        mapped = classify_llm_error(exc)
        if fallback is None or fallback_label is None:
            raise mapped from exc
        _log_fallback(primary_label, fallback_label, mapped)
    try:
        return await fallback.ainvoke(payload, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一映射供应商异常
        raise classify_llm_error(exc) from exc


async def _astream_with_fallback(
    primary: Any,
    fallback: Any | None,
    *,
    primary_label: str,
    fallback_label: str | None,
    messages: Sequence[BaseMessage],
    kwargs: dict[str, Any],
) -> AsyncIterator[Any]:
    payload = list(messages)
    emitted = False
    try:
        async for chunk in primary.astream(payload, **kwargs):
            emitted = True
            yield chunk
        return
    except Exception as exc:  # noqa: BLE001 - 统一映射供应商异常
        mapped = classify_llm_error(exc)
        # 已经向客户端输出过分片后不再切换，避免把两段回答拼在一起。
        if fallback is None or fallback_label is None or emitted:
            raise mapped from exc
        _log_fallback(primary_label, fallback_label, mapped)
    try:
        async for chunk in fallback.astream(payload, **kwargs):
            yield chunk
    except Exception as exc:  # noqa: BLE001 - 统一映射供应商异常
        raise classify_llm_error(exc) from exc


class _FallbackRunnable:
    """对模型绑定结果（工具绑定/结构化输出）套一层主备切换。"""

    def __init__(
        self,
        primary: Any,
        fallback: Any,
        *,
        primary_label: str,
        fallback_label: str,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._primary_label = primary_label
        self._fallback_label = fallback_label

    async def ainvoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Any:
        return await _ainvoke_with_fallback(
            self._primary,
            self._fallback,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
            messages=messages,
            kwargs=kwargs,
        )

    async def astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[Any]:
        async for chunk in _astream_with_fallback(
            self._primary,
            self._fallback,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
            messages=messages,
            kwargs=kwargs,
        ):
            yield chunk


class LLMService:
    """对 LangChain `BaseChatModel` 的薄封装，供 Agent 运行时复用。

    配置了备用模型时，主模型调用失败会在尚未产生任何输出前自动切换到备用模型一次。
    """

    def __init__(
        self,
        model: BaseChatModel,
        *,
        provider: str,
        model_name: str,
        fallback_model: BaseChatModel | None = None,
        fallback_provider: str | None = None,
        fallback_model_name: str | None = None,
    ) -> None:
        self._model = model
        self.provider = provider
        self.model_name = model_name
        has_fallback = (
            fallback_model is not None
            and fallback_provider is not None
            and fallback_model_name is not None
        )
        self._fallback_model = fallback_model if has_fallback else None
        self.fallback_provider = fallback_provider if has_fallback else None
        self.fallback_model_name = fallback_model_name if has_fallback else None
        self._primary_label = f"{provider}:{model_name}"
        self._fallback_label = (
            f"{self.fallback_provider}:{self.fallback_model_name}" if has_fallback else None
        )

    @property
    def has_fallback(self) -> bool:
        return self._fallback_model is not None

    async def ainvoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        return await _ainvoke_with_fallback(
            self._model,
            self._fallback_model,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
            messages=messages,
            kwargs=kwargs,
        )

    async def astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        async for chunk in _astream_with_fallback(
            self._model,
            self._fallback_model,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
            messages=messages,
            kwargs=kwargs,
        ):
            yield chunk

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> Any:
        try:
            primary = self._model.bind_tools(tools, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc
        if self._fallback_model is None or self._fallback_label is None:
            return primary
        try:
            fallback = self._fallback_model.bind_tools(tools, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc
        return _FallbackRunnable(
            primary,
            fallback,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
        )

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        try:
            primary = self._model.with_structured_output(schema, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc
        if self._fallback_model is None or self._fallback_label is None:
            return primary
        try:
            fallback = self._fallback_model.with_structured_output(schema, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一映射为模型领域错误
            raise classify_llm_error(exc) from exc
        return _FallbackRunnable(
            primary,
            fallback,
            primary_label=self._primary_label,
            fallback_label=self._fallback_label,
        )
