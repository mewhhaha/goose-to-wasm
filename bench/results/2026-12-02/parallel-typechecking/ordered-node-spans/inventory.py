#!/usr/bin/env python3
"""Locate contiguous checked-node writes and ID translations at ordered calls."""
from pathlib import Path
import sys


def inject(source, prefix):
    begin = source.index(f'static void {prefix}live_install_node_prefix(')
    end = source.index('    SPARSE_REQUIRE(data == end);', begin)
    function = source[begin:end]
    function = function.replace(
        '    for (int64_t i = 0; i < count; i++) {',
        '''    const bool inventory = getenv("GOOSE_BODY_SPAN_INVENTORY") != NULL;
    uint32_t previous = UINT32_MAX;
    uint32_t previous_page = UINT32_MAX;
    size_t contiguous = 0, pages = 0, drifts = 0, moves = 0, ready_pages = 0;
    bool ready = false;
    size_t masks[1 << 14] = {0};
    for (int64_t i = 0; i < count; i++) {''', 1)
    function = function.replace(
        '        while (changed) {',
        '''        if (inventory) {
            masks[changed]++;
            if (previous != UINT32_MAX && pos == previous + 1) contiguous++;
            previous = pos;
            if (pos / 64 != previous_page) {
                if (ready) ready_pages++;
                previous_page = pos / 64;
                pages++;
                ready = true;
            }
        }
        while (changed) {''', 1)
    function = function.replace(
        '                if (f == ',
        '                int64_t raw = value;\n                if (f == ', 1)
    check = '''                if (inventory) {
                    if (value != raw) { moves++; ready = false; }
                    if (prior != old) { drifts++; ready = false; }
                }
'''
    function = function.replace('                if (prior != old && prior != value)', check + '                if (prior != old && prior != value)')
    function += f'''    if (inventory) {{
        fprintf(stderr, "LIVE_BODY_PREFIX {prefix or 'pair'} %lld %zu %zu %zu %zu %zu\\n",
                (long long)count, contiguous, pages, ready_pages, moves, drifts);
        for (size_t mask = 1; mask < sizeof masks / sizeof masks[0]; mask++)
            if (masks[mask]) fprintf(stderr, "LIVE_BODY_MASK {prefix or 'pair'} %zu %zu\\n", mask, masks[mask]);
    }}
'''
    source = source[:begin] + function + source[end:]
    begin = source.index(f'static void {prefix}apply_node_plan(')
    end = source.index(f'\nstatic void {prefix}state_before_nodes', begin)
    function = source[begin:end]
    function = function.replace(
        '    for (int64_t i = map->first; i < map->wlen; ++i) {',
        '''    const bool inventory = getenv("GOOSE_BODY_SPAN_INVENTORY") != NULL;
    int64_t previous_target = -2, previous_source = -2;
    size_t runs = 0, rows = 0, identity = 0, identity_runs = 0;
    bool previous_identity = false;
    for (int64_t i = map->first; i < map->wlen; ++i) {''', 1)
    old = f'            {prefix}live_projected[target] = {prefix}live_move_node(row, tags[i - map->first]);'
    assert function.count(old) == 1
    function = function.replace(old, f'''            {prefix}LiveNode moved = {prefix}live_move_node(row, tags[i - map->first]);
            if (inventory) {{
                const bool adjacent = i == previous_source + 1 && target == previous_target + 1;
                const bool stable = memcmp(&row, &moved, sizeof row) == 0;
                runs += !adjacent;
                rows++;
                identity += stable;
                identity_runs += stable && (!adjacent || !previous_identity);
                previous_source = i;
                previous_target = target;
                previous_identity = stable;
            }}
            {prefix}live_projected[target] = moved;''')
    function = function.replace('    fprintf(stderr,', f'''    if (inventory)
        fprintf(stderr, "LIVE_BODY_APPEND {prefix or 'pair'} %zu %zu %zu %zu\\n",
                rows, runs, identity, identity_runs);
    fprintf(stderr,''', 1)
    return source[:begin] + function + source[end:]


source = Path(sys.argv[1]).read_text()
for namespace in ('', 'first_'):
    source = inject(source, namespace)
Path(sys.argv[2]).write_text(source)
