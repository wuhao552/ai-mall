"""后端事实落地校验辅助。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from commerce_agent.core.guardrails.errors import GuardrailError


def _same_value(claimed: Any, actual: Any) -> bool:
    if isinstance(claimed, bool) or isinstance(actual, bool):
        return isinstance(claimed, bool) and isinstance(actual, bool) and claimed == actual
    return claimed == actual


def require_grounded_values(
    claimed: Mapping[str, Any],
    backend_facts: Mapping[str, Any],
    fields: Iterable[str],
) -> None:
    """要求展示字段与后端最新事实完全一致，拒绝模型虚构价格、库存等。"""

    for field in fields:
        if field not in claimed or field not in backend_facts:
            raise GuardrailError("UNGROUNDED_FACT", "展示内容缺少后端事实依据。")
        if not _same_value(claimed[field], backend_facts[field]):
            raise GuardrailError("UNGROUNDED_FACT", "展示内容与后端事实不一致。")
