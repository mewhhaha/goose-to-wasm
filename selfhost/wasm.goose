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

// Buffer small instruction writes so a growable array append usually
// handles a whole block. Offsets include pending bytes. Flush before
// inspecting the backing array or switching from body to prelude.
let WB_CODE_CAP: i64 = 512;
struct WbCode {
    buf: u8[WB_CODE_CAP] = [0; WB_CODE_CAP],
    pos: i64 = 0, base: i64 = 0, backing: u8[>..]&,
    last_set_local: i64 = -1, last_set_off: i64 = -1, last_set_end: i64 = -1,
    last_exit_end: i64 = -1, last_get_off: i64 = -1,
    last_add_off: i64 = -1, last_add_end: i64 = -1, last_add: i64 = 0,
}
fn wb_code_flush(out: WbCode&) {
    if out.pos > 0 { out.backing.append(out.buf[..out.pos]); out.base += out.pos; out.pos = 0; }
}
inline fn wb_code_len(out: WbCode&) -> i64 { return out.base + out.pos; }
// Removes the addition of a constant to a reference that ends the code and
// returns the constant, or returns 0.
fn wb_take_add(out: WbCode&) -> i64 {
    if out.last_add_end != wb_code_len(out) || out.last_add_off < out.base { return 0; }
    out.pos = out.last_add_off - out.base; out.last_add_end = -1;
    return out.last_add;
}
// Removes a `local.set` of the slot that ends the code, which leaves its value
// on the stack.
fn wb_take_set(out: WbCode&, slot: i64) -> bool {
    if out.last_set_local != slot || out.last_set_end != wb_code_len(out) || out.last_set_off < out.base { return false; }
    out.pos = out.last_set_off - out.base; out.last_set_local = -1;
    return true;
}
// Removes a `local.get` that ends the code, whose value nothing uses.
fn wb_take_get(out: WbCode&) -> bool {
    let at = out.last_get_off - out.base;
    if at < 0 || at != out.pos - 2 || out.buf[at] != 0x20 { return false; }
    out.pos = at; out.last_get_off = -1;
    return true;
}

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

// Offset of a deferred immediate, relative to the byte stream currently
// being copied. The request number is stable through every body rewrite.
struct CgFixup { raw_off: i64, dummy_len: u8, req_idx: i64, enc_kind: u8 }
