// Expressions and statements.
import lower;
import linear;

// ---- globals ------------------------------------------------------------------------

recursive fn constant_text(node: i64) -> bool {
    let n = nodes[node];
    if n.kind <= N_BOOL { return n.kind != N_STRING; }
    if n.kind == N_NAME { let g = find_global(n.name); if g < 0 || globals[g].kind != G_CONST || globals[g].moves || const_state(g) >= 2 || globals[g].value < 0 { return false; } if (globals[g].known & 1) == 0 { open_value(g); let good = constant_text(globals[g].value); open_sizes.pop(); if !good { return false; } globals[g].known |= 1; } return true; }
    if n.kind == N_UNARY { return n.op != T_AND && constant_text(n.a); }
    if n.kind == N_BINARY { return constant_text(n.a) && constant_text(n.b); }
    if n.kind == N_CAST { if !constant_text(n.a) { return false; } if !index_used { return true; } let to = type_of(n.b); return types[to].index == 0; } if n.kind == N_MEMBER && (n.name == W_LEN || n.name == W_CAP) { return fixed_length(n.a, n.name == W_CAP) >= 0; }
    return false;
}
// The type of a value, from its text alone. `open_blocks`: those around it, whose variables it can name.
var open_blocks: i64[>..] = [];
recursive fn block_type(node: i64, value: i64) -> i32 { open_blocks.push(node); let t = literal_type(value); open_blocks.pop(); return t; }
recursive fn literal_type(node: i64) -> i32 {
    let n = nodes[node];
    if n.kind == N_NAME { for k in 0..open_blocks.len { var s: i64 = nodes[open_blocks[open_blocks.len - 1 - k]].b; while s >= 0 && s < node { let v = nodes[s]; if v.kind == N_VAR && v.name == n.name && v.b < 0 && (v.a < 0 || v.a < node) { return if v.c >= 0 { type_of(v.c) } else if v.a >= 0 { referred(literal_type(v.a)) } else { TY_I64 }; } s = v.next; } } }
    if n.kind == N_INT { return TY_I64; } if n.kind == N_FLOAT { return TY_F64; } if n.kind == N_BOOL { return TY_BOOL; }
    if n.kind == N_STRING { return slice_of(TY_U8, true); } if n.kind == N_RECORD { return type_of(n.a); } if n.kind == N_CAST { return type_of(n.b); }
    if n.kind == N_UNARY { return literal_type(n.a); }
    if n.kind == N_ARRAY && n.b >= 0 {
        var count = 0; var e: i64 = n.b; while e >= 0 { count++; e = nodes[e].next; }
        return array_of(literal_type(n.b), C_FIXED, if n.c >= 0 { size_value(n.c) } else { count });
    }
    if n.kind == N_BINARY { if n.op >= T_ANDAND && n.op < T_ADD { return TY_BOOL; } return common_type(literal_type(n.a), literal_type(n.b)); }
    if n.kind == N_NAME { let g = find_global(n.name); if g >= 0 && (globals[g].value >= 0 || globals[g].type_node >= 0 && globals[g].kind <= G_CONST) { if globals[g].type_node >= 0 { return written_type(g); } if globals[g].told < 0 { open_value(g); let t = literal_type(globals[g].value); open_sizes.pop(); if (globals[g].known & 1) == 0 { return t; } globals[g].told = t; } return globals[g].told; } }
    if n.kind == N_MEMBER && nodes[n.a].kind == N_NAME { let g = find_global(nodes[n.a].name); if g >= 0 && (globals[g].kind == G_ENUM || globals[g].kind == G_ALIAS) { return enum_value(type_of(n.a), n.name, node).type_id; } }
    if n.kind == N_CALL && nodes[n.a].name == W_DEFAULT && nodes[n.a].a >= 0 { return type_of(nodes[n.a].a); } if n.kind == N_CALL && (nodes[n.a].name == W_ALLOC_INDEX || nodes[n.a].name == W_INDEX_OF) { return TY_I64; }
    if n.kind == N_CALL { for b in open_blocks { var s: i64 = nodes[b].b; while s >= 0 { if nodes[s].kind == N_LOCALFN && nodes[s].name == nodes[n.a].name && nodes[nodes[s].a].c >= 0 { return type_of(nodes[nodes[s].a].c); } s = nodes[s].next; } } }
    if n.kind == N_CALL { let f = find_functions(nodes[n.a].name); if f >= 0 && fns[f].results >= 0 { return result_of(f); } }
    if n.kind == N_IF { return literal_type(n.b); }
    if n.kind == N_BLOCK { var s: i64 = n.b; while s >= 0 && nodes[s].next >= 0 { s = nodes[s].next; } if s >= 0 && (n.flags & F_TAIL) != 0 { return block_type(node, s); } }
    if (n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0) && n.c >= 0 { var last: i64 = n.c; while nodes[last].b >= 0 { last = nodes[last].b; } return block_type(if n.kind == N_LOOP { n.b as i64 } else { node }, nodes[last].a); }
    if n.kind == N_MATCH && n.b >= 0 && nodes[n.b].kind == N_ARM { return literal_type(nodes[n.b].b); }
    if n.kind == N_MEMBER || n.kind == N_INDEX || n.kind == N_SLICE {
        let t = referred(literal_type(n.a)); if n.kind == N_MEMBER && (n.name == W_LEN || n.name == W_CAP) { return TY_I64; }
        if n.kind == N_MEMBER { let f = if types[t].class == C_STRUCT { find_field(t, n.name) } else { -1 }; if f >= 0 { return fields[f].type_id; } }
        else if is_array(t) { return if n.kind == N_INDEX { types[t].a } else { slice_of(types[t].a, types[t].fixed) }; }
    }
    node_error(node, "write the type of this variable"); return TY_I64;
}
fn result_of(f: i64) -> i32 { let outer = here; here = fns[f].space; let t = type_of(fns[f].results); here = outer; return t; }
var ranks: i64[>..] = []; var ranked: i64 = 0;      // of the files, in the order of their globals
fn before(a: i64, b: i64) -> bool { let x = ranks[source_of(globals[a].at)]; let y = ranks[source_of(globals[b].at)]; return if x != y { x < y } else { a < b }; }
// 1: a number, 2: being found out, 3: not one. Another process can be at it.
fn const_state(g: i64) -> u8 { if together && globals[g].state == 2 { lock(); unlock(); } return globals[g].state; }
recursive fn place_global(g: i64) {
    if globals[g].address != 0 { fence(); return; } lock(); if globals[g].address != 0 { unlock(); return; }
    let at = enter_text(globals[g].space);
    let t = if globals[g].type_node >= 0 { type_of(globals[g].type_node) } else { literal_type(globals[g].value) }; if waits_for_frame() { leave_type(at); unlock(); return; }
    if globals[g].value < 0 && !has_default(t) { error_at(globals[g].at, "a reference that can't be null needs a value"); }
    leave_type(at); globals[g].resolved = t; let place = new_static(P_GLOBAL, g, types[t].size); if types[t].class == C_GROW && !is_packed(t) { statics[place_number(place)].step = types[types[t].a].size; }
    open_static(memory(t, const64(place), 0, ALIAS_ELEMENT + plain_class(t)), globals[g].pool > 0); started.push(g as i32); fence(); globals[g].address = place; unlock();
}
fn is_inverse(node: i64) -> bool { return nodes[node].kind == N_UNARY && nodes[node].op == T_INV; }
recursive fn global_value(g: i64, node: i64) -> Val {
    if globals[g].kind == G_CONST {
        if const_state(g) == 0 { lock(); if globals[g].state == 0 {
            let at = enter_text(globals[g].space); let was = dead; dead = false;
            globals[g].state = 2;
            if constant_text(globals[g].value) {
                var v = expr(globals[g].value, -1);
                if globals[g].type_node >= 0 { v = convert(v, type_of(globals[g].type_node), globals[g].value); }
                if v.kind == V_VALUE && ops[v.a].code >= O_I32 && ops[v.a].code <= O_F64 {
                    globals[g].resolved = v.type_id; globals[g].number = ops[v.a].imm; globals[g].constant = if v.flex { if is_inverse(globals[g].value) { 3 } else { 1 } } else { 0 }; fence(); globals[g].state = 1;
                }
            }
            leave_type(at); dead = was; if globals[g].state == 2 { globals[g].state = 3; }
        } unlock(); }
        if globals[g].state == 1 && !globals[g].moves {
            fence();
            let kind = machine(globals[g].resolved);
            let op = pure(if kind == W32 { O_I32 } else if kind == W64 { O_I64 } else if kind == WF32 { O_F32 } else { O_F64 }, kind, -1, -1, -1, globals[g].number);
            return Val { kind: V_VALUE, flex: globals[g].constant != 0, inverse: globals[g].constant == 3, type_id: number_type(globals[g].resolved), a: op, alias: g as i32 + 1, index: types[globals[g].resolved].index };
        }
        if globals[g].value >= 0 && nodes[globals[g].value].kind == N_STRING && (globals[g].type_node < 0 || nodes[globals[g].type_node].op == A_SLICE) { return expr(globals[g].value, -1); }
    }
    place_global(g); if globals[g].address == 0 { return number(0); }
    if in_start { for s in starting { if s == g { node_error(node, "this global needs its own value:", globals[g].name); } } let straight = depth == 0 && frames.len == 1; let from = ops.len; if !globals[g].root { start_global(g); if !straight && !dead { for i in from..ops.len { if is_effect(ops[i].code) { if starting.len > 0 && before(g, starting[starting.len - 1]) { start_again = true; break; } node_error(node, "this global is used before it has its value:", globals[g].name); break; } } } } } if threaded && (globals[g].user != maker || starting.len > 0) { globals[g].user = maker; note_reach(g as i32); }
    let t = globals[g].resolved; if all.pools_open > 0 && !finding_pools { find_pools(node); }
    return memory(t, const64(globals[g].address), 0, ALIAS_REFERENCE + plain_class(t), note_global(g, t), if (globals[g].flags & F_CONST) != 0 { 1 } else if globals[g].type_node >= 0 && is_const_type(globals[g].type_node) { 2 } else { 0 });
}
// Gives a global its first value, before anything reads it.
var begun: i64[>..] = [];        // of each global: where in the trace it has its value
var start_again: bool = false;   // one that was needed inside of a function comes first the next time
var starting: i64[>..] = [];     // those that are getting it
recursive fn start_global(g: i64) {
    if globals[g].pool > 0 && !globals[g].root { open_pool(memory(globals[g].resolved, const64(globals[g].address), 0, ALIAS_ANY), globals[g].pool); if globals[g].value < 0 { globals[g].root = true; return; } }
    if globals[g].root || globals[g].value < 0 && types[globals[g].resolved].plain_default { return; }
    globals[g].root = true; starting.push(g);
    let outer = here; let outer_frame = frame; here = globals[g].space; let now = filling; filling = frames.len == 1; frame = 0;
    let t = globals[g].resolved; if all.pools_open > 0 && !finding_pools { find_pools(0); } let from = ops.len;
    let place = memory(t, const64(globals[g].address), 0, ALIAS_REFERENCE + plain_class(t), note_global(g, t)); if globals[g].value < 0 { fill_default(place, 0); } else { construct(place, globals[g].value, types[t].class == C_GROW && (types[t].count < 0 || is_packed(t))); }
    starting.pop(); var acts = false; for i in from..ops.len { if is_effect(ops[i].code) { acts = true; } } if acts && g < begun.len { begun[g] = trace_len; }
    if threaded && globals[g].kind == G_CONST { globals[g].fixed = true; for i in from..ops.len { if is_effect(ops[i].code) { globals[g].fixed = false; } } }
    here = outer; frame = outer_frame; filling = now;
}

// ---- expressions -----------------------------------------------------------------------

// Where the pools of references are. Their types can need the reference's own
// type, so this comes later.
var finding_pools: bool = false;
recursive fn find_pools(node: i64) {
    lock(); finding_pools = true;
    while all.pools_open > 0 {
        let at = pools.len - all.pools_open; let list = pools[at].path;
        var p = global_value(type_lists[list + 1], node); pools[at].global_type = p.type_id; let written: i64 = globals[type_lists[list + 1]].type_node; if written >= 0 && nodes[written].kind == N_TARRAY && nodes[written].op == A_STACK { node_error(written, "references are kept as distances into this array: it can't get shorter"); }
        for i in 1..type_lists[list] { let f = find_field(p.type_id, type_lists[list + 1 + i]); if f < 0 { node_error(node, "no such member:", type_lists[list + 1 + i]); all.pools_open--; finding_pools = false; unlock(); return; } p = part(p, f, node); }
        // Nothing may be loaded here: which function comes first is chance.
        let base = if types[p.type_id].class == C_GROW { read(p.a, p.offset, TY_POINTER, ALIAS_FIXED) } else { add64(p.a, p.offset + (if types[p.type_id].class == C_LIMITED { 8 } else { 0 })) }; if is_const(base) { pools[at].base = const_value(base); } else { node_error(node, "this pool has no fixed place"); } fence(); all.pools_open--;
    }
    finding_pools = false; unlock();
}
fn string_value(node: i64) -> Val {
    let n: i64 = nodes[node].b; return pair(slice_of(TY_U8, true), const64(text_address(nodes[node].value, n)), const64(n));
}
// The value of an expression. `want` is the type its place has, if it has one.
// Names and members stay places, so that they can be assigned and referred to.
// What is read from a place for a linear value is only lent.
recursive fn expr(node: i64, want: i32) -> Val {
    let v = expression(node, if want >= TY_FIRST { number_type(want) } else { want }); if !linear_used || v.type_id < TY_FIRST || !types[v.type_id].linear || place_node == node { if (v.kind == V_TYPE || v.kind == V_ACCESS) && base_node != node { return wrong(node, "this is a type, not a value"); } return v; }
    var r = v; r.type_id = types[v.type_id].twin; if r.linear == 0 { r.linear = STORED; } return r;
}
recursive fn expression(node: i64, want: i32) -> Val {
    if all.pools_open > 0 && !finding_pools { find_pools(node); }
    let kind = nodes[node].kind;
    if kind == N_NAME {
        // A constant `~c` has the bits that the type it is wanted in has.
        let v = name_value(node); if nodes[node].name == K_SELF as i32 - 128 && want >= 0 && types[want].class == C_REF && is_variant_of(v.type_id, types[want].a) { return inside(v, types[want].a); } return if want >= TY_U8 && want <= TY_U64 && v.flex && v.alias > 0 && globals[v.alias - 1].constant == 3 { value_of(want, convert_number(v.a, v.type_id, want)) } else { v };
    }
    if kind == N_INT {
        if (nodes[node].flags & F_WIDE) != 0 { return value_of(TY_U64, written_number(nodes[node].value)); }
        return number(nodes[node].value);
    }
    if kind == N_MEMBER { return member(node, want); }
    if kind == N_BINARY { return binary_expr(node, want); }
    if kind == N_CALL { return if has_yields(node) && !starting_one { call_coroutine(node) } else { call(node, want, Val {}) }; } if kind == N_YIELD { return yield_expr(node); }
    if kind == N_INDEX {
        let v = base_of(nodes[node].a, node); let w = view_of(v, node); let held = hold_items(w, nodes[node].b);
        let i = index_value(nodes[node].b, v, w.len, (nodes[node].flags & F_FROM_END) != 0); note_use(held);
        if types[v.type_id].class == C_FIXED { surely(binary(L_LTU, i, w.len), nodes[node].b, "constant index is outside the fixed array"); } check_index(i, w.len, line_of(node));
        let e = element(w, i); return if is_link(e.type_id) && place_node != node { settle(e) } else { e };
    }
    if kind == N_UNARY { return unary_expr(node, want); }
    if kind == N_BOOL { return value_of(TY_BOOL, const32(nodes[node].value)); }
    if kind == N_STRING { return string_value(node); }
    if kind == N_NULL { return value_of(TY_NULL, const64(0)); }
    if kind == N_FLOAT { return Val { kind: V_VALUE, flex: true, type_id: TY_F64, a: pure(O_F64, WF64, -1, -1, -1, nodes[node].value) }; }
    if kind == N_CAST { return cast(node, want); }
    if kind == N_SLICE { return slice_expr(node); }
    if kind == N_RECORD { return record(node, want); }
    if kind == N_IF || kind == N_BLOCK || kind == N_MATCH {
        // The value is a copy, also where only one way leads to it.
        let room = frame_top; let v = chosen(node, want);
        return if want >= 0 && types[want].class == C_REF { v } else { own_copy(v, room, node) };
    }
    if kind == N_WHILE || kind == N_LOOP { return loop_expr(node, want); }
    if kind == N_FOR { for_loop(node); return Val {}; }
    if kind == N_CONSTIF || kind == N_CONSTFOR { return const_statement(node, want, Val {}); }
    if kind == N_RETURN { return_from(node); return Val {}; }
    if kind == N_BREAK || kind == N_CONTINUE { leave_loop(node); return Val {}; }
    if kind == N_LAMBDA { return lambda(node); }
    if kind == N_ARRAY {
        if nodes[node].b < 0 && nodes[node].a < 0 && (want < 0 || !is_array(want) || types[want].class == C_SLICE) { return value_of(TY_EMPTY, const64(0)); }
        var t = want;
        if t < 0 || !is_array(t) || types[t].class == C_SLICE {
            var count = 0; var e: i64 = nodes[node].b; while e >= 0 { count++; e = nodes[e].next; }
            if nodes[node].c >= 0 { count = size_value(nodes[node].c); }
            if nodes[node].b < 0 { return wrong(node, "the type of this array is not known"); } var one = if t >= 0 && types[t].class == C_SLICE { types[t].a } else { kind_of(nodes[node].b) };
            if one < 0 {
                // The first element tells the type.
                let first: i64 = nodes[node].b; var v = settle(expr(first, -1)); if nodes[first].kind != N_UNARY && types[v.type_id].class == C_REF && !types[v.type_id].optional { v = settle(deref(v, first)); }
                // Lists of different lengths are arrays with one of their own.
                if nodes[first].kind == N_ARRAY && types[v.type_id].class == C_FIXED { var e: i64 = nodes[first].next; while e >= 0 { if nodes[e].kind == N_ARRAY && nodes[e].c < 0 && count_list(nodes[e].b) != types[v.type_id].count { let place = room_for(array_of(grow_of(types[v.type_id].a), C_FIXED, count)); construct_array(place, node, true); return place; } e = nodes[e].next; } }
                let place = room_for(array_of(type_with(v), C_FIXED, count)); let w = view_of(place, node);
                if nodes[node].c >= 0 { fill_with(w, const64(0), const64(count), v, node); return place; }
                fill(element(w, const64(0)), v, first, true); var e: i64 = nodes[first].next; for i in 1..count { construct(element(w, const64(i)), e, true); e = nodes[e].next; } return place;
            }
            if is_uneven(nodes[node].b, one) { one = grow_of(types[one].a); } t = array_of(one, C_FIXED, count);
        }
        let place = room_for(t); construct(place, node, true); return place;
    }
    return wrong(node, "this expression is not supported");
}
// Whether a list is made of lists of different lengths.
fn is_uneven(first: i64, t: i32) -> bool {
    if first < 0 || nodes[first].kind != N_ARRAY || types[t].class != C_FIXED { return false; }
    var e: i64 = nodes[first].next; while e >= 0 { if nodes[e].kind == N_ARRAY && nodes[e].c < 0 && count_list(nodes[e].b) != types[t].count { return true; } e = nodes[e].next; } return false;
}
// The type of an array's first element, or -1 if its text does not tell.
recursive fn kind_of(node: i64) -> i32 {
    let n = nodes[node]; if n.kind == N_NAME || n.kind == N_MEMBER || n.kind == N_INDEX { return place_type(node); }
    if n.kind == N_ARRAY && n.b >= 0 { let one = kind_of(n.b); return if one < 0 { -1 } else { array_of(one, C_FIXED, if n.c >= 0 { size_value(n.c) } else { count_list(n.b) }) }; }
    return if n.kind <= N_BOOL || n.kind == N_RECORD || n.kind == N_CAST { literal_type(node) } else { -1 };
}
recursive fn chosen(node: i64, want: i32) -> Val { let kind = nodes[node].kind; return if kind == N_IF { if_expr(node, want, Val {}) } else if kind == N_BLOCK { block_expr(node, want, Val {}) } else { match_expr(node, want, Val {}) }; }
// A value that is no place of another one: `room` is where new places start.
fn own_copy(v: Val, room: i64, node: i64) -> Val { if v.kind != V_MEMORY || dead || types[v.type_id].flat || is_new(v, room) { return v; } var r = copy_of(v, node); r.linear = v.linear; return r; }
// The elements as they are, if making the index can change the array.
fn hold_items(w: View, index: i64) -> i32 { return if quiet_one(index) { 0 } else { items(w) }; }
// An index of an array is within it, and one of an array of fixed length below that.
fn know_index(v: Val, i: i32, array: Val, len: i32, node: i64) {
    if v.index == 0 || dead { return; } var g: i32 = 0; var offset: i32 = 0; let class = index_array(v.index, g, offset);
    let own = if class == C_FIXED { const64(types[indexed(v.index, node).type_id].count) } else if class == C_GROW && array.kind == V_MEMORY && is_const(array.a) && globals[g].address > 0 && const_value(array.a) + array.offset == globals[g].address + offset { len } else if class == C_GROW && free_depth > 0 { view_of(indexed(v.index, node), node).len } else { -1 };
    if own < 0 { return; } if (v.index & 1) != 0 { learn(binary(L_LTU, own, i), false); } else { learn(binary(L_LTU, i, own), true); }
}
fn index_value(node: i64, array: Val, len: i32, from_end: bool) -> i32 {
    let v = deref(expr(node, -1), node);
    if !is_integer(v.type_id) { if !after_unknown(node) { node_error(node, "array index must be an integer"); } return const64(0); }
    let i = convert_number(leaf(v, 0), v.type_id, TY_I64);
    know_index(v, i, array, len, node);
    return if from_end { binary(L_SUB, len, i) } else { i };
}
// has_default<A>, same<A, B> and holds_linear<T>.
fn type_question(node: i64) -> bool {
    let first: i64 = nodes[node].a;
    if nodes[first].next >= 0 != (nodes[node].name == W_SAME) || nodes[first].next >= 0 && nodes[nodes[first].next].next >= 0 { node_error(node, "a different number of types is needed here"); return false; }
    if nodes[node].name == W_HOLDS_LINEAR { let t = type_of(first); return is_linear(t) || gathers(t) || is_marked(first); }
    if nodes[node].name == W_SAME { return type_of(first) == type_of(nodes[first].next); }
    let v = find_var(nodes[first].name); if v < 0 || vars[v].val.kind != V_ACCESS { node_error(node, "`has_default` needs a name of a field from `const for`"); return false; } return fields[vars[v].val.offset].init >= 0;
}
fn ask_linear(v: Val) { if linears[v.linear].whole { for k in 0..linears[v.linear].count { note_linear(X_ASKED, v.linear + k); } } else if !dead { note_linear(X_ASKED, v.linear, if types[v.type_id].class == C_REF { leaf(v, 0) } else { 0 }); } }
recursive fn name_value(node: i64) -> Val {
    if nodes[node].op == 1 { return value_of(TY_BOOL, const32(type_question(node) as i64)); }
    let name = nodes[node].name; if name == K_SELF as i32 - 128 { if making.kind == V_NONE { node_error(node, "`self` is not supported here"); } note_unnamed(making); return making; }
    var v = find_var(name); if is_nested(v) { var w = v; while is_nested(w) { w = seen_var(vars[w].previous); } if w >= 0 { v = w; } }
    if v >= 0 { if vars[v].stretch > 0 && vars[v].stretch != co.stretch { node_error(node, "this refers to what the coroutine keeps, so it can't be used behind a `yield`:", name); } if vars[v].bit > 0 && place_node != node && (base_node != node || types[vars[v].val.type_id].class == C_REF || types[vars[v].val.type_id].class == C_SLICE) && (given_all >> vars[v].bit - 1 & 1) == 0 { node_error(node, "this can have no value yet:", name); } if vars[v].guarding > 0 { note_use(vars[v].guarding); } if vars[v].val.linear > 0 && place_node != node { ask_linear(vars[v].val); } if vars[v].val.kind == V_VARIANT { return enum_value(vars[v].val.type_id, vars[v].val.a, node); } return if is_link(vars[v].val.type_id) && place_node != node { settle(vars[v].val) } else { vars[v].val }; }
    let g = find_global(name); if in_default(name) { node_error(node, "a default can't use a parameter:", name); return number(0); }
    if g >= 0 && globals[g].kind <= G_CONST { return global_value(g, node); }
    if g >= 0 && globals[g].kind != G_SPACE { return Val { kind: V_TYPE, type_id: type_of(node) }; }
    let functions = find_functions(name); if functions >= 0 { if (fns[functions].flags & FN_DEPRECATED) != 0 && fns[functions].next < 0 { warn_old(functions, nodes[node].at); } return Val { kind: V_FUNCTION, a: fns[functions].name }; }
    unknown_name(node, name); return number(0);
}
var defaults_of: i64 = -1; var default_frame: i32 = -1;       // the function whose default for a parameter is open
var field_frame: i32 = -1;     // where the default of a field is open
fn in_default(name: i32) -> bool { return defaults_of >= 0 && frame == default_frame && names_param(defaults_of, name); }
fn names_param(f: i64, name: i32) -> bool { var p: i64 = fns[f].params; while p >= 0 { if nodes[p].name == name { return true; } p = nodes[p].next; } p = fns[f].generics; while p >= 0 { if nodes[p].name == name { return true; } p = nodes[p].next; } return false; }
fn enum_value(t: i32, name: i32, node: i64) -> Val {
    if types[t].class != C_ENUM { var s: u8[>..] = []; quoted_type(s, t); s.append(" is not an enum, so it has no variant "); s.append(name_text(name)); node_error(node, s); return number(0); }
    let v = find_variant(t, name); if v < 0 { no_variant(node, t, name); return number(0); }
    if types[t].flat { return value_of(t, const32(variants[v].tag)); }
    let place = room_for(t); start_variant(place, v); return place;
}
fn part(v: Val, f: i64, node: i64) -> Val {
    let field = fields[f];
    if v.kind == V_MEMORY { return field_of(v, f); }
    if v.kind == V_SLOTS { return Val { kind: V_SLOTS, fixed: field_fixed(v, f), type_id: number_type(field.type_id), a: v.a + field.leaf, index: types[field.type_id].index }; }
    if v.kind == V_LEAVES || v.kind == V_VALUE {
        if types[field.type_id].leaf_count == 1 && types[field.type_id].class != C_STRUCT { return leads(field.type_id, leaf(v, field.leaf), leaf_from(v, field.leaf)); }
        return as_type(Val { kind: v.kind, a: if v.kind == V_VALUE { v.a } else { v.a + field.leaf } }, field.type_id);
    }
    return wrong(node, "this has no fields");
}
// The node whose place is asked for: elsewhere a reference that is kept as a
// distance is read.
var place_node: i64 = -1;
// What a part is taken of. Its parts can have values before all of it does.
var base_node: i64 = -1;
recursive fn base_of(base: i64, node: i64) -> Val { base_node = base; return deref(expr(base, -1), node); }
recursive fn place_of(node: i64) -> Val { let was = place_node; place_node = node; let v = expression(node, -1); place_node = was; return v; }
var accessors: i64 = 0;           // how many `const for` over fields are open
recursive fn member(node: i64, want: i32) -> Val {
    var name = nodes[node].name; let n: i64 = nodes[node].a;
    if accessors > 0 { let a = find_var(name); if a >= 0 && (vars[a].val.kind == V_ACCESS || vars[a].val.kind == V_VARIANT) { name = vars[a].val.a; } }
    if nodes[n].kind == N_NAME || nodes[n].kind == N_TNAME {
        // A variant of an enum.
        if find_var(nodes[n].name) < 0 {
            let g = find_global(nodes[n].name);
            if g >= 0 && (globals[g].kind == G_ENUM || globals[g].kind == G_ALIAS) { let a = find_var(nodes[node].name); return enum_value(type_of(n), if a >= 0 && vars[a].val.kind == V_ACCESS { nodes[node].name } else { name }, node); }
        }
    }
    let v = base_of(n, node); let t = types[v.type_id];
    if v.kind == V_TYPE { return enum_value(v.type_id, name, node); }
    if t.class == C_STRUCT {
        let f = find_field(v.type_id, name); if f >= 0 && accessors > 0 { let a = find_var(nodes[node].name); if a >= 0 && vars[a].val.kind == V_ACCESS && !has_part(v.type_id, vars[a].val.offset) { return wrong(node, "this is a field of another type"); } }
        if f >= 0 { let p = part(v, f, node); return if is_link(p.type_id) && place_node != node { settle(p) } else { p }; }
    }
    if is_array(v.type_id) || v.type_id == TY_EMPTY {
        if name == W_LEN { let len = view_of(v, node).len; if types[v.type_id].class == C_GROW { note_length(v, len); } return value_of(TY_I64, len); }
        if name == W_CAP { return Val { kind: V_VALUE, flex: true, type_id: TY_I64, a: capacity_of(v) }; }
    }
    if t.class == C_STRUCT { no_field(node, v.type_id, name, "struct has no field of this name"); } else if is_array(v.type_id) { node_error(node, "an array has only `len` and `cap`, not", name); } else { var s = str("member access requires an aggregate, array or enum type: got "); quoted_type(s, v.type_id); node_error(node, s); } return number(0);
}
recursive fn unary_expr(node: i64, want: i32) -> Val {
    let op = nodes[node].op; let a: i64 = nodes[node].a;
    if op == T_AND {
        let v = expr(a, -1);
        if types[v.type_id].class == C_REF { return settle(v); }
        if v.kind == V_MEMORY { return to_place(reference_to(v.type_id, false), v, whence(v)); }
        if v.kind == V_VALUE && v.alias > 0 { return convert(v, reference_to(v.type_id, false), node); } let place = room_for(v.type_id); fill(place, v, node, true); return leads(reference_to(v.type_id, false), address_of(place), whence(place));
    }
    if op == T_NOT { return value_of(TY_BOOL, lnot(condition(a))); }
    var v = deref(expr(a, if nodes[a].kind == N_CAST { -1 } else { want }), node); if op != T_SUB && v.flex && want >= TY_U8 && want <= TY_U64 && is_integer(v.type_id) && adapts(v, want) { v = value_of(want, convert_number(leaf(v, 0), v.type_id, want)); } if op == T_SUB && has_numbers(v.type_id) { return elementwise(op, v, Val {}, node); } let x = leaf(v, 0); let t = v.type_id;
    if op == T_INV && !is_integer(t) || op == T_SUB && (!is_integer(t) && !is_float(t) || !is_signed(t) && !is_float(t) && !(is_const(x) && (const_value(x) == -9223372036854775807 - 1 && t == TY_U64))) { node_error(node, "this kind of number has no such operator"); }
    if op == T_SUB {
        if t == TY_U64 && is_const(x) && const_value(x) == -9223372036854775807 - 1 { return number(const_value(x)); }
        if is_float(t) {
            return Val { kind: V_VALUE, flex: v.flex, type_id: t, a: unary(if t == TY_F32 { 0x8c } else { 0x9a }, x) };
        }
        return Val { kind: V_VALUE, flex: v.flex, type_id: t, a: negated(t, x, node) };
    }
    return Val { kind: V_VALUE, flex: v.flex, inverse: v.flex, type_id: t, a: arithmetic(T_XOR, t, x, const_of(machine(t), if is_signed(t) { -1 } else if t == TY_U64 { -1 } else { (1 << bits_of_type(t)) - 1 }), node) };
}
// Whether making a value costs next to nothing and changes nothing, so that it
// can be made before it is known to be needed.
recursive fn cheap(node: i64) -> bool {
    let n = nodes[node];
    if n.kind == N_INT || n.kind == N_BOOL { return true; }
    if n.kind == N_NAME {
        let v = find_var(n.name);
        if v >= 0 { let k = vars[v].val.kind; return (k == V_VALUE || k == V_SLOTS) && types[vars[v].val.type_id].class != C_REF; }
        let g = find_global(n.name); return g >= 0 && globals[g].kind == G_CONST && !globals[g].moves && const_state(g) < 2 && constant_text(node);
    }
    if n.kind == N_BINARY { return n.op != T_DIV && n.op != T_MOD && n.op != T_ANDAND && n.op != T_OROR && cheap(n.a) && cheap(n.b); }
    return false;
}
recursive fn binary_expr(node: i64, want: i32) -> Val {
    let op = nodes[node].op; let left: i64 = nodes[node].a; let right: i64 = nodes[node].b;
    if op == T_ANDAND || op == T_OROR {
        if has_yields(right) { return either_with_yields(node); } if cheap(right) {
            let a = condition(left); let b = condition(right);
            return value_of(TY_BOOL, if op == T_ANDAND { choose(a, b, const32(0)) } else { choose(a, const32(1), b) });
        }
        // The result is a variable that both ways set.
        let slot = new_slot(TY_BOOL); let out = open_label(O_BLOCK);
        if in_steps(left) { set_slot(slot, const32(if op == T_OROR { 1 } else { 0 })); branch(left, out, op == T_OROR); }
        else { let a = condition(left); set_slot(slot, const32(if op == T_OROR { 1 } else { 0 })); jump_if(out, a, op == T_OROR); }
        if !dead { set_slot(slot, condition(right)); } close_label(out);
        return value_of(TY_BOOL, get_slot(slot));
    }
    let comparison = op >= T_EQ && op <= T_GE; let hint = if comparison { -1 } else { want };
    let said = unsaid; if is_branch(left) { unsaid = true; }
    var a = expr(left, if nodes[left].kind == N_CAST { -1 } else if hint < 0 && op >= T_ADD && nodes[left].kind >= N_UNARY && nodes[left].kind != N_CALL && nodes[left].kind != N_MEMBER && nodes[left].kind != N_INDEX && foreseen(left) == -4 && foreseen(right) == TY_F32 { TY_F32 } else { operand_hint(left, hint) }); unsaid = said;
    if op == T_SAME || op == T_NSAME || (op == T_EQ || op == T_NE) && (nodes[right].kind == N_NULL || nodes[left].kind == N_NULL) {
        let x = target_of(a); let other = expr(right, -1); let y = target_of(other); if is_float(a.type_id) || is_float(other.type_id) { operands_differ(node, a.type_id, other.type_id); return number(0); }
        return value_of(TY_BOOL, binary(if op == T_SAME || op == T_EQ { L_EQ } else { L_NE }, x, y));
    }
    let left_from = cast_from; a = deref(a, node); if !(comparison && has_links(a.type_id)) { a = hold(a, right); }
    if !comparison && has_numbers(a.type_id) { return elementwise(op, a, deref(expr(right, partner_hint(right, a.type_id)), node), node); }
    if is_branch(right) { unsaid = true; }
    let b = deref(expr(right, if nodes[right].kind == N_CAST { -1 } else { operand_hint(right, if a.flex { hint } else if op == T_SHL || op == T_SHR { -1 } else if comparison && nodes[right].kind == N_ARRAY && is_array(a.type_id) { slice_of(types[a.type_id].a) } else { a.type_id }) }), node); unsaid = said; if is_code(a) || is_code(b) { return wrong(node, "a function cannot be used as a value"); }
    if is_plain(a.type_id) && is_plain(b.type_id) && a.type_id != TY_EMPTY && b.type_id != TY_EMPTY && a.kind != V_NONE && b.kind != V_NONE {
        var t = a.type_id;
        if op == T_SHL || op == T_SHR {
            if !is_integer(t) || !is_integer(b.type_id) { operands_differ(node, t, b.type_id); return number(0); }
            // Numbers without a type are counted with 64 bits, unless that loses some.
            let number = a.flex && is_const(a.a) && is_const(b.a) && const_value(b.a) >= 0 && const_value(b.a) < 64 && (op == T_SHR || const_value(a.a) << const_value(b.a) >> const_value(b.a) == const_value(a.a));
            if !number && a.flex && want >= TY_VARINT && want <= TY_U64 && adapts(a, want) { t = want; }
            let x = convert_number(leaf(a, 0), a.type_id, t);
            return Val { kind: V_VALUE, flex: a.flex && t == a.type_id, type_id: t, a: arithmetic(op, t, x, convert_number(leaf(b, 0), b.type_id, if machine(t) == W64 { TY_I64 } else { TY_I32 }), node) };
        }
        if nodes[left].kind == N_CAST || nodes[right].kind == N_CAST {
            let together = if a.type_id == b.type_id { a.type_id } else { common_type(a.type_id, b.type_id) };
            if nodes[right].kind == N_CAST && nodes[left].kind != N_FLOAT && !literal_tree(left) && together == a.type_id { context_cast(right, cast_from, a.type_id); } else if nodes[left].kind == N_CAST && nodes[right].kind != N_FLOAT && !literal_tree(right) && together == b.type_id { context_cast(left, left_from, b.type_id); }
            if is_float(want) && nodes[right].kind == N_FLOAT { context_cast(left, left_from, want); } else if is_float(want) && nodes[left].kind == N_FLOAT { context_cast(right, cast_from, want); }
        }
        if comparison { note_always(op, left, right, a, b, node); return value_of(TY_BOOL, compare_numbers(op, a, b, node)); }
        // A whole number with a type and a fraction without one: still any float.
        let loose = is_integer(a.type_id) && !a.flex && b.flex && is_float(b.type_id) || is_integer(b.type_id) && !b.flex && a.flex && is_float(a.type_id);
        if (a.type_id == TY_U64) != (b.type_id == TY_U64) && !a.flex && !b.flex && is_integer(a.type_id) && is_integer(b.type_id) && (is_signed(a.type_id) || is_signed(b.type_id)) { operands_differ(node, a.type_id, b.type_id); }
        t = if loose { if want == TY_F32 { TY_F32 } else { TY_F64 } } else { meet(a, b, op == T_AND || op == T_OR || op == T_XOR, node) };
        let x = convert_number(leaf(a, 0), a.type_id, t); let y = convert_number(leaf(b, 0), b.type_id, t);
        return Val { kind: V_VALUE, flex: a.flex && b.flex || loose && t == TY_F64, type_id: t, a: calculate(op, t, x, y, node) };
    }
    if !comparison && is_plain(a.type_id) && has_numbers(b.type_id) { return elementwise(op, a, b, node); }
    if op == T_EQ || op == T_NE {
        let apart = (types[a.type_id].class == C_ENUM) != (types[b.type_id].class == C_ENUM) && !is_variant_of(a.type_id, b.type_id) && !is_variant_of(b.type_id, a.type_id) || is_plain(a.type_id) != is_plain(b.type_id);
        if apart { operands_differ(node, a.type_id, b.type_id); return value_of(TY_BOOL, const32(0)); } return value_of(TY_BOOL, equal_values(a, b, op == T_NE, node));
    }
    operands_differ(node, a.type_id, b.type_id); return number(0);
}
recursive fn named_literal(g: i64) -> bool { if (globals[g].known & 2) == 0 { open_value(g); let good = literal_tree(globals[g].value); open_sizes.pop(); if !good { return false; } globals[g].known |= 2; } return true; }
recursive fn literal_tree(node: i64) -> bool {
    let n: const Node& = nodes[node]; if n.kind == N_UNARY { return n.op != T_NOT && literal_tree(n.a); } if n.kind == N_BINARY { return literal_tree(n.a) && literal_tree(n.b); }
    if n.kind != N_NAME { return n.kind == N_INT; } if find_var(n.name) >= 0 { return false; } let g = find_global(n.name); return g >= 0 && globals[g].kind == G_CONST && !globals[g].moves && globals[g].type_node < 0 && globals[g].value >= 0 && named_literal(g);
}
recursive fn is_written(node: i64) -> bool {
    let n: const Node& = nodes[node]; if n.kind == N_UNARY || n.kind == N_CAST { return is_written(n.a); } if n.kind == N_BINARY { return is_written(n.a) && is_written(n.b); }
    if n.kind != N_NAME { return n.kind == N_INT; } if find_var(n.name) >= 0 { return false; } let g = find_global(n.name); return g >= 0 && globals[g].kind == G_CONST && !globals[g].moves;
}
// Whether the type of one side alone decides how it compares with a number.
fn note_always(op: u8, left: i64, right: i64, a: Val, b: Val, node: i64) {
    if op == T_EQ || op == T_NE || !is_integer(a.type_id) || !is_integer(b.type_id) { return; } let known = is_const(a.a) && is_written(left); if known == (is_const(b.a) && is_written(right)) { return; }
    let t = if known { b.type_id } else { a.type_id }; let other = if known { a.type_id } else { b.type_id }; var k = const_value(if known { a.a } else { b.a }); if !is_signed(other) && other != TY_U64 { k &= (1 << bits_of_type(other)) - 1; } if k < 0 && other == TY_U64 { return; } let less = known == (op == T_GT || op == T_GE); let equal = op == T_LE || op == T_GE;
    let low = if !is_signed(t) { 0 } else if t == TY_I64 { -9223372036854775807 - 1 } else { -(1 << bits_of_type(t) - 1) }; let high = if t == TY_U64 || t == TY_I64 { 9223372036854775807 } else { (1 << bits_of_type(t) - is_signed(t) as i64) - 1 };
    // `less`: whether the value is less than k.
    let never = if less { if equal { low > k } else { low >= k } } else { t != TY_U64 && (if equal { high < k } else { high <= k }) };
    let always = if less { t != TY_U64 && (if equal { high <= k } else { high < k }) } else { if equal { low >= k } else { low > k } };
    if never || always { warn(WARN_ALWAYS, nodes[node].at, t, always as i32); }
}
recursive fn calculate(op: u8, t: i32, x: i32, y: i32, node: i64) -> i32 {
    if op != T_MOD || !is_float(t) { return arithmetic(op, t, x, y, node); }
    let first = open_vals.len; open_vals.push(value_of(TY_F64, convert_number(x, t, TY_F64))); open_vals.push(value_of(TY_F64, convert_number(y, t, TY_F64)));
    let r = call_named(intern("rt::float_rest") as i32, first, node); open_vals.resize(first); return convert_number(leaf(r, 0), TY_F64, t);
}
// ---- numbers in structs and arrays: one by one --------------------------------

recursive fn only_numbers(t: i32) -> bool {
    let c = types[t]; if t < TY_FIRST { return is_integer(t) && t != TY_VARINT || is_float(t); } if c.links || c.owner { return false; } if c.class == C_FIXED { return only_numbers(c.a); }
    if c.class != C_STRUCT || c.field_count == 0 { return false; } for f in c.fields..c.fields + c.field_count { if !only_numbers(fields[f].type_id) { return false; } } return true;
}
// Whether values of the type have indexes, `grows`: of an array that grows.
var seen_types: i32[>..] = [];
recursive fn has_index(t: i32, grows: bool = false) -> bool {
    let c = types[t]; if c.index > 0 { var g: i32 = 0; var offset: i32 = 0; return !grows || index_array(c.index, g, offset) != C_FIXED; } if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if has_index(fields[f].type_id, grows) { return true; } } }
    if c.class == C_ENUM { for v in c.fields..c.fields + c.field_count { if variants[v].payload >= 0 && has_index(variants[v].payload, grows) { return true; } } } if c.class < C_REF || c.class > C_LIMITED || contains(seen_types, c.a) { return false; }
    seen_types.push(c.a); let has = has_index(c.a, grows); seen_types.pop(); return has;
}
fn has_numbers(t: i32) -> bool { return t >= TY_FIRST && (types[t].class == C_STRUCT || types[t].class == C_FIXED) && only_numbers(t) && !(index_used && has_index(t)); }
// The type of the first number in it.
recursive fn first_number(t: i32) -> i32 { return if t < TY_FIRST { t } else if types[t].class == C_FIXED { first_number(types[t].a) } else { first_number(fields[types[t].fields].type_id) }; }
// Whether all are integers or all fractions, or of the same type.
recursive fn one_kind(t: i32, like: i32, exactly: bool) -> bool {
    let c = types[t]; if t < TY_FIRST { return if exactly { t == like } else { is_float(t) == is_float(like) }; } if c.class == C_FIXED { return one_kind(c.a, like, exactly); }
    for f in c.fields..c.fields + c.field_count { if !one_kind(types[fields[f].type_id].base, like, exactly) { return false; } } return true;
}
// Number `k` of `v`, or `v` itself if it is one. Without `b` the sign changes.
fn own_number(v: Val, k: i64, t: i32, node: i64) -> i32 {
    if !is_plain(v.type_id) { return leaf(v, k); } if v.type_id != t && !(is_float(t) && is_integer(v.type_id)) && !(if v.flex { adapts(v, t) || is_float(t) } else { goes_into(v.type_id, t) }) { mismatch(node, v.type_id, t); }
    return convert_number(leaf(v, 0), v.type_id, t);
}
recursive fn one_number(op: u8, a: Val, b: Val, k: i64, t: i32, node: i64) -> i32 {
    let x = own_number(a, k, t, node); if b.kind != V_NONE { return calculate(op, t, x, own_number(b, k, t, node), node); }
    if !is_signed(t) && !is_float(t) { node_error(node, "this kind of number has no such operator"); }
    return if is_float(t) { unary(if t == TY_F32 { 0x8c } else { 0x9a }, x) } else { negated(t, x, node) };
}
recursive fn flat_numbers(op: u8, t: i32, a: Val, b: Val, node: i64) -> Val {
    let from = work.len; for k in 0..leaf_count(t) { let one = one_number(op, a, b, k, leaf_type(t, k), node); work.push(one); }
    if leaf_count(t) == 1 { let one = work.pop(); return value_of(t, one); }
    let start = parts.len; for one in work[from..] { parts.push(Part { one, 0 }); } work.resize(from); return Val { kind: V_LEAVES, type_id: t, a: start as i32 };
}
fn inner_numbers(v: Val, f: i64, node: i64) -> Val { return if v.kind == V_NONE || is_plain(v.type_id) { v } else { part(v, f, node) }; }
fn element_numbers(v: Val, index: i32, node: i64) -> Val { return if v.kind == V_NONE || is_plain(v.type_id) { v } else { element(view_of(v, node), index) }; }
recursive fn each_number(op: u8, place: Val, a: Val, b: Val, node: i64) {
    let t = place.type_id; let c = types[t]; if c.flat { fill(place, flat_numbers(op, t, a, b, node), node, true); return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { each_number(op, part(place, f, node), inner_numbers(a, f, node), inner_numbers(b, f, node), node); } return; }
    if c.count <= 8 { for i in 0..c.count { let at = const64(i); each_number(op, element_numbers(place, at, node), element_numbers(a, at, node), element_numbers(b, at, node), node); } return; }
    let i = new_slot(TY_I64); set_slot(i, const64(0)); let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop(); let at = get_slot(i); jump_if(out, binary(L_LTS, at, const64(c.count)), false);
    each_number(op, element_numbers(place, at, node), element_numbers(a, at, node), element_numbers(b, at, node), node); set_slot(i, add64(at, 1)); close_loop(again); close_label(out);
}
recursive fn elementwise(op: u8, a: Val, b: Val, node: i64) -> Val {
    let t = types[if has_numbers(a.type_id) { a.type_id } else { b.type_id }].base;
    if !one_kind(t, first_number(t), b.kind != V_NONE && (is_plain(a.type_id) || is_plain(b.type_id))) { node_error(node, "the numbers in this are of different kinds"); return number(0); }
    if b.kind != V_NONE && (op < T_ADD || op > T_MOD) { node_error(node, "this has no such operator"); return number(0); }
    for v in [a, b] { if v.kind != V_NONE && !alike(v.type_id, t) && !(is_plain(v.type_id) && (is_integer(v.type_id) || is_float(v.type_id)) && (op == T_MUL || op == T_DIV)) { operands_differ(node, a.type_id, b.type_id); return a; } }
    if types[t].flat { return flat_numbers(op, t, a, b, node); } let place = room_for(t); each_number(op, place, a, b, node); return place;
}
// What the other operand should be: a number of the same kind, or the same type.
fn partner_hint(node: i64, t: i32) -> i32 { let own = foreseen(node); return if own == -1 { -1 } else if own < 0 || is_plain(own) { first_number(t) } else { t }; }
// The type that the text around an operand suggests, if it has none of its own.
fn operand_hint(node: i64, hint: i32) -> i32 {
    if hint < 0 || nodes[node].kind != N_IF && nodes[node].kind != N_BLOCK && nodes[node].kind != N_MATCH { return hint; }
    let own = foreseen(node); return if own >= 0 && is_plain(own) { own } else { hint };
}
// The type in which two numbers meet.
fn meet(a: Val, b: Val, bitwise: bool, node: i64) -> i32 {
    if (a.type_id == TY_BOOL) != (b.type_id == TY_BOOL) { operands_differ(node, a.type_id, b.type_id); }
    if a.flex && !b.flex && !(is_float(a.type_id) && !is_float(b.type_id)) && (is_float(b.type_id) || bitwise || adapts(a, b.type_id)) { return b.type_id; }
    if b.flex && !a.flex && !(is_float(b.type_id) && !is_float(a.type_id)) && (is_float(a.type_id) || bitwise || adapts(b, a.type_id)) { return a.type_id; }
    let small = if a.flex { a } else { b }; if a.flex != b.flex && is_integer(a.type_id) && is_integer(b.type_id) && is_const(small.a) { node_error(node, "this number doesn't fit the type of the other one"); }
    let t = joined_type(a.type_id, b.type_id); if t >= 0 || dead { return if t >= 0 { t } else { TY_I64 }; }
    if comparing && (a.type_id == TY_U64 || b.type_id == TY_U64) { return TY_U64; } operands_differ(node, a.type_id, b.type_id); return TY_I64;
}
var comparing: bool = false;
fn compare_numbers(op: u8, a: Val, b: Val, node: i64) -> i32 {
    comparing = true; let t = meet(a, b, false, node); comparing = false; let x = convert_number(leaf(a, 0), a.type_id, t); let y = convert_number(leaf(b, 0), b.type_id, t);
    let first = a.type_id == TY_U64; if is_float(t) || !first && b.type_id != TY_U64 { return compare(op, t, x, y); }
    // Next to a u64, a negative number is less than all others.
    let result = compare(op, TY_U64, x, y); let other = if first { y } else { x }; if !is_signed(if first { b.type_id } else { a.type_id }) || not_negative(other) { return result; }
    let below = if first { op == T_GT || op == T_GE } else { op == T_LT || op == T_LE }; return choose(binary(L_LTS, other, const64(0)), const32(if below || op == T_NE { 1 } else { 0 }), result);
}
// Where a reference leads, or where a place is.
fn target_of(v: Val) -> i32 { if v.kind == V_VALUE && v.alias > 0 { place_global(v.alias - 1); return const64(globals[v.alias - 1].address); } return if v.kind == V_MEMORY && types[v.type_id].class != C_REF { address_of(v) } else { leaf(v, 0) }; }
// A text from the program itself.
fn is_known_text(v: Val) -> bool { return v.type_id >= 0 && types[v.type_id].class == C_SLICE && types[v.type_id].a == TY_U8 && v.kind != V_MEMORY && is_const(leaf(v, 0)) && is_const(leaf(v, 1)) && is_text(const_value(leaf(v, 0)), const_value(leaf(v, 1))); }
fn known_text_of(v: Val) -> const u8[:] { let p = const_value(leaf(v, 0)); let start = statics[place_number(p)].start + place_offset(p); return image[start..start + const_value(leaf(v, 1))]; }
// Whether a value held in variables has a slice, whose items count and not its address.
recursive fn has_slice(t: i32) -> bool {
    let y = types[t]; if y.class == C_SLICE { return true; }
    if y.class == C_STRUCT { for f in y.fields..y.fields + y.field_count { if has_slice(fields[f].type_id) { return true; } } }
    if y.class == C_ENUM { for v in y.fields..y.fields + y.field_count { if variants[v].payload >= 0 && has_slice(variants[v].payload) { return true; } } }
    return false;
}
recursive fn equal_values(a: Val, b: Val, negate: bool, node: i64) -> i32 {
    var result = const32(1); let t = types[a.type_id]; if is_variant_of(a.type_id, b.type_id) { return equal_values(b, a, negate, node); }
    if t.class == C_STRUCT && t.count > 0 && types[b.type_id].class == C_STRUCT && !alike(a.type_id, b.type_id) && types[b.type_id].def == t.def && types[b.type_id].arguments == t.arguments { return const32(if negate { 1 } else { 0 }); }
    if t.class == C_ENUM {
        // The number of the variant, then its fields.
        let x = tag_of(a);
        if is_variant_of(b.type_id, a.type_id) {
            result = binary(I_EQ, x, const32(types[b.type_id].count - 1));
            if types[b.type_id].field_count > 0 && a.kind == V_MEMORY {
                let slot = new_slot(TY_BOOL); set_slot(slot, const32(0)); let out = open_label(O_BLOCK); jump_if(out, result, false);
                set_slot(slot, equal_values(inside(a, b.type_id), b, false, node)); close_label(out); result = get_slot(slot);
            }
        } else {
            let y = tag_of(b);
            result = binary(I_EQ, x, y);
            if (!t.flat || has_slice(a.type_id)) && !(is_const(result) && const_value(result) == 0) {
                let slot = new_slot(TY_BOOL); set_slot(slot, result); let out = open_label(O_BLOCK); jump_if(out, result, false);
                for i in t.fields..t.fields + t.field_count {
                    let p = variants[i].payload; if p < 0 || dead { continue; } let here_too = binary(I_EQ, x, const32(variants[i].tag)); if is_const(here_too) && const_value(here_too) == 0 { continue; } let next = open_label(O_BLOCK); jump_if(next, here_too, false);
                    set_slot(slot, equal_values(inside(a, p), inside(b, p), false, node)); jump(out); close_label(next);
                }
                close_label(out); result = get_slot(slot);
            }
        }
    } else if t.class == C_STRUCT && alike(a.type_id, b.type_id) && (!t.flat || has_slice(a.type_id)) {
        for f in t.fields..t.fields + t.field_count { let x = part(a, f, node); let y = part(b, f, node); result = binary(I_AND, result, if types[x.type_id].class == C_REF { binary(L_EQ, leaf(x, 0), leaf(y, 0)) } else { equal_values(x, y, false, node) }); } if t.coro >= 0 { result = binary(I_AND, result, same_hidden(a, b, node)); }
    } else if is_known_text(a) && is_known_text(b) { result = const32((known_text_of(a) == known_text_of(b)) as i64);
    } else if is_array(a.type_id) || is_array(b.type_id) {
        let first = open_vals.len; open_vals.push(a); open_vals.push(b); let of = types[if is_array(a.type_id) { a.type_id } else { b.type_id }].a;
        result = leaf(call_named(if of >= 0 && types[of].class == C_REF { intern("rt::same_links") as i32 } else { R_SAME }, first, node), 0); open_vals.resize(first);
    } else if t.flat && alike(a.type_id, b.type_id) {
        for i in 0..leaf_count(a.type_id) { result = binary(I_AND, result, compare(T_EQ, leaf_type(a.type_id, i), leaf(a, i), leaf(b, i))); }
    } else { operands_differ(node, a.type_id, b.type_id); }
    return if negate { lnot(result) } else { result };
}
// What stands around a cast has no type of its own yet, so none is too much.
var unsaid = false;
// The type that the last cast had before it.
var cast_from: i32 = -1;
// Whether `as` says more than the text around it, which expects the type `want`.
fn note_cast(node: i64, from: i32, to: i32, want: i32) {
    if from < TY_BOOL || to < TY_BOOL || from > TY_F64 || to > TY_F64 || from == TY_VARINT || to == TY_VARINT { return; }
    let n: i64 = nodes[node].a; let kind = nodes[n].kind; let named = kind == N_NAME || kind == N_MEMBER || kind == N_INDEX;
    let word = if kind == N_NAME || kind == N_INT { nodes[n].at } else { -1 }; let told = if (nodes[node].flags & F_BANG) != 0 { to | 1 << 24 } else { to };
    if from == to && (named || to == want && (kind == N_BINARY || kind == N_IF || kind == N_MATCH || kind == N_CAST)) { warn(WARN_SAME, nodes[node].at, word, told); return; }
    if to == want && (from != to || kind == N_INT) && (named || kind == N_INT || kind == N_CAST || kind == N_BINARY && is_integer(from) && is_float(to)) && from != TY_BOOL && (goes_into(from, to) || is_integer(from) && is_float(to) || kind == N_INT && number_fits(nodes[n].value, to)) { warn(WARN_WIDER, nodes[node].at, word, told); }
}
fn number_fits(v: i64, t: i32) -> bool { return is_float(t) || t == TY_I64 || t == TY_U64 || v >= 0 && v >> (bits_of_type(t) - is_signed(t) as i64) == 0; }
// The same for one whose context is known only later.
recursive fn context_cast(node: i64, from: i32, want: i32) {
    if nodes[node].kind != N_CAST { return; } let to = type_of(nodes[node].b); if to == want { note_cast(node, from, to, want); } else if is_float(want) && is_integer(to) && is_integer(from) && from != to { note_cast(node, from, to, to); }
}
// The array that an index belongs to. Its length never goes down.
fn indexed(index: i32, node: i64) -> Val {
    let list = (index - 2) / 2; let g: i64 = type_lists[list + 1]; let written: i64 = globals[g].type_node; var v = deref(global_value(g, node), node); let count = type_lists[list]; if count > 2 || count == 2 && !types[v.type_id].root { return wrong(node, "the array of an index is a global variable, or a field of a global `root struct`"); }
    if count == 2 { let f = find_field(v.type_id, type_lists[list + 2]); if f < 0 { return wrong(node, "no such member"); } v = part(v, f, node); }
    let t = types[v.type_id]; if t.class != C_FIXED && (t.class != C_GROW || globals[g].kind != G_VAR || globals[g].fixed || count == 1 && written >= 0 && nodes[written].kind == N_TARRAY && nodes[written].op != A_GROW) { return wrong(node, "indexes as types need the array of a global `var` that only grows (`T[>..]`), or one of fixed length"); }
    if types[t.a].owner { return wrong(node, "the elements of this array have different sizes, so nothing is an index of it"); } return v;
}
// A number for an array has to be one of its indexes.
fn as_index(v: Val, to: i32, node: i64) -> Val {
    let t = types[to].base;
    let index = settle(v); let array = indexed(types[to].index, node); let len = view_of(array, node).len; let i = convert_number(leaf(index, 0), v.type_id, TY_I64); know_index(v, i, array, len, node);
    if is_const(i) && !dead {
        let x = const_value(i); let upto = (types[to].index & 1) != 0; var text: u8[>..] = []; let within = is_const(len) && (x < 0 || x > const_value(len) || x == const_value(len) && !upto);
        if x >= 0 && !fits(x, t) { format(text, "constant ", x, " does not fit in "); type_text(t, text); text.append(" for "); type_text(to, text); return wrong(node, text); }
        if x < 0 || within { format(text, "constant ", x, " is out of range for "); type_text(to, text); if is_const(len) { var name: u8[>..] = []; index_text(types[to].index, name); format(text, " (", name[if upto { 6 } else { 4 }..], " has length ", const_value(len), ")"); } return wrong(node, text); }
    }
    check_numbers(if (types[to].index & 1) != 0 { lnot(binary(L_LTU, len, i)) } else { binary(L_LTU, i, len) }, line_of(node), WHY_INDEX, 0, 0, i, len); return value_of(to, convert_number(leaf(index, 0), v.type_id, t));
}
fn is_reference_of(node: i64) -> bool { let n = nodes[node]; return n.kind == N_UNARY && n.op == T_AND || n.kind == N_NAME && find_var(n.name) >= 0 && types[vars[find_var(n.name)].val.type_id].class == C_REF; }
recursive fn cast(node: i64, want: i32) -> Val {
    let to = type_of(nodes[node].b); let v = deref(expr(nodes[node].a, -1), node);
    if types[to].index > 0 {
        if !is_integer(v.type_id) || (nodes[node].flags & F_BANG) != 0 { return wrong(node, if is_integer(v.type_id) { "`as!` can't make an index, as nothing would look at the array" } else { "only an integer can become an index" }); }
        return as_index(v, to, node);
    }
    // Other bytes read as a value of that type, where nothing looks whether there are enough.
    if (nodes[node].flags & F_BANG) != 0 && types[to].class == C_REF && types[to].fixed && v.kind == V_MEMORY && !alike(v.type_id, types[to].a) && is_reference_of(nodes[node].a) { return leads(to, address_of(v), whence(v)); }
    if (nodes[node].flags & F_BANG) != 0 && types[to].class == C_REF && !types[to].fixed && v.kind != V_NONE && !alike(v.type_id, types[to].a) && is_reference_of(nodes[node].a) { also(SAY_HELP, "write `const` before the type"); return wrong(node, "only a `const` reference can look at other bytes with `as!`"); }
    if !is_plain(to) || !is_plain(v.type_id) { return convert(v, to, node); }
    let inner: i64 = nodes[node].a; if nodes[inner].kind == N_CAST && v.type_id != to && is_integer(v.type_id) && is_integer(to) && is_integer(cast_from) && goes_into(cast_from, to) { context_cast(inner, cast_from, v.type_id); }
    cast_from = v.type_id; note_cast(node, v.type_id, to, if unsaid { -1 } else { want });
    if strict(node) && (nodes[node].flags & F_BANG) == 0 { check_cast(leaf(v, 0), v.type_id, to, node); } return value_of(to, convert_number(leaf(v, 0), v.type_id, to));
}
fn is_literal(node: i64) -> bool { return nodes[node].kind == N_INT || nodes[node].kind == N_UNARY && nodes[nodes[node].a].kind == N_INT; }
// A written number that can never be right is a mistake already here.
fn surely(c: i32, node: i64, message: const u8[:]) { if is_const(c) && const_value(c) == 0 && is_literal(node) { node_error(node, if nodes[node].kind == N_UNARY && nodes[node].op == T_SUB { "array index must be nonnegative" } else { message }); } }
fn slice_expr(node: i64) -> Val {
    let n = nodes[node]; let of = base_of(n.a, node); let w = view_of(of, node); let known = of.type_id >= 0 && types[of.type_id].class == C_FIXED && (n.flags & (F_FROM_END | F_TO_END)) == 0; let held = if n.b >= 0 && !quiet_one(n.b) || n.c >= 0 && !quiet_one(n.c) { items(w) } else { 0 };
    let low = if n.b >= 0 { index_value(n.b, of, w.len, (n.flags & F_FROM_END) != 0) } else { const64(0) };
    let high = if n.c >= 0 { index_value(n.c, of, w.len, (n.flags & F_TO_END) != 0) } else { w.len }; note_use(held);
    if n.c >= 0 { if known { surely(lnot(binary(L_LTU, w.len, high)), n.c, "slice bound is outside the fixed array"); } check(lnot(binary(L_LTU, w.len, high)), line_of(node), WHY_SLICE); } if n.b >= 0 && known { surely(lnot(binary(L_LTU, if n.c >= 0 && is_literal(n.c) { high } else { w.len }, low)), n.b, "slice start exceeds its end"); }
    check(lnot(binary(L_LTU, high, low)), line_of(node), WHY_SLICE);
    var r = pair(slice_of(w.element, w.fixed == 1), address_of(element(w, low)), binary(L_SUB, high, low), items(w)); if w.fixed >= BY_PARAM { r.fixed = w.fixed; } return r;
}
// A truth value: a bool, or whether an optional reference leads anywhere.
fn holds(v: Val, node: i64) -> i32 { if v.type_id != TY_BOOL { node_error(node, "condition requires bool or an optional reference"); return const32(0); } return leaf(v, 0); }
recursive fn condition(node: i64) -> i32 {
    let v = expr(node, -1);
    if types[v.type_id].class == C_REF && types[v.type_id].optional { return lnot(unary(L_EQZ, leaf(v, 0))); }
    if nodes[node].kind == N_NAME && types[v.type_id].class == C_REF { let own = find_var(nodes[node].name); let p = if own >= 0 { vars[own].previous } else { -1 }; if p >= 0 && alike(vars[p].val.type_id, reference_to(types[v.type_id].a, true)) { return const32(1); } }
    if types[v.type_id].class == C_REF && types[types[v.type_id].a].class == C_REF { return lnot(unary(L_EQZ, leaf(memory(types[v.type_id].a, leaf(v, 0), 0, ALIAS_REFERENCE + plain_class(types[v.type_id].a), leaf_from(v, 0)), 0))); }
    return holds(deref(v, node), node);
}
// Where a condition holds or not, an optional reference that it asked for leads
// somewhere: a variable with the same name stands for it.
recursive fn narrow(node: i64, holds: bool) {
    let n = nodes[node]; if dead { return; }
    if n.kind == N_UNARY && n.op == T_NOT { narrow(n.a, !holds); return; }
    if n.kind == N_BINARY {
        if n.op == (if holds { T_ANDAND } else { T_OROR }) { narrow(n.a, holds); narrow(n.b, holds); }
        else if (n.op == T_NE && holds || n.op == T_EQ && !holds) && nodes[n.b].kind == N_NULL { narrow(n.a, true); }
        return;
    }
    if n.kind != N_NAME || !holds { return; } let v = find_var(n.name);
    // Who has the frame of a coroutine can change its parameters.
    let open = v >= 0 && in_frame(vars[v].val) && (vars[v].mutable || vars[v].val.offset < coros[co.c].state_at);
    if open { assured.push(vars[v].val.offset); } if v < 0 || open || vars[v].mutable || vars[v].frame != frame { return; }
    var p = vars[v].val; if p.type_id < 0 || types[p.type_id].class != C_REF || !types[p.type_id].optional || is_link(p.type_id) { return; }
    p.type_id = reference_to(types[p.type_id].a, false, types[p.type_id].fixed); declare_var(n.name, p, false); vars[vars.len - 1].val.linear = p.linear;
}
// If this has parts that are only worked out when they count.
var apart: bool = false;           // the condition of a loop: two jumps that nearly always go the same way
recursive fn in_steps(node: i64) -> bool {
    let n = nodes[node]; return n.kind == N_BINARY && (n.op == T_ANDAND || n.op == T_OROR) && (apart || !cheap(n.b) || in_steps(n.a));
}
// Leaves for the label if the condition is `when`, else goes on.
recursive fn branch(node: i64, l: i32, when: bool) {
    if has_yields(node) { let c = condition(node); jump_if(l, c, when); return; }
    let op = nodes[node].op; let kind = nodes[node].kind;
    if kind == N_UNARY && op == T_NOT { branch(nodes[node].a, l, !when); return; }
    if in_steps(node) {
        if (op == T_OROR) == when { branch(nodes[node].a, l, when); if !dead { branch(nodes[node].b, l, when); } return; }
        let past = open_label(O_BLOCK);
        branch(nodes[node].a, past, !when); if !dead { branch(nodes[node].b, l, when); }
        close_label(past); return;
    }
    let was = apart; apart = false; let c = condition(node); apart = was; jump_if(l, c, when);
}

// ---- records and arrays -------------------------------------------------------------------

// The binding for a field, or its default; -1 if it has none.
fn binding_of(node: i64, f: i64, position: i64) -> i32 {
    var b = nodes[node].b; var i = 0;
    while b >= 0 { if nodes[b].name == fields[f].name || nodes[b].name < 0 && i == position { return nodes[b].a; } b = nodes[b].next; i++; }
    return -1;
}
recursive fn record_type(node: i64, want: i32) -> i32 {
    let a: i64 = nodes[node].a; if a < 0 { return want; }
    if nodes[a].a >= 0 { let t = type_of(nodes[a].a); if want >= 0 && is_variant_of(want, t) { let v = find_variant(t, nodes[a].name); if v >= 0 && variant_type(t, v) == want { return want; } } return t; }
    let v = if nodes[a].b < 0 { find_var(nodes[a].name) } else { -1 };
    if v >= 0 && vars[v].val.kind == V_VARIANT { return vars[v].val.type_id; }
    if v >= 0 && vars[v].val.kind == V_TYPE { let t = vars[v].val.type_id; return if want >= 0 && is_variant_of(t, want) { want } else { t }; }
    let g = find_global(nodes[a].name);
    if g >= 0 && globals[g].generics >= 0 && nodes[a].b < 0 && want >= 0 && types[want].def == g { return want; }
    if g >= 0 && globals[g].generics >= 0 && nodes[a].b < 0 && globals[g].kind == G_STRUCT { return record_type_from_values(g, node); }
    return type_of(a);
}
recursive fn types_from_fields(g: i64, first: i64, from: i64, pass: i64) {
    var b = first; var position = 0;
    while b >= 0 {
        if nodes[b].kind == N_CONSTFOR { for i in 0..const_count(b) { let mark = vars.len; let open = accessors; const_bind(b, i); types_from_fields(g, nodes[b].b, from, pass); leave_scope(mark); accessors = open; } b = nodes[b].next; continue; }
        var f: i64 = globals[g].first; var i = 0; while f >= 0 && (if nodes[b].name >= 0 { nodes[f].name != nodes[b].name } else { i != position }) { f = nodes[f].next; i++; }
        if f >= 0 && nodes[f].b >= 0 {
            let v: i64 = nodes[b].a; let kind = nodes[v].kind; var t: i32 = if kind == N_RECORD { record_type(v, -1) } else if kind == N_STRING { slice_of(TY_U8, true) } else if kind == N_BOOL { TY_BOOL } else { foretold(v) };
            if t < -1 && pass == 1 { t = if t == -4 { TY_F64 } else { TY_I64 }; } if t >= 0 { unify(nodes[f].b, referred(t), globals[g].generics, from); }
        }
        b = nodes[b].next; position++;
    }
}
recursive fn record_type_from_values(g: i64, node: i64) -> i32 {
    let from = work.len; var p: i64 = globals[g].generics; while p >= 0 { work.push(-1); p = nodes[p].next; } let count = work.len - from;
    for pass in 0..2 { types_from_fields(g, nodes[node].b, from, pass); }
    for i in 0..count { if work[from + i] < 0 { node_error(node, "write the type arguments of", globals[g].name); work[from + i] = TY_I64; } }
    let arguments = find_list(work[from..]); work.resize(from); return type_with(g, arguments, count);
}
recursive fn record(node: i64, want: i32) -> Val {
    let t = record_type(node, want); if types[t].class != C_STRUCT && types[t].class != C_ENUM { return if after_unknown(node) { number(0) } else { wrong(node, "record literal requires a struct or enum variant type") }; }
    if types[t].class == C_ENUM && types[t].flat { return enum_value(t, nodes[nodes[node].a].name, node); }
    if types[t].coro >= 0 { let f = find_functions(globals[types[t].def].name); if f >= 0 && (fns[f].flags & FN_DEPRECATED) != 0 { warn_old(f, if nodes[node].a >= 0 { nodes[nodes[node].a].at } else { nodes[node].at }); } }
    let id: i32 = if types[t].holds > 0 && !dead { new_linear(L_TOKEN, -1, t) } else { 0 };
    if !types[t].flat || types[t].class != C_STRUCT || (nodes[node].flags & F_CONST) != 0 { var place = room_for(t); if id > 0 { make_home(place, id, -1); } construct(place, node, true); if id > 0 { tokens.push(id); } place.linear = id; return place; }
    if turned(node, t) { let place = room_for(t); construct_as_written(place, node, true); return place; }
    // Fields one after another; the leaves then stand in one row.
    let from = work.len;
    for f in types[t].fields..types[t].fields + types[t].field_count {
        let ft = fields[f].type_id; let v = field_value(node, f, f - types[t].fields, ft, t); if id > 0 && fields[f].linear >= 0 { let at = work.len; for k in 0..part_count(ft) { work.push(id + fields[f].linear + k); } give_away(v, at, ft, node); work.resize(at); }
        push_leaves(v);
    }
    let at = take_leaves(from); if id > 0 { tokens.push(id); }
    if types[t].leaf_count == 0 { return Val { kind: V_LEAVES, type_id: t, a: 0 }; }
    return Val { kind: V_LEAVES, type_id: t, a: at as i32, linear: id };
}
// Whether a value is looked up in an array when it is made.
fn looks_up(node: i64) -> bool { return nodes[node].kind == N_CAST && types[type_of(nodes[node].b)].index > 0; }
fn acts(node: i64) -> bool { return calls(node) || index_used && looks_up(node); }
fn is_quiet(node: i64) -> bool { if is_literal(node) { return true; } let v = if nodes[node].kind == N_NAME { find_var(nodes[node].name) } else { -1 }; return v >= 0 && !vars[v].mutable; }
// Whether it matters that fields get their values in another order than that of their declaration.
recursive fn turned(node: i64, t: i32) -> bool {
    var b = nodes[node].b; var highest: i64 = -1; var early = false; var count = 0;
    while b >= 0 {
        var f = types[t].fields + count; if nodes[b].name >= 0 { f = find_field(t, nodes[b].name); if f < 0 { no_field(b, t, nodes[b].name, "record initializer names no field"); return false; } var other = nodes[node].b; while other != b { if nodes[other].name == nodes[b].name { node_error(b, "field initialized more than once:", nodes[b].name); return false; } other = nodes[other].next; } }
        else if count >= types[t].field_count { node_error(b, "more values than fields"); return false; }
        // Of two that are turned around, one may call something if the other is a number or a `let`. No default between them may.
        if f < highest && !early {
            for g in f + 1..highest { if fields[g].init >= 0 && binding_of(node, g, g - types[t].fields) < 0 && calls(fields[g].init) { early = true; } }
            var other: i64 = nodes[node].b; var at = types[t].fields; while other != b && !early { let g = if nodes[other].name >= 0 { find_field(t, nodes[other].name) } else { at }; if g > f && (acts(nodes[b].a) && !is_quiet(nodes[other].a) || acts(nodes[other].a) && !is_quiet(nodes[b].a)) { early = true; } other = nodes[other].next; at++; }
        }
        highest = max(highest, f); b = nodes[b].next; count++;
    }
    if early && !reads_long { reads_long = true; early = turned(node, t); reads_long = false; } return early;
}
fn note_link(value: i64, t: i32) { if types[t].class == C_REF && nodes[value].kind == N_UNARY && nodes[value].op == T_AND { warn(WARN_LINK, nodes[value].at); } }
recursive fn field_value(node: i64, f: i64, position: i64, ft: i32, t: i32) -> Val {
    let b = binding_of(node, f, position);
    if b >= 0 { note_link(b, ft); stored(b, ft); let v = convert(expr(b, ft), ft, b); keeps_const(ft, v, b); return v; }
    if fields[f].init < 0 {
        if !may_be_left_out(node, f) { no_value_for(node, t); } return default_value(ft, node);
    }
    // A default is read where the struct was declared.
    let at = enter_type(t); let outer = field_frame; field_frame = frame; let v = convert(expr(fields[f].init, ft), ft, fields[f].init); field_frame = outer; leave_type(at); return v;
}
// A record whose fields come from `const for` and `const if`: one after
// another as they are written. `work` gets the fields that have a value.
fn has_part(t: i32, f: i64) -> bool { return f >= types[t].fields && f < types[t].fields + types[t].field_count; }
recursive fn construct_fields(place: Val, first: i64, count: i64&) {
    var b = first; let s = types[place.type_id];
    while b >= 0 {
        let n = nodes[b];
        if n.kind == N_CONSTIF { construct_fields(place, if is_value(condition(n.a), 1) { n.b } else { n.c }, count); }
        else if n.kind == N_CONSTFOR { for i in 0..const_count(b) { let mark = vars.len; let open = accessors; const_bind(b, i); construct_fields(place, n.b, count); leave_scope(mark); accessors = open; } }
        else {
            var name = n.name; if name >= 0 { let v = find_var(name); if v >= 0 && vars[v].val.kind == V_ACCESS { name = vars[v].val.a; if !has_part(place.type_id, vars[v].val.offset) { node_error(b, "this is a field of another type"); return; } } }
            let f = if name >= 0 { find_field(place.type_id, name) } else { s.fields + count };
            if f < 0 || f >= s.fields + s.field_count { node_error(b, "no such field"); return; }
            for k in 0..count { if work[work.len - 1 - k] == f { node_error(b, "field initialized more than once:", fields[f].name); } } construct(field_of(place, f), n.a, true); work.push(f as i32); count++;
        }
        b = n.next;
    }
}
// `const for`: how often, and the names of one time.
fn const_count(node: i64) -> i64 {
    let n = nodes[node]; if n.op == 0 || n.op == 3 { return count_list(n.a); }
    let t = type_of(n.a); if types[t].class != (if n.op == 1 { C_STRUCT } else { C_ENUM }) { if !(n.op == 1 && types[t].size == 1) { node_error(node, "this type has no such parts"); } return 0; } return types[t].field_count;
}
// The type of what reading a field gives.
fn read_type(t: i32) -> i32 { let c = types[t]; return if is_link(t) { reference_to(c.a, c.optional, c.fixed) } else if c.linear { c.twin } else if c.class == C_PLAIN { c.base } else { t }; }
recursive fn const_bind(node: i64, i: i64) {
    let n = nodes[node];
    if n.op == 0 || n.op == 3 {
        var e: i64 = n.a; for k in 0..i { e = nodes[e].next; }
        declare_var(n.name, if n.op == 3 { Val { kind: V_TYPE, type_id: type_of(e) } } else { settle(expr(e, -1)) }, false); return;
    }
    let t = type_of(n.a); let at = types[t].fields + i; let name = if n.op == 1 { fields[at].name } else { variants[at].name };
    var text = const_text(name_text(name)); declare_var(n.name, text, false); accessors++;
    if n.value > 0 { declare_var((n.value - 1) as i32, Val { kind: V_TYPE, type_id: read_type(fields[at].type_id) }, false); }
    if n.d >= 0 { declare_var(n.d, if n.op == 1 { Val { kind: V_ACCESS, type_id: fields[at].type_id, a: name, offset: at } } else { Val { kind: V_VARIANT, type_id: t, a: name } }, false); }
}
// Makes the value of an expression right in its place.
recursive fn construct_as_written(place: Val, node: i64, fresh: bool) {
    let s = types[place.type_id]; var b = nodes[node].b; var count = 0;
    while b >= 0 { let f = if nodes[b].name >= 0 { find_field(place.type_id, nodes[b].name) } else { s.fields + count }; construct(field_of(place, f), nodes[b].a, fresh); b = nodes[b].next; count++; }
    for f in s.fields..s.fields + s.field_count { if binding_of(node, f, f - s.fields) < 0 { default_field(place, f, node, fresh); } }
}
recursive fn construct(place: Val, node: i64, fresh: bool) {
    let t = types[place.type_id]; let n = nodes[node]; stored(node, place.type_id);
    if t.flat && n.kind != N_ARRAY && !(n.kind == N_RECORD && (n.flags & F_CONST) != 0) { let v = convert(expr(node, place.type_id), type_with(place), node); keeps_const(place.type_id, v, node); put_in(place, v, node, fresh); return; }
    if n.kind == N_RECORD {
        let rt = record_type(node, place.type_id);
        if alike(rt, place.type_id) || is_variant_of(place.type_id, rt) {
            var from = place;
            if t.class == C_ENUM {
                var name = nodes[n.a].name; let bound = find_var(name); if bound >= 0 { let b = vars[bound].val; if b.kind == V_VARIANT { name = b.a; } else if b.kind == V_TYPE && is_variant_of(b.type_id, rt) { name = variants[types[rt].fields + types[b.type_id].count - 1].name; } }
                let v = find_variant(rt, name); if v < 0 { no_variant(n.a, rt, nodes[n.a].name); return; }
                start_variant(place, v);
                if variants[v].payload < 0 { return; } from.type_id = variants[v].payload;
            }
            let s = types[from.type_id]; let outer_self = making; making = from; if (n.flags & F_CONST) != 0 {
                let given = work.len; var count = 0; construct_fields(from, n.b, count);
                for f in s.fields..s.fields + s.field_count { var has = false; for g in given..given + count { if work[g] == f { has = true; } } if !has { default_field(from, f, node, fresh); } } work.resize(given); making = outer_self; if s.coro >= 0 { clear_frame(from); } return;
            }
            if fresh { clear_all(from); }
            if turned(node, from.type_id) { construct_as_written(from, node, fresh); making = outer_self; if s.coro >= 0 { clear_frame(from); } return; }
            for f in s.fields..s.fields + s.field_count {
                let to = field_of(from, f);
                let b = binding_of(node, f, f - s.fields); if b >= 0 { note_link(b, fields[f].type_id); }
                if b >= 0 { construct(to, b, fresh); } else { default_field(from, f, node, fresh); }
            }
            making = outer_self; if s.coro >= 0 { clear_frame(from); } return;
        }
    }
    if n.kind == N_ARRAY && is_array(place.type_id) { construct_array(place, node, fresh); return; }
    if n.kind == N_CALL && fresh { let v = call(node, place.type_id, place); if v.kind == V_MEMORY && v.a == place.a && v.offset == place.offset { if linear_used && v.linear > 0 { let at = numbers_of(place); give_away(v, at, place.type_id, node); work.resize(at); } return; } put_in(place, v, node, fresh); return; }
    if n.kind == N_IF { if_expr(node, place.type_id, place); return; }
    if n.kind == N_BLOCK { block_expr(node, place.type_id, place); return; }
    if n.kind == N_MATCH { match_expr(node, place.type_id, place); return; }
    put_in(place, expr(node, place.type_id), node, fresh);
}
var making: Val = Val {};      // the record that `self` means
fn may_be_left_out(node: i64, f: i64) -> bool { let t = types[fields[f].type_id]; return (nodes[node].flags & F_REST) != 0 || t.class == C_REF && t.optional; }
recursive fn default_field(place: Val, f: i64, node: i64, fresh: bool) {
    let to = field_of(place, f); if fields[f].linear >= 0 && fields[f].init < 0 { let at = numbers_of(to); for k in at..work.len { note_linear(X_EMPTY, work[k]); } work.resize(at); }
    if fields[f].init >= 0 { let at = enter_type(place.type_id); let outer = field_frame; field_frame = frame; construct(to, fields[f].init, fresh); field_frame = outer; leave_type(at); }
    else if fresh && types[to.type_id].class == C_GROW { }
    else { if !may_be_left_out(node, f) { no_value_for(node, place.type_id); } fill_default(to, node); }
}
recursive fn construct_array(place: Val, node: i64, fresh: bool) {
    let n = nodes[node]; let t = types[place.type_id];
    if t.class != C_FIXED && t.class != C_LIMITED && t.class != C_GROW { node_error(node, "this array needs a place"); return; }
    let empty = inside(place, place.type_id); let packed = is_packed(place.type_id); if packed { has_packed(); }
    let base = if t.class == C_FIXED { address_of(place) } else if t.class == C_LIMITED { add64(place.a, place.offset + 8) } else { read(place.a, place.offset, TY_POINTER, start_alias()) };
    if packed && !fresh { unpack(place); }
    let w = View { base, const64(0), t.a, ALIAS_ELEMENT + plain_class(t.a), place.from, beyond(place), if t.class == C_FIXED { X_ITEM } else { X_ELEMENT } };
    if n.c >= 0 {
        let count = convert(expr(n.c, TY_I64), TY_I64, node).a; if !fresh { cut(place, false); }
        check_room(place, count, fresh, node); if packed { let rows = place; fill_with(w, const64(0), count, expr(n.b, w.element), node, false, rows); } else { fill_elements(w, const64(0), count, n.b, node); } if t.class != C_FIXED { set_length(empty, count); } return;
    }
    var e: i64 = n.b; var i = 0; if e < 0 && t.count < 0 && n.a >= 0 { let most = convert(expr(n.a, TY_I64), TY_I64, node).a; check(binary(L_LTU, most, const64(1 << 32)), line_of(node), WHY_CAPACITY); set_capacity(place, most); set_length(empty, const64(0)); return; }
    if e < 0 && fresh && t.class == C_GROW { return; } if t.count != 0 && t.class == C_GROW { var count = 0; var k = e; while k >= 0 { count++; k = nodes[k].next; } check_room(place, const64(count), fresh, node); }
    if !fresh { cut(place, true); ends_links(place, node); if t.class != C_FIXED && !quiet(e) { set_length(empty, const64(0)); } }
    while e >= 0 { if packed { open_rooms(); let room = frame_top; let stacks = stack_top; let v = expr(e, t.a); pack(place, element(w, const64(i)), v, e); take_in(v, t.a, e); close_rooms(room, stacks); } else if t.tokens { let v = convert(expr(e, t.a), t.a, e); give_away(v, -1, t.a, e); fill(element(w, const64(i)), v, e, true); } else { construct(element(w, const64(i)), e, true); } i++; e = nodes[e].next; }
    if t.class == C_FIXED { if i != t.count { node_error(node, "a different number of elements"); } } else { if t.class == C_LIMITED && i > t.count { node_error(node, "more elements than the array has room for"); return; } set_length(empty, const64(i)); }
}
// Elements from..to all get one value.
recursive fn fill_elements(w: View, from: i32, to: i32, node: i64, at: i64) {
    let count = binary(L_SUB, to, from); if has_links(w.element) && is_const(count) && const_value(count) > 0 {
        // The first is made in its place, where distances fit.
        let first = element(w, from); construct(first, node, true); let size = const64(types[w.element].size); let start = address_of(first);
        if const_value(count) <= 4 { for i in 1..const_value(count) { let e = element(w, add64(from, i)); regions.push(Region { start, size, address_of(e), false }); fill(e, first, at, true); regions.pop(); } return; }
        let i = new_slot(TY_I64); set_slot(i, add64(from, 1)); let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop(); let k = get_slot(i); jump_if(out, binary(L_LTS, k, to), false);
        let e = element(w, k); regions.push(Region { start, size, address_of(e), false }); fill(e, first, at, true); regions.pop(); set_slot(i, add64(k, 1)); close_loop(again); close_label(out); return;
    }
    let v = if types[w.element].flat { convert(expr(node, w.element), w.element, node) } else { expr(node, w.element) };
    fill_with(w, from, to, v, at);
}
// `each`: every one gets a default of its own.
recursive fn fill_with(w: View, from: i32, to: i32, v: Val, node: i64, each: bool = false, rows: Val = Val {}) {
    let size = types[w.element].size; let count = binary(L_SUB, to, from);
    var zero = types[w.element].flat && !each;
    if zero { for i in 0..leaf_count(w.element) { let o = ops[leaf(v, i)]; if o.code < O_I32 || o.code > O_F64 || o.imm != 0 { zero = false; } } }
    let start = address_of(element(w, from));
    if zero && filling && depth == 0 && is_const(start) && is_const(count) { return; }
    if zero || size == 1 && !is_link(w.element) && !each { put_effect(O_FILL, 0, start, if zero { const32(0) } else { leaf(v, 0) }, binary(L_MUL, count, const64(size))); forget_memory(); return; }
    if is_const(count) && const_value(count) <= 8 && !each && rows.kind == V_NONE { for i in 0..const_value(count) { fill(element(w, binary(L_ADD, from, const64(i))), v, node, true); } return; }
    let i = new_slot(TY_I64); set_slot(i, from);
    let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop();
    let at = get_slot(i); jump_if(out, binary(L_LTS, at, to), false);
    if each { fill_default(element(w, at), node); } else if rows.kind != V_NONE { pack(rows, element(w, at), v, node); } else { fill(element(w, at), v, node, true); } set_slot(i, add64(at, 1)); close_loop(again); close_label(out);
}
fn open_loop() -> i32 {
    let kept = keep_lengths(); let from = steady_lengths.len; if free_depth > 0 { hold_lengths(); } forget_memory(); let l = open_label(O_LOOP); if free_depth > 0 { give_lengths(from); }
    labels[l].some = given_some; keep_through(kept, l); return l;
}
fn close_loop(id: i32) {
    if !dead { for v in vars { if v.once && (labels[id].some >> v.bit - 1 & 1) == 0 && (given_some >> v.bit - 1 & 1) != 0 { node_error(0, "a loop can give this its value twice:", v.name); } } }
    check_kept(id); note_end(id, labels[id].first); depth--; open_labels.pop(); if !dead { put(O_BR, 0, -1, -1, -1, id); } if labels[id].op >= 0 { put(O_END, 1, -1, labels[id].op, -1, id); } dead = true;
}

// ---- statements that can have a value ----------------------------------------------------------

// Either every way gives a linear value, or null, or none does.
fn arrive_linear(j: Join&, v: Val, want: i32, node: i64) {
    if is_code(v) || is_nothing(v) { if j.linear > 0 { for k in 0..linears[j.linear].count { note_linear(X_EMPTY, j.linear + k); } } return; } let moves = is_token(v) || v.linear > 0 && want >= 0 && is_linear(want);
    if !moves { if j.linear > 0 { node_error(node, "one way gives a linear value here, and another only lends one"); } j.lent = true; return; }
    if j.lent { node_error(node, "one way gives a linear value here, and another only lends one"); return; } if j.linear == 0 { j.linear = new_linear(L_TOKEN, -1, v.type_id); }
    let at = work.len; for k in 0..linears[j.linear].count { work.push(j.linear + k); } give_away(v, at, v.type_id, node); work.resize(at);
}
// Takes the value of one of several ways to the same place.
recursive fn arrive(j: Join&, given: Val, wanted: i32, node: i64) {
    var v = given; let want = if wanted >= TY_FIRST { number_type(wanted) } else { wanted };
    if dead || want == TY_VOID || v.kind == V_NONE || v.type_id == TY_VOID && v.kind != V_MANY { return; }
    if v.kind == V_MANY {
        // Each value has a join of its own.
        if j.many < 0 { j.many = joins.len; for i in 0..v.offset { joins.push(Join { level: j.level }); } j.count = v.offset; }
        for i in 0..v.offset { var one = joins[j.many + i]; arrive(one, multi[v.a + i], -1, node); joins[j.many + i] = one; } return;
    }
    if index_used { j.index = if j.index < 0 { v.index } else { index_of_both(j.index, v.index) }; }
    if linear_used { if j.target.kind != V_NONE && !j.own { put_in(j.target, v, node, true); return; } arrive_linear(j, v, want, node); }
    if j.target.kind != V_NONE { if j.own && types[j.type_id].owner { open_arrays(j.target); outlives(j.level); } fill(j.target, v, node, true); return; }
    if j.type_id < 0 {
        if want < 0 && v.type_id == TY_EMPTY { j.empty = true; return; } if j.empty && v.type_id != TY_EMPTY { node_error(node, "the type of this value is not known"); }
        j.type_id = if want >= 0 && want != TY_VOID { want } else { v.type_id };
        if j.type_id == TY_EMPTY || j.type_id == TY_NULL { node_error(node, "the type of this value is not known"); }
        if !types[j.type_id].flat { j.target = room_for(j.type_id); outlives(j.level); j.own = true; fill(j.target, v, node, true); return; }
        j.flex = want < 0 && v.flex; j.slots = slots.len as i32; for i in 0..leaf_count(j.type_id) { new_slot(leaf_type(j.type_id, i)); }
    }
    if is_plain(j.type_id) && !is_code(v) { let d = deref(v, node); if is_plain(d.type_id) && d.type_id != j.type_id { v = convert(d, j.type_id, node); } }
    let c = types[j.type_id].class; if (c == C_SLICE || c == C_REF) && types[v.type_id].class != c { v = convert(v, j.type_id, node); }
    if reaches(v) == 1 { j.type_id = leading(j.type_id, 1); } else if v.fixed >= BY_PARAM && j.fixed == 0 { j.fixed = v.fixed; }
    if !v.flex { j.flex = false; } fill(Val { kind: V_SLOTS, type_id: j.type_id, a: j.slots }, v, node, true);
}
recursive fn joined(j: Join&) -> Val {
    if j.many >= 0 { let at = multi.len; for i in 0..j.count { var one = joins[j.many + i]; let v = joined(one); multi.push(v); } return Val { kind: V_MANY, a: at as i32, offset: j.count }; }
    if j.linear > 0 { tokens.push(j.linear); } if j.target.kind != V_NONE { var r = j.target; if j.own { r.linear = j.linear; } return r; } if j.type_id < 0 { return if j.empty { value_of(TY_EMPTY, const64(0)) } else { Val {} }; }
    var v = settle(Val { kind: V_SLOTS, type_id: j.type_id, a: j.slots }); v.flex = j.flex; v.linear = j.linear; v.index = max(j.index, 0); if j.fixed != 0 { v.fixed = j.fixed; } return v;
}
// The only expression in a block, or -1.
fn single(node: i64) -> i64 {
    if node < 0 || nodes[node].kind != N_BLOCK || (nodes[node].flags & F_TAIL) == 0 { return -1; }
    let first: i64 = nodes[node].b; return if nodes[first].next < 0 { first } else { -1 };
}
// The type of a value before it is made, or -1; -2 for a number without a type,
// -3 if that is negative, -4 if it is a fraction.
var placing: bool = false;         // only the type of a place is asked for, not of a number
var largest: i64 = 0;              // number among those without a type
recursive fn foreseen(node: i64) -> i32 { let t = foretold(node); return if t >= TY_FIRST { number_type(t) } else { t }; }
recursive fn foretold(node: i64) -> i32 {
    if node < 0 { return -1; } let n = nodes[node];
    if n.kind == N_INT { largest = max(largest, n.value); return -2; } if n.kind == N_FLOAT { return -4; } if n.kind == N_BOOL { return TY_BOOL; } if n.kind == N_STRING { return slice_of(TY_U8, true); }
    if n.kind == N_UNARY && n.op == T_SUB { let a = foreseen(n.a); return if a == -2 { -3 } else { a }; }
    if n.kind == N_NAME { let g = find_global(n.name); if find_var(n.name) < 0 && g >= 0 && globals[g].type_node < 0 { return if constant_text(node) { -2 } else { -1 }; } let v = find_var(n.name); return if v >= 0 && vars[v].val.flex && vars[v].val.type_id == TY_F64 { -4 } else { place_type(node) }; }
    if n.kind == N_MEMBER || n.kind == N_INDEX { return place_type(node); }
    if n.kind == N_CAST { return type_of(n.b); } if n.kind == N_SLICE && nodes[n.a].kind == N_STRING { return foreseen(n.a); } if n.kind == N_SLICE { let t = expr_hint(n.a); return if t >= 0 && is_array(t) { slice_of(types[t].a, types[t].fixed) } else { -1 }; }
    if n.kind == N_CALL && nodes[n.a].kind == N_NAME && find_var(nodes[n.a].name) < 0 { let f = find_functions(nodes[n.a].name); if f >= 0 && fns[f].next < 0 && fns[f].generics < 0 && fns[f].results >= 0 { return referred(result_of(f)); } return -1; }
    if n.kind == N_BINARY {
        if n.op >= T_ANDAND && n.op < T_ADD { return TY_BOOL; } let a = foreseen(n.a); if n.op == T_SHL || n.op == T_SHR || a == -1 { return a; }
        let b = foreseen(n.b); if a == -4 && b >= 0 && is_integer(b) || b == -4 && a >= 0 && is_integer(a) { return -4; } return if b == -1 { -1 } else if a >= TY_FIRST && has_numbers(a) { a } else if b >= TY_FIRST && has_numbers(b) { b } else { meeting(a, b) };
    }
    if n.kind == N_BLOCK || n.kind == N_LOOP { var t = if n.kind == N_BLOCK && (n.flags & F_PAST) == 0 { foretold(last_value(node)) } else { -1 }; if n.kind == N_LOOP || (n.flags & F_EARLY) != 0 { var b: i64 = n.c; while b >= 0 { t = meeting(t, foretold(nodes[b].a)); b = nodes[b].b; } } return t; }
    if n.kind == N_IF && n.c >= 0 { return meeting(foretold(n.b), foretold(n.c)); }
    if n.kind == N_MATCH { var t: i32 = -1; var arm: i64 = n.b; while arm >= 0 { if nodes[arm].kind != N_ARM { return -1; } let one = foretold_arm(n.a, arm); t = if arm == n.b { one } else { meeting(t, one) }; arm = nodes[arm].next; } return t; }
    return -1;
}
// An arm that names the fields of its variant.
recursive fn foretold_arm(of: i64, arm: i64) -> i32 {
    let a = nodes[arm]; if a.name < 0 { return foretold(a.b); } let t = place_type(of); if a.a < 0 || t < 0 || types[t].class != C_ENUM { return -1; } let v = find_variant(t, nodes[a.a].name); if v < 0 || variants[v].payload < 0 { return -1; }
    if a.name >= locals.len { locals.resize(names.len, -1); } let before = locals[a.name]; vars.push(Var { name: a.name, previous: before, frame: frame, mutable: false, val: Val { kind: V_MEMORY, type_id: variants[v].payload } }); locals[a.name] = vars.len as i32 - 1;
    let found = foretold(a.b); vars.pop(); locals[a.name] = before; return found;
}
fn last_value(node: i64) -> i64 {
    if (nodes[node].flags & F_TAIL) == 0 { return -1; } var s: i64 = nodes[node].b; while nodes[s].next >= 0 { s = nodes[s].next; } return s;
}
fn meeting(one: i32, other: i32) -> i32 {
    if one == other { return one; } let a = if one >= TY_FIRST { number_type(one) } else { one }; let b = if other >= TY_FIRST { number_type(other) } else { other };
    if a == -4 || b == -4 { let t = if a == -4 { b } else { a }; return if t == -4 || t == -1 { -4 } else if t >= 0 && !is_float(t) || t < 0 { TY_F64 } else { t }; }
    if a == -2 { return b; } if b == -2 { return a; }
    if a == -3 || b == -3 { let t = if a == -3 { b } else { a }; return if t >= 0 && is_plain(t) && !is_signed(t) && !is_float(t) { TY_I64 } else { t }; }
    if a < 0 { return b; } if b < 0 { return a; }
    if a != b && is_array(a) && is_array(b) && alike(types[a].a, types[b].a) { return if types[a].class == C_SLICE { if types[b].fixed { b } else { a } } else if types[b].class == C_SLICE { b } else { grow_of(types[a].a) }; } let t = if is_plain(a) && is_plain(b) { joined_type(a, b) } else { a }; return if t < 0 { a } else { t };
}
// The type for values that come from several places, if the first would not tell.
fn joint_type(node: i64) -> i32 { largest = 0; var t = foreseen(node); if t >= TY_BOOL && is_plain(t) && is_integer(t) && !fits(largest, t) { t = TY_I64; } return if t >= TY_BOOL && t <= TY_F64 || t >= 0 && types[t].class == C_SLICE { t } else { -1 }; }
recursive fn if_expr(node: i64, given: i32, target: Val) -> Val {
    let want = if given < 0 && target.kind == V_NONE && nodes[node].c >= 0 && nodes[node].op == 0 { joint_type(node) } else { given };
    let said = unsaid; if want != given { unsaid = true; } let v = if_typed(node, want, target); unsaid = said; return v;
}
recursive fn if_typed(node: i64, want: i32, target: Val) -> Val {
    let n = nodes[node]; if has_yields(node) { return if_with_yields(node, want, target); }
    if n.op == 0 && n.c >= 0 && nodes[n.c].kind == N_IF {
        var end: i64 = -1; let level = level(); let from = open_arms.len; var out: i32 = -2; let none = open_ifs(node, false, end, out);
        if none >= 0 {
            var j = Join { target: target, level: level }; let count = open_arms.len - from;
            for i in count {
                let a = open_arms[from + i]; close_label(a.label); if dead { continue; } learn(condition(nodes[a.node].a), true); let mark = vars.len;
                let v = block_expr(nodes[a.node].b, if j.type_id >= 0 { j.type_id } else { want }, target); leave_scope(mark); if end >= 0 { arrive(j, v, want, node); } jump(out);
            }
            close_label(none); open_arms.resize(from);
            if end >= 0 && !dead { let w = if j.type_id >= 0 { j.type_id } else { want }; let v = if nodes[end].kind == N_IF { if_expr(end, w, target) } else { block_expr(end, w, target) }; arrive(j, v, want, node); }
            close_label(out); if end < 0 && target.kind != V_NONE { node_error(node, "a value needs an `else`"); } return joined(j);
        }
    }
    let yes = single(n.b); let no = single(n.c);
    if yes >= 0 && no >= 0 && want != TY_VOID && (want < 0 || types[want].class != C_REF) && target.kind == V_NONE && cheap(yes) && cheap(no) {
        let c = condition(n.a); let a = deref(expr(yes, want), yes); let b = deref(expr(no, want), no);
        if is_plain(a.type_id) && is_plain(b.type_id) {
            var t = if want >= TY_BOOL && want <= TY_F64 && fitness(a, want) >= 0 && fitness(b, want) >= 0 { want } else if a.flex && adapts(a, b.type_id) { b.type_id } else if b.flex && adapts(b, a.type_id) { a.type_id } else { joined_type(a.type_id, b.type_id) }; if t < 0 { if !dead { mismatch(no, b.type_id, a.type_id); } t = TY_I64; }
            return Val { kind: V_VALUE, flex: a.flex && b.flex && t == a.type_id, type_id: t, a: choose(c, convert_number(leaf(a, 0), a.type_id, t), convert_number(leaf(b, 0), b.type_id, t)), index: index_of_both(a.index, b.index) };
        }
    }
    var j = Join { target: target, level: level() };
    let out = open_label(O_BLOCK);
    if n.op == 1 || yes >= 0 && nodes[yes].kind == N_NULL && n.c >= 0 && want < 0 && target.kind == V_NONE {
        // guard: the other way first, so that the rest stays in this block. Also
        // where only the other way tells the type.
        let last = frames[frame].tail; frames[frame].tail = false;
        let past = open_label(O_BLOCK); branch(n.a, past, true);
        let mark = vars.len; if !dead && n.c >= 0 { narrow(n.a, false); let v = block_expr(n.c, want, target); arrive(j, v, want, node); } leave_scope(mark);
        jump(out); close_label(past); frames[frame].tail = last;
        if !dead { narrow(n.a, true); let v = block_expr(n.b, want, target); if labels[out].jumps == 0 && target.kind == V_NONE { close_label(out); return v; } arrive(j, v, want, node); }
        close_label(out); return joined(j);
    }
    let other = open_label(O_BLOCK);
    branch(n.a, other, false); let mark = vars.len; var leaves = dead;
    if !dead {
        narrow(n.a, true); let v = block_expr(n.b, want, target); leave_scope(mark); leaves = dead;
        if n.c >= 0 { arrive(j, v, want, node); jump(out); }
    }
    close_label(other); if leaves || n.c >= 0 { narrow(n.a, false); }
    if n.c >= 0 && !dead {
        let v = if nodes[n.c].kind == N_IF { if_expr(n.c, if j.type_id >= 0 { j.type_id } else { want }, target) } else { block_expr(n.c, if j.type_id >= 0 { j.type_id } else { want }, target) };
        if j.type_id < 0 && labels[out].jumps == 0 && target.kind == V_NONE { close_label(out); return v; }
        arrive(j, v, want, node);
    }
    if n.c >= 0 && !leaves { leave_scope(mark); }
    close_label(out); if n.c < 0 && target.kind != V_NONE { node_error(node, "a value needs an `else`"); }
    return joined(j);
}
fn may_lead(v: Val) -> bool { return !dead && (v.kind == V_VALUE || v.kind == V_LEAVES) && types[v.type_id].class == C_REF; }
recursive fn block_expr(node: i64, given: i32, target: Val) -> Val {
    let mark = vars.len; let room = frame_top; let stacks = stack_top; let first_defer = defers.len; var result = Val {}; open_rooms();
    let early = (nodes[node].flags & F_EARLY) != 0; var want = given;
    if early {
        if want < 0 && target.kind == V_NONE { want = joint_type(node); }
        let l = Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join { target: target, level: level() }, want: want, defers: first_defer, vars: mark, tokens: tokens.len, early: true };
        loops.push(l);
    }
    let text = co.text; if coroutines { enter_text_of(node); } let waits = has_yields(node); let labels_from = if waits { open_entries(nodes[node].b) } else { 0 };
    var early_functions = 0; var s: i64 = nodes[node].b; let has_value = (nodes[node].flags & F_TAIL) != 0; let last_of_function = frames[frame].tail; frames[frame].tail = false;
    if (nodes[node].flags & F_FUNCTIONS) != 0 {
        // Functions of the block can call each other, whatever their order.
        written_blocks.push(Written { 0, scope, loops.len as i32, hidden }); early_functions = written_blocks.len;
        var l = s; while l >= 0 { if nodes[l].kind == N_LOCALFN && find_var(nodes[l].name) < mark { declare_var(nodes[l].name, Val { kind: V_LAMBDA, a: nodes[l].a, alias: early_functions as i32, offset: frame }, false); } l = nodes[l].next; }
    }
    while s >= 0 && (!dead || waits && places.len > labels_from) {
        if waits && !enter_entry(s) { revive(); if dead { s = nodes[s].next; continue; } }
        // Until it is reached, such a function sees what the block has by then.
        if early_functions > 0 { written_blocks[early_functions - 1].at = vars.len as i32; }
        let next: i64 = nodes[s].next;
        if next < 0 {
            frames[frame].tail = last_of_function && (nodes[s].kind == N_RETURN || nodes[s].kind == N_IF && nodes[s].op == 1);
            if has_value {
                add_stop(s, node, true); if target.kind != V_NONE && !types[target.type_id].flat { construct(target, s, true); } else { result = expr(s, want); if result.kind == V_MEMORY && want >= 0 && !early && types[want].class == C_REF && !is_link(want) && types[types[want].a].flat && result.type_id == types[want].a { result = convert(result, want, s); } if defers.len > first_defer { result = settle(result); } }
                break;
            }
        }
        if next >= 0 && !waits && !with_stops && nodes[s].kind == N_IF { let end = row_of_ifs(s); if end >= 0 { s = end; continue; } }
        add_stop(s, node, false); statement(s); s = next;
    }
    frames[frame].tail = false; if linear_used { if result.kind == V_MANY { for i in 0..result.offset { let one = leaves_with(multi[result.a + i], mark, node); multi[result.a + i] = one; } } else { result = leaves_with(result, mark, node); } }
    run_defers(first_defer); if defers.len > first_defer { defers.resize(first_defer); }
    if target.kind != V_NONE && result.kind != V_NONE { if !dead { put_in(target, result, node, true); } result = Val {}; }
    if early {
        let at = loops.len - 1;
        arrive(loops[at].join, result, want, node); close_label(loops[at].out); result = joined(loops[at].join); loops.pop();
    }
    leave_scope(mark);
    // A reference can lead to what was only made for it here.
    var placed = result.kind == V_MEMORY || may_lead(result); if result.kind == V_MANY { for i in 0..result.offset { if multi[result.a + i].kind == V_MEMORY { placed = true; } } }
    if coroutines { leave_text(node, text, placed); } if !placed { close_rooms(room, stacks); } else { floors.pop(); }
    return result;
}
// One that runs is not waiting any more, whichever way its own calls end.
var ran: Defer[>..] = [];
var deferred: i32 = -1;      // the frame of the `defer` that runs
recursive fn run_defers(first: i64) {
    let from = ran.len;
    let outer_loops = loops_from; let outer_running = deferred;
    while defers.len > first && !dead {
        let d = defers.pop(); ran.push(d); let outer = frame; let outer_here = here; let outer_scope = scope; scope = scope_of(d.written); frame = d.written.offset as i32; here = frames[frame].space;
        loops_from = loops.len; deferred = frame; block_expr(d.written.a, -1, Val {}); frame = outer; here = outer_here; scope = outer_scope;
    }
    loops_from = outer_loops; deferred = outer_running;
    while ran.len > from { defers.push(ran.pop()); }
}
recursive fn statement(node: i64) { let mark = tokens.len; statement_alone(node); if tokens.len > mark { end_tokens(mark); } }
recursive fn statement_alone(node: i64) {
    let kind = nodes[node].kind; let n = nodes[node]; noted = if kind == N_FOR { nodes[n.a].at } else { n.at };
    if kind == N_VAR { variable(node); return; }
    if kind == N_ASSIGN { assign(node); return; }
    if kind == N_MULTI {
        // What a place gets by reference is read before the first place changes.
        let first = targets_of(n.a, n.b); var target: i64 = n.b; var i = 0;
        while target >= 0 { let t = expr_hint(target); if t >= 0 && types[t].flat && types[t].class != C_REF && multi[first + i].linear <= 0 { multi[first + i] = settle(without_reference(multi[first + i], target)); } i++; target = nodes[target].next; }
        target = n.b; i = 0;
        while target >= 0 {
            if !ignored(target) {
                let place = deref(place_of(target), target); if !may_assign(target, T_ASSIGN) || place.fixed != 2 && !writable(place.fixed, target) { break; } let v = multi[first + i]; put_in(place, v, node, false); if nodes[target].kind == N_NAME { mark_given(find_var(nodes[target].name)); }
            }
            i++; target = nodes[target].next;
        }
        return;
    }
    if kind == N_CHECK { const_check(node); return; }
    if kind == N_DEFER { defers.push(Defer { lambda(n.b) }); return; }
    if kind == N_CONSTIF || kind == N_CONSTFOR { const_statement(node, -1, Val {}); return; }
    if kind == N_LOCALFN { let v = lambda(n.a); written_blocks[written_blocks.len - 1].at++; declare_var(n.name, v, false); return; }
    let room = frame_top; let stacks = stack_top; open_rooms();
    expr(node, TY_VOID);
    close_rooms(room, stacks);
}
recursive fn const_check(node: i64) {
    let c = condition(nodes[node].a); if dead { return; } if !is_const(c) { node_error(node, "this is not constant"); } else if const_value(c) == 0 { node_error(node, strings[nodes[node].value..nodes[node].value + nodes[node].b]); }
}
recursive fn const_statement(node: i64, want: i32, target: Val) -> Val {
    let n = nodes[node];
    if n.kind == N_CONSTFOR { let outer_loops = loops_from; loops_from = loops.len; for i in 0..const_count(node) { if dead { break; } let mark = vars.len; let open = accessors; const_bind(node, i); block_expr(n.b, TY_VOID, Val {}); leave_scope(mark); accessors = open; } loops_from = outer_loops; return Val {}; }
    let c = condition(n.a); if !is_const(c) { node_error(node, "this is not constant"); return Val {}; }
    if const_value(c) == 1 { return block_expr(n.b, want, target); }
    if n.c < 0 { return Val {}; } return if nodes[n.c].kind == N_CONSTIF { const_statement(n.c, want, target) } else { block_expr(n.c, want, target) };
}
// The values of a call with several results, as they are now.
recursive fn targets_of(node: i64, names_of: i64) -> i64 {
    let v = expr(node, -1); if v.kind == V_MANY && v.offset != count_list(names_of) { node_error(node, "the names need the same number of call results"); for i in 0..count_list(names_of) { multi.push(number(0)); } return multi.len - count_list(names_of); }
    if v.kind != V_MANY { node_error(node, "one value for several names"); multi.push(v); for i in 0..4 { multi.push(number(0)); } return multi.len - 5; }
    return v.a;
}
// `let a = Shape.Circle { 1 }` is known to be a circle.
recursive fn variant_named(node: i64) -> i32 {
    let a: i64 = nodes[node].a; if nodes[a].a < 0 { return -1; } let t = type_of(nodes[a].a); if types[t].class != C_ENUM { return -1; }
    let v = find_variant(t, nodes[a].name); return if v >= 0 { variant_type(t, v) } else { -1 };
}
// A copy of what a reference leads to, if that has a fixed size.
recursive fn without_reference(v: Val, node: i64) -> Val {
    if v.type_id < 0 || types[v.type_id].class != C_REF || types[v.type_id].optional { return v; } let to = types[v.type_id].a; if types[to].owner { return settle(v); }
    return if types[to].class == C_REF { settle(memory(to, leaf(v, 0), 0, ALIAS_REFERENCE + plain_class(to), leaf_from(v, 0), reaches(v))) } else { deref(v, node) };
}
// A `reusable` array has the numbers of its free elements behind it.
fn pooled(v: Val, n: Node, node: i64) -> Val {
    if (n.flags & F_POOL) == 0 || v.type_id < 0 || types[v.type_id].class != C_GROW { return v; }
    let place = room_for(v.type_id); new_stack(TY_I64); open_pool(place, nodes[node].op); fill(place, v, node, true); return place;
}
fn gives(v: i64, op: u8, node: i64) {
    if v >= 0 && vars[v].once && vars[v].bit > 0 && !dead && (given_some >> vars[v].bit - 1 & 1) != 0 && (op == T_BIND || types[vars[v].val.type_id].class != C_REF) { node_error(node, "what computes its value gives it one already:", vars[v].name); }
    mark_given(v);
}
fn mark_given(v: i64) { if v >= 0 && vars[v].bit > 0 { let bit = 1 << vars[v].bit - 1; given_all |= bit; given_some |= bit; } }
recursive fn variable(node: i64) {
    let from = vars.len; still_open = false; new_variable(node); let n: const Node& = nodes[node]; for v in vars[from..] { if v.val.kind == V_TYPE { node_error(node, "this is a type, not a value"); return; } }
    if linear_used && vars.len == from + 1 && (n.flags & F_REF) == 0 && vars[from].val.linear == 0 && vars[from].val.kind == V_MEMORY && gathers(vars[from].val.type_id) && !(n.a >= 0 && (nodes[n.a].kind == N_NAME || nodes[n.a].kind == N_MEMBER || nodes[n.a].kind == N_INDEX)) { vars[from].val.linear = GATHERS - node as! i32; } if n.a >= 0 && nodes[n.a].kind == N_YIELD && (n.flags & F_VAR) == 0 && vars.len == from + 1 && nodes[n.a].b >= 0 { vars[from].listed = n.a; } if still_open { for i in from..vars.len { vars[i].open = true; } }
    if n.a < 0 && vars.len > from {
        let one .= vars[from]; let free = free_bit(); if free == 0 || types[one.val.type_id].owner { return; } one.bit = free; one.once = (n.flags & F_VAR) == 0; let bit = 1 << free - 1; given_all &= ~bit; given_some &= ~bit;
    } if (n.flags & F_VAR) == 0 && n.a >= 0 { for i in from..vars.len { vars[i].sealed = (n.flags & F_REF) == 0 || n.b < 0; } } if vars.len == from { return; }
    let fixed: u8 = if (n.flags & F_CONST) != 0 { 1 } else if n.c >= 0 && is_const_type(n.c) { 2 } else { return; };
    for i in from..vars.len { let v .= vars[i].val; let c = types[max(v.type_id, 0)].class; if c != C_REF && c != C_SLICE && !is_code(v) && v.kind != V_TYPE { v.fixed = fixed; } }
}
var still_open: bool = false;
// What a variable without a written type starts with gives it its type, also that it
// can only read.
fn inferred(v: Val) -> Val {
    still_open = v.fixed >= BY_RESULT;
    if v.type_id < 0 || types[v.type_id].fixed || reaches(v) != 1 || types[v.type_id].base != v.type_id { return v; } var r = v; let t: const Type& = types[v.type_id];
    if t.class == C_SLICE { r.type_id = slice_of(t.a, true); } else if t.class == C_REF { r.type_id = reference_to(t.a, t.optional, true); } return r;
}
fn declare_given(name: i32, v: Val, mutable: bool, node: i64) { let from = vars.len; declare(name, v, mutable, node); if linear_used && vars.len > from { take_over(v, v.type_id, false, L_VAR, node); } }
// `push` and `alloc_ref` give the place of the new element.
fn puts_in_array(node: i64) -> bool {
    let n = nodes[node]; if n.kind != N_CALL || nodes[n.a].kind != N_MEMBER { return false; } let name = nodes[n.a].name; return (name == W_PUSH || name == W_ALLOC_REF) && find_functions(name) < 0;
}
recursive fn new_variable(node: i64) {
    let n = nodes[node]; let mutable = (n.flags & F_VAR) != 0; let marked = is_marked(n.c); let from = vars.len;
    if n.b >= 0 {
        if nodes[n.a].next >= 0 {
            var name: i64 = n.b; var value: i64 = n.a;
            while name >= 0 && value >= 0 { let v = settle(expr(value, -1)); declare_given(nodes[name].name, if mutable { inferred(v) } else { v }, mutable, node); name = nodes[name].next; value = nodes[value].next; }
            return;
        }
        let first = targets_of(n.a, n.b); var name: i64 = n.b; var i = 0;
        while name >= 0 { let given = multi[first + i]; let v = if (n.flags & F_REF) != 0 && types[given.type_id].class == C_REF || given.linear > 0 { given } else { pooled(without_reference(given, node), n, node) }; declare_given(nodes[name].name, if mutable { inferred(v) } else { v }, mutable, node); i++; name = nodes[name].next; }
        return;
    }
    // A variable keeps where a distance leads, not the distance.
    var want: i32 = if n.c >= 0 { type_of(n.c) } else { -1 }; if want >= 0 && is_link(want) { want = reference_to(types[want].a, types[want].optional, types[want].fixed); }
    if n.c >= 0 && nodes[n.c].kind == N_TPRIM && is_varint(n.c) { node_error(node, "a varint is for fields and the elements of arrays, a variable is an i64"); }
    if n.a < 0 {
        if want < 0 { node_error(node, "a variable needs a type or a value"); return; }
        if !types[want].flat { declare_var(n.name, variable_room(want), mutable); no_value_yet(want, marked); return; }
        let at = parts.len; for i in 0..leaf_count(want) { parts.push(Part { zero_of(leaf_type(want, i)) }); }
        // The value comes later.
        declare(n.name, if leaf_count(want) == 1 && types[want].class != C_STRUCT { value_of(want, parts[at].op) } else { Val { kind: V_LEAVES, type_id: want, a: at as i32 } }, true, node); no_value_yet(want, marked); return;
    }
    if (n.flags & F_REF) != 0 {
        let v = expr(n.a, -1);
        if types[v.type_id].class == C_REF { declare(n.name, convert(v, if want >= 0 { want } else { v.type_id }, node), mutable, node); return; }
        if v.kind == V_MEMORY || v.kind == V_VALUE && v.type_id == TY_NULL { let t = if want >= 0 { want } else { reference_to(v.type_id, false) }; declare(n.name, convert(v, t, node), mutable, node); return; }
        node_error(node, "a reference needs a place"); return;
    }
    if want < 0 && nodes[n.a].kind == N_RECORD { want = variant_named(n.a); }
    if want >= 0 && !types[want].flat {
        let place = if has_yields(n.a) { room_for(want) } else { variable_room(want) }; if (n.flags & F_POOL) != 0 { new_stack(TY_I64); open_pool(place, n.op); }
        let id: i32 = if types[want].holds > 0 && !dead { new_linear(L_VAR, n.name, want) } else { 0 }; if id > 0 { make_home(place, id, from); } construct(place, n.a, true); declare(n.name, place, mutable, node); if id > 0 && vars.len > from { is_owner(id); } return;
    }
    // What only the value needed is free again behind it, if that doesn't lead there.
    let count = vars.len; let stacks = stack_top; open_rooms(); valued(node, n, want, mutable, marked, from);
    if vars.len > count && !is_kept_later() && only_values(vars[count].val.type_id) && !is_code(vars[count].val) { close_rooms(frame_top, stacks); } else { floors.pop(); }
}
// A type of fixed size that leads nowhere.
fn only_values(t: i32) -> bool { return t < TY_FIRST && t != TY_EMPTY || t >= TY_FIRST && types[t].flat && !has_links(t) && can_travel(t); }
recursive fn valued(node: i64, n: Node, want: i32, mutable: bool, marked: bool, from: i64) {
    let room = frame_top; var v = first_of(expr(n.a, want)); let linear = v.linear > 0; let given = v;
    if want >= 0 { v = convert(v, want, n.a); keeps_const(want, v, node); declare(n.name, v, mutable, node); if linear_used && vars.len > from && (marked || is_linear(want)) { take_over(if is_nothing(given) { given } else { v }, want, true, L_VAR, node); } return; }
    if is_code(v) { declare(n.name, v, mutable, node); return; } if v.kind == V_MEMORY && is_link(v.type_id) { v = settle(v); }
    if v.kind == V_NONE { if !dead { node_error(node, "this has no value"); } return; }
    if types[v.type_id].class == C_REF && !types[v.type_id].optional && nodes[n.a].kind != N_UNARY && !linear { v = without_reference(v, node); if types[v.type_id].class == C_REF { declare(n.name, v, mutable, node); return; } }
    if types[v.type_id].owner && v.kind == V_MEMORY && (nodes[n.a].kind == N_NAME || nodes[n.a].kind == N_MEMBER || nodes[n.a].kind == N_INDEX || puts_in_array(n.a)) { declare_var(n.name, v, mutable); return; }
    if v.type_id == TY_EMPTY {
        // An array of what is pushed first.
        v = late_array(n.name, n.a); let place = memory(grow_of(TY_U8), v.a, v.offset, v.alias, v.from); if (n.flags & F_POOL) != 0 { for i in 2 { new_stack(TY_I64); } for i in 1..3 { open_side(place, n.op, i); } } declare_var(n.name, v, mutable); return;
    }
    if v.type_id == TY_NULL { node_error(node, "write the type of this variable"); return; }
    if !types[v.type_id].flat {
        // A copy, unless the value was made for this.
        if (n.flags & F_POOL) != 0 { v = pooled(v, n, node); } else if !is_new(v, room) { v = copy_of(v, node); }
    }
    // A fraction of numbers without a type stays one: it can become an f32.
    v.flex = v.flex && !mutable && v.type_id == TY_F64; v.linear = given.linear; declare(n.name, if mutable { inferred(v) } else { v }, mutable, node); if linear_used && vars.len > from && !is_code(v) { take_over(v, v.type_id, false, L_VAR, node); }
}
// It gets its value later.
fn no_value_yet(t: i32, marked: bool) { if (marked || is_linear(t)) && !dead { let id = new_linear(L_VAR, vars[vars.len - 1].name, t); for k in 0..part_count(t) { note_linear(X_EMPTY, id + k); } is_owner(id); } }
// Whether a name can get another value.
fn is_reference_type(t: i32) -> bool { return t >= 0 && types[t].class == C_REF; }
fn may_assign(to: i64, op: u8) -> bool {
    if nodes[to].kind != N_NAME { return true; } let v = find_var(nodes[to].name); if dead { return true; }
    if if v >= 0 { vars[v].val.kind == V_TYPE } else { let g = find_global(nodes[to].name); g >= 0 && globals[g].kind > G_CONST && globals[g].kind <= G_ALIAS } { node_error(to, str("`", name_text(nodes[to].name), "` names a type, not a variable")); return false; }
    if v < 0 { let g = find_global(nodes[to].name); if g < 0 || globals[g].kind != G_CONST || op != T_BIND && is_reference_type(globals[g].resolved) { return true; } also(SAY_NOTE, str("`", name_text(nodes[to].name), "` declared"), name_place(globals[g].at, nodes[to].name)); also(SAY_HELP, str("declare `", name_text(nodes[to].name), "` with `var` to allow reassignment")); node_error(to, "let binding cannot be assigned again:", nodes[to].name); return false; }
    if vars[v].bit > 0 { let lead = op != T_BIND && types[vars[v].val.type_id].class == C_REF; let bit = 1 << vars[v].bit - 1; if (op != T_ASSIGN && op != T_BIND || lead) && (given_all & bit) == 0 { node_error(to, "this can have no value yet:", nodes[to].name); return false; } if vars[v].once && !lead && (given_some & bit) != 0 { node_error(to, "let binding can have a value already:", nodes[to].name); return false; } }
    if !vars[v].sealed { return true; }
    if op != T_BIND && types[vars[v].val.type_id].class == C_REF && !types[vars[v].val.type_id].optional { return true; }
    set_again(to, nodes[to].name, frames[vars[v].frame].f); return false;
}
// Of the variable that was just made.
fn seal(fixed: u8) { let v .= vars[vars.len - 1]; v.sealed = true; if fixed != 0 && v.val.kind != V_NONE { let c = types[v.val.type_id].class; if c != C_REF && c != C_SLICE { v.val.fixed = fixed; } } }
// What held one variant can hold another one now.
recursive fn replaced(place: Val) {
    if linear_used && !dead && gathers(place.type_id) && !trusted_here() { error_at(noted, "this would drop the linear values in the array"); }
    if place.from == 0 || place.kind != V_MEMORY { return; } let t: const Type& = types[place.type_id];
    if t.class == C_ENUM && t.field_count > 1 { for v in t.fields..t.fields + t.field_count { if variants[v].payload >= 0 { fact(X_CUT, place.from, beyond(place), 1, place.type_id); return; } } }
    else if t.class == C_STRUCT { let first = t.fields; let end = first + t.field_count; for f in first..end { let c = types[fields[f].type_id].class; if c == C_ENUM || c == C_STRUCT { replaced(field_of(place, f)); } } }
}
// `_` takes anything, once there is one.
fn ignored(target: i64) -> bool { let n = nodes[target]; if n.kind != N_NAME || n.name != W_UNDERSCORE { return false; } if !frames[frame].ignores && find_var(n.name) < 0 { node_error(target, "assignment target is unknown"); } return true; }
recursive fn assign(node: i64) {
    let n = nodes[node]; let to: i64 = n.a; let own = if nodes[to].kind == N_NAME { find_var(nodes[to].name) } else { -1 }; defer gives(own, n.op, to);
    if ignored(to) { expr(n.b, -1); return; } if !may_assign(to, n.op) { return; } if has_yields(node) { assign_with_yields(node); return; }
    if n.op == T_BIND {
        let place = place_of(to); if place.fixed != 2 && !writable(place.fixed, node) { return; } if nodes[to].kind == N_NAME && is_plain(place.type_id) { node_error(node, "`.=` needs a reference on its left"); return; } if nodes[n.b].kind == N_CALL && has_links(place.type_id) && types[place.type_id].class == C_STRUCT { construct(place, n.b, true); return; } let v = expr(n.b, if is_link(place.type_id) { reference_to(types[place.type_id].a, types[place.type_id].optional) } else { place.type_id }); let r = convert(v, type_with(place), node); keeps_const(place.type_id, r, node); put_in(place, r, node, false); return;
    }
    if n.op == T_ASSIGN {
        if own >= 0 && vars[own].val.type_id == TY_EMPTY && vars[own].mutable {
            let v = deref(expr(n.b, -1), node); if v.type_id == TY_EMPTY { return; } if !is_array(v.type_id) { mismatch(node, v.type_id, TY_EMPTY); return; }
            var place = vars[own].val; place.type_id = found_type(place, types[v.type_id].a, node); fill(place, v, node, false); return;
        }
        // A value for an optional reference goes where it leads. Another reference replaces it.
        let hint = expr_hint(to);
        if hint >= 0 && types[hint].class == C_REF && types[hint].optional {
            let place = place_of(to); let t = types[place.type_id];
            if t.class == C_REF && t.optional {
                let v = settle(expr(n.b, if nodes[n.b].kind == N_NULL { place.type_id } else { t.a })); let kept = v.type_id == TY_NULL || v.type_id >= 0 && types[v.type_id].class == C_REF && !(types[t.a].class == C_REF);
                let goal = if kept { place } else { deref(place, node) }; if goal.fixed != 2 && !writable(goal.fixed, node) { return; } put_in(goal, v, node, false); replaced(goal); return;
            }
        }
        // The value comes first: it can still use what the place holds.
        if nodes[to].kind == N_NAME || nodes[n.b].kind <= N_NAME || nodes[n.b].kind == N_RECORD && hint >= 0 && has_links(hint) {
            let place = deref_target(place_of(to), n.b, node); if place.fixed != 2 && !writable(place.fixed, node) { return; }
            if types[place.type_id].flat { let v = expr(n.b, place.type_id); if own < 0 || !vars[own].open { keeps_const(place.type_id, v, node); } put_in(place, v, node, false); }
            else if (nodes[n.b].kind == N_ARRAY || nodes[n.b].kind == N_RECORD) && !apart_from(n.b, root_of(to), place.type_id) { put_in(place, expr(n.b, place.type_id), node, false); }
            else if nodes[n.b].kind == N_ARRAY && !types[place.type_id].owner { assign_array(place, n.b); }
            else if nodes[n.b].kind == N_ARRAY || nodes[n.b].kind == N_RECORD && (types[place.type_id].owner || has_links(place.type_id)) { construct(place, n.b, false); }
            else { let v = expr(n.b, place.type_id); put_in(place, v, node, false); }
            replaced(place); return;
        }
        let room = frame_top; open_rooms(); let place = deref_target(place_of(to), n.b, node); if place.fixed != 2 && !writable(place.fixed, node) { return; } let v = settle(expr(n.b, place.type_id)); if types[place.type_id].flat { keeps_const(place.type_id, v, node); } put_in(place, v, node, false); replaced(place); close_rooms(room, stack_top);
        return;
    }
    let place = deref(expr(to, -1), node); let t = place.type_id; if place.fixed != 2 && !writable(place.fixed, node) { return; }
    if has_numbers(t) { let old = hold(place, n.b); let v = deref(expr(n.b, partner_hint(n.b, t)), node); if !dead { fill(place, elementwise(n.op, old, v, node), node, false); } return; }
    if !is_plain(t) { node_error(node, "this has no such operator"); return; }
    let old = leaf(place, 0); let v = deref(expr(n.b, t), node); if is_code(v) { node_error(n.b, "a function cannot be used as a value"); return; } if v.type_id >= 0 && !is_plain(v.type_id) { mismatch(n.b, v.type_id, t); return; } assign_number(place, old, v, n.op, node);
}
fn assign_number(place: Val, old: i32, v: Val, op: u8, node: i64) {
    let t = place.type_id; var x = leaf(v, 0);
    if op == T_SHL || op == T_SHR { if !is_integer(t) || !is_integer(v.type_id) { operands_differ(node, t, v.type_id); return; } x = convert_number(x, v.type_id, if machine(t) == W64 { TY_I64 } else { TY_I32 }); }
    else { if v.type_id != t && !(is_float(t) && is_integer(v.type_id)) && !(if v.flex && !(is_float(v.type_id) && !is_float(t)) { adapts(v, t) || is_float(t) } else { goes_into(v.type_id, t) }) { mismatch(node, v.type_id, t); } x = convert_number(x, v.type_id, t); }
    fill(place, value_of(t, calculate(op, t, old, x, node)), node, false);
}
// The name at the start of a place, or -1.
fn root_of(node: i64) -> i32 { var e = node; while nodes[e].kind == N_MEMBER || nodes[e].kind == N_INDEX { e = nodes[e].a; } return if nodes[e].kind == N_NAME { nodes[e].name } else { -1 }; }
// Whether making the value neither reads nor changes what has the name `root`, as
// far as the text tells.
recursive fn apart_from(node: i64, root: i32, t: i32 = -1) -> bool {
    if node < 0 { return true; } let n = nodes[node]; if n.kind < N_NAME || n.kind == N_CONTINUE { return true; } if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_BREAK { return apart_from(n.a, root, t); } if n.kind == N_BINARY { return apart_from(n.a, root) && apart_from(n.b, root); }
    if n.kind == N_RETURN { return apart_from(n.b, root); } if n.kind == N_IF { return apart_from(n.a, root) && apart_from(n.b, root, t) && apart_from(n.c, root, t); }
    if n.kind == N_BLOCK { var s: i64 = n.b; while s >= 0 { if !apart_from(s, root, t) { return false; } s = nodes[s].next; } return true; }
    if n.kind == N_RECORD && (n.flags & F_CONST) == 0 && t >= 0 && types[t].class == C_STRUCT && has_links(t) {
        // Where something is does not change.
        for f in types[t].fields..types[t].fields + types[t].field_count { let b = binding_of(node, f, f - types[t].fields); if b >= 0 && !(is_link(fields[f].type_id) && nodes[b].kind >= N_NAME && nodes[b].kind <= N_INDEX && nodes[b].kind != N_CALL && !calls(b)) && !apart_from(b, root, fields[f].type_id) { return false; } } return true;
    }
    if n.kind == N_RECORD || n.kind == N_ARRAY {
        if (n.flags & F_CONST) != 0 || n.kind == N_ARRAY && n.c >= 0 && !apart_from(n.c, root) { return false; }
        var e: i64 = n.b; while e >= 0 { if !apart_from(if n.kind == N_RECORD { nodes[e].a as i64 } else { e }, root, if n.kind == N_ARRAY && t >= 0 && is_array(t) { types[t].a } else { -1 }) { return false; } e = nodes[e].next; } return true;
    }
    if n.kind != N_NAME && n.kind != N_MEMBER && n.kind != N_INDEX { return false; } if n.kind == N_INDEX && !apart_from(n.b, root) { return false; }
    let name = root_of(node); if name < 0 || name == K_SELF as i32 - 128 { return name >= 0; } let v = find_var(name);
    if v >= 0 { let t = vars[v].val.type_id; return vars[v].val.kind != V_MEMORY && n.kind == N_NAME || t >= 0 && !keeps_refs(t) && own_storage(root) && name != root; }
    let g = find_global(name); if g < 0 { return true; } if globals[g].kind > G_CONST { return true; } return name != root && own_storage(root) && expr_hint(node) >= 0 && !keeps_refs(globals[g].resolved);
}
// Whether the name stands for a place of its own, not for a reference to one.
fn own_storage(name: i32) -> bool { let v = if name >= 0 { find_var(name) } else { -1 }; if v >= 0 { return types[vars[v].val.type_id].class != C_REF && vars[v].val.fixed < BY_PARAM; } return name >= 0 && find_global(name) >= 0; }
// Every element can still read what the array held before.
recursive fn assign_array(place: Val, node: i64) {
    let t = types[place.type_id]; let n = nodes[node]; let count = count_list(n.b);
    if n.c >= 0 || count < 2 || t.class != C_FIXED && t.class != C_LIMITED { construct(place, node, false); return; }
    if !types[t.a].flat || count > 16 || count != t.count || t.class != C_FIXED { fill(place, expr(node, place.type_id), node, false); return; }
    let first = open_vals.len; var e: i64 = n.b; let w = view_of(place, node);
    while e >= 0 { let v = hold(convert(expr(e, t.a), t.a, e), nodes[e].next); open_vals.push(settle(v)); e = nodes[e].next; }
    for i in 0..count { fill(element(w, const64(i)), open_vals[first + i], node, false); }
    open_vals.resize(first);
}
// A reference variable is assigned through, except where it is optional and
// gets another reference.
fn deref_target(place: Val, value: i64, node: i64) -> Val {
    let t = types[place.type_id];
    if t.class == C_REF && t.optional { return place; }
    return deref(place, node);
}
// The type of a place, if its text tells it easily.
recursive fn expr_hint(node: i64) -> i32 { let t = place_type(node); return if t >= TY_FIRST { number_type(t) } else { t }; }
recursive fn place_type(node: i64) -> i32 {
    let n = nodes[node];
    if n.kind == N_NAME { let v = find_var(n.name); if v >= 0 { return referred(type_with(vars[v].val)); } let g = find_global(n.name); if g >= 0 && globals[g].kind <= G_CONST { return if globals[g].type_node >= 0 { written_type(g) } else if globals[g].address != 0 || globals[g].state == 1 { globals[g].resolved } else { -1 }; } return -1; }
    if n.kind == N_MEMBER { let t = place_type(n.a); if t < 0 || types[t].class != C_STRUCT { return -1; } let f = find_field(t, n.name); return if f >= 0 { referred(fields[f].type_id) } else { -1 }; }
    if n.kind == N_INDEX { let t = place_type(n.a); return if t >= 0 && is_array(t) { referred(types[t].a) } else { -1 }; }
    return if n.kind == N_CALL { foretold(node) } else { -1 };
}
fn referred(t: i32) -> i32 { return if t < 0 { -1 } else if types[t].class == C_REF && !types[t].optional { types[t].a } else { t }; }

// ---- loops --------------------------------------------------------------------------------------

recursive fn loop_expr(node: i64, given: i32) -> Val {
    if dead { return Val {}; }
    let n = nodes[node]; let want = if given < 0 { joint_type(node) } else { given };
    note_counting(n.value); loops.push(Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join { level: level() }, want: want, defers: defers.len, vars: vars.len, tokens: tokens.len, early: false, valued: n.kind != N_WHILE });
    let at = loops.len - 1;
    let waits = has_yields(node); let sure = assured.len; let had_before = had.len; forget_changed(n.value); if waits { forget_slot(co.at); next_stretch(); } let again = open_loop(); let body = if waits { open_label(O_BLOCK) } else { 0 };
    if waits { go_on(body, of_yields(n.b)); } if n.kind == N_WHILE { loops[at].again = again; apart = true; branch(n.a, loops[at].out, false); apart = false; } if waits { close_label(body); }
    loops[at].again = open_label(O_BLOCK);
    if !dead { let mark = vars.len; if n.kind == N_WHILE { narrow(n.a, true); } block_expr(n.b, -1, Val {}); leave_scope(mark); }
    close_label(loops[at].again);
    look_at_had(had_before); close_loop(again); close_label(loops[at].out); assured.resize(sure); had.resize(had_before); if waits { next_stretch(); }
    let v = joined(loops[at].join); loops.pop(); return v;
}
// The array in `array[name]`, where the array is a name or a field of one.
fn indexed_by(node: i64, name: i32) -> i64 {
    let n = nodes[node]; if n.kind != N_INDEX || nodes[n.b].kind != N_NAME || nodes[n.b].name != name { return -1; }
    var at = n.a; while nodes[at].kind == N_MEMBER { at = nodes[at].a; }
    return if nodes[at].kind == N_NAME { n.a } else { -1 };
}
// `for i in n { a[i] = b[i]; }` and `{ a[i] = 0; }` move many elements at once
// where all are within the arrays. The loop does what is left: nothing, or all.
fn move_all(n: Node, slot: i32, count: i32) {
    let first = nodes[n.b].b; if first < 0 || nodes[first].next >= 0 || nodes[first].kind != N_ASSIGN || nodes[first].op != T_ASSIGN && nodes[first].op != T_BIND || is_const(count) && const_value(count) < 32 { return; }
    let to = indexed_by(nodes[first].a, n.name); let given = nodes[first].b as i64; let from = indexed_by(given, n.name);
    let zero = nodes[given].kind == N_INT && nodes[given].value == 0; let named = nodes[given].kind == N_NAME && nodes[given].name != n.name;
    if to < 0 || from < 0 && !zero && !named { return; }
    let a = view_of(deref(expr(to, -1), to), to); if !is_plain(a.element) { return; }
    var byte = const32(0);
    if named { let v = expr(given, a.element); if v.kind != V_VALUE || !alike(v.type_id, a.element) || types[a.element].size != 1 { return; } byte = leaf(v, 0); }
    let bytes = binary(L_MUL, count, const64(types[a.element].size)); let done = open_label(O_BLOCK);
    jump_if(done, binary(L_LTU, count, const64(32)), true); jump_if(done, binary(L_LTU, a.len, count), true);
    if from < 0 { put_effect(O_FILL, 0, a.base, byte, bytes); forget_memory(); }
    else {
        let b = view_of(deref(expr(from, -1), from), from);
        if !alike(b.element, a.element) { jump(done); } else {
            jump_if(done, binary(L_LTU, b.len, count), true); jump_if(done, binary(L_LTU, binary(L_SUB, a.base, b.base), bytes), true);
            copy_bytes(a.base, b.base, bytes);
        }
    }
    if !dead { set_slot(slot, count); }
    close_label(done);
}
// Whether the function gives a reference to one of type `t`.
fn gives_reference(t: i32) -> bool { let r = frames[frame].results; if r >= 0 { for i in 0..type_lists[r] { let one = type_lists[r + 1 + i]; if types[one].class == C_REF && alike(types[one].a, t) { return true; } } } return false; }
// The numbers that a loop goes through.
struct Steps { type_id: i32 = TY_I64, from: i32, to: i32, loose: bool, index: i32 = 0 }      // what is below an index, or below a length, is an index too
recursive fn steps_of(n: Node, node: i64, first: Val) -> Steps {
    var type_id = first.type_id; var loose = first.flex; let a = settle(first); if n.c < 0 { return Steps { type_id, const_of(machine(type_id), 0), leaf(a, 0), loose, a.index & -2 }; }
    let said = unsaid; unsaid = true; let last = settle(deref(expr(n.c, if first.flex { -1 } else { type_id }), node)); unsaid = said;
    if first.flex { type_id = last.type_id; } else if !last.flex { type_id = joined_type(first.type_id, last.type_id); if type_id < 0 { mismatch(node, last.type_id, first.type_id); type_id = TY_I64; } } loose = loose && last.flex;
    let to = convert_number(leaf(last, 0), last.type_id, type_id); return Steps { type_id, convert_number(leaf(a, 0), a.type_id, type_id), to, loose, if !is_signed(a.type_id) || is_const(a.a) && const_value(a.a) >= 0 { last.index & -2 } else { 0 } };
}
// The names of one step: the number, and how many were before it.
fn name_step(n: Node, node: i64, s: Steps, i: i32, from: i32) {
    if n.d < 0 { var v = value_of(s.type_id, i); v.index = s.index; declare(n.name, v, true, node); if n.name != W_UNDERSCORE { seal(0); } }
    else { let given = type_of(n.d); let written = number_type(given); if !(if s.loose && is_const(s.to) && is_const(s.from) { const_value(s.to) <= const_value(s.from) || fits(const_value(s.to) - 1, written) && fits(const_value(s.from), written) } else { goes_into(s.type_id, written) }) { mismatch(node, s.type_id, written); } var v = value_of(given, convert_number(i, s.type_id, written)); if v.index > 0 && !dead && !index_fits(s.index, v.index) { node_error(node, "this range can go past the end of the array: its end has to be one of the array's indexes"); } declare(n.name, v, true, node); }
    if n.at >= 0 { declare(n.at, value_of(TY_I64, binary(L_SUB, convert_number(i, s.type_id, TY_I64), convert_number(from, s.type_id, TY_I64))), true, node); }
}
recursive fn for_loop(node: i64) {
    if has_yields(node) { for_with_yields(node); return; } if dead { return; }
    let n = nodes[node]; let mark = vars.len; let room = frame_top; let stacks = stack_top; let names_mark = frames[frame].names; open_rooms();
    let start = expr(n.a, -1); var first = deref(start, node); if nodes[n.a].kind == N_CALL && start.kind == V_MEMORY { first = own_copy(first, room, node); } let counted = is_integer(first.type_id);
    var array = first; let steps = if counted { steps_of(n, node, first) } else { Steps { from: const64(0), to: const64(0), loose: false } }; let type_id = steps.type_id; let from = steps.from; let to = steps.to;
    let slot = new_slot(type_id); set_slot(slot, from); let from_zero = not_negative(from);
    if counted && n.op == 1 { node_error(node, "the second name counts the steps of a range, always as an i64"); } if counted && n.c < 0 && type_id == TY_I64 { move_all(n, slot, to); }
    note_counting(n.value); loops.push(Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join { level: level() }, want: -1, defers: defers.len, vars: vars.len, tokens: tokens.len, early: false });
    let at = loops.len - 1;
    let had_before = had.len; forget_changed(n.value); forget_slot(slot); let again = open_loop();
    let i = get_slot(slot); if from_zero { ops[i].c = 1; }
    if counted {
        jump_if(loops[at].out, compare(T_LT, type_id, i, to), false);
        name_step(n, node, steps, i, from);
    } else {
        if types[start.type_id].class == C_REF && (start.kind == V_SLOTS || start.kind == V_MEMORY) { array = deref(start, node); }
        note_place(array.from); let w = view_of(array, node);
        jump_if(loops[at].out, binary(L_LTS, i, w.len), false);
        learn(binary(L_LTU, i, w.len), true);
        let e = element(w, i); if linear_used && !dead && (types[e.type_id].holds > 0 && (n.flags & F_REF) == 0 || types[e.type_id].linear && (n.flags & F_REF) != 0) { node_error(node, if types[e.type_id].linear { "write `for` without `&` here: a linear value is only looked at" } else { "write `for &` here: what holds linear values isn't copied" }); } if n.d >= 0 && type_of(n.d) != e.type_id && !dead { mismatch(node, e.type_id, type_of(n.d)); }
        if (n.flags & F_REF) != 0 {
            if types[e.type_id].class == C_REF { declare(n.name, settle(e), true, node); } else { declare(n.name, to_place(reference_to(e.type_id, false), e, whence(e)), true, node); }
        }
        // A reference to it leads to the element, if the loop does not change it.
        else if has_distance(e.type_id) && !is_link(e.type_id) || types[e.type_id].class == C_ENUM && e.kind == V_MEMORY && is_opened(n) { declare_var(n.name, e, false); }
        else if types[e.type_id].flat && types[e.type_id].class != C_REF && e.kind == V_MEMORY && (has_stamp(true, n.name, frames[frame].names) || gives_reference(e.type_id)) && !has_stamp(false, n.name, frames[frame].names) { declare_var(n.name, e, false); }
        // One with arrays is the element itself.
        else if types[e.type_id].owner { declare_var(n.name, e, true); }
        else if types[e.type_id].flat || is_link(e.type_id) { declare(n.name, settle(e), true, node); if n.name != W_UNDERSCORE { seal(1); } }
        else { let place = room_for(e.type_id); fill(place, e, node, true); declare(n.name, place, true, node); if n.name != W_UNDERSCORE { seal(1); } }
        if n.at >= 0 { let t = if n.op == 1 { type_of(n.c) } else { TY_I64 }; let most = if array.type_id >= 0 && types[array.type_id].class == C_LIMITED { types[array.type_id].count - 1 } else if is_const(w.len) { const_value(w.len) - 1 } else { 1 << 62 }; if !(fits(most, t) || fits(1 << 62, t)) && !dead { mismatch(node, TY_I64, t); } declare(n.at, value_of(t, convert_number(i, TY_I64, t)), true, node); }
    }
    loops[at].again = open_label(O_BLOCK);
    if !dead { block_expr(n.b, -1, Val {}); }
    close_label(loops[at].again);
    if !dead { set_slot(slot, binary(if machine(type_id) == W64 { L_ADD } else { I_ADD }, i, const_of(machine(type_id), 1))); }
    look_at_had(had_before); close_loop(again); close_label(loops[at].out); loops.pop(); had.resize(had_before);
    leave_scope(mark); close_rooms(room, stacks);
}
fn is_hidden(l: i64) -> bool { var h = hidden; while h >= 0 { if l >= hidings[h].from && l < hidings[h].to { return true; } h = hidings[h].parent; } return false; }
var loops_from: i64 = 0;       // the first one that the text can leave
recursive fn leave_loop(node: i64) {
    let n = nodes[node]; var at = loops.len - 1;
    while at >= 0 && (loops[at].frame != frame || loops[at].function || is_hidden(at) || n.kind == N_CONTINUE && loops[at].early) { at--; }
    if at < loops_from { node_error(node, if at < 0 { "no loop to leave" } else { "this can't leave a `defer` or `const for`" }); return; }
    if n.a >= 0 { if loops[at].again >= 0 && !loops[at].valued { node_error(node, "only `loop` and a block can give a value"); return; } let want = loops[at].want; let v = leaves_with(expr(n.a, want), loops[at].vars, node); arrive(loops[at].join, v, want, node); }
    run_defers(loops[at].defers); leave_linear(loops[at].vars, loops[at].tokens);
    if n.kind == N_BREAK { jump(loops[at].out); } else { jump(loops[at].again); }
}
var seen_tags: i32[>..] = [];     // of the matches that are open
struct Matching { taken: i64, seen: i64, v: Val, fresh: bool, tag: i32, plain: i32, chosen: bool, join: Join, out: i32, left: i64, want: i32, target: Val, node: i64, listed: i64 = -1, all: bool = false }
fn matching(given: Val, room: i64, want: i32, target: Val, node: i64, out: i32) -> Matching {
    var v = given; if is_code(v) || v.type_id < 0 || types[v.type_id].class != C_ENUM && v.type_id != TY_BOOL && !is_integer(v.type_id) { if !dead { node_error(nodes[node].a, "match requires an integer, bool or enum"); } v = number(0); }
    let t = types[v.type_id]; let chosen = t.class == C_ENUM; let on: i64 = nodes[node].a; var listed: i64 = -1;
    // Only some variants can come back from a `yield` that lists them.
    if chosen && nodes[on].kind == N_YIELD && nodes[on].b >= 0 { listed = on; } else if chosen && nodes[on].kind == N_NAME { let named = find_var(nodes[on].name); if named >= 0 { listed = vars[named].listed; } }
    return Matching { taken: taken.len, seen: seen_tags.len, v: v, fresh: is_new(v, room), tag: if chosen { tag_of(v) } else { leaf(v, 0) }, plain: if chosen { TY_I32 } else { v.type_id }, chosen: chosen, join: Join { target: target, level: level() }, out: out, left: if listed >= 0 { count_list(nodes[listed].b) } else if chosen { t.field_count } else { -1 }, want: want, target: target, node: node, listed: listed };
}
// The same arms are needed whether the value is known here or not.
fn covers(m: Matching&) { if m.all { return; } even_dead = true; if !m.chosen { also(SAY_HELP, "integer match requires a wildcard arm `_ => ...`"); node_error(m.node, "match does not cover every possible value"); } else if m.left > 0 { left_out(m); } even_dead = false; }
fn is_listed(listed: i64, name: i32) -> bool { if listed < 0 { return true; } var b: i64 = nodes[listed].b; while b >= 0 { if nodes[b].name == name { return true; } b = nodes[b].next; } return false; }
recursive fn match_expr(node: i64, given: i32, target: Val) -> Val {
    if has_yields(node) { return match_with_yields(node, given, target); }
    let want = if given < 0 && target.kind == V_NONE { joint_type(node) } else { given };
    let said = unsaid; if want != given { unsaid = true; } let v = match_typed(node, want, target); unsaid = said; return v;
}
recursive fn match_typed(node: i64, want: i32, target: Val) -> Val {
    let n = nodes[node]; let room = frame_top; var given = expr(n.a, -1); if given.kind == V_TYPE { node_error(n.a, "this is a type, not a value"); given = number(0); } let v = settle(deref(given, node)); let chosen = types[v.type_id].class == C_ENUM;
    var m = matching(v, room, want, target, node, open_label(O_BLOCK)); if dead { m.all = true; }
    if !dead && patterns_of(n.b) >= 5 { switch_arms(m, n.b); } else { match_arms(m, n.b); }
    covers(m); if !dead && chosen { put(O_UNREACHABLE); dead = true; }
    seen_tags.resize(m.seen); taken.resize(m.taken); close_label(m.out); return joined(m.join);
}
// Whether a `match` in the loop names the fields of the element with `&`.
fn is_opened(n: Node) -> bool { for e in events[n.value >> 32..n.value & 0xffffffff] { if e.callee == E_ADDRESS && e.position == 1 && e.name == n.name { return true; } } return false; }
// What the numbers of a pattern are. They are known here.
recursive fn pattern_value(node: i64, t: i32) -> Val {
    let v = deref(expr(node, t), node); if v.kind != V_VALUE || !is_const(v.a) { node_error(node, "a pattern needs a constant"); return value_of(t, zero_of(leaf_type(t, 0))); }
    if is_integer(v.type_id) && is_integer(t) { let x = const_value(convert_number(v.a, v.type_id, TY_I64)); if if v.type_id == TY_U64 && x < 0 { t != TY_U64 } else { !fits(if v.inverse && x < 0 { ~x } else { x }, t) } { var s = str("match pattern does not fit the scrutinee type "); type_text(t, s); node_error(node, s); return value_of(t, zero_of(leaf_type(t, 0))); } } return v;
}
// The ranges that the arms of the open matches take. One that is taken already is a mistake.
struct Taken { low: i64, high: i64, named: bool }
var taken_before: i64 = 0;        // without those of the arm itself: two names can mean the same
var taken: Taken[>..] = [];
fn note_covered(m: Matching&, low: Val, high: Val, node: i64) {
    if !is_integer(m.plain) || !is_integer(low.type_id) || !is_integer(high.type_id) || !is_const(low.a) || !is_const(high.a) { return; }
    // As signed numbers in the order of the type.
    let turn: i64 = if m.plain == TY_U64 { -9223372036854775807 - 1 } else { 0 }; let from = const_value(convert_number(low.a, low.type_id, TY_I64)) ^ turn; let to = (const_value(convert_number(high.a, high.type_id, TY_I64)) ^ turn) - (if nodes[node].kind == N_RANGE { 1 } else { 0 });
    if to < from { node_error(node, "this range is empty"); return; }
    var at = from; var found = true; while found { found = false; for t in taken[m.taken..taken_before] { if t.low <= at && at <= t.high { if t.high >= to { node_error(node, "earlier patterns take this already"); return; } at = t.high + 1; found = true; } } }
    let n = nodes[node]; let named = !is_literal(if n.kind == N_RANGE { n.a as i64 } else { node }) || n.kind == N_RANGE && !is_literal(n.b);
    if !named { for t in taken[taken_before..] { if !t.named && t.low <= to && from <= t.high { node_error(node, "this arm has this pattern already"); return; } } }
    taken.push(Taken { from, to, named });
}
recursive fn match_arms(m: Matching&, first: i64) {
    var arm = first; let v = m.v;
    while arm >= 0 {
        let a = nodes[arm];
        if a.kind == N_CONSTIF { match_arms(m, if is_value(condition(a.a), 1) { a.b } else { a.c }); arm = a.next; continue; }
        if a.kind == N_CONSTFOR { for i in 0..const_count(arm) { let mark = vars.len; let open = accessors; const_bind(arm, i); match_arms(m, a.b); leave_scope(mark); accessors = open; } arm = a.next; continue; }
        if a.a < 0 && a.next >= 0 { node_error(nodes[arm].next, "`_` takes everything: this arm is never reached"); }
        // An arm before this one takes the value: only what it may be is looked at.
        if a.a < 0 { m.all = true; } if dead { var none: i32 = -1; if a.a >= 0 && !m.all { even_dead = true; arm_condition(m, arm, none); even_dead = false; } arm = a.next; continue; }
        let next = open_label(O_BLOCK); let mark = vars.len; var payload: i32 = -1;
        if a.a >= 0 {
            let c = arm_condition(m, arm, payload);
            // The last variant needs no test.
            if !(m.chosen && m.left == 0) { jump_if(next, c, false); }
        }
        arm_body(m, arm, payload); jump(m.out); leave_scope(mark); close_label(next); arm = nodes[arm].next;
    }
}
// Whether the value is one of an arm's patterns. Which numbers those are goes to `picks`.
struct Pick { low: i64, high: i64, arm: i32 }
var picks: Pick[>..] = [];
fn pick(m: Matching&, low: Val, high: Val) {
    if !is_integer(m.plain) || !is_integer(low.type_id) || !is_integer(high.type_id) || !is_const(low.a) || !is_const(high.a) { picks.push(Pick { 1, 0, 0 }); return; }
    picks.push(Pick { const_value(convert_number(low.a, low.type_id, TY_I64)), const_value(convert_number(high.a, high.type_id, TY_I64)), 0 });
}
recursive fn arm_condition(m: Matching&, arm: i64, payload: i32&) -> i32 {
    let v = m.v; taken_before = taken.len; var c = const32(0); var p: i64 = nodes[arm].a;
            while p >= 0 {
                if m.chosen {
                    var name = nodes[p].name; let bound = find_var(name); if bound >= 0 && vars[bound].val.kind == V_VARIANT { name = vars[bound].val.a; if !same_enum(vars[bound].val.type_id, types[v.type_id].base) { node_error(p, "this is a variant of another enum"); break; } }
                    var which = find_variant(v.type_id, name); let inside = globals[types[v.type_id].def].space;
                    if which < 0 && inside >= 0 { let t = types[v.type_id]; for i in t.fields..t.fields + t.field_count { if qualify(inside, variants[i].name) == name { which = i; } } }
                    if which < 0 { no_variant(p, types[v.type_id].base, nodes[p].name, "match pattern names no variant of this enum"); break; }
                    let t: i64 = variants[which].tag; picks.push(Pick { t, t, 0 }); c = choose(c, const32(1), binary(I_EQ, m.tag, const32(t))); payload = variant_type(v.type_id, which); if is_listed(m.listed, variants[which].name) { m.left--; } for s in seen_tags[m.seen..] { if s == variants[which].tag { node_error(p, "this variant has an arm already"); } } seen_tags.push(variants[which].tag);
                } else if nodes[p].kind == N_RANGE {
                    let low = pattern_value(nodes[p].a, m.plain); let high = pattern_value(nodes[p].b, m.plain); note_covered(m, low, high, p); pick(m, low, high); if picks[picks.len - 1].low <= picks[picks.len - 1].high { picks[picks.len - 1].high--; }
                    c = choose(c, const32(1), binary(I_AND, compare_numbers(T_GE, value_of(m.plain, m.tag), low, p), compare_numbers(T_LT, value_of(m.plain, m.tag), high, p)));
                } else { let one = pattern_value(p, m.plain); note_covered(m, one, one, p); pick(m, one, one); c = choose(c, const32(1), compare_numbers(T_EQ, value_of(m.plain, m.tag), one, p)); }
                p = nodes[p].next;
            }
    return c;
}
recursive fn arm_body(m: Matching&, arm: i64, payload: i32) {
        let a = nodes[arm]; let v = m.v; let kept = has_yields(arm) && a.name >= 0 && (a.flags & F_REF) == 0;
        if a.name >= 0 {
            // What a name holds stays as it was when the text goes on inside of the arm.
            let begun = if kept { open_label(O_BLOCK) } else { 0 }; if kept { skip_old(begun); }
            if payload < 0 { node_error(arm, "this pattern has no fields"); }
            else if v.kind == V_MEMORY {
                // A name without `&` has the fields as they are now. With it they are gone once
                // the whole value is replaced.
                var p = inside(v, payload); let t = types[payload]; var guarded: i32 = 0;
                if (a.flags & F_REF) == 0 && t.field_count > 0 { if t.flat { p = settle(p); } else if (!t.owner || v.a == frame_op) && !m.fresh && !is_steady(v) { p = copy_of(p, arm); } }
                if (a.flags & F_REF) != 0 || p.a == v.a && p.offset == v.offset && !t.flat { guarded = items(View { 0, 0, v.type_id, 0, v.from, beyond(v), X_ELEMENT }); }
                if (a.flags & F_REF) != 0 { declare_var(a.name, p, true); } else { declare(a.name, p, true, arm); if a.name != W_UNDERSCORE { seal(1); } }
                if a.name != W_UNDERSCORE { vars[vars.len - 1].guarding = guarded; }
            }
            else { declare(a.name, Val { kind: V_LEAVES, type_id: payload, a: 0 }, true, arm); if a.name != W_UNDERSCORE { seal(1); } } if kept { close_label(begun); }
        }
        if !dead {
            let hint = if m.join.type_id >= 0 { m.join.type_id } else { m.want };
            if m.target.kind != V_NONE && !types[m.target.type_id].flat { construct(m.target, a.b, true); } else { var r = expr(a.b, hint);
                // A negative number in another arm: these are signed.
                if m.join.type_id < 0 && m.want < 0 && !r.flex && r.type_id >= TY_U8 && r.type_id <= TY_U32 { var other: i64 = a.next; while other >= 0 { if nodes[other].kind == N_ARM && foreseen(nodes[other].b) == -3 { r = convert(r, TY_I64, arm); break; } other = nodes[other].next; } }
                arrive(m.join, r, m.want, arm); }
        }
}
// How many patterns there are, or 0 if some arms come from `const if` or `const for`.
fn patterns_of(first: i64) -> i64 {
    var count = 0; var arm = first;
    while arm >= 0 { if nodes[arm].kind == N_CONSTIF || nodes[arm].kind == N_CONSTFOR || nodes[arm].a < 0 && nodes[arm].next >= 0 { return 0; } var p: i64 = nodes[arm].a; while p >= 0 { count++; p = nodes[p].next; } arm = nodes[arm].next; }
    return count;
}
// Goes to the one of the open arms from `from` on that takes the number, and to the last one or
// behind all of them if none does. Gives the label behind them, in another one if `around` is -2, or -1 if the numbers are too far apart.
fn open_switch(from: i64, first_pick: i64, tag: i32, last: bool, around: i32&) -> i32 {
    var low = 0x7fffffffffffffff; var high = -0x7fffffffffffffff; var some = 0; if picks.len == first_pick { return -1; }
    for p in picks[first_pick..] { if p.low > p.high || p.low < -0x40000000 || p.high > 0x40000000 { return -1; } low = min(low, p.low); high = max(high, p.high); some += p.high - p.low + 1; }
    if high - low >= 1024 || high - low >= some * 8 { return -1; }
    if around == -2 { around = open_label(O_BLOCK); } let none = open_label(O_BLOCK); var i = open_arms.len - 1; while i >= from { let l = open_label(O_BLOCK); open_arms[i].label = l; i--; }
    let rest = if last { open_arms[open_arms.len - 1].label } else { none }; var x = tag; var tested = false;
    if ops[tag].kind == W64 {
        let r = range(x); x = binary(L_SUB, x, const64(low));
        if r.low < low - 0x40000000 || r.high > low + 0x40000000 { jump_if(rest, binary(L_LTU, x, const64(high - low + 1)), false); labels[rest].condition = -1; tested = labels[rest].jumps > 0; }
        x = unary(I_WRAP, x);
    } else { x = binary(I_SUB, x, const32(low)); }
    let args = op_args.len; for k in high - low + 1 { op_args.push(rest); }
    for p in picks[first_pick..] { for k in p.low..p.high + 1 { if op_args[args + k - low] == rest { op_args[args + k - low] = open_arms[from + p.arm].label; } } }
    switch_to(x, args, high - low + 1, rest, tested); return none;
}
// The same for `if x == 1 { } else if x == 2 || x == 3 { }` and so on, and with `row` for
// `if x == 1 { return; } if x == 2 { return; }`: which variable it is, and how many numbers.
recursive fn compared(node: i64, name: i32&) -> i64 {
    let n = nodes[node]; if n.kind != N_BINARY { return 0; }
    if n.op == T_OROR { let a = compared(n.a, name); let b = if a > 0 { compared(n.b, name) } else { 0 }; return if b > 0 { a + b } else { 0 }; }
    if n.op != T_EQ || nodes[n.a].kind != N_NAME || name >= 0 && nodes[n.a].name != name || nodes[n.b].kind != N_INT && nodes[n.b].kind != N_NAME { return 0; }
    name = nodes[n.a].name; return 1;
}
recursive fn pick_compared(node: i64, t: i32) -> bool {
    let n = nodes[node]; if n.op == T_OROR { return pick_compared(n.a, t) && pick_compared(n.b, t); }
    let v = deref(expr(n.b, t), n.b); if v.kind != V_VALUE || !is_const(v.a) || !is_integer(v.type_id) { return false; } let x = const_value(convert_number(v.a, v.type_id, TY_I64));
    picks.push(Pick { x, x, 0 }); return fits(x, t);
}
fn leaves_at_end(body: i64) -> bool { var s: i64 = nodes[body].b; while s >= 0 && nodes[s].next >= 0 { s = nodes[s].next; } return s >= 0 && (nodes[s].kind == N_RETURN || nodes[s].kind == N_BREAK || nodes[s].kind == N_CONTINUE); }
fn after_if(node: i64, row: bool) -> i64 { return if row { nodes[node].next } else { nodes[node].c }; }
// Opens its arms and gives the label behind them, or -1. `end` is what comes after them.
fn open_ifs(node: i64, row: bool, end: i64&, around: i32&) -> i32 {
    var name: i32 = -1; var at = node; var numbers = 0; var steps = 0;
    while at >= 0 && steps < 256 && nodes[at].kind == N_IF && nodes[at].op == 0 && (!row || nodes[at].next >= 0 && nodes[at].c < 0 && leaves_at_end(nodes[at].b)) { let k = compared(nodes[at].a, name); if k == 0 { break; } numbers += k; steps++; at = after_if(at, row); }
    if numbers < 5 || steps < 3 || dead { return -1; } var x = nodes[node].a; while nodes[x].op == T_OROR { x = nodes[x].a; } if find_var(name) < 0 { return -1; }
    let v = settle(deref(expr(nodes[x].a, -1), node)); if v.kind != V_VALUE || !is_integer(v.type_id) || is_const(v.a) || v.type_id == TY_U64 || v.type_id == TY_VARINT { return -1; }
    let from = open_arms.len; let first_pick = picks.len; end = at; at = node; var fine = true;
    while at != end && fine { let before = picks.len; fine = pick_compared(nodes[at].a, v.type_id); for i in before..picks.len { picks[i].arm = (open_arms.len - from) as i32; } open_arms.push(Arm { at, -1, -1, -1 }); at = after_if(at, row); }
    let none = if fine { open_switch(from, first_pick, v.a, false, around) } else { -1 as i32 }; picks.resize(first_pick); if none < 0 { open_arms.resize(from); } return none;
}
// The arms of the `if`s in a row. Gives the statement behind them, or -1.
recursive fn row_of_ifs(node: i64) -> i64 {
    var end: i64 = -1; let from = open_arms.len; var around: i32 = -1; let none = open_ifs(node, true, end, around); if none < 0 { return -1; } let count = open_arms.len - from;
    for i in count { let a = open_arms[from + i]; close_label(a.label); if !dead { learn(condition(nodes[a.node].a), true); let mark = vars.len; block_expr(nodes[a.node].b, TY_VOID, Val {}); leave_scope(mark); } jump(none); }
    close_label(none); open_arms.resize(from); return end;
}
// Many arms with numbers close to each other: one jump goes to the right one. All
// blocks open before it, the one of the first arm last, so that each arm is behind its end.
struct Arm { node: i64, condition: i32, payload: i32, label: i32 }
var open_arms: Arm[>..] = [];
recursive fn switch_arms(m: Matching&, first: i64) {
    let from = open_arms.len; let first_pick = picks.len; var arm = first;
    while arm >= 0 {
        var payload: i32 = -1; var c: i32 = -1; let before = picks.len; if nodes[arm].a >= 0 { c = arm_condition(m, arm, payload); } else { m.all = true; }
        for i in before..picks.len { picks[i].arm = (open_arms.len - from) as i32; } open_arms.push(Arm { arm, c, payload, -1 }); arm = nodes[arm].next;
    }
    let count = open_arms.len - from; let whole = m.chosen && m.left == 0;
    var around: i32 = -1; let none = open_switch(from, first_pick, m.tag, whole || nodes[open_arms[from + count - 1].node].a < 0, around); let fine = none >= 0;
    picks.resize(first_pick); let mark = vars.len;
    for i in count {
        let a = open_arms[from + i]; var next: i32 = -1;
        if fine { close_label(a.label); if !dead && a.condition >= 0 { learn(a.condition, true); } }
        else { if dead { break; } next = open_label(O_BLOCK); if a.condition >= 0 && !(whole && i == count - 1) { jump_if(next, a.condition, false); } }
        if !dead { arm_body(m, a.node, a.payload); } jump(m.out); leave_scope(mark); if !fine { close_label(next); }
    }
    if fine { close_label(none); } open_arms.resize(from);
}
// Several values, as a call with several results has them.
recursive fn values_of(first: i64, kinds: i64) -> Val {
    let from = open_vals.len; var e = first; var k = kinds;
    while e >= 0 {
        let want: i32 = if k >= 0 { type_of(k) } else { -1 }; let r = expr(e, want); let one = if want >= 0 && types[want].flat { convert(r, want, e) } else { hold(r, nodes[e].next) };
        open_vals.push(settle(one)); e = nodes[e].next; if k >= 0 { k = nodes[k].next; }
    }
    let at = multi.len; let count = open_vals.len - from; for i in from..open_vals.len { multi.push(open_vals[i]); } open_vals.resize(from); return Val { kind: V_MANY, a: at as i32, offset: count };
}
// The same values as the last open ones, where `deliver` wants them.
fn on_top(v: Val) -> Val { let from = open_vals.len; for i in 0..v.offset { open_vals.push(multi[v.a + i]); } return Val { kind: V_MANY, a: from as i32, offset: v.offset }; }
fn is_named(f: i64, name: i32) -> bool { let meant = find_functions(name); if meant >= 0 && fns[f].space >= 0 { return fns[f].name == fns[meant].name; } return fns[f].name == name || fns[f].space >= 0 && fns[f].name == qualify(fns[f].space, name); }
// The function inside this one whose text is open.
fn inner_function(at: i32) -> i64 { var l = loops.len - 1; while l >= 0 && (loops[l].frame != at || !loops[l].function || is_hidden(l)) { l--; } return l; }
// The one with that name.
fn inner_named(name: i32) -> i64 { var l = loops.len - 1; while l >= 0 && !(loops[l].function && loops[l].name == name) { l--; } return l; }
recursive fn return_inner(l: i64, first: i64, node: i64) {
    if first >= 0 { let want = loops[l].want; let v = if nodes[first].next < 0 { leaves_with(expr(first, want), loops[l].vars, node) } else { values_of(first, loops[l].kinds) }; arrive(loops[l].join, v, want, node); }
    run_defers(loops[l].defers); leave_linear(loops[l].vars, loops[l].tokens); jump(loops[l].out);
}
recursive fn return_from(node: i64) {
    let n = nodes[node]; var at = frame;
    if n.name < 0 {
        let l = inner_function(frame); if l >= 0 {
            return_inner(l, n.b, node); return;
        }
        if co.c >= 0 && frame == 0 { return_coroutine(n.b, node); return; }
    } else { let l = inner_named(n.name); if l >= 0 { return_inner(l, n.b, node); return; } }
    if (frame == 0 && starting.len > 0 || defaults_of >= 0 && frame == default_frame || frame == field_frame) && (n.name < 0 || running.len == 0) { node_error(node, "`return` outside a function"); return; }
    if at == deferred && n.name < 0 { node_error(node, "a `defer` can't return"); return; }
    // `return x from f` leaves the nearest f.
    if n.name >= 0 { while at > 0 && (!is_named(frames[at].f, n.name) || !frames[at].expanded) { at = frames[at].parent; } }
    if !frames[at].expanded { let c = fns[frames[at].f].closure; if c >= 0 && (if n.name < 0 { nodes[closures[c].lambda].op == 0 } else { !is_named(frames[at].f, n.name) }) { let k = exit_of(n.name); if k >= 0 { take_exit(k, n.b, node); return; } } }
    // Otherwise the last call of f that isn't over.
    if n.name >= 0 && !is_named(frames[at].f, n.name) { var i = frames.len as i32 - 1; while i > 0 && !is_named(frames[i].f, n.name) { i--; } at = i; }
    if n.name >= 0 && !is_named(frames[at].f, n.name) { return_far(n.name, n.b, node); return; }
    let tail = frames[frame].tail && at == frame; frames[frame].tail = false; leave_function(at, n.b, node, tail);
}
// Whether an array is a parameter, which is the function's own.
fn is_given(v: Val) -> bool {
    for i in 0..vars.len { let o = vars[i].val; if o.kind != V_MEMORY || o.a != v.a || o.offset != v.offset { continue; } var p = fns[frames[max(vars[i].frame, 0)].f].params; while p >= 0 { if nodes[p].name == vars[i].name { return true; } p = nodes[p].next; } }
    return false;
}
// An array or a struct with growable arrays while the next results are made: its fields and
// the lengths as they are now. The elements move to the result after that.
recursive fn as_now(v: Val, after: i64) -> Val {
    if v.kind != V_MEMORY || !types[v.type_id].owner || types[v.type_id].class == C_GROW && is_given(v) || has_links(v.type_id) || quiet(after) { return hold(v, after); }
    let place = memory(v.type_id, frame_op, frame_room(types[v.type_id].size), ALIAS_ANY, v.from); copy_bytes(address_of(place), address_of(v), const64(types[v.type_id].size)); same_starts(place, v); return place;
}
// Where an array starts never changes while its place is there, so what is known of it stays.
// A copy of the bytes alone would leave what was known of something that had the place before.
recursive fn same_starts(place: Val, v: Val) {
    let t = types[place.type_id];
    if t.class == C_GROW { store(place.a, place.offset, TY_POINTER, start_alias(), load(v.a, v.offset, TY_POINTER, start_alias())); }
    else if t.class == C_STRUCT { if t.owner { for i in t.fields..t.fields + t.field_count { if types[fields[i].type_id].owner { same_starts(field_of(place, i), field_of(v, i)); } } } }
    else if t.class == C_ENUM && t.owner { for i in t.fields..t.fields + t.field_count { if variants[i].payload >= 0 && types[variants[i].payload].owner { same_starts(inside(place, variants[i].payload), inside(v, variants[i].payload)); } } }
    else if t.class == C_FIXED && t.owner { for i in 0..t.count { same_starts(item_of(place, i), item_of(v, i)); } }
}
// A result whose type isn't written. What belongs to somebody else and has no
// fixed size is given as a reference to it.
recursive fn free_result(node: i64) -> Val { return as_result(expr(node, -1), node); }
fn as_result(given: Val, node: i64) -> Val {
    if is_code(given) { return wrong(node, "a function cannot be returned"); } if given.kind == V_NONE || given.kind == V_MANY { return given; } let v = settle(given); let t = types[v.type_id];
    if t.class == C_REF && !t.optional && types[t.a].flat && !(nodes[node].kind == N_UNARY && nodes[node].op == T_AND) { return settle(deref(v, node)); }
    return if v.kind == V_MEMORY && !dead && (t.class == C_GROW || t.owner) && is_others(v) { to_place(reference_to(v.type_id, false), v, whence(v)) } else { v };
}
fn is_others(v: Val) -> bool {
    if v.a != frame_op { return true; }
    for i in 0..vars.len { let o = vars[i].val; if o.kind == V_MEMORY && o.a == frame_op && o.offset <= v.offset && o.offset + types[o.type_id].size > v.offset && vars[i].frame != frame { return true; } }
    return false;
}
// The call whose results are those of the function that is made, in `return f(x)`.
var forwarded: i64 = -1; var forwarded_in: i32 = 0;
recursive fn leave_function(at: i32, first: i64, node: i64, tail: bool) {
    let f = frames[at]; let count: i64 = if f.results >= 0 { type_lists[f.results] } else { -1 };
    var value: i64 = first; var v = Val {};
    if first >= 0 && nodes[first].next < 0 && count == 1 {
        let want = type_lists[f.results + 1];
        if f.target.kind != V_NONE { construct(f.target, first, true); }
        else { v = expr(first, want); if v.kind != V_NONE { v = if types[want].flat { convert(v, want, first) } else { v }; } }
    } else if first >= 0 && count < 0 && nodes[first].next < 0 { v = free_result(first); if v.kind == V_MANY { v = on_top(v); }
    } else if first >= 0 && count < 0 {
        while value >= 0 { let r = hold(free_result(value), nodes[value].next); open_vals.push(r); value = nodes[value].next; } let some = count_list(first); v = Val { kind: V_MANY, a: (open_vals.len - some) as i32, offset: some }; }
    else if first >= 0 && count > 1 {
        // Several values, in one row of leaves.
        if nodes[first].next < 0 { if !f.expanded { forwarded = first; forwarded_in = frame; } let r = expr(first, -1); forwarded = -1; if r.kind == V_MANY && r.offset == count { for i in 0..count { let want = type_lists[f.results + 1 + i]; let one = multi[r.a + i]; let c = if types[want].flat { convert(one, want, first) } else { one }; open_vals.push(c); } } else { node_error(node, "too few results"); return; } }
        else { var i = 0; var hidden = params_at; while value >= 0 {
            let want = if i < count { type_lists[f.results + 1 + i] } else { -1 }; if want >= 0 && !f.expanded && in_pool(want) { let place = memory(want, hidden, 0, ALIAS_ELEMENT + plain_class(want), note_param(hidden, want)); construct(place, value, true); open_vals.push(place); hidden++; value = nodes[value].next; i++; continue; }
            if want >= 0 && !types[want].flat { hidden++; } let r = expr(value, want); let c = if want >= 0 && types[want].flat { convert(r, want, value) } else { as_now(r, nodes[value].next) }; open_vals.push(c); value = nodes[value].next; i++; } if i != count { node_error(node, str("this gives ", i, if i == 1 { " result" } else { " results" }, ", and the function has ", count)); return; } }
        v = Val { kind: V_MANY, a: (open_vals.len - count) as i32, offset: count };
    } else if first >= 0 { expr(first, -1); }
    deliver(at, v, node, tail);
}
// What a function gives back, if that is linear.
fn gives_linear(f: i64, k: i64, t: i32) -> bool { var r: i64 = fns[f].results; for i in 0..k { if r >= 0 { r = nodes[r].next; } } return is_linear(t) || is_marked(r); }
fn give_results(f: Frame, v: Val, node: i64) -> Val {
    if dead || v.kind == V_NONE || f.target.kind != V_NONE { return v; } let outer = frame; for i in 0..frames.len { if frames[i].vars == f.vars && frames[i].f == f.f && frames[i].out == f.out { frame = i as i32; } } var r = v;
    if f.results < 0 { if is_token(v) || v.linear > 0 && linears[v.linear].owner >= f.vars { node_error(node, "write the type of the result, with `linear`"); } }
    else if v.kind == V_MANY { for i in 0..type_lists[f.results] { let t = type_lists[f.results + 1 + i]; if gives_linear(f.f, i, t) { let one = handed(open_vals[v.a + i], t, node); open_vals[v.a + i] = one; } } }
    else if type_lists[f.results] == 1 && gives_linear(f.f, 0, type_lists[f.results + 1]) { r = handed(v, type_lists[f.results + 1], node); }
    frame = outer; return r;
}
// The result of a function: where its caller, or the text around it, goes on.
recursive fn deliver(at: i32, start: Val, node: i64, tail: bool) {
    var v = start; let f = frames[at]; let count: i64 = if f.results >= 0 { type_lists[f.results] } else { -1 }; if tail { frames[at].ended = true; }
    if linear_used { v = give_results(f, v, node); }
    // At the end of the text the blocks around it have nothing left to do.
    if f.defers < defers.len { if v.kind != V_MANY { v = settle(v); } run_defers(f.defers); if tail { defers.resize(f.defers); } }
    leave_linear(f.vars, f.tokens); if dead { if v.kind == V_MANY { open_vals.resize(v.a); } return; }
    if !f.expanded { finish(f, v, node); }
    else if v.kind == V_MANY {
        let count = if count < 0 { v.offset } else { count }; let first = f.slots < 0; if first { frames[at].slots = multi.len as i32; for i in 0..count { let t = if f.results < 0 { let r = settle(open_vals[v.a + i]); open_vals[v.a + i] = r; type_with(r) } else { type_lists[f.results + 1 + i] }; multi.push(new_place(t, f.level)); } }
        for i in 0..count { let place = multi[frames[at].slots + i]; let r = open_vals[v.a + i]; if !first && types[place.type_id].owner { open_arrays(place); outlives(f.level); } fill(place, r, node, true); if reaches(r) == 1 { multi[frames[at].slots + i].type_id = leading(place.type_id, 1); } }
        frames[at].value = Val { kind: V_MANY, a: frames[at].slots, offset: count };
        if !tail { jump(frames[at].out); }
    } else if tail && labels[frames[at].out].jumps == 0 { frames[at].value = v; if v.kind == V_MEMORY { outlives(f.level); } }
    else {
        if v.kind != V_NONE && !is_code(v) {
            if frames[at].value.kind == V_NONE { frames[at].value = new_place(if count == 1 { type_lists[f.results + 1] } else { type_with(v) }, f.level); }
            else if types[v.type_id].owner { open_arrays(frames[at].value); outlives(f.level); }
            let place = frames[at].value; fill(place, v, node, true); if reaches(v) == 1 { frames[at].value.type_id = leading(place.type_id, 1); }
        }
        if !tail { jump(frames[at].out); }
    }
    if v.kind == V_MANY { open_vals.resize(v.a); }
}
fn new_place(t: i32, owner: i32) -> Val {
    if !types[t].flat { let place = room_for(t); outlives(owner); return place; }
    let first = slots.len as i32; for i in 0..leaf_count(t) { new_slot(leaf_type(t, i)); }
    return as_type(Val { kind: V_SLOTS, a: first }, t);
}
// The end of the function that is made: results that fit go back as values,
// others were written where the caller wants them.
var returned: bool = false;
fn finish(f: Frame, v: Val, node: i64) {
    given_from.clear(); returned = true;
    let from = op_args.len; let count: i64 = if f.results >= 0 { type_lists[f.results] } else { 0 };
    if count == 1 { let t = type_lists[f.results + 1]; if types[t].flat { if v.kind == V_NONE { node_error(node, "a result is missing"); return; } note_given(v, t, 0); for i in 0..leaf_count(t) { let l = leaf(v, i); op_args.push(l); let from = leaf_from(v, i); given_from.push(from); } } }
    else if v.kind == V_MANY {
        var hidden = params_at;
        for i in 0..count {
            let t = type_lists[f.results + 1 + i]; let r = open_vals[v.a + i];
            if types[t].flat { note_given(r, t, i as i32); for k in 0..leaf_count(t) { let l = leaf(r, k); op_args.push(l); let from = leaf_from(r, k); given_from.push(from); } }
            else { if r.kind != V_MEMORY || r.a != hidden { fill(memory(t, hidden, 0, ALIAS_ELEMENT + plain_class(t), note_param(hidden, t)), r, node, true); } hidden++; }
        }
    }
    note_list(X_RETURN, 0); put_effect(O_RETURN, 0, from as i32, (op_args.len - from) as i32); dead = true;
}
