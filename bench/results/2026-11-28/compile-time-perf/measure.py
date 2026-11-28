#!/usr/bin/env python3
"""Paired alternating compile-time benchmark (2026-11-28 compile-time-perf batch).

Compares matched single-unit unprofiled Clang 23 -O2 builds:
  - Baseline: v2026.4-7/8 unprofiled (`snapshot76/boot-from-75/goosew`)
  - Candidate: compile-time-perf (`build/qualify-compile-perf-v2/bootstrap/bin/goosew`)

Suites (alternating rounds, reversed on odd rounds; bit-exact SHA-256 verified):
  1. Blot2 (79.0k LOC, 172 files, 7,961 fns, 84 imports):
     - Bit-identity across BASE == CAND (--jobs 1 == --jobs 8) for -O0 and -O2
     - Cold -O0 Wasm64 (--jobs 8, 5 alt rounds) with per-phase stats
     - Edited compile.goose & check/check.goose (5 unique body edits, 5 alt rounds):
       -O0 Wasm64 emit (--jobs 8, .life hit), --check (--jobs 8 & CPU-7 --jobs 1, .life hit)
     - End-to-end edited compile.goose & check/check.goose -> goose-wtime-aot --inc-cache
       (O2 x64) vs goose-wasmtime Winch (--fast-jit) on fibonacci.blot & matrix_multiply.blot
  2. selfhost/ (57.5k LOC, 39 files, 5 alt rounds):
     - Bit-identity BASE == CAND (--jobs 1 == --jobs 8) for -O0 and -O2
     - Cold -O0 (--jobs 8 & CPU-7 --jobs 1), cold -O2 (--jobs 8)
     - Warm whole-build --cache-dir hit (--jobs 8 & CPU-7 --jobs 1)
     - Edited driver.goose .life hit (--check & -O0, --jobs 8)
  3. Everyday examples (8 programs, CPU 7, 5 alt rounds):
     - -O2 Direct Wasm & --check confirming no single-core regression
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

OUT_DIR = Path(__file__).resolve().parent
ROOT = OUT_DIR.parents[3]
MAIN_REPO = Path("/home/mewhhaha/src/goose-to-wasm")

BASE_UNPROF = MAIN_REPO / "build/snapshot76/boot-from-75/goosew"
CAND_UNPROF = ROOT / "build/qualify-compile-perf-v2/bootstrap/bin/goosew"
STDLIB = ROOT / "stdlib"
BLOT2_SRC_RO = MAIN_REPO / "build/blot2-head-probe"
GOOSE_WTIME_AOT = ROOT / "host/wtime-aot/target/release/goose-wtime-aot"
GOOSE_WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
PIN_CPU = 7


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd, *, cwd=ROOT, timeout_s=180, pin_single=False):
    def _pin():
        if pin_single:
            os.sched_setaffinity(0, {PIN_CPU})

    t0 = time.perf_counter()
    p = subprocess.run(
        list(map(str, cmd)),
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout_s,
        preexec_fn=_pin if pin_single else None,
    )
    wall = time.perf_counter() - t0
    return {
        "rc": p.returncode,
        "wall_s": wall,
        "stdout": p.stdout.decode("utf-8", "replace"),
        "stderr": p.stderr.decode("utf-8", "replace"),
    }


def summarize_runs(runs: list[dict]) -> dict:
    walls = [r["wall_s"] for r in runs]
    row = {
        "median_wall_s": round(statistics.median(walls), 6),
        "min_wall_s": round(min(walls), 6),
        "max_wall_s": round(max(walls), 6),
        "walls_s": [round(w, 6) for w in walls],
    }
    if runs and "phases" in runs[0]:
        keys = runs[0]["phases"].keys()
        row["median_phases_ms"] = {
            k: round(statistics.median(r["phases"][k] for r in runs), 2)
            for k in keys
        }
    if runs and "extra" in runs[0]:
        row["extras"] = [r["extra"] for r in runs]
    return row


def alternating(items, rounds=5):
    results = {name: [] for name, _ in items}
    for r in range(rounds):
        order = items if r % 2 == 0 else list(reversed(items))
        for name, fn in order:
            results[name].append(fn(r))
    return {name: summarize_runs(runs) for name, runs in results.items()}


def parse_phases(stats_path: Path) -> dict:
    st = json.loads(stats_path.read_text())
    chk = st.get("typecheck_ns", 0)
    life = st.get("lifetime_ns", 0)
    return {
        "parse_ms": st.get("parse_ns", 0) / 1e6,
        "pure_check_ms": max(0, chk - life) / 1e6,
        "lifetime_ms": life / 1e6,
        "optimize_ms": st.get("optimize_ns", 0) / 1e6,
        "backend_ms": st.get("backend_ns", 0) / 1e6,
        "life_cache_hit": 1.0 if st.get("life_cache_hit") else 0.0,
        "cache_complete": 1.0 if st.get("cache_complete") else 0.0,
    }


def main() -> None:
    for p in (BASE_UNPROF, CAND_UNPROF, BLOT2_SRC_RO, GOOSE_WTIME_AOT, GOOSE_WASMTIME):
        assert p.exists(), f"missing path: {p}"

    work = Path(tempfile.mkdtemp(prefix="goose-compile-perf-"))
    try:
        clang_ver = subprocess.check_output(["clang", "--version"], text=True).splitlines()[0]
        load_start = os.getloadavg()
        report = {
            "date": "2026-11-28",
            "host": {
                "platform": platform.platform(),
                "machine": platform.machine(),
                "clang": clang_ver,
                "loadavg_start": [round(x, 2) for x in load_start],
            },
            "compilers": {
                "baseline_unprof": {"path": str(BASE_UNPROF), "sha256": sha256_file(BASE_UNPROF)},
                "candidate_unprof": {"path": str(CAND_UNPROF), "sha256": sha256_file(CAND_UNPROF)},
            },
            "bit_identity": {},
        }

        blot_copy = work / "blot2"
        shutil.copytree(BLOT2_SRC_RO, blot_copy)
        blot_main = blot_copy / "compiler-goose/src/main.goose"
        blot_std = blot_copy / "compiler-goose/stdlib"
        if not blot_std.is_dir():
            blot_std = STDLIB
        compile_goose = blot_copy / "compiler-goose/src/compile.goose"
        check_goose = blot_copy / "compiler-goose/src/check/check.goose"
        orig_compile = compile_goose.read_text()
        orig_check = check_goose.read_text()

        blot_base_flags = [
            "--stdlib", blot_std, "--target", "wasm-direct",
            "--wasm-memory64", "--wasm-max-pages", "65536",
            "--library", "--reachable-program", "--expansion-node-limit", "1000000",
        ]
        sh_base_flags = [
            "--stdlib", STDLIB, "--target", "wasm-direct",
            "--wasm-memory64", "--wasm-max-pages", "262144",
        ]

        # 0. Bit-identity checks across BASE == CAND (--jobs 1 == --jobs 8)
        print("=== Bit-identity verification ===", flush=True)
        for name, src, flags, opt in [
            ("blot2_O0", blot_main, blot_base_flags, "-O0"),
            ("blot2_O2", blot_main, blot_base_flags, "-O2"),
            ("selfhost_O0", ROOT / "selfhost/main.goose", sh_base_flags, "-O0"),
            ("selfhost_O2", ROOT / "selfhost/main.goose", sh_base_flags, "-O2"),
        ]:
            shas = {}
            sizes = {}
            for tag, comp, j in [("base_j8", BASE_UNPROF, "8"), ("cand_j1", CAND_UNPROF, "1"), ("cand_j8", CAND_UNPROF, "8")]:
                outp = work / f"id-{name}-{tag}.wasm"
                res = run_cmd([comp, src, *flags, opt, "--jobs", j, "-o", outp])
                assert res["rc"] == 0, f"{name}/{tag}: {res['stderr']}"
                shas[tag] = sha256_file(outp)
                sizes[tag] = outp.stat().st_size
            assert shas["base_j8"] == shas["cand_j1"] == shas["cand_j8"], f"MISMATCH {name}: {shas}"
            report["bit_identity"][name] = {"sha256": shas["cand_j8"], "bytes": sizes["cand_j8"], "exact": True}
            print(f"  BIT-EXACT {name:12s}: {shas['cand_j8'][:16]} ({sizes['cand_j8']} B)", flush=True)

        # =====================================================================
        # Suite 1: Blot2 (79.0k LOC)
        # =====================================================================
        print("\n=== Suite 1: Blot2 (79.0k LOC, 5 alternating rounds) ===", flush=True)

        def blot_run(comp: Path, *, opt="-O0", jobs=8, check=False, cache_dir=None, outp=None, pin=False):
            stp = work / f"st-{time.monotonic_ns()}.json"
            cmd = [comp, blot_main, *blot_base_flags, "--jobs", str(jobs), opt, "--wasm-stats", stp]
            if check:
                cmd.append("--check")
            else:
                cmd.extend(["-o", outp])
            if cache_dir is not None:
                cmd.extend(["--cache-dir", cache_dir])
            res = run_cmd(cmd, pin_single=pin)
            assert res["rc"] == 0, res["stderr"]
            res["phases"] = parse_phases(stp)
            stp.unlink(missing_ok=True)
            return res

        blot_cold = alternating([
            ("base_cold_o0_8c", lambda r: blot_run(BASE_UNPROF, outp=work / f"bc-b-{r}.wasm")),
            ("cand_cold_o0_8c", lambda r: blot_run(CAND_UNPROF, outp=work / f"bc-c-{r}.wasm")),
        ], rounds=5)
        b_c = blot_cold["base_cold_o0_8c"]["median_wall_s"] * 1000
        c_c = blot_cold["cand_cold_o0_8c"]["median_wall_s"] * 1000
        print(f"  Blot2 cold -O0 (8c): base={b_c:.1f}ms -> cand={c_c:.1f}ms ({(c_c-b_c)/b_c*100:+.1f}%)", flush=True)

        # Prime clean caches for BASE and CAND
        cache_base = work / "blot-cache-base"
        cache_cand = work / "blot-cache-cand"
        cache_base.mkdir()
        cache_cand.mkdir()
        blot_clean_wasm = work / "blot-clean.wasm"
        blot_run(BASE_UNPROF, cache_dir=cache_base, outp=work / "blot-clean-b.wasm")
        blot_run(CAND_UNPROF, cache_dir=cache_cand, outp=blot_clean_wasm)
        assert sha256_file(work / "blot-clean-b.wasm") == sha256_file(blot_clean_wasm)

        # Reference SHAs & primed wtime-aot incremental cache on clean Blot2
        fib_file = blot_copy / "benchmarks/idiomatic/fibonacci.blot"
        mat_file = blot_copy / "benchmarks/idiomatic/matrix_multiply.blot"
        std_root = blot_copy / "std"
        prelude = blot_copy / "std/prelude.blot"

        def run_blot_host(cmd_prefix, outp: Path, blot_file: Path, timing_json: Path | None = None, ref_sha: str | None = None):
            outp.unlink(missing_ok=True)
            cmd = [*cmd_prefix]
            if timing_json is not None:
                cmd.extend(["--timing-json", timing_json])
            cmd.extend(["--entry", "blot_goose_main", "--", "build-project", blot_file, outp, "--std-root", std_root, "--prelude", prelude])
            res = run_cmd(cmd, pin_single=False)
            assert res["rc"] == 0, f"host fail: {res['stderr']}"
            sha = sha256_file(outp)
            if ref_sha is not None:
                assert sha == ref_sha, f"output sha mismatch: {sha} != {ref_sha}"
            extra = {"sha256": sha}
            if timing_json is not None and timing_json.is_file():
                tj = json.loads(timing_json.read_text())
                extra["compile_ms"] = round(tj.get("compile_ns", 0) / 1e6, 2)
                extra["run_ms"] = round(tj.get("run_ns", 0) / 1e6, 2)
            res["extra"] = extra
            return res

        fib_sha = run_blot_host([GOOSE_WASMTIME, "--fast-jit", blot_clean_wasm], work / "fib-ref.wasm", fib_file)["extra"]["sha256"]
        mat_sha = run_blot_host([GOOSE_WASMTIME, "--fast-jit", blot_clean_wasm], work / "mat-ref.wasm", mat_file)["extra"]["sha256"]
        inc_clean_dir = work / "wta-inc-clean"
        run_blot_host([GOOSE_WTIME_AOT, "--inc-cache", inc_clean_dir, blot_clean_wasm], work / "prime-inc.wasm", fib_file, ref_sha=fib_sha)

        blot_edits = {}
        for edit_name, target_file, orig_text, make_edit in [
            (
                "compile_goose",
                compile_goose,
                orig_compile,
                lambda rev: orig_compile.replace(
                    "let built = blot_direct::compileWithStaged(",
                    f"var _bench_rev: i64 = {rev}; _bench_rev += 1;\n    let built = blot_direct::compileWithStaged(",
                    1,
                ),
            ),
            (
                "check_goose",
                check_goose,
                orig_check,
                lambda rev: orig_check.replace(
                    "fn checkedAstList(tree:const blot_parse_ast::Tree&,range:blot_parse_ast::List)->blot_parse_ast::List {let count=tree.list(range).len;return range;}",
                    f"fn checkedAstList(tree:const blot_parse_ast::Tree&,range:blot_parse_ast::List)->blot_parse_ast::List {{var _bench_rev:i64={rev};_bench_rev+=1;let count=tree.list(range).len;return range;}}",
                    1,
                ),
            ),
        ]:
            buckets = {k: [] for k in (
                "base_o0_8c", "cand_o0_8c",
                "base_check_8c", "cand_check_8c",
                "base_check_1c", "cand_check_1c",
            )}
            edited_wasms = []
            for r in range(5):
                new_src = make_edit(r + 1)
                assert new_src != orig_text
                target_file.write_text(new_src)

                pair = [("base", BASE_UNPROF, cache_base), ("cand", CAND_UNPROF, cache_cand)]
                if r % 2 == 1:
                    pair.reverse()
                wb = work / f"be-{edit_name}-base-{r}.wasm"
                wc = work / f"be-{edit_name}-cand-{r}.wasm"
                for tag, comp, cdir in pair:
                    outp = wb if tag == "base" else wc
                    res_o0 = blot_run(comp, jobs=8, cache_dir=cdir, outp=outp)
                    assert res_o0["phases"]["life_cache_hit"] == 1.0, f"expected .life hit for {edit_name}/{tag}"
                    buckets[f"{tag}_o0_8c"].append(res_o0)
                    res_c8 = blot_run(comp, jobs=8, check=True, cache_dir=cdir)
                    assert res_c8["phases"]["life_cache_hit"] == 1.0
                    buckets[f"{tag}_check_8c"].append(res_c8)
                    res_c1 = blot_run(comp, jobs=1, check=True, cache_dir=cdir, pin=True)
                    assert res_c1["phases"]["life_cache_hit"] == 1.0
                    buckets[f"{tag}_check_1c"].append(res_c1)
                assert sha256_file(wb) == sha256_file(wc), f"edited .wasm mismatch on {edit_name} r{r}"
                edited_wasms.append(wc)

            target_file.write_text(orig_text)

            hosted = {}
            for bname, bfile, bsha in [("fibonacci", fib_file, fib_sha), ("matrix_multiply", mat_file, mat_sha)]:
                def run_inc(r, bf=bfile, bs=bsha):
                    rd = work / f"inc-{edit_name}-{bname}-{r}"
                    if rd.exists():
                        shutil.rmtree(rd)
                    shutil.copytree(inc_clean_dir, rd)
                    tj = work / f"tj-{edit_name}-{bname}-{r}.json"
                    res = run_blot_host([GOOSE_WTIME_AOT, "--inc-cache", rd, edited_wasms[r]], work / f"ho-inc-{r}.wasm", bf, timing_json=tj, ref_sha=bs)
                    res["extra"]["delta_bytes"] = sum(d.stat().st_size for d in (rd / "x64-inc").glob("*.delta"))
                    return res

                hosted[bname] = alternating([
                    ("wtime_aot_o2_inc_cache_8c", run_inc),
                    ("winch_o0_cold_8c", lambda r, bf=bfile, bs=bsha: run_blot_host([GOOSE_WASMTIME, "--fast-jit", edited_wasms[r]], work / f"ho-winch-{r}.wasm", bf, ref_sha=bs)),
                ], rounds=5)

            emit_sum = {k: summarize_runs(v) for k, v in buckets.items()}
            blot_edits[edit_name] = {"emit": emit_sum, "hosted_8c": hosted}
            bo = emit_sum["base_o0_8c"]["median_wall_s"] * 1000
            co = emit_sum["cand_o0_8c"]["median_wall_s"] * 1000
            bc8 = emit_sum["base_check_8c"]["median_wall_s"] * 1000
            cc8 = emit_sum["cand_check_8c"]["median_wall_s"] * 1000
            bc1 = emit_sum["base_check_1c"]["median_wall_s"] * 1000
            cc1 = emit_sum["cand_check_1c"]["median_wall_s"] * 1000
            finc = hosted["fibonacci"]["wtime_aot_o2_inc_cache_8c"]["median_wall_s"] * 1000
            print(
                f"  Edit {edit_name:13s}: -O0 8c {bo:.1f}->{co:.1f}ms ({(co-bo)/bo*100:+.1f}%) | "
                f"--check 8c {bc8:.1f}->{cc8:.1f}ms ({(cc8-bc8)/bc8*100:+.1f}%) | "
                f"--check 1c {bc1:.1f}->{cc1:.1f}ms ({(cc1-bc1)/bc1*100:+.1f}%) | "
                f"e2e fib+inc={bo+finc:.0f}->{co+finc:.0f}ms",
                flush=True,
            )

        report["suite1_blot2"] = {
            "reference_shas": {"fibonacci": fib_sha, "matrix_multiply": mat_sha},
            "cold_o0_8c": blot_cold,
            "edits": blot_edits,
        }

        # =====================================================================
        # Suite 2: selfhost/ (57.5k LOC, 39 files)
        # =====================================================================
        print("\n=== Suite 2: selfhost/ (57.5k LOC, 5 alternating rounds) ===", flush=True)
        sh_copy = work / "selfhost"
        shutil.copytree(ROOT / "selfhost", sh_copy, ignore=shutil.ignore_patterns("results"))
        shutil.copytree(ROOT / "native", work / "native")
        sh_main = sh_copy / "main.goose"
        sh_driver = sh_copy / "driver.goose"
        orig_driver = sh_driver.read_text()

        def sh_run(comp: Path, *, opt="-O0", jobs=8, check=False, cache_dir=None, outp=None, pin=False):
            stp = work / f"shst-{time.monotonic_ns()}.json"
            cmd = [comp, sh_main, *sh_base_flags, "--jobs", str(jobs), opt, "--wasm-stats", stp]
            if check:
                cmd.append("--check")
            else:
                cmd.extend(["-o", outp])
            if cache_dir is not None:
                cmd.extend(["--cache-dir", cache_dir])
            res = run_cmd(cmd, pin_single=pin)
            assert res["rc"] == 0, res["stderr"]
            res["phases"] = parse_phases(stp)
            stp.unlink(missing_ok=True)
            return res

        sh_cold = alternating([
            ("base_o0_8c", lambda r: sh_run(BASE_UNPROF, opt="-O0", jobs=8, outp=work / f"sh-b0-{r}.wasm")),
            ("cand_o0_8c", lambda r: sh_run(CAND_UNPROF, opt="-O0", jobs=8, outp=work / f"sh-c0-{r}.wasm")),
            ("base_o2_8c", lambda r: sh_run(BASE_UNPROF, opt="-O2", jobs=8, outp=work / f"sh-b2-{r}.wasm")),
            ("cand_o2_8c", lambda r: sh_run(CAND_UNPROF, opt="-O2", jobs=8, outp=work / f"sh-c2-{r}.wasm")),
            ("base_o0_1c", lambda r: sh_run(BASE_UNPROF, opt="-O0", jobs=1, outp=work / f"sh-b1-{r}.wasm", pin=True)),
            ("cand_o0_1c", lambda r: sh_run(CAND_UNPROF, opt="-O0", jobs=1, outp=work / f"sh-c1-{r}.wasm", pin=True)),
        ], rounds=5)

        # Warm whole-build cache hit (exercises cache_compiler_identity + manifest digest!)
        sh_cb = work / "sh-cache-base"
        sh_cc = work / "sh-cache-cand"
        sh_cb.mkdir()
        sh_cc.mkdir()
        sh_run(BASE_UNPROF, opt="-O0", jobs=8, cache_dir=sh_cb, outp=work / "sh-warm-b.wasm")
        sh_run(CAND_UNPROF, opt="-O0", jobs=8, cache_dir=sh_cc, outp=work / "sh-warm-c.wasm")
        sh_warm = alternating([
            ("base_warm_hit_8c", lambda r: sh_run(BASE_UNPROF, opt="-O0", jobs=8, cache_dir=sh_cb, outp=work / f"sh-whb-{r}.wasm")),
            ("cand_warm_hit_8c", lambda r: sh_run(CAND_UNPROF, opt="-O0", jobs=8, cache_dir=sh_cc, outp=work / f"sh-whc-{r}.wasm")),
            ("base_warm_hit_1c", lambda r: sh_run(BASE_UNPROF, opt="-O0", jobs=1, cache_dir=sh_cb, outp=work / f"sh-whb1-{r}.wasm", pin=True)),
            ("cand_warm_hit_1c", lambda r: sh_run(CAND_UNPROF, opt="-O0", jobs=1, cache_dir=sh_cc, outp=work / f"sh-whc1-{r}.wasm", pin=True)),
        ], rounds=5)

        # Edited driver.goose .life hit
        sh_edit_b = {k: [] for k in ("base_edit_o0_8c", "cand_edit_o0_8c", "base_edit_check_8c", "cand_edit_check_8c")}
        for r in range(5):
            needle = "fn driver_size(text: const u8[:]) -> i64, bool {"
            assert needle in orig_driver
            sh_driver.write_text(orig_driver.replace(needle, f"{needle}\n    var _bench_rev: i64 = {r + 1}; _bench_rev += 1;", 1))
            pair = [("base", BASE_UNPROF, sh_cb), ("cand", CAND_UNPROF, sh_cc)]
            if r % 2 == 1:
                pair.reverse()
            for tag, comp, cdir in pair:
                res0 = sh_run(comp, opt="-O0", jobs=8, cache_dir=cdir, outp=work / f"sh-ed-{tag}-{r}.wasm")
                assert res0["phases"]["life_cache_hit"] == 1.0, f"expected selfhost .life hit for {tag}"
                sh_edit_b[f"{tag}_edit_o0_8c"].append(res0)
                resc = sh_run(comp, opt="-O0", jobs=8, check=True, cache_dir=cdir)
                assert resc["phases"]["life_cache_hit"] == 1.0
                sh_edit_b[f"{tag}_edit_check_8c"].append(resc)
        sh_driver.write_text(orig_driver)
        sh_edit = {k: summarize_runs(v) for k, v in sh_edit_b.items()}

        for label, bk, ck, src_d in [
            ("selfhost -O0 8c", "base_o0_8c", "cand_o0_8c", sh_cold),
            ("selfhost -O2 8c", "base_o2_8c", "cand_o2_8c", sh_cold),
            ("selfhost -O0 1c", "base_o0_1c", "cand_o0_1c", sh_cold),
            ("selfhost warm hit 8c", "base_warm_hit_8c", "cand_warm_hit_8c", sh_warm),
            ("selfhost warm hit 1c", "base_warm_hit_1c", "cand_warm_hit_1c", sh_warm),
            ("selfhost edit -O0 8c", "base_edit_o0_8c", "cand_edit_o0_8c", sh_edit),
            ("selfhost edit --chk 8c", "base_edit_check_8c", "cand_edit_check_8c", sh_edit),
        ]:
            bv = src_d[bk]["median_wall_s"] * 1000
            cv = src_d[ck]["median_wall_s"] * 1000
            print(f"  {label:24s}: {bv:6.1f} -> {cv:6.1f} ms ({(cv-bv)/bv*100:+.1f}%)", flush=True)

        report["suite2_selfhost"] = {"cold": sh_cold, "warm_cache_hit": sh_warm, "edited_life_hit": sh_edit}

        # =====================================================================
        # Suite 3: Everyday examples (8 programs, CPU 7, 5 alternating rounds)
        # =====================================================================
        print("\n=== Suite 3: Everyday examples (CPU 7, 5 alternating rounds) ===", flush=True)
        examples = ["squares", "sorting", "life", "sudoku", "sieve", "maze", "tour", "vm"]
        ex_res = {}
        for ex in examples:
            src = ROOT / "examples" / f"{ex}.goose"
            def run_ex(comp, tag, r, check=False):
                outp = work / f"ex-{ex}-{tag}-{r}.wasm"
                cmd = [comp, src, "--stdlib", STDLIB, "--target", "wasm-direct", "-O2", "--jobs", "1"]
                if check:
                    cmd.append("--check")
                else:
                    cmd.extend(["-o", outp])
                res = run_cmd(cmd, pin_single=True)
                assert res["rc"] == 0, res["stderr"]
                return res

            row = alternating([
                ("base_o2", lambda r: run_ex(BASE_UNPROF, "b", r, False)),
                ("cand_o2", lambda r: run_ex(CAND_UNPROF, "c", r, False)),
                ("base_check", lambda r: run_ex(BASE_UNPROF, "b", r, True)),
                ("cand_check", lambda r: run_ex(CAND_UNPROF, "c", r, True)),
            ], rounds=5)
            assert sha256_file(work / f"ex-{ex}-b-0.wasm") == sha256_file(work / f"ex-{ex}-c-0.wasm")
            ex_res[ex] = row
            b2 = row["base_o2"]["median_wall_s"] * 1000
            c2 = row["cand_o2"]["median_wall_s"] * 1000
            print(f"  {ex:10s}: -O2 {b2:5.2f} -> {c2:5.2f} ms ({(c2-b2)/b2*100:+.1f}%)", flush=True)

        report["suite3_examples_cpu7"] = ex_res
        report["host"]["loadavg_end"] = [round(x, 2) for x in os.getloadavg()]

        out_json = OUT_DIR / "results.json"
        out_json.write_text(json.dumps(report, indent=2) + "\n")
        print(f"\nWrote {out_json}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
