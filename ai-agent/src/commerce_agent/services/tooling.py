"""Agent 工具定义、代码白名单授权和执行上下文。"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from commerce_agent.clients import ActorLike, BackendClient
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import ActorScope, ToolAuthorizer, ToolPolicy
from commerce_agent.db.models import Conversation, Message
from commerce_agent.memory.service import MemoryService

# 明确拒绝的高危工具名：即使被误注册到允许列表之外，也不会通过授权。
DENIED_TOOL_NAMES = frozenset(
    {
        "approve_staged_change",
        "approve_change",
        "reject_staged_change",
        "reject_change",
        "apply_staged_change",
        "update_product",
        "delete_product",
        "update_inventory",
        "update_price",
        "create_payment",
        "pay",
    }
)


class ToolError(Exception):
    """工具执行阶段可安全返回给模型的业务错误。"""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass
class ToolOutcome:
    data: Any
    ui_blocks: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    cart: dict[str, Any] | None = None
    change: dict[str, Any] | None = None


@dataclass
class ToolCallResult:
    """一次工具执行的稳定结果；写工具的重复调用会复用同一结果。"""

    outcome: ToolOutcome | None = None
    error_code: str | None = None
    error_message: str | None = None

    @property
    def ok(self) -> bool:
        return self.error_code is None and self.outcome is not None


@dataclass
class ToolContext:
    actor: ActorLike
    conversation: Conversation
    user_message: Message
    backend: BackendClient
    settings: Settings
    memory_service: MemoryService | None
    now: Any
    seen_products: set[str] = field(default_factory=set)
    seen_variants: set[str] = field(default_factory=set)
    seen_orders: set[str] = field(default_factory=set)
    seen_changes: set[str] = field(default_factory=set)
    seen_marketing: set[str] = field(default_factory=set)
    seen_policies: set[str] = field(default_factory=set)
    seen_inventory: bool = False
    seen_analytics: bool = False
    analytics_range: tuple[str, str] | None = None
    write_cache: dict[str, ToolCallResult] = field(default_factory=dict)

    def remember_product(self, product: Mapping[str, Any]) -> None:
        product_id = product.get("id")
        if product_id is not None:
            self.seen_products.add(str(product_id))
        variants = product.get("variants")
        if isinstance(variants, list):
            for variant in variants:
                if isinstance(variant, Mapping) and variant.get("id") is not None:
                    self.seen_variants.add(str(variant["id"]))

    def remember_cart(self, cart: Mapping[str, Any]) -> None:
        items = cart.get("items")
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, Mapping):
                continue
            if item.get("productId") is not None:
                self.seen_products.add(str(item["productId"]))
            if item.get("variantId") is not None:
                self.seen_variants.add(str(item["variantId"]))


ToolHandler = Callable[[ToolContext, BaseModel], Awaitable[ToolOutcome]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: ToolHandler
    output_model: type[BaseModel] | None = None
    mutating: bool = False


async def _placeholder_tool(**kwargs: Any) -> str:
    """占位实现：运行时从不在 LangChain 内执行工具，只借用其 schema 绑定。"""

    return "handled"


class ToolRegistry:
    def __init__(self, specs: list[ToolSpec]) -> None:
        mapping: dict[str, ToolSpec] = {}
        for spec in specs:
            if spec.name in mapping:
                raise ValueError(f"工具名重复：{spec.name}")
            if spec.name in DENIED_TOOL_NAMES:
                raise ValueError(f"高危工具不能注册：{spec.name}")
            mapping[spec.name] = spec
        if not mapping:
            raise ValueError("工具注册表不能为空。")
        self._specs = mapping
        self._policy = ToolPolicy(
            allowed_tools=frozenset(mapping),
            denied_tools=DENIED_TOOL_NAMES,
        )

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._specs)

    def get(self, name: str) -> ToolSpec | None:
        return self._specs.get(name)

    def authorizer(self) -> ToolAuthorizer:
        return ToolAuthorizer(self._policy)

    def langchain_tools(self) -> list[BaseTool]:
        tools: list[BaseTool] = []
        for spec in self._specs.values():
            tools.append(
                StructuredTool.from_function(
                    coroutine=_placeholder_tool,
                    name=spec.name,
                    description=spec.description,
                    args_schema=spec.args_model,
                )
            )
        return tools


def actor_scope(actor: ActorLike) -> ActorScope:
    role = "customer" if actor.role == "customer" else "merchant"
    return ActorScope(role=role, subject_id=actor.actor_id)


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def idempotency_key_for(ctx: ToolContext, tool_name: str, arguments: Mapping[str, Any]) -> str:
    digest = sha256(stable_json({"tool": tool_name, "args": arguments}).encode()).hexdigest()[:16]
    return f"agent-{ctx.conversation.id}-{ctx.user_message.id}-{digest}"
