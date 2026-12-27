#!/usr/bin/env python3
"""Large programs compile on several threads, and the output does not depend on how many."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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


def padding():
    """Functions that bring a small program above the 32,768 nodes from which its functions are checked on
    several threads. None of them calls another, so that the threads have something to share."""
    parts = [f'''fn zz_pad{i}(x: i64) -> i64 {{
    var sum = x; var at = 0;
    while at < {i % 7 + 2} {{ if (sum & 3) == {i % 4} {{ sum += at * {i + 3}; }} else {{ sum ^= at + {i}; }} at += 1; }}
    return sum;
}}''' for i in range(900)]
    calls = ' '.join(f'sum += zz_pad{i}(x);' for i in range(900))
    return '\n' + '\n'.join(parts) + f'\nexport fn zz_pad(x: i64) -> i64 {{ var sum = x; {calls} return sum; }}\n'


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

    def test_functions_of_very_different_sizes(self):
        """Threads get room by the average size of a function, so these need more than their share: one function
        with a megabyte of text, one with most of the calls and one with most of the code."""
        names = [f'zz_pad{i}' for i in range(900)]
        texts = '\n'.join(f'    log.push("{i:04d}{chr(97 + i % 26) * 4000}");' for i in range(250))
        calls = '\n'.join(f'    sum += {names[i * 7 % 900]}(sum + {i});' for i in range(6000))
        code = '\n'.join(f'    if sum % {i + 2} == {i % 5} {{ sum = sum * {i * 2 + 3} + at[sum & 7]; }} at[{i % 8}] ^= sum;'
                         for i in range(6000))
        source = self.dir / 'uneven.goose'
        source.write_text(f'''import std;
fn long_texts(log: u8[:][>..]&) {{
{texts}
}}
fn many_calls(x: i64) -> i64 {{
    var sum = x;
{calls}
    return sum;
}}
fn much_code(x: i64) -> i64 {{
    var sum = x; var at: i64[8] = [1, 2, 3, 4, 5, 6, 7, 8];
{code}
    return sum;
}}
fn main() {{
    var log: u8[:][>..] = [];
    long_texts(log);
    print(log.len, log[249].len, many_calls(3), much_code(5));
}}
''' + padding())
        for flags in (['-O0'], ['-O2']):
            self.check(source, *flags)

    def check_repeated(self, name, text, *flags):
        """Threads that write to the same place don't collide every time, so compile more than once."""
        source = self.dir / f'{name}.goose'
        source.write_text(text)
        one = self.compile(source, 1, *flags)
        for run in range(12):
            with self.subTest(program=name, run=run):
                self.assertTrue(one == self.compile(source, 4, *flags), 'the output differs from one job')

    def test_embedded_files(self):
        """Functions that are checked on different threads each embed files, some of them the same ones."""
        folder = self.dir / 'parts'
        folder.mkdir()
        for i in range(300):
            (folder / f'{i}.txt').write_text(f'{i:04d}' * (50 + i * 7 % 400))
        parts = []
        for i in range(300):
            steps = '\n'.join(f'    if (sum & 7) == {(i + k) % 8} {{ sum += own[(sum + {k}) & 127]; }} else {{ sum ^= x + {k}; }}'
                              for k in range(6 + i % 3))
            parts.append(f'''fn part{i}(x: i64) -> i64 {{
    let own = embed_file("parts/{i}.txt"); let shared = embed_file("parts/{i % 10}.txt");
    var sum = own.len * x + own[x & 63] + shared[x & 31];
{steps}
    return sum;
}}''')
        # A function with most of the calls would leave the check to one thread.
        for group in range(15):
            calls = ' '.join(f'sum = (sum * 31 + part{i}(sum & 255)) % 1000003;' for i in range(group * 20, group * 20 + 20))
            parts.append(f'fn group{group}(x: i64) -> i64 {{ var sum = x; {calls} return sum; }}')
        calls = ' '.join(f'sum = (sum * 31 + group{i}(sum & 255)) % 1000003;' for i in range(15))
        self.check_repeated('embedded', 'import std;\n' + '\n'.join(parts) + f'\nfn main() {{ var sum = 1; {calls} print(sum); }}\n', '-O2')

    def test_small_arrays(self):
        """Functions that are optimized on different threads each have arrays that become single variables."""
        parts = ['import std;', 'fn mix(a: i64[4]&, k: i64) -> i64 { a[0] += a[3] * k; a[2] ^= a[1]; return a[0] + a[2]; }']
        for i in range(1500):
            prior = f'part{i - 300}(x + 1)' if i >= 300 else 'x'
            parts.append(f'''fn part{i}(x: i64) -> i64 {{
    var a: i64[4] = [x, x + {i}, x * 3, {i % 9}]; let b: i64[3] = [x ^ {i}, 5, x & 15];
    a[1] += b[2]; var c: i64[4] = [a[0], b[1], a[2], b[0]];
    return mix(a, {i % 5}) + mix(c, a[1]) + b[1] * {prior};
}}''')
        calls = '\n'.join(f'    sum = (sum * 31 + part{i}(sum & 255)) % 1000003;' for i in range(1200, 1500))
        self.check_repeated('arrays', '\n'.join(parts) + f'\nfn main() {{\n    var sum = 1;\n{calls}\n    print(sum);\n}}\n', '-O2')

    def test_compiler_itself(self):
        self.check(ROOT / 'selfhost/main.goose', '-O2', '--wasm-memory64', '--wasm-max-pages', '4194304')

    def compile_padded(self, name, text, jobs, *flags):
        """The messages and the output of a program that may have errors."""
        folder = self.dir / f'{name}-{jobs}'
        folder.mkdir()
        (folder / 'padded.goose').write_text(text)
        run = subprocess.run([COMPILER, 'padded.goose', '--stdlib', ROOT / 'stdlib', *flags, '--jobs', str(jobs), '-o', 'out.wasm'],
                             cwd=folder, env=dict(os.environ, GOOSEW_DAEMON='0'), stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        output = folder / 'out.wasm'
        result = run.returncode, run.stderr, output.read_bytes() if output.exists() else None
        shutil.rmtree(folder)
        return result

    def test_fixtures_in_large_programs(self):
        """Type checking on several threads gives the types, functions and messages of one thread."""
        fixtures = ROOT / 'tests/fixtures'
        files = [path for path in sorted(fixtures.rglob('*.goose')) if 'import' not in str(path.relative_to(fixtures))]
        # Programs that once differed, and a part of the others.
        known = ['located_byte_equality.goose', 'compound_exit.goose', 'contracts/slice-pool/spans.goose',
                 'contracts/multiassignment-results/multi_assign.goose',
                 'contracts/plain-values-and-views/const_struct_slots.goose',
                 'contracts/plain-values-and-views/forward_adaptation.goose',
                 'upstream-756766ce/accepted/stdlib_block_no_copy.goose']
        chosen = [fixtures / name for name in known] + files[::len(files) // 200]
        pad = padding()
        levels = (['-O2', '--debug'], ['-O0', '--wasm-names'], ['-O1'])

        def one(item):
            i, path = item
            text = path.read_text(errors='surrogateescape').encode(errors='surrogateescape').decode(errors='replace') + pad
            flags = levels[i % len(levels)] if i >= len(known) else levels[0]
            single = self.compile_padded(str(i), text, 1, *flags)
            return path, flags, single, self.compile_padded(str(i), text, 4, *flags)

        compiled = 0
        with ThreadPoolExecutor(2) as pool:
            for path, flags, single, several in pool.map(one, enumerate(chosen)):
                compiled += single[2] is not None
                with self.subTest(program=str(path.relative_to(fixtures)), flags=flags):
                    self.assertEqual(single[:2], several[:2])
                    self.assertTrue(single[2] == several[2], 'the output differs from one job')
        self.assertGreater(compiled, len(chosen) // 3)

    def test_messages(self):
        """Warnings come once per place, in the order of one thread, also from generic functions and their
        instances. A mistake, or a global whose place depends on the order of functions, is no different."""
        text = '''import std;
fn twice<T>(x: T) -> i64 { let y = 3 as i64; return y * 2; }
fn first(x: i64) -> i64 { let y = x as i64; return y + twice(x); }
fn second(x: i64) -> i64 { let y = x as i64; return y + twice(x as f64) + twice(true); }
var saved: u8[:]; var backing: u8[4] = [17, 34, 51, 68];
fn scan() -> i64 { let view = saved; return view.len; }
fn choose() { saved = backing[..]; }
fn main() { choose(); print(second(2), " ", first(1), " ", scan()); }
'''
        for name, change in (('fine', ('', '')), ('unknown', ('y + twice(x);', 'y + twce(x);')), ('type', ('view.len;', 'view;'))):
            changed = text.replace(*change) if change[0] else text
            single = self.compile_padded(name, changed + padding(), 1, '-O2')
            self.assertEqual(single[0] == 0, name == 'fine', single[1])
            if name == 'fine':
                self.assertGreater(single[1].count(b'warning'), 1, single[1])
            for jobs in (2, 4, 4, 4, 8):
                with self.subTest(program=name, jobs=jobs):
                    self.assertEqual(single, self.compile_padded(name, changed + padding(), jobs, '-O2'))

    def test_functions_that_need_others(self):
        """Programs whose functions depend on more than what they name: a format function of the program, defers,
        a return from an active function and literals that decide a parameter's type."""
        text = '''import std;
struct Point { x: i64, y: i64 }
fn format(out: u8[>..]&, p: Point) { format(out, "<", p.x, ",", p.y, ">"); }
fn show(p: Point) { print(p); }
fn shown(p: Point) -> i64 { let s = str(p, p); return s.len; }
fn closing(log: i64[>..]&, n: i64) -> i64 { defer log.push(n); if n > 2 { return n; } defer log.push(-n); return log.len; }
fn outer(run: fn(i64)) -> i64 { run(3); return 1; }
fn leave(n: i64) { if n > 2 { return n * 2 from outer; } }
fn widest(a, b) { return if a > b { a } else { b }; }
fn main() {
    show(Point { 1, 2 }); var log: i64[>..] = [];
    print(shown(Point { 3, 4 }), " ", closing(log, 1), " ", closing(log, 5), " ", log[..], " ", outer(leave), " ", widest(1, 2.5));
}
'''
        single = self.compile_padded('needs', text + padding(), 1, '-O2')
        self.assertEqual(single[0], 0, single[1])
        for jobs in (2, 4, 4, 4, 8):
            with self.subTest(jobs=jobs):
                self.assertEqual(single, self.compile_padded('needs', text + padding(), jobs, '-O2'))

    def test_region_profile(self):
        """A profile still counts when threads leave the check to one: the function that returns from another makes them."""
        text = '''import std;
fn outer(run: fn(i64)) -> i64 { run(3); return 1; }
fn leave(n: i64) { if n > 2 { return n * 2 from outer; } }
fn main() {
    var a: i64[>..] = []; var b: i64[>..] = []; var c: i64[>..] = [];
    for i in 2500 { b.push(i); a.push(outer(leave)); c.push(a[i] + b[i]); }
    print(len(a), " ", len(b), " ", c[..3]);
}
'''
        profile = self.dir / 'padded.profile'
        profile.write_text('0 20000\n1 2000000\n2 20000\n')
        flags = ['-O2', '--wasm-initial-pages', '1', '--wasm-max-pages', '96']
        plain = self.compile_padded('profiled', text + padding(), 1, *flags)
        flags += ['--wasm-region-profile', profile]
        single = self.compile_padded('profiled', text + padding(), 1, *flags)
        self.assertEqual(single[0], 0, single[1])
        self.assertNotEqual(plain, single)
        for jobs in (2, 4):
            with self.subTest(jobs=jobs):
                self.assertEqual(single, self.compile_padded('profiled', text + padding(), jobs, *flags))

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
