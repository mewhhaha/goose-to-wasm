"""Estimate body work with frozen prepared interfaces and deferred callee bodies."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()

def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)

replace("var snapshot_worker: bool = false;",
"""var snapshot_worker: bool = false;
var snapshot_interfaces: bool = false;
extern fn gt_snapshot_register(node: i64, signature: i64, result: i64);
extern fn gt_snapshot_defer_callee(node: i64, signature: i64, result: i64) -> i64;""")
replace("    snapshot_base_nodes = p.nodes.len; snapshot_base_types = p.types.len;",
"""    snapshot_base_nodes = p.nodes.len; snapshot_base_types = p.types.len;
    option.clear(); snapshot_interfaces = env("GOOSE_COW_CHECK_INTERFACES", option);
    if snapshot_interfaces {
        for i in 0..declarations {
            let symbol: const Symbol& = p.symbols[i];
            if symbol.node < 0 || symbol.owner >= 0 { continue; }
            let node: const Node& = p.nodes[symbol.node];
            if node.kind != N_FUNCTION || node.type_id < 0 || node.left < 0 ||
               node.third >= 0 || (node.flags & (F_GENERIC | F_DEFERRED)) != 0 { continue; }
            let result = p.types[node.type_id].element;
            if result >= 0 { gt_snapshot_register(symbol.node, node.type_id, result); }
        }
    }""")
replace("""    if lib_inst { push_instantiation(p, function_node, n_tok); }
    check_function(p, c, function_node);
    if lib_inst { pop_instantiation(p); }""",
"""    var defer_body = false;
    if snapshot_worker && snapshot_interfaces && function_node == original && best_bindings.count == 0 {
        let sig = p.nodes[function_node].type_id;
        if sig >= 0 { defer_body = gt_snapshot_defer_callee(function_node, sig, p.types[sig].element) != 0; }
    }
    if !defer_body {
        if lib_inst { push_instantiation(p, function_node, n_tok); }
        check_function(p, c, function_node);
        if lib_inst { pop_instantiation(p); }
    }""")
path.write_text(source)
