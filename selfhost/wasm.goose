// Deterministic WebAssembly binary encoding. This module has no assembler,
// native compiler, filesystem, or process dependency.

// Share byte and integer writers across Wasm emitters.
inline fn wb_byte(out: u8[>..]&, value: i64) { out.push((value & 255) as u8); }

fn wb_u(out: u8[>..]&, value: i64) {
    if (value as! u64) < 128 { out.push(value as u8); return; }
    if (value as! u64) < 16384 { wb_pair(out, ((value & 127) | 128) as u8, (value >> 7) as u8); return; }
    var remaining = value as! u64;
    loop {
        var byte = (remaining & 127) as u8;
        remaining = remaining >> 7;
        if remaining != 0 { byte = byte | 128; }
        out.push(byte);
        if remaining == 0 { return; }
    }
}

fn wb_s(out: u8[>..]&, value: i64) {
    if value >= -64 && value < 64 { out.push((value & 127) as u8); return; }
    if value >= -8192 && value < 8192 { wb_pair(out, ((value & 127) | 128) as u8, ((value >> 7) & 127) as u8); return; }
    var remaining = value;
    loop {
        let byte = remaining & 127;
        remaining = remaining >> 7;
        let done = (remaining == 0 && (byte & 64) == 0) ||
                   (remaining == -1 && (byte & 64) != 0);
        if done { out.push(byte as u8); return; }
        out.push((byte | 128) as u8);
    }
}

fn wb_raw(out: u8[>..]&, bytes: u8[:]) {
    out.append(bytes);
}

fn wb_name(out: u8[>..]&, name: u8[:]) {
    wb_u(out, name.len);
    wb_raw(out, name);
}

fn wb_section(out: u8[>..]&, kind: i64, payload: u8[:]) {
    wb_byte(out, kind);
    wb_u(out, payload.len);
    wb_raw(out, payload);
}

inline fn wb_u_width(value: i64) -> i64 {
    if (value as! u64) < 128 { return 1; }
    if (value as! u64) < 16384 { return 2; }
    var width = 2; var rest = (value as! u64) >> 14;
    while rest != 0 { width++; rest >>= 7; }
    return width;
}
inline fn wb_s_width(value: i64) -> i64 {
    if value >= -64 && value < 64 { return 1; }
    if value >= -8192 && value < 8192 { return 2; }
    var width = 3; var rest = value >> 14;
    while rest < -64 || rest >= 64 { width++; rest >>= 7; }
    return width;
}
fn wb_counted_section_header(out: u8[>..]&, kind: i64, count: i64, payload_len: i64) {
    wb_byte(out, kind);
    wb_u(out, payload_len + wb_u_width(count));
    wb_u(out, count);
}
inline fn wb_slice_u(out: u8[:], at: i64&, value: i64) {
    var remaining = value as! u64;
    while remaining >= 128 {
        out[at] = ((remaining & 127) | 128) as u8; at++; remaining >>= 7;
    }
    out[at] = remaining as u8; at++;
}
inline fn wb_slice_s(out: u8[:], at: i64&, value: i64) {
    var remaining = value;
    while remaining < -64 || remaining >= 64 {
        out[at] = ((remaining & 127) | 128) as u8; at++; remaining >>= 7;
    }
    out[at] = (remaining & 127) as u8; at++;
}

inline fn wb_pair(out: u8[>..]&, first: u8, second: u8) {
    out.append([first, second]);
}
inline fn wb_triplet(out: u8[>..]&, first: u8, second: u8, third: u8) {
    out.append([first, second, third]);
}
inline fn wb_op<Sink>(out: Sink&, opcode: i64, argument: i64) {
    let op = (opcode & 255) as u8;
    if (argument as! u64) < 128 { wb_pair(out, op, argument as u8); }
    else if (argument as! u64) < 16384 { wb_triplet(out, op, ((argument & 127) | 128) as u8, (argument >> 7) as u8); }
    else { wb_byte(out, op); wb_u(out, argument); }
}
fn wb_signed_op_wide(out: u8[>..]&, opcode: u8, value: i64) {
    var bytes: u8[11] = [0; 11];
    bytes[0] = opcode;
    var at = 1;
    wb_slice_s(bytes, at, value);
    out.append(bytes[..at]);
}
fn wb_signed_op(out: u8[>..]&, opcode: u8, value: i64) {
    if value >= -8192 && value < 8192 {
        wb_triplet(out, opcode, ((value & 127) | 128) as u8, ((value >> 7) & 127) as u8);
    } else if value >= -1048576 && value < 1048576 {
        out.append([opcode, ((value & 127) | 128) as u8, (((value >> 7) & 127) | 128) as u8, ((value >> 14) & 127) as u8]);
    } else {
        wb_signed_op_wide(out, opcode, value);
    }
}
inline fn wb_i32<Sink>(out: Sink&, value: i64) {
    // Wasm's i32 immediate is signed even when its value is an address.
    let v = (value as! u32) as! i32;
    if v >= -64 && v < 64 { wb_pair(out, 0x41, (v & 127) as u8); }
    else { wb_signed_op(out, 0x41, v); }
}
inline fn wb_i64<Sink>(out: Sink&, value: i64) {
    if value >= -64 && value < 64 { wb_pair(out, 0x42, (value & 127) as u8); }
    else { wb_signed_op(out, 0x42, value); }
}

fn wb_f32<Sink>(out: Sink&, value: f64) {
    wb_byte(out, 0x43);
    let values: f32[1] = [value as f32];
    let bytes = bytes_of(values);
    wb_raw(out, bytes);
}

fn wb_f64<Sink>(out: Sink&, value: f64) {
    wb_byte(out, 0x44);
    let values: f64[1] = [value];
    let bytes = bytes_of(values);
    wb_raw(out, bytes);
}

inline fn wb_mem<Sink>(out: Sink&, opcode: i64, alignment: i64, offset: i64) {
    let op = (opcode & 255) as u8;
    let align = (alignment & 127) as u8;
    if (offset as! u64) < 128 { wb_triplet(out, op, align, offset as u8); }
    else { wb_pair(out, op, align); wb_u(out, offset); }
}

fn wb_signature(out: u8[>..]&, args: u8[:], results: u8[:]) {
    wb_byte(out, 0x60);
    wb_u(out, args.len);
    wb_raw(out, args);
    wb_u(out, results.len);
    wb_raw(out, results);
}

fn wb_import(out: u8[>..]&, module: u8[:], name: u8[:], signature: i64) {
    wb_name(out, module);
    wb_name(out, name);
    wb_byte(out, 0);
    wb_u(out, signature);
}

fn wb_export(out: u8[>..]&, name: u8[:], kind: i64, index: i64) {
    wb_name(out, name);
    wb_byte(out, kind);
    wb_u(out, index);
}

fn wb_copy(out: u8[>..]&) {
    let bytes: u8[4] = [0xfc, 10, 0, 0];
    out.append(bytes);
}
fn wb_fill<Sink>(out: Sink&) { wb_triplet(out, 0xfc, 11, 0); }
fn wb_mem_idx<Sink>(out: Sink&, opcode: i64, alignment: i64, memidx: i64, offset: i64) {
    if memidx == 0 { wb_mem(out, opcode, alignment, offset); return; }
    wb_byte(out, opcode);
    wb_u(out, (alignment & 63) | 64);
    wb_u(out, memidx);
    wb_u(out, offset);
}
fn wb_v128_mem_idx<Sink>(out: Sink&, simd_op: i64, alignment: i64, memidx: i64, offset: i64) {
    wb_byte(out, 0xfd); wb_u(out, simd_op);
    if memidx == 0 { wb_u(out, alignment & 63); wb_u(out, offset); return; }
    wb_u(out, (alignment & 63) | 64);
    wb_u(out, memidx);
    wb_u(out, offset);
}
fn wb_copy_idx(out: u8[>..]&, dst_mem: i64, src_mem: i64) {
    wb_byte(out, 0xfc); wb_u(out, 10); wb_u(out, dst_mem); wb_u(out, src_mem);
}
fn wb_fill_idx(out: u8[>..]&, dst_mem: i64) {
    wb_byte(out, 0xfc); wb_u(out, 11); wb_u(out, dst_mem);
}
fn wb_locals_header(out: u8[>..]&, locals: i64[:]) {
    if locals.len == 0 { wb_byte(out, 0); return; }
    var groups = 0; var previous = -1;
    for kind in locals { if kind != previous { groups++; previous = kind; } }
    wb_u(out, groups); var at = 0;
    while at < locals.len {
        let kind = locals[at]; var end = at + 1;
        while end < locals.len && locals[end] == kind { end++; }
        wb_u(out, end - at); wb_byte(out, kind); at = end;
    }
}
fn wb_body(out: u8[>..]&, locals: i64[:], code: u8[:]) {
    wb_locals_header(out, locals);
    wb_raw(out, code);
}

inline fn wb_read_unsigned(bytes: u8[:], at: i64&) -> i64 {
    var value: i64 = 0; var shift = 0;
    loop {
        let byte = bytes[at]; at++;
        value |= ((byte as i64) & 127) << shift;
        if (byte & 128) == 0 { return value; } shift += 7;
    }
}

// Buffer small instruction writes so a growable array append usually
// handles a whole block. Offsets include pending bytes. Flush before
// inspecting the backing array or switching from body to prelude.
let WB_CODE_CAP: i64 = 512;
struct WbCode {
    buf: u8[WB_CODE_CAP] = [0; WB_CODE_CAP],
    pos: i64 = 0, base: i64 = 0, backing: u8[>..]&,
    last_set_local: i64 = -1, last_set_off: i64 = -1, last_set_end: i64 = -1,
}
fn wb_code_flush(out: WbCode&) {
    if out.pos > 0 { out.backing.append(out.buf[..out.pos]); out.base += out.pos; out.pos = 0; }
}
inline fn wb_code_len(out: WbCode&) -> i64 { return out.base + out.pos; }

fn wb_byte_flush(out: WbCode&, value: i64) {
    wb_code_flush(out);
    out.buf[0] = (value & 255) as u8; out.pos = 1;
}
fn wb_pair_flush(out: WbCode&, first: u8, second: u8) {
    wb_code_flush(out);
    out.buf[0] = first; out.buf[1] = second; out.pos = 2;
}
fn wb_triplet_flush(out: WbCode&, first: u8, second: u8, third: u8) {
    wb_code_flush(out);
    out.buf[0] = first; out.buf[1] = second; out.buf[2] = third; out.pos = 3;
}
fn wb_copy_flush(out: WbCode&) {
    wb_code_flush(out);
    out.buf[0] = 0xfc; out.buf[1] = 10; out.buf[2] = 0; out.buf[3] = 0; out.pos = 4;
}
inline fn wb_byte(out: WbCode&, value: i64) {
    let n = out.pos;
    if n < 0 || n >= WB_CODE_CAP { wb_byte_flush(out, value); return; }
    out.buf[n] = (value & 255) as u8; out.pos = n + 1;
}
inline fn wb_pair(out: WbCode&, first: u8, second: u8) {
    let n = out.pos;
    if n < 0 || n > WB_CODE_CAP - 2 { wb_pair_flush(out, first, second); return; }
    out.buf[n] = first; out.buf[n + 1] = second; out.pos = n + 2;
}
inline fn wb_triplet(out: WbCode&, first: u8, second: u8, third: u8) {
    let n = out.pos;
    if n < 0 || n > WB_CODE_CAP - 3 { wb_triplet_flush(out, first, second, third); return; }
    out.buf[n] = first; out.buf[n + 1] = second; out.buf[n + 2] = third; out.pos = n + 3;
}
fn wb_u(out: WbCode&, value: i64) {
    if (value as! u64) < 128 { wb_byte(out, value); return; }
    if (value as! u64) < 16384 { wb_pair(out, ((value & 127) | 128) as u8, (value >> 7) as u8); return; }
    var n = out.pos; if n > WB_CODE_CAP - 10 { wb_code_flush(out); n = 0; }
    wb_slice_u(out.buf, n, value); out.pos = n;
}
fn wb_raw(out: WbCode&, bytes: u8[:]) {
    if bytes.len <= WB_CODE_CAP - out.pos {
        copy_from(out.buf[out.pos..out.pos + bytes.len], bytes);
        out.pos += bytes.len;
        return;
    }
    wb_code_flush(out); out.backing.append(bytes); out.base += bytes.len;
}
fn wb_signed_op(out: WbCode&, opcode: u8, value: i64) {
    if value >= -8192 && value < 8192 {
        wb_triplet(out, opcode, ((value & 127) | 128) as u8, ((value >> 7) & 127) as u8); return;
    }
    if value >= -1048576 && value < 1048576 {
        let n = out.pos;
        if n < 0 || n > WB_CODE_CAP - 4 {
            wb_code_flush(out);
            out.buf[0] = opcode;
            out.buf[1] = ((value & 127) | 128) as u8;
            out.buf[2] = (((value >> 7) & 127) | 128) as u8;
            out.buf[3] = ((value >> 14) & 127) as u8;
            out.pos = 4; return;
        }
        out.buf[n] = opcode;
        out.buf[n + 1] = ((value & 127) | 128) as u8;
        out.buf[n + 2] = (((value >> 7) & 127) | 128) as u8;
        out.buf[n + 3] = ((value >> 14) & 127) as u8;
        out.pos = n + 4; return;
    }
    var n = out.pos; if n > WB_CODE_CAP - 11 { wb_code_flush(out); n = 0; }
    out.buf[n] = opcode; n += 1;
    wb_slice_s(out.buf, n, value); out.pos = n;
}
inline fn wb_copy(out: WbCode&) {
    let n = out.pos;
    if n < 0 || n > WB_CODE_CAP - 4 { wb_copy_flush(out); return; }
    out.buf[n] = 0xfc; out.buf[n + 1] = 10; out.buf[n + 2] = 0; out.buf[n + 3] = 0; out.pos = n + 4;
}

let WB_KEEP: u8 = 0;
let WB_TEE: u8 = 1;
let WB_OMIT: u8 = 2;
let WB_DROP: u8 = 3;

// An event is a non-parameter local access or control instruction. Its
// offset is relative to the emitted body or prelude. Branch table targets
// stay in the bytecode.
struct WbEvent { start: i32, operand: i32, opcode: u8, action: u8 = WB_KEEP }

// These fields are read together in the liveness and slot assignment passes.
// The first write in an arm is undone at the matching else or end.
struct WbLocal {
    first: i32 = -1, last: i32 = -1, written: i32 = 0, reads: i32 = 0,
    arm: i32 = 0, stamp: i32 = 0, next: i32 = -1,
}

// A block, loop or if being read by wb_reuse_body: where it began (a loop),
// where its definite assignments start on the undo stack, and whether a
// branch names it.
struct WbFrame { at: i32, looping: bool = false, conditional: bool = false, alternative: bool = false, branched: bool = false, undo: i32 = 0 }
// Gives locals whose values are never live at once the same index. The
// backend makes a local for every temporary (cg_save), thousands in a large
// function, and a baseline compiler gives each a stack slot.
//
// A local's span is from its first to its last instruction. Two locals may
// share an index if their spans do not meet, with two corrections that make
// a span cover every instruction its value can be needed at:
// - a read not dominated by a write (it may read the zero a local starts
//   with) starts the span at the function's start;
// - a read inside a loop of a value written before the loop, or not
//   certainly written on this iteration, makes the span cover the loop.
// A write dominates a later read in the same block or one nested in it; a
// local written in both arms of an if that no branch names is written after
// it. Everything else is taken as not written, which only costs sharing.
// Reusable scratch buffers for wb_reuse_body so per-function emission avoids
// acquiring fresh growable regions on every function body.
struct WbReuseScratch {
    locals: WbLocal[>..]&,
    loop_end: i32[>..]&, active_loops: i32[>..]&,
    frames: WbFrame[>..]&, undo: i32[>..]&, covers: i32[>..]&,
    head: i32[>..]&, kinds: i64[>..]&, ends: i32[>..]&,
    pairs: i32[>..]&, bmin: i32[>..]&,
    epoch: i32 = 1,
}

fn wb_local_len_wide(index: i64) -> i64 {
    var length = 2;
    var remaining = index >> 7;
    while remaining > 0 { length++; remaining >>= 7; }
    return length;
}

inline fn wb_local_len(index: i64) -> i64 {
    if index < 128 { return 2; }
    if index < 16384 { return 3; }
    return wb_local_len_wide(index);
}

inline fn wb_patch_local_index(bytes: u8[:], start: i64, index: i64, width: i64) {
    var remaining = index;
    for offset in 0..width - 1 {
        bytes[start + offset] = ((remaining & 127) | 128) as u8;
        remaining >>= 7;
    }
    bytes[start + width - 1] = remaining as u8;
}

// Offset of a deferred immediate, relative to the byte stream currently
// being copied. The request number is stable through every body rewrite.
struct CgFixup { raw_off: i64, dummy_len: u8, req_idx: i64, enc_kind: u8 }

inline fn wb_relocate_fixups(fixups: CgFixup[:], next: i64&, limit: i64, delta: i64) {
    while next < fixups.len && fixups[next].raw_off < limit {
        fixups[next].raw_off += delta;
        next++;
    }
}
inline fn wb_compact_run(bytes: u8[:], write: i64&, copied: i64, start: i64, out_base: i64, fixups: CgFixup[:], next: i64&) {
    let run = start - copied;
    if run <= 0 { return; }
    if next < fixups.len { wb_relocate_fixups(fixups, next, start, out_base + write - copied); }
    if write != copied { bytes[write..write + run].move_from(bytes[copied..start]); }
    write += run;
}
inline fn wb_copy_body_run(out: u8[>..]&, bytes: u8[:], start: i64, end: i64, fixups: CgFixup[:], next: i64&) {
    if start >= end { return; }
    if next < fixups.len { wb_relocate_fixups(fixups, next, end, out.len - start); }
    wb_raw(out, bytes[start..end]);
}

// Follow a local.get through contiguous omitted instructions and tees
// that write the same slot. A final local.set consumes the original get.
// Events describe only selected instructions, so always check byte offsets.
fn wb_fold_local(events: WbEvent[:], first: i64, limit: i64, end_offset: i64,
                 info: const WbLocal[:], mapped: i64) -> bool {
    var cursor = end_offset;
    for i in first..limit {
        let e: WbEvent& = events[i];
        if e.start != cursor { break; }
        if e.action != WB_OMIT {
            if !(e.opcode == 0x21 && e.action <= WB_TEE || e.opcode == 0x22 && e.action == WB_KEEP) { break; }
            if info[e.operand].first != mapped { break; }
            let consume = e.opcode == 0x21 && e.action == WB_KEEP;
            e.action = WB_OMIT;
            if consume { return true; }
        }
        cursor += wb_local_len(e.operand);
    }
    return false;
}

fn wb_reuse_body(out: u8[>..]&, locals: i64[>..]&, code: u8[>..]&, params: i64, events: WbEvent[:], body_event_count: i64, prelude_bytes: i64, no_regions: bool, s: WbReuseScratch&, fixups: CgFixup[:]) {
    var next_fixup = 0;
    let locals_count = locals.len;
    if locals_count == 0 {
        wb_body(out, locals, code);
        wb_relocate_fixups(fixups, next_fixup, code.len, out.len - code.len);
        return;
    }
    let total = params + locals_count;
    if s.epoch > 1000000000 {
        for i in 0..s.locals.len { s.locals[i].arm = 0; s.locals[i].stamp = 0; }
        s.epoch = 1;
    }
    let epoch = s.epoch;
    if s.locals.len < total { s.locals.resize(total, WbLocal {}); }
    if s.undo.len < total { s.undo.resize(total, 0); }
    if s.ends.len < total { s.ends.resize(total, 0); }
    // The prelude and the end marker may each need an extra position.
    let max_pos = events.len + 2;
    if s.loop_end.len < max_pos { s.loop_end.resize(max_pos, -1); }
    if s.head.len < max_pos { s.head.resize(max_pos, -1); }
    s.covers.clear();
    var frame_len: i64 = 0; var loop_depth: i64 = 0;
    let bmin_need = (total + 15) >> 4;
    if total > 32 && s.bmin.len < bmin_need { s.bmin.resize(bmin_need, 0); }
    let bytes: u8[:] = code;
    let linfo: WbLocal[:] = s.locals[0..total];
    for i in params..total { let li: WbLocal& = linfo[i]; li.first = -1; li.reads = 0; }
    var max_frames: i64 = 1; var max_loops: i64 = 1;
    // Fused Pass 1+2: count reads, max_frames, max_loops, fold dead
    // global.set 3 restores when no_regions, and collect adjacent
    // (including nested) local.set/local.get candidate pairs.
    s.pairs.clear();
    for segment in 0..2 {
        var first_event = body_event_count; var limit = events.len;
        if segment != 0 { first_event = 0; limit = body_event_count; }
        let seg: WbEvent[:] = events[first_event..limit];
        var stack_len: i64 = 0;
        var chain_end: i64 = -1;
        for ei in 0..seg.len {
            let e: WbEvent& = seg[ei];
            let op = e.opcode as i64;
            if op == 0x20 {
                let loc = e.operand as i64;
                linfo[loc].reads++;
                if stack_len > 0 {
                    let estart = e.start as i64;
                    if estart == chain_end {
                        let top_ei = s.loop_end[stack_len - 1] as i64;
                        if (events[top_ei].operand as i64) == loc {
                            let req = s.covers[stack_len - 1];
                            s.pairs.push(top_ei as i32);
                            s.pairs.push((first_event + ei) as i32);
                            s.pairs.push(req);
                            stack_len--;
                            if stack_len > 0 { s.covers[stack_len - 1] = top_ei as i32; }
                            chain_end = estart + wb_local_len(loc);
                        } else {
                            stack_len = 0;
                        }
                    } else {
                        stack_len = 0;
                    }
                }
            } else if op == 0x21 {
                if e.action != WB_OMIT {
                    let estart = e.start as i64;
                    if stack_len == 0 || estart != chain_end { stack_len = 0; }
                    s.loop_end[stack_len] = (first_event + ei) as i32;
                    if stack_len >= s.covers.len { s.covers.resize(stack_len + 16, -1); }
                    s.covers[stack_len] = -1;
                    stack_len++;
                    chain_end = estart + wb_local_len(e.operand as i64);
                }
            } else if op >= 0x02 && op <= 0x04 {
                max_frames++;
                if op == 0x03 { max_loops++; }
                stack_len = 0;
            } else if no_regions && op == 0x24 && (e.operand as i64) == 3 && ei > 0 {
                let prev: WbEvent& = seg[ei - 1];
                if (prev.opcode as i64) == 0x20 && prev.action == WB_KEEP &&
                   (prev.start as i64) + wb_local_len(prev.operand as i64) == (e.start as i64) {
                    prev.action = WB_OMIT; e.action = WB_OMIT;
                    linfo[prev.operand as i64].reads--;
                    let pn = s.pairs.len;
                    if pn >= 3 && (s.pairs[pn - 2] as i64) == first_event + ei - 1 {
                        s.pairs.resize(pn - 3);
                    }
                }
                stack_len = 0;
            } else {
                stack_len = 0;
            }
        }
    }
    var pi: i64 = 0;
    while pi < s.pairs.len {
        let set_ei = s.pairs[pi] as i64;
        let get_ei = s.pairs[pi + 1] as i64;
        let req = s.pairs[pi + 2] as i64;
        pi += 3;
        if req >= 0 && events[req].action != WB_OMIT { continue; }
        let loc = events[get_ei].operand as i64;
        let li: WbLocal& = linfo[loc];
        if li.reads == 1 {
            events[set_ei].action = WB_OMIT;
            events[get_ei].action = WB_OMIT;
            li.reads = 0;
        } else {
            events[set_ei].action = WB_TEE;
            events[get_ei].action = WB_OMIT;
            li.reads--;
        }
    }
    s.pairs.clear();
    s.covers.clear();
    if s.frames.len < max_frames { s.frames.resize(max_frames, WbFrame { at: 0 }); }
    if s.active_loops.len < max_loops { s.active_loops.resize(max_loops, 0); }
    let undo: i32[:] = s.undo[0..total];
    let ends: i32[:] = s.ends[0..total];
    let loop_end: i32[:] = s.loop_end[0..max_pos];
    let frames: WbFrame[:] = s.frames[0..max_frames];
    let active_loops: i32[:] = s.active_loops[0..max_loops];
    // Dead writes and span discovery share a pass. The preceding global.get
    // of an omitted write is ignored by span discovery regardless of action.
    var undo_len: i64 = 0;
    // The first instruction may have no event (typically global.get in
    // the prelude). Keep its position for implicitly zeroed locals.
    var position: i32 = -1;
    if prelude_bytes > 0 {
        if body_event_count == events.len || events[body_event_count].start != 0 { position = 0; }
    } else if bytes.len > 0 && (body_event_count == 0 || events[0].start != 0) { position = 0; }
    for segment in 0..2 {
        var first_event = body_event_count; var limit = events.len; var base = 0;
        if segment != 0 { first_event = 0; limit = body_event_count; base = prelude_bytes; }
        let seg: WbEvent[:] = events[first_event..limit];
        for event_index in 0..seg.len {
            let event: WbEvent& = seg[event_index];
            let act = event.action;
            if act >= WB_OMIT { continue; }
            let op = event.opcode as i64;
            if op == 0x20 {
                position++;
                let local = event.operand as i64;
                let li: WbLocal& = linfo[local];
                if li.first < 0 { li.first = position; }
                li.last = position;
                var depth = (li.written as i64) - 1;
                if depth < 0 { li.first = 0; depth = 0; }
                if depth < loop_depth {
                    let loop_at = active_loops[depth];
                    let tag = epoch + loop_at;
                    if li.stamp != tag {
                        li.stamp = tag; s.covers.push(local as i32); s.covers.push(loop_at);
                    }
                }
                continue;
            }
            if op >= 0x23 { continue; }
            let index = event.operand as i64;
            if op >= 0x21 {
                let li: WbLocal& = linfo[index];
                if li.reads == 0 {
                    event.action = WB_OMIT;
                    if op == 0x21 && act == WB_KEEP {
                        event.action = WB_DROP;
                        if event_index > 0 {
                            let prior: WbEvent& = seg[event_index - 1];
                            if prior.opcode == 0x23 && prior.start + wb_local_len(prior.operand) == event.start {
                                prior.action = WB_OMIT;
                                event.action = WB_OMIT;
                            }
                        }
                    }
                    continue;
                }
                position++;
                if li.first < 0 { li.first = position; }
                li.last = position;
                if li.written == 0 {
                    li.written = (loop_depth + 1) as i32;
                    undo[undo_len] = index as i32;
                    undo_len++;
                }
                continue;
            }
            position++;
            if op == 0x0b {
                if frame_len == 0 { break; }
                frame_len--;
                let frame: const WbFrame& = frames[frame_len];
                let fmark = frame.undo as i64;
                let can_merge = frame.conditional && frame.alternative && !frame.branched;
                let tag = epoch + frame.at;
                if frame.looping {
                    loop_depth--;
                    loop_end[frame.at as i64] = position;
                }
                let new_depth = (loop_depth + 1) as i32;
                let undo_end = undo_len;
                undo_len = fmark;
                // Each local appears only once in the arm's undo range.
                for ui in fmark..undo_end {
                    let local = undo[ui] as i64;
                    let li: WbLocal& = linfo[local];
                    if can_merge && li.arm == tag {
                        li.written = new_depth;
                        undo[undo_len] = local as i32;
                        undo_len++;
                    } else { li.written = 0; }
                }
            } else if op == 0x02 || op == 0x03 || op == 0x04 {
                if op == 0x03 {
                    active_loops[loop_depth] = position;
                    loop_depth++;
                }
                let nf: WbFrame& = frames[frame_len];
                nf.at = position; nf.looping = op == 0x03; nf.conditional = op == 0x04;
                nf.alternative = false; nf.branched = false; nf.undo = undo_len as i32;
                frame_len++;
            } else if op == 0x05 {
                // The then arm ends: remember what it wrote, then forget it.
                let depth = frame_len - 1; let mark = frames[depth].undo as i64;
                let tag = epoch + frames[depth].at;
                for ui in mark..undo_len {
                    let li: WbLocal& = linfo[undo[ui] as i64];
                    li.arm = tag; li.written = 0;
                }
                undo_len = mark; frames[depth].alternative = true;
            } else if op == 0x0c || op == 0x0d {
                if index < frame_len { frames[frame_len - 1 - index].branched = true; }
            } else if op == 0x0e {
                var cursor = base + (event.start as i64) + 1; let count = wb_read_unsigned(bytes, cursor);
                for target in 0..count + 1 {
                    let label = wb_read_unsigned(bytes, cursor);
                    if label < frame_len { frames[frame_len - 1 - label].branched = true; }
                }
            }
        }
    }
    // Restore remaining top-level written entries to 0 for the next function.
    for ui in 0..undo_len { linfo[undo[ui] as i64].written = 0; }
    s.epoch = epoch + position + 2;
    var pair = 0;
    while pair < s.covers.len {
        let local = s.covers[pair] as i64; let start = s.covers[pair + 1]; pair += 2;
        let li: WbLocal& = linfo[local];
        if start < li.first { li.first = start; }
        let lend = loop_end[start as i64];
        if lend > li.last { li.last = lend; }
    }
    // Take the locals in the order their spans start; give each the first
    // index of its type that is free again. s.head is kept at -1 between calls.
    let head_len = (position as i64) + 1;
    let head: i32[:] = s.head[0..head_len];
    var local = total - 1;
    var max_first: i64 = -1;
    while local >= params {
        let li: WbLocal& = linfo[local];
        let fpos = li.first as i64;
        if fpos >= 0 {
            if fpos > max_first { max_first = fpos; }
            li.next = head[fpos]; head[fpos] = local as i32;
        }
        local--;
    }
    // Wasm groups slots by type in first-use order. Link each type's spans
    // in their original order so its first free slot can be found directly.
    s.kinds.clear();
    var begin: i32[8] = [-1; 8]; var tail: i32[8] = [-1; 8];
    for hi in 0..max_first + 1 {
        var member = head[hi] as i64;
        if member < 0 { continue; }
        head[hi] = -1;
        while member >= 0 {
            let li: WbLocal& = linfo[member];
            let following = li.next as i64; let kind = locals[member - params];
            let slot = (0x7f - kind) & 7;
            if tail[slot] < 0 { s.kinds.push(kind); begin[slot] = member as i32; }
            else { linfo[tail[slot] as i64].next = member as i32; }
            tail[slot] = member as i32; li.next = -1; member = following;
        }
    }
    wb_u(out, s.kinds.len);
    var slot_count = 0;
    var can_grow = false;
    let bmin: i32[:] = if total > 32 { s.bmin[0..bmin_need] } else { s.bmin[0..0] };
    for kind in s.kinds {
        var ends_len: i64 = 0; var skip: i64 = 0; var until: i32 = -1;
        var member = begin[(0x7f - kind) & 7] as i64;
        let base_slot = params + slot_count;
        while member >= 0 {
            let li: WbLocal& = linfo[member];
            let start = li.first;
            if until < start { skip = 0; until = head_len as i32; }
            if ends_len > 32 {
                while (skip & 15) != 0 && skip < ends_len {
                    let end = ends[skip];
                    if end < start { break; }
                    if end < until { until = end; }
                    skip++;
                }
                if (skip & 15) == 0 {
                    while skip + 16 <= ends_len {
                        let bm = bmin[skip >> 4];
                        if bm < start { break; }
                        if bm < until { until = bm; }
                        skip += 16;
                    }
                }
            }
            while skip < ends_len {
                let end = ends[skip];
                if end < start { break; }
                if end < until { until = end; }
                skip++;
            }
            let new_last = li.last;
            if skip == ends_len {
                ends[ends_len] = new_last;
                if ends_len == 32 {
                    var m0 = ends[0];
                    for bi in 1..16 { if ends[bi] < m0 { m0 = ends[bi]; } }
                    bmin[0] = m0;
                    var m1 = ends[16];
                    for bi in 17..32 { if ends[bi] < m1 { m1 = ends[bi]; } }
                    bmin[1] = m1;
                    bmin[2] = new_last;
                } else if ends_len > 32 {
                    let b = ends_len >> 4;
                    if (ends_len & 15) == 0 || new_last < bmin[b] { bmin[b] = new_last; }
                }
                ends_len++;
            } else {
                let old = ends[skip];
                ends[skip] = new_last;
                if ends_len > 32 {
                    let b = skip >> 4;
                    if old == bmin[b] && new_last > old {
                        let bstart = b << 4;
                        var bend = bstart + 16;
                        if bend > ends_len { bend = ends_len; }
                        var bm = ends[bstart];
                        for bi in bstart + 1..bend { if ends[bi] < bm { bm = ends[bi]; } }
                        bmin[b] = bm;
                    }
                }
            }
            // Once this span is placed, reuse its start slot for the final local index.
            let mapped = base_slot + skip;
            li.first = mapped as i32;
            if mapped >= 128 && wb_local_len(mapped) > wb_local_len(member) { can_grow = true; }
            member = li.next as i64;
        }
        slot_count += ends_len;
        wb_u(out, ends_len); wb_byte(out, kind);
    }

    // After slot assignment, adjacent reads and writes may refer to the
    // same physical local. Fold those pairs while rewriting local indices.
    // When no local widens (!can_grow), write <= copied holds everywhere so
    // compact in-place in `bytes` and append once to `out` at the end.
    let out_base = out.len;
    var write = 0;
    var copied = 0;
    for segment in 0..2 {
        var first_event = body_event_count; var limit = events.len; var base = 0;
        if segment != 0 { first_event = 0; limit = body_event_count; base = prelude_bytes; }
        let seg: WbEvent[:] = events[first_event..limit];
        for ei in 0..seg.len {
            let event: WbEvent& = seg[ei];
            let op = event.opcode as i64;
            if op < 0x20 { continue; }
            var act = event.action;
            if op >= 0x23 && act != WB_OMIT { continue; }
            let old = event.operand as i64;
            let estart = event.start as i64;
            let start = base + estart;
            if act <= WB_TEE {
                let mapped = linfo[old].first as i64;
                if op == 0x20 && ei + 1 < seg.len {
                    let after: const WbEvent& = seg[ei + 1];
                    if after.opcode == 0x21 || after.opcode == 0x22 || after.action == WB_OMIT {
                        if wb_fold_local(seg, ei + 1, seg.len, estart + wb_local_len(old), linfo, mapped) {
                            act = WB_OMIT;
                        }
                    }
                }
                if act <= WB_TEE {
                    if old == mapped {
                        if act == WB_TEE { bytes[start] = 0x22; }
                        continue;
                    }
                    if old < 128 && mapped < 128 {
                        if act == WB_TEE { bytes[start] = 0x22; }
                        bytes[start + 1] = mapped as u8;
                        continue;
                    }
                    var opcode = op;
                    if act == WB_TEE { opcode = 0x22; }
                    let length = wb_local_len(old);
                    let new_len = wb_local_len(mapped);
                    if length == new_len {
                        if act == WB_TEE { bytes[start] = opcode as u8; }
                        wb_patch_local_index(bytes, start + 1, mapped, length - 1);
                        continue;
                    }
                    if !can_grow {
                        wb_compact_run(bytes, write, copied, start, out_base, fixups, next_fixup);
                        bytes[write] = opcode as u8;
                        if mapped < 128 { bytes[write + 1] = mapped as u8; write += 2; }
                        else { wb_patch_local_index(bytes, write + 1, mapped, new_len - 1); write += new_len; }
                    } else {
                        wb_copy_body_run(out, bytes, copied, start, fixups, next_fixup);
                        wb_op(out, opcode, mapped);
                    }
                    copied = start + length;
                    continue;
                }
            }
            if !can_grow {
                wb_compact_run(bytes, write, copied, start, out_base, fixups, next_fixup);
                if act == WB_DROP { bytes[write] = 0x1a; write++; }
            } else {
                wb_copy_body_run(out, bytes, copied, start, fixups, next_fixup);
                if act == WB_DROP { wb_byte(out, 0x1a); }
            }
            copied = start + wb_local_len(old);
        }
    }
    if !can_grow {
        wb_compact_run(bytes, write, copied, bytes.len, out_base, fixups, next_fixup);
        wb_raw(out, bytes[0..write]);
    } else {
        wb_copy_body_run(out, bytes, copied, bytes.len, fixups, next_fixup);
    }
}
