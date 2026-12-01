"""Tablas del Truco: partidos y manos jugadas en la mesa.

Cada mano guarda las cartas de los dos, todo lo que pasó (los eventos del motor, con
jugador 0 = vos y 1 = el rival) y los puntos. Es la experiencia de la que va a
aprender el agente.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, LargeBinary, String, func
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


class TrucoEntrenamiento(Base):
    """Una corrida de entrenamiento: algoritmo, hiperparámetros y su curva de aprendizaje.

    `tipo` = "tabla" (Q tabular) o "red" (Q con una red neuronal; para la red, `alfa` es la
    tasa de aprendizaje de Adam, `epsilon` el ε final y `config` el resto).
    """

    __tablename__ = "truco_entrenamientos"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10), default="tabla", server_default="tabla")
    config: Mapped[dict | None] = mapped_column(JSON)
    algoritmo: Mapped[str] = mapped_column(String(20))
    rival: Mapped[str] = mapped_column(String(40))
    episodios: Mapped[int] = mapped_column(Integer)
    alfa: Mapped[float]
    gamma: Mapped[float]
    epsilon: Mapped[float]
    semilla: Mapped[int | None] = mapped_column(Integer)
    curva: Mapped[list] = mapped_column(JSON, default=list)
    estado: Mapped[str] = mapped_column(String(20), default="corriendo")  # corriendo | listo | cancelado | error
    segundos: Mapped[float | None]
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    agentes: Mapped[list["TrucoAgente"]] = relationship(
        back_populates="entrenamiento", order_by="TrucoAgente.episodios", cascade="all, delete-orphan"
    )


class TrucoAgente(Base):
    """Una foto de la tabla Q (o de los pesos de la red) en un momento del entrenamiento:
    un rival al que se le puede jugar."""

    __tablename__ = "truco_agentes"

    id: Mapped[int] = mapped_column(primary_key=True)
    entrenamiento_id: Mapped[int] = mapped_column(ForeignKey("truco_entrenamientos.id", ondelete="CASCADE"), index=True)
    episodios: Mapped[int] = mapped_column(Integer)
    estados: Mapped[int] = mapped_column(Integer)
    pares: Mapped[int] = mapped_column(Integer)
    evaluacion: Mapped[dict] = mapped_column(JSON)
    tabla: Mapped[dict] = mapped_column(JSON)  # {estado: {accion: [Q, N]}} (vacía si es una red)
    pesos: Mapped[bytes | None] = mapped_column(LargeBinary)  # npz con los pesos de la red
    parametros: Mapped[int | None] = mapped_column(Integer)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entrenamiento: Mapped[TrucoEntrenamiento] = relationship(back_populates="agentes")


class TrucoTorneo(Base):
    """Un torneo todos contra todos: quiénes jugaron y cómo salió."""

    __tablename__ = "truco_torneos"

    id: Mapped[int] = mapped_column(primary_key=True)
    participantes: Mapped[list] = mapped_column(JSON)
    repartos: Mapped[int] = mapped_column(Integer)
    semilla: Mapped[int | None] = mapped_column(Integer)
    resultado: Mapped[dict | None] = mapped_column(JSON)
    llm: Mapped[dict | None] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(20), default="corriendo")
    segundos: Mapped[float | None]
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
