// Puts the functions together to a module, and fills in the numbers of the
// functions that are called.
import emit;
import thread;
import stops;

var out: u8[>..] = [];
var body: u8[>..] = [];
var with_names: bool = false;
fn section(id: u8) { out.push(id); unsigned(out, body.len); out.append(body); body.clear(); }
fn name_bytes(to: u8[>..]&, s: const u8[:]) { unsigned(to, s.len); to.append(s); }

// `p` is an address.
struct Host { name: const u8[:], params: const u8[:], results: i64 }
let HOST_COUNT: i64 = 19; let HOST_THREADS: i64 = 18;      // the end of those for threads
let HOST: Host[19] = [
    Host { "write", "p\x7f", 0 }, Host { "print_i64", "\x7e", 0 }, Host { "print_u64", "\x7e", 0 }, Host { "print_f64", "\x7c", 0 },
    Host { "print_f32", "\x7d", 0 }, Host { "print_bool", "\x7f", 0 }, Host { "newline", "", 0 }, Host { "abort", "p\x7f\x7f", 0 },
    Host { "exit", "\x7f", 0 }, Host { "format_f64", "p\x7c\x7f", 1 }, Host { "format_f32", "p\x7d\x7f", 1 },
    Host { "hardware_threads", "\x7e", 1 }, Host { "thread_spawn", "\x7fp\x7f\x7f\x7e", 1 }, Host { "thread_wait", "\x7e\x7fp\x7f", 1 }, Host { "qput", "\x7fp\x7f\x7f", 1 },
    Host { "qget", "\x7f\x7f\x7ep\x7f", 1 }, Host { "qpoll", "\x7fp\x7f", 1 }, Host { "qlimit", "\x7f\x7e\x7f", 1 }, Host { "debug_point", "\x7f", 0 },
];
struct Exported { name: i32, instance: i32 }
var exported: Exported[>..] = [];
let REASONS: const u8[:][39] = ["array index out of bounds", "null reference", "division by zero", "pop from an empty array", "slice bounds out of range", "limited array capacity exceeded", "assertion failed", "a reference is too far away", "invalid array length", "slice not within this array", "invalid thread handle", "queue limit must be positive", "signed integer overflow", "integer cast out of range", "float-to-integer conversion out of range", "float-to-integer conversion changes the value", "the array got longer while its new element was made", "this is not an element of the array", "this array is not declared with `reusable`", "this array is not declared with `reusable[]`", "the array got shorter than its free elements", "the function to return from is not running", "resume of a coroutine that has finished", "result() of a coroutine that has not finished", "a coroutine was resumed with an answer its yield does not accept", "non-null relative reference encodes as null", "an array still holds linear values where its scope ends", "an array reached the end of its memory", "index type cast out of bounds", "pop count out of bounds", "slice not from this pool", "invalid slice length", "move_from lengths differ", "array length exceeds storage range", "slice pool span tree is corrupt", "resize to a negative length", "array resize growth requires a fill value", "array capacity out of range", "functions that call themselves need more memory than there is, for what each call holds"];
// Little memory is the likely cause, as every array has a share of it.
fn reason(i: i64) -> const u8[:] { return if i == WHY_ROOM && max_pages > 0 && max_pages < 65536 { "an array reached the end of its memory, and a larger --wasm-max-pages gives it more" } else { REASONS[i] }; }

fn host_signature(h: const Host&) -> i64 { var list: u8[>..] = []; for c in h.params { list.push(if c != 'p' { c } else if small { W32 } else { W64 }); } return signature_of(list, list.len - h.results); }
fn put_op(b: u8) { body.push(b); }
fn put_i64(v: i64) { body.push(0x42); signed(body, v); }
fn put_i32(v: i64) { body.push(0x41); signed(body, v); }

// The functions in the order in which they are called first, from the start on, so
// that it doesn't matter when they were made. What they use gets its place on the way.
var order: i32[>..] = [];              // places in `made`
var numbers: i32[>..] = [];            // the other way round
var shared_texts: u8[>..] = [];        // for C: what no thread can change
var laid: u8[>..] = [];                // the memory from STATIC_START
var placed: i64[>..] = [];
var large_bytes: i64 = 0; var static_stacks: i64 = 0; var static_numbers: i64 = 0;
fn arrange(x: i32) { let at = instances[x].symbol; if numbers[at] < 0 { numbers[at] = order.len as i32; order.push(at); } }
fn give_place(v: i64) {
    let n = place_number(v); let s = statics[n]; if s.address >= 0 { return; } placed.push(n);
    if s.kind == P_ARRAY { statics[n].address = static_stacks; static_stacks += s.key; return; } if s.kind == P_NUMBER { static_numbers++; statics[n].address = static_numbers; return; }
    if s.kind == P_LARGE { statics[n].address = large_bytes; large_bytes += s.size + 15 & -16; return; }
    if to_c && s.kind == P_TEXT && s.inner < 0 && !all.near { statics[n].kind = P_SHARED; statics[n].address = shared_texts.len; shared_texts.append(image[s.start..s.start + s.size]); return; }
    if s.kind != P_TEXT { laid.resize(laid.len + 7 & ~7, 0); } statics[n].address = laid.len + STATIC_START; laid.append(image[s.start..s.start + s.size]);
}
fn address_of_place(v: i64) -> i64 { let s = statics[place_number(v)]; return (if s.kind == P_ARRAY { STACKS_START + distance_of(s.address) } else if s.kind == P_LARGE { FRAMES_START - large_bytes + s.address } else { s.address }) + place_offset(v); }
fn find_order() {
    order.clear(); numbers.clear(); numbers.resize(made.len, -1); numbers[0] = 0; order.push(0); for e in exported { arrange(e.instance); } if worker_entry >= 0 { arrange(worker_entry); }
    var at = 0; while at < order.len { let m = made[order[at]]; at++; for k in m.first_hole..m.last_hole { let h = holes[k]; if h.far < 0 && h.target >= 0 { arrange(h.target); } } }
}
fn place_of_worker(w: const Worker&) -> i64 { return (numbers[instances[w.packer].symbol] as i64 << 32) + instances[w.instance].f; }
fn arrange_all() {
    find_order(); for x in order { for h in holes[made[x].first_hole..made[x].last_hole] { if is_place(h.far) { give_place(h.far); } } }
    var at = 0; while at < placed.len { var i = statics[placed[at]].inner; at++; while i >= 0 { let v = image_read(inners[i].at); if is_place(v) { give_place(v); } i = inners[i].next; } }
}
fn fill_places() {
    for n in placed { let s = statics[n]; var i = s.inner; while i >= 0 { let v = image_read(inners[i].at); if is_place(v) { write_bytes_at(laid[..], s.address - STATIC_START + inners[i].at - s.start, if to_c { 0 } else { address_of_place(v) }, 8); } i = inners[i].next; } }
}
// Function types, in the order of their first use.
var type_order: i64[>..] = []; var type_numbers: i64[>..] = [];
fn type_number(s: i64) -> i64 { if s >= type_numbers.len { type_numbers.resize(s + 64, -1); } if type_numbers[s] < 0 { type_numbers[s] = type_order.len; type_order.push(s); } return type_numbers[s]; }

// The places of functions of the host, in the order of their declarations.
var import_place: i64[>..] = [];
fn find_import_places() { for h, i in host_imports { var before = 0; for other, j in host_imports { let a = listing(instances[other.instance].f); let b = listing(instances[h.instance].f); if a < b || a == b && j < i { before++; } } import_place.push(before); } }
// Most strides that `x` and what it calls have at once. What calls itself and
// has arrays is `circular`: how deep that goes is not known.
struct Depth { most: i64 = -1, entered: i64 = 0, lowest: i64 = 0, open: bool = false }
var depths: Depth[>..] = []; var entered: i64[>..] = [];
var circular: bool = false; var wide_too: bool = false;
fn strides_in(n: i64) -> i64 { return (n & WIDE - 1) + (if wide_too { n / WIDE } else { 0 }); }
recursive fn depth_from(x: i64) -> i64 {
    if depths[x].most >= 0 { return depths[x].most; }
    let at = entered.len; entered.push(x); depths[x] = Depth { most: 0, entered: at, lowest: at, open: true }; var most = 0; let own = strides_in(made[x].stacks);
    for k in made[x].first_hole..made[x].last_hole {
        if holes[k].far >= 0 || holes[k].target < 0 { continue; }
        let to: i64 = instances[holes[k].target].symbol; let below = depth_from(to);
        most = max(most, below - (if held_in(holes[k]) >= 0 { own - strides_in(held_in(holes[k])) } else { 0 }));
        if depths[to].open { depths[x].lowest = min(depths[x].lowest, depths[to].lowest); }
    }
    if depths[x].lowest == at {
        // Calls that go around and hold arrays meanwhile.
        for i in at..entered.len { let y = entered[i]; for k in made[y].first_hole..made[y].last_hole {
            let h = holes[k]; if h.far < 0 && h.target >= 0 && (if held_in(h) >= 0 { held_in(h) } else { made[y].stacks }) > 0 && depths[instances[h.target].symbol].open { circular = true; }
        } }
        for i in at..entered.len { depths[entered[i]].open = false; } entered.resize(at, 0);
    }
    depths[x].most = most + own; return depths[x].most;
}
fn deepest() -> i64 { depths.clear(); depths.resize(made.len, Depth {}); var most = 0; for x in order { most = max(most, depth_from(x)); } return most; }
// Global arrays, those of the deepest calls, and room for functions that call themselves.
var shares: i64[3] = [0; 3];
// Shares the memory between all growable arrays there can be.
// Large arrays of a fixed size move what comes behind them.
fn fit_statics() {
    // Frames that hold very large arrays or structs.
    var large = 0; for x in order { if made[x].frame > 0x1000000 { large += made[x].frame + 0xffff & -0x10000; } }
    if large > 0 && (max_pages == 0 || STACKS_START + large < max_pages << 16) { STACKS_START += large; }
    var size = STATIC_START; for s in statics { size += s.size + 15; } if max_pages > 0 && max_pages < 1024 || size <= FRAMES_START { return; }
    let more = (size + 0xffff & -0x10000) - FRAMES_START; if max_pages == 0 || STACKS_START + more < max_pages << 16 { FRAMES_START += more; STACKS_START += more; }
}
fn fit_stacks() {
    var most = deepest(); var globals_have = strides_in(static_stacks) + all.queues as i64;
    let room = (max_pages << 16) - STACKS_START;
    // Functions that call themselves need more.
    var more = if !circular { 0 } else if max_pages < 1024 { 8 } else if uneven() { min(max(most / 4, 48), 80) } else { max(192 - most, min(max(most / 4, 32), 128)) };
    var fair = room / max(globals_have + most + more, 1); if fair < 0x2000000 && uneven() { more = min(more, 48); fair = room / max(globals_have + most + more, 1); }
    // The deepest calls hardly ever happen. Up to 256 MiB for each array, a
    // quarter of that depth can be missing: the program stops if it gets there.
    fair = max(fair, min(0x10000000, if max_pages < 0x400000 { 0 } else { room / max(globals_have + most * 3 / 4, 1) }));
    shares = [globals_have, most, more];
    // With enough for texts, all other arrays get twice as much.
    if uneven() { wide_too = true; let all_most = deepest(); let less = room / max(strides_in(static_stacks) + all.queues as i64 + all_most + more, 1); if less >= 0x4000000 { fair = less; WIDE_STRIDE = min(STACK_STRIDE, fair & -65536); } }
    // Where there are 256 GiB, a few arrays may be as large as they like.
    if max_pages >= 0x400000 && !stride_given { STACK_STRIDE = max(STACK_STRIDE, 0x400000000); } STACK_STRIDE = min(STACK_STRIDE, fair & -65536);
}

let GROW_PAGES: i64 = 65537;
fn link() {
    out.append("\0asm\x01\0\0\0"); fill_places();
    let threads = all.queues; let packet_type = if threads { type_number(signature_of(if small { "\x7f\x7f" } else { "\x7f\x7e" }, 1)) } else { 0 }; let packet_at = (STACKS_START + distance_of(static_stacks)); if threads { static_stacks++; }
    // Which host functions are called, and their numbers.
    var used: i32[HOST_COUNT] = [0; HOST_COUNT]; used[7] = 1; if threads { for i in 11..HOST_THREADS { used[i] = 1; } }
    for h in holes { if h.target < 0 && h.target >= H_BASE && h.target < H_BASE + HOST_COUNT { used[h.target - H_BASE] = 1; } }
    // Those of the program stand in front of those for threads.
    var count: i32 = 0; var first_import: i32 = 0;
    for i in 0..HOST_COUNT { if i == 11 { first_import = count; count += host_imports.len as i32; } if used[i] == 1 { used[i] = count; count++; } else { used[i] = -1; } }
    let stop: i64 = count; let reserve = count + 1; let own = 2 + growing as i64; let first_function = count + own;
    // What messages need, before the memory is written.
    var reasons: i64[39] = [0; 39]; for i in REASONS.len { let r = reason(i); let at = strings.len; strings.append(r); let text = text_address(at, r.len); give_place(text); reasons[i] = address_of_place(text); }
    let stop_type = type_number(signature_of("\x7f", 1)); let reserve_type = type_number(signature_of(if small { "\x7f\x7f\x7f" } else { "\x7e\x7e\x7e" }, 2)); let start_type = type_number(signature_of("", 0));
    var host_types: i64[HOST_COUNT] = [0; HOST_COUNT]; for h, i in HOST { if used[i] >= 0 { host_types[i] = type_number(host_signature(h)); } }
    // Functions of the host in the order of their declarations.
    find_import_places();
    var listed: i64[>..] = []; listed.resize(host_imports.len, 0); for place, k in import_place { listed[place] = k; }
    var import_types: i64[>..] = []; for k in listed { import_types.push(type_number(import_signature(host_imports[k].instance))); }
    for x in order { type_number(made[x].type_index); }

    unsigned(body, type_order.len);
    for t in type_order { let s = signatures[t]; body.push(0x60); unsigned(body, s.params); body.append(signature_bytes[s.start..s.start + s.params]); unsigned(body, s.results); body.append(signature_bytes[s.start + s.params..s.start + s.params + s.results]); }
    section(1);
    unsigned(body, count);
    for h, i in HOST {
        if i == 11 { for k, n in listed { name_bytes(body, "env"); name_bytes(body, name_text(host_imports[k].name)); body.push(0); unsigned(body, import_types[n]); } }
        if used[i] >= 0 { name_bytes(body, "goose"); name_bytes(body, h.name); body.push(0); unsigned(body, host_types[i]); }
    }
    section(2);
    unsigned(body, order.len + own + threads as i64); unsigned(body, stop_type); unsigned(body, reserve_type); if growing { unsigned(body, start_type); } for x in order { unsigned(body, type_numbers[made[x].type_index]); } if threads { unsigned(body, packet_type); }
    section(3);
    // All the room there can be. Only what is touched takes memory.
    let most = (STACKS_START >> 16) + (distance_of(static_stacks) >> 16) + (STACKS_ROOM >> 16); let pages = if max_pages > 0 { min(most, max_pages) } else { most };
    // In a small memory all but growable arrays is close together: wtime gives its own helpers one page.
    if max_pages > 0 && max_pages < 1024 { FRAMES_START = laid.len + STATIC_START + 15 & -16; }
    if laid.len + STATIC_START + large_bytes > FRAMES_START || STACKS_START + distance_of(static_stacks) > pages << 16 { error_at(sources[0].start, "the program doesn't fit into this memory"); stop_here(); }
    let first_pages = if growing && !threads { min((STACKS_START + distance_of(static_stacks) >> 16) + GROW_PAGES, pages) } else { pages };
    body.push(1); body.push(if small { 1 } else { 5 }); unsigned(body, first_pages); unsigned(body, pages); section(5);
    body.push(3); body.push(W64); body.push(1); put_i64(FRAMES_START); put_op(0x0b); body.push(W64); body.push(1); put_i64(STACKS_START + distance_of(static_stacks)); put_op(0x0b); body.push(W32); body.push(1); put_i32(0); put_op(0x0b); section(6);
    unsigned(body, 3 + exported.len + (if threads { 2 } else { 0 })); name_bytes(body, "memory"); body.push(2); body.push(0); name_bytes(body, "_start"); body.push(0); unsigned(body, first_function); name_bytes(body, "goose.reserve"); body.push(0); unsigned(body, reserve);
    for e in exported { name_bytes(body, name_text(e.name)); body.push(0); unsigned(body, first_function + numbers[instances[e.instance].symbol]); }
    if threads { name_bytes(body, "goose.packet_alloc"); body.push(0); unsigned(body, first_function + order.len); name_bytes(body, "goose.worker"); body.push(0); unsigned(body, first_function + numbers[instances[worker_entry].symbol]); }
    section(7);

    // Functions.
    var functions: u8[>..] = []; unsigned(functions, order.len + own + threads as i64);
    body.push(0);
    for i in REASONS.len { let r = reason(i); put_op(0x20); put_op(0); put_i32(255); put_op(I_AND); put_i32(i); put_op(I_EQ); put_op(4); put_op(0x40); if small { put_i32(reasons[i]); } else { put_i64(reasons[i]); } put_i32(r.len); put_op(0x20); put_op(0); put_i32(8); put_op(I_SHRU); put_op(0x23); put_op(2); put_op(0x20); put_op(0); put_i32(255); put_op(0x4b); put_op(0x1b); put_op(0x10); unsigned(body, used[7]); put_op(0x0b); }
    put_op(0); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    // goose.reserve(array of bytes, count): room for more at its end.
    body.push(1); body.push(1); body.push(W64); put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(8); put_op(0x22); put_op(2); put_op(0x20); put_op(1); if small { put_op(L_EXTENDU); } put_op(L_ADD); put_i64(STACK_STRIDE); put_op(0x56); put_op(4); put_op(0x40); put_i32(WHY_FULL); put_op(0x10); unsigned(body, stop); put_op(0x0b);
    put_op(0x20); put_op(0); put_op(0x20); put_op(2); put_op(0x20); put_op(1); if small { put_op(L_EXTENDU); } put_op(L_ADD); put_op(0x37); put_op(0); put_op(8);
    put_op(0x20); put_op(0); put_op(0x29); put_op(0); put_op(0); put_op(0x20); put_op(2); put_op(L_ADD); if small { put_op(I_WRAP); } put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    if growing {
        // Room for the arrays of the function that starts, and some more.
        body.push(1); body.push(2); body.push(W64); put_op(0x23); put_op(1); put_i64(16); put_op(0x88); put_i64(GROW_PAGES); put_op(L_ADD); put_op(0x3f); put_op(0); put_op(L_SUB); put_op(0x22); put_op(0);
        put_i64(pages); put_op(0x3f); put_op(0); put_op(L_SUB); put_op(0x22); put_op(1); put_op(0x20); put_op(0); put_op(0x20); put_op(1); put_op(0x54); put_op(0x1b);
        put_op(0x40); put_op(0); put_i64(-1); put_op(0x51); put_op(4); put_op(0x40); put_i32(WHY_FULL); put_op(0x10); unsigned(body, stop); put_op(0x0b); put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear();
    }
    for x in order { let m = made[x];
        body.append(heads_code[m.locals..m.locals_end]); var at: i64 = m.start;
        for k in m.first_hole..m.last_hole {
            let h = holes[k]; body.append(codes[at..m.start + h.at]); at = m.start + h.at; if h.far >= 0 { let v = if is_place(h.far) { address_of_place(h.far) } else { far_value(h.far) }; if h.target == 1 { unsigned(body, v); } else { signed(body, v); } continue; }
            if h.target == FRAMES_END || h.target == STACKS_END { signed(body, if h.target == FRAMES_END { STACKS_START } else { min(pages << 16, 1 << (if small { 32 } else { 62 })) }); continue; }
            let target: i64 = if h.target >= 0 { first_function + numbers[instances[h.target].symbol] } else if h.target == STOP_CALL { stop } else if h.target == GROW_CALL { reserve + 1 } else if h.target < H_BASE + HOST_COUNT { used[h.target - H_BASE] } else { first_import + import_place[-1 - h.target] };
            unsigned(body, target);
        }
        body.append(codes[at..m.end]); unsigned(functions, body.len); functions.append(body); body.clear();
    }
    // goose.packet_alloc(size): where the host puts a message. It is read before the next one comes.
    if threads { body.push(0); if small { put_i32((packet_at as! i32)); } else { put_i64(packet_at); } put_op(0x0b); unsigned(functions, body.len); functions.append(body); body.clear(); }
    out.push(10); unsigned(out, functions.len); out.append(functions);
    data_section();
    if with_stops { name_bytes(body, "goose.debug.v2"); stops_section(body, first_function); if body.len > 1048576 { error_at(sources[0].start, "wasm: debug map exceeds worker limit"); stop_here(); } section(0); }
    if !with_names { return; }
    var names_out: u8[>..] = []; unsigned(names_out, order.len); for x, i in order { unsigned(names_out, first_function + i); name_bytes(names_out, name_text(fns[instances[made[x].instance].f].name)); }
    name_bytes(body, "name"); body.push(1); unsigned(body, names_out.len); body.append(names_out); section(0);
}
// The image, without its longer stretches of zeros.
fn data_section() {
    var pieces = 0; var bytes: u8[>..] = []; var at = 0;
    while at < laid.len {
        if laid[at] == 0 { at++; continue; }
        var end = at; var zeros = 0;
        while end < laid.len && zeros < 12 { if laid[end] == 0 { zeros++; } else { zeros = 0; } end++; }
        end -= zeros; bytes.push(0); bytes.push(if small { 0x41 } else { 0x42 }); signed(bytes, at + STATIC_START); bytes.push(0x0b); unsigned(bytes, end - at); bytes.append(laid[at..end]); pieces++; at = end + zeros;
    }
    unsigned(body, pieces); body.append(bytes); section(11);
}
