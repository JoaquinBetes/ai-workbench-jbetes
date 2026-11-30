"""Cómo canta una política: el mapa de sus cantos y sus faroles.

Se juegan n manos de la política (jugador 0) contra un rival y, en cada decisión, se
mira la **distribución** π(a|s) —no solo la acción que salió—, así una política
estocástica muestra su probabilidad real de cantar.

  abrir_envido     P(cantar envido, real o falta | mis tantos), en mi primera oportunidad
  responder_envido P(querer o subir | mis tantos), cuando me cantan un envido solo
  cantar_truco     P(cantar truco | mi mejor carta), en la primera baza sin truco
  responder_truco  P(querer o subir | mi mejor carta), cuando me cantan truco

Un **farol** es cantar sin tener con qué: envido con 23 tantos o menos, o truco en la
primera baza con una figura o menos como mejor carta. Se cuenta cuántos hubo, cuántos
el rival no quiso (el farol funcionó) y cuántos puntos dejaron.
"""

import random

from .agente import CATEGORIAS, TRAMOS_TANTOS, categoria, tanteador_al_azar, tramo_tantos
from .cartas import jerarquia
from .motor import nueva_mano
from .politicas import Politica

ENVIDOS = ("envido", "real_envido", "falta_envido")
SUBIR_TRUCO = ("truco", "retruco", "vale_cuatro")


def _celdas(n_filas: int) -> dict:
    return {r: [[0.0, 0] for _ in range(n_filas)] for r in ("mano", "pie")}


def perfil(politica: Politica, rival, n: int, rng: random.Random) -> dict:
    mapas = {
        "abrir_envido": _celdas(5),
        "responder_envido": _celdas(5),
        "cantar_truco": _celdas(5),
        "responder_truco": _celdas(5),
    }
    faroles = {t: {"cantos": 0, "faroles": 0, "no_quiso": 0, "puntos": 0} for t in ("envido", "truco")}
    for _ in range(n):
        m = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=tanteador_al_azar(rng))
        rol = "mano" if m.mano == 0 else "pie"
        tantos = m.tantos(0)
        tramo = tramo_tantos(tantos)
        farol_envido = farol_truco = canto_envido = canto_truco = False
        while not m.terminada:
            j = m.actor()
            obs = m.observacion(j, con_eventos=False)
            if j == 1:
                m.aplicar(1, rival(obs, rng))
                continue
            dist = dict(politica.distribucion(obs))
            L = obs["legales"]
            p = obs["pendiente"]
            mejor = max((categoria(tuple(c)) for c in obs["mis_cartas"]), default=0)
            if p is None and "envido" in L:
                celda = mapas["abrir_envido"][rol][tramo]
                celda[0] += sum(dist.get(a, 0) for a in ENVIDOS)
                celda[1] += 1
            elif p and p["tipo"] == "envido" and p["cadena"] == ["envido"]:
                celda = mapas["responder_envido"][rol][tramo]
                celda[0] += sum(dist.get(a, 0) for a in ("quiero", *ENVIDOS))
                celda[1] += 1
            elif p is None and "truco" in L and len(obs["bazas"]) == 1:
                celda = mapas["cantar_truco"][rol][mejor]
                celda[0] += dist.get("truco", 0)
                celda[1] += 1
            elif p and p["tipo"] == "truco" and p["nivel"] == 2:
                celda = mapas["responder_truco"][rol][mejor]
                celda[0] += sum(dist.get(a, 0) for a in ("quiero", "retruco"))
                celda[1] += 1
            # muestreo de la acción, con la misma distribución
            x, acum, accion = rng.random(), 0.0, None
            for a, q in dist.items():
                acum += q
                if x < acum:
                    accion = a
                    break
            accion = accion or next(iter(dist))
            if p is None and accion in ENVIDOS:
                canto_envido = True
                farol_envido = farol_envido or tantos <= 23
            if p is None and accion == "truco" and len(obs["bazas"]) == 1:
                canto_truco = True
                farol_truco = farol_truco or max(jerarquia(tuple(c)) for c in obs["mis_cartas"]) <= 7
            m.aplicar(0, accion)
        env = m.envido_resultado
        puntos_envido = 0
        if env:
            puntos_envido = env["puntos"] if env["ganador"] == 0 else -env["puntos"]
        resto = (m.puntos[0] - m.puntos[1]) - puntos_envido
        if canto_envido:
            f = faroles["envido"]
            f["cantos"] += 1
            if farol_envido:
                f["faroles"] += 1
                f["no_quiso"] += bool(env and not env["querido"] and env["ganador"] == 0)
                f["puntos"] += puntos_envido
        if canto_truco:
            f = faroles["truco"]
            f["cantos"] += 1
            if farol_truco:
                f["faroles"] += 1
                f["no_quiso"] += bool(m.motivo and m.motivo.startswith("no quiso") and m.ganador == 0)
                f["puntos"] += resto
    salida_mapas = {}
    for k, filas in mapas.items():
        etiquetas = TRAMOS_TANTOS if "envido" in k else CATEGORIAS
        salida_mapas[k] = {
            "filas": list(etiquetas),
            **{r: [{"p": (s / c) if c else None, "n": c} for s, c in filas[r]] for r in ("mano", "pie")},
        }
    return {
        "manos": n,
        "mapas": salida_mapas,
        "faroles": {
            t: {
                **f,
                "frecuencia": f["faroles"] / n,
                "de_los_cantos": (f["faroles"] / f["cantos"]) if f["cantos"] else None,
                "exito": (f["no_quiso"] / f["faroles"]) if f["faroles"] else None,
                "puntos_por_farol": (f["puntos"] / f["faroles"]) if f["faroles"] else None,
            }
            for t, f in faroles.items()
        },
    }
