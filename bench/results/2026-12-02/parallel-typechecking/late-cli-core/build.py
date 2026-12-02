#!/usr/bin/env python3
"""Attach the live non-node packet to raw node publication and staging."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "static void cli_transfer_before(GRef p, GRef c) {"
replace(anchor, Path(__file__).with_name("core.c").read_text() + "\n" + anchor)
replace("    if (worker) {\n        uint8_t *write_at = cli_node_transfer->before;",
        "    if (worker) {\n        cli_core_worker_entry(p, c);\n        uint8_t *write_at = cli_node_transfer->before;")
replace("    cli_staged_nodes = staged;", "    cli_staged_nodes = staged;\n    cli_core_stage(p, c);")
replace("        cli_node_transfer->ready = first_delta_ns();",
        "        cli_core_worker_done(p, c);\n        cli_node_transfer->ready = first_delta_ns();")
replace("    free(cli_staged_nodes);", "    cli_core_audit(p, c);\n    free(cli_staged_nodes);")
replace("    cli_transfer_open();", "    cli_transfer_open();\n    cli_core_open();")
replace("    const bool exporting = cli_export_events != NULL;\n    if (exporting) cli_export_event(c, tag, fn);",
        "    const bool exporting = cli_export_events != NULL || core_worker_active;\n"
        "    if (cli_export_events) cli_export_event(c, tag, fn);")
replace("    if (cli_export_events) return true;", "    if (cli_export_events || core_worker_active) return true;")
replace('''                   int64_t before, int64_t after, uint8_t checked) {
    if (cli_export_events) {''', '''                   int64_t before, int64_t after, uint8_t checked) {
    cli_core_call(target, token, frame, before, after);
    if (cli_export_events) {''')
args.output.write_text(source)
