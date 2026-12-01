#!/usr/bin/env python3
"""Give each selected checker body its own immutable worker receipt."""
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


old = '''static const TransferPlan *transfer_plan;
static const TransferBlock *transfer_inputs, *transfer_outputs;
static const uint8_t *transfer_data;
static size_t transfer_file_size, transfer_payload_size;
static TransferReceipt *transfer_receipt;
static bool transfer_sent, transfer_demanded, transfer_install;'''
new = '''typedef struct {
    int64_t fn;
    const TransferPlan *plan;
    const TransferBlock *inputs, *outputs;
    const uint8_t *data;
    size_t file_size, payload_size;
    TransferReceipt *receipt;
    bool sent, demanded;
} TransferState;

static TransferState transfer_states[] = {{.fn=244625}, {.fn=286275}, {.fn=294074}};
static bool transfer_install;

static TransferState *transfer_select(int64_t fn) {
    for (size_t i = 0; i < sizeof transfer_states / sizeof transfer_states[0]; ++i)
        if (transfer_states[i].fn == fn && transfer_states[i].plan) return &transfer_states[i];
    return NULL;
}'''
replace(old, new)
a = text.index('static void transfer_configure(void)')
b = text.index('static void effect_body_enter(int64_t fn, int64_t *saved);', a)
main = text[a:b]
for field in ('plan', 'inputs', 'outputs', 'data', 'file_size', 'payload_size', 'receipt', 'sent', 'demanded'):
    main = re.sub(rf'\btransfer_{field}\b', f'state->{field}', main)
text = text[:a] + main + text[b:]
replace('''static void transfer_configure(void) {
    const char *path = getenv("GOOSE_ENGINE_TRANSFER_PLAN");
    if (!path) return;
    const int fd''', '''static void transfer_open(TransferState *state, const char *path) {
    const int fd''')
replace('''    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;
}

static void transfer_close(void) {
    if (!state->plan) return;
    SPARSE_REQUIRE(munmap(state->receipt, state->payload_size) == 0 &&
                   munmap((void *)state->plan, state->file_size) == 0);
    state->plan = NULL;
}''', '''}

static void transfer_configure(void) {
    const char *path = getenv("GOOSE_ENGINE_TRANSFER_PLAN");
    if (!path) return;
    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;
    if (!getenv("GOOSE_ENGINE_TRANSFER_GROUP")) {
        transfer_open(&transfer_states[0], path);
        return;
    }
    for (size_t i = 0; i < sizeof transfer_states / sizeof transfer_states[0]; ++i) {
        TransferState *state = &transfer_states[i];
        char *name = NULL;
        SPARSE_REQUIRE(asprintf(&name, "%s.%" PRId64, path, state->fn) >= 0);
        transfer_open(state, name);
        free(name);
    }
}

static void transfer_close(void) {
    for (size_t i = 0; i < sizeof transfer_states / sizeof transfer_states[0]; ++i) {
        TransferState *state = &transfer_states[i];
        if (!state->plan) continue;
        SPARSE_REQUIRE(munmap(state->receipt, state->payload_size) == 0 &&
                       munmap((void *)state->plan, state->file_size) == 0);
        state->plan = NULL;
    }
}''')
for fn in ('bytes', 'scalars', 'validate', 'begin', 'publish', 'commit_scalar', 'try_install'):
    start = r'^(static [^\n]*?\btransfer_' + fn + r'\()'
    text, count = re.subn(start, r'\1const TransferState *state, ' if fn in ('bytes', 'scalars', 'validate', 'commit_scalar') else r'\1TransferState *state, ', text, count=1, flags=re.M)
    assert count == 1, fn
    text, count = re.subn(rf'\btransfer_{fn}\((?!const TransferState|TransferState)', f'transfer_{fn}(state, ', text)
    assert count >= 1, fn
replace('''static bool transfer_begin(TransferState *state, GRef p, GRef c, int64_t fn) {
    if (!engine_side || !state->plan || state->sent || fn != 244625 ||''',
        '''static bool transfer_begin(TransferState *state, GRef p, GRef c, int64_t fn) {
    if (!engine_side || !state || state->sent ||''')
replace('''static bool transfer_try_install(TransferState *state, GRef p, GRef c, int64_t fn) {
    if (engine_side || !state->plan || state->demanded || fn != 244625 ||''',
        '''static bool transfer_try_install(TransferState *state, GRef p, GRef c, int64_t fn) {
    if (engine_side || !state || state->demanded ||''')
replace('transfer_log("post-boundary", 244625, 0);', 'transfer_log("post-boundary", state->fn, 0);')
replace('transfer_log("publish", 244625, finished-start);', 'transfer_log("publish", state->fn, finished-start);')
replace('''    effect_body_enter(fn, &saved);
    if (!transfer_try_install(state, p, c, fn))''', '''    effect_body_enter(fn, &saved);
    TransferState *state = transfer_select(fn);
    if (!transfer_try_install(state, p, c, fn))''')
replace('''    transfer_zero_refs(program, checker);
    const TransferScalar *a = &boundary->program, *b = &boundary->checker;
    return !memcmp(program, transfer_bytes(state, finished ? a->after : a->before, sizeof program), sizeof program) &&
           !memcmp(checker, transfer_bytes(state, finished ? b->after : b->before, sizeof checker), sizeof checker);''',
        '''    transfer_zero_refs(program, checker);
    const TransferScalar *a = &boundary->program, *b = &boundary->checker;
    const uint8_t *expected_program = transfer_bytes(state, finished ? a->after : a->before, sizeof program);
    const uint8_t *expected_checker = transfer_bytes(state, finished ? b->after : b->before, sizeof checker);
    /* The receipt validates the actual body rows independently of the
       number of backend or frontend dispatch lanes. */
    const size_t jobs = offsetof(DeltaProgram, P_jobs);
    memcpy(program + jobs, expected_program + jobs, sizeof ((DeltaProgram *)0)->P_jobs);
    if (!memcmp(program, expected_program, sizeof program) &&
        !memcmp(checker, expected_checker, sizeof checker)) return true;
    for (size_t i = 0; i < sizeof program; ++i)
        if (program[i] != expected_program[i]) {
            transfer_log(finished ? "post-program-byte" : "pre-program-byte", i, 0);
            break;
        }
    for (size_t i = 0; i < sizeof checker; ++i)
        if (checker[i] != expected_checker[i]) {
            transfer_log(finished ? "post-checker-byte" : "pre-checker-byte", i, 0);
            break;
        }
    return false;''')
replace('''        engine_build_keys(p, c, tape);
        engine_lane_reap();''', '''        engine_build_keys(p, c, tape);
        resume_dump_specs(getenv("GOOSE_ENGINE_TRANSFER_AUDIT"), p, c);
        engine_lane_reap();''')
target.write_text(text)
