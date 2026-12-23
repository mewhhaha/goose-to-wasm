// Part of the optional Wasm driver. Each instance has its own globals.
struct EmissionStats {
    attempted: bool = false, used: bool = false,
    send: i64 = 0, wait: i64 = 0, optimize: i64 = 0, backend: i64 = 0
}
var emission = EmissionStats {};

fn emission_allowed(p: const Program&, o: const DriverOptions&) -> bool {
    if o.jobs == 1 || gp_native_available() || hardware_threads() < 2 { return false; }
    // Auto avoids launching another Wasm instance for small inputs.
    if o.jobs == 0 && p.nodes.len < 32768 { return false; }
    return o.target == 0 && !o.watch && !o.shared && o.profile_arg < 0 &&
           !o.check && !o.dump_ir && !o.run;
}

struct EmitHeader {
    entry: i64, first_source: i64, node_extra_neg: i64,
    node_extra_direct_len: i64, type_scan_stamp: i64, any_linear_type: bool,
    has_optional_operand: bool, has_unsafe_ref_cast: bool
}
struct EmitResult { valid: bool, optimize: i64, backend: i64 }

// The owner arrays are copied by thread_spawn. All cross-table links are IDs.
// Only the main instance may issue diagnostics or publish files.
thread_fn emit_checked(o: DriverOptions, h: EmitHeader,
                       text: u8[>..], sources: Source[>..],
                       tokens: Token[>..], nodes: Node[>..], types: Type[>..], symbols: Symbol[>..],
                       type_properties: i8[>..], builtin_symbols: i64[>..],
                       type_holds: i64[>..], enum_fixed_cache: i8[>..],
                       node_extras: NodeExtra[>..], inline_sites: InlineSite[>..]) {
    var messages: u8[>..] = [];
    var type_buckets: TypeBucket[>..] = []; var type_links: TypeLink[>..] = [];
    var type_scan_marks: i64[>..] = []; var token_columns: TokenColumn[>..] = [];
    var node_extra_slots: i32[>..] = []; var node_extra_direct: i32[>..] = [];
    var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var instantiation_stack: InstantiationSite[>..] = []; var region_profile: i64[>..] = [];
    var idents = IdentPool {};
    var cache_probes: CacheProbe[>..] = []; var cache_probe_text: u8[>..] = [];
    var coro_data = CoroData {};
    var diag_index = DiagnosticIndex {};
    var p = Program {
        diag_index: diag_index,
        text: text, messages: messages, sources: sources, tokens: tokens,
        nodes: nodes, types: types, node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct,
        node_extras: node_extras, token_columns: token_columns, symbols: symbols,
        diagnostics: diagnostics, warnings: warnings, type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks,
        type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, instantiation_stack: instantiation_stack, region_profile: region_profile,
        idents: idents, cache_probes: cache_probes, cache_probe_text: cache_probe_text, coro: coro_data,
    };
    p.entry = h.entry; p.first_decl_source = h.first_source;
    p.node_extra_neg = h.node_extra_neg; p.type_indexed = 0;
    p.type_scan_stamp = h.type_scan_stamp; p.any_linear_type = h.any_linear_type;
    p.has_optional_operand = h.has_optional_operand; p.has_unsafe_ref_cast = h.has_unsafe_ref_cast;
    // Rebuild node_extra_direct/slots from the compact node_extras list.
    if p.node_extras.len > 0 {
        var max_nid = p.nodes.len;
        if h.node_extra_direct_len > max_nid { max_nid = h.node_extra_direct_len; }
        for ex in p.node_extras { if (ex.node as i64) >= max_nid { max_nid = (ex.node as i64) + 1; } }
        p.node_extra_direct.resize(max_nid, 0);
        var neg_count = 0;
        for ex, idx in p.node_extras {
            if ex.node >= 0 { p.node_extra_direct[ex.node] = (idx + 1) as i32; }
            else { neg_count++; }
        }
        if neg_count > 0 {
            var cap = 256; while cap < neg_count * 4 { cap *= 2; }
            p.node_extra_slots.resize(cap, 0);
            let mask = cap - 1;
            for ex, idx in p.node_extras {
                if ex.node < 0 {
                    var slot = ((ex.node as i64) ^ ((ex.node as i64) >> 11)) & mask;
                    while p.node_extra_slots[slot] != 0 { slot = (slot + 1) & mask; }
                    p.node_extra_slots[slot] = (idx + 1) as i32;
                }
            }
        }
    }
    p.optimization = o.optimization; p.debug = o.debug; p.library = o.library;
    p.reachable_program = o.reachable_program; p.expansion_limit = o.expansion_limit;
    if o.memory64 { p.pointer_bytes = 8; p.wide = true; p.control_bytes = 48; p.control_align = 8; }
    p.wasm_outline = o.wasm_outline; p.worker_arrays = o.worker_arrays;
    p.wasm_sparse_stacks = o.wasm_sparse_stacks; p.wasm_stack_reserve = o.wasm_stack_reserve;
    p.wasm_multi_memory = o.wasm_multi_memory; p.wasm_multi_memory_count = o.wasm_multi_memory_count; p.wasm_custom_page_sizes = o.wasm_custom_page_sizes;
    p.initial_pages = o.initial_pages; p.maximum_pages = o.maximum_pages;
    p.region_stats = o.region_stats; p.bundled_host = o.bundled_host; p.unchecked_indices = o.unchecked_indices; p.wasm_names = o.wasm_names;

    var bytes: u8[>..] = [];
    p.emission_needs_proof = false;
    let start = clock_ns();
    optimize_program(p);
    let optimized = clock_ns();
    if p.diagnostics.len == 0 && !p.emission_needs_proof { generate_wasm(p, bytes); }
    let valid = !p.emission_needs_proof && p.diagnostics.len == 0 && p.warnings.len == 0;
    let generated = clock_ns();
    if valid { qput(bytes); }
    qput(EmitResult { valid: valid, optimize: optimized - start, backend: generated - optimized });
}

// A contained trap or a missing proof leaves the fully checked parent intact.
// It can run the standard backend without rereading sources or repeating checks.
fn finish_emission(tid: i64) {
    let start = clock_ns();
    var err: u8[>..] = [];
    if thread_wait(tid, err) {
        let v = qget<EmitResult>();
        emission.used = v.valid;
        emission.optimize = v.optimize;
        emission.backend = v.backend;
    }
    emission.wait = clock_ns() - start;
}
