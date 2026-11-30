"""Truco: entrenamientos y agentes (tablas Q guardadas).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "truco_entrenamientos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("algoritmo", sa.String(20), nullable=False),
        sa.Column("rival", sa.String(40), nullable=False),
        sa.Column("episodios", sa.Integer, nullable=False),
        sa.Column("alfa", sa.Float, nullable=False),
        sa.Column("gamma", sa.Float, nullable=False),
        sa.Column("epsilon", sa.Float, nullable=False),
        sa.Column("semilla", sa.Integer),
        sa.Column("curva", sa.JSON, nullable=False),
        sa.Column("estado", sa.String(20), nullable=False, server_default="corriendo"),
        sa.Column("segundos", sa.Float),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "truco_agentes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "entrenamiento_id", sa.Integer, sa.ForeignKey("truco_entrenamientos.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column("episodios", sa.Integer, nullable=False),
        sa.Column("estados", sa.Integer, nullable=False),
        sa.Column("pares", sa.Integer, nullable=False),
        sa.Column("evaluacion", sa.JSON, nullable=False),
        sa.Column("tabla", sa.JSON, nullable=False),
        sa.Column("creado", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("truco_agentes")
    op.drop_table("truco_entrenamientos")
