#!/usr/bin/env python3
"""Compare retained member body deadlines and specialization sequences."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


BODIES = {294074: "lambdaExpression", 295515: "applicationExpression", 261589: "caseExpression",
          297691: "blockExpression", 299363: "expressionValue"}


def load(report_path):
    raw = json.loads(report_path.read_text())
    entries = []
    with gzip.open(report_path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                entries.append({"run": words[1:], "bodies": defaultdict(list), "keys": defaultdict(list),
                                "frames": defaultdict(list), "gates": defaultdict(list)})
            elif words[0] == "LIVE_MEMBER_BODY":
                role, fn, start, end, frames, specs, diagnostics = words[1:]
                if int(fn) in BODIES:
                    entries[-1]["bodies"][role, int(fn)].append({"start_ns": int(start), "end_ns": int(end),
                        "ms": (int(end) - int(start)) / 1e6, "frames": int(frames), "specs": int(specs),
                        "errors": int(diagnostics)})
            elif words[0] == "LIVE_MEMBER_KEY" and int(words[2]) in BODIES:
                role, fn, stamp, slot, kind, token, binding_count, binding_hash = words[1:]
                keys = entries[-1]["keys"][role, int(fn), int(stamp)]
                assert len(keys) == int(slot), line
                keys.append((int(kind), int(token), int(binding_count), binding_hash))
            elif words[0] == "LIVE_MEMBER_FRAME" and int(words[2]) in BODIES:
                role, fn, stamp, slot, local, token, parent = words[1:]
                frames = entries[-1]["frames"][role, int(fn), int(stamp)]
                assert len(frames) == int(slot), line
                frames.append((int(local), int(token), int(parent)))
            elif words[0] == "LIVE_MEMBER_RESULT":
                mode, start, end, errors, warnings = map(int, words[1:])
                entries[-1]["worker"] = {"mode": mode, "start_ns": start, "end_ns": end,
                                         "errors": errors, "warnings": warnings}
            elif words[0] == "LIVE_MEMBER_FORK":
                success, start, end = map(int, words[1:])
                entries[-1]["fork_ms"] = (end - start) / 1e6 if success else None
            elif words[0] == "LIVE_MEMBER_EXIT":
                entries[-1]["exit"] = list(map(int, words[1:3]))
            elif words[0] == "LIVE_MEMBER_GATE":
                entries[-1]["gates"][words[1]].append(list(map(int, words[2:])))

    out = []
    for row, trace in zip(raw["rows"], entries, strict=True):
        arm, kind, jobs, index = row["arm"], row["kind"], row["jobs"], row["round"]
        assert trace.pop("run") == [arm, str(jobs), kind, str(index)], row
        assert row["success"] and row["returncode"] == 0, (report_path, row)
        assert row["output"] == raw["expected"][kind] and row["warnings"] == raw["expected"]["warnings"], row
        parallel = arm != "ordinary"
        expected = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]] if parallel else []
        assert row["checkpoints"] == expected and row["compile_installed"] == parallel, row
        assert len(row["packets"]) == (4 if parallel else 0), row
        if trace.get("worker"):
            assert trace.get("exit") == [0, 0], (report_path, trace)
            assert trace["worker"]["errors"] == trace["worker"]["warnings"] == 0, (report_path, trace)
        bodies = {}
        for fn, name in BODIES.items():
            ordered, worker = (trace["bodies"][role, fn] for role in ("P", "W"))
            assert len(ordered) <= 1 and len(worker) <= 1, (report_path, name, ordered, worker)
            row_bodies = {"ordered": ordered[0] if ordered else None, "worker": worker[0] if worker else None}
            if ordered and worker:
                p, w = ordered[0], worker[0]
                pkey, wkey = (trace["keys"].get((role, fn, item["start_ns"]))
                              for role, item in (("P", p), ("W", w)))
                pspan, wspan = (trace["frames"].get((role, fn, item["start_ns"]))
                                for role, item in (("P", p), ("W", w)))
                row_bodies["late_ms"] = (w["end_ns"] - p["start_ns"]) / 1e6
                if pkey is not None and wkey is not None:
                    row_bodies["exact_keys"] = pkey == wkey
                    row_bodies["key_shapes"] = [len(pkey), len(wkey)]
                    for field, comparable in (("binding_prefix", slice(None)), ("declaration_prefix", slice(3))):
                        row_bodies[field] = next(
                            (i for i, (a, b) in enumerate(zip(pkey, wkey)) if a[comparable] != b[comparable]),
                            min(len(pkey), len(wkey)))
                if pspan is not None and wspan is not None:
                    divergence = next(((a, b) for a, b in zip(pspan, wspan) if a[1:] != b[1:]), None)
                    row_bodies["first_frame_divergence"] = divergence
            bodies[name] = row_bodies
        out.append({"arm": arm, "jobs": jobs, "kind": kind, "round": index,
                    "wall_ms": row["wall_ns"] / 1e6, "worker": trace.get("worker"), "exit": trace.get("exit"),
                    "fork_ms": trace.get("fork_ms"), "bodies": bodies, "gates": trace["gates"]})
    return out


def summary(rows):
    return {
        "bodies": {name: {"paired": len(matches), "late_median_ms": median(r["late_ms"] for r in matches),
                          "ready": sum(r["late_ms"] <= 0 for r in matches),
                          "ready_with_exact_keys": sum(r["late_ms"] <= 0 and r.get("exact_keys", False)
                                                       for r in matches),
                          "exact_keys": sum(r.get("exact_keys", False) for r in matches)}
                   for name in BODIES.values()
                   if (matches := [r["bodies"][name] for r in rows if "late_ms" in r["bodies"][name]])},
        "runs": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Require a live lambdaExpression install in each run.")
    parser.add_argument("--aggregate", action="store_true", help="Pool matching repeated runs into one summary.")
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    runs = {path.stem: load(path) for path in args.reports}
    for label, rows in runs.items():
        for row in rows:
            assert row["worker"] and row["fork_ms"] is not None, label
            if args.install:
                installs = row["gates"].get("installed", [])
                assert len(installs) == 1 and installs[0][0] == 294074, (label, installs)
    if args.aggregate:
        print(json.dumps(summary([row for rows in runs.values() for row in rows]), indent=2))
    else:
        print(json.dumps({label: summary(rows) for label, rows in runs.items()}, indent=2))
