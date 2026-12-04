#pragma once
#include "model44.hpp"
#include <limits>
#include <map>
#include <stdexcept>

namespace chart_radar::event_sidecar {

// Bit 0..6 = original keys 1..7, bit 7 = turntable. Absolute seconds from
// the decoded BMS clock. All masks retain source lanes across placements.
struct Edge {
    double t = 0.;
    unsigned heads = 0, starts = 0, releases = 0, heldBefore = 0, heldAfter = 0;
};

struct Timeline {
    DecodedChart chart;
    RadarTempo tempo;
    std::vector<Edge> edges;
    std::vector<bool> judged;   // indexed like chart.notes, including suppressed heads
};

inline Timeline read(const std::filesystem::path& path, unsigned seed) {
    RadarTempo timing;
    auto chart = decodeChart(path, 7, seed, &timing);
    Timeline out{std::move(chart), std::move(timing), {}, {}};
    std::array<double,8> occupied;
    occupied.fill(-std::numeric_limits<double>::infinity());
    std::map<double,Edge> changes;
    int accepted = 0;
    for (const auto& note : out.chart.notes) {
        if (note.lane < 0 || note.lane >= 8 || note.end < note.start)
            throw std::runtime_error("invalid SP7 decoded interval");
        const bool judged = note.start > occupied[note.lane];
        out.judged.push_back(judged);
        if (!judged) continue;
        ++accepted;
        occupied[note.lane] = note.end;
        const unsigned bit = 1u << note.lane;
        changes[note.start].heads |= bit;
        if (note.end > note.start) {
            changes[note.start].starts |= bit;
            changes[note.end].releases |= bit;
        }
    }
    if (accepted != gaugeNoteCount(out.chart))
        throw std::runtime_error("judged count differs from S");
    unsigned held = 0;
    out.edges.reserve(changes.size());
    for (auto& [t,edge] : changes) {
        if ((held & edge.releases) != edge.releases || (edge.starts & (held & ~edge.releases)))
            throw std::runtime_error("inconsistent active hold");
        edge.t = t;
        edge.heldBefore = held;
        held = (held & ~edge.releases) | edge.starts;
        edge.heldAfter = held;
        out.edges.push_back(edge);
    }
    if (held) throw std::runtime_error("unreleased judged hold");
    return out;
}

inline unsigned catalogSeed(const std::string& md5) {
    if (md5.size() != 32 || md5.find_first_not_of("0123456789abcdef") != std::string::npos)
        throw std::runtime_error("expected a lowercase MD5 input name");
    return unsigned(std::stoul(md5.substr(0,8),nullptr,16));
}
}
