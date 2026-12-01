"""Entrenar la red: muchas mesas a la vez, una sola consulta a la red por turno.

Juego en paralelo
  Se juegan `paralelos` partidas al mismo tiempo. En cada vuelta, cada partida avanza
  hasta que le toca decidir a un jugador que aprende; todas esas observaciones van juntas
  a la red (un lote, una sola pasada en la GPU), cada una elige con ε-greedy y se sigue.

Objetivo (qué es un episodio y qué es la recompensa)
  puntos    el episodio es una mano y R es la diferencia de puntos, como el agente tabular.
            Cada mano arranca con un tanteador al azar.
  partido   el episodio es un partido entero (a 15 o a 30) y la recompensa es +1 si lo
            gana y −1 si lo pierde, solo al final; en el medio, 0. Recompensa rala y
            episodios largos: el crédito de una jugada de la mano 3 llega recién en la 20.
            Q(s,a) estima 2·P(ganar) − 1, y en algunas situaciones conviene arriesgar
            (o no) según cómo viene el tanteador.

  forma     (solo con objetivo partido) recompensa intermedia basada en un potencial
            (Ng, Harada y Russell, 1999): Φ(s) = (mis puntos − los del rival) / a_puntos y
            R' = R + Φ(s') − Φ(s), con Φ = 0 al terminar el partido. La suma de lo agregado
            se cancela en cada episodio, así que la política óptima es la misma; lo que cambia
            es que cada punto avisa enseguida si se va bien o mal, y aprende más rápido.
            La red aprende Q(s,a) − Φ(s); para mostrar valores se le vuelve a sumar Φ(s).

Algoritmos (con la red, Q(s,a; θ))
  monte_carlo   objetivo = G, el retorno del episodio (sin bootstrapping)
  q_learning    objetivo = R + γ · Q_obj(s', argmax_a' Q(s',a'))   (DQN con Double DQN)
                Q_obj es una copia de la red que se actualiza cada `sincronizar` pasos:
                así el objetivo no se mueve con cada paso de gradiente.

  Los dos guardan las transiciones en una memoria de repetición (replay) y aprenden con
  lotes al azar de ella; el error es Huber y el optimizador, Adam. Monte Carlo es el mismo
  paso con R = G, s' terminal.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

import numpy as np
import torch
from torch import nn

from . import agente as ag
from . import red as rd
from .motor import Mano, Partido, nueva_mano

ALGORITMOS = ("monte_carlo", "q_learning")
OBJETIVOS = ("puntos", "partido")


def dispositivo() -> dict:
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        return {"tipo": "cuda", "nombre": torch.cuda.get_device_name(0), "memoria_gb": round(props.total_memory / 2**30, 1)}
    return {"tipo": "cpu", "nombre": f"CPU · {torch.get_num_threads()} hilos", "memoria_gb": None}


@dataclass
class ConfigRed:
    algoritmo: str = "q_learning"
    objetivo: str = "puntos"
    a_puntos: int = 15
    forma: bool = True
    rival: str = "propio"
    capas: tuple[int, ...] = (256, 256)
    lr: float = 5e-4
    gamma: float = 1.0
    epsilon_inicial: float = 0.3
    epsilon_final: float = 0.05
    paralelos: int = 128
    lote: int = 512
    memoria: int = 200_000
    pasos_por_vuelta: int = 1
    sincronizar: int = 500
    calentamiento: int = 2_000  # transiciones guardadas antes del primer paso de gradiente


def _modelo(capas: tuple[int, ...]) -> nn.Sequential:
    dims = (rd.N_RASGOS, *capas)
    partes: list[nn.Module] = []
    for a, b in zip(dims, dims[1:], strict=False):
        partes += [nn.Linear(a, b), nn.ReLU()]
    partes.append(nn.Linear(dims[-1], rd.N_ACCIONES))
    return nn.Sequential(*partes)


class Memoria:
    """Memoria de repetición circular: (s, a, R, s', acciones permitidas en s', terminal)."""

    def __init__(self, capacidad: int):
        self.cap = capacidad
        self.x = np.zeros((capacidad, rd.N_RASGOS), dtype=np.float32)
        self.a = np.zeros(capacidad, dtype=np.int64)
        self.r = np.zeros(capacidad, dtype=np.float32)
        self.x2 = np.zeros((capacidad, rd.N_RASGOS), dtype=np.float32)
        self.m2 = np.zeros((capacidad, rd.N_ACCIONES), dtype=bool)
        self.fin = np.zeros(capacidad, dtype=np.float32)
        self.i = 0
        self.n = 0

    def guardar(self, x, a, r, x2=None, m2=None, fin=True) -> None:
        i = self.i
        self.x[i], self.a[i], self.r[i], self.fin[i] = x, a, r, float(fin)
        if fin:
            self.x2[i] = 0
            self.m2[i] = False
        else:
            self.x2[i], self.m2[i] = x2, m2
        self.i = (i + 1) % self.cap
        self.n = min(self.n + 1, self.cap)

    def muestra(self, k: int, rng: np.random.Generator):
        idx = rng.integers(0, self.n, size=k)
        return self.x[idx], self.a[idx], self.r[idx], self.x2[idx], self.m2[idx], self.fin[idx]


@dataclass
class _Mesa:
    """Una de las partidas en paralelo, con lo pendiente de cada jugador que aprende."""

    mano: Mano | None = None
    partido: Partido | None = None
    previo: dict = field(default_factory=dict)  # j -> (x, a, diferencia al decidir)
    camino: dict = field(default_factory=dict)  # j -> [[x, a, r], ...] (Monte Carlo)


class Entrenador:
    def __init__(self, cfg: ConfigRed, semilla: int | None = None, rival_politica=None):
        if cfg.algoritmo not in ALGORITMOS:
            raise ValueError(f"Algoritmo desconocido: {cfg.algoritmo}")
        if cfg.objetivo not in OBJETIVOS:
            raise ValueError(f"Objetivo desconocido: {cfg.objetivo}")
        self.cfg = cfg
        self.rng = random.Random(semilla)
        self.np_rng = np.random.default_rng(semilla)
        if semilla is not None:
            torch.manual_seed(semilla)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.red = _modelo(cfg.capas).to(self.device)
        self.objetivo_red = _modelo(cfg.capas).to(self.device)
        self.objetivo_red.load_state_dict(self.red.state_dict())
        self.opt = torch.optim.Adam(self.red.parameters(), lr=cfg.lr)
        self.memoria = Memoria(cfg.memoria)
        self.aprenden = (0, 1) if cfg.rival == "propio" else (0,)
        self.rival = None if cfg.rival == "propio" else rival_politica
        if self.rival is None and cfg.rival != "propio":
            from .rivales import POLITICAS

            self.rival = POLITICAS[cfg.rival]
        self.mesas = [self._nueva_mesa() for _ in range(cfg.paralelos)]
        self.pasos = 0
        self.episodios = 0  # manos (objetivo puntos) o partidos (objetivo partido)
        self.manos = 0
        self.decisiones = 0
        self.epsilon = cfg.epsilon_inicial
        self.perdidas: list[float] = []
        self.t_red = 0.0  # segundos en pasos de gradiente (lo demás es jugar)

    # --- Partidas -------------------------------------------------------------------

    def _nueva_mesa(self) -> _Mesa:
        mesa = _Mesa()
        if self.cfg.objetivo == "partido":
            mesa.partido = Partido(a_puntos=self.cfg.a_puntos, semilla=self.rng.randrange(2**31))
            mesa.partido.numero = self.rng.randrange(2)
            mesa.mano = mesa.partido.repartir()
        else:
            mesa.mano = nueva_mano(
                self.rng, mano=self.rng.randrange(2), puntos_partido=ag.tanteador_al_azar(self.rng, self.cfg.a_puntos), a_puntos=self.cfg.a_puntos
            )
        return mesa

    def _diferencia(self, mesa: _Mesa, j: int) -> float:
        """Lo que se compara entre dos decisiones: los puntos de la mano (objetivo puntos) o,
        con forma, el potencial Φ = diferencia en el partido / a_puntos."""
        m = mesa.mano
        if self.cfg.objetivo == "puntos":
            return m.puntos[j] - m.puntos[1 - j]
        if not self.cfg.forma:
            return 0.0
        yo = m.puntos_partido[j] + m.puntos[j]
        rival = m.puntos_partido[1 - j] + m.puntos[1 - j]
        return (yo - rival) / self.cfg.a_puntos

    def _cerrar_episodio(self, mesa: _Mesa, finales: dict[int, float]) -> None:
        """Último paso de cada jugador (terminal) y, para Monte Carlo, los retornos."""
        for j in self.aprenden:
            previo = mesa.previo.pop(j, None)
            if previo is None:
                continue
            x, a, d0 = previo
            # partido: R = ±1 y Φ(final) = 0, así que lo agregado es −Φ(s)
            r = finales[j] - d0 if self.cfg.objetivo == "partido" else self._diferencia(mesa, j) - d0
            if self.cfg.algoritmo == "q_learning":
                self.memoria.guardar(x, a, r)
            else:
                camino = mesa.camino.pop(j, [])
                camino.append([x, a, r])
                g = 0.0
                for x_i, a_i, r_i in reversed(camino):
                    g = r_i + self.cfg.gamma * g
                    self.memoria.guardar(x_i, a_i, g)
        mesa.camino.clear()
        self.episodios += 1

    def _avanzar(self, mesa: _Mesa) -> tuple[int, dict]:
        """Avanza la partida hasta que decide un jugador que aprende. Devuelve (j, observación)."""
        while True:
            m = mesa.mano
            if m.terminada:
                self.manos += 1
                if self.cfg.objetivo == "partido":
                    p = mesa.partido
                    p.cerrar_mano()
                    if p.terminado:
                        self._cerrar_episodio(mesa, {j: (1.0 if p.ganador == j else -1.0) for j in (0, 1)})
                        nueva = self._nueva_mesa()
                        mesa.partido, mesa.mano = nueva.partido, nueva.mano
                    else:
                        mesa.mano = p.repartir()
                else:
                    self._cerrar_episodio(mesa, {})
                    mesa.mano = self._nueva_mesa().mano
                continue
            j = m.actor()
            obs = m.observacion(j, con_eventos=False)
            if j in self.aprenden:
                return j, obs
            m.aplicar(j, self.rival(obs, self.rng))

    @torch.no_grad()
    def _q(self, x: np.ndarray) -> np.ndarray:
        return self.red(torch.from_numpy(x).to(self.device)).cpu().numpy()

    def vuelta(self) -> None:
        """Una decisión en cada partida en paralelo, y los pasos de aprendizaje que tocan."""
        pedidos = [(mesa, *self._avanzar(mesa)) for mesa in self.mesas]
        x, mk = rd.codificar_lote([obs for _, _, obs in pedidos])
        q = self._q(x)
        q[~mk] = -np.inf
        for i, (mesa, j, obs) in enumerate(pedidos):
            if self.rng.random() < self.epsilon:
                a = self.rng.choice(np.flatnonzero(mk[i]).tolist())
            else:
                a = int(q[i].argmax())
            d = self._diferencia(mesa, j)
            previo = mesa.previo.get(j)
            if previo is not None:
                px, pa, d0 = previo
                r = d - d0  # puntos: lo que sumó; partido: Φ(s') − Φ(s) (0 sin forma)
                if self.cfg.algoritmo == "q_learning":
                    self.memoria.guardar(px, pa, r, x[i], mk[i], fin=False)
                else:
                    mesa.camino.setdefault(j, []).append([px, pa, r])
            mesa.previo[j] = (x[i].copy(), a, d)
            mesa.mano.aplicar(j, ag.concreta(obs, rd.ACCIONES[a]))
        self.decisiones += len(pedidos)
        if self.memoria.n >= max(self.cfg.lote, self.cfg.calentamiento):
            t0 = time.perf_counter()
            for _ in range(self.cfg.pasos_por_vuelta):
                self.perdidas.append(self.paso())  # float() espera a la GPU: el tiempo es real
            self.t_red += time.perf_counter() - t0

    def paso(self) -> float:
        x, a, r, x2, m2, fin = self.memoria.muestra(self.cfg.lote, self.np_rng)
        dev = self.device
        x, a, r = torch.from_numpy(x).to(dev), torch.from_numpy(a).to(dev), torch.from_numpy(r).to(dev)
        x2, m2, fin = torch.from_numpy(x2).to(dev), torch.from_numpy(m2).to(dev), torch.from_numpy(fin).to(dev)
        q = self.red(x).gather(1, a[:, None]).squeeze(1)
        with torch.no_grad():
            # Double DQN: la red elige a', la copia la evalúa
            q_online = self.red(x2).masked_fill(~m2, -1e9)
            a2 = q_online.argmax(dim=1, keepdim=True)
            q2 = self.objetivo_red(x2).gather(1, a2).squeeze(1)
            objetivo = r + self.cfg.gamma * (1 - fin) * q2
        perdida = nn.functional.smooth_l1_loss(q, objetivo)
        self.opt.zero_grad(set_to_none=True)
        perdida.backward()
        nn.utils.clip_grad_norm_(self.red.parameters(), 10.0)
        self.opt.step()
        self.pasos += 1
        if self.pasos % self.cfg.sincronizar == 0:
            self.objetivo_red.load_state_dict(self.red.state_dict())
        return float(perdida.detach())

    def entrenar(self, episodios: int, total: int) -> dict:
        """Juega hasta completar `episodios` episodios más. `total` es la meta de todo el
        entrenamiento (para bajar ε: de ε inicial a ε final en el primer 60 %)."""
        self.perdidas = []
        meta = self.episodios + episodios
        t0, red0 = time.perf_counter(), self.t_red
        while self.episodios < meta:
            avance = min(1.0, self.episodios / max(1, 0.6 * total))
            self.epsilon = self.cfg.epsilon_inicial + (self.cfg.epsilon_final - self.cfg.epsilon_inicial) * avance
            self.vuelta()
        t_red = self.t_red - red0
        return {
            "perdida": float(np.mean(self.perdidas)) if self.perdidas else None,
            "epsilon": self.epsilon,
            "segundos_juego": time.perf_counter() - t0 - t_red,
            "segundos_red": t_red,
        }

    def red_numpy(self) -> rd.RedQ:
        capas = [m for m in self.red if isinstance(m, nn.Linear)]
        return rd.RedQ([(c.weight.detach().cpu().numpy().copy(), c.bias.detach().cpu().numpy().copy()) for c in capas])

    def memoria_gpu_mb(self) -> float | None:
        if self.device.type != "cuda":
            return None
        return round(torch.cuda.max_memory_allocated() / 2**20, 1)
