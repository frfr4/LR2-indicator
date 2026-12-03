// Preserve only scoring inputs and the keyboard clock's rounding residual.
// Do not export BMS text, sample identifiers, scene instructions or metadata.
#include "model44.hpp"
#include "effort.hpp"
#include <iostream>
using namespace chart_radar;

int main(int argc,char** argv) try {
    for(int i=1;i<argc;++i) {
        const std::filesystem::path file(argv[i]);
        const auto id=file.stem().string();
        RadarTempo tempo;
        const auto chart=decodeChart(file,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&tempo);
        double main=0.;
        const auto full=v37::timeline(chart,tempo,main);
        const auto keyboard=v53::independent::keyboard(chart,tempo);
        auto micros=[](double time) {return static_cast<int64_t>(std::nearbyint(time*1.e6));};
        size_t pos=0;
        int64_t origin=-1,last=0;
        std::cout<<id;
        for(const auto& f:full) {
            const unsigned k=f.keys&127u;
            if(!k && !f.scratch)continue;
            const auto now=micros(f.t);
            int64_t delta=0;
            if(k) {
                if(origin<0)origin=now;
                while(pos<keyboard.size() && !(keyboard[pos].keys&127u))++pos;
                if(pos==keyboard.size() || (keyboard[pos].keys&127u)!=k)
                    throw std::runtime_error("keyboard mask mismatch "+id);
                delta=micros(keyboard[pos++].t)-(now-origin);
            }
            if(std::abs(delta)>1 || f.scratch>1 || now<last)
                throw std::runtime_error("clock mismatch "+id);
            std::cout<<'\t'<<(now-last)<<' '<<(k|(f.scratch?128u:0u))<<' '<<delta;
            last=now;
        }
        while(pos<keyboard.size() && !(keyboard[pos].keys&127u))++pos;
        if(pos!=keyboard.size())throw std::runtime_error("incomplete keyboard "+id);
        std::cout<<'\n';
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
