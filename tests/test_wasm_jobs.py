#!/usr/bin/env python3
"""The optional parallel Wasm compiler builds and emits the same bytes as native goosew."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()


def load_builder():
    spec = importlib.util.spec_from_file_location("wasm_jobs_build", ROOT / "selfhost/wasm-jobs/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(shutil.which("node") and shutil.which("wasm-objdump"), "needs Node and WABT")
class WasmJobsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dir = Path(cls.temp.name)
        cls.builder = load_builder()

    def compile(self, command, output, *flags):
        subprocess.run([*command, "examples/sorting.goose", "--stdlib", "stdlib", "-O2", *flags, "-o", output],
                       cwd=ROOT, env=dict(os.environ, GOOSEW_DAEMON="0"), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=120)
        return output.read_bytes()

    def check(self, slim):
        guest = self.dir / f"guest-{slim}.wasm"
        self.builder.build(COMPILER, guest, v8=True, slim=slim)
        host = ["node", "scripts/run_wasm.mjs", "--threads", "4", guest, "--"]
        stats = self.dir / "stats.json"
        # The worker needs every option that changes the output.
        for options in ([], ["--portable"], ["--wasm-memory64", "--wasm-max-pages", "8192"]):
            with self.subTest(options=options):
                native = self.compile([COMPILER], self.dir / "native.wasm", *options)
                worker = self.compile(host, self.dir / "worker.wasm", *options, "--jobs", "2", "--wasm-stats", stats)
                self.assertTrue(json.loads(stats.read_text())["worker_used"])
                self.assertEqual(native, worker)

    def test_worker_matches_native(self):
        self.check(slim=False)

    def test_slim_worker_matches_native(self):
        self.check(slim=True)


if __name__ == "__main__":
    unittest.main()
