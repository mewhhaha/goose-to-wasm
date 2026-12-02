"""Compare the ordered store probe with the current lifetime checker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time


COUNTERS = ("transfers", "same_partition", "same_transfer", "exact_class", "shadow_checks",
            "mismatches", "own_storage_on_miss_or_shadow")
REGION_COUNTERS = ("lookups", "hits", "skipped_steps", "shadow_checks", "mismatches", "rejected",
                   "contents_changes", "alias_changes", "cell_changes", "other_changes",
                   "watched_misses", "watched_hits", "watched_cold_uses")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tree_digest(path):
    hashes = (f"{file.relative_to(path)}:{digest(file.read_bytes())}\n"
              for file in sorted(path.rglob("*")) if file.is_file())
    return digest("".join(hashes).encode())


def observe(compiler, entry, stdlib, work, jobs, mode, *, library=False, fingerprints=False,
            forced=False, frame=None, region=None):
    output = work / "out.wasm"
    stats_path = work / "stats.json"
    output.unlink(missing_ok=True)
    stats_path.unlink(missing_ok=True)
    cmd = [compiler, entry, "--stdlib", stdlib, "--target", "wasm-direct", "--wasm-memory64",
           "--wasm-max-pages", "65536", "--jobs", str(jobs), "-O0", "--wasm-stats", stats_path, "-o", output]
    if library:
        cmd.extend(["--library", "--reachable-program", "--expansion-node-limit", "1000000"])
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("GOOSE_ORDERED_", "GOOSE_REGION", "GOOSE_SCHEDULE"))}
    if mode in ("shadow", "fast") and region is None:
        env["GOOSE_ORDERED_STORE"] = mode
    if region is not None:
        env.update(region)
        if mode in ("shadow", "fast"):
            env["GOOSE_REGION"] = mode
    if fingerprints:
        env["GOOSE_ORDERED_FP"] = "1"
    if forced:
        env["GOOSE_ORDERED_FORCE_CLASSES"] = "1"
    if frame is not None:
        env["GOOSE_ORDERED_FRAME"] = str(frame)
    resources = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=120)
    wall = (time.perf_counter_ns() - start) / 1e6
    end = resource.getrusage(resource.RUSAGE_CHILDREN)
    diagnostics, state, events, counts, region_counts, region_sites = [], [], [], [], [], []
    call_counts, call_order, prepared_counts, schedule = [], [], [], []
    for line in proc.stderr.splitlines(keepends=True):
        if line.startswith(b"ORDEREDSTORE "):
            counts.append(dict(zip(COUNTERS, map(int, line.split()[1:]), strict=True)))
        elif line.startswith(b"READREGION "):
            _, pass_field, *values = line.split()
            region_counts.append(dict(passn=int(pass_field.split(b"=")[1]),
                                      **dict(zip(REGION_COUNTERS, map(int, values), strict=True))))
        elif line.startswith(b"REGIONSITES "):
            counters = ("contents_uses", "contents_bypasses", "contents_recorded",
                        "readback_uses", "readback_bypasses", "readback_recorded")
            region_sites.append(dict(zip(counters, map(int, line.split()[1:]), strict=True)))
        elif line.startswith(b"CALLREGION "):
            counters = ("recorded_edges", "entry_rejects", "assumption_rejects",
                        "effect_rejects", "skipped_edges", "skipped_edges_with_stores")
            call_counts.append(dict(zip(counters, map(int, line.split()[1:]), strict=True)))
        elif line.startswith(b"CALLORDER "):
            call_order.append(line)
        elif line.startswith(b"CALLPREP "):
            counters = ("recorded_maps", "skipped_prefixes", "assumption_checks", "body_entries", "effect_replays")
            values = list(map(int, line.split()[1:]))
            if len(values) > len(counters):
                counters += ("arena_rejects", "map_entries", "read_records")
            prepared_counts.append(dict(zip(counters, values, strict=True)))
        elif line.startswith(b"SCHEDULE"):
            schedule.append(line.decode().strip())
        elif line.startswith(b"ORDEREVENT "):
            fields = line.decode().split()
            events.append([fields[1], *map(int, fields[2:])])
        elif line.startswith(b"LIFEFP "):
            state.append(line)
        else:
            diagnostics.append(line)
    assert all(row["mismatches"] == 0 for row in counts), counts
    result = {
        "wall_ms": wall, "cpu_ms": 1000 * (end.ru_utime + end.ru_stime - resources.ru_utime - resources.ru_stime),
        "wasm": digest(output.read_bytes()) if output.exists() else None,
        "diagnostics": digest(b"".join(diagnostics)), "exit": proc.returncode,
    }
    if stats_path.exists():
        stats = json.loads(stats_path.read_bytes())
        result.update(lifetime_ms=stats["lifetime_ns"] / 1e6, islands=stats["life_isl_hits"])
    if counts:
        result["counts"] = counts
    if region_counts:
        result["region_counts"] = region_counts
    if region_sites:
        result["region_sites"] = region_sites
    if call_counts:
        result["call_counts"] = call_counts
    if prepared_counts:
        result["prepared_counts"] = prepared_counts
    if call_order:
        result.update(call_order=digest(b"".join(call_order)), call_order_events=len(call_order))
    if state:
        result.update(state=digest(b"".join(state)), state_lines=len(state))
        if schedule:
            result["pass_states"] = [line.decode().strip() for line in state]
    if schedule:
        result["schedule"] = schedule
    return result, events, b"".join(diagnostics)


def benchmark(args, work):
    source = args.entry.resolve()
    stdlib = args.stdlib.resolve()
    modes = args.modes
    rows = []
    trace = None
    for trial in range(args.rounds + 1):
        rotate = trial % len(modes)
        expected = None
        for mode in modes[rotate:] + modes[:rotate]:
            executable = args.reference if mode == "reference" else args.probe
            row, events, diagnostics = observe(executable.resolve(), source, stdlib, work, args.jobs,
                                              mode, library=args.library, fingerprints=args.fingerprints,
                                              frame=args.trace_frame)
            assert row["exit"] == 0, diagnostics.decode()
            signature = (row["wasm"], row["diagnostics"], row.get("state"))
            if expected is None:
                expected = signature
            assert signature == expected, (row, expected)
            if args.trace_frame is not None:
                assert events, (trial, mode)
                if trace is None:
                    trace = events
                assert events == trace, (trial, mode)
            rows.append(dict(trial=trial, mode=mode, **row))
        print(f"Round {trial + 1}/{args.rounds + 1}", flush=True)
    retained = [row for row in rows if row["trial"]]
    summary = {mode: {key: statistics.median(row[key] for row in retained if row["mode"] == mode)
                      for key in ("wall_ms", "cpu_ms", "lifetime_ms")}
               for mode in modes} if retained else {}
    if "control" in modes and "fast" in modes and retained:
        pair = {(row["trial"], row["mode"]): row for row in retained}
        summary["paired_fast_minus_control"] = {
            key: statistics.median(pair[i, "fast"][key] - pair[i, "control"][key] for i in range(1, args.rounds + 1))
            for key in ("wall_ms", "cpu_ms", "lifetime_ms")}
    print(json.dumps(summary, indent=2))
    return {"entry": os.path.relpath(source), "source_tree": tree_digest(args.source_tree.resolve()),
            "stdlib": tree_digest(stdlib), "jobs": args.jobs, "library": args.library, "rows": rows,
            "summary": summary, **({"trace_frame": args.trace_frame, "events": trace} if trace else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("entry", "source-tree", "stdlib", "probe", "reference", "output"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--modes", nargs="+", choices=["reference", "control", "shadow", "fast"],
                        default=["reference", "control", "fast"])
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--library", action="store_true")
    parser.add_argument("--fingerprints", action="store_true")
    parser.add_argument("--trace-frame", type=int)
    args = parser.parse_args()
    report = {"source": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "compiler": {key: digest(getattr(args, key).read_bytes()) for key in ("reference", "probe")},
              "toolchain": subprocess.check_output(["clang-23", "--version"], text=True).splitlines()[0],
              "load_start": os.getloadavg()}
    with tempfile.TemporaryDirectory(prefix="goose-ordered-") as tmp:
        report.update(benchmark(args, Path(tmp)))
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
