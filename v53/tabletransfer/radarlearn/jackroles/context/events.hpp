#pragma once
#include "../roles.hpp"
#include <iomanip>
#include <ostream>
#include <sstream>
#include <tuple>

namespace chart_radar::v53::jackroles::ledger {

inline void header(std::ostream& out) {
    out<<"md5\tevent\tstart_s\tend_s\tfrom_lanes\tto_lanes\tcommon_lanes"
         "\thit_rows\thit_times_s\tlane_first_hit\tlane_last_hit\tchain_first_hit\tchain_last_hit\tchain_hits"
         "\tfrom_end_row\tto_begin_row\tstarts_before_span\n";
}
inline std::string digits(unsigned mask) {
    std::string s;
    for(unsigned i=0;i<7;++i)if(mask&(1u<<i))s+=char('1'+i);
    return s;
}
inline void write(std::ostream& out,const std::string& id,const jr::Rows& original,
                  const jr::Rows& moved,RowSpan span,Revision revision) {
    std::vector<Event> events;
    measureAllWithEvents(moved,revision,span,[&](const Event& e){events.push_back(e);});
    std::sort(events.begin(),events.end(),[](const auto& a,const auto& b) {
        return std::tie(a.last,a.first,a.kind,a.from,a.to)<std::tie(b.last,b.first,b.kind,b.from,b.to);
    });
    for(const auto& e:events) {
        const bool anchor=e.kind==Kind::long_anchor,short_run=e.kind==Kind::short_handoff;
        const auto name=anchor?"long_anchor":short_run?"short_handoff":"chord_core";
        std::vector<size_t> hits;
        if(anchor)hits={e.first,e.inner_a,e.inner_b,e.last};
        else for(size_t i=e.first;i<=e.last;++i)hits.push_back(i);
        const auto time=[&](size_t i){return original.at(i).t-original.front().t;};
        out<<id<<'\t'<<name<<'\t'<<time(e.first)<<'\t'<<time(e.last)
           <<'\t'<<digits(e.from)<<'\t'<<digits(e.to)<<'\t'<<digits(e.common)<<'\t';
        for(size_t i=0;i<hits.size();++i)out<<(i?",":"")<<hits[i]+1;
        out<<'\t';
        for(size_t i=0;i<hits.size();++i)out<<(i?",":"")<<time(hits[i]);
        if(anchor)out<<'\t'<<e.lane_first<<'\t'<<e.lane_first+3<<'\t'<<e.chain_first<<'\t'<<e.chain_first+3<<'\t'<<e.chain_size;
        else out<<"\t\t\t\t\t";
        if(short_run)out<<'\t'<<e.from_end+1<<'\t'<<e.to_begin+1;
        else out<<"\t\t";
        out<<'\t'<<(e.first<span.first)<<'\n';
    }
}
}
