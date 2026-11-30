"""Pass an ordered callee's checker state to the native scratch probe."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()
anchor = "recursive fn check_call(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {"
assert source.count(anchor) == 1
source = source.replace(anchor, """var check_delta_probe: bool = false;
extern fn gt_delta_begin_marker(a: i64, b: i64, node: i64, target: i64) -> i64;
extern fn gt_delta_end_marker(a: i64, b: i64, mode: i64, node: i64, target: i64);
recursive fn gt_delta_begin(p: Program&, c: Checker&, node: i64, target: i64) -> i64 {
    return gt_delta_begin_marker(p.nodes.len, c.scopes.len, node, target);
}
recursive fn gt_delta_end(p: Program&, c: Checker&, mode: i64, node: i64, target: i64) {
    gt_delta_end_marker(p.nodes.len, c.scopes.len, mode, node, target);
}
""" + anchor)
anchor = """    if lib_inst { push_instantiation(p, function_node, n_tok); }
    check_function(p, c, function_node);
    if lib_inst { pop_instantiation(p); }"""
assert source.count(anchor) == 1
source = source.replace(anchor, """    if lib_inst { push_instantiation(p, function_node, n_tok); }
    var delta = 0;
    if check_delta_probe && (p.nodes[function_node].flags & (F_CHECKED | F_GENERIC)) == 0 &&
       p.nodes[function_node].right >= 0 {
        delta = gt_delta_begin(p, c, node, function_node);
    }
    if delta >= 0 { check_function(p, c, function_node); }
    if delta > 0 { gt_delta_end(p, c, delta, node, function_node); }
    if lib_inst { pop_instantiation(p); }""")
anchor = "    c.initializing_globals = false;\n    check_prepare_fields(p, c, declarations);"
assert source.count(anchor) == 1
source = source.replace(anchor, """    c.initializing_globals = false;
    var delta_option: u8[>..] = [];
    check_delta_probe = env("GOOSE_DELTA_CALLS", delta_option);
    check_prepare_fields(p, c, declarations);""")
path.write_text(source)
