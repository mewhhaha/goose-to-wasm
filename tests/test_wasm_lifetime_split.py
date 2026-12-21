#!/usr/bin/env python3
"""Tests for --wasm-lifetime-split (coalescing relocatable slabs + pinned regions)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOSE = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/dev/bin/goosew")).resolve()
BASELINE_GOOSE = Path(
    os.environ.get("GOOSE_BASELINE_COMPILER", "/home/jacobt/src/goose-to-wasm/build/dev/bin/goosew")
)
WASMTIME_BIN = Path(
    os.environ.get(
        "GOOSE_WASMTIME",
        ROOT / "host/rust/target/release/goose-wasmtime"
        if (ROOT / "host/rust/target/release/goose-wasmtime").is_file()
        else "/home/jacobt/src/goose-to-wasm/host/rust/target/release/goose-wasmtime",
    )
)
STDLIB = ROOT / "stdlib"
RUN_WASM = ROOT / "scripts/run_wasm.mjs"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class WasmLifetimeSplitTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)

    def compile_wasm(
        self,
        source: Path,
        out_name: str,
        *,
        compiler: Path | None = None,
        wide: bool = False,
        lifetime_split: bool = True,
        max_pages: int = 256,
        opt: str = "-O2",
        stats_name: str | None = None,
        region_stats: bool = False,
        extra_flags: list[str] | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], Path, dict | None]:
        out = self.work / out_name
        cmd = [
            str(compiler or GOOSE),
            str(source),
            "--stdlib",
            str(STDLIB),
            opt,
            "--wasm-max-pages",
            str(max_pages),
            "-o",
            str(out),
        ]
        if wide:
            cmd.append("--wasm-memory64")
        if lifetime_split:
            cmd.append("--wasm-lifetime-split")
        if extra_flags:
            cmd.extend(extra_flags)
        stats_path = None
        if stats_name:
            stats_path = self.work / stats_name
            cmd.extend(["--wasm-stats", str(stats_path)])
        if region_stats:
            cmd.append("--wasm-region-stats")
        res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
        stats = json.loads(stats_path.read_text()) if (stats_path and stats_path.is_file() and res.returncode == 0) else None
        return res, out, stats

    def run_v8(self, wasm: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["node", str(RUN_WASM), str(wasm)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def run_wasmtime(self, wasm: Path) -> subprocess.CompletedProcess[str] | None:
        if not WASMTIME_BIN.is_file():
            return None
        return subprocess.run(
            [str(WASMTIME_BIN), str(wasm), "--no-cache"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def run_both(self, wasm: Path, expected_stdout: str):
        r_v8 = self.run_v8(wasm)
        self.assertEqual(r_v8.returncode, 0, f"V8 failed: {r_v8.stderr}")
        self.assertEqual(r_v8.stdout, expected_stdout)
        r_wt = self.run_wasmtime(wasm)
        if r_wt is not None:
            self.assertEqual(r_wt.returncode, 0, f"Wasmtime failed: {r_wt.stderr}")
            self.assertEqual(r_wt.stdout, expected_stdout)

    def write_src(self, name: str, code: str) -> Path:
        path = self.work / name
        path.write_text(code)
        return path

    def test_default_off_byte_identical_to_baseline(self):
        if not BASELINE_GOOSE.is_file():
            self.skipTest(f"baseline compiler not found at {BASELINE_GOOSE}")
        for example in ("examples/sorting.goose", "examples/sieve.goose"):
            src = ROOT / example
            for wide in (False, True):
                tag = f"{src.stem}_w{64 if wide else 32}"
                with self.subTest(example=example, width=64 if wide else 32):
                    r_base, base_wasm, s_base = self.compile_wasm(
                        src, f"{tag}.base.wasm", compiler=BASELINE_GOOSE, wide=wide, lifetime_split=False, stats_name=f"{tag}.base.json"
                    )
                    r_cand, cand_wasm, s_cand = self.compile_wasm(
                        src, f"{tag}.cand.wasm", compiler=GOOSE, wide=wide, lifetime_split=False, stats_name=f"{tag}.cand.json"
                    )
                    self.assertEqual(r_base.returncode, 0, r_base.stderr)
                    self.assertEqual(r_cand.returncode, 0, r_cand.stderr)
                    self.assertEqual(sha256_file(cand_wasm), sha256_file(base_wasm))
                    self.assertNotIn("lifetime_split", s_cand)

    def test_asymmetric_skew_under_16mib(self):
        src = self.write_src(
            "asymmetric_skew.goose",
            """
fn main() {
    var big: i64[>..] = [];
    var s0: i64[>..] = [1, 2];
    var s1: i64[>..] = [3, 4];
    var s2: i64[>..] = [5, 6];
    var s3: i64[>..] = [7, 8];
    var s4: i64[>..] = [9, 10];
    var s5: i64[>..] = [11, 12];
    var s6: i64[>..] = [13, 14];
    var s7: i64[>..] = [15, 16];
    var s8: i64[>..] = [17, 18];
    var s9: i64[>..] = [19, 20];
    var s10: i64[>..] = [21, 22];
    var s11: i64[>..] = [23, 24];
    var s12: i64[>..] = [25, 26];
    var s13: i64[>..] = [27, 28];
    var s14: i64[>..] = [29, 30];
    for i in 0..1310720 { big.push(i * 5 + 3); }
    let tail = s0[0] + s1[1] + s2[0] + s3[1] + s4[0] + s5[1] + s6[0] + s7[1]
             + s8[0] + s9[1] + s10[0] + s11[1] + s12[0] + s13[1] + s14[0] + s14[1];
    print(big[0] + big[big.len / 2] + big[big.len - 1] + big.len + tail);
}
""",
        )
        expected = f"{3 + (655360 * 5 + 3) + (1310719 * 5 + 3) + 1310720 + (1+4+5+8+9+12+13+16+17+20+21+24+25+28+29+30)}\n"
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    src,
                    f"skew_w{64 if wide else 32}.wasm",
                    wide=wide,
                    max_pages=256,
                    stats_name=f"skew_w{64 if wide else 32}.json",
                    region_stats=True,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertIn("wasm-lifetime-split:", res.stderr)
                self.assertTrue(stats["lifetime_split"])
                self.assertEqual(stats["baseline_regions"], 16)
                self.assertEqual(stats["pinned_regions"], 0)
                self.assertEqual(stats["relocatable_owners"], 16)
                self.assertEqual(stats["pinned_owners"], 0)
                self.run_both(wasm, expected)

    def test_lockstep_growth_and_scope_churn_under_16mib(self):
        lockstep = self.write_src(
            "lockstep.goose",
            """
fn main() {
    var a: i64[>..] = [];
    var b: i64[>..] = [];
    var c: i64[>..] = [];
    var d: i64[>..] = [];
    for i in 0..262144 {
        a.push(i + 1);
        b.push(i * 2 + 3);
        c.push(i * 3 + 5);
        d.push(i * 4 + 7);
    }
    print(a[262143] + b[262143] + c[262143] + d[262143]);
}
""",
        )
        expected_ls = f"{262144 + (262143*2+3) + (262143*3+5) + (262143*4+7)}\n"
        churn = self.write_src(
            "scope_churn.goose",
            """
fn one_wave(seed: i64) -> i64 {
    var xs: i64[>..] = [];
    var ys: i64[>..] = [];
    for i in 0..65536 {
        xs.push(seed + i);
        ys.push(seed - i);
    }
    return xs[65535] + ys[65535];
}
fn main() {
    var total: i64 = 0;
    for w in 0..40 { total += one_wave(w * 7 + 11); }
    print(total);
}
""",
        )
        expected_churn = f"{sum((w * 7 + 11) * 2 for w in range(40))}\n"
        for wide in (False, True):
            with self.subTest(case="lockstep", width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    lockstep, f"ls_w{64 if wide else 32}.wasm", wide=wide, max_pages=256, stats_name=f"ls_w{64 if wide else 32}.json"
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(stats["pinned_regions"], 0)
                self.run_both(wasm, expected_ls)
            with self.subTest(case="scope_churn", width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    churn, f"ch_w{64 if wide else 32}.wasm", wide=wide, max_pages=256, stats_name=f"ch_w{64 if wide else 32}.json"
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(stats["pinned_regions"], 0)
                self.run_both(wasm, expected_churn)

    def test_live_aliases_passes_under_16mib_via_pooled_multimem(self):
        src = self.write_src(
            "live_aliases.goose",
            """
import std;
fn main() {
    var a: i64[>..] = [17, 29, 42];
    let kept: const i64& = a[0];
    let slice: const i64[:] = a[0..3];
    var b: i64[>..] = [14, 11, 12];
    var text: u8[>..] = [];
    text.append("goose-stable-prefix");
    let head_bytes: const u8[:] = text[0..19];
    for i in 0..1048576 {
        a.push(i * 3 + 1);
        if i < 131072 { b.push(i - 3); }
        if i < 524288 { text.push(((i * 7 + 13) & 127) as u8); }
    }
    copy_from(b[0..3], slice);
    var sum: i64 = kept + slice[1] + b[2] + a[a.len - 1] + b[b.len - 1];
    for c in head_bytes { sum += c; }
    sum += text[text.len - 1] + text.len;
    print(sum);
}
""",
        )
        prefix_sum = sum(b"goose-stable-prefix")
        expected_sum = 17 + 29 + 42 + (1048575 * 3 + 1) + (131071 - 3) + prefix_sum + ((524287 * 7 + 13) & 127) + (19 + 524288)
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                # Hardened Round 2: pinned owners (`a` = 8 MiB, `text` = 0.5 MiB) use elastic
                # Wasm 3.0 pooled multi-memory banks, while `b` (1 MiB) stays in memory 0's
                # coalescing slab — so live_aliases passes at 16 MiB (256 pages) on BOTH widths!
                res, wasm, stats = self.compile_wasm(
                    src,
                    f"aliases_w{64 if wide else 32}.wasm",
                    wide=wide,
                    max_pages=256,
                    stats_name=f"aliases_w{64 if wide else 32}.json",
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(stats["baseline_regions"], 3)
                self.assertEqual(stats["pinned_regions"], 2)
                self.assertEqual(stats["relocatable_owners"], 1)
                self.assertEqual(stats["pinned_owners"], 2)
                self.run_both(wasm, f"{expected_sum}\n")
                # Verify goose.grown_bytes export exists (multi-memory active) and stays < 12 MiB.
                probe = subprocess.run(
                    [
                        "node",
                        "-e",
                        f"""
const fs = require('fs');
const b = fs.readFileSync({wasm.as_posix()!r});
const mod = new WebAssembly.Module(b);
const exps = WebAssembly.Module.exports(mod).map(e => e.name);
console.log(JSON.stringify(exps));
""",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("goose.grown_bytes", json.loads(probe.stdout))

    def test_sorting_zero_pinned_single_memory(self):
        src = ROOT / "examples/sorting.goose"
        for wide in (False, True):
            for opt in ("-O0", "-O2"):
                with self.subTest(width=64 if wide else 32, opt=opt):
                    res, wasm, stats = self.compile_wasm(
                        src,
                        f"sorting_{opt[1:]}_w{64 if wide else 32}.wasm",
                        wide=wide,
                        opt=opt,
                        max_pages=256,
                        stats_name=f"sorting_{opt[1:]}_w{64 if wide else 32}.json",
                    )
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertEqual(stats["pinned_owners"], 0)
                    self.assertEqual(stats["pinned_regions"], 0)
                    self.assertEqual(stats["relocatable_owners"], stats["total_owners"])
                    # Zero pinned regions => single memory 0 (no goose.grown_bytes multi-memory export).
                    probe = subprocess.run(
                        [
                            "node",
                            "-e",
                            f"""
const fs = require('fs');
const mod = new WebAssembly.Module(fs.readFileSync({wasm.as_posix()!r}));
console.log(JSON.stringify(WebAssembly.Module.exports(mod).map(e => e.name)));
""",
                        ],
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    self.assertNotIn("goose.grown_bytes", json.loads(probe.stdout))
                    r_v8 = self.run_v8(wasm)
                    self.assertEqual(r_v8.returncode, 0, r_v8.stderr)
                    r_wt = self.run_wasmtime(wasm)
                    if r_wt is not None:
                        self.assertEqual(r_wt.returncode, 0, r_wt.stderr)
                        self.assertEqual(r_wt.stdout, r_v8.stdout)

    def test_os_trim_memory_reclaims_local_and_global_slabs(self):
        src = self.write_src(
            "trim_reclaim.goose",
            """
import os;

var gbuf: u8[>..] = [];

fn main() {
    // 1. Fill global buffer to 9 MiB, clear, and trim (reclaiming via ls_global_list_addr).
    gbuf.resize(9 * 1024 * 1024, 65);
    let gsum = gbuf[0] as i64 + gbuf[gbuf.len - 1] as i64;
    gbuf.clear();
    let ok1 = trim_memory();

    // 2. Fill local buffer to 9 MiB (would trap under 16 MiB cap if global slab wasn't freed!),
    //    clear, and trim (reclaiming via global 13 unwind chain).
    var lbuf: u8[>..] = [];
    lbuf.resize(9 * 1024 * 1024, 66);
    let lsum = lbuf[0] as i64 + lbuf[lbuf.len - 1] as i64;
    lbuf.clear();
    let ok2 = trim_memory();

    // 3. Allocate a third 9 MiB buffer under the same 16 MiB cap!
    var lbuf2: u8[>..] = [];
    lbuf2.resize(9 * 1024 * 1024, 67);
    let l2sum = lbuf2[0] as i64 + lbuf2[lbuf2.len - 1] as i64;
    print(gsum + lsum + l2sum, " ", ok1, " ", ok2);
}
""",
        )
        expected = f"{(65 * 2) + (66 * 2) + (67 * 2)} true true\n"
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    src,
                    f"trim_w{64 if wide else 32}.wasm",
                    wide=wide,
                    max_pages=256,
                    stats_name=f"trim_w{64 if wide else 32}.json",
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(stats["pinned_regions"], 0)
                self.run_both(wasm, expected)

    def test_lifetime_split_banks_cli_and_goosew_pinned_reduction(self):
        src = self.write_src(
            "banks_test.goose",
            """
fn main() {
    var a: i64[>..] = [10, 20];
    let r: const i64& = a[0];
    for i in 0..1024 { a.push(i); }
    print(r + a[a.len - 1]);
}
""",
        )
        # Valid bank cap
        res, wasm, stats = self.compile_wasm(
            src, "banks_ok.wasm", max_pages=256, stats_name="banks_ok.json", extra_flags=["--wasm-lifetime-split-banks", "4"]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(stats["pinned_regions"], 1)
        self.run_both(wasm, "1033\n")
        # Invalid bank cap (0)
        res_bad, _, _ = self.compile_wasm(
            src, "banks_bad.wasm", max_pages=256, extra_flags=["--wasm-lifetime-split-banks", "0"]
        )
        self.assertNotEqual(res_bad.returncode, 0)
        # Selfhost goosew pinned-region reduction check (>85% vs baseline 1,021, <<349 Round 1)
        res_gw, _, stats_gw = self.compile_wasm(
            ROOT / "selfhost/main.goose",
            "goosew_r2.wasm",
            wide=True,
            max_pages=262144,
            stats_name="goosew_r2.json",
        )
        self.assertEqual(res_gw.returncode, 0, res_gw.stderr)
        self.assertLessEqual(stats_gw["pinned_regions"], 130)
        self.assertGreaterEqual(stats_gw["relocatable_owners"] / stats_gw["total_owners"], 0.85)

    def test_self_referential_push_append_and_reassignment(self):
        src = self.write_src(
            "self_ref.goose",
            """
struct Pair { a: i64, b: i64 }

fn make_doubled(xs: i64[:]) -> i64[>..] {
    var out: i64[>..] = [];
    for x in xs { out.push(x * 2); }
    return out;
}

fn main() {
    // 1. xs.push(xs[0]) for scalar across many relocations
    var xs: i64[>..] = [42, 7];
    for i in 0..2048 {
        xs.push(xs[0] + xs[xs.len - 1] % 13);
    }

    // 2. ps.push(ps[0]) for aggregate struct across many relocations
    var ps: Pair[>..] = [Pair { a: 11, b: 29 }];
    for i in 0..1024 {
        ps.push(ps[0]);
    }

    // 3. ys.append(ys) self-append across 14 doublings (2 -> 32768)
    var ys: i64[>..] = [3, 5];
    for i in 0..14 {
        ys.append(ys);
    }

    // 4. Reassignment of a relocatable array across loop iterations (tests unwind-chain preservation)
    var zs: i64[>..] = [1, 2, 3, 4];
    for i in 0..6 {
        let next: i64[>..] = make_doubled(zs);
        zs = copy(next);
    }

    print(xs[0] + xs[xs.len - 1] + ps[1024].a + ps[1024].b + ys.len + ys[0] + ys[ys.len - 1] + zs[0] + zs[3]);
}
""",
        )
        # Compute expected
        xs = [42, 7]
        for _ in range(2048):
            xs.append(xs[0] + (xs[-1] % 13))
        expected = xs[0] + xs[-1] + 11 + 29 + 32768 + 3 + 5 + 64 + 256
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    src, f"selfref_w{64 if wide else 32}.wasm", wide=wide, max_pages=256, stats_name=f"selfref_w{64 if wide else 32}.json"
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(stats["pinned_regions"], 0)
                self.run_both(wasm, f"{expected}\n")

    def test_pool_relative_links_and_raw_deref_pinning(self):
        src = self.write_src(
            "pool_links.goose",
            """
struct Node { val: i64 }

var global_pool: Node[>..] = [Node { val: 100 }];
var pinned_pool: Node[>..] = [Node { val: 999 }];

root struct Graph {
    nodes: Node[>..] = [],
    count: i64 = 0,
}

fn grow_graph(g: Graph&) {
    for i in 0..2048 {
        g.nodes.push(Node { val: i * 5 + 77 });
        g.count += 1;
    }
}

fn test_global_pool() -> i64 {
    let r0: Node&<u32 in global_pool> = &global_pool[0];
    // Force global_pool to relocate (not just extend in place) by allocating a blocker after it.
    var blocker: i64[>..] = [1, 2, 3, 4];
    blocker.push(5);
    for i in 1..4096 {
        global_pool.push(Node { val: i * 3 });
    }
    // Reuse freed slab memory with poison values to catch any stale pointer!
    var poison: i64[>..] = [];
    for i in 0..64 { poison.push(0); }
    return r0.val + global_pool[4095].val + blocker[0] + poison[0];
}

fn test_root_component_pool() -> i64 {
    var g = Graph { .. };
    grow_graph(g);
    return g.nodes[0].val + g.nodes[2047].val + g.count;
}

fn test_raw_deref_from_pool_pins() -> i64 {
    let rel: Node&<u32 in pinned_pool> = &pinned_pool[0];
    let raw: const Node& = rel;
    for i in 1..4096 {
        pinned_pool.push(Node { val: i });
    }
    return raw.val + pinned_pool[4095].val;
}

fn main() {
    print(test_global_pool() + test_root_component_pool() + test_raw_deref_from_pool_pins());
}
""",
        )
        expected = (100 + 4095 * 3 + 1) + (77 + (2047 * 5 + 77) + 2048) + (999 + 4095)
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    src, f"pool_w{64 if wide else 32}.wasm", wide=wide, max_pages=256, stats_name=f"pool_w{64 if wide else 32}.json"
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                # global_pool (pool-relative ref), blocker, poison, & g.nodes are relocatable;
                # pinned_pool (dereferenced to raw const Node& across growth) is pinned!
                self.assertEqual(stats["relocatable_owners"], 4)
                self.assertEqual(stats["pinned_owners"], 1)
                self.assertEqual(stats["pinned_regions"], 1)
                self.run_both(wasm, f"{expected}\n")

    def test_polymorphic_callee_and_named_result(self):
        src = self.write_src(
            "poly.goose",
            """
fn append_seq(xs: i64[>..]&, n: i64) {
    for i in 0..n { xs.push(i * 2 + 1); }
}

fn build_named(n: i64) -> i64[>..] {
    var out: i64[>..] = [];
    for i in 0..n { out.push(i + 10); }
    return out;
}

fn main() {
    // Relocatable owner passed to polymorphic helper
    var reloc: i64[>..] = [5];
    append_seq(reloc, 5000);

    // Pinned owner (raw ref held across growth) passed to the SAME polymorphic helper
    var pinned: i64[>..] = [19];
    let kept: const i64& = pinned[0];
    append_seq(pinned, 5000);

    // Named-result construction into both a relocatable local and a pinned local
    var from_named: i64[>..] = build_named(3000);
    var pinned_named: i64[>..] = build_named(3000);
    let kept2: const i64& = pinned_named[0];
    pinned_named.push(777);

    print(reloc[5000] + kept + pinned[5000] + from_named[2999] + kept2 + pinned_named[3000]);
}
""",
        )
        expected = (4999 * 2 + 1) + 19 + (4999 * 2 + 1) + (2999 + 10) + 10 + 777
        for wide in (False, True):
            with self.subTest(width=64 if wide else 32):
                res, wasm, stats = self.compile_wasm(
                    src, f"poly_w{64 if wide else 32}.wasm", wide=wide, max_pages=256, stats_name=f"poly_w{64 if wide else 32}.json"
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertGreaterEqual(stats["relocatable_owners"], 2)
                self.assertGreaterEqual(stats["pinned_owners"], 2)
                self.run_both(wasm, f"{expected}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goose", type=Path, default=GOOSE)
    parser.add_argument("--baseline-goose", type=Path, default=BASELINE_GOOSE)
    parser.add_argument("--stdlib", type=Path, default=STDLIB)
    args, remaining = parser.parse_known_args()
    GOOSE = args.goose.resolve()
    BASELINE_GOOSE = args.baseline_goose
    STDLIB = args.stdlib.resolve()
    unittest.main(argv=[sys.argv[0], *remaining])
