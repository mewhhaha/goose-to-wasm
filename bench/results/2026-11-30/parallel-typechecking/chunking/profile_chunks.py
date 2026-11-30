"""Profile checker bucket boundaries and fallback on a frozen Blot2 build."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


MODES = ("default", "coarse", "fine", "weighted", "serial")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def observe(command, scratch, layout):
    env = dict(os.environ, GOOSE_CHECK_PARALLEL_FIELDS="sites", GOOSE_CHECK_WIDE_BODIES="1",
               GOOSE_CHECK_BATCH_STATS="1", GOOSE_CHUNK_PROFILE="1", GOOSE_CHUNK_LAYOUT=layout)
    env.pop("GOOSE_CHUNK_SERIAL", None)
    if layout == "serial":
        env["GOOSE_CHUNK_SERIAL"] = "1"
    binary = scratch / "out.wasm"
    stats = scratch / "stats.json"
    start = time.perf_counter_ns()
    run = subprocess.run([*command, "-o", binary, "--wasm-stats", stats],
                         env=env, cwd=scratch, capture_output=True, check=True)
    wall = (time.perf_counter_ns() - start) / 1e6
    phases, failures, diagnostics, counts = {}, [], [], []
    for line in run.stderr.decode().splitlines():
        if line.startswith("CHUNK_PASS "):
            kind, jobs, plan, dispatch, buckets = map(int, line.split()[1:])
            assert kind not in phases
            phases[kind] = dict(jobs=jobs, planning_ns=plan, dispatch_ns=dispatch, buckets=buckets, rows=[])
        elif line.startswith("CHUNK_ROW "):
            kind, base, end, elapsed, scanned, rejected, sites = map(int, line.split()[1:])
            phases[kind]["rows"].append(dict(base=base, end=end, elapsed_ns=elapsed, scanned=scanned,
                                             rejected=rejected, sites=sites))
        elif line.startswith("CHUNK_FAIL "):
            kind, nodes, line_no, function, path = line.split(" ", 5)[1:]
            failures.append(dict(kind=int(kind), tentative_nodes=int(nodes), line=int(line_no),
                                 function=function, source=path))
        elif line.startswith(("parallel field ", "body precheck ", "widened body candidates=")):
            counts.append(line)
        else:
            diagnostics.append(line)
    expected_buckets = {"default": (32, 32), "coarse": (8, 8), "fine": (128, 110),
                        "weighted": (32, 32), "serial": (32, 32)}
    assert len(phases) == 2, run.stderr.decode()[:600]
    assert (phases[4]["buckets"], phases[0]["buckets"]) == expected_buckets[layout], (layout, phases)
    assert phases[4]["jobs"] == phases[0]["jobs"] == (1 if layout == "serial" else 8)
    for phase in phases.values():
        assert len(phase["rows"]) == phase["buckets"]
        assert all(left["end"] == right["base"] for left, right in zip(phase["rows"], phase["rows"][1:]))
    was = json.loads(stats.read_bytes())
    return dict(layout=layout, phases=phases, failures=failures, counts=counts, wall_ms=wall,
                typecheck_ns=was["typecheck_ns"] - was["lifetime_ns"], lifetime_ns=was["lifetime_ns"],
                wasm=digest(binary.read_bytes()), diagnostics=digest("\n".join(diagnostics).encode()))


def summarize(rows):
    out = {}
    for layout in MODES:
        group = [row for row in rows if row["round"] > 0 and row["layout"] == layout]
        out[layout] = {}
        for kind, label in ((4, "member_sites"), (0, "whole_bodies")):
            rows_of_kind = [row["phases"][kind] for row in group]
            def median(func):
                return round(statistics.median(func(x) for x in rows_of_kind), 4)
            out[layout][label] = dict(
                planning_ms=median(lambda x: x["planning_ns"] / 1e6),
                dispatch_ms=median(lambda x: x["dispatch_ns"] / 1e6),
                sum_bucket_ms=median(lambda x: sum(r["elapsed_ns"] for r in x["rows"]) / 1e6),
                max_bucket_ms=median(lambda x: max(r["elapsed_ns"] for r in x["rows"]) / 1e6),
                ideal_ms=median(lambda x: max(max(r["elapsed_ns"] for r in x["rows"]),
                                              sum(r["elapsed_ns"] for r in x["rows"]) / x["jobs"]) / 1e6),
                scanned=median(lambda x: sum(r["scanned"] for r in x["rows"])),
                rejected=median(lambda x: sum(r["rejected"] for r in x["rows"])),
                sites=median(lambda x: sum(r["sites"] for r in x["rows"])),
                buckets=rows_of_kind[0]["buckets"])
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", required=True, type=Path)
    cli.add_argument("--entry", required=True, type=Path)
    cli.add_argument("--stdlib", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--rounds", type=int, default=7)
    args = cli.parse_args()
    command = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
               "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
               "--jobs", "8", "-O0", "--library", "--reachable-program", "--expansion-node-limit", "1000000"]
    expected = None
    load = os.getloadavg()
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-chunk-probe-") as work:
        scratch = Path(work)
        for sample in range(args.rounds + 1):
            offset = sample % len(MODES)
            order = MODES[offset:] + MODES[:offset]
            if sample % 2:
                order = order[::-1]
            for layout in order:
                row = observe(command, scratch, layout)
                result = (row["wasm"], row["diagnostics"], row["counts"], row["failures"])
                if expected is None:
                    expected = result
                assert expected == result, layout
                rows.append(dict(round=sample, **row))
            print(f"Round {sample}", flush=True)
    summary = summarize(rows)
    failure_kinds = dict(Counter(row["kind"] for row in rows[0]["failures"]))
    outcome = dict(command=list(map(str, command)), compiler_sha256=digest(args.compiler.read_bytes()),
                   start_load=load, end_load=os.getloadavg(), summary=summary,
                   failures=rows[0]["failures"], failure_kinds=failure_kinds, rows=[
                       {k: v for k, v in row.items() if k != "failures"} for row in rows])
    args.out.write_text(json.dumps(outcome, indent=2) + "\n")
    print(json.dumps(dict(summary=summary, failure_kinds=failure_kinds), indent=2))


if __name__ == "__main__":
    main()
