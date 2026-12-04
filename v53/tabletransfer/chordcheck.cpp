#include "model44.hpp"
#include "../axisroles/roles.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace t=cr::v53::tempo_q;
namespace f=cr::v53::fingering;
namespace c=cr::v53::chordstudy;
namespace r=cr::v53::axisroles;
using Keys=std::vector<t::Sample>;

struct Frozen {
    c::Work grip{};
    r::Prices role{};
    double moment=0.,power=0.;
};

bool disjoint(unsigned a,unsigned b) {
    return f::count(a)>1 && f::count(b)>1 && !(a&b);
}

void measure(const std::string& md,const std::string& part,const Keys& keys,double total,
             double speed,const Frozen& params,const std::vector<c::Geometry>& maps) {
    if(keys.empty())return;
    std::vector<c::Event> onsets;
    unsigned dis=0,chords=0,repeats=0,pivots=0,prev=0;
    for(auto e:keys) {
        onsets.push_back({e.t,e.keys});
        dis+=disjoint(prev,e.keys);
        chords+=f::count(e.keys)>1;
        repeats+=prev==e.keys && f::count(e.keys)>1;
        pivots+=prev!=e.keys && f::count(prev)>1 && f::count(e.keys)>1 && (prev&e.keys)!=0;
        prev=e.keys;
    }
    c::Work mean_grip{};
    r::Features mean_role{};
    double canonical_j=0.,canonical_c=0.;
    auto emit=[&](std::string order,std::string device,double jack,double chord,const c::Work& grip,const r::Features& feat) {
        auto role=r::price(jack,chord,feat,params.role,params.power);
        std::cout<<md<<'\t'<<part<<'\t'<<speed<<'\t'<<order<<'\t'<<device<<'\t'<<keys.size()<<'\t'<<chords<<'\t'<<dis<<'\t'
                 <<repeats<<'\t'<<pivots<<'\t'<<keys.front().t<<'\t'<<keys.back().t<<'\t'<<jack<<'\t'<<chord<<'\t'
                 <<c::points(chord,grip,params.grip)<<'\t'<<role[0]<<'\t'<<role[1]<<'\n';
    };
    unsigned ix=0;
    for(std::string order:f::orders) {
        Keys placed=keys;
        for(auto& e:placed) {
            e.t/=speed;
            unsigned remapped=0;
            for(unsigned lane=0;lane<7;++lane)
                if(e.keys&(1u<<lane))remapped|=1u<<order.find(char('1'+lane));
            e.keys=remapped;
        }
        const auto raw=t::measure(placed,total);
        const auto jack=cr::v53::balance::scaled(3,raw[0],0.,0.);
        const auto chord=cr::v53::balance::scaled(4,raw[1],0.,0.);
        if(ix==0){canonical_j=jack;canonical_c=chord;}
        for(bool pad:{false,true}) {
            const auto& map=maps[ix++];
            const auto grip=c::measure(onsets,map,speed);
            const auto role=r::measure(onsets,map,speed);
            for(size_t q=0;q<grip.size();++q)mean_grip[q]+=grip[q]/maps.size();
            for(size_t q=0;q<role.size();++q)mean_role[q]+=std::pow(role[q],params.moment)/maps.size();
            emit(order,pad?"controller":"keyboard",jack,chord,grip,role);
        }
    }
    for(auto& x:mean_role)x=std::pow(x,1./params.moment);
    emit("aggregate","both",canonical_j,canonical_c,mean_grip,mean_role);
}

int main(int argc,char** argv) try {
    if(argc<11)return 1;
    Frozen p;p.moment=std::stod(argv[1]);p.power=std::stod(argv[2]);
    for(unsigned i=0;i<2;++i)p.grip[i]=std::stod(argv[3+i]);
    for(unsigned i=0;i<5;++i)p.role[i]=std::stod(argv[5+i])/std::pow(10.,p.power);
    std::vector<c::Geometry> maps;
    maps.reserve(12);
    for(const char* order:f::orders)for(bool pad:{false,true})maps.emplace_back(f::Map(order,pad));
    std::cout<<std::setprecision(17);
    std::cout<<"md5\tpart\tspeed\torder\tdevice\tkey_rows\tchord_rows\tdisjoint\tfixed_repeats\tpivot_changes\tfirst\tlast\ts_jack\ts_chord\tgrip_chord\trole_jack\trole_chord\n";
    for(int i=10;i<argc;++i) {
        std::filesystem::path path=argv[i];
        const auto md=path.stem().string();cr::RadarTempo timing;
        const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
        const auto full=t::source(cr::v53::independent::keyboard(chart,timing));
        for(double speed:{.98,1.,1.02})measure(md,"full",full,chart.total,speed,p,maps);
        size_t best=0,end=0,run=0;
        for(size_t k=1;k<full.size();++k) {
            run=disjoint(full[k-1].keys,full[k].keys)?run+1:0;
            if(run>best){best=run;end=k;}
        }
        if(!best)continue;
        Keys excerpt(full.begin()+end-best,full.begin()+end+1);
        measure(md,"longest",excerpt,chart.total,1.,p,maps);
        for(auto& e:excerpt)e.keys=(1u<<f::count(e.keys))-1u;
        measure(md,"fixed_control",excerpt,chart.total,1.,p,maps);
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
