"""Políticas estocásticas, faroles, explotabilidad y evaluación off-policy."""

import json
import random

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.truco import agente as ag
from app.truco import faroles as fa
from app.truco import offpolicy as op
from app.truco import politicas as pl
from app.truco.motor import nueva_mano

cliente = TestClient(app)


@pytest.fixture(scope="module")
def tabla():
    t = ag.TablaQ()
    rng = random.Random(1)
    for _ in range(4000):
        ag.entrenar_mano(t, ag.Config(algoritmo="q_learning", rival="heuristico"), rng)
    return t


def observaciones(n=200, semilla=3):
    rng = random.Random(semilla)
    for _ in range(n):
        m = nueva_mano(rng, mano=rng.randrange(2))
        yield m.observacion(m.actor(), con_eventos=False)


@pytest.mark.parametrize("nombre", ["aleatorio", "heuristico", "heuristico~e0.3", "agente:1", "agente:1~t0.5", "agente:1~t2~", "agente:1~e0.2"])
def test_las_distribuciones_suman_uno_y_solo_tienen_acciones_permitidas(nombre, tabla):
    if nombre.endswith("~"):
        with pytest.raises(ValueError):
            pl.parsear(nombre)
        return
    pol = pl.construir(nombre, tabla if "agente" in nombre else None)
    for obs in observaciones():
        dist = pol.distribucion(obs)
        assert abs(sum(p for _, p in dist) - 1) < 1e-9
        assert all(a in obs["legales"] and p >= 0 for a, p in dist)


def test_nombres_invalidos():
    for malo in ("heuristico~t0.5", "agente:x", "heuristico~e2", "otro"):
        with pytest.raises(ValueError):
            pl.parsear(malo)


def test_temperatura_baja_es_casi_greedy_y_alta_casi_uniforme(tabla):
    greedy, frio, caliente = (pl.construir(n, tabla) for n in ("agente:1", "agente:1~t0.01", "agente:1~t20"))
    coinciden = dispersas = total = 0
    for obs in observaciones(300):
        g = dict(greedy.distribucion(obs))
        f = dict(frio.distribucion(obs))
        c = dict(caliente.distribucion(obs))
        if len(c) > 1:
            total += 1
            coinciden += max(f, key=f.get) in g
            dispersas += max(c.values()) < 0.6
    assert coinciden / total > 0.95 and dispersas / total > 0.9


def test_el_heuristico_no_tira_faroles_de_envido_y_mezclado_si():
    heur = pl.construir("heuristico")
    r = fa.perfil(heur, heur, 1500, random.Random(4))
    assert r["faroles"]["envido"]["faroles"] == 0
    abrir = r["mapas"]["abrir_envido"]["mano"]
    assert abrir[0]["p"] == 0 and abrir[4]["p"] == 1  # canta con 30–33, nunca con ≤ 7
    r2 = fa.perfil(pl.construir("heuristico~e0.3"), heur, 1500, random.Random(4))
    assert r2["faroles"]["envido"]["faroles"] > 0


def test_off_policy_con_b_igual_a_pi_es_monte_carlo_comun(tabla):
    pi = pl.construir("agente:1~t1", tabla)
    rival = pl.construir("heuristico")
    acc = op.Acumulado()
    rng = random.Random(8)
    for _ in range(800):
        g, rho = op.episodio(pi, pi, rival, rng)
        assert abs(rho - 1) < 1e-9
        acc.agregar(g, rho)
    p = acc.punto()
    assert p["ordinario"] == pytest.approx(p["comportamiento"]) == pytest.approx(p["ponderado"])


def test_off_policy_estima_la_politica_greedy(tabla):
    pi, b, rival = pl.construir("agente:1", tabla), pl.construir("agente:1~t1", tabla), pl.construir("heuristico")
    acc = op.Acumulado()
    rng = random.Random(9)
    for _ in range(6000):
        acc.agregar(*op.episodio(b, pi, rival, rng))
    p = acc.punto()
    ref = op.on_policy(pi, rival, 6000, random.Random(10))
    assert 0 < p["con_peso"] < 1 and p["muestra_efectiva"] < 6000
    assert abs(p["ponderado"] - ref["media"]) < 0.35


def test_faroles_explotar_y_offpolicy_por_http():
    r = cliente.post("/api/truco/faroles", json={"politica": "heuristico~e0.2", "manos": 500})
    assert r.status_code == 200 and set(r.json()["mapas"]) == {"abrir_envido", "responder_envido", "cantar_truco", "responder_truco"}
    assert cliente.post("/api/truco/faroles", json={"politica": "heuristico~t1"}).status_code == 422
    with cliente.stream("POST", "/api/truco/explotar", json={"objetivo": "heuristico", "episodios": 1000}) as s:
        ev = [json.loads(l[6:]) for l in s.iter_lines() if l.startswith("data: ")]
    assert ev[-1]["type"] == "fin" and ev[-2]["punto"]["n"] == 1000
    with cliente.stream(
        "POST", "/api/truco/offpolicy",
        json={"objetivo": "heuristico", "comportamiento": "heuristico~e0.3", "episodios": 600, "referencia": 600},
    ) as s:
        ev = [json.loads(l[6:]) for l in s.iter_lines() if l.startswith("data: ")]
    tipos = [e["type"] for e in ev]
    assert tipos[:2] == ["inicio", "referencia"] and tipos[-1] == "fin"
    assert ev[-2]["punto"]["n"] == 600
