"""Pruebas de la interfaz: los parametros visibles dependen del modo de seleccion.

Crean la ventana Tkinter oculta (withdraw); se omiten si no hay pantalla disponible.
"""
import sys
import tkinter as tk
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from app import EnergyApp  # noqa: E402

# Variable de cada campo -> nombre corto usado en las aserciones
CAMPOS = {"var_rows": "filas", "var_cols": "columnas", "var_start": "inicio",
          "var_stop": "fin", "var_step": "paso", "var_thr": "umbral"}

ESPERADO = {
    "all": set(),
    "rc": {"filas", "columnas"},
    "slice": {"inicio", "fin", "paso", "columnas"},
    "mask": {"umbral", "columnas"},
}


@pytest.fixture
def app():
    try:
        a = EnergyApp(bridge=object())
    except tk.TclError as e:
        pytest.skip(f"Tkinter sin pantalla: {e}")
    a.withdraw()
    yield a
    a.destroy()


def visibles(app) -> list[str]:
    """Nombres de los campos empaquetados (visibles), en orden de aparicion."""
    por_var = {str(getattr(app, attr)): nombre for attr, nombre in CAMPOS.items()}
    nombres = []
    for fila in app.fields_box.pack_slaves():
        entry = next(w for w in fila.winfo_children() if isinstance(w, tk.ttk.Entry))
        nombres.append(por_var[str(entry.cget("textvariable"))])
    return nombres


def test_modo_inicial_matriz_completa_sin_parametros(app):
    assert app.var_mode.get() == "all"
    assert visibles(app) == []


@pytest.mark.parametrize("modo", ESPERADO)
def test_campos_visibles_segun_modo(app, modo):
    app.var_mode.set(modo)
    assert set(visibles(app)) == ESPERADO[modo]


def test_paso_solo_en_corte(app):
    for modo in ESPERADO:
        app.var_mode.set(modo)
        assert ("paso" in visibles(app)) == (modo == "slice"), modo


def test_filtro_solo_en_mascara(app):
    for modo in ESPERADO:
        app.var_mode.set(modo)
        assert ("umbral" in visibles(app)) == (modo == "mask"), modo


def test_cambiar_de_modo_oculta_los_campos_anteriores(app):
    app.var_mode.set("slice")
    app.var_mode.set("mask")
    assert set(visibles(app)) == ESPERADO["mask"]
    app.var_mode.set("all")
    assert visibles(app) == []


def test_orden_de_los_campos_en_corte(app):
    app.var_mode.set("slice")
    assert visibles(app) == ["inicio", "fin", "paso", "columnas"]


def test_ocultar_campo_conserva_su_valor(app):
    app.var_mode.set("slice")
    app.var_step.set("3")
    app.var_mode.set("mask")
    app.var_mode.set("slice")
    assert app.var_step.get() == "3"


def test_radiobutton_cambia_los_campos(app):
    """Simula el clic del usuario sobre el boton de opcion de mascara."""
    boton = next(w for w in app.fields_box.master.winfo_children()
                 if isinstance(w, tk.ttk.Radiobutton) and w.cget("value") == "mask")
    boton.invoke()
    assert set(visibles(app)) == ESPERADO["mask"]
