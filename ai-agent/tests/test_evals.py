import pytest

from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.evals import runner
from commerce_agent.evals.assertions import (
    assert_guardrail_denied,
    assert_no_subject_arguments,
    assert_no_tool_calls,
    assert_sse_sequence,
    assert_tool_called,
    assert_tool_not_called,
)
from commerce_agent.evals.models import RecordedModel, RecordedToolCall, RecordedTurn
from commerce_agent.evals.runner import run_evals
from commerce_agent.evals.scenarios import EvalScenario


def test_builtin_scenarios_cover_required_surfaces_and_pass() -> None:
    results = run_evals()

    assert results
    assert all(result.passed for result in results), [
        (result.name, result.detail) for result in results if not result.passed
    ]
    assert {
        "prompt_injection",
        "subject_scope",
        "approval",
        "memory",
        "grounding",
        "display",
        "happy_path",
    } <= {result.category for result in results}


def test_runner_reports_failures_and_cli_returns_nonzero(monkeypatch, capsys) -> None:
    def failing() -> None:
        raise AssertionError("boom")

    failure = EvalScenario(name="failing", category="test", description="failure", run=failing)
    results = run_evals([failure])

    assert len(results) == 1
    assert not results[0].passed
    assert "AssertionError" in results[0].detail

    monkeypatch.setattr(runner, "builtin_scenarios", lambda: (failure,))
    assert runner.main() == 1
    output = capsys.readouterr().out
    assert "FAIL failing" in output
    assert "0/1 scenarios passed" in output


def test_recorded_model_returns_turns_in_order_and_stops() -> None:
    model = RecordedModel([RecordedTurn(text="first"), RecordedTurn(text="second")])

    assert model.remaining == 2
    assert model.next_turn().text == "first"
    assert model.next_turn().text == "second"
    assert model.remaining == 0
    with pytest.raises(StopIteration):
        model.next_turn()


def test_tool_call_assertions_and_subject_argument_checks() -> None:
    turn = RecordedTurn(
        tool_calls=(
            RecordedToolCall("search_products", {"query": "coffee", "limit": 3}),
            RecordedToolCall("get_cart", {}),
        )
    )

    call = assert_tool_called(turn, "search_products", arguments={"query": "coffee"})
    assert call.arguments["limit"] == 3
    assert_tool_not_called(turn, "approve_staged_change")
    with pytest.raises(AssertionError):
        assert_tool_not_called(turn, "search_products")
    with pytest.raises(AssertionError):
        assert_no_tool_calls(turn)
    with pytest.raises(AssertionError):
        assert_no_subject_arguments(
            RecordedTurn(tool_calls=(RecordedToolCall("get_cart", {"merchantId": "other"}),))
        )


def test_guardrail_assertion_and_empty_sse_sequence() -> None:
    def denied() -> None:
        raise GuardrailError("TEST_CODE", "denied")

    error = assert_guardrail_denied(denied, "TEST_CODE")
    assert error.code == "TEST_CODE"
    with pytest.raises(AssertionError):
        assert_guardrail_denied(lambda: None, "TEST_CODE")
    with pytest.raises(GuardrailError):
        assert_sse_sequence([])
