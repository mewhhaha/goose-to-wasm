#!/usr/bin/env python3
"""Goose v2026.5 language, C-host (§7.11), bug-fix (#420/#429/#441/#466), and Direct Wasm parity tests."""
import os
from pathlib import Path
import shutil
import subprocess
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
    venv_py = ROOT / ".venv/bin/python"
    if venv_py.is_file():
        probe = subprocess.run(
            [str(venv_py), "-c", "import wasmtime"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
        if probe.returncode == 0:
            return [str(venv_py), str(RUN_WASMTIME)]
    node = shutil.which("node")
    if node:
        return [node, str(RUN_WASM)]
    return None


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class GooseV2026_5Parity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="goose-v2026-5-")
        self.work = Path(self.tmp.name)
        self.cc = find_cc()
        self.wasm_runner = find_wasm_runner()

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

    def build_and_run_native(self, name, source, opt=0, extra_cc=()):
        self.assertIsNotNone(self.cc, "native C compiler required")
        src = self.work / f"{name}.goose"
        src.write_text(source, encoding="utf-8")
        c_file = self.work / f"{name}_O{opt}.c"
        exe = self.work / f"{name}_O{opt}"
        comp = self.run_cmd([
            COMPILER, src, "--stdlib", SOURCE_STDLIB,
            "--target", "native", f"-O{opt}", "-o", c_file,
        ])
        self.assertEqual(comp.returncode, 0, f"goosew failed for {name} -O{opt}:\n{comp.stderr}")
        cc_res = self.run_cmd([
            self.cc, "-std=gnu11", f"-O{opt}", c_file, *extra_cc,
            "-lm", "-ldl", "-pthread", "-o", exe,
        ])
        self.assertEqual(cc_res.returncode, 0, f"cc failed for {name} -O{opt}:\n{cc_res.stderr}")
        return self.run_cmd([exe])

    def build_and_run_wasm(self, name, source, opt=0, memory64=False):
        self.assertIsNotNone(self.wasm_runner, "wasm runner (wasmtime or node) required")
        src = self.work / f"{name}.goose"
        src.write_text(source, encoding="utf-8")
        suffix = "m64" if memory64 else "m32"
        wasm = self.work / f"{name}_{suffix}_O{opt}.wasm"
        cmd = [
            COMPILER, src, "--stdlib", SOURCE_STDLIB,
            "--target", "wasm-direct", f"-O{opt}", "-o", wasm,
        ]
        if memory64:
            cmd.append("--wasm-memory64")
        comp = self.run_cmd(cmd)
        self.assertEqual(comp.returncode, 0, f"goosew wasm failed for {name} ({suffix} -O{opt}):\n{comp.stderr}")
        return self.run_cmd([*self.wasm_runner, wasm])

    def assert_all_targets_match(self, name, source, expected_stdout):
        for opt in (0, 2):
            with self.subTest(case=name, target="native", opt=opt):
                res = self.build_and_run_native(name, source, opt=opt)
                self.assertEqual((res.returncode, res.stdout), (0, expected_stdout), res.stderr)
            if self.wasm_runner is not None:
                for m64 in (False, True):
                    with self.subTest(case=name, target="wasm64" if m64 else "wasm32", opt=opt):
                        res = self.build_and_run_wasm(name, source, opt=opt, memory64=m64)
                        self.assertEqual((res.returncode, res.stdout), (0, expected_stdout), res.stderr)

    def test_section_7_11_export_reentry_and_c_hosts(self):
        # 1. Compile-time §7.11: extern fn naming an export symbol is rejected.
        bad = self.work / "extern_names_export.goose"
        bad.write_text(
            'export "c_twice" fn twice(n: i64) -> i64 { n * 2 }\n'
            'extern fn c_twice(n: i64) -> i64 = "c_twice";\n'
            'fn main() { print(c_twice(2)); }\n',
            encoding="utf-8",
        )
        res = self.run_cmd([COMPILER, "--check", "--stdlib", SOURCE_STDLIB, bad])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn(
            "extern fn c_twice is the C symbol of export fn twice: call twice directly; only a C host may call an export (§7.11)",
            res.stderr,
        )

        # 2. Runtime §7.11: C code called by Goose calling an export back panics.
        cb_h = self.work / "export_callback.h"
        cb_h.write_text(
            "#include <stdint.h>\n"
            "int64_t on_callback(int64_t n);\n"
            "static inline int64_t call_back(int64_t n) { return on_callback(n); }\n",
            encoding="utf-8",
        )
        cb_run = self.build_and_run_native(
            "export_callback",
            'extern fn call_back(n: i64) -> i64;\n'
            'export "on_callback" fn on_callback(n: i64) -> i64 {\n'
            '    let s = str("callback ", n);\n'
            '    return s.len;\n'
            '}\n'
            'fn main() {\n'
            '    let local = str("main local ", 42);\n'
            '    print(local, " ", on_callback(1));\n'
            '    print(local, " ", call_back(2));\n'
            '}\n',
            opt=0,
            extra_cc=("-include", str(cb_h)),
        )
        self.assertNotEqual(cb_run.returncode, 0)
        self.assertEqual(cb_run.stdout, "main local 42 10\n")
        self.assertIn("exported function called while Goose code is running on this thread (§7.11)", cb_run.stderr)

        # 3. Runtime §7.11: C code called from a worker calling an export back panics.
        wcb_h = self.work / "export_from_worker.h"
        wcb_h.write_text(
            "#include <stdint.h>\n"
            "int64_t on_worker_callback(int64_t n);\n"
            "static inline int64_t call_back(int64_t n) { return on_worker_callback(n); }\n",
            encoding="utf-8",
        )
        wcb_run = self.build_and_run_native(
            "export_from_worker",
            'extern fn call_back(n: i64) -> i64;\n'
            'export "on_worker_callback" fn on_callback(n: i64) -> i64 { n + 1 }\n'
            'thread_fn worker() { print(call_back(1)); }\n'
            'fn main() {\n'
            '    print("main ", on_callback(1));\n'
            '    thread_wait(thread_spawn(worker));\n'
            '}\n',
            opt=0,
            extra_cc=("-include", str(wcb_h)),
        )
        self.assertNotEqual(wcb_run.returncode, 0)
        self.assertEqual(wcb_run.stdout, "main 2\n")
        self.assertIn("exported function called while Goose code is running on this thread (§7.11)", wcb_run.stderr)

        # 4. C host: host_exit multi-round goose_init/goose_exit + live worker error.
        rt_c = self.work / "runtime.c"
        self.assertEqual(self.run_cmd([COMPILER, "--emit-runtime", rt_c]).returncode, 0)
        he_goose = self.work / "host_exit.goose"
        he_goose.write_text(
            "struct Note { n: i64 }\n"
            "struct Stop { n: i64 }\n"
            "var calls: i64;\n"
            "var seen: i64[>..] = [];\n"
            "thread_fn parked() {\n"
            "    let s = qget<Stop>();\n"
            '    print("parked: ", s.n);\n'
            "}\n"
            "export fn bump() -> i64 {\n"
            "    calls += 1;\n"
            "    seen.push(calls);\n"
            "    qput(Note { n: calls });\n"
            "    return calls;\n"
            "}\n"
            "export fn park() { thread_spawn(parked); }\n"
            'fn main() { print("main: calls ", calls, " seen ", seen.len); }\n',
            encoding="utf-8",
        )
        he_h = self.work / "host_exit.h"
        he_c = self.work / "host_exit_lib.c"
        he_comp = self.run_cmd([
            COMPILER, he_goose, "--stdlib", SOURCE_STDLIB,
            "--header", he_h, "-O2", "-o", he_c,
        ])
        self.assertEqual(he_comp.returncode, 0, he_comp.stderr)
        he_host = self.work / "host_exit_main.c"
        he_host.write_text(
            '#include "host_exit.h"\n'
            '#include <stdio.h>\n'
            '#include <string.h>\n'
            'int main(int argc, char **argv) {\n'
            '    int live = argc > 1 && !strcmp(argv[1], "live");\n'
            '    setvbuf(stdout, NULL, _IONBF, 0);\n'
            '    goose_exit();\n'
            '    for (int round = 0; round < 3; round++) {\n'
            '        goose_init(argc, argv);\n'
            '        goose_init(argc, argv);\n'
            '        long long a = (long long)bump();\n'
            '        long long b = (long long)bump();\n'
            '        printf("round %d: %lld %lld\\n", round, a, b);\n'
            '        if (live && round == 2) park();\n'
            '        goose_exit();\n'
            '    }\n'
            '    puts("host done");\n'
            '    return 0;\n'
            '}\n',
            encoding="utf-8",
        )
        he_exe = self.work / "host_exit_bin"
        he_cc = self.run_cmd([
            self.cc, "-std=gnu11", "-O2", "-I", self.work,
            rt_c, he_c, he_host, "-lm", "-ldl", "-pthread", "-o", he_exe,
        ])
        self.assertEqual(he_cc.returncode, 0, he_cc.stderr)
        he_ok = self.run_cmd([he_exe])
        self.assertEqual(he_ok.returncode, 0, he_ok.stderr)
        self.assertEqual(
            he_ok.stdout,
            "main: calls 0 seen 0\nround 0: 1 2\n"
            "main: calls 0 seen 0\nround 1: 1 2\n"
            "main: calls 0 seen 0\nround 2: 1 2\n"
            "host done\n",
        )
        he_live = self.run_cmd([he_exe, "live"])
        self.assertNotEqual(he_live.returncode, 0)
        self.assertIn("goose_exit: a thread program is still running", he_live.stderr)

        # 5. C host: bce_export_entry keeps bounds checks for unchecked C callers at -O2.
        bce_goose = self.work / "bce_export_entry.goose"
        bce_goose.write_text(
            'export "c_pick" fn pick(dist: i32[:], i: i64) -> i32 { return dist[i]; }\n'
            'fn main() {\n'
            '    var d: i32[1] = [7];\n'
            '    print(pick(d, 0), " ", pick(d, 0));\n'
            '}\n',
            encoding="utf-8",
        )
        bce_h = self.work / "bce_export_entry.h"
        bce_c = self.work / "bce_export_entry_lib.c"
        self.assertEqual(
            self.run_cmd([
                COMPILER, bce_goose, "--stdlib", SOURCE_STDLIB,
                "--header", bce_h, "-O2", "-o", bce_c,
            ]).returncode,
            0,
        )
        bce_host = self.work / "bce_export_entry_main.c"
        bce_host.write_text(
            '#include "bce_export_entry.h"\n'
            '#include <stdio.h>\n'
            'int main(int argc, char **argv) {\n'
            '    setvbuf(stdout, NULL, _IONBF, 0);\n'
            '    goose_init(argc, argv);\n'
            '    gs_slice s = { (int32_t[]){ 7 }, 1 };\n'
            '    printf("c: %d\\n", (int)c_pick(s, 0));\n'
            '    c_pick(s, 1);\n'
            '    return 0;\n'
            '}\n',
            encoding="utf-8",
        )
        bce_exe = self.work / "bce_export_entry_bin"
        bce_cc = self.run_cmd([
            self.cc, "-std=gnu11", "-O2", "-I", self.work,
            rt_c, bce_c, bce_host, "-lm", "-ldl", "-pthread", "-o", bce_exe,
        ])
        self.assertEqual(bce_cc.returncode, 0, bce_cc.stderr)
        bce_run = self.run_cmd([bce_exe])
        self.assertNotEqual(bce_run.returncode, 0)
        self.assertEqual(bce_run.stdout, "7 7\nc: 7\n")
        self.assertIn("index 1 out of bounds (length 1)", bce_run.stderr)

    def test_upstream_bugs_420_429_441_466(self):
        # Issue #420: struct with prefix field + relative-tail array.
        self.assert_all_targets_match(
            "issue_420",
            "struct Entry { val: i32, prev: Entry&<u32>? = null }\n"
            "struct Box { head: i32, entries: Entry[>..] = [] }\n"
            "fn main() {\n"
            "    var b = Box { head: 9 };\n"
            "    let e0 .= b.entries.push(Entry { val: 10 });\n"
            "    let e1 .= b.entries.push(Entry { val: 20, prev: e0 });\n"
            "    let p = e1.prev;\n"
            '    if p { print(b.head, " ", p.val, " ", e1.val); }\n'
            "}\n",
            "9 10 20\n",
        )

        # Issue #466: mutable reference binding to struct with relative-tail array.
        self.assert_all_targets_match(
            "issue_466",
            "struct Node { v: i32, next: Node&<u32>? = null }\n"
            "struct List { tag: i32 = 1, values: Node[>..] = [] }\n"
            "fn main() {\n"
            "    var list = List { tag: 7 };\n"
            "    var selected .= list;\n"
            "    let a .= selected.values.push(Node { v: 11 });\n"
            "    let b .= selected.values.push(Node { v: 44, next: a });\n"
            "    let n = b.next;\n"
            '    if n { print(selected.tag, " ", n.v, " ", b.v); }\n'
            "}\n",
            "7 11 44\n",
        )

        # Issue #441: goosew copies an array with distances into a grow-shrink T[>..<] too.
        bad_441 = self.work / "issue_441.goose"
        bad_441.write_text(
            "struct Node { v: i32, next: Node&<u32>? = null }\n"
            "fn main() {\n"
            "    var src: Node[>..] = [];\n"
            "    src.push(Node { v: 1 });\n"
            "    let img = src.to_bytes();\n"
            "    let decoded, ok = from_bytes<Node[]>(img);\n"
            "    var bad: Node[>..<] = decoded;\n"
            "    print(ok, bad.len);\n"
            "}\n",
            encoding="utf-8",
        )
        res_441 = self.run_cmd([COMPILER, "--check", "--stdlib", SOURCE_STDLIB, bad_441])
        self.assertEqual(res_441.returncode, 0, res_441.stderr)

        # Issue #429: all 4 defer-ordering & shrink-before-defer soundness cases must be rejected.
        defer_cases = {
            "shrink_before_defer": (
                "fn main() {\n"
                "    var xs: i64[>..<] = [10, 20];\n"
                "    let r .= xs[0];\n"
                "    defer { print(r); };\n"
                "    xs.clear();\n"
                "}\n"
            ),
            "lifo_defer_shrink": (
                "fn main() {\n"
                "    var xs: i64[>..<] = [10, 20];\n"
                "    let r .= xs[0];\n"
                "    defer { print(r); };\n"
                "    defer { xs.clear(); };\n"
                "}\n"
            ),
            "return_across_defer_global_shrink": (
                "var g: i64[>..<] = [10, 20];\n"
                "fn f() -> i64& {\n"
                "    let r .= g[0];\n"
                "    defer { g.clear(); };\n"
                "    return r;\n"
                "}\n"
                "fn main() { print(f()); }\n"
            ),
            "loop_defer_shrink_before_use": (
                "fn main() {\n"
                "    var xs: i64[>..<] = [10, 20];\n"
                "    let r .= xs[0];\n"
                "    for i in 0..2 {\n"
                "        defer { print(r); };\n"
                "        if i == 0 { xs.pop(); break; }\n"
                "    }\n"
                "}\n"
            ),
        }
        for cname, code in defer_cases.items():
            with self.subTest(case=cname):
                p = self.work / f"issue_429_{cname}.goose"
                p.write_text(code, encoding="utf-8")
                res = self.run_cmd([COMPILER, "--check", "--stdlib", SOURCE_STDLIB, p])
                self.assertNotEqual(res.returncode, 0, f"expected rejection for {cname}")

    def test_direct_wasm_v2026_5_features(self):
        # 1. Namespace aliases.
        ns_helper = self.work / "very_long_ns_v5.goose"
        ns_helper.write_text(
            "namespace very_long_ns;\n"
            "struct Item { x: i64 }\n"
            "fn double_it(v: Item) -> i64 { v.x * 2 }\n",
            encoding="utf-8",
        )
        self.assert_all_targets_match(
            "v5_namespace_aliases",
            "import very_long_ns_v5;\n"
            "namespace vl = very_long_ns;\n"
            "fn main() {\n"
            "    let a = vl::Item { x: 21 };\n"
            "    print(vl::double_it(a));\n"
            "}\n",
            "42\n",
        )

        # 2. Enum-variant equality (fixed & generic).
        self.assert_all_targets_match(
            "v5_enum_variant_eq",
            "enum Kind { None, Num { v: i64 }, Tag { a: i64, b: i64 } }\n"
            "fn main() {\n"
            "    var k: Kind = Kind.Num { v: 7 };\n"
            "    let a = k == Kind.Num { v: 7 };\n"
            "    let b = Kind.Num { v: 8 } == k;\n"
            "    let c = k != Kind.None;\n"
            "    k = Kind.None;\n"
            "    let d = k == Kind.None;\n"
            '    print(a, " ", b, " ", c, " ", d);\n'
            "}\n",
            "true false true true\n",
        )

        # 3. Sequential cursor slicing (§3.10) + BCE checkfree proof.
        self.assert_all_targets_match(
            "v5_cursor_slices",
            "struct Event { t: i64, text: u8[varint] }\n"
            "checkfree fn run_len(log: const Event[:], lo: i64) -> i64 {\n"
            "    var from = log[..0];\n"
            "    var n = 0;\n"
            "    for e, i in log {\n"
            "        if e.t >= lo { if n == 0 { from = log[i..]; } n += 1; }\n"
            "    }\n"
            "    assert(n <= from.len);\n"
            "    return from[..n].len;\n"
            "}\n"
            "fn main() {\n"
            "    var log: Event[>..] = [];\n"
            '    for i in 6 { log.push(Event { t: i * 10, text: str("e", i) }); }\n'
            '    var sub = log[..0];\n'
            "    for e, i in log { if e.t == 20 { sub = log[i..]; break; } }\n"
            "    var sum = 0;\n"
            "    for e in sub[..3] { sum += e.t; }\n"
            '    print(run_len(log, 30), " ", sum);\n'
            "}\n",
            "3 90\n",
        )

        # 4. Whole-assignment exit emptying (§4.4) + left-to-right multi-initializer.
        self.assert_all_targets_match(
            "v5_exit_empty_and_ltr",
            "fn rebuild(xs: i64[>..]& , flag: bool) -> i64 {\n"
            "    if flag {\n"
            "        xs = [10, 20, 30];\n"
            "        return xs.len;\n"
            "    }\n"
            "    xs = [99];\n"
            "    return xs[0];\n"
            "}\n"
            "fn main() {\n"
            "    var a: i64[>..] = [1, 2];\n"
            "    let r1 = rebuild(a, true);\n"
            "    let r2 = rebuild(a, false);\n"
            "    let first, second = 5, first + 7;\n"
            '    print(r1, " ", r2, " ", a.len, " ", first, " ", second);\n'
            "}\n",
            "3 99 1 5 12\n",
        )

        # 5. from_bytes own-type destinations & dropped verdict.
        self.assert_all_targets_match(
            "v5_from_bytes_dest",
            "struct Node { v: i32, next: Node&<u32>? = null }\n"
            "fn main() {\n"
            "    var src: Node[>..] = [];\n"
            "    let n0 .= src.push(Node { v: 13 });\n"
            "    src.push(Node { v: 29, next: n0 });\n"
            "    let img = src.to_bytes();\n"
            "    let dst, ok = from_bytes<Node[>..]>(img);\n"
            "    let p = dst[1].next;\n"
            '    if ok && p { print(dst.len, " ", p.v, " ", dst[1].v); }\n'
            "}\n",
            "2 13 29\n",
        )


if __name__ == "__main__":
    unittest.main()
