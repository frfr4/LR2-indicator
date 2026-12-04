#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>

namespace chart_radar::jackroles_local {
struct Block {
    size_t first, last;
    unsigned bit;
};
struct Onset {
    std::int64_t tick;
    unsigned keys;
};

// Source and target are distinct maximal same-lane runs, each of two or three attacks.
inline std::vector<unsigned> completed(const std::vector<Onset>& rows) {
    std::vector<std::vector<Block>> starts(rows.size());
    std::vector<Block> blocks;
    for (unsigned k = 0; k < 7; ++k) {
        const unsigned bit = 1u << k;
        size_t start = 0;
        for (size_t i = 0; i <= rows.size(); ++i) {
            if (i < rows.size() && (rows[i].keys & bit)) {
                if (!i || !(rows[i-1].keys & bit)) start = i;
            } else if (i && (rows[i-1].keys & bit) && (i-start == 2 || i-start == 3)) {
                const Block block{start,i-1,bit};
                blocks.push_back(block);
                if ((rows[start].keys & rows[start+1].keys) == bit) starts[start].push_back(block);
            }
        }
    }
    std::vector<unsigned> omit(rows.size());
    for (const Block& from : blocks) {
        for (size_t next = from.last; next <= from.last+1 && next < rows.size(); ++next) {
            const auto pause = rows[next].tick - rows[from.last].tick;
            if (pause * std::int64_t(from.last-from.first) >
                rows[from.last].tick - rows[from.first].tick) continue;
            for (const Block& to : starts[next]) {
                if (from.bit == to.bit || pause * std::int64_t(to.last-to.first) >
                    rows[to.last].tick - rows[to.first].tick) continue;
                for (size_t i = from.first+1; i <= from.last; ++i)
                    if ((rows[i-1].keys & rows[i].keys) == from.bit) omit[i] |= from.bit;
            }
        }
    }
    return omit;
}
}
