"""Torneo todos contra todos, con repartos duplicados, Elo y Bradley-Terry.

Repartos duplicados: cada reparto se juega dos veces con las mismas cartas, cambiando
de asiento (A con las cartas del jugador 0 y después con las del jugador 1). Así la suerte
del reparto se cancela y lo que queda es cómo juega cada uno.

Elo: después de cada mano, el que sumó más puntos "ganó" (empate si suman igual):
    E = 1 / (1 + 10^((R_rival − R) / 400))      R ← R + K (S − E)
Depende del orden en que se jugaron las manos.

Bradley-Terry: P(i le gana a j) = p_i / (p_i + p_j). Se ajustan los p con todas las manos
a la vez (máxima verosimilitud, algoritmo MM), así no depende del orden. Se informa en la
misma escala que Elo: 400·log10(p) centrado en 1500.

Además, como no todas las manos valen lo mismo, la tabla de puntos por mano: cuánto le
saca cada uno a cada otro, en promedio, con su intervalo.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .agente import tanteador_al_azar
from .cartas import repartir
from .motor import Mano

K_ELO = 16


def reparto(semilla: int, k: int) -> tuple[list, list, int, list[int]]:
    rng = random.Random(semilla * 1_000_003 + k)
    c0, c1 = repartir(rng)
    return c0, c1, k % 2, tanteador_al_azar(rng)


def nueva(c0, c1, mano: int, puntos: list[int]) -> Mano:
    return Mano(iniciales=[list(c0), list(c1)], mano=mano, puntos_partido=list(puntos))


def jugar_sync(m: Mano, jugadores, rng: random.Random) -> int:
    while not m.terminada:
        j = m.actor()
        m.aplicar(j, jugadores[j](m.observacion(j, con_eventos=False), rng))
    return m.puntos[0] - m.puntos[1]


async def jugar_async(m: Mano, jugadores, rng: random.Random) -> int:
    from .llm import JugadorLLM

    while not m.terminada:
        j = m.actor()
        obs = m.observacion(j, con_eventos=False)
        jug = jugadores[j]
        if isinstance(jug, JugadorLLM):
            accion, _ = await jug.decidir(obs, rng)
        else:
            accion = jug(obs, rng)
        m.aplicar(j, accion)
    return m.puntos[0] - m.puntos[1]


@dataclass
class Tabla:
    nombres: list[str]
    elo: list[float] = field(default_factory=list)
    historia: list[dict] = field(default_factory=list)  # Elo de cada uno, cada tanto
    ganadas: list[list[float]] = field(
        default_factory=list
    )  # [i][j]: manos que i le ganó a j (empate 0,5)
    jugadas: list[list[int]] = field(default_factory=list)
    suma: list[list[float]] = field(default_factory=list)  # puntos de i contra j
    suma2: list[list[float]] = field(default_factory=list)
    manos: int = 0

    def __post_init__(self) -> None:
        n = len(self.nombres)
        self.elo = [1500.0] * n
        self.ganadas = [[0.0] * n for _ in range(n)]
        self.jugadas = [[0] * n for _ in range(n)]
        self.suma = [[0.0] * n for _ in range(n)]
        self.suma2 = [[0.0] * n for _ in range(n)]
        self.historia = [{"mano": 0, "elo": list(self.elo)}]

    def registrar(self, i: int, j: int, g: int) -> None:
        """g = puntos de i menos los de j en una mano."""
        s = 1.0 if g > 0 else 0.0 if g < 0 else 0.5
        e = 1 / (1 + 10 ** ((self.elo[j] - self.elo[i]) / 400))
        self.elo[i] += K_ELO * (s - e)
        self.elo[j] -= K_ELO * (s - e)
        for a, b, ga, sa in ((i, j, g, s), (j, i, -g, 1 - s)):
            self.ganadas[a][b] += sa
            self.jugadas[a][b] += 1
            self.suma[a][b] += ga
            self.suma2[a][b] += ga * ga
        self.manos += 1
        paso = 1 if self.manos < 200 else max(1, self.manos // 200)
        if self.manos % paso == 0:
            self.historia.append(
                {"mano": self.manos, "elo": [round(x, 1) for x in self.elo]}
            )

    def bradley_terry(self, iteraciones: int = 200) -> list[float]:
        n = len(self.nombres)
        p = [1.0] * n
        for _ in range(iteraciones):
            nuevo = []
            for i in range(n):
                w = (
                    sum(self.ganadas[i][j] for j in range(n) if j != i) + 0.5
                )  # medio partido de prior
                den = sum(
                    (self.jugadas[i][j] + 1) / (p[i] + p[j]) for j in range(n) if j != i
                )
                nuevo.append(w / den if den else p[i])
            media = math.exp(sum(math.log(x) for x in nuevo) / n)
            p = [x / media for x in nuevo]
        return [1500 + 400 * math.log10(x) for x in p]

    def resumen(self) -> dict:
        n = len(self.nombres)
        bt = self.bradley_terry()
        puntos = []
        for i in range(n):
            fila = []
            for j in range(n):
                k = self.jugadas[i][j]
                if i == j or not k:
                    fila.append(None)
                    continue
                media = self.suma[i][j] / k
                var = max(
                    0.0, (self.suma2[i][j] - self.suma[i][j] ** 2 / k) / max(1, k - 1)
                )
                fila.append(
                    {
                        "media": media,
                        "margen": 1.96 * math.sqrt(var / k),
                        "manos": k,
                        "ganadas": self.ganadas[i][j] / k,
                    }
                )
            puntos.append(fila)
        ranking = []
        for i in range(n):
            k = sum(self.jugadas[i])
            ranking.append(
                {
                    "nombre": self.nombres[i],
                    "elo": self.elo[i],
                    "bt": bt[i],
                    "manos": k,
                    "puntos_por_mano": (sum(self.suma[i]) / k) if k else None,
                    "ganadas": (sum(self.ganadas[i]) / k) if k else None,
                }
            )
        ranking.sort(key=lambda r: -r["bt"])
        return {
            "participantes": self.nombres,
            "ranking": ranking,
            "puntos": puntos,
            "historia": self.historia,
            "manos": self.manos,
        }
