#!/usr/bin/env python3
"""Verify and time a single retained worker at Blot2's lower-body boundaries."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import time


NAMES = {
    546908: "lower", 548125: "lowerOwned", 539876: "allBindings",
    542932: "allBodies", 545113: "finish", 549756: "check",
    660668: "compile",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def trace_rows(log):
    bodies = {"P": {}, "W": {}}
    keys, frames = defaultdict(list), defaultdict(list)
    fork, work, reaped = None, None, None
    transfers = []
    snapshot = {}
    postcheck = defaultdict(list)
    postcheck_inputs = {}
    postcheck_layout = {}
    postcheck_promotion = {}
    names = ("start", "end", "frames", "specs", "types", "effects", "nodes", "symbols", "warnings", "errors")
    for line in log.decode().splitlines():
        event, *values = line.split()
        if event == "LOWER_BODY":
            side, fn, *data = values
            name = NAMES[int(fn)]
            assert name not in bodies[side]
            row = dict(zip(names, map(int, data), strict=True))
            row["ms"] = (row["end"] - row["start"]) / 1e6
            bodies[side][name] = row
        elif event in ("LOWER_KEY", "LOWER_FRAME"):
            side, fn, position, *fields = values
            rows = keys if event == "LOWER_KEY" else frames
            key = side, NAMES[int(fn)]
            assert int(position) == len(rows[key])
            rows[key].append(fields if event == "LOWER_KEY" else fields[1:])
        elif event == "LOWER_FORK":
            fn, start, end, started = map(int, values)
            fork = dict(function=fn, start=start, end=end, success=bool(started))
        elif event == "LOWER_STAGGER_FORK":
            start, end, started = map(int, values)
            snapshot["earlier_fork"] = dict(start=start, end=end, success=bool(started))
        elif event == "LOWER_SHARED_FORK":
            start, end, started = map(int, values)
            snapshot["shared_fork"] = dict(start=start, end=end, success=bool(started))
        elif event == "LOWER_WORK":
            start, end, errors, warnings = map(int, values)
            work = dict(start=start, end=end, ms=(end-start) / 1e6, errors=errors, warnings=warnings)
        elif event == "LOWER_REAP":
            [reaped] = map(int, values)
        elif event == "LOWER_TRANSFER":
            state, side, item, ns = values
            transfers.append(dict(state=state, side=int(side), item=int(item), ns=int(ns)))
        elif event == "LOWER_COW_WINDOW":
            elapsed, user, system, faults = map(int, values)
            snapshot["prefix"] = dict(ms=elapsed / 1e6, user_ms=user / 1e3,
                                      system_ms=system / 1e3, minor_faults=faults)
        elif event == "LOWER_COW_OMIT":
            ranges, pages, elapsed = map(int, values)
            snapshot["omitted"] = dict(ranges=ranges, pages=pages, ms=elapsed / 1e6)
        elif event == "LOWER_COW_SCRATCH":
            ranges, size, elapsed = map(int, values)
            snapshot["scratch"] = dict(ranges=ranges, bytes=size, ms=elapsed / 1e6)
        elif event == "LOWER_COW_MISS":
            table, page = map(int, values)
            snapshot["miss"] = dict(table=table, page=page)
        elif event == "LOWER_NODE_LAYOUT":
            stage, page, pages, rows, width, alignment = map(int, values)
            snapshot.setdefault("node_layout", {})[("early", "late")[stage]] = dict(
                page=page, pages=pages, rows=rows, width=width, alignment=alignment)
        elif event == "LOWER_NODE_WINDOWS":
            stage, ranges, pages, copies = map(int, values)
            snapshot.setdefault("node_windows", {})[("early", "late")[stage]] = dict(
                ranges=ranges, pages=pages, copy_ranges=copies)
        elif event in ("LOWER_PROJECTION_PACK", "LOWER_PROJECTION_MAP"):
            ranges, size, elapsed = map(int, values)
            snapshot["projection_" + event.rsplit("_", 1)[-1].lower()] = dict(
                ranges=ranges, bytes=size, ms=elapsed / 1e6)
        elif event == "LOWER_PROJECTION_REJECT":
            snapshot["projection_reject"] = values[0]
        elif event == "LIVE_POST_PHASE":
            phase, *counters = values
            elapsed, thread_user, thread_system, thread_faults, thread_switches, user, system, faults, switches = (
                map(int, counters)
            )
            postcheck[phase].append(dict(ms=elapsed / 1e6, user_ms=user / 1e6, system_ms=system / 1e6,
                                         minor_faults=faults, involuntary_switches=switches,
                                         thread_user_ms=thread_user / 1e6, thread_system_ms=thread_system / 1e6,
                                         thread_faults=thread_faults, thread_switches=thread_switches))
        elif event == "LIVE_POST_LAYOUT":
            name, *counters = values
            size, resident, huge = map(int, counters)
            postcheck_layout[name] = dict(bytes=size, resident_kib=resident, huge_kib=huge)
        elif event == "LIVE_POST_INPUT":
            name, count, fingerprint = values
            postcheck_inputs[name] = dict(count=int(count), fingerprint=fingerprint)
        elif event == "LIVE_POST_PROMOTE":
            name, accepted, eligible = values
            postcheck_promotion[name] = dict(accepted=int(accepted), eligible=int(eligible))
        elif event not in ("LOWER_UNAVAILABLE", "LIVE_REVERSE_WRITE_TABLE", "LIVE_REVERSE_WRITES",
                          "LOWER_LEDGER_START", "LOWER_SPEC", "LOWER_CUT", "LOWER_COW_TABLE", "LOWER_COW_RANGE",
                          "LIVE_POST_ATTEMPT"):
            raise ValueError(line)
    equality = {}
    for name in sorted(bodies["P"].keys() & bodies["W"].keys()):
        ordered, worker = bodies["P"][name], bodies["W"][name]
        row = dict(ready_ms=(worker["end"] - ordered["start"]) / 1e6,
                   added_specs=worker["specs"] - ordered["specs"],
                   extra_frames=worker["frames"] - ordered["frames"])
        if frames:
            for label, grouped in (("keys", keys), ("frames", frames)):
                a, b = grouped[("P", name)], grouped[("W", name)]
                row[f"{label}_equal"] = a == b
                first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                if a != b:
                    row[f"{label}_difference"] = [first, a[first:first+1], b[first:first+1]]
        equality[name] = row
    return dict(bodies=bodies, comparisons=equality, fork=fork, work=work, reaped=reaped, transfers=transfers,
                **({"snapshot": snapshot} if snapshot else {}),
                **({"postcheck": dict(postcheck)} if postcheck else {}),
                **({"postcheck_inputs": postcheck_inputs} if postcheck_inputs else {}),
                **({"postcheck_layout": postcheck_layout} if postcheck_layout else {}),
                **({"postcheck_promotion": postcheck_promotion} if postcheck_promotion else {}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("compiler", "entry", "stdlib", "reference", "report"):
        p.add_argument(arg, type=Path)
    p.add_argument("modes", nargs="+")
    p.add_argument("--rounds", default=1, type=int)
    p.add_argument("--jobs", default=8, type=int)
    p.add_argument("--ir", action="store_true")
    p.add_argument("--trace", action="store_true")
    p.add_argument("--plan", type=Path)
    p.add_argument("--compact-plan", type=Path)
    p.add_argument("--alternate", nargs=2, metavar=("CUT", "COMPACT_PLAN"))
    p.add_argument("--require", type=int, default=0, help="Number of installed bodies to require in the install arm")
    p.add_argument("--state", action="store_true", help="Compare ordered specialization tables with the first build")
    p.add_argument("--stats", action="store_true", help="Record a separate phase timing series")
    p.add_argument("--install-at", default="headers")
    install_workers = ("compile", "compile-omit", "compile-track", "compile-wipe", "compile-omit-wipe",
                       "compile-pair", "compile-pair-omit", "compile-pair-omit-project", "compile-track-lower",
                       "compile-stagger", "compile-stagger-omit", "compile-stagger-omit-pmd",
                       "compile-stagger-track", "compile-stagger-shared", "compile-stagger-shared-track",
                       "compile-stagger-shared-omit-pmd", "siblings")
    p.add_argument("--install-worker", choices=install_workers)
    p.add_argument("--alternate-worker", choices=install_workers)
    p.add_argument("--alternate-snapshot-plan", type=Path)
    p.add_argument("--alternate-stagger-plan", type=Path)
    p.add_argument("--alternate-early-node-plan", type=Path)
    p.add_argument("--alternate-wait", action="store_true", help="Use the same bounded wait in the alternate arm")
    p.add_argument("--alternate-promote", choices=("inputs", "extras"), help="Promote lifetime inputs in the alternate arm")
    p.add_argument("--alternate-fresh-scratch", action="store_true", help="Use dedicated lifetime scratch in the alternate arm")
    p.add_argument("--wait-us", type=int, default=3_000)
    args = p.parse_args()
    if not 0 <= args.wait_us <= 50_000:
        p.error("--wait-us must be between 0 and 50000")
    expected = json.loads(args.reference.read_bytes())["expected"]
    start_load = os.getloadavg()
    mode_names, rows = args.modes, []
    env = dict(os.environ)
    for key in ("GOOSE_LOWER_BATCH_AT", "GOOSE_LOWER_BATCH", "GOOSE_LOWER_BATCH_TRACE",
                "GOOSE_LOWER_TRANSFER_DIR", "GOOSE_LOWER_INSTALL", "GOOSE_LOWER_STATE", "GOOSE_LOWER_PARALLEL_PACK",
                "GOOSE_LOWER_WAIT_US", "GOOSE_LOWER_PARALLEL_APPLY", "GOOSE_LOWER_EARLY_PREFLIGHT"):
        env.pop(key, None)
    flags = [args.entry.resolve(), "--stdlib", args.stdlib.resolve(), "--target", "wasm-direct",
             "--wasm-memory64", "--wasm-max-pages", "65536", "--library", "--reachable-program",
             "--expansion-node-limit", "1000000", "-O0", "--jobs", str(args.jobs)]
    with tempfile.TemporaryDirectory(prefix="goose-lower-batch-") as tmp:
        mode = "ir" if args.ir else "wasm"
        out = Path(tmp) / mode
        state = Path(tmp) / "specializations"
        stats = Path(tmp) / "stats.json"
        expected_state = None
        command = [args.compiler.resolve(), *flags, *(["--dump-ir"] if args.ir else ["-o", out])]
        if args.stats:
            assert not args.ir
            command.extend(("--wasm-stats", stats))
        for r in range(args.rounds):
            offset = r % len(mode_names)
            order = mode_names[offset:] + mode_names[:offset]
            if (r // len(mode_names)) % 2:
                order.reverse()
            for name in order:
                options = env.copy()
                if args.state:
                    state.unlink(missing_ok=True)
                    options["GOOSE_LOWER_STATE"] = str(state)
                if name != "ordinary":
                    cut, _, batch = name.partition(":")
                    options["GOOSE_LOWER_BATCH_AT"] = args.install_at if cut == "install" else cut
                    if cut == "install":
                        assert args.plan
                        plan = args.plan
                        if batch in ("sparse", "fast", "fast-wait"):
                            assert args.compact_plan
                            plan = args.compact_plan
                        options["GOOSE_LOWER_TRANSFER_DIR"] = str(plan.resolve())
                        options["GOOSE_LOWER_INSTALL"] = "1"
                        if args.install_worker:
                            options["GOOSE_LOWER_BATCH"] = args.install_worker
                        if batch in ("parallel", "wait", "sparse", "lanes", "fast", "fast-wait"):
                            options["GOOSE_LOWER_PARALLEL_PACK"] = "1"
                        if batch in ("lanes", "fast", "fast-wait"):
                            options["GOOSE_LOWER_PARALLEL_APPLY"] = "1"
                            options["GOOSE_LOWER_EARLY_PREFLIGHT"] = "1"
                        if batch in ("wait", "fast-wait"):
                            options["GOOSE_LOWER_WAIT_US"] = str(args.wait_us)
                        if batch == "alternate":
                            assert args.alternate
                            alternate_cut, alternate_plan = args.alternate
                            options.update(GOOSE_LOWER_BATCH_AT=alternate_cut,
                                           GOOSE_LOWER_TRANSFER_DIR=str(Path(alternate_plan).resolve()),
                                           GOOSE_LOWER_PARALLEL_PACK="1", GOOSE_LOWER_PARALLEL_APPLY="1",
                                           GOOSE_LOWER_EARLY_PREFLIGHT="1")
                            if args.alternate_worker:
                                options["GOOSE_LOWER_BATCH"] = args.alternate_worker
                            if args.alternate_snapshot_plan:
                                options["GOOSE_LOWER_COW_PLAN"] = str(args.alternate_snapshot_plan.resolve())
                            if args.alternate_stagger_plan:
                                options["GOOSE_LOWER_STAGGER_PLAN"] = str(args.alternate_stagger_plan.resolve())
                            if args.alternate_early_node_plan:
                                options["GOOSE_LOWER_EARLY_NODE_PLAN"] = str(args.alternate_early_node_plan.resolve())
                            if args.alternate_wait:
                                options["GOOSE_LOWER_WAIT_US"] = str(args.wait_us)
                            if args.alternate_promote:
                                options["GOOSE_POSTCHECK_PROMOTE"] = args.alternate_promote
                            if args.alternate_fresh_scratch:
                                options["GOOSE_POSTCHECK_SCRATCH_FRESH"] = "1"
                    elif batch:
                        options["GOOSE_LOWER_BATCH"] = batch
                    if args.trace:
                        options["GOOSE_LOWER_BATCH_TRACE"] = "1"
                if not args.ir:
                    out.unlink(missing_ok=True)
                if args.stats:
                    stats.unlink(missing_ok=True)
                before = resource.getrusage(resource.RUSAGE_CHILDREN)
                began = time.perf_counter_ns()
                with out.open("wb") if args.ir else open(os.devnull, "wb") as stream:
                    run = subprocess.run(command, env=options, cwd=tmp, stdout=stream, stderr=subprocess.PIPE,
                                         timeout=180, check=True)
                ms = (time.perf_counter_ns() - began) / 1e6
                after = resource.getrusage(resource.RUSAGE_CHILDREN)
                logs = run.stderr.splitlines(keepends=True)
                prefixes = (b"LOWER_", b"LIVE_REVERSE_WRITE_TABLE ", b"LIVE_REVERSE_WRITES ",
                            b"LIVE_POST_PHASE ", b"LIVE_POST_ATTEMPT ", b"LIVE_POST_INPUT ", b"LIVE_POST_LAYOUT ",
                            b"LIVE_POST_PROMOTE ")
                trace = b"".join(row for row in logs if row.startswith(prefixes))
                warnings = hashlib.sha256(b"".join(row for row in logs if not row.startswith(prefixes))).hexdigest()
                output = sha(out)
                assert (output, warnings) == (expected[mode], expected["warnings"]), (name, output, warnings, run.stderr[-1200:])
                state_output = sha(state) if args.state else None
                if expected_state is None:
                    expected_state = state_output
                assert expected_state == state_output, (name, expected_state, state_output)
                trials = trace_rows(trace)
                if name not in ("ordinary", "observe"):
                    launches = [trials["fork"], trials.get("snapshot", {}).get("earlier_fork")]
                    launches = [launch for launch in launches if launch]
                    assert launches and all(launch["success"] for launch in launches) and trials["reaped"] == 0, (name, trace[-1500:])
                installs = sum(item["state"] == "installed" for item in trials["transfers"])
                if name.startswith("install"):
                    assert installs >= args.require, (installs, trials["transfers"])
                if args.trace:
                    path = args.report.with_name(f"{args.report.stem}-{r+1}-{name.replace(':', '-')}.log.gz")
                    path.write_bytes(gzip.compress(trace, mtime=0))
                row = dict(mode=name, round=r+1, ms=ms, output=output, warnings=warnings, **trials)
                row.update(user_ms=(after.ru_utime - before.ru_utime) * 1000,
                           system_ms=(after.ru_stime - before.ru_stime) * 1000,
                           minor_faults=after.ru_minflt - before.ru_minflt)
                if args.state:
                    row["ordered_state"] = state_output
                if args.stats:
                    phases = json.loads(stats.read_bytes())
                    row.update(parse_ms=phases["parse_ns"] / 1e6,
                               check_ms=(phases["typecheck_ns"] - phases["lifetime_ns"]) / 1e6,
                               lifetime_ms=phases["lifetime_ns"] / 1e6,
                               backend_ms=phases["backend_ns"] / 1e6)
                rows.append(row)
                print(name, round(ms, 1),
                      {k: (round(v["ready_ms"], 2), v["added_specs"], v.get("keys_equal"))
                       for k, v in trials["comparisons"].items()}, flush=True)
    args.report.write_text(json.dumps(dict(compiler_sha256=sha(args.compiler), kind=mode, jobs=args.jobs,
                                          flags=list(map(str, flags)), processors=sorted(os.sched_getaffinity(0)),
                                          loads=[start_load, os.getloadavg()],
                                          rows=rows), indent=2) + "\n")

if __name__ == "__main__":
    main()
