"""El agente que aprende a jugar: una tabla Q y tres maneras de llenarla.

Estado (abstracción de la observación)
  La observación completa tiene demasiadas combinaciones para una tabla, así que el
  agente la resume en una clave de texto con lo que importa para decidir:

    fase      J = me toca jugar · E = me cantaron envido · T = me cantaron truco
    bazas     cómo salieron las anteriores: G gané, P perdí, = parda
    rol       m mano · p pie
    cartas    las que me quedan, por categoría de fuerza (4 brava, 3 tres, 2 dos o ancho falso,
              1 figura, 0 baja), de mayor a menor
    mesa      la carta que tiró el rival en esta baza (si todavía no contesté), por categoría
    envido    mis tantos por tramos (solo mientras el envido se puede jugar) y la cadena cantada
    falta     cuánto valdría un falta envido (solo si está en juego): 0 ≤ 5, 1 ≤ 10, 2 más
    truco     nivel en juego, quién puede subir (y: yo, r: el rival, n: nadie) y lo cantado

  Resumir pierde información (por ejemplo, el palo de las cartas o los tantos que dijo el
  rival): la clave no es un estado de Markov perfecto, y esa es una de las cosas que se ven.

Acciones
  Las cartas se nombran por su lugar en la mano: "alta", "media" y "baja". Así lo que
  aprende con un 3 y un 7 de copa le sirve con un 3 y un 6. Los cantos y respuestas van tal cual.

Recompensa
  R = diferencia de puntos que se produjo desde la decisión anterior del mismo jugador
  (el envido paga apenas se resuelve; el truco, al terminar la mano). γ = 1 por defecto.

Algoritmos (con α constante y política ε-greedy)
  monte_carlo  al terminar la mano: Q(s,a) ← Q(s,a) + α [G − Q(s,a)]   (on-policy, primera visita)
  sarsa        en cada paso: Q(s,a) ← Q(s,a) + α [R + γ Q(s',a') − Q(s,a)]   (on-policy)
  q_learning   en cada paso: Q(s,a) ← Q(s,a) + α [R + γ max_b Q(s',b) − Q(s,a)]   (off-policy)
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .cartas import Carta, jerarquia
from .motor import Mano, accion_jugar, nueva_mano
from .rivales import POLITICAS, heuristico

ALGORITMOS = ("monte_carlo", "sarsa", "q_learning")
NOMBRE_ALGORITMO = {"monte_carlo": "Monte Carlo", "sarsa": "SARSA", "q_learning": "Q-Learning"}
LUGARES = {3: ("alta", "media", "baja"), 2: ("alta", "baja"), 1: ("alta",)}
CATEGORIAS = ("baja", "figura", "dos o ancho falso", "tres", "brava")
TRAMOS_TANTOS = ("≤ 7", "20–23", "24–26", "27–29", "30–33")


def categoria(c: Carta) -> int:
    r = jerarquia(c)
    return 0 if r <= 4 else 1 if r <= 7 else 2 if r <= 9 else 3 if r == 10 else 4


def tramo_tantos(t: int) -> int:
    return 0 if t <= 7 else 1 if t <= 23 else 2 if t <= 26 else 3 if t <= 29 else 4


def _ordenadas(obs: dict) -> list[Carta]:
    return sorted((tuple(c) for c in obs["mis_cartas"]), key=jerarquia, reverse=True)


def estado(obs: dict) -> str:
    p = obs["pendiente"]
    fase = "J"
    if p and p["canto"] == "rival":
        fase = "E" if p["tipo"] == "envido" else "T"
    bazas = "".join({"yo": "G", "rival": "P", None: "="}[r] for r in obs["resultados"])
    rol = "m" if obs["soy_mano"] else "p"
    cartas = "".join(str(categoria(c)) for c in _ordenadas(obs))
    actual = obs["bazas"][-1]
    mesa = str(categoria(tuple(actual["rival"]))) if actual["rival"] is not None and actual["mia"] is None else "-"
    legales = obs["legales"]
    envido_vivo = fase == "E" or "envido" in legales
    envido = str(tramo_tantos(obs["mis_tantos"])) if envido_vivo else "-"
    if fase == "E":
        envido += "".join({"envido": "e", "real_envido": "r", "falta_envido": "f"}[c] for c in p["cadena"])
    falta = "-"
    if "falta_envido" in legales or (fase == "E" and "falta_envido" in p["cadena"]):
        resta = obs["a_puntos"] - max(obs["puntos_partido"]["yo"], obs["puntos_partido"]["rival"])
        falta = "0" if resta <= 5 else "1" if resta <= 10 else "2"
    quiero = {"yo": "y", "rival": "r", None: "n"}[obs["truco_quiero"]]
    truco = f"{obs['truco_nivel']}{quiero}" + (f">{p['nivel']}" if fase == "T" else "")
    return f"{fase}|{bazas}|{rol}|{cartas}|{mesa}|{envido}|{falta}|{truco}"


def describir_estado(clave: str) -> list[tuple[str, str]]:
    """La clave en palabras, para mostrarla en la interfaz."""
    fase, bazas, rol, cartas, mesa, envido, falta, truco = clave.split("|")
    out = [
        ("decisión", {"J": "me toca jugar", "E": "me cantaron envido", "T": "me cantaron truco"}[fase]),
        ("bazas", " ".join({"G": "gané", "P": "perdí", "=": "parda"}[b] for b in bazas) or "ninguna jugada"),
        ("rol", "mano" if rol == "m" else "pie"),
        ("mis cartas", " · ".join(CATEGORIAS[int(c)] for c in cartas) or "ninguna"),
    ]
    if mesa != "-":
        out.append(("en la mesa", f"{CATEGORIAS[int(mesa)]} del rival"))
    if envido != "-":
        cadena = {"e": "envido", "r": "real envido", "f": "falta envido"}
        texto = f"tantos {TRAMOS_TANTOS[int(envido[0])]}"
        if len(envido) > 1:
            texto += " · cantado: " + " + ".join(cadena[c] for c in envido[1:])
        out.append(("envido", texto))
    if falta != "-":
        out.append(("falta envido", ("hasta 5", "de 6 a 10", "más de 10")[int(falta)] + " puntos"))
    nivel, quien = truco[0], truco[1]
    t = {"1": "sin truco", "2": "truco", "3": "retruco", "4": "vale cuatro"}[nivel]
    t += {"y": " · puedo subir yo", "r": " · puede subir el rival", "n": ""}[quien]
    if ">" in truco:
        t += " · me cantaron " + {"2": "truco", "3": "retruco", "4": "vale cuatro"}[truco.split(">")[1]]
    out.append(("truco", t))
    return out


def abstracta(obs: dict, accion: str) -> str:
    if not accion.startswith("jugar:"):
        return accion
    cartas = _ordenadas(obs)
    _, n, palo = accion.split(":")
    i = cartas.index((int(n), palo))
    return LUGARES[len(cartas)][i]


def concreta(obs: dict, abst: str) -> str:
    if abst not in ("alta", "media", "baja"):
        return abst
    cartas = _ordenadas(obs)
    return accion_jugar(cartas[LUGARES[len(cartas)].index(abst)])


def acciones(obs: dict) -> list[str]:
    vistas, out = set(), []
    for a in obs["legales"]:
        x = abstracta(obs, a)
        if x not in vistas:
            vistas.add(x)
            out.append(x)
    return out


@dataclass
class TablaQ:
    """Q(s,a) y cuántas veces se actualizó cada par (N)."""

    q: dict[str, dict[str, float]] = field(default_factory=dict)
    n: dict[str, dict[str, int]] = field(default_factory=dict)

    def fila(self, obs: dict) -> dict[str, float] | None:
        """Los Q(s,a) que conoce para la situación (como la red, pero solo de lo ya visto)."""
        return self.q.get(estado(obs))

    def valor(self, s: str, a: str) -> float:
        return self.q.get(s, {}).get(a, 0.0)

    def visitas(self, s: str, a: str) -> int:
        return self.n.get(s, {}).get(a, 0)

    def mejor(self, s: str, opciones: list[str], rng: random.Random) -> str:
        fila = self.q.get(s, {})
        maximo = max(fila.get(a, 0.0) for a in opciones)
        empatadas = [a for a in opciones if fila.get(a, 0.0) == maximo]
        return empatadas[0] if len(empatadas) == 1 else rng.choice(empatadas)

    def maximo(self, s: str, opciones: list[str]) -> float:
        fila = self.q.get(s, {})
        return max(fila.get(a, 0.0) for a in opciones)

    def actualizar(self, s: str, a: str, objetivo: float, alfa: float) -> None:
        fila = self.q.setdefault(s, {})
        viejo = fila.get(a, 0.0)
        fila[a] = viejo + alfa * (objetivo - viejo)
        cuenta = self.n.setdefault(s, {})
        cuenta[a] = cuenta.get(a, 0) + 1

    @property
    def estados(self) -> int:
        return len(self.q)

    @property
    def pares(self) -> int:
        return sum(len(f) for f in self.q.values())

    def a_json(self) -> dict:
        return {s: {a: [round(v, 5), self.n[s][a]] for a, v in fila.items()} for s, fila in self.q.items()}

    @classmethod
    def de_json(cls, datos: dict) -> TablaQ:
        t = cls()
        for s, fila in datos.items():
            t.q[s] = {a: float(v[0]) for a, v in fila.items()}
            t.n[s] = {a: int(v[1]) for a, v in fila.items()}
        return t

    def copia(self) -> TablaQ:
        return TablaQ({s: dict(f) for s, f in self.q.items()}, {s: dict(f) for s, f in self.n.items()})


def politica_de(tabla: TablaQ):
    """Política greedy de una tabla. Si nunca vio la situación, juega como el heurístico."""

    def politica(obs: dict, rng: random.Random) -> str:
        s = estado(obs)
        opciones = acciones(obs)
        fila = tabla.q.get(s)
        if not fila or not any(a in fila for a in opciones):
            return heuristico(obs, rng)
        vistas = [a for a in opciones if a in fila]
        return concreta(obs, tabla.mejor(s, vistas, rng))

    return politica


@dataclass
class Config:
    algoritmo: str = "q_learning"
    rival: str = "propio"  # aleatorio | heuristico | propio (self-play)
    alfa: float = 0.1
    gamma: float = 1.0
    epsilon: float = 0.1


def tanteador_al_azar(rng: random.Random, a_puntos: int = 15) -> list[int]:
    """Cada mano de entrenamiento arranca con un tanteador distinto: así el falta envido
    vale lo que valdría en un partido de verdad, y no siempre 15."""
    return [rng.randrange(a_puntos), rng.randrange(a_puntos)]


def entrenar_mano(tabla: TablaQ, cfg: Config, rng: random.Random, rival_politica=None) -> int:
    """Juega una mano de entrenamiento y actualiza la tabla. Devuelve G del jugador 0.

    El rival es el propio agente (self-play), una política fija por nombre o
    `rival_politica` (cualquier política congelada, por ejemplo la foto de otro agente).
    """
    m = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=tanteador_al_azar(rng))
    aprenden = (0, 1) if cfg.rival == "propio" else (0,)
    rival = None if cfg.rival == "propio" else (rival_politica or POLITICAS[cfg.rival])
    pendiente: dict[int, tuple[str, str, int] | None] = {0: None, 1: None}  # (s, a, diferencia al decidir)
    trayectoria: dict[int, list[list]] = {0: [], 1: []}  # para Monte Carlo: [s, a, R]

    def diferencia(j: int) -> int:
        return m.puntos[j] - m.puntos[1 - j]

    while not m.terminada:
        j = m.actor()
        obs = m.observacion(j, con_eventos=False)
        if j not in aprenden:
            m.aplicar(j, rival(obs, rng))
            continue
        s = estado(obs)
        opciones = acciones(obs)
        a = rng.choice(opciones) if rng.random() < cfg.epsilon else tabla.mejor(s, opciones, rng)
        previo = pendiente[j]
        if previo is not None:
            ps, pa, d0 = previo
            r = diferencia(j) - d0
            if cfg.algoritmo == "sarsa":
                tabla.actualizar(ps, pa, r + cfg.gamma * tabla.valor(s, a), cfg.alfa)
            elif cfg.algoritmo == "q_learning":
                tabla.actualizar(ps, pa, r + cfg.gamma * tabla.maximo(s, opciones), cfg.alfa)
            else:
                trayectoria[j][-1][2] = r
        pendiente[j] = (s, a, diferencia(j))
        if cfg.algoritmo == "monte_carlo":
            trayectoria[j].append([s, a, 0])
        m.aplicar(j, concreta(obs, a))

    for j in aprenden:
        previo = pendiente[j]
        if previo is None:
            continue
        ps, pa, d0 = previo
        r = diferencia(j) - d0
        if cfg.algoritmo == "monte_carlo":
            trayectoria[j][-1][2] = r
            g = 0.0
            vistos: set[tuple[str, str]] = set()
            pasos = trayectoria[j]
            # primera visita: el retorno que cuenta es el de la primera vez que aparece (s, a)
            primera = {}
            for i, (s, a, _) in enumerate(pasos):
                primera.setdefault((s, a), i)
            for i in range(len(pasos) - 1, -1, -1):
                s, a, r_i = pasos[i]
                g = r_i + cfg.gamma * g
                if primera[(s, a)] == i and (s, a) not in vistos:
                    vistos.add((s, a))
                    tabla.actualizar(s, a, g, cfg.alfa)
        else:
            tabla.actualizar(ps, pa, r, cfg.alfa)  # estado terminal: Q = 0 después
    return diferencia(0)


def evaluar(politica, rival, n: int, semilla: int) -> dict:
    """La política (sin aprender) contra un rival fijo (nombre o política), en las mismas n manos siempre."""
    rng = random.Random(semilla)
    pols = (politica, POLITICAS[rival] if isinstance(rival, str) else rival)
    suma = suma2 = 0.0
    ganadas = 0
    for _ in range(n):
        m: Mano = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=tanteador_al_azar(rng))
        while not m.terminada:
            j = m.actor()
            m.aplicar(j, pols[j](m.observacion(j, con_eventos=False), rng))
        g = m.puntos[0] - m.puntos[1]
        suma += g
        suma2 += g * g
        ganadas += g > 0
    media = suma / n
    var = max(0.0, (suma2 - suma * suma / n) / (n - 1))
    return {"media": media, "margen": 1.96 * (var / n) ** 0.5, "ganadas": ganadas / n, "n": n}


def _promedio_ponderado(filas: list[tuple[dict[str, float], dict[str, int]]], accion: str) -> tuple[float | None, int]:
    suma = peso = 0
    for q, n in filas:
        if accion in q:
            w = n.get(accion, 0)
            suma += q[accion] * w
            peso += w
    return (suma / peso if peso else None), peso


def lo_aprendido(tabla: TablaQ) -> dict:
    """Resúmenes legibles de la tabla Q.

    - inicio: V(s) = max_a Q(s,a) al empezar la mano (nada cantado, ninguna baza jugada),
      por mejor carta y tramo de tantos; promedio ponderado por visitas.
    - envido: qué hace cuando le cantan un envido solo, por tramo de tantos.
    - truco: qué hace cuando le cantan truco en la primera baza, por su mejor carta.
    """
    inicio: dict[tuple[int, int], list[float]] = {}
    envido: dict[int, list] = {i: [] for i in range(5)}
    truco: dict[int, list] = {i: [] for i in range(5)}
    for s, q in tabla.q.items():
        fase, bazas, _rol, cartas, _mesa, env, _falta, tr = s.split("|")
        if not cartas or bazas:
            continue
        n = tabla.n[s]
        mejor = int(cartas[0])
        if fase == "J" and tr == "1n" and env != "-":
            visitas = sum(n.values())
            v = max(q.values())
            acc = inicio.setdefault((mejor, int(env[0])), [0.0, 0])
            acc[0] += v * visitas
            acc[1] += visitas
        elif fase == "E" and env[1:] == "e":
            envido[int(env[0])].append((q, n))
        elif fase == "T" and tr.endswith(">2"):
            truco[mejor].append((q, n))

    def tabla_decisiones(grupos: dict[int, list], opciones: list[str], etiquetas: tuple[str, ...]) -> list[dict]:
        filas = []
        for k, lista in grupos.items():
            valores = {a: _promedio_ponderado(lista, a) for a in opciones}
            vistos = {a: v for a, (v, w) in valores.items() if v is not None}
            filas.append(
                {
                    "grupo": etiquetas[k],
                    "valores": {a: {"q": v, "n": w} for a, (v, w) in valores.items()},
                    "elige": max(vistos, key=vistos.get) if vistos else None,
                }
            )
        return filas

    return {
        "inicio": {
            "filas": list(CATEGORIAS),
            "columnas": list(TRAMOS_TANTOS),
            "valores": [[(inicio[(c, t)][0] / inicio[(c, t)][1]) if (c, t) in inicio and inicio[(c, t)][1] else None for t in range(5)] for c in range(5)],
            "visitas": [[inicio[(c, t)][1] if (c, t) in inicio else 0 for t in range(5)] for c in range(5)],
        },
        "envido": tabla_decisiones(envido, ["quiero", "no_quiero", "envido", "real_envido", "falta_envido"], TRAMOS_TANTOS),
        "truco": tabla_decisiones(truco, ["quiero", "no_quiero", "retruco", "envido", "real_envido", "falta_envido"], CATEGORIAS),
    }


def consejo(tabla: TablaQ, obs: dict) -> dict:
    """Lo que el agente piensa de la situación de un jugador: Q(s,a) de cada acción posible."""
    s = estado(obs)
    opciones = []
    for a in acciones(obs):
        opciones.append({"accion": concreta(obs, a), "abstracta": a, "q": tabla.q.get(s, {}).get(a), "n": tabla.visitas(s, a)})
    vistas = [o for o in opciones if o["q"] is not None]
    elegida = max(vistas, key=lambda o: o["q"])["accion"] if vistas else None
    return {"estado": s, "descripcion": describir_estado(s), "opciones": opciones, "elige": elegida, "conocido": bool(vistas)}
