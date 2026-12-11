"""Fresh compiler invocations and a separate save-to-output watch benchmark."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess as sp
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
BASE = "3be78b8f92820f268101f5debd0d6261aa34127a"
CASES = ("maze", "sorting", "sieve", "life", "sudoku", "squares", "vm", "tour")
LABELS = ("base", "candidate")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv, cwd):
    return sp.run(argv, cwd=cwd, input=b"", capture_output=True, check=True, timeout=180)


def watch(host, args, folder, original, expected):
    src = folder / "examples/maze.goose"
    dst = folder / "output.wasm"
    tmp = src.with_suffix(".tmp")
    src.write_bytes(original)
    dst.unlink(missing_ok=True)
    samples = []
    with sp.Popen([*host, "--", *args, "--watch"], cwd=folder, stdin=sp.DEVNULL,
                  stdout=sp.DEVNULL, stderr=sp.PIPE) as proc:
        try:
            for i, (new_src, wasm) in enumerate(expected):
                if i:
                    time.sleep((19, 47, 73, 113, 181)[(i - 1) % 5] / 1000)
                    tmp.write_bytes(new_src)
                start = time.perf_counter_ns()
                if i:
                    tmp.replace(src)
                while True:
                    if dst.exists() and dst.read_bytes() == wasm:
                        break
                    if proc.poll() is not None:
                        return {"exit": proc.returncode, "error": proc.stderr.read().decode()[-400:]}
                    if time.perf_counter_ns() - start > 10_000_000_000:
                        raise TimeoutError(host)
                    time.sleep(0.0002)
                if i:
                    samples.append(time.perf_counter_ns() - start)
        finally:
            proc.terminate()
            proc.communicate()
    return {"save_to_output_ns": samples}


def main(work):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "node", "wtime", "wtime-aot", "output"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--examples-only", action="store_true", help="Repeat the serial native timings only")
    opts = parser.parse_args()
    os.environ["GOOSEW_DAEMON"] = "0"
    hosts = {"v8": [opts.node, ROOT / "scripts/run_wasm.mjs"],
             "wtime": [opts.wtime], "aot": [opts.wtime_aot]}
    frozen = work / "frozen"
    frozen.mkdir()
    with tempfile.TemporaryFile() as archive:
        sp.run(["git", "archive", BASE, "selfhost/*.goose", "native", "stdlib", "examples"],
               cwd=ROOT, stdout=archive, check=True)
        archive.seek(0)
        sp.run(["tar", "-x"], cwd=frozen, stdin=archive, check=True)
    native = dict(zip(LABELS, (opts.before, opts.after)))
    report = {"revision": BASE, "native_sha256": {k: digest(v) for k, v in native.items()},
              "hosts": {k: digest(v[0]) for k, v in hosts.items()},
              "node": run([opts.node, "--version"], work).stdout.decode().strip(),
              "modules": {}, "native": {}, "fixed": {}, "watch": {}}

    def save():
        opts.output.write_text(json.dumps(report, indent=2) + "\n")

    dest = frozen / "output.wasm"

    def args(case, opt):
        return [f"examples/{case}.goose", "--stdlib", "stdlib", f"-O{opt}", "-o", "output.wasm"]

    # Keep one CPU for serial builds and all CPUs for the large parallel build.
    cpus = os.sched_getaffinity(0)
    core = 7 if 7 in cpus else min(cpus)
    report["serial_cpu"] = core
    report["start_load"] = os.getloadavg()
    for case in (*CASES, "null-sorting", "selfhost"):
        if opts.examples_only and case == "selfhost":
            report["end_load"] = os.getloadavg()
            save()
            return
        parallel = case == "selfhost"
        os.sched_setaffinity(0, cpus if parallel else {core})
        rows = report["native"][case] = {k: [] for k in LABELS}
        cmd = (["selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64", "-O2",
                "--jobs", "8", "-o", "output.wasm"] if parallel else args(case.removeprefix("null-"), 2))
        run([opts.before, *cmd], frozen)
        expected = dest.read_bytes()
        rows["sha256"] = digest(dest)
        rows["resources"] = {k: [] for k in LABELS}
        for i in range(7 if parallel else 21):
            for label in LABELS[::1 if i % 2 == 0 else -1]:
                dest.unlink(missing_ok=True)
                compiler = opts.before if case.startswith("null-") else native[label]
                start = time.perf_counter_ns()
                with sp.Popen([compiler, *cmd], cwd=frozen, stdin=sp.DEVNULL,
                              stdout=sp.DEVNULL, stderr=sp.DEVNULL) as proc:
                    _, status, usage = os.wait4(proc.pid, 0)
                    proc.returncode = os.waitstatus_to_exitcode(status)
                elapsed = time.perf_counter_ns() - start
                if proc.returncode or dest.read_bytes() != expected:
                    raise ValueError((label, case))
                if i:
                    rows[label].append(elapsed)
                    rows["resources"][label].append([usage.ru_utime + usage.ru_stime,
                                                      usage.ru_maxrss, usage.ru_minflt])
        print(case, [round(median(rows[k]) / 1e6, 2) for k in LABELS], flush=True)
        save()

    oracles = {}
    for case in CASES[:6]:
        run([opts.before, *args(case, 0)], frozen)
        oracles[case] = dest.read_bytes()
    report["guest_output_sha256"] = {k: hashlib.sha256(v).hexdigest() for k, v in oracles.items()}
    for level in (0, 2):
        modules = {}
        for label, src in zip(LABELS, (frozen, ROOT)):
            module = work / f"{label}-{level}.wasm"
            run([opts.before, "selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
                 "--wasm-region-stats", "--wasm-max-pages", "65536", f"-O{level}", "-o", module], src)
            modules[label] = module
        report["modules"][level] = {k: digest(v) for k, v in modules.items()}
        for engine, host in hosts.items():
            commands = {k: [*host, v] for k, v in modules.items()}
            rows = report["fixed"].setdefault(engine, {"levels": {}})["levels"][level] = {}
            timing = work / "time.json"

            def compile_case(label, case):
                dest.unlink(missing_ok=True)
                timing.unlink(missing_ok=True)
                run([*commands[label], "--timing-json", timing, "--", *args(case, 0)], frozen)
                if dest.read_bytes() != oracles[case]:
                    raise ValueError((engine, label, case))
                data = json.loads(timing.read_text())
                return data.get("start_function_ns", data.get("run_ns"))

            if engine == "aot":
                for label in LABELS:
                    commands[label].extend(["--cache", work / f"{label}-{level}.cwasm"])
                    compile_case(label, "squares")
            for case in oracles:
                row = rows[case] = {k: [] for k in LABELS}
                rounds = (4 if engine == "wtime" else 8) if case in CASES[:2] else 1
                for i in range(rounds):
                    for label in LABELS[::1 if i % 2 == 0 else -1]:
                        row[label].append(compile_case(label, case))
                print(engine, level, case, [round(median(row[k]) / 1e6, 2) for k in LABELS], flush=True)
                save()
            if level == 0:
                folder = work / engine
                shutil.copytree(frozen, folder)
                src = folder / "examples/maze.goose"
                original = src.read_bytes()
                expected_edits = []
                for i in range(3, 19):
                    src.write_bytes(original.replace(b"== '~' { 3 }", ("== '~' { %d }" % i).encode()))
                    run([opts.before, *args("maze", 0)], folder)
                    expected_edits.append((src.read_bytes(), (folder / "output.wasm").read_bytes()))
                if len({v for _, v in expected_edits}) != len(expected_edits):
                    raise ValueError("edits must produce distinct binaries")
                for label in LABELS:
                    result = watch(commands[label], args("maze", 0), folder, original, expected_edits)
                    report["watch"].setdefault(engine, {})[label] = result
                    print(engine, label, result, flush=True)
                    save()

    report["end_load"] = os.getloadavg()
    save()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp))
