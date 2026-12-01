#!/usr/bin/env python3
"""Compare allocation owners and generated operators at the prepare join."""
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


needle = "static void native_owner_event(int64_t tag, int64_t fn, const int64_t *lengths) {"
replace(needle, "static OwnedTape *prepare_ordered_tape;\n\n" + needle)
replace(
    """    assert(owned_side == WORKER || owned_side == PREDECESSOR);
    OwnedTape *out = &owned->side[owned_side];""",
    """    assert(prepare_ordered_tape || owned_side == WORKER || owned_side == PREDECESSOR);
    OwnedTape *out = prepare_ordered_tape ? prepare_ordered_tape : &owned->side[owned_side];""",
)
replace("    if (!owner_direct || owned_side < 0) return false;",
        "    if (!owner_direct || (owned_side < 0 && !prepare_ordered_tape)) return false;")
replace("return owned_side >= 0 || owner_tracking != 0;",
        "return owned_side >= 0 || owner_tracking != 0 || prepare_ordered_tape != NULL;")
replace(
    """                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (owned_side >= 0)""",
    """                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (prepare_ordered_tape) return;
    if (owned_side >= 0)""",
)
needle = "static bool live_project_nodes(GRef p, GRef c) {"
replace(needle, Path(__file__).with_name("origins.c").read_text() + "\n" + needle)
needle = "    live_finish_node_maps(p, c, &live_projected_len);"
replace(needle, """    if (prepare_origin_trace()) prepare_trace_events(&owned->side[WORKER], 'B');
""" + needle + """
    if (prepare_origin_trace()) prepare_trace_prefix(p, c);""")
needle = "            look_check(base, p, c, target, check, &look_state.serial);"
replace(needle, """            begin_prepare_ordered_trace();
""" + needle + """
            finish_prepare_ordered_trace(p, c);""")
args.output.write_text(source)
