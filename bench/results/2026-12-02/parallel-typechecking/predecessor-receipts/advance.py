#!/usr/bin/env python3
"""Resolve the sort span after advancing the prepare worker's body demands."""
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
    """    const int64_t local_id = 1819, prior_id = 1779;
    if (local_id < spec->first || local_id >= spec->wlen || prior_id >= spec->plen)
        return;""",
    """    const int64_t prior_id = 1779;
    if (prior_id < spec->first || prior_id >= spec->plen) return;
    int64_t local_id = -1;
    for (int64_t candidate = spec->first; candidate < spec->wlen; ++candidate) {
        if (spec->alias[candidate - spec->first] != prior_id) continue;
        if (local_id >= 0) return;
        local_id = candidate;
    }
    if (local_id < 0) return;""",
)
replace(
    "static bool sibling_project_packet(int64_t, int64_t *, int64_t);\n",
    "static bool sibling_project_packet(int64_t, int64_t *, int64_t);\n"
    "static bool predecessor_waitable(int64_t);\n",
)
replace(
    """    if (peer_exchange->mode == PEER_READY) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);
    } else {
        struct timespec until;
        if (clock_gettime(CLOCK_REALTIME, &until) != 0) abort();
        until.tv_sec += 1;
        do { status = sem_timedwait(&slot->ready, &until); } while (status < 0 && errno == EINTR);
    }""",
    """    const bool bounded = peer_exchange->mode == PEER_READY && predecessor_waitable(route);
    if (peer_exchange->mode == PEER_READY && !bounded) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);
    } else {
        struct timespec until;
        if (clock_gettime(CLOCK_REALTIME, &until) != 0) abort();
        if (bounded) {
            until.tv_nsec += 3000000;
            if (until.tv_nsec >= 1000000000) {
                ++until.tv_sec;
                until.tv_nsec -= 1000000000;
            }
        } else ++until.tv_sec;
        uint64_t start = bounded ? delta_ns() : 0;
        do { status = sem_timedwait(&slot->ready, &until); } while (status < 0 && errno == EINTR);
        if (bounded)
            fprintf(stderr, "LIVE_PREDECESSOR_WAIT %d %" PRIu64 "\\n", status, delta_ns() - start);
    }""",
)
anchor = 'static bool sibling_project_packet(int64_t route, int64_t *words, int64_t used) {'
replace(anchor, r'''static bool predecessor_waitable(int64_t route) {
    if (route <= PEER_SLOTS || !predecessor_receipt_selected(941758) ||
        !getenv("GOOSE_DISPATCH_PREDECESSOR_WAIT")) return false;
    const size_t index = (size_t)(route - PEER_SLOTS - 1);
    const size_t count = __atomic_load_n(&sibling_bodies->count, __ATOMIC_ACQUIRE);
    return index < count && sibling_bodies->slots[index].token == 774401;
}

''' + anchor)
args.output.write_text(source)
