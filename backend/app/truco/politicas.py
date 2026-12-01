"""Políticas como distribuciones π(a|s), no solo como funciones que eligen.

Para jugar alcanza con elegir una acción; para mentir, explotar y evaluar off-policy
hace falta saber **con qué probabilidad** se elige cada una. Toda política de acá
tiene `distribucion(obs) -> [(accion, p), ...]` y se puede llamar como antes:
`politica(obs, rng) -> accion` (muestrea de su distribución).

Nombres
  "aleatorio" | "heuristico" | "agente:<id>"     la política base
                   (un agente puede ser una tabla Q o una red: los dos dan Q(s,a))
  "<base>~t<τ>"    softmax de temperatura τ sobre Q (solo agentes):
                   π(a|s) ∝ exp(Q(s,a) / τ). Con τ → 0 es greedy; con τ grande, casi al azar.
  "<base>~e<ε>"    mezcla ε: con probabilidad ε elige al azar entre las permitidas.
                   Así el heurístico, que nunca miente, a veces canta sin tener nada.

Una política determinista (greedy, heurístico) pone toda la probabilidad en una acción;
una estocástica reparte. En un juego con información oculta, eso cambia lo que el rival
puede deducir de tus cantos.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable
from typing import Protocol

from . import agente as ag
from .rivales import heuristico

Distribucion = list[tuple[str, float]]


class ValoresQ(Protocol):
    """Una tabla Q o una red: los Q(s,a) que tiene para la situación (None si no sabe nada)."""

    def fila(self, obs: dict) -> dict[str, float] | None: ...

_RNG_FIJO = random.Random(0)  # el heurístico no usa azar: se le pasa uno cualquiera

PATRON = re.compile(r"^(aleatorio|heuristico|agente:\d+)(?:~([te])(\d+(?:\.\d+)?))?$")


class Politica:
    def __init__(self, nombre: str, distribucion: Callable[[dict], Distribucion]):
        self.nombre = nombre
        self.distribucion = distribucion

    def __call__(self, obs: dict, rng: random.Random) -> str:
        dist = self.distribucion(obs)
        if len(dist) == 1:
            return dist[0][0]
        x = rng.random()
        acum = 0.0
        for a, p in dist:
            acum += p
            if x < acum:
                return a
        return dist[-1][0]

    def probabilidad(self, obs: dict, accion: str) -> float:
        for a, p in self.distribucion(obs):
            if a == accion:
                return p
        return 0.0


def dist_aleatorio(obs: dict) -> Distribucion:
    L = obs["legales"]
    return [(a, 1 / len(L)) for a in L]


def dist_heuristico(obs: dict) -> Distribucion:
    return [(heuristico(obs, _RNG_FIJO), 1.0)]


def dist_greedy(tabla: ValoresQ) -> Callable[[dict], Distribucion]:
    """La acción de mayor Q entre las ya vistas (empates repartidos). Situación nueva: heurístico.
    (Una red siempre tiene Q para todas las permitidas.)"""

    def dist(obs: dict) -> Distribucion:
        fila = tabla.fila(obs)
        opciones = ag.acciones(obs)
        vistas = [a for a in opciones if fila and a in fila]
        if not vistas:
            return dist_heuristico(obs)
        tope = max(fila[a] for a in vistas)
        mejores = [a for a in vistas if fila[a] == tope]
        return [(ag.concreta(obs, a), 1 / len(mejores)) for a in mejores]

    return dist


def dist_softmax(tabla: ValoresQ, tau: float) -> Callable[[dict], Distribucion]:
    """π(a|s) ∝ exp(Q(s,a)/τ) entre las acciones ya vistas, igual que la greedy (con τ → 0 son
    la misma política). Situación nueva: heurístico."""

    def dist(obs: dict) -> Distribucion:
        fila = tabla.fila(obs)
        opciones = [a for a in ag.acciones(obs) if fila and a in fila]
        if not opciones:
            return dist_heuristico(obs)
        qs = [fila[a] for a in opciones]
        tope = max(qs)
        pesos = [math.exp((q - tope) / tau) for q in qs]
        total = sum(pesos)
        return [(ag.concreta(obs, a), w / total) for a, w in zip(opciones, pesos, strict=True)]

    return dist


def mezcla(base: Callable[[dict], Distribucion], eps: float) -> Callable[[dict], Distribucion]:
    """(1 − ε) · base + ε · uniforme sobre las permitidas."""

    def dist(obs: dict) -> Distribucion:
        L = obs["legales"]
        p = {a: eps / len(L) for a in L}
        for a, q in base(obs):
            p[a] = p.get(a, 0.0) + (1 - eps) * q
        return list(p.items())

    return dist


def parsear(nombre: str) -> tuple[str, str | None, float | None]:
    """'agente:7~t0.5' → ('agente:7', 't', 0.5). Tira ValueError si el nombre no es válido."""
    m = PATRON.match(nombre)
    if not m:
        raise ValueError(f"Política desconocida: {nombre}")
    base, modo, valor = m.group(1), m.group(2), m.group(3)
    v = float(valor) if valor is not None else None
    if modo == "t":
        if not base.startswith("agente:"):
            raise ValueError("La temperatura solo se aplica a un agente (necesita valores Q).")
        if not 0.01 <= v <= 20:
            raise ValueError("La temperatura va de 0,01 a 20.")
    if modo == "e" and not 0 < v <= 1:
        raise ValueError("ε va de 0 a 1.")
    return base, modo, v


def id_agente(nombre: str) -> int | None:
    base = nombre.split("~")[0]
    return int(base[7:]) if base.startswith("agente:") and base[7:].isdigit() else None


def construir(nombre: str, tabla: ValoresQ | None = None) -> Politica:
    """Arma la política de un nombre. Para un agente hay que pasar su tabla Q o su red."""
    base, modo, v = parsear(nombre)
    if base == "aleatorio":
        dist = dist_aleatorio
    elif base == "heuristico":
        dist = dist_heuristico
    else:
        if tabla is None:
            raise ValueError("Falta la tabla Q del agente.")
        dist = dist_softmax(tabla, v) if modo == "t" else dist_greedy(tabla)
    if modo == "e":
        dist = mezcla(dist, v)
    return Politica(nombre, dist)
