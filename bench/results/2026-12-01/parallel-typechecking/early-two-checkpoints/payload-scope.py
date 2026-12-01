#!/usr/bin/env python3
"""Check the duplicate payload producer under its ordered entry root view."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old[:120]}')
    source = source.replace(old, new)


replace('    int64_t ordered, worker;\n} PayloadRoot;', '    int64_t ordered, worker, rebuilt;\n} PayloadRoot;')
replace('''    bool *used = live_prior_usage(map);
    live_alias(map, used, worker, ordered);
    free(used);
    fprintf(stderr, "LIVE_PAYLOAD_ROOT_VERIFIED %" PRId64 " %" PRId64 "\\n", worker, ordered);''', r'''    const int64_t rebuilt = payload_root->rebuilt;
    SPARSE_REQUIRE(rebuilt > worker && rebuilt < map->wlen &&
                   !memcmp(a, live_append(live_appends(T_C_roots), rebuilt), sizeof payload_root->row));
    for (int64_t i = map->first; i < map->wlen; i++)
        SPARSE_REQUIRE(map->alias[i - map->first] != ordered || i == worker || i == rebuilt);
    SPARSE_REQUIRE(map->alias[worker - map->first] < 0 || map->alias[worker - map->first] == ordered);
    SPARSE_REQUIRE(map->alias[rebuilt - map->first] < 0 || map->alias[rebuilt - map->first] == ordered);
    // These are two checked versions of the same stable list node.
    map->alias[worker - map->first] = map->alias[rebuilt - map->first] = ordered;
    fprintf(stderr, "LIVE_PAYLOAD_ROOT_VERIFIED %" PRId64 " %" PRId64 " %" PRId64 "\n",
            worker, ordered, rebuilt);''')
replace('''    if (!payload_root || stream_stage != 0 || !((owned_side == PREDECESSOR && tag == 2 && fn == PAYLOAD_REMEMBER) ||
                                               (owned_side == WORKER && tag == 1 && fn == PAYLOAD_RELEASE))) return;''', '''    if (!payload_root || stream_stage != 0 ||
        !((owned_side == PREDECESSOR && tag == 2 && fn == PAYLOAD_REMEMBER) ||
          (owned_side == WORKER && ((tag == 1 && fn == PAYLOAD_RELEASE) ||
                                   (fn == PAYLOAD_REMEMBER && (tag == 1 || tag == 2)))))) return;''')
replace('''    SPARSE_REQUIRE(current < 0 && payload_root->worker == -1);
    const uint64_t start = delta_ns();''',r'''    if (fn == PAYLOAD_REMEMBER) {
        SPARSE_REQUIRE(payload_root->worker >= 0 && payload_root->rebuilt == -1);
        uint8_t *head = (uint8_t *)owner_row(heads, slot, 4);
        if (tag == 1) {
            SPARSE_REQUIRE(current == payload_root->worker);
            int32_t empty = -1;
            memcpy(head, &empty, sizeof empty);
        } else {
            SPARSE_REQUIRE(current > payload_root->worker &&
                           !memcmp(owner_row(roots, current, 16), payload_root->row,
                                   sizeof payload_root->row));
            payload_root->rebuilt = current;
        }
        fprintf(stderr, "LIVE_PAYLOAD_ROOT_PRODUCER %" PRId64 " %d\n", tag, current);
        return;
    }
    SPARSE_REQUIRE(current < 0 && payload_root->worker == -1);
    const uint64_t start = delta_ns();''')
replace('            payload_root->ordered = payload_root->worker = -1;',
        '            payload_root->ordered = payload_root->worker = payload_root->rebuilt = -1;')
args.output.write_text(source)
