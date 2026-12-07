"""conversation mode: chat (web and memory tools) or code (workspace, sandbox, machines)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-07 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("mode", sa.String(length=8), server_default="chat", nullable=False),
    )
    # Chats that existed before had every tool: they keep them.
    op.execute("UPDATE conversations SET mode = 'code'")


def downgrade() -> None:
    op.drop_column("conversations", "mode")
