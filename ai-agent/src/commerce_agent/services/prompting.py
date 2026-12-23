"""Agent 提示词与技能加载、可信/不可信数据组装。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from commerce_agent.core.guardrails import UntrustedBlock, build_guarded_prompt
from commerce_agent.services.timefmt import iso_utc


def load_agent_instructions(agent_dir: Path) -> str:
    """读取 `prompts/system.md` 与该 Agent 目录下全部 `skills/*/SKILL.md`。"""

    system_file = agent_dir / "prompts" / "system.md"
    parts = [system_file.read_text(encoding="utf-8").strip()]
    skills_dir = agent_dir / "skills"
    if skills_dir.is_dir():
        for skill_file in sorted(skills_dir.glob("*/SKILL.md")):
            content = skill_file.read_text(encoding="utf-8").strip()
            if content:
                parts.append(f"## 技能：{skill_file.parent.name}\n\n{content}")
    return "\n\n".join(parts)


def build_system_prompt(
    instructions: str,
    *,
    now: datetime,
    channel: str,
    untrusted_blocks: Sequence[UntrustedBlock] = (),
) -> str:
    """可信指令在前，不可信数据块用固定 fence 隔离在后。"""

    trusted = f"{instructions}\n\n当前时间（UTC）：{iso_utc(now)}。当前会话频道：{channel}。"
    return build_guarded_prompt(trusted, list(untrusted_blocks))
