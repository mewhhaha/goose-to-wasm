"""Keep only escaping checker work lists at a function return."""
from pathlib import Path

p = Path("selfhost/checker.goose")
source = p.read_text()


def once(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {"
once(anchor, """var check_reclaim_work: bool = false;
var check_reclaimed_integers: i64 = 0;
var check_reclaimed_bindings: i64 = 0;
var check_reclaim_skipped_integers: i64 = 0;
var check_reclaim_skipped_bindings: i64 = 0;

fn check_reclaim_list(c: Checker&, list: CheckList, floor: i64) {
    if list.last >= 0 && c.integer_work[list.last].next >= floor {
        c.integer_work[list.last].next = -1;
    }
}
fn check_reclaim_integer_work(c: Checker&, floor: i64) -> bool {
    if c.type_chain >= floor || c.pointees.len > 0 ||
       c.implicit_types.last >= floor || c.defers.last >= floor ||
       c.defer_mentions.last >= floor || c.default_fields.last >= floor { return false; }
    for i in 0..c.loop_count { if c.loop_stack[i].values.last >= floor { return false; } }

    // A nested default can append to a saved outer list whose tail survives.
    // Restore the live tail before reusing any of the reclaimed positions.
    check_reclaim_list(c, c.default_fields, floor);
    for i in 0..c.loop_count { check_reclaim_list(c, c.loop_stack[i].values, floor); }
    let removed = c.integer_work.len - floor;
    c.integer_work.pop_n(removed);
    c.list_first = -1; c.list_other_first = -1;
    check_reclaimed_integers += removed;
    return true;
}
fn check_reclaim_function_work(c: Checker&, integer_floor: i64, binding_floor: i64, context_floor: i64) {
    if c.integer_work.len > integer_floor && !check_reclaim_integer_work(c, integer_floor) {
        check_reclaim_skipped_integers += 1;
    }
    if c.binding_work.len > binding_floor {
        // The specialization records keep copies. Contextual float records
        // can still hold links into binding_work after their callee returns.
        if c.contextual_floats.len == context_floor {
            let removed = c.binding_work.len - binding_floor;
            c.binding_work.pop_n(removed);
            check_reclaimed_bindings += removed;
        } else { check_reclaim_skipped_bindings += 1; }
    }
}

""" + anchor)
once("    check_function_syntax(p, c, function_node);\n    let mark = check_flow_mark(c);",
     """    check_function_syntax(p, c, function_node);
    let reclaim_ints = c.integer_work.len;
    let reclaim_binds = c.binding_work.len;
    let reclaim_contexts = c.contextual_floats.len;
    let mark = check_flow_mark(c);""")
once("    c.literal_comparison = saved_comparison; c.default_body = saved_default_body;\n    if c.batch_deferred > 0",
     """    c.literal_comparison = saved_comparison; c.default_body = saved_default_body;
    if check_reclaim_work { check_reclaim_function_work(c, reclaim_ints, reclaim_binds, reclaim_contexts); }
    if c.batch_deferred > 0""")
once("    if p.types.len == 0 { initialize_types(p); }\n    for i in TYPE_I8..TYPE_STRING {",
     """    var reclaim_setting: u8[>..] = [];
    check_reclaim_work = env("GOOSE_RECLAIM_CHECK_WORK", reclaim_setting);
    check_reclaimed_integers = 0; check_reclaimed_bindings = 0;
    check_reclaim_skipped_integers = 0; check_reclaim_skipped_bindings = 0;
    if p.types.len == 0 { initialize_types(p); }
    for i in TYPE_I8..TYPE_STRING {""")
once("    check_defers(p, c);\n    var pending_arrays",
     """    check_defers(p, c);
    var reclaim_stats: u8[>..] = [];
    if env("GOOSE_RECLAIM_CHECK_STATS", reclaim_stats) {
        reclaim_stats.clear();
        reclaim_stats.format("CHECK_SCRATCH ", c.integer_work.len, " ", c.binding_work.len, " ",
            check_reclaimed_integers, " ", check_reclaimed_bindings, " ",
            check_reclaim_skipped_integers, " ", check_reclaim_skipped_bindings, "\\n");
        write_stderr(reclaim_stats);
    }
    var pending_arrays""")
p.write_text(source)
