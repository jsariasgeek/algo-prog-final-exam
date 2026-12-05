"""Interfaz grafica (Tkinter + Matplotlib) - Examen 3.

Eventos principales (que operacion ejecuta cada boton):
  * "Cargar CSV"         -> on_load()      : lee la tabla y muestra indices <-> equipos
  * "Calcular seleccion" -> on_compute()   : arma la seleccion (a/b/c), la envia al nucleo C++,
                                             muestra submatriz, resultados y grafica
  * "Guardar como A/B"   -> on_store(slot) : guarda la ultima seleccion calculada
  * "Comparar A vs B"    -> on_compare()   : tabla comparativa de las dos selecciones
  * "Exportar JSON"      -> on_export()    : guarda la ultima seleccion y su resultado
"""
from __future__ import annotations

import json
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from core_bridge import CoreBridge, CoreError
from data_model import DataError, PowerTable, Selection, parse_index_list


class EnergyApp(tk.Tk):
    def __init__(self, bridge: CoreBridge | None = None):
        super().__init__()
        self.title("Analisis de consumo de energia - Examen 3")
        self.geometry("1100x720")
        self.bridge = bridge or CoreBridge()
        self.table: PowerTable | None = None
        self.last: Selection | None = None
        self.slots: dict[str, Selection] = {}
        self._build_ui()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        left = ttk.Frame(self, padding=8)
        left.pack(side=tk.LEFT, fill=tk.Y)
        right = ttk.Frame(self, padding=8)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        ttk.Button(left, text="Cargar CSV", command=self.on_load).pack(fill=tk.X)
        self.lbl_map = ttk.Label(left, text="Sin datos", wraplength=260, foreground="gray")
        self.lbl_map.pack(fill=tk.X, pady=4)

        params = ttk.LabelFrame(left, text="Parametros", padding=6)
        params.pack(fill=tk.X, pady=4)
        self.var_dt = tk.StringVar(value="1")
        self.var_tariff = tk.StringVar(value="800")
        self._entry(params, "Δt [h]", self.var_dt)
        self._entry(params, "Tarifa [COP/kWh]", self.var_tariff)

        sel = ttk.LabelFrame(left, text="Seleccion (indices desde 0)", padding=6)
        sel.pack(fill=tk.X, pady=4)
        self.var_mode = tk.StringVar(value="all")
        for text, val in [("Matriz completa", "all"), ("a) Filas y columnas", "rc"),
                          ("b) Corte inicio:fin:paso", "slice"), ("c) Mascara booleana", "mask")]:
            ttk.Radiobutton(sel, text=text, value=val, variable=self.var_mode).pack(anchor=tk.W)
        self.var_rows = tk.StringVar(value="0, 2")
        self.var_cols = tk.StringVar(value="")
        self.var_start, self.var_stop, self.var_step = (tk.StringVar(value="0"),
                                                       tk.StringVar(value="4"),
                                                       tk.StringVar(value="2"))
        self.var_thr = tk.StringVar(value="350")

        # Campos de parametros: cada uno se muestra solo en los modos que lo usan.
        self.fields_box = ttk.Frame(sel)
        self.fields_box.pack(fill=tk.X, pady=(4, 0))
        f_rows = self._entry(self.fields_box, "Filas", self.var_rows)
        f_start = self._entry(self.fields_box, "Inicio", self.var_start)
        f_stop = self._entry(self.fields_box, "Fin (excluido)", self.var_stop)
        f_step = self._entry(self.fields_box, "Paso", self.var_step)
        f_thr = self._entry(self.fields_box, "Filtro: umbral [W]", self.var_thr)
        f_cols = self._entry(self.fields_box, "Columnas (vacio = todas)", self.var_cols)
        self.mode_fields = {
            "all": [],
            "rc": [f_rows, f_cols],
            "slice": [f_start, f_stop, f_step, f_cols],
            "mask": [f_thr, f_cols],
        }
        self.var_mode.trace_add("write", lambda *_: self._update_fields())
        self._update_fields()

        ttk.Button(left, text="Calcular seleccion", command=self.on_compute).pack(fill=tk.X, pady=(8, 2))
        row = ttk.Frame(left)
        row.pack(fill=tk.X)
        ttk.Button(row, text="Guardar como A", command=lambda: self.on_store("A")).pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(row, text="Guardar como B", command=lambda: self.on_store("B")).pack(side=tk.LEFT, expand=True, fill=tk.X)
        ttk.Button(left, text="Comparar A vs B", command=self.on_compare).pack(fill=tk.X, pady=2)
        ttk.Button(left, text="Exportar JSON", command=self.on_export).pack(fill=tk.X, pady=2)

        self.tree = ttk.Treeview(right, show="headings", height=8)
        self.tree.pack(fill=tk.X)
        self.txt = tk.Text(right, height=10, font=("Courier", 10))
        self.txt.pack(fill=tk.X, pady=6)
        self.fig = Figure(figsize=(6, 3), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    @staticmethod
    def _entry(parent, label, var) -> ttk.Frame:
        f = ttk.Frame(parent)
        f.pack(fill=tk.X, pady=1)
        ttk.Label(f, text=label, width=22).pack(side=tk.LEFT)
        ttk.Entry(f, textvariable=var, width=12).pack(side=tk.LEFT, fill=tk.X, expand=True)
        return f

    def _update_fields(self) -> None:
        """Muestra solo los campos que usa el modo de seleccion activo."""
        for frame in self.fields_box.winfo_children():
            frame.pack_forget()
        for frame in self.mode_fields.get(self.var_mode.get(), []):
            frame.pack(fill=tk.X, pady=1)

    # -------------------------------------------------------------- eventos
    def on_load(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            self.table = PowerTable.from_csv(path)
        except (DataError, OSError) as e:
            messagebox.showerror("Error al cargar", str(e))
            return
        self.lbl_map.config(text=f"{self.table.n_rows} intervalos (filas 0..{self.table.n_rows - 1})\n"
                                 f"Equipos: {self.table.index_map()}", foreground="black")
        self._show_matrix(self.table.select_all())

    def build_selection(self) -> Selection:
        if self.table is None:
            raise DataError("Primero cargue un CSV")
        cols = parse_index_list(self.var_cols.get()) or None
        mode = self.var_mode.get()
        if mode == "rc":
            return self.table.select_rows_cols(parse_index_list(self.var_rows.get()),
                                               cols if cols else list(range(self.table.n_cols)))
        if mode == "slice":
            try:
                a, b, s = int(self.var_start.get()), int(self.var_stop.get()), int(self.var_step.get())
            except ValueError:
                raise DataError("Inicio, fin y paso deben ser enteros") from None
            return self.table.select_slice(a, b, s, cols)
        if mode == "mask":
            return self.table.select_mask(self._float(self.var_thr, "Umbral"), cols)
        return self.table.select_all()

    def on_compute(self) -> None:
        try:
            dt = self._float(self.var_dt, "Δt")
            tariff = self._float(self.var_tariff, "Tarifa")
            sel = self.build_selection()
            sel.result = self.bridge.compute(sel.names, sel.matrix, dt, tariff)
        except (DataError, CoreError) as e:
            messagebox.showerror("Entrada invalida", str(e))
            return
        self.last = sel
        self._show_matrix(sel)
        self._show_result(sel)
        self._plot(sel)

    def on_store(self, slot: str) -> None:
        if not self.last:
            messagebox.showinfo("Sin seleccion", "Calcule una seleccion primero")
            return
        self.slots[slot] = self.last
        self.txt.insert(tk.END, f"\nGuardada como {slot}: {self.last.description}\n")

    def on_compare(self) -> None:
        if not {"A", "B"} <= self.slots.keys():
            messagebox.showinfo("Comparar", "Guarde dos selecciones (A y B)")
            return
        self.txt.delete("1.0", tk.END)
        self.txt.insert(tk.END, f"{'':10}{'A':>30}{'B':>30}\n")
        a, b = self.slots["A"], self.slots["B"]
        for label, fa, fb in [
            ("Filas", a.rows, b.rows), ("Equipos", a.names, b.names),
            ("E [kWh]", round(a.result["energia_total_kWh"], 6), round(b.result["energia_total_kWh"], 6)),
            ("C [COP]", round(a.result["costo_COP"], 2), round(b.result["costo_COP"], 2)),
        ]:
            self.txt.insert(tk.END, f"{label:10}{str(fa):>30}{str(fb):>30}\n")

    def on_export(self) -> None:
        if not self.last:
            messagebox.showinfo("Exportar", "No hay resultados para exportar")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            payload = {"seleccion": self.last.description, "filas": self.last.rows,
                       "columnas": self.last.cols, "submatriz_W": self.last.matrix.tolist(),
                       "resultado": self.last.result}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _float(var: tk.StringVar, name: str) -> float:
        try:
            v = float(var.get().replace(",", "."))
        except ValueError:
            raise DataError(f"{name} debe ser numerico") from None
        if not math.isfinite(v):
            raise DataError(f"{name} debe ser finito")
        return v

    def _show_matrix(self, sel: Selection) -> None:
        cols = ["Intervalo"] + [f"{j}: {n} [W]" for j, n in zip(sel.cols, sel.names)]
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = cols
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=110, anchor=tk.CENTER)
        for i, row in zip(sel.rows, sel.matrix):
            self.tree.insert("", tk.END, values=[i] + [f"{v:g}" for v in row])

    def _show_result(self, sel: Selection) -> None:
        r = sel.result
        self.txt.delete("1.0", tk.END)
        self.txt.insert(tk.END, f"{sel.description}  (calculado en C++)\n")
        for n, e in zip(r["equipos"], r["energia_por_equipo_kWh"]):
            self.txt.insert(tk.END, f"  E[{n}] = {e:.6g} kWh\n")
        self.txt.insert(tk.END, f"  Energia total = {r['energia_total_kWh']:.6g} kWh\n")
        self.txt.insert(tk.END, f"  Costo = {r['costo_COP']:.2f} COP\n")

    def _plot(self, sel: Selection) -> None:
        self.ax.clear()
        p = sel.result["potencia_por_intervalo_W"]
        self.ax.bar([str(i) for i in sel.rows], p, color="#3b6ea5")
        self.ax.set_xlabel("Intervalo (indice original)")
        self.ax.set_ylabel("Potencia total [W]")
        self.ax.set_title("Potencia total por intervalo")
        self.fig.tight_layout()
        self.canvas.draw()


if __name__ == "__main__":
    EnergyApp().mainloop()
