// 짧은 같은 레인 타격 묶음이 다른 레인으로 실제 인계되는 시각을 기록한다.
#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace es = chart_radar::event_sidecar;
struct Row { double t; unsigned keys; };
struct Group { unsigned mask; std::vector<size_t> rows; };
struct Handoff {
    bool full = false, recurring = false, otherAnchor = false;
    unsigned pairs = 0;
    double hz = 0.;
};

void mark(const std::vector<Row>& rows, const std::vector<Group>& groups,
          bool full, std::vector<Handoff>& found) {
    bool previousMatch = false;
    for (size_t g=1; g<groups.size(); ++g) {
        const auto& a=groups[g-1];
        const auto& b=groups[g];
        const auto shortGroup=[](const Group& x) {
            return x.mask && x.rows.size()>=2 && x.rows.size()<=3;
        };
        if (!shortGroup(a) || !shortGroup(b) || (a.mask & b.mask)) {
            previousMatch=false;
            continue;
        }
        std::vector<double> gaps;
        for (const Group* group : {&a,&b})
            for (size_t j=1; j<group->rows.size(); ++j)
                gaps.push_back(rows[group->rows[j]].t-rows[group->rows[j-1]].t);
        std::sort(gaps.begin(),gaps.end());
        const double median=(gaps[(gaps.size()-1)/2]+gaps[gaps.size()/2])/2.;
        const double crossing=rows[b.rows.front()].t-rows[a.rows.back()].t;
        // 국소 리듬과 관계없는 긴 쉼을 건너 두 재타를 하나의 교대로 묶지 않는다.
        if (median<=0. || crossing<=0. || std::max(crossing,gaps.back())>2.*median+1e-9*median) {
            previousMatch=false;
            continue;
        }
        auto& hand=found[b.rows.front()];
        hand.full |= full;
        hand.recurring |= previousMatch;
        if (!full) ++hand.pairs;
        hand.hz=std::max(hand.hz,1./median);
        unsigned intersection=127u & ~(a.mask|b.mask);
        for (size_t r=a.rows.front(); intersection && r<=b.rows.back(); ++r)
            intersection &= rows[r].keys;
        hand.otherAnchor |= intersection!=0;
        previousMatch=true;
    }
}

void project(const std::vector<Row>& rows, unsigned mask, bool full,
             std::vector<Handoff>& found) {
    std::vector<Group> groups;
    for (size_t i=0;i<rows.size();++i) {
        unsigned key=rows[i].keys & mask;
        if (!key) continue;  // 다른 반주가 사이에 끼어도 대상 두 레인의 순서는 보존한다.
        if (!full && key==mask) key=0;  // 둘을 함께 친 행은 두 레인의 교대를 끊는다.
        if (groups.empty() || groups.back().mask!=key) groups.push_back({key,{}});
        groups.back().rows.push_back(i);
    }
    mark(rows,groups,full,found);
}

std::vector<double> measure(const std::vector<Row>& rows) {
    std::vector<Handoff> found(rows.size());
    project(rows,127,true,found);
    for (unsigned i=0;i<7;++i)
        for (unsigned j=i+1;j<7;++j) project(rows,(1u<<i)|(1u<<j),false,found);
    unsigned count=0,full=0,multi=0,recurring=0,parallel=0;
    double energy=0.,peak=0.;
    std::array<double,4> parts{};
    for (const auto& h:found) if (h.hz>0.) {
        ++count; full+=h.full; multi+=h.pairs>1; recurring+=h.recurring; parallel+=h.otherAnchor;
        const double work=std::pow(h.hz,4);
        energy+=work; peak=std::max(peak,h.hz);
        parts[h.full?0:1]+=work;
        if(h.recurring) parts[2]+=work;
        if(h.otherAnchor) parts[3]+=work;
    }
    return {double(rows.size()),double(count),double(full),double(multi),double(recurring),
            double(parallel),peak,std::pow(energy,.25),std::pow(parts[0],.25),
            std::pow(parts[1],.25),std::pow(parts[2],.25),std::pow(parts[3],.25)};
}

int main(int argc,char** argv) try {
    const bool game = argc==2 && std::string(argv[1])=="--game-rows";
    const bool synthetic = game || (argc==2 && std::string(argv[1])=="--rows");
    if (argc!=1 && !synthetic) return 2;
    std::cout << std::setprecision(17);
    for (std::string line;std::getline(std::cin,line);) {
        std::vector<Row> rows;
        std::string id;
        if (synthetic) {
            std::istringstream in(line); in>>id;
            for (Row r;in>>r.t>>r.keys;) {
                if (!r.keys || r.keys>127 || (!rows.empty() && r.t<=rows.back().t)) return 3;
                rows.push_back(r);
            }
            if (!in.eof()) return 4;
        } else {
            std::filesystem::path path(line); id=path.stem().string();
            auto source=es::read(path,es::catalogSeed(id));
            for (auto& e:source.edges) if (auto m=e.heads&127u) rows.push_back({e.t,m});
        }
        std::cout<<id;
        for (auto value:measure(rows)) std::cout<<'\t'<<value;
        if (game) {
            namespace cr=chart_radar;
            cr::DecodedChart chart{{},{},300.,cr::bms::Layout(7),2};
            cr::RadarTempo tempo;
            tempo.tempos={{0.,120.}}; tempo.beatTempos={{0.,120.}};
            for (const auto& r:rows) for (int lane=0;lane<7;++lane) if (r.keys & (1u<<lane))
                chart.notes.push_back({r.t,r.t,lane,r.t*2.});
            tempo.mainVotes[120.]=int(chart.notes.size());
            auto score=cr::v44::scores(cr::v44::measure(chart,tempo));
            std::cout<<'\t'<<score[cr::detailOrder[1]];
        }
        std::cout<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:1;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
