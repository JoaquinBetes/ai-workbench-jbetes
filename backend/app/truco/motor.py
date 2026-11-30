"""Motor del Truco argentino para dos jugadores, sin flor.

Es el **entorno** del laboratorio, escrito desde cero (sin Gym). Una `Mano` es un
episodio: se reparte, los jugadores actúan por turnos y al final cada uno suma puntos.
Un `Partido` encadena manos hasta que alguien llega a `a_puntos` (15 por defecto).

Interfaz de entorno:
  mano.actor()            quién tiene que decidir ahora (0 o 1)
  mano.legales(j)         acciones permitidas para j (lista de textos)
  mano.aplicar(j, a)      ejecuta la acción; tira ValueError si no es legal
  mano.observacion(j)     lo que ve el jugador j (sin las cartas del rival)

Acciones (textos):
  "jugar:<numero>:<palo>"                      tirar una carta
  "envido" | "real_envido" | "falta_envido"    cantar o subir el envido
  "truco" | "retruco" | "vale_cuatro"          cantar o subir el truco
  "quiero" | "no_quiero"                       responder el canto pendiente
  "mazo"                                       irse al mazo

Reglas (decisiones de la entrega T1):
  - El envido se canta en la primera baza, antes de tirar la propia carta, y solo
    mientras no haya un truco querido. Respondiendo a un truco también se puede
    cantar envido ("el envido va primero"): se resuelve el envido y después se
    contesta el truco.
  - Cadenas de envido: envido, envido-envido, real envido y falta envido, en ese orden.
    No querido: el que cantó suma lo que valía la cadena sin el último canto (mínimo 1).
    Falta envido: lo que le falta al que va ganando para terminar el partido.
    Empate de tantos: gana el mano.
  - Truco 2, retruco 3, vale cuatro 4. Subir implica querer lo anterior. Solo puede
    subir el que tiene "el quiero" (el último que aceptó). No querido: el que cantó
    gana la mano con lo que valía antes.
  - Irse al mazo: el rival suma lo que vale la mano. Si es en la primera baza y el
    envido no se cantó, suma 1 más (el envido que no se jugó).
  - Pardas: si la primera es parda, define la segunda; si la primera tiene ganador y
    la segunda es parda, gana el de la primera; con una a una y la tercera parda,
    gana el de la primera; tres pardas, gana el mano. Después de una parda empieza
    el mano.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .cartas import Carta, envido, jerarquia, nombre, repartir

CANTOS_ENVIDO = ("envido", "real_envido", "falta_envido")
CANTOS_TRUCO = {2: "truco", 3: "retruco", 4: "vale_cuatro"}
NIVEL_TRUCO = {v: k for k, v in CANTOS_TRUCO.items()}
VALOR_ENVIDO = {"envido": 2, "real_envido": 3}

NOMBRES_ACCION = {
    "envido": "Envido",
    "real_envido": "Real envido",
    "falta_envido": "Falta envido",
    "truco": "Truco",
    "retruco": "Quiero retruco",
    "vale_cuatro": "Quiero vale cuatro",
    "quiero": "Quiero",
    "no_quiero": "No quiero",
    "mazo": "Me voy al mazo",
}


def accion_jugar(carta: Carta) -> str:
    return f"jugar:{carta[0]}:{carta[1]}"


def carta_de_accion(accion: str) -> Carta:
    _, numero, palo = accion.split(":")
    return (int(numero), palo)


def describir(accion: str) -> str:
    if accion.startswith("jugar:"):
        return nombre(carta_de_accion(accion))
    return NOMBRES_ACCION.get(accion, accion)


def decidir_bazas(resultados: list[int | None], mano: int) -> int | None:
    """Ganador de la mano según las bazas jugadas (None = parda), o None si sigue."""
    r = resultados
    if len(r) < 2:
        return None
    if len(r) == 2:
        a, b = r
        if a is not None and a == b:
            return a
        if a is None and b is not None:
            return b
        if a is not None and b is None:
            return a
        return None  # una a una, o dos pardas: hace falta la tercera
    a, b, c = r
    if a is None and b is None:
        return c if c is not None else mano
    if c is None:
        return a  # una a una y parda la tercera: gana el de la primera
    return c


@dataclass
class Mano:
    iniciales: list[list[Carta]]
    mano: int = 0
    puntos_partido: list[int] = field(default_factory=lambda: [0, 0])
    a_puntos: int = 15

    cartas: list[list[Carta]] = field(init=False)
    bazas: list[list[Carta | None]] = field(init=False)
    resultados: list[int | None] = field(init=False)
    turno: int = field(init=False)

    truco_nivel: int = field(init=False, default=1)  # puntos en juego: 1 sin truco
    truco_quiero: int | None = field(init=False, default=None)  # quién puede subir
    truco_pendiente: dict | None = field(init=False, default=None)  # {"nivel", "canto"}

    envido_estado: str = field(init=False, default="abierto")  # abierto | cantando | cerrado
    envido_cadena: list[str] = field(init=False, default_factory=list)
    envido_canto: int | None = field(init=False, default=None)
    envido_resultado: dict | None = field(init=False, default=None)

    puntos: list[int] = field(init=False, default_factory=lambda: [0, 0])
    terminada: bool = field(init=False, default=False)
    ganador: int | None = field(init=False, default=None)
    fin_partido: bool = field(init=False, default=False)
    motivo: str | None = field(init=False, default=None)
    eventos: list[dict] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self.cartas = [list(c) for c in self.iniciales]
        self.bazas = [[None, None]]
        self.resultados = []
        self.turno = self.mano

    # --- Consultas -----------------------------------------------------------------

    @property
    def baza(self) -> int:
        return len(self.bazas) - 1

    def actor(self) -> int | None:
        if self.terminada:
            return None
        if self.envido_estado == "cantando":
            return 1 - self.envido_canto
        if self.truco_pendiente:
            return 1 - self.truco_pendiente["canto"]
        return self.turno

    def tantos(self, j: int) -> int:
        return envido(self.iniciales[j])

    def _puede_envido(self, j: int) -> bool:
        return (
            self.envido_estado == "abierto"
            and self.baza == 0
            and self.bazas[0][j] is None
            and self.truco_nivel == 1
        )

    def _subidas_envido(self) -> list[str]:
        ultimo = self.envido_cadena[-1]
        if ultimo == "envido":
            return (["envido"] if self.envido_cadena == ["envido"] else []) + ["real_envido", "falta_envido"]
        if ultimo == "real_envido":
            return ["falta_envido"]
        return []

    def legales(self, j: int) -> list[str]:
        if self.actor() != j:
            return []
        if self.envido_estado == "cantando":
            return ["quiero", "no_quiero", *self._subidas_envido()]
        if self.truco_pendiente:
            nivel = self.truco_pendiente["nivel"]
            acciones = ["quiero", "no_quiero"]
            if nivel < 4:
                acciones.append(CANTOS_TRUCO[nivel + 1])
            if self._puede_envido(j):
                acciones.extend(CANTOS_ENVIDO)
            return acciones
        acciones = [accion_jugar(c) for c in self.cartas[j]]
        if self._puede_envido(j):
            acciones.extend(CANTOS_ENVIDO)
        if self.truco_nivel < 4 and self.truco_quiero in (None, j):
            acciones.append(CANTOS_TRUCO[self.truco_nivel + 1])
        acciones.append("mazo")
        return acciones

    # --- Acciones ------------------------------------------------------------------

    def aplicar(self, j: int, accion: str) -> None:
        if accion not in self.legales(j):
            raise ValueError(f"Acción no permitida para el jugador {j}: {accion}")
        self.eventos.append({"tipo": "accion", "jugador": j, "accion": accion, "texto": describir(accion)})

        if self.envido_estado == "cantando":
            if accion in CANTOS_ENVIDO:
                self.envido_cadena.append(accion)
                self.envido_canto = j
            elif accion == "quiero":
                self._resolver_envido_querido()
            else:
                self._resolver_envido_no_querido()
            return

        if accion in CANTOS_ENVIDO:  # primer canto (en el turno o respondiendo a un truco)
            self.envido_estado = "cantando"
            self.envido_cadena = [accion]
            self.envido_canto = j
            return

        if self.truco_pendiente:
            nivel, canto = self.truco_pendiente["nivel"], self.truco_pendiente["canto"]
            if accion == "quiero":
                self.truco_nivel, self.truco_quiero, self.truco_pendiente = nivel, j, None
            elif accion == "no_quiero":
                self._terminar(canto, self.truco_nivel, "no quiso el " + CANTOS_TRUCO[nivel].replace("_", " "))
            else:  # subir: quiere lo anterior y canta lo siguiente
                self.truco_nivel, self.truco_quiero = nivel, j
                self.truco_pendiente = {"nivel": NIVEL_TRUCO[accion], "canto": j}
            return

        if accion in NIVEL_TRUCO:
            self.truco_pendiente = {"nivel": NIVEL_TRUCO[accion], "canto": j}
        elif accion == "mazo":
            extra = 1 if self.baza == 0 and self.envido_estado == "abierto" else 0
            self._terminar(1 - j, self.truco_nivel + extra, "se fue al mazo")
        else:
            self._jugar(j, carta_de_accion(accion))

    def _jugar(self, j: int, carta: Carta) -> None:
        self.cartas[j].remove(carta)
        self.bazas[-1][j] = carta
        otra = self.bazas[-1][1 - j]
        if otra is None:
            self.turno = 1 - j
            return
        # Baza completa
        if self.envido_estado == "abierto":
            self.envido_estado = "cerrado"
        f0, f1 = jerarquia(self.bazas[-1][0]), jerarquia(self.bazas[-1][1])
        ganador_baza = None if f0 == f1 else (0 if f0 > f1 else 1)
        self.resultados.append(ganador_baza)
        self.eventos.append({"tipo": "baza", "numero": len(self.resultados), "ganador": ganador_baza})
        ganador = decidir_bazas(self.resultados, self.mano)
        if ganador is not None:
            self._terminar(ganador, self.truco_nivel, "ganó las bazas")
            return
        self.bazas.append([None, None])
        self.turno = self.mano if ganador_baza is None else ganador_baza

    def _valor_falta(self) -> int:
        marcador = [self.puntos_partido[i] + self.puntos[i] for i in range(2)]
        return max(1, self.a_puntos - max(marcador))

    def _resolver_envido_querido(self) -> None:
        if "falta_envido" in self.envido_cadena:
            valor = self._valor_falta()
        else:
            valor = sum(VALOR_ENVIDO[c] for c in self.envido_cadena)
        t = [self.tantos(0), self.tantos(1)]
        ganador = self.mano if t[0] == t[1] else (0 if t[0] > t[1] else 1)
        pie = 1 - self.mano
        # El mano dice sus tantos; el pie los dice solo si gana ("son buenas" si no).
        visibles = {self.mano: t[self.mano], pie: t[pie] if ganador == pie else None}
        self.envido_resultado = {
            "querido": True,
            "cadena": list(self.envido_cadena),
            "ganador": ganador,
            "puntos": valor,
            "tantos": [visibles[0], visibles[1]],
        }
        self.eventos.append({"tipo": "envido", **self.envido_resultado})
        self._sumar_envido(ganador, valor)

    def _resolver_envido_no_querido(self) -> None:
        valor = max(1, sum(VALOR_ENVIDO.get(c, 0) for c in self.envido_cadena[:-1]))
        ganador = self.envido_canto
        self.envido_resultado = {
            "querido": False,
            "cadena": list(self.envido_cadena),
            "ganador": ganador,
            "puntos": valor,
            "tantos": [None, None],
        }
        self.eventos.append({"tipo": "envido", **self.envido_resultado})
        self._sumar_envido(ganador, valor)

    def _sumar_envido(self, ganador: int, valor: int) -> None:
        self.envido_estado = "cerrado"
        self.puntos[ganador] += valor
        if self.puntos_partido[ganador] + self.puntos[ganador] >= self.a_puntos:
            self.fin_partido = True
            self._terminar(ganador, 0, "llegó a los puntos con el envido")

    def _terminar(self, ganador: int, puntos: int, motivo: str) -> None:
        self.puntos[ganador] += puntos
        self.terminada, self.ganador, self.motivo = True, ganador, motivo
        self.truco_pendiente = None
        if self.envido_estado == "cantando":
            self.envido_estado = "cerrado"
        if self.puntos_partido[ganador] + self.puntos[ganador] >= self.a_puntos:
            self.fin_partido = True
        self.eventos.append({"tipo": "fin_mano", "ganador": ganador, "puntos": list(self.puntos), "motivo": motivo})

    # --- Lo que ve cada jugador -----------------------------------------------------

    def observacion(self, j: int, con_eventos: bool = True) -> dict:
        """Todo lo que el jugador j puede saber. Las cartas del rival solo al terminar.

        `con_eventos=False` saltea la historia de la mano: las simulaciones no la usan.
        """
        rival = 1 - j

        def quien(x: int | None) -> str | None:
            return None if x is None else ("yo" if x == j else "rival")

        envido_info = None
        if self.envido_resultado:
            r = self.envido_resultado
            envido_info = {
                "querido": r["querido"],
                "cadena": r["cadena"],
                "ganador": quien(r["ganador"]),
                "puntos": r["puntos"],
                "tantos_mios": r["tantos"][j],
                "tantos_rival": r["tantos"][rival],
            }
        eventos = []
        for e in self.eventos if con_eventos else ():
            e2 = dict(e)
            for clave in ("jugador", "ganador"):
                if clave in e2 and isinstance(e2[clave], int):
                    e2[clave] = quien(e2[clave])
            if e2.get("tipo") == "envido":
                e2["tantos_mios"], e2["tantos_rival"] = e["tantos"][j], e["tantos"][rival]
                del e2["tantos"]
            if e2.get("tipo") == "fin_mano":
                e2["puntos_mios"], e2["puntos_rival"] = e["puntos"][j], e["puntos"][rival]
                del e2["puntos"]
            eventos.append(e2)
        pendiente = None
        if self.envido_estado == "cantando":
            pendiente = {"tipo": "envido", "canto": quien(self.envido_canto), "cadena": list(self.envido_cadena)}
        elif self.truco_pendiente:
            p = self.truco_pendiente
            pendiente = {"tipo": "truco", "canto": quien(p["canto"]), "nivel": p["nivel"]}
        return {
            "soy_mano": self.mano == j,
            "mis_cartas": [list(c) for c in self.cartas[j]],
            "mis_tantos": self.tantos(j),
            "bazas": [{"mia": b[j] and list(b[j]), "rival": b[rival] and list(b[rival])} for b in self.bazas],
            "resultados": [quien(r) for r in self.resultados],
            "cartas_rival_en_mano": len(self.cartas[rival]),
            "turno": quien(self.actor()),
            "legales": self.legales(j),
            "truco_nivel": self.truco_nivel,
            "truco_quiero": quien(self.truco_quiero),
            "pendiente": pendiente,
            "envido_estado": self.envido_estado,
            "envido": envido_info,
            "puntos_mano": {"yo": self.puntos[j], "rival": self.puntos[rival]},
            "puntos_partido": {"yo": self.puntos_partido[j], "rival": self.puntos_partido[rival]},
            "a_puntos": self.a_puntos,
            "terminada": self.terminada,
            "ganador": quien(self.ganador),
            "motivo": self.motivo,
            "cartas_rival": [list(c) for c in self.iniciales[rival]] if self.terminada else None,
            "eventos": eventos,
        }


def nueva_mano(rng: random.Random, mano: int = 0, puntos_partido: list[int] | None = None, a_puntos: int = 15) -> Mano:
    c0, c1 = repartir(rng)
    return Mano(iniciales=[c0, c1], mano=mano, puntos_partido=list(puntos_partido or [0, 0]), a_puntos=a_puntos)


@dataclass
class Partido:
    """Manos encadenadas hasta que alguien llega a `a_puntos`. El mano se alterna."""

    a_puntos: int = 15
    semilla: int | None = None
    puntos: list[int] = field(default_factory=lambda: [0, 0])
    numero: int = 0
    mano_actual: Mano | None = None
    terminado: bool = False
    ganador: int | None = None

    def __post_init__(self) -> None:
        self.rng = random.Random(self.semilla)

    def repartir(self) -> Mano:
        if self.terminado:
            raise ValueError("El partido ya terminó.")
        if self.mano_actual and not self.mano_actual.terminada:
            raise ValueError("La mano todavía no terminó.")
        quien_es_mano = self.numero % 2
        self.numero += 1
        self.mano_actual = nueva_mano(self.rng, quien_es_mano, self.puntos, self.a_puntos)
        return self.mano_actual

    def cerrar_mano(self) -> None:
        """Suma los puntos de la mano terminada al partido."""
        m = self.mano_actual
        if m is None or not m.terminada:
            raise ValueError("No hay una mano terminada para cerrar.")
        for i in range(2):
            self.puntos[i] += m.puntos[i]
        if max(self.puntos) >= self.a_puntos:
            self.terminado = True
            self.ganador = 0 if self.puntos[0] >= self.a_puntos else 1
