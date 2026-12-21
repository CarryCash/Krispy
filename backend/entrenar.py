"""Entrena el valor de zona (xT) y el modelo de pase, y guarda todo en modelos/.

Uso:  python entrenar.py
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from fantasma import datos
from fantasma.analisis import MODELOS, pases_con_foto
from fantasma.geometria import destino_intentado, separar_foto
from fantasma.modelo_pase import ModeloPase, variables
from fantasma.xt import ExpectedThreat

MODELOS.mkdir(exist_ok=True)


def ids(torneos):
    return [int(m) for t in torneos for m in datos.partidos(t).match_id]


def entrenar_xt() -> ExpectedThreat:
    ev = pd.concat([datos.eventos(m) for m in ids(datos.TORNEOS_XT)], ignore_index=True)
    print(f"xT: {ev.match_id.nunique()} partidos, {len(ev):,} eventos")
    xt = ExpectedThreat.entrenar(ev)
    xt.guardar(MODELOS / "xt.json")
    return xt


def tabla_pases() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X, y, grupos = [], [], []
    for mid in ids(datos.TORNEOS_360):
        ev, fr = datos.eventos(mid), datos.frames_360(mid)
        fotos = {k: g for k, g in fr.groupby("id")}
        for p in pases_con_foto(ev, fr).itertuples():
            comp, riv = separar_foto(fotos[p.id])
            d = destino_intentado(p.location, p.pass_end_location, p.completo, comp)
            X.append(variables(p.location, d, riv, comp))
            y.append(int(p.completo))
            grupos.append(mid)
    return np.array(X), np.array(y), np.array(grupos)


def main() -> None:
    entrenar_xt()
    X, y, grupos = tabla_pases()
    print(f"Modelo de pase: {len(np.unique(grupos))} partidos, {len(y):,} pases, "
          f"{y.mean():.0%} completados")

    # validación por partido: nunca se evalúa con un partido usado para entrenar
    pred = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, grupos):
        pred[te] = ModeloPase().entrenar(X[tr], y[tr], grupos[tr]).probabilidad(X[te])
    auc, brier = roc_auc_score(y, pred), brier_score_loss(y, pred)
    print(f"AUC por partido: {auc:.3f} · Brier: {brier:.3f} (base: {y.mean() * (1 - y.mean()):.3f})")

    # prueba aparte: los partidos de Ecuador del Mundial, sin entrenar con ellos
    ecuador = datos.partidos_de("Ecuador", datos.MUNDIAL_2022).match_id.astype(int).tolist()
    es_ecu = np.isin(grupos, ecuador)
    m = ModeloPase().entrenar(X[~es_ecu], y[~es_ecu], grupos[~es_ecu])
    auc_ecu = roc_auc_score(y[es_ecu], m.probabilidad(X[es_ecu]))
    print(f"AUC en los partidos de Ecuador (sin verlos al entrenar): {auc_ecu:.3f}")

    # modelo final + 30 versiones remuestreadas por partido para los rangos de incertidumbre
    ModeloPase().entrenar(X, y, grupos).remuestrear(X, y, grupos).guardar(MODELOS / "pase.joblib")
    (MODELOS / "metricas.json").write_text(json.dumps({
        "partidos_entrenamiento": int(len(np.unique(grupos))), "pases": int(len(y)),
        "auc_por_partido": round(auc, 3), "brier": round(brier, 4),
        "brier_base": round(float(y.mean() * (1 - y.mean())), 4),
        "auc_ecuador": round(auc_ecu, 3),
    }, indent=2))
    print("Listo: modelos/xt.json, modelos/pase.joblib, modelos/metricas.json")


if __name__ == "__main__":
    main()
