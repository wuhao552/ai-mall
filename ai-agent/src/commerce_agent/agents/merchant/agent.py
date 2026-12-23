"""商家运营 Agent 定义（T-13）。"""

from __future__ import annotations

from pathlib import Path

from commerce_agent.agents.merchant.tools import build_merchant_tools
from commerce_agent.services.agent_definition import AgentDefinition
from commerce_agent.services.prompting import load_agent_instructions

_AGENT_DIR = Path(__file__).resolve().parent


def build_merchant_agent() -> AgentDefinition:
    return AgentDefinition(
        channel="merchant",
        role="merchant",
        system_prompt=load_agent_instructions(_AGENT_DIR),
        tools=build_merchant_tools(),
        memory_enabled=False,
    )
