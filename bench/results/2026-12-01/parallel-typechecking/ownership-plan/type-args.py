#!/usr/bin/env python3
"""Verify detached type arguments adjacent to matched allocations in one body."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """                                  const uint8_t *eligible, int64_t *inverse,""",
    """                                  const int32_t *eligible, int64_t *inverse,""",
)
replace(
    """    uint8_t *eligible = calloc(count + 1, 1);
    uint8_t *saved = malloc(bytes + 1);""",
    """    int32_t *eligible = calloc(count + 1, sizeof *eligible);
    uint8_t *saved = malloc(bytes + 1);""",
)
replace(
    """            memset(eligible + first - map->cut, 1, (size_t)(end - first));""",
    """            for (int64_t id = first; id < end; ++id) eligible[id - map->cut] = i + 1;""",
)
replace(
    """    fprintf(stderr, "LIVE_BUILD_ALLOC_REUSE %zu %zu %zu\\n", checked_owners, seeds, aliases);""",
    """    size_t detached = 0;
    for (size_t i = 1; i < count; ++i) {
        const uint8_t *row = saved + i * sizeof(LiveNode);
        if (!eligible[i] || map->forward[i] >= 0 || map->blocked[i] ||
            cell32(row, 16) != 49 /* N_TYPE_ARG */ || eligible[i - 1] != eligible[i])
            continue;
        const int64_t before = map->forward[i - 1];
        const int64_t dst = before + 1;
        if (before < 0 || dst >= map->prior || inverse[dst] >= 0) continue;
        LiveNode rebased;
        memcpy(&rebased, row, sizeof rebased);
        if (!rebase_build_node(&rebased, build_tail_tags[i])) continue;
        if (memcmp(&rebased, owner_row(ordered, dst, sizeof rebased), sizeof rebased)) continue;
        map->forward[i] = dst;
        inverse[dst] = (int64_t)i;
        queue[aliases++] = (int64_t)i;
        detached++;
        fprintf(stderr, "LIVE_BUILD_ALLOC_TYPE_ARGUMENT %" PRId64 " %" PRId64 " %"
                PRId32 "\\n", map->cut + (int64_t)i, dst, rebased.token);
    }
    fprintf(stderr, "LIVE_BUILD_ALLOC_REUSE %zu %zu %zu %zu\\n",
            checked_owners, seeds, aliases, detached);""",
)
args.output.write_text(source)
