#!/usr/bin/env python3
"""Prioritize copies blocking an actual ordered checker write."""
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
    """static uint32_t *window_ready;
static size_t window_gate_count;""",
    """static uint32_t *window_ready, *window_requested;
static bool window_priority;
static size_t window_gate_count;
static unsigned window_priority_dispatches;
static uint8_t window_claimed[sizeof window_gates / sizeof *window_gates];""",
)
replace(
    """    return sizeof window_gates / sizeof *window_gates * sizeof *window_ready;""",
    """    return 2 * (sizeof window_gates / sizeof *window_gates) * sizeof *window_ready;""",
)
replace(
    """        window_ready = NULL;
    }
    window_gate_count = 0;""",
    """        window_ready = NULL;
        window_requested = NULL;
    }
    window_gate_count = 0;""",
)
replace(
    """            uint64_t began = delta_ns();
            while (!__atomic_load_n(&window_ready[i], __ATOMIC_ACQUIRE)) {""",
    """            uint64_t began = delta_ns();
            if (window_priority && began < window_gate_deadline &&
                !__atomic_load_n(&window_ready[i], __ATOMIC_ACQUIRE))
                __atomic_store_n(&window_requested[i], 1, __ATOMIC_RELEASE);
            while (!__atomic_load_n(&window_ready[i], __ATOMIC_ACQUIRE)) {""",
)
replace(
    """    window_ready = ready;
    window_gate_count = inherited_hole_count;""",
    """    window_ready = ready;
    window_requested = ready + sizeof window_gates / sizeof *window_gates;
    window_priority = getenv("GOOSE_NATIVE_PRIORITY_WINDOWS") != NULL;
    window_gate_count = inherited_hole_count;""",
)
replace(
    """static size_t hybrid_next;
static void *copy_hybrid_spans(void *unused) {""",
    """static size_t hybrid_next;

static size_t claim_hybrid_window(void) {
    if (!window_priority)
        return __atomic_fetch_add(&hybrid_next, 1, __ATOMIC_RELAXED);
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        if (__atomic_load_n(&window_requested[i], __ATOMIC_ACQUIRE) &&
            !__atomic_exchange_n(&window_claimed[i], 1, __ATOMIC_RELAXED)) {
            __atomic_add_fetch(&window_priority_dispatches, 1, __ATOMIC_RELAXED);
            return i;
        }
    }
    for (;;) {
        size_t index = __atomic_fetch_add(&hybrid_next, 1, __ATOMIC_RELAXED);
        if (index >= inherited_hole_count ||
            !__atomic_exchange_n(&window_claimed[index], 1, __ATOMIC_RELAXED))
            return index;
    }
}

static void *copy_hybrid_spans(void *unused) {""",
)
replace(
    """    (void)unused;
    for (;;) {
        size_t index = __atomic_fetch_add(&hybrid_next, 1, __ATOMIC_RELAXED);
        if (index >= inherited_hole_count) return NULL;""",
    """    (void)unused;
    for (;;) {
        size_t index = claim_hybrid_window();
        if (index >= inherited_hole_count) return NULL;""",
)
replace(
    """            fprintf(stderr, "LIVE_HYBRID_WORKER_COPY %" PRIu64 "\\n", delta_ns() - start);""",
    """            fprintf(stderr, "LIVE_HYBRID_WORKER_COPY %" PRIu64 "\\n", delta_ns() - start);
            if (window_priority)
                fprintf(stderr, "LIVE_WINDOW_PRIORITY %u\\n", window_priority_dispatches);""",
)
args.output.write_text(source)
