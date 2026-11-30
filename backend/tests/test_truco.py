import random

import pytest

from app.truco.cartas import MAZO, envido, jerarquia
from app.truco.motor import Mano, Partido, accion_jugar, decidir_bazas
from app.truco.rivales import POLITICAS

E, B, O, C = "espada", "basto", "oro", "copa"


def mano_con(c0, c1, mano=0, puntos=(0, 0), a_puntos=15) -> Mano:
    return Mano(iniciales=[list(c0), list(c1)], mano=mano, puntos_partido=list(puntos), a_puntos=a_puntos)


# --- Cartas ----------------------------------------------------------------------


def test_mazo_de_40_sin_ochos_ni_nueves():
    assert len(MAZO) == 40 and len(set(MAZO)) == 40
    assert not any(n in (8, 9) for n, _ in MAZO)


def test_jerarquia_de_las_bravas_y_los_falsos():
    orden = [(1, E), (1, B), (7, E), (7, O), (3, C), (2, C), (1, C), (12, C), (11, C), (10, C), (7, C), (6, C), (5, C), (4, C)]
    fuerzas = [jerarquia(c) for c in orden]
    assert fuerzas == sorted(fuerzas, reverse=True) and len(set(fuerzas)) == 14
    assert jerarquia((1, O)) == jerarquia((1, C))  # anchos falsos empatan
    assert jerarquia((7, B)) == jerarquia((7, C))
    assert jerarquia((3, E)) == jerarquia((3, O))


def test_envido():
    assert envido([(7, O), (6, O), (1, E)]) == 33
    assert envido([(12, O), (11, O), (1, E)]) == 20  # las figuras valen 0
    assert envido([(7, O), (6, E), (1, C)]) == 7  # sin dos del mismo palo: la más alta
    assert envido([(10, O), (11, E), (12, C)]) == 0
    assert envido([(1, O), (5, O), (7, O)]) == 32  # tres del mismo palo: las dos mejores


# --- Bazas -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "resultados, mano, esperado",
    [
        ([0], 0, None),
        ([0, 0], 1, 0),
        ([0, 1], 0, None),
        ([None, 1], 0, 1),  # parda la primera: define la segunda
        ([1, None], 0, 1),  # parda la segunda: gana el de la primera
        ([None, None], 0, None),
        ([None, None, 1], 0, 1),
        ([None, None, None], 1, 1),  # tres pardas: gana el mano
        ([0, 1, 1], 0, 1),
        ([0, 1, None], 1, 0),  # una a una y parda: gana el de la primera
    ],
)
def test_decidir_bazas(resultados, mano, esperado):
    assert decidir_bazas(resultados, mano) == esperado


def test_mano_sin_cantos_vale_un_punto_y_pasa_el_turno_al_ganador_de_la_baza():
    m = mano_con([(1, E), (4, C), (5, C)], [(3, O), (6, B), (7, B)])
    m.aplicar(0, accion_jugar((4, C)))
    assert m.actor() == 1
    m.aplicar(1, accion_jugar((3, O)))  # gana el 1 la primera
    assert m.actor() == 1
    m.aplicar(1, accion_jugar((6, B)))
    m.aplicar(0, accion_jugar((1, E)))
    m.aplicar(0, accion_jugar((5, C)))
    m.aplicar(1, accion_jugar((7, B)))
    assert m.terminada and m.ganador == 1 and m.puntos == [0, 1]


# --- Envido ----------------------------------------------------------------------


def test_envido_querido_gana_el_de_mas_tantos_y_empate_para_el_mano():
    m = mano_con([(7, O), (6, O), (4, C)], [(7, E), (6, E), (4, B)], mano=1)  # 33 a 33
    m.aplicar(1, "envido")
    m.aplicar(0, "quiero")
    assert m.puntos == [0, 2]  # empate: gana el mano (jugador 1)
    assert m.envido_estado == "cerrado" and m.actor() == 1


def test_no_quiero_paga_lo_que_valia_la_cadena_sin_el_ultimo_canto():
    casos = [
        (["envido"], 1),
        (["envido", "envido"], 2),
        (["envido", "real_envido"], 2),
        (["envido", "envido", "real_envido"], 4),
        (["real_envido"], 1),
        (["envido", "envido", "real_envido", "falta_envido"], 7),
    ]
    for cadena, esperado in casos:
        m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
        for i, canto in enumerate(cadena):
            m.aplicar(i % 2, canto)
        quien_responde = len(cadena) % 2
        m.aplicar(quien_responde, "no_quiero")
        assert m.puntos[1 - quien_responde] == esperado, cadena


def test_falta_envido_da_lo_que_le_falta_al_que_va_ganando():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)], puntos=(3, 11))
    m.aplicar(0, "falta_envido")
    m.aplicar(1, "quiero")
    assert m.puntos == [4, 0]  # al que va ganando (11) le faltan 4 para 15


def test_envido_que_llega_a_los_puntos_termina_la_mano():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)], puntos=(13, 0))
    m.aplicar(0, "envido")
    m.aplicar(1, "quiero")
    assert m.terminada and m.fin_partido and m.ganador == 0


def test_el_pie_dice_son_buenas_y_no_muestra_sus_tantos():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])  # mano 33, pie 7
    m.aplicar(0, "envido")
    m.aplicar(1, "quiero")
    obs_mano = m.observacion(0)
    assert obs_mano["envido"]["tantos_rival"] is None
    assert m.observacion(1)["envido"]["tantos_rival"] == 33


def test_envido_solo_antes_de_tirar_la_propia_carta_de_la_primera():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, accion_jugar((4, C)))
    assert "envido" not in m.legales(0)
    assert "envido" in m.legales(1)  # el pie todavía no tiró
    m.aplicar(1, accion_jugar((4, B)))
    assert m.envido_estado == "cerrado"


# --- Truco -----------------------------------------------------------------------


def test_truco_no_querido_da_un_punto_y_retruco_no_querido_dos():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "truco")
    m.aplicar(1, "no_quiero")
    assert m.terminada and m.puntos == [1, 0]

    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "truco")
    m.aplicar(1, "retruco")  # quiere el truco y sube
    m.aplicar(0, "no_quiero")
    assert m.puntos == [0, 2]


def test_solo_sube_el_que_tiene_el_quiero():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "truco")
    m.aplicar(1, "quiero")
    assert m.truco_nivel == 2 and m.actor() == 0
    assert "retruco" not in m.legales(0)  # el 0 cantó: el quiero lo tiene el 1
    m.aplicar(0, accion_jugar((4, C)))
    assert "retruco" in m.legales(1)


def test_el_envido_va_primero():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "truco")
    assert "envido" in m.legales(1)
    m.aplicar(1, "envido")
    m.aplicar(0, "quiero")  # el 0 gana el envido 33 a 7
    assert m.puntos == [2, 0]
    assert m.actor() == 1 and m.legales(1)[:2] == ["quiero", "no_quiero"]  # falta contestar el truco
    m.aplicar(1, "quiero")
    assert m.truco_nivel == 2 and m.actor() == 0


def test_irse_al_mazo_en_la_primera_sin_envido_da_dos():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "mazo")
    assert m.puntos == [0, 2]
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    m.aplicar(0, "envido")
    m.aplicar(1, "no_quiero")
    m.aplicar(0, "mazo")
    assert m.puntos == [1, 1]


def test_accion_no_permitida():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    with pytest.raises(ValueError):
        m.aplicar(1, accion_jugar((1, E)))  # no es su turno
    with pytest.raises(ValueError):
        m.aplicar(0, "quiero")  # no hay nada que querer


# --- Observación y partido -------------------------------------------------------


def test_la_observacion_no_muestra_las_cartas_del_rival_hasta_el_final():
    m = mano_con([(7, O), (6, O), (4, C)], [(1, E), (2, B), (4, B)])
    obs = m.observacion(0)
    assert obs["cartas_rival"] is None and obs["cartas_rival_en_mano"] == 3
    assert "espada" not in str(obs)
    m.aplicar(0, "mazo")
    assert m.observacion(0)["cartas_rival"] == [[1, E], [2, B], [4, B]]


@pytest.mark.parametrize("pol0, pol1", [("aleatorio", "aleatorio"), ("heuristico", "aleatorio"), ("heuristico", "heuristico")])
def test_partidos_completos_terminan_y_suman_bien(pol0, pol1):
    rng = random.Random(7)
    politicas = [POLITICAS[pol0], POLITICAS[pol1]]
    for semilla in range(30):
        p = Partido(semilla=semilla)
        while not p.terminado:
            m = p.repartir()
            pasos = 0
            while not m.terminada:
                j = m.actor()
                m.aplicar(j, politicas[j](m.observacion(j, con_eventos=False), rng))
                pasos += 1
                assert pasos < 60
            assert sum(m.puntos) >= 1
            p.cerrar_mano()
        assert max(p.puntos) >= 15 and p.ganador in (0, 1)
