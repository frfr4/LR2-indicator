// Export inference inputs from the installed S+JACK source without changing it.
// Outputs contain chart identities and belong in the private working directory.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <type_traits>

namespace cr=chart_radar;
namespace v=cr::v53;

template<class T> void jsonArray(const T& x) {
    if constexpr(std::is_arithmetic_v<T>)std::cout<<x;
    else {
        std::cout<<'[';bool first=true;
        for(const auto& item:x){if(!first)std::cout<<',';first=false;jsonArray(item);}
        std::cout<<']';
    }
}
void quoted(const std::string& s) {
    std::cout<<'"';
    constexpr const char* hex="0123456789abcdef";
    for(unsigned char c:s) {
        if(c=='"'||c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c/16]<<hex[c%16];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
std::vector<std::string> split(const std::string& value) {
    std::istringstream in(value);std::vector<std::string> out;std::string s;
    while(std::getline(in,s,','))out.push_back(s);
    if(out.empty())throw std::invalid_argument("empty list");
    return out;
}
std::vector<double> numbers(const std::string& value) {
    std::vector<double> out;
    for(const auto& s:split(value)){size_t used=0;const double x=std::stod(s,&used);
        if(used!=s.size()||!std::isfinite(x))throw std::invalid_argument("invalid number");out.push_back(x);}
    return out;
}
std::pair<cr::DecodedChart,cr::RadarTempo> transform(
        const cr::DecodedChart& original,const cr::RadarTempo& source,
        const std::string& layout,double rate,double total) {
    auto c=original;auto t=source;
    for(auto& n:c.notes) {
        n.start/=rate;n.end/=rate;
        if(n.lane>=0&&n.lane<7)n.lane=int(layout.find(char('1'+n.lane)));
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
std::array<double,8> rawRadar(const cr::v44::Sections& m) {
    cr::Scores source{};
    source[cr::Stamina]=v::open_n::endurance(m.pattern.stamina);
    source[cr::Soflan]=v::open_n::reading(m.scrollReading.dose(),cr::v46::visualEnergy(m.scrollReading.context));
    const auto movement=v::returns_o::score(m.actions);
    for(size_t a=0;a<movement.size();++a)source[cr::detailOrder[v::study::primary[a]]]=movement[a];
    std::array<double,8> out{};
    for(size_t j=0;j<8;++j) {
        const auto a=cr::detailOrder[j];
        const auto score=(j==3||j==4)?m.actions[j][v::field::Gesture+2]:source[a];
        out[j]=v::balance::scaled(j,score,j==7?m.human[a][6]:m.actionLoad.peak[j],
            j==7?m.human[a][7]:m.actionLoad.work[j]);
    }
    return out;
}
int main(int argc,char**argv)try {
    std::vector<std::string> layouts={"1234567"},paths;
    std::vector<double> rates={1.},totals={-1.};
    for(int i=1;i<argc;++i) {
        const std::string arg(argv[i]);
        if(arg=="--matrix") {layouts={"1234567","7654321","1357246","6427531","1324657","7564231"};rates={.98,1.,1.02};}
        else if(arg=="--layouts"||arg=="--rates"||arg=="--totals") {
            if(++i>=argc)throw std::invalid_argument("missing option value");
            if(arg=="--layouts")layouts=split(argv[i]);
            else if(arg=="--rates")rates=numbers(argv[i]);
            else totals=numbers(argv[i]);
        } else if(arg.rfind("--",0)==0)throw std::invalid_argument("unknown option");
        else paths.push_back(arg);
    }
    if(paths.empty())throw std::invalid_argument("export [--matrix] [--layouts CSV] [--rates CSV] [--totals CSV] CHART...");
    for(const auto& layout:layouts) {auto s=layout;std::sort(s.begin(),s.end());if(s!="1234567")throw std::invalid_argument("invalid layout");}
    for(double rate:rates)if(!(rate>0.))throw std::invalid_argument("rate must be positive");
    std::cout<<std::setprecision(17);
    for(const auto& name:paths) {
        const std::filesystem::path path(name);cr::RadarTempo timing;
        const auto source=cr::decodeChart(path,7,0,&timing);
        for(const auto& layout:layouts)for(double rate:rates)for(double total:totals) {
            const auto [c,t]=transform(source,timing,layout,rate,total);
            const auto m=cr::v44::measure(c,t);const auto scores=cr::v44::scores(m);const auto exact=rawRadar(m);
            const auto a=v::conversion::neutralActions(m);
            v::conversion::Input input{};const auto prior=v::conversion::estimate(m,c.judgeRank,a,&input);
            const auto xe=v::player_s::encode(m,input.easy,false),xh=v::player_s::encode(m,input.hard,true);
            const auto g=v::player_s::estimate(m,c.judgeRank,a);
            const auto lamp=cr::v44::chartLamps(m,c.judgeRank);
            namespace e=v::player_s::weights::easy;namespace h=v::player_s::weights::hard;
            const auto& w=v::player_s::weights::blend;
            const auto easy=v::player_s::evaluate(xe,input.ec,w[0],e::mean,e::scale,e::quantum,e::center,e::alpha,e::cost);
            const auto hard=v::player_s::evaluate(xh,input.hc,w[1],h::mean,h::scale,h::quantum,h::center,h::alpha,h::cost);
            std::array<double,8> displayed{};
            for(size_t j=0;j<8;++j){displayed[j]=scores[cr::detailOrder[j]];
                if(std::round(exact[j]*100.)/100.!=displayed[j])throw std::runtime_error("radar rounding identity failed");}
            if(input.valid) {
                const double clear=(1.-w[2])*easy.stars+w[2]*(hard.neutral-easy.advantage);
                if(g!=std::array<double,2>{.2*prior[0]+.8*clear,.2*prior[1]+.8*hard.stars})
                    throw std::runtime_error("S component identity failed");
            }
            std::cout<<"{\"chart\":";quoted(path.stem().string());
            std::cout<<",\"layout\":";quoted(layout);
            std::cout<<",\"rate\":"<<rate<<",\"total\":"<<c.total<<",\"normal_total\":"<<m.normalTotal
                <<",\"heads\":"<<m.heads<<",\"rank\":"<<c.judgeRank<<",\"duration\":"<<m.duration
                <<",\"average_density\":"<<m.avgDensity<<",\"gauge_flags\":"<<m.gaugeFlags
                <<",\"valid\":"<<(input.valid?"true":"false")<<",\"radar\":";jsonArray(displayed);
            std::cout<<",\"radar_before_final_rounding\":";jsonArray(exact);
            std::cout<<",\"lamps\":";jsonArray(std::array<double,2>{lamp.easy,lamp.hard});
            std::cout<<",\"gauge_unrounded\":";jsonArray(g);
            std::cout<<",\"gauge_prior_r\":";jsonArray(prior);
            std::cout<<",\"neutral_actions\":";jsonArray(a);
            std::cout<<",\"easy_coordinates\":";jsonArray(xe);
            std::cout<<",\"hard_coordinates\":";jsonArray(xh);
            std::cout<<",\"easy_base_coordinates\":";jsonArray(input.easy);
            std::cout<<",\"hard_base_coordinates\":";jsonArray(input.hard);
            std::cout<<",\"easy_cost\":";jsonArray(input.ec);
            std::cout<<",\"hard_cost\":";jsonArray(input.hc);
            std::cout<<",\"s_components\":";jsonArray(std::array<double,6>{easy.stars,easy.neutral,easy.advantage,hard.stars,hard.neutral,hard.advantage});
            std::cout<<",\"hands\":";jsonArray(m.hands);
            std::cout<<",\"sequence\":";jsonArray(m.sequence);
            std::cout<<",\"gauge_path\":{ ";
            for(size_t j=0;j<m.gaugePath.size();++j){if(j)std::cout<<',';quoted(cr::gauge47::names[j]);std::cout<<':'<<m.gaugePath[j];}
            std::cout<<"}}\n";
        }
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
