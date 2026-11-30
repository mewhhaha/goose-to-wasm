#!/usr/bin/env python3
"""Account for expansion clones once when the ordered handoff pairs their IDs."""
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
    "G_L57662 g_t5 g_fn57662(int64_t g_base,g_t354 g_s8207,g_t1515 g_s8208,g_t5 g_s8209,g_t1518 g_s8210) {",
    """static int track_expansion_clones;
static void record_expansion_clone(int64_t node);
G_L57662 g_t5 g_fn57662(int64_t g_base,g_t354 g_s8207,g_t1515 g_s8208,g_t5 g_s8209,g_t1518 g_s8210) {""",
)
replace(
    "g_store_nn_17(g_v317,g_v316);\ng_t5 g_v318=g_s16304.f1;",
    """g_store_nn_17(g_v317,g_v316);
if (track_expansion_clones && g_v5) record_expansion_clone(g_s16349);
g_t5 g_v318=g_s16304.f1;""",
)
replace(
    """    size_t key_count;
} OwnedTape;""",
    """    size_t key_count;
    size_t expansion_count;
    uint32_t expansion_clones[32768];
} OwnedTape;""",
)
replace(
    "    profile_body_frames = getenv(\"GOOSE_NATIVE_PROFILE_BODIES\") != NULL;",
    """    profile_body_frames = getenv("GOOSE_NATIVE_PROFILE_BODIES") != NULL;
    track_expansion_clones = getenv("GOOSE_NATIVE_EXPANSION_LEDGER") != NULL;""",
)
replace(
    "static void owner_stop(void) { owner_tracking = 0; }",
    """static void owner_stop(void) { owner_tracking = 0; }

static void record_expansion_clone(int64_t node) {
    if (!owned || owned_side < 0) return;
    OwnedTape *tape = &owned->side[owned_side];
    if (tape->expansion_count == sizeof tape->expansion_clones / sizeof *tape->expansion_clones)
        return;
    assert(node >= 0 && node <= UINT32_MAX);
    assert(!tape->expansion_count || tape->expansion_clones[tape->expansion_count - 1] < (uint32_t)node);
    tape->expansion_clones[tape->expansion_count++] = (uint32_t)node;
}""",
)
replace(
    "static void state_project(void) {",
    """static bool expansion_charged(const OwnedTape *tape, int64_t node) {
    size_t first = 0, last = tape->expansion_count;
    while (first < last) {
        size_t mid = first + (last - first) / 2;
        if (tape->expansion_clones[mid] < node) first = mid + 1;
        else last = mid;
    }
    return first < tape->expansion_count && tape->expansion_clones[first] == node;
}

static int64_t projected_expansion_count(const DeltaProgram *p, const DeltaChecker *c,
                                         const DeltaChecker *before) {
    int64_t work = native_shared->c.C_expansion_nodes - before->C_expansion_nodes;
    int64_t count = c->C_expansion_nodes + work;
    if (!track_expansion_clones) return count;
    SPARSE_REQUIRE(ordered_prelude_mode && checkpoint_stop < 0 && !early_frontend && !stream_packet);
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    int64_t predecessor = c->C_expansion_nodes - before->C_expansion_nodes;
    fprintf(stderr, "LIVE_EXPANSION_COUNTS %" PRId64 " %" PRId64 " %zu %zu\\n",
            predecessor, work, prior->expansion_count, worker->expansion_count);
    SPARSE_REQUIRE(work >= 0 && predecessor >= 0 &&
                   worker->expansion_count == (size_t)work &&
                   prior->expansion_count == (size_t)predecessor);
    size_t duplicates = 0;
    for (size_t i = 0; i < worker->expansion_count; ++i) {
        int64_t node = live_node_id(O_NODES, worker->expansion_clones[i]);
        SPARSE_REQUIRE(node >= 0);
        if (expansion_charged(prior, node)) ++duplicates;
    }
    count -= (int64_t)duplicates;
    SPARSE_REQUIRE(count <= p->P_expansion_limit);
    fprintf(stderr, "LIVE_EXPANSION_LEDGER %" PRId64 " %" PRId64 " %zu %" PRId64 "\\n",
            predecessor, work, duplicates, count);
    return count;
}

static void state_project(void) {""",
)
replace(
    "    c->C_expansion_nodes += native_shared->c.C_expansion_nodes - check_c->C_expansion_nodes;",
    "    c->C_expansion_nodes = projected_expansion_count(p, c, check_c);",
)
args.output.write_text(source)
