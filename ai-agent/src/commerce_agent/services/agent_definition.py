"""Agent 定义：一个频道对应一组提示词、工具和模型策略。"""

from __future__ import annotations

from dataclasses import dataclass

from commerce_agent.services.tooling import ToolRegistry


@dataclass(frozen=True, slots=True)
class AgentDefinition:
    channel: str
    role: str
    system_prompt: str
    tools: ToolRegistry
    memory_enabled: bool = False
