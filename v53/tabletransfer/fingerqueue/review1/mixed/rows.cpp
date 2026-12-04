#include "../../../radarlearn/jackruns/read.hpp"
#include "../../../radarlearn/jackroles/roles.hpp"
// Reuse the old offline probe's exact projected-group rules without installing a second entry point.
#define main jackruns_alternation_entrypoint
#include "../../../radarlearn/jackruns/alternation/probe.cpp"
#undef main
#include <iomanip>
#include <iostream>

namespace jr=chart_radar::v53::jackruns;
namespace role=chart_radar::v53::jackroles;
namespace f=chart_radar::v53::fingering;
int main(int argc,char** argv)try {
    (void)argv;
    if(argc!=1)return 1;
    std::cout<<std::setprecision(17);
    for(std::string file;std::getline(std::cin,file);) {
        const std::filesystem::path p(file);
        const auto rows=jr::read(p);
        if(rows.empty())throw std::runtime_error("no key heads: "+p.stem().string());
        std::vector<Row> projected_rows;
        for(const auto& r:rows)projected_rows.push_back({r.t,r.keys});
        std::vector<Handoff> projected(rows.size());
        project(projected_rows,127,true,projected);
        for(unsigned a=0;a<7;++a)for(unsigned b=a+1;b<7;++b)
            project(projected_rows,(1u<<a)|(1u<<b),false,projected);
        std::vector<std::array<unsigned,3>> events(rows.size());
        std::vector<std::array<unsigned,12>> handed(rows.size());
        role::measureAllWithEvents(rows,role::Revision::v2,{},[&](const role::Event& e){
            auto& a=events[e.last];
            if(e.kind==role::Kind::short_handoff) {
                ++a[0];const auto& geo=role::geometry().exchange(e.from,e.to,e.common);
                for(unsigned c=0;c<12;++c)handed[e.last][c]+=geo[c]>1.;
            } else if(e.kind==role::Kind::chord_core)++a[1];
            else ++a[2];
        });
        std::cout<<"@ "<<p.stem().string()<<' '<<rows.size()<<'\n';
        for(size_t i=0;i<rows.size();++i) {
            const auto& r=rows[i];const auto& e=events[i];
            std::cout<<r.t<<' '<<r.beat<<' '<<r.keys<<' '<<e[0]<<' '<<e[1]<<' '<<e[2];
            for(auto n:handed[i])std::cout<<' '<<n;
            std::cout<<' '<<projected[i].hz<<' '<<projected[i].recurring;
            std::cout<<'\n';
        }
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
