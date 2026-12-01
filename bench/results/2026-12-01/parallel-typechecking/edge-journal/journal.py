#!/usr/bin/env python3
"""Stage ordered need edges from the direct worker's resolved-call journal."""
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


point = """void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (build_record_tape || (direct_build_mode && !owner_tracking)) return;"""
replace(point, """static void record_direct_call(OwnedSite);

void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    if (build_record_tape && delta_child && direct_build_mode)
        record_direct_call((OwnedSite){node, original, target, token, frame,
                                      edges_before, edges_after, checked});
    if (build_record_tape || (direct_build_mode && !owner_tracking)) return;""")
point = "enum { SUMMARY_RECEIPT_LIMIT = 96 };"
replace(point, point + "\nenum { DIRECT_CALL_LIMIT = 32768 };")
point = """    size_t summary_receipt_count;
    SummaryReceipt summary_receipts[SUMMARY_RECEIPT_LIMIT];"""
replace(point, point + """
    size_t direct_call_count;
    bool direct_call_record, direct_call_overflow;
    OwnedSite direct_calls[DIRECT_CALL_LIMIT];""")
point = "static BuildPacketMeta *build_meta;"
replace(point, point + """

static void record_direct_call(OwnedSite site) {
    if (!build_meta || !build_meta->direct_call_record) return;
    if (build_meta->direct_call_count == DIRECT_CALL_LIMIT) {
        build_meta->direct_call_overflow = true;
        return;
    }
    build_meta->direct_calls[build_meta->direct_call_count++] = site;
}""")
point = """        build_meta->worker_frame = frames;
        build_meta->worker_path = ((DeltaChecker *)g_address(c))->C_need_path;"""
replace(point, point + """
        build_meta->direct_call_record = getenv("GOOSE_NATIVE_DIRECT_EDGE_JOURNAL") != NULL;""")
point = "static void stage_plain_projections(void) {"
replace(point, Path(__file__).with_name("journal.c").read_text() + "\n" +
        "static void stage_plain_projections(GRef p, GRef c) {")
point = """        const size_t width = plain_projection[i].width;
        const BuildAllocationMap *map = &planned_ids[domain];"""
replace(point, """        if (domain == O_EDGES && stage_direct_edges(p, c, &plain_staged[i])) continue;
""" + point)
point = "    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections();"
replace(point, "    if (plan_domain_count == DELTA_COUNT(plan_domains)) stage_plain_projections(p, c);")
args.output.write_text(source)
