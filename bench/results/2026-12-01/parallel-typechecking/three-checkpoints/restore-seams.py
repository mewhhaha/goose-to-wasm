#!/usr/bin/env python3
"""Measure restoring large-page coverage at the former worker launch boundary."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static int64_t reject_checker_worker(bool packet_read) {', '''static void restore_prepare_pages(GRef p, GRef c) {
    const char *mode = getenv("GOOSE_NATIVE_RESTORE_PREPARE_PAGES");
    if (!mode) return;
    bool full = !strcmp(mode, "full");
    SPARSE_REQUIRE(full || !strcmp(mode, "seam"));
    const int tables[] = {T_P_nodes, T_P_types, T_P_symbols, T_C_syntax_nodes,
                          T_C_effect_lists, T_C_return_root_lists};
    uint64_t start = delta_ns();
    size_t success = 0, rejected = 0;
    for (size_t i = 0; i < sizeof tables / sizeof *tables; ++i) {
        const int table = tables[i];
        HugeExtent current = huge_extent(p, c, table);
        if (!full) {
            const SparseBefore *launch = &sparse_before[table];
            GArray array = sparse_array((DeltaProgram *)g_address(p), (DeltaChecker *)g_address(c), table);
            uintptr_t seam = ((uintptr_t)array.data + (size_t)launch->array.len * launch->width)
                             & ~(uintptr_t)(huge_bytes - 1);
            if (seam < current.first || seam >= current.end) continue;
            current = (HugeExtent){seam, seam + huge_bytes};
        }
        for (uintptr_t at = current.first; at < current.end; at += huge_bytes) {
            if (madvise((void *)at, huge_bytes, MADV_COLLAPSE) == 0) ++success;
            else ++rejected;
        }
    }
    fprintf(stderr, "LIVE_PREP_HUGE_RESTORE %s %zu %zu %" PRIu64 "\\n",
            mode, success, rejected, delta_ns() - start);
    report_data_pages("prepare-restored", p, c);
}

static int64_t reject_checker_worker(bool packet_read) {''')
replace('''        stream_forget_map();
        peer_complete();''', '''        if (three_checkpoints && target == 1028544 && install_mode == 2)
            restore_prepare_pages(p, c);
        stream_forget_map();
        peer_complete();''')
args.output.write_text(source)
