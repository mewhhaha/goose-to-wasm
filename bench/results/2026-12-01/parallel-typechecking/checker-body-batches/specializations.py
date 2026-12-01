#!/usr/bin/env python3
"""Trace the specialization allocation that begins a divergent body check."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


entry = 'G_L96308 g_t5 g_fn96308(int64_t g_base,g_t354 g_s8797,g_t1515 g_s8798,g_t5 g_s8799,g_t1518 g_s8800,g_t5 g_s8801) {'
replace(entry, '''static void check_batch_specialization(GRef p, GRef c, int64_t original, int64_t token,
                                        int64_t bindings);
''' + entry)
replace('g_fn47402(g_base+0,g_v407,g_v408);', '''g_fn47402(g_base+0,g_v407,g_v408);
check_batch_specialization(g_s8797, g_s8798, g_s8799, g_s8801, g_v408.f3);''')
anchor = 'static CheckBatchSample check_batch_snapshot(GRef p, GRef c) {'
replace(anchor, r'''static int64_t check_batch_root = -1;
static bool check_batch_trace_specializations;

static void check_batch_specialization(GRef p, GRef c, int64_t original, int64_t token,
                                        int64_t bindings) {
    if (!check_batch_trace_specializations || !engine_join || engine_done) return;
    int64_t active = ((const DeltaChecker *)g_address(c))->C_function_node;
    int64_t declaration_token = look_node((DeltaProgram *)g_address(p), original).f3;
    char line[320];
    const int size = snprintf(line, sizeof line,
        "LIVE_ENGINE_LANE_BATCH_SPEC %d %" PRIu64 " %" PRId64 " %" PRId64 " %" PRId64
        " %" PRId64 " %" PRId64 " %" PRId64 "\n", engine_side, delta_ns(), check_batch_root,
        active, original, declaration_token, token, bindings);
    SPARSE_REQUIRE(size > 0 && (size_t)size < sizeof line &&
                   write(STDERR_FILENO, line, (size_t)size) == size);
}

''' + anchor)
replace('''    CheckBatchSample batch_before;
    if (sample_batch) batch_before = check_batch_snapshot(p, c);''', '''    CheckBatchSample batch_before;
    const int64_t batch_saved = check_batch_root;
    if (sample_batch) {
        check_batch_root = fn;
        batch_before = check_batch_snapshot(p, c);
    }''')
replace('''    if (sample_batch) check_batch_note(p, c, fn, batch_before);''', '''    if (sample_batch) check_batch_note(p, c, fn, batch_before);
    check_batch_root = batch_saved;''')
replace('''    check_batch_configure(p, c);''', '''    check_batch_configure(p, c);
    check_batch_trace_specializations = getenv("GOOSE_ENGINE_BATCH_SPECS") != NULL;''')
target.write_text(text)
