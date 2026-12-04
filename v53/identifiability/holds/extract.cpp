#include "features.hpp"
#include <iostream>
#include <fstream>

using namespace hold_study;

int main(int argc, char** argv) try {
    if (argc != 4) throw std::runtime_error("usage: extract RAW_DIR MD5_LIST OUTPUT_DIR");
    std::filesystem::path charts(argv[1]), dir(argv[3]);
    std::ifstream list(argv[2]);
    std::ofstream full(dir/"full.tsv"), headsOnly(dir/"heads.tsv"), status(dir/"status.tsv");
    if (!list || !full || !headsOnly || !status) throw std::runtime_error("input/output error");
    status << "md5\theads\thold_starts\tcode\n";
    std::vector<hand::Map> maps;
    for (auto order : hand::orders) for (bool device : {false,true}) maps.emplace_back(order,device);
    for (auto stream : {&full,&headsOnly}) {
        *stream << std::setprecision(17) << "md5";
        for (auto order : hand::orders) for (auto device: {"keyboard","controller"})
            for (auto metric : {"fingers_seconds_per_head","pinned_taps_per_head","adjacent_taps_per_head",
                 "pivot_chords_per_head","scratch_interference_per_head","release_with_attack_per_head",
                 "release_return_per_head","hand_tail_mean","hand_peak","pinned_work_rms"})
                *stream << '\t' << order << '_' << device << '_' << metric;
        *stream << '\n';
    }
    for (std::string md; list>>md;) {
        const auto seed = catalogSeed(md);
        const auto file = charts/(md+".bms");
        if (!std::filesystem::is_regular_file(file)) {
            status << md << "\t0\t0\tmissing\n";
            continue;
        }
        try {
            const auto timeline=read(file,seed);
            unsigned heads=0,holds=0;
            for (const auto& edge : timeline.edges) {
                heads += hand::count(edge.heads);
                holds += hand::count(edge.starts);
            }
            std::array<std::array<Features,12>,2> models{};
            for (size_t m=0;m<maps.size();++m) for (int retained=0;retained<2;++retained) {
                auto& vals=models[retained][m];
                vals=measure(timeline.edges,maps[m],bool(m%2),bool(retained));
                for(double v:vals) if (!std::isfinite(v) || v<0 || ((!retained || !holds) && v!=0))
                    throw std::runtime_error("invalid action cost");
            }
            for (int retained=0;retained<2;++retained) {
                std::ostream& stream=retained ? full : headsOnly;
                stream << md;
                for (const auto& vals:models[retained]) for (double v:vals) stream << '\t' << v;
                stream << '\n';
            }
            status << md << '\t' << heads << '\t' << holds << "\tok\n";
        } catch (const std::exception& e) {
            status << md << "\t0\t0\tdecode_error\n";
            std::cerr << md << ' ' << e.what() << '\n';
        }
    }
    if (!list.eof() || !full || !headsOnly || !status) throw std::runtime_error("incomplete extraction");
    return 0;
} catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
