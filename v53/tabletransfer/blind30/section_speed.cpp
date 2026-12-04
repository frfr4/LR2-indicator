// S가 실제 사용하는 JACK 식에 순수 배속·부분 구절·같은 시각의 키마스크 제어를 적용한다.
#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr = chart_radar;
namespace tq = cr::v53::tempo_q;

int main(int argc, char** argv) try {
    if (argc != 2) throw std::runtime_error("MD5.bms 인수가 필요합니다");
    const std::filesystem::path path(argv[1]);
    const auto source = cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(path.stem().string()));
    const auto clock = tq::source(cr::v53::independent::keyboard(source.chart,source.tempo));
    const auto parts = cr::v44::measure(source.chart,source.tempo);
    std::cout << std::setprecision(17) << "BASE";
    for (const int axis : {3,4}) {
        const double value=cr::v53::balance::scaled(axis,parts.actions[axis][cr::v53::field::Gesture+2],0.,0.);
        if (std::round(value*100.)/100. != cr::v44::scores(parts)[cr::detailOrder[axis]])
            throw std::runtime_error("제품 표시 계산 불일치");
        std::cout << '\t' << value;
    }
    std::cout << '\t' << source.chart.total << '\n';
    size_t index=0;
    double first=0.;
    for (const auto& e : source.edges) {
        if (e.heads) std::cout << "EDGE\t" << e.t << '\t' << e.heads << '\t' << (e.heldBefore|e.starts) << '\n';
        if (!(e.heads&127)) continue;
        if (!index) first=e.t;
        if (index>=clock.size() || clock[index].keys!=(e.heads&127) ||
            std::abs(clock[index].t-(e.t-first))>0.000000501)
            throw std::runtime_error("판정 타건 위치와 S 키 시계가 달라 구간 검산 불가");
        ++index;
    }
    if (index!=clock.size()) throw std::runtime_error("키 시계 행 수 불일치");
    std::cout << "READY\n" << std::flush;
    for (std::string line; std::getline(std::cin,line); ) {
        std::istringstream cmd(line);
        std::string name;
        size_t begin=0,end=0;
        double rate=0.;
        if (!(cmd>>name>>begin>>end>>rate) || begin>=end || end>clock.size() || !std::isfinite(rate) || rate<=0.)
            throw std::runtime_error("구간 또는 배속 오류");
        auto selected=std::vector<tq::Sample>(clock.begin()+begin,clock.begin()+end);
        size_t i; unsigned keys;
        while (cmd>>i) {
            if (!(cmd>>keys) || i<begin || i>=end || !keys || keys>127 ||
                cr::v37::pop(keys)!=cr::v37::pop(clock[i].keys))
                throw std::runtime_error("타건 수를 바꾸는 구간 수정");
            selected[i-begin].keys=keys;
        }
        if (!cmd.eof()) throw std::runtime_error("구간 수정 명령 오류");
        for (auto& row:selected) row.t/=rate;
        const auto effort=tq::measure(selected,source.chart.total);
        std::cout << "SCORE\t" << name << '\t' << rate;
        for (const int axis:{3,4})
            std::cout << '\t' << cr::v53::balance::scaled(axis,effort[axis-3],0.,0.);
        std::cout << '\n';
    }
    return std::cout.good() && std::cin.eof()?0:1;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 2; }
