"""Count repeated inputs in serial traces, without assuming mapped outputs agree."""

import json
from pathlib import Path
import sys
from collections import Counter


def counts(root):
    kinds = iter((root / "kind.out").read_text().splitlines())
    summaries = Counter()
    for line in (root / "life.out").read_text().splitlines():
        _, phase, frame, summary, entries, scanned, kept = line.split()
        summaries["calls"] += 1
        summaries["scanned"] += int(scanned)
        summaries["empty_maps"] += int(entries) == 0
        seen = set()
        for i in range(int(kept)):
            _, q, f, kind, place, size, site = next(kinds).split()
            assert (phase, frame) == (q, f)
            summaries["kind_" + kind] += 1
            if kind == "1":
                summaries["single"] += size == "1"
                summaries["repeated_place_in_call"] += place in seen
                seen.add(place)
    assert next(kinds, None) is None
    return summaries


if __name__ == "__main__":
    print(json.dumps(counts(Path(sys.argv[1])), indent=2))
