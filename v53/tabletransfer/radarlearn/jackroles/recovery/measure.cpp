#include "../../jackruns/read.hpp"
#include "../roles.hpp"
#include <iomanip>
#include <iostream>

namespace roles=chart_radar::v53::jackroles;
namespace jr=chart_radar::v53::jackruns;
namespace f=chart_radar::v53::fingering;
constexpr std::array<double,3> tau{.075,.18,.45};
using Basis=std::array<double,3>;
using LaneState=std::array<std::array<Basis,7>,2>;
using Energy=std::array<std::array<std::array<Basis,12>,3>,2>;
using Features=std::array<std::array<Basis,3>,2>;

Features recoveryFeatures(const jr::Rows& rows) {
    // states[i] is immediately before the key heads at row i.
    std::vector<LaneState> states(rows.size());
    LaneState state{};
    for(size_t i=0;i<rows.size();++i) {
        const auto dt=i?rows[i].t-rows[i-1].t:0.;
        for(unsigned j=0;j<3;++j) {
            const double decay=std::exp(-dt/tau[j]);
            for(unsigned k=0;k<7;++k) {
                const bool hit=rows[i].keys&(1u<<k);
                for(unsigned m=0;m<2;++m) {
                    const double before=state[m][k][j]*decay;
                    states[i][m][k][j]=before;
                    state[m][k][j]=!hit?before:m?before+1.:1.;
                }
            }
        }
    }
    Energy energy{};
    const auto all=roles::measureAllWithEvents(rows,roles::Revision::v2,{},[&](const roles::Event& e) {
        const unsigned role=e.kind==roles::Kind::short_handoff?0:e.kind==roles::Kind::chord_core?1:2;
        const unsigned mask=role==0?e.from|e.to:e.common;
        const double count=f::count(mask);
        const double steps=role==0?double(e.last-e.first):role==1?1.:3.;
        const double hz=steps/(rows[e.last].t-rows[e.first].t);
        const auto* geometry=role==0?&roles::geometry().exchange(e.from,e.to,e.common):
                             role==1?&roles::geometry().core[e.common]:nullptr;
        for(unsigned m=0;m<2;++m)for(unsigned j=0;j<3;++j) {
            double memory=0.;
            for(unsigned k=0;k<7;++k)if(mask&(1u<<k))memory+=states[e.last][m][k][j];
            const double term=f::fourth(hz*memory/count);
            for(unsigned c=0;c<12;++c)energy[m][role][c][j]+=term*(geometry?(*geometry)[c]:1.);
        }
    });
    Features out{};
    if(all.key_heads)for(unsigned m=0;m<2;++m)for(unsigned role=0;role<3;++role)for(unsigned j=0;j<3;++j)
        for(unsigned c=0;c<12;++c)out[m][role][j]+=f::root(energy[m][role][c][j]/all.key_heads)/12.;
    return out;
}
void emit(const std::string& id,const jr::Rows& rows,double rate) {
    auto moved=rows;
    for(auto& r:moved)r.t/=rate;
    const auto result=recoveryFeatures(moved);
    std::cout<<id<<'\t'<<rate;
    for(const auto& family:result)for(const auto& role:family)for(double x:role)std::cout<<'\t'<<x;
    std::cout<<'\n';
}
int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17)<<"md5\trate";
    for(auto family:{"recent","memory"})for(auto role:{"short","chord","anchor"})for(auto ms:{75,180,450})
        std::cout<<'\t'<<family<<'_'<<role<<'_'<<ms;
    std::cout<<'\n';
    if(argc==2&&std::string(argv[1])=="--rows") {
        jr::Rows rows;jr::Row row;
        for(std::string line;std::getline(std::cin,line);) {
            std::istringstream fields(line);std::string extra;
            if(!(fields>>row.t>>row.beat>>row.stop>>row.keys)||(fields>>extra))throw std::runtime_error("invalid synthetic row");
            rows.push_back(row);
        }
        for(double rate:{.98,1.,1.02})emit("rows",rows,rate);
    } else if(argc==1) {
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);const auto rows=jr::read(p);
            for(double rate:{.98,1.,1.02})emit(p.stem().string(),rows,rate);
        }
    } else return 1;
    return std::cout.good()?0:2;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 3;}
