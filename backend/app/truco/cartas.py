"""El mazo español de 40 cartas y las dos formas de medir una carta.

- Para el **truco** cada carta tiene una jerarquía (14 = el ancho de espada, 1 = los cuatros).
- Para el **envido** vale su número, salvo las figuras (10, 11 y 12), que valen 0.

Una carta es una tupla `(numero, palo)`: así es inmutable, se compara por valor y
pasa a JSON como una lista de dos elementos.
"""

import random
from itertools import combinations

PALOS = ("espada", "basto", "oro", "copa")
NUMEROS = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12)

Carta = tuple[int, str]

MAZO: tuple[Carta, ...] = tuple((n, p) for p in PALOS for n in NUMEROS)

# Las cartas "bravas" tienen jerarquía propia; el resto depende solo del número.
_BRAVAS = {(1, "espada"): 14, (1, "basto"): 13, (7, "espada"): 12, (7, "oro"): 11}
_POR_NUMERO = {3: 10, 2: 9, 1: 8, 12: 7, 11: 6, 10: 5, 7: 4, 6: 3, 5: 2, 4: 1}


def jerarquia(carta: Carta) -> int:
    """Fuerza de la carta en el truco: 14 (ancho de espada) a 1 (cuatros)."""
    return _BRAVAS.get(carta, _POR_NUMERO[carta[0]])


def valor_envido(carta: Carta) -> int:
    return carta[0] if carta[0] <= 7 else 0


def envido(cartas: list[Carta] | tuple[Carta, ...]) -> int:
    """Tantos de envido: 20 + las dos del mismo palo; si no hay dos del mismo palo, la más alta."""
    mejor = max((valor_envido(c) for c in cartas), default=0)
    for a, b in combinations(cartas, 2):
        if a[1] == b[1]:
            mejor = max(mejor, 20 + valor_envido(a) + valor_envido(b))
    return mejor


def nombre(carta: Carta) -> str:
    return f"{carta[0]} de {carta[1]}"


def repartir(rng: random.Random) -> tuple[list[Carta], list[Carta]]:
    """Tres cartas para cada uno, del mismo mazo mezclado."""
    cartas = rng.sample(MAZO, 6)
    return cartas[0::2], cartas[1::2]
