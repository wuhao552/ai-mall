"""工具参数、工具输出和结构化结果的 Pydantic schema 校验。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ValidationError

from commerce_agent.core.guardrails.errors import GuardrailError


def _error_fields(exc: ValidationError) -> tuple[str, ...]:
    return tuple(".".join(str(part) for part in error.get("loc", ())) for error in exc.errors())


def validate_tool_arguments[ModelT: BaseModel](
    tool_name: str,
    arguments: object,
    schema: type[ModelT],
) -> ModelT:
    """校验工具入参；错误信息不回显模型提供的原始值。"""

    if not isinstance(arguments, Mapping):
        raise GuardrailError(
            "TOOL_ARGUMENT_INVALID",
            f"工具 {tool_name} 的参数必须是 JSON 对象。",
        )
    try:
        return schema.model_validate(dict(arguments))
    except ValidationError as exc:
        raise GuardrailError(
            "TOOL_ARGUMENT_INVALID",
            f"工具 {tool_name} 的参数不符合 schema。",
            fields=_error_fields(exc),
        ) from None


def validate_tool_output[ModelT: BaseModel](
    tool_name: str,
    output: Any,
    schema: type[ModelT],
) -> ModelT:
    """校验工具输出；下游业务事实仍必须来自 Spring Boot 返回值。"""

    try:
        return schema.model_validate(output)
    except ValidationError as exc:
        raise GuardrailError(
            "TOOL_OUTPUT_INVALID",
            f"工具 {tool_name} 的返回不符合 schema。",
            fields=_error_fields(exc),
        ) from None


def validate_structured_output[ModelT: BaseModel](value: Any, schema: type[ModelT]) -> ModelT:
    """校验模型生成的结构化结果（非工具输出场景）。"""

    try:
        return schema.model_validate(value)
    except ValidationError as exc:
        raise GuardrailError(
            "STRUCTURED_OUTPUT_INVALID",
            "结构化输出不符合 schema。",
            fields=_error_fields(exc),
        ) from None
