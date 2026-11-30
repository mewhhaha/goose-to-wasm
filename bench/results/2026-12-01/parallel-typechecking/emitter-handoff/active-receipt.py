#!/usr/bin/env python3
"""Resume the early build check when its inherited specialization completes."""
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
    """static int build_peer_mode, build_peer_consumer;""",
    """static int build_peer_mode, build_peer_consumer;
enum { INHERITED_ROUTE = PEER_SLOTS + 1, INHERITED_TARGET = 1341655 };
static PeerSlot *inherited_slot;
static int64_t inherited_nodes, inherited_types, inherited_symbols;
static int checking_inherited_shape;
static void prepare_inherited_receipt(GRef p, GRef c);
static g_t1 read_inherited_receipt(int64_t base, GRef p, GRef c, int64_t function);""",
)
replace(
    """static PeerSlot *peer_slot(int64_t route) {
    if (!peer_exchange""",
    """static PeerSlot *peer_slot(int64_t route) {
    if (route == INHERITED_ROUTE && inherited_slot) return inherited_slot;
    if (!peer_exchange""",
)
replace(
    """    if (build_peer_mode) {
        if (delta_child && !build_peer_consumer) return 0;""",
    """    if (build_peer_mode) {
        if (delta_child && !build_peer_consumer) {
            if (inherited_slot && target == INHERITED_TARGET && !inherited_slot->producer_start) {
                inherited_slot->producer = target;
                inherited_slot->producer_start = delta_ns();
                return INHERITED_ROUTE + 5;
            }
            return 0;
        }""",
)
replace(
    """    if (delta_child || slot->published) abort();
    peer_copy(&slot->result, values, reason);""",
    """    if ((delta_child && route != INHERITED_ROUTE) || slot->published) abort();
    peer_copy(&slot->result, values, reason);""",
)
replace(
    """    if (peer_exchange->mode == PEER_READY) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);""",
    """    if (route == INHERITED_ROUTE) {
        struct timespec until;
        if (clock_gettime(CLOCK_MONOTONIC, &until) != 0) abort();
        until.tv_nsec += 40000000;
        if (until.tv_nsec >= 1000000000) { until.tv_nsec -= 1000000000; until.tv_sec++; }
        do { status = sem_clockwait(&slot->ready, CLOCK_MONOTONIC, &until); }
        while (status < 0 && errno == EINTR);
        fprintf(stderr, "LIVE_INHERITED_WAIT %d %" PRIu64 " %" PRIu64 "\\n",
                status, slot->requested, delta_ns());
    } else if (peer_exchange->mode == PEER_READY) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);""",
)
replace(
    """    build_in_complete = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;
    build_complete_start = delta_ns();""",
    """    build_in_complete = getenv("GOOSE_NATIVE_BUILD_DESCENDANT") != NULL;
    if (build_in_complete && getenv("GOOSE_NATIVE_INHERITED_RECEIPT")) {
        inherited_slot = mmap(NULL, sizeof *inherited_slot, PROT_READ | PROT_WRITE,
                              MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(inherited_slot != MAP_FAILED && sem_init(&inherited_slot->ready, 1, 0) == 0);
    }
    build_complete_start = delta_ns();""",
)
replace(
    """    if (!available || call != build_launch_call) return;

    // The intermediary""",
    """    if (!available || call != build_launch_call) return;
    if (inherited_slot) prepare_inherited_receipt(p, c);

    // The intermediary""",
)
replace(
    """int64_t gt_peer_limit(void) { return peer_exchange->symbol_limit; }
int64_t gt_peer_node_limit(void) { return peer_exchange->node_limit; }
int64_t gt_peer_type_limit(void) { return peer_exchange->type_limit; }""",
    """int64_t gt_peer_limit(void) {
    return checking_inherited_shape ? inherited_symbols : peer_exchange->symbol_limit;
}
int64_t gt_peer_node_limit(void) {
    return checking_inherited_shape ? inherited_nodes : peer_exchange->node_limit;
}
int64_t gt_peer_type_limit(void) {
    return checking_inherited_shape ? inherited_types : peer_exchange->type_limit;
}""",
)
# Limit the extended packet to the checked rows both processes inherited at the cut.
at = source.index("/* Extended summary for the emitter at the frozen Blot2 boundary. */")
end = source.index("static pid_t stage_build_body(", at)
codec = source[at:end]
for before, after in (
    ("peer_exchange->node_limit", "receipt_node_limit"),
    ("peer_exchange->type_limit", "receipt_type_limit"),
    ("peer_exchange->symbol_limit", "receipt_symbol_limit"),
):
    codec = codec.replace(before, after)
codec = codec.replace(
    "static int emitter_peer_enabled(int64_t function) {",
    """static int64_t receipt_node_limit, receipt_type_limit, receipt_symbol_limit;
static void set_receipt_limits(int64_t function) {
    const bool shared_cut = function == INHERITED_TARGET && inherited_nodes > 0;
    receipt_node_limit = shared_cut ? inherited_nodes : peer_exchange->node_limit;
    receipt_type_limit = shared_cut ? inherited_types : peer_exchange->type_limit;
    receipt_symbol_limit = shared_cut ? inherited_symbols : peer_exchange->symbol_limit;
}

static bool receipt_shape(int64_t base, GRef p, GRef c, int64_t function) {
    checking_inherited_shape = function == INHERITED_TARGET && inherited_nodes > 0;
    const bool ready = g_fn143868(base, p, c, function);
    if (!ready && checking_inherited_shape) {
        const g_t17 target = look_node((DeltaProgram *)g_address(p), function);
        const OwnerRows symbols = owner_table(p, c, T_P_symbols);
        const OwnerRows scopes = owner_table(p, c, T_C_scopes);
        const OwnerRows returns = owner_table(p, c, T_C_return_root_lists);
        int64_t owner = target.f11 >= 0 && target.f11 < symbols.len ?
                       cell64(owner_row(symbols, target.f11, 112), 56) : -2;
        int64_t captures = -1;
        if (target.f1 & INT64_C(140737488355328)) {
            const g_t18 *extra = (const g_t18 *)g_ptr(g_fn14424(base, p, function));
            captures = extra->f2;
        }
        int64_t exits = target.f12 >= 0 && target.f12 < scopes.len ?
                       cell64(owner_row(scopes, target.f12, 94), 48) : -1;
        int64_t result_roots = function < returns.len ?
                               cell64(owner_row(returns, function, 20), 0) : -1;
        fprintf(stderr, "LIVE_INHERITED_SHAPE %" PRId64 " %" PRId64 " %" PRId32
                " %" PRId32 " %" PRId64 " %" PRId64 " %" PRId32 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\\n",
                function, inherited_nodes, target.f2, target.f11, inherited_symbols,
                owner, target.f10, captures, target.f1 & INT64_C(4194304),
                g_fn94813(base, c, function), exits, result_roots);
    }
    checking_inherited_shape = false;
    return ready;
}

static int emitter_peer_enabled(int64_t function) {
    if (function == INHERITED_TARGET && inherited_slot) return 1;""",
)
codec = codec.replace("static int64_t emitter_result_type(OwnerRows types, int64_t type) {",
                      "static int64_t emitter_result_type(OwnerRows types, int64_t type, int64_t function) {")
codec = codec.replace("    return kind == 1 ||", "    return function == INHERITED_TARGET || kind == 1 ||")
codec = codec.replace("emitter_result_type(view.types, type)", "emitter_result_type(view.types, type, function)")
codec = codec.replace("    if (!g_fn143868(base, p, c, function)) return 2;",
                      "    set_receipt_limits(function);\n    if (!g_fn143868(base, p, c, function)) return 2;")
codec = codec.replace("    int64_t packet[PEER_MAX];\n    int64_t used = gt_peer_recv",
                      "    set_receipt_limits(function);\n    int64_t packet[PEER_MAX];\n    int64_t used = gt_peer_recv")
codec = codec.replace("if (!g_fn143868(base, p, c, function))",
                      "if (!receipt_shape(base, p, c, function))")
assert codec.count("set_receipt_limits(function);") == 2
source = source[:at] + codec + source[end:]
replace(
    """static pid_t stage_build_body(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
    """static bool inherited_active(GRef p, GRef c, int64_t function) {
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    OwnerRows active = owner_table(p, c, T_C_checking);
    int64_t depth = build_inherited_depth >= 0 ? build_inherited_depth : checker->C_checking_count;
    if (depth > checker->C_checking_count || depth > active.len) return false;
    for (int64_t at = 0; at < depth; ++at) {
        if (cell64(owner_row(active, at, active.width), 0) == function) return true;
    }
    return false;
}

static void prepare_inherited_receipt(GRef p, GRef c) {
    if (!inherited_active(p, c, INHERITED_TARGET)) return;
    inherited_nodes = owner_table(p, c, T_P_nodes).len;
    inherited_types = owner_table(p, c, T_P_types).len;
    inherited_symbols = owner_table(p, c, T_P_symbols).len;
}

static g_t1 read_inherited_receipt(int64_t base, GRef p, GRef c, int64_t function) {
    if (!inherited_slot || !build_peer_consumer || function != INHERITED_TARGET ||
        inherited_nodes <= function || !inherited_active(p, c, function) ||
        inherited_slot->requested) return 0;
    inherited_slot->worker = function;
    inherited_slot->requested = delta_ns();
    g_t1 good = read_emitter(base, p, c, function, INHERITED_ROUTE);
    fprintf(stderr, "LIVE_INHERITED_RECEIPT %d %" PRId64 " %" PRId64
            " %" PRId64 " %" PRId64 " %" PRId64 "\\n", good,
            inherited_slot->result.reason, inherited_slot->reject[0],
            inherited_slot->reject[1], inherited_slot->reject[2], inherited_slot->applied);
    return good;
}

static pid_t stage_build_body(int64_t base, GRef p, GRef c, LeaseCheck check) {""",
)
replace(
    """    if (getenv("GOOSE_BUILD_TRACE_CYCLES")) {""",
    """    if (inherited_slot || getenv("GOOSE_BUILD_TRACE_CYCLES")) {""",
)
replace(
    """static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);
G_L145270""",
    """static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);
static g_t1 read_inherited_receipt(int64_t base, GRef p, GRef c, int64_t function);
G_L145270""",
)
replace(
    """cycle_check(g_s9538, g_s9539, g_s9540, 1);""",
    """cycle_check(g_s9538, g_s9539, g_s9540, 1);
if (read_inherited_receipt(g_base, g_s9538, g_s9539, g_s9540)) goto g_return;""",
)
replace(
    """    if (backedge && build_inherited_depth >= 0) {""",
    """    if (backedge && build_inherited_depth >= 0 && getenv("GOOSE_BUILD_TRACE_CYCLES")) {""",
)
args.output.write_text(source)
