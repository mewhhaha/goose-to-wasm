"""Extend the ownership tape with the remaining monotone checker cursors."""
from pathlib import Path

cursors = {
    "roots": "c.roots.len", "return_roots": "c.return_roots.len",
    "variables": "c.variables.len", "integer_work": "c.integer_work.len",
    "binding_work": "c.binding_work.len", "interval_work": "c.interval_work.len",
    "syntax_nodes": "c.syntax_nodes.len", "environments": "c.environments.len",
    "node_extras": "p.node_extras.len", "need_edges": "c.need_edges.len",
    "flow": "c.flow_clock + 1",
}
names = list(cursors)
p = Path("selfhost/checker.goose")
s = p.read_text()
needle = "bindings: i64, operations: i64);"
assert s.count(needle) == 1
s = s.replace(needle, "bindings: i64, operations: i64,\n                         " +
              ", ".join(name + ": i64" for name in names) + ");")
needle = "c.specializations.len, c.bindings.len, c.operation_functions.len);"
assert s.count(needle) == 1
s = s.replace(needle, needle[:-2] + ",\n                   " + ", ".join(cursors.values()) + ");")
# Both resolved ordinary calls and generic specializations pass through
# this point before further checking. The tape records every selected
# call, even when its body was already checked.
needle = "    best = check_specialize_function(p, c, original, best_bindings, n_tok);"
assert s.count(needle) == 1
s = s.replace(needle, """    let trace_site = gt_owner_active();
    let trace_edge_at = c.need_edges.len; let trace_frame = c.need_path;
    let trace_was_checked = (p.nodes[original].flags & F_CHECKED) != 0;
""" + needle)
needle = "    let function_node = p.symbols[best].node;\n    p.nodes[node].symbol = best as i32; p.nodes[callee_node].symbol = best as i32;"
assert s.count(needle) == 1
s = s.replace(needle,"""    let function_node = p.symbols[best].node;
    if trace_site {
        gt_owner_call(node, original, function_node, n_tok, trace_frame, trace_edge_at,
                      c.need_edges.len, trace_was_checked);
    }
    p.nodes[node].symbol = best as i32; p.nodes[callee_node].symbol = best as i32;""")
s = s.replace("extern fn gt_owner_active() -> bool;", """extern fn gt_owner_active() -> bool;
extern fn gt_owner_call(node: i64, original: i64, target: i64, token: i64, frame: i64,
                        edges_before: i64, edges_after: i64, checked: bool);""")
p.write_text(s)

p = Path("owner.c")
s = p.read_text()
needle = "int64_t operations) {"
assert s.count(needle) == 1
s = s.replace(needle,"int64_t operations,\n                    " +
              ", ".join("int64_t " + name for name in names) + ") {")
s = s.replace("char row[384]", "char row[768]")
needle = ' PRId64 "\\n",'
assert s.count(needle) == 1
s = s.replace(needle,' PRId64\n                    ' + '" %" PRId64 ' * len(names) + '"\\n",')
needle = "specs, bindings, operations);"
assert s.count(needle) == 1
s = s.replace(needle,"specs, bindings, operations,\n                     " + ", ".join(names) + ");")
s += """
void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t edges_before, int64_t edges_after, uint8_t checked) {
    char row[240];
    int n = snprintf(row, sizeof row, "SITE %c %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                     " %" PRId64 " %" PRId64 " %" PRId64 " %d\\n",
                     owner_tracking, node, original, target, token, frame, edges_before, edges_after, checked);
    if (n < 0 || n >= (int)sizeof row || write(STDERR_FILENO, row, (size_t)n) != n) abort();
}
"""
p.write_text(s)
