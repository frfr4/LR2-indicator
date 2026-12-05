// Add neutral absorption coordinates to the already frozen 163/cost inputs.
#include "model44.hpp"
#include "../history/absorbing.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <type_traits>

namespace cr=chart_radar;
namespace ab=gaugefit_absorbing;

template<class T> void array(const T& x) {
    if constexpr(std::is_arithmetic_v<T>) {
        if constexpr(std::is_floating_point_v<T>){if(std::isfinite(x))std::cout<<x;else std::cout<<"null";}
        else std::cout<<x;
    }
    else {std::cout<<'[';bool first=true;for(const auto& v:x){if(!first)std::cout<<',';first=false;array(v);}std::cout<<']';}
}
void quote(const std::string& x) {
    std::cout<<'"';constexpr char hex[]="0123456789abcdef";
    for(unsigned char c:x) {
        if(c=='"'||c=='\\')std::cout<<'\\'<<char(c);
        else if(c<32)std::cout<<"\\u00"<<hex[c/16]<<hex[c%16];
        else std::cout<<char(c);
    }
    std::cout<<'"';
}
std::vector<std::string> split(const std::string& s) {
    std::istringstream in(s);std::vector<std::string> out;std::string v;
    while(std::getline(in,v,','))out.push_back(v);
    if(out.empty())throw std::invalid_argument("empty list");return out;
}
std::vector<double> numbers(const std::string& s) {
    std::vector<double> out;
    for(const auto& v:split(s)){std::size_t used=0;double x=std::stod(v,&used);
        if(used!=v.size()||!std::isfinite(x))throw std::invalid_argument("invalid number");out.push_back(x);}
    return out;
}
std::pair<cr::DecodedChart,cr::RadarTempo> transform(const cr::DecodedChart& original,
        const cr::RadarTempo& timing,const std::string& layout,double rate,double total) {
    auto c=original;auto t=timing;
    for(auto& n:c.notes){n.start/=rate;n.end/=rate;
        if(n.lane>=0&&n.lane<7)n.lane=int(layout.find(char('1'+n.lane)));}
    std::stable_sort(c.notes.begin(),c.notes.end(),[](const auto& a,const auto& b){
        return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};});
    for(auto& x:c.changes){x.time/=rate;x.stop/=rate;}
    t.mainVotes.clear();for(const auto& [bpm,n]:timing.mainVotes)t.mainVotes[bpm*rate]+=n;
    for(auto& [time,bpm]:t.tempos){time/=rate;bpm*=rate;}
    for(auto& [beat,bpm]:t.beatTempos)bpm*=rate;
    if(total>=0.)c.total=total;
    return {c,t};
}

int main(int argc,char** argv)try {
    ab::Options options;
    std::vector<std::string> layouts={"1234567"},files;
    std::vector<double> rates={1.},totals={-1.};
    for(int i=1;i<argc;++i) {
        const std::string arg=argv[i];
        if(arg=="--matrix"){layouts={"1234567","7654321","1357246","6427531","1324657","7564231"};rates={.98,1.,1.02};}
        else if(arg=="--paths"||arg=="--ratio"||arg=="--mode-mask"||arg=="--layouts"||arg=="--rates"||arg=="--totals") {
            if(++i>=argc)throw std::invalid_argument("missing option value");
            if(arg=="--paths")options.paths=unsigned(std::stoul(argv[i]));
            else if(arg=="--ratio")options.ratio=std::stod(argv[i]);
            else if(arg=="--mode-mask")options.mode_mask=unsigned(std::stoul(argv[i]));
            else if(arg=="--layouts")layouts=split(argv[i]);
            else if(arg=="--rates")rates=numbers(argv[i]);
            else totals=numbers(argv[i]);
        } else if(arg.rfind("--",0)==0)throw std::invalid_argument("unknown option");
        else files.push_back(arg);
    }
    if(files.empty())throw std::invalid_argument("export_absorbing [--matrix] [--paths N] [--ratio R] [--mode-mask 1|2|3] [--layouts CSV] [--rates CSV] [--totals CSV] CHART...");
    for(const auto& layout:layouts){auto s=layout;std::sort(s.begin(),s.end());if(s!="1234567")throw std::invalid_argument("layout");}
    for(double rate:rates)if(!(rate>0.))throw std::invalid_argument("positive speed required");
    if(!(options.ratio>1.)||!std::isfinite(options.ratio))throw std::invalid_argument("ratio");
    if(!options.mode_mask||(options.mode_mask&~3u))throw std::invalid_argument("mode mask");
    ab::shocks(options.paths); // Validate path count before decoding originals.
    std::cout<<std::setprecision(17);
    for(const auto& file:files) {
        const std::filesystem::path path=file;cr::RadarTempo timing;
        const auto original=cr::decodeChart(path,7,0,&timing);
        for(const auto& layout:layouts)for(double rate:rates)for(double total:totals) {
            const auto [chart,tempo]=transform(original,timing,layout,rate,total);
            double bpm=0.;const auto frames=cr::v37::timeline(chart,tempo,bpm);
            std::vector<ab::Row> rows;unsigned heads=0;
            for(const auto& frame:frames)if((frame.keys&127u)||frame.scratch) {
                rows.push_back({std::nearbyint(frame.t*1.e6)*1.e-6,unsigned(frame.keys)&127u,unsigned(bool(frame.scratch))});
                heads+=ab::hand::count(rows.back().keys)+rows.back().wheel;
            }
            ab::Diagnostics diagnostic;const auto raw=ab::measure(rows,chart.judgeRank,options,&diagnostic);
            std::cout<<"{\"chart\":";quote(path.stem().string());std::cout<<",\"layout\":";quote(layout);
            std::cout<<",\"rate\":"<<rate<<",\"total\":"<<chart.total<<",\"rank\":"<<chart.judgeRank
                     <<",\"heads\":"<<heads<<",\"paths\":"<<options.paths<<",\"ratio\":"<<options.ratio
                     <<",\"mode_mask\":"<<options.mode_mask
                     <<",\"path_evaluations\":"<<diagnostic.evaluations
                     <<",\"observed_hard_reentries\":"<<diagnostic.coarseHardReentries<<",\"raw\":";array(raw);
            std::cout<<",\"independent\":";
            if(options.mode_mask&1u)array(ab::transform(raw,0));else std::cout<<"null";
            std::cout<<",\"clustered\":";
            if(options.mode_mask&2u)array(ab::transform(raw,1));else std::cout<<"null";
            std::cout<<",\"stable_columns\":[0,1,4,5]}\n";std::cout.flush();
        }
    }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
