"""Une los dos modelos: para cada pase, valora todas las opciones y encuentra el fantasma."""
from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

import json

import numpy as np
import pandas as pd

from . import datos
from .geometria import destino_intentado, espejo, origen_del_destino, punto_de_perdida, separar_foto
from .control import dentro_de_poligono
from .geometria import ANCHO, LARGO
from .modelo_pase import VARIABLES, ModeloPase, variables, variables_lote
from .xt import ExpectedThreat

MODELOS = Path(__file__).resolve().parent.parent / "modelos"

# Pases al espacio (experimental): puntos de la grilla que se evalúan como destino
PASO_ESPACIO = 2.0          # m entre puntos candidatos
CONTROL_MINIMO = 0.6        # el espacio tiene que ser más de Ecuador que del rival
LEJOS_DE_LOS_PIES = 3.0     # a menos de esto es un pase al pie (ya se evalúa aparte)
LARGO_ESPACIO = (5.0, 40.0)  # largo razonable de un pase al espacio
# diferencia mínima de valor para decir que había una opción claramente mejor
MARGEN = 0.01


def pases_con_foto(ev: pd.DataFrame, fr: pd.DataFrame) -> pd.DataFrame:
    """Pases en juego (sin balón parado) que tienen foto 360."""
    p = ev[(ev.type == "Pass") & ev.pass_type.isna() & ev.id.isin(fr.id)].copy()
    p["completo"] = p.pass_outcome.isna()
    return p


def _r(v, n=4):
    return round(float(v), n)


def _punto(p):
    return [_r(p[0], 2), _r(p[1], 2)]


class Analizador:
    def __init__(self, xt: ExpectedThreat, modelo: ModeloPase, alto: ModeloPase | None = None):
        self.xt, self.modelo, self.alto = xt, modelo, alto
        self._curva = None
        self._curva_alto = None

    @classmethod
    def cargar(cls) -> "Analizador":
        archivo_alto = MODELOS / "pase_alto.joblib"
        return cls(ExpectedThreat.cargar(MODELOS / "xt.json"),
                   ModeloPase.cargar(MODELOS / "pase.joblib"),
                   ModeloPase.cargar(archivo_alto) if archivo_alto.exists() else None)

    def valorar(self, inicio, destino, rivales, companeros, alto: bool = False) -> dict:
        """Valor de un pase = lo que se gana si llega - lo que se arriesga si se pierde.

        ganancia = P(llega) x xT(destino)
        riesgo   = P(se pierde) x xT del rival desde donde recupera el balón

        alto=True: pase por arriba, con el modelo de pases altos (entrenar_alto.py). Si no llega,
        el balón lo gana el rival más cercano al destino, no uno de la línea.
        """
        alto = alto and self.alto is not None
        x = variables(inicio, destino, rivales, companeros)
        p = float((self.alto if alto else self.modelo).probabilidad(x)[0])
        v = self.xt.valor(destino)
        riv = np.asarray(rivales, float).reshape(-1, 2)
        if alto:
            perdida = riv[np.linalg.norm(riv - np.asarray(destino, float), axis=1).argmin()] if len(riv) else np.asarray(destino, float)
        else:
            perdida = punto_de_perdida(inicio, destino, rivales)
        v_rival = self.xt.valor(espejo(perdida))
        ataque, riesgo = p * v, (1 - p) * v_rival
        return {"x": _r(destino[0], 2), "y": _r(destino[1], 2), "p_exito": _r(p, 3),
                "xt": _r(v), "xt_rival": _r(v_rival), "ataque": _r(ataque), "riesgo": _r(riesgo),
                "valor": _r(ataque - riesgo), "perdida": _punto(perdida),
                "control": _r(x[6], 3), "alto": alto, "_variables": x}

    def mejor_altura(self, inicio, destino, rivales, companeros) -> dict:
        """La opción vale lo mejor entre darla raso o por arriba (validar_altura.py)."""
        raso = self.valorar(inicio, destino, rivales, companeros)
        if self.alto is None:
            return raso
        arriba = self.valorar(inicio, destino, rivales, companeros, alto=True)
        return arriba if arriba["valor"] > raso["valor"] else raso

    def error_local_alto(self, p: float) -> float:
        """Error de calibración del modelo de pases altos (validación por partido, entrenar_alto.py)."""
        if self._curva_alto is None:
            archivo = MODELOS / "evaluacion_alto.json"
            curva = json.loads(archivo.read_text(encoding="utf-8")).get("calibracion", []) if archivo.exists() else []
            self._curva_alto = (np.array([c["predicho"] for c in curva]), np.array([abs(c["real"] - c["predicho"]) for c in curva]))
        xs, errs = self._curva_alto
        return float(max(np.interp(p, xs, errs), 0.01)) if len(xs) else 0.03

    def error_local(self, p: np.ndarray) -> np.ndarray:
        """Cuánto se equivoca el modelo en ese rango de probabilidad en un torneo que no vio
        (Euro 2024, curva de calibración de evaluar.py). Mínimo un punto."""
        if self._curva is None:
            archivo = MODELOS / "evaluacion.json"
            curva = json.loads(archivo.read_text(encoding="utf-8")).get("calibracion_temporal", []) if archivo.exists() else []
            self._curva = (np.array([c["predicho"] for c in curva]),
                           np.array([abs(c["real"] - c["predicho"]) for c in curva]))
        xs, errs = self._curva
        if len(xs) == 0:
            return np.full(np.shape(p), 0.03)
        return np.maximum(np.interp(p, xs, errs), 0.01)

    def incertidumbre(self, real: dict, mejor: dict, hay_fantasma: bool):
        """Rangos de P(llega) y confianza del veredicto.

        El rango (±) junta dos cosas medidas: cuánto cambia la probabilidad al reentrenar con
        otros partidos (30 remuestreos por partido; con 130.000 pases casi no cambia) y cuánto
        se equivoca el modelo en ese rango de probabilidad en un torneo que no vio. No incluye
        lo que la cámara no ve: eso se marca aparte.

        Confianza del veredicto: se mueve cada probabilidad en contra del veredicto (la del
        fantasma hacia abajo y la del real hacia arriba, o al revés si no hay fantasma) en todo
        su ±. Si el veredicto aguanta: alta; si solo aguanta la mitad: media; si no: baja.
        """
        p = np.array([real["p_exito"], mejor["p_exito"]])
        boot, err = np.zeros(2), self.error_local(p)
        for i, o in enumerate((real, mejor)):
            m = self.alto if o.get("alto") else self.modelo  # cada pase con el modelo de su altura
            if m.remuestreos:
                R = m.probabilidades_remuestreadas([o["_variables"]])[:, 0]
                boot[i] = (np.quantile(R, 0.95) - np.quantile(R, 0.05)) / 2
            if o.get("alto"):
                err[i] = self.error_local_alto(p[i])
        mas = np.maximum(boot, err)
        rangos = [[_r(max(p[i] - mas[i], 0), 3), _r(min(p[i] + mas[i], 1), 3)] for i in range(2)]
        valor = lambda q, o: q * o["xt"] - (1 - q) * o["xt_rival"]  # noqa: E731

        def aguanta(f: float) -> bool:
            s = 1 if hay_fantasma else -1  # en contra del veredicto
            pr = np.clip(p[0] + s * f * mas[0], 0, 1)
            pm = np.clip(p[1] - s * f * mas[1], 0, 1)
            dif = valor(pm, mejor) - valor(pr, real)
            return bool(dif >= MARGEN) if hay_fantasma else bool(dif < MARGEN)

        nivel = "alta" if aguanta(1.0) else "media" if aguanta(0.5) else "baja"
        return rangos, nivel

    def mejor_espacio(self, origen, companeros, rivales, visible) -> dict | None:
        """Mejor punto de espacio libre para poner el balón (experimental).

        Candidatos: puntos de la cancha que veía la cámara, lejos de los pies de los compañeros,
        donde Ecuador llegaría primero (control >= 0,6) y a una distancia razonable. Se valoran
        con la misma fórmula que los pases al pie. El modelo de pase aprendió sobre todo de pases
        al pie, así que estas probabilidades son una extrapolación: por eso es experimental.
        """
        s = np.asarray(origen, float)
        comp = np.asarray(companeros, float).reshape(-1, 2)
        riv = np.asarray(rivales, float).reshape(-1, 2)
        if len(comp) == 0:
            return None
        gx, gy = np.meshgrid(np.arange(1, LARGO, PASO_ESPACIO), np.arange(1, ANCHO, PASO_ESPACIO), indexing="ij")
        P = np.column_stack([gx.ravel(), gy.ravel()])
        vis = np.asarray(visible, float).reshape(-1, 2)
        if len(vis) >= 3:
            P = P[dentro_de_poligono(P, vis)]
        largo = np.linalg.norm(P - s, axis=1)
        pies = np.linalg.norm(P[:, None] - comp[None], axis=2).min(1)
        P = P[(largo >= LARGO_ESPACIO[0]) & (largo <= LARGO_ESPACIO[1]) & (pies >= LEJOS_DE_LOS_PIES)]
        if len(P) == 0:
            return None
        X = variables_lote(s, P, riv, comp)
        P, X = P[X[:, 6] >= CONTROL_MINIMO], X[X[:, 6] >= CONTROL_MINIMO]
        if len(P) == 0:
            return None
        p = self.modelo.probabilidad(X)
        v = np.array([self.xt.valor(q) for q in P])
        # valor aproximado para elegir; el elegido se valora con el cálculo completo
        aprox = p * v
        mejores = np.argsort(-aprox)[:15]
        candidatos = [self.valorar(s, P[i], riv, comp) for i in mejores]
        mejor = max(candidatos, key=lambda o: o["valor"])
        return mejor

    def analizar(self, pase, foto: pd.DataFrame) -> dict:
        comp, riv = separar_foto(foto)
        intento = destino_intentado(pase.location, pase.pass_end_location, pase.completo, comp)
        # el pase real, con el modelo de su altura; cada opción, raso o por arriba (lo que valga más).
        # Validado fuera de muestra en validar_altura.py: el valor se relaciona mejor con el xG posterior.
        real = self.valorar(pase.location, intento, riv, comp, alto=getattr(pase, "pass_height", None) == "High Pass")
        opciones = [self.mejor_altura(pase.location, c, riv, comp) for c in comp]
        mejor = max(opciones, key=lambda o: o["valor"]) if opciones else real
        ganancia = mejor["valor"] - real["valor"]
        hay_fantasma = ganancia >= MARGEN

        # incertidumbre: rango de la probabilidad y qué tan seguido el fantasma sigue ganando
        # cuando el modelo se entrena con otros partidos (remuestreo por partido)
        rangos, confianza = self.incertidumbre(real, mejor, hay_fantasma)

        def explicar(o):
            contrib = (self.alto if o.get("alto") else self.modelo).contribuciones(o["_variables"])
            return [{"variable": nombre, "texto": texto, "valor": _r(val, 2),
                     "efecto": contrib[nombre]}
                    for (nombre, texto), val in zip(VARIABLES, o["_variables"])]

        limpiar = lambda o: {k: v for k, v in o.items() if not k.startswith("_")}  # noqa: E731
        return {
            "id": pase.id,
            "periodo": int(pase.period), "minuto": int(pase.minute), "segundo": int(pase.second),
            "jugador": pase.jugador, "receptor": None if pd.isna(pase.receptor) else pase.receptor,
            "equipo": pase.team, "completo": bool(pase.completo),
            # qué es real y qué estimado: cómo se conoce el destino y la altura del pase
            "destino": origen_del_destino(pase.pass_end_location, pase.completo, comp),
            "altura": {"Ground Pass": "raso", "Low Pass": "bajo", "High Pass": "alto"}.get(
                getattr(pase, "pass_height", None), "raso"),
            "origen": _punto(pase.location), "fin_real": _punto(pase.pass_end_location),
            "area_visible": np.asarray(foto.visible_area.iloc[0]).reshape(-1, 2).round(2).tolist(),
            "companeros": [_punto(c) for c in comp], "rivales": [_punto(r) for r in riv],
            "real": limpiar(real) | {"explicacion": explicar(real), "p_rango": rangos[0]},
            "opciones": [limpiar(o) for o in opciones],
            "fantasma": (limpiar(mejor) | {"explicacion": explicar(mejor), "p_rango": rangos[1]})
            if hay_fantasma else None,
            "ganancia": _r(max(ganancia, 0.0)),
            "confianza": confianza,
            "posesion": int(pase.possession), "indice": int(pase.index),
        }


@lru_cache(maxsize=1)
def analizador() -> Analizador:
    return Analizador.cargar()


_CANDADO = threading.Lock()


def partido(match_id: int) -> dict:
    """Analiza todos los pases de un partido (se guarda en memoria).

    La interfaz pide pases, jugadores y goles a la vez: el candado evita que cada petición
    analice el mismo partido por su cuenta en paralelo."""
    with _CANDADO:
        return _partido(match_id)


@lru_cache(maxsize=16)
def _partido(match_id: int) -> dict:
    ev, fr = datos.eventos(match_id), datos.frames_360(match_id)
    al = datos.alineaciones(match_id)
    apodo = {r.player_id: (r.player_nickname if pd.notna(r.player_nickname) else r.player_name)
             for r in al.itertuples()}
    ev = ev.copy()
    ev["jugador"] = ev.player_id.map(apodo).fillna(ev.player)
    ev["receptor"] = ev.pass_recipient_id.map(apodo).fillna(ev.pass_recipient)
    fotos = {k: g for k, g in fr.groupby("id")}
    a = analizador()
    pases = [a.analizar(p, fotos[p.id]) for p in pases_con_foto(ev, fr).itertuples()]
    return {p["id"]: p for p in pases}


TIPOS = {"Pass": "Pase", "Carry": "Conducción", "Ball Receipt*": "Recepción", "Shot": "Tiro",
         "Pressure": "Presión", "Duel": "Duelo", "Dribble": "Regate", "Ball Recovery": "Recuperación",
         "Interception": "Intercepción", "Clearance": "Despeje", "Block": "Bloqueo",
         "Foul Committed": "Falta", "Foul Won": "Falta recibida", "Miscontrol": "Mal control",
         "Dispossessed": "Pérdida", "Goal Keeper": "Arquero", "Dribbled Past": "Superado"}


def posesion(match_id: int, pase_id: str, equipo: str) -> list[dict]:
    """Eventos de la posesión de un pase, en orden, vistos siempre desde `equipo`.

    StatsBomb guarda cada evento en la dirección de ataque del equipo que lo hace. Para que la
    reproducción no "salte", los eventos del rival se reflejan (espejo) y se invierte quién es
    compañero. Cada evento trae su propia foto 360 si la tiene: son fotos sueltas, no un video,
    así que entre una y otra los jugadores no se mueven de forma continua.
    """
    ev, fr = datos.eventos(match_id), datos.frames_360(match_id)
    fila = ev[ev.id == pase_id]
    if fila.empty:
        return []
    al = datos.alineaciones(match_id)
    apodo = {r.player_id: (r.player_nickname if pd.notna(r.player_nickname) else r.player_name)
             for r in al.itertuples()}
    pos = int(fila.possession.iloc[0])
    eventos = ev[(ev.possession == pos) & ev.location.notna() & (ev.type != "Ball Receipt*")].sort_values("index")
    fotos = {k: g for k, g in fr[fr.id.isin(eventos.id)].groupby("id")}
    pasos = []
    for e in eventos.itertuples():
        propio = e.team == equipo
        ver = (lambda p: [_r(p[0], 2), _r(p[1], 2)]) if propio else (lambda p: _punto(espejo(p)))
        fin = None
        if e.type == "Pass" and isinstance(e.pass_end_location, np.ndarray):
            fin = ver(e.pass_end_location)
        elif e.type == "Carry" and isinstance(e.carry_end_location, np.ndarray):
            fin = ver(e.carry_end_location)
        paso = {"id": e.id, "tipo": TIPOS.get(e.type, e.type), "equipo": e.team, "propio": propio,
                "jugador": apodo.get(e.player_id, e.player) if pd.notna(e.player_id) else None,
                "periodo": int(e.period), "minuto": int(e.minute), "segundo": int(e.second),
                "origen": ver(e.location), "fin": fin, "es_el_pase": e.id == pase_id,
                "xg": _r(e.shot_statsbomb_xg, 3) if e.type == "Shot" else None,
                "foto": e.id in fotos, "ecuador": [], "rival": [], "area_visible": []}
        if e.id in fotos:
            f = fotos[e.id]
            f = f[~f.actor]
            # en la foto, "teammate" es relativo a quien hace el evento
            del_equipo = f.teammate if propio else ~f.teammate
            paso["ecuador"] = [ver(p) for p in f[del_equipo].location]
            paso["rival"] = [ver(p) for p in f[~del_equipo].location]
            paso["area_visible"] = [ver(p) for p in np.asarray(f.visible_area.iloc[0] if len(f) else
                                                              fotos[e.id].visible_area.iloc[0]).reshape(-1, 2)]
        pasos.append(paso)
    return pasos
