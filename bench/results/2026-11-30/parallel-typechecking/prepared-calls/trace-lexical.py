"""Measure serial value-name resolution and identify the owning declaration."""
from pathlib import Path

p = Path("selfhost/checker.goose")
s = p.read_text()
header = "recursive fn check_expression(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {"
assert s.count(header) == 1
s = s.replace(header, """struct CheckLexicalCost {
    owner: i32, node: i32, declaration: i32, flags: i32, ns: i64,
}
var check_lexical_cost_enabled: bool = false;
var check_lexical_cost_rows: CheckLexicalCost[>..] = [];
fn check_lexical_cost_report() {
    if !check_lexical_cost_enabled { return; }
    var text: u8[>..] = [];
    for row in check_lexical_cost_rows {
        text.format("CHECK_NAME ", row.owner, " ", row.node, " ", row.declaration,
                    " ", row.flags, " ", row.ns, "\\n");
    }
    write_stderr(text);
}
""" + header)
old = """            let symbol = check_lookup_name(p, c, node);
            if symbol < 0 {"""
assert s.count(old) == 1
s = s.replace(old, """            let start = if check_lexical_cost_enabled { clock_ns() } else { 0 };
            let symbol = check_lookup_name(p, c, node);
            if check_lexical_cost_enabled {
                let elapsed = clock_ns() - start;
                var flags = 0;
                var declaration = -1;
                if check_body_simple_name(p.nodes[node]) { flags |= 1; }
                if symbol >= 0 {
                    let resolved: const Symbol& = p.symbols[symbol]; declaration = resolved.node;
                    if resolved.owner >= 0 && resolved.owner == c.function_node { flags |= 2; }
                    if (resolved.flags & S_PARAMETER) != 0 { flags |= 4; }
                    if (resolved.flags & S_GLOBAL) != 0 { flags |= 8; }
                    if c.function_node >= 0 && node_origin(p, c.function_node) >= 0 { flags |= 16; }
                    if (resolved.flags & (S_TYPE | S_FUNCTION)) != 0 { flags |= 32; }
                }
                check_lexical_cost_rows.push(CheckLexicalCost { owner: c.function_node as i32, node: node as i32,
                    declaration: declaration as i32, flags: flags as i32, ns: elapsed });
            }
            if symbol < 0 {""")
old = "    var checker_scopes: CheckScope[>..] = [];"
assert s.count(old) == 1
s = s.replace(old, """    var lexical_trace_setting: u8[>..] = [];
    check_lexical_cost_enabled = env("GOOSE_CHECK_LEXICAL_COST", lexical_trace_setting);
    check_lexical_cost_rows.clear();
""" + old)
old = "    check_body_batch_stats(p, c);"
assert s.count(old) == 1
s = s.replace(old, "    check_lexical_cost_report();\n" + old)
p.write_text(s)
