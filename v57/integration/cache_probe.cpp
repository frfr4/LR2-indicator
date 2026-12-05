// v57 catalog integration against obsolete v54/SJ values, including a second-process reopening with no chart path.
// The fixture deliberately places obsolete 7-key sentinels in both old schemas
// and TSVs. Expected new scores always come from installed native measurement.
#include "catalog.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>

namespace cr = chart_radar;
namespace fs = std::filesystem;

const std::string sTable = "radar_v54_da2f46ca2ac806fe_chart";
const std::string sjTable = "radar_v53sj_7cf790500fb6610e_chart";
const std::string statsTable = "selection_stats_v53s_11f9f99114b3356a";

void require(bool ok, const std::string& why) {
    if (!ok) throw std::runtime_error(why);
}

void execute(sqlite3* db, const std::string& sql) {
    char* error = nullptr;
    const int status = sqlite3_exec(db, sql.c_str(), nullptr, nullptr, &error);
    const std::string message = error ? error : "SQLite fixture operation failed";
    sqlite3_free(error);
    require(status == SQLITE_OK, message);
}

std::string schema(const std::string& table) {
    return "CREATE TABLE " + table + "(hash TEXT,mode INTEGER,"
           "a INTEGER,b INTEGER,c INTEGER,d INTEGER,e INTEGER,f INTEGER,g INTEGER,h INTEGER,"
           "end_spike INTEGER,shortfall INTEGER,hard REAL,easy REAL,PRIMARY KEY(hash,mode))";
}

void row(sqlite3* db, const std::string& table, const std::string& id, int mode, int sentinel) {
    std::ostringstream s;
    s << "INSERT INTO " << table << " VALUES('" << id << "'," << mode;
    for (int i = 0; i < 8; ++i) s << ',' << sentinel * 100;
    s << ",0,0,99.0,98.0)";
    execute(db, s.str());
}

std::string snapshot(sqlite3* db, const std::string& table) {
    std::ostringstream s;
    s << std::setprecision(17);
    auto rows = cr::query(db, ("SELECT * FROM " + table + " ORDER BY hash,mode").c_str());
    while (sqlite3_step(rows.get()) == SQLITE_ROW) {
        for (int i = 0; i < sqlite3_column_count(rows.get()); ++i) {
            const auto type = sqlite3_column_type(rows.get(), i);
            s << type << ':';
            if (type == SQLITE_INTEGER) s << sqlite3_column_int64(rows.get(), i);
            else if (type == SQLITE_FLOAT) s << sqlite3_column_double(rows.get(), i);
            else if (type == SQLITE_TEXT) s << sqlite3_column_text(rows.get(), i);
            else require(type == SQLITE_NULL, "Unexpected fixture column type");
            s << '|';
        }
        s << '\n';
    }
    return s.str();
}

std::string text(const fs::path& path) {
    std::ifstream f(path, std::ios::binary);
    require(bool(f), "Could not read fixture evidence");
    return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}

void write(const fs::path& path, const std::string& value) {
    std::ofstream f(path, std::ios::binary);
    f << value;
    require(bool(f), "Could not write fixture evidence");
}

void table(const fs::path& path, const std::string& id, const cr::Scores& scores,
           double hard, double easy, const std::string& source) {
    std::ostringstream s;
    s << std::setprecision(17) << id;
    for (auto a : cr::detailOrder) s << '\t' << scores[a];
    s << "\t0\t0\t0\t" << hard << '\t' << easy << '\t' << source << '\n';
    write(path, s.str());
}

struct Expected {
    cr::Scores scores{};
    double hard = 0., easy = 0., average = 0., maximum = 0.;
    int flags = 0;
    bool hasS = false, hasSJ = false;
};

void save(const fs::path& folder, const Expected& x) {
    std::ostringstream s;
    s << std::setprecision(17);
    for (auto v : x.scores) s << v << ' ';
    s << x.hard << ' ' << x.easy << ' ' << x.average << ' ' << x.maximum << ' '
      << x.flags << ' ' << x.hasS << ' ' << x.hasSJ << '\n';
    write(folder / "expected.txt", s.str());
}

Expected load(const fs::path& folder) {
    Expected x;
    std::ifstream f(folder / "expected.txt");
    for (auto& v : x.scores) f >> v;
    f >> x.hard >> x.easy >> x.average >> x.maximum >> x.flags >> x.hasS >> x.hasSJ;
    require(bool(f), "Incomplete expected fixture data");
    return x;
}

void checkNon7(cr::ChartCatalog& catalog, const std::string& id, const Expected& x) {
    for (const auto mode : {5, 9, 14}) {
        if (mode == 5 && !x.hasS) continue;
        if (mode == 9 && !x.hasSJ) continue;
        const auto expected = mode == 5 ? 444. : mode == 9 ? 555. : 333.;
        const auto got = catalog.find(id, mode);
        require(got.has_value(), "An existing non-7-key result was lost");
        require(std::all_of(got->begin(), got->end(), [=](double v) { return v == expected; }),
                "Non-7-key migration value or current-cache precedence changed");
    }
}

void checkResult(cr::ChartCatalog& catalog, const std::string& id, const Expected& x) {
    const auto found = catalog.find(id, 7);
    require(found && *found == x.scores, "Installed native scores differ from cached result");
    require(catalog.fallback(id, 7) == found, "Final fallback differs from new native result");
    require(!catalog.needsTiming(id, 7), "Native result remains provisional");
    require(catalog.hardEstimate(id, 7) == x.hard, "HARD accessor did not use native gauge");
    require(catalog.gaugeFlags(id, 7) == x.flags, "Gauge flags did not survive native route");
    const auto stats = catalog.selectionStats(id, 7);
    require(stats.has_value(), "Selection statistics missing");
    require(stats->average == x.average && stats->maximum == x.maximum,
            "Selection densities changed during cache migration");
    require(stats->hard == x.hard, "Selection HARD differs from native gauge");
    if (x.flags & 8) require(!stats->easy, "Impossible EASY changed from NULL to a value");
    else require(stats->easy == x.easy, "Selection EASY differs from native gauge");
    require(catalog.patternRating(id, 7) == cr::v44::compound(x.scores),
            "Player/pattern rating does not use new radar scores");
    checkNon7(catalog, id, x);
}

void checkDatabase(const fs::path& folder, const std::string& id, const std::string& next,
                   const Expected& x, bool nativeWritten = true) {
    const auto db = cr::readOnly((folder / "cache.db").string());
    for (const auto& old : {sTable, sjTable}) {
        const bool exists = old == sTable ? x.hasS : x.hasSJ;
        if (exists) require(snapshot(db.get(), old) == text(folder / (old + ".before")),
                            "Old cache rows were changed or deleted");
    }
    const auto sql = "SELECT COUNT(*) FROM " + next + " WHERE hash='" + id + "' AND mode=7";
    auto q = cr::query(db.get(), sql.c_str());
    require(sqlite3_step(q.get()) == SQLITE_ROW &&
            sqlite3_column_int(q.get(), 0) == (nativeWritten ? 1 : 0),
            "Unexpected count of new native cache entries");
}

int main(int argc, char** argv) try {
    if (argc != 8) throw std::invalid_argument(
        "cache_probe setup|reopen DIR CHART MD5 NEW_CACHE NEW_TSV s|sj|both|fresh|summary|timed");
    const std::string phase(argv[1]), id(argv[4]), next(argv[5]), newTsv(argv[6]), scenario(argv[7]);
    const fs::path folder(argv[2]);
    require(id.size() == 32 && id.find_first_not_of("0123456789abcdef") == std::string::npos,
            "Invalid MD5");
    require(!next.empty() && next.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_") == std::string::npos,
            "Invalid cache table name");
    require(next != sTable && next != sjTable, "New runtime reuses an old radar schema");
    require(newTsv.rfind("charts-v57", 0) == 0 && fs::path(newTsv).filename() == newTsv,
            "Expected a v57 catalog filename");
    const auto baseline = folder / "charts-v26.tsv", database = folder / "cache.db";
    if (phase == "reopen") {
        const auto x = load(folder);
        cr::ChartCatalog catalog(baseline.string(), database.string());
        const auto restored = catalog.resolve(id, "", 7, true, true);
        require(restored && *restored == x.scores, "Second process cannot restore without chart path");
        checkResult(catalog, id, x);
        checkDatabase(folder, id, next, x, scenario != "timed");
        std::cout << "{\"phase\":\"reopen\",\"no_chart_path\":true,\"native_roundtrip\":true,"
                     "\"old_rows_unchanged\":true,\"non7_preserved\":true}\n";
        return 0;
    }
    require(phase == "setup", "Unknown probe phase");
    require(scenario == "s" || scenario == "sj" || scenario == "both" || scenario == "fresh" ||
            scenario == "summary" || scenario == "timed", "Unknown fixture scenario");
    require(!fs::exists(folder), "Preserve existing integration fixture");
    fs::create_directories(folder);
    const unsigned seed = static_cast<unsigned>(std::stoul(id.substr(0, 8), nullptr, 16));
    cr::RadarTempo timing;
    const auto chart = cr::decodeChart(argv[3], 7, seed, &timing);
    const auto m = cr::v44::measure(chart, timing);
    const auto lamps = cr::v44::chartLamps(m, chart.judgeRank);
    const auto stats = cr::v41::summarize(chart, timing, &m);
    Expected x;
    x.scores = cr::v44::scores(m); x.hard = lamps.hard; x.easy = lamps.easy;
    x.average = stats.average; x.maximum = stats.maximum; x.flags = m.gaugeFlags;
    x.hasS = scenario != "sj" && scenario != "fresh";
    x.hasSJ = scenario != "s" && scenario != "fresh";
    cr::Scores sentinel{};
    sentinel.fill(666.); table(baseline, id, sentinel, 96., 95., "timed");
    sentinel.fill(777.); table(folder / "charts-v40.tsv", id, sentinel, 97., 96., "timed");
    if (x.hasS) { sentinel.fill(999.); table(folder / "charts-v54.tsv", id, sentinel, 99., 98., "timed"); }
    if (x.hasSJ) { sentinel.fill(888.); table(folder / "charts-v53sj.tsv", id, sentinel, 98., 97., "timed"); }
    // This legacy summary must not cause old radar entries to become final.
    if (scenario == "summary") write(folder / "selection-v47.tsv", id + " 666 777 66 77 0 123\n");
    else {
        std::ostringstream summary;
        summary << std::setprecision(17) << id << ' ' << x.average << ' ' << x.maximum
                << ' ' << x.easy << ' ' << x.hard << ' ' << x.flags << " 123\n";
        write(folder / "selection-v47.tsv", summary.str());
    }
    if (scenario == "summary") {
        sentinel.fill(321.); table(folder / newTsv, id, sentinel, 98., 97., "summary");
    } else if (scenario == "timed") table(folder / newTsv, id, x.scores, x.hard, x.easy, "timed");
    sqlite3* raw = nullptr;
    require(sqlite3_open(database.string().c_str(), &raw) == SQLITE_OK, "Cannot create fixture database");
    cr::Database db(raw, sqlite3_close);
    for (const auto& old : {sTable, sjTable}) {
        const bool include = old == sTable ? x.hasS : x.hasSJ;
        if (!include) continue;
        execute(raw, schema(old));
        row(raw, old, id, 7, old == sTable ? 999 : 888);
        row(raw, old, id, old == sTable ? 5 : 9, old == sTable ? 444 : 555);
        row(raw, old, id, 14, old == sTable ? 114 : 224);
        write(folder / (old + ".before"), snapshot(raw, old));
    }
    execute(raw, schema(next));
    row(raw, next, id, 14, 333);
    // Existing S gauge statistics remain valid because this release keeps S's
    // gauge model. The fresh case covers statistics computed from the chart.
    if (scenario != "fresh" && scenario != "summary" && scenario != "timed") {
        execute(raw, "CREATE TABLE " + statsTable + "(hash TEXT,mode INTEGER,average REAL,"
                "maximum REAL,easy REAL,hard REAL,PRIMARY KEY(hash,mode))");
        std::ostringstream sql; sql << std::setprecision(17) << "INSERT INTO " << statsTable
            << " VALUES('" << id << "',7," << x.average << ',' << x.maximum << ',';
        if (x.flags & 8) sql << "NULL"; else sql << x.easy;
        sql << ',' << x.hard << ')'; execute(raw, sql.str());
    }
    db.reset();
    bool provisionalSeen = false;
    {
        cr::ChartCatalog catalog(baseline.string(), database.string());
        const auto initial = catalog.find(id, 7);
        if (scenario == "summary") {
            require(!initial || catalog.needsTiming(id, 7), "Summary TSV was treated as a final score");
            provisionalSeen = initial.has_value();
        } else if (scenario == "timed") {
            require(initial && *initial == x.scores && !catalog.needsTiming(id, 7),
                    "Current timed catalog was not read as current data");
        } else {
            require(!initial && !catalog.fallback(id, 7) && !catalog.resolve(id, "", 7),
                    "Obsolete 7-key cache, TSV or fallback was imported");
            require(!catalog.hardEstimate(id, 7), "Old radar entry supplied a final HARD estimate");
            require(!catalog.resolve(id, (folder / "absent.bms").string(), 7, true, true),
                    "Missing original chart returned stale old radar data");
        }
        checkNon7(catalog, id, x);
        const auto fresh = catalog.resolve(id, argv[3], 7, true, true);
        require(fresh && *fresh == x.scores, "Catalog recalculation differs from installed native scores");
        checkResult(catalog, id, x);
        require(catalog.resolve(id, (folder / "absent.bms").string(), 7, true, true) == fresh,
                "Repeated selection did not use the freshly calculated cache");
    }
    // A trusted timed TSV can satisfy resolve without writing a duplicate DB
    // row. Native fixture scenarios require an actual persistent calculation.
    checkDatabase(folder, id, next, x, scenario != "timed");
    save(folder, x);
    std::cout << "{\"phase\":\"setup\",\"scenario\":\"" << scenario
              << "\",\"old7_rejected\":true,\"old_tsv_rejected\":true,\"non7_preserved\":true,"
                 "\"current_non7_precedence\":true,\"native_recalculation_matches\":true,"
                 "\"same_session_reselection\":true,\"gauge_metadata_matches\":true,"
                 "\"summary_was_provisional\":" << (provisionalSeen ? "true" : "false")
              << ",\"old_rows_unchanged\":true}\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
