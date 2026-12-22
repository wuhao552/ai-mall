"""工具白名单、主体作用域和审计辅助。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from commerce_agent.core.guardrails.errors import GuardrailError

ActorRole = Literal["customer", "merchant"]
_SUBJECT_ARGUMENT_KEYS = frozenset({"customerid", "merchantid", "subjectid", "actorid"})


@dataclass(frozen=True, slots=True)
class ActorScope:
    role: ActorRole
    subject_id: UUID

    def __post_init__(self) -> None:
        if self.role not in {"customer", "merchant"}:
            raise ValueError("role 必须是 customer 或 merchant。")


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    allowed_tools: frozenset[str]
    denied_tools: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        allowed = frozenset(self.allowed_tools)
        denied = frozenset(self.denied_tools)
        if any(not isinstance(name, str) or not name.strip() for name in allowed | denied):
            raise ValueError("工具名称必须是非空字符串。")
        if allowed & denied:
            raise ValueError("同一工具不能同时出现在允许列表和拒绝列表。")
        object.__setattr__(self, "allowed_tools", allowed)
        object.__setattr__(self, "denied_tools", denied)


@dataclass(frozen=True, slots=True)
class ToolAuthorizationDecision:
    allowed: bool
    tool_name: str
    actor_role: ActorRole
    actor_id: UUID
    reason: str | None = None
    policy_version: str = "v1"


def _normalized_key(value: object) -> str:
    return str(value).lower().replace("_", "").replace("-", "")


def contains_subject_argument(value: object) -> bool:
    """递归检查工具参数是否携带客户/商家/主体选择字段。"""

    if isinstance(value, Mapping):
        for key, item in value.items():
            if _normalized_key(key) in _SUBJECT_ARGUMENT_KEYS:
                return True
            if contains_subject_argument(item):
                return True
        return False
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(contains_subject_argument(item) for item in value)
    return False


@dataclass(frozen=True, slots=True)
class ToolAuthorizer:
    """按代码注册表的白名单检查工具调用；不依赖模型提示词。"""

    policy: ToolPolicy
    policy_version: str = "v1"

    def __post_init__(self) -> None:
        if not self.policy_version.strip():
            raise ValueError("policy_version 不能为空。")

    def check(
        self,
        actor: ActorScope,
        tool_name: str,
        arguments: object,
    ) -> ToolAuthorizationDecision:
        if (
            not isinstance(tool_name, str)
            or not tool_name.strip()
            or tool_name not in self.policy.allowed_tools
            or tool_name in self.policy.denied_tools
        ):
            return ToolAuthorizationDecision(
                allowed=False,
                tool_name=str(tool_name),
                actor_role=actor.role,
                actor_id=actor.subject_id,
                reason="TOOL_NOT_ALLOWED",
                policy_version=self.policy_version,
            )
        if not isinstance(arguments, Mapping):
            return ToolAuthorizationDecision(
                allowed=False,
                tool_name=tool_name,
                actor_role=actor.role,
                actor_id=actor.subject_id,
                reason="TOOL_ARGUMENT_INVALID",
                policy_version=self.policy_version,
            )
        if contains_subject_argument(arguments):
            return ToolAuthorizationDecision(
                allowed=False,
                tool_name=tool_name,
                actor_role=actor.role,
                actor_id=actor.subject_id,
                reason="SUBJECT_ARGUMENT_NOT_ALLOWED",
                policy_version=self.policy_version,
            )
        return ToolAuthorizationDecision(
            allowed=True,
            tool_name=tool_name,
            actor_role=actor.role,
            actor_id=actor.subject_id,
            policy_version=self.policy_version,
        )

    def require(
        self,
        actor: ActorScope,
        tool_name: str,
        arguments: object,
    ) -> ToolAuthorizationDecision:
        decision = self.check(actor, tool_name, arguments)
        if not decision.allowed:
            detail = {
                "TOOL_NOT_ALLOWED": "该工具不在当前 Agent 的权限清单中。",
                "TOOL_ARGUMENT_INVALID": "工具参数必须是 JSON 对象。",
                "SUBJECT_ARGUMENT_NOT_ALLOWED": "工具参数不能指定客户或商家主体。",
            }.get(decision.reason or "", "工具调用未通过安全策略。")
            raise GuardrailError(decision.reason or "TOOL_NOT_ALLOWED", detail)
        return decision
