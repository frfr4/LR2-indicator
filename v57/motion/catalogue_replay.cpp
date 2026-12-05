// Replay exact-BMS physical terms through the exported product function.
// This neither decodes a lossy clock nor implements a second score formula.
#include "model44.hpp"
#include "../runtime/return_balance_v57.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>

int main() try {
    std::ios::sync_with_stdio(false);
    std::cout << std::setprecision(17);
    std::string line;
    while (std::getline(std::cin,line)) {
        std::istringstream input(line);
        std::string id,extra;
        chart_radar::v57::runtime::Terms terms{};
        if (!(input>>id) || id.size()!=32 || id.find_first_not_of("0123456789abcdef")!=std::string::npos)
            throw std::invalid_argument("Expected a complete chart identity");
        for (double& value:terms)
            if (!(input>>value) || !std::isfinite(value) || value<0.)
                throw std::invalid_argument("Invalid physical input term");
        if (input>>extra) throw std::invalid_argument("Unexpected physical input term");
        const auto value=chart_radar::v57::runtime::raw(terms);
        std::cout << id;
        for (double x:value) {
            if (!std::isfinite(x) || x<0.) throw std::runtime_error("Invalid runtime result");
            std::cout << '\t' << x;
        }
        for (double x:value) std::cout << '\t' << std::round(100.*x)/100.;
        std::cout << '\n';
    }
    return !std::cout.good();
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
