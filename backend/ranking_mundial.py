"""Ranking de las 32 selecciones del Mundial 2022 por calidad de decisión de pase.

Usa los valores FUERA DE MUESTRA de validar_altura.py (cada partido se valora con modelos que no
lo vieron al entrenar; los pases altos, con el modelo de pases altos, igual que la app). Correr
validar_altura.py antes.

Métrica: valor que dejó en la mesa cada pase = max(0, mejor opción − pase real), en centésimas de gol
esperado, con el modelo calibrado. Como en campo rival hay más valor en juego, se resta lo esperado
para un pase que sale de esa misma zona y de ese mismo nivel de amenaza (calculado con todos los
equipos de los tres torneos). Valor negativo = deja menos valor en la mesa de lo esperado.

La incertidumbre viene de remuestrear partidos de cada equipo (bootstrap): de ahí sale el rango de
puestos. Con 3 a 7 partidos por equipo, los puestos del medio de la tabla NO se distinguen entre sí.

Uso: python ranking_mundial.py  → modelos/ranking_mundial.json
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from fantasma import datos
from fantasma.analisis import MODELOS

VERSION = "ambas_alturas"
REMUESTREOS = 1000

NOMBRES = {
    "Argentina": "Argentina", "Australia": "Australia", "Belgium": "Bélgica", "Brazil": "Brasil",
    "Cameroon": "Camerún", "Canada": "Canadá", "Costa Rica": "Costa Rica", "Croatia": "Croacia",
    "Denmark": "Dinamarca", "Ecuador": "Ecuador", "England": "Inglaterra", "France": "Francia",
    "Germany": "Alemania", "Ghana": "Ghana", "Iran": "Irán", "Japan": "Japón", "Mexico": "México",
    "Morocco": "Marruecos", "Netherlands": "Países Bajos", "Poland": "Polonia", "Portugal": "Portugal",
    "Qatar": "Catar", "Saudi Arabia": "Arabia Saudita", "Senegal": "Senegal", "Serbia": "Serbia",
    "South Korea": "Corea del Sur", "Spain": "España", "Switzerland": "Suiza", "Tunisia": "Túnez",
    "United States": "Estados Unidos", "Uruguay": "Uruguay", "Wales": "Gales",
}

# hasta dónde llegó cada selección (dato del torneo, no del modelo)
ETAPA = {
    "Argentina": "Campeón", "France": "Final", "Croatia": "Semifinal", "Morocco": "Semifinal",
    "Netherlands": "Cuartos", "England": "Cuartos", "Brazil": "Cuartos", "Portugal": "Cuartos",
    "United States": "Octavos", "Australia": "Octavos", "Poland": "Octavos", "Senegal": "Octavos",
    "Japan": "Octavos", "South Korea": "Octavos", "Spain": "Octavos", "Switzerland": "Octavos",
}


def preparar() -> pd.DataFrame:
    d = pd.read_pickle(datos.CARPETA / "validacion_altura.pkl")
    d["perdido"] = (d[f"mejor_{VERSION}"] - d[f"real_{VERSION}"]).clip(lower=0) * 100
    d["fantasma"] = (d[f"mejor_{VERSION}"] - d[f"real_{VERSION}"]) >= 0.01
    # lo esperado para una salida desde esa zona y ese nivel de amenaza (todos los torneos)
    d["nivel"] = pd.qcut(d.xt_origen.rank(method="first"), 5, labels=False)
    d["esperado"] = d.groupby(["zona", "nivel"]).perdido.transform("mean")
    d["sobre_esperado"] = d.perdido - d.esperado
    mundial = set(datos.partidos(datos.MUNDIAL_2022).match_id.astype(int))
    return d[d.partido.isin(mundial)].copy()


def main() -> None:
    d = preparar()
    por_partido = d.groupby(["equipo", "partido"]).agg(suma=("sobre_esperado", "sum"), n=("id", "size"),
                                                         bruto=("perdido", "sum"), fant=("fantasma", "sum"))
    equipos = sorted(d.equipo.unique())
    rng = np.random.default_rng(0)
    muestras = np.zeros((REMUESTREOS, len(equipos)))
    for k, e in enumerate(equipos):
        t = por_partido.loc[e]
        idx = rng.integers(0, len(t), size=(REMUESTREOS, len(t)))  # remuestreo de partidos del equipo
        muestras[:, k] = t.suma.to_numpy()[idx].sum(1) / t.n.to_numpy()[idx].sum(1)
    # puesto 1 = el que menos valor deja en la mesa
    puestos = muestras.argsort(1).argsort(1) + 1

    filas = []
    for k, e in enumerate(equipos):
        t = por_partido.loc[e]
        filas.append({
            "equipo": NOMBRES.get(e, e), "original": e, "etapa": ETAPA.get(e, "Grupos"),
            "partidos": int(len(t)), "pases": int(t.n.sum()),
            "sobre_esperado": round(float(t.suma.sum() / t.n.sum()), 4),
            "ic95": [round(float(np.percentile(muestras[:, k], 2.5)), 4),
                     round(float(np.percentile(muestras[:, k], 97.5)), 4)],
            "perdido_por_pase": round(float(t.bruto.sum() / t.n.sum()), 4),
            "pct_fantasma": round(float(t.fant.sum() / t.n.sum()), 4),
            "puesto_rango": [int(np.percentile(puestos[:, k], 5)), int(np.percentile(puestos[:, k], 95))],
        })
    filas.sort(key=lambda f: f["sobre_esperado"])
    for i, f in enumerate(filas, 1):
        f["puesto"] = i

    # ¿se relaciona con llegar lejos? (orientativo: 32 equipos, la etapa depende de muchas cosas)
    orden = {"Grupos": 0, "Octavos": 1, "Cuartos": 2, "Semifinal": 3, "Final": 4, "Campeón": 5}
    x = pd.Series([f["sobre_esperado"] for f in filas]).rank()
    y = pd.Series([orden[f["etapa"]] for f in filas]).rank()
    rho = float(np.corrcoef(x, y)[0, 1])

    salida = {
        "metrica": "Valor dejado en la mesa por pase, sobre lo esperado para su zona (centésimas de xG). "
                   "Negativo = decide mejor que lo normal.",
        "fuente": "StatsBomb Open Data, Mundial 2022 (datos 360). Valores fuera de muestra.",
        "spearman_con_etapa": round(rho, 3),
        "equipos": filas,
    }
    (MODELOS / "ranking_mundial.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    for f in filas:
        print(f"{f['puesto']:>2}. {f['equipo']:16} {f['sobre_esperado']:+.3f} [{f['ic95'][0]:+.3f}, {f['ic95'][1]:+.3f}]"
              f"  puestos {f['puesto_rango'][0]}–{f['puesto_rango'][1]:<3} fantasma {f['pct_fantasma']:.1%}"
              f"  {f['pases']} pases  {f['etapa']}")
    print(f"\nSpearman con la etapa alcanzada: {rho:+.3f} (negativo = los que deciden mejor llegan más lejos)")


if __name__ == "__main__":
    main()
