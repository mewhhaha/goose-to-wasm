"""Measure partition order in the frozen prepared-interface probe."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile

from measure import record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--entry", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--plans", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    plans = [(kind, args.plans.resolve() / path)
             for kind, path in [("round_robin", "plan.txt"), ("files", "files.txt"), ("closure", "closure.txt")]]
    env = {key: val for key, val in os.environ.items()
           if not (key.startswith("GOOSE_COW_") or key.startswith("GOOSE_CHECK_"))}
    env["GOOSE_COW_CHECK_INTERFACES"] = "1"
    rows = []
    expected = None
    with tempfile.TemporaryDirectory(prefix="goose-snapshot-partition-") as tmp:
        output = Path(tmp) / "blot.wasm"
        command = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
                   "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
                   "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0",
                   "--jobs", "8", "-o", output]
        for round_id in range(4):
            for kind, plan in plans[round_id % 3:] + plans[:round_id % 3]:
                env["GOOSE_COW_CHECK_PLAN"] = str(plan)
                run = subprocess.run(command, env=env, cwd=tmp, capture_output=True,
                                     check=True, timeout=90)
                stats, diag = record(run.stderr)
                digest = sha256(output.read_bytes()).hexdigest(), diag
                if expected is None:
                    expected = digest
                assert digest == expected and stats["join"]["failures"] == 0, (kind, stats)
                rows.append(dict(round=round_id, mode=kind, phase_ns=stats["join"]["wall_ns"],
                                 workers_cpu_ns=sum(x["cpu_ns"] for x in stats["workers"]),
                                 roots=len(stats["roots"]), deferred_calls=sum(x["deferred_calls"] for x in stats["workers"]),
                                 failed_roots=sum(bool(x["diagnostics"]) for x in stats["roots"]),
                                 worker_diagnostics=stats["worker_diagnostics"],
                                 distinct_original_entries=stats["distinct_original_entries"],
                                 original_entries=stats["original_entries"],
                                 specialized_entries=stats["specialized_entries"]))
            print("round", round_id, flush=True)
    metrics = ("phase_ns", "workers_cpu_ns", "roots", "deferred_calls", "failed_roots",
               "distinct_original_entries", "original_entries", "specialized_entries")
    report = {kind: {field: median(row[field] for row in rows if row["mode"] == kind and row["round"] > 0)
                     for field in metrics} for kind, _ in plans}
    args.out.write_text(json.dumps(dict(
        compiler=sha256(args.compiler.read_bytes()).hexdigest(), output=expected[0], diagnostics=expected[1],
        affinity=sorted(os.sched_getaffinity(0)), medians=report, rows=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
