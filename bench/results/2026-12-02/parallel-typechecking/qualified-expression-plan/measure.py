#!/usr/bin/env python3
"""Verify qualified-name plans and compare matched cold Blot2 builds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import time


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def tree_digest(root):
    return digest("".join(f"{p.relative_to(root)}:{digest(p.read_bytes())}\n"
                          for p in sorted(root.rglob("*")) if p.is_file()).encode())


def take(compiler, flags, work, mode, jobs, kind, stats):
    env = os.environ.copy()
    env.pop("GOOSE_QUALIFIED_PLAN", None)
    if mode in {"parallel", "serial", "audit", "compact", "compact-serial", "compact-audit"}:
        env["GOOSE_QUALIFIED_PLAN"] = mode
    result = work / "out.wasm"
    report = work / "stats.json"
    args = [compiler, *flags, "--jobs", str(jobs)]
    if kind == "ir":
        args += ["--dump-ir"]
    else:
        args += ["-o", result]
        result.unlink(missing_ok=True)
    if stats:
        args += ["--wasm-stats", report]
        report.unlink(missing_ok=True)
    begin = time.perf_counter_ns()
    run = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=160)
    wall_ms = (time.perf_counter_ns() - begin) / 1e6
    if run.returncode:
        raise RuntimeError((mode, jobs, kind, run.returncode, run.stderr.decode()[-5000:]))
    lines = run.stderr.splitlines(keepends=True)
    trace = [line for line in lines if line.startswith(b"QUAL_PLAN ")]
    specs = [line for line in lines if line.startswith(b"QUAL_SPEC ")]
    warnings = b"".join(line for line in lines if not line.startswith((b"QUAL_PLAN ", b"QUAL_SPEC ")))
    emitted = run.stdout if kind == "ir" else result.read_bytes()
    row = dict(mode=mode, jobs=jobs, kind=kind, wall_ms=wall_ms,
               warnings=digest(warnings), output=digest(emitted))
    if specs:
        [line] = specs
        _, count, check = line.decode().split()
        row["specializations"] = [int(count), check]
    if mode in {"audit", "compact-audit"}:
        [line] = trace
        token_count, plans, applied, rejected, prep_ns, *extra = map(int, line.split()[1:])
        assert applied > 0
        row.update(tokens=token_count, plans=plans, applied=applied, rejected=rejected, prep_ms=prep_ns / 1e6)
        if extra:
            names = ("scope_checks", "new_root_members")
            row.update(zip(names[:len(extra)], extra, strict=True))
    if stats:
        phases = json.loads(report.read_bytes())
        assert not any(phases.get(k) for k in ("cache_hit", "life_cache_hit", "life_isl_hits"))
        row["check_ms"] = (phases["typecheck_ns"] - phases["lifetime_ns"]) / 1e6
        row["lifetime_ms"] = phases["lifetime_ns"] / 1e6
    return row


def delta_interval(samples):
    rng = random.Random(7)
    medians = sorted(statistics.median(rng.choices(samples, k=len(samples))) for _ in range(5000))
    return [medians[125], medians[4874]]


def timings(rows, modes):
    control = {r["round"]: r for r in rows if r["mode"] == modes[0] and r["round"] > 0}
    report = {}
    for mode in modes:
        selected = [r for r in rows if r["mode"] == mode and r["round"] in control]
        report[mode] = {}
        for field in ("wall_ms", "check_ms", "lifetime_ms"):
            if field in selected[0]:
                values = [r[field] for r in selected]
                deltas = [r[field] - control[r["round"]][field] for r in selected]
                report[mode][field] = dict(median=statistics.median(values),
                    delta=statistics.median(deltas), interval=delta_interval(deltas))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("blot", type=Path)
    parser.add_argument("stdlib", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--no-stats", action="store_true")
    args = parser.parse_args()
    compiler, blot, stdlib = (p.resolve() for p in (args.compiler, args.blot, args.stdlib))
    flags = [str(blot / "compiler-goose/src/main.goose"), "--stdlib", str(stdlib),
             "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
             "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    metadata = dict(compiler=digest(compiler.read_bytes()), source=tree_digest(blot), stdlib=tree_digest(stdlib),
                    flags=flags, affinity=sorted(os.sched_getaffinity(0)), load_start=os.getloadavg())
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-qualified-plan-") as work:
        expected = {}

        def append(mode, jobs, kind, index, stats=False):
            row = take(compiler, flags, Path(work), mode, jobs, kind, stats)
            actual = (row["output"], row["warnings"], row.get("specializations"))
            assert expected.setdefault(kind, actual) == actual, row
            rows.append(dict(round=index, **row))
            print(mode, jobs, kind, index, round(row["wall_ms"], 1), flush=True)

        if args.proof:
            modes = ("ordinary", "compact-audit", "compact") if args.compact else ("ordinary", "audit", "parallel")
            for jobs in (1, 4, 8):
                for kind in ("ir", "wasm"):
                    for mode in modes:
                        append(mode, jobs, kind, 0)
            summary = None
        else:
            modes = ("ordinary", "compact", "compact-serial", "control") if args.compact else (
                "ordinary", "parallel", "serial", "control")
            for index in range(args.rounds + 1):
                offset = index % len(modes)
                order = (modes[offset:] + modes[:offset])[::(-1 if (index // len(modes)) % 2 else 1)]
                for mode in order:
                    append(mode, args.jobs, "wasm", index, not args.no_stats)
            summary = timings(rows, modes)
    args.output.write_text(json.dumps(dict(**metadata, load_end=os.getloadavg(), summary=summary, rows=rows),
                                      indent=2) + "\n")


if __name__ == "__main__":
    main()
