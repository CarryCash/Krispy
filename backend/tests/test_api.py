import numpy as np
import pytest
from fastapi.testclient import TestClient

from fantasma.analisis import MODELOS

pytestmark = pytest.mark.skipif(not (MODELOS / "pase.joblib").exists(),
                                reason="faltan los modelos entrenados")


@pytest.fixture(scope="module")
def cliente():
    import api
    with TestClient(api.app) as c:
        yield c


def test_info_y_partidos(cliente):
    info = cliente.get("/api/info").json()
    assert len(info["version"]["id"]) == 10
    assert info["equipo"] == "Ecuador" and 0.5 < info["metricas"]["auc_ecuador"] < 1
    partidos = cliente.get("/api/partidos").json()
    assert len(partidos) == 3


def test_pase_en_metros_y_coherente(cliente):
    pid = cliente.get("/api/partidos").json()[0]["id"]
    pases = cliente.get(f"/api/partidos/{pid}/pases").json()
    assert pases
    d = cliente.get(f"/api/partidos/{pid}/pases/{pases[0]['id']}").json()
    for x, y in [d["origen"], *d["companeros"], *d["rivales"]]:
        assert -2 <= x <= 107 and -2 <= y <= 70   # cancha de 105 x 68 m
    real = d["real"]
    assert 0 < real["p_exito"] < 1
    assert real["valor"] == pytest.approx(real["ataque"] - real["riesgo"], abs=1e-3)
    if d["fantasma"]:
        assert d["fantasma"]["valor"] - real["valor"] >= 0.01 - 1e-6


def test_partido_desconocido_da_404(cliente):
    assert cliente.get("/api/partidos/1/pases").status_code == 404


def test_goles_y_procedencia_del_destino(cliente):
    partidos = cliente.get("/api/partidos").json()
    qatar = next(p for p in partidos if p["local"] == "Qatar")
    goles = cliente.get(f"/api/partidos/{qatar['id']}/goles").json()
    assert [g["equipo"] for g in goles] == ["Ecuador", "Ecuador"]
    pases = cliente.get(f"/api/partidos/{qatar['id']}/pases").json()
    assert {p["destino"] for p in pases} <= {"receptor", "punto_final", "estimado"}
    assert all(p["destino"] == "estimado" for p in pases if not p["completo"])


def test_mapa_de_control(cliente):
    pid = cliente.get("/api/partidos").json()[0]["id"]
    pase = cliente.get(f"/api/partidos/{pid}/pases").json()[0]
    m = cliente.get(f"/api/partidos/{pid}/pases/{pase['id']}/control").json()
    assert m["columnas"] == 105 and m["filas"] == 68
    valores = [v for col in m["grilla"] for v in col if v is not None]
    assert valores and all(0 <= v <= 1 for v in valores)
    assert any(v is None for col in m["grilla"] for v in col)  # fuera de cámara


def test_posesion_en_la_perspectiva_de_ecuador(cliente):
    pid = cliente.get("/api/partidos").json()[0]["id"]
    pase = cliente.get(f"/api/partidos/{pid}/pases").json()[50]
    pasos = cliente.get(f"/api/partidos/{pid}/pases/{pase['id']}/posesion").json()
    assert sum(p["es_el_pase"] for p in pasos) == 1
    assert all(-2 <= x <= 107 and -2 <= y <= 70 for p in pasos for x, y in [p["origen"], *p["ecuador"], *p["rival"]])
    # orden temporal
    t = [(p["periodo"], p["minuto"], p["segundo"]) for p in pasos]
    assert t == sorted(t)


def test_pase_al_espacio(cliente):
    pid = cliente.get("/api/partidos").json()[0]["id"]
    for pase in cliente.get(f"/api/partidos/{pid}/pases").json()[:30]:
        e = cliente.get(f"/api/partidos/{pid}/pases/{pase['id']}/espacio").json()
        if e is None:
            continue
        assert e["control"] >= 0.6 and 0 < e["p_exito"] < 1
        d = cliente.get(f"/api/partidos/{pid}/pases/{pase['id']}").json()
        pies = min(((e["x"] - x) ** 2 + (e["y"] - y) ** 2) ** 0.5 for x, y in d["companeros"])
        assert pies >= 3 - 1e-6  # es espacio, no los pies de un compañero
        return
    pytest.fail("ningún pase tuvo opción al espacio")


def test_confianza_y_rangos(cliente):
    pid = cliente.get("/api/partidos").json()[0]["id"]
    d = cliente.get(f"/api/partidos/{pid}/pases/{cliente.get(f'/api/partidos/{pid}/pases').json()[0]['id']}").json()
    assert d["confianza"] in ("alta", "media", "baja")
    lo, hi = d["real"]["p_rango"]
    assert 0 <= lo <= d["real"]["p_exito"] <= hi <= 1


def test_reto(cliente):
    a = cliente.get("/api/reto?semilla=1").json()
    b = cliente.get("/api/reto?semilla=1").json()
    assert a == b and len(a) == 10 and len({x["id"] for x in a}) == 10
    detalles = [cliente.get(f"/api/partidos/{x['partido']}/pases/{x['id']}").json() for x in a]
    assert sum(d["fantasma"] is not None for d in detalles) == 6
    assert all(len(d["companeros"]) >= 3 for d in detalles)


def test_juego(cliente):
    eqs = cliente.get("/api/juego/equipos").json()
    assert any(e["original"] == "Ecuador" for e in eqs) and len(eqs) == 48
    s = cliente.get("/api/juego/situacion?equipo=Ecuador&semilla=3").json()
    assert len(s["opciones"]) == len(s["companeros"]) >= 3
    m = s["modelo"]
    assert m in ("tiro", "espacio") or (isinstance(m, str) and m.startswith("alto:")) or 0 <= m < len(s["opciones"])
    assert len(s["altos"]) == len(s["opciones"]) and all(0 < o["p_exito"] < 1 for o in s["altos"])
    o = s["opciones"][0]
    sig = cliente.get(f"/api/juego/situacion?equipo=Ecuador&semilla=4&x={o['x']}&y={o['y']}").json()
    assert ((sig["origen"][0] - o["x"]) ** 2 + (sig["origen"][1] - o["y"]) ** 2) ** 0.5 < 20
    assert cliente.get("/api/juego/situacion?equipo=Narnia").status_code == 404


def test_xg_razonable():
    from fantasma.analisis import MODELOS
    from fantasma.xg import ModeloXG
    m = ModeloXG.cargar(MODELOS / "xg.json")
    cerca, lejos = m.tiro((94, 34), []), m.tiro((80, 34), [])
    assert 0.1 < cerca < 0.5 and lejos < cerca and m.tiro((50, 34), []) == 0.0


def test_juego_espacio_y_penales(cliente):
    s = cliente.get("/api/juego/situacion?equipo=Ecuador&semilla=5").json()
    assert s["jugador"]
    assert s["modelo"] in ("tiro", "espacio") or isinstance(s["modelo"], int)
    if s["espacio"]:
        assert 0 <= s["espacio"]["receptor"] < len(s["companeros"])
    c = s["companeros"][0]
    cerca = cliente.get(f"/api/juego/valorar?id={s['id']}&x={s['origen'][0] + 1}&y={s['origen'][1]}").json()
    assert cerca["valido"] is False
    lejos = cliente.get(f"/api/juego/valorar?id={s['id']}&x=104&y=1").json()
    assert "valido" in lejos
    pen = cliente.get("/api/juego/penales").json()
    assert 0.5 < pen["conversion"] < 0.9 and set(pen["zonas"]) == {"izquierda", "centro", "derecha"}


def test_evaluar_ia_pequeno():
    """El simulador corre, las políticas son comparables y tirar siempre no termina en pérdidas."""
    import evaluar_ia
    r = evaluar_ia.evaluar(ataques=15, repeticiones=1, semilla=3)
    p = r["politicas"]
    assert set(p) == set(evaluar_ia.POLITICAS)
    assert p["ia"]["diferencia_con_ia"] == 0
    assert p["tira_ya"]["pierden_balon"] == 0 and p["tira_ya"]["terminan_en_tiro"] == 1
    for v in p.values():
        assert 0 <= v["goles_por_ataque"] < 1


def test_juego_defender(cliente):
    """Mover defensores cambia las opciones, pero ninguno se mueve más de 5 m."""
    s = cliente.get("/api/juego/situacion", params={"equipo": "Ecuador", "semilla": 4}).json()
    lejos = [[x - 20, y] for x, y in s["rivales"]]
    d = cliente.post("/api/juego/defender", json={"id": s["id"], "rivales": lejos}).json()
    import math
    for a, b in zip(d["rivales"], s["rivales"]):
        assert math.dist(a, b) <= 5.0001
    assert cliente.post("/api/juego/defender", json={"id": s["id"], "rivales": [[1, 1]]}).status_code == 422


def test_plan():
    """Con más pases por delante el ataque nunca vale menos; sin pases, la IA tira."""
    from fantasma import plan
    g = plan.grillas()["Ecuador"]
    assert g.shape == (plan.PASES, 105, 68)
    assert (np.diff(g, axis=0) >= -1e-6).all()
    assert 0 <= g.min() and g.max() < 1
    d = plan.decidir(g, 0.05, [[60, 30], [70, 40]], [0.9, 0.5], [0.4, 0.3], pases_hechos=plan.PASES)
    assert d["accion"] == "tiro"
    d = plan.decidir(g, 0.0, [[60, 30], [70, 40]], [0.9, 0.5], [0.4, 0.3], pases_hechos=0)
    assert d["accion"] in (0, 1, "alto:0", "alto:1")
