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
        ("thinking", "auto"),
        ("effort", "extreme"),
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


def test_anthropic_provider_passes_thinking_and_effort(
    llm_config: LLMConfig,
) -> None:
    default_model = build_chat_model(llm_config)
    default_payload = default_model._get_request_payload([HumanMessage(content="hi")])
    assert "thinking" not in default_payload
    assert "output_config" not in default_payload

    configured = replace(llm_config, thinking="disabled", effort="high")
    model = build_chat_model(configured)
    payload = model._get_request_payload([HumanMessage(content="hi")])
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["output_config"] == {"effort": "high"}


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


def _service_with_fallback(primary: object, fallback: object) -> LLMService:
    return LLMService(
        primary,  # type: ignore[arg-type]
        provider="primary",
        model_name="primary-model",
        fallback_model=fallback,  # type: ignore[arg-type]
        fallback_provider="backup",
        fallback_model_name="backup-model",
    )


class _FailingStreamModel:
    def __init__(self, error: Exception) -> None:
        self.error = error
        self.calls = 0

    async def astream(self, messages: object):
        self.calls += 1
        if False:  # pragma: no cover - 让函数成为异步生成器
            yield
        raise self.error


class _PartialStreamModel:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def astream(self, messages: object):
        yield AIMessageChunk(content="partial ")
        raise self.error


class _BindingModel:
    def __init__(self, runnable: object) -> None:
        self.runnable = runnable
        self.bind_calls: list[tuple[object, dict[str, object]]] = []

    def bind_tools(self, tools: object, **kwargs: object) -> object:
        self.bind_calls.append((tools, kwargs))
        return self.runnable

    def with_structured_output(self, schema: object, **kwargs: object) -> object:
        self.bind_calls.append((schema, kwargs))
        return self.runnable


async def test_llm_service_falls_back_on_ainvoke_failure() -> None:
    primary = MagicMock()
    primary.ainvoke = AsyncMock(side_effect=_upstream_error("RateLimitError", 429))
    fallback = FakeMessagesListChatModel(responses=[AIMessage(content="来自备用模型")])
    service = _service_with_fallback(primary, fallback)

    response = await service.ainvoke([HumanMessage(content="hi")])

    assert response.content == "来自备用模型"
    primary.ainvoke.assert_awaited_once()


async def test_llm_service_raises_when_fallback_also_fails() -> None:
    primary = MagicMock()
    primary.ainvoke = AsyncMock(side_effect=TimeoutError("primary"))
    fallback = MagicMock()
    fallback.ainvoke = AsyncMock(side_effect=_upstream_error("BadRequestError", 400))
    service = _service_with_fallback(primary, fallback)

    with pytest.raises(LLMInvalidRequestError):
        await service.ainvoke([HumanMessage(content="hi")])


async def test_llm_service_falls_back_on_stream_failure_before_first_chunk() -> None:
    primary = _FailingStreamModel(TimeoutError("primary"))
    fallback = GenericFakeChatModel(messages=iter([AIMessage(content="来自备用模型")]))
    service = _service_with_fallback(primary, fallback)

    chunks = [chunk async for chunk in service.astream([HumanMessage(content="hi")])]

    assert primary.calls == 1
    assert "".join(str(chunk.content) for chunk in chunks) == "来自备用模型"


async def test_llm_service_does_not_fall_back_after_partial_output() -> None:
    primary = _PartialStreamModel(TimeoutError("primary"))
    fallback = GenericFakeChatModel(messages=iter([AIMessage(content="来自备用模型")]))
    service = _service_with_fallback(primary, fallback)

    received: list[object] = []
    with pytest.raises(LLMTimeoutError):
        async for chunk in service.astream([HumanMessage(content="hi")]):
            received.append(chunk)

    assert len(received) == 1
    assert "".join(str(chunk.content) for chunk in received) == "partial "


async def test_llm_service_bind_tools_uses_fallback_runnable() -> None:
    primary_runnable = MagicMock()
    primary_runnable.ainvoke = AsyncMock(side_effect=_upstream_error("RateLimitError", 429))
    primary_runnable.astream = MagicMock(side_effect=_upstream_error("RateLimitError", 429))
    fallback_model = FakeMessagesListChatModel(responses=[AIMessage(content="备用回答")])
    fallback_runnable = MagicMock()
    fallback_runnable.ainvoke = AsyncMock(return_value=AIMessage(content="备用回答"))
    fallback_runnable.astream = MagicMock(
        side_effect=lambda messages: GenericFakeChatModel(
            messages=iter([AIMessage(content="备用流")])
        ).astream(messages)
    )
    primary_model = _BindingModel(primary_runnable)
    fallback_binding = _BindingModel(fallback_runnable)
    service = LLMService(
        primary_model,  # type: ignore[arg-type]
        provider="primary",
        model_name="primary-model",
        fallback_model=fallback_binding,  # type: ignore[arg-type]
        fallback_provider="backup",
        fallback_model_name="backup-model",
    )
    tools = [{"name": "search_products"}]

    bound = service.bind_tools(tools, tool_choice="auto")
    response = await bound.ainvoke([HumanMessage(content="hi")])

    assert response.content == "备用回答"
    assert primary_model.bind_calls == [(tools, {"tool_choice": "auto"})]
    assert fallback_binding.bind_calls == [(tools, {"tool_choice": "auto"})]
    assert fallback_model is not None


def test_build_llm_service_keeps_fallback_optional(
    llm_config: LLMConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_models: list[object] = []

    def fake_factory(config: LLMConfig) -> object:
        fake_models.append(config.model)
        return object()

    monkeypatch.setitem(registry._PROVIDER_FACTORIES, "fake", fake_factory)
    primary = replace(llm_config, provider="fake")
    fallback = replace(llm_config, provider="fake", model="backup-model")

    without_fallback = build_llm_service(primary)
    assert without_fallback.has_fallback is False
    assert without_fallback.fallback_provider is None

    with_fallback = build_llm_service(primary, fallback=fallback)
    assert with_fallback.has_fallback is True
    assert with_fallback.fallback_provider == "fake"
    assert with_fallback.fallback_model_name == "backup-model"
    assert fake_models == [primary.model, primary.model, fallback.model]
