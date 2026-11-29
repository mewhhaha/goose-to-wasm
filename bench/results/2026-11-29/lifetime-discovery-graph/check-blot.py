"""Check accepted frozen Blot2 output plus the archived reflection-order diagnostic."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", required=True, type=Path)
parser.add_argument("--probe", required=True, type=Path)
parser.add_argument("--host", required=True, type=Path)
parser.add_argument("--output", required=True, type=Path)
args = parser.parse_args()
root = args.root.resolve()
flags = ["--stdlib", root / "build/snapshot79/stdlib-190ba2e", "--library", "--reachable-program",
         "--expansion-node-limit", "1000000", "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages",
         "65536", "--jobs", "8", "-O0"]
def digest(data):
    return hashlib.sha256(data).hexdigest()
modes = ("control", "fast")
report = {"host_sha": digest(args.host.read_bytes()), "probe_sha": digest(args.probe.read_bytes()), "rows": []}
with tempfile.TemporaryDirectory(prefix="goose-transfer-blot-") as tmp:
    work = Path(tmp)
    for frozen in ("blot2-head-probe", "blot2-cb1e9e15"):
        blot = root / "build" / frozen
        entry = blot / "compiler-goose/src/main.goose"
        stdlib = blot / "compiler-goose/stdlib"
        if not stdlib.is_dir() or frozen == "blot2-head-probe":
            stdlib = flags[1]
        output = work / "out.wasm"
        expected = None
        for mode in modes:
            env = dict(os.environ)
            if mode == "fast":
                env["GOOSE_DISCOVERY_GRAPH"] = mode
            output.unlink(missing_ok=True)
            cmd = [args.probe.resolve(), entry, "--stdlib", stdlib, *flags[2:]]
            cmd += ["-o", output] if frozen == "blot2-head-probe" else ["--check"]
            run = subprocess.run(cmd, env=env, cwd=work, capture_output=True, timeout=100)
            diagnostics = b"".join(line for line in run.stderr.splitlines(keepends=True) if not line.startswith(b"DISCOVERYGRAPH "))
            row = dict(snapshot=frozen, mode=mode, status=run.returncode, diagnostics=digest(diagnostics))
            if frozen == "blot2-head-probe":
                assert run.returncode == 0, diagnostics
                fib = work / "fib.wasm"
                fib.unlink(missing_ok=True)
                host = subprocess.run([args.host.resolve(), "--inc-cache", work / "aot",
                                       output, "--entry", "blot_goose_main", "--", "build-project",
                                       blot / "benchmarks/idiomatic/fibonacci.blot", fib,
                                       "--std-root", blot / "std", "--prelude", blot / "std/prelude.blot"],
                                      cwd=work, check=True, capture_output=True, timeout=100)
                row.update(wasm=digest(output.read_bytes()), fibonacci=digest(fib.read_bytes()))
            else:
                errors = [x for x in diagnostics.decode().splitlines() if "error:" in x]
                assert run.returncode == 1 and len(errors) == 1 and "grow-shrink" in errors[0], errors
                row["error"] = errors[0].replace(str(root), "<root>")
            state = {k: v for k, v in row.items() if k != "mode"}
            if expected is None:
                expected = state
            assert expected == state, (expected, state)
            report["rows"].append(row)
args.output.write_text(json.dumps(report, indent=2) + "\n")
print("Frozen Blot2 Wasm and Fibonacci outputs matched. Archived §5.2 diagnostic matched.")
