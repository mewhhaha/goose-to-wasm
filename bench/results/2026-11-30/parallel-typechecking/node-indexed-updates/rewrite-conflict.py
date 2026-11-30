#!/usr/bin/env python3
"""Inspect the fresh child IDs at the next ordered merge rejection."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1
    source = source.replace(old, new, 1)


mark = 'static void live_install_node_prefix(LiveNode *out,'
replace(mark, '''static void report_rewrite(const uint8_t *node, uint32_t pos, unsigned field,
                           int32_t old, int32_t prior, int32_t raw, int32_t mapped);

''' + mark)
replace('''                    if (f == LF_SYMBOL) report_binding(row, pos, mask, prior, raw, value);''',
        '''                    if (f == LF_SYMBOL) report_binding(row, pos, mask, prior, raw, value);
                    if (f >= LF_FIRST && f <= LF_THIRD)
                        report_rewrite(row, pos, f, old, prior, raw, value);''')
mark = 'static StateRows state_view(int table) {'
replace(mark, r'''static void report_rewrite_node(const char *label, const uint8_t *node) {
    fprintf(stderr, "LIVE_REWRITE_NODE %s %" PRId64 " %" PRId64, label,
            cell64(node, 0), cell64(node, 8));
    for (size_t field = 16; field < 64; field += 4)
        fprintf(stderr, " %d", cell32(node, field));
    fputc('\n', stderr);
}

static void report_rewrite(const uint8_t *node, uint32_t pos, unsigned field,
                           int32_t old, int32_t prior, int32_t raw, int32_t mapped) {
    OwnerRows ordered = owner_table(state.p, state.c, T_P_nodes);
    LiveAppends worker = live_appends(T_P_nodes);
    fprintf(stderr, "LIVE_REWRITE_CONFLICT %" PRIu32 " %u %d %d %d %d %" PRId64 "\n",
            pos, field, old, prior, raw, mapped, worker.first);
    report_rewrite_node("parent", node);
    if (prior >= 0 && prior < ordered.len)
        report_rewrite_node("ordered", owner_row(ordered, prior, 64));
    if (raw >= worker.first && raw < worker.len)
        report_rewrite_node("worker", live_append(worker, raw));
}

''' + mark)
args.output.write_text(source)
