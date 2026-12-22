from collections.abc import Mapping

import pytest

from commerce_agent.core.config import Settings


@pytest.fixture
def settings_kwargs() -> dict[str, object]:
    return {
        "agent_env": "local",
        "agent_database_url": "postgresql+psycopg://commerce:test-password@localhost:5432/agent",
        "internal_backend_token": "test-backend-token",
        "internal_agent_token": "test-agent-token",
        "llm_provider": "anthropic",
        "llm_model": "test-model",
        "llm_api_key": "test-api-key",
        "llm_base_url": "https://llm.example.invalid/apps/anthropic",
    }


@pytest.fixture
def settings(settings_kwargs: Mapping[str, object]) -> Settings:
    return Settings(_env_file=None, **settings_kwargs)
