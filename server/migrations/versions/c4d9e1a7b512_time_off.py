"""time off: days someone was away and kept their tenures; closures: days boredroom was down

Revision ID: c4d9e1a7b512
Revises: b8e4f2a6c913
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c4d9e1a7b512'
down_revision: Union[str, Sequence[str], None] = 'b8e4f2a6c913'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "day_off",
        sa.Column("person_id", sa.Integer, sa.ForeignKey("person.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False, server_default="leave"),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "closure",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("declared_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("closure")
    op.drop_table("day_off")
