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
    def check(self, program, status, message="array shrink invalidates"):
        source = self.work / "shrink.goose"
        source.write_text(TYPES + program)
        for jobs in ("1", "4"):
            with self.subTest(program=program, jobs=jobs):
                result = subprocess.run([goose_stats.GOOSE, source, "--check", "--jobs", jobs],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status:
                    self.assertIn(message, result.stderr)

    def calls(self, functions, body, status):
        self.check(f"{functions}\nfn main() {{\n{SETUP}    {body}\n}}\n", status)

    def test_structs_that_share_structs(self):
        # Each struct refers twice to the one before, so 40 of them have 2 ** 40 ways to the first.
        types = "struct Two { l: const Two&?, r: const Two&?, s: const Store& }\nstruct Hold { at: const Two& }\n"
        structs = "var t0 = Two { l: null, r: null, s: s };\n"
        structs += "".join(f"var t{i} = Two {{ l: t{i - 1}, r: t{i - 1}, s: s }};\n" for i in range(1, 40))
        functions = types + """fn keep(leaf: const Two&) -> i64 { var h = Hold { at: leaf }; return h.at.s.a.len; }
fn drop(s: Store&) { s.c.clear(); }
"""
        for use, status in (("return keep(t39);", 0), ("drop(u); return t39.s.a.len;", 0),
                            ("let v = u.c[..]; drop(u); return t39.s.a.len + v[0];", 1)):
            source = self.work / "shared.goose"
            source.write_text(f"{TYPES}{functions}fn local(s: Store&, u: Store&) -> i64 {{\n{structs}{use}\n}}\n"
                              "fn main() { var s = Store {}; var u = Store {}; print(local(s, u)); }\n")
            for jobs in ("1", "4"):
                with self.subTest(use=use, jobs=jobs):
                    result = subprocess.run([goose_stats.GOOSE, source, "--check", "--jobs", jobs],
                                            capture_output=True, text=True, timeout=20)
                    self.assertEqual(result.returncode, status, result.stderr)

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

    def test_reference_evaluated_before_a_shrinking_argument(self):
        functions = """fn both(r: i64&, unused: i64) { print(r); }
fn invoke<F>(f: F) { var a: i64[>..<] = [42, 1]; ARGUMENTS; }
fn direct() { var a: i64[>..<] = [42, 1]; CALL; }"""
        for first, second, status in (("a[0]", "a.pop()", 1), ("a[0]", "if a.len > 0 { a.pop() } else { 0 }", 1),
                                      ("a[0]", "a.len", 0)):
            body = functions.replace("ARGUMENTS", f"f({first}, {second})").replace("CALL", f"both({first}, {second})")
            self.check(f"{body}\nfn main() {{ direct(); }}\n", status)
            self.check(f"{body}\nfn main() {{ invoke(both); }}\n", status)

    def test_reference_stored_by_a_callee(self):
        # Only the caller knows what kind of array the parameter leads into.
        functions = """struct Box { view: const i64[:], n: i64 = 0 }
struct Cell { at: const i64& }
var other: i64[2] = [1, 2];
fn build(s: const i64[:]) -> i64 { var b = Box { view: s }; return b.view.len; }
fn assign(s: const i64[:]) -> i64 { var b = Box { view: other[..] }; b.view = s; return b.view.len; }
fn element(s: const i64[:]) -> i64 { var c = Cell { at: s[0] }; return c.at; }
fn passed(s: const i64[:]) -> i64 { return build(s[1..]) + 1; }
recursive fn descend(s: const i64[:], n: i64) -> i64 { if n <= 0 { return passed(s); } return descend(s, n - 1); }"""
        for name in ("build", "assign", "element", "passed", "descend"):
            for kind, status in ((">..", 0), (">..<", 1)):
                call = f"{name}(a[..]" + (", 3)" if name == "descend" else ")")
                self.check(f"{functions}\nfn run() {{ var a: i64[{kind}] = [1, 2]; print({call}); }}\nfn main() {{ run(); }}\n",
                           status, "grow-shrink elements cannot be stored")

    def test_local_struct_passed_to_a_storing_callee(self):
        # The local struct holds the reference, and a callee stores another reference to
        # the struct, as in a stack of scopes.
        functions = """struct Leaf { at: const i64[:] }
struct Link { up: const Leaf&, n: i64 }
fn keep(leaf: const Leaf&) -> i64 { var l = Link { up: leaf, n: 1 }; return l.up.at.len; }
fn local(s: const i64[:]) -> i64 { var leaf = Leaf { at: s }; return keep(leaf); }
fn outer(s: const i64[:]) -> i64 { return local(s) + 1; }
recursive fn again(s: const i64[:], n: i64) -> i64 { var leaf = Leaf { at: s }; if n <= 0 { return keep(leaf); } return again(s, n - 1); }"""
        for name in ("local", "outer", "again"):
            for kind, status in ((">..", 0), (">..<", 1)):
                call = f"{name}(a[..]" + (", 3)" if name == "again" else ")")
                self.check(f"{functions}\nfn run() {{ var a: i64[{kind}] = [1, 2]; print({call}); }}\nfn main() {{ run(); }}\n",
                           status, "grow-shrink elements cannot be stored")


if __name__ == "__main__":
    unittest.main()
