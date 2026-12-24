"""供应商无关的 LangChain 模型适配层。"""

from commerce_agent.core.llm.base import (
    LLMConfig,
    LLMConfigurationError,
    LLMError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from commerce_agent.core.llm.registry import build_chat_model, register_provider
from commerce_agent.core.llm.service import LLMService


def build_llm_service(
    config: LLMConfig, *, fallback: LLMConfig | None = None
) -> LLMService:
    """按配置构建模型客户端；业务代码只依赖 LLMService。"""

    model = build_chat_model(config)
    fallback_model = build_chat_model(fallback) if fallback is not None else None
    return LLMService(
        model,
        provider=config.provider,
        model_name=config.model,
        fallback_model=fallback_model,
        fallback_provider=fallback.provider if fallback is not None else None,
        fallback_model_name=fallback.model if fallback is not None else None,
    )


__all__ = [
    "LLMConfig",
    "LLMConfigurationError",
    "LLMError",
    "LLMInvalidRequestError",
    "LLMRateLimitError",
    "LLMService",
    "LLMTimeoutError",
    "LLMUnavailableError",
    "build_chat_model",
    "build_llm_service",
    "register_provider",
]
