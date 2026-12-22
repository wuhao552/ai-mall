"""记忆写入的安全基线。

字段白名单、抽取规则与持久化由 T-11 负责；这里只提供跨模块共享的写入前拒绝规则。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.core.guardrails.fencing import contains_instruction_like_content
from commerce_agent.core.logging import redact_contact_info

_FACT_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


@dataclass(frozen=True, slots=True)
class MemoryWriteCandidate:
    fact_key: str
    value: object
    source_type: str
    source_id: UUID
    confidence: float = 1.0
    sensitivity: str = "LOW"


def _value_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)


@dataclass(frozen=True, slots=True)
class MemoryWriteGuard:
    allowed_source_types: frozenset[str] = frozenset({"MESSAGE"})

    def __post_init__(self) -> None:
        sources = frozenset(self.allowed_source_types)
        if not sources or any(
            not isinstance(source, str) or not source.strip() for source in sources
        ):
            raise ValueError("allowed_source_types 必须是非空字符串集合。")
        object.__setattr__(self, "allowed_source_types", sources)

    def require(self, candidate: MemoryWriteCandidate) -> None:
        if not isinstance(candidate.fact_key, str) or not _FACT_KEY_PATTERN.fullmatch(
            candidate.fact_key
        ):
            raise GuardrailError("MEMORY_FACT_KEY_INVALID", "记忆事实键不在允许格式内。")
        if candidate.source_type not in self.allowed_source_types:
            raise GuardrailError("MEMORY_UNTRUSTED_SOURCE", "记忆写入来源不可信。")
        if not 0.0 <= candidate.confidence <= 1.0:
            raise GuardrailError("MEMORY_CONFIDENCE_INVALID", "记忆置信度必须在 0 到 1 之间。")
        value_text = _value_text(candidate.value)
        if redact_contact_info(value_text) != value_text:
            raise GuardrailError("MEMORY_SENSITIVE_DATA", "记忆内容包含联系方式等敏感数据。")
        if contains_instruction_like_content(value_text):
            raise GuardrailError("MEMORY_PROMPT_INJECTION", "记忆内容包含注入或越权指令。")
