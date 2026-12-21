import numpy as np

from fantasma.control import control, dentro_de_poligono, margen_de_intercepcion, mapa


def test_control_favorece_a_quien_esta_mas_cerca():
    comp, riv = np.array([[30.0, 30.0]]), np.array([[40.0, 30.0]])
    c = control([[30, 30], [40, 30], [35, 30]], (20, 30), comp, riv)
    assert c[0] > 0.95 and c[1] < 0.05
    assert abs(c[2] - 0.5) < 1e-6  # a la misma distancia: empate


def test_sin_rivales_el_espacio_es_propio():
    assert control([[60, 34]], (50, 34), np.array([[55.0, 34.0]]), np.empty((0, 2)))[0] > 0.99


def test_margen_de_intercepcion():
    cerca = margen_de_intercepcion((20, 30), (40, 30), np.array([[30.0, 30.5]]))
    lejos = margen_de_intercepcion((20, 30), (40, 30), np.array([[30.0, 45.0]]))
    assert cerca < lejos
    assert margen_de_intercepcion((20, 30), (40, 30), np.empty((0, 2))) == 3.0


def test_dentro_de_poligono():
    cuadrado = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
    assert dentro_de_poligono(np.array([[5.0, 5.0], [15.0, 5.0]]), cuadrado).tolist() == [True, False]


def test_mapa_marca_fuera_de_camara():
    visible = np.array([[0, 0], [52.5, 0], [52.5, 68], [0, 68]], float)
    m = mapa((20, 34), np.array([[30.0, 30.0]]), np.array([[40.0, 30.0]]), visible)
    assert m["grilla"][0][0] is not None and m["grilla"][-1][0] is None
