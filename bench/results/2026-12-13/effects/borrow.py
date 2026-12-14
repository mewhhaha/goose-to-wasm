"""Cross-check lifetime diagnostics and valid program output for slices returned through references."""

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
fn view(b: Box&, i: i64) -> u8[:] { GET }
fn again(b: Box&, i: i64) -> u8[:] { return view(b, i); }
fn total(v: const u8[:]) -> i64 { var t: i64 = 0; for n in v { t += n; } return t; }
fn add(v: u8[:]) -> i64 { if v.len > 0 { v[0] = 90; } return v.len; }
fn first(x: const u8[:], n: i64) -> i64 { return x.len + n; }
fn use(b: Box&) -> i64 { BODY }
fn borrow() -> u8[:] { var a: u8[SIZE] = [65, 66, 67]; var b = Box { data: a }; BORROW }
fn main() {
    var a: u8[SIZE] = [65, 66, 67];
    var b = Box { data: a };
    print(use(b), " ", total(borrow()));
}
"""
getters = [
    "return b.data[i..];",
    'if i == 0 { return ""; } return b.data[i..];',
    "let v = b.data[i..]; return v;",
    "return b.data[..i];",
    "if i >= b.data.len { return b.data[..]; } return b.data[i..];",
    "var local: u8[SIZE] = [0]; if i == 0 { return local[..]; } return b.data[i..];",
]
uses = [
    "return total(ARG);",
    "let v = ARG; return total(v);",
    "return add(ARG);",
    "let v = ARG; b.data.push(69); return total(v);",
    "let v = ARG; b.data = []; return total(v);",
    "let v = ARG; b.data.clear(); return total(v);",
    "return first(ARG, add(ARG));",
    "return ARG.len;",
    "return total(ARG[0..]);",
    "if b.data.len == 2 { return ARG.len; } return total(ARG);",
]
borrows = [
    'return "";',
    "return view(b, 1);",
    "return again(b, 1);",
    "let v = view(b, 1); return v;",
]


def cases():
    for size, g, u, a, b in itertools.product(
        [">..", ">..<"], getters, uses, ["view(b, 1)", "again(b, 1)"], borrows
    ):
        if size == ">.." and "clear()" in u:
            continue
        yield (
            TEMPLATE.replace("GET", g)
            .replace("BODY", u.replace("ARG", a))
            .replace("BORROW", b)
            .replace("SIZE", size)
        )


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
