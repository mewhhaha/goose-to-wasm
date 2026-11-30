"""Compare the entire checker state at a real ordered call boundary."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()

def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)

replace("var snapshot_worker: bool = false;",
"""var snapshot_worker: bool = false;
var snapshot_ordered: bool = false;
extern fn gt_snapshot_ordered_begin(node: i64) -> i64;
extern fn gt_snapshot_ordered_elapsed(side: i64);
extern fn gt_snapshot_ordered_section(section: i64, bytes: const u8[:]);
extern fn gt_snapshot_ordered_finish(side: i64);""")
replace("    c.initializing_globals = false;\n    check_snapshot_probe(p, c, declarations);",
"""    c.initializing_globals = false;
    var snapshot_ordered_setting: u8[>..] = [];
    snapshot_ordered = env("GOOSE_COW_ORDERED_NODE", snapshot_ordered_setting);
    check_snapshot_probe(p, c, declarations);""")
replace("    best = check_specialize_function(p, c, original, best_bindings, n_tok);",
"""    let ordered_snapshot = if snapshot_ordered && !snapshot_worker { gt_snapshot_ordered_begin(original) } else { 0 };
    defer { if ordered_snapshot > 0 { check_snapshot_ordered_finish(p, c, ordered_snapshot); } }
    best = check_specialize_function(p, c, original, best_bindings, n_tok);""")
replace("                if p.diagnostics.len > 0 { break; }",
"""                if p.diagnostics.len > 0 {
                    var report: u8[>..] = [];
                    for error in p.diagnostics {
                        report.format("SNAPSHOT_DIAGNOSTIC ", slot, " ", id, " ",
                                      error.source, " ", error.line, " ", error.column, " ");
                        for byte in p.messages[error.message_start..error.message_start + error.message_len] {
                            if byte == 10 { report.append(" | "); } else { report.push(byte); }
                        }
                        report.push(10);
                    }
                    write_stderr(report);
                    break;
                }""")
arrays = [
    "p.nodes", "p.types", "p.symbols", "p.tokens", "p.text", "p.node_extras",
    "p.node_extra_slots", "p.node_extra_direct", "p.diagnostics", "p.warnings", "p.messages",
    "c.scopes", "c.variables", "c.roots", "c.root_nodes", "c.root_symbols",
    "c.effects", "c.effect_lists", "c.environments", "c.environment_heads",
    "c.specializations", "c.bindings", "c.need_frames", "c.need_edges",
    "c.return_roots", "c.return_root_lists", "c.node_nonnegative",
]
prepare = """fn check_snapshot_ordered_finish(p: Program&, c: Checker&, side: i64) {
    gt_snapshot_ordered_elapsed(side);
    let state: i64[8] = [c.scope, c.function_node, c.result_type, c.next_slot, c.flow_clock,
                        c.need_path, if c.reachable { 1 } else { 0 }, if c.returns { 1 } else { 0 }];
    gt_snapshot_ordered_section(0, bytes_of(state));
"""
for index, field in enumerate(arrays, start=1):
    view = f"{field}[..]"
    if field not in ("p.text", "p.messages"):
        view = f"bytes_of({view})"
    prepare += f"    gt_snapshot_ordered_section({index}, {view});\n"
prepare += "    gt_snapshot_ordered_finish(side);\n}\n"
replace("fn check_snapshot_probe(p:", prepare + "\nfn check_snapshot_probe(p:")
path.write_text(source)
