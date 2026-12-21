"""La IA que planifica: piensa varias jugadas adelante con programación dinámica sobre jugadas reales.

La IA de antes elegía el pase de más valor inmediato (P × xT). Esta calcula cuántos goles espera
el ataque si juega bien desde aquí, con las reglas del juego:

  V₀(s) = xG(s)                                   (sin pases: hay que tirar)
  Vₕ(s) = máx( xG(s),  máx_pase P(llega) × E[Vₕ₋₁(s') | balón cerca del receptor] )

h = pases que quedan (el juego permite 6). s' es la siguiente foto real del mismo equipo con el
balón a menos de 7 m del receptor, igual que en el juego: E[Vₕ₋₁ | punto] es el promedio de Vₕ₋₁
sobre las fotos reales del equipo en un disco de 7 m (con una grilla de 1 m). Los pases pueden ser
rasos (modelo general) o por arriba (modelo de pases altos).

Lo que optimiza son goles del ataque: perder el balón vale 0 (en el juego, perderlo termina el
ataque; no hay contraataque). No usa pases al espacio (experimentales).

Es aprendizaje por refuerzo sin simulador en su forma más simple (iteración de valores con un
modelo de transición conocido): no hay red neuronal ni GPU, son grillas de 105 × 68 por equipo.
"""
from __future__ import annotations

import threading
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.signal import fftconvolve

from . import datos
from .modelo_pase import variables_lote

PASES = 6
RADIO = 7.0       # igual que juego.RADIO_ENCADENAR
ARCHIVO = datos.CARPETA / "plan.npz"
ACCIONES = datos.CARPETA / "plan_acciones.npz"
_CANDADO = threading.Lock()
# Contracción bayesiana: en cada celda, el promedio del equipo pesa como sus fotos y el de todas las
# selecciones como CONTRACCION fotos más. Sin esto el plan persigue celdas con pocas fotos que
# parecen buenas por azar (sobreajuste). Elegido con una partición de partidos distinta de la de la
# evaluación final: goles por ataque fuera de muestra con k = 0 / 30 / 300 / 3000 / solo todas:
# 0,0287 / 0,0301 / 0,0318 / 0,0317 / 0,0314. El estilo propio de cada equipo aporta poco.
CONTRACCION = 300.0


def _disco(r: float) -> np.ndarray:
    k = int(np.ceil(r))
    y, x = np.mgrid[-k:k + 1, -k:k + 1]
    return (x ** 2 + y ** 2 <= r ** 2).astype(float)


def celda(p) -> tuple[np.ndarray, np.ndarray]:
    p = np.atleast_2d(np.asarray(p, float))
    return np.clip(p[:, 0].astype(int), 0, 104), np.clip(p[:, 1].astype(int), 0, 67)


def acciones(b: pd.DataFrame) -> dict:
    """Probabilidad de cada pase (raso y por arriba) a cada compañero de cada foto, y el xG del tiro."""
    if ACCIONES.exists():
        z = np.load(ACCIONES)
        if len(z["xg"]) == len(b):
            return dict(z)
    from .analisis import analizador
    from .juego import modelo_alto, modelo_xg
    a, alto, xg = analizador(), modelo_alto(), modelo_xg()
    filas, destinos, X, tiros = [], [], [], np.zeros(len(b))
    for i, r in enumerate(b.itertuples()):
        o = np.array([r.ox, r.oy])
        X.append(variables_lote(o, r.companeros, r.rivales, r.companeros))
        destinos.append(r.companeros)
        filas.append(np.full(len(r.companeros), i))
        tiros[i] = xg.tiro(o, r.rivales)
    X = np.vstack(X)
    out = {"fila": np.concatenate(filas), "destino": np.vstack(destinos).astype(float),
           "p_raso": a.modelo.probabilidad(X), "p_alto": alto.probabilidad(X), "xg": tiros}
    np.savez_compressed(ACCIONES, **out)
    return out


def _sumas(xy: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Suma de v y cantidad de fotos en un disco de 7 m alrededor de cada celda."""
    S, C = np.zeros((105, 68)), np.zeros((105, 68))
    ix, iy = celda(xy)
    np.add.at(S, (ix, iy), v)
    np.add.at(C, (ix, iy), 1)
    k = _disco(RADIO)
    return np.maximum(fftconvolve(S, k, mode="same"), 0), np.maximum(fftconvolve(C, k, mode="same"), 0)


def _esperado(s: np.ndarray, c: np.ndarray, previa: np.ndarray, k: float) -> np.ndarray:
    """Promedio del equipo contraído hacia la previa (todas las selecciones)."""
    return (s + k * previa) / (c + k) if k > 0 else np.where(c > 0.5, s / np.maximum(c, 1e-9), previa)


def resolver(b: pd.DataFrame, acc: dict, usar: np.ndarray | None = None, k: float = CONTRACCION) -> dict[str, np.ndarray]:
    """Iteración de valores. `usar`: qué fotos sirven para construir las grillas (para evaluar con
    partidos que el plan no vio). Devuelve, por equipo, grillas (PASES, 105, 68): goles esperados
    si recibes en esa celda y te quedan h pases (h = 0..PASES-1)."""
    usar = np.ones(len(b), bool) if usar is None else np.asarray(usar, bool)
    equipo = b.equipo.to_numpy()
    xy = b[["ox", "oy"]].to_numpy()
    p = np.maximum(acc["p_raso"], acc["p_alto"])
    fila, ix_d = acc["fila"], celda(acc["destino"])
    grillas = {e: np.zeros((PASES, 105, 68), np.float32) for e in np.unique(equipo)}
    v = acc["xg"].copy()                     # V₀
    for h in range(PASES):
        # E[Vₕ | recibir en cada celda], por equipo, contraído hacia el de todas las selecciones
        s_all, c_all = _sumas(xy[usar], v[usar])
        previa = np.where(c_all > 0.5, s_all / np.maximum(c_all, 1e-9), 0.0)
        for e in grillas:
            m = usar & (equipo == e)
            grillas[e][h] = _esperado(*_sumas(xy[m], v[m]), previa, k)
        if h == PASES - 1:
            break
        # Vₕ₊₁(s) = máx(xG, máx_pase p × E[Vₕ | destino])
        ev = np.empty(len(fila))
        for e in grillas:
            m = equipo[fila] == e
            ev[m] = grillas[e][h][ix_d[0][m], ix_d[1][m]]
        q = p * ev
        mejor = np.zeros(len(b))
        np.maximum.at(mejor, fila, q)
        v = np.maximum(acc["xg"], mejor)
    return grillas


def entrenar() -> dict:
    from .juego import banco
    b = banco()
    g = resolver(b, acciones(b))
    np.savez_compressed(ARCHIVO, equipos=np.array(list(g)), grillas=np.stack(list(g.values())))
    return g


@lru_cache(maxsize=1)
def grillas() -> dict[str, np.ndarray]:
    with _CANDADO:
        if not ARCHIVO.exists():
            return entrenar()
        z = np.load(ARCHIVO)
        return dict(zip(z["equipos"].tolist(), z["grillas"]))


def decidir(grilla: np.ndarray, xg: float, destinos, p_raso, p_alto, pases_hechos: int) -> dict:
    """Mejor acción con h pases por delante. grilla: las del equipo (PASES, 105, 68)."""
    quedan = PASES - pases_hechos
    if quedan <= 0 or len(destinos) == 0:
        return {"accion": "tiro", "goles": xg, "q_raso": [], "q_alto": []}
    ix, iy = celda(destinos)
    ev = grilla[quedan - 1][ix, iy]
    q_raso, q_alto = np.asarray(p_raso) * ev, np.asarray(p_alto) * ev
    k_r, k_a = int(q_raso.argmax()), int(q_alto.argmax())
    opciones = {"tiro": xg, k_r: float(q_raso[k_r]), f"alto:{k_a}": float(q_alto[k_a])}
    accion = max(opciones, key=opciones.get)
    return {"accion": accion, "goles": float(opciones[accion]),
            "q_raso": q_raso.round(4).tolist(), "q_alto": q_alto.round(4).tolist()}
