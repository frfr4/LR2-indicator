// Diagnostic only: use adopted runtime headers and vary only #TOTAL in memory.
// No training, installed coefficients, original charts or product files change.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace cr = chart_radar;
namespace v = cr::v53;

template<class T> void values(const T& items) {
    std::cout << '['; bool comma=false;
    for (const auto& item:items) {if(comma)std::cout<<',';comma=true;std::cout<<item;}
    std::cout << ']';
}
template<class T> double difference(const T& a,const T& b) {
    double d=0.;for(size_t i=0;i<a.size();++i)d=std::max(d,std::abs(a[i]-b[i]));return d;
}
struct Estimate {
    v::conversion::Input basis{};
    v::player_s::Coordinates easyCoordinates{},hardCoordinates{};
    v::conversion::Estimate re,rh,se,sh,re0,se0;
    std::array<double,2> active{},zeroCost{};
    double neutralHard=0.;
};
Estimate estimates(const cr::v44::Sections& m,int rank) {
    Estimate z;const auto actions=v::conversion::neutralActions(m);
    v::conversion::estimate(m,rank,actions,&z.basis);
    if(!z.basis.valid)throw std::runtime_error("Invalid adopted gauge basis");
    namespace re=v::conversion::weights::easy;namespace rh=v::conversion::weights::hard;
    namespace se=v::player_s::weights::easy;namespace sh=v::player_s::weights::hard;
    const auto& w=v::player_s::weights::blend;
    const v::conversion::Cost zero{};
    z.re=v::conversion::evaluate(z.basis.easy,z.basis.ec,.65,re::mean,re::scale,re::center,re::alpha,re::cost);
    z.rh=v::conversion::evaluate(z.basis.hard,z.basis.hc,.50,rh::mean,rh::scale,rh::center,rh::alpha,rh::cost);
    z.re0=v::conversion::evaluate(z.basis.easy,zero,.65,re::mean,re::scale,re::center,re::alpha,re::cost);
    z.easyCoordinates=v::player_s::encode(m,z.basis.easy,false);
    z.hardCoordinates=v::player_s::encode(m,z.basis.hard,true);
    z.se=v::player_s::evaluate(z.easyCoordinates,z.basis.ec,w[0],se::mean,se::scale,se::quantum,se::center,se::alpha,se::cost);
    z.sh=v::player_s::evaluate(z.hardCoordinates,z.basis.hc,w[1],sh::mean,sh::scale,sh::quantum,sh::center,sh::alpha,sh::cost);
    z.se0=v::player_s::evaluate(z.easyCoordinates,zero,w[0],se::mean,se::scale,se::quantum,se::center,se::alpha,se::cost);
    z.active=v::player_s::estimate(m,rank,actions);
    z.neutralHard=.2*z.rh.neutral+.8*z.sh.neutral;
    z.zeroCost={.2*.5*(z.re0.stars+z.rh.neutral-z.re0.advantage)+
        .8*((1.-w[2])*z.se0.stars+w[2]*(z.sh.neutral-z.se0.advantage)),z.neutralHard};
    const std::array<double,2> reconstructed={
        .2*.5*(z.re.stars+z.rh.neutral-z.re.advantage)+
        .8*((1.-w[2])*z.se.stars+w[2]*(z.sh.neutral-z.se.advantage)),
        .2*z.rh.stars+.8*z.sh.stars};
    if(difference(reconstructed,z.active)>1e-12)throw std::runtime_error("Active decomposition mismatch");
    return z;
}
void state(const cr::DecodedChart& chart,const cr::v44::Sections& m,const Estimate& z) {
    const int heads=cr::gaugeNoteCount(chart);
    const auto rule=cr::gauge47::rule(heads,int(chart.total));
    cr::gauge47::Health health;health.hit(cr::gauge47::Miss,rule);
    const auto lamps=cr::v44::chartLamps(m,chart.judgeRank);
    std::array<double,8> radar{};const auto scores=cr::v44::scores(m);
    for(size_t i=0;i<radar.size();++i)radar[i]=scores[cr::detailOrder[i]];
    std::cout<<"{\"TOTAL\":"<<chart.total<<",\"HARD_POOR_extra_cents\":"
        <<cr::extraPoorCents(heads,int(chart.total))<<",\"HARD_missed_POOR_loss_pp\":"<<rule.poor
        <<",\"HARD_BAD_loss_pp\":"<<.6*rule.poor<<",\"HARD_empty_POOR_loss_pp\":"<<.2*rule.poor
        <<",\"hard_after_one_missed_POOR_from_full\":"<<health.hard
        <<",\"hard_consecutive_missed_POOR_survival_count\":"<<cr::gauge47::poorBudget(rule)
        <<",\"easy_gain_per_GREAT_pp\":"<<rule.gain
        <<",\"gauge_flags\":"<<m.gaugeFlags<<",\"radar\":";values(radar);
    std::cout<<",\"product_lamps\":["<<lamps.easy<<','<<lamps.hard<<']'
        <<",\"gauge_unrounded\":";values(z.active);
    std::cout<<",\"neutral_HARD_unrounded\":"<<z.neutralHard
        <<",\"zero_cost_on_same_coordinates\":";values(z.zeroCost);
    std::cout<<",\"easy_cost\":";values(z.basis.ec);
    std::cout<<",\"hard_cost\":";values(z.basis.hc);
    std::cout<<'}';
}
int main(int argc,char** argv) try {
    if(argc<2)throw std::invalid_argument("probe EXACT_MD5_CHART [...]");
    std::cout<<std::setprecision(17);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);const auto id=path.stem().string();
        if(id.size()!=32||id.find_first_not_of("0123456789abcdef")!=std::string::npos)
            throw std::invalid_argument("Expected an exact-MD5 input filename");
        const unsigned seed=unsigned(std::stoul(id.substr(0,8),nullptr,16));
        cr::RadarTempo timing;const auto chart=cr::decodeChart(path,7,seed,&timing);
        const auto measured=cr::v44::measure(chart,timing);const auto actual=estimates(measured,chart.judgeRank);
        auto nominalChart=chart;nominalChart.total=cr::defaultGaugeTotal(cr::gaugeNoteCount(chart));
        const auto nominalMeasured=cr::v44::measure(nominalChart,timing);
        const auto nominal=estimates(nominalMeasured,chart.judgeRank);
        std::cout<<"{\"md5\":\""<<id<<"\",\"seed\":"<<seed<<",\"heads\":"<<cr::gaugeNoteCount(chart)
            <<",\"judge_rank\":"<<chart.judgeRank<<",\"original\":";
        state(chart,measured,actual);
        std::cout<<",\"default_TOTAL_counterfactual\":";state(nominalChart,nominalMeasured,nominal);
        std::cout<<",\"TOTAL_only_change_max_coordinate_difference\":{\"easy\":"
            <<difference(actual.easyCoordinates,nominal.easyCoordinates)<<",\"hard\":"
            <<difference(actual.hardCoordinates,nominal.hardCoordinates)<<"},\"radar_exactly_equal\":"
            <<(cr::v44::scores(measured)==cr::v44::scores(nominalMeasured)?"true":"false")<<"}\n";
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
