#!/usr/bin/env python3
"""Capture actual checker allocations around the CLI continuation."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {"
replace(anchor, args.helper.read_text() + "\n" + anchor)
replace(
    """    cli_trace_open();
    return (FirstCliStamp){""",
    """    cli_trace_open();
    cli_export_begin(p, c);
    return (FirstCliStamp){""",
)
replace(
    """static void first_cli_exit(FirstCliStamp *stamp) {
    if (!stamp->start) return;""",
    """static void first_cli_exit(FirstCliStamp *stamp) {
    if (!stamp->start) return;
    cli_export_end(stamp->program, stamp->checker);""",
)
replace("    cli_open_initopen(cli_receipt);",
        "    cli_open_initopen(cli_receipt);\n    cli_export_launch(p, c);")
replace(
    """static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {
    if (!combined_enabled || delta_child) return pair_native_owner_frame_fast(tag, fn, c);
    if (first_delta_child) return first_native_owner_frame_fast(tag, fn, c);""",
    """static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {
    const bool exporting = cli_export_events != NULL;
    if (exporting) cli_export_event(c, tag, fn);
    if (!combined_enabled || delta_child) return pair_native_owner_frame_fast(tag, fn, c) || exporting;
    if (first_delta_child) return first_native_owner_frame_fast(tag, fn, c) || exporting;""",
)
replace(
    """uint8_t gt_owner_active(void) {
    if (!combined_enabled""",
    """uint8_t gt_owner_active(void) {
    if (cli_export_events) return true;
    if (!combined_enabled""",
)
replace(
    """void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t before, int64_t after, uint8_t checked) {
    if (first_delta_child) {
        first_gt_owner_call""",
    """void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t before, int64_t after, uint8_t checked) {
    if (cli_export_events) {
        fprintf(cli_export_events, "call %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 " %u\\n",
                node, original, target, token, frame, before, after, checked);
    }
    if (first_delta_child) {
        first_gt_owner_call""",
)
replace(
    "static bool cli_pair_defer(pid_t worker, bool is_prepare);",
    "static bool cli_pair_defer(pid_t worker, bool is_prepare);\n"
    "static void cli_export_imports(const OwnedMap *maps);",
)
replace(
    """        stream_forget_map();
        peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""",
    """        if (three_checkpoints && target == 1028544 && install_mode == 2)
            cli_export_imports(native_maps);
        stream_forget_map();
        peer_complete();
        look_print("PREDECESSOR", &look_state.predecessor);""",
)
args.output.write_text(source)
