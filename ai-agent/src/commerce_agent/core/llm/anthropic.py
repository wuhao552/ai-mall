"""Anthropic Messages 协议适配（兼容 DeepSeek、千问等 Anthropic 兼容端点）。"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from commerce_agent.core.llm.base import LLMConfig


def create_anthropic_chat_model(config: LLMConfig) -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic

    extra: dict[str, object] = {}
    if config.thinking is not None:
        extra["thinking"] = {"type": config.thinking}
    if config.effort is not None:
        extra["output_config"] = {"effort": config.effort}

    return ChatAnthropic(
        model=config.model,
        api_key=config.api_key,
        base_url=config.base_url,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        timeout=config.timeout_seconds,
        max_retries=config.max_retries,
        **extra,
    )
