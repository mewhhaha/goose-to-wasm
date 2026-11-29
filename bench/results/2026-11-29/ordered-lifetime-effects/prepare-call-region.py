"""Install the ordered class-call evaluator after the read-region hooks."""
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

    def within(start, end, transform):
        nonlocal source
        i = source.index(start)
        j = source.index(end, i)
        source = source[:i] + transform(source[i:j]) + source[j:]

    def one(text, before, after):
        assert text.count(before) == 1, before
        return text.replace(before, after)

    replace("fn region_integer(", Path(__file__).with_name("call-region.inc").read_text() + "\nfn region_integer(")
    replace('    region_loads = env("GOOSE_REGION_UNITS", option) && same_bytes(option, "loads");',
            '''    env("GOOSE_REGION_UNITS", option);
    region_loads = same_bytes(option, "loads");
    call_regions_start(option);''')
    replace("    region_emit();\n", "    region_emit();\n    call_regions_emit();\n")
    replace("        if region_active && !region_loads {", "        if region_active && !region_loads && !call_regions {")
    replace("struct RegionPlan {\n", "struct RegionPlan {\n    destination: i64 = 0,\n    held: i64 = -1,\n")
    replace("struct RegionAttempt {\n", "struct RegionAttempt {\n    destination: i64 = 0,\n    held: i64 = 0,\n")
    replace("kind: i64, key: i64, type_id: i64, out: LifeValue&) -> RegionAttempt {",
            "kind: i64, key: i64, type_id: i64, out: LifeValue&, destination: i64 = 0) -> RegionAttempt {")
    replace("    if kind != 0 && region_watch_root >= 0 {",
            "    if (kind == 1 || kind == 2) && region_watch_root >= 0 {")
    replace("       kind == 0 && l.sequence_path >= 0 || l.cls_act == 0", "       (kind == 0 || kind == 3) && l.sequence_path >= 0 || l.cls_act == 0")
    replace("let known = plan.kind == kind && plan.key == key && plan.type_id == type_id && plan.frame == l.frame;",
            "let known = plan.kind == kind && plan.key == key && plan.type_id == type_id && plan.frame == l.frame && plan.destination == destination;")
    replace("else if kind == 0 { region_shape(p, l, key) } else { 1 };",
            "else if kind == 0 { region_shape(p, l, key) } else if kind == 3 { call_region_shape(p, l, key) } else { 1 };")
    replace("    region_recording = true; region_invalid = false; region_current.clear();",
            """    region_recording = true; region_invalid = false; region_current.clear();
    if kind == 3 {
        call_region_callees = 0; call_region_used_held = false;
        region_add(9, l.scope, l.dest_place, l.dest_reached);
        region_add(10, l.reading_place, l.conditional, if l.omit_construct_reads { 1 } else { 0 });
    }""")
    replace("return RegionAttempt { slot: slot, known:", "return RegionAttempt { destination: destination, held: l.held_epoch, slot: slot, known:")
    replace("    let admissible = !region_invalid &&", """    let admitted_calls = if kind == 3 { call_region_callees } else { 0 };
    let admissible = !region_invalid && (kind != 3 || admitted_calls > 0 && l.held_epoch == a.held) &&""")
    replace("l.dep_callee_stack.len == a.callees &&", "l.dep_callee_stack.len == a.callees + admitted_calls &&")
    replace("    let next = RegionPlan { kind:", """    let held = if kind == 3 && call_region_used_held { a.held } else { -1 };
    let next = RegionPlan { destination: a.destination, held: held, kind:""")
    replace("fn region_guard(l: Lifetimes&, plan: const RegionPlan&) -> i64 {",
            """fn region_guard(l: Lifetimes&, plan: const RegionPlan&) -> i64 {
    if plan.held >= 0 && plan.held != l.held_epoch { return 9; }""")
    replace("            if r.contents != read.first || r.live_contents != read.second { return 6; }\n        }",
            """            if r.contents != read.first || r.live_contents != read.second { return 6; }
        } else if read.kind == 6 {
            let site = region_reads[i + 1];
            if !call_region_ready(l, read.id, read.first, read.second, site.first != 0) { return 9; }
        } else if read.kind == 9 {
            if read.id != l.scope || read.first != l.dest_place || read.second != l.dest_reached { return 9; }
        } else if read.kind == 10 {
            let omit = if l.omit_construct_reads { 1 } else { 0 };
            if read.id != l.reading_place || read.first != l.conditional || read.second != omit { return 9; }
        }""")
    replace("        else if read.kind == 4 { life_note_class_storage_read(l, l.roots[id].class_frame, id); }",
            """        else if read.kind == 4 { life_note_class_storage_read(l, l.roots[id].class_frame, id); }
        else if read.kind == 6 { call_region_fast_marks(l, read, region_reads[i + 1].id); }""")

    replace("    l.free_item = -1;\n    var i = l.items.len;",
            """    if call_regions {
        // Cached mapped return tuples survive just like frame returns.
        for plan in region_plans { life_keep_items(l, marked, pending, plan.result.tuple); }
    }
    l.free_item = -1;
    var i = l.items.len;""")

    replace("recursive fn life_call(p: Program&, l: Lifetimes&, node: i64, n: const Node&, destination: i64, selected_result: i64) -> LifeValue {",
            """recursive fn life_call(p: Program&, l: Lifetimes&, node: i64, n: const Node&, destination: i64, selected_result: i64) -> LifeValue {
    if !call_regions || !region_active || region_recording {
        return call_region_original(p, l, node, n, destination, selected_result);
    }
    var out = LIFE_EMPTY_VALUE;
    let attempt = region_begin(p, l, 3, node, selected_result, out, destination);
    if attempt.skip { return out; }
    out = call_region_original(p, l, node, n, destination, selected_result);
    region_finish(l, attempt, 3, node, selected_result, out);
    return out;
}
recursive fn call_region_original(p: Program&, l: Lifetimes&, node: i64, n: const Node&, destination: i64, selected_result: i64) -> LifeValue {""")
    def class_call(s):
        s = one(s, "        if !hit {\n            let incremental", "        if !hit {\n            call_region_reject(2);\n            let incremental")
        s = one(s, "    life_cycle_call(p, l, target, call, destination);",
                """    if call_regions && region_recording && (back_edge || l.frames[target].checked_revision != l.pass ||
       !call_region_cycle_stable(l, target)) { call_region_reject(1); }
    life_cycle_call(p, l, target, call, destination);""")
        s = one(s, """    if l.discovery && (l.island > 0 || l.frame > 0) {
        l.dep_callee_stack.push(target);""",
                """    if l.discovery && (l.island > 0 || l.frame > 0) {
        call_region_state(l, target, call);
        call_region_record(l, sig, call);
        l.dep_callee_stack.push(target);""")
        s = one(s, "        if !skip_disc && !skip_val {\n            let e0", "        if !skip_disc && !skip_val {\n            call_region_reject(3);\n            let e0")
        return one(s, "        let raw = l.frames[target].result;",
                   """        let raw = l.frames[target].result;
        if call_regions && region_recording && !region_invalid && !call_region_shallow(l, raw, target) {
            call_region_used_held = true;
        }""")
    within("recursive fn life_class_call(", "fn life_frame_is_clean(", class_call)
    replace("    let is_top_conc = lexical", """    if call_regions && region_recording { call_region_reject(1); }
    let is_top_conc = lexical""")
    replace("    if root == 0 { return; }\n    var sources = storing;",
            "    if root == 0 { return; }\n    if call_regions && region_recording { call_region_reject(3); }\n    var sources = storing;")
    for marker in ("fn life_held_own(", "fn life_typed_held("):
        i = source.index("{\n", source.index(marker)) + 2
        source = source[:i] + "    if call_regions && region_recording { call_region_used_held = true; }\n" + source[i:]
    # The static grammar stops at inert call arguments, allowing a call with
    # no class operation inside it. Such attempts take the ordinary path;
    # region_finish requires at least one executable callee ticket.
    path.write_text(source)


if __name__ == "__main__":
    main()
