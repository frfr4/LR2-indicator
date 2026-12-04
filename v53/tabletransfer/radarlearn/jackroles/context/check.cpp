#include "../../jackruns/read.hpp"
#include "../roles.hpp"
#include <iomanip>
#include <iostream>

namespace jr=chart_radar::v53::jackruns;
namespace role=chart_radar::v53::jackroles;
using Counts=std::array<unsigned,3>;
using Costs=std::array<double,3>;

void require(bool pass,const char* message) {if(!pass)throw std::runtime_error(message);}
jr::Rows notes(std::initializer_list<unsigned> keys) {
    jr::Rows rows;
    for(unsigned mask:keys) {
        const auto n=double(rows.size());
        rows.push_back({12.+.25*n,.5*n,0.,mask});
    }
    return rows;
}
Counts events(const role::Summary& s) {return {s.short_events,s.chord_events,s.anchor_events};}
Costs costs(const role::Summary& s) {return {s.short_handoff,s.chord_core,s.long_anchor};}
void transitions(role::Revision revision) {
    auto inspect=[&](const jr::Rows& rows,role::RowSpan span,Counts full,Counts clipped) {
        const auto result=role::measureAll(rows,revision,span);
        const jr::Rows crop(rows.begin()+span.first,rows.begin()+span.end);
        require(events(result.mean())==full,"context event mismatch");
        require(events(role::measureAll(crop,revision).mean())==clipped,"crop event mismatch");
    };
    inspect(notes({1,1,1,1,2,2}),{2,6},{0,0,1},{1,0,0});
    inspect(notes({1,1,2,2,2,2}),{0,4},{0,0,0},{1,0,0});
    inspect(notes({1,1,2,2}),{3,4},{1,0,0},{0,0,0});
    inspect(notes({3,3,3,3}),{1,2},{0,1,0},{0,0,0});
    inspect(notes({1,1,1,1}),{3,4},{0,0,1},{0,0,0});
    const auto sample=notes({3,3,3,3});
    const auto one=role::elapsedSpan(sample,.25,.5);
    require(one.first==1&&one.end==2,"half-open exact boundary");
    for(const auto interval:{role::elapsedSpan(sample,.01,.1),role::elapsedSpan(sample,8.,10.)}) {
        const auto empty=role::measureAll(sample,revision,interval);
        require(empty.key_heads==0&&events(empty.mean())==Counts{}&&costs(empty.mean())==Costs{},
                "empty interval must have no events and no cost");
    }
    require(role::measureAll({},revision,role::elapsedSpan({},0.,1.)).key_heads==0,"empty chart");
}
double partition(const jr::Rows& original,role::Revision revision,double speed) {
    const double width=original.empty()?1.:(original.back().t-original.front().t+1.)/11.;
    auto rows=original;
    for(auto& r:rows)r.t/=speed;
    const auto all=role::measureAll(rows,revision);
    unsigned total_heads=0;
    Counts total_events{};
    std::array<Costs,12> masses{};
    for(unsigned p=0;p<11;++p) {
        const auto span=role::elapsedSpan(original,p*width,(p+1)*width);
        const auto part=role::measureAll(rows,revision,span);
        total_heads+=part.key_heads;
        const auto counts=events(part.mean());
        for(size_t k=0;k<3;++k)total_events[k]+=counts[k];
        for(unsigned c=0;c<12;++c) {
            const auto x=costs(part.layouts[c]);
            for(size_t k=0;k<3;++k)masses[c][k]+=part.key_heads*jr::f::fourth(x[k]);
        }
    }
    require(total_heads==all.key_heads,"incomplete partition heads");
    require(total_events==events(all.mean()),"incomplete partition events");
    double largest=0.;
    for(unsigned c=0;c<12;++c) {
        const auto x=costs(all.layouts[c]);
        for(size_t k=0;k<3;++k) {
            const double target=all.key_heads*jr::f::fourth(x[k]);
            largest=std::max(largest,std::abs(masses[c][k]-target)/std::max(1.,target));
        }
    }
    require(largest<1.e-10,"condition-specific fourth power integration mismatch");
    return largest;
}
int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);
    for(auto version:{role::Revision::v1,role::Revision::v2})transitions(version);
    std::cout<<"md5\trevision\tspeed\theads\tmax_energy_rel_error\n";
    for(int i=1;i<argc;++i) {
        const std::filesystem::path file(argv[i]);
        const auto rows=jr::read(file);
        const auto heads=role::measureAll(rows).key_heads;
        for(auto version:{role::Revision::v1,role::Revision::v2})for(double speed:{.98,1.,1.02}) {
            const auto err=partition(rows,version,speed);
            std::cout<<file.stem().string()<<'\t'<<(version==role::Revision::v1?"v1":"v2")<<'\t'<<speed
                     <<'\t'<<heads<<'\t'<<err<<'\n';
        }
    }
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
