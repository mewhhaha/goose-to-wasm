#!/usr/bin/env python3
"""Compare the ordered root receipt and early execution of its producer."""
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


needle = """G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {"""
replace(needle, """static bool prepare_root_before(GRef c, int64_t fn);
static void prepare_root_after(GRef c, uint64_t start);
""" + needle + """
if (prepare_root_before(g_s9539, g_s9540)) {
    uint64_t began = delta_ns();
    g_fn145270(g_base, g_s9538, g_s9539, 367838);
    prepare_root_after(g_s9539, began);
}""")
needle = "static bool prepare_root_watching;"
replace(needle, Path(__file__).with_name("root-order.c").read_text() + "\n" + needle)
needle = """static void prepare_root_watch(GRef c, int64_t value, int64_t head) {
    if (!prepare_root_watching) return;"""
replace(needle, """static void prepare_root_watch(GRef c, int64_t value, int64_t head) {
    prepare_root_publish(c, value, head);
    if (!prepare_root_watching) return;""")
needle = """    prepare_root_watching = getenv("GOOSE_NATIVE_PREPARE_ROOT_TRACE") != NULL;"""
replace(needle, needle + """
    const char *root_mode = getenv("GOOSE_NATIVE_PREPARE_ROOT_MODE");
    if (root_mode) {
        if (!strcmp(root_mode, "receipt")) {
            prepare_root_mode = PREPARE_ROOT_RECEIPT;
            prepare_receipt = stream_mapping(sizeof *prepare_receipt);
            prepare_receipt->worker_row = -1;
            SPARSE_REQUIRE(sem_init(&prepare_receipt->ready, 1, 0) == 0);
        } else if (!strcmp(root_mode, "early")) prepare_root_mode = PREPARE_ROOT_EARLY;
        else abort();
    }""")
needle = """    SPARSE_REQUIRE(stream_target >= 0 && stream_target < look_len(program->f4) &&"""
replace(needle, """    if (prepare_root_mode)
        SPARSE_REQUIRE(independent_complete && !prelude_only && stream_target == 1028544);
""" + needle)
needle = """static void state_complete_maps(void) {
    locate_inserted_roots();"""
replace(needle, """static void alias_prepare_receipt(void);

static void state_complete_maps(void) {
    locate_inserted_roots();
    alias_prepare_receipt();""")
needle = "static bool prepare_root_watching;"
replace(needle, """static void alias_prepare_receipt(void) {
    if (!prepare_receipt || stream_stage != 1) return;
    OwnedMap *map = &native_maps[O_ROOTS];
    int64_t w = prepare_receipt->worker_row, p = prepare_receipt->ordered_row;
    SPARSE_REQUIRE(prepare_receipt->sent && w >= map->first && w < map->wlen &&
                   p >= map->first && p < map->plen);
    OwnerRows ordered = state.before[T_C_roots];
    const uint8_t *saved = owner_row(ordered, p, 16);
    const uint8_t *raw = state_worker_row(T_C_roots, w, NULL);
    SPARSE_REQUIRE(raw && !memcmp(raw, saved, 12) && cell32(saved, 4) == 3116 &&
                   prepare_tail_matches(ordered, cell32(saved, 12), prepare_receipt->tail));
    bool *used = live_prior_usage(map);
    int64_t next = cell32(raw, 12), tail = cell32(saved, 12);
    SPARSE_REQUIRE(known_id_equal(O_ROOTS, next, tail));
    if (map->alias[w - map->first] != p)
        SPARSE_REQUIRE(live_alias(map, used, w, p));
    free(used);
    fprintf(stderr, "LIVE_PREP_RECEIPT_ALIAS %" PRId64 " %" PRId64 "\\n", w, p);
}

""" + needle)
# The generated checker function is emitted before delta_ns's definition.
needle = "static bool prepare_root_before(GRef c, int64_t fn);"
replace(needle, "static uint64_t delta_ns(void);\n" + needle)
args.output.write_text(source)
