#pragma once
#include "../endingstudy/ending.hpp"

namespace survival_study {
using ending_study::Load;
using ending_study::Row;
using namespace chart_radar;
namespace hands = chart_radar::v53::fingering;
using Summary = std::array<double, 30>;
constexpr std::array<double,3> capacities{48., 96., 192.};

struct Reserve {
    double hp = 100., minimum = 100., low = 0., early = 100.;
    void update(double heads, double misses, double poor, bool mitigate, bool firstHalf) {
        // The expected path continues below death to measure the size of a deficit.
        // The upper bound belongs to the simulated game gauge.
        const double loss = (mitigate && hp < 32.) ? .6 * poor : poor;
        hp = std::min(100., hp + .1 * (heads - misses) - loss * misses);
        minimum = std::min(minimum, hp);
        if (firstHalf) early = std::min(early, hp);
        if (hp < 32.) low += heads;
    }
};
inline Summary measure(const std::vector<Load>& loads, int notes, double poor) {
    if (loads.empty() || notes <= 0 || poor <= 0.) throw std::runtime_error("survival input");
    double average4 = 0., average = 0., peak = 0.;
    for (const auto& x : loads) for (int h = 0; h < 2; ++h) {
        if (!x.notes[h]) continue;
        const double effort = hands::root(x.work[h]);
        average4 += x.notes[h]*x.work[h]/notes;
        average += x.notes[h]*effort/notes;
        peak = std::max(peak, effort);
    }
    int budget = 0;
    for (double hp = 100.; hp >= 2.; ++budget) hp -= poor * (hp < 32. ? .6 : 1.);
    Summary out{double(notes), poor, double(budget-1), average, hands::root(average4), peak};
    std::size_t pos = 6;
    for (const auto scale : capacities) {
        std::vector<double> expected;
        expected.reserve(loads.size());
        double misses = 0.;
        for (const auto& x : loads) {
            double step = 0.;
            for (int h=0; h<2; ++h) if (x.notes[h] && x.work[h] > 0.) {
                step += x.notes[h] * x.work[h]/(x.work[h] + scale*average4);
            }
            expected.push_back(step);
            misses += step;
        }
        Reserve ordered, flat, fullLoss;
        double played = 0.;
        for (std::size_t i=0; i<loads.size(); ++i) {
            const double n = loads[i].notes[0] + loads[i].notes[1];
            const bool first = played < notes*.5;
            ordered.update(n, expected[i], poor, true, first);
            flat.update(n, n*misses/notes, poor, true, first);
            fullLoss.update(n, expected[i], poor, false, first);
            played += n;
        }
        for (double v : {misses/notes, 100.-flat.minimum, 100.-ordered.minimum,
                         100.-ordered.early, ordered.low/notes, ordered.hp-ordered.minimum,
                         100.-fullLoss.minimum, fullLoss.low/notes})
            out[pos++]=v;
    }
    return out;
}
inline void controls() {
    std::vector<Load> uniform(800, Load{{1.,0.},{10000.,0.}});
    for (auto& x : uniform) x.work[0]=0.;
    for (int i=100; i<250; ++i) uniform[i].work[0]=1.e7;
    const auto a = measure(uniform, 800, 10.);
    std::reverse(uniform.begin(),uniform.end());
    const auto b = measure(uniform, 800, 10.);
    // The same impulses remain, but the early reserve changes.
    if (std::abs(a[6]-b[6])>1.e-10 || a[9]<=b[9] || a[2]!=11)
        throw std::runtime_error("HARD 순서/실수 완충 검산 실패");
    Reserve hp;
    hp.hp=31.; hp.update(1.,1.,10.,true,false);
    if (hp.hp!=25.) throw std::runtime_error("저체력 완화");
    hp.hp=32.; hp.update(1.,1.,10.,true,false);
    if (hp.hp!=22.) throw std::runtime_error("고체력 판정");
}
} // namespace survival_study
