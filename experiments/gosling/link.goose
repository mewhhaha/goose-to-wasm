// Puts the functions together to a module, and fills in the numbers of the
// functions that are called.
import emit;
import thread;

var out: u8[>..] = [];
var body: u8[>..] = [];
var with_names: bool = false;
fn section(id: u8) { out.push(id); unsigned(out, body.len); out.append(body); body.clear(); }
fn name_bytes(to: u8[>..]&, s: const u8[:]) { unsigned(to, s.len); to.append(s); }

struct Host { name: const u8[:], params: const u8[:], results: i64 }
let HOST_COUNT: i64 = 18;
let HOST: Host[18] = [
    Host { "write", "\x7e\x7f", 0 }, Host { "print_i64", "\x7e", 0 }, Host { "print_u64", "\x7e", 0 }, Host { "print_f64", "\x7c", 0 },
    Host { "print_f32", "\x7d", 0 }, Host { "print_bool", "\x7f", 0 }, Host { "newline", "", 0 }, Host { "abort", "\x7e\x7f\x7f", 0 },
    Host { "exit", "\x7f", 0 }, Host { "format_f64", "\x7e\x7c\x7f", 1 }, Host { "format_f32", "\x7e\x7d\x7f", 1 },
    Host { "hardware_threads", "\x7e", 1 }, Host { "thread_spawn", "\x7f\x7e\x7f\x7f\x7e", 1 }, Host { "thread_wait", "\x7e\x7f\x7e\x7f", 1 }, Host { "qput", "\x7f\x7e\x7f\x7f", 1 },
    Host { "qget", "\x7f\x7f\x7e\x7e\x7f", 1 }, Host { "qpoll", "\x7f\x7e\x7f", 1 }, Host { "qlimit", "\x7f\x7e\x7f", 1 },
];
struct Exported { name: i32, instance: i32 }
var exported: Exported[>..] = [];
let REASONS: const u8[:][12] = ["array index out of bounds", "null reference", "division by zero", "pop from an empty array", "slice bounds out of range", "array is full", "assertion failed", "a reference is too far away", "invalid array length", "the slice is not part of this array", "invalid thread handle", "queue limit must be positive"];

fn put_op(b: u8) { body.push(b); }
fn put_i64(v: i64) { body.push(0x42); signed(body, v); }
fn put_i32(v: i64) { body.push(0x41); signed(body, v); }

// Most arrays that `x` and what it calls have at once. `circular` if a function
// that calls itself has some.
var deepest: i64[>..] = [];
var circular: bool = false;
recursive fn depth_from(x: i64) -> i64 {
    if deepest[x] == -2 { circular = true; return 0; } if deepest[x] >= 0 { return deepest[x]; }
    deepest[x] = -2; var most = 0;
    for k in made[x].first_hole..made[x].last_hole { if holes[k].far < 0 && holes[k].target >= 0 { most = max(most, depth_from(instances[holes[k].target].symbol)); } }
    deepest[x] = most + made[x].stacks; return deepest[x];
}
// Shares the memory between all growable arrays there can be.
fn fit_stacks() {
    deepest.resize(made.len, -1); var most = 0; for x in made.len { most = max(most, depth_from(x)); }
    let room = (max_pages << 16) - STACKS_START; let globals_have = static_stacks + queues as i64;
    // Functions that call themselves need more.
    let more = if !circular { 0 } else if max_pages < 1024 { 8 } else if uneven() { min(max(most / 4, 48), 80) } else { max(192 - most, min(max(most / 4, 32), 128)) };
    var fair = room / max(globals_have + most + more, 1);
    // The deepest calls hardly ever happen. Up to 256 MiB for each array, a
    // quarter of that depth can be missing: the program stops if it gets there.
    fair = max(fair, min(0x10000000, if max_pages < 0x400000 { 0 } else { room / max(globals_have + most * 3 / 4, 1) }));
    STACK_STRIDE = min(STACK_STRIDE, fair & -65536);
    for is_place, i in far_places { if is_place { image_write(STATIC_START + i, far_value(image_read(STATIC_START + i)), 8); } }
}

let GROW_PAGES: i64 = 65537;
fn link() {
    out.append("\0asm\x01\0\0\0");
    let threads = queues; let packet_type = if threads { signature_of("\x7f\x7e", 1) } else { 0 }; let packet_at = (STACKS_START + static_stacks * STACK_STRIDE); if threads { static_stacks++; }
    // Which host functions are called, and their numbers.
    var used: i32[HOST_COUNT] = [0; HOST_COUNT]; used[7] = 1; if threads { for i in 11..HOST_COUNT { used[i] = 1; } }
    for h in holes { if h.target < 0 && h.target >= H_BASE && h.target < H_BASE + HOST_COUNT { used[h.target - H_BASE] = 1; } }
    // Those of the program stand in front of those for threads.
    var count: i32 = 0; var first_import: i32 = 0;
    for i in 0..HOST_COUNT { if i == 11 { first_import = count; count += host_imports.len as i32; } if used[i] == 1 { used[i] = count; count++; } else { used[i] = -1; } }
    let stop: i64 = count; let reserve = count + 1; let own = 2 + growing as i64; let first_function = count + own;
    // What messages need, before the memory is written.
    var reasons: i64[12] = [0; 12]; for r, i in REASONS { let at = strings.len; strings.append(r); reasons[i] = text_address(at, r.len); }
    let stop_type = signature_of("\x7f", 1); let reserve_type = signature_of("\x7e\x7e\x7e", 2); let start_type = signature_of("", 0);
    var host_types: i64[HOST_COUNT] = [0; HOST_COUNT]; for h, i in HOST { host_types[i] = signature_of(h.params, h.params.len - h.results); }
    // Functions of the host in the order of their declarations.
    var import_place: i64[>..] = []; for h in host_imports { var before = 0; for other in host_imports { if listing(instances[other.instance].f) < listing(instances[h.instance].f) { before++; } } import_place.push(before); }
    var listed: i64[>..] = []; listed.resize(host_imports.len, 0); for place, k in import_place { listed[place] = k; }
    var import_types: i64[>..] = []; for h in host_imports { import_types.push(signature_of_instance(h.instance)); }

    unsigned(body, signatures.len);
    for s in signatures { body.push(0x60); unsigned(body, s.params); body.append(signature_bytes[s.start..s.start + s.params]); unsigned(body, s.results); body.append(signature_bytes[s.start + s.params..s.start + s.params + s.results]); }
    section(1);
    unsigned(body, count);
    for h, i in HOST {
        if i == 11 { for k in listed { name_bytes(body, "env"); name_bytes(body, name_text(host_imports[k].name)); body.push(0); unsigned(body, import_types[k]); } }
        if used[i] >= 0 { name_bytes(body, "goose"); name_bytes(body, h.name); body.push(0); unsigned(body, host_types[i]); }
    }
    section(2);
    unsigned(body, made.len + own + threads as i64); unsigned(body, stop_type); unsigned(body, reserve_type); if growing { unsigned(body, start_type); } for m in made { unsigned(body, m.type_index); } if threads { unsigned(body, packet_type); }
    section(3);
    // All the room there can be. Only what is touched takes memory.
    let most = (STACKS_START >> 16) + static_stacks * (STACK_STRIDE >> 16) + (STACKS_ROOM >> 16); let pages = if max_pages > 0 { min(most, max_pages) } else { most };
    // In a small memory all but growable arrays is close together: wtime gives its own helpers one page.
    if max_pages > 0 && max_pages < 1024 { FRAMES_START = image.len + STATIC_START + 15 & -16; }
    if image.len + STATIC_START > FRAMES_START || STACKS_START + static_stacks * STACK_STRIDE > pages << 16 { write_stderr("error: the program doesn't fit into this memory\n"); exit(1); }
    let first_pages = if growing && !threads { min((STACKS_START + static_stacks * STACK_STRIDE >> 16) + GROW_PAGES, pages) } else { pages };
    body.push(1); body.push(5); unsigned(body, first_pages); unsigned(body, pages); section(5);
    body.push(2); body.push(W64); body.push(1); put_i64(FRAMES_START); put_op(0x0b); body.push(W64); body.push(1); put_i64(STACKS_START + static_stacks * STACK_STRIDE); put_op(0x0b); section(6);
    unsigned(body, 3 + exported.len + (if threads { 2 } else { 0 })); name_bytes(body, "memory"); body.push(2); body.push(0); name_bytes(body, "_start"); body.push(0); unsigned(body, first_function); name_bytes(body, "goose.reserve"); body.push(0); unsigned(body, reserve);
    for e in exported { name_bytes(body, name_text(e.name)); body.push(0); unsigned(body, first_function + instances[e.instance].symbol); }
    if threads { name_bytes(body, "goose.packet_alloc"); body.push(0); unsigned(body, first_function + made.len); name_bytes(body, "goose.worker"); body.push(0); unsigned(body, first_function + instances[worker_entry].symbol); }
    section(7);

    // Functions.
    var functions: u8[>..] = []; unsigned(functions, made.len + own + threads as i64);
    body.push(0);
    for r, i in REASONS { put_op(0x20); put_op(0); put_i32(255); put_op(I_AND); put_i32(i); put_op(I_EQ); put_op(4); put_op(0x40); put_i64(reasons[i]); put_i32(r.len); put_op(0x20); put_op(0); put_i32(8); put_op(I_SHRU); put_op(0x10); unsigned(body, used[7]); put_op(0x0b); }
    put_op(0); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    // goose.reserve(array of bytes, count): room for more at its end.
    body.push(1); body.push(1); body.push(W64); put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(8); put_op(0x22); put_op(2); put_op(0x20); put_op(1); put_op(L_ADD); put_i64(STACK_STRIDE); put_op(0x56); put_op(4); put_op(0x40); put_i32(WHY_FULL); put_op(0x10); unsigned(body, stop); put_op(0x0b);
    put_op(0x20); put_op(0); put_op(0x20); put_op(2); put_op(0x20); put_op(1); put_op(L_ADD); put_op(0x37); put_op(0); put_op(8);
    put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(0); put_op(0x20); put_op(2); put_op(L_ADD); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    if growing {
        // Room for the arrays of the function that starts, and some more.
        body.push(1); body.push(2); body.push(W64); put_op(0x23); put_op(1); put_i64(16); put_op(0x88); put_i64(GROW_PAGES); put_op(L_ADD); put_op(0x3f); put_op(0); put_op(L_SUB); put_op(0x22); put_op(0);
        put_i64(pages); put_op(0x3f); put_op(0); put_op(L_SUB); put_op(0x22); put_op(1); put_op(0x20); put_op(0); put_op(0x20); put_op(1); put_op(0x54); put_op(0x1b);
        put_op(0x40); put_op(0); put_i64(-1); put_op(0x51); put_op(4); put_op(0x40); put_op(0); put_op(0x0b); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    }
    for m in made {
        body.append(heads_code[m.locals..m.locals_end]); var at: i64 = m.start;
        for k in m.first_hole..m.last_hole {
            let h = holes[k]; body.append(code[at..h.at]); at = h.at; if h.far >= 0 { signed(body, far_value(h.far)); continue; }
            let target: i64 = if h.target >= 0 { first_function + instances[h.target].symbol } else if h.target == STOP_CALL { stop } else if h.target == GROW_CALL { reserve + 1 } else if h.target < H_BASE + HOST_COUNT { used[h.target - H_BASE] } else { first_import + import_place[-1 - h.target] };
            unsigned(body, target);
        }
        body.append(code[at..m.end]); unsigned(functions, body.len); functions.append(body); body.clear();
    }
    // goose.packet_alloc(size): where the host puts a message. It is read before the next one comes.
    if threads { body.push(0); put_i64(packet_at); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear(); }
    out.push(10); unsigned(out, functions.len); out.append(functions);
    data_section();
    if !with_names { return; }
    var names_out: u8[>..] = []; unsigned(names_out, queue.len); for x, i in queue { unsigned(names_out, first_function + i); name_bytes(names_out, name_text(fns[instances[x].f].name)); }
    name_bytes(body, "name"); body.push(1); unsigned(body, names_out.len); body.append(names_out); section(0);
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
