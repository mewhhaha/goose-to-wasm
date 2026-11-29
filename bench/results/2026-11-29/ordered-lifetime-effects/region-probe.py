"""Compare the guarded read evaluator with the ordinary evaluator on frozen Blot2."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile

from measure import digest, observe, tree_digest


def run(args, work):
    options = {"GOOSE_REGION_UNITS": args.units}
    if args.plan_entries:
        options["GOOSE_REGION_PLAN_ENTRIES"] = str(args.plan_entries)
    if args.call_order:
        options["GOOSE_REGION_CALL_TRACE"] = "1"
    for flag, name in [(args.function, "FUNCTION"), (args.frame, "FRAME"), (args.watch_root, "ROOT")]:
        if flag is not None:
            options[f"GOOSE_REGION_{name}"] = str(flag)
    rows = []
    baseline = None
    for roundn in range(args.rounds + 1):
        offset = roundn % len(args.modes)
        modes = args.modes[offset:] + args.modes[:offset]
        for mode in modes:
            compiler = args.reference if mode == "reference" else args.probe
            row, events, stderr = observe(
                compiler.resolve(), args.entry.resolve(), args.stdlib.resolve(), work, 8, mode,
                library=True, fingerprints=args.fingerprints, frame=args.frame if args.events else None,
                region=options,
            )
            assert row["exit"] == 0, stderr.decode()
            signature = {k: row[k] for k in ("wasm", "diagnostics")}
            if args.fingerprints:
                signature["state"] = row.get("state")
            if args.events:
                signature["events"] = digest(json.dumps(events).encode())
            if args.call_order:
                assert row.get("call_order_events", 0) > 0
                signature["call_order"] = row["call_order"]
            if baseline is None:
                baseline = signature
            assert signature == baseline, (mode, signature, baseline, row)
            if mode == "shadow":
                assert sum(p["shadow_checks"] for p in row["region_counts"]) > 0, row
                if not args.allow_mismatches:
                    assert not any(p["mismatches"] for p in row["region_counts"]), row
            rows.append(dict(round=roundn, mode=mode, **row))
        print(f"Round {roundn + 1}/{args.rounds + 1}", flush=True)
    summary = {}
    names = ("wall_ms", "cpu_ms", "lifetime_ms")
    if args.rounds and "control" in args.modes and "fast" in args.modes:
        pair = {(row["round"], row["mode"]): row for row in rows if row["round"] > 0}
        summary = {mode: {k: statistics.median(row[k] for (n, m), row in pair.items() if m == mode)
                          for k in names} for mode in args.modes}
        summary["fast_minus_control"] = {
            k: statistics.median(pair[n, "fast"][k] - pair[n, "control"][k] for n in range(1, args.rounds + 1))
            for k in names
        }
        if "control-repeat" in args.modes:
            summary["same_binary_control"] = {
                k: statistics.median(pair[n, "control-repeat"][k] - pair[n, "control"][k]
                                     for n in range(1, args.rounds + 1))
                for k in names
            }
    return {"options": options, "rows": rows, "signature": baseline, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("probe", "reference", "entry", "source-tree", "stdlib", "output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--modes", nargs="+", choices=("reference", "control", "control-repeat", "shadow", "fast"),
                        default=["control", "shadow", "fast"])
    for flag in ("function", "frame", "watch-root"):
        parser.add_argument(f"--{flag}", type=int)
    parser.add_argument("--rounds", default=0, type=int)
    parser.add_argument("--units", choices=("paths", "loads", "calls", "prepared"), default="paths")
    parser.add_argument("--fingerprints", action="store_true")
    parser.add_argument("--events", action="store_true")
    parser.add_argument("--call-order", action="store_true")
    parser.add_argument("--plan-entries", type=int)
    parser.add_argument("--allow-mismatches", action="store_true")
    args = parser.parse_args()
    if args.events and (args.frame is None or "reference" in args.modes):
        parser.error("--events requires --frame and a trace-enabled probe mode")
    if args.call_order and (args.units not in ("calls", "prepared") or args.frame is None or "reference" in args.modes):
        parser.error("--call-order requires a call-region mode, --frame, and a trace-enabled probe mode")
    if args.allow_mismatches and "fast" in args.modes:
        parser.error("--allow-mismatches is for shadow comparisons")
    report = {
        "base": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "compilers": {k: digest(getattr(args, k).read_bytes()) for k in ("reference", "probe")},
        "source_tree": tree_digest(args.source_tree), "stdlib": tree_digest(args.stdlib),
        "toolchain": subprocess.check_output(["clang-23", "--version"], text=True).splitlines()[0],
        "load_start": os.getloadavg(),
    }
    if hasattr(os, "sched_getaffinity"):
        report["cpu_affinity"] = sorted(os.sched_getaffinity(0))
    with tempfile.TemporaryDirectory(prefix="goose-read-region-") as tmp:
        report.update(run(args, Path(tmp)))
    report["load_end"] = os.getloadavg()
    print(json.dumps(report["summary"], indent=2))
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
