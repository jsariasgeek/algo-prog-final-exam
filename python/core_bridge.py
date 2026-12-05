"""Contrato de intercambio Python <-> C++.

Python escribe la submatriz seleccionada en un CSV temporal (encabezado = nombres
de equipos, valores en W), ejecuta el binario con subprocess y lee el JSON que el
nucleo imprime en stdout. Ver README para el formato completo.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

EXE_NAME = "energy_core.exe" if sys.platform.startswith("win") else "energy_core"
DEFAULT_EXE = Path(__file__).resolve().parent.parent / "build" / EXE_NAME


class CoreError(RuntimeError):
    """Error reportado por el nucleo C++ o al ejecutarlo."""


class CoreBridge:
    def __init__(self, exe_path: str | os.PathLike | None = None):
        self.exe_path = Path(exe_path) if exe_path else DEFAULT_EXE

    def compute(self, names: list[str], matrix: np.ndarray, dt_h: float, tariff: float) -> dict:
        if not self.exe_path.exists():
            raise CoreError(f"No se encontro el nucleo C++ en {self.exe_path}. Compile primero.")
        fd, tmp = tempfile.mkstemp(suffix=".csv", prefix="seleccion_")
        try:
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(names)
                for row in np.atleast_2d(matrix):
                    w.writerow([repr(float(v)) for v in row])
            proc = subprocess.run([str(self.exe_path), tmp, str(dt_h), str(tariff)],
                                  capture_output=True, text=True, timeout=30)
        finally:
            os.remove(tmp)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            raise CoreError(f"Respuesta invalida del nucleo: {proc.stdout!r} {proc.stderr!r}") from None
        if not data.get("ok"):
            raise CoreError(data.get("error", "Error desconocido en el nucleo C++"))
        return data
