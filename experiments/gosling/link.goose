// Puts the functions together to a module, and fills in the numbers of the
// functions that are called.
import emit;

var out: u8[>..] = [];
var body: u8[>..] = [];
fn section(id: u8) { out.push(id); unsigned(out, body.len); out.append(body); body.clear(); }
fn name_bytes(to: u8[>..]&, s: const u8[:]) { unsigned(to, s.len); to.append(s); }

struct Host { name: const u8[:], params: const u8[:], results: i64 }
let HOST: Host[11] = [
    Host { "write", "\x7e\x7f", 0 }, Host { "print_i64", "\x7e", 0 }, Host { "print_u64", "\x7e", 0 }, Host { "print_f64", "\x7c", 0 },
    Host { "print_f32", "\x7d", 0 }, Host { "print_bool", "\x7f", 0 }, Host { "newline", "", 0 }, Host { "abort", "\x7e\x7f\x7f", 0 },
    Host { "exit", "\x7f", 0 }, Host { "format_f64", "\x7e\x7c\x7f", 1 }, Host { "format_f32", "\x7e\x7d\x7f", 1 },
];
let REASONS: const u8[:][10] = ["array index out of bounds", "null reference", "division by zero", "pop from an empty array", "slice bounds out of range", "array is full", "assertion failed", "a reference is too far away", "invalid array length", "the slice is not part of this array"];

fn put_op(b: u8) { body.push(b); }
fn put_i64(v: i64) { body.push(0x42); signed(body, v); }
fn put_i32(v: i64) { body.push(0x41); signed(body, v); }

fn link() {
    out.append("\0asm\x01\0\0\0");
    // Which host functions are called, and their numbers.
    var used: i32[11] = [0; 11]; used[7] = 1;
    for h in holes { if h.target < 0 && h.target >= H_BASE && h.target < H_BASE + 11 { used[h.target - H_BASE] = 1; } }
    var count: i32 = 0; for i in 0..11 { if used[i] == 1 { used[i] = count; count++; } else { used[i] = -1; } }
    let first_import = count; count += host_imports.len as i32;
    let stop: i64 = count; let reserve = count + 1; let first_function = count + 2;
    // What messages need, before the memory is written.
    var reasons: i64[10] = [0; 10]; for r, i in REASONS { let at = strings.len; strings.append(r); reasons[i] = text_address(at, r.len); }
    let stop_type = signature_of("\x7f", 1); let reserve_type = signature_of("\x7e\x7e\x7e", 2); let start_type = signature_of("", 0);
    var host_types: i64[11] = [0; 11]; for h, i in HOST { host_types[i] = signature_of(h.params, h.params.len - h.results); }
    var import_types: i64[>..] = []; for h in host_imports { import_types.push(signature_of_instance(h.instance)); }

    unsigned(body, signatures.len);
    for s in signatures { body.push(0x60); unsigned(body, s.params); body.append(signature_bytes[s.start..s.start + s.params]); unsigned(body, s.results); body.append(signature_bytes[s.start + s.params..s.start + s.params + s.results]); }
    section(1);
    unsigned(body, count);
    for h, i in HOST { if used[i] >= 0 { name_bytes(body, "goose"); name_bytes(body, h.name); body.push(0); unsigned(body, host_types[i]); } }
    for h, i in host_imports { name_bytes(body, "env"); name_bytes(body, name_text(h.name)); body.push(0); unsigned(body, import_types[i]); }
    section(2);
    unsigned(body, made.len + 2); unsigned(body, stop_type); unsigned(body, reserve_type); for m in made { unsigned(body, m.type_index); }
    section(3);
    // All the room there can be. Only what is touched takes memory.
    let pages = (STACKS_START >> 16) + (static_stacks + 2048) * (STACK_STRIDE >> 16);
    body.push(1); body.push(5); unsigned(body, pages); unsigned(body, pages); section(5);
    body.push(2); body.push(W64); body.push(1); put_i64(FRAMES_START); put_op(0x0b); body.push(W64); body.push(1); put_i64(STACKS_START + static_stacks * STACK_STRIDE); put_op(0x0b); section(6);
    body.push(3); name_bytes(body, "memory"); body.push(2); body.push(0); name_bytes(body, "_start"); body.push(0); unsigned(body, first_function); name_bytes(body, "goose.reserve"); body.push(0); unsigned(body, reserve); section(7);

    // Functions.
    var functions: u8[>..] = []; unsigned(functions, made.len + 2);
    body.push(0);
    for r, i in REASONS { put_op(0x20); put_op(0); put_i32(255); put_op(I_AND); put_i32(i); put_op(I_EQ); put_op(4); put_op(0x40); put_i64(reasons[i]); put_i32(r.len); put_op(0x20); put_op(0); put_i32(8); put_op(I_SHRU); put_op(0x10); unsigned(body, used[7]); put_op(0x0b); }
    put_op(0); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    // goose.reserve(array of bytes, count): room for more at its end.
    body.push(1); body.push(1); body.push(W64); put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(8); put_op(0x22); put_op(2); put_op(0x20); put_op(1); put_op(L_ADD); put_i64(STACK_STRIDE); put_op(0x56); put_op(4); put_op(0x40); put_i32(WHY_FULL); put_op(0x10); unsigned(body, stop); put_op(0x0b);
    put_op(0x20); put_op(0); put_op(0x20); put_op(2); put_op(0x20); put_op(1); put_op(L_ADD); put_op(0x37); put_op(0); put_op(8);
    put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(0); put_op(0x20); put_op(2); put_op(L_ADD); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    for m in made {
        body.append(heads_code[m.locals..m.locals_end]); var at: i64 = m.start;
        for k in m.first_hole..m.last_hole {
            let h = holes[k]; body.append(code[at..h.at]); at = h.at;
            let target: i64 = if h.target >= 0 { first_function + instances[h.target].symbol } else if h.target == STOP_CALL { stop } else if h.target <= H_BASE + 11 { used[h.target - H_BASE] } else { first_import - 1 - h.target };
            unsigned(body, target);
        }
        body.append(code[at..m.end]); unsigned(functions, body.len); functions.append(body); body.clear();
    }
    out.push(10); unsigned(out, functions.len); out.append(functions);
    data_section();
}
// The image, without its longer stretches of zeros.
fn data_section() {
    var pieces = 0; var bytes: u8[>..] = []; var at = 0;
    while at < image.len {
        if image[at] == 0 { at++; continue; }
        var end = at; var zeros = 0;
        while end < image.len && zeros < 12 { if image[end] == 0 { zeros++; } else { zeros = 0; } end++; }
        end -= zeros; bytes.push(0); bytes.push(0x42); signed(bytes, at + STATIC_START); bytes.push(0x0b); unsigned(bytes, end - at); bytes.append(image[at..end]); pieces++; at = end + zeros;
    }
    unsigned(body, pieces); body.append(bytes); section(11);
}
