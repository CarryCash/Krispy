"""Entrena y evalúa el modelo de xG del juego (tiros de juego abierto con el pie).

Evaluación por partidos completos (GroupKFold), contra dos referencias: solo la distancia, y el xG
de StatsBomb (un modelo profesional con muchas más variables; no se espera igualarlo).
Uso: python entrenar_xg.py  → modelos/xg.json y modelos/evaluacion_xg.json
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from fantasma import datos
from fantasma.analisis import MODELOS
from fantasma.geometria import a_metros
from fantasma.xg import NOMBRES, ModeloXG, variables_extra, variables_tiro


def tiros():
    X, y, sb, grupos = [], [], [], []
    for t in datos.TORNEOS_XT:
        for mid in datos.partidos(t).match_id.astype(int):
            ev = datos.eventos(mid)
            s = ev[(ev.type == "Shot") & (ev.shot_type == "Open Play")
                   & ev.shot_body_part.isin(["Left Foot", "Right Foot"])]
            for r in s.itertuples():
                ff = r.shot_freeze_frame if isinstance(r.shot_freeze_frame, list) else []
                riv = [a_metros(j["location"][:2]) for j in ff if not j["teammate"]]
                X.append(variables_tiro(r.location, riv) + variables_extra(r.location, riv))
                y.append(int(r.shot_outcome == "Goal"))
                sb.append(r.shot_statsbomb_xg)
                grupos.append(mid)
    return np.array(X), np.array(y), np.array(sb), np.array(grupos)


def metricas(y, p):
    return {"auc": round(roc_auc_score(y, p), 3), "brier": round(brier_score_loss(y, p), 4),
            "log_loss": round(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)), 4), "media": round(float(p.mean()), 4)}


def main():
    X, y, sb, g = tiros()
    print(f"{len(np.unique(g))} partidos, {len(y)} tiros de juego abierto con el pie, {y.mean():.1%} goles")
    pred, solo_dist = np.zeros(len(y)), np.zeros(len(y))
    for tr, te in GroupKFold(5).split(X, y, g):
        pred[te] = ModeloXG().entrenar(X[tr], y[tr]).probabilidad(X[te])
        m = ModeloXG().entrenar(np.c_[X[tr, :1], np.zeros((len(tr), X.shape[1] - 1))], y[tr])
        solo_dist[te] = m.probabilidad(np.c_[X[te, :1], np.zeros((len(te), X.shape[1] - 1))])
    informe = {"tiros": int(len(y)), "partidos": int(len(np.unique(g))), "tasa_gol": round(float(y.mean()), 4),
               "tasa_constante": metricas(y, np.full(len(y), y.mean())),
               "solo_distancia": metricas(y, solo_dist), "modelo_juego": metricas(y, pred),
               "statsbomb_xg": metricas(y, sb)}
    d = np.exp(X[:, 0])
    informe["por_distancia"] = []
    for a, b in [(0, 11), (11, 18), (18, 25), (25, 30), (30, 35)]:
        m = (d >= a) & (d < b)
        informe["por_distancia"].append({"desde": a, "hasta": b, "tiros": int(m.sum()), "goles": round(float(y[m].mean()), 3),
                                         "modelo": round(float(pred[m].mean()), 3)})
        print(f"  {a:>2}-{b:<2} m: {m.sum():5} tiros · goles {y[m].mean():.3f} · modelo {pred[m].mean():.3f}")
    for k in ("tasa_constante", "solo_distancia", "modelo_juego", "statsbomb_xg"):
        print(f"  {k:16} {informe[k]}")
    final = ModeloXG().entrenar(X, y)
    final.guardar(MODELOS / "xg.json")
    informe["coeficientes"] = dict(zip(NOMBRES,
                                       np.round(final.coef, 3).tolist()))
    print("  coeficientes", informe["coeficientes"])
    (MODELOS / "evaluacion_xg.json").write_text(json.dumps(informe, indent=1))


if __name__ == "__main__":
    main()
