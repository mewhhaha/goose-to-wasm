#!/usr/bin/env python3
"""Pinned multithreaded self-hosting compiler benchmark.

Measures compiling `selfhost/main.goose` (78k LOC, 48 files) -> Wasm64 `-O2`:
  1. Single self-compile wall + phase breakdown (1T across all engines + goosew Native C --jobs 8)
  2. Multithreaded self-hosting throughput: 8 full self-compiles (625k LOC, 73.4 MB Wasm)
     inside ONE process using pure unmodified Goose `thread_fn` across 1, 2, 4, and 8 threads:
       - Upstream Goose v2026.5 (Clang -O2 native)
       - Direct Wasm32 in goose-wtime-aot x64 (cached AOT, zero Clang/LLVM)
       - Direct Wasm64 in goose-wtime-aot x64 (cached AOT, zero Clang/LLVM)
       - Direct Wasm32 in goose-wasmtime (cached Cranelift AOT)
       - goosew Native C (Clang -O2 native)
Verifies 100% SHA-256 bit-exact output across every engine, thread count, and job slot.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = Path(__file__).resolve().parent
WORK = Path("/tmp/selfhost_mt_work")
OUT_WASM = WORK / "bench_out"

GOOSEW = ROOT / "build/bin/goosew"
UPSTREAM = ROOT / "build/upstream-v2026.5/goose-v2026.5-linux-x64/goose"
WTIME_AOT = ROOT / "host/wtime-aot/target/release/goose-wtime-aot"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd: list[str], cwd: Path = ROOT) -> tuple[float, str, str]:
    t0 = time.perf_counter()
    res = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}")
    return dt_ms, res.stdout, res.stderr


def parse_driver_ms(stdout: str) -> float:
    m = re.search(r"ms=([0-9.]+)", stdout)
    if not m:
        raise RuntimeError(f"Could not parse ms= from stdout: {stdout!r}")
    return float(m.group(1))


def main() -> int:
    OUT_WASM.mkdir(parents=True, exist_ok=True)
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    count = 8
    threads_list = [1, 2, 4, 8]

    # Pre-warm caches before timing.
    warmup_cmds = [
        [str(WTIME_AOT), str(WORK / "mt32.wasm"), "--cache", str(WORK / "mt32.aot"), "--threads", "1", "--", "1", "1", "selfhost/main.goose", "stdlib", str(OUT_WASM / "warm_w32")],
        [str(WTIME_AOT), str(WORK / "mt64.wasm"), "--cache", str(WORK / "mt64.aot"), "--threads", "1", "--", "1", "1", "selfhost/main.goose", "stdlib", str(OUT_WASM / "warm_w64")],
        [str(WASMTIME), str(WORK / "mt32.wasm"), "--cache", str(WORK / "mt32.cwasm"), "--", "1", "1", "selfhost/main.goose", "stdlib", str(OUT_WASM / "warm_wt32")],
    ]
    for cmd in warmup_cmds:
        run_cmd(cmd)

    # Compute canonical reference SHA-256 from native goosew --jobs 1.
    ref_wasm = OUT_WASM / "canonical_ref.wasm"
    run_cmd([str(GOOSEW), "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "-o", str(ref_wasm)])
    ref_sha = sha256(ref_wasm)
    ref_bytes = ref_wasm.stat().st_size
    print(f"Canonical reference: {ref_bytes:,} bytes, SHA-256={ref_sha}", flush=True)

    # Part 1: Single self-compile comparison (including phase breakdown).
    single_engines = [
        ("upstream_v2026.5_1t", lambda out, stats: [str(WORK / "single_upstream"), "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "--wasm-stats", str(stats), "-o", str(out)]),
        ("wtime_aot_w32_1t", lambda out, stats: [str(WTIME_AOT), str(WORK / "single32.wasm"), "--cache", str(WORK / "single32.aot"), "--", "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "--wasm-stats", str(stats), "-o", str(out)]),
        ("wtime_aot_w64_1t", lambda out, stats: [str(WTIME_AOT), str(WORK / "single64.wasm"), "--cache", str(WORK / "single64.aot"), "--", "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "--wasm-stats", str(stats), "-o", str(out)]),
        ("wasmtime_w32_1t", lambda out, stats: [str(WASMTIME), str(WORK / "single32.wasm"), "--cache", str(WORK / "single32.cwasm"), "--", "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "--wasm-stats", str(stats), "-o", str(out)]),
        ("goosew_native_c_1t", lambda out, stats: [str(GOOSEW), "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "1", "--wasm-stats", str(stats), "-o", str(out)]),
        ("goosew_native_c_8t", lambda out, stats: [str(GOOSEW), "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2", "--jobs", "8", "--wasm-stats", str(stats), "-o", str(out)]),
    ]
    single_results = {}
    for name, mk in single_engines:
        out = OUT_WASM / f"single_{name}.wasm"
        stats_p = OUT_WASM / f"single_{name}.json"
        # 1 warmup
        run_cmd(mk(out, stats_p))
        assert sha256(out) == ref_sha, f"SHA mismatch on {name}"
        walls, phases = [], []
        for _ in range(rounds):
            w, _, _ = run_cmd(mk(out, stats_p))
            assert sha256(out) == ref_sha, f"SHA mismatch on {name}"
            d = json.loads(stats_p.read_text())
            walls.append(w)
            phases.append({
                "parse_ms": d["parse_ns"] / 1e6,
                "typecheck_ms": d["typecheck_ns"] / 1e6,
                "lifetime_ms": d["lifetime_ns"] / 1e6,
                "optimize_ms": d["optimize_ns"] / 1e6,
                "backend_ms": d["backend_ns"] / 1e6,
                "total_phase_ms": (d["parse_ns"] + d["typecheck_ns"] + d["optimize_ns"] + d["backend_ns"]) / 1e6,
            })
        med_idx = sorted(range(rounds), key=lambda i: walls[i])[rounds // 2]
        single_results[name] = {
            "wall_ms_median": round(statistics.median(walls), 2),
            "wall_ms_runs": [round(x, 2) for x in walls],
            "phases_median_run": {k: round(v, 2) for k, v in phases[med_idx].items()},
            "sha256_exact": True,
        }
        print(f"single {name:20s}: wall={single_results[name]['wall_ms_median']:7.1f} ms  phases={single_results[name]['phases_median_run']}", flush=True)

    # Part 2: Multithreaded 8x self-compile throughput via pure-Goose thread_fn.
    mt_engines = [
        ("upstream_v2026.5", "Upstream Goose v2026.5 (native Clang -O2)",
         lambda t, pfx: [str(WORK / "mt_upstream"), str(t), str(count), "selfhost/main.goose", "stdlib", str(pfx)]),
        ("wtime_aot_w32", "Direct Wasm32 (goose-wtime-aot x64)",
         lambda t, pfx: [str(WTIME_AOT), str(WORK / "mt32.wasm"), "--cache", str(WORK / "mt32.aot"), "--threads", str(t), "--", str(t), str(count), "selfhost/main.goose", "stdlib", str(pfx)]),
        ("wtime_aot_w64", "Direct Wasm64 (goose-wtime-aot x64)",
         lambda t, pfx: [str(WTIME_AOT), str(WORK / "mt64.wasm"), "--cache", str(WORK / "mt64.aot"), "--threads", str(t), "--", str(t), str(count), "selfhost/main.goose", "stdlib", str(pfx)]),
        ("wasmtime_w32", "Direct Wasm32 (goose-wasmtime)",
         lambda t, pfx: [str(WASMTIME), str(WORK / "mt32.wasm"), "--cache", str(WORK / "mt32.cwasm"), "--", str(t), str(count), "selfhost/main.goose", "stdlib", str(pfx)]),
        ("goosew_native_c", "goosew Native C (Clang -O2)",
         lambda t, pfx: [str(WORK / "mt_goosew_c"), str(t), str(count), "selfhost/main.goose", "stdlib", str(pfx)]),
    ]
    mt_results = {}
    for key, label, mk in mt_engines:
        mt_results[key] = {"label": label, "threads": {}}
        for t in threads_list:
            pfx = OUT_WASM / f"mt_{key}_t{t}"
            walls, in_proc = [], []
            for r in range(rounds):
                w, out_s, _ = run_cmd(mk(t, pfx))
                ms = parse_driver_ms(out_s)
                for i in range(count):
                    got = Path(f"{pfx}_{i}.wasm")
                    assert sha256(got) == ref_sha, f"SHA mismatch on {key} t={t} slot={i}"
                    got.unlink()
                walls.append(w)
                in_proc.append(ms)
            med_w = statistics.median(walls)
            med_in = statistics.median(in_proc)
            mt_results[key]["threads"][str(t)] = {
                "wall_ms_median": round(med_w, 2),
                "wall_ms_runs": [round(x, 2) for x in walls],
                "in_process_ms_median": round(med_in, 2),
                "in_process_ms_runs": [round(x, 2) for x in in_proc],
                "compiles_per_sec": round(count / (med_w / 1000.0), 3),
                "sha256_exact_all_8": True,
            }
            print(f"mt {key:18s} t={t}: wall={med_w:8.1f} ms  in_proc={med_in:8.1f} ms  ({count/(med_w/1000.0):.2f} compiles/s)", flush=True)
        base_w = mt_results[key]["threads"]["1"]["wall_ms_median"]
        base_in = mt_results[key]["threads"]["1"]["in_process_ms_median"]
        for t in threads_list:
            row = mt_results[key]["threads"][str(t)]
            row["speedup_wall"] = round(base_w / row["wall_ms_median"], 3)
            row["speedup_in_process"] = round(base_in / row["in_process_ms_median"], 3)

    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    upstream_ver = subprocess.check_output([str(UPSTREAM), "--version"], text=True).strip()
    clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
    goosew_ver = subprocess.check_output([str(GOOSEW), "--version"], text=True).strip()

    report = {
        "date": "2026-12-08",
        "git_head": git_rev,
        "host": {
            "platform": platform.platform(),
            "cpu": "AMD Ryzen 7 7800X3D (8 cores / 16 threads)",
            "goosew": goosew_ver,
            "upstream": upstream_ver,
            "clang": clang_ver,
        },
        "workload": {
            "source": "selfhost/main.goose",
            "source_files": 48,
            "source_lines": 78112,
            "output_target": "wasm-direct --wasm-memory64 -O2",
            "output_bytes": ref_bytes,
            "output_sha256": ref_sha,
            "batch_count": count,
            "rounds": rounds,
        },
        "module_sizes_bytes": {
            "mt32_wasm": (WORK / "mt32.wasm").stat().st_size,
            "mt64_wasm": (WORK / "mt64.wasm").stat().st_size,
            "single32_wasm": (WORK / "single32.wasm").stat().st_size,
            "single64_wasm": (WORK / "single64.wasm").stat().st_size,
        },
        "single_self_compile": single_results,
        "multithreaded_8x_self_compile": mt_results,
    }
    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
