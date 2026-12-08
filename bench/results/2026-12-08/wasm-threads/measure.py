#!/usr/bin/env python3
"""Pinned multithreaded benchmark suite for Direct Wasm multi-instance threads.

Compiles each frozen unmodified Goose workload once to:
  - Native C (`goosew --target c -O2` + Clang -O2 -pthread)
  - Direct Wasm32 (`goosew --target wasm-direct -O2`)
  - Direct Wasm64 (`goosew --target wasm-direct -O2 --wasm-memory64`)

Then runs the exact same binaries across Native C (`taskset`), goose-wtime-aot,
goose-wasmtime, safe-Rust goose-wtime, Node worker_threads, and host/web
(thread_worker.js Web Worker contract), verifying 100% identical checksums
across every runtime and thread count.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time

DIR = Path(__file__).resolve().parent
ROOT = DIR.parents[3]
WORKLOADS = DIR / "workloads"
STDLIB = ROOT / "stdlib"
COMPILER = ROOT / "build/bin/goosew"
UP_DIR = ROOT / "build/upstream-v2026.5/goose-v2026.5-linux-x64"
UP_GOOSE = UP_DIR / "goose"
UP_STDLIB = UP_DIR / "stdlib"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
WTIME_AOT = ROOT / "host/wtime-aot/target/release/goose-wtime-aot"
WTIME = ROOT / "host/wtime/target/release/goose-wtime"
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"

# Physical cores on Ryzen 7 7800X3D: CPUs 0..7 are 8 distinct physical cores; 8..15 are SMT siblings.
# Avoid CPU 0/7 on small subsets so OS/desktop activity does not perturb single-core baselines.
TASKSET_MASKS = {
    1: "2",
    2: "2-3",
    4: "2-5",
    8: "0-7",
    16: "0-15",
}

WEB_WORKER_HARNESS = r"""
import fs from "node:fs";
import { Worker as NodeWorker } from "node:worker_threads";
import { runGoose } from "./host/web/index.js";

const [wasmPath, threadsRaw] = process.argv.slice(1);
const threads = Number.parseInt(threadsRaw, 10);

globalThis.Worker = class BrowserWorkerShim {
  constructor(url) {
    const boot = `
      import { parentPort } from "node:worker_threads";
      const ls = new Set();
      globalThis.self = {
        addEventListener(type, fn) { if (type === "message") ls.add(fn); },
        postMessage(msg, transfer) { parentPort.postMessage(msg, transfer); },
      };
      parentPort.on("message", (data) => { for (const fn of ls) fn({ data }); });
      await import(${JSON.stringify(String(url))});
    `;
    this._w = new NodeWorker(boot, { eval: true });
    this._listeners = { message: new Set(), error: new Set() };
    this._w.on("message", (data) => { for (const fn of this._listeners.message) fn({ data }); });
    this._w.on("error", (err) => { for (const fn of this._listeners.error) fn({ error: err, message: err.message }); });
  }
  addEventListener(type, fn) { this._listeners[type]?.add(fn); }
  postMessage(msg, transfer) { this._w.postMessage(msg, transfer); }
  terminate() { return this._w.terminate(); }
};

const bytes = fs.readFileSync(wasmPath);
const res = await runGoose(bytes, { threads, workers: true });
if (res.exitCode !== 0) {
  if (res.stderr) process.stderr.write(res.stderr);
  process.exit(res.exitCode);
}
if (res.stdout) process.stdout.write(res.stdout);
"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_output(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
        return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr).strip() else ""
    except Exception:
        return ""


def summarize(samples_ms: list[float]) -> dict:
    med = statistics.median(samples_ms)
    mad = statistics.median([abs(x - med) for x in samples_ms])
    return {
        "n": len(samples_ms),
        "median_ms": round(med, 3),
        "mad_ms": round(mad, 3),
        "min_ms": round(min(samples_ms), 3),
        "max_ms": round(max(samples_ms), 3),
        "samples_ms": [round(x, 3) for x in samples_ms],
    }


def compile_workload(
    name: str,
    src: Path,
    out_dir: Path,
    up_env: dict[str, str],
    extra_wasm_flags: list[str] | None = None,
) -> dict:
    extra = extra_wasm_flags or []
    info: dict = {
        "source": str(src.relative_to(ROOT)),
        "source_sha256": sha256_file(src),
        "source_loc": len(src.read_text(encoding="utf-8").splitlines()),
        "targets": {},
    }

    # 0. Upstream Goose v2026.5 native Clang -O2 (primary baseline, warm runtime cache)
    up_bin = out_dir / f"{name}_upstream"
    t0 = time.perf_counter()
    subprocess.run(
        [str(UP_GOOSE), "build", str(src), "--cc", "clang", "-O2", "--stdlib", str(UP_STDLIB), "-o", str(up_bin)],
        cwd=ROOT, env=up_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    )
    up_ms = (time.perf_counter() - t0) * 1000.0
    info["targets"]["upstream_v2026_5"] = {
        "path": str(up_bin),
        "bytes": up_bin.stat().st_size,
        "sha256": sha256_file(up_bin),
        "compile_ms": round(up_ms, 2),
    }

    # 1. Direct Wasm32 -O2
    w32 = out_dir / f"{name}_w32.wasm"
    t0 = time.perf_counter()
    subprocess.run(
        [str(COMPILER), "--target", "wasm-direct", "-O2", *extra, "--stdlib", str(STDLIB), str(src), "-o", str(w32)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    )
    w32_ms = (time.perf_counter() - t0) * 1000.0
    info["targets"]["wasm32"] = {
        "path": str(w32),
        "bytes": w32.stat().st_size,
        "sha256": sha256_file(w32),
        "compile_ms": round(w32_ms, 2),
    }

    # 2. Direct Wasm64 -O2
    w64 = out_dir / f"{name}_w64.wasm"
    t0 = time.perf_counter()
    subprocess.run(
        [str(COMPILER), "--target", "wasm-direct", "-O2", "--wasm-memory64", *extra, "--stdlib", str(STDLIB), str(src), "-o", str(w64)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    )
    w64_ms = (time.perf_counter() - t0) * 1000.0
    info["targets"]["wasm64"] = {
        "path": str(w64),
        "bytes": w64.stat().st_size,
        "sha256": sha256_file(w64),
        "compile_ms": round(w64_ms, 2),
    }

    # 3. Native C (goosew --target c -O2 + clang -O2 -pthread)
    c_path = out_dir / f"{name}.c"
    bin_path = out_dir / f"{name}_native"
    t0 = time.perf_counter()
    subprocess.run(
        [str(COMPILER), "--target", "c", "-O2", "--stdlib", str(STDLIB), str(src), "-o", str(c_path)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    )
    t1 = time.perf_counter()
    subprocess.run(
        ["clang", "-std=gnu11", "-O2", "-fno-strict-aliasing", "-ffp-contract=off", str(c_path), "-lm", "-ldl", "-pthread", "-o", str(bin_path)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    )
    t2 = time.perf_counter()
    info["targets"]["native_c"] = {
        "path": str(bin_path),
        "bytes": bin_path.stat().st_size,
        "sha256": sha256_file(bin_path),
        "c_emit_ms": round((t1 - t0) * 1000.0, 2),
        "clang_ms": round((t2 - t1) * 1000.0, 2),
        "compile_ms": round((t2 - t0) * 1000.0, 2),
    }
    return info


def measure_cmd(cmd: list[str], warmups: int, samples: int, expected_tail: str | None = None) -> tuple[dict, str]:
    stdout_ref = None
    for idx in range(warmups + samples):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if r.returncode != 0:
            raise RuntimeError(f"command failed rc={r.returncode}: {' '.join(cmd)}\nstderr={r.stderr}")
        out = r.stdout.strip()
        tail = out.split(" ", 1)[1] if " " in out else out
        if expected_tail is not None and tail != expected_tail:
            raise AssertionError(f"checksum mismatch on {' '.join(cmd)}: expected {expected_tail!r}, got {tail!r}")
        if stdout_ref is None:
            stdout_ref = out
        elif out != stdout_ref:
            raise AssertionError(f"nondeterministic output on {' '.join(cmd)}: {stdout_ref!r} vs {out!r}")
        if idx == 0:
            measured: list[float] = []
        if idx >= warmups:
            measured.append(dt_ms)
    tail_out = stdout_ref.split(" ", 1)[1] if stdout_ref and " " in stdout_ref else (stdout_ref or "")
    return summarize(measured), tail_out


def run_scaling_matrix(
    label: str,
    compiled: dict,
    thread_counts: list[int],
    runners: list[tuple[str, str, callable]],
    warmups: int,
    samples: int,
) -> dict:
    w32 = compiled["targets"]["wasm32"]["path"]
    w64 = compiled["targets"]["wasm64"]["path"]
    nat = compiled["targets"]["native_c"]["path"]
    up = compiled["targets"]["upstream_v2026_5"]["path"]
    paths = {"wasm32": w32, "wasm64": w64, "native_c": nat, "upstream_v2026_5": up}
    expected_tail = None
    suite: dict = {"threads": thread_counts, "checksum_tail": None, "runners": {}}
    print(f"\n=== {label} ===")
    for rname, target_key, mk_cmd in runners:
        per_t: dict[str, dict] = {}
        t1_med = None
        summary_bits = []
        for n in thread_counts:
            cmd = mk_cmd(paths[target_key], n)
            stats, tail = measure_cmd(cmd, warmups=warmups, samples=samples, expected_tail=expected_tail)
            if expected_tail is None:
                expected_tail = tail
                suite["checksum_tail"] = tail
            if t1_med is None:
                t1_med = stats["median_ms"]
            stats["speedup_vs_1t"] = round(t1_med / stats["median_ms"], 2)
            per_t[str(n)] = stats
            summary_bits.append(f"{n}t={stats['median_ms']:.1f}ms ({stats['speedup_vs_1t']:.2f}x)")
        suite["runners"][rname] = {"target": target_key, "by_threads": per_t}
        print(f"  {rname:28s}: " + " | ".join(summary_bits))
    print(f"  verified checksum: [{expected_tail}]")
    return suite


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--keep-artifacts", action="store_true")
    args = ap.parse_args()

    out_dir = ROOT / "build/bench-wasm-threads"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    load_start = [round(x, 2) for x in os.getloadavg()]
    started_utc = datetime.now(timezone.utc).isoformat()

    try:
        assert UP_GOOSE.is_file(), f"missing upstream goose binary: {UP_GOOSE}"
        goose_home = out_dir / "upstream_home"
        goose_home.mkdir(parents=True, exist_ok=True)
        up_env = os.environ.copy()
        up_env["GOOSE_HOME"] = str(goose_home)
        up_env["GOOSE_CC"] = "clang"
        # Pre-warm upstream Goose v2026.5 clang runtime cache so build times reflect warm runtime.
        subprocess.run(
            [str(UP_GOOSE), "build", str(ROOT / "examples/squares.goose"), "--cc", "clang", "-O2",
             "--stdlib", str(UP_STDLIB), "-o", str(out_dir / "warm_squares")],
            cwd=ROOT, env=up_env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
        )

        mandel_big = compile_workload("mandelbrot_tiles", WORKLOADS / "mandelbrot_tiles.goose", out_dir, up_env)
        mandel_wtime = compile_workload("mandelbrot_wtime", WORKLOADS / "mandelbrot_wtime.goose", out_dir, up_env)
        queue_pipe = compile_workload("queue_pipeline", WORKLOADS / "queue_pipeline.goose", out_dir, up_env)
        mem_16m = compile_workload("memory_isolation_16m", WORKLOADS / "memory_isolation_16m.goose", out_dir, up_env)
        mem_256m = compile_workload(
            "memory_isolation_256m",
            WORKLOADS / "memory_isolation_256m.goose",
            out_dir,
            up_env,
            extra_wasm_flags=["--wasm-max-pages", "4096"],
        )

        # Common command builders
        mk_native = lambda p, n: ["taskset", "-c", TASKSET_MASKS[n], p]
        mk_wtime_aot = lambda p, n: [str(WTIME_AOT), "--threads", str(n), p]
        mk_wasmtime = lambda p, n: [str(WASMTIME), "--threads", str(n), p]
        mk_wtime = lambda p, n: [str(WTIME), "--threads", str(n), p]
        mk_node_nl = lambda p, n: ["node", "--no-liftoff", str(RUN_WASM_JS), "--threads", str(n), p]
        mk_node_def = lambda p, n: ["node", str(RUN_WASM_JS), "--threads", str(n), p]
        mk_web_nl = lambda p, n: ["node", "--no-liftoff", "--input-type=module", "-e", WEB_WORKER_HARNESS, p, str(n)]
        mk_web_def = lambda p, n: ["node", "--input-type=module", "-e", WEB_WORKER_HARNESS, p, str(n)]

        suite_mandelbrot = run_scaling_matrix(
            "Suite 1: Parallel Mandelbrot + 4 MiB/tile scratch (1536x1536, 64 tiles)",
            mandel_big,
            [1, 2, 4, 8, 16],
            [
                ("upstream_goose_v2026_5", "upstream_v2026_5", mk_native),
                ("goosew_native_clang_O2", "native_c", mk_native),
                ("wtime_aot_wasm32", "wasm32", mk_wtime_aot),
                ("wtime_aot_wasm64", "wasm64", mk_wtime_aot),
                ("wasmtime_wasm32", "wasm32", mk_wasmtime),
                ("wasmtime_wasm64", "wasm64", mk_wasmtime),
                ("node_noliftoff_wasm32", "wasm32", mk_node_nl),
                ("node_noliftoff_wasm64", "wasm64", mk_node_nl),
                ("node_default_wasm32", "wasm32", mk_node_def),
                ("web_worker_noliftoff_wasm32", "wasm32", mk_web_nl),
                ("web_worker_default_wasm32", "wasm32", mk_web_def),
            ],
            warmups=args.warmups,
            samples=args.samples,
        )

        suite_wtime = run_scaling_matrix(
            "Suite 2: Safe-Rust wtime interpreter scaling (256x256, 32 tiles)",
            mandel_wtime,
            [1, 2, 4, 8, 16],
            [
                ("wtime_wasm32", "wasm32", mk_wtime),
                ("wtime_wasm64", "wasm64", mk_wtime),
                ("wasmtime_wasm32", "wasm32", mk_wasmtime),
                ("wtime_aot_wasm32", "wasm32", mk_wtime_aot),
                ("goosew_native_clang_O2", "native_c", mk_native),
                ("upstream_goose_v2026_5", "upstream_v2026_5", mk_native),
            ],
            warmups=args.warmups,
            samples=args.samples,
        )

        suite_queue = run_scaling_matrix(
            "Suite 3: Typed-queue structured packet pipeline (5,000 x 1 KiB round-trips = 10,000 transfers)",
            queue_pipe,
            [1, 2, 4, 8],
            [
                ("upstream_goose_v2026_5", "upstream_v2026_5", mk_native),
                ("goosew_native_clang_O2", "native_c", mk_native),
                ("wtime_aot_wasm32", "wasm32", mk_wtime_aot),
                ("wtime_aot_wasm64", "wasm64", mk_wtime_aot),
                ("wasmtime_wasm32", "wasm32", mk_wasmtime),
                ("wasmtime_wasm64", "wasm64", mk_wasmtime),
                ("wtime_wasm32", "wasm32", mk_wtime),
                ("node_noliftoff_wasm32", "wasm32", mk_node_nl),
                ("web_worker_noliftoff_wasm32", "wasm32", mk_web_nl),
            ],
            warmups=args.warmups,
            samples=args.samples,
        )

        suite_mem_16m = run_scaling_matrix(
            "Suite 4A: Memory isolation (default 16 MiB-max Wasm32, 8 workers x 4 MiB peak = 32 MiB live)",
            mem_16m,
            [8],
            [
                ("upstream_goose_v2026_5", "upstream_v2026_5", mk_native),
                ("goosew_native_clang_O2", "native_c", mk_native),
                ("wtime_aot_wasm32", "wasm32", mk_wtime_aot),
                ("wasmtime_wasm32", "wasm32", mk_wasmtime),
                ("wtime_wasm32", "wasm32", mk_wtime),
                ("node_noliftoff_wasm32", "wasm32", mk_node_nl),
                ("web_worker_noliftoff_wasm32", "wasm32", mk_web_nl),
            ],
            warmups=args.warmups,
            samples=args.samples,
        )

        suite_mem_256m = run_scaling_matrix(
            "Suite 4B: Memory isolation (256 MiB-max Wasm32, 8 workers x 64 MiB peak = 512 MiB live)",
            mem_256m,
            [8],
            [
                ("upstream_goose_v2026_5", "upstream_v2026_5", mk_native),
                ("goosew_native_clang_O2", "native_c", mk_native),
                ("wtime_aot_wasm32", "wasm32", mk_wtime_aot),
                ("wasmtime_wasm32", "wasm32", mk_wasmtime),
                ("node_noliftoff_wasm32", "wasm32", mk_node_nl),
                ("web_worker_noliftoff_wasm32", "wasm32", mk_web_nl),
            ],
            warmups=args.warmups,
            samples=args.samples,
        )

        # Strip ephemeral build paths before saving JSON
        workloads_meta = {}
        for k, v in [
            ("mandelbrot_tiles", mandel_big),
            ("mandelbrot_wtime", mandel_wtime),
            ("queue_pipeline", queue_pipe),
            ("memory_isolation_16m", mem_16m),
            ("memory_isolation_256m", mem_256m),
        ]:
            clean_targets = {tk: {kk: vv for kk, vv in tv.items() if kk != "path"} for tk, tv in v["targets"].items()}
            workloads_meta[k] = {**v, "targets": clean_targets}

        load_end = [round(x, 2) for x in os.getloadavg()]
        report = {
            "schema": "goose-wasm-threads-benchmark-v1",
            "started_utc": started_utc,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "platform": platform.platform(),
                "cpu": cmd_output(["bash", "-c", "lscpu | awk -F: '/Model name/{gsub(/^ +/,\"\",$2); print $2; exit}'"]),
                "logical_cpus": os.cpu_count(),
                "load_start": load_start,
                "load_end": load_end,
                "git_head": cmd_output(["git", "rev-parse", "HEAD"]),
                "compiler": {
                    "path": str(COMPILER.relative_to(ROOT)),
                    "version": cmd_output([str(COMPILER), "--version"]),
                    "sha256": sha256_file(COMPILER),
                },
                "upstream_goose": {
                    "path": str(UP_GOOSE.relative_to(ROOT)),
                    "version": cmd_output([str(UP_GOOSE), "--version"]),
                    "sha256": sha256_file(UP_GOOSE),
                },
                "tools": {
                    "clang": cmd_output(["clang", "--version"]),
                    "node": cmd_output(["node", "--version"]),
                    "goose_wasmtime_sha256": sha256_file(WASMTIME),
                    "goose_wtime_aot_sha256": sha256_file(WTIME_AOT),
                    "goose_wtime_sha256": sha256_file(WTIME),
                },
            },
            "config": {"warmups": args.warmups, "samples": args.samples},
            "workloads": workloads_meta,
            "suites": {
                "mandelbrot_tiles": suite_mandelbrot,
                "mandelbrot_wtime": suite_wtime,
                "queue_pipeline": suite_queue,
                "memory_isolation_16m": suite_mem_16m,
                "memory_isolation_256m": suite_mem_256m,
            },
        }
        out_json = DIR / "results.json"
        out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\nWrote {out_json}")
    finally:
        if not args.keep_artifacts and out_dir.exists():
            shutil.rmtree(out_dir)


if __name__ == "__main__":
    main()
