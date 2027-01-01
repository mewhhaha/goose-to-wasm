#!/usr/bin/env python3
"""Inlined bodies without a Wasm block or copies of their arguments and results."""
from pathlib import Path
import sys
import unittest
import os

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goose_stats
import test_loop_ordinals as ordinal

PROGRAM = """import std;
struct Point { x: i64, y: i64, z: i64 }
struct Tagged { name: u8[4], at: Point, weight: f64 }
enum Shape { Dot, Box { side: i64 }, Line { from: Point } }

inline fn smaller(a: i64, b: i64) -> i64 { if a < b { return a; } return b; }
inline fn sign(x: i64) -> i64 {
    if x < 0 { print("neg"); return -1; }
    if x == 0 { return 0; }
    let twice = x * 2;
    if twice > 100 { return twice; }
    return 1;
}
inline fn both(a: i64, b: i64) -> i64 { if a > 0 && b > 0 { return a + b; } if !(a > 0 || b > 0) { return -7; } return a - b; }
inline fn cleanup(x: i64, log: u8[>..]&) -> i64 {
    defer { log.push('d'); }
    if x > 3 { log.push('a'); return x; }
    { defer { log.push('i'); } if x > 1 { log.push('b'); return -x; } log.push('c'); }
    return 100;
}
inline fn note(x: i64, log: u8[>..]&) {
    defer { log.push('.'); }
    if x == 1 { log.push('1'); return; }
    if x == 2 { log.push('2'); } else { log.push('n'); }
}
inline fn mixed(x: i64, log: u8[>..]&) {
    defer { log.push('|'); }
    if x == 1 { log.push('r'); return; } else { log.push('s'); }
}
inline fn inner(x: i64, log: u8[>..]&) { defer { log.push('d'); } { if x == 1 { return; } }; }
inline fn deeper(x: i64, log: u8[>..]&) {
    defer { log.push('d'); }
    { defer { log.push('e'); } { if x == 1 { log.push('1'); return; } log.push('n'); } }
}
inline fn arms(x: i64, log: u8[>..]&) {
    defer { log.push('k'); }
    if x > 0 { if x == 1 { return; } log.push('m'); } else { log.push('z'); }
}
inline fn folded(x: i64, log: u8[>..]&) { defer { log.push('f'); } { defer { log.push('g'); } if true { return; } }; }
inline fn last(x: i64, log: u8[>..]&) -> i64 {
    defer { log.push('d'); }
    { defer { log.push('e'); } if x == 1 { return 5; } log.push('n'); return 6; }
}
inline fn text(x: i64) -> u8[] {
    if x == 0 { return "zero"; }
    var out: u8[>..] = [];
    out.format("n", x);
    if x > 5 { out.push('!'); return out[..]; }
    return out[..];
}
inline fn pair(x: i64) -> i64, bool { if x > 2 { return x * 2, true; } return x, false; }
inline fn sum(a: i64, b: i64, c: i64) -> i64 { return a * 100 + b * 10 + c; }
inline fn total(xs: i64[:], extra: i64) -> i64 { var t = extra; for x in xs { t += x; } return t; }
inline fn moved(p: Point, by: i64) -> Point { return Point { x: p.x + by, y: p.x, z: p.z }; }
inline fn widen(x: i32) -> i32 { if x > 5 { return x; } return 5; }
fn shape(n: i64) -> Shape { if n == 0 { return Shape.Dot; } if n == 1 { return Shape.Box { side: n * 9 }; } return Shape.Line { from: Point { x: n, y: 2, z: 3 } }; }
fn area(s: Shape) -> i64 { return match s { Dot => 0, Box b => b.side * b.side, Line l => l.from.x + l.from.y + l.from.z }; }
fn grow(xs: i64[>..]&, x: i64) -> i64 { for i in 40 { xs.push(x); } return x; }

fn main() {
    // Exits in tail position, early and nested.
    var sums = 0;
    for i in -2..3 { sums = sums * 31 + sign(i * 30) + smaller(i, smaller(-i, 1)) + both(i, i + 1); }
    print(sums);
    var log: u8[>..] = [];
    for i in 6 { sums += cleanup(i, log); note(i, log); mixed(i, log); }
    print(log, " ", sums);
    var nested: u8[>..] = []; var ends = 0;
    for i in 3 { inner(i, nested); nested.push(' '); deeper(i, nested); nested.push(' '); arms(i, nested); nested.push(' '); folded(i, nested); nested.push(' '); ends = ends * 10 + last(i, nested); nested.push(';'); }
    print(nested, " ", ends);
    for i in 3 { let t = text(i * 4); print(t, t.len); }
    for i in 1..5 { let n, big = pair(i); print(n, big); }

    // Arguments that share the caller's variable, repeated and changed around the call.
    let a = 3; var b = 4;
    print(sum(a, a, b), " ", sum(b, a, a));
    let before = sum(b, b, a); b += 1; let after = sum(b, before, b);
    print(before, " ", after);
    for i in 3 { let once = sum(i, i, a); print(once, " ", sum(once, i, once)); }
    var numbers: i64[>..] = [1, 2, 3];
    let view = numbers[..];
    print(total(view, a), " ", total(view[1..], total(view, 1)));

    // Results kept in the variable, with a conversion and in a loop.
    var last = 0;
    for i in 4 { let w: i64 = widen((i * 3) as! i32); let kept = smaller(w, last + 6); last = kept; print(w, " ", kept); }

    // The loop variable is the counter unless the body changes it.
    for i in 5 { var i2 = i; if i == 2 { continue; } i2 += 10; if i == 4 { break; } print(i, " ", i2); }
    for i, o in 2..5 { print(i, " ", o); }

    // Values and aggregates written with their address on the stack.
    var p = Point { x: 1, y: 2, z: 3 };
    p = moved(p, 10); p = Point { x: p.z, y: p.x, z: p.y };
    print(p);
    var rows: Tagged[>..] = [];
    for i in 3 { rows.push(Tagged { name: "abcd", at: moved(p, i), weight: 0.5 * i }); }
    rows[0] = rows[2]; rows[1].at = rows[0].at; rows[2].at.y = rows[1].at.x + rows[0].at.z;
    print(rows);
    var grid: Point[3] = [p, moved(p, 1), p]; grid[1] = grid[0]; grid[2].x = grid[1].y;
    print(grid);
    for i in 3 { print(area(shape(i))); }
    numbers[1] = grow(numbers, 9); numbers[0] = numbers[numbers.len - 1] + numbers[1];
    print(numbers[0], " ", numbers[1], " ", numbers.len);
}
"""

EXPECTED = """neg
neg
-9504074
cidn.s|cid1.r|bid2.s|bidn.s|adn.s|adn.s| -9503870
d ned zk gf ned;d 1ed k gf ed;d ned mk gf ned; 656
zero4
n42
n8!3
1false
2false
6true
8true
334 433
443 4935
3 303
113 11423
223 22543
9 12
5 5
5 5
6 6
9 9
0 10
1 11
3 13
2 0
3 1
4 2
Point { 3, 11, 1 }
[Tagged { "abcd", Point { 5, 3, 1 }, 1.0 }, Tagged { "abcd", Point { 5, 3, 1 }, 0.5 }, Tagged { "abcd", Point { 5, 6, 1 }, 1.0 }]
[Point { 3, 11, 1 }, Point { 3, 11, 1 }, Point { 11, 11, 1 }]
0
81
7
18 9 43
"""


class InlinedBodies(unittest.TestCase):
    setUp = goose_stats.Compile.setUp
    compile = goose_stats.Compile.compile
    native = goose_stats.Compile.native
    qualify = ordinal.LoopOrdinals.qualify

    def test_exits_arguments_results_and_stores(self):
        self.qualify(PROGRAM, EXPECTED)

    def test_a_small_inlined_body_adds_no_block_or_copy(self):
        # `if` and one read of each argument, where every exit used to branch.
        text = '''fn main() { var t = 0; for i in 9 { t += smaller(i * 7 & 15, 5); } print(t); }
inline fn smaller(a: i64, b: i64) -> i64 { if a < b { return a; } return b; }'''
        inlined, _ = self.compile(2, text=text); size = inlined.stat().st_size
        by_hand, _ = self.compile(2, text='''fn main() { var t = 0; for i in 9 { let a = i * 7 & 15; t += if a < 5 { a } else { 5 }; } print(t); }''')
        self.assertLessEqual(size, by_hand.stat().st_size + 4)


if __name__ == "__main__":
    unittest.main()
