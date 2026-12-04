#include "read.hpp"
#include <array>
#include <iostream>
#include <string>

namespace jr=chart_radar::v53::jackruns;

enum Kind { direct, regular, symmetric, uncertain };
using Four=std::array<size_t,4>;
using Counts=std::array<unsigned,4>;

Kind classify(const jr::Rows& rows,const Four& indices) {
    const auto base=indices.front();
    const auto stride=indices[1]-base;
    bool templated=stride>1;
    bool allDirect=true;
    std::array<double,3> delta{};
    for(size_t i=0;i<3;++i) {
        const auto a=indices[i],b=indices[i+1];
        const auto span=b-a;
        allDirect=allDirect&&span==1;
        delta[i]=rows[b].t-rows[a].t;
        templated=templated&&span==stride&&rows[b].keys==rows[base].keys;
        for(size_t j=1;templated&&j<stride;++j)
            templated=rows[a+j].keys==rows[base+j].keys && !(rows[base].keys&rows[a+j].keys);
    }
    if(allDirect)return direct;
    if(templated)return symmetric;
    auto similar=[](double a,double b) {
        return std::max(a,b)<=std::min(a,b)*1.125*(1.+1.e-8);
    };
    for(size_t i=0;i<3;++i) {
        if(indices[i+1]==indices[i]+1)continue;
        if(i>0&&similar(delta[i],delta[i-1]))continue;
        if(i<2&&similar(delta[i],delta[i+1]))continue;
        return uncertain;
    }
    return regular;
}
Counts evidence(const jr::Rows& rows) {
    Counts count{};
    Four recent{};
    jr::measure(rows,[&](const jr::Detail& d) {
        if(d.length<4)return;
        if(d.index==1)recent[3]=d.first;
        std::rotate(recent.begin(),recent.begin()+1,recent.end());
        recent.back()=d.last;
        if(d.index>=3)++count[classify(rows,recent)];
    });
    return count;
}
void print(const std::string& id,const Counts& c) {
    std::cout<<id;
    for(auto x:c)std::cout<<'\t'<<x;
    std::cout<<'\n';
}
int main(int argc,char** argv)try {
    std::cout<<"md5\tdirect\tregular_accompaniment\tsymmetric_template\tunconfirmed\n";
    if(argc==2&&std::string(argv[1])=="--rows") {
        jr::Row row;
        jr::Rows rows;
        while(std::cin>>row.t>>row.beat>>row.stop>>row.keys)rows.push_back(row);
        if(!std::cin.eof())return 2;
        print("rows",evidence(rows));
    } else if(argc==1) {
        for(std::string file;std::getline(std::cin,file);) {
            const std::filesystem::path p(file);
            print(p.stem().string(),evidence(jr::read(p)));
        }
    } else return 1;
    return std::cout.good()?0:3;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 4;}
