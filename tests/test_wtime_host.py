#!/usr/bin/env python3
"""Tests for --library --reachable-program direct Wasm emission and the goose-wtime Rust host."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew"))
STDLIB = ROOT / "stdlib"
WTIME_HOST = ROOT / "host/wtime/target/release/goose-wtime"
WTIME_AOT_HOST = ROOT / "host/wtime-aot/target/release/goose-wtime-aot"
RUST_HOST = ROOT / "host/rust/target/release/goose-wasmtime"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class LibraryReachableWasmTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def test_library_reachable_program_skips_unreachable_and_exports_entry(self):
        src = self.work / "lib_entry.goose"
        src.write_text(
            "fn unreachable_helper() -> i64 {\n"
            "    return 999;\n"
            "}\n"
            "\n"
            "fn compute(n: i64) -> i64 {\n"
            "    var s: i64 = 0;\n"
            "    for i in 1..(n + 1) { s += i * i; }\n"
            "    return s;\n"
            "}\n"
            "\n"
            'export "entry_main" fn entry_main() -> i32 {\n'
            "    print(compute(5));\n"
            "    return 0;\n"
            "}\n"
        )
        out32 = self.work / "lib32.wasm"
        out64 = self.work / "lib64.wasm"
        for out, extra in [(out32, []), (out64, ["--wasm-memory64"])]:
            res = subprocess.run(
                [
                    str(COMPILER), str(src),
                    "--stdlib", str(STDLIB),
                    "--target", "wasm-direct",
                    "--library", "--reachable-program",
                    "-O2", "-o", str(out), *extra,
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(out.is_file() and out.stat().st_size > 0)

        if WTIME_HOST.is_file():
            for out in (out32, out64):
                timing = self.work / f"{out.stem}.timing.json"
                run = subprocess.run(
                    [
                        str(WTIME_HOST), str(out),
                        "--entry", "entry_main",
                        "--timing-json", str(timing),
                    ],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout.strip(), "55")
                meta = json.loads(timing.read_text())
                self.assertEqual(meta["engine"], "wtime")
                self.assertGreater(meta["compile_ns"], 0)
                self.assertGreater(meta["run_ns"], 0)


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
@unittest.skipUnless(WTIME_HOST.is_file(), "build host/wtime first")
class WtimeHostExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def _compile(self, code: str, *, memory64: bool = False, library: bool = False) -> Path:
        src = self.work / ("mod64.goose" if memory64 else "mod32.goose")
        out = self.work / ("mod64.wasm" if memory64 else "mod32.wasm")
        src.write_text(code)
        cmd = [
            str(COMPILER), str(src),
            "--stdlib", str(STDLIB),
            "--target", "wasm-direct",
            "-O2", "-o", str(out),
        ]
        if memory64:
            cmd.append("--wasm-memory64")
        if library:
            cmd.extend(["--library", "--reachable-program"])
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return out

    def test_wasm32_and_wasm64_all_execution_policies(self):
        code = (
            "fn main() {\n"
            "    var xs: i64[>..] = [];\n"
            "    for i in 1..9 { xs.push(i * i); }\n"
            "    var sum: i64 = 0;\n"
            "    for x in xs { sum += x; }\n"
            "    print(sum);\n"
            "}\n"
        )
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64)
            for policy in ("decoded", "compact", "register"):
                run = subprocess.run(
                    [str(WTIME_HOST), str(wasm), "--execution", policy],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, f"memory64={memory64} policy={policy}: {run.stderr}")
                self.assertEqual(run.stdout.strip(), "204")

    def test_squid_extern_args_and_fs_roundtrip(self):
        payload_file = self.work / "probe.txt"
        link_file = self.work / "probe-link.txt"
        code = (
            'extern fn argument_count() -> i64 = "squid_argument_count";\n'
            'extern fn argument_size(index: i64) -> i64 = "squid_argument_size";\n'
            'extern fn argument_copy(index: i64, out: u8&, capacity: u64) -> i64 = "squid_argument_copy";\n'
            'extern fn copy_u8(dst: u8&, src: const u8&, count: u64) = "squid_copy_u8";\n'
            'extern fn copy_flat(dst: const u8&, src: const u8&, count: u64) = "squid_copy_flat";\n'
            'extern fn copy_u32(dst: u32&, src: const u8&, count: u64) = "squid_copy_u32";\n'
            'extern fn open_write(path: const u8&, exclusive: bool) -> i32 = "squid_open_write";\n'
            'extern fn write_fd(fd: i32, first: const u8&, count: u64) -> i64 = "squid_write";\n'
            'extern fn close_fd(fd: i32) -> i32 = "squid_close";\n'
            'extern fn open_regular_sized(path: const u8&, maximum: u64, size_out: i64&) -> i32 = "squid_open_regular_sized";\n'
            'extern fn open_regular_nofollow_sized(path: const u8&, maximum: u64, size_out: i64&) -> i32 = "squid_open_regular_nofollow_sized";\n'
            'extern fn lstat_kind(path: const u8&) -> i32 = "squid_lstat_kind";\n'
            'extern fn read_fd(fd: i32, out: u8&, count: u64) -> i64 = "squid_read";\n'
            '\n'
            'export "probe_main" fn probe_main() -> i32 {\n'
            '    let argc = argument_count();\n'
            '    if argc < 3 { return 2; }\n'
            '    let n = argument_size(1);\n'
            '    var path: u8[>..] = [];\n'
            '    path.resize(n + 1, 0);\n'
            '    let copied = argument_copy(1, path[0], n as u64);\n'
            '    if copied != n { return 3; }\n'
            '    let ln = argument_size(2);\n'
            '    var lpath: u8[>..] = [];\n'
            '    lpath.resize(ln + 1, 0);\n'
            '    if argument_copy(2, lpath[0], ln as u64) != ln { return 3; }\n'
            '    let wfd = open_write(path[0], false);\n'
            '    if wfd < 0 { return 4; }\n'
            '    let msg: u8[>..] = "hello-wtime";\n'
            '    var dup: u8[>..] = [];\n'
            '    dup.resize(msg.len, 0);\n'
            '    copy_u8(dup[0], msg[0], msg.len as u64);\n'
            '    var dup2: u8[>..] = [];\n'
            '    dup2.resize(msg.len, 0);\n'
            '    copy_flat(dup2[0], dup[0], msg.len as u64);\n'
            '    var raw_u32: u8[4] = [0x78, 0x56, 0x34, 0x12];\n'
            '    var out_u32: u32[1] = [0];\n'
            '    copy_u32(out_u32[0], raw_u32[0], 1);\n'
            '    if out_u32[0] != 0x12345678 { return 9; }\n'
            '    if write_fd(wfd, dup2[0], dup2.len as u64) != dup2.len { return 5; }\n'
            '    if close_fd(wfd) != 0 { return 6; }\n'
            '    if lstat_kind(path[0]) != 1 { return 10; }\n'
            '    if lstat_kind(lpath[0]) != 3 { return 11; }\n'
            '    var sz: i64 = -1;\n'
            '    if open_regular_nofollow_sized(lpath[0], 1024, sz) >= 0 { return 12; }\n'
            '    let rfd = open_regular_sized(path[0], 1024, sz);\n'
            '    if rfd < 0 || sz != msg.len { return 7; }\n'
            '    var buf: u8[>..] = [];\n'
            '    buf.resize(msg.len, 0);\n'
            '    let got = read_fd(rfd, buf[0], msg.len as u64);\n'
            '    let _ = close_fd(rfd);\n'
            '    if got != msg.len { return 8; }\n'
            '    print(buf);\n'
            '    return 0;\n'
            '}\n'
        )
        link_file.symlink_to(payload_file)
        wasm = self._compile(code, memory64=True, library=True)
        run = subprocess.run(
            [str(WTIME_HOST), str(wasm), "--entry", "probe_main", "--", str(payload_file), str(link_file)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "hello-wtime")
        self.assertEqual(payload_file.read_text(), "hello-wtime")

        if RUST_HOST.is_file():
            payload_wt = self.work / "probe-wasmtime.txt"
            link_wt = self.work / "probe-wasmtime-link.txt"
            link_wt.symlink_to(payload_wt)
            cache = self.work / "probe.cwasm"
            for attempt in range(2):
                run_wt = subprocess.run(
                    [str(RUST_HOST), str(wasm), "--entry", "probe_main", "--cache", str(cache), "--", str(payload_wt), str(link_wt)],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run_wt.returncode, 0, f"attempt={attempt}: {run_wt.stderr}")
                self.assertEqual(run_wt.stdout.strip(), "hello-wtime")
                self.assertEqual(payload_wt.read_text(), "hello-wtime")
            self.assertTrue(cache.is_file())

    def test_wasm32_and_wasm64_args_floats_and_os_externs(self):
        code = (
            "import os;\n"
            "import std;\n"
            'extern fn raw_find_pair(s: const u8[:], a: const ByteSet&, d: i64, b: const ByteSet&) -> i64 = "gs_find_pair";\n'
            "fn main() {\n"
            "    let a = args();\n"
            "    var line: u8[>..] = [];\n"
            "    let got_line = read_line(line);\n"
            "    var rest: u8[>..] = [];\n"
            "    read_stdin(rest);\n"
            "    var rdir: u8[>..] = [];\n"
            "    let has_rdir = resource_dir(rdir);\n"
            "    let base = a[1];\n"
            "    var sub: u8[>..] = [];\n"
            '    sub.append(base); sub.append("/d");\n'
            "    let mk = make_dir(sub[..]);\n"
            "    var fa: u8[>..] = []; fa.append(sub[..]); fa.append(\"/b.txt\");\n"
            "    var fb: u8[>..] = []; fb.append(sub[..]); fb.append(\"/a.txt\");\n"
            '    let wa = write_file_atomic(fa[..], "ok");\n'
            "    let rn = rename_file(fa[..], fb[..]);\n"
            "    var listing: u8[>..] = [];\n"
            "    let ld = list_dir(sub[..], listing);\n"
            "    let df = delete_file(fb[..]);\n"
            "    let dd = delete_dir(sub[..]);\n"
            '    let set_a = byte_set("a");\n'
            '    let fp_neg = raw_find_pair("abca", set_a, -1, set_a);\n'
            '    let fp_ok = find_pair("abca", set_a, 3, set_a);\n'
            "    let fz: f64 = 0.0; let fnz: f64 = -0.0; let f1: f64 = 1.0;\n"
            "    let f32_p1: f32 = 0.1; let f32_nz: f32 = -0.0;\n"
            '    print(a.len, "|", got_line, "|", line, "|", rest, "|", has_rdir && rdir.len > 0, "|",\n'
            '          mk, wa, rn, ld, df, dd, "|", listing, "|", fp_neg, ",", fp_ok, "|",\n'
            '          fz, " ", fnz, " ", f1, " ", f32_p1, " ", f32_nz);\n'
            "}\n"
        )
        expected = "2|true|hello|world|true|truetruetruetruetruetrue|a.txt\n|-1,0|0.0 -0.0 1.0 0.1 -0.0\n"
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64)
            sub = self.work / f"wtime_{memory64}"
            sub.mkdir()
            run = subprocess.run(
                [str(WTIME_HOST), str(wasm), "--", str(sub)],
                input="hello\r\nworld",
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, f"memory64={memory64}: {run.stderr}")
            self.assertEqual(run.stdout, expected)

    def test_entry_i64_exit_code_negative_sleep_and_stdlib_math(self):
        code = (
            "import math;\n"
            "import json;\n"
            "import os;\n"
            'extern fn ssleep(ms: i64) = "squid_sleep_ms";\n'
            'export "run64" fn run64() -> i64 {\n'
            "    sleep_ms(-1);\n"
            "    ssleep(-1);\n"
            "    let _ = trim_memory();\n"
            "    let r = round(0.5) + round(-0.5) + mul_add(2.0, 3.0, 4.0) + (sin(0.5 as f32) as f64);\n"
            '    var rdr = json::reader("12.5");\n'
            "    var out: u8[>..] = [];\n"
            "    json::format_number(out, rdr.read_number());\n"
            "    print(out, \" \", r > 10.0);\n"
            "    return 7;\n"
            "}\n"
        )
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64, library=True)
            run = subprocess.run(
                [str(WTIME_HOST), str(wasm), "--entry", "run64"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, 7, f"memory64={memory64}: {run.stderr}")
            self.assertEqual(run.stdout, "12.5 true\n")

    def test_f64_digits_random_bytes_stdin_max_and_f32_math(self):
        code = (
            "import json;\n"
            "import math;\n"
            "import os;\n"
            "fn main() {\n"
            "    var out: u8[>..] = [];\n"
            "    json::format_number(out, 1.5e300);\n"
            '    out.push(\' \');\n'
            "    json::format_number(out, 5e-324);\n"
            "    var chunk1: u8[>..] = [];\n"
            "    let ok1 = read_stdin(chunk1, 4);\n"
            "    var chunk2: u8[>..] = [];\n"
            "    let ok2 = read_stdin(chunk2, 10);\n"
            "    var chunk3: u8[>..] = [];\n"
            "    let ok3 = read_stdin(chunk3, 4);\n"
            "    var rnd: u8[16] = [0; 16];\n"
            "    let r_ok = random_bytes(rnd[..]);\n"
            "    var nz = false;\n"
            "    for b in rnd { if b != 0 { nz = true; } }\n"
            "    let s = hypot(3.0 as f32, 4.0 as f32) + cbrt(27.0 as f32) + exp2(3.0 as f32)\n"
            "          + expm1(0.0 as f32) + log1p(0.0 as f32) + sinh(0.0 as f32)\n"
            "          + cosh(0.0 as f32) + tanh(0.0 as f32);\n"
            '    print(out, "|", ok1, ":", chunk1, "|", ok2, ":", chunk2, "|", ok3, "|", r_ok && nz, "|", s);\n'
            "}\n"
        )
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64)
            run = subprocess.run(
                [str(WTIME_HOST), str(wasm)],
                input="abcdef",
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, f"memory64={memory64}: {run.stderr}")
            self.assertEqual(run.stdout, "1.5e300 5e-324|true:abcd|true:ef|false|true|17.0\n")


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
@unittest.skipUnless(WTIME_AOT_HOST.is_file(), "build host/wtime-aot first")
class WtimeAotHostExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def _compile(self, code: str, *, memory64: bool = False, library: bool = False) -> Path:
        src = self.work / ("aot64.goose" if memory64 else "aot32.goose")
        out = self.work / ("aot64.wasm" if memory64 else "aot32.wasm")
        src.write_text(code)
        cmd = [
            str(COMPILER), str(src),
            "--stdlib", str(STDLIB),
            "--target", "wasm-direct",
            "-O2", "-o", str(out),
        ]
        if memory64:
            cmd.append("--wasm-memory64")
        if library:
            cmd.extend(["--library", "--reachable-program"])
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return out

    def test_memory64_growth_uses_runner_limit(self):
        import wasmtime
        wasm = self.work / "grow.wasm"
        wasm.write_bytes(wasmtime.wat2wasm("""(module
          (memory (export "memory") i64 1 524288)
          (func (export "_start")
            (if (i64.eq (memory.grow (i64.const 32)) (i64.const -1))
              (then unreachable))))"""))
        for limit, ok in [(2, False), (3, True)]:
            run = subprocess.run([WTIME_AOT_HOST, wasm, "--memory-limit-mib", str(limit)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode == 0, ok, run.stderr)
        for invalid in ("0", "bogus", str(1 << 60)):
            run = subprocess.run([WTIME_AOT_HOST, wasm, "--memory-limit-mib", invalid],
                                 capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("invalid --memory-limit-mib", run.stderr)

    def test_module_list_starts_fresh_guests_and_stops_at_failure(self):
        last = self._compile('export "entry" fn entry() -> i32 { print(42); return 9; }',
                             memory64=True, library=True)
        # Each invocation uses the same entry option, including the repeated module.
        first = self._compile('var count: i64 = 0; export "entry" fn entry() -> i32 { count++; print(count); return 0; }',
                              library=True)
        modules = self.work / "modules"
        modules.write_text(f"{first}\n{first}\n{last}\n{first}\n")
        timings = self.work / "timings"
        run = subprocess.run([WTIME_AOT_HOST, "--module-list", modules, "--entry", "entry",
                              "--inc-cache", self.work / "cache", "--timing-json", timings],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 9, run.stderr)
        self.assertEqual(run.stdout.splitlines(), ["1", "1", "42"])
        rows = [json.loads(line) for line in timings.read_text().splitlines()]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["compile_ns"] > 0 for row in rows))

    def test_wasm32_and_wasm64_fast_cache_and_timing(self):
        code = (
            "import json;\n"
            "import math;\n"
            "import os;\n"
            "fn main() {\n"
            "    var out: u8[>..] = [];\n"
            "    json::format_number(out, 1.5e300);\n"
            "    out.push(' ');\n"
            "    json::format_number(out, 5e-324);\n"
            "    var chunk: u8[>..] = [];\n"
            "    let ok = read_stdin(chunk, 4);\n"
            "    var rnd: u8[16] = [0; 16];\n"
            "    let r_ok = random_bytes(rnd[..]);\n"
            "    var nz = false;\n"
            "    for b in rnd { if b != 0 { nz = true; } }\n"
            "    let s = hypot(3.0 as f32, 4.0 as f32) + cbrt(27.0 as f32);\n"
            '    print(out, "|", ok, ":", chunk, "|", r_ok && nz, "|", s);\n'
            "}\n"
        )
        expected = "1.5e300 5e-324|true:abcd|true|8.0\n"
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64)
            cache = self.work / f"m{int(memory64)}.wtaot"
            for label, extra in (
                ("fast", ["--fast"]),
                ("o2-cold", ["--cache", str(cache)]),
                ("o2-warm", ["--cache", str(cache)]),
            ):
                timing = self.work / f"timing_{int(memory64)}_{label}.json"
                run = subprocess.run(
                    [str(WTIME_AOT_HOST), *extra, "--timing-json", str(timing), str(wasm)],
                    input="abcdef",
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, f"memory64={memory64} {label}: {run.stderr}")
                self.assertEqual(run.stdout, expected)
                meta = json.loads(timing.read_text())
                self.assertEqual(meta["engine"], "wtime-aot-host")
                self.assertGreater(meta["compile_ns"], 0)
                self.assertGreater(meta["run_ns"], 0)
            self.assertTrue(cache.is_file())

    def test_entry_and_squid_externs_wasm64(self):
        payload = self.work / "aot-probe.txt"
        code = (
            'extern fn argument_count() -> i64 = "squid_argument_count";\n'
            'extern fn argument_size(index: i64) -> i64 = "squid_argument_size";\n'
            'extern fn argument_copy(index: i64, out: u8&, capacity: u64) -> i64 = "squid_argument_copy";\n'
            'extern fn open_write(path: const u8&, exclusive: bool) -> i32 = "squid_open_write";\n'
            'extern fn write_fd(fd: i32, first: const u8&, count: u64) -> i64 = "squid_write";\n'
            'extern fn close_fd(fd: i32) -> i32 = "squid_close";\n'
            'extern fn open_regular_sized(path: const u8&, maximum: u64, size_out: i64&) -> i32 = "squid_open_regular_sized";\n'
            'extern fn lstat_kind(path: const u8&) -> i32 = "squid_lstat_kind";\n'
            'export "probe_main" fn probe_main() -> i32 {\n'
            "    if argument_count() < 2 { return 2; }\n"
            "    let n = argument_size(1);\n"
            "    var path: u8[>..] = []; path.resize(n + 1, 0);\n"
            "    let _ = argument_copy(1, path[0], n as u64);\n"
            "    let fd = open_write(path[0], false);\n"
            "    if fd < 0 { return 3; }\n"
            '    let msg: u8[>..] = "hello-wtime-aot";\n'
            "    let _ = write_fd(fd, msg[0], msg.len as u64);\n"
            "    let _ = close_fd(fd);\n"
            "    if lstat_kind(path[0]) != 1 { return 4; }\n"
            "    var sz: i64 = -1;\n"
            "    let rfd = open_regular_sized(path[0], 1024, sz);\n"
            "    if rfd < 0 || sz != msg.len { return 5; }\n"
            "    let _ = close_fd(rfd);\n"
            "    print(msg);\n"
            "    return 0;\n"
            "}\n"
        )
        wasm = self._compile(code, memory64=True, library=True)
        run = subprocess.run(
            [str(WTIME_AOT_HOST), "--fast", "--entry", "probe_main", str(wasm), "--", str(payload)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), "hello-wtime-aot")
        self.assertEqual(payload.read_text(), "hello-wtime-aot")

    def test_inc_cache_edited_module_reuses_and_matches_cold(self):
        inc_dir = self.work / "inc-cache"
        t1 = self.work / "inc1.json"
        t2 = self.work / "inc2.json"
        code_v1 = (
            "fn helper_a(x: i64) -> i64 { return x * 3 + 1; }\n"
            "fn helper_b(x: i64) -> i64 { return x * 5 + 2; }\n"
            "fn main() { print(helper_a(7) + helper_b(11)); }\n"
        )
        code_v2 = code_v1.replace("x * 5 + 2", "x * 5 + 9")
        w1 = self._compile(code_v1, memory64=True)
        r1 = subprocess.run(
            [str(WTIME_AOT_HOST), "--inc-cache", str(inc_dir), "--timing-json", str(t1), str(w1)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r1.stdout.strip(), str(22 + 57))
        self.assertTrue((inc_dir / "x64-inc").is_dir())

        w2 = self._compile(code_v2, memory64=True)
        r2 = subprocess.run(
            [str(WTIME_AOT_HOST), "--inc-cache", str(inc_dir), "--timing-json", str(t2), str(w2)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(r2.stdout.strip(), str(22 + 64))
        self.assertGreater(json.loads(t2.read_text())["compile_ns"], 0)

    def test_goosew_cache_dir_wires_wtime_aot_inc_cache(self):
        cache_dir = self.work / "build-cache"
        src = self.work / "wired.goose"
        out = self.work / "wired.wasm"
        src.write_text(
            "fn f(x: i64) -> i64 { return x * 4 + 1; }\n"
            "fn main() { print(f(10)); }\n"
        )
        cmd = [
            str(COMPILER), str(src),
            "--stdlib", str(STDLIB),
            "--cache-dir", str(cache_dir),
            "--runner", "wtime-aot",
            "--run", "-o", str(out),
        ]
        r1 = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r1.stdout.strip(), "41")
        self.assertTrue((cache_dir / "wtime-aot-inc" / "x64-inc").is_dir())
        # Second identical run hits the goosew artifact cache and still executes via wtime-aot.
        r2 = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(r2.stdout.strip(), "41")


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class GsOsRealpathTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    @unittest.skipIf(os.name == "nt", "requires POSIX symlinks")
    def test_gs_os_realpath_all_targets_and_hosts(self):
        target = self.work / "real_dir" / "hello.txt"
        target.parent.mkdir(parents=True)
        target.write_text("hi")
        link = self.work / "link_to_hello.txt"
        link.symlink_to(target)
        missing = self.work / "does_not_exist.txt"
        expected = os.path.realpath(str(link), strict=True)
        expected_len = len(expected.encode())

        src = self.work / "realpath_probe.goose"
        src.write_text(
            'extern fn gs_os_realpath(path: const u8[:], out: u8[:]) -> i64 = "gs_os_realpath";\n'
            "import os;\n"
            "fn main() {\n"
            "    var buf: u8[4096] = [0; 4096];\n"
            "    var tiny: u8[4] = [0; 4];\n"
            f"    var exact: u8[{expected_len}] = [0; {expected_len}];\n"
            f"    var exact_plus1: u8[{expected_len + 1}] = [0; {expected_len + 1}];\n"
            f'    let n_ok = gs_os_realpath("{link}", buf[..]);\n'
            "    print(n_ok);\n"
            "    if n_ok > 0 { write_stdout(buf[..n_ok]); write_stdout(\"\\n\"); }\n"
            f'    let n_miss = gs_os_realpath("{missing}", buf[..]);\n'
            f'    let n_tiny = gs_os_realpath("{link}", tiny[..]);\n'
            f'    let n_exact = gs_os_realpath("{link}", exact[..]);\n'
            f'    let n_plus1 = gs_os_realpath("{link}", exact_plus1[..]);\n'
            '    var nul_path: u8[>..] = [];\n'
            f'    nul_path.append("{link}");\n'
            "    nul_path.push(0);\n"
            "    let n_nul = gs_os_realpath(nul_path[..], buf[..]);\n"
            '    print(n_miss, " ", n_tiny, " ", n_exact, " ", n_plus1, " ", n_nul);\n'
            "}\n"
        )
        expected_out = f"{expected_len}\n{expected}\n-1 -1 -1 {expected_len} -1\n"

        self.check_hosts(src, expected_out)

    def test_bounded_file_reads(self):
        fixtures = ROOT / "tests/fixtures/upstream-96bc6e2d"
        self.check_hosts(fixtures / "stdlib_os_read_file_range.goose",
                         (fixtures / "stdlib_os_read_file_range.out").read_text())

    def test_relative_image_offsets(self):
        # Packed tag + 8-byte signed displacement. Exercise null, an
        # in-bounds misaligned target, one past the end, a valid backwards
        # link to this element, and an offset that overflows a signed sum.
        src = self.work / "offsets.goose"
        src.write_text("""struct Node { tag: u8, next: Node&<u64>? }
fn main() {
    var bytes: u8[10] = [9, 7, 0, 0, 0, 0, 0, 0, 0, 0];
    let none, ok0 = from_bytes<Node[>..]>(bytes); print(ok0, " ", none.len);
    bytes[2] = 1;
    let mis, ok1 = from_bytes<Node[>..]>(bytes); print(ok1, " ", mis.len);
    bytes[2] = 8;
    let after, ok2 = from_bytes<Node[>..]>(bytes); print(ok2, " ", after.len);
    for i in 2..10 { bytes[i] = 255; }
    let link, ok3 = from_bytes<Node[>..]>(bytes); print(ok3, " ", link.len);
    bytes[9] = 127;
    let far, ok4 = from_bytes<Node[>..]>(bytes); print(ok4, " ", far.len);
}
""")
        self.check_hosts(src, "true 1\nfalse 0\nfalse 0\ntrue 1\nfalse 0\n")

    def test_relative_comparison(self):
        fixtures = ROOT / "tests/fixtures/upstream-96bc6e2d"
        self.check_hosts(fixtures / "relative_composite_equality.goose",
                         (fixtures / "relative_composite_equality.out").read_text())

    def test_rejects_invalid_relative_copies_and_forwarded_views(self):
        fixtures = ROOT / "tests/fixtures/upstream-96bc6e2d"
        for fixture in sorted(fixtures.glob("*.goose")):
            if fixture.with_suffix(".out").exists():
                continue
            with self.subTest(fixture=fixture.name):
                result = subprocess.run([COMPILER, fixture, "--stdlib", STDLIB, "--check"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertRegex(result.stderr, "copying a value|array shrink invalidates|cannot hold self-relative links|a link stored between its elements")

    def check_hosts(self, src, expected_out):
        # 1. Native C single-unit (-O0 and -O2) and split-unit (--jobs 3).
        for tag, extra in [("native-O0", ["-O0"]), ("native-O2", ["-O2"])]:
            c_out = self.work / f"{tag}.c"
            res = subprocess.run(
                [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "native", *extra, "-o", str(c_out), "--run"],
                cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, f"{tag}: {res.stderr}")
            self.assertEqual(res.stdout, expected_out, tag)

        split_bin = self.work / "native-split"
        split_build = subprocess.run(
            [
                sys.executable, str(ROOT / "scripts/goose_wasm.py"),
                "build", str(src), "--backend", "native",
                "--goose", str(COMPILER), "--stdlib", str(STDLIB),
                "--jobs", "3", "--no-cache", "-o", str(split_bin),
            ],
            cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        self.assertEqual(split_build.returncode, 0, f"native-split build: {split_build.stderr}")
        split_run = subprocess.run([str(split_bin)], cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(split_run.returncode, 0, f"native-split run: {split_run.stderr}")
        self.assertEqual(split_run.stdout, expected_out, "native-split")

        # 2. Direct Wasm32 & Wasm64 across Node, Python Wasmtime, Rust Wasmtime, wtime, and wtime-aot.
        node_host = ROOT / "scripts/run_wasm.mjs"
        py_host = ROOT / "scripts/run_wasmtime.py"
        py_exe = os.environ.get("PYTHON", str(ROOT / ".venv/bin/python"))
        if not Path(py_exe).is_file():
            py_exe = sys.executable

        for mode, wflags in [("wasm32", ["-O2"]), ("wasm64", ["--wasm-memory64", "-O2"])]:
            wasm = self.work / f"rp-{mode}.wasm"
            comp = subprocess.run(
                [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", *wflags, "-o", str(wasm)],
                cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            )
            self.assertEqual(comp.returncode, 0, f"{mode}: {comp.stderr}")

            runners = [
                ("node", ["node", str(node_host), str(wasm)]),
                ("python-wasmtime", [py_exe, str(py_host), str(wasm)]),
            ]
            if RUST_HOST.is_file():
                runners.append(("goose-wasmtime", [str(RUST_HOST), str(wasm)]))
            if WTIME_HOST.is_file():
                runners.append(("goose-wtime", [str(WTIME_HOST), str(wasm)]))
            if WTIME_AOT_HOST.is_file():
                runners.append(("goose-wtime-aot", [str(WTIME_AOT_HOST), str(wasm)]))

            for rname, rcmd in runners:
                with self.subTest(mode=mode, runner=rname):
                    ran = subprocess.run(rcmd, cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True)
                    self.assertEqual(ran.returncode, 0, f"{mode}/{rname}: {ran.stderr}")
                    self.assertEqual(ran.stdout, expected_out, f"{mode}/{rname}")


if __name__ == "__main__":
    unittest.main()
