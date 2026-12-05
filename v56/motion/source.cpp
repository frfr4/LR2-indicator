// Read-only motion observations from the adopted v54 source. No fitting.
#include "model44.hpp"
#include <iomanip>
#include <iostream>
namespace cr=chart_radar;
namespace v=cr::v53;
namespace f=v::fingering;
template<class T> void vector(const T& x) {
    std::cout<<'[';bool comma=false;for(auto z:x){if(comma)std::cout<<',';comma=true;std::cout<<z;}std::cout<<']';
}
struct Row {double t,count;f::Vector work;};
template<class Rows> std::vector<Row> trace(const Rows& rows,const f::Map& map,bool controller) {
    f::Hand h[2]{};double before=0.,wheel=0.;std::vector<Row> out;
    for(const auto& row:rows) {
        const unsigned mask=unsigned(row.keys)&127u;
        const double n=f::count(mask)+int(bool(row.scratch));if(!n)continue;
        const double dt=row.t-before,decay=std::exp(-dt/.24),slow=std::exp(-dt/2.8);
        const auto a=h[0].act(row.t,map.hand[mask][0],row.scratch,controller,decay,slow);
        const auto b=h[1].act(row.t,map.hand[mask][1],false,controller,decay,slow);
        f::Vector x{};for(size_t j=0;j<f::Channels;++j)x[j]=std::hypot(a[j],b[j]);
        x[f::Skew]=std::abs(a[f::Rate]-b[f::Rate]);wheel*=decay;
        x[f::Wheel]+=wheel*f::count(map.hand[mask][0])/.24;if(row.scratch)wheel+=controller?1.70:1.05;
        auto cost=[](const f::Vector& z){return z[f::Rate]+.34*z[f::Endurance]+1.20*z[f::Return]+
            .65*z[f::Separate]+.68*z[f::Pivot]+.52*z[f::Turn]+.42*z[f::Chord];};
        x[f::Effort]=std::hypot(cost(a),cost(b))+.17*x[f::Skew]+.35*x[f::Wheel];
        out.push_back({row.t,n,x});before=row.t;
    }
    return out;
}
void section(const std::vector<Row>& trace,double start,double stop) {
    f::Vector means{};double n=0.;
    for(const auto& row:trace)if(row.t>start&&row.t<=stop){n+=row.count;for(size_t j=0;j<means.size();++j)means[j]+=row.count*row.work[j];}
    for(auto& x:means)if(n)x/=n;
    std::cout<<"{\"start_seconds\":"<<start<<",\"end_seconds\":"<<stop<<",\"heads\":"<<n<<",\"action_mean\":";vector(means);std::cout<<'}';
}
void profile(const std::string& id,const cr::DecodedChart& chart,const cr::RadarTempo& timing) {
    const auto measured=cr::v44::measure(chart,timing);auto nominal=chart;nominal.total=measured.normalTotal;
    const auto standard=cr::v44::measure(nominal,timing);
    v::conversion::Input originalInput{},nominalInput{};
    v::conversion::estimate(measured,chart.judgeRank,v::conversion::neutralActions(measured),&originalInput);
    v::conversion::estimate(standard,chart.judgeRank,v::conversion::neutralActions(standard),&nominalInput);
    double main=0.;const auto frames=cr::v37::timeline(chart,timing,main);
    std::vector<v::tempo_q::Sample> onsets;for(const auto& row:frames)onsets.push_back({std::nearbyint(row.t*1e6)*1e-6,unsigned(row.keys)&127u,bool(row.scratch)});
    std::cout<<"{\"md5\":\""<<id<<"\",\"kind\":\"profile\",\"TOTAL_invariant_hands\":"<<(measured.hands==standard.hands?"true":"false")
        <<",\"TOTAL_invariant_neutral_basis\":"<<((originalInput.easy==nominalInput.easy&&originalInput.hard==nominalInput.hard)?"true":"false")<<",\"conditions\":[";
    for(size_t i=0;i<12;++i) {
        if(i)std::cout<<',';const auto* order=f::orders[i/2];const bool controller=i%2;
        const auto rows=trace(onsets,f::Map(order,controller),controller);
        double sum=0.,high=-1.,end=0.;size_t left=0;
        for(size_t k=0;k<rows.size();++k){sum+=rows[k].count*rows[k].work[f::Effort];
            while(left<k&&rows[left].t<=rows[k].t-4.){sum-=rows[left].count*rows[left].work[f::Effort];++left;}
            if(sum>high){high=sum;end=rows[k].t;}}
        std::cout<<"{\"layout\":\""<<order<<"\",\"device\":\""<<(controller?"controller":"keyboard")<<"\",\"profile\":[";
        for(size_t j=0;j<f::Moments;++j){if(j)std::cout<<',';vector(measured.hands[i][j]);}
        std::cout<<"],\"peak_four_seconds_by_integrated_effort\":";section(rows,end-4.,end);
        std::cout<<",\"last_eight_seconds\":";section(rows,rows.back().t-8.,rows.back().t);std::cout<<'}';
    }
    std::cout<<"]}\n";
}
void matrix(const std::string& id,const cr::DecodedChart& original,const cr::RadarTempo& timing) {
    for(const auto* order:f::orders)for(double rate:{.98,1.,1.02}) {
        auto chart=original;auto tempo=timing;
        for(auto& note:chart.notes){note.start/=rate;note.end/=rate;if(note.lane<7)note.lane=std::string(order).find(char('1'+note.lane));}
        std::stable_sort(chart.notes.begin(),chart.notes.end(),[](auto a,auto b){return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};});
        for(auto& c:chart.changes){c.time/=rate;c.stop/=rate;}
        tempo.mainVotes.clear();for(auto [bpm,n]:timing.mainVotes)tempo.mainVotes[bpm*rate]+=n;
        for(auto& [time,bpm]:tempo.tempos){time/=rate;bpm*=rate;}for(auto& [beat,bpm]:tempo.beatTempos)bpm*=rate;
        const auto m=cr::v44::measure(chart,tempo);const auto scores=cr::v44::scores(m);
        std::cout<<"{\"md5\":\""<<id<<"\",\"kind\":\"speed\",\"layout\":\""<<order<<"\",\"speed\":"<<rate
            <<",\"JACK_raw\":"<<v::balance::scaled(3,m.actions[3][v::field::Gesture+2],0.,0.)<<",\"JACK_display\":"<<scores[cr::Jack]<<"}\n";
    }
}
int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);bool speeds=false;
    for(int i=1;i<argc;++i){const std::filesystem::path path(argv[i]);if(path=="--speeds"){speeds=true;continue;}
        const auto id=path.stem().string();cr::RadarTempo timing;
        const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&timing);
        if(speeds)matrix(id,chart,timing);else profile(id,chart,timing);
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
