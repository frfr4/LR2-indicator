#include "../../../identifiability/events/events.hpp"
#include "motion.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace m=cr::v53::multiaxis;
using Rows=std::vector<m::Row>;

Rows decode(const std::filesystem::path& path) {
    cr::RadarTempo tempo;
    const auto chart=cr::decodeChart(path,7,cr::event_sidecar::catalogSeed(path.stem().string()),&tempo);
    const auto keys=cr::v53::tempo_q::source(cr::v53::independent::keyboard(chart,tempo));
    Rows result;
    for (const auto& row:keys) {
        if (!result.empty() && row.t==result.back().t) result.back().keys|=row.keys;
        else result.push_back({row.t,row.keys});
    }
    if (result.empty()) throw std::runtime_error("empty chart");
    return result;
}
void emit(const m::Work& values) {
    for (double x:values) std::cout<<'\t'<<x;
}
// A real excerpt supplies the actual gaps. Pitches or grouping are deliberately
// changed for a single physical comparison, never as a whole-chart label.
Rows counter(const Rows& clock,unsigned axis,bool positive,unsigned rotation) {
    Rows out=clock;
    constexpr unsigned pivot[]={3,5,9},plain[]={17,34,68},singles[]={1,2,4};
    for(size_t i=0;i<out.size();++i) {
        const size_t cycle=positive?i%3:(i/4)%3;
        switch(axis) {
        case 0: out[i].keys=plain[cycle];break;
        case 1: out[i].keys=pivot[cycle];break;
        case 2:
            out[i].keys=singles[i%3];
            // Keep every pair's endpoints, total length and lane sequence.
            if (i%2==1 && i+1<out.size())
                out[i].t=clock[i-1].t+(positive?.12:.5)*(clock[i+1].t-clock[i-1].t);
            break;
        case 3: out[i].keys=singles[(positive?(i/4):i)%3];break;
        case 4: out[i].keys=positive?plain[i%3]:singles[i%3];break;
        }
        unsigned k=out[i].keys;
        out[i].keys=((k<<rotation)|(k>>(7-rotation)))&127;
    }
    return out;
}
int main(int argc,char** argv) try {
    if (argc!=2) return 1;
    const std::string mode(argv[1]);
    if (mode!="features" && mode!="pairs" && mode!="speeds") return 1;
    std::cout<<std::setprecision(17);
    for (std::string file;std::getline(std::cin,file);) {
        const std::filesystem::path path(file);
        const std::string id=path.stem().string();
        const auto rows=decode(path);
        if (mode=="features") {
            std::cout<<id;emit(m::measure(rows));std::cout<<'\n';
        } else if (mode=="pairs") {
            if(rows.size()<36) continue;
            const auto h=cr::event_sidecar::catalogSeed(id);
            const size_t start=h%(rows.size()-36+1);
            Rows cut(rows.begin()+start,rows.begin()+start+36);
            for (auto& r:cut) r.t-=rows[start].t;
            std::cout<<id;
            for (unsigned a=0;a<5;++a) for (bool yes:{true,false}) {
                auto w=m::measure(counter(cut,a,yes,h%7));
                for(size_t j=0;j<3;++j) std::cout<<'\t'<<w[3*a+j];
            }
            std::cout<<'\n';
        } else {
            std::cout<<id;
            for(double speed:{.98,1.,1.02}) {
                auto moved=rows;
                for(auto& r:moved) r.t/=speed;
                const auto w=m::play(moved,cr::v53::fingering::Map("1234567",false));
                for(size_t j=9;j<12;++j) std::cout<<'\t'<<w[j];
            }
            std::cout<<'\n';
        }
    }
    return std::cin.eof() && std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 3; }
