// Threads and queues. Every thread is an instance of the module with a memory
// of its own, so whatever goes from one to another is written to an array of
// bytes and read from it on the other side: messages, and for a new thread its
// arguments and then the globals that it can reach.
import image;

struct Worker { instance: i32, packer: i32, number: i64 }
// Which function uses a global (from 0 on) or calls a function (-1 - it). What a global needs
// for its first value goes along with it, as it can lead there.
struct Reach { from: i32, to: i32 }
var maker: i32 = 0;             // the function that is being made
var worker_entry: i32 = -1;
fn note_reach(to: i32) { if threaded { lock(); reaches.push(Reach { if starting.len > 0 { -1 - starting[starting.len - 1] as i32 } else { maker }, to }); if starting.len > 0 { reaches.push(Reach { maker, to }); } unlock(); } }

// Whether another thread can use a value of this type: addresses mean nothing there.
recursive fn can_travel(t: i32) -> bool {
    if t < 0 { return false; }
    let k = types[t]; if k.class == C_REF { return is_link(t); } if k.class == C_SLICE { return false; } if k.class >= C_SLICE && k.class <= C_LIMITED { return can_travel(k.a); }
    if k.class == C_STRUCT { for f in k.fields..k.fields + k.field_count { if !can_travel(fields[f].type_id) { return false; } } }
    if k.class == C_ENUM { for i in k.fields..k.fields + k.field_count { if variants[i].payload >= 0 && !can_travel(variants[i].payload) { return false; } } }
    return !k.root;
}
recursive fn leads_off(t: i32) -> bool {
    let k = types[t]; if k.class == C_REF { return !is_link(t); } if k.class == C_SLICE { return true; } if k.class > C_SLICE && k.class <= C_LIMITED { return leads_off(k.a); }
    if k.class == C_STRUCT { for f in k.fields..k.fields + k.field_count { if leads_off(fields[f].type_id) { return true; } } }
    if k.class == C_ENUM { for i in k.fields..k.fields + k.field_count { if variants[i].payload >= 0 && leads_off(variants[i].payload) { return true; } } } return false;
}
fn travels(t: i32, node: i64) { if index_used && has_index(t, true) { node_error(node, "an index can't go to another thread, where the array has a length of its own"); } if !can_travel(t) { node_error(node, "another thread cannot use this, as it has references in it"); } }
fn write_wire(out: Val, v: Val, node: i64) { wired = true; write_form(out, v, v.type_id, node); wired = false; }
fn read_wire(place: Val, cursor: i32, node: i64) { wired = true; read_form(place, place.type_id, cursor, -1, node); wired = false; }
fn host_call(which: i64, kind: u8, a: i32, b: i32 = -1, c: i32 = -1, d: i32 = -1) -> i32 {
    let from = op_args.len; op_args.push(a); if b >= 0 { op_args.push(b); } if c >= 0 { op_args.push(c); } if d >= 0 { op_args.push(d); }
    let count = op_args.len - from; let r = put_effect(O_CALL, kind, from as i32, count as i32, 1, H_BASE + which); forget_memory(); return r;
}
// Where the host has put a packet: an address of the memory's width, then a length.
fn packet_at(slot: i32) -> i32 { return if small { unary(L_EXTENDU, load(slot, 0, TY_U32, ALIAS_ANY)) } else { load(slot, 0, TY_I64, ALIAS_ANY) }; }
fn truth(op: i32) -> Val { return value_of(TY_BOOL, binary(I_NE, op, const32(0))); }

// Numbers that don't tell in which order things were found.
fn number_op(place: i64) -> i32 { return unary(I_WRAP, const64(place)); }
// Indexes wait where plain numbers do, and are looked at when they come out.
fn type_number_op(given: i32) -> i32 { let t = number_type(given); lock(); if types[t].number == 0 { types[t].number = new_static(P_NUMBER, 0, 0); } unlock(); return number_op(types[t].number); }
recursive fn thread_call(name: i32, first: i64, node: i64, written: i64) -> Val {
    all.queues = true; lock(); let r = make_thread_call(name, first, node, written); unlock(); return r;
}
recursive fn make_thread_call(name: i32, first: i64, node: i64, written: i64) -> Val {
    let count = open_vals.len - first;
    if name == W_SPAWN || name == W_SPAWN + 1 {
        if count < 1 || open_vals[first].kind != V_FUNCTION { return wrong(node, "a thread needs a function"); }
        let x = choose_function(names[open_vals[first].a].fns, first + 1, -1); if x < 0 { no_match(node, open_vals[first].a, first + 1); return number(0); }
        request(x); note_reach(-1 - x); var id = -1; for w, i in workers { if w.instance == x { id = i; } }
        let bytes = grow_of(TY_U8);
        if id < 0 {
            // A function that writes the globals of the thread, made once they are known.
            fns.push(Fn { name: intern(" globals") as i32, space: -1, flags: FN_RECURSIVE | FN_LATE, line: 0, param_count: 1, required: 1 });
            let list: i32[1] = [reference_to(bytes, false)]; instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list(list), results: -1, next: -1 });
            id = workers.len; workers.push(Worker { instance: x, packer: instances.len as i32 - 1, number: new_static(P_NUMBER, 0, 0) });
        }
        let out = room_for(bytes); let f: i64 = instances[x].f;
        for i in 0..fns[f].param_count {
            let t = type_lists[instances[x].params + 1 + i]; var v = Val {};
            if i + 1 < count { v = open_vals[first + 1 + i]; }
            else { let at = enter_text(fns[f].space); v = expr(nodes[param_node(f, i)].b, t); leave_type(at); }
            let before = errors; travels(t, node); if errors > before { return number(0); } let place = room_for(t); fill(place, v, node, true); write_wire(out, place, node);
        }
        let top = open_vals.len; open_vals.push(out); call_instance(workers[id].packer, top, node, -1, Val {}); open_vals.resize(top);
        let w = view_of(out, node); return value_of(TY_I64, host_call(12, W64, number_op(workers[id].number), w.base, unary(I_WRAP, w.len), const32(name - W_SPAWN)));
    }
    let meta = memory(TY_I64, frame_op, frame_room(16), ALIAS_ANY); let slot = add64(meta.a, meta.offset);
    if name == W_WAIT {
        let r = host_call(13, W32, leaf(convert(open_vals[first], TY_I64, node), 0), const32((count > 1) as i64), slot);
        check(lnot(binary(I_LTS, r, const32(0))), line_of(node), WHY_THREAD);
        if count > 1 { let at = packet_at(slot); let size = unary(L_EXTENDU, load(slot, if small { 4 } else { 8 }, TY_U32, ALIAS_ANY)); append(deref(open_vals[first + 1], node), pair(slice_of(TY_U8), at, size), node); }
        return truth(r);
    }
    if name == W_QPUT {
        var v = deref(open_vals[first], node); let given: i64 = nodes[node].b;
        // What is written as one variant waits for whoever wants that variant.
        if given >= 0 && nodes[given].kind == N_RECORD && types[v.type_id].class == C_ENUM { let one = variant_named(given); if one >= 0 { if v.kind != V_MEMORY { let place = room_for(v.type_id); fill(place, v, node, true); v = place; } v = inside(v, one); } } travels(type_with(v), node); let out = room_for(grow_of(TY_U8)); write_wire(out, v, node); let w = view_of(out, node); lock(); all.warned.push(Warned { nodes[node].at, WARN_SENT, v.type_id }); unlock();
        return truth(host_call(14, W32, type_number_op(v.type_id), w.base, unary(I_WRAP, w.len)));
    }
    if written < 0 { return wrong(node, "a queue needs a type"); }
    let t = type_of(written);
    if name == W_QLIMIT { check(host_call(17, W32, type_number_op(t), convert(open_vals[first], TY_I64, node).a), line_of(node), WHY_LIMIT); return Val { type_id: TY_VOID }; }
    warn(WARN_QUEUE, nodes[nodes[node].a].at, t); let timed = name == W_QGET && count > 0;
    let r = if name == W_QGET { host_call(15, W32, type_number_op(t), const32(timed as i64), if timed { convert(open_vals[first], TY_I64, node).a } else { const64(0) }, slot) } else { host_call(16, W32, type_number_op(t), slot) };
    // Without a message, its type's zero.
    let place = room_for(t); let some = binary(I_NE, r, const32(0)); let done = open_label(O_BLOCK); let none = open_label(O_BLOCK); jump_if(none, some, false);
    let cursor = new_slot(TY_I64); set_slot(cursor, packet_at(slot)); read_wire(place, cursor, node); if types[t].index > 0 { as_index(place, t, node); } jump(done); close_label(none); fill_default(place, node); close_label(done);
    let v = as_type(settle(place), t); if name == W_QGET && !timed { return v; }
    multi.push(v); multi.push(value_of(TY_BOOL, some)); return Val { kind: V_MANY, a: multi.len as i32 - 2, offset: 2 };
}

// The globals that a thread gets, in the order they were first used. What the
// module's own memory holds from the start is there already.
let NOT_HERE: i32 = 1 << 30;      // no number of a global: at this place of the text is what only the main thread can do
fn globals_of(x: i32, list: i32[>..]&) {
    var seen: bool[>..] = []; seen.resize(instances.len, false); var todo: i32[>..] = [x]; seen[x] = true; var needs: bool[>..] = []; needs.resize(globals.len, false);
    while todo.len > 0 {
        let one = todo.pop(); if one < 0 && !leads_off(globals[-1 - one].resolved) { continue; }
        for r in reaches { if r.from != one { continue; }
            if r.to >= NOT_HERE { error_at(r.to - NOT_HERE as i64, "a thread can't call this function, its package is for the main thread only"); }
            else if r.to >= 0 { if !needs[r.to] { needs[r.to] = true; todo.push(-1 - r.to); } } else if !seen[-1 - r.to] { seen[-1 - r.to] = true; todo.push(-1 - r.to); }
        }
        for w in workers { if seen[w.instance] && !seen[w.packer] { seen[w.packer] = true; } }
    }
    for g in globals.len as i32 { if needs[g] && !globals[g].fixed { list.push(g); } }
}
// What is free in a pool goes along with it.
fn write_side(out: Val, g: i64) {
    if globals[g].pool == 0 { return; } let side = free_of(g);
    append_raw(out, side.a, const64(SIDE_ARRAY), 0); write_wire(out, side, 0);
}
fn read_side(g: i64, cursor: i32) {
    if globals[g].pool == 0 { return; } open_pool(global_place(g), globals[g].pool); let side = free_of(g);
    let at = get_slot(cursor); copy_bytes(side.a, at, const64(SIDE_ARRAY)); set_slot(cursor, add64(at, SIDE_ARRAY)); read_wire(side, cursor, 0);
}
fn free_of(g: i64) -> Val { let slots = globals[g].pool == 1; let side = side_of(global_place(g), if slots { grow_of(TY_I64) } else { global_type(names[intern("rt::Runs")].global, -1) }, 0); return if slots { side } else { memory(grow_of(leaf_of_runs()), side.a, SIDE_ARRAY, ALIAS_REFERENCE) }; }
fn leaf_of_runs() -> i32 { return global_type(names[intern("rt::Leaf")].global, -1); }
fn global_place(g: i64) -> Val { return memory(globals[g].resolved, const64(globals[g].address), 0, ALIAS_REFERENCE + plain_class(globals[g].resolved)); }
// The functions that need to know all others: those that write globals, and
// the one that a new thread starts with.
fn lower_late(x: i32) {
    maker = x; begin_made(instances[x].f); let address = put(O_PARAM, W64, -1, -1, -1, 0); var list: i32[>..] = [];
    if x != worker_entry {
        for w in workers { if w.packer == x { globals_of(w.instance, list); } }
        for g in list { if globals[g].kind != G_CONST && leads_off(globals[g].resolved) { var s: u8[>..] = "a thread has its own copy of this, and the references in it lead nowhere there: `"; s.append(name_text(globals[g].name)); s.append("`"); error_at(globals[g].at, s); return; } }
        let out = memory(grow_of(TY_U8), address, 0, ALIAS_REFERENCE); for g in list { write_wire(out, global_place(g), 0); write_side(out, g); }
    } else {
        ops[address].kind = W32; let id = address; let given = put(O_PARAM, if small { W32 } else { W64 }, -1, -1, -1, 1); let start = if small { unary(L_EXTENDU, given) } else { given }; let cursor = new_slot(TY_I64); set_slot(cursor, start);
        for w in workers {
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, id, number_op(w.number)), false); let first = open_vals.len; let f: i64 = instances[w.instance].f;
            for k in 0..fns[f].param_count { let place = room_for(type_lists[instances[w.instance].params + 1 + k]); read_wire(place, cursor, 0); open_vals.push(place); }
            list.clear(); globals_of(w.instance, list); for g in list { read_wire(global_place(g), cursor, 0); read_side(g, cursor); }
            call_instance(w.instance, first, 0, -1, Val {}); open_vals.resize(first); finish(frames[0], Val {}, 0); close_label(next);
        }
    }
    finish(frames[0], Val {}, 0); ir_end();
}
