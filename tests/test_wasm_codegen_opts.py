#!/usr/bin/env python3
"""Qualify direct Wasm rotate recognition, wide-load fusion, static globals, and spliced preludes."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = Path(os.environ.get("GOOSE_STDLIB", ROOT / "stdlib")).resolve()
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"


def run_node_wasm(wasm: Path, extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    cmd = ["node", str(RUN_WASM_JS), *(extra_args or []), str(wasm)]
    return subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)


@unittest.skipUnless(COMPILER.is_file() and shutil.which("node"), "requires bootstrapped goosew and node")
class WasmCodegenOptsTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def compile_wasm(self, source: str, *extra: str, name: str = "prog.wasm") -> Path:
        src = self.work / f"{Path(name).stem}.goose"
        src.write_text(source)
        out = self.work / name
        res = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", "--no-daemon", *extra, "-o", str(out)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out

    def test_rotates_wide_loads_and_edge_cases(self):
        source = """
fn rot32_const(x: u32) -> u32 { return (x << 13) | (x >> 19); }
fn rot64_const(x: u64) -> u64 { return (x << 17) + (x >> 47); }
fn rot64_var(x: u64, k: u64) -> u64 { return (x << k) | (x >> (64 - k)); }
fn rot64_unchecked(x: u64, k: u64) -> u64 { return (x << k) | (x >> ((64 - k) as! u8)); }

fn load_u16_le(b: const u8[:], i: i64) -> u16 { return (b[i] as u16) | ((b[i + 1] as u16) << 8); }
fn load_i16_le(b: const u8[:], i: i64) -> i16 { return (b[i] as i16) | ((b[i + 1] as i16) << 8); }
fn load_i16_be(b: const u8[:], i: i64) -> i16 { return ((b[i] as i16) << 8) | (b[i + 1] as i16); }
fn load_u32_le(b: const u8[:], i: i64) -> u32 {
    return (b[i] as u32) | ((b[i + 1] as u32) << 8) | ((b[i + 2] as u32) << 16) | ((b[i + 3] as u32) << 24);
}
fn load_u32_be(b: const u8[:], i: i64) -> u32 {
    return ((b[i] as u32) << 24) | ((b[i + 1] as u32) << 16) | ((b[i + 2] as u32) << 8) | (b[i + 3] as u32);
}
fn load_u64_be(b: const u8[:], i: i64) -> u64 {
    return ((b[i] as u64) << 56) | ((b[i + 1] as u64) << 48) | ((b[i + 2] as u64) << 40) | ((b[i + 3] as u64) << 32)
         | ((b[i + 4] as u64) << 24) | ((b[i + 5] as u64) << 16) | ((b[i + 6] as u64) << 8) | (b[i + 7] as u64);
}
fn load_signed_i8_cast(b: const u8[:], i: i64) -> i32 {
    return ((b[i] as! i8) as i32) | (((b[i + 1] as! i8) as i32) << 8);
}
fn load_u8_wrap(b: const u8[:], i: u8) -> u16 {
    return (b[i] as u16) | ((b[i + 1] as u16) << 8);
}
fn load_neg_base(b: const u8[:], i: i64) -> u16 {
    return (b[i + 1] as u16) | ((b[i + 2] as u16) << 8);
}
fn load_u64_wrap_base(b: const u8[:], i: u64) -> u16 {
    return (b[i + 1] as u16) | ((b[i + 2] as u16) << 8);
}
fn load_u8_shift(b: const u8[:]) -> u16 {
    return (b[0] as u16) | (b[1] << 8);
}
fn load_i16_shift(b: const u8[:]) -> i32 {
    return (b[0] as i32) | (((b[i_one()] as i16) << 8) as i32);
}
fn load_i16_shift_lit(b: const u8[:]) -> i32 {
    return (b[0] as i32) | (((b[1] as i16) << 8) as i32);
}
fn i_one() -> i64 { return 1; }

fn main() {
    assert(rot32_const(0x12345678) == 0x8acf0246);
    assert(rot64_const(0x0123456789abcdef) == 0x8acf13579bde0246);
    assert(rot64_var(0x0123456789abcdef, 0) == 0x0123456789abcdef);
    assert(rot64_var(0x0123456789abcdef, 36) == 0x9abcdef012345678);
    assert(rot64_unchecked(0x0123456789abcdef, 100) == 0x9abcdef012345678);

    let b: u8[8] = [0x80, 0xff, 0x7f, 0x80, 0x01, 0x02, 0x03, 0x04];
    assert(load_u16_le(b[..], 0) == 0xff80);
    assert(load_i16_le(b[..], 0) == -128);
    assert(load_i16_be(b[..], 0) == -32513);
    assert(load_u32_le(b[..], 4) == 0x04030201);
    assert(load_u32_be(b[..], 4) == 0x01020304);
    assert(load_u64_be(b[..], 0) == 0x80ff7f8001020304);
    assert(load_signed_i8_cast(b[..], 0) == -128);
    assert(load_signed_i8_cast(b[..], 2) == -32641);

    var buf256: u8[256] = [0; 256];
    buf256[0] = 0x22;
    buf256[255] = 0x11;
    assert(load_u8_wrap(buf256[..], 255) == 0x2211);
    let small: u8[4] = [0x55, 0x66, 0x77, 0x88];
    assert(load_neg_base(small[..], -1) == 0x6655);
    assert(load_u64_wrap_base(small[..], 0xffffffffffffffff) == 0x6655);
    let pair: u8[2] = [1, 2];
    assert(load_u8_shift(pair[..]) == 3);
    let hi: u8[2] = [0x01, 0x80];
    assert(load_i16_shift(hi[..]) == -32767);
    assert(load_i16_shift_lit(hi[..]) == -32767);
    print("OPTS_OK");
}
"""
        for flags, tag in ((["-O0", "--debug"], "dbg"), (["-O0"], "o0"), (["-O2"], "o2"), (["-O2", "--wasm-outline"], "outline")):
            wasm = self.compile_wasm(source, *flags, name=f"opts_{tag}.wasm")
            res = run_node_wasm(wasm)
            self.assertEqual(res.returncode, 0, f"{tag}: {res.stdout}\n{res.stderr}")
            self.assertEqual(res.stdout.strip(), "OPTS_OK")

    def test_rotate_preserves_debug_checked_cast_trap(self):
        source = """
fn rot_checked(x: u64, k: u64) -> u64 {
    return (x << k) | (x >> ((64 - k) as u8));
}
fn main() {
    let v = rot_checked(0x0123456789abcdef, 100);
    assert(v != 0);
}
"""
        wasm = self.compile_wasm(source, "-O0", "--debug", name="rot_dbg_trap.wasm")
        res = run_node_wasm(wasm)
        self.assertNotEqual(res.returncode, 0, "expected checked narrowing cast trap in --debug mode")
        self.assertIn("integer cast out of range", res.stderr + res.stdout)

    def test_rotate_preserves_named_array_index_cast_trap(self):
        source = """
const TABLE: u8[4] = [1, 2, 3, 4];
type TableId = u64 in TABLE;
fn rot_idx_cast(x: u64, k: u64) -> u64 {
    return (x << k) | (x >> (((64 - k) as TableId) as u64));
}
fn main() {
    let v = rot_idx_cast(0x123456789abcdef0, 10);
    assert(v != 0);
}
"""
        wasm = self.compile_wasm(source, "-O2", name="rot_idx_trap.wasm")
        res = run_node_wasm(wasm)
        self.assertNotEqual(res.returncode, 0, "expected named-array index cast trap at -O2")
        self.assertIn("index type cast out of bounds", res.stderr + res.stdout)

    def test_static_globals_rehash_and_worker_thread(self):
        # >16 immutable static array globals trigger cg_data rehash capacity expansion,
        # and a 512 KiB static zero global bypasses worker wire startup serialization.
        tables = "\n".join(f"let T{i}: u16[4] = [{i}, {i + 1}, {i + 2}, {i + 3}];" for i in range(20))
        source = f"""
struct BigZero {{ a: u8[524288] }}
let BIG_ZERO: BigZero = BigZero {{ a: [0; 524288] }};
{tables}

thread_fn worker_sum(seed: i64) {{
    let v = (BIG_ZERO.a[0] as i64) + (BIG_ZERO.a[524287] as i64) + (T0[1] as i64) + (T19[3] as i64) + seed;
    qput(v);
}}

fn main() {{
    thread_wait(thread_spawn(worker_sum, 100));
    let r = qget<i64>();
    assert(r == 123);
    print("STATIC_WORKERS_OK");
}}
"""
        wasm = self.compile_wasm(source, "-O2", name="static_workers.wasm")
        data = wasm.read_bytes()
        # No 524288-byte (0x80000 -> LEB128 80 80 20) wire-copy constant should be emitted.
        self.assertNotIn(b"\x41\x80\x80\x20", data)
        res = run_node_wasm(wasm, ["--threads", "2"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(res.stdout.strip(), "STATIC_WORKERS_OK")

    def test_float_casts_wrap_across_the_truncation_limit(self):
        source = """
fn show(x: f64) { print(x as! i64, " ", x as! u64, " ", x as! i32, " ", x as! u8); }
fn main() {
    var zero = 0.0;
    for x in [0.5, -1.5, 255.9, 9007199254740993.0, 9223372036854774784.0, 9223372036854775808.0,
              -9223372036854775808.0, -9223372036854777856.0, 18446744073709549568.0,
              36893488147419107328.0, 1.0e25, -1.0e25, 1.0e300, 1.0 / zero, zero / zero] { show(x); }
}
"""
        expected = []
        for x in (0.5, -1.5, 255.9, 9007199254740993.0, 9223372036854774784.0, 9223372036854775808.0,
                  -9223372036854775808.0, -9223372036854777856.0, 18446744073709549568.0,
                  36893488147419107328.0, 1.0e25, -1.0e25, 1.0e300, None, None):
            bits = int(x) % 2**64 if x is not None else 0
            signed = lambda v, n: v - (1 << n) if v >> (n - 1) else v
            expected.append(f"{signed(bits, 64)} {bits} {signed(bits % 2**32, 32)} {bits % 256}")
        for level in ("-O0", "-O2"):
            run = run_node_wasm(self.compile_wasm(source, level))
            self.assertEqual(run.stdout.splitlines(), expected, run.stderr)

    def test_repeated_constants_fill_without_a_loop(self):
        source = """
const N: i64 = 300;
fn main() {
    var zero: u8[N] = [0; N];
    var ones: i32[40] = [-1; 40];
    var mixed: i32[40] = [257; 40];
    var signed: f64[9] = [-0.0; 9];
    var flags: bool[33] = [true; 33];
    zero[299] = 5; ones[1] = 4;
    ones = [-1; 40];
    var sum: i64 = 0;
    for x in zero { sum += x; }
    for x in ones { sum = sum * 3 % 1000003 + x; }
    for x in mixed { sum = sum * 3 % 1000003 + x; }
    for x in signed { if 1.0 / x < 0.0 { sum += 1; } }
    for x in flags { if x { sum += 1; } }
    print(sum);
}
"""
        total = 5
        for x in [-1] * 40 + [257] * 40:
            product = total * 3
            total = (product - int(product / 1000003) * 1000003) + x
        for level in ("-O0", "-O2"):
            run = run_node_wasm(self.compile_wasm(source, level))
            self.assertEqual(run.stdout.strip(), str(total + 9 + 33), run.stderr)


if __name__ == "__main__":
    unittest.main()
