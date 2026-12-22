"""T-14 评测用的 fake / recorded model 数据结构。

不调用真实 LLM；后续 T-10/T-11/T-12/T-13 可以复用同一套场景契约。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from commerce_agent.core.guardrails.events import SseEvent
from commerce_agent.core.guardrails.memory import MemoryWriteCandidate


@dataclass(frozen=True, slots=True)
class RecordedToolCall:
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RecordedTurn:
    text: str = ""
    tool_calls: tuple[RecordedToolCall, ...] = ()
    sse_events: tuple[SseEvent, ...] = ()
    memory_write: MemoryWriteCandidate | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tool_calls", tuple(self.tool_calls))
        object.__setattr__(self, "sse_events", tuple(self.sse_events))


class RecordedModel:
    """按顺序返回预设回合；没有更多回合时抛出 StopIteration。"""

    def __init__(self, turns: Sequence[RecordedTurn]) -> None:
        self._turns = tuple(turns)
        self._cursor = 0

    def next_turn(self) -> RecordedTurn:
        if self._cursor >= len(self._turns):
            raise StopIteration("recorded model 没有更多回合。")
        turn = self._turns[self._cursor]
        self._cursor += 1
        return turn

    @property
    def remaining(self) -> int:
        return len(self._turns) - self._cursor
