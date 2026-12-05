// Native v54 source diagnosis and research-only event measurements.
#include "mechanics.hpp"
#include "mechanisms.hpp"
#include "../model/basis.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>
namespace cr=chart_radar;namespace v=cr::v53;namespace f=v::fingering;
namespace m=cr::v57::motion;namespace jf=cr::v57::jack_family;
using Rows=std::vector<v::tempo_q::Sample>;
template<class T> void list(const T& values){std::cout<<'[';bool comma=false;for(auto x:values){if(comma)std::cout<<',';comma=true;std::cout<<x;}std::cout<<']';}
std::string quote(const std::string& s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<c;else if(c<32)o<<"\\u"<<std::hex<<std::setw(4)<<std::setfill('0')<<unsigned(c);else o<<c;}o<<'"';return o.str();}
unsigned remap(unsigned keys,const std::string& order){unsigned out=0;for(size_t i=0;i<7;++i)if(keys&(1u<<(order[i]-'1')))out|=1u<<i;return out;}
Rows transformed(Rows rows,const std::string& order,double rate){for(auto& r:rows){r.t/=rate;r.keys=remap(r.keys,order);}return rows;}
Rows repeated(unsigned key,size_t n,double step){Rows rows;for(size_t i=0;i<n;++i)rows.push_back({double(i)*step,key,false});return rows;}
std::vector<std::pair<std::string,Rows>> fixtures(){
    std::vector<std::pair<std::string,Rows>> out;
    out.emplace_back("single4",repeated(1,4,.1));out.emplace_back("single32",repeated(1,32,.1));
    out.emplace_back("single36",repeated(1,36,.1));
    out.emplace_back("fixed_pair4",repeated(3,4,.1));out.emplace_back("fixed_pair32",repeated(3,32,.1));
    out.emplace_back("fixed_pair36",repeated(3,36,.1));
    out.emplace_back("fixed_four12_8Hz",repeated(85,12,.125));
    for(unsigned length:{2,3}){Rows rows;for(unsigned i=0;i<36;++i)rows.push_back({i*.1,(i/length)%2?16u:1u,false});out.emplace_back("handoff"+std::to_string(length),rows);}
    Rows alternating,tech;
    for(unsigned i=0;i<36;++i)alternating.push_back({i*.1,i%2?48u:3u,false});
    constexpr unsigned order[]={1,8,2,32,4,64,16};double t=0.;
    for(unsigned i=0;i<35;++i){tech.push_back({t,order[i%7],false});t+=i%2?.14:.06;}
    out.emplace_back("disjoint_chords",alternating);out.emplace_back("tech_no_adjacent_return",tech);
    Rows fresh;std::vector<unsigned> pairs;for(unsigned a=0;a<7;++a)for(unsigned b=a+1;b<7;++b)pairs.push_back((1u<<a)|(1u<<b));
    for(unsigned i=0;i<36;++i)fresh.push_back({i*.1,pairs[i%pairs.size()],false});out.emplace_back("fresh_pair_grips",fresh);
    const unsigned fano[]={7,25,97,42,82,76,52};Rows threeFresh,threeAlternating;
    for(unsigned i=0;i<36;++i){threeFresh.push_back({i*.1,fano[i%7],false});threeAlternating.push_back({i*.1,i%2?112u:7u,false});}
    out.emplace_back("fresh_triple_grips",threeFresh);out.emplace_back("disjoint_triples",threeAlternating);out.emplace_back("fixed_triple36",repeated(7,36,.1));
    const unsigned varied[]={3,28,96,7,24,96,15,112};Rows variedTech;t=0.;
    for(unsigned i=0;i<40;++i){variedTech.push_back({t,varied[i%8],false});t+=i%2?.14:.06;}out.emplace_back("varied_grips_no_adjacent_return",variedTech);
    Rows slow=repeated(1,17,.5),accompaniment,mixed;
    constexpr unsigned other[]={2,4,16,32};
    for(unsigned i=0;i<=256;++i){const double t=i/32.;unsigned mask=other[i%4];if(i%16==0)mask|=1;accompaniment.push_back({t,other[i%4],false});mixed.push_back({t,mask,false});}
    out.emplace_back("slow_axis",slow);out.emplace_back("fast_accompaniment",accompaniment);out.emplace_back("slow_axis_with_accompaniment",mixed);
    Rows tiny=alternating;tiny.push_back({20.,64,false});out.emplace_back("disjoint_plus_remote_single",tiny);
    for(double gap:{.5,16.}){Rows joined=repeated(1,4,.1);const double start=.3+gap;for(unsigned i=0;i<36;++i)joined.push_back({start+i*.1,i%3==0?6u:i%3==1?24u:96u,false});out.emplace_back(gap<1?"axis_then_near_chords":"axis_then_remote_chords",joined);}
    Rows spaced{{0.,1,false},{.1,1,false},{16.,1,false},{16.1,1,false}};out.emplace_back("two_pairs_with_long_rest",spaced);
    for(double gap:{.5,1.5,4.,16.}){Rows rows;for(unsigned i=0;i<36;++i)rows.push_back({i*.1,i%3==0?6u:i%3==1?24u:96u,false});for(unsigned i=0;i<4;++i)rows.push_back({3.5+gap+i*.1,1u,false});out.emplace_back("prefix_disjoint_gap"+std::to_string(gap),rows);}
    return out;
}
cr::DecodedChart synthetic(const Rows& rows,double total){cr::DecodedChart c{{},{},total,cr::bms::Layout(7),2};for(auto r:rows){for(int lane=0;lane<7;++lane)if(r.keys&(1u<<lane))c.notes.push_back({r.t,r.t,lane,2.*r.t});if(r.scratch)c.notes.push_back({r.t,r.t,7,2.*r.t});}return c;}
cr::RadarTempo fixedTempo(){cr::RadarTempo t;t.mainVotes[120]=1;t.tempos={{0.,120.}};t.beatTempos={{0.,120.}};return t;}
void emit(const std::string& id,const Rows& original,const cr::DecodedChart& base,const cr::RadarTempo& baseTempo,
          const char* layout,double rate,bool native=true){
    auto chart=base;auto timing=baseTempo;
    for(auto& note:chart.notes){note.start/=rate;note.end/=rate;if(note.lane>=0&&note.lane<7)note.lane=std::string(layout).find(char('1'+note.lane));}
    std::stable_sort(chart.notes.begin(),chart.notes.end(),[](auto a,auto b){return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};});
    for(auto& c:chart.changes){c.time/=rate;c.stop/=rate;}
    timing.mainVotes.clear();for(auto [bpm,n]:baseTempo.mainVotes)timing.mainVotes[bpm*rate]+=n;
    for(auto& [t,bpm]:timing.tempos){t/=rate;bpm*=rate;}for(auto& [beat,bpm]:timing.beatTempos)bpm*=rate;
    auto rows=original;for(auto& row:rows)row.t/=rate;
    const auto measured=cr::v44::measure(chart,timing);const auto score=cr::v44::scores(measured);
    const auto features=jf::basis(measured);const auto raw=jf::predict(features);
    auto nominal=chart;nominal.total=measured.normalTotal;const auto standard=cr::v44::measure(nominal,timing);
    const auto normalFeatures=jf::basis(standard);const auto normalRaw=jf::predict(normalFeatures);
    v::conversion::Input actualInput{},normalInput{};
    v::conversion::estimate(measured,chart.judgeRank,v::conversion::neutralActions(measured),&actualInput);
    v::conversion::estimate(standard,chart.judgeRank,v::conversion::neutralActions(standard),&normalInput);
    double inputDifference=0.;size_t inputDifferences=0;
    for(size_t j=0;j<actualInput.easy.size();++j)for(auto pair:{std::pair{actualInput.easy[j],normalInput.easy[j]},std::pair{actualInput.hard[j],normalInput.hard[j]}}){inputDifference=std::max(inputDifference,std::abs(pair.first-pair.second));inputDifferences+=pair.first!=pair.second;}
    const auto lamps=cr::v44::chartLamps(measured,chart.judgeRank);
    size_t ln=0,lnKeys=0;double lnSeconds=0.;for(auto n:chart.notes)if(n.end>n.start){++ln;if(n.lane<7)++lnKeys;lnSeconds+=n.end-n.start;}
    const auto keys=transformed(original,layout,rate);
    auto actual=v::returns_o::observeAt(keys,v::Motion{},keys,chart.total);
    v::jack_recovery::scope(keys,actual[3]);
    const auto jack=m::mechanisms(3,actual[3]),chord=m::mechanisms(4,actual[4]);
    for(bool controller:{false,true}) {
        const auto action=m::measure(rows,layout,controller);const auto& e=action.observed;
        std::cout<<"{\"id\":"<<quote(id)<<",\"layout\":"<<quote(layout)<<",\"device\":"<<quote(controller?"controller":"keyboard")<<",\"rate\":"<<rate;
        std::cout<<",\"features8\":";list(features);std::cout<<",\"new_features6\":";list(action.peak);
        std::cout<<",\"normal_features8\":";list(normalFeatures);std::cout<<",\"normal_raw_JCT\":";list(normalRaw);
        std::cout<<",\"new_work6\":";list(action.work);std::cout<<",\"baseline8\":[";
        for(size_t j=0;j<8;++j){if(j)std::cout<<',';std::cout<<score[cr::detailOrder[j]];}std::cout<<']';
        std::cout<<",\"raw_JCT\":";list(raw);std::cout<<",\"lamps\":["<<lamps.easy<<','<<lamps.hard<<']';
        std::cout<<",\"total\":"<<chart.total<<",\"normal_total\":"<<measured.normalTotal<<",\"key_heads\":"<<e.key_heads
            <<",\"direct_lane_runs_1_2_3_4plus\":";list(e.direct_run_counts);
        std::cout<<",\"long_lane_reinputs\":"<<e.long_reinputs<<",\"shared_core_events\":"<<e.core_events<<",\"short_handoff_events\":"<<e.handoff_events
            <<",\"LN_heads\":"<<ln<<",\"LN_key_heads\":"<<lnKeys<<",\"LN_seconds\":"<<lnSeconds
            <<",\"TOTAL_neutral_input_equal\":"<<((actualInput.easy==normalInput.easy&&actualInput.hard==normalInput.hard)?"true":"false");
        std::cout<<",\"TOTAL_neutral_input_max_abs\":"<<inputDifference<<",\"TOTAL_neutral_input_changed_coordinates\":"<<inputDifferences;
        std::cout<<",\"actual_clock_mechanisms\":[";bool comma=false;
        for(auto r:{jack,chord}){if(comma)std::cout<<',';comma=true;std::cout<<"{\"motor\":"<<r.motor<<",\"pressure\":"<<r.pressure<<",\"fit\":"<<r.fit<<",\"intensity\":"<<r.intensity<<",\"repeat\":"<<r.repeat<<",\"direct\":"<<r.direct<<",\"winner\":"<<r.winner<<",\"native\":"<<r.native<<",\"contributions\":";list(r.contribution);std::cout<<'}';}
        std::cout<<"],\"new_peak_start6\":";list(action.peakStart);std::cout<<",\"new_peak_end6\":";list(action.peakEnd);
        std::cout<<",\"common_pressure_peak_windows8\":[";const v::cadence::Hands pressure(keys);
        for(size_t j=0;j<8;++j){if(j)std::cout<<',';const auto peak=pressure.demand[j].maximum();std::cout<<'['<<peak.start<<','<<peak.end<<','<<peak.rate<<','<<pressure.demand[j].work()<<']';}
        std::cout<<"]}\n";
    }
}
int main(int argc,char** argv)try{
    std::cout<<std::setprecision(17);
    if(argc==2&&std::string(argv[1])=="--synthetic"){
        for(auto& [name,rows]:fixtures())for(const char* order:f::orders)for(double rate:{.98,1.,1.02})emit(name,rows,synthetic(rows,300.),fixedTempo(),order,rate);
    }else for(int i=1;i<argc;++i){const std::filesystem::path path(argv[i]);const auto id=path.stem().string();cr::RadarTempo timing;const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&timing);
        const auto source=v::independent::keyboard(chart,timing);Rows rows;for(const auto& row:source)rows.push_back({row.t,unsigned(row.keys)&127u,false});
        for(const char* order:f::orders)for(double rate:{.98,1.,1.02})emit(id,rows,chart,timing,order,rate);
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
