#!/usr/bin/env python3
"""Tests for --library --reachable-program direct Wasm emission and wtime (Goose Edition) hosts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew"))
STDLIB = ROOT / "stdlib"
RUST_HOST = ROOT / "host/rust/target/release/goose-wasmtime"


def _find_wtime_goose() -> Path | None:
    env_bin = os.environ.get("WTIME_GOOSE_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    on_path = shutil.which("wtime-goose")
    if on_path:
        return Path(on_path)
    for cand in (
        ROOT / "build/bin/wtime-goose",
        ROOT.parent / "wtime/build/wtime-goose.host.elf",
        ROOT.parent / "wtime/build/wtime-goose.elf",
    ):
        if cand.is_file():
            return cand
    return None


def _find_wtime_aot() -> Path | None:
    env_bin = os.environ.get("WTIME_AOT_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    on_path = shutil.which("wtime-aot")
    if on_path:
        return Path(on_path)
    for cand in (
        ROOT / "build/bin/wtime-aot",
        ROOT.parent / "wtime/build/wtime-aot",
    ):
        if cand.is_file():
            return cand
    return None


WTIME_GOOSE = _find_wtime_goose()
WTIME_AOT = _find_wtime_aot()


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

        if RUST_HOST.is_file():
            for out in (out32, out64):
                run = subprocess.run(
                    [str(RUST_HOST), str(out), "--entry", "entry_main"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout.strip(), "55")


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
@unittest.skipUnless(WTIME_GOOSE is not None, "install wtime-goose first")
class WtimeGooseHostExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def _compile(self, code: str, *, memory64: bool = False) -> Path:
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
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return out

    def test_wasm32_and_wasm64_execution_and_timing(self):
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
            timing = self.work / f"timing_{int(memory64)}.json"
            run = subprocess.run(
                [str(WTIME_GOOSE), "--timing-json", str(timing), str(wasm)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, f"memory64={memory64}: {run.stderr}")
            self.assertEqual(run.stdout.strip(), "204")
            meta = json.loads(timing.read_text())
            self.assertEqual(meta["engine"], "wtime")
            self.assertGreater(meta["compile_ns"], 0)
            self.assertGreater(meta["start_function_ns"], 0)


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
@unittest.skipUnless(WTIME_AOT is not None, "install wtime-aot first")
class WtimeAotExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def _compile(self, code: str, *, memory64: bool = False) -> Path:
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
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        return out

    def test_wasm32_and_wasm64_modes_and_timing(self):
        code = (
            "import json;\n"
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
            "    var sum: i64 = 0;\n"
            "    for i in 1..9 { sum += i * i; }\n"
            '    print(out, "|", ok, ":", chunk, "|", r_ok && nz, "|", sum);\n'
            "}\n"
        )
        expected = "1.5e300 5e-324|true:abcd|true|204\n"
        for memory64 in (False, True):
            wasm = self._compile(code, memory64=memory64)
            for label, extra in (("baseline", ["--baseline"]), ("o2", [])):
                exe = self.work / f"prog_{int(memory64)}_{label}"
                timing = self.work / f"timing_{int(memory64)}_{label}.json"
                build = subprocess.run(
                    [str(WTIME_AOT), "--backend", "x64", *extra, str(wasm), "-o", str(exe)],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(build.returncode, 0, f"memory64={memory64} {label}: {build.stderr}")
                run = subprocess.run(
                    [str(exe), "--timing-json", str(timing)],
                    input="abcdef",
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, f"memory64={memory64} {label}: {run.stderr}")
                self.assertEqual(run.stdout, expected)
                meta = json.loads(timing.read_text())
                self.assertEqual(meta["engine"], "wtime-aot")
                self.assertGreater(meta["start_function_ns"], 0)

    def test_goosew_cache_dir_wires_wtime_aot_runner(self):
        cache_dir = self.work / "build-cache"
        src = self.work / "wired.goose"
        out = self.work / "wired.wasm"
        src.write_text(
            "fn f(x: i64) -> i64 { return x * 4 + 1; }\n"
            "fn main() { print(f(10)); }\n"
        )
        env = dict(os.environ, WTIME_AOT_BIN=str(WTIME_AOT))
        for runner in ("wtime-aot", "wtime-aot-fast"):
            cmd = [
                str(COMPILER), str(src),
                "--stdlib", str(STDLIB),
                "--cache-dir", str(cache_dir),
                "--runner", runner,
                "--run", "-o", str(out),
            ]
            r1 = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
            self.assertEqual(r1.returncode, 0, f"{runner}: {r1.stderr}")
            self.assertEqual(r1.stdout.strip(), "41")
            r2 = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
            self.assertEqual(r2.returncode, 0, f"{runner} warm: {r2.stderr}")
            self.assertEqual(r2.stdout.strip(), "41")
        self.assertTrue((cache_dir / "aot-elf").is_dir())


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

        self.check_hosts(src, expected_out, include_wtime_goose=False)

    def test_bounded_file_reads(self):
        fixtures = ROOT / "tests/fixtures/upstream-96bc6e2d"
        self.check_hosts(fixtures / "stdlib_os_read_file_range.goose",
                         (fixtures / "stdlib_os_read_file_range.out").read_text(),
                         include_wtime_goose=False)

    def test_relative_image_offsets(self):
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
                # A copy's distances lead to the same places, so these are fine.
                if fixture.stem.startswith("relref_copy_equality_") or fixture.stem in ("serialize_relative_array_destination", "serialize_relative_resize_fill"):
                    self.assertEqual(result.returncode, 0, result.stderr)
                    continue
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertRegex(result.stderr, "copying a value|array shrink invalidates|cannot hold self-relative links|a link stored between its elements")

    def check_hosts(self, src, expected_out, *, include_wtime_goose: bool = True):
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
            if include_wtime_goose and WTIME_GOOSE is not None:
                runners.append(("wtime-goose", [str(WTIME_GOOSE), str(wasm)]))

            for rname, rcmd in runners:
                with self.subTest(mode=mode, runner=rname):
                    ran = subprocess.run(rcmd, cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True, text=True)
                    self.assertEqual(ran.returncode, 0, f"{mode}/{rname}: {ran.stderr}")
                    self.assertEqual(ran.stdout, expected_out, f"{mode}/{rname}")


if __name__ == "__main__":
    unittest.main()
