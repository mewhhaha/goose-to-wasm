"""Check end-to-end adoption without running the ordered sibling body."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

WASM = "07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa"
IR = "31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e"
WARNINGS = "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--layout", type=Path, default=Path("layout.h"))
    parser.add_argument("--planner", type=Path, default=Path("publish.py"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=0)
    parser.add_argument("--keep-capture", type=Path)
    args = parser.parse_args()
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_", "GOOSE_RELOCATION_"))}
    data = dict(compiler=digest(args.compiler), cpus=sorted(os.sched_getaffinity(0)), rows=[])
    with tempfile.TemporaryDirectory(prefix="goose-relocation-") as temp, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
        work = Path(temp)
        output = work / "output.wasm"
        stdout = work / "stdout"
        common = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
                  "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
                  "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
        data["arguments"] = [str(a) for a in common[1:]]

        def run(mode, jobs, ir, rep):
            switches = env.copy()
            images = work / f"{mode}-{jobs}-{int(ir)}-{rep}"
            if mode in ("adopt", "capture"):
                images.mkdir()
                switches.update(
                    GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD="450535:450606:450156",
                    GOOSE_LEASE_EXCHANGE="replay:771860", GOOSE_RELOCATION_CAPTURE=str(images),
                )
                if mode == "adopt":
                    switches.update(GOOSE_RELOCATION_ADOPT=str(args.planner.resolve()),
                                    GOOSE_RELOCATION_LAYOUT=str(args.layout.resolve()),
                                    GOOSE_RELOCATION_SOURCES=str(args.sources.resolve()))
            argv = common + ["--jobs", str(jobs)]
            argv += ["--dump-ir"] if ir else ["-o", output]
            started = time.perf_counter_ns()
            with stdout.open("wb") as sink:
                run_result = subprocess.run(argv, env=switches, stdout=sink, stderr=subprocess.PIPE,
                                            timeout=90)
            elapsed = time.perf_counter_ns() - started
            raw.write(f"{mode} {jobs} {int(ir)} {rep}\n".encode() + run_result.stderr)
            assert run_result.returncode == 0, (mode, jobs, ir, run_result.returncode,
                                                 run_result.stderr[-5000:].decode("utf-8", "replace"))
            row = {"mode": mode, "jobs": jobs, "ir": ir, "round": rep, "wall_ns": elapsed}
            if mode == "adopt":
                markers = [line for line in run_result.stderr.splitlines() if line.startswith(b"RELOCATION_ADOPT ")]
                assert len(markers) == 1 and not (images / "ordered-out.bin").exists()
                row["publication"] = dict(zip(
                    ("bytes", "planning_ns", "install_ns"), map(int, markers[0].split()[1:]), strict=True))
                plan = json.loads((images / "adopt.json").read_text())
                assert plan["duplicate_effects"] == 437
                row["plan"] = plan
                if args.keep_capture and jobs == 8 and not ir and rep == 0:
                    shutil.copytree(images, args.keep_capture / "adopt")
            elif mode == "capture" and args.keep_capture:
                shutil.copytree(images, args.keep_capture / "reference")
            diagnostics = b"".join(line for line in run_result.stderr.splitlines(keepends=True)
                                   if not line.startswith((b"PEER_", b"LOOK_", b"RELOCATION_")))
            row["output"] = digest(stdout if ir else output)
            row["warnings"] = hashlib.sha256(diagnostics).hexdigest()
            assert row["output"] == (IR if ir else WASM), row
            assert row["warnings"] == WARNINGS, diagnostics
            data["rows"].append(row)
            args.out.write_text(json.dumps(data, indent=2)+"\n")
            print(mode, jobs, ir, rep, round(elapsed/1e6,1), row.get("publication"), flush=True)
            if images.exists():
                shutil.rmtree(images)

        if args.keep_capture:
            run("capture", 8, False, 0)
        for jobs in (8, 1):
            for ir in (False, True):
                for mode in ("control", "adopt"):
                    run(mode, jobs, ir, 0)
        for rep in range(1, args.rounds+1):
            for mode in (("adopt","control") if rep%2 else ("control","adopt")):
                run(mode, 8, False, rep)


if __name__ == "__main__":
    main()
