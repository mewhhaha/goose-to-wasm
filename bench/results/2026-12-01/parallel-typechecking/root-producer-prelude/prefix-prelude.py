#!/usr/bin/env python3
"""Check the real prefix-producing bodies before either dependent worker needs them."""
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


replace('''    uint64_t copy_offered;
    int32_t copy[COPY_LENGTH][2];
} EarlyRootInput;''',
        '''    uint64_t copy_offered, prefix_offered;
    int32_t copy[COPY_LENGTH][2], prefix[PREFIX_LENGTH];
} EarlyRootInput;''')
replace('static bool used_early_root, offer_early_copy, used_early_copy;',
        '''static bool used_early_root, offer_early_copy, used_early_copy, used_early_prefix;
static const char *early_prefix_plan;''')
replace('''    } else {
        record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                                  &prepare_inputs->prefix_published);
    }
    const int32_t *prefix = predict_prepare_prefix ? predicted_prepare_roots : prepare_inputs->prefix;''',
        r'''    } else {
        uint64_t offered = early_prefix_plan ?
            __atomic_load_n(&early_root_input->prefix_offered, __ATOMIC_ACQUIRE) : 0;
        if (offered) {
            uint64_t now = delta_ns();
            SPARSE_REQUIRE(now >= offered);
            fprintf(stderr, "LIVE_EARLY_PREFIX_USE %" PRIu64 " %" PRIu64 "\n", offered, now);
            fprintf(stderr, "LIVE_PREP_INPUT_WAIT prefix %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                    now, offered, now);
            used_early_prefix = true;
        } else {
            record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                                      &prepare_inputs->prefix_published);
        }
    }
    const int32_t *prefix = prepare_inputs->prefix;
    if (predict_prepare_prefix) prefix = predicted_prepare_roots;
    if (used_early_prefix) prefix = early_root_input->prefix;''')
replace('''    offer_early_copy = getenv("GOOSE_NATIVE_EARLY_COPY_INPUT") != NULL;''',
        '''    offer_early_copy = getenv("GOOSE_NATIVE_EARLY_COPY_INPUT") != NULL;
    early_prefix_plan = getenv("GOOSE_NATIVE_EARLY_PREFIX_PLAN");
    SPARSE_REQUIRE(!early_prefix_plan || (offer_early_copy && !predict_prepare_prefix));''')
replace('''    if (three_checkpoints && prepare_donor)
        SPARSE_REQUIRE(prepare_inputs->prefix_published);''',
        r'''    if (used_early_prefix) {
        uint64_t start = delta_ns();
        wait_prepare_input(&prepare_inputs->prefix_ready);
        if (memcmp(early_root_input->prefix, prepare_inputs->prefix, sizeof prepare_inputs->prefix)) {
            fputs("LIVE_EARLY_PREFIX_REJECT\n", stderr);
            _exit(86);
        }
        fprintf(stderr, "LIVE_EARLY_PREFIX_CERTIFIED %" PRIu64 "\n", delta_ns() - start);
    }
    if (three_checkpoints && prepare_donor)
        SPARSE_REQUIRE(prepare_inputs->prefix_published);''')
replace('static void probe_early_copy(int64_t base, GRef p, GRef c, LeaseCheck check) {',
        '''static bool probe_root_specialization(int64_t base, GRef p, GRef c,
                                      int64_t original, int64_t token, int64_t parameter, int64_t type) {
    if (original < 0 || original >= owned->base[O_NODES] ||
        parameter < 0 || parameter >= owned->base[O_NODES] ||
        token < 0 || token >= owned->base[O_TOKENS] ||
        type < 0 || type >= owned->base[O_TYPES])
        return false;
    g_t153 list = {-1, -1, 0};
    g_t152 binding = {parameter, type, -1, 0};
    g_fn46958(base, c, g_ref(&list), binding);
    return g_fn96308(base, p, c, original, g_ref(&list), token) >= 0;
}

static void probe_early_copy(int64_t base, GRef p, GRef c, LeaseCheck check) {''')
replace('''                   &original, &token, &parameter, &type, &extra) != 4 ||
            original < 0 || original >= owned->base[O_NODES] ||
            parameter < 0 || parameter >= owned->base[O_NODES] ||
            token < 0 || token >= owned->base[O_TOKENS] ||
            type < 0 || type >= owned->base[O_TYPES])''',
        '''                   &original, &token, &parameter, &type, &extra) != 4)''')
replace('''        g_t153 list = {-1, -1, 0};
        g_t152 binding = {parameter, type, -1, 0};
        g_fn46958(base, c, g_ref(&list), binding);
        if (g_fn96308(base, p, c, original, g_ref(&list), token) < 0) {''',
        '''        if (!probe_root_specialization(base, p, c, original, token, parameter, type)) {''')
replace('static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {',
        r'''static void probe_early_prefix(int64_t base, GRef p, GRef c) {
    const int64_t key = -3322;
    const int64_t old_head = prepare_root_head(c, key);
    const int64_t errors = owner_table(p, c, T_P_diagnostics).len;
    const int64_t warnings = owner_table(p, c, T_P_warnings).len;
    uint64_t started = delta_ns();
    FILE *plan = fopen(early_prefix_plan, "r");
    if (!plan) return;
    bool ok = true;
    for (size_t i = 0; i < PREFIX_LENGTH; ++i) {
        int64_t original, token, parameter, type;
        if (fscanf(plan, "%" SCNd64 " %" SCNd64 " %" SCNd64 " %" SCNd64,
                   &original, &token, &parameter, &type) != 4 ||
            !probe_root_specialization(base, p, c, original, token, parameter, type)) {
            ok = false;
            break;
        }
    }
    char extra;
    ok = ok && fscanf(plan, " %c", &extra) == EOF;
    fclose(plan);
    uint64_t done = delta_ns();
    if (!ok || owner_table(p, c, T_P_diagnostics).len != errors ||
        owner_table(p, c, T_P_warnings).len != warnings) {
        fputs("LIVE_EARLY_PREFIX_PROBE_DIAGNOSTICS\n", stderr);
        return;
    }

    OwnerRows roots = prepare_roots(c);
    int64_t at = prepare_root_head(c, key);
    int32_t candidate[PREFIX_LENGTH];
    for (size_t i = PREFIX_LENGTH; i > 0; --i) {
        if (at < 0 || at >= roots.len || at == old_head) {
            fputs("LIVE_EARLY_PREFIX_PROBE_SHORT\n", stderr);
            return;
        }
        const uint8_t *row = owner_row(roots, at, 16);
        int32_t root = cell32(row, 4);
        if (cell32(row, 0) != key || cell32(row, 8) != 1 ||
            root < 0 || root >= owned->base[O_SYMBOLS]) {
            fputs("LIVE_EARLY_PREFIX_PROBE_UNSTABLE\n", stderr);
            return;
        }
        candidate[i - 1] = root;
        at = cell32(row, 12);
    }
    if (at != old_head) {
        fputs("LIVE_EARLY_PREFIX_PROBE_LONG\n", stderr);
        return;
    }
    if (getenv("GOOSE_NATIVE_EARLY_PREFIX_MISS")) {
        int32_t last = candidate[PREFIX_LENGTH - 1];
        candidate[PREFIX_LENGTH - 1] = candidate[PREFIX_LENGTH - 2];
        candidate[PREFIX_LENGTH - 2] = last;
    }
    memcpy(early_root_input->prefix, candidate, sizeof candidate);
    uint64_t offered = delta_ns();
    __atomic_store_n(&early_root_input->prefix_offered, offered, __ATOMIC_RELEASE);
    fprintf(stderr, "LIVE_EARLY_PREFIX_OFFER %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            started, done, offered);
}

static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {''')
replace('''    if (offer_early_copy) probe_early_copy(base, p, c, check);
    _exit(0);''',
        '''    if (offer_early_copy) probe_early_copy(base, p, c, check);
    if (early_prefix_plan) probe_early_prefix(base, p, c);
    _exit(0);''')
args.output.write_text(source)
