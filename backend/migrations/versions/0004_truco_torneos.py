"""Truco: torneos.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "truco_torneos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("participantes", sa.JSON, nullable=False),
        sa.Column("repartos", sa.Integer, nullable=False),
        sa.Column("semilla", sa.Integer),
        sa.Column("resultado", sa.JSON),
        sa.Column("llm", sa.JSON),
        sa.Column("estado", sa.String(20), nullable=False, server_default="corriendo"),
        sa.Column("segundos", sa.Float),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("truco_torneos")
