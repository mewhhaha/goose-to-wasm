#!/usr/bin/env python3
"""Adopt the worker's prelude and isolate the fork and overlap costs."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('''    {.fn=244625}, {.fn=286275}, {.fn=294074}, {.fn=254267}, {.fn=314513}, {.fn=315608},''', '''    {.fn=244625}, {.fn=286275}, {.fn=294074}, {.fn=254267}, {.fn=314513}, {.fn=315608}, {.fn=265628},''')
replace('''    const size_t count = getenv("GOOSE_ENGINE_TRANSFER_EXPANDED") ?
                         sizeof transfer_states / sizeof transfer_states[0] : TRANSFER_INITIAL;
    transfer_remaining = count;
    for (size_t i = 0; i < count; ++i) {''', '''    const size_t count = getenv("GOOSE_ENGINE_TRANSFER_EXPANDED") ? 6 : TRANSFER_INITIAL;
    const bool include_prelude = getenv("GOOSE_ENGINE_TRANSFER_PRELUDE") != NULL;
    transfer_remaining = count + include_prelude;
    for (size_t i = 0; i < sizeof transfer_states / sizeof transfer_states[0]; ++i) {
        if (i >= count && !(include_prelude && transfer_states[i].fn == 265628)) continue;''')
replace('''static void engine_launch(int64_t base, GRef p, GRef c) {''',
        Path(__file__).with_name('observe.c').read_text() + '\nstatic void engine_launch(int64_t base, GRef p, GRef c) {')
replace('''    engine_join->launch = delta_ns();
    owner_lengths(p, c, engine_join->lengths);''', '''    engine_join->launch = delta_ns();
    const char *control = getenv("GOOSE_ENGINE_LANE_CONTROL");
    engine_no_fork = control && !strcmp(control, "observe");
    engine_idle_fork = control && !strcmp(control, "idle");
    engine_lifetime_mark("launch");
    owner_lengths(p, c, engine_join->lengths);''')
replace('''    g_cpool_shutdown();
    engine_pid = fork();
    if (engine_pid == 0) engine_lane_check_worker(base, p, c);
    if (engine_pid < 0) {''', '''    if (!engine_no_fork) {
        g_cpool_shutdown();
        if (engine_idle_fork) SPARSE_REQUIRE(pipe2(engine_idle_pipes, O_CLOEXEC) == 0);
        engine_pid = fork();
        if (engine_pid == 0) {
            if (engine_idle_fork) engine_idle_worker();
            engine_lane_check_worker(base, p, c);
        }
        if (engine_idle_fork) SPARSE_REQUIRE(close(engine_idle_pipes[0]) == 0);
    }
    if (engine_pid < 0) {''')
replace('''    engine_join->launched = delta_ns();
    SPARSE_REQUIRE(atexit(engine_lane_reap) == 0);''', '''    engine_join->launched = delta_ns();
    engine_lifetime_mark("launched");
    SPARSE_REQUIRE(atexit(engine_lane_reap) == 0);''')
replace('''        engine_join->demand = delta_ns();
    }
    engine_lane_run_body(base, p, c, fn);''', '''        engine_join->demand = delta_ns();
        engine_lifetime_mark("demand");
    }
    const bool prelude = !engine_side && fn == 265628 && !engine_first_annotation;
    if (prelude) {
        engine_first_annotation = true;
        engine_lifetime_mark("prelude");
    }
    engine_lane_run_body(base, p, c, fn);
    if (prelude) engine_lifetime_mark("prelude-return");''')
replace('''        resume_dump_specs(getenv("GOOSE_ENGINE_TRANSFER_AUDIT"), p, c);
        engine_lane_reap();''', '''        resume_dump_specs(getenv("GOOSE_ENGINE_TRANSFER_AUDIT"), p, c);
        engine_lifetime_mark("returned");
        if (engine_idle_fork) {
            SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);
        }
        engine_lane_reap();
        engine_lifetime_mark("reaped");''')
replace('''static void engine_lane_reap(void) {''', '''static bool engine_no_fork, engine_idle_fork;
static int engine_idle_pipes[2] = {-1, -1};

static void engine_lane_reap(void) {
    if (engine_idle_pipes[1] >= 0) {
        SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);
        engine_idle_pipes[1] = -1;
    }''')
replace('''        if (engine_idle_fork) {
            SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);
        }
        engine_lane_reap();''','''        engine_lane_reap();''')
output.write_text(text)
