"""Q(s,a) con una red neuronal en vez de una tabla: aproximación de funciones.

La tabla Q necesita una fila por estado, así que el agente tabular resume la observación
en una clave chica (categorías de cartas, tramos de tantos) y, cuando aparece una clave
que nunca vio, no sabe qué hacer. La red recibe la observación entera como un vector de
números y devuelve Q(s,a) para las 12 acciones a la vez: lo que aprende en una situación
le sirve en las parecidas (generaliza), también en las que nunca vio.

Rasgos (lo que entra a la red, ~110 números entre 0 y 1)
  mis cartas         una por lugar (alta, media, baja), en one-hot de su jerarquía (1 a 14)
  mis tantos         el número y su tramo
  bazas              qué tiré yo, qué tiró el rival y quién ganó cada una
  la mesa            la carta del rival que tengo que contestar
  cantos             envido (estado, cadena, si se quiso y los tantos del rival si los dijo),
                     truco (nivel, quién puede subir, qué me cantaron)
  tanteador          lo que me falta y lo que le falta al rival para ganar, el valor de
                     la falta envido y los puntos que ya se hicieron en esta mano

  El tanteador entra como "puntos que faltan", no como "puntos que tengo": así un partido
  a 15 se ve igual que la segunda mitad de uno a 30, y la red sirve para los dos.

Acciones
  Las mismas que el agente tabular: las cartas por su lugar (alta, media, baja) y los cantos
  y respuestas tal cual. Las que no están permitidas se tapan (máscara) antes de elegir.

Este módulo solo usa numpy: la red entrenada juega en la mesa, el torneo y las demás
herramientas sin necesitar torch ni la GPU. El entrenamiento está en `entrenar_red.py`.
"""

from __future__ import annotations

import io
import random

import numpy as np

from . import agente as ag
from .cartas import MAZO, jerarquia, nombre
from .motor import Mano

ACCIONES = (
    "alta", "media", "baja",
    "envido", "real_envido", "falta_envido",
    "truco", "retruco", "vale_cuatro",
    "quiero", "no_quiero", "mazo",
)
INDICE = {a: i for i, a in enumerate(ACCIONES)}
N_ACCIONES = len(ACCIONES)

# Posiciones de cada grupo de rasgos dentro del vector
_CARTAS = 0  # 3 lugares × 15 (jerarquía 1..14 y "no hay carta")
_TANTOS = _CARTAS + 45  # número + 5 tramos
_BAZAS = _TANTOS + 6  # 3 bazas × (mía, del rival, gané, perdí, parda)
_MESA = _BAZAS + 15  # carta del rival que espera respuesta, one-hot 14
_ROL = _MESA + 14  # soy mano
_FASE = _ROL + 1  # me cantaron envido · me cantaron truco
_ENV_ESTADO = _FASE + 2  # abierto · cantando · cerrado
_ENV_CADENA = _ENV_ESTADO + 3  # envido · real envido · falta envido cantados
_ENV_RESULTADO = _ENV_CADENA + 3  # se quiso · lo gané · tantos del rival
_TRUCO = _ENV_RESULTADO + 3  # nivel 1..4
_QUIERO = _TRUCO + 4  # puedo subir yo · el rival · nadie
_PEDIDO = _QUIERO + 3  # me cantaron truco · retruco · vale cuatro
_RIVAL_CARTAS = _PEDIDO + 3  # cartas que le quedan al rival
_PUNTOS_MANO = _RIVAL_CARTAS + 1  # puntos ya hechos en esta mano: míos, del rival
_TANTEADOR = _PUNTOS_MANO + 2  # me faltan · le faltan · vale la falta · a cuánto
N_RASGOS = _TANTEADOR + 4

_ESTADOS_ENVIDO = {"abierto": 0, "cantando": 1, "cerrado": 2}
_CADENA = {"envido": 0, "real_envido": 1, "falta_envido": 2}
_QUIEN = {"yo": 0, "rival": 1, None: 2}


def codificar(obs: dict, x: np.ndarray | None = None) -> np.ndarray:
    """La observación de un jugador como vector de rasgos (float32)."""
    if x is None:
        x = np.zeros(N_RASGOS, dtype=np.float32)
    mias = sorted((jerarquia(tuple(c)) for c in obs["mis_cartas"]), reverse=True)
    for i in range(3):
        x[_CARTAS + 15 * i + (mias[i] - 1 if i < len(mias) else 14)] = 1
    t = obs["mis_tantos"]
    x[_TANTOS] = t / 33
    x[_TANTOS + 1 + ag.tramo_tantos(t)] = 1
    for k, b in enumerate(obs["bazas"]):
        base = _BAZAS + 5 * k
        if b["mia"] is not None:
            x[base] = jerarquia(tuple(b["mia"])) / 14
        if b["rival"] is not None:
            x[base + 1] = jerarquia(tuple(b["rival"])) / 14
        if k < len(obs["resultados"]):
            x[base + 2 + _QUIEN[obs["resultados"][k]]] = 1
    actual = obs["bazas"][-1]
    if actual["rival"] is not None and actual["mia"] is None:
        x[_MESA + jerarquia(tuple(actual["rival"])) - 1] = 1
    x[_ROL] = obs["soy_mano"]
    p = obs["pendiente"]
    if p and p["canto"] == "rival":
        x[_FASE + (0 if p["tipo"] == "envido" else 1)] = 1
        if p["tipo"] == "truco":
            x[_PEDIDO + p["nivel"] - 2] = 1
    x[_ENV_ESTADO + _ESTADOS_ENVIDO[obs["envido_estado"]]] = 1
    cadena = p["cadena"] if p and p["tipo"] == "envido" else (obs["envido"]["cadena"] if obs["envido"] else [])
    for c in cadena:
        x[_ENV_CADENA + _CADENA[c]] += 0.5
    e = obs["envido"]
    if e:
        x[_ENV_RESULTADO] = e["querido"]
        x[_ENV_RESULTADO + 1] = e["ganador"] == "yo"
        if e["querido"] and e.get("tantos_rival") is not None:
            x[_ENV_RESULTADO + 2] = e["tantos_rival"] / 33
    x[_TRUCO + obs["truco_nivel"] - 1] = 1
    x[_QUIERO + _QUIEN[obs["truco_quiero"]]] = 1
    x[_RIVAL_CARTAS] = obs["cartas_rival_en_mano"] / 3
    x[_PUNTOS_MANO] = min(obs["puntos_mano"]["yo"], 8) / 8
    x[_PUNTOS_MANO + 1] = min(obs["puntos_mano"]["rival"], 8) / 8
    a = obs["a_puntos"]
    yo, rival = obs["puntos_partido"]["yo"], obs["puntos_partido"]["rival"]
    x[_TANTEADOR] = (a - yo) / 30
    x[_TANTEADOR + 1] = (a - rival) / 30
    x[_TANTEADOR + 2] = max(1, a - max(yo, rival)) / 30
    x[_TANTEADOR + 3] = a / 30
    return x


def mascara(obs: dict) -> np.ndarray:
    m = np.zeros(N_ACCIONES, dtype=bool)
    for a in ag.acciones(obs):
        m[INDICE[a]] = True
    return m


def codificar_lote(observaciones: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    x = np.zeros((len(observaciones), N_RASGOS), dtype=np.float32)
    m = np.zeros((len(observaciones), N_ACCIONES), dtype=bool)
    for i, obs in enumerate(observaciones):
        codificar(obs, x[i])
        m[i] = mascara(obs)
    return x, m


class RedQ:
    """Una red ya entrenada, en numpy: capas densas con ReLU, Q(s,·) a la salida."""

    def __init__(self, pesos: list[tuple[np.ndarray, np.ndarray]], info: dict | None = None):
        self.pesos = [(w.astype(np.float32), b.astype(np.float32)) for w, b in pesos]
        self.info = info or {}

    @property
    def parametros(self) -> int:
        return int(sum(w.size + b.size for w, b in self.pesos))

    @property
    def capas(self) -> list[int]:
        return [w.shape[0] for w, _ in self.pesos[:-1]]

    def q(self, x: np.ndarray) -> np.ndarray:
        h = x
        for i, (w, b) in enumerate(self.pesos):
            h = h @ w.T + b
            if i < len(self.pesos) - 1:
                np.maximum(h, 0, out=h)
        return h

    def valores(self, x: np.ndarray) -> np.ndarray:
        """Q(s,a) en las unidades del objetivo. Si se entrenó con forma (potencial Φ), la red
        aprendió Q − Φ(s): se le suma Φ(s), que sale del tanteador que ya está en los rasgos.
        Es igual para todas las acciones, así que no cambia cuál elige."""
        q = self.q(x)
        if self.info.get("forma") and self.info.get("objetivo") == "partido":
            me_faltan, le_faltan, a = x[:, _TANTEADOR], x[:, _TANTEADOR + 1], x[:, _TANTEADOR + 3]
            mano = (x[:, _PUNTOS_MANO] - x[:, _PUNTOS_MANO + 1]) * 8 / 30
            phi = (le_faltan - me_faltan + mano) / np.maximum(a, 1e-6)
            q = q + phi[:, None]
        return q

    def fila(self, obs: dict) -> dict[str, float]:
        """Q(s,a) de las acciones permitidas, por nombre abstracto (como una fila de la tabla)."""
        q = self.valores(codificar(obs)[None, :])[0]
        return {a: float(q[INDICE[a]]) for a in ag.acciones(obs)}

    def a_bytes(self) -> bytes:
        buf = io.BytesIO()
        arrays = {}
        for i, (w, b) in enumerate(self.pesos):
            arrays[f"w{i}"], arrays[f"b{i}"] = w, b
        np.savez_compressed(buf, **arrays)
        return buf.getvalue()

    @classmethod
    def de_bytes(cls, datos: bytes, info: dict | None = None) -> RedQ:
        z = np.load(io.BytesIO(datos))
        n = len([k for k in z.files if k.startswith("w")])
        return cls([(z[f"w{i}"], z[f"b{i}"]) for i in range(n)], info)


def politica_red(red: RedQ):
    """Greedy: la acción de mayor Q entre las permitidas. La red siempre tiene una opinión."""

    def politica(obs: dict, rng: random.Random) -> str:
        fila = red.fila(obs)
        return ag.concreta(obs, max(fila, key=fila.get))

    return politica


def consejo(red: RedQ, obs: dict) -> dict:
    """Mismo formato que el consejo de la tabla, sin conteo de visitas (la red no cuenta)."""
    fila = red.fila(obs)
    opciones = [{"accion": ag.concreta(obs, a), "abstracta": a, "q": q, "n": None} for a, q in fila.items()]
    elegida = max(opciones, key=lambda o: o["q"])["accion"]
    a, pp = obs["a_puntos"], obs["puntos_partido"]
    descripcion = [
        ("entrada", f"{N_RASGOS} números: la observación entera"),
        ("mis cartas", " · ".join(nombre(tuple(c)) for c in sorted((tuple(c) for c in obs["mis_cartas"]), key=jerarquia, reverse=True)) or "ninguna"),
        ("mis tantos", str(obs["mis_tantos"])),
        ("tanteador", f"me faltan {a - pp['yo']} · al rival {a - pp['rival']}"),
    ]
    return {
        "estado": "red",
        "descripcion": descripcion,
        "opciones": opciones,
        "elige": elegida,
        "conocido": True,
        "red": {"objetivo": red.info.get("objetivo", "puntos")},
    }


# --- Lo que aprendió: la red mirada en situaciones armadas a propósito --------------


def _mano(rng: random.Random, mias: list | None, mano: int, puntos: list[int], a_puntos: int) -> Mano:
    """Una mano con mis cartas (o al azar) y el resto del mazo repartido al azar."""
    resto = [c for c in MAZO if not mias or c not in mias]
    rng.shuffle(resto)
    yo = list(mias) if mias else resto[:3]
    rival = resto[3:6]
    return Mano(iniciales=[yo, rival], mano=mano, puntos_partido=list(puntos), a_puntos=a_puntos)


def lo_aprendido(red: RedQ, muestras: int = 6000, semilla: int = 11) -> dict:
    """Los mismos tres resúmenes que la tabla (inicio, envido, truco), pero la red no tiene
    filas: se le muestran situaciones al azar y se promedia lo que contesta."""
    rng = random.Random(semilla)
    inicio = np.zeros((5, 5)), np.zeros((5, 5))
    envido_obs: list[tuple[int, dict]] = []
    truco_obs: list[tuple[int, dict]] = []
    inicio_obs: list[tuple[int, int, dict]] = []
    for k in range(muestras):
        puntos = ag.tanteador_al_azar(rng)
        m = _mano(rng, None, k % 2, puntos, 15)
        cartas = sorted(m.iniciales[0], key=jerarquia, reverse=True)
        cat, tramo = ag.categoria(cartas[0]), ag.tramo_tantos(m.tantos(0))
        if m.mano == 0:
            inicio_obs.append((cat, tramo, m.observacion(0, con_eventos=False)))
        else:
            # el rival es mano: le canta envido o truco antes de que yo juegue
            cantada = "envido" if k % 4 == 1 else "truco"
            m.aplicar(1, cantada)
            obs = m.observacion(0, con_eventos=False)
            (envido_obs if cantada == "envido" else truco_obs).append((tramo if cantada == "envido" else cat, obs))
    if inicio_obs:
        x, mk = codificar_lote([o for _, _, o in inicio_obs])
        v = np.where(mk, red.valores(x), -np.inf).max(axis=1)
        for (c, t, _), vi in zip(inicio_obs, v, strict=True):
            inicio[0][c, t] += vi
            inicio[1][c, t] += 1

    def decisiones(grupo: list[tuple[int, dict]], opciones: list[str], etiquetas) -> list[dict]:
        filas = []
        if not grupo:
            return filas
        x, mk = codificar_lote([o for _, o in grupo])
        q = red.valores(x)
        for g in range(len(etiquetas)):
            idx = [i for i, (k, _) in enumerate(grupo) if k == g]
            valores = {}
            for a in opciones:
                j = INDICE[a]
                vals = [q[i, j] for i in idx if mk[i, j]]
                valores[a] = {"q": float(np.mean(vals)) if vals else None, "n": len(vals)}
            vistos = {a: v["q"] for a, v in valores.items() if v["q"] is not None}
            filas.append({"grupo": etiquetas[g], "valores": valores, "elige": max(vistos, key=vistos.get) if vistos else None})
        return filas

    suma, cuenta = inicio
    return {
        "inicio": {
            "filas": list(ag.CATEGORIAS),
            "columnas": list(ag.TRAMOS_TANTOS),
            "valores": [[float(suma[c, t] / cuenta[c, t]) if cuenta[c, t] else None for t in range(5)] for c in range(5)],
            "visitas": [[int(cuenta[c, t]) for t in range(5)] for c in range(5)],
        },
        "envido": decisiones(envido_obs, ["quiero", "no_quiero", "envido", "real_envido", "falta_envido"], ag.TRAMOS_TANTOS),
        "truco": decisiones(truco_obs, ["quiero", "no_quiero", "retruco", "envido", "real_envido", "falta_envido"], ag.CATEGORIAS),
    }


# Manos fijas para "me cantan falta envido": cartas bajas (no pesan en el truco) y tantos distintos
MANOS_FALTA = {
    23: [(3, "oro"), (10, "oro"), (4, "basto")],  # 3 + 0 + 20
    27: [(7, "copa"), (10, "copa"), (4, "basto")],
    31: [(7, "copa"), (4, "copa"), (5, "basto")],
}


def tanteador(red: RedQ, a_puntos: int = 30, repartos: int = 24, semilla: int = 5) -> dict:
    """Cómo cambia lo que piensa la red con el tanteador (filas: mis puntos; columnas: los del rival).

    Todo al empezar una mano siendo mano, con repartos al azar:
    - valor: V(s) = max_a Q(s,a). Si la red aprendió a ganar el partido (recompensa ±1 al
      final), (1 + V) / 2 es su probabilidad de ganarlo.
    - abre: en qué fracción de los repartos su primera jugada es cantar falta envido.
    - falta[tantos]: Q(quiero) − Q(no quiero) cuando el rival es mano y le canta falta envido
      de entrada, con una mano fija de esos tantos; positivo = la quiere.
    """
    rng = random.Random(semilla)
    n = a_puntos
    obs_valor: list[dict] = []
    for yo in range(n):
        for rival in range(n):
            for _ in range(repartos):
                obs_valor.append(_mano(rng, None, 0, [yo, rival], a_puntos).observacion(0, con_eventos=False))
    x, mk = codificar_lote(obs_valor)
    q = np.where(mk, red.valores(x), -np.inf)
    v = q.max(axis=1).reshape(n, n, repartos).mean(axis=2)
    abre = (q.argmax(axis=1) == INDICE["falta_envido"]).reshape(n, n, repartos).mean(axis=2)

    falta = {}
    for tantos, cartas in MANOS_FALTA.items():
        obs_f = []
        for yo in range(n):
            for rival in range(n):
                m = _mano(rng, cartas, 1, [yo, rival], a_puntos)
                m.aplicar(1, "falta_envido")
                obs_f.append(m.observacion(0, con_eventos=False))
        x, _ = codificar_lote(obs_f)
        qf = red.valores(x)
        falta[str(tantos)] = (qf[:, INDICE["quiero"]] - qf[:, INDICE["no_quiero"]]).reshape(n, n).round(4).tolist()
    return {
        "a_puntos": a_puntos,
        "valor": v.round(4).tolist(),
        "abre": abre.round(4).tolist(),
        "falta": falta,
        "manos_falta": {str(k): [list(c) for c in v] for k, v in MANOS_FALTA.items()},
    }


# --- Evaluar partidos enteros ------------------------------------------------------


def evaluar_partidos(politica, rival, n: int, a_puntos: int, semilla: int) -> dict:
    """Partidos completos contra un rival fijo: cuántos gana (y su intervalo) y cuántas manos duran."""
    from .motor import Partido
    from .rivales import POLITICAS

    rng = random.Random(semilla)
    pols = (politica, POLITICAS[rival] if isinstance(rival, str) else rival)
    ganados = manos = 0
    for k in range(n):
        p = Partido(a_puntos=a_puntos, semilla=rng.randrange(2**31))
        p.numero = k % 2  # la mitad de los partidos arranca siendo mano el rival
        while not p.terminado:
            m = p.repartir()
            while not m.terminada:
                j = m.actor()
                m.aplicar(j, pols[j](m.observacion(j, con_eventos=False), rng))
            p.cerrar_mano()
            manos += 1
        ganados += p.ganador == 0
    f = ganados / n
    return {"ganados": f, "margen": 1.96 * (f * (1 - f) / n) ** 0.5, "n": n, "manos_por_partido": manos / n}
