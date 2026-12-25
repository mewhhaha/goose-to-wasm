// Removes the needless locals of a finished Wasm function body. The emitter
// writes each expression on its own, so many values pass through a local that
// is read once, copied, or never read. One walk forward moves such values to
// their reads, one backward drops sets without reads, and the rest are numbered
// again. Unknown instructions leave the body as it was.

import wasm;

let TY_MEM: i64 = 1;      // an expression reads memory
let TY_GLOB: i64 = 2;     // reads a global
let TY_TRAP: i64 = 4;     // may trap by itself, apart from loads
let TY_FIXED: i64 = 8;    // has to stay where it is

let TY_KEEP: u8 = 0;      // what becomes of an instruction: copied,
let TY_GONE: u8 = 1;      // left out,
let TY_LOCAL: u8 = 2;     // a local instruction `op` of `arg`,
let TY_SPLICE: u8 = 3;    // the instructions from..to, and then `op` of `arg` unless `op` is 0,
let TY_COPY: u8 = 4;      // or a copy of the instruction `from`

struct TidyIns { at: i32, arg: i32, from: i32 = -1, to: i32 = -1, skip: i32 = 0, last_use: i32 = -1, op: u16, rule: u16 = 0, act: u8 = 0, pure: bool = false }
// The instructions start..end compute a value, and nothing else unless `start`
// is negative.
struct TidyValue { mask: u64, start: i32, end: i32, flags: i32 }
// A local whose value could still be computed at its next read, or is a copy
// of the local `other` or of a short constant.
struct TidyPending { mask: u64, local: i32, start: i32, end: i32, set: i32, flags: i32, depth: i32, control: i32, other: i32 = -1, killed: i32 = 0, escape: i32 = -1, short: bool = false }
struct TidyFrame { kind: i64, plain: bool = false, dead: bool = false, branch: i64 = -1 }
// `start` and `end` are only known for loops.
struct TidyBlock { outer: i32, branch: i32 = -1, start: i32 = 0, end: i32 = 0, plain: bool = false, loops: bool = false, closed: bool = false }
// A value that a local gets. The first ones belong to the locals themselves:
// `before` is then the last value so far, and `last` the value that the loop
// `loop_id` reads from outside.
struct TidyDef { class: i32, at: i32 = -1, before: i32 = -1, frame: i32 = 0, name: i32 = -1, loop_id: i32 = -1, last: i32 = -1, kind: u8 = 0 }
struct TidyItem { kind: i32, a: i32 = 0, b: i32 = 0 }
struct TidyLocal {
    gets: i32 = 0, sets: i32 = 0, seen_gets: i32 = 0, seen_sets: i32 = 0, live: i32 = 0, pending: i32 = -1,
    first: i32 = -1, last: i32 = -1, loop_id: i32 = -1, slot: i32 = -1, kind: u8 = 0, entry: bool = false,
}
struct TidySlot { kind: u8 = 0, count: i32 = 0, index: i32 = -1, busy: i32 = -1 }
// Each growing array takes address space and system calls, so there are few.
root struct Tidy {
    ins: TidyIns[>..] = [], defs: TidyDef[>..] = [], locals: TidyLocal[>..] = [], blocks: TidyBlock[>..] = [],
    items: TidyItem[>..] = [], slots: TidySlot[>..] = [], fixups: CgFixup[>..] = [],
    count: i64 = 0, def_count: i64 = 0, item_count: i64 = 0,
    last_use: i64 = -1,    // of a local, and each names the one before
    params: i64 = 0, types: u8[256] = [0; 256],
    rules: u16[530] = [0; 530], ready: bool = false,
    stack: TidyValue[256] = [TidyValue { mask: 0, start: 0, end: 0, flags: 0 }; 256], depth: i64 = 0,
    pending: TidyPending[48] = [TidyPending { mask: 0, local: 0, start: 0, end: 0, set: 0, flags: 0, depth: 0, control: 0 }; 48], waiting: i64 = 0,
    frames: TidyFrame[128] = [TidyFrame { kind: 0 }; 128], level: i64 = 0,
    open: i32[128] = [0; 128], nest: i64 = 0, loop_stack: i32[128] = [0; 128], looped: i64 = 0,
    // What the pending values depend on, and perhaps more.
    any_flags: i64 = 0, any_mask: u64 = 0, any_killed: bool = false,
    // Counts the places where the code may go another way.
    control: i64 = 0,
    // The piece of old code that goes out next.
    cut_from: i64 = -1, cut_to: i64 = -1,
}

inline fn tidy_u(code: const u8[:], at: i64&) -> i64 {
    var byte = code[at] as i64; at++;
    if byte < 128 { return byte; }
    var value = byte & 127; var shift = 7;
    while at < code.len && shift < 64 {
        byte = code[at]; at++;
        value |= (byte & 127) << shift; shift += 7;
        if byte < 128 { break; }
    }
    return value;
}
inline fn tidy_skip(code: const u8[:], at: i64&) {
    while at < code.len && code[at] >= 128 { at++; }
    at++;
}
inline fn tidy_mem(code: const u8[:], at: i64&) {
    let flags = tidy_u(code, at);
    if (flags & 64) != 0 { tidy_skip(code, at); }
    tidy_skip(code, at);
}

// What an instruction does: how many operands it takes (two bits), whether it
// pushes a value, what that value depends on, what the instruction changes for
// others, the form of its immediates, and whether it needs code of its own.
let TY_PUSH: i64 = 4;
let TY_OWN: i64 = 0x8000;
let TY_RESTS: i64 = 0x3f8;   // what it reads and changes
let TF_NONE: i64 = 0;
let TF_LEB: i64 = 1;
let TF_LOCAL: i64 = 2;
let TF_MEMORY: i64 = 3;
let TF_LEB2: i64 = 4;
let TF_4: i64 = 5;
let TF_8: i64 = 6;
let TF_BLOCK: i64 = 7;
let TF_BRANCH: i64 = 8;
let TF_TABLE: i64 = 9;
let TF_PREFIX: i64 = 10;
let TF_16: i64 = 11;
let TF_1: i64 = 12;
let TF_MEMORY1: i64 = 13;
let TF_UNKNOWN: i64 = 14;
fn tidy_rule(op: i64) -> i64 {
    var form = TF_NONE;
    if op >= 0x20 && op <= 0x22 { form = TF_LOCAL; }
    else if op >= 0x28 && op <= 0x3e || op >= 0xfd00 && op <= 0xfd0b || op == 0xfd5c || op == 0xfd5d { form = TF_MEMORY; }
    else if op == 0x43 { form = TF_4; }
    else if op == 0x44 { form = TF_8; }
    else if op >= 0x02 && op <= 0x04 { form = TF_BLOCK; }
    else if op == 0x0c || op == 0x0d { form = TF_BRANCH; }
    else if op == 0x0e { form = TF_TABLE; }
    else if op == 0x41 || op == 0x42 || op == 0x10 || op == 0x12 || op >= 0x23 && op <= 0x26 || op == 0x3f || op == 0x40 || op == 0xd0 || op == 0xd2 { form = TF_LEB; }
    else if op == 0x11 || op == 0x13 || op == 0xfc08 || op == 0xfc0a || op == 0xfc0c || op == 0xfc0e { form = TF_LEB2; }
    else if op >= 0xfc09 && op <= 0xfc11 { form = TF_LEB; }
    else if op == 0xfc || op == 0xfd { form = TF_PREFIX; }
    else if op == 0xfd0c || op == 0xfd0d { form = TF_16; }
    else if op >= 0xfd15 && op <= 0xfd22 { form = TF_1; }
    else if op >= 0xfd54 && op <= 0xfd5b { form = TF_MEMORY1; }
    else if op < 0x100 && !(op <= 0x01 || op == 0x05 || op == 0x0b || op == 0x0f || op == 0x1a || op == 0x1b || op >= 0x45 && op <= 0xc4 || op == 0xd1) { form = TF_UNKNOWN; }

    var takes = -1; var push = true; var reads = 0; var changes = 0;
    if op >= 0x41 && op <= 0x44 || op == 0xd0 || op == 0xd2 || op == 0xfd0c { takes = 0; }
    else if op >= 0x28 && op <= 0x35 { takes = 1; reads = TY_MEM; changes = TY_TRAP; }
    else if op >= 0x36 && op <= 0x3e || op == 0xfd0b { takes = 2; push = false; changes = TY_MEM | TY_TRAP; }
    else if op >= 0x45 && op <= 0xc4 {
        takes = 2;
        if op == 0x45 || op == 0x50 || op >= 0x67 && op <= 0x69 || op >= 0x79 && op <= 0x7b || op >= 0x8b && op <= 0x91 ||
           op >= 0x99 && op <= 0x9f || op >= 0xa7 { takes = 1; }
        if op >= 0x6d && op <= 0x70 || op >= 0x7f && op <= 0x82 || op >= 0xa8 && op <= 0xab || op >= 0xae && op <= 0xb1 { reads = TY_TRAP; changes = TY_TRAP | TY_MEM; }
    }
    else if op == 0x01 { takes = 0; push = false; }
    else if op == 0x1a { takes = 1; push = false; }
    else if op == 0x1b || op == 0xfd52 { takes = 3; }
    else if op == 0x23 { takes = 0; reads = TY_GLOB; }
    else if op == 0x24 { takes = 1; push = false; changes = TY_GLOB | TY_TRAP | TY_MEM; }
    else if op == 0x3f { takes = 0; reads = TY_MEM; }
    else if op == 0xd1 || op >= 0xfc00 && op <= 0xfc07 || op == 0xfd4d || op == 0xfd53 { takes = 1; }
    else if op == 0xfd00 || op == 0xfd5c || op == 0xfd5d { takes = 1; reads = TY_MEM; changes = TY_TRAP; }
    else if op == 0xfd17 || op == 0xfd1a || op == 0xfd1c || op == 0xfd1e || op == 0xfd20 || op == 0xfd22 { takes = 2; }
    else if op >= 0xfd0f && op <= 0xfd22 { takes = 1; }
    else if op >= 0xfd23 && op <= 0xfd51 || op == 0xfd0d || op == 0xfd0e { takes = 2; }
    if takes < 0 { return TY_OWN | form << 10; }
    if push { takes |= TY_PUSH; }
    return takes | reads << 3 | changes << 7 | form << 10;
}
fn tidy_rules(t: Tidy&) {
    for op in 0..0x100 { t.rules[op] = tidy_rule(op) as u16; t.rules[0x100 + op] = tidy_rule(0xfd00 + op) as u16; }
    for op in 0..0x12 { t.rules[0x200 + op] = tidy_rule(0xfc00 + op) as u16; }
    t.ready = true;
}

recursive fn tidy_root(t: Tidy&, d: i64) -> i64 {
    var x = d;
    while t.defs[x].class != x {
        let up = t.defs[x].class as i64;
        t.defs[x].class = t.defs[up].class; x = up;
    }
    return x;
}
inline fn tidy_join(t: Tidy&, a: i64, b: i64) {
    let x = tidy_root(t, a); let y = tidy_root(t, b);
    if x < y { t.defs[y].class = x as i32; } else { t.defs[x].class = y as i32; }
}
// Whether every way to here from inside the block of a set, or from after it,
// passed the set. The end of a block belongs to the code around it for a set
// before the first branch there.
fn tidy_reaches(t: Tidy&, frame: i32&, at: i64) -> bool {
    while true {
        let f: const TidyBlock& = t.blocks[frame];
        if !f.closed { return true; }
        if !f.plain || f.branch >= 0 && f.branch < at { return false; }
        frame = f.outer;
    }
    return false;
}
fn tidy_open(t: Tidy&, kind: i64, i: i64) {
    var outer = -1; let b = t.blocks.len;
    if t.nest > 0 { outer = t.open[t.nest - 1]; }
    if kind == 0x03 { t.loop_stack[t.looped] = b as i32; t.looped += 1; }
    t.open[t.nest] = b as i32; t.nest += 1;
    t.blocks.push(TidyBlock { outer: outer as i32, start: i as i32, plain: kind == 0x02 || kind == 0x03, loops: kind == 0x03 });
}
fn tidy_close(t: Tidy&, kind: i64, i: i64) {
    t.nest -= 1;
    let b: TidyBlock& = t.blocks[t.open[t.nest]];
    b.closed = true;
    if b.loops { t.looped -= 1; b.end = i as i32; }
    if kind == 0x05 { tidy_open(t, 0x05, i); }
}
fn tidy_jump(t: Tidy&, kind: i64, depth: i64, i: i64) {
    var low = t.nest - 1 - depth; var high = low;
    if kind == 0x0e { low = 0; high = t.nest - 1; }
    // A branch to a loop goes to its start.
    for at in low..high + 1 { if at >= 0 { let b: TidyBlock& = t.blocks[t.open[at]]; if b.branch < 0 && !b.loops { b.branch = i as i32; } } }
}
fn tidy_blocks(t: Tidy&) {
    t.blocks.clear(); t.nest = 0; t.looped = 0;
    tidy_open(t, 0x02, 0);
}
// The outermost loop here that started after `at`, or -1.
inline fn tidy_loop_after(t: Tidy&, at: i64) -> i64 {
    var found = -1; var k = t.looped;
    while k > 0 {
        k--;
        let b = t.loop_stack[k] as i64;
        if t.blocks[b].start <= at { break; }
        found = b;
    }
    return found;
}

fn tidy_grow(t: Tidy&) {
    let size = max(t.ins.len * 2, 2048);
    while t.ins.len < size { t.ins.push(TidyIns { at: 0, arg: 0, op: 0 }); }
}
inline fn tidy_def(t: Tidy&, def: TidyDef) {
    if t.def_count < t.defs.len { t.defs[t.def_count] = def; } else { t.defs.push(def); }
    t.def_count += 1;
}
fn tidy_read(t: Tidy&, x: i64) -> i64 {
    let own: TidyDef& = t.defs[x];
    var d = own.before as i64;
    while true {
        let def: TidyDef& = t.defs[d];
        if tidy_reaches(t, def.frame, def.at) { break; }
        let before = def.before as i64;
        tidy_join(t, d, before); d = before;
    }
    own.before = d as i32;
    if t.looped > 0 {
        let loop_id = tidy_loop_after(t, t.defs[d].at);
        if loop_id >= 0 && (own.loop_id < 0 || t.blocks[own.loop_id].closed) { own.loop_id = loop_id as i32; own.last = d as i32; }
    }
    return d;
}
fn tidy_write(t: Tidy&, x: i64, i: i64) -> i64 {
    let d = t.def_count; let before = t.defs[x].before;
    tidy_def(t, TidyDef { class: d as i32, at: i as i32, before: before, frame: t.open[t.nest - 1], kind: t.defs[x].kind });
    let own: TidyDef& = t.defs[x];
    own.before = d as i32;
    if own.loop_id >= 0 && !t.blocks[own.loop_id].closed { tidy_join(t, d, own.last); }
    return d;
}

// Splits the code into instructions. `op` is the opcode, with 0xfc00 or 0xfd00
// added for the prefixed ones. Also gives each value of a local a name of its
// own, as long as no read can see more than one of them.
fn tidy_decode(t: Tidy&, code: const u8[:], start: i64) -> bool {
    tidy_blocks(t);
    if t.ins.len == 0 { tidy_grow(t); }
    var ins = t.ins[..];
    let count = t.def_count; var at = start; var i = 0; var last_use = -1;
    while at < code.len {
        if i + 1 >= ins.len { tidy_grow(t); ins = t.ins[..]; }
        let begin = at; var op = code[at] as i64; at++;
        var rule = t.rules[op] as i64;
        var form = rule >> 10 & 31;
        if form == TF_LOCAL {
            var arg = tidy_u(code, at);
            if arg >= count { return false; }
            if op == 0x20 { arg = tidy_read(t, arg); } else { arg = tidy_write(t, arg, i); }
            ins[i] = TidyIns { at: begin as i32, arg: arg as i32, last_use: last_use as i32, op: op as u16, rule: rule as u16, act: TY_LOCAL };
            last_use = i; i++; continue;
        }
        var arg: i64 = 0;
        if form == TF_PREFIX {
            let x = tidy_u(code, at);
            if op == 0xfc { if x > 0x11 { return false; } rule = t.rules[0x200 + x]; }
            else if x < 0x100 { rule = t.rules[0x100 + x]; }
            else { rule = TY_OWN; }
            op = (op << 8) + x; form = rule >> 10 & 31;
        }
        if form == TF_NONE {
            if (op == 0x05 || op == 0x0b) && t.nest > 1 { tidy_close(t, op, i); }
        } else if form == TF_LEB { tidy_skip(code, at);
        } else if form == TF_MEMORY { tidy_mem(code, at);
        } else if form == TF_BLOCK {
            arg = code[at]; tidy_skip(code, at);
            if t.nest >= 127 { return false; }
            tidy_open(t, op, i);
        } else if form == TF_BRANCH { arg = tidy_u(code, at); tidy_jump(t, op, arg, i);
        } else if form == TF_LEB2 { tidy_skip(code, at); tidy_skip(code, at);
        } else if form == TF_4 { at += 4;
        } else if form == TF_8 { at += 8;
        } else if form == TF_16 { at += 16;
        } else if form == TF_1 { at++;
        } else if form == TF_MEMORY1 { tidy_mem(code, at); at++;
        } else if form == TF_TABLE {
            let n = tidy_u(code, at);
            for _ in 0..n + 1 { tidy_skip(code, at); }
            tidy_jump(t, op, 0, i);
        } else { return false; }
        if rule < TY_OWN && i > 0 {
            // An operation joins the one that computes its operand, a constant the
            // operation that uses it.
            var last = i - 1; let shape = rule & 7; var joins = shape == (TY_PUSH | 1);
            if shape == (TY_PUSH | 2) && ins[last].op >= 0x41 && ins[last].op <= 0x44 {
                joins = last > 0 && ins[last - 1].rule < TY_OWN && (ins[last - 1].rule & 7) > TY_PUSH;
                if joins { i--; last--; }
                else { ins[last].op = op as u16; ins[last].rule = (rule - 1) as u16; continue; }
            }
            if joins && ins[last].rule < TY_OWN && (ins[last].rule & 7) > TY_PUSH { ins[last].rule |= (rule & TY_RESTS) as u16; continue; }
        }
        ins[i] = TidyIns { at: begin as i32, arg: arg as i32, op: op as u16, rule: rule as u16 }; i++;
    }
    ins[i] = TidyIns { at: at as i32, arg: 0, op: 0 };
    t.count = i + 1; t.last_use = last_use;
    return at == code.len;
}
// A name that includes one of the first `declared` values, which the locals start
// with, may be read before it is set.
fn tidy_name(t: Tidy&, declared: i64) {
    t.locals.clear();
    for x in 0..t.params { t.locals.push(TidyLocal { first: 0, kind: t.types[x], entry: true }); t.defs[x].name = x as i32; }
    var use = t.last_use;
    while use >= 0 {
        let ins: TidyIns& = t.ins[use];
        let d = tidy_root(t, ins.arg); let def: TidyDef& = t.defs[d];
        if def.name < 0 {
            def.name = t.locals.len as i32;
            let entry = d < declared;
            t.locals.push(TidyLocal { first: if entry { 0 } else { -1 }, kind: def.kind, entry: entry });
        }
        let x = def.name; let name: TidyLocal& = t.locals[x];
        if ins.op == 0x20 { name.gets += 1; name.live += 1; } else { name.sets += 1; }
        ins.arg = x; use = ins.last_use;
    }
}

inline fn tidy_bit(local: i64) -> u64 { return (1 as u64) << ((local & 63) as u64); }
inline fn tidy_pop(t: Tidy&) -> TidyValue {
    if t.depth == 0 { return TidyValue { mask: 0, start: -1, end: -1, flags: TY_FIXED as i32 }; }
    t.depth -= 1;
    return t.stack[t.depth];
}
// Values that don't fit are forgotten, like those from before a branch.
inline fn tidy_push(t: Tidy&, start: i64, end: i64, flags: i64, mask: u64) {
    if t.depth == t.stack.len { t.depth = 0; }
    let v: TidyValue& = t.stack[t.depth];
    v.mask = mask; v.start = start as i32; v.end = end as i32; v.flags = flags as i32;
    t.depth += 1;
}

// Takes the operands of an instruction that only computes, and pushes its value.
fn tidy_compute(t: Tidy&, i: i64, count: i64, extra: i64) {
    if t.depth < count {
        t.depth = 0;
        tidy_push(t, -1, i, TY_FIXED | extra, ~(0 as u64)); return;
    }
    let to: TidyValue& = t.stack[t.depth - count];
    var flags = extra as i32; var mask = 0 as u64; var end = to.end; var valid = true;
    for k in t.depth - count + 1..t.depth {
        let v: const TidyValue& = t.stack[k];
        flags |= v.flags; mask |= v.mask; valid = valid && v.start == end + 1; end = v.end;
    }
    to.flags |= flags; to.mask |= mask;
    if !valid || end + 1 != i { to.start = -1; }
    to.end = i as i32;
    t.depth -= count - 1;
}

fn tidy_forget(t: Tidy&, locals: TidyLocal[:], index: i64) {
    let last = t.waiting - 1;
    locals[t.pending[index].local].pending = -1;
    if index != last {
        t.pending[index] = t.pending[last];
        locals[t.pending[index].local].pending = index as i32;
    }
    t.waiting -= 1;
}
// Something below changes what the pending value reads. If that happens on a
// way that never comes back, only that way has to do without it.
inline fn tidy_kill(t: Tidy&, locals: TidyLocal[:], index: i64) -> bool {
    let depth = t.level;
    if t.pending[index].depth < depth {
        if t.pending[index].killed == 0 { t.pending[index].killed = depth as i32; t.any_killed = true; }
        return false;
    }
    tidy_forget(t, locals, index);
    return true;
}
fn tidy_effect(t: Tidy&, locals: TidyLocal[:], flags: i64) {
    if (t.any_flags & flags) == 0 { return; }
    var i = 0; var any = 0;
    while i < t.waiting {
        let p: const TidyPending& = t.pending[i]; let own = p.flags as i64;
        if p.killed != 0 { i++; continue; }
        if (own & flags) == 0 { any |= own; i++; } else if !tidy_kill(t, locals, i) { i++; }
    }
    t.any_flags = any;
}
fn tidy_written(t: Tidy&, locals: TidyLocal[:], local: i64) {
    let bit = tidy_bit(local);
    if (t.any_mask & bit) == 0 { return; }
    var i = 0; var any = 0 as u64;
    while i < t.waiting {
        let p: const TidyPending& = t.pending[i]; let own = p.mask | tidy_bit(p.local);
        if p.killed != 0 { i++; continue; }
        if (p.mask & bit) == 0 && p.local != local { any |= own; i++; } else if !tidy_kill(t, locals, i) { i++; }
    }
    t.any_mask = any;
}
// Every pending value may count again.
inline fn tidy_recount(t: Tidy&) { t.any_flags = -1; t.any_mask = ~(0 as u64); }
fn tidy_loop(t: Tidy&, locals: TidyLocal[:]) {
    var i = 0;
    while i < t.waiting {
        let p = t.pending[i];
        var stays = locals[p.local].sets == 1 && p.killed == 0 && (p.short || p.other >= 0);
        if stays && p.other >= 0 { let other: const TidyLocal& = locals[p.other]; stays = other.sets == other.seen_sets && other.sets <= 1; }
        if stays { i++; } else { tidy_forget(t, locals, i); }
    }
}
// Leaves a block, or the first half of an `if`.
fn tidy_leave(t: Tidy&, locals: TidyLocal[:], frame: TidyFrame) {
    tidy_control(t);
    t.any_killed = false;
    if t.waiting == 0 { return; }
    let depth = t.level;    // of the code around it
    let returns = frame.dead && frame.branch < 0 && frame.kind == 0x04;
    var i = 0;
    while i < t.waiting {
        let p: TidyPending& = t.pending[i];
        if frame.kind == 0x02 && p.depth > depth && (frame.branch < 0 || frame.branch > p.set) { p.depth = depth as i32; }
        let back = p.killed > depth; let gone = p.depth > depth || p.escape >= depth || back && !returns;
        if gone { tidy_forget(t, locals, i); continue; }
        if back { t.pending[i].killed = 0; } else if t.pending[i].killed != 0 { t.any_killed = true; }
        i++;
    }
    tidy_recount(t);
}
inline fn tidy_control(t: Tidy&) { t.control += 1; }
fn tidy_target(t: Tidy&, depth: i64, i: i64) {
    let at = t.level - 1 - depth;
    if at < 0 { return; }
    if t.frames[at].branch < 0 { t.frames[at].branch = i; }
    // This way leads to the end of that block with what it changed.
    if !t.any_killed { return; }
    for i in 0..t.waiting { let p: TidyPending& = t.pending[i]; if p.killed != 0 && at > p.escape { p.escape = at as i32; } }
}
inline fn tidy_dead(t: Tidy&) {
    t.depth = 0;
    if t.level > 0 { t.frames[t.level - 1].dead = true; }
}

fn tidy_get(t: Tidy&, ins: TidyIns[:], locals: TidyLocal[:], i: i64) {
    let x = ins[i].arg as i64;
    locals[x].seen_gets += 1;
    let at = locals[x].pending as i64;
    if at < 0 { tidy_push(t, i, i, 0, tidy_bit(x)); return; }
    let p = t.pending[at];
    if p.killed != 0 {
        if p.other < 0 && !p.short { tidy_forget(t, locals, at); }
        tidy_push(t, i, i, 0, tidy_bit(x)); return;
    }
    if p.other >= 0 {
        ins[i].arg = p.other;
        locals[x].live -= 1; locals[p.other].live += 1;
        tidy_push(t, i, i, 0, tidy_bit(p.other)); return;
    }
    if p.short {
        ins[i].act = TY_COPY; ins[i].from = p.start; locals[x].live -= 1;
        tidy_push(t, i, i, 0, 0); return;
    }
    let once = locals[x].gets == 1;
    tidy_forget(t, locals, at);
    if !once && p.control != t.control { tidy_push(t, i, i, 0, tidy_bit(x)); return; }
    ins[i].act = TY_SPLICE; ins[i].from = p.start; ins[i].to = p.end + 1;
    ins[p.start].skip = p.end + 1;
    ins[p.set].act = TY_GONE;
    locals[x].live -= 1;
    if once { ins[i].op = 0; tidy_push(t, i, i, p.flags, p.mask); return; }
    ins[i].op = 0x22; ins[i].pure = (p.flags & (TY_MEM | TY_TRAP | TY_FIXED)) == 0;
    tidy_push(t, i, i, p.flags | TY_FIXED, p.mask | tidy_bit(x));
}

// Whether what stands between a value and the instruction `i` that takes it has
// to see that value computed before.
fn tidy_between(ins: const TidyIns[:], v: TidyValue, i: i64) -> bool {
    for k in v.end + 1..i {
        let n: const TidyIns& = ins[k];
        if n.act == TY_GONE { continue; }
        if n.op == 0x21 || n.op == 0x22 { if (v.mask & tidy_bit(n.arg)) != 0 { return true; } }
        else if n.rule >= TY_OWN && n.op != 0x20 && n.op != 0 { return true; }
        if n.act == TY_SPLICE && v.flags != 0 || n.rule < TY_OWN && (n.rule as i64 >> 7 & 7 & v.flags) != 0 { return true; }
    }
    return false;
}
fn tidy_set(t: Tidy&, ins: TidyIns[:], locals: TidyLocal[:], code: const u8[:], i: i64, params: i64) {
    let x = ins[i].arg as i64;
    let v = tidy_pop(t);
    tidy_written(t, locals, x);
    let l: TidyLocal& = locals[x];
    l.seen_sets += 1;
    if v.start < 0 { return; }
    ins[i].from = v.start; ins[i].to = v.end + 1;
    ins[i].pure = (v.flags & (TY_MEM | TY_TRAP | TY_FIXED)) == 0;
    if l.pending >= 0 { return; }    // killed on this way, but not on the others
    if v.end + 1 != i && tidy_between(ins, v, i) { return; }
    let before: const TidyIns& = ins[v.end];
    var p = TidyPending { mask: v.mask, local: x as i32, start: v.start, end: v.end, set: i as i32, flags: v.flags, depth: t.level as i32, control: t.control as i32 };
    if before.act != TY_COPY && (before.op == 0x20 || before.op == 0x22) && before.act != TY_GONE {
        p.other = before.arg; p.flags = 0; p.mask = tidy_bit(p.other);
        if p.other == x {
            if v.start == v.end && before.act == TY_LOCAL {
                ins[v.end].act = TY_GONE; ins[i].act = TY_GONE; l.live -= 1;
            }
            return;
        }
    } else if v.start == v.end && before.act == TY_KEEP && (before.op == 0x41 || before.op == 0x42) && ins[v.end + 1].at - before.at == 2 {
        p.short = true;
        // Locals start with zero.
        if x >= params && l.seen_sets == 1 && l.seen_gets == 0 && code[before.at + 1] == 0 && t.looped == 0 {
            ins[v.end].act = TY_GONE; ins[i].act = TY_GONE;
            l.entry = true; l.first = 0;
        }
    } else if (v.flags & TY_FIXED) != 0 || l.sets != 1 || l.seen_gets != 0 || l.gets == 0 { return; }
    if t.waiting >= 48 { tidy_forget(t, locals, 0); }
    locals[x].pending = t.waiting as i32;
    t.pending[t.waiting] = p; t.waiting += 1;
    t.any_flags |= p.flags; t.any_mask |= p.mask | tidy_bit(x);
}

inline fn tidy_pop_frame(t: Tidy&) -> TidyFrame { t.level -= 1; return t.frames[t.level]; }
fn tidy_forward(t: Tidy&, code: const u8[:], params: i64) {
    t.depth = 0; t.waiting = 0; t.level = 0; t.looped = 0; t.control = 0; t.any_killed = false;
    tidy_recount(t);
    let ins = t.ins[..t.count]; let locals = t.locals[..];
    for i in 0..ins.len - 1 {
        let now: const TidyIns& = ins[i]; let op = now.op as i64; let rule = now.rule as i64;
        if rule < TY_OWN {
            let changes = rule >> 7 & 7; let takes = rule & 3;
            if changes != 0 { tidy_effect(t, locals, changes); }
            if (rule & TY_PUSH) != 0 {
                if takes == 0 { tidy_push(t, i, i, rule >> 3 & 15, 0); } else { tidy_compute(t, i, takes, rule >> 3 & 15); }
            } else {
                if t.depth <= takes { t.depth = 0; } else { t.depth -= takes; }
            }
            continue;
        }
        if op == 0x20 { tidy_get(t, ins, locals, i); }
        else if op == 0x21 { tidy_set(t, ins, locals, code, i, params); }
        else if op == 0x22 {
            let x = ins[i].arg as i64;
            if locals[x].gets == 0 { ins[i].act = TY_GONE; continue; }
            let v = tidy_pop(t);
            tidy_written(t, locals, x);
            locals[x].seen_sets += 1;
            tidy_push(t, if v.end + 1 == i { v.start } else { -1 }, i, v.flags | TY_FIXED, v.mask | tidy_bit(x));
        }
        else if op == 0x02 || op == 0x04 {
            if op == 0x04 { tidy_effect(t, locals, TY_TRAP | TY_MEM); }
            tidy_control(t); t.depth = 0;
            t.frames[t.level] = TidyFrame { kind: op, plain: ins[i].arg == 0x40 }; t.level += 1;
        }
        else if op == 0x03 {
            tidy_loop(t, locals); tidy_control(t); t.depth = 0;
            t.frames[t.level] = TidyFrame { kind: op, plain: ins[i].arg == 0x40 }; t.level += 1; t.looped += 1;
        }
        else if op == 0x05 {
            if t.level == 0 { return; }
            var frame = tidy_pop_frame(t); frame.kind = 0x04;
            tidy_leave(t, locals, frame); t.depth = 0;
            t.frames[t.level] = TidyFrame { kind: 0x05, plain: frame.plain, branch: frame.branch }; t.level += 1;
        }
        else if op == 0x0b {
            t.depth = 0;
            if t.level == 0 { break; }
            let frame = tidy_pop_frame(t);
            if frame.kind == 0x03 { t.looped -= 1; }
            tidy_leave(t, locals, frame);
        }
        else if op == 0x0c { tidy_effect(t, locals, TY_TRAP | TY_MEM); tidy_target(t, ins[i].arg, i); tidy_dead(t); }
        else if op == 0x0d { tidy_target(t, ins[i].arg, i); tidy_pop(t); tidy_effect(t, locals, TY_TRAP | TY_MEM); tidy_control(t);
            // The values that the branch would carry have to be there.
            let at = t.level - 1 - ins[i].arg;
            if at < 0 || !t.frames[at].plain { t.depth = 0; }
        }
        else if op == 0x0e { tidy_effect(t, locals, TY_TRAP | TY_MEM); for k in 0..t.level { tidy_target(t, k, i); } tidy_dead(t); }
        else if op == 0x00 || op == 0x0f || op == 0x12 || op == 0x13 { tidy_effect(t, locals, TY_TRAP | TY_MEM); tidy_dead(t); }
        else { t.depth = 0; tidy_effect(t, locals, TY_MEM | TY_GLOB | TY_TRAP); }
    }
}

// Takes the reads in dropped instructions off the counts, except for those
// that went elsewhere, and then drops them if they are the dropped ones
// themselves.
recursive fn tidy_unread(ins: TidyIns[:], locals: TidyLocal[:], from: i64, to: i64, drop: bool) {
    var i = from;
    while i < to {
        let n: TidyIns& = ins[i];
        if n.skip > 0 && i != from { i = n.skip; continue; }
        i++;
        if n.act == TY_GONE { continue; }
        if n.act == TY_SPLICE { tidy_unread(ins, locals, n.from, n.to, false); }
        if n.act != TY_COPY && n.op == 0x20 { locals[n.arg].live -= 1; }
        if drop { n.act = TY_GONE; }
    }
}
fn tidy_backward(t: Tidy&) {
    let ins = t.ins[..t.count]; let locals = t.locals[..];
    var use = t.last_use;
    while use >= 0 {
        let i = use; use = ins[i].last_use;
        let n = ins[i];
        if n.act == TY_GONE { continue; }
        if n.op == 0x22 && locals[n.arg].live == 0 {
            if n.act == TY_SPLICE { ins[i].op = 0; } else { ins[i].act = TY_GONE; }
        } else if n.op == 0x21 && locals[n.arg].live == 0 {
            if n.from >= 0 && n.pure {
                tidy_unread(ins, locals, n.from, n.to, true);
                ins[n.from].skip = n.to; ins[i].act = TY_GONE;
                continue;
            }
            let before = ins[i - 1];
            if n.act != TY_SPLICE && before.op == 0x22 && before.act != TY_GONE && before.act != TY_COPY {
                ins[i - 1].op = 0x21; ins[i].act = TY_GONE;
            } else { ins[i].op = 0x1a; }
        }
    }
}

inline fn tidy_item(t: Tidy&, kind: i64, a: i64, b: i64) {
    let item: TidyItem& = t.items[t.item_count];
    item.kind = kind as i32; item.a = a as i32; item.b = b as i32; t.item_count += 1;
}
// Notes a use of a local, to find from where to where it holds a value that is
// read later. A local that a loop reads from outside keeps it until the loop
// ends. One that may be read before it is set holds zero from the start.
inline fn tidy_span(t: Tidy&, locals: TidyLocal[:], op: i64, x: i64) {
    let i = t.item_count; let l: TidyLocal& = locals[x];
    if l.first < 0 { l.first = i as i32; }
    l.last = i as i32;
    l.loop_id = if t.looped > 0 { tidy_loop_after(t, if l.entry { -1 } else { l.first as i64 }) as i32 } else { -1 };
    tidy_item(t, op, x, x);
}
inline fn tidy_flush(t: Tidy&) {
    if t.cut_to > t.cut_from { tidy_item(t, 0, t.cut_from, t.cut_to); }
    t.cut_from = -1; t.cut_to = -1;
}
inline fn tidy_piece(t: Tidy&, from: i64, to: i64) {
    if t.cut_to != from { tidy_flush(t); t.cut_from = from; }
    t.cut_to = to;
}

// Lists what is left in its new order: pieces of the old code, and
// instructions of locals.
recursive fn tidy_list(t: Tidy&, ins: const TidyIns[:], locals: TidyLocal[:], from: i64, to: i64, moved: bool) {
    var i = from; var first = moved;
    while i < to {
        let n: const TidyIns& = ins[i];
        if n.skip > 0 && !first { i = n.skip; continue; }
        first = false;
        let act = n.act; let op = n.op as i64;
        i++;
        if act == TY_KEEP {
            tidy_piece(t, n.at, ins[i].at);
            if n.rule >= TY_OWN && op <= 0x0e {
                // The position of the piece, which is not listed yet.
                let at = t.item_count;
                if op >= 0x02 && op <= 0x04 {
                    var b = -1;
                    if op == 0x03 {
                        b = t.blocks.len; t.blocks.push(TidyBlock { outer: -1, start: at as i32 });
                        t.loop_stack[t.looped] = b as i32; t.looped += 1;
                    }
                    t.open[t.nest] = b as i32; t.nest += 1;
                } else if op == 0x0b && t.nest > 0 {
                    t.nest -= 1; let b = t.open[t.nest];
                    if b >= 0 { t.looped -= 1; t.blocks[b].end = at as i32; }
                }
            }
            continue;
        }
        if act == TY_GONE { continue; }
        if act == TY_COPY { let k = n.from as i64; tidy_flush(t); tidy_piece(t, ins[k].at, ins[k + 1].at); tidy_flush(t); continue; }
        if act == TY_SPLICE { tidy_list(t, ins, locals, n.from, n.to, true); }
        if op == 0 { continue; }
        tidy_flush(t);
        if op == 0x1a { tidy_item(t, 0x1a, 0, 0); } else { tidy_span(t, locals, op, n.arg); }
    }
}

fn tidy_number(t: Tidy&, params: i64) {
    t.slots.clear(); let items = t.items[..t.item_count]; let locals = t.locals[..];
    for x in 0..locals.len {
        let l: TidyLocal& = locals[x];
        if l.loop_id >= 0 { l.last = t.blocks[l.loop_id].end; }
        if x < params || l.entry && l.last >= 0 {
            l.slot = t.slots.len as i32;
            t.slots.push(TidySlot { kind: l.kind, busy: l.last });
        }
    }
    var gone = -1;
    for i in 0..items.len {
        let item = items[i];
        if item.kind < 0x20 || item.kind > 0x22 { continue; }
        let x = item.a as i64;
        if locals[x].slot < 0 {
            let kind = locals[x].kind; let last = locals[x].last; var slot = -1;
            // A copy of a local that is not read again takes its place.
            if item.kind == 0x21 && i > 0 && items[i - 1].kind == 0x20 && gone != i - 1 {
                let from: const TidyLocal& = locals[items[i - 1].b];
                if from.last < i && from.kind == kind && t.slots[from.slot].busy < i { slot = from.slot; }
            }
            if slot < 0 {
                for s in params..t.slots.len { if t.slots[s].busy < i && t.slots[s].kind == kind { slot = s; break; } }
            }
            if slot < 0 { slot = t.slots.len; t.slots.push(TidySlot { kind: kind }); }
            t.slots[slot].busy = last; locals[x].slot = slot as i32;
        }
        let slot = locals[x].slot as i64;
        items[i].a = slot as i32;
        t.slots[slot].count += 1;
        if item.kind == 0x21 && i > 0 && items[i - 1].kind == 0x20 && items[i - 1].a == slot {
            items[i - 1].kind = 1; items[i].kind = 1; t.slots[slot].count -= 2; gone = i;
        }
    }
}

// Numbers the slots by type, those with the most uses first if not all fit
// in one byte, and writes the header.
fn tidy_header(t: Tidy&, out: u8[>..]&, params: i64) {
    let total = t.slots.len; var hot = 0;
    for s in params..total { if t.slots[s].count > 0 { hot++; } }
    var limit = 0;
    if params + hot > 128 {
        for most in 1..1024 {
            var more = 0;
            for s in params..total { if t.slots[s].count > most { more++; } }
            limit = most;
            if params + more <= 128 { break; }
        }
    }
    var groups: i64[16] = [0; 16]; var kinds: i64[16] = [0; 16]; var used = 0;
    var next = params;
    for s in 0..params { t.slots[s].index = s as i32; }
    for part in 0..2 {
        for s in params..total {
            let count = t.slots[s].count as i64;
            if t.slots[s].index >= 0 || count == 0 || part == 0 && limit > 0 && count <= limit { continue; }
            let kind = t.slots[s].kind;
            var n = 0;
            for r in s..total {
                let c = t.slots[r].count as i64;
                if t.slots[r].kind != kind || t.slots[r].index >= 0 || c == 0 || part == 0 && limit > 0 && c <= limit { continue; }
                t.slots[r].index = next as i32; next++; n++;
            }
            if used > 0 && kinds[used - 1] == kind { groups[used - 1] += n; }
            else if used < 16 { kinds[used] = kind; groups[used] = n; used++; }
        }
        if limit == 0 { break; }
    }
    wb_u(out, used);
    for g in 0..used { wb_u(out, groups[g]); wb_byte(out, kinds[g]); }
}

// Rewrites a body, which starts with its local declarations. The first
// t.params of t.types are the types of the parameters, or 0 if unknown.
// `code` is only a place to work in.
fn tidy_body(t: Tidy&, body: u8[>..]&, code: u8[>..]&, fixups: CgFixup[>..]&, fixup_count: i64&) -> bool {
    let params = t.params;
    t.def_count = 0;
    for x in 0..params { tidy_def(t, TidyDef { class: x as i32, before: x as i32, kind: t.types[x] }); }
    var at = 0; let groups = tidy_u(body, at);
    for _ in 0..groups {
        let n = tidy_u(body, at); let kind = body[at]; at++;
        if n + t.def_count > 20000 || kind < 0x7b { return false; }
        for _ in 0..n { let x = t.def_count as i32; tidy_def(t, TidyDef { class: x, before: x, kind: kind }); }
    }
    if t.def_count == 0 { return false; }
    if !t.ready { tidy_rules(t); }
    let declared = t.def_count;
    if !tidy_decode(t, body, at) { return false; }
    tidy_name(t, declared);
    tidy_forward(t, body, params);
    tidy_backward(t);
    t.item_count = 0;
    if t.items.len < t.count * 2 + 2 { t.items.resize(t.count * 3, TidyItem { kind: 0 }); }
    t.blocks.clear(); t.nest = 0; t.looped = 0;    // now only the loops of the new code
    tidy_list(t, t.ins[..t.count], t.locals[..], 0, t.count - 1, false);
    tidy_flush(t);
    tidy_number(t, params);

    code.clear(); code.append(body); body.clear();
    tidy_header(t, body, params);
    t.fixups.clear();
    var next = 0;    // the first fixup from here on
    for item in t.items[..t.item_count] {
        if item.kind == 0 {
            if fixup_count > 0 {
                while next > 0 && fixups[next - 1].raw_off >= item.a { next--; }
                while next < fixup_count && fixups[next].raw_off < item.a { next++; }
                while next < fixup_count && fixups[next].raw_off < item.b {
                    var moved = fixups[next]; moved.raw_off += body.len - item.a;
                    t.fixups.push(moved); next++;
                }
            }
            body.append(code[item.a..item.b]);
        } else if item.kind >= 0x20 { wb_op(body, item.kind, t.slots[item.a].index); }
        else if item.kind == 0x1a { wb_byte(body, 0x1a); }
    }
    for i in 0..t.fixups.len {
        if i < fixups.len { fixups[i] = t.fixups[i]; } else { fixups.push(t.fixups[i]); }
    }
    fixup_count = t.fixups.len;
    return true;
}
