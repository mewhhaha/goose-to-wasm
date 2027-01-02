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
let NEAR_STRIDE: i64 = 0x4000000;        // in programs with distances of 32 bits, which reach 2 GiB, unless they ask for more than 16 GiB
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
// For a native program, which a C compiler makes.
var to_c: bool = false;
var for_host: bool = false;             // C that another program calls
var own_runtime: bool = false;          // C without the runtime
fn limit_memory(pages: i64) {
    let size = pages << 16; max_pages = pages; FRAMES_START = min(FRAMES_START, size / 8); STACKS_START = min(if pages > 262144 { STACKS_START } else { 0x20000000 }, size / 4);
}
// As many strides, or how many elements of a size fit into one.
fn far(strides: i64, size: i64) -> i32 {
    let imm = strides << 33 | size; return pure(O_F64, W64, -1, -1, -1, imm);
}
fn far_value(imm: i64) -> i64 { return distance_of(imm >> 33) / (imm & 0x1ffffffff); }
// Strides are counted together with the arrays among them that can get more
// room than texts: link decides how much more.
let WIDE: i64 = 32768;
var WIDE_STRIDE: i64 = 0;
fn distance_of(strides: i64) -> i64 { return (strides & WIDE - 1) * STACK_STRIDE + (strides / WIDE) * WIDE_STRIDE; }

// What has its place before the program runs: texts, globals, and the arrays of
// those that grow. Where that is depends on all functions, so until the end a
// number with the bits of PLACE, the number of the place, and an offset stands for it.
struct Static { kind: u8, key: i64, size: i64, start: i64, address: i64 = -1, inner: i64 = -1, step: i64 = 0 }     // step: of a global growable array, how large an element is
let P_TEXT: u8 = 0; let P_GLOBAL: u8 = 1;   // key: which global
let P_ARRAY: u8 = 2;                        // key: how many strides
let P_ROOM: u8 = 3; let P_SHARED: u8 = 5; let P_NUMBER: u8 = 4;     // just a number of its own
let P_LARGE: u8 = 6;                       // a global that is too large for the image, and starts as zeros
let PLACE: i64 = 0x2a5 << 52; let PLACE_MIDDLE: i64 = 1 << 30;
inline fn is_place(v: i64) -> bool { return v >> 52 == 0x2a5; }
inline fn place_number(v: i64) -> i64 { return v >> 32 & 0xfffff; }
inline fn place_offset(v: i64) -> i64 { return (v & 0xffffffff) - PLACE_MIDDLE; }
// What runs before `main` can be made several times. It gets the same places then.
struct Again { owner: i32, place: i64, key: i64, round: i64 }
var agains: Again[>..] = []; var round: i64 = 0; var last_static: i64 = 0;
fn new_static(kind: u8, key: i64, size: i64) -> i64 {
    if in_start && kind != P_GLOBAL && starting.len > 0 {
        let owner = starting[starting.len - 1];
        for a, i in agains { let s = statics[place_number(a.place)]; if a.round != round && a.owner == owner && s.kind == kind && a.key == key && s.size == size { agains[i].round = round; last_static = place_number(a.place); statics[last_static].key = key; for b in size { image[s.start + b] = 0; } return a.place; } }
        let place = made_static(kind, key, size); agains.push(Again { owner as i32, place, key, round }); return place;
    }
    return made_static(kind, key, size);
}
fn made_static(kind: u8, key: i64, size: i64) -> i64 {
    if kind == P_GLOBAL && size >= 0x1000000 && (to_c || max_pages == 0 || max_pages >= 1024) { lock(); statics.push(Static { P_LARGE, key, size, 0 }); last_static = statics.len - 1; let place = PLACE + (last_static << 32) + PLACE_MIDDLE; unlock(); return place; }
    lock(); statics.push(Static { kind, key, size, image.len }); image.resize(image.len + size, 0); last_static = statics.len - 1; let place = PLACE + (last_static << 32) + PLACE_MIDDLE; unlock(); return place;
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
let O_SWITCH: u8 = 0x0e;      // a: which, b: first label in `op_args`, c: how many, imm: label for the others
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
struct Slot { kind: u8, now: i32 = -1, type_id: i32, gets: i32 = 0, born: i32 = 0, met: i32 = 0, bit: u8 = 0, above: bool = false, had: bool = false, relied: i32 = -1 }      // had: not null where a loop began that can change it, relied: the text that needs that, above: never below 0, as it only counts; bit: 1 + its bit in `given_all`, which is set while it is not null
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
    ops.clear(); op_args.clear(); slots.clear(); entries.clear(); known.clear(); known_log.clear(); limits.clear(); limit_of.clear(); nears.clear(); near_of.clear(); free_lengths.clear(); carried.clear(); slot_log.clear(); time_log.clear();
    if times.len == 0 { times.resize(ALIAS_FIELDS, 0); }
    if heads.len == 0 { heads.resize(BUCKETS, -1); }
    dead = false; given_all = -1; given_some = 0; watched.clear(); labels.clear(); open_labels.clear(); set_history.clear(); write_history.clear(); fixed_history.clear(); counting.clear(); depth = 0; last_write = 0; clock++; times[0] = clock;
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
    if code == O_CALL || code >= O_STORE && code <= 0x3e || code == O_COPY || code == O_FILL || code == O_LOOP { last_write = ops.len as i32; }
    ops.push(Op { code: code, kind: kind, a: a, b: b, c: c, imm: imm }); known.push(0); limit_of.push(-1); near_of.push(-1); return (ops.len - 1) as i32;
}
fn put_effect(code: u8, kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i32 = -1, imm: i64 = 0) -> i32 { if dead { return 0; } return put(code, kind, a, b, c, imm); }
// The newest operation that may write to memory. Loads behind it can still be made again.
var last_write: i32 = 0;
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
// What a value can be at most and at least. Comparisons tell more about it on
// the ways behind them: `limits` has that, the newest first.
struct Range { low: i64, high: i64 }
struct Limits { op: i32, before: i32, low: i64, high: i64 }
var limits: Limits[>..] = [];
var limit_of: i32[>..] = [];        // by operation: its newest limits, or -1
fn range(id: i32) -> Range { return range_in(id, 4); }
recursive fn range_in(id: i32, depth: i64) -> Range {
    var r = depth_range(id, depth); let f = limit_of[id];
    if f >= 0 { let k: const Limits& = limits[f]; if k.low > r.low { r.low = k.low; } if k.high < r.high { r.high = k.high; } }
    return r;
}
inline fn sum_fits(a: i64, b: i64) -> bool { let s = a + b; return ((a ^ s) & (b ^ s)) >= 0; }
recursive fn depth_range(id: i32, depth: i64) -> Range {
    let o = ops[id]; let c = o.code; let wide = o.kind == W64;
    let any = if wide { Range { -0x7fffffffffffffff - 1, 0x7fffffffffffffff } } else { Range { -0x80000000, 0x7fffffff } };
    if c == O_I32 || c == O_I64 { return if is_place(o.imm) { any } else { Range { o.imm, o.imm } }; }
    if c >= I_EQZ && c <= 0x66 { return Range { 0, 1 }; }
    if c >= O_LOAD && c < O_STORE {
        if c == 0x29 { return Range { if o.b == 1 { 0 } else { any.low }, if o.b == 1 { MOST_ELEMENTS } else { any.high } }; }      // b: the length of an array
        if c == 0x2d || c == 0x31 { return Range { 0, 255 }; } if c == 0x2f || c == 0x33 { return Range { 0, 65535 }; } if c == 0x35 { return Range { 0, 0xffffffff }; }
        if c == 0x2c || c == 0x30 { return Range { -128, 127 }; } if c == 0x2e || c == 0x32 { return Range { -32768, 32767 }; } return any;
    }
    if c == O_GET { return Range { if o.c == 1 { 0 } else { any.low }, any.high }; }       // c: a counter that starts at 0 or above
    if depth == 0 { return any; }
    if c == O_SELECT { let a = range_in(o.a, depth - 1); let b = range_in(o.b, depth - 1); return Range { min(a.low, b.low), max(a.high, b.high) }; }
    if c == L_EXTENDS { return range_in(o.a, depth - 1); }
    if c == L_EXTENDU { let a = range_in(o.a, depth - 1); return if a.low >= 0 { a } else { Range { 0, 0xffffffff } }; }
    if c == I_WRAP { let a = range_in(o.a, depth - 1); return if a.low >= any.low && a.high <= any.high { a } else { any }; }
    if c >= 0x79 && c <= 0x7b || c >= 0x67 && c <= 0x69 { return Range { 0, if wide { 64 } else { 32 } }; }
    let n = if wide { c - 0x12 } else { c }; if n < I_ADD || n > I_SHRU || n == I_DIVS + 1 { return any; }
    let b = range_in(o.b, depth - 1); if n >= I_SHL && (b.low != b.high || b.low < 0 || b.low >= (if wide { 64 } else { 32 })) { return any; }
    let a = range_in(o.a, depth - 1);
    var r = any;
    if n == I_ADD { if !sum_fits(a.low, b.low) || !sum_fits(a.high, b.high) { return any; } r = Range { a.low + b.low, a.high + b.high }; }
    if n == I_SUB { if b.low == any.low || !sum_fits(a.low, -b.high) || !sum_fits(a.high, -b.low) { return any; } r = Range { a.low - b.high, a.high - b.low }; }
    if n == I_AND { if a.low < 0 && b.low < 0 { return any; } return Range { 0, if a.low < 0 { b.high } else if b.low < 0 { a.high } else { min(a.high, b.high) } }; }
    if n == I_OR || n == I_XOR { if a.low < 0 || b.low < 0 { return any; } var most = max(a.high, b.high); for s in [1, 2, 4, 8, 16, 32] { most |= most >> s; } return Range { 0, most }; }
    if n == I_SHRS { return Range { a.low >> b.low, a.high >> b.low }; }
    if n == I_SHRU { if a.low >= 0 { return Range { a.low >> b.low, a.high >> b.low }; } return if b.low == 0 { any } else if wide { Range { 0, 0x7fffffffffffffff >> b.low - 1 } } else { Range { 0, 0xffffffff >> b.low } }; }
    if n == I_REMS || n == I_REMS + 1 { if b.low <= 0 || n != I_REMS && a.low < 0 { return any; } return Range { if a.low < 0 { 1 - b.high } else { 0 }, if a.low < 0 { b.high - 1 } else { min(a.high, b.high - 1) } }; }
    if a.low < 0 { return any; }
    if n == I_DIVS { return if b.low <= 0 { any } else { Range { a.low / b.high, a.high / b.low } }; }
    if n == I_SHL { if a.high > any.high >> b.low { return any; } return Range { a.low << b.low, a.high << b.low }; }
    if n == I_MUL { if b.low < 0 || b.high > 0 && a.high > any.high / b.high { return any; } return Range { a.low * b.low, a.high * b.high }; }
    return if r.low < any.low || r.high > any.high { any } else { r };
}
let MOST_ELEMENTS: i64 = 1 << 48;
// What comparisons tell about two values: x + c is not above y + k. `near_of`
// has the newest of these for each x.
struct Near { x: i32, before: i32, y: i32, c: i64, k: i64, kept: i32 = 0 }
// In a `checkfree` function also holds from one time of a loop to the next what was known of two
// lengths before the loop, if it is known again where the loop ends. `relied`: something needed it.
struct FreeLength { id: i32, address: i32, offset: i64, alias: i32 }
struct KeptOrder { loop_label: i32, x: FreeLength, y: FreeLength, relied: bool = false, lost: bool = false }
var free_lengths: FreeLength[>..] = [];
var carried: KeptOrder[>..] = [];
var nears: Near[>..] = [];
var near_of: i32[>..] = [];
struct Sum { x: i32, c: i64 }
fn sum_of(id: i32) -> Sum { let o = ops[id]; if (o.code == L_ADD || o.code == I_ADD) && is_const(o.b) && !is_place(const_value(o.b)) { return Sum { o.a, const_value(o.b) }; } return Sum { id, 0 }; }
// Whether x + c is that number, without going around at the end.
fn holds(x: i32, c: i64) -> bool {
    if c == 0 { return true; } let r = range(x); let most = if ops[x].kind == W64 { 0x7fffffffffffffff } else { 0x7fffffff };
    return if c > 0 { c <= most && r.high <= most - c } else { c >= -most && r.low >= -most - c };
}
// a < b, or a <= b if `or_equal`, is true from here on.
fn note_order(a: i32, b: i32, or_equal: bool) {
    if is_const(a) || is_const(b) { return; } let s = sum_of(a); let t = sum_of(b); if s.x == t.x || s.c != s.c << 24 >> 24 || t.c != t.c << 24 >> 24 { return; }
    nears.push(Near { s.x, near_of[s.x], t.x, if or_equal { s.c } else { s.c + 1 }, t.c }); near_of[s.x] = nears.len as i32 - 1;
}
fn in_order(a: i32, b: i32, or_equal: bool) -> bool { let s = sum_of(a); let t = sum_of(b); return ordered_by(s, t, s.c - t.c + (if or_equal { 0 } else { 1 }), free_depth > 0); }
recursive fn ordered_by(s: Sum, t: Sum, more: i64, further: bool) -> bool {
    if s.x == t.x { return more <= 0 && holds(s.x, s.c) && holds(t.x, t.c); }
    var i = near_of[s.x]; while i >= 0 { let n: const Near& = nears[i]; if n.y == t.x && n.c - n.k >= more && holds(s.x, n.c) && holds(t.x, n.k) { if n.kept > 0 { rely_on(n.kept - 1); } return holds(s.x, s.c) && holds(t.x, t.c); } if further && holds(s.x, n.c) && holds(n.y, n.k) && ordered_by(Sum { n.y, 0 }, t, more - (n.c - n.k), false) { if n.kept > 0 { rely_on(n.kept - 1); } return holds(s.x, s.c); } i = n.before; }
    return false;
}
fn not_negative(id: i32) -> bool { return range(id).low >= 0; }
// From here on `id` is not below `low` and not above `high`.
recursive fn narrow(id: i32, low: i64, high: i64) {
    if is_const(id) { return; } let r = range(id); if low <= r.low && high >= r.high || max(low, r.low) > min(high, r.high) { return; }
    let least = max(low, r.low); let most = min(high, r.high); limits.push(Limits { id, limit_of[id], least, most }); limit_of[id] = limits.len as i32 - 1;
    let s = sum_of(id); if s.x != id && sum_fits(least, -s.c) && sum_fits(most, -s.c) { let any = if ops[id].kind == W64 { 0x7fffffffffffffff } else { 0x7fffffff }; if least - s.c >= -any && most - s.c <= any { narrow(s.x, least - s.c, most - s.c); } }
}
fn learn_ranges(code: u8, a: i32, b: i32, truth: bool) {
    let x = range(a); let y = range(b); let equal = code == I_EQ || code == L_EQ;
    if equal || code == I_NE || code == L_NE { if equal == truth { narrow(a, y.low, y.high); narrow(b, x.low, x.high); } return; }
    if code == I_LTU || code == L_LTU {
        // Without a sign, what is negative is above all the others.
        if truth { if y.low < 0 { return; } narrow(a, 0, y.high - 1); if x.low >= 0 { narrow(b, x.low + 1, y.high); } note_order(a, b, false); return; }
        if x.low < 0 { return; } narrow(b, 0, x.high); narrow(a, max(y.low, 0), x.high); note_order(b, a, true); return;
    }
    if code != I_LTS && code != L_LTS { return; } if truth { note_order(a, b, false); } else { note_order(b, a, true); }
    if truth { if y.high > x.low { narrow(a, x.low, y.high - 1); narrow(b, x.low + 1, y.high); } } else { narrow(a, y.low, x.high); narrow(b, y.low, x.high); }
}
// What the ranges say about a comparison: 1 false, 2 true, 0 nothing.
fn decided(code: u8, a: i32, b: i32) -> i64 {
    if code == I_EQ || code == L_EQ || code == I_NE || code == L_NE { let x = range(a); let y = range(b); if x.high >= y.low && y.high >= x.low { return 0; } return if code == I_EQ || code == L_EQ { 1 } else { 2 }; }
    let unsigned = code == I_LTU || code == L_LTU; if !unsigned && code != I_LTS && code != L_LTS { return 0; }
    let x = range(a); let y = range(b); if unsigned { if x.low >= 0 && in_order(a, b, false) { return 2; } if y.low >= 0 && in_order(b, a, true) { return 1; } if x.low < 0 || y.low < 0 { return 0; } }
    if x.high < y.low { return 2; } if x.low >= y.high { return 1; } return if unsigned { 0 } else if in_order(a, b, false) { 2 } else if in_order(b, a, true) { 1 } else { 0 };
}
// What is known of a comparison, without making it.
fn find_known(code: u8, a: i32, b: i32) -> i64 {
    let i = same_op(heads[hash_of(code, a, b, 0)], code, a, b, -1, 0); return if i >= 0 { known[i] } else { 0 };
}

extern fn f64_from(bits: u64) -> f64 = "gs_f64_from_bits";
// Both kinds keep the bits of 64.
fn float_from(o: Op) -> f64 { return f64_from(o.imm as! u64); }
fn is_float_const(id: i32) -> bool { return ops[id].code == O_F32 || ops[id].code == O_F64 && ops[id].kind == WF64; }
recursive fn unary(code: u8, a: i32) -> i32 {
    let x = a; let o = ops[x];
    if (code == 0x8c || code == 0x9a) && is_float_const(a) { return pure(o.code, o.kind, -1, -1, -1, o.imm ^ (-9223372036854775807 - 1)); }
    if code == 0xb6 && o.code == O_F64 && o.kind == WF64 { return pure(O_F32, WF32, -1, -1, -1, float_text::bits_of(float_from(o) as f32) as! i64); }
    if code == 0xbb && o.code == O_F32 { return pure(O_F64, WF64, -1, -1, -1, o.imm); }
    if o.code == O_I32 || o.code == O_I64 {
        let v = o.imm;
        if code == I_EQZ || code == L_EQZ { return const32((v == 0) as i64); }
        if is_place(v) { return pure(code, result_kind(code), a); }
        if code == I_WRAP { return const32(v); }
        if code == L_EXTENDS { return const64(v); } if code == L_EXTENDU { return const64(v & 0xffffffff); }
        if code == I_EXTEND8 { return const32(v << 56 >> 56); } if code == I_EXTEND16 { return const32(v << 48 >> 48); }
        if code == L_EXTEND32 { return const64(v << 32 >> 32); }
        if code == 0xb7 || code == 0xb9 || code == 0xba && v >= 0 { return pure(O_F64, WF64, -1, -1, -1, float_text::bits_of(v) as! i64); }
        if code == 0xb2 || code == 0xb4 || code == 0xb5 && v >= 0 { return pure(O_F32, WF32, -1, -1, -1, float_text::bits_of(v as f32) as! i64); }
    }
    if code == L_EQZ && known[x] == 2 { return const32(0); }
    if code == L_EQZ || code == I_EQZ && !is_truth(x) { let r = range(x); if r.low > 0 || r.high < 0 { return const32(0); } }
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
    if code >= S_EQ && code <= 0x66 && is_float_const(a) && is_float_const(b) {
        let x = float_from(ops[a]); let y = float_from(ops[b]); let op = if code >= D_EQ { code - D_EQ } else { code - S_EQ };
        return const32((if op == 0 { x == y } else if op == 1 { x != y } else if op == 2 { x < y } else if op == 3 { x > y } else if op == 4 { x <= y } else { x >= y }) as i64);
    }
    if (code >= 0xa0 && code <= 0xa3 || code >= 0x92 && code <= 0x95) && is_float_const(a) && is_float_const(b) {
        let x = float_from(ops[a]); let y = float_from(ops[b]); let op = if kind == WF64 { code - 0xa0 } else { code - 0x92 };
        let v = if op == 0 { x + y } else if op == 1 { x - y } else if op == 2 { x * y } else { x / y };
        if v == v { return pure(if kind == WF64 { O_F64 } else { O_F32 }, kind, -1, -1, -1, float_text::bits_of(if kind == WF64 { v } else { v as f32 as f64 }) as! i64); }
    }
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
    if code == L_SUB || code == I_SUB {
        // (x + y) - x, and the distance of two places that are counted from the same one.
        let p = ops[a]; let q = ops[b]; if p.code == code - 1 { if p.a == b { return p.b; } if p.b == b { return p.a; } if q.code == code - 1 && p.a == q.a { return binary(code, p.b, q.b); } }
    }
    if is_const(b) {
        let v = const_value(b); let o = ops[a];
        if v == 0 {
            if code == I_ADD || code == L_ADD || code == I_SUB || code == L_SUB || code >= I_OR && code <= I_SHRU || code >= L_OR && code <= L_SHRU { return a; }
            if code == I_MUL || code == L_MUL || code == I_AND || code == L_AND { return b; }
            if code == L_EQ { return unary(L_EQZ, a); } if code == L_NE { return lnot(unary(L_EQZ, a)); } if code == I_EQ { return unary(I_EQZ, a); }
            if code == I_NE && is_truth(a) { return a; }
            if code == I_LTU || code == L_LTU { return const32(0); }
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
        let d = decided(code, a, b); if d != 0 { return const32(d - 1); }
        return pure(code, W32, a, b);
    }
    if code == I_OR || code == L_OR { let whole = join_loads(code, a, b); if whole >= 0 { return whole; } }
    return pure(code, kind, a, b);
}
fn lnot(a: i32) -> i32 { return unary(I_EQZ, a); }
fn add64(a: i32, v: i64) -> i32 { return if v == 0 { a } else { binary(L_ADD, a, const64(v)) }; }
// `low <= x && x <= high` with known numbers is one comparison: x - low is not above high - low.
struct Bound { x: i32 = -1, v: i64 = 0, code: u8 = 0, low: bool = false }
fn bound_of(c: i32) -> Bound {
    var o = ops[c]; var right = true; if o.code == I_EQZ { right = false; o = ops[o.a]; } if o.code != I_LTS && o.code != I_LTU && o.code != L_LTS && o.code != L_LTU { return Bound {}; }
    if is_const(o.b) && !is_const(o.a) { let v = const_value(o.b); return Bound { o.a, if right { v - 1 } else { v }, o.code, !right }; }
    if is_const(o.a) && !is_const(o.b) { let v = const_value(o.a); return Bound { o.b, if right { v + 1 } else { v }, o.code, right }; } return Bound {};
}
fn in_range(c: i32, d: i32) -> i32 {
    let one = bound_of(c); let two = bound_of(d); if one.x < 0 || one.x != two.x || one.code != two.code || one.low == two.low { return -1; }
    let low = if one.low { one.v } else { two.v }; let high = if one.low { two.v } else { one.v }; if low < 0 || high < low || high >= 0x7fffffff { return -1; }
    return if one.code == L_LTS || one.code == L_LTU { binary(L_LTU, binary(L_SUB, one.x, const64(low)), const64(high - low + 1)) } else { binary(I_LTU, binary(I_SUB, one.x, const32(low)), const32(high - low + 1)) };
}
fn choose(c: i32, a: i32, b: i32) -> i32 {
    if is_const(c) { return if const_value(c) != 0 { a } else { b }; }
    if a == b { return a; }
    if ops[a].kind == W32 && is_truth(c) && is_truth(a) && is_truth(b) {
        if is_value(b, 0) { let r = in_range(c, a); return if r >= 0 { r } else { binary(I_AND, c, a) }; }
        if is_value(a, 1) { let r = in_range(lnot(c), lnot(b)); return if r >= 0 { lnot(r) } else { binary(I_OR, c, b) }; }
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
    if o.code == L_EQZ { if truth { narrow(o.a, 0, 0); } else if range(o.a).low == 0 { narrow(o.a, 1, 0x7fffffffffffffff); } }
    if o.code > I_EQZ && o.code <= 0x5a && o.code != L_EQZ { learn_ranges(o.code, o.a, o.b, truth); }
    if o.code == O_SELECT && truth && is_value(o.b, 0) { learn(o.c, true); learn(o.a, true); }
    if o.code == O_SELECT && !truth && is_value(o.a, 1) { learn(o.c, false); learn(o.b, false); }
    if o.code == I_AND && truth && is_truth(o.a) && is_truth(o.b) { learn(o.a, true); learn(o.b, true); }
    if o.code == I_OR && !truth { if is_truth(o.a) && is_truth(o.b) { learn(o.a, false); learn(o.b, false); } }
}
var counting: i32[>..] = [];        // variables that became `above`
struct Mark { ops: i64, entries: i64, held: i64, known: i64, limits: i64, nears: i64, slots: i64, times: i64, sets: i64, writes: i64, fixed: i64, counting: i64 }
fn state() -> Mark { return Mark { ops: ops.len, entries: entries.len, held: held.len, known: known_log.len, limits: limits.len, nears: nears.len, slots: slot_log.len, times: time_log.len, sets: set_history.len, writes: write_history.len, fixed: fixed_history.len, counting: counting.len }; }
// Every assignment and every write to memory so far, also on ways that are done.
var set_history: i32[>..] = [];
var write_history: i32[>..] = [];
struct Fixed { address: i32, offset: i64, code: u8 }
var fixed_history: Fixed[>..] = [];   // where the places of arrays are, in the frame
// Back to what was known at the mark. Where ways meet, what any of them
// changed since then is not known.
fn restore(m: Mark, meets: bool) {
    while counting.len > m.counting { let s = counting.pop(); slots[s].above = false; }
    forget_from(m.entries); forget_held(m.held);
    while known_log.len > m.known { let k = known_log.pop(); known[k] = 0; }
    while limits.len > m.limits { let f = limits.pop(); limit_of[f.op] = f.before; }
    while nears.len > m.nears { let n = nears.pop(); near_of[n.x] = n.before; }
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
    put(O_SET, 0, value, -1, -1, slot); if slots[slot].above && !not_negative(value) { let o = ops[value]; if o.code != L_ADD || !is_const(o.b) || const_value(o.b) < 0 || const_value(o.b) > 4096 || !not_negative(o.a) { slots[slot].above = false; } }
    set_history.push(slot as i32); slot_now(slot, value); slots[slot].had = false;
    if slots[slot].bit > 0 { let bit = 1 << slots[slot].bit - 1; if known[value] == 2 || is_const(value) && const_value(value) != 0 { given_all |= bit; } else { given_all &= ~bit; } }
}
fn get_slot(slot: i64) -> i32 {
    let s = slots[slot]; if s.now >= 0 { if s.bit > 0 && (given_all >> s.bit - 1 & 1) != 0 { there(s.now); } return s.now; }
    let id = put(O_GET, s.kind, -1, -1, if s.above { 1 } else { -1 }, slot); slots[slot].gets++;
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
// Moves a constant part of an address into the offset. Wasm adds that one without
// going around, so what is left must not be below 0, as the distance to `self` is.
fn split_address(address: i32&, offset: i64&) {
    let o = ops[address]; if o.code != L_ADD || !is_const(o.b) { return; }
    if is_place(const_value(o.b)) { if !is_place(offset) && statics[place_number(const_value(o.b))].kind != P_ARRAY && offset < PLACE_MIDDLE && range(o.a).low >= 0 { offset += const_value(o.b); address = o.a; } return; }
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
    let id = load(address, offset, TY_I64, alias); if ops[id].code == 0x29 { ops[id].b = 1; } if free_depth > 0 && !dead { free_lengths.push(FreeLength { id, address, offset, alias }); } return id;
}
fn rely_on(k: i64) { carried[k].relied = true; if carried[k].lost { not_free(); } }
fn not_free() { note_quiet(X_BOUND, 0); trace[trace_len - 1].b = free_depth; }
// What is known of any two lengths: y is not above x.
fn keep_lengths() -> i64 {
    let first = carried.len; if free_depth == 0 || dead { return first; }
    for k in nears.len { let n = nears[k]; for x in free_lengths { if x.id != n.x && x.id != n.y { continue; } for y in free_lengths { if x.id == n.x && y.id == n.y || x.id == n.y && y.id == n.x { carry(first, x, y); } } } }
    return first;
}
fn carry(first: i64, x: FreeLength, y: FreeLength) {
    if x.id == y.id || !in_order(y.id, x.id, true) { return; } for k in first..carried.len { let c = carried[k]; if c.x.id == x.id && c.y.id == y.id { return; } } carried.push(KeptOrder { -1, x, y });
}
fn length_now(l: FreeLength) -> i32 { return load_length(l.address, l.offset, l.alias); }
fn keep_through(first: i64, label: i32) {
    for k in first..carried.len {
        let c = carried[k]; carried[k].loop_label = label; let x = length_now(c.x); let y = length_now(c.y); if x == y || in_order(y, x, true) { continue; }
        let s = sum_of(y); let t = sum_of(x); nears.push(Near { s.x, near_of[s.x], t.x, s.c, t.c, (k + 1) as i32 }); near_of[s.x] = nears.len as i32 - 1;
    }
}
fn check_kept(label: i32) {
    if dead { return; } for k in 0..carried.len { let c = carried[k]; if c.loop_label == label && !in_order(length_now(c.y), length_now(c.x), true) { carried[k].lost = true; if c.relied { not_free(); } } }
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
    if filling && (depth == 0 || alias == ALIAS_FIXED) && is_const(address) && in_image(const_value(address) + offset) && c >= O_I32 && c <= O_F64 {
        let to = image_at(const_value(address) + offset); if c == O_I64 && is_place(ops[value].imm) { let n = place_number(const_value(address)); inners.push(Inner { to, statics[n].inner }); statics[n].inner = inners.len - 1; }
        write_bytes_at(image[..], to, if c == O_F32 { f32_bits(ops[value].imm) } else { ops[value].imm }, if t < TY_FIRST { plain_size(t) } else { types[t].size });
    } else { put(store_code(t), 0, address, value, -1, offset); join_stores(); }
    if detached { return; }
    if alias == ALIAS_FIXED { remember(address, offset, 0, load_code(t), value); fixed_history.push(Fixed { address, offset, load_code(t) }); return; }
    if alias >= times.len { times.resize(alias + 64, 0); }
    clock++; written(alias); written(ALIAS_ANY + plain_class(t)); if is_count(alias) { written(alias - 15 + TY_I64); }
    remember(address, offset, memory_time(alias, t), load_code(t), value);
}
fn written(alias: i32) { write_history.push(alias); time_log.push(SlotChange { alias, times[alias] }); times[alias] = clock; }
fn forget_memory() { clock++; written(0); }

// ---- numbers written and read in pieces ----------------------------------------

// The bytes of a number the other way around. wtime knows these forms.
fn swapped(x: i32, wide: bool) -> i32 {
    let before = swap_of(x, wide); if before >= 0 { return before; }
    if wide { return binary(L_ROTR, swap_parts(swap_parts(x, 0xff00ff00ff00ff, 8), 0xffff0000ffff, 16), const64(32)); }
    return binary(I_OR, binary(I_ROTR, binary(I_AND, x, const32(0xff00ff)), const32(8)), binary(I_ROTR - 1, binary(I_AND, x, const32(0xff00ff00)), const32(8)));
}
fn swap_parts(x: i32, mask: i64, by: i64) -> i32 { return binary(L_OR, binary(L_SHL, binary(L_AND, x, const64(mask)), const64(by)), binary(L_AND, binary(L_SHRU, x, const64(by)), const64(mask))); }
// What was swapped to get this, or -1.
fn swap_of(id: i32, wide: bool) -> i32 {
    var o = ops[id]; if wide { if o.code != L_ROTR || !is_value(o.b, 32) { return -1; } o = ops[o.a]; }
    if o.code != (if wide { L_OR } else { I_OR }) { return -1; } o = ops[o.a]; if o.code != (if wide { L_SHL } else { I_ROTR }) || !is_value(o.b, if wide { 16 } else { 8 }) { return -1; }
    o = ops[o.a]; if o.code != (if wide { L_AND } else { I_AND }) || !is_value(o.b, if wide { 0xffff0000ffff } else { 0xff00ff }) { return -1; }
    if !wide { return o.a; } o = ops[o.a]; if o.code != L_OR { return -1; } o = ops[o.a]; if o.code != L_SHL || !is_value(o.b, 8) { return -1; }
    o = ops[o.a]; return if o.code == L_AND && is_value(o.b, 0xff00ff00ff00ff) { o.a } else { -1 };
}
// Where the bytes of a number come from, the lowest first, if it is put
// together from loads that are next to each other.
struct Pieces { address: i32 = -1, time: i32 = 0, offsets: i64[8] = [0; 8], have: i64 = 0 }
recursive fn collect_pieces(to: Pieces&, id: i32, shift: i64, depth: i64) -> bool {
    let o = ops[id]; if depth == 0 || shift < 0 || shift > 56 || (shift & 7) != 0 { return false; }
    if o.code == L_SHL || o.code == I_SHL { return is_const(o.b) && (o.code == L_SHL || ops[o.a].code == 0x2d && const_value(o.b) <= 24 || ops[o.a].code == 0x2f && const_value(o.b) <= 16) && collect_pieces(to, o.a, shift + const_value(o.b), depth - 1); }
    if o.code == L_EXTENDU { return collect_pieces(to, o.a, shift, depth - 1); }
    var from = o; var turned = false;
    if o.code == I_OR { let before = swap_of(id, false); if before >= 0 { from = ops[before]; turned = true; if from.code != 0x28 { return false; } } }
    if from.code == I_OR || from.code == L_OR { return collect_pieces(to, o.b, shift, depth - 1) && collect_pieces(to, o.a, shift, depth - 1); }
    let size = if from.code == 0x2d { 1 } else if from.code == 0x2f { 2 } else if from.code == 0x28 { 4 } else { return false; };
    if (if turned { swap_of(id, false) } else { id }) < last_write || shift / 8 + size > 8 { return false; } if to.address < 0 { to.address = from.a; to.time = from.c; } if to.address != from.a || to.time != from.c { return false; }
    for i in size { let at = shift / 8 + i; if (to.have >> at & 1) != 0 { return false; } to.have |= 1 << at; to.offsets[at] = from.imm + (if turned { size - 1 - i } else { i }); }
    return true;
}
fn join_loads(code: u8, a: i32, b: i32) -> i32 {
    var p = Pieces {}; if !collect_pieces(p, b, 0, 12) || !collect_pieces(p, a, 0, 12) { return -1; }
    let size = if p.have == 3 { 2 } else if p.have == 15 { 4 } else if p.have == 255 && code == L_OR { 8 } else { return -1; };
    let up = p.offsets[1] == p.offsets[0] + 1; if !up && size == 2 { return -1; }
    for i in size { if p.offsets[i] != p.offsets[0] + (if up { i } else { -i }) { return -1; } }
    let load: u8 = if size == 2 { 0x2f } else if size == 4 { 0x28 } else { 0x29 }; let offset = if up { p.offsets[0] } else { p.offsets[size - 1] };
    var r = held_value(p.address, offset, p.time, load); if r < 0 { r = put(load, if size == 8 { W64 } else { W32 }, p.address, -1, p.time, offset); remember(p.address, offset, p.time, load, r); }
    if !up { r = swapped(r, size == 8); } return if code == L_OR && size < 8 { unary(L_EXTENDU, r) } else { r };
}
// Which bits of which number a stored value is: those from `shift` on.
struct Cut { x: i32, shift: i64 }
fn part_of(value: i32, size: i64) -> Cut {
    var id: i32 = value; var shift: i64 = 0; var o = ops[id];
    if size == 1 && o.code == I_AND && is_const(o.b) && (const_value(o.b) & 255) == 255 { id = o.a; o = ops[id]; }
    if o.code == I_SHRU && is_const(o.b) { shift += const_value(o.b); id = o.a; o = ops[id]; }
    if o.code == I_WRAP && shift + size * 8 <= 32 { id = o.a; o = ops[id]; if o.code == L_SHRU && is_const(o.b) { shift += const_value(o.b); id = o.a; } }
    return Cut { id, shift };
}
// Four bytes of one number that are written one after the other are written at
// once, and so are its two halves.
recursive fn join_stores() {
    let last = ops[ops.len - 1]; if last.code != 0x3a && last.code != 0x36 || is_const(last.b) { return; }
    let size = if last.code == 0x3a { 1 } else { 4 }; let count = if size == 1 { 4 } else { 2 };
    let swap = size == 4 && swap_of(last.b, false) >= 0; let end = part_of(if swap { swap_of(last.b, false) } else { last.b }, size); let step = size * 8;
    if (end.shift & 31) != 0 && (end.shift & 31) != (if size == 1 { 24 } else { 0 }) || size == 4 && ops[end.x].kind != W64 { return; }
    var at: i64[4] = [ops.len - 1; 4]; var n = 1; var i = ops.len - 2; var up = false;
    while n < count {
        if i < 0 || i < ops.len - 40 { return; } let o = ops[i]; if o.code == O_NOP || !is_effect(o.code) && !(o.code >= O_LOAD && o.code < O_STORE) { i--; continue; }
        if o.code != last.code || o.a != last.a || is_const(o.b) || o.imm != last.imm - n * size { return; }
        let turned = size == 4 && swap_of(o.b, false) >= 0; if turned != swap { return; } let p = part_of(if turned { swap_of(o.b, false) } else { o.b }, size); if p.x != end.x { return; }
        if n == 1 { up = p.shift < end.shift; } if p.shift != end.shift + (if up { -n } else { n }) * step { return; }
        at[n] = i; n++; i--;
    }
    if size == 4 && up == swap { return; }
    let low = if up { end.shift - (count - 1) * step } else { end.shift }; if low < 0 { return; } var x = end.x;
    if size == 1 { if ops[x].kind == W64 { x = unary(I_WRAP, binary(L_SHRU, x, const64(low))); } else if low != 0 { return; } } else if low != 0 { return; }
    for k in count { ops[at[k]] = Op { code: O_NOP }; }
    put(if size == 1 { 0x36 } else { 0x37 }, 0, last.a, if up { x } else { swapped(x, size == 4) }, -1, last.imm - (count - 1) * size); if size == 1 { join_stores(); }
}

// ---- control -----------------------------------------------------------------

// Variables that get their value later: which have one by now on every way here,
// and which can have one, a bit for each.
var given_all: i64 = -1; var given_some: i64 = 0;
struct Given { slot: i32, owner: i32 }
var watched: Given[>..] = [];        // the slots with a bit, and their variables
struct Label { all: i64 = -1, some: i64 = 0, op: i32, jumps: i64 = 0, exact: bool = true, condition: i32 = -1, when: bool = false, mark: Mark, first: i32 = 0, times: i32 = 0, around: i32 = -1, shape: u8 = 0 }     // first: where it opens in `trace`; the last three are for writing it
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
    if linear_used { var x = condition; var truth = when; while ops[x].code == I_EQZ { x = ops[x].a; truth = !truth; } if ops[x].code == L_EQZ { if truth { null_there = ops[x].a; } else { null_past = ops[x].a; } } }
    count_jump(l); given_all = before; note_jump(l, l == open_labels[open_labels.len - 1], true); if labels[l].jumps == 1 { labels[l].condition = condition; labels[l].when = when; }
    put(O_BR_IF, 0, c, -1, -1, l);
    learn(condition, !when);
}
// Goes to label `op_args[args + x]`, or to `rest` if x is not below `count`.
fn switch_to(x: i32, args: i64, count: i64, rest: i32, tested: bool) {
    if dead { return; } let inner = open_labels[open_labels.len - 1];
    for k in count { let l = op_args[args + k]; if l != rest && labels[l].jumps == 0 { count_jump(l); note_jump(l, l == inner, true); } }
    if !tested { count_jump(rest); } note_jump(rest, rest == inner, false); put(O_SWITCH, 0, x, args as i32, count as i32, rest); dead = true;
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
var free_depth: i32 = 0;           // how many `checkfree` functions are around
// That an index is in an array. What C makes says which index it was.
fn check_index(i: i32, len: i32, line: i64) { let condition = binary(L_LTU, i, len); if to_c { outside = i; outside_of = len; } check(condition, line, WHY_BOUNDS); outside = -1; outside_of = -1; }
var outside: i32 = -1; var outside_of: i32 = -1;
// What else C says about two numbers: how they were used, and their type.
var used_as: i64 = 0;
let USED_LESS: i64 = 5; let USED_SIGNED: i64 = 6; let USED_UNSIGNED: i64 = 7; let USED_F64: i64 = 8; let USED_F32: i64 = 9;     // 1 to 4: + - * /
fn check_numbers(condition: i32, line: i64, why: i64, how: i64, t: i32, a: i32, b: i32) {
    if to_c { outside = a; outside_of = b; used_as = (how | t as i64 << 4) << 48; } check(condition, line, why); outside = -1; outside_of = -1; used_as = 0;
}
fn check(condition: i32, given_line: i64, given: i64) {
    if dead { return; } var line = given_line; var why = given;
    // The prelude looks at no other indexes than those in the free runs of an array.
    if here == prelude_space && (why == WHY_BOUNDS || why == WHY_ASSERT) { why = WHY_BROKEN; line = 0; outside = -1; outside_of = -1; }
    if free_used && here != prelude_space && (why == WHY_BOUNDS || why == WHY_SLICE) && !(is_const(condition) && const_value(condition) != 0) { not_free(); }
    if is_const(condition) { if const_value(condition) == 0 { put(O_STOP, 0, -1, outside, outside_of, used_as | line << 8 | why); dead = true; } return; }
    put(O_CHECK, 0, condition, outside, outside_of, used_as | line << 8 | why);
    learn(condition, true);
}
fn is_effect(code: u8) -> bool { return code <= O_CALL && code != O_NOP || code == O_SET || code >= O_STORE && code <= 0x3e || code == O_CHECK || code == O_COPY || code == O_FILL || code == O_STOP; }
