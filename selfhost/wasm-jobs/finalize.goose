
// Only the optional emission instance enables this path. Each thread_fn has
// private globals. The parent keeps the default for any serial retry.
var cg_pipeline_allowed = false;
var cg_finalized: i64 = 0;
let CG_BODY_BATCH: i64 = 8;

struct CgFinHdr {
    params: i32, count: i32, prelude: i32, no_regions: bool, ready: bool = false,
    locals_end: i32, events_end: i32, code_end: i32,
}
struct CgFinBatch {
    count: i64 = 0, hdrs_end: i64 = 0, locals_end: i64 = 0, events_end: i64 = 0,
    data: u8[>..] = [],
}
struct CgBodyReply { count: i64, data: u8[>..] }

var cg_fin_hdrs: CgFinHdr[>..] = [];
var cg_fin_locals: u8[>..] = [];
var cg_fin_events: WbEvent[>..] = [];
var cg_fin_code: u8[>..] = [];
var cg_fin_inflight: i64 = 0;

fn cg_fin_clear() {
    cg_fin_hdrs.clear(); cg_fin_locals.clear(); cg_fin_events.clear(); cg_fin_code.clear();
    cg_fin_inflight = 0;
}

inline fn cg_pack_raw(out: u8[>..]&, raw: const u8[:]) {
    wb_u(out, raw.len);
    out.append(raw);
}

fn cg_fin_flush() {
    if cg_fin_hdrs.len == 0 { return; }
    var msg = CgFinBatch { count: cg_fin_hdrs.len };
    cg_pack_raw(msg.data, bytes_of(cg_fin_hdrs)); msg.hdrs_end = msg.data.len;
    msg.data.append(cg_fin_locals); msg.locals_end = msg.data.len;
    cg_pack_raw(msg.data, bytes_of(cg_fin_events)); msg.events_end = msg.data.len;
    msg.data.append(cg_fin_code);
    assert(qput(msg));
    cg_fin_inflight += 1;
    cg_fin_hdrs.clear(); cg_fin_locals.clear(); cg_fin_events.clear(); cg_fin_code.clear();
}

fn cg_send_body(s: CgEmitScratch&, params: i64, count: i64, prelude: i64, no_regions: bool) {
    for k in s.locals { cg_fin_locals.push(k as u8); }
    cg_fin_events.append(s.events);
    cg_fin_code.append(s.code);
    cg_fin_hdrs.push(CgFinHdr {
        params: params as i32, count: count as i32, prelude: prelude as i32, no_regions: no_regions,
        locals_end: cg_fin_locals.len as i32, events_end: cg_fin_events.len as i32, code_end: cg_fin_code.len as i32,
    });
    if cg_fin_hdrs.len >= CG_BODY_BATCH || cg_fin_code.len >= 65536 { cg_fin_flush(); }
}

// Fully assembled bodies still need to travel through the FIFO in definition order.
fn cg_send_ready_body(body: const u8[:]) {
    cg_fin_code.append(body);
    cg_fin_hdrs.push(CgFinHdr {
        params: 0, count: 0, prelude: 0, no_regions: true, ready: true,
        locals_end: cg_fin_locals.len as i32, events_end: cg_fin_events.len as i32, code_end: cg_fin_code.len as i32,
    });
    if cg_fin_hdrs.len >= CG_BODY_BATCH || cg_fin_code.len >= 65536 { cg_fin_flush(); }
}

// One FIFO in each direction preserves definition order. Limit outstanding
// work to two batches. A contained failure on either side must not strand
// the peer in a blocking qget. A timeout discards speculative emission.
fn cg_receive_bodies(bodies: u8[>..]&) -> i64 {
    let reply, got = qget<CgBodyReply>(5000);
    assert(got && reply.count > 0);
    bodies.append(reply.data);
    return reply.count;
}

thread_fn cg_finalize_bodies() {
    var body: u8[>..] = []; var fixes: CgFixup[>..] = [];
    var f_locals: i64[>..] = []; var f_code: u8[>..] = [];
    var rw_locals: WbLocal[>..] = []; var rw_loop_end: i32[>..] = [];
    var rw_frames: WbFrame[>..] = []; var rw_undo: i32[>..] = []; var rw_covers: i32[>..] = []; var rw_active_loops: i32[>..] = [];
    var rw_head: i32[>..] = []; var rw_kinds: i64[>..] = []; var rw_ends: i32[>..] = [];
    var reuse = WbReuseScratch {
        locals: rw_locals, loop_end: rw_loop_end, frames: rw_frames, undo: rw_undo, covers: rw_covers,
        active_loops: rw_active_loops, head: rw_head, kinds: rw_kinds, ends: rw_ends,
    };
    while true {
        var batch, got = qget<CgFinBatch>(20000);
        if !got { return; }
        let count = batch.count;
        if count == 0 { break; }
        var hdrs, ok0 = from_bytes<CgFinHdr[>..]>(batch.data[..batch.hdrs_end]);
        let locals: const u8[:] = batch.data[batch.hdrs_end..batch.locals_end];
        var events, ok2 = from_bytes<WbEvent[>..]>(batch.data[batch.locals_end..batch.events_end]);
        assert(ok0 && ok2 && hdrs.len == count);
        let code_base = batch.events_end;
        var reply = CgBodyReply { count: count, data: [] };
        var l0: i64 = 0; var e0: i64 = 0; var c0: i64 = 0;
        for h in hdrs {
            let l1 = h.locals_end as i64; let e1 = h.events_end as i64; let c1 = h.code_end as i64;
            if h.ready {
                wb_u(reply.data, c1 - c0); wb_raw(reply.data, batch.data[code_base + c0..code_base + c1]);
                c0 = c1;
                continue;
            }
            f_locals.clear(); for b in locals[l0..l1] { f_locals.push(b as i64); }
            f_code.clear(); f_code.append(batch.data[code_base + c0..code_base + c1]);
            body.clear();
            wb_reuse_body(body, f_locals, f_code, h.params as i64, events[e0..e1],
                          h.count as i64, h.prelude as i64, h.no_regions, reuse, fixes[..]);
            wb_u(reply.data, body.len); wb_raw(reply.data, body);
            l0 = l1; e0 = e1; c0 = c1;
        }
        assert(qput(reply));
    }
}

fn cg_spawn_fin0() -> i64 { return thread_spawn_contained(cg_finalize_bodies); }

// ============================================================================
// Streaming Compact-Batch Split Worker (overlap8)
// Strictly confined to the staged emit_checked worker path (--jobs >= 3).
// Sends only ~2.7 MB of declaration stubs at startup, then streams 16-function
// compacted AST batches (~0.6 MB) over bounded queues and truncates the
// worker's AST buffer back to stub_len after every batch.
// ============================================================================
var cg_split_budget: i64 = 0;
let CG_SPLIT_BLOCK: i64 = 16;

inline fn cg_cs_block_owner(blk: i64, n_workers: i64) -> i64 {
    if n_workers <= 1 { return if ((blk * 8) % 15) >= 7 { 1 } else { 0 }; }
    if n_workers == 2 { return if (blk & 3) != 0 { 1 } else { 0 }; }
    if n_workers == 3 { return if (blk % 6) != 0 { 1 } else { 0 }; }
    return if (blk % 10) != 0 { 1 } else { 0 };
}

struct CgCsModHdr {
    run_bounds: bool = false,
    stub_len: i64 = 0, stub_tok_len: i64 = 0, stub_text_len: i64 = 0, stub_ex_len: i64 = 0,
    n_old: i64 = 0, n_src: i64 = 0, n_crn: i64 = 0,
    entry: i64 = -1, first_decl_source: i64 = 0, node_extra_neg: i64 = 0,
    optimization: i64 = 0, pointer_bytes: i64 = 4, control_bytes: i64 = 24, control_align: i64 = 4,
    initial_pages: i64 = 1, maximum_pages: i64 = 1, expansion_limit: i64 = 0, stack_reserve: i64 = 0,
    wide: bool = false, debug: bool = false, library: bool = false, unwinding: bool = false,
    wasm_outline: bool = false, worker_arrays: bool = false, region_stats: bool = false, bundled_host: bool = false,
    wasm_sparse_stacks: bool = false, wasm_stack_reserve: i64 = 0,
    wasm_multi_memory: bool = false, wasm_multi_memory_count: i64 = 96, wasm_custom_page_sizes: bool = false, mm_base: i64 = -1,
    mm_known_banks: i64 = -1, mm_overflow: bool = false,
    start_binding: i64 = -1, start_binding_count: i64 = 0, ref_cast_scan: i64 = 0,
    next_data: i64 = 1024, stack_limit: i64 = 0, thunk_count: i64 = 0, late_base: i64 = -1,
    region_count: i64 = 0, global_region_count: i64 = 0,
    regions_enabled: bool = false, nonlocal_returns: bool = false, ordinary_owners: bool = false,
    safe_refs: bool = false, omit_publications: bool = false,
    region_table_address: i64 = 0, region_meta_address: i64 = 0, host_reserve: i64 = -1, host_reserve_type: i64 = -1,
    start: i64 = -1, allocator: i64 = -1, float_wrap: i64 = -1, resolver: i64 = -1, forward_helper: i64 = -1,
    copy_both_helper: i64 = -1, copy_src_helper: i64 = -1, copy_dst_helper: i64 = -1, resolve_slice_helper: i64 = -1,
    header_helper: i64 = -1, prefix_helper: i64 = -1, pool_global: i64 = -1,
    span_scratch: i64 = -1, pool_state_fn: i64 = -1,
    spans_newnode: i64 = -1, spans_fix: i64 = -1, spans_delete: i64 = -1, spans_insert: i64 = -1,
    spans_near: i64 = -1, spans_release: i64 = -1, spans_alloc: i64 = -1, spans_free: i64 = -1, spans_regrow: i64 = -1,
    spc_nodes_type: i64 = -1, spc_push: i64 = -1, spc_newnode: i64 = -1, spc_fix: i64 = -1,
    spc_delete: i64 = -1, spc_insert: i64 = -1, spc_near: i64 = -1, spc_release: i64 = -1,
    spc_place: i64 = -1, spc_free: i64 = -1, spc_regrow: i64 = -1, spc_trim: i64 = -1,
    owner_view: i64 = -1, update_length: i64 = -1, format_f32: i64 = -1, format_f64: i64 = -1,
    empty_region: i64 = -1, extend_memory: i64 = -1, append_bytes: i64 = -1, byte_owner: i64 = -1, frame_alloc: i64 = -1,
    sparse_grow: i64 = -1,
    raw_append: i64 = -1, raw_append_type: i64 = -1,
    has_threads: bool = false,
    imp_thread_spawnv: i64 = -1, imp_thread_array: i64 = -1,
    imp_hw_threads: i64 = -1, imp_thread_spawn: i64 = -1, imp_thread_wait: i64 = -1,
    imp_qput: i64 = -1, imp_qget: i64 = -1, imp_qpoll: i64 = -1, imp_qlimit: i64 = -1,
    packet_alloc: i64 = -1, worker_entry: i64 = -1, worker_region_fn: i64 = -1,
}

struct CgCsBatch {
    stop: bool = false, b_start: i64 = 0, b_end: i64 = 0,
    e_nodes: i64 = 0, e_reg: i64 = 0, e_ex: i64 = 0, e_tok: i64 = 0, e_text: i64 = 0,
    e_sites: i64 = 0, n_snext: i64 = 0, n_brk: i64 = 0,
    data: u8[>..] = [],
}

struct CgCsChunk {
    first: i64 = 0, done: bool = false, publishes: bool = false, failed: bool = false,
    e_res: i64 = 0, e_body: i64 = 0, e_calls: i64 = 0, e_reqs: i64 = 0, e_pay: i64 = 0,
    data: u8[>..] = [],
}

fn cg_cs_recv_chunk() -> CgCsChunk, bool { return qget<CgCsChunk>(15000); }
fn cg_cs_unpack_tokens(raw: const u8[:], out: Token[>..]&) -> bool {
    let arr, ok = from_bytes<Token[>..]>(raw);
    if !ok { return false; }
    out.append(arr);
    return true;
}
fn cg_cs_unpack_extras(raw: const u8[:], out: NodeExtra[>..]&) -> bool {
    let arr, ok = from_bytes<NodeExtra[>..]>(raw);
    if !ok { return false; }
    out.append(arr);
    return true;
}
fn cg_cs_unpack_i32(raw: const u8[:], out: i32[>..]&) -> bool {
    let arr, ok = from_bytes<i32[>..]>(raw);
    if !ok { return false; }
    out.append(arr);
    return true;
}

inline fn cg_unpack_chunk(buf: const u8[:], at: i64&) -> const u8[:] {
    let start = at;
    let n = wb_read_unsigned(buf, at);
    at += n;
    return buf[start..at];
}
inline fn cg_unpack_raw_bytes(buf: const u8[:], at: i64&) -> const u8[:] {
    let n = wb_read_unsigned(buf, at);
    let s = buf[at..at + n];
    at += n;
    return s;
}

fn cg_cs_push_tok(text: const u8[:], t: Token, dst_tokens: Token[>..]&, dst_text: u8[>..]&,
                  stub_tok_base: i64, stub_text_base: i64, is_str: bool, need_text: bool) -> i32 {
    var ct = t;
    if is_str {
        let s = ct.text_start as i64; let n = ct.text_len as i64;
        ct.start = 0; ct.end = 0;
        if s >= 0 && n > 0 && s + n <= text.len {
            ct.text_start = (stub_text_base + dst_text.len) as i32;
            dst_text.append(text[s..s + n]);
        } else {
            ct.text_start = 0; ct.text_len = 0;
        }
    } else if need_text {
        let s = ct.start as i64; let e = ct.end as i64;
        ct.text_start = 0; ct.text_len = 0;
        if s >= 0 && e > s && e <= text.len {
            let nb = (stub_text_base + dst_text.len) as i32;
            dst_text.append(text[s..e]);
            ct.start = nb; ct.end = nb + ((e - s) as i32);
        } else {
            ct.start = 0; ct.end = 0;
        }
    } else {
        ct.start = 0; ct.end = 0; ct.text_start = 0; ct.text_len = 0;
    }
    let idx = (stub_tok_base + dst_tokens.len) as i32;
    dst_tokens.push(ct);
    return idx;
}

inline fn cg_cs_enq(nodes: const Node[:], stub_remap: i32[:], reg_memo: const u8[:],
                    dst_nodes: Node[:], dst_reg: u8[:], dst_src_old: i32[:], dst_old_ids: i32[:],
                    dst_len: i64&, old_len: i64&, overflow: bool&,
                    stub_base: i64, is_stub: bool, old: i64, sym_is_node: bool) -> i32 {
    if old < 0 || old >= nodes.len { return -1; }
    let snode: const Node& = nodes[old];
    let skip_map = !is_stub && snode.kind >= N_INTEGER && snode.kind <= N_NULL && (snode.flags & F_HAS_EXTRA) == 0;
    if !skip_map {
        let ex = stub_remap[old];
        if ex >= 0 { return ex; }
    }
    let li = dst_len;
    if li >= dst_nodes.len { overflow = true; return -1; }
    dst_nodes[li] = snode;
    dst_nodes[li].next = -1;
    dst_src_old[li] = old as i32;
    var rm: u8 = if old < reg_memo.len { reg_memo[old] } else { 0 };
    if sym_is_node { rm |= 128; }
    dst_reg[li] = rm;
    dst_len = li + 1;
    let new_id = (stub_base + li) as i32;
    if !skip_map {
        let oi = old_len;
        if oi >= dst_old_ids.len { overflow = true; return -1; }
        stub_remap[old] = new_id;
        dst_old_ids[oi] = old as i32;
        old_len = oi + 1;
    }
    return new_id;
}

fn cg_cs_enq_cold(nodes: const Node[:], stub_remap: i32[:], reg_memo: const u8[:],
                  dst_nodes: Node[:], dst_reg: u8[:], dst_src_old: i32[:], dst_old_ids: i32[:],
                  dst_len: i64&, old_len: i64&, overflow: bool&,
                  stub_base: i64, is_stub: bool, old: i64, sym_is_node: bool) -> i32 {
    return cg_cs_enq(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                     dst_len, old_len, overflow, stub_base, is_stub, old, sym_is_node);
}

fn cg_cs_enq_list(nodes: const Node[:], stub_remap: i32[:], reg_memo: const u8[:],
                  dst_nodes: Node[:], dst_reg: u8[:], dst_src_old: i32[:], dst_old_ids: i32[:],
                  dst_stub_nexts: i32[>..]&, dst_len: i64&, old_len: i64&, overflow: bool&,
                  stub_base: i64, is_stub: bool, head_old: i64, child_sym_node: bool) -> i32 {
    var c = head_old; var head: i32 = -1; var prev: i64 = -1;
    while c >= 0 {
        let cp = cg_cs_enq(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                           dst_len, old_len, overflow, stub_base, is_stub, c, child_sym_node);
        if overflow { return -1; }
        if prev < 0 { head = cp; }
        else if prev >= stub_base { dst_nodes[prev - stub_base].next = cp; }
        else if !is_stub { dst_stub_nexts.push(prev as i32); dst_stub_nexts.push(cp); }
        prev = cp as i64;
        c = nodes[c].next as i64;
    }
    return head;
}

fn cg_cs_pack_extra_bfs(p: const Program&, nodes: const Node[:], stub_remap: i32[:], reg_memo: const u8[:],
                        dst_nodes: Node[:], dst_reg: u8[:], dst_src_old: i32[:], dst_old_ids: i32[:],
                        dst_extras: NodeExtra[>..]&, dst_stub_nexts: i32[>..]&,
                        dst_len: i64&, old_len: i64&, overflow: bool&,
                        stub_base: i64, is_stub: bool, old: i64, new_id: i64) {
    var ex = node_extra_get(p, old);
    ex.node = new_id as i32;
    if ex.origin >= 0 {
        ex.origin = cg_cs_enq_cold(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                   dst_len, old_len, overflow, stub_base, is_stub, ex.origin as i64, false);
    }
    if !overflow && ex.captures >= 0 {
        ex.captures = cg_cs_enq_list(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                     dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, ex.captures as i64, false);
    }
    if !overflow && ex.named_results >= 0 {
        ex.named_results = cg_cs_enq_list(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                          dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, ex.named_results as i64, false);
    }
    if !overflow && ex.expansion_binding >= 0 {
        ex.expansion_binding = cg_cs_enq_cold(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                              dst_len, old_len, overflow, stub_base, is_stub, ex.expansion_binding as i64, false);
    }
    dst_extras.push(ex);
}

fn cg_cs_bfs_drain(p: const Program&, nodes: const Node[:], tokens: const Token[:], text: const u8[:],
                   stub_remap: i32[:], src_info: const i64[:], reg_memo: const u8[:], opt_states: const u8[:],
                   dst_nodes: Node[:], dst_reg: u8[:], dst_src_old: i32[:], dst_old_ids: i32[:],
                   dst_extras: NodeExtra[>..]&, dst_tokens: Token[>..]&, dst_text: u8[>..]&,
                   dst_sites: InlineSite[>..]&, dst_stub_nexts: i32[>..]&, dst_has_break: i32[>..]&,
                   stub_base: i64, stub_tok_base: i64, stub_text_base: i64, site_min_node: i64,
                   is_stub: bool, record_breaks: bool,
                   dst_len: i64&, old_len: i64&, overflow: bool&) {
    let tok_len = tokens.len;
    let src_len = src_info.len;
    let node_len = nodes.len;
    let opt_len = opt_states.len;
    var scan: i64 = 0;
    while scan < dst_len && !overflow {
        let old = dst_src_old[scan] as i64;
        let new_id = stub_base + scan;
        let raw_rm = dst_reg[scan];
        let sym_is_node = (raw_rm & 128) != 0;
        if sym_is_node { dst_reg[scan] = raw_rm & 127; }
        let d: Node& = dst_nodes[scan];
        let kind = d.kind as i64;
        let flags = d.flags;
        let old_tok = d.token as i64;
        let sym = d.symbol as i64;

        var new_tok: i32 = -1;
        var tok_lib = false;
        if old_tok >= 0 && old_tok < tok_len {
            let t: const Token& = tokens[old_tok];
            let tok_src = t.source as i64;
            let is_str = kind == N_STRING || (t.kind as i64) == T_STRLIT;
            if tok_src < src_len {
                let info = src_info[tok_src];
                tok_lib = (info & 2147483648) != 0;
                if !is_str && (sym >= 0 || (kind != N_MEMBER && kind != N_NAME)) &&
                   t.flags != CTX_UNDERSCORE && (flags & F_EXTERN) == 0 {
                    let ln = t.line as i64;
                    if ln >= 0 && ln <= (info & 2147483647) {
                        new_tok = ((info >> 32) + ln) as i32;
                    } else {
                        new_tok = cg_cs_push_tok(text, t, dst_tokens, dst_text, stub_tok_base, stub_text_base, false, false);
                    }
                } else {
                    new_tok = cg_cs_push_tok(text, t, dst_tokens, dst_text, stub_tok_base, stub_text_base, is_str, true);
                }
            } else {
                new_tok = cg_cs_push_tok(text, t, dst_tokens, dst_text, stub_tok_base, stub_text_base, is_str,
                    is_str || (sym < 0 && (kind == N_MEMBER || kind == N_NAME)) || t.flags == CTX_UNDERSCORE || (flags & F_EXTERN) != 0);
            }
        }
        d.token = new_tok;

        if old >= site_min_node && tok_lib {
            let loc = location_token(p, old);
            if loc != old_tok {
                var site: i64 = -1;
                if loc >= 0 && loc < tok_len {
                    let lt: const Token& = tokens[loc];
                    let ls = lt.source as i64; let lln = lt.line as i64;
                    if ls < src_len && lln >= 0 && lln <= (src_info[ls] & 2147483647) {
                        site = (src_info[ls] >> 32) + lln;
                    } else {
                        site = cg_cs_push_tok(text, lt, dst_tokens, dst_text, stub_tok_base, stub_text_base, false, false) as i64;
                    }
                }
                let sl = dst_sites.len - 1;
                if sl >= 0 && dst_sites[sl].end == new_id && dst_sites[sl].site == site {
                    dst_sites[sl].end = new_id + 1;
                } else {
                    dst_sites.push(InlineSite { first: new_id, end: new_id + 1, site: site });
                }
            }
        }

        if !sym_is_node && (flags & F_HAS_EXTRA) == 0 &&
           ((kind >= N_INTEGER && kind <= N_NULL) || (kind == N_NAME && (d.first & d.left & d.right & d.third) < 0)) {
            d.first = -1; d.last = -1; d.left = -1; d.right = -1; d.third = -1;
            scan += 1; continue;
        }
        let first = d.first as i64; let left = d.left as i64;
        let right = d.right as i64; let third = d.third as i64;
        d.first = -1; d.last = -1; d.left = -1; d.right = -1; d.third = -1;

        if (kind == N_FUNCTION || kind == N_FUNCTION_VALUE) && (flags & F_EXTERN) != 0 &&
           d.integer >= 0 && d.integer < tok_len && (tokens[d.integer].kind as i64) == T_STRLIT {
            d.integer = cg_cs_push_tok(text, tokens[d.integer], dst_tokens, dst_text, stub_tok_base, stub_text_base, true, true) as i64;
        }
        if (kind == N_BREAK || kind == N_CONTINUE) && sym >= 0 {
            d.symbol = if sym < stub_remap.len && stub_remap[sym] >= 0 { stub_remap[sym] } else { -1 };
        } else if (kind == N_MEMBER || kind == N_RECORD || sym_is_node) && sym >= 0 && sym < node_len &&
                  (kind == N_MEMBER || kind == N_RECORD || nodes[sym].kind == N_FIELD || nodes[sym].kind == N_VARIANT) {
            d.symbol = cg_cs_enq_cold(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                      dst_len, old_len, overflow, stub_base, is_stub, sym, false);
        }
        if record_breaks && (kind == N_BLOCK || kind == N_LOOP || kind == N_WHILE || kind == N_FOR) &&
           old < opt_len && (opt_states[old] & OPT_HAS_BREAK) != 0 {
            dst_has_break.push(new_id as i32);
        }
        if (flags & F_HAS_EXTRA) != 0 {
            cg_cs_pack_extra_bfs(p, nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                 dst_extras, dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, old, new_id);
        }
        if (kind >= N_INTEGER && kind <= N_NULL) || (kind == N_NAME && (first & left & right & third) < 0) {
            scan += 1; continue;
        }

        if first >= 0 {
            let child_sym_node = kind == N_RECORD || kind == N_PATTERN;
            var c = first; var head: i32 = -1; var prev: i64 = -1;
            while c >= 0 {
                let cp = cg_cs_enq(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                   dst_len, old_len, overflow, stub_base, is_stub, c, child_sym_node);
                if overflow { break; }
                if prev < 0 { head = cp; }
                else if prev >= stub_base { dst_nodes[prev - stub_base].next = cp; }
                else if !is_stub { dst_stub_nexts.push(prev as i32); dst_stub_nexts.push(cp); }
                prev = cp as i64;
                c = nodes[c].next as i64;
            }
            d.first = head;
            d.last = prev as i32;
        }
        if left >= 0 {
            if kind == N_BREAK {
                d.left = cg_cs_enq_list(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                        dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, left, false);
            } else {
                d.left = cg_cs_enq(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                   dst_len, old_len, overflow, stub_base, is_stub, left,
                                   kind == N_ARM || (sym_is_node && kind == N_BINARY));
            }
        }
        if right >= 0 {
            if kind == N_FUNCTION || kind == N_FUNCTION_VALUE {
            } else if is_stub && kind == N_VARIABLE && sym >= 0 && sym < p.symbols.len && (p.symbols[sym].flags & S_GLOBAL) != 0 {
            } else if kind == N_VARIABLE || kind == N_RECORD {
                d.right = cg_cs_enq_list(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                         dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, right, false);
            } else {
                d.right = cg_cs_enq(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                    dst_len, old_len, overflow, stub_base, is_stub, right, sym_is_node && kind == N_BINARY);
            }
        }
        if third >= 0 && (kind != N_CALL || (flags & F_DISPATCH) != 0) {
            if kind == N_CALL && (flags & F_DISPATCH) != 0 {
                d.third = cg_cs_enq_list(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                         dst_stub_nexts, dst_len, old_len, overflow, stub_base, is_stub, third, false);
            } else {
                d.third = cg_cs_enq_cold(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                         dst_len, old_len, overflow, stub_base, is_stub, third, false);
            }
        }
        let old_aux = d.aux;
        if kind == N_CALL && old_aux >= 0 && sym >= 0 && sym < p.symbols.len {
            let cs: const Symbol& = p.symbols[sym];
            if (cs.flags & S_BUILTIN) != 0 && (cs.index == 33 || cs.index == 34) {
                d.aux = cg_cs_enq_cold(nodes, stub_remap, reg_memo, dst_nodes, dst_reg, dst_src_old, dst_old_ids,
                                       dst_len, old_len, overflow, stub_base, is_stub, old_aux as i64, false);
            }
        }
        scan += 1;
    }
}

fn cg_emit_patched_body_direct(bodies: u8[>..]&, body: u8[:], fixups: const CgFixup[:], reqs: const CgDeferredReq[:],
                               resolved: const i64[:], fn_line: i64, fix_vals: i64[>..]&) {
    fix_vals.clear();
    var out_len = body.len;
    for fixup in fixups {
        var value: i64 = 0; var width: i64 = 8;
        if fixup.enc_kind == CG_ENC_LINE {
            value = ((fn_line + fixup.req_idx) as! u32) as! i32;
            width = wb_s_width(value);
        } else {
            value = resolved[fixup.req_idx];
            if fixup.enc_kind == CG_ENC_U32 { width = wb_u_width(value); }
            else if fixup.enc_kind != CG_ENC_SLICE64 {
                if fixup.enc_kind == CG_ENC_I32 { value = (value as! u32) as! i32; }
                else if fixup.enc_kind == CG_ENC_SLICE32 { value |= reqs[fixup.req_idx].payload_len << 32; }
                width = wb_s_width(value);
            }
        }
        fix_vals.push(value);
        out_len += width - (fixup.dummy_len as i64);
    }
    wb_u(bodies, out_len);
    var copied: i64 = 0;
    for fixup, fi in fixups {
        if fixup.raw_off > copied { wb_raw(bodies, body[copied..fixup.raw_off]); }
        let value = fix_vals[fi];
        let ek = fixup.enc_kind;
        if ek == CG_ENC_U32 { wb_u(bodies, value); }
        else if ek == CG_ENC_SLICE64 {
            for part in 0..8 { wb_byte(bodies, value >> (part * 8)); }
        } else { wb_s(bodies, value); }
        copied = fixup.raw_off + (fixup.dummy_len as i64);
    }
    if copied < body.len { wb_raw(bodies, body[copied..]); }
}

struct CgCsPending {
    first: i64 = 0, start: i64 = 0, len: i64 = 0,
    publishes: bool = false, failed: bool = false,
    e_res: i64 = 0, e_body: i64 = 0, e_calls: i64 = 0, e_reqs: i64 = 0, e_pay: i64 = 0,
}

fn cg_cs_replay_raw(p: Program&, m: CgModule&, first: i64, e_res: i64, e_body: i64, e_calls: i64, e_reqs: i64, e_pay: i64,
                    data: const u8[:], bodies: u8[>..]&, resolved: i64[>..]&, fix_vals: i64[>..]&, cur: i64&) -> bool {
    var results, ok1 = from_bytes<WasmBodyResult[>..]>(data[..e_res]);
    let body_all = data[e_res..e_body];
    var calls, ok2 = from_bytes<RegionCall[>..]>(data[e_body..e_calls]);
    var reqs_all, ok3 = from_bytes<CgDeferredReq[>..]>(data[e_calls..e_reqs]);
    let pay_all = data[e_reqs..e_pay];
    var fix_all, ok4 = from_bytes<CgFixup[>..]>(data[e_pay..]);
    if !ok1 || !ok2 || !ok3 || !ok4 { return false; }
    if results.len == 0 { return true; }
    if first != cur { return false; }
    var b_off: i64 = 0; var c_off: i64 = 0; var r_off: i64 = 0; var p_off: i64 = 0; var f_off: i64 = 0;
    for result in results {
        let index = cur;
        if result.status != WASM_OK { return false; }
        if m.omit_publications && result.publishes { m.publication_required = true; return false; }
        let reqs = reqs_all[r_off..r_off + result.reqs_len];
        let pay = pay_all[p_off..p_off + result.payload_len];
        if result.reqs_len > 0 { cg_resolve_wasm_requests(m, reqs, pay, resolved); }
        let b_slice = body_all[b_off..b_off + result.body_len];
        if result.fixups_len == 0 {
            wb_u(bodies, b_slice.len); wb_raw(bodies, b_slice);
        } else {
            let fnode = m.functions[index].node;
            let ftok = if fnode >= 0 && fnode < p.nodes.len { p.nodes[fnode].token } else { -1 };
            let fn_line = if ftok >= 0 && ftok < p.tokens.len { p.tokens[ftok].line } else { 0 };
            cg_emit_patched_body_direct(bodies, b_slice, fix_all[f_off..f_off + result.fixups_len], reqs, resolved[..], fn_line, fix_vals);
        }
        m.region_functions[index].own = result.region_own;
        if result.calls_len > 0 { m.region_calls.append(calls[c_off..c_off + result.calls_len]); }
        b_off += result.body_len; c_off += result.calls_len;
        r_off += result.reqs_len; p_off += result.payload_len; f_off += result.fixups_len;
        cur += 1;
    }
    return true;
}

fn cg_cs_recv_and_replay(p: Program&, m: CgModule&, bodies: u8[>..]&,
                         pending_hdrs: CgCsPending[>..]&, pending_data: u8[>..]&, w_inflight: i64&,
                         resolved: i64[>..]&, fix_vals: i64[>..]&, cur: i64&, b_end: i64) -> bool {
    var pi: i64 = -1;
    for i in 0..pending_hdrs.len {
        if pending_hdrs[i].first == cur { pi = i; break; }
    }
    if pi >= 0 {
        let ph = pending_hdrs[pi];
        let ok = cg_cs_replay_raw(p, m, ph.first, ph.e_res, ph.e_body, ph.e_calls, ph.e_reqs, ph.e_pay,
                                  pending_data[ph.start..ph.start + ph.len], bodies, resolved, fix_vals, cur);
        let last = pending_hdrs.len - 1;
        if pi != last { pending_hdrs[pi] = pending_hdrs[last]; }
        pending_hdrs.resize(last, CgCsPending {});
        if pending_hdrs.len == 0 { pending_data.clear(); }
        if !ok || ph.failed || ph.publishes || cur != b_end {
            if ph.publishes && m.omit_publications { m.publication_required = true; }
            return false;
        }
        return true;
    }
    while true {
        let chunk, got = cg_cs_recv_chunk();
        if !got { return false; }
        w_inflight -= 1;
        if chunk.first == cur {
            let ok = cg_cs_replay_raw(p, m, chunk.first, chunk.e_res, chunk.e_body, chunk.e_calls, chunk.e_reqs, chunk.e_pay,
                                      chunk.data[..], bodies, resolved, fix_vals, cur);
            if !ok || chunk.failed || chunk.publishes || cur != b_end {
                if chunk.publishes && m.omit_publications { m.publication_required = true; }
                return false;
            }
            return true;
        }
        let dstart = pending_data.len;
        pending_data.append(chunk.data);
        pending_hdrs.push(CgCsPending {
            first: chunk.first, start: dstart, len: chunk.data.len,
            publishes: chunk.publishes, failed: chunk.failed,
            e_res: chunk.e_res, e_body: chunk.e_body, e_calls: chunk.e_calls, e_reqs: chunk.e_reqs, e_pay: chunk.e_pay,
        });
    }
    return false;
}

inline fn cg_cs_map_lookup(keys: const i32[:], vals: const i32[:], mask: i64, old: i64) -> i64 {
    if old < 0 { return -1; }
    var slot = ((((old as! u64) * 2654435761) >> 15) as i64) & mask;
    let key32 = old as i32;
    while keys[slot] >= 0 {
        if keys[slot] == key32 { return vals[slot] as i64; }
        slot = (slot + 1) & mask;
    }
    return -1;
}

// Scoped helper on Worker-1: remaps symbols, types, functions, captures in-place using a
// compact open-addressed hash table over stub_old_ids (freed immediately on return), and
// constructs flat (source, line) tokens at 0..total_lines followed by exact_stub_tokens.
fn cg_cs_worker_remap(symbols: Symbol[>..]&, types: Type[>..]&, functions: CgFunction[>..]&,
                      captures: CgCapture[>..]&, exact_stub_tokens: const Token[:], tokens: Token[>..]&,
                      stub_old_ids: const i32[:], sym_dummy: const u8[:],
                      src_max_line: const i32[:], crn_pairs: const i64[:],
                      capture_row_by_node: i64[>..]&, stub_len: i64) {
    let s_used = stub_old_ids.len;
    let dummy_var = s_used;
    let dummy_bind = s_used + 1;
    let dummy_param = s_used + 2;
    let dummy_div = s_used + 3;
    let dummy_str_var = s_used + 5;

    var cap: i64 = 16384;
    while cap < s_used * 2 { cap *= 2; }
    let mask = cap - 1;
    var keys: i32[>..] = []; keys.resize(cap, -1);
    var vals: i32[>..] = []; vals.resize(cap, -1);
    for nid in 0..s_used {
        let old = stub_old_ids[nid] as i64;
        var slot = ((((old as! u64) * 2654435761) >> 15) as i64) & mask;
        while keys[slot] >= 0 { slot = (slot + 1) & mask; }
        keys[slot] = old as i32;
        vals[slot] = nid as i32;
    }

    for i in 0..symbols.len {
        let ws: Symbol& = symbols[i];
        ws.name_token = -1;
        let dk = sym_dummy[i];
        if dk != 0 {
            if dk == 1 { ws.node = dummy_var; }
            else if dk == 2 { ws.node = dummy_bind; }
            else if dk == 3 { ws.node = dummy_param; }
            else if dk == 4 { ws.node = dummy_div; }
            else if dk == 6 { ws.node = dummy_str_var; }
            else { ws.node = -1; }
        } else if ws.node >= 0 {
            ws.node = cg_cs_map_lookup(keys[..], vals[..], mask, ws.node);
        }
        if ws.owner >= 0 { ws.owner = cg_cs_map_lookup(keys[..], vals[..], mask, ws.owner); }
        if ws.component >= 0 { ws.component = cg_cs_map_lookup(keys[..], vals[..], mask, ws.component); }
        ws.provenance = -1;
    }
    for i in 0..types.len {
        let wt: Type& = types[i];
        wt.name_token = -1;
        wt.declaration = cg_cs_map_lookup(keys[..], vals[..], mask, wt.declaration);
        wt.first = cg_cs_map_lookup(keys[..], vals[..], mask, wt.first);
        wt.arguments = cg_cs_map_lookup(keys[..], vals[..], mask, wt.arguments);
        wt.tail = cg_cs_map_lookup(keys[..], vals[..], mask, wt.tail);
    }
    for i in 0..functions.len {
        functions[i].node = cg_cs_map_lookup(keys[..], vals[..], mask, functions[i].node);
    }
    for i in 0..captures.len {
        captures[i].function = cg_cs_map_lookup(keys[..], vals[..], mask, captures[i].function);
    }
    capture_row_by_node.resize(stub_len, -1);
    var pi: i64 = 0;
    while pi + 1 < crn_pairs.len {
        let fn_new = crn_pairs[pi];
        if fn_new >= 0 && fn_new < capture_row_by_node.len { capture_row_by_node[fn_new] = crn_pairs[pi + 1]; }
        pi += 2;
    }
    // Build flat (source, line) representative tokens at 0..total_lines, then append exact stub tokens.
    var total_lines: i64 = 0;
    for s in 0..src_max_line.len { total_lines += (src_max_line[s] as i64) + 1; }
    tokens.resize(total_lines, Token {});
    let tv: Token[:] = tokens[0..total_lines];
    var pos: i64 = 0;
    for s in 0..src_max_line.len {
        let ml = src_max_line[s] as i64;
        let su = s as u16;
        for ln in 0..ml + 1 {
            let tk: Token& = tv[pos];
            tk.line = ln as i32; tk.source = su;
            pos += 1;
        }
    }
    if exact_stub_tokens.len > 0 { tokens.append(exact_stub_tokens); }
}

fn cg_cs_worker_step(p: Program&, m: CgModule&, h: const CgCsModHdr&,
                     opt_facts: const OptFact[:], var_elems: const bool[:],
                     w_states: u8[>..]&, slots: CgSlot[>..]&, scratch: CgEmitScratch&,
                     c_res: WasmBodyResult[>..]&, c_body: u8[>..]&, c_calls: RegionCall[>..]&,
                     c_reqs: CgDeferredReq[>..]&, c_pay: u8[>..]&, c_fix: CgFixup[>..]&,
                     b_tasks: i64[>..]&, b_extras: NodeExtra[>..]&, b_ints: i32[>..]&,
                     halted: bool&) -> bool {
    let msg, got = qget<CgCsBatch>(15000);
    if !got || msg.stop { return false; }
    var rmsg = CgCsChunk { first: msg.b_start, done: halted };
    if !halted {
        let md = msg.data[..];
        var b_nodes, ok1 = from_bytes<Node[>..]>(md[..msg.e_nodes]);
        let b_reg = md[msg.e_nodes..msg.e_reg];
        b_extras.clear();
        let ok2 = cg_cs_unpack_extras(md[msg.e_reg..msg.e_ex], b_extras);
        let ok3 = cg_cs_unpack_tokens(md[msg.e_ex..msg.e_tok], p.tokens);
        let b_text = md[msg.e_tok..msg.e_text];
        var b_sites, ok4 = from_bytes<InlineSite[>..]>(md[msg.e_text..msg.e_sites]);
        b_ints.clear();
        let ok5 = cg_cs_unpack_i32(md[msg.e_sites..], b_ints);
        if !ok1 || !ok2 || !ok3 || !ok4 || !ok5 {
            p.tokens.resize(h.stub_tok_len, Token {});
            halted = true;
            rmsg.done = true; rmsg.failed = true;
        } else {
            p.nodes.append(b_nodes);
            m.region_memo.append(b_reg);
            p.text.append(b_text);
            p.inline_sites.append(b_sites);
            let need_n = p.nodes.len;
            if p.node_extra_direct.len < need_n { p.node_extra_direct.resize(need_n, 0); }
            for ex in b_extras {
                let eidx = p.node_extras.len;
                p.node_extras.push(ex);
                if ex.node >= 0 { p.node_extra_direct[ex.node] = (eidx + 1) as i32; }
            }
            let n_snext = msg.n_snext;
            let brk_end = n_snext + msg.n_brk;
            var sni: i64 = 0;
            while sni + 1 < n_snext {
                p.nodes[b_ints[sni] as i64].next = b_ints[sni + 1];
                sni += 2;
            }
            if h.run_bounds {
                if w_states.len < need_n { w_states.resize(need_n, 0); }
                for bi in n_snext..brk_end { w_states[b_ints[bi] as i64] = OPT_HAS_BREAK; }
            }
            b_tasks.clear();
            let b_count = msg.b_end - msg.b_start;
            for bi in 0..b_count {
                let fnode = m.functions[msg.b_start + bi].node;
                let body_id = b_ints[brk_end + bi * 2] as i64;
                let bflags = b_ints[brk_end + bi * 2 + 1] as i64;
                p.nodes[fnode].right = body_id as i32;
                if h.run_bounds && (bflags & 1) != 0 && body_id >= 0 {
                    if (bflags & 2) != 0 { w_states[fnode] |= OPT_HAS_BREAK; }
                    b_tasks.push(fnode);
                }
            }
            if h.run_bounds && b_tasks.len > 0 {
                opt_prove_tasks_inplace(p, opt_facts, w_states[..], var_elems, b_tasks[..]);
            }

            c_res.clear(); c_body.clear(); c_calls.clear(); c_reqs.clear(); c_pay.clear(); c_fix.clear();
            var hit_pub = false; var hit_fail = false;
            let sc_body: u8[>..]& = scratch.body;
            for index in msg.b_start..msg.b_end {
                let item = m.functions[index];
                m.batch.reqs_len = 0; m.batch.payload_len = 0; m.batch.fixups_len = 0; m.batch.calls_len = 0;
                m.batch.ext_line_cnt = 0; m.batch.ext_ovf_cnt = 0;
                cg_emit_function(p, m, item.node, index, item.elements, slots, scratch);
                let fn_failed = m.batch.failed || p.diagnostics.len > 0;
                let fn_pub = m.publication_required || (m.omit_publications && m.batch.publishes);
                if fn_failed { hit_fail = true; }
                if fn_pub { hit_pub = true; }
                if fn_failed || fn_pub {
                    c_res.push(WasmBodyResult { status: WASM_FALLBACK, publishes: m.batch.publishes });
                    break;
                }
                c_res.push(WasmBodyResult {
                    status: WASM_OK, publishes: m.batch.publishes, region_own: m.batch.region_own,
                    body_len: sc_body.len, calls_len: m.batch.calls_len, reqs_len: m.batch.reqs_len,
                    payload_len: m.batch.payload_len, fixups_len: m.batch.fixups_len,
                });
                c_body.append(sc_body);
                if m.batch.calls_len > 0 { c_calls.append(m.batch.calls[..m.batch.calls_len]); }
                if m.batch.reqs_len > 0 { c_reqs.append(m.batch.reqs[..m.batch.reqs_len]); }
                if m.batch.payload_len > 0 { c_pay.append(m.batch.payload[..m.batch.payload_len]); }
                if m.batch.fixups_len > 0 { c_fix.append(m.batch.fixups[..m.batch.fixups_len]); }
            }
            for bi in 0..b_count { p.nodes[m.functions[msg.b_start + bi].node].right = -1; }
            sni = 0;
            while sni + 1 < n_snext { p.nodes[b_ints[sni] as i64].next = -1; sni += 2; }
            for ex in b_extras { if ex.node >= 0 { p.node_extra_direct[ex.node] = 0; } }
            if h.run_bounds { for bi in n_snext..brk_end { w_states[b_ints[bi] as i64] = 0; } }
            p.nodes.resize(h.stub_len, Node {});
            m.region_memo.resize(h.stub_len, 0);
            p.tokens.resize(h.stub_tok_len, Token {});
            p.text.resize(h.stub_text_len, 0);
            p.node_extras.resize(h.stub_ex_len, NodeExtra {});
            p.inline_sites.clear();

            if hit_fail || hit_pub { halted = true; }
            rmsg.done = hit_fail || hit_pub; rmsg.publishes = hit_pub; rmsg.failed = hit_fail;
            cg_pack_raw(rmsg.data, bytes_of(c_res)); rmsg.e_res = rmsg.data.len;
            rmsg.data.append(c_body); rmsg.e_body = rmsg.data.len;
            cg_pack_raw(rmsg.data, bytes_of(c_calls)); rmsg.e_calls = rmsg.data.len;
            cg_pack_raw(rmsg.data, bytes_of(c_reqs)); rmsg.e_reqs = rmsg.data.len;
            rmsg.data.append(c_pay); rmsg.e_pay = rmsg.data.len;
            cg_pack_raw(rmsg.data, bytes_of(c_fix));
        }
    }
    assert(qput(rmsg));
    return true;
}

thread_fn cg_cs_worker(meta: u8[>..],
                       nodes: Node[>..], symbols: Symbol[>..], types: Type[>..],
                       text: u8[>..], functions: CgFunction[>..], opt_facts: OptFact[>..]) {
    let mb: const u8[:] = meta[..];
    var mpos: i64 = 0;
    var h_arr, okh = from_bytes<CgCsModHdr[>..]>(cg_unpack_chunk(mb, mpos));
    var exact_stub_tokens: Token[>..] = [];
    let okt = cg_cs_unpack_tokens(cg_unpack_chunk(mb, mpos), exact_stub_tokens);
    var sources, oks = from_bytes<Source[>..]>(cg_unpack_chunk(mb, mpos));
    var node_extras: NodeExtra[>..] = [];
    let oke = cg_cs_unpack_extras(cg_unpack_chunk(mb, mpos), node_extras);
    var region_memo: u8[>..] = []; region_memo.append(cg_unpack_raw_bytes(mb, mpos));
    var captures, okc = from_bytes<CgCapture[>..]>(cg_unpack_chunk(mb, mpos));
    var imports, oki = from_bytes<CgImport[>..]>(cg_unpack_chunk(mb, mpos));
    var capture_rows, okcr = from_bytes<CgCaptureRow[>..]>(cg_unpack_chunk(mb, mpos));
    var m_i64, ok64 = from_bytes<i64[>..]>(cg_unpack_chunk(mb, mpos));
    var m_i32: i32[>..] = [];
    let ok32 = cg_cs_unpack_i32(cg_unpack_chunk(mb, mpos), m_i32);
    let sym_dummy = cg_unpack_raw_bytes(mb, mpos);
    assert(okh && h_arr.len == 1 && okt && oks && oke && okc && oki && okcr && ok64 && ok32);
    let h: const CgCsModHdr& = h_arr[0];
    let crn_pairs: const i64[:] = m_i64[..h.n_crn];
    var thread_workers: i64[>..] = []; thread_workers.append(m_i64[h.n_crn..]);
    let stub_old_ids: const i32[:] = m_i32[..h.n_old];
    let src_max_line: const i32[:] = m_i32[h.n_old..h.n_old + h.n_src];
    let stub_has_break: const i32[:] = m_i32[h.n_old + h.n_src..];

    var capture_row_by_node: i64[>..] = [];
    var tokens: Token[>..] = [];
    cg_cs_worker_remap(symbols, types, functions, captures, exact_stub_tokens[..], tokens,
                       stub_old_ids, sym_dummy, src_max_line, crn_pairs,
                       capture_row_by_node, h.stub_len);

    var messages: u8[>..] = [];
    var node_extra_slots: i32[>..] = []; var node_extra_direct: i32[>..] = [];
    var token_columns: TokenColumn[>..] = []; var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var type_properties: i8[>..] = []; var builtin_symbols: i64[>..] = [];
    var type_buckets: TypeBucket[>..] = []; var type_links: TypeLink[>..] = [];
    var type_scan_marks: i64[>..] = []; var type_holds: i64[>..] = []; var enum_fixed_cache: i8[>..] = [];
    var inline_sites: InlineSite[>..] = []; var inst_stack: InstantiationSite[>..] = []; var reg_prof: i64[>..] = [];
    var idents = IdentPool {}; var cp: CacheProbe[>..] = []; var cpt: u8[>..] = []; var coro_d = CoroData {};

    let stub_len = h.stub_len;
    node_extra_direct.resize(stub_len + 16384, 0);
    for ex, idx in node_extras {
        if ex.node >= 0 && (ex.node as i64) < node_extra_direct.len { node_extra_direct[ex.node] = (idx + 1) as i32; }
    }
    var w_states: u8[>..] = [];
    if h.run_bounds {
        w_states.resize(stub_len + 16384, 0);
        for bid in stub_has_break { if bid >= 0 && (bid as i64) < w_states.len { w_states[bid] = OPT_HAS_BREAK; } }
    }
    meta.clear(); exact_stub_tokens.clear(); m_i32.clear(); m_i64.clear();

    var diag_index = DiagnosticIndex {};
    var p = Program {
        diag_index: diag_index,
        text: text, messages: messages, sources: sources, tokens: tokens,
        nodes: nodes, types: types, node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct,
        node_extras: node_extras, token_columns: token_columns, symbols: symbols,
        diagnostics: diagnostics, warnings: warnings, type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks,
        type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, instantiation_stack: inst_stack, region_profile: reg_prof,
        idents: idents, cache_probes: cp, cache_probe_text: cpt, coro: coro_d,
    };
    p.entry = h.entry; p.first_decl_source = h.first_decl_source; p.node_extra_neg = h.node_extra_neg;
    p.optimization = h.optimization; p.pointer_bytes = h.pointer_bytes;
    p.control_bytes = h.control_bytes; p.control_align = h.control_align;
    p.initial_pages = h.initial_pages; p.maximum_pages = h.maximum_pages;
    p.expansion_limit = h.expansion_limit; p.stack_reserve = h.stack_reserve;
    p.wide = h.wide; p.debug = h.debug; p.library = h.library; p.unwinding = h.unwinding;
    p.wasm_outline = h.wasm_outline; p.worker_arrays = h.worker_arrays;
    p.wasm_sparse_stacks = h.wasm_sparse_stacks; p.wasm_stack_reserve = h.wasm_stack_reserve;
    p.wasm_multi_memory = h.wasm_multi_memory; p.wasm_multi_memory_count = h.wasm_multi_memory_count; p.wasm_custom_page_sizes = h.wasm_custom_page_sizes;
    p.region_stats = h.region_stats; p.bundled_host = h.bundled_host;
    cg_wide = h.wide; cg_region_stats = h.region_stats;
    cg_sparse_stacks = h.wasm_sparse_stacks; cg_sparse_trim = h.wasm_sparse_stacks && h.regions_enabled;
    cg_mm_active = h.mm_base >= 0; cg_mm_base = h.mm_base;
    cg_mm_flat = false; cg_mm_tagged = cg_mm_active;
    cg_mm_known_banks = h.mm_known_banks; cg_mm_overflow = h.mm_overflow;
    if cg_mm_active && cg_mm_known_banks > 0 {
        let sh, bb, om, _ = cg_mm_bit_layout(p, cg_mm_known_banks);
        cg_mm_shift = sh; cg_mm_bank_bits = bb; cg_mm_off_mask = om;
    }
    if p.types.len > 0 { cg_cache_types(p); }

    var var_elems: bool[>..] = [];
    if h.run_bounds { opt_build_variable_elements(p, var_elems); }

    var functions_by_symbol: CgFunctionIndex[>..] = [];
    functions_by_symbol.resize(p.symbols.len, CgFunctionIndex {});
    for idx in 0..functions.len {
        functions[idx].first_binding = -1; functions[idx].last_binding = -1; functions[idx].binding_count = 0;
        let sym = functions[idx].symbol;
        if functions_by_symbol[sym].first < 0 { functions_by_symbol[sym].first = idx as i32; }
        if functions[idx].elements && functions_by_symbol[sym].elements < 0 { functions_by_symbol[sym].elements = idx as i32; }
    }
    var globals: i64[>..] = []; globals.resize(p.symbols.len, -1);
    var global_regions: i64[>..] = []; global_regions.resize(p.symbols.len, -1);
    var components = false; var nd: i64 = 1024; var grc: i64 = 0;
    for i in 0..p.symbols.len {
        let sym: const Symbol& = p.symbols[i];
        if sym.component_owner >= 0 { components = true; }
        if (sym.flags & S_GLOBAL) != 0 && sym.type_id >= 0 && sym.component_owner < 0 {
            nd = cg_align(nd, p.types[sym.type_id].align); globals[i] = nd; nd += cg_slot_size(p, sym.type_id);
            if cg_has_owner(p, sym.type_id) { global_regions[i] = grc; grc += cg_region_width(p, sym.type_id); }
        }
    }
    if components {
        for i in 0..p.symbols.len {
            let sym: const Symbol& = p.symbols[i];
            if sym.component_owner >= 0 && sym.component >= 0 && globals[sym.component_owner] >= 0 {
                globals[i] = globals[sym.component_owner] + p.nodes[sym.component].integer;
            }
        }
    }
    var symbol_next: i64[>..] = [];
    var capture_pair_slots: i64[>..] = [];
    var signatures: CgSignature[>..] = []; var signature_bytes: u8[>..] = []; var signature_slots: i64[>..] = [];
    var segments: CgSegment[>..] = []; var segment_slots: i64[>..] = []; var data: u8[>..] = [];
    var global_symbols: i64[>..] = []; var region_functions: RegionFunction[>..] = [];
    var region_calls: RegionCall[>..] = []; var late_helpers: CgLateHelper[>..] = [];
    var parameter_uses: CgParameterUse[>..] = [];
    var reqs: CgDeferredReq[>..] = []; var payload: u8[>..] = [];
    var fixups: CgFixup[>..] = []; var calls: RegionCall[>..] = [];
    let batch = CgBatchScratch { active: true, parameter_uses: parameter_uses, reqs: reqs, payload: payload, fixups: fixups, calls: calls };
    var m = CgModule {
        batch: batch, functions: functions, functions_by_symbol: functions_by_symbol,
        captures: captures, imports: imports, capture_rows: capture_rows,
        capture_row_by_node: capture_row_by_node, capture_pair_slots: capture_pair_slots,
        signatures: signatures, signature_bytes: signature_bytes, signature_slots: signature_slots,
        segments: segments, segment_slots: segment_slots, data: data,
        globals: globals, global_symbols: global_symbols, symbol_next: symbol_next,
        global_regions: global_regions, region_functions: region_functions,
        region_calls: region_calls, region_memo: region_memo, late_helpers: late_helpers,
        thread_workers: thread_workers,
        start_binding: h.start_binding, start_binding_count: h.start_binding_count, ref_cast_scan: h.ref_cast_scan,
        next_data: h.next_data, stack_limit: h.stack_limit, thunk_count: h.thunk_count, late_base: h.late_base,
        region_count: h.region_count, global_region_count: h.global_region_count,
        regions_enabled: h.regions_enabled, nonlocal_returns: h.nonlocal_returns, ordinary_owners: h.ordinary_owners,
        safe_refs: h.safe_refs, omit_publications: h.omit_publications,
        region_table_address: h.region_table_address, region_meta_address: h.region_meta_address, host_reserve: h.host_reserve, host_reserve_type: h.host_reserve_type,
        start: h.start, allocator: h.allocator, float_wrap: h.float_wrap, resolver: h.resolver, forward_helper: h.forward_helper,
        copy_both_helper: h.copy_both_helper, copy_src_helper: h.copy_src_helper, copy_dst_helper: h.copy_dst_helper, resolve_slice_helper: h.resolve_slice_helper,
        header_helper: h.header_helper, prefix_helper: h.prefix_helper, pool_global: h.pool_global,
        span_scratch: h.span_scratch, pool_state_fn: h.pool_state_fn,
        spans_newnode: h.spans_newnode, spans_fix: h.spans_fix, spans_delete: h.spans_delete, spans_insert: h.spans_insert,
        spans_near: h.spans_near, spans_release: h.spans_release, spans_alloc: h.spans_alloc, spans_free: h.spans_free, spans_regrow: h.spans_regrow,
        spc_nodes_type: h.spc_nodes_type, spc_push: h.spc_push, spc_newnode: h.spc_newnode, spc_fix: h.spc_fix,
        spc_delete: h.spc_delete, spc_insert: h.spc_insert, spc_near: h.spc_near, spc_release: h.spc_release,
        spc_place: h.spc_place, spc_free: h.spc_free, spc_regrow: h.spc_regrow, spc_trim: h.spc_trim,
        owner_view: h.owner_view, update_length: h.update_length, format_f32: h.format_f32, format_f64: h.format_f64,
        empty_region: h.empty_region, extend_memory: h.extend_memory, append_bytes: h.append_bytes, byte_owner: h.byte_owner, frame_alloc: h.frame_alloc,
        sparse_grow: h.sparse_grow,
        raw_append: h.raw_append, raw_append_type: h.raw_append_type,
        has_threads: h.has_threads,
        imp_thread_spawnv: h.imp_thread_spawnv, imp_thread_array: h.imp_thread_array,
        imp_hw_threads: h.imp_hw_threads, imp_thread_spawn: h.imp_thread_spawn, imp_thread_wait: h.imp_thread_wait,
        imp_qput: h.imp_qput, imp_qget: h.imp_qget, imp_qpoll: h.imp_qpoll, imp_qlimit: h.imp_qlimit,
        packet_alloc: h.packet_alloc, worker_entry: h.worker_entry, worker_region_fn: h.worker_region_fn,
        mm_base: h.mm_base,
    };
    cg_index_bindings(p, m);
    defer { cg_types.clear(); }

    var slots: CgSlot[>..] = [];
    var sc_events: WbEvent[>..] = []; var sc_code: u8[>..] = []; var sc_body: u8[>..] = []; var sc_locals: i64[>..] = [];
    var sc_addresses: CgFrameAddress[>..] = []; var sc_labels: i64[>..] = []; var sc_exits: CgExit[>..] = [];
    var sc_results: i64[>..] = []; var sc_destinations: i64[>..] = []; var sc_work: i64[>..] = []; var sc_raw_slots: i64[>..] = [];
    var sc_sequences: CgSequence[>..] = []; var sc_constructions: CgConstruction[>..] = [];
    var sc_construction_destinations: CgDestination[>..] = []; var sc_receiving: CgReceiving[>..] = [];
    var sc_defers: i64[>..] = []; var sc_abandons: CgAbandon[>..] = []; var sc_hoists: CgHoist[>..] = [];
    var sc_defer_stack: u8[>..] = []; var sc_lazy_frame_offs: i64[>..] = [];
    var rw_locals: WbLocal[>..] = []; var rw_loop_end: i32[>..] = [];
    var rw_frames: WbFrame[>..] = []; var rw_undo: i32[>..] = []; var rw_covers: i32[>..] = []; var rw_active_loops: i32[>..] = [];
    var rw_head: i32[>..] = []; var rw_kinds: i64[>..] = []; var rw_ends: i32[>..] = [];
    var scratch = CgEmitScratch {
        events: sc_events, code: sc_code, body: sc_body, locals: sc_locals, addresses: sc_addresses,
        labels: sc_labels, exits: sc_exits, results: sc_results, destinations: sc_destinations,
        work: sc_work, raw_slots: sc_raw_slots, sequences: sc_sequences,
        constructions: sc_constructions, construction_destinations: sc_construction_destinations,
        receiving: sc_receiving, defers: sc_defers, abandons: sc_abandons, hoists: sc_hoists,
        defer_stack: sc_defer_stack, lazy_frame_offs: sc_lazy_frame_offs,
        reuse: WbReuseScratch {
            locals: rw_locals, loop_end: rw_loop_end, frames: rw_frames, undo: rw_undo, covers: rw_covers,
            active_loops: rw_active_loops, head: rw_head, kinds: rw_kinds, ends: rw_ends,
        },
    };
    var c_res: WasmBodyResult[>..] = []; var c_body: u8[>..] = []; var c_calls: RegionCall[>..] = [];
    var c_reqs: CgDeferredReq[>..] = []; var c_pay: u8[>..] = []; var c_fix: CgFixup[>..] = [];
    var b_tasks: i64[>..] = []; var b_extras: NodeExtra[>..] = []; var b_ints: i32[>..] = [];
    var halted = false;
    while cg_cs_worker_step(p, m, h, opt_facts[..], var_elems[..], w_states, slots, scratch,
                            c_res, c_body, c_calls, c_reqs, c_pay, c_fix, b_tasks, b_extras, b_ints, halted) {}
}

fn cg_cs_pack_and_send_batch(p: const Program&, m: const CgModule&,
                             stub_remap: i32[>..]&, src_info: const i64[:],
                             b_nodes: Node[>..]&, b_reg: u8[>..]&, b_src_old: i32[>..]&, b_old_ids: i32[>..]&,
                             b_extras: NodeExtra[>..]&, b_tokens: Token[>..]&, b_text: u8[>..]&, b_sites: InlineSite[>..]&,
                             b_snext: i32[>..]&, b_has_break: i32[>..]&, b_ints: i32[>..]&,
                             stub_len: i64, stub_tok_len: i64, stub_text_len: i64, site_min_node: i64,
                             b_start: i64, b_end: i64, run_bounds: bool) -> bool {
    var msg = CgCsBatch { stop: b_start < 0, b_start: b_start, b_end: b_end };
    if b_start >= 0 {
        var fn_bodies: i32[>..] = [];
        var dst_len: i64 = 0;
        let nodes: const Node[:] = p.nodes[..];
        let tokens: const Token[:] = p.tokens[..];
        let text: const u8[:] = p.text[..];
        let reg_memo: const u8[:] = m.region_memo[..];
        let opt_states: const u8[:] = opt_deferred_states[..];
        while true {
            b_extras.clear(); b_tokens.clear(); b_text.clear(); b_sites.clear(); b_snext.clear(); b_has_break.clear();
            fn_bodies.clear();
            dst_len = 0; var old_len: i64 = 0; var overflow = false;
            let sr: i32[:] = stub_remap[..];
            let dn: Node[:] = b_nodes[..]; let dr: u8[:] = b_reg[..];
            let dso: i32[:] = b_src_old[..]; let doi: i32[:] = b_old_ids[..];
            for idx in b_start..b_end {
                let fnode = m.functions[idx].node;
                let orig_right = nodes[fnode].right as i64;
                let new_right = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi,
                                               dst_len, old_len, overflow, stub_len, false, orig_right, false);
                if overflow { break; }
                var bflags: i32 = 0;
                if run_bounds && fnode < opt_states.len {
                    let st = opt_states[fnode];
                    if (st & OPT_HAS_INDEX) != 0 { bflags |= 1; }
                    if (st & OPT_HAS_BREAK) != 0 { bflags |= 2; }
                }
                fn_bodies.push(new_right);
                fn_bodies.push(bflags);
            }
            if !overflow {
                cg_cs_bfs_drain(p, nodes, tokens, text, sr, src_info, reg_memo, opt_states, dn, dr, dso, doi,
                                b_extras, b_tokens, b_text, b_sites, b_snext, b_has_break,
                                stub_len, stub_tok_len, stub_text_len, site_min_node, false, run_bounds,
                                dst_len, old_len, overflow);
            }
            for oi in 0..old_len { sr[doi[oi] as i64] = -1; }
            if !overflow { break; }
            let ncap = b_nodes.len * 2;
            b_nodes.resize(ncap, Node {}); b_reg.resize(ncap, 0); b_src_old.resize(ncap, 0); b_old_ids.resize(ncap, 0);
        }
        b_ints.clear();
        b_ints.append(b_snext);
        b_ints.append(b_has_break);
        b_ints.append(fn_bodies);
        msg.n_snext = b_snext.len; msg.n_brk = b_has_break.len;
        cg_pack_raw(msg.data, bytes_of(b_nodes[..dst_len])); msg.e_nodes = msg.data.len;
        msg.data.append(b_reg[..dst_len]); msg.e_reg = msg.data.len;
        cg_pack_raw(msg.data, bytes_of(b_extras)); msg.e_ex = msg.data.len;
        cg_pack_raw(msg.data, bytes_of(b_tokens)); msg.e_tok = msg.data.len;
        msg.data.append(b_text); msg.e_text = msg.data.len;
        cg_pack_raw(msg.data, bytes_of(b_sites)); msg.e_sites = msg.data.len;
        cg_pack_raw(msg.data, bytes_of(b_ints));
    }
    return qput(msg);
}

// Scoped helper: builds compact declaration stubs (~2.7 MB) and compact stub_text (~20 KB),
// spawning n_workers work-stealing instances of cg_cs_worker sharing the MPMC batch/chunk queues.
fn cg_cs_build_and_spawn(p: Program&, m: const CgModule&, run_bounds: bool, n_workers: i64,
                         stub_remap: i32[>..]&, src_info: i64[>..]&, tids: i64[>..]&,
                         out_stub_len: i64&, out_stub_tok_len: i64&, out_stub_text_len: i64&) {
    var src_max_line: i32[>..] = []; src_max_line.resize(p.sources.len, 0);
    var max_src_tok: i64 = 0;
    for s in 0..p.sources.len {
        let te = p.sources[s].token_end;
        if te > p.sources[s].token_start && te <= p.tokens.len {
            let ln = p.tokens[te - 1].line;
            if ln > src_max_line[s] { src_max_line[s] = min(ln, 65536 as i32); }
        }
        if te > max_src_tok { max_src_tok = te; }
    }
    var ti = max_src_tok;
    while ti < p.tokens.len {
        let t: const Token& = p.tokens[ti];
        let s = t.source as i64;
        if s >= 0 && s < src_max_line.len && t.line > src_max_line[s] && t.line <= 65536 {
            src_max_line[s] = t.line;
        }
        ti += 1;
    }
    src_info.resize(p.sources.len, 0);
    var total_lines: i64 = 0;
    for s in 0..p.sources.len {
        let ml = src_max_line[s] as i64;
        let lib_bit: i64 = if p.sources[s].library { 2147483648 } else { 0 };
        src_info[s] = (total_lines << 32) | lib_bit | ml;
        total_lines += ml + 1;
    }

    var stub_nodes: Node[>..] = []; var stub_reg: u8[>..] = []; var stub_extras: NodeExtra[>..] = [];
    var stub_tokens: Token[>..] = []; var stub_text: u8[>..] = []; var stub_sites: InlineSite[>..] = [];
    var stub_snext: i32[>..] = []; var stub_has_break: i32[>..] = [];
    var stub_src_old: i32[>..] = []; var stub_old_ids: i32[>..] = [];
    stub_nodes.resize(49152, Node {}); stub_reg.resize(49152, 0);
    stub_src_old.resize(49152, 0); stub_old_ids.resize(49152, 0);
    var sd_len: i64 = 0; var so_len: i64 = 0;
    let nodes: const Node[:] = p.nodes[..];
    let tokens: const Token[:] = p.tokens[..];
    let text: const u8[:] = p.text[..];
    let reg_memo: const u8[:] = m.region_memo[..];
    let opt_states: const u8[:] = opt_deferred_states[..];
    let si: const i64[:] = src_info[..];
    while true {
        stub_extras.clear(); stub_tokens.clear(); stub_text.clear(); stub_sites.clear(); stub_snext.clear(); stub_has_break.clear();
        sd_len = 0; so_len = 0; var overflow = false;
        let sr: i32[:] = stub_remap[..];
        let dn: Node[:] = stub_nodes[..]; let dr: u8[:] = stub_reg[..];
        let dso: i32[:] = stub_src_old[..]; let doi: i32[:] = stub_old_ids[..];
        for t in p.types {
            if t.declaration >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, t.declaration, false); }
            if !overflow && t.first >= 0 { let _ = cg_cs_enq_list(nodes, sr, reg_memo, dn, dr, dso, doi, stub_snext, sd_len, so_len, overflow, 0, true, t.first, false); }
            if !overflow && t.arguments >= 0 { let _ = cg_cs_enq_list(nodes, sr, reg_memo, dn, dr, dso, doi, stub_snext, sd_len, so_len, overflow, 0, true, t.arguments, false); }
            if !overflow && t.tail >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, t.tail, false); }
            if overflow { break; }
        }
        if !overflow {
            for s in p.symbols {
                if s.owner < 0 || (s.flags & (S_FUNCTION | S_TYPE | S_GLOBAL | S_PARAMETER)) != 0 {
                    if s.node >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, s.node, false); }
                }
                if !overflow && s.component >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, s.component, false); }
                if overflow { break; }
            }
        }
        if !overflow {
            for item in m.functions {
                if item.node >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, item.node, false); }
                if overflow { break; }
            }
        }
        if !overflow && p.entry >= 0 { let _ = cg_cs_enq_cold(nodes, sr, reg_memo, dn, dr, dso, doi, sd_len, so_len, overflow, 0, true, p.entry, false); }
        if !overflow {
            cg_cs_bfs_drain(p, nodes, tokens, text, sr, si, reg_memo, opt_states, dn, dr, dso, doi,
                            stub_extras, stub_tokens, stub_text, stub_sites, stub_snext, stub_has_break,
                            0, total_lines, 0, 4611686018427387903, true, run_bounds,
                            sd_len, so_len, overflow);
        }
        if !overflow { break; }
        for oi in 0..so_len { sr[doi[oi] as i64] = -1; }
        let ncap = stub_nodes.len * 2;
        stub_nodes.resize(ncap, Node {}); stub_reg.resize(ncap, 0);
        stub_src_old.resize(ncap, 0); stub_old_ids.resize(ncap, 0);
    }
    stub_nodes.resize(sd_len, Node {});
    stub_reg.resize(sd_len, 0);
    stub_old_ids.resize(so_len, 0);

    // 6 sentinel nodes appended after stub_old_ids.len for unmapped local symbols
    // and string-literal variable initializers (for cg_append_literal).
    let dummy_str_idx = so_len + 4;
    stub_nodes.push(Node { kind: N_VARIABLE }); stub_reg.push(0);
    stub_nodes.push(Node { kind: N_BINDING }); stub_reg.push(0);
    stub_nodes.push(Node { kind: N_PARAM }); stub_reg.push(0);
    stub_nodes.push(Node { kind: N_VARIABLE, flags: F_DIVERGES }); stub_reg.push(0);
    stub_nodes.push(Node { kind: N_STRING }); stub_reg.push(0);
    stub_nodes.push(Node { kind: N_VARIABLE, right: dummy_str_idx as i32 }); stub_reg.push(0);
    for oi in 0..so_len {
        let old_id = stub_old_ids[oi] as i64;
        if nodes[old_id].kind == N_VARIABLE && stub_nodes[oi].right < 0 && nodes[old_id].right >= 0 && cg_append_literal(p, nodes[old_id].right) {
            stub_nodes[oi].right = dummy_str_idx as i32;
        }
    }

    // Compact 1-byte per symbol sentinel classification (105 KB vs 11.8 MB w_symbols copy!).
    var sym_dummy: u8[>..] = []; sym_dummy.resize(p.symbols.len, 0);
    for i in 0..p.symbols.len {
        let s: const Symbol& = p.symbols[i];
        let sn = s.node;
        if sn >= 0 && sn < stub_remap.len && stub_remap[sn] < 0 {
            if s.type_id >= 0 && cg_slot_size(p, s.type_id) <= 0 && cg_decl_diverges(p, sn) {
                sym_dummy[i] = 4;
            } else {
                let k = nodes[sn].kind;
                if k == N_VARIABLE {
                    if nodes[sn].right >= 0 && cg_append_literal(p, nodes[sn].right) { sym_dummy[i] = 6; }
                    else { sym_dummy[i] = 1; }
                }
                else if k == N_BINDING { sym_dummy[i] = 2; }
                else if k == N_PARAM { sym_dummy[i] = 3; }
                else { sym_dummy[i] = 5; }
            }
        }
    }
    var m_i64: i64[>..] = [];
    for old_fn in 0..m.capture_row_by_node.len {
        let row = m.capture_row_by_node[old_fn];
        if row >= 0 && old_fn < stub_remap.len && stub_remap[old_fn] >= 0 {
            m_i64.push(stub_remap[old_fn] as i64);
            m_i64.push(row);
        }
    }
    let n_crn = m_i64.len;
    m_i64.append(m.thread_workers);
    let n_old = stub_old_ids.len;
    let n_src = src_max_line.len;
    stub_old_ids.append(src_max_line);
    stub_old_ids.append(stub_has_break);

    out_stub_len = stub_nodes.len;
    out_stub_tok_len = total_lines + stub_tokens.len;
    out_stub_text_len = stub_text.len;

    let init_h = CgCsModHdr {
        run_bounds: run_bounds,
        stub_len: out_stub_len, stub_tok_len: out_stub_tok_len, stub_text_len: out_stub_text_len, stub_ex_len: stub_extras.len,
        n_old: n_old, n_src: n_src, n_crn: n_crn,
        entry: if p.entry >= 0 && p.entry < stub_remap.len { stub_remap[p.entry] as i64 } else { -1 },
        first_decl_source: p.first_decl_source, node_extra_neg: p.node_extra_neg,
        optimization: p.optimization, pointer_bytes: p.pointer_bytes, control_bytes: p.control_bytes, control_align: p.control_align,
        initial_pages: p.initial_pages, maximum_pages: p.maximum_pages, expansion_limit: p.expansion_limit, stack_reserve: p.stack_reserve,
        wide: p.wide, debug: p.debug, library: p.library, unwinding: p.unwinding,
        wasm_outline: p.wasm_outline, worker_arrays: p.worker_arrays, region_stats: p.region_stats, bundled_host: p.bundled_host,
        wasm_sparse_stacks: p.wasm_sparse_stacks, wasm_stack_reserve: p.wasm_stack_reserve,
        start_binding: m.start_binding, start_binding_count: m.start_binding_count, ref_cast_scan: m.ref_cast_scan,
        next_data: m.next_data, stack_limit: m.stack_limit, thunk_count: m.thunk_count, late_base: m.late_base,
        region_count: m.region_count, global_region_count: m.global_region_count,
        regions_enabled: m.regions_enabled, nonlocal_returns: m.nonlocal_returns, ordinary_owners: m.ordinary_owners,
        safe_refs: m.safe_refs, omit_publications: m.omit_publications,
        region_table_address: m.region_table_address, region_meta_address: m.region_meta_address, host_reserve: m.host_reserve, host_reserve_type: m.host_reserve_type,
        start: m.start, allocator: m.allocator, float_wrap: m.float_wrap, resolver: m.resolver, forward_helper: m.forward_helper,
        copy_both_helper: m.copy_both_helper, copy_src_helper: m.copy_src_helper, copy_dst_helper: m.copy_dst_helper, resolve_slice_helper: m.resolve_slice_helper,
        header_helper: m.header_helper, prefix_helper: m.prefix_helper, pool_global: m.pool_global,
        span_scratch: m.span_scratch, pool_state_fn: m.pool_state_fn,
        spans_newnode: m.spans_newnode, spans_fix: m.spans_fix, spans_delete: m.spans_delete, spans_insert: m.spans_insert,
        spans_near: m.spans_near, spans_release: m.spans_release, spans_alloc: m.spans_alloc, spans_free: m.spans_free, spans_regrow: m.spans_regrow,
        spc_nodes_type: m.spc_nodes_type, spc_push: m.spc_push, spc_newnode: m.spc_newnode, spc_fix: m.spc_fix,
        spc_delete: m.spc_delete, spc_insert: m.spc_insert, spc_near: m.spc_near, spc_release: m.spc_release,
        spc_place: m.spc_place, spc_free: m.spc_free, spc_regrow: m.spc_regrow, spc_trim: m.spc_trim,
        owner_view: m.owner_view, update_length: m.update_length, format_f32: m.format_f32, format_f64: m.format_f64,
        empty_region: m.empty_region, extend_memory: m.extend_memory, append_bytes: m.append_bytes, byte_owner: m.byte_owner, frame_alloc: m.frame_alloc,
        sparse_grow: m.sparse_grow,
        raw_append: m.raw_append, raw_append_type: m.raw_append_type,
        has_threads: m.has_threads,
        imp_thread_spawnv: m.imp_thread_spawnv, imp_thread_array: m.imp_thread_array,
        imp_hw_threads: m.imp_hw_threads, imp_thread_spawn: m.imp_thread_spawn, imp_thread_wait: m.imp_thread_wait,
        imp_qput: m.imp_qput, imp_qget: m.imp_qget, imp_qpoll: m.imp_qpoll, imp_qlimit: m.imp_qlimit,
        packet_alloc: m.packet_alloc, worker_entry: m.worker_entry, worker_region_fn: m.worker_region_fn,
        wasm_multi_memory: p.wasm_multi_memory, wasm_multi_memory_count: p.wasm_multi_memory_count,
        wasm_custom_page_sizes: p.wasm_custom_page_sizes, mm_base: m.mm_base,
        mm_known_banks: cg_mm_known_banks, mm_overflow: cg_mm_overflow,
    };

    var meta: u8[>..] = [];
    let h_arr: CgCsModHdr[1] = [init_h];
    cg_pack_raw(meta, bytes_of(h_arr));
    cg_pack_raw(meta, bytes_of(stub_tokens));
    cg_pack_raw(meta, bytes_of(p.sources));
    cg_pack_raw(meta, bytes_of(stub_extras));
    cg_pack_raw(meta, stub_reg);
    cg_pack_raw(meta, bytes_of(m.captures));
    cg_pack_raw(meta, bytes_of(m.imports));
    cg_pack_raw(meta, bytes_of(m.capture_rows));
    cg_pack_raw(meta, bytes_of(m_i64));
    cg_pack_raw(meta, bytes_of(stub_old_ids));
    cg_pack_raw(meta, sym_dummy);

    if !run_bounds { opt_deferred_clear(); }
    for _wi in 0..n_workers {
        let tid = thread_spawn_contained(cg_cs_worker,
            meta, stub_nodes, p.symbols, p.types, stub_text, m.functions, opt_deferred_facts);
        if tid < 0 { break; }
        tids.push(tid);
    }
}

fn cg_cs_prefetch(p: const Program&, m: const CgModule&, n_workers: i64, prefetch_lim: i64, n_fns: i64, n_blocks: i64,
                  pack_blk: i64&, w_inflight: i64&, pending_cnt: i64, stub_remap: i32[>..]&, src_info: const i64[:],
                  b_nodes: Node[>..]&, b_reg: u8[>..]&, b_src_old: i32[>..]&, b_old_ids: i32[>..]&,
                  b_extras: NodeExtra[>..]&, b_tokens: Token[>..]&, b_text: u8[>..]&, b_sites: InlineSite[>..]&,
                  b_snext: i32[>..]&, b_has_break: i32[>..]&, b_ints: i32[>..]&,
                  stub_len: i64, stub_tok_len: i64, stub_text_len: i64, site_min_node: i64, run_bounds: bool) -> bool {
    while pack_blk < n_blocks && w_inflight + pending_cnt < prefetch_lim {
        if cg_cs_block_owner(pack_blk, n_workers) == 1 {
            let ps = pack_blk * CG_SPLIT_BLOCK;
            let pe = min(n_fns, ps + CG_SPLIT_BLOCK);
            if !cg_cs_pack_and_send_batch(p, m, stub_remap, src_info,
                b_nodes, b_reg, b_src_old, b_old_ids, b_extras, b_tokens, b_text, b_sites, b_snext, b_has_break, b_ints,
                stub_len, stub_tok_len, stub_text_len, site_min_node, ps, pe, run_bounds) { return false; }
            w_inflight += 1;
        }
        pack_blk += 1;
    }
    return true;
}

fn cg_cs_emit_bodies(p: Program&, m: CgModule&, bodies: u8[>..]&, slots: CgSlot[>..]&, emit_scratch: CgEmitScratch&) {
    let n_fns = m.functions.len;
    let want_workers: i64 = if cg_split_budget >= 4 { 4 } else if cg_split_budget >= 1 { cg_split_budget } else { 1 };
    let run_bounds = opt_deferred_active;

    var stub_remap: i32[>..] = []; stub_remap.resize(p.nodes.len, -1);
    var src_info: i64[>..] = [];
    var tids: i64[>..] = [];
    var stub_len: i64 = 0; var stub_tok_len: i64 = 0; var stub_text_len: i64 = 0;
    cg_cs_build_and_spawn(p, m, run_bounds, want_workers, stub_remap, src_info, tids,
                          stub_len, stub_tok_len, stub_text_len);
    let n_workers = tids.len;
    var var_elems: bool[>..] = [];
    if run_bounds { opt_build_variable_elements(p, var_elems); }
    var e0_tasks: i64[>..] = [];
    let body: u8[>..]& = emit_scratch.body;

    var cur: i64 = 0;
    var fallback = n_workers == 0;
    var w_finalized: i64 = 0;

    if !fallback {
        var b_nodes: Node[>..] = []; var b_reg: u8[>..] = []; var b_extras: NodeExtra[>..] = [];
        var b_tokens: Token[>..] = []; var b_text: u8[>..] = []; var b_sites: InlineSite[>..] = [];
        var b_snext: i32[>..] = []; var b_has_break: i32[>..] = []; var b_ints: i32[>..] = [];
        var b_src_old: i32[>..] = []; var b_old_ids: i32[>..] = [];
        b_nodes.resize(12288, Node {}); b_reg.resize(12288, 0);
        b_src_old.resize(12288, 0); b_old_ids.resize(12288, 0);
        let site_min_node: i64 = if p.inline_sites.len > 0 { p.inline_sites[0].first } else { 4611686018427387903 };

        let n_blocks = (n_fns + CG_SPLIT_BLOCK - 1) / CG_SPLIT_BLOCK;
        let prefetch_lim = n_workers * 2;
        var pack_blk: i64 = 0;
        var w_inflight: i64 = 0;
        var pending_hdrs: CgCsPending[>..] = [];
        var pending_data: u8[>..] = [];
        var resolved: i64[>..] = []; var fix_vals: i64[>..] = [];

        if !cg_cs_prefetch(p, m, n_workers, prefetch_lim, n_fns, n_blocks, pack_blk, w_inflight, pending_hdrs.len, stub_remap, src_info[..],
                           b_nodes, b_reg, b_src_old, b_old_ids, b_extras, b_tokens, b_text, b_sites, b_snext, b_has_break, b_ints,
                           stub_len, stub_tok_len, stub_text_len, site_min_node, run_bounds) { fallback = true; }

        for blk in 0..n_blocks {
            if fallback { break; }
            let owner = cg_cs_block_owner(blk, n_workers);
            let b_start = blk * CG_SPLIT_BLOCK;
            let b_end = min(n_fns, b_start + CG_SPLIT_BLOCK);
            if owner == 0 {
                if run_bounds {
                    e0_tasks.clear();
                    for index in b_start..b_end {
                        let fnode = m.functions[index].node;
                        if fnode < opt_deferred_states.len && (opt_deferred_states[fnode] & OPT_HAS_INDEX) != 0 && p.nodes[fnode].right >= 0 {
                            e0_tasks.push(fnode);
                        }
                    }
                    if e0_tasks.len > 0 {
                        opt_prove_tasks_inplace(p, opt_deferred_facts[..], opt_deferred_states[..], var_elems[..], e0_tasks[..]);
                    }
                }
                for index in b_start..b_end {
                    let item = m.functions[index];
                    cg_emit_function(p, m, item.node, index, item.elements, slots, emit_scratch);
                    if m.publication_required || p.diagnostics.len > 0 {
                        cur = index + 1;
                        fallback = true;
                        break;
                    }
                    wb_u(bodies, body.len); wb_raw(bodies, body);
                    cur = index + 1;
                }
            } else {
                let pre_cur = cur;
                let ok = cg_cs_recv_and_replay(p, m, bodies, pending_hdrs, pending_data, w_inflight, resolved, fix_vals, cur, b_end);
                w_finalized += cur - pre_cur;
                if !ok { fallback = true; break; }
                if !cg_cs_prefetch(p, m, n_workers, prefetch_lim, n_fns, n_blocks, pack_blk, w_inflight, pending_hdrs.len, stub_remap, src_info[..],
                                   b_nodes, b_reg, b_src_old, b_old_ids, b_extras, b_tokens, b_text, b_sites, b_snext, b_has_break, b_ints,
                                   stub_len, stub_tok_len, stub_text_len, site_min_node, run_bounds) { fallback = true; break; }
            }
        }

        // Cleanly drain in-flight chunks and shut down Worker-1..K.
        while w_inflight > 0 {
            let _, got = cg_cs_recv_chunk();
            if !got { break; }
            w_inflight -= 1;
        }
        for _wi in 0..tids.len {
            let _ = cg_cs_pack_and_send_batch(p, m, stub_remap, src_info[..],
                b_nodes, b_reg, b_src_old, b_old_ids, b_extras, b_tokens, b_text, b_sites, b_snext, b_has_break, b_ints,
                stub_len, stub_tok_len, stub_text_len, site_min_node, -1, -1, false);
        }
        for tid in tids {
            var werr: u8[>..] = [];
            let _ = thread_wait(tid, werr);
        }
    }

    if fallback && !m.publication_required {
        if run_bounds {
            e0_tasks.clear();
            for index in cur..n_fns {
                let fnode = m.functions[index].node;
                if fnode < opt_deferred_states.len && (opt_deferred_states[fnode] & OPT_HAS_INDEX) != 0 && p.nodes[fnode].right >= 0 {
                    e0_tasks.push(fnode);
                }
            }
            if e0_tasks.len > 0 {
                opt_prove_tasks_inplace(p, opt_deferred_facts[..], opt_deferred_states[..], var_elems[..], e0_tasks[..]);
            }
        }
        for index in cur..n_fns {
            let item = m.functions[index];
            cg_emit_function(p, m, item.node, index, item.elements, slots, emit_scratch);
            if m.publication_required { break; }
            wb_u(bodies, body.len); wb_raw(bodies, body);
        }
        cur = n_fns;
    }
    if !m.publication_required { opt_deferred_clear(); }
    if !m.publication_required && !fallback {
        assert(cur == n_fns);
        cg_finalized = w_finalized;
    }
}
