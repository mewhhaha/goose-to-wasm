#!/usr/bin/env python3
"""Root owners lower to native C and to direct Wasm.

Both backends emit a root struct program the frontend accepts, and the direct
Wasm module prints what the native executable does, in V8 and (when its
bindings are installed) Wasmtime, including stdlib slice_pool's root owner and
span-tree externs.
"""
from pathlib import Path
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get('GOOSE_COMPILER', ROOT / 'build/bin/goosew')).resolve()
STDLIB = COMPILER.parent / "stdlib"
OWNER = ROOT / "tests/fixtures/contracts/root-struct/owner.goose"
SLICE_POOL = ROOT / "tests/fixtures/contracts/slice-pool/spans.goose"
EXPECTED = b"4 [0, 1, 2, 3] abcd 0\n"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class RootStructBackends(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def compile(self, source, target, level, *arguments):
        command = [COMPILER, source, "--target", target, f"-O{level}", "--stdlib", STDLIB, *arguments]
        return subprocess.run(list(map(str, command)), cwd=self.work, capture_output=True, text=True)

    def engines(self, wasm):
        if shutil.which("node"):
            yield "V8", ["node", ROOT / "scripts/run_wasm.mjs", wasm]
        if importlib.util.find_spec("wasmtime") is not None:
            yield "Wasmtime", [sys.executable, ROOT / "scripts/run_wasmtime.py", wasm]

    def test_wasm_direct_emits_and_runs_owner_storage(self):
        for level in (0, 2):
            wasm = self.work / f"owner-O{level}.wasm"
            emitted = self.compile(OWNER, "wasm-direct", level, "-o", wasm)
            self.assertEqual(emitted.returncode, 0, emitted.stderr)
            self.assertNotIn("root struct storage", emitted.stderr)
            for engine, command in self.engines(wasm):
                with self.subTest(level=level, engine=engine):
                    result = subprocess.run(list(map(str, command)), capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, EXPECTED)

    def test_wasm_direct_emits_and_runs_slice_pool(self):
        expected = b"0 [0, 0] 9\n2 10 8\n2 12\n13 0 0 0 1\n18 [103, 104, 105]\n2 4 [0, 0, 0]\n0 21 21\ntrue true\n99 799\n0 799 1\n"
        for level in (0, 2):
            wasm = self.work / f"pool-O{level}.wasm"
            emitted = self.compile(SLICE_POOL, "wasm-direct", level, "-o", wasm)
            self.assertEqual(emitted.returncode, 0, emitted.stderr)
            self.assertTrue(wasm.is_file())
            for engine, command in self.engines(wasm):
                with self.subTest(level=level, engine=engine):
                    result = subprocess.run(list(map(str, command)), capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, expected)

    def test_native_owner_storage(self):
        result = self.compile(OWNER, "native", 2, "--run", "-o", "owner.c")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.encode(), EXPECTED)

    @unittest.skipUnless(shutil.which("clang"), "requires Clang")
    def test_split_indirect_root_store(self):
        # 513 component addresses exceed the 4096-byte by-value limit.
        # Row needs another store helper after the indirect root store (#54).
        fields = "".join(f"    x{i}: i64 = 0,\n" for i in range(512))
        source = self.work / "indirect.goose"
        source.write_text("root struct State {\n" + fields + """    values: i64[>..] = []
}
struct Row { values: i64[>..] = [] }
fn main() {
    var state = State { .. };
    state.values.push(42);
    var row = Row { .. };
    row.values.push(state.values[0]);
    print(row.values);
}
""")
        split = self.work / "split"
        emitted = self.compile(source, "native", 2, "--c-split-dir", split,
                               "--c-units", "2", "-o", split / "main.c")
        self.assertEqual(emitted.returncode, 0, emitted.stderr)
        units = (split / "manifest.txt").read_text().splitlines()
        binary = self.work / "indirect"
        built = subprocess.run(["clang", *units, "-pthread", "-lm", "-o", binary],
                               cwd=split, capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertEqual(subprocess.check_output([binary]), b"[42]\n")


if __name__ == "__main__":
    unittest.main()
