#!/usr/bin/env python3
"""Compare an early producer's body summary against ordered donor checking."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    update('} PeerExchange;', '''
    PeerPacket early_group;
    uint64_t group_started, group_published;
    int64_t group_function;
} PeerExchange;''')
    update('static PeerExchange *peer_exchange;', '''static PeerExchange *peer_exchange;
static bool early_group_reporting;''')
    update('    peer->future = future;', '''    const char *group = getenv("GOOSE_GROUP_EARLY_CHECK");
    if (group) {
        char *end;
        int64_t fn = strtoll(group, &end, 10);
        if (!sibling_peer || end == group || *end || fn < 0 || fn >= nodes) abort();
        peer->group_function = fn;
    }
    peer->future = future;''')
    update('    peer_copy(delta_child ? &peer_exchange->early : &peer_exchange->ordered, values, reason);',
           '''    if (early_group_reporting) {
        peer_copy(&peer_exchange->early_group, values, reason);
        __atomic_store_n(&peer_exchange->group_published, delta_ns(), __ATOMIC_RELEASE);
        return;
    }
    peer_copy(delta_child ? &peer_exchange->early : &peer_exchange->ordered, values, reason);''')
    update('    peer_print_packet("EARLY", &peer->early);', '''    if (peer->group_function) {
        uint64_t published = __atomic_load_n(&peer->group_published, __ATOMIC_ACQUIRE);
        PeerPacket *group = &peer->early_group;
        for (size_t i = 0; i < peer->count; ++i) {
            PeerSlot *ordered = &peer->slots[i];
            if (ordered->producer != peer->group_function) continue;
            PeerPacket *result = &ordered->result;
            int64_t first = -1;
            for (int64_t j = 0; j < group->count && j < result->count; ++j) {
                if (group->words[j] != result->words[j]) { first = j; break; }
            }
            fprintf(stderr, "LIVE_EARLY_GROUP_COMPARE %" PRId64 " %" PRIu64 " %" PRIu64
                    " %" PRIu64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                    peer->group_function, peer->group_started, published, ordered->requested,
                    group->reason, result->reason, group->count, result->count, first);
            if (first >= 0) {
                peer_print_packet("GROUP_PROBE", group);
                peer_print_packet("GROUP_ORDERED", result);
            }
        }
    }
    peer_print_packet("EARLY", &peer->early);''')
    update('''    if (early_prefix_plan) probe_early_prefix(base, p, c);
    _exit(0);''', '''    if (early_prefix_plan) probe_early_prefix(base, p, c);
    if (peer_exchange && peer_exchange->group_function) {
        int64_t fn = peer_exchange->group_function;
        int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
        int64_t warnings = owner_table(p, c, T_P_warnings).len;
        peer_exchange->group_started = delta_ns();
        check(base, p, c, fn);
        early_group_reporting = true;
        g_fn144222(base, p, c, fn, diagnostics, warnings, 0);
        early_group_reporting = false;
    }
    _exit(0);''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
