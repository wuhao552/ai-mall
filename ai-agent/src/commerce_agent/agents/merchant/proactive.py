"""商家侧主动规则（T-13）。

通过 T-12 引擎的注册接口接入，不复制调度、策略、去重或动作存储。
只生成低库存/销售异常提醒，不创建或批准任何变更。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from commerce_agent.clients import BackendActor, BackendClient
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import sanitize_untrusted_text
from commerce_agent.db.models import ProactiveAction
from commerce_agent.proactive.engine import (
    ContentResolved,
    DeliveryContent,
    ProactiveEngine,
)
from commerce_agent.schemas.events import EventEnvelope
from commerce_agent.services.timefmt import format_money, iso_utc

MERCHANT_EVENT_TYPES = frozenset({"order.placed", "inventory.level.changed"})


def _uuid_or_none(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _safe_title(value: Any, *, max_chars: int = 80) -> str:
    if not isinstance(value, str) or not value.strip():
        return "商品"
    return sanitize_untrusted_text(value.strip(), max_chars=max_chars)


class MerchantProactiveRules:
    """T-13 的低库存与销售异常提醒评估器。"""

    def __init__(self, *, backend: BackendClient, settings: Settings) -> None:
        self._backend = backend
        self._settings = settings

    def register(self, engine: ProactiveEngine) -> None:
        engine.register_evaluator(self)
        engine.register_content_builder("LOW_STOCK", self.build_low_stock_content)
        engine.register_content_builder("SALES_ANOMALY", self.build_sales_anomaly_content)

    async def on_event(
        self, engine: ProactiveEngine, envelope: EventEnvelope, now: datetime
    ) -> None:
        if envelope.type not in MERCHANT_EVENT_TYPES:
            return
        merchant_id = envelope.subject.merchantId
        if merchant_id is None:
            return
        await self.evaluate(engine, merchant_id, now)

    async def scan(self, engine: ProactiveEngine, merchant_id: UUID, now: datetime) -> int:
        return await self.evaluate(engine, merchant_id, now)

    async def evaluate(self, engine: ProactiveEngine, merchant_id: UUID, now: datetime) -> int:
        context = await engine.policy_context("MERCHANT", merchant_id)
        if context is None:
            return 0
        created = 0
        date = now.astimezone(UTC).strftime("%Y-%m-%d")
        for item in await engine.inventory_for_merchant(merchant_id):
            available_qty = _int_or_none(item.get("availableQty")) or 0
            safety_stock = _int_or_none(item.get("safetyStock")) or 0
            if available_qty > safety_stock:
                continue
            variant_id = _uuid_or_none(item.get("variantId"))
            product_id = _uuid_or_none(item.get("productId"))
            if variant_id is None or product_id is None:
                continue
            title = _safe_title(item.get("productTitle"))
            dedupe = f"low_stock:{merchant_id}:{variant_id}:{available_qty}:{date}"
            action = await engine.create_action(
                subject_type="MERCHANT",
                subject_id=merchant_id,
                trigger_type="LOW_STOCK",
                dedupe_key=dedupe,
                title=f"库存预警：{title}",
                body=(f"当前库存 {available_qty} 件，低于安全库存 {safety_stock} 件，建议补货。"),
                payload={
                    "productId": str(product_id),
                    "variantId": str(variant_id),
                    "availableQty": available_qty,
                    "safetyStock": safety_stock,
                },
                deep_link="/merchant/inventory",
                scheduled_at=now,
                expires_at=now + self._ttl(),
                fact_observed_at=now,
                now=now,
                context=context,
            )
            if action is not None and action.status == "SCHEDULED":
                await engine.deliver(action, now)
            if action is not None:
                created += 1

        window_days = self._settings.proactive_merchant_anomaly_window_days
        anomaly = await self._compute_sales_anomaly(merchant_id, window_days, now)
        if anomaly is not None:
            dedupe = f"sales_anomaly:{merchant_id}:{window_days}:{date}"
            content = self._sales_anomaly_content(window_days, anomaly, now)
            action = await engine.create_action(
                subject_type="MERCHANT",
                subject_id=merchant_id,
                trigger_type="SALES_ANOMALY",
                dedupe_key=dedupe,
                title=content.title,
                body=content.body,
                payload=content.payload,
                deep_link=content.deep_link,
                scheduled_at=now,
                expires_at=now + self._ttl(),
                fact_observed_at=now,
                now=now,
                context=context,
            )
            if action is not None and action.status == "SCHEDULED":
                await engine.deliver(action, now)
            if action is not None:
                created += 1
        return created

    async def build_low_stock_content(
        self, engine: ProactiveEngine, action: ProactiveAction, now: datetime
    ) -> DeliveryContent:
        payload = action.payload if isinstance(action.payload, dict) else {}
        variant_id = _uuid_or_none(payload.get("variantId"))
        if variant_id is None:
            raise ContentResolved("FACT_MISSING")
        item = await self._find_inventory_item(engine, action.subject_id, variant_id)
        if item is None:
            raise ContentResolved("FACT_MISSING")
        available_qty = _int_or_none(item.get("availableQty")) or 0
        safety_stock = _int_or_none(item.get("safetyStock")) or 0
        if available_qty > safety_stock:
            raise ContentResolved("INVENTORY_RECOVERED")
        product_id = str(item.get("productId"))
        title = _safe_title(item.get("productTitle"))
        return DeliveryContent(
            title=f"库存预警：{title}",
            body=(f"当前库存 {available_qty} 件，低于安全库存 {safety_stock} 件，建议补货。"),
            payload={
                "productId": product_id,
                "variantId": str(variant_id),
                "availableQty": available_qty,
                "safetyStock": safety_stock,
            },
            deep_link="/merchant/inventory",
            expires_at=now + self._ttl(),
            observed_at=now,
        )

    async def build_sales_anomaly_content(
        self, engine: ProactiveEngine, action: ProactiveAction, now: datetime
    ) -> DeliveryContent:
        payload = action.payload if isinstance(action.payload, dict) else {}
        window_days = _int_or_none(payload.get("windowDays")) or (
            self._settings.proactive_merchant_anomaly_window_days
        )
        result = await self._compute_sales_anomaly(action.subject_id, window_days, now)
        if result is None:
            raise ContentResolved("ANOMALY_RESOLVED")
        return self._sales_anomaly_content(window_days, result, now)

    async def _find_inventory_item(
        self, engine: ProactiveEngine, merchant_id: UUID, variant_id: UUID
    ) -> dict[str, Any] | None:
        for item in await engine.inventory_for_merchant(merchant_id):
            if str(item.get("variantId")) == str(variant_id):
                return item
        return None

    async def _compute_sales_anomaly(
        self, merchant_id: UUID, window_days: int, now: datetime
    ) -> dict[str, Any] | None:
        actor = self._merchant_actor(merchant_id)
        current_from = iso_utc(now - timedelta(days=window_days))
        previous_from = iso_utc(now - timedelta(days=window_days * 2))
        previous_to = iso_utc(now - timedelta(days=window_days))
        current = await self._backend.get_analytics_overview(
            actor,
            merchant_id,
            from_iso=current_from,
            to_iso=iso_utc(now),
        )
        previous = await self._backend.get_analytics_overview(
            actor,
            merchant_id,
            from_iso=previous_from,
            to_iso=previous_to,
        )
        current_metrics = current.get("metrics") if isinstance(current, dict) else None
        previous_metrics = previous.get("metrics") if isinstance(previous, dict) else None
        if not isinstance(current_metrics, dict) or not isinstance(previous_metrics, dict):
            return None
        current_orders = _int_or_none(current_metrics.get("orderCount")) or 0
        previous_orders = _int_or_none(previous_metrics.get("orderCount")) or 0
        minimum = self._settings.proactive_merchant_min_order_count
        if current_orders < minimum or previous_orders < minimum:
            return None
        current_gmv = _int_or_none(current_metrics.get("gmvMinor")) or 0
        previous_gmv = _int_or_none(previous_metrics.get("gmvMinor")) or 0
        if previous_gmv <= 0:
            return None
        change_percent = round((current_gmv - previous_gmv) * 100 / previous_gmv)
        threshold = self._settings.proactive_merchant_anomaly_threshold_percent
        direction = self._settings.proactive_merchant_anomaly_direction
        if direction == "drop":
            triggered = change_percent <= -threshold
        else:
            triggered = change_percent >= threshold
        if not triggered:
            return None
        currency = current.get("currency") if isinstance(current.get("currency"), str) else "CNY"
        return {
            "windowDays": window_days,
            "direction": direction,
            "currency": currency,
            "currentGmvMinor": current_gmv,
            "previousGmvMinor": previous_gmv,
            "currentOrderCount": current_orders,
            "previousOrderCount": previous_orders,
            "changePercent": change_percent,
        }

    def _sales_anomaly_content(
        self, window_days: int, result: dict[str, Any], now: datetime
    ) -> DeliveryContent:
        drop = result["direction"] == "drop"
        verb = "下降" if drop else "上升"
        word = "下降" if drop else "增长"
        currency = str(result.get("currency") or "CNY")
        return DeliveryContent(
            title=f"销售提醒：近 {window_days} 天成交{verb}",
            body=(
                f"近 {window_days} 天 GMV "
                f"{format_money(int(result['currentGmvMinor']), currency)}，"
                f"比前 {window_days} 天 "
                f"{format_money(int(result['previousGmvMinor']), currency)}"
                f"{word} {abs(int(result['changePercent']))}%；订单数 "
                f"{result['currentOrderCount']} 单（前 {window_days} 天 "
                f"{result['previousOrderCount']} 单）。可以看看重点商品的流量与库存。"
            ),
            payload=result,
            deep_link="/merchant",
            expires_at=now + self._ttl(),
            observed_at=now,
        )

    def _ttl(self) -> timedelta:
        return timedelta(hours=self._settings.proactive_merchant_action_ttl_hours)

    @staticmethod
    def _merchant_actor(merchant_id: UUID) -> BackendActor:
        return BackendActor(role="merchant", actor_id=merchant_id)
