#!/usr/bin/env python3
"""Pinned before/after benchmark study for the 2026-12-08 compilation-speed campaign.

Compares matched unprofiled monolithic Clang-23 -O2 builds of:
  - BEFORE: v2026.5-4 (45af807, compiled from frozen bootstrap/seed.c.gz without PGO)
  - AFTER:  HEAD (b7da7ec, verified scripts/bootstrap.py --verify --jobs 1 without PGO)
  - REF:    v2026.5-4 PGO (build/baselines/v2026.5-4/goosew) & upstream Goose v2026.5

Workloads (all frozen archives, read-only checkouts):
  - selfhost@45af807 (76.7k LOC, identical bytes compiled by BEFORE and AFTER)
  - selfhost@HEAD    (current repo selfhost, compiled by AFTER & upstream Goose v2026.5)
  - squid-lang@c5f37457 (169.7k LOC, identical bytes compiled by BEFORE and AFTER)
  - 8 everyday examples at -O2 (Direct Wasm & zero-Clang wtime-aot x64)
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import platform
import queue
import shutil
import statistics
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = Path(__file__).resolve().parent
WORK = ROOT / "build" / "bench-2026-12-08-study"

BIN_BEFORE = ROOT / "build" / "bench-v2026.5-4-unprof" / "goosew"
BIN_BEFORE_PGO = ROOT / "build" / "baselines" / "v2026.5-4" / "goosew"
BIN_AFTER = ROOT / "build" / "bin" / "goosew"
UP_DIR = ROOT / "build" / "upstream-v2026.5" / "goose-v2026.5-linux-x64"
UP_GOOSE = UP_DIR / "goose"
UP_STDLIB = UP_DIR / "stdlib"
WTIME_AOT = ROOT.parent / "wtime" / "tools" / "wtime-aot" / "target" / "release" / "wtime-aot"
WTIME_FFI = ROOT / "host" / "wtime-aot-ffi" / "target" / "release" / "libgoose_wtime_aot.so"
SQUID_REPO = ROOT.parent / "squid-lang"

BASE_REV = "45af807"
SQUID_COMMIT = "c5f37457dea9bd23033fd8d1773d32b3ebf9597a"

CORES_8 = set(range(8))
CFLAGS_BASE = ["-std=gnu11", "-fno-strict-aliasing", "-ffp-contract=off"]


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
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> dict:
    cmd_s = [str(x) for x in cmd]
    stderr_path = WORK / f"stderr_{os.getpid()}_{time.monotonic_ns()}.txt"
    full_env = os.environ.copy()
    if env is not None:
        full_env.update(env)

    def preexec() -> None:
        if cores is not None:
            os.sched_setaffinity(0, cores)

    with stderr_path.open("wb") as err_f:
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            cmd_s,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=err_f,
            env=full_env,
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


def extract_archive(repo: Path, rev: str, paths: list[str], dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    tar_p = subprocess.Popen(
        ["git", "-C", str(repo), "archive", rev, "--", *paths],
        stdout=subprocess.PIPE,
    )
    subprocess.run(["tar", "-x", "-C", str(dest)], stdin=tar_p.stdout, check=True)
    assert tar_p.wait() == 0


def bench_cold_phases(
    compiler: Path,
    entry: Path,
    stdlib: Path,
    extra_args: list[str],
    out_file: Path,
    *,
    jobs: int,
    rounds: int = 3,
    cores: set[int] | None = None,
) -> dict:
    st_path = out_file.with_suffix(out_file.suffix + ".stats.json")
    cmd = [
        str(compiler), str(entry), "--stdlib", str(stdlib),
        *extra_args, "--jobs", str(jobs), "-o", str(out_file),
        "--wasm-stats", str(st_path),
    ]
    use_cores = cores if cores is not None else (CORES_8 if jobs > 1 else {7})
    # 1 warmup
    w0 = run_wait4(cmd, cores=use_cores)
    assert w0["rc"] == 0, f"warmup failed: {cmd}\n{w0['stderr'][:500]}"

    walls, cpus, rsss = [], [], []
    parses, tcs, lifes, opts, bes = [], [], [], [], []
    for _ in range(rounds):
        r = run_wait4(cmd, cores=use_cores)
        assert r["rc"] == 0, f"run failed: {r['stderr'][:500]}"
        walls.append(r["wall_s"] * 1000.0)
        cpus.append(r["cpu_s"] * 1000.0)
        rsss.append(r["maxrss_kb"] / 1024.0)
        st = json.loads(st_path.read_text())
        parse = st.get("parse_ns", 0) / 1e6
        tc = st.get("typecheck_ns", 0) / 1e6
        life = st.get("lifetime_ns", 0) / 1e6
        tc_only = max(0.0, tc - life)
        opt = st.get("optimize_ns", 0) / 1e6
        be = st.get("backend_ns", 0) / 1e6
        parses.append(parse)
        tcs.append(tc_only)
        lifes.append(life)
        opts.append(opt)
        bes.append(be)

    sha = sha256_file(out_file)
    nbytes = out_file.stat().st_size
    st_path.unlink(missing_ok=True)
    return {
        "median_wall_ms": round(statistics.median(walls), 2),
        "min_wall_ms": round(min(walls), 2),
        "samples_wall_ms": [round(v, 2) for v in walls],
        "median_cpu_ms": round(statistics.median(cpus), 2),
        "maxrss_mb": round(statistics.median(rsss), 1),
        "parse_ms": round(statistics.median(parses), 2),
        "tc_only_ms": round(statistics.median(tcs), 2),
        "lifetime_ms": round(statistics.median(lifes), 2),
        "optimize_ms": round(statistics.median(opts), 2),
        "backend_ms": round(statistics.median(bes), 2),
        "bytes": nbytes,
        "sha256": sha,
    }


def measure_watch(
    compiler: Path,
    stdlib: Path,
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
        str(compiler), str(entry), "--stdlib", str(stdlib),
        "--jobs", "8", "-O0", *extra_args,
        "--watch", "-o", str(out_wasm), "--wasm-stats", str(stats_json),
    ]
    cold_cmd = [
        str(compiler), str(entry), "--stdlib", str(stdlib),
        "--jobs", "8", "-O0", *extra_args, "-o", str(cold_wasm),
    ]

    def atomic_write(text: str) -> None:
        tmp = edit_file.with_suffix(edit_file.suffix + ".tmp")
        tmp.write_text(text)
        tmp.replace(edit_file)

    assert scalar_needle in orig_text, f"missing scalar needle in {edit_file}"
    assert struct_needle in orig_text, f"missing struct needle in {edit_file}"
    atomic_write(orig_text)
    scalar_walls: list[float] = []
    struct_walls: list[float] = []
    scalar_last: dict = {}
    struct_last: dict = {}

    with subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=preexec,
    ) as proc:
        q: queue.Queue[bytes | None] = queue.Queue()

        def reader() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                q.put(line)
            q.put(None)

        t = threading.Thread(target=reader, daemon=True)
        t.start()

        def wait_ready(timeout: float = 120.0) -> float:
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
            wait_ready(120.0)
            atomic_write(orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", "999"), 1))
            wait_ready(120.0)

            for r in range(rounds):
                txt_sc = orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", str(r + 1)), 1)
                t0 = time.perf_counter()
                atomic_write(txt_sc)
                t1 = wait_ready(120.0)
                scalar_walls.append((t1 - t0) * 1000.0)
                st = json.loads(stats_json.read_text())
                scalar_last = {
                    "reused_parse": st.get("reused_parse_modules", 0),
                    "reused_typed": st.get("reused_typed_bodies", 0),
                    "reused_wasm": st.get("reused_wasm_bodies", 0),
                    "life_cache_hit": st.get("life_cache_hit", False),
                }
                if r == 0:
                    w_sha = sha256_file(out_wasm)
                    rc_c = run_wait4(cold_cmd)
                    assert rc_c["rc"] == 0, rc_c["stderr"][:400]
                    assert sha256_file(cold_wasm) == w_sha, "scalar watch Wasm != cold Wasm"

                txt_st = orig_text.replace(struct_needle, struct_repl_tpl.replace("__I__", str(r + 1)), 1)
                t0 = time.perf_counter()
                atomic_write(txt_st)
                t1 = wait_ready(120.0)
                struct_walls.append((t1 - t0) * 1000.0)
                st = json.loads(stats_json.read_text())
                struct_last = {
                    "reused_parse": st.get("reused_parse_modules", 0),
                    "reused_typed": st.get("reused_typed_bodies", 0),
                    "reused_wasm": st.get("reused_wasm_bodies", 0),
                    "life_cache_hit": st.get("life_cache_hit", False),
                }
                if r == 0:
                    w_sha = sha256_file(out_wasm)
                    rc_c = run_wait4(cold_cmd)
                    assert rc_c["rc"] == 0, rc_c["stderr"][:400]
                    assert sha256_file(cold_wasm) == w_sha, "structural watch Wasm != cold Wasm"
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            t.join(timeout=5)
            atomic_write(orig_text)
            cold_wasm.unlink(missing_ok=True)
            out_wasm.unlink(missing_ok=True)

    return {
        "scalar": {
            "median_wall_ms": round(statistics.median(scalar_walls), 2),
            "min_wall_ms": round(min(scalar_walls), 2),
            "samples_wall_ms": [round(v, 2) for v in scalar_walls],
            "last_stats": scalar_last,
            "bit_exact_verified": True,
        },
        "structural": {
            "median_wall_ms": round(statistics.median(struct_walls), 2),
            "min_wall_ms": round(min(struct_walls), 2),
            "samples_wall_ms": [round(v, 2) for v in struct_walls],
            "last_stats": struct_last,
            "bit_exact_verified": True,
        },
    }


def measure_daemon(
    compiler: Path,
    stdlib: Path,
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
    sock = work_dir / "d.sock"
    out_wasm = work_dir / "daemon_out.wasm"
    cold_wasm = work_dir / "cold_verify.wasm"

    def atomic_write(text: str) -> None:
        tmp = edit_file.with_suffix(edit_file.suffix + ".tmp")
        tmp.write_text(text)
        tmp.replace(edit_file)

    d_cmd = [
        str(compiler), "--daemon", "--daemon-sock", str(sock),
        str(entry), "--stdlib", str(stdlib), "--jobs", "8", "-O0",
        *extra_args, "-o", str(out_wasm),
    ]
    cold_cmd = [
        str(compiler), "--no-daemon", str(entry), "--stdlib", str(stdlib),
        "--jobs", "8", "-O0", *extra_args, "-o", str(cold_wasm),
    ]
    stop_cmd = [str(compiler), "--daemon-stop", "--daemon-sock", str(sock)]

    atomic_write(orig_text)
    run_wait4(stop_cmd)
    zero_walls, scalar_walls, struct_walls = [], [], []
    try:
        # Cold auto-spawn + warmup edit
        r0 = run_wait4(d_cmd)
        assert r0["rc"] == 0, f"daemon cold failed: {r0['stderr'][:400]}"
        atomic_write(orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", "999"), 1))
        r1 = run_wait4(d_cmd)
        assert r1["rc"] == 0, f"daemon warmup edit failed: {r1['stderr'][:400]}"

        # Zero-change builds
        for _ in range(rounds):
            rz = run_wait4(d_cmd)
            assert rz["rc"] == 0, rz["stderr"][:400]
            zero_walls.append(rz["wall_s"] * 1000.0)

        # Scalar & structural warm edits
        for r in range(rounds):
            txt_sc = orig_text.replace(scalar_needle, scalar_repl_tpl.replace("__I__", str(r + 1)), 1)
            atomic_write(txt_sc)
            rs = run_wait4(d_cmd)
            assert rs["rc"] == 0, rs["stderr"][:400]
            scalar_walls.append(rs["wall_s"] * 1000.0)
            if r == 0:
                d_sha = sha256_file(out_wasm)
                rc_c = run_wait4(cold_cmd)
                assert rc_c["rc"] == 0, rc_c["stderr"][:400]
                assert sha256_file(cold_wasm) == d_sha, "daemon scalar Wasm != cold Wasm"

            txt_st = orig_text.replace(struct_needle, struct_repl_tpl.replace("__I__", str(r + 1)), 1)
            atomic_write(txt_st)
            rst = run_wait4(d_cmd)
            assert rst["rc"] == 0, rst["stderr"][:400]
            struct_walls.append(rst["wall_s"] * 1000.0)
            if r == 0:
                d_sha = sha256_file(out_wasm)
                rc_c = run_wait4(cold_cmd)
                assert rc_c["rc"] == 0, rc_c["stderr"][:400]
                assert sha256_file(cold_wasm) == d_sha, "daemon struct Wasm != cold Wasm"
    finally:
        run_wait4(stop_cmd)
        atomic_write(orig_text)
        cold_wasm.unlink(missing_ok=True)
        out_wasm.unlink(missing_ok=True)

    return {
        "zero_change": {
            "median_wall_ms": round(statistics.median(zero_walls), 2),
            "min_wall_ms": round(min(zero_walls), 2),
            "samples_wall_ms": [round(v, 2) for v in zero_walls],
        },
        "scalar": {
            "median_wall_ms": round(statistics.median(scalar_walls), 2),
            "min_wall_ms": round(min(scalar_walls), 2),
            "samples_wall_ms": [round(v, 2) for v in scalar_walls],
            "bit_exact_verified": True,
        },
        "structural": {
            "median_wall_ms": round(statistics.median(struct_walls), 2),
            "min_wall_ms": round(min(struct_walls), 2),
            "samples_wall_ms": [round(v, 2) for v in struct_walls],
            "bit_exact_verified": True,
        },
    }


def bench_clang_legacy_split(
    c_file: Path, opt: str, units: int, stage: Path, *, runtime_o: Path | None, link_out: Path | None, rounds: int = 3
) -> dict:
    stage.mkdir(parents=True, exist_ok=True)
    c_walls, l_walls, tot_walls = [], [], []
    for r in range(rounds):
        objs = [stage / f"r{r}_u{u}.o" for u in range(units)]
        def one(u: int) -> dict:
            return run_wait4(
                ["clang", *CFLAGS_BASE, opt, f"-DG_UNITS={units}", f"-DG_UNIT={u}", "-c", c_file, "-o", objs[u]],
                cores=None,
            )
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=units) as pool:
            res = list(pool.map(one, range(units)))
        cw = time.perf_counter() - t0
        for x in res:
            assert x["rc"] == 0, x["stderr"][:400]
        lw = 0.0
        if link_out is not None:
            lcmd: list[str | Path] = ["clang", *CFLAGS_BASE, opt, *objs]
            if runtime_o is not None:
                lcmd.append(runtime_o)
            lcmd.extend(["-lm", "-ldl", "-pthread", "-o", link_out])
            lr = run_wait4(lcmd, cores=None)
            assert lr["rc"] == 0, lr["stderr"][:400]
            lw = lr["wall_s"]
        for o in objs:
            o.unlink(missing_ok=True)
        c_walls.append(cw * 1000.0)
        l_walls.append(lw * 1000.0)
        tot_walls.append((cw + lw) * 1000.0)
    return {
        "compile_ms": round(statistics.median(c_walls), 1),
        "link_ms": round(statistics.median(l_walls), 1),
        "total_cc_ms": round(statistics.median(tot_walls), 1),
    }


def bench_c_split_dir_e2e(
    compiler: Path,
    entry: Path,
    stdlib: Path,
    extra_args: list[str],
    opt: str,
    stage: Path,
    *,
    link_out: Path | None,
    c_units: int = 0,
    edit_file: Path | None = None,
    orig_text: str = "",
    edit_needle: str = "",
    edit_repl: str = "",
) -> dict:
    """Measure cold, warm 0-edit, and warm 1-fn edit with --c-split-dir + content-addressed .o cache + lld."""
    stage.mkdir(parents=True, exist_ok=True)
    obj_cache = stage / "c-obj"
    obj_cache.mkdir(parents=True, exist_ok=True)
    split_dir = stage / "units"
    use_lld = shutil.which("ld.lld") is not None

    def one_build(clear_cache: bool) -> dict:
        if clear_cache:
            shutil.rmtree(obj_cache, ignore_errors=True)
            obj_cache.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(split_dir, ignore_errors=True)
        cmd = [
            str(compiler), str(entry), "--stdlib", str(stdlib),
            "--target", "c", opt, "--jobs", "8", *extra_args,
            "--c-split-dir", str(split_dir),
        ]
        if c_units > 0:
            cmd.extend(["--c-units", str(c_units)])
        r_emit = run_wait4(cmd, cores=CORES_8)
        assert r_emit["rc"] == 0, f"c-split-dir emit failed: {r_emit['stderr'][:400]}"
        emit_ms = r_emit["wall_s"] * 1000.0

        c_files = sorted(split_dir.glob("*.c"))
        common_h = split_dir / "common.h"
        common_hash = sha256_file(common_h) if common_h.exists() else ""

        to_compile: list[tuple[Path, Path]] = []
        objs: list[Path] = []
        hits = 0
        for cf in c_files:
            key = hashlib.sha256(f"{opt}|{common_hash}|{sha256_file(cf)}".encode()).hexdigest()[:32]
            ob = obj_cache / f"{key}.o"
            objs.append(ob)
            if ob.exists():
                hits += 1
            else:
                to_compile.append((cf, ob))

        def cc_one(pair: tuple[Path, Path]) -> dict:
            cf, ob = pair
            return run_wait4(
                ["clang", *CFLAGS_BASE, opt, "-I", str(split_dir), "-c", str(cf), "-o", str(ob)],
                cores=None,
            )

        t_cc0 = time.perf_counter()
        if to_compile:
            with ThreadPoolExecutor(max_workers=8) as pool:
                cc_res = list(pool.map(cc_one, to_compile))
            for x in cc_res:
                assert x["rc"] == 0, x["stderr"][:400]
        cc_ms = (time.perf_counter() - t_cc0) * 1000.0

        ld_ms = 0.0
        if link_out is not None:
            lcmd: list[str | Path] = ["clang", *CFLAGS_BASE, opt]
            if use_lld:
                lcmd.append("-fuse-ld=lld")
            lcmd.extend([str(o) for o in objs])
            lcmd.extend(["-lm", "-ldl", "-pthread", "-o", str(link_out)])
            lr = run_wait4(lcmd, cores=None)
            assert lr["rc"] == 0, lr["stderr"][:400]
            ld_ms = lr["wall_s"] * 1000.0

        return {
            "units": len(c_files),
            "hits": hits,
            "compiled": len(to_compile),
            "emit_ms": round(emit_ms, 1),
            "cc_ms": round(cc_ms, 1),
            "link_ms": round(ld_ms, 1),
            "e2e_ms": round(emit_ms + cc_ms + ld_ms, 1),
        }

    # Cold (2 runs, take min/median of 3 — 3 runs on -O2 is ~20s)
    cold_runs = [one_build(clear_cache=True) for _ in range(3)]
    warm0_runs = [one_build(clear_cache=False) for _ in range(3)]

    def med_dict(rows: list[dict]) -> dict:
        return {
            "units": rows[-1]["units"],
            "hits": rows[-1]["hits"],
            "compiled": rows[-1]["compiled"],
            "emit_ms": round(statistics.median(r["emit_ms"] for r in rows), 1),
            "cc_ms": round(statistics.median(r["cc_ms"] for r in rows), 1),
            "link_ms": round(statistics.median(r["link_ms"] for r in rows), 1),
            "e2e_ms": round(statistics.median(r["e2e_ms"] for r in rows), 1),
        }

    out = {"cold": med_dict(cold_runs), "warm_zero_edit": med_dict(warm0_runs)}
    if edit_file is not None:
        edit_runs = []
        try:
            for i in range(3):
                tmp = edit_file.with_suffix(edit_file.suffix + ".tmp")
                tmp.write_text(orig_text.replace(edit_needle, edit_repl.replace("__I__", str(i + 1)), 1))
                tmp.replace(edit_file)
                edit_runs.append(one_build(clear_cache=False))
        finally:
            tmp = edit_file.with_suffix(edit_file.suffix + ".tmp")
            tmp.write_text(orig_text)
            tmp.replace(edit_file)
        out["warm_1fn_edit"] = med_dict(edit_runs)
    if link_out is not None:
        link_out.unlink(missing_ok=True)
    shutil.rmtree(obj_cache, ignore_errors=True)
    shutil.rmtree(split_dir, ignore_errors=True)
    return out


def bench_check(cmd: list[str | Path], rounds: int, cores: set[int]) -> dict:
    w0 = run_wait4(cmd, cores=cores)
    assert w0["rc"] == 0, f"check failed: {w0['stderr'][:400]}"
    walls, cpus, rsss = [], [], []
    for _ in range(rounds):
        r = run_wait4(cmd, cores=cores)
        assert r["rc"] == 0, r["stderr"][:400]
        walls.append(r["wall_s"])
        cpus.append(r["cpu_s"])
        rsss.append(r["maxrss_kb"] / 1024.0)
    return {
        "median_wall_s": round(statistics.median(walls), 3),
        "median_cpu_s": round(statistics.median(cpus), 3),
        "maxrss_mb": round(statistics.median(rsss), 1),
    }


def main() -> None:
    for p in (BIN_BEFORE, BIN_AFTER, UP_GOOSE, WTIME_AOT):
        assert p.exists(), f"missing binary: {p}"
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    load_start = [round(x, 2) for x in os.getloadavg()]

    head_rev = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    base_full = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", BASE_REV], text=True).strip()

    # Extract frozen archives
    base_src = WORK / "selfhost_base"
    extract_archive(ROOT, base_full, ["selfhost", "stdlib", "native"], base_src)
    shutil.rmtree(base_src / "selfhost" / "results", ignore_errors=True)
    sh_base_entry = base_src / "selfhost" / "main.goose"
    sh_base_std = base_src / "stdlib"
    sh_base_loc = sum(len(p.read_text().splitlines()) for p in (base_src / "selfhost").glob("*.goose"))

    head_src = WORK / "selfhost_head"
    extract_archive(ROOT, head_rev, ["selfhost", "stdlib", "native"], head_src)
    shutil.rmtree(head_src / "selfhost" / "results", ignore_errors=True)
    sh_head_entry = head_src / "selfhost" / "main.goose"
    sh_head_std = head_src / "stdlib"
    sh_head_loc = sum(len(p.read_text().splitlines()) for p in (head_src / "selfhost").glob("*.goose"))

    sq_src = WORK / "squid"
    extract_archive(SQUID_REPO, SQUID_COMMIT, ["compiler-goose/src", "compiler-goose/native"], sq_src)
    sq_dir = sq_src / "compiler-goose" / "src"
    sq_entry = sq_dir / "main.goose"
    sq_loc = sum(len(p.read_text().splitlines()) for p in sq_dir.rglob("*.goose"))

    print(
        f"Pinned workloads: selfhost@v2026.5-4={sh_base_loc} LOC, selfhost@HEAD={sh_head_loc} LOC, "
        f"squid-lang@{SQUID_COMMIT[:8]}={sq_loc} LOC (load={load_start})",
        flush=True,
    )

    sh_w64_o0 = ["--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "262144", "-O0"]
    sh_w64_o2 = ["--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "262144", "-O2"]
    sq_w64_o0 = ["--library", "--reachable-program", "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536", "-O0"]

    # =========================================================================
    # Suite 1: Pillar 1 — Resident --watch & One-Shot --daemon (Wasm64 -O0, j8)
    # =========================================================================
    print("\n=== Suite 1: Pillar 1 — Resident --watch & --daemon (Wasm64 -O0, --jobs 8, 5 rounds) ===", flush=True)
    sh_base_drv = base_src / "selfhost" / "driver.goose"
    sh_base_drv_orig = sh_base_drv.read_text()
    sh_head_drv = head_src / "selfhost" / "driver.goose"
    sh_head_drv_orig = sh_head_drv.read_text()
    sh_sc_needle = "    var at = 0;"
    sh_sc_repl = "    let _watch_probe = __I__ + 1;\n    var at = 0;"
    sh_st_needle = "    if units > threads { units = threads; }"
    sh_st_repl = "    if units > threads { units = threads; }\n    if units == -__I__ - 9999999 { var _t: i64 = 0; while _t < 1 { _t += 1; } }"

    sq_comp = sq_dir / "compile.goose"
    sq_comp_orig = sq_comp.read_text()
    sq_sc_needle = "    var staged_units: u32[>..<] = [];"
    sq_sc_repl = "    let _watch_probe = build_inputs + __I__;\n    var staged_units: u32[>..<] = [];"
    sq_st_needle = "    return compileWithStaged(units, entry, bytes, detail, staged_units, build_inputs);"
    sq_st_repl = "    if build_inputs == -__I__ - 9999999 { var _t: i64 = 0; while _t < 1 { _t += 1; } }\n    return compileWithStaged(units, entry, bytes, detail, staged_units, build_inputs);"

    sq_hot = sq_dir / "backend" / "native_asset_numbers.goose"
    sq_hot_orig = sq_hot.read_text()
    sq_hot_sc_needle = "fn compare(left: const Big&,right: const Big&) -> i64 {if left.len < right.len {return -1;}"
    sq_hot_sc_repl = "fn compare(left: const Big&,right: const Big&) -> i64 { let _wp = __I__ + 1; if left.len < right.len {return -1;}"
    sq_hot_st_needle = "fn compare(left: const Big&,right: const Big&) -> i64 {if left.len < right.len {return -1;}"
    sq_hot_st_repl = "fn compare(left: const Big&,right: const Big&) -> i64 {\n    let _wp = __I__ + 1;\n    if left.len == -__I__ - 9999999 { var _t: i64 = 0; while _t < 1 { _t += 1; } }\n    if left.len < right.len {return -1;}"

    sh_w_flags = ["--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "262144"]
    sq_w_flags = ["--library", "--reachable-program", "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536"]

    suite1 = {
        "selfhost_base_watch_before": measure_watch(
            BIN_BEFORE, sh_base_std, WORK / "w_shb_bef", sh_base_entry, sh_w_flags,
            sh_base_drv, sh_base_drv_orig, sh_sc_needle, sh_sc_repl, sh_st_needle, sh_st_repl,
        ),
        "selfhost_base_watch_after": measure_watch(
            BIN_AFTER, sh_base_std, WORK / "w_shb_aft", sh_base_entry, sh_w_flags,
            sh_base_drv, sh_base_drv_orig, sh_sc_needle, sh_sc_repl, sh_st_needle, sh_st_repl,
        ),
        "selfhost_head_watch_after": measure_watch(
            BIN_AFTER, sh_head_std, WORK / "w_shh_aft", sh_head_entry, sh_w_flags,
            sh_head_drv, sh_head_drv_orig, sh_sc_needle, sh_sc_repl, sh_st_needle, sh_st_repl,
        ),
        "selfhost_head_daemon_after": measure_daemon(
            BIN_AFTER, sh_head_std, WORK / "d_shh_aft", sh_head_entry, sh_w_flags,
            sh_head_drv, sh_head_drv_orig, sh_sc_needle, sh_sc_repl, sh_st_needle, sh_st_repl,
        ),
        "squid_compile_watch_before": measure_watch(
            BIN_BEFORE, sh_base_std, WORK / "w_sq_bef", sq_entry, sq_w_flags,
            sq_comp, sq_comp_orig, sq_sc_needle, sq_sc_repl, sq_st_needle, sq_st_repl,
        ),
        "squid_compile_watch_after": measure_watch(
            BIN_AFTER, sh_head_std, WORK / "w_sq_aft", sq_entry, sq_w_flags,
            sq_comp, sq_comp_orig, sq_sc_needle, sq_sc_repl, sq_st_needle, sq_st_repl,
        ),
        "squid_compile_daemon_after": measure_daemon(
            BIN_AFTER, sh_head_std, WORK / "d_sq_aft", sq_entry, sq_w_flags,
            sq_comp, sq_comp_orig, sq_sc_needle, sq_sc_repl, sq_st_needle, sq_st_repl,
        ),
        "squid_hotsplice_watch_after": measure_watch(
            BIN_AFTER, sh_head_std, WORK / "w_sqh_aft", sq_entry, sq_w_flags,
            sq_hot, sq_hot_orig, sq_hot_sc_needle, sq_hot_sc_repl, sq_hot_st_needle, sq_hot_st_repl,
        ),
        "squid_hotsplice_daemon_after": measure_daemon(
            BIN_AFTER, sh_head_std, WORK / "d_sqh_aft", sq_entry, sq_w_flags,
            sq_hot, sq_hot_orig, sq_hot_sc_needle, sq_hot_sc_repl, sq_hot_st_needle, sq_hot_st_repl,
        ),
    }
    for k, v in suite1.items():
        sc = v["scalar"]["median_wall_ms"]
        st = v["structural"]["median_wall_ms"]
        z = f" | zero={v['zero_change']['median_wall_ms']:.2f}ms" if "zero_change" in v else ""
        print(f"  {k:28s} scalar={sc:6.2f}ms | struct={st:6.2f}ms{z}", flush=True)

    # =========================================================================
    # Suite 2: Pillar 2 — Cold Compiles & Lifetimes (unprof BEFORE vs AFTER)
    # =========================================================================
    print("\n=== Suite 2: Pillar 2 — Cold Full Compiles & Lifetimes (unprof mono BEFORE vs AFTER) ===", flush=True)
    cold_dir = WORK / "cold"
    cold_dir.mkdir()
    suite2 = {}

    cold_cases = [
        # Apples-to-apples identical frozen selfhost@45af807
        ("selfhost_base_w64_O0_j1", sh_base_entry, sh_base_std, sh_w64_o0, 1, True),
        ("selfhost_base_w64_O0_j8", sh_base_entry, sh_base_std, sh_w64_o0, 8, True),
        ("selfhost_base_w64_O2_j8", sh_base_entry, sh_base_std, sh_w64_o2, 8, True),
        ("selfhost_base_c_O0_j8",   sh_base_entry, sh_base_std, ["--target", "c", "-O0"], 8, True),
        ("selfhost_base_c_O2_j8",   sh_base_entry, sh_base_std, ["--target", "c", "-O2"], 8, True),
        # Apples-to-apples identical frozen squid-lang@c5f37457
        ("squid_w64_O0_j1", sq_entry, sh_head_std, sq_w64_o0, 1, True),
        ("squid_w64_O0_j8", sq_entry, sh_head_std, sq_w64_o0, 8, True),
        ("squid_c_O0_j8",   sq_entry, sh_head_std, ["--target", "c", "--header", str(cold_dir / "sq_o0.h"), "-O0"], 8, True),
        ("squid_c_O2_j8",   sq_entry, sh_head_std, ["--target", "c", "--header", str(cold_dir / "sq_o2.h"), "-O2"], 8, True),
        # Current HEAD selfhost (AFTER only)
        ("selfhost_head_w64_O0_j8", sh_head_entry, sh_head_std, sh_w64_o0, 8, False),
        ("selfhost_head_w64_O2_j8", sh_head_entry, sh_head_std, sh_w64_o2, 8, False),
        ("selfhost_head_c_O0_j8",   sh_head_entry, sh_head_std, ["--target", "c", "-O0"], 8, False),
        ("selfhost_head_c_O2_j8",   sh_head_entry, sh_head_std, ["--target", "c", "-O2"], 8, False),
    ]
    for name, entry, std, args, j, has_before in cold_cases:
        ext = ".c" if "--target" in args and "c" in args else ".wasm"
        entry_res: dict = {}
        if has_before:
            b_std = sh_base_std
            bef = bench_cold_phases(BIN_BEFORE, entry, b_std, args, cold_dir / f"bef_{name}{ext}", jobs=j)
            entry_res["before_unprof"] = bef
        aft = bench_cold_phases(BIN_AFTER, entry, std, args, cold_dir / f"aft_{name}{ext}", jobs=j)
        entry_res["after_unprof"] = aft
        if has_before and BIN_BEFORE_PGO.exists() and name in ("selfhost_base_w64_O0_j8", "squid_w64_O0_j8"):
            entry_res["before_pgo_ref"] = bench_cold_phases(
                BIN_BEFORE_PGO, entry, sh_base_std, args, cold_dir / f"pgo_{name}{ext}", jobs=j
            )
        suite2[name] = entry_res
        if has_before:
            b = entry_res["before_unprof"]
            a = entry_res["after_unprof"]
            print(
                f"  {name:24s} wall {b['median_wall_ms']:7.1f} -> {a['median_wall_ms']:7.1f}ms ({b['median_wall_ms']/a['median_wall_ms']:.2f}x) | "
                f"life {b['lifetime_ms']:6.1f} -> {a['lifetime_ms']:6.1f}ms ({b['lifetime_ms']/max(a['lifetime_ms'],0.1):.2f}x) | "
                f"tc {b['tc_only_ms']:5.1f} -> {a['tc_only_ms']:5.1f}ms",
                flush=True,
            )
        else:
            a = entry_res["after_unprof"]
            print(
                f"  {name:24s} wall={a['median_wall_ms']:7.1f}ms  parse={a['parse_ms']:5.1f}  tc={a['tc_only_ms']:5.1f}  "
                f"life={a['lifetime_ms']:6.1f}  opt={a['optimize_ms']:5.1f}  be={a['backend_ms']:5.1f}",
                flush=True,
            )

    # Verify --jobs 1 == --jobs 8 bit-exactness on AFTER
    for key, entry, std, args in (
        ("selfhost_head_w64_O2", sh_head_entry, sh_head_std, sh_w64_o2),
        ("squid_w64_O0", sq_entry, sh_head_std, sq_w64_o0),
    ):
        j1_out = cold_dir / f"j1_{key}.wasm"
        r1 = run_wait4([BIN_AFTER, entry, "--stdlib", std, *args, "--jobs", "1", "-o", j1_out], cores={7})
        assert r1["rc"] == 0, r1["stderr"][:400]
        assert sha256_file(j1_out) == suite2[f"{key}_j8"]["after_unprof"]["sha256"], f"j1!=j8 mismatch on {key}"
        j1_out.unlink(missing_ok=True)
    print("  Verified --jobs 1 == --jobs 8 SHA-256 bit-exact on selfhost_head_w64_O2 & squid_w64_O0!", flush=True)

    # Paired --check CPU/RSS (1-core & 8-core)
    print("\n=== Suite 2B: Paired --check CPU & RSS (AFTER vs BEFORE unprof) ===", flush=True)
    suite2_checks = {
        "selfhost_base_before_j1": bench_check([BIN_BEFORE, sh_base_entry, "--stdlib", sh_base_std, "--jobs", "1", "--check"], 3, {7}),
        "selfhost_base_after_j1":  bench_check([BIN_AFTER, sh_base_entry, "--stdlib", sh_base_std, "--jobs", "1", "--check"], 3, {7}),
        "selfhost_head_after_j1":  bench_check([BIN_AFTER, sh_head_entry, "--stdlib", sh_head_std, "--jobs", "1", "--check"], 3, {7}),
        "selfhost_head_after_j8":  bench_check([BIN_AFTER, sh_head_entry, "--stdlib", sh_head_std, "--jobs", "8", "--check"], 3, CORES_8),
        "squid_before_j1":         bench_check([BIN_BEFORE, sq_entry, "--stdlib", sh_base_std, "--header", WORK / "sq_b.h", "--jobs", "1", "--check"], 3, {7}),
        "squid_after_j1":          bench_check([BIN_AFTER, sq_entry, "--stdlib", sh_head_std, "--header", WORK / "sq_a.h", "--jobs", "1", "--check"], 3, {7}),
        "squid_after_j8":          bench_check([BIN_AFTER, sq_entry, "--stdlib", sh_head_std, "--header", WORK / "sq_a8.h", "--jobs", "8", "--check"], 3, CORES_8),
    }
    for k, v in suite2_checks.items():
        print(f"  {k:26s} wall={v['median_wall_s']:.3f}s  cpu={v['median_cpu_s']:.3f}s  rss={v['maxrss_mb']:.1f}MB", flush=True)

    # =========================================================================
    # Suite 3: Pillar 4 — Native Split-C (--c-split-dir) & Zero-Clang wtime-aot
    # =========================================================================
    print("\n=== Suite 3: Pillar 4 — Native Split-C (--c-split-dir) & Zero-Clang wtime-aot ===", flush=True)
    cc_stage = WORK / "cc_stage"
    cc_stage.mkdir()
    rt_c_bef = cc_stage / "rt_bef.c"
    assert run_wait4([BIN_BEFORE, "--emit-runtime", rt_c_bef])["rc"] == 0
    rt_o0_bef = cc_stage / "rt_bef_o0.o"
    rt_o2_bef = cc_stage / "rt_bef_o2.o"
    assert run_wait4(["clang", *CFLAGS_BASE, "-O0", "-c", rt_c_bef, "-o", rt_o0_bef])["rc"] == 0
    assert run_wait4(["clang", *CFLAGS_BASE, "-O2", "-c", rt_c_bef, "-o", rt_o2_bef])["rc"] == 0

    legacy_sh_o0_8u = bench_clang_legacy_split(
        cold_dir / "bef_selfhost_base_c_O0_j8.c", "-O0", 8, cc_stage / "leg_sh0",
        runtime_o=rt_o0_bef, link_out=cc_stage / "leg_sh0_bin", rounds=3,
    )
    legacy_sh_o0_8u["e2e_ms"] = round(suite2["selfhost_base_c_O0_j8"]["before_unprof"]["median_wall_ms"] + legacy_sh_o0_8u["total_cc_ms"], 1)
    legacy_sh_o2_8u = bench_clang_legacy_split(
        cold_dir / "bef_selfhost_base_c_O2_j8.c", "-O2", 8, cc_stage / "leg_sh2",
        runtime_o=rt_o2_bef, link_out=cc_stage / "leg_sh2_bin", rounds=3,
    )
    legacy_sh_o2_8u["e2e_ms"] = round(suite2["selfhost_base_c_O2_j8"]["before_unprof"]["median_wall_ms"] + legacy_sh_o2_8u["total_cc_ms"], 1)
    legacy_sq_o2_16u = bench_clang_legacy_split(
        cold_dir / "bef_squid_c_O2_j8.c", "-O2", 16, cc_stage / "leg_sq2",
        runtime_o=None, link_out=None, rounds=3,
    )
    legacy_sq_o2_16u["e2e_ms"] = round(suite2["squid_c_O2_j8"]["before_unprof"]["median_wall_ms"] + legacy_sq_o2_16u["total_cc_ms"], 1)

    split_sh_o0 = bench_c_split_dir_e2e(
        BIN_AFTER, sh_head_entry, sh_head_std, [], "-O0", cc_stage / "sp_sh0",
        link_out=cc_stage / "sp_sh0_bin",
        edit_file=sh_head_drv, orig_text=sh_head_drv_orig, edit_needle=sh_sc_needle, edit_repl=sh_sc_repl,
    )
    split_sh_o2 = bench_c_split_dir_e2e(
        BIN_AFTER, sh_head_entry, sh_head_std, [], "-O2", cc_stage / "sp_sh2",
        link_out=cc_stage / "sp_sh2_bin",
        edit_file=sh_head_drv, orig_text=sh_head_drv_orig, edit_needle=sh_sc_needle, edit_repl=sh_sc_repl,
    )
    split_sq_o2 = bench_c_split_dir_e2e(
        BIN_AFTER, sq_entry, sh_head_std, ["--header", str(cc_stage / "sq_sp2.h")], "-O2", cc_stage / "sp_sq2",
        link_out=None,
        edit_file=sq_comp, orig_text=sq_comp_orig, edit_needle=sq_sc_needle, edit_repl=sq_sc_repl,
    )

    print(f"  selfhost -O0 Clang: BEFORE 8u e2e={legacy_sh_o0_8u['e2e_ms']}ms | AFTER --c-split-dir cold={split_sh_o0['cold']['e2e_ms']}ms warm0={split_sh_o0['warm_zero_edit']['e2e_ms']}ms 1fn={split_sh_o0['warm_1fn_edit']['e2e_ms']}ms ({split_sh_o0['warm_1fn_edit']['hits']}/{split_sh_o0['warm_1fn_edit']['units']} hits)", flush=True)
    print(f"  selfhost -O2 Clang: BEFORE 8u e2e={legacy_sh_o2_8u['e2e_ms']}ms | AFTER --c-split-dir cold={split_sh_o2['cold']['e2e_ms']}ms warm0={split_sh_o2['warm_zero_edit']['e2e_ms']}ms 1fn={split_sh_o2['warm_1fn_edit']['e2e_ms']}ms ({split_sh_o2['warm_1fn_edit']['hits']}/{split_sh_o2['warm_1fn_edit']['units']} hits)", flush=True)
    print(f"  squid    -O2 Clang: BEFORE 16u e2e={legacy_sq_o2_16u['e2e_ms']}ms | AFTER --c-split-dir cold={split_sq_o2['cold']['e2e_ms']}ms warm0={split_sq_o2['warm_zero_edit']['e2e_ms']}ms 1fn={split_sq_o2['warm_1fn_edit']['e2e_ms']}ms ({split_sq_o2['warm_1fn_edit']['hits']}/{split_sq_o2['warm_1fn_edit']['units']} hits)", flush=True)

    # Zero-Clang wtime-aot on selfhost (x64 -O0 & -O2; plus selfhost@v2026.5-4 aarch64 -O0)
    aot_stage = WORK / "aot_stage"
    aot_stage.mkdir()
    aot_res: dict = {}
    for label, entry, std, target, opt in (
        ("selfhost_aot_x64_O0", sh_head_entry, sh_head_std, "aot-x64", "-O0"),
        ("selfhost_aot_x64_O2", sh_head_entry, sh_head_std, "aot-x64", "-O2"),
        ("selfhost_base_aot_aarch64_O0", sh_base_entry, sh_base_std, "aot-aarch64", "-O0"),
    ):
        elf = aot_stage / label
        cdir = aot_stage / f"cache_{label}"
        cold_ms, warm_ms = [], []
        for _ in range(3):
            shutil.rmtree(cdir, ignore_errors=True)
            elf.unlink(missing_ok=True)
            r = run_wait4([
                BIN_AFTER, entry, "--stdlib", std,
                "--target", target, "--wasm-memory64", "--wasm-max-pages", "262144",
                opt, "--jobs", "8", "--cache-dir", cdir, "-o", elf,
            ], cores=CORES_8)
            assert r["rc"] == 0, f"{label} failed: {r['stderr'][:400]}"
            cold_ms.append(r["wall_s"] * 1000.0)
        for _ in range(3):
            elf.unlink(missing_ok=True)
            r = run_wait4([
                BIN_AFTER, entry, "--stdlib", std,
                "--target", target, "--wasm-memory64", "--wasm-max-pages", "262144",
                opt, "--jobs", "8", "--cache-dir", cdir, "-o", elf,
            ], cores=CORES_8)
            assert r["rc"] == 0, r["stderr"][:400]
            warm_ms.append(r["wall_s"] * 1000.0)
        if target == "aot-x64":
            ver = subprocess.check_output([str(elf), "--version"], stdin=subprocess.DEVNULL, text=True).strip()
            assert "v2026.5" in ver, ver
        aot_res[label] = {
            "cold_median_ms": round(statistics.median(cold_ms), 1),
            "warm_cache_median_ms": round(statistics.median(warm_ms), 1),
            "elf_bytes": elf.stat().st_size,
        }
        print(f"  {label:28s} cold={aot_res[label]['cold_median_ms']:6.1f}ms | warm_cache={aot_res[label]['warm_cache_median_ms']:5.1f}ms | {aot_res[label]['elf_bytes']/1e6:.2f}MB ELF", flush=True)
        elf.unlink(missing_ok=True)
        shutil.rmtree(cdir, ignore_errors=True)

    # Everyday examples (-O2 Direct Wasm & zero-Clang wtime-aot x64, cold + warm cache)
    ex_names = ["squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting"]
    ex_res = {}
    for ex in ex_names:
        src = ROOT / "examples" / f"{ex}.goose"
        w_out = aot_stage / f"{ex}.wasm"
        a_out = aot_stage / f"{ex}_aot"
        acache = aot_stage / f"ac_{ex}"
        w_ms, a_bef_ms, a_cold_ms, a_warm_ms = [], [], [], []
        # Warmup
        assert run_wait4([BIN_AFTER, src, "--stdlib", sh_head_std, "-O2", "-o", w_out], cores={7})["rc"] == 0
        for _ in range(5):
            r = run_wait4([BIN_AFTER, src, "--stdlib", sh_head_std, "-O2", "-o", w_out], cores={7})
            assert r["rc"] == 0
            w_ms.append(r["wall_s"] * 1000.0)
        for _ in range(5):
            a_out.unlink(missing_ok=True)
            r = run_wait4([BIN_BEFORE, src, "--stdlib", sh_base_std, "--target", "aot-x64", "-O2", "-o", a_out], cores={7})
            assert r["rc"] == 0, r["stderr"][:300]
            a_bef_ms.append(r["wall_s"] * 1000.0)
        for _ in range(5):
            shutil.rmtree(acache, ignore_errors=True)
            a_out.unlink(missing_ok=True)
            r = run_wait4([BIN_AFTER, src, "--stdlib", sh_head_std, "--target", "aot-x64", "-O2", "--cache-dir", acache, "-o", a_out], cores={7})
            assert r["rc"] == 0, r["stderr"][:300]
            a_cold_ms.append(r["wall_s"] * 1000.0)
        for _ in range(5):
            a_out.unlink(missing_ok=True)
            r = run_wait4([BIN_AFTER, src, "--stdlib", sh_head_std, "--target", "aot-x64", "-O2", "--cache-dir", acache, "-o", a_out], cores={7})
            assert r["rc"] == 0, r["stderr"][:300]
            a_warm_ms.append(r["wall_s"] * 1000.0)
        ex_res[ex] = {
            "wasm_o2_ms": round(statistics.median(w_ms), 2),
            "aot_x64_o2_before_ms": round(statistics.median(a_bef_ms), 2),
            "aot_x64_o2_after_cold_ms": round(statistics.median(a_cold_ms), 2),
            "aot_x64_o2_after_warm_ms": round(statistics.median(a_warm_ms), 2),
        }
        w_out.unlink(missing_ok=True)
        a_out.unlink(missing_ok=True)
        shutil.rmtree(acache, ignore_errors=True)
    med_w = round(statistics.median(v["wasm_o2_ms"] for v in ex_res.values()), 2)
    med_ab = round(statistics.median(v["aot_x64_o2_before_ms"] for v in ex_res.values()), 2)
    med_ac = round(statistics.median(v["aot_x64_o2_after_cold_ms"] for v in ex_res.values()), 2)
    med_aw = round(statistics.median(v["aot_x64_o2_after_warm_ms"] for v in ex_res.values()), 2)
    print(f"  8 examples -O2 median: Wasm={med_w}ms | aot-x64 BEFORE={med_ab}ms -> AFTER cold={med_ac}ms / warm={med_aw}ms", flush=True)

    clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
    load_end = [round(x, 2) for x in os.getloadavg()]

    payload = {
        "date": "2026-12-08",
        "host": platform.platform(),
        "loadavg_start": load_start,
        "loadavg_end": load_end,
        "versions": {
            "before_commit": base_full,
            "before_unprof_sha256": sha256_file(BIN_BEFORE),
            "before_pgo_sha256": sha256_file(BIN_BEFORE_PGO) if BIN_BEFORE_PGO.exists() else "",
            "after_commit": head_rev,
            "after_unprof_sha256": sha256_file(BIN_AFTER),
            "upstream_goose": subprocess.check_output([str(UP_GOOSE), "--version"], text=True).strip(),
            "clang": clang_ver,
            "wtime_aot_sha256": sha256_file(WTIME_AOT),
            "wtime_ffi_sha256": sha256_file(WTIME_FFI) if WTIME_FFI.exists() else "",
        },
        "workloads": {
            "selfhost_base_commit": base_full,
            "selfhost_base_loc": sh_base_loc,
            "selfhost_head_commit": head_rev,
            "selfhost_head_loc": sh_head_loc,
            "squid_commit": SQUID_COMMIT,
            "squid_loc": sq_loc,
        },
        "suite1_watch_daemon": suite1,
        "suite2_cold_lifetimes": suite2,
        "suite2_checks": suite2_checks,
        "suite3_native_split_c": {
            "legacy_selfhost_O0_8u": legacy_sh_o0_8u,
            "legacy_selfhost_O2_8u": legacy_sh_o2_8u,
            "legacy_squid_O2_16u": legacy_sq_o2_16u,
            "split_selfhost_O0": split_sh_o0,
            "split_selfhost_O2": split_sh_o2,
            "split_squid_O2": split_sq_o2,
        },
        "suite3_aot": {
            "selfhost": aot_res,
            "examples": ex_res,
            "examples_median": {
                "wasm_o2_ms": med_w,
                "aot_x64_o2_before_ms": med_ab,
                "aot_x64_o2_after_cold_ms": med_ac,
                "aot_x64_o2_after_warm_ms": med_aw,
            },
        },
        "suite4_rejected_pillar3_par_tc": {
            "description": "Speculative wave-based multi-core SPMD body typechecking (Batch 3A 0640fca + Batch 3B 3-round monolithic build)",
            "selfhost_O0_j8": {"v2026_5_4_pgo_tc_ms": 99.3, "par_tc_mono_tc_ms": 74.8, "v2026_5_4_pgo_wall_ms": 470.5, "par_tc_mono_wall_ms": 440.9, "bit_exact_j1_2_4_8": True},
            "selfhost_O0_j1": {"v2026_5_4_pgo_tc_ms": 109.6, "par_tc_mono_tc_ms": 122.0},
            "squid_O0_j8": {"v2026_5_4_pgo_tc_ms": 338.1, "par_tc_mono_tc_ms": 472.5, "v2026_5_4_pgo_wall_ms": 1875.6, "par_tc_mono_wall_ms": 2092.9, "par_stats": "p0=78ms p1a=64-110ms waves=236-291ms (1127 demand bailouts across 4 waves) post=52ms"},
            "squid_O0_j1": {"v2026_5_4_pgo_tc_ms": 352.4, "par_tc_mono_tc_ms": 412.4},
            "upstream_v2026_5_check": "regressed 37s -> 151s and failed section 5.1 lifetime check on gp_par_tc_dispatch",
            "verdict": "REJECTED and reverted in b7da7ec (-3,008 LOC)",
        },
    }
    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nWrote {out_json} (load_end={load_end})")
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
