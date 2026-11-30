"""Record the ordinary checker's known call interface and exclusive call costs."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("var cost_region_samples: CheckCostSample[>..] = [];",
"""var cost_region_samples: CheckCostSample[>..] = [];
struct CheckCallSample {
    owner: i32, node: i32, target: i32, args: i32, flags: i64, target_flags: i64,
    result: i32, name_kind: i32, candidates: i32, types: i32, first_kind: i32,
    all_exact: bool, shaped: bool,
}
var cost_call_samples: CheckCallSample[>..] = [];
fn cost_call_emit() {
    var rows: u8[>..] = [];
    for r in cost_call_samples {
        rows.append("CHECK_CALL "); rows.format(r.owner); rows.push(32); rows.format(r.node); rows.push(32);
        rows.format(r.target); rows.push(32); rows.format(r.args); rows.push(32);
        rows.format(r.flags); rows.push(32); rows.format(r.target_flags); rows.push(32);
        rows.format(r.result); rows.push(32); rows.format(r.name_kind); rows.push(32); rows.format(r.candidates); rows.push(32);
        rows.format(r.types); rows.push(32); rows.format(r.first_kind); rows.push(32);
        rows.format(if r.all_exact { 1 } else { 0 }); rows.push(32);
        rows.format(if r.shaped { 1 } else { 0 }); rows.push(10);
    }
    write_stderr(rows);
}""")
replace("    let choice = check_choose_call(p, c, callee_node, args, candidates, false);\n    var best = choice.symbol;",
"""    let prepare_count = c.specializations.len;
    let source_kind = if member { N_MEMBER } else { callee_kind as i64 };
    let candidate_flags = if candidates.count == 1 { p.nodes[p.symbols[c.integer_work[candidates.first].value].node].flags } else { 0 };
    let choice = check_choose_call(p, c, callee_node, args, candidates, false);
    var best = choice.symbol;""")
replace("    best = check_specialize_function(p, c, original, best_bindings, n_tok);",
"""    if measured {
        let fnnode: const Node& = p.nodes[original];
        var formal = fnnode.first; var item = args.first;
        var exact = true; var shaped = fnnode.third < 0 && best_bindings.count == 0;
        var first_kind = -1;
        if item >= 0 { first_kind = p.nodes[c.integer_work[item].value].kind; }
        while formal >= 0 && item >= 0 {
            let actual = c.integer_work[item].value; let ty = p.nodes[formal].type_id;
            if ty != p.nodes[actual].type_id { exact = false; }
            if p.nodes[formal].right >= 0 || (p.symbols[p.nodes[formal].symbol].flags & S_LITERAL) != 0 { shaped = false; }
            formal = p.nodes[formal].next; item = c.integer_work[item].next;
        }
        exact = exact && formal < 0 && item < 0;
        let typ = p.symbols[best].type_id;
        let result = if typ >= 0 { p.types[typ].element } else { -1 };
        var shape_flags = n_flags;
        if via_value { shape_flags |= 1; }
        if (candidate_flags & F_CHECKED) != 0 { shape_flags |= 2; }
        if (candidate_flags & F_GENERIC) != 0 { shape_flags |= 4; }
        if c.specializations.len != prepare_count { shape_flags |= 8; }
        if !member && check_body_simple_name(p.nodes[callee_node]) { shape_flags |= 16; }
        if p.symbols[best].owner < 0 && node_origin(p, original) < 0 { shape_flags |= 32; }
        cost_call_samples.push(CheckCallSample { owner: c.function_node as i32, node: node as i32,
            target: original as i32, args: args.count as i32, flags: shape_flags, target_flags: fnnode.flags,
            result: result as i32, name_kind: source_kind as i32, candidates: candidates.count as i32,
            types: p.types.len as i32, first_kind: first_kind as i32, all_exact: exact, shaped: shaped });
    }
    best = check_specialize_function(p, c, original, best_bindings, n_tok);""")
replace("    if cost_region_enabled { cost_region_emit(); }",
        "    if cost_region_enabled { cost_region_emit(); cost_call_emit(); }")
path.write_text(source)
