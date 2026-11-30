"""La mesa y Monte Carlo por HTTP. Sin base de datos: se juega igual y se avisa."""

import json
import random

from fastapi.testclient import TestClient

from app.main import app
from app.truco.montecarlo import Estimacion, simular
from app.truco.rivales import aleatorio, heuristico

cliente = TestClient(app)


def test_partido_completo_contra_el_heuristico():
    r = cliente.post("/api/truco/partidos", json={"rival": "heuristico", "semilla": 3})
    assert r.status_code == 200
    estado = r.json()
    rng = random.Random(0)
    for _ in range(400):
        if estado["terminado"]:
            break
        mano = estado["mano"]
        if mano["terminada"]:
            estado = cliente.post(f"/api/truco/partidos/{estado['id']}/repartir").json()
            continue
        assert mano["turno"] == "yo" and mano["legales"]
        assert mano["cartas_rival"] is None
        accion = rng.choice(mano["legales"])
        estado = cliente.post(f"/api/truco/partidos/{estado['id']}/accion", json={"accion": accion}).json()
    assert estado["terminado"] and max(estado["puntos"].values()) >= 15


def test_accion_invalida_y_partido_inexistente():
    estado = cliente.post("/api/truco/partidos", json={"rival": "aleatorio", "semilla": 1}).json()
    r = cliente.post(f"/api/truco/partidos/{estado['id']}/accion", json={"accion": "vale_cuatro"})
    assert r.status_code == 422
    assert cliente.get("/api/truco/partidos/99999").status_code == 404
    assert cliente.post("/api/truco/partidos", json={"rival": "nadie"}).status_code == 422


def test_montecarlo_converge_y_el_heuristico_le_gana_al_azar():
    est = Estimacion()
    simular(est, heuristico, aleatorio, 4000, random.Random(1))
    r = est.resumen()
    assert r["episodios"] == 4000
    assert r["total"]["media"] - r["total"]["margen"] > 0  # gana con un 95 % de confianza
    assert sum(a["n"] for a in r["tantos"]["mano"]) + sum(a["n"] for a in r["tantos"]["pie"]) == 4000


def test_montecarlo_por_sse():
    with cliente.stream("POST", "/api/truco/montecarlo", json={"yo": "heuristico", "rival": "heuristico", "episodios": 500}) as r:
        eventos = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]
    assert eventos[0]["type"] == "inicio" and eventos[-1]["type"] == "fin"
    assert eventos[-1]["resumen"]["episodios"] == 500
    curva = eventos[-1]["resumen"]["curva"]
    assert [p["n"] for p in curva] == sorted(p["n"] for p in curva) and curva[-1]["n"] == 500


def test_agente_aprende_y_le_gana_al_heuristico():
    from app.truco import agente as ag

    tabla = ag.TablaQ()
    cfg = ag.Config(algoritmo="q_learning", rival="heuristico", alfa=0.1, epsilon=0.1)
    rng = random.Random(1)
    for _ in range(15000):
        ag.entrenar_mano(tabla, cfg, rng)
    ev = ag.evaluar(ag.politica_de(tabla), "heuristico", 2000, 5)
    assert ev["media"] - ev["margen"] > 0  # explota al heurístico
    resumen = ag.lo_aprendido(tabla)
    assert len(resumen["envido"]) == 5 and len(resumen["inicio"]["valores"]) == 5
    assert ag.TablaQ.de_json(tabla.a_json()).pares == tabla.pares


def test_los_tres_algoritmos_y_las_acciones_abstractas():
    from app.truco import agente as ag
    from app.truco.motor import Mano

    m = Mano(iniciales=[[(1, "espada"), (4, "copa"), (3, "oro")], [(7, "oro"), (5, "basto"), (6, "copa")]], mano=0)
    obs = m.observacion(0, con_eventos=False)
    assert set(ag.acciones(obs)[:3]) == {"alta", "media", "baja"}
    assert ag.concreta(obs, "alta") == "jugar:1:espada" and ag.concreta(obs, "baja") == "jugar:4:copa"
    assert ag.estado(obs).startswith("J||m|430|-|")
    for alg in ag.ALGORITMOS:
        tabla = ag.TablaQ()
        rng = random.Random(2)
        for _ in range(300):
            ag.entrenar_mano(tabla, ag.Config(algoritmo=alg, rival="propio"), rng)
        assert tabla.estados > 50


def test_entrenar_por_sse_sin_base():
    with cliente.stream("POST", "/api/truco/entrenar", json={"algoritmo": "sarsa", "rival": "aleatorio", "episodios": 1000}) as r:
        eventos = [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]
    tipos = [e["type"] for e in eventos]
    assert tipos[0] == "inicio" and "progreso" in tipos and tipos[-1] in ("fin", "aviso")
    puntos = [e["punto"] for e in eventos if e["type"] == "progreso"]
    assert puntos[-1]["n"] == 1000 and puntos[-1]["estados"] > 0
