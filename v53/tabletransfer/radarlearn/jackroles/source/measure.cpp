#include "../../jackruns/read.hpp"
#include "../roles.hpp"
#include "axis_r.hpp"
#include "tempo_q.hpp"
#include <iomanip>
#include <iostream>

namespace v = chart_radar::v53;
namespace jr = v::jackruns;
namespace role = v::jackroles;

double jack(const jr::Rows& rows) {
    if (rows.empty()) return 0.;
    std::array<std::vector<size_t>,7> lanes;
    for (size_t i=0;i<rows.size();++i)
        for (unsigned k=0;k<7;++k) if (rows[i].keys&(1u<<k)) lanes[k].push_back(i);
    std::vector<double> energy(rows.size());
    std::vector<unsigned> count(rows.size());
    for (unsigned k=0;k<7;++k) {
        const auto& pos=lanes[k];
        std::vector<jr::Gap> gaps;
        for (size_t j=1;j<pos.size();++j) {
            const auto& a=rows[pos[j-1]];
            const auto& b=rows[pos[j]];
            const double beats=b.beat+b.beatOffset[k]-a.beat-a.beatOffset[k];
            gaps.push_back({b.t-a.t,beats,std::max(0.,beats+b.stop-a.stop),unsigned(pos[j]-pos[j-1]-1)});
        }
        size_t chain=0;
        for (size_t j=0;j<pos.size();++j) {
            if (j && jr::hiatus(gaps,j-1)) chain=j;
            if (j<chain+3 || !role::supported(rows,pos,j-3,1u<<k,role::Revision::v1)) continue;
            const double hz=3./(rows[pos[j]].t-rows[pos[j-3]].t);
            energy[pos[j]]+=jr::f::fourth(hz);
            ++count[pos[j]];
        }
    }
    double result=0.;
    for (size_t i=0;i<rows.size();++i) if (count[i]) result+=energy[i]/count[i];
    return jr::f::root(result/rows.size());
}

const auto& pair_work() {
    static const auto table=[] {
        std::array<std::array<double,12>,128> out{};
        for (unsigned mask=1;mask<128;++mask) for (size_t c=0;c<12;++c) {
            const auto& hands=role::geometry().maps[c].hand[mask];
            const double l=jr::f::count(hands[0]),r=jr::f::count(hands[1]);
            out[mask][c]=.5*(l*(l-1.)+r*(r-1.)+l*r);
        }
        return out;
    }();
    return table;
}

double chord(const jr::Rows& rows) {
    if (rows.empty()) return 0.;
    std::array<double,12> energy{};
    const auto& table=pair_work();
    for (size_t i=1;i<rows.size();++i) {
        const auto& a=rows[i-1];const auto& b=rows[i];
        if (jr::f::count(b.keys)<2) continue;
        const double rate4=jr::f::fourth(1./(b.t-a.t));
        for (size_t c=0;c<12;++c) {
            const double pairs=table[b.keys][c]+table[a.keys&b.keys][c];
            energy[c]+=pairs*pairs*rate4;
        }
    }
    double result=0.;
    for (double w:energy) result+=jr::f::root(w/rows.size())/12.;
    return result;
}

struct Scale {
    double jack_price, chord_price;
    Scale() {
        std::array<jr::Rows,2> reference;
        for (unsigned i=0;i<120;++i) {
            reference[0].push_back({i/12.,i/6.,0.,1});
            reference[1].push_back({i/12.,i/6.,0.,3});
        }
        auto s=[&](int axis) {
            return v::tempo_q::measure(v::tempo_q::source(reference[axis]),240.)[axis];
        };
        jack_price=s(0)/jack(reference[0]);
        chord_price=s(1)/chord(reference[1]);
        if (!(jack_price>0.) || !(chord_price>0.)) throw std::runtime_error("invalid reference price, JACK numerator/denominator "+std::to_string(s(0))+"/"+std::to_string(jack(reference[0]))+", CHORD "+std::to_string(s(1))+"/"+std::to_string(chord(reference[1])));
    }
};

double point(unsigned axis,double raw) {return v::balance::scaled(axis,raw,0.,0.);}

int main(int argc,char** argv) try {
    Scale unit;
    std::cout<<std::setprecision(17);
    if (argc==2 && std::string(argv[1])=="--units") {
        std::cout<<unit.jack_price<<'\t'<<unit.chord_price<<'\n';return 0;
    }
    if (argc!=1) return 2;
    std::cout<<"md5\tshort_cost\tjack\tchord\tjack98\tjack102\n";
    for (std::string name;std::getline(std::cin,name);) {
        const std::filesystem::path p(name);
        const auto rows=jr::read(p);
        const double handoff=role::measureAll(rows,role::Revision::v1).mean().short_handoff;
        const auto real_speed=[&](double rate) {
            auto copy=rows;
            for (auto& r:copy) r.t/=rate;
            return point(3,unit.jack_price*jack(copy));
        };
        std::cout<<p.stem().string()<<'\t'<<5.25*handoff<<'\t'<<point(3,unit.jack_price*jack(rows))
                 <<'\t'<<point(4,unit.chord_price*chord(rows))<<'\t'<<real_speed(.98)<<'\t'<<real_speed(1.02)<<'\n';
    }
    return !std::cin.eof() || !std::cout.good();
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';return 1;
}
