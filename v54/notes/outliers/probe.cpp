// Native source evaluation of post-hoc catalog outliers. No score adjustment.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace cr=chart_radar;
namespace v=cr::v53;

template<class T> void array(const T& values) {
    std::cout<<'[';
    bool comma=false;
    for(const auto& value:values) {
        if(comma)std::cout<<',';
        comma=true;std::cout<<value;
    }
    std::cout<<']';
}

void diagnostic(const v::field::Reading& x,double peak,double work) {
    namespace n=v::open_n;
    const double motor=n::motor(v::independent::Flow,x);
    const double specific=n::specific(v::independent::Flow,x,n::motorMap(motor));
    const double pressure=n::pressure(x);
    const double rate=v::range_m::rate(v::independent::Flow,x);
    const double repeat=n::ref::points*std::sqrt(.5*rate)*v::upper::ramp((rate-.55)/.90);
    const double ratio=std::sqrt(motor/n::ref::motor*pressure/n::ref::pressure);
    const double source=v::returns_o::points(v::independent::Flow,x);
    const auto& b=v::balance::coeff[0];
    const double main=source*(b[0]+b[1]*std::log1p(source/v::balance::centre));
    const double rateTerm=b[2]*std::sqrt(source*v::balance::units[0][0]*std::pow(peak,1.4));
    const double doseTerm=b[3]*std::sqrt(source*v::balance::units[0][1]*std::pow(work,.65));
    const double value=v::balance::scaled(0,source,peak,work);
    std::cout<<"{\"motor\":"<<motor<<",\"specific\":"<<specific
        <<",\"pressure\":"<<pressure<<",\"fit\":"<<n::core(v::independent::Flow,x,specific,pressure)
        <<",\"rate\":"<<rate<<",\"repeat\":"<<repeat
        <<",\"intensity\":"<<n::ref::points*std::pow(ratio,1.65)
        <<",\"a\":"<<x[v::transfer::A]<<",\"b\":"<<x[v::transfer::B]
        <<",\"unit\":"<<x[v::field::Unit]<<",\"risk\":"<<x[v::field::Risk]
        <<",\"gesture\":"<<x[v::field::Gesture]<<",\"source\":"<<source
        <<",\"balance_main\":"<<main<<",\"balance_rate\":"<<rateTerm
        <<",\"balance_work\":"<<doseTerm<<",\"load_peak\":"<<peak
        <<",\"load_work\":"<<work<<",\"unrounded\":"<<value
        <<",\"display\":"<<std::round(value*100.)/100.<<'}';
}

std::pair<cr::DecodedChart,cr::RadarTempo> transform(
        const cr::DecodedChart& original,const cr::RadarTempo& source,
        const std::string& layout,double rate) {
    auto chart=original;auto tempo=source;
    for(auto& note:chart.notes) {
        note.start/=rate;note.end/=rate;
        if(note.lane>=0&&note.lane<7)
            note.lane=int(layout.find(char('1'+note.lane)));
    }
    std::stable_sort(chart.notes.begin(),chart.notes.end(),[](const auto& a,const auto& b) {
        return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
    });
    for(auto& change:chart.changes) {change.time/=rate;change.stop/=rate;}
    tempo.mainVotes.clear();
    for(const auto& [bpm,n]:source.mainVotes)tempo.mainVotes[bpm*rate]+=n;
    for(auto& [time,bpm]:tempo.tempos) {time/=rate;bpm*=rate;}
    for(auto& [beat,bpm]:tempo.beatTempos)bpm*=rate;
    return {chart,tempo};
}

int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);
    bool matrix=false;
    std::vector<std::string> paths;
    for(int i=1;i<argc;++i) {
        if(std::string(argv[i])=="--matrix")matrix=true;
        else paths.emplace_back(argv[i]);
    }
    if(paths.empty())throw std::invalid_argument("probe [--matrix] EXACT_MD5_CHART...");
    const std::vector<std::string> layouts=matrix?
        std::vector<std::string>{"1234567","7654321","1357246","6427531","1324657","7564231"}:
        std::vector<std::string>{"1234567"};
    const std::vector<double> rates=matrix?std::vector<double>{.98,1.,1.02}:std::vector<double>{1.};
    for(const auto& file:paths) {
        const std::filesystem::path path(file);
        const auto md=path.stem().string();
        if(md.size()!=32 || md.find_first_not_of("0123456789abcdef")!=std::string::npos)
            throw std::invalid_argument("Expected exact MD5 filename");
        const unsigned seed=static_cast<unsigned>(std::stoul(md.substr(0,8),nullptr,16));
        cr::RadarTempo sourceTempo;
        const auto original=cr::decodeChart(path,7,seed,&sourceTempo);
        for(const auto& layout:layouts)for(double rate:rates) {
            const auto [chart,tempo]=transform(original,sourceTempo,layout,rate);
            const auto measured=cr::v44::measure(chart,tempo);
            const auto scores=cr::v44::scores(measured);
            const auto lamps=cr::v44::chartLamps(measured,chart.judgeRank);
            const auto& old=measured.actions[v::independent::Flow];
            const double peak=measured.actionLoad.peak[0],work=measured.actionLoad.work[0];
            std::cout<<"{\"md5\":\""<<md<<"\",\"layout\":\""<<layout<<"\",\"rate\":"<<rate
                <<",\"seed\":"<<seed<<",\"heads\":"<<measured.heads<<",\"total\":"<<measured.total
                <<",\"rank\":"<<chart.judgeRank<<",\"scores\":[";
            for(size_t j=0;j<cr::detailOrder.size();++j) {
                if(j)std::cout<<',';
                std::cout<<scores[cr::detailOrder[j]];
            }
            std::cout<<"],\"lamps\":["<<lamps.easy<<','<<lamps.hard
                <<"],\"jack_effort\":"<<measured.actions[3][v::field::Gesture+2]
                <<",\"jack_unrounded\":"<<v::balance::scaled(3,measured.actions[3][v::field::Gesture+2],0.,0.)
                <<",\"flow_original\":";
            array(old);
            std::cout<<",\"stages\":{\"original\":";diagnostic(old,peak,work);
#ifdef V54_RUNTIME
            const auto& product=measured.notesDisplay;
            if(!product.available)throw std::runtime_error("Native measure omitted NOTES display input");
            auto stage=old;
            stage[v::transfer::A]=product.reading[v::transfer::A];
            stage[v::transfer::B]=product.reading[v::transfer::B];
            std::cout<<",\"assist\":";diagnostic(stage,peak,work);
            for(size_t j=0;j<24;++j)stage[v::together::Pressure+j]=product.reading[v::together::Pressure+j];
            std::cout<<",\"pressure\":";diagnostic(stage,peak,work);
            stage[v::field::Unit]=product.reading[v::field::Unit];
            if(stage!=product.reading)throw std::runtime_error("Unexpected NOTES input changed");
            std::cout<<",\"unit\":";diagnostic(stage,peak,work);
            std::cout<<",\"load\":";diagnostic(stage,product.peak,product.work);
            const double actual=v::balance::scaled(0,v::returns_o::points(0,stage),product.peak,product.work);
            if(scores[cr::detailOrder[0]]!=std::round(100.*actual)/100.)
                throw std::runtime_error("Actual native NOTES score differs from diagnostic path");
            std::cout<<"},\"flow_display\":";array(stage);
            const auto keys=v::independent::keyboard(chart,tempo);
            const auto raw=v::transfer::gestures(keys,false),grouped=v::transfer::gestures(keys,true);
            std::array<size_t,8> widths{},selectedWidths{};
            size_t selected=0,first=0,fixed=0,subset=0,singles=0;
            double weightSum=0.;
            for(size_t j=0;j<grouped.size();++j) {
                const auto k=grouped[j].keys;
                const size_t width=v::countKeys(k);
                ++widths[width];
                if(!j) {++first;continue;}
                const auto p=grouped[j-1].keys;
                const double weight=cr::v54::notes::attribution::actionWeight(p,k,grouped[j].t-grouped[j-1].t);
                weightSum+=weight;
                if(weight>0.) {++selected;++selectedWidths[width];}
                else if(k==p)++fixed;
                else if(!(k&~p))++subset;
                else if(width==1 && v::countKeys(p)==1)++singles;
            }
            std::cout<<",\"support\":{\"raw_rows\":"<<raw.size()<<",\"groups\":"<<grouped.size()
                <<",\"selected_groups\":"<<selected<<",\"weight_sum\":"<<weightSum
                <<",\"first\":"<<first<<",\"fixed\":"<<fixed<<",\"subset_release\":"<<subset
                <<",\"single_to_single\":"<<singles<<",\"group_widths\":";
            array(widths);std::cout<<",\"selected_group_widths\":";array(selectedWidths);std::cout<<'}';
#else
            std::cout<<'}';
#endif
            std::cout<<"}\n";
        }
    }
    return !std::cout.good();
}catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 2;}
