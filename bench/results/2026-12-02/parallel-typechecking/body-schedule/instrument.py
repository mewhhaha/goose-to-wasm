#!/usr/bin/env python3
"""Extend the exclusive checker trace with body and call release points."""
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
runpy.run_path(str(HERE / "../../../2026-11-30/parallel-typechecking/continuations/trace-regions.py"))
path = Path("selfhost/checker.goose")
source = path.read_text()


def once(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


once("struct CheckCostRegion { owner: i64 = -1, node: i64 = -1, phase: i64 = -1 }",
     "struct CheckCostRegion { owner: i64 = -1, node: i64 = -1, phase: i64 = -1, body: i64 = -1 }")
once("var cost_region_samples: CheckCostSample[>..] = [];",
     """var cost_region_samples: CheckCostSample[>..] = [];
struct CheckScheduleMark {
    at: i64, kind: i64, body: i64, parent: i64 = -1, function_node: i64 = -1, prepared: i64 = 0,
}
struct CheckScheduleCall { first: i64, last: i64, body: i64, node: i64, target: i64, plain: bool }
var cost_schedule_marks: CheckScheduleMark[>..] = [];
var cost_schedule_calls: CheckScheduleCall[>..] = [];
var cost_schedule_body: i64 = -1;
var cost_schedule_count: i64 = 0;
var cost_schedule_prepared: bool[>..] = [];
fn cost_schedule_headers(p: Program&, c: Checker&, declarations: i64) {
    cost_schedule_marks.push(CheckScheduleMark { at: cost_region_samples.len, kind: 0, body: -1 });
    cost_schedule_prepared.resize(p.nodes.len, false);
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.owner >= 0 || s.node < 0 || s.scope < 0 ||
           s.scope != 0 && c.scopes[s.scope].namespace_node < 0 { continue; }
        let n: const Node& = p.nodes[s.node];
        if n.kind != N_FUNCTION || n.type_id < 0 || n.right < 0 || p.types[n.type_id].element < 0 ||
           (n.flags & (F_GENERIC | F_CHECKED | F_DEFAULT | F_NONLOCAL)) != 0 { continue; }
        cost_schedule_prepared[s.node] = true;
    }
}
fn cost_schedule_emit() {
    var lines: u8[>..] = [];
    for r in cost_schedule_marks {
        lines.append("CHECK_MARK "); lines.format(r.at); lines.push(32); lines.format(r.kind);
        lines.push(32); lines.format(r.body); lines.push(32); lines.format(r.parent);
        lines.push(32); lines.format(r.function_node); lines.push(32); lines.format(r.prepared); lines.push(10);
    }
    for r in cost_schedule_calls {
        lines.append("CHECK_READY_CALL "); lines.format(r.first); lines.push(32); lines.format(r.last);
        lines.push(32); lines.format(r.body); lines.push(32); lines.format(r.node); lines.push(32); lines.format(r.target);
        lines.push(32); lines.format(if r.plain { 1 } else { 0 }); lines.push(10);
    }
    write_stderr(lines);
}""")
once("output.format(row.ns); output.push(10);",
     "output.format(row.ns); output.push(32); output.format(row.region.body); output.push(10);")
once("owner: c.function_node, node: node, phase: 1",
     "owner: c.function_node, node: node, phase: 1, body: cost_schedule_body")
once("    if measured { cost_region_phase(2); }",
     """    var selection_start = -1;
    var selection_bodies = 0; var selection_types = 0; var selection_specs = 0;
    var selection_effects = 0; var selection_diags = 0; var selection_warnings = 0;
    if measured {
        cost_region_phase(2);
        selection_start = cost_region_samples.len; selection_bodies = cost_schedule_count;
        selection_types = p.types.len; selection_specs = c.specializations.len;
        selection_effects = c.effects.len; selection_diags = p.diagnostics.len; selection_warnings = p.warnings.len;
    }""")
once("    check_apply_call_effects(p, c, node, function_node, args);\n    if (p.nodes[function_node].flags & F_DIVERGES)",
     """    check_apply_call_effects(p, c, node, function_node, args);
    if measured && selection_start >= 0 && selection_bodies == cost_schedule_count &&
       selection_types == p.types.len && selection_specs == c.specializations.len &&
       selection_effects == c.effects.len && selection_diags == p.diagnostics.len && selection_warnings == p.warnings.len {
        let plain = candidates.count == 1 && best_bindings.count == 0 && !via_value &&
            !contextual.hof && !contextual.converting && contextual.written == args.count;
        cost_schedule_calls.push(CheckScheduleCall { first: selection_start, last: cost_region_samples.len,
            body: cost_schedule_body, node: node, target: function_node, plain: plain });
    }
    if (p.nodes[function_node].flags & F_DIVERGES)""")
once("""    var prior_region = CheckCostRegion {};
    if cost_region_enabled {
        prior_region = cost_region_exchange(CheckCostRegion { owner: function_node, node: function_node, phase: 0 });
    }
    defer { if cost_region_enabled { cost_region_exchange(prior_region); } }""",
     """    var prior_region = CheckCostRegion {};
    let parent_body = cost_schedule_body;
    if cost_region_enabled {
        cost_schedule_body = cost_schedule_count; cost_schedule_count += 1;
        prior_region = cost_region_exchange(CheckCostRegion { owner: function_node, node: function_node,
            phase: 0, body: cost_schedule_body });
        let prepared = function_node < cost_schedule_prepared.len && cost_schedule_prepared[function_node];
        cost_schedule_marks.push(CheckScheduleMark { at: cost_region_samples.len, kind: 1,
            body: cost_schedule_body, parent: parent_body, function_node: function_node, prepared: if prepared { 1 } else { 0 } });
        cost_region_began = clock_ns();
    }
    defer {
        if cost_region_enabled {
            cost_region_exchange(prior_region);
            cost_schedule_marks.push(CheckScheduleMark { at: cost_region_samples.len, kind: 2, body: cost_schedule_body });
            cost_schedule_body = parent_body; cost_region_began = clock_ns();
        }
    }""")
once("    check_body_batch_start(p, c, declarations, true);",
     """    if cost_region_enabled { cost_schedule_headers(p, c, declarations); }
    check_body_batch_start(p, c, declarations, true);""")
once("    if cost_region_enabled { cost_region_emit(); }",
     "    if cost_region_enabled { cost_region_emit(); cost_schedule_emit(); }")
once("    cost_region_samples.clear(); cost_region = CheckCostRegion {};",
     """    cost_region_samples.clear(); cost_region = CheckCostRegion {};
    cost_schedule_marks.clear(); cost_schedule_calls.clear(); cost_schedule_prepared.clear();
    cost_schedule_count = 0; cost_schedule_body = -1;""")
path.write_text(source)
