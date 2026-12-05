// Pure speed and lane-placement audit of the unchanged native v53S model.
// Usage: transform_probe CHART [CHART...]  -> 42 JSON records per chart.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <string>

namespace cr = chart_radar;
namespace v = cr::v53;
namespace f = v::fingering;

std::string quote(const std::string& value) {
    std::ostringstream out;
    out << '"';
    for (const unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << unsigned(c);
        else out << c;
    }
    out << '"';
    return out.str();
}

void number(double value) {
    if (!std::isfinite(value)) throw std::runtime_error("nonfinite native diagnostic");
    std::cout << value;
}

void values(const char* key, const cr::Scores& scores) {
    std::cout << ',' << quote(key) << ":[";
    bool first = true;
    for (auto a : cr::detailOrder) {
        if (!first) std::cout << ',';
        first = false;
        number(scores[a]);
    }
    std::cout << ']';
}

// These are the actual per-axis inputs immediately before balance::convert's
// rounding. Computing them independently also checks the public output path.
cr::Scores beforeBalance(const cr::v44::Sections& m) {
    cr::Scores source{};
    source[cr::Stamina] = v::open_n::endurance(m.pattern.stamina);
    source[cr::Soflan] = v::open_n::reading(m.scrollReading.dose(), cr::v46::visualEnergy(m.scrollReading.context));
    const auto movement = v::returns_o::score(m.actions);
    for (size_t a = 0; a < movement.size(); ++a)
        source[cr::detailOrder[v::study::primary[a]]] = movement[a];
    for (size_t j : {size_t(3), size_t(4)})
        source[cr::detailOrder[j]] = m.actions[j][v::field::Gesture + 2];
    return source;
}

cr::Scores unrounded(const cr::v44::Sections& m, const cr::Scores& source) {
    cr::Scores out{};
    for (size_t j = 0; j < cr::Count; ++j) {
        const auto a = cr::detailOrder[j];
        const double peak = j == 7 ? m.human[a][6] : m.actionLoad.peak[j];
        const double work = j == 7 ? m.human[a][7] : m.actionLoad.work[j];
        out[a] = v::balance::scaled(j, source[a], peak, work);
    }
    return out;
}

void notesPath(const cr::v44::Sections& m, double rawNoteScore) {
    namespace n = v::open_n;
    const auto& x = m.actions[v::independent::Flow];
    const double motor = n::motor(v::independent::Flow, x);
    const double specific = n::specific(v::independent::Flow, x, n::motorMap(motor));
    const double pressure = n::pressure(x);
    const double fit = n::core(v::independent::Flow, x, specific, pressure);
    const double rate = v::range_m::rate(v::independent::Flow, x);
    const double repeat = n::ref::points * std::sqrt(.5 * rate) * v::upper::ramp((rate - .55) / .90);
    const double ratio = std::sqrt(motor / n::ref::motor * pressure / n::ref::pressure);
    const double intensity = n::ref::points * std::pow(ratio, 1.65);
    const double peak = m.actionLoad.peak[0], work = m.actionLoad.work[0];
    const auto& b = v::balance::coeff[0];
    const double main = rawNoteScore * (b[0] + b[1] * std::log1p(rawNoteScore / v::balance::centre));
    const double rateTerm = b[2] * std::sqrt(rawNoteScore * v::balance::units[0][0] * std::pow(peak, 1.4));
    const double doseTerm = b[3] * std::sqrt(rawNoteScore * v::balance::units[0][1] * std::pow(work, .65));
    std::cout << ",\"notes_path\":{";
    bool first = true;
    for (const auto& [name, value] : std::initializer_list<std::pair<const char*, double>>{
             {"motor", motor}, {"specific", specific}, {"pressure", pressure},
             {"fit", fit}, {"rate", rate}, {"repeat", repeat}, {"intensity", intensity},
             {"unit", x[v::field::Unit]}, {"risk", x[v::field::Risk]},
             {"gesture", x[v::field::Gesture]}, {"source", rawNoteScore},
             {"balance_main", main}, {"balance_rate", rateTerm}, {"balance_work", doseTerm},
             {"load_peak", peak}, {"load_work", work}}) {
        if (!first) std::cout << ',';
        first = false;
        std::cout << quote(name) << ':';
        number(value);
    }
    std::cout << '}';
}

template<class Rows>
void handDistribution(const Rows& rows) {
    std::cout << ",\"hand_distribution\":{";
    for (int split : {3, 4}) {
        if (split == 4) std::cout << ',';
        std::cout << quote(std::to_string(split) + "+" + std::to_string(7 - split)) << ":{";
        const unsigned left = (1u << split) - 1;
        std::array<std::array<size_t, 5>, 5> pairs{};
        size_t leftActions = 0, rightActions = 0, leftHeads = 0, rightHeads = 0;
        for (const auto& row : rows) {
            const unsigned mask = unsigned(row.keys) & 127u;
            const auto a = f::count(mask & left), b = f::count(mask & (127u ^ left));
            ++pairs[a][b];
            leftActions += a != 0; rightActions += b != 0;
            leftHeads += a; rightHeads += b;
        }
        std::cout << "\"left_actions\":" << leftActions << ",\"right_actions\":" << rightActions
                  << ",\"left_key_heads\":" << leftHeads << ",\"right_key_heads\":" << rightHeads
                  << ",\"width_counts\":[";
        for (size_t i = 0; i < pairs.size(); ++i) {
            if (i) std::cout << ',';
            std::cout << '[';
            for (size_t j = 0; j < pairs[i].size(); ++j) {
                if (j) std::cout << ',';
                std::cout << pairs[i][j];
            }
            std::cout << ']';
        }
        std::cout << "]}";
    }
    std::cout << '}';
}

void handLoad(const cr::v44::Sections& m) {
    std::cout << ",\"hands\":{";
    for (int device = 0; device < 2; ++device) {
        if (device) std::cout << ',';
        std::cout << quote(device ? "pad" : "keys") << ":{";
        bool first = true;
        for (const auto& [name, channel] : std::initializer_list<std::pair<const char*, f::Channel>>{
                 {"rate", f::Rate}, {"return", f::Return}, {"separate", f::Separate},
                 {"pivot", f::Pivot}, {"turn", f::Turn}, {"chord", f::Chord},
                 {"skew", f::Skew}, {"wheel", f::Wheel}, {"effort", f::Effort},
                 {"endurance", f::Endurance}}) {
            if (!first) std::cout << ',';
            first = false;
            std::cout << quote(name) << ':';
            number(m.hands[device][f::Fourth][channel]);
        }
        std::cout << '}';
    }
    std::cout << '}';
}

std::pair<cr::DecodedChart, cr::RadarTempo> transform(
        const cr::DecodedChart& source, const cr::RadarTempo& timing,
        const std::string& order, double rate) {
    if (!(rate > 0.) || !std::isfinite(rate)) throw std::invalid_argument("invalid speed");
    auto chart = source;
    auto tempo = timing;
    for (auto& note : chart.notes) {
        note.start /= rate;
        note.end /= rate;
        if (note.lane >= 0 && note.lane < 7) {
            const auto slot = order.find(char('1' + note.lane));
            if (slot == std::string::npos) throw std::invalid_argument("non-permutation layout");
            note.lane = static_cast<int>(slot);
        }
    }
    std::stable_sort(chart.notes.begin(), chart.notes.end(), [](const cr::Note& a, const cr::Note& b) {
        return std::pair{a.start, a.lane} < std::pair{b.start, b.lane};
    });
    for (auto& change : chart.changes) {
        change.time /= rate;
        change.stop /= rate;
        // Tempo ratios and reversal flags are properties of the same chart.
    }
    tempo.mainVotes.clear();
    for (const auto& [bpm, votes] : timing.mainVotes) tempo.mainVotes[bpm * rate] += votes;
    for (auto& [time, bpm] : tempo.tempos) { time /= rate; bpm *= rate; }
    for (auto& [beat, bpm] : tempo.beatTempos) bpm *= rate;
    if (chart.notes.size() != source.notes.size() || chart.total != source.total ||
        chart.judgeRank != source.judgeRank || cr::gaugeNoteCount(chart) != cr::gaugeNoteCount(source))
        throw std::runtime_error("speed/layout transformation changed gauge inputs");
    return {std::move(chart), std::move(tempo)};
}

int main(int argc, char** argv) try {
    if (argc < 2) throw std::invalid_argument("usage: transform_probe CHART [CHART...]");
    std::cout << std::setprecision(17);
    constexpr double rates[] = {.5, .75, .98, 1., 1.02, 1.25, 1.5};
    for (int arg = 1; arg < argc; ++arg) {
        const std::filesystem::path path(argv[arg]);
        cr::RadarTempo timing;
        const auto source = cr::decodeChart(path, 7, 0, &timing);
        if (source.notes.empty()) throw std::invalid_argument("empty native SP7 chart");
        for (double rate : rates) for (const auto* order : f::orders) {
            const auto [chart, tempo] = transform(source, timing, order, rate);
            const auto m = cr::v44::measure(chart, tempo);
            const auto scores = cr::v44::scores(m);
            const auto balanceInput = beforeBalance(m);
            const auto exact = unrounded(m, balanceInput);
            for (size_t axis = 0; axis < cr::Count; ++axis)
                if (std::round(100. * exact[axis]) / 100. != scores[axis])
                    throw std::runtime_error("unrounded path does not reproduce native scores");
            const auto movement = v::returns_o::score(m.actions);
            const auto keys = v::independent::keyboard(chart, tempo);
            const auto raw = v::transfer::gestures(keys, false);
            const auto grouped = v::transfer::gestures(keys, true);
            double support = 0.;
            const auto prepared = v::returns_o::prepared(keys, &support);
            const auto scratch = std::count_if(chart.notes.begin(), chart.notes.end(), [](const auto& n) { return n.lane == 7; });
            std::cout << "{\"id\":" << quote(path.stem().string()) << ",\"decode_seed\":0,\"order\":" << quote(order)
                      << ",\"rate\":" << rate << ",\"heads\":" << m.heads
                      << ",\"decoded_heads\":" << chart.notes.size() << ",\"scratch_objects\":" << scratch
                      << ",\"total\":" << m.total << ",\"source_total\":" << chart.total
                      << ",\"judge\":" << chart.judgeRank << ",\"duration_s\":" << m.duration
                      << ",\"axes\":[\"NOTES\",\"TECH\",\"DELAY\",\"JACK\",\"CHORD\",\"STAMINA\",\"SCRATCH\",\"SOFLAN\"]";
            values("s", scores);
            values("unrounded", exact);
            values("balance_input", balanceInput);
            std::cout << ",\"rawNoteScore\":";
            number(movement[v::independent::Flow]);
            std::cout << ",\"jack_unrounded\":";
            number(exact[cr::Jack]);
            notesPath(m, movement[v::independent::Flow]);
            std::cout << ",\"original_rows\":" << raw.size() << ",\"grouped_rows\":" << grouped.size()
                      << ",\"prepared_rows\":" << prepared.size() << ",\"prepared_support\":" << support;
            handDistribution(raw);
            handLoad(m);
            std::cout << ",\"fit_count\":0}\n";
        }
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 2;
}
