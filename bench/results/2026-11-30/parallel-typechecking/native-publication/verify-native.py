"""Verify and time the scratch native publication path on frozen Blot2."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

WASM = "07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa"
IR = "31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e"
WARNINGS = "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"
PUBLICATION = ("bytes", "dirty_pages", "faults", "changed_rows", "type_aliases", "shared_effects",
               "launch_to_protect_ns", "protection_ns", "work_ns", "pack_ns",
               "wait_at_demand_ns", "relocate_ns", "index_ns", "after_pack_ns")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=13)
    parser.add_argument("--launch", type=int, default=450535)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--granule", type=int, default=1)
    parser.add_argument("--wait-exit", action="store_true")
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--jobs", type=int, default=8, help="driver jobs for timed rounds")
    parser.add_argument("--skip-output-checks", action="store_true",
                        help="omit the separate 1/8-job IR and Wasm matrix")
    args = parser.parse_args()
    env = {k:v for k,v in os.environ.items()
           if not k.startswith(("GOOSE_NATIVE_", "GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_", "GOOSE_RELOCATION_"))}
    command = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
               "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
               "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0"]
    data = dict(compiler=digest(args.compiler), cpus=sorted(os.sched_getaffinity(0)),
                arguments=[str(x) for x in command[1:]], rows=[])
    data.update(granule=args.granule, wait_exit=args.wait_exit, jobs=args.jobs)
    modes = {"native": (args.granule, args.wait_exit)}
    if args.sweep:
        modes = {"wait-exit": (1, True), **{f"granule-{n}": (n, False) for n in (1, 4, 16, 64)}}
    with tempfile.TemporaryDirectory(prefix="goose-native-publication-") as name, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
        directory = Path(name)
        wasm = directory / "output.wasm"
        ir = directory / "output.json"
        stats = directory / "stats.json"

        def run(mode, jobs, dump, rep):
            switches = env.copy()
            argv = command + ["--jobs", str(jobs)]
            if dump:
                argv += ["--dump-ir"]
            else:
                argv += ["-o", wasm, "--wasm-stats", stats]
            if mode in modes:
                granule, wait_exit = modes[mode]
                switches.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=f"{args.launch}:450606:450156",
                                GOOSE_LEASE_EXCHANGE="replay:771860", GOOSE_NATIVE_PUBLICATION="1",
                                GOOSE_NATIVE_GRANULE=str(granule))
                if wait_exit:
                    switches["GOOSE_NATIVE_WAIT_EXIT"]="1"
                if args.capture and jobs == 8 and not dump and rep == 0:
                    switches["GOOSE_RELOCATION_CAPTURE"] = str(args.capture.resolve())
            start = time.perf_counter_ns()
            with ir.open("wb") as stdout:
                proc = subprocess.run(argv, env=switches, stdout=stdout, stderr=subprocess.PIPE, timeout=90)
            wall = time.perf_counter_ns() - start
            raw.write(f"{mode} {jobs} {int(dump)} {rep}\n".encode() + proc.stderr)
            assert proc.returncode == 0, (proc.returncode, mode, proc.stderr[-5000:].decode(errors="replace"))
            row = dict(mode=mode, jobs=jobs, ir=dump, round=rep, wall_ns=wall,
                       output=digest(ir if dump else wasm))
            warnings = []
            for line in proc.stderr.splitlines(keepends=True):
                tag = next(iter(line.split(None, 1)), b"")
                if tag == b"NATIVE_PUBLICATION":
                    values = list(map(int, line.split()[1:]))
                    keys = PUBLICATION
                    if len(values) == 12:
                        keys = tuple(k for k in keys if k not in ("faults", "after_pack_ns"))
                    row["publication"] = dict(zip(keys, values, strict=True))
                elif not tag.startswith(b"PEER_"):
                    warnings.append(line)
            row["warnings"] = hashlib.sha256(b"".join(warnings)).hexdigest()
            assert row["output"] == (IR if dump else WASM), row
            assert row["warnings"] == WARNINGS, warnings
            if mode in modes:
                assert row["publication"]["type_aliases"] == 3
                assert row["publication"]["shared_effects"] == 437
            else:
                assert "publication" not in row
            if not dump:
                timing = json.loads(stats.read_text())
                for k in ("parse_ns", "typecheck_ns", "lifetime_ns", "backend_ns"):
                    row[k] = timing[k]
                row["checker_ns"] = row["typecheck_ns"] - row["lifetime_ns"]
            data["rows"].append(row)
            args.out.write_text(json.dumps(data, indent=2)+"\n")
            print(mode, jobs, dump, rep, round(wall/1e6,2), row.get("publication"), flush=True)

        order = ["control", *modes]
        if not args.sweep and not args.skip_output_checks:
            for jobs in (8, 1):
                for dump in (False, True):
                    for mode in order:
                        run(mode, jobs, dump, 0)
        for rep in range(1, args.pairs + 1):
            start = (rep - 1) % len(order)
            for mode in order[start:] + order[:start]:
                run(mode, args.jobs, False, rep)
    paired = defaultdict(dict)
    for row in data["rows"]:
        if row["round"]:
            paired[row["round"]][row["mode"]] = row
    if paired:
        data["paired_median_ns"] = {}
        for mode in modes:
            data["paired_median_ns"][mode] = {
                key: statistics.median(pair[mode][key] - pair["control"][key] for pair in paired.values())
                for key in ("wall_ns", "checker_ns", "lifetime_ns", "parse_ns", "backend_ns")}
    args.out.write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    main()
