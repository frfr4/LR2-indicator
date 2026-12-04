// Exact six-group Shapley differences of the frozen S prediction, for case review.
#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <map>

namespace cr=chart_radar;
namespace r=cr::v53::conversion;
namespace s=cr::v53::player_s;
using Full=s::Coordinates;
struct Inputs {Full easy,hard; r::Cost ec,hc; double direct;};
using Parts=std::array<double,5>;
static Inputs read(const std::filesystem::path& path) {
    auto data=cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(path.stem().string()));
    auto m=cr::v44::measure(data.chart,data.tempo);
    const auto acts=r::neutralActions(m);
    r::Input basis;
    r::estimate(m,m.judgeRank,acts,&basis);
    if (!basis.valid || (m.gaugeFlags&8)) throw std::runtime_error("missing native EASY");
    return {s::encode(m,basis.easy,false),s::encode(m,basis.hard,true),basis.ec,basis.hc,
            s::estimate(m,m.judgeRank,acts)[0]};
}

static Parts parts(const Inputs& b) {
    namespace re=r::weights::easy; namespace rh=r::weights::hard;
    namespace se=s::weights::easy; namespace sh=s::weights::hard;
    const auto& w=s::weights::blend;
    r::Coordinates xe,xh;
    std::copy_n(b.easy.begin(),xe.size(),xe.begin());
    std::copy_n(b.hard.begin(),xh.size(),xh.begin());
    const auto pe=r::evaluate(xe,b.ec,.65,re::mean,re::scale,re::center,re::alpha,re::cost);
    const auto ph=r::evaluate(xh,b.hc,.50,rh::mean,rh::scale,rh::center,rh::alpha,rh::cost);
    const auto e=s::evaluate(b.easy,b.ec,w[0],se::mean,se::scale,se::quantum,se::center,se::alpha,se::cost);
    const auto h=s::evaluate(b.hard,b.hc,w[1],sh::mean,sh::scale,sh::quantum,sh::center,sh::alpha,sh::cost);
    return {.1*(pe.stars+ph.neutral-pe.advantage),.8*(1.-w[2])*e.neutral,
            .8*(1.-w[2])*(e.stars-e.neutral),.8*w[2]*h.neutral,-.8*w[2]*e.advantage};
}
static double total(const Parts& p) {return std::accumulate(p.begin(),p.end(),0.);}
static unsigned group(size_t i) {
    if (i<14 || (i>=37 && i<45)) return 0; // base motion, neutral capacity, human channels
    if (i<73) return 1;  // recovery, contrast, local and ending trace
    if (i<103) return 2; // six-layout/two-device average hand costs
    if (i<115) return 3; // extrema by layout and device
    return 4; // incremental sequence and contrasts
}
static std::array<double,6> compare(const Inputs& ref,const Inputs& target) {
    constexpr unsigned n=6, combos=1u<<n;
    std::array<double,combos> pred{};
    for (unsigned mask=0;mask<combos;++mask) {
        Inputs hybrid=ref;
        for (size_t j=0;j<hybrid.easy.size();++j) if (mask&(1u<<group(j))) {
            hybrid.easy[j]=target.easy[j]; hybrid.hard[j]=target.hard[j];
        }
        if (mask&32u) { hybrid.ec=target.ec;hybrid.hc=target.hc; }
        pred[mask]=total(parts(hybrid));
    }
    if (std::abs(pred[0]-ref.direct)>1.e-10 || std::abs(pred.back()-target.direct)>1.e-10)
        throw std::runtime_error("S equation endpoint mismatch");
    constexpr double fac[]={1,1,2,6,24,120,720};
    std::array<double,n> delta{};
    for (unsigned k=0;k<n;++k) for (unsigned mask=0;mask<combos;++mask)
        if (!(mask&(1u<<k))) {
            const unsigned m=std::bitset<6>(mask).count();
            delta[k]+=fac[m]*fac[n-m-1]/fac[n]*(pred[mask|(1u<<k)]-pred[mask]);
        }
    if (std::abs(std::accumulate(delta.begin(),delta.end(),0.)-target.direct+ref.direct)>1.e-9)
        throw std::runtime_error("group contributions do not sum");
    return delta;
}
int main() try {
    std::map<std::string,Inputs> cache;
    auto get=[&](const std::string& path)->const Inputs& {
        auto it=cache.find(path);
        return it!=cache.end()?it->second:cache.emplace(path,read(path)).first->second;
    };
    std::cout<<std::setprecision(17);
    for (std::string a,b; std::cin>>a>>b;) {
        const auto& ref=get(a);
        const auto& target=get(b);
        std::cout<<std::filesystem::path(a).stem().string()<<'\t'<<std::filesystem::path(b).stem().string()
                 <<'\t'<<ref.direct<<'\t'<<target.direct;
        for (double v:parts(target)) std::cout<<'\t'<<v;
        for (double v:compare(ref,target)) std::cout<<'\t'<<v;
        std::cout<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:1;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
