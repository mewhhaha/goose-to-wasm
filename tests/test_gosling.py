#!/usr/bin/env python3
"""`goosew --compiler gosling`: gosling makes the Wasm, and goosew what gosling can't."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOSE = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
ENVIRONMENT = {k: v for k, v in os.environ.items() if k != "GOOSEW_COMPILER"}
PROGRAM = """
struct P { x: f64, n: i64 }
fn main() {
    var ps: P[>..] = []; var bytes: u8[>..] = [];
    for i in 0..200000 { ps.push(P { 0.5, i }); bytes.push((i & 127) as u8); }
    var sum = 0; for p in ps { sum += p.n; }
    print(sum, " ", bytes.len, " ", ps[7].x);
}
"""
RESULT = "19999900000 200000 0.5\n"
# What a loop leaves in a variable, numbers read and written in pieces, and
# indexes that comparisons around them allow.
PIECES = """
import binary;
recursive fn go(n: i64, a: i64[:]) -> i64 {
    var names = 0; var i = 0; loop { names++; i += 2; if i > n { break; } print(names); }
    let b = a[0]; let c = a[1]; let d = a[2]; let e = a[3]; print(b, c, d, e); print(b * c, d * e);
    if names > 1 { print("many"); } if names != 1 { return names; } if n > 100 { return go(n - 1, a); } return b + c + d + e;
}
fn loops() { let a = [3, 4, 5, 6]; print(go(1, a), " ", go(4, a)); }
fn big(b: u8[:], x: u32) { b[0] = (x >> 24) as! u8; b[1] = (x >> 16) as! u8; b[2] = (x >> 8) as! u8; b[3] = x as! u8; }
fn little(b: u8[:], x: u32) { b[0] = x as! u8; b[1] = (x >> 8) as! u8; b[2] = (x >> 16) as! u8; b[3] = (x >> 24) as! u8; }
fn mixed(b: u8[:], x: u32) { b[0] = x as! u8; b[1] = (x >> 8) as! u8; b[3] = (x >> 16) as! u8; b[2] = (x >> 24) as! u8; }
fn between(b: u8[:], x: u32) -> i64 { b[0] = x as! u8; let p = b[1] as i64; b[1] = (x >> 8) as! u8; b[2] = (x >> 16) as! u8; let q = b[3] as i64; b[3] = (x >> 24) as! u8; return p * 1000 + q; }
fn changed(b: u8[:]) -> u32 { let p = b[0] as u32; b[0] = 7; return p | (b[1] as u32) << 8 | (b[2] as u32) << 16 | (b[3] as u32) << 24; }
fn total(b: u8[:]) -> u64 { var i: i64 = 0; var s: u64 = 0; while i + 4 <= b.len { s = s * 31 + binary::u32be(b, i) + b[i + 3]; i += 3; } return s; }
fn main() {
    loops();
    var s: u8[16] = [0; 16]; for i in 16 { s[i] = (i * 37 + 129) as! u8; }
    for i in [0, 3, 8] { print(binary::u32le(s, i), " ", binary::u32be(s, i), " ", binary::u64le(s, i), " ", binary::u64be(s, i)); }
    big(s, 0x12345678); little(s[3..], 0x92345678); print(binary::u64be(s, 0));
    big(s[8..12], 0xf2345678); big(s[12..], 0x90abcdef); print(binary::u64le(s, 8));
    mixed(s[2..], 0x98765432); print(between(s[5..], 0xa1b2c3d4), " ", changed(s), " ", total(s), " ", binary::u64be(s, 0));
    let shifted: u32 = (7 << 31) / 10; print(shifted);
}
"""
# Jumps to one of many cases: `match`, `if` after `if`, and with names, ranges,
# numbers far away, and cases that can't happen.
# Arguments of parameters without a type: references stay references, all else of
# a fixed size is a copy. And `self` in a global, bytes from outside, overloads.
GIVEN = """
enum Choice { Red, Green }
enum Mark { At { x: i64 }, None }
struct Point { x: i64, y: i32 }
struct Shape { at: Point, kind: u8, sides: i64[3] }
struct Pack { shape: Shape, n: i64, list: i64[>..] }
struct Row { id: i64, me: Row&<u32> }
struct Flags { a: i64, on: bool, all: bool[3], choice: Choice, mark: Mark }
var shape = Shape { Point { 1, 1 }, 2, [1, 2, 3] };
var pack = Pack { Shape { Point { 1, 1 }, 2, [1, 2, 3] }, 5, [1] };
var row = Row { 7, self };
fn add(x) { x += 1; }
fn same(x, y: const i64&) -> bool { x .== y }
fn move(p) { shape.at.x += 7; p.at.x += 50; print(p.at.x, " ", shape.at.x); }
fn grow(p) { p.n += 50; p.list.push(4); }
fn mark(p) { p[0] = 78; print(p[0]); }
fn str(x: f32) -> u8[:] { "own" }
fn scale(s: Mark, k: f32) -> u8[:] { "whole" }
fn scale(s: Mark.At, k: i64) -> u8[:] { "at" }
fn scale(s: Mark.None, k: i64) -> u8[:] { "none" }
fn main() {
    var n = 300; let e = &n; add(e); add(&n); print(n, same(e, n), same(n, n));
    move(shape); move(&shape); let r = &shape; move(r); print(shape);
    grow(pack); grow(&pack); print(pack); var four: i64[4] = [1, 2, 3, 4]; mark(four); print(four); mark(&four); print(four);
    print(row.me.id, row.me == row);
    let maybe: i64[>..]&? = pack.list; maybe.assert(); maybe.push(9); print(pack.list);
    print(str(pack.n)); let f: f32 = 1.5; print(str(f)); let m: Mark = Mark.At { 3 }; print(scale(m, 2), scale(Mark.None, 2));
    let flags: Flags[>..] = [Flags { 1, true, [false, true, false], Choice.Green, Mark.At { 5 } }, Flags { 2, false, [true, true, true], Choice.Red, Mark.None }];
    var image = to_bytes(flags); let back, fine = from_bytes<Flags[>..]>(image); print(back, fine);
    for i in image.len { let old = image[i]; image[i] = 2; let bad, ok = from_bytes<Flags[>..]>(image); if !ok { print(i, " ", bad.len); } image[i] = old; }
    let long: u8[3] = [130, 0, 1]; let few, ok = from_bytes<u8[>..]>(long); print(few.len, ok);
}
"""
CASES = """
enum Shape { Dot, Line { n: i64 }, Box { w: i64, h: i64 }, Ring, Star, Blob { k: u8 } }
let FOUR: i64 = 4;
fn size(s: const Shape&) -> i64 { return match s { Dot => 1, Line p => p.n, Box p => p.w * p.h, Ring, Star => 7, Blob p => p.k }; }
recursive fn pick(x: i64, t: i64) -> i64 {
    let a = match x { 0 => 10, 1, 2 => 20, 3..7 => 30 + x, 9 => { if t > 0 { return pick(x - 1, t - 1); } 5 }, 12 => 60, _ => -1 };
    var b = 0; if x == -2 { b = 1; } else if x == 1 || x == 3 { b = 2; } else if x == FOUR { b = 3; } else if x == 8 { b = 4; } else { b = x & 15; }
    for i in 3 { if x == 0 { continue; } if x == 1 { b += i; break; } if x == 2 { b += 100; continue; } if x == 5 || x == 6 { return b; } b += 1000; }
    let low = (x & 3) + 1; if low == 9 { b = 0; } else if low == 1 { b += 1; } else if low == 2 { b += 2; } else if low == 3 || low == 7 { b += 3; }
    return a * 100000 + b;
}
fn letters(c: u8) -> i64 { match c { 'a' => { return 1; }, 'b' => { return 2; }, 'x'..'z' => { return 3; }, '0' => { return 4; }, 255 => { return 5; }, _ => {} } return 0; }
fn main() {
    let shapes: Shape[6] = [Shape.Dot {}, Shape.Line { 3 }, Shape.Box { 4, 5 }, Shape.Ring {}, Shape.Star {}, Shape.Blob { 9 }]; for &s in shapes { print(size(s)); }
    for x in -4..15 { print(x, " ", pick(x, 2)); } for x in [1 << 32, 1 << 40 | 3, -0x7fffffffffffffff] { print(pick(x, 0)); }
    for c in "abcwxyz0_" { print(letters(c)); } print(letters(255), letters(0));
}
"""
WARNINGS = """
struct Held { to: i64& }
fn half(x: f64) -> f64 { return x / 2.0; }
fn never(small: u8) -> bool { return small > 255; }
extern "gs_exit" fn leave(code: i32);
deprecated "use `as`" fn wider(x: u8) -> i64 { return x as i64; }
fn main() {
    let a: u8 = 4; var b: i64 = a as i64; let c = a as i64 + wider(a);
    let held = Held { &b }; print(held.to as i64, half(c as f64), b as i64);
    if a >= 0 { print(never(a)); } else { leave(1); }
}
"""
# Arrays of texts and of structs with arrays, arithmetic on whole structs, and
# arrays that are made while a global gets its value.
OWNED = """
struct Row { name: u8[], n: i64, tags: i64[] }
struct V { x: i64, y: i64, z: i64[2] }
struct F { a: f64, b: f64 }
enum Word { Text { s: u8[], k: i64 }, Point { at: V }, None }
var names: u8[][>..] = ["one", "two words"];
var rows: Row[>..] = [Row { "first", 1, [1, 2] }];
var words: Word..[>..] = [Word.None];
var v = V { 1, 2, [3, 4] };
let found = block { var some: i64[>..] = []; var more: i64[>..] = []; for i in 5 { some.push(i); more.push(i * 10); } some[3] + more[4] };
let image: u8[varint] = pair("ab");
let again: u8[varint] = pair("cde");
fn pair(s: const u8[:]) -> u8[] { return str(s, s); }
fn letters(first: i64, n: i64) -> u8[] { var out: u8[>..] = []; for i in n { out.push((97 + (first + i & 15)) as u8); } return out; }
fn add(to: u8[][>..]&, n: i64) { for i in n { to.push(letters(i + n, n)); } }
fn two(long: bool) -> u8[][>..] { var out: u8[][>..] = []; out.push("x"); if long { out.push(letters(5, 40)); } return out; }
fn main() {
    names.push("three"); add(names, 3); print(names); print(names.len);
    rows.push(Row { letters(2, 4), 7, [5] }); rows.push(Row { name: "last", .. }); for r in rows { print(r.name, r.n, r.tags.len); } print(rows);
    words.push(Word.Text { "a text", 4 }); words.push(Word.Point { v * 2 }); print(words);
    names = two(true); names.push("y"); print(names); names.clear(); add(names, 2); print(names);
    v += V { 1, 1, [1, 1] }; v = -(v * 3 - v); print(v, F { 0.5, 2.0 } * F { 3.0, 0.25 } * 0.5); var three: i64[3] = [1, 2, 3]; three *= 2; print(three + [1, 1, 1]);
    print(found, image, again); print("done");
}
"""
# Returns to functions further out, and functions inside functions.
INNER = """
import exception;
struct Failed { code: i64 }
fn risky(n: i64) -> i64 { if n > 2 { exception::throw(Failed { n * 10 }); } return n; }
fn guarded(n: i64) -> i64 { var out = 0; fn body() { out = risky(n) + 1; } fn caught(e: Failed) { out = -e.code; } exception::try<Failed>(body, caught) { print("finally ", n); }; return out; }
recursive fn apply(n: i64, f: fn(i64) -> i64) -> i64 { if n > 90 { return apply(n - 90, f); } return f(n) + f(n + 1); }
fn search(a: i64[:], wanted: i64) -> i64 {
    fn look(from: i64) { for i in from..a.len { if a[i] == wanted { return i from search; } } }
    look(1); look(0); return -1;
}
fn count(n: i64) -> i64 {
    var steps = 0;
    recursive fn even(k: i64) -> bool { steps++; if k == 0 { return true; } return odd(k - 1); }
    recursive fn odd(k: i64) -> bool { steps++; if k == 0 { return false; } return even(k - 1); }
    fn larger<T>(a: T, b: T) -> T { if a > b { a } else { b } }
    return larger(steps, if even(n) { steps } else { -steps });
}
fn main() {
    for i in 5 { print(guarded(i)); }
    var offset = 3; fn more(x: i64) -> i64 { return x * 2 + offset; } print(apply(4, more));
    print(search([4, 5, 6], 6), search([4, 5, 6], 4), search([4, 5, 6], 9));
    print(count(4), count(3)); var late = []; late.push("a"); late.push("bc"); print(late);
}
"""
# One of several places as an argument, results that go to an array that the
# function pushes to, and a `return` in a block.
CHOSEN = """
import os;
struct Node { v: i64, w: i64 }
enum Item { One { a: i64 }, Two { at: Node, f: f64 }, None }
var items: Item[>..] = [Item.None, Item.One { 1 }];
var many: i64[>..] = [1, 2]; var few: i64[>..] = [3];
fn put(to: i64&, n: i64) { to = n; }
fn add<T>(to: T[>..]&, x: T) { to.push(x); }
fn set<F>(n: i64) { F(n); }
fn same(e: Item) -> Item { e }
// Long enough to stay a function of its own, and it pushes to the array that its result goes to.
fn grown(n: i64) -> Item {
    for i in n { let next = same(Item.Two { Node { i, n }, 2.0 }); items.push(next); }
    for i in n { if items[i].same(items[i + 1]) { items.push(Item.One { i }); } }
    return Item.One { items.len };
}
fn same(a: Item, b: Item) -> bool { match a { One => match b { One => true, _ => false }, _ => false } }
// A `return` in a block leaves the function that the block is written in.
fn first() -> i64 { fn with<Body>() { Body(); print("after"); } with() { return 23; }; return 0; }
fn second(stop: bool) -> i64 {
    fn outer<A>() { A(); print("a"); }
    fn inner<B>() -> i64 { outer() { B(); return 5; }; return 6; }
    let x = inner() { print("in"); }; let y = inner() { if stop { return 77; } }; return x + y;
}
fn main() {
    for c in [true, false] {
        var a = 1; var b = 2; put(if c { a } else { b }, 9); print(a, b); add(if c { many } else { few }, 7); print(many, few);
        set(4) { n => put(match a { 1 => a, _ => b }, n); }; print(a, b); put({ b }, 60); print(a, b);
    }
    items.push(grown(3)); print(items); print(first(), second(false), second(true)); assert(trim_memory()); print("end");
}
"""
# A handle of a pool stays a reference in a variable.
HANDLES = """
import slot_pool;
struct Node { v: i64, w: i64 }
var pool = slot_pool<Node> {};
fn once<F>() -> i64 { F(); return 1; }
fn handles() {
    let h = pool.take(Node { 7, 1 }); h.w = 5; print(h.v, pool.items[0].w); once() { pool.release(h); };
    let g = pool.take(Node { 8, 2 }); print(pool.free_slots.len, pool.items.len); pool.release(g) { print(it.v); }; print(pool.free_slots.len);
}
fn main() { handles(); }
"""
# What a coroutine keeps, and where it goes on, in blocks, loops and matches.
COROUTINE = """
struct P { x: i64, y: i32 }
enum E { A { a: i64 }, B { p: P, n: i64 }, C }
struct Shown { n: i64, text: u8[..8] }
enum Answer { More, Stop { at: i64 } }
coro fn numbers(n: i64) yield i64 { for i in n { yield i; } }
coro fn nested(e: E, var k: i64) -> i64, P yield Shown {
    let all = [3, 1, 2];
    match e {
        A a => { for x, i in all { if x == 1 { yield Shown { a.a, "one" }; } else { k += x; yield Shown { k * 10 + i, "more" }; } } },
        B b => { let mine = P { k, 7 }; var w = 0; while w < 2 { w += 1; yield Shown { b.n + w + mine.x, "b" }; } return w, mine; },
        C => { let t: u8[..8] = "c"; yield Shown { 0, t }; print(t); },
    }
    return k, P { k, 2 };
}
coro fn asked(n: i64) -> i64 yield i64 resume Answer {
    var sum = 0;
    loop { let a = yield sum; match a { More => { sum += n; }, Stop s => { return sum * 100 + s.at; } } }
}
coro fn inner(n: i64) -> i64 yield i64 { for i in n { yield i * i; } n }
coro fn outer(n: i64) yield i64 { for i in n { let r = inner(i); yield -r; } }
fn main() {
    var c = numbers { 3 };
    loop { let n, more = resume(c); if !more { break; } print(n); }
    let es: E[3] = [E.A { 4 }, E.B { P { 1, 2 }, 30 }, E.C]; for e in es {
        var f = nested { e, 5 };
        loop { let it, more = resume(f); if !more { break; } print(it.n, " ", it.text); }
        let k, p = result(f); print(k, p);
    }
    var a = asked { 6 }; var sum, more = resume(a, Answer.More);
    for i in 4 { sum, more = resume(a, if i < 3 { Answer.More } else { Answer.Stop { i } }); print(sum, more); }
    print(result(a));
    var o = outer { 4 }; var shown: i64[>..] = []; loop { let n, more = resume(o); if !more { break; } shown.push(n); } print(shown);
    var many: numbers[>..] = [numbers { 2 }, numbers { 5 }]; for i in 2 { resume(many[i]); } let n, _ = resume(many[1]); print(n);
}
"""
# Values with distances that functions, lists and bytes give, and references
# that stay good: to an array with a limit, and below a length that comes back.
DISTANCES = """
struct Node { id: i64, next: Node&<u32>?, links: (Node&<u32>?)[..2] }
fn make(id: i64, next: Node&?) -> Node { Node { id, next, [next, null] } }
fn either(id: i64, next: Node&?) -> Node { if id % 2 == 0 { return make(id, next); } Node { id, next, [next] } }
fn two(id: i64, next: Node&?) -> Node, i64 { return make(id, next), id; }
fn given<F>(ns: Node[>..]&, i: i64) { ns[i] = F(); }
fn show(ns: Node[>..]&) { for &n in ns { let next = n.next; print(n.id, " ", if next { index_of(ns, next) } else { -1 }, " ", n.links.len, " ", n.links[0] .== n.next); } }
fn above(a: i64[>..<]&) -> i64 { let mark = a.len; a.push(7); print(mark); a.resize(mark); a.len }
fn main() {
    var ns: Node[>..] = [];
    ns.push(make(1, null)); ns.push(either(2, ns[0])); ns.push(either(3, ns[1])); ns.push(two(4, ns[2]));
    given(ns, 1) { make(5, ns[3]) }; ns[0] = make(6, ns[2]);
    show(ns); print(ns[0].links == ns[1].links);
    let room: i64[..4] = [1, 2, 3]; var cut = room; let last .= cut[2]; cut.resize(1); print(last, cut.len);
    var a: i64[>..<] = [1, 2]; let part = a[0..]; print(above(a), part[1]);
}
"""
# goosew copies the bytes of these, so that their distances lead elsewhere.
COPIED = """
struct Node { id: i64, next: Node&<u32>? }
struct Row { nodes: Node[3], first: Node&<u32>? }
fn row(id: i64) -> Row { var r = Row { [Node { id, null }, Node { id + 1, null }, Node { id + 2, null }], null }; r.nodes[2].next .= r.nodes[0]; r.first .= r.nodes[1]; r }
fn place(r: Row&, n: Node&?) -> i64 { if n { index_of(r.nodes, n) } else { -1 } }
fn show(r: Row&) { print(place(r, r.nodes[2].next), " ", place(r, r.first), " ", r.nodes[0].id); }
// The list's own array moves too, and what leads into that comes after it.
struct Doc { first: Node&<u32>?, name: u8[], nodes: Node[], last: Node&<u32>? }
fn doc(n: i64) -> Doc { var ns: Node[>..] = []; for i in n { ns.push(Node { i, null }); } var d = Doc { null, "doc", ns, null }; for i in 1..n { d.nodes[i].next .= d.nodes[i - 1]; } d.first .= d.nodes[0]; d.last .= d.nodes[n - 1]; d }
fn show_doc(d: Doc&) { var c = d.last; while c { print(d.name, c.id, " ", index_of(d.nodes, c)); c = c.next; } let f = d.first; if f { print(index_of(d.nodes, f)); } }
fn more(xs: i64[..8]&) -> i64[2] { [xs.len, 9] }
fn main() {
    var ns: Node[>..] = [Node { 1, null }]; ns.append([Node { 2, ns[0] }, Node { 3, ns[0] }]); ns.append([Node { 4, ns[2] }; 2]);
    for &n in ns { let next = n.next; print(n.id, " ", if next { index_of(ns, next) } else { -1 }); }
    let one = row(10); let two = one; show(two); var rows: Row[>..] = [one, row(20)]; rows.push(rows[1]); rows[0] = rows[2]; for &r in rows { show(r); }
   
    let list = doc(3); show_doc(list); let other = list; show_doc(other);
    var xs: i64[..8] = [1]; append(xs, more(xs)); print(xs);
}
"""
FAR_TEXT = """\
fn g<T>(x: T, n: i64) -> T { walk(n); print("g normal exit ", n); print("g normal exit ", n + 1); return x; }
recursive fn walk(n: i64) { if n == 5 { return "five" from g; } if n > 5 { walk(n - 1); } }
fn main() { print(g("x", 5)); print(g("y", 9)); print(g("z", 1)); }
"""
COPIED_OUTPUT = """\
1 -1
2 0
3 0
4 2
4 2
0 1 10
0 1 20
0 1 20
0 1 20
doc2 2
doc1 1
doc0 0
0
doc2 2
doc1 1
doc0 0
0
[1, 1, 9]
"""
BYTES = """
struct Node { id: i32, on: bool, next: Node&<u32>?, xs: i16[2] }
fn main() {
    var ns: Node[>..] = []; for i in 3 { ns.push(Node { i as! i32, i == 1, null, [1, 2] }); } ns[0].next .= ns[2]; ns[2].next .= ns[1];
    let image = to_bytes(ns); let back, ok = from_bytes<Node[>..]>(image); let next = back[0].next; print(ok, back.len, if next { index_of(back, next) } else { -1 });
    var good = 0; for i in image.len { for bit in 8 { var other = copy(image); other[i] = other[i] ^ ((1 as u8) << bit); let _, fine = from_bytes<Node[>..]>(other); if fine { good += 1; } } } print(good);
}
"""
# What can't go wrong by its type: indexes of one array, functions without checks
# when they run, values that are given away once. And calls in the order of the fields,
# the least numbers divided by -1, two coroutines of one generic function.
CHECKED = """
struct Node { value: i64 }
struct Short { size: varint }
var nodes: Node[>..] = [];
type Id = u32 in nodes;
var parents: Id[>..] = [];
var shorts: Short[>..] = [];
checkfree fn total(ids: const Id[:]) -> i64 { var n = 0; for id in ids { n += nodes[id].value; } return n; }
checkfree fn sum(xs: const i64[:]) -> i64 { var s = 0; var i = 0; while i < xs.len { s += xs[i]; i += 1; } for x in xs { s += x; } return s; }
checkfree fn first(a: i64[4]) -> i64 { return a[1]; }
struct Buffer { n: i64 }
struct Holder { id: i64, a: linear Buffer?, b: linear Buffer? }
var buffers: Buffer[>..] = [];
trusted fn make(n: i64) -> linear Buffer& { return buffers.push(Buffer { n }); }
trusted fn drop(b: linear Buffer&) { print("drop ", b.n); }
fn done(b: linear Buffer?) { if b { drop(b); } }
fn hold(h: Holder&, n: i64) { done(replace(h.a, make(n))); }
fn handles() { var h = Holder { id: 1, a: make(1), b: null }; hold(h, 2); done(take(h.a)); done(take(h.b)); }
coro fn count<T>(n: T) yield T { var i: T = 0; while i < n { yield i; i += 1; } }
var effects = 0;
fn effect() -> i64 { effects += 1; return effects; }
struct Ordered { a: i64, b: i64 = effect(), c: i64 }
fn least(a: i32) -> i32 { return a / -1; }
fn bytes(a: i8, b: i8) -> i8 { return a / b; }
fn main() {
    for i in 5 { nodes.push(Node { i * 10 }); parents.push((i / 2) as Id); shorts.push(Short { i * 300 }); }
    for id in nodes.len as u32 upto nodes { print(nodes[id].value, " ", nodes[parents[id as i64]].value); } print(total(parents)); for short in shorts { print(short.size); }
    let second = 1 as Id; for id in second..nodes.len as u32 upto nodes { print(id as i64); }
    print(sum([1, 2, 3]), first([4, 5, 6, 7]));
    handles(); let o = Ordered { a: effect(), c: 7 }; print(o.a, o.b, o.c);
    print(least(-2147483648), " ", bytes(-128, -1));
    var small = count<i32> { 3 }; var big = count<i64> { 4 }; var s = 0; loop { let x, more = resume(small); if !more { break; } s += x; } loop { let x, more = resume(big); if !more { break; } s += x; } print(s);
}
"""
# Structs with arrays in them that start as nothing, and are filled elsewhere.
NOTHING = """
struct Tail { n: i64, items: i64[>..] }
struct Owner { n: i64, tail: Tail }
fn fill(t: Tail&) { for i in 400 { t.items.push(-i); } }
recursive fn later(t: Tail&, n: i64) { if n > 0 { later(t, n - 1); return; } fill(t); }
var kept: i64[300] = [7; 300];
fn main() {
    var w = Owner { n: 3, .. }; later(w.tail, 3); var v = Owner { n: 1, .. }; later(v.tail, 2);
    print(kept[0], " ", kept[100], " ", kept[299], " ", w.tail.items.len, w.tail.items[9], v.tail.items[399]);
}
"""
# It changes a `let`, which gosling counts as the constant that it was.
# Equal texts at different places, in structs and enums that are held in variables.
SAME = """
struct K { s: const u8[:] }
struct J { a: i64, k: K, t: const i64[:] }
struct R { p: i64?, n: i64 }
enum V { Nil, S { s: const u8[:] }, P { a: i64, b: i64 }, D { j: J } }
fn main() -> i32 {
    var x: u8[>..] = []; x.append("ab"); var y: u8[>..] = []; y.append("ab");
    let n: i64[>..] = [1, 2]; let m: i64[>..] = [1, 2]; let o: i64[>..] = [1, 3];
    print(K { x } == K { y }, " ", K { x } != K { y }, " ", K { x } == K { y[1..] });
    print(J { 1, K { x }, n } == J { 1, K { y }, m }, " ", J { 1, K { x }, n } == J { 1, K { y }, o });
    print(V.S { s: x } == V.S { s: y }, " ", V.S { s: x } == V.Nil, " ", V.P { 1, 2 } == V.P { 1, 2 });
    print(V.D { J { 1, K { x }, n } } == V.D { J { 1, K { y }, m } }, " ", V.D { J { 1, K { x }, n } } != V.D { J { 1, K { y }, o } });
    var c = 5; var d = 5; print(R { c, 1 } == R { d, 1 }, " ", R { c, 1 } == R { c, 1 }, " ", R { null, 1 } == R { null, 1 });
    7
}
"""
# A parameter without a type that is given a reference is that reference, in a
# block that runs in place and in one that a recursive function calls.
HANDED = """
struct S { a: i64, b: i64 }
fn it1<F>(r: i64&) { F(r); print("it ", r); }
fn tw<T,F>(r: T&) { F(r); F(r); }
fn nest<F>(r: i64&) { tw(r) { v => F(v); }; print("nest ", r); }
fn order<F>(r: i64&) { F(r, r); print("two ", r); }
fn rest<F>(r: i64&, k: i64) { F(r, r + 1); F(k, r); print("mixed ", r); }
fn rec<F>(r: i64&, n: i64) { F(r); if n > 0 { rec<F>(r, n - 1); } }
fn grow<F>(l: i64[>..]&) { var i = 0; while i < l.len { F(l[i]); i += 1; } }
fn wr<F>(s: S&) { F(s); s.a += 1; F(s); }
fn main() {
    var a = 0; it1(a) { it += 5; };
    nest(a) { v => v += 1; };
    order(a) { v, w => v += 1; w += 1; print(v, " ", w); };
    var s = S { 1, 2 }; wr(s) { s => s.b += s.a; }; print(s.b);
    wr(s) { q: S => print(q.a + q.b); };
}
"""
HANDED_ON = """
recursive fn rec<F>(r: i64&, n: i64) { F(r); tw(r) { v => F(v); }; if n > 0 { rec<F>(r, n - 1); } }
recursive fn all<F>(l: i64[>..]&, i: i64) { if i < l.len { F(l[i], i); all<F>(l, i + 1); } }
fn tw<T,F>(r: T&) { F(r); F(r); }
fn it1<F>(r: i64&) { rec(r, 2) { v => r += 1; F(v); }; }
fn main() { var a = 1; rec(a, 4) { v => v += 2; }; print(a); it1(a) { v => v += 100; }; print(a); var l: i64[>..] = [1, 2]; all(l, 0) { v, i => print(v + i); }; rec(l[1], 1) { v => v += 2; }; print(l); rec(a, 1) { it += 2; }; print(a); 
 tw(a) { var v => v += 1; print(v); }; print(a); }
"""
# `main` may return anything, also what is held in memory. Nobody looks at it.
LEFT = """
struct B { a: i64[4] }
fn main() -> u8[>..], B, f64 { var s: u8[>..] = []; s.append("hi"); print(s); return s, B { [1, 2, 3, 4] }, 2.0; }
"""
CHANGED = "let K: i64 = 3;\nfn change(x: i64&) { x = -1; }\nfn main() { change(K); print(K); }\n"
# The bytes of elements that have arrays with a length, varints, pads and links.
IMAGES = """
struct Row { text: u8[u8], n: i64 }
struct Few { some: i32[..3] }
struct Num { n: varint, pad, k: i32 }
enum Each { Long { n: i64 }, None }
struct Node { v: u8, next: Node&<u16>?, text: u8[..4] }
fn say(b: const u8[:]) { var s: u8[>..] = []; for x in b { s.format(x, " "); } print(s); }
fn main() {
    var rows: Row[>..] = [Row { text: "hi", n: 9 }, Row { text: "", n: -1 }]; say(rows.to_bytes()); let back, fine = from_bytes<Row[>..]>(rows.to_bytes()); print(fine, back == rows);
    var few: Few[>..] = [Few { some: [5] }]; say(few.to_bytes()); var nums: Num[>..] = [Num { n: 300, k: 7 }, Num { n: -1, k: 8 }]; say(nums.to_bytes());
    var each: Each..[>..] = [Each.None, Each.Long { n: 1 }, Each.None]; say(each.to_bytes()); let some, good = from_bytes<Each..[>..]>(each.to_bytes()); print(good, some.len);
    var nodes: Node[>..] = [Node { v: 1, next: null, text: "abc" }]; nodes.push(Node { v: 2, next: nodes[0], text: "d" }); say(nodes.to_bytes()); let all, whole = from_bytes<Node[>..]>(nodes.to_bytes()); let first = all[1].next; print(whole, if first { first.text } else { "none" });
    say("plain".to_bytes()[1..]); let none, bad = from_bytes<Row[>..]>(rows.to_bytes()[..5]); print(bad, none.len);
}
"""
IMAGES_SAY = """20 2 104 105 9 0 0 0 0 0 0 0 0 255 255 255 255 255 255 255 255 
truetrue
13 1 5 0 0 0 0 0 0 0 0 0 0 0 
11 216 4 7 0 0 0 1 8 0 0 0 
11 1 0 1 0 0 0 0 0 0 0 1 
true3
16 1 0 0 3 97 98 99 0 2 247 255 1 100 0 0 0 
trueabc
112 108 97 105 110 
false0
"""
# Casts that say what is clear without them, and others that look like these.
CASTS = """
struct S { b: u8, c: u32 }
fn one(x: u8) -> u64 { return 7 as u64; }
fn many(x: const u8[:]) -> i64 { return x.len; }
fn arr(x: u8[3]) {}
fn two(x: u8) {}
fn two(x: u32) {}
fn gen<T>(x: T, y: T) {}
fn out(o: u8[>..]&, x: const u8[:]) { o.append(x); }
var g: u8 = 3 as u8;
fn program(w: u8) {

    one(2 as u8);
    many([3 as u8, 4]);
    arr([5 as u8, 4, 3]);
    let s = S { 6 as u8, 7 as u32 };
    var l: u64 = 9; l = (l << 1) | (if w == 1 { 10 as u64 } else { 0 });
    l = l + 11 as u64;
    l = 12 as u64 + l;
    l += 13 as u64;
    let q: u8[2] = [14 as u8, 15];
    var o: u8[>..] = []; out(o, [16 as u8, 17]); o.push(18 as u8); o.append([19 as u8, 3]);
    if l == 20 as u64 { print(21 as u8); }
    let z: u64 = if w == 1 { 22 as u64 } else { 23 as u64 };
    let m: u64 = match w { 1 => 24 as u64, _ => 25 };
    let big = if w == 0 { 26 as u64 } else { l };
    let k = if w == 0 { 0xffffffffffffffff as u64 } else { l }; l = (l << 1) | (if w == 3 { 1 as u64 } else { 0 }); let k2 = match w { 0 => 5 as u64, _ => l };
    two(27 as u8); gen(l, 28 as u64);
    let sh = l >> 30 as u64; let neg = l & ~(31 as u64); 
    let r: u8[>..] = [32 as u8, 1];
    print(z, m, big, s.b, q.len, sh, neg, r.len, g);
}
fn mark(key: u64, w: u8) -> u64 {
    let k = if key == 0 { 0xffffffffffffffff as u64 } else { key };
    let m = match w { 0 => 5 as u64, _ => key };
    let j = if w == 2 { 6 as u64 } else if w == 3 { 8 as u64 } else { key };
    return k + m + j;
}
fn main() { program(1); print(mark(2, 3)); }
"""
# A name that a namespace has too, with other parameters, and fields out of order whose
# values only look at something, in a long function.
NAMED = """
import std;
import inner;
struct Sizes { first: i64, last: i64, kind: i64 }
var xs: i64[>..] = [1, 7, 3, 7, 2];
fn looked() -> i64 {
    let from = 1;
    let first = if from < xs.len { from } else { 0 }; let second = if first + 1 < xs.len { first + 1 } else { 0 };
    let third = if second + 1 < xs.len { second + 1 } else { 0 }; let fourth = if third + 1 < xs.len { third + 1 } else { 0 };
    let low = xs[first] * 2 + xs[second]; let high = xs[third] * 3 - xs[fourth]; let most = if low > high { low } else { high };
    return if most == low { most * 2 + first } else if most == high && high > 3 { most * 3 - third } else { most };
}
fn main() {
    let s = Sizes { kind: 3, last: looked(), first: looked() + 1 };
    print(s.first, " ", s.last, " ", s.kind); var set = inner::Set { members: [1, 5] };
    print(inner::contains(set, 5, true), " ", inner::contains(set, 1, true));
}
"""
INNER_FILE = """
namespace inner;
import std;
struct Set { members: i64[>..] }
fn contains(s: Set&, x: i64, twice: bool) -> bool { return (!twice || x > 1) && s.members.contains(x); }
"""
# Called from C. Its header and its runtime can be files of their own.
EXPORTS = """
struct P { x: i32, y: f64 }
var total: i64 = 5;
export fn add(a: i32, b: i64) -> i64 { total += b; return a + total; }
export fn sum(s: const u8[:]) -> u64 { var n: u64 = 0; for b in s { n += b; } return n; }
export fn twice(v: P) -> P { return P { v.x + 1, v.y * 2.0 }; }
export fn grow(out: i32[:], n: i64) { for i in 0..n { out[i] = i as! i32; } }
export fn change(v: P&) { v.x = 9; }
export fn tail(out: u8[:]) -> const u8[:] { return out[1..]; }
"""
HOST = """
#include "program.h"
#include <stdio.h>
int main(int c, char **v) {
    uint8_t b[4] = {1, 2, 3, 250}; gs_slice s = {b, 4}; P q = {4, 2.5}; int32_t g[5]; int64_t n;
    goose_init(c, v); printf("%d\\n", (int)add(-3, 10)); printf("%d\\n", (int)sum(s)); q = twice(q); printf("%d %g\\n", q.x, q.y);
    grow((gs_slice){g, 5}, 5); change(&q); printf("%d %d %d\\n", g[0], g[4], q.x);
    const uint8_t *t = tail(s, &n); printf("%d %d\\n", (int)n, t[2]); goose_exit();
    goose_init(c, v); printf("%d\\n", (int)add(0, 1)); goose_exit(); return 0;
}
"""
HOST_OUTPUT = "12\n256\n5 5\n0 4 9\n3 250\n6\n"
# An address is one in C, and a number that looks like one isn't.
NUMBERS = """
var wrong = 0;
fn signed(n: i64, d: i64, all: i64[:]) -> i64 {
    var s = 0;
    for i in n {
        var q = i * 7919 - 50000; q /= d; var r = i * 104729 - 50000; r %= d;
        if q != (i * 7919 - 50000) / all[0] || r != (i * 104729 - 50000) % all[0] { wrong++; }
        s = s * 31 + q + r;
    }
    return s;
}
fn mixed(to: u64[:], from: const u64[:], n: i64) { for i in n { to[i * 2] = from[i] ^ 5; to[i * 2 + 1] = to[i * 2] + from[n - 1 - i]; } }
fn main() {
    for d in [1, 7, -7, 1000] { var all: i64[>..] = []; all.push(d); print(signed(30, d, all)); } print(wrong);
    var a: u64[>..] = []; var b: u64[>..] = []; for i in 40 { a.push(i as! u64 * 77); b.push(0); b.push(0); }
    mixed(b, a, 40); var s: u64 = 0; for x in b { s = s * 3 + x; } print(s, " ", b[79]);
}
"""
# Bytes of a struct that no field has, a library with a `main`, and messages that nobody reads.
GAPS = """
struct P { a: u8, pad 7, b: i64, c: u8, pad 3 }
struct Q { p: P, pad 2, e: i32[2] }
extern fn look(p: P, q: const Q&) -> P;
export fn twice(q: Q) -> Q { var r = q; r.p.b *= 2; r.e[1] *= 2; return r; }
export fn leave(n: i64) { var t: u8[>..] = []; for i in n { t.push(1); } qput(t); }
fn main() { let q = Q { p: P { a: 1, b: 2, c: 3 }, e: [4, 5] }; print(look(P { a: 6, b: 7, c: 8 }, &q)); let m, got = qpoll<u8[>..]>(); if got { print(m.len); } }
"""
GAPS_HOST = """
#include "program.h"
#include <stdio.h>
#include <sys/resource.h>
static long most(void) { struct rusage u; getrusage(RUSAGE_SELF, &u); return u.ru_maxrss; }
P look(P p, const Q *q) { printf("%d %d %d %d %d %d\\n", p.a, (int)p.b, p.c, (int)sizeof(Q), (int)q->p.b, q->e[1]); fflush(stdout); p.b = 77; return p; }
int main(int c, char **v) {
    goose_init(c, v); Q q = {0}; q.p.b = 4; q.e[1] = 6; q = twice(q); printf("%d %d\\n", (int)q.p.b, q.e[1]); goose_exit(); long before = 0;
    for (int i = 0; i < 60; i++) { goose_init(c, v); leave(1000000); goose_exit(); if (i == 9) before = most(); }
    return most() - before > 20000;
}
"""
PADDED = """
type Code = u32;
struct A { a: u8, pad, b: u16, pad, c: f64, d: bool, pad, e: f32, f: u8, pad, g: Code, pad 3, h: u8, pad, pad 2, i: u64, j: u8, pad }
struct B { x: u8, a: A, pad, y: i32 }
enum E { P { a: u8, pad, b: i64 }, Q }
struct L { a: u8, pad, r: L&<u16>?, pad, s: L&<u64>?, b: u8, pad, q: bool, pad, z: u8[4] }
fn show(b: const u8[:]) { var o: u8[>..] = []; for x in b { format(o, x, " "); } print(b.len, ": ", o); }
fn main() {
 var a: A[>..] = [A { a: 1, b: 2, c: 3.0, d: true, e: 4.0, f: 5, g: 6, h: 7, i: 8, j: 9 }]; show(a.to_bytes());
 var b: B[>..] = [B { x: 1, a: a[0], y: 2 }]; show(b.to_bytes()); var e: E[>..] = [E.P { a: 1, b: 2 }, E.Q]; show(e.to_bytes());
 var l: L[>..] = [L { a: 1, b: 2, q: true, z: [1, 2, 3, 4] }]; show(l.to_bytes());
}
"""
LIBRARIES = """
extern "libm.so.6" { fn cosine(x: f64) -> f64 = "cos"; fn sinh(x: f64) -> f64; }
extern "libc.so.6" { fn strlen(s: const u8&) -> u64; }
fn main() { let t = "abcdef\\0"; print(cosine(0.0), " ", sinh(0.0), " ", strlen(&t[0])); }
"""


class Gosling(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def goosew(self, source, *flags, **environment):
        (self.work / "program.goose").write_text(source, newline="\n")
        return subprocess.run([GOOSE, "program.goose", "--stdlib", ROOT / "stdlib", "-O2", "--no-daemon", "-o", "program.wasm", *flags],
                              cwd=self.work, capture_output=True, text=True, timeout=120, env={**ENVIRONMENT, **environment})

    def maker(self, source, *flags, **environment):
        result = self.goosew(source, "--wasm-stats", "stats.json", *flags, **environment)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
        return json.loads((self.work / "stats.json").read_text())["implementation"]

    def run_module(self):
        return subprocess.run(["node", ROOT / "scripts/run_wasm.mjs", "program.wasm"], cwd=self.work, capture_output=True, text=True, timeout=60)

    def test_memory_limits(self):
        # Each goes to an engine that gives a module at most 16 GiB.
        for flags in (["--wasm-fixed-regions"], ["--wasm-sparse-stacks", "--wasm-stack-reserve", "1G"], ["--wasm-bundled-host"]):
            with self.subTest(flags=flags):
                self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling-only", "--wasm-memory64", "--wasm-max-pages", "65536", *flags), "gosling")
                result = self.run_module()
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.maker("var xs: i64[>..] = [];\nfn main() { loop { xs.push(1); } }\n", "--compiler", "gosling-only", "--wasm-max-pages", "1024"), "gosling")
        self.assertIn("an array reached the end of its memory, and a larger --wasm-max-pages gives it more (line 2)", self.run_module().stderr)

    def test_the_switch(self):
        self.assertEqual(self.maker(PROGRAM), "gosling")
        self.assertEqual(self.maker(PROGRAM, GOOSEW_COMPILER="classic"), "goose")
        self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, GOOSEW_COMPILER="gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, "--compiler=classic", GOOSEW_COMPILER="gosling"), "goose")
        result = self.goosew(PROGRAM, GOOSEW_COMPILER="other")
        self.assertEqual((result.returncode, result.stderr), (2, "goosew: GOOSEW_COMPILER must be classic, gosling or gosling-only\n"))

    def native(self, source, *flags, compiler="gosling-only"):
        result = self.goosew(source, "--compiler", compiler, "--target", "native", "-o", "program.c", *flags)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def link(self, *arguments):
        cc = shlex.split(os.environ.get("CC", "clang" if os.name == "nt" else "cc"))
        libraries = [] if os.name == "nt" else ["-lm", "-lpthread", "-ldl"]
        subprocess.run([*cc, "-w", "-O1", *arguments, *libraries], cwd=self.work, check=True, timeout=300)

    def test_native_programs_give_the_same(self):
        for program in (PIECES, CASES, GIVEN, OWNED, INNER, CHOSEN, HANDLES, COROUTINE, BYTES, CHECKED, NOTHING, NUMBERS):
            with self.subTest(program=program.split("\n")[1]):
                self.assertEqual(self.native(program, "--run"), self.native(program, "--run", compiler="classic"))

    def test_a_program_in_c_called_from_c(self):
        (self.work / "host.c").write_text(HOST)
        for name, flags in (("whole", ["--standalone"]), ("apart", ["--emit-runtime", "runtime.c"])):
            with self.subTest(name=name):
                self.native(EXPORTS, "--header", "program.h", *flags)
                self.link("host.c", "program.c", *(["runtime.c"] if name == "apart" else []), "-o", "host.exe")
                result = subprocess.run([self.work / "host.exe"], capture_output=True, text=True, timeout=60)
                self.assertEqual((result.returncode, result.stdout), (0, HOST_OUTPUT), result.stderr)

    def test_the_number_of_main(self):
        for text in ("fn main() -> i32 { return 7; }", "type Code = u8;\nfn main() -> Code { return 7; }"):
            result = self.goosew(text, "--compiler", "gosling-only", "--target", "native", "--run", "-o", "program.c")
            self.assertEqual(result.returncode, 7, result.stderr)
        # What C has to do at the end is done.
        self.native("extern fn at_the_end();\nfn main() -> i32 { at_the_end(); return 7; }", "--standalone")
        (self.work / "last.c").write_text('#include <stdio.h>\n#include <stdlib.h>\nstatic void last(void){puts("last");}\nvoid at_the_end(void){atexit(last);}')
        self.link("last.c", "program.c", "-o", "last.exe")
        result = subprocess.run([self.work / "last.exe"], capture_output=True, text=True, timeout=60)
        self.assertEqual((result.returncode, result.stdout), (7, "last\n"), result.stderr)

    def test_a_library_runs_its_main(self):
        text = "var k = 5;\nexport fn get() -> i64 { return k; }\nfn main() { k = 100; print(1); }"
        for flags in ((), ("--target", "c", "--standalone", "-o", "program.c")):
            self.assertEqual(self.goosew(text, "--compiler", "gosling-only", "--library", *flags).returncode, 0)
        self.assertEqual(self.run_module().stdout, "1\n")
        (self.work / "host.c").write_text('#include <stdio.h>\nvoid goose_init(int,char**);void goose_exit(void);long long get(void);'
                                          'int main(int c,char**v){goose_init(c,v);printf("%d\\n",(int)get());goose_exit();return 0;}')
        self.link("host.c", "program.c", "-o", "host.exe")
        self.assertEqual(subprocess.run([self.work / "host.exe"], capture_output=True, text=True, timeout=60).stdout, "1\n100\n")

    def test_an_output_replaces_nothing(self):
        (self.work / "data.bin").write_text("abc")
        text = 'fn main() { print(embed_file("data.bin").len); }'
        for flags in (("--target", "c", "-o", "p.c", "--header", "data.bin"), ("--target", "c", "-o", "p.c", "--header", "./x/../p.c"),
                      ("--target", "c", "-o", "p.c", "--emit-runtime", "data.bin"), ("--target", "c", "--shared", "-o", "data.bin"),
                      ("--target", "aot-x64", "-o", "./data.bin"), ("--wasm-stats", "data.bin"), ("--wasm-deps", "s.json", "--wasm-stats", "s.json"),
                      ("-o", "program.goose"), ("--jobs", "4", "--wasm-deps", "data.bin")):
            with self.subTest(flags=flags):
                wanted = self.goosew(text, "--compiler", "classic", *flags)
                result = self.goosew(text, "--compiler", "gosling-only", *flags)
                self.assertEqual(result.stderr, wanted.stderr); self.assertIn("would overwrite", result.stderr); self.assertNotEqual(result.returncode, 0)
                self.assertEqual(((self.work / "data.bin").read_text(), (self.work / "program.goose").read_text()), ("abc", text))

    @unittest.skipUnless(sys.platform == "linux", "looks at the memory in use")
    def test_what_a_host_has_to_know(self):
        (self.work / "host.c").write_text(GAPS_HOST); self.native(GAPS, "--header", "program.h", "--standalone")
        self.link("host.c", "program.c", "-o", "host.exe")
        result = subprocess.run([self.work / "host.exe"], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.splitlines()[:3], ["6 7 8 30 2 5", "P { 6, 77, 8 }", "8 12"], result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_c_in_several_units(self):
        self.native(PIECES + "fn unused() {}")
        flags = ["-DG_UNITS=3", "-c", "program.c", "-o"]
        self.link("-DG_RUNTIME_UNIT", *flags, "runtime.o")
        for unit in range(3):
            self.link(f"-DG_UNIT={unit}", *flags, f"{unit}.o")
        self.link("runtime.o", "0.o", "1.o", "2.o", "-o", "units.exe")
        result = subprocess.run([self.work / "units.exe"], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout, self.native(PIECES, "--run", compiler="classic"))

    @unittest.skipUnless(sys.platform == "linux", "names libraries of Linux")
    def test_functions_of_libraries(self):
        self.assertEqual(self.native(LIBRARIES, "--run"), "1.0 0.0 6\n")
        for name, number in (("one", 11), ("two", 22)):
            (self.work / "value.c").write_text(f"long long value(void) {{ return {number}; }}")
            self.link("-shared", "-fPIC", "value.c", "-o", f"{name}.so")
        blocks = "".join(f'extern "{self.work}/{name}.so" {{ fn {name}() -> i64 = "value"; }}\n' for name in ("one", "two"))
        self.assertEqual(self.native(blocks + 'fn main() { print(one(), " ", two()); }', "--run"), "11 22\n")

    def test_two_functions_of_one_import(self):
        text = 'extern "host" fn narrow(x: i32) -> i32;\nextern "host" fn wide(x: i64) -> i64;\nfn main() { print(narrow(1), wide(2)); }'
        self.assertEqual(self.goosew(text, "--compiler", "gosling-only").returncode, 0)
        look = 'const m = new WebAssembly.Module(require("fs").readFileSync("program.wasm")); console.log(WebAssembly.Module.imports(m).filter(i => i.name == "host").length)'
        result = subprocess.run(["node", "-e", look], cwd=self.work, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout, "2\n", result.stderr)

    def test_programs_run_with_either_memory(self):
        for memory in ([], ["--wasm-memory64"], ["--wasm-max-pages", "1024"], ["--wasm-memory64", "--wasm-max-pages", "131072"]):
            with self.subTest(memory=memory):
                self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling", *memory), "gosling")
                result = self.run_module()
                self.assertEqual((result.returncode, result.stdout), (0, RESULT), result.stderr)

    def test_programs_give_what_goosew_gives(self):
        for program in (PIECES, CASES, GIVEN, OWNED, INNER, CHOSEN, HANDLES, COROUTINE, DISTANCES, BYTES, CHECKED, NOTHING, SAME, HANDED, HANDED_ON):
            results = []
            for compiler in ("classic", "gosling-only"):
                self.assertEqual(self.maker(program, "--compiler", compiler), "goose" if compiler == "classic" else "gosling")
                result = self.run_module()
                self.assertEqual(result.returncode, 0, result.stderr)
                results.append(result.stdout)
            with self.subTest(program=program.split("\n")[1]):
                self.assertEqual(*results)

    def test_what_goosew_asks_to_write_otherwise(self):
        (self.work / "inner.goose").write_text(INNER_FILE)
        self.assertEqual(self.maker(NAMED, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "55 54 3\ntrue false\n")

    def test_main_returns_what_it_wants(self):
        self.assertEqual(self.maker(LEFT, "--compiler", "gosling-only"), "gosling")
        result = self.run_module()
        self.assertEqual((result.returncode, result.stdout), (0, "hi\n"), result.stderr)

    def test_a_block_keeps_what_it_was_given(self):
        result = self.goosew("""
fn given<F>() { var n = 0; F(n); print(n); }
fn main() { given() { v => v += 5; }; }
""", "--compiler", "gosling-only")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("let binding cannot be assigned again: `v`", result.stderr)

    def test_a_program_with_many_names(self):
        fields = ", ".join(f"m{i}: i64 = 0" for i in range(1500))
        self.assertEqual(self.maker("struct Many { " + fields + " }\n" + """
struct Late { late_count: i64 = 0, late_cut: bool = false }
fn late(n: i64) -> Late {
    var h = Late { late_cut: n > 64, .. };
    for i in n { if h.late_count < 2 { print(i); } h.late_count += 1; if i == 3 { h.late_cut = true; } }
    return h;
}
fn main() { let r = late(5); print(r.late_count, " ", r.late_cut); }
""", "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "0\n1\n5 true\n")

    def test_warnings(self):
        def told(compiler):
            result = self.goosew(WARNINGS, "--compiler", compiler, "--error-format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            return sorted((w["severity"], w["line"], w["column"], w["start"], w["end"], w["message"]) for w in json.loads(result.stderr))
        # gosling finds two more, about `held.to as i64` and `a >= 0`.
        mine, others = told("gosling"), told("classic")
        self.assertEqual((len(mine), len(others)), (11, 9))
        self.assertLess(set(others), set(mine))
        text = self.goosew(WARNINGS, "--compiler", "gosling").stderr
        self.assertIn("program.goose:8:62: warning: wider is deprecated: use `as`\n   8 | ", text)

    def test_warnings_about_casts(self):
        mine, others = ({line for line in self.goosew(CASTS, "--compiler", compiler, "--color", "never").stderr.splitlines() if "warning:" in line}
                        for compiler in ("gosling", "classic"))
        self.assertEqual((mine, len(others)), (others, 16))

    def test_own_errors(self):
        # Also in functions that nothing uses, and with the reason where it is elsewhere.
        text = ("fn unused(names: i64[>..]&) -> i64 {\n\tlet first = &names[0]; names.pop();\n\treturn first + 1;\n}\n"
                "fn main() { print(1); }\n")
        result = self.goosew(text, "--compiler", "gosling-only", "--color", "never")
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"program\.goose:2:31: error: array shrink invalidates a reference or holder that is used afterward: `first` \(declared at program\.goose:2:6\)\n"
                                        r"   2 \|     let first = &names\[0\]; names\.pop\(\);\n     \| {34}\^~~\n  note: it is used at program\.goose:3:2\n   3 \|     return first \+ 1;\n")
        error, = json.loads(self.goosew(text, "--compiler", "gosling-only", "--error-format", "json").stderr)
        self.assertEqual((error["severity"], error["line"]), ("error", 2))
        self.assertRegex(error["notes"][0], r"it is used at program\.goose:3:2$")

    def test_recursive_summary_worklist(self):
        from gosling.bench_life import ring

        # The last function sees step0's empty summary first. Its two calls
        # (one swapping the arguments) must pick up the result on a later pass.
        for size in (1, 64, 65, 129):
            with self.subTest(size=size):
                # Cross the fork threshold even for a small group.
                source = ring(size) + "//" + " " * 200000 + "\n"
                flags = ("--compiler", "gosling-only", "--jobs")
                self.assertEqual(self.maker(source, *flags, "1"), "gosling")
                module = (self.work / "program.wasm").read_bytes()
                self.assertEqual(self.maker(source, *flags, "4"), "gosling")
                self.assertEqual((self.work / "program.wasm").read_bytes(), module)
                run = self.run_module()
                self.assertEqual((run.returncode, run.stdout), (0, "22\n"), run.stderr)
                wrong = source.replace("other.clear()", "right.clear()")
                result = self.goosew(wrong, *flags, "1")
                self.assertEqual(result.returncode, 1)
                self.assertIn("array shrink invalidates a reference or holder that is used afterward: `r`", result.stderr)
                self.assertIn("it is used at", result.stderr)
                parallel = self.goosew(wrong, *flags, "4")
                self.assertEqual((parallel.returncode, parallel.stderr), (1, result.stderr))

    def test_recursive_summary_reaches_both_callers(self):
        # Both callers of hub must see its base case. Each brings back a
        # different possible origin, so dropping either edge misses one error.
        program = """recursive fn hub(n: i64, a: i64&, b: i64&, c: i64&) -> i64& {
    if n <= 0 { return a; }
    if n == 1 { return first(n, a, b, c); }
    return second(n, a, b, c);
}
recursive fn first(n: i64, a: i64&, b: i64&, c: i64&) -> i64& {
    let next_depth = n - 1;
    return hub(next_depth, b, a, c);
}
recursive fn second(n: i64, a: i64&, b: i64&, c: i64&) -> i64& {
    let next_depth = n - 2;
    return hub(next_depth, c, b, a);
}
fn main() {
    var a: i64[>..] = [1]; var b: i64[>..] = [2]; var c: i64[>..] = [3];
    let r: i64& = hub(1, a[0], b[0], c[0]);
    b.clear(); print(r);
}
"""
        for depth, array in ((1, "b"), (2, "c")):
            with self.subTest(array=array):
                source = program.replace("hub(1,", f"hub({depth},").replace("b.clear()", f"{array}.clear()")
                result = self.goosew(source, "--compiler", "gosling-only")
                self.assertEqual(result.returncode, 1)
                self.assertIn("array shrink invalidates a reference or holder that is used afterward: `r`", result.stderr)

    def test_recursive_summary_last_pass(self):
        # Each quiet round adds one possible origin. Only the final reporting
        # pass after round 12 adds the reference into last.
        params = [f"p{i}" for i in range(13)]
        decl = ", ".join(f"{p}: i64&" for p in params)
        rotate = ", ".join(params[1:] + params[:1])
        args = ", ".join(["other[0]"] * 12 + ["last[0]"])
        source = f"""recursive fn pick(n: i64, {decl}) -> i64& {{
    if n == 0 {{ return p0; }}
    return pick(n - 1, {rotate});
}}
fn main() {{
    var other: i64[>..] = [11]; var last: i64[>..] = [22];
    let r: i64& = pick(12, {args});
    last.clear();
    print(r);
}}
"""
        result = self.goosew(source, "--compiler", "gosling-only", "--error-format", "json")
        self.assertEqual(result.returncode, 1)
        error, = json.loads(result.stderr)
        self.assertEqual(error["line"], 8)
        self.assertIn("it is used at program.goose:9:5", error["notes"][0])

    def test_what_waits_while_a_defer_runs(self):
        # The texts and arrays that leave with `from` are on their way while `noise` fills others.
        noise = ("fn noise(n: i64) -> i64 { var t: u8[>..] = []; for i in 0..n { t.push(90); } var u: i64[>..] = [7, 7, 7, 7]; var h: i64[..40] = []; for i in 0..40 { h.push(i * 3 + u[i & 3]); } return t.len + u[2] + h[n & 31]; }\n")
        self.same_as_classic(noise + """fn top() -> u8[>..] {
    recursive fn leave(k: i64) -> i64 {
        defer print("leave ", noise(50));
        if k == 0 { return str("the text ", 42) from top; }
        return leave(k - 1) + 1;
    }
    fn mid() { defer print("mid ", noise(60)); leave(2); }
    mid(); return [];
}
fn fixed() -> i64[..6] { fn leave() { return [1, 2, 3, 4, 5] from fixed; } fn mid() { defer print("mid ", noise(60)); leave(); } mid(); return []; }
fn main() { print(top()); print(fixed()); }
""")
        result = self.goosew("import std;\nimport exception;\n" + noise + """recursive fn deep(k: i64) { defer print("deep ", noise(50)); if k == 0 { exception::throw(str("too deep ", 12)); } deep(k - 1); }
enum Say { Nothing, Words { list: u8[][>..] }, Text { text: u8[>..] } }
fn say(n: i64) -> Say, i64[>..] {
    fn leave() { if n == 0 { return Say.Text { str("t", n) }, [n, 1, 2] from say; } if n == 1 { return Say.Words { ["a", "b"] }, [n] from say; } }
    fn mid() { defer print("mid ", noise(70)); leave(); }
    mid(); return Say.Nothing, [];
}
fn main() {
    fn run() { deep(1); } exception::try<u8[>..]>(run) { e => print("caught ", e); };
    for n in 0..3 { let a, b = say(n); print(a, " ", b); }
}
""", "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_module().stdout, "deep 118\ndeep 118\ncaught too deep 12\nmid 102\nText { \"t0\" } [0, 1, 2]\nmid 102\nWords { [\"a\", \"b\"] } [1]\nmid 102\nSay.Nothing []\n")

    def test_fields_get_their_values_as_written(self):
        result = self.goosew("""struct S { a: i64, b: i64, c: i64 = f("c") }
struct G { t: u8[>..], n: i64 }
fn f(s: const u8[:]) -> i64 { print("call ", s); return s.len; }
fn g(s: const u8[:]) -> u8[>..] { print("call ", s); return str(s, "!"); }
fn main() {
    print(S { b: f("bb"), a: f("aaa") });
    let q = G { n: f("n"), t: g("t") }; print(q.t, q.n);
    var x = 1; fn bump() -> i64 { x++; return x; }
    print(S { b: x, a: bump(), c: x });
    var all: G[>..] = []; all.push(G { n: f("four"), t: g("x") }); all[0] = G { n: all[0].n + f("."), t: g(all[0].t) }; print(all);
}
""", "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_module().stdout, "call bb\ncall aaa\ncall c\nS { 3, 2, 1 }\ncall n\ncall t\nt!1\nS { 2, 1, 2 }\ncall four\ncall x\ncall .\ncall x!\n[G { \"x!!\", 5 }]\n")

    def test_loops_in_values_of_globals(self):
        source = ("struct H { s: const u8[:] }\nlet g = block { var hs: H[>..] = []; for i in 3 { var t: u8[>..] = \"abc\"; t[0] = (97 + i) as! u8; hs.push(H { s: VALUE }); } print(hs[0].s); hs.len };\n"
                  "var q = block { var c = 1; var r .= c; { var d = 2; r .= d; } print(r); r };\nfn main() { print(g, q); }\n")
        result = self.goosew(source.replace("VALUE", "t[..]"), "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1); self.assertIn("error: ", result.stderr)
        self.assertEqual(self.goosew(source.replace("VALUE", '"abc"'), "--compiler", "gosling-only").returncode, 0)
        self.assertEqual(self.run_module().stdout, "abc\n2\n32\n")

    def test_references_that_a_block_returns(self):
        # The block gets them from `walk`, which calls itself and so isn't compiled into its caller.
        program = """root struct D { text: u8[>..] }
recursive fn walk<F: fn(const u8[:])>(d: D&, s: const u8[:], n: i64) {
    if n > 0 { walk(d, d.text[..], n - 1, F); return; }
    F(s);
}
fn pick(d: D&, z: const u8[:]) -> const u8[:] { walk(d, z, 1) { x => return x; }; return z; }
fn two(d: D&, z: const u8[:]) -> const u8[:], i64 { walk(d, z, 1) { x => return x, 5; }; return z, 4; }
fn own(d: D&) -> const u8[:] { var q: u8[2] = [1, 2]; BODY return d.text[..]; }
fn main() {
    var d = D { [1] }; var z: u8[1] = [3];
    for i in 3 { let r = pick(d, z[..]); let a, b = two(d, z[..]); print(r[0], a[0], b); LOOP d.text.push(3); }
    print(own(d).len);
}
"""
        right = program.replace("BODY", "").replace("LOOP", "")
        self.assertEqual(self.maker(right, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "115\n115\n115\n4\n")
        for body, loop, line, message in (("", "d.text.clear(); print(r[0]);", 11, "array shrink invalidates a reference"),
                                          ("", "d.text.clear(); print(a[0]);", 11, "array shrink invalidates a reference"),
                                          ("walk(d, q[..], 0) { x => return x; };", "", 8, "returned reference points into"),
                                          ("walk(d, d.text[..], 0) { x => return q[..]; };", "", 8, "returned reference points into")):
            with self.subTest(body=body, loop=loop):
                result = self.goosew(program.replace("BODY", body).replace("LOOP", loop), "--compiler", "gosling-only", "--error-format", "json")
                self.assertEqual(result.returncode, 1)
                error, = json.loads(result.stderr)
                self.assertEqual(error["line"], line)
                self.assertIn(message, error["message"])

    def test_casts_that_say_something(self):
        # Without these casts a loop counts in an i32, or the branches have no type of their own.
        quiet = """fn take(x: i64) -> i64 { return x; }
fn give<T>(x: T) -> T { return x; }
fn main() {
    let c: i32 = 5; let t = c > 3; var bits: u8 = 0;
    for i in c as i64..7 { print(i); } for i in 0..c as i64 { print(i); }
    print(take(if t { c as i64 } else { -1 }), give<i8>(0 as i8));
    bits = (if t { 2 as u8 } else { 1 as u8 }) | (if t { 8 as u8 } else { 4 as u8 }); print(bits);
}
"""
        for source, count in ((quiet, 0), (quiet.replace("take(if t { c as i64 } else { -1 })", "take(c as i64)"), 1)):
            result = self.goosew(source, "--compiler", "gosling-only")
            self.assertEqual((result.returncode, result.stderr.count("warning: redundant")), (0, count), result.stderr)

    def test_functions_for_a_type_parameter(self):
        source = """fn once<F>(f: F, n: i64) -> i64 { return f(n); }
fn twice(n: i64) -> i64 { return n * 2; }
fn more(n: i64) -> i64 { return n + 1; }
fn main() { print(once(twice, 5), " ", once(more, 5)); }
"""
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "10 6\n")

    def test_linear_numbers_in_arrays(self):
        source = """var open = 0;
trusted fn start() -> linear i64 { open += 1; return 40 + open; }
trusted fn stop(n: linear i64) { open -= 1; }
fn main() { var all: (linear i64)[>..] = []; all.push(start()); all.push(start()); print(all.len); END print(open); }
"""
        self.assertEqual(self.maker(source.replace("END", "while all.len > 0 { stop(all.pop()); }"), "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "2\n0\n")
        # What still holds some at its end stops the program.
        self.assertEqual(self.maker(source.replace("END", "stop(all.pop());"), "--compiler", "gosling-only"), "gosling")
        result = self.run_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("2\n"), result.stdout)

    def test_checks_a_file_without_main(self):
        result = self.goosew("fn f(n: i64) -> i64 { return n; }\n", "--check", "--compiler", "gosling-only")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        result = self.goosew("fn f(n: i64) -> i64 { return m; }\n", "--check", "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("program.goose:1:30: error:", result.stderr)

    def test_copied_distances_lead_to_the_same(self):
        self.assertEqual(self.maker(COPIED, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, COPIED_OUTPUT)

    def test_what_gosling_cannot_compile_goes_to_goosew(self):
        # goosew's own layouts are of no use to gosling.
        flags = "--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "256M", "--wasm-word-views"
        self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling", *flags), "goose")
        self.assertNotEqual(self.goosew(PROGRAM, "--compiler", "gosling-only", *flags).returncode, 0)

    def test_constants_that_are_written_to(self):
        self.assertEqual(self.same_as_classic(CHANGED), "-1\n")

    def test_errors_are_those_of_goosew(self):
        wrong = 'fn main() { let x: i32 = "a"; print(x); }\n'
        classic, gosling = self.goosew(wrong), self.goosew(wrong, "--compiler", "gosling")
        self.assertEqual((gosling.returncode, gosling.stderr), (classic.returncode, classic.stderr))
        self.assertEqual(classic.returncode, 1)

    def test_wrong_programs_are_refused(self):
        wrong = {
            "more elements than the array has room for": "fn main() { var a: u8[..2] = [1, 2, 3]; print(a.len); }",
            "the same number of call results": "fn two() -> i64, i64 { return 1, 2; }\nfn main() { var a = 0; var b = 0; var c = 0; a, b, c = two(); }",
            "the end of this function gives no result": "var g = 3;\nfn f(n: i64) -> i64 { if n > 0 { return 1; } }\nfn main() { g -= 5; print(f(g)); }",
            "a default can't use a parameter": "let a = 5;\nfn f(a: i64, b: i64 = a) -> i64 { a + b }\nfn main() { print(f(1)); }",
            "earlier patterns take this already": "fn f(x: i64) { print(match x { 0..5 => 1, 2..4 => 2, _ => 0 }); }\nfn main() { for i in 9 { f(i); } }",
            "a pattern needs a constant": "var W = 1;\nfn main() { for i in 9 { print(match i { W => 1, _ => 0 }); } }",
            "constant index is outside the fixed array": "fn main() { let a = [1, 2, 3]; print(a[3]); }",
            "elements with references can't be bytes": "struct S { r: i64& }\nfn main() { var n = 1; let s = [S { n }]; print(s.bytes_of().len); }",
            "array shrink invalidates a reference or holder that is used afterward: `r`": "fn main() { var a: i64[>..<] = [1]; let r: i64& = a[0]; a.clear(); print(r); }",
            "this can run without a call further out of `handler`": "import exception;\nfn main() { exception::throw(1); }",
            "a reference is used after what it leads to has ended": "import exception;\nfn start() { var t: u8[>..] = \"text\"; exception::throw(t[..]); }\nfn main() { exception::try<u8[:]>(start) { e => print(e); }; }",
            "the numbers in this are of different kinds": "struct S { a: i64, b: f64 }\nfn main() { let s = S { 1, 2.0 }; print(s + s); }",
            "has to be given away": "var all: i64[>..] = [1];\ntrusted fn take_one() -> linear i64& { return all[0]; }\nfn main() { let one = take_one(); print(one); }",
            "was given away before": "var all: i64[>..] = [1];\ntrusted fn take_one() -> linear i64& { return all[0]; }\ntrusted fn give(one: linear i64&) { print(one); }\nfn main() { let one = take_one(); give(one); give(one); }",
            "expected u32 in b, got u32 in a": "var a: i64[>..] = [1]; var b: i64[>..] = [1];\nfn main() { let i = 0 as u32 in a; let j: u32 in b = i; print(b[j]); }",
            "a `checkfree` function can't do": "checkfree fn at(xs: const i64[:], i: i64) -> i64 { return xs[i]; }\nfn main() { print(at([1, 2], 1)); }",
            "a varint is for fields": "fn main() { var n: varint = 1; print(n); }",
            "takes no block": "fn twice(F) { F(1); }\nfn main() { twice() { x => print(x); } }",
            "gets numbers, references and slices only": "struct Pair { a: i64, b: i64 }\nextern fn host(p: Pair) -> i64;\nfn main() { print(host(Pair { 1, 2 })); }",
            "this arm has this pattern already": "fn f(x: i64) { print(match x { 1..5, 3 => 1, _ => 0 }); }\nfn main() { for i in 9 { f(i); } }",
            "match does not cover every possible value": "fn main() { for i in 3 { print(match i { 0 => 1, 1..3 => 2 }); } }",
            "a size needs a constant": "var n = 3;\nfn main() { let a: i64[n] = [1, 2, 3]; print(a); }",
            "so its place needs a `const` type": "const K = 3;\nfn main() { var n = 1; var r = &n; r .= K; r = 4; print(K); }",
            "its elements have different sizes": "struct E { next: E&<i32>?, text: u8[] }\nvar all: E[>..] = [];\nvar first: E&<i32 in all>? = null;\nfn main() { all.push(E { null, \"a\" }); first .= all[0]; all.clear(); }",
            "the references in it lead nowhere there": "var n = 1;\nvar r: i64&? = null;\nthread_fn other() { if r { print(r); } }\nfn main() { r .= n; thread_wait(thread_spawn(other)); }",
            "would give a `let` its value again": "fn main() { let x: i64; recursive fn f(n: i64) { x = n; if n > 0 { f(n - 1); } } f(3); }",
            "gives it one already": "fn main() { let x: i64; fn f() -> i64 { x = 5; return 6; } x = f(); print(x); }",
            "this has 6 bytes and the array room for 4": "struct P { name: u8[..4] }\nfn main() { let p = P { \"gustav\" }; print(p.name); }",
            "C has no function with this name: `int`": "extern fn f() = \"int\";\nfn main() { f(); }",
            "has no type parameters": "extern fn f<T>(x: T);\nfn main() { f(1); }",
            "its parameter can be `const`": "extern fn put(s: u8[:]) = \"gs_os_write_stdout\";\nfn main() { put(\"abc\"); }",
            "a package comes from a path or": "import tools from \"someone/tools\";\nfn main() {}",
            "the package's folder does not exist": "import tools from \"./nowhere\";\nfn main() {}",
            "match pattern does not fit the scrutinee type u64": "const NEG: i64 = -1;\nfn main() { let x: u64 = 7; print(match x { NEG => 1, _ => 2 }); }",
            "constant 4 is out of range for u32 in A (A has length 3)": "let A: i64[3] = [1, 2, 3];\nfn main() { let i = 4 as (u32 in A); print(A[i]); }",
            "record literal requires a struct or enum variant type": "type A = i64;\nfn main() { let b = A {}; }",
            "unknown type: Nope": "fn main() { let b = Nope {}; }",
            "this is a type, not a value": "fn f<T>(a: T) { print(T); }\nfn main() { f(1); }",
            "`N` is a value, not a type": "fn f<i64 N>(a: N) -> i64 { return 0; }\nfn main() { print(f(3)); }",
            "type alias cycle involving: A": "type A = B;\ntype B = A;\nfn main() { let a: A = 1; }",
            "only a `const` reference can look at other bytes": "fn main() { var a: u32 = 1; let r = &a; let b = r as! u8[4]&; b[0] = 2; print(a); }",
            "a distance can only lead into": "struct N { next: N&<u32>? }\nfn main() { var a: N[>..] = [N { null }]; var b: N[>..] = [N { null }]; a[0].next .= b[0]; }",
        }
        for message, source in wrong.items():
            with self.subTest(message=message):
                result = self.goosew(source, "--compiler", "gosling-only")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stderr)

    def test_stack_reserve_in_much_memory(self):
        # Past what an engine like V8 gives, the size that each array is to have holds.
        reserved = []
        for size in ("1M", "16M"):
            self.assertEqual(self.maker("var xs: i64[>..] = [1];\nvar ys: i64[>..] = [2];\nfn main() { xs.push(ys[0]); print(xs.len); }\n", "--compiler", "gosling-only",
                                        "--wasm-memory64", "--wasm-sparse-stacks", "--wasm-max-pages", "1048576", "--wasm-stack-reserve", size), "gosling")
            module = (self.work / "program.wasm").read_bytes()

            def uleb(at):
                value = shift = 0
                while True:
                    byte = module[at]
                    value, shift, at = value | (byte & 127) << shift, shift + 7, at + 1
                    if byte < 128:
                        return value, at

            at = 8
            while module[at] != 5:
                length, at = uleb(at + 1)
                at += length
            _, at = uleb(at + 1)
            reserved.append(uleb(at + 2)[0] >> 4)
        # Two global arrays more than what is there for the others.
        self.assertEqual(reserved[1] - reserved[0], 2 * 15)

    def test_room_for_bytes(self):
        # With little memory each array has the same room, whatever its elements are.
        arrays = "".join(f"var a{i}: i64[>..] = [{i}];\n" for i in range(40))
        source = arrays + "var bytes: u8[>..] = [];\nfn main() { var sum = 0; " + "".join(f"sum += a{i}[0]; a{i}.push(1); " for i in range(40)) + \
            "for i in 10000000 { bytes.push(i as! u8); } print(sum, bytes.len, bytes[9999999]); }\n"
        self.assertEqual(self.maker(source, "--compiler", "gosling-only", "--wasm-memory64", "--wasm-max-pages", "16384"), "gosling")
        result = self.run_module()
        self.assertEqual((result.returncode, result.stdout), (0, "780" "10000000" "127\n"), result.stderr)

    def test_debug_stops_at_numbers_that_do_not_fit(self):
        source = "fn add(x: i32) -> i32 { return x + 1; }\nfn main() { var x: i32 = 2147483647; for i in 1 { x = add(x); } print(x); }\n"
        self.assertEqual(self.maker(source, "--compiler", "gosling"), "gosling")
        self.assertEqual(self.run_module().stdout, "-2147483648\n")
        self.assertEqual(self.maker(source, "--compiler", "gosling", "--debug"), "gosling")
        result = self.run_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("signed integer overflow (line 1)", result.stderr)
        cast = "fn low(x: u64, k: u64) -> u8 { return (x - k) as u8; }\nfn main() { print(low(300, 50)); print(low(3, 5)); }\n"
        self.assertEqual(self.maker(cast, "--compiler", "gosling", "--debug"), "gosling")
        result = self.run_module()
        self.assertEqual(result.stdout, "250\n")
        self.assertIn("integer cast out of range (line 1)", result.stderr)

    def test_dependencies(self):
        (self.work / "helper.goose").write_text("fn value() -> i64 { return 41; }\n", newline="\n")
        (self.work / "bytes.bin").write_bytes(b"\xff\x00\xc3\xa9")
        source = "import helper;\nfn main() { let data = embed_file(\"bytes.bin\"); print(value(), data.len); }\n"
        self.assertEqual(self.maker(source, "--compiler", "gosling", "--wasm-deps", "deps.json"), "gosling")
        files = json.loads((self.work / "deps.json").read_text(encoding="utf-8"))
        self.assertEqual([Path(f["path"]).name for f in files], ["program.goose", "helper.goose", "bytes.bin", ""])
        self.assertEqual(files[1]["text"], "fn value() -> i64 { return 41; }\n")
        self.assertEqual(files[2]["text"], "\u00ff\0\u00e9")

    def test_threads_get_pools(self):
        source = ("reusable var slots: i64[>..] = [];\nreusable[] var runs: i64[>..] = [];\n"
                  "thread_fn other(n: i64) { let run = runs.alloc_slice(2); qput(runs.index_of(run[0]) * 100 + slots.alloc_index(n) * 10 + runs.len); }\n"
                  "fn main() { let a = slots.alloc_index(1); slots.alloc_index(2); slots.free(a); let first = runs.alloc_slice(3); runs.alloc_slice(1); runs.free_slice(first); thread_wait(thread_spawn(other, 5)); print(qget<i64>()); }\n")
        self.assertEqual(self.maker(source, "--compiler", "gosling-only", "--wasm-max-pages", "16384"), "gosling")
        self.assertEqual(self.run_module().stdout, "4\n")

    def test_threads_get_arrays_of_arrays(self):
        source = ("struct Row { id: u32, text: u8[], slots: i32[..], more: u8[][] }\nvar kept: Row[>..] = [];\n"
                  "fn show(rows: const Row[:]) { for r in rows { print(r.id, r.text, r.slots); for m in r.more { print(m); } } }\n"
                  "thread_fn other(rows: Row[>..]) { show(rows[..]); show(kept[..]); var own: Row[>..] = []; own.push(Row { id: 7, text: \"xyz\", slots: [5], more: [\"a\", \"bc\"] }); own.push(Row { id: 8, text: \"\", slots: [], more: [] }); qput(own); }\n"
                  "fn main() { var rows: Row[>..] = [Row { id: 1, text: \"one\", slots: [1, 2], more: [\"d\"] }]; kept.push(Row { id: 2, text: \"two\", slots: [3], more: [] });\n"
                  "thread_wait(thread_spawn(other, rows)); let back = qget<Row[>..]>(); show(back[..]); }\n")
        expected = "1one[1, 2]\nd\n2two[3]\n7xyz[5]\na\nbc\n8[]\n"
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, expected)
        self.assertEqual(self.native(source, "--run"), expected)

    def test_padding_follows_the_next_number(self):
        self.assertEqual(self.native(PADDED, "--run"), self.native(PADDED, "--run", compiler="classic"))

    def package(self, name, **files):
        (self.work / name).mkdir(parents=True)
        for file, text in files.items():
            (self.work / name / f"{file}.goose").write_text(text, newline="\n")

    def test_files_beside_the_program(self):
        # Windows gives paths with the other slash.
        (self.work / "one").mkdir(); (self.work / "one/main.goose").write_text('import two;\nfn main() { print(twice(4), src_file()); }\n')
        (self.work / "one/two.goose").write_text("fn twice(n: i64) -> i64 { return n * 2; }\n")
        for name in {"one/main.goose", os.path.join("one", "main.goose"), str(self.work / "one" / "main.goose")}:
            done = subprocess.run([GOOSE, name, "--no-daemon", "--check"], cwd=self.work, capture_output=True, text=True, timeout=60)
            self.assertEqual((done.returncode, done.stderr), (0, ""), name)

    def test_packages(self):
        self.package("pkgs/tools", tools="import .parts;\nfn tool() -> i64 { return part(); }\n", parts="fn part() -> i64 { return 7; }\n")
        self.package("pkgs/user", user='import tools from "../tools";\nfn used() -> i64 { return tool() * 2; }\n')
        declared = 'import tools from "./pkgs/tools";\nimport user from "./pkgs/user";\n'
        self.assertEqual(self.maker(declared + "import tools.parts;\nfn main() { print(used(), part()); }\n", "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "147\n")
        self.package("tools", parts="fn part() -> i64 { return 8; }\n")
        for message, source in {
            'has to declare this package: `import tools from "../tools";`': 'import user from "./pkgs/user";\nfn main() {}\n',
            "declared twice": 'import tools from "./pkgs/tools";\nimport tools from "./pkgs/user";\nfn main() {}\n',
            "two packages have the same folder": 'import tools from "./pkgs/tools";\nimport user from "./pkgs/../pkgs/tools";\nfn main() {}\n',
            "has no file with its name": 'import other from "./pkgs/tools";\nfn main() {}\n',
            "from a different source": 'import tools from "./pkgs/user/../other";\nimport user from "./pkgs/user";\nfn main() {}\n',
            "both a file here and part of a package": declared + "import tools.parts;\nfn main() {}\n",
        }.items():
            if "different" in message:
                self.package("pkgs/other", tools="")
            with self.subTest(message=message):
                result = self.goosew(source, "--compiler", "gosling-only")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stderr)

    def test_packages_from_git(self):
        self.package("REPOSITORY-WITH-A-LONG-NAME", tool="import .detail;\nfn wrapped() -> i64 { return detail(); }\ndeprecated fn old() {}\nfn calls() { old(); }\n")
        repository = self.work / "REPOSITORY-WITH-A-LONG-NAME"

        def git(*arguments):
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *arguments], cwd=repository, check=True, capture_output=True, timeout=60)

        git("init", "-q")
        for version in (1, 2):
            (repository / "detail.goose").write_text(f"fn detail() -> i64 {{ return {version}; }}\n", newline="\n")
            git("add", "-A")
            git("commit", "-qm", "version")
            git("tag", f"v{version}")
        url = repository.as_uri()
        (self.work / "other.goose").write_text(f'import tool from "{url}@v2";\n', newline="\n")
        source = f'import other;\nimport tool from "{url}@v1";\nfn main() {{ print(wrapped()); calls(); }}\n'
        flags = ["--compiler", "gosling-only"]
        home = {"GOOSE_HOME": str(self.work / "home")}
        result = self.goosew(source, *flags, **home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("a different ref: v2, the main file takes v1", result.stderr)
        self.assertNotIn("deprecated", result.stderr)
        self.assertEqual(self.run_module().stdout, "1\n")
        # git puts long names into it, and Windows wants paths under 260 characters.
        self.assertEqual([len(p.name) < 85 for p in (self.work / "home/pkg").iterdir()], [True])
        # What was taken once stays, without the repository too.
        repository.rename(self.work / "gone")
        self.assertEqual(self.goosew(source, *flags, **home).returncode, 0)
        result = self.goosew(source.replace("@v1", "@v3"), *flags, **home)
        self.assertEqual(result.returncode, 1)
        self.assertIn("git can't get this version", result.stderr)

    def test_packages_for_the_main_thread(self):
        self.package("api", api="extern fn write(s: const u8[:]) = \"gs_os_write_stdout\";\nfn say() { write(\"said\\n\"); }\n")
        (self.work / "api/api.build").write_text("/* main_thread_only = false; */ main_thread_only = true;\n")
        source = 'import api from "./api";\nthread_fn other() { say(); }\nfn main() { say(); }\n'
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        result = self.goosew(source.replace("{ say(); }\n", "{ say(); thread_spawn(other); }\n").replace("other() { say(); thread_spawn(other); }", "other() { say(); }"), "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("its package is for the main thread only", result.stderr)

    def test_threads_get_constants_made_at_the_start(self):
        source = ("const TEXT = \"alpha beta\";\nconst PARTS = [TEXT[0..5], TEXT[6..10]];\nconst FILL: i64[1000] = [7; 1000];\n"
                  "const VIEWS: const (const u8[:])[:] = PARTS;\nconst FILLED: const i64[:] = FILL;\n"
                  "var names: u8[][>..] = [];\nstruct Row { name: const u8[:], n: i64 }\n"
                  "fn rows() -> Row[] { names.push(\"one\"); names.push(\"two\"); return [Row { \"one\", 1 }, Row { \"two\", 2 }]; }\n"
                  "const ROWS: Row[] = rows();\nconst SECOND: const Row& = ROWS[1];\n"
                  "thread_fn other() { print(VIEWS[1], FILLED[999], SECOND.name, SECOND.n, names.len); }\n"
                  "fn main() { names.push(\"three\"); thread_wait(thread_spawn(other)); }\n")
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "beta7two23\n")

    def test_queues_of_variants(self):
        source = ("enum Mode { Off, Level { v: i64 } }\nstruct Pads { pad 4 }\n"
                  "thread_fn other() { let m = qget<Mode>(); let l = qget<Mode.Level>(); print(m, \" \", l.v); let x: Mode = Mode.Off; qput(x); }\n"
                  "fn main() { let none: i64[0] = []; qput(none); let z = qget<i64[0]>(); qput(Pads {}); let p = qget<Pads>(); qput(Mode.Off {}); let a = qget<Mode.Off>();\n"
                  "var m: Mode = Mode.Level { 4 }; let id = thread_spawn(other); qput(m); qput(Mode.Level { 7 }); let n = Mode.Level { 8 }; qput(n);\n"
                  "thread_wait(id); print(qget<Mode>(), \" \", qget<Mode.Level>()); }\n")
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, "Level { 4 } 7\nMode.Off Level { 8 }\n")

    def same_as_classic(self, source):
        expected = self.native(source, "--run", compiler="classic")
        self.assertEqual(self.native(source, "--run"), expected)
        self.assertEqual(self.maker(source, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, expected)
        return expected

    def test_bytes_of_elements_with_arrays(self):
        self.assertEqual(self.same_as_classic(IMAGES), IMAGES_SAY)

    def test_enums_lay_out_what_they_name(self):
        # V0 has elements that lead to a V1, which is larger and comes later.
        self.same_as_classic("enum T { V0 { f0: (T.V1&<u32>)[], f1: u8[] }, V1 { f0: T..&<u32>?, f1: u8[], f3: u8[..30] } }\n"
                             "fn main() { var t: T..[>..] = [T.V1 { f0: null, f1: \"ab\", f3: \"cdefgh\" }, T.V0 { f0: [], f1: \"xyz\" }]; for &e in t { match e { V0 &a => print(a.f0.len, a.f1), V1 &b => print(b.f1, b.f3, if b.f0 { 1 } else { 0 }) } } }\n")

    def test_what_only_the_end_of_a_loop_tells(self):
        source = ("fn main() { var n = 41; var opt: i64? = n; fn clear() { opt .= null; } assert(opt);\n"
                  " for i in 2 { fn clear() { } print(opt + 1); clear(); }\n"
                  " for i in 2 { print(opt + 1); if i == LAST { clear(); } } }\n")
        self.assertEqual(self.same_as_classic(source.replace(" for i in 2 { print(opt + 1); if i == LAST { clear(); } }", "")), "42\n42\n")
        result = self.goosew("fn main() { var n = 41; var opt: i64? = n; assert(opt); for i in 2 { print(opt + 1); opt .= null; } }\n", "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1); self.assertIn("this is null when the loop comes here again", result.stderr)

    def test_checkfree_functions_in_loops(self):
        source = ("struct Node { lo: u32, hi: u32 }\nvar nodes: Node[>..] = [];\ntype Id = u32 in nodes;\n"
                  "checkfree fn walk(dist: i32[>..]&, q: Id[>..<]&) -> i64 {\n assert(dist.len >= nodes.len); var total = 0; var qh = 0;\n"
                  " while qh < q.len { let u = q[qh]; qh++; total += dist[u]; for k in 0..u { if total < 100 { CHANGE(u); } } }\n total\n}\n"
                  "fn main() { nodes.push(Node { lo: 0, hi: 0 }); nodes.push(Node { lo: 0, hi: 0 }); var d: i32[>..] = [1, 9]; var q: Id[>..<] = []; q.push(1 as Id); q.push(0 as Id); print(walk(d, q)); }\n")
        self.same_as_classic(source.replace("CHANGE(u)", "q.push(u)"))
        # Here the length is another one when the loop starts again.
        result = self.goosew(source.replace("CHANGE(u)", "nodes.push(Node { lo: 0, hi: 0 })"), "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1); self.assertIn("checkfree", result.stderr)
        known = ("fn work(x: f64) -> f64 { var r = x; while r > 1.0 { r -= 1.0; if r < 0.1 { print(r); } print(x); print(\"longer \", x, \" \", r, \" and longer \", x); } r }\n"
                 "struct Holder { r: f64[>..]& }\nfn cut(h: Holder) { h.r.clear(); }\n"
                 "checkfree fn a() { var xs: f64[>..] = [0.5, 2.5]; BEFORE print(work(xs[0]), work(xs[1])); print(xs[0]); }\nfn main() { a(); }\n")
        self.same_as_classic(known.replace("BEFORE", ""))
        for before in ("cut(Holder { r: xs });", "let r: f64[>..]& = xs; r.clear();", "fn f() { xs.clear(); } f();", "xs.pop();"):
            with self.subTest(before=before):
                self.assertEqual(self.goosew(known.replace("BEFORE", before), "--compiler", "gosling-only").returncode, 1)

    def test_several_results_in_a_pool(self):
        self.assertEqual(self.same_as_classic("struct Row { value: i64, me: Row&<u16 in rows> }\nvar rows: Row[>..] = [];\nfn tail(v: i64) -> i64[>..] { [v] }\n"
                         "fn row(v: i64) -> Row, i64[>..] { return Row { value: v, me: self }, tail(v + 1); }\n"
                         "fn main() { rows.push(row(30)); rows.push(row(31)); print(rows[0].me.value, rows[1].me.value); }\n"), "3031\n")

    def test_results_that_a_later_one_changes(self):
        self.same_as_classic("fn extend(xs: i64[>..]&) -> i64 { xs[0] += 10; xs.push(99); xs.len }\n"
                             "fn own() -> i64[>..], i64, i64[>..] { var xs: i64[>..] = [3]; return xs, extend(xs), xs; }\n"
                             "fn given(xs: i64[>..]) -> i64[>..], i64, i64[>..] { return xs, extend(xs), xs; }\n"
                             "fn main() { let a, b, c = own(); print(a, b, c); let d, e, f = given([3]); print(d, e, f); }\n")

    def test_threads_give_their_errors(self):
        # The host writes an address and a length as wide as the memory's addresses.
        source = ("thread_fn bad(n: i64) { let zero: i64 = n - 1; print(n / zero); }\n"
                  "fn main() { var why: u8[>..] = []; let fine = thread_wait(thread_spawn_contained(bad, 1), why); print(fine, \" \", why); }\n")
        # A thread has a memory of its own, and Windows wants room for all of each, so these are small.
        for memory in ([], ["--wasm-memory64", "--wasm-max-pages", "16384"]):
            with self.subTest(memory=memory):
                self.assertEqual(self.maker(source, "--compiler", "gosling-only", *memory), "gosling")
                self.assertEqual(self.run_module().stdout, "false division by zero (line 1)\n")

    def refused(self, source, *flags):
        result = self.goosew(source, "--color", "never", *flags)
        self.assertEqual(result.returncode, 1, result.stderr)
        return result.stderr.splitlines()[0].split("error: ", 1)[-1]

    def test_what_c_cannot_give_or_take(self):
        main = "fn main() { }\n"
        for source, why in (
                ('export "f" fn f<T>(x: T) { }\n', "cannot be generic"),
                ('export "f" fn f(x: i64) { return x; }\n', "a returned value needs an explicit result type"),
                ('export "f" fn f(x: i64 = 1) { }\n', "parameter x: cannot have a default"),
                ('export "f" fn f(xs: i64[>..]) { }\n', "parameter xs: only fixed-size values cross by value"),
                ('export "f" fn f(xs: i64[>..]&) { }\n', "parameter xs: builders and reusable pools cannot cross an export"),
                ('export "f" fn f() -> i64, i64 { return 1, 2; }\n', "returns at most one value"),
                ('export "f" fn f(xs: i64[:]) -> i64[:] { return xs; }\n', "only a read-only byte slice may be returned to C")):
            with self.subTest(source=source):
                self.assertEqual(self.refused(source + main, "--target", "native", "-o", "program.c"), "export fn f: " + why)
        for source in ('export "f" fn f(a: i32, xs: f64[:], s: const u8[:]) -> const u8[:] { return s; }\n', 'struct P { x: i64, y: f32 }\nexport "f" fn f(p: P&) -> P { return p; }\n'):
            self.native(source + main)

    def test_declarations_that_are_refused(self):
        for source, why in (
                ("let n: i64;\nfn main() { print(n); }\n", "let and const globals require an initializer"),
                ("fn main() { let xs = [1, 2]; print(xs[^1]); }\n", "^ bounds are only valid in slices"),
                ("fn main() { _ = 3; }\n", None), ("fn f(_: i64, _: i64) { }\nfn main() { f(1, 2); }\n", None),
                ('extern "c" { thread_fn f(); }\nfn main() { }\n', None), ("fn main() { defer fn f() { } }\n", None)):
            with self.subTest(source=source):
                told = self.refused(source, "--check")
                if why: self.assertEqual(told, why)

    def test_text_returned_from_a_generic_function_further_out(self):
        self.assertEqual(self.maker(FAR_TEXT), "gosling")
        self.assertEqual(self.run_module().stdout, "five\nfive\ng normal exit 1\ng normal exit 2\nz\n")

    def test_errors_do_not_stop_goosew_itself(self):
        for source, why in (
                ("fn pair() -> i64, i64 { return 1, 2; }\nfn main() { let a, b, c = pair(); print(a, b, c); }\n", "the names need the same number of call results"),
                ("struct N { next: N&<u32 in p>? }\nfn f(p: N[>..]&) { p.push(N { }); }\nfn main() { var p: N[>..] = []; f(&p); }\n", "a pool is a global variable, and there is none called: `p`"),
                ("struct P<T> { a: T }\nfn main() { let p = P<i64>.None; print(p); }\n", "`P<i64>` is not an enum, so it has no variant None"),
                ("var N = 4;\nfn f<N>(x: N) { N = 5; }\nfn main() { f(1); }\n", "`N` names a type, not a variable"),
                ("fn f<N>(x: N) -> i64 { match 4 { N => 1, _ => 2 } }\nfn main() { print(f(1)); }\n", "this is a type, not a value"),
                ("fn main<T>(a: T) { }\n", "main must be nongeneric and take no parameters"), ("fn main(a: i64) { }\n", "main must be nongeneric and take no parameters"),
                ("let a: i64[b.len] = [1];\nlet b: i64[a.len] = [1];\nfn main() { print(a, b); }\n", "this global needs its own value: `b`"),
                ("let a = b;\nlet b = a;\nfn main() { print(a); }\n", "this global needs its own value: `b`"),
                ("struct N { n: N&<u32 in all>? }\nvar all: N[>..] = [];\nfn main() { let i = 0 as u32 in all; print(all & 3); }\n", "operator does not accept these operand types: `N[>..]` and `i64`"),
                ("fn f(x: i64) { f }\nfn main() { f(1); }\n", "a function cannot be returned"),
                ("fn main() { var xs: i64[>..] = []; xs.append(); }\n", "`append` needs more arguments"),
                ("extern fn g(v: fn) -> i64 = \"g\";\nfn main() { print(g(1)); }\n", "a function of another language gets no functions"),
                ("fn main() { var t = 0; t += [1]; print(t); }\n", "value cannot implicitly convert to the required type: got `i64[1]`, expected `i64`"),
                ("fn f() -> i64 { 1 }\nfn main() { let x = 3; print(x < f); }\n", "a function cannot be used as a value"),
                ("thread_fn worker(n: fn) { print(n()); }\nfn main() { thread_spawn(worker, main); }\n", "another thread cannot get a function"),
                ("fn main() { let t = \"abc\"; match t { 0 => {}, _ => {} } }\n", "match requires an integer, bool or enum"),
                ("fn f() -> i64 { 1 }\nfn main() { match &f { 1 => {}, _ => {} } }\n", "match requires an integer, bool or enum"),
                ("fn main() { assert(1); }\n", "condition requires bool or an optional reference"),
                ("fn main() { print(1.5 >> 2); }\n", "operator does not accept these operand types: `f64` and `i64`"),
                ("fn main() { 1 = 2; }\n", "only a variable, a field or an element can be assigned"),
                ("enum E { A, B }\nfn main() { let e = E.A; print(e == 1); }\n", "operator does not accept these operand types: `E` and `i64`"),
                ("var xs: i64[-1];\nfn main() { print(xs.len); }\n", "a size can't be negative"),
                ("export fn f() -> i64 { 1 }\nexport \"f\" fn g() -> i64 { 2 }\nfn main() { }\n", "two exports are called f"),
                ("fn main() { let a, b; }\n", "several names need values"), ("fn main() { assert(; }\nfn f() -> i64 { 1 }\n", "expected an expression"),
                ("fn main() { let x: i64 = []; print(x); }\n", "value cannot implicitly convert to the required type: got `[]`, expected `i64`")):
            with self.subTest(source=source):
                self.assertEqual(self.refused(source, "--check"), why)

    def test_arrays_of_functions_that_call_themselves(self):
        # What isn't needed any more takes no room in the calls below.
        source = ("recursive fn make(n: i64) -> i64[>..] { return [n, n + 1]; }\n"
                  "recursive fn pair(n: i64) -> i64[>..], i64 { if n <= 0 { return [7], 8; } return pair(n - 1); }\n"
                  "recursive fn sums(n: i64) -> i64 { var sum = 0; { var xs: i64[>..] = [n]; for i in 100 { xs.push(i); } sum = xs[0] + xs[100]; } if n > 0 { sum += sums(n - 1); } return sum; }\n"
                  "recursive fn lengths(n: i64) -> i64 { if n <= 0 { return 0; } let value = make(n).len; return lengths(n - 1) + value; }\n"
                  "fn main() { let a, b = pair(3000); print(a[0] + b, \" \", sums(3000), \" \", lengths(3000), \" \", make(4)[1]); }\n")
        for flags in ((), ("--wasm-memory64",)):
            with self.subTest(flags=flags):
                self.assertEqual(self.maker(source, *flags), "gosling")
                self.assertEqual(self.run_module().stdout, "15 4798599 6000 5\n")
        self.assertEqual(self.native(source, "--run"), "15 4798599 6000 5\n")

    def test_arrays_that_need_more_memory_than_there_is(self):
        # 32-bit addresses start again at 0: this has to stop before it writes over something.
        source = ("let SIZE = 200000;\nrecursive fn f(n: i64) -> i64 { var xs: i64[>..] = []; for i in SIZE { xs.push(n); } var bad = 0; if n > 0 { bad = f(n - 1); } for x in xs { if x != n { bad++; } } return bad; }\n"
                  "fn main() { print(f(5)); print(f(400)); }\n")
        self.assertEqual(self.maker(source), "gosling"); done = self.run_module()
        self.assertEqual(done.stdout, "0\n"); self.assertIn("functions that call themselves need more memory than there is", done.stderr)

    def test_references_through_type_parameters(self):
        # The first argument makes T a reference. The others then lend their place, and what has none stays until the statement ends.
        source = ("struct P { x: i64, y: i32 }\nstruct Q { p: P, a: i64[3] }\nvar g: P = P { 1, 2 }; var i = 2; var gs: P[>..] = [P { 3, 4 }, P { 5, 6 }]; var gq = Q { P { 8, 9 }, [1, 2, 3] };\n"
                  "fn same<T>(a: T, b: T) -> T { if i > 3 { a } else { b } }\nfn first(a: P&) -> P& { a }\nfn num(a: i64&) -> i64& { a }\nfn takes(a: P&) { a.x += 100; }\nfn add(a: i64&) { a += 100; }\n"
                  "fn set<T>(a: T, b: T) { a.x = 5; b.x = 6; }\nfn calls() -> i64 { i += 1; return i; }\nfn three<T, U>(a: T, k: U, b: T) -> T { if i + k > 100 { a } else { b } }\n"
                  "fn big<T>(a: T, b: T) -> T { var n = 0; for k in 10 { n += k; } for k in 10 { n += k * 3; } for k in 10 { n += k * 5; } if i + n > 1000 { return a; } return b; }\n"
                  "struct L { k: i64, r: P }\nfn held<T>(n: i64, v: T) -> i64 { n + v.x }\n"
                  "fn main() {\n    let q = Q { P { 1, 1 }, [4, 5, 6] }; takes(same(first(g), q.p)); add(same(num(gq.a[0]), q.a[1])); print(q);\n"
                  "    let r = first(g); takes(big(first(g), r)); print(r); var v = first(g); set(first(g), v); print(v, g);\n"
                  "    takes(three(first(g), calls(), gs[1])); print(gs); i = 1; for k in 3 { var n = k; add(same(num(gq.a[0]), n)); print(n); }\n"
                  "    let s = { let t = P { 7, 7 }; same(first(g), t) }; let l = loop { let t = P { 5, 5 }; break same(first(g), t); }; print(s, l);\n"
                  "    let c = same(if i > 9 { first(g) } else { same(first(g), r) }, P { 11, 12 }); print(c, same({ first(g) }, P { 13, 14 }));\n"
                  "    let k = L { 1, P { 2, 3 } }; print(held(1, same(first(g), k.r))); }\n")
        want = ("Q { P { 101, 1 }, [4, 105, 6] }\nP { 101, 2 }\nP { 6, 2 }P { 5, 2 }\n[P { 3, 4 }, P { 105, 6 }]\n100\n101\n102\nP { 7, 7 }P { 5, 5 }\nP { 11, 12 }P { 13, 14 }\n3\n")
        self.assertEqual(self.maker(source), "gosling"); self.assertEqual(self.run_module().stdout, want)
        self.assertEqual(self.native(source, "--run"), want)

    def test_blocks_inside_blocks_of_the_same_function(self):
        source = ("fn main() {\n    var n = 0; fn twice<F>() { F(); F(); n += 1; }\n    fn with<F>(x: i64) -> i64 { let y = x + 1; return F(y) + y; }\n"
                  "    twice() { let k = n; twice() { print(k, n, \" \"); twice() { n += 10; }; }; };\n    print(with(1) { a => with(a) { b => with(b) { c => a * 100 + b * 10 + c } } });\n"
                  "    fn early() -> i64 { twice() { twice() { if n > 200 { return n; } n += 50; }; }; return 0; }\n    print(early(), \" \", n);\n}\n")
        self.assertEqual(self.native(source, "--run"), "00 \n021 \n4343 \n4364 \n243\n238 238\n")
        self.assertEqual(self.refused("fn main() { fn f(n: i64) -> i64 { if n < 2 { return n; } return f(n - 1) + f(n - 2); } print(f(5)); }\n"), "a function inside a function that calls itself is not supported")

    def test_results_that_are_dropped(self):
        source = ("struct Size { width: i64, height: i64 }\nfn two() -> i64, i64 { return 3, 4; }\n"
                  "fn main() { var size = Size { width: 1, height: 2 }; var wide, _ = two(); size.width, _ = two(); _, size.height = two(); _ = 7; print(wide, size); }\n")
        self.assertEqual(self.native(source, "--run"), "3Size { 3, 4 }\n")
        self.assertEqual(self.refused(source.replace("wide, _ =", "wide, other ="), "--check"), "assignment target is unknown")

    def test_several_results_that_hold_arrays(self):
        # What a place held before its new array, and what a later `return` gives, must not be mixed up with others.
        source = ("struct T { a: i64, s: u8[] }\n"
                  "recursive fn mk(n: i64) -> i64[>..] { var o: i64[>..] = []; for k in (n & 7) + 1 { o.push(n * k + 3); } return o; }\n"
                  "recursive fn f1(n: i64) -> i64[>..], i64[>..] { return [1], [2]; }\n"
                  "recursive fn f0(n: i64) -> i64[>..], i64[>..] { { let a, b = f1(n - 1); } return mk(n), mk(4); }\n"
                  "fn two(n: i64) -> u8[], i64 { if n > 9000 { return str(\"s\", n), 1; } return \"t2\", 5; }\n"
                  "fn one(n: i64) -> u8[] { if n > 9000 { return str(\"s\", n); } return \"t2\"; }\n"
                  "fn g1(n: i64) { let a, b = two(n); let t = T { 1, str(\"s\", 7) }; print(a, t, b); }\n"
                  "fn g2(n: i64) { let a = one(n); let t: u8[>..] = \"uvw\"; print(a, t); }\n"
                  "fn g3(n: i64) { let a = loop { if n > 9000 { let s = str(\"s\", n); break s; } let u = str(\"u\", n); break u; }; let t: u8[>..] = \"uvw\"; print(a, t); }\n"
                  "fn main() { let b, c = f0(3); print(b, c); for n in [1, 9999] { g1(n); g2(n); g3(n); } }\n")
        want = '[3, 6, 9, 12][3, 7, 11, 15, 19]\nt2T { 1, "s7" }5\nt2uvw\nu1uvw\ns9999T { 1, "s7" }1\ns9999uvw\ns9999uvw\n'
        self.assertEqual(self.maker(source), "gosling"); self.assertEqual(self.run_module().stdout, want)
        self.assertEqual(self.native(source, "--run"), want)

    def test_results_of_a_call_are_returned(self):
        source = "fn both(a: i64) -> i64, i64 { return a, a + 1; }\nfn pair() { return both(1); }\nfn main() { let x, y = pair(); print(x, \" \", y); }\n"
        self.assertEqual(self.native(source, "--run"), "1 2\n")

    def test_constants_that_name_others_twice(self):
        # Each doubles the work of the one before when nothing is remembered.
        source = "let C0 = 1;\n" + "".join(f"let C{i} = C{i - 1} + C{i - 1} - C{i - 1};\n" for i in range(1, 60)) + "fn main() { let xs: i64[C59] = [7]; print(xs[0], \" \", C59); }\n"
        self.assertEqual(self.native(source, "--run"), "7 1\n")

    def test_large_arrays_in_c(self):
        source = ("var table: i64[4000000] = [0; 4000000];\nvar more: u8[20000000] = [3; 20000000];\n"
                  "fn main() { var sum: i64 = 0; for i in 0..4000000 { table[i] = i; } for v in table { sum += v; } print(sum, \" \", table[3999999], \" \", more[19999999]); }\n")
        self.assertEqual(self.native(source, "--run"), "7999998000000 3999999 3\n")

    def test_a_text_that_names_its_own_length(self):
        source = "fn main() { var log: u8[>..] = str(\"ab\"); log.format(\":\", log.len); log.format(\"/\", log.len, \"/\", log); print(log); }\n"
        self.assertEqual(self.native(source, "--run"), "ab:3/5/ab:3/5/\n")


if __name__ == "__main__":
    unittest.main()
