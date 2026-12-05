// Evaluate preserved compiled R/S weights directly on the restored raw inputs.
// No fitting, labels, chart exceptions, caps or post-hoc sorting are involved.
#include "model44.hpp"
#include <iomanip>
#include <iostream>

namespace cv = chart_radar::v53::conversion;
namespace ps = chart_radar::v53::player_s;

int main() {
    std::cout << std::setprecision(17);
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    for (std::string key; std::cin >> key;) {
        ps::Coordinates xe{}, xh{};
        cv::Coordinates re{}, rh{};
        cv::Cost ec{}, hc{};
        for (auto &v : xe) if (!(std::cin >> v)) return 2;
        for (auto &v : xh) if (!(std::cin >> v)) return 2;
        for (auto &v : ec) if (!(std::cin >> v)) return 2;
        for (auto &v : hc) if (!(std::cin >> v)) return 2;
        std::copy_n(xe.begin(), re.size(), re.begin());
        std::copy_n(xh.begin(), rh.size(), rh.begin());
        namespace a = cv::weights::easy;
        namespace b = cv::weights::hard;
        const auto er = cv::evaluate(re, ec, .65, a::mean, a::scale, a::center, a::alpha, a::cost);
        const auto hr = cv::evaluate(rh, hc, .50, b::mean, b::scale, b::center, b::alpha, b::cost);
        const double prior_e = .5 * (er.stars + hr.neutral - er.advantage);
        const double prior_h = hr.stars;
        namespace e = ps::weights::easy;
        namespace h = ps::weights::hard;
        const auto &w = ps::weights::blend;
        const auto es = ps::evaluate(xe, ec, w[0], e::mean, e::scale, e::quantum, e::center, e::alpha, e::cost);
        const auto hs = ps::evaluate(xh, hc, w[1], h::mean, h::scale, h::quantum, h::center, h::alpha, h::cost);
        const double clear = (1. - w[2]) * es.stars + w[2] * (hs.neutral - es.advantage);
        std::cout << key << '\t' << prior_e << '\t' << prior_h
                  << '\t' << .2 * prior_e + .8 * clear
                  << '\t' << .2 * prior_h + .8 * hs.stars
                  << '\t' << es.stars << '\t' << hs.stars
                  << '\t' << es.neutral << '\t' << hs.neutral
                  << '\t' << es.advantage << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 3;
}
