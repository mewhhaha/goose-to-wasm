// Scratch-only exchange of an ordered result for a prepared,
// noncapturing function. Each effect root is a formal slot or a stable global.
var check_peer_enabled: bool = false;
extern fn gt_peer_enter(token: i64, function_node: i64) -> i64;
extern fn gt_peer_limit() -> i64;
extern fn gt_peer_send(packet: const i64[:], reason: i64);
extern fn gt_peer_compare(packet: const i64[:], reason: i64);
extern fn gt_peer_recv(packet: i64[:]) -> i64;
extern fn gt_peer_applied(count: i64);
extern fn gt_peer_reject(reason: i64, actual: i64, expected: i64);
fn check_peer_reject(reason: i64, actual: i64, expected: i64) -> bool {
    gt_peer_reject(reason, actual, expected);
    return false;
}

fn check_peer_prepare(p: Program&, c: Checker&, function_node: i64) -> bool {
    let n: const Node& = p.nodes[function_node];
    return n.kind == N_FUNCTION && n.symbol >= 0 && p.symbols[n.symbol].owner < 0 &&
        n.type_id >= 0 &&
        node_captures(p, function_node) < 0 && (n.flags & F_NONLOCAL) == 0 &&
        check_environment_head(c, function_node) < 0 &&
        (n.scope < 0 || c.scopes[n.scope].outer_exits < 0) &&
        (function_node >= c.return_root_lists.len || c.return_root_lists[function_node].first < 0);
}
fn check_peer_packet(p: Program&, c: Checker&, function_node: i64, packet: i64[>..]&) -> i64 {
    if !check_peer_prepare(p, c, function_node) { return 2; }
    let n: const Node& = p.nodes[function_node];
    if (n.flags & F_CHECKED) == 0 { return 3; }
    let limit = gt_peer_limit();
    packet.append([function_node, n.token, n.type_id, n.flags, 0, 0, p.types[n.type_id].element]);
    var formal: i64 = n.first;
    while formal >= 0 {
        let f: const Node& = p.nodes[formal];
        if f.symbol < 0 || f.type_id < 0 { return 4; }
        packet.push(f.type_id); packet[4] += 1;
        formal = f.next;
    }
    var effect = if function_node < c.effect_lists.len { c.effect_lists[function_node].first } else { -1 };
    while effect >= 0 {
        let e: const CheckEffect& = c.effects[effect];
        let s: const Symbol& = p.symbols[e.root];
        if (s.flags & S_GLOBAL) != 0 && e.root < limit {
            packet.push(0); packet.push(e.root); packet.push(s.type_id);
        } else if s.owner == function_node && (s.flags & S_PARAMETER) != 0 {
            packet.push(1); packet.push(s.slot); packet.push(s.type_id);
        } else { return 5; }
        packet.push(e.kind); packet[5] += 1; effect = e.next;
    }
    return 0;
}
fn check_peer_publish(p: Program&, c: Checker&, function_node: i64, diagnostics: i64, warnings: i64, compare: bool) {
    var packet: i64[>..] = [];
    let reason = if p.diagnostics.len != diagnostics || p.warnings.len != warnings { 1 }
                 else { check_peer_packet(p, c, function_node, packet) };
    if reason != 0 { packet.clear(); }
    if compare { gt_peer_compare(packet, reason); } else { gt_peer_send(packet, reason); }
}
fn check_peer_install(p: Program&, c: Checker&, function_node: i64) -> bool {
    var packet: i64[4096] = [0; 4096];
    let used = gt_peer_recv(packet[..]);
    if used < 7 { return check_peer_reject(10, used, 7); }
    if !check_peer_prepare(p, c, function_node) { return check_peer_reject(11, function_node, 0); }
    let n: const Node& = p.nodes[function_node];
    if packet[0] != function_node { return check_peer_reject(12, function_node, packet[0]); }
    if packet[1] != n.token { return check_peer_reject(13, n.token, packet[1]); }
    if packet[2] != n.type_id { return check_peer_reject(14, n.type_id, packet[2]); }
    let result = p.types[n.type_id].element;
    if packet[6] != TYPE_VOID || (result >= 0 && result != packet[6]) {
        return check_peer_reject(15, p.types[n.type_id].element, packet[6]);
    }
    if (packet[3] & F_CHECKED) == 0 ||
       (function_node < c.effect_lists.len && c.effect_lists[function_node].first >= 0) {
        return check_peer_reject(16, function_node, packet[3]);
    }
    let permitted = F_CHECKED | F_REACHABLE | F_RETURNS | F_DIVERGES;
    if ((packet[3] ^ n.flags) & ~permitted) != 0 { return check_peer_reject(17, n.flags, packet[3]); }
    let parameter_count = packet[4]; let effect_count = packet[5];
    if parameter_count < 0 || effect_count < 0 || 7 + parameter_count + effect_count * 4 != used { return check_peer_reject(18, parameter_count, effect_count); }
    var formal: i64 = n.first;
    var parameters: i64[>..] = [];
    for i in 0..parameter_count {
        if formal < 0 { return check_peer_reject(19, i, parameter_count); }
        let f: const Node& = p.nodes[formal];
        if f.type_id != packet[7 + i] || f.symbol < 0 { return check_peer_reject(20, f.type_id, packet[7 + i]); }
        parameters.push(f.symbol); formal = f.next;
    }
    if formal >= 0 { return check_peer_reject(21, formal, 0); }

    let first = 7 + parameter_count;
    var roots: i64[>..] = [];
    for i in 0..effect_count {
        let at = first + i * 4;
        let id = packet[at + 1]; var root = -1;
        if packet[at] == 0 && id >= 0 && id < gt_peer_limit() && id < p.symbols.len && (p.symbols[id].flags & S_GLOBAL) != 0 {
            root = id;
        } else if packet[at] == 1 && id >= 0 && id < parameters.len { root = parameters[id]; }
        if root < 0 { return check_peer_reject(22, id, packet[at]); }
        if p.symbols[root].type_id != packet[at + 2] {
            return check_peer_reject(23, p.symbols[root].type_id, packet[at + 2]);
        }
        roots.push(root);
    }
    let caller = c.function_node;
    c.function_node = function_node;
    for root, i in roots { check_note_effect(p, c, root, packet[first + i * 4 + 3]); }
    c.function_node = caller;
    p.types[n.type_id].element = packet[6]; type_reindex(p, n.type_id);
    p.nodes[function_node].flags = packet[3];
    gt_peer_applied(effect_count);
    return true;
}

extern fn gt_peer_audit() -> bool;
extern fn gt_peer_audit_write(role: i64, bytes: const u8[:]);

recursive fn check_peer_type_text(p: Program&, type_id: i64, out: u8[>..]&, depth: i64 = 0) {
    if type_id < 0 { out.append("<unknown>"); return; }
    if depth > 20 { out.append("<nested>"); return; }
    let t = p.types[type_id];
    if t.kind == TY_FN {
        out.append("fn(");
        var at = t.first;
        while at >= 0 {
            if at != t.first { out.push(','); }
            check_peer_type_text(p, p.nodes[at].type_id, out, depth + 1);
            at = p.nodes[at].next;
        }
        out.append(")->");
        check_peer_type_text(p, t.element, out, depth + 1);
    } else if t.kind == TY_TUPLE {
        out.push('(');
        var at = t.first;
        while at >= 0 {
            if at != t.first { out.push(','); }
            check_peer_type_text(p, p.nodes[at].type_id, out, depth + 1);
            at = p.nodes[at].next;
        }
        out.push(')');
    } else if t.kind == TY_GENERIC || t.kind == TY_NAME {
        out.format("token(", t.name_token, ")");
    } else {
        render_type_name(p, type_id, out);
    }
}
fn check_peer_type_audit(p: Program&, c: Checker&, role: i64, types_at: i64, specs_at: i64) {
    var lines: u8[>..] = [];
    for i in types_at..p.types.len {
        let t = p.types[i];
        lines.format("PEER_TYPE ", role, " ", i, " ", t.kind, " ", t.flags, " ", t.size, " ", t.align, "|");
        check_peer_type_text(p, i, lines);
        lines.push(10);
    }
    for i in specs_at..c.specializations.len {
        let spec: const CheckSpecialization& = c.specializations[i];
        lines.format("PEER_SPEC ", role, " ", i, " ", p.nodes[spec.original].token);
        for j in 0..spec.binding_count {
            let binding: const TypeBinding& = c.bindings[spec.binding_start + j];
            lines.format("|", p.nodes[binding.parameter].token, " ", if binding.literal { 1 } else { 0 }, " ");
            check_peer_type_text(p, binding.value, lines);
        }
        lines.push(10);
    }
    gt_peer_audit_write(role, lines);
}
