// 훈련 정답 없이 두 입력 순서에서 동일한 고정 컨볼루션 특징을 산출한다.
#include <algorithm>
#include <array>
#include <bitset>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

struct Row { unsigned lanes; double rate; };
struct Kernel {
    int dilation;
    double bias;
    std::vector<double> taps;
    std::array<double,256> lane{}, speed{};
};

std::vector<Kernel> readBank(const char* path) {
    std::ifstream file(path);
    int size;
    std::vector<Kernel> bank;
    while (file >> size) {
        Kernel k{};
        if (size<=0 || !(file >> k.dilation >> k.bias) || k.dilation<=0)
            throw std::runtime_error("필터 헤더 오류");
        std::array<double,8> lane{}, speed{};
        k.taps.resize(size);
        for (auto& x:lane) file >> x;
        for (auto& x:speed) file >> x;
        for (auto& x:k.taps) file >> x;
        if (!file) throw std::runtime_error("불완전한 필터");
        for (unsigned m=1; m<256; ++m)
            for (unsigned i=0; i<8; ++i) if (m & (1u<<i)) {
                k.lane[m] += lane[i];
                k.speed[m] += speed[i];
            }
        bank.push_back(k);
    }
    if (bank.size()!=64) throw std::runtime_error("필터 개수 오류");
    return bank;
}

void writeFeatures(const std::vector<Row>& rows, const std::array<double,5>& totals,
                   const std::vector<Kernel>& bank) {
    for (double x:totals) std::cout << '\t' << x;
    for (const auto& k:bank) {
        const size_t pad = (k.taps.size()/2)*k.dilation;
        std::vector<double> x(rows.size()+2*pad);
        for (size_t i=0;i<rows.size();++i)
            x[pad+i] = k.lane[rows[i].lanes] + rows[i].rate*k.speed[rows[i].lanes];
        double high=-std::numeric_limits<double>::infinity(), sum=0., positive=0.;
        size_t count=0;
        for (size_t i=0;i<rows.size();++i) {
            double v=k.bias;
            for (size_t t=0;t<k.taps.size();++t) v+=x[i+t*k.dilation]*k.taps[t];
            high=std::max(high,v); sum+=v; positive+=std::max(v,0.); count+=v>0.;
        }
        std::cout << '\t' << high << '\t' << sum/rows.size() << '\t' << positive/rows.size()
                  << '\t' << double(count)/rows.size();
    }
}

void shuffleRows(std::vector<Row>& rows, uint32_t seed) {
    // 같은 길이에는 같은 순열. 모듈로 편향 없이 [0, n) 정수를 뽑는다.
    std::mt19937 rng(seed);
    for (uint32_t n=rows.size();n>1;--n) {
        uint32_t sample, threshold=uint32_t(-n)%n;
        do { sample=rng(); } while (sample<threshold);
        std::swap(rows[n-1],rows[sample%n]);
    }
}

int main(int argc,char** argv) try {
    if (argc!=3) throw std::runtime_error("필터 파일 및 셔플 시드 필요");
    const auto bank=readBank(argv[1]);
    const auto seed=uint32_t(std::stoul(argv[2]));
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(17);
    for (std::string id;std::cin>>id;) {
        double ignored;
        for (int i=0;i<73;++i) std::cin >> ignored; // TOTAL 및 기존 72개 동작 요약은 사용하지 않는다.
        size_t nkeys=0, nfull=0;
        int64_t us=0;
        unsigned keys=0, deck=0;
        std::cin >> nkeys;
        for (size_t i=0;i<nkeys;++i) std::cin >> us >> keys;
        if (!(std::cin >> nfull) || !nfull) throw std::runtime_error("시계 입력 없음");
        std::vector<Row> rows;
        int64_t first=-1,last=-1;
        for (size_t i=0;i<nfull;++i) {
            if (!(std::cin >> us >> keys >> deck) || us<last || us<0 || keys>127 || deck>1 || !(keys|deck))
                throw std::runtime_error("타건 열 오류");
            unsigned mask=keys | (deck<<7);
            if (us==last) rows.back().lanes|=mask;
            else {
                rows.push_back({mask,last<0?0.:100000./(us-last)});
                if (last<0) first=us;
            }
            last=us;
        }
        double heads=0., rate=0., peak=0.;
        for (auto r:rows) {
            heads+=std::bitset<8>(r.lanes).count();
            rate+=r.rate;
            peak=std::max(peak,r.rate);
        }
        std::array<double,5> totals={double(rows.size()),heads,double(last-first)*1e-6,rate/rows.size(),peak};
        std::cout << id;
        writeFeatures(rows,totals,bank);
        shuffleRows(rows,seed);
        writeFeatures(rows,totals,bank);
        std::cout << '\n';
    }
    if (!std::cin.eof() || !std::cout.good()) throw std::runtime_error("입출력 실패");
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n'; return 1;
}
