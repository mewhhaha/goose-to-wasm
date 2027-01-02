// Coroutines. The frame of one is a struct: its parameters, then where its text
// goes on, its results, and room for the variables that are still needed then.
// Each `resume` is a call of the function that has the text. It starts at the
// top and jumps, block by block, to the `yield` where it stopped: every statement
// with a `yield` in it has a label in front, and so has each way of an `if` or
// `match` and the body of a loop. What runs in between was made by the same call.
import call;

// Of each type that is a frame.
struct Coro {
    type_id: i32, instance: i32, yields: i32 = -2, answers: i32 = -1, results: i32 = -1,      // yields: -1: nothing, -2: not known yet
    takes: i64 = 0,               // the tags of the answers that some `yield` takes, or -1
    state_at: i64 = 0, results_at: i64 = 0, room_at: i64 = 0, ready: bool = false, guessed: bool = false, bad: bool = false,
}
var coros: Coro[>..] = [];
// The coroutine that is being made.
struct Stretch { last: i64 = 0, seen: i64 = 0, top: i64 = 0 }        // last: the number of the last `yield` in the block that is open, seen: of the last one so far, top: the room that is taken
struct CoroutineText { c: i64 = -1, base: i32 = -1, from: i32 = 0, at: i32 = -1, answer: Val = Val {}, text: Stretch = Stretch {}, most: i64 = 0, fresh: i64 = -1, first: bool = false, root: i64 = 0, stretch: i32 = 1, stretches: i32 = 1 }
var co: CoroutineText = CoroutineText {};
// The numbers of the `yield`s in each part of its text: above low, up to high.
struct Yields { low: i64 = 0, high: i64 = 0 }
var spans: Yields[>..] = []; var numbered: i64 = 0;
var places: i32[>..] = [];        // labels in front of statements
var assured: i64[>..] = [];        // variables that an open `if` has found not to be null
var preparing: i64[>..] = [];      // the coroutines whose frames are being laid out
let GUESS: i64 = 2048;             // the room in a frame that is needed for its own text

fn of_yields(node: i64) -> Yields { let i = node - co.root; return if co.c < 0 || frame != 0 || i < 0 || i >= spans.len { Yields {} } else { spans[i] }; }
fn has_yields(node: i64) -> bool { if co.c < 0 || node < 0 { return false; } let s = of_yields(node); return s.high > s.low; }
// Whether the name that is declared now can be needed after a later `yield`.
fn is_kept_later() -> bool { return co.c >= 0 && frame == 0 && co.text.last > co.text.seen; }

// ---- frames ------------------------------------------------------------------------

fn result_types(f: i64) -> i32 { if fns[f].results < 0 { return -1; } let from = work.len; var k: i64 = fns[f].results; while k >= 0 { let t = type_of(k); work.push(t); k = nodes[k].next; } let list = find_list(work[from..]); work.resize(from); return list; }
// The rest of the frame, behind the parameters. The names of the type parameters are open.
fn lay_out_frame(t: i32, g: i64, arguments: i32) {
    let run: i64 = globals[g].coro; let f = run - 1; let keeps = types[t]; if keeps.owner { error_at(globals[g].at, "the parameters of a coroutine have a fixed size: take an array that grows by reference"); }
    let c = Coro { type_id: t, instance: instances.len as i32, yields: if fns[f].yields >= 0 { type_of(fns[f].yields) } else { -2 }, answers: if fns[f].resumes >= 0 { type_of(fns[f].resumes) } else { -1 }, results: result_types(f) };
    types[t].coro = coros.len as i32; coros.push(c); let one .= coros[coros.len - 1];
    one.state_at = keeps.size + 3 & ~3; one.results_at = one.state_at + 11 & ~7; var at = one.results_at;
    if one.results >= 0 { for r in type_lists[one.results + 1..one.results + 1 + type_lists[one.results]] { if types[r].owner { error_at(globals[g].at, "the results of a coroutine have a fixed size"); } at = at + types[r].size + 7 & ~7; } }
    one.room_at = at; types[t].size = at; types[t].flat = false; types[t].leaf_count = 0;
    let own = reference_to(t, false); let params = if one.answers >= 0 { let list: i32[2] = [own, one.answers]; find_list(list) } else { let list: i32[1] = [own]; find_list(list) };
    instances.push(Instance { f: run as i32, bound: arguments, params: params, results: -1, next: fns[run].signature, open: true }); fns[run].signature = instances.len as i32 - 1;
}
// The size of a frame is known once the text of its coroutine was read.
fn needs_frame(t: i32) -> i32 {
    if t < 0 || types[t].coro < 0 { return t; } let c .= coros[types[t].coro]; if c.ready { return t; }
    for p in preparing { if p == types[t].coro as i64 { c.guessed = true; c.ready = true; types[t].size = c.room_at + GUESS; return t; } }
    if needed < 0 { needed = c.instance; } dead = true; return t;
}
fn waits_for_frame() -> bool { return coroutines && needed >= 0 && needed != AGAIN && (fns[instances[needed].f].flags & FN_RESUME) != 0; }
// A type that was made while the size of one in it was not known is never used again.
fn spoil(t: i32) { if coroutines && waits_for_frame() { types[t].count = -77 - types[t].count; if types[t].def >= 0 && globals[types[t].def].resolved == t { globals[types[t].def].resolved = -1; } } }
fn settle_frames() -> bool { if needed < 0 { return false; } let x = needed; needed = -1; lower_ready(x); dead = false; return true; }

// Room in the frame, for as long as the text around it.
fn co_room(t: i32) -> Val {
    let at = co.text.top + 7 & ~7; co.text.top = at + types[t].size; co.most = max(co.most, co.text.top); return memory(t, co.base, at, ALIAS_ELEMENT + plain_class(t), co.from);
}
fn variable_room(t: i32) -> Val { if !is_kept_later() || types[t].owner { return room_for(t); } let r = co_room(t); co.fresh = r.offset; return r; }
fn keep_later(name: i32, v: Val, mutable: bool, node: i64) {
    let p = if is_link(v.type_id) { settle(v) } else { v }; if p.kind == V_MEMORY && p.a == co.base && p.offset == co.fresh { co.fresh = -1; declare_var(name, p, mutable); return; }
    if leads_to_frame(p) { if mutable { let own = room_for(p.type_id); fill(own, p, node, true); declare_var(name, own, true); } else { declare_var(name, p, false); } vars[vars.len - 1].stretch = co.stretch; return; }
    var place = co_room(p.type_id); fill(place, p, node, true); if reaches(p) == 1 { place.type_id = leading(place.type_id, 1); } place.flex = v.flex && !mutable; declare_var(name, place, mutable);
}
// What leads into the frame itself is only good until the next `yield`: the frame can be somewhere else then.
fn leads_to_frame(v: Val) -> bool {
    if v.type_id < 0 || types[v.type_id].class == C_ENUM || !types[v.type_id].flat && !is_link(v.type_id) || dead { return false; }
    for i in 0..(if is_link(v.type_id) { 1 } else { leaf_count(v.type_id) }) { var from = leaf_from(v, i); while from > 0 && trace[from].kind >= X_PART && trace[from].kind <= X_ELEMENT { from = trace[from].a; } if from > 0 && from == co.from { return true; } } return false;
}
fn next_stretch() { co.stretches++; co.stretch = co.stretches; }
recursive fn holds_frame(t: i32) -> bool { if t < TY_FIRST { return false; } let c = types[t]; if c.coro >= 0 { return true; } if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if holds_frame(fields[f].type_id) { return true; } } } return c.a >= 0 && is_array(t) && holds_frame(c.a); }
fn in_frame(v: Val) -> bool { return co.c >= 0 && v.kind == V_MEMORY && v.a == co.base; }
fn is_assured(v: Val) -> bool { if in_frame(v) { for o in assured { if o == v.offset { return true; } } } return false; }

fn enter_text_of(node: i64) { if co.c < 0 { return; } let s = of_yields(node); co.text.last = s.high; co.text.seen = s.low; }
fn leave_text(node: i64, was: Stretch, placed: bool) { if co.c < 0 { return; } let top = co.text.top; co.text = was; co.text.seen = max(was.seen, of_yields(node).high); if placed { co.text.top = top; } }

// ---- where the text goes on --------------------------------------------------------

fn resuming() -> i32 { return binary(L_NE, get_slot(co.at), const64(0)); }
// Text that only a `resume` could reach, or none, still says what the names in it are.
fn revive() { if dead && needed < 0 { dead = false; } }
fn skip_old(l: i32) { jump_if(l, resuming(), true); revive(); }
// Goes to the label if the `yield` that it stopped at is one of these.
fn go_on(l: i32, s: Yields) { if s.high > s.low { jump_if(l, binary(L_LTU, add64(get_slot(co.at), -1 - s.low), const64(s.high - s.low)), true); revive(); } }
// Labels for those statements or values of a list that have one.
fn open_entries(first: i64) -> i64 {
    let from = places.len; var s = first; var list: i64[>..] = []; while s >= 0 { if has_yields(s) { list.push(s); places.push(0); } s = nodes[s].next; }
    var i = list.len - 1; while i >= 0 { places[places.len - 1 - i] = open_label(O_BLOCK); i--; } for s, k in list { go_on(places[places.len - 1 - k], of_yields(s)); } return from;
}
// In front of a statement. Gives whether it is reached.
fn enter_entry(s: i64) -> bool { if has_yields(s) { close_label(places.pop()); } return !dead; }

var waits_in: const u8[:] = "";
// Numbers the `yield`s and the calls that have some, in the order of the text.
recursive fn number_all(first: i64, wrong_place: const u8[:]) { var n = first; while n >= 0 { number_yields(n, wrong_place); n = nodes[n].next; } }
recursive fn number_yields(node: i64, wrong_place: const u8[:]) {
    if node < 0 { return; } let n = nodes[node]; let low = numbered; let k = n.kind; var own = false; let here = wrong_place;
    if k == N_UNARY || k == N_CAST || k == N_LOOP || k == N_BREAK { number_yields(if k == N_LOOP { n.b } else { n.a }, here); }
    else if k == N_MEMBER { number_yields(n.a, here); }
    else if k == N_BINARY { number_yields(n.a, here); number_yields(n.b, if n.op == T_ANDAND || n.op == T_OROR { here } else { "on the right of an operator" }); }
    else if k == N_CALL {
        if nodes[n.a].kind == N_MEMBER { number_yields(nodes[n.a].a, "in an argument"); } number_all(n.b, "in an argument");
        if nodes[n.a].kind == N_NAME && find_var(nodes[n.a].name) < 0 { var f = find_functions(nodes[n.a].name); while f >= 0 && !own { own = (fns[f].flags & FN_CORO) != 0 && !is_plain_call(nodes[node].at); f = fns[f].next; } }
    } else if k == N_INDEX || k == N_SLICE { number_yields(n.a, "in front of an index"); number_yields(n.b, "in an index"); number_yields(if k == N_SLICE { n.c } else { -1 }, "in an index"); }
    else if k == N_ARRAY { number_all(n.b, "in an array"); number_yields(n.c, "in an array"); }
    else if k == N_RECORD { var f: i64 = n.b; while f >= 0 { if nodes[f].kind == N_FIELD { number_yields(nodes[f].a, "in the fields of a struct"); } f = nodes[f].next; } }
    else if k == N_IF || k == N_CONSTIF || k == N_WHILE { number_yields(n.a, here); number_yields(n.b, here); if k != N_WHILE { number_yields(n.c, here); } }
    else if k == N_BLOCK { number_all(n.b, here); }
    else if k == N_FOR { number_yields(n.a, "in what a loop goes through"); if n.op == 0 { number_yields(n.c, "in what a loop goes through"); } number_yields(n.b, here); let t = nodes[n.a].kind; if numbered > low && (t == N_CALL || t == N_ARRAY || t == N_RECORD || t >= N_IF && t <= N_MATCH) { node_error(n.a, "a loop with a `yield` needs a variable for what it goes through"); } }
    else if k == N_MATCH { number_yields(n.a, here); var a: i64 = n.b; while a >= 0 { if nodes[a].kind == N_ARM { let from = numbered; number_yields(nodes[a].b, here); set_span(a, from); } else { let from = numbered; number_arms(nodes[a].b); number_arms(nodes[a].c); if numbered > from { node_error(a, "a `yield` can't stand in an arm that depends on `const`"); } } a = nodes[a].next; } }
    else if k == N_RETURN { number_all(n.b, here); }
    else if k == N_VAR { var v: i64 = n.a; while v >= 0 { number_yields(v, if v == n.a as i64 { here } else { "behind another value" }); v = nodes[v].next; } }
    else if k == N_ASSIGN {
        var place = here; if nodes[n.a].kind != N_NAME { number_yields(n.a, "on the left of an assignment"); place = "in the value of a place that is no variable"; }
        else if n.op != T_ASSIGN && n.op != T_BIND { var p: i64 = fns[fns.len.min(instances[maker].f as i64) - 1].params; while p >= 0 { if nodes[p].name == nodes[n.a].name { place = "in what is added to a parameter"; } p = nodes[p].next; } }
        number_yields(n.b, place);
    } else if k == N_MULTI { number_yields(n.a, here); }
    else if k == N_CONSTFOR { number_yields(n.b, here); if numbered > low { node_error(node, "a `yield` can't stand in a `const for`"); } }
    else if k == N_DEFER { number_yields(n.b, here); if numbered > low { node_error(node, "a `defer` can't yield"); } }
    else if k == N_YIELD { number_yields(n.a, "in what another `yield` gives"); own = true; }
    if own { numbered++; if wrong_place.len > 0 { var s: u8[>..] = []; format(s, "a `yield` can't stand ", wrong_place, ": what was worked out before would have to wait"); node_error(node, s); } }
    set_span(node, low);
}
recursive fn number_arms(first: i64) { var a = first; while a >= 0 { number_yields(nodes[a].b, ""); if nodes[a].kind != N_ARM { number_arms(nodes[a].b); number_arms(nodes[a].c); } a = nodes[a].next; } }
fn set_span(node: i64, low: i64) { let i = node - co.root; if i < 0 { return; } if i >= spans.len { spans.resize(i + 64, Yields {}); } spans[i] = Yields { low, numbered }; }

// ---- making one --------------------------------------------------------------------

fn lower_coroutine(x: i32) {
    maker = x; let f: i64 = instances[x].f; let t = types[type_lists[instances[x].params + 1]].a; let which: i64 = types[t].coro; if coros[which].bad { return; }
    let first_node = nodes.len; let first_events = events.len; let own = bodies[f].node < 0; let blocks = blocks_made; let told = errors; if own { parse_body(f); }
    begin(); let mark = vars.len; let log = stamp_log.len; let c = coros[which];
    called = -1; frame_op = put(O_FRAME, W64); stacks_op = put(O_STACKS, W64);
    enter(f, false); frame = 0; frames[0].parent = 0; frames[0].results = instances[x].results; frames[0].names = note_names(f); declare_bound(f, instances[x].bound);
    let opens = !c.ready || c.guessed && instances[x].open; co = CoroutineText { c: which, text: Stretch { top: c.room_at }, most: c.room_at, first: opens, root: bodies[f].node };
    co.base = put(O_PARAM, W64, -1, -1, -1, 0); var at = 1; let a = c.answers; let first = ops.len as i32;
    if a >= 0 { if by_leaves(a) { for k in 0..leaf_count(a) { put(O_PARAM, machine(leaf_type(a, k)), -1, -1, -1, at); at++; } } else { put(O_PARAM, W64, -1, -1, -1, at); at++; } }
    params_at = ops.len as i32; if c.yields >= 0 && !types[c.yields].flat { put(O_PARAM, W64, -1, -1, -1, at); at++; }
    co.from = note_param(co.base, t);
    if a >= 0 {
        if by_leaves(a) { let start = parts.len; for k in 0..leaf_count(a) { let to = leaves[types[a].leaves + k].to; let op = first + k as i32; parts.push(Part { op, if to < 0 { 0 } else { note_param(op, to) } }); } co.answer = if types[a].class != C_STRUCT && leaf_count(a) == 1 { Val { kind: V_VALUE, type_id: a, a: first, from: parts[start].from } } else { Val { kind: V_LEAVES, type_id: a, a: start as i32 } }; }
        else { co.answer = memory(a, first, 0, ALIAS_REFERENCE + plain_class(a), note_param(first, a)); }
    }
    let whole = memory(t, co.base, 0, ALIAS_REFERENCE + plain_class(t), co.from); var p: i64 = fns[f - 1].params;
    for k in types[t].fields..types[t].fields + types[t].field_count { let mutable = (nodes[p].flags & F_VAR) != 0; declare_var(nodes[p].name, field_of(whole, k), mutable); if !mutable && types[fields[k].type_id].class != C_REF { vars[vars.len - 1].sealed = true; } p = nodes[p].next; }
    numbered = 0; spans.clear(); places.clear(); assured.clear(); number_yields(co.root, "");
    co.at = new_slot(TY_I64); set_slot(co.at, unary(L_EXTENDS, load(co.base, c.state_at, TY_I32, ALIAS_ANY))); check(binary(L_NE, get_slot(co.at), const64(-1)), fns[f].line, WHY_FINISHED);
    let one: i32 = if c.results >= 0 && type_lists[c.results] == 1 { type_lists[c.results + 1] } else { -1 }; let has_tail = (nodes[co.root].flags & F_TAIL) != 0;
    let v = block_expr(co.root, if has_tail && one >= 0 { one } else if has_tail && c.results >= 0 { -1 } else { TY_VOID }, Val {});
    if !dead { if c.results >= 0 && (!has_tail || v.kind == V_NONE) { node_error(co.root, "the end of this coroutine gives no result"); } else if c.results >= 0 { if v.kind == V_MANY { on_top(v); store_results(v.offset, co.root); } else { fill(result_place(0), v, co.root, true); } } end_coroutine(co.root); }
    leave_scope(mark); forget_names(log); ir_end(); let room = co.most; let yields = coros[which].yields; let was = co; co.c = -1;
    if own && blocks == blocks_made { nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; }
    if needed >= 0 && errors == told { return; } plain_calls.clear(); if !was.first { return; } let done .= coros[which]; done.bad = errors > told;
    if done.guessed { if room > done.room_at + GUESS { error_at(fns[f].body_at, "this coroutine uses its own frame and needs too much room"); } } else { types[t].size = room + 7 & ~7; done.ready = true; }
    if yields == -2 { done.yields = -1; } let list: i32[2] = [max(done.yields, 0), TY_BOOL]; instances[x].results = if done.yields >= 0 { find_list(list) } else { let only: i32[1] = [TY_BOOL]; find_list(only) }; instances[x].open = false;
}
// The place of result k in the frame.
fn result_in(whole: Val, k: i64) -> Val {
    let c = coros[types[whole.type_id].coro]; var at = c.results_at; for i in 0..k { at = at + types[type_lists[c.results + 1 + i]].size + 7 & ~7; }
    let t = type_lists[c.results + 1 + k]; return memory(t, whole.a, whole.offset + at, ALIAS_ANY, whole.from, whole.fixed);
}
fn own_frame() -> Val { return memory(coros[co.c].type_id, co.base, 0, ALIAS_ANY, co.from); }
fn result_place(k: i64) -> Val { return result_in(own_frame(), k); }
// The last open values are the results.
fn store_results(count: i64, node: i64) {
    let list = coros[co.c].results; if list < 0 || type_lists[list] != count { node_error(node, "a different number of results than the coroutine has"); return; }
    let from = open_vals.len - count; for i in 0..count { let v = open_vals[from + i]; fill(result_place(i), v, node, true); } open_vals.resize(from);
}
fn set_state(state: i64) { store(co.base, coros[co.c].state_at, TY_I32, ALIAS_ANY, const32(state)); }
// Back to who resumed it.
fn give_up(v: Val, more: bool, node: i64) {
    if dead { return; } let t = coros[co.c].yields; if co.first { put_effect(O_UNREACHABLE); dead = true; return; }
    given_from.clear(); returned = true; let from = op_args.len;
    if t >= 0 {
        if types[t].flat { for i in 0..leaf_count(t) { let l = if v.kind == V_NONE { zero_of(leaf_type(t, i)) } else { leaf(v, i) }; op_args.push(l); let from = if v.kind == V_NONE { 0 } else { leaf_from(v, i) }; given_from.push(from); } }
        else { let place = memory(t, params_at, 0, ALIAS_ELEMENT + plain_class(t), note_param(params_at, t)); if v.kind == V_NONE { put_effect(O_FILL, 0, params_at, const32(0), const64(types[t].size)); forget_memory(); } else { fill(place, v, node, true); } }
    }
    op_args.push(const32(if more { 1 } else { 0 })); given_from.push(0);
    note_list(X_RETURN, 0); put_effect(O_RETURN, 0, from as i32, (op_args.len - from) as i32); dead = true;
}
fn end_coroutine(node: i64) { if dead { return; } run_defers(frames[0].defers); set_state(-1); give_up(Val {}, false, node); }
recursive fn return_coroutine(first: i64, node: i64) {
    let list = coros[co.c].results; let count: i64 = if list >= 0 { type_lists[list] } else { 0 }; let given = count_list(first);
    if given == 1 && count > 1 { let v = expr(first, -1); if v.kind == V_MANY { on_top(v); store_results(v.offset, node); } else { node_error(node, "too few results"); } }
    else if given != count { node_error(node, "a different number of results than the coroutine has"); }
    else {
        // One after another, since a `yield` can be in between.
        open_entries(first); var e = first; var i = 0;
        while e >= 0 { if enter_entry(e) { let place = result_place(i); if has_yields(e) { let v = expr(e, place.type_id); fill(place, convert(v, place.type_id, e), e, true); } else { construct(place, e, true); } } e = nodes[e].next; i++; }
    }
    end_coroutine(node);
}
// What is in the frame stays. Anything else of the text around ends here.
fn check_kept(node: i64) {
    for i in 0..vars.len { let v = vars[i].val; if vars[i].frame == 0 && v.kind == V_MEMORY && !dead && types[max(v.type_id, 0)].owner && v.a != co.base && !is_const(v.a) { node_error(node, "an array that grows can't wait for a `resume`:", vars[i].name); return; } }
    if defers.len > frames[0].defers { node_error(node, "a `defer` can't wait for a `resume`"); }
}
fn note_yielded(v: Val, node: i64) -> Val {
    let c .= coros[co.c]; var t = if v.kind == V_NONE { -1 } else { v.type_id };
    if c.yields == -2 { if t >= 0 && types[t].class == C_STRUCT && types[t].count > 0 { t = type_with(types[t].def, types[t].arguments, 0); } c.yields = t; }
    if (t < 0) != (c.yields < 0) { node_error(node, if t < 0 { "this `yield` needs a value, as the others have one" } else { "this `yield` can't have a value, as the others have none" }); return Val {}; }
    if t < 0 { return v; } let given = convert(v, c.yields, node); if leads_to_frame(given) { node_error(node, "this refers to what the coroutine keeps, which can be somewhere else at the next `resume`"); } return given;
}
recursive fn yield_expr(node: i64) -> Val {
    let n = nodes[node]; if co.c < 0 || frame != 0 { return wrong(node, "only a coroutine can yield"); } let k = of_yields(node).high; let on = open_label(O_BLOCK); skip_old(on);
    if !dead {
        check_kept(node); if linear_used { none_kept(); } let want = max(coros[co.c].yields, -1); var v = if n.a >= 0 { expr(n.a, want) } else { Val {} };
        if n.a >= 0 && want < 0 && v.kind != V_NONE { let d = if is_link(v.type_id) || types[v.type_id].class == C_REF && !types[v.type_id].optional { deref(v, node) } else { v }; v = d; }
        let given = note_yielded(v, node); set_state(k); give_up(given, true, node);
    }
    close_label(on); set_slot(co.at, const64(0)); if known_spots.len > 0 { for s in known_spots { note_linear(X_FILLED, s.id); } } co.text.seen = k; next_stretch(); return taken_answer(node);
}
// What the `resume` passes, if it is one that the `yield` takes.
fn taken_answer(node: i64) -> Val {
    let n = nodes[node]; if n.b < 0 { coros[co.c].takes = -1; } if n.b < 0 || dead { return co.answer; } let t = coros[co.c].answers; if t < 0 { return wrong(node, "the coroutine has no `resume` type, so there is nothing to choose from"); }
    if types[t].class != C_ENUM { return wrong(node, "only the variants of an enum can be listed here"); }
    let tag = tag_of(co.answer); var fine = const32(0); var some = 0; var b: i64 = n.b; var last: i64 = -1;
    while b >= 0 { let v = find_variant(t, nodes[b].name); if v < 0 { node_error(b, "no such variant:", nodes[b].name); return co.answer; } fine = choose(fine, const32(1), binary(I_EQ, tag, const32(variants[v].tag))); some |= if variants[v].tag < 63 { 1 << variants[v].tag } else { -1 }; last = v; b = nodes[b].next; }
    coros[co.c].takes |= some; check(fine, line_of(node), WHY_ANSWER); return if (n.flags & F_REF) != 0 && variants[last].payload >= 0 && co.answer.kind == V_MEMORY { inside(co.answer, variants[last].payload) } else { co.answer };
}

// ---- starting and resuming ---------------------------------------------------------

// A new frame with these parameters.
fn start_coroutine(x: i32, first: i64, node: i64) -> Val {
    let f: i64 = instances[x].f; let g: i64 = fns[f].frame; let kinds = count_list(fns[f].generics); let bound = instances[x].bound;
    if !starting_one { return wrong(node, "only a coroutine can call another one: make its frame with {} and resume that"); }
    let t = needs_frame(type_with(g, if kinds == 0 { -1 } else { find_list(type_lists[bound + 1..bound + 1 + kinds]) }, kinds)); if dead || types[t].coro < 0 { dead = true; return Val {}; }
    let place = co_room(t); for i in 0..types[t].field_count { let to = field_of(place, types[t].fields + i); let v = open_vals[first + i]; if co.c >= 0 && leads_to_frame(v) { node_error(node, "this refers to what the coroutine keeps, which can be somewhere else at the next `resume`"); } fill(to, v, node, true); } clear_frame(place); return place;
}
fn copy_hidden(place: Val, v: Val) { let at = coros[types[place.type_id].coro].state_at; copy_bytes(add64(place.a, place.offset + at), add64(v.a, v.offset + at), const64(types[place.type_id].size - at)); }
recursive fn same_hidden(a: Val, b: Val, node: i64) -> i32 {
    let at = coros[types[a.type_id].coro].state_at; let size = const64(types[a.type_id].size - at); let bytes = slice_of(TY_U8, true); let first = open_vals.len;
    for v in [a, b] { open_vals.push(pair(bytes, add64(v.a, v.offset + at), size)); } let r = leaf(call_named(R_SAME, first, node), 0); open_vals.resize(first); return r;
}
fn clear_frame(place: Val) {
    let c = coros[types[place.type_id].coro]; if dead || filling && depth == 0 && is_const(place.a) { return; } put_effect(O_FILL, 0, add64(place.a, place.offset + c.state_at), const32(0), const64(types[place.type_id].size - c.state_at)); forget_memory();
}
fn resume_frame(whole: Val, answer: Val, node: i64) -> Val {
    let c = coros[types[whole.type_id].coro]; let first = open_vals.len; open_vals.push(to_place(reference_to(whole.type_id, false), whole, whence(whole))); if c.answers >= 0 { open_vals.push(answer); }
    let r = call_function(c.instance, first, node, Val {}); open_vals.resize(first); return r;
}
// Functions of the same name as what runs a coroutine on take other types.
fn gets_frame(node: i64) -> bool { let t = if node >= 0 { referred(foreseen(node)) } else { -1 }; return t >= 0 && types[t].coro >= 0; }
// A coroutine that calls another one runs it to its end, and stops wherever that stops.
recursive fn call_coroutine(node: i64) -> Val {
    let k = of_yields(node).high; let on = open_label(O_BLOCK); skip_old(on); starting_one = true; check_kept(node); let whole = call(node, -1, Val {}); starting_one = false;
    if dead && whole.kind == V_NONE { close_label(on); dead = true; return Val {}; } close_label(on); set_slot(co.at, const64(0)); if types[whole.type_id].coro < 0 { plain_calls.push(nodes[node].at); if needed < 0 { needed = AGAIN; } dead = true; return whole; } let c = coros[types[whole.type_id].coro];
    if c.instance == maker { return wrong(node, "a coroutine can't call itself: its frame would be in its frame"); } for p in preparing { if co.first && coros[p].type_id == whole.type_id { return wrong(node, "a coroutine can't call itself: its frame would be in its frame"); } }
    if c.answers >= 0 && !(co.answer.kind != V_NONE && alike(co.answer.type_id, c.answers)) { return wrong(node, "this coroutine is resumed with another type"); }
    let r = resume_frame(whole, co.answer, node); let more = if r.kind == V_MANY { multi[r.a + 1] } else { r }; let over = open_label(O_BLOCK); jump_if(over, leaf(more, 0), false);
    let given = note_yielded(if r.kind == V_MANY { multi[r.a] } else { Val {} }, node); set_state(k); give_up(given, true, node); close_label(over); co.text.seen = k; next_stretch(); coros[co.c].takes |= c.takes; return results_of(whole);
}
var starting_one: bool = false;
// Calls of functions that have the name of a coroutine too.
var plain_calls: i32[>..] = [];
fn is_plain_call(at: i32) -> bool { for p in plain_calls { if p == at { return true; } } return false; }
fn results_of(whole: Val) -> Val {
    let list = coros[types[whole.type_id].coro].results; let count: i64 = if list >= 0 { type_lists[list] } else { 0 }; if count == 0 { return Val {}; } if count == 1 { return settle(result_in(whole, 0)); }
    let at = multi.len; for i in 0..count { multi.push(Val {}); } for i in 0..count { let v = settle(result_in(whole, i)); multi[at + i] = v; } return Val { kind: V_MANY, a: at as i32, offset: count };
}
// `resume(frame)`, `resume(frame, answer)` and `result(frame)`, also with a dot.
recursive fn frame_call(name: i32, node: i64) -> Val {
    let n = nodes[node]; let method = nodes[n.a].kind == N_MEMBER; let on: i64 = if method { nodes[n.a].a } else { n.b }; let answer: i64 = if method { n.b } else if n.b >= 0 { nodes[n.b].next } else { -1 };
    if on < 0 { return wrong(node, "this needs the frame of a coroutine"); } let whole = deref(expr(on, -1), node); if dead { return Val {}; }
    if whole.type_id < 0 || types[whole.type_id].coro < 0 { return wrong(node, "this needs the frame of a coroutine"); } let c = coros[types[whole.type_id].coro]; let own = fns[instances[c.instance].f].name;
    if whole.kind != V_MEMORY || nodes[on].kind == N_RECORD || nodes[on].kind == N_CALL && whole.a == frame_op { return wrong(node, "a coroutine is resumed where its frame is kept, so it needs a variable"); }
    if name == W_RESULT {
        if answer >= 0 { return wrong(answer, "`result` takes only the frame"); } if c.results < 0 { node_error(node, "this coroutine has no result:", own); return number(0); }
        let ended = binary(I_EQ, load(whole.a, whole.offset + c.state_at, TY_I32, ALIAS_ANY), const32(-1));
        if to_c { var s: u8[>..] = []; format(s, "result() of a coroutine that has not finished: coro fn ", name_text(own)); stop_unless(ended, s, node); } else { check(ended, line_of(node), WHY_UNFINISHED); } return results_of(whole);
    }
    if whole.fixed != 0 && whole.fixed != 2 && !writable(whole.fixed, node) { return number(0); } if c.instance == maker { return wrong(node, "a coroutine can't resume one of its own kind"); }
    if c.answers >= 0 && answer < 0 { node_error(node, "this coroutine is resumed with a value:", own); return number(0); } if c.answers < 0 && answer >= 0 || answer >= 0 && nodes[answer].next >= 0 { node_error(answer, "this coroutine is resumed without such a value:", own); return number(0); }
    return resume_frame(whole, if answer >= 0 { let v = convert(expr(answer, c.answers), c.answers, answer); keeps_const(c.answers, v, answer); if types[c.answers].class == C_ENUM && !dead { let tag = tag_of(v); if c.takes != 0 && is_const(tag) && const_value(tag) < 63 && (c.takes >> const_value(tag) & 1) == 0 { node_error(answer, "no `yield` of this coroutine takes this answer:", own); } } v } else { Val {} }, node);
}

// ---- statements with a `yield` in them ---------------------------------------------

recursive fn if_with_yields(node: i64, want: i32, target: Val) -> Val {
    let n = nodes[node]; var j = Join { target: target, level: level() }; let mark = vars.len; let sure = assured.len;
    let out = open_label(O_BLOCK); let other = open_label(O_BLOCK); let yes = open_label(O_BLOCK); go_on(yes, of_yields(n.b)); if n.c >= 0 { go_on(other, of_yields(n.c)); }
    branch(n.a, other, false); close_label(yes); let stretch = co.stretch;
    if !dead { narrow(n.a, true); let v = block_expr(n.b, want, target); leave_scope(mark); if n.op == 1 || n.c >= 0 { arrive(j, v, want, node); } jump(out); }
    assured.resize(sure); close_label(other); co.stretch = stretch;
    if !dead && n.c >= 0 { narrow(n.a, false); let hint = if j.type_id >= 0 { j.type_id } else { want }; let v = if nodes[n.c].kind == N_IF { if_expr(n.c, hint, target) } else { block_expr(n.c, hint, target) }; arrive(j, v, want, node); leave_scope(mark); }
    assured.resize(sure); close_label(out); if has_yields(n.b) || has_yields(n.c) { next_stretch(); } return joined(j);
}
recursive fn either_with_yields(node: i64) -> Val {
    let n = nodes[node]; let slot = new_slot(TY_BOOL); let out = open_label(O_BLOCK); let right = open_label(O_BLOCK); go_on(right, of_yields(n.b));
    let a = condition(n.a); set_slot(slot, const32(if n.op == T_OROR { 1 } else { 0 })); jump_if(out, a, n.op == T_OROR); close_label(right);
    if !dead { set_slot(slot, condition(n.b)); } close_label(out); return value_of(TY_BOOL, get_slot(slot));
}
recursive fn assign_with_yields(node: i64) {
    let n = nodes[node]; let to: i64 = n.a; let hint = expr_hint(to); let v = settle(expr(n.b, if n.op == T_BIND { hint } else { referred(hint) })); if dead { return; }
    if n.op == T_BIND { let place = place_of(to); fill(place, convert(v, place.type_id, node), node, false); return; }
    let place = deref(place_of(to), node); if place.fixed != 2 && !writable(place.fixed, node) { return; } if n.op == T_ASSIGN { fill(place, v, node, false); return; }
    if !is_plain(place.type_id) { node_error(node, "this has no such operator"); return; } let old = leaf(place, 0); assign_number(place, old, deref(v, node), n.op, node);
}
recursive fn for_with_yields(node: i64) {
    let n = nodes[node]; let mark = vars.len; let room = frame_top; let stacks = stack_top; open_rooms(); let top = co.text.top; let sure = assured.len;
    // The numbers stay in the frame. Where the elements are is found again each time.
    let begun = open_label(O_BLOCK); skip_old(begun); let array = deref(expr(n.a, -1), node); let counted = is_integer(array.type_id); let steps = if counted { steps_of(n, node, array) } else { Steps { from: const64(0), to: const64(0), loose: false } };
    let now = co_room(steps.type_id); let most = co_room(steps.type_id); let start = co_room(steps.type_id); fill(now, value_of(steps.type_id, steps.from), node, true); if counted { fill(most, value_of(steps.type_id, steps.to), node, true); fill(start, value_of(steps.type_id, steps.from), node, true); } close_label(begun);
    loops.push(Loop { frame: frame, out: open_label(O_BLOCK), again: -1, join: Join { level: level() }, want: -1, defers: defers.len, vars: vars.len, tokens: tokens.len, early: false }); let at = loops.len - 1;
    let had_before = had.len; forget_changed(n.value); forget_slot(co.at); next_stretch(); let again = open_loop(); let own = of_yields(n.b); let outer = co.text.last; co.text.last = own.high; let body = open_label(O_BLOCK); go_on(body, own); let i = leaf(now, 0);
    if counted {
        jump_if(loops[at].out, compare(T_LT, steps.type_id, i, leaf(most, 0)), false);
        name_step(n, node, steps, i, leaf(start, 0));
    } else {
        let array = deref(expr(n.a, -1), node); note_place(array.from); let w = view_of(array, node); jump_if(loops[at].out, binary(L_LTS, i, w.len), false); learn(binary(L_LTU, i, w.len), true); let e = element(w, i); let c = types[e.type_id];
        if (n.flags & F_REF) != 0 && c.class != C_REF || c.owner || c.class == C_ENUM && is_opened(n) { declare(n.name, to_place(reference_to(e.type_id, false), e, whence(e)), false, node); }
        else { declare(n.name, if c.flat || is_link(e.type_id) { settle(e) } else { e }, true, node); if n.name != W_UNDERSCORE { seal(1); } }
        if n.at >= 0 { let t = if n.op == 1 { type_of(n.c) } else { TY_I64 }; declare(n.at, value_of(t, convert_number(i, TY_I64, t)), true, node); }
    }
    close_label(body); loops[at].again = open_label(O_BLOCK); if !dead { block_expr(n.b, -1, Val {}); } close_label(loops[at].again);
    if !dead { fill(now, value_of(steps.type_id, binary(if machine(steps.type_id) == W64 { L_ADD } else { I_ADD }, leaf(now, 0), const_of(machine(steps.type_id), 1))), node, false); }
    look_at_had(had_before); close_loop(again); close_label(loops[at].out); next_stretch(); loops.pop(); co.text.last = outer; assured.resize(sure); had.resize(had_before); co.text.top = top; leave_scope(mark); close_rooms(room, stacks);
}
// The arms of the open ones.
struct ArmText { node: i64, label: i32 = 0, payload: i32 = -1 }
var arms: ArmText[>..] = [];
// What a `match` looks at is copied to the frame, unless an arm wants to change it.
recursive fn match_with_yields(node: i64, given: i32, target: Val) -> Val {
    let n = nodes[node]; let want = if given < 0 && target.kind == V_NONE { joint_type(node) } else { given }; let top = co.text.top; let sure = assured.len; let out = open_label(O_BLOCK); let from = arms.len;
    var a: i64 = n.b; var kept = false; var changes = false; while a >= 0 { if nodes[a].kind != N_ARM { return wrong(a, "a `match` with a `yield` can't have arms that depend on `const`"); } arms.push(ArmText { a }); if has_yields(a) { kept = true; } if (nodes[a].flags & F_REF) != 0 { changes = true; } a = nodes[a].next; }
    let end = arms.len; var i = end - 1; while i >= from { let l = open_label(O_BLOCK); arms[i].label = l; i--; } for k in from..end { go_on(arms[k].label, of_yields(arms[k].node)); }
    var v = settle(deref(expr(n.a, -1), node)); let t = v.type_id; let chosen = types[t].class == C_ENUM; var place = Val {};
    if kept && v.kind == V_MEMORY && !dead { if changes || types[t].owner { place = co_room(reference_to(t, false)); fill(place, to_place(reference_to(t, false), v, whence(v)), node, true); } else { place = co_room(t); fill(place, v, node, true); v = place; } }
    var m = matching(v, 0, want, target, node, out);
    for k in from..end { let a = arms[k].node; let l = arms[k].label; var payload: i32 = -1; if nodes[a].a < 0 { jump(l); if nodes[a].next >= 0 { node_error(nodes[a].next, "`_` takes everything: this arm is never reached"); } } else { let c = arm_condition(m, a, payload); if m.chosen && m.left == 0 { jump(l); } else { jump_if(l, c, true); } } arms[k].payload = payload; }
    if !dead { if chosen { if m.left > 0 { node_error(node, "this `match` leaves out a variant"); } put(O_UNREACHABLE); dead = true; } else if want >= 0 && want != TY_VOID || target.kind != V_NONE { node_error(node, "this `match` has no value for some numbers: it needs `_`"); } else { jump(out); } }
    let mark = vars.len; let stretch = co.stretch; let outer = co.text.last;
    for k in from..end {
        let a = arms[k].node; close_label(arms[k].label); co.stretch = stretch; if dead { continue; } co.text.last = of_yields(a).high; co.text.seen = of_yields(a).low; if kept && place.kind == V_MEMORY { m.v = if types[place.type_id].class == C_REF { deref(place, node) } else { place }; m.fresh = types[place.type_id].class != C_REF; }
        arm_body(m, a, arms[k].payload); jump(out); leave_scope(mark); assured.resize(sure);
    }
    co.text.last = outer; co.text.top = max(co.text.top, top); if kept { next_stretch(); } arms.resize(from); seen_tags.resize(m.seen); taken.resize(m.taken); close_label(out); return joined(m.join);
}
