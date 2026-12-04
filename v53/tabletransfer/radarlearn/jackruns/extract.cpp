#include "read.hpp"
#include <iomanip>
#include <iostream>
#include <random>
#include <sstream>

namespace cr=chart_radar;
namespace jr=cr::v53::jackruns;


jr::Rows shuffle(jr::Rows rows) {
    // Only key masks are permuted. The original clock, row-wise width multiset,
    // and count of each lane are fixed. This is not a playable LN rewrite.
    std::mt19937_64 rng(0x4a61636b52554eULL);
    for(size_t n=rows.size();n>1;--n) {
        const auto limit=std::numeric_limits<uint64_t>::max()-(std::numeric_limits<uint64_t>::max()%n);
        uint64_t x; do{x=rng();}while(x>=limit);
        std::swap(rows[n-1].keys,rows[x%n].keys);
    }
    for(auto& r:rows)r.beatOffset={};
    return rows;
}
void header(bool batch=false) {
    std::cout<<"md5";
    if(batch)std::cout<<"\tview";
    for(const auto& n:jr::names())std::cout<<'\t'<<n;
    std::cout<<'\n';
}
void output(const std::string& id,const jr::Report& report,double speed=1.,const char* view=nullptr) {
    std::cout<<id;
    if(view)std::cout<<'\t'<<view;
    for(double x:jr::columns(report,speed))std::cout<<'\t'<<x;
    std::cout<<'\n';
}
int main(int argc,char** argv) try {
    if(argc<2)return 1;
    std::cout<<std::setprecision(17);
    const std::string mode(argv[1]);
    if(mode=="--verify-clocks") {
        std::cout<<"md5\tcount_or_topology_changes\tmax_relative_dose_difference\tmin_speed_gain\n";
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);const auto rows=jr::read(p);
            const auto base=jr::measure(rows);
            const auto names=jr::names();
            unsigned mismatch=0;double error=0.,leastGain=0.;
            std::vector<double> prior;
            for(const double speed:{.98,1.,1.02}) {
                auto moved=rows;
                for(auto& row:moved) row.t/=speed;
                const auto got=jr::columns(jr::measure(moved));
                const auto expect=jr::columns(base,speed);
                for(size_t j=0;j<expect.size();++j) {
                    const auto& name=names[j];
                    const bool rate=name.find("_rate")!=name.npos || name.find("_hz")!=name.npos;
                    const bool ms=name.find("_ms")!=name.npos;
                    if(!rate&&!ms&&got[j]!=expect[j])++mismatch;
                    error=std::max(error,std::abs(got[j]-expect[j])/std::max(1.,std::abs(expect[j])));
                    if(rate&&!prior.empty())leastGain=std::min(leastGain,got[j]-prior[j]);
                }
                prior=got;
            }
            auto doubleBeat=rows;
            for(auto& row:doubleBeat) {
                row.beat*=2.; row.stop*=2.;
                for(auto& offset:row.beatOffset)offset*=2.;
            }
            const auto same=jr::columns(jr::measure(doubleBeat));
            if(same!=jr::columns(base))++mismatch;
            std::cout<<p.stem().string()<<'\t'<<mismatch<<'\t'<<error<<'\t'<<leastGain<<'\n';
        }
    } else if(mode=="--batch") {
        header(true);
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);const auto rows=jr::read(p);
            const auto report=jr::measure(rows);const auto id=p.stem().string();
            output(id,report,1.,"features");output(id,report,.98,"speed98");output(id,report,1.02,"speed102");
            output(id,jr::measure(shuffle(rows)),1.,"shuffle");
        }
    } else if(mode=="--rows") {
        const auto speed=argc>2?std::stod(argv[2]):1.;
        jr::Rows rows;
        jr::Row r;
        while(std::cin>>r.t>>r.beat>>r.stop>>r.keys) {
            r.t/=speed;rows.push_back(r);
        }
        if(!std::cin.eof())return 2;
        header();output("rows",jr::measure(rows));
    } else if(mode=="--chart"||mode=="--layout"||mode=="--detail") {
        const bool detail=mode=="--detail",lay=mode=="--layout";
        const int first=detail?2:lay?4:3;
        if(argc<=first)return 1;
        const double speed=detail?1.:std::stod(argv[lay?3:2]);
        if(!(speed>0.)||!std::isfinite(speed))return 1;
        if(detail)std::cout<<"md5\tlane\trun_hits\tstep\tstart_s\tend_s\tdt_ms\tbeat_gap\teffective_beat_gap\tprev_mask\tmask\tshared\tchanged\tother_keys\tkb_samehand\tpad_samehand\tintervening_rows\trun_bridges\tcyclic\n";
        else header();
        for(int i=first;i<argc;++i) {
            std::filesystem::path p(argv[i]);auto rows=jr::read(p);
            if(lay)rows=jr::reorder(rows,argv[2]);
            // Compute from genuinely scaled times, independently of --batch's exact homogeneous transform.
            for(auto& row:rows)row.t/=speed;
            if(!detail) {output(p.stem().string(),jr::measure(rows));continue;}
            jr::measure(rows,[&](const jr::Detail& x){
                const auto& a=rows[x.first];const auto& b=rows[x.last];
                const auto& hand=jr::geometry().value[a.keys][b.keys][x.lane];
                std::cout<<p.stem().string()<<'\t'<<x.lane+1<<'\t'<<x.length<<'\t'<<x.index
                         <<'\t'<<a.t<<'\t'<<b.t<<'\t'<<(b.t-a.t)*1000.<<'\t'<<x.beatGap<<'\t'<<x.effective
                         <<'\t'<<a.keys<<'\t'<<b.keys<<'\t'<<jr::f::count(a.keys&b.keys)<<'\t'<<(a.keys!=b.keys)
                         <<'\t'<<jr::f::count(b.keys)-1<<'\t'<<hand[0]<<'\t'<<hand[1]<<'\t'<<x.last-x.first-1
                         <<'\t'<<x.bridges<<'\t'<<x.cyclic<<'\n';
            });
        }
    } else return 1;
    return std::cout.good()?0:3;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 4;}
