#!/usr/bin/env python3
"""Tests for opt-in Software MMU paged virtual data stacks (--wasm-paged-stacks)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE_STDLIB = ROOT / "stdlib"
RUN_WASM = ROOT / "scripts/run_wasm.mjs"
RUN_WASMTIME = ROOT / "scripts/run_wasmtime.py"


def find_compiler() -> Path:
    env = os.environ.get("GOOSE_COMPILER")
    if env:
        return Path(env)
    for cand in (ROOT / "build/dev/bin/goosew", ROOT / "build/bin/goosew"):
        if cand.is_file():
            return cand
    return ROOT / "build/dev/bin/goosew"


def find_wasmtime_runner() -> list[str] | None:
    env_host = os.environ.get("GOOSE_WASMTIME_HOST")
    if env_host and Path(env_host).is_file():
        return [env_host, "--no-cache"]
    rust_host = ROOT / "host/rust/target/release/goose-wasmtime"
    if rust_host.is_file():
        return [str(rust_host), "--no-cache"]
    for py in (Path(sys.executable), ROOT / ".venv/bin/python"):
        if py.is_file():
            probe = subprocess.run(
                [str(py), "-c", "import wasmtime"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
            if probe.returncode == 0:
                return [str(py), str(RUN_WASMTIME)]
    return None


COMPILER = find_compiler()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure_v8_grown_bytes(node: str, wasm_path: Path, cwd: Path) -> int:
    js = r"""
import fs from 'node:fs';
const mod = new WebAssembly.Module(fs.readFileSync(process.argv[1]));
const imports = {
  goose: {
    write() {}, print_i64() {}, print_u64() {}, print_f64() {}, print_f32() {},
    format_f64() { return 0; }, format_f32() { return 0; },
    print_bool() {}, newline() {},
    abort(p, n, line) { throw new Error('abort line ' + line); },
    exit(code) { if (code !== 0) throw new Error('exit ' + code); },
    trim_region() { return 1; },
  },
  env: { gs_trim_memory() { return 0; } },
};
for (const imp of WebAssembly.Module.imports(mod)) {
  imports[imp.module] ||= {};
  if (!(imp.name in imports[imp.module])) imports[imp.module][imp.name] = () => 0;
}
const inst = new WebAssembly.Instance(mod, imports);
inst.exports._start();
let grown = 0;
for (const v of Object.values(inst.exports)) {
  if (v instanceof WebAssembly.Memory) grown += v.buffer.byteLength;
}
console.log(JSON.stringify({ grown }));
"""
    p = subprocess.run(
        [node, "--input-type=module", "-e", js, str(wasm_path)],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return int(json.loads(p.stdout.strip().splitlines()[-1])["grown"])


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class WasmPagedStacksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="goose-paged-stacks-")
        self.work = Path(self.tmp.name)
        self.node = shutil.which("node")
        self.wasmtime = find_wasmtime_runner()
        self.assertTrue(self.node or self.wasmtime, "need node or wasmtime runner")

    def tearDown(self):
        self.tmp.cleanup()

    def compile_wasm(
        self,
        source: Path,
        out_name: str,
        *,
        paged: bool = True,
        wide: bool = False,
        max_pages: int = 256,
        opt: int = 2,
        compiler: Path | None = None,
        expect_ok: bool = True,
    ) -> tuple[Path, subprocess.CompletedProcess]:
        out = self.work / out_name
        cmd = [
            str(compiler or COMPILER),
            str(source),
            "--stdlib",
            str(SOURCE_STDLIB),
            f"-O{opt}",
            "--wasm-max-pages",
            str(max_pages),
            "-o",
            str(out),
        ]
        if max_pages < 16:
            cmd.extend(["--wasm-initial-pages", "1"])
        if wide:
            cmd.append("--wasm-memory64")
        if paged:
            cmd.append("--wasm-paged-stacks")
        proc = subprocess.run(
            cmd,
            cwd=str(self.work),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if expect_ok:
            self.assertEqual(proc.returncode, 0, f"compile failed: {proc.stderr}")
            self.assertTrue(out.is_file())
        return out, proc

    def run_on_engines(self, wasm_path: Path) -> list[tuple[str, subprocess.CompletedProcess]]:
        results = []
        if self.node:
            r = subprocess.run(
                [self.node, str(RUN_WASM), str(wasm_path)],
                cwd=str(self.work),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
            )
            results.append(("v8", r))
        if self.wasmtime:
            r = subprocess.run(
                self.wasmtime + [str(wasm_path)],
                cwd=str(self.work),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
            )
            results.append(("wasmtime", r))
        return results

    def write_src(self, name: str, code: str) -> Path:
        p = self.work / name
        p.write_text(code)
        return p

    def test_default_off_sha256_identity(self):
        baseline_env = os.environ.get("GOOSE_BASELINE_COMPILER")
        baseline = Path(baseline_env) if baseline_env else None
        for ex_rel in ("examples/sorting.goose", "examples/sieve.goose"):
            src = ROOT / ex_rel
            for wide in (False, True):
                tag = "w64" if wide else "w32"
                out1, _ = self.compile_wasm(src, f"{src.stem}_{tag}_1.wasm", paged=False, wide=wide)
                out2, _ = self.compile_wasm(src, f"{src.stem}_{tag}_2.wasm", paged=False, wide=wide)
                self.assertEqual(sha256_file(out1), sha256_file(out2))
                if baseline and baseline.is_file():
                    base_out, _ = self.compile_wasm(
                        src, f"{src.stem}_{tag}_base.wasm", paged=False, wide=wide, compiler=baseline
                    )
                    self.assertEqual(
                        sha256_file(out1),
                        sha256_file(base_out),
                        f"default-off output diverged from baseline on {ex_rel} ({tag})",
                    )
                paged_out, _ = self.compile_wasm(src, f"{src.stem}_{tag}_paged.wasm", paged=True, wide=wide)
                self.assertNotEqual(sha256_file(out1), sha256_file(paged_out))

    def test_live_aliases(self):
        src = self.write_src(
            "live_aliases.goose",
            """
import std;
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
        )
        ref_wasm, _ = self.compile_wasm(src, "live_aliases_ref.wasm", paged=False, wide=True, max_pages=16384)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"live_aliases_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")

    def test_asymmetric_skew(self):
        src = self.write_src(
            "asymmetric_skew.goose",
            """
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
    var sum: i64 = big[0] + big[big.len / 2] + big[big.len - 1];
    sum += s0[15] + s1[15] + s2[15] + s3[15] + s4[15] + s5[15] + s6[15] + s7[15];
    sum += s8[15] + s9[15] + s10[15] + s11[15] + s12[15] + s13[15] + s14[15];
    print(sum);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "skew_ref.wasm", paged=False, wide=True, max_pages=16384)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        # Default fixed regions at 256 pages (16 MiB) must trap under asymmetric skew.
        base_budget, _ = self.compile_wasm(src, "skew_base_256.wasm", paged=False, wide=False, max_pages=256)
        self.assertNotEqual(self.run_on_engines(base_budget)[0][1].returncode, 0)
        # Paged stacks succeed cleanly on both Wasm32 and Wasm64.
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"skew_paged_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")

    def test_lockstep_growth(self):
        src = self.write_src(
            "lockstep_growth.goose",
            """
fn main() {
    var a: i64[>..] = []; var b: i64[>..] = []; var c: i64[>..] = []; var d: i64[>..] = [];
    for i in 0..262144 {
        a.push(i * 3 + 1); b.push(i * 5 + 2); c.push(i * 7 + 3); d.push(i * 11 + 4);
    }
    var acc: i64 = 0;
    for i in 0..262144 { acc = (acc * 31 + a[i] ^ b[i] ^ c[i] ^ d[i]) & 2147483647; }
    print(acc);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "lockstep_ref.wasm", paged=False, wide=True, max_pages=4096)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"lockstep_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")

    def test_scope_churn_and_trim_memory(self):
        src = self.write_src(
            "scope_churn.goose",
            """
import os;
fn main() {
    var keep: u8[>..] = [];
    keep.resize(262144, 41);
    var total: i64 = 0;
    var trimmed: i64 = 0;
    for round in 0..40 {
        {
            var tmp: u8[>..] = [];
            tmp.resize(1048576, ((round * 13 + 7) & 127) as u8);
            total += (tmp[0] as i64) + (tmp[524288] as i64) + (tmp[1048575] as i64);
        }
        if trim_memory() { trimmed++; }
        total += keep[(round * 4093) & 262143] as i64;
    }
    print(total, " ", trimmed);
}
""",
        )
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"churn_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                parts = r.stdout.strip().split()
                self.assertEqual(len(parts), 2, f"unexpected stdout: {r.stdout!r}")
                self.assertEqual(parts[1], "40", f"trim_memory() should return true on every round ({eng} wide={wide})")
            if self.node:
                grown = measure_v8_grown_bytes(self.node, wasm, self.work)
                self.assertLessEqual(
                    grown,
                    4 * 1024 * 1024,
                    f"expected page recycling to keep grown memory <= 4 MiB, got {grown / (1024*1024):.2f} MiB",
                )

    def test_cross_page_struct_straddle_and_overlap_copy(self):
        src = self.write_src(
            "straddle.goose",
            """
import std;
struct Odd {
    a: u8,
    b: i16,
    c: u32,
    d: i64,
    e: f32,
}
struct WideSlice {
    prefix: u8[3],
    x: f64,
    view: const u8[:],
}
fn main() {
    var xs: Odd[>..] = [];
    for i in 0..10000 {
        xs.push(Odd {
            a: ((i * 7 + 3) & 255) as u8,
            b: (((i * 19) & 16383) - 8192) as i16,
            c: ((i * 2654435761) & 4294967295) as u32,
            d: (i as i64) * 1000000007 - 5000000000000,
            e: (i as f32) * 0.25,
        });
    }
    // Mutate across page boundaries in-place.
    for i in 0..10000 {
        xs[i].b += 1;
        xs[i].d ^= 0x55aa55aa;
    }
    var sum: i64 = 0;
    for i in 0..10000 {
        sum = (sum + (xs[i].a as i64) + (xs[i].b as i64) + (xs[i].c as i64) + (xs[i].d & 65535) + (xs[i].e as i64)) & 2147483647;
    }
    // Test v128 slice / f64 straddling across 64 KiB boundary.
    var tag_bytes: u8[>..] = [];
    tag_bytes.resize(70000, 65);
    tag_bytes[65535] = 90;
    tag_bytes[65536] = 91;
    var ws: WideSlice[>..] = [];
    for i in 0..5000 {
        ws.push(WideSlice { prefix: [1, 2, 3], x: (i as f64) * 1.5, view: tag_bytes[65534..65538] });
    }
    var wsum: i64 = 0;
    for i in 0..5000 {
        wsum = (wsum + (ws[i].x as i64) + (ws[i].view[1] as i64) + (ws[i].view[2] as i64)) & 2147483647;
    }
    // Test forward and backward overlapping copy_from across page boundaries.
    var buf: u8[>..] = [];
    for i in 0..140000 { buf.push(((i * 11 + 5) & 255) as u8); }
    copy_from(buf[65500..131200], buf[65520..131220]);
    copy_from(buf[65525..131225], buf[65505..131205]);
    var bsum: i64 = 0;
    for i in 0..140000 { bsum = (bsum * 3 + (buf[i] as i64)) & 2147483647; }
    print(sum, " ", wsum, " ", bsum);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "straddle_ref.wasm", paged=False, wide=True, max_pages=4096)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"straddle_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")

    def test_memory_exhaustion_trap_and_wasm32_cap(self):
        src = self.write_src(
            "oom.goose",
            """
fn main() {
    var xs: u8[>..] = [];
    xs.resize(4 * 1024 * 1024, 1);
    print(xs.len);
}
""",
        )
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"oom_{wide}.wasm", paged=True, wide=wide, max_pages=32)
            for eng, r in self.run_on_engines(wasm):
                self.assertNotEqual(r.returncode, 0, f"expected exhaustion trap on {eng} wide={wide}")
                self.assertIn("data region exhausted", r.stderr, f"unexpected stderr on {eng} wide={wide}: {r.stderr}")
        # Wasm32 paged stacks must reject --wasm-max-pages > 32768 (2 GiB physical limit).
        _, proc = self.compile_wasm(src, "w32_overcap.wasm", paged=True, wide=False, max_pages=40000, expect_ok=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("32768", proc.stderr)

    def test_host_io_across_virtual_pages(self):
        src = self.write_src(
            "host_io.goose",
            """
import os;
fn main() {
    var payload: u8[>..] = [];
    for i in 0..80000 {
        payload.push((65 + (i % 26)) as u8);
    }
    let ok_w = write_file("paged_io_test.bin", payload[..]);
    var data: u8[>..] = [];
    let ok_r = read_file("paged_io_test.bin", data);
    var matches = ok_w && ok_r && data.len == payload.len;
    if matches {
        for i in 0..payload.len {
            if data[i] != payload[i] { matches = false; break; }
        }
    }
    let _ = delete_file("paged_io_test.bin");
    write_stdout(data[65520..65552]);
    print(" ", matches, " ", data.len, " ", data[65535] as i64, " ", data[65536] as i64);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "host_io_ref.wasm", paged=False, wide=True, max_pages=4096)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"host_io_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")

    def test_4k_subpaging_under_two_wasm_pages(self):
        # 128 KiB total linear memory (--wasm-max-pages 2): 8 simultaneous live
        # growable arrays plus repeated inner-scope temporaries would trap under
        # 64 KiB pages, but succeed cleanly with 4 KiB sub-paging.
        src = self.write_src(
            "subpage_2p.goose",
            """
import os;
fn make(v: i64) -> i64[] { [v, v + 1, v + 2, v + 3] }
fn main() {
    var a0: i64[>..] = []; var a1: i64[>..] = []; var a2: i64[>..] = []; var a3: i64[>..] = [];
    var a4: i64[>..] = []; var a5: i64[>..] = []; var a6: i64[>..] = []; var a7: i64[>..] = [];
    for i in 0..64 {
        a0.push(i + 1); a1.push(i + 2); a2.push(i + 3); a3.push(i + 4);
        a4.push(i + 5); a5.push(i + 6); a6.push(i + 7); a7.push(i + 8);
    }
    var tmp_sum: i64 = 0;
    for round in 0..500 {
        for x in make(round) { tmp_sum += x; }
    }
    let trimmed = trim_memory();
    var live_sum: i64 = 0;
    for i in 0..64 {
        live_sum += a0[i] + a1[i] + a2[i] + a3[i] + a4[i] + a5[i] + a6[i] + a7[i];
    }
    print(live_sum, " ", tmp_sum, " ", trimmed);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "subpage_2p_ref.wasm", paged=False, wide=True, max_pages=256)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            for opt in (0, 2):
                wasm, _ = self.compile_wasm(
                    src, f"subpage_2p_{wide}_O{opt}.wasm", paged=True, wide=wide, max_pages=2, opt=opt
                )
                for eng, r in self.run_on_engines(wasm):
                    self.assertEqual(r.returncode, 0, f"{eng} wide={wide} -O{opt}: {r.stderr}")
                    self.assertEqual(r.stdout, expected, f"{eng} wide={wide} -O{opt}")
                if self.node:
                    grown = measure_v8_grown_bytes(self.node, wasm, self.work)
                    self.assertLessEqual(grown, 2 * 65536, f"exceeded 128 KiB cap: {grown}")

    def test_tlb_invalidation_across_scope_reuse_and_radix_shrink(self):
        # Exercise inline 2-slot Read/Write TLB invalidation across scope exit,
        # physical 4 KiB page reuse by distinct virtual stacks, trim_memory(),
        # and 2-level radix upgrade/demotion across the 4 MiB (1024-page) threshold.
        src = self.write_src(
            "tlb_inval.goose",
            """
import os;
fn main() {
    var acc: i64 = 0;
    for round in 0..64 {
        {
            var x: i64[>..] = [];
            var y: i64[>..] = [];
            for i in 0..1024 {
                x.push(round * 10000 + i);
                y.push(round * 20000 - i);
            }
            for i in 0..1024 {
                x[i] += y[1023 - i];
                y[i] ^= x[i];
            }
            acc = (acc * 31 + x[0] + x[511] + x[1023] + y[0] + y[1023]) & 2147483647;
        }
        // Scope exited -> pages recycled onto free list and TLB invalidated.
        {
            var z: i64[>..] = [];
            for i in 0..1024 {
                z.push(round * 7 + i * 3 + 1);
            }
            // Verify newly allocated pages do not observe stale TLB translations.
            for i in 0..1024 {
                let want = round * 7 + i * 3 + 1;
                if z[i] != want { abort("stale TLB entry detected"); }
            }
            acc = (acc * 17 + z[512]) & 2147483647;
        }
    }
    // Cross the 4 MiB (1024 x 4 KiB pages) 2-level radix boundary, then free & reuse.
    for pass in 0..3 {
        {
            var big: i64[>..] = [];
            big.resize(600000, pass + 11);
            for i in 0..600000 {
                if (i & 511) == 0 { big[i] = pass * 1000000 + i; }
            }
            acc = (acc + big[0] + big[524288] + big[599999]) & 2147483647;
        }
        let _ = trim_memory();
    }
    print(acc);
}
""",
        )
        ref_wasm, _ = self.compile_wasm(src, "tlb_inval_ref.wasm", paged=False, wide=True, max_pages=4096)
        expected = self.run_on_engines(ref_wasm)[0][1].stdout
        for wide in (False, True):
            wasm, _ = self.compile_wasm(src, f"tlb_inval_{wide}.wasm", paged=True, wide=wide, max_pages=256)
            for eng, r in self.run_on_engines(wasm):
                self.assertEqual(r.returncode, 0, f"{eng} wide={wide}: {r.stderr}")
                self.assertEqual(r.stdout, expected, f"{eng} wide={wide}")
            if self.node:
                grown = measure_v8_grown_bytes(self.node, wasm, self.work)
                self.assertLessEqual(
                    grown,
                    8 * 1024 * 1024,
                    f"expected 2-level radix pages to recycle cleanly (<= 8 MiB), got {grown / (1024*1024):.2f} MiB",
                )


if __name__ == "__main__":
    unittest.main()
