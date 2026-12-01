#!/usr/bin/env python3
"""Replay the three producers of the copied root list from the launch state."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void prepare_root_watch(GRef c, int64_t value, int64_t head) {',
        r'''static void trace_root_producer(GRef c, int64_t value, int64_t head) {
    if (!prepare_donor || !prepare_root_watching ||
        (value != -4827 && value != -3322) || head < 0)
        return;
    DeltaProgram *program = (DeltaProgram *)g_address(checkpoint_program);
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    int64_t fn = checker->C_function_node;
    int64_t symbol = look_node(program, fn).f11;
    OwnerRows specs = owner_table(checkpoint_program, c, T_C_specializations);
    OwnerRows bindings = owner_table(checkpoint_program, c, T_C_bindings);
    const uint8_t *root = owner_row(prepare_roots(c), head, 16);
    for (int64_t i = specs.len - 1; i >= 0; --i) {
        const uint8_t *spec = owner_row(specs, i, 56);
        if (cell64(spec, 8) != symbol) continue;
        int64_t original = cell64(spec, 0), count = cell64(spec, 24), first = cell64(spec, 16);
        g_t17 node = look_node(program, original);
        fprintf(stderr, "LIVE_ROOT_PRODUCER %" PRId64 " %" PRId64 " %d %" PRId64 " %d %" PRId64 " %" PRId64,
                value, fn, cell32(root, 4), original, node.f3, count, owned->base[O_TYPES]);
        for (int64_t b = 0; b < count; ++b) {
            const uint8_t *item = owner_row(bindings, first + b, 25);
            fprintf(stderr, " %" PRId64 " %" PRId64 " %u", cell64(item, 0), cell64(item, 8), item[24]);
        }
        fputc('\n', stderr);
        return;
    }
}

static void prepare_root_watch(GRef c, int64_t value, int64_t head) {
    trace_root_producer(c, value, head);''')
replace('''    uint64_t started = delta_ns();
    check(base, p, c, producer);''',
        r'''    uint64_t started = delta_ns();
    const char *plan = getenv("GOOSE_NATIVE_EARLY_COPY_SPECIALIZATION");
    if (plan) {
        int64_t original, token, parameter, type;
        char extra;
        if (sscanf(plan, "%" SCNd64 ":%" SCNd64 ":%" SCNd64 ":%" SCNd64 "%c",
                   &original, &token, &parameter, &type, &extra) != 4 ||
            original < 0 || original >= owned->base[O_NODES] ||
            parameter < 0 || parameter >= owned->base[O_NODES] ||
            token < 0 || token >= owned->base[O_TOKENS] ||
            type < 0 || type >= owned->base[O_TYPES]) {
            fputs("LIVE_EARLY_COPY_PLAN_REJECT\n", stderr);
            return;
        }
        check(base, p, c, 362253);
        g_t153 list = {-1, -1, 0};
        g_t152 binding = {parameter, type, -1, 0};
        g_fn46958(base, c, g_ref(&list), binding);
        if (g_fn96308(base, p, c, original, g_ref(&list), token) < 0) {
            fputs("LIVE_EARLY_COPY_SPECIALIZATION_REJECT\n", stderr);
            return;
        }
    }
    check(base, p, c, producer);''')
args.output.write_text(source)
