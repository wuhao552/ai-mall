from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.fake_chat_models import (
    FakeMessagesListChatModel,
    GenericFakeChatModel,
)
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from pydantic import SecretStr

from commerce_agent.core.llm import (
    LLMConfig,
    LLMConfigurationError,
    LLMError,
    LLMInvalidRequestError,
    LLMRateLimitError,
    LLMService,
    LLMTimeoutError,
    LLMUnavailableError,
    build_chat_model,
    build_llm_service,
    registry,
)
from commerce_agent.core.llm.service import classify_llm_error


@pytest.fixture
def llm_config() -> LLMConfig:
    return LLMConfig(
        provider="anthropic",
        model="deepseek-v4.1-flash-1214",
        api_key=SecretStr("sk-ws-test-secret"),
        base_url="https://llm.example.invalid/apps/anthropic",
        temperature=0.2,
        timeout_seconds=30.0,
        max_tokens=512,
        max_retries=1,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", " "),
        ("model", " "),
        ("base_url", " "),
        ("api_key", SecretStr("")),
        ("temperature", -0.1),
        ("temperature", 2.0),
        ("timeout_seconds", 0),
        ("max_tokens", 0),
        ("max_retries", -1),
        ("max_retries", 11),
    ],
)
def test_llm_config_validation(
    llm_config: LLMConfig,
    field: str,
    value: object,
) -> None:
    with pytest.raises(LLMConfigurationError):
        replace(llm_config, **{field: value})


def test_llm_config_masks_api_key(llm_config: LLMConfig) -> None:
    assert "sk-ws-test-secret" not in repr(llm_config)


def test_anthropic_provider_builds_langchain_model(llm_config: LLMConfig) -> None:
    model = build_chat_model(llm_config)

    assert isinstance(model, ChatAnthropic)
    assert model.model == "deepseek-v4.1-flash-1214"
    assert model.anthropic_api_url == "https://llm.example.invalid/apps/anthropic"
    assert model.anthropic_api_key.get_secret_value() == "sk-ws-test-secret"
    assert model.temperature == 0.2
    assert model.max_tokens == 512
    assert model.max_retries == 1
    assert model.default_request_timeout == 30.0
    assert "sk-ws-test-secret" not in repr(model)


def test_provider_can_be_switched_by_configuration(
    llm_config: LLMConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_model = object()
    received: list[LLMConfig] = []

    def fake_factory(config: LLMConfig) -> object:
        received.append(config)
        return fake_model

    monkeypatch.setitem(registry._PROVIDER_FACTORIES, "fake", fake_factory)
    switched = replace(llm_config, provider="fake")

    assert build_chat_model(switched) is fake_model
    assert received == [switched]

    service = build_llm_service(switched)
    assert isinstance(service, LLMService)
    assert service.provider == "fake"
    assert service.model_name == switched.model


def test_unsupported_provider_is_rejected_without_leaking_secret(
    llm_config: LLMConfig,
) -> None:
    with pytest.raises(LLMConfigurationError) as exc_info:
        build_chat_model(replace(llm_config, provider="unsupported"))

    message = str(exc_info.value)
    assert "不支持的 LLM_PROVIDER" in message
    assert "anthropic" in message
    assert "sk-ws-test-secret" not in message


def _upstream_error(name: str, status: int | None = None) -> Exception:
    attrs = {"status_code": status} if status is not None else {}
    error_type = type(name, (Exception,), attrs)
    return error_type("upstream-secret: sk-ws-must-not-leak")


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TimeoutError("upstream-secret"), LLMTimeoutError),
        (_upstream_error("APITimeoutError"), LLMTimeoutError),
        (_upstream_error("APIStatusError", 408), LLMTimeoutError),
        (_upstream_error("RateLimitError", 429), LLMRateLimitError),
        (_upstream_error("RateLimitError"), LLMRateLimitError),
        (_upstream_error("BadRequestError", 400), LLMInvalidRequestError),
        (_upstream_error("AuthenticationError", 401), LLMConfigurationError),
        (_upstream_error("APIStatusError", 503), LLMUnavailableError),
        (_upstream_error("APIConnectionError"), LLMUnavailableError),
        (_upstream_error("OverloadedError"), LLMUnavailableError),
        (_upstream_error("UnknownProviderError"), LLMError),
    ],
)
def test_llm_error_classification(error: Exception, expected: type[LLMError]) -> None:
    mapped = classify_llm_error(error)

    assert type(mapped) is expected
    assert "upstream-secret" not in str(mapped)
    assert "sk-ws-must-not-leak" not in str(mapped)


def test_existing_domain_error_is_preserved() -> None:
    original = LLMTimeoutError()

    assert classify_llm_error(original) is original


async def test_llm_service_invokes_model() -> None:
    fake_model = FakeMessagesListChatModel(responses=[AIMessage(content="你好")])
    service = LLMService(fake_model, provider="fake", model_name="fake-model")

    response = await service.ainvoke([HumanMessage(content="hi")])

    assert isinstance(response, AIMessage)
    assert response.content == "你好"


async def test_llm_service_streams_model_output() -> None:
    fake_model = GenericFakeChatModel(messages=iter([AIMessage(content="hello world")]))
    service = LLMService(fake_model, provider="fake", model_name="fake-model")

    chunks = [chunk async for chunk in service.astream([HumanMessage(content="hi")])]

    assert chunks
    assert all(isinstance(chunk, AIMessageChunk) for chunk in chunks)
    assert "".join(str(chunk.content) for chunk in chunks) == "hello world"


async def test_llm_service_maps_provider_errors() -> None:
    model = MagicMock()
    model.ainvoke = AsyncMock(side_effect=_upstream_error("RateLimitError", 429))
    service = LLMService(model, provider="fake", model_name="fake-model")

    with pytest.raises(LLMRateLimitError) as exc_info:
        await service.ainvoke([HumanMessage(content="hi")])

    assert "upstream-secret" not in str(exc_info.value)


def test_llm_service_delegates_bindings_and_structured_output() -> None:
    model = MagicMock()
    bound = object()
    structured = object()
    model.bind_tools.return_value = bound
    model.with_structured_output.return_value = structured
    service = LLMService(model, provider="fake", model_name="fake-model")
    tools = [{"name": "search_products"}]
    schema = {"type": "object", "properties": {}}

    assert service.bind_tools(tools, tool_choice="auto") is bound
    model.bind_tools.assert_called_once_with(tools, tool_choice="auto")

    assert service.with_structured_output(schema) is structured
    model.with_structured_output.assert_called_once_with(schema)
