"""记忆事实持久化（`agent.memory_facts`）。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_agent.db.models import MemoryFact
from commerce_agent.services.pagination import (
    PageResult,
    decode_time_id_cursor,
    encode_cursor,
)


class MemoryStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    @staticmethod
    def _visible_conditions(now: datetime) -> tuple:
        return (
            MemoryFact.status == "ACTIVE",
            or_(MemoryFact.expires_at.is_(None), MemoryFact.expires_at > now),
        )

    async def list_active(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        now: datetime,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        conditions = [
            MemoryFact.subject_type == subject_type,
            MemoryFact.subject_id == subject_id,
            *self._visible_conditions(now),
        ]
        decoded = decode_time_id_cursor(cursor)
        if decoded is not None:
            cursor_at, cursor_id = decoded
            conditions.append(
                or_(
                    MemoryFact.created_at < cursor_at,
                    and_(MemoryFact.created_at == cursor_at, MemoryFact.id < cursor_id),
                )
            )
        statement = (
            select(MemoryFact)
            .where(*conditions)
            .order_by(MemoryFact.created_at.desc(), MemoryFact.id.desc())
            .limit(limit + 1)
        )
        rows = list((await self._session.execute(statement)).scalars())
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(last.created_at.astimezone(UTC).isoformat(), str(last.id))
        return PageResult(items=items, next_cursor=next_cursor)

    async def list_for_context(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        now: datetime,
        limit: int = 30,
    ) -> list[MemoryFact]:
        statement = (
            select(MemoryFact)
            .where(
                MemoryFact.subject_type == subject_type,
                MemoryFact.subject_id == subject_id,
                *self._visible_conditions(now),
            )
            .order_by(MemoryFact.created_at.desc(), MemoryFact.id.desc())
            .limit(limit)
        )
        return list((await self._session.execute(statement)).scalars())

    async def get_owned(
        self, fact_id: UUID, subject_type: str, subject_id: UUID
    ) -> MemoryFact | None:
        statement = select(MemoryFact).where(
            MemoryFact.id == fact_id,
            MemoryFact.subject_type == subject_type,
            MemoryFact.subject_id == subject_id,
        )
        return (await self._session.execute(statement)).scalar_one_or_none()

    async def _active_fact(
        self, subject_type: str, subject_id: UUID, fact_key: str
    ) -> MemoryFact | None:
        statement = select(MemoryFact).where(
            MemoryFact.subject_type == subject_type,
            MemoryFact.subject_id == subject_id,
            MemoryFact.fact_key == fact_key,
            MemoryFact.status == "ACTIVE",
        )
        return (await self._session.execute(statement)).scalar_one_or_none()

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
        """按 `主体 + fact_key` 写入有效事实；相同值幂等，不同值失效旧记录。"""

        existing = await self._active_fact(subject_type, subject_id, fact_key)
        if existing is not None and existing.value == value:
            return "unchanged"
        if existing is not None:
            existing.status = "INVALIDATED"
            existing.updated_at = now
            await self._session.flush()
        fact = MemoryFact(
            subject_type=subject_type,
            subject_id=subject_id,
            fact_key=fact_key,
            value=value,
            confidence=Decimal(str(round(confidence, 3))),
            source_type=source_type,
            source_id=source_id,
            status="ACTIVE",
            sensitivity=sensitivity,
            expires_at=None,
            created_at=now,
            updated_at=now,
        )
        self._session.add(fact)
        await self._session.flush()
        return "replaced" if existing is not None else "created"

    async def mark_deleted(self, fact: MemoryFact, *, now: datetime) -> None:
        if fact.status == "DELETED":
            return
        fact.status = "DELETED"
        fact.updated_at = now
        await self._session.flush()
