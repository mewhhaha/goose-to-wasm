#!/usr/bin/env python3
"""Trace prepare's copy-root consumer and decline an incomplete handoff."""
import sys
from pathlib import Path


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    return text.replace(old, new)


source, output = map(Path, sys.argv[1:3])
text = source.read_text()
text = replace(text, "static void verify_prepare_copy_root(void);",
               """static void verify_prepare_copy_root(void);
static bool prepare_copy_available(void);""")
text = replace(text, """    if (track_expansion_clones && !prepare_expansion_count(p, c))
        return false;
    state_before_nodes();""", """    if (track_expansion_clones && !prepare_expansion_count(p, c))
        return false;
    if (!prepare_copy_available())
        return false;
    state_before_nodes();""")
text = replace(text, """static int64_t prepare_copy_root_head(GRef c, int64_t source, int64_t head) {
    if (!prepare_copy_root || prepare_donor || owned_side != WORKER || stream_stage != 1 || source != -4827)
        return head;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (checker->C_function_node != 1319713) return head;""", """static bool prepare_copy_available(void) {
    if (!prepare_copy_root || stream_stage != 1 || stream_target != 1028544)
        return true;
    const OwnedMap *map = &native_maps[O_ROOTS];
    size_t count = sizeof copy_root_contents / sizeof *copy_root_contents;
    int64_t first = prepare_copy_root->first;
    if (prepare_copy_root->copies && first >= map->first &&
        first <= map->wlen && map->wlen - first >= (int64_t)count)
        return true;
    fprintf(stderr, "LIVE_PREP_COPY_REJECT %" PRId64 " %zu\\n",
            first, prepare_copy_root->copies);
    return false;
}

static void trace_prepare_copy(GRef c, int64_t source, int64_t head) {
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    DeltaProgram *program = (DeltaProgram *)g_address(checkpoint_program);
    const int64_t fn = checker->C_function_node;
    g_t17 node = look_node(program, fn);
    g_t17 prior = look_node(program, 1319713);
    int64_t id = -source - 10;
    OwnerRows symbols = owner_table(checkpoint_program, c, T_P_symbols);
    if (source != -4827 && (id < 0 || id >= symbols.len ||
        cell64(owner_row(symbols, id, symbols.width), 0) !=
        cell64(owner_row(symbols, 4817, symbols.width), 0))) return;
    fprintf(stderr, "LIVE_PREP_COPY_TRACE %" PRId64 " %" PRId64 " %" PRId64
                    " %d %d %d %d\\n",
            source, head, fn, node.f3, (int)node.f11, prior.f3, (int)prior.f11);
}

static int64_t prepare_copy_root_head(GRef c, int64_t source, int64_t head) {
    if (!prepare_copy_root || prepare_donor || owned_side != WORKER || stream_stage != 1)
        return head;
    if (getenv("GOOSE_PREPARE_COPY_TRACE") && source <= -10)
        trace_prepare_copy(c, source, head);
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (source != -4827 || checker->C_function_node != 1319713) return head;""")
if "--by-token" in sys.argv:
    text = replace(text, """    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    if (source != -4827 || checker->C_function_node != 1319713) return head;""",
                   """    if (source != -4827) return head;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    DeltaProgram *program = (DeltaProgram *)g_address(checkpoint_program);
    // This frozen Blot2 prototype identifies the consumer by its syntax token.
    // The specialization's allocated node changes when the launch cut moves.
    if (look_node(program, checker->C_function_node).f3 != 632530) return head;""")
output.write_text(text)
