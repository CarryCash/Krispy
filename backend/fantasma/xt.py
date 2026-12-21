"""Valor de cada zona de la cancha con Expected Threat (xT, Karun Singh, 2018).

xT(zona) = probabilidad de que la posesión termine en gol en las próximas acciones si el
balón está en esa zona. Se aprende de los eventos: tiros, goles y hacia dónde se mueve
el balón desde cada zona (pases y conducciones).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .geometria import ANCHO, LARGO

COLUMNAS, FILAS = 16, 12


def celda(x: float, y: float) -> tuple[int, int]:
    i = int(np.clip(x / LARGO * COLUMNAS, 0, COLUMNAS - 1))
    j = int(np.clip(y / ANCHO * FILAS, 0, FILAS - 1))
    return i, j


class ExpectedThreat:
    def __init__(self, grilla: np.ndarray):
        self.grilla = grilla  # forma (COLUMNAS, FILAS)

    def valor(self, punto) -> float:
        i, j = celda(float(punto[0]), float(punto[1]))
        return float(self.grilla[i, j])

    @classmethod
    def entrenar(cls, eventos: pd.DataFrame, iteraciones: int = 50) -> "ExpectedThreat":
        n = COLUMNAS * FILAS
        tiros, goles, movs = np.zeros(n), np.zeros(n), np.zeros(n)
        transiciones = np.zeros((n, n))

        def idx(p):
            i, j = celda(p[0], p[1])
            return i * FILAS + j

        sh = eventos[(eventos.type == "Shot") & (eventos.shot_type != "Penalty")]
        for loc, res in zip(sh.location, sh.shot_outcome):
            k = idx(loc)
            tiros[k] += 1
            goles[k] += res == "Goal"

        pases = eventos[(eventos.type == "Pass") & eventos.pass_type.isna()]
        for loc, fin, res in zip(pases.location, pases.pass_end_location, pases.pass_outcome):
            k = idx(loc)
            movs[k] += 1
            if pd.isna(res):  # pase completo
                transiciones[k, idx(fin)] += 1

        cond = eventos[eventos.type == "Carry"]
        for loc, fin in zip(cond.location, cond.carry_end_location):
            k = idx(loc)
            movs[k] += 1
            transiciones[k, idx(fin)] += 1

        total = tiros + movs
        with np.errstate(divide="ignore", invalid="ignore"):
            p_tiro = np.nan_to_num(tiros / total)
            p_mov = np.nan_to_num(movs / total)
            p_gol = np.nan_to_num(goles / tiros)
            T = np.nan_to_num(transiciones / movs[:, None])

        xt = np.zeros(n)
        for _ in range(iteraciones):
            xt = p_tiro * p_gol + p_mov * (T @ xt)
        return cls(xt.reshape(COLUMNAS, FILAS))

    def guardar(self, archivo: Path) -> None:
        archivo.write_text(json.dumps({"columnas": COLUMNAS, "filas": FILAS,
                                       "grilla": self.grilla.round(5).tolist()}))

    @classmethod
    def cargar(cls, archivo: Path) -> "ExpectedThreat":
        return cls(np.array(json.loads(archivo.read_text())["grilla"]))
