#include "absorbing.hpp"
#include <iomanip>
#include <iostream>
#include <numeric>

using namespace gaugefit_absorbing;
void check(bool value,const char* why){if(!value)throw std::runtime_error(why);}
int grade(const cr::gauge47::Threshold& t,double c) {
    return c<t.contact?0:c<t.good?1:c<t.great?2:3;
}
template<class T> void array(const T& x) {
    std::cout<<'[';bool first=true;
    for(const auto& v:x){if(!first)std::cout<<',';first=false;std::cout<<v;}
    std::cout<<']';
}
int main()try {
    const auto q16=shocks(16),q32=shocks(32),q64=shocks(64);
    for(unsigned s=0;s<16;++s)check(q16[s].contact==q64[s].contact&&q16[s].jitter==q64[s].jitter,"nested nodes");
    const std::vector<Head> one{{1.,37,73}};
    std::array<unsigned,4> badIntervals{};
    for(int rank=0;rank<4;++rank)for(unsigned s=0;s<64;++s) {
        const auto t=thresholds(one,q64,s,false,rank)[0];
        badIntervals[rank]+=t.good>t.contact;
    }
    for(unsigned count:badIntervals)check(count>0,"BAD has no support");
    std::vector<Head> blocks;
    for(unsigned i=0;i<512;++i)blocks.push_back({1.,mix(i+1),mix(i*0x85ebca6bu+0xa511e9b3u)});
    const auto rotated=contexts(blocks,q16);
    unsigned rare=0,total=0;double fixedMaximum=0.,rotatedMaximum=0.;
    for(const auto& x:q16)fixedMaximum=std::max(fixedMaximum,x.contact);
    for(const auto& entry:rotated)for(const auto& x:entry.second) {
        rare+=x.contact>1.5;++total;rotatedMaximum=std::max(rotatedMaximum,x.contact);
    }
    const double rareFraction=double(rare)/total;
    check(rareFraction>0.&&rareFraction<1./16.,"whole-course tail still quantized to 1/16");
    check(rotatedMaximum>fixedMaximum,"rotation did not extend the shared finite tail");
    unsigned oldBad23=0;
    for(unsigned s=1;s<=256;++s) {
        const double b=-std::log(radical(s,2)),r=-std::log(radical(s,3)),k=-std::log(radical(s,5));
        const double contact=.11+.13*b+.13*r+.18*k,jitter=7.+11.*b+9.*r+11.*k;
        for(double window:{100.,120.})oldBad23+=std::max(contact,jitter/window)>contact;
    }
    check(oldBad23==0,"old BAD algebra");
    std::vector<Row> rows;
    double time=0.;
    for(unsigned i=0;i<160;++i) {
        const unsigned mask=i%5==0?21u:i%3==0?10u:1u<<(i%7);
        rows.push_back({time,mask,unsigned(i%17==0)});time+=i%11<3?.03125:.0625;
    }
    const auto loads=ending_study::measure(rows,hand::Map(hand::orders[0],false),false);
    const auto events=heads(rows,loads);
    unsigned marginalChecks=0,prefixChecks=0;
    for(int rank=0;rank<4;++rank)for(double c:{5.,15.,40.,80.}) {
        std::vector<std::array<unsigned,4>> a(events.size()),b(events.size());
        for(unsigned s=0;s<64;++s) {
            const auto ind=thresholds(events,q64,s,false,rank),cor=thresholds(events,q64,s,true,rank);
            for(std::size_t i=0;i<events.size();++i){++a[i][grade(ind[i],c)];++b[i][grade(cor[i],c)];}
        }
        check(a==b,"finite-sample per-head marginals differ");marginalChecks+=events.size();
    }
    for(bool mode:{false,true})for(unsigned s=0;s<16;++s) {
        const auto a=thresholds(events,q16,s,mode,2),b=thresholds(events,q32,s,mode,2),c=thresholds(events,q64,s,mode,2);
        for(std::size_t i=0;i<a.size();++i) {
            check(a[i].contact==b[i].contact&&b[i].contact==c[i].contact&&a[i].good==c[i].good&&a[i].great==c[i].great,"path prefix changed");
            ++prefixChecks;
        }
    }
    const cr::gauge47::Rule rule{.25,10.};
    cr::gauge47::Health dead;dead.hard=1.95;dead.success(1000,rule);dead.hit(cr::gauge47::Great,rule);
    check(dead.hard==1.95,"dead HARD revived");
    cr::gauge47::Health low,high;low.hard=31.99;high.hard=32.;low.hit(cr::gauge47::Miss,rule);high.hit(cr::gauge47::Miss,rule);
    check(std::abs(low.hard-25.99)<1e-12&&high.hard==22.,"low-life mitigation");
    cr::gauge47::Health chord;chord.hard=32.1;chord.hit(cr::gauge47::Miss,rule);chord.hit(cr::gauge47::Miss,rule);
    check(std::abs(chord.hard-16.1)<1e-12,"simultaneous heads not processed separately");
    double scaleError=0.;
    const double gain=1.2*cr::defaultGaugeTotal(events.size())/events.size();
    for(bool mode:{false,true})for(unsigned s=0;s<16;++s) {
        const auto original=thresholds(events,q16,s,mode,2);
        const auto c=requirement(original,gain,Options{});
        const auto margin=outcome(original,c[0],{gain,10.});check(margin[0]>=0.,"E requirement did not pass");
        check(outcome(original,c[1],{gain,10.})[1]>=0.,"H requirement did not pass");
        for(double scale:{2.,4.}) {
            auto changed=original;
            for(auto& x:changed){x.contact*=scale;x.good*=scale;x.great*=scale;}
            const auto cc=requirement(changed,gain,Options{});
            for(unsigned g=0;g<2;++g)scaleError=std::max(scaleError,std::abs(cc[g]-scale*c[g]));
        }
    }
    check(scaleError<1.e-9,"absolute-demand homogeneity");
    const auto raw=measure(rows,2,Options{});
    const auto ind=transform(raw,0),cluster=transform(raw,1);
    std::cout<<std::setprecision(17)<<"{\"schema\":\"gaugefit-absorbing-controls-1\",\"passed\":true,\"actual_fits\":0,\"old_rank23_bad_intervals\":"<<oldBad23
             <<",\"new_bad_intervals_per_rank\":";array(badIntervals);
    std::cout<<",\"per_head_marginal_checks\":"<<marginalChecks<<",\"nested_path_checks\":"<<prefixChecks
             <<",\"load_scale_max_absolute_error\":"<<scaleError<<",\"death_absorbing\":true,\"low_life_per_note\":true,\"synthetic_raw\":";array(raw);
    std::cout<<",\"synthetic_independent_easy\":";array(ind[0]);
    std::cout<<",\"synthetic_independent_hard\":";array(ind[1]);
    std::cout<<",\"synthetic_cluster_easy\":";array(cluster[0]);
    std::cout<<",\"synthetic_cluster_hard\":";array(cluster[1]);
    std::cout<<",\"rotation_synthetic_blocks\":512,\"rotation_synthetic_node_count\":"<<total
             <<",\"rotation_rare_miss_fraction\":"<<rareFraction
             <<",\"global_fixed_max_contact\":"<<fixedMaximum
             <<",\"rotated_max_contact\":"<<rotatedMaximum<<"}\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
