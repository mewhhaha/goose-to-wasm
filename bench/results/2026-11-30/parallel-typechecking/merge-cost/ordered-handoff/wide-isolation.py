#!/usr/bin/env python3
"""Extend worker-only mapping copies to the four next largest write cohorts."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('enum { copy_jobs = 4, copy_limit = copy_jobs + HUGE_TABLE_COUNT };', '''static const int isolate_extra_tables[] = {
    T_C_effect_lists, T_C_node_nonnegative, T_C_root_nodes, T_C_reparse_body_tok,
};
enum {
    isolate_extra_count = sizeof isolate_extra_tables / sizeof *isolate_extra_tables,
    copy_jobs = 4,
    copy_limit = copy_jobs + HUGE_TABLE_COUNT + isolate_extra_count,
};''')
replace('''    size_t n = 0;
    uint64_t start = delta_ns();
    for (size_t table = 0; table < HUGE_TABLE_COUNT; ++table) {''', '''    size_t n = 0;
    uint64_t start = delta_ns();
    bool extra = keep && getenv("GOOSE_NATIVE_WORKER_ISOLATE_EXTRA");
    for (size_t table = 0; table < HUGE_TABLE_COUNT; ++table) {''')
replace('size_t parts = table == 0 && windows >= copy_jobs ? copy_jobs : 1;', '''size_t node_parts = extra ? copy_jobs - 1 : copy_jobs;
        size_t parts = table == 0 && windows >= node_parts ? node_parts : 1;''')
replace('''    for (size_t i = 1; i < n; ++i)
        started[i] = pthread_create(&workers[i], NULL, copy_worker_extent, &tasks[i]) == 0;''', '''    if (extra) {
        for (size_t i = 0; i < isolate_extra_count; ++i) {
            int table = isolate_extra_tables[i];
            const SparseBefore *meta = &sparse_before[table];
            const GArray *a = &meta->array;
            if (!a->region || !meta->watch || a->data != a->region->base || a->data != a->region->entry)
                continue;
            uintptr_t first = (uintptr_t)a->data;
            if (first % native_page) continue;
            size_t bytes = ((size_t)meta->watch * (size_t)meta->width) & ~(native_page - 1);
            if (!bytes) continue;
            tasks[n++] = (WorkerCopy){.extent = {first, first + bytes}, .keep_mapping = true};
            fprintf(stderr, "LIVE_ISOLATED_EXTRA %d %zu\\n", table, bytes);
        }
        SPARSE_REQUIRE(n <= copy_limit);
    }
    for (size_t i = 1; i < n; ++i)
        started[i] = pthread_create(&workers[i], NULL, copy_worker_extent, &tasks[i]) == 0;''')
args.output.write_text(source)
