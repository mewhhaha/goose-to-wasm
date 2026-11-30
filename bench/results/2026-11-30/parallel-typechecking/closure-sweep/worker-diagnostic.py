#!/usr/bin/env python3
"""Record the diagnostics that make a speculative worker ineligible."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
code = args.source.read_text()
anchor = '            _exit(83);'
assert code.count(anchor) == 1
code = code.replace(anchor, '''
            if (i == T_P_messages) {
                OwnerRows diagnostics = owner_table(p_ref, c_ref, T_P_diagnostics);
                OwnerRows messages = owner_table(p_ref, c_ref, T_P_messages);
                int64_t first = sparse_before[T_P_diagnostics].array.len;
                for (int64_t j = first; j < diagnostics.len; j++) {
                    const uint8_t *item = owner_row(diagnostics, j, 64);
                    int64_t addr = cell64(item, 40), bytes = cell64(item, 48);
                    SPARSE_REQUIRE(addr >= 0 && bytes >= 0 && bytes <= messages.len - addr);
                    fprintf(stderr, "NATIVE_WORKER_DIAGNOSTIC %" PRId64 " %" PRId64
                            " %" PRId64 " %" PRId64 " %" PRId64 " ",
                            cell64(item, 0), cell64(item, 8), cell64(item, 16),
                            cell64(item, 24), cell64(item, 32));
                    for (int64_t k = 0; k < bytes; k++) fprintf(stderr, "%02x", messages.data[addr + k]);
                    fputc('\\n', stderr);
                }
            }
''' + anchor)
args.output.write_text(code)
