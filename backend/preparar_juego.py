"""Prepara los datos del juego:
  1. banco de situaciones con el nombre real de quien tenía el balón (para el narrador);
  2. estadísticas de penales reales (modelos/penales.json) para la tanda de penales.

Uso: python preparar_juego.py   (después de validar_fantasma.py, que crea la base de pases)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from fantasma import datos, juego
from fantasma.analisis import MODELOS

ZONAS = ["izquierda", "centro", "derecha"]  # vistas desde el pateador


def zona(y_statsbomb: float) -> str:
    # arco entre y = 36 y y = 44 (unidades de StatsBomb); atacando hacia x = 120, y menor = izquierda del pateador
    return ZONAS[0] if y_statsbomb < 38.67 else ZONAS[1] if y_statsbomb <= 41.33 else ZONAS[2]


def nombres() -> None:
    b = juego.construir_banco()
    if "jugador" in b.columns:
        print("El banco ya tiene nombres")
        return
    nombre = {}
    for mid in b.partido.unique():
        ev = datos.eventos(int(mid))
        al = datos.alineaciones(int(mid))
        apodo = {r.player_id: (r.player_nickname if pd.notna(r.player_nickname) else r.player_name) for r in al.itertuples()}
        for r in ev[ev.type == "Pass"].itertuples():
            nombre[r.id] = apodo.get(r.player_id, r.player)
    b["jugador"] = b.id.map(nombre).fillna("")
    b.to_pickle(juego.BANCO)
    print(f"Banco con nombres: {len(b):,} situaciones, {b.jugador.ne('').mean():.1%} con nombre")


def penales() -> None:
    filas = []
    for t in datos.TORNEOS_XT:
        for mid in datos.partidos(t).match_id.astype(int):
            ev = datos.eventos(mid)
            for r in ev[(ev.type == "Shot") & (ev.shot_type == "Penalty")].itertuples():
                y = r.shot_end_location[1]
                filas.append({"zona": zona(y), "gol": r.shot_outcome == "Goal",
                              "fuera": r.shot_outcome in ("Off T", "Post", "Wayward"),
                              "tanda": r.period == 5})
    d = pd.DataFrame(filas)
    # regla del juego: el arquero ataja solo si adivina la zona. La probabilidad de atajar al adivinar (q)
    # se calibra para que, con un arquero que elige al azar (1/3), la conversión total sea la real:
    # P(gol) = (1 - fuera) * (1 - q / 3). Un solo q para todas las zonas: con 21 penales al centro,
    # calcularlo por zona daba q = 0 (nunca se ataja al centro) y se podía abusar.
    q = float(np.clip(3 * (1 - d.gol.mean() / (1 - d.fuera.mean())), 0, 1))
    informe = {"penales": len(d), "en_tandas": int(d.tanda.sum()), "conversion": round(float(d.gol.mean()), 3),
               "fuera": round(float(d.fuera.mean()), 3), "ataja_si_adivina": round(q, 3), "zonas": {}}
    for z in ZONAS:
        t = d[d.zona == z]
        informe["zonas"][z] = {"tiros": int(len(t)), "frecuencia": round(len(t) / len(d), 3),
                               "gol": round(float(t.gol.mean()), 3), "fuera": round(float(t.fuera.mean()), 3)}
    (MODELOS / "penales.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    nombres()
    penales()
