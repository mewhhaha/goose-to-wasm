// Calls: choosing the function, making a copy of its body in place, or calling
// it. Also what is built into the language.
import expr;
import closure;

var here_line: i64 = 0;
var R_SAME: i32 = 0;           // functions of prelude.goose
var R_INTEGER: i32 = 0;
var R_UNSIGNED: i32 = 0;
var R_QUOTED: i32 = 0;
var R_IMAGE: i32 = 0;

// ---- choosing ------------------------------------------------------------------------

fn enter(f: i64, expanded: bool, node: i64 = -1) {
    let library = fns[f].space != prelude_space && ((fns[f].flags & FN_LIBRARY) != 0 || fns[f].closure >= 0 && source_library(nodes[fns[f].body].at)); let site = if !library { -1 } else if node >= 0 { line_of(node) } else { 0 };
    frames.push(Frame { f: f as i32, space: fns[f].space, here: here, parent: frame, expanded: expanded, out: -1, site: site, at: if node >= 0 { nodes[node].at } else { -1 }, defers: defers.len, vars: vars.len, tokens: tokens.len });
    frame = (frames.len - 1) as i32; here = fns[f].space;
}
// Arguments that are lists of numbers without a type. They are made again once
// the parameter tells one.
struct LateList { at: i64, node: i64 }
var late_lists: LateList[>..] = [];
fn list_at(at: i64) -> i64 { for l in late_lists { if l.at == at { return l.node; } } return -1; }
// 1 if a text is such a list, 2 if it has fractions.
recursive fn bare_list(node: i64) -> i64 {
    let n = nodes[node]; if n.kind == N_ARRAY { if n.c >= 0 || n.a >= 0 || n.b < 0 { return 0; } var most = 1; var e: i64 = n.b; while e >= 0 { let k = nodes[e].kind; let one = if k == N_INT { 1 } else if k == N_FLOAT { 2 } else { bare_list(e) }; if one == 0 { return 0; } most = max(most, one); e = nodes[e].next; } return most; }
    if n.kind == N_UNARY && n.op == T_SUB { return if nodes[n.a].kind == N_INT { 1 } else if nodes[n.a].kind == N_FLOAT { 2 } else { 0 }; }
    if n.kind == N_BREAK && n.a >= 0 { return bare_list(n.a); }
    if n.kind == N_IF { if calls(n.a) { return 0; } let a = bare_list(n.b); return if n.c < 0 || a == 0 { a } else { let b = bare_list(n.c); if b == 0 { 0 } else { max(a, b) } }; }
    if n.kind == N_MATCH && !calls(n.a) { var most = 0; var a: i64 = n.b; while a >= 0 { let one = if nodes[a].kind == N_ARM { bare_list(nodes[a].b) } else { 0 }; if one == 0 { return 0; } most = max(most, one); a = nodes[a].next; } return most; }
    if n.kind == N_BLOCK || n.kind == N_LOOP { var most = 0; var s: i64 = if n.kind == N_LOOP { nodes[n.b].b } else { n.b }; while s >= 0 { let one = bare_list(s); if one == 0 { return 0; } most = max(most, one); s = nodes[s].next; } return most; }
    return 0;
}
recursive fn list_fits(from: i32, to: i32) -> bool {
    if is_plain(from) { return if is_float(from) { is_float(to) } else { is_integer(to) || is_float(to) }; }
    let t = types[referred(to)]; return is_array(from) && is_array(referred(to)) && (t.class != C_FIXED || t.count == types[from].count) && list_fits(types[from].a, t.a);
}
recursive fn innermost(t: i32) -> i32 { return if t >= 0 && is_array(t) { innermost(types[t].a) } else { t }; }
// Finds the types that a written type with names in it stands for.
recursive fn unify(node: i64, t: i32, generics: i64, from: i64) -> bool {
    let n = nodes[node]; if n.kind == N_TNAME && n.a >= 0 { return unify(n.a, t, generics, from); }
    if n.kind == N_TNAME && n.b < 0 {
        var g = generics; var i = 0;
        while g >= 0 { if nodes[g].name == n.name { if nodes[g].op == 1 && types[t].class != C_NUMBER { node_error(node, str("`", name_text(n.name), "` is a value, not a type")); return false; } if work[from + i] < 0 { work[from + i] = if (nodes[g].flags & F_REF) != 0 && types[t].root { reference_to(t, false) } else { t }; } else if index_used && types[work[from + i]].index > 0 && types[t].index != types[work[from + i]].index { work[from + i] = number_type(work[from + i]); } return true; } g = nodes[g].next; i++; }
        return true;
    }
    if n.kind == N_TREF { return unify(n.a, if types[t].class == C_REF { types[t].a } else { t }, generics, from); }
    let s = if types[t].class == C_REF { types[t].a } else { t };
    if n.kind == N_TARRAY {
        if !is_array(s) { return s == TY_EMPTY; }
        if n.b >= 0 && nodes[n.b].kind == N_NAME && types[s].class == (if n.op == A_LIMITED { C_LIMITED } else { C_FIXED }) {
            var g = generics; var i = from; while g >= 0 { if nodes[g].op == 1 && nodes[g].name == nodes[n.b].name && work[i] < 0 { let one = count_type(types[s].count); work[i] = one; } g = nodes[g].next; i++; }
        }
        return unify(n.a, types[s].a, generics, from);
    }
    if n.kind == N_TNAME && n.b >= 0 && (types[s].class == C_STRUCT || types[s].class == C_ENUM) && types[s].arguments >= 0 {
        var a: i64 = n.b; var i = 1; while a >= 0 { if !unify(a, type_lists[types[s].arguments + i], generics, from) { return false; } a = nodes[a].next; i++; }
    }
    return true;
}
fn made_with(f: i64, bound: i32) -> i32 { var x = fns[f].signature; fence(); while x >= 0 && instances[x].bound != bound { x = instances[x].next; } return x; }
let CODE_TYPE: i32 = -3;     // in the types that a function is made for: nothing but a function or block
// Which type parameter is all of the type of this parameter.
fn named_by(f: i64, p: i64) -> i64 {
    if nodes[p].a < 0 { return -1; } let n: const Node& = nodes[nodes[p].a]; if n.kind != N_TNAME || n.a >= 0 || n.b >= 0 || n.flags != 0 { return -1; }
    var g: i64 = fns[f].generics; var k = 0; while g >= 0 { if nodes[g].name == n.name { return k; } g = nodes[g].next; k++; } return -1;
}
fn takes_code(f: i64, bound: i32, p: i64) -> bool { if bound < 0 { return false; } let k = named_by(f, p); return k >= 0 && type_lists[bound + 1 + k] == CODE_TYPE; }
// The function with the types that these arguments give it, or -1.
recursive fn instance_for(f: i64, first: i64, written: i64) -> i32 {
    var bound: i32 = -1;
    if fns[f].generics >= 0 {
        let from = work.len; var g: i64 = fns[f].generics; var a = written;
        while g >= 0 {
            let which = work.len - from; let t = if block_param_of(f) >= 0 && which >= block_param_of(f) && which < block_param_of(f) + max(block_wanted, 1) { -2 } else if a >= 0 { let t = type_of(a); if linear_used && is_marked(a) && is_integer(t) { linear_of(t) } else { t } } else { -1 };
            work.push(t); if a >= 0 { a = nodes[a].next; } g = nodes[g].next;
        }
        // Numbers without a type come last, fractions first: they take one, or stay without.
        var loose: i32 = 0; let one: i32 = 1; var lists = false;
        for pass in 0..3 {
            let flex = pass > 0; var p: i64 = fns[f].params; var i = first; if flex && loose == 0 && !lists { break; }
            while p >= 0 && i < open_vals.len {
                if late_lists.len > 0 && nodes[p].a >= 0 && list_at(i) >= 0 {
                    lists = true; if flex && (pass == 1) == (innermost(open_vals[i].type_id) == TY_F64) { unify(nodes[p].a, open_vals[i].type_id, fns[f].generics, from); }
                } else if (!flex || (pass == 1) == (open_vals[i].type_id == TY_F64)) && nodes[p].a >= 0 && open_vals[i].type_id != TY_NULL && !is_code(open_vals[i]) {
                    if !flex && open_vals[i].flex && i - first < 31 && nodes[nodes[p].a].kind == N_TNAME { loose |= one << (i - first) as i32; }
                    else if !flex || open_vals[i].flex {
                        if flex && nodes[nodes[p].a].kind == N_TNAME { var g: i64 = fns[f].generics; var k = from; while g >= 0 { if nodes[g].name == nodes[nodes[p].a].name && work[k] != -1 { loose &= ~(one << (i - first) as i32); } g = nodes[g].next; k++; } }
                        unify(nodes[p].a, type_with(open_vals[i]), fns[f].generics, from);
                    }
                }
                p = nodes[p].next; i++;
            }
        }
        // A function is no type: a parameter that gets one has none then.
        var p: i64 = fns[f].params; for i in first..open_vals.len { if p < 0 { break; } if is_code(open_vals[i]) { let k = named_by(f, p); if k >= 0 && work[from + k] == -1 { work[from + k] = CODE_TYPE; } } p = nodes[p].next; }
        for k in from..work.len { if work[k] == -1 { work.resize(from); return -1; } }
        if loose != 0 { work.push(loose); }
        bound = find_list(work[from..]); work.resize(from);
    }
    var x = made_with(f, bound); if x >= 0 { return x; }
    if bound >= 0 && fns[f].signature >= 0 { for t in type_lists[bound + 1..bound + 1 + type_lists[bound]] { if nesting(t, 0) > 40 { node_error(bodies[f].node, "a call to itself goes on with larger types without an end:", fns[f].name); return fns[f].signature; } } }
    lock(); x = made_with(f, bound); if x >= 0 { unlock(); return x; }
    // Its parameter and result types, read with those names.
    let mark = vars.len; let outer = here; let outer_frame = frame; frame = -2000000 - instances.len as i32; here = fns[f].space;
    declare_bound(f, bound);
    let from = work.len; var p: i64 = fns[f].params;
    while p >= 0 { let t = if nodes[p].a < 0 || nodes[nodes[p].a].kind == N_TFN || takes_code(f, bound, p) { -1 } else { type_of(nodes[p].a) }; if t < 0 && nodes[p].a >= 0 && (fns[f].flags & FN_EXTERN) != 0 { node_error(p, "a function of another language gets no functions"); } if linear_used && gathers(t) { node_error(p, "an array of what holds linear values isn't passed by value"); } work.push(t); p = nodes[p].next; }
    let params = find_list(work[from..]); work.resize(from);
    var results: i32 = -1; p = fns[f].results;
    if p >= 0 { while p >= 0 { let t = type_of(p); if linear_used && gathers(t) { node_error(p, "an array of what holds linear values isn't returned by value"); } work.push(t); p = nodes[p].next; } results = find_list(work[from..]); work.resize(from); }
    leave_scope(mark); here = outer; frame = outer_frame; if index_used && results >= 0 && (fns[f].flags & FN_EXTERN) != 0 { for t in type_lists[results + 1..results + 1 + type_lists[results]] { if has_index(t) { node_error(fns[f].results, "another language doesn't look whether this is an index of the array"); } } }
    instances.push(Instance { f: f as i32, bound: bound, params: params, results: results, next: fns[f].signature });
    x = instances.len as i32 - 1; if !waits_for_frame() { fence(); fns[f].signature = x; } unlock(); return x;
}
// How many types are around the innermost one.
recursive fn nesting(t: i32, depth: i64) -> i64 {
    if t < TY_FIRST || t >= types.len || depth > 40 { return depth; } let c = types[t]; var most = depth; if c.a >= 0 && c.class != C_ENUM && c.class != C_STRUCT { most = nesting(c.a, depth + 1); }
    if c.arguments >= 0 && (c.class == C_STRUCT || c.class == C_ENUM) { for one in type_lists[c.arguments + 1..c.arguments + 1 + type_lists[c.arguments]] { most = max(most, nesting(one, depth + 1)); } } return most;
}
fn bound_value(t: i32) -> Val { return if types[t].class == C_NUMBER { value_of(TY_I64, const64(types[t].count)) } else { Val { kind: V_TYPE, type_id: t } }; }
fn declare_bound(f: i64, bound: i32) {
    if bound < 0 { return; }
    var g: i64 = fns[f].generics; var i = 1;
    while g >= 0 { if type_lists[bound + i] >= 0 { declare_var(nodes[g].name, bound_value(type_lists[bound + i]), false); } g = nodes[g].next; i++; }
}
// Which of its type parameters stands for a block: a call can change it, so each process has its own.
var block_params: i32[>..] = [];
fn block_param_of(f: i64) -> i32 { return if f < block_params.len { block_params[f] } else { fns[f].block_param }; }
fn set_block_param(f: i64, k: i32) { while block_params.len <= f { block_params.push(fns[block_params.len].block_param); } block_params[f] = k; }
var block_wanted: i64 = -1;        // how many blocks the call has, or -1 if that is not known
// The best of the functions with the name for the values from `first` on.
var tied: bool = false;     // several fit equally well
var least: i64 = 0;                 // what the chosen one costs, by how well its arguments fit
fn choose_function(list: i32, first: i64, written: i64) -> i32 {
    let count = open_vals.len - first; var best: i32 = -1; least = 1000000; var f = list; tied = false;
    while f >= 0 {
        // The last type parameters, which no parameter mentions, are all written or blocks.
        var k = fns[f].loose_param; if k >= 0 && block_wanted > 0 && count <= fns[f].param_count && count >= fns[f].required {
            while position_of(written, k) >= 0 && !is_code(passed_function(written, k)) { k++; }
            if k + block_wanted != count_list(fns[f].generics) { f = fns[f].next; continue; } set_block_param(f, k);
        }
        if count <= fns[f].param_count && count >= fns[f].required && (block_wanted < 0 || (block_param_of(f) >= 0) == (block_wanted > 0)) {
            let x = instance_for(f, first, written);
            if x >= 0 {
                var cost = 0; var g: i64 = fns[f].generics; while g >= 0 { cost += if nodes[g].op == 1 { 1 } else if cost < 50 { 51 } else { 1 }; g = nodes[g].next; }
                for i in 0..count {
                    let t = type_lists[instances[x].params + 1 + i];
                    if t < 0 { cost += 1; continue; }
                    var one = fitness(open_vals[first + i], t); if one < 0 && late_lists.len > 0 && list_at(first + i) >= 0 && list_fits(open_vals[first + i].type_id, t) { one = 2; } if one < 0 { cost = 1000000; break; } cost += if one <= 1 { one } else if one == 2 { 10 } else if one == 9 { 60 } else { one * 100 };
                }
                // Of a function with `const` and one without, the one like the value is meant.
                cost *= 2; for i in 0..count { let t = type_lists[instances[x].params + 1 + i]; if t >= 0 && (types[t].class == C_REF || types[t].class == C_SLICE) && types[t].fixed != (read_only(open_vals[first + i])) { cost++; } }
                if cost == least && cost < 1000000 { tied = true; } if cost < least { least = cost; best = x; tied = false; }
            }
        }
        f = fns[f].next;
    }
    return best;
}
fn choose_with(list: i32, first: i64, written: i64, block_given: i64) -> i32 { block_wanted = block_given; let x = choose_function(list, first, written); block_wanted = -1; return x; }
fn count_list(first: i64) -> i64 { var n = 0; var a = first; while a >= 0 { n++; a = nodes[a].next; } return n; }
fn param_node(f: i64, i: i64) -> i64 { var p: i64 = fns[f].params; var k = i; while k > 0 && p >= 0 { p = nodes[p].next; k--; } return p; }
fn lambda_param(lambda: i64, i: i64) -> i64 { if (nodes[lambda].flags & F_VAR) == 0 { return -1; } var p: i64 = nodes[lambda].b; var k = i; while k > 0 && p >= 0 { p = nodes[p].next; k--; } return p; }
fn is_loose_type(t: i64, generics: i64) -> bool { var g = generics; while g >= 0 { if mentions(t, nodes[g].name) { return true; } g = nodes[g].next; } return false; }
fn inner_generics(v: Val) -> i64 { return if v.kind == V_LAMBDA && nodes[v.a].op == 1 { nodes[nodes[v.a].name].b } else { -1 }; }
fn param_type(v: Val, i: i64, p: i64) -> i32 {
    if v.kind == V_CLOSURE { return type_lists[closures[v.alias].params + 1 + i]; }
    let outer = frame; let outer_here = here; let outer_scope = scope; scope = scope_of(v); frame = v.offset as i32; here = frames[frame].space;
    let t = type_of(nodes[p].a); scope = outer_scope; frame = outer; here = outer_here; return t;
}
fn is_reference(p: i64) -> bool { return nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TREF; }
// Whether an argument here has to stay a place.
// Whether the parameter has a type that the call decides. It can be a reference.
fn any_type(list: i32, i: i64) -> bool {
    var f = list;
    while f >= 0 {
        let p = param_node(f, i); if p >= 0 && nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TNAME { var g: i64 = fns[f].generics; while g >= 0 { if nodes[g].name == nodes[nodes[p].a].name { return true; } g = nodes[g].next; } }
        f = fns[f].next;
    }
    return false;
}
// Whether parameter i is one of type T, which an array of references before it gave.
fn takes_element(list: i32, first: i64, i: i64) -> bool {
    var f = list;
    while f >= 0 {
        let p = param_node(f, i); let t: i64 = if p >= 0 { nodes[p].a } else { -1 };
        if fns[f].generics >= 0 && t >= 0 && nodes[t].kind == N_TNAME { for j in 0..i {
            let q = param_node(f, j); let of: i64 = if q >= 0 { nodes[q].a } else { -1 }; if of < 0 || nodes[of].kind != N_TARRAY || nodes[nodes[of].a].kind != N_TNAME || nodes[nodes[of].a].name != nodes[t].name { continue; }
            let array = referred(open_vals[first + j].type_id); if is_array(array) && types[types[array].a].class == C_REF { return true; }
        } } f = fns[f].next;
    }
    return false;
}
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
recursive fn calls(node: i64) -> bool {
    let n = nodes[node]; if n.kind == N_RECORD || n.kind == N_ARRAY { if (n.flags & F_CONST) != 0 { return true; } var e: i64 = n.b; while e >= 0 { if calls(if n.kind == N_RECORD { nodes[e].a as i64 } else { e }) { return true; } e = nodes[e].next; } return false; }
    if n.kind == N_IF { return calls(n.a) || calls(n.b) || n.c >= 0 && calls(n.c); } if n.kind == N_BLOCK { let one = single(node); return one < 0 || calls(one); } if n.kind == N_SLICE { return calls(n.a) || n.b >= 0 && calls(n.b) || n.c >= 0 && calls(n.c); } if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_MEMBER { return calls(n.a); } if n.kind == N_BINARY || n.kind == N_INDEX { return calls(n.a) || calls(n.b); }
    if n.kind == N_CALL && n.b < 0 && nodes[n.a].kind == N_NAME { let f = find_functions(nodes[n.a].name); if f >= 0 && fns[f].next < 0 && find_var(nodes[n.a].name) < 0 && only_looks(f, 0) { return false; } }
    return n.kind != N_CALL && !quiet_one(node) || n.kind == N_CALL && (nodes[n.a].kind != N_MEMBER || nodes[n.a].name < W_PUSH || nodes[n.a].name > W_LAST_BUILTIN);
}
// Whether a function only looks at things, as far as its text tells. A long one that isn't read yet may do more,
// unless it matters enough to read it for this.
var reads_long: bool = false;
recursive fn only_looks(f: i64, depth: i64) -> bool {
    let own = bodies[f].node < 0; if depth > 6 || own && !reads_long { return false; } let outer = here; here = fns[f].space; defer here = outer;
    let first_node = nodes.len; let first_events = events.len; if own { parse_body(f); } defer if own { nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; }
    for i in bodies[f].first_event..bodies[f].last_event {
        let e = events[i]; if e.callee != E_CALL { return false; } var g = find_functions(e.name); if g < 0 || find_var(e.name) >= 0 { return false; }
        while g >= 0 { if !only_looks(g, depth + 1) { return false; } g = fns[g].next; }
    }
    return true;
}
// Whether one of the functions can have so many arguments.
fn takes(list: i32, count: i64) -> bool { var f = list; while f >= 0 { if fns[f].param_count >= count && fns[f].required <= count { return true; } f = fns[f].next; } return false; }
// Whether writing one argument leaves the next ones as they are.
fn stays(first: i64) -> bool { if !hooked { return quiet(first); } var e = first; while e >= 0 { if nodes[e].kind >= N_NAME { return false; } e = nodes[e].next; } return true; }
recursive fn quiet_one(e: i64) -> bool {
    let n = nodes[e];
    if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_MEMBER { return quiet_one(n.a); }
    if n.kind == N_BINARY || n.kind == N_INDEX { return quiet_one(n.a) && quiet_one(n.b); }
    return n.kind <= N_NAME;
}
// Whether `format` changes what one of its later values reads: a text that grows.
recursive fn reads_text(e: i64) -> bool {
    let n = nodes[e]; let t = place_type(e); if t >= 0 && is_array(t) { return types[t].a == TY_U8 && types[t].class != C_FIXED && types[t].class != C_SLICE; }
    return if n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_MEMBER || n.kind == N_SLICE { reads_text(n.a) } else if n.kind == N_BINARY || n.kind == N_INDEX { reads_text(n.a) || reads_text(n.b) } else { false };
}
fn any_text(first: i64) -> bool { var e = if first < 0 { first } else { nodes[first].next as i64 }; while e >= 0 { if reads_text(e) { return true; } e = nodes[e].next; } return false; }
// The value as it is now, if what follows it in a list can change its place.
fn hold(v: Val, after: i64) -> Val {
    if v.kind != V_SLOTS && v.kind != V_MEMORY || quiet(after) { return v; }
    if types[v.type_id].flat { return settle(v); }
    var place = room_for(v.type_id); fill(place, v, after, true); place.linear = v.linear; return place;
}
// Whether one of them takes a variant of that enum there.
fn for_variant(list: i32, i: i64, t: i32) -> bool {
    if types[t].class != C_ENUM { return false; } var f = list;
    while f >= 0 { if fns[f].generics < 0 && i < fns[f].param_count { let x = instance_for(f, 0, -1); let given = referred(type_lists[instances[x].params + 1 + i]); if given >= 0 && types[given].class == C_STRUCT && types[given].count > 0 && types[given].def == types[t].def { return true; } } f = fns[f].next; }
    return false;
}
// Whether every function of the list takes a slice there, so that an array is one from now on.
fn slices(list: i32, i: i64) -> bool {
    var f = list; while f >= 0 { let p = param_node(f, i); if p < 0 || nodes[p].a < 0 || nodes[nodes[p].a].kind != N_TARRAY || nodes[nodes[p].a].op != A_SLICE { return false; } f = fns[f].next; }
    return list >= 0;
}
fn sliced(v: Val, node: i64) -> Val { let w = view_of(v, node); var r = pair(slice_of(w.element, w.fixed == 1), w.base, w.len, items(w)); if w.fixed >= BY_PARAM { r.fixed = w.fixed; } return r; }
// Whether a name means a function inside another, which can be called with a dot.
fn lambda_of(v: Val) -> i64 { return if v.kind == V_CLOSURE { closures[v.alias].lambda } else { v.a }; }
fn is_nested(v: i64) -> bool { return v >= 0 && (vars[v].val.kind == V_LAMBDA && (nodes[vars[v].val.a].flags & F_VAR) != 0 || vars[v].val.kind == V_CLOSURE && (nodes[closures[vars[v].val.alias].lambda].flags & F_VAR) != 0); }
// Functions of one name in one block are meant together. The last one comes first.
var choices: Val[>..] = [];
fn add_choices(v: i64, name: i32) {
    let first = choices.len; choices.push(vars[v].val); let own = lambda_of(vars[v].val); let at: i64 = nodes[own].name; if at < 0 || nodes[own].op == 0 || nodes[at].kind != N_LOCALFN { return; }
    if nodes[at].name != name {
        // It goes by another name here.
        var s: i64 = nodes[nodes[at].c].b; if vars[v].val.kind != V_LAMBDA { return; }
        while s >= 0 && s != at { if nodes[s].kind == N_LOCALFN && nodes[s].name == nodes[at].name { var one = vars[v].val; one.a = nodes[s].a; choices.push(one); } s = nodes[s].next; } return;
    }
    var w: i64 = vars[v].previous;
    while w >= 0 {
        if vars[w].frame == frame && !(scope >= 0 && is_hidden(w as i32)) && is_nested(w) {
            let one = lambda_of(vars[w].val); let from: i64 = nodes[one].name; if from < 0 || nodes[from].kind != N_LOCALFN || nodes[from].c != nodes[at].c { break; }
            var has = false; for c in choices[first..] { if lambda_of(c) == one { has = true; } } if !has { let val = vars[w].val; choices.push(val); }
        }
        w = vars[w].previous;
    }
}
fn kept_by_any(from: i64, i: i64) -> bool { for c in choices[from..] { let p = lambda_param(lambda_of(c), i); if p >= 0 && is_reference(p) { return true; } } return false; }
fn choose_inner(from: i64, end: i64, first: i64) -> i64 {
    var best: i64 = -1; var least = 1000000; let count = open_vals.len - first;
    for k in from..end {
        let c = choices[k]; let lambda = lambda_of(c); if count > count_list(nodes[lambda].b) { continue; } let after = lambda_param(lambda, count); if after >= 0 && nodes[after].b < 0 { continue; }
        var cost = 0;
        for i in 0..count {
            let p = lambda_param(lambda, i); if nodes[p].a < 0 || is_loose_type(nodes[p].a, nodes[nodes[lambda].name].b) { cost += 50; continue; } let t = param_type(c, i, p); if t < 0 { cost += 1; continue; }
            let one = fitness(open_vals[first + i], t); if one < 0 { cost = 1000000; break; } cost += if one <= 1 { one } else if one == 2 { 10 } else { one * 100 };
        }
        if cost < least { least = cost; best = k; }
    }
    return best;
}
recursive fn run_inner(c: Val, first: i64, want: i32, node: i64, into: Val) -> Val {
    return if c.kind == V_CLOSURE || is_kept(c) { call_closure(closure_of(c, node), first, node, want, into) } else { run_block(c, first, want, node, into) };
}
recursive fn call_choice(from: i64, end: i64, first: i64, want: i32, node: i64, into: Val) -> Val {
    let x = choose_inner(from, end, first); if x >= 0 { return run_inner(choices[x], first, want, node, into); }
    var i = first; while i < open_vals.len && types[referred(open_vals[i].type_id)].class != C_ENUM { i++; }
    if i == open_vals.len { node_error(node, "no function of this name takes", nodes[nodes[node].a].name); return number(0); }
    let v = deref(open_vals[i], node); var join = Join { level: level() }; let out = open_label(O_BLOCK); let t = types[v.type_id]; let tag = settle(if t.flat { v } else { memory(tag_type(v.type_id), v.a, v.offset, ALIAS_ELEMENT + TY_U8) }); let count = open_vals.len - first; let missing = errors;
    for k in t.fields..t.fields + t.field_count {
        if dead || errors != missing { break; } if is_const(leaf(tag, 0)) && const_value(leaf(tag, 0)) != variants[k].tag { continue; }
        let next = open_label(O_BLOCK); if k + 1 < t.fields + t.field_count { jump_if(next, binary(I_EQ, leaf(tag, 0), const32(variants[k].tag)), false); }
        let top = open_vals.len; for j in 0..count { open_vals.push(open_vals[first + j]); }
        let one = variant_type(v.type_id, k); open_vals[top + i - first] = if v.kind == V_MEMORY { inside(v, one) } else { as_type(Val { kind: V_LEAVES, a: 0 }, one) };
        let r = call_choice(from, end, top, want, node, Val {}); arrive(join, r, want, node); jump(out); open_vals.resize(top); close_label(next);
    }
    close_label(out); return joined(join);
}
// Whether the function inside this one takes that many values, and the first of them.
fn fits_inner(v: i64, receiver: i64, count: i64) -> bool {
    let p: i64 = nodes[lambda_of(vars[v].val)].b; if count_list(p) != count { return false; } let own = lambda_of(vars[v].val);
    for l in running { if l.lambda == own { return false; } } let c: i64 = if frames[0].f >= 0 { fns[frames[0].f].closure } else { -1 }; if c >= 0 && closures[c].lambda == own && nodes[own].op == 1 { return false; }
    if nodes[p].a < 0 || is_loose_type(nodes[p].a, inner_generics(vars[v].val)) { return true; }
    let t = foreseen(receiver); return t < 0 || fitness(Val { kind: V_MEMORY, type_id: t }, type_of(nodes[p].a)) >= 0;
}
// Whether a call gives the type of its arguments, and those are fractions that
// have none yet: then it can be computed with 32 bits.
recursive fn loose_call(node: i64) -> bool {
    let n = nodes[node]; if n.kind != N_CALL || n.c >= 0 { return false; } let callee = nodes[n.a]; let method = callee.kind == N_MEMBER; if callee.kind != N_NAME && !method || (if method { callee.b } else { callee.a }) >= 0 || find_var(callee.name) >= 0 { return false; }
    let count = count_list(n.b) + method as i64; var f = find_functions(callee.name); var some = false;
    while f >= 0 {
        if fns[f].param_count == count {
            let r: i64 = fns[f].results; if fns[f].generics < 0 || r < 0 || nodes[r].kind != N_TNAME || nodes[r].b >= 0 || nodes[r].next >= 0 || nodes[fns[f].generics].name != nodes[r].name { return false; }
            var p: i64 = fns[f].params; while p >= 0 { let t: i64 = nodes[p].a; if t < 0 || nodes[t].kind != N_TNAME || nodes[t].name != nodes[r].name { return false; } p = nodes[p].next; } some = true;
        }
        f = fns[f].next;
    }
    if !some { return false; } var fraction = false; var a: i64 = if method { callee.a } else { n.b }; var k = 0;
    while k < count { if foreseen(a) == -4 || loose_call(a) { fraction = true; } else { let t = foreseen(a); if t == -1 || t >= 0 && !is_integer(t) { return false; } } a = if method && k == 0 { n.b } else { nodes[a].next }; k++; }
    return fraction;
}
recursive fn call(node: i64, want: i32, into: Val) -> Val {
    let n = nodes[node]; let callee: i64 = n.a; var name = nodes[callee].name; if (name == W_RESUME || name == W_RESULT) && find_var(name) < 0 && (find_functions(name) < 0 || gets_frame(if nodes[callee].kind == N_MEMBER { nodes[callee].a } else { n.b })) { return frame_call(name, node); }
    if nodes[callee].kind != N_NAME && nodes[callee].kind != N_MEMBER { return wrong(node, "this cannot be called"); }
    let outer_line = here_line; let outer_noted = noted; noted = nodes[node].at; here_line = line_of(node); let loans = lent.len; let lists_before = late_lists.len;
    let first = open_vals.len; let room = frame_top; let method = nodes[callee].kind == N_MEMBER; let written: i64 = if method { nodes[callee].b } else { nodes[callee].a };
    // A block or function that was passed under this name.
    // A function inside another goes before what arrays can do if it takes as many arguments.
    let v = if method && (!is_nested(find_var(name)) || name >= W_PUSH && name <= W_LAST_BUILTIN && !fits_inner(find_var(name), nodes[callee].a, count_list(n.b) + 1)) { -1 } else { find_var(name) }; if method && v < 0 && (find_var(name) >= 0 && vars[find_var(name)].val.kind != V_ACCESS && vars[find_var(name)].val.kind >= V_TYPE && find_functions(name) >= 0 || in_default(name)) { return wrong(node, "a function that was passed can't be called with a dot"); }
    var list: i32 = if v >= 0 { -1 } else { find_functions(name) }; if names[name].plain >= 0 { name = names[name].plain; } var name_of = name;
    if v >= 0 && vars[v].val.kind == V_FUNCTION { list = names[vars[v].val.a].fns; }
    let small = want == TY_F32 && loose_call(node);
    if method {
        let on: i64 = nodes[callee].a; var receiver = if small { convert(expr(on, TY_F32), TY_F32, on) } else if list >= 0 && is_branch(on) && refers(list, 0) { first_of(chosen(on, place_hint(on, -1, all_refer(list, 0)))) } else { expr(on, -1) }; if receiver.kind == V_SLOTS && types[receiver.type_id].class == C_REF { receiver = settle(receiver); }
        if receiver.type_id >= 0 && types[receiver.type_id].optional && name != W_ASSERT && is_array(types[receiver.type_id].a) { receiver = deref(receiver, node); } open_vals.push(receiver);
        // The functions next to the type of the receiver come first.
        let of = if receiver.type_id < 0 { -1 } else if types[receiver.type_id].class == C_REF { types[types[receiver.type_id].a].def } else { types[receiver.type_id].def };
        if of >= 0 && globals[of].space >= 0 { let near = qualify(globals[of].space, name); if names[near].fns >= 0 { list = names[near].fns; } }
    }
    // One of this namespace that can't have so many arguments leaves it to those outside.
    if v < 0 && list >= 0 && names[name].fns >= 0 && list != names[name].fns { let count = count_list(n.b) + (if method { 1 } else { 0 }); if !takes(list, count) && takes(names[name].fns, count) { list = names[name].fns; } }
    let built = name >= W_PRINT && name <= W_LAST_BUILTIN && v < 0 && (list < 0 || (name == W_FORMAT || name == W_PRINT || name == W_TAKE || name == W_REPLACE) && !takes(list, count_list(n.b) + (if method { 1 } else { 0 })) || method && is_array(referred(open_vals[first].type_id)) && name >= W_PUSH);
    if built && method && types[open_vals[first].type_id].class == C_SLICE { open_vals[first] = settle(open_vals[first]); }
    if built && (name == W_PUSH || name == W_ASSERT || method && n.b >= 0 && name >= W_ALLOC_INDEX && name <= W_ALLOC_REF) {
        if n.b < 0 && (!method || name == W_PUSH) || name == W_PUSH && !method && nodes[n.b].next < 0 { open_vals.resize(first); return wrong(node, str("`", name_text(name), "` needs more arguments")); }
        if !method { let x = expr(n.b, -1); open_vals.push(x); }
        let r = if name >= W_ALLOC_INDEX { allocate(open_vals[first], n.b, name, node) } else if name == W_PUSH { push(open_vals[first], if method { n.b } else { nodes[n.b].next }, node) } else { assertion(if method { n.b } else { nodes[n.b].next }, open_vals[first], node) };
        open_vals.resize(first); here_line = outer_line; noted = outer_noted; if name == W_ASSERT { narrow(if method { nodes[callee].a as i64 } else { n.b as i64 }, true); } return r;
    }
    if built && name == W_APPEND {
        let more: i64 = if method { n.b } else if n.b >= 0 && nodes[n.b].kind == N_NAME { nodes[n.b].next } else { -1 };
        if more >= 0 && nodes[more].kind == N_ARRAY && nodes[more].next < 0 { if !method { let x = expr(n.b, -1); open_vals.push(x); } let t = referred(open_vals[first].type_id); if is_array(t) && has_links(types[t].a) && !is_packed(t) { append_each(open_vals[first], more, node); open_vals.resize(first); here_line = outer_line; noted = outer_noted; return Val { type_id: TY_VOID }; } if !method { open_vals.resize(first); } }
    }
    if built && (name == W_PRINT || name == W_STR || name == W_FORMAT) && n.b >= 0 && (!stays(if method { n.b as i64 } else { nodes[n.b].next as i64 }) || name == W_FORMAT && any_text(if method { n.b as i64 } else { nodes[n.b].next as i64 })) { let r = write_in_turn(name, first, n.b, node, into); open_vals.resize(first); here_line = outer_line; noted = outer_noted; return r; }
    if list >= 0 && !built && (written >= 0 || n.c >= 0) { expect_block(list, written, n.c >= 0); }
    let some = choices.len; if is_nested(v) { add_choices(v, nodes[callee].name); } let many = choices.len > some + 1;
    // With one candidate, the arguments know their types.
    let only: i64 = if list >= 0 && fns[list].next < 0 && !built && name != W_FORMAT && name != W_STR && name != W_PRINT { list } else { -1 };
    let known_types: i32 = if only >= 0 && fns[only].generics < 0 { instance_for(only, first, -1) } else { -1 };
    var a: i64 = n.b;
    while a >= 0 {
        let i = open_vals.len - first;
        let t: i32 = if known_types >= 0 && i < fns[only].param_count { type_lists[instances[known_types].params + 1 + i] } else { -1 };
        let own: i64 = if many { -1 } else if v >= 0 && vars[v].val.kind == V_LAMBDA { lambda_param(vars[v].val.a, i) } else if v >= 0 && vars[v].val.kind == V_CLOSURE { lambda_param(closures[vars[v].val.alias].lambda, i) } else { -1 }; var kept = own >= 0 && is_reference(own) || many && kept_by_any(some, i);
        // A parameter without a type that is given a reference is that reference.
        let given = if nodes[a].kind == N_NAME && v >= 0 && (vars[v].val.kind == V_LAMBDA || vars[v].val.kind == V_CLOSURE) && (many || own < 0 || nodes[own].a < 0) { find_var(nodes[a].name) } else { -1 };
        let as_lent = given >= 0 && vars[given].lent && types[vars[given].val.type_id].flat; if as_lent { kept = true; }
        let hint: i32 = if t >= 0 { if types[t].class == C_REF && !is_link(t) && nodes[a].kind >= N_IF && nodes[a].kind <= N_MATCH { t } else { referred(t) } } else if own >= 0 && nodes[own].a >= 0 && !is_loose_type(nodes[own].a, inner_generics(vars[v].val)) { referred(param_type(vars[v].val, i, own)) } else if built && name == W_RESIZE && i == 2 { types[referred(open_vals[first].type_id)].a }
            else if nodes[a].kind == N_ARRAY && i > 0 && built && name == W_APPEND { let array = referred(open_vals[first].type_id); if is_array(array) { slice_of(types[array].a) } else { -1 } }
            else if (nodes[a].kind == N_ARRAY || nodes[a].kind == N_RECORD) && built && i > 0 && (name == W_SPAWN || name == W_SPAWN + 1) && open_vals[first].kind == V_FUNCTION { array_hint(names[open_vals[first].a].fns, first + 1, i - 1, a, -1) }
            else if (nodes[a].kind == N_ARRAY || nodes[a].kind == N_RECORD) && list >= 0 { array_hint(list, first, i, a, written) } else if written >= 0 && list >= 0 { written_hint(list, written, i, is_branch(a)) } else { -1 };
        if small { let x = convert(expr(a, TY_F32), TY_F32, a); open_vals.push(x); a = nodes[a].next; continue; }
        let lends = list >= 0 && !built && (refers(list, i) || also_refers(list, first, i) && asks_place(a));
        let as_place = (t < 0 && lends || own >= 0 && kept) && is_branch(a);
        let said = unsaid; unsaid = !built && (is_branch(a) || written >= 0 || nodes[a].kind == N_ARRAY);
        var x = first_of(if as_place { chosen(a, place_hint(a, hint, all_refer(list, i))) } else if built && i == 0 && (name == W_TAKE || name == W_REPLACE) { place_of(a) } else { expr(a, hint) }); unsaid = said; if t >= 0 && is_float(t) && is_integer(x.type_id) { context_cast(a, cast_from, t); } if own >= 0 && nodes[own].a < 0 && x.type_id >= 0 && types[x.type_id].root || list >= 0 && !built && x.kind == V_MEMORY && takes_element(list, first, i) { kept = true; } if linear_used && v >= 0 && (x.kind == V_MEMORY || x.kind == V_SLOTS) && x.type_id >= TY_FIRST && types[x.type_id].holds > 0 && (own < 0 || nodes[own].a < 0) { kept = true; }
        if t >= 0 && types[t].class == C_REF && types[types[t].a].flat && types[x.type_id].class != C_REF && nodes[a].kind >= N_IF && nodes[a].kind <= N_MATCH { node_error(a, "a reference to what a block gives is not supported"); }
        let held = x.linear; if t >= 0 { x = argument(x, t, only, i, a); }
        else if !built && !kept && !lends && !is_code(x) { x = if x.kind == V_MEMORY && types[x.type_id].class == C_STRUCT && any_type(list, i) { hold(x, nodes[a].next) } else { settle(x) }; if types[x.type_id].class == C_REF && !quiet(nodes[a].next) && for_variant(list, i, types[x.type_id].a) { x = hold(deref(x, a), nodes[a].next); } }
        let after = nodes[a].next; if t >= 0 && !types[t].flat && types[t].class != C_REF && !is_new(x, room) { x = hold(x, after); } if t < 0 && !kept && (if built { name != W_MOVE_FROM && (i > 0 || name < W_PUSH) } else { !lends }) { x = if !built && x.kind == V_MEMORY && x.type_id != TY_EMPTY && is_array(x.type_id) && !quiet(after) && slices(list, i) { sliced(x, node) } else { hold(x, after) }; }
        if hint < 0 && list >= 0 && !built && x.type_id >= 0 && types[x.type_id].class == C_FIXED && bare_list(a) > 0 { late_lists.push(LateList { open_vals.len, a }); }
        if linear_used { x.linear = held; } x.lent = as_lent; open_vals.push(x); a = nodes[a].next;
    }
    // Without a parameter that calls it, a block is the last argument.
    if n.c >= 0 && list >= 0 && !built && !takes_block(list) { node_error(node, "this function takes no block after the call:", name); }
    if n.c >= 0 && (list >= 0 || v >= 0) { open_vals.push(lambda(n.c)); }
    let given = blocks.len;
    if list >= 0 && !built {
        var from = open_vals.len; while from > first && is_code(open_vals[from - 1]) { from--; }
        from = expect_functions(list, from - first, open_vals.len - first) + first; if takes_block(list) { for i in 0..count_list(written) { let one = passed_function(written, i); if is_code(one) { blocks.push(one); } } } for i in from..open_vals.len { blocks.push(open_vals[i]); } open_vals.resize(from);
    }
    var result = Val {};
    if dead && needed >= 0 { result = number(0); }
    else if many { result = call_choice(some, choices.len, first, want, node, into); }
    else if v >= 0 && (vars[v].val.kind == V_CLOSURE || is_kept(vars[v].val)) { let c = closure_of(vars[v].val, node); result = call_closure(c, first, node, want, into); }
    else if v >= 0 && vars[v].val.kind == V_LAMBDA { result = run_block(vars[v].val, first, want, node, into); }
    else if built { result = builtin(name, first, node, written, want, into); }
    else if list < 0 { no_function(node, name, first); result = number(0); }
    else {
        var x = if known_types >= 0 { known_types } else { choose_with(list, first, written, blocks.len - given) };
        if x >= 0 && known_types < 0 && tied { node_error(node, "several functions fit this call equally well:", name); }
        // A function for each variant goes before one for the whole that needs a number made a fraction.
        if x >= 0 && known_types < 0 && least >= 1200 { for i in first..open_vals.len { if for_variant(list, i - first, referred(open_vals[i].type_id)) { x = -1; break; } } }
        if x >= 0 && least >= 1200 && known_types < 0 && name == W_STR { x = -1; }
        // A number is only printed by a function for exactly its type.
        if x >= 0 && name == W_FORMAT && open_vals.len == first + 2 && fns[instances[x].f].generics < 0 { let to = referred(type_lists[instances[x].params + 2]); let of = referred(open_vals[first + 1].type_id); if is_plain(to) && is_plain(of) && to != of { x = -1; } }
        if x < 0 && (name == W_FORMAT || name == W_STR || name == W_PRINT || name >= W_PUSH && name <= W_LAST_BUILTIN && open_vals.len > first && is_array(referred(open_vals[first].type_id))) { result = builtin(name, first, node, written, want, into); }
        else if x < 0 { argument_room = room; result = dispatch(list, first, written, node, want, blocks.len - given); }
        else {
            if known_types >= 0 && (open_vals.len - first > fns[only].param_count || open_vals.len - first < fns[only].required) { no_match(node, name, first); open_vals.resize(first); here_line = outer_line; noted = outer_noted; return number(0); }
            if method && known_types >= 0 { let r = open_vals[first]; let t = type_lists[instances[x].params + 1]; if t >= 0 { open_vals[first] = argument(r, t, only, 0, node); open_vals[first].linear = r.linear; } }
            if (fns[instances[x].f].flags & FN_DEPRECATED) != 0 { warn_old(instances[x].f, nodes[callee].at); }
            given_blocks = given; argument_room = room;
            result = if (fns[instances[x].f].flags & FN_CORO) != 0 { start_coroutine(x, first, node) } else { call_instance(x, first, node, want, into) };
        }
    }
    if lent.len > loans { if types[result.type_id].class == C_REF { for l in lent[loans..] { if holds_type(l.place.type_id, types[result.type_id].a) { node_error(node, "a reference to a variable that has no place in memory"); break; } } } result = give_back(loans, result, node); }
    late_lists.resize(lists_before); choices.resize(some); blocks.resize(given); open_vals.resize(first); here_line = outer_line; noted = outer_noted; return result;
}
// Text of values that can change each other: each is written before the next
// one is made.
recursive fn write_in_turn(name: i32, first: i64, arguments: i64, node: i64, into: Val) -> Val {
    var a = arguments; var out = Val {}; let t = grow_of(TY_U8);
    if name == W_FORMAT { if open_vals.len == first { let place = expr(a, -1); open_vals.push(place); a = nodes[a].next; } out = text_of(open_vals[first], node); }
    else { out = if name == W_STR && into.kind == V_MEMORY && into.type_id == t { into } else { room_for(t) }; if name == W_STR && open_vals.len > first { write_value(out, open_vals[first], true, node); } }
    while a >= 0 && !dead { let x = first_of(expr(a, -1)); if !dead { write_value(out, x, true, node); } a = nodes[a].next; }
    if name == W_PRINT && !dead { write_bytes(Val {}, out, node); put_effect(O_CALL, 0, 0, 0, 0, H_BASE + 6); }
    return if name == W_STR { out } else { Val { type_id: TY_VOID } };
}
// Functions for the variants of an enum: which one runs depends on its value.
recursive fn dispatch(list: i32, first: i64, written: i64, node: i64, want: i32, given: i64) -> Val {
    var i = first; while i < open_vals.len && types[referred(open_vals[i].type_id)].class != C_ENUM { i++; }
    if i == open_vals.len { no_match(node, fns[list].name, first); return number(0); }
    let v = deref(open_vals[i], node); let t = types[v.type_id]; let tag = settle(if t.flat { v } else { memory(tag_type(v.type_id), v.a, v.offset, ALIAS_ELEMENT + TY_U8) }); var join = Join { level: level() }; let out = open_label(O_BLOCK);
    let count = open_vals.len - first; let from = given_blocks; let missing = errors; let room = argument_room;
    for k in t.fields..t.fields + t.field_count {
        if dead || errors != missing { break; } if is_const(leaf(tag, 0)) && const_value(leaf(tag, 0)) != variants[k].tag { continue; }
        let next = open_label(O_BLOCK); if k + 1 < t.fields + t.field_count { jump_if(next, binary(I_EQ, leaf(tag, 0), const32(variants[k].tag)), false); }
        let top = open_vals.len; for j in 0..count { open_vals.push(open_vals[first + j]); }
        let one = variant_type(v.type_id, k); open_vals[top + i - first] = if v.kind == V_MEMORY { inside(v, one) } else { as_type(Val { kind: V_LEAVES, a: 0 }, one) };
        given_blocks = from; let x = choose_with(list, top, written, given); given_blocks = from; argument_room = room;
        let r = if x < 0 { dispatch(list, top, written, node, want, given) } else { call_instance(x, top, node, want, Val {}) };
        arrive(join, r, want, node); jump(out); open_vals.resize(top); close_label(next);
    }
    close_label(out); return joined(join);
}
// The type that one of the functions wants for a list written as an argument.
// The type of a parameter that the call names: `max<f32>(a, b)`.
fn written_hint(list: i32, written: i64, i: i64, empty: bool) -> i32 {
    var f = list;
    while f >= 0 {
        let p = param_node(f, i); var g: i64 = fns[f].generics; var w = written;
        while g >= 0 && w >= 0 { if p >= 0 && nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TNAME && nodes[nodes[p].a].name == nodes[g].name { let t = type_of(w); return if is_plain(t) || empty { t } else { -1 }; } g = nodes[g].next; w = nodes[w].next; }
        f = fns[f].next;
    }
    return -1;
}
// Which of several places a block gives, not a copy of it.
fn is_branch(node: i64) -> bool { let kind = nodes[node].kind; return kind == N_IF || kind == N_BLOCK || kind == N_MATCH; }
fn place_hint(node: i64, hint: i32, always: bool) -> i32 { placing = true; let t = if hint >= 0 { hint } else { foreseen(node) }; placing = false; return if t >= 0 && (always && types[t].class != C_REF || !types[t].flat) { reference_to(t, false) } else { hint }; }
fn array_hint(list: i32, first: i64, i: i64, node: i64, written: i64) -> i32 {
    var f = list; var other: i32 = -1; let own = if nodes[node].kind == N_ARRAY { foreseen(nodes[node].b) } else { -1 };
    while f >= 0 {
        if i < fns[f].param_count {
            let x = if fns[f].generics < 0 { instance_for(f, first, -1) } else { -1 }; let t = if x >= 0 { type_lists[instances[x].params + 1 + i] } else if fns[f].generics >= 0 { bound_type(f, first, i, node, written) } else { -1 };
            var fits = t >= 0 && (is_array(referred(t)) || nodes[node].kind == N_RECORD && types[referred(t)].class == C_STRUCT);
            if fits && x >= 0 && fns[list].next >= 0 { for k in 0..i { if fitness(open_vals[first + k], type_lists[instances[x].params + 1 + k]) < 0 { fits = false; } } }
            // Numbers without a type are an i64 or f64 where a function takes those.
            if fits { let one = referred(t); let e = types[one].a; if own >= 0 && is_plain(own) && is_array(one) && is_plain(e) && (own == TY_BOOL) != (e == TY_BOOL) { f = fns[f].next; continue; } if own >= -1 || fns[list].next < 0 || !is_array(one) || e == (if own == -4 { TY_F64 } else { TY_I64 }) { return one; } if other < 0 { other = one; } }
        }
        f = fns[f].next;
    }
    return other;
}
// The type that the arguments so far give to parameter i, or -1.
fn all_refer(list: i32, i: i64) -> bool {
    var f = list; while f >= 0 { let p = param_node(f, i); if p >= 0 && !is_reference(p) { return false; } f = fns[f].next; } return true;
}
fn bound_type(f: i64, first: i64, i: i64, node: i64, written: i64) -> i32 {
    let whole: i64 = nodes[param_node(f, i)].a; var g: i64 = fns[f].generics; var own = whole >= 0; while g >= 0 && own { own = !mentions(whole, nodes[g].name); g = nodes[g].next; }
    if own { let outer = here; here = fns[f].space; let t = type_of(whole); here = outer; return t; }
    let from = work.len; g = fns[f].generics; var w = written; while g >= 0 { let t = if w >= 0 && !is_code(passed_function(w, 0)) { type_of(w) } else { -1 }; work.push(t); if w >= 0 { w = nodes[w].next; } g = nodes[g].next; }
    var p: i64 = fns[f].params; for k in first..open_vals.len { if nodes[p].a >= 0 && !is_code(open_vals[k]) && open_vals[k].type_id != TY_NULL && !open_vals[k].flex { unify(nodes[p].a, open_vals[k].type_id, fns[f].generics, from); } p = nodes[p].next; }
    var t = nodes[p].a; var array = false; if t >= 0 && nodes[t].kind == N_TREF { t = nodes[t].a; } if t >= 0 && nodes[t].kind == N_TARRAY { t = nodes[t].a; array = true; }
    var found: i32 = -1; if t >= 0 && nodes[t].kind == N_TNAME { var k = from; g = fns[f].generics; while g >= 0 { if nodes[g].name == nodes[t].name { found = work[k]; var q: i64 = nodes[p].next; var x: i64 = nodes[node].next; while found < 0 && q >= 0 && x >= 0 { if nodes[q].a >= 0 && nodes[nodes[q].a].kind == N_TNAME && nodes[nodes[q].a].name == nodes[t].name { found = foreseen(x); } q = nodes[q].next; x = nodes[x].next; } } g = nodes[g].next; k++; } }
    work.resize(from); return if array && found >= 0 { slice_of(found) } else { found };
}
var blocks: Val[>..] = [];         // that open calls have been given
var given_blocks: i64 = 0;         // where those of the call that is being made start
// Of the functions among the last arguments, from `from` on, those that a
// function has no parameters for stand for its last type parameters. Returns
// how many arguments are left.
fn expect_functions(list: i32, from: i64, count: i64) -> i64 {
    var f = list; var left = count;
    while f >= 0 {
        let many = count_list(fns[f].generics); let start = max(from, fns[f].required as i64); let extra = count - start;
        if extra > 0 && fns[f].loose_param >= 0 && extra <= many - fns[f].loose_param { if block_param_of(f) < 0 || block_param_of(f) > many - extra { set_block_param(f, (many - extra) as i32); } left = min(left, start); }
        else if block_param_of(f) >= 0 && count > from { left = min(left, if extra > 1 && extra <= many - block_param_of(f) { start } else { count - 1 }); }
        f = fns[f].next;
    }
    return left;
}
// A type parameter that no parameter mentions stands for a block once a call
// gives one, also where the function only hands it on. Written types come first.
fn expect_block(list: i32, written: i64, given: bool) {
    var f = list;
    while f >= 0 {
        if block_param_of(f) < 0 && fns[f].loose_param >= 0 {
            var k = fns[f].loose_param; while position_of(written, k) >= 0 && !is_code(passed_function(written, k)) { k++; }
            if k < count_list(fns[f].generics) && (given || position_of(written, k) >= 0) { set_block_param(f, k); }
        }
        f = fns[f].next;
    }
}
fn takes_block(list: i32) -> bool { var f = list; while f >= 0 { if block_param_of(f) >= 0 { return true; } f = fns[f].next; } return false; }
fn position_of(first: i64, k: i64) -> i64 { var a = first; for i in 0..k { if a >= 0 { a = nodes[a].next; } } return a; }
fn passed_function(written: i64, position: i64) -> Val {
    var a = written; for i in 0..position { if a >= 0 { a = nodes[a].next; } }
    if a < 0 || nodes[a].kind != N_TNAME { return Val {}; } let v = find_var(nodes[a].name); if v >= 0 { return vars[v].val; }
    let list = if find_global(nodes[a].name) < 0 { find_functions(nodes[a].name) } else { -1 }; return if list >= 0 { Val { kind: V_FUNCTION, a: fns[list].name } } else { Val {} };
}
recursive fn call_named(name: i32, first: i64, node: i64) -> Val {
    let x = choose_function(names[name].fns, first, -1); if x < 0 { no_match(node, name, first); return number(0); }
    return call_instance(x, first, node, -1, Val {});
}
fn gives_back(results: i32, t: i32) -> bool { if results >= 0 { for i in 1..type_lists[results] + 1 { let r = type_lists[results + i]; if types[r].class == C_REF && alike(types[r].a, types[t].a) { return true; } } } return false; }
// Whether argument i of any function that can be meant belongs to a type parameter that an
// argument before it has made a reference, as in `pick(first(a), b)`. Then it lends its place.
fn also_refers(list: i32, first: i64, i: i64) -> bool {
    var f = list; var any = false;
    while f >= 0 {
        if fns[f].param_count > i {
            let t: i64 = nodes[param_node(f, i)].a; if t < 0 || nodes[t].kind != N_TNAME || !is_generic(f, nodes[t].name) { return false; } var found = false;
            for k in i { let o: i64 = nodes[param_node(f, k)].a; if o >= 0 && nodes[o].kind == N_TNAME && nodes[o].name == nodes[t].name { let r = types[open_vals[first + k].type_id]; found = r.class == C_REF && !r.optional && types[r.a].flat; break; } }
            if !found { return false; } any = true;
        }
        f = fns[f].next;
    }
    return any;
}
fn is_generic(f: i64, name: i32) -> bool { var g: i64 = fns[f].generics; while g >= 0 { if nodes[g].name == name { return true; } g = nodes[g].next; } return false; }
// A variable without a place in memory gets one, and the function starts again.
fn asks_place(node: i64) -> bool {
    var root = node; while nodes[root].kind == N_MEMBER || nodes[root].kind == N_INDEX { root = nodes[root].a; } if nodes[root].kind != N_NAME || dead { return true; } let v = find_var(nodes[root].name); if v < 0 { return true; }
    let held = vars[v].val; if held.kind != V_VALUE && held.kind != V_LEAVES && held.kind != V_SLOTS || types[held.type_id].class == C_REF || types[held.type_id].class == C_SLICE || held.type_id == TY_NULL { return true; }
    for a in asked { if a == vars[v].name { return true; } } asked.push(vars[v].name); if needed < 0 { needed = AGAIN; } put_effect(O_UNREACHABLE); dead = true; return true;
}
// An argument as its parameter takes it. In a copy of the body, a reference
// parameter just is the place, without an address.
// What can be given back has to be somewhere that is still there behind the copy.
fn argument(v: Val, t: i32, f: i64, i: i64, node: i64, results: i32 = -1) -> Val {
    if types[t].class == C_REF && !types[t].optional && i < 31 && !gives_back(results, t) && (memory_params(f) >> i & 1) == 0 && expands(f) {
        if !types[t].fixed && v.kind == V_VALUE && v.alias > 0 && !dead && alike(v.type_id, types[t].a) { return deref(convert(v, t, node), node); }
        var d = deref(v, node); if !alike(d.type_id, types[t].a) { return deref(convert(v, t, node), node); }
        if types[t].fixed { d.fixed = 1; } return d;
    }
    if types[t].class == C_REF && !is_link(t) {
        let d = if types[v.type_id].class == C_REF { v } else { deref(v, node) }; if d.kind == V_SLOTS && alike(d.type_id, types[t].a) { if ask_place(d.a) { return value_of(t, const64(0)); } let place = room_for(d.type_id); fill(place, d, node, true); return leads(if types[d.type_id].class == C_SLICE && reaches(d) == 1 { deepened(t) } else { t }, address_of(place), whence(place)); }
    }
    if !types[t].flat && (v.kind == V_MEMORY && alike(v.type_id, t)) { return v; }
    return convert(v, t, node);
}
var argument_room: i64 = 0;        // the top of the frame before the arguments of the call that is made
// Whether this argument is a value of its own in the function. Without a type
// for the parameter, arrays that grow are passed as they are.
fn by_value(t: i32, v: Val) -> bool {
    if t >= 0 { return !types[t].flat && types[t].class != C_REF && alike(v.type_id, t); }
    return v.kind == V_MEMORY && types[v.type_id].class != C_REF && !types[v.type_id].flat && !types[v.type_id].owner;
}
recursive fn call_instance(x: i32, first: i64, node: i64, want: i32, into: Val) -> Val {
    let f: i64 = instances[x].f; let count = open_vals.len - first; let params = instances[x].params; let block_from = given_blocks; let room = argument_room; argument_room = 0;
    if linear_used { for i in 0..min(count, fns[f].param_count as i64) { let v = open_vals[first + i]; if is_code(v) { continue; } let t = type_lists[params + 1 + i]; if takes_linear(param_node(f, i), t) { let own = handed(v, t, node); open_vals[first + i] = own; } else { open_vals[first + i].linear = 0; } } }
    // Arguments that were not converted yet, and defaults.
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; if t >= 0 && late_lists.len > 0 && i < count && list_at(first + i) >= 0 && !alike(innermost(open_vals[first + i].type_id), innermost(referred(t))) { let again = expr(list_at(first + i), referred(t)); open_vals[first + i] = again; }
        if i >= count {
            let p = param_node(f, i); let at = enter_text(fns[f].space); let outer_default = defaults_of; let outer_frame = default_frame; defaults_of = f; default_frame = frame; let names_from = vars.len; let outer_asked = asked_at; if asked_at < 0 { asked_at = node; } declare_bound(f, instances[x].bound);
            let d = if t >= 0 { convert(expr(nodes[p].b, t), t, node) } else { settle(expr(nodes[p].b, -1)) }; leave_scope(names_from); open_vals.push(d); asked_at = outer_asked; defaults_of = outer_default; default_frame = outer_frame; leave_type(at);
        } else if t >= 0 && !(alike(open_vals[first + i].type_id, t) || types[t].class == C_REF && !types[t].fixed && alike(open_vals[first + i].type_id, types[t].a) && expands(f) && is_reference(param_node(f, i)) && (memory_params(f) >> i & 1) == 0) {
            let d = argument(open_vals[first + i], t, f, i, node, instances[x].results); open_vals[first + i] = d;
        } else if t >= 0 && types[t].base != t && open_vals[first + i].type_id != t && alike(open_vals[first + i].type_id, t) { open_vals[first + i].type_id = number_type(t); }
        if index_used && t >= 0 { agrees(open_vals[first + i], t, node); if types[t].class == C_PLAIN { open_vals[first + i].index = types[t].index; } }
        if t >= 0 && types[t].flat && types[t].class == C_STRUCT && open_vals[first + i].kind == V_MEMORY { let own = settle(open_vals[first + i]); open_vals[first + i] = own; }
        if i < 31 && by_value(t, open_vals[first + i]) && (fns[f].flags & FN_EXTERN) == 0 {
            // By value: a copy, if somebody could tell.
            let v = open_vals[first + i]; if !is_new(v, room) && ((changed_params(f) >> i & 1) != 0 || !is_steady(v)) { let own = copy_of(v, node); open_vals[first + i] = own; }
        }
    }
    var r = call_ready(x, first, node, into, block_from); let results = instances[x].results; if !linear_used || results < 0 || dead { return r; }
    if r.kind == V_MANY { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; if gives_linear(f, i, t) { let one = fresh(multi[r.a + i], t); multi[r.a + i] = one; } } }
    else if type_lists[results] == 1 && gives_linear(f, 0, type_lists[results + 1]) { r = fresh(r, type_lists[results + 1]); }
    return r;
}
// Whether a parameter takes a value that has to be given away.
fn takes_linear(p: i64, t: i32) -> bool { return p >= 0 && is_marked(nodes[p].a) || is_linear(t); }
// The parameter that was just made holds it from here on.
fn param_holds(p: i64, t: i32, v: Val, node: i64) {
    if !linear_used || dead || is_code(v) || !takes_linear(p, t) { return; } let id = new_linear(if trusted_here() { L_CLAIM } else { L_VAR }, nodes[p].name, t); let nothing = is_nothing(v); for k in 0..part_count(t) { note_linear(if nothing { X_EMPTY } else { X_HOLD }, id + k); } is_owner(id);
}
recursive fn call_ready(x: i32, first: i64, node: i64, into: Val, block_from: i64) -> Val {
    let f: i64 = instances[x].f; let special = intrinsic(f, first, node); if special.kind != V_NONE { return special; }
    if expands(f) { given_blocks = block_from; return expand(x, first, node, into); }
    if block_param_of(f) >= 0 && blocks.len > block_from { return call_made(with_functions(with_blocks(x, block_from, node), first, node), first, node, into); }
    return call_made(with_functions(x, first, node), first, node, into);
}
recursive fn call_made(x: i32, first: i64, node: i64, into: Val) -> Val {
    let f: i64 = instances[x].f; leaves_through = far_names.len > 0 && (fns[f].flags & FN_EXTERN) == 0 && (far_everywhere || envs.len > env_first || fns[f].closure >= 0 || sources[source_of(fns[f].body_at)].library);
    if envs.len == env_first && !leaves_through { return call_function(x, first, node, into); }
    if leaves_through && !dead { var caught: i32 = 0; for name, i in far_names { if i < 31 && who_catches(name) >= 0 { caught |= 1 << i as i32; } } if caught != 0 { note_quiet(X_CAUGHT, caught); } }
    let r = call_function(x, first, node, into); after_call();
    // What is deferred makes calls of its own.
    let first_env = env_first; let first_making = making_first; env_first = envs.len; making_first = makings.len; check_exits(first_env, env_first, first_making, making_first, node);
    env_first = first_env; making_first = first_making; envs.resize(env_first); env_ids.resize(env_first); makings.resize(making_first); called = x; called_end = ops.len;
    if instances[x].never && !dead { put_effect(O_UNREACHABLE); dead = true; return Val {}; } return r;
}
// Arguments that may only be read, for parameters that don't say so. Whether
// the function writes through them is known when it is made.
struct Asked { instance: i32, leaf: i32, at: i32, line: i32, given: i64 = 0 }
var read_args: i64 = 0;            // leaves of the arguments of that call that lead to what can only be read
// What is outside may write where it can.
fn only_writable(x: i32, first: i64, node: i64) {
    for i in 0..fns[instances[x].f].param_count { let t = type_lists[instances[x].params + 1 + i]; if t < 0 { node_error(node, "a function outside can't get a block"); continue; } let c = types[t].class; if c != C_REF && c != C_SLICE || types[t].fixed { continue; } let how = reaches(open_vals[first + i]); if how >= BY_PARAM { writable(how, node); } if how == 1 { node_error(node, "this function may write to what it gets, so it can't get what can only be read. If it doesn't, its parameter can be `const`"); } }
}
fn ask_writes(x: i32, first: i64, node: i64) {
    var k = 0; read_args = 0;
    for i in 0..fns[instances[x].f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; if t < 0 { continue; } let c = types[t].class;
        if (c == C_REF || c == C_SLICE) && k < 60 && reaches(open_vals[first + i]) == 1 { read_args |= 1 << k; }
        if (c == C_REF || c == C_SLICE) && !types[t].fixed && (reaches(open_vals[first + i]) == 1 || deep(open_vals[first + i].type_id) && !deep(t)) && !dead { lock(); asks.push(Asked { x, k as i32, nodes[node].at, nodes[node].line }); unlock(); }
        k += if t < 0 { 0 } else if by_leaves(t) { leaf_count(t) } else { 1 };
    }
}
// Whether the function or one that it calls writes through its leaf k.
var seen_asks: i64[>..] = [];
recursive fn writes_through(x: i32, k: i32) -> bool {
    if k >= 60 { return false; } if (traced[x].writes >> (k as i64) & 1) != 0 { return true; } let one = x as i64 << 32 | k; for s in seen_asks { if s == one { return false; } } seen_asks.push(one);
    for i in traced[x].first..traced[x].end {
        let e = trace[i]; if e.kind != X_CALL { continue; }
        for a in 0..e.c { var from = trace_args[e.b + a]; while from > 0 && trace[from].kind >= X_PART && trace[from].kind <= X_ELEMENT { from = trace[from].a; } if from > 0 && trace[from].kind == X_PARAM && trace[from].a == k && writes_through(e.a, a) { return true; } }
    }
    return false;
}
// The text of a function with a result ends, which is right if its last call never comes back.
// The bytes of a reference mean nothing elsewhere.
fn no_references(t: i32, node: i64) { if t >= 0 && (keeps_refs(t) || in_pool(t)) { node_error(node, "elements with references can't be bytes"); } if coroutines && holds_frame(t) { node_error(node, "the frame of a coroutine can't be made from bytes"); } }
// What comes from outside is looked at before it counts as values of the type:
// bools, tags, lengths, and where distances lead.
recursive fn wants_look(t: i32) -> bool {
    let c = types[t]; if t < TY_FIRST { return t == TY_BOOL; } if c.index > 0 { return true; } if c.class == C_FIXED { return wants_look(c.a); } if c.class != C_STRUCT { return true; }
    for f in c.fields..c.fields + c.field_count { if wants_look(fields[f].type_id) { return true; } } return false;
}
fn made_or_not(out: Val, ok: i32) -> Val {
    let empty = open_label(O_BLOCK); jump_if(empty, ok, true); set_length(out, const64(0)); close_label(empty);
    multi.push(out); multi.push(value_of(TY_BOOL, ok)); return Val { kind: V_MANY, a: multi.len as i32 - 2, offset: 2 };
}
struct Image { base: i32, bytes: i32, of: i32, bad: i32 }
recursive fn look_at(v: Val, m: Image&, node: i64) {
    let t = v.type_id; let c = types[t]; if v.index > 0 { let i = convert_number(leaf(v, 0), t, TY_I64); let len = view_of(indexed(v.index, node), node).len; jump_if(m.bad, if (v.index & 1) != 0 { binary(L_LTU, len, i) } else { lnot(binary(L_LTU, i, len)) }, true); return; } if t >= 0 && !wants_look(t) { return; }
    if t == TY_BOOL { jump_if(m.bad, binary(L_LTU, const64(1), widened(load(v.a, v.offset, TY_U8, v.alias), TY_U8, TY_I64)), true); return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { look_at(field_of(v, f), m, node); } return; }
    if c.class == C_FIXED && c.count <= 8 { for i in 0..c.count { look_at(item_of(v, i), m, node); } return; }
    if c.class == C_FIXED || c.class == C_LIMITED && !c.owner {
        let w = view_of(v, node); if c.class == C_LIMITED { jump_if(m.bad, binary(L_LTU, const64(c.count), w.len), true); if !wants_look(c.a) { return; } } look_at_each(w, m, node); return;
    }
    if is_link(t) && c.def < 0 {
        let target = read_link(v, node); let past = open_label(O_BLOCK); if c.optional { jump_if(past, unary(L_EQZ, target), true); }
        let at = binary(L_SUB, target, m.base); jump_if(m.bad, lnot(binary(L_LTU, at, m.bytes)), true); let size = types[m.of].size; let first = strings.len; for i in 0..size { strings.push(0); } find_places(m.of, 0, c.a, first, node);
        let map = strings.len; for i in first..map { let b = strings[i]; strings.push(b); } let places = text_address(map, size); let rest = arithmetic(T_MOD, TY_I64, at, const64(size), node);
        jump_if(m.bad, unary(I_EQZ, load(binary(L_ADD, const64(places), rest), 0, TY_U8, ALIAS_ANY)), true); close_label(past); return;
    }
    if c.class == C_ENUM && !c.owner {
        let tag = tag_of(v); if c.flat { var plain = true; for k in 0..c.field_count { if variants[c.fields + k].tag != k { plain = false; } } if plain { jump_if(m.bad, binary(L_LTU, const64(c.field_count - 1), widened(tag, tag_type(t), TY_I64)), true); return; } }
        let done = open_label(O_BLOCK);
        for k in c.fields..c.fields + c.field_count { let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[k].tag)), false); if variants[k].payload >= 0 { look_at(inside(v, variants[k].payload), m, node); } jump(done); close_label(next); }
        jump(m.bad); close_label(done); return;
    }
    node_error(node, "such elements can't be made from bytes here");
}
recursive fn look_at_each(w: View, m: Image&, node: i64) {
    let i = new_slot(TY_I64); set_slot(i, const64(0)); let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop();
    let at = get_slot(i); jump_if(out, binary(L_LTS, at, w.len), false); look_at(element(w, at), m, node); set_slot(i, add64(at, 1)); close_loop(again); close_label(out);
}
// Marks where in an element a value of type `a` begins.
recursive fn find_places(t: i32, at: i64, a: i32, first: i64, node: i64) {
    if alike(t, a) { strings[first + at] = 1; } let c = types[t]; if t < TY_FIRST || is_link(t) { return; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { find_places(fields[f].type_id, at + fields[f].offset, a, first, node); } }
    else if c.class == C_FIXED { for i in 0..c.count { find_places(c.a, at + i * types[c.a].size, a, first, node); } }
    else if can_hold(t, a) { node_error(node, "where the distances of such elements lead can't be known from bytes"); }
}
recursive fn in_pool(t: i32) -> bool { let c = types[t]; if is_link(t) { return c.def >= 0; } if !has_links(t) { return false; } if c.class != C_STRUCT { return c.a >= 0 && in_pool(c.a); } for f in c.fields..c.fields + c.field_count { if in_pool(fields[f].type_id) { return true; } } return false; }
var called: i32 = -1; var called_end: i64 = 0;      // the last call that looks who left, and where that ends
fn last_called() -> i32 {
    var last = ops.len - 1; while last > 0 && (called < 0 || last >= called_end) && !is_effect(ops[last].code) { last--; }
    return if called >= 0 && last < called_end { called } else if ops[last].code == O_CALL { ops[last].imm as i32 } else { -1 };
}
fn no_result(f: i64) {
    if dead || needed >= 0 { return; } let last = last_called();
    if last < 0 || fns[instances[last].f].results >= 0 { node_error(bodies[f].node, "the end of this function gives no result"); return; }
    lock(); asks.push(Asked { last, -1, nodes[bodies[f].node].at, nodes[bodies[f].node].line }); unlock();
}
recursive fn never_ends(x: i32, depth: i64) -> bool { return traced[x].never == 1 || traced[x].never > 1 && depth < 30 && never_ends(traced[x].never - 2, depth + 1); }
// Whether a type that is no part of the element has a distance to one.
fn is_link_to(l: i32, t: i32) -> bool { return l >= 0 && is_link(l) && types[l].a == t; }
recursive fn has_part(t: i32, part: i32) -> bool {
    if t == part { return true; } let c = types[t]; if c.class >= C_FIXED && c.class <= C_LIMITED { return has_part(c.a, part); }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if fields[f].type_id >= 0 && has_part(fields[f].type_id, part) { return true; } } }
    if c.class == C_ENUM { for v in c.fields..c.fields + c.field_count { if variants[v].payload >= 0 && has_part(variants[v].payload, part) { return true; } } } return false;
}
fn links_from_outside(t: i32) -> bool {
    for i in TY_FIRST..types.len as i32 { let c = types[i]; var has = (c.class == C_FIXED || c.class == C_GROW || c.class == C_LIMITED) && is_link_to(c.a, t);
        if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if is_link_to(fields[f].type_id, t) { has = true; } } } if has && !has_part(t, i) { return true; } }
    for g in globals { if g.address != 0 && is_link_to(g.resolved, t) { return true; } } return false;
}
fn answer_asks() { for a in asks { seen_asks.clear(); if a.instance < 0 { if links_from_outside(a.leaf) { error_at(a.at, "its elements have different sizes and something outside of it can have a distance to one, which would then lead to the middle of a new one"); } continue; } if a.leaf < -1 { if gives_const(a.instance, -2 - a.leaf, a.given, 0) { error_at(a.at, "this can only be read: the function that gave it says so"); } continue; } if a.leaf < 0 { if !never_ends(a.instance, 0) { error_at(a.at, "the end of this function gives no result"); } continue; } if writes_through(a.instance, a.leaf) { error_at(a.at, "this can only be read, but the function writes to it"); } } }
// Whether a function of the standard library in another language only gets numbers, so it can't change arrays.
fn only_numbers(f: i64, params: i32) -> bool { if (fns[f].flags & FN_LIBRARY) == 0 { return false; } for t in type_lists[params + 1..params + 1 + type_lists[params]] { if t < 0 || !is_plain(t) { return false; } } return true; }
// A function of the standard library is told which line calls it, if it may have to
// name one. A block that it runs puts back what it finds.
recursive fn call_function(x: i32, first: i64, node: i64, into: Val) -> Val {
    let f: i64 = instances[x].f; let site = frames[frame].site; if dead || site == 0 || (fns[f].flags & (FN_LIBRARY | FN_EXTERN)) != FN_LIBRARY || fns[f].space == prelude_space { return call_as_it_is(x, first, node, into); }
    let before = if site < 0 && fns[frames[0].f].closure >= 0 { put_effect(O_CALL, W32, 0, 0, 1, H_SITE) } else { -1 }; set_site(const32(line_of(node)));
    let result = call_as_it_is(x, first, node, into); if before >= 0 && !dead { set_site(before); } return result;
}
fn set_site(line: i32) { op_args.push(line); put_effect(O_CALL, 0, op_args.len as i32 - 1, 1, 0, H_SITE); }
fn alike_results(results: i32) -> bool { let own = frames[0].results; if own < 0 || type_lists[own] != type_lists[results] { return false; } for i in 1..type_lists[own] + 1 { if type_lists[own + i] != type_lists[results + i] { return false; } } return true; }
recursive fn call_as_it_is(x: i32, first: i64, node: i64, into: Val) -> Val {
    let f: i64 = instances[x].f; let params = instances[x].params;
    if (fns[f].flags & FN_EXTERN) == 0 { request(x); note_reach(-1 - x); } else if (fns[f].flags & FN_ONE_THREAD) != 0 { note_reach(NOT_HERE + nodes[node].at); }
    // The arguments, leaf by leaf; what is held in memory by its address.
    given_from.clear(); let from = work.len; let results = instances[x].results; let result_count: i64 = if results >= 0 { type_lists[results] } else { 0 }; var made = 0;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; let v = open_vals[first + i];
        if t < 0 { continue; } if by_leaves(t) { for k in 0..leaf_count(t) { let l = leaf(v, k); work.push(l); let from = leaf_from(v, k); given_from.push(from); } }
        else { var place = v; if v.kind != V_MEMORY { place = room_for(t); fill(place, v, node, true); } work.push(address_of(place)); given_from.push(whence(place)); }
    }
    for k in env_first..envs.len { work.push(envs[k]); given_from.push(0); }
    if (fns[f].flags & FN_EXTERN) == 0 { ask_writes(x, first, node); } else if (fns[f].flags & FN_LIBRARY) == 0 { only_writable(x, first, node); }
    // Then where to put results that go to memory.
    let out = multi.len; let forwards = forwarded == node && forwarded_in == frame && result_count > 1 && alike_results(results); var hidden = params_at;
    for i in 0..result_count {
        let t = type_lists[results + 1 + i];
        if types[t].flat { made += leaf_count(t); if result_count > 1 { multi.push(Val {}); } }
        else {
            let reuse = i == 0 && into.kind == V_MEMORY && alike(into.type_id, t); let place = if reuse { into } else if forwards { let p = memory(t, hidden, 0, ALIAS_ELEMENT + plain_class(t), note_param(hidden, t)); hidden++; p } else { room_for(t) };
            work.push(address_of(place)); given_from.push(whence(place)); multi.push(place); if !reuse && !forwards { note_unnamed(place); }
        }
    }
    let arguments = op_args.len; op_args.append(work[from..]); let total = work.len - from; work.resize(from);
    let code: i64 = if (fns[f].flags & FN_EXTERN) != 0 { -1 - import_of(f, x) } else { x };
    let kind = if made == 1 { machine(result_type(results)) } else { 0 };
    let id = put_effect(O_CALL, kind, arguments as i32, total as i32, made as i32, code);
    if code >= 0 && ((fns[f].flags | fns[instances[maker].f].flags) & FN_RECURSIVE) != 0 { held_calls.push(HeldCall { id, stack_top }); } let noted_call = if code < 0 { 0 } else { let id = note_list(X_CALL, x); if free_depth > 0 && id > 0 { trace[id].d = 1; } id };
    if code >= 0 || !only_numbers(f, params) { let from = steady_lengths.len; if free_depth > 0 { hold_lengths(); } forget_memory(); if free_depth > 0 { give_lengths(from); } } if known_spots.len > 0 { may_fill(x); }
    if result_count == 0 { return Val { type_id: TY_VOID }; }
    var at = 0;
    if result_count == 1 {
        let t = type_lists[results + 1]; if !types[t].flat { return multi[out]; }
        return as_given(results_from(id, t, at, made, noted_call), x, 0);
    }
    for i in 0..result_count { let t = type_lists[results + 1 + i]; if types[t].flat { multi[out + i] = as_given(results_from(id, t, at, made, noted_call), x, i as i32); at += leaf_count(t); } }
    return Val { kind: V_MANY, a: out as i32, offset: result_count };
}
fn as_given(v: Val, x: i32, k: i32) -> Val {
    let t: const Type& = types[v.type_id]; if t.fixed || t.class != C_REF && t.class != C_SLICE || (fns[instances[x].f].flags & FN_EXTERN) != 0 || from_calls.len > 120 || dead { return v; }
    var r = v; r.fixed = BY_RESULT + from_calls.len as u8; from_calls.push(FromCall { x, k, read_args }); return r;
}
// The type of the only leaf among the results.
fn result_type(results: i32) -> i32 { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; if types[t].flat && leaf_count(t) > 0 { return leaf_type(t, 0); } } return TY_VOID; }
fn results_from(id: i32, t: i32, at: i64, made: i64, call: i32) -> Val {
    let start = parts.len;
    for k in 0..leaf_count(t) { let l = if made == 1 || dead { id } else { put(O_RESULT, machine(leaf_type(t, k)), id, -1, -1, at + k) }; let to = leaves[types[t].leaves + k].to; parts.push(Part { l, if to < 0 || call == 0 { 0 } else { fact(X_RESULT, call, 0, (at + k) as i32, to) } }); }
    if leaf_count(t) == 1 && types[t].class != C_STRUCT { return leads(t, parts[start].op, parts[start].from); }
    return Val { kind: V_LEAVES, type_id: t, a: start as i32 };
}
fn by_leaves(t: i32) -> bool { return types[t].flat && (types[t].class != C_STRUCT || types[t].leaf_count <= 4); }

var own_queue: i32[>..] = []; var own_next: i64 = 0;       // closures, and functions that get some, whose text only this process has
fn request(x: i32) {
    if instances[x].symbol >= 0 { return; } note_asked(x); lock(); if instances[x].symbol < 0 { instances[x].symbol = made.len as i32; made.push(Made { instance: x }); if env_count(x) > 0 { own_queue.push(x); } else { queue.push(x); } } unlock();
}
// The next function to make, or -1. Who finds none waits until the others find none.
fn next_function() -> i32 {
    if own_next < own_queue.len { own_next++; return own_queue[own_next - 1]; } var idle = false;
    loop {
        lock(); if all.next_job < queue.len { let x = queue[all.next_job]; all.next_job++; if idle { all.busy++; } unlock(); return x; }
        if !idle { all.busy--; idle = true; } let over = all.busy == 0; unlock(); if over { return -1; } wait_a_little();
    }
}
struct Visit { first_fn: i64, order: i64 = -1 }    // of a file
var visits: Visit[>..] = []; var visited: i64 = 0;
fn listing(f: i64) -> i64 { var s = 0; for v, i in visits { if v.first_fn <= f { s = i; } } return visits[s].order << 32 | f; }
// Each function that the program declares is an import of its own. Two can have
// one name, with other types or from another library.
struct HostImport { name: i32, instance: i32 }
// Another language gets numbers and places, and gives at most one number back.
fn check_import(f: i64, x: i32) {
    if to_c { return; }
    for i in 0..fns[f].param_count { let own = type_lists[instances[x].params + 1 + i]; if own < 0 { continue; } let c = types[own].class; if c != C_PLAIN && c != C_REF && c != C_SLICE { let name = name_text(fns[f].name); var s = str("a function of another language gets numbers, references and slices only: `", name, "` parameter `", name_text(nodes[param_node(f, i)].name), "` has type "); quoted_type(s, type_lists[instances[x].params + 1 + i]); also(SAY_NOTE, str("it is the import env.", name)); node_error(param_node(f, i), s); return; } }
    let r = instances[x].results; if r >= 0 && (type_lists[r] > 1 || type_lists[r] == 1 && types[type_lists[r + 1]].class != C_PLAIN) { node_error(fns[f].results, "a function of another language gives at most one number back"); }
}
fn import_of(f: i64, x: i32) -> i64 {
    let ready = all.imports_ready; fence(); for h, i in host_imports[..ready] { if h.instance == x { return i; } }
    lock(); var at = 0; while at < host_imports.len && host_imports[at].instance != x { at++; } if at == host_imports.len { host_imports.push(HostImport { fns[f].symbol, x }); fence(); all.imports_ready = host_imports.len; check_import(f, x); } unlock(); return at;
}

// The body of the function, here.
recursive fn expand(x: i32, first: i64, node: i64, into: Val) -> Val {
    let f: i64 = instances[x].f; let mark = vars.len; let log = stamp_log.len; let outer = here; let outer_frame = frame; let was = filling;
    if frames.len > 256 { node_error(node, "recursive cycle requires recursive declarations: write `recursive fn` for", fns[f].name); stop_here(); }
    let count = fns[f].param_count; filling = false; let block_from = given_blocks; if bodies[f].node < 0 { node_error(node, "this function needs a block or a function as its argument:", fns[f].name); return number(0); }
    enter(f, true, node); frames[frame].results = instances[x].results; let me = frame;
    frames[me].names = note_names(f); declare_bound(f, instances[x].bound);
    if block_param_of(f) >= 0 { var g: i64 = fns[f].generics; for i in 0..block_param_of(f) { g = nodes[g].next; } for i in block_from..blocks.len { if g >= 0 { declare_var(nodes[g].name, blocks[i], false); g = nodes[g].next; } } }
    var p: i64 = fns[f].params;
    for i in 0..count {
        let v = open_vals[first + i]; let mutable = (nodes[p].flags & F_VAR) != 0;
        let t = type_lists[instances[x].params + 1 + i];
        if t < 0 && !is_code(v) { var d = if types[v.type_id].class == C_REF { settle(v) } else { settle(deref(v, node)) }; d.flex = v.flex && is_const(leaf(d, 0)); declare(nodes[p].name, d, mutable, node); }
        else if types[v.type_id].flat && (v.kind == V_VALUE || v.kind == V_LEAVES) { declare(nodes[p].name, v, mutable, node); }
        else { declare_var(nodes[p].name, v, mutable); vars[vars.len - 1].lent = t >= 0 && types[t].class == C_REF; }
        if !mutable && t >= 0 && types[t].class != C_REF && nodes[p].name != W_UNDERSCORE { vars[vars.len - 1].sealed = true; } if nodes[p].name != W_UNDERSCORE { param_holds(p, t, v, node); }
        p = nodes[p].next;
    }
    let free = free_depth; if (fns[f].flags & FN_CHECKFREE) != 0 { free_depth++; } let copy = copies.len; if !together { copies.push(Copy { maker, f as i32, nodes[node].at, trace_len, 0 }); } let v = run_body(f, into, node); if !together { copies[copy].last = trace_len; } free_depth = free;
    leave_scope(mark); forget_names(log); frames.pop(); here = outer; frame = outer_frame; filling = was;
    return v;
}
recursive fn run_body(f: i64, into: Val, node: i64) -> Val {
    let me = frame; let room = frame_top; let first = trace_len; let results = frames[me].results; frames[me].level = level();
    let single_result: i32 = if results >= 0 && type_lists[results] == 1 { type_lists[results + 1] } else { -1 };
    if single_result >= 0 && !types[single_result].flat {
        let place = if into.kind == V_MEMORY && alike(into.type_id, single_result) { into } else { room_for(single_result) };
        frames[me].target = place;
    }
    frames[me].out = open_label(O_BLOCK); frames[me].tail = true;
    let target = frames[me].target; let has_tail = (nodes[bodies[f].node].flags & F_TAIL) != 0 && (single_result >= 0 || results < 0); let many = results >= 0 && type_lists[results] > 1;
    let v = block_expr(bodies[f].node, if has_tail { single_result } else if many { -1 } else { TY_VOID }, if has_tail { target } else { Val {} });
    if (many || has_tail && results < 0) && !dead && v.kind == V_MANY { deliver(me, on_top(v), node, true); }
    if has_tail && !dead && target.kind == V_NONE && v.kind != V_NONE && v.kind != V_MANY { deliver(me, if single_result >= 0 { convert(v, single_result, node) } else { as_result(v, last_value(bodies[f].node)) }, node, true); }
    if !dead && (!has_tail || target.kind == V_NONE && v.kind == V_NONE) && !frames[me].ended && single_result >= 0 { no_result(f); put_effect(O_UNREACHABLE); dead = true; }
    close_label(frames[me].out); note_drop(first, frame_top);
    if target.kind != V_NONE { return target; }
    if frames[me].value.kind == V_NONE { return Val { type_id: TY_VOID }; }
    if frames[me].value.kind == V_MANY {
        let from = frames[me].value.a; for i in from..from + frames[me].value.offset { let s = settle(multi[i]); multi[i] = s; } return frames[me].value;
    }
    let own = settle(frames[me].value); return own_copy(own, room, node);
}
struct Running { lambda: i32, frame: i64, node: i64 }
var running: Running[>..] = [];    // the blocks that are open, and the calls of them: one can be in a block of another
// The type parameters of a function inside another become names in its text.
fn bind_inner(own: i64, params: i64, first: i64, from: i64, node: i64) {
    var g = own; var k = from; var p = params; var i = first;
    for pass in 0..2 { p = params; i = first; while p >= 0 && i < open_vals.len { if nodes[p].a >= 0 && !is_code(open_vals[i]) && open_vals[i].type_id != TY_NULL && open_vals[i].flex == (pass == 1) { unify(nodes[p].a, open_vals[i].type_id, own, from); } p = nodes[p].next; i++; } }
    g = own; k = from; i = first + count_list(params);
    while g >= 0 {
        let t = work[k]; if t >= 0 { declare_var(nodes[g].name, bound_value(t), false); } else if t < -1 { declare_var(nodes[g].name, blocks[-2 - t], false); }
        else if i < open_vals.len { declare_var(nodes[g].name, open_vals[i], false); i++; } else { node_error(node, "the type of this can't be told from the arguments:", nodes[g].name); }
        g = nodes[g].next; k++;
    }
}
recursive fn run_block(v: Val, first: i64, want: i32, node: i64, into: Val) -> Val {
    let own = inner_generics(v); let bound = work.len; let given = blocks.len;
    if own >= 0 {
        var a: i64 = if nodes[node].kind == N_CALL { let callee: i64 = nodes[node].a; if nodes[callee].kind == N_MEMBER { nodes[callee].b } else { nodes[callee].a } } else { -1 }; var g = own;
        while g >= 0 { var t: i32 = -1; if a >= 0 { let one = passed_function(a, 0); if is_code(one) { t = -2 - blocks.len as i32; blocks.push(one); } else { t = type_of(a); } a = nodes[a].next; } work.push(t); g = nodes[g].next; }
    }
    let outer = frame; let outer_here = here; let mark = vars.len; let lambda: i64 = v.a; let room = frame_top;
    for l in running { if l.lambda == v.a && l.frame == v.offset && (l.node == node || errors > 0) { node_error(node, "a function inside a function that calls itself is not supported"); return number(0); } } running.push(Running { v.a, v.offset, node });
    let outer_scope = scope; let outer_hidden = hidden; hide_loops(v); scope = scope_of(v); frame = v.offset as i32; here = frames[frame].space;
    let from_lent = lent.len; if own >= 0 { bind_inner(own, nodes[v.a].b, first, bound, node); work.resize(bound); blocks.resize(given); }
    if (nodes[lambda].flags & F_VAR) != 0 {
        var p: i64 = nodes[lambda].b; var i = first;
        while p >= 0 && i < open_vals.len { block_param(nodes[p].name, open_vals[i], p, node); p = nodes[p].next; i++; }
        while p >= 0 { if nodes[p].b < 0 { node_error(node, "too few arguments"); break; } let d = expr(nodes[p].b, -1); block_param(nodes[p].name, d, p, node); p = nodes[p].next; }
    } else if open_vals.len > first { block_param(W_IT as i32, open_vals[first], -1, node); }
    var r = Val {};
    if nodes[lambda].op == 1 {
        let kinds: i64 = nodes[lambda].c; let free = kinds < 0 && (nodes[lambda].flags & F_TAIL) != 0; let result: i32 = if free { -1 } else if kinds < 0 { TY_VOID } else if nodes[kinds].next >= 0 { -1 } else { type_of(kinds) };
        loops.push(Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join { level: level() }, want: result, defers: defers.len, vars: vars.len, tokens: tokens.len, early: true, function: true, kinds: kinds, name: nodes[nodes[lambda].name].name }); let at = loops.len - 1;
        var v = block_expr(nodes[lambda].a, result, Val {});
        // An array from outside of it is not copied.
        if free && v.kind == V_MEMORY && !dead && types[v.type_id].class == C_GROW && !is_new(v, room) { v = to_place(reference_to(v.type_id, false), v, whence(v)); }
        arrive(loops[at].join, v, result, node); close_label(loops[at].out); r = joined(loops[at].join); loops.pop();
    } else { r = block_expr(nodes[lambda].a, want, into); if into.kind != V_NONE && !dead { r = into; } }
    if nodes[lambda].op == 0 && want >= 0 && types[want].class == C_SLICE && types[r.type_id].class == C_REF && is_array(types[r.type_id].a) { r = copy_of(deref(r, node), node); }
    if into.kind == V_NONE && !(want >= 0 && types[want].class == C_REF) { r = own_copy(r, room, node); } r = give_back(from_lent, r, node);
    leave_scope(mark); frame = outer; here = outer_here; scope = outer_scope; hidden = outer_hidden; running.pop(); return r;
}
// Variables that are in memory as long as a block runs, that needs their address.
// Whether a value can be, or be inside of, one of type `t`.
recursive fn holds_type(t: i32, part: i32) -> bool {
    if t == part { return true; } if types[t].class == C_FIXED { return holds_type(types[t].a, part); } if types[t].class != C_STRUCT { return false; }
    for f in types[t].fields..types[t].fields + types[t].field_count { if holds_type(fields[f].type_id, part) { return true; } } return false;
}
struct Lent { from: Val, place: Val }
var lent: Lent[>..] = [];
fn give_back(from: i64, result: Val, node: i64) -> Val {
    if lent.len == from { return result; } let r = settle(result);
    if !dead { for l in lent[from..] { fill(l.from, l.place, node, true); } } lent.resize(from); return r;
}
fn block_place(name: i32, d: Val, node: i64) {
    if d.kind == V_SLOTS && has_stamp(true, name, frames[frame].names) { let place = room_for(d.type_id); fill(place, d, node, true); lent.push(Lent { d, place }); declare_var(name, place, true); }
    else { declare_var(name, d, true); }
    vars[vars.len - 1].lent = true;
}
fn block_param(name: i32, start: Val, p: i64, node: i64) {
    var v = start; v.lent = false;
    if start.lent && (v.kind == V_SLOTS || v.kind == V_MEMORY) && (p < 0 || nodes[p].a < 0) { block_place(name, v, node); return; }
    if p >= 0 && is_reference(p) && (nodes[nodes[p].a].flags & F_OPTIONAL) == 0 {
        // The parameter is the place itself.
        let d = deref(v, node); if (d.kind == V_SLOTS || d.kind == V_MEMORY) && alike(d.type_id, referred(type_of(nodes[p].a))) {
            block_place(name, d, node); return;
        }
    }
    if linear_used && !is_code(v) { let t: i32 = if p >= 0 && nodes[p].a >= 0 { type_of(nodes[p].a) } else { -1 }; if t >= 0 && takes_linear(p, t) { let own = handed(v, t, node); let from = vars.len; declare(name, convert(own, t, node), (nodes[p].flags & F_VAR) != 0, node); if vars.len > from { param_holds(p, t, own, node); } return; } if t < 0 && types[v.type_id].holds > 0 && !is_token(v) && (v.kind == V_SLOTS || v.kind == V_MEMORY) { block_place(name, v, node); return; } }
    if p >= 0 && nodes[p].a >= 0 { v = convert(v, type_of(nodes[p].a), node); }
    if linear_used && is_token(v) && p < 0 || is_token(v) && nodes[p].a < 0 {
        // What nobody has yet is the block's to give away.
        if types[v.type_id].holds > 0 { let place = room_for(v.type_id); fill(place, v, node, true); declare_var(name, place, true); vars[vars.len - 1].val.linear = v.linear; make_home(place, v.linear, vars.len - 1); return; }
        declare(name, settle(v), false, node); vars[vars.len - 1].val.linear = v.linear; return;
    }
    if (p < 0 || nodes[p].a < 0) && types[v.type_id].flat && !is_code(v) {
        if types[v.type_id].root && (v.kind == V_SLOTS || v.kind == V_MEMORY) { block_place(name, v, node); return; } v = settle(v);
    }
    if p >= 0 && (nodes[p].flags & F_VAR) != 0 && v.kind == V_MEMORY && !types[v.type_id].flat && types[v.type_id].class != C_REF { v = copy_of(v, node); }
    v.flex = v.flex && v.kind == V_VALUE && is_const(v.a); if v.kind == V_VALUE || v.kind == V_LEAVES { declare(name, v, p >= 0 && (nodes[p].flags & F_VAR) != 0, node); if p >= 0 && nodes[p].a < 0 && (nodes[p].flags & F_VAR) == 0 && types[v.type_id].class != C_REF && name != W_UNDERSCORE { seal(0); } } else { declare_var(name, v, false); }
}

// ---- built in ---------------------------------------------------------------------------------

fn push_value(array: Val, v: Val, node: i64) {
    let w = view_of(array, node); check(binary(L_LTU, w.len, capacity_of(array)), line_of(node), why_full(array));
    if is_packed(array.type_id) { pack(array, element(w, w.len), v, node); } else { fill(element(w, w.len), v, node, true); } set_length(array, add64(w.len, 1));
}
// `var xs = [];` takes the type of what is pushed first. What the text tells
// about that now decides how much room it gets.
// Texts that are written there become arrays of their own.
recursive fn is_text(node: i64) -> bool {
    let n = nodes[node]; if n.kind == N_STRING { return true; } if n.kind == N_BLOCK && (n.flags & F_PAST) == 0 { return (n.flags & F_TAIL) != 0 && is_text(last_value(node)); }
    if n.kind == N_IF { return n.c >= 0 && (is_text(n.b) || is_text(n.c)); } if n.kind == N_MATCH { var arm: i64 = n.b; while arm >= 0 { if nodes[arm].kind == N_ARM && is_text(nodes[arm].b) { return true; } arm = nodes[arm].next; } } return false;
}
fn late_element(name: i32, from: i64) -> i32 {
    for i in from..min(nodes.len, from + 5000) {
        let n = nodes[i]; if n.kind == N_ASSIGN && nodes[n.a].kind == N_NAME && nodes[n.a].name == name { return -1; }
        if n.kind == N_CALL && nodes[n.a].kind == N_MEMBER && nodes[nodes[n.a].a].kind == N_NAME && nodes[nodes[n.a].a].name == name { let t = if nodes[n.a].name == W_PUSH && n.b >= 0 && !is_text(n.b) { foreseen(n.b) } else { -1 }; return if t < -1 { TY_I64 } else { t }; }
    }
    return -1;
}
fn late_array(name: i32, from: i64) -> Val {
    let t = late_element(name, from); let strides = if t < 0 { strides_for(grow_of(TY_U8)) } else { strides_for(t) }; let packs = t < 0 || types[t].owner;
    let type_id = if packs { grow_of(grow_of(TY_U8)) } else { grow_of(TY_U8) }; let place = memory(grow_of(TY_U8), if filling { const64(new_static(P_ROOM, 0, types[type_id].size)) } else { frame_op }, if filling { 0 } else { frame_room(types[type_id].size) }, ALIAS_ELEMENT + TY_U8);
    var v = place; v.from = note_local(place.type_id, if filling { 1 } else { 0 }, place.offset); if unnamed.len > 0 { named(v); }
    let base = new_strides(strides); store(v.a, v.offset, TY_POINTER, start_alias(), base); if packs { unpack(memory(type_id, v.a, v.offset, v.alias)); } set_length(v, const64(0));
    lates.push(Late { v.a, v.offset, strides }); v.type_id = TY_EMPTY; return v;
}
struct Late { place: i32, offset: i64, strides: i64 }
var lates: Late[>..] = [];         // what has no type yet, with the room that it has
fn found_type(array: Val, element: i32, node: i64) -> i32 {
    let found = grow_of(referred(element)); forget_memory(); if is_packed(found) { has_packed(); }      // its length was written as that of another type
    for l in lates { if l.place == array.a && l.offset == array.offset && l.strides < strides_for(types[found].a) { node_error(node, "write the type of this variable"); } }
    for i in 0..vars.len { if vars[i].val.kind == V_MEMORY && vars[i].val.a == array.a && vars[i].val.offset == array.offset && vars[i].val.type_id == TY_EMPTY { vars[i].val.type_id = found; } } return found;
}
fn text_of(array: Val, node: i64) -> Val { var v = deref(array, node); if v.type_id == TY_EMPTY { v.type_id = found_type(v, TY_U8, node); } writable(v.fixed, node); return v; }
recursive fn push(start: Val, value: i64, node: i64) -> Val {
    var array = deref(start, node);
    if array.type_id == TY_EMPTY && array.kind == V_MEMORY && value >= 0 {
        let first = settle(expr(value, -1)); array.type_id = found_type(array, if is_text(value) { grow_of(TY_U8) } else { type_with(first) }, node); push_value(array, first, node); return element(view_of(array, node), const64(0));
    }
    let t = types[array.type_id];
    if t.class != C_GROW && t.class != C_LIMITED { return wrong(node, "only arrays that grow can be pushed to"); } if !writable(array.fixed, node) { return number(0); }
    if value < 0 { return wrong(node, "push needs a value"); }
    if is_packed(array.type_id) { let v = expr(value, t.a); take_in(v, t.a, node); push_value(array, v, node); let now = view_of(array, node); return element(now, add64(now.len, -1)); }
    let flat = types[t.a].flat; stored(value, t.a);
    // What is called for a part of the value can push to this array too.
    let busy = !flat && calls(value); let apart = busy && !types[t.a].owner && !has_links(t.a);
    let v = if flat { let one = convert(expr(value, t.a), t.a, node); if nodes[value].kind != N_STRING { keeps_const(t.a, one, node); } if t.tokens { give_away(one, -1, t.a, node); } else { take_in(one, t.a, node); } one } else if apart { let place = room_for(t.a); construct(place, value, true); place } else { Val {} };
    let w = view_of(array, node);
    check(binary(L_LTU, w.len, capacity_of(array)), line_of(node), why_full(array));
    let e = element(w, w.len);
    if flat || apart { fill(e, v, node, true); } else { construct(e, value, true); if busy && !dead { check(binary(L_EQ, view_of(array, node).len, w.len), line_of(node), WHY_GREW); } }
    set_length(array, add64(if flat { w.len } else { view_of(array, node).len }, 1));
    return e;
}
// Writes a value right into a free place of a pool. A new place counts when the
// value is complete.
recursive fn allocate(start: Val, value: i64, name: i32, node: i64) -> Val {
    var array = deref(start, node); var first = Val {}; if array.type_id == TY_EMPTY { first = settle(expr(value, -1)); array.type_id = found_type(array, first.type_id, node); }
    if !is_array(array.type_id) { return wrong(node, "this needs an array"); } let t = types[array.type_id]; let flat = types[t.a].flat || first.kind != V_NONE; if !writable(array.fixed, node) { return number(0); }
    let v = if first.kind != V_NONE { if types[t.a].flat { convert(first, t.a, node) } else { first } } else if flat { convert(expr(value, t.a), t.a, node) } else { Val {} }; let e = free_place(array, node);
    if flat { fill(e.place, v, node, true); } else { construct(e.place, value, true); }
    return allocated(array, e, name, node);
}
struct Free { place: Val, at: i32, length: i32 }
fn free_place(array: Val, node: i64) -> Free {
    let w = view_of(array, node); let at = open_vals.len; open_vals.push(side_of(array, grow_of(TY_I64), node)); open_vals.push(value_of(TY_I64, w.len)); let i = call_named(intern("rt::next_slot") as i32, at, node).a; open_vals.resize(at);
    check(lnot(binary(L_LTU, w.len, i)), line_of(node), WHY_FREED); check(binary(L_LTU, i, capacity_of(array)), line_of(node), why_full(array)); return Free { element(w, i), i, w.len };
}
fn allocated(array: Val, e: Free, name: i32, node: i64) -> Val {
    let now = view_of(array, node).len; set_length(array, choose(binary(L_EQ, e.at, e.length), add64(e.length, 1), now));
    return if name == W_ALLOC_REF { leads(reference_to(types[array.type_id].a, false), address_of(e.place), whence(e.place)) } else { value_of(TY_I64, e.at) };
}
recursive fn assertion(more: i64, v: Val, node: i64) -> Val {
    let c = if types[v.type_id].class == C_REF && types[v.type_id].optional { lnot(unary(L_EQZ, leaf(v, 0))) } else { holds(deref(v, node), node) };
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
    let line = line_of(node); let place = if line == 0 { put_effect(O_CALL, W32, 0, 0, 1, H_SITE) } else { const32(line) }; let from = op_args.len; op_args.push(m.base); op_args.push(unary(I_WRAP, m.len)); op_args.push(place);
    put_effect(O_CALL, 0, from as i32, 3, 0, H_ABORT); put_effect(O_UNREACHABLE); dead = true;
}
// Stops with a text that says more than a reason does.
fn stop_unless(condition: i32, text: const u8[:], node: i64) { if dead { return; } let past = open_label(O_BLOCK); jump_if(past, condition, true); stop_with(view_of(const_text(text), node), node); close_label(past); }
// The functions every host has, before the others that a program imports.
let H_BASE: i64 = -1000000;
let H_WRITE: i64 = H_BASE;
let H_ABORT: i64 = H_BASE + 7;
let H_SITE: i64 = H_BASE - 1;       // no function: the line that called the standard library, which an argument changes
let H_RESULT: i64 = H_BASE - 2;     // only in C: the number that the program ends with
fn host(which: i64, a: i32, b: i32) -> i32 {
    let from = op_args.len; op_args.push(a); if b >= 0 { op_args.push(b); }
    return put_effect(O_CALL, 0, from as i32, if b >= 0 { 2 } else { 1 }, 0, H_BASE + which);
}
fn grow_check(array: Val, w: View, more: i32, node: i64) {
    check(lnot(binary(L_LTU, capacity_of(array), binary(L_ADD, w.len, more))), line_of(node), why_full(array));
}
// Elements with distances are made right in the array.
recursive fn append_each(start: Val, list: i64, node: i64) {
    let array = deref(start, node); let w = view_of(array, node); let n = nodes[list]; if !writable(w.fixed, node) { return; }
    let count = if n.c >= 0 { convert(expr(n.c, TY_I64), TY_I64, node).a } else { const64(count_list(n.b)) }; let end = binary(L_ADD, w.len, count); grow_check(array, w, count, node);
    if n.c >= 0 { fill_elements(w, w.len, end, n.b, node); } else { var e: i64 = n.b; var i = 0; while e >= 0 { construct(element(w, add64(w.len, i)), e, true); i++; e = nodes[e].next; } } set_length(array, end);
}
recursive fn append(array: Val, start: Val, node: i64) {
    let v = deref(start, node); let w = view_of(array, node); let s = view_of(v, node); let t = types[array.type_id];
    if !alike(s.element, t.a) && v.type_id != TY_EMPTY { mismatch(node, v.type_id, array.type_id); return; } if v.type_id == TY_EMPTY { return; }
    grow_check(array, w, s.len, node); if is_packed(array.type_id) { pack_all(array, w.len, s, node); set_length(array, binary(L_ADD, w.len, s.len)); return; }
    // A short text of known length is written as numbers.
    let to = element(w, w.len);
    if t.a == TY_U8 && is_const(s.len) && is_const(s.base) && const_value(s.len) <= 16 && is_text(const_value(s.base), const_value(s.len)) {
        var at = 0; let n = const_value(s.len); let address = address_of(to); let source = const_value(s.base);
        while at < n {
            let size = if n - at >= 8 { 8 } else if n - at >= 4 { 4 } else if n - at >= 2 { 2 } else { 1 }; var bits = 0;
            for i in 0..size { bits |= (image[image_at(source + at + i)] as i64) << i * 8; }
            store(address, at, if size == 8 { TY_I64 } else if size == 4 { TY_I32 } else if size == 2 { TY_U16 } else { TY_U8 }, ALIAS_ELEMENT + TY_U8, if size == 8 { const64(bits) } else { const32(bits) });
            at += size;
        }
    } else { can_move(t.a, node); if is_plain(t.a) { put_effect(O_COPY, 0, address_of(to), s.base, bytes_of_count(s.len, t.a)); clock++; written(w.alias); written(ALIAS_ANY + plain_class(t.a)); } else { copy_bytes(address_of(to), s.base, bytes_of_count(s.len, t.a)); } note_copy(items(w), items(s), t.a); }
    set_length(array, binary(L_ADD, w.len, s.len));
}
// The same for what can be linear: what was there goes to the call.
fn take_linear(name: i32, place: Val, old: Val, first: i64, node: i64) -> Val {
    let t = place.type_id; if gathers(t) && !dead { node_error(node, "`take` and `replace` are for one linear value, not for an array of them"); return number(0); }
    let linear = place.linear > 0 || is_linear(t); var r = old; r.type_id = plain_of(old.type_id); r.linear = 0; let at = work.len;
    if linear && !dead {
        numbers_of(place, name_at(nodes[node].b)); let id = new_linear(L_TOKEN, -1, t); for k in 0..part_count(t) { note_linear(X_MOVED, work[at + k], id + k, 1); } if is_nothing(old) { note_linear(X_EMPTY, id); } tokens.push(id); r.linear = id;
    }
    if name == W_REPLACE { let v = open_vals[first + 1]; fill(place, v, node, false); if linear { give_away(v, at, t, node); } } else { let rest = default_value(t, node); fill(place, rest, node, false); } work.resize(at); return r;
}
var asked_at: i64 = -1;            // the call whose missing argument is made
recursive fn builtin(name: i32, first: i64, node: i64, written: i64, want: i32, into: Val) -> Val {
    let count = open_vals.len - first; let nothing = Val { type_id: TY_VOID };
    for v in open_vals[first..] { if v.kind == V_TYPE { return wrong(node, "this is a type, not a value"); } }
    if count < (if name == W_APPEND || name == W_POP_N || name == W_RESIZE || name == W_INDEX_OF || name == W_MOVE_FROM || name == W_ALLOC_SLICE || name >= W_FREE && name <= W_RANGE_INDEX || name == W_REPLACE { 2 } else if name == W_FORMAT || name == W_ABORT || name == W_EXIT || name == W_FROM_BYTES || name >= W_SPAWN && name <= W_QPUT || name == W_QLIMIT { 1 } else { 0 }) { return wrong(node, str("`", name_text(name), "` needs more arguments")); }
    if name == W_PRINT || name == W_FORMAT || name == W_STR {
        var out = Val {}; var i = first;
        if name == W_FORMAT { out = text_of(open_vals[first], node); i++; }
        if name == W_STR { let t = grow_of(TY_U8); out = if into.kind == V_MEMORY && into.type_id == t { into } else { room_for(t) }; }
        while i < open_vals.len { write_value(out, open_vals[i], true, node); i++; }
        if name == W_PRINT { put_effect(O_CALL, 0, 0, 0, 0, H_BASE + 6); return nothing; }
        return if name == W_STR { out } else { nothing };
    }
    if name == W_ABORT { stop_with(view_of(deref(open_vals[first], node), node), node); return nothing; }
    if name == W_EXIT { let d = deref(open_vals[first], node); if !is_integer(d.type_id) { mismatch(node, d.type_id, TY_I32); return nothing; } host(8, convert_number(leaf(d, 0), d.type_id, TY_I32), -1); put_effect(O_UNREACHABLE); dead = true; return nothing; }
    if name == W_SRC_LINE { return number(line_of(if asked_at >= 0 { asked_at } else { node })); }
    if name == W_SRC_FILE { let s = sources[source_of(nodes[if asked_at >= 0 { asked_at } else { node }].at)]; var from = s.path_end; while from > s.path_start && strings[from - 1] != '/' { from--; } return pair(slice_of(TY_U8, true), const64(text_address(from, s.path_end - from)), const64(s.path_end - from)); }
    if name == W_EMBED_FILE { let g = if nodes[nodes[node].b].kind == N_NAME { find_global(nodes[nodes[node].b].name) } else { -1 }; if g >= 0 && globals[g].value >= 0 && nodes[globals[g].value].kind == N_STRING { let told = errors; embed(node, globals[g].value); return if errors > told { number(0) } else { string_value(node) }; } return wrong(node, "`embed_file` needs a text that is known"); }
    if name == W_HARDWARE_THREADS { return if threaded { value_of(TY_I64, put_effect(O_CALL, W64, 0, 0, 1, H_BASE + 11)) } else { number(1) }; }
    if name >= W_SPAWN && name <= W_QLIMIT { return thread_call(name, first, node, written); }
    if name == W_TRIM_MEMORY { return value_of(TY_BOOL, const32(1)); }
    if name == W_DEFAULT && written >= 0 { if is_marked(written) { let t = type_of(written); if types[t].class != C_SLICE && !types[t].optional { return wrong(node, "such a linear value has no empty one"); } } let t = type_of(written); if types[t].holds > 0 && types[t].class == C_STRUCT { nodes.push(Node { kind: N_RECORD, line: nodes[node].line, at: nodes[node].at }); return record(nodes.len - 1, t); } return default_value(t, node); }
    if name == W_FROM_BYTES && written >= 0 {
        // A new array with these bytes.
        let t = type_of(written); if !is_array(t) { return wrong(node, "only an array can be made from bytes"); } let of = types[t].a; no_references(of, node); open_vals[first] = convert(open_vals[first], slice_of(TY_U8), node); let s = view_of(open_vals[first], node); let out = room_for(t); 
        let start = leaf(call_named(R_IMAGE, first, node), 0); if !is_raw_element(of) {
            let bad = open_label(O_BLOCK); let good = new_slot(TY_BOOL); set_slot(good, const32(0)); jump_if(bad, binary(L_LTS, start, const64(0)), true); read_elements(out, of, binary(L_ADD, s.base, start), binary(L_ADD, s.base, s.len), bad, node); set_slot(good, const32(1)); close_label(bad); return made_or_not(out, get_slot(good));
        } let size = const64(types[of].size); let bytes = binary(L_SUB, s.len, start); let good = new_slot(TY_BOOL); set_slot(good, const32(0)); let bad = open_label(O_BLOCK);
        jump_if(bad, binary(L_LTS, start, const64(0)), true); jump_if(bad, unary(L_EQZ, arithmetic(T_MOD, TY_I64, bytes, size, node)), false);
        let n = binary(L_DIVS, bytes, size); check(lnot(binary(L_LTU, capacity_of(out), n)), line_of(node), why_full(out)); copy_bytes(view_of(out, node).base, binary(L_ADD, s.base, start), bytes);
        set_length(out, n); if wants_look(of) { let w = view_of(out, node); let image = Image { w.base, bytes, of, bad }; look_at_each(w, image, node); } set_slot(good, const32(1)); close_label(bad); let ok = get_slot(good);
        return made_or_not(out, ok);
    }
    if count < 1 { return wrong(node, "this needs an argument"); }
    if name == W_TAKE || name == W_REPLACE {
        // What a place holds, and something else for it.
        var place = open_vals[first]; if place.type_id >= 0 && types[place.type_id].class == C_REF && !types[place.type_id].optional { place = deref(place, node); } if !writable(place.fixed, node) { return number(0); } var old = settle(place); if old.kind == V_MEMORY { let copy = room_for(old.type_id); fill(copy, place, node, true); old = copy; } if linear_used { return take_linear(name, place, old, first, node); }
        if name == W_REPLACE { fill(place, open_vals[first + 1], node, false); } else { let rest = default_value(place.type_id, node); fill(place, rest, node, false); } return old;
    }
    var array = deref(open_vals[first], node);
    if array.type_id == TY_EMPTY && name == W_APPEND && count > 1 { let more = deref(open_vals[first + 1], node); if is_array(more.type_id) { array.type_id = found_type(array, types[more.type_id].a, node); } }
    let t = types[array.type_id];
    if linear_used && !dead && !trusted_here() {
        if gathers(array.type_id) && (name == W_APPEND || name == W_CLEAR || name == W_POP_N || name == W_RESIZE || name == W_COPY || name == W_MOVE_FROM) { node_error(node, "the array holds linear values, which are neither copied nor dropped, so this isn't possible:", name); return number(0); }
        if name == W_COPY && (array.linear > 0 || is_linear(array.type_id)) { node_error(node, "a linear value can't be copied"); return number(0); }
    }
    if name == W_COPY && !is_array(array.type_id) { return if types[array.type_id].flat { settle(array) } else { copy_of(array, node) }; }
    if name == W_BYTES_OF { no_references(t.a, node); all.bytes_viewed = true; let w = view_of(array, node); if is_array(array.type_id) && !is_raw_element(t.a) { let all = room_for(grow_of(TY_U8)); write_elements(all, w, t.a, node); return pair(slice_of(TY_U8, true), view_of(all, node).base, view_of(all, node).len, items(view_of(all, node))); } return pair(slice_of(TY_U8, w.fixed == 1), w.base, bytes_of_count(w.len, w.element), items(w)); }
    if !is_array(array.type_id) { node_error(node, "this needs an array:", name); return number(0); }
    if name == W_TO_BYTES {
        no_references(t.a, node);
        let w = view_of(array, node); let t = grow_of(TY_U8); let out = if count > 1 { deref(open_vals[first + 1], node) } else if into.kind == V_MEMORY && into.type_id == t { into } else { room_for(t) };
        // An array with a limit gets a copy.
        let apart = types[out.type_id].class == C_LIMITED; let made = if apart { room_for(t) } else { out }; if apart { open_arrays(made); }
        let of = types[array.type_id].a; let all = if is_raw_element(of) { Val {} } else { room_for(grow_of(TY_U8)) }; if all.kind != V_NONE { write_elements(all, w, of, node); } let bytes = if all.kind == V_NONE { w } else { view_of(all, node) };
        let from = open_vals.len; open_vals.push(made); open_vals.push(pair(slice_of(TY_U8), if all.kind == V_NONE { w.base } else { bytes.base }, if all.kind == V_NONE { bytes_of_count(w.len, w.element) } else { bytes.len }));
        call_named(intern("rt::write_image") as i32, from, node); open_vals.resize(from); if apart { append(out, made, node); } return if count > 1 { nothing } else { out };
    }
    let w = view_of(array, node); if (name == W_APPEND || name == W_CLEAR || name == W_POP || name == W_POP_N || name == W_RESIZE || name == W_MOVE_FROM || name >= W_ALLOC_INDEX && name <= W_REALLOC_SLICE) && !writable(w.fixed, node) { return number(0); }
    if name >= W_ALLOC_INDEX && name <= W_REALLOC_SLICE { return pool_call(name, array, first, node); }
    if is_packed(array.type_id) && (name == W_POP || name == W_POP_N || name == W_MOVE_FROM || name == W_RESIZE && count < 3) { node_error(node, "the elements of this array have different sizes, so this is not possible:", name); return number(0); }
    if name == W_APPEND { append(array, open_vals[first + 1], node); return nothing; }
    if name == W_CLEAR { cut(array, true); if is_packed(array.type_id) { unpack(array); ends_links(array, node); } set_length(array, const64(0)); return nothing; }
    if name == W_POP {
        check(lnot(unary(L_EQZ, w.len)), line_of(node), WHY_POP); let last = add64(w.len, -1); var e = settle(element(w, last)); if e.kind == V_MEMORY { let own = note_local(t.a, 1, e.offset); note_copy(own, e.from, t.a); e.from = own; } cut(array, false); set_length(array, last); return if linear_used && (t.tokens || is_linear(t.a)) { fresh(e, t.a) } else { e };
    }
    if name == W_POP_N { let k = convert(open_vals[first + 1], TY_I64, node).a; check(lnot(binary(L_LTU, w.len, k)), line_of(node), WHY_POPPED); cut(array, false); set_length(array, binary(L_SUB, w.len, k)); return nothing; }
    if name == W_RESIZE {
        let k = convert(open_vals[first + 1], TY_I64, node).a;
        if !is_const(k) || const_value(k) < 0 { check(lnot(binary(L_LTS, k, const64(0))), line_of(node), WHY_NEGATIVE); }
        check(lnot(binary(L_LTU, capacity_of(array), k)), line_of(node), why_full(array));
        if count > 2 {
            let v = convert(open_vals[first + 2], t.a, node); let past = open_label(O_BLOCK); jump_if(past, binary(L_LTS, w.len, k), false);
            if is_packed(array.type_id) { let rows = array; fill_with(w, w.len, k, v, node, false, rows); } else { fill_with(w, w.len, k, v, node); } close_label(past);
        } else { check(lnot(binary(L_LTU, w.len, k)), line_of(node), WHY_FILL); }
        cut_to(array, k, open_vals[first + 1]); set_length(array, k); return nothing;
    }
    if name == W_INDEX_OF {
        let item = open_vals[first + 1]; let own = if item.type_id >= 0 && types[item.type_id].class == C_REF { types[item.type_id].a } else { item.type_id };
        if !alike(own, t.a) && !is_variant_of(own, t.a) && !dead { mismatch(node, item.type_id, t.a); return number(0); }
        let at = if item.kind == V_MEMORY && types[item.type_id].class != C_REF { address_of(item) } else { leaf(item, 0) }; let offset = binary(L_SUB, at, w.base); let size = const64(types[t.a].size);
        if count > 2 { require(binary(I_AND, binary(L_LTU, offset, bytes_of_count(w.len, t.a)), unary(L_EQZ, arithmetic(T_MOD, TY_U64, offset, size, node))), first + 2, WHY_BOUNDS, node); }
        else if !dead {
            // Nothing to look at if it is known to come from there.
            let from = if item.kind == V_MEMORY && types[item.type_id].class != C_REF { item.from } else { leaf_from(item, 0) }; let f = trace[from];
            if !(w.from > 0 && from > 0 && (w.how == 0 && from == w.from || w.how > 0 && f.kind == w.how && f.a == w.from && f.d == w.beyond)) { check(binary(L_LTU, offset, bytes_of_count(w.len, t.a)), line_of(node), WHY_ELEMENT); }
        }
        return value_of(TY_I64, binary(L_DIVS, offset, size));
    }
    if name == W_CHECK_LENGTH { let k = leaf(deref(open_vals[first + 1], node), 0); let n = convert_number(k, deref(open_vals[first + 1], node).type_id, TY_I64); require(lnot(binary(L_LTU, capacity_of(array), n)), first + 2, WHY_LENGTH, node); return value_of(TY_I64, n); }
    if name == W_RANGE_INDEX {
        let s = view_of(deref(open_vals[first + 1], node), node); let offset = binary(L_SUB, s.base, w.base); let bytes = bytes_of_count(s.len, s.element); let all = bytes_of_count(w.len, t.a); let size = const64(types[t.a].size); let empty = unary(L_EQZ, s.len);
        let inside = binary(I_AND, lnot(binary(L_LTU, all, offset)), lnot(binary(L_LTU, binary(L_SUB, all, offset), bytes)));
        require(binary(I_OR, empty, binary(I_AND, inside, unary(L_EQZ, arithmetic(T_MOD, TY_U64, offset, size, node)))), first + 2, WHY_RANGE, node);
        return value_of(TY_I64, choose(empty, const64(0), binary(L_DIVU, offset, size)));
    }
    if name == W_MOVE_FROM {
        let s = view_of(deref(open_vals[first + 1], node), node); if !alike(s.element, t.a) { mismatch(node, s.element, t.a); }
        check(binary(L_EQ, w.len, s.len), line_of(node), WHY_MOVED); can_move(t.a, node); copy_bytes(w.base, s.base, bytes_of_count(w.len, t.a)); note_copy(items(w), items(s), t.a); return nothing;
    }
    if name == W_COPY { let to = if t.class == C_GROW { array.type_id } else { grow_of(t.a) }; let r = if into.kind == V_MEMORY && into.type_id == to { into } else { room_for(to) }; fill(r, array, node, true); return r; }
    node_error(node, "not supported:", name); return number(0);
}
// An array whose elements or slices are used again keeps what is free in the
// part of memory behind its own: `Runs` of the prelude, or a list of numbers in
// the place of the leaves.
let SIDE_ARRAY: i64 = 24;
let SIDE_START: i64 = 64;          // for each of the two kinds another one, so that the address tells them apart
fn open_pool(array: Val, kind: u8) { open_side(array, kind, strides_of(types[array.type_id].a)); }
fn open_side(array: Val, kind: u8, strides: i64) {
    let side = binary(L_ADD, read(array.a, array.offset, TY_POINTER, ALIAS_FIXED), far(strides, 1));
    for i in 0..5 { store(side, i * 8, TY_I64, ALIAS_ANY, if i * 8 == SIDE_ARRAY { add64(side, SIDE_START * kind) } else { const64(0) }); }
}
fn side_of(array: Val, t: i32, node: i64) -> Val {
    let side = binary(L_ADD, view_of(array, node).base, far(strides_of(types[array.type_id].a), 1)); let start = add64(side, if types[t].class == C_GROW { SIDE_START } else { SIDE_START * 2 });
    check(binary(L_EQ, load(side, SIDE_ARRAY, TY_I64, ALIAS_ANY), start), line_of(node), if types[t].class == C_GROW { WHY_SLOTS } else { WHY_RUNS });
    return memory(t, side, if types[t].class == C_GROW { SIDE_ARRAY } else { 0 }, ALIAS_REFERENCE);
}
// A function of the prelude that looks at the free runs of an array. If they are
// damaged, the error names the line of the program.
recursive fn call_run(name: const u8[:], first: i64, node: i64) -> Val { if line_of(node) > 0 { set_site(const32(line_of(node))); } return call_named(intern(name) as i32, first, node); }
recursive fn run_call(name: const u8[:], array: Val, a: i32, b: i32, c: i32, d: i32, node: i64) -> i32 {
    let runs = side_of(array, global_type(names[intern("rt::Runs")].global, -1), node); let first = open_vals.len; let f: i64 = types[runs.type_id].fields;
    open_vals.push(part(runs, f + 1, node)); open_vals.push(part(runs, f, node)); for x in [a, b, c, d] { if x >= 0 { open_vals.push(value_of(TY_I64, x)); } }
    let r = call_run(name, first, node); open_vals.resize(first); return if r.kind == V_VALUE { r.a } else { -1 };
}
recursive fn pool_call(name: i32, array: Val, first: i64, node: i64) -> Val {
    let count = open_vals.len - first; let w = view_of(array, node); let t = types[array.type_id]; let most = capacity_of(array);
    if name == W_FREE {
        let given = deref(open_vals[first + 1], node); if !is_integer(given.type_id) { mismatch(node, given.type_id, TY_I64); } let i = value_of(TY_I64, convert_number(leaf(given, 0), given.type_id, TY_I64)); check_index(i.a, w.len, line_of(node));
        push_value(side_of(array, grow_of(TY_I64), node), i, node); return Val { type_id: TY_VOID };
    }
    if name <= W_ALLOC_REF {
        let given = if count > 1 { open_vals[first + 1] } else { default_value(t.a, node) }; let v = if types[t.a].flat { convert(given, t.a, node) } else { given };
        let e = free_place(array, node); fill(e.place, v, node, true); return allocated(array, e, name, node);
    }
    let size = const64(types[t.a].size); var old = View { const64(0), const64(0), t.a, 0 }; var start = const64(0);
    if name != W_ALLOC_SLICE {
        old = view_of(deref(open_vals[first + 1], node), node); let offset = binary(L_SUB, old.base, w.base); start = choose(unary(L_EQZ, old.len), const64(0), binary(L_DIVU, offset, size));
        check(lnot(binary(L_LTU, w.len, binary(L_ADD, start, old.len))), line_of(node), WHY_POOL);
        if name == W_FREE_SLICE { run_call("rt::free_run", array, start, old.len, -1, -1, node); return Val { type_id: TY_VOID }; }
    }
    let at = first + (if name == W_ALLOC_SLICE { 1 } else { 2 }); if at >= open_vals.len { return wrong(node, str("`", name_text(name), "` needs more arguments")); } let n = convert(open_vals[at], TY_I64, node).a; check(lnot(binary(L_LTU, most, n)), line_of(node), WHY_RUN);
    let each = at + 1 >= open_vals.len && !types[t.a].plain_default; let v = if at + 1 < open_vals.len { convert(open_vals[at + 1], t.a, node) } else if each { Val {} } else { default_value(t.a, node) };
    let to = if name == W_ALLOC_SLICE { run_call("rt::place_run", array, w.len, n, -1, -1, node) } else { run_call("rt::resize_run", array, w.len, start, old.len, n, node) };
    let end = binary(L_ADD, to, n); check(lnot(binary(L_LTU, most, end)), line_of(node), why_full(array)); let now = view_of(array, node);
    set_length(array, choose(binary(L_LTS, now.len, end), end, now.len)); let r = pair(slice_of(t.a), address_of(element(w, to)), n, items(w));
    let past = open_label(O_BLOCK); jump_if(past, binary(L_LTS, old.len, n), false);
    if name != W_ALLOC_SLICE { can_move(t.a, node); copy_bytes(address_of(element(w, to)), old.base, bytes_of_count(old.len, t.a)); }
    fill_with(w, binary(L_ADD, to, old.len), end, v, node, each); close_label(past); return r;
}
recursive fn write_text(out: Val, s: const u8[:], node: i64) {
    let start = strings.len; strings.append(s); let v = pair(slice_of(TY_U8), const64(text_address(start, s.len)), const64(s.len)); write_bytes(out, v, node);
}
recursive fn write_bytes(out: Val, v: Val, node: i64) {
    if out.kind != V_NONE { if index_used && index_in(out.type_id) > 0 { node_error(node, "text is made of any bytes, and this array holds indexes"); } append(out, v, node); return; }
    let w = view_of(v, node); host(0, w.base, unary(I_WRAP, w.len));
}
// Text of any value, to an array or to the output.
// The `format` function that a program has for the type of a value.
fn find_hook(v: Val, node: i64) -> i32 {
    let t = types[v.type_id]; var spaces: i32[>..] = [here, -1]; if t.class != C_FIXED && !is_array(v.type_id) && t.def >= 0 { spaces.push(globals[t.def].space); }
    let first = open_vals.len; open_vals.push(memory(grow_of(TY_U8), frame_op, 0, ALIAS_ANY)); open_vals.push(v); var found: i32 = -1;
    for s in spaces {
        let name = if s < 0 { W_FORMAT as i32 } else { qualify(s, W_FORMAT) }; var f = names[name].fns;
        while f >= 0 && found < 0 {
            var p: i64 = if fns[f].param_count == 2 { nodes[param_node(f, 1)].a } else { -1 }; if p >= 0 && nodes[p].kind == N_TREF { p = nodes[p].a; }
            var e = p; while e >= 0 && nodes[e].kind == N_TARRAY { e = nodes[e].a; } var g: i64 = fns[f].generics; var bare = p < 0; while g >= 0 { if e >= 0 && nodes[e].name == nodes[g].name { bare = true; } g = nodes[g].next; }
            if !bare { let x = instance_for(f, first, -1); if x >= 0 { let to = type_lists[instances[x].params + 2]; if to == type_with(v) || to >= 0 && types[to].class == C_REF && !types[to].optional && types[to].a == type_with(v) { found = x; } } }
            f = fns[f].next;
        }
    }
    open_vals.resize(first); return found;
}
// The function that prints a type whose values can hold others of it.
fn printer_of(t: i32) -> i32 {
    if types[t].printer == -2 {
        lock(); if types[t].printer != -2 { unlock(); return types[t].printer; } var own: i32 = -1;
        if leads_to(t, t) {
            let list: i32[2] = [reference_to(grow_of(TY_U8), false), reference_to(t, false)]; fns.push(Fn { name: intern(" print") as i32, space: -1, flags: FN_RECURSIVE | FN_PRINTER, line: 0, param_count: 2, required: 2 });
            instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list(list), results: -1, next: -1 }); own = instances.len as i32 - 1;
        }
        fence(); types[t].printer = own; unlock();
    }
    fence();    return types[t].printer;
}
var printing: i32 = -1;       // the type whose printer is being made
fn lower_printer(x: i32) {
    begin_made(instances[x].f); let out = put(O_PARAM, W64, -1, -1, -1, 0); let from = put(O_PARAM, W64, -1, -1, -1, 1); let t = types[type_lists[instances[x].params + 2]].a;
    printing = t; write_value(memory(grow_of(TY_U8), out, 0, ALIAS_REFERENCE), memory(t, from, 0, ALIAS_REFERENCE + plain_class(t), note_param(from, t)), false, 0); printing = -1; finish(frames[0], Val {}, 0); ir_end();
}
fn write_enum_name(out: Val, def: i64, node: i64) { let full = name_text(globals[def].name); var short = full.len; while short > 0 && full[short - 1] != ':' { short--; } write_text(out, full[short..], node); write_text(out, ".", node); }
fn write_type_name(out: Val, t: i32, node: i64) {
    var name: u8[>..] = [];
    if types[t].class == C_STRUCT && types[t].count > 0 { let e = type_with(types[t].def, types[t].arguments, 0); name.append(name_text(variants[types[e].fields + types[t].count - 1].name)); } else { type_text(t, name); }
    write_text(out, name, node); }
recursive fn write_value(out: Val, start: Val, outside: bool, node: i64) {
    if start.kind == V_TYPE { node_error(node, "this is a type, not a value"); return; }
    if types[start.type_id].class == C_REF && types[start.type_id].optional {
        let l = leaf(start, 0); let past = open_label(O_BLOCK); let full = open_label(O_BLOCK); jump_if(full, unary(L_EQZ, l), false);
        if !dead { write_text(out, "null", node); } jump(past); close_label(full);
        if !dead { write_value(out, leads(reference_to(types[start.type_id].a, false), l, leaf_from(start, 0)), outside, node); } close_label(past); return;
    }
    var v = deref(start, node); if outside && v.type_id == TY_VARINT { v = convert(v, TY_I64, node); } let t = types[v.type_id];
    let hook: i32 = if hooked && !(is_array(v.type_id) && t.a == TY_U8 && v.kind == V_LEAVES && is_const(leaf(v, 0))) { find_hook(v, node) } else { -1 };
    let own: i32 = if hook >= 0 { hook } else if (t.class == C_STRUCT || t.class == C_ENUM && !t.flat) && printing != v.type_id { printer_of(v.type_id) } else { -1 }; if printing == v.type_id { printing = -1; }
    if own >= 0 {
        // A function of its own, as the type can hold others like it.
        let first = open_vals.len; let text = if out.kind == V_NONE || out.type_id != grow_of(TY_U8) { room_for(grow_of(TY_U8)) } else { out };
        open_vals.push(text); open_vals.push(v); call_instance(own, first, node, -1, Val {}); open_vals.resize(first);
        if text.a != out.a || text.offset != out.offset || out.kind == V_NONE { write_bytes(out, text, node); } return;
    }
    if out.kind != V_NONE && out.type_id != grow_of(TY_U8) { let text = room_for(grow_of(TY_U8)); write_value(text, start, outside, node); write_bytes(out, text, node); return; }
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
        let n = put_effect(O_CALL, W32, from as i32, 2, 1, H_BASE + (if v.type_id == TY_F64 { 9 } else { 10 })); clock++; written(w.alias); written(ALIAS_ANY + plain_class(TY_U8));
        set_length(out, binary(L_ADD, w.len, unary(L_EXTENDU, n))); return;
    }
    if is_array(v.type_id) {
        if t.a == TY_U8 {
            if outside { write_bytes(out, v, node); return; }
            let first = open_vals.len; let room = if out.kind == V_NONE { room_for(grow_of(TY_U8)) } else { out };
            open_vals.push(room); open_vals.push(convert(v, slice_of(TY_U8), node)); call_named(R_QUOTED, first, node); open_vals.resize(first);
            if out.kind == V_NONE { write_bytes(out, room, node); } return;
        }
        write_text(out, "[", node); let w = view_of(v, node); let all: i32 = if w.how == X_ELEMENT { items(w) } else { 0 }; let i = new_slot(TY_I64); set_slot(i, const64(0));
        let done = open_label(O_BLOCK); forget_slot(i); let again = open_loop(); let at = get_slot(i); ops[at].c = 1; jump_if(done, binary(L_LTS, at, w.len), false);
        let first = open_label(O_BLOCK); jump_if(first, unary(L_EQZ, at), true); write_text(out, ", ", node); close_label(first);
        write_value(out, element(w, at), false, node); note_use(all); set_slot(i, add64(at, 1)); close_loop(again); close_label(done);
        write_text(out, "]", node); return;
    }
    if t.class == C_STRUCT { let plain = t.count > 0 && variants[types[type_with(t.def, t.arguments, 0)].fields + t.count - 1].payload < 0; if plain { write_enum_name(out, t.def, node); } write_type_name(out, v.type_id, node); if plain { return; } write_fields(out, v, node); return; }
    if t.class == C_ENUM {
        let tag = tag_of(v); let done = open_label(O_BLOCK);
        for i in t.fields..t.fields + t.field_count {
            if dead { break; }
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false);
            if variants[i].payload < 0 { write_enum_name(out, t.def, node); }
            write_text(out, name_text(variants[i].name), node);
            if variants[i].payload >= 0 { let now = inside(v, variants[i].payload); write_fields(out, if hooked && !types[now.type_id].owner && !has_links(now.type_id) { let s = settle(now); if s.kind == V_MEMORY { copy_of(s, node) } else { s } } else { now }, node); }
            jump(done); close_label(next);
        }
        close_label(done); return;
    }
    if v.type_id == TY_NULL { write_text(out, "null", node); return; }
    node_error(node, "this cannot be printed");
}
fn const_text(s: const u8[:]) -> Val { let start = strings.len; strings.append(s); return pair(slice_of(TY_U8, true), const64(text_address(start, s.len)), const64(s.len)); }
recursive fn write_fields(out: Val, v: Val, node: i64) {
    let t = types[v.type_id]; if t.field_count == 0 { write_text(out, " {  }", node); return; }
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
    if open_vals.len == first { if !is_symbol(f, "gs_trim_memory") { return Val {}; } if to_c { all.trims = true; put_effect(O_FILL, 0, const64(0), const32(0), const64(0), 2); forget_memory(); } return value_of(TY_BOOL, const32(1)); }
    if is_symbol(f, "gs_slice_pool_place") { return call_run("rt::place_run", first, node); } if is_symbol(f, "gs_slice_pool_free") { call_run("rt::free_run", first, node); return value_of(TY_VOID, const32(0)); }
    if is_symbol(f, "gs_slice_pool_regrow") { return call_run("rt::grow_run", first, node); } if is_symbol(f, "gs_slice_pool_trim") { return call_run("rt::trim_runs", first, node); }
    if is_symbol(f, "gs_clear_pages") {
        let s = view_of(open_vals[first], node); let from = binary(L_ADD + 7, add64(s.base, 4095), const64(-4096)); let to = binary(L_ADD + 7, binary(L_ADD, s.base, s.len), const64(-4096)); let past = open_label(O_BLOCK);
        jump_if(past, binary(L_LTU, from, to), false); put(O_FILL, 0, from, const32(0), binary(L_SUB, to, from), 1); forget_memory(); close_label(past); return value_of(TY_VOID, const32(0));
    }
    if !types[open_vals[first].type_id].flat { return Val {}; }
    let a = leaf(open_vals[first], 0); let b = if open_vals.len > first + 1 { leaf(open_vals[first + 1], 0) } else { -1 };
    for d in directs { if is_symbol(f, d.name) { return value_of(d.type_id, if b < 0 { unary(d.code, a) } else { binary(d.code, a, if machine(d.type_id) == W32 { unary(I_WRAP, b) } else { b }) }); } }
    if is_symbol(f, "gs_byte_swap16") { return value_of(TY_U16, binary(I_OR, binary(I_SHRU, a, const32(8)), binary(I_AND, binary(I_SHL, a, const32(8)), const32(0xff00)))); }
    if is_symbol(f, "gs_byte_swap32") { return value_of(TY_U32, swapped(a, false)); }
    if is_symbol(f, "gs_byte_swap64") { return value_of(TY_U64, swapped(a, true)); }
    if is_symbol(f, "gs_mul_wide") { fill(deref(open_vals[first + 2], node), value_of(TY_U64, binary(L_MUL, a, b)), node, false); return high_product(a, b); }
    if is_symbol(f, "gs_add_carry") || is_symbol(f, "gs_sub_borrow") {
        let c = unary(L_EXTENDU, binary(L_NE, leaf(open_vals[first + 2], 0), const64(0))); let add = is_symbol(f, "gs_add_carry"); let code: u8 = if add { L_ADD } else { L_SUB }; let x = binary(code, a, b); let r = binary(code, x, c);
        let over = if add { binary(I_OR, binary(L_LTU, x, a), binary(L_LTU, r, x)) } else { binary(I_OR, binary(L_LTU, a, b), binary(L_LTU, x, c)) };
        fill(deref(open_vals[first + 3], node), value_of(TY_U64, unary(L_EXTENDU, over)), node, false); return value_of(TY_U64, r);
    }
    if is_symbol(f, "copysign") { return value_of(TY_F64, binary(0xa6, a, b)); } if is_symbol(f, "copysignf") { return value_of(TY_F32, binary(0x98, a, b)); }
    if is_symbol(f, "gs_mul_hi") { return high_product(a, b); }
    return Val {};
}
// Bytes or words change places with their neighbours.
struct Direct { name: const u8[:], code: u8, type_id: i32 }
let directs: Direct[23] = [
    Direct { "gs_popcount", L_POPCOUNT, TY_I64 }, Direct { "gs_clz", L_CLZ, TY_I64 }, Direct { "gs_ctz", L_CLZ + 1, TY_I64 },
    Direct { "gs_rotl64", L_ROTR - 1, TY_U64 }, Direct { "gs_rotr64", L_ROTR, TY_U64 }, Direct { "gs_rotl32", I_ROTR - 1, TY_U32 }, Direct { "gs_rotr32", I_ROTR, TY_U32 },
    Direct { "fabs", D_ABS, TY_F64 }, Direct { "ceil", 0x9b, TY_F64 }, Direct { "floor", 0x9c, TY_F64 }, Direct { "trunc", 0x9d, TY_F64 }, Direct { "sqrt", 0x9f, TY_F64 }, Direct { "gs_sqrt", 0x9f, TY_F64 },
    Direct { "fabsf", S_ABS, TY_F32 }, Direct { "ceilf", 0x8d, TY_F32 }, Direct { "floorf", 0x8e, TY_F32 }, Direct { "truncf", 0x8f, TY_F32 }, Direct { "sqrtf", 0x91, TY_F32 }, Direct { "gs_sqrtf", 0x91, TY_F32 },
    Direct { "gs_f32_from_bits", 0xbe, TY_F32 }, Direct { "gs_f64_from_bits", 0xbf, TY_F64 }, Direct { "gs_f32_to_bits", 0xbc, TY_U32 }, Direct { "gs_f64_to_bits", 0xbd, TY_U64 },
];
var bits_name: i32 = -1;
fn high_product(a: i32, b: i32) -> Val {
    let m = const64(0xffffffff); let s = const64(32);
    let a0 = binary(L_AND, a, m); let a1 = binary(L_SHRU, a, s); let b0 = binary(L_AND, b, m); let b1 = binary(L_SHRU, b, s);
    let low = binary(L_SHRU, binary(L_MUL, a0, b0), s); let x = binary(L_MUL, a1, b0); let y = binary(L_MUL, a0, b1);
    let mid = binary(L_ADD, binary(L_ADD, low, binary(L_AND, x, m)), binary(L_AND, y, m));
    return value_of(TY_U64, binary(L_ADD, binary(L_ADD, binary(L_MUL, a1, b1), binary(L_SHRU, x, s)), binary(L_ADD, binary(L_SHRU, y, s), binary(L_SHRU, mid, s))));
}

// ---- a function of the module -------------------------------------------------------------------

fn begin() { linear_start(); held_calls.clear(); stopped_in = -1; returned = false; lates.clear(); packed_here = false; from_calls.clear(); unnamed.clear(); last_local = 0; ir_start(); lengths.clear(); kept_lengths.clear(); note_function(maker); scopes.clear(); scope = -1; written_blocks.clear(); hidings.clear(); hidden = -1; spills.clear(); lent.clear(); makings.clear(); envs.clear(); env_ids.clear(); env_first = 0; making_first = 0; exit_rooms.clear(); maker_env = -1; running.clear(); joins.clear(); accessors = 0; place_node = -1; parts.clear(); multi.clear(); open_vals.clear(); frames.clear(); loops.clear(); defers.clear(); work.clear(); frame_top = 0; frame_max = 0; stack_top = 0; stack_max = 0; floors.clear(); frame = -1; }
// The trace of a function that is made again is the last one, so it starts there.
fn note_function(x: i64) {
    if traced[x].end == trace_len { trace_len = traced[x].first; }
    barrier = trace_len; telling = barrier; traced[x] = Traced { barrier };
}
fn finish_unreachable() { if !dead { put(O_UNREACHABLE); dead = true; } }
fn lower_function(x: i32) {
    if (fns[instances[x].f].flags & FN_PRINTER) != 0 { maker = x; lower_printer(x); return; }
    let f: i64 = instances[x].f; maker = x; co.c = -1; if (fns[f].flags & FN_RESUME) != 0 { lower_coroutine(x); return; }
    free_depth = if (fns[f].flags & (FN_CHECKFREE | FN_INLINE)) == FN_CHECKFREE { 1 } else { 0 }; let first_node = nodes.len; let first_events = events.len; let own = bodies[f].node < 0; let blocks = blocks_made;
    if own { parse_body(f); }
    begin(); let mark = vars.len; let log = stamp_log.len;
    called = -1; frame_op = put(O_FRAME, W64); stacks_op = put(O_STACKS, W64);
    enter(f, false); frame = 0; frames[0].parent = 0; frames[0].results = instances[x].results; frames[0].names = note_names(f); declare_bound(f, instances[x].bound);
    var at = 0; var p: i64 = fns[f].params;
    // Every parameter first, so that nothing is put between them.
    let params = instances[x].params; let first = ops.len as i32;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; if t < 0 { continue; }
        if by_leaves(t) { for k in 0..leaf_count(t) { put(O_PARAM, machine(leaf_type(t, k)), -1, -1, -1, at); at++; } } else { put(O_PARAM, W64, -1, -1, -1, at); at++; }
    }
    let envs_at = ops.len as i32; for i in 0..env_count(x) { put(O_PARAM, W64, -1, -1, -1, at); at++; }
    params_at = ops.len as i32; let results = instances[x].results;
    if results >= 0 { for i in 0..type_lists[results] { if !types[type_lists[results + 1 + i]].flat { put(O_PARAM, W64, -1, -1, -1, at); at++; } } }
    if fns[f].closure >= 0 { maker_env = envs_at; declare_captured(fns[f].closure, envs_at); if (nodes[closures[fns[f].closure].lambda].flags & F_VAR) == 0 { p = -1; } } else { declare_blocks(x, envs_at); }
    var next = first;
    for i in 0..fns[f].param_count {
        let t = type_lists[params + 1 + i]; let mutable = p >= 0 && (nodes[p].flags & F_VAR) != 0; let own = if p >= 0 { nodes[p].name } else { W_IT as i32 }; if t < 0 { p = nodes[p].next; continue; }
        if by_leaves(t) {
            let start = parts.len; for k in 0..leaf_count(t) { let to = leaves[types[t].leaves + k].to; let op = next + k as i32; parts.push(Part { op, if to < 0 { 0 } else { note_param(op, to) } }); }
            let bound = instances[x].bound; let kinds = count_list(fns[f].generics); let loose = bound >= 0 && type_lists[bound] > kinds && i < 31 && (type_lists[bound + 1 + kinds] >> (i) & 1) != 0;
            var v = if types[t].class != C_STRUCT && leaf_count(t) == 1 { as_type(Val { kind: V_VALUE, a: next, flex: loose, from: parts[start].from }, t) } else { Val { kind: V_LEAVES, type_id: t, a: start as i32 } }; if (types[t].class == C_REF || types[t].class == C_SLICE) && !types[t].fixed && next - first < 60 { v.fixed = BY_PARAM + (next - first) as u8; }
            next += leaf_count(t) as i32; declare(own, v, mutable, p);
        } else {
            let place = memory(t, next, 0, ALIAS_REFERENCE + plain_class(t), note_param(next, t)); next++;
            if types[t].flat { declare(own, settle(place), mutable, p); }
            else { declare_var(own, place, mutable); }
        }
        if !mutable && types[t].class != C_REF && own != W_UNDERSCORE && p >= 0 { vars[vars.len - 1].sealed = true; } if p >= 0 && own != W_UNDERSCORE { param_holds(p, t, Val { type_id: t }, p); }
        if p >= 0 { p = nodes[p].next; }
    }
    if instances[x].open { learn(x, block_expr(bodies[f].node, -1, Val {})); leave_scope(mark); forget_names(log); ir_end(); return; }
    let one: i32 = if results >= 0 && type_lists[results] == 1 { type_lists[results + 1] } else { -1 };
    if one >= 0 && !types[one].flat { frames[0].target = memory(one, params_at, 0, ALIAS_ELEMENT + plain_class(one), note_param(params_at, one)); }
    let target = frames[0].target; let has_tail = (nodes[bodies[f].node].flags & F_TAIL) != 0 && one >= 0; let many = results >= 0 && type_lists[results] > 1;
    let v = block_expr(bodies[f].node, if has_tail { one } else if many { -1 } else { TY_VOID }, if has_tail { target } else { Val {} });
    if dead && !returned { traced[x].never = 1; }
    if !dead {
        if many && v.kind == V_MANY { deliver(0, on_top(v), bodies[f].node, false); }
        else if has_tail && target.kind == V_NONE && v.kind == V_NONE { no_result(f); finish_unreachable(); }
        else if has_tail { deliver(0, if target.kind != V_NONE { Val {} } else { convert(v, one, bodies[f].node) }, bodies[f].node, false); }
        else if results < 0 { let last = last_called(); if !returned && last >= 0 { traced[x].never = 2 + last; } leave_linear(0, 0); finish(frames[0], Val {}, bodies[f].node); }
        else { no_result(f); finish_unreachable(); }
    }
    leave_scope(mark); forget_names(log); ir_end();
    // Nothing else refers to the text of this function.
    if own && blocks == blocks_made { nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; }
}
// What a block gives is known once its text was read.
fn learn(x: i32, start: Val) {
    let from = work.len;
    if start.kind == V_MANY { for i in 0..start.offset { let v = settle(multi[start.a + i]); work.push(v.type_id); } }
    else if start.kind != V_NONE && start.type_id != TY_VOID && !dead {
        let v = settle(start); let hint = instances[x].hint; work.push(if v.flex && hint >= 0 && is_plain(hint) { hint } else { v.type_id });
    }
    if needed < 0 { instances[x].results = if work.len > from { find_list(work[from..]) } else { -1 }; instances[x].open = false; instances[x].never = dead; }
    work.resize(from);
}
// Makes a function, and first what has to be known for it.
recursive fn lower_ready(x: i32) {
    let waiting = preparing.len; if (fns[instances[x].f].flags & FN_RESUME) != 0 { preparing.push(types[types[type_lists[instances[x].params + 1]].a].coro); } defer preparing.resize(waiting);
    asked.clear();
    loop { needed = -1; lower_function(x); if needed < 0 { asked.clear(); check_linear(x); return; } if needed == AGAIN { continue; } let first = needed; needed = -1; lower_ready(first); }
}
// What runs before main: first values of globals. Asking for one can bring
// more of them.
fn begin_made(f: i64) { begin(); frame_op = put(O_FRAME, W64); stacks_op = put(O_STACKS, W64); enter(f, false); frame = 0; frames[0].parent = 0; }
// What the program does before `main` may not use a global that gets its value later.
fn check_start() {
    let all_facts = traced[0]; var seen: i32[>..] = []; var at = 0;
    for i in all_facts.first..all_facts.end - 1 {
        let e = trace[i]; if e.kind != X_CALL { continue; } seen.push(e.a);
        while at < seen.len { let y = seen[at]; at++; for k in traced[y].first..traced[y].end {
            let f = trace[k]; if f.kind == X_CALL { var had = false; for s in seen { if s == f.a { had = true; } } if !had { seen.push(f.a); } }
            if f.kind == X_GLOBAL && f.a >= 0 && f.a < begun.len as i32 && begun[f.a] > i { var s: u8[>..] = []; format(s, "this is called before the global `", name_text(globals[f.a].name), "` has its value"); error_at(e.at, s); return; }
        } }
    }
}
fn lower_start(entry: i32) {
    begun.clear(); begun.resize(globals.len, 0); start_again = false; round++;
    fns.push(Fn { name: 0, space: -1, flags: 0, line: 0 }); maker = 0; begin_made(fns.len - 1); in_start = true;
    for i in globals.len { if globals[i].acts && globals[i].kind <= G_CONST && !sources[source_of(globals[i].at)].library { place_global(i); } }
    for c in outer_checks { here = c.space; const_check(c.node); } here = -1;
    // In the order they were declared.
    loop {
        var next = -1; for g in started { if !globals[g].root && (globals[g].value >= 0 || globals[g].pool > 0 || !types[globals[g].resolved].plain_default) && (next < 0 || before(g, next)) { next = g; } }
        if next < 0 { break; }
        start_global(next); if dead { break; }
    }
    if entry >= 0 {
        // Only a program of C ends with the number that `main` returns, but the call leaves it here.
        given_from.clear(); let results = instances[entry].results; var made: i64 = 0; let first = work.len; let count: i64 = if results >= 0 { type_lists[results] } else { 0 };
        for i in 0..count { let t = type_lists[results + 1 + i]; if types[t].flat { made += leaf_count(t); } else { let place = address_of(room_for(t)); work.push(place); given_from.push(0); } }
        let from = op_args.len; op_args.append(work[first..]); work.resize(first);
        note_list(X_CALL, entry); let given = put_effect(O_CALL, if made == 1 { machine(result_type(results)) } else { 0 }, from as i32, (op_args.len - from) as i32, made as i32, entry);
        if to_c && !for_host && count == 1 { let t = number_type(type_lists[results + 1]); if t >= TY_I8 && t <= TY_U64 { let from = op_args.len; op_args.push(convert_number(given, t, TY_I32)); put_effect(O_CALL, 0, from as i32, 1, 0, H_RESULT); } }
    }
    finish(frames[0], Val {}, 0); ir_end(); in_start = false; if needed >= 0 { settle_frames(); start_again = true; }
}
