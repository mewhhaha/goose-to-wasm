// Calls: choosing the function, making a copy of its body in place, or calling
// it. Also what is built into the language.
import expr;

var here_line: i64 = 0;
var R_SAME: i32 = 0;           // functions of prelude.goose
var R_INTEGER: i32 = 0;
var R_UNSIGNED: i32 = 0;
var R_QUOTED: i32 = 0;
var R_IMAGE: i32 = 0;

// ---- choosing ------------------------------------------------------------------------

fn enter(f: i64, expanded: bool) {
    frames.push(Frame { f: f as i32, here: here, parent: frame, expanded: expanded, out: -1, defers: defers.len });
    frame = (frames.len - 1) as i32; here = fns[f].space;
}
// Finds the types that a written type with names in it stands for.
recursive fn unify(node: i64, t: i32, f: i64, from: i64) -> bool {
    let n = nodes[node];
    if n.kind == N_TNAME && n.a < 0 && n.b < 0 {
        var g: i64 = fns[f].generics; var i = 0;
        while g >= 0 { if nodes[g].name == n.name { if work[from + i] < 0 { work[from + i] = t; } return true; } g = nodes[g].next; i++; }
        return true;
    }
    if n.kind == N_TREF { return unify(n.a, if types[t].class == C_REF { types[t].a } else { t }, f, from); }
    let s = if types[t].class == C_REF { types[t].a } else { t };
    if n.kind == N_TARRAY {
        if !is_array(s) { return s == TY_EMPTY; }
        return unify(n.a, types[s].a, f, from);
    }
    if n.kind == N_TNAME && n.b >= 0 && types[s].class == C_STRUCT && types[s].arguments >= 0 {
        var a: i64 = n.b; var i = 1; while a >= 0 { if !unify(a, type_lists[types[s].arguments + i], f, from) { return false; } a = nodes[a].next; i++; }
    }
    return true;
}
// The function with the types that these arguments give it, or -1.
recursive fn instance_for(f: i64, first: i64, written: i64) -> i32 {
    var bound: i32 = -1;
    if fns[f].generics >= 0 {
        let from = work.len; var g: i64 = fns[f].generics; var a = written;
        while g >= 0 {
            let which = work.len - from; let t = if which == fns[f].block_param { -2 } else if a >= 0 { type_of(a) } else { -1 };
            work.push(t); if a >= 0 { a = nodes[a].next; } g = nodes[g].next;
        }
        // Numbers without a type come last: they take one, or stay without.
        var loose: i32 = 0; let one: i32 = 1;
        for flex in [false, true] {
            var p: i64 = fns[f].params; var i = first; if flex && loose == 0 { break; }
            while p >= 0 && i < open_vals.len {
                if nodes[p].a >= 0 && open_vals[i].type_id != TY_NULL && open_vals[i].kind != V_LAMBDA {
                    if !flex && open_vals[i].flex && i - first < 31 && nodes[nodes[p].a].kind == N_TNAME { loose |= one << (i - first) as i32; }
                    else if !flex || open_vals[i].flex {
                        if flex && nodes[nodes[p].a].kind == N_TNAME { var g: i64 = fns[f].generics; var k = from; while g >= 0 { if nodes[g].name == nodes[nodes[p].a].name && work[k] != -1 { loose &= ~(one << (i - first) as i32); } g = nodes[g].next; k++; } }
                        unify(nodes[p].a, open_vals[i].type_id, f, from);
                    }
                }
                p = nodes[p].next; i++;
            }
        }
        for k in from..work.len { if work[k] == -1 { work.resize(from); return -1; } }
        if loose != 0 { work.push(loose); }
        bound = find_list(work[from..]); work.resize(from);
    }
    var x = fns[f].signature;
    while x >= 0 { if instances[x].bound == bound { return x; } x = instances[x].next; }
    // Its parameter and result types, read with those names.
    let mark = vars.len; let outer = here; let outer_frame = frame; frame = -2000000 - instances.len as i32; here = fns[f].space;
    declare_bound(f, bound);
    let from = work.len; var p: i64 = fns[f].params;
    while p >= 0 { let t = if nodes[p].a < 0 || nodes[nodes[p].a].kind == N_TFN { -1 } else { type_of(nodes[p].a) }; work.push(t); p = nodes[p].next; }
    let params = find_list(work[from..]); work.resize(from);
    var results: i32 = -1; p = fns[f].results;
    if p >= 0 { while p >= 0 { let t = type_of(p); work.push(t); p = nodes[p].next; } results = find_list(work[from..]); work.resize(from); }
    leave_scope(mark); here = outer; frame = outer_frame;
    instances.push(Instance { f: f as i32, bound: bound, params: params, results: results, next: fns[f].signature });
    fns[f].signature = instances.len as i32 - 1; return fns[f].signature;
}
fn declare_bound(f: i64, bound: i32) {
    if bound < 0 { return; }
    var g: i64 = fns[f].generics; var i = 1;
    while g >= 0 { if type_lists[bound + i] >= 0 { declare_var(nodes[g].name, Val { kind: V_TYPE, type_id: type_lists[bound + i] }, false); } g = nodes[g].next; i++; }
}
var block_wanted: i64 = -1;        // whether the call has a block: 0, 1, or -1 if that is not known
// The best of the functions with the name for the values from `first` on.
fn choose_function(list: i32, first: i64, written: i64) -> i32 {
    let count = open_vals.len - first; var best: i32 = -1; var least = 1000000; var f = list;
    while f >= 0 {
        if count <= fns[f].param_count && count >= fns[f].required && (block_wanted < 0 || (fns[f].block_param >= 0) == (block_wanted == 1)) {
            let x = instance_for(f, first, written);
            if x >= 0 {
                var cost = if fns[f].generics >= 0 { 50 } else { 0 };
                for i in 0..count {
                    let t = type_lists[instances[x].params + 1 + i];
                    if t < 0 { cost += 1; continue; }
                    let one = fitness(open_vals[first + i], t); if one < 0 { cost = 1000000; break; } cost += if one <= 1 { one } else if one == 2 { 10 } else { one * 100 };
                }
                if cost < least { least = cost; best = x; }
            }
        }
        f = fns[f].next;
    }
    return best;
}
fn choose_with(list: i32, first: i64, written: i64, block_given: i64) -> i32 { block_wanted = block_given; let x = choose_function(list, first, written); block_wanted = -1; return x; }
fn count_list(first: i64) -> i64 { var n = 0; var a = first; while a >= 0 { n++; a = nodes[a].next; } return n; }
fn param_node(f: i64, i: i64) -> i64 { var p: i64 = fns[f].params; var k = i; while k > 0 && p >= 0 { p = nodes[p].next; k--; } return p; }
// Whether an argument here has to stay a place.
fn refers(list: i32, i: i64) -> bool {
    var f = list;
    while f >= 0 { let p = param_node(f, i); if p >= 0 && nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TREF { return true; } f = fns[f].next; }
    return false;
}

// ---- calls ---------------------------------------------------------------------------------

// Whether nothing changes while the list of expressions from here on runs.
recursive fn quiet(first: i64) -> bool {
    var e = first;
    while e >= 0 {
        let n = nodes[e];
        if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_MEMBER { if !quiet_one(n.a) { return false; } }
        else if n.kind == N_BINARY || n.kind == N_INDEX { if !quiet_one(n.a) || !quiet_one(n.b) { return false; } }
        else if n.kind > N_NAME { return false; }
        e = n.next;
    }
    return true;
}
recursive fn quiet_one(e: i64) -> bool {
    let n = nodes[e];
    if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_MEMBER { return quiet_one(n.a); }
    if n.kind == N_BINARY || n.kind == N_INDEX { return quiet_one(n.a) && quiet_one(n.b); }
    return n.kind <= N_NAME;
}
// The value as it is now, if what follows it in a list can change its place.
fn hold(v: Val, after: i64) -> Val {
    if v.kind != V_SLOTS && v.kind != V_MEMORY || quiet(after) { return v; }
    if types[v.type_id].flat { return settle(v); }
    let place = room_for(v.type_id); fill(place, v, after, true); return place;
}
recursive fn call(node: i64, want: i32, into: Val) -> Val {
    let n = nodes[node]; let callee: i64 = n.a; let name = nodes[callee].name;
    if nodes[callee].kind != N_NAME && nodes[callee].kind != N_MEMBER { return wrong(node, "this cannot be called"); }
    let outer_line = here_line; here_line = line_of(node);
    let first = open_vals.len; let method = nodes[callee].kind == N_MEMBER; let written: i64 = if method { nodes[callee].b } else { nodes[callee].a };
    // A block or function that was passed under this name.
    let v = if method { -1 } else { find_var(name) };
    var list: i32 = if v >= 0 { -1 } else { find_functions(name) }; var name_of = name;
    if v >= 0 && vars[v].val.kind == V_FUNCTION { list = names[vars[v].val.a].fns; }
    if method { var receiver = expr(nodes[callee].a, -1); if receiver.kind == V_SLOTS && types[receiver.type_id].class == C_REF { receiver = settle(receiver); } open_vals.push(receiver); }
    let built = name >= W_PRINT && name <= W_LAST_BUILTIN && v < 0 && (list < 0 || method && is_array(referred(open_vals[first].type_id)) && name >= W_PUSH);
    if built && (name == W_PUSH || name == W_ASSERT) {
        if !method { let x = expr(n.b, -1); open_vals.push(x); }
        let r = if name == W_PUSH { push(open_vals[first], if method { n.b } else { nodes[n.b].next }, node) } else { assertion(n.b, open_vals[first], node) };
        open_vals.resize(first); here_line = outer_line; return r;
    }
    if list >= 0 && !built { if written >= 0 { expect_block(list, written); } if n.c >= 0 { expect_block(list, -1); } }
    // With one candidate, the arguments know their types.
    let only: i64 = if list >= 0 && fns[list].next < 0 && !built { list } else { -1 };
    let known_types: i32 = if only >= 0 && fns[only].generics < 0 { instance_for(only, first, -1) } else { -1 };
    var a: i64 = n.b;
    while a >= 0 {
        let i = open_vals.len - first;
        let t: i32 = if known_types >= 0 && i < fns[only].param_count { type_lists[instances[known_types].params + 1 + i] } else { -1 };
        let hint: i32 = if t >= 0 { referred(t) } else if built && name == W_RESIZE && i == 2 { types[referred(open_vals[first].type_id)].a }
            else if nodes[a].kind == N_ARRAY && i > 0 && built && name == W_APPEND { let array = referred(open_vals[first].type_id); if is_array(array) { slice_of(types[array].a) } else { -1 } }
            else if (nodes[a].kind == N_ARRAY || nodes[a].kind == N_RECORD) && list >= 0 { array_hint(list, first, i) } else { -1 };
        var x = first_of(expr(a, hint));
        if t >= 0 && types[t].class == C_REF && types[types[t].a].flat && types[x.type_id].class != C_REF && nodes[a].kind >= N_IF && nodes[a].kind <= N_MATCH { node_error(a, "a reference to what a block gives is not supported"); }
        if t >= 0 { x = argument(x, t, only, i, a); }
        else if !built && !refers(list, i) && x.kind != V_LAMBDA { x = settle(x); }
        a = nodes[a].next; if t < 0 && (built && name != W_MOVE_FROM || !refers(list, i)) { x = hold(x, a); }
        open_vals.push(x);
    }
    var passed = Val {}; if n.c >= 0 { passed = Val { kind: V_LAMBDA, a: n.c, offset: frame }; }
    // Without a parameter that calls it, a block is the last argument.
    if n.c >= 0 && list >= 0 && !takes_block(list) || n.c >= 0 && v >= 0 { open_vals.push(passed); }
    if n.c < 0 && list >= 0 && open_vals.len > first && takes_block(list) { let last = open_vals[open_vals.len - 1]; if last.kind == V_LAMBDA || last.kind == V_FUNCTION { passed = last; open_vals.pop(); } }
    var result = Val {};
    if v >= 0 && vars[v].val.kind == V_LAMBDA { result = run_block(vars[v].val, first, want, node); }
    else if built { result = builtin(name, first, node, written, want, into); }
    else if list < 0 { node_error(node, "unknown function", name); result = number(0); }
    else {
        let x = if known_types >= 0 { known_types } else { choose_with(list, first, written, if passed.kind != V_NONE || written >= 0 && takes_block(list) && count_list(written) > 1 { 1 } else { 0 }) };
        if x < 0 && name >= W_PUSH && name <= W_LAST_BUILTIN && open_vals.len > first && is_array(referred(open_vals[first].type_id)) { result = builtin(name, first, node, written, want, into); }
        else if x < 0 { no_match(node, name, first); result = number(0); }
        else {
            if known_types >= 0 && (open_vals.len - first > fns[only].param_count || open_vals.len - first < fns[only].required) { node_error(node, "a different number of arguments for", name); open_vals.resize(first); here_line = outer_line; return number(0); }
            if method && known_types >= 0 { let r = open_vals[first]; let t = type_lists[instances[x].params + 1]; if t >= 0 { open_vals[first] = argument(r, t, only, 0, node); } }
            if written >= 0 && fns[instances[x].f].block_param >= 0 && passed.kind == V_NONE { passed = passed_function(written, fns[instances[x].f].block_param); }
            given_block = passed;
            result = call_instance(x, first, node, want, into);
        }
    }
    open_vals.resize(first); here_line = outer_line; return result;
}
// The type that one of the functions wants for a list written as an argument.
fn array_hint(list: i32, first: i64, i: i64) -> i32 {
    var f = list;
    while f >= 0 {
        if i < fns[f].param_count {
            let t = if fns[f].generics < 0 { type_lists[instances[instance_for(f, first, -1)].params + 1 + i] } else { bound_type(f, first, i) };
            if t >= 0 && (is_array(referred(t)) || types[referred(t)].class == C_STRUCT) { return referred(t); }
        }
        f = fns[f].next;
    }
    return -1;
}
// The type that the arguments so far give to parameter i, or -1.
fn bound_type(f: i64, first: i64, i: i64) -> i32 {
    let from = work.len; var g: i64 = fns[f].generics; while g >= 0 { work.push(-1); g = nodes[g].next; }
    var p: i64 = fns[f].params; for k in first..open_vals.len { if nodes[p].a >= 0 && open_vals[k].kind != V_LAMBDA && open_vals[k].type_id != TY_NULL && !open_vals[k].flex { unify(nodes[p].a, open_vals[k].type_id, f, from); } p = nodes[p].next; }
    var t = nodes[p].a; var array = false; if t >= 0 && nodes[t].kind == N_TREF { t = nodes[t].a; } if t >= 0 && nodes[t].kind == N_TARRAY { t = nodes[t].a; array = true; }
    var found: i32 = -1; if t >= 0 && nodes[t].kind == N_TNAME { var k = from; g = fns[f].generics; while g >= 0 { if nodes[g].name == nodes[t].name { found = work[k]; } g = nodes[g].next; k++; } }
    work.resize(from); return if array && found >= 0 { slice_of(found) } else { found };
}
var given_block: Val = Val {};      // of the call that is being made
// A type parameter that no parameter mentions stands for a block once a call
// gives one, also where the function only hands it on.
fn expect_block(list: i32, written: i64) {
    var f = list;
    while f >= 0 {
        if fns[f].block_param < 0 && fns[f].loose_param >= 0 {
            if written < 0 { fns[f].block_param = fns[f].loose_param; }
            else { var a = written; for i in 0..fns[f].loose_param { if a >= 0 { a = nodes[a].next; } } if a >= 0 && nodes[a].kind == N_TNAME { let v = find_var(nodes[a].name); if v >= 0 && (vars[v].val.kind == V_LAMBDA || vars[v].val.kind == V_FUNCTION) || v < 0 && find_global(nodes[a].name) < 0 && find_functions(nodes[a].name) >= 0 { fns[f].block_param = fns[f].loose_param; } } }
        }
        f = fns[f].next;
    }
}
fn takes_block(list: i32) -> bool { var f = list; while f >= 0 { if fns[f].block_param >= 0 { return true; } f = fns[f].next; } return false; }
fn passed_function(written: i64, position: i64) -> Val {
    var a = written; for i in 0..position { if a >= 0 { a = nodes[a].next; } }
    if a < 0 { return Val {}; } let v = find_var(nodes[a].name); if v >= 0 { return vars[v].val; }
    return Val { kind: V_FUNCTION, a: nodes[a].name };
}
fn no_match(node: i64, name: i32, first: i64) {
    var s: u8[>..] = []; s.append("no function takes "); s.append(name_text(name)); s.push('(');
    for i in first..open_vals.len { if i > first { s.append(", "); } type_text(open_vals[i].type_id, s); } s.push(')'); node_error(node, s);
}
recursive fn call_named(name: i32, first: i64, node: i64) -> Val {
    let x = choose_function(names[name].fns, first, -1); if x < 0 { no_match(node, name, first); return number(0); }
    return call_instance(x, first, node, -1, Val {});
}
// An argument as its parameter takes it. In a copy of the body, a reference
// parameter just is the place, without an address.
fn argument(v: Val, t: i32, f: i64, i: i64, node: i64) -> Val {
    if types[t].class == C_REF && !types[t].optional && i < 31 && (memory_params(f) >> i & 1) == 0 && expands(f) {
        let d = deref(v, node); if d.type_id != types[t].a { return deref(convert(v, t, node), node); }
        return d;
    }
    if !types[t].flat && (v.kind == V_MEMORY && v.type_id == t) { return v; }
    return convert(v, t, node);
}
recursive fn call_instance(x: i32, first: i64, node: i64, want: i32, into: Val) -> Val {
    let f: i64 = instances[x].f; let count = open_vals.len - first; let params = instances[x].params;
    // Arguments that were not converted yet, and defaults.
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i];
        if i >= count {
            let p = param_node(f, i); let outer = here; let outer_frame = frame; here = fns[f].space; frame = -1000000;
            let d = convert(expr(nodes[p].b, t), t, node); open_vals.push(d); here = outer; frame = outer_frame;
        } else if t >= 0 && !(open_vals[first + i].type_id == t || types[t].class == C_REF && open_vals[first + i].type_id == types[t].a && expands(f) && (memory_params(f) >> i & 1) == 0) {
            let d = argument(open_vals[first + i], t, f, i, node); open_vals[first + i] = d;
        }
    }
    let special = intrinsic(f, first, node); if special.kind != V_NONE { return special; }
    if expands(f) { return expand(x, first, node, into); }
    if (fns[f].flags & FN_EXTERN) == 0 { request(x); }
    // The arguments, leaf by leaf; what is held in memory by its address.
    let from = work.len; let results = instances[x].results; let result_count: i64 = if results >= 0 { type_lists[results] } else { 0 }; var made = 0;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; let v = open_vals[first + i];
        if by_leaves(t) { for k in 0..leaf_count(t) { let l = leaf(v, k); work.push(l); } }
        else if v.kind == V_MEMORY { work.push(address_of(v)); }
        else { let place = room_for(t); fill(place, v, node, true); work.push(address_of(place)); }
    }
    // Then where to put results that go to memory.
    let out = multi.len;
    for i in 0..result_count {
        let t = type_lists[results + 1 + i];
        if types[t].flat { made += leaf_count(t); if result_count > 1 { multi.push(Val {}); } }
        else {
            let reuse = result_count == 1 && into.kind == V_MEMORY && into.type_id == t; let place = if reuse { into } else { room_for(t) };
            work.push(address_of(place)); multi.push(place);
        }
    }
    let arguments = op_args.len; op_args.append(work[from..]); let total = work.len - from; work.resize(from);
    let code: i64 = if (fns[f].flags & FN_EXTERN) != 0 { -1 - import_of(f, x) } else { x };
    let kind = if made == 1 { machine(result_type(results)) } else { 0 };
    let id = put_effect(O_CALL, kind, arguments as i32, total as i32, made as i32, code);
    forget_memory();
    if result_count == 0 { return Val { type_id: TY_VOID }; }
    var at = 0;
    if result_count == 1 {
        let t = type_lists[results + 1]; if !types[t].flat { return multi[out]; }
        return results_from(id, t, at, made);
    }
    for i in 0..result_count { let t = type_lists[results + 1 + i]; if types[t].flat { multi[out + i] = results_from(id, t, at, made); at += leaf_count(t); } }
    return Val { kind: V_MANY, a: out as i32, offset: result_count };
}
// The type of the only leaf among the results.
fn result_type(results: i32) -> i32 { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; if types[t].flat && leaf_count(t) > 0 { return leaf_type(t, 0); } } return TY_VOID; }
fn results_from(id: i32, t: i32, at: i64, made: i64) -> Val {
    let start = parts.len;
    for k in 0..leaf_count(t) { let l = if made == 1 || dead { id } else { put(O_RESULT, machine(leaf_type(t, k)), id, -1, -1, at + k) }; parts.push(l); }
    if leaf_count(t) == 1 && types[t].class != C_STRUCT { return value_of(t, parts[start]); }
    return Val { kind: V_LEAVES, type_id: t, a: start as i32 };
}
fn by_leaves(t: i32) -> bool { return types[t].flat && (types[t].class != C_STRUCT || types[t].leaf_count <= 4); }

var queue: i32[>..] = [];
fn request(x: i32) { if instances[x].symbol < 0 { instances[x].symbol = queue.len as i32; queue.push(x); } }
struct HostImport { name: i32, instance: i32 }
var host_imports: HostImport[>..] = [];
fn import_of(f: i64, x: i32) -> i64 {
    for h, i in host_imports { if h.name == fns[f].symbol { return i; } }
    host_imports.push(HostImport { fns[f].symbol, x }); return host_imports.len - 1;
}

// The body of the function, here.
recursive fn expand(x: i32, first: i64, node: i64, into: Val) -> Val {
    let f: i64 = instances[x].f; let mark = vars.len; let log = stamp_log.len; let outer = here; let outer_frame = frame; let was = filling;
    let count = fns[f].param_count; filling = false; let block_given = given_block;
    enter(f, true); frames[frame].results = instances[x].results; let me = frame;
    frames[me].names = note_names(f); declare_bound(f, instances[x].bound);
    if fns[f].block_param >= 0 { var g: i64 = fns[f].generics; for i in 0..fns[f].block_param { g = nodes[g].next; } declare_var(nodes[g].name, block_given, false); }
    var p: i64 = fns[f].params;
    for i in 0..count {
        let v = open_vals[first + i]; let mutable = (nodes[p].flags & F_VAR) != 0;
        let t = type_lists[instances[x].params + 1 + i];
        if t < 0 && v.kind != V_LAMBDA && v.kind != V_FUNCTION { var d = settle(deref(v, node)); d.flex = false; declare(nodes[p].name, d, mutable, node); }
        else if types[v.type_id].flat && (v.kind == V_VALUE || v.kind == V_LEAVES) { declare(nodes[p].name, v, mutable, node); }
        else { declare_var(nodes[p].name, v, mutable); }
        p = nodes[p].next;
    }
    let v = run_body(f, into, node);
    leave_scope(mark); forget_names(log); frames.pop(); here = outer; frame = outer_frame; filling = was;
    return v;
}
recursive fn run_body(f: i64, into: Val, node: i64) -> Val {
    let me = frame; let results = frames[me].results;
    let single_result: i32 = if results >= 0 && type_lists[results] == 1 { type_lists[results + 1] } else { -1 };
    if single_result >= 0 && !types[single_result].flat {
        let place = if into.kind == V_MEMORY && into.type_id == single_result { into } else { room_for(single_result) };
        frames[me].target = place;
    }
    frames[me].out = open_label(O_BLOCK); frames[me].tail = true;
    let target = frames[me].target; let has_tail = (nodes[fns[f].body].flags & F_TAIL) != 0 && (single_result >= 0 || results < 0);
    let v = block_expr(fns[f].body, if has_tail { single_result } else { TY_VOID }, if has_tail { target } else { Val {} });
    if has_tail && !dead && target.kind == V_NONE && v.kind != V_NONE { deliver(me, if single_result >= 0 { convert(v, single_result, node) } else { settle(v) }, node, true); }
    close_label(frames[me].out);
    if target.kind != V_NONE { return target; }
    if frames[me].value.kind == V_NONE { return Val { type_id: TY_VOID }; }
    if frames[me].value.kind == V_MANY {
        let from = frames[me].value.a; for i in from..from + frames[me].value.offset { let s = settle(multi[i]); multi[i] = s; } return frames[me].value;
    }
    return settle(frames[me].value);
}
recursive fn run_block(v: Val, first: i64, want: i32, node: i64) -> Val {
    let outer = frame; let outer_here = here; let mark = vars.len; let lambda: i64 = v.a;
    frame = v.offset as i32; here = fns[frames[frame].f].space;
    if (nodes[lambda].flags & F_VAR) != 0 {
        var p: i64 = nodes[lambda].b; var i = first;
        while p >= 0 && i < open_vals.len { block_param(nodes[p].name, open_vals[i], p, node); p = nodes[p].next; i++; }
        while p >= 0 { if nodes[p].b < 0 { node_error(node, "too few arguments"); break; } let d = expr(nodes[p].b, -1); block_param(nodes[p].name, d, p, node); p = nodes[p].next; }
    } else if open_vals.len > first { block_param(W_IT as i32, open_vals[first], -1, node); }
    var r = Val {};
    if nodes[lambda].op == 1 {
        let result: i32 = if nodes[lambda].c >= 0 { type_of(nodes[lambda].c) } else { TY_VOID };
        loops.push(Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join {}, want: result, defers: defers.len, early: true, function: true }); let at = loops.len - 1;
        let v = block_expr(nodes[lambda].a, result, Val {}); arrive(loops[at].join, v, result, node); close_label(loops[at].out); r = joined(loops[at].join); loops.pop();
    } else { r = block_expr(nodes[lambda].a, want, Val {}); }
    leave_scope(mark); frame = outer; here = outer_here; return r;
}
fn block_param(name: i32, start: Val, p: i64, node: i64) {
    var v = start; if p >= 0 && nodes[p].a >= 0 { v = convert(v, type_of(nodes[p].a), node); }
    v.flex = false; if v.kind == V_VALUE || v.kind == V_LEAVES { declare(name, v, p >= 0 && (nodes[p].flags & F_VAR) != 0, node); } else { declare_var(name, v, false); }
}

// ---- built in ---------------------------------------------------------------------------------

fn push_value(array: Val, v: Val, node: i64) {
    let w = view_of(array, node); check(binary(L_LTU, w.len, const64(capacity_of(array))), line_of(node), WHY_FULL);
    fill(element(w, w.len), v, node, true); set_length(array, add64(w.len, 1));
}
recursive fn push(start: Val, value: i64, node: i64) -> Val {
    var array = deref(start, node);
    if array.type_id == TY_EMPTY && array.kind == V_MEMORY && value >= 0 {
        // `var xs = [];` takes the type of what is pushed first.
        let first = settle(expr(value, -1)); let found = grow_of(referred(first.type_id));
        for i in 0..vars.len { if vars[i].val.kind == V_MEMORY && vars[i].val.a == array.a && vars[i].val.offset == array.offset && vars[i].val.type_id == TY_EMPTY { vars[i].val.type_id = found; } }
        array.type_id = found; push_value(array, first, node); return element(view_of(array, node), const64(0));
    }
    let t = types[array.type_id];
    if t.class != C_GROW && t.class != C_LIMITED { return wrong(node, "only arrays that grow can be pushed to"); }
    if value < 0 { return wrong(node, "push needs a value"); }
    let flat = types[t.a].flat;
    let v = if flat { convert(expr(value, t.a), t.a, node) } else { Val {} };
    let w = view_of(array, node);
    check(binary(L_LTU, w.len, const64(capacity_of(array))), line_of(node), WHY_FULL);
    let e = element(w, w.len);
    if flat { fill(e, v, node, true); } else { construct(e, value, true); }
    set_length(array, add64(if flat { w.len } else { view_of(array, node).len }, 1));
    return e;
}
recursive fn assertion(condition_node: i64, v: Val, node: i64) -> Val {
    let c = if types[v.type_id].class == C_REF { lnot(unary(L_EQZ, leaf(v, 0))) } else { leaf(deref(v, node), 0) };
    let more: i64 = nodes[condition_node].next;
    if more < 0 { check(c, line_of(node), WHY_ASSERT); return Val { type_id: TY_VOID }; }
    let past = open_label(O_BLOCK); jump_if(past, c, true);
    if !dead { let m = view_of(deref(expr(more, -1), node), node); stop_with(m, node); }
    close_label(past); return Val { type_id: TY_VOID };
}
// Stops with the text that the call gives as its argument i, if it does.
fn require(c: i32, i: i64, why: i64, node: i64) {
    if i >= open_vals.len { check(c, line_of(node), why); return; } if is_const(c) && const_value(c) != 0 { return; }
    let past = open_label(O_BLOCK); jump_if(past, c, true); if !dead { stop_with(view_of(deref(open_vals[i], node), node), node); } close_label(past);
}
fn stop_with(m: View, node: i64) {
    let from = op_args.len; op_args.push(m.base); op_args.push(unary(I_WRAP, m.len)); op_args.push(const32(line_of(node)));
    put_effect(O_CALL, 0, from as i32, 3, 0, H_ABORT); put_effect(O_UNREACHABLE); dead = true;
}
// The functions every host has, before the others that a program imports.
let H_BASE: i64 = -1000000;
let H_WRITE: i64 = H_BASE;
let H_ABORT: i64 = H_BASE + 7;
fn host(which: i64, a: i32, b: i32) -> i32 {
    let from = op_args.len; op_args.push(a); if b >= 0 { op_args.push(b); }
    return put_effect(O_CALL, 0, from as i32, if b >= 0 { 2 } else { 1 }, 0, H_BASE + which);
}
fn grow_check(array: Val, w: View, more: i32, node: i64) {
    check(lnot(binary(L_LTU, const64(capacity_of(array)), binary(L_ADD, w.len, more))), line_of(node), WHY_FULL);
}
recursive fn append(array: Val, start: Val, node: i64) {
    let v = deref(start, node); let w = view_of(array, node); let s = view_of(v, node); let t = types[array.type_id];
    if s.element != t.a && v.type_id != TY_EMPTY { mismatch(node, v.type_id, array.type_id); return; }
    grow_check(array, w, s.len, node);
    // A short text of known length is written as numbers.
    let to = element(w, w.len);
    if t.a == TY_U8 && is_const(s.len) && is_const(s.base) && const_value(s.len) <= 16 && const_value(s.base) < STATIC_START + image.len {
        var at = 0; let n = const_value(s.len); let address = address_of(to); let source = const_value(s.base);
        while at < n {
            let size = if n - at >= 8 { 8 } else if n - at >= 4 { 4 } else if n - at >= 2 { 2 } else { 1 }; var bits = 0;
            for i in 0..size { bits |= (image[source - STATIC_START + at + i] as i64) << i * 8; }
            store(address, at, if size == 8 { TY_I64 } else if size == 4 { TY_I32 } else if size == 2 { TY_U16 } else { TY_U8 }, ALIAS_ELEMENT + TY_U8, if size == 8 { const64(bits) } else { const32(bits) });
            at += size;
        }
    } else { copy_bytes(address_of(to), s.base, bytes_of_count(s.len, t.a)); }
    set_length(array, binary(L_ADD, w.len, s.len));
}
recursive fn builtin(name: i32, first: i64, node: i64, written: i64, want: i32, into: Val) -> Val {
    let count = open_vals.len - first; let nothing = Val { type_id: TY_VOID };
    if name == W_PRINT || name == W_FORMAT || name == W_STR {
        var out = Val {}; var i = first;
        if name == W_FORMAT { out = deref(open_vals[first], node); i++; }
        if name == W_STR { let t = grow_of(TY_U8); out = if into.kind == V_MEMORY && into.type_id == t { into } else { room_for(t) }; }
        while i < open_vals.len { write_value(out, open_vals[i], true, node); i++; }
        if name == W_PRINT { put_effect(O_CALL, 0, 0, 0, 0, H_BASE + 6); return nothing; }
        return if name == W_STR { out } else { nothing };
    }
    if name == W_ABORT { stop_with(view_of(deref(open_vals[first], node), node), node); return nothing; }
    if name == W_EXIT { let d = deref(open_vals[first], node); host(8, convert_number(leaf(d, 0), d.type_id, TY_I32), -1); put_effect(O_UNREACHABLE); dead = true; return nothing; }
    if name == W_SRC_LINE { return number(line_of(node)); }
    if name == W_HARDWARE_THREADS { return number(1); }
    if name == W_TRIM_MEMORY { return nothing; }
    if name == W_DEFAULT && written >= 0 { return default_value(type_of(written), node); }
    if name == W_FROM_BYTES && written >= 0 {
        // A new array with these bytes.
        let t = type_of(written); open_vals[first] = convert(open_vals[first], slice_of(TY_U8), node); let s = view_of(open_vals[first], node); let out = room_for(t);
        let start = leaf(call_named(R_IMAGE, first, node), 0); let size = const64(types[types[t].a].size); let count = binary(L_SUB, s.len, start);
        let ok = binary(I_AND, lnot(binary(L_LTS, start, const64(0))), unary(L_EQZ, arithmetic(T_MOD, TY_I64, count, size, node)));
        let used = choose(ok, count, const64(0)); copy_bytes(view_of(out, node).base, binary(L_ADD, s.base, start), used); set_length(out, binary(L_DIVS, used, size));
        multi.push(out); multi.push(value_of(TY_BOOL, ok)); return Val { kind: V_MANY, a: multi.len as i32 - 2, offset: 2 };
    }
    if count < 1 { return wrong(node, "this needs an argument"); }
    let array = deref(open_vals[first], node); let t = types[array.type_id];
    if name == W_TAKE || name == W_REPLACE {
        // What a place holds, and something else for it.
        let place = open_vals[first]; var old = settle(place); if old.kind == V_MEMORY { let copy = room_for(old.type_id); fill(copy, place, node, true); old = copy; }
        if name == W_REPLACE { fill(place, open_vals[first + 1], node, false); } else { let rest = default_value(place.type_id, node); fill(place, rest, node, false); } return old;
    }
    if name == W_COPY && !is_array(array.type_id) { return settle(array); }
    if name == W_BYTES_OF { let w = view_of(array, node); return pair(slice_of(TY_U8), w.base, bytes_of_count(w.len, w.element)); }
    if !is_array(array.type_id) { node_error(node, "this needs an array:", name); return number(0); }
    let w = view_of(array, node);
    if name == W_APPEND { append(array, open_vals[first + 1], node); return nothing; }
    if name == W_CLEAR { set_length(array, const64(0)); return nothing; }
    if name == W_POP {
        check(lnot(unary(L_EQZ, w.len)), line_of(node), WHY_POP); let last = add64(w.len, -1); let e = settle(element(w, last)); set_length(array, last); return e;
    }
    if name == W_POP_N { let k = convert(open_vals[first + 1], TY_I64, node).a; check(lnot(binary(L_LTU, w.len, k)), line_of(node), WHY_POP); set_length(array, binary(L_SUB, w.len, k)); return nothing; }
    if name == W_RESIZE {
        let k = convert(open_vals[first + 1], TY_I64, node).a;
        check(lnot(binary(L_LTU, const64(capacity_of(array)), k)), line_of(node), WHY_FULL);
        if count > 2 {
            let v = convert(open_vals[first + 2], t.a, node); let past = open_label(O_BLOCK); jump_if(past, binary(L_LTS, w.len, k), false);
            fill_with(w, w.len, k, v, node); close_label(past);
        }
        set_length(array, k); return nothing;
    }
    if name == W_INDEX_OF {
        let at = leaf(open_vals[first + 1], 0); let offset = binary(L_SUB, at, w.base); let size = const64(types[t.a].size);
        if count > 2 { require(binary(I_AND, binary(L_LTU, offset, bytes_of_count(w.len, t.a)), unary(L_EQZ, arithmetic(T_MOD, TY_U64, offset, size, node))), first + 2, WHY_BOUNDS, node); }
        return value_of(TY_I64, binary(L_DIVS, offset, size));
    }
    if name == W_CHECK_LENGTH { let k = leaf(deref(open_vals[first + 1], node), 0); let n = convert_number(k, deref(open_vals[first + 1], node).type_id, TY_I64); require(lnot(binary(L_LTU, const64(capacity_of(array)), n)), first + 2, WHY_LENGTH, node); return value_of(TY_I64, n); }
    if name == W_RANGE_INDEX {
        let s = view_of(deref(open_vals[first + 1], node), node); let offset = binary(L_SUB, s.base, w.base); let bytes = bytes_of_count(s.len, s.element); let all = bytes_of_count(w.len, t.a); let size = const64(types[t.a].size); let empty = unary(L_EQZ, s.len);
        let inside = binary(I_AND, lnot(binary(L_LTU, all, offset)), lnot(binary(L_LTU, binary(L_SUB, all, offset), bytes)));
        require(binary(I_OR, empty, binary(I_AND, inside, unary(L_EQZ, arithmetic(T_MOD, TY_U64, offset, size, node)))), first + 2, WHY_RANGE, node);
        return value_of(TY_I64, choose(empty, const64(0), binary(L_DIVU, offset, size)));
    }
    if name == W_MOVE_FROM { append(array, open_vals[first + 1], node); let other = deref(open_vals[first + 1], node); set_length(other, const64(0)); return nothing; }
    if name == W_COPY { let to = grow_of(t.a); let r = if into.kind == V_MEMORY && into.type_id == to { into } else { room_for(to) }; fill(r, array, node, true); return r; }
    node_error(node, "not supported:", name); return number(0);
}
recursive fn write_text(out: Val, s: const u8[:], node: i64) {
    let start = strings.len; strings.append(s); let v = pair(slice_of(TY_U8), const64(text_address(start, s.len)), const64(s.len)); write_bytes(out, v, node);
}
recursive fn write_bytes(out: Val, v: Val, node: i64) {
    if out.kind != V_NONE { append(out, v, node); return; }
    let w = view_of(v, node); host(0, w.base, unary(I_WRAP, w.len));
}
// Text of any value, to an array or to the output.
recursive fn write_value(out: Val, start: Val, outside: bool, node: i64) {
    if types[start.type_id].class == C_REF && types[start.type_id].optional {
        let l = leaf(start, 0); let past = open_label(O_BLOCK); let full = open_label(O_BLOCK); jump_if(full, unary(L_EQZ, l), false);
        if !dead { write_text(out, "null", node); } jump(past); close_label(full);
        if !dead { write_value(out, value_of(reference_to(types[start.type_id].a, false), l), outside, node); } close_label(past); return;
    }
    let v = deref(start, node); let t = types[v.type_id];
    if v.type_id == TY_BOOL {
        let c = leaf(v, 0); if out.kind == V_NONE { host(5, c, -1); return; }
        let yes = leaf(const_text("true"), 0); let no = leaf(const_text("false"), 0);
        write_bytes(out, pair(slice_of(TY_U8), choose(c, yes, no), choose(c, const64(4), const64(5))), node); return;
    }
    if is_integer(v.type_id) {
        let x = convert_number(leaf(v, 0), v.type_id, if v.type_id == TY_U64 { TY_U64 } else { TY_I64 });
        if out.kind == V_NONE { host(if v.type_id == TY_U64 { 2 } else { 1 }, x, -1); return; }
        let first = open_vals.len; open_vals.push(out); open_vals.push(value_of(if v.type_id == TY_U64 { TY_U64 } else { TY_I64 }, x));
        call_named(if v.type_id == TY_U64 { R_UNSIGNED } else { R_INTEGER }, first, node); open_vals.resize(first); return;
    }
    if is_float(v.type_id) {
        if out.kind == V_NONE { host(if v.type_id == TY_F64 { 3 } else { 4 }, leaf(v, 0), -1); return; }
        let w = view_of(out, node); grow_check(out, w, const64(32), node); let from = op_args.len; let to = element(w, w.len);
        op_args.push(address_of(to)); op_args.push(leaf(v, 0));
        let n = put_effect(O_CALL, W32, from as i32, 2, 1, H_BASE + (if v.type_id == TY_F64 { 9 } else { 10 })); forget_memory();
        set_length(out, binary(L_ADD, w.len, unary(L_EXTENDU, n))); return;
    }
    if is_array(v.type_id) {
        if t.a == TY_U8 {
            if outside { write_bytes(out, v, node); return; }
            let first = open_vals.len; let room = if out.kind == V_NONE { room_for(grow_of(TY_U8)) } else { out };
            open_vals.push(room); open_vals.push(convert(v, slice_of(TY_U8), node)); call_named(R_QUOTED, first, node); open_vals.resize(first);
            if out.kind == V_NONE { write_bytes(out, room, node); } return;
        }
        write_text(out, "[", node); let w = view_of(v, node); let i = new_slot(TY_I64); set_slot(i, const64(0));
        let done = open_label(O_BLOCK); forget_slot(i); let again = open_loop(); let at = get_slot(i); ops[at].c = 1; jump_if(done, binary(L_LTS, at, w.len), false);
        let first = open_label(O_BLOCK); jump_if(first, unary(L_EQZ, at), true); write_text(out, ", ", node); close_label(first);
        write_value(out, element(w, at), false, node); set_slot(i, add64(at, 1)); close_loop(again); close_label(done);
        write_text(out, "]", node); return;
    }
    if t.class == C_STRUCT { write_text(out, name_text(globals[t.def].name), node); write_fields(out, v, node); return; }
    if t.class == C_ENUM {
        let tag = if t.flat { leaf(v, 0) } else { load(v.a, v.offset, TY_U8, ALIAS_ELEMENT + TY_U8) }; let done = open_label(O_BLOCK);
        for i in t.fields..t.fields + t.field_count {
            if dead { break; }
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false);
            if variants[i].payload < 0 { write_text(out, name_text(globals[t.def].name), node); write_text(out, ".", node); }
            write_text(out, name_text(variants[i].name), node);
            if variants[i].payload >= 0 { write_fields(out, memory(variants[i].payload, v.a, v.offset, v.alias), node); }
            jump(done); close_label(next);
        }
        close_label(done); return;
    }
    if v.type_id == TY_NULL { write_text(out, "null", node); return; }
    node_error(node, "this cannot be printed");
}
fn const_text(s: const u8[:]) -> Val { let start = strings.len; strings.append(s); return pair(slice_of(TY_U8), const64(text_address(start, s.len)), const64(s.len)); }
recursive fn write_fields(out: Val, v: Val, node: i64) {
    let t = types[v.type_id]; if t.field_count == 0 { write_text(out, " {}", node); return; }
    for i in 0..t.field_count { write_text(out, if i == 0 { " { " } else { ", " }, node); write_value(out, part(v, t.fields + i, node), false, node); }
    write_text(out, " }", node);
}

// Functions that are one instruction.
fn is_symbol(f: i64, s: const u8[:]) -> bool { return same(name_text(fns[f].symbol), s); }
fn intrinsic(f: i64, first: i64, node: i64) -> Val {
    if (fns[f].flags & FN_EXTERN) == 0 {
        if fns[f].name == bits_name { return value_of(TY_U64, unary(0xbd, leaf(open_vals[first], 0))); }
        return Val {};
    }
    if open_vals.len == first || !types[open_vals[first].type_id].flat { return Val {}; }
    let a = leaf(open_vals[first], 0); let b = if open_vals.len > first + 1 { leaf(open_vals[first + 1], 0) } else { -1 };
    if is_symbol(f, "gs_popcount") { return value_of(TY_I64, unary(L_POPCOUNT, a)); }
    if is_symbol(f, "gs_clz") { return value_of(TY_I64, unary(L_CLZ, a)); }
    if is_symbol(f, "gs_ctz") { return value_of(TY_I64, unary(L_CLZ + 1, a)); }
    if is_symbol(f, "gs_rotl64") { return value_of(TY_U64, binary(L_ROTR - 1, a, b)); }
    if is_symbol(f, "gs_rotr64") { return value_of(TY_U64, binary(L_ROTR, a, b)); }
    if is_symbol(f, "gs_rotl32") { return value_of(TY_U32, binary(I_ROTR - 1, a, unary(I_WRAP, b))); }
    if is_symbol(f, "gs_rotr32") { return value_of(TY_U32, binary(I_ROTR, a, unary(I_WRAP, b))); }
    if is_symbol(f, "fabs") { return value_of(TY_F64, unary(D_ABS, a)); } if is_symbol(f, "sqrt") || is_symbol(f, "gs_sqrt") { return value_of(TY_F64, unary(0x9f, a)); }
    if is_symbol(f, "ceil") { return value_of(TY_F64, unary(0x9b, a)); } if is_symbol(f, "floor") { return value_of(TY_F64, unary(0x9c, a)); }
    if is_symbol(f, "trunc") { return value_of(TY_F64, unary(0x9d, a)); }
    if is_symbol(f, "fabsf") { return value_of(TY_F32, unary(S_ABS, a)); } if is_symbol(f, "sqrtf") || is_symbol(f, "gs_sqrtf") { return value_of(TY_F32, unary(0x91, a)); }
    if is_symbol(f, "ceilf") { return value_of(TY_F32, unary(0x8d, a)); } if is_symbol(f, "floorf") { return value_of(TY_F32, unary(0x8e, a)); }
    if is_symbol(f, "truncf") { return value_of(TY_F32, unary(0x8f, a)); }
    if is_symbol(f, "gs_mul_hi") { return high_product(a, b); }
    return Val {};
}
var bits_name: i32 = -1;
fn high_product(a: i32, b: i32) -> Val {
    let m = const64(0xffffffff); let s = const64(32);
    let a0 = binary(L_AND, a, m); let a1 = binary(L_SHRU, a, s); let b0 = binary(L_AND, b, m); let b1 = binary(L_SHRU, b, s);
    let low = binary(L_SHRU, binary(L_MUL, a0, b0), s); let x = binary(L_MUL, a1, b0); let y = binary(L_MUL, a0, b1);
    let mid = binary(L_ADD, binary(L_ADD, low, binary(L_AND, x, m)), binary(L_AND, y, m));
    return value_of(TY_U64, binary(L_ADD, binary(L_ADD, binary(L_MUL, a1, b1), binary(L_SHRU, x, s)), binary(L_ADD, binary(L_SHRU, y, s), binary(L_SHRU, mid, s))));
}

// ---- a function of the module -------------------------------------------------------------------

fn begin() { ir_start(); joins.clear(); accessors = 0; place_node = -1; parts.clear(); multi.clear(); open_vals.clear(); frames.clear(); loops.clear(); defers.clear(); work.clear(); frame_top = 0; frame_max = 0; stack_top = 0; stack_max = 0; frame_floor = 0; stack_floor = 0; frame = -1; }
fn finish_unreachable() { if !dead { put(O_UNREACHABLE); dead = true; } }
fn lower_function(x: i32) {
    let f: i64 = instances[x].f;
    let first_node = nodes.len; let first_events = events.len; let own = fns[f].body < 0; let functions = fns.len;
    if own { parse_body(f); }
    begin(); let mark = vars.len; let log = stamp_log.len;
    frame_op = put(O_FRAME, W64); stacks_op = put(O_STACKS, W64);
    enter(f, false); frame = 0; frames[0].parent = 0; frames[0].results = instances[x].results; frames[0].names = note_names(f); declare_bound(f, instances[x].bound);
    var at = 0; var p: i64 = fns[f].params;
    // Every parameter first, so that nothing is put between them.
    let params = instances[x].params; let first = ops.len as i32;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i];
        if by_leaves(t) { for k in 0..leaf_count(t) { put(O_PARAM, machine(leaf_type(t, k)), -1, -1, -1, at); at++; } } else { put(O_PARAM, W64, -1, -1, -1, at); at++; }
    }
    params_at = ops.len as i32; let results = instances[x].results;
    if results >= 0 { for i in 0..type_lists[results] { if !types[type_lists[results + 1 + i]].flat { put(O_PARAM, W64, -1, -1, -1, at); at++; } } }
    var next = first;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; let mutable = (nodes[p].flags & F_VAR) != 0;
        if by_leaves(t) {
            let start = parts.len; for k in 0..leaf_count(t) { parts.push(next + k as i32); }
            let bound = instances[x].bound; let kinds = count_list(fns[f].generics); let loose = bound >= 0 && type_lists[bound] > kinds && i < 31 && (type_lists[bound + 1 + kinds] >> (i as i32) & 1) != 0;
            let v = if types[t].class != C_STRUCT && leaf_count(t) == 1 { Val { kind: V_VALUE, type_id: t, a: next, flex: loose } } else { Val { kind: V_LEAVES, type_id: t, a: start as i32 } };
            next += leaf_count(t) as i32; declare(nodes[p].name, v, mutable, p);
        } else {
            let place = memory(t, next, 0, ALIAS_REFERENCE + plain_class(t)); next++;
            if types[t].flat { declare(nodes[p].name, settle(place), mutable, p); }
            else if mutable { let own = room_for(t); fill(own, place, p, true); declare_var(nodes[p].name, own, true); } else { declare_var(nodes[p].name, place, false); }
        }
        p = nodes[p].next;
    }
    let one: i32 = if results >= 0 && type_lists[results] == 1 { type_lists[results + 1] } else { -1 };
    if one >= 0 && !types[one].flat { frames[0].target = memory(one, params_at, 0, ALIAS_ELEMENT + plain_class(one)); }
    let target = frames[0].target; let has_tail = (nodes[fns[f].body].flags & F_TAIL) != 0 && one >= 0;
    let v = block_expr(fns[f].body, if has_tail { one } else { TY_VOID }, if has_tail { target } else { Val {} });
    if !dead {
        if has_tail { deliver(0, if target.kind != V_NONE { Val {} } else { convert(v, one, fns[f].body) }, fns[f].body, false); }
        else if results < 0 { finish(frames[0], Val {}, fns[f].body); }
        else { finish_unreachable(); }
    }
    leave_scope(mark); forget_names(log); ir_end();
    // Nothing else refers to the text of this function.
    if own && fns.len == functions { nodes.resize(first_node); events.resize(first_events); fns[f].body = -1; }
}
// What runs before main: first values of globals. Asking for one can bring
// more of them.
fn lower_start(entry: i32) {
    begin(); in_start = true;
    frame_op = put(O_FRAME, W64); stacks_op = put(O_STACKS, W64);
    fns.push(Fn { name: 0, space: -1, flags: 0, line: 0 }); enter(fns.len - 1, false); frame = 0; frames[0].parent = 0;
    // In the order they were declared.
    loop {
        var next = -1; for g in started { if !globals[g].root && globals[g].value >= 0 && (next < 0 || g < next) { next = g; } }
        if next < 0 { break; }
        start_global(next); if dead { break; }
    }
    put_effect(O_CALL, 0, 0, 0, 0, entry);
    finish(frames[0], Val {}, 0); ir_end(); in_start = false;
}
