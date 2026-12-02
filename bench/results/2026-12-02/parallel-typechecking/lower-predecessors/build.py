#!/usr/bin/env python3
"""Trace lower's actual specialization producers and allow a whole-body packet."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = "static LowerCheck lower_begin(int64_t base, GRef p, GRef c, int64_t function) {"
ledger = Path(__file__).with_name("ledger.c").read_text()
insert(anchor, ledger + "\n" + anchor)
anchor = "    if (!lower_configured) lower_configure();\n"
insert(anchor, """    if (!lower_configured) {
        lower_configure();
        lower_ledger_enabled = getenv("GOOSE_LOWER_PROVENANCE") != NULL;
    }
    if (lower_ledger_enabled) lower_ledger_enter(p, c);
""")
anchor = "    if (!sample->start) return;\n    GRef p = sample->program, c = sample->checker;"
insert(anchor, anchor + """
    if (lower_ledger_enabled) {
        if (sample->function == EFFECT_HEADERS && !lower_child) lower_ledger_begin(p, c);
        lower_ledger_return(p, c, sample->function);
    }
""")
anchor = "        (function != lower_cut && !lower_body(function) &&"
insert(anchor, """        (function != lower_cut && !lower_body(function) &&
         !lower_ledger_boundary(function) &&""")
anchor = "    if (!strcmp(cut, \"diagnostics\")) lower_cut = CHECK_DIAGNOSTICS;"
insert(anchor, anchor + r"""
    char *end;
    const int64_t number = strtoll(cut, &end, 10);
    if (end != cut && !*end && number > 0) lower_cut = number;""")
anchor = "    if (function != ALL_BINDINGS && function != ALL_BODIES && function != FINISH && function != CHECK) return;"
insert(anchor, """    if (getenv("GOOSE_LOWER_CAPTURE_ROOT")) {
        if (function != LOWER) return;
    } else if (function != ALL_BINDINGS && function != ALL_BODIES && function != FINISH && function != CHECK) return;""")
anchor = "    {.function = ALL_BINDINGS}, {.function = ALL_BODIES}, {.function = FINISH}, {.function = CHECK},"
insert(anchor, anchor + "\n    {.function = LOWER},")
insert("active_transfer->plan->input_count <= 16000", "active_transfer->plan->input_count <= 150000")
insert("active_transfer->plan->output_count <= 16000", "active_transfer->plan->output_count <= 150000")
insert("*bytes < 8 * 1024 * 1024", "*bytes < 64 * 1024 * 1024")
args.output.write_text(source)
