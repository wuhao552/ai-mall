"""模型适配层的配置与领域错误类型。"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import SecretStr

THINKING_TYPES = frozenset({"enabled", "disabled", "adaptive"})
EFFORT_LEVELS = frozenset(
    {"none", "minimal", "low", "medium", "high", "xhigh", "ultra", "max"}
)


class LLMError(Exception):
    """所有模型调用错误的基类。

    错误消息会面向调用方与用户展示，不能包含密钥、完整提示词或上游响应正文。
    """

    code = "LLM_ERROR"
    default_message = "模型服务暂时不可用，请稍后重试。"
    retryable = False

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class LLMConfigurationError(LLMError):
    code = "LLM_CONFIGURATION_ERROR"
    default_message = "模型配置无效，请检查 LLM_* 环境变量。"


class LLMTimeoutError(LLMError):
    code = "LLM_TIMEOUT"
    default_message = "模型服务响应超时，请稍后重试。"
    retryable = True


class LLMRateLimitError(LLMError):
    code = "LLM_RATE_LIMITED"
    default_message = "模型服务当前请求过多，请稍后重试。"
    retryable = True


class LLMUnavailableError(LLMError):
    code = "LLM_UNAVAILABLE"
    default_message = "模型服务暂时不可用，请稍后重试。"
    retryable = True


class LLMInvalidRequestError(LLMError):
    code = "LLM_INVALID_REQUEST"
    default_message = "模型请求无效，请检查模型配置后重试。"


@dataclass(frozen=True, slots=True)
class LLMConfig:
    """供应商无关的模型连接配置。"""

    provider: str
    model: str
    api_key: SecretStr
    base_url: str
    temperature: float = 0.2
    timeout_seconds: float = 60.0
    max_tokens: int = 8192
    max_retries: int = 2
    # 显式控制 Anthropic 兼容端的思考模式与推理强度；None 表示不在请求中携带该字段。
    thinking: str | None = None
    effort: str | None = None

    def __post_init__(self) -> None:
        if not self.provider.strip():
            raise LLMConfigurationError("LLM provider 不能为空。")
        if not self.model.strip():
            raise LLMConfigurationError("LLM model 不能为空。")
        if not self.base_url.strip():
            raise LLMConfigurationError("LLM base URL 不能为空。")
        if not self.api_key.get_secret_value().strip():
            raise LLMConfigurationError("LLM API key 不能为空。")
        if not 0.0 <= self.temperature < 2.0:
            raise LLMConfigurationError("LLM temperature 必须在 [0, 2) 范围内。")
        if self.timeout_seconds <= 0:
            raise LLMConfigurationError("LLM timeout 必须大于 0。")
        if self.max_tokens <= 0:
            raise LLMConfigurationError("LLM max_tokens 必须大于 0。")
        if not 0 <= self.max_retries <= 10:
            raise LLMConfigurationError("LLM max_retries 必须在 0 到 10 之间。")
        if self.thinking is not None and self.thinking not in THINKING_TYPES:
            raise LLMConfigurationError("LLM thinking 只能是 enabled、disabled 或 adaptive。")
        if self.effort is not None and self.effort not in EFFORT_LEVELS:
            raise LLMConfigurationError("LLM effort 取值不在支持范围内。")
