"""Compare full diagnostics and generated files for scalar conversions and calls."""

import collections
import concurrent.futures
import hashlib
import itertools
import random
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

old, new, library, output = (Path(a).resolve() for a in sys.argv[1:5])
integers = "i8 i16 i32 i64 u8 u16 u32 u64".split()


def programs():
    for src, dst in itertools.product(integers, repeat=2):
        prefix = f"""
struct Box {{ n: {src} }}
let k: {src} = 3;
fn recv(x: {dst}) -> {dst} {{ return x; }}
fn go(x: {src}, b: Box&, a: {src}[:]) -> {dst} {{
    let local = x;
    let fixed: {src} = 2;
"""
        suffix = f"""
}}
fn main() {{
    var b = Box {{ n: 1 }};
    var a: {src}[1] = [3];
    print(go(0, b, a[..]));
}}
"""
        for expr, call in itertools.product(
            ("x", "k", "local", "fixed", "b.n", "a[0]", "3 as " + src,
             "x + 1", "x << 1", "~x", "if x == 0 { x } else { k }"),
            (False, True),
        ):
            value = "recv(" + expr + ")" if call else expr
            yield "integer", prefix + "    return " + value + ";" + suffix

    def wrap(expr, dst, decl=""):
        return f"""
{decl}
fn recv(x: {dst}) -> {dst} {{ return x; }}
fn main() {{ let y: {dst} = recv({expr}); print(y); }}
"""

    for dst, expr in itertools.product(
        integers + ["f32", "f64"],
        ("0", "-1", "127", "128", "255", "256", "65535", "65536", "2147483648",
         "9223372036854775807", "18446744073709551615", "1.25", "~0", "~3",
         "1 << 8", "(1 << 9) - 1", "0 - ~1", "1 + ~2", "if true { ~2 } else { 0 }",
         "if false { 1 } else { 2 }", "(if true { 1 } else { 2 }) + 1"),
    ):
        yield "direct", wrap(expr, dst)
        for decl in ("let k = ", "let k: i64 = ", "let k: u8 = "):
            yield "global", wrap("k", dst, decl + expr + ";")

    for typ, ref, body in itertools.product(
        ["i64", "const i64", "Box", "const Box"],
        ["&", "?"],
        ["send(x)", "send(&x)", "send(x, 3)", "send(null)", "x.send()"],
    ):
        for extra in ("", "fn send(x: i64) -> i64 { return x; }"):
            yield "reference", f"""
struct Box {{ n: i64 }}
fn send(x: {typ}{ref}, n: i64 = 2) -> i64 {{ return n; }}
{extra}
fn run(x: {typ}{ref}) -> i64 {{ return {body}; }}
fn main() {{ var n = 1; var b = Box {{ n: 2 }}; print(run({'b' if 'Box' in typ else 'n'})); }}
"""

    for i in range(16):
        yield "narrowing", """
fn add(x: i64&, y: i64&) -> i64 { return x + y; }
fn run(x: i64?, y: i64?) -> i64 {
    (x != null && y != null).assert();
    return add(x, y);
}
fn main() { var a = INTEGER; var b = 2; print(run(a, b)); }
""".replace("INTEGER", str(i))
    for test, action in itertools.product(
        ["x", "x != null", "x != null && y != null", "x == null || y != null"],
        ["assert({});", "({}).assert();", "if {} {{ return add(x, y); }}", "if !({}) {{ return 0; }}"],
    ):
        yield "narrowing", """
fn add(x: i64&, y: i64&) -> i64 { return x + y; }
fn run(x: i64?, y: i64?) -> i64 {
    ACTION
    return add(x, y);
}
fn main() { var a = 1; var b = 2; print(run(a, b)); }
""".replace("ACTION", action.replace("{}", test))

    for src, dst, expr in itertools.product(
        ("u8[:]", "const u8[:]", "u8[3]&", "const u8[3]&"),
        ("u8[:]", "const u8[:]", "u8[3]&", "const u8[3]&"),
        ("a", "a[..]", "a[1..]", '"hey"', "if true { a } else { a }"),
    ):
        yield "slice", f"""
fn length(v: {dst}) -> i64 {{ return v.len; }}
fn run(a: {src}) -> i64 {{ return length({expr}); }}
fn main() {{ var a: u8[3] = [1,2,3]; print(run(a)); }}
"""


def compare(case):
    i, (name, text) = case
    mode = ("check", "wasm32", "wasm64", "c")[i % 4]
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "case.goose"
        src.write_text(text)
        target = Path(tmp) / ("out.c" if mode == "c" else "out.wasm")
        args = [src.name, "--stdlib", library, "--jobs", "1", "-O2"]
        if mode == "check":
            args.append("--check")
        else:
            if mode == "c":
                args.extend(["--target", "native"])
            if mode == "wasm64":
                args.append("--wasm-memory64")
            args.extend(["-o", target.name])

        def run(exe):
            target.unlink(missing_ok=True)
            result = subprocess.run([exe, *args], cwd=tmp, capture_output=True, timeout=30)
            if result.returncode not in (0, 1):
                raise ValueError((text, result.returncode, result.stderr[:300]))
            content = target.read_bytes() if mode != "check" and not result.returncode else b""
            return result.returncode, result.stdout, result.stderr, hashlib.sha256(content).hexdigest()

        before, after = run(old), run(new)
        if before != after:
            raise ValueError((mode, text, before, after))
        return name, mode, before[0], hashlib.sha256(repr(before).encode()).hexdigest()


os.environ["GOOSEW_DAEMON"] = "0"
cases = list(programs())
random.Random(42).shuffle(cases)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
    rows = list(executor.map(compare, enumerate(cases)))
counts = collections.Counter()
for name, mode, code, _ in rows:
    counts[f"{name}/{mode}/{code}"] += 1
assert all(counts[f"{group}/{mode}/0"] for group, mode in itertools.product(
    ("integer", "direct", "global", "reference", "narrowing", "slice"), ("check", "c", "wasm32", "wasm64")
))
data = {
    "sha256": [hashlib.sha256(tool.read_bytes()).hexdigest() for tool in (old, new)],
    "cases": hashlib.sha256(repr(cases).encode()).hexdigest(),
    "responses": hashlib.sha256(repr(rows).encode()).hexdigest(),
    "total": len(rows),
    "counts": dict(sorted(counts.items())),
}
output.write_text(json.dumps(data, indent=2) + "\n")
print(len(rows), collections.Counter(code for _, _, code, _ in rows))
