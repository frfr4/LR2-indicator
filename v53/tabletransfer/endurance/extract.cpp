#include "measure.hpp"
#include <iomanip>
#include <iostream>

int main() {
    namespace e=endurance_study;
    std::cout<<"md5";
    for (auto arm:{"real","shuffle"}) for (double rate:e::rates)
        for (auto device:{"keyboard","controller"}) for (auto m:{"peak_leading","peak_other","tail_leading","tail_other"})
            for (auto stat:{"mean","span"})
                std::cout<<'\t'<<arm<<"_r"<<int(rate)<<'_'<<device<<'_'<<m<<'_'<<stat;
    std::cout<<'\n'<<std::setprecision(17);
    for (std::string file;std::getline(std::cin,file);) try {
        const std::filesystem::path path(file);
        const auto md=path.stem().string();
        const auto parsed=e::es::read(path,e::es::catalogSeed(md));
        if (parsed.edges.empty()) throw std::runtime_error("empty SP7 chart");
        const auto arms=e::measure(parsed.edges);
        for (auto& a:arms) for (double f:a)
            if (!std::isfinite(f) || f<0) throw std::runtime_error("invalid numerical result");
        std::cout<<md;
        for (auto& a:arms) for (double f:a) std::cout<<'\t'<<f;
        std::cout<<'\n';
    } catch (const std::exception& ex) {
        std::cerr<<file<<'\t'<<ex.what()<<'\n';
        return 2;
    }
    return std::cin.eof() && std::cout.good()?0:1;
}
