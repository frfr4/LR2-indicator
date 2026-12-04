#include "phrase.hpp"
#include "../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace ph=phrase_study;
void emit(const std::string& id, const ph::Rows& rows,unsigned seed) {
    if(rows.empty())throw std::runtime_error("건반 입력 없음");
    const auto actual=ph::measure(rows),null=ph::measure(ph::shuffle(rows,seed));
    std::cout<<id<<'\t'<<rows.size();
    for (const auto* result:{&actual,&null})
        for(const auto& motion:*result)for(auto v:motion)std::cout<<'\t'<<v;
    std::cout<<'\n';
}
int main(int argc,char** argv) try {
    if(argc!=1)throw std::runtime_error("stdin: 원본 경로 목록");
    std::cout<<std::setprecision(17);
    for(std::string file;std::getline(std::cin,file);) {
        const std::filesystem::path path=file;
        const auto md=path.stem().string();
        const unsigned seed=cr::event_sidecar::catalogSeed(md);
        auto input=cr::event_sidecar::read(path,seed);
        ph::Rows rows;
        for(const auto& e:input.edges)if(auto m=e.heads & 127u)rows.emplace_back(e.t,m);
        emit(md,rows,seed^0x753d381u);
    }
    return std::cin.eof() && std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
