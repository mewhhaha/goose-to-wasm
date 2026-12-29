#!/usr/bin/env python3
"""Tests for --wasm-word-views: arrays named X_in_Y that show the words of another array as values."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_wasm_sparse_stacks import COMPILER, NODE_RUNNER, RUST_HOST, compile_wasm, find_wasmtime_python, run_on_engine

FLAGS = ["--wasm-memory64", "--wasm-sparse-stacks", "--wasm-stack-reserve", "256M", "--wasm-word-views"]

PRELUDE = """import std;
struct Point { x: i64 = 0, y: i32 = 0, small: u32 = 0 }
struct Line { from: Point, to: Point }
var words: u32[>..] = [];
var u64_in_words: u64[>..] = [];
var u8_in_words: u8[>..] = [];
var f64_in_words: f64[>..] = [];
var Point_in_words: Point[>..] = [];
var Line_in_words: Line[>..] = [];
var names: u8[>..] = [];
var others: u8[>..] = [];
var numbers: i64[>..] = [];
"""

PROGRAMS = {
    "values": (
        """
fn main() {
    words.resize(64, 0);
    for i in words.len { if words[i] != 0 { print("not zero"); } }
    u64_in_words[2] = 0x1122334455667788;
    print(words[2] as i64, " ", words[3] as i64, " ", u8_in_words[2] as i64);
    Point_in_words[8] = Point { x: -5, y: 7, small: 200 };
    print(words[8] as i64, " ", words[10] as i64, " ", Point_in_words[8].small as i64);
    var at = 20;
    Line_in_words[at] = Line { from: Point_in_words[8], to: Point { x: 1, y: 2, small: 3 } };
    at += 4;
    Point_in_words[at].y += 40;
    print(Line_in_words[20].from.x, " ", Line_in_words[20].to.y as i64, " ", Point_in_words[at].x);
    f64_in_words[40] = 1.5;
    f64_in_words[40] *= 3.0;
    print(f64_in_words[40], " ", words[41] as i64);
}
""",
        ["1432778632 287454020 136", "4294967291 7 200", "-5 42 1", "4.5 1074921472"],
    ),
    # Growing the words does not move them, and other arrays keep their own places.
    "growth": (
        """
fn main() {
    words.resize(4, 0);
    Point_in_words[0] = Point { x: 9, y: 8, small: 7 };
    for i in 1000 { names.push((i % 256) as! u8); numbers.push(i); }
    let start = words.len;
    words.resize(300000, 0);
    var sum: i64 = 0;
    for i in start..words.len { sum += words[i]; }
    u64_in_words[299998] = 77;
    var last: i64 = 0;
    for i in 1000 { last += names[i] as i64 + numbers[i]; }
    print(sum, " ", Point_in_words[0].x + Point_in_words[0].y as i64, " ", words[299998] as i64, " ", last);
}
""",
        ["0 17 77 624216"],
    ),
    # The byte array that is used most has the low place, and the words have one of their own. Bytes that are read together
    # become one load.
    "text": (
        """
fn word(at: i64) -> u32 {
    return (names[at] as u32) | ((names[at + 1] as u32) << 8) | ((names[at + 2] as u32) << 16) | ((names[at + 3] as u32) << 24);
}
fn head() -> u32 {
    return (names[0] as u32) | ((names[1] as u32) << 8) | ((names[2] as u32) << 16) | ((names[3] as u32) << 24);
}
fn main() {
    words.resize(64, 0);
    for i in 100000 { names.push((i % 251) as! u8); }
    others.push(9);
    words.resize(100000, 0);
    u64_in_words[99990] = 5;
    names[3] = 77;
    var sum: i64 = 0;
    for i in names.len - 3 { sum += word(i); }
    print(head() as i64, " ", word(2) as i64, " ", word(99996) as i64, " ", sum);
    print(others[0] as i64, " ", words[99990] as i64, " ", names.len, " ", names[99999] as i64);
}
""",
        ["1291976960 84167938 1701077858 210410811789199", "9 5 100000 101"],
    ),
}


def engines() -> list[str]:
    found = []
    if RUST_HOST.is_file():
        found.append("wasmtime")
    if find_wasmtime_python() is not None:
        found.append("py-wasmtime")
    if NODE_RUNNER.is_file():
        found.append("v8")
    return found


class WordViews(unittest.TestCase):
    def build(self, source: str, flags: list[str], opt: str = "-O2", prelude: str = PRELUDE):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "main.goose"
        path.write_text(prelude + source)
        wasm = path.with_suffix(".wasm")
        return compile_wasm(COMPILER, path, wasm, flags, opt), wasm

    def test_programs(self):
        for name, (source, lines) in PROGRAMS.items():
            for extra in [], ["--unsafe-no-index-checks"]:
                done, wasm = self.build(source, FLAGS + extra)
                self.assertEqual(done.returncode, 0, done.stderr)
                for engine in engines():
                    with self.subTest(program=name, engine=engine, extra=extra):
                        ran = run_on_engine(engine, wasm)
                        self.assertEqual((ran.returncode, ran.stdout.split("\n")[:-1]), (0, lines), ran.stderr)

    def test_an_index_past_the_words_fails(self):
        done, wasm = self.build("fn main() { words.resize(4, 0); var i = words.len; u64_in_words[i] = 1; print(\"no\"); }", FLAGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        for engine in engines():
            ran = run_on_engine(engine, wasm)
            self.assertNotEqual(ran.returncode, 0)
            self.assertNotIn("no\n", ran.stdout)

    def test_only_the_word_region_grows(self):
        # The final store would overlap the following global at its old address.
        source = """
fn main() {
    names.push(11);
    others.push(22);
    numbers.push(33);
    words.resize(67108866, 0);
    u64_in_words[67108864] = 77;
    print(words[67108864] as i64, " ", names[0] as i64, " ", others[0] as i64, " ", numbers[0]);
}
"""
        done, wasm = self.build(source, FLAGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        cache = ["--cache-dir", str(wasm.parent / "cache")]
        for extra in [[], ["--wasm-word-reserve", "512M"], ["--wasm-word-reserve=512M"], []]:
            done = compile_wasm(COMPILER, wasm.with_suffix(".goose"), wasm, FLAGS + cache + extra)
            self.assertEqual(done.returncode, 0, done.stderr)
            for engine in engines():
                with self.subTest(engine=engine, extra=extra):
                    ran = run_on_engine(engine, wasm)
                    if extra:
                        self.assertEqual((ran.returncode, ran.stdout), (0, "77 11 22 33\n"), ran.stderr)
                    else:
                        self.assertNotEqual(ran.returncode, 0)
                        self.assertIn("data stack overflow", ran.stdout + ran.stderr)

    def test_aligned_first_region_does_not_overlap_the_next(self):
        # 192 MiB of data + a 64 MiB stack fit in 257 MiB. Rounding
        # region 0 up to 258 MiB puts names[256 MiB] at 514 MiB, where
        # the words would start if we used the unrounded stack limit.
        source = """
var big: u8[201326592];
var words: u32[>..] = [];
var u64_in_words: u64[>..] = [];
var names: u8[>..] = [];
fn main() {
    big[201326591] = 7;
    words.resize(8, 0);
    u64_in_words[0] = 77;
    names.resize(268435457, 0);
    names[268435456] = 11;
    print(big[201326591] as i64, " ", u64_in_words[0] as i64, " ", names[268435456] as i64);
}
"""
        for extra in [], ["--wasm-word-reserve", "512M"]:
            done, wasm = self.build(source, FLAGS[:-2] + ["257M", "--wasm-word-views"] + extra, prelude="")
            self.assertEqual(done.returncode, 0, done.stderr)
            for engine in engines():
                with self.subTest(engine=engine, extra=extra):
                    ran = run_on_engine(engine, wasm)
                    self.assertEqual((ran.returncode, ran.stdout), (0, "7 77 11\n"), ran.stderr)

    def test_small_stride_with_separate_words(self):
        source = """
fn main() {
    names.push(11);
    others.push(22);
    words.resize(33554434, 0);
    u64_in_words[33554432] = 77;
    print(words[33554432] as i64, " ", names[0] as i64, " ", others[0] as i64);
}
"""
        flags = FLAGS[:-2] + ["128M", "--wasm-word-views", "--wasm-word-reserve", "3G"]
        done, wasm = self.build(source, flags)
        self.assertEqual(done.returncode, 0, done.stderr)
        for engine in engines():
            with self.subTest(engine=engine):
                ran = run_on_engine(engine, wasm)
                self.assertEqual((ran.returncode, ran.stdout), (0, "77 11 22\n"), ran.stderr)

    def test_words_in_region_zero(self):
        source = """
import std;
var words: u32[>..] = [];
var u64_in_words: u64[>..] = [];
var numbers: i64[>..] = [];
fn main() {
    numbers.push(42);
    words.resize(100663298, 0);
    u64_in_words[100663296] = 77;
    print(words[100663296] as i64, " ", numbers[0]);
}
"""
        done, wasm = self.build(source, FLAGS + ["--wasm-word-reserve", "512M"], prelude="")
        self.assertEqual(done.returncode, 0, done.stderr)
        for engine in engines():
            with self.subTest(engine=engine):
                ran = run_on_engine(engine, wasm)
                self.assertEqual((ran.returncode, ran.stdout), (0, "77 42\n"), ran.stderr)

    def test_reserve_without_views_and_page_rounding(self):
        source = "fn main() { words.push(3); print(words[0]); }"
        done, wasm = self.build(source, FLAGS, prelude="import std; var words: u32[>..] = [];\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        default = wasm.read_bytes()
        done = compile_wasm(COMPILER, wasm.with_suffix(".goose"), wasm, FLAGS + ["--wasm-word-reserve", "512M"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(wasm.read_bytes(), default)

        source = "fn main() { words.resize(2, 0); u64_in_words[0] = 7; }"
        done, wasm = self.build(source, FLAGS + ["--wasm-word-reserve=512M"])
        self.assertEqual(done.returncode, 0, done.stderr)
        rounded = wasm.read_bytes()
        done = compile_wasm(COMPILER, wasm.with_suffix(".goose"), wasm,
                            FLAGS + ["--wasm-word-reserve", str(512 * 1024**2 - 1)])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(wasm.read_bytes(), rounded)

    def test_word_reserve_errors(self):
        source = "fn main() { words.resize(2, 0); u64_in_words[0] = 7; }"
        for flags, message in [
            (FLAGS[:-2] + ["128M", "--wasm-word-views"], "at least 256M"),
            (FLAGS[:-2] + ["127M", "--wasm-word-views", "--wasm-word-reserve=3G"], "128M"),
            (FLAGS[:-1] + ["--wasm-word-reserve=1G"], "requires --wasm-word-views"),
            (FLAGS + ["--wasm-stack-reserve", "1G", "--wasm-word-reserve", "512M"], "at least --wasm-stack-reserve"),
            (FLAGS + ["--wasm-word-reserve=8K"], "takes a size"),
            (FLAGS + ["--wasm-word-reserve", "256T"], "exceed 2^48"),
        ]:
            with self.subTest(flags=flags):
                done, _ = self.build(source, flags)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(message, done.stdout + done.stderr)

    def test_names_mean_nothing_without_the_flag(self):
        done, wasm = self.build("fn main() { u64_in_words.push(3); print(u64_in_words[0] as i64, \" \", words.len); }", FLAGS[:-1])
        self.assertEqual(done.returncode, 0, done.stderr)
        for engine in engines():
            self.assertEqual(run_on_engine(engine, wasm).stdout, "3 0\n")

    def test_errors(self):
        done, _ = self.build("fn main() { words.resize(4, 0); print(words.len); }", ["--wasm-memory64", "--wasm-word-views"])
        self.assertIn("--wasm-word-views needs", done.stdout + done.stderr)
        done, _ = self.build("fn main() { words.resize(4, 0); u64_in_words.push(1); }", FLAGS)
        self.assertIn("a view of a word array can only be indexed", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
