#!/usr/bin/env python3
"""Compare persistent root lists in their observed order across ID spaces."""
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


replace('static void state_verify(GRef p, GRef c) {', '''static void verify_root_lists(GRef p, GRef c) {
    StateRows projected = state_view(T_C_roots);
    OwnerRows ordered = owner_table(p, c, T_C_roots);
    const int indexes[] = {T_C_root_nodes, T_C_root_symbols};
    size_t lists = 0, roots = 0;
    for (size_t i = 0; i < sizeof indexes / sizeof *indexes; ++i) {
        StateRows a = state_view(indexes[i]);
        OwnerRows b = owner_table(p, c, indexes[i]);
        SPARSE_REQUIRE(a.len == b.len && a.width == 4 && b.width == 4);
        for (int64_t k = 0; k < a.len; ++k) {
            int32_t x = cell32(a.data + k * 4, 0), y = cell32(owner_row(b, k, 4), 0);
            if (x != -1) lists++;
            while (x >= 0 && y >= 0) {
                SPARSE_REQUIRE(x < projected.len && y < ordered.len);
                const uint8_t *l = projected.data + (size_t)x * 16;
                const uint8_t *r = owner_row(ordered, y, 16);
                if (memcmp(l + 4, r + 4, 8)) break;
                int32_t nx = cell32(l, 12), ny = cell32(r, 12);
                SPARSE_REQUIRE(nx < x && ny < y);
                x = nx;
                y = ny;
                roots++;
            }
            if (x != -1 || y != -1) {
                fprintf(stderr, "LIVE_ORDERED_ROOT_MISMATCH %d %" PRId64 " %d %d\\n",
                        indexes[i], k, x, y);
                abort();
            }
        }
    }
    fprintf(stderr, "LIVE_ORDERED_ROOTS_VERIFIED %zu %zu %" PRId64 " %" PRId64 "\\n",
            lists, roots, projected.len, ordered.len);
}

static void state_verify(GRef p, GRef c) {''')
replace('''    size_t exact = 0, differing = 0;
    uint64_t start = delta_ns();''', '''    size_t exact = 0, differing = 0;
    uint64_t start = delta_ns();
    bool compare_root_lists = stream_stage == 1 && root_scope_count &&
                              getenv("GOOSE_NATIVE_CHECKPOINT_ROOT_AUDIT");
    if (compare_root_lists) verify_root_lists(p, c);''')
replace('''        if (!trial.data || table == T_P_nodes || table == T_C_effect_table) continue;
        OwnerRows serial''', '''        if (!trial.data || table == T_P_nodes || table == T_C_effect_table) continue;
        if (compare_root_lists && (table == T_C_roots ||
            table == T_C_root_nodes || table == T_C_root_symbols))
            continue;
        OwnerRows serial''')
args.output.write_text(s)
