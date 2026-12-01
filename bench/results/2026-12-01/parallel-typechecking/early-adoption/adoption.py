"""Prepare the two independent Blot2 adoption packets before demand."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(original, replacement):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, replacement, 1)


a = source.index("} SparseExchange;")
b = source.rfind("    uint8_t data[", 0, a)
assert b >= 0 and a - b < 250
source = source[:b] + "    size_t adoption_ranges[4][2];\n" + source[b:]
replace("        rest = lanes[PACK_LANES - 1].out;",
        "        rest = lanes[PACK_LANES - 1].out;\n"
        "        for (unsigned lane = 0; lane < PACK_LANES; ++lane) {\n"
        "            native_shared->adoption_ranges[lane][0] = lane * stride;\n"
        "            native_shared->adoption_ranges[lane][1] = lanes[lane].out.cursor;\n"
        "        }")
replace("    native_shared->pack_end = delta_ns();",
        "    if (!sharded) {\n"
        "        native_shared->adoption_ranges[0][1] = split ? nodes.out.cursor : rest.cursor;\n"
        "        if (split) native_shared->adoption_ranges[1][0] = boundary;\n"
        "    }\n"
        "    if (sharded) native_shared->adoption_ranges[PACK_LANES - 1][1] = rest.cursor;\n"
        "    else if (split) native_shared->adoption_ranges[1][1] = rest.cursor;\n"
        "    native_shared->pack_end = delta_ns();")
replace("static bool native_ready(void) {",
        Path(__file__).with_name("adoption.c").read_text() + "\nstatic bool native_ready(void) {")
replace("    if (n != 1 || ready != 1) return false;\n    if (packet_prepared_appends)",
        "    if (n != 1 || ready != 1) return false;\n"
        "    AdoptionPrep *prepared = &adoption_prep[stream_stage == 1];\n"
        "    join_adoption_prep(prepared, false);\n"
        "    if (prepared->view) {\n"
        "        append_parent_view = prepared->view;\n"
        "        prepared->view = NULL;\n"
        "        if (freeze_appends && stream_stage == 1) remap_append_patches();\n"
        "        return true;\n"
        "    }\n"
        "    if (packet_prepared_appends)")
replace("static int64_t reject_checker_worker(bool packet_read) {",
        "static int64_t reject_checker_worker(bool packet_read) {\n"
        "    discard_adoption_prep();")
replace("        native_owner_stage(PREDECESSOR);\n        native_detach();",
        "        native_owner_stage(PREDECESSOR);\n        native_detach();\n"
        "        begin_independent_adoption(p, stream_packet, stream_packet_fd[0], second_append_fd);")
replace('        SPARSE_REQUIRE(three_checkpoints && (!strcmp(join, "reuse")',
        '        SPARSE_REQUIRE((three_checkpoints || (independent_complete && !prelude_only)) &&\n'
        '                       (!strcmp(join, "reuse")')
replace('    worker_choices = three_checkpoints && getenv("GOOSE_NATIVE_WORKER_CHOICES");',
        '    worker_choices = (three_checkpoints || (independent_complete && !prelude_only)) &&\n'
        '                     getenv("GOOSE_NATIVE_WORKER_CHOICES");')
args.output.write_text(source)
