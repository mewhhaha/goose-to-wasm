import model;

struct ExpansionBinding {
    token: i64 = -1, id: i64 = -1,
    accessor: bool = false, type_name: bool = false,
}

fn expansion_find(p: Program&, bindings: ExpansionBinding[:], token: i64, type_name: bool = false) -> ExpansionBinding {
    if token < 0 { return ExpansionBinding {}; }
    var i = bindings.len;
    while i > 0 {
        i--;
        let b = bindings[i];
        var matches = false;
        if b.token < 0 { matches = token_is(p, token, "it"); }
        else { matches = same_name(p, b.token, token); }
        if matches && (!type_name || b.type_name) { return b; }
    }
    return ExpansionBinding {};
}

// A query of a `const if` or `const assert` condition: 1 for has_default<A>,
// 2 for same<T1, T2>, 3 for holds_linear<T>, 0 for anything else. The parser
// gives a query's name node its type list; an ordinary name's parse_qualified
// records its token span in aux instead.
fn expansion_query(p: Program&, node: i64) -> i64 {
    if node < 0 { return 0; }
    let n = p.nodes[node];
    if n.kind != N_NAME || n.first < 0 || n.aux >= 0 { return 0; }
    if token_is(p, n.token, "has_default") { return 1; }
    if token_is(p, n.token, "same") { return 2; }
    if token_is(p, n.token, "holds_linear") { return 3; }
    return 0;
}

fn expansion_hide(bindings: ExpansionBinding[>..]&, token: i64, type_name: bool = false) {
    bindings.push(ExpansionBinding { token: token, type_name: type_name });
}

recursive fn expansion_list(p: Program&, first: i64, bindings: ExpansionBinding[>..]&) {
    var child = first;
    while child >= 0 { expansion_walk(p, child, bindings); child = p.nodes[child].next; }
}

recursive fn expansion_walk(p: Program&, node: i64, bindings: ExpansionBinding[>..]&) {
    if node < 0 { return; }
    let n = p.nodes[node];
    if n.kind == N_IMPORT { return; }
    if n.kind == N_TYPE_NAME {
        if n.left < 0 { set_node_expansion_binding(p, node, expansion_find(p, bindings, n.token, true).id); }
        else { expansion_walk(p, n.left, bindings); }
        expansion_list(p, n.first, bindings); return;
    }
    if n.kind == N_TYPE_REF {
        expansion_walk(p, n.left, bindings); return;
    }
    if n.kind == N_CONST_FOR {
        expansion_list(p, n.left, bindings);
        let mark = bindings.len; var binder = n.first; var ordinal = 0;
        while binder >= 0 {
            set_node_expansion_binding(p, binder, binder);
            bindings.push(ExpansionBinding { token: p.nodes[binder].token, id: binder,
                accessor: n.integer == 1 && ordinal == 1, type_name: true });
            ordinal++; binder = p.nodes[binder].next;
        }
        expansion_walk(p, n.right, bindings); bindings.resize(mark); return;
    }
    if n.kind == N_BLOCK {
        let mark = bindings.len; var child = n.first;
        while child >= 0 {
            let statement = p.nodes[child];
            if statement.kind == N_FUNCTION {
                // Nested function bodies see sibling local fns declared later
                // in the same block (§7.5), while earlier statements still see
                // outer const-for bindings.
                let fn_mark = bindings.len; var sibling = n.first;
                while sibling >= 0 {
                    if p.nodes[sibling].kind == N_FUNCTION { expansion_hide(bindings, p.nodes[sibling].token); }
                    sibling = p.nodes[sibling].next;
                }
                expansion_walk(p, child, bindings);
                bindings.resize(fn_mark);
                expansion_hide(bindings, statement.token);
            } else if statement.kind == N_VARIABLE {
                expansion_walk(p, statement.left, bindings);
                if statement.first < 0 {
                    expansion_walk(p, statement.right, bindings);
                    expansion_hide(bindings, statement.token);
                } else if statement.right >= 0 && p.nodes[statement.right].next >= 0 {
                    // Multi-initializer let/var bindings hide expansion names left-to-right.
                    var binding = statement.first; var init = statement.right;
                    while binding >= 0 || init >= 0 {
                        if init >= 0 { expansion_walk(p, init, bindings); init = p.nodes[init].next; }
                        if binding >= 0 { expansion_hide(bindings, p.nodes[binding].token); binding = p.nodes[binding].next; }
                    }
                } else {
                    expansion_walk(p, statement.right, bindings);
                    var binding = statement.first;
                    while binding >= 0 { expansion_hide(bindings, p.nodes[binding].token); binding = p.nodes[binding].next; }
                }
            } else {
                expansion_walk(p, child, bindings);
            }
            child = statement.next;
        }
        bindings.resize(mark); return;
    }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE {
        let mark = bindings.len;
        if n.kind == N_FUNCTION { expansion_hide(bindings, n.token); }
        else if (n.flags & F_EXPLICIT_PARAMS) == 0 { expansion_hide(bindings, -1); }
        var generic = n.third;
        while generic >= 0 { expansion_hide(bindings, p.nodes[generic].token, true); generic = p.nodes[generic].next; }
        generic = n.third;
        while generic >= 0 { expansion_walk(p, p.nodes[generic].left, bindings); generic = p.nodes[generic].next; }
        var param = n.first;
        while param >= 0 { expansion_hide(bindings, p.nodes[param].token); param = p.nodes[param].next; }
        param = n.first;
        while param >= 0 {
            expansion_walk(p, p.nodes[param].left, bindings); expansion_walk(p, p.nodes[param].right, bindings);
            param = p.nodes[param].next;
        }
        expansion_list(p, n.left, bindings); expansion_walk(p, n.right, bindings);
        bindings.resize(mark); return;
    }
    if n.kind == N_FOR {
        var binding = n.first;
        while binding >= 0 { expansion_walk(p, p.nodes[binding].left, bindings); binding = p.nodes[binding].next; }
        expansion_walk(p, n.left, bindings);
        let mark = bindings.len; binding = n.first;
        while binding >= 0 { expansion_hide(bindings, p.nodes[binding].token); binding = p.nodes[binding].next; }
        expansion_walk(p, n.right, bindings); bindings.resize(mark); return;
    }
    if n.kind == N_ARM {
        expansion_walk(p, n.left, bindings);
        let mark = bindings.len;
        if n.left >= 0 && p.nodes[n.left].left >= 0 { expansion_hide(bindings, p.nodes[p.nodes[n.left].left].token); }
        expansion_walk(p, n.third, bindings); expansion_walk(p, n.right, bindings);
        bindings.resize(mark); return;
    }
    if n.kind == N_PATTERN {
        var item = n.first;
        while item >= 0 {
            if p.nodes[item].kind == N_NAME {
                let lexical = expansion_find(p, bindings, p.nodes[item].token);
                if !lexical.accessor { set_node_expansion_binding(p, item, lexical.id); }
            } else { expansion_walk(p, item, bindings); }
            item = p.nodes[item].next;
        }
        return;
    }
    if n.kind == N_RECORD {
        expansion_walk(p, n.left, bindings);
        var child = n.first;
        while child >= 0 {
            let binding = p.nodes[child];
            if binding.kind == N_BINDING {
                let lexical = expansion_find(p, bindings, binding.token);
                if lexical.accessor { set_node_expansion_binding(p, child, lexical.id); }
                expansion_walk(p, binding.right, bindings);
            } else { expansion_walk(p, child, bindings); }
            child = binding.next;
        }
        return;
    }
    let query = expansion_query(p, node);
    if query == 1 {
        // has_default<A> names an accessor binding as a value name would: a
        // local of the name hides it, and any other name stays unbound.
        let lexical = expansion_find(p, bindings, p.nodes[n.first].token);
        if lexical.accessor { set_node_expansion_binding(p, n.first, lexical.id); }
        return;
    }
    if query == 2 || query == 3 { expansion_list(p, n.first, bindings); return; }
    if n.kind == N_NAME { set_node_expansion_binding(p, node, expansion_find(p, bindings, n.token).id); }
    else if n.kind == N_MEMBER {
        if n.left < 0 || p.nodes[n.left].kind != N_TYPE_NAME {
            let lexical = expansion_find(p, bindings, n.token);
            if lexical.accessor { set_node_expansion_binding(p, node, lexical.id); }
        }
    }
    expansion_list(p, n.first, bindings);
    expansion_walk(p, n.left, bindings); expansion_walk(p, n.right, bindings); expansion_walk(p, n.third, bindings);
}

fn bind_expansion_names(p: Program&, module: i64) {
    var bindings: ExpansionBinding[>..] = [];
    expansion_list(p, p.nodes[module].first, bindings);
}
