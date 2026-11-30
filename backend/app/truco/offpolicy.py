"""Evaluación off-policy: el valor de una política π con manos jugadas por otra, b.

Se juega con la política de comportamiento b (que explora) y se quiere V de la política
objetivo π (que no jugó). Cada mano se pesa con el cociente de importancia

    ρ = Π_t π(A_t|S_t) / b(A_t|S_t)        (sobre las decisiones propias de la mano)

    ordinario  V(s₀) ≈ Σ ρ·G / N           sin sesgo, varianza alta (puede no tener techo)
    ponderado  V(s₀) ≈ Σ ρ·G / Σ ρ         con sesgo que se va con N, varianza mucho menor

Hace falta **cobertura**: si π puede elegir una acción, b también (b(a|s) > 0). Por eso b
tiene que ser estocástica. Si π es determinista, ρ vale 0 en toda mano donde b se apartó
de π aunque sea una vez: solo cuentan las manos "que π también podría haber jugado".
"""

import math
import random
from dataclasses import dataclass

from .agente import tanteador_al_azar
from .motor import nueva_mano
from .politicas import Politica


def episodio(b: Politica, pi: Politica, rival, rng: random.Random) -> tuple[int, float]:
    m = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=tanteador_al_azar(rng))
    rho = 1.0
    while not m.terminada:
        j = m.actor()
        obs = m.observacion(j, con_eventos=False)
        if j == 1:
            m.aplicar(1, rival(obs, rng))
            continue
        dist = b.distribucion(obs)
        x, acum, accion, pb = rng.random(), 0.0, dist[-1][0], dist[-1][1]
        for a, p in dist:
            acum += p
            if x < acum:
                accion, pb = a, p
                break
        if rho > 0:
            rho *= pi.probabilidad(obs, accion) / pb
        m.aplicar(0, accion)
    return m.puntos[0] - m.puntos[1], rho


def on_policy(pi: Politica, rival, n: int, rng: random.Random) -> dict:
    """La referencia: π jugando de verdad (Monte Carlo común)."""
    suma = suma2 = 0.0
    for _ in range(n):
        m = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=tanteador_al_azar(rng))
        while not m.terminada:
            j = m.actor()
            pol = pi if j == 0 else rival
            m.aplicar(j, pol(m.observacion(j, con_eventos=False), rng))
        g = m.puntos[0] - m.puntos[1]
        suma += g
        suma2 += g * g
    media = suma / n
    var = max(0.0, (suma2 - suma * suma / n) / (n - 1))
    return {"media": media, "margen": 1.96 * math.sqrt(var / n), "n": n}


@dataclass
class Acumulado:
    n: int = 0
    suma_rho_g: float = 0.0
    suma_rho_g2: float = 0.0
    suma_rho: float = 0.0
    suma_rho2: float = 0.0
    con_peso: int = 0
    rho_max: float = 0.0
    suma_g: float = 0.0

    def agregar(self, g: float, rho: float) -> None:
        self.n += 1
        self.suma_rho_g += rho * g
        self.suma_rho_g2 += (rho * g) ** 2
        self.suma_rho += rho
        self.suma_rho2 += rho * rho
        self.con_peso += rho > 0
        self.rho_max = max(self.rho_max, rho)
        self.suma_g += g

    def punto(self) -> dict:
        n = self.n
        ordinario = self.suma_rho_g / n
        var = max(0.0, (self.suma_rho_g2 - self.suma_rho_g**2 / n) / max(1, n - 1))
        return {
            "n": n,
            "ordinario": ordinario,
            "margen_ordinario": 1.96 * math.sqrt(var / n),
            "ponderado": (self.suma_rho_g / self.suma_rho) if self.suma_rho > 0 else None,
            "comportamiento": self.suma_g / n,  # lo que vale b (sin pesar): lo que se ve jugando
            "con_peso": self.con_peso / n,
            "rho_max": self.rho_max,
            "rho_medio": self.suma_rho / n,  # tiende a 1 si hay cobertura
            "muestra_efectiva": (self.suma_rho**2 / self.suma_rho2) if self.suma_rho2 > 0 else 0.0,
        }
