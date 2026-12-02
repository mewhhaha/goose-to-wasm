#!/usr/bin/env python3
"""Size adjacent body checks under the same ordered expression frame."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median


def load(trace, names):
    stack, rows = [], {}
    with gzip.open(trace, "rt") as stream:
        for line in stream:
            stamp, tag, node, token, _, specs = map(int, line.split())
            if tag == 1:
                stack.append((node, token, stamp, specs))
            elif tag == 2:
                saved, old_token, start, before = stack.pop()
                assert (saved, old_token) == (node, token), line
                if not stack or stack[-1][0] != 299363 or not any(frame[0] == 226773 for frame in stack):
                    continue
                if node in names:
                    assert names[node] not in rows, line
                    rows[names[node]] = {
                        "start_ms": (start - stack[-1][2]) / 1e6,
                        "elapsed_ms": (stamp - start) / 1e6,
                        "specializations": specs - before,
                    }
    assert not stack
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", type=Path)
    parser.add_argument("traces", nargs="+", type=Path)
    args = parser.parse_args()
    names = {row["id"]: row["name"] for row in json.loads(args.names.read_text())}
    samples = {path.name: load(path, names) for path in args.traces}
    median_rows = {}
    targets = ("applicationExpression", "caseExpression", "blockExpression")
    totals = []
    for rows in samples.values():
        assert all(name in rows for name in (*targets, "lambdaExpression")), rows
        totals.append(sum(rows[name]["elapsed_ms"] for name in targets))
    for name in ("lambdaExpression", *targets):
        median_rows[name] = {field: median(row[name][field] for row in samples.values())
                             for field in ("start_ms", "elapsed_ms", "specializations")}
    print(json.dumps({"medians": median_rows, "siblings_ms": totals,
                      "siblings_median_ms": median(totals), "samples": samples}, indent=2))
