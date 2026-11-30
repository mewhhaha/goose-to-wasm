#!/usr/bin/env python3
"""Publish the three active dependencies from the same complete-worker cut."""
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
    """enum { INHERITED_ROUTE = PEER_SLOTS + 1, INHERITED_TARGET = 1341655 };
static PeerSlot *inherited_slot;""",
    """enum { INHERITED_ROUTE = PEER_SLOTS + 1 };
static const int64_t inherited_targets[] = {1341655, 446287, 441229};
static PeerSlot *inherited_slot;
static size_t inherited_count;
static unsigned inherited_at_cut;

static int64_t inherited_index(int64_t function) {
    for (size_t i = 0; i < inherited_count; ++i)
        if (inherited_targets[i] == function) return (int64_t)i;
    return -1;
}

static int inherited_function(int64_t function) {
    int64_t index = inherited_index(function);
    return index >= 0 && (inherited_at_cut & (1u << index)) != 0;
}

static int inherited_route(int64_t route) {
    return route >= INHERITED_ROUTE &&
           route - INHERITED_ROUTE < (int64_t)inherited_count;
}""",
)
replace(
    """    if (route == INHERITED_ROUTE && inherited_slot) return inherited_slot;""",
    """    if (inherited_route(route)) return &inherited_slot[route - INHERITED_ROUTE];""",
)
replace(
    """            if (inherited_slot && target == INHERITED_TARGET && !inherited_slot->producer_start) {
                inherited_slot->producer = target;
                inherited_slot->producer_start = delta_ns();
                return INHERITED_ROUTE + 5;
            }""",
    """            int64_t index = inherited_index(target);
            if (index >= 0 && !inherited_slot[index].producer_start) {
                inherited_slot[index].producer = target;
                inherited_slot[index].producer_start = delta_ns();
                return INHERITED_ROUTE + index + 5;
            }""",
)
replace("delta_child && route != INHERITED_ROUTE", "delta_child && !inherited_route(route)")
replace("    if (route == INHERITED_ROUTE) {", "    if (inherited_route(route)) {")
replace(
    """        inherited_slot = mmap(NULL, sizeof *inherited_slot, PROT_READ | PROT_WRITE,
                              MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(inherited_slot != MAP_FAILED && sem_init(&inherited_slot->ready, 1, 0) == 0);""",
    """        inherited_count = getenv("GOOSE_NATIVE_EXTRA_INHERITED") ?
                          sizeof inherited_targets / sizeof *inherited_targets : 1;
        inherited_slot = mmap(NULL, inherited_count * sizeof *inherited_slot,
                              PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(inherited_slot != MAP_FAILED);
        for (size_t i = 0; i < inherited_count; ++i)
            SPARSE_REQUIRE(sem_init(&inherited_slot[i].ready, 1, 0) == 0);""",
)
replace(
    """    if (!inherited_active(p, c, INHERITED_TARGET)) return;""",
    """    for (size_t i = 0; i < inherited_count; ++i) {
        if (inherited_slot[i].producer_start && inherited_active(p, c, inherited_targets[i]))
            inherited_at_cut |= 1u << i;
    }
    if (!inherited_at_cut) return;""",
)
replace(
    """    if (!inherited_slot || !build_peer_consumer || function != INHERITED_TARGET ||
        inherited_nodes <= function || !inherited_active(p, c, function) ||
        inherited_slot->requested) return 0;
    inherited_slot->worker = function;
    inherited_slot->requested = delta_ns();
    g_t1 good = read_emitter(base, p, c, function, INHERITED_ROUTE);
    fprintf(stderr, "LIVE_INHERITED_RECEIPT %d %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\\n", good,
            inherited_slot->result.reason, inherited_slot->reject[0],
            inherited_slot->reject[1], inherited_slot->reject[2], inherited_slot->applied);""",
    """    if (!build_peer_consumer || !inherited_function(function) ||
        inherited_nodes <= function || !inherited_active(p, c, function)) return 0;
    const int64_t index = inherited_index(function);
    PeerSlot *slot = &inherited_slot[index];
    if (slot->requested) return 0;
    slot->worker = function;
    slot->requested = delta_ns();
    g_t1 good = read_emitter(base, p, c, function, INHERITED_ROUTE + index);
    fprintf(stderr, "LIVE_INHERITED_RECEIPT %d %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n", good,
            slot->result.reason, slot->reject[0], slot->reject[1],
            slot->reject[2], slot->applied, function);""",
)
source = source.replace("function == INHERITED_TARGET", "inherited_function(function)")
source = source.replace("function != INHERITED_TARGET", "!inherited_function(function)")
assert "INHERITED_TARGET" not in source
args.output.write_text(source)
