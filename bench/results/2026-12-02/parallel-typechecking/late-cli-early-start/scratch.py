#!/usr/bin/env python3
"""Check whether the CLI's temporary list appends survive the call."""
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


replace("    int64_t frames, specs, nodes, diagnostics, warnings;\n} FirstCliStamp;",
        "    int64_t frames, specs, nodes, diagnostics, warnings;\n"
        "    int64_t scratch_start[3], contextual_start;\n"
        "    bool scratch_active;\n} FirstCliStamp;")
anchor = "static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {"
replace(anchor, r'''/* The caller's live list prefix stays in place. Drop only the lists
 * created during this successful call and invalidate cached cursors. */
static const int cli_scratch_tables[] = {T_C_integer_work, T_C_binding_work, T_C_interval_work};

static void cli_scratch_enter(FirstCliStamp *stamp, GRef p, GRef c) {
    if (first_cli_speculating || !combined_first_getenv("GOOSE_CLI_DROP_SCRATCH") ||
        !cli_same_entry(p, c, false)) return;
    for (size_t i = 0; i < CLI_COUNT(cli_scratch_tables); ++i)
        stamp->scratch_start[i] = first_owner_table(p, c, cli_scratch_tables[i]).len;
    stamp->contextual_start = first_owner_table(p, c, T_C_contextual_floats).len;
    stamp->scratch_active = true;
}

static void cli_scratch_leave(const FirstCliStamp *stamp, GRef p, GRef c) {
    if (!stamp->scratch_active) return;
    if (first_owner_table(p, c, T_P_diagnostics).len != stamp->diagnostics ||
        first_owner_table(p, c, T_C_contextual_floats).len != stamp->contextual_start) return;
    int64_t removed[CLI_COUNT(cli_scratch_tables)];
    for (size_t i = 0; i < CLI_COUNT(cli_scratch_tables); ++i) {
        removed[i] = first_owner_table(p, c, cli_scratch_tables[i]).len - stamp->scratch_start[i];
        if (removed[i] < 0) return;
    }
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    checker->C_list_first = checker->C_list_other_first = -1;
    for (size_t i = 0; i < CLI_COUNT(cli_scratch_tables); ++i)
        g_set_len(first_delta_ref(g_address(p), checker, cli_scratch_tables[i]), 3, -1, 0, stamp->scratch_start[i]);
    fprintf(stderr, "LIVE_CLI_SCRATCH_DISCARD %" PRId64 " %" PRId64 " %" PRId64 "\n",
            removed[0], removed[1], removed[2]);
}

''' + anchor)
replace("    return (FirstCliStamp){\n        .start = first_delta_ns(), .program = p, .checker = c,",
        "    FirstCliStamp stamp = {\n        .start = first_delta_ns(), .program = p, .checker = c,")
replace("        .warnings = first_owner_table(p, c, T_P_warnings).len,\n    };\n}\n\nstatic void first_cli_exit",
        "        .warnings = first_owner_table(p, c, T_P_warnings).len,\n    };\n"
        "    cli_scratch_enter(&stamp, p, c);\n    return stamp;\n}\n\nstatic void first_cli_exit")
replace("    cli_transfer_after(p, c);\n    first_OwnerRows nodes",
        "    cli_transfer_after(p, c);\n    cli_scratch_leave(stamp, p, c);\n    first_OwnerRows nodes")
args.output.write_text(source)
