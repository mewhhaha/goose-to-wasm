#!/usr/bin/env python3
"""Qualify expanded bounds-check elision (BCE) and direct Wasm/C indexing."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = Path(os.environ.get("GOOSE_STDLIB", COMPILER.parent / "stdlib")).resolve()
WASMTIME_HOST = ROOT / "host/rust/target/release/goose-wasmtime"


def run_wasm(wasm: Path) -> subprocess.CompletedProcess[bytes]:
    if WASMTIME_HOST.is_file():
        return subprocess.run([WASMTIME_HOST, wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    return subprocess.run(["node", ROOT / "scripts/run_wasm.mjs", wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class BceAndDirectIndex(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def emit_c(self, source: str, opt: str = "-O2") -> tuple[str, Path]:
        src = self.work / "prog.goose"
        src.write_text(source)
        out_c = self.work / "prog.c"
        out_bin = self.work / "prog"
        res = subprocess.run(
            [str(ROOT / ".venv/bin/python"), str(ROOT / "scripts/goose_wasm.py"), "build",
             "--backend", "native", "--cc", "clang", "--jobs", "1",
             "--goose", str(COMPILER), "--stdlib", str(STDLIB), opt,
             "--build-dir", str(self.work / "nat"), "--emit-c", str(out_c), "-o", str(out_bin), str(src)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out_c.read_text(), out_bin

    def emit_wasm(self, source: str, *extra: str, name: str = "prog.wasm") -> Path:
        src = self.work / "prog.goose"
        src.write_text(source)
        out = self.work / name
        res = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", "-O2", *extra, "-o", str(out)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out

    def test_elision_patterns_in_c_and_wasm(self):
        source = """fn sum_while(xs: const i64[:]) -> i64 {
    var i: i64 = 0;
    var acc: i64 = 0;
    while i < xs.len {
        acc += xs[i];
        i++;
    }
    return acc;
}
fn insertion(xs: i64[:]) {
    for i in 1..xs.len {
        let v = xs[i];
        var j = i;
        while j > 0 && xs[j - 1] > v {
            xs[j] = xs[j - 1];
            j--;
        }
        xs[j] = v;
    }
}
fn same_slice(a: const i64[:], b: const i64[:]) -> bool {
    if a.len != b.len { return false; }
    for v, i in a {
        if b[i] != v { return false; }
    }
    return true;
}
fn guard_and_early_exit(xs: const i64[:], idx: i64) -> i64 {
    if idx < 0 || idx >= xs.len { return -1; }
    let a = xs[idx];
    guard idx >= 0 && idx < xs.len else { return -2; }
    return a + xs[idx];
}
fn push_resize_mask(id: i64, u: u64, byte: u8) -> i64 {
    var arr: i64[>..] = [];
    arr.push(11);
    let last = arr[arr.len - 1];
    arr.resize(id + 1, 7);
    let at_id = arr[id];
    var lut: i64[256] = [0; 256];
    lut[byte] = 5;
    let mask_arr: i64[4] = [1, 2, 3, 4];
    let m = mask_arr.len - 1;
    let masked = mask_arr[id & m];
    let modv = mask_arr[(u % (mask_arr.len as u64)) as i64];
    return last + at_id + lut[byte] + masked + modv;
}
fn main() {
    var xs: i64[>..] = [5, 2, 4, 1, 3];
    insertion(xs);
    var ys: i64[>..] = [1, 2, 3, 4, 5];
    print(sum_while(xs), " ", same_slice(xs, ys), " ", guard_and_early_exit(xs, 2), " ", push_resize_mask(3, 9, 42));
}
"""
        c_text, bin_path = self.emit_c(source, "-O2")
        prog_c = c_text.split("G_FN void g_initialize(void);", 1)[1]
        unchecked_hits = (
            prog_c.count("g_element_unchecked(")
            + prog_c.count("g_element_unchecked_nn(")
            + prog_c.count(".data+(uint64_t)")
            + prog_c.count(".base+(uintptr_t)((uint64_t)")
        )
        self.assertGreaterEqual(unchecked_hits, 12)
        self.assertLessEqual(prog_c.count("g_element_at_nn(") + prog_c.count("g_element_at("), 1)
        nat = subprocess.run([str(bin_path)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        expected = "15 true 6 29\n"
        self.assertEqual(nat.stdout, expected)

        for extra, name in [
            (("--wasm-bundled-host",), "prog32.wasm"),
            (("--wasm-memory64", "--wasm-bundled-host"), "prog64.wasm"),
        ]:
            wasm = self.emit_wasm(source, *extra, name=name)
            res = run_wasm(wasm)
            self.assertEqual(res.returncode, 0, res.stderr.decode(errors="replace"))
            self.assertEqual(res.stdout.decode(), expected)

    def test_unsound_cases_still_trap(self):
        cases = [
            ("non_diverging_if", """fn bad(xs: const i64[:], i: i64) -> i64 {
    if i < 0 || i >= xs.len { let _ = 0; }
    return xs[i];
}
fn main() { var a: i64[>..] = [1, 2]; print(bad(a, 5)); }
"""),
            ("push_invalidates_len_eq", """fn bad(a: i64[>..]&, b: i64[>..]&) -> i64 {
    if a.len != b.len { return 0; }
    a.push(9);
    var s: i64 = 0;
    for v, i in a { s += b[i]; }
    return s;
}
fn main() { var a: i64[>..] = [1, 2]; var b: i64[>..] = [3, 4]; print(bad(a, b)); }
"""),
            ("dec_before_minus_one", """fn bad(xs: i64[:]) -> i64 {
    var s: i64 = 0;
    for i in 1..xs.len {
        var j = i;
        while j > 0 {
            j--;
            s += xs[j - 1];
        }
    }
    return s;
}
fn main() { var a: i64[>..] = [1, 2, 3]; print(bad(a)); }
"""),
            ("pop_in_for_loop", """fn bad(xs: i64[>..]&) -> i64 {
    var s: i64 = 0;
    for i in 0..xs.len {
        if xs.len > 0 { let _ = xs.pop(); }
        s += xs[i];
    }
    return s;
}
fn main() { var a: i64[>..] = [1, 2, 3]; print(bad(a)); }
"""),
            ("while_step_two", """fn bad(xs: const i64[:]) -> i64 {
    var i: i64 = 0;
    var s: i64 = 0;
    while i < xs.len {
        i += 2;
        s += xs[i];
    }
    return s;
}
fn main() { var a: i64[>..] = [1, 2, 3]; print(bad(a)); }
"""),
            ("while_break_invalidates_exit", """fn bad(xs: i64[>..]&, id: i64) -> i64 {
    while xs.len <= id { break; }
    return xs[id];
}
fn main() { var a: i64[>..] = [1]; print(bad(a, 5)); }
"""),
        ]
        for label, source in cases:
            with self.subTest(case=label):
                _, bin_path = self.emit_c(source, "-O2")
                nat = subprocess.run([str(bin_path)], stdin=subprocess.DEVNULL, capture_output=True, text=True)
                self.assertNotEqual(nat.returncode, 0, f"{label} native did not trap!")
                self.assertIn("out of bounds", nat.stderr)
                for extra, suffix in [(("--wasm-bundled-host",), "32"), (("--wasm-memory64", "--wasm-bundled-host"), "64")]:
                    wasm = self.emit_wasm(source, *extra, name=f"{label}_{suffix}.wasm")
                    res = run_wasm(wasm)
                    self.assertNotEqual(res.returncode, 0, f"{label} wasm{suffix} did not trap!")
                    self.assertIn("out of bounds", res.stderr.decode(errors="replace"))

    def test_replaced_storage_keeps_checks(self):
        """A reference sees each part of a value change while it is replaced (§4.4)."""
        prelude = "let data: i64[4] = [1, 2, 3, 4];\nstruct W { at: const i64[:] }\nstruct Big { w: W, xs: i64[>..] }\n"
        cases = [
            ("whole_array", """fn main() {
    var x: i64[>..] = [1, 2, 3];
    let r: const i64[>..]& = x;
    if r.len > 2 { x = [1]; print(r[2]); }
}
"""),
            ("whole_slice", """let data: i64[4] = [1, 2, 3, 4];
fn main() {
    var s: const i64[:] = data[..];
    let r: const (const i64[:])& = s;
    if r.len > 2 { s = data[..1]; print(r[2]); }
}
"""),
            ("whole_record", prelude + """var x: W = W { at: data[..] };
let small: W = W { at: data[..1] };
fn main() { let r: const W& = x; if r.at.len > 2 { x = small; print(r.at[2]); } }
"""),
            ("whole_record_index", """var data: i64[>..] = [1, 2, 3, 4];
struct I { i: u32 }
fn main() { var x = I { i: 1 }; let r: const I& = x; if r.i < data.len { x = I { i: 99 }; print(data[r.i]); } }
"""),
            ("field_built_in_place", prelude + """fn main() {
    var x = Big { w: W { at: data[..] }, xs: [1] };
    let r: const W& = x.w;
    if r.at.len > 2 { x = Big { w: W { at: data[..1] }, xs: [r.at[2]] }; print(x.xs[0]); }
}
"""),
            ("field_copied_in_place", prelude + """let small: W = W { at: data[..1] };
fn main() {
    var x = Big { w: W { at: data[..] }, xs: [1] };
    let r: const W& = x.w;
    if r.at.len > 2 { x = Big { w: small, xs: [r.at[2]] }; print(x.xs[0]); }
}
"""),
            ("result_in_callers_variable", prelude + """recursive fn make(r: const W&, n: i64) -> Big {
    if n > 0 { return make(r, n - 1); }
    if r.at.len < 3 { return Big { w: W { at: data[..1] }, xs: [1] }; }
    return Big { w: W { at: data[..1] }, xs: [r.at[2]] };
}
fn main() { var x = Big { w: W { at: data[..] }, xs: [1] }; x = make(x.w, 1); print(x.xs[0]); }
"""),
            ("result_in_element", """struct N { v: i64, at: i64[..4], w: i64, next: N&<u32>? }
fn make(r: const N&) -> N {
    if r.at.len < 3 { return N { v: 1, at: [1], w: 1, next: null }; }
    return N { v: 1, at: [1], w: r.at[2], next: null };
}
fn main() {
    var ns: N[>..] = [];
    ns.push(N { v: 1, at: [1, 2, 3], w: 1, next: null });
    ns[0] = make(ns[0]);
    print(ns[0].w);
}
"""),
            ("default_fill_repeats", """var g: i64[>..] = [1, 2, 3];
fn shorten(x: i64) -> i64 { g.pop(); return x; }
struct D { x: i64 = shorten(g[1]) }
struct F { ds: D[3] }
fn main() { if g.len > 2 { let f = F { .. }; print(f.ds[2].x); } }
"""),
        ]
        repeated = "q = b; " * 125
        cases += [
            ("loop_replaces_by_name", prelude + """fn main() {
    var x = W { at: data[..] }; let y = W { at: data[..1] };
    let r: const W& = x; var s = 0;
    for i in 0..r.at.len { s += r.at[i]; x = y; }
    print(s);
}
"""),
            ("loop_writes", """struct M { at: i64[:] }
fn main() {
    var a: i64[4] = [1, 2, 3, 4]; var b: i64[4] = [7; 4];
    var x = M { at: a[..] }; let y = M { at: b[..1] };
    let r: const M& = x;
    for i in 0..r.at.len { r.at[i] = 0; x = y; }
    print(b);
}
"""),
            ("loop_descends", prelude + """var x: W = W { at: data[..] };
let y: W = W { at: data[..1] };
fn main() {
    let r: const W& = x; var j: i64 = 3; var s = 0;
    if j < r.at.len { while j > 0 { s += r.at[j]; x = y; j--; } }
    print(s);
}
"""),
            ("loop_by_reference", prelude + """fn main() {
    var ws: W[2] = [W { at: data[..] }, W { at: data[..] }];
    let z: W[2] = [W { at: data[..1] }, W { at: data[..1] }];
    for &w in ws { if w.at.len > 2 { ws = z; print(w.at[2]); } }
}
"""),
            ("element_of_slice", prelude + """fn main() {
    var ws: W[2] = [W { at: data[..] }, W { at: data[..] }];
    let z: W[2] = [W { at: data[..1] }, W { at: data[..1] }];
    let s: const W[:] = ws[..]; let w: const W& = s[1];
    if w.at.len > 2 { ws = z; print(w.at[2]); }
}
"""),
            # The scan of the loop body gives up exactly at `z[a]`.
            ("scan_budget_ends", prelude + f"""fn main() {{
    var x = W {{ at: data[..] }}; let y = W {{ at: data[..1] }}; let r: const W& = x;
    let z: i64[>..] = [1, 2]; let a = 1; let b = 2; var q = 0; var s = 0; var k = 0;
    if r.at.len > 2 {{ while k < 2 {{ k += 1; {repeated}z[a]; s += r.at[2]; x = y; }} }}
    print(s + q);
}}
"""),
        ]
        for label, source in cases:
            for extra, suffix in [((), "32"), (("--wasm-memory64",), "64")]:
                with self.subTest(case=label, memory=suffix):
                    wasm = self.emit_wasm(source, *extra, "--wasm-bundled-host", name=f"{label}_{suffix}.wasm")
                    res = run_wasm(wasm)
                    self.assertNotEqual(res.returncode, 0, f"{label} wasm{suffix} did not trap!")
                    self.assertIn("out of bounds", res.stderr.decode(errors="replace"))

    def test_loop_reads_replaced_elements(self):
        """A loop must not keep the pointer and length of an element that it replaces."""
        prelude = "let data: i64[4] = [1, 2, 3, 4];\nstruct W { at: const i64[:] }\nstruct X { ws: W[2] }\n"
        full = "[W { at: data[..] }, W { at: data[..] }]"
        short = "[W { at: data[..1] }, W { at: data[..1] }]"
        cases = [
            ("by_reference", f"var ws: W[2] = {full}; let z: W[2] = {short};\n"
             "    for &w in ws { for i in 0..3 { print(w.at.len); ws = z; } }", "4 1 1 1 1 1"),
            ("reference", f"var ws: W[2] = {full}; let z: W[2] = {short};\n"
             "    let w: const W& = ws[0]; for i in 0..3 { print(w.at.len); ws = z; }", "4 1 1"),
            ("field", f"var x = X {{ ws: {full} }}; let z: W[2] = {short};\n"
             "    let w: const W& = x.ws[0]; for i in 0..3 { print(w.at.len); x.ws = z; }", "4 1 1"),
            ("slices", "var ws: (const i64[:])[2] = [data[..], data[..]]; let z: (const i64[:])[2] = [data[..1], data[..1]];\n"
             "    for &w in ws { for i in 0..3 { print(w.len); ws = z; } }", "4 1 1 1 1 1"),
            ("push_after_pop", "var ws: W[..2] = [W { at: data[..] }]; let small = W { at: data[..1] };\n"
             "    let w: const W& = ws[0]; for i in 0..3 { print(w.at.len); ws.pop(); ws.push(copy(small)); }", "4 1 1"),
        ]
        for label, body, expected in cases:
            source = prelude + "fn main() {\n    " + body + "\n}\n"
            with self.subTest(case=label):
                res = run_wasm(self.emit_wasm(source, "--wasm-bundled-host", name=f"{label}.wasm"))
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout.decode().split(), expected.split())
                _, native = self.emit_c(source)
                res = subprocess.run([str(native)], stdin=subprocess.DEVNULL, capture_output=True, text=True)
                self.assertEqual(res.stdout.split(), expected.split())


if __name__ == "__main__":
    unittest.main()
