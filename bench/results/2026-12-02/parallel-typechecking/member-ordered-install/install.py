#!/usr/bin/env python3
"""Install the guarded live member packet at its ordered checker call."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("transfer", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
transfer = args.transfer.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


def adapt(old, new):
    global transfer
    assert transfer.count(old) == 1, old
    transfer = transfer.replace(old, new)


adapt("static void transfer_configure(void) {", """static unsigned transfer_wait_ms;
static bool transfer_fused;

static void transfer_configure(void) {""")
adapt('getenv("GOOSE_ENGINE_TRANSFER_PLAN")', 'combined_first_getenv("GOOSE_MEMBER_TRANSFER_PLAN")')
adapt('    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;', r'''    transfer_install = combined_first_getenv("GOOSE_MEMBER_TRANSFER_INSTALL") != NULL;
    transfer_fused = combined_first_getenv("GOOSE_MEMBER_TRANSFER_FUSED") != NULL;
    const char *wait = combined_first_getenv("GOOSE_MEMBER_TRANSFER_WAIT");
    if (wait) {
        char *end;
        unsigned long parsed = strtoul(wait, &end, 10);
        SPARSE_REQUIRE(end != wait && !*end && parsed <= 150);
        transfer_wait_ms = (unsigned)parsed;
    }
    SPARSE_REQUIRE(sem_init(&transfer_receipt->ready, 1, 0) == 0);''')
adapt("    uint64_t published;\n    uint8_t bytes[];", "    uint64_t published;\n    sem_t ready;\n    uint8_t bytes[];")
adapt("    SPARSE_REQUIRE(munmap(transfer_receipt, transfer_payload_size) == 0 &&",
      "    SPARSE_REQUIRE(sem_destroy(&transfer_receipt->ready) == 0);\n"
      "    SPARSE_REQUIRE(munmap(transfer_receipt, transfer_payload_size) == 0 &&")
adapt('    fprintf(stderr, "LIVE_ENGINE_LANE_TRANSFER %s %d %" PRId64 " %" PRIu64 "\\n",\n'
      '            state, engine_side, item, elapsed);',
      '    member_gate_line(state, 294074, elapsed, first_member_child, item, 0);')
adapt("    __atomic_store_n(&transfer_receipt->published, finished, __ATOMIC_RELEASE);",
      "    __atomic_store_n(&transfer_receipt->published, finished, __ATOMIC_RELEASE);\n"
      "    SPARSE_REQUIRE(sem_post(&transfer_receipt->ready) == 0);")
adapt("    if (!transfer_validate(p, c, transfer_inputs, transfer_plan->input_count, true)) return;",
      "    if (!transfer_fused && !transfer_validate(p, c, transfer_inputs, transfer_plan->input_count, true)) return;")
adapt("        memcpy(transfer_receipt->bytes + block->source, owner_row(rows, block->row, rows.width), bytes);", r'''        if (transfer_fused && (rows.width != block->width || block->row > rows.len ||
            block->count > rows.len - block->row || (block->grow_to >= 0 && rows.len != block->grow_to))) {
            transfer_log("post-length", i, 0);
            return;
        }
        const uint8_t *live = owner_row(rows, block->row, rows.width);
        if (transfer_fused && memcmp(live, transfer_bytes(block->after_offset, bytes), bytes)) {
            transfer_log("post-rows", i, 0);
            return;
        }
        memcpy(transfer_receipt->bytes + block->source, live, bytes);''')
adapt("    const uint64_t available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);", r'''    uint64_t available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);
    if (!available && transfer_wait_ms) {
        struct timespec until;
        SPARSE_REQUIRE(clock_gettime(CLOCK_MONOTONIC, &until) == 0);
        until.tv_nsec += (long)transfer_wait_ms * 1000000;
        if (until.tv_nsec >= 1000000000) { until.tv_nsec -= 1000000000; ++until.tv_sec; }
        int ready;
        do { ready = sem_clockwait(&transfer_receipt->ready, CLOCK_MONOTONIC, &until); }
        while (ready < 0 && errno == EINTR);
        if (ready == 0)
            available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);
    }''')
adapt('        transfer_log("late", fn, 0);', '        transfer_log("install-late", fn, delta_ns() - start);')
adapt('    if (!transfer_scalars(p, c, &transfer_plan->ordered, false)) {\n'
      '        transfer_log("pre-scalar", fn, 0);\n'
      '        return false;\n'
      '    }\n'
      '    if (!transfer_validate(p, c, transfer_outputs, transfer_plan->output_count, false)) return false;',
      '    if (!transfer_fused && !transfer_ordered_preimages(p, c, fn)) return false;')
adapt('static bool transfer_try_install(GRef p, GRef c, int64_t fn) {', r'''static bool transfer_ordered_preimages(GRef p, GRef c, int64_t fn) {
    if (!transfer_scalars(p, c, &transfer_plan->ordered, false)) {
        transfer_log("pre-scalar", fn, 0);
        return false;
    }
    return transfer_validate(p, c, transfer_outputs, transfer_plan->output_count, false);
}

static bool transfer_try_install(GRef p, GRef c, int64_t fn) {''')
adapt("    uint64_t available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);",
      "    if (transfer_fused && transfer_install && !transfer_ordered_preimages(p, c, fn)) return false;\n"
      "    uint64_t available = __atomic_load_n(&transfer_receipt->published, __ATOMIC_ACQUIRE);")
adapt('    transfer_log("ready", fn, start - available);',
      '    transfer_log("install-ready", fn, available > start ? available - start : 0);\n'
      '    const uint64_t commit_start = delta_ns();')
adapt('    transfer_log("installed", fn, delta_ns() - start);',
      '    transfer_log("install-apply", fn, delta_ns() - commit_start);\n'
      '    transfer_log("installed", fn, delta_ns() - start);')
adapt('    transfer_log("publish", 244625, finished-start);',
      '    transfer_log("install-publish", 244625, finished - start);')
transfer = transfer.replace("engine_side", "first_member_child").replace("244625", "294074")

declaration = "static void member_gate_finish(MemberGateFrame *);"
substitute(declaration, declaration + r"""
typedef struct {
    GRef p, c;
    bool sending;
} MemberInstallFrame;
static bool member_install_enter(MemberInstallFrame *, GRef, GRef, int64_t);
static void member_install_exit(MemberInstallFrame *);
""")
entry = "if (member_gate_begin(&gate_frame, g_base, g_s9538, g_s9539, g_s9540)) return;"
substitute(entry, entry + r"""
MemberInstallFrame install_frame __attribute__((cleanup(member_install_exit))) = {0};
if (member_install_enter(&install_frame, g_s9538, g_s9539, g_s9540)) return;
""")
config = "static bool member_broker_start(int64_t base, GRef p, GRef c) {"
substitute(config, transfer + r"""
static bool member_install_enter(MemberInstallFrame *frame, GRef p, GRef c, int64_t fn) {
    if (fn != 294074 || !transfer_plan || !member_broker ||
        first_member_child == (getpid() == member_broker->coordinator)) return false;
    if (!first_member_child) return transfer_try_install(p, c, fn);
    if (transfer_begin(p, c, fn)) *frame = (MemberInstallFrame){p, c, true};
    return false;
}

static void member_install_exit(MemberInstallFrame *frame) {
    if (frame->sending) transfer_publish(frame->p, frame->c);
}

""" + config)
substitute("    member_gate_line(\"start\", -1, 0, map->transport.node_limit,",
           "    transfer_configure();\n    member_gate_line(\"start\", -1, 0, map->transport.node_limit,")
substitute("    first_member_pid = 0;\n    member_broker_close();",
           "    first_member_pid = 0;\n    transfer_close();\n    member_broker_close();")
args.output.write_text(source)
