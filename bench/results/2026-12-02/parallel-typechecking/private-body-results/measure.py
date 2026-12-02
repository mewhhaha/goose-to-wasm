#!/usr/bin/env python3
"""Verify and time the shared-syntax body worker on frozen Blot2."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time


HERE = Path(__file__).parent
COMMON = runpy.run_path(str(HERE / "../../../2026-11-30/parallel-typechecking/measure.py"))
PAIRED = runpy.run_path(str(HERE / "../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py"))
PREFIX = "GOOSE_CHECK_BODY_PREFIXES"
CALLS = "GOOSE_CHECK_CALL_CONTINUATIONS"
MODES = {
    "ordinary": {},
    "prefix": {PREFIX: "1"},
    "private-prefix": {PREFIX: "private"},
    "continuation": {CALLS: "1"},
    "private-continuation": {CALLS: "private"},
}
COUNTERS = (b"widened body ", b"body prefixes ", b"body continuations ", b"body precheck ")


def build(cmd, work, mode, jobs, kind, stats):
    env = os.environ.copy()
    for key in (PREFIX, CALLS, "GOOSE_CHECK_PARALLEL_FIELDS", "GOOSE_CHECK_BATCH_STATS"):
        env.pop(key, None)
    env.update(GOOSE_CHECK_WIDE_BODIES="1", **MODES[mode])
    out = work / "blot.wasm"
    phase = work / "stats.json"
    cmd = [*cmd, "--jobs", str(jobs)]
    if kind == "ir":
        cmd += ["--dump-ir"]
    else:
        cmd += ["-o", out]
    if stats:
        env["GOOSE_CHECK_BATCH_STATS"] = "1"
        if kind == "wasm":
            cmd += ["--wasm-stats", phase]
    start = time.perf_counter_ns()
    with (work / "stdout").open("wb") as stream:
        run = subprocess.run(cmd, stdout=stream, stderr=subprocess.PIPE, cwd=work, env=env, timeout=160)
    ns = time.perf_counter_ns() - start
    if run.returncode:
        raise RuntimeError(run.stderr.decode())
    logs = run.stderr.splitlines(keepends=True)
    warnings = b"".join(line for line in logs if not line.startswith(COUNTERS))
    with ((work / "stdout") if kind == "ir" else out).open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    row = dict(mode=mode, jobs=jobs, kind=kind, wall_ms=ns / 1e6, output=digest,
               warnings=COMMON["sha"](warnings),
               counters=[line.decode().strip() for line in logs if line.startswith(COUNTERS)])
    if stats and kind == "wasm":
        data = json.loads(phase.read_bytes())
        assert not data["life_cache_hit"] and data["life_isl_hits"] == 0
        row["check_ms"] = (data["typecheck_ns"] - data["lifetime_ns"]) / 1e6
        row["lifetime_ms"] = data["lifetime_ns"] / 1e6
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("stdlib", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--stats", action="store_true")
    args = parser.parse_args()
    compiler, sources, stdlib = (p.resolve() for p in (args.compiler, args.sources, args.stdlib))
    cmd = [compiler, sources / "compiler-goose/src/main.goose", "--stdlib", stdlib, "--target",
           "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536", "--library",
           "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    meta = dict(compiler=COMMON["sha"](compiler.read_bytes()), command=list(map(str, cmd)),
                source=COMMON["tree"](sources), stdlib=COMMON["tree"](stdlib),
                processors=sorted(os.sched_getaffinity(0)), start=os.getloadavg())
    rows, expected = [], {}
    modes = list(MODES)
    with tempfile.TemporaryDirectory(prefix="goose-private-body-") as tmp:
        def verify(mode, jobs, kind, index):
            row = build(cmd, Path(tmp), mode, jobs, kind, args.stats or args.proof)
            actual = (row["output"], row["warnings"])
            assert actual == expected.setdefault(kind, actual), row
            if args.proof and mode != "ordinary":
                counters = dict(word.split("=", 1) for line in row["counters"]
                                for word in line.split() if "=" in word)
                key = "prefix-nodes" if mode.endswith("prefix") else "resumed-committed"
                assert int(counters[key]) > 0, row
            rows.append(dict(round=index, **row))
        if args.proof:
            for jobs in (1, 4, 8):
                for mode in modes:
                    if jobs == 1 and mode != "ordinary":
                        continue
                    for kind in ("wasm", "ir"):
                        verify(mode, jobs, kind, 0)
                print(f"{jobs} jobs verified", flush=True)
        else:
            for index in range(args.rounds):
                shift = index % len(modes)
                for mode in modes[shift:] + modes[:shift]:
                    verify(mode, 8, "wasm", index)
                print(f"Round {index + 1}", flush=True)
    summary = {}
    if not args.proof:
        data = {mode: {r["round"]: r for r in rows if r["mode"] == mode} for mode in modes}
        for mode, control in (("private-prefix", "prefix"), ("private-continuation", "continuation"),
                              ("private-continuation", "ordinary")):
            summary[f"{mode} vs {control}"] = {
                key: PAIRED["paired_stats"]([row[key] - data[control][i][key] for i, row in data[mode].items()])
                for key in ("wall_ms", "check_ms", "lifetime_ms") if key in rows[0]
            }
    args.report.write_text(json.dumps(dict(**meta, end=os.getloadavg(), rows=rows, summary=summary),
                                      indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
