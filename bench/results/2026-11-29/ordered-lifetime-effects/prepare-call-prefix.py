"""Use a recorded argument and class map with the normal class-call suffix."""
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

    replace("fn region_integer(", Path(__file__).with_name("prepared-region.inc").read_text() + "\nfn region_integer(")
    replace('call_regions = same_bytes(units, "calls");',
            'call_regions = same_bytes(units, "calls") || same_bytes(units, "prepared");\n    prepared_start(units);')
    replace("    call_regions_emit();\n", "    call_regions_emit();\n    prepared_emit();\n")
    replace("    region_reads.clear(); region_plans.clear();\n    var marked:",
            "    region_reads.clear(); region_plans.clear();\n"
            "    prepared_maps.clear(); prepared_depths.clear(); prepared_slots.clear();\n    var marked:")
    replace("    let saved_region = region_active;\n", """    let saved_region = region_active;
    let suspended_region = call_regions && region_recording;
    if suspended_region { region_recording = false; }
""")
    replace("    region_active = saved_region;\n", """    region_active = saved_region;
    if suspended_region { region_recording = true; region_invalid = true; }
""")
    replace("inline fn life_push_dep_root(l: Lifetimes&, r: i64) {",
            "inline fn life_push_dep_root(l: Lifetimes&, r: i64) {\n    call_region_reject(2);")
    replace("       (kind == 0 || kind == 3) && l.sequence_path >= 0 || l.cls_act == 0",
            "       (kind == 0 || kind >= 3) && l.sequence_path >= 0 || kind >= 3 && l.isl.enabled || l.cls_act == 0")
    replace("        if watch { region_sites[(kind - 1) * 3 + 1] += 1; }\n        return RegionAttempt {};\n    }\n"
            "    if region_plans.len == 0 { region_plans.resize(2048, RegionPlan {}); }",
            "        if watch { region_sites[(kind - 1) * 3 + 1] += 1; }\n        return RegionAttempt {};\n    }\n"
            "    if region_plans.len == 0 { region_plans.resize(if kind >= 3 { call_region_slots } else { 2048 }, RegionPlan {}); }")
    replace("    if !admissible || region_reads.len >= 262144 {",
            "    let limit = if kind >= 3 { call_region_read_limit } else { 262144 };\n"
            "    if !admissible || region_reads.len >= limit {")
    replace("else if kind == 3 { call_region_shape(p, l, key) } else { 1 };",
            "else if kind >= 3 { call_region_shape(p, l, key) } else { 1 };")
    replace("    let failed = if known { region_guard(l, plan) } else { -1 };",
            """    let failed = if !known { -1 } else if kind == 4 && !prepared_ready(l, slot) { 9 } else { region_guard(l, plan) };""")
    replace("            return RegionAttempt { skip: true };", "            return RegionAttempt { slot: slot, skip: true };")
    replace("    if kind == 3 {\n        call_region_callees", "    if kind >= 3 {\n        call_region_callees")
    replace("(kind != 3 || admitted_calls > 0 && l.held_epoch == a.held)",
            "(kind < 3 || l.held_epoch == a.held && (kind == 4 || admitted_calls > 0))")
    replace("let held = if kind == 3 && call_region_used_held", "let held = if kind >= 3 && call_region_used_held")
    replace("    let attempt = region_begin(p, l, 3, node, selected_result, out, destination);\n    if attempt.skip { return out; }",
            """    let kind = if prepared_regions { 4 } else { 3 };
    let attempt = region_begin(p, l, kind, node, selected_result, out, destination);
    if attempt.skip {
        if prepared_regions { return prepared_invoke(p, l, attempt.slot, node, n, selected_result); }
        return out;
    }
    if prepared_regions && attempt.slot >= 0 {
        prepared_node = node; prepared_frame = l.frame; prepared_attempt = attempt;
    }""")
    replace("    region_finish(l, attempt, 3, node, selected_result, out);",
            """    if prepared_regions {
        if attempt.slot >= 0 && region_recording {
            prepared_node = -1;
            region_invalid = true;
            region_finish(l, attempt, kind, node, selected_result, LIFE_EMPTY_VALUE);
        }
    } else { region_finish(l, attempt, kind, node, selected_result, out); }""")
    replace("    let sig = life_call_sig(l, target, c.sets, back_edge);\n",
            """    let sig = life_call_sig(l, target, c.sets, back_edge);
    prepared_capture(l, call, sig, destination, selected_result, c, was_new || back_edge || unkeyed_back || depth_count != c.depth_count);
    return life_class_enter(p, l, function_node, call, destination, selected_result,
                            c, target, depth_count, unkeyed_back, was_new, back_edge, sig);
}
recursive fn life_class_enter(p: Program&, l: Lifetimes&, function_node: i64, call: i64, destination: i64, selected_result: i64,
                              c: LifeClasses, target: i64, depth_count: i64, unkeyed_back: bool, was_new: bool, back_edge: bool, sig: i64) -> LifeValue {
    let is_prepared = prepared_regions && prepared_origin == l.frame && prepared_site == call;
""")
    replace("            call_region_reject(2);\n            let incremental",
            "            if is_prepared { prepared_counts[2] += 1; }\n            call_region_reject(2);\n            let incremental")
    replace("    if evaluate { life_class_eval(p, l, target, c.sets); }",
            "    if evaluate { if is_prepared { prepared_counts[3] += 1; } life_class_eval(p, l, target, c.sets); }")
    replace("            call_region_reject(3);\n            let e0",
            "            if is_prepared { prepared_counts[4] += 1; }\n            call_region_reject(3);\n            let e0")

    first=source.index("            if n.type_id >= 0 && life_tf_is_ref(p, l, n.type_id) && symbol.node >= 0 {", source.index("recursive fn call_region_original("))
    middle=source.index("        if out.self_pools != 0", first)
    end=source.index("    if (builtin == 16 || builtin == 9)", middle)
    readonly = source[first:middle].rsplit("        }", 1)[0].replace("symbol.node", "fn_node")
    readonly = "\n".join(line[4:] for line in readonly.splitlines()) + "\n"
    suffix = source[middle:end].rsplit("    }", 1)[0]
    suffix = "\n".join(line[4:] for line in suffix.splitlines()) + "\n"
    source=source[:first]+"""        }
        return call_region_return(p, l, node, n, place, holds, out);
    }
"""+source[end:]
    replace("recursive fn call_region_original(", """fn call_region_return(p: Program&, l: Lifetimes&, node: i64, n: const Node&, place: i64, holds: i64, value: LifeValue) -> LifeValue {
    var out = value;
    if (n.flags & F_DISPATCH) == 0 {
        let fn_node = p.symbols[n.symbol].node;
"""+readonly+"""    }
"""+suffix+"""}

recursive fn call_region_original(""")
    # The first call supplies the mapping checkpoint. A nested call in
    # an argument would require a separate preparation/effect boundary.
    replace("    if n.kind == N_CALL && n.symbol >= 0 && (n.flags & F_DISPATCH) == 0 {",
            """    if n.kind == N_CALL && n.symbol >= 0 && (n.flags & F_DISPATCH) == 0 {
        if prepared_regions && budget != 47 && (l.node_flags[at] & NF_FN_INERT) == 0 { return false; }""")
    path.write_text(source)


if __name__ == "__main__":
    main()
