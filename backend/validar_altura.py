"""¿Mejora el fantasma si los pases altos se valoran con el modelo de pases altos?

El modelo general predice 60% en pases altos y llegan 45% (entrenar_alto.py). Hoy el fantasma
valora así el pase real cuando fue alto. Se comparan tres versiones, todas fuera de muestra (los
mismos 5 bloques por partido que validar_fantasma.py; el modelo de pases altos también se entrena
sin el bloque):

  actual        todo con el modelo general (la app hoy)
  real_alto     el pase real, si fue alto, con el modelo de pases altos; opciones rasas
  ambas_alturas además, cada opción vale lo mejor entre darla raso o por arriba

Se mide lo mismo que en validar_fantasma.py: correlación parcial con el xG neto posterior,
diferencia de xG neto de los pases con fantasma (margen 0,01) y el nivel equipo-partido; y
cuántos veredictos cambian.

Uso:  python validar_altura.py   → modelos/validacion_altura.json
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from fantasma import datos
from fantasma.analisis import MARGEN, MODELOS, pases_con_foto
from fantasma.geometria import espejo, punto_de_perdida
from fantasma.modelo_pase import ModeloPase
from fantasma.xt import ExpectedThreat
from validar_fantasma import bootstrap, construir_base, diferencia_fantasma, efecto_parcial, por_equipo, zona

VERSIONES = ["actual", "real_alto", "ambas_alturas"]


def alturas(base: pd.DataFrame) -> pd.Series:
    out = {}
    for mid in base.partido.unique():
        ev, fr = datos.eventos(int(mid)), datos.frames_360(int(mid))
        p = pases_con_foto(ev, fr)
        out.update(dict(zip(p.id, p.pass_height.fillna("Ground Pass"))))
    return base.id.map(out).fillna("Ground Pass")


def perdida_alto(destino, rivales):
    riv = np.asarray(rivales, float).reshape(-1, 2)
    return riv[np.linalg.norm(riv - destino, axis=1).argmin()] if len(riv) else np.asarray(destino, float)


def valores(b: pd.DataFrame, alto_b: np.ndarray, general: ModeloPase, alto: ModeloPase, xt: ExpectedThreat) -> pd.DataFrame:
    X = np.asarray([x for r in b.itertuples() for x in [r.x_real, *r.x_opciones]], float)
    pg, pa = general.probabilidad(X), alto.probabilidad(X)
    out, k = [], 0
    for r, es_alto in zip(b.itertuples(), alto_b):
        destinos = [r.real, *r.opciones]
        n = len(destinos)
        g, a = pg[k:k + n], pa[k:k + n]
        k += n
        v = np.array([xt.valor(d) for d in destinos])
        riv_raso = np.array([xt.valor(espejo(punto_de_perdida(r.origen, d, r.rivales))) for d in destinos])
        riv_alto = np.array([xt.valor(espejo(perdida_alto(np.asarray(d, float), r.rivales))) for d in destinos])
        raso = g * v - (1 - g) * riv_raso
        arriba = a * v - (1 - a) * riv_alto
        real_propio = arriba[0] if es_alto else raso[0]
        fila = {"id": r.id, "partido": r.partido, "equipo": r.equipo, "resultado": r.resultado,
                "xt_origen": xt.valor(r.origen), "zona": zona(r.origen), "alto": bool(es_alto)}
        for nombre, real, ops in (("actual", raso[0], raso[1:]),
                                  ("real_alto", real_propio, raso[1:]),
                                  ("ambas_alturas", real_propio, np.maximum(raso[1:], arriba[1:]))):
            fila[f"real_{nombre}"], fila[f"mejor_{nombre}"] = real, ops.max()
        out.append(fila)
    return pd.DataFrame(out)


def main() -> None:
    base = construir_base()
    es_alto = (alturas(base) == "High Pass").to_numpy()
    print(f"{len(base):,} pases, {es_alto.mean():.0%} altos")
    ids_xt = [int(m) for t in datos.TORNEOS_XT for m in datos.partidos(t).match_id]
    eventos = {mid: datos.eventos(mid) for mid in ids_xt}
    partidos = base.partido.to_numpy()
    X = np.asarray(base.x_real.tolist(), float)
    y = base.completo.to_numpy().astype(int)
    bloques = []
    for f, (tr, te) in enumerate(GroupKFold(n_splits=5).split(X, y, partidos), 1):
        vistos = set(partidos[te])
        general = ModeloPase().entrenar(X[tr], y[tr], partidos[tr])
        tra = tr[es_alto[tr]]
        alto = ModeloPase().entrenar(X[tra], y[tra], partidos[tra])
        xt = ExpectedThreat.entrenar(pd.concat([e for m, e in eventos.items() if m not in vistos], ignore_index=True))
        bloques.append(valores(base.iloc[te], es_alto[te], general, alto, xt))
        print(f"  bloque {f}/5", flush=True)
    d = pd.concat(bloques, ignore_index=True)
    d.to_pickle(datos.CARPETA / "validacion_altura.pkl")

    informe = {"pases": int(len(d)), "pases_altos": int(d.alto.sum()), "versiones": {}}
    fantasma = {v: (d[f"mejor_{v}"] - d[f"real_{v}"]) >= MARGEN for v in VERSIONES}
    for v in VERSIONES:
        corr = bootstrap(d, lambda x, v=v: efecto_parcial(x, v))
        dif = bootstrap(d, lambda x, v=v: diferencia_fantasma(x, v, MARGEN)[0], n=200)
        informe["versiones"][v] = {
            "correlacion_parcial": [round(c, 4) for c in corr],
            "diferencia_fantasma": [round(c, 4) for c in dif],
            "pct_con_fantasma": round(float(fantasma[v].mean()), 3),
            "pct_fantasma_en_pases_altos": round(float(fantasma[v][d.alto].mean()), 3),
            "por_equipo": por_equipo(d, v),
            "veredictos_que_cambian": int((fantasma[v] != fantasma["actual"]).sum()),
        }
        r = informe["versiones"][v]
        print(f"{v:14} corr {corr[0]:+.4f} [{corr[1]:+.4f}, {corr[2]:+.4f}]  "
              f"dif {dif[0]:+.4f} [{dif[1]:+.4f}, {dif[2]:+.4f}]  fantasmas {r['pct_con_fantasma']:.1%} "
              f"(en altos {r['pct_fantasma_en_pases_altos']:.1%})  equipo {r['por_equipo']['correlacion_parcial']:+.3f}  "
              f"cambian {r['veredictos_que_cambian']}")
    (MODELOS / "validacion_altura.json").write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
