// Check the compiled catalog route and the exact v54 timed catalog selected by
// prepare.py. v54_build.hpp is generated from a verified release manifest.
#include "catalog.hpp"
#include "v54_build.hpp"
#include <fstream>
#include <iostream>
#include <sstream>
#include <unordered_set>

namespace cr = chart_radar;
namespace fs = std::filesystem;

void require(bool good, const std::string& why) {
    if (!good) throw std::runtime_error(why);
}

int main(int argc, char** argv) try {
    if (argc == 3 && std::string(argv[1]) == "--describe") {
        const fs::path folder(argv[2]);
        require(!fs::exists(folder), "Preserve an existing native-schema fixture");
        require(fs::create_directories(folder), "Cannot create native-schema fixture");
        const auto database = folder / "schema.db";
        {
            cr::ChartCatalog catalog((folder / "empty").string(), database.string());
        }
        const auto db = cr::readOnly(database.string());
        auto row = cr::query(db.get(), "SELECT name FROM sqlite_master WHERE type='table' AND name=?1");
        sqlite3_bind_text(row.get(), 1, v54_build::cache_table, -1, SQLITE_STATIC);
        require(sqlite3_step(row.get()) == SQLITE_ROW,
                "Compiled ChartCatalog did not create the expected v54 cache schema");
        std::cout << "{\"version\":\"v54\",\"cache_table\":\"" << v54_build::cache_table
                  << "\",\"catalog_file\":\"" << v54_build::catalog_file
                  << "\",\"catalog_rows\":" << v54_build::catalog_rows
                  << ",\"native_schema_verified\":true}\n";
        return 0;
    }
    if (argc != 2) throw std::invalid_argument("OpenLR2V54Catalog RADAR_DIR | --describe NEW_FIXTURE_DIR");
    const fs::path folder(argv[1]);
    cr::ChartCatalog catalog((folder / "empty").string());
    std::ifstream table(folder / v54_build::catalog_file);
    require(bool(table), "The verified v54 catalog is missing");
    std::unordered_set<std::string> seen, summaries;
    std::ifstream selection(folder / "selection-v47.tsv");
    for (std::string line; std::getline(selection, line);) {
        std::istringstream fields(line);
        std::string id;
        if (fields >> id) summaries.emplace(id);
    }
    size_t missing = 0;
    for (std::string line; std::getline(table, line);) {
        std::istringstream fields(line);
        std::string id, source, extra;
        cr::Scores expected{};
        fields >> id;
        require(id.size() == 32 && id.find_first_not_of("0123456789abcdef") == std::string::npos &&
                seen.emplace(id).second, "Invalid or duplicated catalog identity");
        for (const auto axis : cr::detailOrder) fields >> expected[axis];
        int late, shortfall, loss;
        double hard, easy;
        require(bool(fields >> late >> shortfall >> loss >> hard >> easy >> source) &&
                !(fields >> extra) && source == "timed", "Catalog row is not a v54 timed row");
        require(catalog.find(id, 7) == expected && catalog.resolve(id, "", 7) == expected &&
                !catalog.needsTiming(id, 7) && catalog.hardEstimate(id, 7) == hard &&
                catalog.poorExtra(id, 7) == loss, "Compiled catalog disagrees with the verified table");
        const auto stats = catalog.selectionStats(id, 7);
        const bool impossible = (catalog.gaugeFlags(id, 7) & 8) != 0;
        if (!summaries.count(id)) {
            require(!stats, "Fabricated selection statistics");
            ++missing;
        } else require(stats && stats->hard == hard &&
                       (impossible ? !stats->easy : stats->easy == easy),
                       "Catalog lamp accessor did not use the v54 native row");
    }
    require(seen.size() == v54_build::catalog_rows, "Catalog count differs from the verified v54 manifest");
    std::cout << "{\"version\":\"v54\",\"rows\":" << seen.size()
              << ",\"timed\":" << seen.size() << ",\"provisional\":0,\"require_local_density\":"
              << missing << "}\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
