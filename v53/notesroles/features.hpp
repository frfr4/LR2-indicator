#pragma once
// Descriptive measurements only. No axis target, common pressure, or score
// correction is inferred from these features. All role measurements are
// unchanged by multiplying every real timestamp by the same positive number.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <string>
#include <vector>

namespace notesroles {
using Features = std::map<std::string, double>;
inline unsigned pop(unsigned m) { return unsigned(__builtin_popcount(m)); }
inline double divide(double a, double b) { return b > 0. ? a / b : 0.; }
inline bool close(double a, double b) {
    return std::abs(a - b) <= 1.e-7 * std::max({1., std::abs(a), std::abs(b)});
}
inline double centroid(unsigned m) {
    double sum = 0.;
    for (unsigned k = 0; k < 8; ++k) if (m & (1u << k)) sum += k;
    return divide(sum, pop(m));
}
inline double spread(unsigned m) {
    if (!m) return 0.;
    return double(31 - __builtin_clz(m) - __builtin_ctz(m));
}
struct Moment {
    double n = 0., sum = 0., squares = 0., high = 0.;
    double centre = 0., centredSquares = 0.;
    void add(double x, double weight = 1.) {
        const double nextN = n + weight;
        const double delta = x - centre;
        centre += delta * weight / nextN;
        centredSquares += weight * delta * (x - centre);
        n += weight; sum += weight * x; squares += weight * x * x;
        high = std::max(high, x);
    }
    double mean() const { return divide(sum, n); }
    double cv() const {
        const double m = mean();
        return m > 0. ? std::sqrt(std::max(0., divide(centredSquares, n))) / m : 0.;
    }
};
inline double quantile(std::vector<double> values, double q) {
    if (values.empty()) return 0.;
    std::sort(values.begin(), values.end());
    const double at = q * (values.size() - 1);
    const auto i = size_t(at), j = std::min(i + 1, values.size() - 1);
    return values[i] + (at - i) * (values[j] - values[i]);
}
template<size_t N> double entropy(const std::array<size_t, N>& bins) {
    double total = 0., out = 0.;
    for (auto n : bins) total += n;
    for (auto n : bins) if (n) { const double p = n / total; out -= p * std::log2(p); }
    return out;
}

struct Hit {
    double t = 0., beat = 0.;
    unsigned mask = 0, held = 0, ln = 0;
    bool scratch = false, scratchHeld = false;
    size_t phrase = 0;
};

enum M {
    Width1, Width2, Width3, Width4, WidthMean,
    JS21Pair, JS21Disjoint, JS21Triple, HS31Pair, HS31Disjoint, HS31Triple,
    DoubleDisjoint, DoubleShared, DoubleSame, DoubleUniform, DoubleCycle2,
    DoubleChanging, GripChange, SharedHeads, AddedHeads, ReleasedHeads,
    AdjacentRehit, Return2, Return3, RegularRehit4, ConsecutiveRehit4,
    SameChord, SharedChord, ChordRun4, UniformGap, GapRatio, GapAlternation,
    BoundedOffset, GapB32, GapB16, GapB12, GapB8, GapB4, GapB2,
    UniformRun4, MovingRun4, MovingRun8, SameWidthMove,
    Cycle2, Cycle3, Cycle4, Cycle8, Jaccard2,
    CenterMove, SpanMean, DirectionTurn, DoubleTranslate,
    Pivot, FingerNear, FingerInside, GripFlip,
    ScratchCoincident, ScratchHold, OtherHold, HeldRepress,
    Metrics
};
inline constexpr const char* names[Metrics] = {
    "width1_fraction", "width2_fraction", "width3plus_fraction", "width4plus_fraction", "width_mean",
    "js21_pair_fraction", "js21_disjoint_pair_fraction", "js21_triple_fraction",
    "hs31_pair_fraction", "hs31_disjoint_pair_fraction", "hs31_triple_fraction",
    "double_disjoint_pair_fraction", "double_shared_pair_fraction", "double_same_pair_fraction",
    "double_uniform_triple_fraction", "double_cycle2_triple_fraction", "double_changing_triple_fraction",
    "grip_change_fraction", "shared_head_fraction", "added_head_fraction", "released_head_fraction",
    "adjacent_rehit_head_fraction", "return_after2_rows_head_fraction", "return_after3_rows_head_fraction",
    "regular_rehit4_head_fraction", "consecutive_rehit4_head_fraction",
    "same_chord_pair_fraction", "shared_chord_pair_fraction", "chord_run4_fraction",
    "same_gap_fraction", "successive_gap_ratio_mean", "alternating_gap_fraction",
    "bounded_offset_pair_fraction", "beat_gap_le_1_32_fraction", "beat_gap_le_1_16_fraction",
    "beat_gap_le_1_12_fraction", "beat_gap_le_1_8_fraction", "beat_gap_le_1_4_fraction",
    "beat_gap_le_1_2_fraction", "uniform_run4_fraction", "same_width_move_run4_fraction",
    "same_width_move_run8_fraction", "same_width_move_fraction",
    "mask_cycle2_fraction", "mask_cycle3_fraction", "mask_cycle4_fraction", "mask_cycle8_fraction",
    "mask_jaccard2_mean", "centroid_move_mean", "span_mean", "direction_turn_fraction",
    "double_translation_pair_fraction", "pivot_change_fraction", "finger_neighbour_switch_mean",
    "finger_inside_switch_mean", "grip_flip_fraction", "scratch_coincident_fraction",
    "scratch_hold_fraction", "other_ln_hold_fraction", "held_lane_repress_head_fraction"
};

struct SequenceStats {
    std::array<Moment, Metrics> m{};
    std::array<size_t, 8> widths{};
    std::array<size_t, 256> masks{};
    Moment timeGaps, beatGaps;
    std::vector<double> gapMs, rehitMs, movingRuns, uniformRuns;
    size_t rows = 0, heads = 0, rehitHeads = 0;
    double first = std::numeric_limits<double>::infinity(), last = 0.;
    void add(M key, double x, double weight = 1.) { m[key].add(x, weight); }
    Features role() const {
        Features out;
        for (size_t j = 0; j < Metrics; ++j) out[names[j]] = m[j].mean();
        out["width_entropy_bits"] = entropy(widths);
        out["mask_entropy_bits"] = entropy(masks);
        out["row_gap_cv"] = timeGaps.cv();
        out["beat_gap_cv"] = beatGaps.cv();
        out["same_width_move_run_p50"] = quantile(movingRuns, .5);
        out["same_width_move_run_p90"] = quantile(movingRuns, .9);
        out["same_width_move_run_max"] = movingRuns.empty() ? 0. : *std::max_element(movingRuns.begin(), movingRuns.end());
        out["uniform_gap_run_p50"] = quantile(uniformRuns, .5);
        out["uniform_gap_run_p90"] = quantile(uniformRuns, .9);
        out["uniform_gap_run_max"] = uniformRuns.empty() ? 0. : *std::max_element(uniformRuns.begin(), uniformRuns.end());
        return out;
    }
    Features intensity(double seconds) const {
        Features out{{"key_nps", divide(heads, seconds)}, {"row_hz", divide(rows, seconds)},
                     {"same_key_rehits_per_s", divide(rehitHeads, seconds)},
                     {"row_gap_ms_mean", 1000. * timeGaps.mean()}};
        for (auto [name, q] : {std::pair{"p10", .1}, {"p50", .5}, {"p90", .9}}) {
            out[std::string("row_gap_ms_") + name] = quantile(gapMs, q);
            out[std::string("same_key_gap_ms_") + name] = quantile(rehitMs, q);
        }
        for (int ms : {20, 40, 60, 80, 120}) {
            out["row_gap_le_" + std::to_string(ms) + "ms_fraction"] = divide(
                std::count_if(gapMs.begin(), gapMs.end(), [&](double x) { return x <= ms; }), gapMs.size());
        }
        return out;
    }
};

// A transition belongs to the phrase containing its final onset. The preceding
// source events remain available across phrase boundaries; no phrase is replayed
// from a reset hand or a fabricated first interval.
inline std::vector<SequenceStats> describe(const std::vector<Hit>& rows, size_t phrases) {
    std::vector<SequenceStats> out(phrases + 1); // last entry = chart
    std::array<int, 8> lastIndex{}, regularRun{}, adjacentRun{};
    std::array<double, 8> lastTime{}, lastTimeGap{};
    std::vector<double> gapHistory;
    lastIndex.fill(-1);
    unsigned movingRun = 1, uniformRun = 1, chordRun = 1;
    for (size_t i = 0; i < rows.size(); ++i) {
        const auto& r = rows[i];
        const unsigned w = pop(r.mask), p = i ? rows[i - 1].mask : 0, pw = pop(p);
        const unsigned p2 = i > 1 ? rows[i - 2].mask : 0;
        const double dt = i ? r.t - rows[i - 1].t : 0.;
        const double db = i ? r.beat - rows[i - 1].beat : 0.;
        const double prevDt = i > 1 ? rows[i - 1].t - rows[i - 2].t : 0.;
        const bool equalGap = i > 1 && dt > 0. && prevDt > 0. && close(dt / prevDt, 1.);
        const bool rest = dt > 0. && !gapHistory.empty() && dt / quantile(gapHistory, .5) >= 8. - 1.e-7;
        movingRun = i && !rest && w == pw && r.mask != p ? movingRun + 1 : 1;
        uniformRun = rest ? 1 : (equalGap ? uniformRun + 1 : (i ? 2 : 1));
        chordRun = i && !rest && w >= 2 && r.mask == p
            ? (chordRun == 1 || equalGap ? chordRun + 1 : 2) : 1;
        if (dt > 0.) {
            gapHistory.push_back(dt);
            if (gapHistory.size() > 16) gapHistory.erase(gapHistory.begin());
        }
        unsigned adjacent = 0, return2 = 0, return3 = 0, regular4 = 0, adjacent4 = 0;
        std::vector<double> intervals;
        for (unsigned k = 0; k < 8; ++k) if (r.mask & (1u << k)) {
            if (lastIndex[k] >= 0) {
                const int apart = int(i) - lastIndex[k];
                const double gapTime = r.t - lastTime[k];
                if (gapTime > 0.) intervals.push_back(1000. * gapTime);
                adjacent += apart == 1; return2 += apart == 2; return3 += apart == 3;
                regularRun[k] = lastTimeGap[k] > 0. && gapTime > 0. && close(gapTime / lastTimeGap[k], 1.) ? regularRun[k] + 1 : 2;
                adjacentRun[k] = apart == 1 ? adjacentRun[k] + 1 : 1;
                regular4 += regularRun[k] >= 4; adjacent4 += adjacentRun[k] >= 4;
                lastTimeGap[k] = gapTime;
            } else regularRun[k] = adjacentRun[k] = 1;
            lastIndex[k] = int(i); lastTime[k] = r.t;
        }
        for (size_t dest : {r.phrase, phrases}) {
            auto& s = out.at(dest);
            ++s.rows; s.heads += w; ++s.widths[w]; ++s.masks[r.mask];
            s.first = std::min(s.first, r.t); s.last = std::max(s.last, r.t);
            auto add = [&](M k, double v, double n = 1.) { s.add(k, v, n); };
            add(Width1, w == 1); add(Width2, w == 2); add(Width3, w >= 3); add(Width4, w >= 4); add(WidthMean, w);
            add(SpanMean, spread(r.mask));
            add(ScratchCoincident, r.scratch); add(ScratchHold, r.scratchHeld);
            add(OtherHold, bool(r.held & ~r.mask)); add(HeldRepress, divide(pop(r.held & r.mask), w), w);
            add(AdjacentRehit, divide(adjacent, w), w); add(Return2, divide(return2, w), w); add(Return3, divide(return3, w), w);
            add(RegularRehit4, divide(regular4, w), w); add(ConsecutiveRehit4, divide(adjacent4, w), w);
            s.rehitHeads += intervals.size(); s.rehitMs.insert(s.rehitMs.end(), intervals.begin(), intervals.end());
            s.movingRuns.push_back(movingRun); s.uniformRuns.push_back(uniformRun);
            add(MovingRun4, movingRun >= 4); add(MovingRun8, movingRun >= 8); add(UniformRun4, uniformRun >= 4);
            add(ChordRun4, chordRun >= 4);
            if (!i) continue;
            const unsigned common = pop(r.mask & p), added = pop(r.mask & ~p), released = pop(p & ~r.mask);
            const bool js = (w == 1 && pw == 2) || (w == 2 && pw == 1);
            const bool hs = (w == 1 && pw >= 3) || (w >= 3 && pw == 1);
            const bool dd = w == 2 && pw == 2;
            add(JS21Pair, js); add(JS21Disjoint, js && !common);
            add(HS31Pair, hs); add(HS31Disjoint, hs && !common);
            add(DoubleDisjoint, dd && !common); add(DoubleShared, dd && common); add(DoubleSame, dd && r.mask == p);
            add(GripChange, r.mask != p); add(SharedHeads, divide(common, w), w);
            add(AddedHeads, divide(added, w), w); add(ReleasedHeads, divide(released, pw), pw);
            add(SameChord, w >= 2 && r.mask == p); add(SharedChord, common >= 2);
            add(SameWidthMove, w == pw && r.mask != p);
            add(CenterMove, std::abs(centroid(r.mask) - centroid(p)));
            add(Pivot, common && added && released);
            const unsigned rel = p & ~r.mask, fresh = r.mask & ~p;
            auto oppose = [&](unsigned a, unsigned b) { return bool((rel & a) && (fresh & b)) || bool((rel & b) && (fresh & a)); };
            auto inside = [&](unsigned outer, unsigned inner) { return ((rel & outer) == outer && (fresh & inner)) || ((fresh & outer) == outer && (rel & inner)); };
            add(FingerNear, double(oppose(4, 8)) + .60 * oppose(2, 4) + .25 * oppose(1, 2));
            add(FingerInside, double(inside(10, 4)) + .60 * inside(5, 2));
            if (dd) {
                const int lo = __builtin_ctz(r.mask) - __builtin_ctz(p);
                const int hi = (31 - __builtin_clz(r.mask)) - (31 - __builtin_clz(p));
                add(DoubleTranslate, lo != 0 && lo == hi);
            } else add(DoubleTranslate, 0.);
            if (dt > 0.) { s.timeGaps.add(dt); s.gapMs.push_back(1000. * dt); }
            if (db > 0.) s.beatGaps.add(db);
            for (auto [k, limit] : {std::pair{GapB32, 1. / 32.}, {GapB16, 1. / 16.}, {GapB12, 1. / 12.}, {GapB8, 1. / 8.}, {GapB4, 1. / 4.}, {GapB2, 1. / 2.}})
                add(k, db > 0. && db <= limit + 1.e-8);
            const double follow = i + 1 < rows.size() ? rows[i + 1].t - r.t : 0.;
            add(BoundedOffset, !common && dt > 0. && prevDt / dt >= 2. - 1.e-7 && follow / dt >= 2. - 1.e-7);
            for (auto [k, lag] : {std::pair{Cycle2, 2}, {Cycle3, 3}, {Cycle4, 4}, {Cycle8, 8}})
                if (i >= size_t(lag)) add(k, r.mask == rows[i - lag].mask);
            if (i < 2) continue;
            add(JS21Triple, js && ((pw == 1 && pop(p2) == 2) || (pw == 2 && pop(p2) == 1)));
            add(HS31Triple, hs && ((pw == 1 && pop(p2) >= 3) || (pw >= 3 && pop(p2) == 1)));
            add(DoubleUniform, dd && pop(p2) == 2 && equalGap);
            add(DoubleCycle2, dd && r.mask == p2 && !common && equalGap);
            add(DoubleChanging, dd && pop(p2) == 2 && r.mask != p2 && equalGap);
            add(UniformGap, equalGap);
            if (dt > 0. && prevDt > 0.) add(GapRatio, std::min(dt, prevDt) / std::max(dt, prevDt));
            add(Jaccard2, divide(pop(r.mask & p2), pop(r.mask | p2)));
            add(GripFlip, r.mask == p2 && r.mask != p);
            add(DirectionTurn, (centroid(r.mask) - centroid(p)) * (centroid(p) - centroid(p2)) < 0.);
            if (i > 2) {
                const double old = rows[i - 2].t - rows[i - 3].t;
                add(GapAlternation, dt > 0. && old > 0. && close(dt / old, 1.) && !equalGap);
            }
        }
    }
    return out;
}
} // namespace notesroles
