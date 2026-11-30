"""Trace who owns allocated checker rows in the overlapping windows."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


anchor = "recursive fn check_specialize_function(p: Program&, c: Checker&, original: i64, bindings: CheckList&, token: i64) -> i64 {"
replace(anchor, """extern fn gt_owner_active() -> bool;
extern fn gt_owner_event(event: i64, function_node: i64, token: i64,
                         nodes: i64, types: i64, symbols: i64, scopes: i64, tokens: i64,
                         text: i64, effects: i64, frames: i64, specs: i64, bindings: i64, operations: i64);
fn check_owner_event(p: Program&, c: Checker&, event: i64, function_node: i64) {
    gt_owner_event(event, function_node, p.nodes[function_node].token,
                   p.nodes.len, p.types.len, p.symbols.len, c.scopes.len, p.tokens.len, p.text.len,
                   c.effects.len, c.need_frames.len, c.specializations.len, c.bindings.len, c.operation_functions.len);
}
""" + anchor)
anchor = "    c.inference_depth += 1;\n    let saved_syntax"
replace(anchor, """    let trace_clone = gt_owner_active();
    if trace_clone { check_owner_event(p, c, 3, original); }
""" + anchor)
anchor = "    c.scope = saved; c.inference_depth -= 1;\n    return symbol;"
replace(anchor, """    if trace_clone { check_owner_event(p, c, 4, copy); }
""" + anchor)
anchor = """recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {
    if function_node < 0 { return; }"""
replace(anchor, anchor + """
    let trace_body = gt_owner_active() && (p.nodes[function_node].flags & (F_CHECKED | F_GENERIC)) == 0;
    if trace_body { check_owner_event(p, c, 1, function_node); }
    defer { if trace_body { check_owner_event(p, c, 2, function_node); } }""")
anchor = """    if function_node < 0 {
        function_node = operation_function(p, left_formal, right_formal, result_type, op, original.token);"""
replace(anchor, """    if function_node < 0 {
        let trace_operation = gt_owner_active();
        if trace_operation { check_owner_event(p, c, 5, node); }
        function_node = operation_function(p, left_formal, right_formal, result_type, op, original.token);""")
anchor = """        let saved_function = c.function_node; c.function_node = -1; check_declare(p, c, function_node, 0); c.function_node = saved_function;
    }
    let callee = operation_ident"""
replace(anchor, """        let saved_function = c.function_node; c.function_node = -1; check_declare(p, c, function_node, 0); c.function_node = saved_function;
        if trace_operation { check_owner_event(p, c, 6, function_node); }
    }
    let callee = operation_ident""")
path.write_text(source)

path = Path("lookahead.py")
source = path.read_text()
anchor = 'source = source[:start] + Path("peer.c").read_text() + "\\n" + source[start:]'
replace(anchor, anchor + """
source = source.replace("/* A child evaluates a real future callee",
                        Path("owner.c").read_text() + "\\n/* A child evaluates a real future callee")
source = source.replace("            delta_child = 1;",
                        "            delta_child = 1;\\n            owner_enter('W');")
source = source.replace("        look_check(base, p, c, target, check, &look_state.predecessor);",
                        "        owner_enter('P');\\n        look_check(base, p, c, target, check, &look_state.predecessor);")
source = source.replace("        look_check(base, p, c, target, check, &look_state.serial);",
                        "        owner_enter('S');\\n        look_check(base, p, c, target, check, &look_state.serial);\\n        owner_stop();")
""")
# The inherited delta/lease code has other delta_child writes. Scope the marker
# to the chosen worker in lookahead.
replace('source = source.replace("            delta_child = 1;",\n                        "            delta_child = 1;\\n            owner_enter(\'W\');")',
        '''point = "            look_check(base, p, c, look_state.callee, check, look_state.result);"
assert source.count(point) == 1
source = source.replace(point, "            owner_enter('W');\\n" + point)''')
path.write_text(source)
