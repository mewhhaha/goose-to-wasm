#!/usr/bin/env python3
"""Keep the coordinator's enclosing exit stack when importing a checkpoint."""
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


mark = '    for (size_t i = 0; i < DELTA_TABLES; i++) {\n        const SparseBefore *before = &sparse_before[i];'
replace(mark, '''    if (checkpoint_stop >= 0) {
        for (size_t i = 0; i < DELTA_TABLES; ++i) {
            if (sparse_policy[i] != SPARSE_GUARD) continue;
            int64_t before = sparse_before[i].array.len, now = sparse_array(p, c, i).len;
            if (before != now)
                fprintf(stderr, "LIVE_CHECKPOINT_GUARD %zu %" PRId64 " %" PRId64 "\\n", i, before, now);
        }
    }
''' + mark)
mark = '        if (policy == SPARSE_CACHE) continue;'
replace(mark, '''        if (checkpoint_stop >= 0 && i == T_C_exit_work) {
            // Pending exits of the enclosing ordered check stay in that check.
            diff->worker_len = before->array.len;
            continue;
        }
''' + mark)
args.output.write_text(s)
