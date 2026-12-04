#include "../jackruns/read.hpp"
#include "roles.hpp"
#include "context/events.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace jr=chart_radar::v53::jackruns;
namespace role=chart_radar::v53::jackroles;

void row(const std::string& id,const role::Summary& r,const std::string& view={},const unsigned* heads=nullptr) {
    std::cout<<id;
    if(!view.empty())std::cout<<'\t'<<view;
    std::cout<<'\t'<<r.short_handoff<<'\t'<<r.chord_core<<'\t'<<r.long_anchor
             <<'\t'<<r.short_events<<'\t'<<r.chord_events<<'\t'<<r.anchor_events;
    if(heads)std::cout<<'\t'<<*heads;
    std::cout<<'\n';
}
double num(const char* text) {
    const auto s=std::string(text);size_t end=0;
    const double x=std::stod(s,&end);
    if(end!=s.size()||!std::isfinite(x))throw std::runtime_error("invalid number");
    return x;
}
jr::Rows scaled(jr::Rows rows,double speed) {
    if(!std::isfinite(speed)||!(speed>0.))throw std::runtime_error("invalid playback speed");
    for(auto& r:rows)r.t/=speed;
    return rows;
}
unsigned config(const std::string& order,const std::string& device) {
    for(unsigned i=0;i<6;++i)if(order==jr::f::orders[i]) {
        if(device=="keyboard")return i*2;
        if(device=="controller")return i*2+1;
    }
    throw std::runtime_error("invalid layout or device");
}
int main(int argc,char** argv)try {
    auto revision=role::Revision::v2;
    if(argc>=2&&std::string(argv[1])=="--v1") {revision=role::Revision::v1;++argv;--argc;}
    if(argc<2)return 1;
    std::cout<<std::setprecision(17);
    const std::string mode=argv[1];
    if(mode=="--events-range") {
        if(argc<6)return 1;
        const auto lo=num(argv[2]),hi=num(argv[3]),speed=num(argv[4]);
        role::ledger::header(std::cout);
        for(int i=5;i<argc;++i) {
            const std::filesystem::path p(argv[i]);
            const auto original=jr::read(p);
            const auto span=role::elapsedSpan(original,lo,hi);
            role::ledger::write(std::cout,p.stem().string(),original,scaled(original,speed),span,revision);
        }
        return std::cout.good()?0:3;
    }
    std::cout<<"md5";
    if(mode=="--batch")std::cout<<"\tview";
    if(mode=="--conditions")std::cout<<"\torder\tdevice";
    std::cout<<"\tshort_handoff\tchord_core\tlong_anchor\tshort_events\tchord_events\tanchor_events";
    if(mode=="--context-range")std::cout<<"\tkey_heads";
    std::cout<<'\n';
    if(mode=="--conditions"&&argc==2) {
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);
            const auto all=role::measureAll(jr::read(p),revision);
            for(unsigned c=0;c<all.layouts.size();++c)
                row(p.stem().string()+"\t"+jr::f::orders[c/2]+"\t"+(c%2?"controller":"keyboard"),all.layouts[c]);
        }
    } else if(mode=="--batch"&&argc==2) {
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);const auto rows=jr::read(p);
            const auto id=p.stem().string();
            row(id,role::measureAll(rows,revision).mean(),"features");
            row(id,role::measureAll(scaled(rows,.98),revision).mean(),"speed98");
            row(id,role::measureAll(scaled(rows,1.02),revision).mean(),"speed102");
        }
    } else if(mode=="--rows"&&(argc==2||argc==3)) {
        jr::Rows rows;
        for(std::string line;std::getline(std::cin,line);) {
            std::istringstream fields(line);
            fields>>std::ws;
            if(fields.eof())continue;
            jr::Row r;
            std::string extra;
            if(!(fields>>r.t>>r.beat>>r.stop>>r.keys)||(fields>>extra))
                throw std::runtime_error("expected four fields: seconds beat stopBeat keyMask");
            rows.push_back(r);
        }
        if(std::cin.bad())throw std::runtime_error("failed to read keyboard rows");
        row("rows",role::measureAll(scaled(rows,argc==3?num(argv[2]):1.),revision).mean());
    } else if(mode=="--chart"||mode=="--layout"||mode=="--range"||mode=="--context-range") {
        const bool layout=mode=="--layout",context=mode=="--context-range",range=mode=="--range"||context;
        const int first=layout||range?5:3;
        if(argc<=first)return 1;
        const double speed=num(argv[first-1]);
        const unsigned condition=layout?config(argv[2],argv[3]):0;
        const double lo=range?num(argv[2]):0,hi=range?num(argv[3]):0;
        if(range&&(lo<0.||hi<=lo))throw std::runtime_error("invalid elapsed-second range");
        for(int i=first;i<argc;++i) {
            const std::filesystem::path p(argv[i]);
            auto rows=jr::read(p);
            role::RowSpan span;
            if(range) {
                span=role::elapsedSpan(rows,lo,hi);
                if(!context) {
                    rows=jr::Rows(rows.begin()+span.first,rows.begin()+span.end);
                    span={};
                }
            }
            rows=scaled(std::move(rows),speed);
            const auto all=role::measureAll(rows,revision,span);
            row(p.stem().string(),layout?all.layouts.at(condition):all.mean(),{},context?&all.key_heads:nullptr);
        }
    } else return 1;
    return std::cout.good()?0:3;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 4;}
