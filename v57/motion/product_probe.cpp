// Compile against v54 and an isolated candidate, then compare the SAME BMS.
// Individual outputs are private. No player or reference labels are read.
#include "model44.hpp"
#include "mechanics.hpp"
#include "../model/basis.hpp"
#include <iostream>
#include <iomanip>
namespace cr=chart_radar;namespace v=cr::v53;namespace f=v::fingering;
namespace m=cr::v57::motion;namespace jf=cr::v57::jack_family;
template<class Values>void list(const Values& value){std::cout<<'[';bool comma=false;for(auto x:value){if(comma)std::cout<<',';comma=true;std::cout<<x;}std::cout<<']';}

int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);std::ios::sync_with_stdio(false);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);const auto id=path.stem().string();
        cr::RadarTempo timing;const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&timing);
        if(chart.notes.empty())throw std::runtime_error("empty exact original");
        const auto section=cr::v44::measure(chart,timing);const auto score=cr::v44::scores(section);
        const auto actions=v::conversion::neutralActions(section);
        v::conversion::Input inputs{};v::conversion::estimate(section,chart.judgeRank,actions,&inputs);
        const auto easy=v::player_s::encode(section,inputs.easy,false),hard=v::player_s::encode(section,inputs.hard,true);
        const auto lamps=v::player_s::estimate(section,chart.judgeRank,actions);
        const auto displayLamps=cr::v44::chartLamps(section,chart.judgeRank);
        auto traits=cr::assessPassages(chart.notes,7,chart.total).traits;
        traits.endSpike|=section.gaugePath[cr::gauge47::EndingSpike]!=0.;
        const auto features=jf::basis(section);const auto raw=jf::predict(features);
        const auto keys=v::independent::keyboard(chart,timing);
        std::array<m::Features,2> motion={m::measure(keys,"1234567",false).peak,m::measure(keys,"1234567",true).peak};
        std::array<double,6> average{};for(size_t j=0;j<6;++j)average[j]=.5*(motion[0][j]+motion[1][j]);
        std::cout<<"{\"id\":\""<<id<<"\",\"score8\":[";
        for(size_t j=0;j<8;++j){if(j)std::cout<<',';std::cout<<score[cr::detailOrder[j]];}std::cout<<']';
        std::cout<<",\"raw_JCT\":";list(raw);std::cout<<",\"features8\":";list(features);std::cout<<",\"features6_mean\":";list(average);
        std::cout<<",\"S_input_easy\":";list(easy);std::cout<<",\"S_input_hard\":";list(hard);
        std::cout<<",\"gauge_cost_easy\":";list(inputs.ec);std::cout<<",\"gauge_cost_hard\":";list(inputs.hc);
        std::cout<<",\"S_raw\":";list(lamps);std::cout<<",\"gauge_valid\":"<<(inputs.valid?"true":"false")
            <<",\"lamps\":["<<displayLamps.easy<<','<<displayLamps.hard<<']'
            <<",\"late\":"<<int(traits.endSpike)<<",\"recovery_shortfall\":"<<traits.recoveryShortfall
            <<",\"poor_cents\":"<<cr::extraPoorCents(cr::gaugeNoteCount(chart),int(chart.total))
            <<",\"heads\":"<<section.heads<<",\"total\":"<<section.total<<",\"normal_total\":"<<section.normalTotal
            <<",\"flags\":"<<section.gaugeFlags<<",\"rank\":"<<chart.judgeRank<<",\"source_keyboard_rows\":"<<keys.size()<<"}\n";
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
