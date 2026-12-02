"""Verify the same-input schedule counterfactual on Blot2 and Fibonacci."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from measure import digest, observe, tree_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("probe", "tape", "blot", "stdlib", "aot-host", "output"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    args = parser.parse_args()
    blot = args.blot.resolve()
    probe = args.probe.resolve()
    host = args.aot_host.resolve()
    signatures = {}
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-schedule-app-") as tmp:
        work = Path(tmp)
        for mode in ("full", "stop-4", "tape", "tape-stop"):
            options = {"GOOSE_SCHEDULE": "tape" if mode.startswith("tape") else "time"}
            if mode.startswith("tape"):
                options["GOOSE_SCHEDULE_TAPE"] = str(args.tape.resolve())
            if mode.endswith("stop") or mode == "stop-4":
                options["GOOSE_SCHEDULE_LIMIT"] = "4"
            row, _, diagnostics = observe(probe, blot / "compiler-goose/src/main.goose",
                                          args.stdlib.resolve(), work, 8, mode,
                                          library=True, fingerprints=True, region=options)
            assert row["exit"] == 0, diagnostics
            output = work / "fib.wasm"
            output.unlink(missing_ok=True)
            proc = subprocess.run(
                [host, "--inc-cache", work / "aot", work / "out.wasm", "--entry", "blot_goose_main", "--",
                 "build-project", blot / "benchmarks/idiomatic/fibonacci.blot", output,
                 "--std-root", blot / "std", "--prelude", blot / "std/prelude.blot"],
                cwd=work, check=True, capture_output=True, timeout=60,
            )
            assert output.is_file(), proc
            signature = {"wasm": row["wasm"], "diagnostics": row["diagnostics"],
                         "fingerprints": [line for line in row["pass_states"] if not line.startswith("LIFEFP begin ")],
                         "fibonacci": digest(output.read_bytes())}
            if mode != "full":
                assert signature == signatures["full"], (mode, signature, signatures["full"])
            if mode.startswith("tape"):
                tape_row = next(line for line in row["schedule"] if line.startswith("SCHEDULETAPE "))
                assert int(tape_row.split()[3]) > 0, tape_row
            signatures[mode] = signature
            rows.append({"mode": mode, "signature": signature, "schedule": row["schedule"]})
    report = {"probe": digest(probe.read_bytes()), "host": digest(host.read_bytes()),
              "source": tree_digest(blot), "tape": digest(args.tape.read_bytes()), "rows": rows}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
