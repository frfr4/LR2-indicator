// 동결된 소스의 JACK 원가와 공개 단위를 실제 원본 배치별 점수로 재생한다.
#include "../../jackruns/read.hpp"
#include <iomanip>
#include <iostream>

namespace jr = chart_radar::v53::jackruns;
double jack(const jr::Rows&);
double point(unsigned, double);

int main(int argc, char** argv) try {
    if (argc!=2) return 2;
    const double unit=std::stod(argv[1]);
    std::cout<<std::setprecision(17);
    for (std::string line; std::getline(std::cin,line);) {
        const std::filesystem::path path=line;
        const auto rows=jr::read(path);
        std::cout<<path.stem().string();
        for (auto order:jr::f::orders) {
            const auto placed=jr::reorder(rows,order);
            std::cout<<'\t'<<point(3,unit*jack(placed));
        }
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:2;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
