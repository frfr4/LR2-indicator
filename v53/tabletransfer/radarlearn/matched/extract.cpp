// 판단 라벨을 보지 않고, 실제 판정 시각에서 같은 크기의 등간격 건반 구절을 찾는다.
#include "../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace es=cr::event_sidecar;
unsigned bits(unsigned x){return unsigned(std::bitset<8>(x).count());}
struct Row {double time,beat,bpm; unsigned keys,held; size_t event;};
using Counts=std::array<int,3>;

void emit(const std::filesystem::path& path) {
    const auto md=path.stem().string();const auto in=es::read(path,es::catalogSeed(md));
    std::map<double,double> beat;
    for(const auto& n:in.chart.notes)beat.emplace(n.start,n.beat);
    std::vector<Row> fullRows;
    std::vector<Counts> prefix(1);std::vector<double> clock;
    size_t tempo=0;
    for(size_t i=0;i<in.edges.size();++i){
        const auto& e=in.edges[i];
        while(tempo+1<in.tempo.tempos.size() && in.tempo.tempos[tempo+1].first<=e.t)++tempo;
        Counts count=prefix.back();
        count[0]+=bits(e.heads&127u);count[1]+=bool(e.heads&128u);
        count[2]+=bool(e.starts|e.releases);
        prefix.push_back(count);clock.push_back(e.t);
        if(e.heads & 127u)fullRows.push_back({e.t,beat.at(e.t),in.tempo.tempos[tempo].second,e.heads&127u,e.heldBefore,i});
    }
    auto at=[&](double t){return size_t(std::lower_bound(clock.begin(),clock.end(),t)-clock.begin());};
    for(unsigned voice:{127u,7u,120u}){
    std::vector<Row> rows;
    for(auto row:fullRows)if((row.keys&=voice))rows.push_back(row);
    for(unsigned n:{4u,5u,7u})for(size_t i=0;i+n<=rows.size();++i){
        const auto& a=rows[i];const auto& b=rows[i+n-1];
        // 시작과 끝을 포함해 스크래치 입력, LN 시작·해제가 하나라도 있으면 제외한다.
        if((a.held & 128u) || prefix[b.event+1][1]!=prefix[a.event][1] || prefix[b.event+1][2]!=prefix[a.event][2])continue;
        const auto width=bits(a.keys);const bool held=bool(a.held);
        if((held && bits(a.held)!=1) || width>3 || (!held && width<2))continue;
        double minGap=1e30, maxGap=0.;unsigned common=a.keys,changed=0,repeats=0;bool sameWidth=true,equalBeat=true;
        for(unsigned j=1;j<n;++j){
            const auto& cur=rows[i+j];const auto& prev=rows[i+j-1];
            const auto gap=cur.time-prev.time;minGap=std::min(minGap,gap);maxGap=std::max(maxGap,gap);
            sameWidth&=bits(cur.keys)==width;equalBeat&=cur.bpm==a.bpm;
            common&=cur.keys;changed+=cur.keys!=prev.keys;repeats+=bits(cur.keys&prev.keys);
        }
        if(!sameWidth || !equalBeat || minGap<.035-1e-9 || maxGap>.250+1e-9 || maxGap>1.03*minGap+1e-9)continue;
        const auto anchor=held?a.held:common;std::string kind;
        if(!changed)kind="fixed";
        else{
            if(bits(anchor)!=1 || changed<n-2)continue;
            unsigned side=(anchor&7u)?7u:120u,same=0,other=0;
            for(unsigned j=1;j<n;++j){
                const auto x=rows[i+j-1].keys,y=rows[i+j].keys;
                const auto add=y&~x,release=x&~y;
                same+=bool(add&side) && bool(release&side);
                other+=bool(add&~side) && bool(release&~side);
            }
            if(same>=n-2)kind="moving_same";
            else if(!same && other>=n-2)kind="moving_other";
            else continue;
        }
        const size_t pre=at(a.time-.5),post=at(b.time+.5+1e-9);
        std::cout<<md<<'\t'<<held<<'\t'<<kind<<'\t'<<n<<'\t'<<width<<'\t'<<a.time<<'\t'<<b.time
             <<'\t'<<a.bpm<<'\t'<<a.beat<<'\t'<<b.beat<<'\t'<<minGap<<'\t'<<maxGap<<'\t'<<a.held<<'\t'<<common
             <<'\t'<<repeats<<'\t'<<prefix[a.event][0]-prefix[pre][0]<<'\t'<<prefix[post][0]-prefix[b.event+1][0]
             <<'\t'<<prefix[a.event][1]-prefix[pre][1]<<'\t'<<prefix[post][1]-prefix[b.event+1][1]
             <<'\t'<<voice<<'\t'<<(prefix[b.event+1][0]-prefix[a.event][0])
             <<'\t'<<((a.time+b.time)*.5-clock.front())/(clock.back()-clock.front());
        for(unsigned j=0;j<n;++j)std::cout<<'\t'<<rows[i+j].time<<','<<rows[i+j].keys;
        std::cout<<'\t';
        for(size_t pos=a.event;pos<=b.event;++pos)if(auto k=in.edges[pos].heads&127u){
            if(pos>a.event)std::cout<<';';
            std::cout<<in.edges[pos].t<<','<<k;
        }
        std::cout<<'\n';
    }
    }
}
int main(int argc,char** argv) try{
    std::cout<<std::setprecision(17);
    if(argc==2 && std::string(argv[1])=="--maps"){
        namespace fg=cr::v53::fingering;
        for(auto o:fg::orders)for(bool dev:{false,true}){
            const fg::Map map(o,dev);
            std::cout<<o<<'\t'<<(dev?"controller":"keyboard");
            for(unsigned lane=0;lane<7;++lane)
                std::cout<<'\t'<<(map.hand[1u<<lane][0] | (map.hand[1u<<lane][1]<<4));
            std::cout<<'\n';
        }
        return std::cout.good()?0:1;
    }
    if(argc!=1)throw std::runtime_error("입력 옵션 오류");
    for(std::string path;std::getline(std::cin,path);)emit(path);
    return std::cin.eof() && std::cout.good()?0:1;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
