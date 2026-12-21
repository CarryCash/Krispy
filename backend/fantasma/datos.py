"""Descarga y guarda en disco los datos abiertos de StatsBomb."""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .geometria import a_metros

warnings.filterwarnings("ignore")
from statsbombpy import sb  # noqa: E402

CARPETA = Path(__file__).resolve().parent.parent / "data"
CARPETA.mkdir(exist_ok=True)

# (competición, temporada) en StatsBomb Open Data
MUNDIAL_2022 = (43, 106)      # con datos 360
EURO_2024 = (55, 282)         # con datos 360
EURO_2020 = (55, 43)          # con datos 360
COPA_AMERICA_2024 = (223, 282)  # solo eventos

# torneos con 360 que se usan para entrenar el modelo de pase
TORNEOS_360 = [MUNDIAL_2022, EURO_2024, EURO_2020]
# torneos que se usan para el valor de zona (xT): basta con eventos
TORNEOS_XT = [MUNDIAL_2022, EURO_2024, EURO_2020, COPA_AMERICA_2024]


def _leer(archivo: Path) -> pd.DataFrame | None:
    """Lee la caché. Si no se puede (por ejemplo, la guardó otra versión de pandas), la borra
    y devuelve None para que se vuelva a descargar, en vez de romper toda la app."""
    if not archivo.exists():
        return None
    try:
        return pd.read_pickle(archivo)
    except Exception as e:  # noqa: BLE001 - cualquier fallo de lectura significa "volver a descargar"
        warnings.warn(f"Caché ilegible ({archivo.name}: {type(e).__name__}); se vuelve a descargar")
        archivo.unlink(missing_ok=True)
        return None


def partidos(torneo: tuple[int, int]) -> pd.DataFrame:
    archivo = CARPETA / f"partidos_{torneo[0]}_{torneo[1]}.pkl"
    if archivo.exists():
        cache = _leer(archivo)
        if cache is not None:
            return cache
    m = sb.matches(competition_id=torneo[0], season_id=torneo[1])
    m.to_pickle(archivo)
    return m


def _convertir(serie: pd.Series) -> pd.Series:
    """Pasa una columna de puntos de StatsBomb a metros (deja los vacíos como están)."""
    llenos = serie.dropna()
    if llenos.empty:
        return serie
    m = a_metros(np.array([p[:2] for p in llenos], dtype=float))
    out = serie.astype(object).copy()
    out.loc[llenos.index] = list(m)
    return out


def _eventos_crudos(match_id: int) -> pd.DataFrame:
    archivo = CARPETA / f"{match_id}_eventos.pkl"
    if archivo.exists():
        cache = _leer(archivo)
        if cache is not None:
            return cache
    ev = sb.events(match_id=match_id)
    ev.to_pickle(archivo)
    return ev


def _frames_crudos(match_id: int) -> pd.DataFrame:
    archivo = CARPETA / f"{match_id}_360.pkl"
    if archivo.exists():
        cache = _leer(archivo)
        if cache is not None:
            return cache
    fr = sb.frames(match_id=match_id)
    fr.to_pickle(archivo)
    return fr


def eventos(match_id: int) -> pd.DataFrame:
    """Eventos del partido con las posiciones ya en metros (105 x 68).

    La caché en disco guarda los datos tal como vienen de StatsBomb; la conversión se
    hace al leer, para poder cambiarla sin volver a descargar.
    """
    ev = _eventos_crudos(match_id).copy()
    for col in ("location", "pass_end_location", "carry_end_location"):
        if col in ev:
            ev[col] = _convertir(ev[col])
    return ev


def frames_360(match_id: int) -> pd.DataFrame:
    """Fotos 360 del partido con las posiciones y la zona visible en metros."""
    fr = _frames_crudos(match_id).copy()
    fr["location"] = _convertir(fr["location"])
    fr["visible_area"] = [a_metros(np.asarray(a, float).reshape(-1, 2)).ravel().tolist()
                          for a in fr["visible_area"]]
    return fr


def alineaciones(match_id: int) -> pd.DataFrame:
    archivo = CARPETA / f"{match_id}_alineaciones.pkl"
    if archivo.exists():
        cache = _leer(archivo)
        if cache is not None:
            return cache
    al = pd.concat(sb.lineups(match_id=match_id).values(), ignore_index=True)
    al.to_pickle(archivo)
    return al


def partidos_de(equipo: str, torneo: tuple[int, int]) -> pd.DataFrame:
    m = partidos(torneo)
    return m[(m.home_team == equipo) | (m.away_team == equipo)].sort_values("match_date")


def descargar_todo() -> None:
    """Baja todo lo necesario para entrenar (tarda varios minutos la primera vez)."""
    for torneo in TORNEOS_XT:
        ids = partidos(torneo).match_id.astype(int).tolist()
        con_360 = torneo in TORNEOS_360
        for i, mid in enumerate(ids, 1):
            _eventos_crudos(mid)
            if con_360:
                _frames_crudos(mid)
            print(f"torneo {torneo}: {i}/{len(ids)}", flush=True)


if __name__ == "__main__":
    descargar_todo()
