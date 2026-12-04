#include "../../../jackruns/read.hpp"
#include "../../roles.hpp"
#include "axis_r.hpp"
#include <iomanip>
#include <iostream>

namespace jr=chart_radar::v53::jackruns;
namespace role=chart_radar::v53::jackroles;

double chord(const jr::Rows& rows) {
    if (rows.empty()) return 0.;
    std::array<double,12> total{};
    std::array<double,7> last{};
    unsigned seen=0,previous=0;
    const auto& maps=role::geometry().maps;
    for (const auto& r:rows) {
        const unsigned active=r.keys&seen;
        std::array<double,7> hz{};
        for (unsigned i=0;i<7;++i) if (active&(1u<<i)) hz[i]=1./(r.t-last[i]);
        std::array<double,12> energy{};
        for (unsigned i=0;i<7;++i) if (active&(1u<<i)) {
            for (unsigned j=0;j<i;++j) if (active&(1u<<j)) {
                const unsigned pair=(1u<<i)|(1u<<j);
                // An adjacent synchronized return adds its own grip load.
                const double work=hz[i]*hz[j]*((previous&pair)==pair?2.:1.);
                for (size_t c=0;c<12;++c) {
                    const auto& hands=maps[c].hand[pair];
                    energy[c]+=work*(hands[0]&&hands[1]?.5:1.);
                }
            }
        }
        for (size_t c=0;c<12;++c) total[c]+=energy[c]*energy[c];
        for (unsigned i=0;i<7;++i) if (r.keys&(1u<<i)) last[i]=r.t;
        seen|=r.keys;previous=r.keys;
    }
    double result=0.;
    for (double t:total) result+=jr::f::root(t/rows.size())/12.;
    return result;
}

int main(int argc,char** argv) try {
    if (argc!=2) return 2;
    const auto unit=std::stod(argv[1]);
    std::cout<<std::setprecision(17)<<"md5\tchord\n";
    for (std::string name;std::getline(std::cin,name);) {
        const std::filesystem::path p(name);
        std::cout<<p.stem().string()<<'\t'
                 <<chart_radar::v53::balance::scaled(4,unit*chord(jr::read(p)),0.,0.)<<'\n';
    }
    return !std::cin.eof()||!std::cout.good();
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';return 1;
}
