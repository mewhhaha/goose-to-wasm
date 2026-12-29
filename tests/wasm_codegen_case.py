"""Common native and direct Wasm checks for optimizer tests."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = Path(os.environ.get("GOOSE_STDLIB", COMPILER.parent / "stdlib")).resolve()
WASMTIME_HOST = ROOT / "host/rust/target/release/goose-wasmtime"


def run_wasm(wasm: Path) -> subprocess.CompletedProcess[bytes]:
    if WASMTIME_HOST.is_file():
        return subprocess.run([WASMTIME_HOST, wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    return subprocess.run(["node", ROOT / "scripts/run_wasm.mjs", wasm], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class WasmCodegenCase(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def build_native(self, source: str) -> Path:
        src = self.work / "prog.goose"
        src.write_text(source)
        out_bin = self.work / "prog"
        res = subprocess.run(
            [str(ROOT / ".venv/bin/python"), str(ROOT / "scripts/goose_wasm.py"), "build",
             "--backend", "native", "--cc", "clang", "--jobs", "1",
             "--goose", str(COMPILER), "--stdlib", str(STDLIB), "-O2",
             "--build-dir", str(self.work / "nat"), "-o", str(out_bin), str(src)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out_bin

    def emit_wasm(self, source: str, *extra: str, opt: str = "-O2", name: str = "prog.wasm") -> Path:
        src = self.work / "prog.goose"
        src.write_text(source)
        out = self.work / name
        res = subprocess.run(
            [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", opt, *extra, "-o", str(out)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return out

    def check_matches_native(self, source: str, expected: str):
        nat_bin = self.build_native(source)
        nat = subprocess.run([str(nat_bin)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        self.assertEqual(nat.stdout, expected)
        for extra, name in [
            (("--wasm-bundled-host",), "prog32.wasm"),
            (("--wasm-memory64", "--wasm-bundled-host"), "prog64.wasm"),
        ]:
            wasm = self.emit_wasm(source, *extra, name=name)
            res = run_wasm(wasm)
            self.assertEqual(res.returncode, 0, f"{name}: {res.stderr.decode(errors='replace')}")
            self.assertEqual(res.stdout.decode(), expected, name)
