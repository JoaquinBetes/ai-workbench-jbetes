"""Un LLM de Ollama como jugador de truco.

En cada decisión se le describe la mesa en castellano —lo mismo que ve cualquier
jugador: sus cartas, las bazas, los cantos, el tanteador— y se le pide que elija una de
las acciones permitidas. La salida es estructurada: el esquema JSON restringe `accion`
a la lista de permitidas (enum), así nunca puede elegir algo ilegal, y le pide primero
una `razon` corta (escribir antes de elegir es pensar en voz alta).

No aprende nada entre manos: su "política" es lo que trae del preentrenamiento más el
prompt. Es estocástica (muestrea con temperatura) y no hay forma de saber π(a|s) sin
pedírsela, por eso no se usa en la evaluación off-policy.

Nombre de la política: "llm:<modelo>" (por ejemplo "llm:qwen3:8b"); "~p" al final
le activa el modo de razonamiento (thinking) de Qwen3, mucho más lento.
"""

from __future__ import annotations

import json
import random
import time
from collections import deque

from ollama import AsyncClient

from .cartas import jerarquia, nombre
from .motor import CANTOS_TRUCO, NOMBRES_ACCION, carta_de_accion
from .rivales import heuristico

REGLAS = """Sos un jugador de truco argentino muy bueno. Jugás de a dos, sin flor, con el mazo español de 40 cartas.

Jerarquía para el truco (de mayor a menor): 1 de espada, 1 de basto, 7 de espada, 7 de oro, los 3, los 2, \
1 de copa y 1 de oro, los 12, los 11, los 10, 7 de copa y 7 de basto, los 6, los 5, los 4.
La mano se gana con dos bazas. Si una baza es parda (empate), define la siguiente; si todas son pardas, gana el mano.

Envido: dos cartas del mismo palo suman 20 más sus números (10, 11 y 12 valen 0); si no hay dos del mismo palo, vale la más alta.
Solo se canta en la primera baza, antes de tirar tu carta. Envido vale 2, real envido 3, falta envido lo que le falta
al que va ganando para terminar. Si no lo quieren, el que cantó gana lo que valía antes del último canto (mínimo 1).
Empate de tantos: gana el mano.

Truco vale 2, retruco 3, vale cuatro 4. Solo puede subir el que aceptó el último canto. Si no quieren, el que cantó
gana lo que valía antes. Sin truco, la mano vale 1. Irse al mazo le da los puntos de la mano al rival.

No ves las cartas del rival. Podés mentir (cantar sin tener) y podés desconfiar de lo que canta el otro.
Elegí siempre una de las acciones permitidas y explicá en una frase corta por qué."""


def _texto_accion(accion: str) -> str:
    if accion.startswith("jugar:"):
        return f"tirar el {nombre(carta_de_accion(accion))}"
    return NOMBRES_ACCION.get(accion, accion)


def describir_mesa(obs: dict) -> str:
    cartas = sorted((tuple(c) for c in obs["mis_cartas"]), key=jerarquia, reverse=True)
    lineas = [
        f"Sos {'mano' if obs['soy_mano'] else 'pie'}.",
        f"Tanteador: vos {obs['puntos_partido']['yo'] + obs['puntos_mano']['yo']}, rival "
        f"{obs['puntos_partido']['rival'] + obs['puntos_mano']['rival']}, a {obs['a_puntos']}.",
        "Tus cartas (de la más fuerte a la más débil): "
        + (", ".join(nombre(c) for c in cartas) or "ninguna")
        + ".",
        f"Tus tantos de envido: {obs['mis_tantos']}.",
    ]
    for i, b in enumerate(obs["bazas"]):
        if not b["mia"] and not b["rival"]:
            continue
        r = obs["resultados"][i] if i < len(obs["resultados"]) else "en juego"
        res = {
            "yo": "la ganaste vos",
            "rival": "la ganó el rival",
            None: "parda",
            "en juego": "en juego",
        }[r]
        lineas.append(
            f"Baza {i + 1}: vos {nombre(tuple(b['mia'])) if b['mia'] else '(todavía no tiraste)'}, "
            f"rival {nombre(tuple(b['rival'])) if b['rival'] else '(todavía no tiró)'} → {res}."
        )
    nivel = {
        1: "no se cantó truco",
        2: "truco querido (vale 2)",
        3: "retruco querido (vale 3)",
        4: "vale cuatro querido (vale 4)",
    }
    lineas.append(f"Truco: {nivel[obs['truco_nivel']]}.")
    e = obs["envido"]
    if e:
        quien = "vos" if e["ganador"] == "yo" else "el rival"
        extra = (
            f" El rival tenía {e['tantos_rival']}."
            if e["tantos_rival"] is not None
            else ""
        )
        lineas.append(
            f"Envido: {'querido' if e['querido'] else 'no querido'}, lo ganó {quien} ({e['puntos']} puntos).{extra}"
        )
    p = obs["pendiente"]
    if p and p["canto"] == "rival":
        if p["tipo"] == "envido":
            lineas.append(
                "El rival te cantó: "
                + " + ".join(NOMBRES_ACCION[c].lower() for c in p["cadena"])
                + ". Tenés que contestar."
            )
        else:
            lineas.append(
                f"El rival te cantó {CANTOS_TRUCO[p['nivel']].replace('_', ' ')}. Tenés que contestar."
            )
    lineas.append("Acciones permitidas:")
    lineas += [f'- "{a}": {_texto_accion(a)}' for a in obs["legales"]]
    return "\n".join(lineas)


def esquema(legales: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "razon": {"type": "string", "description": "Por qué, en una frase corta"},
            "accion": {"type": "string", "enum": legales},
        },
        "required": ["razon", "accion"],
    }


class JugadorLLM:
    def __init__(
        self,
        ollama: AsyncClient,
        modelo: str,
        pensar: bool = False,
        temperatura: float = 0.7,
    ):
        self.ollama = ollama
        self.modelo = modelo
        self.pensar = pensar
        self.temperatura = temperatura
        self.decisiones = 0
        self.segundos = 0.0
        self.tokens = 0
        self.respaldos = 0  # decisiones que tomó el heurístico porque el LLM falló
        self.razones: deque[dict] = deque(maxlen=12)

    async def decidir(self, obs: dict, rng: random.Random) -> tuple[str, str | None]:
        legales = obs["legales"]
        if len(legales) == 1:
            return legales[0], None
        mensajes = [
            {"role": "system", "content": REGLAS},
            {"role": "user", "content": describir_mesa(obs)},
        ]
        t0 = time.perf_counter()
        try:
            r = await self.ollama.chat(
                model=self.modelo,
                messages=mensajes,
                think=self.pensar,
                format=esquema(legales),
                options={
                    "temperature": self.temperatura,
                    "num_predict": 2048 if self.pensar else 160,
                    "seed": rng.randrange(1 << 30),
                },
            )
            datos = json.loads(r.message.content or "{}")
            accion, razon = (
                datos.get("accion"),
                (datos.get("razon") or "").strip()[:240],
            )
            self.tokens += r.eval_count or 0
            if accion not in legales:
                raise ValueError(f"acción fuera de las permitidas: {accion!r}")
        except (
            Exception
        ) as e:  # el modelo no respondió o respondió mal: juega el heurístico
            self.respaldos += 1
            accion, razon = (
                heuristico(obs, rng),
                f"(respaldo del heurístico: {str(e)[:80]})",
            )
        self.decisiones += 1
        self.segundos += time.perf_counter() - t0
        self.razones.append(
            {"accion": accion, "texto": _texto_accion(accion), "razon": razon}
        )
        return accion, razon

    def estadisticas(self) -> dict:
        return {
            "modelo": self.modelo,
            "pensar": self.pensar,
            "decisiones": self.decisiones,
            "segundos_por_decision": (self.segundos / self.decisiones)
            if self.decisiones
            else None,
            "tokens": self.tokens,
            "respaldos": self.respaldos,
            "razones": list(self.razones),
        }


def es_llm(nombre_politica: str) -> bool:
    return nombre_politica.startswith("llm:")


def parsear_llm(nombre_politica: str) -> tuple[str, bool]:
    """'llm:qwen3:8b~p' → ('qwen3:8b', True)."""
    resto = nombre_politica[4:]
    pensar = resto.endswith("~p")
    modelo = resto[:-2] if pensar else resto
    if not modelo or len(modelo) > 60:
        raise ValueError("Falta el modelo del LLM.")
    return modelo, pensar
