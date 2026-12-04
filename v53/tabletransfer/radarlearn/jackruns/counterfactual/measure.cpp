// 반주와 원래 초·박자·게이지를 보존하고 두 레인의 12회 타격 순서만 바꾼다.
#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr=chart_radar;
namespace es=cr::event_sidecar;
using Chart=cr::DecodedChart;
using Scores3=std::array<double,3>;

Scores3 scores(const Chart& chart,const cr::RadarTempo& timing) {
    const auto m=cr::v44::measure(chart,timing);
    const auto actions=cr::v53::returns_o::score(m.actions);
    const auto displayed=cr::v44::scores(m);
    Scores3 out{};
    const std::array<size_t,3> axes={3,1,4};
    for(size_t j=0;j<axes.size();++j){
        const size_t a=axes[j];
        const double base=(a==1)?actions[a]:m.actions[a][cr::v53::field::Gesture+2];
        out[j]=cr::v53::balance::scaled(a,base,m.actionLoad.peak[a],m.actionLoad.work[a]);
        if(!std::isfinite(out[j]) || std::round(out[j]*100.)/100.!=displayed[cr::detailOrder[a]])
            throw std::runtime_error("S 최종 표시와 구절 계산 불일치");
    }
    return out;
}
void sort_notes(Chart& c){
    std::stable_sort(c.notes.begin(),c.notes.end(),[](const auto& a,const auto& b){
        return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
    });
}
void run(const std::filesystem::path& path,size_t first,int a,int b){
    const auto id=path.stem().string();
    const auto src=es::read(path,es::catalogSeed(id));
    if(a<0 || a>=b || b>=7)throw std::runtime_error("대상 레인 오류");
    const unsigned targets=(1u<<a)|(1u<<b);
    std::vector<size_t> keys;
    for(size_t i=0;i<src.edges.size();++i)if(src.edges[i].heads&127)keys.push_back(i);
    if(first==0 || first+12>=keys.size())throw std::runtime_error("경계행 누락");
    if((src.edges[keys[first-1]].heads|src.edges[keys[first+12]].heads)&targets)
        throw std::runtime_error("경계의 재타가 실험에 섞임");
    std::map<double,size_t> loc;
    double minGap=1e9,maxGap=0.;
    int countA=0;
    for(size_t i=0;i<12;++i) {
        const auto& e=src.edges[keys[first+i]];
        if(std::bitset<8>(e.heads&targets).count()!=1)throw std::runtime_error("대상 배타성 오류");
        countA+=bool(e.heads&(1u<<a));
        loc[e.t]=i;
        if(i){const double dt=e.t-src.edges[keys[first+i-1]].t;minGap=std::min(minGap,dt);maxGap=std::max(maxGap,dt);}
    }
    if(countA!=6 || minGap<=0 || maxGap>1.03*minGap)throw std::runtime_error("횟수·간격 오류");
    for(size_t i=keys[first];i<=keys[first+11];++i){
        const auto& e=src.edges[i];
        if((e.heads&128)||e.heldBefore||e.heldAfter||e.starts||e.releases)
            throw std::runtime_error("구절 안 스크래치나 LN");
    }
    const double start=loc.begin()->first,end=loc.rbegin()->first;
    const auto gauge=cr::gaugeNoteCount(src.chart);
    for(std::string pattern:{"source","3333","4224","5115"})for(int flip=0;flip<(pattern=="source"?1:2);++flip){
        auto changed=src.chart;
        if(pattern!="source"){
            std::array<int,12> wanted{},visits{};
            int n=0,side=flip,swaps=0,repeats=0;
            for(char s:pattern){for(int j=0;j<s-'0';++j)wanted.at(n++)=side?b:a;side=1-side;}
            for(size_t j=1;j<wanted.size();++j){swaps+=wanted[j]!=wanted[j-1];repeats+=wanted[j]==wanted[j-1];}
            if(n!=12 || swaps!=3 || repeats!=8 || std::count(wanted.begin(),wanted.end(),a)!=6)
                throw std::runtime_error("대칭 대조 조건 오류");
            for(auto& note:changed.notes){
                if(note.start>=start && note.start<=end && (note.lane==a||note.lane==b)){
                    const auto i=loc.at(note.start);
                    if(note.start!=note.end || visits[i]++)throw std::runtime_error("동시 타격 또는 LN 수정 시도");
                    note.lane=wanted[i];
                }
            }
            if(std::count(visits.begin(),visits.end(),1)!=12)throw std::runtime_error("대상 타건 누락");
            sort_notes(changed);
            if(cr::gaugeNoteCount(changed)!=gauge)throw std::runtime_error("판정 노트 수가 변함");
        }
        for(const std::string order:cr::v53::fingering::orders){
            Chart placed=changed;
            for(auto& n:placed.notes)if(n.lane<7)n.lane=int(order.find(char('1'+n.lane)));
            sort_notes(placed);
            const auto full=scores(placed,src.tempo);
            placed.notes.erase(std::remove_if(placed.notes.begin(),placed.notes.end(),[&](const auto& n){
                return n.start<start || n.start>end;
            }),placed.notes.end());
            const auto piece=scores(placed,src.tempo);
            std::cout<<id<<'\t'<<order<<'\t'<<pattern<<'\t'<<flip;
            for(auto y:piece)std::cout<<'\t'<<y;
            for(auto y:full)std::cout<<'\t'<<y;
            std::cout<<'\n';
        }
    }
}
int main(int argc,char** argv)try{
    if(argc!=5)return 2;
    std::cout<<std::setprecision(17);
    run(argv[1],std::stoul(argv[2]),std::stoi(argv[3]),std::stoi(argv[4]));
    return std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
