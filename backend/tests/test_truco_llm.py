"""El LLM como jugador (con un Ollama de mentira) y el torneo con Elo y Bradley-Terry."""

import asyncio
import json
import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.truco import llm as lm
from app.truco import torneo as tor
from app.truco.motor import nueva_mano


class OllamaFalso:
    """Responde como Ollama: elige una acción del enum del esquema (o falla, si se le pide)."""

    def __init__(self, fallar=False):
        self.fallar = fallar
        self.pedidos = []

    async def chat(self, model, messages, think, format, options):
        self.pedidos.append({"model": model, "messages": messages, "format": format})
        if self.fallar:
            raise RuntimeError("modelo no encontrado")
        opciones = format["properties"]["accion"]["enum"]
        rng = random.Random(options["seed"])
        contenido = json.dumps({"razon": "Tengo buenas cartas.", "accion": rng.choice(opciones)})
        return SimpleNamespace(message=SimpleNamespace(content=contenido), eval_count=12)


cliente = TestClient(app)


def test_el_llm_elige_entre_las_permitidas_y_explica():
    falso = OllamaFalso()
    jugador = lm.JugadorLLM(falso, "qwen3:8b")
    rng = random.Random(1)
    m = nueva_mano(rng, mano=0)
    while not m.terminada:
        j = m.actor()
        obs = m.observacion(j, con_eventos=False)
        accion, razon = asyncio.run(jugador.decidir(obs, rng))
        assert accion in obs["legales"]
        m.aplicar(j, accion)
    pedido = falso.pedidos[0]
    assert pedido["format"]["required"] == ["razon", "accion"]
    texto = pedido["messages"][1]["content"]
    assert "Tus cartas" in texto and "Acciones permitidas" in texto
    assert jugador.estadisticas()["decisiones"] >= 1 and jugador.respaldos == 0


def test_si_el_llm_falla_juega_el_heuristico():
    jugador = lm.JugadorLLM(OllamaFalso(fallar=True), "no-existe")
    rng = random.Random(2)
    m = nueva_mano(rng, mano=0)
    obs = m.observacion(0, con_eventos=False)
    accion, razon = asyncio.run(jugador.decidir(obs, rng))
    assert accion in obs["legales"] and "respaldo" in razon and jugador.respaldos == 1


def test_nombres_de_llm():
    assert lm.parsear_llm("llm:qwen3:8b") == ("qwen3:8b", False)
    assert lm.parsear_llm("llm:qwen3:4b-q4_K_M~p") == ("qwen3:4b-q4_K_M", True)
    with pytest.raises(ValueError):
        lm.parsear_llm("llm:")


def test_bradley_terry_ordena_y_elo_se_conserva():
    t = tor.Tabla(nombres=["fuerte", "medio", "flojo"])
    rng = random.Random(3)
    fuerza = {0: 0.8, 1: 0.5, 2: 0.2}
    for _ in range(600):
        i, j = rng.sample(range(3), 2)
        p = fuerza[i] / (fuerza[i] + fuerza[j])
        t.registrar(i, j, 1 if rng.random() < p else -1)
    r = t.resumen()
    assert [x["nombre"] for x in r["ranking"]] == ["fuerte", "medio", "flojo"]
    assert sum(t.elo) == pytest.approx(4500)  # Elo es de suma cero
    assert r["puntos"][0][2]["media"] > 0 and r["puntos"][2][0]["media"] < 0


def test_torneo_de_politicas_fijas_por_http():
    with cliente.stream("POST", "/api/truco/torneo", json={"participantes": ["heuristico", "aleatorio", "heuristico~e0.3"], "repartos": 60}) as s:
        ev = [json.loads(l[6:]) for l in s.iter_lines() if l.startswith("data: ")]
    assert ev[0]["type"] == "inicio" and ev[0]["manos"] == 3 * 60 * 2
    fin = ev[-1]
    assert fin["type"] == "fin" and fin["resumen"]["manos"] == 360
    assert fin["resumen"]["ranking"][0]["nombre"] == "heuristico"
    assert fin["resumen"]["ranking"][-1]["nombre"] == "aleatorio"


def test_torneo_y_mesa_con_llm(monkeypatch):
    monkeypatch.setattr(app.state, "ollama", OllamaFalso(), raising=False)
    assert cliente.post("/api/truco/torneo", json={"participantes": ["llm:a", "llm:b"], "repartos": 5}).status_code == 422
    assert cliente.post("/api/truco/torneo", json={"participantes": ["llm:a", "heuristico"], "repartos": 500}).status_code == 422
    with cliente.stream("POST", "/api/truco/torneo", json={"participantes": ["llm:qwen3:8b", "heuristico"], "repartos": 5}) as s:
        ev = [json.loads(l[6:]) for l in s.iter_lines() if l.startswith("data: ")]
    assert ev[-1]["type"] == "fin" and ev[-1]["llm"]["decisiones"] > 0
    estado = cliente.post("/api/truco/partidos", json={"rival": "llm:qwen3:8b", "semilla": 4}).json()
    for _ in range(40):
        mano = estado["mano"]
        if mano["terminada"]:
            break
        estado = cliente.post(f"/api/truco/partidos/{estado['id']}/accion", json={"accion": mano["legales"][0]}).json()
    assert estado["llm"]["modelo"] == "qwen3:8b"
    assert all("razon" in r for r in estado["razones_rival"])
    assert cliente.post("/api/truco/montecarlo", json={"yo": "llm:qwen3:8b"}).status_code == 422
