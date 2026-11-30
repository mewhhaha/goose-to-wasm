#!/usr/bin/env python3
"""Save just the root and effect inputs and projections at the second join."""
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


replace('static void state_project(void) {', '''static const int dependency_tables[] = {
    T_C_roots, T_C_root_nodes, T_C_root_symbols, T_C_effects, T_C_effect_lists,
    T_C_return_roots, T_C_return_root_lists, T_C_need_frames, T_C_need_edges,
};

static void dump_dependencies(const char *phase, GRef p, GRef c, bool projected) {
    const char *path = getenv("GOOSE_NATIVE_CHECKPOINT_DUMP");
    if (!path || stream_stage != 1) return;
    char name[4096];
    int n = snprintf(name, sizeof name, "%s/%s.dat", path, phase);
    SPARSE_REQUIRE(n > 0 && n < (int)sizeof name);
    FILE *f = fopen(name, "wb");
    SPARSE_REQUIRE(f);
    for (size_t i = 0; i < sizeof dependency_tables / sizeof *dependency_tables; ++i) {
        int table = dependency_tables[i];
        OwnerRows current = owner_table(p, c, table);
        StateRows row = projected ? state_view(table) : (StateRows){(uint8_t *)current.data, current.len, current.width};
        int64_t head[] = {table, row.len, row.width};
        SPARSE_REQUIRE(fwrite(head, sizeof head, 1, f) == 1);
        size_t bytes = (size_t)row.len * (size_t)row.width;
        if (bytes) SPARSE_REQUIRE(fwrite(row.data, bytes, 1, f) == 1);
    }
    SPARSE_REQUIRE(fclose(f) == 0);
}

static void state_project(void) {''')
replace('    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++)\n        state_merge_plain(domains[i].table, domains[i].domain);', '''    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++)
        state_merge_plain(domains[i].table, domains[i].domain);
    dump_dependencies("projected", state.p, state.c, true);''')
replace('            state_begin(p, c);\n            live_project_nodes(p, c);', '''            dump_dependencies("input", p, c, false);
            state_begin(p, c);
            live_project_nodes(p, c);''')
replace('            live_verify_nodes(p, c);\n            state_verify(p, c);', '''            dump_dependencies("ordered", p, c, false);
            live_verify_nodes(p, c);
            state_verify(p, c);''')
args.output.write_text(s)
