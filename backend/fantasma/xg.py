"""Modelo propio de goles esperados (xG) para tiros de juego abierto con el pie.

Hace falta uno propio porque el juego pregunta "¿y si tiro desde aquí?" en puntos donde nadie tiró:
el xG de StatsBomb solo existe para tiros que ocurrieron. Se usa como referencia para evaluarlo.

Variables (todas se pueden calcular desde una foto 360):
  1. log de la distancia al centro del arco (m), y la distancia sin log (con solo el log, el modelo
     daba el doble de xG del real a 30 m)
  2. ángulo con que se ve el arco desde el balón (radianes)
  3. rivales dentro del triángulo balón-postes (bloquean el tiro)
  4. ¿el arquero está dentro del triángulo? (0/1; en la foto 360, rival más cercano al arco)
  5. presión: log(distancia al rival de campo más cercano) y rivales a menos de 3 m
  6. distancia del arquero al centro del arco (si sale, el tiro vale más)
  (5 y 6 se agregaron tras experimento_xg.py: log loss +0,0039 [0,0009; 0,0069] fuera de muestra)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from .geometria import LARGO, ANCHO

ARCO = np.array([LARGO, ANCHO / 2])
MEDIO_ARCO = 7.32 / 2
# más allá de 35 m casi no hay tiros en los datos (30 de 3.670): el modelo no vale ahí y no se permite tirar
DISTANCIA_MAXIMA = 35.0
NOMBRES = ["log_distancia", "distancia", "angulo", "rivales_en_cono", "arquero_en_cono",
           "log_presion", "rivales_3m", "arquero_dist"]


def _en_triangulo(p: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    def lado(p1, p2, p3):
        return (p1[..., 0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[..., 1] - p3[1])
    d1, d2, d3 = lado(p, a, b), lado(p, b, c), lado(p, c, a)
    neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
    pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
    return ~(neg & pos)


def variables_tiro(balon, rivales) -> list[float]:
    b = np.asarray(balon, float)
    poste1, poste2 = np.array([LARGO, ANCHO / 2 - MEDIO_ARCO]), np.array([LARGO, ANCHO / 2 + MEDIO_ARCO])
    dist = max(float(np.linalg.norm(ARCO - b)), 0.5)
    v1, v2 = poste1 - b, poste2 - b
    ang = float(np.arccos(np.clip(v1 @ v2 / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9), -1, 1)))
    riv = np.asarray(rivales, float).reshape(-1, 2)
    if len(riv):
        dentro = _en_triangulo(riv, b, poste1, poste2)
        arquero = int(np.linalg.norm(riv - ARCO, axis=1).argmin())
        en_cono = int(dentro.sum()) - int(dentro[arquero])
        cerca = np.linalg.norm(riv[arquero] - ARCO) < 8
        # si la foto no muestra a nadie cerca del arco, el arquero está fuera de cámara: se asume en su sitio
        arquero_dentro = float(dentro[arquero]) if cerca else 1.0
    else:
        en_cono, arquero_dentro = 0, 1.0
    return [float(np.log(dist)), dist, ang, float(en_cono), arquero_dentro]


ARQUERO_DIST_TIPICA = 2.5  # m: si la foto no muestra al arquero, se supone en su sitio (como arquero_en_cono = 1)
PRESION_TIPICA = 2.2  # m: mediana en los 3.670 tiros (ninguno sin rivales de campo); se usa si la foto no muestra a ninguno


def variables_extra(balon, rivales) -> list[float]:
    """Presión y arquero, medibles en una foto 360:
    log(distancia al rival de campo más cercano), rivales de campo a menos de 3 m, y distancia del
    arquero (rival más cercano al arco, si está a menos de 8 m) al centro del arco."""
    b = np.asarray(balon, float)
    riv = np.asarray(rivales, float).reshape(-1, 2)
    arquero_dist, campo = ARQUERO_DIST_TIPICA, riv
    if len(riv):
        k = int(np.linalg.norm(riv - ARCO, axis=1).argmin())
        if np.linalg.norm(riv[k] - ARCO) < 8:
            arquero_dist = float(np.linalg.norm(riv[k] - ARCO))
            campo = np.delete(riv, k, axis=0)
    # sin rivales de campo en la foto no significa que no haya: la cámara no los ve
    d = np.linalg.norm(campo - b, axis=1) if len(campo) else np.array([PRESION_TIPICA])
    return [float(np.log(min(d.min(), 30.0) + 0.3)), float((d < 3).sum()), arquero_dist]


class ModeloXG:
    def __init__(self, coef=None, intercepto=0.0):
        self.coef = None if coef is None else np.asarray(coef, float)
        self.intercepto = float(intercepto)

    def entrenar(self, X, y) -> "ModeloXG":
        m = LogisticRegression(C=1.0, max_iter=1000).fit(np.asarray(X, float), np.asarray(y, int))
        self.coef, self.intercepto = m.coef_[0], float(m.intercept_[0])
        return self

    def probabilidad(self, X) -> np.ndarray:
        z = np.asarray(X, float).reshape(-1, len(NOMBRES)) @ self.coef + self.intercepto
        return 1 / (1 + np.exp(-z))

    def tiro(self, balon, rivales) -> float:
        # detrás de la línea de fondo o pegado a la banda no hay tiro posible
        if balon[0] >= LARGO - 0.3 or np.linalg.norm(ARCO - np.asarray(balon, float)) > DISTANCIA_MAXIMA:
            return 0.0
        return float(self.probabilidad([variables_tiro(balon, rivales) + variables_extra(balon, rivales)])[0])

    def guardar(self, archivo: Path) -> None:
        archivo.write_text(json.dumps({"variables": NOMBRES, "coef": self.coef.tolist(),
                                       "intercepto": self.intercepto}, indent=1))

    @classmethod
    def cargar(cls, archivo: Path) -> "ModeloXG":
        d = json.loads(archivo.read_text())
        return cls(d["coef"], d["intercepto"])
