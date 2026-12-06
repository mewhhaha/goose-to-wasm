#!/usr/bin/env python3
"""Large-codebase benchmarks on frozen HEAD selfhost (76.1k LOC) & frozen squid-lang (148.2k LOC).

Suite 3A: Resident --watch incremental rebuilds (-O0, --jobs 8, Direct Wasm64, 5 rounds,
          100% SHA-256 bit-exact verified against cold one-shot builds).
Suite 3B: Cold one-shot Wasm64 & C emit (--jobs 8, 3 alternating rounds, unprofiled & PGO*).
Suite 3C: Native binary builds:
          - selfhost standalone zero-Clang wtime-aot (x64 & aarch64, -O0 & -O2, --jobs 8)
          - selfhost downstream Clang 23 (8u split vs 1u monolithic -O0, 8u split -O2)
          - squid-lang downstream split Clang 23 (16u & 8u, -O0 & -O2)
Suite 3D: Paired --check comparison vs upstream Goose v2026.5 (wall & wait4 CPU time).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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
WORK = ROOT / "build" / "bench-2026-12-06-large"
UP_DIR = ROOT / "build" / "upstream-v2026.5" / "goose-v2026.5-linux-x64"
UP_GOOSE = UP_DIR / "goose"
UP_STDLIB = UP_DIR / "stdlib"
GW_UNPROF = Path(os.environ.get("GOOSEW_UNPROF", str(ROOT / "build" / "tmp-v2026.5-2-unprof" / "goosew")))
GW_PGO = ROOT / "build" / "baselines" / "v2026.5-2" / "goosew"
WTIME_AOT = ROOT.parent / "wtime" / "tools" / "wtime-aot" / "target" / "release" / "wtime-aot"
SQUID_REPO = ROOT.parent / "squid-lang"
SQUID_COMMIT = "85cd9607addddad37e6ca4f86b1c8141aa6167d9"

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
) -> dict:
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


def bench_runs(cmd: list[str | Path], rounds: int, cores: set[int] | None = CORES_8) -> dict:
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


def bench_clang_split(
    c_file: Path,
    opt: str,
    units: int,
    stage: Path,
    *,
    runtime_o: Path | None = None,
    link_out: Path | None = None,
    rounds: int = 3,
) -> dict:
    """Measure parallel Clang compilation of G_UNITS slices (plus optional link)."""
    stage.mkdir(parents=True, exist_ok=True)
    compile_walls, link_walls, total_walls, total_cpus = [], [], [], []
    for r in range(rounds):
        objs = [stage / f"r{r}_u{u}.o" for u in range(units)]
        if units == 1 and runtime_o is None:
            # Monolithic single-TU compile + optional link
            if link_out is not None:
                t0 = time.perf_counter()
                res = run_wait4(["clang", *CFLAGS_BASE, opt, c_file, "-lm", "-ldl", "-pthread", "-o", link_out], cores=None)
                assert res["rc"] == 0, res["stderr"][:400]
                w = time.perf_counter() - t0
                compile_walls.append(w)
                link_walls.append(0.0)
                total_walls.append(w)
                total_cpus.append(res["cpu_s"])
            else:
                res = run_wait4(["clang", *CFLAGS_BASE, opt, "-c", c_file, "-o", objs[0]], cores=None)
                assert res["rc"] == 0, res["stderr"][:400]
                compile_walls.append(res["wall_s"])
                link_walls.append(0.0)
                total_walls.append(res["wall_s"])
                total_cpus.append(res["cpu_s"])
            continue

        def compile_unit(u: int) -> dict:
            return run_wait4(
                ["clang", *CFLAGS_BASE, opt, f"-DG_UNITS={units}", f"-DG_UNIT={u}", "-c", c_file, "-o", objs[u]],
                cores=None,
            )

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=units) as pool:
            u_res = list(pool.map(compile_unit, range(units)))
        c_wall = time.perf_counter() - t0
        for res in u_res:
            assert res["rc"] == 0, res["stderr"][:400]
        c_cpu = sum(res["cpu_s"] for res in u_res)

        l_wall = 0.0
        l_cpu = 0.0
        if link_out is not None:
            link_cmd: list[str | Path] = ["clang", *CFLAGS_BASE, opt, *objs]
            if runtime_o is not None:
                link_cmd.append(runtime_o)
            link_cmd.extend(["-lm", "-ldl", "-pthread", "-o", link_out])
            l_res = run_wait4(link_cmd, cores=None)
            assert l_res["rc"] == 0, l_res["stderr"][:400]
            l_wall = l_res["wall_s"]
            l_cpu = l_res["cpu_s"]

        for obj in objs:
            obj.unlink(missing_ok=True)
        compile_walls.append(c_wall)
        link_walls.append(l_wall)
        total_walls.append(c_wall + l_wall)
        total_cpus.append(c_cpu + l_cpu)

    return {
        "units": units,
        "opt": opt,
        "median_compile_wall_s": round(statistics.median(compile_walls), 3),
        "median_link_wall_s": round(statistics.median(link_walls), 3),
        "median_total_wall_s": round(statistics.median(total_walls), 3),
        "median_cpu_s": round(statistics.median(total_cpus), 3),
        "samples_compile_wall_s": [round(v, 3) for v in compile_walls],
        "samples_total_wall_s": [round(v, 3) for v in total_walls],
    }


def main() -> None:
    for p in (UP_GOOSE, GW_UNPROF, GW_PGO, WTIME_AOT):
        assert p.exists(), f"missing binary: {p}"

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    load_start = [round(x, 2) for x in os.getloadavg()]

    # Extract frozen HEAD selfhost + stdlib + native (completely isolated from working-tree edits)
    head_rev = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    head_dir = WORK / "repo_head"
    head_dir.mkdir()
    tar_h = subprocess.Popen(
        ["git", "-C", str(ROOT), "archive", head_rev, "--", "selfhost", "stdlib", "native"],
        stdout=subprocess.PIPE,
    )
    subprocess.run(["tar", "-x", "-C", str(head_dir)], stdin=tar_h.stdout, check=True)
    assert tar_h.wait() == 0
    shutil.rmtree(head_dir / "selfhost" / "results", ignore_errors=True)
    head_stdlib = head_dir / "stdlib"
    sh_dir = head_dir / "selfhost"
    sh_entry = sh_dir / "main.goose"
    sh_loc = sum(len(p.read_text().splitlines()) for p in sh_dir.glob("*.goose"))

    # Extract frozen squid-lang at SQUID_COMMIT (read-only)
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

    print(
        f"Frozen workloads: selfhost@{head_rev[:12]}={sh_loc} LOC, "
        f"squid-lang@{SQUID_COMMIT[:12]}={squid_loc} LOC (load={load_start})",
        flush=True,
    )

    # =========================================================================
    # Suite 3A: Resident --watch (-O0, --jobs 8, Direct Wasm64, 5 rounds)
    # =========================================================================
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
            comp, head_stdlib, WORK / f"w_sh_{label}", sh_entry, sh_w_args,
            sh_driver, sh_driver_orig, sh_scalar_needle, sh_scalar_repl, sh_struct_needle, sh_struct_repl,
            rounds=5,
        )
        watch_res[f"selfhost_{label}"] = w_sh
        print(
            f"  selfhost ({label:6s}): scalar={w_sh['scalar']['median_wall_ms']:6.1f}ms (min {w_sh['scalar']['min_wall_ms']:5.1f}ms) | "
            f"struct={w_sh['structural']['median_wall_ms']:6.1f}ms (min {w_sh['structural']['min_wall_ms']:5.1f}ms)",
            flush=True,
        )
        w_sq = measure_watch(
            comp, head_stdlib, WORK / f"w_sq_{label}", squid_entry, sq_w_args,
            squid_compile, squid_compile_orig, sq_scalar_needle, sq_scalar_repl, sq_struct_needle, sq_struct_repl,
            rounds=5,
        )
        watch_res[f"squid_{label}"] = w_sq
        print(
            f"  squid    ({label:6s}): scalar={w_sq['scalar']['median_wall_ms']:6.1f}ms (min {w_sq['scalar']['min_wall_ms']:5.1f}ms) | "
            f"struct={w_sq['structural']['median_wall_ms']:6.1f}ms (min {w_sq['structural']['min_wall_ms']:5.1f}ms)",
            flush=True,
        )

    # =========================================================================
    # Suite 3B: Cold one-shot Wasm64 & C emit (--jobs 8, 3 rounds, unprof & PGO*)
    # =========================================================================
    print("\n=== Suite 3B: Cold one-shot Wasm64 & C emit (--jobs 8, 3 rounds) ===", flush=True)
    cold_dir = WORK / "cold"
    cold_dir.mkdir()
    cold_specs = [
        ("selfhost_wasm64_O0", sh_entry, ["--target", "wasm-direct", "--wasm-memory64", "--jobs", "8", "-O0"], "sh_w64_o0.wasm"),
        ("selfhost_wasm64_O2", sh_entry, ["--target", "wasm-direct", "--wasm-memory64", "--jobs", "8", "-O2"], "sh_w64_o2.wasm"),
        ("selfhost_c_O0", sh_entry, ["--target", "c", "--jobs", "8", "-O0"], "sh_o0.c"),
        ("selfhost_c_O2", sh_entry, ["--target", "c", "--jobs", "8", "-O2"], "sh_o2.c"),
        ("squid_c_O0", squid_entry, ["--target", "c", "--header", str(cold_dir / "sq_o0.h"), "--jobs", "8", "-O0"], "sq_o0.c"),
        ("squid_c_O2", squid_entry, ["--target", "c", "--header", str(cold_dir / "sq_o2.h"), "--jobs", "8", "-O2"], "sq_o2.c"),
    ]
    cold_res = {}
    for key, entry, args, fname in cold_specs:
        out_u = cold_dir / f"u_{fname}"
        out_p = cold_dir / f"p_{fname}"
        u_walls, u_cpus, p_walls, p_cpus = [], [], [], []
        for r in range(3):
            pair = [("u", GW_UNPROF, out_u), ("p", GW_PGO, out_p)] if r % 2 == 0 else [("p", GW_PGO, out_p), ("u", GW_UNPROF, out_u)]
            for tag, comp, out_p_i in pair:
                res = run_wait4([comp, entry, "--stdlib", head_stdlib, *args, "-o", out_p_i], cores=CORES_8)
                assert res["rc"] == 0, f"{key} {tag} failed: {res['stderr'][:400]}"
                if tag == "u":
                    u_walls.append(res["wall_s"])
                    u_cpus.append(res["cpu_s"])
                else:
                    p_walls.append(res["wall_s"])
                    p_cpus.append(res["cpu_s"])
        u_sha = sha256_file(out_u)
        p_sha = sha256_file(out_p)
        assert u_sha == p_sha, f"bit-exact mismatch between unprof and PGO on {key}"
        cold_res[key] = {
            "bytes": out_u.stat().st_size,
            "sha256": u_sha,
            "unprof_median_wall_s": round(statistics.median(u_walls), 3),
            "unprof_median_cpu_s": round(statistics.median(u_cpus), 3),
            "unprof_samples_wall_s": [round(v, 3) for v in u_walls],
            "pgo_median_wall_s": round(statistics.median(p_walls), 3),
            "pgo_median_cpu_s": round(statistics.median(p_cpus), 3),
            "pgo_samples_wall_s": [round(v, 3) for v in p_walls],
        }
        print(
            f"  {key:20s} unprof={cold_res[key]['unprof_median_wall_s']:.3f}s | "
            f"pgo*={cold_res[key]['pgo_median_wall_s']:.3f}s | {cold_res[key]['bytes']/1e6:.2f} MB",
            flush=True,
        )

    # =========================================================================
    # Suite 3C: Native binary builds (wtime-aot & split/monolithic Clang 23)
    # =========================================================================
    print("\n=== Suite 3C: Large-codebase native builds (wtime-aot & Clang 23, 3 rounds) ===", flush=True)
    native_res = {}

    # 3C-1: selfhost standalone wtime-aot (x64 -O0/-O2 & aarch64 -O0, --jobs 8)
    aot_dir = WORK / "aot"
    aot_dir.mkdir()
    for arch, opt in (("x64", "-O0"), ("x64", "-O2"), ("aarch64", "-O0")):
        wasm_key = "selfhost_wasm64_O0" if opt == "-O0" else "selfhost_wasm64_O2"
        wasm_file = cold_dir / ("u_sh_w64_o0.wasm" if opt == "-O0" else "u_sh_w64_o2.wasm")
        elf_out = aot_dir / f"selfhost_{arch}_{opt[1:]}"
        aot_walls, aot_cpus = [], []
        for _ in range(3):
            if elf_out.exists():
                elf_out.unlink()
            res = run_wait4([WTIME_AOT, wasm_file, "--backend", arch, "--jobs", "8", "-o", elf_out], cores=CORES_8)
            assert res["rc"] == 0, f"wtime-aot {arch} {opt} failed: {res['stderr'][:400]}"
            aot_walls.append(res["wall_s"])
            aot_cpus.append(res["cpu_s"])
        if arch == "x64":
            ver_out = subprocess.check_output([str(elf_out), "--version"], text=True).strip()
            assert "v2026.5-2" in ver_out, f"unexpected x64 --version: {ver_out}"
        aot_med = round(statistics.median(aot_walls), 3)
        unprof_tot = round(cold_res[wasm_key]["unprof_median_wall_s"] + aot_med, 3)
        pgo_tot = round(cold_res[wasm_key]["pgo_median_wall_s"] + aot_med, 3)
        k = f"selfhost_aot_{arch}_{opt[1:]}"
        native_res[k] = {
            "arch": arch,
            "opt": opt,
            "elf_bytes": elf_out.stat().st_size,
            "aot_median_wall_s": aot_med,
            "aot_median_cpu_s": round(statistics.median(aot_cpus), 3),
            "aot_samples_wall_s": [round(v, 3) for v in aot_walls],
            "end_to_end_unprof_s": unprof_tot,
            "end_to_end_pgo_s": pgo_tot,
        }
        print(
            f"  {k:24s} aot={aot_med:.3f}s | e2e unprof={unprof_tot:.3f}s pgo*={pgo_tot:.3f}s | "
            f"{elf_out.stat().st_size/1e6:.2f} MB ELF",
            flush=True,
        )

    # 3C-2: selfhost Clang 23 C build (8u split -O0 & -O2 with cached runtime.o, plus 1u monolithic -O0)
    cc_dir = WORK / "clang_stage"
    cc_dir.mkdir()
    rt_c = cc_dir / "goose_rt.c"
    assert run_wait4([GW_UNPROF, "--emit-runtime", rt_c], cores=CORES_8)["rc"] == 0
    rt_o0 = cc_dir / "goose_rt_o0.o"
    rt_o2 = cc_dir / "goose_rt_o2.o"
    assert run_wait4(["clang", *CFLAGS_BASE, "-O0", "-c", rt_c, "-o", rt_o0], cores=CORES_8)["rc"] == 0
    assert run_wait4(["clang", *CFLAGS_BASE, "-O2", "-c", rt_c, "-o", rt_o2], cores=CORES_8)["rc"] == 0

    sh_c0 = cold_dir / "u_sh_o0.c"
    sh_c2 = cold_dir / "u_sh_o2.c"
    sq_c0 = cold_dir / "u_sq_o0.c"
    sq_c2 = cold_dir / "u_sq_o2.c"

    clang_configs = [
        ("selfhost_clang_O0_8u", sh_c0, "-O0", 8, rt_o0, cc_dir / "sh_o0_8u"),
        ("selfhost_clang_O0_1u", sh_c0, "-O0", 1, None, cc_dir / "sh_o0_1u"),
        ("selfhost_clang_O2_8u", sh_c2, "-O2", 8, rt_o2, cc_dir / "sh_o2_8u"),
        ("squid_clang_O0_16u", sq_c0, "-O0", 16, None, None),
        ("squid_clang_O0_8u", sq_c0, "-O0", 8, None, None),
        ("squid_clang_O2_16u", sq_c2, "-O2", 16, None, None),
        ("squid_clang_O2_8u", sq_c2, "-O2", 8, None, None),
    ]
    for key, c_path, opt, units, rto, link_out in clang_configs:
        res = bench_clang_split(c_path, opt, units, cc_dir / key, runtime_o=rto, link_out=link_out, rounds=3)
        if link_out is not None:
            ver_out = subprocess.check_output([str(link_out), "--version"], text=True).strip()
            assert "v2026.5-2" in ver_out, f"bad version for {key}: {ver_out}"
            link_out.unlink(missing_ok=True)
        native_res[key] = res
        print(
            f"  {key:24s} compile={res['median_compile_wall_s']:6.3f}s  link={res['median_link_wall_s']:5.3f}s  "
            f"total={res['median_total_wall_s']:6.3f}s  cpu={res['median_cpu_s']:6.2f}s",
            flush=True,
        )

    # =========================================================================
    # Suite 3D: Paired --check comparison vs upstream Goose v2026.5
    # =========================================================================
    print("\n=== Suite 3D: Check comparison (wall & wait4 CPU time) vs upstream Goose v2026.5 ===", flush=True)
    checks = {
        "selfhost_goosew_unprof_j8": bench_runs([GW_UNPROF, sh_entry, "--stdlib", head_stdlib, "--jobs", "8", "--check"], 3, CORES_8),
        "selfhost_goosew_pgo_j8": bench_runs([GW_PGO, sh_entry, "--stdlib", head_stdlib, "--jobs", "8", "--check"], 3, CORES_8),
        "selfhost_goosew_unprof_j1": bench_runs([GW_UNPROF, sh_entry, "--stdlib", head_stdlib, "--jobs", "1", "--check"], 3, {7}),
        "selfhost_upstream_v2026_5": bench_runs([UP_GOOSE, "check", sh_entry, "--stdlib", UP_STDLIB], 2, {7}),
        "squid_goosew_unprof_j8": bench_runs([GW_UNPROF, squid_entry, "--stdlib", head_stdlib, "--header", WORK / "sq.h", "--jobs", "8", "--check"], 3, CORES_8),
        "squid_goosew_pgo_j8": bench_runs([GW_PGO, squid_entry, "--stdlib", head_stdlib, "--header", WORK / "sq.h", "--jobs", "8", "--check"], 3, CORES_8),
        "squid_goosew_unprof_j1": bench_runs([GW_UNPROF, squid_entry, "--stdlib", head_stdlib, "--header", WORK / "sq.h", "--jobs", "1", "--check"], 3, {7}),
        "squid_upstream_v2026_5": bench_runs([UP_GOOSE, "check", squid_entry, "--stdlib", UP_STDLIB], 2, {7}),
    }
    for k, v in checks.items():
        print(f"  {k:28s} wall={v['median_wall_s']:6.3f}s  cpu={v['median_cpu_s']:6.3f}s  rss={v['maxrss_mb']:6.1f}MB  rc={v['rc']}", flush=True)

    clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
    up_ver = subprocess.check_output([str(UP_GOOSE), "--version"], text=True).strip()
    gw_ver = subprocess.check_output([str(GW_UNPROF), "--version"], text=True).strip()
    load_end = [round(x, 2) for x in os.getloadavg()]

    payload = {
        "date": "2026-12-06",
        "host": platform.platform(),
        "loadavg_start": load_start,
        "loadavg_end": load_end,
        "workloads": {
            "selfhost_commit": head_rev,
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
            "wtime_aot_sha256": sha256_file(WTIME_AOT),
        },
        "suite3a_watch": watch_res,
        "suite3b_cold": cold_res,
        "suite3c_native": native_res,
        "suite3d_checks": checks,
    }
    out_json = OUT_DIR / "large_codebases.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"\nWrote {out_json} (load_end={load_end})")
    shutil.rmtree(WORK)


if __name__ == "__main__":
    main()
