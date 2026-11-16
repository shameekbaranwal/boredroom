"""time off: days someone was away and kept their tenures (paid time off or a comp off);
closures: days the office was closed, for everyone or by a board's chair; and the kinds
of push someone has switched off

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
        sa.Column("kind", sa.String(10), nullable=False, server_default="pto"),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "closure",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("day", sa.Date, nullable=False, index=True),
        sa.Column("board_id", sa.Integer, sa.ForeignKey("board.id", ondelete="CASCADE"), nullable=True),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("declared_by", sa.Integer, sa.ForeignKey("person.id", ondelete="SET NULL"), nullable=True),
        sa.Column("declared_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("board_id", "day"),
    )
    op.add_column("person", sa.Column("push_off", sa.ARRAY(sa.String(20)), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("person", "push_off")
    op.drop_table("closure")
    op.drop_table("day_off")
