#!/usr/bin/env python3
"""Bulk populate private pages before checking in the selected process."""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('plan', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--minimum', type=int, default=6, help="omit tables below this many changed pages")
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


data = json.loads(args.plan.read_text())
ranges = []
for spec in data['tables']:
    if spec['changed_pages'] >= args.minimum:
        for start, end in spec['spans']:
            ranges.append(f"    {{{spec['ordinal']}, {start}, {end}}}, /* {spec['table']} */")
assert ranges
text = Path(__file__).with_name("populate.c").read_text()
mark = 'static void populate_prefix_pages(void) {'
text = text.replace(mark, 'static const PopulateRange populate_ranges[] = {\n' + '\n'.join(ranges) +
                    '\n};\n\n' + mark)
point = '    size_t snapshot_batches, snapshot_polled;'
replace(point, point + '''
    uint64_t populate_ns;
    size_t populated_pages, populated_ranges;''')
point = 'static void native_start(GRef p_ref, GRef c_ref) {'
replace(point, text + '\n' + point)
point = '    kernel_dirty_pages = getenv("GOOSE_NATIVE_SOFT_DIRTY") != NULL;'
replace(point, point + f'''
    populate_in_parent = getenv("GOOSE_NATIVE_POPULATE_PARENT") != NULL;
    const char *populate = getenv("GOOSE_NATIVE_POPULATE");
    if (populate) {{
        if (!strcmp(populate, "nodes")) populate_plan = POPULATE_NODES;
        else if (!strcmp(populate, "all")) populate_plan = POPULATE_ALL;
        else abort();
        SPARSE_REQUIRE(!kernel_dirty_pages);
    }}''')
point = '    native_page = (size_t)page;'
replace(point, point + f"\n    SPARSE_REQUIRE(!populate_plan || native_page == {data['page']});")
point = '            native_track();'
replace(point, '            if (!populate_in_parent) populate_prefix_pages();\n' + point)
point = "        owner_enter('P');"
replace(point, '        if (populate_in_parent) populate_prefix_pages();\n' + point)
point = 'static void report_packet(void) {'
replace(point, point + '''
    if (populate_plan)
        fprintf(stderr, "NATIVE_POPULATE %" PRIu64 " %zu %zu\\n", native_shared->populate_ns,
                native_shared->populated_pages, native_shared->populated_ranges);''')
args.output.write_text(source)
