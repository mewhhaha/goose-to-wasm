#!/usr/bin/env python3
"""Trace body durations and matches between complete and prepare."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()

needle = '        fprintf(stderr, "LIVE_COMPLETE_COMPOSED_EVENTS %zu\\n", complete_count);'
assert source.count(needle) == 1
source = source.replace(needle, needle + '''
        if (profile_worker_overlap) {
            const OwnedTape *prior = &complete_accepted_owners->side[WORKER];
            const OwnedTape *worker = &owned->side[WORKER];
            report_overlap_tape(prior, "complete", owned->base[O_NODES], p, c);
            for (size_t i = 0; i < complete_count; i++) {
                const OwnerPair *pair = &complete_pairs[i];
                if (prior->events[pair->prior].category == 1 &&
                    worker->events[pair->worker].category == 1)
                    fprintf(stderr, "LIVE_COMPLETE_OVERLAP %d %d\\n", pair->prior, pair->worker);
            }
        }
''')
args.output.write_text(source)
