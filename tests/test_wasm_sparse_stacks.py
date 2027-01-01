#!/usr/bin/env python3
"""Tests for --wasm-sparse-stacks and --wasm-stack-reserve (Sparse Wasm64 + OS madvise)."""
from __future__ import annotations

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
STDLIB = ROOT / "stdlib"
RUST_HOST = ROOT / "host/rust/target/release/goose-wasmtime"
NODE_RUNNER = ROOT / "scripts/run_wasm.mjs"
PY_WASMTIME = ROOT / "scripts/run_wasmtime.py"


def find_compiler() -> Path:
    env = os.environ.get("GOOSE_COMPILER")
    if env:
        return Path(env)
    for cand in (ROOT / "build/dev/bin/goosew", ROOT / "build/bin/goosew"):
        if cand.is_file():
            return cand
    return ROOT / "build/bin/goosew"


def find_wasmtime_python() -> Path | None:
    for cand in (
        ROOT / ".venv/bin/python",
        Path(sys.executable),
    ):
        if cand.is_file():
            probe = subprocess.run(
                [str(cand), "-c", "import wasmtime"],
                capture_output=True,
                check=False,
            )
            if probe.returncode == 0:
                return cand
    return None


COMPILER = find_compiler()


def compile_wasm(
    compiler: Path,
    source: Path,
    out_wasm: Path,
    extra_flags: list[str],
    opt: str = "-O2",
) -> subprocess.CompletedProcess:
    cmd = [
        str(compiler),
        str(source),
        "--stdlib",
        str(STDLIB),
        "--target",
        "wasm-direct",
        opt,
        *extra_flags,
        "-o",
        str(out_wasm),
    ]
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)


def run_on_engine(engine: str, wasm_path: Path, extra_args: list[str] | None = None) -> subprocess.CompletedProcess:
    tail = ["--", *extra_args] if extra_args else []
    if engine == "wasmtime":
        cmd = [str(RUST_HOST), str(wasm_path), "--no-cache", *tail]
    elif engine == "v8":
        cmd = ["node", str(NODE_RUNNER), str(wasm_path), *tail]
    elif engine == "py-wasmtime":
        py = find_wasmtime_python()
        assert py is not None
        cmd = [str(py), str(PY_WASMTIME), str(wasm_path), *tail]
    else:
        raise ValueError(engine)
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)


WORKLOAD_SOURCES = {
    "live_aliases": """import std;
fn main() {
    var a: i64[>..] = [17, 29, 42];
    let kept: const i64& = a[0];
    let slice: const i64[:] = a[0..3];
    var b: i64[>..] = [14, 11, 12];
    var text: u8[>..] = [];
    text.append("goose-stable-prefix");
    let head_bytes: const u8[:] = text[0..19];
    for i in 0..1048576 {
        a.push(i * 3 + 1);
        if i < 131072 { b.push(i - 3); }
        if i < 524288 { text.push(((i * 7 + 13) & 127) as u8); }
    }
    copy_from(b[0..3], slice);
    var sum: i64 = kept + slice[1] + b[2] + a[a.len - 1] + b[b.len - 1];
    for c in head_bytes { sum += c; }
    sum += text[text.len - 1] + text.len;
    print(sum);
}
""",
    "asymmetric_skew": """fn main() {
    var big: i64[>..] = [];
    var s0: i64[>..] = []; var s1: i64[>..] = []; var s2: i64[>..] = [];
    var s3: i64[>..] = []; var s4: i64[>..] = []; var s5: i64[>..] = [];
    var s6: i64[>..] = []; var s7: i64[>..] = []; var s8: i64[>..] = [];
    var s9: i64[>..] = []; var s10: i64[>..] = []; var s11: i64[>..] = [];
    var s12: i64[>..] = []; var s13: i64[>..] = []; var s14: i64[>..] = [];
    for k in 0..16 {
        s0.push(k + 1); s1.push(k + 2); s2.push(k + 3); s3.push(k + 4);
        s4.push(k + 5); s5.push(k + 6); s6.push(k + 7); s7.push(k + 8);
        s8.push(k + 9); s9.push(k + 10); s10.push(k + 11); s11.push(k + 12);
        s12.push(k + 13); s13.push(k + 14); s14.push(k + 15);
    }
    for i in 0..1310720 { big.push((i * 17) ^ (i >> 3)); }
    var sum: i64 = big[0] + big[big.len / 2] + big[big.len - 1];
    sum += s0[15] + s1[15] + s2[15] + s3[15] + s4[15] + s5[15] + s6[15] + s7[15];
    sum += s8[15] + s9[15] + s10[15] + s11[15] + s12[15] + s13[15] + s14[15];
    print(sum);
}
""",
    "lockstep_growth": """fn main() {
    var a: i64[>..] = [];
    var b: i64[>..] = [];
    var c: i64[>..] = [];
    var d: i64[>..] = [];
    for i in 0..262144 {
        a.push(i * 3 + 1);
        b.push(i * 5 + 2);
        c.push(i * 7 + 3);
        d.push(i * 11 + 4);
    }
    var acc: i64 = 0;
    for i in 0..262144 {
        acc = (acc * 31 + a[i] ^ b[i] ^ c[i] ^ d[i]) & 2147483647;
    }
    print(acc);
}
""",
    "sort_throughput": """import std;
fn insertion_sort(xs: i64[:]) {
    for i in 1..xs.len {
        let v = xs[i];
        var j = i;
        while j > 0 && xs[j - 1] > v { xs[j] = xs[j - 1]; j--; }
        xs[j] = v;
    }
}
recursive fn merge_sort(xs: i64[:], tmp: i64[:]) {
    if xs.len <= 16 { insertion_sort(xs); return; }
    let mid = xs.len / 2;
    merge_sort(xs[..mid], tmp[..mid]);
    merge_sort(xs[mid..], tmp[mid..]);
    var i = 0; var j = mid; var k = 0;
    while i < mid && j < xs.len {
        if xs[j] < xs[i] { tmp[k] = xs[j]; j++; } else { tmp[k] = xs[i]; i++; }
        k++;
    }
    while i < mid { tmp[k] = xs[i]; i++; k++; }
    while j < xs.len { tmp[k] = xs[j]; j++; k++; }
    copy_from(xs, tmp[..xs.len]);
}
fn main() {
    let n: i64 = 250000;
    var xs: i64[>..] = [];
    var tmp: i64[>..] = [];
    var seed: u64 = 123456789;
    for i in 0..n {
        seed = seed * 6364136223846793005 + 1442695040888963407;
        xs.push(((seed >> 17) & 2147483647) as i64);
        tmp.push(0);
    }
    merge_sort(xs[..], tmp[..]);
    var ok = 1;
    var checksum: i64 = 0;
    for i in 0..n {
        if i > 0 && xs[i - 1] > xs[i] { ok = 0; }
        checksum = (checksum * 131 + xs[i]) & 2147483647;
    }
    print(ok, " ", xs[0], " ", xs[n - 1], " ", checksum);
}
""",
    "scope_churn": """import os;
fn main() {
    var keep: u8[>..] = [];
    keep.resize(262144, 41);
    var total: i64 = 0;
    for round in 0..40 {
        {
            var tmp: u8[>..] = [];
            tmp.resize(1048576, ((round * 13 + 7) & 127) as u8);
            total += (tmp[0] as i64) + (tmp[524288] as i64) + (tmp[1048575] as i64);
        }
        let _ = trim_memory();
        total += keep[(round * 4093) & 262143] as i64;
    }
    print(total);
}
""",
}

RSS_TRIM_PROGRAM = """import os;

fn read_vmrss_kib() -> i64 {
    var buf: u8[>..] = [];
    if !read_file("/proc/self/status", buf) { return -1; }
    var i: i64 = 0;
    while i + 6 < buf.len {
        if (i == 0 || buf[i - 1] == 10) &&
           buf[i] == 'V' && buf[i + 1] == 'm' && buf[i + 2] == 'R' &&
           buf[i + 3] == 'S' && buf[i + 4] == 'S' && buf[i + 5] == ':' {
            var p = i + 6;
            while p < buf.len && (buf[p] == ' ' || buf[p] == 9) { p++; }
            var val: i64 = 0;
            while p < buf.len && buf[p] >= '0' && buf[p] <= '9' {
                val = val * 10 + (buf[p] - '0') as i64;
                p++;
            }
            return val;
        }
        i++;
    }
    return -1;
}

fn main() {
    var keep: u8[>..] = [];
    keep.resize(1048576, 77);
    let rss_base = read_vmrss_kib();
    var rss_peak: i64 = 0;
    var touch: i64 = 0;
    {
        var burst: u8[>..] = [];
        burst.resize(67108864, 42);
        var i: i64 = 0;
        while i < burst.len {
            burst[i] = ((i >> 12) & 127) as u8;
            touch += burst[i] as i64;
            i += 4096;
        }
        rss_peak = read_vmrss_kib();
    }
    let trimmed_scope = trim_memory();
    let rss_after_scope = read_vmrss_kib();

    // Also test in-place clear() + trim_memory() on an active region.
    var scratch: u8[>..] = [];
    scratch.resize(67108864, 99);
    var j: i64 = 0;
    while j < scratch.len {
        scratch[j] = ((j >> 12) & 63) as u8;
        j += 4096;
    }
    let rss_peak2 = read_vmrss_kib();
    scratch.clear();
    let trimmed_clear = trim_memory();
    let rss_after_clear = read_vmrss_kib();

    // Regrow scratch after trim and verify fresh zero/write behavior + keep intact.
    scratch.resize(8192, 0);
    var zero_ok: i64 = 1;
    for k in 0..scratch.len { if scratch[k] != 0 { zero_ok = 0; } }
    var keep_sum: i64 = 0;
    for b in keep { keep_sum += b as i64; }
    print("TOUCH=", touch, " TRIM1=", trimmed_scope, " TRIM2=", trimmed_clear,
          " BASE=", rss_base, " PEAK1=", rss_peak, " AFTER1=", rss_after_scope,
          " PEAK2=", rss_peak2, " AFTER2=", rss_after_clear,
          " ZERO=", zero_ok, " KEEP=", keep_sum, "\\n");
}
"""


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class WasmSparseStacksTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.work = Path(td.name)

    def test_cli_validation(self):
        src = ROOT / "examples/sieve.goose"
        out = self.work / "bad.wasm"
        out_auto = self.work / "auto64.wasm"
        out_explicit = self.work / "explicit64.wasm"
        r_auto = compile_wasm(COMPILER, src, out_auto, ["--wasm-sparse-stacks"])
        self.assertEqual(r_auto.returncode, 0, r_auto.stderr)
        r_exp = compile_wasm(COMPILER, src, out_explicit, ["--wasm-memory64", "--wasm-sparse-stacks"])
        self.assertEqual(r_exp.returncode, 0, r_exp.stderr)
        self.assertEqual(out_auto.read_bytes(), out_explicit.read_bytes())

        r_native = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "native", "--wasm-sparse-stacks", "-o", str(self.work / "bad_native")],
            cwd=str(ROOT), capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(r_native.returncode, 0)
        self.assertIn("only supported for Wasm targets", r_native.stderr)

        r2 = compile_wasm(COMPILER, src, out, ["--wasm-memory64", "--wasm-stack-reserve", "16M"])
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("--wasm-stack-reserve requires --wasm-sparse-stacks", r2.stderr)

        r3 = compile_wasm(
            COMPILER, src, out, ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "1024"]
        )
        self.assertNotEqual(r3.returncode, 0)
        self.assertIn("--wasm-stack-reserve", r3.stderr)

    def test_workloads_across_all_three_engines(self):
        engines = ["v8"]
        if RUST_HOST.is_file():
            engines.append("wasmtime")
        if find_wasmtime_python() is not None:
            engines.append("py-wasmtime")

        for name, code in WORKLOAD_SOURCES.items():
            src = self.work / f"{name}.goose"
            src.write_text(code)
            ref_wasm = self.work / f"{name}.ref.wasm"
            sparse_wasm = self.work / f"{name}.sparse.wasm"
            r_ref = compile_wasm(COMPILER, src, ref_wasm, ["--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "4096"])
            self.assertEqual(r_ref.returncode, 0, r_ref.stderr)
            r_sp = compile_wasm(
                COMPILER,
                src,
                sparse_wasm,
                ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "16M"],
            )
            self.assertEqual(r_sp.returncode, 0, r_sp.stderr)

            ref_run = run_on_engine(engines[0], ref_wasm)
            self.assertEqual(ref_run.returncode, 0, ref_run.stderr)
            expected = ref_run.stdout

            for eng in engines:
                with self.subTest(workload=name, engine=eng):
                    res = run_on_engine(eng, sparse_wasm)
                    self.assertEqual(res.returncode, 0, f"{name} on {eng} failed: {res.stderr}")
                    self.assertEqual(res.stdout, expected)

    def test_stack_overflow_and_guard_gap(self):
        src = self.work / "overflow.goose"
        src.write_text(
            "fn main() {\n"
            "    var a: u8[>..] = [];\n"
            "    a.resize(200000, 1);\n"  # > 256K - 64K guard gap (196608 B)
            "    print(a.len);\n"
            "}\n"
        )
        wasm = self.work / "overflow.wasm"
        r = compile_wasm(
            COMPILER,
            src,
            wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "256K"],
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        for eng in [e for e, ok in [("v8", True), ("wasmtime", RUST_HOST.is_file())] if ok]:
            run = run_on_engine(eng, wasm)
            self.assertNotEqual(run.returncode, 0, f"expected overflow trap on {eng}")
            self.assertIn("data stack overflow", run.stderr)

    def test_located_byte_equality(self):
        # Library equality that takes its caller's line has one more parameter.
        src = self.work / "located.goose"
        src.write_text(
            "import std;\n"
            "fn main() {\n"
            "    let v, ok = parse_flt(\"nan\");\n"
            "    let w, also = parse_flt(\"-inf\");\n"
            "    print(ok && also, \" \", v == v, \" \", w < 0.0, \" \", find(\"alpha beta gamma\", \"gamma\"));\n"
            "}\n"
        )
        # The large stride also selects constant region bases and a committed
        # activation stack; V8 cannot reserve it, so only the first one runs.
        for reserve in ("16M", "512M"):
            wasm = self.work / f"located{reserve}.wasm"
            r = compile_wasm(COMPILER, src, wasm, [
                "--wasm-sparse-stacks", "--wasm-stack-reserve", reserve, "--wasm-bundled-host"])
            self.assertEqual(r.returncode, 0, r.stderr)
        run = run_on_engine("v8", self.work / "located16M.wasm")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "true false true 11")

    def test_static_data_past_one_stride(self):
        # The data stacks start after the static data, however large it is.
        src = self.work / "static.goose"
        src.write_text(
            "var big: u8[600000000];\n"
            "var list: i64[>..] = [];\n"
            "fn main() { big[599999999] = 7; for i in 100 { list.push(i); } var s: i64 = 0; for i in list.len { s += list[i]; }\n"
            "    print(s + big[599999999]); }\n"
        )
        wasm = self.work / "static.wasm"
        r = compile_wasm(COMPILER, src, wasm, [
            "--wasm-sparse-stacks", "--wasm-stack-reserve", "256M", "--wasm-bundled-host", "-O2"])
        self.assertEqual(r.returncode, 0, r.stderr)
        for aot in (os.environ.get("WTIME_AOT"), shutil.which("wtime-aot")):
            if aot:
                exe = self.work / "static"
                subprocess.run([aot, wasm, "--backend", "x64", "-o", exe], check=True)
                self.assertEqual(subprocess.run([exe], capture_output=True, text=True, check=True).stdout.strip(), "4957")
                break

    def test_nonlocal_return_with_sparse_regions(self):
        src = self.work / "nonlocal.goose"
        src.write_text(
            "fn inner<F>() {\n"
            "    for i in 0..10 { F(i); }\n"
            "}\n"
            "fn build() -> i64[>..] {\n"
            "    var out: i64[>..] = [];\n"
            "    inner() {\n"
            "        var tmp: i64[>..] = [it, it * 2];\n"
            "        out.push(tmp[0] + tmp[1]);\n"
            "        if it == 5 { return out; }\n"
            "    };\n"
            "    return out;\n"
            "}\n"
            "fn main() {\n"
            "    let xs = build();\n"
            "    var s: i64 = 0;\n"
            "    for x in xs { s += x; }\n"
            "    print(xs.len, \" \", s);\n"
            "}\n"
        )
        wasm = self.work / "nonlocal.wasm"
        r = compile_wasm(
            COMPILER, src, wasm, ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "16M"]
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        for eng in [e for e, ok in [("v8", True), ("wasmtime", RUST_HOST.is_file())] if ok]:
            run = run_on_engine(eng, wasm)
            self.assertEqual(run.returncode, 0, f"{eng}: {run.stderr}")
            self.assertEqual(run.stdout.strip(), "6 45")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc/self/status RSS measurement")
    def test_real_linux_rss_reclamation(self):
        src = self.work / "rss_trim.goose"
        src.write_text(RSS_TRIM_PROGRAM)
        wasm = self.work / "rss_trim.wasm"
        r = compile_wasm(
            COMPILER,
            src,
            wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "128M"],
        )
        self.assertEqual(r.returncode, 0, r.stderr)

        hosts = []
        if RUST_HOST.is_file():
            hosts.append("wasmtime")
        if find_wasmtime_python() is not None:
            hosts.append("py-wasmtime")
        self.assertTrue(hosts, "need at least one native Wasm64 host")

        pat = re.compile(
            r"TOUCH=(\d+) TRIM1=(true|false) TRIM2=(true|false) "
            r"BASE=(\d+) PEAK1=(\d+) AFTER1=(\d+) PEAK2=(\d+) AFTER2=(\d+) ZERO=(\d+) KEEP=(\d+)"
        )
        for eng in hosts:
            with self.subTest(engine=eng):
                res = run_on_engine(eng, wasm)
                self.assertEqual(res.returncode, 0, f"{eng} failed: {res.stderr}")
                m = pat.search(res.stdout)
                self.assertIsNotNone(m, f"unexpected output from {eng}: {res.stdout!r}")
                assert m is not None
                trim1, trim2 = m.group(2), m.group(3)
                base, peak1, after1, peak2, after2 = [int(m.group(k)) for k in range(4, 9)]
                zero_ok, keep_sum = int(m.group(9)), int(m.group(10))
                self.assertEqual(trim1, "true")
                self.assertEqual(trim2, "true")
                self.assertEqual(zero_ok, 1)
                self.assertEqual(keep_sum, 1048576 * 77)
                # 64 MiB burst = 65536 KiB; madvise(MADV_DONTNEED) must drop RSS by at least 50 MiB!
                drop1_mib = (peak1 - after1) / 1024.0
                drop2_mib = (peak2 - after2) / 1024.0
                self.assertGreater(
                    drop1_mib,
                    50.0,
                    f"{eng}: scope trim dropped only {drop1_mib:.1f} MiB (base={base} peak1={peak1} after1={after1})",
                )
                self.assertGreater(
                    drop2_mib,
                    50.0,
                    f"{eng}: clear trim dropped only {drop2_mib:.1f} MiB (peak2={peak2} after2={after2})",
                )

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc/self/smaps_rollup THP verification")
    def test_nohugepage_eliminates_thp_rss_amplification(self):
        probe_src = """import os;
fn parse_kib(buf: const u8[:], prefix: const u8[:]) -> i64 {
    var i: i64 = 0;
    while i + prefix.len < buf.len {
        if i == 0 || buf[i - 1] == 10 {
            var ok = true;
            for k in 0..prefix.len {
                if buf[i + k] != prefix[k] { ok = false; break; }
            }
            if ok {
                var p = i + prefix.len;
                while p < buf.len && (buf[p] == ' ' || buf[p] == 9) { p++; }
                var val: i64 = 0;
                while p < buf.len && buf[p] >= '0' && buf[p] <= '9' {
                    val = val * 10 + (buf[p] - '0') as i64;
                    p++;
                }
                return val;
            }
        }
        i++;
    }
    return -1;
}
fn main() {
    var big: i64[>..] = [];
    var s0: i64[>..] = []; var s1: i64[>..] = []; var s2: i64[>..] = []; var s3: i64[>..] = [];
    var s4: i64[>..] = []; var s5: i64[>..] = []; var s6: i64[>..] = []; var s7: i64[>..] = [];
    var s8: i64[>..] = []; var s9: i64[>..] = []; var s10: i64[>..] = []; var s11: i64[>..] = [];
    var s12: i64[>..] = []; var s13: i64[>..] = []; var s14: i64[>..] = [];
    for k in 0..16 {
        s0.push(k + 1); s1.push(k + 2); s2.push(k + 3); s3.push(k + 4);
        s4.push(k + 5); s5.push(k + 6); s6.push(k + 7); s7.push(k + 8);
        s8.push(k + 9); s9.push(k + 10); s10.push(k + 11); s11.push(k + 12);
        s12.push(k + 13); s13.push(k + 14); s14.push(k + 15);
    }
    for i in 0..1310720 { big.push((i * 17) ^ (i >> 3)); }
    var smaps: u8[>..] = [];
    let ok = read_file("/proc/self/smaps_rollup", smaps);
    let rss = parse_kib(smaps[..], "Rss:");
    let anon_hp = parse_kib(smaps[..], "AnonHugePages:");
    print("OK=", ok, " RSS=", rss, " ANON_HP=", anon_hp, " SUM=", big[0] + s14[15], "\\n");
}
"""
        src = self.work / "thp_skew.goose"
        src.write_text(probe_src)
        fix_wasm = self.work / "thp_skew.fixed.wasm"
        sp_wasm = self.work / "thp_skew.sparse.wasm"
        r_fix = compile_wasm(COMPILER, src, fix_wasm, ["--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "4096"])
        self.assertEqual(r_fix.returncode, 0, r_fix.stderr)
        r_sp = compile_wasm(
            COMPILER,
            src,
            sp_wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "16M"],
        )
        self.assertEqual(r_sp.returncode, 0, r_sp.stderr)

        hosts = []
        if RUST_HOST.is_file():
            hosts.append("wasmtime")
        if find_wasmtime_python() is not None:
            hosts.append("py-wasmtime")
        self.assertTrue(hosts)

        pat = re.compile(r"OK=true RSS=(\d+) ANON_HP=(\d+) SUM=30")
        for eng in hosts:
            with self.subTest(engine=eng):
                res_fix = run_on_engine(eng, fix_wasm)
                res_sp = run_on_engine(eng, sp_wasm)
                self.assertEqual(res_fix.returncode, 0, res_fix.stderr)
                self.assertEqual(res_sp.returncode, 0, res_sp.stderr)
                mf = pat.search(res_fix.stdout)
                ms = pat.search(res_sp.stdout)
                self.assertIsNotNone(mf, res_fix.stdout)
                self.assertIsNotNone(ms, res_sp.stdout)
                assert mf is not None and ms is not None
                fix_rss, sp_rss, sp_hp = int(mf.group(1)), int(ms.group(1)), int(ms.group(2))
                self.assertEqual(
                    sp_hp,
                    0,
                    f"{eng}: MADV_NOHUGEPAGE should keep AnonHugePages=0, got {sp_hp} KiB",
                )
                self.assertLessEqual(
                    sp_rss,
                    fix_rss + 2048,
                    f"{eng}: sparse RSS ({sp_rss} KiB) must not exceed fixed RSS ({fix_rss} KiB) + 2 MiB",
                )

    def test_chunked_high_water_regrowth_and_region_stats(self):
        src = self.work / "chunked_regrow.goose"
        src.write_text(
            "import os;\n"
            "fn main() {\n"
            "    var a: i64[>..] = [];\n"
            "    var b: u8[>..] = [];\n"
            "    // Zero-byte append on an untouched high-VA region must still grow memory safely.\n"
            "    b.append(\"\");\n"
            "    b.append(\"ok\");\n"
            "    // Cross 64 KiB first chunk and multiple 256 KiB chunks via push().\n"
            "    for i in 0..40000 { a.push(i * 3 + 7); }\n"
            "    let sum1 = a[0] + a[8192] + a[32768] + a[39999];\n"
            "    a.clear();\n"
            "    let t1 = trim_memory();\n"
            "    // Regrow across 64 KiB and 256 KiB boundaries after trim_memory() lowered high_water.\n"
            "    for i in 0..45000 { a.push(i * 5 + 1); }\n"
            "    let sum2 = a[0] + a[8192] + a[32768] + a[44999];\n"
            "    a.clear();\n"
            "    let t2 = trim_memory();\n"
            "    // Small regrowth after second trim verifies high_water tracks touched tail accurately.\n"
            "    for i in 0..100 { a.push(i + 10); }\n"
            "    print(b, \" \", sum1, \" \", sum2, \" \", a[99], \" \", t1, \" \", t2, \"\\n\");\n"
            "}\n"
        )
        wasm = self.work / "chunked_regrow.wasm"
        r = compile_wasm(
            COMPILER,
            src,
            wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "16M"],
        )
        self.assertEqual(r.returncode, 0, r.stderr)

        expected_sum1 = 7 + (8192 * 3 + 7) + (32768 * 3 + 7) + (39999 * 3 + 7)
        expected_sum2 = 1 + (8192 * 5 + 1) + (32768 * 5 + 1) + (44999 * 5 + 1)
        engines = ["v8"]
        if RUST_HOST.is_file():
            engines.append("wasmtime")
        if find_wasmtime_python() is not None:
            engines.append("py-wasmtime")

        for eng in engines:
            with self.subTest(engine=eng):
                res = run_on_engine(eng, wasm)
                self.assertEqual(res.returncode, 0, f"{eng}: {res.stderr}")
                trim_str = "false" if eng == "v8" else "true"
                self.assertEqual(
                    res.stdout.strip(),
                    f"ok {expected_sum1} {expected_sum2} 109 {trim_str} {trim_str}",
                )

        # Also check exact high-water reporting with --wasm-region-stats + GOOSE_REGION_STATS=1
        stats_wasm = self.work / "chunked_stats.wasm"
        rs = compile_wasm(
            COMPILER,
            src,
            stats_wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "16M", "--wasm-region-stats"],
        )
        self.assertEqual(rs.returncode, 0, rs.stderr)
        env = dict(os.environ, GOOSE_REGION_STATS="1")
        stats_lines = []
        for cmd in [
            ["node", str(NODE_RUNNER), str(stats_wasm)],
            *([[str(RUST_HOST), str(stats_wasm), "--no-cache"]] if RUST_HOST.is_file() else []),
            *([[str(find_wasmtime_python()), str(PY_WASMTIME), str(stats_wasm)]] if find_wasmtime_python() else []),
        ]:
            proc = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("regions:", proc.stderr)
            stats_lines.append(proc.stderr.strip())
        # Native hosts (where trim_memory runs) should agree identically with each other on stats.
        if len(stats_lines) >= 3:
            self.assertEqual(stats_lines[1], stats_lines[2])

    @unittest.skipUnless(RUST_HOST.is_file(), "requires built goose-wasmtime host")
    def test_selfhost_compiler_sparse_smoke(self):
        selfhost_wasm = self.work / "goose64_sparse.wasm"
        rc = compile_wasm(
            COMPILER,
            ROOT / "selfhost/main.goose",
            selfhost_wasm,
            ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "256M"],
            opt="-O2",
        )
        self.assertEqual(rc.returncode, 0, f"selfhost compile failed: {rc.stderr}")

        squares = ROOT / "examples/squares.goose"
        native_out = self.work / "squares.native.wasm"
        sparse_out = self.work / "squares.sparse.wasm"

        rn = compile_wasm(COMPILER, squares, native_out, [], opt="-O2")
        self.assertEqual(rn.returncode, 0, rn.stderr)

        rs = run_on_engine(
            "wasmtime",
            selfhost_wasm,
            [str(squares), "--stdlib", str(STDLIB), "-O2", "-o", str(sparse_out)],
        )
        self.assertEqual(rs.returncode, 0, f"sparse selfhost run failed: {rs.stderr}")
        self.assertTrue(sparse_out.is_file())
        self.assertEqual(
            native_out.read_bytes(),
            sparse_out.read_bytes(),
            "sparse Wasm64 selfhost compiler output must be bit-identical to native goosew",
        )


if __name__ == "__main__":
    unittest.main()
