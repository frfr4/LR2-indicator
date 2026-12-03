#include "model44.hpp"
#include "contacts.hpp"
#include <iomanip>
#include <iostream>
#ifdef FITTED
#include "attribution.hpp"
#endif
using namespace chart_radar;
using namespace chart_radar::v53;
using namespace chart_radar::v53::attribution;

template<class Array>
void emit(const std::string& md, const Array& row) {
    std::cout << md;
    for (double value : row) std::cout << '\t' << value;
    std::cout << '\n';
}

void emitFeatures(const std::string& md, const study::Axes& base, const etterna::Inputs& inputs,
                  const Contacts& sequence) {
    std::cout << md;
    for (double v : features(base, inputs, sequence)) std::cout << '\t' << v;
    for (double v : {sequence.diversity, sequence.flowPeak, sequence.soloPeak, sequence.movingAnchor, sequence.interruptedPeak})
        std::cout << '\t' << v;
    std::cout << '\n';
}

int main(int argc, char** argv) try {
    std::cout << std::setprecision(15);
    if (argc > 1) {
        for (int i = 1; i < argc; ++i) {
            const std::filesystem::path path(argv[i]);
            const auto md = path.stem().string();
            RadarTempo tempo;
            auto chart = decodeChart(path, 7, unsigned(std::stoul(md.substr(0,8), nullptr, 16)), &tempo);
            auto measured = v44::measure(chart, tempo);
            const auto score = v44::scores(measured);
            study::Axes base{};
            for (size_t j = 0; j < base.size(); ++j) base[j] = score[detailOrder[j]];
            double main = 0.;
            const auto sequence = contacts(v37::timeline(chart, tempo, main));
#ifdef FITTED
            emit(md, attribution::classify(base, measured.style, sequence));
#else
            emitFeatures(md, base, measured.style, sequence);
#endif
        }
        return 0;
    }
    struct Point { double t; unsigned keys; };
    for (std::string md; std::cin >> md;) {
        study::Axes base{};
        std::array<double, 365> m{};
        for (auto& v : base) if (!(std::cin >> v)) return 1;
        for (auto& v : m) if (!(std::cin >> v)) return 1;
        size_t count;
        if (!(std::cin >> count)) return 1;
        std::vector<Point> rows(count);
        for (auto& row : rows) {
            long long us;
            if (!(std::cin >> us >> row.keys)) return 1;
            row.t = us * 1.e-6;
        }
        etterna::Inputs in;
        for (size_t j = 0; j < in.keyboard.size(); ++j) in.keyboard[j] = std::expm1(m[165+j]);
        for (size_t j = 0; j < Channels; ++j)
            std::copy_n(m.begin()+21+6*j, Summaries, in.hand.signal[j].begin());
        std::copy_n(m.begin()+106, in.mini.size(), in.mini.begin());
        in.split = m[10];
        in.distributed = m[16];
        in.repeated = m[17];
        const auto sequence = count ? contacts(rows) : Contacts{};
#ifdef FITTED
        emit(md, attribution::classify(base, in, sequence));
#else
        emitFeatures(md, base, in, sequence);
#endif
    }
    return std::cin.eof() && std::cout.good() ? 0 : 2;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 3; }
