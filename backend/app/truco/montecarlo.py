"""Predicción por Monte Carlo: ¿cuánto vale una mano antes de jugarla?

Se fija una política para cada jugador y se juegan muchas manos. Cada mano es un
episodio; su retorno es G = puntos míos − puntos del rival (γ = 1, porque la mano es
corta y un punto vale lo mismo al principio que al final). El valor de un estado
inicial es el promedio de los retornos de las manos que empezaron así:

    V_π(s) ≈ (1/N(s)) · Σ G_i        (ley de los grandes números)

El estado inicial completo (mis tres cartas + quién es mano) tiene miles de
combinaciones, así que se agrupa por rasgos que se pueden leer: los tantos de envido
y la mejor carta para el truco. Cada mano visita su estado inicial una sola vez, así
que la primera visita y todas las visitas dan lo mismo.

No necesita conocer el modelo del entorno (las probabilidades de cada transición):
solo jugar y promediar.
"""

import math
import random
from dataclasses import dataclass, field

from .cartas import jerarquia
from .motor import nueva_mano
from .rivales import POLITICAS

COLUMNAS_TANTOS = ["≤7", *[str(t) for t in range(20, 34)]]
COLUMNAS_MEJOR = ["4", "5", "6", "7 falso", "10", "11", "12", "1 falso", "2", "3", "7 oro", "7 esp.", "1 basto", "1 espada"]


def columna_tantos(t: int) -> int:
    return 0 if t <= 7 else t - 19


@dataclass
class Acumulador:
    """Media e intervalo de confianza del 95 % de un retorno, sin guardar cada valor."""

    n: int = 0
    suma: float = 0.0
    suma2: float = 0.0

    def agregar(self, g: float) -> None:
        self.n += 1
        self.suma += g
        self.suma2 += g * g

    @property
    def media(self) -> float | None:
        return self.suma / self.n if self.n else None

    @property
    def margen(self) -> float | None:
        if self.n < 2:
            return None
        var = max(0.0, (self.suma2 - self.suma**2 / self.n) / (self.n - 1))
        return 1.96 * math.sqrt(var / self.n)

    def resumen(self) -> dict:
        return {"n": self.n, "media": self.media, "margen": self.margen}


@dataclass
class Estimacion:
    total: Acumulador = field(default_factory=Acumulador)
    por_rol: dict[str, Acumulador] = field(default_factory=lambda: {"mano": Acumulador(), "pie": Acumulador()})
    tantos: dict[str, list[Acumulador]] = field(
        default_factory=lambda: {r: [Acumulador() for _ in COLUMNAS_TANTOS] for r in ("mano", "pie")}
    )
    mejor: dict[str, list[Acumulador]] = field(
        default_factory=lambda: {r: [Acumulador() for _ in COLUMNAS_MEJOR] for r in ("mano", "pie")}
    )
    ganadas: int = 0
    perdidas: int = 0
    motivos: dict[str, int] = field(default_factory=dict)
    curva: list[dict] = field(default_factory=list)

    def agregar(self, rol: str, tantos: int, mejor: int, g: int, motivo: str) -> None:
        self.total.agregar(g)
        self.por_rol[rol].agregar(g)
        self.tantos[rol][columna_tantos(tantos)].agregar(g)
        self.mejor[rol][mejor - 1].agregar(g)
        self.ganadas += g > 0
        self.perdidas += g < 0
        self.motivos[motivo] = self.motivos.get(motivo, 0) + 1

    def marcar_curva(self) -> None:
        self.curva.append({"n": self.total.n, **{k: v for k, v in self.total.resumen().items() if k != "n"}})

    def resumen(self) -> dict:
        return {
            "episodios": self.total.n,
            "total": self.total.resumen(),
            "por_rol": {r: a.resumen() for r, a in self.por_rol.items()},
            "ganadas": self.ganadas,
            "perdidas": self.perdidas,
            "motivos": self.motivos,
            "tantos": {"columnas": COLUMNAS_TANTOS, **{r: [a.resumen() for a in fila] for r, fila in self.tantos.items()}},
            "mejor": {"columnas": COLUMNAS_MEJOR, **{r: [a.resumen() for a in fila] for r, fila in self.mejor.items()}},
            "curva": self.curva,
        }


def jugar_mano(politica_yo: str, politica_rival: str, rng: random.Random, yo_mano: bool) -> tuple[int, int, int, str]:
    """Juega una mano completa (yo = jugador 0). Devuelve tantos, mejor carta, retorno y motivo."""
    pols = (POLITICAS[politica_yo], POLITICAS[politica_rival])
    m = nueva_mano(rng, mano=0 if yo_mano else 1)
    while not m.terminada:
        j = m.actor()
        m.aplicar(j, pols[j](m.observacion(j, con_eventos=False), rng))
    mejor = max(jerarquia(c) for c in m.iniciales[0])
    return m.tantos(0), mejor, m.puntos[0] - m.puntos[1], m.motivo or ""


def simular(est: Estimacion, politica_yo: str, politica_rival: str, n: int, rng: random.Random) -> None:
    """Agrega n manos a la estimación, alternando quién es mano."""
    for _ in range(n):
        yo_mano = est.total.n % 2 == 0
        tantos, mejor, g, motivo = jugar_mano(politica_yo, politica_rival, rng, yo_mano)
        est.agregar("mano" if yo_mano else "pie", tantos, mejor, g, motivo)
