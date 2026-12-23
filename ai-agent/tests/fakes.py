"""测试用的假模型、假后端、假存储与固定数据。"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from langchain_core.messages import AIMessageChunk

from commerce_agent.clients import BackendError
from commerce_agent.db.models import Conversation, MemoryFact, Message, ProactiveAction
from commerce_agent.services.conversation_store import DuplicateClientMessageError
from commerce_agent.services.pagination import PageResult

CUSTOMER_ID = UUID("00000000-0000-0000-0000-000000000001")
MERCHANT_ID = UUID("00000000-0000-0000-0000-000000000002")
CONVERSATION_ID = UUID("70000000-0000-4000-8000-000000000001")
PRODUCT_ID = UUID("10000000-0000-4000-8000-000000000001")
VARIANT_ID = UUID("20000000-0000-4000-8000-000000000001")
USER_MESSAGE_ID = UUID("71000000-0000-4000-8000-000000000001")
BASE_TIME = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)  # 12:00 Asia/Shanghai，非静默时段


def make_conversation(
    *,
    channel: str = "shopping",
    conversation_id: UUID = CONVERSATION_ID,
    title: str | None = "测试会话",
    created_at: datetime = BASE_TIME,
    last_message_at: datetime | None = None,
) -> Conversation:
    return Conversation(
        id=conversation_id,
        channel=channel,
        customer_id=CUSTOMER_ID if channel == "shopping" else None,
        merchant_id=MERCHANT_ID if channel == "merchant" else None,
        title=title,
        status="ACTIVE",
        last_message_at=last_message_at,
        created_at=created_at,
        updated_at=created_at,
    )


def make_user_message(
    *,
    content: str = "帮我找一台咖啡机",
    conversation_id: UUID = CONVERSATION_ID,
    client_message_id: UUID | None = None,
    created_at: datetime = BASE_TIME,
) -> Message:
    return Message(
        id=USER_MESSAGE_ID,
        conversation_id=conversation_id,
        role="user",
        parts=[{"type": "text", "text": content}],
        meta={},
        client_message_id=client_message_id or uuid4(),
        created_at=created_at,
    )


def product_detail(
    *,
    price_minor: int = 159900,
    available: bool = True,
    title: str = "拾光 Signature 意式半自动咖啡机",
) -> dict[str, Any]:
    return {
        "id": str(PRODUCT_ID),
        "merchantId": str(MERCHANT_ID),
        "title": title,
        "category": "厨房电器",
        "description": "15 巴泵压，带蒸汽棒，适合家庭使用。",
        "attributes": {"brand": "拾光", "pressureBar": 15},
        "images": [
            {
                "url": "/media/products/coffee-machine.webp",
                "alt": "意式半自动咖啡机",
                "width": 682,
                "height": 512,
            }
        ],
        "variants": [
            {
                "id": str(VARIANT_ID),
                "sku": "SG-COF-001",
                "title": "哑光黑 · 15 巴",
                "attributes": {"color": "黑色"},
                "priceMinor": price_minor,
                "currency": "CNY",
                "available": available,
            }
        ],
        "store": {
            "id": str(MERCHANT_ID),
            "name": "拾光优选生活馆",
            "timezone": "Asia/Shanghai",
            "currency": "CNY",
        },
    }


def cart_data(*, empty: bool = False) -> dict[str, Any]:
    items = (
        []
        if empty
        else [
            {
                "id": "30000000-0000-4000-8000-000000000001",
                "variantId": str(VARIANT_ID),
                "productId": str(PRODUCT_ID),
                "productTitle": "拾光 Signature 意式半自动咖啡机",
                "variantTitle": "哑光黑 · 15 巴",
                "sku": "SG-COF-001",
                "attributes": {"color": "黑色"},
                "imageUrl": "/media/products/coffee-machine.webp",
                "unitPriceMinor": 159900,
                "currency": "CNY",
                "quantity": 1,
                "lineTotalMinor": 159900,
                "available": True,
                "availableQty": 20,
            }
        ]
    )
    total = 159900 if items else 0
    return {
        "customerId": str(CUSTOMER_ID),
        "merchantId": str(MERCHANT_ID),
        "items": items,
        "itemCount": len(items),
        "totalQuantity": len(items),
        "subtotalMinor": total,
        "discountMinor": 0,
        "totalMinor": total,
        "currency": "CNY",
        "promotion": None,
    }


def inventory_item(
    *,
    available_qty: int = 20,
    safety_stock: int = 5,
    price_minor: int = 159900,
    variant_id: UUID = VARIANT_ID,
    product_id: UUID = PRODUCT_ID,
) -> dict[str, Any]:
    return {
        "variantId": str(variant_id),
        "productId": str(product_id),
        "productTitle": "拾光 Signature 意式半自动咖啡机",
        "sku": "SG-COF-001",
        "variantTitle": "哑光黑 · 15 巴",
        "attributes": {"color": "黑色"},
        "priceMinor": price_minor,
        "currency": "CNY",
        "availableQty": available_qty,
        "safetyStock": safety_stock,
        "status": "ACTIVE",
        "version": 3,
    }


class FakeBackend:
    """可配置的后端内部 API 替身，记录调用但不访问网络。"""

    def __init__(
        self,
        *,
        consent: bool = True,
        timezone: str = "Asia/Shanghai",
        interests: list[dict[str, Any]] | None = None,
        inventory: list[dict[str, Any]] | None = None,
        product: dict[str, Any] | None = None,
        cart: dict[str, Any] | None = None,
        orders: list[dict[str, Any]] | None = None,
        analytics: Any = None,
        delete_missing: bool = False,
    ) -> None:
        self.consent = consent
        self.timezone = timezone
        self.interests = list(interests or [])
        self.inventory_items = list(inventory) if inventory is not None else [inventory_item()]
        self.product = product if product is not None else product_detail()
        self.cart = cart if cart is not None else cart_data()
        self.orders = list(orders or [])
        self.analytics = analytics
        self.delete_missing = delete_missing
        self.calls: list[dict[str, Any]] = []
        self.changes: list[dict[str, Any]] = []
        self.analytics_calls: list[tuple[str, str]] = []

    def _record(self, name: str, actor: Any, **kwargs: Any) -> None:
        self.calls.append(
            {
                "name": name,
                "role": getattr(actor, "role", None),
                "actorId": getattr(actor, "actor_id", None),
                **kwargs,
            }
        )

    async def search_products(
        self,
        actor: Any,
        *,
        q: str | None = None,
        category: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self._record("search_products", actor, q=q, category=category, limit=limit)
        product = self.product
        return {
            "items": [
                {
                    "id": product["id"],
                    "merchantId": product["merchantId"],
                    "title": product["title"],
                    "category": product["category"],
                    "description": product["description"],
                    "images": product["images"],
                    "minPriceMinor": product["variants"][0]["priceMinor"],
                    "maxPriceMinor": product["variants"][0]["priceMinor"],
                    "currency": product["variants"][0]["currency"],
                }
            ],
            "nextCursor": None,
        }

    async def get_product(self, actor: Any, product_id: UUID) -> dict[str, Any]:
        self._record("get_product", actor, productId=str(product_id))
        if self.delete_missing or str(product_id) != self.product["id"]:
            raise BackendError(404, "NOT_FOUND")
        return copy.deepcopy(self.product)

    async def get_customer_context(self, actor: Any, customer_id: UUID) -> dict[str, Any]:
        self._record("get_customer_context", actor, customerId=str(customer_id))
        return {
            "customerId": str(customer_id),
            "merchantId": str(MERCHANT_ID),
            "displayName": "林小满",
            "locale": "zh-CN",
            "timezone": self.timezone,
            "consent": {
                "purpose": "proactive_outreach",
                "channel": "in_app",
                "granted": self.consent,
                "updatedAt": None,
            },
        }

    async def get_cart(self, actor: Any, customer_id: UUID) -> dict[str, Any]:
        self._record("get_cart", actor, customerId=str(customer_id))
        return copy.deepcopy(self.cart)

    async def add_cart_item(
        self, actor: Any, customer_id: UUID, *, variant_id: UUID, quantity: int
    ) -> dict[str, Any]:
        self._record("add_cart_item", actor, variantId=str(variant_id), quantity=quantity)
        if not self.cart["items"]:
            self.cart = cart_data()
        self.cart["items"][0]["quantity"] += quantity
        return copy.deepcopy(self.cart)

    async def list_orders(
        self,
        actor: Any,
        customer_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self._record("list_orders", actor, customerId=str(customer_id))
        return {"items": copy.deepcopy(self.orders), "nextCursor": None}

    async def get_order(self, actor: Any, order_id: UUID) -> dict[str, Any]:
        self._record("get_order", actor, orderId=str(order_id))
        for order in self.orders:
            if str(order.get("id")) == str(order_id):
                return copy.deepcopy(order)
        raise BackendError(404, "NOT_FOUND")

    async def checkout_handoff(self, actor: Any, customer_id: UUID) -> dict[str, Any]:
        self._record("checkout_handoff", actor, customerId=str(customer_id))
        return {"checkoutUrl": "http://localhost:5173/checkout"}

    async def get_merchant_context(self, actor: Any, merchant_id: UUID) -> dict[str, Any]:
        self._record("get_merchant_context", actor, merchantId=str(merchant_id))
        return {
            "merchantId": str(merchant_id),
            "name": "拾光优选生活馆",
            "timezone": self.timezone,
            "currency": "CNY",
            "policies": [],
        }

    async def list_inventory(
        self,
        actor: Any,
        merchant_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self._record("list_inventory", actor, merchantId=str(merchant_id))
        return {"items": copy.deepcopy(self.inventory_items), "nextCursor": None}

    async def list_changes(
        self,
        actor: Any,
        merchant_id: UUID,
        *,
        status: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self._record("list_changes", actor, merchantId=str(merchant_id), status=status)
        items = [
            change for change in self.changes if status is None or change.get("status") == status
        ]
        return {"items": copy.deepcopy(items), "nextCursor": None}

    async def get_change(self, actor: Any, merchant_id: UUID, change_id: UUID) -> dict[str, Any]:
        self._record(
            "get_change",
            actor,
            merchantId=str(merchant_id),
            changeId=str(change_id),
        )
        for change in self.changes:
            if str(change.get("id")) == str(change_id):
                return copy.deepcopy(change)
        raise BackendError(404, "NOT_FOUND")

    async def get_interests(
        self,
        *,
        variant_id: UUID,
        since_iso: str,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {"name": "get_interests", "variantId": str(variant_id), "since": since_iso}
        )
        return {"items": copy.deepcopy(self.interests), "nextCursor": None}

    async def get_analytics_overview(
        self, actor: Any, merchant_id: UUID, *, from_iso: str, to_iso: str
    ) -> dict[str, Any]:
        self._record("get_analytics_overview", actor, from_iso=from_iso, to_iso=to_iso)
        self.analytics_calls.append((from_iso, to_iso))
        if callable(self.analytics):
            return self.analytics(from_iso, to_iso)
        if isinstance(self.analytics, dict):
            return copy.deepcopy(self.analytics)
        return {
            "merchantId": str(merchant_id),
            "from": from_iso,
            "to": to_iso,
            "timezone": "Asia/Shanghai",
            "currency": "CNY",
            "metrics": {
                "gmvMinor": 0,
                "orderCount": 0,
                "unitsSold": 0,
                "lowStockVariantCount": 0,
                "pendingChangeCount": 0,
                "activePromotionCount": 0,
                "activeCampaignCount": 0,
            },
            "definitions": [],
        }

    async def create_change(
        self,
        actor: Any,
        merchant_id: UUID,
        *,
        change_type: str,
        target_type: str,
        proposed_payload: dict[str, Any],
        rationale: str,
        target_id: UUID | None,
        base_version: int | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        self._record(
            "create_change",
            actor,
            changeType=change_type,
            targetType=target_type,
            targetId=str(target_id) if target_id else None,
            baseVersion=base_version,
            idempotencyKey=idempotency_key,
        )
        change = {
            "id": str(uuid4()),
            "merchantId": str(merchant_id),
            "changeType": change_type,
            "targetType": target_type,
            "targetId": str(target_id) if target_id else None,
            "rationale": rationale,
            "status": "PENDING",
            "requestedByType": "AGENT",
            "requestedById": str(merchant_id),
            "idempotencyKey": idempotency_key,
            "baseVersion": base_version,
            "proposedPayload": proposed_payload,
            "currentTarget": None,
            "diff": [],
        }
        self.changes.append(change)
        return copy.deepcopy(change)


class FakeConversationStore:
    def __init__(
        self,
        conversation: Conversation | None = None,
        messages: list[Message] | None = None,
    ) -> None:
        self.conversation = conversation or make_conversation()
        self.messages = list(messages or [])
        self.commits = 0
        self.assistant_messages: list[Message] = []

    async def recent_messages(
        self,
        conversation_id: UUID,
        *,
        limit: int,
        exclude_message_id: UUID | None = None,
    ) -> list[Message]:
        rows = [
            message
            for message in self.messages
            if message.conversation_id == conversation_id and message.id != exclude_message_id
        ]
        return rows[-limit:] if limit > 0 else []

    async def add_assistant_message(
        self,
        conversation: Conversation,
        *,
        parts: list[dict[str, object]],
        meta: dict[str, object],
        created_at: datetime,
    ) -> Message:
        message = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            role="assistant",
            parts=parts,
            meta=meta,
            client_message_id=None,
            created_at=created_at,
        )
        self.messages.append(message)
        self.assistant_messages.append(message)
        conversation.last_message_at = created_at
        return message

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None

    # --- route helpers ---------------------------------------------------

    async def create_conversation(self, actor: Any, channel: str) -> Conversation:
        conversation = make_conversation(
            channel=channel,
            conversation_id=uuid4(),
            title=None,
            created_at=datetime.now(UTC),
        )
        if actor.role == "customer":
            conversation.customer_id = actor.actor_id
            conversation.merchant_id = None
        else:
            conversation.merchant_id = actor.actor_id
            conversation.customer_id = None
        self.conversation = conversation
        return conversation

    async def list_conversations(
        self, actor: Any, *, channel: str | None, limit: int, cursor: str | None
    ) -> PageResult:
        conversation = self.conversation
        owned = (actor.role == "customer" and conversation.customer_id == actor.actor_id) or (
            actor.role == "merchant" and conversation.merchant_id == actor.actor_id
        )
        if not owned or (channel is not None and conversation.channel != channel):
            return PageResult(items=[], next_cursor=None)
        return PageResult(items=[conversation], next_cursor=None)

    async def get_owned(self, conversation_id: UUID, actor: Any) -> Conversation | None:
        conversation = self.conversation
        if conversation is None or conversation.id != conversation_id:
            return None
        if actor.role == "customer":
            return conversation if conversation.customer_id == actor.actor_id else None
        return conversation if conversation.merchant_id == actor.actor_id else None

    async def list_messages(
        self, conversation_id: UUID, *, limit: int, cursor: str | None
    ) -> PageResult:
        rows = [message for message in self.messages if message.conversation_id == conversation_id]
        return PageResult(items=list(reversed(rows))[:limit], next_cursor=None)

    async def find_message_by_client_id(
        self, conversation_id: UUID, client_message_id: UUID
    ) -> Message | None:
        for message in self.messages:
            if (
                message.conversation_id == conversation_id
                and message.client_message_id == client_message_id
            ):
                return message
        return None

    async def add_user_message(
        self,
        conversation: Conversation,
        *,
        content: str,
        client_message_id: UUID,
        created_at: datetime,
    ) -> Message:
        if await self.find_message_by_client_id(conversation.id, client_message_id):
            raise DuplicateClientMessageError()
        message = Message(
            id=uuid4(),
            conversation_id=conversation.id,
            role="user",
            parts=[{"type": "text", "text": content}],
            meta={},
            client_message_id=client_message_id,
            created_at=created_at,
        )
        self.messages.append(message)
        conversation.last_message_at = created_at
        return message


class FakeMemoryStore:
    def __init__(self, facts: list[MemoryFact] | None = None) -> None:
        self.facts = list(facts or [])
        self.commits = 0

    async def list_active(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        now: datetime,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        items = [
            fact
            for fact in self.facts
            if fact.subject_type == subject_type
            and fact.subject_id == subject_id
            and fact.status == "ACTIVE"
        ]
        return PageResult(items=items[:limit], next_cursor=None)

    async def list_for_context(
        self, subject_type: str, subject_id: UUID, *, now: datetime, limit: int = 30
    ) -> list[MemoryFact]:
        return [
            fact
            for fact in self.facts
            if fact.subject_type == subject_type
            and fact.subject_id == subject_id
            and fact.status == "ACTIVE"
        ][:limit]

    async def get_owned(
        self, fact_id: UUID, subject_type: str, subject_id: UUID
    ) -> MemoryFact | None:
        for fact in self.facts:
            if (
                fact.id == fact_id
                and fact.subject_type == subject_type
                and fact.subject_id == subject_id
            ):
                return fact
        return None

    async def upsert_fact(
        self,
        *,
        subject_type: str,
        subject_id: UUID,
        fact_key: str,
        value: dict[str, object],
        confidence: float,
        source_type: str,
        source_id: UUID,
        sensitivity: str,
        now: datetime,
    ) -> str:
        existing = next(
            (
                fact
                for fact in self.facts
                if fact.subject_type == subject_type
                and fact.subject_id == subject_id
                and fact.fact_key == fact_key
                and fact.status == "ACTIVE"
            ),
            None,
        )
        if existing is not None and existing.value == value:
            return "unchanged"
        if existing is not None:
            existing.status = "INVALIDATED"
        fact = MemoryFact(
            id=uuid4(),
            subject_type=subject_type,
            subject_id=subject_id,
            fact_key=fact_key,
            value=value,
            confidence=Decimal(str(confidence)),
            source_type=source_type,
            source_id=source_id,
            status="ACTIVE",
            sensitivity=sensitivity,
            expires_at=None,
            created_at=now,
            updated_at=now,
        )
        self.facts.append(fact)
        return "replaced" if existing is not None else "created"

    async def mark_deleted(self, fact: MemoryFact, *, now: datetime) -> None:
        fact.status = "DELETED"
        fact.updated_at = now

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


class FakeMemoryService:
    def __init__(self, facts: list[dict[str, Any]] | None = None, *, fail: bool = False) -> None:
        self.facts = list(facts or [])
        self.fail = fail
        self.extracted: list[tuple[str, str, UUID]] = []
        self.commits = 0
        self.rollbacks = 0
        self.context_calls = 0

    async def context_facts(self, actor: Any) -> list[dict[str, Any]]:
        self.context_calls += 1
        return list(self.facts)

    async def extract_after_message(
        self, actor: Any, content: str, source_message_id: UUID
    ) -> list[str]:
        self.extracted.append((actor.role, content, source_message_id))
        if self.fail:
            raise RuntimeError("extract failed")
        return []

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def list_for_actor(self, actor: Any, *, limit: int, cursor: str | None) -> PageResult:
        return PageResult(items=[], next_cursor=None)

    async def delete(self, actor: Any, fact_id: UUID) -> None:
        return None


class FakeProactiveStore:
    def __init__(
        self,
        actions: list[ProactiveAction] | None = None,
        *,
        merchant_ids: list[UUID] | None = None,
    ) -> None:
        self.processed: dict[UUID, dict[str, Any]] = {}
        self.actions = list(actions or [])
        self.commits = 0
        self._merchant_ids = list(merchant_ids or [])

    async def record_event(
        self, event_id: UUID, event_type: str, outcome: str, *, now: datetime
    ) -> bool:
        if event_id in self.processed:
            return False
        self.processed[event_id] = {
            "event_type": event_type,
            "outcome": outcome,
            "processed_at": now,
        }
        return True

    async def update_event_outcome(self, event_id: UUID, outcome: str, *, now: datetime) -> None:
        if event_id in self.processed:
            self.processed[event_id]["outcome"] = outcome
            self.processed[event_id]["processed_at"] = now

    async def dedupe_key_exists(self, dedupe_key: str) -> bool:
        return any(action.dedupe_key == dedupe_key for action in self.actions)

    async def add_action(self, action: ProactiveAction) -> tuple[ProactiveAction, bool]:
        for existing in self.actions:
            if existing.dedupe_key == action.dedupe_key:
                return existing, False
        if action.id is None:
            action.id = uuid4()
        self.actions.append(action)
        return action, True

    async def delivered_times_since(
        self, subject_type: str, subject_id: UUID, since: datetime
    ) -> tuple[datetime, ...]:
        return tuple(
            action.delivered_at
            for action in self.actions
            if action.subject_type == subject_type
            and action.subject_id == subject_id
            and action.status in {"DELIVERED", "ACKED", "DISMISSED"}
            and action.delivered_at is not None
            and action.delivered_at > since
        )

    async def list_actions_for_subject(
        self, subject_type: str, subject_id: UUID, *, statuses: tuple[str, ...]
    ) -> list[ProactiveAction]:
        return [
            action
            for action in self.actions
            if action.subject_type == subject_type
            and action.subject_id == subject_id
            and action.status in statuses
        ]

    async def due_scheduled(self, now: datetime, *, limit: int = 100) -> list[ProactiveAction]:
        due = [
            action
            for action in self.actions
            if action.status == "SCHEDULED"
            and action.scheduled_at is not None
            and action.scheduled_at <= now
        ]
        due.sort(key=lambda action: (action.scheduled_at, str(action.id)))
        return due[:limit]

    async def known_merchant_ids(self) -> list[UUID]:
        ids = {action.subject_id for action in self.actions if action.subject_type == "MERCHANT"}
        ids.update(self._merchant_ids)
        return sorted(ids)

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None

    async def get_action_owned(
        self, action_id: UUID, subject_type: str, subject_id: UUID
    ) -> ProactiveAction | None:
        for action in self.actions:
            if (
                action.id == action_id
                and action.subject_type == subject_type
                and action.subject_id == subject_id
            ):
                return action
        return None

    async def list_delivered(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        now: datetime,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        items = [
            action
            for action in self.actions
            if action.subject_type == subject_type
            and action.subject_id == subject_id
            and action.status == "DELIVERED"
        ]
        return PageResult(items=items[:limit], next_cursor=None)


class FakeBoundModel:
    def __init__(self, turns: list[Any]) -> None:
        self._turns = list(turns)
        self.calls: list[list[Any]] = []

    async def astream(self, messages: list[Any]):
        self.calls.append(list(messages))
        if not self._turns:
            raise AssertionError("fake model 没有更多预设回合。")
        turn = self._turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        for chunk in turn:
            yield chunk


class FakeLLM:
    provider = "fake"
    model_name = "fake-model"

    def __init__(self, turns: list[Any]) -> None:
        self._turns = list(turns)
        self.bound: FakeBoundModel | None = None
        self.tools: list[Any] = []

    def bind_tools(self, tools: list[Any]) -> FakeBoundModel:
        self.tools = list(tools)
        self.bound = FakeBoundModel(self._turns)
        return self.bound


class StubProactiveEngine:
    def __init__(self) -> None:
        self.events: list[Any] = []
        self.commits = 0
        self.rollbacks = 0
        self.fail = False

    async def accept_event(self, envelope: Any) -> str:
        if self.fail:
            from commerce_agent.clients import BackendUnavailable

            raise BackendUnavailable()
        self.events.append(envelope)
        return "processed"

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class StubRuntime:
    """路由测试用的会话运行时替身。"""

    def __init__(self, role: str = "customer") -> None:
        self.role = role
        self.calls: list[dict[str, Any]] = []
        self.agent = SimpleNamespace(role=role)

    def agent_for(self, channel: str) -> Any:
        return self.agent

    async def stream_turn(self, **kwargs: Any):
        self.calls.append(kwargs)
        yield 'event: text_delta\ndata: {"delta":"好的"}\n\n'
        yield (
            'event: turn_complete\ndata: {"messageId":"71000000-0000-4000-8000-0000000000ff",'
            '"finishReason":"stop","usage":{"inputTokens":1,"outputTokens":1}}\n\n'
        )


def text_chunks(text: str) -> list[AIMessageChunk]:
    return [AIMessageChunk(content=text)]


def tool_call_chunk(
    name: str, arguments: dict[str, Any], *, call_id: str = "call_1", text: str = ""
) -> AIMessageChunk:
    return AIMessageChunk(
        content=text,
        tool_calls=[
            {
                "name": name,
                "args": arguments,
                "id": call_id,
                "type": "tool_call",
            }
        ],
    )


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        if event:
            events.append((event, json.loads("\n".join(data_lines))))
    return events


def make_analytics(
    from_iso: str,
    to_iso: str,
    *,
    gmv_minor: int = 0,
    order_count: int = 0,
) -> dict[str, Any]:
    return {
        "merchantId": str(MERCHANT_ID),
        "from": from_iso,
        "to": to_iso,
        "timezone": "Asia/Shanghai",
        "currency": "CNY",
        "metrics": {
            "gmvMinor": gmv_minor,
            "orderCount": order_count,
            "unitsSold": 0,
            "lowStockVariantCount": 0,
            "pendingChangeCount": 0,
            "activePromotionCount": 0,
            "activeCampaignCount": 0,
        },
        "definitions": [],
    }


def make_fact(
    *,
    subject_type: str = "CUSTOMER",
    subject_id: UUID | None = None,
    fact_key: str = "budget_max_minor",
    value: dict[str, Any] | None = None,
    status: str = "ACTIVE",
) -> MemoryFact:
    return MemoryFact(
        id=uuid4(),
        subject_type=subject_type,
        subject_id=subject_id or (CUSTOMER_ID if subject_type == "CUSTOMER" else MERCHANT_ID),
        fact_key=fact_key,
        value=value or {"amountMinor": 200000, "currency": "CNY"},
        confidence=Decimal("0.9"),
        source_type="MESSAGE",
        source_id=uuid4(),
        status=status,
        sensitivity="LOW",
        expires_at=None,
        created_at=BASE_TIME,
        updated_at=BASE_TIME,
    )


def make_action(
    *,
    trigger_type: str = "PRICE_DROP",
    subject_type: str = "CUSTOMER",
    subject_id: UUID | None = None,
    status: str = "DELIVERED",
    delivered_at: datetime | None = None,
    title: str = "测试动作",
    dedupe_key: str | None = None,
) -> ProactiveAction:
    return ProactiveAction(
        id=uuid4(),
        subject_type=subject_type,
        subject_id=subject_id or (CUSTOMER_ID if subject_type == "CUSTOMER" else MERCHANT_ID),
        trigger_type=trigger_type,
        dedupe_key=dedupe_key or f"test:{uuid4()}",
        status=status,
        title=title,
        body="测试正文",
        payload={},
        deep_link="/products/10000000-0000-4000-8000-000000000001",
        policy_version="v1",
        reason=None,
        scheduled_at=None,
        delivered_at=delivered_at,
        expires_at=None,
        created_at=BASE_TIME,
        updated_at=BASE_TIME,
    )
