#!/usr/bin/env python3
"""Check pinned Blot2 outputs and account for retained member-check work."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def load(path):
    report = json.loads(path.read_text())
    trace_rows = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                trace_rows.append({"run": words[1:], "gates": defaultdict(list), "bodies": [],
                                   "keys": defaultdict(list)})
            elif words[0] == "LIVE_MEMBER_GATE":
                event, fn, elapsed, a, b, d = words[1:]
                trace_rows[-1]["gates"][event].append(list(map(int, (fn, elapsed, a, b, d))))
            elif words[0] == "LIVE_MEMBER_BODY":
                role, fn, start, end, frames, specs, diagnostics = words[1:]
                trace_rows[-1]["bodies"].append({"role": role, "fn": int(fn),
                    "start_ns": int(start), "end_ns": int(end),
                    "ms": (int(end) - int(start)) / 1e6, "frames": int(frames),
                    "specs": int(specs), "diagnostics": int(diagnostics)})
            elif words[0] == "LIVE_MEMBER_KEY":
                role, fn, _, slot, decl_kind, token, binding_count, binding_hash = words[1:]
                if fn == "294074":
                    keys = trace_rows[-1]["keys"][role]
                    assert len(keys) == int(slot), line
                    keys.append([int(decl_kind), int(token), int(binding_count), binding_hash])
            elif words[0] == "LIVE_MEMBER_EXIT":
                trace_rows[-1]["exit"] = list(map(int, words[1:]))
            elif words[0] == "LIVE_MEMBER_RESULT":
                mode, start, end, errors, warnings = map(int, words[1:])
                trace_rows[-1]["observer"] = {"mode": mode, "ms": (end - start) / 1e6,
                                              "errors": errors, "warnings": warnings}

    result = []
    for row, trace in zip(report["rows"], trace_rows, strict=True):
        kind = row["kind"]
        assert trace.pop("run") == [row["arm"], str(row["jobs"]), kind, str(row["round"])], row
        assert row["success"] and row["returncode"] == 0, (path, row)
        assert row["output"] == report["expected"][kind] and row["warnings"] == report["expected"]["warnings"], row
        assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]], row
        assert row["compile_installed"] and len(row["packets"]) == 4, row
        gates = trace["gates"]
        if gates:
            assert len(gates["start"]) == 1, trace
            assert trace["exit"][:2] == [0, 0], trace
            assert trace["observer"]["errors"] == 0, trace
        requests = {fn: (caller, frames, specs) for fn, _, caller, frames, specs in gates.get("request", [])}
        publications = gates.get("publish", []) + gates.get("partial-publish", [])
        published = {fn: status for fn, _, status, _, _ in publications}
        for fn, _, caller, frames, specs in gates.get("resume", []):
            assert requests[fn] == (caller, frames, specs) and published[fn] == 0, trace
        keys = trace.pop("keys")
        if "P" in keys and "W" in keys:
            trace["infer_keys"] = {"ordered": len(keys["P"]), "worker": len(keys["W"]),
                                   "exact_sequence": keys["P"] == keys["W"]}
        if 299287 in {gate[0] for gate in gates.get("resume", [])}:
            infer = {r["role"]: r for r in trace["bodies"] if r["fn"] == 294074}
            if infer.keys() == {"P", "W"}:
                trace["infer_ready_ms"] = (infer["W"]["end_ns"] - infer["P"]["start_ns"]) / 1e6
        if path.stem.startswith(("member-broker-active-", "member-broker-prefix-",
                                 "member-broker-earliest-")) and not path.stem.endswith("-fallback"):
            prefixes = gates["backedge-prefix"]
            assert [r[2] for r in prefixes if r[2] != 299363] == [265466, 265054, 294277], trace
            assert all(r[3] for r in prefixes), trace
            assert trace["infer_keys"] == {"ordered": 13, "worker": 13, "exact_sequence": True}
            assert "infer_ready_ms" in trace, trace
        if path.stem == "member-broker-earliest-fallback":
            assert any(r[0] == 279897 for r in gates["late"]), trace
        result.append({"arm": row["arm"], "round": row["round"], "jobs": row["jobs"], "kind": kind,
                       "wall_ms": row["wall_ns"] / 1e6, **trace})
    return result


def summarize(rows):
    body_stats = defaultdict(list)
    for row in rows:
        for body in row["bodies"]:
            body_stats[f'{body["role"]} {body["fn"]}'].append(body)
    return {"runs": len(rows), "wall_ms": median(row["wall_ms"] for row in rows),
            "bodies": {key: {metric: median(b[metric] for b in values) for metric in ("frames", "specs", "ms")}
                       for key, values in sorted(body_stats.items())}, "detail": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({path.stem: summarize(load(path)) for path in args.reports}, indent=2))
