#!/usr/bin/env python3
"""Measure the coordinator's launch, ordered prefix and first join separately."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


needle = """static void checkpoint_span_report(void) {"""
replace(needle, """static bool prefix_trace_enabled;
static CheckpointSpan prefix_previous;

static void prefix_part(const char *phase) {
    if (!prefix_trace_enabled) return;
    CheckpointSpan now;
    checkpoint_span_read(&now);
    fprintf(stderr, "LIVE_PREFIX_PART %s %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld\\n",
            phase, now.elapsed - prefix_previous.elapsed, now.user - prefix_previous.user,
            now.system - prefix_previous.system, now.minor - prefix_previous.minor);
    prefix_previous = now;
}

""" + needle)
needle = """            checkpoint_span_read(&checkpoint_launch);
            if (checkpoint_span_serial) return 0;"""
replace(needle, """            checkpoint_span_read(&checkpoint_launch);
            prefix_trace_enabled = getenv("GOOSE_NATIVE_PREFIX_TRACE") != NULL;
            prefix_previous = checkpoint_launch;
            if (checkpoint_span_serial) return 0;""")
start = source.index("static int64_t lookahead(")
head, source = source[:start], source[start:]
for last, new in (
    ("        stream_prepare(p);", "metadata"),
    ("        g_cpool_shutdown();", "pool_shutdown"),
    ("        start_complete_worker(base, p, c, check);", "launch_setup"),
):
    if new == "launch_setup":
        replace(last, """        prefix_part("launch_setup");\n""" + last +
                """\n        prefix_part("fork_prepare");""")
    else:
        replace(last, last + f'\n        prefix_part("{new}");')
needle = """        if (!ordered_prelude_mode && look_state.pid == 0) {"""
replace(needle, """        if (look_state.pid != 0) prefix_part("fork_open");
""" + needle)
needle = """        look_check(base, p, c, target, check, &look_state.predecessor);"""
replace(needle, """        prefix_part("activate_parent");
""" + needle + """\n        prefix_part("launch_predecessor");""")
needle = """    if (node == look_state.demand && checkpoint_span_serial) {
        if (target != look_state.callee) abort();"""
replace(needle, """    if (prefix_trace_enabled && checkpoint_span_serial &&
        node == 1038202 && target == 1028193) {
        prefix_part("to_open");
        check(base, p, c, target);
        prefix_part("open");
        return -1;
    }
""" + needle + """\n        prefix_part("between");""")
needle = """    if (node == look_state.demand && look_state.pid > 0) {
        close_window_gates();"""
replace(needle, """    if (node == look_state.demand && look_state.pid > 0) {
        prefix_part(stream_stage == 0 ? "to_open" : "between");
        close_window_gates();""")
needle = """            stream_next(PREDECESSOR);
            if (getenv("GOOSE_NATIVE_CHECKPOINT_AUDIT_SECOND"))"""
replace(needle, """            stream_next(PREDECESSOR);
            prefix_part("open");
            if (getenv("GOOSE_NATIVE_CHECKPOINT_AUDIT_SECOND"))""")
args.output.write_text(head + source)
