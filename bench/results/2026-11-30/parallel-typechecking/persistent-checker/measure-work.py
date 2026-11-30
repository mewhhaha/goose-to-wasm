"""Verify and time optional checker scratch reclamation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=9)
    parser.add_argument("--expected-wasm")
    parser.add_argument("--expected-ir")
    args = parser.parse_args()
    env = {key: value for key, value in os.environ.items()
           if not (key.startswith("GOOSE_CHECK_") or key.startswith("GOOSE_RECLAIM_"))}
    common = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
              "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
              "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    result = {"compiler": sha(args.compiler), "args": [str(x) for x in common[1:]],
              "cpus": sorted(os.sched_getaffinity(0)), "verified": [], "trials": []}
    with tempfile.TemporaryDirectory(prefix="goose-list-reclaim-") as tmp:
        work = Path(tmp)
        out = work / "module.wasm"
        stats = work / "stats.json"
        stderr = work / "stderr"
        ir = work / "ir.json"

        def compile(mode, jobs=8, use_ir=False):
            switches = dict(env, GOOSE_RECLAIM_CHECK_STATS="1")
            if mode == "trim":
                switches["GOOSE_RECLAIM_CHECK_WORK"] = "1"
            command = ["timeout", "120", *common, "--jobs", str(jobs)]
            command += ["--dump-ir"] if use_ir else ["-o", out, "--wasm-stats", stats]
            with ir.open("wb") as stream, stderr.open("wb") as errors:
                start = time.perf_counter_ns()
                with subprocess.Popen(command, env=switches, stdout=stream, stderr=errors) as run:
                    _, status, usage = os.wait4(run.pid, 0)
                    run.returncode = os.waitstatus_to_exitcode(status)
                wall = time.perf_counter_ns() - start
            error_output = stderr.read_bytes()
            assert run.returncode == 0, error_output[-1200:].decode(errors="replace")
            fields = ("remaining_integer_rows", "remaining_binding_rows", "trimmed_integer_rows",
                      "trimmed_binding_rows", "integer_retained_calls", "binding_retained_calls")
            scratch = {}
            diagnostics = []
            for line in error_output.splitlines(keepends=True):
                if line.startswith(b"CHECK_SCRATCH "):
                    assert not scratch
                    scratch = dict(zip(fields, map(int, line.split()[1:]), strict=True))
                else:
                    diagnostics.append(line)
            assert scratch and bool(scratch["trimmed_integer_rows"]) == (mode == "trim")
            row = dict(mode=mode, jobs=jobs, ir=use_ir, wall_ns=wall, peak_kib=usage.ru_maxrss,
                       user_s=usage.ru_utime, system_s=usage.ru_stime, scratch=scratch,
                       output=sha(ir if use_ir else out),
                       diagnostics=hashlib.sha256(b"".join(diagnostics)).hexdigest())
            if not use_ir:
                s = json.loads(stats.read_text())
                row.update(lifetime_ns=s["lifetime_ns"],
                           checking_ns=s["typecheck_ns"] - s["lifetime_ns"])
            return row

        expected = {}
        for use_ir, pin in ((True, args.expected_ir), (False, args.expected_wasm)):
            for jobs in (1, 8):
                for mode in ("control", "trim"):
                    row = compile(mode, jobs, use_ir)
                    key = (row["output"], row["diagnostics"])
                    expected.setdefault(use_ir, key)
                    assert expected[use_ir] == key, row
                    assert not pin or row["output"] == pin, row
                    result["verified"].append(row)
        for round_no in range(args.rounds + 1):
            trial = {}
            for mode in (("control", "trim") if round_no % 2 == 0 else ("trim", "control")):
                row = compile(mode)
                assert expected[False] == (row["output"], row["diagnostics"])
                trial[mode] = row
            result["trials"].append(trial)
            print(round_no, round(trial["control"]["wall_ns"] / 1e6, 2),
                  round(trial["trim"]["wall_ns"] / 1e6, 2), flush=True)
        if args.rounds:
            result["paired_medians"] = {
                key: statistics.median(t["trim"][key] - t["control"][key] for t in result["trials"][1:])
                for key in ("wall_ns", "checking_ns", "lifetime_ns", "peak_kib", "user_s", "system_s")
            }
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
