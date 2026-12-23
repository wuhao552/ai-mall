"""会话与消息持久化。

存储层只负责 `agent` 库内的会话、消息与归属检查；SSE 运行时通过它读取历史并写入回合结果。
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_agent.api.errors import ApiError
from commerce_agent.clients import ActorLike
from commerce_agent.db.models import Conversation, Message
from commerce_agent.services.pagination import (
    PageResult,
    decode_time_id_cursor,
    encode_cursor,
)


class DuplicateClientMessageError(Exception):
    """同一会话内已存在相同 `clientMessageId` 的用户消息。"""


def conversation_title(content: str) -> str:
    compact = " ".join(content.split())
    return compact[:40] if len(compact) <= 40 else compact[:39] + "…"


class ConversationStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def create_conversation(self, actor: ActorLike, channel: str) -> Conversation:
        if channel not in {"shopping", "merchant"}:
            raise ApiError(status_code=400, code="VALIDATION_FAILED", detail="channel 不合法。")
        customer_id = actor.actor_id if actor.role == "customer" else None
        merchant_id = actor.actor_id if actor.role == "merchant" else None
        conversation = Conversation(
            channel=channel,
            customer_id=customer_id,
            merchant_id=merchant_id,
            title=None,
            status="ACTIVE",
        )
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def get_owned(self, conversation_id: UUID, actor: ActorLike) -> Conversation | None:
        statement = select(Conversation).where(Conversation.id == conversation_id)
        if actor.role == "customer":
            statement = statement.where(Conversation.customer_id == actor.actor_id)
        else:
            statement = statement.where(Conversation.merchant_id == actor.actor_id)
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def list_conversations(
        self,
        actor: ActorLike,
        *,
        channel: str | None,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        sort_at = func.coalesce(Conversation.last_message_at, Conversation.created_at)
        conditions = []
        if actor.role == "customer":
            conditions.append(Conversation.customer_id == actor.actor_id)
        else:
            conditions.append(Conversation.merchant_id == actor.actor_id)
        if channel is not None:
            conditions.append(Conversation.channel == channel)
        decoded = decode_time_id_cursor(cursor)
        if decoded is not None:
            cursor_at, cursor_id = decoded
            conditions.append(
                or_(
                    sort_at < cursor_at,
                    and_(sort_at == cursor_at, Conversation.id < cursor_id),
                )
            )
        statement = (
            select(Conversation)
            .where(*conditions)
            .order_by(sort_at.desc(), Conversation.id.desc())
            .limit(limit + 1)
        )
        rows = list((await self._session.execute(statement)).scalars())
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(
                (last.last_message_at or last.created_at).astimezone(UTC).isoformat(),
                str(last.id),
            )
        return PageResult(items=items, next_cursor=next_cursor)

    async def find_message_by_client_id(
        self, conversation_id: UUID, client_message_id: UUID
    ) -> Message | None:
        statement = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_message_id == client_message_id,
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def add_user_message(
        self,
        conversation: Conversation,
        *,
        content: str,
        client_message_id: UUID,
        created_at: datetime,
    ) -> Message:
        existing = await self.find_message_by_client_id(conversation.id, client_message_id)
        if existing is not None:
            raise DuplicateClientMessageError()
        message = Message(
            conversation_id=conversation.id,
            role="user",
            parts=[{"type": "text", "text": content}],
            meta={},
            client_message_id=client_message_id,
            created_at=created_at,
        )
        self._session.add(message)
        conversation.last_message_at = created_at
        if not conversation.title:
            conversation.title = conversation_title(content)
        try:
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise DuplicateClientMessageError() from None
        return message

    async def add_assistant_message(
        self,
        conversation: Conversation,
        *,
        parts: list[dict[str, object]],
        meta: dict[str, object],
        created_at: datetime,
    ) -> Message:
        message = Message(
            conversation_id=conversation.id,
            role="assistant",
            parts=parts,
            meta=meta,
            client_message_id=None,
            created_at=created_at,
        )
        self._session.add(message)
        conversation.last_message_at = created_at
        await self._session.flush()
        return message

    async def list_messages(
        self,
        conversation_id: UUID,
        *,
        limit: int,
        cursor: str | None,
    ) -> PageResult:
        conditions = [Message.conversation_id == conversation_id]
        decoded = decode_time_id_cursor(cursor)
        if decoded is not None:
            cursor_at, cursor_id = decoded
            conditions.append(
                or_(
                    Message.created_at < cursor_at,
                    and_(Message.created_at == cursor_at, Message.id < cursor_id),
                )
            )
        statement = (
            select(Message)
            .where(*conditions)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit + 1)
        )
        rows = list((await self._session.execute(statement)).scalars())
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(
                last.created_at.astimezone(UTC).isoformat(),
                str(last.id),
            )
        return PageResult(items=items, next_cursor=next_cursor)

    async def recent_messages(
        self,
        conversation_id: UUID,
        *,
        limit: int,
        exclude_message_id: UUID | None = None,
    ) -> list[Message]:
        if limit <= 0:
            return []
        conditions = [Message.conversation_id == conversation_id]
        if exclude_message_id is not None:
            conditions.append(Message.id != exclude_message_id)
        statement = (
            select(Message)
            .where(*conditions)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
        rows = list((await self._session.execute(statement)).scalars())
        rows.reverse()
        return rows
