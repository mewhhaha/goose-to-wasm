"""Array lifetime checks across mutations and repeated calls."""
import subprocess
import unittest

from tests import goose_stats


class HolderWalks(goose_stats.Compile, unittest.TestCase):
    def test_shrink_in_sibling_branches_rechecks_later_reads(self):
        # Both branches shrink the same array. Only the second reads held.
        source = self.work / "branches.goose"
        local = """fn choose(left: bool) {
    var a: i64[>..] = [1];
    let held: i64& = a[0];
    if left { a.clear(); print(0); }
    else { a.clear(); print(held); }
}
fn main() { choose(true); choose(false); }
"""
        through_parameter = """var a: i64[>..] = [1];
var held: i64& = a[0];
fn choose(left: bool, value: i64[>..]&) {
    if left { value.clear(); print(0); }
    else { value.clear(); print(held); }
}
fn main() { choose(true, a); choose(false, a); }
"""
        for program in (local, through_parameter):
            with self.subTest(program=program):
                source.write_text(program)
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stderr)
                # The global also produces a separate whole-program error.
                self.assertIn("array shrink invalidates a reference or holder that is used afterward: `held`",
                              result.stderr)
                self.assertIn("else {", result.stderr)

    def test_literal_global_rebound_to_array_after_an_earlier_shrink(self):
        source = self.work / "global_view.goose"
        # Put the mutable view beyond the first word of live globals.
        padding = "".join(f'var g{i}: const u8[:] = "fixed";\n' for i in range(67))
        program = """var source: u8[>..] = [7];
var text: const u8[:] = "static";
fn choose(skip: bool, value: u8[>..]&) {
    if skip { value.clear(); print(0); }
    else { value.clear(); print(text); }
}
fn main() {
    choose(true, source);
    source.push(7);
    text = NEW_VIEW;
    choose(false, source);
}
"""
        for view, status in [('"another literal"', 0), ("source[..]", 1)]:
            with self.subTest(view=view):
                source.write_text(padding + program.replace("NEW_VIEW", view))
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status:
                    # Check the precise branch diagnostic even if the global
                    # store also raises a whole-program error.
                    self.assertIn("array shrink invalidates a reference or holder that is used afterward: `text`",
                                  result.stderr)
                    self.assertIn("else { value.clear(); print(text); }", result.stderr)

    def test_shrink_with_many_distinct_live_views(self):
        source = self.work / "many_views.goose"
        count = 72
        arrays = [f"    var xs{i}: i64[>..<] = [{i}, {i + 1}];" for i in range(count)]
        views = [f"    let view{i} = xs{i}[0..1];" for i in range(count)]
        reads = [f"    total += view{i}[0];" for i in range(count)]
        # All views survive the shrink. The last eight questions exceed the 64-entry cache.
        for target, status in [("spare", 0), ("xs0", 1), ("xs71", 1)]:
            with self.subTest(target=target):
                source.write_text("\n".join([
                    "fn main() {", *arrays, *views, "    var spare: i64[>..<] = [1, 2];",
                    f"    {target}.pop();", "    var total: i64 = 0;", *reads, "    print(total);", "}",
                ]))
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(result.stderr.count("array shrink invalidates a reference or holder"), status)

    def test_mixed_owner_replay_preserves_read_before_shrink(self):
        source = self.work / "mixed_owners.goose"
        source.write_text("""var xs: i64[>..<] = [];
fn reset(xs: i64[>..<]&) {
    var local: i64[>..<] = [];
    let target: i64[>..<]& = if xs.len > 0 { &xs } else { &local };
    let length = target.len;
    target = [length];
}
fn twice(xs: i64[>..<]&) { reset(xs); reset(xs); }
recursive fn outer(again: bool) -> i64 {
    twice(xs);
    if again { xs = [outer(false)]; }
    return 0;
}
fn main() { outer(true); }
""")
        result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        # The recursive call replays reset's read of target before its assignment.
        self.assertRegex(result.stderr, r"(?s)whole assignment reads storage.*array shrink invalidates")

    def test_class_transition_preserves_standalone_arguments_and_errors(self):
        source = self.work / "class_transition.goose"
        # A call past the 4,096-frame concrete limit needs the full read history.
        functions = [f"fn call_{i}() -> i64 {{ {i} }}" for i in range(4100)]
        calls = [f"    call_{i}();" for i in range(len(functions))]
        program = "\n".join([
            "fn standalone(xs: const i64[:], tag: i64&) -> i64 { xs.len + tag }",
            *functions,
            "fn last(xs: i64[>..<]&) -> i64 {",
            "    let view = xs[0..1];",
            "    MUTATE",
            "    return view[0];",
            "}",
            "fn main() {",
            *calls,
            "    var xs: i64[>..<] = [42, 7];",
            "    print(last(xs));",
            "}",
        ])
        for mutation, status in [("", 0), ("xs.pop();", 1)]:
            with self.subTest(mutation=mutation):
                source.write_text(program.replace("MUTATE", mutation))
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(result.stderr.count("array shrink invalidates"), status, result.stderr)

    def test_nested_calls_preserve_argument_roots(self):
        source = self.work / "nested_arguments.goose"
        # The nested calls allocate their own argument lists between x and y.
        program = """fn id(x: i64) -> i64 { x }
fn pick(x: const i64[:], mark: i64, y: const i64[:]) -> const i64[:] { return y; }
fn main() {
    var xs: i64[>..<] = [1, 2];
    var ys: i64[>..<] = [3, 4];
    let result = pick(xs[..], id(id(5)), ys[..]);
    TARGET.pop();
    print(result[0]);
}
"""
        for target, status in [("xs", 0), ("ys", 1)]:
            with self.subTest(target=target):
                source.write_text(program.replace("TARGET", target))
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(result.stderr.count("array shrink invalidates a reference or holder"), status)

    def test_repeated_shrinks(self):
        program = """struct Holder { view: const i64[:], tag: i64 = 0 }
struct Outer { holder: Holder& }
fn main() {
    var xs: i64[>..] = [1, 2, 3];
    var ys: i64[>..] = [4, 5, 6];
    var holder = Holder { view: ys[0..1] };
    var outer = Outer { holder: holder };
    xs.pop();
    xs.pop();
    UPDATE
    xs.pop();
    print(outer.holder.view[0]);
}
"""
        source = self.work / "holder.goose"
        for update, status in [("holder.view = xs[0..1];", 1),
                               ("holder.view = ys[0..1];", 0), ("holder.tag = 42;", 0)]:
            with self.subTest(update=update):
                source.write_text(program.replace("UPDATE", update))
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status:
                    self.assertIn("array shrink invalidates a reference or holder", result.stderr)

    def test_replayed_shrink_after_taking_a_new_reference(self):
        # Exceed the large-input threshold for separate shrink propagation.
        padding = "".join(f"fn pad{i}(n: i64) -> i64 {{ return n + {i}; }}\n" for i in range(5000))
        source = self.work / "replay.goose"
        program = """fn clear(a: i64[>..<]&) { a.clear(); }
fn twice(a: i64[>..<]&, b: i64[>..<]&, pick: bool) {
    var selected .= a;
    if pick { selected .= b; }
    clear(selected);
    selected.push(9);
    let kept .= selected[0];
    ORDER
}
fn main() {
    var a: i64[>..<] = [1];
    var b: i64[>..<] = [2];
    twice(a, b, true);
}
"""
        for order, status in [("print(kept); clear(selected);", 0), ("clear(selected); print(kept);", 1)]:
            with self.subTest(order=order):
                source.write_text(program.replace("ORDER", order) + padding)
                result = subprocess.run([goose_stats.GOOSE, source, "--check"], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status:
                    self.assertIn("array shrink invalidates a reference or holder that is used afterward: `kept`",
                                  result.stderr)
