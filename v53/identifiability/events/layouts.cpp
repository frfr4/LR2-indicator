// Fixed turntable and whole-deck reflection, using the deployed S finger maps.
#include "hands_s.hpp"
#include <iostream>
#include <stdexcept>
#include <string>

namespace fingering = chart_radar::v53::fingering;

struct Hands {
    unsigned left, right;
    bool leftDeck, rightDeck;
};

static Hands place(unsigned mask, const fingering::Map& map, bool rightDeck) {
    const auto* hands = map.hand[mask & 127u];
    const bool scratch = mask & 128u;
    if (rightDeck) return {hands[1], hands[0], false, scratch};
    return {hands[0], hands[1], scratch, false};
}

int main() {
    unsigned tests = 0, fixedMirrorDifferences = 0;
    for (const std::string order : fingering::orders) {
        const std::string reverse(order.rbegin(),order.rend());
        for (const bool controller : {false,true}) {
            const fingering::Map base("1234567",controller);
            const fingering::Map original(order.c_str(),controller);
            const fingering::Map fixed(reverse.c_str(),controller);
            const fingering::Map reflected(reverse.c_str(),controller,true);
            for (unsigned mask = 0; mask < 256; ++mask) {
                unsigned physical = mask & 128u;
                for (unsigned slot = 0; slot < 7; ++slot)
                    if (mask & (1u << (order[slot]-'1'))) physical |= 1u << slot;
                const auto a = place(mask,original,false);
                const auto b = place(physical,base,false);
                const auto c = place(mask,reflected,true);
                const auto d = place(mask,fixed,false);
                if (a.left != b.left || a.right != b.right || a.leftDeck != b.leftDeck ||
                    a.rightDeck != b.rightDeck || a.left != c.right || a.right != c.left ||
                    a.leftDeck != c.rightDeck || a.rightDeck != c.leftDeck)
                    throw std::runtime_error("lane or hand/deck reflection mismatch");
                if (c.left != d.left || c.right != d.right || c.leftDeck != d.leftDeck ||
                    c.rightDeck != d.rightDeck) ++fixedMirrorDifferences;
                ++tests;
            }
        }
    }
    if (!fixedMirrorDifferences) return 1;
    std::cout << "{\"mask_device_layout_checks\":" << tests
              << ",\"fixed_and_whole_mirrors_differ\":" << fixedMirrorDifferences << "}\n";
}
