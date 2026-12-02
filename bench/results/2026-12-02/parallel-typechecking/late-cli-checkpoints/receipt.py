#!/usr/bin/env python3
"""Publish the first worker's compileWithStaged summary for later CLI work."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("helper", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "static void supply_prepare_symbol_prefix(GRef c, int64_t fn);",
    "static bool cli_receipt_install(int64_t base, GRef p, GRef c, int64_t fn);\n"
    "static void supply_prepare_symbol_prefix(GRef c, int64_t fn);",
)
replace(
    "    cli_frame_enter(g_s9538, g_s9539, g_s9540);\nsupply_prepare_symbol_prefix(g_s9539, g_s9540);",
    """    cli_frame_enter(g_s9538, g_s9539, g_s9540);
if (g_s9540 == 660704 && cli_receipt_install(g_base, g_s9538, g_s9539, g_s9540)) return;
supply_prepare_symbol_prefix(g_s9539, g_s9540);""",
)
replace(
    "/* Both later workers hold ordinary checker state plus their just-sealed",
    args.helper.read_text() + "\n/* Both later workers hold ordinary checker state plus their just-sealed",
)
replace(
    '        if (first_compile_predecessor && combined_first_getenv("GOOSE_COMPILE_PARALLEL_MAPS")) {',
    """        if (first_compile_predecessor && combined_first_getenv("GOOSE_CLI_RECEIPT"))
            cli_receipt_open(p, c);
        if (first_compile_predecessor && combined_first_getenv("GOOSE_COMPILE_PARALLEL_MAPS")) {""",
)
replace(
    "            first_look_check(base, p, c, first_look_state.callee, check, first_look_state.result);\n"
    "            first_native_finish(p, c);",
    """            first_look_check(base, p, c, first_look_state.callee, check, first_look_state.result);
            if (first_compile_predecessor && cli_receipt) cli_receipt_publish(p, c);
            first_native_finish(p, c);""",
)
args.output.write_text(source)
