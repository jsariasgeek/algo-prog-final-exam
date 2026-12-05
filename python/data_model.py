"""Modelo de datos y operaciones de indexacion (seccion 4 del examen).

La matriz P es un arreglo NumPy de forma (intervalos, equipos).
Todos los indices empiezan en cero.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field

import numpy as np


class DataError(ValueError):
    """Error de validacion de datos o de seleccion."""


@dataclass
class Selection:
    """Resultado de una seleccion: submatriz + indices originales usados."""

    description: str
    rows: list[int]
    cols: list[int]
    names: list[str]
    matrix: np.ndarray
    result: dict | None = field(default=None)  # se llena con la respuesta del nucleo C++


class PowerTable:
    """Tabla de potencias [W]: filas = intervalos, columnas = equipos."""

    def __init__(self, names: list[str], matrix: np.ndarray):
        matrix = np.asarray(matrix, dtype=float)
        if matrix.ndim != 2 or matrix.size == 0:
            raise DataError("La tabla esta vacia")
        if matrix.shape[1] != len(names):
            raise DataError("El numero de nombres no coincide con las columnas")
        if not np.all(np.isfinite(matrix)):
            raise DataError("La tabla contiene valores no finitos")
        if np.any(matrix < 0):
            raise DataError("La tabla contiene potencias negativas")
        self.names = list(names)
        self.matrix = matrix

    # ---------- carga ----------
    @classmethod
    def from_csv(cls, path: str) -> "PowerTable":
        with open(path, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]
        if len(rows) < 2:
            raise DataError("La tabla esta vacia (se requiere encabezado y al menos una fila)")
        names = [c.strip() for c in rows[0]]
        data = []
        for k, r in enumerate(rows[1:], start=2):
            if len(r) != len(names):
                raise DataError(f"Tabla no rectangular en la linea {k}")
            fila = []
            for c in r:
                try:
                    v = float(c)
                except ValueError:
                    raise DataError(f"Valor no numerico '{c.strip()}' en la linea {k}") from None
                if not math.isfinite(v):
                    raise DataError(f"Valor no finito en la linea {k}")
                fila.append(v)
            data.append(fila)
        return cls(names, np.array(data))

    @property
    def n_rows(self) -> int:
        return self.matrix.shape[0]

    @property
    def n_cols(self) -> int:
        return self.matrix.shape[1]

    def index_map(self) -> str:
        """Relacion indice -> nombre de equipo, para mostrar al usuario."""
        return ", ".join(f"{j} = {n}" for j, n in enumerate(self.names))

    # ---------- validaciones ----------
    def _check_indices(self, idx: list[int], limit: int, what: str) -> None:
        if not idx:
            raise DataError(f"Seleccion sin datos: no hay {what}")
        for i in idx:
            if not 0 <= i < limit:
                raise DataError(f"Indice de {what} fuera de rango: {i} (valido 0..{limit - 1})")

    def _all_cols_if_empty(self, cols: list[int] | None) -> list[int]:
        return list(range(self.n_cols)) if cols is None else list(cols)

    # ---------- a) filas y columnas explicitas ----------
    def select_rows_cols(self, rows: list[int], cols: list[int]) -> Selection:
        self._check_indices(rows, self.n_rows, "filas")
        self._check_indices(cols, self.n_cols, "columnas")
        # np.ix_ construye todas las combinaciones filas x columnas, conservando el orden.
        sub = self.matrix[np.ix_(rows, cols)]
        return Selection(f"Filas {rows} y columnas {cols}", list(rows), list(cols),
                         [self.names[j] for j in cols], sub)

    # ---------- b) corte start:stop:step ----------
    def select_slice(self, start: int, stop: int, step: int,
                     cols: list[int] | None = None) -> Selection:
        if step <= 0:
            raise DataError("El paso debe ser un entero positivo")
        if not 0 <= start < self.n_rows:
            raise DataError(f"Inicio fuera de rango: {start} (valido 0..{self.n_rows - 1})")
        if not start < stop <= self.n_rows:
            raise DataError(f"Fin invalido: {stop} (debe cumplir {start} < fin <= {self.n_rows})")
        cols = self._all_cols_if_empty(cols)
        self._check_indices(cols, self.n_cols, "columnas")
        rows = list(range(self.n_rows))[start:stop:step]  # inicio incluido, fin excluido
        sub = self.matrix[start:stop:step][:, cols]
        return Selection(f"Corte [{start}:{stop}:{step}], columnas {cols}", rows, cols,
                         [self.names[j] for j in cols], sub)

    # ---------- c) mascara booleana ----------
    def select_mask(self, threshold_w: float, cols: list[int] | None = None) -> Selection:
        """1) mascara sobre la potencia total de la matriz ORIGINAL; 2) despues columnas."""
        if not math.isfinite(threshold_w):
            raise DataError("El umbral debe ser un numero finito")
        cols = self._all_cols_if_empty(cols)
        self._check_indices(cols, self.n_cols, "columnas")
        mask = self.matrix.sum(axis=1) >= threshold_w      # paso 1: filas
        rows = [int(i) for i in np.flatnonzero(mask)]
        if not rows:
            raise DataError(f"Seleccion sin datos: ninguna fila tiene potencia total >= {threshold_w} W")
        sub = self.matrix[mask][:, cols]                    # paso 2: columnas
        return Selection(f"Mascara total >= {threshold_w} W, columnas {cols}", rows, cols,
                         [self.names[j] for j in cols], sub)

    def select_all(self) -> Selection:
        return Selection("Matriz completa", list(range(self.n_rows)), list(range(self.n_cols)),
                         list(self.names), self.matrix.copy())


def parse_index_list(text: str) -> list[int]:
    """'0, 2' -> [0, 2]. Lanza DataError si hay algo no entero."""
    text = text.strip()
    if not text:
        return []
    try:
        return [int(t) for t in text.replace(";", ",").split(",") if t.strip()]
    except ValueError:
        raise DataError(f"Lista de indices invalida: '{text}'") from None
