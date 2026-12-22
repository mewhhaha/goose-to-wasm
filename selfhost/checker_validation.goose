import model;
import thread_plan;
import checker_rendering;

// A root owner is owned only by a local or global variable (upstream
// ValidateType: VT_LOCAL, VT_GLOBAL and VT_POINTEE); position names the
// rejected place for the suggestion.
fn validation_root_placement(p: Program&, type_id: i64, token: i64, position: u8[:]) {
    var owner = type_id;
    if owner >= 0 && (p.types[owner].kind == TY_ARRAY || p.types[owner].kind == TY_SLICE) && same_bytes(position, "nested") { owner = p.types[owner].element; }
    if !root_struct_type(p, owner) { return; }
    var message: u8[>..] = []; message.append("root struct "); render_type_name(p, owner, message);
    message.append(" can only be owned by a local or global variable; ");
    if same_bytes(position, "parameter") { message.append("pass it by reference instead"); }
    else if same_bytes(position, "result") { message.append("return a reference instead"); }
    else { message.append("nested root owners are not supported"); }
    diagnose(p, token, message);
}

// Checked-node invariants are independent of overload selection and flow joins.
recursive fn validation_size_class(p: Program&, type_id: i64, depth: i64 = 0) -> i64 {
    if type_id < 0 || depth > 64 { return 0; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) == 0 { return 0; }
    if t.storage == 1 || t.kind == TY_REF && t.length_storage == 0 { return 1; }
    if t.kind == TY_ARRAY {
        if t.array_kind == A_GROW || t.array_kind == A_GROWSHRINK { return 2; }
        if t.array_kind == A_VAR || t.array_kind == A_LIMITED && t.count < 0 { return 1; }
        return validation_size_class(p, t.element, depth + 1);
    }
    var result = 0;
    if t.kind == TY_ENUM { result = 1; }
    if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        var field = t.first;
        while field >= 0 {
            let size_class = validation_size_class(p, p.nodes[field].type_id, depth + 1);
            if size_class > result { result = size_class; }
            field = p.nodes[field].next;
        }
    }
    return result;
}
inline fn validation_optional(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let tid = p.nodes[node].type_id as i64;
    return tid > TYPE_STRING && p.types[tid].kind == TY_REF && (p.types[tid].flags & TF_OPTIONAL) != 0;
}
fn validation_builtin(p: Program&, node: i64, index: i64) -> bool {
    if node < 0 || p.nodes[node].kind != N_CALL { return false; }
    let symbol = p.nodes[node].symbol;
    return symbol >= 0 && (p.symbols[symbol].flags & S_BUILTIN) != 0 && p.symbols[symbol].index == index;
}
fn validation_storage_value(p: Program&, node: i64) -> bool {
    if node < 0 || p.nodes[node].type_id < 0 { return false; }
    if validation_builtin(p, node, 15) { return false; }
    let n: const Node& = p.nodes[node]; var type_id: i64 = n.type_id;
    if p.types[type_id].kind == TY_REF {
        type_id = p.types[type_id].element;
        return validation_size_class(p, type_id) > 0;
    }
    if n.kind == N_NAME || n.kind == N_MEMBER || n.kind == N_INDEX ||
       n.kind == N_UNARY && n.integer == T_MUL {
        return validation_size_class(p, type_id) > 0;
    }
    return false;
}
recursive fn validation_contains_binding(p: Program&, node: i64, symbol: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 128 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT { return false; }
    if n.kind == N_VARIABLE && n.symbol == symbol { return true; }
    var child = n.first;
    while child >= 0 {
        if p.nodes[child].symbol == symbol && n.kind == N_VARIABLE { return true; }
        if validation_contains_binding(p, child, symbol, depth + 1) { return true; }
        child = p.nodes[child].next;
    }
    return validation_contains_binding(p, n.left, symbol, depth + 1) ||
        validation_contains_binding(p, n.right, symbol, depth + 1) ||
        validation_contains_binding(p, n.third, symbol, depth + 1);
}
fn validation_fresh_local(p: Program&, expression: i64, owner: i64) -> bool {
    let n: const Node& = p.nodes[expression];
    if n.kind != N_NAME || n.symbol < 0 { return false; }
    let s: const Symbol& = p.symbols[n.symbol];
    if s.type_id < 0 || p.types[s.type_id].kind == TY_REF || (s.flags & (S_PARAMETER | S_GLOBAL)) != 0 { return false; }
    return validation_contains_binding(p, owner, n.symbol);
}
recursive fn validation_control_value(p: Program&, expression: i64, owner: i64) {
    if expression < 0 || owner < 0 || p.nodes[owner].type_id == TYPE_VOID || (p.nodes[owner].flags & F_REFERENCE_CONTEXT) != 0 { return; }
    if p.nodes[expression].kind == N_NAME && (p.nodes[expression].flags & F_RETURN_MOVE) != 0 { return; }
    if validation_storage_value(p, expression) && !validation_fresh_local(p, expression, owner) {
        diagnose(p, p.nodes[expression].token, "non-fixed storage requires explicit copy in a control-flow value");
    }
}

struct ValidationRoot { symbol: i64 = -1, path: u64 = 0 }
recursive fn validation_root(p: Program&, node: i64, depth: i64 = 0) -> ValidationRoot {
    if node < 0 || depth > 64 { return ValidationRoot {}; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_UNARY && (n.integer == T_BITAND || n.integer == T_MUL) {
        return validation_root(p, n.left, depth + 1);
    }
    if n.kind == N_SLICE { return validation_root(p, n.left, depth + 1); }
    if n.kind == N_NAME && n.symbol >= 0 {
        let symbol: const Symbol& = p.symbols[n.symbol];
        if symbol.type_id < 0 { return ValidationRoot {}; }
        let t: const Type& = p.types[symbol.type_id];
        if t.kind == TY_REF || t.kind == TY_SLICE {
            if (symbol.flags & (S_PARAMETER | S_MUTABLE)) != 0 || symbol.node < 0 { return ValidationRoot {}; }
            if p.nodes[symbol.node].kind == N_VARIABLE {
                return validation_root(p, p.nodes[symbol.node].right, depth + 1);
            }
            return ValidationRoot {};
        }
        return ValidationRoot { symbol: n.symbol };
    }
    if n.kind == N_MEMBER && n.symbol >= 0 && n.type_id >= 0 {
        if p.types[n.type_id].kind == TY_REF { return ValidationRoot {}; }
        var root = validation_root(p, n.left, depth + 1);
        root.path = root.path * 1099511628211 + (p.nodes[n.symbol].token + 1) as u64;
        return root;
    }
    return ValidationRoot {};
}
recursive fn validation_pool_root(p: Program&, pool: i64, depth: i64 = 0) -> ValidationRoot {
    if pool >= 0 && pool < p.symbols.len && depth < 64 && p.symbols[pool].component_owner >= 0 && p.symbols[pool].component >= 0 {
        var root = validation_pool_root(p, p.symbols[pool].component_owner, depth + 1);
        root.path = root.path * 1099511628211 + (p.nodes[p.symbols[pool].component].token + 1) as u64;
        return root;
    }
    return ValidationRoot { symbol: pool };
}
recursive fn validation_element_owner(p: Program&, node: i64, depth: i64 = 0) -> ValidationRoot {
    if node < 0 || depth > 64 { return ValidationRoot {}; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_UNARY && (n.integer == T_BITAND || n.integer == T_MUL) {
        return validation_element_owner(p, n.left, depth + 1);
    }
    if n.kind == N_INDEX {
        var array: i64 = p.nodes[n.left].type_id;
        while array >= 0 && p.types[array].kind == TY_REF { array = p.types[array].element; }
        if array >= 0 && (p.types[array].kind == TY_ARRAY || p.types[array].kind == TY_SLICE) {
            let storage = p.types[array].element;
            if storage >= 0 && p.types[storage].kind == TY_REF {
                // An indexed reference slot yields its pointee. Only a
                // pool-relative reference names the owner syntactically.
                return validation_pool_root(p, p.types[storage].pool);
            }
        }
        return validation_root(p, n.left);
    }
    if n.kind == N_MEMBER && n.symbol >= 0 && n.symbol < p.nodes.len && p.nodes[n.symbol].kind == N_FIELD {
        let storage = p.nodes[n.symbol].type_id;
        if storage >= 0 && p.types[storage].kind == TY_REF && p.types[storage].length_storage >= 0 {
            return validation_pool_root(p, p.types[storage].pool);
        }
    }
    if n.kind == N_NAME && n.symbol >= 0 {
        let symbol: const Symbol& = p.symbols[n.symbol];
        if symbol.type_id >= 0 && p.types[symbol.type_id].kind == TY_REF &&
           (symbol.flags & (S_PARAMETER | S_MUTABLE)) == 0 && symbol.node >= 0 &&
           p.nodes[symbol.node].kind == N_VARIABLE {
            return validation_element_owner(p, p.nodes[symbol.node].right, depth + 1);
        }
    }
    return ValidationRoot {};
}
recursive fn validation_index_of(p: Program&, node: i64) {
    let receiver = p.nodes[node].first;
    if receiver < 0 { return; }
    let argument = p.nodes[receiver].next;
    if argument < 0 { return; }
    // Three-argument index_of(r, msg) checks membership at run time (upstream 892d6a1).
    if p.nodes[argument].next >= 0 { return; }
    let array = validation_root(p, receiver); let owner = validation_element_owner(p, argument);
    if array.symbol >= 0 && owner.symbol >= 0 &&
       (array.symbol != owner.symbol || array.path != owner.path) {
        diagnose(p, p.nodes[argument].token, "index_of requires an element of the receiver array");
    }
}
recursive fn validation_array_length(p: Program&, node: i64) {
    let n: const Node& = p.nodes[node]; let t: const Type& = p.types[n.type_id];
    if t.kind != TY_ARRAY || t.array_kind != A_VAR && t.array_kind != A_LIMITED ||
       t.length_storage < 1 || t.length_storage > 4 { return; }
    var count = 0;
    if n.right >= 0 {
        if p.nodes[n.right].kind != N_INTEGER { return; }
        count = p.nodes[n.right].integer;
    } else {
        var child = n.first;
        while child >= 0 { count += 1; child = p.nodes[child].next; }
    }
    let maximum = (1 as i64 << (t.length_storage * 8)) - 1;
    if count > maximum { diagnose(p, n.token, "array length exceeds storage range"); }
}

fn validation_varint(p: Program&, type_id: i64) -> bool {
    return type_id >= 0 && p.types[type_id].kind == TY_INT && p.types[type_id].storage == 1;
}
fn validation_value_type(p: Program&, type_id: i64, token: i64) {
    if validation_varint(p, type_id) {
        diagnose(p, token, "varint is a storage type: only fields and array elements");
    }
}

fn validation_zero_layout(p: Program&, type_id: i64) -> bool {
    if type_id < 0 { return false; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_ARRAY && (t.array_kind == A_FIXED || t.array_kind == A_LIMITED) && t.count == 0 { return true; }
    if t.kind != TY_STRUCT || t.declaration < 0 || t.size < 0 || p.nodes[t.declaration].kind != N_VARIANT { return false; }
    var field = t.first;
    while field >= 0 {
        let f: const Node& = p.nodes[field];
        if (f.flags & F_PAD) == 0 || f.aux > 0 { return false; }
        field = f.next;
    }
    return true;
}

recursive fn validation_element_layout(p: Program&, type_id: i64, token: i64) {
    if type_id < 0 { return; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_ARRAY && t.size > MAX_VALUE_BYTES {
        diagnose(p, token, "array layout exceeds the 2^48 limit on bytes or elements");
    }
    if t.kind == TY_ARRAY || t.kind == TY_SLICE { validation_root_placement(p, type_id, token, "nested"); }
    if (t.kind == TY_ARRAY || t.kind == TY_SLICE) && validation_zero_layout(p, t.element) {
        diagnose(p, token, "array and slice elements cannot use zero-length arrays or empty variant types");
    }
    if (t.kind == TY_ARRAY || t.kind == TY_SLICE) && t.element >= 0 && p.types[t.element].kind == TY_FN {
        diagnose(p, token, "function values cannot be stored in arrays or slices");
    }
}

fn validation_array_type(p: Program&, node: i64) -> i64 {
    if node < 0 { return -1; }
    var type_id: i64 = p.nodes[node].type_id;
    while type_id >= 0 && p.types[type_id].kind == TY_REF { type_id = p.types[type_id].element; }
    if type_id >= 0 && (p.types[type_id].kind == TY_ARRAY || p.types[type_id].kind == TY_SLICE) { return type_id; }
    return -1;
}
// Element layouts are stable throughout this validation range. Reuse
// the size classification across all indexing and pop sites of a type.
fn validation_variable_elements(p: Program&, array: i64, cache: u8[:]) -> bool {
    if array < 0 { return false; }
    if array >= cache.len { return validation_size_class(p, p.types[array].element) > 0; }
    if cache[array] == 0 {
        cache[array] = if validation_size_class(p, p.types[array].element) > 0 { 2 } else { 1 };
    }
    return cache[array] == 2;
}
recursive fn validation_array_operation(p: Program&, node: i64, cache: u8[:]) {
    let n: const Node& = p.nodes[node];
    if n.kind == N_INDEX {
        if (n.flags & F_SYNTHETIC) != 0 { return; }
        let array = validation_array_type(p, n.left);
        if validation_variable_elements(p, array, cache) {
            diagnose(p, n.token, "arrays of variable-size elements can only be iterated, not indexed");
        }
        return;
    }
    if n.kind != N_CALL || n.symbol < 0 || (p.symbols[n.symbol].flags & S_BUILTIN) == 0 { return; }
    let builtin = p.symbols[n.symbol].index;
    if builtin == 26 || builtin == 27 {
        let array = validation_array_type(p, n.first);
        if validation_variable_elements(p, array, cache) {
            diagnose(p, n.token, "pop and pop_n require fixed-size elements");
        }
    } else if builtin == 24 || builtin == 30 || builtin == 31 {
        if n.first < 0 { return; }
        let array = validation_array_type(p, n.first);
        if array < 0 || !validation_variable_elements(p, array, cache) { return; }
        let value = p.nodes[n.first].next;
        if value >= 0 && validation_storage_value(p, value) {
            diagnose(p, p.nodes[value].token, "non-fixed storage requires explicit copy when constructing an element");
        }
    }
}
recursive fn validation_frozen(p: Program&, type_id: i64, depth: i64 = 0) -> bool {
    if type_id < 0 || depth > 64 { return false; }
    if validation_size_class(p, type_id) == 2 { return false; }
    let t: const Type& = p.types[type_id];
    if t.storage == 1 || t.kind == TY_REF && t.length_storage == 0 { return true; }
    if t.kind == TY_ARRAY { return t.array_kind == A_VAR; }
    // A variable-mode ADT is frozen whatever its payloads hold (§4.4); one
    // holding a resizable tail is assignable, as returned above.
    if t.kind == TY_ENUM { return (t.flags & F_VARIABLE_MODE) != 0; }
    if t.kind == TY_STRUCT {
        var field = t.first;
        while field >= 0 {
            if validation_frozen(p, p.nodes[field].type_id, depth + 1) { return true; }
            field = p.nodes[field].next;
        }
    }
    return false;
}
fn validation_temporary_write(p: Program&, node: i64, rebind: bool) -> bool {
    var current = node; var slot = rebind;
    while current >= 0 {
        let n: const Node& = p.nodes[current];
        if n.type_id >= 0 && (p.types[n.type_id].kind == TY_REF || p.types[n.type_id].kind == TY_SLICE) && !slot { return false; }
        if n.kind == N_IF || n.kind == N_MATCH || n.kind == N_BLOCK || n.kind == N_LOOP {
            return (n.flags & F_REFERENCE_CONTEXT) == 0;
        }
        if n.kind != N_MEMBER && n.kind != N_INDEX && n.kind != N_SLICE && n.kind != N_UNARY { return false; }
        current = n.left; slot = false;
    }
    return false;
}
recursive fn validation_assignment(p: Program&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.kind != N_ASSIGN || n.left < 0 { return; }
    if validation_temporary_write(p, n.left, n.integer == T_DOTASSIGN) {
        diagnose(p, n.token, "a control-flow value is a read-only temporary"); return;
    }
    var type_id: i64 = p.nodes[n.left].type_id;
    if n.integer == T_DOTASSIGN && type_id >= 0 && (p.types[type_id].kind == TY_REF || p.types[type_id].kind == TY_SLICE) { return; }
    while type_id >= 0 && p.types[type_id].kind == TY_REF { type_id = p.types[type_id].element; }
    if validation_frozen(p, type_id) {
        diagnose(p, n.token, "variable-size storage is frozen at construction: rebuild its container");
    }
}

let V_NONFIXED: i64 = 1;
let V_REFERENCE: i64 = 2;
let V_INDEX: i64 = 4;
let V_PAD: i64 = 8;
let V_UNKNOWN: i64 = 16;
let V_RELATIVE: i64 = 32;
struct ValidationTypeVisit { type_id: i64, size_class: bool }
// References still reach index-qualified types and padding, but the pointee's
// size class does not change the reference's own fixed-size representation.
fn validation_c_properties(p: Program&, type_id: i64, grow_index: bool = false) -> i64 {
    var pending: ValidationTypeVisit[>..] = [ValidationTypeVisit { type_id: type_id, size_class: true }];
    var seen: i64[>..] = [];
    var properties = 0;
    while pending.len > 0 {
        let item = pending.pop();
        if item.type_id < 0 { properties |= V_UNKNOWN; continue; }
        var key = item.type_id * 2; if item.size_class { key += 1; }
        var visited = false;
        for old in seen { if old == key { visited = true; break; } }
        if visited { continue; }
        seen.push(key);
        let t: const Type& = p.types[item.type_id];
        if t.kind == TY_INT {
            // grow_index: a fixed-size array has one length in every thread.
            if t.index_type >= 0 && !(grow_index && type_index_length(p, item.type_id) >= 0) { properties |= V_INDEX; }
            if item.size_class && t.storage == 1 { properties |= V_NONFIXED; }
        } else if t.kind == TY_REF || t.kind == TY_SLICE {
            properties |= V_REFERENCE;
            if t.kind == TY_REF && t.length_storage >= 0 { properties |= V_RELATIVE; }
            if item.size_class && t.kind == TY_REF && t.length_storage == 0 { properties |= V_NONFIXED; }
            pending.push(ValidationTypeVisit { type_id: t.element, size_class: false });
        } else if t.kind == TY_ARRAY {
            if item.size_class && (t.array_kind == A_VAR || t.array_kind == A_GROW ||
               t.array_kind == A_GROWSHRINK || t.array_kind == A_LIMITED && t.count < 0) {
                properties |= V_NONFIXED;
            }
            pending.push(ValidationTypeVisit { type_id: t.element, size_class: false });
        } else if t.kind == TY_STRUCT || t.kind == TY_ENUM {
            // A root owner has no single image, even with flat fields.
            if item.size_class && root_struct_type(p, item.type_id) { properties |= V_NONFIXED; }
            var classify = item.size_class;
            if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) == 0 { classify = false; }
            var field = t.first;
            while field >= 0 {
                let f: const Node& = p.nodes[field];
                if (f.flags & F_PAD) != 0 {
                    if t.kind == TY_STRUCT && t.declaration >= 0 && p.nodes[t.declaration].kind == N_STRUCT {
                        properties |= V_PAD;
                    }
                } else { pending.push(ValidationTypeVisit { type_id: f.type_id, size_class: classify }); }
                field = f.next;
            }
        } else if t.kind != TY_BOOL && t.kind != TY_FLOAT { properties |= V_UNKNOWN; }
    }
    return properties;
}
fn validation_c_value_reason(p: Program&, type_id: i64) -> u8[:] {
    let properties = validation_c_properties(p, type_id);
    if (properties & V_INDEX) != 0 { return "C code is not checked against the array an index type names"; }
    if type_id < 0 { return "the C value needs a concrete type"; }
    let t: const Type& = p.types[type_id];
    if validation_varint(p, type_id) { return "varints have no C form"; }
    if t.kind == TY_REF || t.kind == TY_SLICE { return "nested references and slices do not cross"; }
    if (properties & V_NONFIXED) != 0 { return "only fixed-size values cross by value"; }
    if (properties & V_REFERENCE) != 0 { return "values holding references do not cross"; }
    if (properties & V_UNKNOWN) != 0 { return "the C value needs a concrete fixed-size type"; }
    return "";
}
fn validation_c_param_reason(p: Program&, type_id: i64) -> u8[:] {
    if type_id < 0 { return "parameter needs a type"; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_REF {
        if (t.flags & TF_OPTIONAL) != 0 || t.length_storage >= 0 { return "only plain references cross"; }
        // A resizable crosses as its header, and C sees its elements as
        // blocks of their packed size (upstream ExternParamOk).
        if t.element >= 0 {
            let sub: const Type& = p.types[t.element];
            if sub.kind == TY_ARRAY && sub.array_kind == A_GROW && sub.element >= 0 { return validation_c_value_reason(p, sub.element); }
        }
        return validation_c_value_reason(p, t.element);
    }
    if t.kind == TY_SLICE { return validation_c_value_reason(p, t.element); }
    return validation_c_value_reason(p, type_id);
}
fn validation_c_nested_ref(p: Program&, syntax: i64) -> bool {
    // Alias expansion can hide an outer reference in the written signature.
    var current = syntax; var seen: i64[>..] = [];
    while current >= 0 {
        for old in seen { if old == current { return false; } }
        seen.push(current);
        let n: const Node& = p.nodes[current];
        if n.kind == N_TYPE_REF {
            return n.left >= 0 && p.nodes[n.left].type_id >= 0 && p.types[p.nodes[n.left].type_id].kind == TY_REF;
        }
        if n.kind != N_TYPE_NAME || n.symbol < 0 { return false; }
        let declaration = p.symbols[n.symbol].node;
        if declaration < 0 || p.nodes[declaration].kind != N_ALIAS { return false; }
        current = p.nodes[declaration].left;
    }
    return false;
}
fn validation_c_identifier(name: u8[:]) -> bool {
    if name.len == 0 || name[0] >= 48 && name[0] <= 57 { return false; }
    for c in name {
        if c != 95 && !(c >= 48 && c <= 57) && !(c >= 65 && c <= 90) && !(c >= 97 && c <= 122) { return false; }
    }
    return true;
}
fn validation_c_keyword(name: u8[:]) -> bool {
    for keyword in ["auto", "break", "case", "char", "const", "continue", "default", "do", "double",
        "else", "enum", "extern", "float", "for", "goto", "if", "inline", "int", "long",
        "register", "restrict", "return", "short", "signed", "sizeof", "static", "struct",
        "switch", "typedef", "union", "unsigned", "void", "volatile", "while", "_Alignas",
        "_Alignof", "_Atomic", "_Bool", "_Complex", "_Generic", "_Imaginary", "_Noreturn",
        "_Static_assert", "_Thread_local"] {
        if same_bytes(name, keyword) { return true; }
    }
    return false;
}
fn validation_extern_diagnostic(p: Program&, function_node: i64, parameter: i64, reason: u8[:]) {
    var message: u8[>..] = [];
    if (p.nodes[function_node].flags & F_EXPORT) != 0 { message.append("export fn "); }
    else { message.append("extern fn "); }
    message.append(token_text(p, p.nodes[function_node].token));
    if parameter >= 0 { message.append(": parameter "); message.append(token_text(p, p.nodes[parameter].token)); }
    message.append(": "); message.append(reason);
    diagnose(p, p.nodes[function_node].token, message);
}
fn validation_extern_padding(p: Program&, function_node: i64, parameter: i64, type_id: i64) {
    if p.nodes[function_node].aux < 0 || type_id < 0 { return; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_REF || t.kind == TY_SLICE { return; }
    if (validation_c_properties(p, type_id) & V_PAD) != 0 {
        validation_extern_diagnostic(p, function_node, parameter,
            "a struct with pad passes by value unlike the library's own struct; pass it by reference");
    }
}
recursive fn validation_function(p: Program&, node: i64) {
    let n: const Node& = p.nodes[node];
    // WebAssembly exports can have multiple results. The C boundary
    // requires an explicit signature even for an unused export (§7.11).
    let exported = p.c_target && (n.flags & F_EXPORT) != 0;
    if exported {
        if n.third >= 0 || (n.flags & F_GENERIC) != 0 {
            validation_extern_diagnostic(p, node, -1, "cannot be generic"); return;
        }
        if n.left < 0 && n.type_id >= 0 && p.types[n.type_id].element > TYPE_VOID {
            validation_extern_diagnostic(p, node, -1, "a returned value needs an explicit result type");
        }
    }
    // Generic declarations are checked when instantiated. Their concrete
    // clones retain the origin, so an attempted generic extern call is still
    // refused even though its argument types have become concrete.
    if n.third >= 0 || (n.flags & F_GENERIC) != 0 { return; }
    // An unreached library signature is never prepared.
    if n.type_id < 0 && library_node(p, node) { return; }
    let external = (n.flags & F_EXTERN) != 0;
    if external {
        var original = node_origin(p, node);
        while original >= 0 && (p.nodes[original].kind == N_FUNCTION || p.nodes[original].kind == N_FUNCTION_VALUE) {
            if p.nodes[original].third >= 0 || (p.nodes[original].flags & F_GENERIC) != 0 {
                validation_extern_diagnostic(p, node, -1, "cannot be generic"); return;
            }
            original = node_origin(p, original);
        }
        var name = token_text(p, n.token);
        if n.integer >= 0 {
            let token: const Token& = p.tokens[n.integer];
            if token.text_len == 0 { p.nodes[node].integer = -1; }
            else { name = p.text[token.text_start..token.text_start + token.text_len]; }
        }
        if !validation_c_identifier(name) { validation_extern_diagnostic(p, node, -1, "C symbol is not a C identifier"); }
        else if validation_c_keyword(name) { validation_extern_diagnostic(p, node, -1, "C symbol is a C keyword"); }
    }
    var parameter = n.first;
    while parameter >= 0 {
        let param: const Node& = p.nodes[parameter];
        validation_value_type(p, param.type_id, param.token);
        validation_root_placement(p, param.type_id, param.token, "parameter");
        if param.type_id >= 0 && p.types[param.type_id].kind == TY_ARRAY && type_holds_linear(p, p.types[param.type_id].element) {
            diagnose(p, param.token, "an array of linear-holding elements cannot pass by value; pass it by reference (&)");
        }
        if external || exported {
            let reason = validation_c_param_reason(p, param.type_id);
            if param.left < 0 { validation_extern_diagnostic(p, node, parameter, "parameter needs a type"); }
            else if exported && param.right >= 0 { validation_extern_diagnostic(p, node, parameter, "cannot have a default"); }
            else if exported && param.type_id >= 0 && p.types[param.type_id].kind == TY_REF && p.types[param.type_id].element >= 0 &&
                    p.types[p.types[param.type_id].element].kind == TY_ARRAY && p.types[p.types[param.type_id].element].array_kind == A_GROW {
                validation_extern_diagnostic(p, node, parameter, "builders and reusable pools cannot cross an export");
            }
            else if validation_c_nested_ref(p, param.left) {
                validation_extern_diagnostic(p, node, parameter, "nested references and slices do not cross");
            }
            else if reason.len > 0 { validation_extern_diagnostic(p, node, parameter, reason); }
            else if external { validation_extern_padding(p, node, parameter, param.type_id); }
        }
        parameter = param.next;
    }
    var result = n.left; var results = 0;
    while result >= 0 {
        let type_id = p.nodes[result].type_id;
        validation_value_type(p, type_id, p.nodes[result].token);
        validation_root_placement(p, type_id, p.nodes[result].token, "result");
        if type_id >= 0 && p.types[type_id].kind == TY_ARRAY && type_holds_linear(p, p.types[type_id].element) {
            diagnose(p, p.nodes[result].token, "an array of linear-holding elements cannot be returned by value");
        }
        if exported && type_id >= 0 && p.types[type_id].kind == TY_SLICE {
            if (p.types[type_id].flags & TF_CONST) == 0 || p.types[type_id].element != TYPE_U8 {
                validation_extern_diagnostic(p, node, -1, "only a read-only byte slice may be returned to C");
            }
        } else if external || exported {
            let reason = validation_c_value_reason(p, type_id);
            if reason.len > 0 { validation_extern_diagnostic(p, node, -1, reason); }
            else if external { validation_extern_padding(p, node, -1, type_id); }
        }
        results += 1; result = p.nodes[result].next;
    }
    if (external || exported) && results > 1 { validation_extern_diagnostic(p, node, -1, "returns at most one value"); }
}

struct ValidationThreadFamily { worker: i64 = -1, count: i64 = 0 }
fn validation_thread_family(p: Program&, argument: i64) -> ValidationThreadFamily {
    if argument < 0 || p.nodes[argument].kind != N_NAME { return ValidationThreadFamily {}; }
    var symbol = p.nodes[argument].symbol;
    if symbol < 0 { return ValidationThreadFamily {}; }
    if (p.symbols[symbol].flags & S_FUNCTION) == 0 {
        // A compile-time function parameter keeps the bound function's type,
        // whose declaration identifies the original overload family.
        let type_id = p.symbols[symbol].type_id;
        if type_id < 0 || p.types[type_id].kind != TY_FN { return ValidationThreadFamily {}; }
        let bound = p.types[type_id].declaration;
        if bound < 0 || p.nodes[bound].kind != N_FUNCTION || p.nodes[bound].symbol < 0 { return ValidationThreadFamily {}; }
        symbol = p.nodes[bound].symbol;
    }
    var declaration = p.symbols[symbol].node;
    while declaration >= 0 && node_origin(p, declaration) >= 0 {
        let original = node_origin(p, declaration);
        if p.nodes[original].kind != N_FUNCTION { break; }
        declaration = original;
    }
    if declaration >= 0 && p.nodes[declaration].symbol >= 0 { symbol = p.nodes[declaration].symbol; }
    let family: const Symbol& = p.symbols[symbol]; var result = ValidationThreadFamily {};
    // A generic function parameter may name an entire overload family. The
    // worker arguments never select among that family's thread declarations.
    for candidate, index in p.symbols {
        if candidate.scope == family.scope && (candidate.flags & S_FUNCTION) != 0 &&
           same_name(p, candidate.name_token, family.name_token) && candidate.node >= 0 &&
           (p.nodes[candidate.node].flags & F_THREAD) != 0 {
            if result.worker < 0 { result.worker = index; }
            result.count += 1;
        }
    }
    return result;
}
fn validation_resolve_thread(p: Program&, argument: i64) -> i64 {
    return validation_thread_family(p, argument).worker;
}
recursive fn validation_thread_signature(p: Program&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.symbol >= 0 && p.symbols[n.symbol].scope == 0 && token_is(p, n.token, "main") {
        diagnose(p, n.token, "fn main must be an ordinary function, not a thread_fn");
    }
    if n.third >= 0 || (n.flags & F_GENERIC) != 0 { diagnose(p, n.token, "thread_fn cannot be generic and needs fully typed parameters"); }
    if n.left >= 0 { diagnose(p, n.token, "thread_fn cannot return values"); }
    var parameter = n.first;
    while parameter >= 0 {
        let param: const Node& = p.nodes[parameter];
        if param.left < 0 || param.type_id < 0 { diagnose(p, param.token, "thread_fn needs fully typed parameters"); }
        else {
            let properties = validation_c_properties(p, param.type_id);
            if (properties & V_REFERENCE) != 0 || type_holds_linear(p, param.type_id) { diagnose(p, param.token, "thread_fn parameters must be flat"); }
            if (properties & V_UNKNOWN) != 0 { diagnose(p, param.token, "thread_fn parameters need concrete stored value types"); }
        }
        parameter = param.next;
    }
}
fn validation_thread_call_target(p: Program&, node: i64, symbol: i64) {
    if symbol < 0 || (p.symbols[symbol].flags & S_FUNCTION) == 0 { return; }
    let function_node = p.symbols[symbol].node;
    if function_node >= 0 && (p.nodes[function_node].flags & F_THREAD) != 0 {
        diagnose(p, p.nodes[node].token, "thread_fn is spawned with thread_spawn, not called");
    }
}
fn validation_thread_transfer(p: Program&, node: i64, type_id: i64) {
    if type_id >= 0 && (validation_c_properties(p, type_id, true) & V_INDEX) != 0 {
        diagnose(p, p.nodes[node].token, "index types cannot pass between threads: each program has its own copy of the named array");
    }
}
recursive fn validation_thread_call(p: Program&, node: i64, builtin: i64) {
    let n: const Node& = p.nodes[node];
    validation_thread_call_target(p, node, n.symbol);
    if (n.flags & F_DISPATCH) != 0 {
        var arm = n.third;
        while arm >= 0 { validation_thread_call_target(p, node, p.nodes[arm].symbol); arm = p.nodes[arm].next; }
    }
    if builtin < 0 { return; }
    if builtin == 7 || builtin == 8 {
        let family = validation_thread_family(p, n.first);
        if family.count > 1 { diagnose(p, n.token, "ambiguous thread_spawn: more than one thread_fn has that name"); }
        else if family.worker < 0 { diagnose(p, n.token, "thread_spawn's first argument names a thread_fn"); }
        if family.worker >= 0 {
            var param = p.nodes[p.symbols[family.worker].node].first;
            while param >= 0 { validation_thread_transfer(p, node, p.nodes[param].type_id); param = p.nodes[param].next; }
        }
    } else if builtin == 10 && n.first >= 0 {
        validation_thread_transfer(p, node, p.nodes[n.first].type_id);
    } else if (builtin == 11 || builtin == 12 || builtin == 13) && n.left >= 0 {
        let argument = p.nodes[n.left].first;
        if argument >= 0 { validation_thread_transfer(p, node, p.nodes[argument].type_id); }
    }
}
// The lifetime pass publishes -2 only for exact static/null roots. A type's
// const qualifier says nothing about whether it points into another global.
fn check_validate_thread_globals(p: Program&) {
    var globals: bool[>..] = [];
    for s_id in 0..p.symbols.len {
        let sym: const Symbol& = p.symbols[s_id];
        if (sym.flags & S_FUNCTION) == 0 || sym.node < 0 { continue; }
        let function_node = sym.node;
        if p.nodes[function_node].symbol != s_id { continue; }
        let n: const Node& = p.nodes[function_node];
        if n.kind != N_FUNCTION || (n.flags & (F_THREAD | F_CHECKED)) != (F_THREAD | F_CHECKED) { continue; }
        thread_globals(p, function_node, globals, true);
        for used, symbol in globals {
            if !used { continue; }
            let global: const Symbol& = p.symbols[symbol];
            if root_struct_type(p, global.type_id) {
                var message: u8[>..] = []; message.append("thread programs cannot copy root global "); message.append(token_text(p, global.name_token));
                message.append(" (reached from thread_fn "); message.append(token_text(p, n.token)); message.append("); construct worker-local state instead");
                diagnose(p, global.name_token, message); continue;
            }
            let properties = validation_c_properties(p, global.type_id);
            if (properties & V_REFERENCE) == 0 && !type_holds_linear(p, global.type_id) { continue; }
            if !type_holds_linear(p, global.type_id) && (global.flags & S_MUTABLE) == 0 && global.provenance == -2 && (properties & V_RELATIVE) == 0 { continue; }
            var message: u8[>..] = []; message.append("thread programs may access only flat globals, and let globals whose references lead only to static data: ");
            message.append(token_text(p, global.name_token)); message.append(" holds references");
            if (global.flags & S_MUTABLE) != 0 { message.append(" and is a var"); }
            message.append(" (reached from thread_fn "); message.append(token_text(p, n.token)); message.append(")");
            diagnose(p, global.name_token, message);
        }
    }
}
fn validation_index_owners(p: Program&) {
    var seen: bool[>..] = []; seen.resize(p.symbols.len, false);
    for tid in 0..p.types.len {
        let t: const Type& = p.types[tid];
        if t.kind != TY_INT || t.index_type < 0 || t.pool < 0 || t.pool >= p.symbols.len { continue; }
        let owner: const Symbol& = p.symbols[t.pool];
        if seen[t.pool] { continue; }
        seen[t.pool] = true;
        if (owner.flags & S_GLOBAL) == 0 {
            diagnose(p, owner.name_token, "the array of an index type must be a global variable");
        } else if type_index_length(p, tid) < 0 && ((owner.flags & S_MUTABLE) == 0 || owner.type_id < 0 ||
            p.types[owner.type_id].kind != TY_ARRAY || p.types[owner.type_id].array_kind != A_GROW) {
            var message: u8[>..] = [];
            message.append("the array of an index type must be a grow-only resizable global var (");
            render_storage_name(p, t.pool, message); message.append(": T[>..]) or a fixed-size global array (");
            render_storage_name(p, t.pool, message); message.append(": T[N])");
            if owner.type_id >= 0 { message.append(", not "); render_type_name(p, owner.type_id, message); }
            diagnose(p, owner.name_token, message);
        } else {
            let element = p.types[owner.type_id].element;
            if (validation_c_properties(p, element) & V_NONFIXED) != 0 {
                diagnose(p, owner.name_token, "the array of an index type holds variable-size elements, which cannot be indexed");
            }
        }
    }
}
fn validation_checkfree(p: Program&, function: i64) -> bool {
    var current = function; var depth = 0;
    while current >= 0 && depth < 64 {
        let n: const Node& = p.nodes[current];
        if (n.flags & F_CHECKFREE) != 0 { return true; }
        if n.symbol < 0 { return false; }
        current = p.symbols[n.symbol].owner; depth += 1;
    }
    return false;
}

fn check_validate_prepare_types_range(p: Program&, first_type: i64, elem_bad: bool[>..]&, has_optional: bool&, has_index_owners: bool&) {
    let type_count = p.types.len;
    elem_bad.resize(type_count, false);
    for tid in first_type..type_count {
        let t: const Type& = p.types[tid];
        if t.kind == TY_REF && (t.flags & TF_OPTIONAL) != 0 { has_optional = true; }
        if t.kind == TY_INT && t.index_type >= 0 && t.pool >= 0 { has_index_owners = true; }
        if t.kind == TY_ARRAY || t.kind == TY_SLICE {
            let elem = t.element;
            if t.size > MAX_VALUE_BYTES || root_struct_type(p, elem) || validation_zero_layout(p, elem) || (elem >= 0 && p.types[elem].kind == TY_FN) {
                elem_bad[tid] = true;
            }
        }
    }
}
fn check_validate_prepare_types(p: Program&, elem_bad: bool[>..]&, has_optional: bool&, has_index_owners: bool&) {
    check_validate_prepare_types_range(p, 0, elem_bad, has_optional, has_index_owners);
}

fn check_validate_nodes_range(p: Program&, first: i64, end: i64, elem_bad: const bool[:], has_optional_in: bool, stop_on_diag: bool, has_export: bool&) -> bool {
    // Keep a small incremental check independent of the total type count.
    var size_cache: u8[>..] = [];
    var opt_type_vec: u8[>..] = [];
    var elem_var_vec: u8[>..] = [];
    let large = end - first > 4096;
    let has_optional = has_optional_in && (!large || p.has_optional_operand || p.diagnostics.len > 0);
    var has_fn_type = !large;
    var has_varint = !large;
    var has_class1 = !large;
    var has_nonfixed = !large;
    var has_var_elem_arr = !large;
    var has_thread_fn = !large;
    var val_bsym_mask: u64 = 0;
    var val_bsym_max: i64 = -1;
    let use_bsym_bloom = large;
    if large {
        let types_ro: const Type[:] = p.types;
        size_cache.resize(types_ro.len, 0);
        elem_var_vec.resize(types_ro.len, 0);
        if has_optional { opt_type_vec.resize(types_ro.len, 0); }
        for tid in 0..types_ro.len {
            let t: const Type& = types_ro[tid];
            let k = t.kind;
            if k == TY_FN { has_fn_type = true; }
            else if k == TY_INT && t.storage == 1 { has_varint = true; has_class1 = true; has_nonfixed = true; }
            else if k == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 { has_class1 = true; has_nonfixed = true; }
            else if k == TY_REF {
                if t.length_storage == 0 { has_class1 = true; has_nonfixed = true; }
                if has_optional && (t.flags & TF_OPTIONAL) != 0 { opt_type_vec[tid] = 1; }
            }
            else if k == TY_ARRAY || k == TY_SLICE {
                if k == TY_ARRAY {
                    let ak = t.array_kind;
                    if ak == A_GROW || ak == A_GROWSHRINK { has_nonfixed = true; }
                    else if ak == A_VAR || (ak == A_LIMITED && t.count < 0) { has_class1 = true; has_nonfixed = true; }
                }
                if t.element > TYPE_STRING && validation_size_class(p, t.element) > 0 {
                    has_var_elem_arr = true;
                    elem_var_vec[t.element] = 1;
                }
            }
        }
        let bsyms: const i64[:] = p.builtin_symbols;
        for bid in [7, 8, 10, 11, 12, 13, 23, 24, 26, 27, 30, 31] {
            if bid < bsyms.len {
                let bsym = bsyms[bid];
                if bsym >= 0 {
                    val_bsym_mask |= (1 as u64) << ((bsym as! u64) & 63);
                    if bsym > val_bsym_max { val_bsym_max = bsym; }
                }
            }
        }
        let syms_ro: const Symbol[:] = p.symbols;
        let nodes_ro: const Node[:] = p.nodes;
        for sid in 0..syms_ro.len {
            if (syms_ro[sid].flags & S_FUNCTION) != 0 {
                let fn_n = syms_ro[sid].node as i64;
                if fn_n >= 0 && fn_n < nodes_ro.len && (nodes_ro[fn_n].flags & F_THREAD) != 0 {
                    has_thread_fn = true; break;
                }
            }
        }
    }
    let opt_type: const u8[:] = opt_type_vec[..];
    let elem_var: const u8[:] = elem_var_vec[..];
    let use_opt_tab = opt_type.len > 0;
    let use_elem_var = elem_var.len > 0;
    var any_elem_bad = false; for b in elem_bad { if b { any_elem_bad = true; break; } }
    var active_mask: u64 = ((1 as u64) << (N_FUNCTION as! u64)) | ((1 as u64) << (N_FUNCTION_VALUE as! u64)) | ((1 as u64) << (N_TYPE_FN as! u64)) |
        ((1 as u64) << (N_CALL as! u64)) | ((1 as u64) << (N_ASSIGN as! u64)) | ((1 as u64) << (N_ARRAY as! u64)) | ((1 as u64) << (N_FILL as! u64));
    if has_fn_type {
        active_mask |= ((1 as u64) << (N_IF as! u64)) | ((1 as u64) << (N_LOOP as! u64)) | ((1 as u64) << (N_FIELD as! u64)) | ((1 as u64) << (N_RETURN as! u64));
    }
    if has_fn_type || has_varint { active_mask |= (1 as u64) << (N_VARIABLE as! u64); }
    if has_varint { active_mask |= ((1 as u64) << (N_FOR as! u64)) | ((1 as u64) << (N_CAST as! u64)); }
    if has_fn_type || has_nonfixed {
        active_mask |= ((1 as u64) << (N_BLOCK as! u64)) | ((1 as u64) << (N_MATCH as! u64)) | ((1 as u64) << (N_BREAK as! u64));
    }
    if has_optional || has_var_elem_arr { active_mask |= (1 as u64) << (N_INDEX as! u64); }
    if any_elem_bad { active_mask |= (1 as u64) << (N_TYPE_ARRAY as! u64); }
    if has_optional { active_mask |= ((1 as u64) << (N_BINARY as! u64)) | ((1 as u64) << (N_UNARY as! u64)) | ((1 as u64) << (N_MEMBER as! u64)) | ((1 as u64) << (N_SLICE as! u64)); }
    let nodes: const Node[:] = p.nodes;
    let types: const Type[:] = p.types;
    let syms: const Symbol[:] = p.symbols;
    let end_n = if end < nodes.len { end } else { nodes.len };
    let first_n = if first < 0 { 0 } else { first };
    for node in first_n..end_n {
        if stop_on_diag && p.diagnostics.len != 0 { return false; }
        let n: const Node& = nodes[node];
        let kind = n.kind; let flags = n.flags; let tid = n.type_id;
        let bad_el = any_elem_bad && tid > TYPE_STRING && tid < elem_bad.len && elem_bad[tid];
        if (kind as! u64) < 64 && ((active_mask >> (kind as! u64)) & 1) == 0 && (flags & F_ARRAY_JOIN) == 0 && !bad_el { continue; }
        if (flags & F_CHECKED) != 0 && tid >= 0 && (flags & F_ARRAY_JOIN) == 0 && !bad_el {
            if kind == N_MEMBER || kind == N_SLICE {
                if has_optional {
                    let l = n.left;
                    if l >= 0 && l < nodes.len {
                        let lt = nodes[l].type_id as i64;
                        if lt > TYPE_STRING && (if use_opt_tab { lt < opt_type.len && opt_type[lt] != 0 } else { lt < types.len && types[lt].kind == TY_REF && (types[lt].flags & TF_OPTIONAL) != 0 }) {
                            diagnose(p, n.token, "optional reference must be narrowed before access");
                        }
                    }
                }
                continue;
            }
            if kind == N_BINARY {
                if has_optional {
                    let l = n.left; let r = n.right;
                    let lt = if l >= 0 && l < nodes.len { nodes[l].type_id as i64 } else { -1 };
                    let rt = if r >= 0 && r < nodes.len { nodes[r].type_id as i64 } else { -1 };
                    let lo = lt > TYPE_STRING && (if use_opt_tab { lt < opt_type.len && opt_type[lt] != 0 } else { lt < types.len && types[lt].kind == TY_REF && (types[lt].flags & TF_OPTIONAL) != 0 });
                    let ro = rt > TYPE_STRING && (if use_opt_tab { rt < opt_type.len && opt_type[rt] != 0 } else { rt < types.len && types[rt].kind == TY_REF && (types[rt].flags & TF_OPTIONAL) != 0 });
                    if lo || ro {
                        var inspect = true;
                        if n.integer == T_DOTEQ || n.integer == T_DOTNEQ || n.integer == T_ANDAND || n.integer == T_OROR { inspect = false; }
                        if (n.integer == T_EQ || n.integer == T_NEQ) && l >= 0 && r >= 0 &&
                           (nodes[l].kind == N_NULL || nodes[r].kind == N_NULL) { inspect = false; }
                        if inspect { diagnose(p, n.token, "optional reference must be narrowed before a value operation"); }
                    }
                }
                continue;
            }
            if kind == N_UNARY {
                if has_optional {
                    let op = n.integer;
                    if op == T_MUL || op == T_MINUS || op == T_BITNOT || op == T_INC || op == T_DEC {
                        let l = n.left;
                        if l >= 0 && l < nodes.len {
                            let lt = nodes[l].type_id as i64;
                            if lt > TYPE_STRING && (if use_opt_tab { lt < opt_type.len && opt_type[lt] != 0 } else { lt < types.len && types[lt].kind == TY_REF && (types[lt].flags & TF_OPTIONAL) != 0 }) {
                                diagnose(p, n.token, "optional reference must be narrowed before dereferencing");
                            }
                        }
                    }
                }
                continue;
            }
            if kind == N_INDEX {
                if has_var_elem_arr && tid > TYPE_STRING && (flags & F_SYNTHETIC) == 0 && (!use_elem_var || (tid < elem_var.len && elem_var[tid] != 0)) {
                    validation_array_operation(p, node, size_cache[..]);
                }
                if has_optional {
                    let l = n.left;
                    if l >= 0 && l < nodes.len {
                        let lt = nodes[l].type_id as i64;
                        if lt > TYPE_STRING && (if use_opt_tab { lt < opt_type.len && opt_type[lt] != 0 } else { lt < types.len && types[lt].kind == TY_REF && (types[lt].flags & TF_OPTIONAL) != 0 }) {
                            diagnose(p, n.token, "optional reference must be narrowed before access");
                        }
                    }
                }
                continue;
            }
            if kind == N_CALL {
                let sym = n.symbol;
                if use_bsym_bloom && !has_thread_fn && (flags & F_DISPATCH) == 0 &&
                   (sym < 0 || sym > val_bsym_max || ((val_bsym_mask >> ((sym as! u64) & 63)) & 1) == 0) {
                    continue;
                }
                let builtin = if sym >= 0 && sym < syms.len && (syms[sym].flags & S_BUILTIN) != 0 { syms[sym].index } else { -1 };
                if builtin >= 0 {
                    if has_nonfixed && (builtin == 24 || builtin == 26 || builtin == 27 || builtin == 30 || builtin == 31) { validation_array_operation(p, node, size_cache[..]); }
                    if (flags & F_DISPATCH) != 0 || builtin == 7 || builtin == 8 || builtin >= 10 && builtin <= 13 { validation_thread_call(p, node, builtin); }
                    if builtin == 23 { validation_index_of(p, node); }
                } else if (flags & F_DISPATCH) != 0 || has_thread_fn && sym >= 0 && sym < syms.len && (syms[sym].flags & S_FUNCTION) != 0 && syms[sym].node >= 0 && syms[sym].node < nodes.len && (nodes[syms[sym].node].flags & F_THREAD) != 0 {
                    validation_thread_call(p, node, builtin);
                }
                continue;
            }
            if kind == N_ASSIGN {
                let l = n.left;
                if l >= 0 && l < nodes.len {
                    let ln: const Node& = nodes[l];
                    if !has_class1 {
                        if ln.kind != N_NAME {
                            let lk = ln.kind;
                            if (lk == N_MEMBER || lk == N_INDEX) && ln.left >= 0 && ln.left < nodes.len && nodes[ln.left].kind == N_NAME {
                            } else if validation_temporary_write(p, l, n.integer == T_DOTASSIGN) {
                                diagnose(p, n.token, "a control-flow value is a read-only temporary");
                            }
                        }
                    } else if ln.kind != N_NAME || ln.type_id > TYPE_STRING {
                        validation_assignment(p, node);
                    }
                }
                continue;
            }
        }
        let tok = n.token;
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_TYPE_FN {
            if kind == N_FUNCTION && (flags & F_THREAD) != 0 { validation_thread_signature(p, node); }
            if stop_on_diag && (flags & F_EXTERN) != 0 && n.integer >= 0 && p.tokens[n.integer].text_len == 0 { return false; }
            validation_function(p, node);
            if kind != N_TYPE_FN && (flags & F_CHECKED) != 0 {
                if (flags & F_CHECKFREE) != 0 { p.has_checked_checkfree = true; }
                if kind == N_FUNCTION && (flags & F_EXPORT) != 0 { has_export = true; }
            }
        }
        if kind == N_TYPE_ARRAY && tid >= 0 && tid < elem_bad.len && elem_bad[tid] { validation_element_layout(p, tid, tok); }
        if (flags & F_CHECKED) == 0 || tid < 0 { continue; }
        if (flags & F_ARRAY_JOIN) != 0 {
            diagnose(p, tok, "control-flow branches produce incompatible array types without a slice destination");
        }
        if any_elem_bad && tid < elem_bad.len && elem_bad[tid] { validation_element_layout(p, tid, tok); }
        if (kind as! u64) < 64 && ((active_mask >> (kind as! u64)) & 1) == 0 { continue; }
        if has_fn_type && tid > TYPE_STRING && (kind == N_BLOCK || kind == N_IF || kind == N_LOOP || kind == N_MATCH) &&
           types[tid].kind == TY_FN {
            diagnose(p, tok, "a function value must be a function name or block literal");
        }
        if kind == N_CALL {
            let sym = n.symbol;
            if !use_bsym_bloom || has_thread_fn || (flags & F_DISPATCH) != 0 ||
               (sym >= 0 && sym <= val_bsym_max && ((val_bsym_mask >> ((sym as! u64) & 63)) & 1) != 0) {
                let builtin = if sym >= 0 && (syms[sym].flags & S_BUILTIN) != 0 { syms[sym].index } else { -1 };
                if builtin >= 0 {
                    if has_nonfixed && (builtin == 24 || builtin == 26 || builtin == 27 || builtin == 30 || builtin == 31) { validation_array_operation(p, node, size_cache[..]); }
                    if (flags & F_DISPATCH) != 0 || builtin == 7 || builtin == 8 || builtin >= 10 && builtin <= 13 { validation_thread_call(p, node, builtin); }
                    if builtin == 23 { validation_index_of(p, node); }
                } else if (flags & F_DISPATCH) != 0 || has_thread_fn && sym >= 0 && (syms[sym].flags & S_FUNCTION) != 0 && syms[sym].node >= 0 && (nodes[syms[sym].node].flags & F_THREAD) != 0 {
                    validation_thread_call(p, node, builtin);
                }
            }
        } else if kind == N_INDEX {
            if has_nonfixed && (flags & F_SYNTHETIC) == 0 { validation_array_operation(p, node, size_cache[..]); }
            if has_optional && validation_optional(p, n.left) { diagnose(p, tok, "optional reference must be narrowed before access"); }
        } else if kind == N_ASSIGN {
            if n.left >= 0 {
                let ln: const Node& = nodes[n.left];
                if !has_class1 {
                    if ln.kind != N_NAME {
                        let lk = ln.kind;
                        if (lk == N_MEMBER || lk == N_INDEX) && ln.left >= 0 && nodes[ln.left].kind == N_NAME {
                        } else if validation_temporary_write(p, n.left, n.integer == T_DOTASSIGN) {
                            diagnose(p, tok, "a control-flow value is a read-only temporary");
                        }
                    }
                } else if ln.kind != N_NAME || ln.type_id > TYPE_STRING {
                    validation_assignment(p, node);
                }
            }
        } else if kind == N_VARIABLE {
            if has_varint {
                if tid > TYPE_STRING { validation_value_type(p, tid, tok); }
                var binding = n.first;
                while binding >= 0 {
                    validation_value_type(p, nodes[binding].type_id, nodes[binding].token);
                    binding = nodes[binding].next;
                }
            }
            if has_fn_type && types[tid].kind == TY_FN { diagnose(p, tok, "function values cannot be stored"); }
        } else if kind == N_FIELD {
            if types[tid].kind == TY_FN { diagnose(p, tok, "function values cannot be stored"); }
        } else if kind == N_FOR {
            var binding = n.first;
            while binding >= 0 {
                let annotation = nodes[binding].left;
                if annotation >= 0 { validation_value_type(p, nodes[annotation].type_id, nodes[binding].token); }
                binding = nodes[binding].next;
            }
        } else if kind == N_CAST && n.right >= 0 && validation_varint(p, nodes[n.right].type_id) {
            diagnose(p, tok, "cannot cast to varint (varints are written at construction only)");
        } else if kind == N_BINARY && has_optional {
            if !validation_optional(p, n.left) && !validation_optional(p, n.right) { continue; }
            var inspect = true;
            if n.integer == T_DOTEQ || n.integer == T_DOTNEQ || n.integer == T_ANDAND || n.integer == T_OROR { inspect = false; }
            if (n.integer == T_EQ || n.integer == T_NEQ) && n.left >= 0 && n.right >= 0 &&
               (nodes[n.left].kind == N_NULL || nodes[n.right].kind == N_NULL) { inspect = false; }
            if inspect && (validation_optional(p, n.left) || validation_optional(p, n.right)) {
                diagnose(p, tok, "optional reference must be narrowed before a value operation");
            }
        } else if kind == N_UNARY && has_optional {
            if (n.integer == T_MUL || n.integer == T_MINUS || n.integer == T_BITNOT ||
                n.integer == T_INC || n.integer == T_DEC) && validation_optional(p, n.left) {
                diagnose(p, tok, "optional reference must be narrowed before dereferencing");
            }
        } else if has_optional && (kind == N_MEMBER || kind == N_SLICE) {
            if validation_optional(p, n.left) { diagnose(p, tok, "optional reference must be narrowed before access"); }
        } else if kind == N_BLOCK {
            if has_nonfixed && tid > TYPE_STRING && (flags & F_REFERENCE_CONTEXT) == 0 && n.last >= 0 && (nodes[n.last].flags & F_TAIL) != 0 && nodes[n.last].kind != N_RETURN {
                validation_control_value(p, n.last, node);
            }
        } else if kind == N_MATCH {
            if has_nonfixed && tid > TYPE_STRING && (flags & F_REFERENCE_CONTEXT) == 0 {
                var arm = n.first;
                while arm >= 0 { validation_control_value(p, nodes[arm].right, node); arm = nodes[arm].next; }
            }
        } else if kind == N_BREAK {
            if has_nonfixed && n.symbol >= 0 && nodes[n.symbol].type_id > TYPE_STRING { validation_control_value(p, n.left, n.symbol); }
        } else if kind == N_RETURN {
            var value = n.first;
            while value >= 0 {
                let type_id = nodes[value].type_id;
                if type_id >= 0 && types[type_id].kind == TY_FN { diagnose(p, tok, "function values cannot be returned"); }
                value = nodes[value].next;
            }
        } else if kind == N_ARRAY || kind == N_FILL {
            if types[tid].kind == TY_ARRAY && types[tid].element < 0 {
                diagnose(p, tok, "empty array element type was never determined");
            }
            validation_array_length(p, node);
        }
    }
    return !stop_on_diag || p.diagnostics.len == 0;
}

fn check_validate_post_nodes(p: Program&, has_index_owners: bool, has_export: bool) {
    if has_index_owners { validation_index_owners(p); }
    if has_export {
        var exported: i64[>..] = [];
        for n, id in p.nodes {
            if n.kind == N_FUNCTION && (n.flags & (F_CHECKED | F_EXPORT)) == (F_CHECKED | F_EXPORT) {
                exported.push(id);
            }
        }
        if exported.len > 0 {
            for n, id in p.nodes {
                if n.kind != N_FUNCTION || (n.flags & (F_CHECKED | F_EXTERN)) != (F_CHECKED | F_EXTERN) { continue; }
                var ext_c = token_text(p, n.token);
                if n.integer >= 0 && n.integer < p.tokens.len && p.tokens[n.integer].kind == T_STRLIT {
                    let tok = p.tokens[n.integer]; ext_c = p.text[tok.text_start..tok.text_start + tok.text_len];
                }
                for exp_id in exported {
                    let en = p.nodes[exp_id];
                    var exp_c = token_text(p, en.token);
                    if en.integer >= 0 && en.integer < p.tokens.len && p.tokens[en.integer].kind == T_STRLIT {
                        let tok = p.tokens[en.integer]; exp_c = p.text[tok.text_start..tok.text_start + tok.text_len];
                    }
                    if same_bytes(ext_c, exp_c) {
                        var msg: u8[>..] = [];
                        msg.append("extern fn "); msg.append(token_text(p, n.token));
                        msg.append(" is the C symbol of export fn "); msg.append(token_text(p, en.token));
                        msg.append(": call "); msg.append(token_text(p, en.token));
                        msg.append(" directly; only a C host may call an export (§7.11)");
                        diagnose(p, n.token, msg);
                        break;
                    }
                }
            }
        }
    }
    for tid in 0..p.types.len {
        let t: const Type& = p.types[tid];
        if t.kind != TY_STRUCT { continue; }
        var field = t.first;
        while field >= 0 {
            let type_id = p.nodes[field].type_id;
            if type_id >= 0 && p.types[type_id].kind == TY_FN {
                diagnose(p, p.nodes[field].token, "function values cannot be stored in fields");
            }
            if validation_zero_layout(p, type_id) {
                diagnose(p, p.nodes[field].token, "field cannot use a zero-length array or an empty variant type");
            }
            validation_root_placement(p, type_id, p.nodes[field].token, "nested");
            field = p.nodes[field].next;
        }
    }
}

fn check_validate_program(p: Program&) {
    var elem_bad: bool[>..] = [];
    var has_optional = false;
    var has_index_owners = false;
    check_validate_prepare_types(p, elem_bad, has_optional, has_index_owners);
    p.has_checked_checkfree = false;
    var has_export = false;
    check_validate_nodes_range(p, 0, p.nodes.len, elem_bad[..], has_optional, false, has_export);
    check_validate_post_nodes(p, has_index_owners, has_export);
}
