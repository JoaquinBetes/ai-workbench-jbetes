"""Truco (aprendizaje por refuerzo, entrega T1): la mesa y la predicción por Monte Carlo.

Mesa (vos sos el jugador 0; el rival, el 1)
  GET    /truco/rivales                     políticas disponibles para el rival
  POST   /truco/partidos                    empezar un partido (reparte la primera mano)
  GET    /truco/partidos/{id}               estado actual
  POST   /truco/partidos/{id}/accion        tu acción; después juega el rival hasta que te toque
  POST   /truco/partidos/{id}/repartir      siguiente mano
  GET    /truco/historial                   partidos guardados y estadísticas por rival

Monte Carlo
  POST   /truco/montecarlo                  juega N manos entre dos políticas (SSE)

Los partidos en juego viven en memoria (un reinicio los corta); cada mano terminada
se guarda en Postgres. Si la base no responde, se juega igual y se avisa.

Eventos del SSE de Monte Carlo:
  {"type": "inicio",   "episodios": n}
  {"type": "progreso", "resumen": {...}}     cada `cada` manos, con la estimación hasta ahí
  {"type": "fin",      "resumen": {...}, "segundos": s}
  {"type": "error",    "message": "..."}
"""

import asyncio
import json
import logging
import random
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from itertools import count

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..db import Sesion
from ..truco.modelos import TrucoMano, TrucoPartido
from ..truco.montecarlo import Estimacion, simular
from ..truco.motor import Partido
from ..truco.rivales import DESCRIPCIONES, POLITICAS

log = logging.getLogger(__name__)
router = APIRouter(prefix="/truco", tags=["truco"])

YO, RIVAL = 0, 1
MAX_EN_MEMORIA = 50


class Mesa:
    """Un partido en juego: el motor, la política del rival y su fila en la base."""

    def __init__(self, id_: int, rival: str, a_puntos: int, semilla: int | None):
        self.id = id_
        self.rival = rival
        self.partido = Partido(a_puntos=a_puntos, semilla=semilla)
        self.rng = random.Random(None if semilla is None else semilla + 1)
        self.db_id: int | None = None
        self.aviso: str | None = None
        self.mano_guardada = False


_mesas: dict[int, Mesa] = {}
_ids = count(1)


def _mesa(id_: int) -> Mesa:
    m = _mesas.get(id_)
    if m is None:
        raise HTTPException(status_code=404, detail="Ese partido ya no está en la mesa (¿se reinició el servidor?).")
    return m


def _estado(mesa: Mesa) -> dict:
    p = mesa.partido
    mano = p.mano_actual
    return {
        "id": mesa.id,
        "rival": mesa.rival,
        "a_puntos": p.a_puntos,
        "numero_mano": p.numero,
        "puntos": {"yo": p.puntos[YO], "rival": p.puntos[RIVAL]},
        "terminado": p.terminado,
        "ganador": None if p.ganador is None else ("yo" if p.ganador == YO else "rival"),
        "mano": mano.observacion(YO) if mano else None,
        "aviso": mesa.aviso,
    }


def _jugar_rival(mesa: Mesa) -> None:
    """El rival actúa mientras sea su turno."""
    mano = mesa.partido.mano_actual
    politica = POLITICAS[mesa.rival]
    while mano and not mano.terminada and mano.actor() == RIVAL:
        mano.aplicar(RIVAL, politica(mano.observacion(RIVAL, con_eventos=False), mesa.rng))


async def _guardar_partido(mesa: Mesa) -> None:
    try:
        async with Sesion() as sesion:
            fila = TrucoPartido(rival=mesa.rival, a_puntos=mesa.partido.a_puntos)
            sesion.add(fila)
            await sesion.commit()
            mesa.db_id = fila.id
    except Exception as e:  # sin base se juega igual
        log.warning("No se pudo guardar el partido de Truco: %s", e)
        mesa.aviso = "La base de datos no responde: este partido no se va a guardar en el historial."


async def _cerrar_mano(mesa: Mesa) -> None:
    """Si la mano terminó: suma al partido y la guarda (una sola vez)."""
    p = mesa.partido
    mano = p.mano_actual
    if not mano or not mano.terminada or mesa.mano_guardada:
        return
    p.cerrar_mano()
    mesa.mano_guardada = True
    if mesa.db_id is None:
        return
    try:
        async with Sesion() as sesion:
            sesion.add(
                TrucoMano(
                    partido_id=mesa.db_id,
                    numero=p.numero,
                    yo_mano=mano.mano == YO,
                    cartas_yo=[list(c) for c in mano.iniciales[YO]],
                    cartas_rival=[list(c) for c in mano.iniciales[RIVAL]],
                    tantos_yo=mano.tantos(YO),
                    tantos_rival=mano.tantos(RIVAL),
                    eventos=mano.eventos,
                    puntos_yo=mano.puntos[YO],
                    puntos_rival=mano.puntos[RIVAL],
                    motivo=mano.motivo,
                )
            )
            fila = await sesion.get(TrucoPartido, mesa.db_id)
            if fila:
                fila.puntos_yo, fila.puntos_rival = p.puntos[YO], p.puntos[RIVAL]
                if p.terminado:
                    fila.estado = "ganado" if p.ganador == YO else "perdido"
                    fila.terminado = datetime.now(UTC)
            await sesion.commit()
    except Exception as e:
        log.warning("No se pudo guardar la mano de Truco: %s", e)
        mesa.aviso = "La base de datos no responde: las manos de ahora no se guardan en el historial."


async def _repartir(mesa: Mesa) -> None:
    mesa.partido.repartir()
    mesa.mano_guardada = False
    _jugar_rival(mesa)  # si el rival es mano, ya hace lo suyo
    await _cerrar_mano(mesa)


# --- Mesa ------------------------------------------------------------------------


@router.get("/rivales")
async def rivales():
    return [{"id": k, "descripcion": DESCRIPCIONES[k]} for k in POLITICAS]


class PartidoEntrada(BaseModel):
    rival: str = Field("heuristico", description="aleatorio | heuristico")
    a_puntos: int = Field(15, description="15 o 30")
    semilla: int | None = None


@router.post("/partidos")
async def empezar(req: PartidoEntrada):
    if req.rival not in POLITICAS:
        raise HTTPException(status_code=422, detail=f"Rival desconocido: {req.rival}")
    if req.a_puntos not in (15, 30):
        raise HTTPException(status_code=422, detail="El partido es a 15 o a 30.")
    mesa = Mesa(next(_ids), req.rival, req.a_puntos, req.semilla)
    _mesas[mesa.id] = mesa
    while len(_mesas) > MAX_EN_MEMORIA:  # los más viejos se van
        _mesas.pop(next(iter(_mesas)))
    await _guardar_partido(mesa)
    await _repartir(mesa)
    return _estado(mesa)


@router.get("/partidos/{id_}")
async def ver(id_: int):
    return _estado(_mesa(id_))


class AccionEntrada(BaseModel):
    accion: str = Field(..., max_length=40)


@router.post("/partidos/{id_}/accion")
async def accionar(id_: int, req: AccionEntrada):
    mesa = _mesa(id_)
    mano = mesa.partido.mano_actual
    if mano is None or mano.terminada:
        raise HTTPException(status_code=409, detail="La mano terminó: repartí de nuevo.")
    try:
        mano.aplicar(YO, req.accion)
    except ValueError:
        raise HTTPException(status_code=422, detail="Esa acción no está permitida ahora.") from None
    _jugar_rival(mesa)
    await _cerrar_mano(mesa)
    return _estado(mesa)


@router.post("/partidos/{id_}/repartir")
async def repartir(id_: int):
    mesa = _mesa(id_)
    mano = mesa.partido.mano_actual
    if mesa.partido.terminado:
        raise HTTPException(status_code=409, detail="El partido terminó.")
    if mano is not None and not mano.terminada:
        raise HTTPException(status_code=409, detail="La mano todavía no terminó.")
    await _repartir(mesa)
    return _estado(mesa)


@router.get("/historial")
async def historial():
    """Últimos partidos y, por rival, cómo te va: partidos, manos y puntos por mano."""
    try:
        async with Sesion() as sesion:
            partidos = (await sesion.scalars(select(TrucoPartido).order_by(TrucoPartido.id.desc()).limit(30))).all()
            filas = (
                await sesion.execute(
                    select(
                        TrucoPartido.rival,
                        func.count(TrucoMano.id),
                        func.coalesce(func.sum(TrucoMano.puntos_yo), 0),
                        func.coalesce(func.sum(TrucoMano.puntos_rival), 0),
                    )
                    .join(TrucoMano, TrucoMano.partido_id == TrucoPartido.id)
                    .group_by(TrucoPartido.rival)
                )
            ).all()
            resultados = (
                await sesion.execute(
                    select(TrucoPartido.rival, TrucoPartido.estado, func.count()).group_by(TrucoPartido.rival, TrucoPartido.estado)
                )
            ).all()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"La base de datos no responde: {e}") from None
    por_rival: dict[str, dict] = {}
    for rival, manos, yo, el in filas:
        por_rival[rival] = {"manos": manos, "puntos_yo": int(yo), "puntos_rival": int(el), "ganados": 0, "perdidos": 0}
    for rival, estado, n in resultados:
        d = por_rival.setdefault(rival, {"manos": 0, "puntos_yo": 0, "puntos_rival": 0, "ganados": 0, "perdidos": 0})
        if estado == "ganado":
            d["ganados"] = n
        elif estado == "perdido":
            d["perdidos"] = n
    return {
        "partidos": [
            {
                "id": p.id,
                "rival": p.rival,
                "a_puntos": p.a_puntos,
                "puntos_yo": p.puntos_yo,
                "puntos_rival": p.puntos_rival,
                "estado": p.estado,
                "creado": p.creado.isoformat() if p.creado else None,
            }
            for p in partidos
        ],
        "por_rival": por_rival,
    }


# --- Monte Carlo -----------------------------------------------------------------


class MonteCarloEntrada(BaseModel):
    yo: str = Field("heuristico", description="política del jugador cuyo valor se estima")
    rival: str = Field("heuristico")
    episodios: int = Field(20000, ge=100, le=500_000)
    semilla: int | None = 42


def _sse(evento: dict) -> str:
    return f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"


@router.post("/montecarlo")
async def montecarlo(req: MonteCarloEntrada):
    for pol in (req.yo, req.rival):
        if pol not in POLITICAS:
            raise HTTPException(status_code=422, detail=f"Política desconocida: {pol}")

    async def eventos() -> AsyncIterator[str]:
        est = Estimacion()
        rng = random.Random(req.semilla)
        yield _sse({"type": "inicio", "episodios": req.episodios})
        t0 = time.perf_counter()
        # Puntos de la curva en escala logarítmica (así se ve bien cómo se achica el intervalo).
        marcas = sorted({min(req.episodios, round(10 ** (k / 8))) for k in range(16, 8 * 6)} | {req.episodios})
        ultimo_envio = 0.0
        try:
            hechos = 0
            for marca in marcas:
                if marca <= hechos:
                    continue
                # Cada tramo corre en un hilo: la app sigue respondiendo mientras simula.
                await asyncio.to_thread(simular, est, req.yo, req.rival, marca - hechos, rng)
                hechos = marca
                est.marcar_curva()
                ahora = time.perf_counter()
                if ahora - ultimo_envio > 0.25 or hechos == req.episodios:
                    ultimo_envio = ahora
                    yield _sse({"type": "progreso", "resumen": est.resumen()})
            yield _sse({"type": "fin", "resumen": est.resumen(), "segundos": time.perf_counter() - t0})
        except Exception as e:  # pragma: no cover - para que el cliente se entere
            yield _sse({"type": "error", "message": str(e)})

    return StreamingResponse(
        eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
