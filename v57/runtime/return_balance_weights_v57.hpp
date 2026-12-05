#pragma once
#include <array>

// R5 common physical prices, exported from the saved full-training model.
// Nonnegative coefficients are bounded by the deployed native prior.
// These are input-term prices, not output caps or per-chart adjustments.
namespace chart_radar::v57::runtime {
inline constexpr std::array<double,8> coefficients={
    0.98740000000000006,
    0.0087935281439412271,
    0.98739999999999994,
    0.0081987783355730384,
    0.97655187470600435,
    0.010758519096271176,
    0.015880892960641331,
    0.0083606991009495014
};
}
