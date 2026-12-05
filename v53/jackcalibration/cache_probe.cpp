// Integration gate for a changed JACK model: stale S 7-key rows must not become
// final candidate scores. Other key modes and the independent gauge metadata
// retain their prior routes. This fixture is created in a private temp folder.
#include "catalog.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>

namespace cr = chart_radar;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
void execute(sqlite3* db, const std::string& sql) {
    char* error = nullptr;
    const int rc = sqlite3_exec(db, sql.c_str(), nullptr, nullptr, &error);
    if (rc != SQLITE_OK) {
        const std::string message = error ? error : "SQLite fixture error";
        sqlite3_free(error);
        throw std::runtime_error(message);
    }
}
int main(int argc, char** argv) try {
    if (argc != 5) throw std::invalid_argument("cache_probe FIXTURE_DIR CHART MD5 NEW_CACHE_TABLE");
    const std::filesystem::path folder(argv[1]);
    const std::string id(argv[3]), next(argv[4]);
    require(id.size() == 32 && id.find_first_not_of("0123456789abcdef") == std::string::npos, "invalid MD5");
    require(next.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_") == std::string::npos, "invalid cache identifier");
    require(!std::filesystem::exists(folder), "Preserve an existing integration fixture");
    std::filesystem::create_directories(folder);
    const auto baseline = folder / "charts-v26.tsv", database = folder / "cache.db";
    { std::ofstream file(baseline); }
    { std::ofstream file(folder / "charts-v53s.tsv");
      file << id << "\t999\t999\t999\t999\t999\t999\t999\t999\t0\t0\t0\t99\t99\ttimed\n"; }
    sqlite3* handle = nullptr;
    require(sqlite3_open(database.string().c_str(), &handle) == SQLITE_OK, "could not create fixture database");
    cr::Database fixture(handle, sqlite3_close);
    execute(handle, "CREATE TABLE radar_v53s_11f9f99114b3356a_chart(hash TEXT,mode INTEGER,"
                    "a INTEGER,b INTEGER,c INTEGER,d INTEGER,e INTEGER,f INTEGER,g INTEGER,h INTEGER,"
                    "end_spike INTEGER,shortfall INTEGER,hard REAL,easy REAL,PRIMARY KEY(hash,mode))");
    execute(handle, "INSERT INTO radar_v53s_11f9f99114b3356a_chart VALUES('" + id +
                    "',7,99900,99900,99900,99900,99900,99900,99900,99900,0,0,99.0,99.0)");
    execute(handle, "INSERT INTO radar_v53s_11f9f99114b3356a_chart VALUES('" + id +
                    "',5,44400,44400,44400,44400,44400,44400,44400,44400,0,0,NULL,NULL)");
    fixture.reset();
    const unsigned seed = static_cast<unsigned>(std::stoul(id.substr(0, 8), nullptr, 16));
    cr::RadarTempo timing;
    const auto decoded = cr::decodeChart(argv[2], 7, seed, &timing);
    const auto measured = cr::v44::measure(decoded, timing);
    const auto expected = cr::v44::scores(measured);
    const auto lamps = cr::v44::chartLamps(measured, decoded.judgeRank);
    {
        cr::ChartCatalog catalog(baseline.string(), database.string());
        require(!catalog.find(id, 7), "stale S 7-key score was imported");
        const auto other = catalog.find(id, 5);
        require(other && (*other)[0] == 444., "previous non-7-key cache was not preserved");
        const auto fresh = catalog.resolve(id, argv[2], 7, true, true);
        require(fresh && *fresh == expected, "native catalog recalculation differs from installed scores");
        require(catalog.hardEstimate(id, 7) == lamps.hard, "HARD cache differs from native gauge");
        const auto stats = catalog.selectionStats(id, 7);
        require(bool(stats), "selection statistics were not retained");
        if (!(measured.gaugeFlags & 8))
            require(catalog.hardEstimate(id, 7) == lamps.hard && stats->easy == lamps.easy,
                    "selection lamp metadata differs from native gauge");
    }
    {
        cr::ChartCatalog catalog(baseline.string(), database.string());
        const auto restored = catalog.resolve(id, "", 7);
        require(restored && *restored == expected, "new cache did not round-trip without reading a chart");
        const auto other = catalog.find(id, 5);
        require(other && (*other)[0] == 444., "non-7-key cache changed on reopening");
    }
    auto db = cr::readOnly(database.string());
    auto old = cr::query(db.get(), "SELECT COUNT(*) FROM radar_v53s_11f9f99114b3356a_chart");
    require(sqlite3_step(old.get()) == SQLITE_ROW && sqlite3_column_int(old.get(), 0) == 2,
            "previous S cache rows were modified");
    const auto sql = "SELECT COUNT(*) FROM " + next + " WHERE mode=7";
    auto current = cr::query(db.get(), sql.c_str());
    require(sqlite3_step(current.get()) == SQLITE_ROW && sqlite3_column_int(current.get(), 0) == 1,
            "candidate did not write exactly one new 7-key cache entry");
    std::cout << "{\"old_s_7key_rejected\":true,\"old_s_tsv_rejected\":true,\"non7_preserved\":true,"
                 "\"native_recalculation_matches\":true,\"gauge_metadata_matches\":true,"
                 "\"new_cache_roundtrip\":true,\"old_s_rows_unchanged\":true}\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
