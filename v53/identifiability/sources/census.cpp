// 복구한 원본에서 S 선곡 디코더가 보는 노트와 롱노트의 종류를 센다.
#include "model44.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    std::ofstream clocks(argv[2]);
    if (!clocks) return 2;
    std::cout << "md5\tstatus\theads\tkeys\tkey_ln\tscratch\tscratch_ln\ttempo_changes\tstops\ttotal_raw\ttotal_effective\n";
    for (std::string md; std::cin >> md;) {
        try {
            if (md.size()!=32 || md.find_first_not_of("0123456789abcdef")!=std::string::npos) return 2;
            chart_radar::RadarTempo timing;
            const auto file = std::filesystem::path(argv[1]) / (md+".bms");
            const auto chart = chart_radar::decodeChart(file,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
            int keys=0, keyHolds=0, scratch=0, scratchHolds=0, stops=0;
            for (const auto& note : chart.notes) {
                if (note.lane==7) {
                    ++scratch;
                    scratchHolds+=note.end>note.start;
                } else {
                    ++keys;
                    keyHolds+=note.end>note.start;
                }
            }
            for (const auto& change : chart.changes) stops+=change.stop>0.;
            double main=0.;
            const auto full=chart_radar::v37::timeline(chart,timing,main);
            const auto keyboard=chart_radar::v53::independent::keyboard(chart,timing);
            auto micros=[](double t){return static_cast<int64_t>(std::nearbyint(t*1.e6));};
            clocks << md << '\t' << std::count_if(keyboard.begin(),keyboard.end(),[](const auto& row){return row.keys!=0;});
            for (const auto& row:keyboard) if (row.keys)
                clocks << '\t' << micros(row.t) << ' ' << row.keys;
            clocks << '\t' << std::count_if(full.begin(),full.end(),[](const auto& row){return row.keys || row.scratch;});
            for(const auto& row:full) if(row.keys || row.scratch)
                clocks << '\t' << micros(row.t) << ' ' << row.keys << ' ' << row.scratch;
            clocks << '\n';
            std::cout << md << "\tok\t" << chart_radar::gaugeNoteCount(chart) << '\t'
                      << keys << '\t' << keyHolds << '\t' << scratch << '\t' << scratchHolds << '\t'
                      << timing.tempos.size()-1 << '\t' << stops << '\t' << std::setprecision(17) << chart.total << '\t'
                      << (chart.total>0.?chart.total:chart_radar::defaultGaugeTotal(chart_radar::gaugeNoteCount(chart))) << '\n';
        } catch (const std::exception& err) {
            std::cout << md << "\tdecode_error\t0\t0\t0\t0\t0\t0\t0\t0\t0\n";
            std::cerr << md << ' ' << err.what() << '\n';
        }
    }
    return std::cin.eof() && std::cout.good() && clocks.good() ? 0 : 1;
}
