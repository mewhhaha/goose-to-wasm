#!/usr/bin/env python3
"""Compare checked operands on frozen Blot2 and inspect ordered fallbacks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "entry", "stdlib", "reference", "report"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--mode", default="1", choices=("1", "parallel"))
    args = parser.parse_args()
    expected = json.loads(args.reference.read_bytes())["expected"]
    cmd = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(), "--target",
           "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536", "--library",
           "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-prepared-operands-") as tmp:
        cwd = Path(tmp)
        out = cwd / "blot.wasm"
        for jobs in (1, 4, 8):
            for enabled in (False, True):
                if jobs == 1 and enabled:
                    continue
                env = dict(os.environ, GOOSE_CHECK_BATCH_STATS="1")
                env.pop("GOOSE_CHECK_CALL_OPERANDS", None)
                if enabled:
                    env["GOOSE_CHECK_CALL_OPERANDS"] = args.mode
                for kind in ("wasm", "ir"):
                    destination = out if kind == "wasm" else cwd / "blot.ir"
                    flags = ["-o", out] if kind == "wasm" else ["--dump-ir"]
                    with (cwd / "blot.ir").open("wb") as stream:
                        run = subprocess.run([*cmd, "--jobs", str(jobs), *flags], env=env, cwd=cwd,
                                             stdout=stream, stderr=subprocess.PIPE, timeout=160, check=True)
                    logs = run.stderr.splitlines(keepends=True)
                    stats = (b"call operand ", b"body precheck ")
                    diag = b"".join(line for line in logs if not line.startswith(stats))
                    with destination.open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    warnings = hashlib.sha256(diag).hexdigest()
                    row = dict(jobs=jobs, enabled=enabled, kind=kind, output=digest, warnings=warnings,
                               stats=[line.decode().strip() for line in logs if line.startswith(stats)])
                    if (digest, warnings) != (expected[kind], expected["warnings"]):
                        args.report.write_text(json.dumps(rows + [row], indent=2) + "\n")
                        raise RuntimeError(row)
                    if enabled:
                        [hits] = [line.split("=")[1] for line in row["stats"] if line.startswith("call operand hits=")]
                        assert int(hits) > 0, row
                    rows.append(row)
                    print(jobs, enabled, kind, row["stats"], flush=True)
    args.report.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
