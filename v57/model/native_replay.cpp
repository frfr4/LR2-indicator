// Saved-coefficient native product-path replay; no fitting, no product edits.
#include "native_candidate.hpp"
#include <fstream>
#include <iostream>
#include <iomanip>
namespace cr=chart_radar;namespace jf=cr::v57::jack_family;
int main(int argc,char** argv)try {
    if(argc<3)return 2;
    std::ifstream in(argv[1]);jf::Features coefficients{};
    for(auto& c:coefficients)if(!(in>>c)||!std::isfinite(c)||c<0.)return 2;
    std::cout<<std::setprecision(17);
    if(std::string(argv[2])=="--basis") {
        for(std::string id;std::cin>>id;) {
            jf::Features x{};for(auto& v:x)if(!(std::cin>>v))return 2;
            const auto raw=jf::predict(x,coefficients);
            std::cout<<id;for(double x:raw)std::cout<<'\t'<<x;
            for(double x:raw)std::cout<<'\t'<<std::round(100.*x)/100.;std::cout<<'\n';
        }
        return std::cin.eof()?0:2;
    }
    for(int arg=2;arg<argc;++arg) {
        const std::filesystem::path path(argv[arg]);const auto id=path.stem().string();
        cr::RadarTempo timing;const auto original=cr::decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&timing);
        for(const char* layout:cr::v53::fingering::orders)for(double rate:{.98,1.,1.02}) {
            auto chart=original;auto tempo=timing;
            for(auto& n:chart.notes){n.start/=rate;n.end/=rate;if(n.lane>=0&&n.lane<7)n.lane=std::string(layout).find(char('1'+n.lane));}
            std::stable_sort(chart.notes.begin(),chart.notes.end(),[](auto a,auto b){return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};});
            for(auto& c:chart.changes){c.time/=rate;c.stop/=rate;}
            tempo.mainVotes.clear();for(auto [bpm,n]:timing.mainVotes)tempo.mainVotes[bpm*rate]+=n;
            for(auto& [t,bpm]:tempo.tempos){t/=rate;bpm*=rate;}for(auto& [beat,bpm]:tempo.beatTempos)bpm*=rate;
            const auto measured=cr::v44::measure(chart,tempo);
            const auto before=cr::v44::scores(measured);const auto lampsBefore=cr::v44::chartLamps(measured,chart.judgeRank);
            const auto after=jf::candidateScores(measured,coefficients);const auto lampsAfter=cr::v44::chartLamps(measured,chart.judgeRank);
            const auto feature=jf::basis(measured);const auto raw=jf::predict(feature,coefficients);
            std::cout<<"{\"id\":\""<<id<<"\",\"layout\":\""<<layout<<"\",\"rate\":"<<rate<<",\"baseline\":[";
            for(size_t j=0;j<8;++j){if(j)std::cout<<',';std::cout<<before[cr::detailOrder[j]];}
            std::cout<<"],\"candidate\":[";for(size_t j=0;j<8;++j){if(j)std::cout<<',';std::cout<<after[cr::detailOrder[j]];}
            std::cout<<"],\"raw_JCT\":["<<raw[0]<<','<<raw[1]<<','<<raw[2]<<"],\"features8\":[";
            for(size_t j=0;j<feature.size();++j){if(j)std::cout<<',';std::cout<<feature[j];}
            std::cout<<"],\"lamps_before\":["<<lampsBefore.easy<<','<<lampsBefore.hard<<"],\"lamps_after\":["<<lampsAfter.easy<<','<<lampsAfter.hard<<"]}\n";
        }
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
