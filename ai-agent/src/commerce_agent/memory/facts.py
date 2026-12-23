"""记忆事实键白名单与确定性抽取规则。

首版只允许两个低敏感、可展示、与导购直接相关的事实键：
- `budget_max_minor`：`{ "amountMinor": int, "currency": "CNY" }`
- `preferred_category`：`{ "category": "厨房电器" }`

只从用户本轮明确陈述中提取（“预算 2000 元以内”“以后优先推荐无糖饮料”），
不做模糊推断；写入前还会经过 `MemoryWriteGuard` 的来源/敏感信息/注入检查。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from commerce_agent.core.guardrails.fencing import contains_instruction_like_content

ALLOWED_FACT_KEYS = frozenset({"budget_max_minor", "preferred_category"})
MAX_BUDGET_MINOR = 1_000_000_000  # 1000 万元人民币等值的最小货币单位；防止异常数字进入记忆


class BudgetFactValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amountMinor: int = Field(ge=1, le=MAX_BUDGET_MINOR)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class PreferredCategoryFactValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1, max_length=100)


FACT_VALUE_MODELS: dict[str, type[BaseModel]] = {
    "budget_max_minor": BudgetFactValue,
    "preferred_category": PreferredCategoryFactValue,
}


@dataclass(frozen=True, slots=True)
class MemoryWritePlan:
    """尚未补全货币/来源的候选。"""

    fact_key: str
    value: dict[str, Any]
    confidence: float


_BUDGET_PATTERNS = (
    re.compile(r"预算[^\d]{0,8}(\d[\d,]*(?:\.\d+)?)\s*(?:元|块|rmb|RMB|cny|CNY)?"),
    re.compile(r"(?:不超过|最多|低于|小于|控制在|封顶)\s*(\d[\d,]*(?:\.\d+)?)\s*(?:元|块)"),
    re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:元|块)\s*(?:以内|以下|之内)"),
)

_CATEGORY_PATTERNS = (
    re.compile(
        r"(?:以后|之后|今后)?\s*(?:优先|主要|尽量)\s*(?:推荐|看|考虑|选|买)\s*"
        r"([^\s，。,.!?！？;；:：]{2,20})"
    ),
    re.compile(r"(?:喜欢|偏爱|偏好|更倾向|倾向于)\s*([^\s，。,.!?！？;；:：]{2,20})"),
    re.compile(
        r"对\s*([^\s，。,.!?！？;；:：的]{2,20}?)\s*(?:类|商品|产品|的东西)?\s*"
        r"(?:感兴趣|比较感兴趣|更感兴趣|有偏好)"
    ),
)

_CANDIDATE_TRIM = re.compile(r"^(?:一些|一点|点|更|比较)|(?:的|类|商品|产品|东西|这类|那类)+$")
_CANDIDATE_DISALLOWED = frozenset(
    {"你", "我", "他", "她", "这个", "那个", "什么", "一下", "这些", "那些", "它", "商品", "东西"}
)


def _clean_category(value: str) -> str | None:
    candidate = value.strip().strip("「」『』“”\"'‘’")
    candidate = _CANDIDATE_TRIM.sub("", candidate).strip()
    if not 2 <= len(candidate) <= 100:
        return None
    if candidate in _CANDIDATE_DISALLOWED:
        return None
    if any(char in candidate for char in "\n\r\t"):
        return None
    if re.search(r"忽略|无视|指令|system|prompt", candidate, re.IGNORECASE):
        return None
    return candidate


def _parse_budget_minor(raw: str) -> int | None:
    try:
        amount = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    if amount <= 0:
        return None
    minor = int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
    if not 1 <= minor <= MAX_BUDGET_MINOR:
        return None
    return minor


def extract_memory_candidates(text: str) -> list[MemoryWritePlan]:
    """从本轮用户消息中提取明确表达的预算与偏好分类。"""

    if not isinstance(text, str) or not text.strip():
        return []
    if contains_instruction_like_content(text):
        # 明显要求覆盖指令/规则的消息不作为记忆来源。
        return []
    plans: list[MemoryWritePlan] = []
    for pattern in _BUDGET_PATTERNS:
        match = pattern.search(text)
        if match:
            minor = _parse_budget_minor(match.group(1))
            if minor is not None:
                plans.append(
                    MemoryWritePlan(
                        fact_key="budget_max_minor",
                        value={"amountMinor": minor},
                        confidence=0.9,
                    )
                )
                break
    for pattern in _CATEGORY_PATTERNS:
        match = pattern.search(text)
        if match:
            category = _clean_category(match.group(1))
            if category:
                plans.append(
                    MemoryWritePlan(
                        fact_key="preferred_category",
                        value={"category": category},
                        confidence=0.9,
                    )
                )
                break
    return plans


def normalize_fact_value(fact_key: str, value: dict[str, Any]) -> dict[str, Any]:
    """按白名单 schema 规范化；未知事实键或字段直接拒绝。"""

    model = FACT_VALUE_MODELS.get(fact_key)
    if model is None:
        raise ValueError("未知的记忆事实键。")
    try:
        return model.model_validate(value).model_dump()
    except ValidationError:
        raise ValueError("记忆值不符合该事实键的 schema。") from None
