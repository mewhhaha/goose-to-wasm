#!/usr/bin/env python3
"""Qualify loops without index bindings across source changes and exits."""
import argparse
import re
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goose_stats


class LoopOrdinals(unittest.TestCase):
    setUp = goose_stats.Compile.setUp
    compile = goose_stats.Compile.compile
    native = goose_stats.Compile.native

    def qualify(self, source, expected):
        for level in (0, 2):
            for debug in (False, True):
                path, _ = self.compile(level, debug=debug, text=source)
                self.assertEqual(self.native(self.work / "main.goose", level), expected)
                for engine, command in (
                    ("v8", [goose_stats.NODE, str(goose_stats.ROOT / "scripts/run_wasm.mjs"), str(path)]),
                    ("wasmtime", [sys.executable, str(goose_stats.ROOT / "scripts/run_wasmtime.py"), str(path)]),
                ):
                    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                    with self.subTest(level=level, debug=debug, engine=engine):
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertEqual(result.stdout, expected)

    def test_varint_growth_and_rebinding_survive_continue(self):
        self.qualify('''fn main() {
    var grown:varint[>..]=[1,64];
    for value in grown {
        print(value);
        if value==1 { grown.push(-65); continue; }
        if value==64 { grown.push(8192); continue; }
    }
    print(grown);
    var first:varint[]=[1,64,-65,8192];
    var second:varint[]=[-8193,2,300,4];
    var view:varint[:]=first[..];
    for value in view {
        print(value);
        if value==1 { view=second[..]; continue; }
        if value==300 { view=first[..]; continue; }
    }
}''', "1\n64\n-65\n8192\n[1, 64, -65, 8192]\n1\n2\n300\n8192\n")

    def test_varint_cursor_exits_and_slice_rebinding(self):
        self.qualify('''recursive fn scan(xs: const varint[:]) -> i64 {
    var total: i64 = 0;
    for &v, i in xs {
        if i == 1 { continue; }
        if v == 8192 { break; }
        total = total * 17 + v;
    }
    return total;
}
fn main() {
    var xs: varint[>..] = [1, 64, -65, 8192];
    var empty: varint[>..] = [];
    print(scan(xs), " ", scan(empty));
    var second: varint[>..] = [-8193, 2, 300, 4];
    var view: const varint[:] = xs[..];
    var sum: i64 = 0;
    for v, i in view {
        if i == 0 { view = second[..]; continue; }
        sum += v;
    }
    print(sum);
}''', "-48 0\n306\n")

    def test_unchecked_local_alias_replays_changed_prefix(self):
        fixture = goose_stats.ROOT / "tests/fixtures/varint_cursor_alias.goose"
        for wide in (False, True):
            module = self.work / "alias.wasm"
            # It writes through `as!`, which gosling refuses.
            compile_command = [goose_stats.GOOSE, fixture, "--compiler", "classic", "--target", "wasm-direct", "-O2", "-o", module]
            if wide:
                compile_command.append("--wasm-memory64")
            subprocess.run(compile_command, check=True, capture_output=True, timeout=30)
            for runner in ([goose_stats.NODE, goose_stats.ROOT / "scripts/run_wasm.mjs"],
                           [sys.executable, goose_stats.ROOT / "scripts/run_wasmtime.py"]):
                with self.subTest(wide=wide, engine=runner[0]):
                    output = subprocess.check_output([*runner, module], text=True, timeout=30)
                    self.assertEqual(output, "7\n")

    def test_array_headers_reload_after_later_values_and_defers(self):
        # Each loop reads a length that a write outside the first value or
        # in deferred code changes. An early header load printed 1224 or 1.
        self.qualify('''fn two(b: i64[>..<]&) -> i64, i64 { return 1, b.pop(); }
fn results(b: i64[>..<]&) -> i64 {
    var t = 0;
    for i in 0..3 { t += b.len * 100; let x, y = two(b); t += x + y; }
    return t;
}
fn bindings(b: i64[>..<]&) -> i64 {
    var t = 0;
    for i in 0..3 { t += b.len * 100; let x, y = 1, b.pop(); t += x + y; }
    return t;
}
fn deferred(a: i64[>..]&) -> i64 {
    var t = 0;
    defer print(a.len);
    defer a.push(1);
    for i in 0..3 { t += a.len; if i == 2 { return t; } }
    return t;
}
fn main() {
    var a: i64[>..<] = [5, 6, 7, 8]; print(results(a));
    var b: i64[>..<] = [5, 6, 7, 8]; print(bindings(b));
    var c: i64[>..] = [1]; print(deferred(c));
}''', "924\n924\n2\n3\n")

    def test_each_copy_of_a_deferred_loop_has_its_own_locals(self):
        # Both exits emit the deferred body. The second copy shared a local
        # with live values, so its loop ran once and printed 5, or not at all.
        self.qualify('''fn outer(n: i64) -> i64 {
    var t = 1;
    defer { for v in 0..n { t += n; } print(t); }
    if t % 2 == 0 { return t; }
    var w = 0;
    return t + w;
}
fn inner(a: i64[:]) -> i64 {
    var t = 1;
    { defer { var v = 0; while v < a.len { t += a.len; v += 1; } } t += a.len; if t % 2 == 1 { return t; } }
    return t;
}
fn main() { print(outer(4)); let x = [1, 2, 3]; print(inner(x[..])); }''', "17\n1\n13\n")

    def test_byref_binding_and_owned_locals_survive_continue_and_return(self):
        self.qualify('''recursive fn visit(values:i64[:])->i64 {
    for &value in values {
        let temporary:i64[>..]=[value,value+1];
        if value==2 { value=20; continue; }
        if value==4 { return temporary[1]; }
        value+=temporary[1];
    }
    return -1;
}
fn main() {
    var values=[1,2,3,4];
    print(visit(values[..])," ",values);
    print(visit(values[..])," ",values);
}''', "5 [3, 20, 7, 4]\n5 [7, 41, 15, 4]\n")

    def test_native_row_prefix_checks_scale_with_the_run(self):
        fixture = goose_stats.ROOT / "tests/fixtures/native_row_scans.goose"
        expected = "12 129\n8228\n43 4 2\n0\n18 4\n"
        c = self.work / "rows.c"
        exe = self.work / "rows"
        for level in (0, 2):
            with self.subTest(level=level):
                subprocess.run([goose_stats.GOOSE, fixture, "--compiler", "classic", "--target",
                                "native", "--standalone", f"-O{level}", "-o", c], check=True, capture_output=True)
                # Count calls to the bounded Row decoder, including independent
                # self-link resolution, the initial span check and slow paths.
                source, matches = re.subn(
                    r"(static const uint8_t \*g_self_skip_\d+\(const uint8_t \*start,const uint8_t \*end\)\{)",
                    r'static int checks; static void report_checks(void){fprintf(stderr,"%d",checks);}'
                    r'\n\1if(!checks++)atexit(report_checks);', c.read_text())
                self.assertEqual(matches, 1)
                c.write_text(source)
                subprocess.run([goose_stats.CC, c, "-lm", "-o", exe], check=True, capture_output=True)
                run = subprocess.run([exe], check=True, capture_output=True, text=True)
                self.assertEqual(run.stdout, expected)
                self.assertLess(int(run.stderr), 10 * 128, run.stderr)

    def test_immutable_varint_scan_fuel_scales_with_input(self):
        import wasmtime

        artifact, _ = self.compile(2, text='''extern fn bench_input() -> i64;
recursive fn sum(values: const varint[:]) -> i64 {
    var total: i64 = 0;
    for value in values { total += value; }
    return total;
}
fn main() {
    var values: varint[>..] = [];
    for i in bench_input() { values.push((i % 5 - 2) * 8193); }
    print(sum(values));
}''')
        config = wasmtime.Config()
        config.consume_fuel = True
        engine = wasmtime.Engine(config)
        module = wasmtime.Module(engine, artifact.read_bytes())
        costs = []
        for count in (256, 2048):
            with wasmtime.Store(engine) as store:
                budget = 10**9
                store.set_fuel(budget)
                outputs = []

                def unexpected(*args):
                    self.fail(f"unexpected guest host call: {args}")

                callbacks = {"bench_input": lambda: count, "print_i64": outputs.append,
                             "newline": lambda: None}
                imports = [wasmtime.Func(store, item.type, callbacks.get(item.name, unexpected))
                           for item in module.imports]
                instance = wasmtime.Instance(store, module, imports)
                instance.exports(store)["_start"](store)
                self.assertEqual(outputs, [sum((i % 5 - 2) * 8193 for i in range(count))])
                costs.append(budget - store.get_fuel())
        self.assertLess(costs[1], 10 * costs[0], f"fuel at 256 and 2048 elements: {costs}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goose", type=Path, default=goose_stats.GOOSE)
    parser.add_argument("--node", default=goose_stats.NODE)
    parser.add_argument("--cc", default=goose_stats.CC)
    args, remaining = parser.parse_known_args()
    goose_stats.GOOSE = args.goose.resolve()
    goose_stats.NODE = args.node
    goose_stats.CC = args.cc
    unittest.main(argv=[sys.argv[0], *remaining])
