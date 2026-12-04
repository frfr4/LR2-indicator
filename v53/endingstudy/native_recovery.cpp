#include "model44.hpp"
#include "ending.hpp"
#include <fstream>

using namespace chart_radar;
namespace player = v53::player_s;
namespace gauge = v53::conversion;
using Costs = std::array<double,4>;
using Coordinates = player::Coordinates;

struct Model {
    Coordinates mean{}, scale{};
    std::vector<Coordinates> centers;
    std::vector<std::array<double,3>> alpha;
    std::array<std::array<double,3>,4> price{};
    explicit Model(const char* path) {
        std::ifstream in(path);
        std::size_t n;
        if (!(in>>n) || n!=1710) throw std::runtime_error("동결 모델 차원 불일치");
        centers.resize(n);
        alpha.resize(n);
        auto read=[&](auto& values) { for (auto& x:values) if (!(in>>x)) throw std::runtime_error("계수 누락"); };
        read(mean); read(scale);
        for (auto& r: centers) read(r);
        for (auto& r: alpha) read(r);
        for (auto& r: price) read(r);
    }
    double easyPart(const Coordinates& x, const Costs& f) const {
        Coordinates z{};
        for (size_t j=0;j<x.size();++j) z[j]=(x[j]-mean[j])*scale[j];
        std::array<double,3> y{};
        for (size_t i=0;i<centers.size();++i) {
            double sq=0.,dot=0.;
            for (size_t j=0;j<x.size();++j) {
                const double c=centers[i][j], d=z[j]-c;
                sq+=d*d; dot+=z[j]*c;
            }
            const double k=1.+std::exp(-player::weights::gamma*sq)+player::weights::linear*dot;
            for (size_t j=0;j<3;++j) y[j]+=k*alpha[i][j];
        }
        for (size_t i=0;i<4;++i) {
            y[0]+=f[i]*price[i][0]; y[1]+=f[i]*price[i][1];
            y[2]-=std::asinh(f[i])*price[i][2];
        }
        const auto& w=player::weights::blend;
        const double easy=(1.-w[0])*y[0]+w[0]*gauge::stars(y[1]);
        return (1.-w[2])*easy-w[2]*std::exp(y[2]);
    }
};

int main(int argc,char** argv) try {
    if (argc<2) return 1;
    Model model(argv[1]);
    std::cout<<std::setprecision(16);
    if (argc==2) {
        Coordinates x; Costs f;
        while (std::cin>>x[0]) {
            for (size_t j=1;j<x.size();++j) if (!(std::cin>>x[j])) return 1;
            for (auto& cost:f) if (!(std::cin>>cost)) return 1;
            std::cout<<model.easyPart(x,f)<<'\n';
        }
        return std::cin.eof() ? 0 : 1;
    }
    for (int i=2;i<argc;++i) {
        RadarTempo tempo;
        auto chart=decodeChart(std::filesystem::path(argv[i]),7,0,&tempo);
        double bpm=0.;
        const auto frames=v37::timeline(chart,tempo,bpm);
        std::vector<ending_study::Row> rows;
        int heads=0;
        for (const auto& f:frames) if (f.keys || f.scratch) {
            rows.push_back({f.t, unsigned(f.keys), unsigned(f.scratch)});
            heads+=v53::fingering::count(f.keys)+int(f.scratch);
        }
        const auto init=v44::measure(chart,tempo);
        if (heads!=int(init.heads)) throw std::runtime_error("측정 시작점 수 불일치");
        const double normal=init.normalTotal;
        std::vector<std::vector<ending_study::Load>> layouts;
        for (auto order:v53::fingering::orders) for (bool device:{false,true})
            layouts.push_back(ending_study::measure(rows,v53::fingering::Map(order,device),device));
        auto amount=[&](double total) {
            double sum=0.;
            for(const auto& layout:layouts) sum+=ending_study::capacity(layout,heads,total,true);
            return sum/layouts.size();
        };
        const double neutral=amount(normal);
        std::set<int> totals={6,49,50,51,64,79,80,96,97,100,120,150,200,220,239,240,241,250,300,
                              int(normal)-1,int(normal),int(normal)+1,400,500,600,700,1000,2000,5000,10000};
        for (int k=1;k<=10;++k) for (int offset:{-1,0,1}) totals.insert(80+16*k+offset);
        // Capacity can be undefined at/below TOTAL 50. Keep these states distinct in the report.
        for (int total:totals) {
            chart.total=total;
            auto m=init; m.total=total;
            m.gaugePath=gauge47::measure(chart,tempo);
            m.recovery=v53::debt::measure(frames,total,heads);
            const auto rule=gauge47::rule(heads,total);
            m.poor=rule.poor;
            auto actions=gauge::neutralActions(m);
            gauge::Input basis{};
            const auto prior=gauge::estimate(m,chart.judgeRank,actions,&basis);
            if (!basis.valid) return 2;
            const auto base=player::estimate(m,chart.judgeRank,actions);
            const double real=amount(total);
            double easy=real;
            if (total>50) {
                namespace h=player::weights::hard;
                const auto hard=player::evaluate(player::encode(m,basis.hard,true),basis.hc,player::weights::blend[1],
                    h::mean,h::scale,h::quantum,h::center,h::alpha,h::cost);
                Costs cost={basis.ec[0],basis.ec[1],basis.ec[2],std::log(real/neutral)};
                easy=.2*prior[0]+.8*(model.easyPart(player::encode(m,basis.easy,false),cost)
                    +player::weights::blend[2]*hard.neutral);
            }
            std::cout<<std::filesystem::path(argv[i]).stem().string()<<'\t'<<total<<'\t'<<rule.poor<<'\t'
                <<real<<'\t'<<easy<<'\t'<<base[1]<<'\n';
        }
    }
    return 0;
} catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 2; }
