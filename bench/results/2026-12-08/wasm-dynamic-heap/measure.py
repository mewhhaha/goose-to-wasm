#!/usr/bin/env python3
"""Paired ABBA counterbalanced A/B benchmark: fixed linear-memory partitions vs --wasm-dynamic-heap."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[3]
DEFAULT_COMPILER = ROOT / "build/dev/bin/goosew"
if not DEFAULT_COMPILER.is_file():
    DEFAULT_COMPILER = ROOT / "build/bin/goosew"
COMPILER = Path(os.environ.get("GOOSE_COMPILER", str(DEFAULT_COMPILER)))
STDLIB = ROOT / "stdlib"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"
THREADS_WORKLOADS = ROOT / "bench/results/2026-12-08/wasm-threads/workloads"
LOCAL_WORKLOADS = SCRIPT_DIR / "workloads"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: int = 180,
) -> tuple[subprocess.CompletedProcess[bytes], float]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    t0 = time.perf_counter()
    res = subprocess.run(
        cmd,
        cwd=ROOT,
        env=merged,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return res, dt_ms


def compile_cmd(src: Path, out: Path, extra_flags: list[str]) -> list[str]:
    return [
        str(COMPILER),
        "--target",
        "wasm-direct",
        *extra_flags,
        "--stdlib",
        str(STDLIB),
        str(src),
        "-o",
        str(out),
    ]


def compile_paired(
    src: Path,
    out_fix: Path,
    out_dyn: Path,
    base_flags: list[str],
    *,
    runs: int = 5,
    timeout: int = 120,
) -> tuple[dict, dict]:
    cmd_f = compile_cmd(src, out_fix, base_flags)
    cmd_d = compile_cmd(src, out_dyn, base_flags + ["--wasm-dynamic-heap"])
    for cmd in (cmd_f, cmd_d):
        res, _ = run_cmd(cmd, timeout=timeout)
        if res.returncode != 0:
            raise RuntimeError(f"compile failed ({res.returncode}): {res.stderr.decode(errors='replace')}")
    tf: list[float] = []
    td: list[float] = []
    for i in range(runs):
        order = (("f", cmd_f), ("d", cmd_d)) if (i % 2 == 0) else (("d", cmd_d), ("f", cmd_f))
        for tag, cmd in order:
            res, dt = run_cmd(cmd, timeout=timeout)
            if res.returncode != 0:
                raise RuntimeError(f"compile failed ({res.returncode}): {res.stderr.decode(errors='replace')}")
            (tf if tag == "f" else td).append(round(dt, 3))
    return (
        {
            "wasm_bytes": out_fix.stat().st_size,
            "compile_ms_median": round(statistics.median(tf), 3),
            "compile_ms_min": round(min(tf), 3),
            "compile_ms_samples": tf,
        },
        {
            "wasm_bytes": out_dyn.stat().st_size,
            "compile_ms_median": round(statistics.median(td), 3),
            "compile_ms_min": round(min(td), 3),
            "compile_ms_samples": td,
        },
    )


def compile_once(src: Path, out: Path, extra_flags: list[str], timeout: int = 120) -> None:
    res, _ = run_cmd(compile_cmd(src, out, extra_flags), timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"compile failed ({res.returncode}): {res.stderr.decode(errors='replace')}")


def parse_region_stats(stderr_text: str) -> dict:
    m = re.search(r"regions:\s*(\d+),\s*memory\s*(\d+);(?:\s*most used\s*(.*))?", stderr_text)
    if not m:
        return {"regions": None, "memory_bytes": None, "most_used": ""}
    regions = int(m.group(1))
    memory_bytes = int(m.group(2))
    most_used = (m.group(3) or "").strip()
    top_used = 0
    region_cap = None
    first = re.search(r"#\d+:(\d+)/(\d+)", most_used)
    if first:
        top_used = int(first.group(1))
        region_cap = int(first.group(2))
    active_count = len(re.findall(r"#\d+:\d+/\d+", most_used))
    return {
        "regions": regions,
        "memory_bytes": memory_bytes,
        "top_used_bytes": top_used,
        "region_cap_bytes": region_cap,
        "active_regions_listed": active_count,
        "most_used": most_used,
    }


def measure_peak_rss_kib(cmd: list[str], *, env: dict[str, str] | None = None, timeout: int = 180) -> int | None:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    proc = subprocess.Popen(
        cmd,
        cwd=ROOT,
        env=merged,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _, status, rusage = os.wait4(proc.pid, 0)
    if not (os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0):
        return None
    return int(rusage.ru_maxrss)


def engine_cmd(engine: str, wasm: Path, guest_args: list[str] | None = None) -> list[str]:
    if engine == "wasmtime":
        cmd = [str(WASMTIME), str(wasm)]
    elif engine == "node-no-liftoff":
        cmd = ["node", "--no-liftoff", str(RUN_WASM_JS), str(wasm)]
    elif engine == "node":
        cmd = ["node", str(RUN_WASM_JS), str(wasm)]
    else:
        raise ValueError(f"unknown engine: {engine}")
    if guest_args:
        cmd += ["--", *guest_args]
    return cmd


def time_single(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    warmup: int = 1,
    samples: int = 5,
    timeout: int = 180,
) -> dict:
    for _ in range(warmup):
        res, _ = run_cmd(cmd, env=env, timeout=timeout)
        if res.returncode != 0:
            return {
                "ok": False,
                "returncode": res.returncode,
                "stderr": res.stderr.decode(errors="replace").strip()[:400],
            }
    times: list[float] = []
    stdout_bytes = b""
    for _ in range(samples):
        res, dt = run_cmd(cmd, env=env, timeout=timeout)
        if res.returncode != 0:
            return {
                "ok": False,
                "returncode": res.returncode,
                "stderr": res.stderr.decode(errors="replace").strip()[:400],
            }
        times.append(round(dt, 3))
        stdout_bytes = res.stdout
    return {
        "ok": True,
        "median_ms": round(statistics.median(times), 3),
        "min_ms": round(min(times), 3),
        "max_ms": round(max(times), 3),
        "samples_ms": times,
        "stdout_sha256": hashlib.sha256(stdout_bytes).hexdigest(),
        "stdout_preview": stdout_bytes.decode(errors="replace").strip()[:120],
    }


def time_paired_abba(
    cmd_fix: list[str],
    cmd_dyn: list[str],
    *,
    env: dict[str, str] | None = None,
    warmup: int = 1,
    samples: int = 5,
    timeout: int = 180,
) -> tuple[dict, dict]:
    for _ in range(warmup):
        for cmd in (cmd_fix, cmd_dyn):
            res, _ = run_cmd(cmd, env=env, timeout=timeout)
            if res.returncode != 0:
                raise RuntimeError(f"warmup failed ({res.returncode}): {res.stderr.decode(errors='replace')}")
    tf: list[float] = []
    td: list[float] = []
    out_f = b""
    out_d = b""
    for i in range(samples):
        order = (("f", cmd_fix), ("d", cmd_dyn)) if (i % 2 == 0) else (("d", cmd_dyn), ("f", cmd_fix))
        for tag, cmd in order:
            res, dt = run_cmd(cmd, env=env, timeout=timeout)
            if res.returncode != 0:
                raise RuntimeError(f"run failed ({res.returncode}): {res.stderr.decode(errors='replace')}")
            if tag == "f":
                tf.append(round(dt, 3))
                out_f = res.stdout
            else:
                td.append(round(dt, 3))
                out_d = res.stdout
    pair_ratios = [round(d / f, 4) for f, d in zip(tf, td)]
    return (
        {
            "ok": True,
            "median_ms": round(statistics.median(tf), 3),
            "min_ms": round(min(tf), 3),
            "max_ms": round(max(tf), 3),
            "samples_ms": tf,
            "stdout_sha256": hashlib.sha256(out_f).hexdigest(),
            "stdout_preview": out_f.decode(errors="replace").strip()[:120],
        },
        {
            "ok": True,
            "median_ms": round(statistics.median(td), 3),
            "min_ms": round(min(td), 3),
            "max_ms": round(max(td), 3),
            "samples_ms": td,
            "paired_ratios": pair_ratios,
            "paired_ratio_median": round(statistics.median(pair_ratios), 4),
            "stdout_sha256": hashlib.sha256(out_d).hexdigest(),
            "stdout_preview": out_d.decode(errors="replace").strip()[:120],
        },
    )


def probe_env() -> dict:
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    goose_ver = subprocess.check_output([str(COMPILER), "--version"], stdin=subprocess.DEVNULL, text=True).strip()
    node_ver = subprocess.check_output(["node", "--version"], stdin=subprocess.DEVNULL, text=True).strip()
    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, stdin=subprocess.DEVNULL, text=True).strip()
    git_branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, stdin=subprocess.DEVNULL, text=True).strip()
    loadavg = [round(x, 2) for x in os.getloadavg()]
    return {
        "date": "2026-12-08",
        "os": platform.platform(),
        "cpu": cpu,
        "cpu_count": os.cpu_count(),
        "loadavg_start": loadavg,
        "schedule": "ABBA counterbalanced interleaved A/B pairs",
        "git_branch": git_branch,
        "git_base_commit": git_rev,
        "compiler_path": str(COMPILER.relative_to(ROOT)) if COMPILER.is_relative_to(ROOT) else str(COMPILER),
        "compiler_version": goose_ver,
        "compiler_sha256": sha256_file(COMPILER),
        "wasmtime_host_path": str(WASMTIME.relative_to(ROOT)),
        "wasmtime_host_sha256": sha256_file(WASMTIME),
        "node_version": node_ver,
    }


def main() -> None:
    if not COMPILER.is_file():
        sys.exit(f"compiler not found: {COMPILER}")
    if not WASMTIME.is_file():
        sys.exit(f"wasmtime host not found: {WASMTIME}")

    results: dict = {
        "environment": probe_env(),
        "capacity_matrix": [],
        "paired_benchmarks": [],
    }

    with tempfile.TemporaryDirectory(prefix="dh_bench_") as tmp:
        tdir = Path(tmp)

        # 1. Capacity & stability matrix
        capacity_specs = [
            ("many_small_one_big_16m", LOCAL_WORKLOADS / "many_small_one_big.goose", ["-O2"], "60 tiny + 1 x 8 MiB array (default 16 MiB Wasm32)"),
            ("sorting_750k_16m", LOCAL_WORKLOADS / "sorting_750k.goose", ["-O2"], "750k i32 merge_sort + quicksort (default 16 MiB Wasm32)"),
            ("loop_churn_80m_16m", LOCAL_WORKLOADS / "loop_churn_80m.goose", ["-O2"], "5,000 x 16 KiB = 80 MiB scoped loop churn (default 16 MiB Wasm32)"),
            ("interleaved_4x2m_16m", LOCAL_WORKLOADS / "interleaved_4x2m.goose", ["-O2"], "4 lockstep 2 MiB arrays = 8 MiB live (default 16 MiB Wasm32)"),
            ("interleaved_4x2m_32m", LOCAL_WORKLOADS / "interleaved_4x2m.goose", ["-O2", "--wasm-max-pages", "512"], "4 lockstep 2 MiB arrays = 8 MiB live (32 MiB Wasm32)"),
        ]

        print("=== Running capacity & stability matrix ===", flush=True)
        for name, src, flags, desc in capacity_specs:
            wasm_f = tdir / f"cap_{name}_fixed.wasm"
            wasm_d = tdir / f"cap_{name}_dynamic.wasm"
            wasm_f_rs = tdir / f"cap_{name}_fixed_rs.wasm"
            wasm_d_rs = tdir / f"cap_{name}_dynamic_rs.wasm"
            cf, cd = compile_paired(src, wasm_f, wasm_d, flags, runs=3)
            compile_once(src, wasm_f_rs, flags + ["--wasm-region-stats"])
            compile_once(src, wasm_d_rs, flags + ["--wasm-dynamic-heap", "--wasm-region-stats"])

            entry: dict = {
                "name": name,
                "source": str(src.relative_to(ROOT)),
                "source_sha256": sha256_file(src),
                "description": desc,
                "flags": flags,
                "modes": {},
            }
            for mode, cinfo, w_clean, w_rs in [("fixed", cf, wasm_f, wasm_f_rs), ("dynamic", cd, wasm_d, wasm_d_rs)]:
                rs_res, _ = run_cmd(engine_cmd("wasmtime", w_rs), env={"GOOSE_REGION_STATS": "1"})
                stats = parse_region_stats(rs_res.stderr.decode(errors="replace"))
                run_info = time_single(engine_cmd("wasmtime", w_clean), warmup=1, samples=5)
                rss = measure_peak_rss_kib(engine_cmd("wasmtime", w_clean)) if run_info["ok"] else None
                entry["modes"][mode] = {
                    **cinfo,
                    "region_stats": stats,
                    "wasmtime": run_info,
                    "peak_rss_kib": rss,
                }
                status = f"PASS {run_info['median_ms']:.1f}ms" if run_info["ok"] else "TRAP"
                mem_mb = (stats["memory_bytes"] or 0) / (1024 * 1024)
                print(f"  {name:24s} {mode:7s}: {status:14s} regions={stats['regions']} mem={mem_mb:.2f} MiB rss={rss or 0} KiB", flush=True)
            results["capacity_matrix"].append(entry)

        # 2. Paired ABBA benchmarks
        paired_specs = [
            {
                "name": "life",
                "label": "examples/life.goose",
                "source": ROOT / "examples/life.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                    {"id": "node_no_liftoff", "engine": "node-no-liftoff", "env": {}},
                ],
            },
            {
                "name": "sorting",
                "label": "examples/sorting.goose",
                "source": ROOT / "examples/sorting.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                    {"id": "node_no_liftoff", "engine": "node-no-liftoff", "env": {}},
                ],
            },
            {
                "name": "mandelbrot_tiles",
                "label": "mandelbrot_tiles.goose (1536x1536)",
                "source": THREADS_WORKLOADS / "mandelbrot_tiles.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime_1t", "engine": "wasmtime", "env": {"GOOSE_THREADS": "1"}},
                    {"id": "wasmtime_4t", "engine": "wasmtime", "env": {"GOOSE_THREADS": "4"}},
                    {"id": "node_no_liftoff_4t", "engine": "node-no-liftoff", "env": {"GOOSE_THREADS": "4"}},
                ],
            },
            {
                "name": "queue_pipeline",
                "label": "queue_pipeline.goose (10k x 1 KiB)",
                "source": THREADS_WORKLOADS / "queue_pipeline.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime_4t", "engine": "wasmtime", "env": {"GOOSE_THREADS": "4"}},
                    {"id": "node_sab_4t", "engine": "node", "env": {"GOOSE_THREADS": "4"}},
                ],
            },
            {
                "name": "loop_churn_80m",
                "label": "loop_churn_80m.goose (5k x 16 KiB)",
                "source": LOCAL_WORKLOADS / "loop_churn_80m.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                    {"id": "node_no_liftoff", "engine": "node-no-liftoff", "env": {}},
                ],
            },
            {
                "name": "push_growth_micro",
                "label": "push_growth_micro.goose (4 x 1 MiB + churn)",
                "source": LOCAL_WORKLOADS / "push_growth_micro.goose",
                "flags": ["-O2"],
                "compile_runs": 5,
                "warmup": 1,
                "samples": 5,
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                    {"id": "node_no_liftoff", "engine": "node-no-liftoff", "env": {}},
                ],
            },
            {
                "name": "selfhost_squares_4g",
                "label": "selfhost Wasm64 (4 GiB) -> squares.goose",
                "source": ROOT / "selfhost/main.goose",
                "flags": ["--wasm-memory64", "--wasm-max-pages", "65536", "-O0"],
                "compile_runs": 3,
                "warmup": 1,
                "samples": 3,
                "guest_output": True,
                "guest_args_template": ["examples/squares.goose", "--stdlib", "stdlib", "-O0", "-o", "{OUT}"],
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                ],
            },
            {
                "name": "selfhost_self_64g",
                "label": "selfhost Wasm64 (64 GiB) -> selfhost/main.goose",
                "source": ROOT / "selfhost/main.goose",
                "flags": ["--wasm-memory64", "--wasm-max-pages", "1048576", "-O0"],
                "compile_runs": 3,
                "warmup": 1,
                "samples": 3,
                "guest_output": True,
                "guest_args_template": [
                    "selfhost/main.goose",
                    "--stdlib",
                    "stdlib",
                    "--wasm-memory64",
                    "--wasm-max-pages",
                    "65536",
                    "-O0",
                    "-o",
                    "{OUT}",
                ],
                "runs": [
                    {"id": "wasmtime", "engine": "wasmtime", "env": {}},
                ],
            },
        ]

        print("\n=== Running paired ABBA benchmarks ===", flush=True)
        for spec in paired_specs:
            name = spec["name"]
            src = spec["source"]
            wasm_f = tdir / f"bench_{name}_fixed.wasm"
            wasm_d = tdir / f"bench_{name}_dynamic.wasm"
            wasm_f_rs = tdir / f"bench_{name}_fixed_rs.wasm"
            wasm_d_rs = tdir / f"bench_{name}_dynamic_rs.wasm"

            cf, cd = compile_paired(src, wasm_f, wasm_d, spec["flags"], runs=spec["compile_runs"])
            compile_once(src, wasm_f_rs, spec["flags"] + ["--wasm-region-stats"])
            compile_once(src, wasm_d_rs, spec["flags"] + ["--wasm-dynamic-heap", "--wasm-region-stats"])

            guest_out_f: Path | None = None
            guest_out_d: Path | None = None
            guest_args_f: list[str] | None = None
            guest_args_d: list[str] | None = None
            if spec.get("guest_output"):
                guest_out_f = tdir / f"guest_out_{name}_fixed.wasm"
                guest_out_d = tdir / f"guest_out_{name}_dynamic.wasm"
                guest_args_f = [a.replace("{OUT}", str(guest_out_f)) for a in spec["guest_args_template"]]
                guest_args_d = [a.replace("{OUT}", str(guest_out_d)) for a in spec["guest_args_template"]]

            first_env = spec["runs"][0]["env"]
            stats_env = {"GOOSE_REGION_STATS": "1", **first_env}
            rs_f, _ = run_cmd(engine_cmd("wasmtime", wasm_f_rs, guest_args_f), env=stats_env)
            rs_d, _ = run_cmd(engine_cmd("wasmtime", wasm_d_rs, guest_args_d), env=stats_env)
            if rs_f.returncode != 0 or rs_d.returncode != 0:
                raise RuntimeError(f"{name} region-stats failed")
            stats_f = parse_region_stats(rs_f.stderr.decode(errors="replace"))
            stats_d = parse_region_stats(rs_d.stderr.decode(errors="replace"))

            rss_f = measure_peak_rss_kib(engine_cmd("wasmtime", wasm_f, guest_args_f), env=first_env)
            rss_d = measure_peak_rss_kib(engine_cmd("wasmtime", wasm_d, guest_args_d), env=first_env)

            runs_f: dict[str, dict] = {}
            runs_d: dict[str, dict] = {}
            for rspec in spec["runs"]:
                rf, rd = time_paired_abba(
                    engine_cmd(rspec["engine"], wasm_f, guest_args_f),
                    engine_cmd(rspec["engine"], wasm_d, guest_args_d),
                    env=rspec["env"],
                    warmup=spec["warmup"],
                    samples=spec["samples"],
                )
                if rspec["id"] == spec["runs"][0]["id"] and guest_out_f is not None and guest_out_d is not None:
                    rf["guest_output_bytes"] = guest_out_f.stat().st_size
                    rf["guest_output_sha256"] = sha256_file(guest_out_f)
                    rd["guest_output_bytes"] = guest_out_d.stat().st_size
                    rd["guest_output_sha256"] = sha256_file(guest_out_d)
                runs_f[rspec["id"]] = rf
                runs_d[rspec["id"]] = rd

            first_id = spec["runs"][0]["id"]
            if spec.get("guest_output"):
                identical = runs_f[first_id]["guest_output_sha256"] == runs_d[first_id]["guest_output_sha256"]
            else:
                identical = runs_f[first_id]["stdout_sha256"] == runs_d[first_id]["stdout_sha256"]
            if not identical:
                raise RuntimeError(f"OUTPUT MISMATCH on {name}!")

            entry = {
                "name": name,
                "label": spec["label"],
                "source": str(src.relative_to(ROOT)),
                "source_sha256": sha256_file(src),
                "flags": spec["flags"],
                "output_byte_identical": identical,
                "modes": {
                    "fixed": {**cf, "region_stats": stats_f, "peak_rss_kib": rss_f, "runs": runs_f},
                    "dynamic": {**cd, "region_stats": stats_d, "peak_rss_kib": rss_d, "runs": runs_d},
                },
            }
            results["paired_benchmarks"].append(entry)

            fm_ms = runs_f[first_id]["median_ms"]
            dm_ms = runs_d[first_id]["median_ms"]
            pr = runs_d[first_id]["paired_ratio_median"]
            fm_mb = (stats_f["memory_bytes"] or 0) / (1024 * 1024)
            dm_mb = (stats_d["memory_bytes"] or 0) / (1024 * 1024)
            print(
                f"  {name:20s}: {fm_ms:8.2f} -> {dm_ms:8.2f} ms (pair {pr:.3f}x) | "
                f"mem {fm_mb:7.2f} -> {dm_mb:7.2f} MiB | rss {rss_f or 0} -> {rss_d or 0} KiB",
                flush=True,
            )

    out_path = SCRIPT_DIR / "results.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n")
    print(f"\nWrote {out_path}", flush=True)


if __name__ == "__main__":
    main()
