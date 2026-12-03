#include "model44.hpp"
#include <iostream>
#include <stdexcept>
using namespace chart_radar::v53::transfer;
using Hit=chart_radar::v53::fingers::RowHit;

int main() {
    std::vector<Hit> rows;
    for(int i=0;i<80;++i)rows.push_back({i*.030,1u<<(i%7)});
    if(gestures(rows,true).size()!=rows.size())
        throw std::runtime_error("a fast regular stream was grouped");
    rows.clear();
    for(int i=0;i<60;++i)rows.push_back({i*.0075,1u<<(i%7)});
    if(gestures(rows,true).size()!=rows.size())
        throw std::runtime_error("one continuous roll gave false evidence");
    rows.clear();
    for(int i=0;i<24;++i) {
        rows.push_back({i*.16,1});
        rows.push_back({i*.16+.006,2});
    }
    const auto grouped=gestures(rows,true);
    if(grouped.size()>=rows.size() || gestures(rows,false).size()!=rows.size())
        throw std::runtime_error("repeated flams not recognized");
    unsigned heads=0;
    for(const auto& h:grouped)heads+=chart_radar::v53::countKeys(h.keys);
    if(heads!=rows.size())throw std::runtime_error("a repeated key was lost");
    rows.push_back({4.000,1});
    rows.push_back({4.030,2});
    rows.push_back({4.060,4});
    rows.push_back({4.080,4});
    rows.push_back({60.,1});
    rows.push_back({60.030,2});
    const auto all=gestures(rows,true);
    const size_t i=grouped.size();
    if(all.size()!=i+5 || all[i].keys!=3 || all[i+1].keys!=4 ||
       all[i+2].keys!=4 || all[i+3].keys!=1 || all[i+4].keys!=2)
        throw std::runtime_error("first onset, repeated lane or recovery");
    for(size_t n=0;n<i;++n)if(all[n].keys!=grouped[n].keys || all[n].t!=grouped[n].t)
        throw std::runtime_error("appending notes changed a completed gesture");
    std::cout<<"clock grouping, lane conservation and recovery passed\n";
}
