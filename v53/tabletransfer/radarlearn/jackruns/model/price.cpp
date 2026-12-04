// 사용법: price coefficients.tsv < features-with-S_JACK_RAW.tsv
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

std::vector<std::string> fields(const std::string& line) {
    std::istringstream in(line);
    std::vector<std::string> row;
    for(std::string s;std::getline(in,s,'\t');)row.push_back(s);
    return row;
}

double value(const std::string& field) {
    size_t used=0;
    const double x=std::stod(field,&used);
    if(used!=field.size() || !std::isfinite(x) || x<0)throw std::runtime_error("잘못된 비음수 입력");
    return x;
}

int main(int argc,char** argv) try {
    if(argc!=2)throw std::runtime_error("계수 TSV 한 개가 필요합니다");
    std::ifstream model(argv[1]);
    std::string line;
    if(!std::getline(model,line) || line!="feature\tweight")throw std::runtime_error("계수 헤더 오류");
    std::vector<std::pair<std::string,double>> weights;
    while(std::getline(model,line)){
        const auto w=fields(line);
        if(w.size()!=2)throw std::runtime_error("계수 행 오류");
        weights.emplace_back(w[0],value(w[1]));
    }
    if(weights.size()!=21 || weights.front().first!="S_JACK_RAW")throw std::runtime_error("운동 항 수 오류");
    if(!std::getline(std::cin,line))throw std::runtime_error("입력 헤더 누락");
    const auto header=fields(line);
    std::unordered_map<std::string,size_t> lookup;
    for(size_t i=0;i<header.size();++i){
        if(!lookup.emplace(header[i],i).second)throw std::runtime_error("중복 헤더");
    }
    const auto md=lookup.at("md5");
    std::vector<size_t> columns;
    for(const auto& weight:weights)columns.push_back(lookup.at(weight.first));
    std::cout<<std::setprecision(17)<<"md5\tJACK_raw\n";
    while(std::getline(std::cin,line)){
        const auto row=fields(line);
        if(row.size()!=header.size())throw std::runtime_error("누락된 입력 열");
        double score=0;
        for(size_t j=0;j<weights.size();++j)score+=weights[j].second*value(row[columns[j]]);
        std::cout<<row[md]<<'\t'<<score<<'\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 1;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 2; }
