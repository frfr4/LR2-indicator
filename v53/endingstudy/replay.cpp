#include "ending.hpp"

using namespace ending_study;
int main() try {
    controls();
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(12);
    for (std::string md; std::cin >> md;) {
        double total, ignored;
        if (!(std::cin >> total)) return 1;
        for (int i = 0; i < 72; ++i) if (!(std::cin >> ignored)) return 1;
        std::size_t n;
        if (!(std::cin >> n)) return 1;
        for (std::size_t i = 0; i < n; ++i)
            if (!(std::cin >> ignored >> ignored)) return 1;
        if (!(std::cin >> n)) return 1;
        std::vector<Row> rows(n);
        int heads = 0;
        std::int64_t previous = -1;
        for (auto& r : rows) {
            std::int64_t us;
            if (!(std::cin >> us >> r.keys >> r.wheel) || r.keys > 127 || r.wheel > 1 ||
                us < previous || (!r.keys && !r.wheel)) return 1;
            previous = us;
            r.time = 1.e-6*us;
            heads += hands::count(r.keys)+int(r.wheel);
        }
        if (!heads) return 1;
        const double normal = chart_radar::defaultGaugeTotal(heads);
        const double actual = total >= 1. ? int(total) : normal;
        std::cout << md;
        for (const auto order : hands::orders) for (bool device : {false,true}) {
            auto work = measure(rows, hands::Map(order,device), device);
            const double flat = capacity(work, heads, normal, false);
            const double ordered = capacity(work, heads, normal, true);
            const double real = actual == normal ? ordered : capacity(work, heads, actual, true);
            std::cout << '\t' << flat << '\t' << ordered << '\t' << real;
        }
        std::cout << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 1;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
