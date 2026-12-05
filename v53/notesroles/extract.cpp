// Native, label-free local motion features for weak chart-level bag comparisons.
// stdout contains private phrase locations when --phrases is used. Do not publish
// per-phrase source traces or original BMS files with the research source.
// Usage: extract [--phrases] [--phrase-rows COUNT] [--rate POSITIVE] CHART [CHART...]
#include "model44.hpp"
#include "features.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr = chart_radar;
namespace v = cr::v53;
namespace f = v::fingering;
namespace nr = notesroles;
using nr::Features;
using nr::Hit;

namespace {
std::string quote(const std::string& s) {
    std::ostringstream out; out << '"';
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << unsigned(c);
        else out << c;
    }
    out << '"'; return out.str();
}
void num(double x) {
    if (!std::isfinite(x)) throw std::runtime_error("nonfinite extracted feature");
    std::cout << x;
}
void object(const Features& values) {
    std::cout << '{'; bool first = true;
    for (const auto& [key, value] : values) {
        if (!first) std::cout << ',';
        first = false;
        std::cout << quote(key) << ':'; num(value);
    }
    std::cout << '}';
}
void append(Features& to, const std::string& prefix, const Features& from,
            std::initializer_list<const char*> names) {
    for (const char* name : names) to[prefix + name] = from.at(name);
}
struct Device { Features role, intensity; };
struct Layout { Features role; std::array<Device, 2> devices; };
struct Record {
    Features counts, role, intensity;
    std::array<Layout, 6> layouts;
    double beatStart = 0., beatEnd = 0., timeStart = 0., timeEnd = 0.;
};

// Integrate the native BPM/STOP timeline to locate fixed musical windows. The
// recorded note timestamps themselves are never recomputed from this clock.
class BeatClock {
    struct Segment { double beat, time, bpm; };
    std::vector<Segment> segments;
    std::vector<std::pair<double, double>> pauses;
    double baseTime(double beat) const {
        auto it = std::upper_bound(segments.begin(), segments.end(), beat,
            [](double b, const Segment& s) { return b < s.beat; });
        if (it != segments.begin()) --it;
        return it->time + (beat - it->beat) * 60. / it->bpm;
    }
    double baseBeat(double time) const {
        auto it = std::upper_bound(segments.begin(), segments.end(), time,
            [](double t, const Segment& s) { return t < s.time; });
        if (it != segments.begin()) --it;
        return it->beat + (time - it->time) * it->bpm / 60.;
    }
public:
    BeatClock(const cr::RadarTempo& tempo, const std::vector<cr::Change>& changes) {
        if (tempo.beatTempos.empty()) throw std::invalid_argument("missing native beat clock");
        for (const auto& [beat, bpm] : tempo.beatTempos) {
            if (!(bpm > 0.) || !std::isfinite(beat)) throw std::invalid_argument("invalid native beat clock");
            const double t = segments.empty() ? 0. : baseTime(beat);
            if (!segments.empty() && beat == segments.back().beat) segments.back().bpm = bpm;
            else segments.push_back({beat, t, bpm});
        }
        std::vector<std::pair<double, double>> stops;
        for (const auto& c : changes) if (c.stop > 0.) stops.emplace_back(c.time - c.stop, c.stop);
        std::sort(stops.begin(), stops.end());
        double paused = 0.;
        for (auto [entry, duration] : stops) {
            pauses.emplace_back(baseBeat(entry - paused), duration); paused += duration;
        }
    }
    double at(double beat) const {
        double t = baseTime(beat);
        // A note at a STOP's own beat is struck before that STOP. A pause on a
        // window boundary therefore belongs to the following musical window.
        for (auto [b, duration] : pauses) if (b < beat - 1.e-8) t += duration;
        return t;
    }
};

void speed(cr::DecodedChart& chart, cr::RadarTempo& tempo, double rate) {
    for (auto& n : chart.notes) {
        n.start /= rate; n.end /= rate;
        if (!std::isfinite(n.start) || !std::isfinite(n.end)) throw std::invalid_argument("speed outside native time range");
    }
    for (auto& c : chart.changes) { c.time /= rate; c.stop /= rate; }
    auto votes = tempo.mainVotes; tempo.mainVotes.clear();
    for (auto [bpm, n] : votes) tempo.mainVotes[bpm * rate] += n;
    for (auto& [time, bpm] : tempo.tempos) { time /= rate; bpm *= rate; }
    for (auto& [beat, bpm] : tempo.beatTempos) bpm *= rate;
}

std::vector<Hit> timeline(const cr::DecodedChart& chart) {
    std::vector<Hit> rows;
    std::array<double, 8> until{};
    until.fill(-std::numeric_limits<double>::infinity());
    for (size_t i = 0; i < chart.notes.size();) {
        Hit r; r.t = chart.notes[i].start; r.beat = chart.notes[i].beat;
        for (unsigned k = 0; k < 8; ++k) if (until[k] > r.t) r.held |= 1u << k;
        r.scratchHeld = bool(r.held & 128u); r.held &= 127u;
        // Exact native timestamp equality only. No delayed heads are grouped.
        while (i < chart.notes.size() && chart.notes[i].start == r.t) {
            const auto& n = chart.notes[i++];
            if (n.lane < 0 || n.lane > 7) throw std::invalid_argument("not an SP7 native chart");
            if (!std::isfinite(n.beat) || n.end < n.start) throw std::invalid_argument("invalid native note");
            if (n.lane == 7) r.scratch = true; else r.mask |= 1u << n.lane;
            if (n.end > n.start) r.ln |= 1u << n.lane;
            until[n.lane] = std::max(until[n.lane], n.end);
        }
        rows.push_back(r);
    }
    return rows;
}

std::vector<Record> windows(std::vector<Hit>& full, const cr::DecodedChart& chart,
                            const cr::RadarTempo& tempo, size_t phraseRows) {
    std::vector<Record> records;
    if (phraseRows) {
        std::vector<size_t> starts{0};
        std::vector<double> history, allGaps;
        size_t inWindow = 0;
        double previous = 0.;
        bool havePrevious = false;
        for (size_t i = 0; i < full.size(); ++i) {
            auto& row = full[i];
            if (i && row.t > full[i - 1].t) allGaps.push_back(row.t - full[i - 1].t);
            if (row.mask) {
                const double dt = havePrevious ? row.t - previous : 0.;
                const bool rest = dt > 0. && !history.empty() && dt / nr::quantile(history, .5) >= 8. - 1.e-7;
                if (inWindow && (inWindow >= phraseRows || rest)) { starts.push_back(i); inWindow = 0; }
                ++inWindow;
                if (dt > 0.) {
                    history.push_back(dt);
                    if (history.size() > 16) history.erase(history.begin());
                }
                previous = row.t; havePrevious = true;
            }
            // Scratch-only rows before the next key boundary remain in the
            // preceding real-time interval, including recovery during rests.
            row.phrase = starts.size() - 1;
        }
        records.resize(starts.size() + 1);
        const double tailGap = nr::quantile(history.empty() ? allGaps : history, .5);
        double end = full.back().t + tailGap;
        for (const auto& n : chart.notes) end = std::max(end, n.end);
        for (size_t i = 0; i < starts.size(); ++i) {
            auto& r = records[i]; r.timeStart = full[starts[i]].t; r.beatStart = full[starts[i]].beat;
            r.timeEnd = i + 1 < starts.size() ? full[starts[i + 1]].t : end;
            r.beatEnd = i + 1 < starts.size() ? full[starts[i + 1]].beat : full.back().beat;
        }
    } else {
        double firstBeat = chart.notes.front().beat, lastBeat = firstBeat;
        for (const auto& n : chart.notes) { firstBeat = std::min(firstBeat, n.beat); lastBeat = std::max(lastBeat, n.beat); }
        if (!std::isfinite(firstBeat) || !std::isfinite(lastBeat) || firstBeat < 0. || lastBeat / 4. > 1000000.)
            throw std::invalid_argument("invalid musical span");
        const int firstPhrase = int(std::floor((firstBeat + 1.e-8) / 4.));
        const size_t phrases = size_t(std::floor((lastBeat + 1.e-8) / 4.)) - firstPhrase + 1;
        if (phrases > 200000) throw std::invalid_argument("too many musical windows");
        const BeatClock clock(tempo, chart.changes);
        records.resize(phrases + 1);
        for (size_t i = 0; i < phrases; ++i) {
            auto& r = records[i]; r.beatStart = 4. * (firstPhrase + i); r.beatEnd = r.beatStart + 4.;
            r.timeStart = clock.at(r.beatStart); r.timeEnd = clock.at(r.beatEnd);
        }
        for (auto& r : full) r.phrase = size_t(std::floor((r.beat + 1.e-8) / 4.)) - firstPhrase;
    }
    records.back().beatStart = records.front().beatStart; records.back().beatEnd = records[records.size() - 2].beatEnd;
    records.back().timeStart = records.front().timeStart; records.back().timeEnd = records[records.size() - 2].timeEnd;
    return records;
}

unsigned permutation(unsigned mask, const char* order) {
    unsigned out = 0;
    for (unsigned i = 0; i < 7; ++i) if (mask & (1u << (order[i] - '1'))) out |= 1u << i;
    return out;
}
template<class Map> std::vector<Hit> projection(const std::vector<Hit>& full, Map map, bool deckLeft = false) {
    std::vector<Hit> out; out.reserve(full.size());
    for (auto r : full) {
        r.mask = map(r.mask); r.held = map(r.held); r.ln = map(r.ln & 127u);
        if (!deckLeft) r.scratch = r.scratchHeld = false;
        if (r.mask) out.push_back(r);
    }
    return out;
}

void common(const std::vector<Hit>& full, std::vector<Record>& records) {
    const size_t phrases = records.size() - 1;
    const auto keys = projection(full, [](unsigned x) { return x; }, true);
    const auto measured = nr::describe(keys, phrases);
    for (size_t i = 0; i < records.size(); ++i) {
        auto& r = records[i];
        r.role = measured[i].role(); r.intensity = measured[i].intensity(r.timeEnd - r.timeStart);
        // Finger-index adjacency has meaning only after applying a device's
        // actual hand map; a seven-lane mask is not a four-finger grip.
        r.role.erase("finger_neighbour_switch_mean");
        r.role.erase("finger_inside_switch_mean");
        for (const char* key : {"rows", "key_rows", "key_heads", "scratch_heads", "ln_heads", "key_ln_heads", "scratch_ln_heads"}) r.counts[key] = 0.;
        for (const char* key : {"key_nps_peak_0_5s", "key_nps_peak_1s", "key_nps_peak_2s", "all_nps_peak_1s"}) r.intensity[key] = 0.;
    }
    for (const auto& row : full) for (size_t dest : {row.phrase, phrases}) {
        auto& r = records.at(dest);
        r.counts["rows"] += 1.; r.counts["key_rows"] += row.mask != 0;
        r.counts["key_heads"] += nr::pop(row.mask); r.counts["scratch_heads"] += row.scratch;
        r.counts["ln_heads"] += nr::pop(row.ln); r.counts["key_ln_heads"] += nr::pop(row.ln & 127u);
        r.counts["scratch_ln_heads"] += bool(row.ln & 128u);
    }
    for (auto [seconds, name] : {std::pair{.5, "key_nps_peak_0_5s"}, {1., "key_nps_peak_1s"}, {2., "key_nps_peak_2s"}}) {
        size_t left = 0, heads = 0, scratch = 0;
        for (size_t right = 0; right < full.size(); ++right) {
            heads += nr::pop(full[right].mask); scratch += full[right].scratch;
            while (left < right && full[right].t - full[left].t >= seconds) {
                heads -= nr::pop(full[left].mask); scratch -= full[left].scratch; ++left;
            }
            for (size_t dest : {full[right].phrase, phrases}) {
                auto& p = records[dest].intensity;
                p[name] = std::max(p[name], heads / seconds);
                if (seconds == 1.) p["all_nps_peak_1s"] = std::max(p["all_nps_peak_1s"], double(heads + scratch));
            }
        }
    }
    for (auto& r : records) {
        const double seconds = r.timeEnd - r.timeStart;
        r.intensity["scratch_hz"] = nr::divide(r.counts["scratch_heads"], seconds);
        r.intensity["all_nps"] = nr::divide(r.counts["key_heads"] + r.counts["scratch_heads"], seconds);
        r.role["ln_head_fraction"] = nr::divide(r.counts["ln_heads"], r.counts["key_heads"] + r.counts["scratch_heads"]);
    }
}

void geometry(const std::vector<Hit>& full, std::vector<Record>& records, size_t layout) {
    const size_t phrases = records.size() - 1;
    const auto* order = f::orders[layout];
    for (unsigned split : {3u, 4u}) for (unsigned hand : {0u, 1u}) {
        const unsigned side = hand ? (127u ^ ((1u << split) - 1u)) : (1u << split) - 1u;
        const auto rows = projection(full, [&](unsigned mask) {
            const unsigned placed = permutation(mask, order) & side;
            return hand ? placed >> split : placed;
        }, hand == 0);
        const auto stats = nr::describe(rows, phrases);
        const std::string prefix = std::string(split == 3 ? "s34_" : "s43_") + (hand ? "right_" : "left_");
        for (size_t p = 0; p < records.size(); ++p) {
            auto& dst = records[p].layouts[layout].role;
            const auto src = stats[p].role();
            append(dst, prefix, src, {"width1_fraction", "width2_fraction", "width3plus_fraction", "width_mean",
                "js21_pair_fraction", "hs31_pair_fraction", "shared_head_fraction", "grip_change_fraction",
                "centroid_move_mean", "span_mean", "direction_turn_fraction", "double_translation_pair_fraction",
                "same_width_move_run_max", "row_gap_cv"});
            dst[prefix + "active_row_fraction"] = nr::divide(stats[p].rows, records[p].counts["key_rows"]);
            dst[prefix + "key_head_fraction"] = nr::divide(stats[p].heads, records[p].counts["key_heads"]);
        }
    }
}

constexpr std::array<f::Channel, 8> channels = {f::Rate, f::Return, f::Separate, f::Pivot, f::Turn, f::Chord, f::Wheel, f::Endurance};
constexpr const char* channelNames[] = {"rate", "return", "separate", "pivot", "turn", "chord", "wheel", "endurance"};
struct NativeStats { std::array<std::array<nr::Moment, channels.size()>, 2> hand; };
void devices(const std::vector<Hit>& full, std::vector<Record>& records, size_t layout) {
    const size_t phrases = records.size() - 1;
    for (unsigned device = 0; device < 2; ++device) {
        const f::Map map(f::orders[layout], device != 0);
        for (unsigned hand = 0; hand < 2; ++hand) {
            const auto rows = projection(full, [&](unsigned mask) { return map.hand[mask][hand]; }, hand == 0);
            const auto stats = nr::describe(rows, phrases);
            const std::string prefix = hand ? "right_" : "left_";
            for (size_t p = 0; p < records.size(); ++p) {
                auto& dst = records[p].layouts[layout].devices[device];
                append(dst.role, prefix, stats[p].role(), {"finger_neighbour_switch_mean", "finger_inside_switch_mean",
                    "pivot_change_fraction", "grip_flip_fraction", "adjacent_rehit_head_fraction", "regular_rehit4_head_fraction"});
                append(dst.intensity, prefix, stats[p].intensity(records[p].timeEnd - records[p].timeStart),
                    {"row_gap_ms_p50", "same_key_gap_ms_p10", "same_key_gap_ms_p50"});
            }
        }
        std::vector<NativeStats> measured(records.size());
        f::Hand state[2];
        double previous = full.empty() ? 0. : full.front().t;
        const double origin = previous;
        for (const auto& r : full) {
            const double dt = r.t - previous;
            const double decay = std::exp(-dt / .24), slow = std::exp(-dt / 2.8);
            const double weight = nr::pop(r.mask) + int(r.scratch);
            for (unsigned hand = 0; hand < 2; ++hand) {
                const auto a = state[hand].act(r.t - origin, map.hand[r.mask][hand], hand == 0 && r.scratch, device != 0, decay, slow);
                for (size_t dest : {r.phrase, phrases}) for (size_t j = 0; j < channels.size(); ++j)
                    measured[dest].hand[hand][j].add(a[channels[j]], weight);
            }
            previous = r.t;
        }
        for (size_t p = 0; p < records.size(); ++p) for (unsigned hand = 0; hand < 2; ++hand) {
            auto& dst = records[p].layouts[layout].devices[device].intensity;
            for (size_t j = 0; j < channels.size(); ++j) {
                const std::string prefix = std::string(hand ? "right_native_" : "left_native_") + channelNames[j];
                dst[prefix + "_mean"] = measured[p].hand[hand][j].mean();
                dst[prefix + "_peak"] = measured[p].hand[hand][j].high;
            }
        }
    }
}

void emit(const std::string& id, const Record& r, bool chart, size_t phrase,
          size_t phraseCount, size_t phraseRows, double rate, const cr::DecodedChart& source,
          const cr::v44::Sections* native) {
    const bool md5 = id.size() == 32 && id.find_first_not_of("0123456789abcdefABCDEF") == std::string::npos;
    std::cout << "{\"schema\":\"notesroles-native-v1\",\"type\":" << quote(chart ? "chart" : "phrase")
              << ",\"id\":" << quote(id) << ",\"md5\":" << quote(md5 ? id : "")
              << ",\"decode_seed\":0,\"rate\":" << rate
              << ",\"window_mode\":" << quote(phraseRows ? "key_rows" : "beats")
              << ",\"phrase_beats\":" << (phraseRows ? 0 : 4) << ",\"phrase_rows\":" << phraseRows
              << ",\"rest_gap_multiplier\":8,\"rest_gap_history\":16,\"phrase_count\":" << phraseCount;
    if (!chart) std::cout << ",\"phrase_index\":" << phrase;
    std::cout << ",\"beat_start\":" << r.beatStart << ",\"beat_end\":" << r.beatEnd
              << ",\"time_start_s\":" << r.timeStart << ",\"time_end_s\":" << r.timeEnd
              << ",\"counts\":"; object(r.counts);
    std::cout << ",\"role\":"; object(r.role);
    std::cout << ",\"intensity\":"; object(r.intensity);
    std::cout << ",\"layouts\":{";
    for (size_t layout = 0; layout < r.layouts.size(); ++layout) {
        if (layout) std::cout << ',';
        std::cout << quote(f::orders[layout]) << ":{\"role\":"; object(r.layouts[layout].role);
        for (unsigned d = 0; d < 2; ++d) {
            std::cout << ',' << quote(d ? "pad" : "keys") << ":{\"role\":";
            object(r.layouts[layout].devices[d].role);
            std::cout << ",\"intensity\":"; object(r.layouts[layout].devices[d].intensity); std::cout << '}';
        }
        std::cout << '}';
    }
    std::cout << '}';
    if (chart && native) {
        const auto scores = cr::v44::scores(*native);
        std::cout << ",\"native\":{\"axes\":[\"NOTES\",\"TECH\",\"DELAY\",\"JACK\",\"CHORD\",\"STAMINA\",\"SCRATCH\",\"SOFLAN\"],\"s\":[";
        for (size_t j = 0; j < cr::detailOrder.size(); ++j) { if (j) std::cout << ','; num(scores[cr::detailOrder[j]]); }
        std::cout << "],\"rawNoteScore\":"; num(v::returns_o::score(native->actions)[0]);
        std::cout << ",\"jack_unrounded\":";
        num(v::balance::scaled(3, native->actions[3][v::field::Gesture + 2], native->actionLoad.peak[3], native->actionLoad.work[3]));
        std::cout << "},\"metadata\":{\"decoded_heads\":" << source.notes.size()
                  << ",\"judged_heads\":" << cr::gaugeNoteCount(source)
                  << ",\"source_total\":" << source.total << ",\"effective_total\":" << native->total
                  << ",\"rank\":" << source.judgeRank << ",\"scratch_side\":\"left\",\"device_split\":\"3+4\"}";
    }
    std::cout << ",\"fit_count\":0}\n";
}
} // namespace

int main(int argc, char** argv) try {
    bool printPhrases = false;
    size_t phraseRows = 0;
    double rate = 1.;
    std::vector<std::filesystem::path> paths;
    for (int i = 1; i < argc; ++i) {
        const std::string arg(argv[i]);
        if (arg == "--phrases") printPhrases = true;
        else if (arg == "--phrase-rows") {
            if (++i == argc) throw std::invalid_argument("missing --phrase-rows value");
            const std::string value(argv[i]);
            if (value.empty() || value.find_first_not_of("0123456789") != value.npos) throw std::invalid_argument("invalid --phrase-rows value");
            phraseRows = std::stoull(value);
            if (!phraseRows || phraseRows > 1000000) throw std::invalid_argument("invalid --phrase-rows value");
        }
        else if (arg == "--rate") {
            if (++i == argc) throw std::invalid_argument("missing --rate value");
            size_t used = 0; rate = std::stod(argv[i], &used);
            if (used != std::string(argv[i]).size() || !(rate > 0.) || !std::isfinite(rate)) throw std::invalid_argument("invalid --rate value");
        } else if (arg.rfind("--", 0) == 0) throw std::invalid_argument("unknown option");
        else paths.emplace_back(arg);
    }
    if (paths.empty()) throw std::invalid_argument("usage: extract [--phrases] [--phrase-rows COUNT] [--rate POSITIVE] CHART [CHART...]");
    std::cout << std::setprecision(17);
    for (const auto& path : paths) {
        cr::RadarTempo tempo;
        auto chart = cr::decodeChart(path, 7, 0, &tempo);
        if (chart.notes.empty()) throw std::invalid_argument("empty native chart");
        speed(chart, tempo, rate);
        auto full = timeline(chart);
        auto records = windows(full, chart, tempo, phraseRows);
        const size_t phrases = records.size() - 1;
        common(full, records);
        for (size_t layout = 0; layout < 6; ++layout) { geometry(full, records, layout); devices(full, records, layout); }
        const auto native = cr::v44::measure(chart, tempo);
        const std::string id = path.stem().string();
        if (printPhrases) for (size_t i = 0; i < phrases; ++i) emit(id, records[i], false, i, phrases, phraseRows, rate, chart, nullptr);
        emit(id, records.back(), true, phrases, phrases, phraseRows, rate, chart, &native);
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n'; return 2;
}
