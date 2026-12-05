// Synthetic checks for judgment support and discontinuous HARD survival.
#include "model44.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace g=chart_radar::gauge47;

double hard(const std::vector<g::Threshold>& hits,double capacity) {
    const g::Rule rule{3.,10.};
    return g::outcomes(hits,capacity,rule,rule,0)[1]+2.;
}

double lastFailureRequirement(const std::vector<g::Threshold>& hits) {
    std::vector<double> breakpoints{0.};
    for(const auto& x:hits)for(double t:{x.contact,x.good,x.great})breakpoints.push_back(t);
    std::sort(breakpoints.begin(),breakpoints.end());
    breakpoints.erase(std::unique(breakpoints.begin(),breakpoints.end()),breakpoints.end());
    double answer=0.;
    for(size_t i=0;i+1<breakpoints.size();++i)
        if(hard(hits,breakpoints[i])<2.)answer=breakpoints[i+1];
    if(hard(hits,breakpoints.back())<2.)throw std::runtime_error("perfect path failed");
    return answer;
}

double naiveBinary(const std::vector<g::Threshold>& hits) {
    double low=0.,high=10.;
    for(int k=0;k<30;++k){double mid=(low+high)*.5;(hard(hits,mid)<2.?low:high)=mid;}
    return high;
}

double ladder(const std::vector<g::Threshold>& hits,double ratio) {
    double result=0.,perfect=0.,lowest=1.e100;bool pending=false;
    for(const auto& h:hits){perfect=std::max(perfect,h.great);lowest=std::min(lowest,h.contact);}
    for(double trial=lowest*.5;;trial*=ratio) {
        const double cap=std::min(trial,perfect);
        if(hard(hits,cap)<2.)pending=true;
        else if(pending){result=cap;pending=false;}
        if(cap==perfect)break;
    }
    return result;
}

int main()try {
    g::Timeline timeline;
    for(int i=0;i<2048;++i)timeline.heads.push_back({i*.013,1.+double(i%7),i%8,i/3});
    constexpr double great[]={24,30,40,60},good[]={40,60,100,120};
    std::array<unsigned,4> badIntervals{};
    for(int rank=0;rank<4;++rank)for(int phase=0;phase<3;++phase) {
        const auto thresholds=g::thresholds(timeline,phase,great[rank],good[rank]);
        for(const auto& x:thresholds)badIntervals[rank]+=x.good>x.contact;
    }
    if(badIntervals!=std::array<unsigned,4>{6144,6144,0,0})
        throw std::runtime_error("unexpected legacy judgment support");

    std::vector<g::Threshold> hits(7,g::Threshold{10.,10.,10.});
    hits.insert(hits.end(),19,g::Threshold{.1,.1,.1});
    hits.push_back({1.005,.5,.25});
    hits.push_back({1.006,1.006,1.006});
    hits.push_back({.1,.1,.1});
    hits.insert(hits.end(),4,g::Threshold{1.006,1.006,1.006});
    const auto lower=hard(hits,1.),higher=hard(hits,1.005),restored=hard(hits,1.006);
    if(!(lower>=2.&&higher<2.&&restored>=2.))throw std::runtime_error("missing HARD pass/fail reentry");
    const auto exact=lastFailureRequirement(hits),binary=naiveBinary(hits),coarse=ladder(hits,1.05);
    if(exact!=1.006||!(binary<1.005&&coarse<1.005))throw std::runtime_error("search counterexample");
    g::Health first,second;first.hard=second.hard=31.9;
    const g::Rule rule{3.,10.};
    first.hit(g::Great,rule);first.hit(g::Miss,rule);
    second.hit(g::Miss,rule);second.hit(g::Great,rule);
    if(std::abs(second.hard-first.hard-4.)>1.e-12)throw std::runtime_error("same-row order counterexample");
    std::cout<<std::setprecision(17)
      <<"{\"legacy_threshold_cases_per_rank\":6144,\"legacy_bad_intervals_by_rank\":["
      <<badIntervals[0]<<','<<badIntervals[1]<<','<<badIntervals[2]<<','<<badIntervals[3]<<"],"
      <<"\"synthetic_heads\":"<<hits.size()<<",\"hard_hp_at_capacity_1\":"<<lower
      <<",\"hard_hp_at_capacity_1_005\":"<<higher<<",\"hard_hp_at_capacity_1_006\":"<<restored
      <<",\"exact_last_failure_requirement\":"<<exact<<",\"naive_binary_requirement\":"<<binary
      <<",\"ratio_1_05_ladder_requirement\":"<<coarse
      <<",\"same_row_great_then_miss_hp\":"<<first.hard
      <<",\"same_row_miss_then_great_hp\":"<<second.hard
      <<",\"counterexamples_verified\":true,\"new_model_fits\":0}\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
