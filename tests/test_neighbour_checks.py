#!/usr/bin/env python3
"""Neighbouring elements are checked together, and fail as if checked apart."""
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goose_stats

SOURCE = '''fn paint(line: u8[:], at: const i64[:], first: i64, count: i64) -> i64 {
    var sum: i64 = 0;
    for i in first..count {
        line[i * 4] = 10;
        line[i * 4 + 1] = 20;
        line[i * 4 + 2] += line[i * 4 - 1 + 4];
        let next = at[i + 1] - at[i];
        sum += next * (line[i * 4 + 1] as i64);
    }
    return sum;
}
fn main() {
    var line: u8[>..] = [];
    line.resize(LINE, 7);
    let at: i64[6] = [0, 1, 3, 6, 10, 15];
    print(paint(line[..], at[..], FIRST, COUNT));
    for value in line { print(value as i64); }
}
'''


class NeighbourChecks(unittest.TestCase):
    setUp = goose_stats.Compile.setUp
    compile = goose_stats.Compile.compile

    def run_case(self, line, first, count):
        text = SOURCE.replace("LINE", str(line)).replace("FIRST", str(first)).replace("COUNT", str(count))
        results = []
        for level, flags in ((0, ()), (2, ()), (2, ("--wasm-memory64",)),
                             (2, ("--wasm-memory64", "--wasm-sparse-stacks"))):
            path, _ = self.compile(level, text=text, flags=flags)
            ran = subprocess.run([sys.executable, str(goose_stats.ROOT / "scripts/run_wasmtime.py"), str(path)],
                                 capture_output=True, text=True, timeout=60)
            results.append((ran.returncode == 0, ran.stdout, ran.stderr))
        return results

    def test_results(self):
        for ok, out, err in self.run_case(20, 0, 5):
            self.assertTrue(ok, err)
            self.assertEqual(out, "300\n" + "10\n20\n14\n7\n" * 5)

    def test_failures_name_the_first_line(self):
        # The line that would have failed first, for each way to leave the arrays.
        for line, first, count, expected in ((16, 0, 5, 4), (17, 0, 5, 5), (19, 0, 5, 6), (30, 0, 6, 7),
                                             (20, -1, 5, 4), (20, 4611686018427387904, 4611686018427387906, 7)):
            for ok, out, err in self.run_case(line, first, count):
                with self.subTest(line=line, first=first, count=count):
                    self.assertFalse(ok)
                    self.assertEqual(out, "")
                    self.assertIn(f"array index out of bounds (line {expected})", err)


if __name__ == "__main__":
    unittest.main()
