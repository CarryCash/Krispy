"""Zonas de influencia (pitch control) a partir de una foto 360.

Pregunta que responde: si el pasador pone el balón en un punto, ¿qué equipo llega primero?

Modelo: tiempo de llegada al estilo de Spearman (2018), simplificado para una foto:
- Cada jugador tarda `REACCION` segundos en reaccionar y luego corre en línea recta a
  `VELOCIDAD` m/s. Los datos 360 no dan velocidades ni hacia dónde mira cada jugador,
  así que todos parten quietos. Es la mayor limitación: un jugador que ya corría llega antes.
- El balón viaja desde el pasador a `VELOCIDAD_BALON` m/s. Mientras vuela, los jugadores
  se mueven, por eso un pase largo le da más tiempo al rival.
- La probabilidad de control es una logística sobre la diferencia entre el primer rival y
  el primer compañero en llegar (con la incertidumbre `SIGMA`).

Los valores de REACCION, VELOCIDAD y SIGMA son los de la implementación pública del modelo
de Spearman en el curso Friends of Tracking (Laurie Shaw). No están ajustados a estos datos.

Solo cuenta a los jugadores que veía la cámara: fuera de la zona visible el resultado no
es confiable (puede haber jugadores que no conocemos), y `dentro_de_poligono` lo marca.
"""
from __future__ import annotations

import numpy as np

from .geometria import ANCHO, LARGO

REACCION = 0.7         # s
VELOCIDAD = 5.0        # m/s
SIGMA = 0.45           # s
VELOCIDAD_BALON = 15.0  # m/s, pase raso típico
_K = np.pi / np.sqrt(3) / SIGMA


def tiempo_de_llegada(jugadores: np.ndarray, puntos: np.ndarray) -> np.ndarray:
    """(n_jugadores, n_puntos): segundos que tarda cada jugador en llegar a cada punto."""
    if len(jugadores) == 0:
        return np.full((0, len(puntos)), np.inf)
    d = np.linalg.norm(jugadores[:, None, :] - puntos[None, :, :], axis=2)
    return REACCION + d / VELOCIDAD


def control(puntos, origen, companeros: np.ndarray, rivales: np.ndarray) -> np.ndarray:
    """Probabilidad de que el equipo con el balón controle cada punto cuando llega el balón."""
    p = np.atleast_2d(np.asarray(puntos, float))
    s = np.asarray(origen, float)
    t_balon = np.linalg.norm(p - s, axis=1) / VELOCIDAD_BALON
    # nadie puede tocar el balón antes de que llegue: el que llega antes, espera
    t_comp = np.maximum(tiempo_de_llegada(companeros, p).min(axis=0, initial=np.inf), t_balon)
    t_riv = np.maximum(tiempo_de_llegada(rivales, p).min(axis=0, initial=np.inf), t_balon)
    # si no se ve a nadie de ningún equipo, no sabemos: 0,5
    with np.errstate(invalid="ignore"):
        dif = np.nan_to_num(np.clip(t_riv - t_comp, -50, 50), nan=0.0)
    return 1 / (1 + np.exp(-_K * dif))


def margen_de_intercepcion(origen, destino, rivales: np.ndarray, pasos: int = 12) -> float:
    """Segundos de ventaja del balón sobre el rival que mejor llega a cortar la línea del pase.

    Negativo: algún rival llega a la línea antes que el balón (pase probablemente cortado).
    Se recorta a ±3 s, porque más allá la diferencia no importa.
    """
    if len(rivales) == 0:
        return 3.0
    s, d = np.asarray(origen, float), np.asarray(destino, float)
    largo = float(np.linalg.norm(d - s))
    if largo < 1:
        return 3.0
    t = np.linspace(1 / largo, 1, pasos)  # desde un metro después del pasador
    puntos = s + np.outer(t, d - s)
    t_balon = t * largo / VELOCIDAD_BALON
    t_riv = tiempo_de_llegada(rivales, puntos).min(axis=0)
    return float(np.clip((t_riv - t_balon).min(), -3, 3))


def dentro_de_poligono(puntos: np.ndarray, poligono: np.ndarray) -> np.ndarray:
    """Qué puntos caen dentro del polígono (zona que veía la cámara). Método del rayo."""
    x, y = puntos[:, 0], puntos[:, 1]
    dentro = np.zeros(len(puntos), bool)
    px, py = poligono[:, 0], poligono[:, 1]
    j = len(poligono) - 1
    for i in range(len(poligono)):
        cruza = ((py[i] > y) != (py[j] > y)) & (x < (px[j] - px[i]) * (y - py[i]) / (py[j] - py[i] + 1e-12) + px[i])
        dentro ^= cruza
        j = i
    return dentro


def mapa(origen, companeros, rivales, visible: np.ndarray | None, paso: float = 1.0) -> dict:
    """Grilla de control sobre toda la cancha. Las celdas fuera de cámara quedan en None."""
    xs = np.arange(paso / 2, LARGO, paso)
    ys = np.arange(paso / 2, ANCHO, paso)
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    puntos = np.column_stack([gx.ravel(), gy.ravel()])
    c = control(puntos, origen, companeros, rivales)
    valores = np.round(c, 2).astype(object)
    if visible is not None and len(visible) >= 3:
        valores[~dentro_de_poligono(puntos, visible)] = None
    return {"paso": paso, "columnas": len(xs), "filas": len(ys),
            "grilla": valores.reshape(len(xs), len(ys)).tolist()}
