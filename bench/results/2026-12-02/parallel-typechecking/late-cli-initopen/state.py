#!/usr/bin/env python3
"""Add an untimed ordered-versus-worker table census around the CLI check."""
import argparse
from pathlib import Path
import re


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


names = set(re.findall(r"^#define (T_[PC]_\w+) \d+$", source, re.MULTILINE))
entries = "".join(f'    [{name}] = "{name[2:]}",\n' for name in sorted(names))
helper = args.helper.read_text().replace("/* Table names. */\n", entries)
replace("    int64_t frames, specs, nodes, diagnostics, warnings;\n} FirstCliStamp;",
        "    int64_t frames, specs, nodes, diagnostics, warnings;\n"
        "    struct CliCensus *census;\n} FirstCliStamp;")
anchor = "static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {"
replace(anchor, helper + "\n" + anchor)
replace(
    """    cli_trace_open();
    return (FirstCliStamp){
        .start = first_delta_ns(), .program = p, .checker = c,""",
    """    cli_trace_open();
    struct CliCensus *census = cli_census_begin(p, c);
    return (FirstCliStamp){
        .start = first_delta_ns(), .program = p, .checker = c, .census = census,""",
)
replace(
    """            first_owner_table(p, c, T_P_warnings).len - stamp->warnings);
    if (!first_cli_keys) return;""",
    """            first_owner_table(p, c, T_P_warnings).len - stamp->warnings);
    cli_census_end(stamp->census, p, c, role);
    if (!first_cli_keys) return;""",
)
args.output.write_text(source)
