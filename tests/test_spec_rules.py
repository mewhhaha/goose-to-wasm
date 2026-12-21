"""Diagnostic and representation assertions complementing the spec contracts."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
SPEC = ROOT / "tests/fixtures/spec"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class SpecRules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def compile(self, source, *args, success=True):
        src = self.work / "main.goose"
        src.write_text(source)
        result = subprocess.run([COMPILER, src, "--stdlib", ROOT / "stdlib", *args],
                                cwd=self.work, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result.stderr

    def test_return_copy_warning(self):
        source = (SPEC / "return-copy.goose").read_text()
        for level in ("-O0", "-O2"):
            for target in ("native", "wasm-direct"):
                with self.subTest(level=level, target=target):
                    args = (level, "--target", target, "-o", "program")
                    warning = "returned local is copied"
                    self.assertEqual(self.compile(source, *args).count(warning), 1)
                    safe = source.replace("change(s)", "97")
                    self.assertNotIn(warning, self.compile(safe, *args))

    def test_reusable_silent(self):
        # §5.4 still permits the legacy spelling without a warning.
        source = "fn main() { reusable var p: i64[>..] = []; print(p.len); }"
        self.assertEqual(self.compile(source, "--check"), "")

    def test_const_branch(self):
        source = "fn main() { const if false { missing(); } else { print(3); } }"
        self.assertEqual(self.compile(source, "--check"), "")
        error = self.compile(source.replace("false", "true"), "--check", success=False)
        self.assertIn("missing", error)
        self.assertEqual(error.count("error:"), 1)


if __name__ == "__main__":
    unittest.main()
