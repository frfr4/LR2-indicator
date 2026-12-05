// Compare a scoped-pressure JACK candidate with the adopted native S model.
// The candidate changes only the final JACK tempo integral stored in the
// measured copy. Gauge evaluation reads the original, unmodified observations.
#include "model44.hpp"
#include "native_pressure.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>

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
    if (!std::isfinite(value)) throw std::runtime_error("nonfinite native result");
    std::cout << value;
}
void values(const char* key, const cr::Scores& scores) {
    std::cout << ',' << quote(key) << ":[";
    for (size_t j = 0; j < cr::Count; ++j) {
        if (j) std::cout << ',';
        number(scores[cr::detailOrder[j]]);
    }
    std::cout << ']';
}
template<class Values>
void list(const char* key, const Values& items) {
    std::cout << ',' << quote(key) << ":[";
    bool first = true;
    for (auto item : items) {
        if (!first) std::cout << ',';
        first = false;
        number(item);
    }
    std::cout << ']';
}

// Same decoded-event transformation as the preceding native S audit. No
// serialization into a new BMS grid; simultaneous inputs, holds, TOTAL,
// judge rank, scratch lane and the note count are retained.
std::pair<cr::DecodedChart, cr::RadarTempo> transform(
        const cr::DecodedChart& source, const cr::RadarTempo& timing,
        const std::string& order, double rate) {
    auto chart = source;
    auto tempo = timing;
    for (auto& note : chart.notes) {
        note.start /= rate;
        note.end /= rate;
        if (note.lane >= 0 && note.lane < 7) {
            const auto slot = order.find(char('1' + note.lane));
            if (slot == std::string::npos) throw std::invalid_argument("invalid layout");
            note.lane = static_cast<int>(slot);
        }
    }
    std::stable_sort(chart.notes.begin(), chart.notes.end(), [](const cr::Note& a, const cr::Note& b) {
        return std::pair{a.start, a.lane} < std::pair{b.start, b.lane};
    });
    for (auto& change : chart.changes) {
        change.time /= rate;
        change.stop /= rate;
    }
    tempo.mainVotes.clear();
    for (const auto& [bpm, votes] : timing.mainVotes) tempo.mainVotes[bpm * rate] += votes;
    for (auto& [time, bpm] : tempo.tempos) { time /= rate; bpm *= rate; }
    for (auto& [beat, bpm] : tempo.beatTempos) bpm *= rate;
    if (chart.notes.size() != source.notes.size() || chart.total != source.total ||
        chart.judgeRank != source.judgeRank || cr::gaugeNoteCount(chart) != cr::gaugeNoteCount(source))
        throw std::runtime_error("transformation changed fixed gauge inputs");
    return {std::move(chart), std::move(tempo)};
}

int main(int argc, char** argv) try {
    if (argc < 2) throw std::invalid_argument("chart_probe [--matrix] CHART...");
    std::cout << std::setprecision(17);
    const bool matrix = std::string(argv[1]) == "--matrix";
    const std::vector<double> rates = matrix ? std::vector<double>{.98, 1., 1.02} : std::vector<double>{1.};
    const std::vector<std::string> layouts = matrix ?
        std::vector<std::string>{"1234567", "7654321", "1357246", "6427531", "1324657", "7564231"} :
        std::vector<std::string>{"1234567"};
    for (int arg = matrix ? 2 : 1; arg < argc; ++arg) {
        const std::filesystem::path path(argv[arg]);
        cr::RadarTempo timing;
        const auto source = cr::decodeChart(path, 7, 0, &timing);
        if (source.notes.empty()) throw std::invalid_argument("empty SP7 original");
        for (const auto& order : layouts) for (double rate : rates) {
            const auto [chart, tempo] = transform(source, timing, order, rate);
            const auto m = cr::v44::measure(chart, tempo);
            const auto keys = v::independent::keyboard(chart, tempo);
            const double local = v::jack_pressure::measure(keys, chart.total);
            auto proposed = m;
            proposed.actions[v::independent::Rehit][v::field::Gesture + 2] = local;
            const auto oldScores = cr::v44::scores(m), newScores = cr::v44::scores(proposed);
            const double oldExact = v::balance::scaled(3, m.actions[3][v::field::Gesture + 2], 0., 0.);
            const double newExact = v::balance::scaled(3, local, 0., 0.);
            if (std::round(100. * oldExact) / 100. != oldScores[cr::detailOrder[3]] ||
                std::round(100. * newExact) / 100. != newScores[cr::detailOrder[3]])
                throw std::runtime_error("candidate output differs from native final conversion");
            const auto oldActions = v::conversion::neutralActions(m), newActions = v::conversion::neutralActions(proposed);
            double gaugeDifference = 0.;
            for (size_t i = 0; i < oldActions.size(); ++i)
                gaugeDifference = std::max(gaugeDifference, std::abs(oldActions[i] - newActions[i]));
            const auto oldGauge = v::player_s::estimate(m, chart.judgeRank, oldActions);
            const auto newGauge = v::player_s::estimate(proposed, chart.judgeRank, newActions);
            const auto oldLamps = cr::v44::chartLamps(m, chart.judgeRank), newLamps = cr::v44::chartLamps(proposed, chart.judgeRank);
            double other = 0.;
            for (size_t j = 0; j < cr::Count; ++j) if (j != 3)
                other = std::max(other, std::abs(oldScores[cr::detailOrder[j]] - newScores[cr::detailOrder[j]]));
            if (other != 0. || gaugeDifference != 0. || oldGauge != newGauge ||
                oldLamps.easy != newLamps.easy || oldLamps.hard != newLamps.hard)
                throw std::runtime_error("candidate changed another axis or the gauge prediction");
            auto actual = m.actions[3];
            const auto scope = v::jack_pressure::scope(v::tempo_q::source(keys), actual);
            std::cout << "{\"md5\":" << quote(path.stem().string()) << ",\"order\":" << quote(order)
                      << ",\"rate\":" << rate << ",\"heads\":" << cr::gaugeNoteCount(chart)
                      << ",\"total\":" << chart.total << ",\"judge_rank\":" << chart.judgeRank;
            values("s", oldScores); values("candidate", newScores);
            std::cout << ",\"jack_unrounded\":" << oldExact << ",\"candidate_jack_unrounded\":" << newExact;
            list("gauge_unrounded_s", oldGauge); list("gauge_unrounded_candidate", newGauge);
            list("lamps_s", std::array<double, 2>{oldLamps.easy, oldLamps.hard});
            list("lamps_candidate", std::array<double, 2>{newLamps.easy, newLamps.hard});
            std::cout << ",\"other_axis_max_abs_diff\":" << other
                      << ",\"gauge_action_max_abs_diff\":" << gaugeDifference
                      << ",\"scope\":{\"qualifying_returns\":" << scope.qualifying_returns
                      << ",\"components\":" << scope.support_components
                      << ",\"observed_rows\":" << scope.observed_rows
                      << ",\"selected_rows\":" << scope.selected_rows << '}'
                      << ",\"hands_fourth\":{";
            for (int device = 0; device < 2; ++device) {
                if (device) std::cout << ',';
                std::cout << quote(device ? "beat_controller" : "keyboard") << ":{";
                bool first = true;
                for (const auto& [name, channel] : std::initializer_list<std::pair<const char*, f::Channel>>{
                         {"return", f::Return}, {"separate", f::Separate}, {"pivot", f::Pivot},
                         {"turn", f::Turn}, {"chord", f::Chord}, {"skew", f::Skew},
                         {"wheel", f::Wheel}, {"effort", f::Effort}, {"endurance", f::Endurance}}) {
                    if (!first) std::cout << ',';
                    first = false;
                    std::cout << quote(name) << ':';
                    number(m.hands[device][f::Fourth][channel]);
                }
                std::cout << '}';
            }
            std::cout << "},\"fits_performed\":0}\n";
        }
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
