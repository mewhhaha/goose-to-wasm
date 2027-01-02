// Blocks that cannot be copied into the function that calls them, because it
// calls itself, and functions inside functions that call themselves. Both
// become functions of the module. They get the address of the frame that their
// names live in, and what is held in variables is there during the call.
import lower;
import linear;

let V_CLOSURE: u8 = 11;            // alias: which one, a: the address of its frame
let IN_FRAME: i32 = -2;            // where a captured name is: at an offset in the frame,
let BEHIND: i32 = -3;              // at the address that is in the frame there, or
let KNOWN: i32 = -4;               // a number that never changes
let CLOSURE_CODE: i32 = -10;       // in the types that a function is made for: a closure,
let FUNCTION_CODE: i32 = -10000000;    // or a function of the program

// For the lifetime checks: the place that it belongs to, by its number among those
// that closures share or as -1 - g for a global, the type of that place, and its
// offset there. Or the place has a reference to it.
struct Captured { name: i32, mutable: bool, val: Val, entry: i32 = 0, shared: i32 = 0, place: i32 = 0, start: i32 = 0, kept: bool = false, lent: bool = false }
struct Closure { lambda: i32, maker: i32, f: i32, first: i32, last: i32, params: i32, results: i32, exits: i32 = 0, exits_end: i32 = 0, leaves: bool = true }
// Where a `return` in its text leads: to a function that is made together with
// the one that it was written in, or through the closure that made this one.
struct Exit { name: i32, closure: i32, outer: i32, behind: i64, frame: i32, results: i32, offset: i64, inner: i64 = -1, number: i64, kept: i32 = 0, place: i32 = 0 }
struct ExitRoom { frame: i32, offset: i64, stack: i64 }
var exit_rooms: ExitRoom[>..] = [];    // of the function that is made
// While a return leaves functions on its way: which exit it takes and the frame
// of the function that returns. Every call that can end like that is followed by
// a look at it.
var leaves_through: bool = false;     // the call that is made can end by a return to a function further out
fn leaving_place() -> i32 { if all.leaving_at == 0 { lock(); if all.leaving_at == 0 { let room = new_static(P_ROOM, 0, 16); fence(); all.leaving_at = room; } unlock(); } fence(); return const64(all.leaving_at); }
fn leaving(offset: i64) -> i32 { return load(leaving_place(), offset, TY_I64, ALIAS_ANY); }
fn set_leaving(exit: i32, base: i32) {
    store(leaving_place(), 0, TY_I64, ALIAS_ANY, exit); store(leaving_place(), 8, TY_I64, ALIAS_ANY, base);
}
var maker_env: i32 = -1;
struct Spill { kind: u8, a: i32, offset: i64, type_id: i32, back: bool, fresh: bool, from: i32 }
struct Making { lambda: i32, frame: i64, id: i32 }
var spills: Spill[>..] = [];       // of the function that is made: where its variables go for a call
var makings: Making[>..] = [];     // for the call that is made
var envs: i32[>..] = [];           // of the call: addresses of frames
var env_ids: i32[>..] = [];        // and whose they are
var env_first: i64 = 0;            // where those of this call begin: others are for a call around it
var making_first: i64 = 0;
var learning: bool = false;

fn is_code(v: Val) -> bool { return v.kind == V_LAMBDA || v.kind == V_FUNCTION || v.kind == V_CLOSURE; }
fn is_kept(v: Val) -> bool { return v.kind == V_LAMBDA && nodes[v.a].op == 2; }

// Puts a value in the frame and says where. The same one always gets the same place.
fn spill(v: Val, mutable: bool) -> Val {
    for s, i in spills { if s.kind == v.kind && s.a == v.a && s.type_id == v.type_id { spills[i].fresh = true; let place = memory(s.type_id, frame_op, s.offset, ALIAS_ANY, s.from); fill(place, v, 0, true); return place; } }
    let place = room_for(v.type_id); frame_stays(); fill(place, v, 0, true);
    spills.push(Spill { kind: v.kind, a: v.a, offset: place.offset, type_id: v.type_id, back: mutable && v.kind == V_SLOTS, fresh: true, from: place.from }); return place;
}
// What the call may have changed.
fn after_call() {
    for s, i in spills { if !s.fresh { continue; } spills[i].fresh = false; if s.back { fill(Val { kind: V_SLOTS, type_id: s.type_id, a: s.a }, memory(s.type_id, frame_op, s.offset, ALIAS_ANY, s.from), 0, true); } }
}
fn capture(v: Var, own: i64) -> Captured {
    var to = v.val; if to.linear > 0 && !dead { error_at(max(noted, 0), "a block that is made as a function of its own can't use a linear value"); } to.linear = 0; let old = to; var from: i32 = 0; var kept = false;
    if to.kind == V_MEMORY {
        from = to.from; length_changes(to); if to.a == frame_op { to.a = IN_FRAME; }
        else if is_const(to.a) { to.offset += const_value(to.a); to.a = KNOWN; }
        else { let at = spill(value_of(TY_I64, address_of(to)), false); to.offset = at.offset; to.a = BEHIND; if from != 0 && !is_shared(from) { fact(X_STORE, at.from, 0, whence(old), old.type_id); from = at.from; kept = true; } }
    } else if to.kind == V_VALUE && is_const(to.a) && !is_float(to.type_id) { to.offset = const_value(to.a); to.a = KNOWN; }
    else if to.kind == V_VALUE || to.kind == V_LEAVES || to.kind == V_SLOTS { to = spill(to, v.mutable); to.a = IN_FRAME; from = to.from; }
    else if to.kind == V_LAMBDA { let id = made_for(to); to = Val { kind: V_CLOSURE, a: IN_FRAME, alias: if id == own { -1 } else { id as i32 } }; }
    else if to.kind == V_CLOSURE { if to.a == frame_op { to.a = IN_FRAME; } else { to.offset = spill(value_of(TY_I64, to.a), false).offset; to.a = BEHIND; } }
    var one = Captured { name: v.name, mutable: v.mutable, val: to, lent: v.lent }; if from == 0 { return one; }
    let e = trace[from]; one.entry = from; one.place = e.c; one.kept = kept; if !kept { one.start = e.start - (if to.a == IN_FRAME { 0 } else { old.offset as! i32 }); } one.shared = if e.kind == X_GLOBAL { -1 - e.a } else if e.kind == X_PARAM { e.a - SHARED + 1 } else { e.d };
    return one;
}
fn is_shared(from: i32) -> bool { let e = trace[from]; return e.kind == X_LOCAL || e.kind == X_GLOBAL || e.kind == X_PARAM && e.a >= SHARED; }
fn made_for(v: Val) -> i64 { for k in making_first..makings.len { let m = makings[k]; if m.lambda == v.a && m.frame == v.offset { return m.id; } } return -1; }

// A block, as a function of its own.
recursive fn closure_of(v: Val, node: i64) -> Val {
    if v.kind != V_LAMBDA { return v; }
    let done = made_for(v); if done >= 0 { return Val { kind: V_CLOSURE, a: frame_op, alias: done as i32 }; }
    lock(); let r = new_closure(v, node); unlock(); return r;
}
var blocks_made: i64 = 0;
recursive fn new_closure(v: Val, node: i64) -> Val {
    if closures.len > 5000 { return wrong(node, "blocks inside blocks without end"); }
    let id = closures.len; let lambda = nodes[v.a]; let outer = frame; let outer_here = here; let outer_scope = scope; scope = scope_of(v); frame = v.offset as i32; here = frames[frame].space;
    // Its place among the closures is kept, as those inside it come later.
    fns.push(Fn { name: intern(" block") as i32, space: here, flags: FN_RECURSIVE, line: lambda.line, params: lambda.b, results: lambda.c, body: lambda.a, first_event: (lambda.value >> 32) as i32, last_event: (lambda.value & 0xffffffff) as i32, closure: id as i32 });
    blocks_made++; bodies.resize(fns.len, Body {}); bodies[fns.len - 1] = Body { lambda.a, (lambda.value >> 32) as i32, (lambda.value & 0xffffffff) as i32 };
    closures.push(Closure { lambda: v.a, maker: maker, f: fns.len as i32 - 1, first: 0, last: 0, params: -1, results: -1 }); makings.push(Making { v.a, v.offset, id as i32 });
    let from = work.len;
    var p: i64 = lambda.b; while p >= 0 && (lambda.flags & F_VAR) != 0 { let t: i32 = if nodes[p].a >= 0 && nodes[nodes[p].a].kind != N_TFN { type_of(nodes[p].a) } else { -1 }; work.push(t); p = nodes[p].next; }
    let params = find_list(work[from..]); work.resize(from);
    p = lambda.c; while p >= 0 { let t = type_of(p); work.push(t); p = nodes[p].next; } let results = if lambda.op != 0 && work.len > from { find_list(work[from..]) } else { -1 }; work.resize(from);
    // Every name in its text that is a variable here.
    for i in lambda.name as i64..lambda.d as i64 {
        let n = nodes[i]; if n.name < 0 || n.kind == N_LAMBDA { continue; } let x = find_var(n.name); if x < 0 { continue; }
        var has = false; for w in from..work.len { if work[w] == x as i32 { has = true; } } if has { continue; } if !is_nested(x) { work.push(x as i32); continue; }
        // And the others that the name means.
        let some = choices.len; add_choices(x, n.name); var w: i64 = locals[n.name]; let to = work.len; while w >= 0 { for c in choices[some..] { if vars[w].frame == frame && vars[w].val.kind == c.kind && lambda_of(vars[w].val) == lambda_of(c) { work.push(w as i32); break; } } w = vars[w].previous; }
        choices.resize(some); var a = to; var b = work.len - 1; while a < b { let t = work[a]; work[a] = work[b]; work[b] = t; a++; b--; }
    }
    let last = work.len; var i = from;
    while i < last { let inner = vars[work[i]].val; if inner.kind == V_LAMBDA { closure_of(inner, node); } i++; }
    let first = captured.len;
    for k in from..last {
        if vars[work[k]].once { let name = vars[work[k]].name; for i in lambda.name as i64..lambda.d as i64 { let n = nodes[i]; if n.kind == N_ASSIGN && nodes[n.a].kind == N_NAME && nodes[n.a].name == name { node_error(i, "this runs more than once and would give a `let` its value again:", name); break; } } }
        mark_given(work[k]); let one = capture(vars[work[k]], id); captured.push(one); }
    work.resize(from); frame = outer; here = outer_here; scope = outer_scope;
    var same = -1; let count = captured.len - first; let first_exit = exits.len; find_exits(v, id);
    for c, j in closures { if j < id && c.maker == maker && c.lambda == v.a && c.last - c.first == count as i32 && c.params == params && same_names(c.first, first, count) && same_exits(c.exits, first_exit, c.exits_end) { same = j; break; } }
    if same >= 0 && closures.len == id + 1 {
        for i in 0..count { share(first + i, captured[closures[same].first + i].shared); }
        keep_results(closures[same].exits, closures[same].exits_end); captured.resize(first); exits.resize(first_exit); closures.pop(); for m, j in makings { if m.id == id as i32 { makings[j].id = same as i32; } }
        return Val { kind: V_CLOSURE, a: frame_op, alias: same as i32 };
    }
    keep_results(first_exit, exits.len); closures[id].exits = first_exit as i32; closures[id].exits_end = exits.len as i32;
    let group = closures.len - id;
    if group > 1 && exits.len == first_exit {
        // Functions that name each other were made together, and can be the same ones as before together.
        closures[id].first = first as i32; closures[id].last = captured.len as i32; closures[id].params = params;
        for c, j in closures {
            if j + group > id { break; } if c.maker != maker || c.lambda != v.a { continue; } var all_same = true;
            for k in 0..group { let x = closures[j + k]; let y = closures[id + k]; if x.lambda != y.lambda || x.maker != y.maker || x.params != y.params || x.last - x.first != y.last - y.first || x.exits != x.exits_end || y.exits != y.exits_end || !same_names(x.first, y.first, y.last - y.first, id - j, id) { all_same = false; break; } }
            if !all_same { continue; }
            for k in 0..group { let x = closures[j + k]; let y = closures[id + k]; for i in 0..y.last - y.first { share(y.first + i, captured[x.first + i].shared); } }
            closures.resize(id); for m, at in makings { if m.id >= id { makings[at].id = m.id - (id - j) as! i32; } } return Val { kind: V_CLOSURE, a: frame_op, alias: j as i32 };
        }
    }
    for i in first..captured.len { share(i, 0); }
    closures[id].first = first as i32; closures[id].last = captured.len as i32; closures[id].params = params; closures[id].results = results;
    var leaves = exits.len > first_exit; for c in captured[first..] { if c.val.kind == V_CLOSURE && c.val.alias >= 0 && closures[c.val.alias].leaves { leaves = true; } } closures[id].leaves = leaves;
    return Val { kind: V_CLOSURE, a: frame_op, alias: id as i32 };
}
// `moved`: how far the numbers of those from `from` on are from the ones that they are compared with.
fn same_names(a: i64, b: i64, count: i64, moved: i64 = 0, from: i64 = 0) -> bool {
    for i in 0..count { let x = captured[a + i]; let y = captured[b + i]; if x.name != y.name || x.val.kind != y.val.kind || x.val.type_id != y.val.type_id || x.val.kind == V_CLOSURE && x.val.alias != (if moved > 0 && y.val.alias >= from { y.val.alias - moved as! i32 } else { y.val.alias }) || x.val.a != y.val.a || x.val.offset != y.val.offset || x.start != y.start || x.place != y.place || x.kept != y.kept || y.shared != 0 && y.shared != x.shared { return false; } }
    return true;
}
fn same_exits(a: i64, b: i64, end: i64) -> bool {
    if end - a != exits.len - b { return false; }
    for i in 0..end - a { let x = exits[a + i]; let y = exits[b + i]; if x.name != y.name || x.outer != y.outer || x.behind != y.behind || x.frame != y.frame || x.inner != y.inner || x.offset != y.offset { return false; } }
    return true;
}
fn find_exits(v: Val, id: i64) {
    let lambda = nodes[v.a]; let first = exits.len; let plain = lambda.op == 0;
    for i in lambda.name as i64..lambda.d as i64 {
        let n = nodes[i]; if n.kind != N_RETURN || n.name < 0 && !plain { continue; }
        var has = false; for e in exits[first..] { if e.name == n.name { has = true; } } if has { continue; }
        var at = v.offset as i32; if n.name >= 0 { while at > 0 && (!is_named(frames[at].f, n.name) || !frames[at].expanded) { at = frames[at].parent; } }
        let c: i64 = if frames[at].expanded { -1 } else { fns[frames[at].f].closure }; var one = Exit { name: n.name, closure: id as i32, outer: -1, behind: 0, frame: at, results: frames[at].results, offset: 0, number: 0 };
        let l: i64 = if n.name < 0 { inner_function(at) } else { inner_named(n.name) };
        if l >= 0 { one.inner = l; one.results = if loops[l].kinds < 0 { -1 } else { types_in(loops[l].kinds) }; one.offset = frame_room(room_of(one.results)); open_room(one.results, one.offset); outlives(0); }
        else if c >= 0 && (if n.name < 0 { nodes[closures[c].lambda].op == 0 } else { !is_named(frames[at].f, n.name) }) {
            for k in closures[c].exits as i64..closures[c].exits_end { if exits[k].name == n.name { one.outer = k as i32; } } if one.outer < 0 { continue; }
            one.behind = spill(value_of(TY_I64, maker_env), false).offset;
        } else if n.name >= 0 && !is_named(frames[at].f, n.name) { continue; }
        else { one.offset = exit_room(at); }
        one.number = new_static(P_NUMBER, 0, 0); exits.push(one);
    }
}
fn room_of(results: i32) -> i64 { var size = 0; if results >= 0 { for i in 0..type_lists[results] { size += types[type_lists[results + 1 + i]].size + 15 & -16; } } return size; }
fn types_in(kinds: i64) -> i32 { var list: i32[>..] = []; var k = kinds; while k >= 0 { list.push(type_of(k)); k = nodes[k].next; } return find_list(list); }
// The places of the results are shared with the closure, by numbers from `kept` on, so that what their references lead to is known.
fn keep_results(from: i64, end: i64) {
    for k in from..end {
        let e = exits[k]; if e.results < 0 || e.outer >= 0 || dead { continue; } let count: i64 = type_lists[e.results]; var any = false; for i in 0..count { if keeps_refs(type_lists[e.results + 1 + i]) { any = true; } } if !any { continue; }
        lock(); if e.kept == 0 { exits[k].kept = shared_last.len as i32 + 1; for i in 0..count { shared_last.push(-1); } } let number: i64 = exits[k].kept; var offset = e.offset;
        for i in 0..count { let t = type_lists[e.results + 1 + i]; let at = note_local(t, 1, offset); if i == 0 { exits[k].place = at; } trace[at].d = (number + i) as! i32; shared_places.push(SharedPlace { at, shared_last[number + i - 1] }); shared_last[number + i - 1] = shared_places.len as i32 - 1; offset += types[t].size + 15 & -16; }
        unlock();
    }
}
// Where the values wait that a function returns this way.
fn exit_room(at: i32) -> i64 {
    for r in exit_rooms { if r.frame == at { let top = stack_top; stack_top = r.stack; open_room(frames[at].results, r.offset); stack_top = top; return r.offset; } }
    let room = frame_room(room_of(frames[at].results)); exit_rooms.push(ExitRoom { at, room, stack_top }); open_room(frames[at].results, room); outlives(0); return room;
}
// Their arrays are this function's, as what is deferred on the way makes some of its own.
fn open_room(results: i32, room: i64) {
    var offset = room; if results >= 0 && !dead { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; if types[t].owner { open_arrays(memory(t, frame_op, offset, ALIAS_ANY)); } offset += types[t].size + 15 & -16; } }
}
// `return` out of a closure: leaves the values with the function that returns,
// and tells every function on the way.
fn exit_of(name: i32) -> i64 { let c: i64 = fns[frames[0].f].closure; if c >= 0 { for k in closures[c].exits as i64..closures[c].exits_end { if exits[k].name == name { return k; } } } return -1; }
recursive fn take_exit(k: i64, first: i64, node: i64) {
    var last = k; while exits[last].outer >= 0 { last = exits[last].outer; } let e = exits[last]; let count: i64 = if e.results >= 0 { type_lists[e.results] } else { 0 };
    let from = open_vals.len;
    if first >= 0 && count == 0 { expr(first, -1); if e.results < 0 { node_error(node, "write the type of the result"); } }
    else if first >= 0 && nodes[first].next < 0 && count > 1 { let v = expr(first, -1); if v.kind == V_MANY { for i in 0..v.offset { open_vals.push(multi[v.a + i]); } } }
    else { var a = first; var i = 0; while a >= 0 && i < count { let t = type_lists[e.results + 1 + i]; let v = expr(a, t); open_vals.push(if types[t].flat { convert(v, t, a) } else { hold(v, nodes[a].next) }); a = nodes[a].next; i++; } }
    if dead { open_vals.resize(from); return; }
    var at = k; var base = maker_env;
    while exits[at].outer >= 0 { base = load(base, exits[at].behind, TY_I64, ALIAS_ANY); at = exits[at].outer; }
    set_leaving(const64(exits[at].number), base);
    var offset = e.offset; for i in 0..min(count, open_vals.len - from) { let t = type_lists[e.results + 1 + i]; let place = memory(t, base, offset, ALIAS_ANY, if e.kept > 0 { fact(X_PARAM, SHARED + e.kept - 1 + i as i32, 0, 0, t, offset) } else { 0 }); fill(place, open_vals[from + i], node, true); offset += types[t].size + 15 & -16; }
    open_vals.resize(from); defers_on_the_way(); return_nothing();
}
// `return` from a function that only called this one: its results wait in a
// place of their own, and every call looks whether somebody left.
struct FarRoom { name: i32, results: i32, address: i64, number: i64, viewed: bool = false }      // viewed: who gets them keeps the references
fn far_room(name: i32, known: i32) -> i64 { lock(); let r = find_far_room(name, known); unlock(); return r; }
fn find_far_room(name: i32, known: i32) -> i64 {
    let f = find_functions(name); if f < 0 { return -1; } for r, i in far_rooms { if r.name == fns[f].name && (known == -2 || known == r.results) { return i; } }
    let at = enter_text(fns[f].space); let results = if known != -2 { known } else if fns[f].results < 0 { -1 } else { types_in(fns[f].results) }; leave_type(at);
    let one = FarRoom { fns[f].name, results, new_static(P_ROOM, 0, room_of(results)), new_static(P_NUMBER, 0, 0) }; far_rooms.push(one); var offset = 0;
    if results >= 0 { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; open_static(memory(t, const64(one.address), offset, ALIAS_ANY), false); offset += types[t].size + 15 & -16; } }
    return far_rooms.len - 1;
}
// Who returns from a generic function doesn't know its types: numbers wait as
// wide as they can be, and arrays as ones that could grow.
fn waiting_type(t: i32) -> i32 { let b = types[t].base; return if is_integer(t) { TY_I64 } else if is_float(t) { TY_F64 } else if is_array(t) { grow_of(types[types[t].a].base) } else { b }; }
fn waiting_types(results: i32) -> i32 { if results < 0 { return -1; } var list: i32[>..] = []; for i in 0..type_lists[results] { list.push(waiting_type(type_lists[results + 1 + i])); } return find_list(list); }
fn waiting_types_of(from: i64) -> i32 { var list: i32[>..] = []; for v in open_vals[from..] { list.push(waiting_type(v.type_id)); } return find_list(list); }
// Slices in an array wait as they are and as arrays: the other function can want either.
fn with_slices(results: i32, own: bool) -> i32 {
    if results < 0 { return -1; } var list: i32[>..] = [];
    for i in 0..type_lists[results] {
        var t = type_lists[results + 1 + i]; let a = types[t].a;
        if types[t].class == C_GROW && own && types[a].class == C_SLICE { t = grow_of(grow_of(types[a].a)); } else if types[t].class == C_GROW && !own && types[a].class == C_GROW { let s = slice_of(types[a].a, true); t = grow_of(types[s].base); } list.push(t);
    }
    return find_list(list);
}
fn is_loose(f: i64) -> bool { var g: i64 = fns[f].generics; while g >= 0 { var k: i64 = fns[f].results; while k >= 0 { if mentions(k, nodes[g].name) { return true; } k = nodes[k].next; } g = nodes[g].next; } return false; }
recursive fn return_loose(name: i32, first: i64, node: i64) {
    let from = open_vals.len; var a = first; while a >= 0 { let v = expr(a, -1); if v.kind == V_MANY { for i in 0..v.offset { open_vals.push(multi[v.a + i]); } } else { open_vals.push(hold(v, nodes[a].next)); } a = nodes[a].next; }
    if !dead {
        note_leave(name); let results = waiting_types_of(from); let r = far_room(name, results); for v, i in open_vals[from..] { note_carried(v, v.type_id, r); } let room = far_rooms[r]; var offset = 0;
        for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; let v = open_vals[from + i]; let place = memory(t, const64(room.address), offset, ALIAS_ANY); fill(place, if is_plain(t) { value_of(t, convert_number(leaf(v, 0), v.type_id, t)) } else { v }, node, true); offset += types[t].size + 15 & -16; }
        let owned = with_slices(results, true); if owned != results {
            let other = far_room(name, owned); let place = memory(type_lists[owned + 1], const64(far_rooms[other].address), 0, ALIAS_ANY); let v = open_vals[from];
            if types[v.type_id].class == C_FIXED { if is_packed(place.type_id) { has_packed(); unpack(place); } set_length(place, const64(0)); for i in 0..types[v.type_id].count { push_value(place, settle(element(view_of(v, node), const64(i))), node); } }
        }
        set_leaving(const64(room.number), frame_op); defers_on_the_way(); return_nothing();
    }
    open_vals.resize(from);
}
recursive fn return_far(name: i32, first: i64, node: i64) {
    let target = find_functions(name); if target >= 0 && is_loose(target) { return_loose(name, first, node); return; }
    let r = far_room(name, -2); if r < 0 { node_error(node, "unknown function", name); return; } let room = far_rooms[r]; var a = first; var offset = 0; let from = open_vals.len;
    if a >= 0 && nodes[a].next < 0 && room.results >= 0 && type_lists[room.results] > 1 { let v = expr(a, -1); if v.kind == V_MANY { for i in 0..v.offset { open_vals.push(multi[v.a + i]); } } }
    else if room.results >= 0 { for i in 0..type_lists[room.results] { if a < 0 { break; } let t = type_lists[room.results + 1 + i]; let v = expr(a, t); open_vals.push(if types[t].flat { convert(v, t, a) } else { hold(v, nodes[a].next) }); a = nodes[a].next; } }
    else if a >= 0 { expr(a, -1); }
    if !dead { note_leave(name); for v, i in open_vals[from..] { note_carried(v, type_lists[room.results + 1 + i], r); } }
    for i in 0..open_vals.len - from { let t = type_lists[room.results + 1 + i]; if dead { break; } fill(memory(t, const64(room.address), offset, ALIAS_ANY), open_vals[from + i], node, true); offset += types[t].size + 15 & -16; }
    open_vals.resize(from); if dead { return; } set_leaving(const64(room.number), frame_op); defers_on_the_way(); return_nothing();
}
// What they call must not think that somebody left.
recursive fn defers_on_the_way() {
    if defers.len == 0 { return; } let who = leaving(0); let whose = leaving(8); set_leaving(const64(0), frame_op); run_defers(0); if !dead { set_leaving(who, whose); }
}
fn who_catches(name: i32) -> i32 { var at = frames.len as i32 - 1; while at >= 0 && !(is_named(frames[at].f, name) && fns[frames[at].f].closure < 0) { at--; } return at; }
// What goes with such a return, which ends all between here and there.
fn note_carried(v: Val, t: i32, room: i64) {
    if !keeps_refs(v.type_id) || !keeps_refs(t) { return; } let r = room as i32;
    if v.kind == V_MEMORY { let from = whence(v); fact(X_CARRY, from, 0, r, v.type_id); } else if types[v.type_id].flat { for k in 0..leaf_count(v.type_id) { let from = leaf_from(v, k); if from != 0 { fact(X_CARRY, from, 0, r); } } }
}
fn note_leave(name: i32) { for one, i in far_names { if one == name { note_quiet(X_LEAVE, i as i32); } } }
// Goes back when somebody else returns: the values of this function don't matter.
fn return_nothing() {
    if dead { return; } let from = op_args.len; let results = frames[0].results;
    if results >= 0 { for i in 0..type_lists[results] { let t = type_lists[results + 1 + i]; if types[t].flat { for k in 0..leaf_count(t) { op_args.push(zero_of(leaf_type(t, k))); } } } }
    fact(X_RETURN, 0); put_effect(O_RETURN, 0, from as i32, (op_args.len - from) as i32); dead = true;
}
// After a call: whether one of its blocks returned from further out.
recursive fn check_exits(first_env: i64, end_env: i64, first_making: i64, end_making: i64, node: i64) {
    var own = false;
    for i in first_env..end_env {
        if closures[env_ids[i]].leaves { own = true; }
    }
    if !own && !leaves_through || dead { return; }
    let which = leaving(0); let past = open_label(O_BLOCK); jump_if(past, unary(L_EQZ, which), true);
    for j in first_making..end_making { let m = makings[j]; for k in closures[m.id].exits as i64..closures[m.id].exits_end {
        let e = exits[k]; if e.outer >= 0 || dead { continue; } let next = open_label(O_BLOCK); jump_if(next, binary(I_AND, binary(L_EQ, which, const64(e.number)), binary(L_EQ, leaving(8), frame_op)), false); set_leaving(const64(0), frame_op);
        let count: i64 = if e.results >= 0 { type_lists[e.results] } else { 0 }; let from = open_vals.len; var offset = e.offset;
        for i in 0..count { let t = type_lists[e.results + 1 + i]; open_vals.push(settle(memory(t, frame_op, offset, ALIAS_ANY, if e.kept > 0 { e.place + i as i32 } else { 0 }))); offset += types[t].size + 15 & -16; }
        if e.inner >= 0 {
            let want = loops[e.inner].want; if count > 1 { let many = multi.len; for i in 0..count { multi.push(open_vals[from + i]); } arrive(loops[e.inner].join, Val { kind: V_MANY, a: many as i32, offset: count }, want, node); }
            else if count == 1 { arrive(loops[e.inner].join, open_vals[from], want, node); } run_defers(loops[e.inner].defers); jump(loops[e.inner].out);
        } else if count > 1 { deliver(e.frame, Val { kind: V_MANY, a: from as i32, offset: count }, node, false); }
        else if count == 1 && frames[e.frame].target.kind != V_NONE { fill(frames[e.frame].target, open_vals[from], node, true); deliver(e.frame, Val {}, node, false); }
        else { deliver(e.frame, if count == 1 { open_vals[from] } else { Val {} }, node, false); }
        open_vals.resize(from); close_label(next);
    } }
    if leaves_through { for name in far_names {
        let at = who_catches(name); if at < 0 || dead { continue; }
        let loose = is_loose(frames[at].f); let r = far_room(fns[frames[at].f].name, if loose { waiting_types(frames[at].results) } else if fns[frames[at].f].generics >= 0 { frames[at].results } else { -2 }); if r < 0 { continue; } var viewed = !loose; if loose { for i in 0..type_lists[frames[at].results] { if keeps_refs(type_lists[frames[at].results + 1 + i]) { viewed = true; } } } if viewed { far_rooms[r].viewed = true; } let next = open_label(O_BLOCK); var ours = binary(L_EQ, which, const64(far_rooms[r].number));
        if loose { let views = with_slices(far_rooms[r].results, false); if views != far_rooms[r].results { let other = far_room(fns[frames[at].f].name, views); if viewed { far_rooms[other].viewed = true; } ours = binary(I_OR, ours, binary(L_EQ, which, const64(far_rooms[other].number))); } }
        jump_if(next, ours, false); set_leaving(const64(0), frame_op);
        let e = far_rooms[r]; let count: i64 = if e.results >= 0 { type_lists[e.results] } else { 0 }; let from = open_vals.len; var offset = 0;
        for i in 0..count { let t = type_lists[e.results + 1 + i]; var v = settle(memory(t, const64(e.address), offset, ALIAS_ANY)); if loose { let to = type_lists[frames[at].results + 1 + i]; if is_plain(t) && is_plain(to) { v = value_of(to, convert_number(leaf(v, 0), t, to)); } else if types[to].flat && !alike(t, to) { v = convert(v, to, node); } } open_vals.push(v); offset += types[t].size + 15 & -16; }
        if count > 1 { deliver(at, Val { kind: V_MANY, a: from as i32, offset: count }, node, false); }
        else if count == 1 && frames[at].target.kind != V_NONE { fill(frames[at].target, open_vals[from], node, true); deliver(at, Val {}, node, false); }
        else { deliver(at, if count == 1 { open_vals[from] } else { Val {} }, node, false); }
        open_vals.resize(from); close_label(next);
    } }
    if !dead { if fns[frames[0].f].name == W_MAIN { check(const32(0), line_of(node), WHY_LEFT); } else { defers_on_the_way(); } return_nothing(); } close_label(past);
}
// The place gets this number, or a new one.
fn share(i: i64, number: i32) {
    let at = captured[i].entry; if at == 0 || captured[i].shared != 0 { return; }
    if trace[at].d == 0 {
        var n = number; if n == 0 { shared_last.push(-1); n = shared_last.len as i32; } trace[at].d = n;
        shared_places.push(SharedPlace { at, shared_last[n - 1] }); shared_last[n - 1] = shared_places.len as i32 - 1;
    }
    captured[i].shared = trace[at].d;
}
// The names of a closure, in its own function.
fn declare_captured(id: i64, frame_at: i32) {
    for i in closures[id].first as i64..closures[id].last {
        let c = captured[i]; var v = c.val;
        if v.kind == V_CLOSURE { if v.alias < 0 { v.alias = id as i32; } v.a = if v.a == IN_FRAME { frame_at } else { load(frame_at, v.offset, TY_I64, ALIAS_ANY) }; }
        else if v.kind == V_MEMORY || v.kind == V_VALUE {
            if v.a == IN_FRAME { v.a = frame_at; v.alias = ALIAS_ANY; }
            else if v.a == BEHIND { v.a = load(frame_at, v.offset, TY_I64, ALIAS_ANY); v.offset = 0; v.alias = ALIAS_ANY; }
            else if v.kind == V_MEMORY { v.a = const64(v.offset); v.offset = 0; }
            else { v.a = const_of(machine(v.type_id), v.offset); }
        }
        if c.shared != 0 && v.kind == V_MEMORY {
            v.from = if c.shared < 0 { note_global(-1 - c.shared, c.place) } else { fact(X_PARAM, SHARED + c.shared - 1, 0, 0, c.place) };
            if c.kept { v.from = fact(X_LOAD, v.from, 0, 0, v.type_id); } else { trace[v.from].start = c.start; }
        }
        declare_var(c.name, v, c.mutable); vars[vars.len - 1].lent = c.lent;
    }
}
fn env_count(x: i32) -> i64 {
    if fns[instances[x].f].closure >= 0 { return 1; } let bound = instances[x].bound; if bound < 0 { return 0; }
    var count = 0; for i in 0..type_lists[bound] { let t = type_lists[bound + 1 + i]; if t <= CLOSURE_CODE && t > FUNCTION_CODE { count++; } } return count;
}
// The blocks of a function that calls itself, by their type parameters.
fn declare_blocks(x: i32, first: i32) {
    let bound = instances[x].bound; if bound < 0 { return; } var g: i64 = fns[instances[x].f].generics; var i = 1; var at = first;
    while g >= 0 {
        let t = type_lists[bound + i];
        if t <= FUNCTION_CODE { declare_var(nodes[g].name, Val { kind: V_FUNCTION, a: FUNCTION_CODE - t }, false); }
        else if t <= CLOSURE_CODE { declare_var(nodes[g].name, Val { kind: V_CLOSURE, a: at, alias: CLOSURE_CODE - t }, false); at++; }
        g = nodes[g].next; i++;
    }
    i++; var p: i64 = fns[instances[x].f].params;
    while p >= 0 && i <= type_lists[bound] {
        if nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TFN || takes_code(instances[x].f, bound, p) {
            let t = type_lists[bound + i]; i++; if t <= FUNCTION_CODE { declare_var(nodes[p].name, Val { kind: V_FUNCTION, a: FUNCTION_CODE - t }, false); } else { declare_var(nodes[p].name, Val { kind: V_CLOSURE, a: at, alias: CLOSURE_CODE - t }, false); at++; }
        }
        p = nodes[p].next;
    }
}
// The same function for the functions that it gets as arguments: they are in the
// list of its types too, behind those and the number that says what had none.
fn with_functions(x: i32, first: i64, node: i64) -> i32 {
    let f: i64 = instances[x].f; if fns[f].closure >= 0 { return x; } let params = instances[x].params; var any = false; for i in 0..fns[f].param_count { if type_lists[params + 1 + i] < 0 && is_code(open_vals[first + i]) { any = true; } } if !any { return x; }
    let start = work.len; let bound = instances[x].bound; if bound >= 0 { for i in 0..type_lists[bound] { work.push(type_lists[bound + 1 + i]); } } if work.len - start == count_list(fns[f].generics) { work.push(0); }
    for i in 0..fns[f].param_count { if type_lists[params + 1 + i] < 0 && is_code(open_vals[first + i]) { let b = closure_of(open_vals[first + i], node); if b.kind == V_FUNCTION { work.push(FUNCTION_CODE - b.a); } else { work.push(CLOSURE_CODE - b.alias); envs.push(b.a); env_ids.push(b.alias); } } }
    let list = find_list(work[start..]); work.resize(start);
    lock(); var one = made_with(f, list); if one >= 0 { unlock(); return one; }
    instances.push(Instance { f: f as i32, bound: list, params: params, results: instances[x].results, next: fns[f].signature }); one = instances.len as i32 - 1; fence(); fns[f].signature = one; unlock(); return one;
}
// The same function for these blocks.
fn with_blocks(x: i32, from: i64, node: i64) -> i32 {
    let f: i64 = instances[x].f; let start = work.len; let bound = instances[x].bound; for i in 0..type_lists[bound] { work.push(type_lists[bound + 1 + i]); }
    for i in from..blocks.len {
        let b = closure_of(blocks[i], node); let k = start + block_param_of(f) + (i - from); if k >= work.len { break; }
        if b.kind == V_FUNCTION { work[k] = FUNCTION_CODE - b.a; } else { work[k] = CLOSURE_CODE - b.alias; envs.push(b.a); env_ids.push(b.alias); }
    }
    let list = find_list(work[start..]); work.resize(start);
    lock(); var one = made_with(f, list); if one >= 0 { unlock(); return one; }
    instances.push(Instance { f: f as i32, bound: list, params: instances[x].params, results: instances[x].results, next: fns[f].signature });
    one = instances.len as i32 - 1; fence(); fns[f].signature = one; unlock(); return one;
}
// Calls a block that is a function.
recursive fn call_closure(v: Val, first: i64, node: i64, want: i32, into: Val) -> Val {
    let c = closures[v.alias]; let f: i64 = c.f; let from = work.len; let given = type_lists[c.params]; var written: i64 = if nodes[node].kind == N_CALL { nodes[node].b } else { -1 };
    for i in first..open_vals.len {
        let a = open_vals[i]; let t: i32 = if i - first < given { type_lists[c.params + 1 + i - first] } else { -1 };
        if is_code(a) { node_error(node, "a block for a block of a function that calls itself is not supported"); return number(0); }
        // A reference stays one, and places that blocks get as they are become one.
        let held = deref(a, node); let refers = t < 0 && (written >= 0 && nodes[written].kind == N_UNARY && nodes[written].op == T_AND || types[a.type_id].class == C_REF && types[held.type_id].flat || (a.lent || types[held.type_id].root) && types[held.type_id].flat && (held.kind == V_SLOTS || held.kind == V_MEMORY));
        if written >= 0 { written = nodes[written].next; }
        var one = if t >= 0 { argument(a, t, f, i - first, node) } else if refers { if types[a.type_id].class == C_REF { settle(a) } else { argument(a, reference_to(held.type_id, false), f, i - first, node) } } else { settle(held) }; one.flex = false; open_vals[i] = one; work.push(one.type_id);
    }
    if open_vals.len - first < given { node_error(node, "too few arguments"); }
    let params = find_list(work[from..]); fns[f].param_count = (work.len - from) as i32; work.resize(from);
    var x = fns[f].signature; while x >= 0 && instances[x].params != params { x = instances[x].next; }
    if x < 0 {
        lock(); instances.push(Instance { f: f as i32, bound: -1, params: params, results: c.results, next: fns[f].signature, open: nodes[c.lambda].op == 0, hint: want });
        x = instances.len as i32 - 1; fence(); fns[f].signature = x; unlock();
    }
    if instances[x].open { if needed < 0 { needed = x; } put_effect(O_UNREACHABLE); dead = true; return number(0); }
    envs.push(v.a); env_ids.push(v.alias); let r = call_made(x, first, node, into); return r;
}
