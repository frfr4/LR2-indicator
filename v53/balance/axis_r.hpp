#pragma once
#include "load_r.hpp"
#include "axis_weights.hpp"
namespace chart_radar::v53::balance {
inline double scaled(size_t j,double value,double peak,double work) {
    const auto& b=coeff[j];
    const double main=value*(b[0]+b[1]*std::log1p(value/centre));
    if(j==3 || j==4)return main;
    const double rate=std::sqrt(value*units[j][0]*std::pow(peak,1.4));
    const double dose=units[j][1]*std::pow(work,.65);
    const double total=j==1?dose:std::sqrt(value*dose);
    return main+b[2]*rate+b[3]*total;
}
inline Scores convert(Scores source,const v44::Sections& m) {
    const auto& load=m.actionLoad;
    for(size_t j=0;j<8;++j) {
        const auto a=detailOrder[j];
        double score=source[a];
        if(j==3 || j==4)score=m.actions[j][field::Gesture+2];
        const double peak=j==7?m.human[a][6]:load.peak[j];
        const double work=j==7?m.human[a][7]:load.work[j];
        source[a]=std::round(100.*scaled(j,score,peak,work))/100.;
    }
    return source;
}
}
