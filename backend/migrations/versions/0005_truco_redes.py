"""Truco: agentes con red neuronal.

Un entrenamiento es de una tabla Q o de una red (`tipo`); la red guarda su configuración
(`config`). El agente de una red guarda sus pesos (npz) y cuántos parámetros tiene.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("truco_entrenamientos", sa.Column("tipo", sa.String(10), nullable=False, server_default="tabla"))
    op.add_column("truco_entrenamientos", sa.Column("config", sa.JSON))
    op.add_column("truco_agentes", sa.Column("pesos", sa.LargeBinary))
    op.add_column("truco_agentes", sa.Column("parametros", sa.Integer))


def downgrade() -> None:
    op.drop_column("truco_agentes", "parametros")
    op.drop_column("truco_agentes", "pesos")
    op.drop_column("truco_entrenamientos", "config")
    op.drop_column("truco_entrenamientos", "tipo")
