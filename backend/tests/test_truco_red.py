"""La red neuronal: rasgos, la red en numpy, el entrenamiento con torch y la API."""

import json
import random

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.truco import agente as ag
from app.truco import politicas as pl
from app.truco import red as rd
from app.truco.motor import nueva_mano

torch = pytest.importorskip("torch")
from app.truco import entrenar_red as er  # noqa: E402

cliente = TestClient(app)


def _observaciones(n: int, semilla: int = 3):
    """Observaciones reales de manos jugadas al azar, de los dos jugadores."""
    rng = random.Random(semilla)
    out = []
    while len(out) < n:
        m = nueva_mano(rng, mano=rng.randrange(2), puntos_partido=ag.tanteador_al_azar(rng, 30), a_puntos=30)
        while not m.terminada:
            j = m.actor()
            obs = m.observacion(j, con_eventos=False)
            out.append(obs)
            m.aplicar(j, rng.choice(obs["legales"]))
    return out


def _red_al_azar(semilla: int = 0) -> rd.RedQ:
    g = np.random.default_rng(semilla)
    dims = (rd.N_RASGOS, 32, 32, rd.N_ACCIONES)
    return rd.RedQ([(g.normal(0, 0.3, (b, a)), g.normal(0, 0.1, b)) for a, b in zip(dims, dims[1:], strict=False)])


def test_rasgos_y_mascara():
    obs = _observaciones(400)
    x, m = rd.codificar_lote(obs)
    assert x.shape == (len(obs), rd.N_RASGOS)
    assert x.min() >= 0 and x.max() <= 1.0001
    for i, o in enumerate(obs):
        assert {rd.ACCIONES[k] for k in np.flatnonzero(m[i])} == set(ag.acciones(o))
        # tres lugares de cartas, cada uno con exactamente un 1
        assert x[i, :45].reshape(3, 15).sum(axis=1).tolist() == [1, 1, 1]


def test_el_tanteador_entra_como_puntos_que_faltan():
    """A 15 con 10 a 12 se ve igual que a 30 con 25 a 27."""
    rng = random.Random(1)
    m15 = nueva_mano(rng, mano=0, puntos_partido=[10, 12], a_puntos=15)
    m30 = nueva_mano(random.Random(1), mano=0, puntos_partido=[25, 27], a_puntos=30)
    x15, x30 = rd.codificar(m15.observacion(0)), rd.codificar(m30.observacion(0))
    assert np.allclose(x15[:-1], x30[:-1])  # solo cambia "a cuánto"


def test_red_numpy_juega_y_se_guarda():
    red = _red_al_azar()
    otra = rd.RedQ.de_bytes(red.a_bytes())
    obs = _observaciones(50)
    for o in obs:
        fila = red.fila(o)
        assert set(fila) == set(ag.acciones(o))
        assert fila == otra.fila(o)
    ev = ag.evaluar(rd.politica_red(red), "aleatorio", 200, 5)
    assert ev["n"] == 200
    # las políticas con temperatura y azar funcionan igual que con una tabla
    for nombre in ("agente:1", "agente:1~t0.5", "agente:1~e0.2"):
        p = pl.construir(nombre, red)
        for o in obs[:20]:
            dist = p.distribucion(o)
            assert abs(sum(q for _, q in dist) - 1) < 1e-9
            assert all(a in o["legales"] for a, _ in dist)


@pytest.mark.parametrize(("algoritmo", "objetivo", "rival"), [("q_learning", "puntos", "heuristico"), ("monte_carlo", "partido", "propio")])
def test_entrenador(algoritmo, objetivo, rival):
    cfg = er.ConfigRed(algoritmo=algoritmo, objetivo=objetivo, rival=rival, capas=(32, 32), paralelos=16, lote=64, memoria=5000, calentamiento=100)
    ent = er.Entrenador(cfg, semilla=2)
    info = ent.entrenar(30 if objetivo == "partido" else 600, 1000)
    assert ent.episodios >= (30 if objetivo == "partido" else 600)
    assert ent.memoria.n > 0 and ent.pasos > 0 and info["perdida"] is not None
    r = ent.memoria.r[: ent.memoria.n]
    if objetivo == "partido":
        # Monte Carlo con γ = 1 y recompensa ±1 al final; con forma, G = ±1 − Φ(s): entre −2 y 2
        assert np.all(np.abs(r) <= 2)
    red = ent.red_numpy()
    assert red.parametros == sum(p.numel() for p in ent.red.parameters())
    # la red en numpy da lo mismo que la de torch
    x, _ = rd.codificar_lote(_observaciones(20))
    with torch.no_grad():
        esperado = ent.red.cpu()(torch.from_numpy(x)).numpy()
    assert np.allclose(red.q(x), esperado, atol=1e-5)


def test_sin_forma_los_retornos_son_mas_o_menos_uno():
    cfg = er.ConfigRed(algoritmo="monte_carlo", objetivo="partido", forma=False, capas=(16,), paralelos=8, lote=32, memoria=5000, calentamiento=100)
    ent = er.Entrenador(cfg, semilla=3)
    ent.entrenar(10, 100)
    assert set(np.unique(ent.memoria.r[: ent.memoria.n]).tolist()) <= {-1.0, 1.0}


def test_la_forma_no_cambia_que_elige():
    """Φ(s) se suma igual a todas las acciones: la elección es la misma con o sin corregir."""
    red = _red_al_azar(2)
    con = rd.RedQ(red.pesos, {"objetivo": "partido", "forma": True})
    x, mk = rd.codificar_lote(_observaciones(200))
    a = np.where(mk, red.q(x), -np.inf).argmax(1)
    b = np.where(mk, con.valores(x), -np.inf).argmax(1)
    assert (a == b).all() and not np.allclose(red.q(x), con.valores(x))


def test_aprende_a_ganarle_al_aleatorio():
    cfg = er.ConfigRed(algoritmo="q_learning", rival="aleatorio", capas=(64, 64), paralelos=64)
    ent = er.Entrenador(cfg, semilla=4)
    ent.entrenar(6000, 6000)
    ev = ag.evaluar(rd.politica_red(ent.red_numpy()), "aleatorio", 1000, 777)
    assert ev["media"] > 0.8


def test_lo_aprendido_y_tanteador():
    red = _red_al_azar(1)
    a = rd.lo_aprendido(red, muestras=400)
    assert len(a["inicio"]["valores"]) == 5 and len(a["envido"]) == 5 and len(a["truco"]) == 5
    t = rd.tanteador(red, a_puntos=15, repartos=2)
    assert len(t["valor"]) == 15 and len(t["valor"][0]) == 15
    assert all(np.isfinite(v) for fila in t["valor"] for v in fila)
    assert all(0 <= v <= 1 for fila in t["abre"] for v in fila)
    assert set(t["falta"]) == {"23", "27", "31"}
    p = rd.evaluar_partidos(rd.politica_red(red), "aleatorio", 10, 15, 1)
    assert 0 <= p["ganados"] <= 1 and p["manos_por_partido"] >= 1


def test_api_red():
    d = cliente.get("/api/truco/red/dispositivo").json()
    assert d["tipo"] in ("cpu", "cuda")
    r = cliente.post("/api/truco/red/entrenar", json={"objetivo": "otro"})
    assert r.status_code == 422
    r = cliente.post("/api/truco/red/entrenar", json={"rival": "llm:qwen3:8b"})
    assert r.status_code == 422
    with cliente.stream(
        "POST", "/api/truco/red/entrenar", json={"algoritmo": "monte_carlo", "rival": "aleatorio", "episodios": 500, "capas": "chica"}
    ) as r:
        eventos = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]
    tipos = [e["type"] for e in eventos]
    assert tipos[0] == "inicio" and eventos[0]["parametros"] > 1000
    puntos = [e["punto"] for e in eventos if e["type"] == "progreso"]
    assert puntos[-1]["n"] == 500 and puntos[-1]["decisiones"] > 500
    assert tipos[-1] in ("fin", "aviso")
