"""Add a guarded read-region evaluator to a private ordered-store probe."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selfhost", type=Path)
    args = parser.parse_args()
    path = args.selfhost / "checker_lifetimes.goose"
    source = path.read_text()

    def replace(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    replace("recursive fn life_eval_access(", Path(__file__).with_name("read-region.inc").read_text()
            + "\nrecursive fn life_eval_access(")
    replace("if kind == N_MEMBER || kind == N_INDEX || kind == N_SLICE { life_eval_access(p, l, node, n, out); return out; }",
            """if kind == N_MEMBER || kind == N_INDEX || kind == N_SLICE {
        if region_active && !region_loads {
            let region = region_begin(p, l, 0, node, 0, out);
            if !region.skip { life_eval_access(p, l, node, n, out); region_finish(l, region, 0, node, 0, out); }
        }
        else { life_eval_access(p, l, node, n, out); }
        life_construct_read(p, l, node, out);
        return out;
    }""")
    replace("    life_construct_read(p, l, node, out); return;\n}\n\nrecursive fn life_eval_result(",
            "    return;\n}\n\nrecursive fn life_eval_result(")
    replace("fn life_contents(p: Program&, l: Lifetimes&, places: i64) -> i64 {",
            """fn life_contents(p: Program&, l: Lifetimes&, places: i64) -> i64 {
    if region_active && region_loads && places != 0 {
        var out = LIFE_EMPTY_VALUE;
        let region = region_begin(p, l, 1, places, 0, out);
        if !region.skip {
            out.contents = region_plain_contents(p, l, places) as i32;
            region_finish(l, region, 1, places, 0, out);
        }
        return out.contents as i64;
    }
    return region_plain_contents(p, l, places);
}
fn region_plain_contents(p: Program&, l: Lifetimes&, places: i64) -> i64 {""")
    replace("fn life_readback(p: Program&, l: Lifetimes&, type_id: i64, places: i64) -> i64 {",
            """fn life_readback(p: Program&, l: Lifetimes&, type_id: i64, places: i64) -> i64 {
    if region_active && region_loads && places != 0 {
        var out = LIFE_EMPTY_VALUE;
        let region = region_begin(p, l, 2, places, type_id, out);
        if !region.skip {
            out.refs = region_plain_readback(p, l, type_id, places) as i32;
            region_finish(l, region, 2, places, type_id, out);
        }
        return out.refs as i64;
    }
    return region_plain_readback(p, l, type_id, places);
}
fn region_plain_readback(p: Program&, l: Lifetimes&, type_id: i64, places: i64) -> i64 {""")
    replace("    ordered_start();\n", "    ordered_start();\n    region_start();\n")
    replace("    ordered_emit();\n", "    ordered_emit();\n    region_emit();\n")
    replace("    ordered_cache.clear();\n    var marked:", "    ordered_cache.clear();\n"
            "    region_reads.clear(); region_plans.clear();\n    var marked:")
    replace("    let function_node = l.frames[target].function_node;\n    if l.unknown_stores",
            """    let function_node = l.frames[target].function_node;
    let saved_region = region_active;
    region_active = region_mode != 0 && l.discovery &&
        (region_function < 0 || function_node == region_function) &&
        (region_frame < 0 || target == region_frame);
    if l.unknown_stores""")
    replace("    let self_dirty = l.cls_self_dirty; let body_unsealed",
            "    region_active = saved_region;\n    let self_dirty = l.cls_self_dirty; let body_unsealed")

    replace("inline fn life_mark_cell_read(l: Lifetimes&, cell: i64) {",
            """inline fn life_mark_cell_read(l: Lifetimes&, cell: i64) {
    if region_recording && cell >= 0 {
        region_add(1, cell, l.cells[cell].refs as i64, if l.cells[cell].readonly { 1 } else { 0 });
    }""")
    replace("inline fn life_mark_root_read(l: Lifetimes&, root: i64) {",
            """inline fn life_mark_root_read(l: Lifetimes&, root: i64) {
    if region_recording && root >= 0 { region_add(2, root); region_root(l, root); }""")
    replace("inline fn life_note_places_read(l: Lifetimes&, places: i64) {",
            """inline fn life_note_places_read(l: Lifetimes&, places: i64) {
    if region_recording { region_add(3, places); region_places(l, places); }""")
    replace("inline fn life_note_class_storage_read(l: Lifetimes&, owner: i64, root: i64) {",
            """inline fn life_note_class_storage_read(l: Lifetimes&, owner: i64, root: i64) {
    if region_recording {
        if owner != l.frame || !l.frames[owner].active { region_invalid = true; }
        else { region_add(4, root, l.frames[owner].stored_version); }
    }""")
    replace("recursive fn life_class_query_roots(p: Program&, l: Lifetimes&, frame: i64, index: i64, query: i64, subject: i64, flag: bool) -> bool {",
            """recursive fn life_class_query_roots(p: Program&, l: Lifetimes&, frame: i64, index: i64, query: i64, subject: i64, flag: bool) -> bool {
    if region_recording { region_invalid = true; }""")
    replace("fn life_pool_places(p: Program&, l: Lifetimes&, pool: i64) -> i64 {",
            """fn life_pool_places(p: Program&, l: Lifetimes&, pool: i64) -> i64 {
    if region_recording { region_invalid = true; }""")
    replace("        else if !known { if l.discovery { l.dep_tainted",
            "        else if !known { if region_recording { region_invalid = true; } if l.discovery { l.dep_tainted")
    replace("            var item = l.sets[source].first;\n            while item >= 0 {\n                var r",
            "            if region_recording { region_result_sources(l, source); }\n"
            "            var item = l.sets[source].first;\n            while item >= 0 {\n                var r")
    path.write_text(source)


if __name__ == "__main__":
    main()
