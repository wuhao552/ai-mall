"""模型供应方注册表。

新增供应方时，在 `core/llm/` 增加适配模块并注册工厂函数；
会话与 Agent 业务代码无需修改。
"""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.language_models import BaseChatModel

from commerce_agent.core.llm.anthropic import create_anthropic_chat_model
from commerce_agent.core.llm.base import LLMConfig, LLMConfigurationError

ProviderFactory = Callable[[LLMConfig], BaseChatModel]

_PROVIDER_FACTORIES: dict[str, ProviderFactory] = {}


def register_provider(name: str, factory: ProviderFactory) -> None:
    normalized = name.strip().lower()
    if not normalized:
        raise ValueError("provider 名称不能为空。")
    if not callable(factory):
        raise TypeError("provider 工厂必须可调用。")
    if normalized in _PROVIDER_FACTORIES:
        raise ValueError(f"LLM provider '{normalized}' 已经注册。")
    _PROVIDER_FACTORIES[normalized] = factory


def get_provider_factory(provider: str) -> ProviderFactory:
    normalized = provider.strip().lower()
    try:
        return _PROVIDER_FACTORIES[normalized]
    except KeyError:
        supported = "、".join(sorted(_PROVIDER_FACTORIES)) or "无"
        raise LLMConfigurationError(
            f"不支持的 LLM_PROVIDER：{provider!r}。已注册的 provider：{supported}。"
        ) from None


def build_chat_model(config: LLMConfig) -> BaseChatModel:
    factory = get_provider_factory(config.provider)
    try:
        return factory(config)
    except LLMConfigurationError:
        raise
    except Exception as exc:  # noqa: BLE001 - 适配器初始化错误不能泄露配置或密钥
        raise LLMConfigurationError("模型客户端初始化失败，请检查 LLM_* 配置。") from exc


register_provider("anthropic", create_anthropic_chat_model)
