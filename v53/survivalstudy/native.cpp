#include "native.hpp"
#ifdef NEUTRAL_HARD
#include "neutral/native.hpp"
using ReplayModel=neutral_survival::Model;
#else
using ReplayModel=survival_study::Model;
#endif
#include "model44.hpp"
#include <filesystem>
#include <set>

int main(int argc, char** argv) try {
    using namespace survival_study;
    using namespace chart_radar;
    if(argc<2) return 1;
    ReplayModel model(argv[1]);
    std::cout << std::setprecision(17);
    if(argc==2) {
        for(std::string md;std::cin>>md;) {
            Panel p{};
            for(auto& layout:p)for(auto& v:layout)if(!(std::cin>>v))return 1;
            std::cout << md << '\t' << model.delta(p) << '\n';
        }
        return std::cin.eof() && std::cout.good()?0:1;
    }
    std::cout << "case\theads\tTOTAL\tpoor\tbase\tcandidate\n";
    for(int i=2;i<argc;++i) {
        RadarTempo tempo;
        const std::filesystem::path path=argv[i];
        auto chart=decodeChart(path,7,0,&tempo);
        auto m=v44::measure(chart,tempo);
        auto actions=v53::conversion::neutralActions(m);
        const int heads=int(m.heads),normal=int(m.normalTotal);
        double bpm=0.;
        auto frames=v37::timeline(chart,tempo,bpm);
        std::vector<ending_study::Row> rows;
        for(auto& f:frames)if(f.keys||f.scratch)rows.push_back(ending_study::Row{f.t,f.keys,unsigned(f.scratch)});
        std::array<std::vector<Load>,12> all;
        for(int j=0;j<12;++j) {
            all[j]=ending_study::measure(rows,hands::Map(hands::orders[j/2],bool(j%2)),bool(j%2));
        }
        std::set<int> totals={6,49,50,51,64,79,80,96,97,100,120,150,200,220,239,240,241,250,300,
                              normal-1,normal,normal+1,400,500,600,700,1000,2000,5000,10000};
        for(int h=1;h<=10;++h) for(int off:{-1,0,1}) totals.insert(80+16*h+off);
        for(int total:totals) {
            chart.total=total;
            m.total=total;
            m.gaugePath=gauge47::measure(chart,tempo);
            m.recovery=v53::debt::measure(frames,total,heads);
            const auto rule=gauge47::rule(heads,total);
            m.poor=rule.poor;m.gaugeFlags=total<50?8:0;
            const auto s=v53::player_s::estimate(m,chart.judgeRank,actions);
            Panel p{};
#ifdef NEUTRAL_HARD
            constexpr double cost=10.;
#else
            const double cost=rule.poor;
#endif
            for(int j=0;j<12;++j) p[j]=measure(all[j],heads,cost);
            std::cout << path.stem().string() << '\t' << heads << '\t' << total << '\t' << rule.poor
                      << '\t' << s[1] << '\t' << s[1]+model.delta(p) << '\n';
        }
    }
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
