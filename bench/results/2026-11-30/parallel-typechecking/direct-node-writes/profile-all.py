#!/usr/bin/env python3
"""Measure selected parsed and checker arrays from globals to ordered demand."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('static void split_end(void);', 'static void split_end(void);\nstatic void profile_checker_ref(GRef);')
replace('g_s15884.f104=g_v880;\nsplit_launch(4, g_s9647);',
        'g_s15884.f104=g_v880;\nprofile_checker_ref(g_ref(&g_s15884));\nsplit_launch(4, g_s9647);')
replace('''static PrivatePrefix profile_before[PRIVATE_PREFIX_MAX];
static size_t profile_tables[PRIVATE_PREFIX_MAX], profile_count;''',
        '''static PrivatePrefix profile_before[DELTA_TABLES];
static size_t profile_tables[DELTA_TABLES], profile_count;
static GRef profile_checker;

static void profile_checker_ref(GRef checker) {
    if (getenv("GOOSE_NATIVE_PRIVATE_PROFILE")) profile_checker = checker;
}''')
start = source.index('    const size_t tables[] = {T_P_nodes', source.index('static void profile_parsed_start('))
end = source.index('    }\n}\n\nstatic void profile_parsed_cut', start)
source = source[:start] + '''    const DeltaChecker *c = profile_checker ? (const DeltaChecker *)g_address(profile_checker) : NULL;
    const size_t table_count = c ? DELTA_TABLES : DELTA_COUNT(delta_model);
    for (size_t table = 0; table < table_count; table++) {
        GArray a = sparse_array(p, c, table);
        GRegion *r = a.region;
        if (!r || !r->base || a.len <= 0 || r->width <= 0) continue;
        if (a.data != r->base || r->entry != r->base) {
            fprintf(stderr, "NATIVE_PARSE_PROFILE_SKIP %zu\\n", table);
            continue;
        }
        size_t nbytes = private_parsed_extent(&a);
        if (!nbytes) continue;
        unsigned char *copy = mmap(NULL, nbytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED && profile_count < DELTA_TABLES);
        memcpy(copy, a.data, nbytes);
        profile_tables[profile_count] = table;
        profile_before[profile_count++] = (PrivatePrefix){a.data, copy, nbytes};
''' + source[end:]
source = source.replace('"NATIVE_PARSE_PROFILE_SKIP %zu\n"', '"NATIVE_PARSE_PROFILE_SKIP %zu\\n"')
args.output.write_text(source)
