"""主动触达引擎（T-12），支持注册规则评估器（T-13 商家规则）。

事件驱动评估 + 基于时间的扫描：所有动作在生成前和送达前都经过 T-14
`ProactivePolicy.evaluate`，事实在送达前重新读取后端。首版调度是单进程定时任务，
多实例部署前需要把调度迁移到共享队列/数据库锁。商家规则不在本模块硬编码，
由 `agents.merchant.proactive` 通过 `register_evaluator` / `register_content_builder` 接入。
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from commerce_agent.clients import (
    BackendActor,
    BackendClient,
    BackendError,
    BackendUnavailable,
)
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import (
    GuardrailError,
    sanitize_untrusted_text,
    validate_display_url,
)
from commerce_agent.core.policies import (
    PolicyReason,
    ProactiveCandidate,
    ProactivePolicy,
)
from commerce_agent.db.models import ProactiveAction
from commerce_agent.proactive.store import ProactiveStore
from commerce_agent.schemas.events import EventEnvelope
from commerce_agent.services.presentation import choose_variant
from commerce_agent.services.timefmt import format_money, iso_utc, utcnow

_LOGGER = logging.getLogger("commerce_agent.proactive")

SubjectType = Literal["CUSTOMER", "MERCHANT"]


class IgnoredEvent(Exception):
    """事件数据无法或不需要处理；会记录到 processed_events 且不会重试。"""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class ContentResolved(Exception):
    """送达前重新读取事实发现动作不再成立。"""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# 客户侧规则沿用内部旧名称；外部评估器使用公开的 ContentResolved。
_Resolved = ContentResolved


@dataclass(frozen=True, slots=True)
class PolicyContext:
    customer_opt_in: bool
    merchant_notifications_enabled: bool
    timezone: str


@dataclass(frozen=True, slots=True)
class DeliveryContent:
    title: str
    body: str
    payload: dict[str, Any]
    deep_link: str
    expires_at: datetime
    observed_at: datetime


ContentBuilder = Callable[[Any, ProactiveAction, datetime], Awaitable[DeliveryContent]]


class ProactiveEvaluator(Protocol):
    """可注册的主动规则评估器；T-13 的商家规则通过该协议接入。"""

    async def on_event(
        self, engine: ProactiveEngine, envelope: EventEnvelope, now: datetime
    ) -> None: ...

    async def scan(self, engine: ProactiveEngine, merchant_id: UUID, now: datetime) -> int: ...


def _safe_timezone(value: Any) -> str:
    if isinstance(value, str) and value:
        try:
            ZoneInfo(value)
            return value
        except ZoneInfoNotFoundError:
            pass
    return "UTC"


def _uuid_or_none(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


def _required_uuid(value: Any, field: str) -> UUID:
    parsed = _uuid_or_none(value)
    if parsed is None:
        raise IgnoredEvent(f"missing_{field}")
    return parsed


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def _safe_title(value: Any, *, max_chars: int = 80) -> str:
    if not isinstance(value, str) or not value.strip():
        return "商品"
    return sanitize_untrusted_text(value.strip(), max_chars=max_chars)


class ProactiveEngine:
    def __init__(
        self,
        *,
        store: ProactiveStore,
        backend: BackendClient,
        settings: Settings,
        clock=utcnow,
    ) -> None:
        self._store = store
        self._backend = backend
        self._settings = settings
        self._clock = clock
        self._policy = ProactivePolicy(settings.proactive_policy_config())
        self._evaluators: list[ProactiveEvaluator] = []
        self._content_builders: dict[str, ContentBuilder] = {}

    # --- rule registration ------------------------------------------------

    def register_evaluator(self, evaluator: ProactiveEvaluator) -> None:
        self._evaluators.append(evaluator)

    def register_content_builder(self, trigger_type: str, builder: ContentBuilder) -> None:
        self._content_builders[trigger_type] = builder

    # --- clock & actor helpers -------------------------------------------

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("clock 必须返回带时区的时间。")
        return now.astimezone(UTC)

    @staticmethod
    def _date(now: datetime) -> str:
        return now.astimezone(UTC).strftime("%Y-%m-%d")

    @staticmethod
    def _customer_actor(customer_id: UUID) -> BackendActor:
        return BackendActor(role="customer", actor_id=customer_id)

    @staticmethod
    def _merchant_actor(merchant_id: UUID) -> BackendActor:
        return BackendActor(role="merchant", actor_id=merchant_id)

    def _customer_ttl(self) -> timedelta:
        return timedelta(hours=self._settings.proactive_customer_action_ttl_hours)

    async def commit(self) -> None:
        await self._store.commit()

    async def rollback(self) -> None:
        await self._store.rollback()

    # --- event intake -----------------------------------------------------

    async def accept_event(self, envelope: EventEnvelope) -> str:
        """写入去重记录并处理事件；返回结果摘要。

        未知/业务无效事件会写入 `processed_events.outcome` 并返回 202；
        后端暂时不可用会抛出 `BackendUnavailable`，由路由返回 503 让 outbox 重试。
        """

        now = self._now()
        inserted = await self._store.record_event(
            envelope.eventId, envelope.type, "received", now=now
        )
        if not inserted:
            return "duplicate"
        try:
            outcome = await self._dispatch(envelope, now)
            await self._notify_evaluators(envelope, now)
        except IgnoredEvent as exc:
            outcome = f"ignored:{exc.reason}"
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            outcome = f"ignored:backend_{exc.code.lower()}"
        except GuardrailError as exc:
            outcome = f"ignored:{exc.code.lower()}"
        except (ValueError, KeyError, TypeError) as exc:
            _LOGGER.warning(
                "event_invalid_data",
                extra={"eventType": envelope.type, "errorType": type(exc).__name__},
            )
            outcome = "ignored:invalid_data"
        await self._store.update_event_outcome(envelope.eventId, outcome, now=now)
        _LOGGER.info(
            "event_processed",
            extra={
                "eventType": envelope.type,
                "reason": outcome,
                "traceId": envelope.traceId,
            },
        )
        return outcome

    async def _notify_evaluators(self, envelope: EventEnvelope, now: datetime) -> None:
        for evaluator in self._evaluators:
            try:
                await evaluator.on_event(self, envelope, now)
            except BackendError as exc:
                _LOGGER.warning(
                    "proactive_evaluator_event_deferred",
                    extra={"reason": exc.code},
                )
            except Exception as exc:  # noqa: BLE001 - 评估器失败不影响已接收事件
                _LOGGER.warning(
                    "proactive_evaluator_event_failed",
                    extra={"errorType": type(exc).__name__},
                )

    async def _dispatch(self, envelope: EventEnvelope, now: datetime) -> str:
        event_type = envelope.type
        if event_type == "behavior.event.recorded":
            return await self._on_behavior(envelope, now)
        if event_type == "cart.updated":
            return await self._on_cart_updated(envelope, now)
        if event_type == "order.placed":
            return await self._on_order_placed(envelope, now)
        if event_type == "price.changed":
            return await self._on_price_changed(envelope, now)
        if event_type == "inventory.level.changed":
            return await self._on_inventory_level_changed(envelope, now)
        if event_type == "customer.consent.updated":
            return await self._on_consent_updated(envelope, now)
        if event_type == "promotion.activated":
            # 不做无差别促销群发；商家可自行在对话中查询活动。
            return "ignored:promotion_broadcast_not_enabled"
        return "ignored:unknown_type"

    # --- policy context ---------------------------------------------------

    async def _policy_context(self, subject_type: str, subject_id: UUID) -> PolicyContext | None:
        try:
            if subject_type == "CUSTOMER":
                actor = self._customer_actor(subject_id)
                context = await self._backend.get_customer_context(actor, subject_id)
                consent = context.get("consent") if isinstance(context, dict) else None
                consent = consent if isinstance(consent, dict) else {}
                opt_in = (
                    consent.get("granted") is True
                    and consent.get("purpose") == "proactive_outreach"
                    and consent.get("channel") == "in_app"
                )
                return PolicyContext(
                    customer_opt_in=opt_in,
                    merchant_notifications_enabled=False,
                    timezone=_safe_timezone(
                        context.get("timezone") if isinstance(context, dict) else None
                    ),
                )
            actor = self._merchant_actor(subject_id)
            context = await self._backend.get_merchant_context(actor, subject_id)
            return PolicyContext(
                customer_opt_in=False,
                merchant_notifications_enabled=self._settings.proactive_merchant_notifications_enabled,
                timezone=_safe_timezone(
                    context.get("timezone") if isinstance(context, dict) else None
                ),
            )
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            return None

    # --- action creation / delivery --------------------------------------

    async def _create_action(
        self,
        *,
        subject_type: SubjectType,
        subject_id: UUID,
        trigger_type: str,
        dedupe_key: str,
        title: str,
        body: str,
        payload: dict[str, Any],
        deep_link: str,
        scheduled_at: datetime,
        expires_at: datetime,
        fact_observed_at: datetime,
        now: datetime,
        context: PolicyContext,
    ) -> ProactiveAction | None:
        if await self._store.dedupe_key_exists(dedupe_key):
            return None
        validate_display_url(deep_link)
        sent_times = await self._store.delivered_times_since(
            subject_type,
            subject_id,
            now - self._policy.config.frequency_window,
        )
        candidate = ProactiveCandidate(
            subject_type=subject_type,
            trigger_type=trigger_type,
            now=now,
            channel="in_app",
            timezone=context.timezone,
            customer_opt_in=context.customer_opt_in,
            merchant_notifications_enabled=context.merchant_notifications_enabled,
            sent_times=sent_times,
            dedupe_key=dedupe_key,
            existing_dedupe_keys=frozenset(),
            expires_at=expires_at,
            fact_observed_at=fact_observed_at,
            subject_id=subject_id,
        )
        decision = self._policy.evaluate(candidate)
        suppressed = not decision.allowed
        action = ProactiveAction(
            subject_type=subject_type,
            subject_id=subject_id,
            trigger_type=trigger_type,
            dedupe_key=dedupe_key,
            status="SUPPRESSED" if suppressed else "SCHEDULED",
            title=title,
            body=body,
            payload=payload,
            deep_link=deep_link,
            policy_version=decision.policy_version,
            reason=decision.reason.value if decision.reason is not None else None,
            scheduled_at=None if suppressed else scheduled_at,
            delivered_at=None,
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        saved, _created = await self._store.add_action(action)
        if suppressed:
            _LOGGER.info(
                "proactive_action_suppressed",
                extra={
                    "triggerType": trigger_type,
                    "reason": decision.reason.value if decision.reason else "POLICY",
                    "policyVersion": decision.policy_version,
                },
            )
        return saved

    async def _deliver(self, action: ProactiveAction, now: datetime) -> None:
        if action.status != "SCHEDULED":
            return
        if action.expires_at is not None and now >= action.expires_at:
            self._mark(action, "EXPIRED", "ACTION_EXPIRED", now)
            return
        # 事件中的价格/库存只用于候选判断；送达内容必须基于后端最新事实重建。
        try:
            content = await self._build_delivery_content(action, now)
        except _Resolved as exc:
            self._mark(action, "SUPPRESSED", exc.reason, now)
            return
        except BackendError as exc:
            if exc.status_code < 500:
                self._mark(action, "SUPPRESSED", "FACT_MISSING", now)
                return
            raise

        # 创建动作时已检查一次；送达前再取最新同意状态、时区和频控数据，避免状态变化被忽略。
        context = await self._policy_context(action.subject_type, action.subject_id)
        if context is None:
            self._mark(action, "SUPPRESSED", "SUBJECT_UNAVAILABLE", now)
            return
        sent_times = await self._store.delivered_times_since(
            action.subject_type,
            action.subject_id,
            now - self._policy.config.frequency_window,
        )
        candidate = ProactiveCandidate(
            subject_type=action.subject_type,
            trigger_type=action.trigger_type,
            now=now,
            channel="in_app",
            timezone=context.timezone,
            customer_opt_in=context.customer_opt_in,
            merchant_notifications_enabled=context.merchant_notifications_enabled,
            sent_times=sent_times,
            dedupe_key=action.dedupe_key,
            existing_dedupe_keys=frozenset(),
            expires_at=content.expires_at,
            fact_observed_at=content.observed_at,
            subject_id=action.subject_id,
        )
        decision = self._policy.evaluate(candidate)
        if not decision.allowed:
            status = "EXPIRED" if decision.reason == PolicyReason.ACTION_EXPIRED else "SUPPRESSED"
            self._mark(
                action,
                status,
                decision.reason.value if decision.reason is not None else "POLICY",
                now,
            )
            action.policy_version = decision.policy_version
            _LOGGER.info(
                "proactive_action_suppressed",
                extra={
                    "triggerType": action.trigger_type,
                    "reason": action.reason,
                    "policyVersion": decision.policy_version,
                },
            )
            return

        action.title = content.title
        action.body = content.body
        action.payload = content.payload
        action.deep_link = content.deep_link
        action.expires_at = content.expires_at
        action.status = "DELIVERED"
        action.delivered_at = now
        action.reason = None
        action.policy_version = decision.policy_version
        action.updated_at = now

    @staticmethod
    def _mark(action: ProactiveAction, status: str, reason: str | None, now: datetime) -> None:
        action.status = status
        action.reason = reason
        action.updated_at = now

    @staticmethod
    def _outcome(action: ProactiveAction | None) -> str:
        if action is None:
            return "duplicate"
        if action.status == "DELIVERED":
            return "delivered"
        if action.status == "SCHEDULED":
            return "scheduled"
        if action.status == "SUPPRESSED":
            return f"suppressed:{action.reason or 'POLICY'}"
        return action.status.lower()

    # --- customer event handlers -----------------------------------------

    async def _on_behavior(self, envelope: EventEnvelope, now: datetime) -> str:
        customer_id = envelope.subject.customerId
        if customer_id is None:
            raise IgnoredEvent("missing_customer")
        data = envelope.data
        event_type = data.get("eventType")
        if event_type == "product_viewed":
            product_id = _required_uuid(data.get("productId"), "productId")
            variant_id = _uuid_or_none(data.get("variantId"))
            context = await self._policy_context("CUSTOMER", customer_id)
            if context is None:
                return "ignored:subject_not_found"
            dedupe = f"browse_follow_up:{customer_id}:{variant_id or product_id}:{self._date(now)}"
            scheduled_at = now + timedelta(
                minutes=self._settings.proactive_browse_followup_delay_minutes
            )
            action = await self._create_action(
                subject_type="CUSTOMER",
                subject_id=customer_id,
                trigger_type="BROWSE_FOLLOW_UP",
                dedupe_key=dedupe,
                title="你最近看过的商品",
                body="还在考虑吗？可以回来再看看。",
                payload={
                    "productId": str(product_id),
                    "variantId": str(variant_id) if variant_id else None,
                },
                deep_link=f"/products/{product_id}",
                scheduled_at=scheduled_at,
                expires_at=scheduled_at + self._customer_ttl(),
                fact_observed_at=envelope.occurredAt,
                now=now,
                context=context,
            )
            return self._outcome(action)
        if event_type == "cart_item_added":
            variant_id = _uuid_or_none(data.get("variantId"))
            product_id = _uuid_or_none(data.get("productId"))
            cancelled = await self._cancel_scheduled(
                "CUSTOMER",
                customer_id,
                ("BROWSE_FOLLOW_UP",),
                "CART_ITEM_ADDED",
                now,
                product_id=str(product_id) if product_id else None,
                variant_id=str(variant_id) if variant_id else None,
            )
            return f"processed:cancelled={cancelled}"
        return "ignored:behavior_event_type"

    async def _on_cart_updated(self, envelope: EventEnvelope, now: datetime) -> str:
        customer_id = envelope.subject.customerId
        if customer_id is None:
            raise IgnoredEvent("missing_customer")
        data = envelope.data
        reason = data.get("reason")
        item_count = _int_or_none(data.get("itemCount"))
        if reason == "ORDER_PLACED" or (item_count is not None and item_count <= 0):
            cancelled = await self._cancel_scheduled(
                "CUSTOMER",
                customer_id,
                ("ABANDONED_CART",),
                "ORDER_PLACED" if reason == "ORDER_PLACED" else "CART_EMPTY",
                now,
            )
            return f"processed:cancelled={cancelled}"
        if reason not in {"ITEM_ADDED", "ITEM_QUANTITY_UPDATED"}:
            return "ignored:cart_reason"
        context = await self._policy_context("CUSTOMER", customer_id)
        if context is None:
            return "ignored:subject_not_found"
        merchant_id = envelope.subject.merchantId
        dedupe = f"abandoned_cart:{customer_id}:{self._date(now)}"
        scheduled_at = now + timedelta(
            minutes=self._settings.proactive_abandoned_cart_delay_minutes
        )
        action = await self._create_action(
            subject_type="CUSTOMER",
            subject_id=customer_id,
            trigger_type="ABANDONED_CART",
            dedupe_key=dedupe,
            title="购物车还在等你",
            body="购物车里还有没结算的商品。",
            payload={"merchantId": str(merchant_id) if merchant_id else None},
            deep_link="/cart",
            scheduled_at=scheduled_at,
            expires_at=scheduled_at + self._customer_ttl(),
            fact_observed_at=envelope.occurredAt,
            now=now,
            context=context,
        )
        return self._outcome(action)

    async def _on_order_placed(self, envelope: EventEnvelope, now: datetime) -> str:
        customer_id = envelope.subject.customerId
        cancelled = 0
        if customer_id is not None:
            cancelled += await self._cancel_scheduled(
                "CUSTOMER",
                customer_id,
                ("ABANDONED_CART", "BROWSE_FOLLOW_UP"),
                "ORDER_PLACED",
                now,
            )
        return f"processed:cancelled={cancelled}"

    async def _on_price_changed(self, envelope: EventEnvelope, now: datetime) -> str:
        merchant_id = envelope.subject.merchantId
        if merchant_id is None:
            raise IgnoredEvent("missing_merchant")
        data = envelope.data
        variant_id = _required_uuid(data.get("variantId"), "variantId")
        old_price = _int_or_none(data.get("oldPriceMinor"))
        new_price = _int_or_none(data.get("newPriceMinor"))
        if old_price is None or new_price is None or new_price >= old_price:
            return "ignored:not_price_drop"
        interests = await self._load_interests(variant_id, now)
        if not interests:
            return "processed:no_interest"
        item = await self._find_inventory_item(merchant_id, variant_id)
        if item is None:
            return "ignored:variant_not_found"
        product_id = _uuid_or_none(item.get("productId"))
        if product_id is None:
            return "ignored:variant_not_found"
        current_price = _int_or_none(item.get("priceMinor"))
        if current_price is None or current_price >= old_price:
            return "ignored:price_recovered"
        currency = str(item.get("currency") or "CNY")
        title = _safe_title(item.get("productTitle"))
        delivered = 0
        for customer_id in interests:
            context = await self._policy_context("CUSTOMER", customer_id)
            if context is None:
                continue
            dedupe = f"price_drop:{customer_id}:{variant_id}:{current_price}:{self._date(now)}"
            action = await self._create_action(
                subject_type="CUSTOMER",
                subject_id=customer_id,
                trigger_type="PRICE_DROP",
                dedupe_key=dedupe,
                title=f"你关注的「{title}」降价了",
                body=(
                    f"现价 {format_money(current_price, currency)}，"
                    f"比之前便宜 {format_money(old_price - current_price, currency)}。"
                ),
                payload={
                    "productId": str(product_id),
                    "variantId": str(variant_id),
                    "oldPriceMinor": old_price,
                    "newPriceMinor": current_price,
                    "currency": currency,
                },
                deep_link=f"/products/{product_id}",
                scheduled_at=now,
                expires_at=now + self._customer_ttl(),
                fact_observed_at=now,
                now=now,
                context=context,
            )
            if action is not None and action.status == "SCHEDULED":
                await self._deliver(action, now)
            if action is not None and action.status == "DELIVERED":
                delivered += 1
        return f"processed:price_drop={delivered}"

    async def _on_inventory_level_changed(self, envelope: EventEnvelope, now: datetime) -> str:
        merchant_id = envelope.subject.merchantId
        if merchant_id is None:
            raise IgnoredEvent("missing_merchant")
        data = envelope.data
        variant_id = _required_uuid(data.get("variantId"), "variantId")
        previous_qty = _int_or_none(data.get("previousQty")) or 0
        available_qty = _int_or_none(data.get("availableQty")) or 0
        safety_stock = _int_or_none(data.get("safetyStock")) or 0
        # 从零库存恢复，或从安全线以下补到安全线以上，都视为一次补货。
        restocked = available_qty > 0 and (
            previous_qty <= 0 or (previous_qty <= safety_stock and available_qty > safety_stock)
        )
        delivered = 0
        if restocked:
            interests = await self._load_interests(variant_id, now)
            item = await self._find_inventory_item(merchant_id, variant_id)
            product_id = _uuid_or_none(item.get("productId")) if item else None
            if interests and item is not None and product_id is not None:
                title = _safe_title(item.get("productTitle"))
                price_minor = _int_or_none(item.get("priceMinor")) or 0
                currency = str(item.get("currency") or "CNY")
                for customer_id in interests:
                    context = await self._policy_context("CUSTOMER", customer_id)
                    if context is None:
                        continue
                    dedupe = f"back_in_stock:{customer_id}:{variant_id}:{self._date(now)}"
                    action = await self._create_action(
                        subject_type="CUSTOMER",
                        subject_id=customer_id,
                        trigger_type="BACK_IN_STOCK",
                        dedupe_key=dedupe,
                        title=f"你关注的「{title}」到货了",
                        body=f"现在有货了，价格 {format_money(price_minor, currency)}。",
                        payload={
                            "productId": str(product_id),
                            "variantId": str(variant_id),
                            "priceMinor": price_minor,
                            "currency": currency,
                            "available": True,
                        },
                        deep_link=f"/products/{product_id}",
                        scheduled_at=now,
                        expires_at=now + self._customer_ttl(),
                        fact_observed_at=now,
                        now=now,
                        context=context,
                    )
                    if action is not None and action.status == "SCHEDULED":
                        await self._deliver(action, now)
                    if action is not None and action.status == "DELIVERED":
                        delivered += 1
        return f"processed:restock={delivered}"

    async def _on_consent_updated(self, envelope: EventEnvelope, now: datetime) -> str:
        customer_id = envelope.subject.customerId
        if customer_id is None:
            raise IgnoredEvent("missing_customer")
        data = envelope.data
        if data.get("purpose") != "proactive_outreach" or data.get("channel") != "in_app":
            return "ignored:consent_scope"
        granted = data.get("granted")
        if not isinstance(granted, bool):
            raise IgnoredEvent("invalid_granted")
        if granted:
            return "processed:granted"
        actions = await self._store.list_actions_for_subject(
            "CUSTOMER", customer_id, statuses=("SCHEDULED", "DELIVERED")
        )
        for action in actions:
            action.status = "SUPPRESSED"
            action.reason = "UNSUBSCRIBED"
            action.updated_at = now
        return f"processed:suppressed={len(actions)}"

    # --- cancellation / lookup helpers -----------------------------------

    async def _cancel_scheduled(
        self,
        subject_type: SubjectType,
        subject_id: UUID,
        trigger_types: tuple[str, ...],
        reason: str,
        now: datetime,
        *,
        product_id: str | None = None,
        variant_id: str | None = None,
    ) -> int:
        actions = await self._store.list_actions_for_subject(
            subject_type, subject_id, statuses=("SCHEDULED",)
        )
        cancelled = 0
        for action in actions:
            if action.trigger_type not in trigger_types:
                continue
            payload = action.payload if isinstance(action.payload, dict) else {}
            if product_id is not None and str(payload.get("productId")) != product_id:
                continue
            if variant_id is not None and str(payload.get("variantId")) != variant_id:
                continue
            action.status = "SUPPRESSED"
            action.reason = reason
            action.updated_at = now
            cancelled += 1
        return cancelled

    async def _load_interests(self, variant_id: UUID, now: datetime) -> list[UUID]:
        since = iso_utc(now - timedelta(days=self._settings.proactive_interest_lookback_days))
        customers: list[UUID] = []
        cursor: str | None = None
        try:
            for _ in range(5):
                page = await self._backend.get_interests(
                    variant_id=variant_id, since_iso=since, limit=100, cursor=cursor
                )
                if not isinstance(page, dict):
                    break
                for item in page.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    customer_id = _uuid_or_none(item.get("customerId"))
                    if customer_id is not None and customer_id not in customers:
                        customers.append(customer_id)
                next_cursor = page.get("nextCursor")
                if not isinstance(next_cursor, str) or not next_cursor:
                    break
                cursor = next_cursor
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            return []
        return customers

    async def _all_inventory(self, merchant_id: UUID) -> list[dict[str, Any]]:
        actor = self._merchant_actor(merchant_id)
        items: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(10):
            page = await self._backend.list_inventory(actor, merchant_id, limit=100, cursor=cursor)
            if not isinstance(page, dict):
                break
            items.extend(item for item in (page.get("items") or []) if isinstance(item, dict))
            next_cursor = page.get("nextCursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor
        return items

    async def _find_inventory_item(
        self, merchant_id: UUID, variant_id: UUID
    ) -> dict[str, Any] | None:
        for item in await self._all_inventory(merchant_id):
            if str(item.get("variantId")) == str(variant_id):
                return item
        return None

    # --- delivery content builders ---------------------------------------

    async def _build_delivery_content(
        self, action: ProactiveAction, now: datetime
    ) -> DeliveryContent:
        payload = action.payload if isinstance(action.payload, dict) else {}
        trigger = action.trigger_type
        builder = self._content_builders.get(trigger)
        if builder is not None:
            return await builder(self, action, now)
        if trigger == "ABANDONED_CART":
            return await self._deliver_abandoned_cart(action.subject_id, now)
        if trigger == "BROWSE_FOLLOW_UP":
            return await self._deliver_browse_follow_up(action, payload, now)
        if trigger == "PRICE_DROP":
            return await self._deliver_price_drop(action.subject_id, payload, now)
        if trigger == "BACK_IN_STOCK":
            return await self._deliver_back_in_stock(action.subject_id, payload, now)
        raise _Resolved("FACT_MISSING")

    async def _customer_product(self, customer_id: UUID, product_id: UUID) -> dict[str, Any]:
        try:
            return await self._backend.get_product(self._customer_actor(customer_id), product_id)
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            raise _Resolved("PRODUCT_UNAVAILABLE") from None

    async def _deliver_abandoned_cart(self, customer_id: UUID, now: datetime) -> DeliveryContent:
        try:
            cart = await self._backend.get_cart(self._customer_actor(customer_id), customer_id)
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            raise _Resolved("FACT_MISSING") from None
        items = cart.get("items") if isinstance(cart, dict) else None
        if not isinstance(items, list) or not items:
            raise _Resolved("CART_EMPTY")
        item_count = _int_or_none(cart.get("itemCount")) or len(items)
        total_minor = _int_or_none(cart.get("totalMinor")) or 0
        currency = str(cart.get("currency") or "CNY")
        return DeliveryContent(
            title="购物车还在等你",
            body=(
                f"购物车里还有 {item_count} 件商品，合计 "
                f"{format_money(total_minor, currency)}，需要的话可以继续结算。"
            ),
            payload={
                "itemCount": item_count,
                "totalQuantity": _int_or_none(cart.get("totalQuantity")) or 0,
                "totalMinor": total_minor,
                "currency": currency,
            },
            deep_link="/cart",
            expires_at=now + self._customer_ttl(),
            observed_at=now,
        )

    async def _deliver_browse_follow_up(
        self, action: ProactiveAction, payload: dict[str, Any], now: datetime
    ) -> DeliveryContent:
        customer_id = action.subject_id
        product_id = _uuid_or_none(payload.get("productId"))
        variant_id = _uuid_or_none(payload.get("variantId"))
        if product_id is None:
            raise _Resolved("FACT_MISSING")
        actor = self._customer_actor(customer_id)
        try:
            cart = await self._backend.get_cart(actor, customer_id)
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            raise _Resolved("FACT_MISSING") from None
        if isinstance(cart, dict):
            for item in cart.get("items") or []:
                if isinstance(item, dict) and str(item.get("productId")) == str(product_id):
                    raise _Resolved("CART_ITEM_ADDED")
        try:
            orders = await self._backend.list_orders(actor, customer_id, limit=5)
        except BackendError as exc:
            if exc.status_code >= 500:
                raise
            raise _Resolved("FACT_MISSING") from None
        if isinstance(orders, dict):
            for order in orders.get("items") or []:
                if not isinstance(order, dict):
                    continue
                created_at = _parse_iso(order.get("createdAt"))
                if created_at is not None and created_at < action.created_at.astimezone(UTC):
                    continue
                for item in order.get("items") or []:
                    if isinstance(item, dict) and str(item.get("productId")) == str(product_id):
                        raise _Resolved("ORDER_PLACED")
        product = await self._customer_product(customer_id, product_id)
        variant = choose_variant(product, str(variant_id) if variant_id else None)
        if variant is None:
            raise _Resolved("PRODUCT_UNAVAILABLE")
        title = _safe_title(product.get("title"))
        price_minor = _int_or_none(variant.get("priceMinor")) or 0
        currency = str(variant.get("currency") or "CNY")
        available = bool(variant.get("available"))
        body = (
            f"现在 {format_money(price_minor, currency)}，需要的话可以继续看看。"
            if available
            else "当前这个规格暂时无货，可以先看看其他规格。"
        )
        return DeliveryContent(
            title=f"还在看「{title}」吗？",
            body=body,
            payload={
                "productId": str(product_id),
                "variantId": str(variant.get("id")),
                "priceMinor": price_minor,
                "currency": currency,
                "available": available,
            },
            deep_link=f"/products/{product_id}",
            expires_at=now + self._customer_ttl(),
            observed_at=now,
        )

    async def _deliver_price_drop(
        self, customer_id: UUID, payload: dict[str, Any], now: datetime
    ) -> DeliveryContent:
        product_id = _uuid_or_none(payload.get("productId"))
        variant_id = _uuid_or_none(payload.get("variantId"))
        old_price = _int_or_none(payload.get("oldPriceMinor"))
        if product_id is None or variant_id is None or old_price is None:
            raise _Resolved("FACT_MISSING")
        product = await self._customer_product(customer_id, product_id)
        variant = choose_variant(product, str(variant_id))
        if variant is None or not bool(variant.get("available")):
            raise _Resolved("PRODUCT_UNAVAILABLE")
        current_price = _int_or_none(variant.get("priceMinor"))
        if current_price is None or current_price >= old_price:
            raise _Resolved("PRICE_RECOVERED")
        currency = str(variant.get("currency") or "CNY")
        title = _safe_title(product.get("title"))
        return DeliveryContent(
            title=f"你关注的「{title}」降价了",
            body=(
                f"现价 {format_money(current_price, currency)}，"
                f"比之前便宜 {format_money(old_price - current_price, currency)}。"
            ),
            payload={
                "productId": str(product_id),
                "variantId": str(variant.get("id")),
                "oldPriceMinor": old_price,
                "newPriceMinor": current_price,
                "currency": currency,
            },
            deep_link=f"/products/{product_id}",
            expires_at=now + self._customer_ttl(),
            observed_at=now,
        )

    async def _deliver_back_in_stock(
        self, customer_id: UUID, payload: dict[str, Any], now: datetime
    ) -> DeliveryContent:
        product_id = _uuid_or_none(payload.get("productId"))
        variant_id = _uuid_or_none(payload.get("variantId"))
        if product_id is None or variant_id is None:
            raise _Resolved("FACT_MISSING")
        product = await self._customer_product(customer_id, product_id)
        variant = choose_variant(product, str(variant_id))
        if variant is None or not bool(variant.get("available")):
            raise _Resolved("STILL_OUT_OF_STOCK")
        price_minor = _int_or_none(variant.get("priceMinor")) or 0
        currency = str(variant.get("currency") or "CNY")
        title = _safe_title(product.get("title"))
        return DeliveryContent(
            title=f"你关注的「{title}」到货了",
            body=f"现在有货了，价格 {format_money(price_minor, currency)}。",
            payload={
                "productId": str(product_id),
                "variantId": str(variant.get("id")),
                "priceMinor": price_minor,
                "currency": currency,
                "available": True,
            },
            deep_link=f"/products/{product_id}",
            expires_at=now + self._customer_ttl(),
            observed_at=now,
        )

    # --- scheduled scans --------------------------------------------------

    async def run_scheduled(self, now: datetime | None = None) -> int:
        current = now.astimezone(UTC) if now is not None else self._now()
        actions = await self._store.due_scheduled(current)
        delivered = 0
        for action in actions:
            try:
                await self._deliver(action, current)
            except BackendUnavailable:
                _LOGGER.warning(
                    "proactive_delivery_deferred",
                    extra={"triggerType": action.trigger_type, "reason": "SERVICE_UNAVAILABLE"},
                )
                continue
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning(
                    "proactive_delivery_failed",
                    extra={
                        "triggerType": action.trigger_type,
                        "errorType": type(exc).__name__,
                    },
                )
                self._mark(action, "FAILED", "DELIVERY_ERROR", current)
                continue
            if action.status == "DELIVERED":
                delivered += 1
        return delivered

    async def run_merchant_scan(self, now: datetime | None = None) -> int:
        current = now.astimezone(UTC) if now is not None else self._now()
        created = 0
        for merchant_id in await self._store.known_merchant_ids():
            for evaluator in self._evaluators:
                try:
                    created += await evaluator.scan(self, merchant_id, current)
                except BackendError as exc:
                    _LOGGER.warning(
                        "merchant_rule_evaluation_deferred",
                        extra={"reason": exc.code},
                    )
        return created

    # Registered merchant rules use these stable public entry points.
    create_action = _create_action
    deliver = _deliver
    policy_context = _policy_context
    inventory_for_merchant = _all_inventory
