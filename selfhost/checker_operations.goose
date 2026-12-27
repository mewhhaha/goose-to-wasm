import model;

// Aggregate operations lower to ordinary typed functions. Parameters retain
// evaluation order, and the backends share the resulting scalar operations.
fn operation_name(p: Program&, at: i64, prefix: u8[:], unique: bool = true) -> i64 {
    if p.dump_ir { remember_token_column(p, at); }
    let share = p.share; if share == null { return operation_new_name(p, at, prefix, unique); }
    let columns = share.check; if columns == null { return operation_new_name(p, at, prefix, unique); }
    gp_pool_lock(0);
    let named = operation_new_name(p, at, prefix, unique); columns.token_copies.push(named as i32); columns.token_copies.push(at as i32);
    gp_pool_unlock(0); return named;
}
fn operation_new_name(p: Program&, at: i64, prefix: u8[:], unique: bool) -> i64 {
    var token = p.tokens[at]; token.kind = T_IDENT as u8; token.start = p.text.len as i32;
    for byte in prefix { p.text.push(byte); }
    if unique {
        var value = node_end(p);
        loop { p.text.push(('a' + value % 26) as u8); value /= 26; if value == 0 { break; } }
    }
    token.end = p.text.len as i32; token.text_start = 0; token.text_len = token.end - token.start;
    let result = p.tokens.len; p.tokens.push(token);
    intern_ident_token(p, result);
    return result;
}
fn operation_type(p: Program&, type_id: i64, token: i64) -> i64 {
    let node = new_node(p, N_TYPE_NAME, token); p.nodes[node].type_id = type_id as i32; return node;
}
fn operation_ident(p: Program&, token: i64) -> i64 { return new_node(p, N_NAME, token); }
fn operation_integer(p: Program&, value: i64, token: i64) -> i64 {
    let node = new_node(p, N_INTEGER, token); p.nodes[node].integer = value; return node;
}
fn operation_bool(p: Program&, value: bool, token: i64) -> i64 {
    let node = new_node(p, N_BOOL, token); if value { p.nodes[node].integer = 1; } return node;
}
fn operation_member(p: Program&, base: i64, field: i64) -> i64 {
    let node = new_node(p, N_MEMBER, field); p.nodes[node].left = operation_ident(p, base) as i32; return node;
}
fn operation_index(p: Program&, base: i64, index: i64) -> i64 {
    let node = new_node(p, N_INDEX, base); p.nodes[node].flags = F_SYNTHETIC; p.nodes[node].left = operation_ident(p, base) as i32; p.nodes[node].right = operation_ident(p, index) as i32; return node;
}
fn operation_binary(p: Program&, op: i64, left: i64, right: i64, token: i64) -> i64 {
    let node = new_node(p, N_BINARY, token); p.nodes[node].left = left as i32; p.nodes[node].right = right as i32; p.nodes[node].integer = op; return node;
}
fn operation_return(p: Program&, body: i64, value: i64, token: i64) {
    let node = new_node(p, N_RETURN, token); append_child(p, node, value); append_child(p, body, node);
}
fn operation_reject_if(p: Program&, body: i64, condition: i64, token: i64) {
    let branch = new_node(p, N_IF, token); p.nodes[branch].left = condition as i32;
    let rejected = new_node(p, N_BLOCK, token); p.nodes[branch].right = rejected as i32;
    operation_return(p, rejected, operation_bool(p, false, token), token); append_child(p, body, branch);
}
fn operation_value_type(p: Program&, type_id: i64) -> i64 {
    var value = type_id; while value >= 0 && p.types[value].kind == TY_REF { value = p.types[value].element; } return value;
}
recursive fn operation_numeric_class(p: Program&, type_id: i64) -> i64 {
    if type_id < 0 { return 0; }
    let t = p.types[type_id];
    if t.kind == TY_INT { if t.storage == 1 || t.index_type >= 0 { return 0; } return 1; }
    if t.kind == TY_FLOAT { return 2; }
    if t.kind == TY_ARRAY { if t.array_kind != A_FIXED { return 0; } return operation_numeric_class(p, t.element); }
    if t.kind != TY_STRUCT || t.pool >= 0 { return 0; }
    var result = -1; var field = t.first;
    while field >= 0 {
        if (p.nodes[field].flags & F_PAD) == 0 {
            let found = operation_numeric_class(p, p.nodes[field].type_id);
            if found == 0 || result >= 0 && found != result { return 0; } result = found;
        }
        field = p.nodes[field].next;
    }
    if result < 0 { return 1; } return result;
}
recursive fn operation_uniform_leaf(p: Program&, type_id: i64) -> i64 {
    let t = p.types[type_id];
    if t.kind == TY_INT || t.kind == TY_FLOAT { return type_id; }
    if t.kind == TY_ARRAY { return operation_uniform_leaf(p, t.element); }
    var result = -1; var field = t.first;
    while field >= 0 {
        if (p.nodes[field].flags & F_PAD) == 0 {
            let leaf = operation_uniform_leaf(p, p.nodes[field].type_id);
            if leaf < 0 { return -1; }
            if result >= 0 && (p.types[result].kind != p.types[leaf].kind || p.types[result].count != p.types[leaf].count || (p.types[result].flags & TF_UNSIGNED) != (p.types[leaf].flags & TF_UNSIGNED)) { return -1; }
            result = leaf;
        }
        field = p.nodes[field].next;
    }
    return result;
}
recursive fn operation_unsigned_leaf(p: Program&, type_id: i64) -> bool {
    let t = p.types[type_id];
    if t.kind == TY_INT { return (t.flags & TF_UNSIGNED) != 0; }
    if t.kind == TY_ARRAY { return operation_unsigned_leaf(p, t.element); }
    if t.kind == TY_STRUCT { var field = t.first; while field >= 0 { if (p.nodes[field].flags & F_PAD) == 0 && operation_unsigned_leaf(p, p.nodes[field].type_id) { return true; } field = p.nodes[field].next; } }
    return false;
}
fn operation_leaf_binary(p: Program&, op: i64, left: i64, right: i64, field_type: i64, token: i64) -> i64 {
    var actual = op;
    if op == T_EQ && field_type >= 0 && p.types[field_type].kind == TY_REF { actual = T_DOTEQ; }
    if right < 0 { let node = new_node(p, N_UNARY, token); p.nodes[node].left = left as i32; p.nodes[node].integer = T_MINUS; return node; }
    return operation_binary(p, actual, left, right, token);
}
fn operation_field_operand(p: Program&, parameter: i64, parameter_type: i64, field: i64) -> i64 {
    if p.types[operation_value_type(p, parameter_type)].kind != TY_STRUCT { return operation_ident(p, parameter); }
    return operation_member(p, parameter, p.nodes[field].token);
}
fn operation_array_operand(p: Program&, parameter: i64, parameter_type: i64, index: i64) -> i64 {
    let kind = p.types[operation_value_type(p, parameter_type)].kind;
    if kind != TY_ARRAY && kind != TY_SLICE { return operation_ident(p, parameter); }
    return operation_index(p, parameter, index);
}
fn operation_record_body(p: Program&, body: i64, result_type: i64, a: i64, b: i64, left_type: i64, right_type: i64, op: i64, token: i64) {
    var result = -1;
    if op == T_EQ { result = operation_bool(p, true, token); }
    else { result = new_node(p, N_RECORD, token); p.nodes[result].left = operation_type(p, result_type, token) as i32; }
    var field = p.types[result_type].first;
    while field >= 0 {
        let f = p.nodes[field];
        if (f.flags & F_PAD) == 0 {
            let left = operation_field_operand(p, a, left_type, field); var right = -1;
            if right_type >= 0 { right = operation_field_operand(p, b, right_type, field); }
            let value = operation_leaf_binary(p, op, left, right, f.type_id, token);
            if op == T_EQ { result = operation_binary(p, T_ANDAND, result, value, token); }
            else { let binding = new_node(p, N_BINDING, f.token); p.nodes[binding].right = value as i32; append_child(p, result, binding); }
        }
        field = f.next;
    }
    operation_return(p, body, result, token);
}
fn operation_array_body(p: Program&, body: i64, result_type: i64, a: i64, b: i64, left_type: i64, right_type: i64, op: i64, token: i64) {
    let length = operation_name(p, token, "len", false);
    let index = operation_name(p, token, "__goose_index");
    let result_name = operation_name(p, token, "__goose_result");
    var count = -1; var element = -1;
    if op == T_EQ {
        let left = operation_value_type(p, left_type); element = p.types[left].element;
        let mismatch = operation_binary(p, T_NEQ, operation_member(p, a, length), operation_member(p, b, length), token);
        operation_reject_if(p, body, mismatch, token); count = operation_member(p, a, length);
    } else {
        let array = p.types[result_type]; element = array.element; count = operation_integer(p, array.count, token);
        let variable = new_node(p, N_VARIABLE, result_name); p.nodes[variable].flags = F_VAR;
        p.nodes[variable].left = operation_type(p, result_type, token) as i32;
        let default_name = operation_name(p, token, "default", false);
        let callee = operation_ident(p, default_name); let argument = new_node(p, N_TYPE_ARG, token); p.nodes[argument].type_id = result_type as i32; p.nodes[callee].first = argument as i32;
        let value = new_node(p, N_CALL, token); p.nodes[value].left = callee as i32; p.nodes[variable].right = value as i32; append_child(p, body, variable);
    }
    let loop_node = new_node(p, N_FOR, token); p.nodes[loop_node].left = count as i32;
    let binding = new_node(p, N_BINDING, index); append_child(p, loop_node, binding);
    let loop_body = new_node(p, N_BLOCK, token); p.nodes[loop_node].right = loop_body as i32;
    let left = operation_array_operand(p, a, left_type, index); var right = -1;
    if right_type >= 0 { right = operation_array_operand(p, b, right_type, index); }
    let value = operation_leaf_binary(p, op, left, right, element, token);
    if op == T_EQ {
        let unequal = new_node(p, N_UNARY, token); p.nodes[unequal].integer = T_NOT; p.nodes[unequal].left = value as i32;
        operation_reject_if(p, loop_body, unequal, token);
    } else {
        let assign = new_node(p, N_ASSIGN, token); p.nodes[assign].left = operation_index(p, result_name, index) as i32; p.nodes[assign].right = value as i32; p.nodes[assign].integer = T_ASSIGN; append_child(p, loop_body, assign);
    }
    append_child(p, body, loop_node);
    if op == T_EQ { operation_return(p, body, operation_bool(p, true, token), token); }
    else { operation_return(p, body, operation_ident(p, result_name), token); }
}
fn operation_variant_arm(p: Program&, v_token: i64, bind_name: i64, by_ref: bool, right: i64) -> i64 {
    let arm = new_node(p, N_ARM, v_token); let pattern = new_node(p, N_PATTERN, v_token);
    p.nodes[arm].left = pattern as i32; append_child(p, pattern, operation_ident(p, v_token));
    if bind_name >= 0 {
        let b = new_node(p, N_BINDING, bind_name); if by_ref { p.nodes[b].flags |= F_REFERENCE; }
        p.nodes[pattern].left = b as i32;
    }
    p.nodes[arm].right = right as i32;
    return arm;
}
fn operation_false_wildcard(p: Program&, match_node: i64, token: i64) {
    let different = new_node(p, N_ARM, token); let wildcard = new_node(p, N_PATTERN, token);
    p.nodes[wildcard].flags = F_DEFAULT; p.nodes[different].left = wildcard as i32;
    p.nodes[different].right = operation_bool(p, false, token) as i32; append_child(p, match_node, different);
}
fn operation_enum_body(p: Program&, body: i64, enum_type: i64, a: i64, b: i64, token: i64) {
    let by_ref = (p.types[enum_type].flags & F_VARIABLE_MODE) != 0;
    let outer = new_node(p, N_MATCH, token); p.nodes[outer].left = operation_ident(p, a) as i32;
    var variant = p.types[enum_type].first;
    while variant >= 0 {
        let v = p.nodes[variant]; let left_name = operation_name(p, token, "__goose_left_payload"); let right_name = operation_name(p, token, "__goose_right_payload");
        let nested = new_node(p, N_MATCH, token); p.nodes[nested].left = operation_ident(p, b) as i32;
        let same_right = if v.first >= 0 { operation_binary(p, T_EQ, operation_ident(p, left_name), operation_ident(p, right_name), token) } else { operation_bool(p, true, token) };
        append_child(p, nested, operation_variant_arm(p, v.token, if v.first >= 0 { right_name } else { -1 }, by_ref, same_right));
        operation_false_wildcard(p, nested, token);
        append_child(p, outer, operation_variant_arm(p, v.token, if v.first >= 0 { left_name } else { -1 }, by_ref, nested));
        variant = v.next;
    }
    operation_return(p, body, outer, token);
}
// The tag width of a compiler-made `==` over two values of one enum whose
// variants carry no payload, or -1. Backends compare the tags in place of
// calling the function.
fn operation_tag_equality(p: Program&, function: i64) -> i64 {
    if function < 0 || (p.nodes[function].flags & F_SYNTHETIC) == 0 || p.nodes[function].aux != T_EQ { return -1; }
    let first = p.nodes[function].first; if first < 0 { return -1; }
    let second = p.nodes[first].next; if second < 0 || p.nodes[second].next >= 0 { return -1; }
    let left = p.nodes[first].type_id; let right = p.nodes[second].type_id; if left < 0 || right < 0 { return -1; }
    let t = p.types[left]; let other = p.types[right];
    if t.kind != TY_ENUM || other.kind != TY_ENUM || t.declaration != other.declaration ||
       ((t.flags | other.flags) & F_VARIABLE_MODE) != 0 || t.length_storage < 1 || t.length_storage > 2 || other.length_storage != t.length_storage { return -1; }
    var variant = p.types[left].first;
    while variant >= 0 { if p.nodes[variant].first >= 0 { return -1; } variant = p.nodes[variant].next; }
    return t.length_storage;
}
// The variant a payload-free enum operand names, or -1 for any other value.
fn operation_named_variant(p: Program&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if (n.kind == N_RECORD || n.kind == N_MEMBER) && n.first < 0 && n.symbol >= 0 && n.symbol < p.nodes.len && p.nodes[n.symbol].kind == N_VARIANT { return n.symbol; }
    return -1;
}
fn operation_enum_variant_body(p: Program&, body: i64, enum_type: i64, variant_type: i64, enum_param: i64, variant_param: i64, token: i64) {
    var variant = p.types[enum_type].first;
    while variant >= 0 {
        let vt = p.nodes[variant].type_id;
        if vt >= 0 && p.types[vt].declaration == p.types[variant_type].declaration { break; }
        variant = p.nodes[variant].next;
    }
    if variant < 0 { operation_return(p, body, operation_bool(p, false, token), token); return; }
    let v = p.nodes[variant]; let by_ref = (p.types[enum_type].flags & F_VARIABLE_MODE) != 0;
    let outer = new_node(p, N_MATCH, token); p.nodes[outer].left = operation_ident(p, enum_param) as i32;
    let payload_name = if v.first >= 0 { operation_name(p, token, "__goose_variant_payload") } else { -1 };
    let arm_right = if v.first >= 0 { operation_binary(p, T_EQ, operation_ident(p, payload_name), operation_ident(p, variant_param), token) } else { operation_bool(p, true, token) };
    append_child(p, outer, operation_variant_arm(p, v.token, payload_name, by_ref, arm_right));
    operation_false_wildcard(p, outer, token);
    operation_return(p, body, outer, token);
}
fn operation_function(p: Program&, left_type: i64, right_type: i64, result_type: i64, op: i64, token: i64) -> i64 {
    let name = operation_name(p, token, "__goose_operation"); let a = operation_name(p, token, "__goose_a"); let b = operation_name(p, token, "__goose_b");
    let function_node = new_node(p, N_FUNCTION, name); p.nodes[function_node].flags = F_SYNTHETIC | F_RECURSIVE; p.nodes[function_node].aux = op as i32;
    let parameter = new_node(p, N_PARAM, a); p.nodes[parameter].type_id = left_type as i32; append_child(p, function_node, parameter);
    if right_type >= 0 { let second = new_node(p, N_PARAM, b); p.nodes[second].type_id = right_type as i32; append_child(p, function_node, second); }
    var returned = result_type; if op == T_EQ { returned = TYPE_BOOL; }
    p.nodes[function_node].left = operation_type(p, returned, token) as i32;
    let body = new_node(p, N_BLOCK, token); p.nodes[function_node].right = body as i32;
    let t = p.types[result_type];
    if t.kind == TY_ARRAY || t.kind == TY_SLICE { operation_array_body(p, body, result_type, a, b, left_type, right_type, op, token); }
    else if t.kind == TY_ENUM {
        let lv = operation_value_type(p, left_type); let rv = operation_value_type(p, right_type);
        if p.types[lv].kind == TY_STRUCT { operation_enum_variant_body(p, body, result_type, lv, b, a, token); }
        else if p.types[rv].kind == TY_STRUCT { operation_enum_variant_body(p, body, result_type, rv, a, b, token); }
        else { operation_enum_body(p, body, result_type, a, b, token); }
    }
    else { operation_record_body(p, body, result_type, a, b, left_type, right_type, op, token); }
    return function_node;
}
