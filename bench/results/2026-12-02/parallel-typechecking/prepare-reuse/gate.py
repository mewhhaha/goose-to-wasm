#!/usr/bin/env python3
"""Keep prepare's root-seeding prefix on its ordinary checker path."""
from pathlib import Path
import sys


source = Path(sys.argv[1]).read_text()


def replace_once(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new)


replace_once(
    '''static void prepare_root_after(GRef c, uint64_t start) {
    OwnerRows rows = prepare_roots(c);''',
    '''static bool prepare_reuse_seeded;
static void prepare_root_after(GRef c, uint64_t start) {
    OwnerRows rows = prepare_roots(c);''',
)
replace_once(
    '''    fprintf(stderr, "LIVE_PREP_EARLY_ROOT %" PRId64 " %" PRIu64 "\\n", head, delta_ns() - start);
}

static void alias_prepare_receipt''',
    '''    prepare_reuse_seeded = true;
    fprintf(stderr, "LIVE_PREP_EARLY_ROOT %" PRId64 " %" PRIu64 "\\n", head, delta_ns() - start);
}

static void alias_prepare_receipt''',
)
replace_once(
    '''static int64_t sibling_route(int64_t token, int64_t fn, GRef p, GRef c) {
    if (!sibling_bodies''',
    '''static int64_t sibling_route(int64_t token, int64_t fn, GRef p, GRef c) {
    if (delta_child && sibling_peer_consumer && stream_target == 1028544 &&
        !prepare_reuse_seeded && getenv("GOOSE_DISPATCH_GATE_REUSE")) return 0;
    if (!sibling_bodies''',
)
args = sys.argv[2]
Path(args).write_text(source)
