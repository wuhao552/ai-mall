"""消费者导购 Agent 定义（T-10/T-11）。"""

from __future__ import annotations

from pathlib import Path

from commerce_agent.agents.shopping.tools import build_shopping_tools
from commerce_agent.services.agent_definition import AgentDefinition
from commerce_agent.services.prompting import load_agent_instructions

_AGENT_DIR = Path(__file__).resolve().parent


def build_shopping_agent() -> AgentDefinition:
    return AgentDefinition(
        channel="shopping",
        role="customer",
        system_prompt=load_agent_instructions(_AGENT_DIR),
        tools=build_shopping_tools(),
        memory_enabled=True,
    )
