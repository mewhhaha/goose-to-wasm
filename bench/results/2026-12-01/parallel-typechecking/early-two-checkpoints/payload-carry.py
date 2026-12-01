#!/usr/bin/env python3
"""Carry the already verified payload-root equivalence into checkpoint two."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '''        memcpy(map->alias, before.alias, count * sizeof *map->alias);
        checkpoint_seeded[domain] = count;
        for (size_t i = 0; i < count; ++i) {
            int64_t pos = map->alias[i];
            assert(pos >= map->first && pos < map->plen && !used[pos - map->first]);
            used[pos - map->first] = true;
        }'''
replacement = '''        memcpy(map->alias, before.alias, count * sizeof *map->alias);
        checkpoint_seeded[domain] = count;
        for (size_t i = 0; i < count; ++i) {
            int64_t pos = map->alias[i];
            assert(pos >= map->first && pos < map->plen);
            if (used[pos - map->first]) {
                assert(domain == O_ROOTS && payload_root && pos == payload_root->ordered &&
                       (int64_t)i + map->first == payload_root->rebuilt &&
                       payload_root->worker >= map->first && payload_root->worker < payload_root->rebuilt &&
                       map->alias[payload_root->worker - map->first] == pos);
                fprintf(stderr, "LIVE_PAYLOAD_ROOT_CARRIED %" PRId64 "\\n", pos);
            }
            used[pos - map->first] = true;
        }'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
