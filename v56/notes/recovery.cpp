// Additional failure diagnosis requested after reading the frozen feature code.
// Same actual-second prefix fixture used during v54, without any model fitting.
#include "model44.hpp"
#include "features.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;
namespace n=cr::v56::notes;
using NativeRows=std::vector<v::tempo_q::Sample>;

unsigned layout(unsigned mask,const std::string& order) {
    unsigned result=0;
    for(size_t i=0;i<7;++i)if(mask&(1u<<(order[i]-'1')))result|=1u<<i;
    return result;
}
double canonical(double t){return std::nearbyint(t*1.e6)*1.e-6;}
std::vector<n::Row> source(int bpm,double rest,int prefix) {
    constexpr unsigned hs[]={7,16,104,2,21,32};
    constexpr unsigned flat[]={1,2,4,16,8,32,64,2,1,4,16,32};
    const double single=60./(32.*bpm);
    const double begin=1.+383.*single+rest,step=60./(8.*bpm);
    std::vector<n::Row> rows{{0.,64}};
    if(prefix)for(int i=0;i<384;++i)
        rows.push_back({canonical(1.+i*single),prefix==1?flat[i%12]:1u});
    for(int i=0;i<192;++i)rows.push_back({canonical(begin+i*step),hs[i%6]});
    return rows;
}
double baseline(const std::vector<n::Row>& raw,const std::string& order) {
    NativeRows rows;
    for(const auto& r:raw)rows.push_back({r.t,layout(r.keys,order)});
    const auto original=v::returns_o::observeAt(rows,v::Motion{},rows,400.);
    const auto d=cr::v54::notes::measure(rows,original[0],0.,0.);
    return v::balance::scaled(0,v::returns_o::points(0,d.reading),d.peak,d.work);
}
void features(const char* label,const n::Features& value) {
    std::cout<<",\""<<label<<"\":[";
    for(size_t i=0;i<value.size();++i){if(i)std::cout<<',';std::cout<<value[i];}
    std::cout<<']';
}
int main() {
    std::cout<<std::setprecision(17);
    for(int bpm:{60,133,360})for(const std::string order:{"1234567","7654321","1357246","6427531","1324657","7564231"})
        for(double rest:{.5,1.5,4.,16.}) {
            const auto base=source(bpm,rest,0);
            const double baseValue=baseline(base,order);
            for(int prefix:{1,2}) {
                const auto extra=source(bpm,rest,prefix);
                const double extraValue=baseline(extra,order);
                for(bool controller:{false,true}) {
                    std::cout<<"{\"bpm\":"<<bpm<<",\"layout\":\""<<order<<"\",\"rest_seconds\":"<<rest
                        <<",\"prefix\":\""<<(prefix==1?"singles":"jack")<<"\",\"device\":\""
                        <<(controller?"controller":"keyboard")<<"\",\"baseline_without\":"<<baseValue
                        <<",\"baseline_with\":"<<extraValue<<",\"source_rows_without\":"<<base.size()
                        <<",\"source_rows_with\":"<<extra.size();
                    features("without",n::measure(base,order.c_str(),controller,n::display(base,order.c_str())));
                    features("with",n::measure(extra,order.c_str(),controller,n::display(extra,order.c_str())));
                    std::cout<<"}\n";
                }
            }
        }
    return !std::cout.good();
}
