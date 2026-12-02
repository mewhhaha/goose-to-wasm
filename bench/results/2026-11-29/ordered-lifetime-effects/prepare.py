"""Install the ordered storage experiment in a private copy of selfhost."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selfhost", type=Path)
    args = parser.parse_args()
    path = args.selfhost / "checker_lifetimes.goose"
    archive = Path(__file__).resolve().parents[2]
    verifier = archive / "2026-11-19/lifetime-store-delivery/tools/fingerprint.inc"
    source = path.read_text()

    def replace(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    if "import os;" not in source:
        source = "import os;\n" + source
    replace("fn check_lifetimes(", verifier.read_text() + "\nfn check_lifetimes(")
    replace("fn life_add_contents(", Path(__file__).with_name("ordered.inc").read_text() + "\nfn life_add_contents(")
    replace("""    var sources = storing; var owned = 0;
    if exact && l.class_frames > 0 { owned = life_own_reads(l, root, storing, true); if owned != 0 { sources = life_own_reads(l, root, storing, false); } }
    var kept = storing;
    if l.class_frames > 0 && storing != 0 && l.roots[root].frame <= 0 && l.roots[root].class_frame < 0 && l.roots[root].depth == 0 {
        kept = life_lasting(l, kept);
        if life_has_class(l, kept) { if l.island > 0 { kept = life_keep_outside(l, kept); } else { kept = life_strip(l, kept); } }
    }
    let next = life_join(l, l.roots[root].contents, kept);""", """    var sources = storing; var owned = 0; var kept = storing; var next = 0;
    if ordered_mode != 0 && l.discovery && l.island > 0 && storing != 0 &&
       (l.roots[root].frame > 0 || l.roots[root].class_frame >= 0) {
        let transfer = ordered_store(l, root, storing, exact);
        sources = transfer.remaining as i64;
        owned = transfer.own as i64;
        next = transfer.after as i64;
    } else {
        if exact && l.class_frames > 0 { owned = life_own_reads(l, root, storing, true); if owned != 0 { sources = life_own_reads(l, root, storing, false); } }
        if l.class_frames > 0 && storing != 0 && l.roots[root].frame <= 0 && l.roots[root].class_frame < 0 && l.roots[root].depth == 0 {
            kept = life_lasting(l, kept);
            if life_has_class(l, kept) { if l.island > 0 { kept = life_keep_outside(l, kept); } else { kept = life_strip(l, kept); } }
        }
        next = life_join(l, l.roots[root].contents, kept);
    }
    if ordered_trace_frame >= 0 { ordered_event(l, 'T', root, storing, next); }""")
    replace("inline fn life_mark_root_read(l: Lifetimes&, root: i64) {", """inline fn life_mark_root_read(l: Lifetimes&, root: i64) {
    if ordered_trace_frame >= 0 { ordered_event(l, 'R', root, l.roots[root].contents, l.roots[root].live_contents); }""")
    replace("        let need_self = l.cls_act > 0 && !l.cls_self_dirty;", """        if ordered_trace_frame >= 0 && l.island == ordered_trace_frame {
            var read = l.sets[places].first;
            while read >= 0 {
                let root = l.alts[read].root as i64;
                ordered_event(l, 'R', root, l.roots[root].contents, l.roots[root].live_contents);
                read = l.alts[read].next;
            }
        }
        let need_self = l.cls_act > 0 && !l.cls_self_dirty;""")
    replace("inline fn life_note_class_storage_read(l: Lifetimes&, owner: i64, root: i64) {", """inline fn life_note_class_storage_read(l: Lifetimes&, owner: i64, root: i64) {
    if ordered_trace_frame >= 0 { ordered_event(l, 'A', root, l.roots[root].stored, l.frames[owner].stored_version); }""")
    replace("fn life_set_contents(l: Lifetimes&, root: i64, contents: i64) {", """fn life_set_contents(l: Lifetimes&, root: i64, contents: i64) {
    if ordered_trace_frame >= 0 { ordered_event(l, 'W', root, l.roots[root].contents, contents); }""")
    replace("            l.roots[root].stored = held; l.revision += 1;", """            if ordered_trace_frame >= 0 { ordered_event(l, 'S', root, l.roots[root].stored, held); }
            l.roots[root].stored = held; l.revision += 1;""")
    replace("    l.cls_self_dirty = false; l.chk_saw_unsealed = false;",
            "    if ordered_trace_frame >= 0 { ordered_event(l, 'B', target, function_node, l.revision); }\n"
            "    l.cls_self_dirty = false; l.chk_saw_unsealed = false;")
    replace("    let self_dirty = l.cls_self_dirty; let body_unsealed = l.chk_saw_unsealed;",
            "    if ordered_trace_frame >= 0 { ordered_event(l, 'E', target, function_node, l.revision); }\n"
            "    let self_dirty = l.cls_self_dirty; let body_unsealed = l.chk_saw_unsealed;")
    replace("fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {",
            "fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {\n    ordered_cache.clear();")
    source = source.replace("l.frames.len > LIFE_CONCRETE_FRAMES", "l.frames.len > ordered_limit")
    replace("    var scope_ranges", "    ordered_start();\n    var scope_ranges")
    replace("    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1;",
            '    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1;\n'
            '        if ordered_fingerprints { dbg_fingerprint(p, l, "begin"); }')
    replace("    l.settled_global_epoch = l.global_epoch; l.settled_global_refs",
            '    if ordered_fingerprints { dbg_fingerprint(p, l, "discovered"); }\n'
            '    l.settled_global_epoch = l.global_epoch; l.settled_global_refs')
    replace("    if l.isl.hits > 0 { life_isl_collect_global_shrinks",
            '    if ordered_fingerprints { dbg_fingerprint(p, l, "validated"); }\n'
            '    ordered_emit();\n    if l.isl.hits > 0 { life_isl_collect_global_shrinks')
    replace("        life_export_provenance(p, l);\n        if l.isl.enabled {",
            "        life_export_provenance(p, l);\n        if ordered_fingerprints { dbg_proofs(p); }\n        if l.isl.enabled {")
    path.write_text(source)


if __name__ == "__main__":
    main()
