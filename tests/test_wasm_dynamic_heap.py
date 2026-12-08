#!/usr/bin/env python3
"""Soundness, capacity, memory-footprint, and lifetime tests for --wasm-dynamic-heap."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = ROOT / "stdlib"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"


def compile_wasm(src: Path, out: Path, extra_flags: list[str] | None = None) -> None:
    cmd = [
        str(COMPILER),
        "--target",
        "wasm-direct",
        *(extra_flags or []),
        "--stdlib",
        str(STDLIB),
        str(src),
        "-o",
        str(out),
    ]
    res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise AssertionError(f"compile failed ({res.returncode}): {res.stderr}")


def run_wasm(
    wasm: Path,
    *,
    engine: str = "wasmtime",
    env: dict[str, str] | None = None,
    args: list[str] | None = None,
    timeout: int = 30,
) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    if engine == "node":
        cmd = ["node", str(RUN_WASM_JS), str(wasm)]
    else:
        cmd = [str(WASMTIME), str(wasm)]
    if args:
        cmd += ["--", *args]
    return subprocess.run(
        cmd,
        cwd=ROOT,
        env=merged,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def parse_memory_bytes(stderr: str) -> int:
    m = re.search(r"memory\s+(\d+)", stderr)
    if not m:
        raise AssertionError(f"could not parse region stats memory from stderr: {stderr!r}")
    return int(m.group(1))


class WasmDynamicHeapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not COMPILER.is_file():
            raise unittest.SkipTest(f"compiler not found at {COMPILER}")
        if not WASMTIME.is_file():
            raise unittest.SkipTest(f"wasmtime host not found at {WASMTIME}")

    def test_capacity_beyond_fixed_partition_limit(self) -> None:
        """60 tiny arrays + one 8 MiB array in default 16 MiB Wasm32: fixed traps, dynamic succeeds."""
        lines = ["fn main() {"]
        for i in range(60):
            lines.append(f"    var t{i}: i32[>..] = [{i}];")
        lines += [
            "    var big: i32[>..] = [];",
            "    var i: i64 = 0;",
            "    while i < 2097152 { big.push((i & 1023) as i32); i += 1; }",
            "    var sum: i64 = 0;",
        ]
        for i in range(60):
            lines.append(f"    sum += t{i}[0] as i64;")
        lines += [
            "    sum += (big[0] as i64) + (big[1048576] as i64) + (big[2097151] as i64) + big.len;",
            '    print("ok ", sum);',
            "}",
        ]
        source = "\n".join(lines) + "\n"
        expected = f"ok {sum(range(60)) + 0 + 0 + 1023 + 2097152}\n"

        with tempfile.TemporaryDirectory(prefix="goose-dynheap-cap-") as td:
            src = Path(td) / "cap.goose"
            src.write_text(source)
            fix_wasm = Path(td) / "fix.wasm"
            compile_wasm(src, fix_wasm, ["-O2"])
            fix_res = run_wasm(fix_wasm)
            self.assertNotEqual(fix_res.returncode, 0, "fixed partitions should exhaust on 8 MiB / 61 regions")
            self.assertIn("data region exhausted", fix_res.stderr)

            for opt in ("-O0", "-O2"):
                dyn_wasm = Path(td) / f"dyn_{opt}.wasm"
                compile_wasm(src, dyn_wasm, [opt, "--wasm-dynamic-heap"])
                dyn_res = run_wasm(dyn_wasm)
                self.assertEqual(dyn_res.returncode, 0, f"{opt} failed: {dyn_res.stderr}")
                self.assertEqual(dyn_res.stdout, expected)

    def test_memory_footprint_reduction(self) -> None:
        """examples/life and examples/sorting drop from 13-17 MiB down to ~1 MiB with --wasm-dynamic-heap."""
        if not shutil.which("node"):
            self.skipTest("node required for GOOSE_REGION_STATS=1")
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-mem-") as td:
            for name, rel in (("life", "examples/life.goose"), ("sorting", "examples/sorting.goose")):
                src = ROOT / rel
                fix_wasm = Path(td) / f"{name}_fix.wasm"
                dyn_wasm = Path(td) / f"{name}_dyn.wasm"
                compile_wasm(src, fix_wasm, ["-O2", "--wasm-region-stats"])
                compile_wasm(src, dyn_wasm, ["-O2", "--wasm-region-stats", "--wasm-dynamic-heap"])

                fix_res = run_wasm(fix_wasm, engine="node", env={"GOOSE_REGION_STATS": "1"})
                dyn_res = run_wasm(dyn_wasm, engine="node", env={"GOOSE_REGION_STATS": "1"})
                self.assertEqual(fix_res.returncode, 0, fix_res.stderr)
                self.assertEqual(dyn_res.returncode, 0, dyn_res.stderr)
                self.assertEqual(dyn_res.stdout, fix_res.stdout)

                fix_mem = parse_memory_bytes(fix_res.stderr)
                dyn_mem = parse_memory_bytes(dyn_res.stderr)
                self.assertGreaterEqual(fix_mem, 12 * 1024 * 1024)
                self.assertLessEqual(dyn_mem, 2 * 1024 * 1024, f"{name}: expected <=2 MiB, got {dyn_mem}")

    def test_borrowed_across_grow_stays_pinned_and_sound(self) -> None:
        """References and slices held across growth must stay pinned and never dangle."""
        source = """
struct Item { a: i64, b: i64 }
struct Holder { items: Item[>..]& }

fn grow_via_holder(h: Holder&, r: const Item&) -> i64 {
    for i in 0..2000 { h.items.push(Item { a: i, b: i * 3 }); }
    return r.a + r.b;
}

fn main() {
    var xs: i32[>..] = [11, 22, 33];
    let r0: const i32& = xs[0];
    let s: const i32[:] = xs[0..3];
    for i in 0..4000 { xs.push(i as i32); }
    let p_ref = xs.push(777);
    for i in 0..4000 { xs.push(i as i32); }

    var items: Item[>..] = [Item { a: 100, b: 200 }];
    var h = Holder { items: items };
    let hsum = grow_via_holder(h, h.items[0]);

    var plain: i64[>..] = [];
    for i in 0..5000 { plain.push(i); }

    print(r0, " ", s[1], " ", s[2], " ", p_ref, " ", hsum, " ", plain.len, " ", plain[4999]);
}
"""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-borrow-") as td:
            src = Path(td) / "borrow.goose"
            src.write_text(source)
            for mem_flags in ([], ["--wasm-memory64"]):
                for opt in ("-O0", "-O2"):
                    out = Path(td) / f"b_{len(mem_flags)}_{opt}.wasm"
                    compile_wasm(src, out, [opt, "--wasm-dynamic-heap", *mem_flags])
                    res = run_wasm(out)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertEqual(res.stdout, "11 22 33 777 300 5000 4999\n")

    def test_self_push_and_self_append_soundness(self) -> None:
        """xs.push(xs[0]) and xs.append(xs) stay valid across power-of-2 reallocations."""
        source = """
struct Big { a: i64, b: i64, c: i64, d: i64 }

fn main() {
    var structs: Big[>..] = [Big { a: 10, b: 20, c: 30, d: 40 }];
    for i in 0..200 {
        structs.push(structs[0]);
    }
    var ok = structs.len == 201;
    for item in structs {
        if item.a != 10 || item.b != 20 || item.c != 30 || item.d != 40 { ok = false; }
    }

    var nums: i64[>..] = [1, 2, 3, 4];
    for _ in 0..10 {
        nums.append(nums);
    }
    // 4 * 2^10 = 4096 elements repeating 1, 2, 3, 4
    if nums.len != 4096 { ok = false; }
    for i in 0..nums.len {
        if nums[i] != (i % 4) + 1 { ok = false; }
    }
    print(ok, " ", structs.len, " ", nums.len);
}
"""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-self-") as td:
            src = Path(td) / "self.goose"
            src.write_text(source)
            for mem_flags in ([], ["--wasm-memory64"]):
                for opt in ("-O0", "-O2"):
                    out = Path(td) / f"s_{len(mem_flags)}_{opt}.wasm"
                    compile_wasm(src, out, [opt, "--wasm-dynamic-heap", *mem_flags])
                    res = run_wasm(out)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertEqual(res.stdout, "true 201 4096\n")

    def test_loop_scope_reclamation_no_leak(self) -> None:
        """5,000 loop iterations x 16 KiB (80 MiB cumulative) fit inside 16 MiB Wasm32 with zero leak."""
        source = """
fn main() {
    var total: i64 = 0;
    for iter in 0..5000 {
        var buf: u8[>..] = [];
        buf.resize(16384, (iter & 255) as u8);
        if (iter & 7) == 0 {
            total += buf[0] as i64;
            continue;
        }
        total += (buf[0] as i64) + (buf[16383] as i64);
        if iter == 4999 { break; }
    }
    print("total ", total);
}
"""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-loop-") as td:
            src = Path(td) / "loop.goose"
            src.write_text(source)
            fix_wasm = Path(td) / "fix.wasm"
            dyn_wasm = Path(td) / "dyn.wasm"
            compile_wasm(src, fix_wasm, ["-O2"])
            compile_wasm(src, dyn_wasm, ["-O2", "--wasm-dynamic-heap", "--wasm-region-stats"])
            fix_res = run_wasm(fix_wasm)
            dyn_res = run_wasm(dyn_wasm)
            self.assertEqual(fix_res.returncode, 0, fix_res.stderr)
            self.assertEqual(dyn_res.returncode, 0, dyn_res.stderr)
            self.assertEqual(dyn_res.stdout, fix_res.stdout)
            if shutil.which("node"):
                nres = run_wasm(dyn_wasm, engine="node", env={"GOOSE_REGION_STATS": "1"})
                self.assertEqual(nres.returncode, 0, nres.stderr)
                self.assertLessEqual(parse_memory_bytes(nres.stderr), 2 * 1024 * 1024)

    def test_clear_pop_resize_and_named_return(self) -> None:
        """clear() reuse, pop()/resize() rewind, and named-result returns including early fallback."""
        source = """
fn build(n: i64, early: bool) -> i64[>..] {
    var out: i64[>..] = [];
    for i in 0..n { out.push(i * 2); }
    if early { return [99, 100]; }
    return out;
}

fn main() {
    var a = build(100, false);
    var b = build(100, true);
    var c: i64[>..<] = [];
    for round in 0..50 {
        c.clear();
        for i in 0..200 { c.push(round + i); }
        let last = c.pop();
        c.pop_n(99);
        c.resize(50, 0);
        if round == 49 { print(a.len, " ", a[99], " ", b.len, " ", b[0], " ", last, " ", c.len, " ", c[49]); }
    }
}
"""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-ops-") as td:
            src = Path(td) / "ops.goose"
            src.write_text(source)
            for opt in ("-O0", "-O2"):
                out = Path(td) / f"ops_{opt}.wasm"
                compile_wasm(src, out, [opt, "--wasm-dynamic-heap"])
                res = run_wasm(out)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout, "100 198 2 99 248 50 98\n")

    def test_host_reserve_os_read_file(self) -> None:
        """os.read_file appends via exported goose.reserve into a dynamic-heap u8[>..] buffer."""
        source = """
import os;
fn main() {
    var buf: u8[>..] = [];
    let ok = read_file("README.md", buf);
    print(ok, " ", buf.len > 1000, " ", buf[0]);
}
"""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-host-") as td:
            src = Path(td) / "read.goose"
            src.write_text(source)
            for mem_flags in ([], ["--wasm-memory64"]):
                out = Path(td) / f"read_{len(mem_flags)}.wasm"
                compile_wasm(src, out, ["-O2", "--wasm-dynamic-heap", *mem_flags])
                res = run_wasm(out)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertTrue(res.stdout.startswith("true true "), res.stdout)

    def test_threaded_dynamic_heap_workers(self) -> None:
        """Multi-instance thread_fn workers run dynamic-heap scratch allocations cleanly."""
        src = ROOT / "bench/results/2026-12-08/wasm-threads/workloads/mandelbrot_tiles.goose"
        if not src.is_file():
            self.skipTest("mandelbrot_tiles workload not present")
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-thr-") as td:
            fix_wasm = Path(td) / "m_fix.wasm"
            dyn_wasm = Path(td) / "m_dyn.wasm"
            compile_wasm(src, fix_wasm, ["-O2"])
            compile_wasm(src, dyn_wasm, ["-O2", "--wasm-dynamic-heap", "--wasm-region-stats"])
            fix_res = run_wasm(fix_wasm, env={"GOOSE_THREADS": "2"})
            dyn_res = run_wasm(dyn_wasm, env={"GOOSE_THREADS": "2"})
            self.assertEqual(fix_res.returncode, 0, fix_res.stderr)
            self.assertEqual(dyn_res.returncode, 0, dyn_res.stderr)
            self.assertEqual(dyn_res.stdout, fix_res.stdout)
            if shutil.which("node"):
                nres = run_wasm(dyn_wasm, engine="node", env={"GOOSE_THREADS": "2", "GOOSE_REGION_STATS": "1"})
                self.assertEqual(nres.returncode, 0, nres.stderr)
                self.assertEqual(nres.stdout, fix_res.stdout)
                self.assertLessEqual(parse_memory_bytes(nres.stderr), 2 * 1024 * 1024)

    def test_cache_key_isolates_dynamic_heap(self) -> None:
        """--cache-dir keeps fixed-partition and --wasm-dynamic-heap outputs strictly distinct."""
        with tempfile.TemporaryDirectory(prefix="goose-dynheap-cache-") as td:
            cache_dir = Path(td) / "cache"
            fix_wasm = Path(td) / "life_fix.wasm"
            dyn_wasm = Path(td) / "life_dyn.wasm"
            fix_wasm2 = Path(td) / "life_fix2.wasm"
            dyn_wasm2 = Path(td) / "life_dyn2.wasm"
            src = ROOT / "examples/life.goose"
            compile_wasm(src, fix_wasm, ["-O2", "--cache-dir", str(cache_dir)])
            compile_wasm(src, dyn_wasm, ["-O2", "--wasm-dynamic-heap", "--cache-dir", str(cache_dir)])
            compile_wasm(src, fix_wasm2, ["-O2", "--cache-dir", str(cache_dir)])
            compile_wasm(src, dyn_wasm2, ["-O2", "--wasm-dynamic-heap", "--cache-dir", str(cache_dir)])
            self.assertNotEqual(fix_wasm.read_bytes(), dyn_wasm.read_bytes())
            self.assertEqual(fix_wasm.read_bytes(), fix_wasm2.read_bytes())
            self.assertEqual(dyn_wasm.read_bytes(), dyn_wasm2.read_bytes())


if __name__ == "__main__":
    unittest.main()
