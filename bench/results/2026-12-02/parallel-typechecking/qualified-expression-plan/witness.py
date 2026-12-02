#!/usr/bin/env python3
"""Check value, type, and overloaded qualified names, and a missing member."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


MODULE = """namespace demo;
struct Pair { left: i64, right: i64 }
let adjustment: i64 = 13;
fn twice(x: i64) -> i64 { x + x }
fn twice(x: bool) -> bool { x }
"""
ENTRY = """import source.demo;
fn demo(x: i64) -> i64 { x }
fn shadow(demo: i64) -> i64 {
    let data: demo::Pair = demo::Pair { 3, 5 };
    demo::adjustment + demo::twice(data.left) + demo::twice(data.right) + demo
}
fn main() { print(shadow(demo(7)), demo::twice(true)); }
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("stdlib", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compiler, stdlib = (p.resolve() for p in (args.compiler, args.stdlib))
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-qualified-witness-") as work:
        path = Path(work)
        (path / "source").mkdir()
        (path / "source/demo.goose").write_text(MODULE)
        entry = path / "main.goose"
        # Keep the plan admission threshold realistic. The extra code stays
        # out of main's reachable body graph.
        padding = "".join(f"fn filler{i}() -> i64 {{ demo::twice({i}) + demo::adjustment }}\n"
                          for i in range(2600))
        flags = [compiler, entry, "--stdlib", stdlib, "--jobs", "8", "--target", "wasm-direct",
                 "--wasm-memory64", "--reachable-program", "--dump-ir"]
        for variant in ("valid", "missing"):
            source = ENTRY if variant == "valid" else ENTRY.replace("demo::adjustment", "demo::absent")
            entry.write_text(source + padding)
            expected = None
            for mode in ("ordinary", "audit", "compact-audit"):
                env = os.environ.copy()
                env.pop("GOOSE_QUALIFIED_PLAN", None)
                if mode != "ordinary":
                    env["GOOSE_QUALIFIED_PLAN"] = mode
                result = subprocess.run(flags, cwd=work, env=env, capture_output=True, timeout=160)
                warnings = []
                applied = 0
                specializations = None
                for line in result.stderr.splitlines(keepends=True):
                    if line.startswith(b"QUAL_PLAN "):
                        applied = int(line.split()[3])
                    elif line.startswith(b"QUAL_SPEC "):
                        specializations = line.decode().split()[1:]
                    else:
                        warnings.append(line)
                diagnostics = b"".join(warnings)
                assert result.returncode == (0 if variant == "valid" else 1), diagnostics.decode()
                if mode != "ordinary":
                    assert applied > 0, (mode, variant, diagnostics.decode())
                actual = (result.stdout, diagnostics, specializations)
                if expected is None:
                    expected = actual
                assert expected == actual, (mode, variant)
                rows.append(dict(mode=mode, variant=variant, applied=applied, exit=result.returncode,
                                 output=hashlib.sha256(result.stdout).hexdigest(),
                                 specializations=specializations,
                                 diagnostics=hashlib.sha256(diagnostics.replace(os.fsencode(work), b"$TEMP")).hexdigest()))
    args.output.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
