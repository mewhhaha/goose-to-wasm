"""Preserve diagnostics, evaluation and DFS order on indexed frontend paths."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class FrontendScaling(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def build(self, source, jobs=1, error=None):
        (self.work / "main.goose").write_text(source)
        result = subprocess.run(
            [COMPILER, "main.goose", "--no-daemon", "--stdlib", "lib", "--jobs", str(jobs),
             "--wasm-deps", "deps.json", "-O2", "-o", "out.wasm"],
            cwd=self.work, capture_output=True, timeout=30,
        )
        if error:
            self.assertEqual(result.returncode, 1)
            self.assertIn(error, result.stderr.decode())
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return (self.work / "out.wasm").read_bytes(), json.loads((self.work / "deps.json").read_bytes())

    def test_match_coverage(self):
        def program(arms):
            return ("fn dispatch(n: i64) -> i64 { match n { " + arms +
                    " _ => -1 } } fn main() { print(dispatch(0)); }")

        for arms, message in (
            ("2, 2 => 1,", "listed twice in one arm"),
            ("2..2 => 1,", "empty range"),
            ("1..5, 3 => 1,", "overlap within one arm"),
            ("6..9 => 1, 3..6 => 2, 0..3 => 3, 0..9 => 4,", "earlier arms cover"),
        ):
            with self.subTest(arms=arms):
                self.build(program(arms), error=message)
        self.build(program("6..9 => 1, 3..5 => 2, 0..3 => 3, 0..9 => 4,"))
        for size in (64, 256, 1024):
            self.build(program("".join(f"{i} => {i}, " for i in range(size))))

    def test_linear_values_beside_many_variables(self):
        # Each branch once went through every variable of the program as soon as
        # one linear value existed, or its type with several jobs.
        body = "".join(f" var v{i} = n + {i}; if v{i} > n {{ t += v{i}; }}" for i in range(20))
        functions = "\n".join(f"fn leaf{i}(n: i64) -> i64 {{ var t = 0;{body} return t; }}" for i in range(7000))
        groups = "\n".join(f"fn g{g}() -> i64 {{ var t = 0; " + " ".join(f"t += leaf{i}({i});" for i in range(g, 7000, 40)) + " return t; }"
                           for g in range(40))
        (self.work / "lib").symlink_to(ROOT / "stdlib")
        self.build(f"""import slice_pool;
{functions}
{groups}
fn main() {{ var pool = slice_pool<i64> {{}}; let c = pool.take_slice(3); pool.release(c); print({" + ".join(f"g{g}()" for g in range(40))}); }}""", jobs=4)

    def test_variant_patterns_name_no_captured_binding(self):
        # A variant pattern once carried its declaration's node index where a
        # name has its symbol. Here those indexes cover captured bindings, which
        # gave each recursive call below a body of its own without end.
        count = 400
        variants = ", ".join(f"k{i}" for i in range(count))
        captured = "\n".join(f"    var c{i} = [{i}, 1];" for i in range(count))
        total = " + ".join(f"c{i}[0]" for i in range(count))
        walks = ""
        for name in "ab":
            calls = "".join(f"""
    let own{i}: i64[4] = [depth; 4];
    total += {callee}(own{i}[..], xs, k, depth + 1, Sel {{ fields: ys }});
    total += {callee}(ys, own{i}[..], k, depth + 1, Sel {{ fields: own{i}[..] }});"""
                            for i, callee in enumerate("abab"))
            walks += f"""
recursive fn {name}(xs: const i64[:], ys: const i64[:], k: Kind, depth: i64, sel: Sel) -> i64 {{
    if depth > 2 {{ return xs.len + ys.len + sel.fields.len; }}
    var total = 0;
    match k {{ {variants} => {{ total += 1; }} }}{calls}
    return total;
}}"""
        self.build(f"""enum Kind {{ {variants} }}
struct Sel {{ fields: const i64[:] }}
fn holder() -> i64 {{
{captured}
    fn read() -> i64 {{ return {total}; }}
    return read();
}}{walks}
fn main() {{
    let seed: i64[2] = [1, 2];
    print(holder(), " ", a(seed[..], seed[..], Kind.k1, 0, Sel {{ fields: seed[..] }}));
}}""")
        result = subprocess.check_output(["node", ROOT / "scripts/run_wasm.mjs", "out.wasm"],
                                         cwd=self.work, timeout=15)
        self.assertEqual(result, b"79800 5833\n")

    def test_inversions_and_omitted_defaults(self):
        for default, values, error in (
            ("effect()", "c: 3, a: 1", "must follow declaration order"),
            ("7", "c: effect(), a: 1", "must follow declaration order"),
            ("7", "c: 3, a: 1, a: 2", "more than once"),
            ("effect()", "c: 3, b: 2, a: 1", None),
            ("effect()", "a: 1, c: 3", None),
            ("7", "c: 3, a: 1", None),
        ):
            with self.subTest(values=values, default=default):
                program = f"""
var state = 0;
fn effect() -> i64 {{ state++; state }}
struct S {{ a: i64, b: i64 = {default}, c: i64, d: i64 = effect() }}
fn main() {{ let x = S {{ {values} }}; print(x.a, x.b, x.c, x.d, state); }}
"""
                self.build(program, error=error)
                if not error:
                    result = subprocess.check_output(["node", ROOT / "scripts/run_wasm.mjs", "out.wasm"],
                                                     cwd=self.work, timeout=15)
                    self.assertEqual(result, b"12311\n" if "b:" in values else
                                     b"11322\n" if default == "effect()" else b"17311\n")
        for size in (64, 128, 256):
            fields = ", ".join(f"field_{i}: i64" for i in range(size))
            values = ", ".join(f"field_{i}: {i}" for i in reversed(range(size)))
            self.build(f"struct S {{ {fields} }} fn main() {{ let x = S {{ {values} }}; print(x.field_0); }}")

    def test_import_promotion_shadow_cycle_and_fallback(self):
        (self.work / "lib").mkdir()
        (self.work / "lib/shared.goose").write_text("fn value() -> i64 { return 99; }")
        (self.work / "shared.goose").write_text("import left; fn value() -> i64 { return 7; }")
        (self.work / "left.goose").write_text("import shared; fn left_value() -> i64 { return value(); }")
        (self.work / "right.goose").write_text("import shared; fn right_value() -> i64 { return value(); }")
        more = ""
        for i in range(32):
            (self.work / f"part{i}.goose").write_text(f"import shared; fn part_fn{i}() {{}}")
            more += f"import part{i}; "
        source = "import left; import right; " + more + "import shared; fn main() { print(left_value() + right_value()); }"
        serial = self.build(source)
        self.assertEqual(self.build(source, 4), serial)
        paths = [entry["path"] for entry in serial[1] if entry["path"]]
        self.assertEqual(paths[:4], ["main.goose", "left.goose", "shared.goose", "right.goose"])
        self.assertEqual(len(set(paths)), 36)
        (self.work / "right.goose").write_text("import absent;")
        error = "cannot find the module absent"
        self.assertEqual(self.build(source, 4, error), self.build(source, 1, error))
