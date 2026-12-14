"""Compare identifier spelling, diagnostics and lookup on two host compilers."""

import random
import subprocess
import sys
import tempfile
from collections import Counter
from itertools import permutations, product
from pathlib import Path

base, new, library = map(lambda x: Path(x).resolve(), sys.argv[1:4])
rng = random.Random(44)
counts = Counter()
diffs = 0


def check(mode, s, *, valid=False):
    global diffs
    if isinstance(s, str):
        s = s.encode()
    src.write_bytes(s)

    def one(exe):
        cmd = [exe, src, "--stdlib", library, "--jobs", "1", *mode.split()]
        r = subprocess.run(cmd, capture_output=True, timeout=10)
        assert r.returncode in (0, 1, 2), (cmd, r, s[:120])
        return r.returncode, r.stdout, r.stderr

    a, b = one(base), one(new)
    if valid:
        assert a[0] == 0, (a[0], a[2][:600])
    counts[(mode, a[0])] += 1
    if a != b:
        diffs += 1
        print("Difference", mode, s[:100], a[0], b[0])
        for x, y in zip(a[1:], b[1:]):
            if x != y:
                print(x[:320], y[:320])
        if diffs >= 10:
            raise SystemExit(1)


with tempfile.TemporaryDirectory() as work:
    src = Path(work) / "probe.goose"
    # Every byte, both as a token and inside a character literal.
    for i in range(256):
        c = bytes([i])
        check("--tokens", b"alpha " + c + b" beta\r\n")
        check("--tokens", b"'" + c + b"' 'a' 20\n")
    for s in (
        "//line\rnext",
        "/* a\r\n /* x */ */",
        "/* a\r */",
        "/* /",
        "//abc\n_",
        "a\x00b",
        "'''",
        "''",
        "'x'",
        "\\",
        "0x1.8P2",
        "0e+",
        "_0 01_0 0x 0xff 1.01 20..21 1e-2",
        "\r",
    ):
        check("--tokens", s)
    punct = ":.!=+-*&|%<>^"
    for c in punct:
        check("--tokens", " ".join(c + b + d for b, d in product(punct, repeat=2)))
    for n in range(1, 30):
        check(
            "--tokens",
            " ".join(
                ("9" * n) + suffix
                for suffix in ("", "_9", ".9", ".f", "p1", "e2", "e-3", "_", "x", "E+", "..", "u8")
            ),
        )
    ctx = "inline checkfree trusted deprecated coro linear from upto root yield resume assert _ void len cap main src_file".split()
    more = "recursive recurSive namespace thread_fn thread_f thread_fN thread_fn0 continue if in break const while fn true i64 import for else struct enum match loop block defer".split()
    ids = ctx + more + [w + s for w in more + ctx for s in ("a", "0", "_", "e", "000000000")]
    check("--tokens", " ".join(ids))
    for w in ctx + more:
        check("--parse", f"fn main() {{ let {w} = 4; let x = {w}; }}")
        check("--parse", f"{w} fn a() {{}} fn main() {{ a(); }}")
    for w in ("inline", "checkfree", "deprecated", "trusted", "coro"):
        for second in ("@", "inline", "trusted", "checkfree", "deprecated", "coro"):
            check("--parse", f"{w} {second} fn f() {{}}")
    # Both names hash to 0xcac76afe with FNV-1a. Use different types so
    # either accidental aliasing or a missed lookup changes the result.
    check(
        "--check",
        "let long_name_fe6a66c3505: i64 = 7; let long_name_313a95663fa: bool = true;\n"
        "fn main() { assert(long_name_313a95663fa && long_name_fe6a66c3505 == 7); }",
        valid=True,
    )
    # Exercise several table growth steps with a mix of lengths and repeated names.
    names = [f"x{i}" if i % 2 else f"shared_prefix_name{i}" for i in range(6200)]
    src1 = "".join(f"let {name}: i64 = {i};\n" for i, name in enumerate(names))
    rng.shuffle(names)
    check(
        "--check",
        src1
        + "fn main() { var acc: i64 = 0;\n"
        + "".join(f"acc += {v};\n" for v in names)
        + "assert(acc > 0); }",
        valid=True,
    )
    for a, b in permutations(
        [
            "let NAME: i64 = 4;",
            "fn NAME() -> i64 { 2 }",
            "struct NAME { val: i64 }",
            "namespace NAME { fn inner() -> i64 { 3 } }",
        ],
        2,
    ):
        for name in ("X", "longerIdentifier", "trusted"):
            for expr in ("NAME", "NAME()", "NAME::inner()", "NAME {val: 1}.val"):
                check(
                    "--check",
                    f"{a}\n{b}\nfn main() {{ let answer = {expr}; }}".replace("NAME", name),
                )
    for i in range(50):
        ident = rng.choice(ctx + ["aa", "testingIdentifier"])
        body = f"let k = {ident};"
        for j in range(1 + i % 6):
            body = f"if true {{ let {ident} = {j}; {body} }} let r{j} = {ident};"
        check(
            "--check",
            f"let {ident}: i64 = 1; fn apply({ident}: i64) {{ {body} }} fn main() {{ apply(8); }}",
        )
print(dict(counts), "total", sum(counts.values()), "differences", diffs)
assert not diffs
