"""Validación del fantasma: ¿lo que el modelo llama "mejor decisión" lleva a más peligro real?

El modelo de pase ya está validado (¿predice si el pase llega?). Esto valida otra cosa:
si el VALOR que el sistema le da a una decisión se relaciona con lo que pasa después.

Resultado que se mide en cada pase (no lo usa ningún modelo propio, es el xG de StatsBomb):
    xG neto = xG de los tiros del mismo equipo en lo que queda de la posesión
            − xG de los tiros del rival en la posesión siguiente, si el balón cambió de equipo

Preguntas:
1. A igual situación (zona de origen, valor de la mejor opción disponible), ¿los pases que
   el sistema valora más terminan con más xG neto?
2. ¿Qué versión del valor lo predice mejor? Solo xT del destino (sin modelo de pase),
   sin riesgo, con riesgo sin calibrar, con riesgo calibrado.
3. ¿Los pases marcados con fantasma terminan peor que los demás en situaciones parecidas?
   ¿Con qué margen la diferencia es más clara?

Honestidad: todo se calcula fuera de muestra. Los partidos se dividen en 5 bloques; los
valores de un bloque salen de modelos (pase y xT) entrenados sin ese bloque. Los
intervalos de confianza se calculan remuestreando partidos completos (bootstrap por
partido), porque los pases de un mismo partido no son independientes.

Uso:  python validar_fantasma.py      (guarda modelos/validacion_fantasma.json)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from fantasma import datos
from fantasma.analisis import MARGEN, MODELOS, pases_con_foto
from fantasma.geometria import (ANCHO, LARGO, destino_intentado, espejo, punto_de_perdida,
                                separar_foto)
from fantasma.modelo_pase import ModeloPase, variables
from fantasma.xt import ExpectedThreat

CACHE = datos.CARPETA / "validacion_base.pkl"
VERSIONES = {
    "xt_destino": "Solo xT del destino (sin modelo de pase)",
    "sin_riesgo": "P(llega) × xT, sin calibrar, sin riesgo",
    "con_riesgo_crudo": "Con riesgo, sin calibrar",
    "con_riesgo_calibrado": "Con riesgo, calibrado (la app actual)",
}
MARGENES = [0.0, 0.005, 0.01, 0.02, 0.03, 0.05]
RNG = np.random.default_rng(7)


# --- 1. Datos: un registro por pase con sus opciones y el resultado --------------------

def resultado_xg(ev: pd.DataFrame) -> dict[str, float]:
    """xG neto después de cada evento, por id de evento."""
    tiros = ev[ev.type == "Shot"]
    xg_pos = tiros.groupby(["possession", "team"]).shot_statsbomb_xg.sum()
    equipo_pos = ev.groupby("possession").possession_team.first()
    out = {}
    pases = ev[ev.type == "Pass"]
    for p in pases.itertuples():
        # xG propio en lo que queda de la posesión (tiros posteriores al pase)
        resto = tiros[(tiros.possession == p.possession) & (tiros.team == p.team)
                      & (tiros["index"] > p.index)]
        propio = float(resto.shot_statsbomb_xg.sum())
        sig = p.possession + 1
        rival = 0.0
        if sig in equipo_pos.index and equipo_pos[sig] != p.team:
            rival = float(xg_pos.get((sig, equipo_pos[sig]), 0.0))
        out[p.id] = propio - rival
    return out


def construir_base() -> pd.DataFrame:
    if CACHE.exists():
        return pd.read_pickle(CACHE)
    filas = []
    ids = [int(m) for t in datos.TORNEOS_360 for m in datos.partidos(t).match_id]
    for n, mid in enumerate(ids, 1):
        ev, fr = datos.eventos(mid), datos.frames_360(mid)
        fotos = {k: g for k, g in fr.groupby("id")}
        res = resultado_xg(ev)
        for p in pases_con_foto(ev, fr).itertuples():
            comp, riv = separar_foto(fotos[p.id])
            if len(comp) == 0:
                continue
            real = destino_intentado(p.location, p.pass_end_location, p.completo, comp)
            filas.append({
                "partido": mid, "id": p.id, "equipo": p.team, "completo": bool(p.completo),
                "origen": np.asarray(p.location, float), "real": real,
                "opciones": comp, "rivales": riv,
                "x_real": variables(p.location, real, riv, comp),
                "x_opciones": [variables(p.location, c, riv, comp) for c in comp],
                "resultado": res.get(p.id, 0.0),
            })
        if n % 20 == 0:
            print(f"  base: {n}/{len(ids)} partidos", flush=True)
    base = pd.DataFrame(filas)
    base.to_pickle(CACHE)
    return base


# --- 2. Valores fuera de muestra ----------------------------------------------------------

def valores_bloque(b: pd.DataFrame, crudo: ModeloPase, calibrado: ModeloPase,
                   xt: ExpectedThreat) -> pd.DataFrame:
    """Valor del pase real y de la mejor opción, en las cuatro versiones."""
    # todas las probabilidades del bloque de una vez (mucho más rápido que pase por pase)
    filas_x = [x for r in b.itertuples() for x in [r.x_real, *r.x_opciones]]
    X = np.asarray(filas_x, float)
    p_crudo, p_cal = crudo.probabilidad(X), calibrado.probabilidad(X)
    out, k = [], 0
    for r in b.itertuples():
        destinos = [r.real, *r.opciones]
        n = len(destinos)
        pc, pk = p_crudo[k:k + n], p_cal[k:k + n]
        k += n
        v = np.array([xt.valor(d) for d in destinos])
        rival = np.array([xt.valor(espejo(punto_de_perdida(r.origen, d, r.rivales)))
                          for d in destinos])
        versiones = {
            "xt_destino": v,
            "sin_riesgo": pc * v,
            "con_riesgo_crudo": pc * v - (1 - pc) * rival,
            "con_riesgo_calibrado": pk * v - (1 - pk) * rival,
        }
        fila = {"id": r.id, "partido": r.partido, "equipo": r.equipo, "resultado": r.resultado,
                "xt_origen": xt.valor(r.origen), "zona": zona(r.origen), "p_real_cal": pk[0]}
        for nombre, val in versiones.items():
            fila[f"real_{nombre}"] = val[0]
            fila[f"mejor_{nombre}"] = val[1:].max()
            fila[f"p_mejor_{nombre}"] = pk[1:][val[1:].argmax()]
        out.append(fila)
    return pd.DataFrame(out)


def zona(p) -> int:
    """Zona de origen en una grilla de 6 x 3 (para comparar situaciones parecidas)."""
    i = int(np.clip(p[0] / LARGO * 6, 0, 5))
    j = int(np.clip(p[1] / ANCHO * 3, 0, 2))
    return i * 3 + j


def calcular_valores(base: pd.DataFrame) -> pd.DataFrame:
    # xT necesita eventos; se cargan una vez (la Copa América nunca se evalúa: siempre entrena)
    ids_xt = [int(m) for t in datos.TORNEOS_XT for m in datos.partidos(t).match_id]
    eventos = {mid: datos.eventos(mid) for mid in ids_xt}
    partidos = base.partido.to_numpy()
    X_ent = np.asarray(base.x_real.tolist(), float)
    y_ent = base.completo.to_numpy().astype(int)
    bloques = []
    for f, (tr, te) in enumerate(GroupKFold(n_splits=5).split(X_ent, y_ent, partidos), 1):
        vistos = set(partidos[te])
        crudo = ModeloPase(calibrar=False).entrenar(X_ent[tr], y_ent[tr])
        calibrado = ModeloPase().entrenar(X_ent[tr], y_ent[tr], partidos[tr])
        xt = ExpectedThreat.entrenar(pd.concat([e for m, e in eventos.items() if m not in vistos],
                                               ignore_index=True))
        bloques.append(valores_bloque(base.iloc[te], crudo, calibrado, xt))
        print(f"  bloque {f}/5 listo", flush=True)
    return pd.concat(bloques, ignore_index=True)


# --- 3. Pruebas ----------------------------------------------------------------------------

def residuo(y: np.ndarray, controles: np.ndarray) -> np.ndarray:
    """Lo que queda de y después de quitarle lo que explican los controles (mínimos cuadrados)."""
    beta, *_ = np.linalg.lstsq(controles, y, rcond=None)
    return y - controles @ beta


def controles(d: pd.DataFrame, version: str) -> np.ndarray:
    zonas = pd.get_dummies(d.zona).to_numpy(float)
    return np.column_stack([zonas, d.xt_origen, d[f"mejor_{version}"]])


def efecto_parcial(d: pd.DataFrame, version: str) -> float:
    """Correlación entre el valor del pase real y el xG neto, a igual situación."""
    C = controles(d, version)
    a = residuo(d[f"real_{version}"].to_numpy(float), C)
    b = residuo(d.resultado.to_numpy(float), C)
    return float(np.corrcoef(a, b)[0, 1])


def diferencia_fantasma(d: pd.DataFrame, version: str, margen: float) -> tuple[float, float]:
    """xG neto medio de pases CON fantasma menos SIN fantasma, comparando dentro de grupos
    con la misma zona y un valor parecido de la mejor opción. Devuelve (diferencia, % con fantasma)."""
    con = (d[f"mejor_{version}"] - d[f"real_{version}"]) >= margen
    nivel = pd.qcut(d[f"mejor_{version}"].rank(method="first"), 5, labels=False)
    g = pd.DataFrame({"y": d.resultado, "con": con, "grupo": d.zona * 10 + nivel})
    medias = g.groupby(["grupo", "con"]).y.agg(["mean", "size"]).unstack()
    medias = medias.dropna()
    if medias.empty:
        return float("nan"), float(con.mean())
    peso = medias[("size", True)]
    dif = (medias[("mean", True)] - medias[("mean", False)])
    return float((dif * peso).sum() / peso.sum()), float(con.mean())


def bootstrap(d: pd.DataFrame, fn, n: int = 300) -> tuple[float, float, float]:
    """Estimación y su intervalo del 95%, remuestreando partidos completos."""
    partidos = d.partido.unique()
    por_partido = {m: g for m, g in d.groupby("partido")}
    valores = []
    for _ in range(n):
        elegidos = RNG.choice(partidos, size=len(partidos), replace=True)
        valores.append(fn(pd.concat([por_partido[m] for m in elegidos], ignore_index=True)))
    v = np.array(valores, float)
    return float(fn(d)), float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))


def por_equipo(d: pd.DataFrame, version: str) -> dict:
    """Nivel equipo-partido: ¿los que dejan menos valor en la mesa generan más xG neto?"""
    d = d.assign(perdido=(d[f"mejor_{version}"] - d[f"real_{version}"]).clip(lower=0))
    t = d.groupby(["partido", "equipo"]).agg(perdido=("perdido", "mean"),
                                             xg_neto=("resultado", "sum"),
                                             zona_media=("xt_origen", "mean")).reset_index()
    a = residuo(t.perdido.to_numpy(), np.column_stack([np.ones(len(t)), t.zona_media]))
    b = residuo(t.xg_neto.to_numpy(), np.column_stack([np.ones(len(t)), t.zona_media]))
    return {"equipos_partido": int(len(t)), "correlacion_parcial": round(float(np.corrcoef(a, b)[0, 1]), 3)}


def main() -> None:
    print("Construyendo la base de pases...")
    base = construir_base()
    print(f"{base.partido.nunique()} partidos, {len(base):,} pases con opciones")
    print("Calculando valores fuera de muestra...")
    d = calcular_valores(base)
    d.to_pickle(datos.CARPETA / "validacion_valores.pkl")
    print(f"xG neto medio por pase: {d.resultado.mean():.4f}\n")

    informe = {"partidos": int(d.partido.nunique()), "pases": int(len(d)), "versiones": {}}

    print("1-2. Correlación parcial entre el valor del pase real y el xG neto (a igual situación)")
    for v, nombre in VERSIONES.items():
        est, lo, hi = bootstrap(d, lambda x, v=v: efecto_parcial(x, v))
        informe["versiones"][v] = {"nombre": nombre, "correlacion_parcial": [round(est, 4),
                                                                              round(lo, 4), round(hi, 4)]}
        print(f"  {nombre:45} {est:+.4f}  [IC95 {lo:+.4f}, {hi:+.4f}]")

    print("\n3. xG neto: pases con fantasma menos pases sin fantasma (situaciones comparables)")
    for v in ("con_riesgo_crudo", "con_riesgo_calibrado"):
        informe["versiones"][v]["margenes"] = {}
        print(f"  {VERSIONES[v]}")
        for m in MARGENES:
            est, lo, hi = bootstrap(d, lambda x, v=v, m=m: diferencia_fantasma(x, v, m)[0], n=200)
            pct = diferencia_fantasma(d, v, m)[1]
            informe["versiones"][v]["margenes"][str(m)] = {
                "diferencia": [round(est, 4), round(lo, 4), round(hi, 4)], "pct_con_fantasma": round(pct, 3)}
            print(f"    margen {m:<5} → {est:+.4f} [IC95 {lo:+.4f}, {hi:+.4f}] · {pct:5.1%} de pases con fantasma")
        g = d[(d[f"mejor_{v}"] - d[f"real_{v}"]) >= MARGEN]
        riesgosos = float((g[f"p_mejor_{v}"] < 0.6).mean())
        informe["versiones"][v]["fantasmas_menos_60"] = round(riesgosos, 3)
        print(f"    con el margen actual ({MARGEN}): {riesgosos:.0%} de los fantasmas tienen <60% de llegar")

    print("\nNivel equipo-partido (controlando la zona media):")
    for v in ("con_riesgo_crudo", "con_riesgo_calibrado"):
        r = por_equipo(d, v)
        informe["versiones"][v]["por_equipo"] = r
        print(f"  {VERSIONES[v]:45} correlación entre valor perdido y xG neto: {r['correlacion_parcial']:+.3f} "
              f"({r['equipos_partido']} equipos-partido)")

    (MODELOS / "validacion_fantasma.json").write_text(json.dumps(informe, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    print("\nGuardado en modelos/validacion_fantasma.json")


if __name__ == "__main__":
    main()
