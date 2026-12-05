#include "model44.hpp"
#include "scope_candidate.hpp"
#include <iomanip>
#include <iostream>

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
Rows source(int bpm,const std::string& order,double rest,int prefix) {
    constexpr unsigned hs[]={7,16,104,2,21,32};
    constexpr unsigned flat[]={1,2,4,16,8,32,64,2,1,4,16,32};
    const double single=60./(32.*bpm);
    const double begin=1.+383.*single+rest,step=60./(8.*bpm);
    Rows rows{{0.,layout(64,order)}};
    if(prefix)for(int i=0;i<384;++i)
        rows.push_back({canonical(1.+i*single),layout(prefix==1?flat[i%12]:1u,order)});
    for(int i=0;i<192;++i)rows.push_back({canonical(begin+i*step),layout(hs[i%6],order)});
    return rows;
}
struct Value {
    n::Reading reading{};
    n::candidate::Result scoped{};
    double points=0.,scopedPoints=0.;
};
double points(const n::Reading& x,double peak,double work) {
    return v::balance::scaled(0,v::returns_o::points(0,x),peak,work);
}
Value measure(const Rows& rows) {
    const auto input=v::returns_o::observeAt(rows,v::Motion{},rows,400.);
    const auto load=v::balance::measure(rows,rows,400.);
    const auto scoped=n::candidate::measure(rows,input[0],load.peak[0],load.work[0]);
    return {input[0],scoped,points(input[0],load.peak[0],load.work[0]),
        points(scoped.reading,scoped.peak,scoped.work)};
}
int main() {
    std::cout<<std::setprecision(17);
    for(int bpm:{60,133,360})for(const std::string order:{"1234567","7654321","1357246","6427531","1324657","7564231"})
        for(double rest:{.5,1.5,4.,16.}) {
            const auto base=measure(source(bpm,order,rest,0));
            for(int prefix:{1,2}) {
                const auto added=measure(source(bpm,order,rest,prefix));
                auto without=added.scoped.reading;
                for(size_t i=4;i<160;i+=5)without[i]=base.scoped.reading[i];
                std::cout<<"{\"bpm\":"<<bpm<<",\"order\":\""<<order<<"\",\"rest_seconds\":"<<rest
                    <<",\"prefix\":\""<<(prefix==1?"singles":"jack")<<"\""
                    <<",\"s_difference\":"<<added.points-base.points
                    <<",\"scope_difference\":"<<added.scopedPoints-base.scopedPoints
                    <<",\"scope_cents_difference\":"<<std::round(100.*added.scopedPoints)/100.-std::round(100.*base.scopedPoints)/100.
                    <<",\"motor_difference\":"<<v::open_n::motor(0,added.reading)-v::open_n::motor(0,base.reading)
                    <<",\"pressure_difference\":"<<v::open_n::pressure(added.scoped.reading)-v::open_n::pressure(base.scoped.reading)
                    <<",\"unit_difference\":"<<added.scoped.reading[v::field::Unit]-base.scoped.reading[v::field::Unit]
                    <<",\"peak_difference\":"<<added.scoped.peak-base.scoped.peak
                    <<",\"work_difference\":"<<added.scoped.work-base.scoped.work
                    <<",\"diagnostic_without_concurrent_difference\":"<<points(without,added.scoped.peak,added.scoped.work)-base.scopedPoints
                    <<",\"base_points\":"<<base.scopedPoints<<",\"extra_points\":"<<added.scopedPoints
                    <<",\"passages\":"<<added.scoped.passages<<",\"selected\":"<<added.scoped.selected
                    <<",\"rows\":"<<added.scoped.rows<<"}\n";
            }
        }
    return !std::cout.good();
}
