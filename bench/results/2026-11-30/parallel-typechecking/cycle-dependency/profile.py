#!/usr/bin/env python3
"""Time body frames and keep the dependency mailbox open until ordered demand."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


marker = '    int64_t begin[O_COUNT], end[O_COUNT];'
replace(marker, marker + '\n    uint64_t start_ns, end_ns;')
marker = 'static uint64_t owned_start;'
replace(marker, marker + '\nstatic bool profile_body_frames, peer_at_demand;')
marker = '    owned_start = delta_ns();'
replace(marker, marker + '\n    profile_body_frames = getenv("GOOSE_NATIVE_PROFILE_BODIES") != NULL;')
marker = '        memcpy(entries[idx].begin, lengths, sizeof entries[idx].begin);'
replace(marker, marker + '''
        if (profile_body_frames && tag == 1 && fn < owned->base[O_NODES])
            entries[idx].start_ns = delta_ns();''')
marker = '        memcpy(event->end, lengths, sizeof event->end);'
replace(marker, marker + '''
        if (event->start_ns) event->end_ns = delta_ns();''')
marker = 'static bool native_owner_demand(GRef p, GRef c) {'
replace(marker, '''
static void body_frame_profile(GRef p, GRef c, uint64_t demand) {
    OwnerRows nodes = owner_table(p, c, own_table[O_NODES]);
    fprintf(stderr, "NATIVE_BODY_WINDOW %" PRIu64 " %" PRIu64 "\\n", owned_start, demand);
    for (int side = 0; side < SIDES; side++) {
        const OwnedTape *tape = &owned->side[side];
        for (int i = 0; i < tape->count; i++) {
            const OwnedEvent *e = &tape->events[i];
            if (!e->end_ns || e->function < 0) continue;
            int32_t token = cell32(owner_row(nodes, e->function, 64), 20);
            fprintf(stderr, "NATIVE_BODY_FRAME %c %" PRId64 " %" PRId32
                    " %" PRIu64 " %" PRIu64 " %" PRId64 "\\n",
                    side == WORKER ? 'W' : 'P', e->function, token, e->start_ns,
                    e->end_ns, e->end[O_FRAMES] - e->begin[O_FRAMES]);
        }
    }
}
''' + marker)
marker = '    uint64_t ready = delta_ns();\n    OwnerPair *pairs = malloc'
replace(marker, '    if (profile_body_frames) body_frame_profile(p, c, arrival);\n' + marker)
marker = '        look_state.start = -1;'
replace(marker, marker + '\n        peer_at_demand = getenv("GOOSE_PEER_CLOSE_AT_DEMAND") != NULL;')
marker = '        peer_producer_complete();'
replace(marker, '        if (!peer_at_demand) peer_producer_complete();')
marker = '        if (target != look_state.callee) abort();'
replace(marker, marker + '\n        if (peer_at_demand) peer_producer_complete();')
args.output.write_text(source)
