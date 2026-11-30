"""Put an optional producer and consumer around ordinary body checking."""
from pathlib import Path

p = Path("selfhost/checker.goose")
s = p.read_text()
anchor = "recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {"
assert s.count(anchor) == 1
s = s.replace(anchor, Path("exchange.goose").read_text() + "\n" + anchor)
anchor = "    if n_right < 0 { p.nodes[function_node].flags |= F_CHECKED; return; }\n    if n_sym >= 0 && n_sym < c.batch_index.len {"
assert s.count(anchor) == 1
s = s.replace(anchor, """    if n_right < 0 { p.nodes[function_node].flags |= F_CHECKED; return; }
    let peer = if check_peer_enabled { gt_peer_enter(n_tok, function_node) } else { 0 };
    if peer == 2 && check_peer_install(p, c, function_node) { return; }
    let peer_diagnostics = p.diagnostics.len; let peer_warnings = p.warnings.len;
    let peer_types = p.types.len; let peer_specs = c.specializations.len;
    defer {
        if peer == 1 || peer == 3 || peer == 4 {
            check_peer_publish(p, c, function_node, peer_diagnostics, peer_warnings, peer != 1);
        }
        if peer >= 3 && gt_peer_audit() { check_peer_type_audit(p, c, peer, peer_types, peer_specs); }
    }
    if n_sym >= 0 && n_sym < c.batch_index.len {""")
anchor = '    check_delta_probe = env("GOOSE_DELTA_CALLS", delta_option);'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + """
    delta_option.clear();
    check_peer_enabled = env("GOOSE_LEASE_EXCHANGE", delta_option);""")
p.write_text(s)
