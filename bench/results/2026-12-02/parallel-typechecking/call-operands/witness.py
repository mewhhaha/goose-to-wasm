#!/usr/bin/env python3
"""Use prepared member operands while preserving shadowing and call effects."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


PROGRAM = """
struct Part { length: i64 }
struct Whole { part: Part }
var total: i64 = 0;
fn take(n: i64) -> i64 { total += n; return total; }
fn size(value: const Whole&) -> i64 { return value.part.length; }
fn size(value: i64) -> i64 { return value; }
fn use(value: const Whole&, other: i64) -> i64 {
    let before = take(value.part.length);
    {
        SHADOW
        let changed = take(value.part.length);
        print(changed);
    }
    return take(value.size()) + take(other) + before;
}
fn main() {
    let value = Whole { part: Part { length: 3 } };
    print(use(value, 7));
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "stdlib", "report"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--mode", default="1", choices=("1", "parallel"))
    args = parser.parse_args()
    compiler, stdlib = args.compiler.resolve(), args.stdlib.resolve()
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-operand-witness-") as tmp:
        work = Path(tmp)
        entry = work / "call_operands.goose"
        # Keep the checker past the normal minimum size while leaving the
        # relevant receiver and argument paths easy to inspect.
        padding = "".join(f"fn unused_{i}(x: i64) -> i64 {{ return (x + 1) * (x + 2); }}\n"
                          for i in range(1200))
        for case, declaration in {
            "parameter": "",
            "shadowed": "let value = Whole { part: Part { length: 11 } };",
            "invalid-shadow": "let value = 11;",
        }.items():
            entry.write_text(PROGRAM.replace("SHADOW", declaration) + padding)
            for kind in ("wasm", "ir", "native"):
                env = dict(os.environ, GOOSE_CHECK_BATCH_STATS="1")
                output = work / ("output.c" if kind == "native" else "output.wasm")
                target = "native" if kind == "native" else "wasm-direct"
                cmd = [compiler, entry, "--stdlib", stdlib, "--target", target, "-O0", "--jobs", "8",
                       "--library", "--reachable-program"]
                if target == "wasm-direct":
                    cmd += ["--wasm-memory64", "--wasm-max-pages", "65536"]
                cmd += ["--dump-ir"] if kind == "ir" else ["-o", output]
                expected = None
                for mode in ("", args.mode):
                    env["GOOSE_CHECK_CALL_OPERANDS"] = mode
                    output.unlink(missing_ok=True)
                    result = subprocess.run(cmd, env=env, cwd=work, capture_output=True, timeout=30)
                    stats, diagnostic = [], []
                    for line in result.stderr.splitlines(keepends=True):
                        if line.startswith((b"call operand ", b"body precheck ")):
                            stats.append(line.decode().strip())
                        else:
                            diagnostic.append(line)
                    binary = output.read_bytes() if output.exists() else result.stdout
                    key = (result.returncode, hashlib.sha256(binary).hexdigest(),
                           hashlib.sha256(b"".join(diagnostic)).hexdigest())
                    assert result.returncode == int(case == "invalid-shadow"), b"".join(diagnostic)
                    if expected is None:
                        expected = key
                    assert key == expected, (case, kind, mode, key, expected)
                    if mode:
                        hits = [int(x.split("=")[1]) for x in stats if x.startswith("call operand hits=")]
                        assert len(hits) == 1 and hits[0] > 0, (case, kind, stats)
                    rows.append(dict(case=case, kind=kind, mode=mode or "ordinary", result=key, stats=stats))
    args.report.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
