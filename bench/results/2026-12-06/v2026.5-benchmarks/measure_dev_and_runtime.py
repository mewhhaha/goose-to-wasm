#!/usr/bin/env python3
"""Paired CPU-7 benchmarks: goosew v2026.5-2 vs upstream Goose v2026.5 (2026-12-06).

Suite 1: Everyday dev build turnaround on 8 Goose examples (-O2, 5 alternating rounds),
         covering Direct Wasm, zero-Clang wtime-aot x64 standalone ELF, goosew + Clang
         (-O0 and -O2 with pre-cached runtime object), and upstream Goose v2026.5 build -O2.
Suite 2: Production runtime speed on 6 kernels (sorting, life, sudoku, sieve, maze,
         mandelbrot 2048x2048x1000) across Upstream Goose v2026.5 -O2, goosew v2026.5-2
         Native Clang -O2, goosew v2026.5-2 wtime-aot x64, and Wasmtime (.cwasm).
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = Path(__file__).resolve().parent
WORK = ROOT / "build" / "bench-2026-12-06-dev-rt"
STDLIB = ROOT / "stdlib"
UP_DIR = ROOT / "build" / "upstream-v2026.5" / "goose-v2026.5-linux-x64"
UP_GOOSE = UP_DIR / "goose"
UP_STDLIB = UP_DIR / "stdlib"
GW_UNPROF = Path(os.environ.get("GOOSEW_UNPROF", str(ROOT / "build" / "tmp-v2026.5-2-unprof" / "goosew")))
GW_PGO = ROOT / "build" / "baselines" / "v2026.5-2" / "goosew"
WTIME_AOT = ROOT.parent / "wtime" / "tools" / "wtime-aot" / "target" / "release" / "wtime-aot"

PIN_CPU = 7
EXAMPLES = ["squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting"]
RT_EXAMPLES = ["sorting", "life", "sudoku", "sieve", "maze"]
CFLAGS_BASE = ["-std=gnu11", "-fno-strict-aliasing", "-ffp-contract=off"]

sys.path.insert(0, str(ROOT / "scripts"))
import run_wasmtime  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_pinned(
    cmd: list[str | Path],
    *,
    env: dict[str, str] | None = None,
    stdin_bytes: bytes | None = None,
) -> dict:
    cmd_s = [str(x) for x in cmd]
    full_env = os.environ.copy()
    if env:
        full_env.update(env)

    def preexec() -> None:
        os.sched_setaffinity(0, {PIN_CPU})

    t0 = time.perf_counter()
    p = subprocess.run(
        cmd_s,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=full_env,
        preexec_fn=preexec,
    )
    wall = time.perf_counter() - t0
    return {
        "rc": p.returncode,
        "wall_s": wall,
        "stdout": p.stdout.decode("utf-8", errors="replace"),
        "stderr": p.stderr.decode("utf-8", errors="replace"),
    }


def alternating(items: list[tuple[str, callable]], rounds: int = 5) -> dict:
    samples: dict[str, list[float]] = {name: [] for name, _ in items}
    for r in range(rounds):
        order = items if r % 2 == 0 else list(reversed(items))
        for name, fn in order:
            res = fn(r)
            assert res["rc"] == 0, f"{name} failed round {r}: {res.get('stderr', '')[:400]}"
            samples[name].append(res["wall_s"])
    out = {}
    for name, vals in samples.items():
        out[name] = {
            "median_wall_s": statistics.median(vals),
            "min_wall_s": min(vals),
            "max_wall_s": max(vals),
            "samples_s": [round(v, 6) for v in vals],
        }
    return out


def main() -> None:
    for p in (UP_GOOSE, GW_UNPROF, GW_PGO, WTIME_AOT):
        assert p.exists(), f"missing binary: {p}"

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)

    goose_home = WORK / "goose_home"
    goose_home.mkdir()
    up_env = {"GOOSE_HOME": str(goose_home), "GOOSE_CC": "clang"}

    # Pre-warm upstream Goose v2026.5 clang runtime cache and goosew cached runtime objects.
    warm = run_pinned(
        [UP_GOOSE, "build", ROOT / "examples/squares.goose", "--cc", "clang", "-O2",
         "--stdlib", UP_STDLIB, "-o", WORK / "warm_sq"],
        env=up_env,
    )
    assert warm["rc"] == 0, warm["stderr"]

    gw_rt_c = WORK / "goose_rt.c"
    gw_rt_o0 = WORK / "goose_rt_o0.o"
    gw_rt_o2 = WORK / "goose_rt_o2.o"
    assert run_pinned([GW_UNPROF, "--emit-runtime", gw_rt_c])["rc"] == 0
    assert run_pinned(["clang", *CFLAGS_BASE, "-O0", "-c", gw_rt_c, "-o", gw_rt_o0])["rc"] == 0
    assert run_pinned(["clang", *CFLAGS_BASE, "-O2", "-c", gw_rt_c, "-o", gw_rt_o2])["rc"] == 0

    load_start = [round(x, 2) for x in os.getloadavg()]

    # =========================================================================
    # Suite 1: Everyday dev build turnaround (8 examples, CPU 7, 5 rounds)
    # =========================================================================
    print(f"=== Suite 1: Everyday dev loop (8 examples, -O2, CPU 7, 5 alt rounds, load={load_start}) ===", flush=True)
    suite1 = {}
    for ex in EXAMPLES:
        src = ROOT / "examples" / f"{ex}.goose"
        exp = (ROOT / "examples/expected" / f"{ex}.out").read_text()
        up_bin = WORK / f"s1_{ex}_up"
        w_unprof = WORK / f"s1_{ex}_unprof.wasm"
        w_pgo = WORK / f"s1_{ex}_pgo.wasm"
        x64_bin = WORK / f"s1_{ex}.x64"
        gw_c0 = WORK / f"s1_{ex}_o0.c"
        gw_b0 = WORK / f"s1_{ex}_o0"
        gw_c2 = WORK / f"s1_{ex}_o2.c"
        gw_b2 = WORK / f"s1_{ex}_o2"

        def do_up_check(_r, s=src):
            return run_pinned([UP_GOOSE, "check", s, "--stdlib", UP_STDLIB], env=up_env)

        def do_up_build(_r, s=src, o=up_bin):
            if o.exists():
                o.unlink()
            return run_pinned(
                [UP_GOOSE, "build", s, "--cc", "clang", "-O2", "--stdlib", UP_STDLIB, "-o", o],
                env=up_env,
            )

        def do_gw_check(_r, s=src):
            return run_pinned([GW_UNPROF, s, "--stdlib", STDLIB, "--check"])

        def do_gw_unprof(_r, s=src, o=w_unprof):
            if o.exists():
                o.unlink()
            return run_pinned(
                [GW_UNPROF, s, "--stdlib", STDLIB, "--target", "wasm-direct", "-O2", "-o", o]
            )

        def do_gw_pgo(_r, s=src, o=w_pgo):
            if o.exists():
                o.unlink()
            return run_pinned(
                [GW_PGO, s, "--stdlib", STDLIB, "--target", "wasm-direct", "-O2", "-o", o]
            )

        def do_aot_build(_r, s=src, w=w_unprof, o=x64_bin):
            if o.exists():
                o.unlink()
            r1 = run_pinned([GW_UNPROF, s, "--stdlib", STDLIB, "--target", "wasm-direct", "-O2", "-o", w])
            if r1["rc"] != 0:
                return r1
            r2 = run_pinned([WTIME_AOT, w, "--backend", "x64", "-o", o])
            if r2["rc"] != 0:
                return r2
            return {"rc": 0, "wall_s": r1["wall_s"] + r2["wall_s"], "stderr": ""}

        def do_gw_clang_o0(_r, s=src, c=gw_c0, o=gw_b0):
            if o.exists():
                o.unlink()
            r1 = run_pinned([GW_UNPROF, s, "--stdlib", STDLIB, "--target", "c", "-O0", "-o", c])
            if r1["rc"] != 0:
                return r1
            r2 = run_pinned(["clang", *CFLAGS_BASE, "-O0", "-DG_UNITS=1", "-DG_UNIT=0", c, gw_rt_o0, "-lm", "-ldl", "-pthread", "-o", o])
            if r2["rc"] != 0:
                return r2
            return {"rc": 0, "wall_s": r1["wall_s"] + r2["wall_s"], "stderr": ""}

        def do_gw_clang_o2(_r, s=src, c=gw_c2, o=gw_b2):
            if o.exists():
                o.unlink()
            r1 = run_pinned([GW_UNPROF, s, "--stdlib", STDLIB, "--target", "c", "-O2", "-o", c])
            if r1["rc"] != 0:
                return r1
            r2 = run_pinned(["clang", *CFLAGS_BASE, "-O2", "-DG_UNITS=1", "-DG_UNIT=0", c, gw_rt_o2, "-lm", "-ldl", "-pthread", "-o", o])
            if r2["rc"] != 0:
                return r2
            return {"rc": 0, "wall_s": r1["wall_s"] + r2["wall_s"], "stderr": ""}

        res = alternating([
            ("upstream_v2026_5_check", do_up_check),
            ("upstream_v2026_5_build_o2", do_up_build),
            ("goosew_unprof_check", do_gw_check),
            ("goosew_unprof_wasm_o2", do_gw_unprof),
            ("goosew_pgo_wasm_o2", do_gw_pgo),
            ("goosew_unprof_aot_x64_o2", do_aot_build),
            ("goosew_unprof_clang_o0_cached", do_gw_clang_o0),
            ("goosew_unprof_clang_o2_cached", do_gw_clang_o2),
        ], rounds=5)

        assert w_unprof.read_bytes() == w_pgo.read_bytes(), f"Wasm mismatch on {ex}"
        for b in (up_bin, x64_bin, gw_b0, gw_b2):
            chk = run_pinned([b])
            assert chk["rc"] == 0 and chk["stdout"] == exp, f"stdout mismatch on {b}"

        suite1[ex] = res
        up_ms = res["upstream_v2026_5_build_o2"]["median_wall_s"] * 1000.0
        gu_ms = res["goosew_unprof_wasm_o2"]["median_wall_s"] * 1000.0
        aot_ms = res["goosew_unprof_aot_x64_o2"]["median_wall_s"] * 1000.0
        c0_ms = res["goosew_unprof_clang_o0_cached"]["median_wall_s"] * 1000.0
        c2_ms = res["goosew_unprof_clang_o2_cached"]["median_wall_s"] * 1000.0
        print(
            f"  {ex:10s} up-O2={up_ms:5.1f}ms | wasm={gu_ms:4.2f}ms ({up_ms/gu_ms:4.1f}x) | "
            f"aot-x64={aot_ms:5.2f}ms ({up_ms/aot_ms:4.1f}x) | gw+cc-O0={c0_ms:5.1f}ms | gw+cc-O2={c2_ms:5.1f}ms",
            flush=True,
        )

    # =========================================================================
    # Suite 2: Production runtime speed (6 kernels, CPU 7, 5 rounds)
    # =========================================================================
    print("\n=== Suite 2: Production runtime speed (6 kernels, -O2, CPU 7, 5 alt rounds) ===", flush=True)
    suite2 = {}
    suite2_meta = {}
    for ex in RT_EXAMPLES:
        src = ROOT / "examples" / f"{ex}.goose"
        exp = (ROOT / "examples/expected" / f"{ex}.out").read_text()
        up_bin = WORK / f"rt_{ex}_up"
        gw_nat = WORK / f"rt_{ex}_gw_nat"
        gw_wasm = WORK / f"rt_{ex}_gw.wasm"
        gw_x64 = WORK / f"rt_{ex}_gw.x64"

        assert run_pinned(
            [UP_GOOSE, "build", src, "--cc", "clang", "-O2", "--stdlib", UP_STDLIB, "-o", up_bin],
            env=up_env,
        )["rc"] == 0
        assert run_pinned(
            [GW_UNPROF, src, "--stdlib", STDLIB, "--target", "c", "-O2", "-o", WORK / f"rt_{ex}_gw.c"]
        )["rc"] == 0
        assert run_pinned(
            ["clang", *CFLAGS_BASE, "-O2", WORK / f"rt_{ex}_gw.c", "-lm", "-pthread", "-o", gw_nat]
        )["rc"] == 0
        assert run_pinned(
            [GW_UNPROF, src, "--stdlib", STDLIB, "--target", "wasm-direct", "-O2", "-o", gw_wasm]
        )["rc"] == 0
        assert run_pinned([WTIME_AOT, gw_wasm, "--backend", "x64", "-o", gw_x64])["rc"] == 0

        w_bytes = gw_wasm.read_bytes()
        prep = run_wasmtime.prepare_module(w_bytes, WORK / f"rt_{ex}.cwasm")
        suite2_meta[ex] = {
            "wasm_bytes": len(w_bytes),
            "x64_bytes": gw_x64.stat().st_size,
        }

        def run_bin(_r, b, expected=exp):
            r = run_pinned([b])
            assert r["rc"] == 0 and r["stdout"] == expected, f"output mismatch for {b}"
            return r

        def run_wt(_r, wb=w_bytes, pr=prep, expected=exp):
            os.sched_setaffinity(0, {PIN_CPU})
            t0 = time.perf_counter()
            r = run_wasmtime.run_module(wb, b"", prepared=pr)
            wall = time.perf_counter() - t0
            assert r["exit_code"] == 0 and r["stdout"].decode("utf-8") == expected
            return {"rc": 0, "wall_s": wall}

        rt = alternating([
            ("upstream_v2026_5_native_o2", lambda r, b=up_bin: run_bin(r, b)),
            ("goosew_native_o2", lambda r, b=gw_nat: run_bin(r, b)),
            ("goosew_wtime_aot_x64", lambda r, b=gw_x64: run_bin(r, b)),
            ("goosew_wasmtime_cwasm", run_wt),
        ], rounds=5)
        suite2[ex] = rt
        print(
            f"  {ex:10s} up-O2={rt['upstream_v2026_5_native_o2']['median_wall_s']*1000:6.2f}ms | "
            f"gw-O2={rt['goosew_native_o2']['median_wall_s']*1000:6.2f}ms | "
            f"wtime-x64={rt['goosew_wtime_aot_x64']['median_wall_s']*1000:6.2f}ms | "
            f"wasmtime={rt['goosew_wasmtime_cwasm']['median_wall_s']*1000:6.2f}ms",
            flush=True,
        )

    # Mandelbrot 2048x2048x1000 (strict IEEE-754 checksum 1038538536)
    mb_src = ROOT / "bench/langbench/mandelbrot.goose"
    mb_host = ROOT / "bench/host_input.c"
    mb_in = b"2048 1000 1\n"
    mb_up_c = WORK / "mb_up.c"
    mb_up = WORK / "mb_up"
    mb_gw_c = WORK / "mb_gw.c"
    mb_gw_nat = WORK / "mb_gw_nat"
    mb_gw_wasm = WORK / "mb_gw.wasm"
    mb_gw_x64 = WORK / "mb_gw.x64"

    assert run_pinned(
        [UP_GOOSE, "-o", mb_up_c, "-O2", "--standalone", "--stdlib", UP_STDLIB, mb_src],
        env=up_env,
    )["rc"] == 0
    assert run_pinned(["clang", "-O2", mb_up_c, mb_host, "-lm", "-lpthread", "-o", mb_up])["rc"] == 0
    assert run_pinned([GW_UNPROF, "--target", "c", "-O2", "--stdlib", STDLIB, "-o", mb_gw_c, mb_src])["rc"] == 0
    assert run_pinned(["clang", *CFLAGS_BASE, "-O2", mb_gw_c, mb_host, "-lm", "-lpthread", "-o", mb_gw_nat])["rc"] == 0
    assert run_pinned([GW_UNPROF, "--target", "wasm-direct", "-O2", "--stdlib", STDLIB, "-o", mb_gw_wasm, mb_src])["rc"] == 0
    mb_aot_build = alternating([
        ("aot_x64_build", lambda _r: run_pinned([WTIME_AOT, mb_gw_wasm, "--backend", "x64", "-o", mb_gw_x64]))
    ], rounds=3)
    mb_bytes = mb_gw_wasm.read_bytes()
    mb_prep = run_wasmtime.prepare_module(mb_bytes, WORK / "mb.cwasm")
    suite2_meta["mandelbrot"] = {
        "wasm_bytes": len(mb_bytes),
        "x64_bytes": mb_gw_x64.stat().st_size,
        "aot_x64_build_ms": round(mb_aot_build["aot_x64_build"]["median_wall_s"] * 1000.0, 2),
    }

    def parse_mb(out: str) -> float:
        lines = out.strip().splitlines()
        assert lines[0].strip() == "1038538536", f"bad mandelbrot checksum: {lines}"
        return int(lines[1].strip()) / 1e9

    def run_mb_bin(_r, b):
        r = run_pinned([b], stdin_bytes=mb_in)
        assert r["rc"] == 0, r["stderr"]
        r["wall_s"] = parse_mb(r["stdout"])
        return r

    def run_mb_wt(_r):
        os.sched_setaffinity(0, {PIN_CPU})
        r = run_wasmtime.run_module(mb_bytes, mb_in, prepared=mb_prep)
        assert r["exit_code"] == 0
        return {"rc": 0, "wall_s": parse_mb(r["stdout"].decode("utf-8"))}

    mb_rt = alternating([
        ("upstream_v2026_5_native_o2", lambda r: run_mb_bin(r, mb_up)),
        ("goosew_native_o2", lambda r: run_mb_bin(r, mb_gw_nat)),
        ("goosew_wtime_aot_x64", lambda r: run_mb_bin(r, mb_gw_x64)),
        ("goosew_wasmtime_cwasm", run_mb_wt),
    ], rounds=5)
    suite2["mandelbrot"] = mb_rt
    print(
        f"  {'mandelbrot':10s} up-O2={mb_rt['upstream_v2026_5_native_o2']['median_wall_s']:.3f}s | "
        f"gw-O2={mb_rt['goosew_native_o2']['median_wall_s']:.3f}s | "
        f"wtime-x64={mb_rt['goosew_wtime_aot_x64']['median_wall_s']:.3f}s | "
        f"wasmtime={mb_rt['goosew_wasmtime_cwasm']['median_wall_s']:.3f}s",
        flush=True,
    )

    # Summary medians for overview chart
    up_meds = [suite1[e]["upstream_v2026_5_build_o2"]["median_wall_s"] * 1000.0 for e in EXAMPLES]
    gu_meds = [suite1[e]["goosew_unprof_wasm_o2"]["median_wall_s"] * 1000.0 for e in EXAMPLES]
    gp_meds = [suite1[e]["goosew_pgo_wasm_o2"]["median_wall_s"] * 1000.0 for e in EXAMPLES]
    aot_meds = [suite1[e]["goosew_unprof_aot_x64_o2"]["median_wall_s"] * 1000.0 for e in EXAMPLES]
    c0_meds = [suite1[e]["goosew_unprof_clang_o0_cached"]["median_wall_s"] * 1000.0 for e in EXAMPLES]
    c2_meds = [suite1[e]["goosew_unprof_clang_o2_cached"]["median_wall_s"] * 1000.0 for e in EXAMPLES]

    clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
    up_ver = subprocess.check_output([str(UP_GOOSE), "--version"], text=True).strip()
    gw_ver = subprocess.check_output([str(GW_UNPROF), "--version"], text=True).strip()
    load_end = [round(x, 2) for x in os.getloadavg()]

    payload = {
        "date": "2026-12-06",
        "host": platform.platform(),
        "pin_cpu": PIN_CPU,
        "rounds": 5,
        "loadavg_start": load_start,
        "loadavg_end": load_end,
        "versions": {
            "upstream_goose": up_ver,
            "upstream_goose_sha256": sha256_file(UP_GOOSE),
            "goosew": gw_ver,
            "goosew_unprof_sha256": sha256_file(GW_UNPROF),
            "goosew_pgo_sha256": sha256_file(GW_PGO),
            "clang": clang_ver,
            "wasmtime_py": importlib.metadata.version("wasmtime"),
            "wtime_aot_sha256": sha256_file(WTIME_AOT),
        },
        "overview_medians_ms": {
            "upstream_v2026_5_build_o2": round(statistics.median(up_meds), 3),
            "goosew_unprof_wasm_o2": round(statistics.median(gu_meds), 3),
            "goosew_pgo_wasm_o2": round(statistics.median(gp_meds), 3),
            "goosew_unprof_aot_x64_o2": round(statistics.median(aot_meds), 3),
            "goosew_unprof_clang_o0_cached": round(statistics.median(c0_meds), 3),
            "goosew_unprof_clang_o2_cached": round(statistics.median(c2_meds), 3),
            "speedup_wasm_unprof": round(statistics.median(up_meds) / statistics.median(gu_meds), 2),
            "speedup_wasm_pgo": round(statistics.median(up_meds) / statistics.median(gp_meds), 2),
            "speedup_aot_x64_unprof": round(statistics.median(up_meds) / statistics.median(aot_meds), 2),
        },
        "suite1_examples_build": suite1,
        "suite2_runtime": suite2,
        "suite2_meta": suite2_meta,
    }
    out_json = OUT_DIR / "dev_and_runtime.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n")
    ov = payload["overview_medians_ms"]
    print(
        f"\nOverview medians: upstream={ov['upstream_v2026_5_build_o2']:.2f}ms | "
        f"wtime-aot-x64={ov['goosew_unprof_aot_x64_o2']:.2f}ms ({ov['speedup_aot_x64_unprof']:.1f}x) | "
        f"direct-wasm={ov['goosew_unprof_wasm_o2']:.2f}ms ({ov['speedup_wasm_unprof']:.1f}x) | "
        f"gw+clang-O0={ov['goosew_unprof_clang_o0_cached']:.2f}ms | gw+clang-O2={ov['goosew_unprof_clang_o2_cached']:.2f}ms"
    )
    print(f"Wrote {out_json} (load_end={load_end})")
    shutil.rmtree(WORK)


if __name__ == "__main__":
    main()
