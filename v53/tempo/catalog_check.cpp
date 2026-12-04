// Verify the shipping table format through ChartCatalog without any local files.
#include "catalog.hpp"
#include <fstream>
#include <iostream>
#include <unordered_set>

int main(int argc, char** argv) try {
    using namespace chart_radar;
    if (argc != 2) return 1;
    const std::filesystem::path folder(argv[1]);
    ChartCatalog catalog((folder / "empty").string());
    std::ifstream table(folder / "charts-v53q.tsv");
    std::unordered_set<std::string> seen;
    std::ifstream selection(folder / "selection-v47.tsv");
    std::unordered_set<std::string> summaries;
    std::string key;
    for(std::string line;std::getline(selection,line);) {
        std::istringstream fields(line);
        if(fields>>key)summaries.emplace(key);
    }
    size_t provisional=0,missing=0;
    for (std::string id; table >> id;) {
        if (!seen.emplace(id).second) throw std::runtime_error("duplicate " + id);
        Scores expected{};
        for (auto axis : detailOrder) table >> expected[axis];
        int late, shortfall, loss;
        double hard, easy;
        std::string source;
        if (!(table >> late >> shortfall >> loss >> hard >> easy >> source)
            || (source != "timed" && source != "summary"))
            throw std::runtime_error("format " + id);
        if (catalog.find(id, 7) != expected || catalog.resolve(id, "", 7) != expected ||
            catalog.needsTiming(id, 7) != (source == "summary") ||
            catalog.hardEstimate(id, 7) != hard || catalog.poorExtra(id, 7) != loss)
            throw std::runtime_error("catalog " + id);
        const auto stats=catalog.selectionStats(id,7);
        const bool impossible=(catalog.gaugeFlags(id,7)&8)!=0;
        if(!summaries.count(id)) {
            if(stats)throw std::runtime_error("fabricated selection "+id);
            ++missing;
        } else if(!stats || stats->hard!=hard || (impossible ? stats->easy.has_value() : stats->easy!=easy))
            throw std::runtime_error("selection "+id);
        provisional += catalog.needsTiming(id, 7);
    }
    if (seen.size() != 6238 || provisional != 3598 || missing!=13) return 2;
    std::cout << seen.size() << " rows, " << provisional << " provisional, "<<missing<<" require local density\n";
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 3; }
