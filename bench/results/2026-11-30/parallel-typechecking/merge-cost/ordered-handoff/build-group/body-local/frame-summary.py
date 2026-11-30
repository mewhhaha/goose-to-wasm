#!/usr/bin/env python3
"""Compare build frame origins across the ordered call and its descendant."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
counts = {"P": Counter(), "W": Counter()}
worker_frames = {}
unknown = Counter()
with gzip.open(args.trace, "rt") as source:
    for line in source:
        if not line.startswith("LIVE_BUILD_FRAME "):
            continue
        _, side, index, parent, function, kind, offset, number, path = line.rstrip("\n").split(" ", 8)
        if int(offset) < 0:
            unknown[side] += 1
            continue
        if "/compiler-goose/src/" in path:
            path = path.split("/compiler-goose/src/", 1)[1]
        elif "/stdlib/" in path:
            path = "stdlib/" + path.split("/stdlib/", 1)[1]
        key = (path, int(offset), int(kind), int(number))
        counts[side][key] += 1
        if side == "W":
            worker_frames[int(index)] = (int(parent), int(function), key)

assert counts["P"] and counts["W"]
matched = counts["P"] & counts["W"]
worker_more = counts["W"] - counts["P"]
ordered_more = counts["P"] - counts["W"]
files = Counter()
for origin, count in worker_more.items():
    files[origin[0]] += count
# Follow the worker's actual need-frame parent chain. Only declarations
# entirely absent from the serial group count toward this subtree measure.
subtrees = Counter()
for index, (_, _, origin) in worker_frames.items():
    if origin in counts["P"]:
        continue
    root = index
    parent = worker_frames[root][0]
    while parent in worker_frames and worker_frames[parent][2] not in counts["P"]:
        assert parent < root
        root = parent
        parent = worker_frames[root][0]
    subtrees[root] += 1

result = {
    "identified": {side: sum(rows.values()) for side, rows in counts.items()},
    "synthetic_position": dict(unknown),
    "shared_origin_entries": sum(matched.values()),
    "more_in_worker": sum(worker_more.values()),
    "more_in_ordered": sum(ordered_more.values()),
    "worker_excess_by_source": files.most_common(),
    "worker_only_subtrees": [
        {"function": worker_frames[root][1], "file": worker_frames[root][2][0],
         "line": worker_frames[root][2][3], "entries": count}
        for root, count in subtrees.most_common()
    ],
    "worker_excess_by_origin": [
        {"file": source, "offset": offset, "kind": kind, "line": line, "count": count}
        for (source, offset, kind, line), count in worker_more.most_common()
    ],
}
args.output.write_text(json.dumps(result, indent=2) + "\n")
