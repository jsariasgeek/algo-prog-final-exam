"""Pruebas contrastadas con los valores esperados del enunciado (seccion 5).

Requiere el nucleo compilado en build/energy_core. Ejecutar:  python -m pytest -v
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from core_bridge import CoreBridge, CoreError  # noqa: E402
from data_model import DataError, PowerTable  # noqa: E402

DT, TARIFA = 1.0, 800.0


@pytest.fixture(scope="module")
def table():
    return PowerTable.from_csv(str(ROOT / "data" / "caso_verificacion.csv"))


@pytest.fixture(scope="module")
def core():
    return CoreBridge()


def run(core, sel):
    return core.compute(sel.names, sel.matrix, DT, TARIFA)


# ---------------- Caso obligatorio ----------------
def test_caso_obligatorio_completo(table, core):
    r = run(core, table.select_all())
    assert r["energia_por_equipo_kWh"] == pytest.approx([0.4, 0.6, 0.2])
    assert r["energia_total_kWh"] == pytest.approx(1.2)
    assert r["costo_COP"] == pytest.approx(960)
    assert r["potencia_por_intervalo_W"] == pytest.approx([300, 350, 400, 150])


def test_filas_y_columnas(table, core):
    sel = table.select_rows_cols([0, 2], [0, 2])
    assert sel.matrix.tolist() == [[100, 0], [0, 100]]
    r = run(core, sel)
    assert r["energia_total_kWh"] == pytest.approx(0.2)
    assert r["costo_COP"] == pytest.approx(160)


def test_filas_y_columnas_conserva_orden(table):
    sel = table.select_rows_cols([2, 0], [2, 0])
    assert sel.matrix.tolist() == [[100, 0], [0, 100]]
    assert sel.names == ["Equipo C", "Equipo A"]


def test_corte(table):
    sel = table.select_slice(0, 4, 2)
    assert sel.rows == [0, 2]


def test_mascara(table, core):
    sel = table.select_mask(350)
    assert sel.rows == [1, 2]
    r = run(core, sel)
    assert r["energia_total_kWh"] == pytest.approx(0.75)
    assert r["costo_COP"] == pytest.approx(600)


def test_comparacion_de_selecciones(table, core):
    a = run(core, table.select_rows_cols([0, 2], [0, 2]))
    b = run(core, table.select_mask(350))
    assert (a["energia_total_kWh"], b["energia_total_kWh"]) == pytest.approx((0.2, 0.75))
    assert b["costo_COP"] - a["costo_COP"] == pytest.approx(440)


def test_un_solo_dato(table, core):
    sel = table.select_rows_cols([1], [0])
    assert sel.matrix.shape == (1, 1)
    r = run(core, sel)
    assert r["energia_total_kWh"] == pytest.approx(0.2)
    assert r["costo_COP"] == pytest.approx(160)


# ---------------- Selecciones vacias y limites ----------------
@pytest.mark.parametrize("accion", [
    lambda t: t.select_rows_cols([], [0]),
    lambda t: t.select_rows_cols([0], []),
    lambda t: t.select_mask(10_000),
    lambda t: t.select_rows_cols([4], [0]),
    lambda t: t.select_rows_cols([0], [3]),
    lambda t: t.select_slice(0, 4, 0),
    lambda t: t.select_slice(0, 5, 1),
    lambda t: t.select_slice(3, 3, 1),
    lambda t: t.select_slice(-1, 3, 1),
])
def test_selecciones_invalidas(table, accion):
    with pytest.raises(DataError):
        accion(table)


# ---------------- Entradas invalidas (Python) ----------------
@pytest.mark.parametrize("contenido", [
    "",
    "A,B\n",
    "A,B\n1,2\n3\n",
    "A,B\n1,abc\n",
    "A,B\n1,nan\n",
    "A,B\n1,-5\n",
])
def test_csv_invalidos(tmp_path, contenido):
    f = tmp_path / "malo.csv"
    f.write_text(contenido)
    with pytest.raises(DataError):
        PowerTable.from_csv(str(f))


# ---------------- Entradas invalidas (nucleo C++) ----------------
@pytest.mark.parametrize("dt,tarifa", [(0, 800), (-1, 800), (float("inf"), 800), (1, -1), (1, float("nan"))])
def test_parametros_invalidos_en_cpp(core, dt, tarifa):
    with pytest.raises(CoreError):
        core.compute(["A"], np.array([[100.0]]), dt, tarifa)


def test_cpp_rechaza_potencia_negativa(core):
    with pytest.raises(CoreError):
        core.compute(["A"], np.array([[-1.0]]), 1, 800)
