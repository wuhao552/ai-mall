"""Agent HTTP 请求体 schema。"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Channel = Literal["shopping", "merchant"]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConversationCreate(_Request):
    channel: Channel


class MessageCreate(_Request):
    content: str = Field(min_length=1, max_length=4000)
    clientMessageId: UUID
