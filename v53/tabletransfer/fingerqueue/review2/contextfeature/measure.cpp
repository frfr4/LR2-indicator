// 7키 판정 머리만 건반행으로 묶고 인접행의 재타와 그립 교체를 같은 사건에서 측정한다.
#include "../../../../identifiability/events/events.hpp"
#include <bitset>
#include <iomanip>
#include <iostream>

namespace es = chart_radar::event_sidecar;
unsigned count(unsigned keys) {
    return static_cast<unsigned>(std::bitset<8>(keys).count());
}

struct Measure {
    unsigned previous = 0, heads = 0, repeated = 0, fastestChanged = 0;
    double priorTime = 0., minRepeatDt = std::numeric_limits<double>::infinity();
    long double speed2 = 0., context2 = 0.;

    void add(double t, unsigned keys) {
        if (!std::isfinite(t) || !keys || keys >= 128 || (previous && t <= priorTime))
            throw std::runtime_error("건반 시각·마스크 오류");
        heads += count(keys);
        const unsigned shared = count(previous & keys);
        if (shared) {
            const double dt = t - priorTime;
            const unsigned changed = count(previous ^ keys);
            const long double perSecond = 1.L / dt;
            speed2 += shared * perSecond * perSecond;
            context2 += shared * changed * changed * perSecond * perSecond;
            repeated += shared;
            if (dt < minRepeatDt) {
                minRepeatDt = dt;
                fastestChanged = changed;
            }
        }
        priorTime = t;
        previous = keys;
    }

    void write(const std::string& id) const {
        std::cout << id << '\t' << (heads ? std::sqrt(speed2 / heads) : 0.)
                  << '\t' << (heads ? std::sqrt(context2 / heads) : 0.)
                  << '\t' << heads << '\t' << repeated << '\t' << (repeated ? 1000. * minRepeatDt : -1.)
                  << '\t' << fastestChanged << '\n';
    }
};

int main(int argc, char** argv) try {
    std::cout << std::setprecision(17) << "md5\tspeed\tcontext\theads\trepeated\tmin_repeat_ms\tfastest_changed\n";
    if (argc == 2 && std::string(argv[1]) == "--rows") {
        Measure m;
        double t;
        unsigned mask;
        while (std::cin >> t) {
            if (!(std::cin >> mask)) throw std::runtime_error("incomplete row");
            m.add(t, mask);
        }
        if (!std::cin.eof()) throw std::runtime_error("invalid row");
        m.write("rows");
    } else if (argc == 1) {
        for (std::string line; std::getline(std::cin, line); ) {
            const std::filesystem::path path(line);
            const auto md = path.stem().string();
            const auto events = es::read(path, es::catalogSeed(md));
            Measure m;
            for (const auto& e : events.edges)
                if (const unsigned keys = e.heads & 127u) m.add(e.t, keys);
            m.write(md);
        }
    } else return 1;
    return std::cout.good() ? 0 : 3;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 2;
}
