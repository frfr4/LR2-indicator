#include "../../../../identifiability/events/events.hpp"
#include "hands_s.hpp"
#include <iomanip>
#include <iostream>

namespace es = chart_radar::event_sidecar;
namespace finger = chart_radar::v53::fingering;
struct Segment { double time, position, speed; };

struct Scroll {
    std::vector<Segment> segments{{0., 0., 1.}};
    explicit Scroll(const es::Timeline& timeline) {
        double v = 1.;
        auto change = [&](double at, double next) {
            auto last = segments.back();
            if (at < last.time - 1.e-8) throw std::runtime_error("nonmonotone scroll segments");
            at = std::max(last.time, at);
            if (at == last.time) segments.back().speed = next;
            else segments.push_back({at, last.position + (at-last.time)*last.speed, next});
        };
        for (const auto& c : timeline.chart.changes) {
            if (c.stop > 0.) { change(c.time-c.stop, 0.); change(c.time,v); }
            else {v *= c.ratio * (c.reversal ? -1. : 1.); change(c.time,v);}
        }
    }
    size_t segment(double t) const {
        auto it = std::upper_bound(segments.begin(),segments.end(),t,
            [](double t,const Segment& s){return t<s.time;});
        return it == segments.begin() ? 0 : size_t(it-segments.begin()-1);
    }
    double average(double a,double b) const {
        const auto i=segment(a),j=segment(b);
        const auto &u=segments[i], &v=segments[j];
        if (i==j || (j==i+1 && b==v.time)) return u.speed;
        return ((v.position-u.position)+(b-v.time)*v.speed-(a-u.time)*u.speed)/(b-a);
    }
};

double grip(const es::Edge& last,const es::Edge& now,const finger::Map& map) {
    double total=0.;
    for (unsigned side=0;side<2;++side) {
        const auto bits=[&](unsigned mask){return map.hand[mask&127][side] | (side==0 && (mask&128) ? 16u:0u);};
        const unsigned prev=bits(last.heads), next=bits(now.heads);
        const unsigned hold=bits(now.heldBefore & now.heldAfter);
        const double exchange=std::min(finger::count(prev&~next),finger::count(next&~prev));
        const double cost=finger::count(next)+finger::count(next&prev)+exchange*(1.+finger::count(hold&~next));
        total+=cost*cost;
    }
    return std::sqrt(total);
}

int main() try {
    std::vector<finger::Map> maps;
    for (auto order:finger::orders) for (bool controller:{false,true}) maps.emplace_back(order,controller);
    std::cout<<std::setprecision(17)<<"md5\taligned_easy\taligned_hard\tmean_easy\tmean_hard\tchanges\tnonzero_rows\n";
    for (std::string in;std::getline(std::cin,in);) {
        const std::filesystem::path p(in);const auto md=p.stem().string();
        const auto d=es::read(p,es::catalogSeed(md));
        std::array<double,4> sum{};
        std::vector<es::Edge> edges;
        unsigned total=0,active=0;
        for (const auto& e:d.edges) if(e.heads) {edges.push_back(e);total+=finger::count(e.heads);}
        if (!d.chart.changes.empty() && edges.size()>2) {
            Scroll scroll(d);
            std::vector<double> velocity(edges.size()),work(edges.size()),nonzero;
            double mean=0.;
            for(size_t i=1;i<edges.size();++i){
                velocity[i]=scroll.average(edges[i-1].t,edges[i].t);
                if(velocity[i]!=0.)nonzero.push_back(std::abs(velocity[i]));
                for(auto& m:maps) work[i]+=grip(edges[i-1],edges[i],m)/maps.size();
                mean+=work[i]/(edges.size()-1);
            }
            if (!nonzero.empty()) {
                auto mid=nonzero.begin()+nonzero.size()/2;std::nth_element(nonzero.begin(),mid,nonzero.end());
                double unit=*mid;
                unsigned count=finger::count(edges[0].heads)+finger::count(edges[1].heads);
                for(size_t i=2;i<edges.size();++i){
                    count+=finger::count(edges[i].heads);
                    const double jump=std::abs(velocity[i]-velocity[i-1])/unit*2./(edges[i].t-edges[i-2].t);
                    if(jump>0.)++active;
                    const double progress=double(count)/total;
                    const std::array<double,4> moments{jump*work[i]*progress,jump*work[i],jump*mean*progress,jump*mean};
                    for(size_t k=0;k<sum.size();++k)sum[k]+=moments[k]*moments[k];
                }
                for(auto& v:sum)v=std::sqrt(v/(edges.size()-2));
            }
        }
        std::cout<<md;
        for(auto v:sum){if(!std::isfinite(v))throw std::runtime_error("nonfinite physical value");std::cout<<'\t'<<v;}
        std::cout<<'\t'<<d.chart.changes.size()<<'\t'<<active<<'\n';
    }
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 2;}
