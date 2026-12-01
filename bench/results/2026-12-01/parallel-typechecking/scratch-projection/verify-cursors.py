#!/usr/bin/env python3
"""Check scratch subsequences against independently recorded event cursors."""
import argparse
import gzip
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('trace', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    plans = json.loads(args.plan.read_text())
    events = {int(fn): ([], []) for fn in plans}
    with gzip.open(args.trace, 'rt') as raw:
        for line in raw:
            if not line.startswith('LIVE_SCRATCH_EVENT '):
                continue
            role, fn, index, category, node, first, last, next_, *cursors = map(int, line.split()[1:])
            if fn not in events:
                continue
            rows = events[fn][role]
            assert index == len(rows) and len(cursors) == 44
            rows.append(((category, first, last, next_), cursors))
    info = {}
    seen_at = (28, 29)
    for fn, (sender, receiver) in events.items():
        assert sender and receiver
        skipped = set(plans[str(fn)]['skipped'])
        first_differing_event = None
        for i, ((a, left), (b, right)) in enumerate(zip(sender, receiver, strict=True)):
            assert a == b
            for field in seen_at:
                if left[field] != right[field] and first_differing_event is None:
                    first_differing_event = i
                left[field] -= sum(slot < left[field] for slot in skipped)
            assert left == right, (fn, i, left, right)
        info[fn] = dict(events=len(sender), first_raw_scratch_difference=first_differing_event,
                        removed_sender_rows=len(skipped), all_projected_cursors_match=True)
    args.output.write_text(json.dumps(info, indent=2) + '\n')


if __name__ == '__main__':
    main()
