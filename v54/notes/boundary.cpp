#include "model44.hpp"
#include "event_candidate.hpp"
#include <iomanip>
#include <iostream>
#include <stdexcept>
namespace cr=chart_radar;
namespace v=cr::v53;
namespace n=cr::v54::notes;
using Rows=std::vector<v::tempo_q::Sample>;
unsigned layout(unsigned mask,const std::string& order) {
    unsigned result=0;
    for(size_t i=0;i<7;++i)if(mask&(1u<<(order[i]-'1')))result|=1u<<i;
    return result;
}
double canonical(double t){return std::nearbyint(t*1.e6)*1.e-6;}
struct Value {double before=0.,after=0.,pressure=0.,unit=0.,peak=0.,work=0.;};
Value measure(const Rows& rows) {
    const auto input=v::returns_o::observeAt(rows,v::Motion{},rows,400.);
    const auto oldLoad=v::balance::measure(rows,rows,400.);
    const auto out=n::event_candidate::measure(rows,input[0]);
    return {v::balance::scaled(0,v::returns_o::points(0,input[0]),oldLoad.peak[0],oldLoad.work[0]),
        v::balance::scaled(0,v::returns_o::points(0,out.reading),out.peak,out.work),
        v::open_n::pressure(out.reading),out.reading[v::field::Unit],out.peak,out.work};
}
int main()try {
    size_t eligibility=0;
    for(unsigned p=1;p<128;++p)for(unsigned k=1;k<128;++k) {
        const Rows rows{{0.,p},{.1,k}};
        const auto native=v::independent::measure(rows,v::Motion{});
        const bool nonzero=std::any_of(native[0].begin(),native[0].end(),[](double x){return x!=0.;});
        if(nonzero!=(n::event_candidate::actionWeight(p,k,.1)>0.))
            throw std::runtime_error("event support differs from native Flow impulses");
        ++eligibility;
    }
    if(n::event_candidate::actionWeight(0,7,.1)!=0. ||
       n::event_candidate::actionWeight(21,5,.1)!=0. ||
       n::event_candidate::actionWeight(21,1,.1)!=0.)
        throw std::runtime_error("first chord or shared-subset release admitted");
    std::cerr<<"native Flow support pairs "<<eligibility<<"; first/subset controls passed\n";
    std::cout<<std::setprecision(17);
    for(int kind:{2,3})for(int bpm:{60,133,360})
        for(const std::string order:{"1234567","7654321","1357246","6427531","1324657","7564231"}) {
            constexpr unsigned js[]={3,16,36,8,65,2,24,64};
            constexpr unsigned hs[]={7,16,104,2,21,32};
            Rows body;
            const double step=kind==2?60.*.75/(8*bpm):60./(8*bpm);
            for(int i=0;i<191;++i)body.push_back({canonical(i*step),layout(kind==2?js[i%8]:hs[i%6],order)});
            const auto base=measure(body);
            const unsigned last=body.back().keys;
            unsigned shared=0,disjoint=0;
            for(unsigned k=1;k<=64;k<<=1) {
                if(!shared && (last&k))shared=k;
                if(!disjoint && !(last&k))disjoint=k;
            }
            for(double rest:{.5,1.5,4.,16.})for(bool overlap:{false,true})for(bool jack:{false,true}) {
                auto combined=body;
                const unsigned first=overlap?shared:disjoint;
                int lane=0;while((1u<<lane)!=first)++lane;
                for(int i=0;i<384;++i) {
                    const unsigned key=jack?first:1u<<((lane+i)%7);
                    combined.push_back({canonical(body.back().t+rest+i*60./(32*bpm)),key});
                }
                const auto next=measure(combined);
                std::cout<<"{\"last_chord_width\":"<<kind<<",\"bpm\":"<<bpm<<",\"order\":\""<<order
                    <<"\",\"rest_seconds\":"<<rest<<",\"shared_first_single\":"<<(overlap?"true":"false")
                    <<",\"suffix\":\""<<(jack?"jack":"singles")<<"\",\"baseline_difference\":"<<next.before-base.before
                    <<",\"candidate_difference\":"<<next.after-base.after
                    <<",\"candidate_cents_difference\":"<<std::round(100.*next.after)/100.-std::round(100.*base.after)/100.
                    <<",\"pressure_difference\":"<<next.pressure-base.pressure
                    <<",\"unit_difference\":"<<next.unit-base.unit
                    <<",\"peak_difference\":"<<next.peak-base.peak
                    <<",\"work_difference\":"<<next.work-base.work<<"}\n";
            }
        }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
