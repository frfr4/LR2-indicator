#include "../../jackruns/read.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>

namespace jr=chart_radar::v53::jackruns;
double jack(const jr::Rows&);
double point(unsigned,double);

int main(int argc,char** argv) try {
    if (argc!=2) return 2;
    const double price=std::stod(argv[1]);
    unsigned charts=0, comparisons=0, ties=0, drops=0;
    double layout_error=0.;
    for (std::string name;std::getline(std::cin,name);) {
        const auto rows=jr::read(name);
        double first=0.;
        for (auto order:jr::f::orders) {
            const auto layout=jr::reorder(rows,order);
            std::array<double,3> p{};
            size_t j=0;
            for (auto rate:{.98,1.,1.02}) {
                auto r=layout;
                for (auto& x:r) x.t/=rate;
                p[j++]=point(3,price*jack(r));
            }
            if (std::string(order)=="1234567") first=p[1];
            layout_error=std::max(layout_error,std::abs(p[1]-first));
            for (size_t i=1;i<p.size();++i) {
                ++comparisons;
                if (p[i]==p[i-1]) ++ties;
                if (p[i]<p[i-1]) ++drops;
            }
        }
        ++charts;
    }
    std::cout<<std::setprecision(17)<<charts<<'\t'<<comparisons<<'\t'<<ties<<'\t'<<drops<<'\t'<<layout_error<<'\n';
} catch(const std::exception& ex) {
    std::cerr<<ex.what()<<'\n';return 1;
}
