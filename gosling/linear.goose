// Values that have to be given away exactly once: `linear`. Lowering notes in
// the trace who gets and who gives one, in the order in which that happens, and
// `check_linear` follows these notes along every way through the function.
import lower;

let L_VAR: u8 = 1; let L_TOKEN: u8 = 2;       // a value without a name
let L_CLAIM: u8 = 3;       // a parameter of a `trusted` function, where it may end
let L_SPOT: u8 = 4;        // a place that a reference leads to. What it holds isn't known, only when it is empty
let STORED: i32 = -1;      // `linear` of a value that was read from storage
let GATHERS: i32 = -2;     // and less the node of its declaration: of a variable whose arrays have to be empty at its end
struct Linear { kind: u8, whole: bool = false, count: i32 = 1, name: i32 = -1, at: i32, owner: i32 = -1, told: bool = false }
var linears: Linear[>..] = [];        // of the function that is made, from 1 on
struct Home { place: Val, first: i32, owner: i32 }
var homes: Home[>..] = [];            // structs with linear fields, and the number of their first one
struct Known { address: i32, offset: i64, id: i32 }
var known_spots: Known[>..] = [];
var tokens: i32[>..] = [];            // that the open statements have made
fn linear_start() { linears.clear(); linears.push(Linear { kind: 0, at: 0 }); homes.clear(); known_spots.clear(); tokens.clear(); }

fn note_linear(kind: u8, a: i32, b: i32 = 0, c: i32 = 0) { if dead { return; } let was = barrier; fact(kind, a, 0, b, c); barrier = was; }
fn is_linear(t: i32) -> bool { return t >= 0 && (types[t].linear || types[t].holds > 0); }
fn part_count(t: i32) -> i32 { return max(types[t].holds, 1); }
fn plain_of(t: i32) -> i32 { return if t >= 0 && types[t].linear { types[t].twin } else { t }; }
fn is_marked(node: i64) -> bool { return node >= 0 && (nodes[node].flags & F_LINEAR) != 0; }
fn trusted_here() -> bool { return (fns[frames[frame].f].flags & FN_TRUSTED) != 0; }
fn is_token(v: Val) -> bool { return v.linear > 0 && linears[v.linear].kind == L_TOKEN; }

recursive fn add_parts(kind: u8, t: i32) {
    for f in types[t].fields..types[t].fields + types[t].field_count { if fields[f].linear >= 0 { if types[fields[f].type_id].holds > 0 { add_parts(kind, fields[f].type_id); } else { linears.push(Linear { kind: kind, name: fields[f].name, at: noted }); } } }
}
// Numbers for a new linear value, or for the linear fields of a struct.
fn new_linear(kind: u8, name: i32, t: i32) -> i32 {
    let first = linears.len; if types[t].holds > 0 { add_parts(kind, t); linears[first].whole = true; linears[first].count = types[t].holds; } else { linears.push(Linear { kind: kind, name: name, at: noted }); } return first as i32;
}
fn is_zero(op: i32) -> bool { return is_const(op) && const_value(op) == 0; }
// null or `[]`, which nobody has to give away.
fn is_nothing(v: Val) -> bool {
    if v.type_id == TY_NULL || v.type_id == TY_EMPTY { return true; } if v.type_id < TY_FIRST || v.kind != V_VALUE && v.kind != V_LEAVES { return false; }
    let c = types[v.type_id].class; return c == C_REF && types[v.type_id].optional && is_zero(leaf(v, 0)) || c == C_SLICE && is_zero(leaf(v, 1));
}
// A linear value goes to the numbers from `into` on in `work`, or to another function.
fn give_away(v: Val, into: i64, t: i32, node: i64) {
    if dead { return; } let nothing = v.linear == 0 && is_nothing(v); let whole = types[t].holds > 0;
    for k in 0..part_count(t) {
        let to: i32 = if into < 0 { 0 } else { work[into + k] };
        if nothing { if to > 0 { note_linear(X_EMPTY, to); } }
        else if v.linear > 0 && linears[v.linear].whole == whole { note_linear(X_MOVED, v.linear + k, to, if linears[v.linear].kind == L_SPOT { 1 } else { 0 }); }
        else if trusted_here() { if to > 0 { note_linear(X_HOLD, to); } }
        else { node_error(node, if v.linear == STORED || whole { "this stays in its place, which only lends it: get it with `take`, or `pop` from an array" } else { "a linear value is needed here, and this is none" }); return; }
    }
}
// The linear fields of a struct that was given away are empty.
recursive fn empty_out(v: Val, node: i64) {
    if v.kind != V_SLOTS && v.kind != V_MEMORY || dead { return; } let t = types[v.type_id];
    for f in t.fields..t.fields + t.field_count { if fields[f].linear >= 0 { let p = part(v, f, node); if types[p.type_id].holds > 0 { empty_out(p, node); } else { let at = parts.len; let ft = p.type_id; if is_link(ft) { fill(p, value_of(reference_to(types[ft].a, true), const64(0)), node, false); continue; } for i in 0..leaf_count(ft) { parts.push(Part { zero_of(leaf_type(ft, i)) }); } fill(p, if leaf_count(ft) == 1 { value_of(ft, parts[at].op) } else { Val { kind: V_LEAVES, type_id: ft, a: at as i32 } }, node, false); } } }
}
fn moves_out(v: Val, t: i32) -> bool { return types[t].holds > 0 && v.linear > 0 && !is_token(v) && !dead; }
fn empty_source(v: Val, node: i64) { for h in homes { if h.first == v.linear { empty_out(h.place, node); return; } } empty_out(v, node); }
// Which linear field of type t is at this offset, or from this leaf on.
recursive fn part_at(t: i32, at: i64, by_leaf: bool, to: i32) -> i32 {
    for f in types[t].fields..types[t].fields + types[t].field_count {
        if fields[f].linear < 0 { continue; } let ft = fields[f].type_id; let start: i64 = if by_leaf { fields[f].leaf } else { fields[f].offset }; let size: i64 = if by_leaf { types[ft].leaf_count } else { types[ft].size };
        if at < start || at >= start + size { continue; } if at == start && alike(ft, to) { return fields[f].linear; }
        if types[ft].holds > 0 { let inner = part_at(ft, at - start, by_leaf, to); if inner >= 0 { return fields[f].linear + inner; } }
    }
    return -1;
}
fn spot_at(address: i32, offset: i64, name: i32) -> i32 {
    for k in known_spots { if k.address == address && k.offset == offset { return k.id; } }
    let id = linears.len as i32; linears.push(Linear { kind: L_SPOT, name: name, at: noted }); known_spots.push(Known { address, offset, id }); return id;
}
recursive fn spots_of(t: i32, address: i32, offset: i64) {
    for f in types[t].fields..types[t].fields + types[t].field_count { if fields[f].linear >= 0 { let ft = fields[f].type_id; let at = offset + fields[f].offset; if types[ft].holds > 0 { spots_of(ft, address, at); } else { let id = spot_at(address, at, fields[f].name); work.push(id); } } }
}
// Puts the numbers of what this place holds into `work`, and gives the first index.
fn numbers_of(p: Val, name: i32 = -1) -> i64 {
    let first = work.len; let t = p.type_id; let n = part_count(t); if p.linear > 0 && linears[p.linear].whole == (types[t].holds > 0) { for k in 0..n { work.push(p.linear + k); } return first; }
    var address = p.a; var offset = p.offset; if p.kind == V_MEMORY { split_address(address, offset); }
    var i = homes.len - 1;
    while i >= 0 {
        let h = homes[i]; i--; if h.place.kind != p.kind { continue; } var k: i32 = -1;
        if p.kind == V_SLOTS { if p.a < h.place.a || p.a >= h.place.a + leaf_count(h.place.type_id) { continue; } k = if p.a == h.place.a && alike(t, h.place.type_id) { 0 } else { part_at(h.place.type_id, p.a - h.place.a, true, t) }; }
        else if p.kind == V_MEMORY {
            var base = h.place.a; var start = h.place.offset; split_address(base, start); if base != address || offset < start || offset >= start + types[h.place.type_id].size { continue; }
            k = if offset == start && alike(t, h.place.type_id) { 0 } else { part_at(h.place.type_id, offset - start, false, t) };
        }
        if k >= 0 { for j in 0..n { work.push(h.first + k + j); } return first; }
    }
    if p.kind != V_MEMORY { let id = new_linear(L_SPOT, name, t); for k in 0..n { work.push(id + k); } return first; }
    if types[t].holds > 0 { spots_of(t, address, offset); } else { let id = spot_at(address, offset, name); work.push(id); } return first;
}
fn name_at(node: i64) -> i32 { return if node >= 0 && (nodes[node].kind == N_MEMBER || nodes[node].kind == N_NAME) { nodes[node].name } else { -1 }; }

// A value that nobody has yet, such as what a call gives.
fn fresh(v: Val, t: i32) -> Val {
    if dead || v.kind == V_NONE { return v; } var r = v; r.type_id = plain_of(v.type_id); let id = new_linear(L_TOKEN, -1, t); tokens.push(id); r.linear = id; for k in 0..part_count(t) { note_linear(if is_nothing(v) { X_EMPTY } else { X_HOLD }, id + k); } return r;
}
fn end_tokens(mark: i64) { while tokens.len > mark { let id = tokens.pop(); for k in 0..linears[id].count { note_linear(X_OVER, id + k); } } }
fn make_home(place: Val, id: i32, owner: i64) { if (place.kind == V_SLOTS || place.kind == V_MEMORY) && types[place.type_id].holds > 0 { homes.push(Home { place: place, first: id, owner: owner as i32 }); } }
// The variable that was made last holds linear value `id`.
fn is_owner(id: i32) { let v = vars.len - 1; if linears[id].owner < 0 { for k in 0..linears[id].count { linears[id + k].owner = v as i32; } } vars[v].val.linear = id; if linears[id].whole { make_home(vars[v].val, id, v); } }
// It takes over what it was given, if that is linear. `marked`: its type says so.
fn take_over(v: Val, t: i32, marked: bool, kind: u8, node: i64) {
    let one = vars.len - 1; if !marked && !is_linear(t) && v.linear <= 0 { return; }
    if !marked && v.linear > 0 && !is_token(v) { node_error(node, "write the type of this variable if it takes over a linear value, or `.=` if it only looks at one"); return; }
    let id = new_linear(kind, vars[one].name, t); let at = work.len; for k in 0..part_count(t) { work.push(id + k); } give_away(v, at, t, node); work.resize(at);
    if moves_out(v, t) { if !types[t].flat { let own = copy_of(vars[one].val, node); vars[one].val = own; } empty_source(v, node); } is_owner(id);
}
// Lets go of what a function or variable gets by value.
recursive fn handed(v: Val, t: i32, node: i64) -> Val {
    give_away(v, -1, t, node); var r = v; if moves_out(v, t) { r = if types[t].flat { settle(v) } else { copy_of(v, node) }; empty_source(v, node); } r.linear = 0; return r;
}
// Writes to a place that can hold a linear value.
fn put_in(place: Val, v: Val, node: i64, fresh: bool) {
    if !linear_used || dead { fill(place, v, node, fresh); return; } let t = place.type_id; if !fresh && gathers(t) && !trusted_here() { node_error(node, "this would drop the linear values in the array"); return; }
    if place.linear <= 0 && !is_linear(t) { fill(place, v, node, fresh); return; }
    let at = numbers_of(place, name_at(if nodes[node].kind == N_ASSIGN { nodes[node].a as i64 } else { node })); if !fresh && !trusted_here() { for k in 0..part_count(t) { note_linear(X_FREE, work[at + k]); } }
    fill(place, v, node, fresh); give_away(v, at, t, node); if moves_out(v, t) { empty_source(v, node); } work.resize(at);
}
// A linear value that an array gets.
fn take_in(v: Val, t: i32, node: i64) { if linear_used && is_linear(t) { give_away(v, -1, t, node); } }
// A coroutine that waits can be copied or dropped, so it keeps none.
fn none_kept() { for i in 1..linears.len { if linears[i].kind != L_SPOT { note_linear(X_WAITS, i as i32); } } }
// The value of a block whose variables end: one of them gives it away.
fn leaves_with(v: Val, mark: i64, node: i64) -> Val {
    if v.linear <= 0 || is_token(v) || linears[v.linear].owner < mark || dead { return v; }
    var r = if types[v.type_id].flat { settle(v) } else { v }; let id = new_linear(L_TOKEN, -1, v.type_id); tokens.push(id); let at = work.len; for k in 0..linears[v.linear].count { work.push(id + k); } give_away(v, at, v.type_id, node); work.resize(at); r.linear = id; return r;
}

// What ends with its scope, or is left.
var held_name: i32 = -1;            // of the variable
recursive fn has_to_be_empty(place: Val, node: i64) {
    let t = types[place.type_id]; if dead || !gathers(place.type_id) { return; }
    if is_array(place.type_id) { let empty = unary(L_EQZ, view_of(place, node).len); if !to_c || held_name < 0 { check(empty, nodes[node].line, WHY_HELD); return; }
        var s: u8[>..] = []; format(s, name_text(held_name), " still holds linear values where its scope ends"); stop_unless(empty, s, node); return;
    }
    if t.class == C_STRUCT { for f in t.fields..t.fields + t.field_count { has_to_be_empty(part(place, f, node), node); } }
}
fn over(i: i64, way: i32) {
    let v = vars[i].val; if dead || v.linear == 0 || v.linear == STORED { return; } if v.linear <= GATHERS { held_name = vars[i].name; has_to_be_empty(v, GATHERS as i64 - v.linear); return; }
    if linears[v.linear].owner != i as i32 { return; } let t = v.type_id;
    if linears[v.linear].kind == L_CLAIM {
        // What it leads to must not keep anything.
        let what: i32 = if linears[v.linear].whole { -1 } else if types[t].class == C_REF { types[t].a } else { t };
        if what >= 0 && types[what].holds > 0 { let at = numbers_of(if types[t].class == C_REF { memory(what, leaf(v, 0), 0, ALIAS_ANY) } else { v }); for k in at..work.len { note_linear(X_CLAIM, v.linear, work[k]); } work.resize(at); } if !linears[v.linear].whole { return; }
    }
    for k in 0..linears[v.linear].count { note_linear(X_OVER, v.linear + k, way); }
}
fn end_vars(mark: i64) { var i = vars.len - 1; while i >= mark { over(i, 0); i--; } while homes.len > 0 && homes[homes.len - 1].owner >= mark { homes.pop(); } }
// A jump or return leaves what was made since then.
fn leave_linear(mark: i64, from: i64) {
    if !linear_used || dead { return; } var i = vars.len - 1; while i >= mark { over(i, 1); i--; } for k in from..tokens.len { let id = tokens[k]; for j in 0..linears[id].count { note_linear(X_OVER, id + j, 1); } }
}
// What a function that isn't expanded can have filled again.
fn may_fill(x: i32) {
    let f: i64 = instances[x].f; var given = false; for i in 0..fns[f].param_count { let t = type_lists[instances[x].params + 1 + i]; if t >= 0 && types[t].class == C_REF && !types[t].fixed && leads_to_linear(types[t].a) { given = true; } }
    for k in known_spots { filled.clear(); if can_fill(f, linears[k.id].name, given) { note_linear(X_FILLED, k.id); } }
}
var leads_linear: u8[>..] = [];       // for each type, 1: no, 2: yes
recursive fn leads_to_linear(t: i32) -> bool {
    if t < TY_FIRST { return false; } if leads_linear.len < types.len { leads_linear.resize(types.len, 0); } if leads_linear[t] != 0 { return leads_linear[t] == 2; } leads_linear[t] = 1;
    let c = types[t].class; var found = types[t].holds > 0 || gathers(t); if !found && (c == C_REF || is_array(t)) { found = leads_to_linear(types[t].a); }
    if !found && c == C_STRUCT { for f in types[t].fields..types[t].fields + types[t].field_count { if leads_to_linear(fields[f].type_id) { found = true; } } }
    leads_linear[t] = if found { 2 } else { 1 }; return found;
}
// What a function's text writes to, and whom it calls.
struct Deed { kind: u8, name: i32 }
let D_FIELD: u8 = 1; let D_ELEMENT: u8 = 2; let D_PARAM: u8 = 3; let D_CALL: u8 = 4; let D_USE: u8 = 5;      // the last: of a variable, as an argument
struct Deeds { first: i32 = -1, count: i32 = 0 }
var deeds: Deed[>..] = []; var deeds_of: Deeds[>..] = []; var filled: i32[>..] = [];
fn read_deeds(f: i64) {
    if deeds_of.len < fns.len { deeds_of.resize(fns.len, Deeds {}); } if deeds_of[f].first >= 0 { return; } let first = deeds.len;
    if (fns[f].flags & FN_EXTERN) == 0 {
        let first_node = nodes.len; let first_events = events.len; let own = bodies[f].node < 0; if own { parse_body(f); }
        for i in bodies[f].first_event..bodies[f].last_event {
            let e = events[i]; if e.callee == E_CALL { deeds.push(Deed { D_CALL, e.name }); continue; } if e.callee >= 0 { if e.callee < W_PUSH || e.callee > W_LAST_BUILTIN { deeds.push(Deed { D_CALL, e.callee }); } deeds.push(Deed { D_USE, e.name }); continue; } if e.callee != E_ASSIGN { continue; }
            if e.position > 0 { deeds.push(Deed { D_FIELD, e.position - 1 }); } else if e.position < 0 { deeds.push(Deed { D_ELEMENT, e.name }); } else { var p: i64 = fns[f].params; while p >= 0 { if nodes[p].name == e.name && is_reference(p) { deeds.push(Deed { D_PARAM, e.name }); } p = nodes[p].next; } }
        }
        if own { nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; }
    }
    deeds_of[f] = Deeds { first as i32, (deeds.len - first) as i32 };
}
fn is_linear_global(name: i32) -> bool { let g = if name >= 0 { find_global(name) } else { -1 }; return g >= 0 && globals[g].kind == G_VAR && globals[g].resolved >= 0 && leads_to_linear(globals[g].resolved); }
// Whether the function can write to a linear field with this name, as far as its
// text tells. `given`: it gets something that leads to linear values.
recursive fn can_fill(f: i64, name: i32, given: bool) -> bool {
    for g in filled { if g == f as i32 { return false; } } filled.push(f as i32); read_deeds(f); let r = deeds_of[f]; let outer = here; here = fns[f].space; defer here = outer; var more = given;
    for i in r.first..r.first + r.count { if (deeds[i].kind == D_USE || deeds[i].kind == D_ELEMENT) && is_linear_global(deeds[i].name) { more = true; } }
    for i in r.first..r.first + r.count {
        let d = deeds[i]; if d.kind == D_FIELD && (d.name == name || holds_one(d.name)) || (d.kind == D_ELEMENT || d.kind == D_PARAM) && more { return true; }
        if d.kind != D_CALL { continue; } if d.name == W_REPLACE && more { return true; }
        var g = find_functions(d.name); while g >= 0 { if can_fill(g, name, more) { return true; } g = fns[g].next; }
    }
    return false;
}
// Whether a field with this name is a struct with linear fields.
fn holds_one(name: i32) -> bool { for f in fields { if f.name == name && f.type_id >= TY_FIRST && types[f.type_id].holds > 0 { return true; } } return false; }

// ---- the check ---------------------------------------------------------------------------

let IS_HELD: u8 = 1; let IS_GONE: u8 = 2; let IS_EMPTY: u8 = 4;      // on some way here, on some way, on all
struct Meeting { label: i32, at: i64, loops_to: i64 = -1, reached: bool = false }
var meetings: Meeting[>..] = []; var states: u8[>..] = []; var now_ops: i32[>..] = [];
fn meet_states(a: u8, b: u8) -> u8 { return (a | b) & 3 | a & b & 4; }
// What holds now is so at the label too. Gives whether that is news.
fn arrives(w: i64) -> bool {
    let at = meetings[w].at; let n = linears.len; var news = !meetings[w].reached; for i in 0..n { let s = if meetings[w].reached { meet_states(states[at + i], states[i]) } else { states[i] }; if s != states[at + i] { news = true; states[at + i] = s; } } meetings[w].reached = true; return news;
}
fn find_meeting(label: i32) -> i64 { var w = meetings.len - 1; while w >= 0 && meetings[w].label != label { w--; } return w; }
fn tell_linear(id: i32, at: i32, before: const u8[:], after: const u8[:]) {
    if linears[id].told { return; } linears[id].told = true; var s: u8[>..] = []; s.append(before); if linears[id].name >= 0 { s.append("`"); s.append(name_text(linears[id].name)); s.append("`"); } else { s.append("this linear value"); } s.append(after); error_at(at, s);
}
fn found_null(op: i32) { if op > 0 { for i in 1..linears.len { if now_ops[i] == op { states[i] = states[i] & 2 | 4; } } } }
fn check_linear(x: i32) {
    if linears.len < 2 || errors > 0 { return; } let n = linears.len; states.clear(); states.resize(n, 0); now_ops.clear(); now_ops.resize(n, -1); meetings.clear();
    var i: i64 = traced[x].first; var held: u8[>..] = [];
    while i < traced[x].end {
        let f = trace[i]; i++; if f.kind < X_BLOCK { continue; }
        if f.kind == X_BLOCK || f.kind == X_LOOP { let at = states.len; states.resize(at + n, 0); meetings.push(Meeting { label: f.a, at: at, loops_to: if f.kind == X_LOOP { i } else { -1 } }); if f.kind == X_LOOP { arrives(meetings.len - 1); } continue; }
        if f.kind == X_JUMP || f.kind == X_END {
            let w = find_meeting(f.a); if w < 0 { continue; } let back = meetings[w].loops_to;
            if f.kind == X_END && f.b == 1 && back >= 0 { continue; }
            held.clear(); held.append(states[0..n]); if f.kind == X_JUMP { found_null(f.c); }
            if f.kind == X_END && back < 0 { if f.b == 0 { arrives(w); } if meetings[w].reached { for k in 0..n { states[k] = states[meetings[w].at + k]; } } states.resize(meetings[w].at); meetings.resize(w); continue; }
            let news = arrives(w);
            if back >= 0 && news { for k in 0..n { states[k] = states[meetings[w].at + k]; } states.resize(meetings[w].at + n); meetings.resize(w + 1); i = back; continue; }
            for k in 0..n { states[k] = held[k]; } if f.kind == X_JUMP { found_null(f.start); } continue;
        }
        if f.kind < X_HOLD { continue; } let id = f.a; let s = states[id]; let kind = linears[id].kind;
        if f.kind == X_HOLD { states[id] = IS_HELD; }
        else if f.kind == X_EMPTY { states[id] = IS_EMPTY; }
        else if f.kind == X_ASKED { if f.b > 0 { now_ops[id] = f.b; } if (s & IS_GONE) != 0 { tell_linear(id, f.at, "", if (s & IS_HELD) != 0 { " was given away before on one way here" } else { " was given away before" }); } }
        else if f.kind == X_MOVED {
            if (s & IS_GONE) != 0 { tell_linear(id, f.at, "", if (s & IS_HELD) != 0 { " was given away before on one way here" } else { " was given away before" }); }
            states[id] = if f.c == 1 { IS_EMPTY } else if s == IS_EMPTY { IS_EMPTY } else { IS_GONE }; if f.b > 0 { states[f.b] = if s == IS_EMPTY { IS_EMPTY } else { IS_HELD }; }
        }
        else if f.kind == X_FREE { if if kind == L_SPOT { (s & IS_EMPTY) == 0 } else { (s & IS_HELD) != 0 } { tell_linear(id, f.at, "this would drop the linear value of ", if kind == L_SPOT { ", if it has one: use `replace`" } else { "" }); } }
        else if f.kind == X_CLAIM { if (s & IS_HELD) != 0 && (states[f.b] & IS_EMPTY) == 0 { tell_linear(f.b, f.at, "", " can still hold a linear value when what it is a field of ends: get it with `take` first"); } }
        else if f.kind == X_WAITS { if (s & IS_HELD) != 0 { tell_linear(id, f.at, "", " holds a linear value: a suspended coroutine may be dropped or copied"); } }
        else if f.kind == X_FILLED { states[id] = 0; }
        else if f.kind == X_OVER {
            if (s & IS_HELD) != 0 { if kind == L_TOKEN { tell_linear(id, f.at, "", " is dropped here"); } else { tell_linear(id, if f.b == 1 { f.at } else { linears[id].at }, "", if (s & IS_GONE) != 0 { " is given away on one way and not on another" } else if f.b == 1 { " still holds a linear value, which has to be given away before this" } else { " still holds a linear value at its end, which has to be given away before" }); } }
            if f.b == 0 { states[id] = 0; }
        }
    }
}
