"""the operator's bookkeeping on game requests: open, done or spam (ops.py)

Revision ID: b3e7c2d95f41
Revises: a9d3f6b28e14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b3e7c2d95f41'
down_revision: Union[str, Sequence[str], None] = 'a9d3f6b28e14'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("game_request", sa.Column("status", sa.String(8), nullable=False, server_default="open"))


def downgrade() -> None:
    op.drop_column("game_request", "status")
