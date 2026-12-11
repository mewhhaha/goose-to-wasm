"""Measure complete Node processes on distinct jobs, including engine startup."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time

from measure import BASE, CASES, ROOT, digest, run


def measure(work, opts):
    with tempfile.TemporaryFile() as archive:
        sp.run(["git", "archive", BASE, "examples", "stdlib"], cwd=ROOT, stdout=archive, check=True)
        archive.seek(0)
        sp.run(["tar", "-x"], cwd=work, stdin=archive, check=True)
    jobs = []
    expected = {}
    diagnostics = []
    for debug in ((False, True) if opts.include_debug else (False,)):
        suffix = "-debug" if debug else ""
        for bits, level in ((32, 0), (64, 0), (32, 2), (64, 2)):
            for name in CASES:
                dst = f"{name}-{bits}-{level}{suffix}.wasm"
                args = [f"examples/{name}.goose", "--stdlib", "stdlib", f"-O{level}", "-o", dst]
                if bits == 64:
                    args.append("--wasm-memory64")
                if debug:
                    args.append("--debug")
                jobs.append(args)
                diagnostics.append(run([opts.before, *args], work).stderr)
                expected[dst] = digest(work / dst)

    command = [opts.node, ROOT / "scripts/run_wasm.mjs", opts.module]
    report = {"revision": BASE, "module_sha256": digest(opts.module), "node_sha256": digest(opts.node),
              "host_sha256": digest(command[1]), "native_sha256": digest(opts.before),
              "output_sha256": expected, "wall_ns": {}}
    for size in ((64,) if opts.include_debug else (8, 32)):
        rows = report["wall_ns"][size] = {"single": [], "batch": []}
        payload = json.dumps(jobs[:size]).encode()
        for i in range(opts.rounds):
            for mode in list(rows)[::1 if i % 2 == 0 else -1]:
                for path in work.glob("*.wasm"):
                    path.unlink()
                start = time.perf_counter_ns()
                if mode == "batch":
                    results = [sp.run([*command, "--batch"], cwd=work, input=payload,
                                      capture_output=True, check=True, timeout=180)]
                else:
                    results = [run([*command, "--", *job], work) for job in jobs[:size]]
                elapsed = time.perf_counter_ns() - start
                if b"".join(r.stderr for r in results) != b"".join(diagnostics[:size]):
                    raise ValueError(f"{mode} diagnostics differ from native")
                actual = {p.name: digest(p) for p in work.glob("*.wasm")}
                if actual != dict(list(expected.items())[:size]):
                    raise ValueError(f"{mode} outputs differ from native")
                rows[mode].append(elapsed)
                print(size, mode, round(elapsed / 1e6, 2), flush=True)
                opts.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "module", "node", "output"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--include-debug", action="store_true", help="Run the 64-job matrix including debug builds")
    parser.add_argument("--rounds", type=int, default=3)
    os.environ["GOOSEW_DAEMON"] = "0"
    with tempfile.TemporaryDirectory() as tmp:
        measure(Path(tmp), parser.parse_args())
