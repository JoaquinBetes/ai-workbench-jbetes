"""Tablas del Truco: partidos y manos jugadas en la mesa.

Cada mano guarda las cartas de los dos, todo lo que pasó (los eventos del motor, con
jugador 0 = vos y 1 = el rival) y los puntos. Es la experiencia de la que va a
aprender el agente en la entrega T2.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


class TrucoPartido(Base):
    __tablename__ = "truco_partidos"

    id: Mapped[int] = mapped_column(primary_key=True)
    rival: Mapped[str] = mapped_column(String(40))
    a_puntos: Mapped[int] = mapped_column(Integer)
    puntos_yo: Mapped[int] = mapped_column(Integer, default=0)
    puntos_rival: Mapped[int] = mapped_column(Integer, default=0)
    estado: Mapped[str] = mapped_column(String(20), default="en_juego")  # en_juego | ganado | perdido | abandonado
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    terminado: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    manos: Mapped[list["TrucoMano"]] = relationship(
        back_populates="partido", order_by="TrucoMano.numero", cascade="all, delete-orphan"
    )


class TrucoMano(Base):
    __tablename__ = "truco_manos"

    id: Mapped[int] = mapped_column(primary_key=True)
    partido_id: Mapped[int] = mapped_column(ForeignKey("truco_partidos.id", ondelete="CASCADE"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    yo_mano: Mapped[bool]
    cartas_yo: Mapped[list] = mapped_column(JSON)
    cartas_rival: Mapped[list] = mapped_column(JSON)
    tantos_yo: Mapped[int] = mapped_column(Integer)
    tantos_rival: Mapped[int] = mapped_column(Integer)
    eventos: Mapped[list] = mapped_column(JSON)
    puntos_yo: Mapped[int] = mapped_column(Integer)
    puntos_rival: Mapped[int] = mapped_column(Integer)
    motivo: Mapped[str | None] = mapped_column(String(80))
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    partido: Mapped[TrucoPartido] = relationship(back_populates="manos")
