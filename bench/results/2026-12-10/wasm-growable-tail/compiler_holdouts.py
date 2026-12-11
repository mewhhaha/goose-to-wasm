"""Measure compiler capacity on unseen inputs with fixed and profiled layouts."""
import argparse
import json
import re
from pathlib import Path

from measure import ROOT, run, sha


def time_holdouts(cwd, out, hosts, report):
    # Compare layouts that completed both original holdouts. Guest timing
    # excludes module compilation and host startup on each runner.
    modes = ("main_combined", "tail_combined")
    timings = {}
    for name in ("sieve", "sorting"):
        timings[name] = {}
        for engine, host in hosts.items():
            samples = {mode: [] for mode in modes}
            timings[name][engine] = samples
            for n in range(4):
                for mode in (modes if n % 2 == 0 else modes[::-1]):
                    dest, timer = out / "timed.wasm", out / "time.json"
                    dest.unlink(missing_ok=True)
                    timer.unlink(missing_ok=True)
                    run([*host, out / (mode + ".wasm"), "--timing-json", timer, "--",
                         f"examples/{name}.goose", "--stdlib", "stdlib", "-O0", "-o", dest],
                        cwd, GOOSE_REGION_STATS="1")
                    if sha(dest.read_bytes()) != report["reference_outputs"][name]:
                        raise RuntimeError(f"timed output mismatch: {name}/{engine}/{mode}")
                    result = json.loads(timer.read_text())
                    samples[mode].append(result.get("start_function_ns", result.get("run_ns")))
            (out / "timings.json").write_text(json.dumps(timings, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "previous", "candidate", "node", "wtime", "wtime-aot",
                 "wasmtime", "frozen-main", "output"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    cwd, out = args.frozen_main, args.output
    out.mkdir(parents=True, exist_ok=True)
    hosts = {"v8": [args.node, ROOT / "scripts/run_wasm.mjs"],
             "wtime": [args.wtime], "wtime_aot": [args.wtime_aot]}
    flags = ["selfhost/main.goose", "--stdlib", "stdlib", "--target", "wasm-direct",
             "--wasm-memory64", "--wasm-region-stats", "-O0", "--wasm-max-pages"]
    training = ("squares", "functions", "life")
    inputs = ("squares", "sieve", "sorting", "maze")
    report = {"binaries": {k: sha(p.read_bytes()) for k, p in vars(args).items()
                           if k not in ("frozen_main", "output")},
              "training_pages": 1048576, "test_pages": 4096, "training_profiles": {},
              "sources": {}, "reference_outputs": {}, "layouts": {}}
    train = out / "train.wasm"
    run([args.baseline, *flags, "1048576", "-o", train], cwd)

    def guest_args(name, dest):
        return [f"examples/{name}.goose", "--stdlib", "stdlib", "-O0", "-o", dest]

    for name in sorted(set(inputs + training)):
        reference = out / (name + ".expected.wasm")
        run([args.baseline, *guest_args(name, reference)], cwd)
        report["reference_outputs"][name] = sha(reference.read_bytes())
        report["sources"][name] = sha((cwd / f"examples/{name}.goose").read_bytes())
    for name in training:
        dest, profile = out / "training-output.wasm", out / (name + ".profile")
        dest.unlink(missing_ok=True)
        run([args.wasmtime, train, "--", *guest_args(name, dest)], cwd, GOOSE_REGION_PROFILE=str(profile))
        if sha(dest.read_bytes()) != report["reference_outputs"][name]:
            raise RuntimeError(f"training output mismatch: {name}")
        report["training_profiles"][name] = profile.read_text()

    peaks = {}
    for raw in report["training_profiles"].values():
        for line in raw.splitlines():
            index, peak = map(int, line.split())
            peaks[index] = max(peaks.get(index, 0), peak)
    combined = out / "combined.profile"
    combined.write_text("".join(f"{i} {v}\n" for i, v in sorted(peaks.items())))
    single = out / "squares.profile"
    layouts = [("fixed", args.baseline, []), ("main_combined", args.baseline, ["--wasm-region-profile", combined]),
               ("previous_single", args.previous, ["--wasm-tail-profile", single]),
               ("tail_single", args.candidate, ["--wasm-tail-profile", single]),
               ("previous_combined", args.previous, ["--wasm-tail-profile", combined]),
               ("tail_combined", args.candidate, ["--wasm-tail-profile", combined])]
    for label, compiler, extra in layouts:
        module = out / (label + ".wasm")
        run([compiler, *flags, "4096", *extra, "-o", module], cwd)
        digest = sha(module.read_bytes())
        if label == "tail_combined":
            raw = out / "concatenated.profile"
            for names in (training, reversed(training)):
                raw.write_text("".join(report["training_profiles"][name] for name in names))
                run([compiler, *flags, "4096", "--wasm-tail-profile", raw, "-o", out / "concat.wasm"], cwd)
                if sha((out / "concat.wasm").read_bytes()) != digest:
                    raise RuntimeError("profile concatenation changed the module")
        rows = {}
        report["layouts"][label] = {"module_sha256": digest, "inputs": rows}
        for name in inputs:
            rows[name] = {}
            for engine, host in hosts.items():
                dest = out / "observed.wasm"
                dest.unlink(missing_ok=True)
                result = run([*host, module, "--", *guest_args(name, dest)], cwd, check=False, GOOSE_REGION_STATS="1")
                stderr = result.stderr.decode()
                row = {"exit": result.returncode}
                if result.returncode:
                    row["diagnostic"] = stderr.split("regions:")[0].strip() or stderr.strip().splitlines()[-1]
                else:
                    row["sha256"] = sha(dest.read_bytes())
                    if row["sha256"] != report["reference_outputs"][name]:
                        raise RuntimeError(f"incorrect compiler output: {label}/{name}/{engine}")
                    if engine == "v8":
                        row["memory_bytes"] = int(re.search(r"regions: \d+, memory (\d+)", stderr)[1])
                rows[name][engine] = row
            print(label, name, [r["exit"] for r in rows[name].values()], flush=True)
            (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    # Diagnose the extra holdout after evaluating every layout.
    maze = out / "maze-observed.wasm"
    run([args.wasmtime, train, "--", *guest_args("maze", maze)], cwd,
        GOOSE_REGION_PROFILE=str(out / "maze.profile"))
    if sha(maze.read_bytes()) != report["reference_outputs"]["maze"]:
        raise RuntimeError("roomy maze reference mismatch")
    time_holdouts(cwd, out, hosts, report)


if __name__ == "__main__":
    main()
