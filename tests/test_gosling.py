#!/usr/bin/env python3
"""`goosew --compiler gosling`: gosling makes the Wasm, and goosew what gosling can't."""
import json
import os
from pathlib import Path
import subprocess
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

    def test_the_switch(self):
        self.assertEqual(self.maker(PROGRAM), "gosling")
        self.assertEqual(self.maker(PROGRAM, GOOSEW_COMPILER="classic"), "goose")
        self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, GOOSEW_COMPILER="gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, "--compiler=classic", GOOSEW_COMPILER="gosling"), "goose")
        result = self.goosew(PROGRAM, GOOSEW_COMPILER="other")
        self.assertEqual((result.returncode, result.stderr), (2, "goosew: GOOSEW_COMPILER must be classic, gosling or gosling-only\n"))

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
        self.assertIn("this keeps the value that it was given: `v`", result.stderr)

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

    def test_own_errors(self):
        # Also in functions that nothing uses, and with the reason where it is elsewhere.
        text = ("fn unused(names: i64[>..]&) -> i64 {\n\tlet first = &names[0]; names.pop();\n\treturn first + 1;\n}\n"
                "fn main() { print(1); }\n")
        result = self.goosew(text, "--compiler", "gosling-only", "--color", "never")
        self.assertEqual(result.returncode, 1)
        self.assertRegex(result.stderr, r"program\.goose:3:\d+: error: a reference is used after its array got shorter\n   3 \|     return first \+ 1;\n"
                                        r"     \| +\^~*\n  note: it got shorter at program\.goose:2:31\n   2 \|     let first = &names\[0\]; names\.pop\(\);\n     \| {34}\^~~\n")
        error, = json.loads(self.goosew(text, "--compiler", "gosling-only", "--error-format", "json").stderr)
        self.assertEqual((error["severity"], error["line"]), ("error", 3))
        self.assertRegex(error["notes"][0], r"it got shorter at program\.goose:2:31$")

    def test_copied_distances_lead_to_the_same(self):
        self.assertEqual(self.maker(COPIED, "--compiler", "gosling-only"), "gosling")
        self.assertEqual(self.run_module().stdout, COPIED_OUTPUT)

    def test_what_gosling_cannot_compile_goes_to_goosew(self):
        self.assertEqual(self.maker(CHANGED, "--compiler", "gosling"), "goose")
        self.assertEqual(self.run_module().stdout, "-1\n")
        result = self.goosew(CHANGED, "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("error", result.stderr)

    def test_errors_are_those_of_goosew(self):
        wrong = 'fn main() { let x: i32 = "a"; print(x); }\n'
        classic, gosling = self.goosew(wrong), self.goosew(wrong, "--compiler", "gosling")
        self.assertEqual((gosling.returncode, gosling.stderr), (classic.returncode, classic.stderr))
        self.assertEqual(classic.returncode, 1)

    def test_wrong_programs_are_refused(self):
        wrong = {
            "more elements than the array has room for": "fn main() { var a: u8[..2] = [1, 2, 3]; print(a.len); }",
            "a different number of results": "fn two() -> i64, i64 { return 1, 2; }\nfn main() { var a = 0; var b = 0; var c = 0; a, b, c = two(); }",
            "the end of this function gives no result": "var g = 3;\nfn f(n: i64) -> i64 { if n > 0 { return 1; } }\nfn main() { g -= 5; print(f(g)); }",
            "a default can't use a parameter": "let a = 5;\nfn f(a: i64, b: i64 = a) -> i64 { a + b }\nfn main() { print(f(1)); }",
            "earlier patterns take this already": "fn f(x: i64) { print(match x { 0..5 => 1, 2..4 => 2, _ => 0 }); }\nfn main() { for i in 9 { f(i); } }",
            "a pattern needs a constant": "var W = 1;\nfn main() { for i in 9 { print(match i { W => 1, _ => 0 }); } }",
            "this is not in the array": "fn main() { let a = [1, 2, 3]; print(a[3]); }",
            "elements with references can't be bytes": "struct S { r: i64& }\nfn main() { var n = 1; let s = [S { n }]; print(s.bytes_of().len); }",
            "a reference is used after its array got shorter": "fn main() { var a: i64[>..<] = [1]; let r: i64& = a[0]; a.clear(); print(r); }",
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
            "in the order of their declaration": "var n = 0;\nfn next() -> i64 { n += 1; return n; }\nstruct S { a: i64, b: i64 }\nfn main() { let s = S { b: next(), a: next() }; print(s.a); }",
            "a distance can only lead into": "struct N { next: N&<u32>? }\nfn main() { var a: N[>..] = [N { null }]; var b: N[>..] = [N { null }]; a[0].next .= b[0]; }",
        }
        for message, source in wrong.items():
            with self.subTest(message=message):
                result = self.goosew(source, "--compiler", "gosling-only")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stderr)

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

    def test_threads_give_their_errors(self):
        # The host writes an address and a length as wide as the memory's addresses.
        source = ("thread_fn bad(n: i64) { let zero: i64 = n - 1; print(n / zero); }\n"
                  "fn main() { var why: u8[>..] = []; let fine = thread_wait(thread_spawn_contained(bad, 1), why); print(fine, \" \", why); }\n")
        for memory in ([], ["--wasm-memory64"]):
            with self.subTest(memory=memory):
                self.assertEqual(self.maker(source, "--compiler", "gosling-only", *memory), "gosling")
                self.assertEqual(self.run_module().stdout, "false division by zero (line 1)\n")


if __name__ == "__main__":
    unittest.main()
