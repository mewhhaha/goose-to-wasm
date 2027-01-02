#!/usr/bin/env python3
"""Goose v2026.6 language, linear types (§5.5), stackless coroutines (§7.16), and Direct Wasm parity tests."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew"))
SOURCE_STDLIB = ROOT / "stdlib"
RUN_WASM = ROOT / "scripts/run_wasm.mjs"
RUN_WASMTIME = ROOT / "scripts/run_wasmtime.py"


def find_cc():
    for name in ("clang-23", "clang", "gcc", "cc"):
        found = shutil.which(name)
        if found:
            return found
    return None


def find_wasm_runner():
    for py in (Path(sys.executable), ROOT / ".venv/bin/python"):
        if py.is_file():
            probe = subprocess.run(
                [str(py), "-c", "import wasmtime"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
            if probe.returncode == 0:
                return [str(py), str(RUN_WASMTIME)]
    node = shutil.which("node")
    if node:
        return [node, str(RUN_WASM)]
    return None


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class GooseV2026_6Parity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="goose-v2026-6-")
        self.work = Path(self.tmp.name)
        self.cc = find_cc()
        self.wasm_runner = find_wasm_runner()
        self.node = shutil.which("node")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, cmd, cwd=None, timeout=60):
        return subprocess.run(
            list(map(str, cmd)),
            cwd=cwd or self.work,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def build_and_run_native(self, name, source, opt=0, debug=False):
        self.assertIsNotNone(self.cc, "native C compiler required")
        src = self.work / f"{name}.goose"
        src.write_text(source, encoding="utf-8")
        tag = f"{name}_O{opt}{'_dbg' if debug else ''}"
        c_file = self.work / f"{tag}.c"
        exe = self.work / tag
        cmd = [
            COMPILER, src, "--stdlib", SOURCE_STDLIB,
            "--target", "native", f"-O{opt}", "--standalone", "-o", c_file,
        ]
        if debug:
            cmd.append("--debug")
        comp = self.run_cmd(cmd)
        self.assertEqual(comp.returncode, 0, f"goosew native failed for {tag}:\n{comp.stderr}")
        cc_cmd = [self.cc, "-std=gnu11", f"-O{opt}"]
        if debug:
            cc_cmd.append("-DGS_DEBUG=1")
        cc_cmd += [c_file, "-lm", "-ldl", "-pthread", "-o", exe]
        cc_res = self.run_cmd(cc_cmd)
        self.assertEqual(cc_res.returncode, 0, f"cc failed for {tag}:\n{cc_res.stderr}")
        return self.run_cmd([exe])

    def build_and_run_wasm(self, name, source, opt=0, memory64=False, debug=False, runner=None):
        active_runner = runner or self.wasm_runner
        self.assertIsNotNone(active_runner, "wasm runner (wasmtime or node) required")
        src = self.work / f"{name}.goose"
        src.write_text(source, encoding="utf-8")
        suffix = ("m64" if memory64 else "m32") + ("_dbg" if debug else "")
        wasm = self.work / f"{name}_{suffix}_O{opt}.wasm"
        cmd = [
            COMPILER, src, "--stdlib", SOURCE_STDLIB,
            "--target", "wasm-direct", f"-O{opt}", "-o", wasm,
        ]
        if memory64:
            cmd.append("--wasm-memory64")
        if debug:
            cmd.append("--debug")
        comp = self.run_cmd(cmd)
        self.assertEqual(comp.returncode, 0, f"goosew wasm failed for {name} ({suffix} -O{opt}):\n{comp.stderr}")
        return self.run_cmd([*active_runner, wasm])

    def assert_all_targets_match(self, name, source, expected_stdout, include_debug=False):
        configs = [(0, False), (2, False)]
        if include_debug:
            configs.append((0, True))
        for opt, dbg in configs:
            with self.subTest(case=name, target="native", opt=opt, debug=dbg):
                res = self.build_and_run_native(name, source, opt=opt, debug=dbg)
                self.assertEqual((res.returncode, res.stdout), (0, expected_stdout), res.stderr)
            if self.wasm_runner is not None:
                for m64 in (False, True):
                    with self.subTest(case=name, target="wasm64" if m64 else "wasm32", opt=opt, debug=dbg):
                        res = self.build_and_run_wasm(name, source, opt=opt, memory64=m64, debug=dbg)
                        self.assertEqual((res.returncode, res.stdout), (0, expected_stdout), res.stderr)

    def assert_all_targets_abort(self, name, source, expected_stdout, expected_stderr_substr):
        for opt in (0, 2):
            with self.subTest(case=name, target="native", opt=opt):
                res = self.build_and_run_native(name, source, opt=opt)
                self.assertNotEqual(res.returncode, 0, f"expected native abort for {name}")
                self.assertEqual(res.stdout, expected_stdout)
                self.assertIn(expected_stderr_substr, res.stderr)
            if self.wasm_runner is not None:
                for m64 in (False, True):
                    with self.subTest(case=name, target="wasm64" if m64 else "wasm32", opt=opt):
                        res = self.build_and_run_wasm(name, source, opt=opt, memory64=m64)
                        self.assertNotEqual(res.returncode, 0, f"expected wasm abort for {name}")
                        self.assertEqual(res.stdout, expected_stdout)
                        self.assertIn(expected_stderr_substr, res.stderr)

    def assert_check_fails(self, name, source, expected_substr=None, parse_only=False):
        src = self.work / f"{name}.goose"
        src.write_text(source, encoding="utf-8")
        flag = "--parse" if parse_only else "--check"
        res = self.run_cmd([COMPILER, flag, "--stdlib", SOURCE_STDLIB, src])
        self.assertNotEqual(res.returncode, 0, f"expected failure for {name}")
        if expected_substr is not None:
            self.assertIn(expected_substr, res.stderr)

    def test_const_assert_and_wide_limb_arithmetic(self):
        # Positive const assert + holds_linear<T> + mul_hi/mul_wide/add_carry/sub_borrow
        source = """\
import std;

struct Plain { a: i64, b: i64 }
struct Boxed { h: linear i64? }

fn check_pair<T, U>() -> i64 {
    const assert same<T, U>, "types must match";
    const assert !holds_linear<T>, "must not hold linear";
    return 1;
}

fn main() {
    const assert 2 + 2 == 4, "math holds";
    const assert holds_linear<Boxed>, "Boxed holds linear";
    const assert !holds_linear<Plain>, "Plain does not";
    let ok = check_pair<i64, i64>();
    let max_u64: u64 = 18446744073709551615;
    let hi = mul_hi(max_u64, max_u64);
    let wh, wl = mul_wide(max_u64, 3);
    let s1, c1 = add_carry(max_u64, 1, 0);
    let s2, c2 = add_carry(10, 20, 5);
    let d1, b1 = sub_borrow(0, 1, 0);
    let d2, b2 = sub_borrow(10, 3, 7);
    print(ok, " ", hi, " ", wh, " ", wl, " ", s1, " ", c1, " ", s2, " ", c2, " ", d1, " ", b1, " ", d2, " ", b2);
}
"""
        self.assert_all_targets_match(
            "v2026_6_const_assert_bits",
            source,
            "1 18446744073709551614 2 18446744073709551613 0 1 31 0 18446744073709551615 1 6 0\n",
        )
        # Failing const assert reports its message
        self.assert_check_fails(
            "const_assert_fail",
            'fn main() { const assert 1 == 2, "custom boom"; }\n',
            "custom boom",
        )
        self.assert_check_fails(
            "const_assert_non_literal",
            'fn main() { let m = "hi"; const assert true, m; }\n',
            parse_only=True,
        )

    def test_index_samples_receiver_before_growth(self):
        # Goose §2. An index can append an element, but the access still
        # uses the original length. Growing first in a statement is valid.
        source = """\
struct Entry { value: i64 = 0 }
struct State { entries: Entry[>..] = [] }
fn add(s: State&) -> i64 {
    let i = s.entries.len;
    s.entries.push(Entry {});
    return i;
}
fn touch(s: State&) -> i64 {
    s.entries[0].value += 1;
    return 0;
}
fn main() {
    var s = State {};
    let i = add(s);
    s.entries[i].value = 41;
    print(s.entries[touch(s)].value);
    s.entries[add(s)].value = 17;
}
"""
        self.assert_all_targets_abort("index_field_growth", source, "42\n", "out of bounds")
        self.assert_all_targets_abort("index_local_growth", """\
fn add(xs: i64[>..]&) -> i64 {
    xs.push(7);
    return 0;
}
fn main() {
    var xs: i64[>..] = [];
    print(xs[add(xs)]);
}
""", "", "out of bounds")

    def test_index_keeps_original_slice_when_rebound(self):
        self.assert_all_targets_match("index_slice_rebind", """\
fn change(s: i64[:]&, other: i64[:]) -> i64 {
    s = other;
    return 0;
}
fn main() {
    var a: i64[1] = [1];
    var b: i64[1] = [2];
    var s = a[..];
    print(s[change(s, b[..])]);
    print(s[0]);
}
""", "1\n2\n")

    def test_checked_index_of(self):
        ok_src = """\
fn find_in(xs: const i64[>..]&, p: const i64&) -> i64 {
    return xs.index_of(p, "not in array");
}
fn main() {
    var xs: i64[>..] = [10, 20, 30, 40];
    print(find_in(xs, xs[2]), " ", xs.index_of(xs[3], "bad"));
}
"""
        self.assert_all_targets_match("checked_index_of_ok", ok_src, "2 3\n")

        bad_src = """\
fn find_in(xs: const i64[>..]&, p: const i64&) -> i64 {
    return xs.index_of(p, "foreign element");
}
fn main() {
    var xs: i64[>..] = [10, 20, 30];
    var other = 99;
    print("before");
    let idx = find_in(xs, other);
    print(idx);
}
"""
        self.assert_all_targets_abort("checked_index_of_abort", bad_src, "before\n", "foreign element")

    def test_linear_handles_take_replace_and_slot_pool(self):
        source = """\
import slot_pool;

struct Item { id: i64, val: i64 }
struct Holder { slot: linear Item? }

trusted fn make_token(v: i64) -> linear i64 { return v; }
trusted fn drop_token(t: linear i64) -> i64 { return t * 2; }

fn main() {
    let tok: linear i64 = make_token(21);
    let doubled = drop_token(tok);

    var pool: slot_pool<Item> = slot_pool<Item> {};
    let a: linear Item& = pool.take(Item { id: 1, val: 100 });
    let b: linear Item& = pool.take(Item { id: 2, val: 200 });
    var h = Holder { slot: a };
    let old: linear Item? = replace(h.slot, b);
    var sum = 0;
    if old {
        sum += old.val;
        pool.release(old);
    }
    let last: linear Item? = take(h.slot);
    if last {
        sum += last.val;
        pool.release(last);
    }
    let c: linear Item& = pool.take_with() { Item { id: 3, val: 300 } };
    sum += c.val;
    pool.release(c);
    print(doubled, " ", sum, " ", pool.items.len - pool.free_slots.len);
}
"""
        self.assert_all_targets_match("linear_slot_pool", source, "42 600 0\n")

        # Runtime abort: local growable array of linear-holding structs non-empty at scope exit
        scope_exit_abort = """\
trusted fn mk(x: i64) -> linear i64 { return x; }
fn main() {
    print("enter");
    {
        var xs: (linear i64)[>..] = [];
        xs.push(mk(7));
    }
    print("unreachable");
}
"""
        self.assert_all_targets_abort(
            "linear_scope_exit_abort",
            scope_exit_abort,
            "enter\n",
            "linear",
        )

        # Compile-time rejections for §5.5
        self.assert_check_fails(
            "linear_dropped",
            "trusted fn mk() -> linear i64 { return 1; }\nfn main() { let x = mk(); }\n",
        )
        self.assert_check_fails(
            "linear_untrusted_construct",
            "fn mk() -> linear i64 { return 1; }\nfn main() { let _ = mk(); }\n",
        )
        self.assert_check_fails(
            "linear_double_consume",
            "trusted fn mk() -> linear i64 { return 1; }\n"
            "trusted fn eat(x: linear i64) {}\n"
            "fn main() { let x = mk(); eat(x); eat(x); }\n",
        )

    def test_coroutines_generators_bidirectional_nested_and_pools(self):
        source = """\
import slot_pool;

enum Act { Wait { n: i64 }, Done { total: i64 } }
enum Reply { Add { delta: i64 }, Stop }

coro fn sub_step(base: i64) -> i64 yield Act resume Reply {
    var acc = base;
    for i in 0..3 {
        let r = yield Act.Wait { n: acc + i } as (Add, Stop);
        match r {
            Add a => { acc += a.delta; },
            Stop => { return acc; },
        }
    }
    return acc;
}

coro fn driver(start: i64) -> i64 yield Act resume Reply {
    let mid = sub_step(start);
    let r = yield Act.Done { total: mid } as Add;
    return mid + r.delta;
}

fn main() {
    var pool: slot_pool<driver> = slot_pool<driver> {};
    let d: linear driver& = pool.take(driver { start: 10 });
    var step = 0;
    loop {
        let act, more = if step == 0 {
            resume(d, Reply.Stop)
        } else if step == 1 {
            resume(d, Reply.Add { delta: 5 })
        } else if step == 2 {
            resume(d, Reply.Stop)
        } else {
            resume(d, Reply.Add { delta: 100 })
        };
        if !more { break; }
        match act {
            Wait w => { print("W ", w.n); },
            Done dn => { print("D ", dn.total); },
        }
        step += 1;
    }
    print("R ", result(d));
    pool.release(d);
    print("L ", pool.items.len - pool.free_slots.len);
}
"""
        expected = "W 10\nW 16\nD 15\nR 115\nL 0\n"
        self.assert_all_targets_match("coro_nested_pool_linear", source, expected, include_debug=True)

    def test_coroutines_runtime_aborts_and_diagnostics(self):
        # 1. Resume after finish (GS_E_CORODONE)
        done_src = """\
coro fn once(x: i64) yield i64 { yield x; }
fn main() {
    var c = once { 4 };
    let v, m1 = resume(c);
    print(v, " ", m1);
    let _, m2 = resume(c);
    print(m2);
    resume(c);
}
"""
        self.assert_all_targets_abort(
            "coro_resume_done",
            done_src,
            "4 true\nfalse\n",
            "resume of a coroutine that has finished",
        )

        # 2. result() before finish (GS_E_COROSTATE)
        unfin_src = """\
coro fn one() -> i64 yield i64 { yield 1; return 9; }
fn main() {
    var c = one {};
    let v, _ = resume(c);
    print(v);
    print(result(c));
}
"""
        self.assert_all_targets_abort(
            "coro_result_unfinished",
            unfin_src,
            "1\n",
            "result() of a coroutine that has not finished",
        )

        # 3. Refused answer variant (GS_E_COROANSWER)
        ans_src = """\
enum Ans { Ok { v: i64 }, Bad }
coro fn need_ok() yield i64 resume Ans {
    let a = yield 7 as Ok;
    let _ = yield a.v as Bad;
}
fn main() {
    var c = need_ok {};
    let v, _ = resume(c, Ans.Bad);
    print(v);
    resume(c, Ans.Bad);
}
"""
        self.assert_all_targets_abort(
            "coro_answer_refused",
            ans_src,
            "7\n",
            "a coroutine was resumed with an answer its yield does not accept",
        )

        # 4. Deprecation warning on coro fn literal and nested call
        dep_src = self.work / "coro_dep.goose"
        dep_src.write_text(
            'deprecated "use count" coro fn old_c(n: i64) yield i64 { yield n; }\n'
            'coro fn wrap(n: i64) yield i64 { old_c(n); }\n'
            'fn main() { var a = old_c { 1 }; resume(a); var b = wrap { 2 }; resume(b); }\n',
            encoding="utf-8",
        )
        dep_res = self.run_cmd([COMPILER, "--check", "--stdlib", SOURCE_STDLIB, dep_src])
        self.assertEqual(dep_res.returncode, 0, dep_res.stderr)
        self.assertEqual(dep_res.stderr.count("old_c is deprecated: use count"), 2, dep_res.stderr)

        # 5. Compile-time rejections (§7.16)
        self.assert_check_fails(
            "coro_main_err",
            "coro fn main() { yield; }\n",
            "main cannot be a coro fn",
        )
        self.assert_check_fails(
            "coro_recursive_resume",
            "coro fn again(n: i64) yield i64 { yield n; let v, _ = resume(all[0]); yield v; }\n"
            "var all: again[>..] = [];\n"
            "fn main() { all.push(again { 1 }); resume(all[0]); }\n",
            "a coroutine can't resume one of its own kind",
        )
        self.assert_check_fails(
            "coro_borrow_across_yield",
            "coro fn bad() yield i64 { var x = 1; let r .= x; yield 0; print(r); }\n"
            "fn main() { var c = bad {}; resume(c); }\n",
        )

    def test_coroutines_in_threads_native_and_wasm32(self):
        source = """\
struct Job { base: i64 }
struct Out { total: i64 }

coro fn add_steps(base: i64, n: i64) -> i64 yield i64 {
    var acc = base;
    for i in 0..n {
        yield acc;
        acc += i + 1;
    }
    return acc;
}

thread_fn worker() {
    let job = qget<Job>();
    var c = add_steps { base: job.base, n: 4 };
    var sum = 0;
    loop {
        let v, more = resume(c);
        if !more { break; }
        sum += v;
    }
    qput(Out { total: sum + result(c) });
}

fn main() {
    let h1 = thread_spawn(worker);
    let h2 = thread_spawn(worker);
    qput(Job { base: 10 });
    qput(Job { base: 20 });
    let r1 = qget<Out>().total;
    let r2 = qget<Out>().total;
    thread_wait(h1);
    thread_wait(h2);
    print(r1 + r2);
}
"""
        # base=10: yields 10,11,13,16 (sum=50), result=20 => 70
        # base=20: yields 20,21,23,26 (sum=90), result=30 => 120
        # total = 190 (order-independent across concurrent workers)
        expected = "190\n"
        for opt in (0, 2):
            with self.subTest(target="native", opt=opt):
                res = self.build_and_run_native("coro_thread_parity", source, opt=opt)
                self.assertEqual((res.returncode, res.stdout), (0, expected), res.stderr)
            if self.node is not None:
                with self.subTest(target="wasm32-node", opt=opt):
                    res = self.build_and_run_wasm(
                        "coro_thread_parity",
                        source,
                        opt=opt,
                        memory64=False,
                        runner=[self.node, str(RUN_WASM)],
                    )
                    self.assertEqual((res.returncode, res.stdout), (0, expected), res.stderr)


if __name__ == "__main__":
    unittest.main()
