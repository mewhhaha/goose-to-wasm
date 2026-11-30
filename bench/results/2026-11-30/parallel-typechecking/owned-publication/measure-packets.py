"""Compare packing costs on the larger Blot2 worker with the same executable."""
from collections import defaultdict
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import subprocess
import tempfile
import time

PACKET = ("bytes", "saved_pages", "faults", "changed_rows", "launch_ns", "protect_ns",
          "checking_ns", "pack_ns", "ready_after_demand_ns")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for opt in ("compiler", "entry", "stdlib", "layout", "probe", "out"):
        cli.add_argument("--" + opt, type=Path, required=True)
    cli.add_argument("--rounds", type=int, default=5)
    args = cli.parse_args()
    probe = runpy.run_path(str(args.probe))
    tables = [f"{group}.{label}" for group, label in re.findall(
        r"offsetof\(Delta(Program|Checker),f\d+\), /\* (\w+) \*/", args.layout.read_text())]
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GOOSE_NATIVE_", "GOOSE_DELTA_", "GOOSE_LEASE_", "GOOSE_CHECK_"))}
    common = [args.compiler.resolve(), args.entry.resolve(), "--stdlib", args.stdlib.resolve(),
              "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
              "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0",
              "--jobs", "8"]
    early, late = "9603:9854:660668", "9721:9854:660668"
    modes = [
        ("ordinary", None, {}),
        ("early-shadow", early, {}),
        ("early-copy-rows", early, dict(GOOSE_NATIVE_PUBLICATION="1", GOOSE_NATIVE_COPY_ROWS="1")),
        ("early-direct", early, dict(GOOSE_NATIVE_PUBLICATION="1")),
        ("early-direct-four", early, dict(GOOSE_NATIVE_PUBLICATION="1", GOOSE_NATIVE_GRANULE="4")),
        ("early-whole-nodes", early, dict(GOOSE_NATIVE_PUBLICATION="1", GOOSE_NATIVE_WHOLE_NODES="1")),
        ("late-shadow", late, {}),
        ("late-direct", late, dict(GOOSE_NATIVE_PUBLICATION="1")),
    ]
    data = dict(compiler=probe["digest"](args.compiler), cpus=sorted(os.sched_getaffinity(0)),
                argv=list(map(str, common[1:])), rows=[])
    with tempfile.TemporaryDirectory(prefix="goose-packets-") as name, \
         gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
        wasm = Path(name)/"out.wasm"
        stats = Path(name)/"stats.json"
        for run in range(args.rounds):
            r = run % len(modes)
            for label, pair, switches in modes[r:] + modes[:r]:
                runenv = env | switches
                if pair:
                    runenv.update(GOOSE_DELTA_CALLS="0", GOOSE_LEASE_LOOKAHEAD=pair)
                start = time.perf_counter_ns()
                proc = subprocess.run(common+["-o", wasm, "--wasm-stats", stats],
                                      env=runenv, capture_output=True, timeout=45)
                elapsed = time.perf_counter_ns() - start
                raw.write(f"{run} {label}\n".encode() + proc.stderr)
                assert proc.returncode == 0, (label, proc.stderr[-4000:].decode())
                block, regular, sections = {}, [], {}
                for line in proc.stderr.splitlines(keepends=True):
                    tag, _, payload = line.partition(b" ")
                    if tag == b"NATIVE_PACKET":
                        block = dict(zip(PACKET, map(int, payload.split()), strict=True))
                    elif tag == b"NATIVE_SECTION":
                        i, rows, size, added, width = map(int, payload.split())
                        sections[tables[i]] = dict(rows=rows, bytes=size, appended=added, width=width)
                    elif tag != b"LOOK_ORIGINS":
                        regular.append(line)
                parsed = probe["parse_log"](b"".join(regular))
                assert probe["digest"](wasm) == probe["WASM"] and parsed["warnings"] == probe["WARNINGS"]
                timing = json.loads(stats.read_text())
                row = dict(mode=label, round=run, wall_ns=elapsed,
                           checker_ns=timing["typecheck_ns"] - timing["lifetime_ns"],
                           lifetime_ns=timing["lifetime_ns"], output=probe["WASM"],
                           warnings=parsed["warnings"])
                if pair:
                    def elapsed_ns(part):
                        return parsed["phases"][part]["end"] - parsed["phases"][part]["start"]
                    row.update(predecessor_ns=elapsed_ns("PREDECESSOR"), serial_ns=elapsed_ns("SERIAL"),
                               shadow_worker_ns=elapsed_ns("EARLY"))
                assert bool(switches) == bool(block)
                if block:
                    assert sum(s["bytes"] + s["appended"]*s["width"] for s in sections.values()) == block["bytes"]
                    row["packet"] = block
                    row["sections"] = sections
                    row["remaining_overlap_ns"] = row["serial_ns"] - max(block["ready_after_demand_ns"], 0)
                data["rows"].append(row)
                print(run, label, round(elapsed/1e6,2), block, flush=True)
                args.out.write_text(json.dumps(data, indent=2)+"\n")
    pairs = defaultdict(dict)
    for row in data["rows"]:
        pairs[row["round"]][row["mode"]] = row
    data["paired_median_ns"] = {
        label: {field: statistics.median(p[label][field] - p[shadow][field] for p in pairs.values())
                for field in ("wall_ns", "checker_ns", "predecessor_ns")}
        for label, pair, options in modes if options
        for shadow in (("early-shadow" if pair == early else "late-shadow"),)
    }
    args.out.write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    main()
