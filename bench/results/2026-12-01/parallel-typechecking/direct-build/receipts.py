#!/usr/bin/env python3
"""Bind a direct launch to its own inherited function IDs."""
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
    "static const int64_t inherited_targets[] = {1341655, 446287, 441229};",
    """enum { DEFAULT_INHERITED_COUNT = 3, DIRECT_INHERITED_MAX = 16 };
static int64_t inherited_targets[DIRECT_INHERITED_MAX] = {1341655, 446287, 441229};""",
)
replace(
    """    inherited_count = getenv("GOOSE_NATIVE_EXTRA_INHERITED") ?
                      sizeof inherited_targets / sizeof *inherited_targets : 1;""",
    """    inherited_count = getenv("GOOSE_NATIVE_EXTRA_INHERITED") ? DEFAULT_INHERITED_COUNT : 1;
    const char *selected = direct_build_mode ? getenv("GOOSE_NATIVE_DIRECT_INHERITED") : NULL;
    if (selected) {
        inherited_count = 0;
        while (*selected) {
            char *end;
            int64_t target = strtoll(selected, &end, 10);
            SPARSE_REQUIRE(end != selected && target >= 0 &&
                           (!*end || *end == ',') && inherited_count < DIRECT_INHERITED_MAX);
            inherited_targets[inherited_count++] = target;
            selected = *end ? end + 1 : end;
        }
    }
    if (!inherited_count) return;""",
)
replace(
    """    for (size_t i = 0; i < inherited_count; ++i)
        SPARSE_REQUIRE(sem_init(&inherited_slot[i].ready, 1, 0) == 0);""",
    """    for (size_t i = 0; i < inherited_count; ++i) {
        inherited_slot[i].applied = -1;
        SPARSE_REQUIRE(sem_init(&inherited_slot[i].ready, 1, 0) == 0);
    }""",
)
replace(
    "        if (node == direct_cut && direct_keeper == 0) launch_direct_worker(base, p, c, check);",
    "        if (node == direct_cut && !direct_launched) launch_direct_worker(base, p, c, check);",
)
mark = '    if (!peer_exchange || !getenv("GOOSE_NATIVE_ALLOC_REQUIRE_PEERS")) return true;'
replace(mark, mark + """
    if (direct_build_mode) {
        for (size_t i = 0; i < inherited_count; ++i) {
            const PeerSlot *slot = &inherited_slot[i];
            if (slot->requested && (slot->applied < 0 || slot->reject[0] != 0)) {
                fprintf(stderr, "LIVE_BUILD_DIRECT_INHERITED_REJECT %" PRId64 " %" PRId64 "\\n",
                        inherited_targets[i], slot->reject[0]);
                return false;
            }
        }
    }""")
args.output.write_text(source)
