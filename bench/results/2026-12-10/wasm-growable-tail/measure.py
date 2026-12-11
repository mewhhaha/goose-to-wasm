"""Measure region layouts on identical modules per input and verify guest output."""
import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ALIAS_REV = "39580ab7ef3f9eccbea963270b14cacb279f0097"
ALIAS_DIR = Path("experiments/wasm-multi-memory/workloads")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(argv, cwd, stdin=b"", check=True, **extra_env):
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for key in ("GOOSE_REGION_STATS", "GOOSE_REGION_PROFILE", "GOOSE_THREADS"):
        env.pop(key, None)
    return subprocess.run(argv, cwd=cwd, input=stdin, env=env | extra_env, capture_output=True,
                          check=check, timeout=240)


def compiler_smoke(args, engines):
    # A frozen copy of main keeps all four self-hosted compilers on the same sources.
    cwd = args.frozen_main
    out = args.output / "compiler"
    out.mkdir(exist_ok=True)
    profile = out / "squares.profile"
    cc_args = ["selfhost/main.goose", "--stdlib", "stdlib", "--target", "wasm-direct",
               "--wasm-memory64", "--wasm-region-stats", "-O0", "--wasm-max-pages"]
    train = out / "train.wasm"
    run([args.baseline, *cc_args, "65536", "-o", train], cwd)
    run([*engines["v8"], train, "--", "examples/squares.goose", "--stdlib", "stdlib",
         "-O0", "-o", out / "train-out.wasm"], cwd, GOOSE_REGION_PROFILE=str(profile))
    report = {"training_profile": profile.read_text(), "max_pages": 4096, "modes": {}}
    for mode, compiler, extra in variants(args, profile):
        module = out / (mode + ".wasm")
        run([compiler, *cc_args, "4096", *extra, "-o", module], cwd)
        rows = {}
        report["modes"][mode] = {"module_sha256": sha(module.read_bytes()), "inputs": rows}
        for name in ("squares", "sieve", "sorting"):
            src = Path("examples") / (name + ".goose")
            ref = out / "reference.wasm"
            run([args.baseline, src, "--stdlib", "stdlib", "-O0", "-o", ref], cwd)
            expected = ref.read_bytes()
            row = {"source_sha256": sha((cwd / src).read_bytes()), "output_sha256": sha(expected)}
            rows[name] = row
            for engine, host in engines.items():
                dest = out / "output.wasm"
                dest.unlink(missing_ok=True)
                result = run([*host, module, "--", src, "--stdlib", "stdlib", "-O0", "-o", dest],
                             cwd, check=False, GOOSE_REGION_STATS="1")
                stderr = result.stderr.decode()
                record = {"exit": result.returncode, "match": dest.exists() and dest.read_bytes() == expected}
                if result.returncode == 0 and not record["match"]:
                    raise RuntimeError(f"selfhost output mismatch for {mode}/{name}/{engine}: {stderr}")
                if result.returncode:
                    record["diagnostic"] = stderr.split("regions:")[0].strip() or stderr.splitlines()[-1]
                if engine == "v8":
                    footprint = re.search(r"regions: (\d+), memory (\d+)", stderr)
                    if footprint:
                        record["region_count"], record["memory_bytes"] = map(int, footprint.groups())
                row[engine] = record
    return report


def variants(args, profile):
    comparison = (("previous", args.previous, ["--wasm-tail-profile", profile]) if args.previous else
                  ("small_floor", args.small_floor, ["--wasm-region-profile", profile]))
    return [("fixed", args.baseline, []), ("profile", args.baseline, ["--wasm-region-profile", profile]),
            comparison, ("tail", args.candidate, ["--wasm-tail-profile", profile])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "node", "wtime", "wtime-aot", "output"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    comparison = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--small-floor", "--previous"):
        comparison.add_argument(flag, type=lambda s: Path(s).resolve())
    parser.add_argument("--frozen-main", type=lambda s: Path(s).resolve(), help="selfhost, native, examples and stdlib from 9131042")
    parser.add_argument("--samples", type=int, default=4)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    engines = {"v8": [args.node, ROOT / "scripts/run_wasm.mjs"],
               "wtime": [args.wtime], "wtime_aot": [args.wtime_aot]}
    tools = {key: sha(path.read_bytes()) for key, path in vars(args).items() if isinstance(path, Path) and key not in ("output", "frozen_main")}
    report = {"binaries": tools, "platform": platform.platform(),
              "cpu": re.search(r"^model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text(), re.M)[1],
              "node_versions": json.loads(run([args.node, "-p", "JSON.stringify(process.versions)"], out).stdout),
              "cases": {}}
    modes = [name for name, _, _ in variants(args, None)]
    for name in ("host_input.txt", "stable_aliases.goose"):
        path = ALIAS_DIR / name
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        (out / path).write_bytes(run(["git", "show", f"{ALIAS_REV}:{path}"], ROOT).stdout)
    cases = [("holdout32", HERE / "holdout.goose", False, [b"T", b"A", b"L", b"b", b"B"]),
             ("holdout64", HERE / "holdout.goose", True, [b"A", b"L", b"b", b"B"]),
             ("stable_aliases", out / ALIAS_DIR / "stable_aliases.goose", False, [b""])]
    for name, source, wide, inputs in cases:
        work = out / name
        work.mkdir(exist_ok=True)
        training = source
        if name == "stable_aliases":
            training = work / source.name
            training.write_bytes(source.read_bytes().replace(b"1048576", b"524288"))
        profile = work / "train.profile"

        def compile_module(compiler, src, dest, pages, *opts):
            flags = ["--wasm-memory64"] if wide else []
            run([compiler, src, "--stdlib", ROOT / "stdlib", "--target", "wasm-direct", "-O2",
                 "--wasm-region-stats", "--wasm-max-pages", str(pages), *flags, *opts, "-o", dest], out)

        train_wasm, oracle = work / "train.wasm", work / "reference.wasm"
        compile_module(args.baseline, training, train_wasm, 1024)
        run([*engines["v8"], train_wasm], out, b"T", GOOSE_REGION_PROFILE=str(profile))
        compile_module(args.baseline, source, oracle, 1024)
        item = {"source_sha256": sha(source.read_bytes()), "training_sha256": sha(training.read_bytes()),
                "profile": profile.read_text(), "width": 64 if wide else 32, "modules": {}, "inputs": {}}
        report["cases"][name] = item
        for mode, compiler, flags in variants(args, profile):
            module = work / (mode + ".wasm")
            compile_module(compiler, source, module, 256, *flags)
            item["modules"][mode] = {"sha256": sha(module.read_bytes()), "bytes": module.stat().st_size}
        for data in inputs:
            expected = run([*engines["v8"], oracle], out, data).stdout
            row = {"stdout": expected.decode(), "engines": {}}
            item["inputs"][data.decode() or "default"] = row
            for engine, host in engines.items():
                samples = {mode: [] for mode in modes}
                row["engines"][engine] = samples
                for n in range(args.samples):
                    order = modes[n // 2:] + modes[:n // 2]
                    if n % 2:
                        order = order[::-1]
                    for mode in order:
                        timer = work / "time.json"
                        timer.unlink(missing_ok=True)
                        result = run([*host, work / (mode + ".wasm"), "--timing-json", timer], out, data,
                                     check=False, GOOSE_REGION_STATS="1")
                        stderr = result.stderr.decode()
                        measurement = {"exit": result.returncode}
                        if result.returncode == 0:
                            if result.stdout != expected:
                                raise RuntimeError(f"output mismatch in {name}/{data!r}/{engine}/{mode}")
                            timing = json.loads(timer.read_text())
                            measurement["run_ns"] = timing.get("start_function_ns", timing.get("run_ns"))
                            if engine == "v8":
                                measurement["memory_bytes"] = int(re.search(r"regions: \d+, memory (\d+)", stderr)[1])
                        else:
                            if "data region exhausted" not in stderr:
                                raise RuntimeError(f"{name}/{data!r}/{engine}/{mode}: {stderr}")
                            measurement["trap"] = "data region exhausted"
                        samples[mode].append(measurement)
            for mode in modes:
                outcomes = {r["exit"] == 0 for samples in row["engines"].values() for r in samples[mode]}
                if len(outcomes) != 1:
                    raise RuntimeError(f"inconsistent outcomes for {name}/{data!r}/{mode}")
            print(name, repr(data), flush=True)
            (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.frozen_main:
        report["compiler_smoke"] = compiler_smoke(args, engines)
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
