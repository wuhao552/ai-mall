"""记忆服务：按主体读取/删除、从用户明确陈述中提取、为上下文提供有效事实。"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from commerce_agent.api.errors import ApiError
from commerce_agent.clients import ActorLike, BackendClient, BackendError
from commerce_agent.core.guardrails import MemoryWriteCandidate, MemoryWriteGuard
from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.memory.facts import (
    extract_memory_candidates,
    normalize_fact_value,
)
from commerce_agent.memory.store import MemoryStore
from commerce_agent.services.pagination import PageResult
from commerce_agent.services.timefmt import utcnow

_LOGGER = logging.getLogger("commerce_agent.memory")

_SOURCE_TYPE = "MESSAGE"
_ALLOWED_SOURCE_TYPES = frozenset({_SOURCE_TYPE})


def subject_type_for(actor: ActorLike) -> str:
    return "CUSTOMER" if actor.role == "customer" else "MERCHANT"


class MemoryService:
    def __init__(
        self,
        *,
        store: MemoryStore,
        backend: BackendClient,
        guard: MemoryWriteGuard | None = None,
        clock=utcnow,
    ) -> None:
        self._store = store
        self._backend = backend
        self._guard = guard or MemoryWriteGuard(allowed_source_types=_ALLOWED_SOURCE_TYPES)
        self._clock = clock

    async def commit(self) -> None:
        await self._store.commit()

    async def rollback(self) -> None:
        await self._store.rollback()

    async def list_for_actor(
        self,
        actor: ActorLike,
        *,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        return await self._store.list_active(
            subject_type_for(actor),
            actor.actor_id,
            now=self._clock(),
            limit=limit,
            cursor=cursor,
        )

    async def context_facts(self, actor: ActorLike) -> list[dict[str, Any]]:
        facts = await self._store.list_for_context(
            subject_type_for(actor),
            actor.actor_id,
            now=self._clock(),
        )
        return [
            {
                "factKey": fact.fact_key,
                "value": fact.value,
                "confidence": float(fact.confidence),
            }
            for fact in facts
        ]

    async def delete(self, actor: ActorLike, fact_id: UUID) -> None:
        fact = await self._store.get_owned(fact_id, subject_type_for(actor), actor.actor_id)
        if fact is None:
            raise ApiError(status_code=404, code="NOT_FOUND", detail="记忆不存在。")
        await self._store.mark_deleted(fact, now=self._clock())

    async def extract_after_message(
        self,
        actor: ActorLike,
        content: str,
        source_message_id: UUID,
    ) -> list[str]:
        """从本轮用户消息中提取白名单事实并写入。

        这是最佳努力步骤：任何模型外的失败（包括后端暂时不可用）都只记录日志，
        不改变已经完成的助手回合。返回被保存/更新的事实键。
        """

        if actor.role != "customer":
            return []
        plans = extract_memory_candidates(content)
        if not plans:
            return []
        now = self._clock()
        saved: list[str] = []
        for plan in plans:
            try:
                value = dict(plan.value)
                if plan.fact_key == "budget_max_minor":
                    currency = await self._shop_currency(actor)
                    if currency is None:
                        _LOGGER.info("memory_budget_skipped_no_currency")
                        continue
                    value["currency"] = currency
                normalized = normalize_fact_value(plan.fact_key, value)
                candidate = MemoryWriteCandidate(
                    fact_key=plan.fact_key,
                    value=normalized,
                    source_type=_SOURCE_TYPE,
                    source_id=source_message_id,
                    confidence=plan.confidence,
                    sensitivity="LOW",
                )
                self._guard.require(candidate)
                outcome = await self._store.upsert_fact(
                    subject_type=subject_type_for(actor),
                    subject_id=actor.actor_id,
                    fact_key=plan.fact_key,
                    value=normalized,
                    confidence=plan.confidence,
                    source_type=_SOURCE_TYPE,
                    source_id=source_message_id,
                    sensitivity="LOW",
                    now=now,
                )
                if outcome != "unchanged":
                    saved.append(plan.fact_key)
            except (GuardrailError, ValueError):
                # 敏感、注入或 schema 不符的内容不保存，也不回显。
                _LOGGER.info("memory_candidate_rejected")
                continue
        return saved

    async def _shop_currency(self, actor: ActorLike) -> str | None:
        try:
            cart = await self._backend.get_cart(actor, actor.actor_id)
        except BackendError:
            return None
        currency = cart.get("currency") if isinstance(cart, dict) else None
        if isinstance(currency, str) and len(currency) == 3 and currency.isalpha():
            return currency.upper()
        return None
