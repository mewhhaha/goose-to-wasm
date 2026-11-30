"""Compare qualified call binding and ordered fallback with ordinary checking."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def program(first_call, nested):
    leaf = """
const force_layout: i64[4] = [0, 0, 0, 0];
fn early(x: i64) -> i64 { return x + 2; }
fn offsets::step(x: i64) -> i64 { return x + 3; }
fn ambiguous::step(x: i64) -> i64 { return x + 2; }
fn ambiguous::step(x: f64) -> i64 { return 6; }
deprecated "ordered warning" fn retired::step(x: i64) -> i64 { return x + 3; }
fn shape<T>(x: T) -> T { return x; }
var count: i64 = 0;
fn effects::step(x: i64) -> i64 { count += 1; return x + count; }
"""
    wrappers = "".join(
        f"fn wrapper{i}(x: i64) -> i64 {{\n"
        "    if x < 0 { return early(x); }\n"
        "    let prefix = x + 1;\n"
        "    let prior = early(prefix);\n"
        + ("    let after = early(prefix) + " if nested else "    let after = ")
        + f"{first_call if i == 0 else 'offsets::step'}(prior)"
        + (" + early(prior) + offsets::step(prefix);\n" if nested else ";\n") +
        "    return prefix + after;\n"
        "}\n" for i in range(76)
    )
    main = "fn main() { print(shape(6), wrapper0(9), wrapper15(3), shape(2.5), wrapper43(-1), wrapper75(0)); }\n"
    return leaf + wrappers + main


def observe(comp, entry, stdlib, work, *, jobs, resumed, case, target, ir=False):
    env = dict(os.environ, GOOSE_CHECK_WIDE_BODIES="1", GOOSE_CHECK_BATCH_STATS="1")
    env.pop("GOOSE_CHECK_PARALLEL_FIELDS", None)
    env.pop("GOOSE_CHECK_CALL_CONTINUATIONS", None)
    env.pop("GOOSE_CHECK_PREPARED_CALLS", None)
    env.pop("GOOSE_CHECK_PREBIND_QUALIFIED", None)
    if resumed:
        env["GOOSE_CHECK_PREPARED_CALLS"] = "1"
        env["GOOSE_CHECK_PREBIND_QUALIFIED"] = "1"
        env["GOOSE_CHECK_CALL_CONTINUATIONS"] = "1"
    cmd = [comp, entry, "--stdlib", stdlib, "--target", target, "-O0", "--jobs", str(jobs)]
    if target == "wasm-direct":
        cmd += ["--wasm-memory64", "--wasm-max-pages", "65536"]
    out = work / ("output.c" if target == "native" else "output.wasm")
    out.unlink(missing_ok=True)
    cmd.extend(["--dump-ir"] if ir else ["-o", out])
    result = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=150)
    instrumentation, stderr = [], []
    for line in result.stderr.splitlines(keepends=True):
        if line.startswith((b"widened body", b"body precheck", b"body continuations", b"prepared calls")):
            instrumentation.append(line.decode().strip())
        else:
            stderr.append(line)
    exit_code = 1 if case == "missing" else 0
    assert result.returncode == exit_code, (case, jobs, resumed, b"".join(stderr).decode()[:3000])
    exact = {"stdout": digest(result.stdout), "stderr": digest(b"".join(stderr)),
             "output": digest(out.read_bytes()) if out.exists() else None}
    return dict(jobs=jobs, resumed=resumed, case=case, target=target, ir=ir, **exact,
                instrumentation=instrumentation), exact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    comp = args.compiler.resolve()
    stdlib = args.stdlib.resolve()
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-continuation-witness-") as tmp:
        work = Path(tmp)
        entry = work / "witness.goose"
        for case, target, ir in [
            ("resolved", "wasm-direct", True),
            ("resolved", "wasm-direct", False),
            ("resolved", "native", False),
            ("overloaded", "wasm-direct", True),
            ("nested", "wasm-direct", True),
            ("nested", "wasm-direct", False),
            ("nested", "native", False),
            ("effectful", "wasm-direct", True),
            ("effectful", "native", False),
            ("deprecated", "wasm-direct", False),
            ("missing", "wasm-direct", False),
        ]:
            name = {"resolved": "offsets::step", "nested": "offsets::step",
                    "overloaded": "ambiguous::step", "effectful": "effects::step",
                    "deprecated": "retired::step", "missing": "absent::step"}[case]
            entry.write_text(program(name, nested=case in ("nested", "effectful")))
            reference = None
            for jobs, resumed in [(1, False), (2, True), (8, False), (8, True)]:
                row, exact = observe(comp, entry, stdlib, work, jobs=jobs, resumed=resumed,
                                     case=case, target=target, ir=ir)
                if reference is None:
                    reference = exact
                assert exact == reference, row
                if resumed:
                    stats = "\n".join(row["instrumentation"])
                    assert re.search(r"prebound-calls=[1-9]\d*", stats), row
                rows.append(row)
            print(f"{case}, {target}, IR={ir} matched", flush=True)
    args.out.write_text(json.dumps(dict(binary=digest(comp.read_bytes()), rows=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
