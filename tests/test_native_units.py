#!/usr/bin/env python3
"""Native C built as several units, or beside a cached runtime unit, runs as
the single translation unit does (native/units.h)."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "scripts/goose_wasm.py"
GOOSE = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = None
# Shared globals, a queue and workers, so units share state, queues and
# worker entry points.
THREADS = """
struct Job { n: i64 }
var total = 0;
var log: u8[>..] = [];
reusable var pool: i64[>..] = [];

fn note(n: i64) { total += n; if n % 50 == 0 { log.push('x'); } }
fn slot(n: i64) -> i64 { return pool.alloc_index(n); }

thread_fn producer(from: i64, count: i64) {
    total = 1000;
    for n in count { qput(Job { n: from * 100 + n }); }
}

fn main() {
    var ids: i64[>..] = [];
    for p in 3 { ids.push(thread_spawn(producer, p, 40)); }
    var got = 0;
    while got < 120 {
        let j, ok = qget<Job>(1);
        if ok { got++; note(j.n); }
    }
    for id in ids { thread_wait(id); }
    print(got, " ", total, " ", log, " ", slot(7), " ", pool.len);
}
"""

# Messages whose elements are plain bytes, padded structs and arrays with a
# variable part: the first kinds are copied whole.
MESSAGES = """
import std;
struct Point { tag: u8, x: f64, flag: bool }
struct Bytes { id: i32, data: u8[>..] }
struct Points { id: i32, data: Point[>..] }
struct Pairs { id: i32, data: i64[2][>..] }
struct Limited { id: i32, data: i16[..5], after: u8 }
struct Names { id: i32, data: Small[>..] }
struct Small { n: i32[..3] }

fn main() {
    for size in [0, 1, 7, 300, 4099] {
        var bytes = Bytes { id: 1, data: [] };
        var points = Points { id: 2, data: [] };
        var pairs = Pairs { id: 3, data: [] };
        var names = Names { id: 4, data: [] };
        for i in size {
            bytes.data.push((i * 7 & 255) as! u8);
            points.data.push(Point { tag: (i & 255) as! u8, x: i * 0.5, flag: i % 3 == 0 });
            pairs.data.push([i & 127, i * -5]);
            var n: i32[..3] = []; for k in i % 4 { n.push((i + k) as! i32); }
            names.data.push(Small { copy(n) });
        }
        var limited = Limited { id: 5, data: [], after: 9 };
        for i in size % 6 { limited.data.push((i - 2) as! i16); }
        for round in 2 {
            assert(qput(copy(bytes))); assert(qput(copy(points))); assert(qput(copy(pairs)));
            assert(qput(copy(names))); assert(qput(copy(limited)));
        }
        for round in 2 {
            let b = qget<Bytes>(); let p = qget<Points>(); let q = qget<Pairs>(); let s = qget<Names>(); let l = qget<Limited>();
            assert(b.id == 1 && p.id == 2 && q.id == 3 && s.id == 4 && l.id == 5 && l.after == 9);
            assert(b.data.len == size && p.data.len == size && q.data.len == size && s.data.len == size && l.data.len == size % 6);
            var sum = 0;
            for i in size {
                assert(b.data[i] == (i * 7 & 255));
                assert(p.data[i].tag == (i & 255) && p.data[i].x == i * 0.5 && p.data[i].flag == (i % 3 == 0));
                assert(q.data[i][0] == (i & 127) && q.data[i][1] == i * -5);
                assert(s.data[i].n.len == i % 4); for v in s.data[i].n { sum += v; }
            }
            for v in l.data { sum += v; }
            print(size, " ", sum);
        }
    }
}
"""


class NativeUnits(unittest.TestCase):
    def test_package_sidecar_header_and_scoped_c_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "main.goose"
            src.write_text('extern fn twice(x: i32) -> i32; extern fn offset() -> i32; '
                           'fn main() { print(twice(7) + offset()); }')
            (work / "adapter.h").write_text(
                '#ifdef PKG_OFFSET\n#error leaked package compiler flags\n#endif\n'
                'static inline int32_t twice(int32_t x) { return x * 2; }\n')
            (work / "offset.c").write_text('int offset(void) { return PKG_OFFSET; }\n')
            cfg = work / "main.build"
            cfg.write_text('c_headers = ["adapter.h"]; c_sources = ["offset.c"]; '
                           'c_defines = ["PKG_OFFSET=11"];')
            for jobs in (1, 3):
                with self.subTest(jobs=jobs):
                    out = work / "program"
                    cmd = [sys.executable, ROOT / "scripts/goose_wasm.py", "build", src,
                           "--backend", "native", "--build-file", cfg, "--jobs", str(jobs),
                           "--goose", GOOSE, "--stdlib", ROOT / "stdlib", "-o", out]
                    build = subprocess.run(cmd, capture_output=True, text=True)
                    self.assertEqual(build.returncode, 0, build.stderr)
                    self.assertEqual(subprocess.check_output([out], text=True), "25\n")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)
        (self.work / "threads.goose").write_text(THREADS)

    def build(self, source, name, *extra):
        stats = self.work / (name + ".json")
        command = [sys.executable, DRIVER, "build", source, "--backend", "native", "--goose", GOOSE,
                   "-o", self.work / name, "--stats", stats, "--cache-dir", self.work / "cache", *extra]
        if STDLIB is not None:
            command += ["--stdlib", STDLIB]
        result = subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=600)
        self.assertEqual(result.returncode, 0, result.stderr)
        run = subprocess.run([str(self.work / name)], capture_output=True, text=True, timeout=60)
        return json.loads(stats.read_text()), (run.returncode, run.stdout)

    def test_queued_arrays_keep_every_element(self):
        source = self.work / "messages.goose"
        source.write_text(MESSAGES)
        _, result = self.build(source, "messages", "--jobs", "1")
        self.assertEqual(result, (0, '0 0\n0 0\n1 -2\n1 -2\n7 34\n7 34\n300 67950\n300 67950\n4099 12601348\n4099 12601348\n'))

    def test_units_match_one_translation_unit(self):
        for source in (self.work / "threads.goose", ROOT / "examples/functions.goose", ROOT / "examples/vm.goose",
                       ROOT / "examples/tour.goose"):
            with self.subTest(source=source.name):
                whole, expected = self.build(source, "whole", "--jobs", "1")
                self.assertEqual((whole["native_units"], whole["runtime_unit"]), (1, "embedded"))
                self.assertEqual(expected[0], 0, expected)
                for jobs in ("2", "3", "auto"):
                    stats, result = self.build(source, "units-" + jobs, "--jobs", jobs)
                    self.assertEqual(result, expected, jobs)
                    self.assertIn(stats["runtime_unit"], ("compiled", "cached"))
                    if jobs != "auto":
                        self.assertEqual(stats["native_units"], int(jobs))

    def test_runtime_unit_is_cached(self):
        first, expected = self.build(ROOT / "examples/squares.goose", "first")
        second, result = self.build(ROOT / "examples/squares.goose", "second")
        self.assertEqual((first["native_units"], first["runtime_unit"]), (1, "compiled"))
        self.assertEqual((second["native_units"], second["runtime_unit"]), (1, "cached"))
        self.assertEqual(result, expected)
        self.assertEqual(len(list((self.work / "cache").glob("*.o"))), 1)
        # Uncached, a small program compiles whole; asked for units, it compiles the runtime unit too.
        third, result = self.build(ROOT / "examples/squares.goose", "third", "--no-cache")
        self.assertEqual((third["native_units"], third["runtime_unit"]), (1, "embedded"))
        self.assertEqual(result, expected)
        fourth, result = self.build(ROOT / "examples/squares.goose", "fourth", "--no-cache", "--jobs", "2")
        self.assertEqual((fourth["native_units"], fourth["runtime_unit"]), (2, "compiled"))
        self.assertEqual(result, expected)
        self.assertEqual(len(list((self.work / "cache").glob("*.o"))), 1)

    def test_dead_preamble_helpers_are_pruned(self):
        src = self.work / "pruned.goose"
        src.write_text("""
struct Big { a: i64, b: i64, c: i64, d: i64, e: i64, f: i64, g: i64, h: i64, i: i64 }
struct Small { x: i64, y: i64 }
enum Kind { A { v: i64 }, B { s: Small } }

fn sum_big(v: const Big&) -> i64 {
    return v.a + v.b + v.c + v.d + v.e + v.f + v.g + v.h + v.i;
}

fn main() {
    let b = Big { a: 1, b: 2, c: 3, d: 4, e: 5, f: 6, g: 7, h: 8, i: 9 };
    let k: Kind = Kind.B { s: Small { x: 10, y: 20 } };
    let extra = match k { A a => a.v, B b => b.s.x + b.s.y };
    // Adversarial literals naming nonexistent/unused helpers must not break C compilation.
    let marker = "g_image_size_0 g_self_skip_1 g_publish_channels_2 g_physical_load_3 g_load_999999";
    print(sum_big(b) + extra + marker.len);
}
""")
        c1 = self.work / "pruned-j1.c"
        c4 = self.work / "pruned-j4.c"
        stdlib = STDLIB if STDLIB is not None else ROOT / "stdlib"
        for out_c, jobs in ((c1, "1"), (c4, "4")):
            cmd = [str(GOOSE), str(src), "--stdlib", str(stdlib), "--target", "native", "-O2", "--jobs", jobs, "-o", str(out_c)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            self.assertEqual(res.returncode, 0, res.stderr)
        text = c1.read_text()
        self.assertEqual(text, c4.read_text(), "emitted C must be bit-identical across --jobs")
        for forbidden in ("g_image_size_", "g_image_skip_", "g_image_write_", "g_image_unpack_",
                          "g_image_read_", "g_equal_", "g_nested_", "g_publish_", "g_publish_channels_"):
            self.assertNotIn(forbidden, text, f"unused helper {forbidden} leaked into C preamble")
        _, whole = self.build(src, "pruned-whole", "--jobs", "1")
        _, split = self.build(src, "pruned-split", "--jobs", "3")
        self.assertEqual(whole, (0, "156\n"))
        self.assertEqual(split, whole)

    def test_demanded_preamble_helpers_transitive_and_threads(self):
        src = self.work / "demanded.goose"
        src.write_text("""
struct Leaf { n: i64, tag: u8[>..] }
struct Big { a: i64, b: i64, c: i64, d: i64, e: i64, f: i64, g: i64, h: i64, i: i64, leaf: Leaf }
enum Boxed { Empty, Full { leaf: Leaf } }
struct Pack { x: i32, y: i32 }

fn make_pair(n: i64) -> u8[>..], i64[>..] {
    var s: u8[>..] = []; s.append("ok");
    var a: i64[>..] = []; a.push(n); a.push(n + 1);
    return s, a;
}

fn main() {
    var l1 = Leaf { n: 7, tag: [] }; l1.tag.append("hi");
    var l2 = Leaf { n: 7, tag: [] }; l2.tag.append("hi");
    let b1 = Big { a: 1, b: 2, c: 3, d: 4, e: 5, f: 6, g: 7, h: 8, i: 9, leaf: copy(l1) };
    let b2 = Big { a: 1, b: 2, c: 3, d: 4, e: 5, f: 6, g: 7, h: 8, i: 9, leaf: copy(l2) };
    let eq_big = b1 == b2;
    var bx = Boxed.Full { leaf: copy(l1) };
    let s, arr = make_pair(4);
    let packs: Pack[2] = [Pack { x: 3, y: 5 }, Pack { x: 8, y: 13 }];
    let raw = packs.to_bytes();
    let decoded, ok = from_bytes<Pack[>..]>(raw);
    print(eq_big, "|", b1.leaf, "|", bx, "|", s, "|", arr, "|", ok, "|", decoded.len, "|", decoded[1].y);
}
""")
        _, whole = self.build(src, "demanded-whole", "--jobs", "1")
        _, split = self.build(src, "demanded-split", "--jobs", "3")
        self.assertEqual(whole, (0, 'true|Leaf { 7, "hi" }|Full { Leaf { 7, "hi" } }|ok|[4, 5]|true|2|13\n'))
        self.assertEqual(split, whole)

    def test_dead_preamble_parallel_emit_determinism(self):
        # >= 32 reachable functions engages parallel_emit (gp_cgen_dispatch +
        # worker-side helper scanning + zero-copy bucket assembly).
        src = self.work / "parallel_pruned.goose"
        fns = []
        calls = []
        for i in range(40):
            fns.append(
                f"fn work_{i}(s: const Small&, n: i64) -> i64 {{\n"
                f"    let k: Kind = if (n + {i}) % 2 == 0 {{ Kind.A {{ v: s.x + {i} }} }} else {{ Kind.B {{ s: Small {{ x: s.x, y: s.y + {i} }} }} }};\n"
                f"    return match k {{ A a => a.v, B b => b.s.x + b.s.y }};\n"
                f"}}\n"
            )
            calls.append(f"    total += work_{i}(s, total);")
        src.write_text(
            "struct Small { x: i64, y: i64 }\n"
            "struct UnusedBig { a: i64, b: i64, c: i64, d: i64, e: i64, f: i64, g: i64, h: i64, i: i64 }\n"
            "enum Kind { A { v: i64 }, B { s: Small } }\n\n"
            + "\n".join(fns)
            + "\nfn main() {\n"
            + "    let s = Small { x: 2, y: 5 };\n"
            + "    var total = 0;\n"
            + "\n".join(calls)
            + "\n    print(total);\n"
            + "}\n"
        )
        c1 = self.work / "par-j1.c"
        c4 = self.work / "par-j4.c"
        stdlib = STDLIB if STDLIB is not None else ROOT / "stdlib"
        for out_c, jobs in ((c1, "1"), (c4, "4")):
            cmd = [str(GOOSE), str(src), "--stdlib", str(stdlib), "--target", "c", "-O0", "--jobs", jobs, "-o", str(out_c)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            self.assertEqual(res.returncode, 0, res.stderr)
        text = c1.read_text()
        self.assertEqual(text, c4.read_text(), "parallel_emit C output must be bit-identical across --jobs 1 and --jobs 4")
        for forbidden in ("g_image_size_", "g_equal_", "g_nested_", "g_publish_", "g_publish_channels_"):
            self.assertNotIn(forbidden, text, f"unused helper {forbidden} leaked under parallel_emit")
        _, whole = self.build(src, "par-whole", "--jobs", "1")
        _, split = self.build(src, "par-split", "--jobs", "4")
        self.assertEqual(whole[0], 0)
        self.assertEqual(split, whole)

    def test_const_scalar_arrays_and_chunked_init(self):
        # Verify constant scalar arrays emit static const g_ca tables (including
        # negative integers, u64.max, and signed -0.0 f64), empty global arrays
        # skip redundant init, and large global tables split into g_init_chunk_*.
        src = self.work / "const_and_chunks.goose"
        globals_src = [
            "var empty_g: i64[>..] = [];",
            "let big_u64: u64[6] = [0, 1, 42, 1000000000000, 9223372036854775808, 18446744073709551615];",
            "let neg_i32: i32[6] = [-2147483648, -1, 0, 1, 7, 2147483647];",
            "let flts: f64[5] = [-0.0, 0.0, -1.5, 3.25, 1e100];",
        ]
        # Add enough non-const struct globals to cross the 24 KB g_init_chunk threshold.
        globals_src.append("struct Pair { a: i64, b: i64 }")
        for i in range(180):
            globals_src.append(f"var p_{i}: Pair[4] = [Pair {{ a: {i}, b: {i + 1} }}, Pair {{ a: {i + 2}, b: {i + 3} }}, Pair {{ a: {i + 4}, b: {i + 5} }}, Pair {{ a: {i + 6}, b: {i + 7} }}];")
        src.write_text(
            "\n".join(globals_src)
            + "\nfn main() {\n"
            + "    empty_g.push(99);\n"
            + '    print(empty_g[0], "|", big_u64[5], "|", neg_i32[0], "|", 1.0 / flts[0], "|", flts[2], "|", p_0[0].a, "|", p_179[3].b);\n'
            + "}\n"
        )
        stdlib = STDLIB if STDLIB is not None else ROOT / "stdlib"
        c_out = self.work / "const_and_chunks.c"
        res = subprocess.run([str(GOOSE), str(src), "--stdlib", str(stdlib), "--compiler", "classic", "--target", "c", "-O0", "-o", str(c_out)],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        text = c_out.read_text()
        self.assertIn("g_ca", text, "constant scalar arrays should emit static const g_ca tables")
        self.assertIn("g_init_chunk_0", text, "large global init should split into g_init_chunk_* functions")
        self.assertIn("#if !defined(__OPTIMIZE__) && defined(GS_INLINE)", text)
        _, whole = self.build(src, "chunks-whole", "--jobs", "1")
        _, split = self.build(src, "chunks-split", "--jobs", "3")
        self.assertEqual(whole, (0, "99|18446744073709551615|-2147483648|-inf|-1.5|0|186\n"))
        self.assertEqual(split, whole)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goose", type=Path, default=GOOSE)
    parser.add_argument("--stdlib", type=Path)
    args, remaining = parser.parse_known_args()
    GOOSE, STDLIB = args.goose.resolve(), args.stdlib
    unittest.main(argv=[sys.argv[0], *remaining])
