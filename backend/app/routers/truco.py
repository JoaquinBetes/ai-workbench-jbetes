"""Truco (aprendizaje por refuerzo): la mesa y la predicción por Monte Carlo.

Mesa (vos sos el jugador 0; el rival, el 1)
  GET    /truco/rivales                     políticas disponibles para el rival
  POST   /truco/partidos                    empezar un partido (reparte la primera mano)
  GET    /truco/partidos/{id}               estado actual
  POST   /truco/partidos/{id}/accion        tu acción; después juega el rival hasta que te toque
  POST   /truco/partidos/{id}/repartir      siguiente mano
  GET    /truco/historial                   partidos guardados y estadísticas por rival

Consejo
  GET    /truco/partidos/{id}/consejo?agente=N   Q(s,a) de un agente para tu decisión actual

Monte Carlo
  POST   /truco/montecarlo                  juega N manos entre dos políticas (SSE)

Agentes que aprenden
  POST   /truco/entrenar                    entrena una tabla Q (SSE); guarda fotos en el camino
  GET    /truco/entrenamientos              entrenamientos con su curva y sus agentes
  DELETE /truco/entrenamientos/{id}         borra un entrenamiento y sus agentes
  GET    /truco/agentes/{id}/aprendido      resúmenes de la tabla Q (o de la red)

Red neuronal (Q aproximada; entrena en la GPU si hay)
  GET    /truco/red/dispositivo             dónde entrena: GPU o CPU
  POST   /truco/red/entrenar                entrena una red (SSE); guarda el agente al final
  GET    /truco/agentes/{id}/tanteador      V(s) y la decisión ante una falta envido según el tanteador

Faroles y explotabilidad
  POST   /truco/faroles                     mapa de cantos de una política y sus faroles
  POST   /truco/explotar                    respuesta óptima aprendida contra una política congelada (SSE)

Off-policy
  POST   /truco/offpolicy                   V de π con manos jugadas por b: importance sampling (SSE)

Torneo
  POST   /truco/torneo                      todos contra todos con repartos duplicados, Elo y Bradley-Terry (SSE)
  GET    /truco/torneos                     torneos guardados

Un LLM de Ollama ("llm:<modelo>", "~p" para que razone) juega en la mesa y en el torneo.

Una política se nombra "aleatorio", "heuristico" o "agente:<id>" (greedy), con modificadores
opcionales: "~t<τ>" softmax de temperatura τ (agentes) y "~e<ε>" mezcla con el azar.

Los partidos en juego viven en memoria (un reinicio los corta); cada mano terminada
se guarda en Postgres. Si la base no responde, se juega igual y se avisa.

Eventos del SSE de entrenamiento:
  {"type": "inicio",   "entrenamiento_id": id | null, "episodios": n}
  {"type": "progreso", "punto": {...}, "estados": e, "pares": p}   en cada punto de evaluación
  {"type": "agente",   "agente": {...}}                             una foto guardada
  {"type": "aviso",    "message": "..."}
  {"type": "fin",      "entrenamiento": {...}}
  {"type": "error",    "message": "..."}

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

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from ollama import AsyncClient
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..db import Sesion
from ..ollama_client import get_ollama
from ..truco import agente as ag
from ..truco import faroles as fa
from ..truco import llm as lm
from ..truco import offpolicy as op
from ..truco import politicas as pl
from ..truco import red as rd
from ..truco import torneo as tor
from ..truco.modelos import (
    TrucoAgente,
    TrucoEntrenamiento,
    TrucoMano,
    TrucoPartido,
    TrucoTorneo,
)
from ..truco.montecarlo import Estimacion, simular
from ..truco.motor import Partido
from ..truco.rivales import DESCRIPCIONES, POLITICAS

log = logging.getLogger(__name__)
router = APIRouter(prefix="/truco", tags=["truco"])

YO, RIVAL = 0, 1
MAX_EN_MEMORIA = 50


# --- Políticas: las fijas y las de los agentes guardados ----------------------------

_tablas: dict[int, ag.TablaQ | rd.RedQ] = {}  # cache de tablas Q y redes ya leídas de la base
_analisis: dict[tuple[str, int], dict] = {}  # lo aprendido y el tanteador de cada red (tardan)


async def _valores(agente_id: int) -> ag.TablaQ | rd.RedQ:
    """La tabla Q o la red de un agente guardado."""
    if agente_id not in _tablas:
        try:
            async with Sesion() as sesion:
                fila = await sesion.get(TrucoAgente, agente_id, options=[selectinload(TrucoAgente.entrenamiento)])
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"La base de datos no responde: {e}") from None
        if fila is None:
            raise HTTPException(status_code=404, detail="Ese agente no existe.")
        if fila.pesos:
            _tablas[agente_id] = rd.RedQ.de_bytes(fila.pesos, info=dict(fila.entrenamiento.config or {}))
        else:
            _tablas[agente_id] = ag.TablaQ.de_json(fila.tabla)
    return _tablas[agente_id]


async def _politica(nombre: str) -> pl.Politica:
    """Arma una política por su nombre: "heuristico", "agente:7", "agente:7~t0.5", "heuristico~e0.2"…"""
    if lm.es_llm(nombre):
        raise HTTPException(status_code=422, detail="Un LLM juega en la mesa y en el torneo; acá hace falta saber π(a|s) o jugar miles de manos.")
    try:
        pl.parsear(nombre)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    agente_id = pl.id_agente(nombre)
    tabla = await _valores(agente_id) if agente_id is not None else None
    return pl.construir(nombre, tabla)


def _jugador_llm(nombre: str, ollama: AsyncClient) -> lm.JugadorLLM:
    try:
        modelo, pensar = lm.parsear_llm(nombre)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return lm.JugadorLLM(ollama, modelo, pensar=pensar)


def _nombre_agente(a: TrucoAgente, e: TrucoEntrenamiento) -> str:
    algoritmo = ag.NOMBRE_ALGORITMO.get(e.algoritmo, e.algoritmo)
    if e.tipo == "red":
        unidad = "partidos" if (e.config or {}).get("objetivo") == "partido" else "manos"
        return f"Red {algoritmo} #{e.id} · {a.episodios:,} {unidad}".replace(",", ".")
    return f"{algoritmo} #{e.id} · {a.episodios:,} manos".replace(",", ".")


def _agente_json(a: TrucoAgente, e: TrucoEntrenamiento) -> dict:
    return {
        "id": a.id,
        "politica": f"agente:{a.id}",
        "nombre": _nombre_agente(a, e),
        "entrenamiento_id": e.id,
        "algoritmo": e.algoritmo,
        "rival": e.rival,
        "episodios": a.episodios,
        "estados": a.estados,
        "pares": a.pares,
        "evaluacion": a.evaluacion,
        "tipo": e.tipo,
        "parametros": a.parametros,
        "config": e.config,
    }


class Mesa:
    """Un partido en juego: el motor, la política del rival y su fila en la base."""

    def __init__(self, id_: int, rival: str, politica, a_puntos: int, semilla: int | None):
        self.id = id_
        self.rival = rival
        self.politica = politica  # pl.Politica o lm.JugadorLLM
        self.razones: list[dict] = []  # lo que dijo el LLM en la mano actual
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
        "razones_rival": mesa.razones,
        "llm": mesa.politica.estadisticas() if isinstance(mesa.politica, lm.JugadorLLM) else None,
    }


async def _jugar_rival(mesa: Mesa) -> None:
    """El rival actúa mientras sea su turno (si es un LLM, cada decisión es una consulta a Ollama)."""
    mano = mesa.partido.mano_actual
    while mano and not mano.terminada and mano.actor() == RIVAL:
        obs = mano.observacion(RIVAL, con_eventos=False)
        if isinstance(mesa.politica, lm.JugadorLLM):
            accion, razon = await mesa.politica.decidir(obs, mesa.rng)
            if razon:
                mesa.razones.append({"accion": accion, "texto": lm._texto_accion(accion), "razon": razon})
        else:
            accion = mesa.politica(obs, mesa.rng)
        mano.aplicar(RIVAL, accion)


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
    mesa.razones = []
    await _jugar_rival(mesa)  # si el rival es mano, ya hace lo suyo
    await _cerrar_mano(mesa)


# --- Mesa ------------------------------------------------------------------------


@router.get("/rivales")
async def rivales():
    """Las políticas fijas y, si la base responde, los agentes guardados."""
    fijas = [{"id": k, "nombre": {"heuristico": "Heurístico", "aleatorio": "Aleatorio"}[k], "descripcion": DESCRIPCIONES[k], "agente": None} for k in POLITICAS]
    try:
        async with Sesion() as sesion:
            filas = (
                await sesion.execute(
                    select(TrucoAgente, TrucoEntrenamiento)
                    .join(TrucoEntrenamiento, TrucoAgente.entrenamiento_id == TrucoEntrenamiento.id)
                    .order_by(TrucoAgente.id.desc())
                )
            ).all()
    except Exception:
        filas = []
    agentes = [
        {"id": f"agente:{a.id}", "nombre": _nombre_agente(a, e), "descripcion": _descripcion_agente(a, e), "agente": _agente_json(a, e)}
        for a, e in filas
    ]
    return fijas + agentes


def _descripcion_agente(a: TrucoAgente, e: TrucoEntrenamiento) -> str:
    contra = {"propio": "contra sí mismo", "heuristico": "contra el heurístico", "aleatorio": "contra el aleatorio"}.get(e.rival)
    if contra is None:
        contra = f"contra el agente {pl.id_agente(e.rival)}" if pl.id_agente(e.rival) else f"contra {e.rival}"
    if e.tipo == "red":
        c = e.config or {}
        para = f"ganar partidos a {c.get('a_puntos', 15)}" if c.get("objetivo") == "partido" else "sumar puntos en cada mano"
        return f"Red neuronal entrenada {contra} para {para}. Juega la acción de mayor Q; siempre tiene una opinión, también en situaciones que nunca vio."
    return f"Tabla Q entrenada {contra}. Juega la acción de mayor Q; si nunca vio la situación, juega como el heurístico."


class PartidoEntrada(BaseModel):
    rival: str = Field("heuristico", max_length=70, description="aleatorio | heuristico | agente:<id> | llm:<modelo>")
    a_puntos: int = Field(15, description="15 o 30")
    semilla: int | None = None


@router.post("/partidos")
async def empezar(req: PartidoEntrada, request: Request):
    if req.a_puntos not in (15, 30):
        raise HTTPException(status_code=422, detail="El partido es a 15 o a 30.")
    politica = _jugador_llm(req.rival, get_ollama(request)) if lm.es_llm(req.rival) else await _politica(req.rival)
    mesa = Mesa(next(_ids), req.rival, politica, req.a_puntos, req.semilla)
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
    await _jugar_rival(mesa)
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


@router.get("/partidos/{id_}/consejo")
async def consejo(id_: int, agente: int):
    """Qué opina un agente de tu decisión actual: su clave de estado y Q(s,a) de cada acción."""
    mesa = _mesa(id_)
    mano = mesa.partido.mano_actual
    if mano is None or mano.terminada or mano.actor() != YO:
        return {"estado": None, "descripcion": [], "opciones": [], "elige": None, "conocido": False}
    valores = await _valores(agente)
    obs = mano.observacion(YO, con_eventos=False)
    return rd.consejo(valores, obs) if isinstance(valores, rd.RedQ) else ag.consejo(valores, obs)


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
    yo: str = Field("heuristico", max_length=40, description="política del jugador cuyo valor se estima")
    rival: str = Field("heuristico", max_length=40)
    episodios: int = Field(20000, ge=100, le=500_000)
    semilla: int | None = 42


def _sse(evento: dict) -> str:
    return f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"


@router.post("/montecarlo")
async def montecarlo(req: MonteCarloEntrada):
    pol_yo, pol_rival = await _politica(req.yo), await _politica(req.rival)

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
                await asyncio.to_thread(simular, est, pol_yo, pol_rival, marca - hechos, rng)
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


# --- Agentes que aprenden ----------------------------------------------------------

EVAL_N = 1000  # manos por rival en cada punto de la curva
EVAL_FINAL_N = 3000
SEMILLA_EVAL = 777  # las mismas manos para todos los agentes: la comparación es pareada
FOTOS = (1_000, 10_000, 100_000)  # además de la última


class EntrenamientoEntrada(BaseModel):
    algoritmo: str = Field("q_learning", description="monte_carlo | sarsa | q_learning")
    rival: str = Field("propio", max_length=40, description="propio (contra sí mismo) o cualquier política: heuristico, agente:7, agente:7~t0.5…")
    episodios: int = Field(50_000, ge=1_000, le=500_000)
    alfa: float = Field(0.1, gt=0, le=1)
    gamma: float = Field(1.0, ge=0, le=1)
    epsilon: float = Field(0.1, ge=0, le=1)
    semilla: int | None = 42


def _marcas(total: int) -> list[int]:
    """Puntos de evaluación en escala logarítmica, más las fotos y el final."""
    marcas = {round(10 ** (k / 4)) for k in range(10, 40)}  # de ~316 a ~8 millones
    marcas |= set(FOTOS)
    return sorted(m for m in marcas | {total} if 0 < m <= total)


def _entrenar_tramo(tabla: ag.TablaQ, cfg: ag.Config, n: int, rng: random.Random, rival=None) -> float:
    suma = 0
    for _ in range(n):
        suma += ag.entrenar_mano(tabla, cfg, rng, rival)
    return suma / n


def _evaluar(tabla: ag.TablaQ, n: int) -> dict:
    politica = ag.politica_de(tabla)
    return {rival: ag.evaluar(politica, rival, n, SEMILLA_EVAL) for rival in ("heuristico", "aleatorio")}


def _entrenamiento_json(e: TrucoEntrenamiento, agentes: list[TrucoAgente] | None = None) -> dict:
    return {
        "id": e.id,
        "tipo": e.tipo,
        "config": e.config,
        "algoritmo": e.algoritmo,
        "rival": e.rival,
        "episodios": e.episodios,
        "alfa": e.alfa,
        "gamma": e.gamma,
        "epsilon": e.epsilon,
        "semilla": e.semilla,
        "curva": e.curva,
        "estado": e.estado,
        "segundos": e.segundos,
        "creado": e.creado.isoformat() if e.creado else None,
        "agentes": [_agente_json(a, e) for a in (agentes if agentes is not None else e.agentes)],
    }


@router.post("/entrenar")
async def entrenar(req: EntrenamientoEntrada):
    if req.algoritmo not in ag.ALGORITMOS:
        raise HTTPException(status_code=422, detail=f"Algoritmo desconocido: {req.algoritmo}")
    rival_politica = None if req.rival == "propio" else await _politica(req.rival)
    cfg = ag.Config(algoritmo=req.algoritmo, rival=req.rival, alfa=req.alfa, gamma=req.gamma, epsilon=req.epsilon)

    async def eventos() -> AsyncIterator[str]:
        tabla = ag.TablaQ()
        rng = random.Random(req.semilla)
        curva: list[dict] = []
        t0 = time.perf_counter()
        entrenamiento_id: int | None = None
        try:
            async with Sesion() as sesion:
                fila = TrucoEntrenamiento(
                    algoritmo=req.algoritmo, rival=req.rival, episodios=req.episodios,
                    alfa=req.alfa, gamma=req.gamma, epsilon=req.epsilon, semilla=req.semilla, curva=[],
                )
                sesion.add(fila)
                await sesion.commit()
                entrenamiento_id = fila.id
        except Exception as e:
            log.warning("No se pudo guardar el entrenamiento: %s", e)
        yield _sse({"type": "inicio", "entrenamiento_id": entrenamiento_id, "episodios": req.episodios})
        if entrenamiento_id is None:
            yield _sse({"type": "aviso", "message": "La base de datos no responde: el agente se entrena igual, pero no se va a guardar."})

        estado_final = "error"
        try:
            hechos = 0
            for marca in _marcas(req.episodios):
                media = await asyncio.to_thread(_entrenar_tramo, tabla, cfg, marca - hechos, rng, rival_politica)
                hechos = marca
                es_foto = marca in FOTOS or marca == req.episodios
                ev = await asyncio.to_thread(_evaluar, tabla, EVAL_FINAL_N if marca == req.episodios else EVAL_N)
                punto = {
                    "n": marca,
                    "entrenamiento": media,
                    "heuristico": ev["heuristico"],
                    "aleatorio": ev["aleatorio"],
                    "estados": tabla.estados,
                    "pares": tabla.pares,
                    "segundos": time.perf_counter() - t0,
                }
                curva.append(punto)
                yield _sse({"type": "progreso", "punto": punto})
                if es_foto and entrenamiento_id is not None:
                    foto = tabla.copia()
                    try:
                        async with Sesion() as sesion:
                            e = await sesion.get(TrucoEntrenamiento, entrenamiento_id)
                            a = TrucoAgente(
                                entrenamiento_id=entrenamiento_id, episodios=marca, estados=foto.estados,
                                pares=foto.pares, evaluacion=ev, tabla=foto.a_json(),
                            )
                            sesion.add(a)
                            e.curva = list(curva)
                            await sesion.commit()
                            _tablas[a.id] = foto
                            yield _sse({"type": "agente", "agente": _agente_json(a, e)})
                    except Exception as e:
                        log.warning("No se pudo guardar el agente: %s", e)
                        yield _sse({"type": "aviso", "message": "No se pudo guardar esta foto del agente."})
            estado_final = "listo"
        except asyncio.CancelledError:
            estado_final = "cancelado"
            raise
        except Exception as e:
            yield _sse({"type": "error", "message": str(e)})
        finally:
            if entrenamiento_id is not None:
                try:
                    async with Sesion() as sesion:
                        e = await sesion.get(TrucoEntrenamiento, entrenamiento_id)
                        if e:
                            e.curva, e.estado, e.segundos = list(curva), estado_final, time.perf_counter() - t0
                            await sesion.commit()
                except Exception as e:
                    log.warning("No se pudo cerrar el entrenamiento: %s", e)
        if estado_final == "listo":
            datos = None
            if entrenamiento_id is not None:
                try:
                    async with Sesion() as sesion:
                        e = await sesion.get(TrucoEntrenamiento, entrenamiento_id, options=[selectinload(TrucoEntrenamiento.agentes)])
                        datos = _entrenamiento_json(e)
                except Exception:
                    datos = None
            yield _sse({"type": "fin", "entrenamiento": datos, "estados": tabla.estados, "pares": tabla.pares})

    return StreamingResponse(
        eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/entrenamientos")
async def entrenamientos(tipo: str = "tabla"):
    try:
        async with Sesion() as sesion:
            filas = (
                await sesion.scalars(
                    select(TrucoEntrenamiento)
                    .where(TrucoEntrenamiento.tipo == tipo)
                    .options(selectinload(TrucoEntrenamiento.agentes))
                    .order_by(TrucoEntrenamiento.id.desc())
                    .limit(50)
                )
            ).all()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"La base de datos no responde: {e}") from None
    return [_entrenamiento_json(e) for e in filas]


@router.delete("/entrenamientos/{id_}", status_code=204)
async def borrar_entrenamiento(id_: int):
    async with Sesion() as sesion:
        e = await sesion.get(TrucoEntrenamiento, id_, options=[selectinload(TrucoEntrenamiento.agentes)])
        if e is None:
            raise HTTPException(status_code=404, detail="Ese entrenamiento no existe.")
        for a in e.agentes:
            _tablas.pop(a.id, None)
            _analisis.pop(("aprendido", a.id), None)
            _analisis.pop(("tanteador", a.id), None)
        await sesion.delete(e)
        await sesion.commit()


@router.get("/agentes/{id_}/aprendido")
async def aprendido(id_: int):
    valores = await _valores(id_)
    if isinstance(valores, ag.TablaQ):
        return ag.lo_aprendido(valores)
    if ("aprendido", id_) not in _analisis:
        _analisis[("aprendido", id_)] = await asyncio.to_thread(rd.lo_aprendido, valores)
    return _analisis[("aprendido", id_)]


@router.get("/agentes/{id_}/tanteador")
async def tanteador(id_: int):
    valores = await _valores(id_)
    if not isinstance(valores, rd.RedQ):
        raise HTTPException(status_code=422, detail="La tabla Q no ve el tanteador entero: esto es solo para redes.")
    if ("tanteador", id_) not in _analisis:
        _analisis[("tanteador", id_)] = await asyncio.to_thread(rd.tanteador, valores, 30)
    return _analisis[("tanteador", id_)]


# --- Red neuronal ----------------------------------------------------------------

CAPAS = {"chica": (128, 128), "mediana": (256, 256), "grande": (512, 512, 256)}
PUNTOS_RED = 20  # puntos de evaluación en la curva
EVAL_PARTIDOS_N = 100
EVAL_PARTIDOS_FINAL_N = 400


@router.get("/red/dispositivo")
async def red_dispositivo():
    """Dónde entrenaría una red ahora: la GPU si torch la ve, si no la CPU."""
    try:
        from ..truco.entrenar_red import dispositivo
    except ImportError:
        return {"tipo": None, "nombre": "Falta instalar torch", "memoria_gb": None}
    return await asyncio.to_thread(dispositivo)


class RedEntrada(BaseModel):
    algoritmo: str = Field("q_learning", description="monte_carlo | q_learning")
    objetivo: str = Field("puntos", description="puntos (cada mano) | partido (ganar el partido)")
    a_puntos: int = Field(15, description="15 o 30")
    forma: bool = Field(True, description="con objetivo partido: recompensa intermedia basada en un potencial")
    rival: str = Field("propio", max_length=40, description="propio o cualquier política: heuristico, agente:7…")
    episodios: int = Field(50_000, ge=500, le=1_000_000, description="manos (objetivo puntos) o partidos (objetivo partido)")
    capas: str = Field("mediana", description="chica | mediana | grande")
    lr: float = Field(5e-4, gt=0, le=0.01)
    epsilon: float = Field(0.05, ge=0, le=1, description="ε al final (arranca en 0,3 y baja)")
    semilla: int | None = 42


def _evaluar_red(red: rd.RedQ, objetivo: str, a_puntos: int, final: bool) -> dict:
    pol = rd.politica_red(red)
    n = EVAL_FINAL_N if final else EVAL_N
    ev = {rival: ag.evaluar(pol, rival, n, SEMILLA_EVAL) for rival in ("heuristico", "aleatorio")}
    if objetivo == "partido":
        ev["partidos"] = rd.evaluar_partidos(pol, "heuristico", EVAL_PARTIDOS_FINAL_N if final else EVAL_PARTIDOS_N, a_puntos, SEMILLA_EVAL)
    return ev


@router.post("/red/entrenar")
async def entrenar_red(req: RedEntrada):
    try:
        from ..truco import entrenar_red as er
    except ImportError:
        raise HTTPException(status_code=503, detail="Para entrenar una red hace falta torch, y no está instalado.") from None
    if req.algoritmo not in er.ALGORITMOS:
        raise HTTPException(status_code=422, detail=f"Algoritmo desconocido: {req.algoritmo}")
    if req.objetivo not in er.OBJETIVOS:
        raise HTTPException(status_code=422, detail=f"Objetivo desconocido: {req.objetivo}")
    if req.a_puntos not in (15, 30):
        raise HTTPException(status_code=422, detail="El partido es a 15 o a 30.")
    if req.capas not in CAPAS:
        raise HTTPException(status_code=422, detail=f"Tamaño desconocido: {req.capas}")
    if req.objetivo == "partido" and req.episodios > 100_000:
        raise HTTPException(status_code=422, detail="Hasta 100.000 partidos.")
    rival_politica = None if req.rival in ("propio", *POLITICAS) else await _politica(req.rival)
    cfg = er.ConfigRed(
        algoritmo=req.algoritmo, objetivo=req.objetivo, a_puntos=req.a_puntos, forma=req.forma, rival=req.rival,
        capas=CAPAS[req.capas], lr=req.lr, epsilon_final=req.epsilon,
    )
    config = {
        "objetivo": req.objetivo, "a_puntos": req.a_puntos, "forma": req.objetivo == "partido" and req.forma, "capas": req.capas, "neuronas": list(cfg.capas),
        "paralelos": cfg.paralelos, "lote": cfg.lote, "memoria": cfg.memoria, "epsilon_inicial": cfg.epsilon_inicial,
        "sincronizar": cfg.sincronizar,
    }

    async def eventos() -> AsyncIterator[str]:
        t0 = time.perf_counter()
        try:
            ent = await asyncio.to_thread(er.Entrenador, cfg, req.semilla, rival_politica)
        except Exception as e:
            yield _sse({"type": "error", "message": f"No se pudo armar la red: {e}"})
            return
        disp = await asyncio.to_thread(er.dispositivo)
        config["dispositivo"] = disp
        red0 = ent.red_numpy()
        config["parametros"] = red0.parametros
        curva: list[dict] = []
        entrenamiento_id: int | None = None
        try:
            async with Sesion() as sesion:
                fila = TrucoEntrenamiento(
                    tipo="red", config=config, algoritmo=req.algoritmo, rival=req.rival, episodios=req.episodios,
                    alfa=req.lr, gamma=cfg.gamma, epsilon=req.epsilon, semilla=req.semilla, curva=[],
                )
                sesion.add(fila)
                await sesion.commit()
                entrenamiento_id = fila.id
        except Exception as e:
            log.warning("No se pudo guardar el entrenamiento de la red: %s", e)
        yield _sse({"type": "inicio", "entrenamiento_id": entrenamiento_id, "episodios": req.episodios, "dispositivo": disp, "parametros": red0.parametros})
        if entrenamiento_id is None:
            yield _sse({"type": "aviso", "message": "La base de datos no responde: la red se entrena igual, pero no se va a guardar."})

        estado_final = "error"
        red = red0
        ev: dict = {}
        try:
            marcas = sorted({max(1, round(req.episodios * k / PUNTOS_RED)) for k in range(1, PUNTOS_RED + 1)})
            hechos = 0
            juego = aprender = 0.0
            for marca in marcas:
                info = await asyncio.to_thread(ent.entrenar, marca - hechos, req.episodios)
                hechos = marca
                juego += info["segundos_juego"]
                aprender += info["segundos_red"]
                red = ent.red_numpy()
                final = marca == marcas[-1]
                ev = await asyncio.to_thread(_evaluar_red, red, req.objetivo, req.a_puntos, final)
                punto = {
                    "n": marca,
                    "heuristico": ev["heuristico"],
                    "aleatorio": ev["aleatorio"],
                    "partidos": ev.get("partidos"),
                    "perdida": info["perdida"],
                    "epsilon": info["epsilon"],
                    "manos": ent.manos,
                    "decisiones": ent.decisiones,
                    "pasos": ent.pasos,
                    "segundos": time.perf_counter() - t0,
                    "segundos_juego": juego,
                    "segundos_red": aprender,
                    "memoria_gpu_mb": ent.memoria_gpu_mb(),
                }
                curva.append(punto)
                yield _sse({"type": "progreso", "punto": punto})
            estado_final = "listo"
        except asyncio.CancelledError:
            estado_final = "cancelado"
            raise
        except Exception as e:
            log.exception("Falló el entrenamiento de la red")
            yield _sse({"type": "error", "message": str(e)})
        finally:
            if entrenamiento_id is not None:
                try:
                    async with Sesion() as sesion:
                        e = await sesion.get(TrucoEntrenamiento, entrenamiento_id)
                        if e:
                            e.curva, e.estado, e.segundos = list(curva), estado_final, time.perf_counter() - t0
                            if estado_final == "listo":
                                a = TrucoAgente(
                                    entrenamiento_id=entrenamiento_id, episodios=req.episodios, estados=0, pares=0,
                                    evaluacion=ev, tabla={}, pesos=red.a_bytes(), parametros=red.parametros,
                                )
                                sesion.add(a)
                            await sesion.commit()
                            if estado_final == "listo":
                                red.info = dict(config)
                                _tablas[a.id] = red
                except Exception as e:
                    log.warning("No se pudo guardar la red: %s", e)
        if estado_final == "listo":
            datos = None
            if entrenamiento_id is not None:
                try:
                    async with Sesion() as sesion:
                        e = await sesion.get(TrucoEntrenamiento, entrenamiento_id, options=[selectinload(TrucoEntrenamiento.agentes)])
                        datos = _entrenamiento_json(e)
                except Exception:
                    datos = None
            yield _sse({"type": "fin", "entrenamiento": datos, "segundos": time.perf_counter() - t0})

    return StreamingResponse(
        eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


# --- Faroles y explotabilidad ------------------------------------------------------


class FarolesEntrada(BaseModel):
    politica: str = Field(..., max_length=40)
    rival: str = Field("heuristico", max_length=40)
    manos: int = Field(5000, ge=500, le=50_000)
    semilla: int | None = 7


@router.post("/faroles")
async def faroles(req: FarolesEntrada):
    pol, rival = await _politica(req.politica), await _politica(req.rival)
    return await asyncio.to_thread(fa.perfil, pol, rival, req.manos, random.Random(req.semilla))


class ExplotarEntrada(BaseModel):
    objetivo: str = Field(..., max_length=40)
    episodios: int = Field(30_000, ge=1_000, le=300_000)
    semilla: int | None = 13


@router.post("/explotar")
async def explotar(req: ExplotarEntrada):
    """Un Q-Learning nuevo aprende contra la política congelada: lo que le saca es una cota
    inferior de cuánto se la puede explotar (la respuesta óptima de verdad sacaría al menos eso)."""
    objetivo = await _politica(req.objetivo)
    cfg = ag.Config(algoritmo="q_learning", rival=req.objetivo, alfa=0.1, gamma=1.0, epsilon=0.1)

    async def eventos() -> AsyncIterator[str]:
        tabla = ag.TablaQ()
        rng = random.Random(req.semilla)
        t0 = time.perf_counter()
        yield _sse({"type": "inicio", "episodios": req.episodios})
        try:
            hechos = 0
            for marca in _marcas(req.episodios):
                await asyncio.to_thread(_entrenar_tramo, tabla, cfg, marca - hechos, rng, objetivo)
                hechos = marca
                n_eval = EVAL_FINAL_N if marca == req.episodios else EVAL_N
                ev = await asyncio.to_thread(ag.evaluar, ag.politica_de(tabla), objetivo, n_eval, SEMILLA_EVAL)
                yield _sse({"type": "progreso", "punto": {**ev, "n": marca, "manos_eval": ev["n"], "segundos": time.perf_counter() - t0}})
            yield _sse({"type": "fin", "segundos": time.perf_counter() - t0})
        except Exception as e:  # pragma: no cover
            yield _sse({"type": "error", "message": str(e)})

    return StreamingResponse(eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --- Off-policy --------------------------------------------------------------------


class OffPolicyEntrada(BaseModel):
    objetivo: str = Field(..., max_length=40, description="π: la política que se quiere evaluar")
    comportamiento: str = Field(..., max_length=40, description="b: la que juega las manos")
    rival: str = Field("heuristico", max_length=40)
    episodios: int = Field(20_000, ge=500, le=300_000)
    referencia: int = Field(20_000, ge=0, le=100_000, description="manos de π jugando de verdad (0 = sin referencia)")
    semilla: int | None = 21


def _tramo_off(acc: op.Acumulado, b, pi, rival, n: int, rng: random.Random) -> None:
    for _ in range(n):
        g, rho = op.episodio(b, pi, rival, rng)
        acc.agregar(g, rho)


@router.post("/offpolicy")
async def offpolicy(req: OffPolicyEntrada):
    pi, b, rival = await _politica(req.objetivo), await _politica(req.comportamiento), await _politica(req.rival)

    async def eventos() -> AsyncIterator[str]:
        t0 = time.perf_counter()
        yield _sse({"type": "inicio", "episodios": req.episodios})
        try:
            if req.referencia:
                ref = await asyncio.to_thread(op.on_policy, pi, rival, req.referencia, random.Random((req.semilla or 0) + 1))
                yield _sse({"type": "referencia", "referencia": ref})
            acc = op.Acumulado()
            rng = random.Random(req.semilla)
            hechos = 0
            marcas = sorted({min(req.episodios, round(10 ** (k / 8))) for k in range(16, 48)} | {req.episodios})
            ultimo = 0.0
            for marca in marcas:
                if marca <= hechos:
                    continue
                await asyncio.to_thread(_tramo_off, acc, b, pi, rival, marca - hechos, rng)
                hechos = marca
                ahora = time.perf_counter()
                if ahora - ultimo > 0.2 or marca == req.episodios:
                    ultimo = ahora
                    yield _sse({"type": "progreso", "punto": acc.punto()})
            yield _sse({"type": "fin", "segundos": time.perf_counter() - t0})
        except Exception as e:  # pragma: no cover
            yield _sse({"type": "error", "message": str(e)})

    return StreamingResponse(eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --- Torneo ------------------------------------------------------------------------


class TorneoEntrada(BaseModel):
    participantes: list[str] = Field(..., min_length=2, max_length=4)
    repartos: int = Field(50, ge=5, le=2_000, description="repartos por cruce; cada uno se juega dos veces cambiando de asiento")
    semilla: int | None = 33


def _jugar_cruce(tabla: tor.Tabla, jugadores: list, i: int, j: int, desde: int, hasta: int, semilla: int) -> None:
    for k in range(desde, hasta):
        c0, c1, mano, puntos = tor.reparto(semilla, k)
        rng = random.Random(semilla * 7919 + k * 31 + i * 7 + j)
        g = tor.jugar_sync(tor.nueva(c0, c1, mano, puntos), (jugadores[i], jugadores[j]), rng)
        tabla.registrar(i, j, g)
        g = tor.jugar_sync(tor.nueva(c0, c1, mano, puntos), (jugadores[j], jugadores[i]), rng)
        tabla.registrar(j, i, g)


@router.post("/torneo")
async def torneo(req: TorneoEntrada, request: Request):
    if len(set(req.participantes)) != len(req.participantes):
        raise HTTPException(status_code=422, detail="Hay un participante repetido.")
    llms = [p for p in req.participantes if lm.es_llm(p)]
    if len(llms) > 1:
        raise HTTPException(status_code=422, detail="Un solo LLM por torneo: dos modelos no entran juntos en la VRAM y cambiarlos en cada jugada es muy lento.")
    if llms and req.repartos > 100:
        raise HTTPException(status_code=422, detail="Con un LLM, hasta 100 repartos por cruce (cada decisión es una consulta al modelo).")
    jugadores = [_jugador_llm(p, get_ollama(request)) if lm.es_llm(p) else await _politica(p) for p in req.participantes]
    semilla = req.semilla if req.semilla is not None else random.randrange(1 << 20)
    n = len(jugadores)
    cruces = [(i, j) for i in range(n) for j in range(i + 1, n)]

    async def eventos() -> AsyncIterator[str]:
        t0 = time.perf_counter()
        tabla = tor.Tabla(nombres=list(req.participantes))
        torneo_id: int | None = None
        try:
            async with Sesion() as sesion:
                fila = TrucoTorneo(participantes=list(req.participantes), repartos=req.repartos, semilla=semilla)
                sesion.add(fila)
                await sesion.commit()
                torneo_id = fila.id
        except Exception as e:
            log.warning("No se pudo guardar el torneo: %s", e)
        total = len(cruces) * req.repartos * 2
        yield _sse({"type": "inicio", "torneo_id": torneo_id, "cruces": [[i, j] for i, j in cruces], "manos": total})
        llm_jug = next((x for x in jugadores if isinstance(x, lm.JugadorLLM)), None)
        estado = "error"
        ultimo = 0.0

        def progreso(i: int, j: int) -> str:
            return _sse(
                {
                    "type": "progreso",
                    "cruce": [i, j],
                    "manos": tabla.manos,
                    "total": total,
                    "resumen": tabla.resumen(),
                    "llm": llm_jug.estadisticas() if llm_jug else None,
                    "segundos": time.perf_counter() - t0,
                }
            )

        try:
            for i, j in cruces:
                con_llm = isinstance(jugadores[i], lm.JugadorLLM) or isinstance(jugadores[j], lm.JugadorLLM)
                if not con_llm:
                    for desde in range(0, req.repartos, 100):
                        hasta = min(req.repartos, desde + 100)
                        await asyncio.to_thread(_jugar_cruce, tabla, jugadores, i, j, desde, hasta, semilla)
                        if time.perf_counter() - ultimo > 0.25:
                            ultimo = time.perf_counter()
                            yield progreso(i, j)
                else:
                    for k in range(req.repartos):
                        c0, c1, mano, puntos = tor.reparto(semilla, k)
                        rng = random.Random(semilla * 7919 + k * 31 + i * 7 + j)
                        g = await tor.jugar_async(tor.nueva(c0, c1, mano, puntos), (jugadores[i], jugadores[j]), rng)
                        tabla.registrar(i, j, g)
                        g = await tor.jugar_async(tor.nueva(c0, c1, mano, puntos), (jugadores[j], jugadores[i]), rng)
                        tabla.registrar(j, i, g)
                        yield progreso(i, j)
                yield progreso(i, j)
            estado = "listo"
        except asyncio.CancelledError:
            estado = "cancelado"
            raise
        except Exception as e:
            yield _sse({"type": "error", "message": str(e)})
        finally:
            if torneo_id is not None:
                try:
                    async with Sesion() as sesion:
                        f = await sesion.get(TrucoTorneo, torneo_id)
                        if f:
                            f.resultado, f.estado = tabla.resumen(), estado
                            f.llm = llm_jug.estadisticas() if llm_jug else None
                            f.segundos = time.perf_counter() - t0
                            await sesion.commit()
                except Exception as e:
                    log.warning("No se pudo cerrar el torneo: %s", e)
        if estado == "listo":
            yield _sse({"type": "fin", "resumen": tabla.resumen(), "llm": llm_jug.estadisticas() if llm_jug else None, "segundos": time.perf_counter() - t0})

    return StreamingResponse(eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/torneos")
async def torneos():
    try:
        async with Sesion() as sesion:
            filas = (await sesion.scalars(select(TrucoTorneo).order_by(TrucoTorneo.id.desc()).limit(30))).all()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"La base de datos no responde: {e}") from None
    return [
        {
            "id": t.id,
            "participantes": t.participantes,
            "repartos": t.repartos,
            "semilla": t.semilla,
            "resultado": t.resultado,
            "llm": t.llm,
            "estado": t.estado,
            "segundos": t.segundos,
            "creado": t.creado.isoformat() if t.creado else None,
        }
        for t in filas
    ]
