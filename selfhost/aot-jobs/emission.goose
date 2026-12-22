struct EmitHeader {
    jobs: i64,
    entry: i64, first_source: i64, node_extra_neg: i64,
    type_indexed: i64, type_scan_stamp: i64,
    has_optional_operand: bool, has_unsafe_ref_cast: bool
}
struct EmitResult { valid: bool, optimize: i64, backend: i64, native_ns: i64 }

// The owner arrays are copied by thread_spawn. All cross-table links are IDs.
// Only the main instance may issue diagnostics or publish files.
thread_fn emit_checked(o: DriverOptions, h: EmitHeader,
                       text: u8[>..], messages: u8[>..], sources: Source[>..],
                       tokens: Token[>..], nodes: Node[>..], types: Type[>..], symbols: Symbol[>..],
                       type_properties: i8[>..], builtin_symbols: i64[>..],
                       type_buckets: TypeBucket[>..], type_links: TypeLink[>..],
                       type_scan_marks: i64[>..], type_holds: i64[>..], enum_fixed_cache: i8[>..],
                       node_extra_slots: i32[>..], node_extra_direct: i32[>..],
                       node_extras: NodeExtra[>..], token_columns: TokenColumn[>..], inline_sites: InlineSite[>..]) {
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
    p.node_extra_neg = h.node_extra_neg; p.type_indexed = h.type_indexed;
    p.type_scan_stamp = h.type_scan_stamp;
    p.has_optional_operand = h.has_optional_operand; p.has_unsafe_ref_cast = h.has_unsafe_ref_cast;
    p.jobs = h.jobs; p.stack_reserve = o.stack_reserve;
    p.optimization = o.optimization; p.debug = o.debug; p.library = o.library;
    p.reachable_program = o.reachable_program; p.expansion_limit = o.expansion_limit;
    if o.memory64 { p.pointer_bytes = 8; p.wide = true; p.control_bytes = 48; p.control_align = 8; }
    p.wasm_outline = o.wasm_outline;
    p.wasm_sparse_stacks = o.wasm_sparse_stacks; p.wasm_stack_reserve = o.wasm_stack_reserve;
    p.wasm_multi_memory = o.wasm_multi_memory; p.wasm_multi_memory_count = o.wasm_multi_memory_count; p.wasm_custom_page_sizes = o.wasm_custom_page_sizes;
    p.initial_pages = o.initial_pages; p.maximum_pages = o.maximum_pages;
    p.region_stats = o.region_stats; p.bundled_host = o.bundled_host;

    var bytes: u8[>..] = [];
    emission_needs_proof = false;
    let start = clock_ns();
    optimize_program(p);
    let optimized = clock_ns();
    if p.diagnostics.len == 0 && !emission_needs_proof { generate_wasm(p, bytes); }
    let valid = !emission_needs_proof && p.diagnostics.len == 0 && p.warnings.len == 0;

    let generated = clock_ns();
    let prepared = valid && gp_wtime_aot_emit(-2, 2, h.jobs, "", bytes, "") == 0;
    qput(EmitResult { valid: prepared, optimize: optimized - start, backend: generated - optimized,
                      native_ns: clock_ns() - generated });
}

fn aot_trace(label: const u8[:], elapsed: i64) {
    var enabled: u8[>..] = [];
    if env("GOOSEW_JOB_TRACE", enabled) {
        var line: u8[>..] = [];
        line.append("job "); line.append(label); line.append(" "); line.format(elapsed); line.append("\n");
        write_stderr(line);
    }
}

fn aot_force_worker() -> bool {
    var mode: u8[>..] = [];
    return env("GOOSEW_AOT_WORKER", mode) && same_bytes(mode, "force");
}
