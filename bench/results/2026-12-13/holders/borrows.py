"""Compare lifetime checking across calls that can invalidate a view."""

import collections
import concurrent.futures as cf
import hashlib
import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TEMPLATE = """struct Box { data: u8[SIZE]& }
var global_data: u8[SIZE] = [65, 66, 67, 68];
fn change(x: u8[SIZE]&) -> i64 { CHANGE return x.len; }
fn pass(x: u8[SIZE]&) -> i64 { return change(x); }
fn through(b: Box&) -> i64 { return pass(b.data); }
fn total(v: const u8[:]) -> i64 { var t: i64 = 0; for n in v { t += n; } return t; }
fn mix(v: const u8[:], n: i64) -> i64 { return total(v) + n; }
fn exercise(x: u8[SIZE]&, y: u8[SIZE]&, cond: bool) -> i64 {
    let box = Box { data: x };
    FIRST
    NEXT
}
fn main() {
    var a: u8[SIZE] = [65, 66, 67, 68];
    var b: u8[SIZE] = [69, 70, 71, 72];
    print(exercise(ARGS, true));
}
"""
changes = {
    ">..": ["x = [];", "x = [1, 2];"],
    ">..<": ["x.clear();", "x.pop();", "x.resize(1);", "x = [1, 2];"],
}
first = [
    "change(x);",
    "through(box);",
    "if cond { pass(y); } else { pass(x); }",
    "pass(x); change(x); pass(y);",
]
next_uses = [
    "pass(x); return y.len;",
    "if cond { pass(x); } return x.len;",
    "let v = x[..]; pass(x); return total(v);",
    "let v = x[..]; let n = total(v); pass(x); return n;",
    "let v = y[..]; pass(x); return total(v);",
    "var v: u8[:] = y[..]; if cond { v = x[..]; } through(box); return total(v);",
    "var v: u8[:] = x[..]; v = y[..]; through(box); return total(v);",
    "let v = x[..]; if cond { pass(x); return 0; } return total(v);",
    "let v = x[..]; if cond { return total(v); } pass(x); return 0;",
    "let v = x[..]; if cond { pass(x); } return total(v);",
    "return mix(x[..], through(box));",
    "return mix(y[..], change(x));",
    "let v = global_data[..]; pass(x); return total(v);",
    "let v = box.data[..]; through(box); return total(v);",
    "for i in 2 { let v = y[..]; if cond { pass(x); } if i == 1 { return total(v); } } return 0;",
    "for i in x { if cond { through(box); } else { return i; } } return 0;",
]


def cases():
    for size, operations in changes.items():
        for op, before, use, args in itertools.product(
            operations, first, next_uses, ["a, b", "a, a", "global_data, b", "a, global_data"]
        ):
            yield (
                TEMPLATE.replace("SIZE", size)
                .replace("CHANGE", op)
                .replace("FIRST", before)
                .replace("NEXT", use)
                .replace("ARGS", args)
            )


    for target, setup, kind in [
        ("x", "a", "u8"),
        ("x", "b", "u8"),
        ("y", "global_data", "u8"),
        ("x", "data", "u16"),
        ("y", "data", "u16"),
    ]:
        for nested, op, before, view in itertools.product(
            (False, True), changes[">.."], first, ("a", "b", "global_data", "unused")
        ):
            leaf = f"struct Leaf {{ v: {kind}[:] }}"
            holder = "struct Holder { inner: Leaf& }" if nested else ""
            parameter = "h: Holder&" if nested else "h: Leaf&"
            argument = "h" if nested else "leaf"
            result = "h.inner.v.len" if nested else "h.v.len"
            s = (leaf + "\n" + holder + "\n" + TEMPLATE).replace("SIZE", ">..")
            s = s.replace("CHANGE", op).replace("FIRST", before)
            s = s.replace("cond: bool", parameter + ", cond: bool")
            s = s.replace(
                "print(exercise(ARGS, true));",
                "var data: u16[>..] = [1, 2];\n"
                f"    let leaf = Leaf {{ v: {setup}[..] }};\n"
                + ("    let h = Holder { inner: leaf };\n" if nested else "")
                + f"    print(exercise(a, b, {argument}, true));",
            )
            source = {"a": "x", "b": "y"}.get(view, view)
            keep = "" if view == "unused" else f"let v = {source}[..]; "
            use = "" if view == "unused" else " + total(v)"
            yield s.replace("NEXT", f"{keep}pass({target}); return {result}{use};")


def digest(b):
    return hashlib.sha256(b).hexdigest()


def compare(key):
    i, s = key
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "test.goose"
        src.write_text(s)
        out = Path(tmp) / "program.wasm"

        def single(tool):
            out.unlink(missing_ok=True)
            r = subprocess.run(
                [
                    tool,
                    src,
                    "--jobs",
                    "1",
                    "--stdlib",
                    "stdlib",
                    "--wasm-memory64",
                    "-O2",
                    "-o",
                    out,
                ],
                check=False,
                capture_output=True,
                timeout=60,
            )
            assert r.returncode in (0, 1), r.stderr[:300]
            data = r.stderr.replace(str(src).encode(), b"test.goose")
            return (
                r.returncode,
                r.stdout,
                data,
                out.read_bytes() if out.exists() else b"",
            )

        x, y = map(single, tools)
        if x != y:
            print("DIFF", i, s, x[0], x[2][:600], y[0], y[2][:600], flush=True)
            return (i, "difference", None)
        return (i, x[0], digest(x[1] + x[2] + x[3]))


if __name__ == "__main__":
    tools = [Path(x).resolve() for x in sys.argv[1:3]]
    os.environ["GOOSEW_DAEMON"] = "0"
    with cf.ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(compare, enumerate(cases())))
    counts = collections.Counter(str(k) for _, k, _ in rows)
    print(counts)
    Path(sys.argv[3]).write_text(
        json.dumps(
            {
                "sha256": [digest(t.read_bytes()) for t in tools],
                "counts": counts,
                "cases": digest("".join(cases()).encode()),
                "responses": digest(repr(rows).encode()),
            },
            indent=2,
        )
        + "\n"
    )
    assert not counts.get("difference")
