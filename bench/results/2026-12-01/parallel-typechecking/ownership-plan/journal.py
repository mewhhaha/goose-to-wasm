#!/usr/bin/env python3
"""Derive canonical append IDs from ownership before running the ordered body."""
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
    """static OwnedHandoff *owned;""",
    """static OwnedHandoff *owned, *build_initial_owners, *build_complete_owners;
static OwnedTape *build_record_tape;
static bool build_record_invalid;
static bool retire_owner_event(int64_t tag, int64_t fn);""",
)
replace(
    """static int native_owner_frame_fast(int64_t tag, int64_t fn) {
    if (!owner_direct || owned_side < 0) return false;""",
    """static bool record_build_event(int64_t tag, int64_t fn) {
    OwnedTape *tape = build_record_tape;
    if (!tape) return false;
    if (build_record_invalid) return true;
    if (!(tag & 1) && tape->depth == 0) {
        retire_owner_event(tag, fn);
        return true;
    }
    int64_t lengths[O_COUNT];
    for (int i = 0; i < O_COUNT; ++i)
        memcpy(&lengths[i], owner_cursors[i], sizeof lengths[i]);
    lengths[O_FLOW]++;
    if (tag & 1) {
        if (tape->count >= OWN_EVENTS || tape->depth >= OWN_DEPTH) {
            build_record_invalid = true;
            return true;
        }
        int32_t idx = tape->count++;
        OwnedEvent *event = &tape->events[idx];
        *event = (OwnedEvent){.category = tag, .function = fn, .first = -1, .last = -1, .next = -1};
        memcpy(event->begin, lengths, sizeof event->begin);
        if (tape->depth) {
            OwnedEvent *parent = &tape->events[tape->stack[tape->depth - 1]];
            if (parent->last >= 0) tape->events[parent->last].next = idx;
            else parent->first = idx;
            parent->last = idx;
        }
        tape->stack[tape->depth++] = idx;
    } else {
        OwnedEvent *event = &tape->events[tape->stack[--tape->depth]];
        if (tag != event->category + 1 ||
            ((tag == 2 || tag == 10 || tag == 12) && event->function != fn)) {
            build_record_invalid = true;
            return true;
        }
        event->function = fn;
        memcpy(event->end, lengths, sizeof event->end);
    }
    return true;
}

static int native_owner_frame_fast(int64_t tag, int64_t fn) {
    if (record_build_event(tag, fn)) return true;
    if (!owner_direct || owned_side < 0) return false;""",
)
replace(
    """uint8_t gt_owner_active(void) { return owned_side >= 0 || owner_tracking != 0; }""",
    """uint8_t gt_owner_active(void) {
    return owned_side >= 0 || owner_tracking != 0 || build_record_tape != NULL;
}""",
)
replace(
    """    if (owned)
        munmap(owned, sizeof *owned);""",
    """    if (owned && owned != build_complete_owners)
        munmap(owned, sizeof *owned);""",
)
point = "static int compare_append_node(const BuildNodePair *pair) {"
replace(point, Path(__file__).with_name("journal.c").read_text() + "\n" + point)
replace(
    """        create_build_packet();
        start_complete_worker(base, p, c, check);""",
    """        create_build_packet();
        if (build_share) create_build_journal();
        start_complete_worker(base, p, c, check);""",
)
replace(
    """    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);
    const int64_t added_diagnostics""",
    """    begin_build_journal(p, c, true);
    look_check(base, p, c, BUILD_ORDERED_BODY, check, &work);
    finish_build_journal(p, c);
    const int64_t added_diagnostics""",
)
replace(
    """            __atomic_store_n(&build_packet->valid, 1, __ATOMIC_RELEASE);""",
    """            __atomic_store_n(&build_packet->valid, 1, __ATOMIC_RELEASE);
            if (build_journal) SPARSE_REQUIRE(sem_post(&build_journal->ready) == 0);""",
)
replace(
    """        if (stream_stage == 1 && install_mode == 2) keep_build_prefix_maps(p, c);
        stream_forget_map();""",
    """        if (stream_stage == 1 && install_mode == 2) keep_build_prefix_maps(p, c);
        if (build_journal && stream_stage == 1 && install_mode == 2) {
            build_initial_owners = first_accepted_owners;
            first_accepted_owners = NULL;
            build_complete_owners = owned;
            for (size_t d = 0; d < O_COUNT; ++d) {
                build_first_maps[d] = stream_map[d];
                stream_map[d].alias = NULL;
            }
        }
        stream_forget_map();""",
)
replace(
    """        look_state.enabled = 0;
        return -1;
    }
    return 0;
}

static int64_t lease_begin_native""",
    """        if (build_complete_owners && owned_side < 0) begin_build_journal(p, c, false);
        look_state.enabled = 0;
        return -1;
    }
    return 0;
}

static int64_t lease_begin_native""",
)
replace(
    """        if (build_compare_appends) owner_lengths(p, c, build_meta->ordered_start);
        LookWork work = {0};""",
    """        const uint64_t ordered_demand = delta_ns();
        if (build_compare_appends) owner_lengths(p, c, build_meta->ordered_start);
        finish_build_journal(p, c);
        if (build_journal) {
            const bool ready = wait_build_journal();
            const uint64_t joined = delta_ns();
            allocation_plan_ready = ready && plan_build_ids(p, c);
            fprintf(stderr, "LIVE_BUILD_ALLOC_TIME %d %" PRIu64 " %" PRIu64 "\\n",
                    allocation_plan_ready, joined - ordered_demand, delta_ns() - joined);
        }
        LookWork work = {0};""",
)
replace("inspect_build_packet(p, c, work.began)", "inspect_build_packet(p, c, ordered_demand)")
replace(
    """    fprintf(stderr, "LIVE_BUILD_APPEND_REACH %zu %zu %zu %zu %zu\\n",
            direct_anchors, build_anchor_count, appended[0], appended[1], appended[2]);""",
    """    fprintf(stderr, "LIVE_BUILD_APPEND_REACH %zu %zu %zu %zu %zu\\n",
            direct_anchors, build_anchor_count, appended[0], appended[1], appended[2]);
    compare_allocation_plan(p, c);""",
)
replace(
    """if (read_inherited_receipt(g_base, g_s9538, g_s9539, g_s9540)) goto g_return;""",
    """if (read_inherited_receipt(g_base, g_s9538, g_s9539, g_s9540)) {
    if (g_s17175) g_fn96219(g_base, g_s9538, g_s9539, 2, g_s9540);
    goto g_return;
}""",
)
replace(
    """                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (owned_side >= 0) {""",
    """                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (build_record_tape) return;
    if (owned_side >= 0) {""",
)
args.output.write_text(source)
