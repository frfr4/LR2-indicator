#include "measure.hpp"
#include <algorithm>
#include <iostream>
#include <map>
#include <string>

namespace tg = chart_radar::v53::techgrip;
namespace f = chart_radar::v53::fingering;
struct Row { double t; unsigned keys; };

std::vector<Row> sequence(const std::vector<unsigned>& cycle,double speed) {
    std::vector<Row> rows;
    for (unsigned i=0;i<96;++i) rows.push_back({.125*i/speed,cycle[i%cycle.size()]});
    return rows;
}

// 항상 S의 실제 Hand.act를 실행하는 비교 경로. 진단용 false는 비예측성만 0으로 둔다.
double reference(const std::vector<Row>& rows,const f::Map& map,bool controller,bool useSurprise) {
    f::Hand hand[2];
    std::map<unsigned,unsigned> total[2];
    std::map<std::pair<unsigned,unsigned>,unsigned> pair[2];
    double state[2]{},fourth=0.,last=0.;
    for (const auto& row:rows) {
        const double carry=std::exp(-(row.t-last)/.24);
        for (size_t i=0;i<2;++i) {
            const unsigned before=hand[i].prior,now=map.hand[row.keys][i];
            const auto motion=hand[i].act(row.t,now,false,controller,carry,carry);
            state[i]*=carry;
            if (!before || !now) continue;
            if ((now&before) && (now&~before) && (before&~now)) {
                const auto seen=total[i][before];
                const auto known=pair[i][{before,now}];
                const double surprise=(seen && useSurprise) ? double(seen-known)/seen : 0.;
                state[i]+=.24*(motion[f::Pivot]+motion[f::Separate])*(1.+surprise);
            }
            ++total[i][before];
            ++pair[i][{before,now}];
        }
        fourth+=f::fourth(std::hypot(state[0],state[1])/.24);
        last=row.t;
    }
    return rows.empty()?0.:f::root(fourth/rows.size());
}

void check(bool test,const char* reason) {
    if (!test) throw std::runtime_error(reason);
}

int main() try {
    unsigned comparisons=0,mirror=0,accelerations=0,zero=0,unique=0,novel=0;
    const std::vector<std::vector<unsigned>> patterns{
        {7},{1,2},{3,12},{3,7},{3,5},{3,5,3,6},{91,109,107,75,77,91},{64,22,66,24,9,65}
    };
    for (size_t k=0;k<patterns.size();++k) {
        for (const char* order:f::orders) for (bool pad:{false,true}) {
            const f::Map map(order,pad);
            std::string reverse(order);
            std::reverse(reverse.begin(),reverse.end());
            const f::Map reflected(reverse.c_str(),pad,true);
            double previous=-1.;
            for (double speed:{.98,1.,1.02}) {
                const auto rows=sequence(patterns[k],speed);
                const double work=tg::play(rows,map,pad);
                const double simple=reference(rows,map,pad,true);
                check(std::abs(simple-work)<1.e-10,"S 동작 또는 인과성 비교 실패");
                ++comparisons;
                check(work==tg::play(rows,reflected,pad),"전체 물리손/덱 미러가 달라짐");
                ++mirror;
                if (previous>=0.) {
                    check(work>=previous,"순수 가속 시 하락");
                    ++accelerations;
                }
                previous=work;
                if (k<4) {
                    check(work==0.,"고정·비중첩·포함 전환에서 피벗 발생");
                    ++zero;
                }
                if (k==4) {
                    check(std::abs(work-reference(rows,map,pad,false))<1.e-10,
                          "고정 교대에 비예측성 가산 발생");
                    if (work>0.) ++unique;
                }
                if (k==5 && work-reference(rows,map,pad,false)>1.e-8) ++novel;
            }
        }
    }
    check(unique>0 && novel>0,"인과적 전환 검출 실패");
    check(tg::measure(std::vector<Row>{})==0.,"빈 건반행");
    std::cout << "{\"reference\":"<<comparisons<<",\"deck_mirror\":"<<mirror
        <<",\"speed_pairs\":"<<accelerations<<",\"zero_controls\":"<<zero
        <<",\"predictable_positive\":"<<unique<<",\"unpredictable_increase\":"<<novel<<"}\n";
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
