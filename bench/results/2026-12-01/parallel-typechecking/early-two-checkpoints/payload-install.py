#!/usr/bin/env python3
"""Install the audited intermediate launch after validating its root receipt."""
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


start = source.index('static void alias_payload_root(void) {')
end = source.index('\nstatic void state_complete_maps(void) {', start)
source = source[:start] + r'''static bool alias_payload_root(void) {
    if (!payload_root || stream_stage != 0) return true;
    OwnedMap *map = &native_maps[O_ROOTS];
    const int64_t ordered = payload_root->ordered, worker = payload_root->worker;
    const int64_t rebuilt = payload_root->rebuilt;
    if (worker < map->first || worker >= map->wlen || rebuilt <= worker || rebuilt >= map->wlen ||
        ordered < map->first || ordered >= map->plen) return false;
    const LiveAppends work = live_appends(T_C_roots);
    const uint8_t *a = live_append(work, worker);
    const uint8_t *b = owner_row(state.before[T_C_roots], ordered, 16);
    int32_t expected[4];
    memcpy(expected, payload_root->row, sizeof expected);
    if (getenv("GOOSE_NATIVE_PAYLOAD_FIRST_MISS")) expected[2] ^= 1;
    if (memcmp(a, expected, sizeof expected) || memcmp(a, b, sizeof expected) ||
        memcmp(a, live_append(work, rebuilt), sizeof expected)) return false;
    for (int64_t i = map->first; i < map->wlen; i++)
        if (map->alias[i - map->first] == ordered && i != worker && i != rebuilt) return false;
    if ((map->alias[worker - map->first] >= 0 && map->alias[worker - map->first] != ordered) ||
        (map->alias[rebuilt - map->first] >= 0 && map->alias[rebuilt - map->first] != ordered)) return false;
    map->alias[worker - map->first] = map->alias[rebuilt - map->first] = ordered;
    fprintf(stderr, "LIVE_PAYLOAD_ROOT_VERIFIED %" PRId64 " %" PRId64 " %" PRId64 "\n",
            worker, ordered, rebuilt);
    return true;
}
''' + source[end:]
replace('static void state_complete_maps(void) {\n    alias_payload_root();', 'static void state_complete_maps(void) {')
replace('''    SPARSE_REQUIRE(appends.width == sizeof(LiveNode) && prior.width == sizeof(LiveNode));
    uint64_t t0''', r'''    SPARSE_REQUIRE(appends.width == sizeof(LiveNode) && prior.width == sizeof(LiveNode));
    if (!alias_payload_root()) {
        fputs("LIVE_PAYLOAD_ROOT_REJECT\n", stderr);
        return false;
    }
    uint64_t t0''')
replace('''                    fputs("LIVE_EXPANSION_LEDGER_REJECT\\n", stderr);
                    return reject_checker_worker(true);''', '''                    if (!payload_root || track_expansion_clones)
                        fputs("LIVE_EXPANSION_LEDGER_REJECT\\n", stderr);
                    return reject_checker_worker(true);''')
replace('''            SPARSE_REQUIRE(node == 9721 && install_mode == 1 && !independent_complete &&''',
        '''            SPARSE_REQUIRE(node == 9721 && install_mode && !independent_complete &&''')
args.output.write_text(source)
