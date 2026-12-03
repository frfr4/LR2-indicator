#pragma once
// calibration_m.py. Keyboard and wrist references from the 479 L.2 development charts.
namespace chart_radar::v53::range_m::anchor {
inline constexpr double motor=944.79924865, pressure=1041.89721266, wrist=866.99000000, points=860.59000000;
inline constexpr double rate[6][3]={
    {65.97120320,42.57633223,35.26928897},
    {13.60912042,4.90431916,1.97952510},
    {55.54951578,32.27095635,16.45873817},
    {47.15434325,19.92942689,9.46569781},
    {15.14828035,9.04782294,4.37422571},
    {15.00000000,11.00000000,10.00000000},
};
}
