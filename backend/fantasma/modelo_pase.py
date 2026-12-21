"""Probabilidad de que un pase llegue, según dónde están los rivales."""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from .control import control
from .geometria import distancia_a_segmento

VARIABLES = [
    ("largo", "Largo del pase (m)"),
    ("linea", "Rival más cerca de la línea del pase (m)"),
    ("receptor", "Rival más cerca del receptor (m)"),
    ("en_linea", "Rivales a menos de 3 m de la línea"),
    ("cerca_receptor", "Rivales a menos de 5 m del receptor"),
    ("avance", "Avance hacia el arco (m)"),
    ("control", "Control del espacio en el destino (0 a 1)"),
]
TOPE = 30.0


def variables(inicio, destino, rivales: np.ndarray, companeros: np.ndarray) -> list[float]:
    """Variables de un pase. `companeros` son los compañeros visibles (sin el pasador):
    se usan para las zonas de influencia (quién llegaría primero al destino)."""
    s, d = np.asarray(inicio, float), np.asarray(destino, float)
    largo = float(np.linalg.norm(d - s))
    if len(rivales) == 0:
        linea, receptor, en_linea, cerca = TOPE, TOPE, 0, 0
    else:
        dl = distancia_a_segmento(rivales, s, d)
        dr = np.linalg.norm(rivales - d, axis=1)
        linea, receptor = min(float(dl.min()), TOPE), min(float(dr.min()), TOPE)
        en_linea, cerca = int((dl < 3).sum()), int((dr < 5).sum())
    dominio = float(control(d, s, np.asarray(companeros, float).reshape(-1, 2), np.asarray(rivales, float).reshape(-1, 2))[0])
    return [largo, linea, receptor, en_linea, cerca, float(d[0] - s[0]), dominio]


def variables_lote(inicio, destinos, rivales: np.ndarray, companeros: np.ndarray) -> np.ndarray:
    """Lo mismo que `variables`, para muchos destinos a la vez (n, 7). Se usa para evaluar
    puntos de espacio libre: hacerlo punto por punto sería demasiado lento."""
    s = np.asarray(inicio, float)
    D = np.atleast_2d(np.asarray(destinos, float))
    riv = np.asarray(rivales, float).reshape(-1, 2)
    comp = np.asarray(companeros, float).reshape(-1, 2)
    largo = np.linalg.norm(D - s, axis=1)
    n = len(D)
    if len(riv) == 0:
        linea = receptor = np.full(n, TOPE)
        en_linea = cerca = np.zeros(n)
    else:
        ab = D - s                                            # (n, 2)
        ap = riv[:, None, :] - s                              # (r, 1, 2)
        t = np.clip((ap * ab[None]).sum(-1) / np.maximum((ab ** 2).sum(-1), 1e-9)[None], 0, 1)
        dl = np.linalg.norm(ap - t[..., None] * ab[None], axis=2)   # (r, n)
        dr = np.linalg.norm(riv[:, None, :] - D[None], axis=2)      # (r, n)
        linea, receptor = np.minimum(dl.min(0), TOPE), np.minimum(dr.min(0), TOPE)
        en_linea, cerca = (dl < 3).sum(0), (dr < 5).sum(0)
    dominio = control(D, s, comp, riv)
    return np.column_stack([largo, linea, receptor, en_linea, cerca, D[:, 0] - s[0], dominio]).astype(float)


def transformar(X):
    """Logaritmo en largo y distancias: pasar de 0,1 m a 1 m de un rival importa mucho más
    que pasar de 10 m a 11 m. Sin esto, el modelo es demasiado optimista con rivales encima."""
    X = np.array(X, dtype=float, ndmin=2).copy()
    X[:, 0] = np.log(X[:, 0] + 1)
    X[:, 1] = np.log(X[:, 1] + 0.3)
    X[:, 2] = np.log(X[:, 2] + 0.3)
    return X


class ModeloPase:
    """Regresión logística + calibración isotónica opcional.

    La calibración corrige que el modelo sea pesimista en los extremos (decía 96% donde
    pasaba el 99%). Se ajusta con predicciones fuera de muestra, agrupadas por partido,
    para no calibrar con datos que el modelo ya vio.
    """

    def __init__(self, pipeline=None, calibrador=None, calibrar: bool = True, remuestreos=None):
        self.pipeline = pipeline or make_pipeline(FunctionTransformer(transformar), StandardScaler(),
                                                  LogisticRegression(max_iter=1000))
        self.calibrador = calibrador
        self.calibrar = calibrar
        self.remuestreos = remuestreos or []

    def entrenar(self, X: np.ndarray, y: np.ndarray, grupos=None) -> "ModeloPase":
        X, y = np.asarray(X, float), np.asarray(y)
        if self.calibrar and grupos is not None and len(np.unique(grupos)) >= 3:
            fuera = np.zeros(len(y))
            for tr, te in GroupKFold(n_splits=min(5, len(np.unique(grupos)))).split(X, y, grupos):
                fuera[te] = clone(self.pipeline).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
            self.calibrador = IsotonicRegression(out_of_bounds="clip", y_min=0.001, y_max=0.999)
            self.calibrador.fit(fuera, y)
        self.pipeline.fit(X, y)
        return self

    def probabilidad_sin_calibrar(self, X) -> np.ndarray:
        return self.pipeline.predict_proba(np.atleast_2d(X))[:, 1]

    def probabilidad(self, X) -> np.ndarray:
        p = self.probabilidad_sin_calibrar(X)
        return self.calibrador.predict(p) if self.calibrador is not None else p

    def remuestrear(self, X, y, grupos, n: int = 30, semilla: int = 0) -> "ModeloPase":
        """Incertidumbre del modelo: n versiones entrenadas con partidos remuestreados
        (bootstrap por partido, porque los pases de un partido no son independientes).

        Mide cuánto cambiaría la probabilidad con otros partidos de entrenamiento. NO mide
        lo que la foto no muestra (jugadores fuera de cámara, velocidades): eso es aparte.
        """
        X, y, grupos = np.asarray(X, float), np.asarray(y), np.asarray(grupos)
        rng = np.random.default_rng(semilla)
        partidos = np.unique(grupos)
        filas = {g: np.flatnonzero(grupos == g) for g in partidos}
        self.remuestreos = []
        for _ in range(n):
            idx = np.concatenate([filas[g] for g in rng.choice(partidos, len(partidos), replace=True)])
            self.remuestreos.append(clone(self.pipeline).fit(X[idx], y[idx]))
        return self

    def probabilidades_remuestreadas(self, X) -> np.ndarray:
        """(n_remuestreos, n_pases), calibradas con el mismo calibrador del modelo principal."""
        X = np.atleast_2d(np.asarray(X, float))
        # las 30 regresiones a la vez (llamar a cada pipeline por separado es ~100 veces más lento)
        if getattr(self, "_pila", None) is None or len(self._pila[0]) != len(self.remuestreos):
            self._pila = (np.array([r[-2].mean_ for r in self.remuestreos]),
                          np.array([r[-2].scale_ for r in self.remuestreos]),
                          np.array([r[-1].coef_[0] for r in self.remuestreos]),
                          np.array([r[-1].intercept_[0] for r in self.remuestreos]))
        media, escala, coef, corte = self._pila
        Z = (transformar(X)[None] - media[:, None]) / escala[:, None]       # (n, k, 7)
        crudas = 1 / (1 + np.exp(-(np.einsum("nkv,nv->nk", Z, coef) + corte[:, None])))
        if self.calibrador is None:
            return crudas
        return self.calibrador.predict(crudas.ravel()).reshape(crudas.shape)

    def rango(self, X, nivel: float = 0.9) -> tuple[np.ndarray, np.ndarray]:
        """Intervalo de la probabilidad (por defecto del 90%) según los remuestreos."""
        if not self.remuestreos:
            p = self.probabilidad(X)
            return p, p
        r = self.probabilidades_remuestreadas(X)
        a = (1 - nivel) / 2
        return np.quantile(r, a, axis=0), np.quantile(r, 1 - a, axis=0)

    def contribuciones(self, x) -> dict[str, float]:
        """Cuánto empuja cada variable la probabilidad (en log-odds, antes de calibrar).
        La calibración es monótona, así que no cambia la dirección de ningún efecto."""
        scaler, lr = self.pipeline[-2], self.pipeline[-1]
        z = (transformar(x)[0] - scaler.mean_) / scaler.scale_
        return {nombre: round(float(c), 3) for (nombre, _), c in zip(VARIABLES, z * lr.coef_[0])}

    def guardar(self, archivo: Path) -> None:
        joblib.dump({"pipeline": self.pipeline, "calibrador": self.calibrador,
                     "remuestreos": self.remuestreos}, archivo)

    @classmethod
    def cargar(cls, archivo: Path) -> "ModeloPase":
        guardado = joblib.load(archivo)
        if isinstance(guardado, dict):
            return cls(guardado["pipeline"], guardado["calibrador"],
                       remuestreos=guardado.get("remuestreos"))
        return cls(guardado)  # formato viejo, sin calibración
