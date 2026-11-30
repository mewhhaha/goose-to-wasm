"""Measure which parts of ordinary body checking grow compiler tables."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile

TABLES = ("nodes", "types", "symbols", "scopes", "effects", "specializations")
PHASES = ("body", "receiver-arguments", "selection", "conversion-effects")


def summarize(samples):
    phases = defaultdict(Counter)
    owners = defaultdict(Counter)
    changed = defaultdict(set)
    phase_intervals = Counter()
    for row in samples:
        owner, _, phase_id, elapsed, *counts = row
        phase = PHASES[phase_id]
        phase_intervals[phase] += 1
        phased = phases[phase]
        phased["total_ns"] += elapsed
        owner_stats = owners[owner]
        owner_stats[phase] += elapsed
        if not any(counts):
            phased["no_net_growth_ns"] += elapsed
        if not any(counts[index] for index in (1, 4, 5)):
            phased["no_net_type_effect_specialization_growth_ns"] += elapsed
        for table, count in zip(TABLES, counts, strict=True):
            if count:
                phased[f"{table}_growth_span_ns"] += elapsed
                phased[f"{table}_net_entries"] += count
                changed[owner].add(table)
    groups = {}
    for group, table_names in [
        ("all", set()),
        ("no_net_arena_growth", set(TABLES)),
        ("no_net_type_effect_specialization_growth", {"types", "effects", "specializations"}),
    ]:
        matches = [work for owner, work in owners.items() if not (changed[owner] & table_names)]
        groups[group] = {
            "owners": len(matches),
            "all_regions_ns": sum(sum(work.values()) for work in matches),
            "body_and_arguments_ns": sum(work["body"] + work["receiver-arguments"] for work in matches),
        }
    return dict(phases=phases, owners=groups, phase_intervals=phase_intervals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--entry", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--trace", required=True, type=Path)
    args = parser.parse_args()
    identity = json.loads(args.reference.read_bytes())
    command = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
               "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
               "--library", "--reachable-program", "--expansion-node-limit", "1000000",
               "-O0", "--jobs", "8"]
    env = {key: val for key, val in os.environ.items() if not key.startswith("GOOSE_CHECK_")}
    env["GOOSE_CHECK_REGION_TRACE"] = "1"
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-state-trace-") as tmp:
        output = Path(tmp) / "blot.wasm"
        for run in range(3):
            result = subprocess.run([*command, "-o", output], capture_output=True, env=env,
                                    check=True, timeout=150)
            diagnostics, samples = [], []
            for line in result.stderr.splitlines(keepends=True):
                if line.startswith(b"CHECK_REGION "):
                    samples.append(tuple(map(int, line.split()[1:])))
                else:
                    diagnostics.append(line)
            assert sha256(b"".join(diagnostics)).hexdigest() == identity["stderr"]
            assert sha256(output.read_bytes()).hexdigest() == identity["wasm"]
            rows.append(summarize(samples))
            print(f"Round {run} matched", flush=True)
    with gzip.open(args.trace, "wt") as stream:
        stream.writelines(" ".join(map(str, sample)) + "\n" for sample in samples)
    summary = {}
    for category, entries in rows[0].items():
        if category == "phase_intervals":
            summary[category] = {key: median(r[category][key] for r in rows) for key in entries}
        else:
            summary[category] = {
                group: {key: median(r[category][group].get(key, 0) for r in rows) for key in fields}
                for group, fields in entries.items()
            }
    args.out.write_text(json.dumps(dict(compiler=sha256(args.compiler.read_bytes()).hexdigest(),
                                         flags=list(map(str, command[1:])),
                                         wasm=identity["wasm"], stderr=identity["stderr"],
                                         affinity=sorted(os.sched_getaffinity(0)),
                                         tables=TABLES, summary=summary, rounds=rows),
                                   indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
