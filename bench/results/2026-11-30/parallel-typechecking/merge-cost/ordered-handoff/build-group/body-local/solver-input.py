#!/usr/bin/env python3
"""Feed a completed ordered callee to the next body without changing the first two workers."""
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
    "static PeerExchange *peer_exchange;",
    """static PeerExchange *peer_exchange;
static int build_peer_mode, build_peer_consumer;""",
)
replace(
    """    if (mode < 0) abort();
    PeerExchange *peer = mmap""",
    """    if (mode < 0) abort();
    build_peer_mode = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;
    if (build_peer_mode && (mode != PEER_READY || getenv("GOOSE_LEASE_AUDIT"))) abort();
    PeerExchange *peer = mmap""",
)
replace(
    """    if (!peer) return 0;
    if (target == peer->future) return delta_child ? 3 : 4;
    if (target == peer->predecessor && !delta_child) return 5;""",
    """    if (!peer) return 0;
    if (build_peer_mode) {
        if (delta_child && !build_peer_consumer) return 0;
    } else {
        if (target == peer->future) return delta_child ? 3 : 4;
        if (target == peer->predecessor && !delta_child) return 5;
    }""",
)
replace(
    """static void peer_producer_complete(void) {
    if (!peer_exchange) return;""",
    """static void peer_producer_complete(void) {
    if (!peer_exchange || build_peer_mode) return;""",
)
replace(
    """                   (!peer_exchange || (prelude_only && ordered_prelude_mode && !early_frontend &&
                                       !root_input && peer_at_demand && !peer_exchange->audit)) &&""",
    """                   (!peer_exchange || (build_peer_mode && independent_complete &&
                                       !prelude_only && !early_frontend) ||
                    (prelude_only && ordered_prelude_mode && !early_frontend &&
                     !root_input && peer_at_demand && !peer_exchange->audit)) &&""",
)
replace(
    """        SPARSE_REQUIRE(await_build_process(build_complete_owner) == 0);
        build_complete_owner = 0;""",
    """        SPARSE_REQUIRE(await_build_process(build_complete_owner) == 0);
        build_complete_owner = 0;
        if (build_peer_mode) peer_complete();""",
)
replace(
    """    delta_child = 1;
    owned_side = -1;
    owner_stop();
    root_input = NULL;""",
    """    delta_child = 1;
    build_peer_consumer = build_peer_mode;
    owned_side = -1;
    owner_stop();
    root_input = NULL;""",
)
replace(
    """    SPARSE_REQUIRE(delta_shared != MAP_FAILED);
    delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);""",
    """    SPARSE_REQUIRE(delta_shared != MAP_FAILED);
    plan_delta_tails();
    map_worker_delta_tails();
    delta_clear = open("/proc/self/clear_refs", O_WRONLY | O_CLOEXEC);""",
)
replace(
    """                " %" PRIu64 " %" PRIu64 "\\n", delta_ns(), delta_shared->size,
                delta_shared->ranges, delta_shared->live_bytes, delta_shared->appended_bytes);""",
    """                " %" PRIu64 " %" PRIu64 " %" PRIu64 "\\n", delta_ns(), delta_shared->size,
                delta_shared->ranges, delta_shared->live_bytes, delta_shared->appended_bytes,
                delta_shared->shared_bytes);""",
)
replace(
    """    native_owner_close();
    peer_complete();
    owned_side = -1;""",
    """    native_owner_close();
    if (build_peer_mode) reap_second_worker();
    peer_complete();
    owned_side = -1;""",
)
replace(
    """        stream_forget_map();
        peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""",
    """        stream_forget_map();
        if (!build_peer_mode) peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""",
)
args.output.write_text(source)
