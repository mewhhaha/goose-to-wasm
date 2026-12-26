#!/usr/bin/env python3
"""Qualify Wasm small-struct SROA and multi-value returns."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = Path(os.environ.get("GOOSE_STDLIB", COMPILER.parent / "stdlib")).resolve()
WASMTIME_HOST = ROOT / "host/rust/target/release/goose-wasmtime"


def run_wasm(wasm: Path) -> subprocess.CompletedProcess[bytes]:
    if WASMTIME_HOST.is_file():
        return subprocess.run([WASMTIME_HOST, wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    return subprocess.run(["node", ROOT / "scripts/run_wasm.mjs", wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class WasmSroaAndMultiValue(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def build_native(self, source: str) -> Path:
        src = self.work / "prog.goose"
        src.write_text(source)
        out_bin = self.work / "prog"
        res = subprocess.run(
            [str(ROOT / ".venv/bin/python"), str(ROOT / "scripts/goose_wasm.py"), "build",
             "--backend", "native", "--cc", "clang", "--jobs", "1",
             "--goose", str(COMPILER), "--stdlib", str(STDLIB), "-O2",
             "--build-dir", str(self.work / "nat"), "-o", str(out_bin), str(src)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out_bin

    def emit_wasm(self, source: str, *extra: str, opt: str = "-O2", name: str = "prog.wasm") -> Path:
        src = self.work / "prog.goose"
        src.write_text(source)
        out = self.work / name
        res = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", opt, *extra, "-o", str(out)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out

    def check_matches_native(self, source: str, expected: str):
        nat_bin = self.build_native(source)
        nat = subprocess.run([str(nat_bin)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        self.assertEqual(nat.stdout, expected)
        for extra, name in [
            (("--wasm-bundled-host",), "prog32.wasm"),
            (("--wasm-memory64", "--wasm-bundled-host"), "prog64.wasm"),
        ]:
            wasm = self.emit_wasm(source, *extra, name=name)
            res = run_wasm(wasm)
            self.assertEqual(res.returncode, 0, f"{name}: {res.stderr.decode(errors='replace')}")
            self.assertEqual(res.stdout.decode(), expected, name)

    def test_indexed_snapshot(self):
        source = """struct Str {
    start: i64, len: i64, hash: u32 = 0, atom: i32 = -1,
    chain: i32 = -1, hashed: bool = false, managed: bool = false,
}
struct Pool { xs: Str[>..] = [] }
fn main() {
    var pool = Pool {};
    pool.xs.push(Str { start: 17, len: 4, managed: true });
    let saved = pool.xs[0];
    pool.xs[0].len = 9;
    pool.xs[0].managed = false;
    print(saved.start, " ", saved.len, " ", saved.managed, " ", pool.xs[0].len);
}
"""
        self.check_matches_native(source, "17 4 true 9\n")
        # In memory64, push can copy the packed record once. The indexed
        # read must not emit a second i64.const 30 followed by memory.copy.
        code = (self.work / "prog64.wasm").read_bytes()
        self.assertLessEqual(code.count(b"\x42\x1e\xfc\x0a\x00\x00"), 1)

    def test_multivalue_and_frame_free_codegen(self):
        source = """struct Vec3 { x: f64, y: f64, z: f64 }
struct Pair { a: i64, b: i64 }

// Non-trivial bodies so optimizer keeps them as real calls to exercise ABI.
fn step_vec(x: f64, y: f64, z: f64, k: i64) -> Vec3 {
    var v = Vec3 { x: x, y: y, z: z };
    var i: i64 = 0;
    while i < k {
        let nx = v.x * 1.0001 + v.y * 0.25;
        let ny = v.y * 0.9999 - v.z * 0.125;
        let nz = v.z + v.x * 0.0625;
        v = Vec3 { x: nx, y: ny, z: nz };
        i++;
    }
    return v;
}

fn step_pair(a: i64, b: i64, n: i64) -> Pair {
    var p = Pair { a: a, b: b };
    var i: i64 = 0;
    while i < n {
        p = Pair { a: p.b, b: p.a + p.b };
        i++;
    }
    return p;
}

fn sum_pairs(xs: const Pair[:]) -> i64 {
    var total: i64 = 0;
    for item in xs {
        total += item.a * 3 + item.b;
    }
    return total;
}

fn main() {
    let v = step_vec(1.0, 2.0, 3.0, 4);
    let p = step_pair(1, 1, 10);
    let direct_z = step_vec(2.0, 1.0, 0.5, 3).z;
    step_pair(3, 4, 2);
    var arr: Pair[3] = [Pair { a: 1, b: 2 }, Pair { a: 3, b: 4 }, p];
    print(p.a, " ", p.b, " ", sum_pairs(arr), " ", (v.x * 1000.0) as i64, " ", (direct_z * 1000.0) as i64);
}
"""
        self.check_matches_native(source, "89 144 429 2429 920\n")

        # Verify Wasm type & code sections directly (no external disassembler required).
        def parse_wasm_funcs(path: Path):
            data = path.read_bytes()
            def read_leb(pos: int):
                res = 0; shift = 0
                while True:
                    b = data[pos]; pos += 1
                    res |= (b & 0x7f) << shift
                    if not (b & 0x80): return res, pos
                    shift += 7
            tmap = {0x7f: "i32", 0x7e: "i64", 0x7d: "f32", 0x7c: "f64", 0x7b: "v128"}
            pos = 8; types = []; func_types = []; bodies = []
            while pos < len(data):
                sid = data[pos]; pos += 1
                slen, pos = read_leb(pos); end = pos + slen
                if sid == 1:
                    cnt, pos = read_leb(pos)
                    for _ in range(cnt):
                        pos += 1  # 0x60
                        np, pos = read_leb(pos); ps = tuple(tmap.get(data[pos + i], "?") for i in range(np)); pos += np
                        nr, pos = read_leb(pos); rs = tuple(tmap.get(data[pos + i], "?") for i in range(nr)); pos += nr
                        types.append((ps, rs))
                elif sid == 3:
                    cnt, pos = read_leb(pos)
                    for _ in range(cnt):
                        ti, pos = read_leb(pos); func_types.append(ti)
                elif sid == 10:
                    cnt, pos = read_leb(pos)
                    for _ in range(cnt):
                        bsz, pos = read_leb(pos); bodies.append(data[pos:pos + bsz]); pos += bsz
                pos = end
            return [(types[ti], body) for ti, body in zip(func_types, bodies)]

        for extra, name in [
            (("--wasm-bundled-host",), "mv32.wasm"),
            (("--wasm-memory64", "--wasm-bundled-host"), "mv64.wasm"),
        ]:
            wasm = self.emit_wasm(source, *extra, name=name)
            funcs = parse_wasm_funcs(wasm)
            found_vec = False
            found_pair = False
            for (params, results), body in funcs:
                if results == ("f64", "f64", "f64"):
                    found_vec = True
                    # Must not allocate activation stack frame (global.set 0 = 0x24 0x00)
                    # or spill/load f64 fields (f64.load = 0x2b, f64.store = 0x39).
                    self.assertNotIn(b"\x24\x00", body, f"{name}: step_vec allocated stack frame")
                    self.assertNotIn(b"\x2b", body, f"{name}: step_vec loaded f64 from memory")
                    self.assertNotIn(b"\x39", body, f"{name}: step_vec stored f64 to memory")
                elif results == ("i64", "i64"):
                    found_pair = True
                    self.assertNotIn(b"\x24\x00", body, f"{name}: step_pair allocated stack frame")
                    self.assertNotIn(b"\x37", body, f"{name}: step_pair stored i64 to memory")
            self.assertTrue(found_vec, f"{name}: Vec3 multi-value body not found")
            self.assertTrue(found_pair, f"{name}: Pair multi-value body not found")

    def test_swap_compound_narrow_and_padding(self):
        source = """struct Narrow { a: u8, b: i8, c: u16, ok: bool }
struct Padded { tag: u8, val: i64, flag: bool }

fn make_narrow(x: i64) -> Narrow {
    var n = Narrow { a: (x + 250) as u8, b: (x - 130) as i8, c: (x + 65530) as u16, ok: (x & 1) == 0 };
    if x > 100 { n.a += 1; }
    return n;
}

fn make_padded(t: u8, v: i64, f: bool) -> Padded {
    var p = Padded { tag: t, val: v, flag: f };
    if v < 0 { p.val = -p.val; }
    return p;
}

fn accept_padded(p: Padded) -> i64 {
    var r = p.val + (p.tag as i64);
    if p.flag { r += 1000; }
    return r;
}

fn main() {
    var n = make_narrow(10);
    n.a += 250;
    n.a++;
    n.b -= 10;
    n.b--;
    n.c += 20;
    // Self-referential swap in place
    n = Narrow { a: (n.c & 255) as u8, b: n.a as! i8, c: n.a as u16, ok: !n.ok };
    var p: Padded;
    p = make_padded(7, -42, true);
    var arr: Padded[2] = [Padded { tag: 1, val: 2, flag: false }, Padded { tag: 3, val: 4, flag: true }];
    arr[0] = p;
    arr[1] = make_padded(9, 10, false);
    let r1 = accept_padded(p);
    let r2 = accept_padded(arr[0]);
    let r3 = accept_padded(arr[1]);
    print(n.a, " ", n.b, " ", n.c, " ", n.ok, " ", r1, " ", r2, " ", r3);
}
"""
        self.check_matches_native(source, "24 -1 255 false 1049 1049 19\n")

    def test_outlined_wide_record_preserves_old_fields(self):
        # The right side needs the original values even as fields swap.
        # Exercise the last scalar slot, a default, and the memory fallback.
        for count in (16, 17):
            fields = ", ".join(f"v{i}: i64 = 0" for i in range(count))
            last = f"v{count-1}"
            source = f"""struct Record {{ {fields} }}
fn rotate(value: i64, steps: i64) -> Record {{
    var rec = Record {{ v0: value, v5: 9, {last}: value + 1 }};
    var at: i64 = 0;
    while at < steps {{
        rec = Record {{ v0: rec.{last}, {last}: rec.v0 + 2 }};
        at++;
    }}
    return rec;
}}
fn main() {{
    let a = rotate(20, 3);
    print(a.v0, " ", a.{last}, " ", a.v5);
}}
"""
            for memory in ((), ("--wasm-memory64",)):
                with self.subTest(count=count, memory=memory):
                    wasm = self.emit_wasm(source, "--wasm-outline", *memory)
                    run = run_wasm(wasm)
                    self.assertEqual((run.returncode, run.stdout), (0, b"23 24 0\n"), run.stderr)

    def test_slice_and_ref_fields_sroa(self):
        source = """struct Cursor { data: const u8[:], pos: i64 }
struct RefBox { r: i64&, tag: i64 }

fn make_cursor(s: const u8[:], start: i64) -> Cursor {
    var c = Cursor { data: s, pos: start };
    if c.pos < 0 { c.pos = 0; }
    return c;
}

fn sum_bytes(s: const u8[:]) -> i64 {
    var acc: i64 = 0;
    for ch in s { acc += ch as i64; }
    return acc;
}

fn main() {
    var cur = make_cursor("abcdef", 1);
    var loop_sum: i64 = 0;
    for ch in cur.data { loop_sum += ch as i64; }
    cur.data = cur.data[2..];
    cur.pos += 1;
    let slice_sum = sum_bytes(cur.data);
    let byte_at = cur.data[cur.pos] as i64;

    var x: i64 = 10;
    var y: i64 = 200;
    var box = RefBox { r: x, tag: 3 };
    box.r = 40;
    box.r += 5;
    box.tag++;
    box.r .= y;
    box.r += 7;
    print(loop_sum, " ", slice_sum, " ", byte_at, " ", x, " ", y, " ", box.tag);
}
"""
        self.check_matches_native(source, "597 402 101 45 207 4\n")

    def test_escapes_closures_enums_and_tuples(self):
        source = """struct Pt { x: i64, y: i64 }
enum Shape {
    Circle { r: i64, tag: i64 },
    Rect { w: i64, h: i64 },
}

fn make_pt(x: i64, y: i64) -> Pt {
    var p = Pt { x: x, y: y };
    if x < 0 { p.x = -p.x; }
    return p;
}

fn make_pt_fnval(x: i64, y: i64) -> Pt {
    var p = Pt { x: x + 1, y: y + 2 };
    if x < 0 { p.x = 0; }
    return p;
}

fn apply_pt(f: fn(i64, i64) -> Pt, x: i64, y: i64) -> Pt {
    return f(x, y);
}

fn make_circle(r: i64) -> Shape.Circle {
    var c = Shape.Circle { r: r, tag: r * 2 };
    if r < 0 { c.r = 0; }
    return c;
}

fn make_pair(a: i64, b: i64) -> Pt, i64 {
    return Pt { x: a, y: b }, a + b;
}

fn inc(v: i64&) { v += 10; }
fn shift(p: Pt&) { p.x += 100; p.y += 200; }

fn area(s: const Shape) -> i64 {
    return match s {
        Circle c => c.r * c.r + c.tag,
        Rect r => r.w * r.h,
    };
}

fn main() {
    // Escapes via &p and &p.x and ref params
    var a = make_pt(3, 4);
    shift(a);
    var b = make_pt(5, 6);
    inc(b.x);
    let r = &b.y;
    r += 1;

    // Captured by nested function
    var cap = make_pt(7, 8);
    fn add_cap(k: i64) -> i64 { return cap.x + cap.y + k; }
    let cap_res = add_cap(5);

    // Function value (F_VALUE_USED) fallback
    let fv = apply_pt(make_pt_fnval, 10, 20);

    // Enum variant from multi-value helper + match binder SROA
    let s1: Shape = make_circle(6);
    let s2: Shape = Shape.Rect { w: 4, h: 9 };

    // Tuple multi-binding into SROA local
    let tp, tsum = make_pair(11, 22);

    print(a.x, " ", a.y, " ", b.x, " ", b.y, " ", cap_res, " ", fv.x, " ", fv.y, " ", area(s1), " ", area(s2), " ", tp.x + tp.y, " ", tsum);
}
"""
        self.check_matches_native(source, "103 204 15 7 20 11 22 48 36 33 33\n")

    def test_push_and_array_element_assign_sroa(self):
        source = """struct Ev { a: i32, b: i32, tag: u8 }

fn make_ev(a: i32, b: i32, tag: u8) -> Ev {
    var e = Ev { a: a, b: b, tag: tag };
    if a < 0 { e.a = -e.a; }
    return e;
}

fn push_side(xs: Ev[>..]&, x: i32) -> i32 {
    xs.push(Ev { a: x, b: x + 1, tag: 9 });
    return xs.len as i32;
}

fn main() {
    var xs: Ev[>..] = [];
    // Direct SROA push of record literal, SROA local, multi-value call, and side-effecting push
    xs.push(Ev { a: 10, b: 20, tag: 1 });
    let local_ev = Ev { a: 30, b: 40, tag: 2 };
    xs.push(local_ev);
    xs.push(make_ev(-50, 60, 3));
    // Field initializer mutates xs before outer push reserves its slot
    xs.push(Ev { a: push_side(xs, 70), b: xs.len as i32, tag: 4 });
    // Self-referential swap in array element
    xs[0] = Ev { a: xs[0].b, b: xs[0].a, tag: xs[0].tag + 10 };
    var sum: i64 = 0;
    for e in xs {
        sum = sum * 7 + (e.a as i64) + (e.b as i64) * 3 + (e.tag as i64);
    }
    print(xs.len, " ", xs[0].a, " ", xs[0].b, " ", xs[0].tag, " ", xs[3].a, " ", xs[4].a, " ", xs[4].b, " ", sum);
}
"""
        self.check_matches_native(source, "5 20 10 11 70 4 4 212078\n")

    def test_results_in_place(self):
        source = """struct Big { v: u64[20], n: i64 }
var log: i64 = 0;
fn filled(k: u64) -> Big {
    var b = Big { v: [k; 20], n: 1 };
    b.v[3] = k + 1;
    return b;
}
// Every exit returns one variable, which is read while it is assigned again.
fn twice(k: u64) -> Big {
    let base = filled(k);
    var a = if k > 1 { base } else { filled(9) };
    let c = if base.n > 1 { a } else { a };
    a.v[0] = 77;
    a = c;
    if k == 3 { return a; }
    a.n = 5;
    return a;
}
fn deferred(k: u64) -> Big {
    var b = filled(k);
    defer { b.v[3] = 1000; log += 1; }
    if k > 2 { b.n = 7; return b; }
    return b;
}
fn swapped(a: const u64[5]&) -> u64[5] {
    return [a[4], a[3], a[2], a[1], a[0] + 1];
}
fn main() {
    var total: u64 = 0;
    var m = filled(1);
    for i in 1..5 {
        let q = twice(i as! u64);
        m = deferred(m.v[3]);
        total += q.v[0] + q.v[3] * 10 + m.v[3] * 100;
        if q.n == 5 { total += 10000; }
    }
    var s: u64[5] = [1, 2, 3, 4, total];
    s = swapped(s);
    s = [s[4], s[0], s[1], s[2], s[3]];
    print(total, " ", m.v[2], " ", m.v[3], " ", m.n, " ", log);
    print(s[0], " ", s[1], " ", s[2], " ", s[3], " ", s[4]);
}
"""
        self.check_matches_native(source, "32038 5 6 7 4\n2 32038 4 3 2\n")

    def test_array_literals_need_no_clearing(self):
        source = """struct Limbs { v: u64[9] }
fn next(a: const Limbs&, k: u64) -> Limbs {
    let t: u64[9] = [a.v[8] ^ k, a.v[0] + k, a.v[1] * 3, a.v[2] + 1, a.v[3], a.v[4], a.v[5] - k, a.v[6], a.v[7]];
    return Limbs { v: t };
}
fn main() {
    var a = Limbs { v: [1, 2, 3, 4, 5, 6, 7, 8, 9] };
    for i in 9 { a = next(a, i as! u64); }
    for x in a.v { print(x); }
}
"""
        for extra, name in [((), "prog32.wasm"), (("--wasm-memory64",), "prog64.wasm")]:
            code = self.emit_wasm(source, *extra, name=name).read_bytes()
            self.assertNotIn(b"\xfc\x0b\x00", code, "memory.fill")
    def test_filled_arrays_are_written_once(self):
        source = """fn touch(b: u8[:], k: i64) -> i64 { b[k] += 1; return b[k] as! i64; }
fn main() {
    var n: i64 = 5;
    for i in 3 { n += i; }
    var a: u8[4096] = [n as! u8; 4096];
    print(touch(a, n), " ", touch(a, n), " ", a[4095]);
}
"""
        code = self.emit_wasm(source).read_bytes()
        self.assertEqual(code.count(b"\xfc\x0b\x00"), 1, "memory.fill")
        self.assertNotIn(b"\x41\x80\x20\xfc\x0a", code, "i32.const 4096, memory.copy")
        self.check_matches_native(source, "9 10 8\n")

    def test_offsets_of_elements_are_in_the_access(self):
        source = """struct S { a: u32, v: u64[4], b: u8[6], f: f32[3], n: i16[2][3] }
fn work(s: S&, w: const u64[4]&, rest: u64[:], k: i64) -> u64 {
    s.v[1] = w[3] + w[2];
    s.v[2] += w[1] ^ s.v[1];
    s.v[3] -= s.v[2];
    s.b[5] = s.b[4] + 1;
    s.b[3] *= 3;
    s.f[2] = s.f[1] * 2.0;
    s.n[2][1] = s.n[1][1] - 7;
    s.n[1][0] += 2;
    rest[2] = rest[1] + rest[0];
    var total: u64 = 0;
    for i in k { total = total * 3 + s.v[i] + s.v[2] + rest[2]; }
    return total + (s.b[5] as u64) + (s.n[2][1] as! u64);
}
fn main() {
    var s = S { a: 7, v: [1, 2, 3, 4], b: [1, 2, 3, 4, 5, 6], f: [0.5, 1.5, 2.5], n: [[1, 2]; 3] };
    var w: u64[4] = [9, 8, 7, 6];
    var rest: u64[>..] = [5, 6, 7];
    for i in 3 { print(work(s, w, rest[..], i + 2)); w[i] = s.v[3]; }
    print(s.a, " ", s.v, " ", s.b, " ", s.f, " ", s.n, " ", rest);
}
"""
        native = subprocess.run([self.build_native(source)], capture_output=True, text=True, timeout=30)
        self.assertEqual(native.returncode, 0, native.stderr)
        self.check_matches_native(source, native.stdout)
        # i32.const c, i32.add and a load or a store of the element there.
        added = re.compile(rb"\x41[\x01-\x3f]\x6a[\x28-\x2b\x2d-\x2f][\x00-\x03]\x00")
        self.assertEqual(added.findall(self.emit_wasm(source).read_bytes()), [])

    def test_small_arrays_need_no_memory(self):
        source = """fn mix(t: u64[6]&, x: u64) {
    t[0] += x; t[1] ^= t[0] >> 3; t[2] += t[1] * 5; t[3] = t[3] - t[2]; t[4] |= t[3] << 2; t[5] = t[4] + t[0];
    t[0] = t[0] * t[5] + (t[1] & t[2]); t[1] += t[0] >> 7; t[2] ^= t[1] << 1; t[3] += t[2] & 0xFFFF;
    t[4] = t[4] * 3 + t[3]; t[5] ^= t[4] >> 11; t[0] += t[5]; t[1] = t[1] ^ t[0]; t[2] -= t[1];
    t[3] = t[3] * t[2] + 1; t[4] += t[3] >> 5; t[5] += t[4] ^ t[2]; t[0] ^= t[5] << 3; t[1] += t[0] | 1;
}
fn work(a: u64, b: u64) -> u64 {
    var t: u64[6] = [a, b, a ^ b, 3, 5, 0];
    mix(t, a);
    mix(t, b + t[2]);
    let sign: i8[2] = [-1, 1];
    var flags = [false; 3];
    flags[1] = t[3] > t[4];
    if flags[1] && !flags[0] { t[2] += 9; }
    return t[0] ^ t[1] + t[2] ^ t[3] - t[4] ^ t[5] + (sign[0] as i64 + sign[1] as i64) as! u64;
}
fn main() {
    var x: u64 = 0;
    for i in 20 { x = work(x + i as! u64, i as! u64 * 77); }
    print(x);
}
"""
        native = subprocess.run([self.build_native(source)], capture_output=True, text=True, timeout=30)
        self.assertEqual(native.returncode, 0, native.stderr)
        self.check_matches_native(source, native.stdout)
        # An i64.store of the sixth element of an array.
        self.assertNotIn(b"\x37\x03\x28", self.emit_wasm(source).read_bytes())

    def test_arrays_that_need_memory_keep_it(self):
        source = """fn add(t: i32[4]&, k: i64) { t[k] += 1; t[0] += t[3]; }
fn last(t: const i32[4]&) -> i32 { return t[3]; }
fn main() {
    var a: i32[4] = [1, 2, 3, 4];
    for k in 4 { add(a, k); a[1] += last(a); }
    let copy = a;
    a[2] = 50;
    print(a, " ", copy, " ", copy[3]);
    var b: u8[3] = [1, 2, 3];
    let whole = &b;
    whole[1] = 9;
    print(b[1], " ", b.len);
    var c: f64[2] = [0.5, 1.5];
    fn twice(x: f64) -> f64 { return c[0] * x + c[1]; }
    c[1] = 4.0;
    print(twice(2.0));
    for turn in 3 {
        var d = [0 as u16; 5];
        d[turn + 1] = 7;
        let e: u16[2] = [d[1], d[3]];
        d[4] += e[0] + e[1];
        print(d, " ", e[1]);
    }
    var i: i64 = 2;
    var g: i64[3] = [i, i + 1, i * 2];
    i = g[2]; g[0] = i; g[1] += g[0];
    print(g[0], " ", g[1], " ", g[2]);
}
"""
        native = subprocess.run([self.build_native(source)], capture_output=True, text=True, timeout=30)
        self.assertEqual(native.returncode, 0, native.stderr)
        self.check_matches_native(source, native.stdout)

    def test_filled_arrays_of_all_sizes(self):
        source = """struct P { x: i32, y: f64 }
fn seen(a: i64) -> i64 { print("seen ", a); return a; }
inline fn made(v: u32) -> u32[20] { return [v; 20]; }
fn main() {
    var k: i64 = 5;
    for i in 3 { k += i; }
    var b: u64[5] = [k as! u64; 5];
    var c: u16[40] = [seen(k) as! u16; 40];
    let p = P { x: k as! i32, y: 0.5 };
    var d: P[3] = [p; 3];
    var e: P[12] = [p; 12];
    b = [b[2] * 2; 5];
    c = [c[7] + 1; 40];
    d[1].x = 9;
    d = [d[1]; 3];
    e[11].y = 3.0;
    e = [e[11]; 12];
    var g: i32[2][4] = [[k as! i32, 1]; 4];
    g[2][0] += 4;
    g = [g[2]; 4];
    var q = made(k as! u32);
    q = made(q[3] + 1);
    print(b[0], " ", b[4], " ", c[0], " ", c[39], " ", d[0].x, " ", d[2].x, " ", e[0].y, " ", e[11].x, " ", g[3][0], " ", g[0][1], " ", q[0], " ", q[19]);
}
"""
        self.check_matches_native(source, "seen 8\n16 16 9 9 9 9 3.0 8 12 1 9 9\n")

    def test_numbers_written_by_bytes(self):
        source = """fn big(b: u8[:], at: i64, x: u32) {
    let c = b[at..];
    assert(c.len >= 4);
    c[0] = (x >> 24) as! u8;
    c[1] = (x >> 16) as! u8;
    c[2] = (x >> 8) as! u8;
    c[3] = x as! u8;
}
fn mixed(b: u8[16]&, x: i64) {
    b[9] = (x >> 40) as! u8;
    b[8] = (x >> 32) as! u8;
    b[11] = (x >> 56) as! u8;
    b[10] = (x >> 48) as! u8;
    b[12] = x as! u8;
    b[13] = x as! u8;
}
fn main() {
    var k: u32 = 0x81a2c3d4;
    for i in 3 { k += i as! u32; }
    var a: u8[16] = [0; 16];
    big(a, 1, k);
    mixed(a, 0x0102030405060708 * (k & 1) as! i64);
    for x in a { print(x as i64); }
    let l: u8[7] = [k as! u8, (k >> 8) as! u8, (k >> 16) as! u8, (k >> 24) as! u8, 9, (k >> 8) as! u8, k as! u8];
    for x in l { print(x as i64); }
}
"""
        self.check_matches_native(source, "".join(f"{x}\n" for x in [0, 129, 162, 195, 215, 0, 0, 0, 4, 3, 2, 1, 8, 8, 0, 0, 215, 195, 162, 129, 9, 195, 215]))
        code = (self.work / "prog32.wasm").read_bytes()
        self.assertGreaterEqual(code.count(b"\x36\x00"), 3, "i32.store align=1")


if __name__ == "__main__":
    unittest.main()
