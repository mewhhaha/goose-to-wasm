#!/usr/bin/env python3
"""Tests for compiler-native Wasm 3.0 pooled multi-memory data stacks (--wasm-multi-memory)."""
from __future__ import annotations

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

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(
    os.environ.get(
        "GOOSE_COMPILER",
        ROOT / "build/dev/bin/goosew" if (ROOT / "build/dev/bin/goosew").is_file() else ROOT / "build/bin/goosew",
    )
).resolve()
BASELINE_COMPILER = Path(
    os.environ.get("GOOSE_BASELINE_COMPILER", "")
)
STDLIB = Path(os.environ.get("GOOSE_STDLIB", ROOT / "stdlib")).resolve()
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"
RUN_WASMTIME_PY = ROOT / "scripts/run_wasmtime.py"
RUST_WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"


def find_wasmtime_python() -> str | None:
    candidates = [
        ROOT / ".venv/bin/python",
        Path(sys.executable),
    ]
    for cand in candidates:
        if not cand.is_file():
            continue
        probe = subprocess.run(
            [str(cand), "-c", "import wasmtime; c = wasmtime.Config(); c.wasm_custom_page_sizes = True"],
            capture_output=True, text=True, check=False,
        )
        if probe.returncode == 0:
            return str(cand)
    return None


WASMTIME_PY = find_wasmtime_python()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def memory_count(module: bytes) -> int:
    """The number of memories a module declares."""
    def uleb(at: int) -> tuple[int, int]:
        value = shift = 0
        while True:
            byte = module[at]
            at += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return value, at

    at = 8
    while at < len(module):
        section = module[at]
        size, at = uleb(at + 1)
        if section == 5:
            return uleb(at)[0]
        at += size
    return 0


def run_v8(wasm: Path, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["node", str(RUN_WASM_JS), str(wasm)],
        cwd=cwd or ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )


def run_wasmtime(wasm: Path, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    if RUST_WASMTIME.is_file():
        cmd = [str(RUST_WASMTIME), str(wasm), "--no-cache"]
    elif WASMTIME_PY:
        cmd = [WASMTIME_PY, str(RUN_WASMTIME_PY), str(wasm)]
    else:
        raise RuntimeError("No Wasmtime 50 runner available")
    return subprocess.run(
        cmd, cwd=cwd or ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )


def query_grown_bytes_v8(wasm: Path) -> int:
    js = r"""
import fs from 'node:fs';
const mod = new WebAssembly.Module(fs.readFileSync(process.argv[1]));
const imports = {
  goose: {
    write() {}, print_i64() {}, print_u64() {}, print_f64() {}, print_f32() {},
    format_f64() { return 0; }, format_f32() { return 0; },
    print_bool() {}, newline() {},
    abort(_p, _n, line) { throw new Error('abort ' + line); },
    exit(c) { if (c !== 0) throw new Error('exit ' + c); },
  },
  env: { gs_trim_memory() { return 0; } },
};
for (const imp of WebAssembly.Module.imports(mod)) {
  imports[imp.module] ||= {};
  if (!(imp.name in imports[imp.module])) imports[imp.module][imp.name] = () => 0;
}
const inst = new WebAssembly.Instance(mod, imports);
inst.exports._start();
console.log(String(inst.exports['goose.grown_bytes']()));
"""
    res = subprocess.run(
        ["node", "--input-type=module", "-e", js, str(wasm)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )
    if res.returncode != 0:
        raise AssertionError(f"v8 grown_bytes probe failed: {res.stderr}")
    return int(res.stdout.strip().splitlines()[-1])


def query_grown_bytes_wasmtime(wasm: Path) -> tuple[str, int]:
    assert WASMTIME_PY is not None
    code = r"""
import importlib.util, json, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("rw", sys.argv[1])
rw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rw)
grown = []
def hook(store, exports):
    exports["_start"](store)
    grown.append(int(exports["goose.grown_bytes"](store)))
res = rw.run_module(Path(sys.argv[2]).read_bytes(), "", invoke_start=hook, timing=False)
print(json.dumps({
    "exit_code": res["exit_code"],
    "stdout": res["stdout"].decode("utf-8", errors="replace") if isinstance(res["stdout"], bytes) else res["stdout"],
    "stderr": res["stderr"].decode("utf-8", errors="replace") if isinstance(res["stderr"], bytes) else res["stderr"],
    "grown_bytes": grown[0] if grown else -1,
}))
"""
    res = subprocess.run(
        [WASMTIME_PY, "-c", code, str(RUN_WASMTIME_PY), str(wasm)],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )
    if res.returncode != 0:
        raise AssertionError(f"wasmtime grown_bytes probe failed: {res.stderr}")
    data = json.loads(res.stdout.strip().splitlines()[-1])
    if data["exit_code"] != 0:
        raise AssertionError(f"wasmtime module failed: {data['stderr']}")
    return data["stdout"], int(data["grown_bytes"])


LIVE_ALIASES_SRC = """
fn main() {
    var data: i64[>..] = [];
    for i in 0..64 { data.push(i * 17 + 3); }
    let first_ref: i64& = data[0];
    let mid_ref: i64& = data[31];
    let head: const i64[:] = data[0..64];
    var total: i64 = 0;
    for i in 64..1180000 {
        data.push((i * 13 + 7) & 1023);
        if (i & 65535) == 0 {
            total += first_ref + mid_ref + head[63];
        }
    }
    first_ref = 999;
    mid_ref = 777;
    var check: i64 = data[0] + data[31] + head[0] + head[31] + data[1179999] + total;
    print(check);
}
"""

ASYMMETRIC_SKEW_SRC = """
fn main() {
    var b0: u8[>..] = []; var b1: u8[>..] = []; var b2: u8[>..] = []; var b3: u8[>..] = [];
    var b4: u8[>..] = []; var b5: u8[>..] = []; var b6: u8[>..] = []; var b7: u8[>..] = [];
    var b8: u8[>..] = []; var b9: u8[>..] = []; var b10: u8[>..] = []; var b11: u8[>..] = [];
    var b12: u8[>..] = []; var b13: u8[>..] = []; var b14: u8[>..] = [];
    var big: u8[>..] = [];
    for i in 0..128 {
        let v: u8 = (i & 255) as u8;
        b0.push(v); b1.push(v); b2.push(v); b3.push(v);
        b4.push(v); b5.push(v); b6.push(v); b7.push(v);
        b8.push(v); b9.push(v); b10.push(v); b11.push(v);
        b12.push(v); b13.push(v); b14.push(v);
    }
    for i in 0..10485760 {
        big.push(((i * 31 + 17) & 255) as u8);
    }
    var sum: i64 = (b0[127] as i64) + (b7[64] as i64) + (b14[1] as i64) + (big[0] as i64) + (big[10485759] as i64);
    print(sum);
    print(big.len);
}
"""

LOCKSTEP_GROWTH_SRC = """
fn main() {
    var a: i64[>..] = []; var b: i64[>..] = []; var c: i64[>..] = []; var d: i64[>..] = [];
    for i in 0..262144 {
        a.push(i);
        b.push(i * 2 + 1);
        c.push(i * 3 + 2);
        d.push(i * 5 + 3);
    }
    var acc: i64 = 0;
    for i in 0..262144 {
        acc += (a[i] ^ b[i]) + (c[i] ^ d[i]);
    }
    print(acc);
}
"""

SCOPE_CHURN_SRC = """
fn churn_once(seed: i64) -> i64 {
    var tmp: i64[>..] = [];
    for i in 0..131072 { tmp.push((i + seed) & 4095); }
    return tmp[0] + tmp[65536] + tmp[131071];
}
fn main() {
    var total: i64 = 0;
    for round in 0..40 { total += churn_once(round * 7); }
    print(total);
}
"""


@unittest.skipUnless(COMPILER.is_file() and shutil.which("node"), "requires bootstrapped goosew and node")
class WasmMultiMemoryTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.work = Path(td.name)

    def compile(self, source: str | Path, *extra: str, name: str = "prog.wasm", compiler: Path | None = None) -> Path:
        if isinstance(source, Path):
            src = source
        else:
            src = self.work / f"{Path(name).stem}.goose"
            src.write_text(source)
        out = self.work / name
        res = subprocess.run(
            [str(compiler or COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", "--no-daemon", *extra, "-o", str(out)],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(res.returncode, 0, f"compile failed ({extra}):\n{res.stdout}\n{res.stderr}")
        return out

    def assert_runs_on_both(self, wasm: Path, expected: str, cwd: Path | None = None):
        r_v8 = run_v8(wasm, cwd=cwd)
        self.assertEqual(r_v8.returncode, 0, f"V8 failed:\n{r_v8.stdout}\n{r_v8.stderr}")
        self.assertEqual(r_v8.stdout, expected, f"V8 stdout mismatch for {wasm.name}")
        if RUST_WASMTIME.is_file() or WASMTIME_PY:
            r_wt = run_wasmtime(wasm, cwd=cwd)
            self.assertEqual(r_wt.returncode, 0, f"Wasmtime failed:\n{r_wt.stdout}\n{r_wt.stderr}")
            self.assertEqual(r_wt.stdout, expected, f"Wasmtime stdout mismatch for {wasm.name}")

    def test_stack_selection(self):
        src = ROOT / "examples/sieve.goose"
        for flags in ([], ["--wasm-memory64"]):
            default = self.compile(src, *flags).read_bytes()
            self.assertIn(b"goose.grown_bytes", default)
            self.assertEqual(1, memory_count(default))
            portable = self.compile(src, "--portable", *flags).read_bytes()
            self.assertIn(b"goose.grown_bytes", portable)
            self.assertGreater(memory_count(portable), 1)
            self.assertEqual(portable, self.compile(src, "--wasm-multi-memory", *flags).read_bytes())
            fixed = self.compile(src, "--wasm-fixed-regions", *flags).read_bytes()
            self.assertNotIn(b"goose.grown_bytes", fixed)
            self.assertEqual(fixed, self.compile(src, "--wasm-worker-arrays", *flags).read_bytes())

    def test_budget_that_needs_separate_memories_warns(self):
        def build(*flags):
            out = self.work / "budget.wasm"
            result = subprocess.run([COMPILER, ROOT / "examples/sieve.goose", "--target", "wasm-direct", *flags,
                                     "-o", out], capture_output=True, text=True, check=True)
            return memory_count(out.read_bytes()), result.stderr

        wide = ["--wasm-memory64", "--wasm-max-pages"]
        for level in ("-O0", "-O2"):
            memories, warning = build(level, *wide, "200000")
            self.assertGreater(memories, 1)
            self.assertRegex(warning, r"\Agoosew: warning: this Wasm is slower because its \d+ data stacks")
            most = int(re.search(r"--wasm-max-pages (\d+)` or less", warning)[1])
            self.assertEqual((1, ""), build(level, *wide, str(most)))
            self.assertGreater(build(level, *wide, str(most + 1))[0], 1)
            for flag in ("--portable", "--wasm-sparse-stacks", "--wasm-fixed-regions"):
                self.assertEqual("", build(level, *wide, "200000", flag)[1])
            self.assertEqual("", build(level)[1])

    def test_budget_warning_is_the_same_on_a_second_thread(self):
        # A program of this size generates its Wasm on a second thread, which has to pass the warning on.
        builds = []
        for jobs in ("1", "4"):
            out = self.work / f"compiler-{jobs}.wasm"
            result = subprocess.run([COMPILER, ROOT / "selfhost/main.goose", "--stdlib", ROOT / "stdlib", "-O2",
                                     "--wasm-memory64", "--wasm-max-pages", "4194304", "--target", "wasm-direct",
                                     "--jobs", jobs, "-o", out], capture_output=True, text=True, check=True)
            self.assertEqual(1, result.stderr.count("this Wasm is slower because its"))
            builds.append((sha256_file(out), result.stderr))
        self.assertEqual(*builds)

    def test_conflicting_stack_modes(self):
        for first, second in (("--portable", "--wasm-sparse-stacks"),
                              ("--wasm-fixed-regions", "--portable"),
                              ("--wasm-sparse-stacks", "--wasm-fixed-regions")):
            result = subprocess.run([COMPILER, ROOT / "examples/sieve.goose", first, second,
                                     "-o", self.work / "invalid.wasm"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot be combined", result.stderr)

    @unittest.skipUnless(BASELINE_COMPILER.is_file(), "requires baseline goosew for SHA-256 comparison")
    def test_fixed_regions_byte_identical_to_baseline(self):
        for example in ("examples/sorting.goose", "examples/sieve.goose"):
            src = ROOT / example
            for opt in ("-O0", "-O2"):
                for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
                    base = self.compile(src, opt, *width_flags, name=f"base_{src.stem}_{opt}_{tag}.wasm", compiler=BASELINE_COMPILER)
                    cand = self.compile(src, opt, "--wasm-fixed-regions", *width_flags, name=f"cand_{src.stem}_{opt}_{tag}.wasm", compiler=COMPILER)
                    self.assertEqual(
                        sha256_file(base), sha256_file(cand),
                        f"fixed-region output diverged for {example} {opt} {tag}",
                    )

    def test_live_aliases_wasm32_and_wasm64(self):
        ref = self.compile(LIVE_ALIASES_SRC, "-O2", "--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "1024", name="aliases_ref.wasm")
        expected = run_v8(ref).stdout
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm = self.compile(
                LIVE_ALIASES_SRC, "-O2", "--wasm-multi-memory", "--wasm-max-pages", "256", *width_flags,
                name=f"aliases_{tag}.wasm",
            )
            self.assert_runs_on_both(wasm, expected)
            grown = query_grown_bytes_v8(wasm)
            self.assertGreater(grown, 9 * 1024 * 1024)
            self.assertLessEqual(grown, 16 * 1024 * 1024)

    def test_asymmetric_skew_budget_and_grown_bytes(self):
        ref = self.compile(ASYMMETRIC_SKEW_SRC, "-O2", "--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "4096", name="skew_ref.wasm")
        expected = run_v8(ref).stdout
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm = self.compile(
                ASYMMETRIC_SKEW_SRC, "-O2", "--wasm-multi-memory", "--wasm-max-pages", "256", *width_flags,
                name=f"skew_{tag}.wasm",
            )
            self.assert_runs_on_both(wasm, expected)
            grown = query_grown_bytes_v8(wasm)
            # 10 MiB big bank + 15 * 64 KiB small banks + 64 KiB mem0 ~= 11.0 MiB (< 16 MiB)
            self.assertGreater(grown, 10 * 1024 * 1024)
            self.assertLessEqual(grown, 12 * 1024 * 1024)

    def test_lockstep_growth_and_scope_churn(self):
        for label, src in (("lockstep", LOCKSTEP_GROWTH_SRC), ("churn", SCOPE_CHURN_SRC)):
            ref = self.compile(src, "-O2", "--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "1024", name=f"{label}_ref.wasm")
            expected = run_v8(ref).stdout
            for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
                wasm = self.compile(
                    src, "-O2", "--wasm-multi-memory", "--wasm-max-pages", "256", *width_flags,
                    name=f"{label}_{tag}.wasm",
                )
                self.assert_runs_on_both(wasm, expected)

    def test_cross_bank_copy_and_slice_views(self):
        # 6 live banks (>4) exercises the O(K) chunked staging cross-bank copy path,
        # plus small <=4 banks exercises direct memory.copy $d $s.
        src = """
fn check_small() -> i64 {
    var a: u8[>..] = [];
    var b: u8[>..] = [];
    for i in 0..4096 { a.push(((i * 7 + 3) & 255) as u8); }
    b.append(a[..]);
    assert(a[..] == b[..]);
    return (b[0] as i64) + (b[4095] as i64);
}
fn check_many_banks() -> i64 {
    var v0: u8[>..] = []; var v1: u8[>..] = []; var v2: u8[>..] = [];
    var v3: u8[>..] = []; var v4: u8[>..] = []; var v5: u8[>..] = [];
    for i in 0..40000 { v0.push(((i * 11 + 5) & 255) as u8); }
    v1.append(v0[..]);
    v2.append(v1[1000..39000]);
    v3.append(v2[..]);
    v4.append(v3[0..20000]);
    v5.append(v4[..]);
    assert(v0[..] == v1[..]);
    assert(v2[..] == v3[..]);
    assert(v4[..] == v5[..]);
    return v5.len + (v5[0] as i64) + (v5[19999] as i64);
}
fn main() {
    print(check_small() + check_many_banks());
}
"""
        ref = self.compile(src, "-O2", "--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "512", name="xcopy_ref.wasm")
        expected = run_v8(ref).stdout
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm = self.compile(src, "-O2", "--wasm-multi-memory", *width_flags, name=f"xcopy_{tag}.wasm")
            self.assert_runs_on_both(wasm, expected)

    def test_bank_pool_reuse_across_many_scopes(self):
        src = """
fn make_and_sum(k: i64) -> i64 {
    var a: i64[>..] = [];
    var b: i64[>..] = [];
    for i in 0..2000 {
        a.push(i + k);
        b.push(i * 2 + k);
    }
    return a[1999] + b[1999];
}
fn main() {
    var acc: i64 = 0;
    for r in 0..30 { acc += make_and_sum(r); }
    print(acc);
}
"""
        ref = self.compile(src, "-O2", "--wasm-fixed-regions", name="reuse_ref.wasm")
        expected = run_v8(ref).stdout
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm = self.compile(
                src, "-O2", "--wasm-multi-memory", "--wasm-multi-memory-count", "4", *width_flags,
                name=f"reuse_{tag}.wasm",
            )
            self.assert_runs_on_both(wasm, expected)

    def test_pool_overflow_spillover_resilience(self):
        # 10 simultaneously live growing arrays + pinned references & slices
        # under tiny bank caps (K=2 and K=4) spill seamlessly into bank K
        # instead of trapping on pool exhaustion.
        src = """
fn main() {
    var a0: i64[>..] = []; var a1: i64[>..] = []; var a2: i64[>..] = [];
    var a3: i64[>..] = []; var a4: i64[>..] = []; var a5: i64[>..] = [];
    var a6: i64[>..] = []; var a7: i64[>..] = []; var a8: i64[>..] = [];
    var a9: i64[>..] = [];
    var empty0: i64[>..] = []; var empty1: i64[>..] = [];
    for i in 0..32 {
        a0.push(i + 10); a1.push(i + 20); a2.push(i + 30); a3.push(i + 40);
        a4.push(i + 50); a5.push(i + 60); a6.push(i + 70); a7.push(i + 80);
        a8.push(i + 90); a9.push(i + 100);
    }
    let r0: i64& = a0[0];
    let r5: i64& = a5[15];
    let r9: i64& = a9[31];
    let s8: const i64[:] = a8[4..12];
    for i in 32..600 {
        a0.push(i * 3); a1.push(i * 5); a5.push(i * 7); a9.push(i * 11);
    }
    r0 = 1111;
    r5 = 5555;
    r9 = 9999;
    // Also exercise whole-array assignment onto previously lazy-empty owners
    empty0 = a2[0..16];
    empty1.append(a7[..]);
    var total: i64 = a0[0] + a0[599] + a1[599] + a2[10] + a3[10] + a4[10]
                   + a5[15] + a5[599] + a6[10] + a7[10] + s8[0] + s8[7]
                   + a9[31] + a9[599] + empty0[0] + empty0[15] + empty1[31];
    print(total);
}
"""
        ref = self.compile(src, "-O2", "--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "512", name="overflow_ref.wasm")
        expected = run_v8(ref).stdout
        for cap in ("2", "4"):
            for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
                wasm = self.compile(
                    src, "-O2", "--wasm-multi-memory", "--wasm-multi-memory-count", cap,
                    "--wasm-max-pages", "256", *width_flags,
                    name=f"overflow_k{cap}_{tag}.wasm",
                )
                self.assert_runs_on_both(wasm, expected)
                if WASMTIME_PY is not None:
                    wasm_cps = self.compile(
                        src, "-O2", "--wasm-multi-memory", "--wasm-multi-memory-count", cap,
                        "--wasm-custom-page-sizes", "--wasm-max-pages", "256", *width_flags,
                        name=f"overflow_k{cap}_{tag}_cps.wasm",
                    )
                    out_cps, _ = query_grown_bytes_wasmtime(wasm_cps)
                    self.assertEqual(out_cps, expected)

    def test_small_k_inline_and_loop_specialization(self):
        # Exercises K=1..4 inline fast-path dispatch and loop bank specialization
        # across both memory-0 fixed arrays and virtual-bank slices, with inner
        # scalar locals, compound assignments, while loops, and for-in iteration.
        src = """
fn insertion_sort(xs: i32[:]) {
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
fn bump_and_sum(xs: i32[:], delta: i32) -> i64 {
    for i in 0..xs.len {
        xs[i] += delta;
    }
    var acc: i64 = 0;
    for x in xs {
        acc += x as i64;
    }
    return acc;
}
fn main() {
    var fixed: i32[8] = [8, 3, 7, 1, 5, 2, 6, 4];
    insertion_sort(fixed[..]);
    let s0 = bump_and_sum(fixed[..], 2);

    var g1: i32[>..] = [9, 4, 1, 7, 3, 8, 2, 6, 5];
    var g2: i32[>..] = [20, 10, 30, 5, 15];
    insertion_sort(g1[..]);
    insertion_sort(g2[1..5]);
    let s1 = bump_and_sum(g1[..], 3);
    let s2 = bump_and_sum(g2[..], 1);
    print(s0, " ", s1, " ", s2, " ", fixed[0], " ", g1[8], " ", g2[4]);
}
"""
        ref = self.compile(src, "-O2", "--wasm-fixed-regions", name="spec_ref.wasm")
        expected = run_v8(ref).stdout
        for opt in ("-O0", "-O2"):
            for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
                wasm = self.compile(
                    src, opt, "--wasm-multi-memory", *width_flags,
                    name=f"spec_{opt}_{tag}.wasm",
                )
                self.assert_runs_on_both(wasm, expected)

    def test_total_budget_enforced_across_banks(self):
        src = """
fn main() {
    var a: u8[>..] = []; var b: u8[>..] = []; var c: u8[>..] = [];
    for i in 0..262144 { a.push(1); b.push(2); c.push(3); }
    print(a.len + b.len + c.len);
}
"""
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm = self.compile(
                src, "-O2", "--wasm-multi-memory", "--wasm-initial-pages", "1", "--wasm-max-pages", "8", *width_flags,
                name=f"budget_{tag}.wasm",
            )
            r_v8 = run_v8(wasm)
            self.assertNotEqual(r_v8.returncode, 0)
            self.assertIn("exhausted", (r_v8.stderr + r_v8.stdout).lower())

    def test_host_io_virtual_slices_and_abort(self):
        src_io = """
import os;
fn main() {
    var msg: u8[>..] = [];
    msg.append("hello virtual multi-memory world!");
    assert(write_file("mm_io_test.txt", msg[..]));
    var back: u8[>..] = [];
    assert(read_file("mm_io_test.txt", back));
    assert(back[..] == msg[..]);
    // Also exercise >16 KiB staging path through memory 0 scratch
    var big: u8[>..] = [];
    for i in 0..24000 { big.push(((i * 13 + 7) & 255) as u8); }
    assert(write_file("mm_io_big.txt", big[..]));
    var big_back: u8[>..] = [];
    assert(read_file("mm_io_big.txt", big_back));
    assert(big_back[..] == big[..]);
    print(back[..]);
}
"""
        src_abort = """
fn main() {
    var msg: u8[>..] = [];
    msg.append("boom from virtual bank");
    abort(msg[..]);
}
"""
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            wasm_io = self.compile(src_io, "-O2", "--wasm-multi-memory", *width_flags, name=f"io_{tag}.wasm")
            self.assert_runs_on_both(wasm_io, "hello virtual multi-memory world!\n", cwd=self.work)

            wasm_ab = self.compile(src_abort, "-O2", "--wasm-multi-memory", *width_flags, name=f"abort_{tag}.wasm")
            r_v8 = run_v8(wasm_ab)
            self.assertNotEqual(r_v8.returncode, 0)
            self.assertIn("boom from virtual bank", r_v8.stderr + r_v8.stdout)
            if RUST_WASMTIME.is_file() or WASMTIME_PY:
                r_wt = run_wasmtime(wasm_ab)
                self.assertNotEqual(r_wt.returncode, 0)
                self.assertIn("boom from virtual bank", r_wt.stderr + r_wt.stdout)

    def test_host_may_reserve_twice_in_one_import(self):
        # A host that reads its input in chunks reserves room for each one
        # before the import returns, and every chunk has to reach the array.
        source = """import os;
fn main() {
    var data: u8[>..] = [9]; read_stdin(data);
    var bad = 0;
    for i in 1..data.len { if data[i] != (i - 1) % 251 { bad++; } }
    print(data.len, " ", bad, " ", data[0]);
}
"""
        payload = self.work / "input.bin"
        payload.write_bytes(bytes(i % 251 for i in range(300_001)))
        runner = ROOT / "scripts/run_wasm.mjs"
        text = runner.read_text()
        whole = "gs_os_read_stdin: (control) => {"
        self.assertEqual(1, text.count(whole))
        chunked = self.work / "chunked.mjs"
        chunked.write_text(text.replace(whole, whole + """
        const input = readInput();
        for (let at = 0; at < input.length; at += 4096) appendBytes(control, input.subarray(at, at + 4096));
        return;""").replace('from "../', f'from "{ROOT.as_uri()}/'))
        for level in ("-O0", "-O2"):
            for layout in ([], ["--portable"]):
                for width in ([], ["--wasm-memory64"]):
                    with self.subTest(level=level, layout=layout, width=width):
                        wasm = self.compile(source, level, *layout, *width)
                        with payload.open("rb") as stdin:
                            run = subprocess.run(["node", str(chunked), str(wasm)], cwd=ROOT, stdin=stdin,
                                                 capture_output=True, text=True, timeout=30)
                        self.assertEqual((0, "300002 0 9\n"), (run.returncode, run.stdout), run.stderr)

    def test_cli_validation(self):
        src = self.work / "empty.goose"
        src.write_text("fn main() { print(1); }\n")
        res = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--no-daemon", "--wasm-fixed-regions", "--wasm-custom-page-sizes", "-o", str(self.work / "x.wasm")],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("--wasm-multi-memory", res.stderr + res.stdout)

        res2 = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--no-daemon", "--wasm-multi-memory", "--wasm-multi-memory-count", "0", "-o", str(self.work / "y.wasm")],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(res2.returncode, 0)

    @unittest.skipUnless(WASMTIME_PY is not None, "requires Wasmtime 50 Python package with custom page sizes")
    def test_phase3_custom_page_sizes_wasmtime50(self):
        for width_flags, tag in (([], "w32"), (["--wasm-memory64"], "w64")):
            w64k = self.compile(
                ASYMMETRIC_SKEW_SRC, "-O2", "--wasm-multi-memory", "--wasm-max-pages", "256", *width_flags,
                name=f"skew_64k_{tag}.wasm",
            )
            w1b = self.compile(
                ASYMMETRIC_SKEW_SRC, "-O2", "--wasm-multi-memory", "--wasm-custom-page-sizes", "--wasm-max-pages", "256", *width_flags,
                name=f"skew_1b_{tag}.wasm",
            )
            out_64k, bytes_64k = query_grown_bytes_wasmtime(w64k)
            out_1b, bytes_1b = query_grown_bytes_wasmtime(w1b)
            self.assertEqual(out_64k, out_1b)
            # 15 tiny 128-byte arrays shrink from 15 * 64 KiB = 960 KiB down to 15 * 128 B = 1.875 KiB!
            saved = bytes_64k - bytes_1b
            self.assertGreater(
                saved, 900_000,
                f"expected >900 KiB reduction with (pagesize 1) on {tag}: 64k={bytes_64k}, 1b={bytes_1b}",
            )
            if RUST_WASMTIME.is_file():
                r_rust = run_wasmtime(w1b)
                self.assertEqual(r_rust.returncode, 0, r_rust.stderr)
                self.assertEqual(r_rust.stdout, out_64k)

    def test_wasm64_large_frame_offset_above_2gib(self):
        # Frame offsets above 2 GiB must stay i64 in CgSlot instead of truncating to i32.
        src = """
fn example(n: i64) {
    if n > 0 {
        var a: u8[1100000000];
        var b: u8[1100000000];
        a[0] = 1; b[0] = 2;
        print(a[0], b[0]);
    }
    var c: u8[32];
    c[0] = 3;
    print(c[0]);
}
fn main() { example(0); }
"""
        for opt in ("-O0", "-O2"):
            for jobs in ("1", "4"):
                wasm = self.compile(
                    src, opt, "--wasm-memory64", "--wasm-max-pages", "131072",
                    "--jobs", jobs, name=f"large_frame_{opt[1:]}_j{jobs}.wasm",
                )
                self.assert_runs_on_both(wasm, "3\n")

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("prlimit"), "Linux prlimit check")
    def test_pooled_wasm64_runs_within_2tib_address_space(self):
        # Matches the differential harness 2 TiB RLIMIT_AS cap against an 8+-memory pooled Wasm64 module.
        wasm = self.compile(
            ASYMMETRIC_SKEW_SRC, "-O2", "--wasm-memory64", "--wasm-max-pages", "256",
            name="bounded_as_w64.wasm",
        )
        expected = run_v8(wasm).stdout
        as_limit = "2199023255552"
        if RUST_WASMTIME.is_file():
            r_rust = subprocess.run(
                ["prlimit", f"--as={as_limit}", "--", str(RUST_WASMTIME), str(wasm)],
                cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_rust.returncode, 0, r_rust.stderr)
            self.assertEqual(r_rust.stdout, expected)
        if WASMTIME_PY is not None:
            r_py = subprocess.run(
                ["prlimit", f"--as={as_limit}", "--", WASMTIME_PY, str(ROOT / "scripts/run_wasmtime.py"), str(wasm)],
                cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_py.returncode, 0, r_py.stderr)
            self.assertEqual(r_py.stdout, expected)


if __name__ == "__main__":
    unittest.main()
