"""Compare full discovery with a pass-elision counterfactual on frozen Blot2."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile

from measure import digest, observe, tree_digest


def final_state(row):
    return [line for line in row.get("pass_states", []) if not line.startswith("LIFEFP begin ")]


def execute(args, work):
    rows = []
    signatures = {}
    modes = args.modes
    limits = {name: name.split("-", 1)[1] for name in modes if name.startswith("stop-")}
    for roundn in range(args.rounds + 1):
        offset = roundn % len(modes)
        for mode in modes[offset:] + modes[:offset]:
            options = {"GOOSE_SCHEDULE": "trace" if args.trace else "time"}
            if mode in limits:
                options["GOOSE_SCHEDULE_LIMIT"] = limits[mode]
            if mode.startswith("tape"):
                options.update(GOOSE_SCHEDULE="record" if mode == "tape-record" else "tape",
                               GOOSE_SCHEDULE_TAPE=str(args.tape.resolve()))
                if mode == "tape-stop":
                    options["GOOSE_SCHEDULE_LIMIT"] = "4"
            if mode == "advance":
                options.update(GOOSE_SCHEDULE_LIMIT="4", GOOSE_SCHEDULE_ADVANCE="1")
            if mode.startswith("forget-"):
                options["GOOSE_SCHEDULE_FORGET"] = mode.split("-", 1)[1]
            row, _, stderr = observe(args.probe.resolve(), args.entry.resolve(), args.stdlib.resolve(),
                                      work, 8, mode, library=args.library, fingerprints=args.trace, region=options)
            if row["exit"] != 0:
                raise RuntimeError(stderr.decode(errors="replace"))
            signature = {"wasm": row["wasm"], "diagnostics": row["diagnostics"], "final": final_state(row)}
            if mode in signatures:
                assert signature == signatures[mode]
            signatures[mode] = signature
            rows.append(dict(round=roundn, mode=mode, **row))
        print(f"Round {roundn + 1}/{args.rounds + 1}", flush=True)
    for mode in args.match:
        assert signatures["full"] == signatures[mode], (mode, signatures["full"], signatures[mode])
    summary = {}
    keys = ("wall_ms", "cpu_ms", "lifetime_ms")
    if args.rounds:
        pair = {(r["round"], r["mode"]): r for r in rows if r["round"] > 0}
        for mode in modes:
            summary[mode] = {key: statistics.median(pair[i, mode][key] for i in range(1, args.rounds + 1))
                             for key in keys}
        if "full" in modes:
            summary["paired_from_full"] = {
                mode: {key: statistics.median(pair[i, mode][key] - pair[i, "full"][key]
                                              for i in range(1, args.rounds + 1))
                       for key in keys}
                for mode in modes if mode != "full"
            }
    return rows, signatures, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("probe", "entry", "source-tree", "stdlib", "output"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--modes", nargs="+", default=["full", "stop-4"])
    parser.add_argument("--match", nargs="+", default=[])
    parser.add_argument("--rounds", type=int, default=0)
    parser.add_argument("--library", action="store_true")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--tape", type=Path)
    args = parser.parse_args()
    variants = ("full", "full-repeat", "advance", "forget-assumptions", "forget-maps",
                "forget-typed", "tape", "tape-stop", "tape-record")
    if any(m not in variants and not (m.startswith("stop-") and m[5:].isdigit()) for m in args.modes):
        parser.error("select a full, stop, validation-cache, or tape mode")
    if any(m.startswith("tape") for m in args.modes) and args.tape is None:
        parser.error("tape modes require --tape")
    report = {
        "probe": digest(args.probe.read_bytes()), "source_tree": tree_digest(args.source_tree),
        "stdlib": tree_digest(args.stdlib), "load_start": os.getloadavg(),
        "base": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "toolchain": subprocess.check_output(["clang-23", "--version"], text=True).splitlines()[0],
    }
    if hasattr(os, "sched_getaffinity"):
        report["cpu_affinity"] = sorted(os.sched_getaffinity(0))
    with tempfile.TemporaryDirectory(prefix="goose-class-schedule-") as tmp:
        rows, signatures, summary = execute(args, Path(tmp))
    report.update(rows=rows, signatures=signatures, summary=summary, load_end=os.getloadavg())
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
