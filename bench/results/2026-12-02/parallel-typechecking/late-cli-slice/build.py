#!/usr/bin/env python3
"""Probe a real generic Blot2 check on the first worker's private state."""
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


entry = ("G_L96308 g_t5 g_fn96308(int64_t g_base,g_t354 g_s8797,g_t1515 g_s8798,"
         "g_t5 g_s8799,g_t1518 g_s8800,g_t5 g_s8801) {\n")
replace(
    entry,
    """typedef struct {
    uint64_t start;
    GRef program, checker;
    int64_t frames, specs, nodes, diagnostics, warnings;
} FirstCliStamp;
static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef bindings, int64_t token);
static void first_cli_exit(FirstCliStamp *stamp);
""" + entry +
    """FirstCliStamp cli_stamp __attribute__((cleanup(first_cli_exit))) =
    first_cli_enter(g_s8797, g_s8798, g_s8799, g_s8800, g_s8801);
""",
)
replace(
    "/* The observer starts from the same first-worker snapshot.",
    args.helper.read_text() + "\n/* The observer starts from the same first-worker snapshot.",
)
replace(
    """    int mode = first_member_option();
    if (!mode) return 0;""",
    """    int mode = first_member_option();
    if (!mode && first_cli_option() == CLI_EARLY) mode = 5;
    if (!mode) return 0;""",
)
replace(
    """    if (mode == 4) {
        check(base, p, c, 294074);""",
    """    if (mode == 5) {
        first_cli_run(base, p, c);
    } else if (mode == 4) {
        check(base, p, c, 294074);""",
)
replace(
    """            first_finish_worker_owners(p, c);
            first_member_reap(member_probe);
            _exit(0);""",
    """            first_finish_worker_owners(p, c);
            if (first_compile_predecessor && first_cli_option() == CLI_AFTER)
                first_cli_after_publish(base, p, c);
            first_member_reap(member_probe);
            _exit(0);""",
)
args.output.write_text(source)
