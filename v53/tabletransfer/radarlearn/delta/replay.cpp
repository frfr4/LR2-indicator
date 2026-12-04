// 동결 계수와 제품 C++ 추출기의 원래 열을 읽어 TECH를 독립적으로 재계산한다.
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

std::vector<std::string> fields(const std::string& line) {
    std::vector<std::string> out;
    std::istringstream stream(line);
    for (std::string name; std::getline(stream, name, '\t');) out.push_back(name);
    return out;
}

int main(int argc, char** argv) {
    if (argc != 3) return 1;
    std::ifstream model(argv[1]), source(argv[2]);
    std::string transform, line;
    int combined, bank;
    double bias;
    std::size_t n, count;
    if (!(model >> transform >> combined >> bank >> bias >> n >> count) || bank < 2 || !n ||
        (transform != "log" && transform != "sqrt") || n % bank || count != n + (combined ? n/bank : 0))
        throw std::runtime_error("모델 구성 불일치");
    if (!std::getline(source, line)) throw std::runtime_error("원시 측정 없음");
    auto header = fields(line);
    auto index = [&](const std::string& name) -> std::size_t {
        auto it = std::find(header.begin(), header.end(), name);
        if (it == header.end()) throw std::runtime_error("측정 열 없음");
        return it - header.begin();
    };
    std::vector<std::size_t> columns;
    for (std::size_t i = 0; i < n; ++i) {
        std::string name;
        model >> name;
        columns.push_back(index(name));
    }
    std::vector<double> coefficients(count);
    for (auto& value : coefficients) if (!(model >> value)) throw std::runtime_error("계수 누락");
    const auto md = index("md5"), tech = index("axis_tech");
    std::cout << std::setprecision(17);
    while (std::getline(source, line)) {
        auto row = fields(line);
        std::vector<double> x;
        for (auto i : columns) {
            double value = std::stod(row.at(i));
            x.push_back(transform == "log" ? std::log1p(value) : std::sqrt(value));
        }
        if (combined)
            for (std::size_t i = 0; i < n; i += bank) x.push_back(std::sqrt(x[i] * x[i+1]));
        double y = bias;
        for (std::size_t i = 0; i < x.size(); ++i) y += coefficients[i]*x[i];
        double estimate = std::stod(row.at(tech))*std::exp(y);
        if (!std::isfinite(estimate)) throw std::runtime_error("유한하지 않은 추론");
        std::cout << row.at(md) << '\t' << estimate << '\n';
    }
}
