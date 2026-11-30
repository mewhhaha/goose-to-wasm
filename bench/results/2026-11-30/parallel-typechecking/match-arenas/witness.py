"""Compare private match publication with ordered checking and backend output."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

VALID = """
enum Which { one, two, three }
var calls: i64 = 0;

fn produce<T>(input: T) -> T {
    calls += 1;
    return input;
}

fn after_call(tag: i64) -> i64 {
    let unused = produce(tag);
    match tag {
        0 => {
            var small: i8 = 3;
            let wide: i64 = small;
            let half: f32 = 3 + 0.5;
            if wide < 4 { wide } else { 7 }
        },
        1 => { let n = 8; let m = n + 2; m * 3 },
        _ => 5,
    }
}

fn spelling(tag: Which) -> const u8[:] {
    match tag {
        one => "one",
        two => "two",
        three => "three",
    }
}

fn shadow(tag: bool) -> i64 {
    let tag = produce(9);
    match tag {
        0 => 1,
        2 => 6,
        _ => 8,
    }
}
fn main() {
    print(after_call(0), after_call(1), spelling(Which.two), shadow(false), produce(false), calls);
}
"""

INVALID = """
fn broken(tag: i64) -> i64 {
    match tag {
        0 => 8,
        0 => 13,
        _ => 21,
    }
}
fn main() { print(broken(0)); }
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    env = dict(os.environ, GOOSE_CHECK_BATCH_STATS="1")
    records = []
    with tempfile.TemporaryDirectory(prefix="goose-match-arenas-") as temp:
        root = Path(temp)
        entry = root / "match.goose"
        output = root / "output"
        for label, source, target, ir in [
            ("valid-ir", VALID, "wasm-direct", True),
            ("valid-wasm", VALID, "wasm-direct", False),
            ("valid-native", VALID, "native", False),
            ("duplicate", INVALID, "wasm-direct", False),
        ]:
            entry.write_text(source)
            expected = None
            for jobs, setting in [(1, ""), (2, "1"), (8, ""), (8, "1")]:
                env.pop("GOOSE_CHECK_MATCH_ARENAS", None)
                if setting:
                    env["GOOSE_CHECK_MATCH_ARENAS"] = setting
                command = [args.compiler.resolve(), entry, "--stdlib", args.stdlib.resolve(),
                           "--target", target, "-O0", "--jobs", str(jobs)]
                if target == "wasm-direct":
                    command += ["--wasm-memory64", "--wasm-max-pages", "65536"]
                output.unlink(missing_ok=True)
                command += ["--dump-ir"] if ir else ["-o", output]
                run = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=150)
                diagnostics = []
                counters = []
                for line in run.stderr.splitlines(keepends=True):
                    if line.startswith((b"body precheck ", b"match arenas ")):
                        counters.append(line.decode().strip())
                    else:
                        diagnostics.append(line)
                exit_code = 1 if label == "duplicate" else 0
                assert run.returncode == exit_code, (label,jobs,setting,b"".join(diagnostics).decode())
                if setting and exit_code == 0:
                    assert any("published=2 locals=5 added=2 " in line for line in counters), (label,jobs,counters)
                row = dict(stdout=sha256(run.stdout).hexdigest(),
                           diagnostics=sha256(b"".join(diagnostics)).hexdigest(),
                           output=sha256(output.read_bytes()).hexdigest() if output.exists() else None)
                if expected is None:
                    expected = row
                assert row == expected, (label,jobs,setting,row,expected,counters)
                records.append(dict(case=label, jobs=jobs, enabled=bool(setting), **row,
                                    counters=counters))
            print(label, "matched", flush=True)
    args.out.write_text(json.dumps(dict(compiler=sha256(args.compiler.read_bytes()).hexdigest(),
                                         checks=records),indent=2)+"\n")


if __name__ == "__main__":
    main()
