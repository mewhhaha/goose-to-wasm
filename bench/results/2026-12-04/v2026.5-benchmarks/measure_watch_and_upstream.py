#!/usr/bin/env python3
"""Focused large-codebase benchmarks on selfhost (76.1k LOC) and squid-lang (148.2k LOC).

Suite 3A: Resident --watch incremental rebuilds (-O0, --jobs 8, Direct Wasm64, 5 rounds,
          100% SHA-256 bit-exact verified against cold one-shot builds).
Suite 3B: Paired --check comparison: goosew v2026.5-2 (unprofiled & PGO*) vs
          upstream Goose v2026.5 (single-threaded), recording both wall and wait4 CPU time.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import queue
import shutil
import statistics
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = Path(__file__).resolve().parent
WORK = ROOT / "build" / "bench-v2026.5-watch-up"
STDLIB = ROOT / "stdlib"
UP_DIR = ROOT / "build" / "upstream-v2026.5" / "goose-v2026.5-linux-x64"
UP_GOOSE = UP_DIR / "goose"
UP_STDLIB = UP_DIR / "stdlib"
GW_UNPROF = ROOT / "build" / "v2026.5-2-unprofiled" / "goosew"
GW_PGO = ROOT / "build" / "baselines" / "v2026.5-2" / "goosew"
SQUID_REPO = ROOT.parent / "squid-lang"
SQUID_COMMIT = "85cd9607addddad37e6ca4f86b1c8141aa6167d9"

CORES_8 = set(range(8))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_wait4(
    cmd: list[str | Path],
    *,
    cores: set[int] | None = CORES_8,
) -> dict:
    """Spawn subprocess and capture exact wall_s, wait4 cpu_s (user+sys), and maxrss_kb."""
    cmd_s = [str(x) for x in cmd]
    stderr_path = WORK / f"stderr_{os.getpid()}_{time.monotonic_ns()}.txt"

    def preexec() -> None:
        if cores is not None:
            os.sched_setaffinity(0, cores)

    with stderr_path.open("wb") as err_f:
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            cmd_s,
            stdout=subprocess.DEVNULL,
            stderr=err_f,
            preexec_fn=preexec,
        )
        _, status, rusage = os.wait4(proc.pid, 0)
        wall = time.perf_counter() - t0
    rc = os.waitstatus_to_exitcode(status)
    stderr_text = stderr_path.read_text(errors="replace")
    stderr_path.unlink(missing_ok=True)
    return {
        "rc": rc,
        "wall_s": wall,
        "cpu_s": rusage.ru_utime + rusage.ru_stime,
        "maxrss_kb": rusage.ru_maxrss,
        "stderr": stderr_text,
    }


def measure_watch(
    compiler: Path,
    work_dir: Path,
    entry: Path,
    extra_args: list[str],
    edit_file: Path,
    orig_text: str,
    scalar_needle: str,
    scalar_repl_tpl: str,
    struct_needle: str,
    struct_repl_tpl: str,
    rounds: int = 5,
) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_wasm = work_dir / "watch_out.wasm"
    stats_json = work_dir / "watch_stats.json"
    cold_wasm = work_dir / "cold_verify.wasm"

    def preexec() -> None:
        os.sched_setaffinity(0, CORES_8)

    cmd = [
        str(compiler), str(entry), "--stdlib", str(STDLIB),
        "--jobs", "8", "-O0", *extra_args,
        "--watch", "-o", str(out_wasm), "--wasm-stats", str(stats_json),
    ]
    cold_cmd = [
        str(compiler), str(entry), "--stdlib", str(STDLIB),
        "--jobs", "8", "-O0", *extra_args,
        "-o", str(cold_wasm),
    ]

    edit_file.write_text(orig_text)
    scalar_walls: list[float] = []
    struct_walls: list[float] = []
    scalar_stats: list[dict] = []
    struct_stats: list[dict] = []

    with subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=preexec,
    ) as proc:
        q: queue.Queue[bytes | None] = queue.Queue()

        def reader() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                q.put(line)
            q.put(None)

        t = threading.Thread(target=reader, daemon=True)
        t.start()

        def wait_ready(timeout: float = 90.0) -> float:
            diags = bytearray()
            while True:
                line = q.get(timeout=timeout)
                assert line is not None, f"watcher exited early: {diags.decode(errors='replace')}"
                if line == b"goosew: watching for changes\n":
                    if b": error:" in diags:
                        raise RuntimeError(f"watch error:\n{diags.decode(errors='replace')[:800]}")
                    return time.perf_counter()
                diags.extend(line)

        try:
            wait_ready(90.0)
            edit_file.write_text(orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", "999"), 1))
            wait_ready(90.0)

            for r in range(rounds):
                txt_sc = orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", str(r + 1)), 1)
                t0 = time.perf_counter()
                edit_file.write_text(txt_sc)
                t1 = wait_ready(90.0)
                scalar_walls.append(t1 - t0)
                st = json.loads(stats_json.read_text())
                phase_ns = sum(st.get(k, 0) for k in ("parse_ns", "typecheck_ns", "lifetime_ns", "optimize_ns", "backend_ns"))
                scalar_stats.append({
                    "phase_ms": round(phase_ns / 1e6, 2),
                    "parse_ms": round(st.get("parse_ns", 0) / 1e6, 2),
                    "typecheck_ms": round(st.get("typecheck_ns", 0) / 1e6, 2),
                    "lifetime_ms": round(st.get("lifetime_ns", 0) / 1e6, 2),
                    "backend_ms": round(st.get("backend_ns", 0) / 1e6, 2),
                    "reused_parse": st.get("reused_parse_modules", 0),
                    "reused_typed": st.get("reused_typed_bodies", 0),
                    "reused_wasm": st.get("reused_wasm_bodies", 0),
                    "life_cache_hit": st.get("life_cache_hit", False),
                })
                if r == 0:
                    w_sha = sha256_file(out_wasm)
                    rc_c = run_wait4(cold_cmd)
                    assert rc_c["rc"] == 0, rc_c["stderr"][:500]
                    assert sha256_file(cold_wasm) == w_sha, "scalar watch Wasm != cold Wasm"

                txt_st = orig_text.replace(struct_needle, struct_repl_tpl.replace("__I__", str(r + 1)), 1)
                t0 = time.perf_counter()
                edit_file.write_text(txt_st)
                t1 = wait_ready(90.0)
                struct_walls.append(t1 - t0)
                st = json.loads(stats_json.read_text())
                phase_ns = sum(st.get(k, 0) for k in ("parse_ns", "typecheck_ns", "lifetime_ns", "optimize_ns", "backend_ns"))
                struct_stats.append({
                    "phase_ms": round(phase_ns / 1e6, 2),
                    "parse_ms": round(st.get("parse_ns", 0) / 1e6, 2),
                    "typecheck_ms": round(st.get("typecheck_ns", 0) / 1e6, 2),
                    "lifetime_ms": round(st.get("lifetime_ns", 0) / 1e6, 2),
                    "backend_ms": round(st.get("backend_ns", 0) / 1e6, 2),
                    "reused_parse": st.get("reused_parse_modules", 0),
                    "reused_typed": st.get("reused_typed_bodies", 0),
                    "reused_wasm": st.get("reused_wasm_bodies", 0),
                    "life_cache_hit": st.get("life_cache_hit", False),
                })
                if r == 0:
                    w_sha = sha256_file(out_wasm)
                    rc_c = run_wait4(cold_cmd)
                    assert rc_c["rc"] == 0, rc_c["stderr"][:500]
                    assert sha256_file(cold_wasm) == w_sha, "structural watch Wasm != cold Wasm"
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            t.join(timeout=5)
            edit_file.write_text(orig_text)

    return {
        "scalar": {
            "median_wall_ms": round(statistics.median(scalar_walls) * 1000.0, 2),
            "min_wall_ms": round(min(scalar_walls) * 1000.0, 2),
            "samples_wall_ms": [round(v * 1000.0, 2) for v in scalar_walls],
            "last_stats": scalar_stats[-1],
        },
        "structural": {
            "median_wall_ms": round(statistics.median(struct_walls) * 1000.0, 2),
            "min_wall_ms": round(min(struct_walls) * 1000.0, 2),
            "samples_wall_ms": [round(v * 1000.0, 2) for v in struct_walls],
            "last_stats": struct_stats[-1],
        },
    }


def bench_runs(cmd: list[str | Path], rounds: int, cores: set[int]) -> dict:
    walls, cpus, rsss = [], [], []
    rc_last, err_last = 0, ""
    for _ in range(rounds):
        r = run_wait4(cmd, cores=cores)
        walls.append(r["wall_s"])
        cpus.append(r["cpu_s"])
        rsss.append(r["maxrss_kb"])
        rc_last = r["rc"]
        err_last = r["stderr"][:500]
    return {
        "rc": rc_last,
        "median_wall_s": round(statistics.median(walls), 3),
        "median_cpu_s": round(statistics.median(cpus), 3),
        "min_wall_s": round(min(walls), 3),
        "min_cpu_s": round(min(cpus), 3),
        "maxrss_mb": round(statistics.median(rsss) / 1024.0, 1),
        "samples_wall_s": [round(v, 3) for v in walls],
        "samples_cpu_s": [round(v, 3) for v in cpus],
        "stderr_head": err_last if rc_last != 0 else "",
    }


def main() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    load_start = [round(x, 2) for x in os.getloadavg()]

    squid_dir = WORK / "squid"
    squid_dir.mkdir()
    tar_p = subprocess.Popen(
        ["git", "-C", str(SQUID_REPO), "archive", SQUID_COMMIT, "--", "compiler-goose/src", "compiler-goose/native"],
        stdout=subprocess.PIPE,
    )
    subprocess.run(["tar", "-x", "-C", str(squid_dir)], stdin=tar_p.stdout, check=True)
    assert tar_p.wait() == 0
    squid_src_dir = squid_dir / "compiler-goose" / "src"
    squid_entry = squid_src_dir / "main.goose"
    squid_loc = sum(len(p.read_text().splitlines()) for p in squid_src_dir.rglob("*.goose"))

    (WORK / "native").symlink_to(ROOT / "native")
    sh_dir = WORK / "selfhost_copy"
    shutil.copytree(ROOT / "selfhost", sh_dir, ignore=shutil.ignore_patterns("results"))
    sh_entry = sh_dir / "main.goose"
    sh_loc = sum(len(p.read_text().splitlines()) for p in (ROOT / "selfhost").glob("*.goose"))

    print(f"Workloads: selfhost={sh_loc} LOC, squid-lang@{SQUID_COMMIT[:12]}={squid_loc} LOC (load={load_start})", flush=True)

    # Suite 3A: Resident --watch
    print("\n=== Suite 3A: Resident --watch (-O0, --jobs 8, Direct Wasm64, 5 rounds) ===", flush=True)
    sh_driver = sh_dir / "driver.goose"
    sh_driver_orig = sh_driver.read_text()
    sh_scalar_needle = "    var digits: u8[>..] = [];"
    sh_scalar_repl = "    let _watch_probe = __I__ + 1;\n    var digits: u8[>..] = [];"
    sh_struct_needle = "    if value < 0 { out.push('-'); n = (-(value + 1)) as u64 + 1; }"
    sh_struct_repl = "    if value < 0 { out.push('-'); n = (-(value + 1)) as u64 + 1; }\n    if value == -__I__ - 9999999 { digits.push('0'); digits.pop(); }"

    squid_compile = squid_src_dir / "compile.goose"
    squid_compile_orig = squid_compile.read_text()
    sq_scalar_needle = "    var staged_units: u32[>..<] = [];"
    sq_scalar_repl = "    let _watch_probe = build_inputs + __I__;\n    var staged_units: u32[>..<] = [];"
    sq_struct_needle = "    return compileWithStaged(units, entry, bytes, detail, staged_units, build_inputs);"
    sq_struct_repl = "    if build_inputs == -__I__ - 9999999 { staged_units.push(entry); staged_units.pop(); }\n    return compileWithStaged(units, entry, bytes, detail, staged_units, build_inputs);"

    sh_w_args = ["--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "262144"]
    sq_w_args = ["--library", "--reachable-program", "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536"]

    watch_res = {}
    for label, comp in [("unprof", GW_UNPROF), ("pgo", GW_PGO)]:
        w_sh = measure_watch(
            comp, WORK / f"w_sh_{label}", sh_entry, sh_w_args,
            sh_driver, sh_driver_orig, sh_scalar_needle, sh_scalar_repl, sh_struct_needle, sh_struct_repl,
            rounds=5,
        )
        watch_res[f"selfhost_{label}"] = w_sh
        print(f"  selfhost ({label:6s}): scalar={w_sh['scalar']['median_wall_ms']:6.1f}ms (min {w_sh['scalar']['min_wall_ms']:5.1f}ms) | "
              f"struct={w_sh['structural']['median_wall_ms']:6.1f}ms (min {w_sh['structural']['min_wall_ms']:5.1f}ms)", flush=True)
        w_sq = measure_watch(
            comp, WORK / f"w_sq_{label}", squid_entry, sq_w_args,
            squid_compile, squid_compile_orig, sq_scalar_needle, sq_scalar_repl, sq_struct_needle, sq_struct_repl,
            rounds=5,
        )
        watch_res[f"squid_{label}"] = w_sq
        print(f"  squid    ({label:6s}): scalar={w_sq['scalar']['median_wall_ms']:6.1f}ms (min {w_sq['scalar']['min_wall_ms']:5.1f}ms) | "
              f"struct={w_sq['structural']['median_wall_ms']:6.1f}ms (min {w_sq['structural']['min_wall_ms']:5.1f}ms)", flush=True)

    # Suite 3B: Check comparison (wall + wait4 CPU time) vs upstream Goose v2026.5
    print("\n=== Suite 3B: Check comparison (wall & wait4 CPU time) vs upstream Goose v2026.5 ===", flush=True)
    checks = {
        "selfhost_goosew_unprof_j8": bench_runs([GW_UNPROF, ROOT / "selfhost/main.goose", "--stdlib", STDLIB, "--jobs", "8", "--check"], 3, CORES_8),
        "selfhost_goosew_pgo_j8": bench_runs([GW_PGO, ROOT / "selfhost/main.goose", "--stdlib", STDLIB, "--jobs", "8", "--check"], 3, CORES_8),
        "selfhost_goosew_unprof_j1": bench_runs([GW_UNPROF, ROOT / "selfhost/main.goose", "--stdlib", STDLIB, "--jobs", "1", "--check"], 3, {7}),
        "selfhost_upstream_v2026_5": bench_runs([UP_GOOSE, "check", ROOT / "selfhost/main.goose", "--stdlib", UP_STDLIB], 2, {7}),
        "squid_goosew_unprof_j8": bench_runs([GW_UNPROF, squid_entry, "--stdlib", STDLIB, "--header", WORK / "sq.h", "--jobs", "8", "--check"], 3, CORES_8),
        "squid_goosew_pgo_j8": bench_runs([GW_PGO, squid_entry, "--stdlib", STDLIB, "--header", WORK / "sq.h", "--jobs", "8", "--check"], 3, CORES_8),
        "squid_goosew_unprof_j1": bench_runs([GW_UNPROF, squid_entry, "--stdlib", STDLIB, "--header", WORK / "sq.h", "--jobs", "1", "--check"], 3, {7}),
        "squid_upstream_v2026_5": bench_runs([UP_GOOSE, "check", squid_entry, "--stdlib", UP_STDLIB], 2, {7}),
    }
    for k, v in checks.items():
        print(f"  {k:28s} wall={v['median_wall_s']:6.3f}s  cpu={v['median_cpu_s']:6.3f}s  rss={v['maxrss_mb']:6.1f}MB  rc={v['rc']}", flush=True)

    clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
    up_ver = subprocess.check_output([str(UP_GOOSE), "--version"], text=True).strip()
    gw_ver = subprocess.check_output([str(GW_UNPROF), "--version"], text=True).strip()
    load_end = [round(x, 2) for x in os.getloadavg()]

    payload = {
        "date": "2026-12-04",
        "host": platform.platform(),
        "loadavg_start": load_start,
        "loadavg_end": load_end,
        "workloads": {
            "selfhost_loc": sh_loc,
            "squid_commit": SQUID_COMMIT,
            "squid_loc": squid_loc,
        },
        "versions": {
            "upstream_goose": up_ver,
            "upstream_goose_sha256": sha256_file(UP_GOOSE),
            "goosew": gw_ver,
            "goosew_unprof_sha256": sha256_file(GW_UNPROF),
            "goosew_pgo_sha256": sha256_file(GW_PGO),
            "clang": clang_ver,
        },
        "suite3a_watch": watch_res,
        "suite3b_checks": checks,
    }
    out_json = OUT_DIR / "watch_and_upstream.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nWrote {out_json} (load_end={load_end})")
    shutil.rmtree(WORK)


if __name__ == "__main__":
    main()
