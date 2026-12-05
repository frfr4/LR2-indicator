#pragma once
#include "tempo_q.hpp"
// Candidate observation support, not a point threshold. A lone first attack
// cannot activate a different block's JACK. All original rows remain in time.
namespace chart_radar::v57::return_support {
namespace v=v53;
struct Scope {size_t blocks=0,supported_blocks=0,rows=0,supported_rows=0;std::vector<bool> keep;};
template<class Rows> Scope inspect(const Rows& input) {
    const auto rows=v::transfer::gestures(input,false);
    Scope out;out.rows=rows.size();out.keep.resize(rows.size());
    for(size_t first=0;first<rows.size();) {
        size_t end=first+1;while(end<rows.size()&&rows[end].t-rows[end-1].t<=1.5)++end;
        ++out.blocks;bool supported=false;unsigned seen=0,seenSingles=0,previous=0;
        for(size_t i=first;i<end;++i) {
            const unsigned current=rows[i].keys&127u;
            const bool single=v::countKeys(current)==1;
            // A real same-lane two-head relation. Either endpoint may be a
            // single. Intervening accompaniment is observed, never removed.
            supported=supported||bool(previous&current)||bool(seenSingles&current)||bool(single&&(seen&current));
            seen|=current;if(single)seenSingles|=current;previous=current;
        }
        if(supported){++out.supported_blocks;out.supported_rows+=end-first;for(size_t i=first;i<end;++i)out.keep[i]=true;}
        first=end;
    }
    return out;
}
template<class Rows> Scope scope(const Rows& input,v::field::Reading& jack) {
    const auto rows=v::transfer::gestures(input,false);auto out=inspect(input);
    if(out.supported_rows==out.rows)return out;
    double support=0.;const auto prepared=v::returns_o::prepared(input,&support);
    std::vector<double> rawTimes,preparedTimes;
    for(size_t i=0;i<rows.size();++i)if(out.keep[i])rawTimes.push_back(rows[i].t);
    size_t member=0;
    for(size_t g=0;g<prepared.size();++g){bool keep=false;while(member<rows.size()&&(g+1==prepared.size()||rows[member].t<prepared[g+1].t)){keep=keep||out.keep[member];++member;}if(keep)preparedTimes.push_back(prepared[g].t);}
    const auto pressure=[&](const auto& full,const auto& selected){
        const v::cadence::Hands all(full);std::array<double,24> result{};
        for(size_t j=0;j<8;++j){v::cadence::Series chosen;for(auto impulse:all.demand[j].attacks)if(std::binary_search(selected.begin(),selected.end(),impulse.first))chosen.add(impulse.first,impulse.second);
            const double peak=chosen.maximum().rate,work=chosen.work();for(size_t k=j;k<24;k+=8)result[k]=v::cadence::basis(peak,work,k/8)*v::cadence::keyScale[k];}
        return result;
    };
    auto p=pressure(rows,rawTimes);
    if(support>0.){const auto grouped=pressure(prepared,preparedTimes);for(size_t j=0;j<24;++j)p[j]+=support*(grouped[j]-p[j]);}
    for(size_t j=0;j<24;++j)jack[v::together::Pressure+j]=p[j];
    return out;
}
template<class Rows> v::tempo_q::Pair sample(const Rows& rows,double total) {
    const auto original=v::returns_o::observeAt(rows,v::Motion{},rows,total);
    auto jack=original[3];const auto s=scope(rows,jack);
    return {s.supported_blocks?v::returns_o::effortAt(3,jack,true):0.,v::returns_o::effortAt(4,original[4],true)};
}
inline v::tempo_q::Pair sample(const v::tempo_q::Clock& clock,double u,double total) {
    auto rows=clock.shape;for(auto& r:rows)r.t*=std::exp(-u);return sample(rows,total);
}
template<class Rows> v::tempo_q::Pair measure(const Rows& rows,double total) {
    const v::tempo_q::Clock clock(v::tempo_q::source(rows));if(clock.shape.size()<2)return {};
    return v::tempo_q::integrate(clock.logRate,[&](int i){return sample(clock,v::tempo_q::origin+i*v::tempo_q::step,total);});
}
}
