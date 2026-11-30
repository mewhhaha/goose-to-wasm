"""Verify parallel receiver, record and call preparation against serial outputs."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(comp, entry, stdlib, root, jobs, *, target="wasm-direct", extra=(), env=None):
    out = root / ("test.c" if target == "native" else "test.wasm")
    out.unlink(missing_ok=True)
    command = [comp, entry, "--stdlib", stdlib, "--target", target, "--jobs", str(jobs), "-O0"]
    if target == "wasm-direct":
        command += ["--wasm-memory64", "--wasm-max-pages", "65536"]
    command += list(extra)
    if "--check" not in command and "--dump-ir" not in command:
        command += ["-o", out]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=120)
    diagnostics, instrumentation = [], []
    for line in result.stderr.splitlines(keepends=True):
        if line.startswith((b"parallel field ", b"body precheck ", b"widened body candidates=")):
            instrumentation.append(line.decode().strip())
        else:
            diagnostics.append(line)
    return dict(exit=result.returncode, output=digest(out.read_bytes()) if out.exists() else None,
                stdout=digest(result.stdout), stderr=digest(b"".join(diagnostics)),
                instrumentation=instrumentation), b"".join(diagnostics), out


def summary(value):
    return {k: v for k, v in value.items() if k != "instrumentation"}


def fictional_source():
    inner = "struct Interior { " + ", ".join(f"v{i}: i64 = {i}" for i in range(8)) + " }\n"
    outer = "struct Wide { child: Interior = Interior { .. }, pad 1, " + ", ".join(
        f"f{i}: i64 = {i}" for i in range(32)) + " }\n"
    helpers = """
fn say(n: i64) -> i64 { print(n); return n; }
fn metric(a: const Wide&, n: i64 = 12) -> i64 { return a.f0 + n; }
fn combine<T>(val: T) -> T { return val; }
fn shad(a: const Wide&) -> i64 {
    let n = a.f31;
    { let a = Interior { v3: 90, .. }; return n + a.v3; }
}
"""
    funcs = "".join(
        f"fn part{i}(a: const Wide&) -> i64 {{ return a.child.v7 + a.f31 + a.metric({i}); }}\n"
        for i in range(960)
    )
    main = """
fn main() {
    var item = Wide { f0: say(3), f31: say(9), .. };
    print(shad(item), item.metric(), combine(part959(item)));
}
"""
    return inner + outer + helpers + funcs + main


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, required=True)
    p.add_argument("--aot", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("config", nargs="+", help="label=/path/to/executable; first controls comparisons")
    a = p.parse_args()
    workspace = a.workspace.resolve()
    host = a.aot.resolve()
    stdlib = workspace / "stdlib"
    configs = [(label, Path(path).resolve()) for label, path in (x.split("=", 1) for x in a.config)]
    blot = workspace / "blot"
    blot_flags = ["--library", "--reachable-program", "--expansion-node-limit", "1000000"]
    raw = workspace / "blot-raw/compiler-goose/src/main.goose"
    records = []
    env = dict(os.environ, GOOSE_CHECK_BATCH_STATS="1")
    with tempfile.TemporaryDirectory(prefix="goose-parallel-typing-check-") as tmp:
        work = Path(tmp)
        witness = work / "typed.goose"
        program = fictional_source()
        witness.write_text(program)
        for target in ("wasm-direct", "native"):
            reference, err, _ = build(configs[0][1], witness, stdlib, work, 1, target=target, env=env)
            assert reference["exit"] == 0, err.decode()
            for label, comp in configs:
                for jobs in (1,2,8):
                    row, err, _ = build(comp, witness, stdlib, work, jobs, target=target, env=env)
                    assert summary(row) == summary(reference), (target,label,jobs,row,err.decode()[:1200])
                    records.append(dict(case="padded-nominal-fields", label=label, target=target, jobs=jobs, **row))
        reference, err, _ = build(configs[0][1], witness, stdlib, work, 8, extra=["--dump-ir"], env=env)
        assert reference["exit"] == 0, err.decode()
        for label, comp in configs:
            row, err, _ = build(comp, witness, stdlib, work, 8, extra=["--dump-ir"], env=env)
            assert summary(row) == summary(reference), (label,"IR",row,err.decode()[:1200])
            records.append(dict(case="checked-ir", label=label, jobs=8, **row))
        for expression in ("item.f31()", "item.f33"):
            witness.write_text(program.replace("print(shad(item)", f"print({expression}, shad(item)"))
            reference, err, _ = build(configs[0][1], witness, stdlib, work, 1, extra=["--check"], env=env)
            assert reference["exit"] == 1, err.decode()
            for label, comp in configs:
                row, err, _ = build(comp, witness, stdlib, work, 8, extra=["--check"], env=env)
                assert summary(row) == summary(reference), (label,expression,row,err.decode()[:1200])
                records.append(dict(case=expression, label=label, jobs=8, **row))
        expected = None
        for label, comp in configs:
            accepted, err, module = build(comp, blot / "compiler-goose/src/main.goose", stdlib, work, 8,
                                          extra=blot_flags, env=env)
            assert accepted["exit"] == 0 and err.count(b"warning:") == 4, (label, err.decode()[:2000])
            fib = work / "fibonacci.wasm"
            fib.unlink(missing_ok=True)
            subprocess.run([host, "--inc-cache", work / "aot", module, "--entry", "blot_goose_main", "--",
                            "build-project", blot / "benchmarks/idiomatic/fibonacci.blot", fib,
                            "--std-root", blot / "std", "--prelude", blot / "std/prelude.blot"],
                           cwd=work, capture_output=True, check=True, timeout=120)
            accepted["fibonacci"] = digest(fib.read_bytes())
            rejected, err, _ = build(comp, raw, stdlib, work, 8, extra=blot_flags+["--check"], env=env)
            assert rejected["exit"] == 1 and b"grow-shrink" in err, (label,err.decode()[:2000])
            if expected is None:
                expected = summary(accepted), summary(rejected)
            assert (summary(accepted),summary(rejected)) == expected, (label,accepted,rejected)
            records.append(dict(case="Blot2", label=label, jobs=8, **accepted))
            records.append(dict(case="Blot2 original rejection", label=label, jobs=8, **rejected))
            print(f"{label} matched Wasm, native C, checked IR, ordered diagnostics and Fibonacci", flush=True)
    a.out.write_text(json.dumps(dict(binary={l:digest(b.read_bytes()) for l,b in configs},
                                     host=digest(host.read_bytes()), checks=records), indent=2)+"\n")


if __name__ == "__main__":
    main()
