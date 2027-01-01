#!/usr/bin/env python3
"""`goosew --compiler gosling`: gosling makes the Wasm, and goosew what gosling can't."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOSE = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
SUFFIX = ".exe" if sys.platform == "win32" else ""
PROGRAM = """
struct P { x: f64, n: i64 }
fn main() {
    var ps: P[>..] = []; var bytes: u8[>..] = [];
    for i in 0..200000 { ps.push(P { 0.5, i }); bytes.push((i & 127) as u8); }
    var sum = 0; for p in ps { sum += p.n; }
    print(sum, " ", bytes.len, " ", ps[7].x);
}
"""
RESULT = "19999900000 200000 0.5\n"
COROUTINE = """
coro fn numbers(n: i64) yield i64 { for i in n { yield i; } }
fn main() {
    var c = numbers { 3 };
    loop { let n, more = resume(c); if !more { break; } print(n); }
}
"""
built = None


def setUpModule():
    global built
    built = tempfile.TemporaryDirectory()
    gosling = GOOSE.with_name("gosling" + SUFFIX)
    if not gosling.is_file():
        gosling = Path(built.name) / ("gosling" + SUFFIX)
        subprocess.run([sys.executable, ROOT / "scripts/build_gosling.py", "--goosew", GOOSE, "--output", gosling],
                       check=True, stdout=subprocess.DEVNULL)
    os.environ["GOSLING_BIN"] = str(gosling)
    os.environ.pop("GOOSEW_COMPILER", None)


def tearDownModule():
    built.cleanup()


class Gosling(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def goosew(self, source, *flags, **environment):
        (self.work / "program.goose").write_text(source)
        return subprocess.run([GOOSE, "program.goose", "--stdlib", ROOT / "stdlib", "-O2", "--no-daemon", "-o", "program.wasm", *flags],
                              cwd=self.work, capture_output=True, text=True, timeout=120, env={**os.environ, **environment})

    def maker(self, source, *flags, **environment):
        result = self.goosew(source, "--wasm-stats", "stats.json", *flags, **environment)
        self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
        return json.loads((self.work / "stats.json").read_text())["implementation"]

    def run_module(self):
        return subprocess.run(["node", ROOT / "scripts/run_wasm.mjs", "program.wasm"], cwd=self.work, capture_output=True, text=True, timeout=60)

    def test_the_switch(self):
        self.assertEqual(self.maker(PROGRAM), "goose")
        self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, GOOSEW_COMPILER="gosling"), "gosling")
        self.assertEqual(self.maker(PROGRAM, "--compiler=classic", GOOSEW_COMPILER="gosling"), "goose")
        result = self.goosew(PROGRAM, GOOSEW_COMPILER="other")
        self.assertEqual((result.returncode, result.stderr), (2, "goosew: GOOSEW_COMPILER must be classic, gosling or gosling-only\n"))

    def test_programs_run_with_either_memory(self):
        for memory in ([], ["--wasm-memory64"], ["--wasm-max-pages", "1024"], ["--wasm-memory64", "--wasm-max-pages", "131072"]):
            with self.subTest(memory=memory):
                self.assertEqual(self.maker(PROGRAM, "--compiler", "gosling", *memory), "gosling")
                result = self.run_module()
                self.assertEqual((result.returncode, result.stdout), (0, RESULT), result.stderr)

    def test_what_gosling_cannot_compile_goes_to_goosew(self):
        self.assertEqual(self.maker(COROUTINE, "--compiler", "gosling"), "goose")
        self.assertEqual(self.run_module().stdout, "0\n1\n2\n")
        result = self.goosew(COROUTINE, "--compiler", "gosling-only")
        self.assertEqual(result.returncode, 1)
        self.assertIn("error", result.stderr)

    def test_errors_are_those_of_goosew(self):
        wrong = 'fn main() { let x: i32 = "a"; print(x); }\n'
        classic, gosling = self.goosew(wrong), self.goosew(wrong, "--compiler", "gosling")
        self.assertEqual((gosling.returncode, gosling.stderr), (classic.returncode, classic.stderr))
        self.assertEqual(classic.returncode, 1)

    def test_debug_stops_at_numbers_that_do_not_fit(self):
        source = "fn add(x: i32) -> i32 { return x + 1; }\nfn main() { var x: i32 = 2147483647; for i in 1 { x = add(x); } print(x); }\n"
        self.assertEqual(self.maker(source, "--compiler", "gosling"), "gosling")
        self.assertEqual(self.run_module().stdout, "-2147483648\n")
        self.assertEqual(self.maker(source, "--compiler", "gosling", "--debug"), "gosling")
        result = self.run_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("signed integer overflow (line 1)", result.stderr)

    def test_dependencies(self):
        (self.work / "helper.goose").write_text("fn value() -> i64 { return 41; }\n")
        self.assertEqual(self.maker("import helper;\nfn main() { print(value()); }\n", "--compiler", "gosling", "--wasm-deps", "deps.json"), "gosling")
        files = json.loads((self.work / "deps.json").read_text())
        self.assertEqual([Path(f["path"]).name for f in files], ["program.goose", "helper.goose", ""])
        self.assertEqual(files[1]["text"], "fn value() -> i64 { return 41; }\n")


if __name__ == "__main__":
    unittest.main()
