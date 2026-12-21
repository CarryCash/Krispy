"""Evaluación rigurosa del modelo de pase.

Responde: ¿el modelo generaliza a partidos que nunca vio, y es mejor que algo simple?

- Siempre se separa por partidos completos (nunca hay pases del mismo partido en
  entrenamiento y prueba).
- Se compara contra dos referencias: la tasa de pases completos (sin modelo) y una
  regresión con solo el largo del pase.
- Tres pruebas: validación cruzada por partido, validación temporal (entrena con la
  Euro 2020 y el Mundial 2022, prueba con la Euro 2024) y los partidos de Ecuador.
- Métricas: AUC, Brier, log loss, precisión y recall para detectar pases que fallan,
  y calibración (si dice 70%, ¿se completa el 70%?).

Uso:  python evaluar.py      (guarda modelos/evaluacion.json)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (brier_score_loss, log_loss, precision_score, recall_score,
                             roc_auc_score)
from sklearn.model_selection import GroupKFold

from entrenar import tabla_pases
from fantasma import datos
from fantasma.analisis import MODELOS
from fantasma.modelo_pase import ModeloPase

CACHE = datos.CARPETA / "tabla_pases.pkl"


class TasaBase:
    """Sin modelo: a todos los pases les da la misma probabilidad (la tasa de entrenamiento)."""
    def entrenar(self, X, y, grupos=None):
        self.p = y.mean()
        return self

    def probabilidad(self, X):
        return np.full(len(X), self.p)


class SoloLargo:
    """Modelo estadístico básico: solo el largo del pase."""
    def entrenar(self, X, y, grupos=None):
        self.m = LogisticRegression().fit(np.log1p(X[:, [0]]), y)
        return self

    def probabilidad(self, X):
        return self.m.predict_proba(np.log1p(X[:, [0]]))[:, 1]


class SinCalibrar(ModeloPase):
    def __init__(self):
        super().__init__(calibrar=False)


MODELOS_A_COMPARAR = {
    "Sin modelo (tasa base)": TasaBase,
    "Solo el largo del pase": SoloLargo,
    "Modelo sin calibrar": SinCalibrar,
    "Modelo calibrado (el que usa la app)": ModeloPase,
}


def cargar_tabla() -> pd.DataFrame:
    if CACHE.exists():
        return pd.read_pickle(CACHE)
    X, y, grupos = tabla_pases()
    torneo_de = {int(m): f"{t[0]}_{t[1]}" for t in datos.TORNEOS_360
                 for m in datos.partidos(t).match_id}
    t = pd.DataFrame(X, columns=["largo", "linea", "receptor", "en_linea", "cerca", "avance", "control"])
    t["completo"], t["partido"] = y, grupos
    t["torneo"] = t.partido.map(torneo_de)
    t.to_pickle(CACHE)
    return t


def calibracion(y, p, cortes=10) -> tuple[float, list[dict]]:
    """Agrupa por probabilidad predicha y compara con lo que pasó de verdad."""
    if np.ptp(p) == 0:  # predicción constante: un solo grupo
        return float(abs(p[0] - y.mean())), [{"predicho": round(float(p[0]), 3),
                                               "real": round(float(y.mean()), 3), "n": int(len(y))}]
    bins = pd.qcut(p, cortes, duplicates="drop")
    tabla = pd.DataFrame({"y": y, "p": p, "bin": bins}).groupby("bin", observed=True).agg(
        predicho=("p", "mean"), real=("y", "mean"), n=("y", "size"))
    ece = float((tabla.n * (tabla.predicho - tabla.real).abs()).sum() / tabla.n.sum())
    return ece, [{"predicho": round(r.predicho, 3), "real": round(r.real, 3), "n": int(r.n)}
                 for r in tabla.itertuples()]


def metricas(y, p) -> dict:
    # La clase que interesa detectar es el pase que FALLA: es lo que vuelve útil al fantasma.
    falla, p_falla = 1 - y, 1 - p
    pred_falla = (p_falla >= 0.5).astype(int)
    ece, _ = calibracion(y, p)
    return {
        "auc": round(roc_auc_score(y, p), 3) if len(np.unique(p)) > 1 else 0.5,
        "brier": round(brier_score_loss(y, p), 4),
        "log_loss": round(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)), 4),
        "precision_falla": round(precision_score(falla, pred_falla, zero_division=0), 3),
        "recall_falla": round(recall_score(falla, pred_falla, zero_division=0), 3),
        "error_calibracion": round(ece, 4),
    }


def evaluar(t: pd.DataFrame, entrenar_idx, probar_idx) -> dict:
    X, y, g = t.iloc[:, :7].to_numpy(float), t.completo.to_numpy(), t.partido.to_numpy()
    out = {}
    for nombre, clase in MODELOS_A_COMPARAR.items():
        p = clase().entrenar(X[entrenar_idx], y[entrenar_idx], g[entrenar_idx]).probabilidad(X[probar_idx])
        out[nombre] = metricas(y[probar_idx], p)
    return out


def main() -> None:
    t = cargar_tabla()
    X, y, g = t.iloc[:, :7].to_numpy(float), t.completo.to_numpy(), t.partido.to_numpy()
    print(f"{t.partido.nunique()} partidos, {len(t):,} pases, {y.mean():.1%} completados\n")
    resultados = {}

    # 1) validación cruzada por partido: se juntan las predicciones de los 5 bloques
    preds = {n: np.zeros(len(y)) for n in MODELOS_A_COMPARAR}
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        assert not set(g[tr]) & set(g[te])  # ningún partido en los dos lados
        for nombre, clase in MODELOS_A_COMPARAR.items():
            preds[nombre][te] = clase().entrenar(X[tr], y[tr], g[tr]).probabilidad(X[te])
    resultados["Validación cruzada por partido (5 bloques)"] = {
        n: metricas(y, p) for n, p in preds.items()}

    # 2) validación temporal: pasado -> futuro
    euro24 = f"{datos.EURO_2024[0]}_{datos.EURO_2024[1]}"
    prueba = (t.torneo == euro24).to_numpy()
    resultados["Temporal: entrena Euro 2020 + Mundial 2022, prueba Euro 2024"] = evaluar(
        t, ~prueba, prueba)

    # 3) Ecuador, sin haber visto sus partidos
    ecu = datos.partidos_de("Ecuador", datos.MUNDIAL_2022).match_id.astype(int).tolist()
    es_ecu = np.isin(g, ecu)
    resultados["Partidos de Ecuador (no vistos al entrenar)"] = evaluar(t, ~es_ecu, es_ecu)

    # calibración del modelo en la prueba temporal, para graficar
    m = ModeloPase().entrenar(X[~prueba], y[~prueba], g[~prueba])
    _, curva = calibracion(y[prueba], m.probabilidad(X[prueba]))
    _, curva_sin = calibracion(y[prueba], m.probabilidad_sin_calibrar(X[prueba]))

    for prueba_nombre, por_modelo in resultados.items():
        print(prueba_nombre)
        print(pd.DataFrame(por_modelo).T.to_string(), "\n")
    print("Calibración (prueba temporal): predicho vs. real")
    print(pd.DataFrame({"sin_calibrar": [c["predicho"] for c in curva_sin],
                        "real_sin": [c["real"] for c in curva_sin]}).to_string(index=False))
    print(pd.DataFrame(curva).to_string(index=False))

    (MODELOS / "evaluacion.json").write_text(json.dumps(
        {"pruebas": resultados, "calibracion_temporal": curva, "calibracion_temporal_sin_calibrar": curva_sin,
         "partidos": int(t.partido.nunique()), "pases": int(len(t))},
        indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nGuardado en modelos/evaluacion.json")


if __name__ == "__main__":
    main()
