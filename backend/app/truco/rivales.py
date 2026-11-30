"""Políticas fijas: los rivales contra los que se juega (y se mide) en la entrega T1.

Una política es una función `(observacion, rng) -> accion`. Recibe solo lo que el
jugador puede ver (`Mano.observacion`), nunca las cartas del rival.

- `aleatorio`:  elige con la misma probabilidad cualquier acción permitida.
                Es la política estocástica más simple: π(a|s) = 1 / |A(s)|.
- `heuristico`: reglas escritas a mano, como juega alguien prolijo pero predecible.
                Es determinista: a = π(s). Sus umbrales están en UMBRALES.
"""

import random
from collections.abc import Callable

from .cartas import Carta, jerarquia
from .motor import CANTOS_TRUCO, accion_jugar

Politica = Callable[[dict, random.Random], str]

UMBRALES = {
    "cantar_envido": 27,  # canta envido con 27 o más
    "cantar_real_envido": 30,  # canta real envido con 30 o más
    "querer_envido": 27,
    "querer_envido_simple": 25,  # a un envido solo (vale 2) lo quiere con menos
    "querer_falta": 31,
    "subir_envido": 31,
    "cantar_truco": 0.75,  # fuerza (0 a 1) para cantar truco
    "querer_truco": 0.55,
    "subir_truco": 0.85,
    "por_nivel": 0.05,  # cada nivel de truco pide un poco más de fuerza
}


def aleatorio(obs: dict, rng: random.Random) -> str:
    return rng.choice(obs["legales"])


def _cartas(obs: dict) -> list[Carta]:
    return [tuple(c) for c in obs["mis_cartas"]]


def fuerza(obs: dict) -> float:
    """Qué tan bien está la mano para el truco, de 0 a 1.

    Mira las cartas que quedan, cuántas bazas faltan ganar y si la carta del rival
    que está en la mesa se puede matar. Es una estimación a ojo, no una probabilidad.
    """
    mias = sorted((jerarquia(c) for c in _cartas(obs)), reverse=True)
    ganadas = obs["resultados"].count("yo")
    perdidas = obs["resultados"].count("rival")
    necesito = 2 - ganadas
    if not mias:
        return 1.0 if ganadas >= 2 else 0.0
    if perdidas >= 1 and ganadas == 0 and obs["resultados"][0] == "rival" and len(mias) < necesito:
        return 0.0
    usadas = mias[: max(1, min(necesito, len(mias)))]
    f = sum(usadas) / (14 * len(usadas))
    if ganadas >= 1:
        f = 0.5 + f / 2  # con una baza ganada, alcanza con no perder las otras dos
    actual = obs["bazas"][-1]
    if actual["rival"] is not None and actual["mia"] is None:
        f += 0.1 if mias[0] > jerarquia(tuple(actual["rival"])) else -0.2
    return max(0.0, min(1.0, f))


def _elegir_carta(obs: dict) -> str:
    mias = sorted(_cartas(obs), key=jerarquia)
    actual = obs["bazas"][-1]
    if actual["rival"] is not None:  # contesto: la más baja que gane, o la más baja
        suya = jerarquia(tuple(actual["rival"]))
        ganadoras = [c for c in mias if jerarquia(c) > suya]
        return accion_jugar(ganadoras[0] if ganadoras else mias[0])
    if len(obs["bazas"]) == 1 and len(mias) == 3:
        return accion_jugar(mias[1])  # salgo con la del medio
    return accion_jugar(mias[-1])  # después, con la más alta


def heuristico(obs: dict, rng: random.Random) -> str:
    L = obs["legales"]
    u = UMBRALES
    tantos = obs["mis_tantos"]
    pendiente = obs["pendiente"]

    if pendiente and pendiente["tipo"] == "envido":
        cadena = pendiente["cadena"]
        if "falta_envido" in cadena:
            return "quiero" if tantos >= u["querer_falta"] else "no_quiero"
        if tantos >= u["subir_envido"]:
            for subida in ("real_envido", "falta_envido"):
                if subida in L:
                    return subida
        minimo = u["querer_envido_simple"] if cadena == ["envido"] else u["querer_envido"]
        return "quiero" if tantos >= minimo else "no_quiero"

    f = fuerza(obs)
    puede_envido = "envido" in L

    if pendiente and pendiente["tipo"] == "truco":
        if puede_envido and tantos >= u["cantar_envido"]:  # el envido va primero
            return "real_envido" if tantos >= u["cantar_real_envido"] else "envido"
        extra = u["por_nivel"] * (pendiente["nivel"] - 2)
        subida = CANTOS_TRUCO.get(pendiente["nivel"] + 1)
        if subida in L and f >= u["subir_truco"] + extra:
            return subida
        return "quiero" if f >= u["querer_truco"] + extra else "no_quiero"

    if puede_envido and tantos >= u["cantar_envido"]:
        return "real_envido" if tantos >= u["cantar_real_envido"] else "envido"
    canto = CANTOS_TRUCO.get(obs["truco_nivel"] + 1)
    if canto in L and f >= u["cantar_truco"] + u["por_nivel"] * (obs["truco_nivel"] - 1):
        return canto
    return _elegir_carta(obs)


POLITICAS: dict[str, Politica] = {"aleatorio": aleatorio, "heuristico": heuristico}

DESCRIPCIONES = {
    "aleatorio": "Elige al azar entre las acciones permitidas.",
    "heuristico": "Reglas fijas: canta envido con 27, quiere el truco con buenas cartas, mata con la más baja.",
}
