#include "model44.hpp"
#include "roles.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
using namespace chart_radar;
namespace r = v53::axisroles;
namespace c = v53::chordstudy;
namespace f = v53::fingering;

int main(int argc, char** argv) try {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(17);
    if (argc == 2 && std::string(argv[1]) == "scale") {
        for (double jack,chord; std::cin >> jack >> chord;) {
            std::cout << v53::balance::scaled(3,jack,0.,0.) << '\t'
                      << v53::balance::scaled(4,chord,0.,0.) << '\n';
        }
    } else if (argc == 8 && std::string(argv[1]) == "price") {
        const double p = std::stod(argv[2]);
        r::Prices prices;
        for (size_t i=0; i<prices.size(); ++i) prices[i] = std::stod(argv[3+i]);
        for (double j, h; std::cin >> j >> h;) {
            r::Features work;
            for (auto& v : work) if (!(std::cin >> v)) return 2;
            const auto z = r::price(j,h,work,prices,p);
            std::cout << z[0] << '\t' << z[1] << '\n';
        }
    } else if (argc >= 3) {
        std::vector<std::string> orders;
        std::vector<c::Geometry> maps;
        std::istringstream requested(argv[2]);
        for (std::string order; requested >> order;) {
            auto sorted = order;
            std::sort(sorted.begin(), sorted.end());
            if (sorted != "1234567") return 3;
            orders.push_back(order);
            for (bool pad : {false,true}) maps.emplace_back(f::Map(order.c_str(),pad));
        }
        if (orders.empty()) return 3;
        if (std::string(argv[1]) == "clocks" && argc == 3) {
            for (std::string md; std::cin >> md;) {
                double skip;
                for (int i=0; i<73; ++i) if (!(std::cin >> skip)) return 4;
                size_t n;
                if (!(std::cin >> n)) return 4;
                std::vector<c::Event> rows(n);
                for (auto& row : rows) {
                    long long us;
                    if (!(std::cin >> us >> row.keys)) return 4;
                    row.t = us*1.e-6;
                }
                if (!(std::cin >> n)) return 4;
                for (size_t j=0; j<3*n; ++j) if (!(std::cin >> skip)) return 4;
                std::cout << md;
                for (double speed : {.98,1.,1.02})
                    for (const auto& g : maps)
                        for (double v : r::measure(rows,g,speed)) std::cout << '\t' << v;
                std::cout << '\n';
            }
        } else if (std::string(argv[1]) == "bms") {
            for (int i=3; i<argc; ++i) {
                const std::filesystem::path path(argv[i]);
                RadarTempo tempo;
                const auto chart = decodeChart(path,7,0,&tempo);
                const auto keys = v53::tempo_q::source(v53::independent::keyboard(chart,tempo));
                std::vector<c::Event> rows;
                for (const auto& e : keys) rows.push_back({e.t,e.keys});
                for (size_t k=0; k<orders.size(); ++k) {
                    auto moved = keys;
                    for (auto& e : moved) {
                        unsigned bits=0;
                        for (unsigned s=0; s<7; ++s)
                            if (e.keys & (1u<<s)) bits |= 1u << orders[k].find(char('1'+s));
                        e.keys=bits;
                    }
                    const auto pair = v53::tempo_q::measure(moved,chart.total);
                    std::cout << path.stem().string() << '\t' << orders[k];
                    for (size_t a=0; a<2; ++a) std::cout << '\t' << v53::balance::scaled(3+a,pair[a],0.,0.);
                    for (size_t dev=0; dev<2; ++dev)
                        for (double v : r::measure(rows,maps[2*k+dev],1.)) std::cout << '\t' << v;
                    std::cout << '\n';
                }
            }
            return std::cout.good()?0:8;
        } else return 1;
    } else return 1;
    return std::cin.eof() && std::cout.good()?0:6;
} catch (const std::exception& ex) {
    std::cerr << ex.what() << '\n';
    return 7;
}
