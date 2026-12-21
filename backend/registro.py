"""Registro de predicciones: guarda qué dijo cada versión del modelo sobre cada pase de Ecuador,
y compara dos versiones (cuántos veredictos cambian y cuánto se mueven los números).

Uso:
  python registro.py guardar              guarda modelos/registro/<version>.json
  python registro.py comparar A B         compara dos registros guardados
"""
from __future__ import annotations

import json
import sys

from api import EQUIPO, version_modelo
from fantasma import datos
from fantasma.analisis import MODELOS, partido

CARPETA = MODELOS / "registro"


def guardar() -> str:
    v = version_modelo()
    filas = []
    for mid in datos.partidos_de(EQUIPO, datos.MUNDIAL_2022).match_id.astype(int):
        for p in partido(int(mid)).values():
            if p["equipo"] != EQUIPO:
                continue
            filas.append({"partido": int(mid), "id": p["id"], "minuto": p["minuto"], "jugador": p["jugador"],
                          "p_real": p["real"]["p_exito"], "valor_real": p["real"]["valor"],
                          "fantasma": p["fantasma"] is not None,
                          "valor_fantasma": p["fantasma"]["valor"] if p["fantasma"] else None,
                          "ganancia": p["ganancia"], "confianza": p["confianza"]})
    CARPETA.mkdir(exist_ok=True)
    archivo = CARPETA / f"{v['id']}.json"
    archivo.write_text(json.dumps({"version": v, "pases": filas}, ensure_ascii=False), encoding="utf-8")
    print(f"Guardado {archivo.name}: {len(filas)} pases, {sum(f['fantasma'] for f in filas)} con fantasma")
    return v["id"]


def comparar(a: str, b: str) -> None:
    A = {f["id"]: f for f in json.loads((CARPETA / f"{a}.json").read_text(encoding="utf-8"))["pases"]}
    B = {f["id"]: f for f in json.loads((CARPETA / f"{b}.json").read_text(encoding="utf-8"))["pases"]}
    comunes = A.keys() & B.keys()
    cambia = [i for i in comunes if A[i]["fantasma"] != B[i]["fantasma"]]
    gana = sum(B[i]["fantasma"] for i in cambia)
    dp = [abs(A[i]["p_real"] - B[i]["p_real"]) for i in comunes]
    print(f"{len(comunes)} pases en común")
    print(f"  fantasmas: {sum(A[i]['fantasma'] for i in comunes)} → {sum(B[i]['fantasma'] for i in comunes)}")
    print(f"  veredictos que cambian: {len(cambia)} ({len(cambia) / len(comunes):.1%}): "
          f"{gana} pasan a tener fantasma, {len(cambia) - gana} lo pierden")
    print(f"  cambio medio en P(llega) del pase real: {sum(dp) / len(dp) * 100:.2f} puntos")


if __name__ == "__main__":
    if sys.argv[1:2] == ["guardar"]:
        guardar()
    elif sys.argv[1:2] == ["comparar"] and len(sys.argv) == 4:
        comparar(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
