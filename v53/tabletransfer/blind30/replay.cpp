#include "../../identifiability/events/events.hpp"
#include "../../axisroles/roles.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace c = cr::v53::chordstudy;
namespace r = cr::v53::axisroles;
namespace f = cr::v53::fingering;
using Scores = std::array<double,8>;

int main(int argc, char** argv) try {
    // Frozen result JSON values are supplied unchanged by replay.py.
    if (argc != 10) return 1;
    const c::Work chordPrices{std::stod(argv[1]),std::stod(argv[2])};
    const double moment=std::stod(argv[3]),power=std::stod(argv[4]);
    r::Prices rolePrices{};
    for (size_t i=0;i<rolePrices.size();++i)
        rolePrices[i]=std::stod(argv[5+i])/std::pow(10.,power);
    std::vector<c::Geometry> maps;
    for (const char* order : f::orders)
        for (bool controller : {false,true}) maps.emplace_back(f::Map(order,controller));
    std::cout<<std::setprecision(17);
    for (std::string file;std::getline(std::cin,file);) {
        const std::filesystem::path path(file);
        const std::string md=path.stem().string();
        const auto data=cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(md));
        const auto sections=cr::v44::measure(data.chart,data.tempo);
        const auto raw=cr::v44::scores(sections);
        Scores base{};
        for (size_t i=0;i<base.size();++i) base[i]=raw[cr::detailOrder[i]];
        const auto source=cr::v53::tempo_q::source(cr::v53::independent::keyboard(data.chart,data.tempo));
        std::vector<c::Event> rows;
        for (const auto& e : source) rows.push_back({e.t,e.keys});
        if (rows.empty()) throw std::runtime_error("empty keyboard timeline: "+md);
        c::Work grips{};
        r::Features roles{};
        for (const auto& map : maps) {
            const auto a=c::measure(rows,map,1.);
            const auto b=r::measure(rows,map,1.);
            for (size_t j=0;j<a.size();++j) grips[j]+=a[j]/maps.size();
            for (size_t j=0;j<b.size();++j) roles[j]+=std::pow(b[j],moment)/maps.size();
        }
        for (auto& x : roles) x=std::pow(x,1./moment);
        Scores chord=base,role=base;
        const auto unrounded=[&](size_t j) {
            const auto value=sections.actions[j][cr::v53::field::Gesture+2];
            const auto score=cr::v53::balance::scaled(j,value,0.,0.);
            if (std::round(100.*score)/100. != base[j])
                throw std::runtime_error("S rounding mismatch: "+md);
            return score;
        };
        const double rawJack=unrounded(3),rawChord=unrounded(4);
        chord[4]=c::points(rawChord,grips,chordPrices);
        const auto priced=r::price(rawJack,rawChord,roles,rolePrices,power);
        role[3]=priced[0]; role[4]=priced[1];
        std::cout<<md;
        for (const auto& scores : {base,chord,role})
            for (const double x : scores) std::cout<<'\t'<<x;
        std::cout<<'\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 3; }
