"""Measure unchanged and optimized hosted Goose Wasm64 on frozen examples."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[4]
EXAMPLES = ("maze", "sorting", "sieve", "life", "sudoku", "squares")
SOURCE_REVISION = "221ce5d792e766bb1d56477d8e2db8e32617b0de"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, cwd):
    return subprocess.run(command, cwd=cwd, input=b"", capture_output=True,
                          env=dict(os.environ, GOOSEW_DAEMON="0"), check=True, timeout=180)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "node", "wtime", "wtime-aot", "frozen", "output"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--engine", choices=("v8", "wtime", "aot"), required=True)
    args = parser.parse_args()
    hosts = {"v8": [args.node, ROOT / "scripts/run_wasm.mjs"], "wtime": [args.wtime], "aot": [args.wtime_aot]}
    host = hosts[args.engine]
    out, frozen = args.output, args.frozen
    out.mkdir(parents=True, exist_ok=True)
    expected = {}
    for case in EXAMPLES:
        result = out / f"native-{case}.wasm"
        run([args.before, f"examples/{case}.goose", "--stdlib", "stdlib", "-O0", "-o", result], frozen)
        expected[case] = result.read_bytes()
    report = {"input_revision": SOURCE_REVISION, "host_sha256": digest(host[0]), "modules": {}, "levels": {}}
    for level in (0, 2):
        modules = {}
        for label, compiler in (("base", args.before), ("candidate", args.after)):
            module = out / f"{label}-{level}.wasm"
            run([compiler, "selfhost/main.goose", "--stdlib", "stdlib", "--target", "wasm-direct",
                 "--wasm-memory64", "--wasm-region-stats", "--wasm-max-pages", "65536", f"-O{level}", "-o", module], frozen)
            modules[label] = module
        report["modules"][str(level)] = {key: digest(path) for key, path in modules.items()}

        def compile_example(label, case):
            dest, stats = out / "output.wasm", out / "time.json"
            dest.unlink(missing_ok=True)
            stats.unlink(missing_ok=True)
            extra = ["--cache", out / f"{label}-{level}.cwasm"] if args.engine == "aot" else []
            run([*host, modules[label], *extra, "--timing-json", stats, "--",
                 f"examples/{case}.goose", "--stdlib", "stdlib", "-O0", "-o", dest], frozen)
            if dest.read_bytes() != expected[case]:
                raise RuntimeError(f"output mismatch in {label}/{level}/{case}")
            timing = json.loads(stats.read_text())
            return timing.get("start_function_ns", timing.get("run_ns"))

        labels = list(modules)
        if args.engine == "aot":
            for label in labels:
                compile_example(label, "squares")
        rows = report["levels"][str(level)] = {}
        for case in EXAMPLES:
            samples = rows[case] = {label: [] for label in labels}
            rounds = (3 if args.engine == "wtime" else 5) if case in ("maze", "sorting") else 1
            for n in range(rounds):
                for label in labels if n % 2 == 0 else labels[::-1]:
                    samples[label].append(compile_example(label, case))
            print(level, case, {k: round(statistics.median(v) / 1e6, 2) for k, v in samples.items()}, flush=True)
            (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
