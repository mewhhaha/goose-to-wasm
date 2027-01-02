#!/usr/bin/env python3
"""Regression tests for post-v2026.6 Goose changes. See docs/UPSTREAM_FIXES.md.

The two upstream fixture directories hold unchanged upstream programs.
Inline programs exercise the corresponding local implementations.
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
LATEST = FIXTURES.with_name("upstream-a051413d")
STDLIB = ROOT / "stdlib"
NARROW = "this can be null here, look at it first"
KEPT_LOCAL = "this refers to what the coroutine keeps"

# What upstream's errors_tc tests are refused for.
REJECTED = {
    "defer_break_unnarrows": NARROW,
    "defer_inner_block_rebind_unnarrows": NARROW,
    "defer_loop_body_unnarrows": "this is null when the loop comes here again",
    "defer_nested_defer_unnarrows": NARROW,
    "index_type_fixed_bound_oob": "constant 4 is out of range for u32 upto POINTS (POINTS has length 3)",
    "index_type_fixed_negative": "constant -1 is out of range for u32 in POINTS (POINTS has length 3)",
    "index_type_fixed_oob": "constant 3 is out of range for u32 in POINTS (POINTS has length 3)",
    "index_type_fixed_other_array": "expected u32 in OTHER, got u32 in POINTS",
    "index_type_fixed_width_overflow": "constant 260 does not fit in u8 for u8 in BIG",
    "index_type_limited_array": "or one of fixed length",
    "linear_defer_claims_empty": "`b` was given away before",
    "linear_defer_let_narrowed": "a linear value is needed here, and this is none",
    "linear_defer_refills": "`b` still holds a linear value at its end",
    "linear_defer_take_and_consume": "`b` was given away before",
    "linear_replace_consumes_owner": "was given away before",
    "linear_replace_consumes_var": "`b` was given away before",
    "linear_replace_refilled_leaks": "still holds a linear value at its end",
    "linear_replace_shrinks_place": "array shrink invalidates a reference or holder",
    "linear_replace_take_self_leaks": "`b` still holds a linear value at its end",
    "linear_replace_unnarrows": NARROW,
    "linear_take_closure_unnarrows": "a linear value is needed here, and this is none",
    "linear_take_unnarrows": NARROW,
}

# These run: an optional global is checked for null when it is used, and links may
# lead into an array that can get shorter (gosling/README.md, "What it does otherwise").
RUN_ANYWAY = {
    "defer_inner_block_take_unnarrows": None,
    "linear_take_global_unnarrows": None,
    "named_result_linked_growshrink": "2\n",
    "named_result_linked_growshrink_field": "2\n",
    "named_result_linked_growshrink_transitive": "2\n",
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
    "link_into_grow_shrink": ({"main.goose": """
struct N { v: i64, next: N&<u32>? }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; a[0].next .= a[1]; a.pop(); print(a.len); }
"""}, "1\n"),
    "link_into_grow_shrink_through_call": ({"main.goose": """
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
"""}, "12\n"),
    "link_into_grow_shrink_elements": ({"main.goose": """
struct N { v: i64, next: N&<u32>? }
fn wire(x: N&, y: N&) { x.next .= y; }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; wire(a[0], a[1]); a.pop(); print(a.len); }
"""}, "1\n"),
    "link_into_grow_shrink_in_loop": ({"main.goose": """
struct N { v: i64, next: N&<u32>? }
fn main() { var a: N[>..<] = [N { v: 1 }, N { v: 2 }]; for &n in a { n.next .= a[0]; } a.pop(); print(a.len); }
"""}, "1\n"),
    "link_into_grow_shrink_global": ({"main.goose": """
struct N { v: i64, next: N&<u32>? }
var g: N[>..<] = [];
fn main() { g.push(N { v: 1 }); g.push(N { v: 2 }); let r = &g[0]; r.next .= g[1]; g.pop(); print(g.len); }
"""}, "1\n"),
    "constant_before_its_turn": ({"main.goose": """
coro fn gauge(n: i64) -> i64 yield i64 { yield (LABEL.len + n); 0 }
fn first(g: gauge&) -> i64 { let y, more = resume(g); y }
var meter: gauge = gauge { 3 };
var v = first(meter);
const LABEL = "late";
fn main() { print(v); }
"""}, "7\n"),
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
""", KEPT_LOCAL),
    # aardappel/goose#494
    "take_unnarrows_before_write": ("""
struct Buf { n: i64 }
var bufs: Buf[>..] = [];
fn use(p: Buf?) { var q = p; if q { { defer q .= null; } q.n = 1234567; } }
fn main() { bufs.push(Buf { n: 1 }); use(bufs[0]); }
""", NARROW),
    "fixed_index_into_shorter_array": ("""
var A: i64[3] = [1, 2, 3];
let S: i64[2] = [1, 2];
checkfree fn f(i: u32 in A) -> i64 { S[i] }
fn main() { print(f(2 as (u32 in A))); }
""", "this index is checked when the program runs, which a `checkfree` function can't do"),
    "fixed_bound_as_index": ("""
var A: i64[3] = [1, 2, 3];
checkfree fn f(i: u32 upto A) -> i64 { A[i] }
fn main() { print(f(3 as (u32 upto A))); }
""", "this index is checked when the program runs, which a `checkfree` function can't do"),
    "grow_index_between_threads": ("""
var A: i64[>..] = [1];
thread_fn worker(n: u32 in A) { print(n); }
fn main() { thread_wait(thread_spawn(worker, 0 as (u32 in A))); }
""", "an index can't go to another thread"),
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
            runs += [(f"wasm64 -O{level}", self.wasm, f"{name}-m{level}", level, "--wasm-memory64") for level in (0, 2)]
        for label, run, *arguments in runs:
            result = run(source, *arguments)
            self.assertEqual((result.returncode, result.stdout), (0, expected), f"{label}: {result.stderr}")

    def check_run(self, name, source, expected):
        """Like check_output, or the program has to stop if nothing is expected."""
        if expected is not None:
            return self.check_output(name, source, expected)
        runs = [(self.native, f"{name}-n")] if self.cc else []
        for run, tag in runs + ([(self.wasm, f"{name}-w")] if self.hosts else []):
            result = run(source, tag, 2)
            self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
            self.assertIn("goose runtime error", result.stderr)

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

    def test_post_release_programs(self):
        sources = sorted(f for f in LATEST.glob("*/*.goose") if not f.parent.name.startswith("errors"))
        self.assertEqual(len(sources), 15)
        self.each(self.check_output, [
            (f.stem, f, (LATEST / "expected" / (f.stem + ".out")).read_text()) for f in sources])

    def test_post_release_errors(self):
        shrink = "array shrink invalidates a reference or holder"
        overload = "no overload matches this call"
        reasons = {
            "const_for_field_type_value": "this is a type, not a value",
            "cycle_block_return_backedge": shrink,
            "cycle_outside_rebind_backedge": shrink,
            "cycle_outside_store_backedge": shrink,
            "cycle_backedge_growshrink": shrink,
            "cycle_backedge_null": shrink,
            "cycle_backedge_null_global": shrink,
            "cycle_backedge_null_local": "a reference to this is still kept after the function ends",
            "cycle_backedge_static": shrink,
            "defer_shrink_retargeted_break": shrink,
            "defer_shrink_retargeted_funval": shrink,
            "defer_shrink_retargeted_view": shrink,
            "holder_derived_byte_view_store": shrink,
            "integer_generic_as_type": "`N` is a value, not a type",
            "integer_generic_conflicting_extents": overload,
            "integer_generic_nondirect_extent": "this size is not constant",
            "integer_generic_not_array": "this size is not constant",
            "integer_generic_runtime_capacity": overload,
            "integer_generic_uninferred": overload,
        }
        for source in (LATEST / "errors_tc").glob("match_u64_*.goose"):
            reasons[source.stem] = "match pattern does not fit the scrutinee type u64"
        sources = sorted((LATEST / "errors_tc").glob("*.goose"))
        sources.append(LATEST / "errors/integer_generic_as_type.goose")
        self.assertEqual(len(sources), 29)
        # `index_of` looks when the program runs, and `const` of a type parameter says nothing about its fields.
        run = {"cycle_backedge_field": None, "varmode_const_subst_write": ""}
        self.each(self.check_rejected, [(f.stem, f, reasons[f.stem]) for f in sources if f.stem not in run])
        self.each(self.check_run, [(f.stem, f, run[f.stem]) for f in sources if f.stem in run])

    def test_deferred_shrink_at_exit(self):
        # Goose #617. A binding can change between defer and the exit.
        cases = {
            "retarget_owner": """
fn main() {
    var a: u8[>..] = [1];
    var b: u8[>..] = [2];
    let view = a[..];
    var p .= b;
    { defer p.clear(); p .= a; }
    print(view[0]);
}
""",
            "retarget_argument": """
fn clear_then_read(a: u8[>..]&, s: const u8[:]) { a.clear(); print(s[0]); }
fn main() {
    var a: u8[>..] = [1];
    var b: u8[>..] = [2];
    var p .= a;
    { defer clear_then_read(b, p[..]); p .= b; }
}
""",
            "retarget_between_defers": """
fn set(s: u8[:]&, b: u8[>..]&) { s = b[..]; }
fn main() {
    var a: u8[>..] = [1];
    var b: u8[>..] = [2];
    let s = a[..];
    defer print(s[0]);
    defer b.clear();
    set(s, b);
}
""",
            "join_break_store": """
fn main() {
    var a: u8[>..] = [1];
    var refs: (u8&)[>..] = [];
    let n = block {
        if a.len > 0 { defer refs.push(a[0]); break 1; }
        2
    };
    a.clear();
    print(n, refs[0]);
}
""",
        }
        self.each(self.check_rejected, [(name, self.sources(name, {"main.goose": src}),
                                       "array shrink invalidates") for name, src in cases.items()])

    def test_root_field_whole_assignment(self):
        # Goose #618. The new value is made apart, as it reads the old one.
        common = """
root struct List { next: List&?, data: u8[>..] }
fn follow(x: List&) -> List& {
    let n = x.next;
    if n { return n; }
    return x;
}
fn field(x: List&) -> u8[>..]& { return follow(x).data; }
fn reverse(x: List&) -> u8[>..] { [follow(x).data[1], follow(x).data[0]] }
"""
        cases = {}
        for tag, scope, dest, link in [
            ("global", "global", "tail.data", "head"),
            ("chain", "local", "tail.data", "follow(head)"),
            ("alias", "local", "slot", "head"),
        ]:
            variables = "var tail = List { null, [8, 3] };"
            owner = "tail"
            if tag == "chain":
                variables += "var middle = List { tail, [4] };"
                owner = "middle"
            variables += f"var head = List {{ {owner}, [2] }};"
            prefix = common + "fn main() {" + variables
            if scope == "global":
                prefix = common + variables + "fn main() {"
            if tag == "alias":
                prefix += "let slot: u8[>..]& = field(head);"
            for name, expr in [("direct", f"[follow({link}).data[1], follow({link}).data[0]]"),
                               ("call", f"reverse({link})")]:
                cases[tag + "_" + name] = prefix + f"{dest} = {expr}; print(tail.data); }}"
        self.each(self.check_output, [(name, self.sources(name, {"main.goose": src}), "\x03\x08\n") for name, src in cases.items()])

    def test_data_stack_copy(self):
        if not self.cc:
            self.skipTest("native C compiler required")
        src = ROOT / "tests/fixtures/windows_commit_copy.goose"
        result = self.native(src, "commit_copy", 2)
        self.assertEqual((result.returncode, result.stdout), (0, "125 5000000\n"), result.stderr)

    def entropy_source(self):
        return self.sources("entropy", {"main.goose": """
import os;
fn main() {
    var bytes: u8[513] = [0; 513];
    print(random_bytes(bytes[..0]), " ", random_bytes(bytes[..]));
}
"""})

    def test_random_bytes(self):
        self.check_output("os_entropy", self.entropy_source(), "true true\n")

    def test_random_bytes_wasm_failure(self):
        module = self.work / "entropy.wasm"
        self.compile(self.entropy_source(), module, "--target", "wasm-direct")
        for host, command in self.hosts:
            if host == "wasmtime":
                option = "-c"
                program = """
from pathlib import Path
import sys
from unittest.mock import patch
from scripts.run_wasmtime import run_module
with patch("os.urandom", side_effect=OSError("entropy unavailable")):
    result = run_module(Path(sys.argv[1]).read_bytes(), b"", timing=False)
sys.stdout.buffer.write(result["stdout"])
sys.exit(result["exit_code"])
"""
            elif host == "node":
                option = "-e"
                program = """
const crypto = require("node:crypto");
crypto.randomBytes = () => { throw new Error("entropy unavailable"); };
require("node:module").syncBuiltinESMExports();
import("./scripts/run_wasm.mjs").then(async ({ runModule }) => {
    const result = await runModule(require("node:fs").readFileSync(process.argv[1]));
    process.stdout.write(result.stdout);
    process.exitCode = result.exitCode;
});
"""
            else:
                continue
            with self.subTest(host=host):
                result = self.run_cmd(command[0], option, program, module, cwd=ROOT)
                self.assertEqual((result.returncode, result.stdout), (0, "true false\n"), result.stderr)

    @unittest.skipUnless(sys.platform.startswith("linux"), "uses GNU ld wrapping")
    def test_random_bytes_os_failure(self):
        if not self.cc:
            self.skipTest("native C compiler required")
        src = self.entropy_source()
        c_file = self.work / "entropy.c"
        self.compile(src, c_file, "--compiler", "classic", "--target", "native", "--standalone")
        with c_file.open("a") as out:
            out.write("""
int __wrap_getentropy(void *buf, size_t n) {
    static int calls;
    if (n > 256 || !n) abort();
    if (++calls == 2) { errno = EIO; return -1; }
    memset(buf, 1, n);
    return 0;
}
""")
        exe = self.work / "entropy-test"
        built = self.run_cmd(self.cc, "-std=gnu11", c_file, "-Wl,--wrap=getentropy", "-pthread", "-lm", "-o", exe)
        self.assertEqual(built.returncode, 0, built.stderr)
        run = self.run_cmd(exe)
        self.assertEqual((run.returncode, run.stdout), (0, "true false\n"))

    def test_relative_reference_after_growth(self):
        src = self.sources("relative_growth", {"main.goose": """
struct Holder { a: i64, b: i64, links: (i64&<u64>)[>..] }
fn main() {
    var h = Holder { 10, 25, [] };
    h.links.push(h.b);
    for i in 16 { h.links.push(h.a); }
    h.b = 30;
    print(h.links[0], " ", h.links[16]);
}
"""})
        self.check_output("relative_growth", src, "30 10\n")

    def test_upstream_accepted(self):
        sources = sorted((FIXTURES / "accepted").glob("*.goose"))
        self.assertEqual(len(sources), 12)
        self.each(self.check_output, [
            (source.stem, source, (FIXTURES / "expected" / f"{source.stem}.out").read_text()) for source in sources])

    def test_upstream_rejected(self):
        sources = sorted((FIXTURES / "rejected").glob("*.goose"))
        self.assertEqual([source.stem for source in sources], sorted([*REJECTED, *RUN_ANYWAY]))
        self.each(self.check_rejected, [(source.stem, source, REJECTED[source.stem]) for source in sources if source.stem in REJECTED])
        self.each(self.check_run, [(source.stem, source, RUN_ANYWAY[source.stem]) for source in sources if source.stem in RUN_ANYWAY])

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
    var buf: u8[>..] = [];
    binary::write_u16le(buf, 0x2380);
    binary::write_u32le(buf, 0x67452380);
    binary::write_u64le(buf, 0xefcdab8967452380);
    binary::write_u16be(buf, 0x8023);
    binary::write_u32be(buf, 0x80234567);
    binary::write_u64be(buf, 0x8023456789abcdef);
    assert(buf.len == 28);
    assert(binary::u16le(buf, 0) == 0x2380 && binary::u32le(buf, 2) == 0x67452380 && binary::u64le(buf, 6) == 0xefcdab8967452380);
    assert(binary::u16be(buf, 14) == 0x8023 && binary::u32be(buf, 16) == 0x80234567 && binary::u64be(buf, 20) == 0x8023456789abcdef);
}
"""})
        self.check_output("unaligned_words", src, "")

    def test_constants_of_two_integer_types(self):
        # Folding looked only at the left constant's own type, which can be an i64 beside a u64 or a u32 beside an i64.
        src = self.sources("mixed_constants", {"main.goose": """import std;
fn main() {
    let big: u64 = 0xfffffffffffffffb;
    let small: u32 = 5;
    let minus: i64 = -1;
    let low: i64 = -30;
    print(1 + 2 < big, " ", 1 + 2 >= big, " ", big > 1 + 2, " ", (10 * 3) / big, " ", (10 * 3) % big, " ", big / (10 * 3), " ", big % (10 * 3));
    print(small > minus, " ", small <= minus, " ", minus < small, " ", low / small, " ", small / minus, " ", small % low);
    var n = 0;
    for i in minus..small { n++; }
    for i in 1 + 2..big { n++; if n == 9 { break; } }
    for i in big..1 + 2 { n += 100; }
    print(n);
}
"""})
        self.check_output("mixed_constants", src, "true false true 0 30 614891469123651720 11\ntrue false true -6 -5 5\n9\n")

    def test_vendored_files_match_their_manifest(self):
        manifest = json.loads((STDLIB / "upstream.json").read_text())
        for name, digest in manifest["files"].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((STDLIB / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((ROOT / "stdlib-web/std.goose").read_bytes(), (STDLIB / "std.goose").read_bytes())


if __name__ == "__main__":
    unittest.main()
