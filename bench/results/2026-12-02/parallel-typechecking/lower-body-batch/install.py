#!/usr/bin/env python3
"""Use one private checker and a separate guarded packet for each lower body."""
import argparse
from pathlib import Path
import re


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("transfer", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
transfer = args.transfer.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


def adapt(before, after):
    global transfer
    assert transfer.count(before) == 1, before
    transfer = transfer.replace(before, after)


adapt("""static const TransferPlan *transfer_plan;
static const TransferBlock *transfer_inputs, *transfer_outputs;
static const uint8_t *transfer_data;
static size_t transfer_file_size, transfer_payload_size;
static TransferReceipt *transfer_receipt;
static bool transfer_sent, transfer_demanded, transfer_install;""", """typedef struct {
    int64_t function;
    const TransferPlan *plan;
    const TransferBlock *inputs, *outputs;
    const uint8_t *data;
    size_t file_size, payload_size;
    TransferReceipt *receipt;
    bool sent, demanded, install;
} LowerTransfer;

static LowerTransfer lower_transfers[] = {
    {.function = ALL_BINDINGS}, {.function = ALL_BODIES}, {.function = FINISH}, {.function = CHECK},
};
static LowerTransfer *active_transfer;""")
for name in ("plan", "inputs", "outputs", "data", "file_size", "payload_size",
             "receipt", "sent", "demanded", "install"):
    transfer = re.sub(rf"\btransfer_{name}\b", f"active_transfer->{name}", transfer)
transfer = re.sub(r"\b244625\b", "active_transfer->function", transfer)
transfer = re.sub(r"\bengine_side\b", "(int)lower_child", transfer)
adapt("static void transfer_configure(void) {\n"
      '    const char *path = getenv("GOOSE_ENGINE_TRANSFER_PLAN");',
      "static void transfer_configure(const char *path) {")
adapt('getenv("GOOSE_ENGINE_TRANSFER_INSTALL")', 'getenv("GOOSE_LOWER_INSTALL")')
adapt("LIVE_ENGINE_LANE_TRANSFER", "LOWER_TRANSFER")
adapt("    uint64_t published;\n    uint8_t bytes[];",
      "    uint64_t published;\n    sem_t ready;\n    uint8_t bytes[];")
adapt("    SPARSE_REQUIRE(active_transfer->receipt != MAP_FAILED);",
      "    SPARSE_REQUIRE(active_transfer->receipt != MAP_FAILED);\n"
      "    SPARSE_REQUIRE(sem_init(&active_transfer->receipt->ready, 1, 0) == 0);")
adapt("    SPARSE_REQUIRE(munmap(active_transfer->receipt, active_transfer->payload_size) == 0 &&",
      "    SPARSE_REQUIRE(sem_destroy(&active_transfer->receipt->ready) == 0);\n"
      "    SPARSE_REQUIRE(munmap(active_transfer->receipt, active_transfer->payload_size) == 0 &&")
adapt("    const uint64_t available = __atomic_load_n(&active_transfer->receipt->published, __ATOMIC_ACQUIRE);", r"""
    uint64_t available = __atomic_load_n(&active_transfer->receipt->published, __ATOMIC_ACQUIRE);
    const char *wait_text = getenv("GOOSE_LOWER_WAIT_US");
    if (!available && active_transfer->install && wait_text) {
        char *end;
        const unsigned long wait_us = strtoul(wait_text, &end, 10);
        SPARSE_REQUIRE(end != wait_text && !*end && wait_us <= 50000);
        struct timespec until;
        SPARSE_REQUIRE(clock_gettime(CLOCK_MONOTONIC, &until) == 0);
        until.tv_nsec += (long)wait_us * 1000;
        if (until.tv_nsec >= 1000000000) { until.tv_nsec -= 1000000000; ++until.tv_sec; }
        int rc;
        do { rc = sem_clockwait(&active_transfer->receipt->ready, CLOCK_MONOTONIC, &until); }
        while (rc < 0 && errno == EINTR);
        available = __atomic_load_n(&active_transfer->receipt->published, __ATOMIC_ACQUIRE);
        transfer_log("wait", fn, delta_ns() - start);
    }""")
adapt("    transfer_log(\"ready\", fn, start - available);",
      "    transfer_log(\"ready\", fn, start > available ? start - available : 0);")

start = transfer.index("static void transfer_publish(GRef p, GRef c) {")
end = transfer.index("static void transfer_commit_scalar", start)
transfer = transfer[:start] + r"""
typedef struct { GRef p, c; int64_t first, end; bool packed; } TransferPack;

static void *transfer_pack(void *argument) {
    TransferPack *part = argument;
    int64_t table = -1;
    OwnerRows rows = {0};
    for (int64_t i = part->first; i < part->end; ++i) {
        const TransferBlock *block = &active_transfer->inputs[i];
        const size_t bytes = transfer_block_bytes(block);
        if (block->table != table) {
            table = block->table;
            rows = owner_table(part->p, part->c, (int)table);
        }
        if (rows.width != block->width || block->row > rows.len ||
            block->count > rows.len - block->row ||
            (block->grow_to >= 0 && rows.len != block->grow_to)) {
            transfer_log("post-length", i, 0);
            return NULL;
        }
        const uint8_t *live = owner_row(rows, block->row, rows.width);
        if (memcmp(live, transfer_bytes(block->after_offset, bytes), bytes)) {
            transfer_log("post-rows", i, 0);
            return NULL;
        }
        SPARSE_REQUIRE(block->source >= 0 && (size_t)block->source + bytes <=
                       active_transfer->payload_size - sizeof *active_transfer->receipt);
        memcpy(active_transfer->receipt->bytes + block->source, live, bytes);
    }
    part->packed = true;
    return NULL;
}

static void transfer_publish(GRef p, GRef c) {
    const uint64_t start = delta_ns();
    const TransferPlan *plan = active_transfer->plan;
    if (!transfer_lengths(p, c, plan->worker.finish) || !transfer_scalars(p, c, &plan->worker, true)) {
        transfer_log("post-boundary", active_transfer->function, 0);
        return;
    }
    TransferPack first = {.p = p, .c = c, .end = plan->input_count};
    if (getenv("GOOSE_LOWER_PARALLEL_PACK") && active_transfer->payload_size >= (2u << 20) &&
        ((const DeltaProgram *)g_address(p))->P_jobs > 1) {
        // Input blocks occupy disjoint receipt ranges. The checker has
        // stopped mutating its tables until both read-only packs finish.
        int64_t split = 0;
        const size_t middle = (active_transfer->payload_size - sizeof *active_transfer->receipt) / 2;
        while (split < plan->input_count && (size_t)active_transfer->inputs[split].source < middle) ++split;
        if (split > 0 && split < plan->input_count) {
            pthread_t helper;
            TransferPack tail = {.p = p, .c = c, .first = split, .end = plan->input_count};
            if (pthread_create(&helper, NULL, transfer_pack, &tail) == 0) {
                first.end = split;
                transfer_pack(&first);
                SPARSE_REQUIRE(pthread_join(helper, NULL) == 0);
                first.packed = first.packed && tail.packed;
            }
        }
    }
    if (first.end == plan->input_count) transfer_pack(&first);
    if (!first.packed) return;
    const uint64_t finished = delta_ns();
    __atomic_store_n(&active_transfer->receipt->published, finished, __ATOMIC_RELEASE);
    SPARSE_REQUIRE(sem_post(&active_transfer->receipt->ready) == 0);
    transfer_log("publish", active_transfer->function, finished - start);
}

""" + transfer[end:]

insert("    uint64_t start;\n} LowerCheck;", "    uint64_t start;\n    bool sending;\n} LowerCheck;")
insert("static void lower_finish(LowerCheck *check);", """static void lower_finish(LowerCheck *check);
static bool lower_transfer_enter(LowerCheck *check);""")
anchor = "    lower_begin(g_base, g_s9538, g_s9539, g_s9540);"
insert(anchor, anchor + "\nif (lower_stamp.start && lower_transfer_enter(&lower_stamp)) return;")
anchor = "static void lower_launch(const LowerCheck *cut) {"
insert(anchor, transfer + r"""
static LowerTransfer *lower_transfer_for(int64_t fn) {
    for (size_t i = 0; i < sizeof lower_transfers / sizeof lower_transfers[0]; ++i) {
        LowerTransfer *slot = &lower_transfers[i];
        if (slot->function == fn && slot->plan) return slot;
    }
    return NULL;
}

static void lower_configure_transfers(void) {
    const char *directory = getenv("GOOSE_LOWER_TRANSFER_DIR");
    if (!directory) return;
    for (size_t i = 0; i < sizeof lower_transfers / sizeof lower_transfers[0]; ++i) {
        active_transfer = &lower_transfers[i];
        char path[4096];
        int n = snprintf(path, sizeof path, "%s/transfer.%" PRId64, directory, active_transfer->function);
        SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof path);
        if (access(path, R_OK) == 0) transfer_configure(path);
    }
    active_transfer = NULL;
}

static bool lower_transfer_enter(LowerCheck *check) {
    if (owned || first_owned) return false;
    active_transfer = lower_transfer_for(check->function);
    if (!active_transfer) return false;
    if (lower_child) {
        check->sending = transfer_begin(check->program, check->checker, check->function);
        return false;
    }
    return transfer_try_install(check->program, check->checker, check->function);
}

static void lower_publish(const LowerCheck *check) {
    if (!check->sending) return;
    active_transfer = lower_transfer_for(check->function);
    SPARSE_REQUIRE(active_transfer);
    transfer_publish(check->program, check->checker);
}

static void lower_dump_order(const LowerCheck *check) {
    if (lower_child || check->function != 177) return;
    const char *path = getenv("GOOSE_LOWER_STATE");
    if (!path) return;
    FILE *stream = fopen(path, "wb");
    SPARSE_REQUIRE(stream);
    const int tables[] = {T_C_specializations, T_C_bindings, T_C_specialization_rows};
    for (size_t i = 0; i < sizeof tables / sizeof tables[0]; ++i) {
        const OwnerRows rows = owner_table(check->program, check->checker, tables[i]);
        const int64_t header[] = {tables[i], rows.len, rows.width};
        SPARSE_REQUIRE(fwrite(header, sizeof header, 1, stream) == 1);
        if (rows.len)
            SPARSE_REQUIRE(fwrite(rows.data, (size_t)rows.width, (size_t)rows.len, stream) == (size_t)rows.len);
    }
    SPARSE_REQUIRE(fclose(stream) == 0);
}

""" + anchor)
anchor = "    uint64_t began = delta_ns();\n    pid_t pid = fork();"
insert(anchor, "    lower_configure_transfers();\n" + anchor)
anchor = "    const OwnerRows frames = owner_table(p, c, T_C_need_frames);"
insert(anchor, "    lower_dump_order(sample);\n    lower_publish(sample);\n" + anchor)
anchor = "        (function != lower_cut && !lower_body(function))) return (LowerCheck){0};"
insert(anchor, """        (function != lower_cut && !lower_body(function) &&
         (function != 177 || !getenv("GOOSE_LOWER_STATE")))) return (LowerCheck){0};""")
anchor = "    if (lower_cut < 0 || (!lower_child && (first_delta_child || delta_child)) ||"
insert(anchor, """    if ((lower_cut < 0 && (function != 177 || !getenv("GOOSE_LOWER_STATE"))) ||
        (!lower_child && (first_delta_child || delta_child)) ||""")
anchor = "    fprintf(stderr, \"LOWER_REAP %d\\n\", result < 0 ? -1 : status);"
insert(anchor, anchor + """
    for (size_t i = 0; i < sizeof lower_transfers / sizeof lower_transfers[0]; ++i) {
        active_transfer = &lower_transfers[i];
        transfer_close();
    }
    active_transfer = NULL;
""")
args.output.write_text(source)
