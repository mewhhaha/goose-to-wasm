"""Compare Blot2 Wasm, guest output, and the archived grow-shrink diagnostic."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("compiler", nargs="+")
    args = parser.parse_args()
    root = args.root.resolve()
    host = root / "build/bin/goose-wtime-aot"
    flags = ["--library", "--reachable-program", "--expansion-node-limit", "1000000", "--target", "wasm-direct",
             "--wasm-memory64", "--wasm-max-pages", "65536", "--jobs", "8", "-O0"]
    results, expectations = [], {}
    with tempfile.TemporaryDirectory(prefix="goose-cold-app-check-") as tmp:
        work = Path(tmp)
        for name, binary in (arg.split("=", 1) for arg in args.compiler):
            binary = Path(binary).resolve()
            row = dict(name=name, compiler_sha=digest(binary.read_bytes()))
            for snapshot in ("blot2-head-probe", "blot2-cb1e9e15"):
                frozen = root / "build" / snapshot
                entry = frozen / "compiler-goose/src/main.goose"
                library = frozen / "compiler-goose/stdlib"
                if not library.is_dir() or snapshot == "blot2-head-probe":
                    library = root / "build/snapshot79/stdlib-190ba2e"
                output = work / "blot.wasm"
                output.unlink(missing_ok=True)
                cmd = [binary, entry, "--stdlib", library, *flags]
                positive = snapshot == "blot2-head-probe"
                cmd += ["-o", output] if positive else ["--check"]
                compiled = subprocess.run(cmd, capture_output=True, cwd=work, timeout=100)
                result = dict(exit=compiled.returncode, diagnostics=digest(compiled.stderr))
                if positive:
                    assert compiled.returncode == 0, compiled.stderr
                    app = work / "fibonacci.wasm"
                    app.unlink(missing_ok=True)
                    subprocess.run([host, output, "--entry", "blot_goose_main", "--", "build-project",
                                    frozen / "benchmarks/idiomatic/fibonacci.blot", app,
                                    "--std-root", frozen / "std", "--prelude", frozen / "std/prelude.blot"],
                                   check=True, cwd=work, timeout=110, capture_output=True)
                    result.update(wasm=digest(output.read_bytes()), fibonacci=digest(app.read_bytes()))
                else:
                    errors = [line.replace(str(root), "<root>") for line in compiled.stderr.decode().splitlines()
                              if "error:" in line]
                    assert compiled.returncode == 1 and len(errors) == 1 and "grow-shrink" in errors[0], errors
                    result["error"] = errors[0]
                if snapshot not in expectations:
                    expectations[snapshot] = result
                assert expectations[snapshot] == result, (name, snapshot, expectations[snapshot], result)
                row[snapshot] = result
            results.append(row)
            print(name, "Wasm, Fibonacci and archived negative match", flush=True)
    args.output.write_text(json.dumps(dict(host_sha=digest(host.read_bytes()), rows=results), indent=2) + "\n")


if __name__ == "__main__":
    main()
