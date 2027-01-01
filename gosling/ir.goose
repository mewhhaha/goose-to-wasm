// The instructions of one function, in the order they run. Making one folds
// constants and finds an earlier one with the same result, so nothing has to
// look for them later. Control flow stays nested, as in Wasm.
import trace;

// ---- memory laid out before the program runs --------------------------------

let STATIC_START: i64 = 1024;            // texts and globals
var FRAMES_START: i64 = 0x10000000;      // records and small arrays of running functions
var STACKS_START: i64 = 0x40000000;      // growable arrays, each in its own part
var STACK_STRIDE: i64 = 0x40000000;
var stride_given: bool = false;
let NEAR_STRIDE: i64 = 0x4000000;        // in programs with distances of 32 bits, which reach 2 GiB
let STACKS_ROOM: i64 = 0x80000000000;    // for all of them, besides those of globals
var max_pages: i64 = 0;                  // or as many as fit into this memory
// How much room an array gets is known at the end, when all of them are. Until
// then an operation stands for that number: O_F64 with the kind W64
// and `imm`, see far_value.
// Start with a part of the memory, and let functions with growable arrays ask
// for more. A browser gives all its pages together only so much.
var growing: bool = false;
// For a memory with addresses of 32 bits. All but the accesses themselves and what
// the host gets still counts with 64.
var small: bool = false;
fn limit_memory(pages: i64) {
    let size = pages << 16; max_pages = pages; FRAMES_START = min(FRAMES_START, size / 8); STACKS_START = min(STACKS_START, size / 4);
}
// As many strides, or how many elements of a size fit into one.
fn far(strides: i64, size: i64) -> i32 {
    let imm = strides << 33 | size; return pure(O_F64, W64, -1, -1, -1, imm);
}
fn far_value(imm: i64) -> i64 { return (imm >> 33) * STACK_STRIDE / (imm & 0x1ffffffff); }

// What has its place before the program runs: texts, globals, and the arrays of
// those that grow. Where that is depends on all functions, so until the end a
// number with the bits of PLACE, the number of the place, and an offset stands for it.
struct Static { kind: u8, key: i64, size: i64, start: i64, address: i64 = -1, inner: i64 = -1 }
let P_TEXT: u8 = 0; let P_GLOBAL: u8 = 1;   // key: which global
let P_ARRAY: u8 = 2;                        // key: how many strides
let P_ROOM: u8 = 3; let P_NUMBER: u8 = 4;     // just a number of its own
let PLACE: i64 = 0x2a5 << 52; let PLACE_MIDDLE: i64 = 1 << 30;
inline fn is_place(v: i64) -> bool { return v >> 52 == 0x2a5; }
inline fn place_number(v: i64) -> i64 { return v >> 32 & 0xfffff; }
inline fn place_offset(v: i64) -> i64 { return (v & 0xffffffff) - PLACE_MIDDLE; }
fn new_static(kind: u8, key: i64, size: i64) -> i64 {
    lock(); statics.push(Static { kind, key, size, image.len }); image.resize(image.len + size, 0); let place = PLACE + (statics.len - 1 << 32) + PLACE_MIDDLE; unlock(); return place;
}
struct Inner { at: i64, next: i64 }
fn in_image(v: i64) -> bool { return is_place(v) && statics[place_number(v)].kind <= P_ROOM && statics[place_number(v)].kind != P_ARRAY && place_offset(v) >= 0 && place_offset(v) < statics[place_number(v)].size; }
fn image_at(v: i64) -> i64 { return statics[place_number(v)].start + place_offset(v); }
// While a global gets its first value outside of all control flow, constants go
// to the image instead of a store.
var filling: bool = false;
var detached: bool = false;      // for a place that code runs before this will have changed
var depth: i64 = 0;
fn write_bytes_at(to: u8[:], at: i64, value: i64, size: i64) { for i in 0..size { to[at + i] = (value >> i * 8) as! u8; } }
fn image_read(at: i64) -> i64 { var v = 0; for i in 0..8 { if at + i < image.len { v |= (image[at + i] as i64) << i * 8; } } return v; }
struct Op { code: u8, kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i32 = -1, imm: i64 = 0 }
var ops: Op[>..] = [];
var op_args: i32[>..] = [];

// Codes that Wasm has are its own bytes.
let O_UNREACHABLE: u8 = 0x00;
let O_NOP: u8 = 0x01;
let O_BLOCK: u8 = 0x02;       // imm: label
let O_LOOP: u8 = 0x03;
let O_IF: u8 = 0x04;          // a: condition, imm: label
let O_ELSE: u8 = 0x05;
let O_END: u8 = 0x0b;
let O_BR: u8 = 0x0c;          // imm: label
let O_BR_IF: u8 = 0x0d;       // a: condition
let O_RETURN: u8 = 0x0f;      // a, b: arguments
let O_CALL: u8 = 0x10;        // a, b: arguments, c: results, imm: what
let O_SELECT: u8 = 0x1b;      // c ? a : b
let O_GET: u8 = 0x20;         // imm: variable, c: 1 if it is certainly not negative
let O_SET: u8 = 0x21;         // imm: variable, a: value
let O_LOAD: u8 = 0x28;        // 0x28..0x35. a: address, imm: offset, c: time
let O_STORE: u8 = 0x36;       // 0x36..0x3e. a: address, b: value, imm: offset
let O_I32: u8 = 0x41;         // constants, imm: value or its bits
let O_I64: u8 = 0x42;
let O_F32: u8 = 0x43;
let O_F64: u8 = 0x44;
let O_NUMERIC: u8 = 0x45;     // 0x45..0xc4
let O_PARAM: u8 = 0xd0;       // imm: which
let O_RESULT: u8 = 0xd1;      // a: call, imm: which
let O_FRAME: u8 = 0xd2;       // address of this call's memory
let O_STACKS: u8 = 0xd3;      // address of this call's first growable array
let O_CHECK: u8 = 0xd4;       // stops the program unless a holds; imm: line << 8 | why
let O_COPY: u8 = 0xd5;        // memory: a: to, b: from, c: size
let O_FILL: u8 = 0xd6;        // memory: a: to, b: byte, c: size
let O_TRUNCATE: u8 = 0xd8;    // 0xfc imm
let O_STOP: u8 = 0xd9;        // stops the program; imm like O_CHECK

let I_EQZ: u8 = 0x45; let I_EQ: u8 = 0x46; let I_NE: u8 = 0x47; let I_LTS: u8 = 0x48; let I_LTU: u8 = 0x49;
let L_EQZ: u8 = 0x50; let L_EQ: u8 = 0x51; let L_NE: u8 = 0x52; let L_LTS: u8 = 0x53; let L_LTU: u8 = 0x54;
let S_EQ: u8 = 0x5b; let S_NE: u8 = 0x5c; let S_LT: u8 = 0x5d; let S_GT: u8 = 0x5e; let S_LE: u8 = 0x5f; let S_GE: u8 = 0x60;
let D_EQ: u8 = 0x61; let D_NE: u8 = 0x62;
let I_CLZ: u8 = 0x67; let I_ADD: u8 = 0x6a; let I_SUB: u8 = 0x6b; let I_MUL: u8 = 0x6c; let I_DIVS: u8 = 0x6d; let I_REMS: u8 = 0x6f; let I_AND: u8 = 0x71; let I_OR: u8 = 0x72; let I_XOR: u8 = 0x73;
let I_SHL: u8 = 0x74; let I_SHRS: u8 = 0x75; let I_SHRU: u8 = 0x76; let I_ROTR: u8 = 0x78;
let L_CLZ: u8 = 0x79; let L_POPCOUNT: u8 = 0x7b; let L_ADD: u8 = 0x7c; let L_SUB: u8 = 0x7d; let L_MUL: u8 = 0x7e; let L_DIVS: u8 = 0x7f; let L_DIVU: u8 = 0x80; let L_REMS: u8 = 0x81; let L_AND: u8 = 0x83; let L_OR: u8 = 0x84; let L_XOR: u8 = 0x85;
let L_SHL: u8 = 0x86; let L_SHRS: u8 = 0x87; let L_SHRU: u8 = 0x88; let L_ROTR: u8 = 0x8a;
let S_ABS: u8 = 0x8b; let S_ADD: u8 = 0x92; let S_MIN: u8 = 0x96; let S_COPYSIGN: u8 = 0x98;
let D_ABS: u8 = 0x99; let D_ADD: u8 = 0xa0; let D_COPYSIGN: u8 = 0xa6;
let I_WRAP: u8 = 0xa7; let L_EXTENDS: u8 = 0xac; let L_EXTENDU: u8 = 0xad;
let I_EXTEND8: u8 = 0xc0; let I_EXTEND16: u8 = 0xc1; let L_EXTEND32: u8 = 0xc4;

// Variables of the function: a plain one is one of these, a struct one each
// for its leaves. `now` is the operation that has its value, if one is known.
struct Slot { kind: u8, now: i32 = -1, type_id: i32, gets: i32 = 0, born: i32 = 0, met: i32 = 0, bit: u8 = 0 }      // bit: 1 + its bit in `given_all`, which is set while it is not null
var slots: Slot[>..] = [];

var dead: bool = false;            // what comes now is never reached

// The table of operations by what they compute.
let BUCKETS: i64 = 8192;
var heads: i32[>..] = [];
struct Entry { op: i32, next: i32, bucket: i32 }
var entries: Entry[>..] = [];      // what the table holds, oldest first
var known: u8[>..] = [];           // by operation: 1 false, 2 true, 0 not known
var known_log: i32[>..] = [];
var slot_log: SlotChange[>..] = [];
struct SlotChange { slot: i32, before: i32 }

// When memory of an alias class was last written. Loads carry the time, so a
// store makes earlier loads of its class different.
var times: i32[>..] = [];             // [0]: of all memory
var clock: i32 = 0;
var time_log: SlotChange[>..] = [];

fn ir_start() {
    ops.clear(); op_args.clear(); slots.clear(); entries.clear(); known.clear(); known_log.clear(); slot_log.clear(); time_log.clear();
    if times.len == 0 { times.resize(ALIAS_FIELDS, 0); }
    if heads.len == 0 { heads.resize(BUCKETS, -1); }
    dead = false; given_all = -1; given_some = 0; watched.clear(); labels.clear(); open_labels.clear(); set_history.clear(); write_history.clear(); fixed_history.clear(); depth = 0; clock++; times[0] = clock;
}
// Empties the table again.
fn ir_end() { traced[maker].end = trace_len; forget_from(0); forget_held(0); }
fn forget_held(mark: i64) { while held.len > mark { let h: const Held& = held[held.len - 1]; held_heads[h.bucket] = h.next; held.pop(); } }

inline fn hash_of(code: u8, a: i32, b: i32, imm: i64) -> i64 {
    let h = (code as i64) * 0x9E3779B1 + (a as i64) * 0x85EBCA77 + (b as i64) * 0xC2B2AE3D + imm * 0x165667B1;
    return (h ^ h >> 17 ^ h >> 31) & (BUCKETS - 1);
}
fn forget_from(mark: i64) { while entries.len > mark { let e = entries.pop(); heads[e.bucket] = e.next; } }
fn put(code: u8, kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i32 = -1, imm: i64 = 0) -> i32 {
    ops.push(Op { code: code, kind: kind, a: a, b: b, c: c, imm: imm }); known.push(0); return (ops.len - 1) as i32;
}
fn put_effect(code: u8, kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i32 = -1, imm: i64 = 0) -> i32 { if dead { return 0; } return put(code, kind, a, b, c, imm); }
// The operation itself, or an earlier one like it.
fn pure(code: u8, kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i32 = -1, imm: i64 = 0) -> i32 {
    let bucket = hash_of(code, a, b, imm); let before = same_op(heads[bucket], code, a, b, c, imm);
    if before >= 0 { return before; }
    let id = put(code, kind, a, b, c, imm); entries.push(Entry { id, heads[bucket], bucket as i32 }); heads[bucket] = entries.len as i32 - 1; return id;
}
fn same_op(first: i32, code: u8, a: i32, b: i32, c: i32, imm: i64) -> i32 {
    var i = first;
    while i >= 0 {
        let found = entries[i].op; let e: const Op& = ops[found];
        if e.code == code && e.a == a && e.b == b && e.c == c && e.imm == imm { return found; }
        i = entries[i].next;
    }
    return -1;
}
inline fn is_const(id: i32) -> bool { let c = ops[id].code; return c == O_I32 || c == O_I64; }
inline fn const_value(id: i32) -> i64 { return ops[id].imm; }
fn const32(v: i64) -> i32 { return pure(O_I32, W32, -1, -1, -1, v << 32 >> 32); }
fn const64(v: i64) -> i32 { return pure(O_I64, W64, -1, -1, -1, v); }
fn const_of(kind: u8, v: i64) -> i32 { return if kind == W32 { const32(v) } else { const64(v) }; }
fn is_value(id: i32, v: i64) -> bool { return is_const(id) && const_value(id) == v; }

fn result_kind(code: u8) -> u8 {
    if code <= 0x66 { return W32; } if code <= 0x78 { return W32; } if code <= 0x8a { return W64; }
    if code <= 0x98 { return WF32; } if code <= 0xa6 { return WF64; } if code <= 0xab { return W32; }
    if code <= 0xb1 { return W64; } if code <= 0xb6 { return WF32; } if code <= 0xbb { return WF64; }
    if code == 0xbc { return W32; } if code == 0xbd { return W64; } if code == 0xbe { return WF32; } if code == 0xbf { return WF64; }
    return if code <= 0xc1 { W32 } else { W64 };
}
// The same, where a number can stand for a place: that only stays one as the sum
// with a distance, and no other result may look like one.
fn fold_numbers(code: u8, a: i64, b: i64, wide: bool, ok: bool&) -> i64 {
    let v = fold(code, a, b, wide, ok); let x = is_place(a); let y = is_place(b); if !x && !y { if is_place(v) { ok = false; } return v; }
    if x && y && place_number(a) == place_number(b) { if code != L_SUB && !(code >= L_EQ && code <= 0x5a) { ok = false; } }
    else if x != y && (code == L_ADD || code == L_SUB && x) { if !is_place(v) || place_number(v) != place_number(if x { a } else { b }) { ok = false; } }
    else if code != L_EQ && code != L_NE { ok = false; }
    return v;
}
fn low_bits(v: i64, wide: bool) -> u64 { return if wide { v as! u64 } else { (v & 0xffffffff) as! u64 }; }
fn fold(code: u8, a: i64, b: i64, wide: bool, ok: bool&) -> i64 {
    // The codes for 64 bits are those for 32 bits, further on.
    let op = if code >= 0x46 && code <= 0x4f || code >= 0x6a && code <= 0x78 { code } else if code >= 0x51 && code <= 0x5a { code - 0x0b } else { code - 0x12 };
    let ua = low_bits(a, wide); let ub = low_bits(b, wide); let bits = if wide { 63 } else { 31 };
    ok = true;
    if op == I_EQ { return (a == b) as i64; } if op == I_NE { return (a != b) as i64; }
    if op == I_LTS { return (a < b) as i64; } if op == I_LTU { return (ua < ub) as i64; }
    if op == I_ADD { return a + b; } if op == I_SUB { return a - b; } if op == I_MUL { return a * b; }
    if op == I_AND { return a & b; } if op == I_OR { return a | b; } if op == I_XOR { return a ^ b; }
    if op == I_SHL { return a << (b & bits); } if op == I_SHRS { return a >> (b & bits); } if op == I_SHRU { return (ua >> ((b & bits) as! u64)) as! i64; }
    if b != 0 && b != -1 {
        if op == I_DIVS { return a / b; } if op == I_REMS { return a - a / b * b; }
        if op == I_DIVS + 1 { return (ua / ub) as! i64; } if op == I_REMS + 1 { return (ua % ub) as! i64; }
    }
    ok = false; return 0;
}
fn log2_of(v: i64) -> i64 { var n = 0; if v <= 0 || (v & (v - 1)) != 0 { return -1; } while 1 << n < v { n++; } return n; }
// Whether a value is certainly not negative.
recursive fn not_negative(id: i32, depth: i64) -> bool {
    let o = ops[id];
    if o.code == O_I32 || o.code == O_I64 { return o.imm >= 0; }
    if o.code == L_EXTENDU || o.code >= 0x2c && o.code <= 0x35 && (o.code & 1) == 1 { return true; }
    if o.code == 0x29 { return o.b == 1; }                         // the length of an array
    if (o.code == L_SHRU || o.code == I_SHRU) && is_const(o.b) { return const_value(o.b) > 0; }
    if o.code >= I_EQZ && o.code <= 0x66 { return true; }
    if o.code == O_GET && o.c == 1 { return true; }                 // a counter that starts at 0 or above
    if depth > 0 {
        if o.code == I_AND || o.code == L_AND { return not_negative(o.a, depth - 1) || not_negative(o.b, depth - 1); }
        if o.code == L_EXTENDS || o.code == I_SHRS || o.code == L_SHRS { return not_negative(o.a, depth - 1); }
    }
    let zero = if o.kind == W64 { find_known(L_LTS, id, const64(0)) } else { find_known(I_LTS, id, const32(0)) };
    return zero == 1;
}
// What is known of a comparison, without making it.
fn find_known(code: u8, a: i32, b: i32) -> i64 {
    let i = same_op(heads[hash_of(code, a, b, 0)], code, a, b, -1, 0); return if i >= 0 { known[i] } else { 0 };
}

recursive fn unary(code: u8, a: i32) -> i32 {
    let x = a; let o = ops[x];
    if o.code == O_I32 || o.code == O_I64 {
        let v = o.imm;
        if code == I_EQZ || code == L_EQZ { return const32((v == 0) as i64); }
        if is_place(v) { return pure(code, result_kind(code), a); }
        if code == I_WRAP { return const32(v); }
        if code == L_EXTENDS { return const64(v); } if code == L_EXTENDU { return const64(v & 0xffffffff); }
        if code == I_EXTEND8 { return const32(v << 56 >> 56); } if code == I_EXTEND16 { return const32(v << 48 >> 48); }
        if code == L_EXTEND32 { return const64(v << 32 >> 32); }
        if code == 0xb7 { return pure(O_F64, WF64, -1, -1, -1, float_text::bits_of(v) as! i64); }
        if code == 0xb2 { return pure(O_F32, WF32, -1, -1, -1, float_text::bits_of(v as f32) as! i64); }
    }
    if code == L_EQZ && known[x] == 2 { return const32(0); }
    if code == I_EQZ {
        if known[x] != 0 { return const32((known[x] == 1) as i64); }
        if o.code == I_EQZ && is_truth(o.a) { return o.a; }
        if o.code == I_EQ || o.code == L_EQ || o.code == S_EQ || o.code == D_EQ { return binary(o.code + 1, o.a, o.b); }
        if o.code == I_NE || o.code == L_NE || o.code == S_NE || o.code == D_NE { return binary(o.code - 1, o.a, o.b); }
    }
    // Back to 32 bits: what was widened, and sums whose upper half nobody needs.
    if code == I_WRAP && (o.code == L_EXTENDS || o.code == L_EXTENDU) { return o.a; }
    if (code == I_EXTEND8 && o.code == 0x2c) || (code == I_EXTEND16 && o.code == 0x2e) { return a; }
    return pure(code, result_kind(code), a);
}
fn is_truth(id: i32) -> bool { let c = ops[id].code; return c >= I_EQZ && c <= 0x66 || c == O_I32 && (const_value(id) == 0 || const_value(id) == 1); }
recursive fn binary(code: u8, a: i32, b: i32) -> i32 {
    let kind = result_kind(code);
    if code >= S_EQ && code <= 0x66 || kind == WF32 || kind == WF64 { return pure(code, kind, a, b); }
    let wide = code >= L_EQZ && code <= 0x5a || kind == W64;
    if is_const(a) {
        if is_const(b) {
            var ok = false; let v = fold_numbers(code, const_value(a), const_value(b), wide, ok);
            if ok { return if kind == W64 { const64(v) } else { const32(v) }; }
        }
        // Constants go to the right.
        if code == I_ADD || code == L_ADD || code == I_MUL || code == L_MUL || code >= I_AND && code <= I_XOR || code >= L_AND && code <= L_XOR
            || code == I_EQ || code == I_NE || code == L_EQ || code == L_NE { if !is_const(b) { return binary(code, b, a); } }
    }
    let same = a == b;
    if is_const(b) {
        let v = const_value(b); let o = ops[a];
        if v == 0 {
            if code == I_ADD || code == L_ADD || code == I_SUB || code == L_SUB || code >= I_OR && code <= I_SHRU || code >= L_OR && code <= L_SHRU { return a; }
            if code == I_MUL || code == L_MUL || code == I_AND || code == L_AND { return b; }
            if code == L_EQ { return unary(L_EQZ, a); } if code == L_NE { return lnot(unary(L_EQZ, a)); } if code == I_EQ { return unary(I_EQZ, a); }
            if code == I_NE && is_truth(a) { return a; }
            if code == I_LTU || code == L_LTU { return const32(0); }
            if (code == I_LTS || code == L_LTS) && not_negative(a, 2) { return const32(0); }
        }
        if v == 1 {
            if code == I_MUL || code == L_MUL || code == I_DIVS || code == L_DIVS || code == I_DIVS + 1 || code == L_DIVU { return a; }
            if code == I_EQ && is_truth(a) { return a; } if code == I_NE && is_truth(a) { return unary(I_EQZ, a); }
        }
        if v == -1 && (code == I_AND || code == L_AND) { return a; }
        if (code == I_SUB || code == L_SUB) && v != -v && !is_place(v) { return binary(code - 1, a, if wide { const64(-v) } else { const32(-v) }); }
        if code == I_AND {
            // Bytes and halves are already small.
            if v == 255 && (o.code == 0x2d || o.code == I_AND && is_const(o.b) && const_value(o.b) >= 0 && const_value(o.b) <= 255) { return a; }
            if v == 65535 && (o.code == 0x2d || o.code == 0x2f || o.code == I_AND && is_const(o.b) && const_value(o.b) >= 0 && const_value(o.b) <= 65535) { return a; }
            if v == 1 && is_truth(a) { return a; }
        }
        // (x + 1) + 2
        if o.code == code && (code == I_ADD || code == L_ADD || code == I_AND || code == L_AND || code == I_OR || code == L_OR) && is_const(o.b) {
            var ok = false; let sum = fold_numbers(code, const_value(o.b), v, wide, ok);
            if ok { return binary(code, o.a, if wide { const64(sum) } else { const32(sum) }); }
        }
        let shift = log2_of(v);
        if shift > 0 && (code == L_MUL || code == I_MUL) { return binary(code + 8, a, if wide { const64(shift) } else { const32(shift) }); }
        if (code == L_EQ || code == L_NE || code == L_LTS) && (o.code == L_EXTENDS || o.code == L_EXTENDU && v >= 0 && code != L_LTS) && v >= -0x80000000 && v <= 0x7fffffff {
            return binary(code - 0x0b, o.a, const32(v));
        }
    }
    if same {
        if code == I_SUB || code == I_XOR { return const32(0); } if code == L_SUB || code == L_XOR { return const64(0); }
        if code == I_AND || code == I_OR || code == L_AND || code == L_OR { return a; }
        if code == I_EQ || code == L_EQ { return const32(1); }
        if code == I_NE || code == L_NE || code == I_LTS || code == I_LTU || code == L_LTS || code == L_LTU { return const32(0); }
    }
    // Comparisons are kept under what they compare, not under a copy of it, so
    // that what is known of them is found.
    if code >= I_EQZ && code <= 0x5a {
        let k = find_known(code, a, b);
        if k != 0 { return const32((k == 2) as i64); }
        let opposite = if code == I_EQ || code == L_EQ { code + 1 } else if code == I_NE || code == L_NE { code - 1 } else { 0 };
        if opposite != 0 { let other = find_known(opposite, a, b); if other != 0 { return const32((other == 1) as i64); } }
        if (code == L_LTU || code == I_LTU) && find_known(code - 1, a, b) == 2 && not_negative(a, 2) { return const32(1); }
        return pure(code, W32, a, b);
    }
    return pure(code, kind, a, b);
}
fn lnot(a: i32) -> i32 { return unary(I_EQZ, a); }
fn add64(a: i32, v: i64) -> i32 { return if v == 0 { a } else { binary(L_ADD, a, const64(v)) }; }
fn choose(c: i32, a: i32, b: i32) -> i32 {
    if is_const(c) { return if const_value(c) != 0 { a } else { b }; }
    if a == b { return a; }
    if ops[a].kind == W32 && is_truth(c) && is_truth(a) && is_truth(b) {
        if is_value(b, 0) { return binary(I_AND, c, a); } if is_value(a, 1) { return binary(I_OR, c, b); }
    }
    if is_value(a, 1) && is_value(b, 0) && is_truth(c) && ops[a].kind == W32 { return c; }
    if is_value(a, 0) && is_value(b, 1) && ops[a].kind == W32 { return lnot(c); }
    return pure(O_SELECT, ops[a].kind, a, b, c);
}

// ---- what is known here ----------------------------------------------------

// This address is not null.
fn there(x: i32) {
    if dead || is_const(x) { return; } if known[x] == 0 { known[x] = 2; known_log.push(x); }
    for w in watched { if slots[w.slot].now == x { given_all |= 1 << slots[w.slot].bit - 1; } }
}
recursive fn learn(id: i32, truth: bool) {
    let x = id; let o = ops[x];
    if o.code == O_I32 { return; }
    if known[x] == 0 { known[x] = if truth { 2 } else { 1 }; known_log.push(x); }
    if o.code == I_EQZ { learn(o.a, !truth); }
    if o.code == L_EQZ && !truth { there(o.a); }
    if o.code == O_SELECT && truth && is_value(o.b, 0) { learn(o.c, true); learn(o.a, true); }
    if o.code == O_SELECT && !truth && is_value(o.a, 1) { learn(o.c, false); learn(o.b, false); }
    if o.code == I_AND && truth && is_truth(o.a) && is_truth(o.b) { learn(o.a, true); learn(o.b, true); }
    if o.code == I_OR && !truth { if is_truth(o.a) && is_truth(o.b) { learn(o.a, false); learn(o.b, false); } }
}
struct Mark { ops: i64, entries: i64, held: i64, known: i64, slots: i64, times: i64, sets: i64, writes: i64, fixed: i64 }
fn state() -> Mark { return Mark { ops: ops.len, entries: entries.len, held: held.len, known: known_log.len, slots: slot_log.len, times: time_log.len, sets: set_history.len, writes: write_history.len, fixed: fixed_history.len }; }
// Every assignment and every write to memory so far, also on ways that are done.
var set_history: i32[>..] = [];
var write_history: i32[>..] = [];
struct Fixed { address: i32, offset: i64, code: u8 }
var fixed_history: Fixed[>..] = [];   // where the places of arrays are, in the frame
// Back to what was known at the mark. Where ways meet, what any of them
// changed since then is not known.
fn restore(m: Mark, meets: bool) {
    forget_from(m.entries); forget_held(m.held);
    while known_log.len > m.known { let k = known_log.pop(); known[k] = 0; }
    while slot_log.len > m.slots { let s = slot_log.pop(); slots[s.slot].now = s.before; }
    while time_log.len > m.times { let t = time_log.pop(); times[t.slot] = t.before; }
    if meets {
        // Each history keeps what it names only once, so that the next meeting
        // around this one does not go through all of it again.
        clock++; var kept = m.sets;
        for i in m.sets..set_history.len { let s = set_history[i]; if slots[s].met != clock { slots[s].met = clock; if slots[s].now >= 0 { slot_now(s, -1); } set_history[kept] = s; kept++; } }
        set_history.resize(kept); kept = m.writes;
        for i in m.writes..write_history.len { let w = write_history[i]; if times[w] != clock { time_log.push(SlotChange { w, times[w] }); times[w] = clock; write_history[kept] = w; kept++; } }
        write_history.resize(kept); kept = m.fixed;
        for i in m.fixed..fixed_history.len { let f = fixed_history[i]; if held_value(f.address, f.offset, 0, f.code) != -2 { remember(f.address, f.offset, 0, f.code, -1); fixed_history[kept] = f; kept++; } }
        fixed_history.resize(kept);
    }
    // Labels that were left for from a way that is over now.
    for l in open_labels { if labels[l].jumps > 0 && labels[l].mark.ops > m.ops { labels[l].mark = m; labels[l].exact = false; } }
}
var open_labels: i32[>..] = [];

fn new_slot(type_id: i32) -> i32 { slots.push(Slot { kind: machine(type_id), type_id: type_id, born: ops.len as i32 }); return (slots.len - 1) as i32; }
fn slot_now(slot: i64, value: i32) {
    slot_log.push(SlotChange { slot as i32, slots[slot].now }); slots[slot].now = value;
}
fn set_slot(slot: i64, value: i32) {
    if dead { return; }
    put(O_SET, 0, value, -1, -1, slot);
    set_history.push(slot as i32); slot_now(slot, value);
    if slots[slot].bit > 0 { let bit = 1 << slots[slot].bit - 1; if known[value] == 2 || is_const(value) && const_value(value) != 0 { given_all |= bit; } else { given_all &= ~bit; } }
}
fn get_slot(slot: i64) -> i32 {
    let s = slots[slot]; if s.now >= 0 { if s.bit > 0 && (given_all >> s.bit - 1 & 1) != 0 { there(s.now); } return s.now; }
    let id = put(O_GET, s.kind, -1, -1, -1, slot); slots[slot].gets++;
    slot_now(slot, id); if s.bit > 0 && (given_all >> s.bit - 1 & 1) != 0 { there(id); } return id;
}
fn forget_slot(slot: i64) { slot_now(slot, -1); if slots[slot].bit > 0 { given_all &= ~(1 << slots[slot].bit - 1); } }

// ---- memory ----------------------------------------------------------------

fn load_code(t: i32) -> u8 {
    if t == TY_BOOL || t == TY_U8 { return 0x2d; } if t == TY_I8 { return 0x2c; } if t == TY_I16 { return 0x2e; } if t == TY_U16 { return 0x2f; }
    if t == TY_I32 || t == TY_U32 { return 0x28; } if t == TY_F32 { return 0x2a; } if t == TY_F64 { return 0x2b; }
    return if t >= TY_FIRST && types[t].class == C_ENUM { 0x2d } else { 0x29 };
}
fn store_code(t: i32) -> u8 {
    let l = load_code(t);
    if l == 0x2d || l == 0x2c { return 0x3a; } if l == 0x2e || l == 0x2f { return 0x3b; }
    return l + 0x0e;
}
inline fn plain_class(t: i32) -> i32 { return if t < TY_FIRST { t } else if types[t].class == C_ENUM { TY_U8 } else { TY_POINTER }; }
// The length of a slice, which is a class of its own unless it is in a field.
fn is_count(alias: i32) -> bool { return alias < ALIAS_FIELDS && (alias & 15) == 15; }
fn memory_time(alias: i32, t: i32) -> i32 {
    if alias == ALIAS_FIXED { return 0; }
    var time = times[0];
    if alias >= times.len { times.resize(alias + 64, 0); }
    if times[alias] > time { time = times[alias]; }
    let other = if alias >= ALIAS_REFERENCE && alias < ALIAS_ANY { ALIAS_ANY } else { ALIAS_REFERENCE };
    time = max(time, times[other + plain_class(t)]); return if is_count(alias) { max(time, times[other + 15]) } else { time };
}
// Moves a constant part of an address into the offset.
fn split_address(address: i32&, offset: i64&) {
    let o = ops[address]; if o.code != L_ADD || !is_const(o.b) { return; }
    if is_place(const_value(o.b)) { if !is_place(offset) && statics[place_number(const_value(o.b))].kind != P_ARRAY && offset < PLACE_MIDDLE { offset += const_value(o.b); address = o.a; } return; }
    if o.code == L_ADD && is_const(o.b) && const_value(o.b) >= 0 && const_value(o.b) + offset < 0x40000000 { offset += const_value(o.b); address = o.a; }
}
// What memory holds, as far as earlier loads and stores tell: a load like
// this from `address` at this time gives `value`.
struct Held { address: i32, time: i32, offset: i64, value: i32, next: i32, bucket: i32, code: u8 }
let HELD_BUCKETS: i64 = 1024;
var held: Held[>..] = [];
var held_heads: i32[HELD_BUCKETS] = [-1; HELD_BUCKETS];
inline fn held_bucket(address: i32, offset: i64, time: i32) -> i64 {
    let h = (address as i64) * 0x9E3779B1 + offset * 0x85EBCA77 + (time as i64) * 0xC2B2AE3D; return h >> 16 & HELD_BUCKETS - 1;
}
// -2: nothing is known, -1: the ways here don't agree.
fn held_value(address: i32, offset: i64, time: i32, code: u8) -> i32 {
    var i = held_heads[held_bucket(address, offset, time)];
    while i >= 0 {
        let h: const Held& = held[i];
        if h.address == address && h.time == time && h.offset == offset && h.code == code { return h.value; }
        i = h.next;
    }
    return -2;
}
fn load(at: i32, start: i64, t: i32, alias: i32) -> i32 {
    var address = at; var offset = start; split_address(address, offset);
    let code = load_code(t); let time = memory_time(alias, t);
    // An earlier store or load of the same place.
    let known = held_value(address, offset, time, code); if known >= 0 { return known; }
    let id = put(code, machine(t), address, -1, time, offset);
    remember(address, offset, time, code, id);
    return id;
}
fn load_length(address: i32, offset: i64, alias: i32) -> i32 {
    let id = load(address, offset, TY_I64, alias); if ops[id].code == 0x29 { ops[id].b = 1; } return id;
}
fn remember(address: i32, offset: i64, time: i32, code: u8, value: i32) {
    let bucket = held_bucket(address, offset, time);
    held.push(Held { address: address, time: time, offset: offset, value: value, next: held_heads[bucket], bucket: bucket as i32, code: code });
    held_heads[bucket] = held.len as i32 - 1;
}
fn store(at: i32, start: i64, t: i32, alias: i32, value: i32) {
    if dead { return; }
    var address = at; var offset = start; split_address(address, offset);
    let c = ops[value].code;
    if filling && depth == 0 && is_const(address) && in_image(const_value(address) + offset) && c >= O_I32 && c <= O_F64 {
        let to = image_at(const_value(address) + offset); if c == O_I64 && is_place(ops[value].imm) { let n = place_number(const_value(address)); inners.push(Inner { to, statics[n].inner }); statics[n].inner = inners.len - 1; }
        write_bytes_at(image[..], to, ops[value].imm, if t < TY_FIRST { plain_size(t) } else { types[t].size });
    } else { put(store_code(t), 0, address, value, -1, offset); }
    if detached { return; }
    if alias == ALIAS_FIXED { remember(address, offset, 0, load_code(t), value); fixed_history.push(Fixed { address, offset, load_code(t) }); return; }
    if alias >= times.len { times.resize(alias + 64, 0); }
    clock++; written(alias); written(ALIAS_ANY + plain_class(t)); if is_count(alias) { written(alias - 15 + TY_I64); }
    remember(address, offset, memory_time(alias, t), load_code(t), value);
}
fn written(alias: i32) { write_history.push(alias); time_log.push(SlotChange { alias, times[alias] }); times[alias] = clock; }
fn forget_memory() { clock++; written(0); }

// ---- control -----------------------------------------------------------------

// Variables that get their value later: which have one by now on every way here,
// and which can have one, a bit for each.
var given_all: i64 = -1; var given_some: i64 = 0;
struct Given { slot: i32, owner: i32 }
var watched: Given[>..] = [];        // the slots with a bit, and their variables
struct Label { all: i64 = -1, some: i64 = 0, op: i32, jumps: i64 = 0, exact: bool = true, condition: i32 = -1, when: bool = false, mark: Mark, first: i32 = 0 }     // first: where it opens in `trace`
var labels: Label[>..] = [];
fn open_label(code: u8) -> i32 {
    depth++; let id = labels.len as i32;
    let op = put_effect(code, 0, -1, -1, -1, id); if !dead { note_open(if code == O_LOOP { X_LOOP } else { X_BLOCK }, id); } labels.push(Label { op: if dead { -1 } else { op }, mark: state(), first: if dead { 0 } else { barrier } }); open_labels.push(id);
    return id;
}
fn count_jump(l: i32) { labels[l].all &= given_all; labels[l].some |= given_some; labels[l].jumps++; if labels[l].jumps == 1 { labels[l].mark = state(); labels[l].condition = -1; } }
fn jump(l: i32) { if dead { return; } count_jump(l); note_jump(l, l == open_labels[open_labels.len - 1], false); put(O_BR, 0, -1, -1, -1, l); dead = true; }
// Leaves for the label if the condition is `when`. Behind it, it is not.
fn jump_if(l: i32, condition: i32, when: bool) {
    if dead { return; }
    if is_const(condition) { if (const_value(condition) != 0) == when { jump(l); } return; }
    let c = if when { condition } else { lnot(condition) }; let before = given_all;
    if watched.len > 0 {
        var x = condition; var truth = when; while ops[x].code == I_EQZ { x = ops[x].a; truth = !truth; }
        if ops[x].code == L_EQZ && !truth { for w in watched { if slots[w.slot].now == ops[x].a { given_all |= 1 << slots[w.slot].bit - 1; } } }
    }
    count_jump(l); given_all = before; note_jump(l, l == open_labels[open_labels.len - 1], true); if labels[l].jumps == 1 { labels[l].condition = condition; labels[l].when = when; }
    put(O_BR_IF, 0, c, -1, -1, l);
    learn(condition, !when);
}
// The end of a block, where the ways to it meet.
fn close_label(l: i32) {
    note_end(l, labels[l].first); depth--; open_labels.pop(); let at = labels[l].op; let one = dead && labels[l].jumps == 1;
    if labels[l].jumps == 0 { if at >= 0 { ops[at].code = O_NOP; } return; }
    if dead { given_all = labels[l].all; given_some = labels[l].some; } else { given_all &= labels[l].all; given_some |= labels[l].some; }
    // `if c { break; }` is one jump, not a jump around another.
    let last = ops.len - 1;
    if one && last > 0 && ops[last].code == O_BR && ops[last].imm != l && ops[last - 1].code == O_BR_IF && ops[last - 1].imm == l {
        let c = ops[last - 1].a; ops[last - 1] = Op { code: I_EQZ, kind: W32, a: c }; ops[last] = Op { code: O_BR_IF, a: last as i32 - 1, imm: ops[last].imm };
        if ops[c].code == I_EQZ { ops[last - 1] = Op { code: O_NOP }; ops[last].a = ops[c].a; }
        ops[at].code = O_NOP;
    } else { put(O_END, 0, -1, -1, -1, l); }
    restore(labels[l].mark, !(one && labels[l].exact)); dead = false;
    if one && labels[l].condition >= 0 { learn(labels[l].condition, labels[l].when); }
}
fn check(condition: i32, line: i64, why: i64) {
    if dead { return; }
    if is_const(condition) { if const_value(condition) == 0 { put(O_STOP, 0, -1, -1, -1, line << 8 | why); dead = true; } return; }
    put(O_CHECK, 0, condition, -1, -1, line << 8 | why);
    learn(condition, true);
}
fn is_effect(code: u8) -> bool { return code <= O_CALL && code != O_NOP || code == O_SET || code >= O_STORE && code <= 0x3e || code == O_CHECK || code == O_COPY || code == O_FILL || code == O_STOP; }
