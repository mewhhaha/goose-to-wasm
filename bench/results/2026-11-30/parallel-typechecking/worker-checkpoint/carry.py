#!/usr/bin/env python3
"""Carry audited canonical identities from one completed group to the next."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


mark = 'static OwnedMap alias_domain(int domain, const OwnerPair *pair, size_t n) {'
replace(mark, Path(__file__).with_name('carry.c').read_text() + '\n' + mark)
mark = '    bool *used = calloc(right + 1, sizeof *used);\n    assert(used);'
replace(mark, mark + '\n    seed_checkpoint_map(&m, domain, used);')
mark = '''        if (m->alias[local] >= 0 || used[prior])
            return false;'''
replace(mark, '''        if (m->alias[local] == prior + m->first) continue;
''' + mark)
mark = '''    for (int i = 0; i < O_COUNT; i++)
        native_maps[i] = alias_domain(i, pairs, count);'''
replace(mark, '''    open_checkpoint_map();
''' + mark + '''
    if (checkpoint_map_input) {
        assert(fgetc(checkpoint_map_input) == EOF);
        assert(fclose(checkpoint_map_input) == 0);
        checkpoint_map_input = NULL;
    }''')
mark = 'static void state_verify(GRef p, GRef c) {'
replace(mark, '''static void save_checkpoint_map(void) {
    const char *name = getenv("GOOSE_NATIVE_CHECKPOINT_SAVE");
    if (!name) return;
    SPARSE_REQUIRE(checkpoint_stop >= 0);
    FILE *f = fopen(name, "wb");
    SPARSE_REQUIRE(f != NULL);
    int64_t header[] = {CHECKPOINT_MAP_MAGIC, O_COUNT, checkpoint_root, checkpoint_stop};
    SPARSE_REQUIRE(fwrite(header, sizeof header, 1, f) == 1);
    for (int domain = 0; domain < O_COUNT; ++domain) {
        const OwnedMap *map = &native_maps[domain];
        int64_t count = carry_domain(domain) ? map->wlen - map->first : 0;
        int64_t run[] = {domain, map->first, count};
        SPARSE_REQUIRE(fwrite(run, sizeof run, 1, f) == 1);
        if (count > 0)
            SPARSE_REQUIRE(fwrite(map->alias, sizeof *map->alias, (size_t)count, f) == (size_t)count);
    }
    SPARSE_REQUIRE(fclose(f) == 0);
}

''' + mark)
mark = '    SPARSE_REQUIRE(!differing || getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") != NULL);'
replace(mark, '    if (!differing) save_checkpoint_map();\n' + mark)
args.output.write_text(s)
