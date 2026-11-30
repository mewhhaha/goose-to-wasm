#!/usr/bin/env python3
"""Trace when watched symbol-root lists change in each checker."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('static int stream_owner_fd[2];', '''static int stream_owner_fd[2];
static int64_t frontier_symbols[8], frontier_last[8];
static size_t frontier_count, frontier_functions_count;
static int64_t frontier_functions[16];
static void trace_frontier(GRef p, GRef c, int64_t fn, int64_t tag);''')
replace('''    assert(owned_side == WORKER || owned_side == PREDECESSOR);
    OwnedTape *out = &owned->side[owned_side];''', '''    assert(owned_side == WORKER || owned_side == PREDECESSOR);
    if ((frontier_count || frontier_functions_count) && tag <= 2)
        trace_frontier(checkpoint_program, checkpoint_checker, fn, tag);
    OwnedTape *out = &owned->side[owned_side];''')
replace('static void stream_prepare(GRef p) {', '''static void trace_frontier(GRef p, GRef c, int64_t fn, int64_t tag) {
    for (size_t i = 0; i < frontier_functions_count; ++i) {
        if (fn == frontier_functions[i])
            fprintf(stderr, "LIVE_ROOT_FUNCTION %d %" PRIu64 " %" PRId64 " %" PRId64 "\\n",
                    owned_side == WORKER ? stream_stage : 2, delta_ns(), fn, tag);
    }
    OwnerRows heads = owner_table(p, c, T_C_root_symbols);
    OwnerRows roots = owner_table(p, c, T_C_roots);
    for (size_t i = 0; i < frontier_count; ++i) {
        int64_t slot = frontier_symbols[i] + 9;
        int64_t at = slot < heads.len ? cell32(owner_row(heads, slot, 4), 0) : -1;
        if (at == frontier_last[i]) continue;
        frontier_last[i] = at;
        char line[2048];
        int n = snprintf(line, sizeof line, "LIVE_FRONTIER %d %" PRIu64 " %" PRId64
                         " %" PRId64 " %" PRId64 " %" PRId64,
                         tag ? (owned_side == WORKER ? stream_stage : 2) : -1, delta_ns(), fn, tag, frontier_symbols[i], at);
        SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof line);
        while (at >= 0) {
            const uint8_t *row = owner_row(roots, at, 16);
            int next = snprintf(line + n, sizeof line - (size_t)n, " %d:%d",
                                cell32(row, 4), cell32(row, 8));
            SPARSE_REQUIRE(next > 0 && (size_t)next + (size_t)n + 1 < sizeof line);
            n += next;
            at = cell32(row, 12);
        }
        line[n++] = '\\n';
        SPARSE_REQUIRE(write(STDERR_FILENO, line, (size_t)n) == n);
    }
}

static void stream_prepare(GRef p, GRef c) {''')
replace('    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;', '''    independent_complete = getenv("GOOSE_NATIVE_CHECKPOINT_INDEPENDENT") != NULL;
    const char *watch = getenv("GOOSE_NATIVE_CHECKPOINT_FRONTIER");
    while (watch && *watch) {
        char *end;
        int64_t symbol = strtoll(watch, &end, 10);
        SPARSE_REQUIRE(end > watch && symbol >= 0 && (*end == 0 || *end == ','));
        SPARSE_REQUIRE(frontier_count < sizeof frontier_symbols / sizeof *frontier_symbols);
        frontier_symbols[frontier_count] = symbol;
        frontier_last[frontier_count++] = -2;
        watch = *end ? end + 1 : end;
    }
    const char *function = getenv("GOOSE_NATIVE_CHECKPOINT_FRONTIER_FUNCTION");
    while (function && *function) {
        char *end;
        int64_t fn = strtoll(function, &end, 10);
        SPARSE_REQUIRE(end > function && fn >= 0 && (*end == 0 || *end == ','));
        SPARSE_REQUIRE(frontier_functions_count < sizeof frontier_functions / sizeof *frontier_functions);
        frontier_functions[frontier_functions_count++] = fn;
        function = *end ? end + 1 : end;
    }
    checkpoint_program = p;
    checkpoint_checker = c;
    trace_frontier(p, c, -1, 0);''')
replace('        stream_prepare(p);', '        stream_prepare(p, c);')
replace('''    checkpoint_root = -1;
    native_owner_stage(WORKER);''', '''    checkpoint_root = -1;
    checkpoint_program = p;
    checkpoint_checker = c;
    native_owner_stage(WORKER);''')
args.output.write_text(s)
