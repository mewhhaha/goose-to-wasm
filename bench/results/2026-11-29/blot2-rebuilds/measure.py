"""Time paired builds on a private copy of the snapshot-78 Blot2 workload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(path):
    h = hashlib.sha256()
    for p in sorted(path.rglob("*")):
        if p.is_file():
            h.update(f"{p.relative_to(path)}:{digest(p)}\n".encode())
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilers", nargs="+", type=Path)
    parser.add_argument("--blot", type=Path, default=ROOT / "build/blot2-head-probe")
    parser.add_argument("--stdlib", type=Path, default=ROOT / "stdlib")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    bins = [p.resolve() for p in args.compilers]
    host = ROOT / "build/bin/goose-wtime-aot"
    stdlib = args.stdlib.resolve()
    report = dict(system=platform.platform(), load_start=os.getloadavg(), blot=tree_digest(args.blot),
                  stdlib=tree_digest(stdlib), host=digest(host), jobs=8, rounds=args.rounds,
                  compilers=[dict(path=str(p), sha256=digest(p)) for p in bins], results={})
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        src = tmp / "blot"
        shutil.copytree(args.blot, src)
        entry = src / "compiler-goose/src/main.goose"
        file = entry.with_name("compile.goose")
        initial = file.read_text()
        anchor = "fn compile("
        brace = initial.index("{", initial.index(anchor)) + 1
        for r in range(args.rounds):
            for phase in ("cold-O0", "cold-O2", "prime", "unchanged", "scalar", "structural"):
                edit = ""
                if phase == "scalar":
                    edit = f" var probe: i64 = {r}; probe += 1; "
                if phase == "structural":
                    items = ", ".join(str(i) for i in range(r + 2))
                    edit = f" var probe: u8[>..] = [{items}]; var view: u8[>..]& = probe; if view.len > 1000 {{ view.push(1); }} "
                file.write_text(initial[:brace] + edit + initial[brace:])
                seen = set()
                for i in (range(len(bins)) if r % 2 == 0 else reversed(range(len(bins)))):
                    cache = tmp / f"cache-{i}-{r}"
                    wasm = tmp / f"out-{i}.wasm"
                    stats = tmp / "stats.json"
                    flags = [entry, "--stdlib", stdlib, "--target", "wasm-direct", "--library",
                             "--reachable-program", "--expansion-node-limit", "1000000", "--wasm-memory64",
                             "--wasm-max-pages", "65536", "--jobs", "8", "--wasm-stats", stats,
                             "-O2" if phase == "cold-O2" else "-O0", "-o", wasm]
                    if not phase.startswith("cold"):
                        flags.extend(["--cache-dir", cache])
                    start = time.perf_counter()
                    p = subprocess.run([bins[i], *flags], capture_output=True, check=True)
                    elapsed = 1000 * (time.perf_counter() - start)
                    data = json.loads(stats.read_bytes())
                    row = dict(ms=elapsed, wasm=digest(wasm), warnings=len(p.stderr.splitlines()),
                               **{k: v for k, v in data.items() if k.endswith("_ns") or k.startswith(("cache_", "life_"))})
                    if phase in ("prime", "scalar", "structural"):
                        fib = tmp / "fib.wasm"
                        start = time.perf_counter()
                        subprocess.run([host, "--inc-cache", tmp / f"aot-{i}-{r}", wasm, "--entry",
                                        "blot_goose_main", "--", "build-project", src / "benchmarks/idiomatic/fibonacci.blot",
                                        fib, "--std-root", src / "std", "--prelude", src / "std/prelude.blot"],
                                       capture_output=True, check=True)
                        row.update(e2e_ms=elapsed + 1000 * (time.perf_counter() - start), fib=digest(fib))
                    report["results"].setdefault(phase, {}).setdefault(str(i), []).append(row)
                    seen.add((row["wasm"], row.get("fib"), p.stderr))
                assert len(seen) == 1, (phase, r)
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    for phase, variants in report["results"].items():
        print(phase, [round(statistics.median(r["ms"] for r in rows), 1) for rows in variants.values()])


if __name__ == "__main__":
    main()
