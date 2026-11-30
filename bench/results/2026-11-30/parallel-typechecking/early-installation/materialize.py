"""Trace lazy parsing and signature preparation independently of body checking."""
from pathlib import Path

p = Path("selfhost/checker.goose")
s = p.read_text()
assert s.count("parse_deferred_body(p, ") > 1
s = s.replace("parse_deferred_body(p, ", "trace_owner_parse(p, c, ")
a = "recursive fn check_prepare_function(p: Program&, c: Checker&, function_node: i64) {\n    if p.nodes[function_node].type_id >= 0 { return; }"
assert s.count(a) == 1
s = s.replace(a, """fn trace_owner_parse(p: Program&, c: Checker&, function_node: i64) {
    var tracing = false;
    if gt_owner_active() && function_node >= 0 {
        let body = p.nodes[function_node].right;
        tracing = body >= 0 && (p.nodes[body].flags & F_DEFERRED) != 0;
    }
    if tracing { check_owner_event(p, c, 9, function_node); }
    parse_deferred_body(p, function_node);
    if tracing { check_owner_event(p, c, 10, function_node); }
}
""" + a + """
    let trace_prepare = gt_owner_active();
    if trace_prepare { check_owner_event(p, c, 11, function_node); }
    defer { if trace_prepare { check_owner_event(p, c, 12, function_node); } }""")
p.write_text(s)
p = Path("analyze-ownership.py")
s = p.read_text()
assert s.count("if kind in (1, 3, 5, 7):") == 1
s = s.replace("if kind in (1, 3, 5, 7):", "if kind in (1, 3, 5, 7, 9, 11):")
s = s.replace("if kind == 2:", "if kind in (2, 10, 12):")
p.write_text(s)
