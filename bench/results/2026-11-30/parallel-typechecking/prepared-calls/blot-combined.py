"""Compare the combined prepared-call and qualified lookup experiment."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile


def hash_file(path):
    with path.open("rb") as f:
        return sha256_stream(f)


def sha256_stream(stream):
    h = sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", type=Path, required=True)
    cli.add_argument("--entry", type=Path, required=True)
    cli.add_argument("--stdlib", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    records, expected = [], None
    with tempfile.TemporaryDirectory(prefix="goose-blot-continuation-") as tmp:
        cwd=Path(tmp)
        module = cwd / "blot.wasm"
        for jobs, enabled in [(1, False), (2, True), (8, False), (8, True)]:
            env = dict(os.environ, GOOSE_CHECK_WIDE_BODIES="1", GOOSE_CHECK_BATCH_STATS="1")
            env.pop("GOOSE_CHECK_PARALLEL_FIELDS", None)
            env["GOOSE_CHECK_CALL_CONTINUATIONS"] = "1"
            env.pop("GOOSE_CHECK_PREBIND_QUALIFIED", None)
            if enabled:
                env["GOOSE_CHECK_PREBIND_QUALIFIED"] = "1"
            env.pop("GOOSE_CHECK_PREPARED_CALLS", None)
            if enabled:
                env["GOOSE_CHECK_PREPARED_CALLS"] = "1"
            cmd = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(), "--target", "wasm-direct",
                   "--wasm-memory64", "--wasm-max-pages", "65536", "--library", "--reachable-program",
                   "--expansion-node-limit", "1000000", "-O0", "--jobs", str(jobs)]
            run=subprocess.run([*cmd,"-o",module],env=env,cwd=cwd,capture_output=True,check=True,timeout=150)
            with (cwd/"ir.txt").open("wb") as output:
                subprocess.run([*cmd,"--dump-ir"],env=env,cwd=cwd,stdout=output,stderr=subprocess.PIPE,check=True,timeout=150)
            ir=hash_file(cwd/"ir.txt")
            diagnostics, stats = [], []
            for line in run.stderr.splitlines(keepends=True):
                if line.startswith((b"widened body", b"body precheck", b"body prefixes", b"prepared calls", b"body continuations")):
                    stats.append(line.decode().strip())
                else:
                    diagnostics.append(line)
            assert len(diagnostics)==4 and all(b"warning:" in line for line in diagnostics)
            actual=(hash_file(module),sha256(b"".join(diagnostics)).hexdigest(),ir)
            if expected is None:
                expected=actual
            assert actual==expected,(jobs,enabled,actual,expected)
            records.append(dict(jobs=jobs, enabled=enabled, wasm=actual[0], stderr=actual[1], ir=actual[2], stats=stats))
            print(jobs, enabled, *stats, flush=True)
    args.out.write_text(json.dumps(dict(compiler=hash_file(args.compiler), checks=records),indent=2)+"\n")


if __name__=="__main__":
    main()
