// Optional multi-instance implementation of native lifetime validation.
// The native context holds references. Pass the owner arrays as thread arguments
// so the Wasm host copies them in one launch packet. Arena IDs stay unchanged.
struct ValidationStats {
    jobs: i64 = 1, workers: i64 = 0, merged: i64 = 0, fallbacks: i64 = 0,
    send: i64 = 0, wait: i64 = 0, split: i64 = 0, local: i64 = 0, remote: i64 = 0
}
var validation = ValidationStats {};

struct ValHeader {
    bucket: i64,
    node_extra_neg: i64, type_indexed: i64, type_scan_stamp: i64, entry: i64, first_decl_source: i64,
    initial_pages: i64, maximum_pages: i64, optimization: i64, jobs: i64, debug: bool,
    pointer_bytes: i64, wide: bool, control_bytes: i64, control_align: i64, library: bool, c_host: bool,
    shared: bool, separate_runtime: bool, check_only: bool, reachable_program: bool, dump_ir: bool,
    saw_inline_checkfree: bool, has_checked_checkfree: bool, lifetime_ns: i64, expansion_limit: i64,
    stack_reserve: i64, unwinding: bool, leaving_marked: bool, instantiation_depth: i64,
    region_stats: bool, bundled_host: bool, ident_count: i64, record_cache_deps: bool,
    cache_dir_start: i64, cache_dir_len: i64, cache_compiler_start: i64, cache_compiler_len: i64,
    life_cert_hex_start: i64, life_cert_hex_len: i64, life_cert_data_start: i64,
    life_cert_data_len: i64, life_isl_hex_start: i64, life_isl_hex_len: i64, life_isl_data_start: i64,
    life_isl_data_len: i64, life_cache_hit: bool, life_isl_hits: i64, life_isl_total: i64,
    globals_root: i64, unknown_stores: bool, full_reads: bool, omit_construct_reads: bool,
    any_defer: bool, has_captures: bool, has_byteview: bool, has_readonly: bool,
    has_global_capture: bool, holder_glob_words: i64, holder_glob_count: i64, typed_pressure: bool,
    frame_len: i64, typed_len: i64, eff_len: i64, as_len: i64, gshr_len: i64, alt_len: i64,
    set_len: i64, tup_len: i64
}

// A single typed message keeps the eight tables together even when workers
// finish out of order. Only the used prefix of each buffer crosses the queue.
struct ValReply {
    bucket: i64, elapsed: i64 = 0, overflow: bool = false,
    frames_end: i64 = 0,
    typed_end: i64 = 0,
    effs_end: i64 = 0,
    assumes_end: i64 = 0,
    gshrs_end: i64 = 0,
    alts_end: i64 = 0,
    sets_end: i64 = 0,
    tuples_end: i64 = 0, data: u8[>..] = []
}

thread_fn validate_part(h: ValHeader, a_text: u8[>..], a_messages: u8[>..], a_sources: Source[>..], a_tokens: Token[>..],
        a_nodes: Node[>..], a_types: Type[>..], a_node_extra_slots: i32[>..], a_node_extra_direct: i32[>..],
        a_node_extras: NodeExtra[>..], a_token_columns: TokenColumn[>..], a_symbols: Symbol[>..],
        a_diagnostics: Diagnostic[>..], a_warnings: Diagnostic[>..], a_type_properties: i8[>..],
        a_builtin_symbols: i64[>..], a_type_buckets: TypeBucket[>..], a_type_links: TypeLink[>..],
        a_type_scan_marks: i64[>..], a_type_holds: i64[>..], a_enum_fixed_cache: i8[>..],
        a_inline_sites: InlineSite[>..], a_instantiation_stack: InstantiationSite[>..],
        a_region_profile: i64[>..], a_ident_table: i32[>..], a_cache_probes: CacheProbe[>..],
        a_cache_probe_text: u8[>..], a_parents: i64[>..], a_scope_ranges: LifeScopeRange[>..],
        a_depths: i64[>..], a_functions: i64[>..], a_index_types: i64[>..], a_type_flags: u8[>..],
        a_sym_flags: u8[>..], a_node_flags: u8[>..], a_scope_has_cell: u8[>..], a_hold_flags: u8[>..],
        a_type_canon: i64[>..], a_global_types: i8[>..], a_type_exact_canon: i32[>..],
        a_holder_glob_idx: i32[>..], a_fn_mod_idx: i32[>..], a_mod_summaries: LifeModSummary[>..],
        a_roots: LifeRoot[>..], a_class_roots: LifeClassRoot[>..], a_sets: LifeSet[>..],
        a_alts: LifeAlt[>..], a_cells: LifeCell[>..], a_frames: LifeFrame[>..], a_items: LifeItem[>..],
        a_effects: LifeEffect[>..], a_assumes: LifeAssume[>..], a_class_heads: i64[>..],
        a_class_keys: i64[>..], a_call_sigs: LifeCallSig[>..], a_call_sig_data: LifeMapEntry[>..],
        a_holder_starts: i64[>..], a_holder_counts: i64[>..], a_holder_refs: i64[>..],
        a_closure_start: i32[>..], a_closure_count: i32[>..], a_closure_data: i32[>..],
        a_holder_ref_start: i32[>..], a_holder_ref_count: i32[>..], a_holder_ref_flags: u8[>..],
        a_holder_ref_elems: i32[>..], a_gs_start: i32[>..], a_gs_count: i32[>..], a_gs_elems: i32[>..],
        a_capture_reads: i8[>..], a_contained: i64[>..], a_node_body: i32[>..], a_bodies: LifeBody[>..],
        a_body_globals: i64[>..], a_body_calls: i64[>..], a_body_owners: i64[>..],
        a_body_captures: i64[>..], a_body_glob_bits: u64[>..], a_reads: LifeRead[>..],
        a_read_heads: i32[>..], a_span_slots: LifeSpanSlot[>..], a_frame_assume_first: i32[>..],
        a_frame_assume_count: i32[>..], a_frame_assume_ids: i32[>..], a_is_cyclic: u8[>..],
        a_cycle_head: i32[>..], a_bucket_task_first: i32[>..], a_bucket_task_count: i32[>..],
        a_task_fids: i32[>..]) {
    let start = clock_ns();
    var coro_data = CoroData {};
    var p = Program {
        coro: coro_data, text: a_text, messages: a_messages, sources: a_sources, tokens: a_tokens,
        nodes: a_nodes, types: a_types, node_extra_slots: a_node_extra_slots,
        node_extra_direct: a_node_extra_direct, node_extras: a_node_extras, token_columns: a_token_columns,
        symbols: a_symbols, diagnostics: a_diagnostics, warnings: a_warnings,
        type_properties: a_type_properties, builtin_symbols: a_builtin_symbols,
        type_buckets: a_type_buckets, type_links: a_type_links, type_scan_marks: a_type_scan_marks,
        type_holds: a_type_holds, enum_fixed_cache: a_enum_fixed_cache, inline_sites: a_inline_sites,
        instantiation_stack: a_instantiation_stack, region_profile: a_region_profile,
        ident_table: a_ident_table, cache_probes: a_cache_probes, cache_probe_text: a_cache_probe_text,
        node_extra_neg: h.node_extra_neg, type_indexed: h.type_indexed, type_scan_stamp: h.type_scan_stamp,
        entry: h.entry, first_decl_source: h.first_decl_source, initial_pages: h.initial_pages,
        maximum_pages: h.maximum_pages, optimization: h.optimization, jobs: h.jobs, debug: h.debug,
        pointer_bytes: h.pointer_bytes, wide: h.wide, control_bytes: h.control_bytes,
        control_align: h.control_align, library: h.library, c_host: h.c_host, shared: h.shared,
        separate_runtime: h.separate_runtime, check_only: h.check_only,
        reachable_program: h.reachable_program, dump_ir: h.dump_ir,
        saw_inline_checkfree: h.saw_inline_checkfree, has_checked_checkfree: h.has_checked_checkfree,
        lifetime_ns: h.lifetime_ns, expansion_limit: h.expansion_limit, stack_reserve: h.stack_reserve,
        unwinding: h.unwinding, leaving_marked: h.leaving_marked,
        instantiation_depth: h.instantiation_depth, region_stats: h.region_stats,
        bundled_host: h.bundled_host, ident_count: h.ident_count, record_cache_deps: h.record_cache_deps,
        cache_dir_start: h.cache_dir_start, cache_dir_len: h.cache_dir_len,
        cache_compiler_start: h.cache_compiler_start, cache_compiler_len: h.cache_compiler_len,
        life_cert_hex_start: h.life_cert_hex_start, life_cert_hex_len: h.life_cert_hex_len,
        life_cert_data_start: h.life_cert_data_start, life_cert_data_len: h.life_cert_data_len,
        life_isl_hex_start: h.life_isl_hex_start, life_isl_hex_len: h.life_isl_hex_len,
        life_isl_data_start: h.life_isl_data_start, life_isl_data_len: h.life_isl_data_len,
        life_cache_hit: h.life_cache_hit, life_isl_hits: h.life_isl_hits, life_isl_total: h.life_isl_total
    };
    let ctx = LifeParValCtx {
        program: p, ro: LifeRo {
            parents: a_parents, scope_ranges: a_scope_ranges, depths: a_depths, functions: a_functions,
            index_types: a_index_types, type_flags: a_type_flags, sym_flags: a_sym_flags,
            node_flags: a_node_flags, scope_has_cell: a_scope_has_cell, hold_flags: a_hold_flags,
            type_canon: a_type_canon, global_types: a_global_types, type_exact_canon: a_type_exact_canon,
            holder_glob_idx: a_holder_glob_idx, fn_mod_idx: a_fn_mod_idx, mod_summaries: a_mod_summaries
        },
        roots: a_roots, class_roots: a_class_roots, sets: a_sets, alts: a_alts, cells: a_cells,
        frames: a_frames, items: a_items, effects: a_effects, assumes: a_assumes,
        class_heads: a_class_heads, class_keys: a_class_keys, call_sigs: a_call_sigs,
        call_sig_data: a_call_sig_data, holder_starts: a_holder_starts, holder_counts: a_holder_counts,
        holder_refs: a_holder_refs, closure_start: a_closure_start, closure_count: a_closure_count,
        closure_data: a_closure_data, holder_ref_start: a_holder_ref_start,
        holder_ref_count: a_holder_ref_count, holder_ref_flags: a_holder_ref_flags,
        holder_ref_elems: a_holder_ref_elems, gs_start: a_gs_start, gs_count: a_gs_count,
        gs_elems: a_gs_elems, capture_reads: a_capture_reads, contained: a_contained,
        node_body: a_node_body, bodies: a_bodies, body_globals: a_body_globals, body_calls: a_body_calls,
        body_owners: a_body_owners, body_captures: a_body_captures, body_glob_bits: a_body_glob_bits,
        reads: a_reads, read_heads: a_read_heads, span_slots: a_span_slots,
        frame_assume_first: a_frame_assume_first, frame_assume_count: a_frame_assume_count,
        frame_assume_ids: a_frame_assume_ids, is_cyclic: a_is_cyclic, cycle_head: a_cycle_head,
        bucket_task_first: a_bucket_task_first, bucket_task_count: a_bucket_task_count,
        task_fids: a_task_fids, globals_root: h.globals_root, unknown_stores: h.unknown_stores,
        full_reads: h.full_reads, omit_construct_reads: h.omit_construct_reads, any_defer: h.any_defer,
        has_captures: h.has_captures, has_byteview: h.has_byteview, has_readonly: h.has_readonly,
        has_global_capture: h.has_global_capture, holder_glob_words: h.holder_glob_words,
        holder_glob_count: h.holder_glob_count, typed_pressure: h.typed_pressure
    };
    var reply = ValReply { bucket: h.bucket };
    var buf_frames: LifeParFrameOut[>..] = []; buf_frames.resize(h.frame_len, LifeParFrameOut {});
    var buf_typed: LifeIslTyped[>..] = []; buf_typed.resize(h.typed_len, LifeIslTyped {});
    var buf_effs: LifeParEff[>..] = []; buf_effs.resize(h.eff_len, LifeParEff {});
    var buf_assumes: LifeIslAssume[>..] = []; buf_assumes.resize(h.as_len, LifeIslAssume {});
    var buf_gshrs: LifeParGShrink[>..] = []; buf_gshrs.resize(h.gshr_len, LifeParGShrink {});
    var buf_alts: LifeIslAlt[>..] = []; buf_alts.resize(h.alt_len, LifeIslAlt {});
    var buf_sets: LifeIslSet[>..] = []; buf_sets.resize(h.set_len, LifeIslSet {});
    var buf_tuples: LifeIslVal[>..] = []; buf_tuples.resize(h.tup_len, LifeIslVal {});
    {
        var b = LifeParValOut {
            bucket: h.bucket,
            frames: buf_frames[..], typed: buf_typed[..], effs: buf_effs[..], assumes: buf_assumes[..],
            gshrs: buf_gshrs[..], alts: buf_alts[..], sets: buf_sets[..], tuples: buf_tuples[..]
        };
        life_par_val_worker(ctx, b);
        reply.overflow = b.overflow;
        let used_frames = b.frame_len;
        let used_typed = b.typed_len;
        let used_effs = b.eff_len;
        let used_assumes = b.as_len;
        let used_gshrs = b.gshr_len;
        let used_alts = b.alt_len;
        let used_sets = b.set_len;
        let used_tuples = b.tup_len;
        // All borrows of b end before the first shrink.
        buf_frames.resize(used_frames);
        reply.data.append(buf_frames.to_bytes()); reply.frames_end = reply.data.len;
        buf_typed.resize(used_typed);
        reply.data.append(buf_typed.to_bytes()); reply.typed_end = reply.data.len;
        buf_effs.resize(used_effs);
        reply.data.append(buf_effs.to_bytes()); reply.effs_end = reply.data.len;
        buf_assumes.resize(used_assumes);
        reply.data.append(buf_assumes.to_bytes()); reply.assumes_end = reply.data.len;
        buf_gshrs.resize(used_gshrs);
        reply.data.append(buf_gshrs.to_bytes()); reply.gshrs_end = reply.data.len;
        buf_alts.resize(used_alts);
        reply.data.append(buf_alts.to_bytes()); reply.alts_end = reply.data.len;
        buf_sets.resize(used_sets);
        reply.data.append(buf_sets.to_bytes()); reply.sets_end = reply.data.len;
        buf_tuples.resize(used_tuples);
        reply.data.append(buf_tuples.to_bytes()); reply.tuples_end = reply.data.len;
    }
    reply.elapsed = clock_ns() - start;
    assert(qput(reply));
}

fn launch_part(ctx: const LifeParValCtx&, b: const LifeParValOut&) -> i64 {
    let h = ValHeader {
        bucket: b.bucket, node_extra_neg: ctx.program.node_extra_neg,
        type_indexed: ctx.program.type_indexed, type_scan_stamp: ctx.program.type_scan_stamp,
        entry: ctx.program.entry, first_decl_source: ctx.program.first_decl_source,
        initial_pages: ctx.program.initial_pages, maximum_pages: ctx.program.maximum_pages,
        optimization: ctx.program.optimization, jobs: ctx.program.jobs, debug: ctx.program.debug,
        pointer_bytes: ctx.program.pointer_bytes, wide: ctx.program.wide,
        control_bytes: ctx.program.control_bytes, control_align: ctx.program.control_align,
        library: ctx.program.library, c_host: ctx.program.c_host, shared: ctx.program.shared,
        separate_runtime: ctx.program.separate_runtime, check_only: ctx.program.check_only,
        reachable_program: ctx.program.reachable_program, dump_ir: ctx.program.dump_ir,
        saw_inline_checkfree: ctx.program.saw_inline_checkfree,
        has_checked_checkfree: ctx.program.has_checked_checkfree, lifetime_ns: ctx.program.lifetime_ns,
        expansion_limit: ctx.program.expansion_limit, stack_reserve: ctx.program.stack_reserve,
        unwinding: ctx.program.unwinding, leaving_marked: ctx.program.leaving_marked,
        instantiation_depth: ctx.program.instantiation_depth, region_stats: ctx.program.region_stats,
        bundled_host: ctx.program.bundled_host, ident_count: ctx.program.ident_count,
        record_cache_deps: ctx.program.record_cache_deps, cache_dir_start: ctx.program.cache_dir_start,
        cache_dir_len: ctx.program.cache_dir_len, cache_compiler_start: ctx.program.cache_compiler_start,
        cache_compiler_len: ctx.program.cache_compiler_len,
        life_cert_hex_start: ctx.program.life_cert_hex_start,
        life_cert_hex_len: ctx.program.life_cert_hex_len,
        life_cert_data_start: ctx.program.life_cert_data_start,
        life_cert_data_len: ctx.program.life_cert_data_len,
        life_isl_hex_start: ctx.program.life_isl_hex_start, life_isl_hex_len: ctx.program.life_isl_hex_len,
        life_isl_data_start: ctx.program.life_isl_data_start,
        life_isl_data_len: ctx.program.life_isl_data_len, life_cache_hit: ctx.program.life_cache_hit,
        life_isl_hits: ctx.program.life_isl_hits, life_isl_total: ctx.program.life_isl_total,
        globals_root: ctx.globals_root, unknown_stores: ctx.unknown_stores, full_reads: ctx.full_reads,
        omit_construct_reads: ctx.omit_construct_reads, any_defer: ctx.any_defer,
        has_captures: ctx.has_captures, has_byteview: ctx.has_byteview, has_readonly: ctx.has_readonly,
        has_global_capture: ctx.has_global_capture, holder_glob_words: ctx.holder_glob_words,
        holder_glob_count: ctx.holder_glob_count, typed_pressure: ctx.typed_pressure,
        frame_len: b.frames.len, typed_len: b.typed.len, eff_len: b.effs.len, as_len: b.assumes.len,
        gshr_len: b.gshrs.len, alt_len: b.alts.len, set_len: b.sets.len, tup_len: b.tuples.len
    };
    return thread_spawn_contained(validate_part, h, ctx.program.text, ctx.program.messages, ctx.program.sources, ctx.program.tokens,
        ctx.program.nodes, ctx.program.types, ctx.program.node_extra_slots, ctx.program.node_extra_direct,
        ctx.program.node_extras, ctx.program.token_columns, ctx.program.symbols, ctx.program.diagnostics,
        ctx.program.warnings, ctx.program.type_properties, ctx.program.builtin_symbols,
        ctx.program.type_buckets, ctx.program.type_links, ctx.program.type_scan_marks,
        ctx.program.type_holds, ctx.program.enum_fixed_cache, ctx.program.inline_sites,
        ctx.program.instantiation_stack, ctx.program.region_profile, ctx.program.ident_table,
        ctx.program.cache_probes, ctx.program.cache_probe_text, ctx.ro.parents, ctx.ro.scope_ranges,
        ctx.ro.depths, ctx.ro.functions, ctx.ro.index_types, ctx.ro.type_flags, ctx.ro.sym_flags,
        ctx.ro.node_flags, ctx.ro.scope_has_cell, ctx.ro.hold_flags, ctx.ro.type_canon, ctx.ro.global_types,
        ctx.ro.type_exact_canon, ctx.ro.holder_glob_idx, ctx.ro.fn_mod_idx, ctx.ro.mod_summaries, ctx.roots,
        ctx.class_roots, ctx.sets, ctx.alts, ctx.cells, ctx.frames, ctx.items, ctx.effects, ctx.assumes,
        ctx.class_heads, ctx.class_keys, ctx.call_sigs, ctx.call_sig_data, ctx.holder_starts,
        ctx.holder_counts, ctx.holder_refs, ctx.closure_start, ctx.closure_count, ctx.closure_data,
        ctx.holder_ref_start, ctx.holder_ref_count, ctx.holder_ref_flags, ctx.holder_ref_elems,
        ctx.gs_start, ctx.gs_count, ctx.gs_elems, ctx.capture_reads, ctx.contained, ctx.node_body,
        ctx.bodies, ctx.body_globals, ctx.body_calls, ctx.body_owners, ctx.body_captures,
        ctx.body_glob_bits, ctx.reads, ctx.read_heads, ctx.span_slots, ctx.frame_assume_first,
        ctx.frame_assume_count, ctx.frame_assume_ids, ctx.is_cyclic, ctx.cycle_head, ctx.bucket_task_first,
        ctx.bucket_task_count, ctx.task_fids);
}

fn receive_part(reply: const ValReply&, b: LifeParValOut&) {
    b.overflow = reply.overflow;
    var off = 0;
    {
        let xs, ok = from_bytes<LifeParFrameOut[>..]>(reply.data[off..reply.frames_end]);
        assert(ok);
        b.frame_len = xs.len;
        for x, i in xs { b.frames[i] = x; }
        off = reply.frames_end;
    }
    {
        let xs, ok = from_bytes<LifeIslTyped[>..]>(reply.data[off..reply.typed_end]);
        assert(ok);
        b.typed_len = xs.len;
        for x, i in xs { b.typed[i] = x; }
        off = reply.typed_end;
    }
    {
        let xs, ok = from_bytes<LifeParEff[>..]>(reply.data[off..reply.effs_end]);
        assert(ok);
        b.eff_len = xs.len;
        for x, i in xs { b.effs[i] = x; }
        off = reply.effs_end;
    }
    {
        let xs, ok = from_bytes<LifeIslAssume[>..]>(reply.data[off..reply.assumes_end]);
        assert(ok);
        b.as_len = xs.len;
        for x, i in xs { b.assumes[i] = x; }
        off = reply.assumes_end;
    }
    {
        let xs, ok = from_bytes<LifeParGShrink[>..]>(reply.data[off..reply.gshrs_end]);
        assert(ok);
        b.gshr_len = xs.len;
        for x, i in xs { b.gshrs[i] = x; }
        off = reply.gshrs_end;
    }
    {
        let xs, ok = from_bytes<LifeIslAlt[>..]>(reply.data[off..reply.alts_end]);
        assert(ok);
        b.alt_len = xs.len;
        for x, i in xs { b.alts[i] = x; }
        off = reply.alts_end;
    }
    {
        let xs, ok = from_bytes<LifeIslSet[>..]>(reply.data[off..reply.sets_end]);
        assert(ok);
        b.set_len = xs.len;
        for x, i in xs { b.sets[i] = x; }
        off = reply.sets_end;
    }
    {
        let xs, ok = from_bytes<LifeIslVal[>..]>(reply.data[off..reply.tuples_end]);
        assert(ok);
        b.tup_len = xs.len;
        for x, i in xs { b.tuples[i] = x; }
        off = reply.tuples_end;
    }
}
// Native planning orders buckets by descending estimated work. Launch the
// largest first. The caller handles all remaining buckets, including when
// the host offers fewer threads than the compiler requested.
fn split_validation(ctx: const LifeParValCtx&, out: LifeParValOut[:]) {
    let start = clock_ns();
    let count = min(out.len - 1, ctx.program.jobs - 1);
    var ids: i64[>..] = [];
    for i in 0..count {
        let id = launch_part(ctx, out[i]);
        if id >= 0 { ids.push(id); }
    }
    let sent = clock_ns();
    validation.send += sent - start;
    gp_life_val_range(ctx, out, count, out.len);
    let local = clock_ns();
    validation.local += local - sent;
    var err: u8[>..] = [];
    var completed = 0;
    for id in ids {
        if thread_wait(id, err) {
            let reply = qget<ValReply>();
            validation.remote = max(validation.remote, reply.elapsed);
            receive_part(reply, out[reply.bucket]);
            completed += 1;
        }
    }
    // An unstarted or trapped worker leaves an empty result. The ordinary
    // root walk still validates every frame missing from the ordered merge.
    validation.workers += completed;
    validation.fallbacks += count - completed;
    let end = clock_ns();
    validation.wait += end - local;
    validation.split += end - start;
}
