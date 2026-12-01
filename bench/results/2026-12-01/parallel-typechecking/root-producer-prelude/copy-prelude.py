#!/usr/bin/env python3
"""Check the copy's producer in the existing early root worker."""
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
enum { PREFIX_LENGTH = 38, COPY_LENGTH = 3 };''')
replace('''    RootInput early;
} EarlyRootInput;''',
        '''    RootInput early;
    uint64_t copy_offered;
    int32_t copy[COPY_LENGTH][2];
} EarlyRootInput;''')
replace('''static bool used_early_root;
static unsigned deferred_root_scopes;''',
        '''static bool used_early_root, offer_early_copy, used_early_copy;
static unsigned deferred_root_scopes;''')
replace('''}
enum { PREFIX_LENGTH = 38, COPY_LENGTH = 3 };
typedef struct {
    sem_t init_ready''',
        '''}
typedef struct {
    sem_t init_ready''')
replace('''        if (prepare_inputs) {
            record_prepare_input_wait("copy", &prepare_inputs->copy_ready,
                                      &prepare_inputs->copy_published);
            contents = prepare_inputs->copy;
        }''',
        r'''        if (prepare_inputs) {
            uint64_t offered = offer_early_copy ?
                __atomic_load_n(&early_root_input->copy_offered, __ATOMIC_ACQUIRE) : 0;
            if (offered) {
                uint64_t now = delta_ns();
                SPARSE_REQUIRE(now >= offered);
                fprintf(stderr, "LIVE_EARLY_COPY_USE %" PRIu64 " %" PRIu64 "\n", offered, now);
                fprintf(stderr, "LIVE_PREP_INPUT_WAIT copy %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                        now, offered, now);
                used_early_copy = true;
                contents = early_root_input->copy;
            } else {
                record_prepare_input_wait("copy", &prepare_inputs->copy_ready,
                                          &prepare_inputs->copy_published);
                contents = prepare_inputs->copy;
            }
        }''')
replace('''    if (used_early_root) certify_early_root_input();
    if (three_checkpoints && prepare_donor)''',
        r'''    if (used_early_root) certify_early_root_input();
    if (used_early_copy) {
        uint64_t start = delta_ns();
        wait_prepare_input(&prepare_inputs->copy_ready);
        if (memcmp(early_root_input->copy, prepare_inputs->copy, sizeof prepare_inputs->copy)) {
            fputs("LIVE_EARLY_COPY_REJECT\n", stderr);
            _exit(86);
        }
        fprintf(stderr, "LIVE_EARLY_COPY_CERTIFIED %" PRIu64 "\n", delta_ns() - start);
    }
    if (three_checkpoints && prepare_donor)''')
replace('''    if (getenv("GOOSE_NATIVE_EARLY_ROOT_INPUT")) {
        SPARSE_REQUIRE(three_checkpoints && root_input && root_scope_count);''',
        '''    offer_early_copy = getenv("GOOSE_NATIVE_EARLY_COPY_INPUT") != NULL;
    if (getenv("GOOSE_NATIVE_EARLY_ROOT_INPUT")) {
        SPARSE_REQUIRE(three_checkpoints && root_input && root_scope_count);''')
replace('''            SPARSE_REQUIRE(sem_init(&early_root_input->ready[i], 1, 0) == 0);
    }
    if (three_checkpoints)''',
        '''            SPARSE_REQUIRE(sem_init(&early_root_input->ready[i], 1, 0) == 0);
    }
    SPARSE_REQUIRE(!offer_early_copy || (early_root_input && prepare_copy_root));
    if (three_checkpoints)''')
replace('static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {',
        r'''static void probe_early_copy(int64_t base, GRef p, GRef c, LeaseCheck check) {
    const int64_t key = -4827;
    const int64_t producer = 367838;
    int64_t errors = owner_table(p, c, T_P_diagnostics).len;
    int64_t warnings = owner_table(p, c, T_P_warnings).len;
    uint64_t started = delta_ns();
    check(base, p, c, producer);
    uint64_t done = delta_ns();
    if (owner_table(p, c, T_P_diagnostics).len != errors ||
        owner_table(p, c, T_P_warnings).len != warnings) {
        fputs("LIVE_EARLY_COPY_PROBE_DIAGNOSTICS\n", stderr);
        return;
    }
    OwnerRows roots = prepare_roots(c);
    int64_t at = prepare_root_head(c, key);
    int32_t candidate[COPY_LENGTH][2];
    for (size_t i = COPY_LENGTH; i > 0; --i) {
        if (at < 0 || at >= roots.len) {
            fputs("LIVE_EARLY_COPY_PROBE_SHORT\n", stderr);
            return;
        }
        const uint8_t *row = owner_row(roots, at, 16);
        int32_t root = cell32(row, 4);
        if (cell32(row, 0) != key || root < 0 || root >= owned->base[O_SYMBOLS]) {
            fputs("LIVE_EARLY_COPY_PROBE_UNSTABLE\n", stderr);
            return;
        }
        candidate[i - 1][0] = root;
        candidate[i - 1][1] = cell32(row, 8);
        at = cell32(row, 12);
    }
    if (at != -1) {
        fputs("LIVE_EARLY_COPY_PROBE_LONG\n", stderr);
        return;
    }
    if (getenv("GOOSE_NATIVE_EARLY_COPY_MISS")) candidate[COPY_LENGTH - 1][1] ^= 1;
    memcpy(early_root_input->copy, candidate, sizeof candidate);
    uint64_t offered = delta_ns();
    __atomic_store_n(&early_root_input->copy_offered, offered, __ATOMIC_RELEASE);
    fprintf(stderr, "LIVE_EARLY_COPY_OFFER %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
            started, done, offered);
}

static void probe_early_root(int64_t base, GRef p, GRef c, LeaseCheck check) {''')
replace('''                launch, started, finished, candidate.count);
    }
    _exit(0);
}''',
        '''                launch, started, finished, candidate.count);
    }
    if (offer_early_copy) probe_early_copy(base, p, c, check);
    _exit(0);
}''')
args.output.write_text(source)
