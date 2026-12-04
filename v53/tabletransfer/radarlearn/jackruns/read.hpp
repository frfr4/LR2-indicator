#pragma once
#include "../../../identifiability/events/events.hpp"
#include "runs.hpp"

namespace chart_radar::v53::jackruns {
inline Rows read(const std::filesystem::path& p) {
    const auto id=p.stem().string();
    const bool md=id.size()==32 && id.find_first_not_of("0123456789abcdef")==std::string::npos;
    const auto d=event_sidecar::read(p,md?event_sidecar::catalogSeed(id):0);
    Rows rows;
    std::vector<std::pair<double,double>> stops;
    for(const auto& change:d.chart.changes)if(change.stop>0.) {
        const auto begin=change.time-change.stop;
        const auto& tt=d.tempo.tempos;
        auto it=std::upper_bound(tt.begin(),tt.end(),std::make_pair(begin+1.e-8,std::numeric_limits<double>::infinity()));
        if(it!=tt.begin())--it;
        stops.emplace_back(change.time,change.stop*it->second/60.);
    }
    std::sort(stops.begin(),stops.end());
    size_t nextStop=0;
    double pause=0.;
    for(size_t i=0;i<d.chart.notes.size();++i) {
        const auto& n=d.chart.notes[i];
        if(!d.judged[i]||n.lane<0||n.lane>6)continue;
        while(nextStop<stops.size()&&stops[nextStop].first<=n.start) pause+=stops[nextStop++].second;
        if(rows.empty()||rows.back().t!=n.start)rows.push_back({n.start,n.beat,pause,0});
        auto& row=rows.back();row.keys|=1u<<n.lane;row.beatOffset[n.lane]=n.beat-row.beat;
    }
    return rows;
}
}
