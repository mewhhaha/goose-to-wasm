#!/usr/bin/env python3
"""Compare allocation spans around the first displaced node and specialization."""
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


replace(
    """    if (len <= 0 || len != span_length(b, 0, prior->tape->lengths[domain])) return;""",
    """    int64_t previous_len = span_length(b, 0, prior->tape->lengths[domain]);
    if (domain == O_NODES) {
        const OwnedEvent *event = &worker->tape->events[worker->choice.event];
        if (event->function == 669494 || event->function == 669523 || event->function == 665609) {
            const OwnedEvent *candidate = &prior->tape->events[prior->choice.event];
            fprintf(stderr, "LIVE_BUILD_ALLOC_SCOPE %" PRId64 " %" PRId64 " %d"
                    " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 "\\n", event->function, event->category,
                    prior->source, event->begin[domain], event->end[domain],
                    candidate->begin[domain], candidate->end[domain], len, previous_len);
        }
    }
    if (len <= 0 || len != previous_len) return;""",
)
replace(
    """    const int64_t start = before + 1 > at - 24 ? before + 1 : at - 24;""",
    """    const int64_t start = before + 1 > at - 512 ? before + 1 : at - 512;""",
)
replace(
    """        for (int64_t i = start; i <= at; ++i) {
            unsigned char row[64];""",
    """        const BuildAllocationMap *plan = &planned_ids[domain];
        for (int64_t i = start; i <= at; ++i) {
            if (i < plan->cut || i >= plan->end || plan->forward[i - plan->cut] < plan->prior)
                continue;
            unsigned char row[64];""",
)
args.output.write_text(source)
