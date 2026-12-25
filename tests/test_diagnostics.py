#!/usr/bin/env python3
"""Verify rich compiler diagnostics (snippets, carets, candidates, suggestions, lifetime stacks) and Wasm host imports."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = ROOT / "stdlib"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class DiagnosticsAndHostImports(unittest.TestCase):
    def check_source(self, source: str, extra_args=()):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            src = work / "main.goose"
            src.write_text(source)
            cmd = [str(COMPILER), str(src), "--stdlib", str(STDLIB), *extra_args]
            return subprocess.run(cmd, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)

    def test_snippet_display_cells_and_byte_offsets(self):
        for text, cells in (("test", 4), ("Łódź", 4), ("a\u0301", 1), ("界", 2), ("a\tb", 6)):
            prefix = f'fn main() {{ print("{text}"); print('
            source = prefix + "missing); }"
            plain = self.check_source(source, ("--check", "--color=never"))
            colored = self.check_source(source, ("--check", "--color=always"))
            self.assertEqual(plain.returncode, 1)
            self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", colored.stderr).splitlines()[1:], plain.stderr.splitlines()[1:])
            self.assertEqual(plain.stderr.splitlines()[1:3], [
                "   1 | " + source.replace("\t", "    "),
                "     | " + " " * (len(prefix) - len(text) + cells) + "^~~~~~~",
            ])
            data = self.check_source(source, ("--check", "--error-format=json"))
            diag = json.loads(data.stderr)[0]
            start = len(prefix.encode())
            self.assertEqual((diag["column"], diag["start"], diag["end"]), (start + 1, start, start + 7))
        source = 'fn main() { let n: i64 = "界"; }'
        plain = self.check_source(source, ("--check", "--color=never"))
        self.assertEqual(plain.stderr.splitlines()[2], "     | " + " " * source.index('"') + "^~~~")

    def test_warning_locations_in_imports_and_crlf(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "helper.goose").write_bytes(
                b"namespace helper;\r\ndeprecated fn old() {}\r\nfn use_old() { old(); }\r\n")
            (work / "main.goose").write_bytes(
                b"import helper;\r\nfn main() { helper::use_old();\r\n" + b"    helper::old();\r\n" * 100 + b"}")
            run = subprocess.run([COMPILER, "main.goose", "--check", "--error-format=json"],
                                 cwd=work, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            warnings = json.loads(run.stderr)
            self.assertEqual(len(warnings), 101)
            for d in warnings:
                raw = (work / d["file"]).read_bytes()
                self.assertEqual(raw[d["start"]:d["end"]], b"old")
                self.assertEqual(d["line"], raw[:d["start"]].count(b"\n") + 1)
                self.assertEqual(d["column"], d["start"] - raw.rfind(b"\n", 0, d["start"]))

    def test_snippet_caret_and_type_mismatch_help(self):
        res = self.check_source(
            "fn main() {\n"
            "    var x: i32 = 1;\n"
            "    var y: u32 = x;\n"
            "    print(y);\n"
            "}\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertIn("got `i32`, expected `u32`", res.stderr)
        self.assertIn(" |     var y: u32 = x;", res.stderr)
        self.assertIn(" |                  ^", res.stderr)
        self.assertIn("help: convert explicitly with `as u32`", res.stderr)

    def test_overload_candidates_and_no_duplicate_cascade(self):
        res = self.check_source(
            "fn add(a: i64, b: i64) -> i64 { return a + b; }\n"
            "fn add(a: f64, b: f64) -> f64 { return a + b; }\n"
            "fn main() { print(add(1, \"oops\")); }\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stderr.count("no overload matches"), 1, res.stderr)
        self.assertNotIn("empty array element type was never determined", res.stderr)
        self.assertIn("`add(i64, const u8[:])`", res.stderr)
        self.assertIn("candidate `fn add(a: i64, b: i64) -> i64`", res.stderr)
        self.assertIn("argument 2 `b`: got `const u8[:]`, expected `i64`", res.stderr)

    def test_typo_suggestions_and_available_variants(self):
        res_name = self.check_source(
            "fn main() { let counter = 10; print(countr); }\n",
            ("--check",),
        )
        self.assertEqual(res_name.returncode, 1, res_name.stderr)
        self.assertEqual(res_name.stderr.count("unknown name"), 1, res_name.stderr)
        self.assertIn("unknown name `countr`; did you mean `counter`?", res_name.stderr)

        res_type = self.check_source(
            "struct Point { x: i64, y: i64 }\n"
            "fn main() { var p: Pionts = Point { x: 1, y: 2 }; }\n",
            ("--check",),
        )
        self.assertEqual(res_type.returncode, 1, res_type.stderr)
        self.assertIn("unknown type: Pionts; did you mean `Point`?", res_type.stderr)

        res_field = self.check_source(
            "struct Point { x: i64, y: i64, label: const u8[:] }\n"
            "fn main() { let p = Point { x: 1, y: 2, label: \"a\" }; print(p.labl); }\n",
            ("--check",),
        )
        self.assertEqual(res_field.returncode, 1, res_field.stderr)
        self.assertIn("`Point` has no field `labl`; did you mean `label`?", res_field.stderr)

        res_enum = self.check_source(
            "enum Color { Red, Green, Blue }\n"
            "fn main() { let c = Color.Yellow; }\n",
            ("--check",),
        )
        self.assertEqual(res_enum.returncode, 1, res_enum.stderr)
        self.assertIn("`Color` has no variant `Yellow`", res_enum.stderr)
        self.assertIn("available variants: `Red`, `Green`, `Blue`", res_enum.stderr)

    def test_lifetime_shrink_identifies_variable_and_call_stack(self):
        res = self.check_source(
            "fn clear_it(buf: u8[>..<]&) { buf.clear(); }\n"
            "fn main() {\n"
            "    var data: u8[>..<] = [65, 66, 67];\n"
            "    let view = data[..];\n"
            "    clear_it(data);\n"
            "    print(view[0]);\n"
            "}\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertIn("array shrink invalidates a reference or holder that is used afterward: `view`", res.stderr)
        self.assertIn("in fn clear_it (called from", res.stderr)
        self.assertIn("in fn main (", res.stderr)

    def test_lifetime_error_in_a_large_recursive_cycle_with_every_job_count(self):
        # Workers start at the last function of the cycle. The others only
        # reach it while it is still being checked, so they look clean.
        steps = 150
        lines = ["struct Held { items: const i64[:] }",
                 "fn first(v: const i64[:]) -> Held { return Held { items: v }; }",
                 "fn second(v: const i64[:]) -> Held { return Held { items: v[1..] }; }"]
        for i in range(steps):
            shrink = ""
            if i == steps - 1:
                shrink = "{ var items: i64[>..] = [1, 2, 3]; let view = items[..]; items.clear(); print(view.len); }"
            lines.append(f"recursive fn step{i}(n: i64, v: const i64[:]) -> Held {{ {shrink} "
                         f"if n <= 0 {{ return Held {{ items: v }}; }} return step{(i + 1) % steps}(n - 1, v); }}")
        lines.append("fn main() { let a = [1, 2, 3]; print(step0(3, a[..]).items.len + "
                     "first(a[..]).items.len + second(a[..]).items.len); }")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "cycle.goose"
            source.write_text("\n".join(lines) + "\n")
            for jobs in (1, 2, 4, 8):
                with self.subTest(jobs=jobs):
                    result = subprocess.run([COMPILER, "--check", "--jobs", str(jobs), source, "--stdlib", ROOT / "stdlib"],
                                            capture_output=True, text=True, timeout=60)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("array shrink invalidates a reference or holder that is used afterward: `view`", result.stderr)

    def test_wasm_host_import_abi_error_is_actionable(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            src = work / "main.goose"
            wasm = work / "out.wasm"
            src.write_text(
                "struct Pair { a: i64, b: i64 }\n"
                "extern fn host_pair(p: Pair) -> i64;\n"
                "fn main() { print(host_pair(Pair { a: 1, b: 2 })); }\n"
            )
            res = subprocess.run(
                [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", "-o", str(wasm)],
                cwd=work, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 1, res.stderr)
            self.assertIn("`host_pair` parameter `p` has type `Pair`", res.stderr)
            self.assertIn("env.host_pair", res.stderr)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js for custom Wasm host import execution")
    def test_custom_extern_fn_runs_as_wasm_host_import(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            src = work / "main.goose"
            wasm = work / "out.wasm"
            src.write_text(
                "extern fn host_add(a: i64, b: i64) -> i64;\n"
                "extern \"libdemo\" { fn host_mul(a: i64, b: i64) -> i64; }\n"
                "export fn run(x: i64) -> i64 { return host_mul(host_add(x, 7), 3); }\n"
                "fn main() {}\n"
            )
            built = subprocess.run(
                [str(COMPILER), str(src), "--stdlib", str(STDLIB), "--target", "wasm-direct", "-O2", "-o", str(wasm)],
                cwd=work, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            js = (
                "const fs = require('fs');\n"
                "const bytes = fs.readFileSync(process.argv[1]);\n"
                "const noop = () => {};\n"
                "const goose = new Proxy({}, { get: () => noop });\n"
                "WebAssembly.instantiate(bytes, {\n"
                "  goose,\n"
                "  env: {\n"
                "    host_add: (a, b) => a + b,\n"
                "    host_mul: (a, b) => a * b,\n"
                "  },\n"
                "}).then(({ instance }) => {\n"
                "  console.log(instance.exports.run(5n).toString());\n"
                "});\n"
            )
            run = subprocess.run(["node", "-e", js, str(wasm)], capture_output=True, text=True, timeout=30)
            self.assertEqual((run.returncode, run.stdout.strip()), (0, "36"), run.stderr)

    def test_generic_and_stdlib_instantiation_stack(self):
        res = self.check_source(
            "fn inner<T>(x: T) -> T { return x + 1; }\n"
            "fn outer<U>(v: U) -> U { return inner(v); }\n"
            "fn main() { let s = outer(\"hi\"); print(s); }\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertIn("note: while instantiating `inner` called from", res.stderr)
        self.assertIn("note: while instantiating `outer` called from", res.stderr)

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            lib = work / "lib"
            lib.mkdir()
            (lib / "std.goose").write_text((STDLIB / "std.goose").read_text())
            (lib / "badlib.goose").write_text(
                "namespace badlib;\n"
                "fn broken() -> i64 { let x: i32 = 1; var y: u32 = x; return y as i64; }\n"
            )
            src = work / "main.goose"
            src.write_text("import badlib;\nfn main() {\n    print(badlib::broken());\n}\n")
            res_lib = subprocess.run(
                [str(COMPILER), str(src), "--stdlib", str(lib), "--check"],
                cwd=work, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res_lib.returncode, 1, res_lib.stderr)
            self.assertIn("badlib.goose:2:", res_lib.stderr)
            self.assertIn("note: while instantiating `broken` called from", res_lib.stderr)
            self.assertIn("main.goose:3:", res_lib.stderr)

    def test_missing_match_variants_and_unknown_variant_suggestion(self):
        res = self.check_source(
            "enum Color { Red, Green, Blue, Alpha }\n"
            "fn f(c: Color) -> i64 {\n"
            "    return match c { Red => 1 };\n"
            "}\n"
            "fn main() { print(f(Color.Red)); }\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertIn("match does not cover every possible value: missing variant(s): `Green`, `Blue`, `Alpha`", res.stderr)
        self.assertIn("help: add the missing arm(s) or a wildcard `_ => ...`", res.stderr)

        res_typo = self.check_source(
            "enum Color { Red, Green, Blue }\n"
            "fn f(c: Color) -> i64 { return match c { Red => 1, Gren => 2, _ => 3 }; }\n"
            "fn main() { print(f(Color.Red)); }\n",
            ("--check",),
        )
        self.assertEqual(res_typo.returncode, 1, res_typo.stderr)
        self.assertIn("`Color` has no variant `Gren`; did you mean `Green`?", res_typo.stderr)

        res_int = self.check_source(
            "fn f(x: i64) -> i64 { return match x { 0 => 1, 1 => 2 }; }\n"
            "fn main() { print(f(0)); }\n",
            ("--check",),
        )
        self.assertEqual(res_int.returncode, 1, res_int.stderr)
        self.assertIn("help: integer match requires a wildcard arm `_ => ...`", res_int.stderr)

    def test_missing_struct_fields_and_duplicate_field(self):
        res = self.check_source(
            "struct Config { host: const u8[:], port: i64, tls: bool }\n"
            "fn main() { let c = Config { host: \"localhost\" }; print(c.port); }\n",
            ("--check",),
        )
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stderr.count("record literal leaves a field without an initializer"), 1, res.stderr)
        self.assertIn("`Config` is missing `port`, `tls`", res.stderr)
        self.assertIn("help: provide initializers for the missing field(s)", res.stderr)

        res_dup = self.check_source(
            "struct Config { host: const u8[:], port: i64 }\n"
            "fn main() { let c = Config { host: \"a\", host: \"b\", port: 80 }; print(c.port); }\n",
            ("--check",),
        )
        self.assertEqual(res_dup.returncode, 1, res_dup.stderr)
        self.assertIn("field initialized more than once: `host`", res_dup.stderr)

    def test_duplicate_declarations_prior_location(self):
        res_global = self.check_source(
            "struct Dup { a: i64 }\n"
            "struct Dup { b: i64 }\n"
            "fn main() {}\n",
            ("--check",),
        )
        self.assertEqual(res_global.returncode, 1, res_global.stderr)
        self.assertIn("duplicate declaration in this scope: `Dup`", res_global.stderr)
        self.assertIn("note: previously declared at", res_global.stderr)
        self.assertIn("main.goose:1:", res_global.stderr)

        res_param = self.check_source(
            "fn f(alpha: i64, alpha: i64) -> i64 { return alpha; }\n"
            "fn main() { print(f(1, 2)); }\n",
            ("--check",),
        )
        self.assertEqual(res_param.returncode, 1, res_param.stderr)
        self.assertIn("duplicate declaration name: `alpha`", res_param.stderr)
        self.assertIn("note: previously declared at", res_param.stderr)
        self.assertIn("main.goose:1:6", res_param.stderr)

    def test_immutable_let_reassignment_and_return_mismatch(self):
        res_let = self.check_source(
            "fn main() {\n"
            "    let count = 1;\n"
            "    count = 2;\n"
            "    print(count);\n"
            "}\n",
            ("--check",),
        )
        self.assertEqual(res_let.returncode, 1, res_let.stderr)
        self.assertIn("let binding cannot be assigned again: `count`", res_let.stderr)
        self.assertIn("note: `count` declared at", res_let.stderr)
        self.assertIn("main.goose:2:", res_let.stderr)
        self.assertIn("help: declare `count` with `var` to allow reassignment", res_let.stderr)

        res_ret = self.check_source(
            "fn f(x: i32) -> u32 {\n"
            "    return x;\n"
            "}\n"
            "fn main() { print(f(1)); }\n",
            ("--check",),
        )
        self.assertEqual(res_ret.returncode, 1, res_ret.stderr)
        self.assertIn("got `i32`, expected `u32`", res_ret.stderr)
        self.assertIn("help: convert explicitly with `as u32`", res_ret.stderr)

    def test_unclosed_delimiters_note_opening_location(self):
        res_brace = self.check_source(
            "fn main() {\n"
            "    let x = 1;\n",
            ("--check",),
        )
        self.assertEqual(res_brace.returncode, 1, res_brace.stderr)
        self.assertIn("expected } before end of file", res_brace.stderr)
        self.assertIn("note: opening `{` at", res_brace.stderr)
        self.assertIn("main.goose:1:11", res_brace.stderr)

        res_paren = self.check_source(
            "fn f(a: i64) {}\n"
            "fn main() {\n"
            "    f(1;\n"
            "}\n",
            ("--check",),
        )
        self.assertEqual(res_paren.returncode, 1, res_paren.stderr)
        self.assertIn("expected ) after call arguments", res_paren.stderr)
        self.assertIn("note: opening delimiter at", res_paren.stderr)
        self.assertIn("main.goose:3:6", res_paren.stderr)

    def test_json_error_format_and_color_options(self):
        src = (
            "fn main() {\n"
            "    let count = 1;\n"
            "    count = 2;\n"
            "}\n"
        )
        for flag in (("--error-format=json",), ("--error-format", "json")):
            res = self.check_source(src, ("--check", *flag))
            self.assertEqual(res.returncode, 1, res.stderr)
            items = json.loads(res.stderr)
            self.assertIsInstance(items, list)
            self.assertGreaterEqual(len(items), 1)
            first = items[0]
            self.assertEqual(first["severity"], "error")
            self.assertTrue(first["file"].endswith("main.goose"))
            self.assertEqual(first["line"], 3)
            self.assertEqual(first["column"], 5)
            self.assertGreater(first["end"], first["start"])
            self.assertIn("let binding cannot be assigned again", first["message"])
            self.assertTrue(any("note:" in n for n in first["notes"]), first["notes"])
            self.assertTrue(any("help:" in n for n in first["notes"]), first["notes"])

        res_color = self.check_source(src, ("--check", "--color=always"))
        self.assertEqual(res_color.returncode, 1, res_color.stderr)
        self.assertIn("\x1b[1;31merror:\x1b[0m", res_color.stderr)
        self.assertIn("\x1b[1;36mnote:\x1b[0m", res_color.stderr)
        self.assertIn("\x1b[1;32mhelp:\x1b[0m", res_color.stderr)

        res_plain = self.check_source(src, ("--check", "--color=never"))
        self.assertEqual(res_plain.returncode, 1, res_plain.stderr)
        self.assertNotIn("\x1b[", res_plain.stderr)

        res_bad = self.check_source(src, ("--check", "--error-format=xml"))
        self.assertEqual(res_bad.returncode, 2, res_bad.stderr)

    def test_deprecation_and_decided_comparison_warnings(self):
        dep_src = (
            "import std;\n"
            "deprecated \"use next_fn\" fn old_fn(x: i64) -> i64 { return x + 1; }\n"
            "deprecated fn bare_fn() -> i64 { return 1; }\n"
            "fn apply<F>(x: i64) -> i64 { return F(x); }\n"
            "fn main() {\n"
            "    var d = [0, 0];\n"
            "    copy_into(d, [1, 2]);\n"
            "    d.copy_into([3, 4]);\n"
            "    print(old_fn(1), \" \", apply(2, old_fn), \" \", bare_fn());\n"
            "}\n"
        )
        res = self.check_source(dep_src, ("--check", "--color=never"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr.count("copy_into is deprecated: use copy_from"), 2, res.stderr)
        self.assertEqual(res.stderr.count("old_fn is deprecated: use next_fn"), 2, res.stderr)
        self.assertEqual(res.stderr.count("bare_fn is deprecated"), 1, res.stderr)
        self.assertNotIn("error:", res.stderr)

        res_json = self.check_source(dep_src, ("--check", "--error-format=json"))
        self.assertEqual(res_json.returncode, 0, res_json.stderr)
        items = json.loads(res_json.stderr)
        self.assertEqual(len(items), 5, items)
        self.assertTrue(all(item["severity"] == "warning" for item in items), items)

        cmp_src = (
            "var nodes: f64[>..];\n"
            "type Id = u32 in nodes;\n"
            "fn below(e: u32) -> bool { return e < 0; }\n"
            "fn above(e: u32) -> bool { return e >= 0; }\n"
            "fn id_below(e: Id) -> bool { return 0 > e; }\n"
            "fn byte_top(b: u8) -> bool { return b <= 255; }\n"
            "fn least(x: i8) -> bool { return x < -128; }\n"
            "fn wide(e: u64) -> bool { return e > 100; }\n"
            "fn zero(e: u64) -> bool { return e <= 0; }\n"
            "fn negative<T>(x: T) -> bool { return x < 0; }\n"
            "fn main() {\n"
            "    nodes.push(1.0);\n"
            "    print(below(1), above(1), id_below(0 as Id), byte_top(7), least(1), wide(1), zero(0), negative(1 as u32));\n"
            "}\n"
        )
        res_cmp = self.check_source(cmp_src, ("--check", "--color=never"))
        self.assertEqual(res_cmp.returncode, 0, res_cmp.stderr)
        self.assertIn("warning: comparison is always false: u32 values are 0 to 4294967295", res_cmp.stderr)
        self.assertIn("warning: comparison is always true: u32 values are 0 to 4294967295", res_cmp.stderr)
        self.assertIn("warning: comparison is always true: u8 values are 0 to 255", res_cmp.stderr)
        self.assertIn("warning: comparison is always false: i8 values are -128 to 127", res_cmp.stderr)
        self.assertEqual(res_cmp.stderr.count("warning:"), 5, res_cmp.stderr)

    def test_unknown_names_report_errors_without_stopping_the_compiler(self):
        cases = {
            "reference as loop source": "fn main() { for i in &nope { } }",
            "reference as assignment target": "fn main() { &nope = 1; }",
            "reference in compound assignment": "fn main() { &nope += 1; }",
            "reference in increment": "fn main() { (&nope)++; }",
            "reference annotation": "fn main() { var x = 1; let r: nope& = x; r += 2; }",
            "relative reference": "var items: i32[>..] = [];\ntype Link = nope&<u32 in items>;\nfn main() { }",
            "field of compared structs": "struct Row { id: nope, n: i64 }\nfn main() { let a = Row { 1, 2 }; print(a == a); }",
            "generic argument in a fixed array": "fn pair<T>(a: T[2], b: T) -> T[2] { [a[1], b] }\nfn main() { print(pair<nope>([1, 2], 1)); }",
        }
        for name, source in cases.items():
            with self.subTest(name):
                result = self.check_source(source, ("--check", "--color=never"))
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertRegex(result.stderr, r"error: unknown (name|type)\b.*nope")
                self.assertNotIn("runtime error", result.stderr)


if __name__ == "__main__":
    unittest.main()
