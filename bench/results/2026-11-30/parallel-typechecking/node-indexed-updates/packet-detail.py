#!/usr/bin/env python3
"""Report prefix and appendix bytes by native packet table."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()

marker = 'static void report_packet(void) {'
assert source.count(marker) == 1
source = source.replace(marker, marker + '''
    if (getenv("GOOSE_NATIVE_PACKET_DETAIL")) {
        for (size_t i = 0; i < DELTA_TABLES; i++) {
            if (sparse_policy[i] != SPARSE_ROWS) continue;
            const SparseDiff *entry = &native_shared->tables[i];
            int64_t extra = entry->worker_len - sparse_before[i].array.len;
            SPARSE_REQUIRE(extra >= 0 && entry->appended >= entry->mutations);
            size_t updates = entry->appended - entry->mutations;
            if (updates || extra)
                fprintf(stderr, "LIVE_PACKET_TABLE %zu %zu %" PRId64 " %" PRId64 "\\n",
                        i, updates, extra, entry->width);
        }
    }''', 1)
args.output.write_text(source)
