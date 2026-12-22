"""AI 服务数据库基线。

本迁移不创建业务表；T-05 在此基础上添加会话、消息、运行与记忆等表。

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-22
"""

from collections.abc import Sequence

revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
