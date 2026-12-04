#include "../../identifiability/events/events.hpp"
#include "measure.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr = chart_radar;
namespace tg = cr::v53::techgrip;

int main(int argc, char** argv) try {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(17);
    const std::string mode = argc>=2 ? argv[1] : "";
    if (argc==3 && mode=="--price") {
        const double price = std::stod(argv[2]);
        if (!std::isfinite(price) || price<0.) return 1;
        for (double base,work;std::cin>>base;) {
            if (!(std::cin>>work) || !std::isfinite(base) || !std::isfinite(work) || work<0.) return 2;
            std::cout << base+price*work << '\n';
        }
    } else if (argc==2 && mode=="--bms") {
        for (std::string line;std::getline(std::cin,line);) {
            const std::filesystem::path path(line);
            const auto md = path.stem().string();
            cr::RadarTempo tempo;
            const auto chart = cr::decodeChart(path,7,cr::event_sidecar::catalogSeed(md),&tempo);
            const auto keys=cr::v53::tempo_q::source(cr::v53::independent::keyboard(chart,tempo));
            std::cout << md << '\t' << tg::measure(keys) << '\n';
        }
    } else if (argc==2 && mode=="--clocks") {
        for (std::string line;std::getline(std::cin,line);) {
            std::istringstream in(line);
            std::string md,skip;
            if (!(in>>md)) return 2;
            for (int i=0;i<73;++i) if (!(in>>skip)) return 2;
            size_t n;
            if (!(in>>n)) return 2;
            std::vector<cr::v53::tempo_q::Sample> rows(n);
            for (auto& row : rows) {
                long long us;
                if (!(in>>us>>row.keys)) return 2;
                row.t = us*1.e-6;
            }
            std::cout << md << '\t' << tg::measure(rows) << '\n';
        }
    } else return 1;
    return std::cin.eof() && std::cout.good() ? 0 : 3;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 4; }
