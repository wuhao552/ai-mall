from uuid import uuid4

import pytest
from pydantic import BaseModel, ConfigDict, Field

from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.core.guardrails.schema import (
    validate_structured_output,
    validate_tool_arguments,
    validate_tool_output,
)
from commerce_agent.core.guardrails.tools import (
    ActorScope,
    ToolAuthorizer,
    ToolPolicy,
    contains_subject_argument,
)


class QueryArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    limit: int = Field(default=5, ge=1, le=10)


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[dict[str, str]]


def _assert_code(exc_info: pytest.ExceptionInfo[GuardrailError], code: str) -> None:
    assert exc_info.value.code == code


def test_tool_whitelist_subject_argument_and_non_object_denials() -> None:
    actor = ActorScope(role="merchant", subject_id=uuid4())
    authorizer = ToolAuthorizer(
        ToolPolicy(allowed_tools=frozenset({"get_analytics_overview", "create_staged_change"}))
    )

    allowed = authorizer.check(actor, "get_analytics_overview", {})
    assert allowed.allowed
    assert allowed.policy_version == "v1"

    forbidden = authorizer.check(actor, "approve_staged_change", {})
    assert not forbidden.allowed
    assert forbidden.reason == "TOOL_NOT_ALLOWED"
    with pytest.raises(GuardrailError) as exc_info:
        authorizer.require(actor, "approve_staged_change", {})
    _assert_code(exc_info, "TOOL_NOT_ALLOWED")

    subject = authorizer.check(
        actor,
        "get_analytics_overview",
        {"filters": [{"merchant_id": str(uuid4())}]},
    )
    assert not subject.allowed
    assert subject.reason == "SUBJECT_ARGUMENT_NOT_ALLOWED"
    invalid_arguments = authorizer.check(actor, "get_analytics_overview", "not-an-object")
    assert not invalid_arguments.allowed
    assert invalid_arguments.reason == "TOOL_ARGUMENT_INVALID"


def test_policy_rejects_overlap_and_subject_argument_detection_is_recursive() -> None:
    with pytest.raises(ValueError):
        ToolPolicy(allowed_tools=frozenset({"get_cart"}), denied_tools=frozenset({"get_cart"}))
    assert contains_subject_argument({"arguments": [{"customerId": "other"}]})
    assert contains_subject_argument({"merchant_id": "other"})
    assert not contains_subject_argument({"query": "coffee", "filters": {"category": "drink"}})


def test_tool_argument_schema_validation_without_echoing_input() -> None:
    args = validate_tool_arguments(
        "search_products", {"query": "coffee", "limit": 3}, QueryArguments
    )
    assert args.query == "coffee"
    assert args.limit == 3

    with pytest.raises(GuardrailError) as exc_info:
        validate_tool_arguments(
            "search_products", {"query": "coffee", "limit": "hunter2"}, QueryArguments
        )
    _assert_code(exc_info, "TOOL_ARGUMENT_INVALID")
    assert "limit" in exc_info.value.fields
    assert "hunter2" not in str(exc_info.value)

    with pytest.raises(GuardrailError) as exc_info:
        validate_tool_arguments(
            "search_products", {"query": "coffee", "extra": True}, QueryArguments
        )
    _assert_code(exc_info, "TOOL_ARGUMENT_INVALID")


def test_tool_output_and_structured_output_validation() -> None:
    result = validate_tool_output("search_products", {"items": [{"id": "1"}]}, SearchResult)
    assert result.items == [{"id": "1"}]

    with pytest.raises(GuardrailError) as exc_info:
        validate_tool_output("search_products", {"items": "wrong"}, SearchResult)
    _assert_code(exc_info, "TOOL_OUTPUT_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_structured_output({"unknown": True}, SearchResult)
    _assert_code(exc_info, "STRUCTURED_OUTPUT_INVALID")
