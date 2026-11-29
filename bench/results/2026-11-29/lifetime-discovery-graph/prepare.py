"""Install the discovery-graph experiment in a private compiler source tree."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("selfhost", type=Path)
parser.add_argument("--fingerprint-helper", required=True, type=Path)
args = parser.parse_args()
path = args.selfhost / "checker_lifetimes.goose"
source = path.read_text()

def replace_range(signature, transform):
    global source
    start = source.index(signature)
    end = source.index("\n}", start)
    source = source[:start] + transform(source[start:end]) + source[end:]

def one(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)

if "import os;" not in source:
    source = "import os;\n" + source
source = one(source, "fn check_lifetimes(", args.fingerprint_helper.read_text() + "\nfn check_lifetimes(")
source = one(source, "fn life_contents_plain(l: Lifetimes&, places: i64) -> i64 {",
             Path(__file__).with_name("graph.inc").read_text() + "\nfn life_contents_plain(l: Lifetimes&, places: i64) -> i64 {")
replace_range("fn life_contents_plain(", lambda s: one(s, "    if l.sets[places].count == 1 {", '''    let proposed = graph_read(l, places);
    if graph_mode == 3 && proposed >= 0 { return proposed; }
    let expected = life_contents_plain_reference(l, places, first);
    if graph_mode == 2 && proposed >= 0 {
        graph_counts[11] += 1;
        if !life_equal(l, expected, proposed) { graph_counts[12] += 1; }
    }
    return expected;
}
fn life_contents_plain_reference(l: Lifetimes&, places: i64, first: i64) -> i64 {
    if l.sets[places].count == 1 {'''))
replace_range("fn life_set_contents(", lambda s: one(s, "    if l.roots[root].contents != contents {", '''    if graph_mode > 0 && l.discovery { graph_store(l, root, l.roots[root].contents != contents); }
    if l.roots[root].contents != contents {'''))
replace_range("fn life_typed_held(", lambda s: one(s, "    let held = life_held(p, l, set);", '''    if graph_mode > 0 { graph_typed += 1; }
    let held = life_held(p, l, set);
    if graph_mode > 0 { graph_typed -= 1; }'''))
def clean(text):
    text = one(text, "if f.dep_dirty_pass == l.pass || !f.dep_valid || f.active ||", "if f.dep_dirty_pass == l.pass || !f.dep_valid || f.active { graph_reason(1); ok = false; break; }\n        if")
    text = one(text, '            ok = false; break;\n', '            graph_reason(2); ok = false; break;\n')
    text = one(text, 'as i64) { ok = false; break; }', 'as i64) { graph_reason(3, groot, stamp); ok = false; break; }')
    text = one(text, 'l.root_stamps[root] > stamp { ok = false; break; }', 'l.root_stamps[root] > stamp { graph_reason(4, root, stamp); ok = false; break; }')
    return one(text, 'l.dep_callee_stamps[i] { ok = false; break; }', 'l.dep_callee_stamps[i] { graph_reason(5); ok = false; break; }')
replace_range("fn life_class_frame_is_clean(", clean)
replace_range("recursive fn life_class_call(", lambda s: one(s, "    var evaluate = !back_edge;", "    graph_reason(0);\n    var evaluate = !back_edge;"))
def class_eval(text):
    text = one(text, "    let function_node = ", '''    var graph_start_ns = 0; var graph_callee_ns = 0; var graph_start_pass = 0;
    var graph_previous_stamp = 0; var cause = 0; var cause_root = -1; var cause_writer = -1;
    if graph_mode == 1 {
        graph_start_ns = clock_ns(); graph_callee_ns = graph_child_ns; graph_child_ns = 0;
        cause = graph_cause; cause_root = graph_cause_root; cause_writer = graph_cause_writer;
        if !l.discovery { cause = 8; }
        else if !l.frames[target].discovered { cause = 7; }
        else if cause == 0 && !l.frames[target].dep_valid { cause = 1; }
        graph_reason(0);
        graph_start_pass = l.pass; graph_previous_stamp = l.frames[target].dep_change_stamp;
    }
    let function_node = ''')
    return text + '''
    if graph_mode == 1 {
        let elapsed = clock_ns() - graph_start_ns;
        graph_evals.push(GraphEval { passn: graph_start_pass, function_node: function_node, frame: target,
            cause: cause, root: cause_root, writer: cause_writer, ns: elapsed - graph_child_ns,
            changed: l.frames[target].dep_change_stamp != graph_previous_stamp });
        graph_child_ns = graph_callee_ns + clock_ns() - graph_start_ns;
    }
'''
replace_range("recursive fn life_class_eval(", class_eval)
source = source.replace("l.frames.len > LIFE_CONCRETE_FRAMES", "l.frames.len > graph_limit")
source = one(source, "fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {",
             "fn life_reclaim_alts(l: Lifetimes&, standalone: const LifeStandalone[:]) {\n    if graph_mode >= 2 { graph_clear(); }")
replace_range("fn life_check_attempt(", lambda s: one(s, "    var scope_ranges", "    graph_start();\n    var scope_ranges"))
source = one(source, "    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1;",
             '    var reclaim_at: i64 = 28000000;\n    loop {\n        l.pass += 1;\n        if graph_fingerprints { dbg_fingerprint(p, l, "begin"); }')
source = one(source, "    l.settled_global_epoch = l.global_epoch; l.settled_global_refs",
             '    if graph_fingerprints { dbg_fingerprint(p, l, "discovered"); }\n    l.settled_global_epoch = l.global_epoch; l.settled_global_refs')
source = one(source, "    if l.isl.hits > 0 { life_isl_collect_global_shrinks",
             '    if graph_fingerprints { dbg_fingerprint(p, l, "validated"); }\n    graph_emit();\n    if l.isl.hits > 0 { life_isl_collect_global_shrinks')
source = one(source, "        life_export_provenance(p, l);\n        if l.isl.enabled {",
             "        life_export_provenance(p, l);\n        if graph_fingerprints { dbg_proofs(p); }\n        if l.isl.enabled {")
path.write_text(source)
