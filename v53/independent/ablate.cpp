// Compare the same key timeline with and without turntable contacts.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
int main(int argc, char** argv) try {
    std::cout << std::fixed << std::setprecision(2);
    for (int i=1; i<argc; ++i) {
        const std::filesystem::path path(argv[i]);
        const auto md=path.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        std::cout << md;
        for (int bare=0; bare<2; ++bare) {
            if (bare) chart.notes.erase(std::remove_if(chart.notes.begin(),chart.notes.end(),
                [](const Note& n){ return n.lane==7; }),chart.notes.end());
            const auto scores=v44::scores(v44::measure(chart,tempo));
            for (auto axis : detailOrder) std::cout << '\t' << scores[axis];
#ifdef DIRECT_ONLY
            break;
#endif
        }
        std::cout << '\n';
    }
    return !std::cout.good();
} catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
