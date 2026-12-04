// 같은 차분의 실제 2키 동시치기에서 타속과 좌우 입력 수가 일치하는 구절을 찾는다.
#include "../roles.hpp"
#include "../../jackruns/read.hpp"
#include <iomanip>
#include <iostream>
#include <map>
#include <tuple>

namespace jr = chart_radar::v53::jackruns;
namespace roles = chart_radar::v53::jackroles;
namespace es = chart_radar::event_sidecar;

using Masks = std::array<unsigned, 5>;

std::string kind(const Masks& m) {
    unsigned common = 127;
    bool allChanged = true, allShared = true, allDisjoint = true;
    for (size_t i = 0; i < m.size(); ++i) {
        common &= m[i];
        if (i) {
            allChanged &= m[i] != m[i-1];
            allShared &= (m[i] & m[i-1]) != 0;
            allDisjoint &= (m[i] & m[i-1]) == 0;
        }
    }
    if (jr::f::count(common) == 2) return "fixed";
    if (allDisjoint) return "disjoint";
    if (allChanged && common) return "anchor";
    if (allChanged && allShared && !(m[0] & m[1] & m[2] & m[3]) &&
        !(m[1] & m[2] & m[3] & m[4])) return "handoff";
    return "";
}

int main() try {
    std::cout << std::setprecision(17) << "md5\tclock_us\tclass\tfirst\tlast\tmin_dt\tmax_dt\tmasks"
                 "\tchord_core\tlong_anchor\tshort_handoff\n";
    for (std::string line; std::getline(std::cin, line);) {
        const std::filesystem::path path(line);
        const auto id = path.stem().string();
        const auto data = es::read(path, es::catalogSeed(id));
        const auto keyRows = jr::read(path);
        std::map<std::pair<long long,std::string>, double> lastWindowEnd;
        for (size_t i = 4; i < data.edges.size(); ++i) {
            Masks masks{};
            jr::Rows rows;
            double minDt = std::numeric_limits<double>::infinity(), maxDt = 0.;
            for (size_t j = 0; j < masks.size(); ++j) {
                const auto& e = data.edges[i-4+j];
                // 왼쪽 1~3, 오른쪽 5~7에서 각각 1타. 스크래치·4번·LN을 제외한다.
                if ((e.heads & (8|128)) || jr::f::count(e.heads & 7) != 1 ||
                    jr::f::count(e.heads & 112) != 1 || e.starts || e.releases || e.heldBefore || e.heldAfter) break;
                masks[j] = e.heads;
                if (j) {
                    const double dt = e.t - rows.back().t;
                    minDt = std::min(minDt, dt);
                    maxDt = std::max(maxDt, dt);
                }
                const auto it = std::lower_bound(keyRows.begin(), keyRows.end(), e.t,
                    [](const jr::Row& row, double t) { return row.t < t; });
                if (it == keyRows.end() || it->t != e.t || it->keys != e.heads)
                    throw std::runtime_error("판정행과 건반 마스크가 다름");
                rows.push_back(*it);
            }
            if (rows.size() != masks.size() || minDt <= 0. || maxDt-minDt > 0.000002) continue;
            const auto type = kind(masks);
            if (type.empty()) continue;
            const auto us = std::llround(1e6*(rows.back().t-rows.front().t)/4.);
            const auto key = std::make_pair(us,type);
            const auto seen = lastWindowEnd.find(key);
            if (seen != lastWindowEnd.end() && seen->second >= rows.front().t) continue;
            lastWindowEnd[key] = rows.back().t;
            const auto rolesFound = roles::measure(rows, 0);
            std::cout << id << '\t' << us << '\t' << type << '\t' << rows.front().t << '\t' << rows.back().t
                      << '\t' << minDt << '\t' << maxDt << '\t';
            for (unsigned mask:masks) std::cout << mask << ' ';
            std::cout << '\t' << rolesFound.chord_core << '\t' << rolesFound.long_anchor
                      << '\t' << rolesFound.short_handoff << '\n';
        }
    }
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
