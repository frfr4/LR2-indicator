#include "survival.hpp"

int main() try {
    using namespace survival_study;
    controls();
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(16);
    for (std::string md; std::cin >> md;) {
        double total, skip;
        if (!(std::cin >> total)) return 1;
        for (int i=0; i<72; ++i) if (!(std::cin >> skip)) return 1;
        std::size_t n;
        if (!(std::cin >> n)) return 1;
        for (std::size_t i=0; i<n; ++i) if (!(std::cin >> skip >> skip)) return 1;
        if (!(std::cin >> n)) return 1;
        std::vector<Row> rows(n);
        int heads=0;
        std::int64_t previous=-1;
        for (auto& row : rows) {
            std::int64_t us;
            if (!(std::cin >> us >> row.keys >> row.wheel) || us<previous ||
                row.keys>127 || row.wheel>1 || (!row.keys && !row.wheel)) return 1;
            previous=us;
            row.time=us*1.e-6;
            heads+=hands::count(row.keys)+int(row.wheel);
        }
        const auto damage=10.*hardDamageMultiplier(heads, total>=1.?int(total):int(defaultGaugeTotal(heads)));
        std::cout << md;
        for (auto order : hands::orders) for (bool controller : {false,true}) {
            const auto x=ending_study::measure(rows,hands::Map(order,controller),controller);
            for (double v : measure(x,heads,damage)) std::cout << '\t' << v;
        }
        std::cout << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 1;
} catch (const std::exception& e) {std::cerr << e.what() << '\n';return 1;}
