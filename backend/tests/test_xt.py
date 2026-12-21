import numpy as np
import pandas as pd

from fantasma.xt import COLUMNAS, FILAS, ExpectedThreat


def test_xt_aprende_que_cerca_del_arco_vale_mas():
    # partido inventado: tiros cerca del arco que a veces son gol, y pases que avanzan
    filas = []
    for _ in range(50):
        filas.append({"type": "Shot", "shot_type": "Open Play", "location": [100, 34],
                      "shot_outcome": "Goal"})
        filas.append({"type": "Shot", "shot_type": "Open Play", "location": [100, 34],
                      "shot_outcome": "Saved"})
        filas.append({"type": "Pass", "pass_type": np.nan, "location": [50, 34],
                      "pass_end_location": [100, 34], "pass_outcome": np.nan})
        filas.append({"type": "Pass", "pass_type": np.nan, "location": [50, 34],  # pase perdido
                      "pass_end_location": [100, 34], "pass_outcome": "Incomplete"})
    ev = pd.DataFrame(filas)
    ev["carry_end_location"] = None
    xt = ExpectedThreat.entrenar(ev)
    assert xt.grilla.shape == (COLUMNAS, FILAS)
    assert 0 <= xt.grilla.min() and xt.grilla.max() <= 1
    assert xt.valor((100, 34)) > xt.valor((50, 34)) > xt.valor((10, 34))
