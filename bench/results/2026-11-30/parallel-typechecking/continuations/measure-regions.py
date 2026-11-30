"""Trace exclusive serial checker regions and verify the resulting Blot2 artifact."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile


PHASES = ("body_between_calls", "receiver_and_arguments", "overload_and_specialization", "defaults_and_effects")


def measures(samples):
    phases = {}
    for phase, label in enumerate(PHASES):
        intervals = [ns for _, _, kind, ns in samples if kind == phase]
        owners = Counter()
        for owner, _, kind, ns in samples:
            if kind == phase:
                owners[owner] += ns
        ascending = sorted(intervals)
        total = sum(intervals)
        phases[label] = dict(
            intervals=len(intervals), owners=len(owners), summed_ms=total / 1e6,
            median_us=statistics.median(ascending) / 1e3,
            p95_us=ascending[int(len(ascending) * .95) - 1] / 1e3,
            p99_us=ascending[int(len(ascending) * .99) - 1] / 1e3,
            above_50us_ms=sum(n for n in intervals if n >= 50000) / 1e6,
            top_100_owners_ms=sum(n for _, n in owners.most_common(100)) / 1e6)
    return phases


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", type=Path, required=True)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--stdlib", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True, help="Blot2 verification JSON")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    command = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
               "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
               "--library", "--reachable-program", "--expansion-node-limit", "1000000",
               "--jobs", "8", "-O0"]
    env = dict(os.environ, GOOSE_CHECK_REGION_TRACE="1")
    for key in ("GOOSE_CHECK_WIDE_BODIES", "GOOSE_CHECK_PARALLEL_FIELDS",
                "GOOSE_CHECK_CALL_CONTINUATIONS", "GOOSE_CHECK_BATCH_STATS"):
        env.pop(key, None)
    expected = json.loads(args.reference.read_bytes())["checks"][0]
    rounds = []
    raw = []
    with tempfile.TemporaryDirectory(prefix="goose-serial-check-regions-") as tmp:
        directory = Path(tmp)
        out = directory / "out.wasm"
        stats = directory / "stats.json"
        for i in range(3):
            run = subprocess.run([*command, "-o", out, "--wasm-stats", stats],
                                 cwd=directory, env=env, capture_output=True, check=True, timeout=150)
            samples, diagnostics = [], []
            for line in run.stderr.splitlines(keepends=True):
                if line.startswith(b"CHECK_REGION "):
                    samples.append(tuple(map(int, line.split()[1:])))
                else:
                    diagnostics.append(line)
            assert all(kind in range(len(PHASES)) and ns >= 0 for _, _, kind, ns in samples)
            assert sha256(out.read_bytes()).hexdigest() == expected["wasm"]
            assert sha256(b"".join(diagnostics)).hexdigest() == expected["stderr"]
            phases = measures(samples)
            data = json.loads(stats.read_bytes())
            rounds.append(dict(phases=phases, typecheck_minus_lifetime_ms=(data["typecheck_ns"] - data["lifetime_ns"]) / 1e6))
            raw.append(samples)
            print(i, {key: round(value["summed_ms"], 3) for key, value in phases.items()}, flush=True)
    summary = {name: {key: statistics.median(round_["phases"][name][key] for round_ in rounds)
                      for key in rounds[0]["phases"][name]} for name in PHASES}
    result = dict(command=list(map(str, command)), compiler_sha256=sha256(args.compiler.read_bytes()).hexdigest(),
                  wasm=expected["wasm"], stderr=expected["stderr"], phases=list(PHASES),
                  summary=summary, rounds=rounds, raw=raw)
    args.out.write_text(json.dumps(result, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
