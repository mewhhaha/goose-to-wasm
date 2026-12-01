#!/usr/bin/env python3
"""Use the early body summary and certify the donor result before ordered publication."""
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

    update('    int64_t group_function;',
           '''    int64_t group_function;
    bool group_install, group_received, group_applied;''')
    update('        peer->group_function = fn;',
           '''        peer->group_function = fn;
        peer->group_install = getenv("GOOSE_GROUP_EARLY_INSTALL") != NULL;''')
    update('''    slot->received = delta_ns();
    if (status < 0 || slot->result.reason != 0 || output.len < slot->result.count) return 0;''',
           '''    slot->received = delta_ns();
    PeerExchange *peer = peer_exchange;
    if (status < 0 && route <= PEER_SLOTS && peer->group_install &&
        slot->worker == peer->group_function &&
        __atomic_load_n(&peer->group_published, __ATOMIC_ACQUIRE)) {
        const PeerPacket *result = &peer->early_group;
        if (!result->reason && result->count && result->count <= output.len) {
            memcpy(output.data, result->words, (size_t)result->count * sizeof(int64_t));
            peer->group_received = true;
            return result->count;
        }
    }
    if (status < 0 || slot->result.reason != 0 || output.len < slot->result.count) return 0;''')
    update('''    slot->applied = count;
    fprintf(stderr, "LIVE_CALLEE_REUSE''',
           '''    slot->applied = count;
    PeerExchange *peer = peer_exchange;
    if (route <= PEER_SLOTS && peer->group_received && slot->worker == peer->group_function) {
        peer->group_applied = true;
        fprintf(stderr, "LIVE_EARLY_GROUP_APPLY %" PRId64 " %" PRId64 " %" PRIu64 " %" PRIu64 "\\n",
                slot->worker, count, peer->group_published, slot->received);
        return;
    }
    fprintf(stderr, "LIVE_CALLEE_REUSE''')
    update('static void peer_print_packet(const char *name, const PeerPacket *packet) {',
           '''/* The earlier checkpoint has already finished and its ready result is immutable. */
static bool certify_early_group(void) {
    PeerExchange *peer = peer_exchange;
    if (!peer || !peer->group_applied) return true;
    const PeerPacket *early = &peer->early_group;
    for (size_t i = 0; i < peer->count; ++i) {
        const PeerSlot *slot = &peer->slots[i];
        if (slot->worker != peer->group_function || slot->producer != peer->group_function)
            continue;
        const PeerPacket *donor = &slot->result;
        bool equal = slot->published && !donor->reason && donor->count == early->count &&
                     !memcmp(donor->words, early->words, (size_t)early->count * sizeof(int64_t));
        if (getenv("GOOSE_GROUP_EARLY_REJECT")) equal = false;
        fprintf(stderr, "LIVE_EARLY_GROUP_CERTIFY %" PRId64 " %" PRId64 " %d\\n",
                peer->group_function, early->count, equal);
        return equal;
    }
    fputs("LIVE_EARLY_GROUP_DONOR_MISSING\\n", stderr);
    return false;
}

static void peer_print_packet(const char *name, const PeerPacket *packet) {''')
    update('''            if (!native_ready()) return reject_checker_worker(true);
            report_packet();''',
           '''            if (!native_ready()) return reject_checker_worker(true);
            if (three_checkpoints && target == 1028544 && !certify_early_group())
                return reject_checker_worker(true);
            report_packet();''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
