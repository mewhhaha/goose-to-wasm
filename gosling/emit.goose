// From instructions to Wasm. Three short passes: what is used, from the back;
// what can stay on Wasm's stack, from the back; then the bytes.
import call;

// ---- bytes ---------------------------------------------------------------------------

var code: u8[>..] = [];             // of a function, without the numbers of the functions it calls
// What link fills in. `far` is a place, or how far strides go, as an offset if target is 1. Below
// -1 it says what a call leaves of the growable arrays of its function. There can be so many that
// each byte more is 5 MB in `Tables`.
struct Hole { at: i32, target: i32, far: i64 = -1 }
inline fn held_in(h: Hole) -> i64 { return -2 - h.far; }
struct Made { instance: i32, stacks: i64 = 0, start: i32 = 0, end: i32 = 0, first_hole: i32 = 0, last_hole: i32 = 0, type_index: i32 = 0, locals: i32 = 0, locals_end: i32 = 0, frame: i64 = 0 }
var code_holes: Hole[>..] = []; var head: u8[>..] = [];

fn unsigned(out: u8[>..]&, v: i64) {
    var x = v as! u64;
    while x >= 128 { out.push(((x & 127) | 128) as! u8); x = x >> 7; } out.push(x as! u8);
}
fn signed(out: u8[>..]&, v: i64) {
    var x = v;
    loop {
        let b = x & 127; x = x >> 7;
        if x == 0 && b < 64 || x == -1 && b >= 64 { out.push(b as! u8); return; }
        out.push((b | 128) as! u8);
    }
}
struct Signature { params: i64, results: i64, start: i64 }
fn known_signature(list: const u8[:], params: i64) -> i64 { let ready = all.signatures_ready; fence(); for s, i in signatures[..ready] { if s.params == params && s.params + s.results == list.len && same(signature_bytes[s.start..s.start + list.len], list) { return i; } } return -1; }
// The number of a function type, given by its machine types: parameters, then results.
fn signature_of(list: const u8[:], params: i64) -> i64 {
    let known = known_signature(list, params); if known >= 0 { return known; } lock(); let late = known_signature(list, params); if late >= 0 { unlock(); return late; }
    let start = signature_bytes.len; signature_bytes.append(list); signatures.push(Signature { params: params, results: list.len - params, start: start }); let made = signatures.len - 1; fence(); all.signatures_ready = signatures.len; unlock(); return made;
}
fn signature_of_instance(x: i32) -> i64 {
    let f: i64 = instances[x].f; var list: u8[>..] = [];
    for i in 0..fns[f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; if t < 0 { continue; }
        if by_leaves(t) { for k in 0..leaf_count(t) { list.push(machine(leaf_type(t, k))); } } else { list.push(W64); }
    }
    for i in 0..env_count(x) { list.push(W64); }
    let r = instances[x].results; let count: i64 = if r >= 0 { type_lists[r] } else { 0 };
    for i in 0..count { if !types[type_lists[r + 1 + i]].flat { list.push(W64); } }
    let params = list.len;
    for i in 0..count { let t = type_lists[r + 1 + i]; if types[t].flat { for k in 0..leaf_count(t) { list.push(machine(leaf_type(t, k))); } } }
    return signature_of(list, params);
}

// What the host sees of its function: with 32 bits, a slice is one number with the
// address in its lower half.
fn import_signature(x: i32) -> i64 {
    if !small { return signature_of_instance(x); } var list: u8[>..] = []; let f: i64 = instances[x].f;
    for i in 0..fns[f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; let c = types[t].class;
        if c == C_SLICE { list.push(W64); } else if c == C_REF || !by_leaves(t) { list.push(W32); } else { for k in 0..leaf_count(t) { list.push(machine(leaf_type(t, k))); } }
    }
    let r = instances[x].results; let count: i64 = if r >= 0 { type_lists[r] } else { 0 };
    for i in 0..count { if !types[type_lists[r + 1 + i]].flat { list.push(W32); } } let params = list.len;
    for i in 0..count { let t = type_lists[r + 1 + i]; if types[t].class == C_REF { list.push(W32); } else if types[t].flat { for k in 0..leaf_count(t) { list.push(machine(leaf_type(t, k))); } } }
    return signature_of(list, params);
}
fn write_address(id: i32) { if small { write_low_half(id); } else { write_operand(id); } }
// The lower 32 bits of a value, worked out with 32 bits as far as it is written here.
recursive fn write_low_half(id: i32) {
    let o = ops[id]; let c = o.code;
    if c == O_I64 && !is_place(o.imm) { byte(0x41); signed(code, o.imm as! i32); return; }
    if uses[id].home == -2 {
        if c == L_ADD || c == L_SUB || c == L_MUL || c == L_AND || c == L_SHL && is_const(o.b) && const_value(o.b) < 32 { write_low_half(o.a); write_low_half(o.b); byte(c - 0x12); return; }
        if c == L_EXTENDU || c == L_EXTENDS { write_operand(o.a); return; }
    }
    write_operand(id); byte(I_WRAP);
}
fn write_for_host(o: const Op&) {
    if o.imm < H_BASE + HOST_COUNT { let h = HOST[o.imm - H_BASE]; for k in o.b { if h.params[k] == 'p' { write_address(op_args[o.a + k]); } else { write_operand(op_args[o.a + k]); } } return; }
    let x: i64 = host_imports[-1 - o.imm].instance; let f: i64 = instances[x].f; var k: i64 = o.a; let end = o.a + o.b;
    for i in 0..fns[f].param_count {
        let t = type_lists[instances[x].params + 1 + i]; let c = types[t].class;
        if c == C_SLICE { write_operand(op_args[k]); write_operand(op_args[k + 1]); byte(0x42); byte(32); byte(0x86); byte(0x84); k += 2; }
        else if c == C_REF || !by_leaves(t) { write_address(op_args[k]); k++; } else { for j in 0..leaf_count(t) { write_operand(op_args[k]); k++; } }
    }
    while k < end { write_address(op_args[k]); k++; }
}
// ---- what is used --------------------------------------------------------------------------

struct Use { count: i32 = 0, last: i32 = 0, cut: i32 = 0, before: i32 = -1, local: i32 = -1, home: i32 = -1, release: i32 = -1, stays: bool = false }
var uses: Use[>..] = [];
struct SlotUse { local: i32 = -1, last: i32 = 0, next_set: i32 = 0, read: i32 = 0, born: i32 = 0 }
var slot_uses: SlotUse[>..] = [];
var open_loops: i64[>..] = [];      // while going backward, the outermost first: first << 32 | last
let FAR: i32 = 0x7fffffff;

inline fn is_memory_write(c: u8) -> bool { return c == O_CALL || c >= O_STORE && c <= 0x3e || c == O_COPY || c == O_FILL; }
inline fn is_load(c: u8) -> bool { return c >= O_LOAD && c <= 0x35; }
fn has_effect(c: u8) -> bool { return c < O_SELECT && c != O_NOP || c == O_SET || c >= O_STORE && c <= 0x3e || c == O_CHECK || c == O_COPY || c == O_FILL || c == O_STOP; }
inline fn count_use(id: i32) { if id >= 0 { uses[id].count++; } }
fn find_uses() {
    let n = ops.len; uses.clear(); uses.resize(n, Use {}); slot_uses.clear(); slot_uses.resize(slots.len, SlotUse { next_set: FAR });
    var next_write = FAR; var i = n - 1;
    while i >= 0 {
        let o: const Op& = ops[i]; let c = o.code; let at = i as i32;
        if c == O_SET {
            if slots[o.imm].gets > 0 { uses[i].count = 1; count_use(o.a); slot_uses[o.imm].next_set = at; }
        } else if has_effect(c) {
            uses[i].count++;
            if c == O_CALL || c == O_RETURN { for k in o.a..o.a + o.b { count_use(op_args[k]); } }
            else if c >= O_STORE && c <= 0x3e { count_use(o.a); count_use(o.b); }
            else if c == O_COPY || c == O_FILL { count_use(o.a); count_use(o.b); count_use(o.c); }
            else if c == O_CHECK || c == O_STOP { count_use(o.a); count_use(o.b); count_use(o.c); } else if c == O_BR_IF || c == O_IF || c == O_SWITCH { count_use(o.a); }
            if is_memory_write(c) { next_write = at; }
        } else if uses[i].count > 0 {
            if is_load(c) { uses[i].cut = next_write; count_use(o.a); }
            else if c == O_GET { uses[i].cut = slot_uses[o.imm].next_set; }
            else if c == O_SELECT { count_use(o.a); count_use(o.b); count_use(o.c); }
            else if c >= O_NUMERIC && c <= 0xc4 { count_use(o.a); count_use(o.b); }
            else if c == O_TRUNCATE || c == O_RESULT { count_use(o.a); }
        }
        i--;
    }
    // The live operation before each one that has to keep its order.
    var before: i32 = -1;
    for k in 0..n {
        uses[k].before = before;
        if uses[k].count > 0 && (has_effect(ops[k].code) || is_load(ops[k].code)) { before = k as i32; }
    }
}
// The end of the outermost loop around the place that does not hold what was made at `born`.
fn reach(place: i32, born: i32) -> i32 {
    for l in open_loops { if (l >> 32) > born { return (l & 0xffffffff) as i32; } }
    return place;
}

// ---- what stays on the stack -----------------------------------------------------------------

// Decides for the operands of a tree, from the last to the first, whether they
// are made right where they are used. `cursor` is the last operation with an
// order that comes before what was decided so far.
var cursor: i32 = -1;
var nested: i32 = 0;
recursive fn settle_operand(id: i32, root: i32) {
    if id < 0 { return; }
    let o: const Op& = ops[id]; let c = o.code;
    if c >= O_I32 && c <= O_F64 { return; }
    let end = reach(root, id);
    if c == O_GET {
        // Read in place unless it was assigned on the way.
        if !uses[id].stays && end <= uses[id].cut { slot_uses[o.imm].read = root; keep_slot(o.imm, root); return; }
        uses[id].stays = true;
    } else if uses[id].count == 1 && !uses[id].stays && c != O_PARAM && c < O_PARAM && end == root {
        var fine = true;
        // C doesn't say what comes first, so calls stand alone there. It also has a limit for parentheses.
        if to_c { fine = c != O_CALL && nested < 30 && !(is_load(c) && root > uses[id].cut); }
        else if is_load(c) { fine = root <= uses[id].cut; if cursor == id { cursor = uses[id].before; } else if fine && cursor >= 0 && cursor < id { fine = false; } }
        else if c == O_CALL { fine = cursor == id; if fine { cursor = uses[id].before; } }
        if fine { uses[id].home = -2; nested++; settle_operands(id, root); nested--; return; }
    }
    if end > uses[id].last { uses[id].last = end; }
}
recursive fn settle_operands(id: i32, root: i32) {
    let o: const Op& = ops[id]; let c = o.code;
    if c == O_CALL || c == O_RETURN { var k = o.a + o.b - 1; while k >= o.a { settle_operand(op_args[k], root); k--; } }
    else if c == O_SELECT { settle_operand(o.c, root); settle_operand(o.b, root); settle_operand(o.a, root); }
    else if c >= O_STORE && c <= 0x3e || c >= O_NUMERIC && c <= 0xc4 { settle_operand(o.b, root); settle_operand(o.a, root); }
    else if c == O_COPY || c == O_FILL { settle_operand(o.c, root); settle_operand(o.b, root); settle_operand(o.a, root); }
    else if c == O_STOP || c == O_CHECK && o.b >= 0 { if o.b >= 0 { settle_operand(o.c, root); settle_operand(o.b, root); } if c == O_CHECK { settle_operand(o.a, root); } }
    else if is_load(c) || c == O_BR_IF || c == O_SWITCH || c == O_CHECK || c == O_IF || c == O_SET || c == O_TRUNCATE { settle_operand(o.a, root); }
}
fn keep_slot(slot: i64, place: i32) {
    let end = max(place, reach(place, slots[slot].born)); if end > slot_uses[slot].last { slot_uses[slot].last = end; }
}
fn plan() {
    for s in slot_uses.len { slot_uses[s].next_set = FAR; } var i = ops.len - 1; open_loops.clear();
    while i >= 0 {
        let o: const Op& = ops[i]; let c = o.code; let at = i as i32;
        if c == O_END && o.kind == 1 { open_loops.push((o.b as i64) << 32 | i); }
        if c == O_LOOP && open_loops.len > 0 && (open_loops[open_loops.len - 1] >> 32) == i { open_loops.pop(); }
        if uses[i].count == 0 || uses[i].home == -2 || c == O_RESULT { i--; continue; }
        // A value that a variable gets right away is made there.
        if uses[i].home >= 0 { let s = uses[i].home; if slot_uses[s].read != 0 || ops[slot_uses[s].next_set].a != at { uses[i].home = -1; } else { keep_slot(s, uses[i].last); } }
        if c == O_SET {
            let v = o.a; let s = o.imm;
            let after = slot_uses[s].next_set; keep_slot(s, at);
            if v >= 0 && !is_const(v) && ops[v].code < O_PARAM && ops[v].code != O_GET && uses[v].home == -1 && uses[v].last <= after && uses[v].last > 0 && close_by(v, at) && reach(at, v) == at {
                uses[v].home = s as i32; slot_uses[s].read = 0;
            } else { slot_uses[s].read = 0; }
            slot_uses[s].next_set = at;
        }
        if c == O_GET && !uses[i].stays { i--; continue; }
        if c == O_GET { slot_uses[o.imm].read = at; keep_slot(o.imm, at); i--; continue; }
        cursor = uses[i].before; settle_operands(at, at);
        i--;
    }
}
// Whether only assignments are between making a value and assigning it.
fn close_by(v: i32, set: i32) -> bool {
    var p = uses[set].before; var steps = 0;
    while p > v { if ops[p].code != O_SET || steps > 12 { return false; } p = uses[p].before; steps++; }
    return true;
}

// ---- bytes of a function ------------------------------------------------------------------------

var local_count: i32 = 0;
var free_locals: i32[>..] = [];          // of four kinds, linked
var free_heads: i32[4] = [-1; 4];
var local_kinds: u8[>..] = [];           // beyond the parameters
var param_count: i32 = 0;
var releases: i32[>..] = [];             // by place: what is no longer needed behind it, linked
struct Release { local: i32, next: i32 }
var release_list: Release[>..] = [];
var open_ends: i32[>..] = [];            // labels of the open blocks
var last_set: i64 = -1;                  // where the bytes of a local.set end that was just written
var last_set_local: i32 = -1;
var frame_local: i32 = -1;
var stacks_local: i32 = -1;

fn kind_index(k: u8) -> i64 { return 0x7f - k; }
fn new_local(kind: u8) -> i32 {
    let i = kind_index(kind); let f = free_heads[i];
    if f >= 0 { free_heads[i] = free_locals[f]; return f; }
    local_count++; free_locals.push(-1); local_kinds.push(kind); return local_count - 1;
}
fn release_at(place: i32, local: i32) { release_list.push(Release { local, releases[place] }); releases[place] = release_list.len as i32 - 1; }
fn byte(b: u8) { code.push(b); }
fn get_local(l: i32) {
    if code.len == last_set && last_set_local == l { code[last_set - leb_size(l) - 1] = 0x22; last_set = -1; return; }
    byte(0x20); unsigned(code, l);
}
fn leb_size(v: i64) -> i64 { return if v < 128 { 1 } else if v < 16384 { 2 } else { 3 }; }
fn set_local(l: i32) { byte(0x21); unsigned(code, l); last_set = code.len; last_set_local = l; }
fn slot_local(slot: i64) -> i32 {
    if slot_uses[slot].local < 0 {
        let l = new_local(slots[slot].kind); slot_uses[slot].local = l; release_at(slot_uses[slot].last, l);
    }
    return slot_uses[slot].local;
}
fn write_constant(o: Op) {
    if o.code == O_I32 { byte(0x41); signed(code, o.imm); } else if o.code == O_I64 { byte(0x42); if is_place(o.imm) { code_holes.push(Hole { code.len as i32, 0, o.imm }); } else { signed(code, o.imm); } }
    else if o.code == O_F64 && o.kind == W64 { byte(0x42); code_holes.push(Hole { code.len as i32, 0, o.imm }); }
    else if o.code == O_F64 { byte(0x44); for i in 0..8 { byte((o.imm >> i * 8) as! u8); } }
    else { byte(0x43); let bits = f32_bits(o.imm); for i in 0..4 { byte((bits >> i * 8) as! u8); } }
}
fn write_offset(v: i64) { if is_place(v) { code_holes.push(Hole { code.len as i32, 1, v }); } else { unsigned(code, v); } }
recursive fn write_operand(id: i32) {
    let o = ops[id]; let c = o.code;
    if c >= O_I32 && c <= O_F64 { write_constant(o); return; }
    if c == O_GET && !uses[id].stays { get_local(slot_local(o.imm)); return; }
    if uses[id].home == -2 { write_op(id); return; }
    if c == O_PARAM { get_local(o.imm as i32); return; }
    if c == O_FRAME { get_local(frame_local); return; } if c == O_STACKS { get_local(stacks_local); return; }
    get_local(uses[id].local);
}
// The operation with its operands, leaving its value on the stack.
recursive fn write_op(id: i32) {
    let o = ops[id]; let c = o.code;
    if c >= O_NUMERIC && c <= 0xc4 {
        // not (a < b)
        if (c == I_EQZ) && uses[o.a].home == -2 {
            let i = ops[o.a]; if i.code == I_LTS || i.code == I_LTU || i.code == L_LTS || i.code == L_LTU { write_operand(i.a); write_operand(i.b); byte(i.code + 6); return; }
        }
        write_operand(o.a); if o.b >= 0 { write_operand(o.b); } byte(c); return;
    }
    if is_load(c) { write_address(o.a); byte(c); byte(0); write_offset(o.imm); return; }
    if c == O_CALL {
        if o.imm == H_SITE { if o.b > 0 { write_operand(op_args[o.a]); } byte(if o.b > 0 { 0x24 } else { 0x23 }); byte(2); return; }
        if o.imm == H_STOP { write_stop(o); } else if small && o.imm < 0 { write_for_host(o); } else { for k in o.a..o.a + o.b { write_operand(op_args[k]); } } let held = held_by(id); if held >= 0 { stacks_at(held); }
        byte(0x10); code_holes.push(Hole { code.len as i32, o.imm as i32, -2 - held }); if held >= 0 { stacks_at(stack_max); }
        if small && o.imm < 0 && o.imm >= H_BASE + HOST_COUNT { let r = instances[host_imports[-1 - o.imm].instance].results; if r >= 0 && type_lists[r] > 0 && types[type_lists[r + 1]].class == C_REF { byte(L_EXTENDU); } } return;
    }
    if c == O_SELECT { write_operand(o.a); write_operand(o.b); write_operand(o.c); byte(0x1b); return; }
    if c == O_TRUNCATE { write_operand(o.a); byte(0xfc); byte(o.imm as! u8); return; }
    if c == O_GET { get_local(slot_local(o.imm)); return; }
}
fn depth_of(label: i64) -> i64 { var i = open_ends.len - 1; while i >= 0 && open_ends[i] != label { i--; } return open_ends.len - 1 - i; }
fn give_back() {
    if frame_local >= 0 { get_local(frame_local); byte(0x24); byte(0); } if stacks_local >= 0 { get_local(stacks_local); byte(0x24); byte(1); }
}
// A block that only its first jump leaves is an `if`, and with a block around it that
// only its last jump leaves, an `if` with `else`. That is shorter, and the usual way
// goes straight on.
let AS_IF: u8 = 1; let HAS_ELSE: u8 = 2; let IS_ELSE: u8 = 3; let STARTS: u8 = 4;
fn find_ifs(n: i64) {
    var last = Op { code: O_NOP };
    for i in 0..n {
        let o = ops[i]; let c = o.code; if uses[i].count == 0 || !has_effect(c) { continue; } let l = o.imm;
        if c == O_BLOCK { labels[l].around = if last.code == O_BLOCK { last.imm as i32 } else { -1 }; }
        else if c == O_BR_IF { labels[l].times++; if last.code == O_BLOCK && last.imm == l { labels[l].shape = STARTS; } }
        else if c == O_BR { labels[l].times++; }
        else if c == O_SWITCH { labels[l].times += 2; for k in o.b..o.b + o.c { labels[op_args[k]].times += 2; } }
        else if c == O_END && o.kind == 0 {
            if last.code == O_BR && last.imm == l { labels[l].times--; }
            if labels[l].shape == STARTS { labels[l].shape = 0; if labels[l].times == 1 {
                labels[l].shape = AS_IF; let out = labels[l].around; if out >= 0 && last.code == O_BR && last.imm == out && labels[out].times == 1 { labels[l].shape = HAS_ELSE; labels[out].shape = IS_ELSE; labels[out].op = l as i32; }
            } }
            else if labels[l].shape == IS_ELSE && labels[l].times != 1 { labels[l].shape = 0; labels[labels[l].op].shape = AS_IF; }
        }
        last = o;
    }
}
// What each call of a function that may call itself leaves of the growable arrays. What
// isn't needed any more takes no room meanwhile, so such calls can go deep.
struct HeldCall { op: i32, strides: i64 }
var held_calls: HeldCall[>..] = []; var held_at: i64 = 0;
fn held_by(call: i32) -> i64 {
    if stacks_local < 0 { return -1; } while held_at < held_calls.len && held_calls[held_at].op < call { held_at++; }
    return if held_at < held_calls.len && held_calls[held_at].op == call && held_calls[held_at].strides != stack_max { held_calls[held_at].strides } else { -1 };
}
fn stacks_at(strides: i64) { get_local(stacks_local); if strides > 0 { write_constant(Op { code: O_F64, kind: W64, imm: strides << 33 | 1 }); byte(0x7c); } byte(0x24); byte(1); }
// Stops the program if the frames or the arrays go past their end. Nothing else would notice:
// behind the frames come the arrays, and 32-bit addresses start again at 0.
fn stop_behind(which: u8, end: i32, x: i32) {
    byte(0x23); byte(which); byte(0x42); code_holes.push(Hole { code.len as i32, end }); byte(0x56); byte(0x04); byte(0x40);
    byte(0x41); signed(code, WHY_DEEP | fns[instances[x].f].line << 8); byte(0x10); code_holes.push(Hole { code.len as i32, STOP_CALL }); byte(0x00); byte(0x0b);
}
fn emit_function(x: i32) {
    if with_stops { kept_locals.clear(); }
    let type_index = signature_of_instance(x); find_uses(); plan(); code.clear(); code_holes.clear(); held_at = 0; let n = ops.len;
    param_count = signatures[type_index].params as i32; local_count = param_count; local_kinds.clear(); free_locals.clear(); free_locals.resize(param_count, -1);
    for i in 0..4 { free_heads[i] = -1; } releases.clear(); releases.resize(n + 1, -1); release_list.clear(); open_ends.clear(); last_set = -1; frame_local = -1; stacks_local = -1;
    if uses[frame_op].count > 0 { frame_local = new_local(W64); byte(0x23); byte(0); byte(0x22); unsigned(code, frame_local); byte(0x42); signed(code, frame_max + 7 & ~7); byte(0x7c); byte(0x24); byte(0); if frame_max >= 1024 { stop_behind(0, FRAMES_END, x); } }
    if uses[stacks_op].count > 0 { stacks_local = new_local(W64); byte(0x23); byte(1); byte(0x22); unsigned(code, stacks_local); write_constant(Op { code: O_F64, kind: W64, imm: stack_max << 33 | 1 }); byte(0x7c); byte(0x24); byte(1);
        if growing { byte(0x23); byte(1); byte(0x3f); byte(0); byte(0x42); byte(16); byte(0x86); byte(0x56); byte(0x04); byte(0x40); byte(0x10); code_holes.push(Hole { code.len as i32, GROW_CALL }); byte(0x0b); }
        else if small || max_pages > 0 && max_pages < 0x400000 && (fns[instances[x].f].flags & FN_RECURSIVE) != 0 { stop_behind(1, STACKS_END, x); }
    }
    // Failed checks leave for one place at the end, with a number that says why and where.
    var checks = false; for i in 0..n { if ops[i].code == O_CHECK { checks = true; break; } }
    if checks { byte(0x02); byte(W32); open_ends.push(-1); }
    var ends = O_NOP; find_ifs(n);
    for i in 0..n {
        let o = ops[i]; let c = o.code; let at = i as i32;
        if uses[i].count > 0 && uses[i].home != -2 && !(c >= O_I32 && c <= O_F64) {
            if has_effect(c) {
                if c == O_SET {
                    if uses[o.a].home != o.imm { write_operand(o.a); set_local(slot_local(o.imm)); }
                }
                else if c == O_CALL { write_op(at); take_results(at); }
                else if c >= O_STORE && c <= 0x3e { write_address(o.a); write_operand(o.b); byte(c); byte(0); write_offset(o.imm); }
                else if c == O_BLOCK && labels[o.imm].shape > 0 { }
                else if c == O_BLOCK || c == O_LOOP { byte(c); byte(0x40); open_ends.push(o.imm as i32); }
                else if c == O_END && o.kind == 0 && labels[o.imm].shape == HAS_ELSE { byte(0x05); open_ends.pop(); open_ends.push(labels[o.imm].around); last_set = -1; }
                else if c == O_END { byte(0x0b); open_ends.pop(); last_set = -1; }
                else if c == O_BR { var next = i + 1; while next < n && (uses[next].count == 0 || !has_effect(ops[next].code)) { next++; } if !(next < n && ops[next].code == O_END && ops[next].kind == 0 && (ops[next].imm == o.imm || labels[ops[next].imm].shape == HAS_ELSE && labels[ops[next].imm].around == o.imm as i32)) { byte(0x0c); unsigned(code, depth_of(o.imm)); } }
                else if c == O_BR_IF && (labels[o.imm].shape == AS_IF || labels[o.imm].shape == HAS_ELSE) { write_condition_negated(o.a); byte(0x04); byte(0x40); open_ends.push(o.imm as i32); }
                else if c == O_BR_IF { write_operand(o.a); byte(0x0d); unsigned(code, depth_of(o.imm)); }
                else if c == O_SWITCH { write_operand(o.a); byte(c); unsigned(code, o.c); for k in o.b..o.b + o.c { unsigned(code, depth_of(op_args[k])); } unsigned(code, depth_of(o.imm)); }
                else if c == O_RETURN { for k in o.a..o.a + o.b { write_operand(op_args[k]); } give_back(); if checks || i != n - 1 { byte(0x0f); } }
                else if c == O_CHECK { byte(0x41); signed(code, o.imm); write_condition_negated(o.a); byte(0x0d); unsigned(code, open_ends.len - 1); byte(0x1a); }
                else if c == O_COPY { write_address(o.a); write_address(o.b); write_address(o.c); byte(0xfc); byte(10); byte(0); byte(0); }
                else if c == O_FILL { write_address(o.a); write_operand(o.b); write_address(o.c); byte(0xfc); byte(11); byte(0); }
                else if c == O_STOP { byte(0x41); signed(code, o.imm); byte(0x10); code_holes.push(Hole { code.len as i32, STOP_CALL }); byte(0x00); }
                else if c == O_UNREACHABLE { byte(0x00); }
            } else if c < O_PARAM || c == O_TRUNCATE {
                if c == O_GET { if uses[i].stays { get_local(slot_local(o.imm)); keep(at); } }
                else { write_op(at); keep(at); }
            }
        }
        if uses[i].count > 0 && has_effect(c) { ends = c; }
        var r = releases[i];
        while r >= 0 { let l = release_list[r].local; let k = kind_index(local_kinds[l - param_count]); free_locals[l] = free_heads[k]; free_heads[k] = l; r = release_list[r].next; }
    }
    if ends != O_RETURN && ends != O_STOP && ends != O_UNREACHABLE { byte(0x00); }
    if checks { byte(0x0b); byte(0x10); code_holes.push(Hole { code.len as i32, STOP_CALL }); byte(0x00); }
    byte(0x0b);
    write_locals(); lock(); let start = codes.len; codes.append(code); let first_hole = holes.len; holes.append(code_holes); let locals = heads_code.len; heads_code.append(head);
    made[instances[x].symbol] = Made { instance: x, stacks: if uses[stacks_op].count > 0 { stack_max } else { 0 }, start: start as i32, end: codes.len as i32, first_hole: first_hole as i32, last_hole: holes.len as i32, type_index: type_index as i32, locals: locals as i32, locals_end: heads_code.len as i32, frame: if uses[frame_op].count > 0 { frame_max } else { 0 } }; unlock();
}
let STOP_CALL: i32 = -2000000; let GROW_CALL: i32 = -2000001; let FRAMES_END: i32 = -2000002; let STACKS_END: i32 = -2000003;
fn write_condition_negated(id: i32) {
    let o = ops[id];
    if uses[id].home == -2 {
        if o.code == I_LTS || o.code == I_LTU || o.code == L_LTS || o.code == L_LTU { write_operand(o.a); write_operand(o.b); byte(o.code + 6); return; }
        if o.code == I_EQZ { write_operand(o.a); return; }
    }
    write_operand(id); byte(I_EQZ);
}
// Keeps the value on the stack for later uses.
fn keep(id: i32) {
    let h = uses[id].home;
    if h >= 0 { let l = slot_local(h); uses[id].local = l; set_local(l); return; }
    if uses[id].last <= id { byte(0x1a); return; }
    let l = new_local(ops[id].kind); uses[id].local = l; release_at(uses[id].last, l); set_local(l);
}
fn take_results(call: i32) {
    let count = ops[call].c; if count == 0 { return; }
    if count == 1 { if uses[call].count == 1 { byte(0x1a); } else { keep(call); } return; }
    // Its results follow it; the last one is on top.
    var k = count;
    while k > 0 {
        let id = call + k; k--;
        if id < ops.len && ops[id].code == O_RESULT && ops[id].a == call && uses[id].count > 0 { keep(id); } else { byte(0x1a); }
    }
}
fn write_locals() {
    var groups = 0; for k, i in local_kinds { if i == 0 || local_kinds[i - 1] != k { groups++; } }
    head.clear(); unsigned(head, groups); var i = 0;
    while i < local_kinds.len { var j = i; while j < local_kinds.len && local_kinds[j] == local_kinds[i] { j++; } unsigned(head, j - i); head.push(local_kinds[i]); i = j; }
}
fn f32_bits(bits: i64) -> i64 {
    // From the bits of a double to those of the nearest float.
    let sign = (bits >> 63 & 1) << 31; let e = (bits >> 52 & 2047) - 1023; var m = bits & 0xfffffffffffff;
    if e == 1024 { return sign | 0x7f800000 | (if m != 0 { 0x400000 } else { 0 }); }
    if e < -150 { return sign; }
    m |= 1 << 52; let drop = if e < -126 { 29 + -126 - e } else { 29 };
    var r = m >> drop; let rest = m & ((1 << drop) - 1); let half = 1 << drop - 1;
    if rest > half || rest == half && (r & 1) == 1 { r++; }
    if e < -126 { return sign | r; }
    return sign | ((e + 126) << 23) + r;
}

// For looking at what a function became.
fn dump() {
    for i in 0..ops.len {
        let o = ops[i]; if o.code == O_NOP { continue; }
        print(i, ": code ", o.code, " a ", o.a, " b ", o.b, " c ", o.c, " imm ", o.imm, "   uses ", uses[i].count, " last ", uses[i].last, " home ", uses[i].home, " cut ", uses[i].cut);
    }
}
