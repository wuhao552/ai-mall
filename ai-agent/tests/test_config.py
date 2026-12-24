from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from commerce_agent.core.config import DatabaseSettings, Settings


@pytest.mark.parametrize(
    "missing_field",
    [
        "agent_database_url",
        "internal_backend_token",
        "internal_agent_token",
        "llm_model",
        "llm_api_key",
        "llm_base_url",
    ],
)
def test_missing_required_setting_fails(
    settings_kwargs: Mapping[str, object],
    missing_field: str,
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs.pop(missing_field)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **kwargs)

    fields = {error["loc"][0] for error in exc_info.value.errors()}
    assert missing_field in fields


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("agent_env", "development"),
        ("agent_database_url", "postgresql://commerce:secret@localhost:5432/agent"),
        ("agent_database_url", "mysql+pymysql://commerce:secret@localhost:5432/agent"),
        ("agent_database_url", "not-a-url"),
        ("internal_backend_token", "   "),
        ("internal_agent_token", ""),
        ("llm_provider", "   "),
        ("llm_model", "   "),
        ("llm_api_key", ""),
        ("llm_base_url", "not-a-url"),
        ("llm_temperature", -0.1),
        ("llm_temperature", 2.0),
        ("llm_timeout_seconds", 0),
        ("llm_max_tokens", 0),
        ("llm_max_retries", -1),
        ("llm_max_retries", 11),
    ],
)
def test_invalid_setting_fails(
    settings_kwargs: Mapping[str, object],
    field: str,
    value: object,
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs[field] = value

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


def test_validation_error_does_not_leak_secret(
    settings_kwargs: Mapping[str, object],
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs["agent_database_url"] = (
        "mysql+pymysql://commerce:very-secret-db-password@localhost:5432/agent"
    )

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **kwargs)

    assert "very-secret-db-password" not in str(exc_info.value)


def test_internal_tokens_must_differ(settings_kwargs: Mapping[str, object]) -> None:
    kwargs = dict(settings_kwargs)
    kwargs["internal_backend_token"] = "same-token"
    kwargs["internal_agent_token"] = "same-token"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


def test_settings_mask_secrets_and_build_llm_config(
    settings: Settings,
) -> None:
    config = settings.llm_config()

    assert config.provider == "anthropic"
    assert config.model == "test-model"
    assert config.api_key.get_secret_value() == "test-api-key"
    assert config.base_url == "https://llm.example.invalid/apps/anthropic"
    assert config.temperature == 0.2
    assert config.timeout_seconds == 60.0
    assert config.max_tokens == 8192
    assert config.max_retries == 2
    assert config.thinking is None
    assert config.effort is None

    dumped = str(settings.model_dump())
    assert "test-api-key" not in dumped
    assert "test-password" not in dumped
    assert "test-backend-token" not in dumped
    assert "test-agent-token" not in dumped
    assert str(settings.llm_api_key) == "**********"


def test_provider_is_normalized(settings_kwargs: Mapping[str, object]) -> None:
    kwargs = dict(settings_kwargs)
    kwargs["llm_provider"] = "  ANTHROPIC  "
    settings = Settings(_env_file=None, **kwargs)

    assert settings.llm_provider == "anthropic"


def test_base_url_trailing_slash_removed(
    settings_kwargs: Mapping[str, object],
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs["llm_base_url"] = "https://llm.example.invalid/apps/anthropic/"
    settings = Settings(_env_file=None, **kwargs)

    assert settings.llm_config().base_url == "https://llm.example.invalid/apps/anthropic"


def test_database_settings_only_need_database_url() -> None:
    settings = DatabaseSettings(
        _env_file=None,
        agent_database_url="postgresql+psycopg://commerce:test@localhost:5432/agent",
    )

    assert settings.agent_database_url.get_secret_value().startswith("postgresql+psycopg://")


def _fallback_kwargs(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "llm_fallback_provider": "  ANTHROPIC  ",
        "llm_fallback_model": "backup-model",
        "llm_fallback_api_key": "backup-api-key",
        "llm_fallback_base_url": "https://backup.example.invalid/anthropic/",
    }
    values.update(overrides)
    return values


def test_fallback_llm_config_is_optional_and_validated(
    settings_kwargs: Mapping[str, object],
) -> None:
    default_settings = Settings(_env_file=None, **settings_kwargs)
    assert default_settings.llm_fallback_config() is None

    blank_settings = Settings(
        _env_file=None,
        **settings_kwargs,
        llm_fallback_provider=" ",
        llm_fallback_model="",
        llm_fallback_api_key="",
        llm_fallback_base_url="",
    )
    assert blank_settings.llm_fallback_config() is None

    kwargs = dict(settings_kwargs)
    kwargs.update(_fallback_kwargs())
    settings = Settings(_env_file=None, **kwargs)
    config = settings.llm_fallback_config()
    assert config is not None
    assert config.provider == "anthropic"
    assert config.model == "backup-model"
    assert config.api_key.get_secret_value() == "backup-api-key"
    assert config.base_url == "https://backup.example.invalid/anthropic"
    assert config.temperature == settings.llm_config().temperature
    assert config.timeout_seconds == settings.llm_config().timeout_seconds
    assert config.max_tokens == settings.llm_config().max_tokens
    assert config.max_retries == settings.llm_config().max_retries
    assert config.thinking == settings.llm_config().thinking
    assert config.effort == settings.llm_config().effort
    assert "backup-api-key" not in str(settings.model_dump())


def test_thinking_and_effort_settings(
    settings_kwargs: Mapping[str, object],
) -> None:
    default_settings = Settings(_env_file=None, **settings_kwargs)
    assert default_settings.llm_config().thinking is None
    assert default_settings.llm_config().effort is None

    blank_settings = Settings(
        _env_file=None,
        **settings_kwargs,
        llm_thinking=" ",
        llm_effort="",
    )
    assert blank_settings.llm_config().thinking is None
    assert blank_settings.llm_config().effort is None

    kwargs = dict(settings_kwargs)
    kwargs.update({"llm_thinking": "disabled", "llm_effort": "high"})
    settings = Settings(_env_file=None, **kwargs)
    config = settings.llm_config()
    assert config.thinking == "disabled"
    assert config.effort == "high"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("llm_thinking", "auto"),
        ("llm_thinking", "off"),
        ("llm_effort", "extreme"),
    ],
)
def test_invalid_thinking_and_effort_are_rejected(
    settings_kwargs: Mapping[str, object],
    field: str,
    value: object,
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs[field] = value

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


@pytest.mark.parametrize(
    "missing_field",
    [
        "llm_fallback_provider",
        "llm_fallback_model",
        "llm_fallback_api_key",
        "llm_fallback_base_url",
    ],
)
def test_partial_fallback_config_is_rejected(
    settings_kwargs: Mapping[str, object],
    missing_field: str,
) -> None:
    kwargs = dict(settings_kwargs)
    fallback = _fallback_kwargs()
    fallback.pop(missing_field)
    kwargs.update(fallback)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("llm_fallback_provider", "   "),
        ("llm_fallback_model", "   "),
        ("llm_fallback_api_key", "   "),
        ("llm_fallback_base_url", "not-a-url"),
    ],
)
def test_invalid_fallback_field_is_rejected(
    settings_kwargs: Mapping[str, object],
    field: str,
    value: object,
) -> None:
    kwargs = dict(settings_kwargs)
    kwargs.update(_fallback_kwargs(**{field: value}))

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **kwargs)
