// 실제 BMS → 점유 경계 → 10개 특징. 물리 위치 변환은 특징 계산과 독립적으로 적용한다.
#include "features.hpp"
#include <iostream>

using namespace hold_study;

unsigned place(unsigned original, const std::string& order) {
    unsigned physical = original & 128;
    for (size_t pos=0; pos<order.size(); ++pos)
        if (original & (1u<<(order[pos]-'1'))) physical |= 1u<<pos;
    return physical;
}

std::vector<Edge> placed(std::vector<Edge> edges, const std::string& order) {
    for (auto& e : edges) {
        e.heads = place(e.heads,order);
        e.starts = place(e.starts,order);
        e.releases = place(e.releases,order);
        e.heldBefore = place(e.heldBefore,order);
        e.heldAfter = place(e.heldAfter,order);
    }
    return edges;
}

int main(int argc,char** argv) try {
    if (argc!=2) throw std::runtime_error("합성 BMS 파일 하나가 필요합니다");
    const auto line = read(argv[1],0);
    const auto suppressed = std::count(line.judged.begin(),line.judged.end(),false);
    std::cout << std::setprecision(17);
    for (std::string order : hand::orders) {
        const auto physical = placed(line.edges,order);
        const auto reflected = placed(physical,"7654321");
        for (bool device : {false,true}) {
            const hand::Map map(order.c_str(),device), fixed("1234567",device), exchange("1234567",device,true);
            const auto full = measure(line.edges,map,device,true);
            if (full!=measure(physical,fixed,device,true) || full!=measure(reflected,exchange,device,true))
                throw std::runtime_error("레인 치환 또는 손·덱 전체 반전 불일치");
            if (measure(line.edges,map,device,false)!=Features{})
                throw std::runtime_error("머리 대조에 점유 비용이 남았습니다");
            const auto fixedMirror = measure(reflected,fixed,device,true);
            std::cout << order << '\t' << int(device) << '\t' << line.chart.total << '\t'
                      << chart_radar::gaugeNoteCount(line.chart) << '\t' << suppressed << '\t' << (fixedMirror!=full);
            for (double value:full) std::cout << '\t' << value;
            std::cout << '\n';
        }
    }
} catch (const std::exception& err) { std::cerr << err.what() << '\n'; return 1; }
