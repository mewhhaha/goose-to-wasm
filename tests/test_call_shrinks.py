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

    def test_array_inside_one_field_of_the_argument(self):
        # The callee shrinks an array that one field owns, which leaves the other fields alone.
        functions = """struct Table { count: i64 = 0, slots: Item[>..<] = [] }
root struct Host { one: Table = Table {}, two: Table = Table {}, stack: i64[>..] = [] }
fn drop(t: Table&) { t.slots.clear(); }
fn at(h: Host&) -> i64 { drop(h.one); return h.stack.len; }
fn pass(h: Host&) -> i64 { return at(h); }
fn direct(h: Host&) -> i64 { h.one.slots.clear(); return 0; }
recursive fn again(h: Host&, n: i64) -> i64 { if n > 0 { return again(h, n - 1); } return pass(h); }"""
        for call in ("at(h)", "pass(h)", "direct(h)", "again(h, 2)"):
            for body, status in ((f"h.stack[0] = {call};", 0), (f"h.stack[{call}] = 1;", 0),
                                 (f"let r: const Item& = h.two.slots[0]; {call}; print(r.v);", 0),
                                 (f"let r: const Item& = h.one.slots[0]; {call}; print(r.v);", 1)):
                self.check(f"{functions}\nfn run(h: Host&) {{ {body} }}\nfn main() {{ var h = Host {{}}; run(h); }}\n", status)

    def test_index_that_shrinks_its_array(self):
        # The element is found with the length that the array had before.
        functions = """fn drop(s: Store&) -> i64 { s.c.clear(); return 0; }
fn read(s: Store&) -> i64 { return s.ARRAY[drop(s)]; }
fn write(s: Store&) -> i64 { s.ARRAY[drop(s)] = 3; return 0; }
fn cut(s: Store&) -> i64 { return s.ARRAY[drop(s)..].len; }
fn own(a: i64[>..]&, s: Store&) -> i64 { return a[drop(s)]; }"""
        for call in ("read(s1)", "write(s1)", "cut(s1)", "own(s1.ARRAY, s1)"):
            for array, status in (("a", 0), ("c", 1)):
                self.calls(functions.replace("ARRAY", array), f"print({call.replace('ARRAY', array)});", status)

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

    def test_slice_returned_by_a_callee(self):
        functions = """struct Box { view: const i64[:], n: i64 = 0 }
root struct Pile { a: i64[KIND] = [] }
fn all(s: i64[KIND]&) -> const i64[:] { return s[..]; }
fn again(s: i64[KIND]&) -> const i64[:] { let r = all(s); return r; }
recursive fn descend(s: i64[KIND]&) -> const i64[:] { if s.len > 100 { return descend(s); } return s[..]; }
fn store(p: Pile&) -> i64 { let r: const i64[:] = NAME(p.a); let b = Box { view: r, n: 1 }; return b.view.len; }
fn main() { var p = Pile {}; p.a.push(1); print(store(p)); }
"""
        for name in ("all", "again", "descend"):
            for kind, status in ((">..", 0), (">..<", 1)):
                self.check(functions.replace("KIND", kind).replace("NAME", name), status, "grow-shrink elements cannot be stored")

    def test_reference_set_again_in_a_loop(self):
        # From the second round on, the slice leads into the array that the shrink clears.
        functions = """fn drop(s: Store&) { s.a.clear(); }
fn run(s: Store&, n: i64) -> i64 {
    var r = s.c[..]; var t = 0;
    for i in n { FIRST; s.a.push(7 + i); SECOND; r = s.a[..]; }
    return t;
}"""
        for shrink in ("s.a.clear()", "drop(s)"):
            for first, second, status in ((f"{shrink}; t += r[0]", "t += 1", 1), ("t += r[0]", f"{shrink}; t += r[0]", 1),
                                          (f"t += r[0]; {shrink}", "t += 1", 1)):
                self.calls(functions.replace("FIRST", first).replace("SECOND", second), "print(run(s1, 3));", status)
        self.calls(functions.replace("FIRST", "t += r[0]").replace("SECOND", "s.a.clear()").replace("r = s.a[..];", ""), "print(run(s1, 3));", 0)

    def test_copy_of_a_reference_set_again_in_a_loop(self):
        # q takes what r refers to since the round before.
        functions = """fn last(s: Store&, n: i64) -> const i64[:] {
    var q: const i64[:] = s.a[..]; var r: const i64[:] = s.a[..];
    for i in n { q = r; r = s.c[..]; }
    return q;
}
fn run(s: Store&) -> i64 { let x = last(s, 2); SHRINK; return if x.len > 0 { x[0] } else { 0 }; }
fn sum(s: Store&, n: i64) -> i64 {
    var q: const i64[:] = s.a[..]; var r: const i64[:] = s.a[..]; var t = 0;
    for i in n { q = r; SHRINK; if q.len > 0 { t += q[0]; } s.c.push(i); r = s.c[..]; }
    return t;
}"""
        for use in ("run(s1)", "sum(s1, 3)"):
            for shrink, status in (("s.c.clear()", 1), ("s.a.clear()", 1), ("s.a.push(1)", 0)):
                self.calls(functions.replace("SHRINK", shrink), f"print({use});", status)

    def test_reference_set_again_after_a_shrink(self):
        functions = """fn run(s: Store&, n: i64) -> i64 {
    var r = s.c[..]; var t = r[0];
    BODY
    return t + r[0];
}"""
        for body, status in (("s.a.clear(); s.a.push(1); r = s.a[..];", 0), ("r = s.a[..]; s.a.clear();", 1),
                             ("for i in n { s.a.clear(); s.a.push(i); r = s.a[..]; r = s.c[..]; }", 1)):
            self.calls(functions.replace("BODY", body), "print(run(s1, 3));", status)

    def test_reference_used_before_a_shrink_only(self):
        functions = """fn drop(s: Store&) { s.a.clear(); }
fn run(s: Store&, n: i64) -> i64 {
    var t = 0; let r = s.a[..];
    BODY
    return t;
}"""
        for body, status in (("t += r[0]; s.a.clear();", 0), ("t += r[0]; drop(s);", 0), ("drop(s); t += r[0];", 1),
                             ("if n > 1 { drop(s); } else { t += r[0]; }", 0), ("if n > 1 { drop(s); } t += r[0];", 1),
                             ("match n { 0 => { drop(s); }, 1 => { t += r[0]; }, _ => { } }", 0),
                             ("for i in n { t += r.len; drop(s); }", 1), ("for i in n { let q = s.a[..]; t += q.len; drop(s); }", 0),
                             ("while t < n { if t > 0 { drop(s); } else { t += r[0]; } t += 1; }", 1),
                             ("if n > 1 { drop(s); t += { r[0] }; }", 1)):
            self.calls(functions.replace("BODY", body), "print(run(s1, 3));", status)

    def test_block_that_captures_a_number(self):
        functions = """import std;
fn run(s: Store&, n: i64) -> i64 {
    let r = s.a[..]; let t = s.c[..].any() { it == n };
    BODY
}"""
        for body, status in (("s.c.clear(); return if t { r[0] } else { 0 };", 0), ("s.a.clear(); return if t { r[0] } else { 0 };", 1)):
            self.calls(functions.replace("BODY", body), "print(run(s1, 3));", status)

    def test_errors_name_the_shrink_and_its_callers(self):
        # A summary of drop or again would name the call instead.
        source = self.work / "names.goose"
        source.write_text(TYPES + """fn drop(s: Store&) { s.a.clear(); }
fn again(s: Store&) { drop(s); }
fn run(s: Store&) -> i64 { let r = s.a[..]; again(s); return r[0]; }
fn main() { var s = Store {}; print(run(s)); }
""")
        texts = []
        for jobs in ("1", "2", "4"):
            texts.append(subprocess.run([goose_stats.GOOSE, source, "--check", "--jobs", jobs], capture_output=True, text=True).stderr)
        self.assertIn("names.goose:6:26: error: array shrink invalidates", texts[0])
        self.assertIn("in fn again (called from", texts[0])
        self.assertEqual(len(set(texts)), 1, texts)


if __name__ == "__main__":
    unittest.main()
