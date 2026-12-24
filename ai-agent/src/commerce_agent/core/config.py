"""AI 服务配置。

所有密钥、数据库连接串与模型参数均从环境变量读取；`.env` 仅作为本地开发便利，
且优先级低于显式环境变量。模型和供应商端点不得写死在业务代码中。
"""

from __future__ import annotations

import hmac
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from commerce_agent.core.llm.base import LLMConfig
from commerce_agent.core.policies import ProactivePolicyConfig

# 仅加载当前工作目录下的 .env，避免意外读取项目目录之外的配置。
_ENV_FILE = ".env"


def _validate_database_url(value: SecretStr) -> SecretStr:
    raw = value.get_secret_value().strip()
    if not raw:
        raise ValueError("AGENT_DATABASE_URL 不能为空。")
    try:
        url = make_url(raw)
    except Exception as exc:  # noqa: BLE001 - 配置解析错误统一转为可读校验错误
        raise ValueError("AGENT_DATABASE_URL 不是合法的数据库连接串。") from exc
    if url.get_backend_name() != "postgresql" or url.drivername != "postgresql+psycopg":
        raise ValueError("AGENT_DATABASE_URL 必须使用 postgresql+psycopg://。")
    if not url.database:
        raise ValueError("AGENT_DATABASE_URL 必须包含数据库名。")
    return SecretStr(raw)


def _parse_hhmm(value: str | None) -> time | None:
    """解析 `HH:MM`；None 表示关闭相同时段。"""

    if value is None:
        return None
    normalized = value.strip()
    try:
        hour_text, minute_text = normalized.split(":", 1)
        hour, minute = int(hour_text), int(minute_text)
    except ValueError:
        raise ValueError("时间必须使用 HH:MM 格式。") from None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("时间超出范围。")
    return time(hour, minute)


class DatabaseSettings(BaseSettings):
    """只加载迁移所需的数据库配置，避免 Alembic 依赖 LLM 配置。"""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    agent_database_url: SecretStr

    @field_validator("agent_database_url")
    @classmethod
    def _validate_database_url(cls, value: SecretStr) -> SecretStr:
        return _validate_database_url(value)


class Settings(BaseSettings):
    """服务级设置。缺少必填项时在启动阶段立即失败。"""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    agent_env: str = "local"

    agent_database_url: SecretStr
    internal_backend_token: SecretStr
    internal_agent_token: SecretStr

    llm_provider: str = "anthropic"
    llm_model: str
    llm_api_key: SecretStr
    llm_base_url: AnyHttpUrl
    # 可选的备用模型：主模型调用失败时按原样重试一次备用端点。四项必须同时配置。
    llm_fallback_provider: str | None = None
    llm_fallback_model: str | None = None
    llm_fallback_api_key: SecretStr | None = None
    llm_fallback_base_url: AnyHttpUrl | None = None
    llm_temperature: float = Field(default=0.2, ge=0.0, lt=2.0)
    # 显式控制 Anthropic 兼容端的思考模式与推理强度；留空则不传对应字段。
    llm_thinking: Literal["enabled", "disabled", "adaptive"] | None = None
    llm_effort: Literal[
        "none", "minimal", "low", "medium", "high", "xhigh", "ultra", "max"
    ] | None = None
    llm_timeout_seconds: float = Field(default=60.0, gt=0.0)
    # 思考型模型（如 DeepSeek）的思考 token 也计入 max_tokens；默认值过小会在
    # 输出可见回答前被截断，运行时再把空回复当作成功回合。给足额并保留可配置。
    llm_max_tokens: int = Field(default=8192, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)

    backend_internal_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8080")
    frontend_base_url: AnyHttpUrl = AnyHttpUrl("http://localhost:5173")

    agent_tool_timeout_seconds: float = Field(default=15.0, gt=0.0)
    agent_tool_retry_attempts: int = Field(default=1, ge=0, le=5)
    agent_turn_timeout_seconds: float = Field(default=120.0, gt=0.0)
    agent_max_tool_iterations: int = Field(default=10, ge=1, le=16)
    agent_history_limit: int = Field(default=20, ge=0, le=100)
    agent_memory_enabled: bool = True
    agent_scheduler_enabled: bool = True
    agent_scheduler_interval_seconds: float = Field(default=30.0, gt=0.0)
    agent_merchant_scan_interval_seconds: float = Field(default=300.0, gt=0.0)

    proactive_policy_version: str = "v1"
    proactive_quiet_hours_start: str | None = "22:00"
    proactive_quiet_hours_end: str | None = "08:00"
    proactive_frequency_window_hours: int = Field(default=24, ge=1)
    proactive_frequency_limit: int = Field(default=3, ge=1)
    proactive_max_fact_age_hours: int = Field(default=24, ge=1)
    proactive_abandoned_cart_delay_minutes: int = Field(default=30, ge=0, le=1440)
    proactive_browse_followup_delay_minutes: int = Field(default=30, ge=0, le=1440)
    proactive_interest_lookback_days: int = Field(default=14, ge=1, le=90)
    proactive_customer_action_ttl_hours: int = Field(default=168, ge=1)
    proactive_merchant_action_ttl_hours: int = Field(default=48, ge=1)
    proactive_merchant_notifications_enabled: bool = True
    proactive_merchant_anomaly_window_days: int = Field(default=7, ge=1, le=90)
    proactive_merchant_min_order_count: int = Field(default=3, ge=1)
    proactive_merchant_anomaly_direction: Literal["drop", "rise"] = "drop"
    proactive_merchant_anomaly_threshold_percent: int = Field(default=30, ge=1, le=100)

    @field_validator("agent_env")
    @classmethod
    def _validate_agent_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"local", "staging", "production"}:
            raise ValueError("AGENT_ENV 只能是 local、staging 或 production。")
        return normalized

    @field_validator("agent_database_url")
    @classmethod
    def _validate_database_url(cls, value: SecretStr) -> SecretStr:
        return _validate_database_url(value)

    @field_validator("internal_backend_token", "internal_agent_token", "llm_api_key")
    @classmethod
    def _validate_non_empty_secret(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("密钥类配置不能为空。")
        return value

    @field_validator("llm_provider", "llm_model")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("LLM 配置不能为空。")
        return normalized

    @field_validator(
        "llm_fallback_provider",
        "llm_fallback_model",
        "llm_fallback_api_key",
        "llm_fallback_base_url",
        mode="before",
    )
    @classmethod
    def _blank_fallback_to_none(cls, value: object) -> object:
        """备用模型全部可选；空字符串视为未配置。"""

        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_thinking", "llm_effort", mode="before")
    @classmethod
    def _blank_thinking_to_none(cls, value: object) -> object:
        """思考模式与推理强度留空时视为未配置。"""

        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_fallback_provider")
    @classmethod
    def _normalize_fallback_provider(cls, value: str | None) -> str | None:
        return None if value is None else value.strip().lower()

    @field_validator("llm_fallback_model")
    @classmethod
    def _validate_fallback_model(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("LLM_FALLBACK_MODEL 不能为空。")
        return normalized

    @field_validator("llm_fallback_api_key")
    @classmethod
    def _validate_fallback_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        if not value.get_secret_value().strip():
            raise ValueError("LLM_FALLBACK_API_KEY 不能为空。")
        return value

    @field_validator("llm_provider")
    @classmethod
    def _normalize_provider(cls, value: str) -> str:
        return value.lower()

    @field_validator("proactive_quiet_hours_start", "proactive_quiet_hours_end")
    @classmethod
    def _validate_quiet_hours(cls, value: str | None) -> str | None:
        return None if value is None else _parse_hhmm(value).strftime("%H:%M")

    @field_validator("proactive_policy_version")
    @classmethod
    def _validate_policy_version(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("proactive_policy_version 不能为空。")
        return value.strip()

    @model_validator(mode="after")
    def _validate_token_separation(self) -> Settings:
        backend = self.internal_backend_token.get_secret_value().encode()
        agent = self.internal_agent_token.get_secret_value().encode()
        if hmac.compare_digest(backend, agent):
            raise ValueError("INTERNAL_BACKEND_TOKEN 与 INTERNAL_AGENT_TOKEN 不能相同。")
        return self

    @model_validator(mode="after")
    def _validate_quiet_hours_pair(self) -> Settings:
        if (self.proactive_quiet_hours_start is None) != (self.proactive_quiet_hours_end is None):
            raise ValueError(
                "PROACTIVE_QUIET_HOURS_START 与 PROACTIVE_QUIET_HOURS_END 必须同时设置或同时为空。"
            )
        return self

    @model_validator(mode="after")
    def _validate_fallback_pair(self) -> Settings:
        fallback_fields = (
            self.llm_fallback_provider,
            self.llm_fallback_model,
            self.llm_fallback_api_key,
            self.llm_fallback_base_url,
        )
        if any(field is not None for field in fallback_fields) and any(
            field is None for field in fallback_fields
        ):
            raise ValueError(
                "备用模型配置不完整：LLM_FALLBACK_PROVIDER、LLM_FALLBACK_MODEL、"
                "LLM_FALLBACK_API_KEY、LLM_FALLBACK_BASE_URL 必须同时设置。"
            )
        return self

    @property
    def is_local(self) -> bool:
        return self.agent_env == "local"

    @property
    def frontend_origin(self) -> str:
        parsed = urlsplit(str(self.frontend_base_url))
        return f"{parsed.scheme}://{parsed.netloc}"

    def proactive_policy_config(self) -> ProactivePolicyConfig:
        return ProactivePolicyConfig(
            policy_version=self.proactive_policy_version,
            allowed_channels=frozenset({"in_app"}),
            quiet_hours_start=_parse_hhmm(self.proactive_quiet_hours_start),
            quiet_hours_end=_parse_hhmm(self.proactive_quiet_hours_end),
            frequency_window=timedelta(hours=self.proactive_frequency_window_hours),
            frequency_limit=self.proactive_frequency_limit,
            max_fact_age=timedelta(hours=self.proactive_max_fact_age_hours),
        )

    def current_utc(self) -> datetime:
        return datetime.now(UTC)

    def llm_config(self) -> LLMConfig:
        return LLMConfig(
            provider=self.llm_provider,
            model=self.llm_model,
            api_key=self.llm_api_key,
            base_url=str(self.llm_base_url).rstrip("/"),
            temperature=self.llm_temperature,
            timeout_seconds=self.llm_timeout_seconds,
            max_tokens=self.llm_max_tokens,
            max_retries=self.llm_max_retries,
            thinking=self.llm_thinking,
            effort=self.llm_effort,
        )

    def llm_fallback_config(self) -> LLMConfig | None:
        if (
            self.llm_fallback_provider is None
            or self.llm_fallback_model is None
            or self.llm_fallback_api_key is None
            or self.llm_fallback_base_url is None
        ):
            return None
        return LLMConfig(
            provider=self.llm_fallback_provider,
            model=self.llm_fallback_model,
            api_key=self.llm_fallback_api_key,
            base_url=str(self.llm_fallback_base_url).rstrip("/"),
            temperature=self.llm_temperature,
            timeout_seconds=self.llm_timeout_seconds,
            max_tokens=self.llm_max_tokens,
            max_retries=self.llm_max_retries,
            thinking=self.llm_thinking,
            effort=self.llm_effort,
        )
