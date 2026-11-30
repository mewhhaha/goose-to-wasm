"""Check native private snapshots against the frozen ordered compiler."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def digest(path):
    with path.open("rb") as stream:
        result = sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            result.update(chunk)
        return result.hexdigest()


def record(log):
    result = dict(workers=[], roots=[], offers=[], worker_diagnostics=[])
    bodies = Counter()
    deferred = Counter()
    diagnostics = []
    for line in log.splitlines(keepends=True):
        prefix, _, rest = line.partition(b" ")
        if prefix == b"SNAPSHOT_DIAGNOSTIC":
            result["worker_diagnostics"].append(rest.decode().strip())
        elif not prefix.startswith(b"SNAPSHOT_"):
            diagnostics.append(line)
        else:
            values = list(map(int, rest.split()))
            if prefix == b"SNAPSHOT_BASE":
                result["base"] = dict(zip(
                    ["nodes", "symbols", "types", "scopes", "specializations", "diagnostics"],
                    values, strict=True))
            elif prefix == b"SNAPSHOT_WORKER":
                result["workers"].append(dict(zip(
                    ["slot", "roots", "cpu_ns", "wall_ns", "attempts", "accepted",
                     "handoff_ns", "bodies"], values, strict=True)))
            elif prefix == b"SNAPSHOT_ROOT":
                result["roots"].append(dict(zip(
                    ["slot", "node", "ns", "nodes", "symbols", "types", "scopes",
                     "specializations", "diagnostics"], values, strict=True)))
            elif prefix == b"SNAPSHOT_BODY":
                _, node, origin = values
                bodies[(node if origin < 0 else origin, origin >= 0)] += 1
            elif prefix == b"SNAPSHOT_OFFER":
                result["offers"].append(values)
            elif prefix == b"SNAPSHOT_DEFERRED":
                slot, calls = values
                deferred[slot] = calls
            elif prefix == b"SNAPSHOT_JOIN":
                result["join"] = dict(zip(["slots", "failures", "wall_ns"], values, strict=True))
            elif prefix == b"SNAPSHOT_TAKEOVER":
                result["takeover"] = values[0]
            elif prefix == b"SNAPSHOT_ORDERED_TIMES":
                result["ordered_times"] = values
            elif prefix == b"SNAPSHOT_ORDERED_RESULT":
                result["ordered_result"] = values
            else:
                result.setdefault("ordered_differences", []).append(values)
    if bodies:
        result["original_entries"] = sum(count for (_, instanced), count in bodies.items() if not instanced)
        result["distinct_original_entries"] = sum(not instanced for _, instanced in bodies)
        result["specialized_entries"] = sum(count for (_, instanced), count in bodies.items() if instanced)
        result["distinct_specialization_origins"] = sum(instanced for _, instanced in bodies)
    for row in result["workers"]:
        row["deferred_calls"] = deferred[row["slot"]]
    result["worker_diagnostics"].sort()
    result["workers"].sort(key=lambda row: row["slot"])
    result["roots"].sort(key=lambda row: (row["slot"], row["node"]))
    result["offers"].sort()
    return result, sha256(b"".join(diagnostics)).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--entry", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--target-node", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    args = parser.parse_args()
    argv = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
            "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
            "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    allowed = {k: v for k, v in os.environ.items()
               if not (k.startswith("GOOSE_COW_") or k.startswith("GOOSE_CHECK_"))}
    rows = []
    fingerprints = {}
    with tempfile.TemporaryDirectory(prefix="goose-snapshot-") as path, gzip.open(args.raw, "wb") as raw:
        work = Path(path)
        empty_plan = work / "empty.txt"
        empty_plan.write_text("-1\n" * 8)
        for mode, jobs, ir in [
            ("control", 1, False), ("control", 8, False),
            ("empty", 8, False),
            ("shards", 1, False), ("shards", 2, False), ("shards", 8, False),
            ("interfaces", 1, False), ("interfaces", 2, False), ("interfaces", 8, False),
            ("ordered", 1, False), ("ordered", 8, False), ("takeover", 1, False), ("takeover", 8, False),
            ("control", 1, True), ("shards", 8, True), ("ordered", 8, True), ("takeover", 8, True),
        ]:
            env = allowed.copy()
            if mode == "interfaces":
                env["GOOSE_COW_CHECK_INTERFACES"] = "1"
            if mode in ("empty", "shards", "interfaces"):
                plan = empty_plan if mode == "empty" else args.plan.resolve()
                env["GOOSE_COW_CHECK_PLAN"] = str(plan)
            if mode == "takeover":
                env["GOOSE_COW_ORDERED_TAKEOVER"] = "1"
            if mode in ("ordered", "takeover"):
                env["GOOSE_COW_ORDERED_NODE"] = str(args.target_node)
            out = work / "out"
            cmd = [*argv, "--jobs", str(jobs)]
            cmd += ["--dump-ir"] if ir else ["-o", out]
            start = time.perf_counter_ns()
            if ir:
                with out.open("wb") as output:
                    proc = subprocess.run(cmd, stdout=output, stderr=subprocess.PIPE, env=env, cwd=work, timeout=180)
            else:
                proc = subprocess.run(cmd, capture_output=True, env=env, cwd=work, timeout=180)
            elapsed_ns = time.perf_counter_ns() - start
            raw.write(f"CASE {mode} {jobs} {int(ir)}\n".encode())
            raw.write(proc.stderr)
            assert proc.returncode == 0, (mode, jobs, ir, proc.stderr[-3000:])
            observed, diag = record(proc.stderr)
            identity = (digest(out), diag)
            fingerprints.setdefault(ir, identity)
            assert identity == fingerprints[ir], (mode, jobs, ir, identity, fingerprints[ir])
            if mode == "takeover":
                assert observed["takeover"] == args.target_node, observed
            if mode == "ordered":
                sections, diffs, _, error = observed["ordered_result"]
                assert (sections, diffs, error) == (28, 0, 0), observed
            if mode in ("shards", "interfaces", "empty"):
                assert observed["join"]["failures"] == 0
                assert len(observed["workers"]) == jobs
                if mode != "empty":
                    assert all(row["accepted"] for row in observed["workers"]), observed["workers"]
            print(mode, jobs, ir, observed.get("ordered_result", observed.get("join")), flush=True)
            rows.append(dict(mode=mode, jobs=jobs, ir=ir, elapsed_ns=elapsed_ns,
                             output=identity[0], diagnostics=identity[1], **observed))
    args.out.write_text(json.dumps(dict(
        executable=digest(args.compiler), plan=digest(args.plan),
        flags=list(map(str, argv[1:])), affinity=sorted(os.sched_getaffinity(0)), rows=rows),
        indent=2) + "\n")


if __name__ == "__main__":
    main()
