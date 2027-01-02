// From the syntax tree of a function to its instructions, in one pass that
// also finds the types. Structs without arrays live in variables, one for each
// plain field, and only go to memory where a reference needs them there.
import ir;

struct Text { start: i64, len: i64, address: i64, next: i32 }     // start: in `image`
// If a text is there: what never changes and is written already.
fn is_text(address: i64, len: i64) -> bool { return in_image(address) && statics[place_number(address)].kind == P_TEXT && place_offset(address) + len <= statics[place_number(address)].size; }
fn known_text(start: i64, len: i64, bucket: i64) -> i64 { var t = all.text_heads[bucket]; fence(); while t >= 0 { let one = texts[t]; if one.len == len && same(image[one.start..one.start + len], strings[start..start + len]) { return one.address; } t = one.next; } return -1; }
fn text_address(start: i64, len: i64) -> i64 {
    var h: u32 = 0; for c in strings[start..start + len] { h = (h ^ c) * 16777619; }
    let bucket = h >> 8 & 1023; var t = known_text(start, len, bucket); if t >= 0 { return t; } lock(); t = known_text(start, len, bucket); if t >= 0 { unlock(); return t; }
    let address = new_static(P_TEXT, 0, 0); let at = image.len; statics[place_number(address)].size = len; image.append(strings[start..start + len]);
    texts.push(Text { start: at, len: len, address: address, next: all.text_heads[bucket] }); fence(); all.text_heads[bucket] = texts.len as i32 - 1; unlock(); return address;
}

// ---- functions to compile -----------------------------------------------------

struct Instance { f: i32, bound: i32, params: i32, results: i32, next: i32, symbol: i32 = -1, open: bool = false, hint: i32 = -1, never: bool = false }
var in_start: bool = false;       // compiling what runs before main

// A function whose text is being compiled: the one that is made, or one that is
// expanded into it.
// site: -1, or for text of the standard library the line of the program that called
// it, which is what messages name. 0 if only the program knows when it runs.
struct Frame {
    f: i32, space: i32, here: i32, parent: i32, results: i32 = -1, expanded: bool,
    out: i32, slots: i32 = -1, value: Val = Val {}, target: Val = Val {}, tail: bool = false, site: i64 = -1, at: i32 = -1, defers: i64 = 0, names: i32 = 0, vars: i64 = 0, tokens: i64 = 0, level: i32 = 0, ended: bool = false, ignores: bool = false,      // ended: the text ends with its result, ignores: it has declared `_`
}
var frames: Frame[>..] = [];
struct Loop { frame: i32, out: i32, again: i32, join: Join, want: i32, defers: i64, vars: i64, tokens: i64, early: bool, function: bool = false, valued: bool = false, kinds: i64 = -1, name: i32 = -1 }
var loops: Loop[>..] = [];
struct Join { index: i32 = -1, linear: i32 = 0, lent: bool = false, fixed: u8 = 0, type_id: i32 = -1, slots: i32 = -1, target: Val = Val {}, own: bool = false, flex: bool = true, empty: bool = false, many: i64 = -1, count: i64 = 0, level: i32 = 0 }      // linear: the number of the value, if that is linear, lent: one that isn't came already
var joins: Join[>..] = [];
struct Defer { written: Val }       // a block, run when what is around it is left
var defers: Defer[>..] = [];
struct Part { op: i32, from: i32 = 0 }
var parts: Part[>..] = [];        // the leaves of the values with several
var multi: Val[>..] = [];         // values of calls with several results
var open_vals: Val[>..] = [];     // while a list of values is made
var params_at: i32 = 0;           // of the function that is made: where its results go
var frame_top: i64 = 0;
var frame_max: i64 = 0;
var stack_top: i64 = 0;
var stack_max: i64 = 0;
var frame_op: i32 = 0;
var stacks_op: i32 = 0;

// Names that are assigned, and names whose place in memory is needed, in the
// functions that are open: stamped with the number of the frame.
var stamp: i32 = 0;
var assigned: i32[>..] = [];
var changed_names: i32[>..] = [];
var in_memory: i32[>..] = [];
var parts_in_memory: i32[>..] = [];       // only what a part of it is: a slice has its elements elsewhere

let V_MANY: u8 = 8;       // a: first in `multi`, offset: how many
let ERROR: Val = Val { kind: V_VALUE, flex: true, type_id: 6, a: 0 };

// A value of this type, or what is read from it: an index is a plain number that says so.
fn as_type(v: Val, t: i32) -> Val { var r = v; r.type_id = number_type(t); r.index = types[t].index; return r; }
fn type_with(v: Val) -> i32 { return if v.index > 0 { index_with(v.type_id, v.index) } else { v.type_id }; }
fn value_of(t: i32, op: i32) -> Val { return Val { kind: V_VALUE, type_id: number_type(t), a: op, index: types[t].index }; }
fn number(v: i64) -> Val { return Val { kind: V_VALUE, flex: true, type_id: TY_I64, a: written_number(v) }; }
// One that looks like a place is added up by the program.
fn written_number(v: i64) -> i32 { return if is_place(v) { pure(L_ADD, W64, const64(v - (1 << 52)), const64(1 << 52)) } else { const64(v) }; }
fn memory(t: i32, address: i32, offset: i64, alias: i32, from: i32 = 0, fixed: u8 = 0) -> Val { return Val { kind: V_MEMORY, fixed: fixed, type_id: number_type(t), a: address, alias: alias, offset: offset, from: from, index: types[t].index }; }
fn within(fixed: u8) -> u8 { return if fixed == 2 { 1 } else { fixed }; }
fn inside(v: Val, t: i32) -> Val { return memory(t, v.a, v.offset, v.alias, v.from, v.fixed); }
fn field_fixed(v: Val, f: i64) -> u8 { let own = fields[f].fixed; return if v.fixed == 0 || own == 1 { own } else if own == 3 && v.fixed >= BY_PARAM { 3 } else { within(v.fixed) }; }
fn field_of(v: Val, f: i64) -> Val { return memory(fields[f].type_id, v.a, v.offset + fields[f].offset, fields[f].alias, v.from, field_fixed(v, f)); }
fn item_of(v: Val, i: i64) -> Val { let t = types[v.type_id].a; let at = v.offset + i * types[t].size; return memory(t, v.a, at, v.alias, if v.from == 0 { 0 } else { fact(X_ITEM, v.from, beyond(v), 0, t, at) }, within(v.fixed)); }
// How far a place is from where its entry in the trace starts.
fn beyond(v: Val) -> i64 { return if v.from == 0 { 0 } else { v.offset - trace[v.from].start }; }
// Where a reference to the place comes from.
fn whence(v: Val) -> i32 { if v.from == 0 || v.kind != V_MEMORY || v.offset == 0 && trace[v.from].start == 0 { return v.from; } return fact(X_PART, v.from, beyond(v), 0, v.type_id); }
fn leads(t: i32, op: i32, from: i32) -> Val { return Val { kind: V_VALUE, type_id: number_type(t), a: op, from: from, index: types[t].index }; }
fn wrong(node: i64, message: const u8[:]) -> Val { node_error(node, message); return number(0); }
// Whether a value can go where an index is expected, or one of the other way around
// into something that plain numbers can be written to.
fn agrees(v: Val, to: i32, node: i64) {
    if dead || v.type_id < 0 || v.type_id == TY_NULL || v.type_id == TY_EMPTY || v.kind == V_NONE || is_code(v) { return; } let wanted = index_in(to); let given = if v.index > 0 { v.index } else { index_in(v.type_id) }; if given == wanted || wanted == 0 && types[to].class != C_REF && types[to].class != C_SLICE { return; }
    if types[to].class == C_PLAIN && index_fits(given, wanted) || wanted == 0 && types[to].fixed || wanted != 0 && given == 0 && is_array(v.type_id) && !is_plain(types[v.type_id].a) && types[types[v.type_id].a].class != C_PLAIN { return; }
    var s: u8[>..] = []; s.append("expected "); type_text(to, s); s.append(", got "); type_text(v.type_id, s); if v.index > 0 { index_text(v.index, s); } s.append(if wanted == 0 { ": plain numbers could be written there" } else { ": only `as` makes an index" }); node_error(node, s);
}

// Warnings are only for the program's own text, and not where types are open.
fn warn(kind: u8, at: i32, a: i32 = 0, b: i32 = 0) {
    if dead || needed >= 0 || all.warned.len == all.warned.cap { return; } let f: const Fn& = fns[frames[frame].f]; if (f.flags & (FN_GENERIC | FN_LIBRARY)) != 0 || f.closure >= 0 || from_outside(at) { return; }
    lock(); all.warned.push(Warned { at, kind, a, b }); unlock();
}
fn warn_old(f: i64, at: i32) { for o in old_functions { if o.f == f { warn(WARN_OLD, at, o.start, o.len); } } }
// What is outside can want numbers at places that fit their size.
fn frame_room(size: i64) -> i64 { let at = if size >= 8 { frame_top + 7 & ~7 } else { frame_top + 3 & ~3 }; frame_top = at + size; if frame_top > frame_max { frame_max = frame_top; } return at; }
// Places that a statement or block makes are free again behind it, except those
// that hold what comes out of it. `floors` has what stays, for each open one.
// Operation `op` of the function that is made is one of its parameters.
fn note_param(op: i32, t: i32) -> i32 { return fact(X_PARAM, ops[op].imm as i32, 0, 0, t); }
struct Floor { frame: i64 = 0, stack: i64 = 0, first: i32 = 0 }
var floors: Floor[>..] = [];
fn level() -> i32 { return floors.len as i32; }
fn open_rooms() { floors.push(Floor { first: trace_len }); }
fn close_rooms(room: i64, stacks: i64) { let f = floors.pop(); frame_top = max(room, f.frame); stack_top = most_strides(stacks, f.stack); note_drop(f.first, frame_top); }
// What was made last is needed until the end of what `owner` opened.
fn outlives(owner: i32) { for l in owner as i64..floors.len { floors[l].frame = frame_top; floors[l].stack = stack_top; } }
// Numbers in the frame that are needed in all of the function.
fn frame_stays() { for l in 0..floors.len { floors[l].frame = frame_top; } }
// If the memory is limited, but large, arrays that don't hold bytes can get more: most arrays are
// texts, and those that grow most hold numbers or structs.
inline fn uneven() -> bool { return max_pages >= 65536 && max_pages <= 1048576; }
fn most_strides(a: i64, b: i64) -> i64 { return max(a / WIDE, b / WIDE) * WIDE + max(a & WIDE - 1, b & WIDE - 1); }
fn strides_of(element: i32) -> i64 { return if uneven() && types[element].size >= 4 { WIDE + 1 } else { 1 }; }
fn strides_for(element: i32) -> i64 { return strides_of(element) + (if types[element].owner { 1 } else { 0 }); }
fn new_stack(element: i32) -> i32 { return new_strides(strides_for(element)); }
fn new_strides(count: i64) -> i32 {
    if filling { return const64(new_static(P_ARRAY, count, 0)); }
    let at = stack_top; stack_top += count; stack_max = most_strides(stack_max, stack_top);
    return if at == 0 { stacks_op } else { binary(L_ADD, stacks_op, far(at, 1)) };
}

// ---- values ----------------------------------------------------------------------

fn leaf_type(t: i32, i: i64) -> i32 { return leaves[types[t].leaves + i].type_id; }
fn leaf_alias(v: Val, i: i64) -> i32 {
    if types[v.type_id].class == C_STRUCT { return leaves[types[v.type_id].leaves + i].alias; }
    return v.alias + i as i32;
}
fn read(address: i32, offset: i64, t: i32, alias: i32) -> i32 {
    // What never changes and is laid out already.
    if alias == ALIAS_FIXED && is_const(address) && in_image(const_value(address) + offset) { return const64(image_read(image_at(const_value(address) + offset))); }
    return load(address, offset, t, alias);
}
fn constant_of(op: i32, node: i64) -> i64 { if !is_const(op) { node_error(node, "this is not constant"); return 0; } return const_value(op); }
// A reference that is kept as a distance: from its own place, or from the
// start of a pool less one. 0 is null.
fn link_origin(v: Val, node: i64) -> i32 {
    let pool = types[v.type_id].def; if pool < 0 { return address_of(v); }
    fence(); if pools[pool].base == 0 { node_error(node, "this pool is not known yet"); }
    return const64(pools[pool].base - 1);
}
fn read_link(v: Val, node: i64) -> i32 {
    let t = types[v.type_id]; let kind = if t.def >= 0 { if t.count == 1 { TY_U8 } else if t.count == 2 { TY_U16 } else if t.count == 4 { TY_U32 } else { TY_I64 } } else if t.count == 1 { TY_I8 } else if t.count == 2 { TY_I16 } else if t.count == 4 { TY_I32 } else { TY_I64 };
    let far = widened(load(v.a, v.offset, kind, v.alias), kind, TY_I64); let target = binary(L_ADD, link_origin(v, node), far);
    return if t.optional { choose(unary(L_EQZ, far), const64(0), target) } else { target };
}
// Whether a distance can be at the place that it leads to. That would be 0, which means null.
recursive fn starts_with_link(t: i32) -> bool { let c = types[t]; return is_link(t) || c.class == C_STRUCT && c.field_count > 0 && starts_with_link(fields[c.fields].type_id) || c.class == C_FIXED && starts_with_link(c.a); }
fn write_link(v: Val, target: i32, node: i64, from: i32 = 0, moved: i32 = 0) {
    let t = types[v.type_id]; if from > 0 && !dead { let root = if t.def >= 0 { note_global(type_lists[pools[t.def].path + 1], pools[t.def].global_type) } else { v.from }; if root > 0 { let was = barrier; fact(X_LINK, root, 0, from, moved); barrier = was; } } var far = binary(L_SUB, target, link_origin(v, node)); if t.optional { if t.def < 0 && !is_const(target) && starts_with_link(t.a) { check(lnot(binary(I_AND, unary(L_EQZ, far), lnot(unary(L_EQZ, target)))), line_of(node), WHY_SELF); } far = choose(unary(L_EQZ, target), const64(0), far); }
    if t.def >= 0 && (target == frame_op || ops[target].code == L_ADD && ops[target].a == frame_op) { node_error(node, "this is not in its pool yet"); }
    let kind = if t.count == 1 { TY_U8 } else if t.count == 2 { TY_U16 } else if t.count == 4 { TY_U32 } else { TY_I64 };
    if t.count < 8 { let bits = const64(64 - t.count * 8); let near = binary(if t.def >= 0 { L_SHRU } else { L_SHRS }, binary(L_SHL, far, bits), bits); check(binary(L_EQ, near, far), line_of(node), WHY_FAR); }
    if t.count == 4 && t.def < 0 { all.near = true; }
    store(v.a, v.offset, kind, v.alias, widened(far, TY_I64, kind));
}
fn leaf(v: Val, i: i64) -> i32 {
    if errors > 0 && (v.type_id < 0 || i >= leaf_count(v.type_id)) { return const64(0); }
    if v.kind == V_VALUE { return v.a; }
    if v.kind == V_MEMORY && is_link(v.type_id) { return read_link(v, 0); }
    if v.kind == V_LEAVES { return parts[v.a + i].op; }
    if v.kind == V_SLOTS { return get_slot(v.a + i); }
    if v.kind == V_MEMORY {
        note_place(v.from); let l = leaves[types[v.type_id].leaves + i];
        return read(v.a, v.offset + l.offset, l.type_id, leaf_alias(v, i));
    }
    return const64(0);
}
// Where a leaf comes from, if it is a reference.
fn leaf_from(v: Val, i: i64) -> i32 {
    if v.kind == V_VALUE { return v.from; } if v.kind == V_LEAVES { return parts[v.a + i].from; } if v.kind == V_NONE || dead { return 0; }
    let l = leaves[types[v.type_id].leaves + i]; if l.to < 0 { return 0; }
    if v.kind == V_SLOTS { return fact(X_GET, v.a + i as i32); } if v.from == 0 { return 0; } return fact(X_LOAD, v.from, beyond(v) + l.offset, 0, l.to);
}
fn leaf_count(t: i32) -> i64 { return types[t].leaf_count; }
fn pair(t: i32, a: i32, b: i32, from: i32 = 0) -> Val { parts.push(Part { a, from }); parts.push(Part { b }); return Val { kind: V_LEAVES, type_id: t, a: parts.len as i32 - 2 }; }
// Of several values, the first is meant where one is needed.
fn first_of(v: Val) -> Val { return if v.kind == V_MANY && v.offset > 0 { multi[v.a] } else { v }; }
// The value as it is now, whatever happens to its place later.
// One that is a distance leads to where it is itself, or into its pool.
fn leads_to(link: Val) -> i32 {
    if link.from == 0 { return 0; } let t = types[link.type_id]; if t.def < 0 { return fact(X_LOAD, link.from, beyond(link), 1, t.a); }
    return fact(X_ELEMENT, note_global(type_lists[pools[t.def].path + 1], pools[t.def].global_type), 0, 0, t.a);
}
fn settle(v: Val) -> Val {
    if v.kind == V_MEMORY && is_link(v.type_id) { return leads(reference_to(types[v.type_id].a, types[v.type_id].optional, types[v.type_id].fixed || v.fixed == 1), read_link(v, 0), leads_to(v)); }
    if v.kind != V_SLOTS && v.kind != V_MEMORY || !types[v.type_id].flat { return v; }
    let n = leaf_count(v.type_id); let fixed: u8 = if (v.kind == V_SLOTS || is_lent_slice(v)) && v.fixed >= BY_PARAM { v.fixed } else { 0 };
    if n == 1 && types[v.type_id].class != C_STRUCT { return Val { kind: V_VALUE, flex: v.flex, inverse: v.inverse, fixed: fixed, type_id: v.type_id, a: leaf(v, 0), from: leaf_from(v, 0), linear: v.linear, index: v.index }; }
    let at = parts.len; for i in 0..n { parts.push(Part { 0 }); }
    for i in 0..n { let l = Part { leaf(v, i), leaf_from(v, i) }; parts[at + i] = l; }
    return Val { kind: V_LEAVES, fixed: fixed, type_id: v.type_id, a: at as i32, linear: v.linear };
}
fn address_of(v: Val) -> i32 { return add64(v.a, v.offset); }
// Where something is for a message: a line, and the file in C.
fn line_of(node: i64) -> i64 { if frames[frame].site >= 0 { return frames[frame].site; } let line: i64 = nodes[node].line; return if to_c { source_of(nodes[node].at) << 20 | line } else { line }; }
let WHY_BOUNDS: i64 = 0;
let WHY_NULL: i64 = 1;
let WHY_DIVISION: i64 = 2;
let WHY_POP: i64 = 3;
let WHY_SLICE: i64 = 4;
let WHY_FULL: i64 = 5;
let WHY_ROOM: i64 = 27;
let WHY_INDEX: i64 = 28; let WHY_POPPED: i64 = 29; let WHY_POOL: i64 = 30; let WHY_RUN: i64 = 31; let WHY_MOVED: i64 = 32; let WHY_STORED: i64 = 33; let WHY_BROKEN: i64 = 34; let WHY_NEGATIVE: i64 = 35; let WHY_FILL: i64 = 36; let WHY_CAPACITY: i64 = 37;
let WHY_DEEP: i64 = 38;
let WHY_ASSERT: i64 = 6;
let WHY_FAR: i64 = 7;
let WHY_LENGTH: i64 = 8;
let WHY_RANGE: i64 = 9;
let WHY_THREAD: i64 = 10;
let WHY_LIMIT: i64 = 11;
let WHY_OVERFLOW: i64 = 12;
let WHY_CAST: i64 = 13;
let WHY_FLOAT: i64 = 14;
let WHY_FRACTION: i64 = 15;
let WHY_GREW: i64 = 16; let WHY_ELEMENT: i64 = 17; let WHY_SLOTS: i64 = 18; let WHY_RUNS: i64 = 19; let WHY_FREED: i64 = 20; let WHY_LEFT: i64 = 21; let WHY_FINISHED: i64 = 22; let WHY_UNFINISHED: i64 = 23; let WHY_ANSWER: i64 = 24; let WHY_SELF: i64 = 25; let WHY_HELD: i64 = 26;
// Whether numbers that don't fit stop the program, except in the prelude.
var debugging: bool = false; var prelude_space: i32 = -1;
fn strict(node: i64) -> bool { return debugging && !dead && here != prelude_space; }
// Whether what a reference or slice leads to may be written.
fn reaches(v: Val) -> u8 { return if types[v.type_id].fixed || is_link(v.type_id) && v.fixed == 1 { 1 } else if v.kind == V_VALUE || v.kind == V_LEAVES || (v.kind == V_SLOTS || is_lent_slice(v)) && v.fixed >= BY_PARAM { v.fixed } else { 0 }; }
// Whether it is a slice that a reference leads to. What a parameter leads to this way counts as its own.
fn is_lent_slice(v: Val) -> bool { return v.kind == V_MEMORY && types[v.type_id].class == C_SLICE && v.alias == ALIAS_REFERENCE + plain_class(v.type_id); }
// Whether the elements or fields of a place, or what it leads to, can be written.
// What calls gave that leads somewhere, and which of their arguments could only
// be read.
struct FromCall { instance: i32, result: i32, given: i64, asked: bool = false }
var from_calls: FromCall[>..] = [];
// Whether what the function gives as result k leads to something that can only be
// read: its own, what an argument leads to, or what another call gave.
struct Relay { next: i32, result: i32, instance: i32, inner: i32, given: i64 }
fn note_given(r: Val, t: i32, k: i32) {
    if dead || types[t].fixed || types[t].class != C_REF && types[t].class != C_SLICE { return; } let how = reaches(r); let own .= traced[maker]; if how == 0 || how == 2 || k > 30 { return; }
    if how == 1 { own.gives |= 1 << k; return; } if how < BY_RESULT { if k < 4 { own.passes[k] |= 1 << (how - BY_PARAM) as i64; } return; }
    let c = from_calls[how - BY_RESULT]; lock(); if relays.len < relays.cap { relays.push(Relay { own.relay, k, c.instance, c.result, c.given }); own.relay = relays.len as i32; } unlock();
}
recursive fn gives_const(x: i32, k: i32, given: i64, depth: i64) -> bool {
    let t: const Traced& = traced[x]; if k > 30 || depth > 30 { return false; } if (t.gives >> k & 1) != 0 || k < 4 && (t.passes[k] & given) != 0 { return true; }
    var i = t.relay; while i > 0 { let r = relays[i - 1]; if r.result == k && gives_const(r.instance, r.inner, r.given, depth + 1) { return true; } i = r.next; } return false;
}
// Whether a reference to a slice leads to one that can only read.
fn deep(t: i32) -> bool { return types[t].class == C_REF && types[types[t].a].class == C_SLICE && types[types[t].a].fixed; }
fn deepened(t: i32) -> i32 { let a = types[t].a; return if types[a].class == C_SLICE && !types[a].fixed { reference_to(slice_of(types[a].a, true), types[t].optional, types[t].fixed) } else { t }; }
fn writable(fixed: u8, node: i64) -> bool {
    if fixed == 0 || dead { return true; }
    if fixed >= BY_RESULT { let c .= from_calls[fixed - BY_RESULT]; if !c.asked { c.asked = true; lock(); asks.push(Asked { c.instance, -2 - c.result, nodes[node].at, nodes[node].line, c.given }); unlock(); } return true; }
    if fixed >= BY_PARAM { traced[maker].writes |= 1 << (fixed - BY_PARAM) as i64; return true; }
    node_error(node, "this can only be read: it is `const`, or a copy"); return false;
}
fn read_only(v: Val) -> bool { let c = types[v.type_id].class; return if c == C_REF || c == C_SLICE { reaches(v) == 1 || deep(v.type_id) } else { v.fixed == 1 || v.fixed == 2 }; }
// The type of a reference or slice, `const` if its place may only be read.
fn leading(t: i32, fixed: u8) -> i32 {
    if fixed == 0 || fixed >= BY_PARAM || types[t].fixed { return t; } if types[t].class == C_SLICE { return slice_of(types[t].a, true); }
    return if types[t].class == C_REF && types[t].count == 0 { reference_to(types[t].a, types[t].optional, true) } else { t };
}
fn typed(v: Val, t: i32) -> Val { var r = v; if (!types[v.type_id].fixed && (!deep(v.type_id) || deep(t))) || types[t].fixed { r.type_id = t; } return r; }
// Whether a value can be kept by a place that is not `const`.
fn keeps_const(t: i32, v: Val, node: i64) {
    let c = types[t].class; if (c == C_REF || c == C_SLICE) && !types[t].fixed && v.type_id != TY_EMPTY && (reaches(v) == 1 || deep(v.type_id) && !deep(t)) && !dead { node_error(node, "what this leads to can only be read, so its place needs a `const` type"); }
}
fn to_place(t: i32, v: Val, from: i32) -> Val { if kept_lengths.len > 0 && !types[t].fixed { length_changes(v); } var r = leads(leading(if types[v.type_id].class == C_SLICE && reaches(v) == 1 { deepened(t) } else { t }, v.fixed), address_of(v), from); if v.fixed >= BY_PARAM { r.fixed = v.fixed; } return r; }
// Follows references to the place they lead to.
fn relies(address: i32, node: i64) -> bool { let o = ops[address]; if o.code != O_GET || !slots[o.imm].had { return false; } slots[o.imm].relied = node as i32; return true; }
fn not_null(v: Val, address: i32, node: i64) {
    let some = lnot(unary(L_EQZ, address)); if !dead && !(v.kind == V_MEMORY && (is_const(v.a) || v.a == frame_op || v.alias == ALIAS_ANY)) && !is_assured(v) && !(is_const(some) && const_value(some) != 0) && known[some] != 2 && !relies(address, node) { node_error(node, "this can be null here, look at it first"); } check(some, line_of(node), WHY_NULL);
}
fn deref(start: Val, node: i64) -> Val {
    var v = first_of(start);
    while types[v.type_id].class == C_REF {
        let fixed = reaches(v);
        let address = leaf(v, 0); let from = leaf_from(v, 0); let target = types[v.type_id].a; note_use(from);
        if types[v.type_id].optional { not_null(v, address, node); }
        v = memory(target, address, 0, ALIAS_REFERENCE + plain_class(target), from, fixed);
    }
    return v;
}
fn scalar(v: Val, node: i64) -> i32 { let d = deref(v, node); if d.type_id == TY_VOID { node_error(node, "this has no value"); return const64(0); } return leaf(d, 0); }

// ---- numbers -----------------------------------------------------------------------

fn bits_of_type(t: i32) -> i64 { return plain_size(t) * 8; }
fn normal(op: i32, t: i32) -> i32 {
    if t == TY_U8 { return binary(I_AND, op, const32(255)); } if t == TY_U16 { return binary(I_AND, op, const32(65535)); }
    if t == TY_I8 { return unary(I_EXTEND8, op); } if t == TY_I16 { return unary(I_EXTEND16, op); }
    return op;
}
fn convert_number(op: i32, from: i32, to: i32) -> i32 {
    if from == to { return op; }
    if is_float(from) || is_float(to) { return convert_float(op, from, to); }
    return widened(op, from, to);
}
var wrapped: i32 = 0;   // the function of that name
fn convert_float(op: i32, from: i32, to: i32) -> i32 {
    let wide_from = machine(from) == W64; let wide_to = machine(to) == W64;
    if is_float(from) {
        if is_float(to) { return unary(if to == TY_F64 { 0xbb } else { 0xb6 }, op); }
        // Rounds toward zero and keeps the low bits. What an i64 can't hold is rare.
        let v = if from == TY_F64 { op } else { unary(0xbb, op) }; var whole = pure(O_TRUNCATE, W64, v, -1, -1, 6);
        if !is_const(op) {
            let slot = new_slot(TY_I64); set_slot(slot, whole); let out = open_label(O_BLOCK);
            jump_if(out, binary(L_LTU, const64(1), binary(L_SUB, whole, const64(9223372036854775807))), true); whole = unary(0xbd, v);
            request(wrapped); note_reach(-1 - wrapped); op_args.push(whole);
            set_slot(slot, put_effect(O_CALL, W64, (op_args.len - 1) as i32, 1, 1, wrapped)); close_label(out); whole = get_slot(slot);
        }
        return normal(if wide_to { whole } else { unary(I_WRAP, whole) }, to);
    }
    let which = (if to == TY_F64 { 0xb7 } else { 0xb2 }) + (if wide_from { 2 } else { 0 }) + (if is_signed(from) { 0 } else { 1 });
    return unary(which as u8, op);
}
// Integers of other sizes. Smaller ones keep the low bits.
fn widened(op: i32, from: i32, to: i32) -> i32 {
    let wide_from = machine(from) == W64; let wide_to = machine(to) == W64;
    if wide_from && wide_to { return op; }
    if wide_to { return unary(if is_signed(from) { L_EXTENDS } else { L_EXTENDU }, op); }
    let low = if wide_from { unary(I_WRAP, op) } else { op };
    if bits_of_type(to) >= 32 || !wide_from && (bits_of_type(from) < bits_of_type(to) && (!is_signed(from) || is_signed(to))) { return low; }
    return normal(low, to);
}
// Whether a number without a type of its own can have this one.
fn adapts(v: Val, t: i32) -> bool {
    if is_const(v.a) { let x = const_value(v.a); return fits(if v.inverse && x < 0 { ~x } else { x }, t); } if !is_integer(v.type_id) { return true; }
    var r = Range { 0x7fffffffffffffff, -0x7fffffffffffffff - 1 }; return !constants_of(v.a, r, 8) || fits(r.low, t) && fits(r.high, t);
}
// The least and the largest constant in `if`s and sums, as in `(if c { 300 } else { 0 }) + 1`. False if it has more in it than constants.
recursive fn constants_of(id: i32, r: Range&, depth: i64) -> bool {
    if is_const(id) { let v = const_value(id); r.low = min(r.low, v); r.high = max(r.high, v); return true; }
    let o = ops[id]; if depth == 0 || o.a < 0 { return false; }
    if o.code == O_SELECT { return constants_of(o.a, r, depth - 1) && constants_of(o.b, r, depth - 1); }
    return (o.code >= I_ADD && o.code <= I_ADD + 14 || o.code >= L_ADD && o.code <= L_ADD + 14 || o.code == L_EXTENDS || o.code == L_EXTENDS + 1 || o.code == 0xa7) && constants_of(o.a, r, depth - 1) && (o.b < 0 || constants_of(o.b, r, depth - 1));
}
fn fits(v: i64, t: i32) -> bool {
    if t == TY_I64 || t == TY_VARINT || is_float(t) { return true; } if t == TY_U64 { return v >= 0; }
    let bits = bits_of_type(t);
    if is_signed(t) { return v >= -(1 << bits - 1) && v < 1 << bits - 1; }
    return v >= 0 && v < 1 << bits;
}
fn common_type(a: i32, b: i32) -> i32 {
    if a == b { return a; }
    if is_float(a) || is_float(b) { return if a == TY_F64 || b == TY_F64 || !is_float(a) && bits_of_type(a) > 32 || !is_float(b) && bits_of_type(b) > 32 { TY_F64 } else { TY_F32 }; }
    let x = bits_of_type(a); let y = bits_of_type(b);
    if is_signed(a) == is_signed(b) { return if x > y { a } else { b }; }
    let signed_type = if is_signed(a) { a } else { b }; let other = if is_signed(a) { b } else { a };
    if bits_of_type(signed_type) > bits_of_type(other) { return signed_type; }
    if bits_of_type(signed_type) == 8 && bits_of_type(other) == 8 { return TY_I16; }
    return if bits_of_type(other) >= 32 { TY_I64 } else { TY_I32 };
}
// The type of one of two numbers that the other can become without `as`, or -1.
fn joined_type(a: i32, b: i32) -> i32 {
    if is_float(a) != is_float(b) { return if is_float(a) { a } else { b }; }
    let t = common_type(a, b); return if (t == a || t == b) && ((a == TY_U64) == (b == TY_U64) || !is_signed(a) && !is_signed(b)) { t } else { -1 };
}
// Whether all numbers of one type are numbers of the other.
fn goes_into(from: i32, to: i32) -> bool { return common_type(from, to) == to && !(from == TY_U64 && is_signed(to)); }
// Whether the value of 64 bits is a number of the type.
fn within(v: i32, t: i32) -> i32 { let bits = bits_of_type(t); return if is_signed(t) { binary(L_LTU, add64(v, 1 << bits - 1), const64(1 << bits)) } else { binary(L_LTU, v, const64(1 << bits)) }; }
// `-x` is `0 - x`, except for what is said about it.
var negating: bool = false;
fn negated(t: i32, x: i32, node: i64) -> i32 { negating = true; let r = arithmetic(T_SUB, t, const_of(machine(t), 0), x, node); negating = false; return r; }
fn check_overflow(op: u8, t: i32, a: i32, b: i32, node: i64) {
    let least = const64(-1 << 63); let at: u8 = if op == T_ADD { 0 } else if op == T_SUB { 1 } else if op == T_MUL { 2 } else { 3 };
    let less = negating && is_const(a); let how: i64 = if less { USED_LESS } else { at as i64 + 1 };
    if bits_of_type(t) < 64 { let x = unary(L_EXTENDS, a); let y = unary(L_EXTENDS, b); check_numbers(within(binary(L_ADD + at, x, y), t), line_of(node), WHY_OVERFLOW, how, t, if less { y } else { x }, y); return; }
    let minus = binary(L_EQ, b, const64(-1)); if op == T_DIV { check_numbers(lnot(binary(I_AND, minus, binary(L_EQ, a, least))), line_of(node), WHY_OVERFLOW, how, t, a, b); return; }
    let r = binary(L_ADD + at, a, b);
    let ok = if op == T_ADD { lnot(binary(L_LTS, binary(L_ADD + 7, binary(L_ADD + 9, a, r), binary(L_ADD + 9, b, r)), const64(0))) }
        else if op == T_SUB { lnot(binary(L_LTS, binary(L_ADD + 7, binary(L_ADD + 9, a, b), binary(L_ADD + 9, a, r)), const64(0))) }
        else { let odd = binary(I_OR, minus, unary(L_EQZ, b)); choose(odd, lnot(binary(I_AND, minus, binary(L_EQ, a, least))), binary(L_EQ, binary(L_ADD + 3, r, choose(odd, const64(1), b)), a)) };
    check_numbers(ok, line_of(node), WHY_OVERFLOW, how, t, if less { b } else { a }, b);
}
fn float64(v: f64) -> i32 { return pure(O_F64, WF64, -1, -1, -1, float_text::bits_of(v) as! i64); }
// For `as`, in contrast to `as!`.
fn check_cast(v: i32, from: i32, to: i32, node: i64) {
    if to == TY_BOOL || from == TY_BOOL || is_float(to) || is_const(v) && !is_float(from) && is_literal(nodes[node].a) { return; }
    if is_float(from) {
        let x = convert_number(v, from, TY_F64); let how = if from == TY_F32 { USED_F32 } else { USED_F64 }; let bits = bits_of_type(to) - (if is_signed(to) { 1 } else { 0 }); var high = 1.0; for i in bits { high *= 2.0; }
        check_numbers(binary(I_AND, binary(0x66, x, float64(if is_signed(to) { -high } else { 0.0 })), binary(0x63, x, float64(high))), line_of(node), WHY_FLOAT, how, to, unary(0xbd, x), x); check_numbers(binary(D_EQ, unary(0x9d, x), x), line_of(node), WHY_FRACTION, how, to, unary(0xbd, x), x); return;
    }
    if goes_into(from, to) { return; } let x = widened(v, from, TY_I64);
    check_numbers(if bits_of_type(to) < 64 { within(x, to) } else { lnot(binary(L_LTS, x, const64(0))) }, line_of(node), WHY_CAST, if is_signed(from) { USED_SIGNED } else { USED_UNSIGNED }, to, x, x);
}
fn arithmetic(op: u8, t: i32, a: i32, b: i32, node: i64) -> i32 {
    if op <= T_DIV && op >= T_ADD && is_signed(t) && strict(node) { if op == T_DIV && !is_const(b) { check(lnot(unary(if machine(t) == W64 { L_EQZ } else { I_EQZ }, b)), line_of(node), WHY_DIVISION); } check_overflow(op, t, a, b, node); }
    if t == TY_F32 || t == TY_F64 {
        let base = if t == TY_F32 { S_ADD } else { D_ADD };
        return binary(base + (op - T_ADD), a, b);
    }
    let wide = machine(t) == W64; let base = if wide { L_ADD } else { I_ADD }; let small = bits_of_type(t) < 32;
    if op == T_DIV || op == T_MOD {
        let zero = if wide { L_EQZ } else { I_EQZ };
        if is_const(b) && const_value(b) == 0 && (nodes[node].kind == N_BINARY || nodes[node].kind == N_ASSIGN) && is_literal(nodes[node].b) { node_error(node, "constant division by zero"); }
        if !is_const(b) || const_value(b) == 0 { check(lnot(unary(zero, b)), line_of(node), WHY_DIVISION); }
        if !is_signed(t) { return binary(base + (if op == T_DIV { 4 } else { 6 }), a, b); }
        if op == T_DIV {
            // The least number divided by -1 stays what it is.
            if is_const(b) && const_value(b) == -1 && !wide { return normal(binary(I_SUB, const32(0), a), t); }
            if t == TY_I32 && !is_const(b) { return unary(I_WRAP, binary(L_ADD + 3, unary(L_EXTENDS, a), unary(L_EXTENDS, b))); }
            // Rounds toward zero, so a shift is only right above it.
            if is_const(b) && log2_of(const_value(b)) > 0 && not_negative(a) { return binary(base + 12, a, const_of(if wide { W64 } else { W32 }, log2_of(const_value(b)))); }
            if wide && !is_const(b) && !not_negative(a) && !not_negative(b) { check(lnot(binary(I_AND, binary(L_EQ, b, const64(-1)), binary(L_EQ, a, const64(-1 << 63)))), line_of(node), WHY_OVERFLOW); }
            return normal(binary(base + 3, a, b), t);
        }
        if is_const(b) && log2_of(const_value(b)) >= 0 { return binary(base + 7, a, const_of(if wide { W64 } else { W32 }, const_value(b) - 1)); }
        let r = binary(base + 5, a, b);
        if not_negative(a) { return r; }
        // Never negative, whatever the signs are.
        let sign = binary(base + 11, r, const_of(if wide { W64 } else { W32 }, 63));
        var size = b;
        if !not_negative(b) { let s = binary(base + 11, b, const_of(if wide { W64 } else { W32 }, 63)); size = binary(base + 1, binary(base + 9, b, s), s); }
        return binary(base, r, binary(base + 7, size, sign));
    }
    if op == T_SHL || op == T_SHR {
        let count = if small { binary(I_AND, b, const32(bits_of_type(t) - 1)) } else { b };
        if op == T_SHL { return normal(binary(base + 10, a, count), t); }
        return binary(base + (if is_signed(t) { 11 } else { 12 }), a, count);
    }
    let offset: u8 = if op == T_ADD { 0 } else if op == T_SUB { 1 } else if op == T_MUL { 2 } else if op == T_AND { 7 } else if op == T_OR { 8 } else { 9 };
    let result = binary(base + offset, a, b);
    return if offset <= 2 { normal(result, t) } else { result };
}
// == != < > <= >= as numbers from 0.
fn compare(op: u8, t: i32, a: i32, b: i32) -> i32 {
    if is_float(t) {
        let base = if t == TY_F32 { S_EQ } else { D_EQ };
        return binary(base + (if op == T_EQ { 0 } else if op == T_NE { 1 } else if op == T_LT { 2 } else if op == T_GT { 3 } else if op == T_LE { 4 } else { 5 }), a, b);
    }
    let base = if machine(t) == W64 { L_EQ } else { I_EQ };
    if op == T_EQ { return binary(base, a, b); } if op == T_NE { return binary(base + 1, a, b); }
    let less = base + (if is_signed(t) { 2 } else { 3 });
    if op == T_LT { return binary(less, a, b); } if op == T_GT { return binary(less, b, a); }
    if op == T_LE { return lnot(binary(less, b, a)); }
    return lnot(binary(less, a, b));
}

// ---- conversion ----------------------------------------------------------------------

// How well a value fits a parameter: 0 exactly, more for worse, -1 not at all.
fn fitness(v: Val, to: i32) -> i64 {
    if !index_used || types[to].index == 0 { return fitness_of(v, to) + (if v.index > 0 && is_plain(to) && alike(v.type_id, to) { 1 } else { 0 }); }
    return if index_fits(v.index, types[to].index) { fitness_of(v, types[to].base) + (if v.index == types[to].index { 0 } else { 1 }) } else { -1 };
}
fn fitness_of(v: Val, to: i32) -> i64 {
    if alike(v.type_id, to) { return if v.flex { 1 } else { 0 }; }
    let target = types[to];
    if is_code(v) { return 0; }
    var t = v.type_id;
    if target.class == C_REF {
        if v.type_id == TY_NULL { return if target.optional { 1 } else { -1 }; }
        if types[t].class == C_REF { t = types[t].a; }
        // A reference to a slice has to lead to one that is as constant.
        if if types[t].class == C_SLICE { t == target.a } else { alike(t, target.a) } { return if v.flex { 7 } else { 1 }; }
        return -1;
    }
    let optional = types[t].class == C_REF && types[t].optional; while types[t].class == C_REF { t = types[t].a; }
    if alike(t, to) { return if optional { 5 } else { 1 }; }
    if is_plain(t) && is_plain(to) {
        if t == TY_BOOL || to == TY_BOOL || t >= TY_NULL || to >= TY_NULL { return -1; }
        if v.flex { if is_float(t) { return if to == TY_F64 { 2 } else if is_float(to) { 9 } else { -1 }; } return if is_float(to) { 6 } else if v.kind == V_VALUE && is_const(v.a) && !adapts(v, to) { -1 } else { 2 }; }
        if is_float(to) { return if is_float(t) { if to == TY_F64 { 3 } else { -1 } } else { 6 }; }
        if is_float(t) { return -1; }
        return if common_type(t, to) == to { 3 } else { -1 };
    }
    if t == TY_EMPTY && is_array(to) { return 2; }
    if is_array(to) && is_array(t) && alike(types[t].a, target.a) { return if target.class == C_SLICE { 2 } else { 4 }; }
    return -1;
}
// `from`, `beyond`: where the array comes from, or its first element if `how` is 0.
struct View { base: i32, len: i32, element: i32, alias: i32, from: i32 = 0, beyond: i64 = 0, how: u8 = 0, fixed: u8 = 0 }
// Where the elements come from; `start` is the offset of the place that is made with it.
fn items(w: View, start: i64 = 0) -> i32 {
    if w.from == 0 || dead || w.how == 0 && start == 0 { return w.from; } if w.how == 0 { return fact(X_PART, w.from, 0, 0, 0, start); }
    let last = trace[w.from].last; if last > barrier { let l = trace[last]; if l.kind == w.how && l.d == w.beyond && l.start == start { return last; } }
    let one = fact(w.how, w.from, w.beyond, 0, w.element, start); trace[w.from].last = one; return one;
}
// The elements of an array of any kind.
fn view_of(v: Val, node: i64) -> View {
    let t = types[v.type_id]; let alias = ALIAS_ELEMENT + (if t.a >= 0 { plain_class(t.a) } else { 0 });
    if v.type_id == TY_EMPTY { return View { const64(0), const64(0), TY_U8, ALIAS_ELEMENT + TY_U8 }; }
    if t.class == C_SLICE { let b = leaf(v, 0); let from = leaf_from(v, 0); note_use(from); let count = leaf(v, 1); narrow(count, 0, MOST_ELEMENTS); return View { b, count, t.a, alias, from, 0, 0, reaches(v) }; }
    if v.kind != V_MEMORY { not_an_array(node, v.type_id); return View { const64(0), const64(0), TY_U8, alias }; }
    if t.class == C_FIXED { return View { address_of(v), const64(t.count), t.a, alias, v.from, beyond(v), X_ITEM, within(v.fixed) }; }
    if t.class == C_LIMITED { return View { add64(v.a, v.offset + 8), load_length(v.a, v.offset, t.fields), t.a, alias, v.from, beyond(v), X_ELEMENT, within(v.fixed) }; }
    if t.class != C_GROW { not_an_array(node, v.type_id); return View { const64(0), const64(0), TY_U8, alias }; }
    if is_packed(v.type_id) { has_packed(); } if packed_here { note_place(v.from); } return View { read(v.a, v.offset, TY_POINTER, start_alias()), load_length(v.a, v.offset + 8, t.fields), t.a, alias, v.from, beyond(v), X_ELEMENT, within(v.fixed) };
}
fn items_of(v: Val) -> i32 { return items(View { 0, 0, types[v.type_id].a, 0, v.from, beyond(v), if types[v.type_id].class == C_FIXED { X_ITEM } else { X_ELEMENT } }); }
// The array gets shorter, or is empty if `all`.
// Lengths that the program has read, to know them again in `a.resize(mark)`.
struct Length { op: i32, place: i32, offset: i64, mark: i32 }
var lengths: Length[>..] = [];
fn note_length(v: Val, len: i32) { if v.from == 0 || dead { return; } let was = barrier; let told = telling; lengths.push(Length { len, v.a, v.offset, fact(X_MARK, 0) }); barrier = was; telling = told; }
// A variable with a place in the frame that has such a length, for as long as
// nothing can write it. `cut`: what already counted on that.
struct Kept { at: i64, length: Length, cut: i32 = 0 }
var kept_lengths: Kept[>..] = [];
fn length_changes(v: Val) {
    if v.kind != V_MEMORY || v.a != frame_op || dead { return; } var i = 0;
    while i < kept_lengths.len { if kept_lengths[i].at == v.offset { if kept_lengths[i].cut > 0 { trace[kept_lengths[i].cut].start = 0; } kept_lengths.swap_remove(i); } else { i++; } }
}
fn cut_to(v: Val, len: i32, given: Val = Val {}) {
    var mark: i32 = 0; { for l in lengths { if l.op == len && l.place == v.a && l.offset == v.offset { mark = l.mark; } } }
    var k = -1; if given.kind == V_MEMORY && given.a == frame_op { for l, i in kept_lengths { if l.at == given.offset && l.length.place == v.a && l.length.offset == v.offset { mark = l.length.mark; k = i; } } }
    cut(v, false); if mark > 0 && !dead { trace[trace_len - 1].start = mark; if k >= 0 { if kept_lengths[k].cut > 0 { kept_lengths.push(Kept { given.offset, kept_lengths[k].length, trace_len - 1 }); } else { kept_lengths[k].cut = trace_len - 1; } } }
}
fn cut(v: Val, all: bool) {
    let t = types[v.type_id]; if v.from == 0 || index_used && starting.len > 0 && is_const(v.a) && const_value(v.a) == globals[starting[starting.len - 1]].address { return; }
    // The places of an array with a limit stay, so that it only matters what they kept.
    if t.class == C_GROW && (t.count >= 0 || types[t.a].owner) { fact(X_CUT, v.from, beyond(v), if all { 1 } else { 0 }, t.a); } else if (t.class == C_LIMITED || t.count < 0) && all && keeps_refs(t.a) { fact(X_CUT, v.from, beyond(v), 2, t.a); }
}
// Elements of different sizes end: a distance to one would lead to the middle of a new one.
fn ends_links(v: Val, node: i64) { if is_packed(v.type_id) && !dead { lock(); asks.push(Asked { -1, types[v.type_id].a, nodes[node].at, nodes[node].line }); unlock(); } }
// A copy of `count` elements, or of one, also has their references.
fn note_copy(to: i32, from: i32, t: i32) { if to != 0 && keeps_refs(t) { fact(X_COPY, to, 0, from, t); } }
fn set_length(v: Val, len: i32) {
    let t = types[v.type_id];
    if t.class == C_LIMITED { store(v.a, v.offset, TY_I64, t.fields, len); } else if t.class == C_GROW { store(v.a, v.offset + 8, TY_I64, t.fields, len); }
}
fn capacity_of(v: Val) -> i32 {
    let t = types[v.type_id]; if t.class == C_LIMITED || t.class == C_FIXED { return const64(t.count); }
    if t.class == C_GROW && t.count != 0 { return if t.count < 0 { load(v.a, v.offset + 16, TY_I64, t.fields) } else { const64(t.count) }; }
    return far(strides_of(t.a), max(types[t.a].size, 1));
}
fn why_full(array: Val) -> i64 {
    let t = types[array.type_id]; if t.class == C_GROW && t.count == 0 { return WHY_ROOM; }
    // `T[u8]` has as many as a number of that type can count.
    return if t.class == C_GROW && (t.count == 255 || t.count == 65535 || t.count == 4294967295) { WHY_STORED } else { WHY_FULL };
}
// An array gets its first `count` elements, or new ones.
fn check_room(place: Val, count: i32, fresh: bool, node: i64) {
    let t = types[place.type_id]; if t.count == 0 || t.class == C_FIXED { return; }
    if fresh && t.count < 0 { set_capacity(place, count); } else { check(lnot(binary(L_LTU, capacity_of(place), count)), line_of(node), why_full(place)); }
}
fn set_capacity(place: Val, count: i32) { store(place.a, place.offset + 16, TY_I64, types[place.type_id].fields, count); }
fn element(w: View, index: i32) -> Val {
    let size = types[w.element].size;
    if is_const(index) && const_value(index) >= 0 && const_value(index) < 0x40000000 { let at = const_value(index) * size; if at >= 0x40000000 { return memory(w.element, add64(w.base, at), 0, w.alias, items(w, at), w.fixed); } return memory(w.element, w.base, at, w.alias, items(w, at), w.fixed); }
    // An index a constant away from another shares its address. That one can be
    // negative, so not without a base that isn't constant.
    let o = ops[index];
    if o.code == L_ADD && !is_const(w.base) && is_const(o.b) && const_value(o.b) > 0 && const_value(o.b) < 65536 {
        let at = const_value(o.b) * size; return memory(w.element, binary(L_ADD, w.base, binary(L_MUL, o.a, const64(size))), at, w.alias, items(w, at), w.fixed);
    }
    return memory(w.element, binary(L_ADD, w.base, binary(L_MUL, index, const64(size))), 0, w.alias, items(w), w.fixed);
}
// Whether a value of the type keeps a distance, which is wrong in another place.
recursive fn has_distance(t: i32) -> bool {
    if t < 0 { return false; } if is_link(t) { return types[t].def < 0; } let c = types[t]; if c.class >= C_FIXED && c.class <= C_LIMITED { return has_distance(c.a); } if !c.links { return false; }
    if c.class == C_STRUCT { for f in c.fields..c.fields + c.field_count { if has_distance(fields[f].type_id) { return true; } } }
    if c.class == C_ENUM { for v in c.fields..c.fields + c.field_count { if has_distance(variants[v].payload) { return true; } } } return false;
}
fn can_move(t: i32, node: i64) { if !dead && has_distance(t) { node_error(node, "what keeps a distance (`&<u32>`) can't be copied to another place"); } }
fn copy_bytes(to: i32, from: i32, size: i32) {
    if is_const(size) && const_value(size) == 0 { return; }
    put_effect(O_COPY, 0, to, from, size); forget_memory();
}
fn bytes_of_count(count: i32, element_type: i32) -> i32 { return binary(L_MUL, count, const64(types[element_type].size)); }

recursive fn convert(given: Val, to: i32, node: i64) -> Val { var r = converted(given, to, node); if linear_used { r.linear = first_of(given).linear; } if index_used { let t = number_type(to); if to >= TY_FIRST { agrees(first_of(given), to, node); } r.index = if t != to { types[to].index } else { 0 }; } return r; }
recursive fn converted(given: Val, wanted: i32, node: i64) -> Val {
    let to = number_type(wanted);
    if dead && given.kind == V_NONE { return Val { kind: V_VALUE, type_id: to, a: const_of(machine(to), 0) }; }
    let v = first_of(given); if (v.kind == V_TYPE || is_code(v)) && to != TY_VOID { node_error(node, if v.kind == V_TYPE { "this is a type, not a value" } else { "a function cannot be used as a value" }); return Val { kind: V_VALUE, type_id: to, a: const_of(machine(to), 0) }; }
    if is_link(to) { return convert(v, reference_to(types[to].a, types[to].optional, types[to].fixed), node); } if v.kind == V_MEMORY && is_link(v.type_id) { return convert(settle(v), to, node); }
    if alike(v.type_id, to) && !v.flex { return typed(settle(v), to); }
    let target = types[to];
    if to == TY_VOID { return Val {}; }
    if target.class == C_REF {
        if v.type_id == TY_NULL { return value_of(to, const64(0)); } if target.optional && !(types[v.type_id].class == C_REF && types[v.type_id].optional) { let r = convert(v, reference_to(target.a, false, target.fixed), node); if r.kind == V_VALUE { there(r.a); } return typed(r, to); }
        if types[v.type_id].class == C_REF && alike(types[v.type_id].a, target.a) { let to_it = leaf(v, 0); if types[v.type_id].optional && !target.optional { not_null(v, to_it, node); } var r = leads(leading(to, reaches(v)), to_it, leaf_from(v, 0)); if v.fixed >= BY_PARAM { r.fixed = v.fixed; } return r; }
        if alike(v.type_id, target.a) && v.kind == V_MEMORY { return to_place(to, v, whence(v)); }
        if types[v.type_id].class == C_REF { let d = deref(v, node); if alike(d.type_id, target.a) { return to_place(to, d, whence(d)); } }
        if alike(v.type_id, target.a) && v.kind == V_SLOTS { if ask_place(v.a) { return value_of(to, const64(0)); } return wrong(node, "a reference to a variable that has no place in memory"); }
        if v.kind == V_VALUE && v.alias > 0 && ops[v.a].code >= O_I32 && ops[v.a].code <= O_F64 { let g = v.alias - 1; if !target.fixed && (globals[g].flags & F_CONST) == 0 { let_lent = true; } place_global(g); let place = memory(globals[g].resolved, const64(globals[g].address), 0, ALIAS_REFERENCE + plain_class(globals[g].resolved), note_global(g, globals[g].resolved), 1); if alike(place.type_id, target.a) { return to_place(to, place, whence(place)); } }
        // A value gets a place for as long as the reference is used.
        if fitness(v, target.a) >= 0 { let place = room_for(target.a); fill(place, v, node, true); return leads(if types[v.type_id].class == C_SLICE && reaches(v) == 1 { deepened(to) } else { to }, address_of(place), whence(place)); }
        mismatch(node, v.type_id, to); return value_of(to, const64(0));
    }
    let d = deref(v, node);
    if alike(d.type_id, to) && !(d.flex && is_plain(to)) { return typed(settle(d), to); }
    if target.class == C_SLICE {
        if d.type_id == TY_EMPTY || is_array(d.type_id) && alike(types[d.type_id].a, target.a) { let w = view_of(d, node); var r = pair(leading(to, w.fixed), w.base, w.len, items(w)); if w.fixed >= BY_PARAM { r.fixed = w.fixed; } return r; }
    }
    if is_plain(d.type_id) && is_plain(to) && d.type_id < TY_NULL && to < TY_NULL && (d.type_id == TY_BOOL) == (to == TY_BOOL) {
        if is_float(d.type_id) && !is_float(to) { mismatch(node, d.type_id, to); }
        else if d.flex && is_integer(d.type_id) && is_integer(to) && !adapts(d, to) { mismatch(node, d.type_id, to); }
        else if (!d.flex || d.type_id == TY_U64) && !goes_into(d.type_id, to) && !(is_float(to) && is_integer(d.type_id)) { mismatch(node, d.type_id, to); }
        return value_of(to, convert_number(leaf(d, 0), d.type_id, to));
    }
    if target.flat && is_variant_of(d.type_id, to) { return value_of(to, const32(types[d.type_id].count - 1)); }
    if is_array(to) && !target.flat || is_variant_of(d.type_id, to) { let place = room_for(to); fill(place, d, node, true); return place; }
    mismatch(node, v.type_id, to); return Val { kind: V_VALUE, type_id: to, a: const_of(machine(to), 0) };
}

// Whether the first type is one variant of the second, with its fields.
fn is_variant_of(v: i32, t: i32) -> bool { return types[t].class == C_ENUM && types[v].class == C_STRUCT && types[v].count > 0 && types[v].def == types[t].def && types[v].arguments == types[t].arguments; }
// What a type holds when nothing is said: zero, or what its fields say.
// A reference that is never null needs a value.
recursive fn has_default(t: i32) -> bool {
    let y = types[t]; if y.index > 0 { return false; } if y.class == C_REF { return y.optional; } if y.class == C_FIXED { return y.count == 0 || has_default(y.a); }
    if y.class == C_ENUM && y.field_count > 0 { let p = variants[y.fields].payload; return p < 0 || has_default(p); }
    if y.class == C_STRUCT { for f in y.fields..y.fields + y.field_count { if fields[f].init < 0 && !has_default(fields[f].type_id) { return false; } } } return true;
}
fn needs_default(t: i32, node: i64) { if types[t].index > 0 { node_error(node, "an index has no default: its array can be empty"); } if !types[t].plain_default && types[t].class != C_REF && types[t].class != C_STRUCT && types[t].class != C_ENUM && types[t].class != C_FIXED { return; } if !has_default(t) { node_error(node, "a reference that can't be null has no default"); } }
recursive fn fill_default(place: Val, node: i64) {
    let t = types[place.type_id]; needs_default(place.type_id, node);
    if place.kind != V_MEMORY || t.class == C_GROW { if t.class == C_GROW { set_length(place, const64(0)); } return; }
    // The arrays of a struct know where their memory is, which has to stay.
    let apart = !t.plain_default || t.owner && !(filling && depth == 0 && is_const(place.a));
    if t.class == C_STRUCT && apart {
        clear_all(place);
        for f in t.fields..t.fields + t.field_count {
            let to = field_of(place, f);
            if fields[f].init >= 0 { let at = enter_type(place.type_id); construct(to, fields[f].init, true); leave_type(at); } else { fill_default(to, node); }
        }
        return;
    }
    if t.class == C_ENUM && apart {
        start_variant(place, t.fields); let p = variants[t.fields].payload; if p >= 0 { fill_default(inside(place, p), node); } return;
    }
    if t.class == C_FIXED && !types[t.a].plain_default && !types[t.a].owner && t.count > 8 { fill_with(view_of(place, node), const64(0), const64(t.count), Val {}, node, true); return; }
    if t.class == C_FIXED && (!types[t.a].plain_default || types[t.a].owner) { for i in 0..t.count { fill_default(item_of(place, i), node); } return; }
    if t.flat && leaf_count(place.type_id) <= 4 { for i in 0..leaf_count(place.type_id) { let l = leaves[t.leaves + i]; store(place.a, place.offset + l.offset, l.type_id, leaf_alias(place, i), zero_of(l.type_id)); } return; }
    if t.size == 0 || filling && depth == 0 && is_const(place.a) { return; }
    put_effect(O_FILL, 0, address_of(place), const32(0), const64(t.size)); forget_memory();
}
fn zero_of(t: i32) -> i32 { let k = machine(t); return if k == W32 || k == W64 { const_of(k, 0) } else { pure(if k == WF32 { O_F32 } else { O_F64 }, k) }; }
// The leaves of one field after another, in `work` until all are made.
fn push_leaves(v: Val) { for i in 0..leaf_count(v.type_id) { let l = leaf(v, i); work.push(l); let from = leaf_from(v, i); work.push(from); } }
fn take_leaves(from: i64) -> i64 { let at = parts.len; var i = from; while i < work.len { parts.push(Part { work[i], work[i + 1] }); i += 2; } work.resize(from); return at; }
recursive fn default_value(t: i32, node: i64) -> Val {
    needs_default(t, node);
    if !types[t].flat { let place = room_for(t); fill_default(place, node); return place; }
    if types[t].class != C_STRUCT || types[t].plain_default {
        let at = parts.len; for i in 0..leaf_count(t) { parts.push(Part { zero_of(leaf_type(t, i)) }); }
        return if leaf_count(t) == 1 && types[t].class != C_STRUCT { value_of(t, parts[at].op) } else { Val { kind: V_LEAVES, type_id: t, a: at as i32 } };
    }
    let from = work.len;
    for f in types[t].fields..types[t].fields + types[t].field_count {
        let ft = fields[f].type_id; let at = enter_type(t); let v = if fields[f].init >= 0 { convert(expr(fields[f].init, ft), ft, fields[f].init) } else { default_value(ft, node) }; leave_type(at);
        push_leaves(v);
    }
    let at = take_leaves(from); return Val { kind: V_LEAVES, type_id: t, a: at as i32 };
}
// The names that the text of a type's declaration can use.
struct Entered { mark: i64, here: i32, frame: i32 }
// Text from elsewhere, such as a default: it sees no names of this function,
// but has a frame like one, so that it can have blocks.
fn enter_text(space: i32) -> Entered {
    let was = Entered { mark: vars.len, here: here, frame: frame }; frames.push(Frame { f: 0, space: space, here: here, parent: max(frame, 0), expanded: true, out: -1, defers: defers.len, vars: vars.len, tokens: tokens.len });
    if frames.len > 1000 { error_at(sources[0].start, "a default needs itself"); stop_here(); } here = space; frame = (frames.len - 1) as i32; return was;
}
fn enter_type(t: i32) -> Entered {
    let g = types[t].def; let was = enter_text(globals[g].space);
    if types[t].arguments >= 0 { var p = globals[g].generics; var i = 1; while p >= 0 { declare_var(nodes[p].name, Val { kind: V_TYPE, type_id: type_lists[types[t].arguments + i] }, false); p = nodes[p].next; i++; } }
    return was;
}
fn written_type(g: i64) -> i32 { let was = enter_text(globals[g].space); let t = type_of(globals[g].type_node); leave_type(was); return t; }
fn leave_type(was: Entered) { leave_scope(was.mark); frames.pop(); here = was.here; frame = was.frame; }
fn note_local(t: i32, stays: i32, offset: i64) -> i32 { let id = fact(X_LOCAL, stays, 0, last_local, t, offset); if stays == 0 && id > 0 { last_local = id; } return id; }
// A new place in memory, with its growable arrays empty.
// Records that `self` or a call has made and that have no name yet: what leads
// into one of them leads into the copy when it gets its place.
struct Unnamed { offset: i64, size: i64 }
var unnamed: Unnamed[>..] = [];
fn note_unnamed(v: Val) { if v.kind == V_MEMORY && v.a == frame_op && has_links(v.type_id) { named(v); unnamed.push(Unnamed { v.offset, types[v.type_id].size }); } }
fn named(v: Val) { var i = 0; while i < unnamed.len { if v.a == frame_op && unnamed[i].offset < v.offset + types[v.type_id].size && v.offset < unnamed[i].offset + unnamed[i].size { unnamed.swap_remove(i); } else { i++; } } }
// Arrays and structs with distances that are being copied: what leads into one
// leads into the copy. `whole`: all of a local variable, or of a place without a
// name. `room`: of an array with a limit, all of it. `deep`: a struct with arrays
// of its own, or one of these. `strict`: nothing else can be led to. `source`, `at`
// and `bytes`: what it covers.
struct Region { from: i32, size: i32, to: i32, whole: bool, room: i32 = -1, deep: bool = false, strict: bool = false, source: i32 = -1, at: i64 = 0, bytes: i64 = 0 }
var regions: Region[>..] = [];
// Whether all of a local variable is copied, or of a place without a name.
fn is_whole(v: Val) -> bool { return v.kind == V_MEMORY && v.a == frame_op && v.from > 0 && !dead && trace[v.from].kind == X_LOCAL && trace[v.from].c == types[v.type_id].base && beyond(v) == 0; }
fn is_unnamed(v: Val) -> bool { for u in unnamed { if u.offset < v.offset + types[v.type_id].size && v.offset < u.offset + u.size { return true; } } return false; }
fn is_deep() -> bool { return regions.len > 0 && regions[regions.len - 1].deep; }
// An array of a struct that is copied: what is copied after it can lead into it.
fn cover_array(to: i32, from: i32, size: i32) { if is_deep() { let of = regions[regions.len - 1]; regions.push(Region { from: from, size: size, to: to, whole: of.whole, deep: true, strict: of.strict }); } }
fn cover(place: Val, v: Val) {
    if v.kind != V_MEMORY || !has_links(v.type_id) || !has_distance(v.type_id) { return; } let whole = is_whole(v); if whole && (trace[v.from].a & 2) == 0 && !is_unnamed(v) { return; }
    for r in regions { if r.source == v.a && v.offset >= r.at && v.offset < r.at + r.bytes { return; } }
    let size = types[v.type_id].size; let deep = types[v.type_id].owner; regions.push(Region { from: address_of(v), size: const64(size), to: address_of(place), whole: whole, deep: deep, strict: deep && whole, source: v.a, at: v.offset, bytes: size });
    if whole && place.a == frame_op && !is_unnamed(place) { unnamed.push(Unnamed { place.offset, size }); }
}
fn copy_items(to: View, from: View, place: Val, v: Val, node: i64) {
    let deep = is_deep(); let strict = deep && regions[regions.len - 1].strict; let whole = is_whole(v) || deep && regions[regions.len - 1].whole; let held = regions.len;
    let limited = types[v.type_id].class == C_LIMITED || types[v.type_id].class == C_GROW && types[v.type_id].count < 0;
    regions.push(Region { from.base, bytes_of_count(from.len, from.element), to.base, whole, if limited { bytes_of_count(capacity_of(v), from.element) } else { -1 }, deep, strict });
    if is_const(from.len) && const_value(from.len) <= 4 { for i in 0..const_value(from.len) { fill(element(to, const64(i)), element(from, const64(i)), node, true); } } else { fill_each(to, from, node); } regions.resize(if deep { held + 1 } else { held });
}
recursive fn fill_each(to: View, from: View, node: i64) {
    let i = new_slot(TY_I64); set_slot(i, const64(0)); let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop();
    let at = get_slot(i); jump_if(out, binary(L_LTS, at, from.len), false); let held = regions.len; fill(element(to, at), element(from, at), node, true); regions.resize(held); set_slot(i, add64(at, 1)); close_loop(again); close_label(out);
}
fn write_moved(place: Val, v: Val, given: i32, node: i64) {
    if types[v.type_id].def >= 0 { write_link(place, given, node, leads_to(v)); return; } var target = given; var moved: i32 = if v.a == frame_op { 2 } else { 3 }; var good = unary(L_EQZ, given); var strict = false;
    for r in regions { let inside = binary(L_SUB, given, r.from); if r.room >= 0 { check(lnot(binary(I_AND, binary(L_LTU, inside, r.room), lnot(binary(L_LTU, inside, r.size)))), line_of(node), WHY_FAR); } let within = binary(L_LTU, inside, r.size); target = choose(within, binary(L_ADD, r.to, inside), target); if r.whole { moved = 1; } if r.strict { strict = true; } good = binary(I_OR, good, within); }
    if strict && packing.kind != V_NONE { good = binary(I_OR, good, binary(L_LTU, binary(L_SUB, given, view_of(packing, node).base), binary(L_ADD, far(strides_of(types[packing.type_id].a), 1), far(1, 1)))); }
    if strict { check(good, line_of(node), WHY_FAR); }
    write_link(place, target, node, leads_to(v), moved);
}
fn room_for(t: i32) -> Val {
    var place = memory(t, if filling { const64(new_static(P_ROOM, 0, types[t].size)) } else { frame_op }, if filling { 0 } else { frame_room(types[t].size) }, ALIAS_ELEMENT + plain_class(t));
    place.from = note_local(t, if filling || types[t].size == 0 { 1 } else { 0 }, place.offset);
    if unnamed.len > 0 { named(place); } if types[t].owner { open_arrays(place); } return place;
}
// The number of the variant that an enum holds.
fn tag_of(v: Val) -> i32 { return if types[v.type_id].flat { leaf(v, 0) } else { load(v.a, v.offset, tag_type(v.type_id), ALIAS_ELEMENT + TY_U8) }; }
// The bytes between the fields, before these are made. A variant has its number in front of them.
fn clear_all(place: Val) {
    let t = types[place.type_id]; if !t.padded || t.owner || t.size == 0 { return; } var at = 0; if t.count > 0 { at = if count_nodes(globals[t.def].first) > 256 { 2 } else { 1 }; }
    put_effect(O_FILL, 0, add64(place.a, place.offset + at), const32(0), const64(t.size - at)); forget_memory();
}
// A variant that is shorter than others is followed by zeros, so that the same value is the same bytes.
fn start_variant(place: Val, v: i64) {
    let t = types[place.type_id]; let one = variants[v]; set_tag(place, const32(one.tag)); if t.owner { return; }
    var at = if one.payload < 0 { types[tag_type(place.type_id)].size } else { types[one.payload].size }; if t.size - at > 64 { put_effect(O_FILL, 0, add64(place.a, place.offset + at), const32(0), const64(t.size - at)); forget_memory(); return; }
    while at < t.size { let left = t.size - at; let w = if left >= 8 { TY_U64 } else if left >= 4 { TY_U32 } else if left >= 2 { TY_U16 } else { TY_U8 }; store(place.a, place.offset + at, w, ALIAS_ELEMENT + TY_U8, if w == TY_U64 { const64(0) } else { const32(0) }); at += types[w].size; }
}
fn set_tag(place: Val, tag: i32) { store(place.a, place.offset, tag_type(place.type_id), ALIAS_ELEMENT + TY_U8, tag); }
// Several branches can fill the same place of the program's start.
fn held_start(place: Val, element: i32) -> i32 {
    if filling && is_const(place.a) && in_image(const_value(place.a) + place.offset) { let held = image_read(image_at(const_value(place.a) + place.offset)); if is_place(held) { return const64(held); } }
    return new_stack(element);
}
// Gives the arrays inside a new place their memory, empty.
recursive fn open_arrays(place: Val) {
    let t = types[place.type_id];
    if t.class == C_GROW {
        let base = held_start(place, t.a); if is_packed(place.type_id) { has_packed(); } store(place.a, place.offset, TY_POINTER, start_alias(), base); if is_packed(place.type_id) { unpack(place); } set_length(place, const64(0)); if t.count < 0 { set_capacity(place, const64(0)); }
    } else if t.class == C_STRUCT {
        if t.owner { for i in t.fields..t.fields + t.field_count { if types[fields[i].type_id].owner { open_arrays(field_of(place, i)); } } }
    } else if t.class == C_ENUM && t.owner {
        for i in t.fields..t.fields + t.field_count { if variants[i].payload >= 0 && types[variants[i].payload].owner { open_arrays(inside(place, variants[i].payload)); } }
    } else if t.class == C_FIXED && t.owner {
        for i in 0..t.count { open_arrays(item_of(place, i)); }
    }
}
// Growable arrays outside of all functions have their place before any runs.
fn open_static(place: Val, side: bool) {
    let was = in_start; let now = filling; let deep = depth; in_start = true; filling = true; detached = true; depth = 0;
    open_arrays(place);
    // What is free in a pool comes right after its elements.
    if side { statics[last_static].key += strides_of(TY_I64); } in_start = was; filling = now; depth = deep; detached = false;
}
// The start of an array stays the same, except for one in an element of another
// array. Functions that have such arrays read it again.
var packed_here: bool = false;
fn has_packed() { if !packed_here { packed_here = true; forget_memory(); } }
fn start_alias() -> i32 { return if packed_here { ALIAS_ELEMENT + TY_POINTER } else { ALIAS_FIXED }; }
fn unpack(rows: Val) { store(rows.a, rows.offset + PACKED_END, TY_I64, types[rows.type_id].fields, const64(0)); }
// Writes a value to a new element of `rows`, its arrays to where that has room.
var packing: Val = Val {};         // the array that gets an element, which can lead to others there
recursive fn pack(rows: Val, place: Val, start: Val, node: i64) { let outer = packing; packing = rows; pack_it(rows, place, start, node); packing = outer; }
recursive fn pack_it(rows: Val, place: Val, start: Val, node: i64) {
    if !types[place.type_id].owner || dead { fill(place, start, node, true); return; }
    let held = regions.len; let v = deref(start, node); cover(if is_variant_of(v.type_id, place.type_id) { inside(place, v.type_id) } else { place }, v); pack_parts(rows, place, v, node); if held == 0 || !regions[held - 1].deep { regions.resize(held); }
}
recursive fn pack_fields(rows: Val, place: Val, v: Val, t: Type, node: i64) {
    let deep = is_deep();
    if deep { for f in t.fields..t.fields + t.field_count { if types[fields[f].type_id].owner { pack(rows, part(place, f, node), part(v, f, node), node); } } }
    for f in t.fields..t.fields + t.field_count { if !deep || !types[fields[f].type_id].owner { pack(rows, part(place, f, node), part(v, f, node), node); } }
}
// Where the `len` elements of an array in an element of `rows` go.
fn packed_room(rows: Val, place: Val, len: i32, size: i32, node: i64) -> i32 {
    let ends = types[rows.type_id].fields; let from = load(rows.a, rows.offset + PACKED_END, TY_I64, ends); let at = binary(L_ADD, binary(L_ADD, view_of(rows, node).base, far(strides_of(types[rows.type_id].a), 1)), from);
    let end = binary(L_ADD, from, binary(L_ADD + 7, add64(size, 7), const64(-8))); check(lnot(binary(L_LTU, far(1, 1), end)), line_of(node), WHY_ROOM);
    store(rows.a, rows.offset + PACKED_END, TY_I64, ends, end); store(place.a, place.offset, TY_POINTER, ALIAS_ELEMENT + TY_POINTER, at); if types[place.type_id].count < 0 { set_capacity(place, len); } return at;
}
recursive fn pack_parts(rows: Val, place: Val, v: Val, node: i64) {
    let t = types[place.type_id];
    if t.class == C_GROW {
        let w = view_of(v, node); if v.type_id != TY_EMPTY && !alike(w.element, t.a) { mismatch(node, v.type_id, place.type_id); return; }
        let size = if v.type_id == TY_EMPTY { const64(0) } else { bytes_of_count(w.len, t.a) }; let more = t.count < 0 && alike(v.type_id, place.type_id); let at = packed_room(rows, place, if more { capacity_of(v) } else { w.len }, if more { bytes_of_count(capacity_of(v), t.a) } else { size }, node);
        if v.type_id != TY_EMPTY { if types[t.a].owner { pack_all(rows, const64(0), w, node, place); } else if has_distance(t.a) { copy_items(View { at, w.len, t.a, ALIAS_ELEMENT + plain_class(t.a), place.from, beyond(place), X_ELEMENT }, w, place, v, node); } else { copy_bytes(at, w.base, size); cover_array(at, w.base, size); if keeps_refs(t.a) { note_copy(items_of(place), items(w), t.a); } } } set_length(place, w.len); return;
    }
    if is_variant_of(v.type_id, place.type_id) { start_variant(place, t.fields + types[v.type_id].count - 1); for f in types[v.type_id].fields..types[v.type_id].fields + types[v.type_id].field_count { pack(rows, field_of(place, f), part(v, f, node), node); } return; }
    if !alike(v.type_id, place.type_id) || v.kind != V_MEMORY { mismatch(node, v.type_id, place.type_id); return; }
    if t.class == C_STRUCT { pack_fields(rows, place, v, t, node); return; }
    if t.class == C_FIXED { for i in 0..t.count { pack(rows, item_of(place, i), item_of(v, i), node); } return; }
    let tag = tag_of(v); set_tag(place, tag);
    for i in t.fields..t.fields + t.field_count {
        let p = variants[i].payload; if p < 0 || types[p].field_count == 0 { continue; }
        let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false); let inner = regions.len; pack(rows, inside(place, p), inside(v, p), node); regions.resize(inner); close_label(next);
    }
}
// Packs all of `w`, as the elements from `first` on of `rows`, or of an array in one.
recursive fn pack_all(rows: Val, first: i32, w: View, node: i64, part_of: Val = Val {}) {
    let to = view_of(if part_of.kind == V_NONE { rows } else { part_of }, node); let i = new_slot(TY_I64); set_slot(i, const64(0)); let out = open_label(O_BLOCK); forget_slot(i); let again = open_loop();
    let at = get_slot(i); jump_if(out, binary(L_LTS, at, w.len), false);
    let held = regions.len; pack(rows, element(to, binary(L_ADD, first, at)), element(w, at), node); regions.resize(held); set_slot(i, add64(at, 1)); close_loop(again); close_label(out);
}
// Writes a value to a place. `fresh`: nothing was there before.
recursive fn fill(place: Val, start: Val, node: i64, fresh: bool) {
    if dead && start.kind == V_NONE { return; } if index_used && place.index > 0 { agrees(start, index_with(place.type_id, place.index), node); }
    if kept_lengths.len > 0 { length_changes(place); }
    let to = place.type_id; let t = types[to]; note_place(place.from);
    if t.flat {
        let v = convert(start, to, node);
        if place.kind == V_SLOTS { for i in 0..leaf_count(to) { set_slot(place.a + i, leaf(v, i)); if leaves[t.leaves + i].to >= 0 { fact(X_SET, place.a + i as i32, 0, leaf_from(v, i)); } } return; }
        if place.kind != V_MEMORY { node_error(node, "only a variable, a field or an element can be assigned"); return; }
        for i in 0..leaf_count(to) {
            let l = leaves[t.leaves + i]; store(place.a, place.offset + l.offset, l.type_id, leaf_alias(place, i), leaf(v, i));
            if l.to >= 0 && place.from != 0 { fact(X_STORE, place.from, beyond(place) + l.offset, leaf_from(v, i), l.to); }
        }
        return;
    }
    if t.class == C_REF { let v = convert(start, to, node); if start.kind == V_MEMORY && is_link(start.type_id) { write_moved(place, start, leaf(v, 0), node); } else { write_link(place, leaf(v, 0), node, leaf_from(v, 0)); } return; }
    let v = deref(start, node); note_place(v.from);
    if is_variant_of(v.type_id, to) {
        start_variant(place, t.fields + types[v.type_id].count - 1); if types[v.type_id].field_count == 0 { return; } let held = regions.len; cover(inside(place, v.type_id), v);
        for f in types[v.type_id].fields..types[v.type_id].fields + types[v.type_id].field_count { fill(field_of(place, f), part(v, f, node), node, fresh); } regions.resize(held); return;
    }
    if t.class == C_STRUCT && (t.links || t.owner) && alike(v.type_id, to) && v.kind == V_MEMORY {
        // Distances are different at the new place, and arrays have their own memory.
        let held = regions.len; cover(place, v); let deep = is_deep();
        if deep { for f in t.fields..t.fields + t.field_count { if types[fields[f].type_id].owner { fill(part(place, f, node), part(v, f, node), node, fresh); } } }
        for f in t.fields..t.fields + t.field_count { if !deep || !types[fields[f].type_id].owner { fill(part(place, f, node), part(v, f, node), node, fresh); } } if held == 0 || !regions[held - 1].deep { regions.resize(held); } if t.coro >= 0 { copy_hidden(place, v); } return;
    }
    if t.class == C_ENUM && (t.links || t.owner) && alike(v.type_id, to) && v.kind == V_MEMORY {
        let tag = tag_of(v); set_tag(place, tag); let held = regions.len; cover(place, v);
        for i in t.fields..t.fields + t.field_count {
            let p = variants[i].payload; if p < 0 || types[p].field_count == 0 { continue; }
            let next = open_label(O_BLOCK); jump_if(next, binary(I_EQ, tag, const32(variants[i].tag)), false); let inner = regions.len; fill(inside(place, p), inside(v, p), node, fresh); regions.resize(inner); close_label(next);
        }
        regions.resize(held); return;
    }
    if t.class == C_GROW || t.class == C_LIMITED {
        if is_packed(to) { has_packed(); } let w = view_of(v, node); let kept = if keeps_refs(t.a) && v.type_id != TY_EMPTY { items(w) } else { 0 }; if !fresh { cut(place, true); ends_links(place, node); }
        if v.type_id != TY_EMPTY {
            if !alike(w.element, t.a) { mismatch(node, v.type_id, to); return; }
            if t.class == C_LIMITED && is_const(w.len) && const_value(w.len) > t.count && is_const(w.base) && is_place(const_value(w.base)) && statics[place_number(const_value(w.base))].kind == P_TEXT { node_error(node, str("this has ", const_value(w.len), " bytes and the array room for ", t.count)); return; }
            check_room(place, if t.count < 0 && fresh && alike(v.type_id, to) { capacity_of(v) } else { w.len }, fresh, node);
            let mine = if t.class == C_LIMITED { add64(place.a, place.offset + 8) } else { read(place.a, place.offset, TY_POINTER, start_alias()) };
            if is_packed(to) { unpack(place); pack_all(place, const64(0), w, node); set_length(place, w.len); return; }
            if has_distance(t.a) { let all = t.class == C_GROW && t.count < 0 && fresh && alike(v.type_id, to); let n = if all { capacity_of(v) } else { w.len }; var from = w; from.len = n; copy_items(View { mine, n, t.a, ALIAS_ELEMENT + plain_class(t.a), place.from, beyond(place), X_ELEMENT }, from, place, v, node); set_length(place, w.len); return; }
            copy_bytes(mine, w.base, bytes_of_count(w.len, t.a)); cover_array(mine, w.base, bytes_of_count(w.len, t.a)); if kept != 0 { note_copy(items_of(place), kept, t.a); }
        }
        set_length(place, w.len); return;
    }
    if t.class == C_FIXED && !alike(v.type_id, to) && is_array(v.type_id) && alike(types[v.type_id].a, t.a) {
        let w = view_of(v, node); check(binary(L_EQ, w.len, const64(t.count)), line_of(node), WHY_SLICE); can_move(t.a, node); copy_bytes(address_of(place), w.base, const64(t.size)); if keeps_refs(t.a) { note_copy(items_of(place), items(w), t.a); } return;
    }
    if t.class == C_FIXED && t.owner && alike(v.type_id, to) && v.kind == V_MEMORY { for i in 0..t.count { fill(item_of(place, i), item_of(v, i), node, fresh); } return; }
    if t.class == C_FIXED && alike(v.type_id, to) && v.kind == V_MEMORY && has_distance(t.a) { copy_items(view_of(place, node), view_of(v, node), place, v, node); return; }
    if v.kind == V_LEAVES || v.kind == V_VALUE || !alike(v.type_id, to) || t.owner { mismatch(node, v.type_id, to); return; }
    copy_bytes(address_of(place), address_of(v), const64(t.size)); if keeps_refs(to) { note_copy(whence(place), whence(v), to); }
}

// ---- names of a function ----------------------------------------------------------------

let S_ASSIGNED: u8 = 0; let S_MEMORY: u8 = 1; let S_PART: u8 = 2; let S_CHANGED: u8 = 3;     // changed: only where there are `checkfree` functions
struct StampChange { kind: u8, name: i32, before: i32 }
var stamp_log: StampChange[>..] = [];
fn stamps(kind: u8) -> i32[>..]& { return if kind == S_ASSIGNED { &assigned } else if kind == S_MEMORY { &in_memory } else if kind == S_PART { &parts_in_memory } else { &changed_names }; }
fn stamp_name(kind: u8, name: i32) {
    let list = stamps(kind); if list.len < names.len { list.resize(names.len + 256, 0); }
    let before = list[name];
    if before == stamp { return; }
    stamp_log.push(StampChange { kind, name, before }); list[name] = stamp;
}
// Back to the names of the function around.
fn forget_names(mark: i64) { while stamp_log.len > mark { let c = stamp_log.pop(); stamps(c.kind)[c.name] = c.before; } }
// Whether the frame with this stamp has the name in the list. A function that is
// open inside of it can have put its own stamp on the name.
fn has_stamp(memory: bool, name: i32, mark: i32) -> bool { return if memory { is_stamped(S_MEMORY, name, mark) || is_stamped(S_PART, name, mark) } else { is_stamped(S_ASSIGNED, name, mark) }; }
fn is_stamped(kind: u8, name: i32, mark: i32) -> bool {
    let list = stamps(kind); var now: i32 = if name < list.len { list[name] } else { 0 };
    var i = stamp_log.len - 1; while now > mark && i >= 0 { let c .= stamp_log[i]; if c.name == name && c.kind == kind { now = c.before; } i--; }
    return now == mark;
}
// Whether calls of the function become a copy of its body.
fn expands(f: i64) -> bool {
    let g: const Fn& = fns[f]; if with_stops && (g.flags & (FN_VALUE | FN_LEAVES)) == 0 && !is_open(g.params) && !sources[source_of(g.body_at)].library { return false; }
    return (g.flags & FN_EXTERN) == 0 && (g.flags & FN_RECURSIVE) == 0 && !(g.results >= 0 && nodes[g.results].next >= 0 && names_pool(g.results, 0)) && ((g.flags & (FN_INLINE | FN_VALUE | FN_LEAVES)) != 0 || g.body_len < EXPAND_BELOW || block_param_of(f) >= 0 && g.body_len < COPY_BELOW || is_open(g.params));
}
// Whether one of several results has distances in a pool. The function then makes it at its place.
recursive fn names_pool(first: i64, depth: i64) -> bool {
    var r = first; while r >= 0 {
        let t = if depth > 0 { nodes[r].b } else { r }; if t >= 0 && nodes[t].kind == N_TREF && nodes[t].c > 0 { return true; }
        if t >= 0 && depth < 4 && nodes[t].kind == N_TNAME { let g = find_global(nodes[t].name); if g >= 0 && globals[g].kind == G_STRUCT && names_pool(globals[g].first, depth + 1) { return true; } } r = nodes[r].next;
    }
    return false;
}
// Parameters without a type can be blocks and functions.
fn is_open(first: i64) -> bool { var p = first; while p >= 0 { if nodes[p].a < 0 || nodes[nodes[p].a].kind == N_TFN { return true; } p = nodes[p].next; } return false; }
// A name that is not declared anywhere, in the type of a parameter, is one more
// type parameter.
fn declared_in(space: const u8[:], name: const u8[:]) -> bool { return name.len > space.len && name[space.len] == ':' && same(name[0..space.len], space); }
fn undeclared_types() {
    for a in space_aliases {
        var any = false; for g in globals { if declared_in(name_text(a.target), name_text(g.name)) { any = true; } } for f in fns { if declared_in(name_text(a.target), name_text(f.name)) { any = true; } }
        for s in said_spaces { if s == a.target { any = true; } }
        if !any { error_at(sources[a.source].start, str("unknown namespace ", name_text(a.target), " in namespace alias ", name_text(a.name))); }
    }
    for f in fns.len { here = fns[f].space; var p: i64 = fns[f].params; while p >= 0 { if nodes[p].a >= 0 { undeclared_in(f, nodes[p].a); } p = nodes[p].next; } } here = -1;
}
recursive fn undeclared_in(f: i64, t: i64) {
    let n = nodes[t]; if n.kind == N_TPRIM || n.kind == N_TFN { return; } if n.kind != N_TNAME { undeclared_in(f, n.a); return; }
    var b: i64 = n.b; while b >= 0 { undeclared_in(f, b); b = nodes[b].next; } if n.a >= 0 || n.b >= 0 || find_global(n.name) >= 0 { return; }
    for c in name_text(n.name) { if c == ':' { unknown_type(t, n.name); return; } }
    var g: i64 = fns[f].generics; var last: i64 = -1; while g >= 0 { if nodes[g].name == n.name { return; } last = g; g = nodes[g].next; }
    let made = nodes.len as i32; nodes.push(Node { kind: N_PARAM, line: n.line, name: n.name }); if last >= 0 { nodes[last].next = made; } else { fns[f].generics = made; }
}
// Which parameters need their argument in memory, one bit each.
recursive fn memory_params(f: i64) -> i32 {
    if fns[f].memory_params >= 0 { return fns[f].memory_params; }
    fns[f].memory_params = 0; let one: i32 = 1; var bits: i32 = 0; var p = fns[f].params; var i: i32 = 0;
    let copied = expands(f);
    while p >= 0 {
        if nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TREF {
            var needs = !copied || (nodes[nodes[p].a].flags & F_OPTIONAL) != 0 || (nodes[p].flags & F_VAR) != 0;
            var e: i64 = bodies[f].first_event;
            while !needs && e < bodies[f].last_event { let v = events[e]; if v.name == nodes[p].name && needs_memory(v) { needs = true; } e++; }
            if needs { bits |= one << i; }
        }
        i++; p = nodes[p].next;
    }
    fns[f].memory_params = bits; return bits;
}
// Which parameters the function may change, one bit each: what is given by
// value then has to be a copy.
fn changed_params(f: i64) -> i32 {
    if fns[f].changed_params >= 0 { return fns[f].changed_params; } let one: i32 = 1; var bits: i32 = 0; var p = fns[f].params; var i: i32 = 0;
    // A function that isn't compiled yet is read for this alone.
    let first_node = nodes.len; let first_events = events.len; let own = bodies[f].node < 0; if own { parse_body(f); }
    while p >= 0 && i < 31 {
        var changed = (nodes[p].flags & F_VAR) != 0; for e in bodies[f].first_event..bodies[f].last_event { if !changed && events[e].name == nodes[p].name && may_change(events[e]) { changed = true; } }
        if changed { bits |= one << i; } i++; p = nodes[p].next;
    }
    if own { nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; }
    fns[f].changed_params = bits; return bits;
}
fn may_change(e: Event) -> bool {
    if e.callee == E_CALL { return false; } if e.callee < 0 || needs_memory(e) { return true; } if e.position >= FIELD_AT { return false; }
    var f = find_functions(e.callee); if f < 0 { return e.position == 0 && e.callee >= W_PUSH && e.callee <= W_LAST_BUILTIN; }
    while f >= 0 { var p = fns[f].params; for i in 0..e.position { if p >= 0 { p = nodes[p].next; } } if p >= 0 && nodes[p].a >= 0 && nodes[nodes[p].a].kind == N_TREF { return true; } f = fns[f].next; }
    return false;
}
// Whether the function that gets the name as an argument may get a reference to it.
fn by_reference(e: Event) -> bool {
    for l in inner_functions { if l.name == e.callee { return true; } }
    var f = find_functions(e.callee); if f < 0 { return true; }
    while f >= 0 { var p = fns[f].params; for i in 0..e.position { if p >= 0 { p = nodes[p].next; } } if p < 0 || nodes[p].a < 0 || nodes[nodes[p].a].kind == N_TREF { return true; } f = fns[f].next; }
    return false;
}
// Whether a value was made since `room` was the top of the frame, so that
// nothing else has it.
fn is_new(v: Val, room: i64) -> bool { return v.kind != V_MEMORY || filling || v.a == frame_op && v.offset >= room; }
// Whether a place belongs to a variable that nothing else changes.
fn is_steady(v: Val) -> bool {
    if v.a != frame_op { return false; }
    for i in 0..vars.len {
        let o = vars[i].val; if o.kind != V_MEMORY || o.a != frame_op || o.offset > v.offset || o.offset + types[o.type_id].size <= v.offset { continue; }
        let mark = frames[max(vars[i].frame, 0)].names; return !vars[i].mutable && !has_stamp(true, vars[i].name, mark) && !has_stamp(false, vars[i].name, mark);
    }
    return false;
}
// What a `checkfree` function knows of the lengths of its own arrays that nothing in its text
// changes or gets a reference to also holds after a call.
var steady_lengths: FreeLength[>..] = [];
fn hold_lengths() {
    for l in free_lengths {
        var at = l.address; var offset = l.offset; split_address(at, offset); if at != frame_op || held_value(at, offset, memory_time(l.alias, TY_I64), 0x29) != l.id { continue; }
        for v in vars { let o = v.val; if o.kind != V_MEMORY || o.a != frame_op || o.offset > offset || o.offset + types[o.type_id].size <= offset { continue; } let mark = frames[max(v.frame, 0)].names; if !is_stamped(S_CHANGED, v.name, mark) { steady_lengths.push(FreeLength { l.id, at, offset, l.alias }); } break; }
    }
}
fn give_lengths(from: i64) { while steady_lengths.len > from { let l = steady_lengths.pop(); remember(l.address, l.offset, memory_time(l.alias, TY_I64), 0x29, l.id); } }
fn copy_of(v: Val, node: i64) -> Val { let place = room_for(v.type_id); fill(place, v, node, true); return place; }
var looking = 0;
recursive fn needs_memory(e: Event) -> bool {
    if e.callee == E_ADDRESS || hook_writes && e.callee >= W_PRINT && e.callee <= W_FORMAT { return true; }
    if e.callee < 0 || e.position > 30 && e.position < FIELD_AT { return false; }
    if e.position >= FIELD_AT {
        let g = find_global(e.callee); if g < 0 || globals[g].kind != G_STRUCT { return false; }
        var f = globals[g].first; var i = FIELD_AT;
        while f >= 0 { if nodes[f].name + FIELD_NAMED == e.position || i == e.position { return nodes[f].b >= 0 && nodes[nodes[f].b].kind == N_TREF; } f = nodes[f].next; i++; }
        return false;
    }
    // Functions inside this one, whose reference parameters are places.
    for l in inner_functions { if l.name == e.callee && looking < 4 {
        let p = lambda_param(l.lambda, e.position); if p < 0 || !is_reference(p) { continue; }
        if (nodes[nodes[p].a].flags & F_OPTIONAL) != 0 { return true; } let range = nodes[l.lambda].value;
        for i in range >> 32..range & 0xffffffff { let v = events[i]; looking++; let found = v.name == nodes[p].name && needs_memory(v); looking--; if found { return true; } }
    } }
    var f = find_functions(e.callee); if f < 0 && e.chosen { return true; }
    // Which one of several places it is, only an address can tell.
    while f >= 0 { if (memory_params(f) >> e.position & 1) != 0 { return true; } if e.chosen { let p = param_node(f, e.position); if p >= 0 && is_reference(p) { return true; } } f = fns[f].next; }
    return false;
}
// Variables of the function that is made that turned out to need a place in
// memory. It starts again then.
let AGAIN: i32 = 0x7fffffff;
var asked: i32[>..] = [];
fn ask_place(slot: i32) -> bool {
    var found = needed >= 0;
    for v in vars { if v.val.kind == V_SLOTS && v.val.a <= slot && slot < v.val.a + leaf_count(v.val.type_id) as i32 { var has = false; for a in asked { if a == v.name { has = true; } } if !has { asked.push(v.name); if needed < 0 { needed = AGAIN; } found = true; } } }
    if found { put_effect(O_UNREACHABLE); dead = true; } return found;
}
// The same for a variable that never changes, when a reference to it is stored.
fn stored(node: i64, t: i32) {
    if types[t].class != C_REF || nodes[node].kind != N_NAME || dead { return; } let v = find_var(nodes[node].name); if v < 0 { return; }
    let kind = vars[v].val.kind; if kind != V_VALUE && kind != V_LEAVES || types[vars[v].val.type_id].class == C_REF || vars[v].val.type_id == TY_NULL { return; }
    for a in asked { if a == vars[v].name { return; } } asked.push(vars[v].name); if needed < 0 { needed = AGAIN; } put_effect(O_UNREACHABLE); dead = true;
}
fn note_names(f: i64) -> i32 {
    stamp++; for name in asked { stamp_name(S_MEMORY, name); stamp_name(S_ASSIGNED, name); stamp_name(S_CHANGED, name); }
    for i in bodies[f].first_event as i64..bodies[f].last_event {
        let e = events[i];
        if e.callee == E_ASSIGN || e.callee >= 0 && e.position < FIELD_AT && by_reference(e) { stamp_name(S_ASSIGNED, e.name); }
        if needs_memory(e) { stamp_name(if e.part { S_PART } else { S_MEMORY }, e.name); stamp_name(S_ASSIGNED, e.name); }
        if free_used && may_change(e) { stamp_name(S_CHANGED, e.name); }
    }
    return stamp;
}
// Makes a variable. Its value stays an operation when nothing changes it.
// A bit in `given_all` that no variable has: 1 + its number, or 0.
fn free_bit() -> u8 {
    var used: i64 = 0; for v in vars { if v.bit > 0 { used |= 1 << v.bit - 1; } } for w in watched { used |= 1 << slots[w.slot].bit - 1; }
    for i in 64 { if (used >> i & 1) == 0 { return (i + 1) as! u8; } } return 0;
}
fn declare(name: i32, v: Val, mutable: bool, node: i64) { let from = vars.len; declare_it(name, v, mutable, node); if v.index > 0 && vars.len > from { vars[from].val.index = v.index; } }
fn declare_it(name: i32, v: Val, mutable: bool, node: i64) {
    let mark = frames[frame].names; let t = v.type_id; if unnamed.len > 0 && v.kind == V_MEMORY { named(v); } if v.kind == V_MEMORY && v.from > 0 && !dead && trace[v.from].kind == X_LOCAL { trace[v.from].a |= 2; }
    if name == W_UNDERSCORE { frames[frame].ignores = true; return; }
    if is_code(v) || v.kind == V_TYPE { declare_var(name, v, mutable); return; } if is_kept_later() && !types[t].owner { keep_later(name, v, mutable, node); return; } if !types[t].flat { declare_var(name, v, mutable); return; }
    if types[t].root && v.kind == V_MEMORY { declare_var(name, v, mutable); return; }
    if (is_stamped(S_MEMORY, name, mark) || types[t].class != C_SLICE && is_stamped(S_PART, name, mark) || mutable && types[t].root) && types[t].class != C_REF && !(v.flex && !mutable && !is_float(t)) {
        var place = room_for(t); place.flex = v.flex && !mutable; fill(place, v, node, true); if !mutable && t == TY_I64 && v.kind == V_VALUE { for l in lengths { if l.op == v.a { kept_lengths.push(Kept { place.offset, l }); } } } declare_var(name, place, mutable); return;
    }
    // Without var, fields and what a function gets by reference can still change.
    if !mutable && (types[t].class == C_REF || v.flex && !is_float(t)) || !has_stamp(false, name, mark) { declare_var(name, settle(v), mutable); return; }
    let first = slots.len; for i in 0..leaf_count(t) { new_slot(leaf_type(t, i)); }
    var place = Val { kind: V_SLOTS, flex: v.flex && !mutable, type_id: t, a: first as i32 }; if reaches(v) == 1 { place.type_id = leading(t, 1); } else if !mutable { place.fixed = v.fixed; }
    if types[t].class == C_REF && types[t].optional { let bit = free_bit(); if bit > 0 { slots[first].bit = bit; watched.push(Given { first as i32, vars.len as i32 }); } }
    fill(place, v, node, true); declare_var(name, place, mutable);
}
// A variable that is 0 or above before a loop, and only counts in it, stays there.
fn note_counting(range: i64) {
    for i in range >> 32..range & 0xffffffff {
        let e = events[i]; if !e.counts { continue; } let v = find_var(e.name); if v < 0 { continue; } let held = vars[v].val; if held.kind != V_SLOTS || held.type_id != TY_I64 { continue; }
        let now = slots[held.a].now; if now >= 0 && !slots[held.a].above && not_negative(now) { slots[held.a].above = true; counting.push(held.a); }
    }
}
// Forgets the variables that a stretch of text can change.
// Variables that were not null before the loops around this. Whether a loop leaves null there
// for its next time is only known at its end. Where that isn't sure, the program looks.
var had: i32[>..] = [];
fn look_at_had(from: i64) {
    if dead { return; } for s in had[from..] { let one = slots[s]; if one.relied >= 0 && one.now >= 0 && (is_const(one.now) && const_value(one.now) == 0 || known[one.now] == 1) { node_error(one.relied, "this is null when the loop comes here again"); } }
}
recursive fn forget_changed(range: i64) {
    for i in range >> 32..range & 0xffffffff {
        let e = events[i];
        if e.name < 0 || e.callee != E_ASSIGN && e.position >= FIELD_AT { continue; }
        let v = find_var(e.name); if v < 0 || e.callee >= 0 && !by_reference(e) { continue; }
        let held = vars[v].val; let class = types[held.type_id].class;
        if held.kind == V_SLOTS && !(e.part && (class == C_REF || class == C_SLICE)) && !(class == C_REF && e.callee != E_ASSIGN && e.callee != W_TAKE && e.callee != W_REPLACE) {
            if !e.counts { slots[held.a].above = false; }
            if class == C_REF { let now = slots[held.a].now; if now >= 0 && (known[now] == 2 || slots[held.a].bit > 0 && (given_all >> slots[held.a].bit - 1 & 1) != 0) { slots[held.a].had = true; had.push(held.a); } }
            for k in 0..leaf_count(held.type_id) { if slots[held.a + k].now >= 0 { forget_slot(held.a + k); } }
        }
        if held.kind == V_LAMBDA && looking < 6 {
            looking++; let outer = frame; let some = choices.len; if is_nested(v) { add_choices(v, e.name); } else { choices.push(held); } let all_of = choices.len;
            for k in some..all_of { let c = choices[k]; if c.kind != V_LAMBDA { continue; } frame = c.offset as i32; forget_changed(nodes[c.a].value); frame = outer; } choices.resize(some); looking--;
        }
    }
}
