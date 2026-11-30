"""Truco (aprendizaje por refuerzo, entrega T1): partidos y manos jugadas.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "truco_partidos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("rival", sa.String(40), nullable=False),
        sa.Column("a_puntos", sa.Integer, nullable=False),
        sa.Column("puntos_yo", sa.Integer, nullable=False, server_default="0"),
        sa.Column("puntos_rival", sa.Integer, nullable=False, server_default="0"),
        sa.Column("estado", sa.String(20), nullable=False, server_default="en_juego"),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("terminado", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "truco_manos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("partido_id", sa.Integer, sa.ForeignKey("truco_partidos.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("numero", sa.Integer, nullable=False),
        sa.Column("yo_mano", sa.Boolean, nullable=False),
        sa.Column("cartas_yo", sa.JSON, nullable=False),
        sa.Column("cartas_rival", sa.JSON, nullable=False),
        sa.Column("tantos_yo", sa.Integer, nullable=False),
        sa.Column("tantos_rival", sa.Integer, nullable=False),
        sa.Column("eventos", sa.JSON, nullable=False),
        sa.Column("puntos_yo", sa.Integer, nullable=False),
        sa.Column("puntos_rival", sa.Integer, nullable=False),
        sa.Column("motivo", sa.String(80)),
        sa.Column("creada", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("truco_manos")
    op.drop_table("truco_partidos")
