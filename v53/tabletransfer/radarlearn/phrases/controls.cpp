// 같은 타건 시각·행 폭·레인별 헤드 수·TOTAL을 가진 동작 대조.
#include "phrase.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace ph=phrase_study;
constexpr std::array<const char*,4> kinds={"fixed", "trill", "cycle", "distributed"};

int main() try {
    std::cout<<std::setprecision(17);
    for(unsigned family=0;family<120;++family) {
        const double bpm=95.+(family%23)*7.;
        const unsigned width=1+family%2, repeats=8+2*(family%7);
        // 7주기마다 폭과 레인별 총 사용량이 정확히 같은 네 가지 배열이다.
        const unsigned n=7*repeats;
        std::vector<double> beats(n);
        for(unsigned i=1;i<n;++i) {
            const double patterns[][6]={{.25,.25,.25,.25,.25,.25},{.125,.25,.125,.25,.125,.25},
                {.125,.375,.25,.125,.125,.25},{1./6,1./6,1./6,.25,.25,.25},{.125,.125,.25,.5,.125,.375}};
            beats[i]=beats[i-1]+patterns[(family/2)%5][(i+family)%6];
        }
        for(unsigned condition=0;condition<4;++condition)for(double speed:{.98,1.,1.02}) {
            std::mt19937 rng(8831+family);
            std::array<unsigned,7> map{{0,1,2,3,4,5,6}};
            ph::Rows rows;
            cr::DecodedChart c{{},{},300.,cr::bms::Layout(7),2};
            std::array<unsigned,7> used{};
            for(unsigned i=0;i<n;++i) {
                if(condition==3 && i%7==0)std::shuffle(map.begin(),map.end(),rng);
                unsigned slot=i%7;
                if(condition==0)slot=i/repeats;
                else if(condition==1)slot=(i/repeats+(i%2))%7;
                unsigned mask=1u<<map[slot];
                if(width==2)mask|=1u<<map[(slot+3)%7];
                const double t=beats[i]*60./(bpm*speed);
                rows.emplace_back(t,mask);
                for(unsigned lane=0;lane<7;++lane)if(mask&(1u<<lane)){
                    ++used[lane];c.notes.push_back({t,t,int(lane),beats[i]});
                }
            }
            for(unsigned x:used)if(x!=repeats*width)throw std::runtime_error("레인별 헤드 수 불일치");
            cr::RadarTempo tempo;tempo.tempos={{0.,bpm*speed}};tempo.beatTempos={{0.,bpm*speed}};
            tempo.mainVotes[bpm*speed]=c.notes.size();
            const auto s=cr::v44::scores(cr::v44::measure(c,tempo));
            std::cout<<family<<'\t'<<kinds[condition]<<'\t'<<speed;
            for(auto a:cr::detailOrder)std::cout<<'\t'<<s[a];
            for(auto row:ph::measure(rows))for(double x:row)std::cout<<'\t'<<x;
            std::cout<<'\n';
        }
    }
    return std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
