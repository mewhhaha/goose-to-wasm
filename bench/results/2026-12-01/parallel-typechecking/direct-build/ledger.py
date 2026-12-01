#!/usr/bin/env python3
"""Identify work already done by the coordinator between launch and demand."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


point = "static uint64_t direct_launched;"
replace(point, point + "\nstatic int64_t direct_launch_frames;")
point = "    owner_lengths(p, c, build_prefix_length);"
replace(point, point + "\n    direct_launch_frames = build_prefix_length[O_FRAMES];")
point = "        const uint64_t ordered_demand = delta_ns();"
replace(point, point + """
        if (direct_keeper > 0) report_build_frames(p, c, direct_launch_frames, 'I');""")
point = """    struct timespec deadline;
    SPARSE_REQUIRE(clock_gettime(CLOCK_MONOTONIC, &deadline) == 0);
    deadline.tv_nsec += 50000000;"""
replace(point, """    if (direct_build_mode && getenv("GOOSE_NATIVE_DIRECT_TRY_PLAN")) {
        int status;
        do { status = sem_trywait(&build_journal->ready); } while (status < 0 && errno == EINTR);
        return status == 0 && __atomic_load_n(&build_packet->valid, __ATOMIC_ACQUIRE);
    }
""" + point)
args.output.write_text(source)
