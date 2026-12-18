#!/usr/bin/env python3
"""Upstream Goose fixes after v2026.6 (through 756766ce), and the open reports they leave.

fixtures/upstream-756766ce holds upstream's own tests, unchanged. The sources
below are ours, for the cases upstream has no test of.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
FIXTURES = Path(__file__).resolve().parent / "fixtures/upstream-756766ce"
STDLIB = ROOT / "stdlib"
NARROW = "optional reference must be narrowed before dereferencing"
LINKED = "cannot be received as Node[>..<]: a link stored between its elements would name one a shrink frees"
STORED_LINK = "a relative reference into grow-shrink elements cannot be stored"
KEPT_LOCAL = "a local of the coroutine"

# What each of upstream's errors_tc tests is rejected for.
REJECTED = {
    "defer_break_unnarrows": NARROW,
    "defer_inner_block_rebind_unnarrows": NARROW,
    "defer_inner_block_take_unnarrows": NARROW,
    "defer_loop_body_unnarrows": NARROW,
    "defer_nested_defer_unnarrows": NARROW,
    "index_type_fixed_bound_oob": "constant 4 is out of range for u32 upto POINTS (POINTS has length 3, §3.11)",
    "index_type_fixed_negative": "constant -1 is out of range for u32 in POINTS (POINTS has length 3, §3.11)",
    "index_type_fixed_oob": "constant 3 is out of range for u32 in POINTS (POINTS has length 3, §3.11)",
    "index_type_fixed_other_array": "got `u32 in POINTS`, expected `u32 in OTHER`",
    "index_type_fixed_width_overflow": "constant 260 does not fit in u8 for u8 in BIG (§3.11)",
    "index_type_limited_array": "or a fixed-size global array (nodes: T[N]), not i32[..3]",
    "linear_defer_claims_empty": "which a defer releases when its block ends",
    "linear_defer_let_narrowed": NARROW,
    "linear_defer_refills": "b may hold a value when the defer body ends",
    "linear_defer_take_and_consume": "b is consumed here and again by the defer",
    "linear_replace_consumes_owner": "cannot consume c while replacing a field of it",
    "linear_replace_consumes_var": "cannot consume b while computing its replacement in replace()",
    "linear_replace_refilled_leaks": "c (Conn) is still held at the end of this block",
    "linear_replace_shrinks_place": "array shrink invalidates a value still needed by the enclosing expression",
    "linear_replace_take_self_leaks": "b (linear Buf?) is still held at the end of this block",
    "linear_replace_unnarrows": NARROW,
    "linear_take_closure_unnarrows": NARROW,
    "linear_take_global_unnarrows": NARROW,
    "linear_take_unnarrows": NARROW,
    "named_result_linked_growshrink": LINKED,
    "named_result_linked_growshrink_field": LINKED,
    "named_result_linked_growshrink_transitive": LINKED,
}

DRIVE = """
fn main() {
    var c = top {};
    loop {
        let v, more = resume(c);
        guard more else { break; }
        print(v);
    }
}
"""

# name: ({file: source}, output). main.goose is the root.
ACCEPTED = {
    # The call is rewritten to resume and result: no name of the program's
    # reaches it.
    "coro_call_beside_own_resume_and_result": ({"main.goose": """
fn result(n: i64) -> i64 { n + 1000 }
fn resume(s: const u8[:]) { print("user resume ", s); }
coro fn leaf(n: i64) -> i64 yield i64 { yield n; n * 10 }
coro fn top() yield i64 {
    let result = leaf(1);
    let resume = leaf(2);
    yield result + resume;
}
coro fn other() yield i64 {
    let x = leaf(3);
    resume("hi");
    yield result(x);
}
""" + DRIVE.replace("    var c = top {};", """    var o = other {};
    loop {
        let w, going = resume(o);
        guard going else { break; }
        print(w);
    }
    var c = top {};""")}, "3\nuser resume hi\n1030\n1\n2\n30\n"),
    # A qualified call starts the coroutine it names, not the caller's own
    # of the same name.
    "coro_call_in_namespace": ({"main.goose": """
import other;
coro fn step(n: i64) -> i64 yield i64 { yield n; return 3; }
coro fn top() yield i64 { let x = b::step(1); yield x; }
""" + DRIVE, "other.goose": """
namespace b;
coro fn step(n: i64) -> i64 yield i64 { yield n + 100; return 7; }
"""}, "101\n7\n"),
    "coro_generic_call_in_namespace": ({"main.goose": """
import other;
coro fn gen<T>(v: T) yield i64 { yield 5; }
coro fn top() yield i64 { gen("abc"); n4::gen(7); n4::gen<u8>(8); }
""" + DRIVE, "other.goose": """
namespace n4;
coro fn gen<T>(v: T) yield i64 { yield (v as i64) * 11; }
"""}, "5\n77\n88\n"),
    # A slice of a slice of a global views the global, not the local that
    # named it (§R4).
    "coro_slice_of_global_kept": ({"main.goose": """
var bytes: u8[16] = [9; 16];
fn tail(x: const u8[:]) -> const u8[:] { x[1..] }
coro fn leaf(data: const u8[:]) yield i64 { yield data.len; yield (data[0] as i64); }
coro fn top() yield i64 {
    let b = bytes[..];
    let d = b[..4];
    leaf(d);
    leaf(b[..5]);
    for i in 2 { let e = tail(bytes[..i + 2]); yield e.len; print(e[0]); }
}
""" + DRIVE}, "4\n9\n5\n9\n1\n9\n2\n9\n"),
    # aardappel/goose#524: the frame is laid out before the constants' turn.
    "coro_constants_declared_after_frame": ({"main.goose": """
import first;
import second;
fn main() {
    let a, more = resume(meter);
    print(a, " ", more);
    let b, going = resume(meter);
    print(going, " ", result(meter));
}
""", "first.goose": "var meter: gauge = gauge { 3 };\n", "second.goose": """
const WIDTH = 70;
const OFFSET = -2 * 3;
const SCALE = 1.5;
const LABEL = "wide";
coro fn gauge(n: i64) -> i64 yield i64 {
    let scaled = SCALE * 2.0;
    yield WIDTH + n;
    print(LABEL);
    WIDTH + OFFSET + (scaled as i64)
}
"""}, "73 true\nwide\nfalse 67\n"),
    # aardappel/goose#521: `i64..` is no variable-size type here.
    "cast_before_range": ({"main.goose": """
fn main() {
    let a: i32 = 1;
    let b: i32 = 4;
    for i in a as i64..b { print(i); }
    for i in (a as u8)..(b as u8) { print(i); }
    let xs: i64[4] = [10, 20, 30, 40];
    print(xs[a as i64..b as i64]);
}
"""}, "1\n2\n3\n1\n2\n3\n[20, 30, 40]\n"),
    # Elements that could hold links, but hold none, may be shrunk away.
    "shrink_unlinked_elements": ({"main.goose": """
struct N { v: i64, next: N&<u32>? }
fn wire(xs: N[:]) { xs[0].next .= xs[1]; }
fn main() {
    var a: N[>..<] = [N { v: 1 }, N { v: 2 }, N { v: 3 }];
    a[0].next .= null;
    a.pop();
    a.pop_n(1);
    var b: N[>..] = [];
    b.push(N { v: 4 });
    b.push(N { v: 5 });
    wire(b);
    let n = b[0].next;
    if n { print(a.len, " ", n.v); }
}
"""}, "1 5\n"),
    "fixed_index_types": ({"main.goose": """
root struct G { nodes: i32[>..], tab: i32[4] }
var g: G = G { nodes: [], tab: [5, 6, 7, 8] };
var A: i64[3] = [1, 2, 3];
let L: u8[2] = [9, 8];
type AI = u32 in A;
type AB = u16 upto A;
struct Cell { i: AI, j: u8 in L }
let WIDER: i64[4] = [10, 20, 30, 40];
checkfree fn pick(i: u32 upto A, xs: const i64[:]) -> i64 { assert(xs.len >= 4); WIDER[i] + xs[i] }
checkfree fn narrow(i: u32 in A) -> u16 in A { i as (u16 in A) }
checkfree fn split(i: u32 upto A) -> i64 { A[0..i].len * 10 + A[i..].len }
fn main() {
    let t = 3 as (u32 in g.tab);
    print(g.tab[t]);
    let c = Cell { i: 2 as AI, j: 1 as (u8 in L) };
    A = [4, 5, 6];
    print(A[c.i], " ", L[c.j]);
    for k in (0 as AB)..(3 as AB) { A[k] += 1; }
    for k in A.len as AB { print(A[k]); }
    print(pick(3 as (u32 upto A), WIDER));
    print(A[narrow(1 as AI)], " ", split(2 as (u32 upto A)));
    var bytes: u16[>..] = [3, 0, 2];
    let bounds, ok = from_bytes<AB[>..]>(to_bytes(bytes));
    print(ok, " ", bounds.len);
    bytes[1] = 4;
    let none, bad = from_bytes<AB[>..]>(to_bytes(bytes));
    print(bad, " ", none.len);
}
"""}, "8\n6 8\n5\n6\n7\n80\n6 21\ntrue 3\nfalse 0\n"),
}

# name: (source, what it is rejected for)
REFUSED = {
    "coro_slice_of_local_kept": ("""
coro fn leaf(data: const u8[:]) yield i64 { yield data.len; yield (data[0] as i64); }
coro fn top() yield i64 { var local: u8[16] = [7; 16]; leaf(local[..4]); }
""" + DRIVE, KEPT_LOCAL),
    "coro_slice_of_slice_of_local_kept": ("""
coro fn top() yield i64 {
    var local: u8[16] = [7; 16];
    let b = local[..];
    let d = b[..4];
    yield d.len;
    print(d[0]);
}
""" + DRIVE, KEPT_LOCAL),
    "coro_slice_through_reference_kept": ("""
struct S { a: u8[8] }
coro fn top() yield i64 { var s = S { a: [1; 8] }; let r = &s; let d = r.a[..4]; yield d.len; print(d[0]); }
""" + DRIVE, KEPT_LOCAL),
    "coro_slice_from_call_kept": ("""
fn tail(x: const u8[:]) -> const u8[:] { x[1..] }
coro fn top() yield i64 { var local: u8[4] = [1, 2, 3, 4]; let d = tail(local); yield d.len; print(d[0]); }
""" + DRIVE, KEPT_LOCAL),
    "coro_yields_slice_of_local": ("""
coro fn top() yield const i64[:] { var local: i64[4] = [1, 2, 3, 4]; yield local[1..]; }
fn main() { var c = top {}; let v, more = resume(c); print(v.len); }
""", "yielding a reference rooted in the coroutine's own variable"),
    # aardappel/goose#494
    "take_unnarrows_before_write": ("""
struct Buf { n: i64 }
var bufs: Buf[>..] = [];
fn use(p: Buf?) { var q = p; if q { { defer q .= null; } q.n = 1234567; } }
fn main() { bufs.push(Buf { n: 1 }); use(bufs[0]); }
""", NARROW),
    "link_into_grow_shrink": ("""
struct N { v: i64, next: N&<u32>? }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; a[0].next .= a[1]; a.pop(); print(a.len); }
""", STORED_LINK),
    "link_into_grow_shrink_through_call": ("""
struct N { v: i64, next: N&<u32>? }
fn wire(xs: N[:]) { xs[0].next .= xs[1]; }
fn go(xs: N[:]) { wire(xs); }
fn main() {
    var b: N[>..] = [];
    b.push(N { v: 1 });
    b.push(N { v: 2 });
    go(b);
    var a: N[>..<] = [N { v: 1 }, N { v: 2 }];
    go(a);
    a.pop();
    print(a.len, b.len);
}
""", STORED_LINK),
    "link_into_grow_shrink_elements": ("""
struct N { v: i64, next: N&<u32>? }
fn wire(x: N&, y: N&) { x.next .= y; }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; wire(a[0], a[1]); a.pop(); print(a.len); }
""", STORED_LINK),
    "link_into_grow_shrink_in_loop": ("""
struct N { v: i64, next: N&<u32>? }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; for &n in a { n.next .= a[0]; } a.pop(); print(a.len); }
""", STORED_LINK),
    "link_into_grow_shrink_global": ("""
struct N { v: i64, next: N&<u32>? }
var g: N[>..<] = [];
fn main() { g.push(N { v: 1 }); g.push(N { v: 2 }); let r = &g[0]; r.next .= g[1]; g.pop(); print(g.len); }
""", STORED_LINK),
    "constant_before_its_turn": ("""
coro fn gauge(n: i64) -> i64 yield i64 { yield (LABEL.len + n); 0 }
fn first(g: gauge&) -> i64 { let y, more = resume(g); y }
var meter: gauge = gauge { 3 };
var v = first(meter);
const LABEL = "late";
fn main() { print(v); }
""", "global value is used before its initialization"),
    "fixed_index_into_shorter_array": ("""
var A: i64[3] = [1, 2, 3];
let S: i64[2] = [1, 2];
checkfree fn f(i: u32 in A) -> i64 { S[i] }
fn main() { print(f(2 as (u32 in A))); }
""", "checkfree fn f keeps a bounds check"),
    "fixed_bound_as_index": ("""
var A: i64[3] = [1, 2, 3];
checkfree fn f(i: u32 upto A) -> i64 { A[i] }
fn main() { print(f(3 as (u32 upto A))); }
""", "checkfree fn f keeps a bounds check"),
    "grow_index_between_threads": ("""
var A: i64[>..] = [1];
thread_fn worker(n: u32 in A) { print(n); }
fn main() { thread_wait(thread_spawn(worker, 0 as (u32 in A))); }
""", "index types cannot pass between threads"),
}


def wasm_hosts():
    """(name, command) of each host that can run a module here."""
    hosts = []
    for python in (sys.executable, str(ROOT / ".venv/bin/python")):
        if Path(python).is_file() and subprocess.run(
                [python, "-c", "import wasmtime"], stdin=subprocess.DEVNULL, capture_output=True).returncode == 0:
            hosts.append(("wasmtime", [python, str(ROOT / "scripts/run_wasmtime.py")]))
            break
    node = shutil.which("node")
    if node:
        hosts.append(("node", [node, str(ROOT / "scripts/run_wasm.mjs")]))
    rust = ROOT / "host/rust/target/release/goose-wasmtime"
    if rust.is_file():
        hosts.append(("rust", [str(rust)]))
    return hosts


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class UpstreamFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="goose-upstream-fixes-")
        cls.addClassCleanup(temporary.cleanup)
        cls.work = Path(temporary.name)
        cls.cc = next((found for name in ("clang-23", "clang", "gcc", "cc") if (found := shutil.which(name))), None)
        cls.hosts = wasm_hosts()

    def run_cmd(self, *command, cwd=None, stdin=subprocess.DEVNULL, timeout=120):
        return subprocess.run(list(map(str, command)), cwd=cwd or self.work, stdin=stdin, capture_output=True,
                              text=True, timeout=timeout)

    def sources(self, name, files):
        directory = self.work / name
        directory.mkdir(exist_ok=True)
        for path, text in files.items():
            (directory / path).write_text(text)
        return directory / "main.goose"

    def compile(self, source, output, *options):
        result = self.run_cmd(COMPILER, source, "--stdlib", STDLIB, *options, "-o", output)
        self.assertEqual(result.returncode, 0, f"{source.name} {options}:\n{result.stderr}")

    def native(self, source, tag, level):
        c_file, binary = self.work / f"{tag}.c", self.work / f"{tag}.exe"
        self.compile(source, c_file, "--target", "native", "--standalone", f"-O{level}")
        built = self.run_cmd(self.cc, "-std=gnu11", "-w", f"-O{level}", c_file, "-lm", "-pthread", "-o", binary)
        self.assertEqual(built.returncode, 0, built.stderr)
        return self.run_cmd(binary)

    def wasm(self, source, tag, level, *options):
        module = self.work / f"{tag}.wasm"
        self.compile(source, module, "--target", "wasm-direct", f"-O{level}", *options)
        return self.run_cmd(*self.hosts[0][1], module)

    def check_output(self, name, source, expected):
        runs = []
        if self.cc:
            runs += [(f"native -O{level}", self.native, f"{name}-n{level}", level) for level in (0, 2)]
        if self.hosts:
            runs += [(f"wasm -O{level}", self.wasm, f"{name}-w{level}", level) for level in (0, 2)]
            runs.append(("wasm64 -O2", self.wasm, f"{name}-m2", 2, "--wasm-memory64"))
        for label, run, *arguments in runs:
            result = run(source, *arguments)
            self.assertEqual((result.returncode, result.stdout), (0, expected), f"{label}: {result.stderr}")

    def check_rejected(self, _name, source, reason):
        parsed = self.run_cmd(COMPILER, source, "--stdlib", STDLIB, "--parse")
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        result = self.run_cmd(COMPILER, source, "--stdlib", STDLIB, "--check")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(reason, result.stderr)

    def each(self, check, cases):
        """Run check(name, ...) for every case, and report each failure as its subtest."""
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 1)) as pool:
            pending = [(case[0], pool.submit(check, *case)) for case in cases]
            for name, outcome in pending:
                with self.subTest(case=name):
                    outcome.result()

    def test_upstream_accepted(self):
        sources = sorted((FIXTURES / "accepted").glob("*.goose"))
        self.assertEqual(len(sources), 12)
        self.each(self.check_output, [
            (source.stem, source, (FIXTURES / "expected" / f"{source.stem}.out").read_text()) for source in sources])

    def test_upstream_rejected(self):
        sources = sorted((FIXTURES / "rejected").glob("*.goose"))
        self.assertEqual([source.stem for source in sources], sorted(REJECTED))
        self.each(self.check_rejected, [(source.stem, source, REJECTED[source.stem]) for source in sources])

    def test_accepted(self):
        self.each(self.check_output, [
            (name, self.sources(name, files), expected) for name, (files, expected) in ACCEPTED.items()])

    def test_rejected(self):
        self.each(self.check_rejected, [
            (name, self.sources(name, {"main.goose": source}), reason) for name, (source, reason) in REFUSED.items()])

    def test_fixed_index_checked_at_run_time(self):
        source = self.sources("fixed_index_abort", {"main.goose": """
var A: i64[3] = [1, 2, 3];
fn main() {
    var n: i64 = 3;
    n += A[0] - 1;
    print("before");
    print(A[n as (u32 in A)]);
}
"""})
        for level in (0, 2):
            for label, run in (("native", self.native if self.cc else None), ("wasm", self.wasm if self.hosts else None)):
                if run:
                    with self.subTest(target=label, level=level):
                        result = run(source, f"abort-{label}{level}", level)
                        self.assertEqual((result.returncode, result.stdout), (1, "before\n"))
                        self.assertIn("out of bounds", result.stderr)

    def test_fixed_index_between_threads(self):
        if not self.cc:
            self.skipTest("native C compiler required")
        source = self.sources("fixed_index_threads", {"main.goose": """
var A: i64[3] = [1, 2, 3];
thread_fn worker(n: u32 in A) { qput(n); }
fn main() {
    let worker_thread = thread_spawn(worker, 1 as (u32 in A));
    thread_wait(worker_thread);
    print(A[qget<u32 in A>()]);
}
"""})
        result = self.native(source, "fixed_index_threads", 0)
        self.assertEqual((result.returncode, result.stdout), (0, "2\n"), result.stderr)

    def test_open_stdin_is_left_alone(self):
        # A program that reads no input does not wait for the input to end.
        if not self.hosts:
            self.skipTest("Wasmtime or Node required")
        # Importing a reader or mentioning it in data does not read stdin.
        quiet = self.sources("quiet", {"main.goose": """
import os;
fn main() {
    var text: u8[>..] = [];
    if arg_count() > 5 { read_stdin(text); }
    print("fd_read");
}
"""})
        reader = self.sources("reader", {"main.goose": """
import os;
fn main() { var text: u8[>..] = []; read_stdin(text); print(text.len); }
"""})
        for source in (quiet, reader):
            self.compile(source, source.with_suffix(".wasm"), "--target", "wasm-direct")
        for host, command in self.hosts:
            for arguments in ([], ["--", "argument"]):
                with self.subTest(host=host, arguments=arguments):
                    read, write = os.pipe()
                    try:
                        result = self.run_cmd(*command, quiet.with_suffix(".wasm"), *arguments, stdin=read, timeout=20)
                    finally:
                        os.close(read)
                        os.close(write)
                    self.assertEqual((result.returncode, result.stdout), (0, "fd_read\n"), result.stderr)
                    with (self.work / "input").open("w+b") as stdin:
                        stdin.write(b"abc")
                        stdin.seek(0)
                        result = self.run_cmd(*command, reader.with_suffix(".wasm"), *arguments, stdin=stdin, timeout=20)
                    self.assertEqual((result.returncode, result.stdout), (0, "3\n"), result.stderr)

    def test_generated_c_starts_runtime_on_its_own_line(self):
        # runtime.h may end without a newline, as upstream's does.
        text = (self.sources("header", {"main.goose": 'fn main() { print("hi"); }\n'}))
        output = self.work / "header.c"
        self.compile(text, output, "--target", "native", "--standalone")
        self.assertIsNone(re.search(r"\);#", output.read_text()))

    def test_binary_unaligned_words(self):
        src = self.sources("unaligned_words", {"main.goose": """
import std;
import binary;
fn main() {
    let data: u8[9] = [0, 0x80, 0x23, 0x45, 0x67, 0x89, 0xab, 0xcd, 0xef];
    let x = data[..];
    assert(binary::u16le(x, 1) == 0x2380 && binary::u16be(x, 1) == 0x8023);
    assert(binary::u32le(x, 1) == 0x67452380 && binary::u32be(x, 1) == 0x80234567);
    assert(binary::u64le(x, 1) == 0xefcdab8967452380 && binary::u64be(x, 1) == 0x8023456789abcdef);
    var r = binary::reader(x[1..]);
    let first, ok = binary::read_i16be(r);
    assert(ok && first == -32733 && r.pos == 2);
    let absent, more = binary::read_u64le(r);
    assert(!more && absent == 0 && r.pos == 2);
    let next, found = binary::read_u32be(r);
    assert(found && next == 0x456789ab && r.pos == 6);
    let short, valid = binary::read_u32le(x[..4], 1);
    assert(!valid && short == 0);
    let neg, allowed = binary::read_u16le(x, -1);
    assert(!allowed && neg == 0);
    let huge, fits = binary::read_u64be(x, 0x7fffffffffffffff);
    assert(!fits && huge == 0);
}
"""})
        self.check_output("unaligned_words", src, "")

    def test_vendored_files_match_their_manifest(self):
        manifest = json.loads((STDLIB / "upstream.json").read_text())
        for name, digest in manifest["files"].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((STDLIB / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((ROOT / "stdlib-web/std.goose").read_bytes(), (STDLIB / "std.goose").read_bytes())


if __name__ == "__main__":
    unittest.main()
