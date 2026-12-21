import numpy as np
import pytest

from fantasma.modelo_pase import ModeloPase, variables


@pytest.fixture(scope="module")
def datos_sinteticos():
    """Pases inventados con una regla conocida: con un rival cerca de la línea, fallan más."""
    rng = np.random.default_rng(0)
    n = 4000
    X = np.column_stack([
        rng.uniform(2, 40, n),        # largo
        rng.uniform(0.1, 20, n),      # rival más cerca de la línea
        rng.uniform(0.1, 20, n),      # rival más cerca del receptor
        rng.integers(0, 3, n),        # rivales en la línea
        rng.integers(0, 3, n),        # rivales cerca del receptor
        rng.uniform(-20, 30, n),      # avance
        rng.uniform(0, 1, n),         # control del espacio en el destino
    ])
    logit = 1.0 + 1.2 * np.log(X[:, 1] + 0.3) - 0.04 * X[:, 0]
    y = (rng.uniform(size=n) < 1 / (1 + np.exp(-logit))).astype(int)
    grupos = np.repeat(np.arange(20), n // 20)
    return X, y, grupos


def test_variables_en_metros():
    v = variables((0, 0), (10, 0), np.array([[5.0, 2.0]]), np.array([[10.0, 0.0]]))
    largo, linea, receptor, en_linea, cerca, avance, dominio = v
    assert dominio > 0.9  # el receptor está en el destino y el rival lejos
    assert largo == pytest.approx(10)
    assert linea == pytest.approx(2)
    assert en_linea == 1 and cerca == 0
    assert avance == pytest.approx(10)


def test_probabilidades_validas_y_monotonas(datos_sinteticos):
    X, y, g = datos_sinteticos
    m = ModeloPase().entrenar(X, y, g)
    base = np.array([15, 0.2, 5, 0, 0, 5, 0.8], float)
    lejos = base.copy()
    lejos[1] = 10
    p_cerca, p_lejos = m.probabilidad([base, lejos])
    assert 0 < p_cerca < p_lejos < 1  # un rival lejos de la línea ayuda al pase


def test_calibracion_no_empeora_el_brier(datos_sinteticos):
    X, y, g = datos_sinteticos
    tr, te = g < 15, g >= 15
    calibrado = ModeloPase().entrenar(X[tr], y[tr], g[tr])
    crudo = ModeloPase(calibrar=False).entrenar(X[tr], y[tr], g[tr])
    brier = lambda p: np.mean((p - y[te]) ** 2)  # noqa: E731
    assert calibrado.calibrador is not None and crudo.calibrador is None
    assert brier(calibrado.probabilidad(X[te])) <= brier(crudo.probabilidad(X[te])) + 0.002


def test_guardar_y_cargar(tmp_path, datos_sinteticos):
    X, y, g = datos_sinteticos
    m = ModeloPase().entrenar(X, y, g)
    archivo = tmp_path / "pase.joblib"
    m.guardar(archivo)
    assert np.allclose(ModeloPase.cargar(archivo).probabilidad(X[:50]), m.probabilidad(X[:50]))


def test_rango_de_incertidumbre(datos_sinteticos, tmp_path):
    X, y, g = datos_sinteticos
    m = ModeloPase().entrenar(X, y, g).remuestrear(X, y, g, n=8)
    lo, hi = m.rango(X[:20])
    p = m.probabilidad(X[:20])
    assert np.all(lo <= hi) and np.mean((lo <= p + 0.02) & (p <= hi + 0.02)) > 0.8
    m.guardar(tmp_path / "m.joblib")
    assert len(ModeloPase.cargar(tmp_path / "m.joblib").remuestreos) == 8
