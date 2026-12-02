#!/usr/bin/env python3
"""Verify live member installs and compare the matched compile timings."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from random import Random
from statistics import median


def load(path):
    report = json.loads(path.read_text())
    runs = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                runs.append({"run": words[1:], "backedges": [], "keys": defaultdict(list)})
            elif words[0] == "LIVE_MEMBER_GATE":
                tag, fn, elapsed, caller, _, _ = words[1:]
                if fn == "294074":
                    runs[-1][f"{tag}_ms"] = int(elapsed) / 1e6
                if tag == "backedge-prefix":
                    runs[-1]["backedges"].append(int(caller))
            elif words[:2] == ["LIVE_MEMBER_BODY", "P"] and words[2] == "294074":
                runs[-1]["member_ms"] = (int(words[4]) - int(words[3])) / 1e6
            elif words[0] == "LIVE_MEMBER_KEY" and words[2] == "294074":
                keys = runs[-1]["keys"][words[1]]
                assert len(keys) == int(words[4]), words
                keys.append(words[5:])
            elif words[0] == "LIVE_MEMBER_EXIT":
                assert words[1:3] == ["0", "0"], words
                runs[-1]["member_worker_reaped"] = True

    for row, trace in zip(report["rows"], runs, strict=True):
        arm, kind, jobs, index = row["arm"], row["kind"], row["jobs"], row["round"]
        assert trace.pop("run") == [arm, str(jobs), kind, str(index)], row
        assert row["success"] and row["returncode"] == 0, (path, row)
        assert row["output"] == report["expected"][kind] and row["warnings"] == report["expected"]["warnings"], row
        parallel = arm != "ordinary"
        expected = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]] if parallel else []
        assert row["checkpoints"] == expected and row["compile_installed"] == parallel, row
        assert len(row["packets"]) == (4 if parallel else 0), row
        installed = "installed_ms" in trace
        keys = trace.pop("keys")
        if installed:
            assert trace["backedges"] == [299363], trace
            assert trace["member_worker_reaped"] and "install-publish_ms" in trace, trace
            if keys:
                assert len(keys["P"]) == 13 and keys["P"] == keys["W"], keys
        if path.stem.startswith("member-install-proof-"):
            assert installed, trace
        if path.stem.startswith("member-install-fused-proof-"):
            assert installed, trace
        if path.stem in ("member-install-zero-wait", "member-install-preimage-reject"):
            assert not installed and trace["member_worker_reaped"], trace
            assert trace["backedges"] == [299363, 265466, 265054, 294277], trace
        if path.stem == "member-install-zero-wait":
            assert "install-late_ms" in trace, trace
        if path.stem == "member-install-preimage-reject":
            assert "pre-scalar_ms" in trace or "pre-rows_ms" in trace, trace
        phase = {key.removesuffix("_ns") + "_ms": row[key] / 1e6
                 for key in ("wall_ns", "pure_check_ns", "lifetime_ns") if key in row}
        yield {"arm": arm, "round": index, "jobs": jobs, "kind": kind,
               "member_installed": installed, **phase, **trace}


def paired(before, after):
    differences = [b - a for a, b in zip(before, after, strict=True)]
    rng = Random(2602)
    samples = sorted(median(rng.choices(differences, k=len(differences))) for _ in range(5000))
    return {"median_ms": median(differences), "faster": sum(x < 0 for x in differences),
            "interval_ms": [samples[125], samples[4874]]}


def summarize(rows):
    arms = defaultdict(list)
    for row in rows:
        arms[row["arm"]].append(row)
    results = {}
    metrics = ("wall_ms", "pure_check_ms", "lifetime_ms", "member_ms", "install-publish_ms",
               "install-ready_ms", "install-apply_ms", "installed_ms")
    for name, group in arms.items():
        values = {key: median(r[key] for r in group if key in r)
                  for key in metrics if any(key in r for r in group)}
        comparisons = {}
        for reference in ("ordinary", "install", "member-observe", "member-raw", "member-packed"):
            if reference == name or reference not in arms:
                continue
            previous = {row["round"]: row for row in arms[reference]}
            matches = [(previous[row["round"]], row) for row in group]
            comparisons[reference] = {key: paired([a[key] for a, b in matches], [b[key] for a, b in matches])
                                      for key in metrics if all(key in a and key in b for a, b in matches)}
        results[name] = {"rounds": len(group), "installed": sum(r["member_installed"] for r in group),
                         "medians": values, "paired": comparisons}
    return {"arms": results, "runs": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps({path.stem: summarize(list(load(path))) for path in args.reports}, indent=2))
