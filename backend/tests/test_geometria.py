import numpy as np
import pytest

from fantasma.geometria import (ANCHO, LARGO, a_metros, origen_del_destino, destino_intentado, distancia_a_segmento,
                                espejo, punto_de_perdida)


@pytest.mark.parametrize("statsbomb, metros", [
    ((0, 0), (0, 0)),
    ((120, 80), (105, 68)),
    ((60, 40), (52.5, 34)),        # centro
    ((108, 40), (94, 34)),         # punto penal: 11 m del arco
    ((102, 18), (88.5, 13.84)),    # esquina del área grande: 16,5 m de profundidad
    ((120, 36), (105, 30.34)),     # poste: arco de 7,32 m
    ((120, 44), (105, 37.66)),
])
def test_a_metros_respeta_las_lineas_reglamentarias(statsbomb, metros):
    assert np.allclose(a_metros(statsbomb), metros)


def test_a_metros_acepta_varios_puntos_y_es_monotona():
    xs = np.linspace(0, 120, 50)
    m = a_metros(np.column_stack([xs, np.full(50, 40)]))
    assert m.shape == (50, 2)
    assert np.all(np.diff(m[:, 0]) > 0)


def test_espejo_es_simetrico():
    p = np.array([10.0, 20.0])
    assert np.allclose(espejo(espejo(p)), p)
    assert np.allclose(espejo((0, 0)), (LARGO, ANCHO))


def test_distancia_a_segmento():
    d = distancia_a_segmento(np.array([[5.0, 3.0], [-4.0, 0.0]]), np.array([0.0, 0.0]),
                             np.array([10.0, 0.0]))
    assert np.allclose(d, [3.0, 4.0])


def test_destino_intentado_completo_usa_al_receptor_de_la_foto():
    comp = np.array([[30.0, 30.0], [50.0, 10.0]])
    # el balón terminó a 3 m del primer compañero: se usa su posición en la foto
    assert np.allclose(destino_intentado((20, 30), (33, 30), True, comp), (30, 30))
    # si nadie está a menos de 15 m del final, se usa el punto final
    assert np.allclose(destino_intentado((20, 30), (90, 60), True, comp), (90, 60))


def test_destino_intentado_fallido_no_usa_el_punto_de_corte():
    comp = np.array([[40.0, 30.0], [20.0, 60.0]])
    # el pase iba hacia (40, 30) y lo cortaron a mitad de camino
    assert np.allclose(destino_intentado((20, 30), (30, 30.5), False, comp), (40, 30))


def test_punto_de_perdida_esta_en_la_linea_frente_al_rival_mas_cercano():
    p = punto_de_perdida((0, 0), (20, 0), np.array([[10.0, 1.0], [5.0, 8.0]]))
    assert np.allclose(p, (10, 0))
    assert np.allclose(punto_de_perdida((0, 0), (20, 0), np.empty((0, 2))), (20, 0))


def test_origen_del_destino():
    comp = np.array([[30.0, 30.0]])
    assert origen_del_destino((33, 30), True, comp) == "receptor"
    assert origen_del_destino((90, 60), True, comp) == "punto_final"
    assert origen_del_destino((33, 30), False, comp) == "estimado"


def test_destino_fallido_prefiere_al_que_esta_mas_alla_del_corte():
    # cortaron el pase a 10 m; el compañero a 25 m en la misma dirección es el destinatario,
    # no el que está a 10 m pero desviado
    comp = np.array([[30.0, 37.0], [45.0, 30.5]])
    assert np.allclose(destino_intentado((20, 30), (30, 30.2), False, comp), (45, 30.5))
