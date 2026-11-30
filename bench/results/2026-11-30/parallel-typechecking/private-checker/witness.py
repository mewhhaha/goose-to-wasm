"""Check an actual demand snapshot around an effectful generic call."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile


SOURCE = """
var count: i64 = 0;
fn step<T>(value: T) -> T {
    count += 1;
    return value;
}
fn pair(x: i64) -> i64 {
    let earlier = 3 + x;
    let passed = step(earlier);
    return step(passed + count);
}
fn main() {
    print(pair(4), step(false), count);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("GOOSE_COW_") or k.startswith("GOOSE_CHECK_"))}
    results = []
    with tempfile.TemporaryDirectory(prefix="goose-ordered-witness-") as tmp:
        work = Path(tmp)
        entry = work / "witness.goose"
        entry.write_text(SOURCE)
        common = [args.compiler.resolve(), entry, "--stdlib", args.stdlib.resolve(), "-O0"]
        ir = subprocess.run([*common, "--dump-ir", "--jobs", "1"], capture_output=True,
                            cwd=work, env=env, check=True, timeout=60)
        tree = json.loads(ir.stdout)
        matches = [n["id"] for n in tree["nodes"] if n["kind"] == 3 and n["origin"] < 0 and
                   n["token"] >= 0 and tree["tokens"][n["token"]]["text"] == "step"]
        assert len(matches) == 1, matches
        node = matches[0]
        for target, dump in [("wasm-direct", True), ("wasm-direct", False), ("native", False)]:
            expected = None
            for jobs, mode in [(1, "control"), (1, "compare"), (1, "takeover"),
                               (8, "control"), (8, "compare"), (8, "takeover")]:
                runtime = env.copy()
                if mode != "control":
                    runtime["GOOSE_COW_ORDERED_NODE"] = str(node)
                if mode == "takeover":
                    runtime["GOOSE_COW_ORDERED_TAKEOVER"] = "1"
                output = work / "image"
                output.unlink(missing_ok=True)
                command = [*common, "--jobs", str(jobs), "--target", target]
                if target == "wasm-direct":
                    command += ["--wasm-memory64", "--wasm-max-pages", "65536"]
                command += ["--dump-ir"] if dump else ["-o", output]
                run = subprocess.run(command, capture_output=True, cwd=work, env=runtime,
                                     check=True, timeout=90)
                proofs = []
                diagnostics = []
                for line in run.stderr.splitlines(keepends=True):
                    if line.startswith(b"SNAPSHOT_ORDERED_RESULT "):
                        sections, diffs, size, error = map(int, line.split()[1:])
                        assert (sections, diffs, error) == (28, 0, 0), line
                        proofs.append(size)
                    elif not line.startswith(b"SNAPSHOT_"):
                        diagnostics.append(line)
                assert bool(proofs) == (mode == "compare")
                assert (b"SNAPSHOT_TAKEOVER " in run.stderr) == (mode == "takeover")
                data = run.stdout if dump else output.read_bytes()
                identity = (sha256(data).hexdigest(), sha256(b"".join(diagnostics)).hexdigest())
                if expected is None:
                    expected = identity
                assert identity == expected, (target, dump, jobs, mode)
                results.append(dict(target=target, ir=dump, jobs=jobs, mode=mode, node=node,
                                    output=identity[0], diagnostics=identity[1], bytes_compared=proofs))
    args.out.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
