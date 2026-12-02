// Compare the original chart, scratch removal only, and the archived neutral-gauge ablation.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

using namespace chart_radar;

void write(const std::string& id, const char* variant, const DecodedChart& chart, const RadarTempo& tempo) {
    double bpm = 0.;
    const auto frames = v37::timeline(chart, tempo, bpm);
    const auto hand = v53::measureMotion(frames, chart.notes);
    const auto measured = v44::measure(chart, tempo);
    const auto scores = v44::scores(measured);
    std::cout << id << '\t' << variant;
    for (auto a : detailOrder) std::cout << '\t' << scores[a];
    // Starts use the first retained onset as their origin, as in the archived data.
    const double origin = chart.notes.empty() ? 0. : chart.notes.front().start;
    for (auto ch : {v53::Retaps, v53::GripChanges, v53::FreshKeys, v53::ScratchHeads}) {
        std::cout << '\t' << hand.signal[ch][v53::Max4] << '\t';
        if (hand.signal[ch][v53::Max4] > 0.) std::cout << origin + hand.fourStart[ch];
        else std::cout << "NA";
    }
    std::cout << '\n';
}

int main(int argc, char** argv) try {
    if (argc<2) return 1;
    std::cout << std::fixed << std::setprecision(4)
              << "md5\tvariant\tNOTES\tTECH\tDELAY\tJACK\tCHORD\tSTAMINA\tSCRATCH\tSOF-LAN"
                 "\tretap_rate4\tretap_start_s\tgrip_rate4\tgrip_start_s\tfresh_rate4\tfresh_start_s"
                 "\tscratch_rate4\tscratch_start_s\n";
    for (int i=1;i<argc;++i) {
        const auto path=std::filesystem::path(argv[i]);
        const auto id=path.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&tempo);
        write(id,"full",chart,tempo);
        chart.notes.erase(std::remove_if(chart.notes.begin(), chart.notes.end(),
            [](const Note& n){return n.lane==7;}),chart.notes.end());
        write(id,"without_scratch",chart,tempo);
        chart.judgeRank=2;
        chart.total=0.;
        write(id,"without_scratch_neutral_gauge",chart,tempo);
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
