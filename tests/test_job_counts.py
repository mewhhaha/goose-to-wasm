#!/usr/bin/env python3
"""Large programs compile on several threads, and the output does not depend on how many."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get('GOOSE_COMPILER', ROOT / 'build/bin/goosew')).resolve()


def program(groups):
    """Chains of small functions to inline, generic ones, nested ones and cycles, above the 32,768 nodes
    from which the back end uses threads."""
    parts = ['import std;', 'struct P { a: i64, b: i64 }',
             'inline fn twice<T>(x: T) -> T { return x + x; }',
             'fn clamp(x: i64, lo: i64 = 0, hi: i64 = 1000) -> i64 { if x < lo { return lo; } if x > hi { return hi; } return x; }']
    calls = []
    for i in range(groups):
        prior = f'c{i - 7}(x & 7, log)' if i >= 7 else 'x'
        parts.append(f'''fn a{i}(x: i64) -> i64 {{ return clamp(twice(x) + {i}, 0, {i * 3 + 9}); }}
fn b{i}(x: i64, p: P&) -> i64 {{ defer {{ p.b += {i}; }} if x == {i % 5} {{ return a{i}(x); }} p.a += a{i}(x + 1); return p.a % 97; }}
fn c{i}(x: i64, log: u8[>..]&) -> i64 {{
    var p = P {{ a: x, b: {i} }}; var sum = 0;
    fn add(v: i64) {{ sum += clamp(v, 0, 500); }}
    for k in 0..x & 3 {{ add(b{i}(k, p)); if sum > 900 {{ log.push('{chr(97 + i % 26)}'); return sum; }} }}
    if log.len < 40 && x == {i % 8} {{ add({prior}); }}
    return sum + p.a + p.b;
}}
recursive fn d{i}(x: i64, log: u8[>..]&) -> i64 {{ if x <= 0 {{ return a{i}(x); }} return e{i}(x - 1, log) + a{i}(x); }}
recursive fn e{i}(x: i64, log: u8[>..]&) -> i64 {{ if x <= 0 {{ return c{i}(3, log); }} return d{i}(x - 2, log) % 1009; }}''')
        calls.append(f'total = (total * 31 + c{i}({i % 8}, log) + d{i}({i % 6}, log)) % 1000003;')
    return '\n'.join(parts) + '\nfn main() {\n    var log: u8[>..] = []; var total = 0;\n    ' + '\n    '.join(calls) + '\n    print(total, log.len);\n}\n'


class JobCountTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dir = Path(cls.temp.name)
        cls.source = cls.dir / 'large.goose'
        cls.source.write_text(program(220))

    def compile(self, source, jobs, *flags):
        output = self.dir / f'{jobs}.wasm'
        output.unlink(missing_ok=True)
        subprocess.run([COMPILER, source, '--stdlib', ROOT / 'stdlib', *flags, '--jobs', str(jobs), '-o', output],
                       cwd=ROOT, env=dict(os.environ, GOOSEW_DAEMON='0'), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=300)
        return output.read_bytes()

    def check(self, source, *flags):
        one = self.compile(source, 1, *flags)
        for jobs in (2, 3, 4, 8):
            with self.subTest(flags=flags, jobs=jobs):
                self.assertTrue(one == self.compile(source, jobs, *flags), 'the output differs from one job')

    def test_generated_program(self):
        for flags in (['-O1'], ['-O2'], ['-O2', '--wasm-memory64']):
            self.check(self.source, *flags)

    def test_compiler_itself(self):
        self.check(ROOT / 'selfhost/main.goose', '-O2', '--wasm-memory64', '--wasm-max-pages', '4194304')

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_same_result_without_optimization(self):
        results = []
        for jobs, level in ((1, '-O0'), (1, '-O2'), (4, '-O2')):
            self.compile(self.source, jobs, level)
            run = subprocess.run(['node', ROOT / 'scripts/run_wasm.mjs', self.dir / f'{jobs}.wasm'], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            results.append((run.returncode, run.stdout, run.stderr))
        self.assertEqual(results[0][0], 0, results[0])
        self.assertEqual(results, [results[0]] * 3)


if __name__ == '__main__':
    unittest.main()
