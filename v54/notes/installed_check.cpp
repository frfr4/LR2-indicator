// Compile against the installed game source, not the diagnostic substitute.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace cr=chart_radar;
namespace v=cr::v53;

int main(int argc,char** argv)try {
    size_t count=0,changed=0;
    double largest=0.;
    for(int i=1;i<argc;++i) {
        cr::RadarTempo tempo;
        const auto chart=cr::decodeChart(std::filesystem::path(argv[i]),7,0,&tempo);
        const auto measured=cr::v44::measure(chart,tempo);
        if(!measured.notesDisplay.available)throw std::runtime_error("native measure omitted NOTES display input");
        auto uncorrected=measured;
        uncorrected.notesDisplay.available=false;
        const auto actual=cr::v44::scores(measured),old=cr::v44::scores(uncorrected);
        const auto lamp=cr::v44::chartLamps(measured,chart.judgeRank);
        const auto oldLamp=cr::v44::chartLamps(uncorrected,chart.judgeRank);
        if(lamp.easy!=oldLamp.easy || lamp.hard!=oldLamp.hard)
            throw std::runtime_error("display-only correction changed a lamp");
        for(size_t j=1;j<cr::detailOrder.size();++j)
            if(actual[cr::detailOrder[j]]!=old[cr::detailOrder[j]])
                throw std::runtime_error("display-only correction changed another axis");
        const auto keys=v::independent::keyboard(chart,tempo);
        const auto expected=cr::v54::notes::attribution::measure(keys,measured.actions[v::independent::Flow]);
        if(measured.notesDisplay.reading!=expected.reading ||
           measured.notesDisplay.peak!=expected.peak || measured.notesDisplay.work!=expected.work)
            throw std::runtime_error("native NOTES reading differs from the evaluated helper");
        const double source=v::returns_o::points(v::independent::Flow,expected.reading);
        const double points=std::round(100.*v::balance::scaled(0,source,
            expected.peak,expected.work))/100.;
        if(actual[cr::detailOrder[0]]!=points)
            throw std::runtime_error("native NOTES conversion differs from the evaluated helper");
        const double delta=actual[cr::detailOrder[0]]-old[cr::detailOrder[0]];
        largest=std::max(largest,std::abs(delta));
        changed+=delta!=0.;++count;
    }
    if(!count)throw std::runtime_error("at least one actual input is required");
    std::cout<<std::setprecision(17)<<"{\"charts\":"<<count<<",\"changed_notes\":"<<changed
        <<",\"largest_notes_absolute_change\":"<<largest
        <<",\"other_axes_max_change\":0,\"lamp_max_change\":0}\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
