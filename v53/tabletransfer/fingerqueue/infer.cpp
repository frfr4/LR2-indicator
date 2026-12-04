#include <cmath>
#include <iomanip>
#include <iostream>
#include <vector>

// Numeric contract: column count, two intercepts, (mean, scale, weight)
// for each gauge and column; then the two S estimates and feature rows.
int main() {
    std::size_t dim;
    if (!(std::cin>>dim) || dim==0 || dim>96) return 1;
    struct Entry { double center,scale,weight; };
    double intercept[2];
    std::vector<Entry> coeff[2];
    for (unsigned g=0;g<2;++g) {
        if (!(std::cin>>intercept[g])) return 1;
        coeff[g].resize(dim);
        for(auto& c:coeff[g]) if (!(std::cin>>c.center>>c.scale>>c.weight) || !(c.scale>0)) return 1;
    }
    std::cout<<std::setprecision(17);
    double first;
    while (std::cin>>first) {
        double scores[2]{first,0.};
        if (!(std::cin>>scores[1])) return 1;
        for (unsigned g=0;g<2;++g) scores[g]+=intercept[g];
        for (std::size_t j=0;j<dim;++j) {
            double value;
            if (!(std::cin>>value) || !std::isfinite(value)) return 1;
            for(unsigned g=0;g<2;++g) {
                const auto& c=coeff[g][j];
                scores[g]+=(value-c.center)/c.scale*c.weight;
            }
        }
        std::cout<<scores[0]<<'\t'<<scores[1]<<'\n';
    }
    return !std::cin.eof();
}
