"""¿La IA del juego juega bien? Simulación de miles de ataques con las reglas del juego.

Se comparan formas de decidir (políticas) sobre los mismos ataques: mismo arranque y mismos dados
para todas (números aleatorios comunes), así la diferencia sale de la decisión y no de la suerte.

  planifica la IA nueva: programación dinámica, varios pases adelante (fantasma/plan.py), con un
            plan construido con OTRA mitad de los partidos (validación cruzada en 2 partes por partido)
  ia        la IA de antes: tirar si el xG supera al mejor pase; si no, el pase de más valor inmediato
            (raso, o por arriba si vale más)
  real      el pase que dio de verdad el jugador en esa foto (StatsBomb)
  segura    el pase con más probabilidad de llegar
  ambiciosa el pase al sitio más peligroso (más xT), sin mirar el riesgo
  azar      un compañero cualquiera
  tira_ya   tirar siempre en el primer toque

Para aislar la elección del pase, real/segura/ambiciosa/azar tiran con la misma regla que la IA
(si el xG supera al mejor pase). Pases al espacio: no entran (la IA los elige en ~3% de las jugadas
y su cálculo es el más lento).

LIMITACIÓN (importante): en el juego los dados usan las probabilidades del propio modelo. Esto mide
si la IA saca el máximo de las reglas del juego, no si sus decisiones serían mejores en un partido
de verdad. Que la IA gane aquí es en parte esperable: elige con el mismo modelo que tira los dados.
La prueba contra la realidad es otra (validar_fantasma.py: posesiones reales y xG de StatsBomb).

Métrica: goles esperados por ataque (el xG del tiro, o 0 si se pierde el balón). Intervalos: 1000
remuestreos bootstrap por ataque inicial, pareados entre políticas.

Uso:  python evaluar_ia.py [ataques] [repeticiones]   → modelos/evaluacion_ia.json
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd

from fantasma import datos
from fantasma.analisis import MODELOS, analizador
from fantasma import plan
from fantasma.juego import RADIO_ENCADENAR, banco, modelo_xg, valorar_alto

PASES_MAXIMOS = 6
POLITICAS = ["planifica", "ia", "real", "segura", "ambiciosa", "azar", "tira_ya"]


class Mundo:
    """Las reglas del juego, en Python (igual que Juego.tsx: arranque en campo rival, 6 pases, encadenar a 7 m)."""

    def __init__(self, usar: np.ndarray | None = None, grillas: dict | None = None):
        b = banco()
        base = pd.read_pickle(datos.CARPETA / "validacion_base.pkl")[["id", "real"]]
        b = b.merge(base, on="id", how="left")
        # el compañero que recibió de verdad (el más cercano al destino real)
        b["elegido"] = [int(np.linalg.norm(c - np.asarray(r, float), axis=1).argmin()) for c, r in zip(b.companeros, b.real)]
        self.b = b
        self.usar = np.ones(len(b), bool) if usar is None else usar
        self.grillas = grillas
        self.por_equipo = {e: g.index.to_numpy() for e, g in b[self.usar].groupby("equipo")}
        self.xy = b[["ox", "oy"]].to_numpy()
        self.a = analizador()
        self.xg = modelo_xg()
        self._cache: dict[int, dict] = {}

    def opciones(self, i: int) -> dict:
        if i not in self._cache:
            s = self.b.loc[i]
            o = np.array([s.ox, s.oy])
            ops = [self.a.valorar(o, c, s.rivales, s.companeros) for c in s.companeros]
            altos = [valorar_alto(o, np.asarray(c, float), s.rivales, s.companeros) for c in s.companeros]
            self._cache[i] = {
                "p": np.array([x["p_exito"] for x in ops]), "valor": np.array([x["valor"] for x in ops]),
                "xt": np.array([x["xt"] for x in ops]), "xg": self.xg.tiro(o, s.rivales),
                "p_alto": np.array([x["p_exito"] for x in altos]), "valor_alto": np.array([x["valor"] for x in altos]),
                "equipo": s.equipo,
                "destino": np.asarray(s.companeros, float), "elegido": int(s.elegido),
            }
        return self._cache[i]

    def arranque(self, rng: np.random.Generator) -> int:
        b = self.b
        c = b.index[(b.ox > 55) & (b.ox < 75) & self.usar].to_numpy()
        return int(rng.choice(c))

    def siguiente(self, equipo: str, punto: np.ndarray, u: float) -> int:
        idx = self.por_equipo[equipo]
        d = np.hypot(*(self.xy[idx] - punto).T)
        cerca = idx[d < RADIO_ENCADENAR]
        return int(cerca[int(u * len(cerca))]) if len(cerca) else int(idx[d.argmin()])


def decidir(politica: str, op: dict, u: float, ultimo: bool, m: "Mundo", hechos: int) -> int | str | tuple:
    """Devuelve 'tiro', el índice del compañero (raso) o ('alto', índice)."""
    if politica == "tira_ya" or ultimo:
        return "tiro"
    if politica == "planifica":
        r = plan.decidir(m.grillas[op["equipo"]], op["xg"], op["destino"], op["p"], op["p_alto"], hechos)["accion"]
        return ("alto", int(r[5:])) if isinstance(r, str) and r.startswith("alto:") else r
    if politica != "azar" and op["xg"] > op["valor"].max():
        return "tiro"
    if politica == "ia":
        if op["valor_alto"].max() > op["valor"].max():
            return ("alto", int(op["valor_alto"].argmax()))
        return int(op["valor"].argmax())
    if politica == "real":
        return op["elegido"]
    if politica == "segura":
        return int(op["p"].argmax())
    if politica == "ambiciosa":
        return int(op["xt"].argmax())
    return int(u * len(op["p"]))  # azar


def ataque(m: Mundo, politica: str, inicio: int, dados: np.ndarray) -> dict:
    """dados: números al azar fijos para este ataque (los mismos para todas las políticas)."""
    i, equipo = inicio, m.b.at[inicio, "equipo"]
    for paso in range(PASES_MAXIMOS + 1):
        op = m.opciones(i)
        d = decidir(politica, op, dados[paso, 0], paso == PASES_MAXIMOS, m, paso)
        if d == "tiro":
            return {"goles": op["xg"], "tiro": True, "perdida": False, "pases": paso}
        p = op["p_alto"][d[1]] if isinstance(d, tuple) else op["p"][d]
        d = d[1] if isinstance(d, tuple) else d
        if dados[paso, 1] >= p:
            return {"goles": 0.0, "tiro": False, "perdida": True, "pases": paso + 1}
        i = m.siguiente(equipo, op["destino"][d], dados[paso, 2])
    raise AssertionError


def evaluar(ataques: int = 1500, repeticiones: int = 4, semilla: int = 7) -> dict:
    """Validación cruzada en 2 partes por partido: el plan se construye con una mitad de los partidos
    y se juega (arranques y encadenamientos) solo con fotos de la otra mitad."""
    b = banco()
    acc = plan.acciones(b)
    partidos = np.unique(b.partido)
    mitad = np.isin(b.partido.to_numpy(), np.random.default_rng(semilla).permutation(partidos)[: len(partidos) // 2])
    mundos = [Mundo(usar=~mitad, grillas=plan.resolver(b, acc, mitad)),
              Mundo(usar=mitad, grillas=plan.resolver(b, acc, ~mitad))]
    rng = np.random.default_rng(semilla)
    inicios = [(k % 2, mundos[k % 2].arranque(rng)) for k in range(ataques)]
    t0 = time.time()
    goles = {p: np.zeros((ataques, repeticiones)) for p in POLITICAS}
    extra = {p: {"tiro": 0, "perdida": 0, "pases": 0} for p in POLITICAS}
    for k, (parte, inicio) in enumerate(inicios):
        m = mundos[parte]
        for r in range(repeticiones):
            dados = rng.random((PASES_MAXIMOS + 1, 3))
            for p in POLITICAS:
                a = ataque(m, p, inicio, dados)
                goles[p][k, r] = a["goles"]
                extra[p]["tiro"] += a["tiro"]; extra[p]["perdida"] += a["perdida"]; extra[p]["pases"] += a["pases"]
        if k % 250 == 0:
            print(f"  {k}/{ataques} ataques  ({time.time() - t0:.0f} s)", flush=True)

    n = ataques * repeticiones
    por_inicio = {p: g.mean(axis=1) for p, g in goles.items()}
    boot = np.random.default_rng(semilla + 1).integers(0, ataques, (1000, ataques))
    resultado = {}
    for p in POLITICAS:
        v = por_inicio[p]
        dif = v - por_inicio["ia"]  # contra la IA de antes
        bm, bd = v[boot].mean(axis=1), dif[boot].mean(axis=1)
        resultado[p] = {
            "goles_por_ataque": round(float(v.mean()), 4),
            "rango": [round(float(np.percentile(bm, 2.5)), 4), round(float(np.percentile(bm, 97.5)), 4)],
            "diferencia_con_ia": round(float(dif.mean()), 4),
            "diferencia_rango": [round(float(np.percentile(bd, 2.5)), 4), round(float(np.percentile(bd, 97.5)), 4)],
            "terminan_en_tiro": round(extra[p]["tiro"] / n, 3),
            "pierden_balon": round(extra[p]["perdida"] / n, 3),
            "pases_por_ataque": round(extra[p]["pases"] / n, 2),
        }
    return {"ataques": ataques, "repeticiones": repeticiones, "segundos": round(time.time() - t0),
            "politicas": resultado,
            "nota": "Los dados usan las probabilidades del propio modelo: mide si la IA aprovecha las reglas del juego, no si decide mejor que un futbolista en un partido real."}


if __name__ == "__main__":
    a = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    r = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    res = evaluar(a, r)
    (MODELOS / "evaluacion_ia.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["politicas"], indent=1, ensure_ascii=False))
