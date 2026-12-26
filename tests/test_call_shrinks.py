"""What a call may shrink, where the array is reached through references inside its arguments."""
import subprocess
import unittest

from tests import goose_stats

TYPES = """struct Item { v: i64 = 0 }
root struct Store { a: i64[>..] = [], b: Item[>..] = [], c: i64[>..] = [] }
struct Inner { r: i64[>..]&, n: i64 }
struct Outer { h: Inner&, s: Store& }
var shared: Store = Store {};
"""
SETUP = """    var s1 = Store {}; var s2 = Store {}; var xs: i64[>..] = [1, 2];
    s1.a.push(1); s1.c.push(1);
    var inner = Inner { r: xs, n: 1 }; var outer = Outer { h: inner, s: s1 };
"""


class CallShrinks(goose_stats.Compile, unittest.TestCase):
    def check(self, program, status):
        source = self.work / "shrink.goose"
        source.write_text(TYPES + program)
        for jobs in ("1", "4"):
            with self.subTest(program=program, jobs=jobs):
                result = subprocess.run([goose_stats.GOOSE, source, "--check", "--jobs", jobs],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status:
                    self.assertIn("array shrink invalidates", result.stderr)

    def calls(self, functions, body, status):
        self.check(f"{functions}\nfn main() {{\n{SETUP}    {body}\n}}\n", status)

    def test_through_one_reference(self):
        functions = "fn drop(o: Outer&) { o.s.c.clear(); }\nfn pass(o: Outer&) { drop(o); }"
        for name in ("drop", "pass"):
            self.calls(functions, f"let v = s1.c[..]; {name}(outer); print(v[0]);", 1)
            self.calls(functions, f"let v = s2.c[..]; {name}(outer); print(v.len);", 0)
            self.calls(functions, f"let v = s1.a[..]; {name}(outer); print(v[0]);", 0)

    def test_through_two_references(self):
        functions = """fn drop(o: Outer&) { o.h.r.pop(); }
fn pass(o: Outer&) { drop(o); }
fn more(o: Outer&, other: i64[>..]&) { o.h.r.pop(); }
fn deep(o: Outer&) { more(o, o.s.c); }"""
        for name in ("drop", "pass", "deep"):
            self.calls(functions, f"let v = xs[..]; {name}(outer); print(v[0]);", 1)
            self.calls(functions, f"for x in xs[..] {{ {name}(outer); }}", 1)
            self.calls(functions, f"let v = s2.a[..]; {name}(outer); print(v.len);", 0)

    def test_two_arguments_in_one_global(self):
        # Each argument points into another array of the same global.
        function = "fn use(view: const i64[:], items: Item[>..]&) { shared.SHRUNK.clear(); print(view.len); }"
        main = "\nfn main() { use(shared.a[..], shared.b); }\n"
        self.check(function.replace("SHRUNK", "a") + main, 1)
        self.check(function.replace("SHRUNK", "c") + main, 0)

    def test_view_and_mutable_reference_from_one_caller(self):
        function = "fn use(view: const i64[:], from: i64[>..]&) { from.pop(); print(view.len); }"
        self.calls(function, "use(xs[..], s1.a);", 0)
        self.calls(function, "use(xs[..], xs);", 1)
        self.calls(function, "use(xs[..], outer.h.r);", 1)

    def test_recursive_group(self):
        functions = """recursive fn first(o: Outer&, n: i64) { if n > 0 { second(o, n - 1); } }
recursive fn second(o: Outer&, n: i64) { if n > 5 { o.s.c.clear(); } first(o, n - 1); }"""
        self.calls(functions, "let v = s1.c[..]; first(outer, 3); print(v[0]);", 1)
        self.calls(functions, "let v = s2.c[..]; first(outer, 3); print(v.len);", 0)


if __name__ == "__main__":
    unittest.main()
