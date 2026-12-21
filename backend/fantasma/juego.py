"""El juego: tú contra el modelo, con situaciones REALES de StatsBomb 360.

Cada vez que alguien recibe el balón, el juego busca en el banco una foto real del mismo equipo
donde el balón estaba cerca de ese punto (no es la continuación de la jugada original: esa no
existe, porque el pase no se dio). Lo que se juega es real foto por foto; el encadenamiento y el
movimiento entre fotos son del juego.

El modelo decide con la misma regla que el fantasma: el pase de mayor valor
(P(llega) × xT − P(se pierde) × xT del rival) o tirar si el xG del tiro es mayor.
"""
from __future__ import annotations

import random
import threading
from functools import lru_cache

import numpy as np
import pandas as pd

from . import datos, plan
from .analisis import MARGEN, MODELOS, analizador
from .control import dentro_de_poligono
from .geometria import espejo
from .modelo_pase import ModeloPase, variables
from .xg import ModeloXG

BANCO = datos.CARPETA / "banco_juego.pkl"
RADIO_ENCADENAR = 7.0  # m: la siguiente foto debe tener el balón a esta distancia del receptor
_CANDADO = threading.Lock()

NOMBRES = {
    "Albania": "Albania", "Argentina": "Argentina", "Australia": "Australia", "Austria": "Austria",
    "Belgium": "Bélgica", "Brazil": "Brasil", "Cameroon": "Camerún", "Canada": "Canadá",
    "Costa Rica": "Costa Rica", "Croatia": "Croacia", "Czech Republic": "Chequia", "Denmark": "Dinamarca",
    "Ecuador": "Ecuador", "England": "Inglaterra", "Finland": "Finlandia", "France": "Francia",
    "Georgia": "Georgia", "Germany": "Alemania", "Ghana": "Ghana", "Hungary": "Hungría", "Iran": "Irán",
    "Italy": "Italia", "Japan": "Japón", "Mexico": "México", "Morocco": "Marruecos",
    "Netherlands": "Países Bajos", "North Macedonia": "Macedonia del Norte", "Poland": "Polonia",
    "Portugal": "Portugal", "Qatar": "Catar", "Romania": "Rumania", "Russia": "Rusia",
    "Saudi Arabia": "Arabia Saudita", "Scotland": "Escocia", "Senegal": "Senegal", "Serbia": "Serbia",
    "Slovakia": "Eslovaquia", "Slovenia": "Eslovenia", "South Korea": "Corea del Sur", "Spain": "España",
    "Sweden": "Suecia", "Switzerland": "Suiza", "Tunisia": "Túnez", "Turkey": "Turquía",
    "Ukraine": "Ucrania", "United States": "Estados Unidos", "Uruguay": "Uruguay", "Wales": "Gales",
}


def construir_banco() -> pd.DataFrame:
    """Situaciones jugables: una por pase con foto 360 (sale de la base de validar_fantasma.py)."""
    if BANCO.exists():
        return pd.read_pickle(BANCO)
    base = pd.read_pickle(datos.CARPETA / "validacion_base.pkl")
    b = pd.DataFrame({
        "partido": base.partido, "id": base.id, "equipo": base.equipo,
        "ox": [float(o[0]) for o in base.origen], "oy": [float(o[1]) for o in base.origen],
        "companeros": [np.round(np.asarray(c, float), 2) for c in base.opciones],
        "rivales": [np.round(np.asarray(r, float), 2) for r in base.rivales],
    })
    b = b[(b.companeros.map(len) >= 3) & (b.rivales.map(len) >= 2)].reset_index(drop=True)
    b.to_pickle(BANCO)
    return b


@lru_cache(maxsize=1)
def banco() -> pd.DataFrame:
    with _CANDADO:
        return construir_banco()


@lru_cache(maxsize=1)
def modelo_xg() -> ModeloXG:
    return ModeloXG.cargar(MODELOS / "xg.json")


def equipos() -> list[dict]:
    n = banco().groupby("equipo").size()
    return sorted(({"original": e, "nombre": NOMBRES.get(e, e), "situaciones": int(k)} for e, k in n.items()),
                  key=lambda d: d["nombre"])


def elegir(equipo: str, semilla: int, cerca: tuple[float, float] | None = None) -> pd.Series:
    b = banco()
    t = b[b.equipo == equipo]
    if t.empty:
        raise KeyError(equipo)
    r = random.Random(semilla)
    if cerca is None:
        # primer toque del ataque: en campo rival (55 a 75 m). Es una regla del juego: desde campo
        # propio casi ningún ataque llegaba a tirar (simulado: 1 gol cada 120 ataques)
        c = t[(t.ox > 55) & (t.ox < 75)]
    else:
        d = np.hypot(t.ox - cerca[0], t.oy - cerca[1])
        c = t[d < RADIO_ENCADENAR]
        if c.empty:  # si no hay ninguna tan cerca, la más cercana
            c = t.loc[[d.idxmin()]]
    return c.iloc[r.randrange(len(c))]


def envolvente(puntos: np.ndarray) -> np.ndarray:
    """Polígono convexo que encierra a los jugadores de la foto. El banco no guarda la zona que veía
    la cámara; esto la aproxima, para no proponer pases al espacio donde no sabemos quién hay."""
    p = sorted(map(tuple, np.round(puntos, 3)))
    if len(p) < 3:
        return np.asarray(p)
    def giro(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    abajo, arriba = [], []
    for q in p:
        while len(abajo) >= 2 and giro(abajo[-2], abajo[-1], q) <= 0:
            abajo.pop()
        abajo.append(q)
    for q in reversed(p):
        while len(arriba) >= 2 and giro(arriba[-2], arriba[-1], q) <= 0:
            arriba.pop()
        arriba.append(q)
    return np.asarray(abajo[:-1] + arriba[:-1])


@lru_cache(maxsize=1)
def _por_id() -> dict:
    b = banco()
    return dict(zip(b.id, b.index))


def valorar_punto(id_situacion: str, x: float, y: float) -> dict:
    """Pase al espacio del usuario: valor del punto que tocó, con la misma fórmula (experimental)."""
    s = banco().loc[_por_id()[id_situacion]]
    origen = np.array([s.ox, s.oy])
    punto = np.array([float(np.clip(x, 0.5, 104.5)), float(np.clip(y, 0.5, 67.5))])
    largo = float(np.linalg.norm(punto - origen))
    zona = envolvente(np.vstack([origen, s.companeros, s.rivales]))
    if largo < 4 or largo > 45:
        return {"valido": False, "motivo": "Muy cerca o muy lejos para un pase al espacio"}
    if len(zona) >= 3 and not dentro_de_poligono(punto[None], zona)[0]:
        return {"valido": False, "motivo": "Ahí la cámara no veía: puede haber rivales que no conocemos"}
    o = analizador().valorar(origen, punto, s.rivales, s.companeros)
    o.pop("_variables")
    return {"valido": True, **o, "receptor": int(np.linalg.norm(s.companeros - punto, axis=1).argmin())}


@lru_cache(maxsize=1)
def modelo_alto() -> ModeloPase:
    """Modelo de pase por arriba (entrenar_alto.py): solo pases altos de StatsBomb."""
    return ModeloPase.cargar(MODELOS / "pase_alto.joblib")


def valorar_alto(origen, destino, rivales, companeros) -> dict:
    """Pase por arriba: misma fórmula de valor, con el modelo de pases altos (ver Analizador.valorar)."""
    o = analizador().valorar(origen, destino, rivales, companeros, alto=True)
    o.pop("_variables")
    return o


def evaluar(s: pd.Series, rivales: np.ndarray, pases: int = 0) -> dict:
    """Opciones de una foto (con los rivales de la foto o movidos por el usuario) y la decisión de la IA."""
    a = analizador()
    origen = np.array([s.ox, s.oy])
    rivales = np.asarray(rivales, float).reshape(-1, 2)
    opciones, altos = [], []
    for c in s.companeros:
        o = a.valorar(origen, c, rivales, s.companeros)
        o.pop("_variables")
        opciones.append(o)
        altos.append(valorar_alto(origen, np.asarray(c, float), rivales, s.companeros))
    xg = modelo_xg().tiro(origen, rivales)
    mejor = int(np.argmax([o["valor"] for o in opciones]))
    mejor_alto = int(np.argmax([o["valor"] for o in altos]))
    # la IA también puede jugar al espacio (dentro de lo que se ve en la foto)
    espacio = a.mejor_espacio(origen, s.companeros, rivales, envolvente(np.vstack([origen, s.companeros, rivales])))
    if espacio is not None:
        espacio.pop("_variables", None)
        espacio["receptor"] = int(np.linalg.norm(s.companeros - [espacio["x"], espacio["y"]], axis=1).argmin())
    # la IA elige lo que más vale: tirar, el mejor pase raso, el mejor por arriba o al espacio
    valores = {"tiro": xg, mejor: opciones[mejor]["valor"]}
    if altos[mejor_alto]["valor"] > valores[mejor]:
        valores[f"alto:{mejor_alto}"] = altos[mejor_alto]["valor"]
    # el espacio es experimental (el modelo aprendió de pases al pie y ahí es optimista): la IA solo lo
    # elige si supera a todo lo demás por el mismo margen con que se muestra en el análisis (0,01)
    if espacio is not None and espacio["valor"] > max(valores.values()) + MARGEN:
        valores["espacio"] = espacio["valor"]
    # La IA planifica (fantasma/plan.py): elige lo que más goles espera para el ataque completo,
    # sabiendo cuántos pases le quedan. Si no hay plan para el equipo, decide como antes (una jugada).
    grilla = plan.grillas().get(s.equipo)
    if grilla is not None:
        decision = plan.decidir(grilla, xg, s.companeros, [o["p_exito"] for o in opciones],
                                [o["p_exito"] for o in altos], pases)["accion"]
    else:
        decision = max(valores, key=valores.get)
    return {
        "partido": int(s.partido), "id": s.id, "equipo": s.equipo,
        "origen": [round(s.ox, 2), round(s.oy, 2)],
        "companeros": s.companeros.tolist(), "rivales": rivales.tolist(),
        "opciones": opciones, "altos": altos, "tiro": {"xg": round(xg, 3)}, "modelo": decision, "espacio": espacio,
        "jugador": getattr(s, "jugador", "") or "",
    }


def situacion(equipo: str, semilla: int, cerca: tuple[float, float] | None = None, pases: int = 0) -> dict:
    s = elegir(equipo, semilla, cerca)
    return evaluar(s, s.rivales, pases)


MOVIMIENTO_MAXIMO = 5.0  # m que puede moverse un defensor antes de que la IA decida (regla del juego)


def defender(id_situacion: str, rivales: list[list[float]], pases: int = 0) -> dict:
    """El usuario movió a sus defensores: la IA vuelve a decidir con las posiciones nuevas.
    Cada defensor puede moverse como mucho MOVIMIENTO_MAXIMO metros desde la foto real."""
    s = banco().loc[_por_id()[id_situacion]]
    nuevos = np.asarray(rivales, float).reshape(-1, 2)
    if len(nuevos) != len(s.rivales):
        raise ValueError("cantidad de defensores distinta")
    d = nuevos - s.rivales
    largo = np.linalg.norm(d, axis=1, keepdims=True)
    nuevos = s.rivales + d * np.minimum(1, MOVIMIENTO_MAXIMO / np.maximum(largo, 1e-9))
    nuevos = np.clip(nuevos, [0.5, 0.5], [104.5, 67.5])
    return evaluar(s, nuevos, pases)
