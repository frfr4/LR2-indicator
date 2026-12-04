#pragma once
#include "hands_s.hpp"
#include <stdexcept>

namespace chart_radar::v53::techgrip {
namespace f = fingering;

struct Hand {
    f::Hand motion;
    unsigned occurrences[16]{}, next[16][16]{};
    double load = 0.;

    void step(double t, unsigned grip, double carry, bool controller) {
        load *= carry;
        if (!grip) return;
        const auto prior = motion.prior;
        if (prior) {
            const auto seen = occurrences[prior];
            if ((prior & grip) && (prior & ~grip) && (grip & ~prior)) {
                const double surprise = seen ? double(seen-next[prior][grip])/seen : 0.;
                // S의 Separate에는 두 동작 전 그립으로 돌아가는지 여부도 들어간다.
                const auto cost = motion.act(t,grip,false,controller,carry,carry);
                load += .24*(cost[f::Pivot]+cost[f::Separate])*(1.+surprise);
            } else {
                motion.before = prior;
                motion.prior = grip;
                motion.last = t;
            }
            ++occurrences[prior];
            ++next[prior][grip];
        } else {
            motion.prior = grip;
            motion.last = t;
        }
    }
};

template<class Rows>
double play(const Rows& rows, const f::Map& map, bool controller) {
    Hand hands[2];
    double fourth = 0., previous = 0.;
    for (const auto& row : rows) {
        const double carry = std::exp(-(row.t-previous)/.24);
        for (unsigned side=0;side<2;++side)
            hands[side].step(row.t,map.hand[row.keys][side],carry,controller);
        // 양손 잔류 부하의 제곱합 제곱근에 대한 4차 평균이다.
        const auto combined = (f::sq(hands[0].load)+f::sq(hands[1].load)) / f::sq(.24);
        fourth += f::sq(combined);
        previous = row.t;
    }
    return rows.empty() ? 0. : f::root(fourth/rows.size());
}

template<class Rows> double measure(const Rows& rows) {
    double previous = -1.;
    for (const auto& row : rows) {
        if (!row.keys || row.keys>127 || !std::isfinite(row.t) || row.t<0. || row.t<=previous)
            throw std::runtime_error("잘못된 건반 시작 행");
        previous = row.t;
    }
    double sum = 0.;
    for (const char* order : f::orders)
        for (const bool controller : {false,true})
            sum += play(rows,f::Map(order,controller),controller);
    return sum/12.;
}
}
