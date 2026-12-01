#!/usr/bin/env python3
"""Compare worker body origins with both ordinary intervals."""
import argparse
from collections import Counter
import json
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("out", type=Path)
cli.add_argument("inputs", type=Path, nargs="+")
args = cli.parse_args()
results = []
for source in args.inputs:
    for row in json.loads(source.read_text())["rows"]:
        frames = {side: {} for side in ("I", "P", "W")}
        for line in row["trace"]:
            if not line.startswith("LIVE_BUILD_FRAME "):
                continue
            _, side, index, parent, fn, kind, offset, number, path = line.split(" ", 8)
            path = path.split("/compiler-goose/src/")[-1]
            if "/stdlib/" in path:
                path = "stdlib/" + path.split("/stdlib/", 1)[1]
            key = path, int(offset), int(kind), int(number)
            frames[side][int(index)] = int(parent), int(fn), key
        p = {
            side: Counter(key for _, _, key in values.values() if key[1] >= 0)
            for side, values in frames.items()
        }
        assert p["W"] and p["P"]
        extra = p["W"] - p["P"]
        repeated = extra & p["I"]
        roots = Counter()
        for i, (_, _, key) in frames["W"].items():
            if key[1] < 0 or key in p["P"]:
                continue
            root = i
            while (parent := frames["W"][root][0]) in frames["W"] and frames["W"][parent][2] not in p["P"]:
                assert parent < root
                root = parent
            roots[root] += 1
        subtrees = [
            dict(function=frames["W"][i][1], file=frames["W"][i][2][0],
                 line=frames["W"][i][2][3], count=count,
                 already_checked=frames["W"][i][2] in p["I"])
            for i, count in roots.most_common(32)
        ]
        results.append(dict(file=source.name, launch=row["call"],
                            frames={side: len(values) for side, values in frames.items()},
                            matched=sum((p["W"] & p["P"]).values()),
                            worker_excess=sum(extra.values()), worker_excess_repeated=sum(repeated.values()),
                            worker_only_subtrees=subtrees))
args.out.write_text(json.dumps(results,indent=2)+"\n")
