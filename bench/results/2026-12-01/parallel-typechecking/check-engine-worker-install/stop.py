#!/usr/bin/env python3
"""Stop the forked checker once every requested body has published."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('''static TransferState transfer_states[] = {{.fn=244625}, {.fn=286275}, {.fn=294074}};
static bool transfer_install;''', '''enum { TRANSFER_INITIAL = 3 };
static TransferState transfer_states[] = {
    {.fn=244625}, {.fn=286275}, {.fn=294074}, {.fn=254267}, {.fn=314513}, {.fn=315608},
};
static bool transfer_install, transfer_stop;
static size_t transfer_remaining;
static int64_t transfer_worker_before[ENGINE_COLS];
static uint64_t transfer_worker_user, transfer_worker_system;
static _Noreturn void transfer_worker_finish(GRef p, GRef c);''')
replace('''    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;''', '''    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;
    transfer_stop = getenv("GOOSE_ENGINE_TRANSFER_STOP") != NULL;''')
replace('''        transfer_open(&transfer_states[0], path);
        return;
    }
    for (size_t i = 0; i < sizeof transfer_states / sizeof transfer_states[0]; ++i) {
        TransferState *state = &transfer_states[i];
        char *name = NULL;''', '''        transfer_open(&transfer_states[0], path);
        transfer_remaining = 1;
        return;
    }
    const size_t count = getenv("GOOSE_ENGINE_TRANSFER_EXPANDED") ?
                         sizeof transfer_states / sizeof transfer_states[0] : TRANSFER_INITIAL;
    transfer_remaining = count;
    for (size_t i = 0; i < count; ++i) {
        TransferState *state = &transfer_states[i];
        char *name = NULL;''')
replace('''    transfer_log("publish", state->fn, finished-start);
}''', '''    transfer_log("publish", state->fn, finished-start);
    SPARSE_REQUIRE(transfer_remaining > 0);
    if (--transfer_remaining == 0 && transfer_stop) {
        transfer_log("finished", state->fn, 0);
        transfer_worker_finish(p, c);
    }
}''')
replace('''    uint64_t user = engine_clock_us(usage.ru_utime), system = engine_clock_us(usage.ru_stime);
    int64_t before[ENGINE_COLS], after[ENGINE_COLS];
    engine_snapshot(p, c, before);''', '''    transfer_worker_user = engine_clock_us(usage.ru_utime);
    transfer_worker_system = engine_clock_us(usage.ru_stime);
    engine_snapshot(p, c, transfer_worker_before);''')
replace('''    g_fn145270(base, p, c, engine_target);
    tape->finish = delta_ns();''', '''    g_fn145270(base, p, c, engine_target);
    transfer_worker_finish(p, c);
}

static _Noreturn void transfer_worker_finish(GRef p, GRef c) {
    EngineTape *tape = &engine_join->tape[1];
    struct rusage usage;
    int64_t after[ENGINE_COLS];
    tape->finish = delta_ns();''')
replace('''    tape->user_us = engine_clock_us(usage.ru_utime) - user;
    tape->system_us = engine_clock_us(usage.ru_stime) - system;''', '''    tape->user_us = engine_clock_us(usage.ru_utime) - transfer_worker_user;
    tape->system_us = engine_clock_us(usage.ru_stime) - transfer_worker_system;''')
replace('''    tape->frames = after[6] - before[6];
    tape->diagnostics = after[8] - before[8];
    tape->warnings = after[9] - before[9];''', '''    tape->frames = after[6] - transfer_worker_before[6];
    tape->diagnostics = after[8] - transfer_worker_before[8];
    tape->warnings = after[9] - transfer_worker_before[9];''')
output.write_text(text)
