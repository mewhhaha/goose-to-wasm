#!/usr/bin/env python3
"""Move only parser arena page ranges selected by the independent profile."""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('profile', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--gap', type=int, default=8)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


profile = json.loads(args.profile.read_text())
rows = [(int(table), first, end)
        for table, data in profile['cuts']['demand'].items()
        for first, end in data['ranges'][str(args.gap)]['ranges']]
assert rows
replace('enum { PRIVATE_PREFIX_MAX = 12 };', f'enum {{ PRIVATE_PREFIX_MAX = {max(12, len(rows))} }};')

old = '''        unsigned char *copy = NULL;
        if (!private_copy_grain) {
            copy = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            SPARSE_REQUIRE(copy != MAP_FAILED);
            memcpy(copy, array.data, length);
            SPARSE_REQUIRE(madvise(array.data, length, MADV_DONTFORK) == 0);
        }
        private_prefix[private_prefix_count++] = (PrivatePrefix){array.data, copy, length};
        private_prefix_bytes += length;'''
replace('        SPARSE_REQUIRE(private_prefix_count < PRIVATE_PREFIX_MAX);\n' + old,
        '        private_parsed_add(array.data, length);')

mark = 'static void private_parsed_prepare(GRef program) {'
plans = '\n'.join(f'    {{{table}, {first}, {end}}},' for table, first, end in rows)
replace(mark, '''static void private_parsed_add(unsigned char *base, size_t length) {
    SPARSE_REQUIRE(private_prefix_count < PRIVATE_PREFIX_MAX);
    unsigned char *copy = NULL;
    if (!private_copy_grain) {
        copy = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED);
        memcpy(copy, base, length);
        SPARSE_REQUIRE(madvise(base, length, MADV_DONTFORK) == 0);
    }
    private_prefix[private_prefix_count++] = (PrivatePrefix){base, copy, length};
    private_prefix_bytes += length;
}

static const struct { size_t table, first, end; } private_plan[] = {
''' + plans + '''
};

''' + mark)
replace('    bool worker_copy = !strcmp(mode, "async");',
        '''    bool selective = !strcmp(mode, "select") || !strcmp(mode, "selectw");
    bool worker_copy = !strcmp(mode, "async") || !strcmp(mode, "selectw");''')
replace('    SPARSE_REQUIRE(inventory || nodes_only || worker_copy || chunk_copy || !strcmp(mode, "mutable"));',
        '    SPARSE_REQUIRE(inventory || nodes_only || selective || worker_copy || chunk_copy || !strcmp(mode, "mutable"));')
replace('    uint64_t start = delta_ns();\n    for (size_t i = 0; i < sizeof mutable / sizeof *mutable; i++) {',
        '''    uint64_t start = delta_ns();
    if (selective) {
        size_t page = (size_t)gs_page_size;
''' + f'        SPARSE_REQUIRE(page == {profile["page"]});' + '''
        for (size_t i = 0; i < sizeof private_plan / sizeof *private_plan; i++) {
            GArray array = sparse_array(p, NULL, private_plan[i].table);
            size_t first = private_plan[i].first, end = private_plan[i].end;
            size_t pages = private_parsed_extent(&array) / page;
            // The profile is a hint. Unselected pages keep the normal fork mapping.
            if (end > pages) end = pages;
            if (first < end) private_parsed_add(array.data + first * page, (end - first) * page);
        }
        private_prefix_prepare_ns = delta_ns() - start;
        return;
    }
    for (size_t i = 0; i < sizeof mutable / sizeof *mutable; i++) {''')
args.output.write_text(source)
