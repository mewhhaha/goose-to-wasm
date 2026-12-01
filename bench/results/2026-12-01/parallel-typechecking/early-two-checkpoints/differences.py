#!/usr/bin/env python3
"""Summarize early symbol and node-state mismatches before rejecting an audit."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = '''    if (memcmp(live_projected, reference, (size_t)serial.len * sizeof *reference) != 0) {
        int n = 0;'''
replacement = '''    if (memcmp(live_projected, reference, (size_t)serial.len * sizeof *reference) != 0) {
        if (trace_early_origin()) {
            prepare_node_differences(serial);
            prepare_symbol_differences(p, c);
            for (int table = 0; table < DELTA_TABLES; table++) {
                StateRows trial = state.rows[table];
                if (!trial.data || table == T_P_nodes || table == T_C_effect_table) continue;
                OwnerRows ordered = owner_table(p, c, table);
                size_t changes = 0;
                for (int64_t j = 0; trial.width == ordered.width && j < trial.len && j < ordered.len; j++)
                    changes += memcmp(trial.data + j * trial.width, ordered.data + j * ordered.width,
                                      (size_t)trial.width) != 0;
                if (changes || trial.len != ordered.len)
                    fprintf(stderr, "LIVE_EARLY_TABLE %d %" PRId64 " %" PRId64 " %zu\\n",
                            table, trial.len, ordered.len, changes);
            }
        }
        int n = 0;'''
assert source.count(anchor) == 1
args.output.write_text(source.replace(anchor, replacement))
