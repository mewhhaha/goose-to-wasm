#!/usr/bin/env python3
"""Sample the compiler's prepared-file mappings separately from timing."""
import argparse
import json
from pathlib import Path
import subprocess
from time import sleep


def descendants(pid):
    yield pid
    try:
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
    except OSError:
        return
    for child in children:
        yield from descendants(int(child))


def has_compiler(pid, compiler):
    try:
        argv0 = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0", 1)[0].decode()
    except (OSError, UnicodeError):
        return False
    return Path(argv0).name == compiler


def mapping(pid):
    totals = {"rss_kib": 0, "shmem_pmd_kib": 0}
    try:
        with Path(f"/proc/{pid}/smaps").open() as source:
            active = False
            for line in source:
                if line.strip() and "-" in line.split(maxsplit=1)[0]:
                    active = "/memfd:goose-prepared-pair" in line
                if active and line.startswith("Rss:"):
                    totals["rss_kib"] += int(line.split()[1])
                if active and line.startswith("ShmemPmdMapped:"):
                    totals["shmem_pmd_kib"] += int(line.split()[1])
    except OSError:
        return None
    return totals


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("compiler")
parser.add_argument("output", type=Path)
parser.add_argument("command", nargs=argparse.REMAINDER)
args = parser.parse_args()
samples = {"samples_with_file": 0, "peak_file_rss_kib": 0, "peak_shmem_pmd_kib": 0}
with subprocess.Popen(args.command) as proc:
    while proc.poll() is None:
        for pid in descendants(proc.pid):
            if not has_compiler(pid, args.compiler):
                continue
            row = mapping(pid)
            if row and row["rss_kib"]:
                samples["samples_with_file"] += 1
                samples["peak_file_rss_kib"] = max(samples["peak_file_rss_kib"], row["rss_kib"])
                samples["peak_shmem_pmd_kib"] = max(samples["peak_shmem_pmd_kib"], row["shmem_pmd_kib"])
        sleep(0.005)
    assert proc.returncode == 0, proc.returncode
assert samples["samples_with_file"]
args.output.write_text(json.dumps(samples, indent=2) + "\n")
