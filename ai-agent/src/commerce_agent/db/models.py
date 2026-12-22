"""Agent 库的精简 ORM 模型。

首版只保留会话、消息、记忆、主动动作和事件去重五张表；
`messages.meta` 和 `messages.parts` 承载模型运行摘要与工具调用信息。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from commerce_agent.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('shopping', 'merchant')",
            name="ck_conversations_channel",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_conversations_status",
        ),
        CheckConstraint(
            "(channel = 'shopping' AND customer_id IS NOT NULL AND merchant_id IS NULL) "
            "OR (channel = 'merchant' AND merchant_id IS NOT NULL AND customer_id IS NULL)",
            name="ck_conversations_subject_binding",
        ),
        Index("ix_conversations_customer_last_message", "customer_id", "last_message_at"),
        Index("ix_conversations_merchant_last_message", "merchant_id", "last_message_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("now()"),
    )

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint(
            "jsonb_typeof(parts) = 'array'",
            name="ck_messages_parts_array",
        ),
        CheckConstraint(
            "jsonb_typeof(meta) = 'object'",
            name="ck_messages_meta_object",
        ),
        Index(
            "uq_messages_conversation_client_message",
            "conversation_id",
            "client_message_id",
            unique=True,
            postgresql_where=text("client_message_id IS NOT NULL"),
        ),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    parts: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    meta: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    client_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=text("now()"),
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class MemoryFact(Base):
    __tablename__ = "memory_facts"
    __table_args__ = (
        CheckConstraint(
            "subject_type IN ('CUSTOMER', 'MERCHANT')",
            name="ck_memory_facts_subject_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INVALIDATED', 'DELETED')",
            name="ck_memory_facts_status",
        ),
        CheckConstraint(
            "sensitivity IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_memory_facts_sensitivity",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_memory_facts_confidence",
        ),
        CheckConstraint(
            "char_length(trim(fact_key)) > 0",
            name="ck_memory_facts_fact_key_not_empty",
        ),
        Index(
            "uq_memory_facts_active_subject_fact",
            "subject_type",
            "subject_id",
            "fact_key",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "ix_memory_facts_subject_status",
            "subject_type",
            "subject_id",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    subject_type: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    fact_key: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[object] = mapped_column(JSONB, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3),
        nullable=False,
        default=Decimal("1.000"),
        server_default=text("1.000"),
    )
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
    )
    sensitivity: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="LOW",
        server_default=text("'LOW'"),
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("now()"),
    )


class ProactiveAction(Base):
    __tablename__ = "proactive_actions"
    __table_args__ = (
        CheckConstraint(
            "subject_type IN ('CUSTOMER', 'MERCHANT')",
            name="ck_proactive_actions_subject_type",
        ),
        CheckConstraint(
            "status IN ('SUPPRESSED', 'SCHEDULED', 'DELIVERED', 'ACKED', "
            "'DISMISSED', 'EXPIRED', 'FAILED')",
            name="ck_proactive_actions_status",
        ),
        CheckConstraint(
            "jsonb_typeof(payload) = 'object'",
            name="ck_proactive_actions_payload_object",
        ),
        CheckConstraint(
            "char_length(trim(trigger_type)) > 0",
            name="ck_proactive_actions_trigger_type_not_empty",
        ),
        CheckConstraint(
            "char_length(trim(dedupe_key)) > 0",
            name="ck_proactive_actions_dedupe_key_not_empty",
        ),
        UniqueConstraint("dedupe_key", name="proactive_actions_dedupe_key_key"),
        Index(
            "ix_proactive_actions_subject_status",
            "subject_type",
            "subject_id",
            "status",
            "created_at",
        ),
        Index(
            "ix_proactive_actions_status_scheduled",
            "status",
            "scheduled_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    subject_type: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    trigger_type: Mapped[str] = mapped_column(Text, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    deep_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="v1",
        server_default=text("'v1'"),
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("now()"),
    )


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=text("now()"),
    )
    outcome: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "char_length(trim(event_type)) > 0",
            name="ck_processed_events_event_type_not_empty",
        ),
        CheckConstraint(
            "char_length(trim(outcome)) > 0",
            name="ck_processed_events_outcome_not_empty",
        ),
        Index("ix_processed_events_processed_at", "processed_at"),
    )
