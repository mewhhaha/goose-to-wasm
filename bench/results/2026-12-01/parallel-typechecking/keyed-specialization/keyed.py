#!/usr/bin/env python3
"""Route one post-launch specialization receipt by its declaration and binding key."""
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


point = "G_L96308 g_t5 g_fn96308(int64_t g_base,g_t354 g_s8797,g_t1515 g_s8798,g_t5 g_s8799,g_t1518 g_s8800,g_t5 g_s8801) {"
replace(point, """static int64_t keyed_peer_enter(int64_t, GRef, GRef, int64_t, int64_t);
static void keyed_peer_finish(int64_t, GRef, GRef, int64_t, int64_t);
""" + point)
point = "g_fn145270(g_base+0,g_v499,g_v500,g_v501);"
replace(point, """int64_t g_keyed_ticket = keyed_peer_enter(g_base, g_v499, g_v500, g_s8799, g_v501);
if (g_keyed_ticket >= 0) {
    g_fn145270(g_base+0,g_v499,g_v500,g_v501);
    keyed_peer_finish(g_base, g_v499, g_v500, g_v501, g_keyed_ticket);
}""")

point = "enum { DEFAULT_INHERITED_COUNT = 3, DIRECT_INHERITED_MAX = 16 };"
replace(point, point + """
enum { KEYED_ROUTE = INHERITED_ROUTE + DIRECT_INHERITED_MAX };
static void keyed_peer_create(void);
static PeerSlot *keyed_peer_slot(void);
static int keyed_cut_active;
static int64_t keyed_codec_function = -1;
static int64_t keyed_shape_nodes, keyed_shape_symbols;""")
replace(
    """           direct_return_roots(function);
}

static int receipt_return_roots""",
    """           direct_return_roots(function) || function == keyed_codec_function;
}

static int receipt_return_roots""",
)
point = """    }
}

static PeerSlot *peer_slot(int64_t route) {
    if (inherited_route(route))"""
replace(point, """    }
    keyed_peer_create();
}

static PeerSlot *peer_slot(int64_t route) {
    if (route == KEYED_ROUTE) return keyed_peer_slot();
    if (inherited_route(route))""")
point = """int64_t gt_peer_limit(void) {
    return"""
replace(point, """int64_t gt_peer_limit(void) {
    if (keyed_shape_symbols) return keyed_shape_symbols;
    return""")
point = """int64_t gt_peer_node_limit(void) {
    return"""
replace(point, """int64_t gt_peer_node_limit(void) {
    if (keyed_shape_nodes) return keyed_shape_nodes;
    return""")
replace(
    """!inherited_route(route) && peer_exchange->tokens[route - 1] == 1134708""",
    """!inherited_route(route) && route != KEYED_ROUTE && peer_exchange->tokens[route - 1] == 1134708""",
)
point = """    if (inherited_route(route)) {
        struct timespec until;"""
replace(point, """    if (route == KEYED_ROUTE) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);
        const uint64_t start = delta_ns();
        if (status < 0 && errno == EAGAIN && build_peer_wait_us)
            status = peer_wait_for(slot, build_peer_wait_us);
        fprintf(stderr, "LIVE_KEYED_WAIT %d %" PRIu64 "\\n", status, delta_ns() - start);
    } else if (inherited_route(route)) {
        struct timespec until;""")
replace(
    """    const bool ready = g_fn143868(base, p, c, function);
    checking_return_roots = false;""",
    """    if (function == keyed_codec_function) {
        const g_t17 target = look_node((DeltaProgram *)g_address(p), function);
        keyed_shape_nodes = function + 1;
        keyed_shape_symbols = target.f11 + 1;
    }
    const bool ready = g_fn143868(base, p, c, function);
    keyed_shape_nodes = keyed_shape_symbols = 0;
    checking_return_roots = false;""",
)
replace(
    """    if (type < 0 || type >= types.len || type >= receipt_type_limit)
        return -1;
    int64_t result = cell64(owner_row(types, type, 173), 8);
    if (result < 0 || result >= types.len || result >= receipt_type_limit)
        return -1;""",
    """    const bool keyed = function == keyed_codec_function;
    if (type < 0 || type >= types.len || (!keyed && type >= receipt_type_limit))
        return -1;
    int64_t result = cell64(owner_row(types, type, 173), 8);
    if (result < 0 || result >= types.len || (!keyed && result >= receipt_type_limit))
        return -1;
    if (keyed) return result;""",
)
replace(
    """        if (formal_type < 0 || formal_type >= receipt_type_limit || symbol < 0) return 4;""",
    """        if (formal_type < 0 || formal_type >= view.types.len || symbol < 0 ||
            (function != keyed_codec_function && formal_type >= receipt_type_limit)) return 4;""",
)
replace(
    """    if (used < PEER_EMITTER_HEADER || packet[0] != emitter_format || packet[1] != function) {""",
    """    const bool keyed = route == KEYED_ROUTE && function == keyed_codec_function;
    const int64_t producer = keyed ? keyed_peer_slot()->producer : function;
    if (used < PEER_EMITTER_HEADER || packet[0] != emitter_format || packet[1] != producer) {""",
)
point = """    if (!receipt_shape(base, p, c, function)) {
        gt_peer_reject(route, 44, function, 0);"""
replace(point, """    if (keyed && !keyed_peer_validate(p, c, function)) {
        gt_peer_reject(route, 57, function, producer);
        return 0;
    }
""" + point)
replace(
    """    if (packet[2] != cell32(node, 20) || packet[3] != type ||
        (!infer_void && (result < 0 || packet[5] != result)) ||""",
    """    if (packet[2] != cell32(node, 20) ||
        (!keyed && (packet[3] != type || (!infer_void && (result < 0 || packet[5] != result)))) ||""",
)
replace(
    """        if (symbol < 0 || cell32(row, 48) != packet[PEER_EMITTER_HEADER + i]) {""",
    """        if (symbol < 0 || (!keyed && cell32(row, 48) != packet[PEER_EMITTER_HEADER + i])) {""",
)
point = "static g_t1 read_emitter(int64_t base, GRef p, GRef c, int64_t function, int64_t route) {"
replace(point, Path(__file__).with_name("keyed.c").read_text() + "\n" + point)
point = """    if (inherited_slot) prepare_inherited_receipt(p, c);
    create_build_packet();"""
replace(point, """    if (inherited_slot) prepare_inherited_receipt(p, c);
    keyed_cut_active = true;
    create_build_packet();""")
point = """            if (peer_exchange) peer_complete();
        }"""
replace(point, """            if (peer_exchange) peer_complete();
            keyed_peer_report();
        }""")
args.output.write_text(source)
