"""API del jugador fantasma.

Uso:  uvicorn api:app --reload --port 8000
"""
from __future__ import annotations

import hashlib
import random
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from fantasma import control as control_espacio
from fantasma import datos
from fantasma import juego
from fantasma.analisis import MARGEN, MODELOS, analizador, partido, posesion

@asynccontextmanager
async def _arranque(_app: FastAPI):
    analizador()  # carga los modelos una vez, antes de la primera petición
    yield


app = FastAPI(title="El jugador fantasma", lifespan=_arranque)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["GET"],
                   allow_headers=["*"])

EQUIPO = "Ecuador"


def _verificar(match_id: int) -> None:
    ids = datos.partidos_de(EQUIPO, datos.MUNDIAL_2022).match_id.astype(int).tolist()
    if match_id not in ids:
        raise HTTPException(404, "Partido no disponible")


def _partido_o_404(match_id: int) -> dict:
    _verificar(match_id)
    return partido(match_id)


def version_modelo() -> dict:
    """Huella de los archivos del modelo: cada número que da la API queda ligado a la versión
    que lo calculó (para comparar predicciones entre versiones más adelante)."""
    h = hashlib.sha256()
    archivos = [MODELOS / "pase.joblib", MODELOS / "xt.json", MODELOS / "pase_alto.joblib"]
    for a in archivos:
        h.update(a.read_bytes())
    fecha = max(a.stat().st_mtime for a in archivos)
    return {"id": h.hexdigest()[:10],
            "entrenado": datetime.fromtimestamp(fecha, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}


@app.get("/api/info")
def info():
    metricas = json.loads((MODELOS / "metricas.json").read_text())
    return {"equipo": EQUIPO, "margen": MARGEN, "metricas": metricas, "version": version_modelo()}


@app.get("/api/partidos")
def partidos():
    m = datos.partidos_de(EQUIPO, datos.MUNDIAL_2022)
    return [{"id": int(r.match_id), "fecha": str(r.match_date), "local": r.home_team,
             "visitante": r.away_team, "goles_local": int(r.home_score),
             "goles_visitante": int(r.away_score)} for r in m.itertuples()]


@app.get("/api/partidos/{match_id}/pases")
def pases(match_id: int, equipo: str = EQUIPO):
    """Lista corta de los pases de un equipo, para el panel lateral."""
    lista = [p for p in _partido_o_404(match_id).values() if p["equipo"] == equipo]
    return [{"id": p["id"], "periodo": p["periodo"], "minuto": p["minuto"],
             "segundo": p["segundo"], "jugador": p["jugador"], "receptor": p["receptor"],
             "completo": p["completo"], "destino": p["destino"], "valor_real": p["real"]["valor"],
             "valor_fantasma": p["fantasma"]["valor"] if p["fantasma"] else None,
             "ganancia": p["ganancia"]} for p in lista]


@app.get("/api/partidos/{match_id}/pases/{pase_id}")
def pase(match_id: int, pase_id: str):
    p = _partido_o_404(match_id).get(pase_id)
    if p is None:
        raise HTTPException(404, "Pase no encontrado")
    return p


@app.get("/api/partidos/{match_id}/pases/{pase_id}/control")
def control(match_id: int, pase_id: str):
    """Zonas de influencia en el momento del pase: quién llegaría primero a cada punto."""
    p = pase(match_id, pase_id)
    arr = lambda v: np.asarray(v, float).reshape(-1, 2)  # noqa: E731
    return control_espacio.mapa(p["origen"], arr(p["companeros"]), arr(p["rivales"]), arr(p["area_visible"]))


@app.get("/api/partidos/{match_id}/pases/{pase_id}/espacio")
def espacio(match_id: int, pase_id: str):
    """Mejor pase al espacio libre (experimental): un punto, no un compañero."""
    p = pase(match_id, pase_id)
    a = analizador()
    e = a.mejor_espacio(p["origen"], p["companeros"], p["rivales"], p["area_visible"])
    if e is None:
        return None
    rangos, _ = a.incertidumbre(e, e, False)
    return {k: v for k, v in e.items() if not k.startswith("_")} | {
        "p_rango": rangos[0], "ganancia": round(e["valor"] - p["real"]["valor"], 4)}


@app.get("/api/partidos/{match_id}/pases/{pase_id}/posesion")
def posesion_del_pase(match_id: int, pase_id: str):
    """La posesión completa de un pase, evento por evento, para reproducirla."""
    pase(match_id, pase_id)  # 404 si no existe
    return posesion(match_id, pase_id, EQUIPO)


@app.get("/api/juego/equipos")
def juego_equipos():
    """Selecciones jugables: las que tienen fotos 360 (Mundial 2022, Euro 2020 y Euro 2024)."""
    return juego.equipos()


@app.get("/api/juego/situacion")
def juego_situacion(equipo: str, semilla: int = 0, x: float | None = None, y: float | None = None, pases: int = 0):
    """Una foto real del equipo con el valor de cada opción y lo que haría el modelo.
    Con x, y: una foto real con el balón cerca de ese punto (para seguir la jugada)."""
    try:
        return juego.situacion(equipo, semilla, (x, y) if x is not None and y is not None else None, max(0, min(pases, 6)))
    except KeyError:
        raise HTTPException(404, "Selección sin datos")


class Defensa(BaseModel):
    id: str
    rivales: list[list[float]]
    pases: int = 0


@app.post("/api/juego/defender")
def juego_defender(d: Defensa):
    """El usuario movió defensores (máximo 5 m cada uno): la IA decide de nuevo con esas posiciones."""
    try:
        return juego.defender(d.id, d.rivales, max(0, min(d.pases, 6)))
    except KeyError:
        raise HTTPException(404, "Situación no encontrada")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/juego/valorar")
def juego_valorar(id: str, x: float, y: float):
    """Valor de un pase al espacio a un punto que tocó el usuario (experimental)."""
    try:
        return juego.valorar_punto(id, x, y)
    except KeyError:
        raise HTTPException(404, "Situación no encontrada")


@app.get("/api/juego/penales")
def juego_penales():
    """Penales reales de los torneos (StatsBomb) para la tanda de penales del juego."""
    return json.loads((MODELOS / "penales.json").read_text(encoding="utf-8"))


@app.get("/api/ranking")
def ranking():
    """Ranking de las 32 selecciones del Mundial 2022 (lo calcula ranking_mundial.py)."""
    archivo = MODELOS / "ranking_mundial.json"
    if not archivo.exists():
        raise HTTPException(404, "Falta correr python ranking_mundial.py")
    return json.loads(archivo.read_text(encoding="utf-8"))


@app.get("/api/reto")
def reto(semilla: int = 0, n: int = 10):
    """Jugadas para el modo "Tú decides": el usuario elige a quién pasar antes de ver la respuesta.

    Mezcla jugadas donde había una opción claramente mejor (confianza alta) con jugadas donde el
    jugador decidió bien, para que la respuesta no sea siempre "el jugador se equivocó". Solo
    jugadas con al menos 3 compañeros visibles, para que haya una elección de verdad.
    """
    con, sin = [], []
    for mid in datos.partidos_de(EQUIPO, datos.MUNDIAL_2022).match_id.astype(int):
        for p in partido(int(mid)).values():
            if p["equipo"] != EQUIPO or len(p["companeros"]) < 3 or p["confianza"] != "alta":
                continue
            item = {"partido": int(mid), "id": p["id"]}
            if p["fantasma"] and p["ganancia"] >= 0.02:
                con.append(item)
            elif not p["fantasma"] and p["real"]["valor"] > 0.005:
                sin.append(item)
    r = random.Random(semilla)
    k = min(round(n * 0.6), len(con))
    elegidas = r.sample(con, k) + r.sample(sin, min(n - k, len(sin)))
    r.shuffle(elegidas)
    return elegidas


@app.get("/api/partidos/{match_id}/goles")
def goles(match_id: int):
    """Goles del partido (para la línea de tiempo y el marcador en cada momento)."""
    _verificar(match_id)
    ev = datos.eventos(match_id)
    al = datos.alineaciones(match_id)
    apodo = {r.player_id: (r.player_nickname if isinstance(r.player_nickname, str) else r.player_name)
             for r in al.itertuples()}
    g = ev[((ev.type == "Shot") & (ev.shot_outcome == "Goal")) | (ev.type == "Own Goal For")]
    return [{"periodo": int(r.period), "minuto": int(r.minute), "segundo": int(r.second),
             "equipo": r.team, "jugador": apodo.get(r.player_id, r.player) if r.type == "Shot" else "Autogol"}
            for r in g.sort_values("index").itertuples()]


@app.get("/api/partidos/{match_id}/jugadores")
def jugadores(match_id: int, equipo: str = EQUIPO):
    por_jugador: dict[str, list] = {}
    for p in _partido_o_404(match_id).values():
        if p["equipo"] == equipo:
            por_jugador.setdefault(p["jugador"], []).append(p)
    filas = []
    for nombre, ps in por_jugador.items():
        g = np.array([p["ganancia"] for p in ps])
        filas.append({"jugador": nombre, "pases": len(ps), "completados": sum(p["completo"] for p in ps),
                      "fantasmas": int((g >= MARGEN).sum()), "ganancia_media": round(float(g.mean()), 4)})
    return sorted(filas, key=lambda f: -f["pases"])


@app.get("/api/xt")
def xt():
    return json.loads((MODELOS / "xt.json").read_text())


# en producción, la misma API sirve la interfaz ya compilada (frontend/dist)
DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="interfaz")


