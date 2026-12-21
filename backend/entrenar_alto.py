"""Modelo de pase POR ARRIBA (bombeado) para el juego.

StatsBomb marca la altura de cada pase (`pass_height`: Ground, Low, High). Un pase alto pasa por
encima de los rivales de la línea, así que la probabilidad de que llegue depende de otras cosas que
un pase raso. Aquí se entrena el mismo modelo (mismas 7 variables, calibración isotónica) solo con
pases altos, y se compara, en partidos que no vio, contra usar el modelo general con esos pases.

Mismo sesgo que el modelo general: aprende de pases que alguien eligió dar por arriba.

Uso:  python entrenar_alto.py   → modelos/pase_alto.joblib y modelos/evaluacion_alto.json
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold

from entrenar import ids
from evaluar import cargar_tabla
from fantasma import datos
from fantasma.analisis import MODELOS, pases_con_foto
from fantasma.modelo_pase import VARIABLES, ModeloPase


def alturas() -> np.ndarray:
    """La altura de cada pase, en el mismo orden que la tabla de entrenamiento (entrenar.tabla_pases)."""
    out = []
    for mid in ids(datos.TORNEOS_360):
        ev, fr = datos.eventos(mid), datos.frames_360(mid)
        out.extend(pases_con_foto(ev, fr).pass_height.fillna("Ground Pass").tolist())
    return np.array(out)


def metricas(y, p) -> dict:
    return {"auc": round(float(roc_auc_score(y, p)), 3), "brier": round(float(brier_score_loss(y, p)), 4),
            "log_loss": round(float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6))), 4),
            "predicho": round(float(p.mean()), 3), "real": round(float(y.mean()), 3)}


def main() -> None:
    t = cargar_tabla()
    h = alturas()
    assert len(h) == len(t), "la tabla cacheada no coincide con los pases: borra data/tabla_pases.pkl"
    X, y, g = t.iloc[:, :7].to_numpy(float), t.completo.to_numpy(), t.partido.to_numpy()
    alto = h == "High Pass"
    print(f"Pases altos: {alto.sum():,} de {len(y):,} ({alto.mean():.0%}); llegan {y[alto].mean():.0%} (rasos {y[~alto].mean():.0%})")

    # validación por partido: el modelo general y el de pases altos, evaluados en los pases altos
    p_general, p_alto = np.zeros(len(y)), np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        p_general[te] = ModeloPase().entrenar(X[tr], y[tr], g[tr]).probabilidad(X[te])
        tra = tr[alto[tr]]
        p_alto[te] = ModeloPase().entrenar(X[tra], y[tra], g[tra]).probabilidad(X[te])
    res = {
        "pases_altos": int(alto.sum()), "pases": int(len(y)), "partidos": int(len(np.unique(g))),
        "en_pases_altos": {"modelo_general": metricas(y[alto], p_general[alto]),
                           "modelo_alto": metricas(y[alto], p_alto[alto]),
                           "tasa_base": metricas(y[alto], np.full(alto.sum(), y[alto].mean()))},
    }
    # curva de calibración fuera de muestra (por partido) en pases altos: da el ± del análisis
    from evaluar import calibracion
    _, curva = calibracion(y[alto], p_alto[alto])
    res["calibracion"] = curva
    final = ModeloPase().entrenar(X[alto], y[alto], g[alto]).remuestrear(X[alto], y[alto], g[alto])
    general = ModeloPase().entrenar(X, y)
    res["coeficientes"] = {n: {"general": round(float(a), 3), "alto": round(float(b), 3)}
                           for (n, _), a, b in zip(VARIABLES, general.pipeline[-1].coef_[0], final.pipeline[-1].coef_[0])}
    final.guardar(MODELOS / "pase_alto.joblib")
    (MODELOS / "evaluacion_alto.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
