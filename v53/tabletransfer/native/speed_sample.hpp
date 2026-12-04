#pragma once
// 검산 전용. model44.hpp 이후에 포함한다.
namespace speed_audit {
namespace v = chart_radar::v53;
namespace t = v::tempo_q;
using Moves = std::vector<v::fingers::RowHit>;
using Rows = std::vector<t::Sample>;

inline v::together::Observations keyReadings(const Moves& keys) {
    // 이 호출에서 full은 턴테이블 전용 열에만 쓰인다. 속도 검산은 건반 두 축만 읽는다.
    const Rows empty;
    auto result=v::together::observe(keys,v::Motion{},empty);
    v::transfer::interrupted(result,keys);
    return result;
}

inline t::Pair sample(const t::Clock& clock,double u,double total) {
    using namespace v::independent;
    auto rows=clock.shape;
    const double stretch=std::exp(-u);
    for(auto& row:rows) row.t*=stretch;
    const auto rawClock=v::transfer::gestures(rows,false);
    auto legacy=v::transfer::gestures(rows,true);
    const auto raw=keyReadings(rawClock);

    // observeAt에서 구식 그룹이 원시 시계와 다르면 두 축의 하단 값을 원시값으로 모두 덮는다.
    // 단, 공통 단위의 120항 중 앞 24개는 구식 그룹으로 계산된 압력이어야 한다.
    v::articulation::Observations motion{};
    if(legacy.size()==rawClock.size()) {
        std::copy_n(raw[Flow].begin()+v::together::Pressure,24,
                    motion[Flow].begin()+v::together::Pressure);
    } else {
        for(auto& l:legacy) l.t=std::nearbyint(l.t*1.e6)*1.e-6;
        const v::cadence::Hands load(legacy);
        for(size_t j=0;j<8;++j) {
            const double value=load.demand[j].maximum().rate, work=load.demand[j].work();
            for(size_t k=j;k<24;k+=8)
                motion[Flow][v::together::Pressure+k]=v::cadence::basis(value,work,k/8)*v::cadence::keyScale[k];
        }
    }
    const auto profile=v::articulation::keyboard(motion,rows);
    const double unit=v::open_n::physicalUnit(profile);
    v::transfer::Observations exchange{};
    v::transfer::keys(exchange,rows);
    v::field::Observations out{};
    for(auto a:{Rehit,Grip}) {
        auto& x=out[a];
        std::copy(raw[a].begin(),raw[a].end(),x.begin());
        std::copy(exchange[a].begin()+v::transfer::Begin,exchange[a].end(),x.begin()+v::transfer::Begin);
        std::copy(motion[a].begin()+v::articulation::Begin,motion[a].end(),x.begin()+v::articulation::Begin);
        x[v::field::Unit]=unit;
        x[v::field::Risk]=v::transfer::logCost(total);
    }
    out[Rehit][v::field::Gesture]=std::sqrt(v::field::phrases(rows).stop);
    v::returns_o::contacts(rawClock).apply(out[Grip],out[Rehit]);
    double support=0.;
    const auto strokes=v::returns_o::prepared(rows,&support);
    if(support>0.) {
        const auto grouped=keyReadings(strokes);
        v::field::Reading grip{},jack{};
        std::copy(grouped[Grip].begin(),grouped[Grip].end(),grip.begin());
        std::copy(grouped[Rehit].begin(),grouped[Rehit].end(),jack.begin());
        v::returns_o::contacts(strokes).apply(grip,jack);
        for(auto a:{Rehit,Grip}) {
            auto& x=out[a];
            const auto& other=a==Rehit?jack:grip;
            x[v::field::Gesture+1]+=support*(other[v::field::Gesture+1]-x[v::field::Gesture+1]);
            for(size_t j=0;j<v::together::CountFeatures;++j)
                x[j]+=support*(other[j]-x[j]);
        }
    }
    return {clock.independentReturn?v::returns_o::effortAt(Rehit,out[Rehit],true):0.,
            v::returns_o::effortAt(Grip,out[Grip],true)};
}
}
