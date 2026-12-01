#!/usr/bin/env python3
"""Stage a checker result produced by the ordered coordinator."""
from pathlib import Path
import sys


source, plan, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


start = text.index("static const ReplayTablePlan batch_tables_")
end = text.index("#define BATCH_BODIES", start)
scratch_start = text.index("typedef struct {\n    int32_t row;\n    int64_t before, after;", start)
scratch_end = text.index("} ScratchShape;", scratch_start) + len("} ScratchShape;")
scratch_types = text[scratch_start:scratch_end]
text = (text[:start] + scratch_types +
        "\nstatic const ScratchShape scratch_shapes[] = {{0}};\n" +
        plan.read_text() + "\n" + text[end:])
replace("static bool batch_activate(int64_t fn);", """
static bool ordered_replay;
static int32_t ordered_replay_root = -1;
static int reverse_role(void);
static bool ordered_replay_site(OwnedSite site);
static bool batch_activate(int64_t fn);""")
replace("""        if (reverse_slice_enabled && tag == 1 && stream_stage == 1 && owned_side == WORKER && batch_activate(fn))
            reverse_slice_enter(checkpoint_program, checkpoint_checker, fn, lengths);""",
        """        bool replay_worker = stream_stage == 1 && owned_side == WORKER;
        if (reverse_slice_enabled && tag == 1 && (ordered_replay ? reverse_role() >= 0 : replay_worker)
            && batch_activate(fn)) {
            ordered_replay_root = idx;
            reverse_slice_enter(checkpoint_program, checkpoint_checker, fn, lengths);
        }""")
replace("""        if (reverse_slice_enabled && tag == 2 && stream_stage == 1 && owned_side == WORKER &&
            batch_finishing(fn)) {""",
        """        bool replay_worker = stream_stage == 1 && owned_side == WORKER;
        bool replay_allowed = ordered_replay ?
            reverse_role() >= 0 && out->stack[out->depth] == ordered_replay_root : replay_worker;
        if (reverse_slice_enabled && tag == 2 && replay_allowed && batch_finishing(fn)) {""")
replace("""    if (owned_side != WORKER)
        return;
    assert(owned->sites < OWN_SITES);""",
        """    if (owned_side != WORKER) {
        if (ordered_replay && owned_side == PREDECESSOR)
            ordered_replay_site((OwnedSite){node, original, target, token, frame, before, after, checked});
        return;
    }
    assert(owned->sites < OWN_SITES);""")
replace("""static int reverse_role(void) {
    if (stream_target == 1028544) return 0;""",
        """static int reverse_role(void) {
    if (ordered_replay) {
        if (prepare_ordered_tape) return -1;
        if (owned_side == PREDECESSOR) return 0;
        return owned_side == WORKER && stream_stage == 1 && stream_target == 1028544 ? 1 : -1;
    }
    if (stream_target == 1028544) return 0;""")
replace("""        root_trace_program = p;""",
        """        root_trace_program = p;
        checkpoint_program = p;
        checkpoint_checker = c;""")
replace("""static void stream_prepare(GRef p) {
    replay_init();""", """static void stream_prepare(GRef p) {
    ordered_replay = getenv("GOOSE_ORDERED_REPLAY") != NULL;
    replay_init();""")
replace("""    replay_install = !strcmp(mode, "install");""",
        """    replay_install = !strcmp(mode, "install");
    SPARSE_REQUIRE(!ordered_replay || !replay_install);""")
replace("""static bool replay_sender_entry(GRef p, GRef c, const int64_t *at) {""",
        """static bool ordered_replay_site(OwnedSite site) {
    ReplayPacket *pack = replay_packet;
    if (!batch_active || !pack || !pack->valid) return false;
    if (pack->site_count == REPLAY_SITE_LIMIT) {
        pack->valid = false;
        return false;
    }
    pack->sites[pack->site_count++] = site;
    return true;
}

static bool replay_sender_entry(GRef p, GRef c, const int64_t *at) {""")
replace("""    const OwnedTape *tape = &owned->side[WORKER];
    pack->root = tape->count - 1;
    pack->sites_at = owned->sites;""",
        """    const OwnedTape *tape = &owned->side[ordered_replay ? PREDECESSOR : WORKER];
    pack->root = tape->count - 1;
    pack->sites_at = ordered_replay ? 0 : owned->sites;
    pack->site_count = 0;""")
replace("""    OwnedTape *tape = &owned->side[WORKER];
    SPARSE_REQUIRE(event == tape->events + pack->root);""",
        """    OwnedTape *tape = &owned->side[ordered_replay ? PREDECESSOR : WORKER];
    SPARSE_REQUIRE(event == tape->events + pack->root);""")
replace("""    pack->site_count = owned->sites - pack->sites_at;""",
        """    if (!ordered_replay) pack->site_count = owned->sites - pack->sites_at;""")
replace("""    memcpy(pack->sites, owned->site + pack->sites_at, pack->site_count * sizeof pack->sites[0]);""",
        """    if (!ordered_replay)
        memcpy(pack->sites, owned->site + pack->sites_at, pack->site_count * sizeof pack->sites[0]);""")
replace("""    if (!batch_active || batch_local_fn != fn || !owned || owned_side != WORKER ||
        stream_stage != 1 || reverse_role() != 1) return false;
    uint64_t start = delta_ns();""",
        """    if (!batch_active || batch_local_fn != fn || !owned || owned_side != WORKER ||
        stream_stage != 1 || reverse_role() != 1) return false;
    if (ordered_replay) {
        const OwnedTape *tape = &owned->side[WORKER];
        if (!tape->depth || tape->stack[tape->depth - 1] != ordered_replay_root) return false;
    }
    uint64_t start = delta_ns();""")
replace('    { O_RETURNS, T_C_return_roots, 40, "returns" },',
        '''    { O_RETURNS, T_C_return_roots, 40, "returns" },
    { O_TEXT, T_P_text, 1, "source text" },
    { O_TOKENS, T_P_tokens, 32, "tokens" },''')
replace("#define REVERSE_BYTES (2 * 1024 * 1024)", "#define REVERSE_BYTES (8 * 1024 * 1024)")
replace("REPLAY_EVENT_LIMIT = 1024, REPLAY_SITE_LIMIT = 2048,", "REPLAY_EVENT_LIMIT = 4096, REPLAY_SITE_LIMIT = 16384,")
replace("REPLAY_BYTE_LIMIT = 2 * 1024 * 1024", "REPLAY_BYTE_LIMIT = 16 * 1024 * 1024")
replace("uint64_t root_fingerprints[16]", "uint64_t root_fingerprints[128]") if "uint64_t root_fingerprints[16]" in text else None
replace("""    if (table == T_C_node_nonnegative) live_set_word(out, 0, -2);""",
        """    if (table == T_C_name_hashes) memset(out, 0, width);
    if (table == T_C_node_nonnegative) live_set_word(out, 0, -2);""")
replace("""    } else if (table == T_C_interval_work) {
        row_i64(row, 16, O_INTERVAL);""",
        """    } else if (table == T_C_link_scopes) {
        row_i32(row, 0, O_SCOPES);
    } else if (table == T_C_name_hashes) {
        int32_t hash = cell32(row, 0);
        if (hash < 0) state_put32(row, 0, -1 - live_node_id(O_TOKENS, -(int64_t)hash - 1));
    } else if (table == T_C_linked) {
        row_i32(row, 0, O_SYMBOLS);
    } else if (table == T_C_interval_work) {
        row_i64(row, 16, O_INTERVAL);""")
output.write_text(text)
