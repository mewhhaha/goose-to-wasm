#!/usr/bin/env python3
"""Carry exact expansion charges across both ordered checkpoint installations."""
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
    """    size_t expansion_count;
    uint32_t expansion_clones[32768];""",
    """    size_t expansion_count, expansion_start;
    uint32_t expansion_clones[32768];""",
)
replace(
    """static void record_expansion_clone(int64_t node) {
    if (!owned || owned_side < 0) return;
    OwnedTape *tape = &owned->side[owned_side];""",
    """static OwnedTape *expansion_trial_tape;

static void record_expansion_clone(int64_t node) {
    OwnedTape *tape = expansion_trial_tape;
    if (!tape && owned && owned_side >= 0) tape = &owned->side[owned_side];
    if (!tape) return;""",
)
replace(
    """static int64_t accepted_expansion_count;
static bool prepare_expansion_count(GRef p_ref, GRef c_ref) {
    if (!ordered_prelude_mode || checkpoint_stop >= 0 || early_frontend || stream_packet)
        return false;""",
    """static int64_t accepted_expansion_count;

static int compare_expansion_node(const void *left, const void *right) {
    uint32_t a = *(const uint32_t *)left, b = *(const uint32_t *)right;
    return (a > b) - (a < b);
}

static bool prepare_expansion_count(GRef p_ref, GRef c_ref) {
    bool dual = independent_complete && !prelude_only;
    if (early_frontend || (!dual && (!ordered_prelude_mode || checkpoint_stop >= 0 || stream_packet)))
        return false;""",
)
replace(
    """    int64_t work = native_shared->c.C_expansion_nodes - base;
    int64_t predecessor = c->C_expansion_nodes - base;
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    fprintf(stderr, "LIVE_EXPANSION_COUNTS %" PRId64 " %" PRId64 " %zu %zu\\n",
            predecessor, work, prior->expansion_count, worker->expansion_count);
    if (work < 0 || predecessor < 0 || worker->expansion_count != (size_t)work ||
        prior->expansion_count != (size_t)predecessor)
        return false;
    size_t duplicates = 0;
    for (size_t i = 0; i < worker->expansion_count; ++i) {""",
    """    const DeltaChecker *work_base = checkpoint_stop >= 0 ? &native_shared->checkpoint_c : &sparse_c;
    int64_t work = native_shared->c.C_expansion_nodes - work_base->C_expansion_nodes;
    int64_t predecessor = c->C_expansion_nodes - base;
    const OwnedTape *worker = &owned->side[WORKER], *prior = &owned->side[PREDECESSOR];
    size_t start = checkpoint_stop >= 0 ? worker->expansion_start : 0;
    if (start > worker->expansion_count) return false;
    size_t charges = worker->expansion_count - start;
    fprintf(stderr, "LIVE_EXPANSION_COUNTS %" PRId64 " %" PRId64 " %zu %zu\\n",
            predecessor, work, prior->expansion_count, charges);
    if (work < 0 || predecessor < 0 || charges != (size_t)work ||
        prior->expansion_count != (size_t)predecessor)
        return false;
    size_t duplicates = 0;
    for (size_t i = start; i < worker->expansion_count; ++i) {""",
)
replace(
    """    accepted_expansion_count = count;
    return true;""",
    """    if (dual && stream_packet && install_mode == 2) {
        OwnedTape *next = &stream_owners->side[PREDECESSOR];
        size_t limit = sizeof next->expansion_clones / sizeof *next->expansion_clones;
        if ((uint64_t)(count - base) > limit) return false;
        for (size_t i = start; i < worker->expansion_count; ++i) {
            int64_t mapped = live_node_id(O_NODES, worker->expansion_clones[i]);
            if (mapped > UINT32_MAX) return false;
            if (!expansion_charged(prior, mapped))
                next->expansion_clones[next->expansion_count++] = (uint32_t)mapped;
        }
        SPARSE_REQUIRE(next->expansion_count == (size_t)(count - base));
        qsort(next->expansion_clones, next->expansion_count, sizeof *next->expansion_clones,
              compare_expansion_node);
        fprintf(stderr, "LIVE_EXPANSION_FORWARDED %zu\\n", next->expansion_count);
    }
    accepted_expansion_count = count;
    return true;""",
)
replace(
    """    to->count = from->count;
    to->depth = from->depth;""",
    """    to->count = from->count;
    to->depth = from->depth;
    if (track_expansion_clones && side == PREDECESSOR && independent_complete && !prelude_only) {
        to->expansion_count = from->expansion_count;
        memcpy(to->expansion_clones, from->expansion_clones,
               from->expansion_count * sizeof *to->expansion_clones);
    }""",
)
replace(
    """    checkpoint_entry = event;
    memcpy(&native_shared->checkpoint_p""",
    """    checkpoint_entry = event;
    if (track_expansion_clones)
        owned->side[WORKER].expansion_start = owned->side[WORKER].expansion_count;
    memcpy(&native_shared->checkpoint_p""",
)
replace(
    """        if (install_mode != 2) {
            look_check(base, p, c, target, check, &look_state.serial);
            if (!shadow) {""",
    """        if (install_mode != 2) {
            if (track_expansion_clones && stream_packet && independent_complete && !prelude_only)
                expansion_trial_tape = &stream_owners->side[PREDECESSOR];
            look_check(base, p, c, target, check, &look_state.serial);
            expansion_trial_tape = NULL;
            if (!shadow) {""",
)
args.output.write_text(source)
