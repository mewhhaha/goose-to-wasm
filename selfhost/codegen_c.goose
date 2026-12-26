import model;
import parallel;
import std;
import checker_rendering;
import checker_operations;
import checker_lifetimes;
import region_plan;
import codegen_c_storage;
import codegen_c_images;
import codegen_c_threads;
import codegen_c_split;
import os;

// Native C lowering shares the checked ID-based IR with the direct Wasm path.
// Runtime text contains storage/OS/formatting only; it never invokes a compiler.
let cc_runtime_header = embed_file("../native/runtime/runtime.h");
let cc_runtime_impl = embed_file("../native/runtime/runtime_impl.h");
let cc_runtime_threads = embed_file("../native/runtime/runtime_threads.h");
let cc_runtime_ext = embed_file("../native/runtime/runtime_ext.h");
let cc_runtime_os = embed_file("../native/runtime/runtime_os.h");
let cc_copy = embed_file("../native/copy.h");
let cc_runtime = embed_file("../native/storage.h");
let cc_runtime_storage_impl = embed_file("../native/storage_runtime.h");
let cc_runtime_relative = embed_file("../native/relative.h");
let cc_runtime_pools = embed_file("../native/pools.h");
let cc_runtime_slice_pool = embed_file("../native/slice_pool.h");
let cc_runtime_images = embed_file("../native/images.h");
let cc_runtime_runs = embed_file("../native/runs.h");
let cc_runtime_workers = embed_file("../native/threads.h");
let cc_runtime_compiler_watch = embed_file("../native/compiler_watch.h");
let cc_runtime_compiler_daemon = embed_file("../native/compiler_daemon.h");
let cc_runtime_compiler_sha = embed_file("../native/compiler_sha.h");
let cc_runtime_compiler_editor = embed_file("../native/compiler_editor.h");
let cc_runtime_compiler_parallel = embed_file("../native/compiler_parallel.h");
let cc_runtime_units = embed_file("../native/units.h");
let cc_runtime_unit = embed_file("../native/runtime_unit.h");
// units.h's G_SLICES: a function's slice is where it starts among that many equal byte shares.
let CC_SLICES: i64 = 840;

// defers/abandons: stack heights the exit runs back down to (§§4.4, 6.6).
struct CcExit { node: i64, done: i64, again: i64 = -1, result: i64 = -1, type_id: i64 = TYPE_VOID, regions: i64 = 0, again_regions: i64 = 0, publications: i64 = -1, self_build_depth: i64 = 0, defers: i64 = 0, abandons: i64 = 0 }
struct CcScratchWord { value: i64 }
struct CcSliceCursor { symbol: i64, address: i64 }
struct CcAbandon { address: i64, type_id: i64 }
root struct CcBodyScratch {
    body: u8[>..] = [], exits: CcExit[>..] = [], work: CcScratchWord[>..] = [], temp_regions: i64[>..] = [],
    destinations: CcDestination[>..] = [], receiving: CcReceiving[>..] = [], indirect: i64[>..] = [],
    fills: CcFill[>..] = [], channels: CcChannels[>..] = [], cursors: CcCursor[>..] = [],
    slice_cursors: CcSliceCursor[>..] = [], abandons: CcAbandon[>..] = [],
    defers: CcScratchWord[>..] = [], sites: i64[>..] = [], origins: i64[>..] = [], stages: CcScratchWord[>..] = [], pub_stack: CcScratchWord[>..] = [],
}
fn cc_scratch_reset(sc: CcBodyScratch&) {
    sc.body.clear(); sc.exits.clear(); sc.work.clear(); sc.temp_regions.clear();
    sc.destinations.clear(); sc.receiving.clear(); sc.indirect.clear();
    sc.fills.clear(); sc.channels.clear(); sc.cursors.clear();
    sc.slice_cursors.clear(); sc.abandons.clear();
    sc.defers.clear(); sc.sites.clear(); sc.origins.clear(); sc.stages.clear(); sc.pub_stack.clear();
}
struct CcPathOffset { offset: i64 }
struct CcEmitLayout {
    packed_structs: const bool[:], field_indices: const i32[:], needs_env: const bool[:],
    emittable: const i32[:], path_text: const u8[>..]&, path_offsets: const CcPathOffset[:],
    threads: bool = false,
}
struct CcBody {
    out: u8[>..]&, exits: CcExit[>..]&, work: CcScratchWord[>..]&, function: i64 = -1,
    natural_members: bool = false,
    publications_used: bool = false, fixed_alloc_used: bool = false, has_indirect_call: bool = false,
    serial: i64 = 0, has_self_runs: bool = false, self_build_depth: i64 = 0,
    region_live: i64 = 0, region_peak: i64 = 0, function_index: i64 = -1, active_node: i64 = -1, receiver: i64 = -1,
    calls: RegionCall[>..]&, temp_regions: i64[>..]&, destinations: CcDestination[>..]&, receiving: CcReceiving[>..]&, fills: CcFill[>..]&, indirect: i64[>..]&, channels: CcChannels[>..]&, cursors: CcCursor[>..]&, slice_cursors: CcSliceCursor[>..]&, abandons: CcAbandon[>..]&, result_ref: i64 = -1, self_images: bool&,
    // The `defer` statements of the blocks being emitted, in registration
    // order (§6.6): an exit emits the bodies above its height, latest first.
    defers: CcScratchWord[>..]&, running_defers: i64 = 0,
    // The places this body's calls pass located callees, by g_sites index.
    sites: i64[>..]&, origins: i64[>..]&,
    // (destination, stage, type, note, exit depth) of each staged exit value
    // being built (cc_stage).
    stages: CcScratchWord[>..]&,
    // Saved g_publication_top variable serials for enclosing publication-capable
    // cc_construct_into scopes so early exits restore g_publication_top only when needed.
    pub_stack: CcScratchWord[>..]&,
    // Precomputed per-program tables (packed structs, packed field ordinals,
    // and functions that require a GClosure *g_env parameter).
    layout: CcEmitLayout,
    // Whether a return can land in this function, and how many image stages
    // it notes for rewinding there (cc_stage_caught).
    catches: bool = false, stage_marks: i64 = 0,
    // §7.16 coroutine resume function state (coro_inst < 0 for normal functions).
    coro_inst: i64 = -1, coro_yields: i64 = 0,
}
fn cc_region_slot(f: CcBody&, width: i64) -> i64 {
    let slot = f.region_live; f.region_live += width;
    if f.region_live > f.region_peak { f.region_peak = f.region_live; }
    cc_text(f.out, "g_region_base=g_base+"); cc_number(f.out, f.region_live); cc_text(f.out, ";\n");
    return slot;
}
fn cc_region_argument(f: CcBody&, slot: i64) {
    cc_text(f.out, "g_base+"); cc_number(f.out, slot);
}
fn cc_region_call(f: CcBody&, function: i64, node: i64) {
    if function >= 0 {
        f.calls.push(RegionCall { caller: f.function_index, callee: function, live: f.region_live, node: node });
    }
}
fn cc_raw_array(f: CcBody&, name: const u8[:], id: i64) {
    let slot = cc_region_slot(f, 1);
    cc_text(f.out, "GArray "); cc_id(f.out, name, id); cc_text(f.out, "=g_array("); cc_region_argument(f, slot); cc_text(f.out, ");\n");
}
// Bind storage in the declaring scope. Only the descriptor's address
// escapes to aliases, including captures and whole-owner parameters.
fn cc_bind_root(p: Program&, out: u8[>..]&, ty: i64, name: const u8[:], id: i64, global: bool = false) {
    if !root_struct_type(p, ty) { return; }
    var field = p.nodes[p.types[ty].declaration].first; var index = 0;
    while field >= 0 {
        let n = p.nodes[field];
        if (n.flags & F_PAD) == 0 {
            let bytes = cc_root_component_size(p, n.type_id);
            if global { cc_text(out, "static "); }
            out.format("_Alignas(16) unsigned char g_field_", name, id, "_", index, "[", bytes, "]={0};\n",
                       name, id, ".fields[", index, "]=g_ref(g_field_", name, id, "_", index, ");\n");
            index++;
        }
        field = n.next;
    }
}
fn cc_seed(p: Program&, f: CcBody&, type_id: i64, name: const u8[:], id: i64) {
    cc_bind_root(p, f.out, type_id, name, id);
    let width = cc_region_width(p, type_id); if width == 0 { return; }
    let slot = cc_region_slot(f, width);
    cc_id(f.out, "g_init_", type_id); cc_text(f.out, "(g_ref(&"); cc_id(f.out, name, id); cc_text(f.out, "),");
    cc_region_argument(f, slot); cc_text(f.out, ");\n");
    if same_bytes(name, "g_v") {
        while f.temp_regions.len <= id { f.temp_regions.push(-1); }
        f.temp_regions[id] = slot;
    }
}
fn cc_restore(f: CcBody&, live: i64) {
    if f.region_live <= live { return; }
    cc_text(f.out, "g_restore_regions(g_base+"); cc_number(f.out, live); cc_text(f.out, ","); cc_number(f.out, f.region_live - live);
    cc_text(f.out, ",g_watermarks+"); cc_number(f.out, live); cc_text(f.out, ");\n");
}
// Mark or abandon every resizable array inside `address` of `type_id` (§4.4).
recursive fn cc_emit_region_action(p: Program&, f: CcBody&, address: i64, type_id: i64, keep: bool) {
    if type_id < 0 || cc_region_width(p, type_id) == 0 || cc_self_run(p, type_id) || cc_image_type(p, type_id) { return; }
    if cc_owner(p, type_id) {
        if keep { cc_text(f.out, "g_keep_array("); } else { cc_text(f.out, "g_array_abandon("); }
        cc_id(f.out, "g_v", address); cc_text(f.out, ");\n");
        return;
    }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_STRUCT && t.declaration >= 0 {
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let fn_node: const Node& = p.nodes[field];
            if (fn_node.flags & F_PAD) == 0 && cc_region_width(p, fn_node.type_id) > 0 {
                let ref = cc_ref_start(f);
                if root_struct_type(p, type_id) { cc_text(f.out, "g_component("); } else { cc_text(f.out, "g_offset("); }
                cc_id(f.out, "g_v", address); cc_text(f.out, ",");
                cc_number(f.out, cc_field_offset(p, type_id, field)); cc_text(f.out, ");\n");
                cc_emit_region_action(p, f, ref, fn_node.type_id, keep);
            }
            field = fn_node.next;
        }
    } else if t.kind == TY_TUPLE {
        var field = t.first; var ordinal = 0;
        while field >= 0 {
            let ft = p.nodes[field].type_id;
            if cc_region_width(p, ft) > 0 {
                let ref = cc_channel_target(p, f, address, type_id, ordinal);
                cc_emit_region_action(p, f, ref, ft, keep);
            }
            ordinal++; field = p.nodes[field].next;
        }
    } else if t.kind == TY_ARRAY && t.array_kind == A_FIXED && t.count > 0 && cc_region_width(p, t.element) > 0 {
        let idx = f.serial; f.serial++;
        let stride = cc_frame_size(p, t.element);
        f.out.format("for(int64_t g_ai", idx, "=0;g_ai", idx, "<", t.count, ";g_ai", idx, "++){\n");
        let ref = cc_ref_start(f);
        f.out.format("g_offset(g_v", address, ",g_ai", idx, "*", stride, ");\n");
        cc_emit_region_action(p, f, ref, t.element, keep);
        cc_text(f.out, "}\n");
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        cc_text(f.out, "switch(g_read_length(g_address("); cc_id(f.out, "g_v", address);
        cc_text(f.out, "),"); cc_number(f.out, t.length_storage); cc_text(f.out, ")){\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id;
            if cc_region_width(p, payload) > 0 {
                cc_text(f.out, "case "); cc_number(f.out, p.nodes[variant].integer); cc_text(f.out, ":{\n");
                let ref = cc_ref_start(f);
                cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", address); cc_text(f.out, ",");
                cc_number(f.out, t.length_storage); cc_text(f.out, ");\n");
                cc_emit_region_action(p, f, ref, payload, keep);
                cc_text(f.out, "break;}\n");
            }
            variant = p.nodes[variant].next;
        }
        cc_text(f.out, "default:break;}\n");
    }
}
fn cc_run_abandons(p: Program&, f: CcBody&, mark: i64) {
    var index = f.abandons.len;
    while index > mark {
        index -= 1;
        let item = f.abandons[index];
        cc_emit_region_action(p, f, item.address, item.type_id, false);
    }
}
// One run of each `defer` body registered above mark, latest first (§6.6):
// its statements as written, in a C block of their own, at an exit of its
// block. The body cannot leave, so the exit goes on after it.
recursive fn cc_run_defers(p: Program&, f: CcBody&, mark: i64) {
    var index = f.defers.len;
    f.running_defers += 1;
    while index > mark {
        index -= 1;
        let statement_mark = f.region_live;
        cc_expr(p, f, p.nodes[f.defers[index].value].right);
        cc_restore(f, statement_mark); f.region_live = statement_mark;
    }
    f.running_defers -= 1;
}
// Propagate through normal epilogues (§7.9). A defer may call other
// functions, so suspend the in-flight return while running its body.
recursive fn cc_propagate(p: Program&, f: CcBody&, function: i64) {
    if f.function < 0 || f.running_defers > 0 { return; }
    if function >= 0 {
        if (p.nodes[function].flags & F_UNWINDS) == 0 { return; }
    } else if (p.nodes[f.function].flags & F_UNWINDS) == 0 { return; }
    cc_text(f.out, "if(__builtin_expect(g_throw_target!=0,0)){\n");
    cc_run_abandons(p, f, 0);
    if f.defers.len > 0 {
        cc_text(f.out, "int64_t g_pending=g_throw_target;g_throw_target=0;uint64_t g_saved_keep=g_keep_gen;g_keep_gen=0;\n");
        cc_run_defers(p, f, 0);
        cc_text(f.out, "g_keep_gen=g_saved_keep;g_throw_target=g_pending;\n");
    }
    cc_text(f.out, "goto g_return;}\n");
}
fn cc_map_value(p: Program&, f: CcBody&, type_id: i64, value: i64, target: i64) {
    let width = cc_region_width(p, type_id); if width == 0 { return; }
    f.publications_used = true;
    let links = f.serial; f.serial++;
    cc_id(f.out, "GPublication g_links", links); cc_text(f.out, "["); cc_number(f.out, width); cc_text(f.out, "];\n");
    cc_id(f.out, "g_map_", type_id); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", value); cc_text(f.out, "),");
    cc_id(f.out, "g_v", target); cc_text(f.out, ","); cc_id(f.out, "g_links", links); cc_text(f.out, ");\n");
}
fn cc_alias_temp(p: Program&, f: CcBody&, type_id: i64, target: i64) -> i64 {
    let id = f.serial; f.serial++; cc_text(f.out, "#define "); cc_id(f.out, "g_v", id); cc_text(f.out, " (*("); cc_type(f.out, type_id);
    cc_text(f.out, "*)g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, "))\n"); f.indirect.push(id);
    if cc_self_run(p, type_id) {
        let capability = cc_run_require(p, f, target, f.function);
        f.channels.push(CcChannels { value: id, address: target, run_capability: capability });
    }
    return id;
}
fn cc_alias_symbol(p: Program&, out: u8[>..]&, symbol: i64, target: i64) {
    cc_undef(out, "g_s", symbol); cc_text(out, "#define "); cc_id(out, "g_s", symbol); cc_text(out, " (*("); cc_type(out, p.symbols[symbol].type_id);
    cc_text(out, "*)g_address("); cc_id(out, "g_v", target); cc_text(out, "))\n");
}
fn cc_run_capability(f: CcBody&, address: i64) -> i64 {
    if address < 0 { return -1; }
    for item in f.channels { if item.address == address && item.run_capability >= 0 { return item.run_capability; } }
    return -1;
}
fn cc_run_bind(f: CcBody&, value: i64, address: i64, root: const u8[:], id: i64 = -1) -> i64 {
    let capability = f.serial; f.serial++;
    cc_id(f.out, "GRunRoot *g_run_cap", capability); cc_text(f.out, "="); cc_text(f.out, root);
    if id >= 0 { cc_number(f.out, id); } cc_text(f.out, ";\n");
    f.channels.push(CcChannels { value: value, address: address, run_capability: capability }); return capability;
}
fn cc_run_require(p: Program&, f: CcBody&, address: i64, node: i64) -> i64 {
    let capability = cc_run_capability(f, address);
    if capability < 0 { cc_fail(p, node, "c: variable-relative run has no proved root capability"); }
    return capability;
}
fn cc_run_skip(p: Program&, f: CcBody&, array: i64) {
    cc_id(f.out, "g_self_skip_", p.types[array].element);
}
fn cc_channels_address(f: CcBody&, value: i64) -> i64 {
    if value < 0 { return -1; }
    for item in f.channels { if item.value == value { return item.address; } } return -1;
}
fn cc_channels_place(f: CcBody&, address: i64) -> bool {
    for item in f.channels { if item.address == address && item.run_capability < 0 { return true; } } return false;
}
fn cc_channel_target(p: Program&, f: CcBody&, address: i64, type_id: i64, ordinal: i64) -> i64 {
    let target = cc_ref_temp(f); cc_set(f, target);
    if cc_channels_place(f, address) {
        cc_text(f.out, "((GRef*)g_address("); cc_id(f.out, "g_v", address); cc_text(f.out, "))["); cc_number(f.out, ordinal); cc_text(f.out, "];\n");
    } else {
        cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", address); cc_text(f.out, ",offsetof("); cc_type(f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "f", ordinal); cc_text(f.out, "));\n");
    }
    return target;
}
recursive fn cc_tuple_value(p: Program&, f: CcBody&, value: i64, type_id: i64, ordinal: i64) -> i64 {
    var field = p.types[type_id].first; for index in 0..ordinal { field = p.nodes[field].next; }
    let address = cc_temporary_ref(f, value); let target = cc_channel_target(p, f, address, type_id, ordinal);
    return cc_read(p, f, CcPlace { type_id: p.nodes[field].type_id, address: target, form: CC_REGISTER }, p.nodes[field].type_id, -1);
}
fn cc_tuple_result(p: Program&, f: CcBody&, node: i64, type_id: i64) -> i64 {
    let receives = cc_tuple_channels(p, type_id) && f.receiver >= 0 && f.active_node == node && cc_queue_same(p, f.destinations[f.receiver].type_id, type_id);
    // A component whose channel names a destination is built there, so the
    // temporary's own storage for it is never written or read: when every
    // component owning regions is received, the temporary takes no region,
    // and a forwarded recursive call (`return f(n - 1)`) retains none.
    var seed = false; var field = p.types[type_id].first; var ordinal = 0;
    while field >= 0 && !seed {
        if cc_region_width(p, p.nodes[field].type_id) > 0 && !receives {
            var received = false;
            for item in f.receiving {
                if cc_tuple_channels(p, type_id) && item.call >= 0 && item.call == node && item.ordinal == ordinal && cc_queue_same(p, f.destinations[item.destination].type_id, p.nodes[field].type_id) { received = true; }
            }
            seed = !received;
        }
        field = p.nodes[field].next; ordinal++;
    }
    let result = cc_temp(p, f, type_id, true, seed); let raw = f.serial; f.serial++;
    cc_id(f.out, "GRef g_channels", raw); cc_text(f.out, "["); cc_number(f.out, p.types[type_id].count); cc_text(f.out, "];\n");
    var receiving = -1;
    if receives { receiving = f.destinations[f.receiver].header; f.active_node = -1; }
    field = p.types[type_id].first; ordinal = 0;
    while field >= 0 {
        var target = -1;
        if receiving >= 0 { target = cc_channel_target(p, f, receiving, type_id, ordinal); }
        for item in f.receiving {
            if cc_tuple_channels(p, type_id) && item.call >= 0 && item.call == node && item.ordinal == ordinal && cc_queue_same(p, f.destinations[item.destination].type_id, p.nodes[field].type_id) {
                target = f.destinations[item.destination].header;
            }
        }
        cc_id(f.out, "g_channels", raw); cc_text(f.out, "["); cc_number(f.out, ordinal); cc_text(f.out, "]=");
        if target >= 0 { cc_id(f.out, "g_v", target); }
        else { cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_v", result); cc_id(f.out, ".f", ordinal); cc_text(f.out, ")"); }
        cc_text(f.out, ";\n"); field = p.nodes[field].next; ordinal++;
    }
    let address = cc_ref_temp(f); cc_set(f, address); cc_text(f.out, "g_ref("); cc_id(f.out, "g_channels", raw); cc_text(f.out, ");\n");
    f.channels.push(CcChannels { value: result, address: address }); return result;
}
fn cc_result_temp(p: Program&, f: CcBody&, node: i64, type_id: i64) -> i64 {
    if cc_kind(p, type_id) == TY_TUPLE { return cc_tuple_result(p, f, node, type_id); }
    if f.receiver >= 0 && f.active_node == node && cc_result_location(p, type_id) && cc_queue_same(p, f.destinations[f.receiver].type_id, type_id) {
        let target = f.destinations[f.receiver].header; f.active_node = -1; return cc_alias_temp(p, f, type_id, target);
    }
    if f.receiver < 0 || f.active_node != node || f.destinations[f.receiver].type_id != type_id || cc_region_width(p, type_id) == 0 || cc_kind(p, type_id) == TY_ENUM {
        return cc_temp(p, f, type_id);
    }
    let target = f.destinations[f.receiver].header; f.active_node = -1;
    // The append run is already a writable local at the destination address.
    if f.destinations[f.receiver].run_value >= 0 { return f.destinations[f.receiver].run_value; }
    let result = cc_temp(p, f, type_id, true, false);
    cc_set(f, result); cc_id(f.out, "g_load_", type_id); cc_text(f.out, "("); cc_id(f.out, "g_v", target); cc_text(f.out, ");\n");
    cc_map_value(p, f, type_id, result, target);
    return result;
}
fn cc_diverges(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    return (n.flags & F_DIVERGES) != 0 || n.kind == N_RETURN || n.kind == N_BREAK || n.kind == N_CONTINUE;
}
recursive fn cc_construct_into(p: Program&, f: CcBody&, node: i64, type_id: i64, target: i64, form: i64 = 0, need_value: bool = false, nonnull: bool = false, run_value: i64 = -1) -> i64 {
    if node >= 0 && cc_diverges(p, node) { cc_expr(p, f, node); return -1; }
    if node >= 0 && form == 0 && cc_owner(p, type_id) && !cc_self_run(p, type_id) && !cc_image_type(p, type_id) &&
       p.nodes[node].kind == N_ARRAY && p.nodes[node].first < 0 && p.nodes[node].right < 0 && p.nodes[node].third < 0 {
        if nonnull { f.out.format("g_set_len_nn(g_v", target, ",", cc_array_kind(p, type_id), ",-1,0,0);\n"); }
        else { f.out.format("g_set_len(g_v", target, ",", cc_array_kind(p, type_id), ",-1,0,0);\n"); }
        if need_value { return cc_load(p, f, target, type_id, true); }
        return -1;
    }
    let previous = f.receiver; let active = f.active_node; let destination = f.destinations.len;

    if cc_self_run(p, type_id) && cc_run_require(p, f, target, node) < 0 { return -1; }
    f.destinations.push(CcDestination { type_id: type_id, header: target, run_value: run_value });
    f.receiver = destination; f.active_node = node;
    let needs_pub = run_value < 0 && cc_region_width(p, type_id) > 0 && cc_kind(p, type_id) != TY_ENUM && !cc_result_location(p, type_id);
    var publications = -1;
    if needs_pub {
        publications = f.serial; f.serial++;
        cc_id(f.out, "GPublication *g_saved_publications", publications); cc_text(f.out, "=g_publication_top;\n");
        f.pub_stack.push(CcScratchWord { value: publications });
    }
    var value = -1;
    if node < 0 { value = cc_default(p, f, type_id); } else { value = cc_to(p, f, node, type_id); }
    if value >= 0 && value != run_value { cc_write(p, f, CcPlace { type_id: type_id, address: target, form: form, nonnull: nonnull }, value, node); }
    if needs_pub {
        f.pub_stack.pop();
        cc_text(f.out, "g_publication_top="); cc_id(f.out, "g_saved_publications", publications); cc_text(f.out, ";\n");
    }
    f.receiver = previous; f.active_node = active;
    return value;
}
fn cc_bind_named_results(p: Program&, f: CcBody&, node: i64, type_id: i64, target: i64) {
    let n: const Node& = p.nodes[node];
    if n.kind == N_FUNCTION_VALUE { return; }
    if n.kind == N_BLOCK {
        let origin = node_origin(p, node);
        if origin < 0 || p.nodes[origin].kind != N_FUNCTION { return; }
    }
    var binding = node_named_results(p, node);
    while binding >= 0 {
        let b: const Node& = p.nodes[binding]; var result_type = type_id; var field = -1;
        if cc_kind(p, type_id) == TY_TUPLE {
            field = p.types[type_id].first;
            for index in 0..b.integer { if field >= 0 { field = p.nodes[field].next; } }
            if field < 0 { binding = b.next; continue; } result_type = p.nodes[field].type_id;
        }
        if b.symbol >= 0 && result_type == p.symbols[b.symbol].type_id && (cc_region_width(p, result_type) > 0 || cc_result_location(p, result_type)) {
            let original = p.symbols[b.symbol].node;
            if original >= 0 && ((p.nodes[original].flags & F_INLINED_PARAM) != 0 || node_origin(p, original) >= 0 && p.nodes[node_origin(p, original)].kind == N_PARAM) { binding = b.next; continue; }
            var header = target;
            if field >= 0 {
                header = cc_channel_target(p, f, target, type_id, b.integer);
            }
            let destination = f.destinations.len;
            f.destinations.push(CcDestination { type_id: result_type, header: header });
            f.receiving.push(CcReceiving { ordinal: b.integer, destination: destination, symbol: b.symbol });
        }
        binding = b.next;
    }
}
// How an exit's value is staged for a result of this type: 1 a growable
// array of fixed-size elements, 2 a struct or array value image, else 0 (the
// value is built in its destination as before).
fn cc_stage_kind(p: Program&, type_id: i64) -> i64 {
    if type_id < 0 { return 0; } let kind = cc_kind(p, type_id);
    if kind == TY_ARRAY && (p.types[type_id].array_kind == A_GROW || p.types[type_id].array_kind == A_GROWSHRINK) {
        if cc_self_run(p, type_id) || cc_size_class(p, p.types[type_id].element) != 0 { return 0; } return 1;
    }
    if cc_image_type(p, type_id) { return 2; }
    return 0;
}
fn cc_ordinal_type(p: Program&, type_id: i64, ordinal: i64) -> i64 {
    if cc_kind(p, type_id) != TY_TUPLE { return type_id; }
    var field = p.types[type_id].first;
    for index in 0..ordinal { if field >= 0 { field = p.nodes[field].next; } }
    if field < 0 { return -1; } return p.nodes[field].type_id;
}
// Whether the values `first` (and those after it) for a result of this type
// are built in stages: some ordinal's type is staged, and each value is
// written separately rather than by one producer of the whole tuple.
fn cc_exit_staged(p: Program&, type_id: i64, first: i64) -> bool {
    if cc_kind(p, type_id) != TY_TUPLE { return cc_stage_kind(p, type_id) != 0; }
    if first < 0 || p.nodes[first].next < 0 && cc_kind(p, p.nodes[first].type_id) == TY_TUPLE { return false; }
    for ordinal in 0..p.types[type_id].count { if cc_stage_kind(p, cc_ordinal_type(p, type_id, ordinal)) != 0 { return true; } }
    return false;
}
// Whether building the values `first` (and those after it) can be left
// through a return, or a break or continue to a block or loop outside them,
// as a function inlined into its own exit's target leaves (§7.3 Exits).
fn cc_values_leave(p: Program&, first: i64) -> bool { return cc_leaves(p, first, true, false); }
// Whether a whole assignment of a region-owning value can be left while the
// new contents are built: through a jump out of it, or a call a return may
// leave (§§4.4, 7.9, mark_unwinding_functions).
fn cc_assignment_left(p: Program&, f: CcBody&, type_id: i64, right: i64) -> bool {
    if right < 0 || cc_region_width(p, type_id) == 0 || cc_self_run(p, type_id) || cc_image_type(p, type_id) { return false; }
    if cc_leaves(p, right, false, false) { return true; }
    if f.function < 0 { return false; }
    return (p.nodes[f.function].flags & F_UNWINDS) != 0 && cc_leaves(p, right, false, true);
}
// The walk behind cc_values_leave; with `calls`, a call that a return may
// leave counts too (in a function such a return may leave, so an indirect
// call can).
fn cc_leaves(p: Program&, first: i64, siblings: bool, calls: bool) -> bool {
    var work: i64[>..] = []; var inside: i64[>..] = []; var jumps: i64[>..] = []; var loops = false;
    work.push(first);
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; } let n: const Node& = p.nodes[id];
        if n.next >= 0 && (siblings || id != first) { work.push(n.next); }
        if n.kind == N_FUNCTION || n.kind == N_IMPORT || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_PATTERN { continue; }
        if n.kind == N_RETURN { return true; }
        if calls && n.kind == N_CALL {
            if (n.flags & F_DISPATCH) != 0 {
                var arm = n.third;
                while arm >= 0 {
                    let symbol = p.nodes[arm].symbol;
                    if symbol >= 0 && p.symbols[symbol].node >= 0 && (p.nodes[p.symbols[symbol].node].flags & F_UNWINDS) != 0 { return true; }
                    arm = p.nodes[arm].next;
                }
            } else if n.symbol >= 0 {
                let callee = p.symbols[n.symbol];
                if (callee.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && callee.node >= 0 && (p.nodes[callee.node].flags & F_UNWINDS) != 0 { return true; }
            } else { return true; }
        }
        if n.kind == N_BREAK || n.kind == N_CONTINUE { jumps.push(id); }
        if n.kind == N_WHILE || n.kind == N_FOR || n.kind == N_LOOP || n.kind == N_CONST_FOR { loops = true; }
        inside.push(id);
        for child in [n.first, n.left, n.right, n.third] { if child >= 0 { work.push(child); } }
    }
    for jump in jumps {
        let target = p.nodes[jump].symbol;
        if target < 0 { if !loops { return true; } continue; }
        var found = false; for id in inside { if id == target { found = true; break; } }
        if !found { return true; }
    }
    return false;
}
// A private header for an exit's value behind what its destination's region
// holds: a growable array placed at the region's top (or unplaced, before the
// region is reserved), or an image starting there. Nothing links it to the
// destination, so a cancelled exit leaves the destination as it was. An image
// stage in a function that catches returns is noted, so that a return caught
// there while the stage is built can move the region's top back
// (cc_stage_caught).
fn cc_stage(p: Program&, f: CcBody&, type_id: i64, header: i64) -> i64 {
    let raw = f.serial; f.serial++;
    cc_type(f.out, type_id); cc_id(f.out, " g_stage", raw); cc_id(f.out, ";memcpy(&g_stage", raw); cc_id(f.out, ",g_address(g_v", header);
    cc_id(f.out, "),sizeof g_stage", raw); cc_text(f.out, ");\n");
    var mark = -1;
    if cc_stage_kind(p, type_id) == 1 {
        cc_id(f.out, "{GArray g_staged;memcpy(&g_staged,&g_stage", raw); cc_text(f.out, ",sizeof g_staged);g_staged.len=0;");
        cc_text(f.out, "if(g_staged.region && g_staged.region->base)g_staged.data=g_staged.region->stack.top;else g_staged.data=&g_empty_byte;");
        cc_id(f.out, "memcpy(&g_stage", raw); cc_text(f.out, ",&g_staged,sizeof g_staged);}\n");
    } else {
        cc_id(f.out, "{GImage g_staged;memcpy(&g_staged,&g_stage", raw); cc_text(f.out, ",sizeof g_staged);");
        cc_text(f.out, "if(!g_staged.region || !g_staged.region->base)g_panic(\"image has no receiving region\");g_staged.base=g_staged.end=g_staged.region->stack.top;");
        if f.catches {
            mark = f.stage_marks; f.stage_marks++;
            cc_id(f.out, "g_stage_regions[", mark); cc_id(f.out, "]=g_staged.region;g_stage_tops[", mark); cc_id(f.out, "]=g_staged.base;g_stage_headers[", mark);
            cc_id(f.out, "]=g_v", header); cc_id(f.out, ";g_stage_selves[", mark); cc_id(f.out, "]=g_ref(&g_stage", raw); cc_text(f.out, ");");
        }
        cc_id(f.out, "memcpy(&g_stage", raw); cc_text(f.out, ",&g_staged,sizeof g_staged);}\n");
    }
    let ref = cc_ref_temp(f); cc_set(f, ref); cc_id(f.out, "g_ref(&g_stage", raw); cc_text(f.out, ");\n");
    f.stages.push(CcScratchWord { value: header }); f.stages.push(CcScratchWord { value: ref }); f.stages.push(CcScratchWord { value: type_id }); f.stages.push(CcScratchWord { value: mark }); f.stages.push(CcScratchWord { value: f.exits.len });
    return ref;
}
// Before a jump out of the stages begun inside exit `depth`: drops their
// notes, so that a return caught later does not rewind what was built since.
fn cc_stage_leave(p: Program&, f: CcBody&, depth: i64) {
    var index = f.stages.len;
    while index > 0 {
        index -= 5;
        if f.stages[index + 4].value > depth && f.stages[index + 3].value >= 0 { cc_id(f.out, "g_stage_regions[", f.stages[index + 3].value); cc_text(f.out, "]=NULL;\n"); }
    }
}
// Where a return lands in a function with noted stages: each image stage
// still being built, unless it is built into another such stage, has the top
// of its region moved back to where it began, or to the end of its
// destination's value when that lies further, so that what the abandoned
// stage wrote does not stay behind what is built there next.
fn cc_stage_caught(f: CcBody&, out: u8[>..]&) {
    out.format("for(int g_k=0;g_k<", f.stage_marks, ";g_k++){GRegion *g_r=g_stage_regions[g_k];if(!g_r)continue;int g_nested=0;\n",
        "for(int g_j=0;g_j<", f.stage_marks, ";g_j++)if(g_stage_regions[g_j] && g_stage_selves[g_j]==g_stage_headers[g_k])g_nested=1;\n",
        "if(g_nested)continue;unsigned char *g_t=g_stage_tops[g_k];GImage g_d;memcpy(&g_d,g_address(g_stage_headers[g_k]),sizeof g_d);\n",
        "if(g_d.region==g_r && g_d.end>g_t)g_t=g_d.end;if(g_r->stack.top>g_t)g_r->stack.top=g_t;}\n");
}
// The values of an exit: each ordinal of a staged type is built in a stage
// and, once every value is built, moved into its destination (§7.3 Exits).
// Otherwise as cc_values. A single value lands in `target` itself, so its
// caller stores nothing more.
recursive fn cc_staged_values(p: Program&, f: CcBody&, first: i64, type_id: i64, target: i64) -> i64 {
    let start = f.stages.len; var result = -1;
    if cc_kind(p, type_id) != TY_TUPLE {
        let stage = cc_stage(p, f, type_id, target);
        result = cc_construct_into(p, f, first, type_id, stage, 0, true);
        if result < 0 { f.stages.resize(start); return -1; }
    } else {
        var part = p.types[type_id].first; var value = first; var ordinal = 0;
        while part >= 0 && value >= 0 {
            let part_type = p.nodes[part].type_id; let header = cc_channel_target(p, f, target, type_id, ordinal); var into = header;
            if cc_stage_kind(p, part_type) != 0 { into = cc_stage(p, f, part_type, header); }
            cc_construct_into(p, f, value, part_type, into, cc_value_form(p, part_type));
            if cc_diverges(p, value) && p.nodes[value].next >= 0 { f.stages.resize(start); return -1; }
            ordinal++; part = p.nodes[part].next; value = p.nodes[value].next;
        }
        if part >= 0 || value >= 0 { cc_fail(p, first, "c: return value arity mismatch"); }
        result = cc_temp(p, f, type_id, true, false); f.channels.push(CcChannels { value: result, address: target });
    }
    var index = start;
    while index < f.stages.len {
        let part_type = f.stages[index + 2].value;
        cc_id(f.out, "g_store_", part_type); cc_id(f.out, "(g_v", f.stages[index].value); cc_text(f.out, ",*("); cc_type(f.out, part_type);
        cc_text(f.out, "*)g_address("); cc_id(f.out, "g_v", f.stages[index + 1].value); cc_text(f.out, "));\n");
        if f.stages[index + 3].value >= 0 { cc_id(f.out, "g_stage_regions[", f.stages[index + 3].value); cc_text(f.out, "]=NULL;\n"); }
        index += 5;
    }
    f.stages.resize(start); return result;
}
fn cc_seed_symbol(p: Program&, f: CcBody&, symbol: i64) {
    let type_id = p.symbols[symbol].type_id; var index = f.receiving.len;
    while index > 0 {
        index--;
        let receiving = f.receiving[index];
        if receiving.symbol != symbol { continue; }
        let target = f.destinations[receiving.destination].header;
        if cc_result_location(p, type_id) { cc_alias_symbol(p, f.out, symbol, target); return; }
        cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_s", symbol); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, "),sizeof("); cc_type(f.out, type_id); cc_text(f.out, "));\n");
        return;
    }
    cc_seed(p, f, type_id, "g_s", symbol);
    let mode = cc_pool_mode(p, symbol);
    if mode > 0 {
        let slot = cc_region_slot(f, 1); cc_text(f.out, "g_pool_init(g_ref(&"); cc_id(f.out, "g_s", symbol); cc_text(f.out, "),");
        cc_region_argument(f, slot); cc_text(f.out, ","); cc_number(f.out, mode); cc_text(f.out, ");\n");
    }
}
fn cc_emit_map(p: Program&, out: u8[>..]&, id: i64) {
    if cc_self_run(p, id) { out.format("static void g_map_", id, "(GRef source,GRef target,GPublication *links){(void)links;if(source!=target)g_panic(\"run publication requires typed receiving capability\");}\n"); return; }
    let width = cc_region_width(p, id); if width == 0 { return; } let t: const Type& = p.types[id];
    cc_id(out, "static void g_map_", id); cc_text(out, "(GRef source,GRef target,GPublication *links){\n");
    if root_struct_type(p, id) { cc_text(out, "(void)source;(void)target;(void)links;\n"); }
    else if cc_owner(p, id) || cc_image_type(p, id) { cc_text(out, "g_map_header(links,source,target);\n"); }
    else if t.kind == TY_STRUCT && t.declaration >= 0 {
        var field = p.nodes[t.declaration].first; var offset = 0;
        while field >= 0 {
            let n: const Node& = p.nodes[field]; let count = cc_region_width(p, n.type_id);
            if count > 0 && (n.flags & F_PAD) == 0 {
                cc_id(out, "g_map_", n.type_id); cc_text(out, "(g_offset(source,"); cc_number(out, cc_field_offset(p, id, field));
                cc_text(out, "),g_offset(target,"); cc_number(out, cc_field_offset(p, id, field)); cc_text(out, "),links+"); cc_number(out, offset); cc_text(out, ");\n"); offset += count;
            }
            field = n.next;
        }
    } else if t.kind == TY_TUPLE {
        var field = t.first; var ordinal = 0; var offset = 0;
        while field >= 0 {
            let count = cc_region_width(p, p.nodes[field].type_id);
            if count > 0 {
                cc_id(out, "g_map_", p.nodes[field].type_id); cc_text(out, "(g_offset(source,offsetof("); cc_type(out, id); cc_text(out, ","); cc_id(out, "f", ordinal);
                cc_text(out, ")),g_offset(target,offsetof("); cc_type(out, id); cc_text(out, ","); cc_id(out, "f", ordinal);
                cc_text(out, ")),links+"); cc_number(out, offset); cc_text(out, ");\n"); offset += count;
            }
            ordinal++; field = p.nodes[field].next;
        }
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        cc_text(out, "switch(g_read_length(g_address(source),"); cc_number(out, t.length_storage); cc_text(out, ")){\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id;
            if cc_region_width(p, payload) > 0 {
                cc_text(out, "case "); cc_number(out, p.nodes[variant].integer); cc_text(out, ":"); cc_id(out, "g_map_", payload);
                cc_text(out, "(g_offset(source,"); cc_number(out, t.length_storage); cc_text(out, "),g_offset(target,"); cc_number(out, t.length_storage); cc_text(out, "),links);break;\n");
            }
            variant = p.nodes[variant].next;
        }
        cc_text(out, "default:break;}\n");
    }
    cc_text(out, "}\n");
}
// Share buffer writes across the C emitter.
inline fn cc_text(out: u8[>..]&, text: const u8[:]) { out.append(text); }
fn cc_number(out: u8[>..]&, value: i64) {
    if value >= 0 && value < 10 { out.push(('0' + value) as u8); return; }
    if value >= 10 && value < 100 {
        out.push(('0' + value / 10) as u8);
        out.push(('0' + value % 10) as u8);
        return;
    }
    if value >= 100 {
        var digits: u8[20] = [0; 20]; var start = digits.len; var rest = value as u64;
        while rest > 0 {
            start--;
            digits[start] = ('0' + rest % 10) as u8;
            rest /= 10;
        }
        out.append(digits[start..]);
        return;
    }
    out.format(value);
}
fn cc_u64(out: u8[>..]&, value: u64) {
    if value < 10 { out.push(('0' + value) as u8); return; }
    var digits: u8[20] = [0; 20]; var start = digits.len; var rest = value;
    while rest > 0 { start--; digits[start] = ('0' + rest % 10) as u8; rest /= 10; }
    out.append(digits[start..]);
}
inline fn cc_id(out: u8[>..]&, prefix: const u8[:], id: i64) { cc_text(out, prefix); cc_number(out, id); }
inline fn cc_type(out: u8[>..]&, type_id: i64) { cc_id(out, "g_t", type_id); }
fn cc_fail(p: Program&, node: i64, message: const u8[:]) {
    var token: i64 = -1; if node >= 0 && node < p.nodes.len { token = p.nodes[node].token; }
    diagnose(p, token, message);
}
inline fn cc_aggregate(p: Program&, type_id: i64) -> bool {
    let kind = cc_kind(p, type_id); return kind == TY_ARRAY || kind == TY_STRUCT || kind == TY_ENUM || kind == TY_TUPLE;
}
inline fn cc_owner(p: Program&, type_id: i64) -> bool {
    if cc_kind(p, type_id) != TY_ARRAY { return false; }
    let ak = p.types[type_id].array_kind; return ak == A_GROW || ak == A_GROWSHRINK;
}
fn cc_array_args(p: Program&, out: u8[>..]&, type_id: i64, width: bool = true) {
    let t: const Type& = p.types[type_id]; cc_number(out, cc_array_kind(p, type_id)); cc_text(out, ",");
    cc_number(out, t.count); cc_text(out, ","); cc_number(out, cc_prefix(p, type_id));
    if width { cc_text(out, ","); cc_number(out, cc_frame_size(p, t.element)); }
}
fn cc_fixed(out: u8[>..]&, type_id: i64, prefix: const u8[:], id: i64, zero: bool = true) {
    cc_text(out, "GFixed g_fixed_"); cc_id(out, prefix, id); cc_text(out, " __attribute__((cleanup(g_fixed_release)))=g_fixed_begin(sizeof("); cc_type(out, type_id);
    cc_text(out, "),"); if zero { cc_text(out, "1"); } else { cc_text(out, "0"); } cc_text(out, ");\n#define "); cc_id(out, prefix, id);
    cc_text(out, " (*("); cc_type(out, type_id); cc_text(out, "*)"); cc_text(out, "g_fixed_"); cc_id(out, prefix, id); cc_text(out, ".data)\n");
}
fn cc_undef(out: u8[>..]&, prefix: const u8[:], id: i64) { cc_text(out, "#undef "); cc_id(out, prefix, id); cc_text(out, "\n"); }
// A recursive activation cannot reserve a data stack across the next
// cycle call. Keep its fixed locals and argument temporaries in C (§10.3).
fn cc_spill_fixed(p: Program&, function: i64, type_id: i64) -> bool {
    return cc_indirect(p, type_id) && (function < 0 || (p.nodes[function].flags & F_RECURSIVE) == 0);
}
fn cc_temp(p: Program&, f: CcBody&, type_id: i64, zero: bool = true, seed: bool = true) -> i64 {
    if cc_kind(p, type_id) == TY_VOID { return -1; }
    if type_id < 0 { cc_fail(p, f.function, "c: expression lacks a checked type"); return -1; }
    if cc_image_type(p, type_id) && !cc_image_constructible(p, type_id) { cc_fail(p, f.function, "c: variable image fields require canonical array/reference cursors"); }
    if f.has_self_runs && cc_aggregate(p, type_id) && !cc_self_run(p, type_id) && cc_self_run_inside(p, type_id) { cc_fail(p, f.function, "c: nested variable-relative run roots require explicit receiving capabilities"); }
    if cc_self_run(p, type_id) && f.layout.threads { cc_fail(p, f.function, "c: variable-relative runs require explicit thread authority"); }
    if cc_variable_prefix_frame(p, type_id) { cc_fail(p, f.function, "c: variable-prefix frames require physical tail views"); }
    if cc_kind(p, type_id) == TY_ARRAY && !cc_self_run(p, type_id) {
        let element = p.types[type_id].element;
        if cc_size_class(p, element) == 1 && !cc_image_constructible(p, element) {
            cc_fail(p, f.function, "c: variable element requires a canonical image constructor");
        }
    }
    // Pool-relative fields can be copied along with their frame members.
    if cc_aggregate(p, type_id) && cc_relative_fields(p, type_id, true) && !cc_result_location(p, type_id) && !cc_relative_tail_struct(p, type_id) {
        cc_fail(p, f.function, "c: variable relative images require physical cursor lowering");
    }
    if cc_relative_cell(p, type_id) && !cc_fixed_storage(p, p.types[type_id].element) && !cc_self_relative_image(p, p.types[type_id].element) &&
       !cc_image_type(p, p.types[type_id].element) { cc_fail(p, f.function, "c: relative pointers to variable images require physical views"); }
    let id = f.serial; f.serial++;
    if cc_spill_fixed(p, f.function, type_id) {
        cc_fixed(f.out, type_id, "g_v", id, zero); f.indirect.push(id);
        if seed { cc_seed(p, f, type_id, "g_v", id); } return id;
    }
    cc_type(f.out, type_id); cc_text(f.out, " "); cc_id(f.out, "g_v", id);
    if zero { cc_text(f.out, "="); cc_zero_initializer(p, f.out, type_id); }
    cc_text(f.out, ";\n"); if seed { cc_seed(p, f, type_id, "g_v", id); }
    if cc_self_run(p, type_id) {
        let address = cc_ref_temp(f); cc_set(f, address); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_v", id); cc_text(f.out, ");\n");
        cc_run_bind(f, id, address, "&g_v", id);
    }
    return id;
}
fn cc_ref_temp(f: CcBody&) -> i64 {
    let id = f.serial; f.serial++; cc_id(f.out, "GRef g_v", id); cc_text(f.out, "=0;\n"); return id;
}
fn cc_ref_start(f: CcBody&) -> i64 {
    let id = f.serial; f.serial++; cc_id(f.out, "GRef g_v", id); cc_text(f.out, "="); return id;
}
fn cc_val_start(p: Program&, f: CcBody&, type_id: i64) -> i64 {
    if cc_kind(p, type_id) == TY_VOID { return -1; }
    if type_id < 0 || cc_indirect(p, type_id) || cc_self_run(p, type_id) || cc_image_type(p, type_id) ||
       cc_variable_prefix_frame(p, type_id) || cc_relative_cell(p, type_id) ||
       (cc_aggregate(p, type_id) && cc_relative_fields(p, type_id)) ||
       (cc_kind(p, type_id) == TY_ARRAY && cc_size_class(p, p.types[type_id].element) == 1) ||
       (f.has_self_runs && cc_aggregate(p, type_id)) {
        let id = cc_temp(p, f, type_id, true, false); if id >= 0 { cc_set(f, id); } return id;
    }
    let id = f.serial; f.serial++;
    cc_type(f.out, type_id); cc_text(f.out, " "); cc_id(f.out, "g_v", id); cc_text(f.out, "=");
    return id;
}
fn cc_direct_symbol(p: Program&, f: CcBody&, symbol: i64) -> bool {
    if symbol < 0 || symbol >= p.symbols.len { return false; }
    let s = p.symbols[symbol];
    if (s.flags & S_FUNCTION) != 0 { return false; }
    if s.owner != f.function && (s.flags & S_GLOBAL) == 0 { return false; }
    if (s.flags & S_GLOBAL) != 0 && s.component_owner >= 0 { return false; }
    let tid = s.type_id;
    if tid < 0 || cc_indirect(p, tid) || cc_relative_cell(p, tid) || cc_image_type(p, tid) || cc_self_run(p, tid) || cc_result_location(p, tid) { return false; }
    if cc_kind(p, tid) == TY_INT && p.types[tid].storage != 0 { return false; }
    return true;
}
fn cc_simple_store(p: Program&, id: i64) -> bool {
    if id < 0 { return false; }
    let t: const Type& = p.types[id];
    if cc_self_run(p, id) || cc_image_type(p, id) || (t.kind == TY_INT && t.storage != 0) || cc_relative_cell(p, id) { return false; }
    return !cc_needs_clone(p, id, 0) && !cc_helper_indirect(p, id);
}
fn cc_is_packed(f: CcBody&, id: i64) -> bool {
    return id >= 0 && id < f.layout.packed_structs.len && f.layout.packed_structs[id];
}
fn cc_field_index(f: CcBody&, field: i64) -> i64 {
    if field < 0 || field >= f.layout.field_indices.len { return -1; }
    return f.layout.field_indices[field];
}
fn cc_compute_packed_structs(p: Program&, used_types: const i32[:], packed: bool[>..]&, field_indices: i32[>..]&) {
    packed.resize(p.types.len, false);
    field_indices.resize(p.nodes.len, -1);
    for id in used_types {
        let t: const Type& = p.types[id];
        if t.kind != TY_STRUCT || t.declaration < 0 || !cc_concrete(p, id) { continue; }
        if cc_image_type(p, id) || cc_self_run(p, id) || root_struct_type(p, id) || cc_relative_tail_struct(p, id) { continue; }
        let total = cc_frame_size(p, id);
        if total <= 0 { continue; }
        var cur = 0; var delta = 0; var count = 0; var ok = true;
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) != 0 {
                let padding = node_layout_aux(p, field, n.aux);
                if padding < 0 { ok = false; break; }
                cur += padding;
            } else {
                let ft = n.type_id;
                if ft < 0 || !cc_concrete(p, ft) || cc_kind(p, ft) == TY_VOID { ok = false; break; }
                if cc_relative_cell(p, ft) || (cc_kind(p, ft) == TY_INT && p.types[ft].storage != 0) { ok = false; break; }
                let off = n.integer + delta;
                let fsize = cc_frame_size(p, ft);
                if off < cur || fsize <= 0 { ok = false; break; }
                cur = off + fsize; delta += fsize - p.types[ft].size; count++;
            }
            field = n.next;
        }
        if ok && count > 0 && cur <= total {
            packed[id] = true;
            field = p.nodes[t.declaration].first; var idx: i32 = 0;
            while field >= 0 {
                if (p.nodes[field].flags & F_PAD) == 0 { field_indices[field] = idx; idx++; }
                field = p.nodes[field].next;
            }
        }
    }
}
fn cc_mark_env_struct_defaults(p: Program&, used_types: const i32[:], needs_env: bool[>..]&) {
    var dummy_caller: i32[>..] = []; var dummy_callee: i32[>..] = []; var dummy_cap = false;
    for id in used_types {
        let t: const Type& = p.types[id];
        if t.kind != TY_STRUCT || t.declaration < 0 { continue; }
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let fn_node: const Node& = p.nodes[field];
            if (fn_node.flags & F_PAD) == 0 && fn_node.right >= 0 {
                cc_analyze_tree(p, -1, fn_node.right, false, true, false, needs_env, dummy_caller, dummy_callee, dummy_cap);
            }
            field = fn_node.next;
        }
    }
}
recursive fn cc_analyze_tree(p: Program&, function: i64, node: i64, do_cap: bool, do_env: bool, do_loc: bool,
                             needs_env: bool[>..]&, edge_caller: i32[>..]&, edge_callee: i32[>..]&, any_capture: bool&) {
    if node < 0 || node >= p.nodes.len { return; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NULL || kind == N_CONTINUE || kind == N_EMPTY { return; }
    if kind == N_FUNCTION || kind == N_STRUCT || kind == N_ENUM || kind == N_ALIAS || kind == N_IMPORT || kind == N_PATTERN { return; }
    if kind == N_FUNCTION_VALUE {
        if do_loc { p.nodes[node].flags |= F_VALUE_USED; }
        if do_env { needs_env[node] = true; }
        if do_cap { edge_caller.push(function as i32); edge_callee.push(node as i32); }
        return;
    }
    if kind == N_NAME {
        if n.symbol >= 0 && n.symbol < p.symbols.len {
            let s: const Symbol& = p.symbols[n.symbol];
            if (s.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION {
                if s.node >= 0 {
                    if do_cap { edge_caller.push(function as i32); edge_callee.push(s.node); }
                    if do_loc { p.nodes[s.node].flags |= F_VALUE_USED; }
                    if do_env && s.node < needs_env.len { needs_env[s.node] = true; }
                }
            } else if do_cap && cc_add_capture(p, function, n.symbol) {
                any_capture = true;
            }
        }
        return;
    }
    if kind == N_RETURN && do_cap && n.symbol >= 0 && n.symbol < p.symbols.len {
        let target = p.symbols[n.symbol].node;
        if target >= 0 && target != function { p.nodes[target].flags |= F_NONLOCAL; }
    }
    if kind == N_CALL {
        var walk_left = true;
        var walk_loc_left = true;
        var skip_first_env = false;
        var is_dispatch = false;
        if (n.flags & F_DISPATCH) != 0 {
            walk_left = false; walk_loc_left = false; is_dispatch = true;
            if do_cap {
                var arm = n.third;
                while arm >= 0 {
                    let symbol = p.nodes[arm].symbol;
                    if symbol >= 0 && p.symbols[symbol].node >= 0 {
                        edge_caller.push(function as i32); edge_callee.push(p.symbols[symbol].node);
                    }
                    arm = p.nodes[arm].next;
                }
            }
        } else if n.symbol >= 0 && n.symbol < p.symbols.len {
            let flags = p.symbols[n.symbol].flags;
            if (flags & S_BUILTIN) != 0 {
                walk_left = false;
                let b = p.symbols[n.symbol].index;
                if b == 7 || b == 8 { skip_first_env = true; }
                if do_env && n.aux >= 0 && n.aux < p.nodes.len && (b == 33 || b == 34) {
                    cc_analyze_tree(p, function, n.aux, false, true, false, needs_env, edge_caller, edge_callee, any_capture);
                }
            } else if (flags & S_FUNCTION) != 0 {
                walk_left = false; walk_loc_left = false;
                if do_cap && p.symbols[n.symbol].node >= 0 {
                    edge_caller.push(function as i32); edge_callee.push(p.symbols[n.symbol].node);
                }
            }
        }
        if n.left >= 0 && (walk_left || (walk_loc_left && do_loc) || do_cap) {
            let skip_same_fn = !walk_left && !(walk_loc_left && do_loc) && p.nodes[n.left].kind == N_NAME && p.nodes[n.left].symbol == n.symbol;
            if !skip_same_fn {
                cc_analyze_tree(p, function, n.left, do_cap, do_env && walk_left, do_loc && walk_loc_left, needs_env, edge_caller, edge_callee, any_capture);
            }
        }
        if n.right >= 0 && ((walk_loc_left && do_loc) || do_cap) {
            cc_analyze_tree(p, function, n.right, do_cap, false, do_loc && walk_loc_left, needs_env, edge_caller, edge_callee, any_capture);
        }
        if !is_dispatch && n.third >= 0 && ((walk_loc_left && do_loc) || do_cap) {
            cc_analyze_tree(p, function, n.third, do_cap, false, do_loc && walk_loc_left, needs_env, edge_caller, edge_callee, any_capture);
        }
        var arg = n.first;
        if skip_first_env && arg >= 0 {
            if do_cap || do_loc {
                cc_analyze_tree(p, function, arg, do_cap, false, do_loc, needs_env, edge_caller, edge_callee, any_capture);
            }
            arg = p.nodes[arg].next;
        }
        while arg >= 0 {
            cc_analyze_tree(p, function, arg, do_cap, do_env, do_loc, needs_env, edge_caller, edge_callee, any_capture);
            arg = p.nodes[arg].next;
        }
        return;
    }
    if kind != N_ARM && n.left >= 0 { cc_analyze_tree(p, function, n.left, do_cap, do_env, do_loc, needs_env, edge_caller, edge_callee, any_capture); }
    if n.right >= 0 { cc_analyze_tree(p, function, n.right, do_cap, do_env, do_loc, needs_env, edge_caller, edge_callee, any_capture); }
    if n.third >= 0 { cc_analyze_tree(p, function, n.third, do_cap, do_env, do_loc, needs_env, edge_caller, edge_callee, any_capture); }
    var child = n.first;
    while child >= 0 { cc_analyze_tree(p, function, child, do_cap, do_env, do_loc, needs_env, edge_caller, edge_callee, any_capture); child = p.nodes[child].next; }
}
fn cc_analyze_functions(p: Program&, emittable: const i32[:], checked_fns: const i32[:],
                        collect_caps: bool, located_candidates: bool, needs_env: bool[>..]&) -> bool {
    needs_env.resize(p.nodes.len, false);
    var any_capture = false;
    if collect_caps {
        for id in emittable {
            if node_captures(p, id) >= 0 { any_capture = true; break; }
        }
    }
    var edge_caller: i32[>..] = [];
    var edge_callee: i32[>..] = [];
    var emit_cursor = 0;
    for fn_id in checked_fns {
        let id = fn_id as i64;
        let is_emit = emit_cursor < emittable.len && emittable[emit_cursor] == fn_id;
        if is_emit { emit_cursor++; }
        let body = p.nodes[id].right;
        if body >= 0 && (is_emit || located_candidates) {
            cc_analyze_tree(p, id, body, collect_caps && is_emit, is_emit, located_candidates, needs_env, edge_caller, edge_callee, any_capture);
        }
    }
    for s_id in 0..p.symbols.len {
        let s: const Symbol& = p.symbols[s_id];
        if (s.flags & S_GLOBAL) != 0 && s.node >= 0 {
            let do_env_g = s.component_owner < 0;
            if do_env_g || located_candidates {
                cc_analyze_tree(p, -1, s.node, false, do_env_g, located_candidates, needs_env, edge_caller, edge_callee, any_capture);
            }
        }
    }
    if collect_caps && any_capture {
        var changed = true;
        while changed {
            changed = false;
            for ei in 0..edge_caller.len {
                let callee = edge_callee[ei] as i64;
                if node_captures(p, callee) >= 0 {
                    if cc_capture_call(p, edge_caller[ei], callee) { changed = true; }
                }
            }
        }
    }
    for id in emittable {
        let n: const Node& = p.nodes[id];
        if n.kind == N_FUNCTION_VALUE || node_captures(p, id) >= 0 || (n.flags & (F_EXPORT | F_THREAD)) != 0 {
            needs_env[id] = true;
        }
    }
    if !located_candidates { return false; }
    var located = false;
    for fn_id in checked_fns {
        let id = fn_id as i64;
        let n: const Node& = p.nodes[id];
        if (n.flags & F_VALUE_USED) != 0 { continue; }
        if (n.flags & (F_EXPORT | F_THREAD)) != 0 || id == p.entry { continue; }
        if (n.flags & F_EXTERN) != 0 { if !location_extern(p, id) { continue; } }
        else if !library_node(p, id) { continue; }
        p.nodes[id].flags |= F_LOCATED; located = true;
    }
    return located;
}
inline fn cc_set(f: CcBody&, id: i64) { cc_id(f.out, "g_v", id); cc_text(f.out, "="); }
fn cc_physical_load_name(p: Program&, type_id: i64) -> const u8[:] {
    if cc_relative_cell(p, type_id) && p.types[type_id].length_storage == 0 { return "g_packed_load_"; }
    return "g_load_";
}
fn cc_load(p: Program&, f: CcBody&, ref: i64, type_id: i64, nonnull: bool = false, packed: bool = false) -> i64 {
    if cc_self_run(p, type_id) { return cc_alias_temp(p, f, type_id, ref); }
    if cc_self_relative_image(p, type_id) { cc_fail(p, f.function, "c: relative image load requires its bounded owner view"); return -1; }
    if !cc_image_type(p, type_id) && cc_result_location(p, type_id) && cc_relative_fields(p, type_id, true) {
        return cc_alias_temp(p, f, type_id, ref);
    }
    let value = cc_val_start(p, f, type_id); if value < 0 { return value; }
    if cc_relative_cell(p, type_id) && p.types[type_id].pool >= 0 {
        let t = p.types[type_id];
        let variable = packed && t.length_storage == 0;
        if variable { f.out.format("g_relative_var_load(g_v", ref, ",g_address(g_v", ref, ")+gs_uleb_size(g_address(g_v", ref, ")),"); }
        else { f.out.format("g_relative_load(g_v", ref, ",", t.length_storage, ","); }
        if (t.flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1,"); } else { cc_text(f.out, "0,"); }
        cc_body_origin(p, f, type_id);
        if variable { cc_text(f.out, ",NULL"); }
        cc_text(f.out, ");\n"); return value;
    }
    if packed { cc_id(f.out, cc_physical_load_name(p, type_id), type_id); }
    else if nonnull { cc_id(f.out, "g_load_nn_", type_id); }
    else { cc_id(f.out, "g_load_", type_id); }
    cc_text(f.out, "("); cc_id(f.out, "g_v", ref); cc_text(f.out, ");\n"); return value;
}
recursive fn cc_read(p: Program&, f: CcBody&, place: CcPlace, wanted: i64, node: i64) -> i64 {
    if place.form == CC_IMAGE && cc_bounded_relative_image(p, place.type_id) {
        if cc_flat_relative_image(p, place.type_id) && place.owner_header < 0 {
            let value = cc_load(p, f, place.address, place.type_id);
            return cc_convert(p, f, value, place.type_id, wanted, node);
        }
        if place.owner_header < 0 || place.image_end < 0 { cc_fail(p, node, "c: whole relative image needs its bounded owner view"); return -1; }
        let value = cc_temp(p, f, place.type_id, true, false); cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", place.owner_header); cc_text(f.out, "),sizeof(GImage));\n");
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if place.form == CC_IMAGE && place.image_end >= 0 && cc_relative_cell(p, place.type_id) && cc_self_relative_image(p, p.types[place.type_id].element) {
        let value = cc_ref_temp(f); cc_set(f, value); cc_text(f.out, "g_relative_load("); cc_id(f.out, "g_v", place.address); cc_text(f.out, ","); cc_number(f.out, p.types[place.type_id].length_storage); cc_text(f.out, ",0,0);\n");
        cc_text(f.out, "if("); cc_id(f.out, "g_v", value); cc_text(f.out, "!="); cc_id(f.out, "g_v", place.image_base); cc_text(f.out, ")g_panic(\"pure-self image target mismatch\");\n(void)g_self_end_"); cc_number(f.out, p.types[place.type_id].element); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", place.image_base); cc_text(f.out, "),g_address("); cc_id(f.out, "g_v", place.image_end); cc_text(f.out, "));\n");
        f.cursors.push(CcCursor { symbol: -1, index: -1, address: place.image_base, type_id: p.types[place.type_id].element, node: node, owner_header: place.owner_header });
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if place.form == CC_IMAGE && place.image_end >= 0 {
        let value = cc_temp(p, f, place.type_id); cc_set(f, value); cc_id(f.out, "g_physical_load_", place.type_id); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "),g_address("); cc_id(f.out, "g_v", place.image_end); cc_text(f.out, "));\n");
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if cc_kind(p, place.type_id) == TY_INT && p.types[place.type_id].storage != 0 && place.form != CC_REGISTER {
        let value = cc_load(p, f, place.address, place.type_id); return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if place.form != CC_IMAGE && cc_image_type(p, place.type_id) || place.form == CC_REGISTER && cc_kind(p, place.type_id) == TY_INT && p.types[place.type_id].storage != 0 {
        let value = cc_temp(p, f, place.type_id, true, false); cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "),sizeof("); cc_id(f.out, "g_v", value); cc_text(f.out, "));\n");
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if place.form == CC_REGISTER && cc_relative_cell(p, place.type_id) {
        let value = cc_temp(p, f, place.type_id); cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "),sizeof(GRef));\n");
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    if cc_relative_cell(p, place.type_id) {
        let value = cc_load(p, f, place.address, place.type_id, false, place.form == CC_IMAGE);
        return cc_convert(p, f, value, place.type_id, wanted, node);
    }
    return cc_load(p, f, place.address, wanted, place.nonnull);
}
fn cc_relative_origin(p: Program&, out: u8[>..]&, type_id: i64) {
    let pool = p.types[type_id].pool;
    if pool >= 0 { cc_id(out, "g_pool_origin_", pool); cc_text(out, "()"); } else { cc_text(out, "0"); }
}
// A function sees one fixed element base per pool, even across growth.
fn cc_body_origin(p: Program&, f: CcBody&, type_id: i64) {
    let pool = p.types[type_id].pool;
    if pool < 0 || f.function < 0 { cc_relative_origin(p, f.out, type_id); return; }
    for sym, i in f.origins { if sym == pool { cc_id(f.out, "g_origin", i); return; } }
    cc_id(f.out, "g_origin", f.origins.len); f.origins.push(pool);
}
fn cc_pool_origins(p: Program&, out: u8[>..]&, used_types: const i32[:], definitions: bool = false) {
    var seen: bool[>..] = []; seen.resize(p.symbols.len, false);
    for id in used_types {
        let t: const Type& = p.types[id];
        if t.kind != TY_REF || t.length_storage < 0 || t.pool < 0 || t.pool >= p.symbols.len || seen[t.pool] { continue; }
        if (p.symbols[t.pool].flags & S_GLOBAL) == 0 { continue; } seen[t.pool] = true;
        cc_id(out, "static GRef g_pool_origin_", t.pool); cc_text(out, "(void)");
        if !definitions { cc_text(out, ";\n"); continue; }
        cc_text(out, "{GRef base=g_ref(&"); cc_id(out, "g_s", t.pool); cc_text(out, ");\n"); var array: i64 = p.symbols[t.pool].type_id;
        while cc_kind(p, array) == TY_REF { cc_text(out, "memcpy(&base,g_address(base),sizeof base);\n"); array = p.types[array].element; }
        cc_text(out, "return (GRef)((uintptr_t)g_element(base,"); cc_array_args(p, out, array); cc_text(out, ",0,1)-(uintptr_t)1);}\n");
    }
}
fn cc_relative_check(p: Program&, f: CcBody&, value: i64, type_id: i64, node: i64) {
    if !cc_relative_cell(p, type_id) { return; }
    let raw = f.serial; f.serial++;
    if p.types[type_id].length_storage == 0 { cc_id(f.out, "GVarRelative g_check", raw); cc_text(f.out, "={0};\ng_relative_store(g_ref(&"); }
    else { cc_id(f.out, "uint8_t g_check", raw); cc_text(f.out, "[8];\ng_relative_store(g_ref("); }
    cc_id(f.out, "g_check", raw);
    cc_text(f.out, "),"); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, p.types[type_id].length_storage); cc_text(f.out, ",");
    if (p.types[type_id].flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1"); } else { cc_text(f.out, "0"); }
    cc_text(f.out, ","); cc_body_origin(p, f, type_id); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n");
}
fn cc_return_store(p: Program&, f: CcBody&, value: i64, type_id: i64) {
    if cc_tuple_channels(p, type_id) { cc_store(p, f, f.result_ref, value, type_id); return; }
    if cc_kind(p, type_id) == TY_TUPLE {
        var field = p.types[type_id].first; var ordinal = 0;
        while field >= 0 {
            let part = cc_tuple_value(p, f, value, type_id, ordinal); cc_id(f.out, "g_result.f", ordinal); cc_text(f.out, "="); cc_id(f.out, "g_v", part); cc_text(f.out, ";\n");
            field = p.nodes[field].next; ordinal++;
        }
        return;
    }
    if cc_relative_cell(p, type_id) || cc_kind(p, type_id) == TY_INT && p.types[type_id].storage != 0 { cc_text(f.out, "g_result="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
    else if !f.catches && !cc_result_indirect(p, type_id) && cc_simple_store(p, type_id) { cc_text(f.out, "g_result="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
    else { cc_id(f.out, "g_store_nn_", type_id); cc_text(f.out, "(g_ref((void*)&g_result),"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n"); }
}
fn cc_write(p: Program&, f: CcBody&, place: CcPlace, value: i64, node: i64) {
    if cc_relative_cell(p, place.type_id) && cc_self_relative_image(p, p.types[place.type_id].element) { cc_fail(p, node, "c: pure-self image links cannot be rebound"); return; }

    if place.form == CC_IMAGE && cc_relative_cell(p, place.type_id) && p.types[place.type_id].length_storage == 0 { cc_fail(p, node, "c: varint relative image cells require physical receiver cursors"); return; }
    if place.form == CC_REGISTER && cc_kind(p, place.type_id) == TY_INT && p.types[place.type_id].storage != 0 {
        cc_text(f.out, "g_move_bytes(g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "),&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",sizeof(int64_t));\n"); return;
    }
    if place.form == CC_REGISTER && cc_relative_cell(p, place.type_id) {
        cc_text(f.out, "g_move_bytes(g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "),&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",sizeof(GRef));\n"); return;
    }
    cc_store(p, f, place.address, value, place.type_id, node, place.nonnull);
}
fn cc_value_form(p: Program&, type_id: i64) -> i64 { if cc_relative_cell(p, type_id) || cc_kind(p, type_id) == TY_INT && p.types[type_id].storage != 0 { return CC_REGISTER; } return CC_NATIVE; }
recursive fn cc_copy_tuple(p: Program&, f: CcBody&, target: i64, value: i64, type_id: i64) {
    let source = cc_temporary_ref(f, value); let start = f.work.len; var field = p.types[type_id].first; var ordinal = 0;
    while field >= 0 { f.work.push(CcScratchWord { value: cc_tuple_value(p, f, value, type_id, ordinal) }); field = p.nodes[field].next; ordinal++; }
    field = p.types[type_id].first; ordinal = 0;
    while field >= 0 {
        let destination = cc_channel_target(p, f, target, type_id, ordinal); let origin = cc_channel_target(p, f, source, type_id, ordinal);
        cc_text(f.out, "if("); cc_id(f.out, "g_v", destination); cc_text(f.out, "!="); cc_id(f.out, "g_v", origin); cc_text(f.out, "){\n");
        cc_write(p, f, CcPlace { type_id: p.nodes[field].type_id, address: destination, form: CC_REGISTER }, f.work[start + ordinal].value, -1); cc_text(f.out, "}\n");
        field = p.nodes[field].next; ordinal++;
    }
    f.work.resize(start);
}
// A direct element of a standalone resizable and its nested fixed
// fields cannot refer outside that reservation. A frame's tail can.
fn cc_stack_distance_fits(p: Program&, node: i64, type_id: i64) -> bool {
    let t = p.types[type_id];
    if t.pool >= 0 || t.length_storage < 2 || node < 0 || p.nodes[node].kind != N_ASSIGN { return false; }
    let reserve = if p.stack_reserve > 0 { p.stack_reserve } else { 2147483648 };
    if t.length_storage < 8 && reserve > (1 << (8 * t.length_storage - 1)) { return false; }
    var place = p.nodes[node].left;
    while place >= 0 && (p.nodes[place].kind == N_MEMBER || p.nodes[place].kind == N_INDEX) {
        let base = p.nodes[place].left;
        let ty = p.nodes[base].type_id;
        if cc_kind(p, ty) == TY_REF { return false; }
        if p.nodes[place].kind == N_INDEX && cc_owner(p, ty) {
            return p.nodes[base].kind == N_NAME && p.nodes[base].symbol >= 0 &&
                   p.symbols[p.nodes[base].symbol].component_owner < 0;
        }
        place = base;
    }
    return false;
}
recursive fn cc_store(p: Program&, f: CcBody&, ref: i64, value: i64, type_id: i64, node: i64 = -1, nonnull: bool = false) {
    if ref < 0 || value < 0 { return; }
    if cc_self_run(p, type_id) {
        let receiving = cc_run_require(p, f, ref, node); let source = cc_run_require(p, f, cc_temporary_ref(f, value), node);
        if receiving < 0 || source < 0 { return; }
        if receiving != source { cc_fail(p, node, "c: run value requires direct receiving construction"); return; }
        cc_text(f.out, "g_run_land("); cc_id(f.out, "g_run_cap", receiving); cc_text(f.out, ","); cc_id(f.out, "g_run_cap", source); cc_text(f.out, ","); cc_run_skip(p, f, type_id); cc_text(f.out, ");\n"); return;
    }
    if cc_kind(p, type_id) == TY_TUPLE { cc_copy_tuple(p, f, ref, value, type_id); return; }
    if cc_relative_cell(p, type_id) {
        if cc_stack_distance_fits(p, node, type_id) {
            f.out.format("g_relative_store_local(g_v", ref, ",g_v", value, ",", p.types[type_id].length_storage, ",");
            if (p.types[type_id].flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1,"); } else { cc_text(f.out, "0,"); }
            cc_location(p, f, node); cc_text(f.out, ");\n"); return;
        }
        cc_text(f.out, "g_relative_store("); cc_id(f.out, "g_v", ref); cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, p.types[type_id].length_storage);
        cc_text(f.out, ","); if (p.types[type_id].flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1"); } else { cc_text(f.out, "0"); }
        cc_text(f.out, ","); cc_body_origin(p, f, type_id); cc_text(f.out, ","); var location = node; if location < 0 { location = f.function; } cc_location(p, f, location); cc_text(f.out, ");\n"); return;
    }
    if nonnull { cc_id(f.out, "g_store_nn_", type_id); } else { cc_id(f.out, "g_store_", type_id); }
    cc_text(f.out, "("); cc_id(f.out, "g_v", ref); cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
}
fn cc_temporary_ref(f: CcBody&, value: i64) -> i64 {
    let channels = cc_channels_address(f, value); if channels >= 0 { return channels; }
    let ref = cc_ref_start(f); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n"); return ref;
}
fn cc_symbol_ref(p: Program&, f: CcBody&, symbol: i64, node: i64) -> i64 {
    if symbol < 0 || symbol >= p.symbols.len { cc_fail(p, node, "c: unresolved place"); return -1; }
    let s = p.symbols[symbol]; let ref = cc_ref_start(f);
    if s.owner == f.function || (s.flags & S_GLOBAL) != 0 {
        cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_s", symbol); cc_text(f.out, ");\n");
        if cc_self_run(p, s.type_id) {
            var capability = -1;
            for receiving in f.receiving {
                if receiving.symbol == symbol { capability = cc_run_capability(f, f.destinations[receiving.destination].header); }
            }
            if capability >= 0 { f.channels.push(CcChannels { value: -1, address: ref, run_capability: capability }); }
            else { cc_run_bind(f, -1, ref, "&g_s", symbol); }
        }
        return ref;
    }
    if cc_self_run(p, s.type_id) { cc_text(f.out, "0;\n"); cc_fail(p, node, "c: captured variable-relative run requires root capability forwarding"); return -1; }
    var capture = node_captures(p, f.function); var index = 0;
    while capture >= 0 {
        if p.nodes[capture].symbol == symbol {
            cc_text(f.out, "g_env->captures["); cc_number(f.out, index); cc_text(f.out, "];\n"); return ref;
        }
        index++; capture = p.nodes[capture].next;
    }
    cc_text(f.out, "0;\n"); cc_fail(p, node, "c: captured variable missing from closure environment"); return -1;
}
fn cc_image_address(p: Program&, f: CcBody&, place: CcPlace) -> CcPlace {
    let address = cc_ref_temp(f); cc_set(f, address); cc_text(f.out, "g_ref(((GImage*)g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "))->base);\n");
    var end = -1;
    if cc_bounded_relative_image(p, place.type_id) {
        end = cc_ref_temp(f); cc_set(f, end); cc_text(f.out, "g_ref(((GImage*)g_address("); cc_id(f.out, "g_v", place.address); cc_text(f.out, "))->end);\n");
    }
    return CcPlace { type_id: place.type_id, address: address, form: CC_IMAGE, owner_header: place.address, image_base: address, image_end: end };
}
recursive fn cc_run_reference_owner(p: Program&, f: CcBody&, node: i64, depth: i64 = 0) -> i64 {
    if node < 0 || depth > 32 { return -1; } let n: const Node& = p.nodes[node];
    if n.kind == N_NAME && cc_self_run(p, cc_place_type(p, node)) { return cc_run_capability(f, cc_symbol_ref(p, f, n.symbol, node)); }
    if n.kind == N_UNARY && n.integer == T_BITAND || n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 { return cc_run_reference_owner(p, f, n.left, depth + 1); }
    if n.kind != N_NAME || n.symbol < 0 { return -1; }
    let symbol = p.symbols[n.symbol]; if symbol.node < 0 { return -1; } let declaration: const Node& = p.nodes[symbol.node];
    if declaration.kind == N_PARAM && symbol.owner == f.function && cc_run_reference(p, symbol.type_id) { return cc_run_bind(f, -1, -1, "g_run_owner_", n.symbol); }
    if declaration.kind == N_VARIABLE && (declaration.flags & F_VAR) == 0 && declaration.right >= 0 { return cc_run_reference_owner(p, f, declaration.right, depth + 1); }
    return -1;
}
recursive fn cc_image_reference_owner(p: Program&, f: CcBody&, node: i64, depth: i64 = 0) -> i64 {
    if node < 0 || depth > 32 { return -1; }
    let n: const Node& = p.nodes[node];
    var view = f.cursors.len;
    while view > 0 {
        view--; let known = f.cursors[view];
        if known.owner_header >= 0 && (known.node == node || n.kind == N_NAME && known.symbol == n.symbol) { return known.owner_header; }
    }
    if cc_bounded_relative_image(p, n.type_id) && n.kind == N_NAME { return cc_symbol_ref(p, f, n.symbol, node); }
    if n.kind == N_MEMBER && n.symbol >= 0 && p.nodes[n.symbol].kind == N_FIELD && cc_relative_cell(p, p.nodes[n.symbol].type_id) && cc_self_relative_image(p, p.types[p.nodes[n.symbol].type_id].element) {
        return -1;
    }
    if n.kind == N_UNARY && n.integer == T_BITAND { return cc_image_reference_owner(p, f, n.left, depth + 1); }
    if n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 { return cc_image_reference_owner(p, f, n.left, depth + 1); }
    if n.kind != N_NAME || n.symbol < 0 { return -1; }
    let symbol = p.symbols[n.symbol]; if !cc_flat_image_reference(p, symbol.type_id) || symbol.node < 0 { return -1; }
    let declaration: const Node& = p.nodes[symbol.node];
    if (declaration.flags & F_VAR) != 0 { return -1; }
    if declaration.kind == N_PARAM && symbol.owner == f.function {
        let owner = cc_ref_temp(f); cc_set(f, owner); cc_id(f.out, "g_image_owner_", n.symbol); cc_text(f.out, ";\n"); return owner;
    }
    if declaration.kind == N_VARIABLE && declaration.right >= 0 { return cc_image_reference_owner(p, f, declaration.right, depth + 1); }
    return -1;
}
recursive fn cc_base_place(p: Program&, f: CcBody&, node: i64) -> CcPlace {
    if cc_kind(p, p.nodes[node].type_id) == TY_REF {
        let ref_type = p.nodes[node].type_id;
        let type_id = p.types[ref_type].element; let address = cc_expr(p, f, node);
        let nn = (p.types[ref_type].flags & TF_OPTIONAL) == 0;
        if cc_self_run(p, type_id) {
            let capability = cc_run_reference_owner(p, f, node);
            if capability < 0 { cc_fail(p, node, "c: run reference has no proved receiving capability"); return CcPlace { type_id: -1, address: -1 }; }
            cc_text(f.out, "if(g_ref("); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, ")!="); cc_id(f.out, "g_v", address); cc_text(f.out, ")g_panic(\"run reference owner mismatch\");\n");
            f.channels.push(CcChannels { value: -1, address: address, run_capability: capability });
            return CcPlace { type_id: type_id, address: address, nonnull: true };
        }

        if cc_bounded_relative_image(p, type_id) {
            let owner = cc_image_reference_owner(p, f, node);
            if owner < 0 && cc_flat_relative_image(p, type_id) {
                // Checked references into runs carry the physical element address.
                let end = cc_ref_start(f);
                f.out.format("g_ref(g_physical_skip_", type_id, "(g_address(g_v", address, ")));\n");
                return CcPlace { type_id: type_id, address: address, form: CC_IMAGE, image_base: address, image_end: end };
            }
            if owner < 0 { cc_fail(p, node, "c: relative image reference has no proved owner authority"); return CcPlace { type_id: -1, address: -1 }; }
            cc_text(f.out, "if(((GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "))->base!=g_address("); cc_id(f.out, "g_v", address); cc_text(f.out, "))g_panic(\"image reference owner mismatch\");\n");
            cc_text(f.out, "(void)g_image_span(*(GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "));\n");
            let end = cc_ref_temp(f); cc_set(f, end); cc_text(f.out, "g_ref(((GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "))->end);\n");
            return CcPlace { type_id: type_id, address: address, form: CC_IMAGE, image_base: address, owner_header: owner, image_end: end };
        }
        if cc_image_type(p, type_id) { return CcPlace { type_id: type_id, address: address, form: CC_IMAGE, image_base: address }; }
        return CcPlace { type_id: type_id, address: address, nonnull: nn };
    }
    let place = cc_place_location(p, f, node);
    if place.form == CC_NATIVE && cc_image_type(p, place.type_id) { return cc_image_address(p, f, place); } return place;
}
recursive fn cc_base(p: Program&, f: CcBody&, node: i64) -> i64 { return cc_base_place(p, f, node).address; }
recursive fn cc_place(p: Program&, f: CcBody&, node: i64) -> i64 { return cc_place_location(p, f, node).address; }
recursive fn cc_reference_place(p: Program&, f: CcBody&, node: i64) -> i64 {
    if cc_image_type(p, cc_place_type(p, node)) { return cc_base_place(p, f, node).address; } return cc_place(p, f, node);
}
fn cc_cursor_symbol(p: Program&, node: i64) -> i64 {
    var at = node;
    while at >= 0 && p.nodes[at].kind == N_UNARY && p.nodes[at].integer == T_MUL { at = p.nodes[at].left; }
    if at >= 0 && p.nodes[at].kind == N_NAME { return p.nodes[at].symbol; } return -1;
}
recursive fn cc_place_location(p: Program&, f: CcBody&, node: i64) -> CcPlace {
    if node < 0 { cc_fail(p, node, "c: missing place"); return CcPlace { type_id: -1, address: -1 }; }
    let n: const Node& = p.nodes[node]; let type_id = cc_place_type(p, node);
    if n.kind == N_UNARY && n.integer == T_MUL { return cc_base_place(p, f, n.left); }
    if n.kind == N_NAME {
        let nn = n.symbol >= 0 && n.symbol < p.symbols.len && (p.symbols[n.symbol].owner == f.function || (p.symbols[n.symbol].flags & S_GLOBAL) != 0);
        return CcPlace { type_id: type_id, address: cc_symbol_ref(p, f, n.symbol, node), nonnull: nn };
    }
    if n.kind == N_MEMBER {
        let base = cc_base_place(p, f, n.left);
        if base.address < 0 || n.symbol < 0 { cc_fail(p, node, "c: member has no checked field"); return CcPlace { type_id: -1, address: -1 }; }
        if base.form == CC_IMAGE {
            let ref = cc_ref_temp(f); cc_set(f, ref);
            if cc_bounded_relative_image(p, base.type_id) && base.image_end < 0 { cc_fail(p, node, "c: relative image member requires its bounded owner view"); return CcPlace { type_id: -1, address: -1 }; }
            cc_text(f.out, "g_ref(g_address("); cc_id(f.out, "g_v", base.address); cc_text(f.out, "));\n");
            var field = p.nodes[p.types[base.type_id].declaration].first;
            while field >= 0 && field != n.symbol {
                let previous: const Node& = p.nodes[field];
                if base.image_end >= 0 && (previous.flags & F_PAD) != 0 && previous.aux == 0 { field = previous.next; continue; }
                cc_set(f, ref);
                if base.image_end >= 0 {
                    cc_text(f.out, "g_ref(g_relative_cell_skip(g_address("); cc_id(f.out, "g_v", ref); cc_text(f.out, "),g_address("); cc_id(f.out, "g_v", base.image_end); cc_text(f.out, "),");
                    if (previous.flags & F_PAD) != 0 { cc_number(f.out, node_layout_aux(p, field, previous.aux)); } else { cc_number(f.out, cc_physical_cell_width(p, previous.type_id)); }
                    cc_text(f.out, "));\n");
                }
                else if (previous.flags & F_PAD) != 0 { cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", ref); cc_text(f.out, ","); cc_number(f.out, node_layout_aux(p, field, previous.aux)); cc_text(f.out, ");\n"); }
                else { cc_text(f.out, "g_ref(g_physical_skip_"); cc_number(f.out, previous.type_id); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", ref); cc_text(f.out, ")));\n"); }
                field = previous.next;
            }
            if base.image_end >= 0 { cc_text(f.out, "(void)g_relative_cell_skip(g_address("); cc_id(f.out, "g_v", ref); cc_text(f.out, "),g_address("); cc_id(f.out, "g_v", base.image_end); cc_text(f.out, "),"); cc_number(f.out, cc_physical_cell_width(p, type_id)); cc_text(f.out, ");\n"); }
            return CcPlace { type_id: type_id, address: ref, form: CC_IMAGE, owner_header: base.owner_header, image_base: base.image_base, image_end: base.image_end };
        }
        if cc_relative_tail_struct(p, base.type_id) {
            let ref = cc_ref_start(f);
            if n.symbol == p.types[base.type_id].tail {
                cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", base.address); cc_text(f.out, ",8);\n");
            } else {
                cc_text(f.out, "g_moving("); cc_id(f.out, "g_v", base.address); cc_text(f.out, ","); cc_number(f.out, p.nodes[n.symbol].integer); cc_text(f.out, ");\n");
            }
            return CcPlace { type_id: type_id, address: ref };
        }
        let offset = cc_field_offset(p, p.nodes[n.left].type_id, n.symbol);
        if root_struct_type(p, base.type_id) {
            let ref = cc_ref_start(f);
            f.out.format("g_component(g_v", base.address, ",", offset, ");\n");
            return CcPlace { type_id: type_id, address: ref, nonnull: true };
        }
        if f.natural_members && base.form == CC_NATIVE && cc_kind(p, base.type_id) == TY_STRUCT && cc_emit_concrete(p, base.type_id) && !cc_image_type(p, base.type_id) &&
           n.symbol < p.nodes.len && p.nodes[n.symbol].kind == N_FIELD {
            let width = cc_frame_size(p, type_id); let size = cc_frame_size(p, base.type_id);
            if size > 0 && width > 0 && offset >= 0 && width <= size && offset <= size - width {
                if offset == 0 && base.nonnull { return CcPlace { type_id: type_id, address: base.address, nonnull: true }; }
                let ref = cc_ref_start(f);
                if base.nonnull { cc_id(f.out, "g_v", base.address); cc_text(f.out, "+(uintptr_t)"); cc_number(f.out, offset); cc_text(f.out, ";\n"); }
                else if offset == 0 { cc_text(f.out, "g_ref(g_address("); cc_id(f.out, "g_v", base.address); cc_text(f.out, "));\n"); }
                else { cc_text(f.out, "g_ref(g_address("); cc_id(f.out, "g_v", base.address); cc_text(f.out, ")+"); cc_number(f.out, offset); cc_text(f.out, ");\n"); }
                return CcPlace { type_id: type_id, address: ref, nonnull: true };
            }
        }
        let ref = cc_ref_start(f);
        cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", base.address); cc_text(f.out, ","); cc_number(f.out, offset); cc_text(f.out, ");\n");
        return CcPlace { type_id: type_id, address: ref };
    }
    if n.kind == N_INDEX {
        var array: i64 = p.nodes[n.left].type_id;
        if cc_kind(p, array) == TY_REF { array = p.types[array].element; }
        if cc_kind(p, array) != TY_ARRAY && cc_kind(p, array) != TY_SLICE { cc_fail(p, node, "c: indexing a non-array"); return CcPlace { type_id: -1, address: -1 }; }
        // Goose §2 samples the receiver before the index runs. Keep a view
        // of the original storage and length, not a copy of the elements.
        if cc_array_kind(p, array) != A_FIXED && !cg_index_readonly(p, n.right) &&
           !cc_self_run(p, array) && cc_size_class(p, type_id) == 0 {
            let receiver = cc_base_place(p, f, n.left);
            let view = f.serial; f.serial++;
            f.out.format("GSlice g_v", view, "=");
            if receiver.nonnull { cc_text(f.out, "g_view_nn("); } else { cc_text(f.out, "g_view("); }
            cc_id(f.out, "g_v", receiver.address); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ");\n");
            let index = cc_to(p, f, n.right, TYPE_I64);
            let ref = cc_ref_start(f);
            let proven = (n.flags & F_BOUNDS_PROVEN) != 0;
            if proven { cc_text(f.out, "g_element_unchecked_nn("); } else { cc_text(f.out, "g_element_at_nn("); }
            f.out.format("g_ref(&g_v", view, "),", A_SLICE, ",-1,0,", cc_frame_size(p, type_id), ",g_v", index);
            if !proven { cc_text(f.out, ",0,"); cc_location(p, f, node); }
            cc_text(f.out, ");\n");
            return CcPlace { type_id: type_id, address: ref, nonnull: true };
        }
        if p.nodes[n.left].kind == N_NAME && cc_direct_symbol(p, f, p.nodes[n.left].symbol) {
            let sym = p.nodes[n.left].symbol; let stype = p.symbols[sym].type_id;
            if (cc_owner(p, stype) || cc_kind(p, stype) == TY_SLICE) && !cc_self_run(p, stype) && cc_size_class(p, type_id) == 0 {
                let index = cc_to(p, f, n.right, TYPE_I64);
                let width = cc_frame_size(p, type_id);
                if (n.flags & F_BOUNDS_PROVEN) == 0 {
                    cc_text(f.out, "if(__builtin_expect((uint64_t)"); cc_id(f.out, "g_v", index); cc_text(f.out, ">=(uint64_t)"); cc_id(f.out, "g_s", sym);
                    cc_text(f.out, ".len,0))g_index_fail("); cc_id(f.out, "g_v", index); cc_text(f.out, ","); cc_id(f.out, "g_s", sym);
                    cc_text(f.out, ".len,"); cc_location(p, f, node); cc_text(f.out, ");\n");
                }
                let ref = cc_ref_start(f);
                if cc_kind(p, stype) == TY_SLICE {
                    cc_id(f.out, "g_s", sym); cc_text(f.out, ".base+(uintptr_t)((uint64_t)"); cc_id(f.out, "g_v", index);
                    cc_text(f.out, "*(uint64_t)"); cc_number(f.out, width); cc_text(f.out, ");\n");
                } else if width == 0 {
                    cc_id(f.out, "g_s", sym); cc_text(f.out, ".data?g_ref("); cc_id(f.out, "g_s", sym); cc_text(f.out, ".data):g_ref(&g_empty_byte);\n");
                } else {
                    cc_text(f.out, "g_ref("); cc_id(f.out, "g_s", sym); cc_text(f.out, ".data+(uint64_t)"); cc_id(f.out, "g_v", index);
                    cc_text(f.out, "*(uint64_t)"); cc_number(f.out, width); cc_text(f.out, ");\n");
                }
                return CcPlace { type_id: type_id, address: ref, nonnull: true };
            }
        }
        let base_place = cc_base_place(p, f, n.left); let base = base_place.address; let index = cc_to(p, f, n.right, TYPE_I64);
        if cc_self_run(p, array) {
            let capability = cc_run_require(p, f, base, node); if capability < 0 { return CcPlace { type_id: -1, address: -1 }; }
            let image = cc_temp(p, f, type_id, true, false); cc_set(f, image); cc_text(f.out, "g_run_view("); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, ","); cc_id(f.out, "g_v", index); cc_text(f.out, ","); cc_run_skip(p, f, array); cc_text(f.out, ");\n");
            let header = cc_temporary_ref(f, image); let start = cc_ref_temp(f); let end = cc_ref_temp(f);
            cc_set(f, start); cc_text(f.out, "g_ref("); cc_id(f.out, "g_v", image); cc_text(f.out, ".base);\n");
            cc_set(f, end); cc_text(f.out, "g_ref("); cc_id(f.out, "g_v", image); cc_text(f.out, ".end);\n");
            f.cursors.push(CcCursor { symbol: -1, index: -1, address: start, type_id: type_id, node: node, owner_header: header });
            return CcPlace { type_id: type_id, address: start, form: CC_IMAGE, owner_header: header, image_base: start, image_end: end };
        }
        if cc_size_class(p, type_id) == 1 {
            for cursor in f.cursors {
                if cc_cursor_symbol(p, n.left) >= 0 && p.nodes[n.right].kind == N_NAME && cursor.symbol == cc_cursor_symbol(p, n.left) && cursor.index == p.nodes[n.right].symbol {
                    if (n.flags & F_BOUNDS_PROVEN) == 0 {
                        cc_text(f.out, "if("); cc_id(f.out, "g_v", index); cc_text(f.out, "<0 || "); cc_id(f.out, "g_v", index); cc_text(f.out, ">=g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, "))g_index_fail("); cc_id(f.out, "g_v", index); cc_text(f.out, ",g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, "),"); cc_location(p, f, node); cc_text(f.out, ");\n");
                    }
                    return CcPlace { type_id: type_id, address: cursor.address, form: CC_IMAGE };
                }
            }
            cc_fail(p, node, "c: variable element indexing requires a checked traversal cursor"); return CcPlace { type_id: -1, address: -1 };
        }
        let ref = cc_ref_start(f);
        if (n.flags & F_BOUNDS_PROVEN) != 0 {
            if base_place.nonnull { cc_text(f.out, "g_element_unchecked_nn("); } else { cc_text(f.out, "g_element_unchecked("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ",");
            cc_array_args(p, f.out, array); cc_text(f.out, ","); cc_id(f.out, "g_v", index); cc_text(f.out, ");\n");
        } else {
            if base_place.nonnull { cc_text(f.out, "g_element_at_nn("); } else { cc_text(f.out, "g_element_at("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ",");
            cc_array_args(p, f.out, array); cc_text(f.out, ","); cc_id(f.out, "g_v", index); cc_text(f.out, ",0,"); cc_location(p, f, node); cc_text(f.out, ");\n");
        }
        return CcPlace { type_id: type_id, address: ref, nonnull: true };
    }
    let value = cc_expr(p, f, node); if value < 0 { return CcPlace { type_id: -1, address: -1 }; }
    return CcPlace { type_id: type_id, address: cc_temporary_ref(f, value), form: cc_value_form(p, type_id), nonnull: true };
}
recursive fn cc_convert(p: Program&, f: CcBody&, value: i64, from: i64, to: i64, node: i64, clone: bool = false) -> i64 {
    if value < 0 || to < 0 { return -1; }
    var run = from; if cc_kind(p, run) == TY_REF { run = p.types[run].element; }
    if from != to && cc_self_run(p, run) && !(cc_kind(p, from) == TY_REF && to == TYPE_BOOL && (p.types[from].flags & TF_OPTIONAL) != 0) && to != run && (cc_kind(p, to) != TY_REF || p.types[to].element != run || (p.types[to].flags & TF_OPTIONAL) != 0) { cc_fail(p, node, "c: run conversion requires an explicit bounded root channel"); return -1; }
    if from == to {
        if clone && cc_needs_clone(p, to, 0) {
            let result = cc_temp(p, f, to); let destination = cc_temporary_ref(f, result); cc_store(p, f, destination, value, to, -1, true); return result;
        }
        return value;
    }
    let a = cc_kind(p, from); let b = cc_kind(p, to);
    if cc_tuple_channels(p, from) && cc_tuple_channels(p, to) && cc_queue_same(p, from, to) { return value; }
    if a == TY_REF && b == TY_BOOL && (p.types[from].flags & TF_OPTIONAL) != 0 {
        let result = cc_val_start(p, f, to); cc_text(f.out, "!!"); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); return result;
    }
    if a == TY_REF && b == TY_SLICE && cc_kind(p, p.types[from].element) == TY_ARRAY {
        let result = cc_val_start(p, f, to);
        if (p.types[from].flags & TF_OPTIONAL) == 0 { cc_text(f.out, "g_view_nn("); } else { cc_text(f.out, "g_view("); }
        cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_array_args(p, f.out, p.types[from].element); cc_text(f.out, ");\n"); return result;
    }
    if a == TY_REF && b != TY_REF {
        let inner = p.types[from].element; let loaded = cc_load(p, f, value, inner, (p.types[from].flags & TF_OPTIONAL) == 0); return cc_convert(p, f, loaded, inner, to, node, clone);
    }
    if (a == TY_INT || a == TY_FLOAT || a == TY_BOOL) && (b == TY_INT || b == TY_FLOAT || b == TY_BOOL) {
        let result = cc_val_start(p, f, to); if result < 0 { return -1; }
        if b == TY_BOOL { cc_text(f.out, "!!"); cc_id(f.out, "g_v", value); }
        else {
            cc_text(f.out, "("); cc_type(f.out, to); cc_text(f.out, ")");
            if a == TY_FLOAT && b == TY_INT { cc_text(f.out, "g_float_wrap("); cc_id(f.out, "g_v", value); cc_text(f.out, ")"); }
            else { cc_id(f.out, "g_v", value); }
        }
        cc_text(f.out, ";\n"); return result;
    }
    if a == TY_REF && b == TY_REF || a == TY_FN && b == TY_FN || a == TY_SLICE && b == TY_SLICE {
        let result = cc_val_start(p, f, to); if result < 0 { return -1; }
        cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); return result;
    }
    var result = -1;
    if b == TY_TUPLE { result = cc_tuple_result(p, f, node, to); }
    else if cc_image_type(p, to) { result = cc_result_temp(p, f, node, to); }
    else { result = cc_temp(p, f, to); }
    if result < 0 { return -1; }
    if a == TY_ARRAY && b == TY_SLICE {
        let source = cc_array_value_ref(p, f, value, from); cc_set(f, result); cc_text(f.out, "g_view_nn("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, from); cc_text(f.out, ");\n"); return result;
    }
    if (a == TY_ARRAY || a == TY_SLICE) && b == TY_ARRAY {
        cc_array_convert(p, f, value, from, to, result, node); return result;
    }
    if a == TY_ENUM && b == TY_ENUM && cc_queue_declaration(p, p.types[from].declaration) == cc_queue_declaration(p, p.types[to].declaration) && cc_image_type(p, from) != cc_image_type(p, to) {
        cc_enum_convert(p, f, value, from, to, result, node); return result;
    }
    if a == TY_STRUCT && b == TY_ENUM && p.types[from].pool >= 0 &&
       p.types[p.types[from].pool].declaration == p.types[to].declaration {
        if cc_image_type(p, to) {
            let raw = f.serial; f.serial++; let width = p.types[to].length_storage;
            cc_id(f.out, "uint8_t *g_enum", raw); cc_text(f.out, "=g_image_space("); cc_id(f.out, "g_v", result); cc_text(f.out, ".region,"); cc_number(f.out, width); cc_text(f.out, ");\n");
            cc_text(f.out, "g_write_length("); cc_id(f.out, "g_enum", raw); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ","); cc_number(f.out, p.nodes[p.types[from].declaration].integer); cc_text(f.out, ");\n");
            cc_text(f.out, "g_image_advance("); cc_id(f.out, "g_v", result); cc_text(f.out, ".region,"); cc_id(f.out, "g_enum", raw); cc_text(f.out, "+"); cc_number(f.out, width); cc_text(f.out, ");\n");
            let owner = cc_temporary_ref(f, result); cc_image_put_value(p, f, owner, value, from, node);
            cc_text(f.out, "g_image_finish("); cc_id(f.out, "g_v", owner); cc_text(f.out, ","); cc_id(f.out, "g_v", result); cc_text(f.out, ".region->stack.top);\n"); return result;
        }
        cc_text(f.out, "g_write_length(&"); cc_id(f.out, "g_v", result); cc_text(f.out, ",");
        cc_number(f.out, p.types[to].length_storage); cc_text(f.out, ",");
        cc_number(f.out, p.nodes[p.types[from].declaration].integer); cc_text(f.out, ");\n");
        if cc_region_width(p, to) > 0 {
            cc_id(f.out, "g_init_", to); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),");
            cc_region_argument(f, f.temp_regions[result]); cc_text(f.out, ");\n");
        }
        cc_id(f.out, "g_store_", from); cc_text(f.out, "(g_offset(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),");
        cc_number(f.out, p.types[to].length_storage); cc_text(f.out, "),"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n"); return result;
    }
    if a == TY_TUPLE && b == TY_TUPLE {
        let start = f.work.len; var source = p.types[from].first; var index = 0;
        while source >= 0 { f.work.push(CcScratchWord { value: cc_tuple_value(p, f, value, from, index) }); source = p.nodes[source].next; index++; }
        source = p.types[from].first; var destination = p.types[to].first; index = 0; let target = cc_temporary_ref(f, result);
        while source >= 0 && destination >= 0 {
            let source_type = p.nodes[source].type_id; let destination_type = p.nodes[destination].type_id;
            let adapted = cc_convert(p, f, f.work[start + index].value, source_type, destination_type, node, clone);
            if adapted >= 0 {
                let part = cc_channel_target(p, f, target, to, index);
                cc_write(p, f, CcPlace { type_id: destination_type, address: part, form: CC_REGISTER }, adapted, node);
            }
            source = p.nodes[source].next; destination = p.nodes[destination].next; index++;
        }
        f.work.resize(start); if source >= 0 || destination >= 0 { cc_fail(p, node, "c: tuple conversion arity mismatch"); } return result;
    }
    if cc_aggregate(p, from) && cc_aggregate(p, to) && cc_frame_size(p, from) == cc_frame_size(p, to) {
        if cc_image_type(p, from) && cc_image_type(p, to) {
            cc_id(f.out, "g_store_", to); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n"); return result;
        }
        cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", result); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",sizeof("); cc_type(f.out, to); cc_text(f.out, "));\n");
        if clone && cc_needs_clone(p, to, 0) {
            if cc_helper_indirect(p, to) { f.fixed_alloc_used = true; }
            cc_set(f, result); cc_id(f.out, "g_clone_", to); cc_text(f.out, "("); cc_id(f.out, "g_v", result); if cc_region_width(p, to) > 0 { cc_text(f.out, ","); cc_region_argument(f, f.temp_regions[result]); } cc_text(f.out, ");\n");
        }
        return result;
    }
    cc_conversion_fail(p, node, from, to); return -1;
}
recursive fn cc_enum_convert(p: Program&, f: CcBody&, value: i64, from: i64, to: i64, result: i64, node: i64) {
    let source = cc_array_value_ref(p, f, value, from); let target = cc_temporary_ref(f, result); let width = p.types[to].length_storage;
    let tag = cc_temp(p, f, TYPE_I64); cc_set(f, tag); cc_text(f.out, "g_read_length(g_address("); cc_id(f.out, "g_v", source); cc_text(f.out, "),"); cc_number(f.out, p.types[from].length_storage); cc_text(f.out, ");\n");
    if cc_image_type(p, to) {
        let raw = f.serial; f.serial++;
        cc_id(f.out, "GImage *g_enum", raw); cc_text(f.out, "=(GImage*)g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, ");"); cc_id(f.out, "g_enum", raw); cc_text(f.out, "->region->stack.top="); cc_id(f.out, "g_enum", raw); cc_text(f.out, "->base;\n");
        cc_text(f.out, "g_write_length(g_image_space("); cc_id(f.out, "g_enum", raw); cc_text(f.out, "->region,"); cc_number(f.out, width); cc_text(f.out, "),"); cc_number(f.out, width); cc_text(f.out, ","); cc_id(f.out, "g_v", tag); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_enum", raw); cc_text(f.out, "->region,"); cc_id(f.out, "g_enum", raw); cc_text(f.out, "->base+"); cc_number(f.out, width); cc_text(f.out, ");\n");
    } else {
        cc_text(f.out, "g_write_length(g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, "),"); cc_number(f.out, width); cc_text(f.out, ","); cc_id(f.out, "g_v", tag); cc_text(f.out, ");\n");
        if cc_region_width(p, to) > 0 { cc_id(f.out, "g_init_", to); cc_text(f.out, "("); cc_id(f.out, "g_v", target); cc_text(f.out, ","); cc_region_argument(f, f.temp_regions[result]); cc_text(f.out, ");\n"); }
    }
    cc_text(f.out, "switch("); cc_id(f.out, "g_v", tag); cc_text(f.out, "){\n");
    var variant = p.nodes[p.types[from].declaration].first;
    while variant >= 0 {
        let source_payload = p.nodes[variant].type_id; var target_variant = p.nodes[p.types[to].declaration].first;
        while target_variant >= 0 && p.nodes[target_variant].integer != p.nodes[variant].integer { target_variant = p.nodes[target_variant].next; }
        if target_variant < 0 { cc_fail(p, node, "c: enum adaptation has no matching natural variant"); return; }
        let target_payload = p.nodes[target_variant].type_id;
        cc_text(f.out, "case "); cc_number(f.out, p.nodes[variant].integer); cc_text(f.out, ":{\n");
        let input = cc_ref_temp(f); cc_set(f, input); cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_number(f.out, p.types[from].length_storage); cc_text(f.out, ");\n");
        var form = CC_NATIVE; if cc_image_type(p, from) { form = CC_IMAGE; }
        let loaded = cc_read(p, f, CcPlace { type_id: source_payload, address: input, form: form }, source_payload, node);
        let adapted = cc_convert(p, f, loaded, source_payload, target_payload, node);
        if cc_image_type(p, to) { cc_image_put_value(p, f, target, adapted, target_payload, node); }
        else {
            let output = cc_ref_temp(f); cc_set(f, output); cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", target); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ");\n"); cc_store(p, f, output, adapted, target_payload, node);
        }
        cc_text(f.out, "break;}\n"); variant = p.nodes[variant].next;
    }
    cc_text(f.out, "default:g_panic("); cc_bytes(f.out, "corrupt ADT tag"); cc_text(f.out, ");}\n");
    if cc_image_type(p, to) { cc_text(f.out, "g_image_finish("); cc_id(f.out, "g_v", target); cc_text(f.out, ",((GImage*)g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, "))->region->stack.top);\n"); }
}
fn cc_array_value_ref(p: Program&, f: CcBody&, value: i64, type_id: i64) -> i64 {
    if cc_image_type(p, type_id) {
        let address = cc_ref_temp(f); cc_set(f, address); cc_text(f.out, "g_ref("); cc_id(f.out, "g_v", value); cc_text(f.out, ".base);\n"); return address;
    }
    return cc_temporary_ref(f, value);
}
struct CcImageRun { start: i64, end: i64, count: i64 }
fn cc_array_span(p: Program&, f: CcBody&, source: i64, type_id: i64, known_count: i64 = -1) -> CcImageRun {
    var count = known_count;
    if count < 0 { count = cc_temp(p, f, TYPE_I64); cc_set(f, count); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n"); }
    let start = cc_ref_temp(f); cc_set(f, start); cc_text(f.out, "g_element("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1);\n");
    let end = cc_ref_temp(f); cc_set(f, end); cc_id(f.out, "g_v", start); cc_text(f.out, ";\n");
    let element = p.types[type_id].element;
    if cc_size_class(p, element) == 1 {
        let raw = f.serial; f.serial++;
        cc_id(f.out, "for(int64_t g_i", raw); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", raw); cc_text(f.out, "<"); cc_id(f.out, "g_v", count); cc_text(f.out, ";"); cc_id(f.out, "g_i", raw); cc_text(f.out, "++)"); cc_id(f.out, "g_v", end); cc_text(f.out, "=g_ref(g_physical_skip_"); cc_number(f.out, element); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", end); cc_text(f.out, ")));\n");
    } else { cc_set(f, end); cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", start); cc_text(f.out, ",g_image_product("); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_number(f.out, p.types[element].size); cc_text(f.out, "));\n"); }
    return CcImageRun { start: start, end: end, count: count };
}
fn cc_copy_image_run(p: Program&, f: CcBody&, writer: i64, run: CcImageRun, count: i64, source_element: i64, element: i64, node: i64) {
    let raw = f.serial; f.serial++;
    if cc_queue_same(p, source_element, element) {
        cc_id(f.out, "int64_t g_copy_bytes", raw); cc_text(f.out, "="); cc_id(f.out, "g_v", run.end); cc_text(f.out, "-"); cc_id(f.out, "g_v", run.start); cc_text(f.out, ";\n");
        cc_id(f.out, "GRegion *g_copy_reg", raw); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_copy_reg", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", writer); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_copy_reg", raw); cc_text(f.out, ");\n");
        cc_id(f.out, "uint8_t *g_write", raw); cc_text(f.out, "=g_image_space("); cc_id(f.out, "g_copy_reg", raw); cc_text(f.out, ","); cc_id(f.out, "g_copy_bytes", raw); cc_text(f.out, ");g_move_bytes("); cc_id(f.out, "g_write", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", run.start); cc_text(f.out, "),(size_t)"); cc_id(f.out, "g_copy_bytes", raw); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_copy_reg", raw); cc_text(f.out, ","); cc_id(f.out, "g_write", raw); cc_text(f.out, "+"); cc_id(f.out, "g_copy_bytes", raw); cc_text(f.out, ");\n");
        return;
    }
    cc_id(f.out, "for(int64_t g_i", raw); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", raw); cc_text(f.out, "<"); cc_id(f.out, "g_v", count); cc_text(f.out, ";"); cc_id(f.out, "g_i", raw); cc_text(f.out, "++){\n");
    let mark = f.region_live; let loaded = cc_load(p, f, run.start, source_element, false, true); let adapted = cc_convert(p, f, loaded, source_element, element, node);
    cc_image_put_value(p, f, writer, adapted, element, node); cc_restore(f, mark); f.region_live = mark;
    cc_set(f, run.start); cc_text(f.out, "g_ref(g_physical_skip_"); cc_number(f.out, source_element); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", run.start); cc_text(f.out, ")));\n}\n");
}
recursive fn cc_array_convert(p: Program&, f: CcBody&, value: i64, from: i64, to: i64, result: i64, node: i64) {
    let source = cc_array_value_ref(p, f, value, from); let destination = cc_temporary_ref(f, result);
    let count = cc_temp(p, f, TYPE_I64); cc_set(f, count);
    cc_text(f.out, "g_len("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, from, false); cc_text(f.out, ");\n");
    // An array whose static extent exceeds a static capacity is checked here,
    // where the abort reports its line (§9.3).
    if cc_kind(p, from) == TY_ARRAY && p.types[to].array_kind == A_LIMITED && p.types[to].count >= 0 && p.types[from].count > p.types[to].count {
        cc_text(f.out, "if("); cc_id(f.out, "g_v", count); cc_text(f.out, ">"); cc_number(f.out, p.types[to].count);
        cc_text(f.out, ")g_panic_at(\"limited array capacity exceeded\","); cc_location(p, f, node); cc_text(f.out, ");\n");
    }
    if cc_image_type(p, to) || cc_size_class(p, p.types[to].element) == 1 {
        let source_element = p.types[from].element; let element = p.types[to].element;
        let run = cc_array_span(p, f, source, from, count); var writer = destination;
        if cc_image_type(p, to) {
            cc_text(f.out, "g_image_array_begin("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, to)); cc_text(f.out, ","); cc_number(f.out, cc_prefix(p, to)); cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_number(f.out, p.types[element].size); cc_text(f.out, ");\n");
        } else {
            cc_text(f.out, "g_begin_builder("); cc_id(f.out, "g_v", destination); cc_text(f.out, ");\n"); writer = cc_run_writer(f, destination);
        }
        cc_copy_image_run(p, f, writer, run, count, source_element, element, node);
        if cc_image_type(p, to) {
            cc_text(f.out, "g_image_array_finish("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, to)); cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_number(f.out, p.types[element].size); cc_text(f.out, ");\n");
        } else {
            let creg = f.serial; f.serial++;
            cc_id(f.out, "GRegion *g_creg", creg); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_creg", creg); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", writer); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_creg", creg); cc_text(f.out, ");\n");
            cc_text(f.out, "g_image_commit("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_id(f.out, "g_creg", creg); cc_text(f.out, "->stack.top,"); cc_id(f.out, "g_v", count); cc_text(f.out, ");\n");
        }
        return;
    }
    if p.types[to].array_kind == A_FIXED {
        cc_text(f.out, "if("); cc_id(f.out, "g_v", count); cc_text(f.out, "!="); cc_number(f.out, p.types[to].count); cc_text(f.out, ")g_panic(\"fixed array length mismatch\");\n");
    } else {
        cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_array_args(p, f.out, to);
        cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ");g_set_len("); cc_id(f.out, "g_v", destination);
        cc_text(f.out, ","); cc_array_args(p, f.out, to, false); cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ");\n");
    }
    let source_element = p.types[from].element; let destination_element = p.types[to].element;
    if source_element == destination_element && !cc_needs_clone(p, destination_element, 0) {
        cc_text(f.out, "if("); cc_id(f.out, "g_v", count); cc_text(f.out, ")g_copy_bytes(g_address(g_element("); cc_id(f.out, "g_v", destination);
        cc_text(f.out, ","); cc_array_args(p, f.out, to); cc_text(f.out, ",0,1)),g_address(g_element("); cc_id(f.out, "g_v", source);
        cc_text(f.out, ","); cc_array_args(p, f.out, from); cc_text(f.out, ",0,1)),(size_t)"); cc_id(f.out, "g_v", count);
        cc_text(f.out, "*"); cc_number(f.out, cc_frame_size(p, destination_element)); cc_text(f.out, ");\n"); return;
    }
    let counter = f.serial; f.serial++;
    cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", count);
    cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){\n");
    let loaded = cc_temp(p, f, source_element); cc_set(f, loaded); cc_id(f.out, "g_load_", source_element); cc_text(f.out, "(g_element(");
    cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, from); cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, ",0));\n");
    let copied = cc_convert(p, f, loaded, source_element, destination_element, node, true);
    cc_id(f.out, "g_store_", destination_element); cc_text(f.out, "(g_element("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_array_args(p, f.out, to);
    cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, ",0),"); cc_id(f.out, "g_v", copied); cc_text(f.out, ");}\n");
}
recursive fn cc_to(p: Program&, f: CcBody&, node: i64, to: i64, clone: bool = false) -> i64 {
    if node < 0 { cc_fail(p, node, "c: missing value"); return -1; }
    if cc_diverges(p, node) {
        cc_expr(p, f, node);
        if cc_kind(p, to) == TY_VOID { return -1; }
        return cc_temp(p, f, to, true, false);
    }
    var frozen = f.fills.len;
    while frozen > 0 {
        frozen--; let entry = f.fills[frozen];
        if entry.node == node { return cc_convert(p, f, entry.value, entry.type_id, to, node, clone); }
    }
    let from = p.nodes[node].type_id;
    // Construct a variant in its variable-mode ADT image before encoding
    // any self-relative fields. A fixed payload temporary changes the origin.
    if p.nodes[node].kind == N_RECORD && cc_variable_enum_image(p, to) && cc_relative_fields(p, to, true) {
        let variant = p.nodes[node].symbol;
        if variant >= 0 && p.nodes[variant].kind == N_VARIANT {
            let owner = p.types[p.nodes[variant].type_id].pool;
            if p.types[owner].declaration == p.types[to].declaration { return cc_image_record(p, f, node, to); }
        }
    }
    if cc_kind(p, to) == TY_REF && cc_kind(p, p.types[to].element) == TY_INT && p.types[p.types[to].element].storage == 0 {
        var stored = cc_place_type(p, node);
        if cc_kind(p, from) == TY_REF { stored = p.types[from].element; }
        if cc_kind(p, stored) == TY_INT && p.types[stored].storage != 0 {
            let value = cc_expr(p, f, node); let decoded = cc_convert(p, f, value, from, p.types[to].element, node); return cc_temporary_ref(f, decoded);
        }
    }
    if cc_kind(p, to) == TY_REF && cc_owner(p, p.types[to].element) {
        if cc_kind(p, from) == TY_REF { return cc_expr(p, f, node); }
        return cc_reference_place(p, f, node);
    }
    if cc_kind(p, to) == TY_REF && cc_kind(p, from) != TY_REF { return cc_reference_place(p, f, node); }
    var source_array: i64 = from;
    while cc_kind(p, source_array) == TY_REF { source_array = p.types[source_array].element; }
    if cc_self_run(p, source_array) && cc_kind(p, to) == TY_SLICE { cc_fail(p, node, "c: variable-relative run slices require bounded element views"); return -1; }
    if cc_kind(p, source_array) == TY_ARRAY && cc_kind(p, to) == TY_SLICE {
        var base = cc_base(p, f, node); var current: i64 = from;
        var base_nn = cc_kind(p, from) != TY_REF || (p.types[from].flags & TF_OPTIONAL) == 0;
        while cc_kind(p, current) == TY_REF && cc_kind(p, p.types[current].element) == TY_REF {
            current = p.types[current].element; base = cc_load(p, f, base, current, base_nn);
            base_nn = (p.types[current].flags & TF_OPTIONAL) == 0;
        }
        let result = cc_val_start(p, f, to);
        if base_nn { cc_text(f.out, "g_view_nn("); } else { cc_text(f.out, "g_view("); }
        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, source_array); cc_text(f.out, ");\n"); return result;
    }
    let value = cc_expr(p, f, node); return cc_convert(p, f, value, from, to, node, clone);
}
fn cc_bytes(out: u8[>..]&, text: const u8[:]) {
    out.push('"');
    var escaped: u8[256] = [0; 256];
    var at = 0;
    for byte in text {
        if at >= 252 { out.append(escaped[..at]); at = 0; }
        // Escape '_', '"', '\\', '?' and non-printable bytes so C trigraphs and
        // unit/helper scanners (`g_fn*`, `g_*`) never false-match inside literals.
        if byte >= 32 && byte <= 126 && byte != '"' && byte != '\\' && byte != '?' && byte != '_' {
            escaped[at] = byte; at++;
        } else if byte == '\n' || byte == '\r' || byte == '\t' || byte == '"' || byte == '\\' || byte == '?' {
            escaped[at] = '\\';
            if byte == '\n' { escaped[at + 1] = 'n'; }
            else if byte == '\r' { escaped[at + 1] = 'r'; }
            else if byte == '\t' { escaped[at + 1] = 't'; }
            else { escaped[at + 1] = byte; }
            at += 2;
        } else {
            escaped[at] = '\\';
            escaped[at + 1] = '0' + (byte >> 6);
            escaped[at + 2] = '0' + ((byte >> 3) & 7);
            escaped[at + 3] = '0' + (byte & 7);
            at += 4;
        }
    }
    out.append(escaped[..at]);
    out.push('"');
}
fn cc_function_result(p: Program&, function: i64) -> i64 {
    let type_id = p.nodes[function].type_id;
    if cc_kind(p, type_id) != TY_FN { return TYPE_VOID; } return p.types[type_id].element;
}
fn cc_multi_fixed(p: Program&, result: i64) -> bool {
    return cc_kind(p, result) == TY_TUPLE && !cc_tuple_channels(p, result);
}
fn cc_native_return(p: Program&, out: u8[>..]&, result: i64) {
    if cc_result_indirect(p, result) { cc_text(out, "void"); }
    else if cc_multi_fixed(p, result) { cc_type(out, p.nodes[p.types[result].first].type_id); }
    else { cc_type(out, result); }
}
fn cc_extra_results(p: Program&, out: u8[>..]&, result: i64, initial: bool, names: bool) -> bool {
    var comma = initial;
    if !cc_multi_fixed(p, result) { return comma; }
    var field = p.nodes[p.types[result].first].next; var i = 1;
    while field >= 0 {
        if comma { cc_text(out, ","); }
        cc_type(out, p.nodes[field].type_id); cc_text(out, " *");
        if names { cc_id(out, "g_out", i); }
        field = p.nodes[field].next; i++; comma = true;
    }
    return comma;
}
fn cc_function_type(p: Program&, out: u8[>..]&, type_id: i64) {
    let result = p.types[type_id].element;
    cc_native_return(p, out, result); cc_text(out, " (*)(");
    var param = p.types[type_id].first;
    while param >= 0 {
        if cc_kind(p, p.nodes[param].type_id) == TY_SLICE { cc_text(out, "GRef,int64_t"); }
        else { cc_type(out, p.nodes[param].type_id); if cc_indirect(p, p.nodes[param].type_id) { cc_text(out, "*"); } }
        if cc_flat_image_reference(p, p.nodes[param].type_id) { cc_text(out, ",GRef"); }
        if cc_run_reference(p, p.nodes[param].type_id) { cc_text(out, ",GRunRoot*"); }
        cc_text(out, ","); param = p.nodes[param].next;
    }
    if cc_extra_results(p, out, result, false, false) { cc_text(out, ","); }
    cc_text(out, "GClosure*");
    if cc_receives(p, result) { cc_text(out, ","); if cc_tuple_channels(p, result) { cc_text(out, "GRef*"); } else { cc_type(out, result); cc_text(out, "*"); } }
    cc_text(out, ")");
}
// A function value: a closure, which its callers call without a location.
recursive fn cc_closure_value(p: Program&, f: CcBody&, node: i64, function: i64, type_id: i64) -> i64 {
    if (p.nodes[function].flags & F_LOCATED) != 0 { cc_fail(p, node, "c: a located function cannot be a function value (mark_located_functions)"); return -1; }
    return cc_closure(p, f, function, type_id);
}
recursive fn cc_closure(p: Program&, f: CcBody&, function: i64, type_id: i64) -> i64 {
    if function < 0 || function >= f.layout.needs_env.len || !f.layout.needs_env[function] { cc_fail(p, function, "c: internal error: closure target missing env parameter"); return -1; }
    let result = cc_temp(p, f, type_id); var count = 0; var capture = node_captures(p, function);
    while capture >= 0 { count++; capture = p.nodes[capture].next; }
    cc_set(f, result); cc_text(f.out, "g_closure((void*)"); cc_id(f.out, "g_fn", function); cc_text(f.out, ","); cc_number(f.out, count); cc_text(f.out, ");\n");
    capture = node_captures(p, function); var index = 0;
    while capture >= 0 {
        let ref = cc_symbol_ref(p, f, p.nodes[capture].symbol, function);
        cc_id(f.out, "g_v", result); cc_text(f.out, "->captures["); cc_number(f.out, index); cc_text(f.out, "]="); cc_id(f.out, "g_v", ref); cc_text(f.out, ";\n");
        index++; capture = p.nodes[capture].next;
    }
    return result;
}

fn cc_use_type(p: Program&, used: bool[:], work: i32[>..]&, type_id: i64) {
    if type_id < 0 || type_id >= used.len || used[type_id] { return; }
    used[type_id] = true; work.push(type_id as i32);
}
fn cc_used_types(p: Program&, used: bool[:], work: i32[>..]&, emittable: const i32[:], indices: const i32[:]) {
    for s_id in 0..p.symbols.len {
        let symbol: const Symbol& = p.symbols[s_id];
        if (symbol.flags & (S_FUNCTION | S_TYPE | S_BUILTIN)) == 0 &&
           (symbol.owner < 0 || symbol.owner < indices.len && indices[symbol.owner] >= 0) {
            cc_use_type(p, used, work, symbol.type_id);
        }
    }
    for id in emittable { cc_use_type(p, used, work, p.nodes[id].type_id); }
    var at = 0;
    while at < work.len {
        let current = work[at]; at++;
        if !cc_concrete(p, current) { continue; }
        let t: const Type& = p.types[current];
        if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE || t.kind == TY_FN { cc_use_type(p, used, work, t.element); }
        var field = -1;
        if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 { field = p.nodes[t.declaration].first; }
        else if t.kind == TY_TUPLE || t.kind == TY_FN { field = t.first; }
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 { cc_use_type(p, used, work, p.nodes[field].type_id); }
            field = p.nodes[field].next;
        }
    }
}
fn cc_helper_name(p: Program&, out: u8[>..]&, prefix: const u8[:], id: i64) {
    cc_text(out, prefix); if cc_helper_indirect(p, id) { cc_text(out, "value_"); } cc_number(out, id);
}
fn cc_helper_value(p: Program&, out: u8[>..]&, id: i64, name: const u8[:]) {
    if cc_helper_indirect(p, id) { cc_text(out, "const "); } cc_type(out, id);
    if cc_helper_indirect(p, id) { cc_text(out, " *g_indirect_"); } else { cc_text(out, " "); } cc_text(out, name);
}
fn cc_helper_alias(p: Program&, out: u8[>..]&, id: i64, name: const u8[:], end: bool = false) {
    if !cc_helper_indirect(p, id) { return; }
    if end { cc_text(out, "#undef "); cc_text(out, name); cc_text(out, "\n"); }
    else { cc_text(out, "#define "); cc_text(out, name); cc_text(out, " (*g_indirect_"); cc_text(out, name); cc_text(out, ")\n"); }
}
recursive fn cc_emit_typedef_dfs(p: Program&, out: u8[>..]&, used: const bool[:], packed: const bool[:], emitted: bool[>..]&, visiting: bool[>..]&, id: i64) {
    if id < 0 || id >= used.len || !used[id] || !cc_concrete(p, id) || emitted[id] || visiting[id] { return; }
    visiting[id] = true;
    let t: const Type& = p.types[id];
    if cc_relative_tail_struct(p, id) {
        let tail_ty = p.nodes[t.tail].type_id;
        cc_emit_typedef_dfs(p, out, used, packed, emitted, visiting, tail_ty);
        cc_text(out, "#pragma pack(push,1)\ntypedef struct {unsigned char *g_prefix;");
        cc_type(out, tail_ty); cc_text(out, " g_tail;} "); cc_type(out, id); cc_text(out, ";\n#pragma pack(pop)\n");
    } else if packed[id] {
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) == 0 { cc_emit_typedef_dfs(p, out, used, packed, emitted, visiting, n.type_id); }
            field = n.next;
        }
        cc_text(out, "#pragma pack(push,1)\ntypedef struct {");
        field = p.nodes[t.declaration].first; var idx = 0; var pad_idx = 0; var cur = 0; var delta = 0;
        while field >= 0 {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) != 0 {
                let padding = node_layout_aux(p, field, n.aux);
                if padding > 0 { cc_text(out, "unsigned char "); cc_id(out, "g_p", pad_idx); cc_text(out, "["); cc_number(out, padding); cc_text(out, "];"); pad_idx++; cur += padding; }
            } else {
                let off = n.integer + delta;
                if off > cur { cc_text(out, "unsigned char "); cc_id(out, "g_p", pad_idx); cc_text(out, "["); cc_number(out, off - cur); cc_text(out, "];"); pad_idx++; cur = off; }
                cc_type(out, n.type_id); cc_text(out, " "); cc_id(out, "f", idx); cc_text(out, ";");
                let fsize = cc_frame_size(p, n.type_id);
                idx++; cur += fsize; delta += fsize - p.types[n.type_id].size;
            }
            field = n.next;
        }
        let total = cc_frame_size(p, id);
        if cur < total { cc_text(out, "unsigned char g_tail["); cc_number(out, total - cur); cc_text(out, "];"); }
        cc_text(out, "} "); cc_type(out, id); cc_text(out, ";\n#pragma pack(pop)\n");
    } else if t.kind == TY_TUPLE {
        var field = t.first;
        while field >= 0 {
            cc_emit_typedef_dfs(p, out, used, packed, emitted, visiting, p.nodes[field].type_id);
            field = p.nodes[field].next;
        }
        cc_text(out, "#pragma pack(push,1)\ntypedef "); cc_id(out, "struct g_tuple", id); cc_text(out, " {");
        field = t.first; var index = 0;
        while field >= 0 {
            cc_type(out, p.nodes[field].type_id); cc_text(out, " "); cc_id(out, "f", index); cc_text(out, ";");
            index++; field = p.nodes[field].next;
        }
        cc_text(out, "} "); cc_type(out, id); cc_text(out, ";\n#pragma pack(pop)\n");
    } else {
        let trailer = t.kind == TY_ENUM && cc_region_width(p, id) > 0;
        if trailer { cc_text(out, "#pragma pack(push,1)\n"); }
        cc_text(out, "typedef struct { unsigned char data["); var bytes = cc_frame_size(p, id); if trailer { bytes -= 8; }
        cc_number(out, bytes); cc_text(out, "]; "); if trailer { cc_text(out, "GRegion *region;"); } cc_text(out, "} ");
        cc_type(out, id); cc_text(out, ";\n"); if trailer { cc_text(out, "#pragma pack(pop)\n"); }
    }
    visiting[id] = false; emitted[id] = true;
}
fn cc_emit_typedefs(p: Program&, out: u8[>..]&, used: const bool[:], used_types: const i32[:], packed: const bool[:]) {
    var emitted: bool[>..] = []; emitted.resize(p.types.len, false);
    var visiting: bool[>..] = []; visiting.resize(p.types.len, false);
    for id in used_types {
        if !cc_concrete(p, id) { continue; }
        let t: const Type& = p.types[id];
        if cc_self_run(p, id) { cc_text(out, "typedef GRunRoot "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if cc_image_type(p, id) { cc_text(out, "typedef GImage "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if root_struct_type(p, id) {
            out.format("typedef struct {GRef fields[", cc_frame_size(p, id) / 8, "];} g_t", id, ";\n"); emitted[id] = true;
        }
        else if t.kind == TY_VOID { cc_text(out, "typedef void "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if t.kind == TY_BOOL { cc_text(out, "typedef uint8_t "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if t.kind == TY_INT {
            cc_text(out, "typedef ");
            if (t.flags & TF_UNSIGNED) != 0 { cc_text(out, "uint"); } else { cc_text(out, "int"); }
            cc_number(out, t.count); cc_text(out, "_t "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true;
        } else if t.kind == TY_FLOAT {
            cc_text(out, "typedef ");
            if t.count == 32 { cc_text(out, "float "); } else { cc_text(out, "double "); }
            cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true;
        } else if t.kind == TY_REF { cc_text(out, "typedef GRef "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if t.kind == TY_FN { cc_text(out, "typedef GClosure* "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if t.kind == TY_SLICE { cc_text(out, "typedef GSlice "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
        else if cc_owner(p, id) { cc_text(out, "typedef GArray "); cc_type(out, id); cc_text(out, ";\n"); emitted[id] = true; }
    }
    for id in used_types {
        if cc_concrete(p, id) && !emitted[id] {
            cc_emit_typedef_dfs(p, out, used, packed, emitted, visiting, id);
        }
    }
}

let CC_H_LOAD: i64 = 0;
let CC_H_STORE: i64 = 1;
let CC_H_INIT: i64 = 2;
let CC_H_MAP: i64 = 3;
let CC_H_CLONE: i64 = 4;
let CC_H_EQUAL: i64 = 5;
let CC_H_PRINT: i64 = 6;
let CC_H_NESTED: i64 = 7;
let CC_H_PUBLISH: i64 = 8;
let CC_H_PUB_CHAN: i64 = 9;
let CC_H_PHYS_SKIP: i64 = 10;
let CC_H_PHYS_LOAD: i64 = 11;
let CC_H_SELF_SKIP: i64 = 12;
let CC_H_IMG_CODEC: i64 = 13;
let CC_H_IMG_CHECK: i64 = 14;

inline fn cc_match_bytes(buf: const u8[:], at: i64, to: i64, pat: const u8[:]) -> bool {
    if at + pat.len > to { return false; }
    for i in 0..pat.len { if buf[at + i] != pat[i] { return false; } }
    return true;
}
inline fn cc_parse_helper_id(buf: const u8[:], at: i64, to: i64, limit: i64) -> i64 {
    if at >= to || buf[at] < '0' || buf[at] > '9' { return -1; }
    var id = 0; var i = at;
    while i < to && buf[i] >= '0' && buf[i] <= '9' {
        if id < limit { id = id * 10 + (buf[i] - '0') as i64; }
        i++;
    }
    if id >= limit || (i < to && cc_word_byte(buf[i])) { return -1; }
    return id;
}
fn cc_mark_helper(p: Program&, used: const bool[:], need: u16[>..]&, id: i64, kind: i64, images: bool, physical: const bool[:]) -> bool {
    if id < 0 || id >= used.len || !used[id] || !cc_concrete(p, id) || p.types[id].kind == TY_VOID { return false; }
    if kind == CC_H_IMG_CODEC && !images { return false; }
    if kind == CC_H_IMG_CHECK && (!images || !ci_verifiable(p, id)) { return false; }
    if kind == CC_H_INIT && cc_region_width(p, id) == 0 { return false; }
    if kind == CC_H_MAP && cc_region_width(p, id) == 0 && !cc_self_run(p, id) { return false; }
    if kind == CC_H_PUB_CHAN && p.types[id].kind != TY_TUPLE { return false; }
    if kind == CC_H_PHYS_LOAD && (!images || id >= physical.len || !physical[id]) { return false; }
    if kind == CC_H_SELF_SKIP && !cc_self_relative_image(p, id) { return false; }
    let bit = (1 << kind) as u16;
    if (need[id] & bit) != 0 { return false; }
    need[id] |= bit;
    return true;
}
inline fn cc_match_helper_at(buf: const u8[:], at: i64, to: i64, limit: i64, next_at: i64&) -> i64 {
    if buf[at + 1] != '_' || (at > 0 && cc_word_byte(buf[at - 1])) { next_at = at + 1; return -1; }
    let p2 = at + 2;
    let c2 = buf[p2];
    var kind: i64 = -1;
    var plen: i64 = 0;
    if c2 == 'l' {
        if cc_match_bytes(buf, p2, to, "load_nn_") { kind = CC_H_LOAD; plen = 8; }
        else if cc_match_bytes(buf, p2, to, "load_") { kind = CC_H_LOAD; plen = 5; }
    } else if c2 == 's' {
        if cc_match_bytes(buf, p2, to, "store_nn_") { kind = CC_H_STORE; plen = 9; }
        else if cc_match_bytes(buf, p2, to, "store_value_") { kind = CC_H_STORE; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "store_") { kind = CC_H_STORE; plen = 6; }
        else if cc_match_bytes(buf, p2, to, "self_skip_") { kind = CC_H_SELF_SKIP; plen = 10; }
        else if cc_match_bytes(buf, p2, to, "self_end_") { kind = CC_H_SELF_SKIP; plen = 9; }
    } else if c2 == 'i' {
        if cc_match_bytes(buf, p2, to, "init_") { kind = CC_H_INIT; plen = 5; }
        else if cc_match_bytes(buf, p2, to, "image_check_") { kind = CC_H_IMG_CHECK; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "image_size_") { kind = CC_H_IMG_CODEC; plen = 11; }
        else if cc_match_bytes(buf, p2, to, "image_skip_") { kind = CC_H_IMG_CODEC; plen = 11; }
        else if cc_match_bytes(buf, p2, to, "image_write_") { kind = CC_H_IMG_CODEC; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "image_unpack_") { kind = CC_H_IMG_CODEC; plen = 13; }
        else if cc_match_bytes(buf, p2, to, "image_read_") { kind = CC_H_IMG_CODEC; plen = 11; }
    } else if c2 == 'n' {
        if cc_match_bytes(buf, p2, to, "native_load_") { kind = CC_H_LOAD; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "nested_value_") { kind = CC_H_NESTED; plen = 13; }
        else if cc_match_bytes(buf, p2, to, "nested_") { kind = CC_H_NESTED; plen = 7; }
    } else if c2 == 'p' {
        if cc_match_bytes(buf, p2, to, "print_value_") { kind = CC_H_PRINT; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "print_") { kind = CC_H_PRINT; plen = 6; }
        else if cc_match_bytes(buf, p2, to, "publish_channels_") { kind = CC_H_PUB_CHAN; plen = 17; }
        else if cc_match_bytes(buf, p2, to, "publish_") { kind = CC_H_PUBLISH; plen = 8; }
        else if cc_match_bytes(buf, p2, to, "physical_skip_") { kind = CC_H_PHYS_SKIP; plen = 14; }
        else if cc_match_bytes(buf, p2, to, "physical_load_") { kind = CC_H_PHYS_LOAD; plen = 14; }
        else if cc_match_bytes(buf, p2, to, "packed_load_") { kind = CC_H_LOAD; plen = 12; }
    } else if c2 == 'm' {
        if cc_match_bytes(buf, p2, to, "map_") { kind = CC_H_MAP; plen = 4; }
    } else if c2 == 'c' {
        if cc_match_bytes(buf, p2, to, "clone_value_") { kind = CC_H_CLONE; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "clone_") { kind = CC_H_CLONE; plen = 6; }
    } else if c2 == 'e' {
        if cc_match_bytes(buf, p2, to, "equal_value_") { kind = CC_H_EQUAL; plen = 12; }
        else if cc_match_bytes(buf, p2, to, "equal_") { kind = CC_H_EQUAL; plen = 6; }
    }
    if kind >= 0 {
        next_at = p2 + plen;
        let id = cc_parse_helper_id(buf, next_at, to, limit);
        if id >= 0 { return (id << 4) | kind; }
        return -1;
    }
    next_at = at + 1;
    return -1;
}
fn cc_scan_worker_helpers(buf: const u8[:], to: i64, limit: i64, w_need: u16[>..]&,
                          out_helpers: i32[:], helper_at: i64&, set_g: const ByteSet&, set_c5: const ByteSet&) -> bool {
    var at = 0;
    while at + 6 < to {
        let found = byte_set_pair(buf[at..to], set_g, 5, set_c5);
        if found < 0 { return true; }
        at += found;
        if at + 6 >= to { return true; }
        var next_at = at + 1;
        let item = cc_match_helper_at(buf, at, to, limit, next_at);
        at = next_at;
        if item < 0 { continue; }
        let id = item >> 4;
        let bit = (1 << (item & 15)) as u16;
        if (w_need[id] & bit) != 0 { continue; }
        if helper_at >= out_helpers.len { return false; }
        w_need[id] |= bit;
        out_helpers[helper_at] = item as i32;
        helper_at++;
    }
    return true;
}
fn cc_scan_helpers(p: Program&, buf: const u8[:], from: i64, to: i64, used: const bool[:], need: u16[>..]&,
                   work: i64[>..]&?, images: bool, physical: const bool[:], set_g: const ByteSet&, set_c5: const ByteSet&) {
    let limit = used.len;
    var at = from;
    while at + 6 < to {
        let found = byte_set_pair(buf[at..to], set_g, 5, set_c5);
        if found < 0 { return; }
        at += found;
        if at + 6 >= to { return; }
        var next_at = at + 1;
        let item = cc_match_helper_at(buf, at, to, limit, next_at);
        at = next_at;
        if item >= 0 && cc_mark_helper(p, used, need, item >> 4, item & 15, images, physical) && work != null {
            work.push(item);
        }
    }
}
fn cc_emit_indirect_wrap(decls: u8[>..]&, prefix: const u8[:], id: i64, params: const u8[:], args: const u8[:]) {
    cc_text(decls, "#define "); cc_id(decls, prefix, id); cc_text(decls, params);
    cc_text(decls, " "); cc_text(decls, prefix); cc_id(decls, "value_", id); cc_text(decls, args); cc_text(decls, "\n");
}
fn cc_emit_helper_item(p: Program&, decls: u8[>..]&, defs: u8[>..]&, id: i64, kind: i64) {
    let t: const Type& = p.types[id];
    if kind == CC_H_LOAD {
        if cc_helper_indirect(p, id) {
            cc_text(decls, "#define "); cc_id(decls, "g_load_", id); cc_text(decls, "(p) (*(const "); cc_type(decls, id); cc_text(decls, "*)g_address(p))\n");
            cc_text(decls, "#define "); cc_id(decls, "g_load_nn_", id); cc_text(decls, "(p) (*(const "); cc_type(decls, id); cc_text(decls, "*)g_ptr(p))\n");
        }
        if cc_image_type(p, id) { decls.format("static GS_INLINE g_t", id, " g_native_load_", id, "(GRef p){g_t", id, " value;memcpy(&value,g_address(p),sizeof value);return value;}\n"); }
        else { decls.format("#define g_native_load_", id, " g_load_", id, "\n"); }
        if !cc_helper_indirect(p, id) {
            let small = cc_frame_size(p, id) <= 64;
            if cc_image_type(p, id) {
                cc_text(decls, "static "); cc_type(decls, id); cc_id(decls, " g_load_", id); cc_text(decls, "(GRef p);\n");
                decls.format("#define g_load_nn_", id, " g_load_", id, "\n");
                cc_text(defs, "static "); cc_type(defs, id); cc_id(defs, " g_load_", id); cc_text(defs, "(GRef p) {");
                cc_text(defs, "const uint8_t *start=g_address(p);return (GImage){(uint8_t*)start,(uint8_t*)"); cc_id(defs, "g_image_skip_", id); cc_text(defs, "(start),NULL};}\n");
            } else if t.kind == TY_INT && t.storage != 0 {
                cc_text(decls, "static GS_INLINE "); cc_type(decls, id); cc_id(decls, " g_load_", id); cc_text(decls, "(GRef p) {return gs_zig_read(g_address(p));}\n");
                decls.format("#define g_load_nn_", id, " g_load_", id, "\n");
            } else if cc_relative_cell(p, id) {
                cc_text(decls, "static "); cc_type(decls, id); cc_id(decls, " g_load_", id); cc_text(decls, "(GRef p) {return g_relative_load(p,"); cc_number(decls, t.length_storage); cc_text(decls, ",");
                if (t.flags & TF_OPTIONAL) != 0 { cc_text(decls, "1"); } else { cc_text(decls, "0"); }
                cc_text(decls, ","); cc_relative_origin(p, decls, id); cc_text(decls, ");}\n");
                decls.format("#define g_load_nn_", id, " g_load_", id, "\n");
                if t.length_storage == 0 {
                    decls.format("static GRef g_packed_load_", id, "(GRef p){const uint8_t *cell=g_address(p);return g_relative_var_load(p,cell+gs_uleb_size(cell),");
                    if (t.flags & TF_OPTIONAL) != 0 { decls.append("1,"); } else { decls.append("0,"); }
                    cc_relative_origin(p, decls, id); decls.append(",NULL);}\n");
                }
            } else {
                if small { cc_text(decls, "static GS_INLINE "); } else { cc_text(decls, "static inline "); }
                cc_type(decls, id); cc_id(decls, " g_load_", id); cc_text(decls, "(GRef p) {"); cc_type(decls, id); cc_text(decls, " v; memcpy(&v,g_address(p),sizeof v); return v;}\n");
                if small { cc_text(decls, "static GS_INLINE "); } else { cc_text(decls, "static inline "); }
                cc_type(decls, id); cc_id(decls, " g_load_nn_", id); cc_text(decls, "(GRef p) {"); cc_type(decls, id); cc_text(decls, " v; memcpy(&v,g_ptr(p),sizeof v); return v;}\n");
            }
        }
    } else if kind == CC_H_STORE {
        if cc_helper_indirect(p, id) {
            cc_emit_indirect_wrap(decls, "g_store_", id, "(p,v)", "((p),&(v))");
            decls.format("#define g_store_nn_", id, " g_store_", id, "\n");
        }
        if cc_simple_store(p, id) {
            let small = cc_frame_size(p, id) <= 64;
            let qual = if small { "static GS_INLINE void " } else { "static inline void " };
            cc_text(decls, qual); cc_id(decls, "g_store_", id); cc_text(decls, "(GRef p,"); cc_type(decls, id); cc_text(decls, " v){g_copy_bytes(g_address(p),&v,sizeof v);}\n");
            cc_text(decls, qual); cc_id(decls, "g_store_nn_", id); cc_text(decls, "(GRef p,"); cc_type(decls, id); cc_text(decls, " v){g_copy_bytes(g_ptr(p),&v,sizeof v);}\n");
        } else {
            cc_text(decls, "static void "); cc_helper_name(p, decls, "g_store_", id); cc_text(decls, "(GRef p,"); cc_helper_value(p, decls, id, "v"); cc_text(decls, ");\n");
            if !cc_helper_indirect(p, id) { decls.format("#define g_store_nn_", id, " g_store_", id, "\n"); }
            cc_emit_store(p, defs, id);
        }
    } else if kind == CC_H_INIT {
        cc_id(decls, "static void g_init_", id); cc_text(decls, "(GRef p,int64_t slot);\n");
        cc_emit_init(p, defs, id);
    } else if kind == CC_H_MAP {
        cc_id(decls, "static void g_map_", id); cc_text(decls, "(GRef source,GRef target,GPublication *links);\n");
        cc_emit_map(p, defs, id);
    } else if kind == CC_H_CLONE {
        let regions = cc_region_width(p, id);
        if cc_helper_indirect(p, id) {
            cc_text(decls, "#define "); cc_id(decls, "g_clone_", id); cc_text(decls, "(v"); if regions > 0 { cc_text(decls, ",slot"); }
            cc_text(decls, ") (*"); cc_id(decls, "g_clone_value_", id); cc_text(decls, "(&(v)"); if regions > 0 { cc_text(decls, ",(slot)"); } cc_text(decls, "))\n");
        }
        if !cc_needs_clone(p, id, 0) && regions == 0 {
            cc_text(decls, "#define "); cc_helper_name(p, decls, "g_clone_", id); cc_text(decls, "(v) (v)\n");
        } else {
            cc_text(decls, "static "); if cc_helper_indirect(p, id) { cc_text(decls, "const "); } cc_type(decls, id);
            if cc_helper_indirect(p, id) { cc_text(decls, " *"); } else { cc_text(decls, " "); } cc_helper_name(p, decls, "g_clone_", id); cc_text(decls, "("); cc_helper_value(p, decls, id, "v");
            if regions > 0 { cc_text(decls, ",int64_t slot"); } cc_text(decls, ");\n");
            cc_emit_clone(p, defs, id);
        }
    } else if kind == CC_H_EQUAL {
        if cc_helper_indirect(p, id) { cc_emit_indirect_wrap(decls, "g_equal_", id, "(a,b)", "(&(a),&(b))"); }
        cc_text(decls, "static int "); cc_helper_name(p, decls, "g_equal_", id); cc_text(decls, "("); cc_helper_value(p, decls, id, "a"); cc_text(decls, ","); cc_helper_value(p, decls, id, "b"); cc_text(decls, ");\n");
        cc_emit_equal(p, defs, id);
    } else if kind == CC_H_PRINT || kind == CC_H_NESTED {
        let pref = if kind == CC_H_PRINT { "g_print_" } else { "g_nested_" };
        if cc_helper_indirect(p, id) { cc_emit_indirect_wrap(decls, pref, id, "(out,v)", "((out),&(v))"); }
        cc_text(decls, "static void "); cc_helper_name(p, decls, pref, id); cc_text(decls, "(GArray *out,"); cc_helper_value(p, decls, id, "v"); cc_text(decls, ");\n");
        if kind == CC_H_PRINT { cc_emit_print(p, defs, id); } else { cc_emit_nested(p, defs, id); }
    } else if kind == CC_H_PUBLISH {
        cc_id(decls, "static void g_publish_", id); cc_text(decls, "(void *p,const void *source);\n");
        cc_id(defs, "static void g_publish_", id); cc_text(defs, "(void *p,const void *source){");
        if cc_self_run(p, id) { defs.format("g_run_land((GRunRoot*)p,(const GRunRoot*)source,g_self_skip_", t.element, ");}\n"); }
        else if cc_image_type(p, id) { cc_text(defs, "GImage value;memcpy(&value,source,sizeof value);g_image_copy_into(g_ref(p),value); }\n"); }
        else if cc_relative_cell(p, id) || t.kind == TY_INT && t.storage != 0 { cc_text(defs, "g_move_bytes(p,source,sizeof(g_t"); cc_number(defs, id); cc_text(defs, "));}\n"); }
        else { cc_id(defs, "g_store_", id); cc_text(defs, "(g_ref(p),"); cc_id(defs, "g_load_", id); cc_text(defs, "(g_ref(source)));}\n"); }
    } else if kind == CC_H_PUB_CHAN {
        cc_id(decls, "static void g_publish_channels_", id); cc_text(decls, "(void *p,const void *source);\n");
        cc_id(defs, "static void g_publish_channels_", id); cc_text(defs, "(void *p,const void *source){GRef *a=p;const GRef *b=source;\n");
        var field = t.first; var ordinal = 0;
        while field >= 0 {
            cc_text(defs, "if(a["); cc_number(defs, ordinal); cc_text(defs, "]!=b["); cc_number(defs, ordinal); cc_text(defs, "])");
            cc_id(defs, "g_publish_", p.nodes[field].type_id); cc_text(defs, "(g_address(a["); cc_number(defs, ordinal); cc_text(defs, "]),g_address(b["); cc_number(defs, ordinal); cc_text(defs, "]));\n");
            field = p.nodes[field].next; ordinal++;
        }
        cc_text(defs, "}\n");
    } else if kind == CC_H_PHYS_SKIP {
        if cc_size_class(p, id) == 0 { decls.format("#define g_physical_skip_", id, "(image) ((image)+", t.size, ")\n"); }
        else if cc_packed_pool_ref(p, id) { decls.format("#define g_physical_skip_", id, "(image) ((image)+gs_uleb_size(image))\n"); }
        else { decls.format("#define g_physical_skip_", id, " g_image_skip_", id, "\n"); }
    } else if kind == CC_H_PHYS_LOAD {
        decls.format("static g_t", id, " g_physical_load_", id, "(const uint8_t *cell,const uint8_t *end);\n");
        if t.kind == TY_ARRAY && t.array_kind == A_VAR && t.element == TYPE_U8 {
            defs.format("static g_t", id, " g_physical_load_", id, "(const uint8_t *cell,const uint8_t *end){int64_t count;const uint8_t *data=g_image_count_check(cell,end,", t.length_storage, ",&count);if(!data || (uint64_t)count>(uintptr_t)end-(uintptr_t)data)g_panic(\"invalid bounded byte image\");return (GImage){(uint8_t*)cell,(uint8_t*)data+count,NULL};}\n");
        } else {
            defs.format("static g_t", id, " g_physical_load_", id, "(const uint8_t *cell,const uint8_t *end){(void)g_relative_cell_skip(cell,end,", cc_physical_cell_width(p, id), ");\n");
            if cc_relative_cell(p, id) {
                if t.length_storage == 0 { defs.append("return g_relative_var_load(g_ref(cell),end,"); }
                else { defs.format("return g_relative_load(g_ref(cell),", t.length_storage, ","); }
                if (t.flags & TF_OPTIONAL) != 0 { defs.append("1,"); } else { defs.append("0,"); }
                cc_relative_origin(p, defs, id);
                if t.length_storage == 0 { defs.append(",NULL);}"); } else { defs.append(");}"); }
            } else { defs.format("return g_load_", id, "(g_ref(cell));}"); }
            defs.push(10);
        }
    } else if kind == CC_H_SELF_SKIP {
        decls.format("static const uint8_t *g_self_skip_", id, "(const uint8_t*,const uint8_t*);\n",
            "static const uint8_t *g_self_end_", id, "(const uint8_t*,const uint8_t*);\n");
        defs.format("static const uint8_t *g_self_skip_", id, "(const uint8_t *start,const uint8_t *end){const uint8_t *cell=start;\n");
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let n: const Node& = p.nodes[field]; field = n.next;
            if (n.flags & F_PAD) != 0 { let padding = node_layout_aux(p, field, n.aux); if padding > 0 { defs.format("cell=g_relative_cell_skip(cell,end,", padding, ");\n"); } }
            else {
                let ft: const Type& = p.types[n.type_id];
                if ft.kind == TY_ARRAY { defs.format("int64_t count;const uint8_t *data=g_image_count_check(cell,end,", ft.length_storage, ",&count);if(!data || (uint64_t)count>(uintptr_t)end-(uintptr_t)data)g_panic(\"invalid bounded self image text\");cell=data+count;\n"); }
                else {
                    defs.format("(void)g_relative_cell_skip(cell,end,", cc_physical_cell_width(p, n.type_id), ");\n");
                    if ft.kind == TY_REF { defs.format("if(g_relative_load(g_ref(cell),", ft.length_storage, ",0,0)!=g_ref(start))g_panic(\"pure-self image target mismatch\");\n"); }
                    defs.format("cell=g_relative_cell_skip(cell,end,", cc_physical_cell_width(p, n.type_id), ");\n");
                }
            }
        }
        defs.format("return cell;}\nstatic const uint8_t *g_self_end_", id, "(const uint8_t *start,const uint8_t *end){const uint8_t *next=g_self_skip_", id, "(start,end);if(next!=end)g_panic(\"pure-self image trailing bytes\");return next;}\n");
    } else if kind == CC_H_IMG_CODEC {
        ci_emit_type_decls(decls, id);
        ci_emit_type(p, defs, id);
    } else if kind == CC_H_IMG_CHECK {
        ci_verify_type_decl(p, decls, id);
        ci_verify_type(p, defs, id);
    }
}
fn cc_emit_demanded_helpers(p: Program&, out: u8[>..]&, used: const bool[:], used_types: const i32[:], mid_out: const u8[:], tail_out: const u8[:],
                            global_images: const u8[:], dispatched: bool, buckets: const CcEmitBucket[:],
                            serial_or_retry: const u8[:], images: bool) {
    var physical: bool[>..] = [];
    if images {
        physical.resize(p.types.len, false);
        for id in used_types {
            if !cc_bounded_relative_image(p, id) { continue; }
            var field = p.nodes[p.types[id].declaration].first;
            while field >= 0 { let n: const Node& = p.nodes[field]; if (n.flags & F_PAD) == 0 { physical[n.type_id] = true; } field = n.next; }
        }
    }
    var need: u16[>..] = []; need.resize(p.types.len, 0);
    let set_g = byte_set("g"); let set_c5 = byte_set("_tdrfgnalski");
    cc_scan_helpers(p, mid_out, 0, mid_out.len, used, need, null, images, physical, set_g, set_c5);
    if global_images.len > 0 {
        cc_scan_helpers(p, global_images, 0, global_images.len, used, need, null, images, physical, set_g, set_c5);
    }
    if dispatched {
        for bucket in buckets {
            for hi in 0..bucket.helper_count {
                let item = bucket.helpers[hi] as i64;
                cc_mark_helper(p, used, need, item >> 4, item & 15, images, physical);
            }
            if bucket.helpers_overflow {
                cc_scan_helpers(p, bucket.bytes, 0, bucket.byte_total, used, need, null, images, physical, set_g, set_c5);
            }
        }
        if serial_or_retry.len > 0 {
            cc_scan_helpers(p, serial_or_retry, 0, serial_or_retry.len, used, need, null, images, physical, set_g, set_c5);
        }
    } else {
        cc_scan_helpers(p, serial_or_retry, 0, serial_or_retry.len, used, need, null, images, physical, set_g, set_c5);
    }
    cc_scan_helpers(p, tail_out, 0, tail_out.len, used, need, null, images, physical, set_g, set_c5);
    var work: i64[>..] = [];
    for id in used_types {
        let mask = need[id];
        if mask == 0 { continue; }
        for kind in 0..15 {
            if (mask & ((1 << kind) as u16)) != 0 { work.push((id << 4) | kind); }
        }
    }
    var decls: u8[>..] = []; var defs: u8[>..] = [];
    var cursor = 0;
    while cursor < work.len {
        let item = work[cursor]; cursor++;
        let id = item >> 4; let kind = item & 15;
        let decl_start = decls.len; let def_start = defs.len;
        cc_emit_helper_item(p, decls, defs, id, kind);
        if decls.len > decl_start { cc_scan_helpers(p, decls, decl_start, decls.len, used, need, work, images, physical, set_g, set_c5); }
        if defs.len > def_start { cc_scan_helpers(p, defs, def_start, defs.len, used, need, work, images, physical, set_g, set_c5); }
    }
    out.append(decls);
    out.append(defs);
}
fn cc_emit_init(p: Program&, out: u8[>..]&, id: i64) {
    let width = cc_region_width(p, id); if width == 0 { return; }
    let t: const Type& = p.types[id];
    cc_id(out, "static void g_init_", id); cc_text(out, "(GRef p,int64_t slot){\n");
    if cc_self_run(p, id) { cc_text(out, "GRunRoot value=g_run_root(slot);g_copy_bytes(g_address(p),&value,sizeof value);\n"); }
    else if cc_image_type(p, id) { cc_text(out, "GImage value=g_image(slot);g_copy_bytes(g_address(p),&value,sizeof value);\n"); }
    else if cc_owner(p, id) {
        // Runs of variable-size elements write at the region's top before
        // reserving, so only fixed-size elements leave the region unmapped.
        if cc_size_class(p, t.element) == 1 { cc_text(out, "GArray value=g_mapped_array(slot);g_copy_bytes(g_address(p),&value,sizeof value);\n"); }
        else { cc_text(out, "GArray value=g_array(slot);g_copy_bytes(g_address(p),&value,sizeof value);\n"); }
    } else if cc_relative_tail_struct(p, id) {
        let total_prefix = cc_relative_tail_prefix_bytes(p, id);
        cc_text(out, "unsigned char *g_hdr=g_tail_prefix_begin(slot,"); cc_number(out, total_prefix); cc_text(out, ");\n");
        var cur = id; var struct_off = 0; var pref_off = 0;
        while cc_relative_tail_struct(p, cur) {
            cc_text(out, "{unsigned char *g_p=g_hdr+"); cc_number(out, pref_off);
            cc_text(out, ";g_copy_bytes(g_address(p)+"); cc_number(out, struct_off); cc_text(out, ",&g_p,sizeof g_p);}\n");
            struct_off += 8; pref_off += p.types[cur].prefix;
            cur = p.nodes[p.types[cur].tail].type_id;
        }
        cc_id(out, "g_init_", cur); cc_text(out, "(g_offset(p,"); cc_number(out, struct_off); cc_text(out, "),slot);\n");
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        var field = p.nodes[t.declaration].first; var offset = 0;
        while field >= 0 {
            let n: const Node& = p.nodes[field]; let count = cc_region_width(p, n.type_id);
            if (n.flags & F_PAD) == 0 && count > 0 {
                cc_id(out, "g_init_", n.type_id);
                if root_struct_type(p, id) { cc_text(out, "(g_component(p,"); } else { cc_text(out, "(g_offset(p,"); } cc_number(out, cc_field_offset(p, id, field));
                cc_text(out, "),slot+"); cc_number(out, offset); cc_text(out, ");\n"); offset += count;
            }
            field = n.next;
        }
    } else if t.kind == TY_TUPLE {
        var part = t.first; var index = 0; var offset = 0;
        while part >= 0 {
            let type_id = p.nodes[part].type_id; let count = cc_region_width(p, type_id);
            if count > 0 {
                cc_id(out, "g_init_", type_id); cc_text(out, "(g_offset(p,offsetof("); cc_type(out, id);
                cc_text(out, ","); cc_id(out, "f", index); cc_text(out, ")),slot+"); cc_number(out, offset); cc_text(out, ");\n"); offset += count;
            }
            index++; part = p.nodes[part].next;
        }
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        cc_text(out, "{GRegion *g_er=g_region(slot);g_er->entry=g_er->stack.top;g_copy_bytes(g_address(p)+offsetof("); cc_type(out, id); cc_text(out, ",region),&g_er,sizeof g_er);}\n");
        cc_text(out, "switch(g_read_length(g_address(p),"); cc_number(out, t.length_storage); cc_text(out, ")){\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id;
            if cc_region_width(p, payload) > 0 {
                cc_text(out, "case "); cc_number(out, p.nodes[variant].integer); cc_text(out, ":"); cc_id(out, "g_init_", payload);
                cc_text(out, "(g_offset(p,"); cc_number(out, t.length_storage); cc_text(out, "),slot);break;\n");
            }
            variant = p.nodes[variant].next;
        }
        cc_text(out, "default:break;}\n");
    }
    cc_text(out, "}\n");
}
fn cc_emit_store(p: Program&, out: u8[>..]&, id: i64) {
    if cc_simple_store(p, id) { return; }
    if cc_self_run(p, id) { out.format("static void g_store_", id, "(GRef p,g_t", id, " v){g_run_land((GRunRoot*)g_address(p),&v,g_self_skip_", p.types[id].element, ");}\n"); return; }

    let t: const Type& = p.types[id]; let width = cc_region_width(p, id);
    cc_text(out, "static void "); cc_helper_name(p, out, "g_store_", id); cc_text(out, "(GRef p,"); cc_helper_value(p, out, id, "v"); cc_text(out, "){\n");
    cc_helper_alias(p, out, id, "v");
    defer { cc_helper_alias(p, out, id, "v", true); }
    if root_struct_type(p, id) { cc_text(out, "if(memcmp(g_address(p),&v,sizeof v))g_panic(\"root descriptor cannot be copied\");}\n"); return; }
    if cc_image_type(p, id) { cc_text(out, "g_image_copy_into(p,v);}\n"); return; }
    if t.kind == TY_INT && t.storage != 0 { cc_text(out, "gs_zig_write(g_address(p),v);}\n"); return; }
    if t.kind == TY_ARRAY && cc_owner(p, id) && cc_size_class(p, t.element) == 1 {
        cc_text(out, "GArray source,target;memcpy(&source,&v,sizeof source);memcpy(&target,g_address(p),sizeof target);const uint8_t *end=source.data;\n");
        cc_text(out, "if(source.region==target.region && source.data==target.data){g_copy_bytes(g_address(p),&source,sizeof source);g_header_changed(p);return;}\n");
        out.format("for(int64_t i=0;i<source.len;i++)end=g_physical_skip_", t.element, "(end);int64_t bytes=end-source.data;g_begin_builder(p);\n",
            "uint8_t *data=g_image_space(target.region,bytes);if(bytes)g_move_bytes(data,source.data,(size_t)bytes);g_image_commit(p,data+bytes,source.len);}\n"); return;
    }
    if cc_relative_cell(p, id) {
        cc_text(out, "g_relative_store(p,v,"); cc_number(out, t.length_storage); cc_text(out, ",");
        if (t.flags & TF_OPTIONAL) != 0 { cc_text(out, "1"); } else { cc_text(out, "0"); }
        cc_text(out, ","); cc_relative_origin(p, out, id); cc_text(out, ",\"<native>\",0);}\n"); return;
    }
    if !cc_needs_clone(p, id, 0) { cc_text(out, "g_move_bytes(g_address(p),&v,sizeof v);}\n"); return; }
    if cc_owner(p, id) {
        // A result built in its destination's region is the same array even
        // when the destination was made before the region was reserved; and
        // the target's own first bytes reserve its region and move its data.
        cc_text(out, "GArray source,target;memcpy(&source,&v,sizeof source);memcpy(&target,g_address(p),sizeof target);g_array_resolve(&source);g_array_resolve(&target);\n");
        cc_text(out, "if(source.region==target.region && source.data==target.data){g_copy_bytes(g_address(p),&source,sizeof source);g_header_changed(p);return;}\n");
        cc_text(out, "g_reserve(p,"); cc_array_args(p, out, id); cc_text(out, ",source.len);memcpy(&target,g_address(p),sizeof target);\n");
        if cc_needs_clone(p, t.element, 0) {
            cc_text(out, "for(int64_t i=0;i<source.len;i++){"); cc_id(out, "g_store_", t.element); cc_text(out, "(g_ref(target.data+i*");
            cc_number(out, cc_frame_size(p, t.element)); cc_text(out, "),"); cc_id(out, "g_native_load_", t.element);
            cc_text(out, "(g_ref(source.data+i*"); cc_number(out, cc_frame_size(p, t.element)); cc_text(out, ")));}\n");
        } else {
            cc_text(out, "if(source.len)g_move_bytes(target.data,source.data,(size_t)source.len*"); cc_number(out, cc_frame_size(p, t.element)); cc_text(out, ");\n");
        }
        cc_text(out, "g_set_len(p,"); cc_array_args(p, out, id, false); cc_text(out, ",source.len);\n");
    } else if cc_relative_tail_struct(p, id) {
        let tail_ty = p.nodes[t.tail].type_id;
        let pref = t.prefix;
        cc_text(out, "unsigned char *g_dst_pref=g_address(g_moving(p,0));\n");
        if pref > 0 {
            cc_text(out, "if(v.g_prefix && v.g_prefix!=g_dst_pref)g_move_bytes(g_dst_pref,v.g_prefix,"); cc_number(out, pref); cc_text(out, ");\n");
        }
        cc_id(out, "g_store_", tail_ty); cc_text(out, "(g_offset(p,8),v.g_tail);\n");
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) != 0 {
                cc_text(out, "g_copy_bytes(g_address(g_offset(p,"); cc_number(out, cc_field_offset(p, id, field)); cc_text(out, ")),g_address(g_offset(g_ref(&v),");
                cc_number(out, cc_field_offset(p, id, field)); cc_text(out, ")),"); cc_number(out, node_layout_aux(p, field, n.aux)); cc_text(out, ");\n");
            } else {
                cc_id(out, "g_store_", n.type_id); cc_text(out, "(g_offset(p,"); cc_number(out, cc_field_offset(p, id, field)); cc_text(out, "),");
                cc_id(out, "g_native_load_", n.type_id); cc_text(out, "(g_offset(g_ref(&v),"); cc_number(out, cc_field_offset(p, id, field)); cc_text(out, ")));\n");
            }
            field = n.next;
        }
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        if width > 0 {
            cc_text(out, "GRegion *region;memcpy(&region,g_address(p)+offsetof("); cc_type(out, id); cc_text(out, ",region),sizeof region);\n");
            cc_text(out, "if(!region)g_panic(\"enum has no receiving region\");if(v.region==region){g_copy_bytes(g_address(p),&v,sizeof v);return;}\n");
            cc_text(out, "g_copy_bytes(g_address(p),&v,sizeof v);g_copy_bytes(g_address(p)+offsetof("); cc_type(out, id); cc_text(out, ",region),&region,sizeof region);region->stack.top=region->entry;\n");
        } else { cc_text(out, "g_copy_bytes(g_address(p),&v,sizeof v);\n"); }
        cc_text(out, "switch(g_read_length(&v,"); cc_number(out, t.length_storage); cc_text(out, ")){\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id;
            if cc_needs_clone(p, payload, 0) {
                cc_text(out, "case "); cc_number(out, p.nodes[variant].integer); cc_text(out, ":{\n");
                if cc_region_width(p, payload) > 0 {
                    cc_id(out, "g_init_", payload); cc_text(out, "(g_offset(p,"); cc_number(out, t.length_storage); cc_text(out, "),region-g_regions);\n");
                }
                cc_id(out, "g_store_", payload); cc_text(out, "(g_offset(p,"); cc_number(out, t.length_storage);
                cc_text(out, "),"); cc_id(out, "g_native_load_", payload); cc_text(out, "(g_offset(g_ref(&v),"); cc_number(out, t.length_storage); cc_text(out, ")));break;}\n");
            }
            variant = p.nodes[variant].next;
        }
        cc_text(out, "default:break;}\n");
    } else if t.kind == TY_TUPLE {
        var part = t.first; var index = 0;
        while part >= 0 {
            if cc_relative_cell(p, p.nodes[part].type_id) {
                cc_text(out, "g_move_bytes(g_address(g_offset(p,offsetof("); cc_type(out, id); cc_text(out, ","); cc_id(out, "f", index); cc_text(out, "))),&v."); cc_id(out, "f", index); cc_text(out, ",sizeof(GRef));\n");
            } else {
                cc_id(out, "g_store_", p.nodes[part].type_id); cc_text(out, "(g_offset(p,offsetof("); cc_type(out, id);
                cc_text(out, ","); cc_id(out, "f", index); cc_text(out, ")),v."); cc_id(out, "f", index); cc_text(out, ");\n");
            }
            index++; part = p.nodes[part].next;
        }
    }
    cc_text(out, "}\n");
}
fn cc_emit_clone(p: Program&, out: u8[>..]&, id: i64) {
    let t: const Type& = p.types[id]; if !cc_concrete(p, id) || t.kind == TY_VOID { return; }
    let width = cc_region_width(p, id);
    if !cc_needs_clone(p, id, 0) && width == 0 { return; }
    if cc_helper_indirect(p, id) {
        cc_text(out, "static const "); cc_type(out, id); cc_id(out, " *g_clone_value_", id); cc_text(out, "(const "); cc_type(out, id); cc_text(out, " *v");
        if width > 0 { cc_text(out, ",int64_t slot"); } cc_text(out, "){\n");
        if !cc_needs_clone(p, id, 0) { cc_text(out, "return v;}\n"); return; }
        cc_type(out, id); cc_text(out, " *result=("); cc_type(out, id); cc_text(out, "*)g_fixed_alloc(sizeof *result);memset(result,0,sizeof *result);\n");
        if width > 0 { cc_id(out, "g_init_", id); cc_text(out, "(g_ref(result),slot);\n"); }
        cc_id(out, "g_store_", id); cc_text(out, "(g_ref(result),*v);return result;}\n"); return;
    }
    cc_text(out, "static "); cc_type(out, id); cc_id(out, " g_clone_", id); cc_text(out, "("); cc_type(out, id); cc_text(out, " v");
    if width > 0 { cc_text(out, ",int64_t slot"); }
    cc_text(out, "){\n");
    if !cc_needs_clone(p, id, 0) { cc_text(out, "return v;}\n"); return; }
    cc_type(out, id); cc_text(out, " result="); cc_zero_initializer(p, out, id); cc_text(out, ";\n");
    if width > 0 { cc_id(out, "g_init_", id); cc_text(out, "(g_ref(&result),slot);\n"); }
    cc_id(out, "g_store_", id); cc_text(out, "(g_ref(&result),v);return result;}\n");
}
fn cc_print_field(p: Program&, out: u8[>..]&, type_id: i64, field: i64, separator: bool) {
    let n: const Node& = p.nodes[field];
    if cc_bounded_relative_image(p, type_id) {
        if (n.flags & F_PAD) != 0 { let padding = node_layout_aux(p, field, n.aux); if padding > 0 { out.format("g_cursor=g_relative_cell_skip(g_cursor,v.end,", padding, ");\n"); } return; }
        if separator { cc_text(out, "g_print_text(out,\", \");\n"); }
        out.format("g_nested_", n.type_id, "(out,g_physical_load_", n.type_id, "(g_cursor,v.end));g_cursor=g_relative_cell_skip(g_cursor,v.end,", cc_physical_cell_width(p, n.type_id), ");\n"); return;
    }
    if cc_image_type(p, type_id) {
        if (n.flags & F_PAD) != 0 { out.format("g_cursor+=", node_layout_aux(p, field, n.aux), ";\n"); return; }
        if separator { cc_text(out, "g_print_text(out,\", \");\n"); }
        let load_name = cc_physical_load_name(p, n.type_id);
        out.format("g_nested_", n.type_id, "(out,", load_name, n.type_id, "(g_ref(g_cursor)));g_cursor=g_physical_skip_", n.type_id, "(g_cursor);\n"); return;
    }
    if (n.flags & (F_PAD | F_HIDDEN)) != 0 { return; }
    if separator { cc_text(out, "g_print_text(out,\", \");\n"); }
    if cc_relative_tail_struct(p, type_id) && field != p.types[type_id].tail {
        cc_id(out, "g_nested_", n.type_id); cc_text(out, "(out,"); cc_id(out, "g_native_load_", n.type_id); cc_text(out, "(g_moving(g_ref(&v),"); cc_number(out, n.integer); cc_text(out, ")));\n");
        return;
    }
    cc_id(out, "g_nested_", n.type_id); cc_text(out, "(out,"); cc_id(out, "g_native_load_", n.type_id);
    if root_struct_type(p, type_id) { cc_text(out, "(g_component(g_ref(&v),"); } else { cc_text(out, "(g_offset(g_ref(&v),"); } cc_number(out, cc_field_offset(p, type_id, field)); cc_text(out, ")));\n");
}
fn cc_emit_print(p: Program&, out: u8[>..]&, id: i64) {
    let t: const Type& = p.types[id]; if !cc_concrete(p, id) || t.kind == TY_VOID { return; }
    cc_text(out, "static void "); cc_helper_name(p, out, "g_print_", id); cc_text(out, "(GArray *out,"); cc_helper_value(p, out, id, "v"); cc_text(out, ") {\n"); cc_helper_alias(p, out, id, "v"); cc_text(out, "g_stack_check();\n");
    if t.kind == TY_INT || t.kind == TY_FLOAT || t.kind == TY_BOOL {
        cc_text(out, "unsigned char b[128]; int64_t n=");
        if t.kind == TY_BOOL { cc_text(out, "gs_fmt_bool(b,v)"); }
        else if t.kind == TY_FLOAT && t.count == 32 { cc_text(out, "gs_fmt_f32(b,v)"); }
        else if t.kind == TY_FLOAT { cc_text(out, "gs_fmt_f64(b,v)"); }
        else if (t.flags & TF_UNSIGNED) != 0 { cc_text(out, "gs_fmt_u64(b,v)"); }
        else { cc_text(out, "gs_fmt_i64(b,v)"); }
        cc_text(out, ";g_print_bytes(out,b,n);\n");
    } else if t.kind == TY_REF && cc_kind(p, t.element) == TY_VOID {
        cc_text(out, "g_print_text(out,\"null\");\n");
    } else if t.kind == TY_REF {
        cc_text(out, "if(!v) g_print_text(out,\"null\"); else "); cc_id(out, "g_print_", t.element); cc_text(out, "(out,"); cc_id(out, "g_load_", t.element); cc_text(out, "(v));\n");
    } else if t.kind == TY_FN { cc_text(out, "g_print_text(out,\"fn\");\n"); }
    else if t.kind == TY_ARRAY || t.kind == TY_SLICE {
        cc_text(out, "GRef r=g_ref("); if cc_image_type(p, id) { cc_text(out, "v.base"); } else { cc_text(out, "&v"); } cc_text(out, "); int64_t n=g_len(r,"); cc_array_args(p, out, id, false); cc_text(out, ");\n");
        if cc_size_class(p, t.element) == 1 {
            cc_text(out, "const uint8_t *cursor=g_address(g_element(r,"); cc_array_args(p, out, id); cc_text(out, ",0,1));g_print_text(out,\"[\");\n");
            out.format("for(int64_t i=0;i<n;i++){if(i)g_print_text(out,\", \");g_nested_", t.element, "(out,", cc_physical_load_name(p, t.element), t.element, "(g_ref(cursor)));cursor=g_physical_skip_", t.element, "(cursor);}g_print_text(out,\"]\");}\n");
            cc_helper_alias(p, out, id, "v", true); return;
        }
        let bytes = cc_kind(p, t.element) == TY_INT && p.types[t.element].count == 8 && (p.types[t.element].flags & TF_UNSIGNED) != 0;
        if bytes {
            cc_text(out, "if(n)g_print_bytes(out,g_address(g_element(r,"); cc_array_args(p, out, id); cc_text(out, ",0,1)),n);\n");
        } else {
            cc_text(out, "g_print_text(out,\"[\");\n");
            cc_text(out, "for(int64_t i=0;i<n;i++) {\n");
            cc_text(out, "if(i)g_print_text(out,\", \");\n");
            cc_id(out, "g_nested_", t.element); cc_text(out, "(out,"); cc_id(out, "g_load_nn_", t.element); cc_text(out, "(g_element_unchecked(r,"); cc_array_args(p, out, id); cc_text(out, ",i)));\n");
            cc_text(out, "}\ng_print_text(out,\"]\");\n");
        }
    } else if t.kind == TY_STRUCT && t.declaration >= 0 && p.nodes[t.declaration].kind == N_VARIANT && p.nodes[t.declaration].first < 0 && t.pool >= 0 {
        cc_text(out, "g_print_text(out,"); cc_bytes(out, token_text(p, p.nodes[p.types[t.pool].declaration].token)); cc_text(out, ");g_print_text(out,\".\");g_print_text(out,");
        cc_bytes(out, token_text(p, p.nodes[t.declaration].token)); cc_text(out, ");\n");
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        var name: u8[>..] = [];
        if p.nodes[t.declaration].kind == N_VARIANT { name.append(token_text(p, p.nodes[t.declaration].token)); }
        else { render_type_name(p, id, name, 0, false); }
        cc_text(out, "g_print_text(out,"); cc_bytes(out, name); cc_text(out, ");g_print_text(out,\" { \");\n");
        if cc_image_type(p, id) { cc_text(out, "const uint8_t *g_cursor=v.base;\n"); }
        var field = p.nodes[t.declaration].first; var separator = false;
        while field >= 0 { cc_print_field(p, out, id, field, separator); if (p.nodes[field].flags & (F_PAD | F_HIDDEN)) == 0 { separator = true; } field = p.nodes[field].next; }
        cc_text(out, "g_print_text(out,\" }\");\n");
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        cc_text(out, "switch(g_read_length("); if cc_image_type(p, id) { cc_text(out, "v.base,"); } else { cc_text(out, "&v,"); } cc_number(out, t.length_storage); cc_text(out, ")) {\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            cc_text(out, "case "); cc_number(out, p.nodes[variant].integer); cc_text(out, ":\n");
            var field = p.nodes[variant].first;
            if field < 0 {
                cc_text(out, "g_print_text(out,"); cc_bytes(out, token_text(p, p.nodes[t.declaration].token)); cc_text(out, ");g_print_text(out,\".\");g_print_text(out,");
                cc_bytes(out, token_text(p, p.nodes[variant].token)); cc_text(out, ");\n");
            }
            if field >= 0 {
                let payload = p.nodes[variant].type_id; cc_id(out, "g_print_", payload); cc_text(out, "(out,"); if cc_image_type(p, id) { cc_id(out, "g_load_", payload); } else { cc_id(out, "g_native_load_", payload); }
                cc_text(out, "(g_offset("); if cc_image_type(p, id) { cc_text(out, "g_ref(v.base),"); } else { cc_text(out, "g_ref(&v),"); } cc_number(out, t.length_storage); cc_text(out, ")));\n");
            }
            cc_text(out, "break;\n"); variant = p.nodes[variant].next;
        }
        cc_text(out, "default:g_panic(\"corrupt ADT tag\");}\n");
    } else if t.kind == TY_TUPLE {
        var part = t.first; var index = 0;
        while part >= 0 {
            if index > 0 { cc_text(out, "g_print_text(out,\", \");\n"); }
            cc_id(out, "g_print_", p.nodes[part].type_id); cc_text(out, "(out,"); cc_id(out, "v.f", index); cc_text(out, ");\n");
            index++; part = p.nodes[part].next;
        }
    }
    cc_text(out, "}\n"); cc_helper_alias(p, out, id, "v", true);
}

fn cc_emit_local_field_store(f: CcBody&, prefix: const u8[:], obj_id: i64, packed: bool, fidx: i64, offset: i64, value: i64) {
    if packed {
        cc_id(f.out, prefix, obj_id); cc_id(f.out, ".f", fidx); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n");
    } else {
        cc_text(f.out, "memcpy((unsigned char*)&"); cc_id(f.out, prefix, obj_id);
        if offset > 0 { cc_text(f.out, "+"); cc_number(f.out, offset); }
        cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",sizeof "); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
    }
}
recursive fn cc_default(p: Program&, f: CcBody&, type_id: i64) -> i64 {
    if cc_image_type(p, type_id) {
        if cc_kind(p, type_id) == TY_ARRAY { return cc_image_array(p, f, -1, type_id); } return cc_image_record(p, f, -1, type_id);
    }
    let result = cc_temp(p, f, type_id); if result < 0 { return -1; }
    let t: const Type& = p.types[type_id];
    if t.is_coro_state { return result; }
    if t.kind == TY_SLICE { cc_set(f, result); cc_text(f.out, "(GSlice){&g_empty_byte,0};\n"); return result; }
    if t.kind == TY_ARRAY && t.array_kind == A_FIXED {
        let counter = f.serial; f.serial++;
        cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_number(f.out, t.count); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++) {\n");
        let element = cc_default(p, f, t.element); cc_id(f.out, "g_store_", t.element); cc_text(f.out, "(g_element(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),"); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, ",0),"); cc_id(f.out, "g_v", element); cc_text(f.out, ");}\n");
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        let local = !cc_indirect(p, type_id) && !cc_result_location(p, type_id) && cc_region_width(p, type_id) == 0;
        let packed = local && cc_is_packed(f, type_id);
        let size = cc_frame_size(p, type_id);
        var field = p.nodes[t.declaration].first; var fidx = 0;
        while field >= 0 {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) == 0 {
                let value = if n.right >= 0 { cc_to(p, f, n.right, n.type_id, true) } else { cc_default(p, f, n.type_id) };
                let offset = cc_field_offset(p, type_id, field); let width = cc_frame_size(p, n.type_id);
                let direct_local = local && width > 0 && offset >= 0 && offset <= size - width;
                if (packed || direct_local) && cc_simple_store(p, n.type_id) && cc_kind(p, n.type_id) != TY_TUPLE {
                    if value >= 0 { cc_emit_local_field_store(f, "g_v", result, packed, fidx, offset, value); }
                } else {
                    let ref = cc_ref_start(f);
                    if direct_local {
                        cc_text(f.out, "g_ref((unsigned char*)&"); cc_id(f.out, "g_v", result); cc_text(f.out, "+"); cc_number(f.out, offset); cc_text(f.out, ");\n");
                    } else if root_struct_type(p, type_id) {
                        f.out.format("g_component(g_ref(&g_v", result, "),", offset, ");\n");
                    } else if cc_relative_tail_struct(p, type_id) && field != t.tail {
                        cc_text(f.out, "g_moving(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),"); cc_number(f.out, n.integer); cc_text(f.out, ");\n");
                    } else {
                        cc_text(f.out, "g_offset(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),"); cc_number(f.out, offset); cc_text(f.out, ");\n");
                    }
                    cc_store(p, f, ref, value, n.type_id, -1, true);
                }
                fidx++;
            }
            field = n.next;
        }
    }
    return result;
}
fn cc_binary_operator(out: u8[>..]&, op: i64) -> bool {
    if op == T_PLUS { cc_text(out, "+"); } else if op == T_MINUS { cc_text(out, "-"); }
    else if op == T_MUL { cc_text(out, "*"); } else if op == T_DIV { cc_text(out, "/"); }
    else if op == T_MOD { cc_text(out, "%"); } else if op == T_BITAND { cc_text(out, "&"); }
    else if op == T_BITOR { cc_text(out, "|"); } else if op == T_XOR { cc_text(out, "^"); }
    else if op == T_SHL { cc_text(out, "<<"); } else if op == T_SHR { cc_text(out, ">>"); }
    else if op == T_EQ || op == T_DOTEQ { cc_text(out, "=="); } else if op == T_NEQ || op == T_DOTNEQ { cc_text(out, "!="); }
    else if op == T_LT { cc_text(out, "<"); } else if op == T_GT { cc_text(out, ">"); }
    else if op == T_LTEQ { cc_text(out, "<="); } else if op == T_GTEQ { cc_text(out, ">="); }
    else { return false; } return true;
}
fn cc_binary_values(p: Program&, f: CcBody&, op: i64, left: i64, right: i64, operand: i64, result_type: i64, node: i64) -> i64 {
    if cc_self_run(p, operand) { cc_fail(p, node, "c: whole run comparison requires bounded adaptation"); return -1; }
    let result = cc_val_start(p, f, result_type); if result < 0 { return -1; }
    let t: const Type& = p.types[operand];
    if op == T_DOTEQ || op == T_DOTNEQ {
        cc_text(f.out, "(g_nullable_address("); cc_id(f.out, "g_v", left); cc_text(f.out, ")"); cc_binary_operator(f.out, op); cc_text(f.out, "g_nullable_address("); cc_id(f.out, "g_v", right); cc_text(f.out, "))");
    } else if cc_aggregate(p, operand) || t.kind == TY_SLICE {
        if op != T_EQ && op != T_NEQ { cc_text(f.out, "0"); cc_fail(p, node, "c: aggregate operator needs a resolved overload"); }
        else {
            if op == T_NEQ { cc_text(f.out, "!"); }
            cc_id(f.out, "g_equal_", operand); cc_text(f.out, "("); cc_id(f.out, "g_v", left); cc_text(f.out, ","); cc_id(f.out, "g_v", right); cc_text(f.out, ")");
        }
    } else if p.debug && t.kind == TY_INT && (t.flags & TF_UNSIGNED) == 0 &&
              (op == T_PLUS || op == T_MINUS || op == T_MUL || op == T_DIV) {
        cc_text(f.out, "g_checked_binary("); cc_id(f.out, "g_v", left); cc_text(f.out, ","); cc_id(f.out, "g_v", right);
        cc_text(f.out, ","); cc_number(f.out, t.count); cc_text(f.out, ","); cc_number(f.out, op); cc_text(f.out, ",");
        cc_location(p, f, node); cc_text(f.out, ")");
    } else if (op == T_DIV || op == T_MOD) && t.kind == TY_INT {
        var fast_done = false;
        if !p.debug && (t.flags & TF_UNSIGNED) == 0 && node >= 0 && p.nodes[node].kind == N_BINARY && operand == p.nodes[node].type_id {
            if (p.nodes[node].flags & F_BOUNDS_PROVEN) != 0 {
                cc_text(f.out, "("); cc_type(f.out, result_type); cc_text(f.out, ")((uint64_t)");
                cc_id(f.out, "g_v", left);
                if op == T_DIV { cc_text(f.out, "/(uint64_t)"); } else { cc_text(f.out, "%(uint64_t)"); }
                cc_id(f.out, "g_v", right); cc_text(f.out, ")");
                fast_done = true;
            } else if op == T_MOD && p.nodes[node].right >= 0 && p.nodes[p.nodes[node].right].kind == N_INTEGER {
                let c = p.nodes[p.nodes[node].right].integer;
                if c > 0 && (c & (c - 1)) == 0 && (t.count == 64 || c <= (1 << (t.count - 1)) - 1) {
                    cc_text(f.out, "("); cc_type(f.out, result_type); cc_text(f.out, ")((uint64_t)");
                    cc_id(f.out, "g_v", left); cc_text(f.out, "&UINT64_C("); cc_u64(f.out, (c - 1) as! u64); cc_text(f.out, "))");
                    fast_done = true;
                }
            }
        }
        if !fast_done {
            if (t.flags & TF_UNSIGNED) != 0 { if op == T_DIV { cc_text(f.out, "g_udiv("); } else { cc_text(f.out, "g_umod("); } }
            else { if op == T_DIV { cc_text(f.out, "g_div("); } else { cc_text(f.out, "g_mod("); } }
            cc_id(f.out, "g_v", left); cc_text(f.out, ","); cc_id(f.out, "g_v", right); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ")");
        }
    } else if op == T_MOD && t.kind == TY_FLOAT {
        cc_text(f.out, "fmod("); cc_id(f.out, "g_v", left); cc_text(f.out, ","); cc_id(f.out, "g_v", right); cc_text(f.out, ")");
    } else {
        let wrap = t.kind == TY_INT && (op == T_PLUS || op == T_MINUS || op == T_MUL || op == T_SHL);
        cc_text(f.out, "("); cc_type(f.out, result_type); cc_text(f.out, ")(");
        if wrap { cc_text(f.out, "(uint64_t)"); }
        cc_id(f.out, "g_v", left);
        if !cc_binary_operator(f.out, op) { cc_fail(p, node, "c: unknown binary operator"); }
        if wrap { cc_text(f.out, "(uint64_t)"); }
        if op == T_SHL || op == T_SHR { cc_text(f.out, "("); }
        cc_id(f.out, "g_v", right);
        if op == T_SHL || op == T_SHR { cc_text(f.out, "&"); cc_number(f.out, t.count - 1); cc_text(f.out, ")"); }
        cc_text(f.out, ")");
    }
    cc_text(f.out, ";\n"); return result;
}
recursive fn cc_binary(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if (n.integer == T_EQ || n.integer == T_NEQ) &&
       (p.nodes[n.left].kind == N_NULL || p.nodes[n.right].kind == N_NULL) {
        let left = cc_expr(p, f, n.left); let right = cc_expr(p, f, n.right);
        var op = T_DOTEQ; if n.integer == T_NEQ { op = T_DOTNEQ; }
        return cc_binary_values(p, f, op, left, right, p.nodes[n.left].type_id, TYPE_BOOL, node);
    }
    if n.integer == T_ANDAND || n.integer == T_OROR {
        let result = cc_to(p, f, n.left, TYPE_BOOL); cc_text(f.out, "if(");
        if n.integer == T_OROR { cc_text(f.out, "!"); } cc_id(f.out, "g_v", result); cc_text(f.out, ") {\n");
        let right = cc_to(p, f, n.right, TYPE_BOOL); cc_set(f, result); cc_id(f.out, "g_v", right); cc_text(f.out, ";}\n"); return result;
    }
    var operand: i64 = p.nodes[n.left].type_id;
    if cc_kind(p, operand) == TY_REF && n.integer != T_DOTEQ && n.integer != T_DOTNEQ { operand = p.types[operand].element; }
    if cc_kind(p, n.aux) == TY_INT || cc_kind(p, n.aux) == TY_FLOAT || cc_kind(p, n.aux) == TY_BOOL { operand = n.aux; }
    let left = cc_to(p, f, n.left, operand); let right = cc_to(p, f, n.right, operand);
    return cc_binary_values(p, f, n.integer, left, right, operand, n.type_id, node);
}
fn cc_inline_argument(p: Program&, node: i64) -> bool {
    let n: const Node& = p.nodes[node]; if n.kind != N_VARIABLE { return false; }
    var binding = n.first;
    if binding < 0 {
        if (n.flags & F_INLINED_PARAM) != 0 { return true; }
        let origin = node_origin(p, node); return origin >= 0 && p.nodes[origin].kind == N_PARAM;
    }
    while binding >= 0 {
        if (p.nodes[binding].flags & F_INLINED_PARAM) == 0 {
            let origin = node_origin(p, binding);
            if origin < 0 || p.nodes[origin].kind != N_PARAM { return false; }
        }
        binding = p.nodes[binding].next;
    }
    return true;
}
// A resume label inside the expression bypasses initializers above it.
// Bind the reference value first, then assign to the result in this scope.
recursive fn cc_branch_result(p: Program&, f: CcBody&, child: i64, type_id: i64, result: i64, need_value: bool) -> i64 {
    if f.coro_inst >= 0 && cc_kind(p, type_id) == TY_REF && cc_has_yield(p, child) {
        let value = cc_to(p, f, child, type_id);
        if value >= 0 { f.out.format("g_v", result, "=g_v", value, ";\n"); }
        return value;
    }
    let destination = cc_temporary_ref(f, result);
    return cc_construct_into(p, f, child, type_id, destination, cc_value_form(p, type_id), need_value, true);
}

recursive fn cc_block(p: Program&, f: CcBody&, node: i64, destination: i64 = -1) -> i64 {
    let n: const Node& = p.nodes[node]; var result = destination;
    if result < 0 && n.type_id >= 0 && cc_kind(p, n.type_id) != TY_VOID { result = cc_result_temp(p, f, node, n.type_id); }
    var child = n.first;
    while child >= 0 && cc_inline_argument(p, child) { cc_expr(p, f, child); child = p.nodes[child].next; }
    let region_mark = f.region_live; let receiving_mark = f.receiving.len;
    let publications = f.pub_stack.len;
    if result >= 0 && node_named_results(p, node) >= 0 {
        let target = cc_temporary_ref(f, result); cc_bind_named_results(p, f, node, n.type_id, target);
    }
    var early = false; var label = -1;
    if (n.flags & F_EARLY) != 0 {
        early = true; label = f.serial; f.serial++;
        f.exits.push(CcExit { node: node, done: label, result: result, type_id: n.type_id, regions: region_mark, publications: publications, self_build_depth: f.self_build_depth, defers: f.defers.len, abandons: f.abandons.len });
    }
    cc_text(f.out, "{\n");
    let defer_mark = f.defers.len; var falls = true;
    while child >= 0 {
        let kind = p.nodes[child].kind; let statement_mark = f.region_live;
        let terminates = cc_diverges(p, child); falls = !terminates;
        if kind == N_DEFER { f.defers.push(CcScratchWord { value: child }); child = p.nodes[child].next; continue; }
        if !terminates && p.nodes[child].next < 0 && (p.nodes[child].flags & F_TAIL) != 0 && result >= 0 {
            let value = cc_branch_result(p, f, child, n.type_id, result, true);
            if value < 0 { cc_fail(p, child, "c: block result has no value"); }
        } else {
            cc_expr(p, f, child);
            if kind != N_VARIABLE { cc_restore(f, statement_mark); f.region_live = statement_mark; }
        }
        child = p.nodes[child].next;
    }
    // The end of the block's text is an exit, after its value is built.
    if f.defers.len > defer_mark { if falls { cc_run_defers(p, f, defer_mark); } f.defers.resize(defer_mark); }
    cc_restore(f, region_mark); f.region_live = region_mark; cc_text(f.out, "}\n");
    f.receiving.resize(receiving_mark);
    if early { f.exits.pop(); cc_id(f.out, "g_label", label); cc_text(f.out, ":;\n"); }
    return result;
}
recursive fn cc_values(p: Program&, f: CcBody&, first: i64, type_id: i64, target: i64 = -1) -> i64 {
    if target >= 0 && (cc_kind(p, type_id) == TY_TUPLE || cc_region_width(p, type_id) > 0 || cc_result_location(p, type_id)) {
        if cc_kind(p, type_id) != TY_TUPLE || first >= 0 && p.nodes[first].next < 0 && cc_kind(p, p.nodes[first].type_id) == TY_TUPLE {
            return cc_construct_into(p, f, first, type_id, target, 0, true);
        }
        var part = p.types[type_id].first; var value = first; var ordinal = 0;
        while part >= 0 && value >= 0 {
            let header = cc_channel_target(p, f, target, type_id, ordinal);
            cc_construct_into(p, f, value, p.nodes[part].type_id, header, cc_value_form(p, p.nodes[part].type_id));
            // The checker leaves the values after a diverging one unchecked.
            if cc_diverges(p, value) && p.nodes[value].next >= 0 { return -1; }
            ordinal++; part = p.nodes[part].next; value = p.nodes[value].next;
        }
        if part >= 0 || value >= 0 { cc_fail(p, first, "c: return value arity mismatch"); }
        let result = cc_temp(p, f, type_id, true, false); f.channels.push(CcChannels { value: result, address: target }); return result;
    }
    if cc_kind(p, type_id) == TY_VOID {
        var effect = first;
        while effect >= 0 { cc_expr(p, f, effect); effect = p.nodes[effect].next; }
        return -1;
    }
    if p.nodes[first].next < 0 && cc_kind(p, p.nodes[first].type_id) == TY_TUPLE { return cc_to(p, f, first, type_id, true); }
    if cc_kind(p, type_id) != TY_TUPLE { return cc_to(p, f, first, type_id, true); }
    let result = cc_temp(p, f, type_id); var part = p.types[type_id].first; var value = first; var index = 0;
    while part >= 0 && value >= 0 {
        let v = cc_to(p, f, value, p.nodes[part].type_id, true);
        if v < 0 || cc_diverges(p, value) && p.nodes[value].next >= 0 { return -1; }
        if cc_relative_cell(p, p.nodes[part].type_id) { cc_id(f.out, "g_v", result); cc_id(f.out, ".f", index); cc_text(f.out, "="); cc_id(f.out, "g_v", v); cc_text(f.out, ";\n"); }
        else { cc_id(f.out, "g_store_nn_", p.nodes[part].type_id); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", result); cc_id(f.out, ".f", index); cc_text(f.out, "),"); cc_id(f.out, "g_v", v); cc_text(f.out, ");\n"); }
        index++; part = p.nodes[part].next; value = p.nodes[value].next;
    }
    if part >= 0 || value >= 0 { cc_fail(p, first, "c: return value arity mismatch"); } return result;
}
recursive fn cc_has_yield(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_YIELD { return true; }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_IMPORT { return false; }
    var ch = n.first;
    while ch >= 0 { if cc_has_yield(p, ch) { return true; } ch = p.nodes[ch].next; }
    if cc_has_yield(p, n.left) { return true; }
    if cc_has_yield(p, n.right) { return true; }
    if n.kind != N_CALL && cc_has_yield(p, n.third) { return true; }
    return false;
}
recursive fn cc_count_yields(p: Program&, node: i64) -> i64 {
    if node < 0 { return 0; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_YIELD { return 1; }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_IMPORT { return 0; }
    var total: i64 = 0;
    var ch = n.first;
    while ch >= 0 { total += cc_count_yields(p, ch); ch = p.nodes[ch].next; }
    total += cc_count_yields(p, n.left);
    total += cc_count_yields(p, n.right);
    if n.kind != N_CALL { total += cc_count_yields(p, n.third); }
    return total;
}
fn cc_coro_tag_info(p: Program&, inst_id: i64) -> i64, i64 {
    let frame_ty = p.coro.insts[inst_id].frame_type as i64;
    var off: i64 = 0;
    var fld = p.types[frame_ty].first;
    while fld >= 0 {
        if (p.nodes[fld].flags & F_HIDDEN) != 0 {
            off = cc_field_offset(p, frame_ty, fld);
            break;
        }
        fld = p.nodes[fld].next;
    }
    let state_ty = p.coro.insts[inst_id].state_type as i64;
    let tag_fld = p.types[state_ty].first;
    var tag_bytes: i64 = 1;
    if tag_fld >= 0 && p.nodes[tag_fld].type_id == TYPE_U16 { tag_bytes = 2; }
    return off, tag_bytes;
}
fn cc_emit_coro_tag_write(p: Program&, f: CcBody&, frame_sym: i64, inst_id: i64, val: i64) {
    let off, tag_bytes = cc_coro_tag_info(p, inst_id);
    if tag_bytes == 1 {
        cc_text(f.out, "((uint8_t*)g_address("); cc_id(f.out, "g_s", frame_sym);
        cc_text(f.out, "))["); cc_number(f.out, off); cc_text(f.out, "]="); cc_number(f.out, val); cc_text(f.out, ";\n");
    } else {
        let tid = f.serial; f.serial++;
        cc_text(f.out, "{uint16_t g_ct"); cc_number(f.out, tid); cc_text(f.out, "="); cc_number(f.out, val);
        cc_text(f.out, ";g_copy_bytes((unsigned char*)g_address("); cc_id(f.out, "g_s", frame_sym);
        cc_text(f.out, ")+"); cc_number(f.out, off); cc_text(f.out, ",&g_ct"); cc_number(f.out, tid); cc_text(f.out, ",2);}\n");
    }
}
recursive fn cc_coro_yield(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    let inst_id = f.coro_inst;
    if inst_id < 0 || n.aux < 0 || n.aux >= p.coro.yields.len {
        cc_fail(p, node, "c: yield outside coroutine resume function"); return -1;
    }
    let cy = p.coro.yields[n.aux];
    let frame_sym = p.nodes[p.nodes[f.function].first].symbol as i64;
    let yield_ty = p.coro.insts[inst_id].yield_type as i64;
    let res_ty = cc_function_result(p, f.function);
    // 1. Evaluate yielded value and store into result slot 0.
    let use_channels = cc_tuple_channels(p, res_ty);
    if n.left >= 0 && yield_ty >= 0 {
        let yv = cc_to(p, f, n.left, yield_ty, true);
        if yv >= 0 {
            if use_channels {
                let dst0 = cc_ref_temp(f);
                cc_set(f, dst0); cc_text(f.out, "g_into[0];\n");
                cc_store(p, f, dst0, yv, yield_ty, node, true);
            } else {
                cc_text(f.out, "g_result.f0="); cc_id(f.out, "g_v", yv); cc_text(f.out, ";\n");
            }
        }
    }
    // 2. Store kept locals & var parameters into the frame.
    for ki in (cy.kept_start as i64)..(cy.kept_start as i64) + (cy.kept_len) {
        let kp = p.coro.kept[ki];
        if kp.store_node >= 0 { cc_expr(p, f, kp.store_node); }
    }
    // 3. Write suspension tag and return (yield_val, true) / true.
    let ord = f.coro_yields;
    f.coro_yields += 1;
    cc_emit_coro_tag_write(p, f, frame_sym, inst_id, CORO_TAG_YIELD + ord);
    if use_channels {
        cc_text(f.out, "*(uint8_t*)g_address(g_into[1])=1;\n");
    } else if yield_ty >= 0 && cc_kind(p, res_ty) == TY_TUPLE {
        cc_text(f.out, "g_result.f1=1;\n");
    } else {
        cc_text(f.out, "g_result=1;\n");
    }
    cc_text(f.out, "goto g_return;\n");
    // 4. Resume landing label + reload kept locals from frame.
    cc_id(f.out, "g_coro_", ord); cc_text(f.out, ":;\n");
    for ki in (cy.kept_start as i64)..(cy.kept_start as i64) + (cy.kept_len) {
        let kp = p.coro.kept[ki];
        if kp.load_node < 0 { continue; }
        let sym = kp.sym as i64;
        let sty = p.symbols[sym].type_id;
        let lv = cc_to(p, f, kp.load_node, sty, true);
        if lv >= 0 {
            if cc_indirect(p, sty) {
                let dst = cc_symbol_ref(p, f, sym, node);
                cc_store(p, f, dst, lv, sty, node, true);
            } else {
                cc_id(f.out, "g_s", sym); cc_text(f.out, "="); cc_id(f.out, "g_v", lv); cc_text(f.out, ";\n");
            }
        }
    }
    // 5. Return resumed value (checking `as V / (V1, V2)` when present).
    let rt = p.coro.insts[inst_id].resume_type as i64;
    if rt < 0 || cy.resumed_sym < 0 { return -1; }
    let rsym = p.nodes[p.nodes[p.nodes[f.function].first].next].symbol as i64;
    if cy.accepts_len > 0 {
        let tbytes = p.types[rt].length_storage;
        let tag_v = f.serial; f.serial++;
        cc_text(f.out, "int64_t g_ctag"); cc_number(f.out, tag_v);
        cc_text(f.out, "=g_read_length(&"); cc_id(f.out, "g_s", rsym); cc_text(f.out, ","); cc_number(f.out, tbytes); cc_text(f.out, ");\n");
        cc_text(f.out, "if(");
        for ai in 0..(cy.accepts_len as i64) {
            if ai > 0 { cc_text(f.out, "&&"); }
            cc_id(f.out, "g_ctag", tag_v); cc_text(f.out, "!=");
            cc_number(f.out, p.coro.accepts[(cy.accepts_start) + ai]);
        }
        cc_text(f.out, ")gs_abort(GS_E_COROANSWER,"); cc_location(p, f, node); cc_text(f.out, ");\n");
        if cy.accepts_len == 1 {
            let out = cc_temp(p, f, n.type_id);
            if n.type_id >= 0 && p.types[n.type_id].declaration >= 0 && p.nodes[p.types[n.type_id].declaration].first >= 0 {
                cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", out);
                cc_text(f.out, ",((unsigned char*)&"); cc_id(f.out, "g_s", rsym);
                cc_text(f.out, ")+"); cc_number(f.out, tbytes);
                cc_text(f.out, ",sizeof("); cc_type(f.out, n.type_id); cc_text(f.out, "));\n");
            }
            return out;
        }
    }
    let out = cc_val_start(p, f, n.type_id);
    if out >= 0 { cc_id(f.out, "g_s", rsym); cc_text(f.out, ";\n"); }
    return out;
}
recursive fn cc_coro_for(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    let fi = coro_for_find(p, node);
    if fi < 0 { cc_fail(p, node, "c: coroutine for loop lacks counter symbols"); return -1; }
    let info = p.coro.for_loops[fi];
    let ctr_sym = info.ctr_sym as i64;
    let end_sym = info.end_sym as i64;
    let binding = n.first; let index_binding = p.nodes[binding].next;
    let iterable: const Node& = p.nodes[n.left];
    var count_type: i64 = iterable.type_id;
    while cc_kind(p, count_type) == TY_REF { count_type = p.types[count_type].element; }
    let done = f.serial; f.serial++;
    let again = f.serial; f.serial++;
    let region_mark = f.region_live; let publications = f.pub_stack.len;
    f.exits.push(CcExit { node: node, done: done, again: again, result: -1, type_id: TYPE_VOID, regions: region_mark, again_regions: region_mark, publications: publications, self_build_depth: f.self_build_depth, defers: f.defers.len, abandons: f.abandons.len });
    cc_text(f.out, "{\n");
    if iterable.kind == N_RANGE || cc_kind(p, count_type) == TY_INT {
        let loop_ty = p.symbols[ctr_sym].type_id;
        if iterable.kind == N_RANGE {
            let lo = cc_to(p, f, iterable.left, loop_ty);
            let hi = cc_to(p, f, iterable.right, loop_ty);
            cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "="); cc_id(f.out, "g_v", lo); cc_text(f.out, ";\n");
            cc_id(f.out, "g_s", end_sym); cc_text(f.out, "="); cc_id(f.out, "g_v", hi); cc_text(f.out, ";\n");
        } else {
            cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "=0;\n");
            var end_v: i64 = -1;
            if cc_kind(p, iterable.type_id) == TY_REF {
                var place = cc_base_place(p, f, n.left);
                while cc_kind(p, place.type_id) == TY_REF {
                    let address = cc_read(p, f, place, place.type_id, n.left);
                    place = CcPlace { type_id: p.types[place.type_id].element, address: address };
                }
                let value = cc_read(p, f, place, count_type, n.left);
                end_v = cc_convert(p, f, value, count_type, loop_ty, n.left);
            } else { end_v = cc_to(p, f, n.left, loop_ty); }
            cc_id(f.out, "g_s", end_sym); cc_text(f.out, "="); cc_id(f.out, "g_v", end_v); cc_text(f.out, ";\n");
        }
        if index_binding >= 0 {
            cc_id(f.out, "g_s", p.nodes[index_binding].symbol); cc_text(f.out, "=0;\n");
        }
        cc_text(f.out, "for(; "); cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "<"); cc_id(f.out, "g_s", end_sym); cc_text(f.out, ";) {\n");
        cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "=("); cc_type(f.out, p.nodes[binding].type_id); cc_text(f.out, ")"); cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, ";\n");
        cc_expr(p, f, n.right);
        cc_id(f.out, "g_label", again); cc_text(f.out, ":;\n");
        cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "++;\n");
        if index_binding >= 0 { cc_id(f.out, "g_s", p.nodes[index_binding].symbol); cc_text(f.out, "++;\n"); }
        cc_text(f.out, "}\n");
    } else {
        var array: i64 = iterable.type_id;
        if cc_kind(p, array) == TY_REF { array = p.types[array].element; }
        cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "=0;\n");
        cc_text(f.out, "for(;;) {\n");
        let base = cc_base(p, f, n.left);
        let end_v = cc_temp(p, f, TYPE_I64);
        cc_set(f, end_v); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
        cc_text(f.out, "if("); cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, ">="); cc_id(f.out, "g_v", end_v); cc_text(f.out, ")break;\n");
        let ref = cc_ref_start(f);
        cc_text(f.out, "g_element_unchecked("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ","); cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, ");\n");
        let element = p.types[array].element;
        var value = ref;
        if (p.nodes[binding].flags & F_REFERENCE) == 0 || cc_kind(p, element) == TY_REF {
            value = cc_load(p, f, ref, element, true, false);
        }
        cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n");
        if index_binding >= 0 {
            cc_id(f.out, "g_s", p.nodes[index_binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, ";\n");
        }
        cc_expr(p, f, n.right);
        cc_id(f.out, "g_label", again); cc_text(f.out, ":;\n");
        cc_id(f.out, "g_s", ctr_sym); cc_text(f.out, "++;\n");
        cc_text(f.out, "}\n");
    }
    cc_id(f.out, "g_label", done); cc_text(f.out, ":;\n"); cc_restore(f, region_mark); f.region_live = region_mark; cc_text(f.out, "}\n"); f.exits.pop();
    return -1;
}
fn cc_coro_body(p: Program&, f: CcBody&, body_node: i64, inst_id: i64) {
    let n: const Node& = p.nodes[body_node];
    let prologue_n = p.coro.insts[inst_id].prologue_stmts as i64;
    let frame_sym = p.nodes[p.nodes[f.function].first].symbol as i64;
    var child = n.first;
    var emitted: i64 = 0;
    cc_text(f.out, "{\n");
    while child >= 0 && emitted < prologue_n {
        cc_expr(p, f, child);
        child = p.nodes[child].next;
        emitted += 1;
    }
    // Count exact yields remaining in body and emit entry jump table.
    var total_yields: i64 = 0;
    var scan = child;
    while scan >= 0 { total_yields += cc_count_yields(p, scan); scan = p.nodes[scan].next; }
    let off, tag_bytes = cc_coro_tag_info(p, inst_id);
    if tag_bytes == 1 {
        cc_text(f.out, "uint32_t g_coro_tag=((uint8_t*)g_address("); cc_id(f.out, "g_s", frame_sym);
        cc_text(f.out, "))["); cc_number(f.out, off); cc_text(f.out, "];\n");
    } else {
        cc_text(f.out, "uint16_t g_coro_tag16=0;memcpy(&g_coro_tag16,(unsigned char*)g_address(");
        cc_id(f.out, "g_s", frame_sym); cc_text(f.out, ")+"); cc_number(f.out, off);
        cc_text(f.out, ",2);uint32_t g_coro_tag=g_coro_tag16;\n");
    }
    cc_text(f.out, "if(g_coro_tag==1u)gs_abort(GS_E_CORODONE,"); cc_location(p, f, f.function); cc_text(f.out, ");\n");
    cc_text(f.out, "if(g_coro_tag==2u||g_coro_tag>="); cc_number(f.out, CORO_TAG_YIELD + total_yields);
    cc_text(f.out, "u)gs_abort(GS_E_COROSTATE,"); cc_location(p, f, f.function); cc_text(f.out, ");\n");
    if p.debug { cc_emit_coro_tag_write(p, f, frame_sym, inst_id, CORO_TAG_RUNNING); }
    cc_text(f.out, "switch(g_coro_tag){\n");
    cc_text(f.out, "case 0u:break;\n");
    for yi in 0..total_yields {
        cc_text(f.out, "case "); cc_number(f.out, CORO_TAG_YIELD + yi); cc_text(f.out, "u:goto "); cc_id(f.out, "g_coro_", yi); cc_text(f.out, ";\n");
    }
    cc_text(f.out, "default:gs_abort(GS_E_COROSTATE,"); cc_location(p, f, f.function); cc_text(f.out, ");\n}\n");
    while child >= 0 {
        let statement_mark = f.region_live;
        cc_expr(p, f, child);
        if p.nodes[child].kind != N_VARIABLE { cc_restore(f, statement_mark); f.region_live = statement_mark; }
        child = p.nodes[child].next;
    }
    cc_text(f.out, "}\n");
}
recursive fn cc_return(p: Program&, f: CcBody&, node: i64) {
    let n: const Node& = p.nodes[node];
    if (n.flags & F_CORO) != 0 && f.coro_inst >= 0 {
        var st = n.first;
        while st >= 0 {
            cc_expr(p, f, st);
            st = p.nodes[st].next;
        }
        let frame_sym = p.nodes[p.nodes[f.function].first].symbol as i64;
        cc_emit_coro_tag_write(p, f, frame_sym, f.coro_inst, CORO_TAG_DONE);
        let res_ty = cc_function_result(p, f.function);
        if cc_tuple_channels(p, res_ty) {
            let yty = p.coro.insts[f.coro_inst].yield_type as i64;
            if yty >= 0 {
                cc_text(f.out, "memset(g_address(g_into[0]),0,sizeof("); cc_type(f.out, yty); cc_text(f.out, "));\n");
            }
            cc_text(f.out, "*(uint8_t*)g_address(g_into[1])=0;\n");
        } else if cc_kind(p, res_ty) == TY_TUPLE {
            cc_text(f.out, "memset(&g_result,0,sizeof g_result);\n");
        } else {
            cc_text(f.out, "g_result=0;\n");
        }
        cc_text(f.out, "goto g_return;\n");
        return;
    }
    if f.self_build_depth > 0 { cc_fail(p, node, "c: return during self-image construction requires partial-destination handling"); return; }
    var target = f.function;
    if n.symbol >= 0 && n.symbol < p.symbols.len { target = p.symbols[n.symbol].node; }
    let type_id = cc_function_result(p, target); var receiver = -1;
    if cc_self_run(p, type_id) && target != f.function { cc_fail(p, node, "c: escaping run results require root capability recovery"); return; }

    if (cc_tuple_channels(p, type_id) || cc_self_run(p, type_id)) && target == f.function { receiver = f.result_ref; }
    else if cc_tuple_channels(p, type_id) || cc_region_width(p, type_id) > 0 || cc_result_location(p, type_id) {
        receiver = cc_ref_temp(f); cc_set(f, receiver);
        if target == f.function { cc_text(f.out, "g_ref((void*)&g_result);\n"); }
        else { cc_text(f.out, "g_ref(g_return_destination("); cc_number(f.out, target); cc_text(f.out, "));\n"); }
        if cc_tuple_channels(p, type_id) { f.channels.push(CcChannels { value: -1, address: receiver }); }
    }
    // An exit to another function, or a return that can be left while its
    // value is built, builds it behind what the destination holds, which may
    // be a named result or a value the exit interrupts (§7.3 Exits).
    let staged = receiver >= 0 && cc_exit_staged(p, type_id, n.first) && (target != f.function || cc_values_leave(p, n.first));
    var result = -1;
    if staged { result = cc_staged_values(p, f, n.first, type_id, receiver); }
    else { result = cc_values(p, f, n.first, type_id, receiver); }
    if target == f.function {
        if result >= 0 && (!staged || cc_kind(p, type_id) == TY_TUPLE) { cc_return_store(p, f, result, type_id); }
        // Abandoned whole assignments are emptied before defers run (§§4.4, 6.6);
        // the return value's own destination regions are kept intact.
        cc_emit_exit_cleanup(p, f, 0, 0, receiver, type_id, false);
        cc_text(f.out, "goto g_return;\n");
    } else {
        cc_emit_exit_cleanup(p, f, 0, 0, receiver, type_id, true);
        cc_text(f.out, "g_throw(");
        cc_number(f.out, target); cc_text(f.out, ",");
        if result >= 0 && cc_tuple_channels(p, type_id) {
            cc_text(f.out, "g_address("); cc_id(f.out, "g_v", receiver); cc_text(f.out, "),"); cc_number(f.out, p.types[type_id].count * 8);
        } else if result >= 0 && staged {
            // The value is already in its destination, the target's result.
            cc_text(f.out, "g_address("); cc_id(f.out, "g_v", receiver); cc_text(f.out, "),sizeof("); cc_type(f.out, type_id); cc_text(f.out, ")");
        } else if result >= 0 { cc_text(f.out, "&"); cc_id(f.out, "g_v", result); cc_text(f.out, ",sizeof("); cc_type(f.out, type_id); cc_text(f.out, ")"); }
        else { cc_text(f.out, "NULL,0"); } cc_text(f.out, ");goto g_return;\n");
    }
}
recursive fn cc_emit_exit_cleanup(p: Program&, f: CcBody&, abandon_to: i64, defer_to: i64, receiver: i64, type_id: i64, unwind_keep: bool) {
    let has_keep = receiver >= 0 && cc_region_width(p, type_id) > 0;
    if unwind_keep {
        let protect = p.unwinding && has_keep;
        if protect {
            cc_text(f.out, "g_keep_gen=++g_keep_seq;\n");
            cc_emit_region_action(p, f, receiver, type_id, true);
        } else if p.unwinding { cc_text(f.out, "g_keep_gen=0;\n"); }
        cc_run_abandons(p, f, abandon_to);
        if f.defers.len > defer_to {
            if protect {
                let kid = f.serial; f.serial++;
                f.out.format("uint64_t g_saved_keep", kid, "=g_keep_gen;g_keep_gen=0;\n");
                cc_run_defers(p, f, defer_to);
                f.out.format("g_keep_gen=g_saved_keep", kid, ";\n");
            } else { cc_run_defers(p, f, defer_to); }
        }
        return;
    }
    if f.abandons.len > abandon_to {
        if has_keep {
            cc_text(f.out, "g_keep_gen=++g_keep_seq;\n");
            cc_emit_region_action(p, f, receiver, type_id, true);
        }
        cc_run_abandons(p, f, abandon_to);
        if has_keep { cc_text(f.out, "g_keep_gen=0;\n"); }
    }
    cc_run_defers(p, f, defer_to);
}
recursive fn cc_loop_path(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_NAME { return true; }
    if n.kind == N_MEMBER || n.kind == N_UNARY && n.integer == T_MUL { return cc_loop_path(p, n.left); }
    return false;
}
recursive fn cc_loop_cursors(p: Program&, f: CcBody&, body: i64, index: i64) {
    let mark = f.work.len; f.work.push(CcScratchWord { value: body });
    while f.work.len > mark {
        let node = f.work.pop().value; if node < 0 { continue; } let n: const Node& = p.nodes[node];
        if n.next >= 0 { f.work.push(CcScratchWord { value: n.next }); }
        if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE { continue; }
        if n.kind == N_INDEX && cc_cursor_symbol(p, n.left) >= 0 && p.nodes[n.right].kind == N_NAME && p.nodes[n.right].symbol == index {
            var type_id: i64 = p.nodes[n.left].type_id; while cc_kind(p, type_id) == TY_REF { type_id = p.types[type_id].element; }
            if (cc_kind(p, type_id) == TY_ARRAY || cc_kind(p, type_id) == TY_SLICE) && cc_size_class(p, p.types[type_id].element) == 1 && !cc_self_run(p, type_id) {
                var exists = false;
                for cursor in f.cursors { if cursor.symbol == cc_cursor_symbol(p, n.left) && cursor.index == index { exists = true; } }
                if !exists {
                    let base = cc_base(p, f, n.left); let address = cc_ref_temp(f); cc_set(f, address); cc_text(f.out, "g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1);\n");
                    f.cursors.push(CcCursor { symbol: cc_cursor_symbol(p, n.left), index: index, address: address, type_id: p.types[type_id].element });
                }
            }
        }
        if n.first >= 0 { f.work.push(CcScratchWord { value: n.first }); } if n.left >= 0 { f.work.push(CcScratchWord { value: n.left }); } if n.right >= 0 { f.work.push(CcScratchWord { value: n.right }); } if n.third >= 0 { f.work.push(CcScratchWord { value: n.third }); }
    }
}
recursive fn cc_committed_run_loop(p: Program&, f: CcBody&, node: i64, array: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if n.type_id != TYPE_VOID { cc_fail(p, node, "c: run iteration result requires bounded result adaptation"); return -1; }
    let base = cc_base(p, f, n.left); let capability = cc_run_require(p, f, base, node); if capability < 0 { return -1; }
    let binding = n.first; let index_binding = p.nodes[binding].next; let element = p.types[array].element;
    let counter = cc_temp(p, f, TYPE_I64); let done = f.serial; f.serial++; let again = f.serial; f.serial++;
    let regions = f.region_live; let cursors = f.cursors.len; let publications = f.pub_stack.len;
    f.exits.push(CcExit { node: node, done: done, again: again, result: -1, type_id: TYPE_VOID, regions: regions, again_regions: regions, publications: publications, self_build_depth: f.self_build_depth, defers: f.defers.len, abandons: f.abandons.len });
    let stable = cg_stable_scan_body(p, f.function, n.right, true);
    if !stable { cc_text(f.out, "for(;;){"); }
    cc_text(f.out, "g_run_check("); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, ","); cc_run_skip(p, f, array); cc_text(f.out, ");\n");
    if stable { f.out.format("uint8_t *g_row", counter, "=g_run_cap", capability, "->header.data;\nfor(;;){"); }
    f.out.format("if(g_v", counter, ">=g_run_cap", capability, "->header.len)break;\n");
    let view = cc_temp(p, f, element, true, false); cc_set(f, view);
    if stable {
        f.out.format("(GImage){g_row", counter, ",(uint8_t*)g_self_skip_", element, "(g_row", counter, ",g_run_cap", capability, "->end),NULL};\ng_row", counter, "=g_v", view, ".end;\n");
    } else {
        f.out.format("g_run_view(g_run_cap", capability, ",g_v", counter, ",g_self_skip_", element, ");\n");
    }
    if (p.nodes[binding].flags & F_REFERENCE) != 0 {
        let header = cc_temporary_ref(f, view);
        cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "=g_ref("); cc_id(f.out, "g_v", view); cc_text(f.out, ".base);\n");
        f.cursors.push(CcCursor { symbol: p.nodes[binding].symbol, index: -1, address: -1, type_id: element, owner_header: header });
    } else {
        let copied = cc_temp(p, f, element); let target = cc_temporary_ref(f, copied); cc_store(p, f, target, view, element, node, true);
        cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", copied); cc_text(f.out, ";\n");
    }
    if index_binding >= 0 { cc_id(f.out, "g_s", p.nodes[index_binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", counter); cc_text(f.out, ";\n"); }
    f.exits[f.exits.len - 1].again_regions = f.region_live;
    cc_expr(p, f, n.right); cc_id(f.out, "g_label", again); cc_text(f.out, ":;\n");
    cc_restore(f, regions); f.region_live = regions; cc_id(f.out, "g_v", counter); cc_text(f.out, "++;}\n");
    cc_id(f.out, "g_label", done); cc_text(f.out, ":;\n");
    f.cursors.resize(cursors); f.exits.pop(); return -1;
}
fn cc_simple_while_leaf(p: Program&, f: CcBody&, node: i64, expected: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.type_id != expected { return false; }
    if n.kind == N_INTEGER || n.kind == N_BOOL { return true; }
    if n.kind == N_NAME && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_FUNCTION) == 0 &&
       cc_direct_symbol(p, f, n.symbol) && p.symbols[n.symbol].type_id == n.type_id {
        return true;
    }
    return false;
}
fn cc_simple_while_cond(p: Program&, f: CcBody&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.type_id != TYPE_BOOL { return false; }
    if cc_simple_while_leaf(p, f, node, TYPE_BOOL) { return true; }
    if n.kind == N_UNARY && n.integer == T_NOT { return cc_simple_while_leaf(p, f, n.left, TYPE_BOOL); }
    if n.kind == N_BINARY {
        let op = n.integer;
        if op == T_EQ || op == T_NEQ || op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ {
            var operand: i64 = p.nodes[n.left].type_id;
            if cc_kind(p, n.aux) == TY_INT || cc_kind(p, n.aux) == TY_BOOL { operand = n.aux; }
            if operand >= 0 && (p.types[operand].kind == TY_INT && p.types[operand].storage == 0 || p.types[operand].kind == TY_BOOL) {
                return cc_simple_while_leaf(p, f, n.left, operand) && cc_simple_while_leaf(p, f, n.right, operand);
            }
        }
    }
    return false;
}
fn cc_emit_simple_while_leaf(p: Program&, f: CcBody&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.kind == N_NAME { cc_id(f.out, "g_s", n.symbol); return; }
    cc_text(f.out, "("); cc_type(f.out, n.type_id); cc_text(f.out, ")UINT64_C("); cc_u64(f.out, n.integer as! u64); cc_text(f.out, ")");
}
fn cc_emit_simple_while_cond(p: Program&, f: CcBody&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.kind == N_UNARY && n.integer == T_NOT { cc_text(f.out, "!"); cc_emit_simple_while_leaf(p, f, n.left); return; }
    if n.kind == N_BINARY {
        cc_emit_simple_while_leaf(p, f, n.left);
        cc_binary_operator(f.out, n.integer);
        cc_emit_simple_while_leaf(p, f, n.right);
        return;
    }
    cc_emit_simple_while_leaf(p, f, node);
}
recursive fn cc_loop(p: Program&, f: CcBody&, node: i64) -> i64 {
    let current: const Node& = p.nodes[node];
    if current.kind == N_FOR && (current.flags & F_CORO) != 0 { return cc_coro_for(p, f, node); }
    if current.kind == N_FOR {
        var array: i64 = p.nodes[current.left].type_id; while cc_kind(p, array) == TY_REF { array = p.types[array].element; }
        if cc_self_run(p, array) { return cc_committed_run_loop(p, f, node, array); }
    }
    let n: const Node& = p.nodes[node]; var result = -1; let cursor_mark = f.cursors.len; let slice_cursor_mark = f.slice_cursors.len;
    if n.type_id >= 0 { result = cc_result_temp(p, f, node, n.type_id); }
    let done = f.serial; f.serial++;
    let again = f.serial; f.serial++;
    let region_mark = f.region_live; let publications = f.pub_stack.len;
    f.exits.push(CcExit { node: node, done: done, again: again, result: result, type_id: n.type_id, regions: region_mark, again_regions: region_mark, publications: publications, self_build_depth: f.self_build_depth, defers: f.defers.len, abandons: f.abandons.len });
    cc_text(f.out, "{\n");
    if n.kind == N_FOR {
        let binding = n.first; let index_binding = p.nodes[binding].next;
        let iterable: const Node& = p.nodes[n.left]; var counter = -1; var end = -1; var base = -1; var array: i64 = iterable.type_id; var cursor = -1; var origin = -1;
        var count_type: i64 = iterable.type_id; var start = -1;
        while cc_kind(p, count_type) == TY_REF { count_type = p.types[count_type].element; }
        if iterable.kind == N_RANGE {
            var loop_ty: i64 = TYPE_I64;
            if p.nodes[iterable.left].type_id == TYPE_U64 || p.nodes[iterable.right].type_id == TYPE_U64 { loop_ty = TYPE_U64; }
            counter = cc_to(p, f, iterable.left, loop_ty); end = cc_to(p, f, iterable.right, loop_ty);
            // A range's index counts iterations from 0 (upstream §6.5), not the value.
            if index_binding >= 0 { start = cc_temp(p, f, loop_ty); cc_set(f, start); cc_id(f.out, "g_v", counter); cc_text(f.out, ";\n"); }
        } else if cc_kind(p, count_type) == TY_INT {
            var loop_ty: i64 = TYPE_I64; if count_type == TYPE_U64 { loop_ty = TYPE_U64; }
            if cc_kind(p, iterable.type_id) == TY_REF {
                var place = cc_base_place(p, f, n.left);
                while cc_kind(p, place.type_id) == TY_REF {
                    let address = cc_read(p, f, place, place.type_id, n.left);
                    place = CcPlace { type_id: p.types[place.type_id].element, address: address };
                }
                let value = cc_read(p, f, place, count_type, n.left);
                end = cc_convert(p, f, value, count_type, loop_ty, n.left);
            } else { end = cc_to(p, f, n.left, loop_ty); }
            counter = cc_temp(p, f, loop_ty);
        } else {
            if cc_kind(p, array) == TY_REF { array = p.types[array].element; }
            let base_p = cc_base_place(p, f, n.left); base = base_p.address; let base_nn = base_p.nonnull;
            counter = cc_temp(p, f, TYPE_I64); end = cc_temp(p, f, TYPE_I64);
            cc_set(f, end); if base_nn { cc_text(f.out, "g_len_nn("); } else { cc_text(f.out, "g_len("); } cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
            if base_nn { base = -base - 2; }
        }
        let base_nn = base <= -2;
        if base_nn { base = -base - 2; }
        if base < 0 && (iterable.kind == N_RANGE && p.nodes[iterable.left].kind == N_INTEGER && p.nodes[iterable.left].integer == 0 || cc_kind(p, count_type) == TY_INT) {
            cc_loop_cursors(p, f, n.right, p.nodes[binding].symbol);
        }
        let cursor_end = f.cursors.len;
        var loop_nn = base_nn;
        var fast_base = -1;
        var fast_ew: i64 = 0;
        if base >= 0 {
            if cc_size_class(p, p.types[array].element) == 1 {
                cursor = cc_ref_temp(f); cc_set(f, cursor); if loop_nn { cc_text(f.out, "g_element_nn("); } else { cc_text(f.out, "g_element("); } cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ",0,1);\n");
                origin = cc_ref_temp(f); cc_set(f, origin); cc_id(f.out, "g_v", cursor); cc_text(f.out, ";\n");
            }
            let akind = cc_array_kind(p, array);
            let ew = cc_frame_size(p, p.types[array].element);
            let imm_slice = akind == 5 && (iterable.kind == N_SLICE || iterable.kind == N_STRING ||
                (iterable.kind == N_NAME && iterable.symbol >= 0 && cc_kind(p, p.symbols[iterable.symbol].type_id) == TY_SLICE && (p.symbols[iterable.symbol].flags & S_MUTABLE) == 0));
            let imm_fixed = akind == 0 && (iterable.kind == N_ARRAY || iterable.kind == N_FILL ||
                (iterable.kind == N_NAME && iterable.symbol >= 0 && cc_kind(p, p.symbols[iterable.symbol].type_id) == TY_ARRAY));
            if cursor < 0 && ew > 0 && (imm_fixed || imm_slice) {
                fast_base = cc_ref_temp(f); fast_ew = ew;
                cc_set(f, fast_base); cc_text(f.out, "("); cc_id(f.out, "g_v", end); cc_text(f.out, ">0)?");
                if loop_nn { cc_text(f.out, "g_element_unchecked_nn("); } else { cc_text(f.out, "g_element_unchecked("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ",0):NULL;\n");
                cc_text(f.out, "for(; "); cc_id(f.out, "g_v", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", end); cc_text(f.out, ";) {\n");
            } else {
                cc_text(f.out, "for(;;) {\n");
                if cc_loop_path(p, n.left) { let lp = cc_base_place(p, f, n.left); base = lp.address; loop_nn = lp.nonnull; }
                cc_set(f, end); if loop_nn { cc_text(f.out, "g_len_nn("); } else { cc_text(f.out, "g_len("); } cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
                cc_text(f.out, "if("); cc_id(f.out, "g_v", counter); cc_text(f.out, ">="); cc_id(f.out, "g_v", end); cc_text(f.out, ")break;\n");
                if cursor >= 0 && cc_loop_path(p, n.left) {
                    let current = cc_ref_temp(f); cc_set(f, current); if loop_nn { cc_text(f.out, "g_element_nn("); } else { cc_text(f.out, "g_element("); } cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ",0,1);\n");
                    f.out.format("if(g_v", current, "!=g_v", origin, "){g_v", origin, "=g_v", current, ";g_v", cursor, "=g_v", current, ";\n",
                        "for(int64_t g_repoint", current, "=0;g_repoint", current, "<g_v", counter, ";g_repoint", current, "++)g_v", cursor, "=g_ref(g_physical_skip_", p.types[array].element, "(g_address(g_v", cursor, ")));}\n");
                }
            }
        } else {
            cc_text(f.out, "for(; "); cc_id(f.out, "g_v", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", end); cc_text(f.out, ";"); cc_id(f.out, "g_v", counter); cc_text(f.out, "++) {\n");
        }
        f.exits[f.exits.len - 1].again_regions = f.region_live;
        if base >= 0 {
            let ref = cc_ref_start(f);
            if cursor >= 0 { cc_id(f.out, "g_v", cursor); cc_text(f.out, ";\n"); }
            else if fast_base >= 0 { cc_id(f.out, "g_v", fast_base); cc_text(f.out, "+(uint64_t)"); cc_id(f.out, "g_v", counter); cc_text(f.out, "*"); cc_number(f.out, fast_ew); cc_text(f.out, ";\n"); }
            else { if loop_nn { cc_text(f.out, "g_element_unchecked_nn("); } else { cc_text(f.out, "g_element_unchecked("); } cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ","); cc_id(f.out, "g_v", counter); cc_text(f.out, ");\n"); }
            let element = p.types[array].element;
            var value = ref;
            if (p.nodes[binding].flags & F_REFERENCE) == 0 || cc_kind(p, element) == TY_REF {
                value = cc_load(p, f, ref, element, cursor < 0, cursor >= 0);
            }
            cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n");
        } else {
            cc_id(f.out, "g_s", p.nodes[binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", counter); cc_text(f.out, ";\n");
        }
        if index_binding >= 0 && start >= 0 {
            f.out.format("g_s", p.nodes[index_binding].symbol, "=(int64_t)((uint64_t)g_v", counter, "-(uint64_t)g_v", start, ");\n");
        } else if index_binding >= 0 {
            cc_id(f.out, "g_s", p.nodes[index_binding].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", counter); cc_text(f.out, ";\n");
            if cursor >= 0 { f.slice_cursors.push(CcSliceCursor { symbol: p.nodes[index_binding].symbol, address: cursor }); }
        }
        cc_expr(p, f, n.right); cc_id(f.out, "g_label", again); cc_text(f.out, ":;\n");
        var cursor_index = cursor_mark;
        while cursor_index < cursor_end {
            let indexed = f.cursors[cursor_index]; cc_set(f, indexed.address); cc_text(f.out, "g_ref(g_physical_skip_"); cc_number(f.out, indexed.type_id); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", indexed.address); cc_text(f.out, ")));\n"); cursor_index++;
        }
        if cursor >= 0 {
            cc_set(f, cursor); cc_text(f.out, "g_ref(g_physical_skip_"); cc_number(f.out, p.types[array].element); cc_text(f.out, "(g_address("); cc_id(f.out, "g_v", cursor); cc_text(f.out, ")));\n");
        }
        if base >= 0 { cc_id(f.out, "g_v", counter); cc_text(f.out, "++;\n"); }
        cc_text(f.out, "}\n");
    } else {
        if n.kind == N_WHILE && !(f.coro_inst >= 0 && cc_has_yield(p, n.left)) && cc_simple_while_cond(p, f, n.left) {
            cc_text(f.out, "while("); cc_emit_simple_while_cond(p, f, n.left); cc_text(f.out, ") {\n");
        } else {
            cc_text(f.out, "for(;;) {\n");
            if n.kind == N_WHILE {
                let condition = cc_truth(p, f, n.left); cc_text(f.out, "if(!"); cc_id(f.out, "g_v", condition); cc_text(f.out, ") break;\n");
            }
        }
        cc_expr(p, f, n.right); cc_id(f.out, "g_label", again); cc_text(f.out, ":;\n}\n");
    }
    cc_id(f.out, "g_label", done); cc_text(f.out, ":;\n"); cc_restore(f, region_mark); f.region_live = region_mark; cc_text(f.out, "}\n"); f.cursors.resize(cursor_mark); f.slice_cursors.resize(slice_cursor_mark); f.exits.pop(); return result;
}
recursive fn cc_emit_call_invoke(p: Program&, f: CcBody&, node: i64, function: i64, callable: i64, closure: i64,
                       result: i64, natural_type: i64, args_start: i64, args_count: i64, authority: bool) {
    var result_channels = -1; if cc_tuple_channels(p, natural_type) { result_channels = cc_temporary_ref(f, result); }
    if function >= 0 && (p.nodes[function].flags & F_CORO_RESUME_FN) != 0 {
        cc_text(f.out, "GS_CORO_SCRIBBLE();\n");
    }
    if result >= 0 && !cc_result_indirect(p, natural_type) {
        if cc_multi_fixed(p, natural_type) { cc_id(f.out, "g_v", result); cc_text(f.out, ".f0="); }
        else { cc_set(f, result); }
    }
    if function >= 0 { cc_id(f.out, "g_fn", function); }
    else { cc_text(f.out, "(("); cc_function_type(p, f.out, callable); cc_text(f.out, ")"); cc_id(f.out, "g_v", closure); cc_text(f.out, "->function)"); }
    cc_text(f.out, "(");
    var has_arg = false;
    var param = p.types[callable].first;
    for i in 0..args_count {
        let pty = p.nodes[param].type_id;
        if has_arg { cc_text(f.out, ","); }
        let argument = f.work[args_start + i].value;
        if cc_kind(p, pty) == TY_SLICE { f.out.format("g_v", argument, ".base,g_v", argument, ".len"); }
        else { if cc_indirect(p, pty) { cc_text(f.out, "&"); } cc_id(f.out, "g_v", argument); }
        if authority {
            if cc_flat_image_reference(p, pty) { cc_text(f.out, ","); cc_id(f.out, "g_v", f.work[args_start + args_count + i].value); }
            if cc_run_reference(p, pty) { cc_text(f.out, ","); cc_id(f.out, "g_run_cap", f.work[args_start + args_count + i].value); }
        }
        has_arg = true;
        param = p.nodes[param].next;
    }
    if cc_multi_fixed(p, natural_type) {
        for i in 1..p.types[natural_type].count {
            if has_arg { cc_text(f.out, ","); }
            cc_id(f.out, "&g_v", result); cc_id(f.out, ".f", i); has_arg = true;
        }
    }
    if function < 0 || f.layout.needs_env[function] {
        if has_arg { cc_text(f.out, ","); }
        if closure >= 0 { cc_id(f.out, "g_v", closure); } else { cc_text(f.out, "NULL"); }
        has_arg = true;
    }
    if cc_receives(p, natural_type) {
        if has_arg { cc_text(f.out, ","); }
        if cc_tuple_channels(p, natural_type) { cc_text(f.out, "(GRef*)g_address("); cc_id(f.out, "g_v", result_channels); cc_text(f.out, ")"); }
        else { cc_text(f.out, "&"); cc_id(f.out, "g_v", result); }
        has_arg = true;
    }
    if function >= 0 && (p.nodes[function].flags & F_LOCATED) != 0 { cc_call_location(p, f, node, has_arg); }
    cc_text(f.out, ");\n"); cc_propagate(p, f, function);
}
recursive fn cc_call(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if (n.flags & F_DISPATCH) != 0 { return cc_dispatch(p, f, node); }
    if n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 { return cc_builtin(p, f, node, p.symbols[n.symbol].index); }
    var function: i64 = -1; var callable: i64 = p.nodes[n.left].type_id; var closure: i64 = -1;
    if n.symbol >= 0 && (p.symbols[n.symbol].flags & S_FUNCTION) != 0 { function = p.symbols[n.symbol].node; callable = p.symbols[n.symbol].type_id; }
    if function >= 0 {
        if node_captures(p, function) >= 0 { closure = cc_closure(p, f, function, callable); }
    } else { f.has_indirect_call = true; closure = cc_expr(p, f, n.left); }
    if cc_kind(p, callable) != TY_FN { cc_fail(p, node, "c: call lacks a checked function signature"); return -1; }
    let tag_bytes = operation_tag_equality(p, function);
    if tag_bytes > 0 && !cc_image_type(p, p.nodes[p.types[callable].first].type_id) {
        var operands: i64[2] = [-1; 2]; var operand = n.first; var formal = p.types[callable].first;
        for i in 0..2 {
            operands[i] = cc_to(p, f, operand, p.nodes[formal].type_id, true); if operands[i] < 0 { return -1; }
            operand = p.nodes[operand].next; formal = p.nodes[formal].next;
        }
        let equal = cc_val_start(p, f, TYPE_BOOL);
        f.out.format("(g_t1)(g_read_length(&g_v", operands[0], ",", tag_bytes, ")==g_read_length(&g_v", operands[1], ",", tag_bytes, "));\n");
        return cc_convert(p, f, equal, TYPE_BOOL, n.type_id, node);
    }
    let args_start = f.work.len; var args_count = 0; var param = p.types[callable].first; var arg = n.first;
    while arg >= 0 { f.work.push(CcScratchWord { value: -1 }); args_count++; arg = p.nodes[arg].next; }
    var authority = false; var scan = param;
    while scan >= 0 { if cc_flat_image_reference(p, p.nodes[scan].type_id) || cc_run_reference(p, p.nodes[scan].type_id) { authority = true; } scan = p.nodes[scan].next; }
    if authority { for i in args_count { f.work.push(CcScratchWord { value: -1 }); } }
    arg = n.first; var ordinal = 0;
    while param >= 0 && arg >= 0 {
        let value = cc_to(p, f, arg, p.nodes[param].type_id, true);
        if value < 0 { return -1; }
        cc_relative_check(p, f, value, p.nodes[param].type_id, arg);
        f.work[args_start + ordinal].value = value;
        if cc_run_reference(p, p.nodes[param].type_id) {
            let owner = cc_run_reference_owner(p, f, arg);
            if owner < 0 { cc_fail(p, arg, "c: run argument has no proved receiving capability"); return -1; }
            f.work[args_start + args_count + ordinal].value = owner;
        }
        if cc_flat_image_reference(p, p.nodes[param].type_id) {
            let element = p.types[p.nodes[param].type_id].element;
            var owner = cc_image_reference_owner(p, f, arg);
            if owner < 0 && cc_flat_relative_image(p, element) {
                let view = cc_load(p, f, value, element);
                owner = cc_temporary_ref(f, view);
            }
            if owner < 0 { cc_fail(p, arg, "c: relative image argument has no proved owner authority"); return -1; }
            f.work[args_start + args_count + ordinal].value = owner;
        }
        ordinal++; param = p.nodes[param].next; arg = p.nodes[arg].next;
    }
    if param >= 0 || arg >= 0 { cc_fail(p, node, "c: checked call argument arity mismatch"); return -1; }
    let natural_type = p.types[callable].element;
    let result = cc_result_temp(p, f, node, natural_type);
    cc_emit_call_invoke(p, f, node, function, callable, closure, result, natural_type, args_start, args_count, authority);
    if function >= 0 { cc_region_call(f, function, node); }
    else {
        for id in f.layout.emittable { if p.nodes[id].type_id == callable { cc_region_call(f, id, node); } }
    }
    return cc_convert(p, f, result, natural_type, n.type_id, node);
}

fn cc_dispatch_parameter(p: Program&, arm: i64, ordinal: i64) -> i64 {
    var parameter = p.types[p.symbols[p.nodes[arm].symbol].type_id].first;
    for i in 0..ordinal { parameter = p.nodes[parameter].next; }
    return parameter;
}
fn cc_dispatch_payload(p: Program&, f: CcBody&, enum_type: i64, source: i64) -> i64 {
    let payload = cc_ref_start(f);
    f.out.format("g_offset(g_v", source, ",", p.types[enum_type].length_storage, ");\n");
    return payload;
}
recursive fn cc_dispatch(p: Program&, f: CcBody&, node: i64) -> i64 {
    f.has_indirect_call = true;
    let n: const Node& = p.nodes[node];
    if n.symbol < 0 || n.third < 0 || n.aux < 0 { cc_fail(p, node, "c: case dispatch lacks checked arms"); return -1; }
    let signature = p.symbols[n.symbol].type_id;
    var checked = p.types[signature].first;
    while checked >= 0 {
        if cc_flat_image_reference(p, p.nodes[checked].type_id) || cc_run_reference(p, p.nodes[checked].type_id) { cc_fail(p, node, "c: image-reference dispatch needs owner authority forwarding"); return -1; }
        checked = p.nodes[checked].next;
    }
    let args_start = f.work.len; var count = 0; var argument = n.first;
    while argument >= 0 { f.work.push(CcScratchWord { value: -1 }); count++; argument = p.nodes[argument].next; }
    var parameter = p.types[signature].first; var ordinal = 0;
    var original = -1; var snapshot = -1; var tag = -1; var enum_type = -1; argument = n.first;
    var snapshots = -1;
    while argument >= 0 && parameter >= 0 {
        if ordinal == n.aux {
            enum_type = p.nodes[argument].type_id;
            while cc_kind(p, enum_type) == TY_REF { enum_type = p.types[enum_type].element; }
            if cc_kind(p, enum_type) != TY_ENUM { cc_fail(p, node, "c: dispatch argument is not an enum"); return -1; }
            original = cc_base(p, f, argument);
            let variable = (p.types[enum_type].flags & F_VARIABLE_MODE) != 0;
            var whole = !variable; var arm = n.third;
            while arm >= 0 {
                let ty = p.nodes[cc_dispatch_parameter(p, arm, n.aux)].type_id;
                if cc_kind(p, ty) != TY_REF && cc_size_class(p, ty) != 0 { whole = true; }
                arm = p.nodes[arm].next;
            }
            var tag_source = original;
            if whole {
                let value = cc_load(p, f, original, enum_type);
                let copied = cc_convert(p, f, value, enum_type, enum_type, argument, true);
                snapshot = cc_array_value_ref(p, f, copied, enum_type);
                tag_source = snapshot;
            }
            tag = cc_val_start(p, f, TYPE_I64);
            f.out.format("g_read_length(g_address(g_v", tag_source, "),", p.types[enum_type].length_storage, ");\n");
            // Snapshot the selected fixed payload before evaluating later arguments.
            // Reference cases keep the original storage.
            if !whole {
                snapshots = f.work.len;
                arm = n.third;
                while arm >= 0 {
                    f.work.push(CcScratchWord { value: -1 }); arm = p.nodes[arm].next;
                }
                var form = CC_NATIVE; if cc_image_type(p, enum_type) { form = CC_IMAGE; }
                arm = n.third; var index = snapshots;
                while arm >= 0 {
                    let ty = p.nodes[cc_dispatch_parameter(p, arm, n.aux)].type_id;
                    var fixed = -1;
                    if cc_kind(p, ty) != TY_REF {
                        fixed = cc_temp(p, f, ty);
                        if p.types[ty].size != 0 {
                            let destination = cc_temporary_ref(f, fixed);
                            f.out.format("if(g_v", tag, "==", p.nodes[arm].integer, "){\n");
                            let address = cc_dispatch_payload(p, f, enum_type, original);
                            let value = cc_read(p, f, CcPlace { type_id: ty, address: address, form: form }, ty, node);
                            cc_store(p, f, destination, value, ty, node);
                            cc_text(f.out, "}\n");
                        }
                    }
                    f.work[index].value = fixed; index++; arm = p.nodes[arm].next;
                }
            }
        } else {
            let value = cc_to(p, f, argument, p.nodes[parameter].type_id, true);
            cc_relative_check(p, f, value, p.nodes[parameter].type_id, argument);
            f.work[args_start + ordinal].value = value;
        }
        ordinal++; argument = p.nodes[argument].next; parameter = p.nodes[parameter].next;
    }
    if argument >= 0 || parameter >= 0 || tag < 0 { cc_fail(p, node, "c: dispatch argument arity mismatch"); return -1; }
    let result = cc_result_temp(p, f, node, n.type_id);
    f.out.format("switch(g_v", tag, "){\n");
    var arm = n.third; var arm_index = 0;
    while arm >= 0 {
        let selected: const Node& = p.nodes[arm]; let function = p.symbols[selected.symbol].node;
        let callable = p.symbols[selected.symbol].type_id;
        var dispatch_parameter = cc_dispatch_parameter(p, arm, n.aux);
        let dispatch_type = p.nodes[dispatch_parameter].type_id;
        cc_text(f.out, "case "); cc_number(f.out, selected.integer); cc_text(f.out, ":{\n");
        var payload = -1;
        if cc_kind(p, dispatch_type) == TY_REF {
            let payload_ref = cc_dispatch_payload(p, f, enum_type, original); payload = payload_ref;
            if !cc_image_type(p, enum_type) && cc_image_type(p, p.types[dispatch_type].element) {
                payload = cc_ref_start(f);
                f.out.format("g_ref(((GImage*)g_address(g_v", payload_ref, "))->base);\n");
            }
        } else if snapshot >= 0 {
            let payload_ref = cc_dispatch_payload(p, f, enum_type, snapshot);
            var form = CC_NATIVE; if cc_image_type(p, enum_type) { form = CC_IMAGE; }
            payload = cc_read(p, f, CcPlace { type_id: dispatch_type, address: payload_ref, form: form }, dispatch_type, node);
        } else { payload = f.work[snapshots + arm_index].value; }
        f.work[args_start + n.aux].value = payload;
        var closure = -1;
        if node_captures(p, function) >= 0 { closure = cc_closure(p, f, function, callable); }
        let arm_args = f.work.len; var source_parameter = p.types[signature].first; dispatch_parameter = p.types[callable].first;
        for i in 0..count {
            var value = f.work[args_start + i].value; let target_type = p.nodes[dispatch_parameter].type_id; let source_type = p.nodes[source_parameter].type_id;
            if i != n.aux && source_type != target_type {
                if cc_queue_same(p, source_type, target_type) && cc_frame_size(p, source_type) == cc_frame_size(p, target_type) {
                    let adapted = cc_temp(p, f, target_type, true, false);
                    cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_v", adapted); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ",sizeof("); cc_type(f.out, target_type); cc_text(f.out, "));\n"); value = adapted;
                } else { value = cc_convert(p, f, value, source_type, target_type, node); }
            }
            f.work.push(CcScratchWord { value: value }); dispatch_parameter = p.nodes[dispatch_parameter].next; source_parameter = p.nodes[source_parameter].next;
        }
        let natural_type = p.types[callable].element;
        // Every arm with a destination-dependent result must receive the
        // same slot. The selected arm alone writes to it.
        let receives = (cc_result_location(p, n.type_id) || cc_tuple_channels(p, n.type_id)) && cc_queue_same(p, natural_type, n.type_id);
        var natural = result;
        if !receives { natural = cc_result_temp(p, f, node, natural_type); }
        else if natural_type != n.type_id && !cc_tuple_channels(p, natural_type) {
            natural = cc_alias_temp(p, f, natural_type, cc_temporary_ref(f, result));
        }
        cc_emit_call_invoke(p, f, node, function, callable, closure, natural, natural_type, arm_args, count, false);
        f.work.resize(arm_args); cc_region_call(f, function, node);
        if !receives {
            let adapted = cc_convert(p, f, natural, natural_type, n.type_id, node);
            if result >= 0 && adapted >= 0 { let destination = cc_temporary_ref(f, result); cc_store(p, f, destination, adapted, n.type_id, -1, true); }
        }
        cc_text(f.out, "break;}\n"); arm = selected.next; arm_index++;
    }
    cc_text(f.out, "default:g_panic(\"corrupt ADT tag\");}\n"); return result;
}

recursive fn cc_freeze_fill(p: Program&, f: CcBody&, node: i64, type_id: i64) {
    if node < 0 || p.nodes[node].kind == N_SELF { return; }
    for entry in f.fills { if entry.node == node { return; } }
    let n: const Node& = p.nodes[node];
    if cc_relative_fields(p, type_id) {
        if n.kind == N_RECORD {
            var binding = n.first;
            while binding >= 0 {
                let b: const Node& = p.nodes[binding]; if b.symbol >= 0 { cc_freeze_fill(p, f, b.right, p.nodes[b.symbol].type_id); } binding = b.next;
            }
            return;
        }
        if (n.kind == N_ARRAY || n.kind == N_FILL) && cc_kind(p, type_id) == TY_ARRAY {
            if n.right >= 0 { cc_freeze_fill(p, f, n.right, TYPE_I64); }
            if n.third >= 0 { cc_freeze_fill(p, f, n.third, TYPE_I64); }
            var element = n.first;
            while element >= 0 { cc_freeze_fill(p, f, element, p.types[type_id].element); element = p.nodes[element].next; }
            return;
        }
    }
    var value = cc_to(p, f, node, type_id, true);
    if cc_result_location(p, type_id) {
        let snapshot = cc_temp(p, f, type_id); let target = cc_temporary_ref(f, snapshot); cc_store(p, f, target, value, type_id, node, true); value = snapshot;
    }
    f.fills.push(CcFill { node: node, type_id: type_id, value: value });
}
fn cc_array_slot(p: Program&, f: CcBody&, base: i64, array: i64, index: i64, literal_index: bool = false) -> i64 {
    let target = cc_ref_temp(f); cc_set(f, target); cc_text(f.out, "g_slot("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, array);
    cc_text(f.out, ","); if literal_index { cc_number(f.out, index); } else { cc_id(f.out, "g_i", index); } cc_text(f.out, ");\n"); return target;
}
// A counted loop whose whole body pushes one literal Row only changes the
// committed prefix by publishing another complete Row. Validate the existing
// prefix on its first iteration, including rows present before the loop.
fn cc_run_append_ordinal(p: Program&, f: CcBody&, call: i64, element: i64, argument: i64) -> i64 {
    if f.exits.len == 0 || p.nodes[argument].kind != N_RECORD { return -1; }
    let loop_node = p.nodes[f.exits[f.exits.len - 1].node];
    if loop_node.kind != N_FOR || cc_kind(p, p.nodes[loop_node.left].type_id) != TY_INT || p.nodes[loop_node.left].kind == N_RANGE { return -1; }
    let body: const Node& = p.nodes[loop_node.right]; var only = body.first;
    if body.kind != N_BLOCK || only < 0 || p.nodes[only].next >= 0 { return -1; }
    if p.nodes[only].kind == N_EXPR_STMT { only = p.nodes[only].left; }
    if only != call { return -1; }
    let receiver = p.nodes[p.nodes[call].first];
    if receiver.kind != N_NAME || !cc_self_run(p, receiver.type_id) { return -1; }
    var binding = p.nodes[argument].first;
    var field = p.nodes[p.types[element].declaration].first;
    while field >= 0 {
        let current = field; let n: const Node& = p.nodes[field]; field = n.next; if (n.flags & F_PAD) != 0 { continue; }
        var init = n.right;
        if binding >= 0 {
            if p.nodes[binding].symbol != current { return -1; }
            init = p.nodes[binding].right; binding = p.nodes[binding].next;
        }
        if init < 0 { return -1; }
        let value: const Node& = p.nodes[init];
        if value.kind != N_SELF && value.kind != N_STRING && value.kind != N_INTEGER && value.kind != N_BOOL &&
           !(value.kind == N_NAME && cg_scalar_slot_type(p, value.type_id)) { return -1; }
    }
    if binding >= 0 { return -1; }
    return p.nodes[loop_node.first].symbol;
}
recursive fn cc_run_construct_element(p: Program&, f: CcBody&, node: i64, array: i64, capability: i64, ordinal: i64 = -1) -> i64 {
    let element = p.types[array].element; let value = cc_temp(p, f, element, true, false);
    if ordinal >= 0 {
        f.out.format("if(!g_s", ordinal, ")g_run_check(g_run_cap", capability, ",g_self_skip_", element, ");\n");
        cc_set(f, value); f.out.format("g_run_writer(g_run_cap", capability, ");\n");
    } else {
        cc_set(f, value); f.out.format("g_run_begin(g_run_cap", capability, ",g_self_skip_", element, ");\n");
    }
    let owner = cc_temporary_ref(f, value);
    f.self_build_depth++; cc_construct_into(p, f, node, element, owner); f.self_build_depth--;
    let result = cc_ref_temp(f); cc_set(f, result);
    if ordinal >= 0 { cc_text(f.out, "g_ref(g_run_commit("); } else { cc_text(f.out, "g_ref(g_run_finish("); }
    f.out.format("g_run_cap", capability, ",g_v", value, ",g_self_skip_", element, "));\n");
    return result;
}
recursive fn cc_committed_run_array(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node]; let element = p.types[n.type_id].element;
    if n.right >= 0 || n.third >= 0 { cc_fail(p, node, "c: run fill/capacity construction requires bounded receiving adaptation"); return -1; }
    let result = cc_result_temp(p, f, node, n.type_id); let address = cc_temporary_ref(f, result); let capability = cc_run_require(p, f, address, node);
    if capability < 0 { return -1; }
    cc_text(f.out, "g_run_reset("); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, ");\n");
    var child = n.first;
    while child >= 0 {
        let mark = f.region_live; cc_run_construct_element(p, f, child, n.type_id, capability);
        cc_restore(f, mark); f.region_live = mark; child = p.nodes[child].next;
    }
    return result;
}
recursive fn cc_image_run_array(p: Program&, f: CcBody&, node: i64) -> i64 {
    if cc_self_run(p, p.nodes[node].type_id) { return cc_committed_run_array(p, f, node); }
    let n: const Node& = p.nodes[node]; let element = p.types[n.type_id].element;
    if !cc_image_constructible(p, element) { cc_fail(p, node, "c: variable element requires a canonical image constructor"); return -1; }
    let result = cc_result_temp(p, f, node, n.type_id); let base = cc_temporary_ref(f, result);
    var length = cc_temp(p, f, TYPE_I64);
    if n.right >= 0 { length = cc_to(p, f, n.right, TYPE_I64); }
    else { var count = 0; var child = n.first; while child >= 0 { count++; child = p.nodes[child].next; } cc_set(f, length); cc_number(f.out, count); cc_text(f.out, ";\n"); }
    if n.third >= 0 { cc_to(p, f, n.third, TYPE_I64); }
    let raw = f.serial; f.serial++;
    cc_id(f.out, "GArray g_run", raw); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_run", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", base); cc_text(f.out, "),sizeof(GArray));g_begin_builder("); cc_id(f.out, "g_v", base); cc_text(f.out, ");\n");
    cc_id(f.out, "GImage g_run_image", raw); cc_text(f.out, "={"); cc_id(f.out, "g_run", raw); cc_text(f.out, ".data,"); cc_id(f.out, "g_run", raw); cc_text(f.out, ".data,"); cc_id(f.out, "g_run", raw); cc_text(f.out, ".region};\n");
    let owner = cc_ref_temp(f); cc_set(f, owner); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_run_image", raw); cc_text(f.out, ");\n");
    cc_text(f.out, "g_image_commit("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_run", raw); cc_text(f.out, ".region->stack.top,"); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
    let mark = f.fills.len;
    if n.right >= 0 {
        if n.first >= 0 && (n.flags & F_DEFAULT) == 0 { cc_freeze_fill(p, f, n.first, element); }
        cc_id(f.out, "for(int64_t g_i", raw); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", raw); cc_text(f.out, "<"); cc_id(f.out, "g_v", length); cc_text(f.out, ";"); cc_id(f.out, "g_i", raw); cc_text(f.out, "++){\n");
        cc_image_field_value(p, f, owner, n.first, element); cc_text(f.out, "}\n");
    } else { var child = n.first; while child >= 0 { cc_image_field_value(p, f, owner, child, element); child = p.nodes[child].next; } }
    f.fills.resize(mark);
    cc_text(f.out, "g_image_commit("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_run", raw); cc_text(f.out, ".region->stack.top,"); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n"); return result;
}
fn cc_const_scalar_elem(p: Program&, node: i64, mode: i64, out_bits: u64&) -> bool {
    var cur = node; var neg = false;
    if p.nodes[cur].kind == N_UNARY && p.nodes[cur].integer == T_MINUS && p.nodes[cur].left >= 0 {
        if mode == 1 && p.debug { return false; }
        neg = true; cur = p.nodes[cur].left;
    }
    let n: const Node& = p.nodes[cur];
    if mode == 1 {
        if (n.kind == N_INTEGER || (!neg && n.kind == N_BOOL)) && n.type_id >= 0 &&
           (cc_kind(p, n.type_id) == TY_INT || (!neg && cc_kind(p, n.type_id) == TY_BOOL)) {
            out_bits = if neg { 0 - (n.integer as! u64) } else { n.integer as! u64 }; return true;
        }
        return false;
    }
    if n.kind == N_FLOAT && n.type_id >= 0 && cc_kind(p, n.type_id) == TY_FLOAT && p.types[n.type_id].count == 64 {
        let bits = n.integer as! u64;
        if (bits & 0x7fffffffffffffff) < 0x7ff0000000000000 {
            out_bits = if neg { bits ^ 0x8000000000000000 } else { bits }; return true;
        }
    }
    return false;
}
fn cc_try_const_scalar_array(p: Program&, f: CcBody&, node: i64, base: i64, elements: i64) -> bool {
    if elements < 4 { return false; }
    let n: const Node& = p.nodes[node]; let t: const Type& = p.types[n.type_id];
    let elem = t.element; if elem < 0 || cc_relative_cell(p, elem) { return false; }
    let et: const Type& = p.types[elem];
    var mode = 0;
    if (et.kind == TY_INT && et.storage != 1 && et.index_type < 0) || et.kind == TY_BOOL { mode = 1; }
    else if et.kind == TY_FLOAT && et.count == 64 { mode = 2; }
    else { return false; }
    var child = n.first; var bits: u64 = 0;
    while child >= 0 {
        if !cc_const_scalar_elem(p, child, mode, bits) { return false; }
        child = p.nodes[child].next;
    }
    let cid = f.serial; f.serial++;
    cc_text(f.out, "{static const ");
    if mode == 1 { cc_type(f.out, elem); } else { cc_text(f.out, "uint64_t"); }
    cc_id(f.out, " g_ca", cid); cc_text(f.out, "["); cc_number(f.out, elements); cc_text(f.out, "]={");
    child = n.first; var idx = 0;
    while child >= 0 {
        if idx > 0 { cc_text(f.out, ","); if (idx & 15) == 0 { cc_text(f.out, "\n"); } }
        cc_const_scalar_elem(p, child, mode, bits);
        if mode == 1 { cc_text(f.out, "("); cc_type(f.out, elem); cc_text(f.out, ")"); }
        cc_text(f.out, "UINT64_C("); cc_u64(f.out, bits); cc_text(f.out, ")");
        idx++; child = p.nodes[child].next;
    }
    cc_text(f.out, "};\ng_copy_bytes(g_address(g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ",");
    cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ",0,1)),"); cc_id(f.out, "g_ca", cid);
    cc_text(f.out, ",sizeof("); cc_id(f.out, "g_ca", cid); cc_text(f.out, "));}\n");
    return true;
}
recursive fn cc_array(p: Program&, f: CcBody&, node: i64) -> i64 {
    if cc_image_type(p, p.nodes[node].type_id) { return cc_image_array(p, f, node, p.nodes[node].type_id); }
    if cc_kind(p, p.nodes[node].type_id) == TY_ARRAY && cc_size_class(p, p.types[p.nodes[node].type_id].element) == 1 { return cc_image_run_array(p, f, node); }
    let n: const Node& = p.nodes[node]; let t: const Type& = p.types[n.type_id]; let result = cc_result_temp(p, f, node, n.type_id);
    if t.kind == TY_SLICE && n.first < 0 && n.right < 0 && n.third < 0 {
        cc_set(f, result); cc_text(f.out, "(GSlice){&g_empty_byte,0};\n"); return result;
    }
    var base: i64 = -1;
    if t.kind == TY_SLICE {
        let raw = f.serial; f.serial++; cc_raw_array(f, "g_array", raw);
        base = cc_ref_temp(f); cc_set(f, base); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_array", raw); cc_text(f.out, ");\n");
    } else { base = cc_temporary_ref(f, result); }
    var length = -1; var elements = 0; var child = n.first;
    while child >= 0 { elements++; child = p.nodes[child].next; }
    if n.right >= 0 { length = cc_to(p, f, n.right, TYPE_I64); }
    else { length = cc_temp(p, f, TYPE_I64); cc_set(f, length); cc_number(f.out, elements); cc_text(f.out, ";\n"); }
    var capacity = length;
    if n.third >= 0 { capacity = cc_to(p, f, n.third, TYPE_I64); }
    if length < 0 || capacity < 0 { return -1; }
    let defer_reserve = n.right >= 0 && n.first >= 0 && (t.kind == TY_SLICE || t.array_kind == A_GROW || t.array_kind == A_GROWSHRINK);
    if (cc_owner(p, n.type_id) || t.kind == TY_SLICE) && !defer_reserve {
        cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ",");
        cc_id(f.out, "g_v", capacity);
        cc_text(f.out, ");\n");
    }
    if cc_relative_fields(p, t.element) || (n.flags & F_DEFAULT) != 0 && type_has_field_defaults(p, t.element) {
        if !defer_reserve && (t.kind == TY_SLICE || t.array_kind != A_FIXED) {
            cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
        }
        let fill_mark = f.fills.len;
        if n.right >= 0 && n.first >= 0 {
            if defer_reserve && t.array_kind != A_FIXED {
                cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
            }
            if (n.flags & F_DEFAULT) == 0 { cc_freeze_fill(p, f, n.first, t.element); }
            if defer_reserve {
                cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", capacity); cc_text(f.out, ");\n");
            }
            let counter = f.serial; f.serial++;
            cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", length); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){\n");
            let target = cc_array_slot(p, f, base, n.type_id, counter); cc_construct_into(p, f, n.first, t.element, target); cc_text(f.out, "}\n");
        } else {
            var child = n.first; var index = 0;
            while child >= 0 {
                let target = cc_array_slot(p, f, base, n.type_id, index, true); cc_construct_into(p, f, child, t.element, target); child = p.nodes[child].next; index++;
            }
        }
        f.fills.resize(fill_mark);
        if t.kind == TY_SLICE || t.array_kind != A_FIXED {
            cc_text(f.out, "g_set_len_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
        }
        if t.kind == TY_SLICE { cc_set(f, result); cc_text(f.out, "g_view_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ");\n"); }
        return result;
    }
    if t.array_kind != A_FIXED {
        cc_text(f.out, "g_set_len_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
    }
    if n.right >= 0 && n.first >= 0 {
        let value = cc_to(p, f, n.first, t.element, true); if value < 0 { return -1; }
        if defer_reserve {
            cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", capacity); cc_text(f.out, ");\n");
        }
        if cc_kind(p, t.element) == TY_INT || cc_kind(p, t.element) == TY_BOOL || cc_kind(p, t.element) == TY_FLOAT {
            let initializer: const Node& = p.nodes[n.first]; let width = cc_frame_size(p, t.element);
            cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, ">0){\n");
            let data = f.serial; f.serial++;
            cc_id(f.out, "unsigned char *g_fill", data); cc_text(f.out, "=g_ptr(g_element_nn("); cc_id(f.out, "g_v", base);
            cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ",0,1));\n");
            if (initializer.kind == N_INTEGER || initializer.kind == N_BOOL) && initializer.integer == 0 {
                cc_text(f.out, "memset("); cc_id(f.out, "g_fill", data); cc_text(f.out, ",0,(size_t)"); cc_id(f.out, "g_v", length); cc_text(f.out, "*"); cc_number(f.out, width); cc_text(f.out, ");\n");
            } else {
                cc_id(f.out, "for(int64_t g_i", data); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", data); cc_text(f.out, "<"); cc_id(f.out, "g_v", length);
                cc_text(f.out, ";"); cc_id(f.out, "g_i", data); cc_text(f.out, "++)g_copy_bytes("); cc_id(f.out, "g_fill", data); cc_text(f.out, "+"); cc_id(f.out, "g_i", data);
                cc_text(f.out, "*"); cc_number(f.out, width); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ");\n");
            }
            cc_text(f.out, "}\n");
            if t.kind == TY_SLICE { cc_set(f, result); cc_text(f.out, "g_view_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ");\n"); }
            return result;
        }
        let counter = f.serial; f.serial++;
        cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", length); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){\n");
        if cc_needs_clone(p, t.element, 0) && cc_helper_indirect(p, t.element) { f.fixed_alloc_used = true; }
        cc_id(f.out, "g_store_nn_", t.element); cc_text(f.out, "(g_element_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, ",0),"); cc_id(f.out, "g_clone_", t.element); cc_text(f.out, "("); cc_id(f.out, "g_v", value); cc_text(f.out, "));}\n");
    } else if !cc_try_const_scalar_array(p, f, node, base, elements) {
        child = n.first; var index = 0;
        while child >= 0 {
            let value = cc_to(p, f, child, t.element, true);
            if value < 0 { return -1; }
            cc_id(f.out, "g_store_nn_", t.element); cc_text(f.out, "(g_element_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_number(f.out, index); cc_text(f.out, ",0),"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
            index++; child = p.nodes[child].next;
        }
    }
    if t.kind == TY_SLICE {
        cc_set(f, result); cc_text(f.out, "g_view_nn("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_literal_array_args(p, f.out, n.type_id); cc_text(f.out, ");\n");
    }
    return result;
}
recursive fn cc_image_field_value(p: Program&, f: CcBody&, owner: i64, node: i64, type_id: i64) {
    let temporary_mark = f.region_live;
    if cc_image_type(p, type_id) {
        let raw = f.serial; f.serial++;
        cc_id(f.out, "GRegion *g_field_region", raw); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_field_region", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_field_region", raw); cc_text(f.out, ");\n");
        cc_id(f.out, "GImage g_field", raw); cc_text(f.out, "={"); cc_id(f.out, "g_field_region", raw); cc_text(f.out, "->stack.top,"); cc_id(f.out, "g_field_region", raw); cc_text(f.out, "->stack.top,"); cc_id(f.out, "g_field_region", raw); cc_text(f.out, "};\n");
        let destination = cc_ref_temp(f); cc_set(f, destination); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_field", raw); cc_text(f.out, ");\n");
        cc_construct_into(p, f, node, type_id, destination);
        if !cc_frame_borrows(p, type_id) { cc_restore(f, temporary_mark); f.region_live = temporary_mark; } return;
    }
    if cc_result_location(p, type_id) && cc_fixed_storage(p, type_id) {
        let raw = f.serial; f.serial++;
        cc_id(f.out, "GRegion *g_fix_region", raw); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_fix_region", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_fix_region", raw); cc_text(f.out, ");\n");
        let target = cc_ref_temp(f); cc_set(f, target); cc_text(f.out, "g_ref(g_image_space("); cc_id(f.out, "g_fix_region", raw); cc_text(f.out, ","); cc_number(f.out, p.types[type_id].size); cc_text(f.out, "));\n");
        if node >= 0 { cc_construct_into(p, f, node, type_id, target); }
        else { let value = cc_default(p, f, type_id); cc_store(p, f, target, value, type_id); }
        cc_text(f.out, "g_image_advance("); cc_id(f.out, "g_fix_region", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", target); cc_text(f.out, ")+"); cc_number(f.out, p.types[type_id].size); cc_text(f.out, ");\n");
        if !cc_frame_borrows(p, type_id) { cc_restore(f, temporary_mark); f.region_live = temporary_mark; } return;
    }
    var value = -1;
    if node >= 0 { value = cc_to(p, f, node, type_id); } else { value = cc_default(p, f, type_id); }
    cc_image_put_value(p, f, owner, value, type_id, node);
    if !cc_frame_borrows(p, type_id) { cc_restore(f, temporary_mark); f.region_live = temporary_mark; }
}
fn cc_image_put_value(p: Program&, f: CcBody&, owner: i64, value: i64, type_id: i64, node: i64) {
    if value < 0 { if node >= 0 && cc_diverges(p, node) { return; } cc_fail(p, node, "c: image field has no value"); return; }
    let cursor = f.serial; f.serial++;
    cc_id(f.out, "GRegion *g_image_reg", cursor); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ");\n");
    if cc_relative_cell(p, type_id) && p.types[type_id].length_storage == 0 {
        // Measure from the physical cell before advancing past its encoding.
        f.out.format("GRegion *g_cell_region", cursor, "=g_image_reg", cursor, ";\n",
            "uint8_t *g_cell", cursor, "=g_image_space(g_cell_region", cursor, ",0);\n",
            "g_image_advance(g_cell_region", cursor, ",g_relative_var_store(g_ref(g_cell", cursor,
            "),g_cell_region", cursor, "->base+g_cell_region", cursor, "->usable,g_v", value, ",");
        if (p.types[type_id].flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1,"); } else { cc_text(f.out, "0,"); }
        cc_body_origin(p, f, type_id); cc_text(f.out, ",");
        var location = node; if location < 0 { location = f.function; } cc_location(p, f, location);
        cc_text(f.out, "));\n"); return;
    }
    cc_id(f.out, "uint8_t *g_image_cursor", cursor); cc_text(f.out, "=g_image_space("); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ",");
    if cc_relative_cell(p, type_id) {
        let width = p.types[type_id].length_storage; cc_number(f.out, width); cc_text(f.out, ");\n");
        cc_text(f.out, "g_relative_store(g_ref("); cc_id(f.out, "g_image_cursor", cursor); cc_text(f.out, "),"); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ",");
        if (p.types[type_id].flags & TF_OPTIONAL) != 0 { cc_text(f.out, "1"); } else { cc_text(f.out, "0"); }
        cc_text(f.out, ","); cc_body_origin(p, f, type_id); cc_text(f.out, ","); var location = node; if location < 0 { location = f.function; } cc_location(p, f, location); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ","); cc_id(f.out, "g_image_cursor", cursor); cc_text(f.out, "+"); cc_number(f.out, width); cc_text(f.out, ");\n"); return;
    }
    let fixed = cc_size_class(p, type_id) == 0 && cc_frame_size(p, type_id) == p.types[type_id].size && cc_region_width(p, type_id) == 0;
    if fixed { cc_number(f.out, p.types[type_id].size); cc_text(f.out, ");\n"); }
    else { cc_id(f.out, "g_image_size_", type_id); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ")));\n"); }
    if fixed {
        cc_text(f.out, "g_copy_bytes("); cc_id(f.out, "g_image_cursor", cursor); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, p.types[type_id].size); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ","); cc_id(f.out, "g_image_cursor", cursor); cc_text(f.out, "+"); cc_number(f.out, p.types[type_id].size); cc_text(f.out, ");\n"); return;
    }
    cc_text(f.out, "g_image_advance("); cc_id(f.out, "g_image_reg", cursor); cc_text(f.out, ","); cc_id(f.out, "g_image_write_", type_id); cc_text(f.out, "("); cc_id(f.out, "g_image_cursor", cursor); cc_text(f.out, ",g_ref(&"); cc_id(f.out, "g_v", value); cc_text(f.out, ")));\n");
}
fn cc_image_padding(f: CcBody&, owner: i64, bytes: i64) {
    if bytes <= 0 { return; } let cursor = f.serial; f.serial++;
    cc_id(f.out, "GRegion *g_pad_region", cursor); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_pad_region", cursor); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ")+offsetof(GImage,region),sizeof "); cc_id(f.out, "g_pad_region", cursor); cc_text(f.out, ");\n");
    cc_id(f.out, "uint8_t *g_pad", cursor); cc_text(f.out, "=g_image_space("); cc_id(f.out, "g_pad_region", cursor); cc_text(f.out, ","); cc_number(f.out, bytes); cc_text(f.out, ");memset("); cc_id(f.out, "g_pad", cursor); cc_text(f.out, ",0,"); cc_number(f.out, bytes); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_pad_region", cursor); cc_text(f.out, ","); cc_id(f.out, "g_pad", cursor); cc_text(f.out, "+"); cc_number(f.out, bytes); cc_text(f.out, ");\n");
}
recursive fn cc_image_array(p: Program&, f: CcBody&, node: i64, type_id: i64) -> i64 {
    if !cc_image_constructible(p, type_id) { cc_fail(p, node, "c: array element requires a canonical image constructor"); return -1; }
    let result = cc_result_temp(p, f, node, type_id); let owner = cc_temporary_ref(f, result); let raw = f.serial; f.serial++;
    var count = cc_temp(p, f, TYPE_I64); var first = -1; var fill = false;
    if node >= 0 {
        let n: const Node& = p.nodes[node]; first = n.first; fill = n.right >= 0;
        if n.kind == N_STRING { cc_set(f, count); cc_number(f.out, p.tokens[n.token].text_len); cc_text(f.out, ";\n"); }
        else if n.right >= 0 { count = cc_to(p, f, n.right, TYPE_I64); }
        else { var length = 0; var child = n.first; while child >= 0 { length++; child = p.nodes[child].next; } cc_set(f, count); cc_number(f.out, length); cc_text(f.out, ";\n"); }
    }
    cc_id(f.out, "GImage *g_array_image", raw); cc_text(f.out, "=(GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ");\n");
    var capacity = count;
    if node >= 0 && p.nodes[node].third >= 0 { capacity = cc_to(p, f, p.nodes[node].third, TYPE_I64); }
    cc_text(f.out, "g_image_array_begin("); cc_id(f.out, "g_v", owner); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, type_id)); cc_text(f.out, ","); cc_number(f.out, cc_prefix(p, type_id)); cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_id(f.out, "g_v", capacity); cc_text(f.out, ","); cc_number(f.out, p.types[p.types[type_id].element].size); cc_text(f.out, ");\n");
    if node >= 0 && p.nodes[node].kind == N_STRING {
        let token = p.tokens[p.nodes[node].token];
        cc_text(f.out, "g_copy_bytes(g_image_space("); cc_id(f.out, "g_array_image", raw); cc_text(f.out, "->region,"); cc_number(f.out, token.text_len); cc_text(f.out, "),"); cc_bytes(f.out, p.text[token.text_start..token.text_start + token.text_len]); cc_text(f.out, ","); cc_number(f.out, token.text_len); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_array_image", raw); cc_text(f.out, "->region,"); cc_id(f.out, "g_array_image", raw); cc_text(f.out, "->region->stack.top+"); cc_number(f.out, token.text_len); cc_text(f.out, ");\n");
    } else if fill {
        let mark = f.fills.len;
        if first >= 0 && (p.nodes[node].flags & F_DEFAULT) == 0 { cc_freeze_fill(p, f, first, p.types[type_id].element); }
        cc_id(f.out, "for(int64_t g_i", raw); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", raw); cc_text(f.out, "<"); cc_id(f.out, "g_v", count); cc_text(f.out, ";"); cc_id(f.out, "g_i", raw); cc_text(f.out, "++){\n");
        cc_image_field_value(p, f, owner, first, p.types[type_id].element); cc_text(f.out, "}\n"); f.fills.resize(mark);
    } else {
        var child = first; while child >= 0 { cc_image_field_value(p, f, owner, child, p.types[type_id].element); child = p.nodes[child].next; }
    }
    cc_text(f.out, "g_image_array_finish("); cc_id(f.out, "g_v", owner); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, type_id)); cc_text(f.out, ","); cc_id(f.out, "g_v", capacity); cc_text(f.out, ","); cc_number(f.out, p.types[p.types[type_id].element].size); cc_text(f.out, ");\n"); return result;
}
recursive fn cc_flat_image_record(p: Program&, f: CcBody&, node: i64, type_id: i64) -> i64 {
    let result = cc_result_temp(p, f, node, type_id); let owner = cc_temporary_ref(f, result);
    let start = f.work.len; let regions = f.region_live; var binding = -1;
    if node >= 0 { binding = p.nodes[node].first; }
    var field = p.nodes[p.types[type_id].declaration].first;
    while field >= 0 { let n: const Node& = p.nodes[field]; if (n.flags & F_PAD) == 0 { f.work.push(CcScratchWord { value: -1 }); } field = n.next; }
    field = p.nodes[p.types[type_id].declaration].first; var staged = start;
    while field >= 0 {
        let current = field; let n: const Node& = p.nodes[field]; field = n.next;
        if (n.flags & F_PAD) != 0 { continue; }
        var initializer = n.right;
        if binding >= 0 {
            if p.nodes[binding].symbol != current { cc_fail(p, node, "c: image initializer is not in declaration order"); return -1; }
            initializer = p.nodes[binding].right; binding = p.nodes[binding].next;
        }
        var value = -1;
        if initializer >= 0 { value = cc_to(p, f, initializer, n.type_id); } else { value = cc_default(p, f, n.type_id); }
        if cc_relative_cell(p, n.type_id) {
            let encoded = f.serial; f.serial++; cc_storage_type(p, f.out, n.type_id); cc_id(f.out, " g_v", encoded); cc_text(f.out, "={0};\n");
            let target = cc_temporary_ref(f, encoded); cc_store(p, f, target, value, n.type_id, initializer); value = encoded;
        }
        f.work[staged].value = value; staged++;
    }
    let raw = f.serial; f.serial++;
    cc_id(f.out, "GImage *g_flat", raw); cc_text(f.out, "=(GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ");\n");
    cc_id(f.out, "g_flat", raw); cc_text(f.out, "->region->stack.top="); cc_id(f.out, "g_flat", raw); cc_text(f.out, "->base;\n");
    field = p.nodes[p.types[type_id].declaration].first; var ordinal = start;
    while field >= 0 {
        let n: const Node& = p.nodes[field]; field = n.next;
        if (n.flags & F_PAD) != 0 { cc_image_padding(f, owner, node_layout_aux(p, field, n.aux)); continue; }
        let value = f.work[ordinal].value; ordinal++;
        if cc_relative_cell(p, n.type_id) {
            let width = p.types[n.type_id].length_storage; let cursor = cc_ref_temp(f);
            cc_set(f, cursor); cc_text(f.out, "g_ref(g_image_space("); cc_id(f.out, "g_flat", raw); cc_text(f.out, "->region,");
            if width == 0 { cc_id(f.out, "g_v", value); cc_text(f.out, ".extent"); } else { cc_number(f.out, width); } cc_text(f.out, "));\n");
            cc_text(f.out, "g_copy_bytes(g_address("); cc_id(f.out, "g_v", cursor); cc_text(f.out, "),");
            if width == 0 { cc_id(f.out, "g_v", value); cc_text(f.out, ".bytes,"); cc_id(f.out, "g_v", value); cc_text(f.out, ".extent"); }
            else { cc_text(f.out, "&"); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, width); }
            cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_flat", raw); cc_text(f.out, "->region,g_address("); cc_id(f.out, "g_v", cursor); cc_text(f.out, ")+");
            if width == 0 { cc_id(f.out, "g_v", value); cc_text(f.out, ".extent"); } else { cc_number(f.out, width); } cc_text(f.out, ");\n");
        } else { cc_image_put_value(p, f, owner, value, n.type_id, node); }
    }
    cc_text(f.out, "g_image_finish("); cc_id(f.out, "g_v", owner); cc_text(f.out, ","); cc_id(f.out, "g_flat", raw); cc_text(f.out, "->region->stack.top);\n");
    cc_restore(f, regions); f.region_live = regions; f.work.resize(start); return result;
}
recursive fn cc_image_record(p: Program&, f: CcBody&, node: i64, type_id: i64) -> i64 {
    let is_self = cc_self_relative_image(p, type_id);
    if !is_self {
        if cc_bounded_relative_image(p, type_id) { return cc_flat_image_record(p, f, node, type_id); }
        if !cc_image_constructible(p, type_id) { cc_fail(p, node, "c: variable image fields require canonical array/reference cursors"); return -1; }
    } else { f.self_images = true; }
    let result = cc_result_temp(p, f, node, type_id); let owner = cc_temporary_ref(f, result);
    let raw = f.serial; f.serial++;
    cc_id(f.out, "GImage *g_image_root", raw); cc_text(f.out, "=(GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, ");\n");
    cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region->stack.top="); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->base;\n");
    if is_self { f.self_build_depth++; }
    var record_type = type_id; var binding = -1;
    if node >= 0 { binding = p.nodes[node].first; }
    if !is_self && cc_kind(p, type_id) == TY_ENUM {
        var variant = p.nodes[p.types[type_id].declaration].first;
        if node >= 0 { variant = p.nodes[node].symbol; }
        record_type = p.nodes[variant].type_id;
        let width = p.types[type_id].length_storage;
        cc_text(f.out, "g_write_length(g_image_space("); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region,"); cc_number(f.out, width); cc_text(f.out, "),"); cc_number(f.out, width); cc_text(f.out, ","); cc_number(f.out, p.nodes[variant].integer); cc_text(f.out, ");g_image_advance("); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region,"); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->base+"); cc_number(f.out, width); cc_text(f.out, ");\n");
    }
    var field = p.nodes[p.types[record_type].declaration].first;
    while field >= 0 {
        let current = field; let n: const Node& = p.nodes[field]; field = n.next;
        if (n.flags & F_PAD) != 0 { cc_image_padding(f, owner, node_layout_aux(p, current, n.aux)); continue; }
        var initializer = n.right;
        if binding >= 0 {
            if p.nodes[binding].symbol != current { cc_fail(p, node, "c: image initializer is not in declaration order"); if is_self { f.self_build_depth--; } return -1; }
            initializer = p.nodes[binding].right; binding = p.nodes[binding].next;
        }
        if is_self && cc_relative_cell(p, n.type_id) {
            if initializer < 0 || p.nodes[initializer].kind != N_SELF { cc_fail(p, node, "c: pure-self image constructor requires literal self"); f.self_build_depth--; return -1; }
            let width = p.types[n.type_id].length_storage;
            cc_text(f.out, "g_relative_store(g_ref(g_image_space("); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region,"); cc_number(f.out, width); cc_text(f.out, ")),g_ref("); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->base),"); cc_number(f.out, width); cc_text(f.out, ",0,0,\"<self image>\",0);g_image_advance("); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region,"); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region->stack.top+"); cc_number(f.out, width); cc_text(f.out, ");\n");
        } else if !is_self && initializer >= 0 && p.nodes[initializer].kind == N_SELF && cc_relative_cell(p, n.type_id) {
            let value = cc_ref_temp(f); cc_set(f, value);
            f.out.format("g_ref(g_image_root", raw, "->base);\n");
            cc_image_put_value(p, f, owner, value, n.type_id, initializer);
        } else { cc_image_field_value(p, f, owner, initializer, n.type_id); }
    }
    if is_self { f.self_build_depth--; }
    cc_text(f.out, "g_image_finish("); cc_id(f.out, "g_v", owner); cc_text(f.out, ","); cc_id(f.out, "g_image_root", raw); cc_text(f.out, "->region->stack.top);\n");
    return result;
}
recursive fn cc_record(p: Program&, f: CcBody&, node: i64) -> i64 {
    if cc_image_type(p, p.nodes[node].type_id) { return cc_image_record(p, f, node, p.nodes[node].type_id); }
    let n: const Node& = p.nodes[node]; let result = cc_result_temp(p, f, node, n.type_id);
    let local = cc_kind(p, n.type_id) == TY_STRUCT && !cc_indirect(p, n.type_id) &&
        !cc_result_location(p, n.type_id) && cc_region_width(p, n.type_id) == 0;
    var base = -1; var literal_start = -1;
    if !local {
        base = cc_temporary_ref(f, result); literal_start = base;
    }
    if cc_kind(p, n.type_id) == TY_ENUM && n.symbol >= 0 && p.nodes[n.symbol].kind == N_VARIANT {
        let tag_bytes = p.types[n.type_id].length_storage;
        cc_text(f.out, "g_write_length(g_address("); cc_id(f.out, "g_v", base); cc_text(f.out, "),");
        cc_number(f.out, tag_bytes); cc_text(f.out, ","); cc_number(f.out, p.nodes[n.symbol].integer); cc_text(f.out, ");\n");
        if cc_region_width(p, n.type_id) > 0 {
            cc_id(f.out, "g_init_", n.type_id); cc_text(f.out, "(g_ref(&"); cc_id(f.out, "g_v", result); cc_text(f.out, "),");
            cc_region_argument(f, f.temp_regions[result]); cc_text(f.out, ");\n");
        }
        let payload = cc_ref_start(f); cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", base);
        cc_text(f.out, ","); cc_number(f.out, tag_bytes); cc_text(f.out, ");\n"); base = payload;
    }
    var record_type = n.type_id;
    if cc_kind(p, record_type) == TY_ENUM && n.symbol >= 0 { record_type = p.nodes[n.symbol].type_id; }
    let rel_tail = cc_relative_tail_struct(p, record_type);
    if rel_tail && p.types[record_type].prefix > 0 {
        cc_text(f.out, "memset(g_address(g_moving("); cc_id(f.out, "g_v", base); cc_text(f.out, ",0)),0,"); cc_number(f.out, p.types[record_type].prefix); cc_text(f.out, ");\n");
    }
    let size = cc_frame_size(p, record_type);
    let packed = local && cc_is_packed(f, record_type);
    var binding = n.first;
    while binding >= 0 {
        let field = p.nodes[binding].symbol;
        if field < 0 { cc_fail(p, binding, "c: record initializer lacks a checked field"); return -1; }
        let type_id = p.nodes[field].type_id; let initializer = p.nodes[binding].right;
        let offset = cc_field_offset(p, record_type, field); let width = cc_frame_size(p, type_id);
        let direct_local = local && width > 0 && offset >= 0 && offset <= size - width;
        let fidx = if packed { cc_field_index(f, field) } else { -1 };
        if (fidx >= 0 || direct_local) && !(initializer >= 0 && p.nodes[initializer].kind == N_SELF) &&
           !(initializer >= 0 && cc_result_location(p, type_id)) &&
           !(initializer >= 0 && root_struct_type(p, record_type) && cc_region_width(p, type_id) > 0) &&
           cc_simple_store(p, type_id) && cc_kind(p, type_id) != TY_TUPLE {
            let value = if initializer >= 0 { cc_to(p, f, initializer, type_id, true) } else { cc_default(p, f, type_id) };
            if value < 0 { return -1; }
            cc_emit_local_field_store(f, "g_v", result, fidx >= 0, fidx, offset, value);
            binding = p.nodes[binding].next; continue;
        }
        if base < 0 { base = cc_temporary_ref(f, result); literal_start = base; }
        let ref = cc_ref_start(f);
        if direct_local {
            cc_text(f.out, "g_ref((unsigned char*)&"); cc_id(f.out, "g_v", result); cc_text(f.out, "+"); cc_number(f.out, offset); cc_text(f.out, ");\n");
        } else if root_struct_type(p, record_type) {
            f.out.format("g_component(g_v", base, ",", offset, ");\n");
        } else if rel_tail && field != p.types[record_type].tail {
            cc_text(f.out, "g_moving("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, p.nodes[field].integer); cc_text(f.out, ");\n");
        } else {
            cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, offset); cc_text(f.out, ");\n");
        }
        if initializer >= 0 && p.nodes[initializer].kind == N_SELF {
            var owner = base;
            if cc_kind(p, n.type_id) == TY_ENUM && p.types[p.nodes[initializer].aux].declaration == p.types[n.type_id].declaration { owner = literal_start; }
            cc_store(p, f, ref, owner, type_id, binding, true);
        } else if initializer >= 0 && cc_result_location(p, type_id) { cc_construct_into(p, f, initializer, type_id, ref); }
        // A root owner's component is built in its own region, where its
        // elements stay (pool-relative `self` names that storage).
        else if initializer >= 0 && (root_struct_type(p, record_type) || rel_tail) && cc_region_width(p, type_id) > 0 { cc_construct_into(p, f, initializer, type_id, ref); }
        else {
            var value = -1; if initializer >= 0 { value = cc_to(p, f, initializer, type_id, true); } else { value = cc_default(p, f, type_id); }
            if value < 0 { return -1; } cc_store(p, f, ref, value, type_id, binding, true);
        }
        binding = p.nodes[binding].next;
    }
    return result;
}
recursive fn cc_variable(p: Program&, f: CcBody&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.first < 0 {
        if n.symbol < 0 {
            if n.right >= 0 { cc_expr(p, f, n.right); }
            return;
        }
        if (p.symbols[n.symbol].flags & S_GLOBAL) == 0 { cc_seed_symbol(p, f, n.symbol); }
        if n.right < 0 { return; }
        let type_id = p.symbols[n.symbol].type_id; let keep = f.region_live;
        if cc_direct_symbol(p, f, n.symbol) && cc_region_width(p, type_id) == 0 && !cc_needs_clone(p, type_id, 0) && cc_kind(p, type_id) != TY_TUPLE {
            let value = cc_to(p, f, n.right, type_id, true);
            if value >= 0 { cc_id(f.out, "g_s", n.symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
            if !cc_frame_borrows(p, type_id) { cc_restore(f, keep); f.region_live = keep; }
            return;
        }
        let destination = cc_symbol_ref(p, f, n.symbol, node);
        if cc_region_width(p, type_id) > 0 || cc_result_location(p, type_id) {
            let empty_fresh = (p.symbols[n.symbol].flags & S_GLOBAL) == 0 && f.receiving.len == 0 &&
                cc_owner(p, type_id) && !cc_self_run(p, type_id) && !cc_image_type(p, type_id) &&
                p.nodes[n.right].kind == N_ARRAY && p.nodes[n.right].first < 0 && p.nodes[n.right].right < 0 && p.nodes[n.right].third < 0;
            if !empty_fresh { cc_construct_into(p, f, n.right, type_id, destination, 0, false, true); }
        }
        else {
            let value = cc_to(p, f, n.right, type_id, true);
            cc_store(p, f, destination, value, type_id, node, true);
        }
        if !cc_frame_borrows(p, type_id) { cc_restore(f, keep); f.region_live = keep; }
        return;
    }
    var seed_binding = n.first;
    while seed_binding >= 0 {
        let symbol = p.nodes[seed_binding].symbol;
        if symbol >= 0 && (p.symbols[symbol].flags & S_GLOBAL) == 0 { cc_seed_symbol(p, f, symbol); }
        seed_binding = p.nodes[seed_binding].next;
    }
    let keep = f.region_live; var borrowed = false;
    var values_count = 0; var current = n.right;
    while current >= 0 { values_count++; current = p.nodes[current].next; }
    if values_count > 1 || (values_count == 1 && cc_kind(p, p.nodes[n.right].type_id) != TY_TUPLE) {
        var binding = n.first; current = n.right;
        while binding >= 0 {
            let bn: const Node& = p.nodes[binding]; let destination = cc_symbol_ref(p, f, bn.symbol, binding); let type_id = p.symbols[bn.symbol].type_id;
            if current >= 0 {
                if cc_region_width(p, type_id) > 0 || cc_result_location(p, type_id) { cc_construct_into(p, f, current, type_id, destination, 0, false, true); }
                else { let value = cc_to(p, f, current, type_id, true); cc_store(p, f, destination, value, type_id, binding, true); }
                current = p.nodes[current].next;
            } else {
                let value = cc_default(p, f, type_id); cc_store(p, f, destination, value, type_id, -1, true);
            }
            if cc_frame_borrows(p, type_id) { borrowed = true; }
            binding = bn.next;
        }
        if !borrowed { cc_restore(f, keep); f.region_live = keep; }
        return;
    }
    let values_start = f.work.len;
    for i in 0..values_count * 2 { f.work.push(CcScratchWord { value: -1 }); }
    let receiving_mark = f.receiving.len;
    if values_count == 1 && cc_kind(p, p.nodes[n.right].type_id) == TY_TUPLE {
        var binding = n.first; var field = p.types[p.nodes[n.right].type_id].first; var index = 0;
        while binding >= 0 && field >= 0 {
            let type_id = p.symbols[p.nodes[binding].symbol].type_id;
            if cc_receives(p, type_id) && cc_queue_same(p, type_id, p.nodes[field].type_id) {
                let target = cc_symbol_ref(p, f, p.nodes[binding].symbol, binding); let destination = f.destinations.len;
                f.destinations.push(CcDestination { type_id: type_id, header: target });
                f.receiving.push(CcReceiving { ordinal: index, destination: destination, call: n.right });
            }
            binding = p.nodes[binding].next; field = p.nodes[field].next; index++;
        }
    }
    current = n.right; var ordinal = 0;
    while current >= 0 {
        let value = cc_expr(p, f, current); f.work[values_start + ordinal * 2].value = value;
        f.work[values_start + ordinal * 2 + 1].value = p.nodes[current].type_id;
        ordinal++; current = p.nodes[current].next;
    }
    f.receiving.resize(receiving_mark);
    var binding = n.first; var index = 0;
    while binding >= 0 {
        let bn: const Node& = p.nodes[binding]; let destination = cc_symbol_ref(p, f, bn.symbol, binding); let type_id = p.symbols[bn.symbol].type_id;
        if values_count == 1 && cc_kind(p, f.work[values_start + 1].value) == TY_TUPLE {
            var field = p.types[f.work[values_start + 1].value].first; for ordinal in 0..index { field = p.nodes[field].next; }
            let natural_type = p.nodes[field].type_id;
            let value = cc_tuple_value(p, f, f.work[values_start].value, f.work[values_start + 1].value, index);
            let adapted = cc_convert(p, f, value, natural_type, type_id, binding, true); cc_store(p, f, destination, adapted, type_id, -1, true);
        } else if index < values_count {
            let value = cc_convert(p, f, f.work[values_start + index * 2].value, f.work[values_start + index * 2 + 1].value, type_id, binding, true); cc_store(p, f, destination, value, type_id, -1, true);
        } else { let value = cc_default(p, f, type_id); cc_store(p, f, destination, value, type_id, -1, true); }
        if cc_frame_borrows(p, type_id) { borrowed = true; }
        index++; binding = bn.next;
    }
    f.work.resize(values_start);
    if !borrowed { cc_restore(f, keep); f.region_live = keep; }
}
fn cc_compound_rhs(p: Program&, f: CcBody&, rhs_node: i64, op_tok: i64, type_id: i64, out_op: i64&) -> i64 {
    if op_tok == T_INC || op_tok == T_DEC {
        let one = cc_val_start(p, f, type_id); cc_text(f.out, "1;\n");
        out_op = if op_tok == T_INC { T_PLUS } else { T_MINUS };
        return one;
    }
    if op_tok == T_PLUSEQ { out_op = T_PLUS; } else if op_tok == T_MINUSEQ { out_op = T_MINUS; }
    else if op_tok == T_MULEQ { out_op = T_MUL; } else if op_tok == T_DIVEQ { out_op = T_DIV; }
    else if op_tok == T_MODEQ { out_op = T_MOD; } else if op_tok == T_ANDEQ { out_op = T_BITAND; }
    else if op_tok == T_OREQ { out_op = T_BITOR; } else if op_tok == T_XOREQ { out_op = T_XOR; }
    else if op_tok == T_SHLEQ { out_op = T_SHL; } else if op_tok == T_SHREQ { out_op = T_SHR; }
    else { out_op = op_tok; }
    return cc_to(p, f, rhs_node, type_id);
}
fn cc_direct_struct_field(p: Program&, f: CcBody&, mnode: const Node&, ftype: i64, out_sym: i64&, out_fidx: i64&, out_off: i64&) -> bool {
    if p.nodes[mnode.left].kind != N_NAME || !cc_direct_symbol(p, f, p.nodes[mnode.left].symbol) { return false; }
    let sym = p.nodes[mnode.left].symbol; let btype = p.symbols[sym].type_id;
    if cc_kind(p, btype) != TY_STRUCT || root_struct_type(p, btype) || !cc_emit_concrete(p, btype) || cc_image_type(p, btype) || cc_relative_tail_struct(p, btype) { return false; }
    if cc_is_packed(f, btype) {
        let fidx = cc_field_index(f, mnode.symbol);
        if fidx >= 0 { out_sym = sym; out_fidx = fidx; out_off = -1; return true; }
    }
    let offset = cc_field_offset(p, btype, mnode.symbol);
    let width = cc_frame_size(p, ftype); let size = cc_frame_size(p, btype);
    if size > 0 && width > 0 && offset >= 0 && width <= size && offset <= size - width {
        out_sym = sym; out_fidx = -1; out_off = offset; return true;
    }
    return false;
}
recursive fn cc_assignment(p: Program&, f: CcBody&, node: i64) {
    let n: const Node& = p.nodes[node];
    if f.coro_inst >= 0 && n.right >= 0 && cc_has_yield(p, n.right) {
        if n.integer == T_ASSIGN || n.integer == T_DOTASSIGN {
            var target_type: i64 = if n.integer == T_DOTASSIGN { cc_place_type(p, n.left) } else { p.nodes[n.left].type_id };
            if n.integer == T_ASSIGN && cc_kind(p, target_type) == TY_REF { target_type = p.types[target_type].element; }
            let value = cc_to(p, f, n.right, target_type, true);
            if p.nodes[n.left].kind == N_NAME && cc_direct_symbol(p, f, p.nodes[n.left].symbol) &&
               (n.integer == T_DOTASSIGN || cc_kind(p, p.symbols[p.nodes[n.left].symbol].type_id) != TY_REF) {
                if value >= 0 { cc_id(f.out, "g_s", p.nodes[n.left].symbol); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
                return;
            }
            let place = cc_place_location(p, f, n.left); var ref = place.address; var nn = place.nonnull;
            if n.integer != T_DOTASSIGN && cc_kind(p, p.nodes[n.left].type_id) == TY_REF { ref = cc_read(p, f, place, p.nodes[n.left].type_id, n.left); nn = false; }
            if value >= 0 { cc_store(p, f, ref, value, target_type, node, nn); }
            return;
        }
        // Compound assignment with yielding RHS: evaluate RHS first so LHS local is read AFTER resume.
        if p.nodes[n.left].kind == N_NAME && cc_direct_symbol(p, f, p.nodes[n.left].symbol) {
            let sym = p.nodes[n.left].symbol; let stype = p.symbols[sym].type_id;
            var op = n.integer;
            let right = cc_compound_rhs(p, f, n.right, n.integer, stype, op);
            let old = cc_val_start(p, f, stype); cc_id(f.out, "g_s", sym); cc_text(f.out, ";\n");
            let value = cc_binary_values(p, f, op, old, right, stype, stype, node);
            if value >= 0 { cc_id(f.out, "g_s", sym); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
            return;
        }
    }
    if n.integer == T_DOTASSIGN && cc_run_reference(p, cc_place_type(p, n.left)) { cc_fail(p, node, "c: run reference rebinding requires capability adaptation"); return; }
    if n.integer == T_ASSIGN {
        var target_type: i64 = p.nodes[n.left].type_id; while cc_kind(p, target_type) == TY_REF { target_type = p.types[target_type].element; }
        if cc_self_run(p, target_type) {
            let place = cc_base_place(p, f, n.left); let capability = cc_run_require(p, f, place.address, node); if capability < 0 { return; }
            cc_text(f.out, "g_run_reset("); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, ");\n");
            f.self_build_depth++; cc_construct_into(p, f, n.right, target_type, place.address); f.self_build_depth--; return;
        }
    }
    if n.integer == T_ASSIGN {
        var type_id: i64 = p.nodes[n.left].type_id; while cc_kind(p, type_id) == TY_REF { type_id = p.types[type_id].element; }
        if cc_kind(p, type_id) == TY_ARRAY && p.types[type_id].array_kind == A_LIMITED && p.types[type_id].count < 0 {
            let place = cc_base_place(p, f, n.left); let value = cc_to(p, f, n.right, type_id);
            if value >= 0 {
                cc_text(f.out, "g_image_limited_assign("); cc_id(f.out, "g_v", place.address); cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ","); cc_number(f.out, p.types[p.types[type_id].element].size); cc_text(f.out, ");\n");
            }
            return;
        }
    }
    if p.nodes[n.left].kind == N_NAME && cc_direct_symbol(p, f, p.nodes[n.left].symbol) {
        let sym = p.nodes[n.left].symbol; let stype = p.symbols[sym].type_id;
        if (n.integer == T_ASSIGN && cc_kind(p, stype) != TY_REF || n.integer == T_DOTASSIGN) &&
           cc_region_width(p, stype) == 0 && !cc_needs_clone(p, stype, 0) && cc_kind(p, stype) != TY_TUPLE {
            let value = cc_to(p, f, n.right, stype, true);
            if value >= 0 { cc_id(f.out, "g_s", sym); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
            return;
        }
        if n.integer != T_ASSIGN && n.integer != T_DOTASSIGN && cc_kind(p, stype) != TY_REF &&
           (cc_kind(p, stype) == TY_INT || cc_kind(p, stype) == TY_FLOAT) {
            if !p.debug && cc_kind(p, stype) == TY_INT && (n.integer == T_INC || n.integer == T_DEC) {
                cc_id(f.out, "g_s", sym); cc_text(f.out, "=("); cc_type(f.out, stype); cc_text(f.out, ")((uint64_t)");
                cc_id(f.out, "g_s", sym); if n.integer == T_INC { cc_text(f.out, "+1);\n"); } else { cc_text(f.out, "-1);\n"); }
                return;
            }
            let old = cc_val_start(p, f, stype); cc_id(f.out, "g_s", sym); cc_text(f.out, ";\n");
            var op = n.integer;
            let right = cc_compound_rhs(p, f, n.right, n.integer, stype, op);
            let value = cc_binary_values(p, f, op, old, right, stype, stype, node);
            if value >= 0 { cc_id(f.out, "g_s", sym); cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n"); }
            return;
        }
    }
    if n.integer == T_ASSIGN && f.natural_members && p.nodes[n.left].kind == N_MEMBER {
        let mnode: const Node& = p.nodes[n.left];
        if mnode.left >= 0 && mnode.symbol >= 0 && mnode.symbol < p.nodes.len && p.nodes[mnode.symbol].kind == N_FIELD {
            let ftype = p.nodes[mnode.symbol].type_id;
            if cc_kind(p, ftype) != TY_REF && cc_simple_store(p, ftype) && cc_kind(p, ftype) != TY_TUPLE {
                var sym: i64 = -1; var fidx: i64 = -1; var offset: i64 = -1;
                if cc_direct_struct_field(p, f, mnode, ftype, sym, fidx, offset) {
                    let value = cc_to(p, f, n.right, ftype, true);
                    if value >= 0 { cc_emit_local_field_store(f, "g_s", sym, fidx >= 0, fidx, offset, value); }
                    return;
                }
                var btype: i64 = p.nodes[mnode.left].type_id;
                if cc_kind(p, btype) == TY_REF { btype = p.types[btype].element; }
                if cc_is_packed(f, btype) {
                    let pfidx = cc_field_index(f, mnode.symbol);
                    if pfidx >= 0 {
                        let base = cc_base_place(p, f, mnode.left);
                        if base.address < 0 { return; }
                        let value = cc_to(p, f, n.right, ftype, true);
                        if value >= 0 {
                            cc_text(f.out, "(("); cc_type(f.out, btype); cc_text(f.out, "*)");
                            if base.nonnull { cc_text(f.out, "g_ptr("); } else { cc_text(f.out, "g_address("); }
                            cc_id(f.out, "g_v", base.address); cc_text(f.out, "))->"); cc_id(f.out, "f", pfidx);
                            cc_text(f.out, "="); cc_id(f.out, "g_v", value); cc_text(f.out, ";\n");
                        }
                        return;
                    }
                }
            }
        }
    }
    var type_id: i64 = p.nodes[n.left].type_id; let place = cc_place_location(p, f, n.left); var ref = place.address; var nn = place.nonnull;
    if n.integer == T_DOTASSIGN { type_id = cc_place_type(p, n.left); }
    if n.integer != T_DOTASSIGN && cc_kind(p, type_id) == TY_REF {
        let ref_nn = (p.types[type_id].flags & TF_OPTIONAL) == 0;
        ref = cc_read(p, f, place, type_id, n.left);
        type_id = p.types[type_id].element;
        nn = ref_nn;
    }
    if n.integer == T_ASSIGN || n.integer == T_DOTASSIGN {
        if cc_result_location(p, type_id) { cc_construct_into(p, f, n.right, type_id, ref, 0, false, nn); return; }
        // Built in place, as whole assignment of a resizable is (§4.4), so an
        // exit that leaves the RHS abandons the new contents and empties it.
        if n.integer == T_ASSIGN && cc_assignment_left(p, f, type_id, n.right) {
            f.abandons.push(CcAbandon { address: ref, type_id: type_id });
            cc_construct_into(p, f, n.right, type_id, ref, 0, false, nn);
            f.abandons.pop();
            return;
        }
        let value = cc_to(p, f, n.right, type_id, true); cc_store(p, f, ref, value, type_id, node, nn); return;
    }
    let old = cc_load(p, f, ref, type_id, nn); var op = n.integer;
    let right = cc_compound_rhs(p, f, n.right, n.integer, type_id, op);
    let value = cc_binary_values(p, f, op, old, right, type_id, type_id, node); cc_store(p, f, ref, value, type_id, -1, nn);
}
recursive fn cc_zero_receive(p: Program&, f: CcBody&, type_id: i64, target: i64) {
    let t: const Type& = p.types[type_id];
    if cc_image_type(p, type_id) {
        f.out.format("g_image_zero(g_v", target, ",", ci_zero_bytes(p, type_id), ");\n"); return;
    }
    if cc_region_width(p, type_id) == 0 {
        f.out.format("memset(g_address(g_v", target, "),0,", cc_frame_size(p, type_id), ");\n"); return;
    }
    if cc_owner(p, type_id) { f.out.format("g_begin_builder(g_v", target, ");\n"); return; }
    if cc_relative_tail_struct(p, type_id) {
        if t.prefix > 0 { f.out.format("memset(g_address(g_moving(g_v", target, ",0)),0,", t.prefix, ");\n"); }
        let tail_ref = cc_ref_temp(f); cc_set(f, tail_ref); f.out.format("g_offset(g_v", target, ",8);\n");
        cc_zero_receive(p, f, p.nodes[t.tail].type_id, tail_ref); return;
    }
    if t.kind == TY_ENUM {
        let raw = f.serial; f.serial++;
        f.out.format("GRegion *g_zero_region", raw, ";memcpy(&g_zero_region", raw, ",g_address(g_v", target, ")+offsetof(g_t", type_id, ",region),sizeof g_zero_region", raw, ");\n",
            "memset(g_address(g_v", target, "),0,", cc_frame_size(p, type_id) - 8, ");g_init_", type_id, "(g_v", target, ",g_zero_region", raw, "-g_regions);\n");
        let payload = cc_ref_temp(f); cc_set(f, payload); f.out.format("g_offset(g_v", target, ",", t.length_storage, ");\n");
        cc_zero_receive(p, f, p.nodes[p.nodes[t.declaration].first].type_id, payload); return;
    }
    var field = t.first; if t.kind == TY_STRUCT { field = p.nodes[t.declaration].first; } var ordinal = 0;
    while field >= 0 {
        let n: const Node& = p.nodes[field]; let address = cc_ref_temp(f); cc_set(f, address);
        f.out.format("g_offset(g_v", target, ",");
        if t.kind == TY_TUPLE { f.out.format("offsetof(g_t", type_id, ",f", ordinal, ")"); }
        else { cc_number(f.out, cc_field_offset(p, type_id, field)); } cc_text(f.out, ");\n");
        if (n.flags & F_PAD) == 0 { cc_zero_receive(p, f, n.type_id, address); ordinal++; }
        else {
            let padding = node_layout_aux(p, field, n.aux);
            if padding > 0 { f.out.format("memset(g_address(g_v", address, "),0,", padding, ");\n"); }
        }
        field = n.next;
    }
}
recursive fn cc_thread_builtin(p: Program&, f: CcBody&, node: i64, builtin: i64, args_start: i64, args_count: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if builtin == 7 || builtin == 8 {
        let worker = p.symbols[p.nodes[f.work[args_start].value].symbol].node;
        let packet = f.serial; f.serial++; cc_raw_array(f, "g_packet", packet);
        var formal = p.nodes[worker].first; var ordinal = 1;
        while formal >= 0 && ordinal < args_count {
            let type_id = p.nodes[formal].type_id; let value = cc_to(p, f, f.work[args_start + ordinal].value, type_id); var image = value;
            if cc_relative_cell(p, type_id) {
                image = f.serial; f.serial++; cc_storage_type(p, f.out, type_id); cc_text(f.out, " "); cc_id(f.out, "g_v", image); cc_text(f.out, "={0};\n");
                let cell = cc_temporary_ref(f, image); cc_store(p, f, cell, value, type_id, f.work[args_start + ordinal].value);
            }
            cc_thread_emit_image(f.out, type_id, image, packet);
            formal = p.nodes[formal].next; ordinal++;
        }
        cc_thread_emit_global_images(p, f.out, worker, packet);
        let result = cc_temp(p, f, n.type_id); cc_set(f, result);
        f.out.format("g_worker_start(g_worker_", worker, ",g_packet", packet, ".data,g_packet", packet, ".len,");
        if builtin == 8 { f.out.append("1"); } else { f.out.append("0"); } f.out.append(");\n"); return result;
    }
    if builtin == 9 {
        let id = cc_to(p, f, f.work[args_start].value, TYPE_I64); let result = cc_temp(p, f, n.type_id);
        if args_count == 1 {
            cc_set(f, result); f.out.format("gs_thread_wait(g_v", id, ",NULL,NULL,"); cc_location(p, f, node); f.out.append(");\n"); return result;
        }
        let message = f.serial; f.serial++; f.out.format("uint8_t *g_message", message, "=NULL;int64_t g_message_bytes", message, "=0;\n");
        cc_set(f, result); f.out.format("gs_thread_wait(g_v", id, ",&g_message", message, ",&g_message_bytes", message, ","); cc_location(p, f, node); f.out.append(");\n");
        f.out.format("if(g_message", message, "){\n");
        let copied = f.serial; f.serial++; cc_raw_array(f, "g_wait_image", copied);
        f.out.format("g_transfer_hold(g_message", message, ");g_bytes(&g_wait_image", copied, ",g_message", message, ",g_message_bytes", message, ");g_transfer_drop();\n");
        let receiver = f.work[args_start + 1].value; var type_id: i64 = p.nodes[receiver].type_id;
        while cc_kind(p, type_id) == TY_REF { type_id = p.types[type_id].element; }
        let target = cc_base(p, f, receiver);
        f.out.format("g_append_bytes(g_v", target, ","); cc_array_args(p, f.out, type_id, false);
        f.out.format(",g_wait_image", copied, ".data,g_wait_image", copied, ".len);}\n"); return result;
    }
    let type_id = thread_queue_type(p, node); let queue = cc_queue_key(p, type_id);
    if builtin == 10 {
        let value = cc_to(p, f, f.work[args_start].value, type_id); let packet = f.serial; f.serial++; cc_raw_array(f, "g_queue_image", packet);
        let size = f.serial; f.serial++;
        f.out.format("int64_t g_image_bytes", size, "=g_image_size_", type_id, "(g_ref(&g_v", value, "));\n",
            "g_reserve(g_ref(&g_queue_image", packet, "),3,-1,0,1,g_image_bytes", size, ");\n",
            "g_image_write_", type_id, "(g_queue_image", packet, ".data,g_ref(&g_v", value, "));\n");
        let result = cc_temp(p, f, n.type_id); cc_set(f, result);
        f.out.format("gs_qput(&g_queue_", queue, ",g_queue_image", packet, ".data,g_image_bytes", size, ");\n"); return result;
    }
    if builtin == 13 {
        let limit = cc_to(p, f, f.work[args_start].value, TYPE_I64);
        f.out.format("gs_qlimit(&g_queue_", queue, ",g_v", limit, ","); cc_location(p, f, node); f.out.append(");\n"); return -1;
    }
    let pair = builtin == 12 || args_count > 0;
    var timeout = -1; if args_count > 0 { timeout = cc_to(p, f, f.work[args_start].value, TYPE_I64); }
    let result = cc_result_temp(p, f, node, n.type_id); let message = f.serial; f.serial++;
    var target = cc_temporary_ref(f, result); var present = -1;
    if pair { present = cc_channel_target(p, f, target, n.type_id, 1); target = cc_channel_target(p, f, target, n.type_id, 0); }
    f.out.format("gs_qnode *g_node", message, "=");
    if builtin == 12 { f.out.format("gs_qpoll(&g_queue_", queue, ");\n"); }
    else if timeout >= 0 { f.out.format("gs_qwait(&g_queue_", queue, ",g_v", timeout, ");\n"); }
    else { f.out.format("gs_qget(&g_queue_", queue, ");\n"); }
    if pair { f.out.format("*(uint8_t*)g_address(g_v", present, ")=(g_node", message, "!=NULL);\n"); }
    f.out.format("if(g_node", message, "){g_transfer_hold(g_node", message, ");\n");
    let slot = cc_region_slot(f, 1);
    f.out.format("g_image_read_", type_id, "(g_v", target, ",(const uint8_t*)(g_node", message, "+1),"); cc_region_argument(f, slot);
    f.out.append(");g_transfer_drop();}");
    if pair { cc_text(f.out, "else {\n"); cc_zero_receive(p, f, type_id, target); cc_text(f.out, "}"); }
    cc_text(f.out, "\n"); return result;
}
recursive fn cc_truth(p: Program&, f: CcBody&, node: i64) -> i64 {
    let mark = f.region_live; let value = cc_to(p, f, node, TYPE_BOOL);
    cc_restore(f, mark); f.region_live = mark; return value;
}
fn cc_slice_type(p: Program&, element: i64) -> i64 {
    for t, id in p.types { if t.kind == TY_SLICE && t.element == element { return id; } } return -1;
}
recursive fn cc_pool_builtin(p: Program&, f: CcBody&, node: i64, builtin: i64, args: i64, base: i64, type_id: i64) -> i64 {
    let n: const Node& = p.nodes[node]; let element = p.types[type_id].element; let width = cc_frame_size(p, element);
    if builtin == 30 || builtin == 31 {
        var value = -1; if !cc_result_location(p, element) { value = cc_to(p, f, f.work[args + 1].value, element, true); }
        let index = cc_temp(p, f, TYPE_I64); cc_set(f, index); cc_text(f.out, "g_pool_take("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ");\n");
        let target = cc_ref_temp(f); cc_set(f, target); cc_text(f.out, "g_moving("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_v", index); cc_text(f.out, "*"); cc_number(f.out, width); cc_text(f.out, ");\n");
        if cc_result_location(p, element) { cc_construct_into(p, f, f.work[args + 1].value, element, target); }
        else { cc_store(p, f, target, value, element, node); } cc_text(f.out, "g_pool_commit("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_v", index); cc_text(f.out, ");\n");
        if builtin == 30 { return cc_convert(p, f, index, TYPE_I64, n.type_id, node); }
        if cc_kind(p, element) == TY_REF { return value; } return target;
    }
    if builtin == 32 {
        let index = cc_to(p, f, f.work[args + 1].value, TYPE_I64); cc_text(f.out, "g_pool_free("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_v", index);
        cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n"); return -1;
    }
    var old = -1; var old_len = -1;
    if builtin != 33 {
        var slice_type: i64 = p.nodes[f.work[args + 1].value].type_id;
        while cc_kind(p, slice_type) == TY_REF { slice_type = p.types[slice_type].element; }
        if cc_kind(p, slice_type) != TY_SLICE {
            if cc_kind(p, n.type_id) == TY_SLICE { slice_type = n.type_id; }
            else { slice_type = cc_slice_type(p, element); }
        }
        old = cc_to(p, f, f.work[args + 1].value, slice_type);
    }
    if builtin == 35 {
        cc_text(f.out, "g_pool_slice_free("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_id(f.out, "g_v", old); cc_text(f.out, ","); cc_number(f.out, width);
        cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n"); return -1;
    }
    var count_arg = args + 1; if builtin == 34 { count_arg++; }
    let count = cc_to(p, f, f.work[count_arg].value, TYPE_I64);
    if builtin == 34 { old_len = cc_temp(p, f, TYPE_I64); cc_set(f, old_len); cc_id(f.out, "g_v", old); cc_text(f.out, ".len;\n"); }
    let result = cc_temp(p, f, n.type_id); cc_set(f, result); cc_text(f.out, "g_pool_slice_resize("); cc_id(f.out, "g_v", base); cc_text(f.out, ",");
    if old >= 0 { cc_id(f.out, "g_v", old); } else { cc_text(f.out, "(GSlice){0}"); }
    cc_text(f.out, ","); cc_id(f.out, "g_v", count); cc_text(f.out, ","); cc_number(f.out, width); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n");
    let counter = f.serial; f.serial++;
    cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "="); if old_len >= 0 { cc_id(f.out, "g_v", old_len); } else { cc_text(f.out, "0"); }
    cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", count); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){\n");
    let target = cc_ref_temp(f); cc_set(f, target); cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", result); cc_text(f.out, ".base,");
    cc_id(f.out, "g_i", counter); cc_text(f.out, "*"); cc_number(f.out, width); cc_text(f.out, ");\n");
    if n.aux >= 0 { cc_construct_into(p, f, n.aux, element, target); }
    else { let value = cc_default(p, f, element); cc_store(p, f, target, value, element, node); } cc_text(f.out, "}\n"); return result;
}
recursive fn cc_from_bytes(p: Program&, f: CcBody&, node: i64, argument: i64) -> i64 {
    let n: const Node& = p.nodes[node]; let array = p.nodes[p.types[n.type_id].first].type_id; let element = p.types[array].element;
    if !ci_verifiable(p, element) { cc_fail(p, node, "c: this element needs packed/relative image verification"); return -1; }
    let input = cc_to(p, f, argument, TYPE_STRING); let result = cc_result_temp(p, f, node, n.type_id);
    let channels = cc_temporary_ref(f, result); let target = cc_channel_target(p, f, channels, n.type_id, 0); let present = cc_channel_target(p, f, channels, n.type_id, 1);
    let raw = f.serial; f.serial++;
    f.out.format("const uint8_t *g_input", raw, "=g_image_slice_data(g_v", input, ");const uint8_t *g_end", raw, "=g_input", raw, "+g_v", input, ".len;\n",
        "int64_t g_bytes", raw, "=0,g_count", raw, "=0;const uint8_t *g_payload", raw, "=g_image_count_check(g_input", raw, ",g_end", raw, ",0,&g_bytes", raw, ");\n",
        "int g_ok", raw, "=g_payload", raw, " && g_bytes", raw, "==g_end", raw, "-g_payload", raw, ";\n");
    let fixed = cc_size_class(p, element) == 0;
    let links = life_relative_storage(p, element);
    var stride = 0; if fixed { stride = p.types[element].size; }
    var enum_decl = -1; if p.types[element].kind == TY_ENUM { enum_decl = p.types[element].declaration; }
    f.out.format("GImageCheck g_check", raw, "={g_payload", raw, ",g_end", raw, ",NULL,", stride, ",", enum_decl, ",");
    if fixed && links { f.out.append("1};\n"); } else { f.out.append("0};\n"); }
    // Variable elements need a framing pass to find every valid link target.
    if !fixed && links {
        f.out.format("uint8_t *g_starts", raw, "=NULL;\n",
            "if(g_ok", raw, " && g_bytes", raw, "){int64_t sz=g_bytes", raw, "/8+(g_bytes", raw, "%8!=0);",
            "if(sz<=GS_BM_MAX)g_starts", raw, "=calloc((size_t)sz,1);",
            "g_ok", raw, "=g_starts", raw, "!=NULL;g_check", raw, ".starts=g_starts", raw, ";}\n");
    }
    f.out.format("if(g_ok", raw, "){const uint8_t *cursor=g_payload", raw, ";while(cursor<g_end", raw, "){");
    if !fixed && links { f.out.format("GS_BM_SET(g_starts", raw, ",cursor-g_payload", raw, ");"); }
    f.out.format("const uint8_t *next=g_image_check_", element, "(cursor,g_end", raw, ",&g_check", raw,
        ");if(!next || next<=cursor){g_ok", raw, "=0;break;}cursor=next;g_count", raw, "++;}}\n");
    if !fixed && links {
        f.out.format("g_check", raw, ".links=1;",
            "if(g_ok", raw, "){const uint8_t *cursor=g_payload", raw, ";while(cursor<g_end", raw, "){cursor=g_image_check_", element,
            "(cursor,g_end", raw, ",&g_check", raw, ");if(!cursor){g_ok", raw, "=0;break;}}}free(g_starts", raw, ");\n");
    }
    if p.types[array].array_kind == A_GROW || p.types[array].array_kind == A_GROWSHRINK { cc_text(f.out, "g_begin_builder("); cc_id(f.out, "g_v", target); cc_text(f.out, ");\n"); }
    if cc_image_type(p, array) || cc_size_class(p, element) == 1 {
        let prefix = p.types[array].length_storage;
        if p.types[array].array_kind == A_VAR && prefix > 0 && prefix < 8 {
            f.out.format("if((uint64_t)g_count", raw, ">=(UINT64_C(1)<<", prefix * 8, "))g_ok", raw, "=0;\n");
        }
        if p.types[array].array_kind == A_LIMITED && p.types[array].count < 0 { f.out.format("if((uint64_t)g_count", raw, ">UINT32_MAX)g_ok", raw, "=0;\n"); }
        f.out.format("if(!g_ok", raw, "){g_count", raw, "=0;g_bytes", raw, "=0;}\n");
        if cc_image_type(p, array) {
            f.out.format("g_image_array_begin(g_v", target, ",", cc_array_kind(p, array), ",", cc_prefix(p, array), ",g_count", raw, ",g_count", raw, ",", p.types[element].size, ");\n",
                "uint8_t *write", raw, "=((GImage*)g_address(g_v", target, "))->region->stack.top;\n");
        } else {
            f.out.format("uint8_t *write", raw, "=g_image_space(g_array_region(g_v", target, "),g_bytes", raw, ");\n");
        }
        f.out.format("if(g_bytes", raw, ")g_move_bytes(write", raw, ",g_payload", raw, ",(size_t)g_bytes", raw, ");\n");
        if cc_image_type(p, array) { f.out.format("g_image_finish(g_v", target, ",write", raw, "+g_bytes", raw, ");\n"); }
        else { f.out.format("g_image_commit(g_v", target, ",write", raw, "+g_bytes", raw, ",g_count", raw, ");\n"); }
        f.out.format("*(uint8_t*)g_address(g_v", present, ")=g_ok", raw, ";\n"); return result;
    }
    f.out.format("if(g_ok", raw, "){g_reserve(g_v", target, ","); cc_array_args(p, f.out, array);
    f.out.format(",g_count", raw, ");uint8_t *data=g_image_data(g_v", target, ","); ci_array_args(p, f.out, array);
    f.out.append(");\n");
    if ci_direct(p, element) {
        f.out.format("if(g_bytes", raw, ")g_move_bytes(data,g_payload", raw, ",(size_t)g_bytes", raw, ");\n");
    } else {
        f.out.format("const uint8_t *cursor=g_payload", raw, ";\n",
            "for(int64_t i=0;i<g_count", raw, ";i++)cursor=g_image_unpack_", element,
            "(g_ref(data+i*", cc_frame_size(p, element), "),cursor);\n");
    }
    f.out.format("}else g_count", raw, "=0;\n",
        "g_set_len(g_v", target, ","); cc_array_args(p, f.out, array, false); f.out.format(",g_count", raw, ");*(uint8_t*)g_address(g_v", present, ")=g_ok", raw, ";\n"); return result;
}
recursive fn cc_byte_builtin(p: Program&, f: CcBody&, node: i64, builtin: i64, args: i64, count: i64, base: i64, type_id: i64) -> i64 {
    let n: const Node& = p.nodes[node]; let element = p.types[type_id].element;
    if builtin == 17 {
        if cc_size_class(p, element) == 1 && ci_verifiable(p, element) {
            let run = cc_array_span(p, f, base, type_id); let result = cc_temp(p, f, n.type_id); cc_set(f, result);
            cc_text(f.out, "(GSlice){"); cc_id(f.out, "g_v", run.start); cc_text(f.out, ","); cc_id(f.out, "g_v", run.end); cc_text(f.out, "-"); cc_id(f.out, "g_v", run.start); cc_text(f.out, "};\n"); return result;
        }
        if !ci_direct(p, element) { cc_fail(p, node, "c: bytes_of needs a physical variable image view"); return -1; }
        let result = cc_temp(p, f, n.type_id); cc_set(f, result); cc_text(f.out, "g_view("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ");\n");
        cc_id(f.out, "g_v", result); cc_text(f.out, ".len*="); cc_number(f.out, cc_frame_size(p, element)); cc_text(f.out, ";\n"); return result;
    }
    if !ci_verifiable(p, element) && !ci_direct(p, element) { cc_fail(p, node, "c: this element needs packed/relative image serialization"); return -1; }
    let view = cc_temp(p, f, TYPE_STRING); cc_set(f, view); cc_text(f.out, "g_view("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ");\n");
    let raw = f.serial; f.serial++;
    if cc_size_class(p, element) == 1 {
        let run = cc_array_span(p, f, base, type_id); f.out.format("int64_t g_bytes", raw, "=g_v", run.end, "-g_v", run.start, ";\n");
    } else if ci_direct(p, element) { f.out.format("int64_t g_bytes", raw, "=g_image_product(g_v", view, ".len,", p.types[element].size, ");\n"); }
    else { f.out.format("int64_t g_bytes", raw, "=0;for(int64_t i=0;i<g_v", view, ".len;i++)g_bytes", raw, "=g_image_add(g_bytes", raw, ",g_image_size_", element,
        "(g_offset(g_v", view, ".base,i*", cc_frame_size(p, element), ")));\n"); }
    f.out.format("uint8_t g_prefix", raw, "[10];int64_t g_prefix_size", raw, "=gs_uleb_write(g_prefix", raw, ",(uint64_t)g_bytes", raw, ");\n");
    var result = -1; var destination = -1; var receiving_type = -1;
    if count == 1 {
        result = cc_result_temp(p, f, node, n.type_id); destination = cc_temporary_ref(f, result); receiving_type = n.type_id;
        cc_text(f.out, "g_begin_builder("); cc_id(f.out, "g_v", destination); cc_text(f.out, ");\n");
    } else {
        let output = f.work[args + 1].value; receiving_type = p.nodes[output].type_id; destination = cc_base(p, f, output);
        while cc_kind(p, receiving_type) == TY_REF { receiving_type = p.types[receiving_type].element; }
    }
    cc_text(f.out, "g_append_bytes("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_array_args(p, f.out, receiving_type, false);
    f.out.format(",g_prefix", raw, ",g_prefix_size", raw, ");\nint64_t g_old", raw, "=g_len(g_v", destination, ","); cc_array_args(p, f.out, receiving_type, false);
    f.out.format(");if(g_bytes", raw, ">INT64_MAX-g_old", raw, ")g_panic(\"image length overflow\");\ng_reserve(g_v", destination, ","); cc_array_args(p, f.out, receiving_type);
    f.out.format(",g_old", raw, "+g_bytes", raw, ");\nuint8_t *g_write", raw, "=g_address(g_element(g_v", destination, ","); cc_array_args(p, f.out, receiving_type);
    f.out.format(",g_old", raw, ",1));\n");
    if ci_direct(p, element) || cc_size_class(p, element) == 1 { f.out.format("if(g_bytes", raw, ")g_move_bytes(g_write", raw, ",g_image_slice_data(g_v", view, "),(size_t)g_bytes", raw, ");\n"); }
    else { f.out.format("for(int64_t i=0;i<g_v", view, ".len;i++)g_write", raw, "=g_image_write_", element, "(g_write", raw, ",g_offset(g_v", view, ".base,i*", cc_frame_size(p, element), "));\n"); }
    cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", destination); cc_text(f.out, ","); cc_array_args(p, f.out, receiving_type, false); f.out.format(",g_old", raw, "+g_bytes", raw, ");\n"); return result;
}
fn cc_run_writer(f: CcBody&, header: i64) -> i64 {
    let raw = f.serial; f.serial++;
    cc_id(f.out, "GArray g_writer_array", raw); cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_writer_array", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", header); cc_text(f.out, "),sizeof(GArray));\n");
    cc_id(f.out, "GImage g_writer", raw); cc_text(f.out, "={"); cc_id(f.out, "g_writer_array", raw); cc_text(f.out, ".region->stack.top,"); cc_id(f.out, "g_writer_array", raw); cc_text(f.out, ".region->stack.top,"); cc_id(f.out, "g_writer_array", raw); cc_text(f.out, ".region};\n");
    let owner = cc_ref_temp(f); cc_set(f, owner); cc_text(f.out, "g_ref(&"); cc_id(f.out, "g_writer", raw); cc_text(f.out, ");\n"); return owner;
}
recursive fn cc_image_extend(p: Program&, f: CcBody&, node: i64, builtin: i64, base: i64, array: i64, argument: i64) -> i64 {
    let regions = f.region_live;
    if cc_self_run(p, array) {
        if builtin != 24 { cc_fail(p, node, "c: variable-relative run extension requires complete bounded element adaptation"); return -1; }
        let capability = cc_run_require(p, f, base, node); if capability < 0 { return -1; }
        let ordinal = cc_run_append_ordinal(p, f, node, p.types[array].element, argument);
        let mark = f.region_live; let result = cc_run_construct_element(p, f, argument, array, capability, ordinal); if result < 0 { return -1; }
        let view = cc_temp(p, f, p.types[array].element, true, false); cc_set(f, view); cc_text(f.out, "(GImage){g_address("); cc_id(f.out, "g_v", result); cc_text(f.out, "),"); cc_id(f.out, "g_run_cap", capability); cc_text(f.out, "->end,NULL};\n");
        let owner = cc_temporary_ref(f, view); f.cursors.push(CcCursor { symbol: -1, index: -1, address: result, type_id: p.types[array].element, node: node, owner_header: owner });
        cc_restore(f, mark); f.region_live = mark; return result;
    }

    let element = p.types[array].element;
    if cc_image_type(p, element) && life_relative_storage(p, element) {
        if builtin != 24 { cc_fail(p, node, "c: cannot copy a run containing self-relative references"); return -1; }
        // Encode relative offsets directly in the final slot of the run.
        let length = cc_temp(p, f, TYPE_I64); cc_set(f, length);
        f.out.format("g_len(g_v", base, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
        f.out.format("if(g_v", length, "==INT64_MAX)g_panic(\"array length overflow\");\n");
        let owner = cc_run_writer(f, base);
        let result = cc_ref_temp(f); cc_set(f, result);
        f.out.format("g_ref(((GImage*)g_address(g_v", owner, "))->base);\n");
        cc_construct_into(p, f, argument, element, owner);
        f.out.format("g_image_commit(g_v", base, ",((GImage*)g_address(g_v", owner, "))->end,g_v", length, "+1);\n");
        cc_restore(f, regions); f.region_live = regions;
        return result;
    }
    var value = -1; var source_type: i64 = p.nodes[argument].type_id; var source = -1;
    if builtin == 24 { value = cc_to(p, f, argument, element); if value < 0 { return -1; } }
    else {
        value = cc_expr(p, f, argument); if value < 0 { return -1; }
        if cc_kind(p, source_type) == TY_REF {
            while cc_kind(p, source_type) == TY_REF {
                source_type = p.types[source_type].element;
                if cc_kind(p, source_type) == TY_REF { value = cc_load(p, f, value, source_type); }
            }
            source = value;
        } else { source = cc_array_value_ref(p, f, value, source_type); }
    }
    let length = cc_temp(p, f, TYPE_I64); cc_set(f, length); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
    let owner = cc_run_writer(f, base); let result = cc_ref_temp(f); cc_set(f, result); cc_text(f.out, "g_ref(((GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "))->region->stack.top);\n");
    if builtin == 24 {
        cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, "==INT64_MAX)g_panic(\"array length overflow\");\n");
        cc_image_put_value(p, f, owner, value, element, node);
        cc_text(f.out, "g_image_commit("); cc_id(f.out, "g_v", base); cc_text(f.out, ",((GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "))->region->stack.top,"); cc_id(f.out, "g_v", length); cc_text(f.out, "+1);\n");
        // The result refers to the committed element, so the image used to
        // prepare it can be released even when a declaration binds the reference.
        cc_restore(f, regions); f.region_live = regions;
        if cc_kind(p, element) == TY_REF { return cc_convert(p, f, value, element, p.nodes[node].type_id, node); }
        return result;
    }
    let run = cc_array_span(p, f, source, source_type);
    cc_text(f.out, "if("); cc_id(f.out, "g_v", run.count); cc_text(f.out, ">INT64_MAX-"); cc_id(f.out, "g_v", length); cc_text(f.out, ")g_panic(\"array length overflow\");\n");
    cc_copy_image_run(p, f, owner, run, run.count, p.types[source_type].element, element, node);
    cc_text(f.out, "g_image_commit("); cc_id(f.out, "g_v", base); cc_text(f.out, ",((GImage*)g_address("); cc_id(f.out, "g_v", owner); cc_text(f.out, "))->region->stack.top,"); cc_id(f.out, "g_v", length); cc_text(f.out, "+"); cc_id(f.out, "g_v", run.count); cc_text(f.out, ");\n"); return -1;
}
fn cc_render_type(p: Program&, id: i64) -> i64 {
    if cc_kind(p, id) == TY_REF && cc_bounded_relative_image(p, p.types[id].element) { return p.types[id].element; }
    return id;
}
recursive fn cc_render_value(p: Program&, f: CcBody&, node: i64) -> i64 {
    let type_id = p.nodes[node].type_id; let rendered = cc_render_type(p, type_id);
    if cc_render_unbounded_image(p, rendered) { cc_fail(p, node, "c: nested image reference rendering requires owner authority"); return -1; }
    if rendered != type_id {
        let place = cc_base_place(p, f, node); if place.address < 0 { return -1; }
        return cc_read(p, f, place, rendered, node);
    }
    return cc_expr(p, f, node);
}
// The abort of a failed range_index or check_length: the runtime's message,
// or the string literal the call gave in its place.
fn cc_range_fail(p: Program&, f: CcBody&, node: i64, reason: i64, message: const u8[:]) {
    if reason >= 0 && p.nodes[reason].kind == N_STRING {
        let token = p.tokens[p.nodes[reason].token];
        cc_text(f.out, "gs_abort_msg((const uint8_t*)"); cc_bytes(f.out, p.text[token.text_start..token.text_start + token.text_len]);
        cc_text(f.out, ","); cc_number(f.out, token.text_len); cc_text(f.out, ",");
    } else { cc_text(f.out, "g_panic_at(\""); cc_text(f.out, message); cc_text(f.out, "\","); }
    cc_location(p, f, node); cc_text(f.out, ");\n");
}
// range_index, check_length and move_from (upstream §3.3) over fixed-size
// elements. The receiver is evaluated first, then the argument.
recursive fn cc_range_builtin(p: Program&, f: CcBody&, node: i64, builtin: i64, args_start: i64, args_count: i64, base: i64, type_id: i64) -> i64 {
    let width = cc_frame_size(p, p.types[type_id].element); let argument = f.work[args_start + 1].value;
    var reason = -1; if args_count > 2 { reason = f.work[args_start + 2].value; }
    if builtin == 40 {
        // The destination is captured before the source runs; memmove copies
        // as though the source values were saved first.
        let count = cc_temp(p, f, TYPE_I64); cc_set(f, count); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
        let data = cc_ref_temp(f); cc_set(f, data); cc_text(f.out, "g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1);\n");
        let source = cc_base(p, f, argument); if source < 0 { return -1; }
        var source_type: i64 = p.nodes[argument].type_id; if cc_kind(p, source_type) == TY_REF { source_type = p.types[source_type].element; }
        cc_text(f.out, "if("); cc_id(f.out, "g_v", count); cc_text(f.out, "!=g_len("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type, false);
        cc_text(f.out, "))g_panic_at(\"move_from lengths differ\","); cc_location(p, f, node); cc_text(f.out, ");\n");
        if width > 0 {
            cc_text(f.out, "if("); cc_id(f.out, "g_v", count); cc_text(f.out, ")g_move_bytes(g_address("); cc_id(f.out, "g_v", data); cc_text(f.out, "),g_address(g_element(");
            cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type); cc_text(f.out, ",0,1)),(size_t)"); cc_id(f.out, "g_v", count); cc_text(f.out, "*"); cc_number(f.out, width); cc_text(f.out, ");\n");
        }
        return -1;
    }
    let result = cc_temp(p, f, TYPE_I64);
    if builtin == 39 {
        // A negative count, or one whose elements no data stack could hold.
        let count = cc_to(p, f, argument, TYPE_I64); if count < 0 { return -1; }
        cc_set(f, result); cc_id(f.out, "g_v", count); cc_text(f.out, ";\nif(");
        if width > 0 { cc_text(f.out, "(uint64_t)"); cc_id(f.out, "g_v", result); cc_text(f.out, ">GS_STACK_RESERVE/"); cc_number(f.out, width); }
        else { cc_id(f.out, "g_v", result); cc_text(f.out, "<0"); }
        cc_text(f.out, ")"); cc_range_fail(p, f, node, reason, "invalid array length"); return result;
    }
    // An empty slice from anywhere starts at zero; a nonempty one must be
    // element-aligned and wholly inside the receiver's current length.
    let source = cc_base(p, f, argument); if source < 0 { return -1; }
    var source_type: i64 = p.nodes[argument].type_id; if cc_kind(p, source_type) == TY_REF { source_type = p.types[source_type].element; }
    let view = cc_temp(p, f, TYPE_I64); cc_set(f, view); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type, false); cc_text(f.out, ");\n");
    let length = cc_temp(p, f, TYPE_I64); cc_set(f, length); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
    cc_set(f, result); cc_text(f.out, "0;\n");
    if width == 0 {
        cc_text(f.out, "if((uint64_t)"); cc_id(f.out, "g_v", view); cc_text(f.out, ">(uint64_t)"); cc_id(f.out, "g_v", length); cc_text(f.out, ")");
        cc_range_fail(p, f, node, reason, "slice not within this array"); return result;
    }
    cc_text(f.out, "if("); cc_id(f.out, "g_v", view); cc_text(f.out, "){\nuint64_t g_offset_bytes=(uint64_t)((uintptr_t)g_element("); cc_id(f.out, "g_v", source);
    cc_text(f.out, ","); cc_array_args(p, f.out, source_type); cc_text(f.out, ",0,1)-(uintptr_t)g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1));\n");
    cc_text(f.out, "if(g_offset_bytes%"); cc_number(f.out, width); cc_text(f.out, "||g_offset_bytes/"); cc_number(f.out, width); cc_text(f.out, ">=(uint64_t)"); cc_id(f.out, "g_v", length);
    cc_text(f.out, "||(uint64_t)"); cc_id(f.out, "g_v", view); cc_text(f.out, ">(uint64_t)"); cc_id(f.out, "g_v", length); cc_text(f.out, "-g_offset_bytes/"); cc_number(f.out, width); cc_text(f.out, ")");
    cc_range_fail(p, f, node, reason, "slice not within this array");
    cc_set(f, result); cc_text(f.out, "(int64_t)(g_offset_bytes/"); cc_number(f.out, width); cc_text(f.out, ");\n}\n");
    return result;
}
fn cc_push_grow_slot(p: Program&, f: CcBody&, base: i64, type_id: i64, out_len: i64&) -> i64 {
    let length = cc_temp(p, f, TYPE_I64); cc_set(f, length);
    cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
    cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, "==INT64_MAX)g_panic(\"array length overflow\");\ng_reserve(");
    cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, "+1);\n");
    let slot = cc_ref_temp(f); cc_set(f, slot);
    cc_text(f.out, "g_slot("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
    out_len = length; return slot;
}
recursive fn cc_emit_linear_empty(p: Program&, f: CcBody&, addr: i64, type_id: i64) {
    if type_id < 0 || !type_holds_linear(p, type_id) { return; }
    if type_is_linear(p, type_id) {
        let bytes = if cc_relative_cell(p, type_id) { p.types[type_id].length_storage } else { cc_frame_size(p, type_id) };
        if bytes > 0 {
            cc_text(f.out, "memset(g_address("); cc_id(f.out, "g_v", addr); cc_text(f.out, "),0,"); cc_number(f.out, bytes); cc_text(f.out, ");\n");
        }
        return;
    }
    if cc_kind(p, type_id) == TY_STRUCT {
        var field = p.types[type_id].first;
        while field >= 0 {
            let fn_n: const Node& = p.nodes[field];
            if (fn_n.flags & F_PAD) == 0 && fn_n.type_id >= 0 && type_holds_linear(p, fn_n.type_id) {
                let off = cc_field_offset(p, type_id, field);
                let ref = cc_ref_start(f);
                cc_text(f.out, "g_offset("); cc_id(f.out, "g_v", addr); cc_text(f.out, ","); cc_number(f.out, off); cc_text(f.out, ");\n");
                cc_emit_linear_empty(p, f, ref, fn_n.type_id);
            }
            field = fn_n.next;
        }
    }
}
recursive fn cc_builtin(p: Program&, f: CcBody&, node: i64, builtin: i64) -> i64 {
    let n: const Node& = p.nodes[node]; let args_start = f.work.len; var args_count = 0; var arg = n.first;
    while arg >= 0 { f.work.push(CcScratchWord { value: arg }); args_count++; arg = p.nodes[arg].next; }
    if builtin == 14 { return cc_default(p, f, n.type_id); }
    if builtin == 15 {
        let arg = f.work[args_start].value;
        // An explicit copy constructed into an array already has private
        // storage. Clone there so publication only updates the header.
        if f.receiver >= 0 && f.active_node == node && f.destinations[f.receiver].type_id == n.type_id &&
           cc_owner(p, n.type_id) && !cc_image_type(p, n.type_id) && !cc_self_run(p, n.type_id) {
            let value = cc_to(p, f, arg, n.type_id);
            if value < 0 { return -1; }
            let result = cc_result_temp(p, f, node, n.type_id);
            cc_store(p, f, cc_temporary_ref(f, result), value, n.type_id, -1, true);
            return result;
        }
        return cc_to(p, f, arg, n.type_id, true);
    }
    if builtin == 41 || builtin == 42 {
        let arg0 = f.work[args_start + 0].value;
        let a0_ty: i64 = p.nodes[arg0].type_id;
        let deref = !type_holds_linear(p, a0_ty) && cc_kind(p, a0_ty) == TY_REF;
        let place = if deref { cc_base_place(p, f, arg0) } else { cc_place_location(p, f, arg0) };
        if place.address < 0 { return -1; }
        if builtin == 41 {
            let old = cc_read(p, f, place, n.type_id, node);
            cc_emit_linear_empty(p, f, place.address, place.type_id);
            return old;
        }
        let arg1 = f.work[args_start + 1].value;
        let nv_ty = if cc_relative_cell(p, place.type_id) { n.type_id } else { place.type_id };
        let nv = cc_to(p, f, arg1, nv_ty, true);
        if nv < 0 { return -1; }
        let old = cc_read(p, f, place, n.type_id, node);
        cc_write(p, f, place, nv, node);
        return old;
    }
    if builtin == 0 || builtin == 1 || builtin == 2 {
        var output = -1; var start = 0; var builder = -1; var limited = -1;
        let raw = f.serial; f.serial++;
        // print owns a private, aligned buffer. Render directly into it. Only
        // caller-visible destinations need to publish each updated header.
        if builtin == 0 { cc_raw_array(f, "g_builder", raw); }
        else { cc_id(f.out, "GArray g_builder", raw); cc_text(f.out, ";\n"); }
        if builtin == 1 { output = cc_result_temp(p, f, node, n.type_id); builder = cc_temporary_ref(f, output); cc_text(f.out, "g_begin_builder("); cc_id(f.out, "g_v", builder); cc_text(f.out, ");\n"); }
        if builtin == 2 {
            let receiver = f.work[args_start].value; builder = cc_base(p, f, receiver); start = 1;
            var array: i64 = p.nodes[receiver].type_id; while cc_kind(p, array) == TY_REF { array = p.types[array].element; }
            if cc_kind(p, array) == TY_ARRAY && p.types[array].array_kind == A_LIMITED { limited = array; }
        }
        for i in start..args_count {
            let value = cc_render_value(p, f, f.work[args_start + i].value); if value < 0 { return -1; }
            if limited >= 0 { let slot = cc_region_slot(f, 1); cc_id(f.out, "g_builder", raw); cc_text(f.out, "=g_array("); cc_region_argument(f, slot); cc_text(f.out, ");\n"); }
            else if builtin != 0 {
                cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_builder", raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_v", builder); cc_text(f.out, "),sizeof(GArray));\n");
            }
            cc_id(f.out, "g_print_", cc_render_type(p, p.nodes[f.work[args_start + i].value].type_id)); cc_text(f.out, "(&"); cc_id(f.out, "g_builder", raw);
            cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
            if limited >= 0 {
                cc_text(f.out, "g_append_bytes("); cc_id(f.out, "g_v", builder); cc_text(f.out, ","); cc_array_args(p, f.out, limited, false);
                cc_text(f.out, ","); cc_id(f.out, "g_builder", raw); cc_text(f.out, ".data,"); cc_id(f.out, "g_builder", raw); cc_text(f.out, ".len);\n");
            } else if builtin != 0 {
                cc_text(f.out, "g_copy_bytes(g_address("); cc_id(f.out, "g_v", builder); cc_text(f.out, "),&"); cc_id(f.out, "g_builder", raw); cc_text(f.out, ",sizeof(GArray));g_header_changed("); cc_id(f.out, "g_v", builder); cc_text(f.out, ");\n");
            }
        }
        if builtin == 0 {
            cc_text(f.out, "flockfile(stdout);g_print_bytes(NULL,"); cc_id(f.out, "g_builder", raw); cc_text(f.out, ".data,");
            cc_id(f.out, "g_builder", raw); cc_text(f.out, ".len);g_print_text(NULL,\"\\n\");funlockfile(stdout);\n");
        }
        return output;
    }
    if builtin == 3 {
        let condition = cc_to(p, f, f.work[args_start + 0].value, TYPE_BOOL); cc_text(f.out, "if(!"); cc_id(f.out, "g_v", condition);
        cc_text(f.out, ")g_debug_fail("); cc_location(p, f, node); cc_text(f.out, ",\"assert failed\");\n"); return -1;
    }
    if builtin == 4 {
        let value = cc_render_value(p, f, f.work[args_start + 0].value); if value < 0 { return -1; } let message = f.serial; f.serial++;
        cc_raw_array(f, "g_message", message);
        cc_id(f.out, "g_print_", cc_render_type(p, p.nodes[f.work[args_start + 0].value].type_id)); cc_text(f.out, "(&"); cc_id(f.out, "g_message", message);
        cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ");g_abort_value("); cc_id(f.out, "g_message", message);
        cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n"); return -1;
    }
    if builtin == 5 { let value = cc_to(p, f, f.work[args_start + 0].value, TYPE_I32); cc_text(f.out, "g_exit("); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n"); return -1; }
    if builtin == 6 {
        let result = cc_temp(p, f, n.type_id); cc_set(f, result); cc_text(f.out, "gs_hardware_threads();\n"); return result;
    }
    if builtin >= 7 && builtin <= 13 { return cc_thread_builtin(p, f, node, builtin, args_start, args_count); }
    if builtin == 19 || builtin == 20 { cc_fail(p, node, "c: embed builtin must be folded by the source driver"); return -1; }
    if builtin == 18 { return cc_from_bytes(p, f, node, f.work[args_start].value); }
    if args_count == 0 { cc_fail(p, node, "c: builtin has no receiver"); return -1; }
    let receiver = f.work[args_start + 0].value; var type_id: i64 = p.nodes[receiver].type_id;
    if cc_kind(p, type_id) == TY_REF { type_id = p.types[type_id].element; }
    if builtin == 21 && p.nodes[receiver].kind == N_NAME && cc_direct_symbol(p, f, p.nodes[receiver].symbol) {
        let sym = p.nodes[receiver].symbol; let stype = p.symbols[sym].type_id;
        if cc_kind(p, stype) == TY_SLICE || cc_owner(p, stype) {
            let result = cc_val_start(p, f, n.type_id); cc_id(f.out, "g_s", sym); cc_text(f.out, ".len;\n"); return result;
        }
    }
    let base_place = cc_base_place(p, f, receiver); let base = base_place.address; let t: const Type& = p.types[type_id];
    if builtin == 24 || builtin == 25 {
        if cc_needs_clone(p, t.element, 0) && cc_helper_indirect(p, t.element) { f.fixed_alloc_used = true; }
    }
    if builtin == 16 || builtin == 17 { return cc_byte_builtin(p, f, node, builtin, args_start, args_count, base, type_id); }
    if cc_self_run(p, type_id) && builtin != 21 && builtin != 24 { cc_fail(p, node, "c: run builtin requires explicit committed-root adaptation"); return -1; }
    if builtin >= 38 { return cc_range_builtin(p, f, node, builtin, args_start, args_count, base, type_id); }
    if builtin == 21 || builtin == 22 {
        let result = cc_val_start(p, f, n.type_id);
        if builtin == 21 || t.array_kind == A_VAR {
            if base_place.nonnull { cc_text(f.out, "g_len_nn("); } else { cc_text(f.out, "g_len("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false);
        }
        else { cc_text(f.out, "g_cap("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, type_id)); cc_text(f.out, ","); cc_number(f.out, t.count); }
        cc_text(f.out, ");\n"); return result;
    }
    if builtin == 23 {
        let value = cc_base(p, f, f.work[args_start + 1].value); let result = cc_temp(p, f, n.type_id);
        let width = cc_frame_size(p, t.element);
        if args_count > 2 {
            let reason = f.work[args_start + 2].value;
            let length = cc_temp(p, f, TYPE_I64); cc_set(f, length);
            cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
            if width == 0 {
                cc_text(f.out, "if((uintptr_t)"); cc_id(f.out, "g_v", value); cc_text(f.out, "!=(uintptr_t)g_element(");
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1)||");
                cc_id(f.out, "g_v", length); cc_text(f.out, "==0)");
                cc_range_fail(p, f, node, reason, "slice not within this array");
                cc_set(f, result); cc_text(f.out, "0;\n"); return result;
            }
            cc_text(f.out, "{\nuint64_t g_off=(uint64_t)((uintptr_t)"); cc_id(f.out, "g_v", value);
            cc_text(f.out, "-(uintptr_t)g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1));\n");
            cc_text(f.out, "if(g_off%"); cc_number(f.out, width); cc_text(f.out, "||g_off/"); cc_number(f.out, width);
            cc_text(f.out, ">=(uint64_t)"); cc_id(f.out, "g_v", length); cc_text(f.out, ")");
            cc_range_fail(p, f, node, reason, "slice not within this array");
            cc_set(f, result); cc_text(f.out, "(int64_t)(g_off/"); cc_number(f.out, width); cc_text(f.out, ");\n}\n");
            return result;
        }
        cc_set(f, result);
        cc_text(f.out, "(int64_t)(((uintptr_t)"); cc_id(f.out, "g_v", value); cc_text(f.out, "-(uintptr_t)g_element("); cc_id(f.out, "g_v", base);
        cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",0,1))/"); cc_number(f.out, width); cc_text(f.out, ");\n"); return result;
    }
    if builtin >= 30 && builtin <= 35 { return cc_pool_builtin(p, f, node, builtin, args_start, base, type_id); }
    if (builtin == 24 || builtin == 25) && cc_size_class(p, t.element) == 1 {
        return cc_image_extend(p, f, node, builtin, base, type_id, f.work[args_start + 1].value);
    }
    if builtin == 24 {
        if cc_result_location(p, t.element) {
            var length: i64 = -1; let slot = cc_push_grow_slot(p, f, base, type_id, length);
            cc_construct_into(p, f, f.work[args_start + 1].value, t.element, slot);
            cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, "+1);\n"); return slot;
        }
        let value = cc_to(p, f, f.work[args_start + 1].value, t.element, true);
        if cc_relative_cell(p, t.element) {
            var length: i64 = -1; let cell = cc_push_grow_slot(p, f, base, type_id, length);
            cc_store(p, f, cell, value, t.element, node);
            cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, "+1);\n");
            return cc_convert(p, f, value, t.element, n.type_id, node);
        }
        if cc_simple_store(p, t.element) && cc_frame_size(p, t.element) > 0 && cc_kind(p, t.element) != TY_TUPLE {
            let result = cc_ref_start(f);
            if base_place.nonnull { cc_text(f.out, "g_push_slot_nn("); } else { cc_text(f.out, "g_push_slot("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ");\n");
            cc_id(f.out, "g_store_nn_", t.element); cc_text(f.out, "("); cc_id(f.out, "g_v", result); cc_text(f.out, ","); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
            if cc_kind(p, t.element) == TY_REF { return cc_convert(p, f, value, t.element, n.type_id, node); }
            if cc_kind(p, n.type_id) == TY_VOID { return -1; }
            return result;
        }
        let result = cc_val_start(p, f, n.type_id);
        if base_place.nonnull { cc_text(f.out, "g_push_nn("); } else { cc_text(f.out, "g_push("); }
        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ");\n");
        if cc_kind(p, t.element) == TY_REF { return cc_convert(p, f, value, t.element, n.type_id, node); } return result;
    }
    if builtin == 25 {
        let argument = f.work[args_start + 1].value; let literal: const Node& = p.nodes[argument]; let literal_type = literal.type_id;
        if (literal.kind == N_ARRAY || literal.kind == N_FILL) && cc_kind(p, literal_type) == TY_ARRAY && p.types[literal_type].array_kind == A_FIXED && cc_relative_fields(p, t.element) {
            let fill_mark = f.fills.len;
            if cc_relative_cell(p, t.element) { cc_freeze_fill(p, f, argument, literal_type); }
            let old = cc_temp(p, f, TYPE_I64); cc_set(f, old); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
            let count = p.types[literal_type].count;
            cc_text(f.out, "if("); cc_id(f.out, "g_v", old); cc_text(f.out, ">INT64_MAX-"); cc_number(f.out, count); cc_text(f.out, ")g_panic(\"array length overflow\");\ng_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", old); cc_text(f.out, "+"); cc_number(f.out, count); cc_text(f.out, ");\n");
            let target = cc_ref_temp(f); cc_set(f, target); cc_text(f.out, "g_slot("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", old); cc_text(f.out, ");\n");
            cc_construct_into(p, f, argument, literal_type, target); f.fills.resize(fill_mark);
            cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", old); cc_text(f.out, "+"); cc_number(f.out, count); cc_text(f.out, ");\n"); return -1;
        }
        let src_node = f.work[args_start + 1].value;
        // A constructed array can borrow the unused suffix of the receiver.
        // Its metadata stays local. A packed result sheds its prefix here.
        if (literal.kind == N_CALL || literal.kind == N_IF || literal.kind == N_BLOCK) &&
           cc_owner(p, type_id) && !cc_image_type(p, type_id) && !cc_self_run(p, type_id) &&
           cc_kind(p, literal_type) == TY_ARRAY && p.types[literal_type].element == t.element &&
           (cc_owner(p, literal_type) || cc_image_type(p, literal_type)) && !cc_self_run(p, literal_type) &&
           !cc_needs_clone(p, t.element, 0) && cc_frame_size(p, t.element) > 0 {
            let run = f.serial; f.serial++; let width = cc_frame_size(p, t.element);
            f.out.format("GArray g_v", run, "=g_append_begin(g_v", base, ",", width, ");\n");
            let destination = cc_ref_temp(f); var direct = -1;
            if cc_image_type(p, literal_type) {
                f.out.format("GImage g_run_image", run, "={g_v", run, ".data,g_v", run, ".data,g_v", run, ".region};\n",
                    "g_v", destination, "=g_ref(&g_run_image", run, ");\n");
            } else {
                direct = run;
                f.out.format("g_v", destination, "=g_ref(&g_v", run, ");\n");
            }
            cc_construct_into(p, f, src_node, literal_type, destination, 0, false, true, direct);
            if cc_image_type(p, literal_type) {
                f.out.format("g_v", run, ".len=g_len(g_ref(g_run_image", run, ".base),");
                cc_array_args(p, f.out, literal_type, false);
                f.out.format(");\ng_move_bytes(g_v", run, ".data,g_element(g_ref(g_run_image", run, ".base),");
                cc_array_args(p, f.out, literal_type);
                f.out.format(",0,1),(size_t)g_v", run, ".len*", width, ");\n");
            }
            f.out.format("g_append_finish(g_v", base, ",g_v", run, ",", width, ");\n"); return -1;
        }
        if !cc_needs_clone(p, t.element, 0) && cc_owner(p, type_id) && t.element == TYPE_U8 &&
           p.nodes[src_node].kind == N_STRING && cc_kind(p, p.nodes[src_node].type_id) == TY_SLICE {
            let tok = p.tokens[p.nodes[src_node].token];
            if tok.text_len > 0 {
                if base_place.nonnull { cc_text(f.out, "g_append_bytes_lit_nn("); } else { cc_text(f.out, "g_append_bytes_lit("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, type_id));
                cc_text(f.out, ","); cc_bytes(f.out, p.text[tok.text_start..tok.text_start + tok.text_len]);
                cc_text(f.out, ","); cc_number(f.out, tok.text_len); cc_text(f.out, ");\n");
            }
            return -1;
        }
        if !cc_needs_clone(p, t.element, 0) && cc_owner(p, type_id) && cc_frame_size(p, t.element) > 0 &&
           cc_kind(p, p.nodes[src_node].type_id) == TY_SLICE {
            let sval = cc_expr(p, f, src_node);
            if sval >= 0 {
                if base_place.nonnull { cc_text(f.out, "g_append_slice_nn("); } else { cc_text(f.out, "g_append_slice("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_number(f.out, cc_array_kind(p, type_id));
                cc_text(f.out, ","); cc_number(f.out, cc_frame_size(p, t.element)); cc_text(f.out, ","); cc_id(f.out, "g_v", sval); cc_text(f.out, ");\n");
            }
            return -1;
        }
        let src_place = cc_base_place(p, f, src_node); let source = src_place.address; var source_type: i64 = p.nodes[src_node].type_id;
        if cc_kind(p, source_type) == TY_REF { source_type = p.types[source_type].element; }
        if !cc_needs_clone(p, t.element, 0) {
            if base_place.nonnull && src_place.nonnull { cc_text(f.out, "g_append_fixed_nn("); } else { cc_text(f.out, "g_append_fixed("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id);
            cc_text(f.out, ","); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type, false);
            cc_text(f.out, ");\n"); return -1;
        }
        let count = cc_temp(p, f, TYPE_I64); cc_set(f, count); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type, false); cc_text(f.out, ");\n");
        let counter = f.serial; f.serial++;
        cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", count); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){\n");
        if cc_helper_indirect(p, t.element) { f.fixed_alloc_used = true; }
        let value = cc_temp(p, f, t.element); cc_set(f, value); cc_id(f.out, "g_clone_", t.element); cc_text(f.out, "("); cc_id(f.out, "g_load_", t.element); cc_text(f.out, "(g_element("); cc_id(f.out, "g_v", source); cc_text(f.out, ","); cc_array_args(p, f.out, source_type); cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, ",0)));\n");
        cc_text(f.out, "g_push("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ",&"); cc_id(f.out, "g_v", value); cc_text(f.out, ");}\n"); return -1;
    }
    if builtin >= 26 && builtin <= 29 {
        if builtin == 29 {
            if base_place.nonnull { cc_text(f.out, "g_set_len_nn("); } else { cc_text(f.out, "g_set_len("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ",0);\n");
            return -1;
        }
        var requested = -1; var fill = -1;
        if builtin == 27 || builtin == 28 {
            requested = cc_to(p, f, f.work[args_start + 1].value, TYPE_I64); if requested < 0 { return -1; }
        }
        if builtin == 28 {
            cc_text(f.out, "if("); cc_id(f.out, "g_v", requested); cc_text(f.out, "<0)g_panic_at(\"resize to a negative length\","); cc_location(p, f, node); cc_text(f.out, ");\n");
            if args_count >= 3 { fill = cc_to(p, f, f.work[args_start + 2].value, t.element, true); if fill < 0 { return -1; } }
        }
        let old = cc_val_start(p, f, TYPE_I64);
        if base_place.nonnull { cc_text(f.out, "g_len_nn("); } else { cc_text(f.out, "g_len("); }
        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ");\n");
        var length = cc_temp(p, f, TYPE_I64); var result = -1;
        if builtin == 26 {
            cc_text(f.out, "if(!"); cc_id(f.out, "g_v", old); cc_text(f.out, ")g_panic(\"pop on empty array\");\n");
            cc_set(f, length); cc_id(f.out, "g_v", old); cc_text(f.out, "-1;\n");
            if cc_helper_indirect(p, t.element) && cc_needs_clone(p, t.element, 0) { f.fixed_alloc_used = true; }
            result = cc_val_start(p, f, n.type_id); cc_id(f.out, "g_clone_", t.element); cc_text(f.out, "("); cc_id(f.out, "g_load_nn_", t.element);
            if base_place.nonnull { cc_text(f.out, "(g_element_unchecked_nn("); } else { cc_text(f.out, "(g_element_unchecked("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ")));\n");
        } else {
            if builtin == 27 {
                cc_text(f.out, "if("); cc_id(f.out, "g_v", requested); cc_text(f.out, "<0||"); cc_id(f.out, "g_v", requested); cc_text(f.out, ">");
                cc_id(f.out, "g_v", old); cc_text(f.out, ")g_panic_at(\"pop_n count negative or beyond the array's length\","); cc_location(p, f, node); cc_text(f.out, ");\n");
            }
            cc_set(f, length);
            if builtin == 27 { cc_id(f.out, "g_v", old); cc_text(f.out, "-"); } cc_id(f.out, "g_v", requested); cc_text(f.out, ";\n");
        }
        if builtin != 28 { cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, "<0)g_panic_at(\"resize to a negative length\","); cc_location(p, f, node); cc_text(f.out, ");\n"); }
        if builtin == 28 {
            cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
            if args_count >= 3 {
                let counter = f.serial; f.serial++;
                if base_place.nonnull { cc_text(f.out, "g_set_len_nn("); } else { cc_text(f.out, "g_set_len("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n");
                let ety = t.element;
                let ek = cc_kind(p, ety);
                let ew = cc_frame_size(p, ety);
                let fast_fill = !cc_needs_clone(p, ety, 0) && ek != TY_TUPLE && !cc_relative_cell(p, ety) && !cc_self_run(p, ety) && !cc_image_type(p, ety);
                if fast_fill {
                    if ew > 0 {
                        cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, ">"); cc_id(f.out, "g_v", old); cc_text(f.out, "){\n");
                        cc_id(f.out, "unsigned char *g_fp", counter);
                        if base_place.nonnull { cc_text(f.out, "=g_ptr(g_element_unchecked_nn("); } else { cc_text(f.out, "=g_ptr(g_element_unchecked("); }
                        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_v", old); cc_text(f.out, "));");
                        cc_id(f.out, "int64_t g_fc", counter); cc_text(f.out, "="); cc_id(f.out, "g_v", length); cc_text(f.out, "-"); cc_id(f.out, "g_v", old); cc_text(f.out, ";");
                        if ew == 1 && (ek == TY_INT || ek == TY_BOOL) && p.types[ety].storage == 0 {
                            cc_id(f.out, "g_fill_bytes(g_fp", counter); cc_text(f.out, ",(int)(unsigned char)"); cc_id(f.out, "g_v", fill);
                            cc_id(f.out, ",(size_t)g_fc", counter); cc_text(f.out, ");");
                        } else if ek == TY_INT && p.types[ety].storage == 0 {
                            cc_text(f.out, "if("); cc_id(f.out, "g_v", fill); cc_id(f.out, "==0)g_fill_bytes(g_fp", counter); cc_text(f.out, ",0,(size_t)g_fc"); cc_number(f.out, counter); cc_text(f.out, "*"); cc_number(f.out, ew); cc_text(f.out, ");");
                            if (p.types[ety].flags & TF_UNSIGNED) == 0 {
                                cc_text(f.out, "else if("); cc_id(f.out, "g_v", fill); cc_id(f.out, "==-1)g_fill_bytes(g_fp", counter); cc_text(f.out, ",0xff,(size_t)g_fc"); cc_number(f.out, counter); cc_text(f.out, "*"); cc_number(f.out, ew); cc_text(f.out, ");");
                            }
                            cc_id(f.out, "else for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_fc", counter); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++)g_copy_bytes(");
                            cc_id(f.out, "g_fp", counter); cc_text(f.out, "+(size_t)"); cc_id(f.out, "g_i", counter); cc_text(f.out, "*"); cc_number(f.out, ew);
                            cc_text(f.out, ",&"); cc_id(f.out, "g_v", fill); cc_text(f.out, ",sizeof("); cc_id(f.out, "g_v", fill); cc_text(f.out, "));");
                        } else {
                            cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "=0;"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_fc", counter); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++)g_copy_bytes(");
                            cc_id(f.out, "g_fp", counter); cc_text(f.out, "+(size_t)"); cc_id(f.out, "g_i", counter); cc_text(f.out, "*"); cc_number(f.out, ew);
                            cc_text(f.out, ",&"); cc_id(f.out, "g_v", fill); cc_text(f.out, ",sizeof("); cc_id(f.out, "g_v", fill); cc_text(f.out, "));");
                        }
                        cc_text(f.out, "}\n");
                    }
                    return result;
                }
                if cc_helper_indirect(p, t.element) && cc_needs_clone(p, t.element, 0) { f.fixed_alloc_used = true; }
                cc_id(f.out, "for(int64_t g_i", counter); cc_text(f.out, "="); cc_id(f.out, "g_v", old); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "<"); cc_id(f.out, "g_v", length); cc_text(f.out, ";"); cc_id(f.out, "g_i", counter); cc_text(f.out, "++){"); cc_id(f.out, "g_store_nn_", t.element);
                if base_place.nonnull { cc_text(f.out, "(g_element_unchecked_nn("); } else { cc_text(f.out, "(g_element_unchecked("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id); cc_text(f.out, ","); cc_id(f.out, "g_i", counter); cc_text(f.out, "),"); cc_id(f.out, "g_clone_", t.element); cc_text(f.out, "("); cc_id(f.out, "g_v", fill); cc_text(f.out, "));}\n");
                return result;
            }
            cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, ">"); cc_id(f.out, "g_v", old); cc_text(f.out, ")g_panic(\"resize growth requires fill\");\n");
        } else { cc_text(f.out, "if("); cc_id(f.out, "g_v", length); cc_text(f.out, ">"); cc_id(f.out, "g_v", old); cc_text(f.out, ")g_panic(\"pop count exceeds length\");\n"); }
        if base_place.nonnull { cc_text(f.out, "g_set_len_nn("); } else { cc_text(f.out, "g_set_len("); }
        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, type_id, false); cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ");\n"); return result;
    }
    cc_fail(p, node, "c: reusable slice/slot builtin requires pool runtime integration"); return -1;
}

recursive fn cc_match(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node]; var source_type: i64 = p.nodes[n.left].type_id;
    while cc_kind(p, source_type) == TY_REF { source_type = p.types[source_type].element; }
    var scrutinee = cc_base_place(p, f, n.left); var current: i64 = p.nodes[n.left].type_id;
    while cc_kind(p, current) == TY_REF && cc_kind(p, p.types[current].element) == TY_REF {
        current = p.types[current].element;
        let address = cc_read(p, f, scrutinee, current, node); let pointee = p.types[current].element;
        scrutinee = CcPlace { type_id: pointee, address: address };
        if cc_image_type(p, pointee) { scrutinee.form = CC_IMAGE; }
    }
    let place = scrutinee.address; let source = cc_read(p, f, scrutinee, source_type, node);
    var result = -1;
    if n.type_id >= 0 || !cc_diverges(p, node) { result = cc_result_temp(p, f, node, n.type_id); }
    let done = f.serial; f.serial++;
    let enum_match = cc_kind(p, source_type) == TY_ENUM;
    var arm = n.first;
    while arm >= 0 {
        let a: const Node& = p.nodes[arm]; let pattern: const Node& = p.nodes[a.left]; cc_text(f.out, "if(");
        if (pattern.flags & F_DEFAULT) != 0 { cc_text(f.out, "1"); }
        else {
            var item = pattern.first; var separator = false;
            while item >= 0 {
                if separator { cc_text(f.out, "||"); } cc_text(f.out, "("); let pat: const Node& = p.nodes[item];
                if enum_match {
                    cc_text(f.out, "g_read_length("); if !cc_image_type(p, source_type) { cc_text(f.out, "&"); } cc_id(f.out, "g_v", source); if cc_image_type(p, source_type) { cc_text(f.out, ".base"); } cc_text(f.out, ","); cc_number(f.out, p.types[source_type].length_storage); cc_text(f.out, ")=="); cc_number(f.out, pat.integer);
                } else if pat.kind == N_RANGE {
                    cc_id(f.out, "g_v", source); cc_text(f.out, ">="); cc_number(f.out, p.nodes[pat.left].integer); cc_text(f.out, "&&"); cc_id(f.out, "g_v", source);
                    if (pat.flags & F_INCLUSIVE) != 0 { cc_text(f.out, "<="); } else { cc_text(f.out, "<"); }
                    cc_number(f.out, p.nodes[pat.right].integer);
                } else { cc_id(f.out, "g_v", source); cc_text(f.out, "==UINT64_C("); cc_u64(f.out, pat.integer as! u64); cc_text(f.out, ")"); }
                cc_text(f.out, ")"); separator = true; item = pat.next;
            }
        }
        cc_text(f.out, "){\n");
        if pattern.left >= 0 {
            let binder: const Node& = p.nodes[pattern.left];
            if (binder.flags & F_REFERENCE) != 0 {
                cc_id(f.out, "g_s", binder.symbol); cc_text(f.out, "=g_offset("); cc_id(f.out, "g_v", place); cc_text(f.out, ","); cc_number(f.out, p.types[source_type].length_storage); cc_text(f.out, ");\n");
                if !cc_image_type(p, source_type) && cc_kind(p, binder.type_id) == TY_REF && cc_image_type(p, p.types[binder.type_id].element) {
                    let raw = f.serial; f.serial++;
                    cc_text(f.out, "{unsigned char *g_ib"); cc_number(f.out, raw); cc_text(f.out, ";memcpy(&g_ib"); cc_number(f.out, raw); cc_text(f.out, ",g_address("); cc_id(f.out, "g_s", binder.symbol); cc_text(f.out, ")+offsetof(GImage,base),sizeof g_ib"); cc_number(f.out, raw); cc_text(f.out, ");"); cc_id(f.out, "g_s", binder.symbol); cc_text(f.out, "=g_ref(g_ib"); cc_number(f.out, raw); cc_text(f.out, ");}\n");
                }
            } else if cc_image_type(p, source_type) {
                cc_id(f.out, "g_s", binder.symbol); cc_text(f.out, "="); cc_id(f.out, "g_load_", binder.type_id); cc_text(f.out, "(g_offset("); cc_id(f.out, "g_v", place); cc_text(f.out, ","); cc_number(f.out, p.types[source_type].length_storage); cc_text(f.out, "));\n");
            } else {
                cc_text(f.out, "memcpy(&"); cc_id(f.out, "g_s", binder.symbol); cc_text(f.out, ",((unsigned char*)&"); cc_id(f.out, "g_v", source); cc_text(f.out, ")+"); cc_number(f.out, p.types[source_type].length_storage); cc_text(f.out, ",sizeof("); cc_type(f.out, binder.type_id); cc_text(f.out, "));\n");
            }
        }
        if a.third >= 0 { let condition_guard = cc_to(p, f, a.third, TYPE_BOOL); cc_text(f.out, "if("); cc_id(f.out, "g_v", condition_guard); cc_text(f.out, "){\n"); }
        if result >= 0 && !cc_diverges(p, a.right) {
            let target = cc_temporary_ref(f, result); let body = cc_construct_into(p, f, a.right, n.type_id, target, cc_value_form(p, n.type_id), true, true);
            if body < 0 { cc_fail(p, a.right, "c: match arm result has no value"); }
        } else { cc_expr(p, f, a.right); }
        cc_id(f.out, "goto g_label", done); cc_text(f.out, ";\n"); if a.third >= 0 { cc_text(f.out, "}\n"); }
        cc_text(f.out, "}\n"); arm = a.next;
    }
    cc_text(f.out, "g_panic(\"non-exhaustive match\");\n"); cc_id(f.out, "g_label", done); cc_text(f.out, ":;\n"); return result;
}
recursive fn cc_expr(p: Program&, f: CcBody&, node: i64) -> i64 {
    if node < 0 { return -1; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_INTEGER || n.kind == N_BOOL || n.kind == N_NULL {
        let result = cc_val_start(p, f, n.type_id); if result < 0 { return -1; }
        if n.kind == N_NULL { cc_text(f.out, "0"); }
        else { cc_text(f.out, "("); cc_type(f.out, n.type_id); cc_text(f.out, ")UINT64_C("); cc_u64(f.out, n.integer as! u64); cc_text(f.out, ")"); }
        cc_text(f.out, ";\n"); return result;
    }
    if n.kind == N_FLOAT {
        let result = cc_val_start(p, f, n.type_id); let bits = n.integer as! u64;
        if (bits & 0x7fffffffffffffff) > 0x7ff0000000000000 { cc_text(f.out, "NAN"); }
        else if bits == 0x7ff0000000000000 { cc_text(f.out, "INFINITY"); }
        else {
            cc_text(f.out, "g_float_literal(UINT64_C("); cc_u64(f.out, bits); cc_text(f.out, "))");
        }
        cc_text(f.out, ";\n"); return result;
    }
    if n.kind == N_STRING {
        if cc_image_type(p, n.type_id) { return cc_image_array(p, f, node, n.type_id); }
        let result = cc_result_temp(p, f, node, n.type_id); let token = p.tokens[n.token];
        if cc_kind(p, n.type_id) == TY_SLICE {
            cc_set(f, result); cc_text(f.out, "(GSlice){g_ref((void*)"); cc_bytes(f.out, p.text[token.text_start..token.text_start + token.text_len]); cc_text(f.out, "),"); cc_number(f.out, token.text_len); cc_text(f.out, "};\n");
        } else if cc_kind(p, n.type_id) == TY_ARRAY {
            let base = cc_temporary_ref(f, result);
            if cc_owner(p, n.type_id) {
                cc_text(f.out, "g_reserve("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, n.type_id); cc_text(f.out, ","); cc_number(f.out, token.text_len); cc_text(f.out, ");\n");
            }
            if p.types[n.type_id].array_kind != A_FIXED {
                cc_text(f.out, "g_set_len("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, n.type_id, false); cc_text(f.out, ","); cc_number(f.out, token.text_len); cc_text(f.out, ");\n");
            }
            cc_text(f.out, "g_copy_bytes(g_address(g_element("); cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, n.type_id); cc_text(f.out, ",0,1)),"); cc_bytes(f.out, p.text[token.text_start..token.text_start + token.text_len]); cc_text(f.out, ","); cc_number(f.out, token.text_len); cc_text(f.out, ");\n");
        } else { cc_fail(p, node, "c: string literal has a non-byte-array destination"); }
        return result;
    }
    if n.kind == N_NAME {
        if n.symbol >= 0 && (p.symbols[n.symbol].flags & S_FUNCTION) != 0 { return cc_closure_value(p, f, node, p.symbols[n.symbol].node, n.type_id); }
        if cc_direct_symbol(p, f, n.symbol) && p.symbols[n.symbol].type_id == n.type_id {
            let result = cc_val_start(p, f, n.type_id); if result < 0 { return -1; }
            cc_id(f.out, "g_s", n.symbol); cc_text(f.out, ";\n");
            if (n.flags & F_LINEAR_MOVE) != 0 {
                let ref = cc_symbol_ref(p, f, n.symbol, node);
                cc_emit_linear_empty(p, f, ref, p.symbols[n.symbol].type_id);
            }
            return result;
        }
        let nn = n.symbol >= 0 && n.symbol < p.symbols.len && (p.symbols[n.symbol].owner == f.function || (p.symbols[n.symbol].flags & S_GLOBAL) != 0);
        let ref = cc_symbol_ref(p, f, n.symbol, node);
        let result = cc_read(p, f, CcPlace { type_id: cc_place_type(p, node), address: ref, nonnull: nn }, n.type_id, node);
        if (n.flags & F_LINEAR_MOVE) != 0 {
            cc_emit_linear_empty(p, f, ref, cc_place_type(p, node));
        }
        return result;
    }
    if n.kind == N_MEMBER && f.natural_members && n.left >= 0 && n.symbol >= 0 && n.symbol < p.nodes.len && p.nodes[n.symbol].kind == N_FIELD {
        let ftype = p.nodes[n.symbol].type_id;
        if ftype == n.type_id && !cc_indirect(p, ftype) && !cc_image_type(p, ftype) && !cc_self_run(p, ftype) &&
           !cc_relative_cell(p, ftype) && !cc_result_location(p, ftype) &&
           !(cc_kind(p, ftype) == TY_INT && p.types[ftype].storage != 0) {
            var sym: i64 = -1; var fidx: i64 = -1; var offset: i64 = -1;
            if cc_direct_struct_field(p, f, n, ftype, sym, fidx, offset) {
                if fidx >= 0 {
                    let result = cc_val_start(p, f, ftype);
                    cc_id(f.out, "g_s", sym); cc_id(f.out, ".f", fidx); cc_text(f.out, ";\n");
                    return result;
                }
                let result = f.serial; f.serial++;
                cc_type(f.out, ftype); cc_text(f.out, " "); cc_id(f.out, "g_v", result);
                cc_text(f.out, ";memcpy(&"); cc_id(f.out, "g_v", result); cc_text(f.out, ",(const unsigned char*)&");
                cc_id(f.out, "g_s", sym); if offset > 0 { cc_text(f.out, "+"); cc_number(f.out, offset); }
                cc_text(f.out, ",sizeof "); cc_id(f.out, "g_v", result); cc_text(f.out, ");\n");
                return result;
            }
            var btype: i64 = p.nodes[n.left].type_id;
            if cc_kind(p, btype) == TY_REF { btype = p.types[btype].element; }
            if cc_is_packed(f, btype) {
                let fidx = cc_field_index(f, n.symbol);
                if fidx >= 0 {
                    let base = cc_base_place(p, f, n.left);
                    if base.address < 0 { return -1; }
                    let result = cc_val_start(p, f, ftype);
                    cc_text(f.out, "((const "); cc_type(f.out, btype); cc_text(f.out, "*)");
                    if base.nonnull { cc_text(f.out, "g_ptr("); } else { cc_text(f.out, "g_address("); }
                    cc_id(f.out, "g_v", base.address); cc_text(f.out, "))->"); cc_id(f.out, "f", fidx); cc_text(f.out, ";\n");
                    return result;
                }
            }
        }
    }
    if n.kind == N_MEMBER || n.kind == N_INDEX { return cc_read(p, f, cc_place_location(p, f, node), n.type_id, node); }
    if n.kind == N_UNARY {
        if n.integer == T_BITAND {
            let stored = cc_place_type(p, n.left);
            if cc_relative_cell(p, stored) {
                let place = cc_place_location(p, f, n.left);
                if place.form == CC_IMAGE && place.image_end >= 0 { return cc_read(p, f, place, n.type_id, node); }
                let ref = place.address; let result = cc_temp(p, f, n.type_id); cc_set(f, result); cc_id(f.out, "g_load_", stored);
                cc_text(f.out, "("); cc_id(f.out, "g_v", ref); cc_text(f.out, ");\n"); return result;
            }
            if cc_kind(p, p.nodes[n.left].type_id) == TY_REF { return cc_expr(p, f, n.left); }
            return cc_reference_place(p, f, n.left);
        }
        if n.integer == T_MUL { return cc_read(p, f, cc_place_location(p, f, node), n.type_id, node); }
        let operand = cc_to(p, f, n.left, p.nodes[n.left].type_id); let result = cc_val_start(p, f, n.type_id);
        if n.integer == T_NOT { cc_text(f.out, "!"); }
        else if n.integer == T_BITNOT { cc_text(f.out, "~"); }
        else if n.integer == T_MINUS {
            if p.debug && cc_kind(p, n.type_id) == TY_INT && (p.types[n.type_id].flags & TF_UNSIGNED) == 0 {
                cc_text(f.out, "g_checked_neg("); cc_id(f.out, "g_v", operand); cc_text(f.out, ",");
                cc_number(f.out, p.types[n.type_id].count); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n"); return result;
            }
            if cc_kind(p, n.type_id) == TY_INT { cc_text(f.out, "("); cc_type(f.out, n.type_id); cc_text(f.out, ")(UINT64_C(0)-(uint64_t)"); cc_id(f.out, "g_v", operand); cc_text(f.out, ");\n"); return result; }
            cc_text(f.out, "-");
        } else { cc_fail(p, node, "c: unknown unary operator"); }
        cc_id(f.out, "g_v", operand); cc_text(f.out, ";\n"); return result;
    }
    if n.kind == N_RESULT {
        let mark = f.receiving.len;
        if f.receiver >= 0 && f.active_node == node {
            f.receiving.push(CcReceiving { ordinal: n.integer, destination: f.receiver, call: n.left });
        }
        let tuple = cc_expr(p, f, n.left);
        if tuple < 0 {
            f.receiving.resize(mark); if !cc_diverges(p, n.left) { cc_fail(p, n.left, "c: result producer has no natural values"); } return -1;
        }
        let result = cc_tuple_value(p, f, tuple, p.nodes[n.left].type_id, n.integer);
        f.receiving.resize(mark); return result;
    }
    if n.kind == N_BINARY { return cc_binary(p, f, node); }
    if n.kind == N_CAST { return cc_cast(p, f, node); }
    if n.kind == N_CALL { return cc_call(p, f, node); }
    if n.kind == N_BLOCK { return cc_block(p, f, node); }
    if n.kind == N_ARRAY || n.kind == N_FILL { return cc_array(p, f, node); }
    if n.kind == N_RECORD { return cc_record(p, f, node); }
    if n.kind == N_TUPLE {
        var target = -1;
        if f.receiver >= 0 && f.active_node == node && cc_queue_same(p, f.destinations[f.receiver].type_id, n.type_id) { target = f.destinations[f.receiver].header; f.active_node = -1; }
        return cc_values(p, f, n.first, n.type_id, target);
    }
    if n.kind == N_FUNCTION_VALUE { return cc_closure_value(p, f, node, node, n.type_id); }
    if n.kind == N_SLICE {
        let base_place = cc_base_place(p, f, n.left); let base = base_place.address; let base_nn = base_place.nonnull;
        var array: i64 = p.nodes[n.left].type_id;
        if cc_kind(p, array) == TY_REF { array = p.types[array].element; }
        let length = cc_temp(p, f, TYPE_I64); cc_set(f, length);
        if base_nn { cc_text(f.out, "g_len_nn("); } else { cc_text(f.out, "g_len("); }
        cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array, false); cc_text(f.out, ");\n");
        var low = cc_temp(p, f, TYPE_I64); var high = length;
        if n.right >= 0 { low = cc_to(p, f, n.right, TYPE_I64); }
        if n.third >= 0 { high = cc_to(p, f, n.third, TYPE_I64); }
        if (n.flags & F_FROM_END) != 0 { cc_set(f, low); cc_id(f.out, "g_v", length); cc_text(f.out, "-"); cc_id(f.out, "g_v", low); cc_text(f.out, ";\n"); }
        if (n.flags & F_TO_END) != 0 { cc_set(f, high); cc_id(f.out, "g_v", length); cc_text(f.out, "-"); cc_id(f.out, "g_v", high); cc_text(f.out, ";\n"); }
        if (n.flags & F_BOUNDS_PROVEN) == 0 {
            cc_text(f.out, "if("); cc_id(f.out, "g_v", low); cc_text(f.out, "<0||"); cc_id(f.out, "g_v", high); cc_text(f.out, "<"); cc_id(f.out, "g_v", low);
            if high != length { cc_text(f.out, "||"); cc_id(f.out, "g_v", high); cc_text(f.out, ">"); cc_id(f.out, "g_v", length); }
            cc_text(f.out, ")g_panic(\"slice bounds out of range\");\n");
        }
        let proven = (n.flags & F_BOUNDS_PROVEN) != 0;
        let sequential = cc_size_class(p, p.types[array].element) == 1;
        var view = -1;
        if proven && cc_owner(p, array) && !sequential {
            // g_view also supplies a non-null base for a never-grown array.
            view = cc_temp(p, f, n.type_id);
            cc_set(f, view); if base_nn { cc_text(f.out, "g_view_nn("); } else { cc_text(f.out, "g_view("); }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ");\n");
        }
        let result = cc_temp(p, f, n.type_id); cc_set(f, result); cc_text(f.out, "(GSlice){");
        if sequential {
            var slice_cursor = -1;
            if n.right >= 0 && (n.flags & F_FROM_END) == 0 && p.nodes[n.right].kind == N_NAME && p.nodes[n.right].symbol >= 0 {
                var si = f.slice_cursors.len;
                while si > 0 {
                    si--;
                    if f.slice_cursors[si].symbol == p.nodes[n.right].symbol { slice_cursor = f.slice_cursors[si].address; break; }
                }
            }
            if slice_cursor >= 0 {
                cc_id(f.out, "g_v", slice_cursor);
            } else {
                if base_nn { cc_text(f.out, "g_element_nn("); } else { cc_text(f.out, "g_element("); }
                cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array); cc_text(f.out, ",0,1)");
            }
        } else if view >= 0 {
            cc_id(f.out, "g_v", view); cc_text(f.out, ".base+(uintptr_t)"); cc_id(f.out, "g_v", low);
            cc_text(f.out, "*"); cc_number(f.out, cc_frame_size(p, p.types[array].element));
        } else {
            if proven { if base_nn { cc_text(f.out, "g_element_unchecked_nn("); } else { cc_text(f.out, "g_element_unchecked("); } }
            else { if base_nn { cc_text(f.out, "g_element_nn("); } else { cc_text(f.out, "g_element("); } }
            cc_id(f.out, "g_v", base); cc_text(f.out, ","); cc_array_args(p, f.out, array);
            cc_text(f.out, ","); cc_id(f.out, "g_v", low);
            if !proven { cc_text(f.out, ",1"); }
            cc_text(f.out, ")");
        }
        cc_text(f.out, ","); cc_id(f.out, "g_v", high); cc_text(f.out, "-"); cc_id(f.out, "g_v", low);
        cc_text(f.out, "};\n"); return result;
    }
    if n.kind == N_IF {
        let condition = cc_truth(p, f, n.left); var result = -1;
        if n.type_id >= 0 || !cc_diverges(p, node) { result = cc_result_temp(p, f, node, n.type_id); }
        cc_text(f.out, "if("); cc_id(f.out, "g_v", condition); cc_text(f.out, "){\n");
        if result >= 0 {
            cc_branch_result(p, f, n.right, n.type_id, result, false);
        }
        else { cc_expr(p, f, n.right); } cc_text(f.out, "}else{\n");
        if n.third >= 0 {
            if result >= 0 {
                cc_branch_result(p, f, n.third, n.type_id, result, false);
            }
            else { cc_expr(p, f, n.third); }
        }
        cc_text(f.out, "}\n"); return result;
    }
    if n.kind == N_LOOP || n.kind == N_FOR || n.kind == N_WHILE { return cc_loop(p, f, node); }
    if n.kind == N_MATCH { return cc_match(p, f, node); }
    if n.kind == N_RETURN { cc_return(p, f, node); return -1; }
    if n.kind == N_YIELD { return cc_coro_yield(p, f, node); }
    if n.kind == N_BREAK || n.kind == N_CONTINUE {
        var index = f.exits.len - 1;
        while index >= 0 && (n.symbol >= 0 && f.exits[index].node != n.symbol ||
              n.kind == N_CONTINUE && f.exits[index].again < 0) { index--; }
        if index < 0 { cc_fail(p, node, "c: jump has no enclosing loop or early block"); return -1; }
        let exit = f.exits[index];
        if f.self_build_depth > exit.self_build_depth { cc_fail(p, node, "c: exit during self-image construction requires partial-destination handling"); return -1; }
        if n.left >= 0 && exit.result >= 0 {
            var value = -1;
            let destination = cc_temporary_ref(f, exit.result);
            // A break that can be left while its value is built, as a return
            // inlined into its target's body is, builds behind what that
            // block's destination holds (§7.3 Exits).
            let staged = cc_exit_staged(p, exit.type_id, n.left) && cc_values_leave(p, n.left);
            if staged { value = cc_staged_values(p, f, n.left, exit.type_id, destination); }
            else if cc_kind(p, exit.type_id) == TY_TUPLE && p.nodes[n.left].next >= 0 { value = cc_values(p, f, n.left, exit.type_id, destination); }
            else { value = cc_construct_into(p, f, n.left, exit.type_id, destination, 0, false, true); }
        } else if n.left >= 0 { cc_values(p, f, n.left, TYPE_VOID); }
        // A jump out of a staged value drops its notes.
        if f.stages.len > 0 { cc_stage_leave(p, f, index); }
        var keep_ref = -1;
        if f.abandons.len > exit.abandons && n.kind == N_BREAK && n.left >= 0 && exit.result >= 0 && cc_region_width(p, exit.type_id) > 0 {
            keep_ref = cc_temporary_ref(f, exit.result);
        }
        cc_emit_exit_cleanup(p, f, exit.abandons, exit.defers, keep_ref, exit.type_id, false);
        var label = exit.done; var mark = exit.regions; if n.kind == N_CONTINUE { label = exit.again; mark = exit.again_regions; }
        cc_restore(f, mark);
        if exit.publications >= 0 && f.pub_stack.len > exit.publications {
            cc_text(f.out, "g_publication_top="); cc_id(f.out, "g_saved_publications", f.pub_stack[exit.publications].value); cc_text(f.out, ";\n");
        }
        cc_id(f.out, "goto g_label", label); cc_text(f.out, ";\n"); return -1;
    }
    if n.kind == N_VARIABLE { cc_variable(p, f, node); return -1; }
    if n.kind == N_ASSIGN { cc_assignment(p, f, node); return -1; }
    if n.kind == N_FUNCTION || n.kind == N_EMPTY { return -1; }
    // cc_block registers a defer; its body is emitted at the block's exits.
    if n.kind == N_DEFER { cc_fail(p, node, "c: defer statement outside an emitted block"); return -1; }
    if n.kind == N_EXPR_STMT { cc_expr(p, f, n.left); return -1; }
    cc_fail(p, node, "c: checked syntax has no native lowering"); return -1;
}

fn cc_param_symbol(p: Program&, function: i64, index: i64) -> i64 {
    var param = p.nodes[function].first; var at = 0;
    while param >= 0 { if at == index { return p.nodes[param].symbol; } at++; param = p.nodes[param].next; } return -1;
}
fn cc_param(p: Program&, out: u8[>..]&, function: i64, index: i64) { cc_id(out, "g_s", cc_param_symbol(p, function, index)); }
// Returns 1 for `gs_*` -> `g_*` runtime/OS/bits adapters in native/storage.h,
// 2 for `gs_<libm>` -> `<libm>`, and 0 for foreign C symbols.
fn cc_builtin_extern_kind(name: const u8[:]) -> i64 {
    if name.len <= 3 || !same_bytes(name[0..3], "gs_") { return 0; }
    let tail = name[3..];
    for s in ["os_read_file_range", "find_any", "find_pair", "mul_add", "mul_addf",
              "f64_digits", "os_read_stdin_max", "os_random_bytes",
              "rotl32", "rotr32", "rotl64", "rotr64", "byte_swap16", "byte_swap32", "byte_swap64",
              "f32_from_bits", "f64_from_bits", "f32_to_bits", "f64_to_bits",
              "os_read_file", "os_list_dir", "os_getenv",
              "os_write_file", "os_append_file", "os_write_file_atomic",
              "os_file_exists", "os_is_dir", "os_remove_file", "os_remove_dir", "os_make_dir",
              "os_rename_file", "os_realpath", "os_read_line", "os_read_stdin", "os_resource_dir",
              "os_write_stdout", "os_write_stderr", "os_flush_stdout",
              "os_arg_count", "os_arg", "os_time_ns", "os_clock_ns", "os_sleep_ms",
              "os_random_u64", "trim_memory", "clz", "ctz", "popcount",
              "mul_hi", "mul_wide", "add_carry", "sub_borrow"] {
        if same_bytes(tail, s) { return 1; }
    }
    for m in ["sqrt", "sqrtf", "sin", "sinf", "cos", "cosf", "tan", "tanf",
              "asin", "asinf", "acos", "acosf", "atan", "atanf", "atan2", "atan2f",
              "exp", "expf", "log", "logf", "log2", "log2f", "log10", "log10f", "pow", "powf",
              "hypot", "hypotf", "cbrt", "cbrtf", "exp2", "exp2f", "expm1", "expm1f",
              "log1p", "log1pf", "sinh", "sinhf", "cosh", "coshf", "tanh", "tanhf"] {
        if same_bytes(tail, m) { return 2; }
    }
    return 0;
}
fn cc_dynamic(p: Program&, function: i64) -> bool {
    let n: const Node& = p.nodes[function];
    return (n.flags & F_EXTERN) != 0 && n.aux >= 0 && n.aux < p.tokens.len && p.tokens[n.aux].kind == T_STRLIT;
}
// Resolve each reachable library once, before global initializers. One slot
// per declaration lets different signatures share the same foreign symbol.
fn cc_bind_libraries(p: Program&, out: u8[>..]&, functions: const i32[:]) {
    var libraries: i64[>..] = [];
    var bindings: u8[>..] = [];
    var count = 0;
    for id in functions {
        if !cc_dynamic(p, id) { continue; }
        let token = p.nodes[id].aux;
        var index = 0;
        while index < libraries.len && !same_bytes(token_text(p, libraries[index]), token_text(p, token)) { index++; }
        if index == libraries.len { libraries.push(token); }
        out.format("extern void *g_dlsym_", id, ";\n");
        bindings.format("{", index, ","); cc_bytes(bindings, external_name(p, id));
        bindings.format(",&g_dlsym_", id, "},\n");
        count++;
    }
    out.append("static const gs_dllib libraries[]={\n");
    for token in libraries { let t = p.tokens[token]; out.append("{"); cc_bytes(out, p.text[t.text_start..t.text_start + t.text_len]); out.append(",NULL,NULL,NULL},\n"); }
    out.append("};\nstatic const gs_dlbind bindings[]={\n"); out.append(bindings);
    out.format("};\ngs_dl_bind(libraries,", libraries.len, ",bindings,", count, ");\n");
}
fn cc_is_direct_foreign(p: Program&, function: i64, exports: const i32[:]) -> bool {
    let n: const Node& = p.nodes[function];
    if (n.flags & (F_EXTERN | F_LOCATED)) != F_EXTERN { return false; }
    if cc_dynamic(p, function) { return false; }
    let name = external_name(p, function);
    if cc_builtin_extern_kind(name) != 0 { return false; }
    for id in exports {
        if id != function && same_bytes(name, external_name(p, id)) { return false; }
    }
    return true;
}
fn cc_emit_foreign_params(p: Program&, out: u8[>..]&, function: i64) {
    var param = p.nodes[function].first; var index = 0;
    while param >= 0 {
        if index > 0 { cc_text(out, ","); }
        let type_id = p.nodes[param].type_id;
        if cc_kind(p, type_id) == TY_REF {
            let element = p.types[type_id].element;
            if cc_owner(p, element) { cc_text(out, "GForeignBuilder"); }
            else { cc_text(out, "void*"); }
        } else if cc_kind(p, type_id) == TY_SLICE { cc_text(out, "GForeignSlice"); }
        else { cc_type(out, type_id); }
        param = p.nodes[param].next; index++;
    }
    if index == 0 { cc_text(out, "void"); }
}
fn cc_emit_direct_foreign_decl(p: Program&, out: u8[>..]&, function: i64, exports: const i32[:]) {
    if cc_dynamic(p, function) {
        out.format("G_FN void *g_dlsym_", function, ";\n");
        return;
    }
    if !cc_is_direct_foreign(p, function, exports) { return; }
    let result_type = cc_function_result(p, function);
    let name = external_name(p, function);
    var identifier = name.len > 0;
    for ch, i in name {
        if !(ch == '_' || ch >= 'a' && ch <= 'z' || ch >= 'A' && ch <= 'Z' || i > 0 && ch >= '0' && ch <= '9') { identifier = false; }
    }
    if identifier {
        cc_text(out, "#ifdef GOOSE_C_HEADERS\n#define "); cc_id(out, "g_ext_", function);
        cc_text(out, " "); cc_text(out, name); cc_text(out, "\n#endif\n");
    }
    cc_text(out, "extern ");
    if cc_kind(p, result_type) == TY_REF { cc_text(out, "void*"); } else { cc_type(out, result_type); }
    cc_id(out, " g_ext_", function); cc_text(out, "(");
    cc_emit_foreign_params(p, out, function);
    cc_text(out, ") __asm__(G_ASM_SYM("); cc_bytes(out, name); cc_text(out, "));\n");
}
fn cc_emit_extern(p: Program&, out: u8[>..]&, function: i64, needs_env: const bool[:], exports: const i32[:]) {
    let name = external_name(p, function); let result_type = cc_function_result(p, function);
    let value = cc_kind(p, result_type) != TY_VOID;
    for id in exports {
        if id == function { continue; }
        if !same_bytes(name, external_name(p, id)) { continue; }
        if value && !cc_result_indirect(p, result_type) { cc_text(out, "return "); }
        cc_id(out, "g_fn", id);
        var has_arg = false;
        cc_text(out, "(");
        var param = p.nodes[function].first; var index = 0;
        while param >= 0 {
            if has_arg { cc_text(out, ","); }
            if cc_indirect(p, p.nodes[param].type_id) { cc_text(out, "&"); }
            cc_param(p, out, function, index);
            if cc_kind(p, p.nodes[param].type_id) == TY_SLICE { cc_text(out, ".base,"); cc_param(p, out, function, index); cc_text(out, ".len"); }
            has_arg = true; index++; param = p.nodes[param].next;
        }
        if needs_env[id] { if has_arg { cc_text(out, ","); } cc_text(out, "NULL"); has_arg = true; }
        if cc_receives(p, result_type) { if has_arg { cc_text(out, ","); } cc_text(out, "g_into"); has_arg = true; }
        cc_text(out, ");\n"); if cc_tuple_channels(p, result_type) { cc_text(out, "return;\n"); } return;
    }
    let located_ext = (p.nodes[function].flags & F_LOCATED) != 0;
    let bkind = if located_ext { 1 } else if cc_dynamic(p, function) { 0 } else { cc_builtin_extern_kind(name) };
    if bkind == 0 {
        var arg = p.nodes[function].first; var ordinal = 0;
        while arg >= 0 {
            let ty = p.nodes[arg].type_id;
            if cc_kind(p, ty) == TY_REF && cc_owner(p, p.types[ty].element) {
                out.format("GForeignBuilder g_builder", ordinal, " __attribute__((cleanup(g_foreign_commit)))=g_foreign_builder(");
                cc_param(p, out, function, ordinal);
                out.format(",", cc_frame_size(p, p.types[p.types[ty].element].element), ");\n");
            }
            ordinal++; arg = p.nodes[arg].next;
        }
    }
    if value && cc_tuple_channels(p, result_type) { cc_text(out, "g_foreign="); }
    else if value { if cc_indirect(p, result_type) { cc_text(out, "*g_into="); } else { cc_text(out, "return "); } }
    if bkind != 0 {
        if bkind == 1 { cc_text(out, "g_"); }
        cc_text(out, name[3..]); cc_text(out, "(");
        var param = p.nodes[function].first; var index = 0;
        while param >= 0 {
            if index > 0 { cc_text(out, ","); }
            cc_param(p, out, function, index); index++; param = p.nodes[param].next;
        }
        if located_ext { if index > 0 { cc_text(out, ","); } cc_text(out, "g_at"); }
        cc_text(out, ");\n"); return;
    }
    // Foreign C signatures use raw pointers and raw pointer/length slices.
    // Plain `extern fn` (without a library string) binds directly to a C symbol
    // so static/host objects link without -rdynamic; `extern "lib" { ... }`
    // uses a pointer resolved at startup.
    if value && !cc_tuple_channels(p, result_type) && cc_kind(p, result_type) != TY_TUPLE { cc_text(out, "("); cc_type(out, result_type); cc_text(out, ")"); }
    if !cc_dynamic(p, function) {
        cc_id(out, "g_ext_", function); cc_text(out, "(");
    } else {
        cc_text(out, "((");
        if cc_kind(p, result_type) == TY_REF { cc_text(out, "void*"); }
        else { cc_type(out, result_type); }
        cc_text(out, " (*) (");
        cc_emit_foreign_params(p, out, function);
        out.format("))g_dlsym_", function, ")(");
    }
    var param = p.nodes[function].first; var index = 0;
    while param >= 0 {
        if index > 0 { cc_text(out, ","); }
        let kind = cc_kind(p, p.nodes[param].type_id);
        if kind == TY_REF && cc_owner(p, p.types[p.nodes[param].type_id].element) { cc_id(out, "g_builder", index); }
        else if kind == TY_REF { cc_text(out, "g_address("); cc_param(p, out, function, index); cc_text(out, ")"); }
        else if kind == TY_SLICE { cc_text(out, "g_foreign_slice("); cc_param(p, out, function, index); cc_text(out, ")"); }
        else { cc_param(p, out, function, index); }
        index++; param = p.nodes[param].next;
    }
    cc_text(out, ");\n");
    if cc_kind(p, result_type) == TY_REF || cc_kind(p, result_type) == TY_SLICE {
        cc_fail(p, function, "c: foreign reference return requires explicit ownership adaptation");
    }
}
fn cc_emit_signature(p: Program&, out: u8[>..]&, function: i64, needs_env: const bool[:]) {
    cc_id(out, "G_L", function); cc_text(out, " "); cc_native_return(p, out, cc_function_result(p, function)); cc_id(out, " g_fn", function);
    var has_arg = false;
    cc_text(out, "(");
    var param = p.nodes[function].first;
    while param >= 0 {
        if has_arg { cc_text(out, ","); }
        if cc_kind(p, p.nodes[param].type_id) == TY_SLICE {
            out.format("GRef g_parameter_", p.nodes[param].symbol, "_base,int64_t g_parameter_", p.nodes[param].symbol, "_len");
            has_arg = true; param = p.nodes[param].next; continue;
        }
        cc_type(out, p.nodes[param].type_id);
        if cc_indirect(p, p.nodes[param].type_id) { cc_text(out, " *"); cc_id(out, "g_parameter_", p.nodes[param].symbol); }
        else if cc_relative_cell(p, p.nodes[param].type_id) { cc_text(out, " "); cc_id(out, "g_parameter_", p.nodes[param].symbol); }
        else { cc_text(out, " "); cc_id(out, "g_s", p.nodes[param].symbol); }
        if cc_flat_image_reference(p, p.nodes[param].type_id) { cc_text(out, ",GRef "); cc_id(out, "g_image_owner_", p.nodes[param].symbol); }
        if cc_run_reference(p, p.nodes[param].type_id) { cc_text(out, ",GRunRoot *"); cc_id(out, "g_run_owner_", p.nodes[param].symbol); }
        has_arg = true;
        param = p.nodes[param].next;
    }
    let result = cc_function_result(p, function);
    has_arg = cc_extra_results(p, out, result, has_arg, true);
    if needs_env[function] { if has_arg { cc_text(out, ","); } cc_text(out, "GClosure *g_env"); has_arg = true; }
    if cc_receives(p, result) {
        if has_arg { cc_text(out, ","); }
        if cc_tuple_channels(p, result) { cc_text(out, "GRef *g_into"); } else { cc_type(out, result); cc_text(out, " *g_into"); }
        has_arg = true;
    }
    if (p.nodes[function].flags & F_LOCATED) != 0 {
        if has_arg { cc_text(out, ","); }
        cc_text(out, "const GLoc *g_at");
        has_arg = true;
    }
    if !has_arg { cc_text(out, "void"); }
    cc_text(out, ")");
}
fn cc_parameter_aliases(p: Program&, out: u8[>..]&, function: i64, end: bool = false) {
    var param = p.nodes[function].first;
    while param >= 0 {
        let n: const Node& = p.nodes[param];
        if cc_kind(p, n.type_id) == TY_SLICE && !end {
            out.format("GSlice g_s", n.symbol, "={g_parameter_", n.symbol, "_base,g_parameter_", n.symbol, "_len};\n");
        }
        if cc_run_reference(p, n.type_id) && !end {
            cc_text(out, "if(g_ref("); cc_id(out, "g_run_owner_", n.symbol); cc_text(out, ")!="); cc_id(out, "g_s", n.symbol); cc_text(out, ")g_panic(\"run argument owner mismatch\");\ng_run_check("); cc_id(out, "g_run_owner_", n.symbol); cc_text(out, ","); cc_id(out, "g_self_skip_", p.types[p.types[n.type_id].element].element); cc_text(out, ");\n");
        }
        if cc_flat_image_reference(p, n.type_id) && !end {
            cc_text(out, "if(((GImage*)g_address("); cc_id(out, "g_image_owner_", n.symbol); cc_text(out, "))->base!=g_address("); cc_id(out, "g_s", n.symbol); cc_text(out, "))g_panic(\"image reference owner mismatch\");\n");
            cc_text(out, "(void)g_image_span(*(GImage*)g_address("); cc_id(out, "g_image_owner_", n.symbol); cc_text(out, "));\n");
        }
        if cc_indirect(p, n.type_id) {
            if end { cc_undef(out, "g_s", n.symbol); }
            else { cc_text(out, "#define "); cc_id(out, "g_s", n.symbol); cc_text(out, " (*"); cc_id(out, "g_parameter_", n.symbol); cc_text(out, ")\n"); }
        } else if cc_relative_cell(p, n.type_id) && !end {
            cc_storage_type(p, out, n.type_id); cc_text(out, " "); cc_id(out, "g_s", n.symbol); cc_text(out, "={0};\ng_relative_store(g_ref(&"); cc_id(out, "g_s", n.symbol);
            cc_text(out, "),"); cc_id(out, "g_parameter_", n.symbol); cc_text(out, ","); cc_number(out, p.types[n.type_id].length_storage); cc_text(out, ",");
            if (p.types[n.type_id].flags & TF_OPTIONAL) != 0 { cc_text(out, "1"); } else { cc_text(out, "0"); }
            cc_text(out, ","); cc_relative_origin(p, out, n.type_id); cc_text(out, ","); cc_location_in(p, out, param, (p.nodes[function].flags & F_LOCATED) != 0); cc_text(out, ");\n");
        }
        param = n.next;
    }
}
fn cc_local_initialized(p: Program&, f: CcBody&, id: i64) -> bool {
    let symbol: const Symbol& = p.symbols[id];
    if symbol.owner != f.function || (p.nodes[f.function].flags & F_NONLOCAL) != 0 { return false; }
    if (symbol.flags & (S_GLOBAL | S_PARAMETER | S_CAPTURE | S_FUNCTION | S_TYPE | S_EXTERN | S_BUILTIN)) != 0 { return false; }
    if symbol.node < 0 || symbol.node >= p.nodes.len { return false; }
    let declaration: const Node& = p.nodes[symbol.node];
    if declaration.kind != N_VARIABLE || declaration.symbol != id || declaration.first >= 0 || declaration.right < 0 { return false; }
    if declaration.right >= p.nodes.len { return false; }
    if p.nodes[declaration.right].next >= 0 || p.nodes[declaration.right].type_id <= TYPE_VOID { return false; }
    let type_id = symbol.type_id;
    if !cc_emit_concrete(p, type_id) || cc_kind(p, type_id) != TY_STRUCT { return false; }
    if cc_indirect(p, type_id) || cc_result_location(p, type_id) || cc_image_type(p, type_id) { return false; }
    if cc_region_width(p, type_id) > 0 || cc_needs_clone(p, type_id, 0) { return false; }
    for receiving in f.receiving { if receiving.symbol == id { return false; } }
    if symbol.scope >= 0 { return true; }
    var work: i64[>..] = [];
    var needs_proof = false;
    return !life_may_reach_local_with(p, declaration.right, id, work, needs_proof) && !needs_proof;
}
fn cc_compiler_parallel_used(p: Program&) -> bool {
    for s in p.symbols {
        if (s.flags & S_GLOBAL) == 0 || s.name_token < 0 || s.name_token >= p.tokens.len { continue; }
        let t: const Token& = p.tokens[s.name_token];
        if t.end - t.start == 27 && same_bytes(p.text[t.start..t.end], "GP_COMPILER_PARALLEL_MARKER") { return true; }
    }
    return false;
}
fn cc_parallel_builtin_kind(p: Program&, function: i64, needs_env: const bool[:]) -> i64 {
    let n: const Node& = p.nodes[function];
    if n.kind != N_FUNCTION || n.symbol < 0 || needs_env[function] { return 0; }
    if (n.flags & (F_EXTERN | F_EXPORT | F_LOCATED | F_NONLOCAL)) != 0 { return 0; }
    let tok = p.symbols[n.symbol].name_token;
    if tok < 0 || tok >= p.tokens.len { return 0; }
    let name = token_text(p, tok);
    let result = cc_function_result(p, function);
    if n.first < 0 {
        if same_bytes(name, "gp_native_available") && cc_kind(p, result) == TY_BOOL { return 1; }
        if same_bytes(name, "gp_editor_tool") && result == TYPE_I64 { return 5; }
        if same_bytes(name, "gp_default_jobs") && cc_kind(p, result) == TY_INT && p.types[result].count == 64 && (p.types[result].flags & TF_UNSIGNED) == 0 { return 2; }
        if same_bytes(name, "gp_barrier") && cc_kind(p, result) == TY_VOID { return 3; }
        if same_bytes(name, "gp_watch_daemon_check") && result == TYPE_BOOL { return 11; }
        if same_bytes(name, "gp_overlap_copied") && cc_kind(p, result) == TY_VOID { return 16; }
        if same_bytes(name, "gp_overlap_wait") && result == TYPE_BOOL { return 17; }
        if same_bytes(name, "gp_overlap_drop_stashed") && cc_kind(p, result) == TY_VOID { return 21; }
        if same_bytes(name, "gp_overlap_wait_copied") && cc_kind(p, result) == TY_VOID { return 23; }
        if same_bytes(name, "gp_pool_wait") && cc_kind(p, result) == TY_VOID { return 28; }
        if same_bytes(name, "gp_pool_wake") && cc_kind(p, result) == TY_VOID { return 29; }
        if same_bytes(name, "gp_pool_fence") && cc_kind(p, result) == TY_VOID { return 30; }
        if same_bytes(name, "gp_pool_read_fence") && cc_kind(p, result) == TY_VOID { return 31; }
        return 0;
    }
    if result == TYPE_I64 && p.nodes[n.first].next < 0 && p.nodes[n.first].type_id == TYPE_I64 && same_bytes(name, "gp_spmd_claim") {
        return 22;
    }
    if cc_kind(p, result) == TY_VOID && p.nodes[n.first].next < 0 && p.nodes[n.first].type_id == TYPE_I64 {
        if same_bytes(name, "gp_pool_lock") { return 26; }
        if same_bytes(name, "gp_pool_unlock") { return 27; }
    }
    if result == TYPE_I64 && p.nodes[n.first].next < 0 && same_bytes(name, "gp_file_size") {
        let a = p.nodes[n.first].type_id;
        if cc_kind(p, a) == TY_SLICE && p.types[a].element == TYPE_U8 { return 24; }
    }
    if result == TYPE_BOOL && p.nodes[n.first].next < 0 {
        let a = p.nodes[n.first].type_id;
        if same_bytes(name, "gp_overlap_stash_bytes") && cc_kind(p, a) == TY_SLICE && p.types[a].element == TYPE_U8 { return 18; }
        if same_bytes(name, "gp_overlap_write_stashed") && cc_kind(p, a) == TY_SLICE && p.types[a].element == TYPE_U8 { return 19; }
        if same_bytes(name, "gp_overlap_take_stashed") && cc_kind(p, a) == TY_REF && !cc_relative_cell(p, a) && !cc_flat_image_reference(p, a) && !cc_run_reference(p, a) {
            let arr_ty = p.types[a].element;
            if cc_kind(p, arr_ty) == TY_ARRAY && p.types[arr_ty].array_kind == A_GROW && p.types[arr_ty].element == TYPE_U8 { return 20; }
        }
    }
    if result == TYPE_BOOL && same_bytes(name, "gp_watch_output_matches") {
        let a = p.nodes[n.first].type_id;
        if p.nodes[n.first].next < 0 && cc_kind(p, a) == TY_SLICE && p.types[a].element == TYPE_U8 { return 12; }
    }
    if result == TYPE_I64 && same_bytes(name, "gp_daemon_client") {
        var arg = n.first;
        var ok = true;
        for ai in 0..3 {
            if arg < 0 { ok = false; break; }
            let ty = p.nodes[arg].type_id;
            if ai == 0 { if ty != TYPE_I64 { ok = false; break; } }
            else if cc_kind(p, ty) != TY_SLICE || p.types[ty].element != TYPE_U8 { ok = false; break; }
            arg = p.nodes[arg].next;
        }
        if ok && arg < 0 { return 13; }
    }
    if result == TYPE_I64 && same_bytes(name, "gp_daemon_serve_next") {
        var arg = n.first;
        var ok = true;
        for ai in 0..5 {
            if arg < 0 { ok = false; break; }
            let ty = p.nodes[arg].type_id;
            if ai == 0 { if cc_kind(p, ty) != TY_SLICE || p.types[ty].element != TYPE_U8 { ok = false; break; } }
            else if ai == 1 { if ty != TYPE_I64 { ok = false; break; } }
            else {
                if cc_kind(p, ty) != TY_REF || cc_relative_cell(p, ty) || cc_flat_image_reference(p, ty) || cc_run_reference(p, ty) { ok = false; break; }
                let arr_ty = p.types[ty].element;
                if cc_kind(p, arr_ty) != TY_ARRAY || p.types[arr_ty].array_kind != A_GROW || p.types[arr_ty].element != TYPE_U8 { ok = false; break; }
            }
            arg = p.nodes[arg].next;
        }
        if ok && arg < 0 { return 14; }
    }
    if cc_kind(p, result) == TY_VOID && same_bytes(name, "gp_daemon_serve_finish") {
        if p.nodes[n.first].next < 0 && p.nodes[n.first].type_id == TYPE_I64 { return 15; }
    }
    if result == TYPE_BOOL && same_bytes(name, "gp_watch_probe_events") {
        let second = p.nodes[n.first].next;
        let paths = p.nodes[n.first].type_id;
        if second >= 0 && p.nodes[second].next < 0 && p.nodes[second].type_id == TYPE_BOOL &&
           cc_kind(p, paths) == TY_SLICE && p.types[paths].element == TYPE_U8 { return 7; }
    }
    if result == TYPE_BOOL && same_bytes(name, "gp_watch_write_spliced") {
        var arg = n.first;
        var ok = true;
        for ai in 0..8 {
            if arg < 0 { ok = false; break; }
            let ty = p.nodes[arg].type_id;
            if ai < 5 {
                if cc_kind(p, ty) != TY_SLICE || p.types[ty].element != TYPE_U8 { ok = false; break; }
            } else if ai < 7 {
                if cc_kind(p, ty) != TY_SLICE || p.types[ty].element != TYPE_I64 { ok = false; break; }
            } else {
                if ty != TYPE_BOOL { ok = false; break; }
            }
            arg = p.nodes[arg].next;
        }
        if ok && arg < 0 { return 10; }
    }
    if result == TYPE_BOOL && same_bytes(name, "gp_publish_island_cache") {
        let second = p.nodes[n.first].next;
        if second >= 0 && p.nodes[second].next < 0 {
            let a = p.nodes[n.first].type_id; let b = p.nodes[second].type_id;
            if cc_kind(p, a) == TY_SLICE && p.types[a].element == TYPE_U8 &&
               cc_kind(p, b) == TY_SLICE && p.types[b].element == TYPE_U8 { return 8; }
        }
    }
    if result == TYPE_BOOL && same_bytes(name, "gp_sha256_blocks") {
        var arg = n.first;
        for want in [TYPE_U8, TYPE_U32, TYPE_U32] {
            if arg < 0 { return 0; }
            let ty = p.nodes[arg].type_id;
            if cc_kind(p, ty) != TY_SLICE || p.types[ty].element != want { return 0; }
            arg = p.nodes[arg].next;
        }
        if arg < 0 { return 6; }
    }
    if cc_kind(p, result) == TY_VOID && name.len > 8 && same_bytes(name[..8], "gp_grow_") {
        let p0 = n.first; let p1 = p.nodes[p0].next;
        if p1 < 0 || p.nodes[p1].next >= 0 { return 0; }
        let t0 = p.nodes[p0].type_id; let t1 = p.nodes[p1].type_id;
        if cc_kind(p, t0) != TY_REF || cc_relative_cell(p, t0) || cc_flat_image_reference(p, t0) || cc_run_reference(p, t0) { return 0; }
        let arr_ty = p.types[t0].element;
        if cc_kind(p, arr_ty) != TY_ARRAY || p.types[arr_ty].array_kind != A_GROW { return 0; }
        if cc_kind(p, t1) != TY_INT || p.types[t1].count != 64 || (p.types[t1].flags & TF_UNSIGNED) != 0 { return 0; }
        return 4;
    }
    if cc_kind(p, result) == TY_VOID && name.len > 9 && same_bytes(name[..9], "gp_ahead_") {
        let p0 = n.first; let p1 = p.nodes[p0].next;
        if p1 < 0 || p.nodes[p1].next < 0 || p.nodes[p.nodes[p1].next].next >= 0 { return 0; }
        let t0 = p.nodes[p0].type_id;
        if cc_kind(p, t0) != TY_REF || cc_relative_cell(p, t0) || cc_flat_image_reference(p, t0) || cc_run_reference(p, t0) { return 0; }
        let arr_ty = p.types[t0].element;
        if cc_kind(p, arr_ty) != TY_ARRAY || p.types[arr_ty].array_kind != A_GROW || p.nodes[p1].type_id != TYPE_I64 || p.nodes[p.nodes[p1].next].type_id != TYPE_I64 { return 0; }
        return 25;
    }
    return 0;
}
fn cc_parallel_range_name(name: const u8[:]) -> const u8[:] {
    if same_bytes(name, "gp_parse_dispatch") { return "gp_parse_range"; }
    if same_bytes(name, "gp_parse_spmd_dispatch") { return "gp_parse_spmd_range"; }
    if same_bytes(name, "gp_wasm_dispatch") { return "gp_wasm_range"; }
    if same_bytes(name, "gp_opt_collect_dispatch") { return "gp_opt_collect_range"; }
    if same_bytes(name, "gp_opt_body_dispatch") { return "gp_opt_body_range"; }
    if same_bytes(name, "gp_opt_spmd_dispatch") { return "gp_opt_spmd_range"; }
    if same_bytes(name, "gp_check_dispatch") { return "gp_check_range"; }
    if same_bytes(name, "gp_body_spmd_dispatch") { return "gp_body_spmd_range"; }
    if same_bytes(name, "gp_life_dispatch") { return "gp_life_range"; }
    if same_bytes(name, "gp_life_val_dispatch") { return "gp_life_val_range"; }
    if same_bytes(name, "gp_cgen_dispatch") { return "gp_cgen_range"; }
    return "";
}
fn cc_parallel_is_spmd(p: Program&, function: i64) -> bool {
    let n: const Node& = p.nodes[function];
    if n.symbol < 0 { return false; }
    let tok = p.symbols[n.symbol].name_token;
    if tok < 0 || tok >= p.tokens.len { return false; }
    let name = token_text(p, tok);
    return same_bytes(name, "gp_parse_spmd_dispatch") || same_bytes(name, "gp_opt_spmd_dispatch") ||
           same_bytes(name, "gp_body_spmd_dispatch");
}
fn cc_parallel_is_overlap(p: Program&, function: i64) -> bool {
    let n: const Node& = p.nodes[function];
    if n.symbol < 0 { return false; }
    let tok = p.symbols[n.symbol].name_token;
    return tok >= 0 && tok < p.tokens.len && same_bytes(token_text(p, tok), "gp_overlap_start");
}
fn cc_parallel_find_range(p: Program&, emittable: const i32[:], needs_env: const bool[:], dispatch_node: i64) -> i64 {
    let dn: const Node& = p.nodes[dispatch_node];
    if dn.kind != N_FUNCTION || dn.symbol < 0 || needs_env[dispatch_node] { return -1; }
    if (dn.flags & (F_EXTERN | F_EXPORT | F_LOCATED | F_NONLOCAL)) != 0 { return -1; }
    let tok = p.symbols[dn.symbol].name_token;
    if tok < 0 || tok >= p.tokens.len { return -1; }
    let dname = token_text(p, tok);
    if dname.len < 15 || dname[0] != 'g' || dname[1] != 'p' || dname[2] != '_' { return -1; }
    if cc_kind(p, cc_function_result(p, dispatch_node)) != TY_BOOL { return -1; }
    if same_bytes(dname, "gp_overlap_start") {
        let p0 = dn.first; if p0 < 0 { return -1; }
        let p1 = p.nodes[p0].next; if p1 < 0 || p.nodes[p1].next >= 0 { return -1; }
        let t0 = p.nodes[p0].type_id; let t1 = p.nodes[p1].type_id;
        if cc_kind(p, t0) != TY_REF || cc_relative_cell(p, t0) || cc_flat_image_reference(p, t0) || cc_run_reference(p, t0) { return -1; }
        if cc_kind(p, t1) != TY_REF || cc_relative_cell(p, t1) || cc_flat_image_reference(p, t1) || cc_run_reference(p, t1) { return -1; }
        for candidate in emittable {
            let rn: const Node& = p.nodes[candidate];
            if rn.kind != N_FUNCTION || rn.symbol < 0 || needs_env[candidate] { continue; }
            if (rn.flags & (F_EXTERN | F_EXPORT | F_LOCATED | F_NONLOCAL)) != 0 { continue; }
            if cc_kind(p, cc_function_result(p, candidate)) != TY_VOID { continue; }
            let rtok = p.symbols[rn.symbol].name_token;
            if rtok < 0 || rtok >= p.tokens.len || !same_bytes(token_text(p, rtok), "gp_overlap_worker") { continue; }
            let r0 = rn.first; if r0 < 0 { continue; }
            let r1 = p.nodes[r0].next; if r1 < 0 || p.nodes[r1].next >= 0 { continue; }
            if p.nodes[r0].type_id != t0 || p.nodes[r1].type_id != t1 { continue; }
            return candidate;
        }
        return -1;
    }
    let want = cc_parallel_range_name(dname);
    if want.len == 0 { return -1; }
    let p0 = dn.first; if p0 < 0 { return -1; }
    let p1 = p.nodes[p0].next; if p1 < 0 { return -1; }
    let p2 = p.nodes[p1].next; if p2 < 0 || p.nodes[p2].next >= 0 { return -1; }
    let t0 = p.nodes[p0].type_id; let t1 = p.nodes[p1].type_id; let t2 = p.nodes[p2].type_id;
    if cc_kind(p, t0) != TY_INT || p.types[t0].count != 64 || (p.types[t0].flags & TF_UNSIGNED) != 0 { return -1; }
    if cc_kind(p, t1) != TY_REF || cc_relative_cell(p, t1) || cc_flat_image_reference(p, t1) || cc_run_reference(p, t1) { return -1; }
    if cc_kind(p, t2) != TY_SLICE { return -1; }
    for candidate in emittable {
        let rn: const Node& = p.nodes[candidate];
        if rn.kind != N_FUNCTION || rn.symbol < 0 || needs_env[candidate] { continue; }
        if (rn.flags & (F_EXTERN | F_EXPORT | F_LOCATED | F_NONLOCAL)) != 0 { continue; }
        if cc_kind(p, cc_function_result(p, candidate)) != TY_VOID { continue; }
        let rtok = p.symbols[rn.symbol].name_token;
        if rtok < 0 || rtok >= p.tokens.len || !same_bytes(token_text(p, rtok), want) { continue; }
        let r0 = rn.first; if r0 < 0 { continue; }
        let r1 = p.nodes[r0].next; if r1 < 0 { continue; }
        let r2 = p.nodes[r1].next; if r2 < 0 { continue; }
        let r3 = p.nodes[r2].next; if r3 < 0 || p.nodes[r3].next >= 0 { continue; }
        let rt2 = p.nodes[r2].type_id; let rt3 = p.nodes[r3].type_id;
        if p.nodes[r0].type_id != t1 || p.nodes[r1].type_id != t2 { continue; }
        if cc_kind(p, rt2) != TY_INT || p.types[rt2].count != 64 || (p.types[rt2].flags & TF_UNSIGNED) != 0 { continue; }
        if cc_kind(p, rt3) != TY_INT || p.types[rt3].count != 64 || (p.types[rt3].flags & TF_UNSIGNED) != 0 { continue; }
        return candidate;
    }
    return -1;
}
struct CcDiagnosticSink { messages: u8[>..]&, diagnostics: Diagnostic[>..]& }
fn cc_emit_function(program: Program, out: u8[>..]&, function: i64, function_index: i64, calls: RegionCall[>..]&, self_images: bool&, natural_members: bool, has_self_runs: bool, heads: const i32[>..]&, next_symbol: const i32[>..]&, layout: CcEmitLayout, exports: const i32[:], sc: CcBodyScratch&, parallel_pool: bool = false, parallel_range: i64 = -1, sink: CcDiagnosticSink&? = null) -> i64 {
    var p = program;
    var messages: u8[>..] = []; var diagnostics: Diagnostic[>..] = [];
    p.messages .= messages; p.diagnostics .= diagnostics;
    cc_text(out, "#if G_IN_UNIT(   )\n");
    let needs_env = layout.needs_env;
    let n: const Node& = p.nodes[function]; var checked = n.first; var signature_fixed = false;
    while checked >= 0 {
        let type_id = p.nodes[checked].type_id;
        if cc_aggregate(p, type_id) && cc_helper_indirect(p, type_id) && cc_needs_clone(p, type_id, 0) { signature_fixed = true; }
        if cc_self_run(p, type_id) || cc_kind(p, type_id) == TY_REF && cc_self_run(p, p.types[type_id].element) && p.types[type_id].length_storage >= 0 { cc_fail(p, checked, "c: variable-relative run parameters require root capability forwarding"); }
        if cc_relative_cell(p, type_id) && cc_bounded_relative_image(p, p.types[type_id].element) { cc_fail(p, checked, "c: encoded relative image parameter requires physical owner adaptation"); }
        checked = p.nodes[checked].next;
    }
    if cc_self_run(p, cc_function_result(p, function)) && (n.flags & F_NONLOCAL) != 0 { cc_fail(p, function, "c: nonlocal run results require root capability recovery"); }
    if (n.flags & F_EXTERN) != 0 { cc_emit_direct_foreign_decl(p, out, function, exports); }
    cc_emit_signature(p, out, function, needs_env); cc_text(out, " {\n"); cc_parameter_aliases(p, out, function);
    if parallel_pool {
        let pb = cc_parallel_builtin_kind(p, function, needs_env);
        if pb > 0 {
            if pb == 1 { cc_text(out, "return 1;"); }
            else if pb == 2 { cc_text(out, "return g_cpool_default_jobs();"); }
            else if pb == 3 { cc_text(out, "g_cpool_barrier();"); }
            else if pb == 4 {
                let p0 = n.first; let p1 = p.nodes[p0].next;
                let elem_ty = p.types[p.types[p.nodes[p0].type_id].element].element;
                cc_text(out, "g_cpool_grow_array("); cc_id(out, "g_s", p.nodes[p0].symbol);
                cc_text(out, ",(int64_t)sizeof("); cc_type(out, elem_ty); cc_text(out, "),");
                cc_id(out, "g_s", p.nodes[p1].symbol); cc_text(out, ");");
            }
            else if pb == 25 {
                let p0 = n.first; let elem_ty = p.types[p.types[p.nodes[p0].type_id].element].element;
                cc_text(out, "g_cpool_ahead("); cc_param(p, out, function, 0);
                cc_text(out, ",(int64_t)sizeof("); cc_type(out, elem_ty); cc_text(out, "),");
                cc_param(p, out, function, 1); cc_text(out, ","); cc_param(p, out, function, 2); cc_text(out, ");");
            }
            else if pb == 5 { cc_text(out, "return g_editor_tool();"); }
            else if pb == 11 { cc_text(out, "return g_watch_daemon_check();"); }
            else if pb == 15 { cc_text(out, "g_daemon_serve_finish("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 16 { cc_text(out, "g_cpool_overlap_copied();"); }
            else if pb == 17 { cc_text(out, "return g_cpool_overlap_wait();"); }
            else if pb == 18 { cc_text(out, "return g_cpool_overlap_stash("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 19 { cc_text(out, "return g_cpool_overlap_write("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 20 { cc_text(out, "return g_cpool_overlap_take("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 21 { cc_text(out, "g_cpool_overlap_drop();"); }
            else if pb == 22 { cc_text(out, "return g_cpool_spmd_claim("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 23 { cc_text(out, "g_cpool_overlap_wait_copied();"); }
            else if pb == 24 { cc_text(out, "return g_cpool_file_size("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 26 { cc_text(out, "g_cpool_lock("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 27 { cc_text(out, "g_cpool_unlock("); cc_param(p, out, function, 0); cc_text(out, ");"); }
            else if pb == 28 { cc_text(out, "g_cpool_wait();"); }
            else if pb == 29 { cc_text(out, "g_cpool_wake();"); }
            else if pb == 30 { cc_text(out, "g_cpool_fence();"); }
            else if pb == 31 { cc_text(out, "g_cpool_read_fence();"); }
            else {
                let cname = if pb == 6 { "g_sha256_blocks" } else if pb == 7 { "g_watch_events" } else if pb == 10 { "g_watch_write_spliced" } else if pb == 12 { "g_watch_output_matches" } else if pb == 13 { "g_daemon_client" } else if pb == 14 { "g_daemon_serve_next" } else { "g_os_write_atomic" };
                let argc = if pb == 6 || pb == 13 { 3 } else if pb == 10 { 8 } else if pb == 12 { 1 } else if pb == 14 { 5 } else { 2 };
                cc_text(out, "return "); cc_text(out, cname); cc_text(out, "(");
                for ai in 0..argc { if ai > 0 { cc_text(out, ","); } cc_param(p, out, function, ai); }
                cc_text(out, ");");
            }
            cc_text(out, "\n}\n"); cc_parameter_aliases(p, out, function, true); return cc_finish_emission(p, out, function, needs_env, 0, sink);
        }
        if parallel_range >= 0 {
            if cc_parallel_is_overlap(p, function) {
                let p0 = n.first; let p1 = p.nodes[p0].next;
                cc_text(out, "if(g_cpool_overlap_start(g_cpool_ov_thunk_"); cc_number(out, parallel_range);
                cc_text(out, ","); cc_id(out, "g_s", p.nodes[p0].symbol);
                cc_text(out, ",sizeof("); cc_type(out, p.types[p.nodes[p0].type_id].element);
                cc_text(out, "),"); cc_id(out, "g_s", p.nodes[p1].symbol); cc_text(out, "))return 1;\n");
            } else {
                let p0 = n.first; let p1 = p.nodes[p0].next; let p2 = p.nodes[p1].next;
                cc_text(out, "if("); cc_id(out, "g_s", p.nodes[p0].symbol); cc_text(out, " > 1 && "); cc_id(out, "g_s", p.nodes[p2].symbol);
                cc_text(out, ".len > 1){GPoolCall2 g_pkt={"); cc_id(out, "g_s", p.nodes[p1].symbol); cc_text(out, ","); cc_id(out, "g_s", p.nodes[p2].symbol);
                if cc_parallel_is_spmd(p, function) { cc_text(out, "};if(g_cpool_run_spmd("); }
                else { cc_text(out, "};if(g_cpool_run("); }
                cc_id(out, "g_s", p.nodes[p0].symbol); cc_text(out, ","); cc_id(out, "g_s", p.nodes[p2].symbol);
                cc_text(out, ".len,g_region_base,g_cpool_thunk_"); cc_number(out, parallel_range); cc_text(out, ",&g_pkt))return 1;}\n");
            }
        }
    }
    if (n.flags & (F_EXTERN | F_EXPORT | F_THREAD)) != 0 {
        var parameter = n.first;
        while parameter >= 0 {
            if cc_flat_image_abi_pending(p, p.nodes[parameter].type_id) || cc_self_run_inside(p, p.nodes[parameter].type_id) { cc_fail(p, function, "c: relative image foreign/export/thread ABI needs explicit adaptation"); }
            parameter = p.nodes[parameter].next;
        }
        if cc_flat_image_abi_pending(p, cc_function_result(p, function)) || cc_self_run_inside(p, cc_function_result(p, function)) { cc_fail(p, function, "c: relative image foreign/export/thread result ABI needs explicit adaptation"); }
    }
    if (n.flags & F_EXTERN) != 0 {
        var parameter = n.first;
        while parameter >= 0 { if cc_relative_cell(p, p.nodes[parameter].type_id) { cc_fail(p, function, "c: encoded foreign reference ABI needs adaptation"); } parameter = p.nodes[parameter].next; }
        if cc_relative_cell(p, cc_function_result(p, function)) { cc_fail(p, function, "c: encoded foreign reference ABI needs adaptation"); }
        let result = cc_function_result(p, function);
        if cc_tuple_channels(p, result) { cc_type(out, result); cc_text(out, " g_foreign={};\n"); }
        cc_emit_extern(p, out, function, needs_env, exports);
        if cc_tuple_channels(p, result) {
            var field = p.types[result].first; var ordinal = 0;
            while field >= 0 {
                cc_id(out, "g_publish_", p.nodes[field].type_id); cc_text(out, "(g_address(g_into["); cc_number(out, ordinal); cc_text(out, "]),&g_foreign"); cc_id(out, ".f", ordinal); cc_text(out, ");\n");
                field = p.nodes[field].next; ordinal++;
            }
        }
        cc_text(out, "}\n"); cc_parameter_aliases(p, out, function, true); return cc_finish_emission(p, out, function, needs_env, 0, sink); }
    cc_scratch_reset(sc);
    let body: u8[>..]& = sc.body;
    let result_type = cc_function_result(p, function);
    var f = CcBody { out: body, exits: sc.exits, work: sc.work, function: function, natural_members: natural_members, has_self_runs: has_self_runs,
        function_index: function_index, calls: calls, temp_regions: sc.temp_regions, destinations: sc.destinations, receiving: sc.receiving, fills: sc.fills, indirect: sc.indirect, channels: sc.channels, cursors: sc.cursors, slice_cursors: sc.slice_cursors, abandons: sc.abandons, self_images: self_images, defers: sc.defers, sites: sc.sites, origins: sc.origins, stages: sc.stages, pub_stack: sc.pub_stack, layout: layout,
        coro_inst: if (n.flags & F_CORO_RESUME_FN) != 0 { coro_fn_inst_get(p, function) } else { -1 } };
    let returns = cc_kind(p, result_type) != TY_VOID;
    let nonlocal = (n.flags & F_NONLOCAL) != 0; f.catches = nonlocal;
    let deferred_result = !nonlocal && (n.flags & F_UNWINDS) == 0 && cc_kind(p, result_type) == TY_STRUCT && !cc_result_indirect(p, result_type) &&
        !cc_result_location(p, result_type) && !cc_image_type(p, result_type) && cc_region_width(p, result_type) == 0 && !cc_needs_clone(p, result_type, 0);
    f.fixed_alloc_used = signature_fixed || (cc_aggregate(p, result_type) && cc_helper_indirect(p, result_type) && cc_needs_clone(p, result_type, 0));
    if returns && !cc_tuple_channels(p, result_type) {
        if cc_result_indirect(p, result_type) { cc_text(body, "#define g_result (*g_into)\n"); }
        else {
            cc_type(body, result_type); cc_text(body, " g_result");
            if !deferred_result { cc_text(body, "="); cc_zero_initializer(p, body, result_type); }
            cc_text(body, ";\n");
            if cc_region_width(p, result_type) > 0 { cc_text(body, "memcpy((void*)&g_result,g_into,sizeof g_result);\n"); }
        }
    }
    var result_ref = -1;
    if returns && (cc_tuple_channels(p, result_type) || cc_region_width(p, result_type) > 0 || cc_result_location(p, result_type)) {
        result_ref = cc_ref_temp(f); cc_set(f, result_ref);
        if cc_tuple_channels(p, result_type) {
            cc_text(body, "g_ref(g_into);\n"); f.channels.push(CcChannels { value: -1, address: result_ref });
        } else { cc_text(body, "g_ref((void*)&g_result);\n"); }
        f.result_ref = result_ref;
        if !cc_tuple_channels(p, result_type) && cc_region_width(p, result_type) > 0 {
            let links = f.serial; f.serial++;
            f.publications_used = true;
            cc_id(body, "GPublication g_result_links", links); cc_text(body, "["); cc_number(body, cc_region_width(p, result_type)); cc_text(body, "];\n");
            cc_id(body, "g_map_", result_type); cc_text(body, "(g_ref((void*)&g_result),g_ref(g_into),"); cc_id(body, "g_result_links", links); cc_text(body, ");\n");
        }
        if cc_self_run(p, result_type) { cc_run_bind(f, -1, result_ref, "g_into"); }
        cc_bind_named_results(p, f, function, result_type, result_ref);
    }
    if nonlocal {
        cc_text(body, "GReturnFrame g_frame={0};g_frame.parent=g_return_top;g_frame.function="); cc_number(body, function); cc_text(body, ";\n");
        if returns {
            if cc_tuple_channels(p, result_type) {
                cc_text(body, "g_frame.result=g_into;g_frame.size="); cc_number(body, p.types[result_type].count * 8); cc_text(body, ";g_frame.publish="); cc_id(body, "g_publish_channels_", result_type);
            } else {
                cc_text(body, "g_frame.result=(void*)&g_result;g_frame.size=sizeof g_result;g_frame.publish="); cc_id(body, "g_publish_", result_type);
            }
            cc_text(body, ";\n");
        }
        cc_text(body, "g_return_top=&g_frame;\n");
    }
    cc_text(body, "{\n");
    var next = heads[function + 1];
    while next >= 0 {
        let id = next; next = next_symbol[id]; let symbol: const Symbol& = p.symbols[id];
        if (symbol.flags & (S_PARAMETER | S_FUNCTION | S_TYPE)) != 0 { continue; }
        if symbol.type_id < 0 || !cc_emit_concrete(p, symbol.type_id) { cc_fail(p, symbol.node, "c: local variable lacks a concrete type"); continue; }
        var named = -1;
        if cc_result_location(p, symbol.type_id) { for receiving in f.receiving { if receiving.symbol == id { named = f.destinations[receiving.destination].header; } } }
        if named >= 0 { cc_alias_symbol(p, body, id, named); }
        else if cc_spill_fixed(p, function, symbol.type_id) { f.fixed_alloc_used = true; cc_fixed(body, symbol.type_id, "g_s", id); }
        else {
            cc_storage_type(p, body, symbol.type_id); cc_text(body, " "); cc_id(body, "g_s", id);
            if f.coro_inst >= 0 || !cc_local_initialized(p, f, id) { cc_text(body, "="); cc_zero_initializer(p, body, symbol.type_id); }
            cc_text(body, ";\n");
        }
    }
    if n.right >= 0 {
        if f.coro_inst >= 0 {
            cc_coro_body(p, f, n.right, f.coro_inst);
        } else {
            var result = -1;
            if result_ref >= 0 { result = cc_construct_into(p, f, n.right, result_type, result_ref, 0, true); }
            else { result = cc_expr(p, f, n.right); }
            if returns && result >= 0 {
                cc_return_store(p, f, result, result_type);
            } else if deferred_result {
                cc_text(body, "g_result=("); cc_type(body, result_type); cc_text(body, ")");
                cc_zero_initializer(p, body, result_type); cc_text(body, ";\n");
            }
        }
    } else { cc_fail(p, function, "c: non-extern function has no body"); }
    let needs_activation = nonlocal || f.fixed_alloc_used || (p.unwinding && (f.publications_used || f.region_peak > 0 || f.indirect.len > 0));
    let needs_pub_save = !needs_activation && f.publications_used;
    let needs_watermarks = !needs_activation && f.region_peak > 0;
    cc_text(body, "}\n");
    cc_text(body, "g_return:;\n");
    if nonlocal {
        cc_text(body, "g_return_top=g_frame.parent;if(g_throw_target==g_frame.function+1){g_throw_target=0;g_keep_gen=0;\n");
        if f.stage_marks > 0 { cc_stage_caught(f, body); }
        cc_text(body, "}\n");
    }
    if returns && !cc_tuple_channels(p, result_type) && cc_region_width(p, result_type) > 0 && !cc_result_location(p, result_type) { cc_text(body, "g_copy_bytes(g_into,(const void*)&g_result,sizeof g_result);\n"); }
    if needs_activation { cc_text(body, "g_activation_leave(&g_activation);\n"); }
    else {
        if needs_watermarks {
            cc_text(body, "g_restore_regions(g_base,"); cc_number(body, f.region_peak); cc_text(body, ",g_watermarks);\n");
        }
        if needs_pub_save { cc_text(body, "g_publication_top=g_saved_pub;\n"); }
    }
    if cc_multi_fixed(p, result_type) {
        for i in 1..p.types[result_type].count { body.format("*g_out", i, "=g_result.f", i, ";\n"); }
        cc_text(body, "return g_result.f0;\n");
    } else if returns && !cc_result_indirect(p, result_type) { cc_text(body, "return g_result;\n"); } else { cc_text(body, "return;\n"); }
    for pool, i in f.origins { out.format("const GRef g_origin", i, "=g_pool_origin_", pool, "();\n"); }
    cc_sites(p, out, f.sites, layout);
    if (n.flags & (F_RECURSIVE | F_NONLOCAL | F_EXPORT)) != 0 || n.kind == N_FUNCTION_VALUE || f.has_indirect_call || f.indirect.len > 0 || p.unwinding { cc_text(out, "g_stack_check();\n"); }
    if needs_activation {
        cc_text(out, "int64_t g_base=g_region_base;GWatermark g_watermarks["); cc_number(out, f.region_peak + 1); cc_text(out, "];GActivation g_activation;\n");
        cc_text(out, "g_activation_enter(&g_activation,g_base,"); cc_number(out, f.region_peak); cc_text(out, ",g_watermarks);\n");
    } else {
        if needs_pub_save { cc_text(out, "GPublication *g_saved_pub=g_publication_top;\n"); }
        if needs_watermarks {
            cc_text(out, "int64_t g_base=g_region_base;GWatermark g_watermarks["); cc_number(out, f.region_peak); cc_text(out, "];\n");
            cc_text(out, "g_mark_regions(g_base,"); cc_number(out, f.region_peak); cc_text(out, ",g_watermarks);\n");
        }
    }
    if f.stage_marks > 0 {
        cc_text(out, "GRegion *volatile g_stage_regions["); cc_number(out, f.stage_marks); cc_text(out, "]={0};unsigned char *volatile g_stage_tops[");
        cc_number(out, f.stage_marks); cc_text(out, "];volatile GRef g_stage_headers["); cc_number(out, f.stage_marks);
        cc_text(out, "],g_stage_selves["); cc_number(out, f.stage_marks); cc_text(out, "];\n");
    }
    cc_text(out, body); cc_text(out, "}\n");
    if !cc_tuple_channels(p, result_type) && cc_result_indirect(p, result_type) { cc_text(out, "#undef g_result\n"); }
    for id in sc.indirect { cc_undef(out, "g_v", id); }
    next = heads[function + 1];
    while next >= 0 {
        let id = next; next = next_symbol[id]; let symbol: const Symbol& = p.symbols[id];
        if (symbol.flags & (S_PARAMETER | S_FUNCTION | S_TYPE)) == 0 && (cc_spill_fixed(p, function, symbol.type_id) || cc_result_location(p, symbol.type_id)) { cc_undef(out, "g_s", id); }
    }
    cc_parameter_aliases(p, out, function, true);
    return cc_finish_emission(p, out, function, needs_env, f.region_peak, sink);
}
fn cc_export_c_type(p: Program&, out: u8[>..]&, type_id: i64, is_return: bool = false, for_header: bool = false) {
    let t: const Type& = p.types[type_id];
    if t.kind == TY_VOID { cc_text(out, "void"); }
    else if t.kind == TY_BOOL { cc_text(out, "uint8_t"); }
    else if t.kind == TY_INT {
        if (t.flags & TF_UNSIGNED) != 0 { cc_text(out, "uint"); } else { cc_text(out, "int"); }
        cc_number(out, t.count); cc_text(out, "_t");
    } else if t.kind == TY_FLOAT {
        if t.count == 32 { cc_text(out, "float"); } else { cc_text(out, "double"); }
    } else if t.kind == TY_SLICE {
        if is_return { cc_text(out, "const uint8_t *"); }
        else if for_header { cc_text(out, "gs_slice"); }
        else { cc_text(out, "GForeignSlice"); }
    } else if t.kind == TY_REF {
        if (t.flags & TF_CONST) != 0 { cc_text(out, "const void *"); } else { cc_text(out, "void *"); }
    } else {
        cc_type(out, type_id);
    }
}
fn cc_emit_export_sig(p: Program&, out: u8[>..]&, function: i64, for_header: bool) {
    let n: const Node& = p.nodes[function];
    let result = cc_function_result(p, function);
    let return_slice = cc_kind(p, result) == TY_SLICE;
    cc_export_c_type(p, out, result, true, for_header);
    if !return_slice && cc_kind(p, result) != TY_REF { cc_text(out, " "); }
    if for_header { cc_text(out, external_name(p, function)); }
    else { cc_id(out, "g_export", function); }
    cc_text(out, "(");
    var param = n.first; var index = 0;
    while param >= 0 {
        if index > 0 { cc_text(out, ", "); }
        let pty = p.nodes[param].type_id;
        cc_export_c_type(p, out, pty, false, for_header);
        if cc_kind(p, pty) != TY_REF { cc_text(out, " "); }
        if for_header { cc_id(out, "arg", index); } else { cc_id(out, "g_s", p.nodes[param].symbol); }
        param = p.nodes[param].next; index++;
    }
    if return_slice {
        if index > 0 { cc_text(out, ", "); }
        cc_text(out, "int64_t *gs_export_len");
        index++;
    }
    if index == 0 { cc_text(out, "void"); }
    cc_text(out, ")");
}
fn cc_emit_export(p: Program&, out: u8[>..]&, function: i64, needs_env: const bool[:]) {
    let n: const Node& = p.nodes[function]; if (n.flags & F_EXPORT) == 0 { return; }
    let result = cc_function_result(p, function);
    let return_slice = cc_kind(p, result) == TY_SLICE;
    if p.shared { cc_text(out, "#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"); }
    cc_emit_export_sig(p, out, function, false);
    cc_text(out, " __asm__(G_ASM_SYM("); cc_bytes(out, external_name(p, function)); cc_text(out, "));\n");
    if p.shared { cc_text(out, "#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"); }
    cc_emit_export_sig(p, out, function, false);
    cc_text(out, "{\n");
    cc_text(out, "if(g_in_goose)g_panic(\"exported function called while Goose code is running on this thread (§7.11)\");\n");
    if p.c_host { cc_text(out, "if(!g_initialized)gs_panic(\"goose_init must be called before exported functions\");\n"); }
    cc_text(out, "g_in_goose=1;\n");
    if !p.c_host { cc_text(out, "g_initialize();\n"); }
    cc_text(out, "int64_t g_saved_base=g_region_base;g_region_base=g_global_regions;\n");
    let direct_return = !return_slice && !cc_result_indirect(p, result) && cc_kind(p, result) != TY_VOID;
    if return_slice {
        cc_text(out, "if(!gs_export_len){g_in_goose=0;gs_panic(\"exported slice length pointer is null\");}\n");
        cc_text(out, "GSlice g_export_slice=");
    } else {
        if cc_result_indirect(p, result) { cc_fixed(out, result, "g_export_result", function); }
        if cc_tuple_channels(p, result) {
            cc_id(out, "GRef g_export_channels", function); cc_text(out, "[]={"); var field = p.types[result].first; var ordinal = 0;
            while field >= 0 {
                if ordinal > 0 { cc_text(out, ","); } cc_text(out, "g_ref(&"); cc_id(out, "g_export_result", function); cc_id(out, ".f", ordinal); cc_text(out, ")");
                field = p.nodes[field].next; ordinal++;
            }
            cc_text(out, "};\n");
        } else if direct_return { cc_export_c_type(p, out, result, true, false); cc_text(out, " g_export_ret="); }
        if cc_region_width(p, result) > 0 { cc_fail(p, function, "c: exported owning results need a caller destination"); }
    }
    cc_id(out, "g_fn", function);
    var has_arg = false;
    cc_text(out, "(");
    var param = n.first;
    while param >= 0 {
        if has_arg { cc_text(out, ","); }
        let pty = p.nodes[param].type_id;
        if cc_kind(p, pty) == TY_REF { cc_text(out, "g_ref((void*)"); cc_id(out, "g_s", p.nodes[param].symbol); cc_text(out, ")"); }
        else if cc_kind(p, pty) == TY_SLICE { out.format("g_ref(g_s", p.nodes[param].symbol, ".data),g_s", p.nodes[param].symbol, ".len"); }
        else { if cc_indirect(p, pty) { cc_text(out, "&"); } cc_id(out, "g_s", p.nodes[param].symbol); }
        has_arg = true;
        param = p.nodes[param].next;
    }
    if needs_env[function] { if has_arg { cc_text(out, ","); } cc_text(out, "NULL"); has_arg = true; }
    if !return_slice {
        if cc_tuple_channels(p, result) { if has_arg { cc_text(out, ","); } cc_id(out, "g_export_channels", function); has_arg = true; }
        else if cc_result_indirect(p, result) { if has_arg { cc_text(out, ","); } cc_text(out, "&"); cc_id(out, "g_export_result", function); has_arg = true; }
    }
    cc_text(out, ");g_region_base=g_saved_base;g_in_goose=0;");
    if return_slice {
        cc_text(out, "*gs_export_len=g_export_slice.len;return (const uint8_t*)g_address(g_export_slice.base);");
    } else if cc_result_indirect(p, result) {
        cc_text(out, "return "); cc_id(out, "g_export_result", function); cc_text(out, ";");
    } else if direct_return {
        cc_text(out, "return g_export_ret;");
    }
    cc_text(out, "}\n");
    if !return_slice && cc_result_indirect(p, result) { cc_undef(out, "g_export_result", function); }
}
fn cc_finish_emission(local: Program&, out: u8[>..]&, function: i64, needs_env: const bool[:], peak: i64, sink: CcDiagnosticSink&?) -> i64 {
    cc_emit_export(local, out, function, needs_env);
    cc_text(out, "#endif\n");
    if local.diagnostics.len == 0 { return peak; }
    if sink == null { return -1; }
    // diagnose_at deduplicates across functions. Preserve that order and
    // retain the entire message, including any instantiation notes.
    for d in local.diagnostics {
        let message = local.messages[d.message_start..d.message_start + d.message_len];
        var duplicate = false;
        for old in sink.diagnostics {
            if old.source == d.source && old.start == d.start &&
               same_bytes(sink.messages[old.message_start..old.message_start + old.message_len], message) {
                duplicate = true; break;
            }
        }
        if duplicate { continue; }
        var entry = d; entry.message_start = sink.messages.len;
        sink.messages.append(message); sink.diagnostics.push(entry);
    }
    return peak;
}
// Reuse the pinned platform loader. A separate runtime must serve any
// program, whereas a single translation unit only needs this for extern blocks.
fn cc_loader_runtime(out: u8[>..]&) {
    cc_text(out, "#ifndef GS_RUNTIME_OBJECT\n#define GS_RUNTIME_OBJECT 1\n#define G_LOCAL_OS 1\n#endif\n");
    cc_text(out, cc_runtime_ext); cc_text(out, cc_runtime_os);
    cc_text(out, "#ifdef G_LOCAL_OS\n#undef GS_RUNTIME_OBJECT\n#undef G_LOCAL_OS\n#endif\n");
}
fn generate_c_runtime(out: u8[>..]&) {
    cc_text(out, "/* Generated by the Goose compiler (--emit-runtime). Do not edit. */\n#ifndef _WIN32\n#define _GNU_SOURCE 1\n#endif\n#define G_RUNTIME_UNIT 1\n#define G_EMBEDDED_STORAGE 1\n");
    cc_text(out, cc_runtime_units);
    cc_text(out, cc_runtime_header); cc_text(out, "\n"); cc_text(out, cc_copy);
    cc_text(out, cc_runtime_impl);
    cc_text(out, cc_runtime_threads);
    cc_loader_runtime(out);
    cc_text(out, cc_runtime_unit);
    cc_text(out, cc_runtime_storage_impl);
}
fn generate_c_header(p: Program&, out: u8[>..]&) {
    cc_warm_concrete_all(p);
    cc_text(out, "#pragma once\n#include <stdint.h>\n");
    var has_slice_param = false;
    for n, node in p.nodes {
        if !cc_emittable(p, node) || (n.flags & F_EXPORT) == 0 { continue; }
        var param = n.first;
        while param >= 0 {
            if cc_kind(p, p.nodes[param].type_id) == TY_SLICE { has_slice_param = true; }
            param = p.nodes[param].next;
        }
    }
    if has_slice_param { cc_text(out, "typedef struct { void *data; int64_t len; } gs_slice;\n"); }
    cc_text(out, "#ifdef __cplusplus\nextern \"C\" {\n#endif\nvoid goose_init(int argc, char **argv);\nvoid goose_exit(void);\n");
    for n, node in p.nodes {
        if !cc_emittable(p, node) || (n.flags & F_EXPORT) == 0 { continue; }
        cc_emit_export_sig(p, out, node, true);
        cc_text(out, ";\n");
    }
    cc_text(out, "#ifdef __cplusplus\n}\n#endif\n");
}
fn cc_emittable(p: Program&, function: i64) -> bool {
    let n: const Node& = p.nodes[function];
    if n.kind != N_FUNCTION && n.kind != N_FUNCTION_VALUE { return false; }
    if (n.flags & F_GENERIC) != 0 || (n.flags & F_CHECKED) == 0 || (n.flags & F_REACHABLE) == 0 || n.type_id < 0 || cc_kind(p, n.type_id) != TY_FN { return false; }
    if !cc_emit_concrete(p, p.types[n.type_id].element) { return false; }
    var param = n.first;
    while param >= 0 { if !cc_emit_concrete(p, p.nodes[param].type_id) { return false; } param = p.nodes[param].next; }
    return true;
}
// Writes value into the blanks of a placeholder, right-aligned to end at out[at].
fn cc_patch_number(out: u8[>..]&, at: i64, value: i64) {
    var rest = value; var position = at;
    out[position] = (48 + rest % 10) as u8; rest = rest / 10;
    while rest > 0 { position -= 1; out[position] = (48 + rest % 10) as u8; rest = rest / 10; }
}
inline fn cc_word_byte(byte: u8) -> bool {
    return byte == '_' || byte >= '0' && byte <= '9' || byte >= 'a' && byte <= 'z' || byte >= 'A' && byte <= 'Z';
}
// Find the exact tokens considered by the unit linker, including names
// appearing in literal text. Return the node ID for each hit.
fn cc_next_unit_name(out: const u8[:], at: i64&, to: i64, node_count: i64, g: const ByteSet&, n: const ByteSet&) -> i64 {
    while at + 4 < to {
        let found = byte_set_pair(out[at..to], g, 3, n); if found < 0 { return -1; }
        at += found; if at + 4 >= to { return -1; }
        if out[at + 1] != '_' || out[at + 2] != 'f' || at > 0 && cc_word_byte(out[at - 1]) { at++; continue; }
        var node = 0; var next = at + 4;
        while next < to && out[next] >= '0' && out[next] <= '9' { if node < node_count { node = node * 10 + (out[next] - '0'); } next++; }
        let has_digits = next > at + 4; at = next;
        if has_digits && node < node_count && (next == to || !cc_word_byte(out[next])) { return node; }
    }
    return -1;
}
fn cc_note_names(out: const u8[:], from: i64, to: i64, low: i64, high: i64, first: i64[:], last: i64[:], indices: const i32[:], g: const ByteSet&, n: const ByteSet&) {
    var at = from;
    loop {
        let node = cc_next_unit_name(out, at, to, indices.len, g, n); if node < 0 { return; }
        let index = indices[node]; if index < 0 { continue; }
        if low < first[index] { first[index] = low; }
        if high > last[index] { last[index] = high; }
    }
}

// Once everything from begin on is emitted, fills in the unit placeholders
// (units.h). Guard k, "#if G_IN_UNIT(   )", holds function owners[k]
// (g_initialize for -1), whose "#if G_LOCAL(   ,   ,   )" is at links[k].
// A guard gets the slice its first byte falls in, and a function's link
// that slice and the first and last slices that name it, so it is static
// wherever every unit that names it is its own. Code from shared to begin,
// such as thread workers, is in every unit.
struct CcLink { offset: i64 }
struct CcGuard { start: i64, name_count: i64 = -1, init_chunk: i64 = -1, init_chunks: i64 = 0 }
fn cc_number_units(out: u8[>..]&, guards: const CcGuard[:], links: const CcLink[:], shared: i64, begin: i64, indices: const i32[:], names: const i32[:]) {
    var slice_of: i64[>..] = []; slice_of.resize(guards.len, 0);
    var total_cost: i64 = 0;
    for entry, index in guards {
        if entry.init_chunk >= 0 { continue; }
        var end = out.len; if index + 1 < guards.len { end = guards[index + 1].start; }
        let sz = end - entry.start;
        let cap = if sz > 262144 { 262144 } else { sz };
        total_cost += sz + 512 + (sz * cap) / 524288;
    }
    if total_cost <= 0 { total_cost = 1; }
    var cum_cost: i64 = 0;
    for entry, index in guards {
        var slice: i64 = 0;
        if entry.init_chunk >= 0 && entry.init_chunks > 0 {
            slice = (entry.init_chunk * CC_SLICES + CC_SLICES / 2) / entry.init_chunks;
        } else {
            var end = out.len; if index + 1 < guards.len { end = guards[index + 1].start; }
            let sz = end - entry.start;
            let cap = if sz > 262144 { 262144 } else { sz };
            let cost = sz + 512 + (sz * cap) / 524288;
            slice = ((cum_cost + cost / 2) * CC_SLICES) / total_cost;
            cum_cost += cost;
        }
        if slice < 0 { slice = 0; }
        if slice >= CC_SLICES { slice = CC_SLICES - 1; }
        slice_of[index] = slice;
    }
    var first: i64[>..] = []; var last: i64[>..] = [];
    first.resize(links.len, CC_SLICES); last.resize(links.len, -1);
    let g = byte_set("g"); let n = byte_set("n"); var name_at = 0;
    for entry, index in guards {
        let start = entry.start;
        let slice = slice_of[index]; cc_patch_number(out, start + 16, slice);
        if entry.name_count >= 0 {
            let end = name_at + entry.name_count;
            for node in names[name_at..end] {
                let mentioned = indices[node]; if mentioned < 0 { continue; }
                if slice < first[mentioned] { first[mentioned] = slice; }
                if slice > last[mentioned] { last[mentioned] = slice; }
            }
            name_at = end;
        } else {
            var end = out.len; if index + 1 < guards.len { end = guards[index + 1].start; }
            cc_note_names(out, start, end, slice, slice, first, last, indices, g, n);
        }
    }
    cc_note_names(out, shared, begin, 0, CC_SLICES - 1, first, last, indices, g, n);
    for link, index in links {
        let at = link.offset;
        let slice = slice_of[index];
        var low = first[index]; if slice < low { low = slice; }
        var high = last[index]; if slice > high { high = slice; }
        cc_patch_number(out, at + 14, slice); cc_patch_number(out, at + 18, low); cc_patch_number(out, at + 22, high);
    }
}

struct CcEmitSetup {
    functions: const i32[>..]&, heads: const i32[>..]&, next_symbol: const i32[>..]&,
    layout: CcEmitLayout, exports: const i32[>..]&,
    ranges: const i32[>..]&, parallel_pool: bool, natural_members: bool, has_self_runs: bool,
}
struct CcEmitResult { bytes: i64 = 0, edges: i64 = 0, names: i64 = 0, peak: i64 = 0, self_images: bool = false }
root struct CcEmitCtx {
    program: Program&, setup: const CcEmitSetup&? = null,
}
struct CcEmitBucket {
    first: i64, results: CcEmitResult[:], bytes: u8[:], edges: RegionCall[:], names: i32[:],
    helpers: i32[:], helper_count: i64 = 0, byte_total: i64 = 0, helpers_overflow: bool = false,
}
struct CcRetrySlice { start: i64, len: i64 }

fn gp_cgen_dispatch(jobs: i64, ctx: const CcEmitCtx&, out: CcEmitBucket[:]) -> bool {
    gp_cgen_range(ctx, out, 0, out.len);
    return true;
}
fn gp_cgen_range(ctx: const CcEmitCtx&, out: CcEmitBucket[:], begin: i64, end: i64) {
    let program: Program = ctx.program;
    let setup = ctx.setup;
    if setup == null { return; }
    let functions = setup.functions; let heads = setup.heads; let next_symbol = setup.next_symbol;
    let layout: CcEmitLayout = setup.layout;
    let exports = setup.exports; let ranges = setup.ranges;
    let parallel_pool = setup.parallel_pool; let natural_members = setup.natural_members; let has_self_runs = setup.has_self_runs;
    var bytes: u8[>..] = []; var edges: RegionCall[>..] = [];
    var sc = CcBodyScratch {};
    var w_need: u16[>..] = []; w_need.resize(program.types.len, 0);
    let g = byte_set("g"); let n = byte_set("n"); let set_c5 = byte_set("_tdrfgnalski");
    for b in begin..end {
        let bucket: CcEmitBucket& = out[b];
        var byte_at = 0; var edge_at = 0; var name_at = 0; var helper_at = 0;
        for i in 0..bucket.results.len {
            bytes.clear(); edges.clear();
            var self_images = false;
            let node = functions[bucket.first + i]; var range = -1;
            if parallel_pool { range = ranges[node]; }
            let peak = cc_emit_function(program, bytes, node, bucket.first + i, edges, self_images, natural_members, has_self_runs,
                heads, next_symbol, layout, exports, sc, parallel_pool, range);
            if peak < 0 || bytes.len > bucket.bytes.len - byte_at || edges.len > bucket.edges.len - edge_at {
                bucket.results[i] = CcEmitResult {}; continue;
            }
            var at = 0; var name_end = name_at;
            while name_end < bucket.names.len {
                let name = cc_next_unit_name(bytes, at, bytes.len, program.nodes.len, g, n); if name < 0 { break; }
                bucket.names[name_end] = name as i32; name_end++;
            }
            if name_end == bucket.names.len && cc_next_unit_name(bytes, at, bytes.len, program.nodes.len, g, n) >= 0 {
                bucket.results[i] = CcEmitResult {}; continue;
            }
            if !bucket.helpers_overflow {
                if !cc_scan_worker_helpers(bytes, bytes.len, program.types.len, w_need, bucket.helpers, helper_at, g, set_c5) {
                    bucket.helpers_overflow = true;
                }
            }
            bucket.bytes[byte_at..byte_at + bytes.len].move_from(bytes[..]);
            bucket.edges[edge_at..edge_at + edges.len].move_from(edges[..]);
            bucket.results[i] = CcEmitResult { bytes: bytes.len, edges: edges.len, names: name_end - name_at, peak: peak, self_images: self_images };
            byte_at += bytes.len; edge_at += edges.len; name_at = name_end;
        }
        bucket.helper_count = helper_at;
        bucket.byte_total = byte_at;
    }
}
fn gp_grow_cc_results(arr: CcEmitResult[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(CcEmitResult {}); }
}
fn gp_grow_cc_edges(arr: RegionCall[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(RegionCall { caller: 0, callee: 0, live: 0 }); }
}
fn gp_grow_cc_names(arr: i32[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(0); }
}
// cc_warm_concrete_all populates p.type_properties for every type before emission.
inline fn cc_emit_concrete(p: Program&, id: i64) -> bool {
    if id < 0 || id >= p.types.len { return false; }
    let key = id * 8 + 7;
    return key < p.type_properties.len && p.type_properties[key] == 2;
}
fn cc_warm_emit_types(p: Program&, used_types: const i32[:]) {
    var marks: i32[>..] = []; marks.resize(p.types.len, 0); var work: i64[>..] = [];
    for id in used_types {
        if !cc_concrete(p, id) { continue; }
        cc_size_class(p, id); cc_image_type(p, id);
        cc_self_relative_image(p, id); cc_flat_relative_image(p, id);
        cc_relative_fields(p, id); cc_relative_fields(p, id, true);
        cc_fixed_storage(p, id); cc_variable_prefix_frame(p, id);
        cc_result_location(p, id); cc_needs_clone(p, id, 0);
        cc_region_width(p, id); cc_frame_size(p, id); cc_frame_borrows_core(p, id, marks, work, true);
        life_holds(p, id); life_relative_storage(p, id);
    }
}
fn cc_collect_buckets(p: Program&, setup: CcEmitSetup, buckets: const CcEmitBucket[:], retry_out: u8[>..]&, retries: CcRetrySlice[>..]&,
                      plans: RegionFunction[>..]&, calls: RegionCall[>..]&, self_images: bool&, names: i32[>..]&) {
    let functions = setup.functions; let heads = setup.heads; let next_symbol = setup.next_symbol;
    let layout: CcEmitLayout = setup.layout;
    let exports = setup.exports; let ranges = setup.ranges; let parallel_pool = setup.parallel_pool;
    let natural_members = setup.natural_members; let has_self_runs = setup.has_self_runs;
    // Collect worker metadata in function order and emit only failed functions
    // into retry_out; bucket bytes are copied directly into the final C buffer once.
    var sink = CcDiagnosticSink { messages: p.messages, diagnostics: p.diagnostics };
    var sc = CcBodyScratch {};
    for bucket in buckets {
        var edge_at = 0; var name_at = 0;
        for result, i in bucket.results {
            let index = bucket.first + i;
            if result.bytes == 0 {
                let start = retry_out.len;
                let node = functions[index]; var range = -1;
                if parallel_pool { range = ranges[node]; }
                let peak = cc_emit_function(p, retry_out, node, index, calls, self_images, natural_members, has_self_runs,
                    heads, next_symbol, layout, exports, sc, parallel_pool, range, sink);
                retries.push(CcRetrySlice { start: start, len: retry_out.len - start });
                plans[index].own = peak;
                continue;
            }
            if result.edges > 0 { calls.append(bucket.edges[edge_at..edge_at + result.edges]); edge_at += result.edges; }
            if result.names > 0 { names.append(bucket.names[name_at..name_at + result.names]); name_at += result.names; }
            plans[index].own = result.peak;
            if result.self_images { self_images = true; }
        }
    }
}

fn cc_empty_global_owner_init(p: Program&, symbol: i64) -> bool {
    let s: const Symbol& = p.symbols[symbol];
    if s.node < 0 || s.type_id < 0 { return false; }
    let n: const Node& = p.nodes[s.node];
    if n.kind != N_VARIABLE || n.first >= 0 || n.symbol != symbol || n.right < 0 { return false; }
    let rhs: const Node& = p.nodes[n.right];
    if rhs.kind != N_ARRAY || rhs.first >= 0 || rhs.right >= 0 || rhs.third >= 0 { return false; }
    if !cc_owner(p, s.type_id) || cc_image_type(p, s.type_id) || cc_self_run(p, s.type_id) { return false; }
    let t: const Type& = p.types[s.type_id];
    if t.kind != TY_ARRAY || (t.array_kind != A_GROW && t.array_kind != A_GROWSHRINK) { return false; }
    return cc_size_class(p, t.element) != 1;
}

fn cc_emit_init_chunk(p: Program&, mid_out: u8[>..]&, chunks_out: u8[>..]&, offsets: i64[>..]&, chunk_id: i64, cf: CcBody&, layout: const CcEmitLayout&) {
    cc_id(mid_out, "G_FN void g_init_chunk_", chunk_id); cc_text(mid_out, "(int64_t g_base);\n");
    offsets.push(chunks_out.len);
    cc_text(chunks_out, "#if G_IN_UNIT(   )\nGS_COLD_INIT G_FN void "); cc_id(chunks_out, "g_init_chunk_", chunk_id);
    cc_text(chunks_out, "(int64_t g_base){\ng_region_base=g_base;GWatermark g_watermarks["); cc_number(chunks_out, cf.region_peak + 1);
    cc_text(chunks_out, "];GActivation g_activation;\ng_activation_enter(&g_activation,g_base,"); cc_number(chunks_out, cf.region_peak);
    cc_text(chunks_out, ",g_watermarks);\n"); cc_sites(p, chunks_out, cf.sites, layout);
    chunks_out.append(cf.out); cc_text(chunks_out, "g_activation_leave(&g_activation);}\n");
    for id in cf.indirect { cc_undef(chunks_out, "g_v", id); }
    cc_text(chunks_out, "#endif\n");
}
fn cc_split_close_types(p: Program&, st: CcSplitUnitState&, packed_structs: const bool[:]) {
    var ti: i64 = 0;
    while ti < st.types.len {
        let tid = st.types[ti]; ti++;
        if tid < 0 || tid >= p.types.len || !cc_concrete(p, tid) { continue; }
        let t: const Type& = p.types[tid];
        if cc_relative_tail_struct(p, tid) {
            let tail_ty = p.nodes[t.tail].type_id;
            if tail_ty >= 0 && tail_ty < p.types.len { cc_split_intern_type(st, tail_ty); }
        } else if packed_structs[tid] && t.declaration >= 0 {
            var fld = p.nodes[t.declaration].first;
            while fld >= 0 {
                let fn_n: const Node& = p.nodes[fld];
                if (fn_n.flags & F_PAD) == 0 && fn_n.type_id >= 0 && fn_n.type_id < p.types.len {
                    cc_split_intern_type(st, fn_n.type_id);
                }
                fld = fn_n.next;
            }
        } else if t.kind == TY_TUPLE {
            var fld = t.first;
            while fld >= 0 {
                let ft = p.nodes[fld].type_id;
                if ft >= 0 && ft < p.types.len { cc_split_intern_type(st, ft); }
                fld = p.nodes[fld].next;
            }
        }
    }
}

fn cc_split_helper_allowed(p: Program&, used: const bool[:], id: i64, kind: i64, images: bool, physical: const bool[:]) -> bool {
    if id < 0 || id >= used.len || !used[id] || !cc_concrete(p, id) || p.types[id].kind == TY_VOID { return false; }
    if kind == CC_H_IMG_CODEC && !images { return false; }
    if kind == CC_H_IMG_CHECK && (!images || !ci_verifiable(p, id)) { return false; }
    if kind == CC_H_INIT && cc_region_width(p, id) == 0 { return false; }
    if kind == CC_H_MAP && cc_region_width(p, id) == 0 && !cc_self_run(p, id) { return false; }
    if kind == CC_H_PUB_CHAN && p.types[id].kind != TY_TUPLE { return false; }
    if kind == CC_H_PHYS_LOAD && (!images || id >= physical.len || !physical[id]) { return false; }
    if kind == CC_H_SELF_SKIP && !cc_self_relative_image(p, id) { return false; }
    return true;
}

fn cc_split_emit_pool_origin(p: Program&, out: u8[>..]&, sym: i64, definition: bool) {
    cc_id(out, "static GRef g_pool_origin_", sym); cc_text(out, "(void)");
    if !definition { cc_text(out, ";\n"); return; }
    cc_text(out, "{GRef base=g_ref(&"); cc_id(out, "g_s", sym); cc_text(out, ");\n");
    var array: i64 = p.symbols[sym].type_id;
    while cc_kind(p, array) == TY_REF { cc_text(out, "memcpy(&base,g_address(base),sizeof base);\n"); array = p.types[array].element; }
    cc_text(out, "return (GRef)((uintptr_t)g_element(base,"); cc_array_args(p, out, array); cc_text(out, ",0,1)-(uintptr_t)1);}\n");
}

fn cc_split_emit_image_bound(p: Program&, out: u8[>..]&, sym: i64, definition: bool) {
    out.format("static int64_t g_image_bound_", sym, "(void)");
    if !definition { out.append(";\n"); return; }
    out.format("{GRef base=g_ref(&g_s", sym, ");\n");
    var array: i64 = p.symbols[sym].type_id; var direct = true;
    while cc_kind(p, array) == TY_REF { out.append("memcpy(&base,g_address(base),sizeof base);\n"); array = p.types[array].element; direct = false; }
    if direct && cc_image_type(p, array) { out.append("base=g_ref(((GImage*)g_address(base))->base);\n"); }
    out.append("return g_len(base,"); ci_array_args(p, out, array); out.append(");}\n");
}

fn cc_split_assemble_unit(p: Program&, tbl: const CcSplitTable&, st: CcSplitUnitState&,
                          used: const bool[:], packed_structs: const bool[:], needs_env: const bool[:],
                          globals: const i32[:], physical: const bool[:], images: bool,
                          has_pools: bool, need_threads: bool, parallel_pool: bool, is_entry: bool,
                          init_chunk_count: i64, body_out: const u8[:],
                          done_need: u16[>..]&, sort_tmp: i32[>..]&, unit_out: u8[>..]&) {
    var protos_out: u8[>..] = []; var thunks_out: u8[>..] = [];
    var hdecls_out: u8[>..] = []; var hdefs_out: u8[>..] = [];
    var po_decls_out: u8[>..] = []; var po_defs_out: u8[>..] = [];
    var ib_decls_out: u8[>..] = []; var ib_defs_out: u8[>..] = [];
    var globs_out: u8[>..] = []; var typedefs_out: u8[>..] = [];
    var raw: u8[>..] = []; var raw2: u8[>..] = [];

    // 1. Prototypes & parallel thunks (sorted deterministically by stable fn ID).
    cc_split_sort_by_u64(st.fns, tbl.fn_stable, sort_tmp);
    for nid in st.fns {
        raw.clear();
        cc_emit_signature(p, raw, nid, needs_env);
        cc_text(raw, ";\n");
        cc_split_reset_locals(st);
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, protos_out, true);
    }
    cc_split_reset_locals(st);
    cc_split_sort_by_u64(st.thunks, tbl.fn_stable, sort_tmp);
    for target in st.thunks {
        raw.clear();
        cc_text(raw, "static void g_cpool_thunk_"); cc_number(raw, target);
        cc_text(raw, "(int64_t g_base,const void *g_raw,int64_t g_begin,int64_t g_end){int64_t g_sb=g_region_base;g_region_base=g_base;const GPoolCall2 *g_call=(const GPoolCall2*)g_raw;g_fn");
        cc_number(raw, target); cc_text(raw, "(g_call->ctx,g_call->out.base,g_call->out.len,g_begin,g_end);g_region_base=g_sb;}\n");
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, thunks_out, false);
    }
    cc_split_sort_by_u64(st.ov_thunks, tbl.fn_stable, sort_tmp);
    for target in st.ov_thunks {
        raw.clear();
        cc_text(raw, "static void g_cpool_ov_thunk_"); cc_number(raw, target);
        cc_text(raw, "(int64_t g_base,GRef g_ctx,GRef g_out){int64_t g_sb=g_region_base;g_region_base=g_base;g_fn");
        cc_number(raw, target); cc_text(raw, "(g_ctx,g_out);g_region_base=g_sb;}\n");
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, thunks_out, false);
    }

    // 2. Transitive demanded helper closure (in deterministic unit type order).
    var work: i64[>..] = [];
    var changed = true;
    while changed {
        changed = false;
        var ti: i64 = 0;
        while ti < st.types.len {
            let tid = st.types[ti]; ti++;
            let pending = st.need[tid] & (~done_need[tid]);
            if pending == 0 { continue; }
            for kind in 0..15 {
                let bit = (1 << kind) as u16;
                if (pending & bit) == 0 { continue; }
                done_need[tid] |= bit;
                if cc_split_helper_allowed(p, used, tid, kind, images, physical) {
                    work.push((tid << 4) | kind);
                }
            }
        }
        var wi: i64 = 0;
        while wi < work.len {
            let item = work[wi]; wi++;
            raw.clear(); raw2.clear();
            cc_emit_helper_item(p, raw, raw2, item >> 4, item & 15);
            if raw.len > 0 { cc_split_rewrite(p, tbl, st, raw, 0, raw.len, hdecls_out, false); }
            if raw2.len > 0 { cc_split_rewrite(p, tbl, st, raw2, 0, raw2.len, hdefs_out, false); }
            changed = true;
        }
        work.clear();
    }

    // 3. Pool origins & image bounds (sorted by stable global ID).
    cc_split_sort_by_u64(st.pool_origins, tbl.glob_stable, sort_tmp);
    for sym in st.pool_origins {
        raw.clear(); cc_split_emit_pool_origin(p, raw, sym, false);
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, po_decls_out, false);
        raw.clear(); cc_split_emit_pool_origin(p, raw, sym, true);
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, po_defs_out, false);
    }
    cc_split_sort_by_u64(st.image_bounds, tbl.glob_stable, sort_tmp);
    for sym in st.image_bounds {
        raw.clear(); cc_split_emit_image_bound(p, raw, sym, false);
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, ib_decls_out, false);
        raw.clear(); cc_split_emit_image_bound(p, raw, sym, true);
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, ib_defs_out, false);
    }

    // 4. Global declarations/definitions & component aliases.
    if is_entry {
        for sym in globals { cc_split_mark_glob(p, st, sym); }
        if parallel_pool { st.has_cpool = true; }
    }
    cc_split_sort_by_u64(st.globs, tbl.glob_stable, sort_tmp);
    for sym in st.globs {
        let s: const Symbol& = p.symbols[sym];
        if s.component_owner >= 0 || s.type_id < 0 || !cc_concrete(p, s.type_id) { continue; }
        raw.clear();
        cc_text(raw, "G_SHARED "); cc_storage_type(p, raw, s.type_id); cc_text(raw, " "); cc_id(raw, "g_s", sym); cc_text(raw, ";\n");
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, globs_out, false);
    }
    for sym in st.globs {
        let s: const Symbol& = p.symbols[sym];
        if s.component_owner < 0 || s.component < 0 { continue; }
        raw.clear();
        raw.format("#define g_s", sym, " (*(g_t", s.type_id, "*)g_component(g_ref(&g_s", s.component_owner, "),", cc_field_offset(p, p.symbols[s.component_owner].type_id, s.component), "))\n");
        cc_split_rewrite(p, tbl, st, raw, 0, raw.len, globs_out, false);
    }

    // 5. Minimal typedefs for this unit only (after closing transitive struct/tuple fields).
    cc_split_close_types(p, st, packed_structs);
    raw.clear();
    cc_emit_typedefs(p, raw, used, st.types, packed_structs);
    cc_split_rewrite(p, tbl, st, raw, 0, raw.len, typedefs_out, false);

    // 6. Assemble slim per-unit C source.
    unit_out.clear();
    cc_text(unit_out, "#ifndef _WIN32\n#define _GNU_SOURCE 1\n#endif\n#define G_EMBEDDED_STORAGE 1\n#define GS_SEPARATE_RUNTIME 1\n#define G_SPLIT 1\n#define G_IN_UNIT(s) 1\n#define G_FN __attribute__((visibility(\"hidden\")))\n");
    if is_entry {
        cc_text(unit_out, "#define G_SHARED __attribute__((visibility(\"hidden\")))\n#define G_INIT(value) =value\n");
    } else {
        cc_text(unit_out, "#define G_SHARED extern __attribute__((visibility(\"hidden\")))\n#define G_INIT(value)\n");
    }
    if p.stack_reserve > 0 { cc_text(unit_out, "#define GS_STACK_RESERVE "); cc_number(unit_out, p.stack_reserve); cc_text(unit_out, "ull\n"); }
    if p.debug { cc_text(unit_out, "#define GS_DEBUG 1\n"); }
    if p.unwinding { cc_text(unit_out, "#define GS_UNWINDING 1\n"); }
    if !has_pools { cc_text(unit_out, "#define G_NO_POOLS 1\n"); }
    cc_text(unit_out, "#if !defined(GS_STACK_STATS) || !GS_STACK_STATS\n#ifndef GS_NO_HIGH_WATER\n#define GS_NO_HIGH_WATER 1\n#endif\n#endif\n");
    if need_threads { cc_text(unit_out, "#define GS_NEED_THREADS 1\n"); }
    cc_text(unit_out, cc_runtime_header); cc_text(unit_out, "\n"); cc_text(unit_out, cc_copy);
    cc_text(unit_out, cc_runtime);
    if st.has_relative { cc_text(unit_out, cc_runtime_relative); }
    if st.has_pools { cc_text(unit_out, cc_runtime_pools); }
    cc_text(unit_out, "\n");
    if st.has_gloc || st.has_slice_pool {
        cc_text(unit_out, "typedef struct { const char *file; int line; } GLoc;\n");
        if st.has_slice_pool { cc_text(unit_out, cc_runtime_slice_pool); }
    }
    if st.has_images { cc_text(unit_out, cc_runtime_images); }
    if st.has_runs { cc_text(unit_out, cc_runtime_runs); }
    if need_threads { cc_text(unit_out, cc_runtime_workers); }
    if st.has_cpool { cc_text(unit_out, cc_runtime_compiler_parallel); }
    if st.has_editor { cc_text(unit_out, cc_runtime_compiler_editor); }
    if st.has_sha { cc_text(unit_out, cc_runtime_compiler_sha); }
    if st.has_watch || st.has_daemon || (is_entry && parallel_pool) { cc_text(unit_out, cc_runtime_compiler_watch); }
    if st.has_daemon || (is_entry && parallel_pool) { cc_text(unit_out, cc_runtime_compiler_daemon); }
    cc_text(unit_out, "G_FN void g_initialize(void);G_SHARED int g_initialized;G_SHARED int64_t g_global_regions;\n");
    if po_decls_out.len > 0 { unit_out.append(po_decls_out); }
    if typedefs_out.len > 0 { unit_out.append(typedefs_out); }
    if ib_decls_out.len > 0 { unit_out.append(ib_decls_out); }
    if globs_out.len > 0 { unit_out.append(globs_out); }
    if po_defs_out.len > 0 { unit_out.append(po_defs_out); }
    if ib_defs_out.len > 0 { unit_out.append(ib_defs_out); }
    if hdecls_out.len > 0 { unit_out.append(hdecls_out); }
    if hdefs_out.len > 0 { unit_out.append(hdefs_out); }
    if protos_out.len > 0 { unit_out.append(protos_out); }
    if thunks_out.len > 0 { unit_out.append(thunks_out); }
    if is_entry {
        for ci in 0..init_chunk_count {
            cc_id(unit_out, "G_FN void g_init_chunk_", ci); cc_text(unit_out, "(int64_t g_base);\n");
        }
    }
    unit_out.append(body_out);

    for tid in st.types { done_need[tid] = 0; }
}

fn cc_emit_split_units(p: Program&, split_dir: const u8[:], requested_units: i64,
                       emittable: const i32[:], globals: const i32[:], used: const bool[:],
                       used_types: const i32[:], packed_structs: const bool[:], needs_env: const bool[:],
                       dispatched: bool, buckets: const CcEmitBucket[:], serial_or_retry: const u8[:],
                       retries: const CcRetrySlice[:], guards: const CcGuard[:], tail_out: const u8[:],
                       init_chunk_count: i64, images: bool, has_pools: bool, need_threads: bool, parallel_pool: bool) -> bool {
    if !make_dir(split_dir) { return false; }

    // Locate each emittable function's raw C slice (identical across --jobs 1 and --jobs N).
    var fn_bidx: i32[>..] = []; fn_bidx.resize(emittable.len, -1);
    var fn_start: i64[>..] = []; fn_start.resize(emittable.len, 0);
    var fn_end: i64[>..] = []; fn_end.resize(emittable.len, 0);
    var fn_bytes_total: i64 = 0;
    if dispatched {
        var retry_cursor: i64 = 0;
        for bucket, bi in buckets {
            var b_off: i64 = 0;
            for result, i in bucket.results {
                let idx = bucket.first + i;
                if result.bytes == 0 {
                    let r: const CcRetrySlice& = retries[retry_cursor]; retry_cursor++;
                    fn_bidx[idx] = -1; fn_start[idx] = r.start; fn_end[idx] = r.start + r.len;
                    fn_bytes_total += r.len;
                } else {
                    fn_bidx[idx] = bi as i32; fn_start[idx] = b_off; fn_end[idx] = b_off + result.bytes;
                    b_off += result.bytes;
                    fn_bytes_total += result.bytes;
                }
            }
        }
    } else {
        for i in 0..emittable.len {
            let s = guards[i].start;
            let e = if i + 1 < emittable.len { guards[i + 1].start } else { serial_or_retry.len };
            fn_bidx[i] = -1; fn_start[i] = s; fn_end[i] = e;
            fn_bytes_total += e - s;
        }
    }

    var tbl = CcSplitTable {};
    cc_split_build_table(p, emittable, globals, needs_env, fn_start, fn_end, fn_bytes_total, requested_units, tbl);

    var physical: bool[>..] = [];
    if images {
        physical.resize(p.types.len, false);
        for id in used_types {
            if !cc_bounded_relative_image(p, id) { continue; }
            var field = p.nodes[p.types[id].declaration].first;
            while field >= 0 { let n: const Node& = p.nodes[field]; if (n.flags & F_PAD) == 0 { physical[n.type_id] = true; } field = n.next; }
        }
    }

    var path: u8[>..] = [];
    var manifest: u8[>..] = [];
    let dir_sep = split_dir.len > 0 && split_dir[split_dir.len - 1] != '/' && split_dir[split_dir.len - 1] != '\\';

    // 1. Write runtime.c (G_RUNTIME_UNIT).
    var rt_out: u8[>..] = [];
    generate_c_runtime(rt_out);
    path.clear(); path.append(split_dir); if dir_sep { path.push('/'); } path.append("runtime.c");
    if !write_file(path, rt_out) { return false; }
    manifest.append("runtime.c\n");

    // 2. Group emittable functions into buckets, sorted by ascending stable fn ID.
    let nb = tbl.num_buckets;
    var bucket_counts: i32[>..] = []; bucket_counts.resize(nb, 0);
    for bi in tbl.fn_bucket { bucket_counts[bi] += 1; }
    var bucket_offs: i32[>..] = []; bucket_offs.resize(nb + 1, 0);
    for b in 0..nb { bucket_offs[b + 1] = bucket_offs[b] + bucket_counts[b]; }
    var bucket_cursor: i32[>..] = []; bucket_cursor.resize(nb, 0);
    for b in 0..nb { bucket_cursor[b] = bucket_offs[b]; }
    var bucket_items: i32[>..] = []; bucket_items.resize(emittable.len, 0);
    for idx in 0..emittable.len {
        let b = tbl.fn_bucket[idx];
        let pos = bucket_cursor[b];
        bucket_items[pos] = idx as i32;
        bucket_cursor[b] = pos + 1;
    }

    var st = CcSplitUnitState {};
    cc_split_unit_init(st, p.nodes.len, p.symbols.len, p.types.len);
    var done_need: u16[>..] = []; done_need.resize(p.types.len, 0);
    var sort_tmp: i32[>..] = [];
    var body_out: u8[>..] = [];
    var unit_out: u8[>..] = [];

    // 3. Emit unit-entry.c (globals definition + g_initialize + init chunks + main/goose_init).
    cc_split_unit_reset(st);
    body_out.clear();
    cc_split_rewrite(p, tbl, st, tail_out, 0, tail_out.len, body_out, true);
    cc_split_assemble_unit(p, tbl, st, used, packed_structs, needs_env, globals, physical, images,
                           has_pools, need_threads, parallel_pool, true, init_chunk_count, body_out,
                           done_need, sort_tmp, unit_out);
    path.clear(); path.append(split_dir); if dir_sep { path.push('/'); } path.append("unit-entry.c");
    if !write_file(path, unit_out) { return false; }
    manifest.append("unit-entry.c\n");

    // 4. Emit unit-00.c .. unit-{nb-1}.c.
    var b_nodes: i32[>..] = [];
    var node_to_em: i32[>..] = []; node_to_em.resize(p.nodes.len, -1);
    for nid, idx in emittable { node_to_em[nid] = idx as i32; }
    for b in 0..nb {
        let bs = bucket_offs[b]; let be = bucket_offs[b + 1];
        if bs >= be { continue; }
        b_nodes.clear();
        for k in bs..be { b_nodes.push(emittable[bucket_items[k]]); }
        cc_split_sort_by_u64(b_nodes, tbl.fn_stable, sort_tmp);

        cc_split_unit_reset(st);
        body_out.clear();
        for nid in b_nodes {
            let em_idx = node_to_em[nid];
            let bi = fn_bidx[em_idx];
            var rs: i64 = 0; var re: i64 = 0;
            cc_split_reset_locals(st);
            if bi < 0 {
                cc_split_strip_guard(serial_or_retry, fn_start[em_idx], fn_end[em_idx], rs, re);
                cc_split_rewrite(p, tbl, st, serial_or_retry, rs, re, body_out, true);
            } else {
                cc_split_strip_guard(buckets[bi].bytes, fn_start[em_idx], fn_end[em_idx], rs, re);
                cc_split_rewrite(p, tbl, st, buckets[bi].bytes, rs, re, body_out, true);
            }
        }
        cc_split_assemble_unit(p, tbl, st, used, packed_structs, needs_env, globals, physical, images,
                               has_pools, need_threads, parallel_pool, false, 0, body_out,
                               done_need, sort_tmp, unit_out);
        var uname: u8[>..] = [];
        uname.append("unit-");
        if b < 10 { uname.push('0'); }
        uname.format(b);
        uname.append(".c");
        path.clear(); path.append(split_dir); if dir_sep { path.push('/'); } path.append(uname);
        if !write_file(path, unit_out) { return false; }
        manifest.append(uname); manifest.push('\n');
    }

    path.clear(); path.append(split_dir); if dir_sep { path.push('/'); } path.append("manifest.txt");
    return write_file(path, manifest);
}

fn generate_c(p: Program&, out: u8[>..]&) {
    generate_c_impl(p, out, "", 0);
}
fn generate_c_split(p: Program&, out: u8[>..]&, split_dir: const u8[:], requested_units: i64 = 0) -> bool {
    return generate_c_impl(p, out, split_dir, requested_units);
}
fn generate_c_impl(p: Program&, out: u8[>..]&, split_dir: const u8[:], requested_units: i64) -> bool {
    if p.diagnostics.len > 0 { return false; }
    if p.pointer_bytes != 8 { diagnose_at(p, 0, 0, 0, "c: native layouts require pointer_bytes = 8"); return false; }
    cc_warm_concrete_all(p);
    var emittable: i32[>..] = []; var exports: i32[>..] = []; var checked_fns: i32[>..] = [];
    var used: bool[>..] = []; used.resize(p.types.len, false); var used_types: i32[>..] = [];
    // Lowering introduces scalar counters, predicates, and conversion temps.
    for type_id in 0..TYPE_STRING + 1 { cc_use_type(p, used, used_types, type_id); }
    var natural_members = !p.library && !p.c_host;
    var nonlocal_returns = false; var defers_used = false; var captures_used = false; var threads = false;
    var images = false; var located_candidates = false; var has_pools = false;
    for id in 0..p.nodes.len {
        let n: const Node& = p.nodes[id]; let kind = n.kind;
        if (n.flags & F_REUSABLE) != 0 { has_pools = true; }
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE {
            p.nodes[id].flags &= ~(F_LOCATED | F_VALUE_USED);
            if (n.flags & F_EXPORT) != 0 { natural_members = false; }
            if (n.flags & (F_CHECKED | F_GENERIC)) == F_CHECKED {
                checked_fns.push(id as i32);
                if library_node(p, id) || (n.flags & F_EXTERN) != 0 && location_extern(p, id) { located_candidates = true; }
            }
            if cc_emittable(p, id) {
                emittable.push(id as i32);
                if (n.flags & F_EXPORT) != 0 { exports.push(id as i32); }
                if kind == N_FUNCTION_VALUE || node_captures(p, id) >= 0 || (n.flags & F_NONLOCAL) != 0 ||
                   n.symbol >= 0 && p.symbols[n.symbol].owner >= 0 { captures_used = true; }
            }
        }
        if (n.flags & F_CHECKED) != 0 {
            if kind >= N_INTEGER && kind <= N_EXPR_STMT || kind == N_BLOCK || kind == N_FUNCTION_VALUE || kind == N_VARIABLE ||
               kind == N_TUPLE || kind == N_CAST || kind == N_CONST_FOR || kind == N_RESULT { cc_use_type(p, used, used_types, n.type_id); }
            if kind == N_BINARY && n.aux >= 0 { cc_use_type(p, used, used_types, n.aux); }
            if kind == N_DEFER || kind == N_ASSIGN && n.integer == T_ASSIGN { defers_used = true; }
        }
        if kind == N_RETURN && (n.flags & F_NONLOCAL) != 0 { nonlocal_returns = true; }
        if kind == N_CAST && natural_members {
            if n.left < 0 || n.left >= p.nodes.len || cc_kind(p, n.type_id) == TY_REF ||
               cc_kind(p, p.nodes[n.left].type_id) == TY_REF { natural_members = false; }
        }
        if kind == N_CALL && n.symbol >= 0 {
            let symbol: const Symbol& = p.symbols[n.symbol];
            if (symbol.flags & S_BUILTIN) != 0 {
                if symbol.index >= 7 && symbol.index <= 13 { threads = true; }
                else if symbol.index == 16 || symbol.index == 18 { images = true; }
            }
        }
    }
    var globals: i32[>..] = []; var init_locals: i32[>..] = [];
    var binding_heads: i32[>..] = []; binding_heads.resize(p.nodes.len + 1, -1);
    var binding_next: i32[>..] = []; binding_next.resize(p.symbols.len, -1);
    var symbol_index = p.symbols.len;
    while symbol_index > 0 {
        symbol_index--;
        let s: const Symbol& = p.symbols[symbol_index];
        let owner = s.owner + 1;
        binding_next[symbol_index] = binding_heads[owner];
        binding_heads[owner] = symbol_index as i32;
    }
    for s, id in p.symbols {
        if (s.flags & S_GLOBAL) != 0 && s.component_owner < 0 { globals.push(id as i32); }
        else if s.owner < 0 && (s.flags & (S_GLOBAL | S_FUNCTION | S_TYPE | S_BUILTIN)) == 0 && cc_storage_binding(p, id) {
            captures_used = true;
            if (s.flags & S_PARAMETER) == 0 && cc_concrete(p, s.type_id) { init_locals.push(id as i32); }
        }
    }
    var needs_env: bool[>..] = [];
    let located = cc_analyze_functions(p, emittable, checked_fns, captures_used || nonlocal_returns, located_candidates, needs_env);
    // Nonlocal return and defer flags are assigned to the checked IR. Without
    // both, no cleanup frame is needed on a call's propagation path.
    if p.unwinding || p.leaving_marked || defers_used && nonlocal_returns { p.unwinding = mark_unwinding_functions(p); }
    if !p.unwinding && nonlocal_returns { mark_unwinding_functions(p, true); }
    p.leaving_marked = true;
    var plans: RegionFunction[>..] = []; var calls: RegionCall[>..] = []; var indices: i32[>..] = [];
    indices.resize(p.nodes.len, -1);
    for node in emittable {
        indices[node] = plans.len as i32; plans.push(RegionFunction { node: node, entry: true });
    }
    let initializer = plans.len; plans.push(RegionFunction { entry: true });
    var self_images = false;
    cc_used_types(p, used, used_types, emittable, indices);
    var has_self_runs = false; var has_relative = false;
    for id in used_types {
        let t: const Type& = p.types[id];
        if t.kind == TY_REF && t.length_storage >= 0 { natural_members = false; has_relative = true; }
        if (t.flags & F_REUSABLE) != 0 { has_pools = true; }
        if !images && (cc_image_type(p, id) || t.kind == TY_ARRAY && cc_size_class(p, t.element) == 1) { images = true; }
        if !has_self_runs && cc_self_run(p, id) { has_self_runs = true; }
    }
    if threads { images = true; }
    if images { has_relative = true; }
    var packed_structs: bool[>..] = []; var field_indices: i32[>..] = [];
    cc_compute_packed_structs(p, used_types, packed_structs, field_indices);
    cc_mark_env_struct_defaults(p, used_types, needs_env);
    var global_count = 0;
    for s in globals {
        global_count += cc_region_width(p, p.symbols[s].type_id);
        if cc_pool_mode(p, s) > 0 { global_count++; has_pools = true; }
    }
    let parallel_pool = cc_compiler_parallel_used(p); let need_threads = threads || parallel_pool;
    var has_dlopen = false; var has_located_extern = false;
    for id in emittable {
        let en: const Node& = p.nodes[id];
        if (en.flags & F_EXTERN) == 0 { continue; }
        if cc_dynamic(p, id) { has_dlopen = true; }
        if (en.flags & F_LOCATED) != 0 { has_located_extern = true; }
    }
    let use_split_emit = split_dir.len > 0 && !threads;
    let begin = out.len;
    if !use_split_emit {
    cc_text(out, "#ifndef _WIN32\n#define _GNU_SOURCE 1\n#endif\n#define G_EMBEDDED_STORAGE 1\n");
    // --stack-reserve is written into the C itself, as upstream writes a -D:
    // a run and a build see the same source.
    if p.stack_reserve > 0 { cc_text(out, "#define GS_STACK_RESERVE "); cc_number(out, p.stack_reserve); cc_text(out, "ull\n"); }
    if p.separate_runtime { cc_text(out, "#define GS_SEPARATE_RUNTIME 1\n"); }
    if p.debug { cc_text(out, "#define GS_DEBUG 1\n"); }
    if p.unwinding { cc_text(out, "#define GS_UNWINDING 1\n"); }
    if !has_pools { cc_text(out, "#define G_NO_POOLS 1\n"); }
    cc_text(out, "#if !defined(GS_STACK_STATS) || !GS_STACK_STATS\n#ifndef GS_NO_HIGH_WATER\n#define GS_NO_HIGH_WATER 1\n#endif\n#endif\n");
    cc_text(out, cc_runtime_units);
    if need_threads { cc_text(out, "#define GS_NEED_THREADS 1\n"); } cc_text(out, cc_runtime_header); cc_text(out, "\n"); cc_text(out, cc_copy);
    if !p.separate_runtime {
        cc_text(out, "#if !defined(GS_SEPARATE_RUNTIME) || defined(G_RUNTIME_UNIT)\n"); cc_text(out, cc_runtime_impl); cc_text(out, cc_runtime_threads);
        if has_dlopen { cc_loader_runtime(out); }
        cc_text(out, "#endif\n#ifdef G_RUNTIME_UNIT\n"); cc_text(out, cc_runtime_unit); cc_text(out, cc_runtime_storage_impl); cc_text(out, "#else /* program units */\n");
    } else {
        cc_text(out, "#ifndef G_RUNTIME_UNIT\n");
    }
    cc_text(out, cc_runtime);
    if !p.separate_runtime {
        cc_text(out, "\n#ifndef GS_SEPARATE_RUNTIME\n"); cc_text(out, cc_runtime_storage_impl); cc_text(out, "#endif\n");
    }
    if has_relative { cc_text(out, cc_runtime_relative); }
    if has_pools { cc_text(out, cc_runtime_pools); }
    cc_text(out, "\n");
    if located {
        cc_text(out, "typedef struct { const char *file; int line; } GLoc;\n");
        if has_located_extern { cc_text(out, cc_runtime_slice_pool); }
    }
    if images { cc_text(out, cc_runtime_images); }
    if has_self_runs { cc_text(out, cc_runtime_runs); }
    if need_threads { cc_text(out, cc_runtime_workers); }
    if parallel_pool { cc_text(out, cc_runtime_compiler_parallel); cc_text(out, cc_runtime_compiler_editor); cc_text(out, cc_runtime_compiler_sha); cc_text(out, cc_runtime_compiler_watch); cc_text(out, cc_runtime_compiler_daemon); }
    cc_text(out, "G_FN void g_initialize(void);G_SHARED int g_initialized;G_SHARED int64_t g_global_regions;\n");
    cc_pool_origins(p, out, used_types); cc_emit_typedefs(p, out, used, used_types, packed_structs);
    cc_text(out, "/* GOOSE_C_HEADERS */\n");
    if images { cc_index_lengths(p, out, used_types); }
    }
    var mid_out: u8[>..] = [];
    var links: CcLink[>..] = [];
    for node in emittable {
        links.push(CcLink { offset: mid_out.len }); cc_text(mid_out, "#if G_LOCAL(   ,   ,   )\n"); cc_id(mid_out, "#define G_L", node); cc_text(mid_out, " static\n#else\n");
        cc_id(mid_out, "#define G_L", node); cc_text(mid_out, " G_FN\n#endif\n"); cc_emit_signature(p, mid_out, node, needs_env); cc_text(mid_out, ";\n");
    }
    let mid_shared = mid_out.len;
    var queue_keys: i32[>..] = [];
    if threads {
        cc_thread_queue_keys(p, queue_keys);
        cc_thread_emit_globals(p, mid_out); cc_thread_emit_queue_ops(mid_out, queue_keys, 0); cc_thread_emit_workers(p, mid_out);
    } else {
        for symbol in globals {
            let s: const Symbol& = p.symbols[symbol];
            if s.type_id < 0 || !cc_concrete(p, s.type_id) { cc_fail(p, s.node, "c: global lacks a concrete type"); continue; }
            cc_text(mid_out, "G_SHARED "); cc_storage_type(p, mid_out, s.type_id); cc_text(mid_out, " "); cc_id(mid_out, "g_s", symbol); cc_text(mid_out, ";\n");
        }
    }
    cc_component_aliases(p, mid_out);
    cc_pool_origins(p, mid_out, used_types, true);
    if images { cc_index_lengths(p, mid_out, used_types, true); }
    var parallel_ranges: i32[>..] = [];
    if parallel_pool {
        parallel_ranges.resize(p.nodes.len, -1);
        var emitted_thunks: i64[>..] = [];
        for node in emittable {
            let target = cc_parallel_find_range(p, emittable, needs_env, node);
            if target < 0 { continue; }
            parallel_ranges[node] = target as i32;
            var dup = false;
            for seen in emitted_thunks { if seen == target { dup = true; break; } }
            if !dup {
                emitted_thunks.push(target);
                if cc_parallel_is_overlap(p, node) {
                    cc_text(mid_out, "static void g_cpool_ov_thunk_"); cc_number(mid_out, target);
                    cc_text(mid_out, "(int64_t g_base,GRef g_ctx,GRef g_out){int64_t g_sb=g_region_base;g_region_base=g_base;g_fn");
                    cc_number(mid_out, target); cc_text(mid_out, "(g_ctx,g_out);g_region_base=g_sb;}\n");
                } else {
                    cc_text(mid_out, "static void g_cpool_thunk_"); cc_number(mid_out, target);
                    cc_text(mid_out, "(int64_t g_base,const void *g_raw,int64_t g_begin,int64_t g_end){int64_t g_sb=g_region_base;g_region_base=g_base;const GPoolCall2 *g_call=(const GPoolCall2*)g_raw;g_fn");
                    cc_number(mid_out, target); cc_text(mid_out, "(g_call->ctx,g_call->out.base,g_call->out.len,g_begin,g_end);g_region_base=g_sb;}\n");
                }
            }
        }
    }
    var guards: CcGuard[>..] = []; var names: i32[>..] = [];
    let parallel_emit = p.jobs > 1 && emittable.len >= 32;
    if parallel_emit { cc_warm_emit_types(p, used_types); }
    // Source locations repeat the same C literal for each checked operation.
    var path_text: u8[>..] = []; var path_offsets: CcPathOffset[>..] = [CcPathOffset { offset: 0 }];
    for source in p.sources {
        cc_bytes(path_text, p.text[source.path_start..source.path_start + source.path_len]);
        path_offsets.push(CcPathOffset { offset: path_text.len });
    }
    let layout = CcEmitLayout { packed_structs: packed_structs, field_indices: field_indices, needs_env: needs_env,
        emittable: emittable, path_text: path_text, path_offsets: path_offsets, threads: threads };
    let setup = CcEmitSetup { functions: emittable, heads: binding_heads, next_symbol: binding_next,
        layout: layout, exports: exports, ranges: parallel_ranges,
        parallel_pool: parallel_pool, natural_members: natural_members, has_self_runs: has_self_runs };
    var records: CcEmitResult[>..] = []; var bytes: u8[>..] = [];
    var edges: RegionCall[>..] = []; var refs: i32[>..] = []; var helper_buf: i32[>..] = [];
    var buckets: CcEmitBucket[>..] = [];
    var serial_or_retry: u8[>..] = []; var retries: CcRetrySlice[>..] = [];
    var dispatched = false;
    if parallel_emit {
        let count = min(p.jobs * 4, emittable.len);
        let per_bucket = (emittable.len + count - 1) / count;
        let byte_cap = 65536 + p.nodes.len * 96 / count;
        let edge_cap = 256 + p.nodes.len / (8 * count);
        let name_cap = edge_cap * 2;
        let helper_cap = 2048 + p.types.len / count;
        gp_grow_cc_results(records, emittable.len);
        gp_grow_u8(bytes, byte_cap * count);
        gp_grow_cc_edges(edges, edge_cap * count);
        gp_grow_cc_names(refs, name_cap * count);
        gp_grow_cc_names(helper_buf, helper_cap * count);
        var first = 0;
        while first < emittable.len {
            let end = min(first + per_bucket, emittable.len);
            let b = buckets.len;
            buckets.push(CcEmitBucket { first: first, results: records[first..end], bytes: bytes[b * byte_cap..(b + 1) * byte_cap],
                edges: edges[b * edge_cap..(b + 1) * edge_cap], names: refs[b * name_cap..(b + 1) * name_cap],
                helpers: helper_buf[b * helper_cap..(b + 1) * helper_cap] });
            first = end;
        }
        let ctx = CcEmitCtx { program: p, setup: setup };
        dispatched = gp_cgen_dispatch(p.jobs, ctx, buckets);
    }
    if dispatched {
        cc_collect_buckets(p, setup, buckets, serial_or_retry, retries, plans, calls, self_images, names);
    } else {
        var sink = CcDiagnosticSink { messages: p.messages, diagnostics: p.diagnostics };
        var emit_sc = CcBodyScratch {};
        for index in 0..emittable.len {
            guards.push(CcGuard { start: serial_or_retry.len });
            let node = emittable[index]; var range = -1;
            if parallel_pool { range = parallel_ranges[node]; }
            let peak = cc_emit_function(p, serial_or_retry, node, index, calls, self_images, natural_members, has_self_runs,
                binding_heads, binding_next, layout, exports, emit_sc, parallel_pool, range, sink);
            plans[index].own = peak;
        }
    }
    var scratch = CcBodyScratch {};
    let initialization = scratch.body;
    var f = CcBody { out: initialization, exits: scratch.exits, work: scratch.work, natural_members: natural_members, has_self_runs: has_self_runs, function_index: initializer, calls: calls,
        temp_regions: scratch.temp_regions, destinations: scratch.destinations, receiving: scratch.receiving, fills: scratch.fills, indirect: scratch.indirect, channels: scratch.channels, cursors: scratch.cursors, slice_cursors: scratch.slice_cursors, abandons: scratch.abandons, self_images: self_images, defers: scratch.defers, sites: scratch.sites, origins: scratch.origins, stages: scratch.stages, pub_stack: scratch.pub_stack, layout: layout };
    for symbol in init_locals {
        let s: const Symbol& = p.symbols[symbol];
        if cc_indirect(p, s.type_id) { cc_fixed(initialization, s.type_id, "g_s", symbol); }
        else { cc_storage_type(p, initialization, s.type_id); cc_text(initialization, " "); cc_id(initialization, "g_s", symbol); cc_text(initialization, "="); cc_zero_initializer(p, initialization, s.type_id); cc_text(initialization, ";\n"); }
    }
    if p.library || p.c_host {
        if threads { cc_text(initialization, "memset(&g_main_globals,0,sizeof(g_main_globals));\n"); }
        else {
            for symbol in globals {
                cc_text(initialization, "memset(&"); cc_id(initialization, "g_s", symbol);
                cc_text(initialization, ",0,sizeof("); cc_id(initialization, "g_s", symbol); cc_text(initialization, "));\n");
            }
        }
    }
    // Reserve pool element bases before any initializer can cache one.
    var addressed: bool[>..] = []; addressed.resize(p.symbols.len, false);
    for id in used_types {
        let t = p.types[id];
        if t.kind == TY_REF && t.length_storage >= 0 && t.pool >= 0 && (p.symbols[t.pool].flags & S_GLOBAL) != 0 { addressed[t.pool] = true; }
    }
    var slot = 0;
    for symbol in globals {
        let tid = p.symbols[symbol].type_id;
        cc_bind_root(p, initialization, tid, "g_s", symbol, true);
        let width = cc_region_width(p, tid); if width == 0 { continue; }
        cc_id(initialization, "g_init_", tid); cc_text(initialization, "(g_ref(&"); cc_id(initialization, "g_s", symbol);
        cc_text(initialization, "),"); cc_number(initialization, slot); cc_text(initialization, ");\n"); slot += width;
        let mode = cc_pool_mode(p, symbol);
        if mode > 0 {
            cc_id(initialization, "g_pool_init(g_ref(&g_s", symbol); cc_text(initialization, "),"); cc_number(initialization, slot); cc_text(initialization, ",");
            cc_number(initialization, mode); cc_text(initialization, ");\n"); slot++;
        }
    }
    for used_pool, symbol in addressed {
        if used_pool && cc_owner(p, p.symbols[symbol].type_id) {
            initialization.format("g_array_place(g_ref(&g_s", symbol, "));\n");
        }
    }
    var init_chunks_out: u8[>..] = [];
    var init_chunk_offsets: i64[>..] = [];
    var init_peak: i64 = 0;
    if init_locals.len > 0 {
        for symbol in globals {
            if p.symbols[symbol].node < 0 || cc_empty_global_owner_init(p, symbol) { continue; }
            cc_variable(p, f, p.symbols[symbol].node);
        }
        init_peak = f.region_peak;
    } else {
        var chunk_scratch = CcBodyScratch {};
        var cf = CcBody { out: chunk_scratch.body, exits: chunk_scratch.exits, work: chunk_scratch.work, natural_members: natural_members, has_self_runs: has_self_runs, function_index: initializer, calls: calls,
            temp_regions: chunk_scratch.temp_regions, destinations: chunk_scratch.destinations, receiving: chunk_scratch.receiving, fills: chunk_scratch.fills, indirect: chunk_scratch.indirect, channels: chunk_scratch.channels, cursors: chunk_scratch.cursors, slice_cursors: chunk_scratch.slice_cursors, abandons: chunk_scratch.abandons, self_images: self_images, defers: chunk_scratch.defers, sites: chunk_scratch.sites, origins: chunk_scratch.origins, stages: chunk_scratch.stages, pub_stack: chunk_scratch.pub_stack, layout: layout };
        var emitted_chunks = 0;
        for symbol in globals {
            if p.symbols[symbol].node < 0 || cc_empty_global_owner_init(p, symbol) { continue; }
            cc_variable(p, cf, p.symbols[symbol].node);
            if cf.out.len >= 24576 {
                if cf.region_peak > init_peak { init_peak = cf.region_peak; }
                cc_emit_init_chunk(p, mid_out, init_chunks_out, init_chunk_offsets, emitted_chunks, cf, layout);
                emitted_chunks++;
                cc_scratch_reset(chunk_scratch);
                cf.region_peak = 0; cf.region_live = 0; cf.serial = 0;
            }
        }
        if cf.out.len > 0 {
            if cf.region_peak > init_peak { init_peak = cf.region_peak; }
            if emitted_chunks > 0 {
                cc_emit_init_chunk(p, mid_out, init_chunks_out, init_chunk_offsets, emitted_chunks, cf, layout);
                emitted_chunks++;
            } else {
                for id in cf.indirect { f.indirect.push(id); }
                for site in cf.sites { f.sites.push(site); }
                f.region_peak = cf.region_peak;
                initialization.append(cf.out);
            }
        }
        for k in 0..emitted_chunks {
            cc_id(initialization, "g_init_chunk_", k); cc_text(initialization, "(g_base);\n");
        }
    }
    plans[initializer].own = init_peak;
    // Workers record callee nodes. Resolve them once the ordered graph has
    // been assembled, keeping the exact subsequence of emittable callees.
    var edge_count = 0;
    for edge in calls {
        if edge.callee >= indices.len { continue; }
        let callee = indices[edge.callee]; if callee < 0 { continue; }
        calls[edge_count] = edge; calls[edge_count].callee = callee;
        edge_count++;
    }
    calls.resize(edge_count);
    var stack: i64[>..] = []; var members: i64[>..] = [];
    var graph = RegionGraph { functions: plans, calls: calls, stack: stack, members: members };
    let bound = region_bound(p, graph, global_count); var snapshots = 0;
    if threads { for n, node in p.nodes { if cc_thread_function(p, node) { let count = cc_thread_regions(p, node); if count > snapshots { snapshots = count; } } } }
    var tail_out: u8[>..] = [];
    if init_chunks_out.len > 0 { tail_out.append(init_chunks_out); }
    let init_main_offset = tail_out.len;
    cc_text(tail_out, "#if G_IN_UNIT(   )\n");
    cc_text(tail_out, "GS_COLD_INIT G_FN void g_initialize(void){if(g_initialized)return;g_initialized=1;g_global_regions="); cc_number(tail_out, global_count);
    if threads { cc_text(tail_out, ";g_worker_regions="); cc_number(tail_out, bound); }
    cc_text(tail_out, ";g_runtime_start(g_argc,g_argv,"); cc_number(tail_out, bound); cc_text(tail_out, ",");
    var worker_bound = 0; if threads { worker_bound = bound + snapshots; }
    if parallel_pool && bound > worker_bound { worker_bound = bound; }
    cc_number(tail_out, worker_bound);
    cc_text(tail_out, ");int64_t g_base=g_global_regions;g_region_base=g_base;\n");
    if has_dlopen { cc_bind_libraries(p, tail_out, emittable); }
    if parallel_pool { cc_text(tail_out, "g_cpool_init("); cc_number(tail_out, worker_bound); cc_text(tail_out, ");\n"); }
    if threads { cc_text(tail_out, "gs_gl=&g_main_globals;\n"); cc_thread_emit_queue_ops(tail_out, queue_keys, 1); }
    cc_text(tail_out, "GWatermark g_watermarks["); cc_number(tail_out, f.region_peak + 1); cc_text(tail_out, "];GActivation g_activation;\n");
    cc_text(tail_out, "g_activation_enter(&g_activation,g_base,"); cc_number(tail_out, f.region_peak); cc_text(tail_out, ",g_watermarks);\n");
    cc_sites(p, tail_out, f.sites, layout); cc_text(tail_out, initialization); cc_text(tail_out, "g_activation_leave(&g_activation);}\n");
    for id in f.indirect { cc_undef(tail_out, "g_v", id); }
    for symbol in init_locals {
        if cc_indirect(p, p.symbols[symbol].type_id) { cc_undef(tail_out, "g_s", symbol); }
    }
    if p.library || p.c_host {
        if p.shared { cc_text(tail_out, "#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"); }
        cc_text(tail_out, "void goose_init(int argc,char **argv){if(g_initialized)return;g_argc=argc;g_argv=argv;g_in_goose=1;g_initialize();");
        if p.entry >= 0 && cc_emittable(p, p.entry) {
            cc_id(tail_out, "g_fn", p.entry);
            if needs_env[p.entry] { cc_text(tail_out, "(NULL);"); }
            else { cc_text(tail_out, "();"); }
        }
        cc_text(tail_out, "g_in_goose=0;}\n");
        if p.shared { cc_text(tail_out, "#ifdef _WIN32\n__declspec(dllexport)\n#endif\n"); }
        cc_text(tail_out, "void goose_exit(void){if(!g_initialized)return;g_in_goose=0;");
        if parallel_pool { cc_text(tail_out, "g_cpool_shutdown();"); }
        cc_text(tail_out, "g_host_stop();");
        if threads { cc_thread_emit_queue_ops(tail_out, queue_keys, 2); }
        cc_text(tail_out, "g_initialized=0;}\n");
    } else {
        if p.entry < 0 || !cc_emittable(p, p.entry) { diagnose_at(p, 0, 0, 0, "c: program has no checked concrete entry function"); }
        else {
            cc_text(tail_out, "int main(int argc,char **argv){g_raise_main_stack();g_argc=argc;g_argv=argv;g_in_goose=1;g_initialize();");
            let result = cc_function_result(p, p.entry);
            if cc_kind(p, result) == TY_INT { cc_text(tail_out, "int g_rc=(int)"); }
            cc_id(tail_out, "g_fn", p.entry);
            if needs_env[p.entry] { cc_text(tail_out, "(NULL);"); }
            else { cc_text(tail_out, "();"); }
            if cc_kind(p, result) == TY_INT { cc_text(tail_out, "g_in_goose=0;return g_rc;"); }
            else { cc_text(tail_out, "g_in_goose=0;return 0;"); } cc_text(tail_out, "}\n");
        }
    }
    cc_text(tail_out, "#endif\n");
    if self_images {
        for node in emittable {
            if (p.nodes[node].flags & F_NONLOCAL) != 0 { cc_fail(p, node, "c: self-image construction with nonlocal exits requires partial-destination handling"); }
        }
    }
    if p.diagnostics.len > 0 { out.resize(begin); return false; }
    if use_split_emit {
        if cc_emit_split_units(p, split_dir, requested_units, emittable, globals, used, used_types,
                               packed_structs, needs_env, dispatched, buckets, serial_or_retry,
                               retries, guards, tail_out, init_chunk_offsets.len, images, has_pools,
                               need_threads, parallel_pool) {
            out.resize(begin);
            return true;
        }
        diagnose_at(p, 0, 0, 0, "c: cannot write split C units");
        out.resize(begin);
        return false;
    }
    var global_images_out: u8[>..] = [];
    if images && threads {
        var static_types: bool[>..] = []; cc_thread_static_types(p, static_types);
        cc_global_image_emit(p, global_images_out, static_types);
    }
    cc_emit_demanded_helpers(p, out, used, used_types, mid_out, tail_out, global_images_out, dispatched, buckets, serial_or_retry, images);
    var fn_bytes_total: i64 = 0;
    if dispatched {
        var rc_sz = 0;
        for bucket in buckets {
            for result in bucket.results {
                if result.bytes == 0 { fn_bytes_total += retries[rc_sz].len; rc_sz++; }
                else { fn_bytes_total += result.bytes; }
            }
        }
    } else {
        fn_bytes_total = serial_or_retry.len;
    }
    var cur_out = out.len;
    let final_out_len = cur_out + global_images_out.len + mid_out.len + fn_bytes_total + tail_out.len;
    gp_grow_u8(out, final_out_len);
    if global_images_out.len > 0 {
        copy_from(out[cur_out..cur_out + global_images_out.len], global_images_out[..]);
        cur_out += global_images_out.len;
    }
    let mid_base = cur_out;
    for k in 0..links.len { links[k].offset += mid_base; }
    let shared = mid_base + mid_shared;
    if mid_out.len > 0 {
        copy_from(out[cur_out..cur_out + mid_out.len], mid_out[..]);
        cur_out += mid_out.len;
    }
    let functions = cur_out;
    if dispatched {
        var retry_cursor = 0;
        for bucket in buckets {
            var run_start = 0; var run_end = 0;
            for result in bucket.results {
                if result.bytes == 0 {
                    if run_end > run_start {
                        let span = run_end - run_start;
                        copy_from(out[cur_out..cur_out + span], bucket.bytes[run_start..run_end]);
                        cur_out += span;
                        run_start = run_end;
                    }
                    let r: const CcRetrySlice& = retries[retry_cursor]; retry_cursor++;
                    guards.push(CcGuard { start: cur_out });
                    if r.len > 0 {
                        copy_from(out[cur_out..cur_out + r.len], serial_or_retry[r.start..r.start + r.len]);
                        cur_out += r.len;
                    }
                } else {
                    guards.push(CcGuard { start: cur_out + (run_end - run_start), name_count: result.names });
                    run_end += result.bytes;
                }
            }
            if run_end > run_start {
                let span = run_end - run_start;
                copy_from(out[cur_out..cur_out + span], bucket.bytes[run_start..run_end]);
                cur_out += span;
            }
        }
    } else {
        for k in 0..guards.len { guards[k].start += functions; }
        if serial_or_retry.len > 0 {
            copy_from(out[cur_out..cur_out + serial_or_retry.len], serial_or_retry[..]);
            cur_out += serial_or_retry.len;
        }
    }
    let tail_base = cur_out;
    let init_chunk_total = init_chunk_offsets.len;
    for off, ci in init_chunk_offsets {
        guards.push(CcGuard { start: tail_base + off, init_chunk: ci, init_chunks: init_chunk_total });
    }
    guards.push(CcGuard { start: tail_base + init_main_offset });
    if tail_out.len > 0 {
        copy_from(out[cur_out..cur_out + tail_out.len], tail_out[..]);
        cur_out += tail_out.len;
    }
    cc_number_units(out, guards, links, shared, functions, indices, names);
    cc_text(out, "#endif\n");
    return false;
}

fn cc_literal_array_args(p: Program&, out: u8[>..]&, type_id: i64, width: bool = true) {
    if cc_kind(p, type_id) != TY_SLICE { cc_array_args(p, out, type_id, width); return; }
    cc_text(out, "3,-1,0");
    if width { cc_text(out, ","); cc_number(out, cc_frame_size(p, p.types[type_id].element)); }
}
fn cc_equal_fields(p: Program&, out: u8[>..]&, type_id: i64, first: i64) {
    if cc_bounded_relative_image(p, type_id) {
        out.append("const uint8_t *ac=a.base,*bc=b.base;\n"); var field = first;
        while field >= 0 {
            let n = p.nodes[field];
            if (n.flags & F_PAD) != 0 && n.aux == 0 { field = n.next; continue; }
            var width = node_layout_aux(p, field, n.aux);
            if (n.flags & F_PAD) == 0 {
                out.format("if(!g_equal_", n.type_id, "(g_physical_load_", n.type_id, "(ac,a.end),g_physical_load_", n.type_id, "(bc,b.end)))return 0;\n");
                width = cc_physical_cell_width(p, n.type_id);
            }
            out.format("ac=g_relative_cell_skip(ac,a.end,", width, ");bc=g_relative_cell_skip(bc,b.end,", width, ");\n"); field = n.next;
        }
        return;
    }
    if cc_image_type(p, type_id) {
        cc_text(out, "const uint8_t *ac=a.base,*bc=b.base;\n"); var field = first;
        while field >= 0 {
            let n = p.nodes[field];
            if (n.flags & F_PAD) != 0 { let padding = node_layout_aux(p, field, n.aux); out.format("ac+=", padding, ";bc+=", padding, ";\n"); }
            else {
                let load_name = cc_physical_load_name(p, n.type_id);
                out.format("if(!g_equal_", n.type_id, "(", load_name, n.type_id, "(g_ref(ac)),", load_name, n.type_id, "(g_ref(bc))))return 0;ac=g_physical_skip_", n.type_id, "(ac);bc=g_physical_skip_", n.type_id, "(bc);\n");
            }
            field = n.next;
        }
        return;
    }
    var field = first;
    while field >= 0 {
        let n = p.nodes[field];
        if (n.flags & F_PAD) == 0 {
            let rel_pref = cc_relative_tail_struct(p, type_id) && field != p.types[type_id].tail;
            let fn_off = if rel_pref { "g_moving(" } else if root_struct_type(p, type_id) { "g_component(" } else { "g_offset(" };
            let off_val = if rel_pref { n.integer } else { cc_field_offset(p, type_id, field) };
            if cc_relative_cell(p, n.type_id) && p.types[n.type_id].pool >= 0 && p.types[n.type_id].length_storage > 0 {
                cc_text(out, "if(memcmp(g_address("); cc_text(out, fn_off); cc_text(out, "g_ref(&a),"); cc_number(out, off_val);
                cc_text(out, ")),g_address("); cc_text(out, fn_off); cc_text(out, "g_ref(&b),"); cc_number(out, off_val);
                cc_text(out, ")),"); cc_number(out, p.types[n.type_id].length_storage); cc_text(out, "))return 0;\n");
                field = n.next; continue;
            }
            cc_text(out, "if(!"); cc_id(out, "g_equal_", n.type_id); cc_text(out, "(");
            cc_id(out, "g_native_load_", n.type_id); cc_text(out, "("); cc_text(out, fn_off); cc_text(out, "g_ref(&a),"); cc_number(out, off_val); cc_text(out, ")),");
            cc_id(out, "g_native_load_", n.type_id); cc_text(out, "("); cc_text(out, fn_off); cc_text(out, "g_ref(&b),"); cc_number(out, off_val); cc_text(out, "))))return 0;\n");
        }
        field = n.next;
    }
}
fn cc_emit_equal(p: Program&, out: u8[>..]&, id: i64) {
    let t = p.types[id]; if !cc_concrete(p, id) || t.kind == TY_VOID { return; }
    cc_text(out, "static int "); cc_helper_name(p, out, "g_equal_", id); cc_text(out, "("); cc_helper_value(p, out, id, "a"); cc_text(out, ","); cc_helper_value(p, out, id, "b"); cc_text(out, "){\n"); cc_helper_alias(p, out, id, "a"); cc_helper_alias(p, out, id, "b");
    if t.kind == TY_ARRAY || t.kind == TY_SLICE {
        cc_text(out, "GRef ar=g_ref("); if cc_image_type(p, id) { cc_text(out, "a.base"); } else { cc_text(out, "&a"); } cc_text(out, "),br=g_ref("); if cc_image_type(p, id) { cc_text(out, "b.base"); } else { cc_text(out, "&b"); } cc_text(out, ");int64_t n=g_len(ar,"); cc_array_args(p, out, id, false); cc_text(out, ");if(n!=g_len(br,"); cc_array_args(p, out, id, false); cc_text(out, "))return 0;\n");
        if cc_size_class(p, t.element) == 1 {
            cc_text(out, "const uint8_t *ac=g_address(g_element(ar,"); cc_array_args(p, out, id); cc_text(out, ",0,1)),*bc=g_address(g_element(br,"); cc_array_args(p, out, id); cc_text(out, ",0,1));\n");
            out.format("for(int64_t i=0;i<n;i++){if(!g_equal_", t.element, "(", cc_physical_load_name(p, t.element), t.element, "(g_ref(ac)),", cc_physical_load_name(p, t.element), t.element, "(g_ref(bc))))return 0;ac=g_physical_skip_", t.element, "(ac);bc=g_physical_skip_", t.element, "(bc);}return 1;}\n");
            cc_helper_alias(p, out, id, "a", true); cc_helper_alias(p, out, id, "b", true); return;
        }
        cc_text(out, "for(int64_t i=0;i<n;i++){if(");
        if cc_relative_cell(p, t.element) && p.types[t.element].pool >= 0 && p.types[t.element].length_storage > 0 {
            cc_text(out, "memcmp(g_address(g_element(ar,"); cc_array_args(p, out, id); cc_text(out, ",i,0)),g_address(g_element(br,");
            cc_array_args(p, out, id); cc_text(out, ",i,0)),"); cc_number(out, p.types[t.element].length_storage); cc_text(out, "))return 0;}return 1;\n");
            cc_text(out, "}\n"); cc_helper_alias(p, out, id, "a", true); cc_helper_alias(p, out, id, "b", true); return;
        }
        cc_text(out, "!"); cc_id(out, "g_equal_", t.element); cc_text(out, "("); cc_id(out, "g_load_", t.element); cc_text(out, "(g_element(ar,"); cc_array_args(p, out, id); cc_text(out, ",i,0)),");
        cc_id(out, "g_load_", t.element); cc_text(out, "(g_element(br,"); cc_array_args(p, out, id); cc_text(out, ",i,0))))return 0;}return 1;\n");
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        cc_equal_fields(p, out, id, p.nodes[t.declaration].first); cc_text(out, "return 1;\n");
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        cc_text(out, "uint64_t tag=g_read_length("); if cc_image_type(p, id) { cc_text(out, "a.base,"); } else { cc_text(out, "&a,"); } cc_number(out, t.length_storage); cc_text(out, ");if(tag!=g_read_length("); if cc_image_type(p, id) { cc_text(out, "b.base,"); } else { cc_text(out, "&b,"); } cc_number(out, t.length_storage); cc_text(out, "))return 0;switch(tag){\n");
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id;
            cc_text(out, "case "); cc_number(out, p.nodes[variant].integer); cc_text(out, ":return "); cc_id(out, "g_equal_", payload); cc_text(out, "(");
            if cc_image_type(p, id) { cc_id(out, "g_load_", payload); } else { cc_id(out, "g_native_load_", payload); } cc_text(out, "(g_offset("); if cc_image_type(p, id) { cc_text(out, "g_ref(a.base),"); } else { cc_text(out, "g_ref(&a),"); } cc_number(out, t.length_storage); cc_text(out, "))," );
            if cc_image_type(p, id) { cc_id(out, "g_load_", payload); } else { cc_id(out, "g_native_load_", payload); } cc_text(out, "(g_offset("); if cc_image_type(p, id) { cc_text(out, "g_ref(b.base),"); } else { cc_text(out, "g_ref(&b),"); } cc_number(out, t.length_storage); cc_text(out, ")));\n");
            variant = p.nodes[variant].next;
        }
        cc_text(out, "default:g_panic(\"corrupt ADT tag\");}return 0;\n");
    } else if t.kind == TY_TUPLE {
        var field = t.first; var index = 0;
        while field >= 0 {
            cc_text(out, "if(!"); cc_id(out, "g_equal_", p.nodes[field].type_id); cc_text(out, "("); cc_id(out, "a.f", index); cc_text(out, ","); cc_id(out, "b.f", index); cc_text(out, "))return 0;\n");
            index++; field = p.nodes[field].next;
        }
        cc_text(out, "return 1;\n");
    } else if t.kind == TY_REF { cc_text(out, "return g_nullable_address(a)==g_nullable_address(b);\n"); }
    else { cc_text(out, "return a==b;\n"); }
    cc_text(out, "}\n"); cc_helper_alias(p, out, id, "a", true); cc_helper_alias(p, out, id, "b", true);
}

fn cc_emit_nested(p: Program&, out: u8[>..]&, id: i64) {
    let t = p.types[id]; if !cc_concrete(p, id) || t.kind == TY_VOID { return; }
    cc_text(out, "static void "); cc_helper_name(p, out, "g_nested_", id); cc_text(out, "(GArray *out,"); cc_helper_value(p, out, id, "v"); cc_text(out, "){\n"); cc_helper_alias(p, out, id, "v");
    if (t.kind == TY_ARRAY || t.kind == TY_SLICE) && cc_kind(p, t.element) == TY_INT && p.types[t.element].count == 8 && (p.types[t.element].flags & TF_UNSIGNED) != 0 {
        cc_text(out, "GRef r=g_ref("); if cc_image_type(p, id) { cc_text(out, "v.base"); } else { cc_text(out, "&v"); } cc_text(out, ");int64_t n=g_len(r,"); cc_array_args(p, out, id, false); cc_text(out, ");if(n<0 || (uint64_t)n>(SIZE_MAX-2)/2)g_panic(\"text size overflow\");unsigned char *b=malloc((size_t)n*2+2);if(!b)gs_panic(\"out of memory\");int64_t written=gs_fmt_quoted(b,g_address(g_element(r,"); cc_array_args(p, out, id); cc_text(out, ",0,1)),n);g_print_bytes(out,b,written);free(b);\n");
    } else if t.kind == TY_REF && cc_kind(p, t.element) == TY_VOID {
        cc_text(out, "g_print_text(out,\"null\");\n");
    } else if t.kind == TY_REF {
        cc_text(out, "if(!v)g_print_text(out,\"null\");else "); cc_id(out, "g_nested_", t.element); cc_text(out, "(out,"); cc_id(out, "g_load_", t.element); cc_text(out, "(v));\n");
    } else { cc_id(out, "g_print_", id); cc_text(out, "(out,v);\n"); }
    cc_text(out, "}\n"); cc_helper_alias(p, out, id, "v", true);
}

fn cc_zero_initializer(p: Program&, out: u8[>..]&, type_id: i64) {
    if cc_aggregate(p, type_id) { cc_text(out, "{}"); }
    else { cc_text(out, "{0}"); }
}

recursive fn cc_needs_clone(p: Program&, type_id: i64, depth: i64) -> bool {
    if type_id < 0 || type_id >= p.types.len { return false; }
    let cached = cc_memo_get2(p, type_id, 18);
    if cached != 0 { return cached == 2; }
    if cc_image_type(p, type_id) {
        if depth == 0 { cc_memo_set2(p, type_id, 18, 2); }
        return true;
    }
    if depth > 64 { return true; }
    let t: const Type& = p.types[type_id];
    var res = false;
    if t.kind == TY_ARRAY {
        if cc_owner(p, type_id) { res = true; }
        else { res = cc_needs_clone(p, t.element, depth + 1); }
    } else if t.kind == TY_STRUCT && t.declaration >= 0 {
        var field = p.nodes[t.declaration].first;
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 && cc_needs_clone(p, p.nodes[field].type_id, depth + 1) { res = true; break; }
            field = p.nodes[field].next;
        }
    } else if t.kind == TY_ENUM && t.declaration >= 0 {
        var variant = p.nodes[t.declaration].first;
        while variant >= 0 {
            if cc_needs_clone(p, p.nodes[variant].type_id, depth + 1) { res = true; break; }
            variant = p.nodes[variant].next;
        }
    } else if t.kind == TY_TUPLE {
        var part = t.first;
        while part >= 0 {
            if cc_needs_clone(p, p.nodes[part].type_id, depth + 1) { res = true; break; }
            part = p.nodes[part].next;
        }
    }
    if depth == 0 {
        if res { cc_memo_set2(p, type_id, 18, 2); } else { cc_memo_set2(p, type_id, 18, 1); }
    }
    return res;
}

fn cc_conversion_fail(p: Program&, node: i64, from: i64, to: i64) {
    var message: u8[>..] = [];
    message.format("c: unsupported checked value conversion ", from, " (kind ", cc_kind(p, from), ") to ", to, " (kind ", cc_kind(p, to), ")");
    cc_fail(p, node, message);
}

// Where a failed check at node reports (upstream CodeGen::LocArgs): its
// line, or, on a library line of a located function, where the program
// called the library (g_at).
fn cc_location(p: Program&, f: CcBody&, node: i64) {
    cc_location_in(p, f.out, node, f.function >= 0 && (p.nodes[f.function].flags & F_LOCATED) != 0, f.layout);
}
fn cc_location_in(p: Program&, out: u8[>..]&, node: i64, located: bool, layout: const CcEmitLayout&? = null) {
    if node < 0 || node >= p.nodes.len { cc_text(out, "\"<generated>\",1"); return; }
    let token = location_token(p, node);
    if located && library_token(p, token) { cc_text(out, "g_at->file,g_at->line"); return; }
    cc_token_location(p, out, token, layout);
}
fn cc_token_location(p: Program&, out: u8[>..]&, token: i64, layout: const CcEmitLayout&?) {
    if token < 0 || token >= p.tokens.len { cc_text(out, "\"<generated>\",1"); return; }
    let t = p.tokens[token];
    if t.source >= p.sources.len { cc_text(out, "\"<generated>\""); }
    else if layout != null {
        let first = layout.path_offsets[t.source].offset; let end = layout.path_offsets[t.source + 1].offset;
        cc_text(out, layout.path_text[first..end]);
    } else {
        let source = p.sources[t.source]; cc_bytes(out, p.text[source.path_start..source.path_start + source.path_len]);
    }
    cc_text(out, ","); cc_number(out, t.line);
}
// The trailing argument of a call at node into a located function (upstream
// CodeGen::CallerLoc): from a library line of a located function its own
// g_at, else the call's place, an entry of the caller's g_sites (cc_sites).
fn cc_call_location(p: Program&, f: CcBody&, node: i64, has_arg: bool) {
    let token = location_token(p, node);
    if has_arg { cc_text(f.out, ","); }
    if f.function >= 0 && (p.nodes[f.function].flags & F_LOCATED) != 0 && library_token(p, token) { cc_text(f.out, "g_at"); return; }
    var index = -1;
    for site, i in f.sites {
        if site == token { index = i; break; }
        if site >= 0 && token >= 0 && p.tokens[site].source == p.tokens[token].source && p.tokens[site].line == p.tokens[token].line { index = i; break; }
    }
    if index < 0 { index = f.sites.len; f.sites.push(token); }
    cc_text(f.out, "&g_sites["); cc_number(f.out, index); cc_text(f.out, "]");
}
// A body's call places, which a callee reads only on a failing path.
fn cc_sites(p: Program&, out: u8[>..]&, sites: const i64[:], layout: const CcEmitLayout&) {
    if sites.len == 0 { return; }
    cc_text(out, "static const GLoc g_sites[]={");
    for token, i in sites {
        if i > 0 { cc_text(out, ","); }
        cc_text(out, "{"); cc_token_location(p, out, token, layout); cc_text(out, "}");
    }
    cc_text(out, "};\n");
}
recursive fn cc_cast(p: Program&, f: CcBody&, node: i64) -> i64 {
    let n = p.nodes[node];
    // A nonlocal exit in the operand has no value to convert.
    if n.type_id < 0 && cc_diverges(p, n.left) {
        cc_expr(p, f, n.left);
        return -1;
    }
    var target_type: i64 = n.type_id;
    if n.right >= 0 && cc_kind(p, p.nodes[n.right].type_id) == TY_INT && p.types[p.nodes[n.right].type_id].index_type >= 0 {
        target_type = p.nodes[n.right].type_id;
    }
    let target = p.types[target_type];
    if cc_relative_cell(p, n.type_id) {
        let value = cc_to(p, f, n.left, n.type_id); cc_relative_check(p, f, value, n.type_id, node); return value;
    }
    var source: i64 = p.nodes[n.left].type_id;
    while cc_kind(p, source) == TY_REF { source = p.types[source].element; }
    var value = -1;
    if target.kind == TY_INT && target.index_type >= 0 && (n.flags & F_BOUNDS_PROVEN) == 0 {
        let symbol = target.pool;
        if symbol < 0 || cc_kind(p, source) != TY_INT { cc_fail(p, node, "c: index cast requires an integer and array owner"); return -1; }
        value = cc_to(p, f, n.left, source);
        let fixed = type_index_length(p, target_type); var length = -1;
        if fixed >= 0 { length = cc_temp(p, f, TYPE_I64); cc_set(f, length); cc_number(f.out, fixed); }
        else {
            var owner = cc_symbol_ref(p, f, symbol, node); var owner_type: i64 = p.symbols[symbol].type_id;
            while cc_kind(p, owner_type) == TY_REF { owner = cc_load(p, f, owner, owner_type); owner_type = p.types[owner_type].element; }
            length = cc_temp(p, f, TYPE_I64); cc_set(f, length); cc_text(f.out, "g_len("); cc_id(f.out, "g_v", owner);
            cc_text(f.out, ","); cc_array_args(p, f.out, owner_type, false); cc_text(f.out, ")");
        }
        cc_text(f.out, ";\nif((uint64_t)"); cc_id(f.out, "g_v", value);
        if (target.flags & F_BOUND_TYPE) != 0 { cc_text(f.out, ">"); } else { cc_text(f.out, ">="); }
        cc_text(f.out, "(uint64_t)"); cc_id(f.out, "g_v", length); cc_text(f.out, ")g_index_fail("); cc_id(f.out, "g_v", value);
        cc_text(f.out, ","); cc_id(f.out, "g_v", length); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n");
    }
    if !p.debug || (n.flags & F_UNSIGNED) != 0 || target.kind != TY_INT {
        if value >= 0 { return cc_convert(p, f, value, source, n.type_id, node); }
        return cc_to(p, f, n.left, n.type_id);
    }
    if cc_kind(p, source) != TY_INT && cc_kind(p, source) != TY_FLOAT { return cc_to(p, f, n.left, n.type_id); }
    if value < 0 { value = cc_to(p, f, n.left, source); }
    let result = cc_temp(p, f, n.type_id);
    cc_set(f, result); cc_text(f.out, "("); cc_type(f.out, n.type_id); cc_text(f.out, ")g_checked_cast_");
    if p.types[source].kind == TY_FLOAT { cc_text(f.out, "f("); }
    else if (p.types[source].flags & TF_UNSIGNED) != 0 { cc_text(f.out, "u("); }
    else { cc_text(f.out, "i("); }
    cc_id(f.out, "g_v", value); cc_text(f.out, ",");
    if p.types[source].kind == TY_FLOAT {
        var source_f32 = 0; if p.types[source].count == 32 { source_f32 = 1; }
        cc_number(f.out, source_f32); cc_text(f.out, ",");
    }
    cc_number(f.out, target.count); cc_text(f.out, ",");
    var uns = 0; if (target.flags & TF_UNSIGNED) != 0 { uns = 1; }
    cc_number(f.out, uns); cc_text(f.out, ","); cc_location(p, f, node); cc_text(f.out, ");\n"); return result;
}

fn cc_has_capture(p: Program&, function: i64, symbol: i64) -> bool {
    var capture = node_captures(p, function);
    while capture >= 0 {
        if p.nodes[capture].symbol == symbol { return true; }
        capture = p.nodes[capture].next;
    }
    return false;
}
// A named component of a global root owner (`owner.field` in an index or
// relative reference type) is that field's place inside the owner's frame.
fn cc_component_aliases(p: Program&, out: u8[>..]&) {
    for s, symbol in p.symbols {
        if (s.flags & S_GLOBAL) == 0 || s.component_owner < 0 || s.component < 0 { continue; }
        out.format("#define g_s", symbol, " (*(g_t", s.type_id, "*)g_component(g_ref(&g_s", s.component_owner, "),", cc_field_offset(p, p.symbols[s.component_owner].type_id, s.component), "))\n");
    }
}
fn cc_storage_binding(p: Program&, symbol: i64) -> bool {
    let node = p.symbols[symbol].node; if node < 0 { return false; }
    let kind = p.nodes[node].kind; return kind == N_VARIABLE || kind == N_BINDING || kind == N_PARAM;
}
fn cc_add_capture(p: Program&, function: i64, symbol: i64) -> bool {
    if symbol < 0 { return false; } let s = p.symbols[symbol];
    if s.owner == function || (s.flags & (S_GLOBAL | S_FUNCTION | S_TYPE | S_BUILTIN)) != 0 ||
       s.owner < 0 && !cc_storage_binding(p, symbol) || cc_has_capture(p, function, symbol) { return false; }
    let id = new_node(p, N_BINDING, s.name_token); p.nodes[id].symbol = symbol as i32; p.nodes[id].type_id = s.type_id; p.nodes[id].flags = F_CHECKED;
    let first = node_captures(p, function);
    if first < 0 { set_node_captures(p, function, id); }
    else {
        var last = first; while p.nodes[last].next >= 0 { last = p.nodes[last].next; } p.nodes[last].next = id as i32;
    }
    p.nodes[function].flags |= F_CAPTURE; return true;
}
fn cc_capture_call(p: Program&, function: i64, callee: i64) -> bool {
    if callee < 0 || callee >= p.nodes.len { return false; }
    var changed = false; var capture = node_captures(p, callee);
    while capture >= 0 {
        if cc_add_capture(p, function, p.nodes[capture].symbol) { changed = true; } capture = p.nodes[capture].next;
    }
    return changed;
}
fn cc_has_thread_functions(p: Program&) -> bool {
    for s in p.symbols {
        if (s.flags & S_FUNCTION) != 0 && s.node >= 0 && (p.nodes[s.node].flags & F_THREAD) != 0 { return true; }
    }
    return false;
}
// Speculative --target c overlap runs before lifetime provenance export.
// Only threaded programs inspect symbol.provenance (via cc_static_global).
fn cc_speculate_static_globals(p: Program&) -> bool {
    if !cc_has_thread_functions(p) { return false; }
    var assumed = false;
    for i in 0..p.symbols.len {
        let s = p.symbols[i];
        if (s.flags & (S_GLOBAL | S_MUTABLE)) == S_GLOBAL && s.type_id >= 0 && cc_frame_borrows(p, s.type_id) {
            p.symbols[i].provenance = -2;
            assumed = true;
        }
    }
    return assumed;
}
fn cc_verify_static_globals(p: Program&) -> bool {
    for i in 0..p.symbols.len {
        let s = p.symbols[i];
        if (s.flags & (S_GLOBAL | S_MUTABLE)) == S_GLOBAL && s.type_id >= 0 && cc_frame_borrows(p, s.type_id) {
            if s.provenance != -2 { return false; }
        }
    }
    return true;
}
