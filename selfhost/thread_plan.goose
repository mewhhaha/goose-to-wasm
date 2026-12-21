import model;

// Reachable globals belong to the worker program and its spawned descendants.
fn thread_type_globals(p: Program&, type_id: i64, globals: bool[>..]&, seen: bool[>..]&) {
    if type_id < 0 || type_id >= p.types.len || seen[type_id] { return; }
    var work: i64[>..] = [type_id];
    while work.len > 0 {
        let id = work.pop();
        if id < 0 || id >= p.types.len || seen[id] { continue; }
        seen[id] = true;
        let t = p.types[id];
        if t.pool >= 0 {
            if t.kind == TY_REF || t.kind == TY_INT && t.index_type >= 0 {
                if t.pool < p.symbols.len && (p.symbols[t.pool].flags & S_GLOBAL) != 0 {
                    // A named component belongs to its owner.
                    var named = t.pool; if p.symbols[named].component_owner >= 0 { named = p.symbols[named].component_owner; }
                    globals[named] = true; work.push(p.symbols[named].type_id);
                }
            }
        }
        work.push(t.element);
        var field = t.first;
        while field >= 0 { work.push(p.nodes[field].type_id); field = p.nodes[field].next; }
    }
}

fn thread_check_external(p: Program&, target: i64, token: i64) {
    let n = p.nodes[target];
    if (n.flags & F_EXTERN) == 0 || !p.sources[p.tokens[n.token].source].main_thread_only { return; }
    var message: u8[>..] = [];
    message.append("thread_fn cannot call main_thread_only package function ");
    message.append(token_text(p, n.token)); diagnose(p, token, message);
}

fn thread_globals(p: Program&, function: i64, globals: bool[>..]&, validate: bool = false) {
    globals.clear();
    globals.resize(p.symbols.len, false);
    var seen: bool[>..] = []; seen.resize(p.nodes.len, false);
    var types_seen: bool[>..] = []; types_seen.resize(p.types.len, false);
    thread_type_globals(p, p.nodes[function].type_id, globals, types_seen);
    var work: i64[>..] = [p.nodes[function].right];
    while work.len > 0 {
        let node = work.pop();
        if node < 0 || node >= p.nodes.len || seen[node] { continue; }
        seen[node] = true;
        let n = p.nodes[node];
        if n.kind == N_FUNCTION || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS { continue; }
        thread_type_globals(p, n.type_id, globals, types_seen);
        if (n.kind == N_NAME || n.kind == N_CALL) && n.symbol >= 0 && n.symbol < p.symbols.len {
            let s = p.symbols[n.symbol];
            thread_type_globals(p, s.type_id, globals, types_seen);
            if (s.flags & S_GLOBAL) != 0 { globals[n.symbol] = true; }
            if (s.flags & S_FUNCTION) != 0 && s.node >= 0 {
                if validate && n.kind == N_CALL { thread_check_external(p, s.node, n.token); }
                work.push(p.nodes[s.node].right);
            }
        }
        // A function value may be invoked indirectly. Its checked body and the
        // bodies of matching call targets participate in the program instance.
        if n.kind == N_CALL && n.left >= 0 {
            let callee = p.nodes[n.left];
            if callee.type_id >= 0 && p.types[callee.type_id].kind == TY_FN &&
               (callee.symbol < 0 || (p.symbols[callee.symbol].flags & S_FUNCTION) == 0) {
                for candidate in p.nodes {
                    if (candidate.kind == N_FUNCTION || candidate.kind == N_FUNCTION_VALUE) &&
                       candidate.type_id == callee.type_id && (candidate.flags & F_GENERIC) == 0 {
                        work.push(candidate.right);
                    }
                }
            }
        }
        var child = n.first;
        while child >= 0 { work.push(child); child = p.nodes[child].next; }
        if n.kind != N_VARIABLE && n.kind != N_PARAM && n.kind != N_FIELD && n.kind != N_RECORD { work.push(n.left); }
        work.push(n.right);
        if n.kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            var arm = n.third;
            while arm >= 0 {
                let selected = p.nodes[arm];
                if selected.symbol >= 0 {
                    let target = p.symbols[selected.symbol].node;
                    if validate { thread_check_external(p, target, n.token); }
                    work.push(p.nodes[target].right);
                }
                arm = selected.next;
            }
        } else if n.kind != N_CALL { work.push(n.third); }
    }
}

fn thread_queue_declaration(p: Program&, declaration: i64) -> i64 {
    var node = declaration;
    while node >= 0 && node_origin(p, node) >= 0 {
        let original = node_origin(p, node);
        if p.nodes[original].kind != p.nodes[node].kind { break; }
        node = original;
    }
    return node;
}

// Queue identity follows concrete value layout, ignoring const and spelling.
recursive fn thread_queue_same(p: Program&, left: i64, right: i64, depth: i64 = 0) -> bool {
    if left == right { return true; }
    if left < 0 || right < 0 || depth > 128 { return false; }
    let a = p.types[left]; let b = p.types[right];
    if a.kind != b.kind { return false; }
    if a.kind == TY_INT {
        return a.count == b.count && a.storage == b.storage && a.pool == b.pool &&
            (a.index_type >= 0) == (b.index_type >= 0) &&
            (a.flags & (TF_UNSIGNED | F_BOUND_TYPE)) == (b.flags & (TF_UNSIGNED | F_BOUND_TYPE));
    }
    if a.kind == TY_FLOAT { return a.count == b.count; }
    if a.kind == TY_BOOL { return true; }
    if a.kind == TY_ARRAY {
        if a.array_kind != b.array_kind { return false; }
        if (a.array_kind == A_FIXED || a.array_kind == A_LIMITED) && a.count != b.count { return false; }
        if a.array_kind == A_VAR && a.length_storage != b.length_storage { return false; }
        return thread_queue_same(p, a.element, b.element, depth + 1);
    }
    if a.kind == TY_REF {
        if a.length_storage != b.length_storage || a.pool != b.pool ||
           (a.flags & TF_OPTIONAL) != (b.flags & TF_OPTIONAL) { return false; }
        return thread_queue_same(p, a.element, b.element, depth + 1);
    }
    if a.kind == TY_SLICE { return thread_queue_same(p, a.element, b.element, depth + 1); }
    var ap = a.first; var bp = b.first;
    if a.kind == TY_STRUCT || a.kind == TY_ENUM {
        if a.kind == TY_ENUM && (a.flags & F_VARIABLE_MODE) != (b.flags & F_VARIABLE_MODE) { return false; }
        if a.kind == TY_STRUCT && (a.pool >= 0 || b.pool >= 0) {
            if a.pool < 0 || b.pool < 0 { return false; }
            return p.nodes[a.declaration].integer == p.nodes[b.declaration].integer &&
                thread_queue_same(p, a.pool, b.pool, depth + 1);
        }
        if thread_queue_declaration(p, a.declaration) != thread_queue_declaration(p, b.declaration) { return false; }
        ap = a.arguments; bp = b.arguments;
    } else if a.kind != TY_TUPLE { return false; }
    while ap >= 0 && bp >= 0 {
        if !thread_queue_same(p, p.nodes[ap].type_id, p.nodes[bp].type_id, depth + 1) { return false; }
        ap = p.nodes[ap].next; bp = p.nodes[bp].next;
    }
    return ap < 0 && bp < 0;
}

fn thread_queue_key(p: Program&, type_id: i64) -> i64 {
    if type_id < 0 { return -1; }
    for candidate in 0..type_id { if thread_queue_same(p, candidate, type_id) { return candidate; } }
    return type_id;
}

fn thread_queue_type(p: Program&, node: i64) -> i64 {
    let n = p.nodes[node];
    if n.kind != N_CALL || n.symbol < 0 { return -1; }
    let symbol = p.symbols[n.symbol];
    if (symbol.flags & S_BUILTIN) == 0 || symbol.index < 10 || symbol.index > 13 { return -1; }
    if symbol.index == 10 {
        if n.first < 0 { return -1; }
        var ty: i64 = p.nodes[n.first].type_id;
        while ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
        return ty;
    }
    if n.left < 0 || p.nodes[n.left].first < 0 { return -1; }
    return p.nodes[p.nodes[n.left].first].type_id;
}
