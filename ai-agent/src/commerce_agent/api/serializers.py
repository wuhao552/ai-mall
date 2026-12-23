"""Agent 库模型 → API JSON（camelCase）序列化。"""

from __future__ import annotations

from typing import Any

from commerce_agent.db.models import (
    Conversation,
    MemoryFact,
    Message,
    ProactiveAction,
)
from commerce_agent.services.timefmt import iso_utc


def conversation_json(conversation: Conversation) -> dict[str, Any]:
    return {
        "id": str(conversation.id),
        "channel": conversation.channel,
        "title": conversation.title,
        "createdAt": iso_utc(conversation.created_at),
        "lastMessageAt": (
            iso_utc(conversation.last_message_at)
            if conversation.last_message_at is not None
            else None
        ),
    }


def message_json(message: Message) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "role": message.role,
        "createdAt": iso_utc(message.created_at),
        "parts": message.parts,
    }


def memory_json(fact: MemoryFact) -> dict[str, Any]:
    return {
        "id": str(fact.id),
        "factKey": fact.fact_key,
        "value": fact.value,
        "confidence": float(fact.confidence),
        "sourceSummary": "来自你的对话" if fact.source_type == "MESSAGE" else "来自其他来源",
        "expiresAt": iso_utc(fact.expires_at) if fact.expires_at is not None else None,
        "createdAt": iso_utc(fact.created_at),
    }


def action_json(action: ProactiveAction, *, include_status: bool = False) -> dict[str, Any]:
    payload = {
        "id": str(action.id),
        "triggerType": action.trigger_type,
        "title": action.title or "",
        "body": action.body or "",
        "payload": action.payload if isinstance(action.payload, dict) else {},
        "deepLink": action.deep_link,
        "expiresAt": iso_utc(action.expires_at) if action.expires_at is not None else None,
    }
    if include_status:
        payload["status"] = action.status
    return payload
