from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from commerce_agent.agents.registry import build_proactive_engine
from commerce_agent.core.config import Settings
from commerce_agent.proactive.engine import ProactiveEngine
from commerce_agent.schemas.events import EventEnvelope
from tests.fakes import (
    BASE_TIME,
    CUSTOMER_ID,
    MERCHANT_ID,
    PRODUCT_ID,
    VARIANT_ID,
    FakeBackend,
    FakeProactiveStore,
    cart_data,
    inventory_item,
    make_action,
    make_analytics,
    product_detail,
)


class MutableClock:
    def __init__(self, now: datetime = BASE_TIME) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _event(
    *,
    event_type: str,
    data: dict[str, Any] | None = None,
    customer: bool = False,
    merchant: bool = True,
    event_id=None,
    occurred_at: datetime = BASE_TIME,
) -> EventEnvelope:
    subject: dict[str, str] = {}
    if customer:
        subject["customerId"] = str(CUSTOMER_ID)
    if merchant:
        subject["merchantId"] = str(MERCHANT_ID)
    return EventEnvelope.model_validate(
        {
            "eventId": str(event_id or uuid4()),
            "type": event_type,
            "schemaVersion": 1,
            "occurredAt": occurred_at.isoformat(),
            "subject": subject,
            "data": data or {},
            "traceId": "trace-test",
        }
    )


def _price_event(**overrides: Any) -> EventEnvelope:
    data = {
        "variantId": str(VARIANT_ID),
        "merchantId": str(MERCHANT_ID),
        "oldPriceMinor": 169900,
        "newPriceMinor": 159900,
        "currency": "CNY",
    }
    data.update(overrides)
    return _event(event_type="price.changed", data=data, customer=False, merchant=True)


def _engine(
    store: FakeProactiveStore,
    backend: FakeBackend,
    settings: Settings,
    clock: MutableClock | None = None,
) -> ProactiveEngine:
    return build_proactive_engine(
        store=store,
        backend=backend,
        settings=settings,
        clock=clock or (lambda: BASE_TIME),
    )


async def test_price_drop_delivers_once_to_consented_interested_customer(
    settings: Settings,
) -> None:
    backend = FakeBackend(
        interests=[{"customerId": str(CUSTOMER_ID), "lastOccurredAt": BASE_TIME.isoformat()}],
        inventory=[inventory_item(available_qty=4, safety_stock=5, price_minor=159900)],
        product=product_detail(price_minor=159900),
    )
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)
    event = _price_event()

    outcome = await engine.accept_event(event)

    assert outcome == "processed:price_drop=1"
    assert store.processed[event.eventId]["outcome"] == outcome
    assert len(store.actions) == 1
    action = store.actions[0]
    assert action.trigger_type == "PRICE_DROP"
    assert action.status == "DELIVERED"
    assert action.reason is None
    assert action.policy_version == "v1"
    assert "咖啡机" in (action.title or "")
    assert "¥1,599" in (action.body or "")
    assert action.deep_link == f"/products/{PRODUCT_ID}"
    assert action.payload["oldPriceMinor"] == 169900
    assert action.payload["newPriceMinor"] == 159900
    assert action.payload["currency"] == "CNY"
    assert any(
        call["name"] == "get_customer_context" and call["role"] == "customer"
        for call in backend.calls
    )

    # 同一 eventId 重放：只返回 duplicate，不再产生动作。
    assert await engine.accept_event(event) == "duplicate"
    assert len(store.actions) == 1

    # 同一天、同一价格事实的新事件被去重键挡住。
    second = _price_event()
    assert await engine.accept_event(second) == "processed:price_drop=0"
    assert len(store.actions) == 1


async def test_missing_consent_suppresses_action(settings: Settings) -> None:
    backend = FakeBackend(
        consent=False,
        interests=[{"customerId": str(CUSTOMER_ID)}],
        inventory=[inventory_item(available_qty=4, safety_stock=5)],
    )
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)

    outcome = await engine.accept_event(_price_event())

    assert outcome == "processed:price_drop=0"
    assert len(store.actions) == 1
    action = store.actions[0]
    assert action.status == "SUPPRESSED"
    assert action.reason == "CONSENT_MISSING"
    assert action.scheduled_at is None
    assert action.delivered_at is None


async def test_quiet_hours_suppresses_action(settings: Settings) -> None:
    backend = FakeBackend(
        interests=[{"customerId": str(CUSTOMER_ID)}],
        inventory=[inventory_item(available_qty=4, safety_stock=5)],
    )
    store = FakeProactiveStore()
    clock = MutableClock(datetime(2026, 12, 22, 15, 0, tzinfo=UTC))  # 23:00 Shanghai
    engine = _engine(store, backend, settings, clock)

    outcome = await engine.accept_event(_price_event())

    assert outcome == "processed:price_drop=0"
    assert store.actions[0].status == "SUPPRESSED"
    assert store.actions[0].reason == "QUIET_HOURS"


async def test_frequency_cap_suppresses_action(settings: Settings) -> None:
    delivered = [
        make_action(
            subject_id=CUSTOMER_ID,
            status="DELIVERED",
            delivered_at=BASE_TIME - timedelta(hours=1),
        )
        for _ in range(3)
    ]
    store = FakeProactiveStore(actions=delivered)
    backend = FakeBackend(
        interests=[{"customerId": str(CUSTOMER_ID)}],
        inventory=[inventory_item(available_qty=4, safety_stock=5)],
    )
    engine = _engine(store, backend, settings)

    outcome = await engine.accept_event(_price_event())

    assert outcome == "processed:price_drop=0"
    new_action = store.actions[-1]
    assert new_action.dedupe_key.startswith(f"price_drop:{CUSTOMER_ID}:")
    assert new_action.status == "SUPPRESSED"
    assert new_action.reason == "FREQUENCY_CAPPED"


async def test_unknown_event_is_recorded_and_duplicate_is_not_reprocessed(
    settings: Settings,
) -> None:
    store = FakeProactiveStore()
    engine = _engine(store, FakeBackend(), settings)
    event = _event(event_type="mystery.event", data={"value": 1}, customer=True, merchant=False)

    assert await engine.accept_event(event) == "ignored:unknown_type"
    assert store.processed[event.eventId]["outcome"] == "ignored:unknown_type"
    assert await engine.accept_event(event) == "duplicate"
    assert store.processed[event.eventId]["outcome"] == "ignored:unknown_type"

    promotion = _event(event_type="promotion.activated", merchant=True, customer=False)
    assert await engine.accept_event(promotion) == "ignored:promotion_broadcast_not_enabled"


async def test_browse_follow_up_is_scheduled_and_cancelled_by_order(
    settings: Settings,
) -> None:
    backend = FakeBackend(consent=True)
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)

    viewed = _event(
        event_type="behavior.event.recorded",
        customer=True,
        merchant=False,
        data={
            "eventType": "product_viewed",
            "productId": str(PRODUCT_ID),
            "variantId": str(VARIANT_ID),
        },
    )
    assert await engine.accept_event(viewed) == "scheduled"
    action = store.actions[0]
    assert action.trigger_type == "BROWSE_FOLLOW_UP"
    assert action.status == "SCHEDULED"
    assert action.scheduled_at == BASE_TIME + timedelta(minutes=30)

    order = _event(
        event_type="order.placed",
        customer=True,
        merchant=False,
        data={"orderId": str(uuid4())},
    )
    assert await engine.accept_event(order) == "processed:cancelled=1"
    assert action.status == "SUPPRESSED"
    assert action.reason == "ORDER_PLACED"
    assert not any(call["name"] == "get_merchant_context" for call in backend.calls)


async def test_abandoned_cart_is_delivered_after_delay_and_suppressed_if_empty(
    settings: Settings,
) -> None:
    cart_event = _event(
        event_type="cart.updated",
        customer=True,
        merchant=False,
        data={"reason": "ITEM_ADDED", "itemCount": 1, "totalQuantity": 1},
    )

    backend = FakeBackend(consent=True)
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)
    assert await engine.accept_event(cart_event) == "scheduled"
    action = store.actions[0]
    assert action.trigger_type == "ABANDONED_CART"
    assert action.scheduled_at == BASE_TIME + timedelta(minutes=30)

    delivery_time = BASE_TIME + timedelta(minutes=31)
    assert await engine.run_scheduled(delivery_time) == 1
    assert action.status == "DELIVERED"
    assert action.delivered_at == delivery_time
    assert action.title == "购物车还在等你"
    assert "1 件商品" in (action.body or "")
    assert action.deep_link == "/cart"
    assert action.payload["itemCount"] == 1

    empty_backend = FakeBackend(consent=True, cart=cart_data(empty=True))
    empty_store = FakeProactiveStore()
    empty_engine = _engine(empty_store, empty_backend, settings)
    assert await empty_engine.accept_event(cart_event) == "scheduled"
    empty_action = empty_store.actions[0]
    assert await empty_engine.run_scheduled(delivery_time) == 0
    assert empty_action.status == "SUPPRESSED"
    assert empty_action.reason == "CART_EMPTY"


async def test_consent_revocation_suppresses_existing_delivered_action(
    settings: Settings,
) -> None:
    action = make_action(subject_id=CUSTOMER_ID, status="DELIVERED", delivered_at=BASE_TIME)
    store = FakeProactiveStore(actions=[action])
    engine = _engine(store, FakeBackend(), settings)
    event = _event(
        event_type="customer.consent.updated",
        customer=True,
        merchant=False,
        data={
            "customerId": str(CUSTOMER_ID),
            "purpose": "proactive_outreach",
            "channel": "in_app",
            "granted": False,
        },
    )

    assert await engine.accept_event(event) == "processed:suppressed=1"
    assert action.status == "SUPPRESSED"
    assert action.reason == "UNSUBSCRIBED"


async def test_inventory_restock_notifies_interested_customers_and_merchant(
    settings: Settings,
) -> None:
    backend = FakeBackend(
        consent=True,
        interests=[{"customerId": str(CUSTOMER_ID)}],
        inventory=[inventory_item(available_qty=4, safety_stock=5)],
        product=product_detail(available=True),
    )
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)
    event = _event(
        event_type="inventory.level.changed",
        merchant=True,
        customer=False,
        data={
            "variantId": str(VARIANT_ID),
            "merchantId": str(MERCHANT_ID),
            "previousQty": 0,
            "availableQty": 4,
            "safetyStock": 5,
            "reason": "INVENTORY_ADJUST",
        },
    )

    outcome = await engine.accept_event(event)

    assert outcome == "processed:restock=1"
    restock = next(action for action in store.actions if action.trigger_type == "BACK_IN_STOCK")
    assert restock.status == "DELIVERED"
    assert restock.subject_type == "CUSTOMER"
    assert restock.payload["productId"] == str(PRODUCT_ID)
    assert "咖啡机" in (restock.title or "")
    assert restock.deep_link == f"/products/{PRODUCT_ID}"

    low_stock = [
        action
        for action in store.actions
        if action.trigger_type == "LOW_STOCK" and action.subject_type == "MERCHANT"
    ]
    assert len(low_stock) == 1
    assert low_stock[0].status == "DELIVERED"
    assert low_stock[0].payload["availableQty"] == 4
    assert low_stock[0].payload["safetyStock"] == 5


async def test_merchant_low_stock_reminder_is_deduped(settings: Settings) -> None:
    store = FakeProactiveStore(merchant_ids=[MERCHANT_ID])
    backend = FakeBackend(inventory=[inventory_item(available_qty=4, safety_stock=5)])
    engine = _engine(store, backend, settings)

    assert await engine.run_merchant_scan(BASE_TIME) == 1
    actions = [action for action in store.actions if action.trigger_type == "LOW_STOCK"]
    assert len(actions) == 1
    action = actions[0]
    assert action.status == "DELIVERED"
    assert action.subject_type == "MERCHANT"
    assert action.deep_link == "/merchant/inventory"
    assert "库存预警" in (action.title or "")
    assert "当前库存 4 件" in (action.body or "")

    # 同日同库存不再重复提醒。
    assert await engine.run_merchant_scan(BASE_TIME) == 0
    assert len([a for a in store.actions if a.trigger_type == "LOW_STOCK"]) == 1


async def test_merchant_reminders_respect_notification_switch(
    settings: Settings,
) -> None:
    disabled = settings.model_copy(update={"proactive_merchant_notifications_enabled": False})
    store = FakeProactiveStore(merchant_ids=[MERCHANT_ID])
    backend = FakeBackend(inventory=[inventory_item(available_qty=4, safety_stock=5)])
    engine = _engine(store, backend, disabled)

    await engine.run_merchant_scan(BASE_TIME)
    action = next(action for action in store.actions if action.trigger_type == "LOW_STOCK")
    assert action.status == "SUPPRESSED"
    assert action.reason == "MERCHANT_NOTIFICATIONS_DISABLED"


def _anomaly_backend(current_gmv: int, previous_gmv: int, *, orders: int) -> FakeBackend:
    def analytics(from_iso: str, to_iso: str) -> dict[str, Any]:
        end = datetime.fromisoformat(to_iso)
        if end > BASE_TIME - timedelta(days=1):
            return make_analytics(from_iso, to_iso, gmv_minor=current_gmv, order_count=orders)
        return make_analytics(from_iso, to_iso, gmv_minor=previous_gmv, order_count=orders)

    return FakeBackend(
        inventory=[inventory_item(available_qty=20, safety_stock=5)],
        analytics=analytics,
    )


async def test_sales_anomaly_triggers_when_drop_exceeds_threshold(
    settings: Settings,
) -> None:
    store = FakeProactiveStore(merchant_ids=[MERCHANT_ID])
    backend = _anomaly_backend(current_gmv=10000, previous_gmv=50000, orders=5)
    engine = _engine(store, backend, settings)

    assert await engine.run_merchant_scan(BASE_TIME) == 1
    action = next(action for action in store.actions if action.trigger_type == "SALES_ANOMALY")
    assert action.status == "DELIVERED"
    assert action.payload["changePercent"] == -80
    assert action.payload["currentGmvMinor"] == 10000
    assert action.payload["previousGmvMinor"] == 50000
    assert "下降" in (action.title or "")
    assert action.deep_link == "/merchant"
    assert len(backend.analytics_calls) == 4  # 生成前一次 + 送达前一次，各两个窗口


async def test_sales_anomaly_does_not_trigger_with_insufficient_orders(
    settings: Settings,
) -> None:
    store = FakeProactiveStore(merchant_ids=[MERCHANT_ID])
    backend = _anomaly_backend(current_gmv=10000, previous_gmv=50000, orders=2)
    engine = _engine(store, backend, settings)

    assert await engine.run_merchant_scan(BASE_TIME) == 0
    assert not any(action.trigger_type == "SALES_ANOMALY" for action in store.actions)


async def test_cart_update_after_order_clears_pending_cart_reminder(
    settings: Settings,
) -> None:
    backend = FakeBackend(consent=True)
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)

    cart_event = _event(
        event_type="cart.updated",
        customer=True,
        merchant=False,
        data={"reason": "ITEM_ADDED", "itemCount": 1},
    )
    assert await engine.accept_event(cart_event) == "scheduled"
    action = store.actions[0]
    cleared = _event(
        event_type="cart.updated",
        customer=True,
        merchant=False,
        data={"reason": "ORDER_PLACED", "itemCount": 0},
    )
    assert await engine.accept_event(cleared) == "processed:cancelled=1"
    assert action.status == "SUPPRESSED"
    assert action.reason == "ORDER_PLACED"


async def test_merchant_rules_must_be_registered_by_t13(settings: Settings) -> None:
    store = FakeProactiveStore(merchant_ids=[MERCHANT_ID])
    backend = FakeBackend(inventory=[inventory_item(available_qty=4, safety_stock=5)])
    bare = ProactiveEngine(store=store, backend=backend, settings=settings)

    assert await bare.run_merchant_scan(BASE_TIME) == 0
    assert not any(action.trigger_type == "LOW_STOCK" for action in store.actions)

    registered = _engine(store, backend, settings)
    assert await registered.run_merchant_scan(BASE_TIME) == 1
    assert any(action.trigger_type == "LOW_STOCK" for action in store.actions)


async def test_stale_behavior_fact_suppresses_browse_follow_up(
    settings: Settings,
) -> None:
    backend = FakeBackend(consent=True)
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)
    viewed = _event(
        event_type="behavior.event.recorded",
        customer=True,
        merchant=False,
        data={"eventType": "product_viewed", "productId": str(PRODUCT_ID)},
        occurred_at=BASE_TIME - timedelta(days=2),
    )

    outcome = await engine.accept_event(viewed)

    assert outcome == "suppressed:FACT_STALE"
    action = store.actions[0]
    assert action.status == "SUPPRESSED"
    assert action.reason == "FACT_STALE"


async def test_expired_scheduled_action_is_marked_expired(settings: Settings) -> None:
    action = make_action(status="SCHEDULED")
    action.scheduled_at = BASE_TIME - timedelta(minutes=1)
    action.expires_at = BASE_TIME - timedelta(seconds=1)
    store = FakeProactiveStore(actions=[action])
    engine = _engine(store, FakeBackend(), settings)

    assert await engine.run_scheduled(BASE_TIME) == 0
    assert action.status == "EXPIRED"
    assert action.reason == "ACTION_EXPIRED"


async def test_browse_follow_up_is_cancelled_by_add_to_cart(
    settings: Settings,
) -> None:
    backend = FakeBackend(consent=True)
    store = FakeProactiveStore()
    engine = _engine(store, backend, settings)
    viewed = _event(
        event_type="behavior.event.recorded",
        customer=True,
        merchant=False,
        data={
            "eventType": "product_viewed",
            "productId": str(PRODUCT_ID),
            "variantId": str(VARIANT_ID),
        },
    )
    assert await engine.accept_event(viewed) == "scheduled"
    action = store.actions[0]

    added = _event(
        event_type="behavior.event.recorded",
        customer=True,
        merchant=False,
        data={
            "eventType": "cart_item_added",
            "productId": str(PRODUCT_ID),
            "variantId": str(VARIANT_ID),
        },
    )

    assert await engine.accept_event(added) == "processed:cancelled=1"
    assert action.status == "SUPPRESSED"
    assert action.reason == "CART_ITEM_ADDED"


async def test_merchant_low_stock_respects_frequency_cap(
    settings: Settings,
) -> None:
    delivered = [
        make_action(
            subject_type="MERCHANT",
            subject_id=MERCHANT_ID,
            status="DELIVERED",
            delivered_at=BASE_TIME - timedelta(hours=1),
        )
        for _ in range(3)
    ]
    store = FakeProactiveStore(actions=delivered, merchant_ids=[MERCHANT_ID])
    backend = FakeBackend(inventory=[inventory_item(available_qty=4, safety_stock=5)])
    engine = _engine(store, backend, settings)

    await engine.run_merchant_scan(BASE_TIME)

    action = next(action for action in store.actions if action.trigger_type == "LOW_STOCK")
    assert action.status == "SUPPRESSED"
    assert action.reason == "FREQUENCY_CAPPED"
