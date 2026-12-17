"""Exercise both exits from the native overlap on syntax trees large enough to start it."""

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

src = """struct S { a: i64[4], b: i64[4] }
var s = S { a: [1, 2, 3, 4], b: [5, 6, 7, 8] };
recursive fn at(a: i64[4]&, r: i64&, n: i64) -> i64 {
    if n == 0 { return at(s.a, s.b[3], 1); }
    return a.index_of(r, "outside");
}
fn main() {
    var t: i64[4] = [1, 2, 3, 4];
    print(at(t, t[2], 0));
}
"""
with tempfile.TemporaryDirectory() as work:
    f = Path(work) / "sample.goose"
    wasm = f.with_suffix(".wasm")
    for scenario, text in [
        ("checked", src),
        ("invalid", src.replace(', "outside"', "")),
        ("ordinary", src.replace("s.b[3]", "s.a[3]")),
    ]:
        f.write_text(
            text
            + "".join(
                f"fn extra{i}(arg: i64) -> i64 {{ return arg + {i}; }}\n"
                for i in range(5000)
            )
        )
        for jobs in ["2", "auto"]:
            for n, exe in enumerate([sys.argv[1]] + [sys.argv[2]] * 4):
                wasm.unlink(missing_ok=True)
                p = subprocess.run(
                    [
                        exe,
                        f,
                        "--stdlib",
                        "stdlib",
                        "--target",
                        "wasm-direct",
                        "--wasm-memory64",
                        "--wasm-max-pages",
                        "4194304",
                        "-O2",
                        "--jobs",
                        jobs,
                        "-o",
                        wasm,
                    ],
                    capture_output=True,
                    check=False,
                    timeout=30,
                )
                assert (p.returncode != 0) == (scenario == "invalid"), p.stderr[:500]
                if scenario == "invalid":
                    assert b"index_of" in p.stderr, p.stderr[:500]
                row = (
                    p.returncode,
                    p.stdout,
                    p.stderr,
                    hashlib.sha256(wasm.read_bytes()).hexdigest()
                    if wasm.exists()
                    else None,
                )
                if n == 0:
                    original = row
                else:
                    assert row == original, (scenario, row[0], row[2][:250], row[3])
            print(scenario, jobs, row[0], row[3], flush=True)
