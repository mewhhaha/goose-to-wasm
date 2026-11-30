"""Check published generic, default-argument, and diagnostic state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


SOURCE = """
var count: i64 = 0;
fn step<T>(value: T) -> T { count += 1; return value; }
fn wrap(x: i64, y: i64 = step(1)) -> i64 {
    let earlier = 3 + x;
    let passed = step(earlier);
    return passed + y + count;
}
fn main() { print(wrap(4), step(false), count); }
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--lease", action="store_true")
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("GOOSE_DELTA_") or k.startswith("GOOSE_CHECK_"))}
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-delta-witness-") as tmp:
        work = Path(tmp)
        source = work / "witness.goose"
        source.write_text(SOURCE)
        argv = [args.compiler.resolve(), source, "--stdlib", args.stdlib.resolve(), "-O0"]

        def run(cmd, settings):
            return subprocess.run(cmd, env=settings, cwd=work, capture_output=True, timeout=60)

        control = run([*argv, "--dump-ir"], env)
        assert control.returncode == 0, control.stderr.decode()
        ir = json.loads(control.stdout)
        targets = [node["id"] for node in ir["nodes"] if node["kind"] == 20 and
                   node["left"] >= 0 and ir["tokens"][ir["nodes"][node["left"]]["token"]]["text"] == "wrap"]
        assert len(targets) == 1, targets
        output = work / "artifact"
        modes = [
            ("checked-ir", ["--wasm-memory64", "--dump-ir"], False),
            ("wasm64", ["--wasm-memory64", "-o", output], False),
            ("native", ["--target", "native", "-o", output], False),
            ("diagnostic", ["--wasm-memory64", "--check"], True),
        ]
        for name, flags, diagnostic in modes:
            source.write_text(SOURCE.replace("passed + y + count", "passed + y + missing") if diagnostic else SOURCE)
            expected = None
            for jobs in (1, 8):
                for delegate in (False, True):
                    settings = env.copy()
                    if delegate:
                        settings["GOOSE_DELTA_CALLS"] = str(targets[0])
                        if args.lease:
                            settings["GOOSE_DELTA_LEASE"] = "1"
                    output.unlink(missing_ok=True)
                    child = run([*argv, "--jobs", str(jobs), *flags], settings)
                    tool = []
                    stderr = []
                    for line in child.stderr.splitlines(keepends=True):
                        if line.startswith(b"DELTA_APPLIED "):
                            tool.append(list(map(int, line.split()[1:])))
                        else:
                            stderr.append(line)
                    assert child.returncode == (1 if diagnostic else 0), child.stderr.decode()
                    assert len(tool) == int(delegate), child.stderr.decode()
                    data = output.read_bytes() if output.exists() else child.stdout
                    proof = {"output": digest(data), "diagnostics": digest(b"".join(stderr))}
                    if diagnostic:
                        assert b"missing" in b"".join(stderr), child.stderr.decode()
                    if expected is None:
                        expected = proof
                    assert proof == expected, (name, jobs, delegate, proof)
                    rows.append({"mode": name, "jobs": jobs, "delegate": delegate,
                                 "call": targets[0], **proof, "handoff": tool})
    args.out.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
