#!/usr/bin/env python3
"""Compare the ordered and installed Blot2 state at the build boundary."""
import argparse
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("ordered", type=Path)
parser.add_argument("installed", type=Path)
args = parser.parse_args()


def read(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as stream:
            return json.load(stream)
    return json.loads(path.read_text())


def table_fingerprints(row):
    tables = {}
    for line in row["build_trace"]:
        if line.startswith("LIVE_BUILD_STATE "):
            _, table, length, width, digest = line.split()
            index = int(table)
            assert index not in tables
            tables[index] = (int(length), int(width), digest)
    assert sorted(tables) == list(range(95))
    return tables


ordered = read(args.ordered)
installed = read(args.installed)
assert ordered["expected"] == installed["expected"]
reference = ordered["expected"]
seen = set()
for left, right in zip(ordered["rows"], installed["rows"], strict=True):
    key = (left["arm"], left["jobs"], left["kind"])
    assert key == (right["arm"], right["jobs"], right["kind"]) and key not in seen
    seen.add(key)
    for row in (left, right):
        assert row["success"] and row["returncode"] == 0
        assert row["output"] == reference[row["kind"]]
        assert row["warnings"] == reference["warnings"]
    assert left["checkpoints"] == right["checkpoints"]
    assert len(right["build_delta"]) == 1
    assert right["build_delta"][0][:2] == [1038519, 1034809]
    a, b = table_fingerprints(left), table_fingerprints(right)
    different = [index for index in a if a[index] != b[index]]
    assert not different, (key, different)
    print(key, len(a), "matching tables")
expected = {("trial", 8, "wasm"), ("audit-second", 8, "wasm")}
expected.update(("install", jobs, kind) for jobs in (1, 4, 8) for kind in ("wasm", "ir"))
assert seen == expected
