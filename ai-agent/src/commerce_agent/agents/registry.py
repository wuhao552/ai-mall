"""频道 → Agent 定义注册点。T-13 注册 merchant 频道后与 shopping 共用运行时。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from commerce_agent.agents.merchant.agent import build_merchant_agent
from commerce_agent.agents.merchant.proactive import MerchantProactiveRules
from commerce_agent.agents.shopping.agent import build_shopping_agent
from commerce_agent.clients import BackendClient
from commerce_agent.core.config import Settings
from commerce_agent.proactive.engine import ProactiveEngine
from commerce_agent.proactive.store import ProactiveStore
from commerce_agent.services.agent_definition import AgentDefinition
from commerce_agent.services.timefmt import utcnow


def build_agent_definitions() -> dict[str, AgentDefinition]:
    agents = (build_shopping_agent(), build_merchant_agent())
    return {agent.channel: agent for agent in agents}


def build_proactive_engine(
    *,
    store: ProactiveStore,
    backend: BackendClient,
    settings: Settings,
    clock: Callable[[], datetime] = utcnow,
) -> ProactiveEngine:
    """装配主动引擎，并由 T-13 注册商家侧评估器。"""

    engine = ProactiveEngine(store=store, backend=backend, settings=settings, clock=clock)
    MerchantProactiveRules(backend=backend, settings=settings).register(engine)
    return engine
