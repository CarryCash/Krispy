"""Cuentas geométricas sobre la cancha, en metros (105 x 68; el que ataca va hacia x = 105).

StatsBomb usa una cancha de 120 x 80 unidades que NO son metros. `a_metros` es el único
lugar donde se convierte; todo el resto del código trabaja en metros.
"""
from __future__ import annotations

import numpy as np

LARGO, ANCHO = 105.0, 68.0

# Conversión por tramos: hace coincidir las líneas de la cancha de StatsBomb (área grande,
# área chica, mitad, postes) con sus medidas reglamentarias en metros. Una escala lineal
# simple dejaría el área grande en 15,75 m en lugar de 16,5 m.
_X_STATSBOMB = [0, 6, 18, 60, 102, 114, 120]
_X_METROS = [0, 5.5, 16.5, 52.5, 88.5, 99.5, 105]
_Y_STATSBOMB = [0, 18, 30, 36, 44, 50, 62, 80]
_Y_METROS = [0, 13.84, 24.84, 30.34, 37.66, 43.16, 54.16, 68]


def a_metros(puntos) -> np.ndarray:
    """Convierte coordenadas de StatsBomb (120 x 80) a metros (105 x 68). Acepta (x, y) o (n, 2)."""
    p = np.asarray(puntos, dtype=float)
    x = np.interp(p[..., 0], _X_STATSBOMB, _X_METROS)
    y = np.interp(p[..., 1], _Y_STATSBOMB, _Y_METROS)
    return np.stack([x, y], axis=-1)


def distancia_a_segmento(puntos: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ab = b - a
    t = np.clip(((puntos - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
    return np.linalg.norm(puntos - (a + np.outer(t, ab)), axis=1)


def separar_foto(foto) -> tuple[np.ndarray, np.ndarray]:
    """(compañeros, rivales) visibles en la foto 360, sin el jugador que tiene el balón."""
    f = foto[~foto.actor]
    comp = np.array(f[f.teammate].location.tolist(), dtype=float).reshape(-1, 2)
    riv = np.array(f[~f.teammate].location.tolist(), dtype=float).reshape(-1, 2)
    return comp, riv


def origen_del_destino(fin, completo: bool, comp: np.ndarray) -> str:
    """Cómo se sabe adónde iba el pase (para mostrar en la interfaz qué es real y qué estimado).

    - "receptor": pase completo, el receptor aparece en la foto (posición real).
    - "punto_final": pase completo sin compañero cerca en la foto; se usa dónde terminó el balón.
    - "estimado": pase fallido; el destinatario se deduce por la dirección del pase.
    """
    if not completo and len(comp):
        return "estimado"
    if len(comp) and np.linalg.norm(comp - np.asarray(fin, float), axis=1).min() < 15:
        return "receptor"
    return "punto_final"


def destino_intentado(inicio, fin, completo: bool, comp: np.ndarray) -> np.ndarray:
    """Posición, en el momento del pase, del compañero al que iba el pase.

    Se usa la foto del momento del pase en los dos casos, igual que cuando la app evalúa
    las opciones (compañeros donde están en ese instante):
    - Pase completo: el compañero de la foto más cerca de donde terminó el balón
      (si hay uno a menos de 15 m; si no, el punto final).
    - Pase fallido: el compañero que estaba en la dirección del pase. El punto final
      sirve de poco, porque es donde lo cortaron y ahí siempre hay un rival.

    Usar el punto final solo en los completos crea una asimetría (posición futura del
    receptor contra posición actual) que infla el AUC en unos 0,02.
    """
    s, e = np.asarray(inicio, float), np.asarray(fin, float)
    if len(comp) == 0:
        return e
    if completo:
        d = np.linalg.norm(comp - e, axis=1)
        return comp[int(d.argmin())] if d.min() < 15 else e
    largo = np.linalg.norm(e - s)
    direccion = (e - s) / max(largo, 1e-9)
    v = comp - s
    dist = np.linalg.norm(v, axis=1)
    coseno = (v @ direccion) / np.maximum(dist, 1e-9)
    # en la dirección del pase y MÁS ALLÁ del corte (el balón iba hacia él y lo cortaron antes):
    # pesa mucho el ángulo, castiga estar antes del corte y casi nada estar más lejos.
    # Acierta el receptor el 91% de las veces en cortes simulados sobre pases completados
    # (la regla anterior, que pedía una distancia parecida al corte, acertaba el 83%).
    costo = np.where(coseno > 0.7, 30 * (1 - coseno) + np.maximum(0, largo - dist)
                     + 0.1 * np.maximum(0, dist - largo), np.inf)
    return comp[np.argmin(costo)] if np.isfinite(costo).any() else e


def punto_de_perdida(inicio, destino, rivales: np.ndarray) -> np.ndarray:
    """Dónde se perdería el balón si el pase falla: en la línea del pase, frente al rival
    que está más cerca de ella. Sin rivales a la vista, en el destino."""
    s, d = np.asarray(inicio, float), np.asarray(destino, float)
    if len(rivales) == 0:
        return d
    ab = d - s
    t = np.clip(((rivales - s) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
    proyecciones = s + np.outer(t, ab)
    k = int(np.argmin(np.linalg.norm(rivales - proyecciones, axis=1)))
    return proyecciones[k]


def espejo(punto) -> np.ndarray:
    """La misma posición vista desde el rival, que ataca hacia el otro arco."""
    return np.array([LARGO - float(punto[0]), ANCHO - float(punto[1])])
