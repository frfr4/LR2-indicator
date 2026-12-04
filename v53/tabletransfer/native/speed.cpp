// S가 반올림 전에 사용하는 JACK·CHORD를 순수 배속 세 가지에서 구한다.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr=chart_radar;
namespace tq=cr::v53::tempo_q;
using Samples=std::vector<tq::Sample>;
constexpr std::array<double,3> rates{{.98,1.,1.02}};

struct Saved {
    std::vector<int64_t> ticks;
    tq::Pair cost;
};

struct Grid {
    std::vector<std::vector<Saved>> knots;
    size_t calls=0,reused=0;

    tq::Pair at(const tq::Clock& clock, int i, double total) {
        if(knots.size()<=size_t(i)) knots.resize(i+1);
        const double u=tq::origin+i*tq::step, stretch=std::exp(-u);
        std::vector<int64_t> ticks;
        ticks.reserve(clock.shape.size());
        for(const auto& row:clock.shape)
            ticks.push_back(int64_t(std::nearbyint((row.t*stretch)*1.e6)));
        // 한 배치의 같은 행·키·TOTAL에서 S 관측기가 쓰는 모든 μs 정수가 같아야 재사용한다.
        for(const auto& old:knots[i]) if(old.ticks==ticks) {
            ++reused;
            return old.cost;
        }
        const auto value=clock.sample(u,total);
        knots[i].push_back({std::move(ticks),value});
        ++calls;
        return value;
    }
};

std::array<unsigned,128> masks(const std::string& order) {
    std::array<unsigned,128> moved{};
    for(unsigned bits=0;bits<128;++bits)
        for(unsigned pos=0;pos<7;++pos)
            if(bits & (1u<<(order[pos]-'1'))) moved[bits]|=1u<<pos;
    return moved;
}

std::string measure(const std::filesystem::path& path,bool verify) {
    const auto md=path.stem().string();
    if (md.size()!=32 || md.find_first_not_of("0123456789abcdef")!=md.npos)
        throw std::runtime_error("원본 MD5 파일 이름 필요");
    cr::RadarTempo timing;
    const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
    if(chart.notes.empty()) throw std::invalid_argument("SP7 입력 없음");
    const auto source=tq::source(cr::v53::independent::keyboard(chart,timing));
    std::ostringstream row;
    row<<std::setprecision(17)<<md<<'\t'<<verify<<'\t'<<source.size();
    size_t calls=0,reused=0;
    for(std::string order:cr::v53::fingering::orders) {
        auto placed=source;
        const auto translation=masks(order);
        for(auto& hit:placed) hit.keys=translation[hit.keys];
        tq::Pair nativeRaw{};
        if(verify) {
            auto moved=chart;
            for(auto& hit:moved.notes) if(hit.lane<7) hit.lane=int(order.find(char('1'+hit.lane)));
            std::stable_sort(moved.notes.begin(),moved.notes.end(),[](const auto& a,const auto& b){
                return std::pair{a.start,a.lane}<std::pair{b.start,b.lane};
            });
            const auto exact=tq::source(cr::v53::independent::keyboard(moved,timing));
            if(exact.size()!=placed.size() || !std::equal(exact.begin(),exact.end(),placed.begin(),[](const auto& a,const auto& b){
                return a.t==b.t && a.keys==b.keys;
            })) throw std::runtime_error("원본 배치 시계 불일치 "+order);
            const auto sections=cr::v44::measure(moved,timing);
            const auto scored=cr::v44::scores(sections);
            for(unsigned ax=0;ax<2;++ax) {
                const unsigned j=ax+3;
                const auto cost=sections.actions[j][cr::v53::field::Gesture+2];
                nativeRaw[ax]=cr::v53::balance::scaled(j,cost,sections.actionLoad.peak[j],sections.actionLoad.work[j]);
                if (std::round(nativeRaw[ax]*100.)/100.!=scored[cr::detailOrder[j]])
                    throw std::runtime_error("S 표시 점수 불일치 "+order);
            }
        }
        Grid grid;
        for(double speed:rates) {
            auto scaled=placed;
            for(auto& hit:scaled) hit.t/=speed;
            tq::Clock clock(scaled);
            const double rate=clock.logRate;
            const auto cost=clock.shape.size()<2?tq::Pair{}:tq::integrate(rate,[&](int i){return grid.at(clock,i,chart.total);});
            if(verify && cost!=tq::measure(scaled,chart.total)) throw std::runtime_error("S 직접 배속 계산 불일치 "+order);
            for(unsigned ax=0;ax<2;++ax) {
                const auto raw=cr::v53::balance::scaled(ax+3,cost[ax],0.,0.);
                if(!std::isfinite(raw) || raw<0.) throw std::runtime_error("유효하지 않은 축 점수");
                if(verify && speed==1. && raw!=nativeRaw[ax]) throw std::runtime_error("S 원속 축 불일치 "+order);
                row<<'\t'<<raw;
            }
        }
        calls+=grid.calls;reused+=grid.reused;
    }
    row<<'\t'<<calls<<'\t'<<reused;
    return row.str();
}

int main(){
    std::ios::sync_with_stdio(false);
    for(std::string line;std::getline(std::cin,line);) {
        const auto tab=line.find('\t');
        if(tab==line.npos) return 2;
        const auto path=std::filesystem::path(line.substr(tab+1));
        try {
            std::cout<<measure(path,line.substr(0,tab)=="1")<<'\n'<<std::flush;
        } catch(const std::exception& err) {
            std::cout<<path.stem().string()<<"\terror\t"<<err.what()<<'\n'<<std::flush;
        }
    }
    return std::cin.eof() && std::cout.good()?0:1;
}
