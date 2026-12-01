#!/usr/bin/env python3
"""Start from an early checked root list and certify it before publishing."""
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


replace('static bool root_transferred;',
        '''static bool root_transferred;
typedef struct {
    sem_t ready[2];
    int source;
    RootInput early;
} EarlyRootInput;

static EarlyRootInput *early_root_input;
static bool used_early_root;
static unsigned deferred_root_scopes;

static void offer_root_input(int source) {
    if (!early_root_input) return;
    int empty = 0;
    if (!__atomic_compare_exchange_n(&early_root_input->source, &empty, source, false,
                                    __ATOMIC_RELEASE, __ATOMIC_RELAXED))
        return;
    for (size_t i = 0; i < 2; ++i)
        SPARSE_REQUIRE(sem_post(&early_root_input->ready[i]) == 0);
}''')
replace('    if (prepare_inputs) SPARSE_REQUIRE(sem_post(&prepare_inputs->init_ready) == 0);',
        '''    offer_root_input(2);
    if (prepare_inputs) SPARSE_REQUIRE(sem_post(&prepare_inputs->init_ready) == 0);''')
replace('''static void receive_root_input(void) {
    uint64_t start = delta_ns();''',
        '''static void wait_ordered_root_input(void) {''')
replace('''    SPARSE_REQUIRE(close(root_signal[0]) == 0);

    const int64_t slot''',
        r'''    SPARSE_REQUIRE(close(root_signal[0]) == 0);
}

static void receive_root_input(void) {
    uint64_t start = delta_ns();
    if (early_root_input) {
        size_t recipient = root_input == prepare_init_input;
        wait_prepare_input(&early_root_input->ready[recipient]);
        used_early_root = __atomic_load_n(&early_root_input->source, __ATOMIC_ACQUIRE) == 1;
    }
    const RootInput *supplied = used_early_root ? &early_root_input->early : root_input;
    if (used_early_root) {
        fprintf(stderr, "LIVE_EARLY_ROOT_USE %" PRId64 " %" PRIu64 " %zu\n",
                stream_target, delta_ns(), supplied->count);
    } else {
        wait_ordered_root_input();
        supplied = root_input;
    }

    const int64_t slot''')
replace('''    size_t count = root_input->count;
    SPARSE_REQUIRE(count > 0 && count <= sizeof root_input->rows / sizeof *root_input->rows);''',
        '''    size_t count = supplied->count;
    SPARSE_REQUIRE(count > 0 && count <= sizeof supplied->rows / sizeof *supplied->rows);''')
replace('''        int32_t row[] = {(int32_t)value, root_input->rows[i - 1].root, root_input->rows[i - 1].kind, head};''',
        '''        int32_t row[] = {(int32_t)value, supplied->rows[i - 1].root, supplied->rows[i - 1].kind, head};''')
replace('static void replay_root_scope(int64_t tag, int64_t fn) {',
        r'''static void certify_early_root_input(void) {
    wait_ordered_root_input();
    const RootInput *supplied = &early_root_input->early;
    if (root_input->count != supplied->count ||
        memcmp(root_input->rows, supplied->rows, supplied->count * sizeof *supplied->rows)) {
        fprintf(stderr, "LIVE_EARLY_ROOT_REJECT %" PRId64 "\n", stream_target);
        _exit(86);
    }
    for (size_t i = 0; i < root_scope_count; ++i)
        if (deferred_root_scopes & (1u << i))
            SPARSE_REQUIRE(__atomic_load_n(&root_scopes[i].verified, __ATOMIC_ACQUIRE));
    fprintf(stderr, "LIVE_EARLY_ROOT_CERTIFIED %" PRId64 " %zu %u\n",
            stream_target, supplied->count, deferred_root_scopes);
}

static void replay_root_scope(int64_t tag, int64_t fn) {''')
replace('''        } else if (tag == 1) {
            SPARSE_REQUIRE(__atomic_load_n(&scope->verified, __ATOMIC_ACQUIRE));''',
        '''        } else if (tag == 1) {
            if (!__atomic_load_n(&scope->verified, __ATOMIC_ACQUIRE)) {
                SPARSE_REQUIRE(used_early_root);
                deferred_root_scopes |= 1u << i;
            }''')
replace('    look_check(base, p, c, stream_target, check, look_state.result);',
        '''    look_check(base, p, c, stream_target, check, look_state.result);
    if (used_early_root) certify_early_root_input();''')
replace('''    if (three_checkpoints) {
        SPARSE_REQUIRE(prepare_inputs && deferred_prepare_prefix''',
        '''    if (getenv("GOOSE_NATIVE_EARLY_ROOT_INPUT")) {
        SPARSE_REQUIRE(three_checkpoints && root_input && root_scope_count);
        early_root_input = stream_mapping(sizeof *early_root_input);
        for (size_t i = 0; i < 2; ++i)
            SPARSE_REQUIRE(sem_init(&early_root_input->ready[i], 1, 0) == 0);
    }
    if (three_checkpoints) {
        SPARSE_REQUIRE(prepare_inputs && deferred_prepare_prefix''')
replace('''    if (!three_checkpoints || !getenv("GOOSE_NATIVE_EARLY_ROOT_PROBE")) return;''',
        '''    bool trace = getenv("GOOSE_NATIVE_EARLY_ROOT_PROBE") != NULL;
    if (!three_checkpoints || (!trace && !early_root_input)) return;''')
replace('''    fprintf(stderr, "LIVE_EARLY_ROOT_PROBE %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 "\\n",
            launch, started, finished, owner_table(p, c, T_P_diagnostics).len - errors,
            owner_table(p, c, T_P_warnings).len - warnings);
    for (size_t i = 0; at >= 0; ++i) {
        SPARSE_REQUIRE(i < 32);''',
        r'''    const int64_t new_errors = owner_table(p, c, T_P_diagnostics).len - errors;
    const int64_t new_warnings = owner_table(p, c, T_P_warnings).len - warnings;
    if (trace)
        fprintf(stderr, "LIVE_EARLY_ROOT_PROBE %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRId64 " %" PRId64 "\n",
                launch, started, finished, new_errors, new_warnings);
    RootInput candidate = {0};
    for (; at >= 0; ++candidate.count) {
        size_t i = candidate.count;
        SPARSE_REQUIRE(i < sizeof candidate.rows / sizeof *candidate.rows);''')
replace('''        fprintf(stderr, "LIVE_EARLY_ROOT_ROW %d %d\\n", cell32(row, 4), cell32(row, 8));
        at = cell32(row, 12);
    }
    _exit(0);''',
        r'''        candidate.rows[i].root = cell32(row, 4);
        candidate.rows[i].kind = cell32(row, 8);
        if (trace)
            fprintf(stderr, "LIVE_EARLY_ROOT_ROW %d %d\n", candidate.rows[i].root, candidate.rows[i].kind);
        at = cell32(row, 12);
    }
    if (early_root_input && candidate.count && !new_errors && !new_warnings) {
        if (getenv("GOOSE_NATIVE_EARLY_ROOT_MISS")) candidate.rows[0].kind ^= 1;
        early_root_input->early = candidate;
        offer_root_input(1);
        fprintf(stderr, "LIVE_EARLY_ROOT_OFFER %" PRIu64 " %" PRIu64 " %" PRIu64 " %zu\n",
                launch, started, finished, candidate.count);
    }
    _exit(0);''')
args.output.write_text(source)
