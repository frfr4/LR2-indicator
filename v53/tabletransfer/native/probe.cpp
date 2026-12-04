#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <numeric>

namespace cr = chart_radar;
namespace es = cr::event_sidecar;
namespace f = cr::v53::fingering;
constexpr const char* axes[] = {"notes","tech","delay","jack","chord","stamina","scratch","soflan"};
constexpr const char* moments[] = {"mean","fourth","eighth","peak","ending","suffix"};
constexpr const char* channels[] = {"rate","return","separate","pivot","turn","chord","skew","wheel","effort","endurance"};
constexpr const char* sequence[] = {"strain","slip","worst_return","mean_return","jitter","repeat","travel","beat_change","read","flow","carry","compound"};
constexpr const char* phases[] = {"mean","fourth","eighth","suffix","ending_mean","ending_fourth"};
using Cells = std::vector<std::pair<std::string,double>>;

Cells features(const es::Timeline& timeline, const cr::v44::Sections& m) {
    const auto& chart=timeline.chart;
    Cells row;
    auto add=[&](std::string name,double value) {
        if (!std::isfinite(value)) throw std::runtime_error("nonfinite "+name);
        row.emplace_back(std::move(name),value);
    };
    auto raw=cr::v53::player_s::estimate(m,chart.judgeRank,cr::v53::conversion::neutralActions(m));
    add("s_easy",m.gaugeFlags&8 ? -1. : raw[0]);
    add("s_hard",raw[1]);
    const auto scores=cr::v44::scores(m);
    for (size_t a=0;a<8;++a) add("axis_"+std::string(axes[a]),scores[cr::detailOrder[a]]);
    const auto rule=cr::gauge47::rule(static_cast<int>(m.heads),static_cast<int>(m.total));
    add("gauge_total",m.total);
    add("gauge_normal",m.normalTotal);
    add("gauge_gain",rule.gain);
    add("gauge_poor",rule.poor);
    add("gauge_poor_budget",cr::gauge47::poorBudget(rule));
    add("gauge_rank",chart.judgeRank);
    add("gauge_easy_available",int(!(m.gaugeFlags&8)));
    add("motion_heads",m.heads);
    add("motion_duration",m.duration);
    unsigned keyHolds=0,deckHolds=0,deckHeads=0,joint=0,disjoint=0,prev=0,withKey=0,withDeck=0;
    double keySeconds=0.,deckSeconds=0.;
    for (size_t i=0;i<chart.notes.size();++i) {
        const auto& n=chart.notes[i];
        if (!timeline.judged[i] || n.end<=n.start) continue;
        if (n.lane==7) {++deckHolds; deckSeconds+=n.end-n.start;}
        else {++keyHolds; keySeconds+=n.end-n.start;}
    }
    for (const auto& e:timeline.edges) {
        const auto k=e.heads&127u;
        const auto continuing=e.heldBefore&~e.releases;
        if (continuing&127u) withKey+=f::count(k);
        if (continuing&128u) withDeck+=f::count(k);
        if (e.heads&128u) { ++deckHeads; joint+=k!=0; }
        if (!k) continue;
        disjoint+=f::count(k)>=2 && f::count(prev)>=2 && !(k&prev);
        prev=k;
    }
    add("motion_key_holds",keyHolds); add("motion_scratch_holds",deckHolds);
    add("motion_key_hold_seconds",keySeconds); add("motion_scratch_hold_seconds",deckSeconds);
    add("motion_scratch_heads",deckHeads); add("motion_scratch_joint_rows",joint);
    add("motion_disjoint_chord_transitions",disjoint);
    add("motion_key_heads_under_key_hold",withKey); add("motion_key_heads_under_scratch_hold",withDeck);
    for (unsigned dev=0;dev<2;++dev) for (size_t moment=0;moment<f::Moments;++moment) {
        const std::string prefix=std::string("motion_")+(dev?"controller_":"keyboard_")+moments[moment]+"_";
        for (size_t c=0;c<f::Channels;++c) {
            double sum=0.,lo=m.hands[dev][moment][c],hi=lo;
            for (unsigned j=dev;j<m.hands.size();j+=2) {
                const auto cost=m.hands[j][moment][c];
                sum+=cost; lo=std::min(lo,cost); hi=std::max(hi,cost);
            }
            add(prefix+channels[c],sum/(m.hands.size()/2));
            if (c==f::Effort || c==f::Endurance) add(prefix+channels[c]+"_layout_span",hi-lo);
        }
    }
    for (size_t p=0;p<m.sequence.size();++p)
        for (size_t c=0;c<m.sequence[p].size();++c)
            add(std::string("motion_sequence_")+phases[p]+"_"+sequence[c],m.sequence[p][c]);
    return row;
}

int main() {
    const bool streamGood=std::cout.good();
    if (!streamGood) return 1;
    std::cout<<std::setprecision(17);
    bool header=false;
    for (std::string file; std::getline(std::cin,file);) try {
        std::filesystem::path path(file);
        const auto md=path.stem().string();
        const auto data=es::read(path,es::catalogSeed(md));
        if (data.chart.notes.empty()) throw std::runtime_error("no playable SP7 heads");
        const auto measured=cr::v44::measure(data.chart,data.tempo);
        const auto row=features(data,measured);
        if (!header) {
            std::cout<<"md5";
            for (const auto& cell:row) std::cout<<'\t'<<cell.first;
            std::cout<<'\n'; header=true;
        }
        std::cout<<md;
        for (const auto& cell:row) std::cout<<'\t'<<cell.second;
        std::cout<<'\n'<<std::flush;
    } catch (const std::exception& e) {
        std::cerr<<file<<'\t'<<e.what()<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:1;
}
