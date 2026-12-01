#!/usr/bin/env python3
"""Measure matched specialization bodies across both independent workers."""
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


replace("    uint32_t expansion_clones[32768];\n} OwnedTape;",
        "    uint32_t expansion_clones[32768];\n    int32_t overlap_tokens[OWN_EVENTS];\n} OwnedTape;")
c = Path(__file__).with_name("profile.c").read_text()
needle = "static void owner_lengths(GRef p, GRef c, int64_t *out) {"
replace(needle, c + "\n" + needle)
needle = '    profile_body_frames = getenv("GOOSE_NATIVE_PROFILE_BODIES") != NULL;'
replace(needle, needle + """
    profile_worker_overlap = getenv("GOOSE_NATIVE_PROFILE_OVERLAP") != NULL;""")
replace(
    "        if (profile_body_frames && tag == 1 && fn < owned->base[O_NODES])",
    """        if (tag == 1 && (profile_worker_overlap ||
                         (profile_body_frames && fn < owned->base[O_NODES])))""",
)
needle = "    t->finished_at = delta_ns();"
replace(needle, "    if (profile_worker_overlap) capture_overlap_tokens(t, p, c);\n" + needle)
needle = '        fprintf(stderr, "LIVE_COMPOSED_EVENTS %zu\\n", first_count);'
replace(needle, needle + """
        if (profile_worker_overlap) {
            const OwnedTape *worker = &owned->side[WORKER];
            const OwnedTape *first = &first_accepted_owners->side[WORKER];
            report_overlap_tape(first, "first", owned->base[O_NODES], p, c);
            report_overlap_tape(worker, "second", owned->base[O_NODES], p, c);
            for (size_t i = 0; i < first_count; ++i) {
                const OwnerPair *pair = &first_pairs[i];
                if (first->events[pair->prior].category == 1 && worker->events[pair->worker].category == 1)
                    fprintf(stderr, "LIVE_OVERLAP_MATCH %d %d\\n", pair->prior, pair->worker);
            }
        }""")
args.output.write_text(source)
