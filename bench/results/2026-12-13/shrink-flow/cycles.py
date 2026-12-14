"""Compare complete compiler responses on direct and mutual recursive borrows."""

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


def cases():
    if "--large" not in sys.argv:
        yield from inputs()
        return
    filler = "fn arithmetic(x: i64) -> i64 { var k = x;\n" + "k += 1;\n" * 12300 + "return k; }\n"
    for i, program in enumerate(inputs()):
        if (i // 3) % 31 == 0:
            yield filler + program.replace("print(down(", "print(arithmetic(10)); print(down(")


def inputs():
    args = ["a, b", "a, a", "a, g", "g, b", "g, g"]
    pairs = ["x, y", "y, x", "x, x", "y, y"]
    changes = ["x.clear();", "y.resize(1);", "x.pop();", "x = [8, 9];", "g.clear();"]
    ways = [
        ("let v = y[..];", "return t + v.len;"),
        ("let v = x[..];", "return t + v.len;"),
        ("let v = g[..];", "return t + v.len;"),
        ("let v = y[..]; let k = v.len;", "return t + k;"),
        ("let v = View { p: x[..] };", "return t + v.p.len;"),
        ("var v: u8[:] = y[..]; if n == 1 { v = x[..]; }", "return t + v.len;"),
    ]
    for actuals, forward, op, (hold, use), route in itertools.product(
        args, pairs, changes, ways, range(3)
    ):
        params = "x: u8[>..<]&, y: u8[>..<]&, n: i64"
        target = "down" if route == 0 else "across"
        hop = ""
        if route == 1:
            hop = f"recursive fn across({params}) -> i64 {{ return down(x, y, n); }}"
        if route == 2:
            hop = f"""recursive fn across({params}) -> i64 {{
    let a = Box {{ data: x }};
    let b = Box {{ data: y }};
    return forward(a, b, n);
}}
recursive fn forward(a: Box&, b: Box&, n: i64) -> i64 {{
    if n > 10 {{ return down(b.data, a.data, n - 2); }}
    return down(a.data, b.data, n);
}}"""
        yield f"""struct Box {{ data: u8[>..<]& }}
struct View {{ p: u8[:] }}
var g: u8[>..<] = [1, 2, 3];
recursive fn down({params}) -> i64 {{
    if n <= 0 {{ {op} return y.len; }}
    {hold}
    let t = {target}({forward}, n - 1);
    {use}
}}
{hop}
fn main() {{
    var a: u8[>..<] = [1, 2, 3];
    var b: u8[>..<] = [4, 5, 6];
    print(down({actuals}, 3));
}}
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compare(key):
    i, source = key
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "test.goose"
        src.write_text(source)
        out = Path(tmp) / "program.wasm"

        def run(tool):
            out.unlink(missing_ok=True)
            result = subprocess.run(
                [tool, src, "--jobs", "1", "--stdlib", "stdlib", "--wasm-memory64",
                 "-O2", "-o", out],
                capture_output=True,
                timeout=60,
            )
            data = result.stderr.replace(str(src).encode(), b"test.goose")
            assert result.returncode in (0, 1), data[:300]
            trace = []
            text = []
            for line in result.stdout.splitlines(keepends=True):
                if line.startswith(b"FLOW "):
                    trace.append(line.strip().decode().split()[1:])
                else:
                    text.append(line)
            return (
                result.returncode, b"".join(text), data,
                out.read_bytes() if out.exists() else b"",
            ), trace

        (before, _), (after, trace) = map(run, tools)
        if before != after:
            print("DIFF", i, source, before[:3], after[:3], flush=True)
            return i, "difference", "", "diff", False
        state = "normal"
        back = False
        for line in trace:
            state = line[0]
            if state == "joined":
                back = int(line[2]) > 0
        if before[0] == 1 and not any(
            x in before[2] for x in (b"shrink", b"reference", b"borrow", b"alias")
        ):
            print("OTHER", i, before[2][:160], flush=True)
        return i, before[0], digest(b"".join(before[1:])), state, back


if __name__ == "__main__":
    tools = [Path(x).resolve() for x in sys.argv[1:3]]
    os.environ["GOOSEW_DAEMON"] = "0"
    with cf.ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(compare, enumerate(cases())))
    counts = collections.Counter(str(k) for _, k, _, _, _ in rows)
    result = {
        "sha256": [digest(t.read_bytes()) for t in tools],
        "counts": counts,
        "cases": digest("".join(cases()).encode()),
        "responses": digest(repr([r[:3] for r in rows]).encode()),
        "paths": collections.Counter(f"{k}/{s}" for _, k, _, s, _ in rows),
        "back_edges": collections.Counter(str(k) for _, k, _, _, b in rows if b),
    }
    print(counts, result["paths"], result["back_edges"])
    Path(sys.argv[3]).write_text(json.dumps(result, indent=2) + "\n")
    assert not counts.get("difference")
