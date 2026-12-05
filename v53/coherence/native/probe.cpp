// Fixed-source diagnostics: final conversion before display rounding, gauge
// rules and reading ingredients. Intermediate native rounding is preserved.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;

template<class T> void list(const T& x) {
    std::cout << '['; bool first=true;
    for(double value:x) {if(!first)std::cout<<',';first=false;std::cout<<value;}
    std::cout<<']';
}
std::pair<cr::DecodedChart,cr::RadarTempo> transform(
        const cr::DecodedChart& original,const cr::RadarTempo& source,
        const std::string& layout,double rate,double total) {
    auto c=original;auto t=source;
    for(auto& n:c.notes) {
        n.start/=rate;n.end/=rate;
        if(n.lane>=0 && n.lane<7)n.lane=int(layout.find(char('1'+n.lane)));
    }
    std::stable_sort(c.notes.begin(),c.notes.end(),[](const auto& a,const auto& b){
        return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};});
    for(auto& x:c.changes){x.time/=rate;x.stop/=rate;}
    t.mainVotes.clear();for(const auto& [bpm,n]:source.mainVotes)t.mainVotes[bpm*rate]+=n;
    for(auto& [time,bpm]:t.tempos){time/=rate;bpm*=rate;}
    for(auto& [beat,bpm]:t.beatTempos)bpm*=rate;
    if(total>=0)c.total=total;
    return {c,t};
}
std::array<double,8> raw(const cr::v44::Sections& m) {
    cr::Scores source{};
    source[cr::Stamina]=v::open_n::endurance(m.pattern.stamina);
    source[cr::Soflan]=v::open_n::reading(m.scrollReading.dose(),cr::v46::visualEnergy(m.scrollReading.context));
    const auto movement=v::returns_o::score(m.actions);
    for(size_t a=0;a<movement.size();++a)source[cr::detailOrder[v::study::primary[a]]]=movement[a];
    std::array<double,8> out{};
    for(size_t j=0;j<8;++j) {
        const auto a=cr::detailOrder[j];
        const auto score=(j==3 || j==4)?m.actions[j][v::field::Gesture+2]:source[a];
        out[j]=v::balance::scaled(j,score,j==7?m.human[a][6]:m.actionLoad.peak[j],
            j==7?m.human[a][7]:m.actionLoad.work[j]);
    }
    return out;
}
int main(int argc,char**argv)try {
    if(argc<3)throw std::invalid_argument("probe --matrix|--totals CHART...");
    const bool matrix=std::string(argv[1])=="--matrix";
    const bool totals=std::string(argv[1])=="--totals";
    if(!matrix&&!totals)throw std::invalid_argument("invalid mode");
    std::cout<<std::setprecision(17);
    for(int i=2;i<argc;++i) {
        const std::filesystem::path path(argv[i]);cr::RadarTempo timing;
        const auto source=cr::decodeChart(path,7,0,&timing);
        const std::vector<std::string> layouts=matrix?std::vector<std::string>{"1234567","7654321","1357246","6427531","1324657","7564231"}:std::vector<std::string>{"1234567"};
        const std::vector<double> rates=matrix?std::vector<double>{.98,1.,1.02}:std::vector<double>{1.};
        const std::vector<double> headers=totals?std::vector<double>{300.,500.,1000.}:std::vector<double>{-1.};
        for(const auto& layout:layouts)for(double rate:rates)for(double total:headers) {
            const auto [c,t]=transform(source,timing,layout,rate,total);
            const auto m=cr::v44::measure(c,t);const auto s=cr::v44::scores(m);const auto exact=raw(m);
            const auto a=v::conversion::neutralActions(m);
            v::conversion::Input input{};const auto prior=v::conversion::estimate(m,c.judgeRank,a,&input);
            const auto g=v::player_s::estimate(m,c.judgeRank,a);const auto lamp=cr::v44::chartLamps(m,c.judgeRank);
            std::array<double,8> displayed{};
            for(size_t j=0;j<8;++j){displayed[j]=s[cr::detailOrder[j]];
                if(std::round(exact[j]*100.)/100.!=displayed[j])throw std::runtime_error("rounding identity failed");}
            std::cout<<"{\"md5\":\""<<path.stem().string()<<"\",\"layout\":\""<<layout<<"\",\"rate\":"<<rate<<",\"total\":"<<c.total
                <<",\"heads\":"<<m.heads<<",\"rank\":"<<c.judgeRank<<",\"duration\":"<<m.duration<<",\"average_density\":"<<m.avgDensity
                <<",\"gauge_flags\":"<<m.gaugeFlags<<",\"radar\":";list(displayed);
            std::cout<<",\"radar_before_final_rounding\":";list(exact);
            std::cout<<",\"lamps\":";list(std::array<double,2>{lamp.easy,lamp.hard});
            std::cout<<",\"gauge_unrounded\":";list(g);
            std::cout<<",\"gauge_prior_r\":";list(prior);
            std::cout<<",\"neutral_actions\":";list(a);
            std::cout<<",\"easy_cost\":";list(input.ec);
            std::cout<<",\"hard_cost\":";list(input.hc);
            std::cout<<",\"gauge_path\":{ ";
            for(size_t j=0;j<m.gaugePath.size();++j){if(j)std::cout<<',';std::cout<<'"'<<cr::gauge47::names[j]<<"\":"<<m.gaugePath[j];}
            const auto& r=m.scrollReading;
            std::cout<<"},\"reading\":{\"dose\":"<<r.dose()<<",\"decisions\":"<<cr::v46::visualEnergy(r.context)
                <<",\"equivalent_seconds\":"<<r.equivalentSeconds<<",\"peak\":"<<r.peak<<",\"upper\":"<<r.upper<<",\"sustained\":"<<r.sustained
                <<",\"context\":";list(r.context);std::cout<<"}}\n";
        }
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
