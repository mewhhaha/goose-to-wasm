#!/usr/bin/env python3
"""Exercise the early worker with a peer result published after its demand."""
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


point = "static PeerExchange *peer_exchange;"
replace(point, Path(__file__).with_name("peer.c").read_text() + "\n" + point)
point = '    build_peer_mode = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;'
replace(point, point + """
    build_peer_wait_us = peer_delay_setting("GOOSE_NATIVE_ALLOC_PEER_WAIT_US");
    build_peer_test_delay_us = peer_delay_setting("GOOSE_NATIVE_ALLOC_TEST_PEER_DELAY_US");""")
point = """        if (slot->requested) return 0;
        slot->worker = target;
        slot->requested = delta_ns();"""
replace(point, """        if (__atomic_load_n(&slot->requested, __ATOMIC_RELAXED)) return 0;
        slot->worker = target;
        __atomic_store_n(&slot->requested, delta_ns(), __ATOMIC_RELEASE);""")
point = """    if (slot->published || slot->producer_start) return 0;
    slot->producer = target;
    slot->producer_start = delta_ns();"""
replace(point, """    if (slot->published || slot->producer_start) return 0;
    slot->producer = target;
    __atomic_store_n(&slot->producer_start, delta_ns(), __ATOMIC_RELEASE);""")
point = "    peer_copy(&slot->result, values, reason);"
replace(point, """    if (build_peer_mode && build_peer_test_delay_us && !delta_child &&
        !inherited_route(route) && peer_exchange->tokens[route - 1] == 1134708)
        test_late_peer(slot);
""" + point)
point = """        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);"""
replace(point, point + """
        if (status < 0 && errno == EAGAIN && build_peer_consumer && build_peer_wait_us &&
            __atomic_load_n(&slot->producer_start, __ATOMIC_ACQUIRE)) {
            const uint64_t start = delta_ns();
            status = peer_wait_for(slot, build_peer_wait_us);
            fprintf(stderr, "LIVE_BUILD_PEER_WAIT %" PRId64 " %d %" PRIu64 "\\n",
                    peer_exchange->tokens[route - 1], status, delta_ns() - start);
        }""")
point = "static bool wait_build_journal(void) {"
replace(point, """static bool build_peer_plan_ready(void) {
    if (!peer_exchange || !getenv("GOOSE_NATIVE_ALLOC_REQUIRE_PEERS")) return true;
    for (size_t i = 0; i < peer_exchange->count; ++i) {
        const PeerSlot *slot = &peer_exchange->slots[i];
        if (slot->requested && (slot->applied < 0 || slot->reject[0] != 0)) {
            fprintf(stderr, "LIVE_BUILD_PEER_PLAN_REJECT %" PRId64 " %" PRId64 "\\n",
                    peer_exchange->tokens[i], slot->reject[0]);
            return false;
        }
    }
    return true;
}

""" + point)
point = "            allocation_plan_ready = ready && plan_build_ids(p, c);"
replace(point, "            allocation_plan_ready = ready && build_peer_plan_ready() && plan_build_ids(p, c);")
args.output.write_text(source)
