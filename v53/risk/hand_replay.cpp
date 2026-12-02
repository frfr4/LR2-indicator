// Reuse the native 7-key decoder, judgments and gauge rules. All times are seconds.
#include "model44.hpp"
#include <array>
#include <iomanip>
#include <iostream>
#include <numeric>
using namespace chart_radar;
namespace risk {
using namespace gauge47;
struct Layout { int center, scratch; bool platter; };
int hand(int lane,const Layout& l) {
    if(lane==7)return l.scratch;
    return lane<3?0:lane==3?l.center:1;
}
struct Motor { Timeline t; std::vector<int> hands; size_t left=0,right=0; int side=0; double peak=0; };

Motor measure(const DecodedChart& chart,const Timeline& base,Layout l) {
    Motor m; m.t=base;
    std::array<double,8> last,end;
    last.fill(-1.e10);end.fill(-1.e10);
    std::array<double,2> quick{},longer{};
    std::array<unsigned,2> previous{};
    double prevTime=0.;size_t note=0;
    const double origin=chart.notes.front().start;
    for(size_t i=0;i<base.heads.size();) {
        size_t j=i+1;const double t=base.heads[i].time;
        while(j<base.heads.size()&&base.heads[j].row==base.heads[i].row)++j;
        std::array<int,2> n{},held{};
        std::array<unsigned,2> mask{};
        for(size_t k=i;k<j;++k) {
            int lane=base.heads[k].lane,h=hand(lane,l);
            ++n[h];mask[h]|=1u<<lane;
        }
        for(int lane=0;lane<8;++lane)if(end[lane]>t+1.e-7)
            ++held[hand(lane,l)];
        const unsigned edge=l.scratch==0 ? 3u : 96u;
        bool scratchNow=(mask[l.scratch]&128u)!=0;
        bool edgeNow=(mask[l.scratch]&edge)!=0;
        double lastEdge=std::max(last[l.scratch==0?0:5],last[l.scratch==0?1:6]);
        double transition=scratchNow?std::exp(-std::max(0.,t-lastEdge)/.18):0.;
        if(edgeNow)transition=std::max(transition,std::exp(-std::max(0.,t-last[7])/.18));
        if(edgeNow&&scratchNow)transition=1.;
        for(int h=0;h<2;++h) {
            quick[h]*=std::exp(-(t-prevTime)/.32);
            longer[h]*=std::exp(-(t-prevTime)/3.);
            quick[h]+=n[h];longer[h]+=n[h];
        }
        for(size_t k=i;k<j;++k) {
            const int lane=base.heads[k].lane,h=hand(lane,l);
            const double reuse=t-last[lane];
            // Use a measured LN release when available. Ordinary BMS taps have no release timestamp.
            const bool followsHold=end[lane]>last[lane]+1.e-6 && end[lane]<=t+1.e-7;
            const double freeTime=followsHold?std::min(reuse,t-end[lane]):reuse;
            const double finger=1./std::max(.035,freeTime);
            const double rate=(quick[h]-.5*n[h])/.32;
            const double whole=(quick[0]+quick[1]-.5*(n[0]+n[1]))/.32;
            const double sustained=longer[h]/3.;
            const bool anchors=(mask[h]&previous[h]) && mask[h]!=previous[h] && n[h]>=2;
            double change=anchors ? .35*v47::motorPop(mask[h]^previous[h]) : 0.;
            double wrist=l.platter&&h==l.scratch ? transition*(2.+.25*rate) : 0.;
            const double movement=.72*rate+.22*whole+.27*sustained+change+.65*held[h]+wrist;
            m.t.heads[k].demand=std::max(1.,std::hypot(movement,2.4*finger));
            m.hands.push_back(h);
        }
        for(size_t k=i;k<j;++k)last[base.heads[k].lane]=t;
        while(note<chart.notes.size()&&chart.notes[note].start<=origin+t+.0000005) {
            const auto& v=chart.notes[note++];if(v.lane>=0&&v.lane<8&&v.end>v.start)
                end[v.lane]=std::max(end[v.lane],v.end-origin);
        }
        for(int h=0;h<2;++h)if(mask[h])previous[h]=mask[h];
        prevTime=t;i=j;
    }
    std::array<double,2> sum{};size_t right=0;
    for(size_t left=0;left<m.t.heads.size();++left) {
        while(right<m.t.heads.size()&&m.t.heads[right].time<m.t.heads[left].time+4.-1.e-7) {
            sum[m.hands[right]]+=m.t.heads[right].demand;++right;
        }
        for(int h=0;h<2;++h)if(sum[h]>m.peak) {
            m.peak=sum[h];m.left=left;m.right=right;m.side=h;
        }
        sum[m.hands[left]]-=m.t.heads[left].demand;
    }
    return m;
}

struct Burst {double easy,hard;};
Burst replay(int n,std::vector<size_t> errors,const Rule& rule) {
    std::sort(errors.begin(),errors.end());Health health;size_t next=0;double minHard=100.;
    for(size_t err:errors) {
        health.success(int(err-next),rule);health.hit(Miss,rule);
        minHard=std::min(minHard,health.hard);next=err+1;
    }
    health.success(n-int(next),rule);
    return {health.easy,minHard};
}
void run(const std::string& id,const DecodedChart& chart,const Timeline& base,Layout l) {
    const auto m=measure(chart,base,l);
    const int n=int(base.heads.size()),fallback=int(defaultGaugeTotal(n));
    const int total=chart.total>=1?int(chart.total):fallback;
    const Rule actual=rule(n,total),nominal=rule(n,fallback);
    int rank=chart.judgeRank>=0&&chart.judgeRank<=3?chart.judgeRank:2;
    constexpr double gw[]={24,30,40,60},ow[]={40,60,100,120};
    std::array<Six,3> draws;
    for(int phase=0;phase<3;++phase)draws[phase]=required(thresholds(m.t,phase,gw[rank],ow[rank]),actual,nominal,base.tailHead);
    Six caps{};
    for(int j=0;j<6;++j) {std::array<double,3> v{draws[0][j],draws[1][j],draws[2][j]};std::sort(v.begin(),v.end());caps[j]=v[1];}
    std::vector<size_t> missed;
    for(size_t i=m.left;i<m.right;++i)if(m.hands[i]==m.side)missed.push_back(i);
    std::stable_sort(missed.begin(),missed.end(),[&](size_t a,size_t b){return m.t.heads[a].demand>m.t.heads[b].demand;});
    missed.resize(std::min<size_t>(8,missed.size()));
    const auto local=replay(n,missed,actual),standard=replay(n,missed,nominal);
    std::vector<size_t> late(missed.size()),early(missed.size());
    std::iota(late.begin(),late.end(),n-int(late.size()));std::iota(early.begin(),early.end(),0);
    auto head=replay(n,early,actual),tail=replay(n,late,actual);
    std::cout<<id<<'\t'<<l.center<<'\t'<<l.scratch<<'\t'<<(l.platter?"platter":"keyboard")
        <<'\t'<<n<<'\t'<<total<<'\t'<<fallback<<'\t'<<m.peak/4.<<'\t'<<m.t.heads[m.left].time<<'\t'<<m.side
        <<'\t'<<missed.size()<<'\t'<<local.easy<<'\t'<<local.hard<<'\t'<<standard.easy<<'\t'<<standard.hard
        <<'\t'<<head.easy<<'\t'<<tail.easy<<'\t'<<tail.hard;
    for(double v:caps)std::cout<<'\t'<<v;
    std::cout<<'\n';
}
}
int main(int argc,char** argv) try {
    if(argc<2)return 1;
    std::cout<<std::fixed<<std::setprecision(6)
      <<"md5\tcenter_hand\tscratch_hand\tdevice\theads\ttotal\tdefault_total\tpeak_hand_work\tpeak_start_s\tpeak_hand\tmisses\tlocal_easy_end\tlocal_hard_min\tdefault_local_easy_end\tdefault_local_hard_min\tearly_easy_end\tlate_easy_end\tlate_hard_min\teasy_capacity\thard_capacity\tdefault_easy_capacity\tdefault_hard_capacity\tperfect_tail_easy_capacity\tperfect_tail_hard_capacity\n";
    for(int i=1;i<argc;++i) {
        const std::filesystem::path p(argv[i]);const std::string id=p.stem().string();
        if(id.size()!=32||id.find_first_not_of("0123456789abcdefABCDEF")!=std::string::npos)throw std::runtime_error("expected MD5 filename");
        RadarTempo tempo;const auto chart=decodeChart(p,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&tempo);
        const auto base=gauge47::timeline(chart,tempo);
        if(base.heads.empty())throw std::runtime_error("empty chart "+id);
        for(int c:{0,1})for(int s:{0,1})for(bool platter:{false,true})risk::run(id,chart,base,{c,s,platter});
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 3;}
