"""Configure completed-result exchange for several speculative checker calls."""
from pathlib import Path

hook = Path("exchange.goose")
source = hook.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("extern fn gt_peer_limit() -> i64;", """extern fn gt_peer_limit() -> i64;
extern fn gt_peer_node_limit() -> i64;
extern fn gt_peer_type_limit() -> i64;""")
for operation in ("send", "recv", "applied", "reject"):
    replace(f"extern fn gt_peer_{operation}(", f"extern fn gt_peer_{operation}(slot: i64, ")
replace("fn check_peer_reject(reason:", "fn check_peer_reject(slot: i64, reason:")
replace("    gt_peer_reject(reason,", "    gt_peer_reject(slot, reason,")
replace("    return n.kind == N_FUNCTION && n.symbol >= 0 && p.symbols[n.symbol].owner < 0 &&",
        """    return function_node < gt_peer_node_limit() &&
        n.kind == N_FUNCTION && n.symbol >= 0 && n.symbol < gt_peer_limit() &&
        p.symbols[n.symbol].owner < 0 &&""")
replace("    packet.append([function_node, n.token, n.type_id, n.flags, 0, 0, p.types[n.type_id].element]);",
        """    let signature = p.types[n.type_id];
    packet.append([function_node, n.token, n.type_id, n.flags, 0, 0, signature.element, signature.flags]);""")
replace("fn check_peer_publish(p: Program&, c: Checker&, function_node: i64, diagnostics: i64, warnings: i64, compare: bool)",
        "fn check_peer_publish(p: Program&, c: Checker&, function_node: i64, diagnostics: i64, warnings: i64, slot: i64)")
replace("    if compare { gt_peer_compare(packet, reason); } else { gt_peer_send(packet, reason); }",
        "    if slot == 0 { gt_peer_compare(packet, reason); } else { gt_peer_send(slot, packet, reason); }")
replace("fn check_peer_install(p: Program&, c: Checker&, function_node: i64)",
        "fn check_peer_install(p: Program&, c: Checker&, function_node: i64, slot: i64)")
source = source.replace("return check_peer_reject(", "return check_peer_reject(slot, ")
replace("    let used = gt_peer_recv(packet[..]);", "    let used = gt_peer_recv(slot, packet[..]);")
replace("    if used < 7", "    if used < 8")
replace("""    if packet[2] != n.type_id { return check_peer_reject(slot, 14, n.type_id, packet[2]); }
    let result = p.types[n.type_id].element;
    if packet[6] != TYPE_VOID || (result >= 0 && result != packet[6]) {
        return check_peer_reject(slot, 15, p.types[n.type_id].element, packet[6]);
    }""", """    let signature = p.types[n.type_id];
    let result = signature.element;
    let stable_types = gt_peer_type_limit();
    let same_signature = packet[2] == n.type_id && n.type_id < stable_types;
    if signature.kind != TY_FN || signature.flags != packet[7] {
        return check_peer_reject(slot, 14, signature.flags, packet[7]);
    }
    // A signature allocated after the split can have different IDs in the
    // two checkers, or the same ID for different types. A stable declaration
    // with matching primitive formals and an explicit primitive result
    // can be compared without using its signature ID.
    if packet[6] < TYPE_VOID || packet[6] >= stable_types ||
       (result >= 0 && result != packet[6]) ||
       (!same_signature && (result < TYPE_VOID || result > TYPE_F64)) {
        return check_peer_reject(slot, 15, result, packet[6]);
    }""")
source = source.replace("7 + parameter_count", "8 + parameter_count")
replace("        if f.type_id != packet[7 + i] || f.symbol < 0 { return check_peer_reject(slot, 20, f.type_id, packet[7 + i]); }",
        """        let remote = packet[8 + i];
        if f.type_id != remote || f.symbol < 0 || remote >= stable_types ||
           (!same_signature && remote > TYPE_F64) {
            return check_peer_reject(slot, 20, f.type_id, remote);
        }""")
replace("        if p.symbols[root].type_id != packet[at + 2] {",
        "        if p.symbols[root].type_id != packet[at + 2] || packet[at + 2] >= stable_types {")
replace("    gt_peer_applied(effect_count);", "    gt_peer_applied(slot, effect_count);")
hook.write_text(source)

path = Path("exchange.py")
source = path.read_text()
replace("if peer == 2 && check_peer_install(p, c, function_node)", "if peer < 0 && check_peer_install(p, c, function_node, -peer)")
replace("""        if peer == 1 || peer == 3 || peer == 4 {
            check_peer_publish(p, c, function_node, peer_diagnostics, peer_warnings, peer != 1);""",
        """        if peer >= 6 || peer == 3 || peer == 4 {
            let slot = if peer >= 6 { peer - 5 } else { 0 };
            check_peer_publish(p, c, function_node, peer_diagnostics, peer_warnings, slot);""")
replace("if peer >= 3 && gt_peer_audit()", "if peer >= 3 && peer <= 5 && gt_peer_audit()")
path.write_text(source)

path = Path("lookahead.py")
source = path.read_text()
replace('    ("        g_cpool_shutdown();", "        peer_create(look_state.callee, target, look_len(((DeltaProgram *)g_address(p))->f11));\\n"),',
        '''    ("        g_cpool_shutdown();", """        DeltaProgram *program = (DeltaProgram *)g_address(p);
        peer_create(look_state.callee, target, look_len(program->f4), look_len(program->f5), look_len(program->f11));
"""),''')
path.write_text(source)
