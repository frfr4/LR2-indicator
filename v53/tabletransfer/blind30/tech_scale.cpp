#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace v = cr::v53;
namespace op = v::open_n;

int main(int argc, char** argv) try {
    constexpr size_t axis = v::independent::Coordination;
    static_assert(v::study::primary[axis] == 1);
    if (argc < 2) throw std::runtime_error("BMS 파일 경로를 지정하세요");
    std::cout << std::setprecision(17)
              << "md5\ttech_raw_motor\ttech_four_log_terms\ttech_bounded_terms\ttech_mapped_motor"
                 "\tkeyboard_pressure\ttech_core\ttech_rate_candidate\ttech_intensity_candidate"
                 "\ttechnical_unit\tselected_tech_branch\ttech_before_balance\ttech_balance_main"
                 "\ttech_balance_peak_term\ttech_balance_work_term\ttech_after_balance"
                 "\tjack_before_balance\tjack_after_balance\n";
    for (int j = 1; j < argc; ++j) {
        const std::filesystem::path path(argv[j]);
        const auto md5 = path.stem().string();
        const auto timeline = cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(md5));
        const auto m = cr::v44::measure(timeline.chart,timeline.tempo);
        const auto scores = cr::v44::scores(m);
        const auto& x = m.actions[axis];
        const double raw = op::motor(axis,x);
        v::fingers::Reading row{};
        std::copy_n(x.begin(),row.size(),row.begin());
        const double logTerms = 500. * .62 * v::fingers::motor(axis,row);
        const double mapped = op::motorMap(raw);
        const double pressure = op::pressure(x);
        const double core = op::core(axis,x,op::specific(axis,x,mapped),pressure);
        const double r = v::range_m::rate(axis,x);
        const double risk = std::exp(v::transfer::headerSlope*x[v::field::Risk]);
        const double rate = op::ref::points*std::sqrt(.5*r)*v::upper::ramp((r-.55)/.90)*risk;
        const double ratio = std::sqrt(raw/op::ref::motor*pressure/op::ref::pressure);
        const double intensity = op::ref::points*std::pow(ratio,1.65)*risk;
        const double unit = x[v::field::Unit];
        const double source = v::returns_o::points(axis,x);
        const double winner = std::max({core,rate,intensity});
        if (std::abs(source-op::cents(winner*unit)) > 1e-9)
            throw std::runtime_error("TECH 중간값 재구성 실패");
        const auto& w = v::balance::coeff[1];
        const auto& u = v::balance::units[1];
        const double main = source*(w[0]+w[1]*std::log1p(source/v::balance::centre));
        const double peak = w[2]*std::sqrt(source*u[0]*std::pow(m.actionLoad.peak[1],1.4));
        const double work = w[3]*u[1]*std::pow(m.actionLoad.work[1],.65);
        const double jack = m.actions[v::independent::Rehit][v::field::Gesture+2];
        if (std::abs(scores[cr::detailOrder[1]]-op::cents(main+peak+work))>1e-9 ||
            std::abs(scores[cr::detailOrder[3]]-op::cents(v::balance::scaled(3,jack,0.,0.)))>1e-9)
            throw std::runtime_error("최종 레이더 재구성 실패");
        std::cout << md5 << '\t' << raw << '\t' << logTerms << '\t' << raw-logTerms << '\t' << mapped
                  << '\t' << pressure << '\t' << core << '\t' << rate << '\t' << intensity
                  << '\t' << unit << '\t' << (winner==core?"core":winner==rate?"rate":"intensity")
                  << '\t' << source << '\t' << main << '\t' << peak << '\t' << work
                  << '\t' << scores[cr::detailOrder[1]] << '\t' << jack << '\t' << scores[cr::detailOrder[3]] << '\n';
    }
    return std::cout.good() ? 0 : 1;
} catch(const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
