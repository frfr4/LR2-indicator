// 전곡 문맥에서 기존 손동작 연구식의 판정 시각별 양손 작업량을 그대로 꺼낸다.
#include "../endurance/measure.hpp"
#include <iomanip>
#include <iostream>

namespace es = chart_radar::event_sidecar;
namespace fg = chart_radar::v53::fingering;

int main(int argc, char** argv) try {
    if (argc!=3) throw std::runtime_error("MD5.bms와 배속이 필요합니다");
    const std::filesystem::path path(argv[1]);
    const auto source=es::read(path,es::catalogSeed(path.stem().string()));
    const double fast=std::stod(argv[2]);
    if (!std::isfinite(fast) || fast<=1.) throw std::runtime_error("유효한 가속 배율 필요");
    std::cout<<std::setprecision(17);
    for (double rate:{1.,fast}) {
        auto scaled=source.edges;
        for (auto& e:scaled) e.t/=rate;
        for (const char* order:fg::orders) for(bool controller:{false,true}) {
            const fg::Map map(order,controller);
            const auto play=endurance_study::impulses(scaled,map,controller);
            std::array<size_t,2> next{};
            for (const auto& e:source.edges) {
                std::array<double,2> work{};
                for (int side=0;side<2;++side) {
                    if (map.hand[e.heads&127][side] || (!side && (e.heads&128)))
                        work[side]=play[side].steps.at(next[side]++).work;
                }
                std::cout<<order<<'\t'<<(controller?"controller":"keyboard")<<'\t'<<rate<<'\t'
                         <<e.t<<'\t'<<work[0]<<'\t'<<work[1]<<'\t'<<e.heads<<'\n';
            }
            for (int i=0;i<2;++i) if(next[i]!=play[i].steps.size())
                throw std::runtime_error("손별 작업량과 원본 시각 불일치");
        }
    }
    return std::cout.good()?0:1;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 2;}
