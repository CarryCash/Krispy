"""Experimento: ¿mejora el xG del juego con presión y posición del arquero, o con boosting?

Solo variables que también se pueden medir en una foto 360 del juego (si no, el juego no podría
usarlas). La parte del cuerpo NO entra: el juego no sabe si el tiro sería de cabeza; el modelo ya se
entrena solo con tiros con el pie.

  base       logística, 5 variables (el modelo actual)
  presion    logística, + log(distancia al rival más cercano), rivales a menos de 3 m,
             distancia del arquero al centro del arco
  boosting   HistGradientBoosting (scikit-learn, sin dependencias nuevas) con las 8 variables

Validación por partidos completos (GroupKFold 5) y diferencias pareadas con bootstrap por partido.
Uso:  python experimento_xg.py   → modelos/experimento_xg.json
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from fantasma import datos
from fantasma.analisis import MODELOS
from fantasma.geometria import a_metros
from fantasma.xg import variables_tiro, variables_extra


def tiros():
    X, y, sb, g = [], [], [], []
    for t in datos.TORNEOS_XT:
        for mid in datos.partidos(t).match_id.astype(int):
            ev = datos.eventos(mid)
            s = ev[(ev.type == "Shot") & (ev.shot_type == "Open Play") & ev.shot_body_part.isin(["Left Foot", "Right Foot"])]
            for r in s.itertuples():
                ff = r.shot_freeze_frame if isinstance(r.shot_freeze_frame, list) else []
                riv = [a_metros(j["location"][:2]) for j in ff if not j["teammate"]]
                X.append(variables_tiro(r.location, riv) + variables_extra(r.location, riv))
                y.append(int(r.shot_outcome == "Goal")); sb.append(r.shot_statsbomb_xg); g.append(mid)
    return np.array(X), np.array(y), np.array(sb), np.array(g)


def modelos():
    return {
        "base": (lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)), slice(0, 5)),
        "presion": (lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)), slice(0, 8)),
        "boosting": (lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                                            min_samples_leaf=40, random_state=0), slice(0, 8)),
    }


def metricas(y, p):
    return {"auc": round(float(roc_auc_score(y, p)), 3), "brier": round(float(brier_score_loss(y, p)), 4),
            "log_loss": round(float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6))), 4)}


def main():
    X, y, sb, g = tiros()
    print(f"{len(y)} tiros, {len(np.unique(g))} partidos")
    pred = {k: np.zeros(len(y)) for k in modelos()}
    for tr, te in GroupKFold(5).split(X, y, g):
        for k, (hacer, cols) in modelos().items():
            pred[k][te] = hacer().fit(X[tr][:, cols], y[tr]).predict_proba(X[te][:, cols])[:, 1]
    res = {"tiros": int(len(y)), "modelos": {k: metricas(y, p) for k, p in pred.items()},
           "statsbomb_xg": metricas(y, sb)}
    # diferencias pareadas contra la base (bootstrap por partido)
    rng = np.random.default_rng(0)
    partidos = np.unique(g)
    filas = {m: np.flatnonzero(g == m) for m in partidos}
    ll = {k: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1))) for k, p in pred.items()}
    res["mejora_log_loss_vs_base"] = {}
    for k in ("presion", "boosting"):
        dif = ll["base"] - ll[k]  # positivo = mejor que la base
        bs = []
        for _ in range(1000):
            idx = np.concatenate([filas[m] for m in rng.choice(partidos, len(partidos))])
            bs.append(dif[idx].mean())
        res["mejora_log_loss_vs_base"][k] = [round(float(dif.mean()), 5), round(float(np.percentile(bs, 2.5)), 5),
                                             round(float(np.percentile(bs, 97.5)), 5)]
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(X[:, :8], y)
    res["coeficientes_presion"] = dict(zip(["log_distancia", "distancia", "angulo", "rivales_en_cono", "arquero_en_cono",
                                            "log_presion", "rivales_3m", "arquero_dist"], lr[-1].coef_[0].round(3).tolist()))
    print(json.dumps(res, indent=1))
    (MODELOS / "experimento_xg.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
