"""Wire an isolated ordinary-checker snapshot probe into a scratch compiler."""
from pathlib import Path

path = Path("selfhost/checker.goose")
source = path.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("recursive fn check_call(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {",
        Path("snapshot.goose").read_text() +
        "\nrecursive fn check_call(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {")
replace("    best = check_specialize_function(p, c, original, best_bindings, n_tok);",
"""    if snapshot_worker && best_bindings.count == 0 && original < snapshot_base_nodes {
        let signature = p.nodes[original].type_id;
        if signature >= 0 && signature < snapshot_base_types {
            let result = p.types[signature].element;
            if result >= 0 && result < snapshot_base_types {
                gt_snapshot_offer(original, signature, result);
            }
        }
    }
    best = check_specialize_function(p, c, original, best_bindings, n_tok);""")
replace("    c.initializing_globals = false;\n    check_prepare_fields(p, c, declarations);",
"""    c.initializing_globals = false;
    check_snapshot_probe(p, c, declarations);
    check_prepare_fields(p, c, declarations);""")
path.write_text(source)
source = path.read_text()
replace("    check_function_syntax(p, c, function_node);",
        """    if snapshot_worker { gt_snapshot_body(function_node, node_origin(p, function_node)); }
    check_function_syntax(p, c, function_node);""")
path.write_text(source)
