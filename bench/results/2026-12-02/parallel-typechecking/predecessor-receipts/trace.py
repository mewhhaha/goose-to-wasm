#!/usr/bin/env python3
"""Trace ready Blot2 bodies in the ordered predecessor as well as both workers."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    """    OwnerPair *first_pairs = NULL;
    size_t first_count = 0;
    if (first_accepted_owners) {""",
    r'''    if (profile_worker_overlap && stream_stage == 1 && stream_target == 1028544) {
        const OwnedTape *prior = &owned->side[PREDECESSOR];
        const OwnedTape *worker = &owned->side[WORKER];
        report_overlap_tape(prior, "predecessor", owned->base[O_NODES], p, c);
        for (size_t i = 0; i < count; ++i) {
            const OwnerPair *pair = &pairs[i];
            if (prior->events[pair->prior].category == 1 &&
                worker->events[pair->worker].category == 1)
                fprintf(stderr, "LIVE_PREDECESSOR_OVERLAP %d %d\n", pair->prior, pair->worker);
        }
    }
    OwnerPair *first_pairs = NULL;
    size_t first_count = 0;
    if (first_accepted_owners) {''',
)
replace(
    """        fprintf(stderr, "LIVE_COMBINED_MATCHES %zu\\n", combined_compile_count);""",
    r'''        fprintf(stderr, "LIVE_COMBINED_MATCHES %zu\n", combined_compile_count);
        if (profile_worker_overlap && stream_stage == 1 && stream_target == 1028544) {
            report_overlap_tape(combined_compile_tape, "compile", owned->base[O_NODES], p, c);
            for (size_t i = 0; i < combined_compile_count; ++i) {
                const OwnerPair *pair = &combined_compile_pairs[i];
                if (combined_compile_tape->events[pair->prior].category == 1 &&
                    worker->events[pair->worker].category == 1)
                    fprintf(stderr, "LIVE_COMPILE_OVERLAP %d %d\n", pair->prior, pair->worker);
            }
        }''',
)
args.output.write_text(source)
