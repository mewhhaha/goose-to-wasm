#!/usr/bin/env python3
"""Reuse the protected-page recorder around one two-lane body check."""
import ast
from pathlib import Path
import sys


source, recorder, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old!r}')
    text = text.replace(old, new)


for node in ast.parse(recorder.read_text()).body:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        continue
    call = node.value
    if not isinstance(call.func, ast.Name) or call.func.id != 'replace':
        continue
    old, new = map(ast.literal_eval, call.args)
    if old.startswith('static void sparse_fault') or old.strip().startswith('if (freeze_appends'):
        replace(old, new)
    elif old == 'static int reverse_role(void) {':
        new = new.replace('const OwnedEvent *event) {',
                          'const OwnedEvent *event, const int64_t *base) {')
        new = new.replace('owned->base, sizeof owned->base', 'base, O_COUNT * sizeof *base')
        new = new.replace('role == 0 ? "prepare" : "complete"', 'role == 0 ? "ordered" : "worker"')
        replace(old, new)

replace('static int engine_side, engine_depth;', '''static int engine_side, engine_depth;
static int64_t engine_capture_body = -1;
static bool engine_captured;''')
replace('    engine_trace = getenv("GOOSE_ENGINE_LANE_TRACE") != NULL;', '''    engine_trace = getenv("GOOSE_ENGINE_LANE_TRACE") != NULL;
    reverse_write_path = getenv("GOOSE_ENGINE_LANE_CAPTURE");
    const char *selected = getenv("GOOSE_ENGINE_LANE_CAPTURE_BODY");
    if (reverse_write_path && selected) {
        char *end;
        engine_capture_body = strtoll(selected, &end, 10);
        SPARSE_REQUIRE(end != selected && !*end && engine_trace);
    }''')
replace('''    engine_ordered_body(base, p, c, fn);
    entry->finish = delta_ns();''', '''    bool capture = fn == engine_capture_body && !engine_captured;
    if (capture) {
        engine_captured = true;
        native_page = (size_t)sysconf(_SC_PAGESIZE);
        int64_t lengths[O_COUNT];
        owner_lengths(p, c, lengths);
        const struct sigaction fault = {.sa_flags = SA_SIGINFO, .sa_sigaction = sparse_fault};
        SPARSE_REQUIRE(sigaction(SIGSEGV, &fault, &sparse_previous) == 0);
        reverse_write_track(p, c, lengths);
    }
    engine_ordered_body(base, p, c, fn);
    entry->finish = delta_ns();
    if (capture) {
        OwnedEvent event = {0};
        owner_lengths(p, c, event.end);
        reverse_write_state(p, c, engine_side, &event, engine_join->lengths);
        SPARSE_REQUIRE(sigaction(SIGSEGV, &sparse_previous, NULL) == 0);
    }''')
output.write_text(text)
