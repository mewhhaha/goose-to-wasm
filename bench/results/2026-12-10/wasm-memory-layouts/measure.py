#!/usr/bin/env python3
"""Compare independent Wasm memory layouts against a large-budget reference."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
PAGE = 65536


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(cmd, env, cwd=ROOT, measure_rss=False):
    if measure_rss:
        cmd = ["zsh", "-c", 'TIMEFMT="peak_rss_kib=%M"; time "$@"', "bench", *cmd]
    start = time.perf_counter_ns()
    result = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    elapsed = time.perf_counter_ns() - start
    return result, elapsed


def require(result):
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return result


def clean_report(result, ns):
    stderr = result.stderr.decode(errors="replace")
    rss = re.search(r"^peak_rss_kib=(\d+)$", stderr, re.M)
    return {
        "exit": result.returncode,
        "stdout_sha256": digest(result.stdout),
        "stderr": re.sub(r"^peak_rss_kib=\d+\s*$", "", stderr, flags=re.M).strip(),
        "process_ns": ns,
        "rss_kib": int(rss[1]) if rss else None,
    }


def compile_cmd(compiler, source, output, flags):
    return [compiler, source, "--stdlib", ROOT / "stdlib", "--target", "wasm-direct", "-O2", "--wasm-region-stats",
            *flags, "-o", output]


def cases(dynamic):
    original = dynamic / "bench/results/2026-12-08/wasm-dynamic-heap/workloads"
    threads = ROOT / "bench/results/2026-12-08/wasm-threads/workloads"
    return [
        ("life", ROOT / "examples/life.goose", False, 256, 1, None),
        ("sorting", ROOT / "examples/sorting.goose", False, 256, 1, None),
        ("many_small_one_big", original / "many_small_one_big.goose", False, 256, 1, ("1048576", "524288")),
        ("many_small_one_big_12mib", original / "many_small_one_big.goose", False, 192, 1, ("1048576", "524288")),
        ("sorting_750k", original / "sorting_750k.goose", False, 256, 1, ("750000", "375000")),
        ("interleaved_4x2m", original / "interleaved_4x2m.goose", False, 256, 1, ("250000", "125000")),
        ("loop_churn_80m", original / "loop_churn_80m.goose", False, 256, 1, ("5000", "2500")),
        ("push_growth_micro", original / "push_growth_micro.goose", False, 256, 1, ("125000", "62500")),
        ("mandelbrot_tiles", threads / "mandelbrot_tiles.goose", False, 256, 4, None),
        ("queue_pipeline", threads / "queue_pipeline.goose", False, 256, 4, ("5000", "2500")),
        ("stable_aliases", ROOT / "experiments/wasm-multi-memory/workloads/stable_aliases.goose", False, 256, 1, ("1048576", "524288")),
        ("sorting_750k_w64", original / "sorting_750k.goose", True, 256, 1, ("750000", "375000")),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("baseline", "dynamic", "profile", "coalescing", "dynamic-root", "wasmtime", "node", "output"):
        parser.add_argument(f"--{flag}", required=True, type=lambda s: Path(s).resolve())
    parser.add_argument("--samples", default=4, type=int)
    parser.add_argument("--case", action="append", default=[])
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    missing = set(args.case) - {case[0] for case in cases(args.dynamic_root)}
    if missing:
        parser.error(f"unknown cases: {', '.join(sorted(missing))}")
    args.output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for key in ("GOOSE_REGION_STATS", "GOOSE_REGION_PROFILE", "GOOSE_THREADS", "GOOSE_QUEUE_MODE"):
        env.pop(key, None)
    compilers = [args.baseline, args.dynamic, args.profile, args.coalescing]
    report = {
        "platform": platform.platform(),
        "cpu": re.search(r'^model name\s*:\s*(.+)$', Path('/proc/cpuinfo').read_text(), re.M)[1],
        "compilers_sha256": dict(zip(("baseline", "dynamic", "profile", "coalescing"), (digest(c.read_bytes()) for c in compilers))),
        "rust_wasmtime_host_sha256": digest(args.wasmtime.read_bytes()),
        "node_sha256": digest(args.node.read_bytes()),
        "node_versions": json.loads(require(run([args.node, "-p", "JSON.stringify(process.versions)"], env)[0]).stdout),
        "wabt": require(run(["wat2wasm", "--version"], env)[0]).stdout.decode().strip(),
        "cases": {},
    }
    for name, source, wide, pages, workers, training in cases(args.dynamic_root):
        if args.case and name not in args.case:
            continue
        out = args.output / name
        out.mkdir(exist_ok=True)
        opts = ["--wasm-memory64"] if wide else []
        virtual_pages = 16384
        reference = out / "reference.wasm"
        require(run(compile_cmd(args.baseline, source, reference, [*opts, "--wasm-max-pages", str(virtual_pages)]), env)[0])
        oracle, _ = run([args.wasmtime, reference], dict(env, GOOSE_THREADS=str(workers)))
        require(oracle)
        train_src, train_module = source, reference
        if training:
            train_src = out / source.name
            train_src.write_text(source.read_text().replace(*training))
            train_module = out / "train.wasm"
            require(run(compile_cmd(args.baseline, train_src, train_module, [*opts, "--wasm-max-pages", str(virtual_pages)]), env)[0])
        profile = out / "train.profile"
        require(run([args.wasmtime, train_module], dict(env, GOOSE_THREADS=str(workers), GOOSE_REGION_PROFILE=str(profile)))[0])
        test = {
            "source": str(source.relative_to(args.dynamic_root) if source.is_relative_to(args.dynamic_root) else source.relative_to(ROOT)),
            "source_sha256": digest(source.read_bytes()),
            "training_sha256": digest(train_src.read_bytes()),
            "training_replacement": training,
            "profile": profile.read_text(),
            "width": 64 if wide else 32,
            "pages": pages,
            "workers": workers,
            "reference_pages": virtual_pages,
            "reference_stdout_sha256": digest(oracle.stdout),
            "modes": {},
        }
        variants = [
            ("fixed", args.baseline, []),
            ("profile", args.baseline, ["--wasm-region-profile", profile]),
            ("profile_small_floor", args.profile, ["--wasm-region-profile", profile]),
            ("dynamic", args.dynamic, ["--wasm-dynamic-heap"]),
            ("coalescing", args.coalescing, ["--wasm-dynamic-heap"]),
            ("multi_memory", None, []),
        ]
        for mode, compiler, extra in variants:
            wasm = out / f"{mode}.wasm"
            if compiler is None:
                command = [sys.executable, ROOT / "experiments/wasm-multi-memory/rewrite.py", reference, wasm, "--pages", str(pages)]
            else:
                command = compile_cmd(compiler, source, wasm, [*opts, "--wasm-max-pages", str(pages), *extra])
            result, elapsed = run(command, env)
            item = {"build_exit": result.returncode, "build_stderr": result.stderr.decode(errors="replace"), "build_ns": elapsed}
            if not result.returncode:
                item.update(wasm_bytes=wasm.stat().st_size, wasm_sha256=digest(wasm.read_bytes()), runs={})
            test["modes"][mode] = item
        for engine in (["v8", "wasmtime"] if workers == 1 else ["v8"]):
            valid = [mode for mode, _, _ in variants if test["modes"][mode]["build_exit"] == 0]
            for i in range(args.samples):
                order = valid[i // 2:] + valid[:i // 2]
                if i % 2:
                    order.reverse()
                for mode in order:
                    wasm = out / f"{mode}.wasm"
                    timing = out / "timing.json"
                    timing.unlink(missing_ok=True)
                    host = [args.node, ROOT / "scripts/run_wasm.mjs"] if engine == "v8" else [sys.executable, ROOT / "scripts/run_wasmtime.py"]
                    result, elapsed = run([*host, wasm, "--timing-json", timing], dict(env, GOOSE_THREADS=str(workers)), measure_rss=True)
                    record = clean_report(result, elapsed)
                    if timing.exists():
                        record["timing"] = json.loads(timing.read_text())
                    record["reference_match"] = result.returncode == 0 and result.stdout == oracle.stdout
                    if result.returncode == 0 and result.stdout != oracle.stdout:
                        print(f"MISMATCH {name} {mode} {engine}", flush=True)
                    test["modes"][mode]["runs"].setdefault(engine, []).append(record)
        report["cases"][name] = test
        (args.output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(name, [(mode, data.get("runs", {}).get("v8", [{}])[0].get("exit", data["build_exit"])) for mode, data in test["modes"].items()], flush=True)


if __name__ == "__main__":
    main()
