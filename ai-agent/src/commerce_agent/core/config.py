"""AI 服务配置。

所有密钥、数据库连接串与模型参数均从环境变量读取；`.env` 仅作为本地开发便利，
且优先级低于显式环境变量。模型和供应商端点不得写死在业务代码中。
"""

from __future__ import annotations

import hmac

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from commerce_agent.core.llm.base import LLMConfig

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
    llm_temperature: float = Field(default=0.2, ge=0.0, lt=2.0)
    llm_timeout_seconds: float = Field(default=60.0, gt=0.0)
    llm_max_tokens: int = Field(default=2048, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)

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

    @field_validator("llm_provider")
    @classmethod
    def _normalize_provider(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def _validate_token_separation(self) -> Settings:
        backend = self.internal_backend_token.get_secret_value().encode()
        agent = self.internal_agent_token.get_secret_value().encode()
        if hmac.compare_digest(backend, agent):
            raise ValueError("INTERNAL_BACKEND_TOKEN 与 INTERNAL_AGENT_TOKEN 不能相同。")
        return self

    @property
    def is_local(self) -> bool:
        return self.agent_env == "local"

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
        )
