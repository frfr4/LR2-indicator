// Ordinary SP7 single-note input replay. The included judge and HP code are
// extracted unchanged from S. Input plans never change the chart's gauge count.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>
#include "gauge_reference.hpp"

constexpr int SLOTS = 16;
constexpr int MAX_TICK = 86'400'000;
struct EXTENDEDPLAYERSTATS {
    int lpr{}, cb{}, noteCount{}, lastFastSlow{}, epg{}, lpg{}, lastHitOffset{};
    int egr{}, lgr{}, fast{}, slow{}, egd{}, lgd{}, ebd{}, lbd{}, epr{};
};
using EXTENDEDPLAYERSTATSCOURSE = EXTENDEDPLAYERSTATS;
struct NoteStruct {
    double realTiming{};
    int mine{}, val{1}, stage{}, active{};
    bool focus{true};
};
struct Lane { std::vector<NoteStruct> notes; int size{}, note_count{}, noteVal{}; };
struct Player {
    EXTENDEDPLAYERSTATS extendedStats, extendedColumnStats[8];
    EXTENDEDPLAYERSTATS extendedStatsCourse, extendedColumnStatsCourse[8];
    int lastJudgedColumnIdx{}, judgetime[6]{}, note_current{}, totalnotes{};
    double HP[6]{}, judge_damage[6][6]{};
};
struct Sound { int load{}; };
struct GamePlay {
    Player player[1]; Lane bmsobj_note[8];
    int isCourse{}, autojudge_midcount{}, autojudge_midsum{};
    Sound keysound[2], sysSound;
    int autojudge_mid{};
};
struct game {
    GamePlay gameplay;
    struct { int chnKey{}, chnStageKey[5]{}; struct { Sound mine; } sysSound; } audio;
    int timer1{};
};
template<class... T> void PlaySound(T&&...) {}
template<class... T> void SetTimeLapse(T&&...) {}
template<class... T> void UpdateFastSlowDisplay(T&&...) {}
template<class... T> void recordHit(T&&...) {}
template<class... T> void ApplyJudgeMine(T&&...) { throw std::logic_error("mine unsupported"); }
struct Event { int tick, lane, index, grade; bool focus; double hp; };
std::vector<Event> events;
int tick, selectedGauge;
int ApplyJudgeNote(int judge, game* g, int p, int lane, int*, int) {
    auto& player = g->gameplay.player[p];
    if (judge >= 1) ++player.note_current;
    const auto& line = g->gameplay.bmsobj_note[lane];
    const bool focus = line.notes.at(line.note_count).focus;
    if (focus) {
        #include "hp.inc"
    }
    events.push_back({tick, lane, line.note_count, judge, focus, player.HP[selectedGauge]});
    return 1;
}
int JudgeToScore(int judge, game* g, int p, int lane, int replay) {
    return ApplyJudgeNote(judge, g, p, lane, &g->timer1, replay);
}
#include "judge.inc"

int main() try {
    int rank, heads, headerTotal, n, k;
    double entry;
    if (!(std::cin >> rank >> heads >> headerTotal >> entry >> selectedGauge >> n >> k))
        throw std::invalid_argument("expected rank heads TOTAL entry gauge n k");
    if (rank < 0 || rank > 3 || heads < 1 || heads > 2'000'000 ||
        n < 1 || n > heads || k < 0 || k > 2'000'000 ||
        !std::isfinite(entry) || entry < 2. || entry > 100. ||
        (selectedGauge != 1 && selectedGauge != 3))
        throw std::invalid_argument("unsupported rank, counts, entry HP, or gauge");
    game state{};
    auto* gp = &state.gameplay;
    const int p = 0, notes = heads;
    // The gameplay loader stores TOTAL in an int, then divides by float notes.
    int total[2] = {headerTotal, headerTotal};
    if (headerTotal < 1)
        total[0] = total[1] = static_cast<int>(chart_radar::defaultGaugeTotal(heads));
    #include "windows.inc"
    const double dmg = chart_radar::hardDamageMultiplier(heads, total[p]);
    #include "damage.inc"
    auto& player = gp->player[p];
    // ProcSinglenote consumes this replay's target list. The damage table above
    // uses full-chart heads and TOTAL, including notes outside this excerpt.
    player.totalnotes = n;
    std::fill(std::begin(player.HP), std::end(player.HP), entry);
    int first = MAX_TICK, last = 0;
    double previousNoteTime = -1.;
    for (int i = 0; i < n; ++i) {
        int lane, focus;
        double time;
        if (!(std::cin >> lane >> time >> focus) || lane < 0 || lane > 7 ||
            !std::isfinite(time) || time < 0. || time > MAX_TICK - 202 ||
            time < previousNoteTime || (focus != 0 && focus != 1))
            throw std::invalid_argument("invalid or unsorted target note");
        auto& line = gp->bmsobj_note[lane];
        if (!line.notes.empty() && time <= line.notes.back().realTiming)
            throw std::invalid_argument("same-lane targets must increase strictly");
        NoteStruct note{time};
        note.focus = focus != 0;
        line.notes.push_back(note);
        ++line.size;
        previousNoteTime = time;
        first = std::min(first, int(time));
        last = std::max(last, int(time) + 202);
    }
    std::map<int, unsigned> keys;
    int previousTick = -2;
    unsigned previousMask = 0;
    for (int i = 0; i < k; ++i) {
        int time;
        unsigned mask;
        if (!(std::cin >> time >> mask) || time < 0 || time > MAX_TICK ||
            time <= previousTick || mask == 0 || mask > 255)
            throw std::invalid_argument("invalid or unsorted physical input");
        // Validate the whole plan before judging, including after a HARD death.
        if (time == previousTick + 1 && (mask & previousMask))
            throw std::invalid_argument("no key-up tick");
        keys.emplace(time, mask);
        previousTick = time;
        previousMask = mask;
        first = std::min(first, time);
        last = std::max(last, time);
    }
    std::string extra;
    if (std::cin >> extra) throw std::invalid_argument("trailing input");
    // Expired notes are consumed at most once per lane per polling tick. With
    // several targets inside one millisecond, last-target + 202 alone leaves
    // a queue behind. By `last` every target has expired; n further ticks are
    // a conservative bound for draining all lanes without changing the judge.
    const long long drainBound = static_cast<long long>(last) + n;
    if (drainBound >= std::numeric_limits<int>::max())
        throw std::invalid_argument("polling drain would exceed the tick range");
    const int finalTick = static_cast<int>(drainBound);
    for (tick = first; tick <= finalTick; ++tick) {
        const auto it = keys.find(tick);
        const unsigned mask = it == keys.end() ? 0 : it->second;
        // Same 1 ms polling and scratch-first order as the previous S replay.
        for (int lane = 0; lane < 8; ++lane) {
            const auto& line = gp->bmsobj_note[lane];
            if (line.note_count < line.size)
                ProcSinglenote(&state, lane, (mask >> lane) & 1u, tick, p);
        }
        if (selectedGauge == 1 && player.HP[1] < 2.) break;
        if (player.note_current == n) break;
    }
    int consumed = 0;
    for (const auto& lane : gp->bmsobj_note) consumed += lane.note_count;
    if (consumed != player.note_current ||
        (!(selectedGauge == 1 && player.HP[1] < 2.) && consumed != n))
        throw std::runtime_error("unconsumed targets after bounded polling drain");
    std::cout << std::setprecision(17);
    for (const auto& e : events)
        std::cout << e.tick << ' ' << e.lane << ' ' << e.index << ' '
                  << e.grade << ' ' << e.focus << ' ' << e.hp << '\n';
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 2;
}
