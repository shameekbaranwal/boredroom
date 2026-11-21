"""the operator's bookkeeping on notes to the developer: open, done or spam, and when
they were first read (ops.py)

Revision ID: a9d3f6b28e14
Revises: c4d9e1a7b512
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a9d3f6b28e14'
down_revision: Union[str, Sequence[str], None] = 'c4d9e1a7b512'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("feedback", sa.Column("status", sa.String(8), nullable=False, server_default="open"))
    op.add_column("feedback", sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("feedback", "seen_at")
    op.drop_column("feedback", "status")
