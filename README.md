# Examen 3 - Análisis de consumo de energía (C++ + Python)

IE313 Algoritmia y Programación / EE463 Programación II - 2026-2

## Estructura

```
cpp/energy_core.cpp      Núcleo de cálculo en C++ (clases PowerMatrix y EnergyCalculator)
python/data_model.py     Tabla de potencias y operaciones de indexación (NumPy)
python/core_bridge.py    Contrato de intercambio Python <-> C++ (subprocess + CSV/JSON)
python/app.py            Interfaz gráfica (Tkinter + Matplotlib)
data/caso_verificacion.csv  Caso obligatorio del enunciado
tests/test_examen3.py    Pruebas automáticas (pytest)
```

## Requisitos

- Compilador C++17 (g++, clang o MSVC) y CMake >= 3.10
- Python 3.10+ con Tkinter
- `pip install -r requirements.txt`

## Compilar el núcleo C++

```bash
cmake -S . -B build
cmake --build build
```

Sin CMake: `g++ -std=c++17 -O2 cpp/energy_core.cpp -o build/energy_core`

> En Windows con Visual Studio el ejecutable puede quedar en `build/Debug/`. Cópielo a `build/` o use g++ (MinGW).

## Ejecutar

```bash
cd python
python app.py
```

1. **Cargar CSV** -> `data/caso_verificacion.csv`
2. Configure Δt = 1 h y tarifa = 800 COP/kWh
3. Elija el tipo de selección y pulse **Calcular selección**
4. Use **Guardar como A / B** y **Comparar A vs B** para comparar dos selecciones
5. **Exportar JSON** guarda la selección y el resultado

## Reproducir las verificaciones

```bash
python -m pytest -v
```

| Prueba | Selección | Esperado |
|---|---|---|
| Caso obligatorio | matriz completa | A=0,4; B=0,6; C=0,2 kWh; total 1,2 kWh; 960 COP |
| Filas y columnas | filas [0,2], columnas [0,2] | [[100,0],[0,100]]; 0,2 kWh; 160 COP |
| Corte | [0:4:2] | filas 0 y 2 |
| Máscara | total ≥ 350 W, todos los equipos | filas 1 y 2; 0,75 kWh; 600 COP |
| Comparación | (filas/col) vs (máscara) | 0,2 vs 0,75 kWh |
| Un solo dato | fila 1, columna 0 | 0,2 kWh; 160 COP |
| Selección vacía / fuera de rango | varias | se rechaza con mensaje |
| Entradas inválidas | CSV vacío, no rectangular, texto, NaN, negativos, Δt ≤ 0, tarifa < 0 | se rechaza con mensaje |

## Modelo

- E_j = Δt/1000 · Σ_{i∈I} P_ij  [kWh]
- E = Σ_{j∈J} E_j  [kWh]
- C = c · E  [COP]
- P_i^total = Σ_{j∈J} P_ij  [W]

## Contrato de intercambio Python <-> C++

**Modo de ejecución:** Python ejecuta `build/energy_core <entrada.csv> <dt_h> <tarifa>` con `subprocess`.

**Entrada (CSV temporal):** primera fila = nombres de los equipos seleccionados; cada fila siguiente = un intervalo seleccionado; valores en W. Dimensión |I| x |J|.

**Salida (JSON por stdout):**

```json
{"ok": true, "filas": 4, "columnas": 3,
 "equipos": ["Equipo A", "Equipo B", "Equipo C"],
 "energia_por_equipo_kWh": [0.4, 0.6, 0.2],
 "energia_total_kWh": 1.2, "costo_COP": 960,
 "potencia_por_intervalo_W": [300, 350, 400, 150]}
```

**Errores:** `{"ok": false, "error": "mensaje"}` con código de salida 1 (tabla vacía o no rectangular, valores no numéricos/no finitos/negativos, Δt ≤ 0, tarifa < 0).

## Indexación (índices desde 0)

- **a) Filas y columnas:** `P[np.ix_(filas, columnas)]` -> todas las combinaciones, en el orden dado.
- **b) Corte:** `P[inicio:fin:paso]` -> inicio incluido, fin excluido, paso > 0; se validan los límites.
- **c) Máscara:** `mascara = P.sum(axis=1) >= umbral` sobre la matriz **original** (todas las columnas); después `P[mascara][:, columnas]`.
