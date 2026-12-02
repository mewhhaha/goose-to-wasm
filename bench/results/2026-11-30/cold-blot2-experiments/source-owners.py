"""Screen the cost of making Blot2's Engine a root struct in a private source copy."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile

from measure import observe, tree


def application(host, module, source, library, output):
    output.unlink(missing_ok=True)
    proc = subprocess.run([host, "--inc-cache", output.parent / "aot", module, "--entry",
                            "blot_goose_main", "--", "build-project", source, output,
                            "--std-root", library, "--prelude", library / "prelude.blot"],
                           cwd=output.parent, capture_output=True, timeout=120)
    return dict(status=proc.returncode,
                diagnostics=hashlib.sha256(proc.stderr).hexdigest(),
                output=hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--host", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    compiler, host, source = (p.resolve() for p in (args.compiler, args.host, args.source))
    variants = ("original", "root")
    with tempfile.TemporaryDirectory(prefix="goose-blot-root-struct-") as temp:
        work = Path(temp)
        frozen = work / "blot"
        shutil.copytree(source, frozen)
        checker = frozen / "compiler-goose/src/check/check.goose"
        original = checker.read_bytes()
        assert original.count(b"\nstruct Engine {") == 1
        text = dict(original=original, root=original.replace(b"\nstruct Engine {", b"\nroot struct Engine {"))
        flags = [frozen / "compiler-goose/src/main.goose", "--stdlib", args.stdlib.resolve(),
                 "--library", "--reachable-program", "--expansion-node-limit", "1000000", "--target", "wasm-direct",
                 "--wasm-memory64", "--wasm-max-pages", "65536", "--jobs", "8", "-O0"]
        runs, checks, outcomes, hashes = [], {}, {}, {}
        for i in range(args.rounds + 1):
            order = variants if i % 2 == 0 else variants[::-1]
            for variant in order:
                checker.write_bytes(text[variant])
                if variant not in hashes:
                    hashes[variant] = tree(frozen)
                metrics = observe(compiler, flags, work, checks.get(variant))
                checks[variant] = metrics["diagnostics"], metrics["wasm"]
                runs.append(dict(trial=i, variant=variant, **metrics))
                print(variant, i, round(metrics["wall_ms"], 1), flush=True)
        cases = sorted((source / "benchmarks/idiomatic").glob("*.blot"))
        for variant in variants:
            checker.write_bytes(text[variant])
            observe(compiler, flags, work, checks[variant])
            outcomes[variant] = {
                case.name: application(host, work / "out.wasm", case, source / "std", work / "program.wasm")
                for case in cases
            }
        keys = ["wall_ms", "cpu_ms", "lifetime_ms"]
        for item in (key for key, value in outcomes["original"].items() if value != outcomes["root"][key]):
            print("guest difference", item)
        samples = {name: {r["trial"]: r for r in runs if r["variant"] == name and r["trial"]}
                   for name in variants}
        medians = {name: {key: statistics.median(r[key] for r in sample.values()) for key in keys}
                   for name, sample in samples.items()}
        pairs = {key: statistics.median(r[key] - samples["original"][r["trial"]][key]
                                        for r in samples["root"].values()) for key in keys}
        args.output.write_text(json.dumps(dict(
            source_sha=hashes, stdlib_sha=tree(args.stdlib), compiler_sha=hashlib.sha256(compiler.read_bytes()).hexdigest(),
            host_sha=hashlib.sha256(host.read_bytes()).hexdigest(), same_guest_results=outcomes["original"]==outcomes["root"],
            medians=medians, paired_delta=pairs, guest=outcomes, rows=runs), indent=2) + "\n")
        print("paired", pairs)


if __name__ == "__main__":
    main()
