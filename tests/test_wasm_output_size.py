#!/usr/bin/env python3
"""Single-memory pooled stacks, unreachable code, and bulk array loops in direct Wasm."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_wasm_multi_memory import memory_count, run_v8

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = Path(os.environ.get("GOOSE_STDLIB", ROOT / "stdlib")).resolve()

STACKS = """
struct Row { id: i64, scale: f64 }
fn fill(n: i64, out: i64[>..]&) -> i64 {
    var scratch: i64[>..] = []; var bytes: u8[>..] = [];
    for i in n { scratch.push(i * n); bytes.push((i % 251) as! u8); if i % 3 == 0 { out.push(i); } }
    var sum = 0;
    for x in scratch { sum += x; }
    for x in bytes { sum += x; }
    return sum;
}
fn main() {
    var kept: i64[>..] = []; var rows: Row[>..] = []; var text: u8[>..] = [];
    for round in 1..9 {
        text.format(fill(round * 4000, kept)); text.push(' ');
        rows.push(Row { id: round, scale: 1.5 });
    }
    print(text, kept.len, " ", kept[kept.len - 1], " ", rows.len, " ", rows[7].id);
}
"""

INLINED = """
let USED: i64[4] = [11, 22, 33, 44];
let UNUSED: i64[4] = [1311768467463790320, 81985529216486895, 1311768467463790321, 81985529216486896];
inline fn read(i: i64) -> i64 { return UNUSED[i & 3]; }
inline fn scale(x: i64) -> i64 { return x * 3 + USED[x & 3]; }
enum Shape { Dot, Box { side: i64 } }
fn area(s: Shape.Dot) -> i64 { return 0; }
fn area(s: Shape.Box) -> i64 { return s.side * s.side; }
fn total(shapes: const Shape[:]) -> i64 { var t = 0; for s in shapes { t += area(s); } return t; }
fn apply(f: fn(i64) -> i64, x: i64) -> i64 { return f(x); }
recursive fn count(n: i64) -> i64 { if n <= 0 { return 0; } return 1 + count(n - 1); }
fn more(x: i64) -> i64 { return x + count(4); }
fn never(x: i64) -> i64 { return read(x); }
fn main() {
    let shapes: Shape[3] = [Shape.Dot, Shape.Box { 3 }, Shape.Box { 4 }];
    if false { print(never(2)); }
    print(scale(5), " ", total(shapes[..]), " ", apply(more, 6));
}
"""

BULK = """
struct P { a: i32, b: i32, c: u8 }
fn copy<T>(d: T[:], s: T[:], n: i64) { for i in n { d[i] = s[i]; } }
fn hash(xs: const u8[:]) -> i64 { var h = 0; for x in xs { h = (h * 31 + x) % 1000003; } return h; }
fn grow(n: i64) -> i64 {
    var x: i64[>..] = []; x.push(3); x.resize(n, 77);
    var y: P[>..] = []; y.resize(n, P { a: 1, b: 2, c: 3 });
    var z: f32[>..] = []; z.resize(n, 2.5);
    var t = x.len; for v in x { t += v; } for v in y { t += v.a + v.b + v.c; }
    for v in z { if v == 2.5 { t++; } }
    return t;
}
fn main() {
    var a: u8[>..] = [];
    for i in 0..300 { a.push((i % 251) as! u8); }
    copy(a[1..], a[..], 200); print(hash(a[..]));
    for i in 0..300 { a[i] = (i % 251) as! u8; }
    copy(a[..], a[1..], 200); print(hash(a[..]));
    copy(a[100..], a[..], 100); print(hash(a[..]));
    copy(a[..], a[7..], -5); print(hash(a[..]));
    var p: P[>..] = []; p.resize(50, P { a: 1, b: 2, c: 3 });
    let q: P[50] = [P { a: 7, b: 8, c: 9 }; 50];
    for i in 50 { p[i] = q[i]; }
    print(p[0].a + p[49].b + p[49].c);
    var w: i64[40] = [5; 40];
    for i in 40 { w[i] = -1; } print(w[0] + w[39]);
    for i in 0..40 { w[i] = 0; } print(w[0] + w[39]);
    for n in [1, 5, 64, 65, 1001, 20000] { print(grow(n)); }
    print("before the bad copy");
    copy(a[..], a[..50], 60);
}
"""

# What a nested function captures goes with it wherever it is passed or returned from.
NESTED = """
import exception;
enum Choice { A, B }
fn via<F>(f: F, now: bool) { if now { f(); } }
fn pick<F>(c: Choice.A, f: F) { print("skipped"); }
fn pick<F>(c: Choice.B, f: F) { f(); }
recursive fn later<F>(f: F, n: i64) { if n <= 0 { f(); } else { later(f, n - 1); } }
fn append(x: i64, log: u8[>..]&) { var n = x; fn add() { log.push('y'); n += 1; } via(add, n == 1); via(add, n == 2); }
fn leave(x: i64) -> i64 {
    fn out() { return x * 10 from leave; }
    via(out, x == 1);
    pick(if x == 2 { Choice.B } else { Choice.A }, out);
    later(out, x);
    return -1;
}
fn stop() { exception::throw("stopped"); }
fn visit(c: Choice.A) { stop(); }
fn visit(c: Choice.B) { stop(); }
fn main() {
    var log: u8[>..] = [];
    for x in 4 { append(x, log); }
    print(log);
    for x in 4 { print(leave(x)); }
    var caught = 0;
    fn catcher(e: const u8[:]) { caught += 1; }
    fn dispatched() { visit(if caught == 1 { Choice.B } else { Choice.A }); }
    exception::try<const u8[:]>(stop, catcher);
    exception::try<const u8[:]>(dispatched, catcher);
    print(caught);
}
"""

RECURSIVE_BITS = """
import std;
recursive fn mix(depth: i64, z: u64, y: u32) -> u64 {
    if depth == 0 { return z; }
    let a = rotl(z, 7) ^ z;
    let b = rotr(a, 9) + byte_swap(z);
    let c = rotl(y, depth) ^ byte_swap(y);
    let d = if popcount(b) > 20 { mul_hi(a, b) } else { b + clz(a) as! u64 + ctz(b) as! u64 };
    return mix(depth - 1, d, rotr(c, 3)) ^ rotl(b, -depth) ^ c;
}
fn main() { for i in 1..40 { print(mix(i, hash("seed") + i as! u64, 77)); } }
"""


@unittest.skipUnless(COMPILER.is_file() and shutil.which("node"), "requires bootstrapped goosew and node")
class WasmOutputSizeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def compile(self, source: str | Path, *extra: str, name: str = "prog") -> Path:
        path = source if isinstance(source, Path) else self.work / f"{name}.goose"
        if isinstance(source, str):
            path.write_text(source)
        out = self.work / f"{name}.wasm"
        result = subprocess.run(
            [str(COMPILER), str(path), "--stdlib", str(STDLIB), "--target", "wasm-direct", "--no-daemon", *extra, "-o", str(out)],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        return out

    def outcome(self, source: str | Path, *extra: str) -> tuple[int, str]:
        run = run_v8(self.compile(source, *extra))
        return run.returncode, run.stdout

    def test_pool_in_one_memory_matches_separate_memories(self):
        for level in ("-O0", "-O2"):
            for width in ([], ["--wasm-memory64"]):
                with self.subTest(level=level, width=width):
                    flat = self.compile(STACKS, level, *width).read_bytes()
                    self.assertEqual(1, memory_count(flat))
                    expected = self.outcome(STACKS, level, "--portable", *width)
                    self.assertEqual(0, expected[0])
                    self.assertEqual(expected, self.outcome(STACKS, level, *width))

    def test_pool_uses_separate_memories_when_one_is_too_small(self):
        # Every stack must be able to hold what a bank of its own could.
        module = self.compile(STACKS, "--wasm-memory64", "--wasm-max-pages", "262144").read_bytes()
        self.assertGreater(memory_count(module), 1)

    def test_unreachable_functions_and_tables(self):
        needle = (1311768467463790320).to_bytes(8, "little")
        kept = self.compile(INLINED, "-O0").read_bytes()
        module = self.compile(INLINED, "-O2").read_bytes()
        self.assertIn(needle, kept)
        self.assertNotIn(needle, module)
        self.assertIn((22).to_bytes(8, "little"), module)
        self.assertLess(len(module), len(kept))
        for level in ("-O0", "-O1", "-O2"):
            for width in ([], ["--wasm-memory64"]):
                self.assertEqual((0, "37 25 10\n"), self.outcome(INLINED, level, *width))

    def test_bulk_loops_keep_order_bounds_and_length(self):
        expected = self.outcome(BULK, "-O0")
        self.assertNotEqual(0, expected[0])
        self.assertIn("before the bad copy", expected[1])
        for extra in ([], ["--wasm-memory64"], ["--portable"], ["--wasm-outline"], ["--wasm-fixed-regions", "--wasm-max-pages", "2048"]):
            with self.subTest(extra=extra):
                self.assertEqual(expected, self.outcome(BULK, "-O2", *extra))

    def test_outlined_byte_equality_with_a_caller_line(self):
        fixture = ROOT / "tests/fixtures/located_byte_equality.goose"
        for width in ([], ["--wasm-memory64"]):
            with self.subTest(width=width):
                self.assertEqual((0, "truefalsetrue\n"), self.outcome(fixture, "-O2", "--wasm-outline", *width))

    def test_bit_operations_in_recursive_functions_are_instructions(self):
        # i64.const 7, i64.rotl: the helper around it is gone.
        self.assertIn(b"\x42\x07\x89", self.compile(RECURSIVE_BITS, "-O2").read_bytes())
        expected = self.outcome(RECURSIVE_BITS, "-O0")
        self.assertEqual(0, expected[0])
        for extra in (["-O1"], ["-O2"], ["-O2", "--wasm-memory64"]):
            with self.subTest(extra=extra):
                self.assertEqual(expected, self.outcome(RECURSIVE_BITS, *extra))

    def test_nested_functions_that_are_passed_along(self):
        expected = (0, "yyy\nskipped\n0\n10\n20\nskipped\n30\n2\n")
        for level in ("-O0", "-O1", "-O2"):
            for extra in ([], ["--jobs", "1"], ["--wasm-memory64"]):
                with self.subTest(level=level, extra=extra):
                    self.assertEqual(expected, self.outcome(NESTED, level, *extra))


if __name__ == "__main__":
    unittest.main()
