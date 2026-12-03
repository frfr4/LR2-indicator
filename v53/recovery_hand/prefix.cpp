// Inspect when an action score rises by replaying every keyboard prefix.
// For research only. Never run this quadratic check in the game.
#include "model44.hpp"
#include "rating.hpp"
#include <iostream>
using namespace chart_radar::v53;
int main() {
    size_t n;
    for(std::string id;std::cin>>id>>n;) {
        std::vector<fingers::RowHit> prefix;
        struct Event {double t; unsigned keys,scratch;};
        const std::vector<Event> empty;
        for(size_t j=0;j<n;++j) {
            int64_t us;unsigned keys;
            if(!(std::cin>>us>>keys))return 1;
            prefix.push_back({us*1.e-6,keys});
            const auto s=fingers::score(fingers::observe(prefix,Motion{},empty));
            std::cout<<id<<'\t'<<j<<'\t'<<us<<'\t'<<keys;
            for(int a=0;a<5;++a)std::cout<<'\t'<<s[a];
            std::cout<<'\n';
        }
    }
    return !std::cin.eof();
}
