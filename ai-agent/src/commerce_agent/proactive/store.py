"""主动动作与事件消费去重持久化。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_agent.db.models import Conversation, ProactiveAction, ProcessedEvent
from commerce_agent.services.pagination import (
    PageResult,
    decode_time_id_cursor,
    encode_cursor,
)


class ProactiveStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    # --- processed_events -------------------------------------------------

    async def record_event(
        self,
        event_id: UUID,
        event_type: str,
        outcome: str,
        *,
        now: datetime,
    ) -> bool:
        """写入消费去重记录；已存在时返回 False。"""

        statement = (
            pg_insert(ProcessedEvent)
            .values(
                event_id=event_id,
                event_type=event_type,
                processed_at=now,
                outcome=outcome,
            )
            .on_conflict_do_nothing(index_elements=[ProcessedEvent.event_id])
            .returning(ProcessedEvent.event_id)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def update_event_outcome(self, event_id: UUID, outcome: str, *, now: datetime) -> None:
        event = await self._session.get(ProcessedEvent, event_id)
        if event is None:
            return
        event.outcome = outcome
        event.processed_at = now
        await self._session.flush()

    # --- actions ----------------------------------------------------------

    async def dedupe_key_exists(self, dedupe_key: str) -> bool:
        statement = select(ProactiveAction.id).where(ProactiveAction.dedupe_key == dedupe_key)
        return (await self._session.execute(statement)).scalar_one_or_none() is not None

    async def get_action_by_dedupe(self, dedupe_key: str) -> ProactiveAction | None:
        statement = select(ProactiveAction).where(ProactiveAction.dedupe_key == dedupe_key)
        return (await self._session.execute(statement)).scalar_one_or_none()

    async def add_action(self, action: ProactiveAction) -> tuple[ProactiveAction, bool]:
        """插入动作；唯一键竞争时返回已有记录且不报错。"""

        try:
            async with self._session.begin_nested():
                self._session.add(action)
                await self._session.flush()
            return action, True
        except IntegrityError:
            existing = await self.get_action_by_dedupe(action.dedupe_key)
            if existing is None:
                raise
            return existing, False

    async def get_action_owned(
        self, action_id: UUID, subject_type: str, subject_id: UUID
    ) -> ProactiveAction | None:
        statement = select(ProactiveAction).where(
            ProactiveAction.id == action_id,
            ProactiveAction.subject_type == subject_type,
            ProactiveAction.subject_id == subject_id,
        )
        return (await self._session.execute(statement)).scalar_one_or_none()

    async def list_delivered(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        now: datetime,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        conditions = [
            ProactiveAction.subject_type == subject_type,
            ProactiveAction.subject_id == subject_id,
            ProactiveAction.status == "DELIVERED",
            (ProactiveAction.expires_at.is_(None)) | (ProactiveAction.expires_at > now),
        ]
        decoded = decode_time_id_cursor(cursor)
        if decoded is not None:
            cursor_at, cursor_id = decoded
            conditions.append(
                or_(
                    ProactiveAction.created_at < cursor_at,
                    and_(
                        ProactiveAction.created_at == cursor_at,
                        ProactiveAction.id < cursor_id,
                    ),
                )
            )
        statement = (
            select(ProactiveAction)
            .where(*conditions)
            .order_by(ProactiveAction.created_at.desc(), ProactiveAction.id.desc())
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

    async def list_actions_for_subject(
        self,
        subject_type: str,
        subject_id: UUID,
        *,
        statuses: tuple[str, ...],
    ) -> list[ProactiveAction]:
        statement = select(ProactiveAction).where(
            ProactiveAction.subject_type == subject_type,
            ProactiveAction.subject_id == subject_id,
            ProactiveAction.status.in_(statuses),
        )
        return list((await self._session.execute(statement)).scalars())

    async def delivered_times_since(
        self,
        subject_type: str,
        subject_id: UUID,
        since: datetime,
    ) -> tuple[datetime, ...]:
        statement = select(ProactiveAction.delivered_at).where(
            ProactiveAction.subject_type == subject_type,
            ProactiveAction.subject_id == subject_id,
            ProactiveAction.status.in_(("DELIVERED", "ACKED", "DISMISSED")),
            ProactiveAction.delivered_at.is_not(None),
            ProactiveAction.delivered_at > since,
        )
        rows = await self._session.execute(statement)
        return tuple(value for value in rows.scalars() if value is not None)

    async def due_scheduled(self, now: datetime, *, limit: int = 100) -> list[ProactiveAction]:
        statement = (
            select(ProactiveAction)
            .where(
                ProactiveAction.status == "SCHEDULED",
                ProactiveAction.scheduled_at.is_not(None),
                ProactiveAction.scheduled_at <= now,
            )
            .order_by(ProactiveAction.scheduled_at, ProactiveAction.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list((await self._session.execute(statement)).scalars())

    async def known_merchant_ids(self) -> list[UUID]:
        merchant_ids: set[UUID] = set()
        conversations = await self._session.execute(
            select(Conversation.merchant_id)
            .where(
                Conversation.channel == "merchant",
                Conversation.merchant_id.is_not(None),
            )
            .distinct()
        )
        merchant_ids.update(value for value in conversations.scalars() if isinstance(value, UUID))
        actions = await self._session.execute(
            select(ProactiveAction.subject_id)
            .where(ProactiveAction.subject_type == "MERCHANT")
            .distinct()
        )
        merchant_ids.update(actions.scalars())
        return sorted(merchant_ids)
