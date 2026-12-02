#!/usr/bin/env python3
"""Verify live staging, adoption, fallback, and matched build measurements."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median


def ms(value):
    return round(int(value) / 1e6, 6)


def read(path):
    report = json.loads(path.read_text())
    rows = report["rows"]
    assert rows and all(row["success"] for row in rows), path
    expected = report["expected"]
    for row in rows:
        count = 0 if row["arm"] == "ordinary" else 4
        assert row["compile_installed"] == bool(count) and len(row["packets"]) == count, (path, row)
        assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"], (path, row)
    observed = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            if line.startswith("RUN "):
                observed.append({"table": [], "checkpoint_joins": []})
            elif line.startswith("LIVE_CHECKPOINT_SPAN "):
                _, name, wall, *_ = line.split()
                if name in ("first-join", "join"):
                    observed[-1]["checkpoint_joins"].append(ms(wall))
            elif line.startswith("LIVE_CLI_"):
                tag, *parts = line.split()
                if tag == "LIVE_CLI_BODY":
                    side, first, last, *counts = parts
                    observed[-1][f"{side}_body"] = {"ms": ms(int(last) - int(first)), "counts": list(map(int, counts))}
                elif tag == "LIVE_CLI_CORE_TABLE":
                    observed[-1]["table"].append(list(map(int, parts)))
                else:
                    observed[-1][tag.removeprefix("LIVE_CLI_").lower()] = parts
    runs = []
    for row, trace in zip(rows, observed, strict=True):
        run = {"arm": row["arm"], "round": row["round"], "jobs": row["jobs"], "kind": row["kind"],
               "wall_ms": ms(row["wall_ns"]), "wasm_or_ir_sha256": row["output"], "warnings_sha256": row["warnings"]}
        if "pure_check_ns" in row:
            run["pure_ms"] = ms(row["pure_check_ns"])
        if trace["checkpoint_joins"]:
            run["earlier_joins_ms"] = trace["checkpoint_joins"]
        if "install_inputs" in trace:
            result, elapsed = trace["install_inputs"]
            run.update(input_guard=int(result), input_guard_ms=ms(elapsed))
        if "core_publish" in trace:
            size, calls, elapsed = trace["core_publish"]
            run.update(core_bytes=int(size), calls=int(calls), core_publish_ms=ms(elapsed))
        if "core_staged" in trace:
            elapsed, tables, columns = trace["core_staged"]
            run.update(core_stage_ms=ms(elapsed), tables=int(tables), columns=int(columns))
        if "transfer_staged" in trace:
            lead, elapsed, edits, appends = trace["transfer_staged"]
            # The native trace measures demand minus publication.
            run.update(ready_before_demand_ms=ms(lead), stage_ms=ms(elapsed),
                       node_edits=int(edits), node_appends=int(appends))
        if "core_audit" in trace:
            appended, changed, bad, indexes, elapsed = map(int, trace["core_audit"])
            assert (appended, changed, bad, indexes) == (996218, 231, 0, 0), (path, trace)
            assert len(trace["table"]) == 19 and all(not row[-1] for row in trace["table"])
            assert trace["transfer_audit"][:3] == ["1649445", "0", "0"]
            run.update(core_audit_ms=ms(elapsed), core_rows=trace["table"])
        if "install_commit" in trace:
            symbol, elapsed, types = trace["install_commit"]
            assert (int(symbol), int(types)) == (115015, 38156), (path, trace)
            assert "P_body" not in trace and "install_staged" in trace and run["input_guard"] == 1, (path, trace)
            assert trace["W_body"]["counts"] == [90, 340, 30221, 0, 4], (path, trace)
            run.update(committed=True, commit_ms=ms(elapsed), symbol=int(symbol), indexed_types=int(types))
        else:
            run["committed"] = False
            if row["arm"] != "ordinary":
                assert trace["P_body"]["counts"] == [83, 321, 29085, 0, 4], (path, trace)
                run["ordinary_cli_ms"] = trace["P_body"]["ms"]
        if "unavailable" in trace:
            run["unavailable"] = trace["unavailable"]
        assert "early_child_failed" not in trace, (path, trace)
        runs.append(run)
    return runs


def paired(rows, candidate, baseline):
    left = {r["round"]: r for r in rows if r["arm"] == candidate}
    right = {r["round"]: r for r in rows if r["arm"] == baseline}
    assert left.keys() == right.keys()
    result = {}
    for key in ("wall_ms", "pure_ms"):
        ds = [left[round][key] - right[round][key] for round in left]
        wins = sum(d < 0 for d in ds)
        result[key] = {"candidate_median": median(r[key] for r in left.values()),
                       "baseline_median": median(r[key] for r in right.values()),
                       "paired_median": round(median(ds), 6), "wins": wins,
                       "range": [round(min(ds), 6), round(max(ds), 6)]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    core = [read(root / f"cli-core-proof-{jobs}.json")[0] for jobs in (1, 4, 8)]
    assert all("core_rows" in row for row in core)
    installed = [read(root / f"cli-install-{jobs}-{kind}.json")[0]
                 for jobs in (1, 4, 8) for kind in ("ir", "wasm")]
    assert all(row["committed"] for row in installed), installed
    rejected, = read(root / "cli-install-fallback.json")
    assert not rejected["committed"] and rejected["unavailable"] == ["type"], rejected
    result = {"staged": core, "installed": installed, "fallback": rejected, "timings": []}
    for report in sorted(root.glob("cli-install-cold*.json")):
        rows = read(report)
        assert all(row["arm"] in ("ordinary", "install", "install-cli-core", "install-cli-commit") for row in rows)
        candidates = [r for r in rows if r["arm"] == "install-cli-commit"]
        arm = "install-cli-commit"
        runs_committed = [r for r in candidates if r["committed"]]
        regional = {key: median(r[key] for r in runs_committed) for key in (
            "ready_before_demand_ms", "stage_ms", "core_stage_ms", "commit_ms", "input_guard_ms")}
        regional["earlier_joins_ms"] = [median(column) for column in zip(
            *(r["earlier_joins_ms"] for r in candidates), strict=True)]
        regional["ordinary_cli_ms"] = median(r["ordinary_cli_ms"] for r in rows if r["arm"] == "install-cli-core")
        result["timings"].append({"report": report.name, "committed": len(runs_committed), "regional_medians": regional,
                                  "runs": rows, "vs_ordinary": paired(rows, arm, "ordinary"),
                                  "vs_four_checkpoints": paired(rows, arm, "install"),
                                  "vs_staged": paired(rows, arm, "install-cli-core")})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
