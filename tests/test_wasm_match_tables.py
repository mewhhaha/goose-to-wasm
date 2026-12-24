#!/usr/bin/env python3
"""Tests for the jump tables of match statements over constants in direct Wasm."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from test_wasm_sparse_stacks import COMPILER, NODE_RUNNER, RUST_HOST, compile_wasm, find_wasmtime_python, run_on_engine

PROGRAM = """
enum Shade { A, B, C, D, E, F { x: i64 }, G, H }
fn dense(x: i64) -> i64 {
    match x { 1 => { return 10; }, 2 => { return 23; }, 3 => { return 33; }, 4 => { return 40; }, -5, 6 => { return 56; }, 7 => { return 70; }, _ => { return -1; } }
}
fn wide(x: u64) -> i64 {
    return match x { 0 => 1, 5 => 2, 18446744073709551615 => 3, 1000000 => 4, 1000001 => 5, 1000002 => 6, 1000003 => 7, 9223372036854775808 => 8, _ => 9 };
}
fn low(x: i64) -> i64 {
    return match x { -9223372036854775808 => 1, 9223372036854775807 => 2, -1 => 3, 0 => 4, 1 => 5, 2 => 6, _ => 0 };
}
fn small(x: u8) -> i64 { return match x { 'a' => 1, 'b' => 2, 'e' => 3, 255 => 4, 0 => 5, 254 => 6, _ => 0 }; }
fn bytes(x: i8) -> i64 { return match x { -128 => 1, -127 => 2, -126 => 3, -125 => 4, 127 => 5, 126 => 6, _ => 0 }; }
fn shade(s: Shade) -> i64 { return match s { A => 1, B => 2, C, D => 3, E => 4, F v => v.x, G => 7, H => 8 }; }
fn text(x: i64) -> u8[:] { return match x { 1 => "one", 2 => "two", 3 => "three", 4 => "four", 5 => "five", _ => "many" }; }
fn loops(n: i64) -> i64 {
    var total: i64 = 0;
    for i in 0..n {
        match i % 9 {
            0 => { continue; }, 1 => { total += 1; }, 2 => { total += 20; }, 3 => { if i > 50 { break; } total += 3; },
            4 => { var parts: i64[>..] = []; parts.push(i); total += parts[0]; }, 5 => { total = total * 2 % 1000003; }, _ => { total -= 1; },
        }
    }
    return total;
}
fn missing(x: i64) { match x { 1 => { print("1"); }, 2 => { print("2"); }, 3 => { print("3"); }, 4 => { print("4"); }, 5 => { print("5"); }, _ => {} } }
fn main() {
    for x in -7..10 { print(x, ":", dense(x)); }
    for x in [0 as u64, 1, 5, 6, 18446744073709551615, 18446744073709551614, 999999, 1000000, 1000001, 1000002, 1000003, 1000004, 9223372036854775808, 9223372036854775807] { print(x, ":", wide(x)); }
    for x in [-9223372036854775807 - 1, 9223372036854775807, -9223372036854775807, -2, -1, 0, 1, 2, 3, 9223372036854775806, 4294967296, 4294967297] { print(x, ":", low(x)); }
    for x in 0..256 { let v = small(x as! u8); if v != 0 { print(x, "=", v); } }
    for x in -128..128 { let v = bytes(x as! i8); if v != 0 { print(x, "=", v); } }
    print(shade(Shade.A), shade(Shade.B), shade(Shade.C), shade(Shade.D), shade(Shade.E), shade(Shade.F { x: 42 }), shade(Shade.G), shade(Shade.H));
    for x in 0..8 { print(text(x)); missing(x); }
    print(loops(40)); print(loops(400));
}
"""

EXPECTED = """
-7:-1 -6:-1 -5:56 -4:-1 -3:-1 -2:-1 -1:-1 0:-1 1:10 2:23 3:33 4:40 5:-1 6:56 7:70 8:-1
9:-1 0:1 1:9 5:2 6:9 18446744073709551615:3 18446744073709551614:9 999999:9 1000000:4 1000001:5 1000002:6 1000003:7 1000004:9 9223372036854775808:8 9223372036854775807:9 -9223372036854775808:1
9223372036854775807:2 -9223372036854775807:0 -2:0 -1:3 0:4 1:5 2:6 3:0 9223372036854775806:0 4294967296:0 4294967297:0 0=5 97=1 98=2 101=3 254=6
255=4 -128=1 -127=2 -126=3 -125=4 126=6 127=5 123344278 many one 1 two 2 three 3 four
4 five 5 many many 1017 4386
""".split()


def engines() -> list[str]:
    found = []
    if RUST_HOST.is_file():
        found.append("wasmtime")
    if find_wasmtime_python():
        found.append("py-wasmtime")
    if NODE_RUNNER.is_file():
        found.append("v8")
    return found


class MatchTables(unittest.TestCase):
    def build(self, source: str, opt: str) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "main.goose"
        path.write_text(source)
        wasm = path.with_suffix(".wasm")
        done = compile_wasm(COMPILER, path, wasm, [], opt)
        self.assertEqual(done.returncode, 0, done.stderr)
        return wasm

    def test_dense_split_and_exhaustive(self):
        for opt in "-O0", "-O2":
            wasm = self.build(PROGRAM, opt)
            for engine in engines():
                with self.subTest(engine=engine, opt=opt):
                    ran = run_on_engine(engine, wasm)
                    self.assertEqual((ran.returncode, ran.stdout.split()), (0, EXPECTED), ran.stderr)

    def test_a_table_replaces_comparisons(self):
        arms = " ".join(f"{k * 2} => {{ return {k * 7}; }}," for k in range(40))
        source = "fn pick(x: i64) -> i64 { match x { %s _ => { return -1; } } }\nfn main() { for x in 90 { print(pick(x)); } }\n" % arms
        wasm = self.build(source, "-O2").read_bytes()
        self.assertIn(bytes([0x0E, 0x4F]), wasm, "no br_table with 79 targets")


if __name__ == "__main__":
    unittest.main()
