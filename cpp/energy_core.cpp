// energy_core.cpp - Nucleo de calculo en C++ (Examen 3, IE313 / EE463)
//
// Uso:
//   energy_core <entrada.csv> <dt_horas> <tarifa_COP_kWh>
//
// Entrada (CSV): primera fila = nombres de equipos; filas siguientes = potencias
// medias [W] por intervalo. La seleccion (filas/columnas) ya viene hecha desde
// Python: el nucleo calcula sobre la submatriz recibida.
//
// Salida (stdout, JSON):
//   {"ok":true, "equipos":[...], "energia_por_equipo_kWh":[...],
//    "energia_total_kWh":x, "costo_COP":x, "potencia_por_intervalo_W":[...]}
//   o, si hay error:
//   {"ok":false, "error":"mensaje"}   (codigo de salida 1)

#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

std::string trim(const std::string& s) {
    const char* ws = " \t\r\n";
    const auto a = s.find_first_not_of(ws);
    if (a == std::string::npos) return "";
    const auto b = s.find_last_not_of(ws);
    return s.substr(a, b - a + 1);
}

std::vector<std::string> splitCsv(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream ss(line);
    std::string cell;
    while (std::getline(ss, cell, ',')) out.push_back(trim(cell));
    if (!line.empty() && line.back() == ',') out.push_back("");
    return out;
}

// Convierte texto a double; exige que TODO el texto sea numerico y finito.
double parseNumber(const std::string& text, const std::string& where) {
    if (text.empty()) throw std::runtime_error("Valor vacio en " + where);
    std::size_t used = 0;
    double v = 0.0;
    try {
        v = std::stod(text, &used);
    } catch (...) {
        throw std::runtime_error("Valor no numerico '" + text + "' en " + where);
    }
    if (used != text.size())
        throw std::runtime_error("Valor no numerico '" + text + "' en " + where);
    if (!std::isfinite(v))
        throw std::runtime_error("Valor no finito en " + where);
    return v;
}

std::string jsonEscape(const std::string& s) {
    std::string o;
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (c == '\n') o += "\\n";
        else o += c;
    }
    return o;
}

}  // namespace

// Matriz de potencias P[i][j]: i = intervalo, j = equipo.
class PowerMatrix {
public:
    static PowerMatrix fromCsv(const std::string& path) {
        std::ifstream in(path);
        if (!in) throw std::runtime_error("No se pudo abrir el archivo: " + path);

        PowerMatrix m;
        std::string line;
        bool header = true;
        int lineNo = 0;
        while (std::getline(in, line)) {
            ++lineNo;
            if (trim(line).empty()) continue;
            auto cells = splitCsv(line);
            if (header) {
                m.names_ = cells;
                header = false;
                continue;
            }
            if (cells.size() != m.names_.size())
                throw std::runtime_error("Tabla no rectangular (linea " +
                                         std::to_string(lineNo) + ")");
            std::vector<double> row;
            for (std::size_t j = 0; j < cells.size(); ++j) {
                double v = parseNumber(cells[j], "linea " + std::to_string(lineNo) +
                                                     ", columna " + std::to_string(j));
                if (v < 0) throw std::runtime_error("Potencia negativa en linea " +
                                                    std::to_string(lineNo));
                row.push_back(v);
            }
            m.data_.push_back(row);
        }
        if (m.names_.empty() || m.data_.empty())
            throw std::runtime_error("Seleccion sin datos (tabla vacia)");
        return m;
    }

    std::size_t rows() const { return data_.size(); }
    std::size_t cols() const { return names_.size(); }
    double at(std::size_t i, std::size_t j) const { return data_[i][j]; }
    const std::vector<std::string>& names() const { return names_; }

private:
    std::vector<std::string> names_;
    std::vector<std::vector<double>> data_;
};

struct EnergyResult {
    std::vector<double> energyPerDevice;  // kWh
    double totalEnergy = 0.0;             // kWh
    double cost = 0.0;                    // COP
    std::vector<double> powerPerInterval; // W
};

class EnergyCalculator {
public:
    EnergyCalculator(double dtHours, double tariff) : dt_(dtHours), tariff_(tariff) {
        if (!std::isfinite(dt_) || dt_ <= 0) throw std::runtime_error("dt debe ser finito y > 0");
        if (!std::isfinite(tariff_) || tariff_ < 0)
            throw std::runtime_error("La tarifa debe ser finita y >= 0");
    }

    EnergyResult compute(const PowerMatrix& p) const {
        EnergyResult r;
        r.energyPerDevice.assign(p.cols(), 0.0);
        r.powerPerInterval.assign(p.rows(), 0.0);
        for (std::size_t i = 0; i < p.rows(); ++i) {
            for (std::size_t j = 0; j < p.cols(); ++j) {
                r.energyPerDevice[j] += p.at(i, j);   // suma de P_ij sobre i
                r.powerPerInterval[i] += p.at(i, j);  // P_i^total = suma sobre j
            }
        }
        for (double& e : r.energyPerDevice) {
            e *= dt_ / 1000.0;                        // E_j = dt/1000 * suma
            r.totalEnergy += e;                       // E = suma de E_j
        }
        r.cost = tariff_ * r.totalEnergy;             // C = c * E
        return r;
    }

private:
    double dt_;
    double tariff_;
};

static void printArray(std::ostream& os, const std::vector<double>& v) {
    os << '[';
    for (std::size_t k = 0; k < v.size(); ++k) os << (k ? ", " : "") << v[k];
    os << ']';
}

int main(int argc, char* argv[]) {
    std::cout << std::setprecision(12);
    try {
        if (argc != 4)
            throw std::runtime_error("Uso: energy_core <entrada.csv> <dt_horas> <tarifa>");
        const double dt = parseNumber(trim(argv[2]), "dt");
        const double tariff = parseNumber(trim(argv[3]), "tarifa");
        EnergyCalculator calc(dt, tariff);
        PowerMatrix p = PowerMatrix::fromCsv(argv[1]);
        EnergyResult r = calc.compute(p);

        std::cout << "{\"ok\": true, \"filas\": " << p.rows() << ", \"columnas\": " << p.cols()
                  << ", \"equipos\": [";
        for (std::size_t j = 0; j < p.cols(); ++j)
            std::cout << (j ? ", " : "") << '"' << jsonEscape(p.names()[j]) << '"';
        std::cout << "], \"energia_por_equipo_kWh\": ";
        printArray(std::cout, r.energyPerDevice);
        std::cout << ", \"energia_total_kWh\": " << r.totalEnergy
                  << ", \"costo_COP\": " << r.cost << ", \"potencia_por_intervalo_W\": ";
        printArray(std::cout, r.powerPerInterval);
        std::cout << "}\n";
        return 0;
    } catch (const std::exception& e) {
        std::cout << "{\"ok\": false, \"error\": \"" << jsonEscape(e.what()) << "\"}\n";
        return 1;
    }
}
