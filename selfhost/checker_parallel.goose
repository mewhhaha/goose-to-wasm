import model;
import parser;
import checker;
import checker_lifetimes;
import checker_operations;
import parallel;
import watch;
import os;

// Deterministic parallel body typechecking (Pillar 3).
//
// In Batch 3A, par_run_wave executes the exact canonical wave algorithm with W = 1
// through worker-local slabs and deterministic canonical merge/rebase.
// Batch 3B swaps only the inner wave execution to SPMD across W = p.jobs threads.

let PAR_MIN_CANDIDATES: i64 = 32;
let PAR_MAX_WAVES: i64 = 5;

let PAR_FN_SUMMARY: u8 = 1;
let PAR_FN_MAY_DIVERGE: u8 = 2;
let PAR_FN_MAY_NONLOCAL: u8 = 4;

let PAR_STATUS_NONE: i32 = 0;
let PAR_STATUS_OK: i32 = 1;
let PAR_STATUS_BAIL_DEMAND: i32 = 2;
let PAR_STATUS_BAIL_SERIAL: i32 = 3;

struct ParFnResult {
    fn_node: i32 = -1,
    status: i32 = 0,
    n0: i32 = 0, n1: i32 = 0,
    s0: i32 = 0, s1: i32 = 0,
    t0: i32 = 0, t1: i32 = 0,
    e0: i32 = 0, e1: i32 = 0,
    k0: i32 = 0, k1: i32 = 0,
    b0: i32 = 0, b1: i32 = 0,
    sc0: i32 = 0, sc1: i32 = 0,
    snap_start: i32 = 0, snap_count: i32 = 0,
    called_start: i32 = 0, called_count: i32 = 0,
    guse_start: i32 = 0, guse_count: i32 = 0,
    init_start: i32 = 0, init_count: i32 = 0,
    breq_start: i32 = 0, breq_count: i32 = 0,
    creq_start: i32 = 0, creq_count: i32 = 0,
    sreq_start: i32 = 0, sreq_count: i32 = 0,
    dem_start: i32 = 0, dem_count: i32 = 0,
    def_start: i32 = 0, def_count: i32 = 0,
    dmen_start: i32 = 0, dmen_count: i32 = 0,
    diag_start: i32 = 0, diag_count: i32 = 0,
    warn_start: i32 = 0, warn_count: i32 = 0,
    tcol_start: i32 = 0, tcol_count: i32 = 0,
    ret_type: i32 = -1,
    ret_changed: bool = false,
    exp_delta: i32 = 0,
}

struct ParDiagRecord {
    source: i32 = 0, start: i32 = 0, end: i32 = 0,
    msg_start: i32 = 0, msg_len: i32 = 0, severity: i32 = 1,
}

struct ParHeldSnap {
    fn_node: i32 = -1,
    node_start: i32 = 0, node_count: i32 = 0,
    param_start: i32 = 0, param_count: i32 = 0,
    diag_start: i32 = 0, diag_count: i32 = 0,
    warn_start: i32 = 0, warn_count: i32 = 0,
}

root struct ParWorkerOut {
    worker_id: i64 = 0,
    has_checked_checkfree: bool = false,
    saw_inline_checkfree: bool = false,
    results: ParFnResult[>..] = [],
    scopes: CheckScope[>..] = [],
    snap_ids: i32[>..] = [],
    snap_orig_scopes: i32[>..] = [],
    snap_nodes: Node[>..] = [],
    snap_extra_direct: i32[>..] = [],
    called_fns: i32[>..] = [],
    glob_uses: ParGlobUse[>..] = [],
    init_checks: ParInitCheck[>..] = [],
    builtin_reqs: ParBuiltinReq[>..] = [],
    comp_reqs: ParCompReq[>..] = [],
    spec_reqs: ParSpecReq[>..] = [],
    spec_bindings: TypeBinding[>..] = [],
    demands: ParDemand[>..] = [],
    demand_types: i64[>..] = [],
    demand_params: i64[>..] = [],
    demand_lits: bool[>..] = [],
    demand_type_pool: Type[>..] = [],
    defers: i32[>..] = [],
    defer_mentions: i32[>..] = [],
    diags: ParDiagRecord[>..] = [],
    warns: ParDiagRecord[>..] = [],
    msgs: u8[>..] = [],
    token_columns: TokenColumn[>..] = [],
}

struct ParWaveCtx {
    text: u8[>..]&, sources: Source[>..]&, tokens: Token[>..]&,
    nodes: Node[>..]&, types: Type[>..]&,
    node_extra_slots: i32[>..]&, node_extra_direct: i32[>..]&, node_extras: NodeExtra[>..]&,
    symbols: Symbol[>..]&, type_properties: i8[>..]&, builtin_symbols: i64[>..]&,
    type_buckets: TypeBucket[>..]&, type_links: TypeLink[>..]&,
    type_holds: i64[>..]&, enum_fixed_cache: i8[>..]&,
    inline_sites: InlineSite[>..]&, region_profile: i64[>..]&,
    cache_probes: CacheProbe[>..]&, cache_probe_text: u8[>..]&,
    node_extra_neg: i64 = 0, type_indexed: i64 = 0,
    entry: i64 = -1, first_decl_source: i64 = -1,
    initial_pages: i64 = 16, maximum_pages: i64 = 256,
    optimization: i64 = 0, jobs: i64 = 1, debug: bool = false,
    pointer_bytes: i64 = 4, wide: bool = false, control_bytes: i64 = 24, control_align: i64 = 4,
    library: bool = false, c_host: bool = false, shared: bool = false, separate_runtime: bool = false,
    check_only: bool = false, reachable_program: bool = false, dump_ir: bool = false,
    expansion_limit: i64 = 100000, stack_reserve: i64 = 0,
    region_stats: bool = false, bundled_host: bool = false, record_cache_deps: bool = false,
    base_c: const Checker&,
    wave_fns: const i32[:],
    keep_full_snap: bool = false,
    base_nodes: i64 = 0,
    base_syms: i64 = 0,
    base_types: i64 = 0,
    base_extras: i64 = 0,
    base_toks: i64 = 0,
    base_text: i64 = 0,
    base_scopes: i64 = 0,
    node_slab: i64 = 0,
    sym_slab: i64 = 0,
    type_slab: i64 = 0,
    extra_slab: i64 = 0,
    tok_slab: i64 = 0,
    text_slab: i64 = 0,
}

// ---------------------------------------------------------------------------
// Phase 0 helpers: syntactic classification, guaranteed void, divergence, reachability
// ---------------------------------------------------------------------------

fn par_is_guaranteed_void_body(p: Program&, body: i64) -> bool {
    if body < 0 { return true; }
    if !check_obvious_void_body(p, body) { return false; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next); }
        if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT { continue; }
        if n.kind == N_RETURN && n.first >= 0 { return false; }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
    return true;
}

fn par_body_has_nonlocal_return(p: const Program&, body: i64) -> bool {
    if body < 0 { return false; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next); }
        if n.kind == N_IMPORT { continue; }
        if n.kind == N_RETURN && n.left >= 0 { return true; }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
    return false;
}

fn par_body_has_direct_return(p: const Program&, body: i64) -> bool {
    if body < 0 { return false; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next); }
        if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT { continue; }
        if n.kind == N_RETURN && n.left < 0 { return true; }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
    return false;
}

fn par_key_in_set(keys: const i64[:], key: i64) -> bool {
    for k in keys { if k == key { return true; } }
    return false;
}

// Single-pass syntactic summary scan of a function body (avoids 4 separate AST walks in Phase 0).
fn par_scan_body_props(p: Program&, body: i64,
                       has_val_ret: bool&, has_direct_ret: bool&,
                       has_nonloc_ret: bool&, has_diverge_cand: bool&) {
    has_val_ret = false; has_direct_ret = false; has_nonloc_ret = false; has_diverge_cand = false;
    if body < 0 { return; }
    if !check_obvious_void_body(p, body) { has_val_ret = true; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next as i64); }
        let k = n.kind as i64;
        if k == N_IMPORT { continue; }
        if k == N_RETURN {
            if n.left >= 0 { has_nonloc_ret = true; }
            else {
                has_direct_ret = true;
                if n.first >= 0 { has_val_ret = true; }
            }
        }
        if k == N_FUNCTION || k == N_FUNCTION_VALUE {
            // Only need to detect nonlocal returns inside nested functions.
            if n.right >= 0 && par_body_has_nonlocal_return(p, n.right as i64) { has_nonloc_ret = true; }
            continue;
        }
        if k == N_LOOP || k == N_CONST_IF || k == N_CONST_FOR { has_diverge_cand = true; }
        else if k == N_CALL && n.left >= 0 && p.nodes[n.left].kind == (N_NAME as i32) {
            let tok = p.nodes[n.left].token as i64;
            if token_is(p, tok, "abort") || token_is(p, tok, "exit") { has_diverge_cand = true; }
        }
        if n.first >= 0 { work.push(n.first as i64); }
        if n.left >= 0 { work.push(n.left as i64); }
        if n.right >= 0 { work.push(n.right as i64); }
        if n.third >= 0 { work.push(n.third as i64); }
    }
}

fn par_loop_has_break(p: const Program&, loop_node: i64) -> bool {
    let body = p.nodes[loop_node].right as i64;
    if body < 0 { return false; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next as i64); }
        let k = n.kind as i64;
        if k == N_FUNCTION || k == N_FUNCTION_VALUE || k == N_IMPORT { continue; }
        if k == N_BREAK { return true; }
        if k == N_LOOP || k == N_WHILE || k == N_FOR { continue; }
        if n.first >= 0 { work.push(n.first as i64); }
        if n.left >= 0 { work.push(n.left as i64); }
        if n.right >= 0 { work.push(n.right as i64); }
        if n.third >= 0 { work.push(n.third as i64); }
    }
    return false;
}

recursive fn par_stmt_may_diverge(p: const Program&, node: i64, div_keys: const i64[:], depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == (N_CONST_IF as i32) || n.kind == (N_CONST_FOR as i32) { return true; }
    if n.kind == (N_LOOP as i32) { return !par_loop_has_break(p, node); }
    if n.kind == (N_EXPR_STMT as i32) { return par_stmt_may_diverge(p, n.left as i64, div_keys, depth + 1); }
    if n.kind == (N_CALL as i32) {
        let callee = n.left as i64;
        if callee >= 0 && p.nodes[callee].kind == (N_NAME as i32) {
            let tok = p.nodes[callee].token as i64;
            if token_is(p, tok, "abort") || token_is(p, tok, "exit") { return true; }
            if div_keys.len > 0 && par_key_in_set(div_keys, token_ident_key_ro(p, tok)) { return true; }
        }
        return false;
    }
    if n.kind == (N_BLOCK as i32) {
        var ch = n.first as i64;
        while ch >= 0 {
            if par_stmt_may_diverge(p, ch, div_keys, depth + 1) { return true; }
            ch = p.nodes[ch].next as i64;
        }
        return false;
    }
    if n.kind == (N_IF as i32) {
        if n.third < 0 { return false; }
        return par_stmt_may_diverge(p, n.right as i64, div_keys, depth + 1) && par_stmt_may_diverge(p, n.third as i64, div_keys, depth + 1);
    }
    if n.kind == (N_MATCH as i32) {
        var arm = n.first as i64;
        if arm < 0 { return false; }
        while arm >= 0 {
            if !par_stmt_may_diverge(p, p.nodes[arm].right as i64, div_keys, depth + 1) { return false; }
            arm = p.nodes[arm].next as i64;
        }
        return true;
    }
    return false;
}

inline fn token_ident_key_ro(p: const Program&, token: i64) -> i64 {
    if token < 0 || token >= p.tokens.len { return 2166136261 & 0x7fffffff; }
    let t: const Token& = p.tokens[token];
    if t.kind == T_IDENT && t.text_start > 0 { return -(t.text_start as i64); }
    var hash: u32 = 2166136261;
    for i in t.start..t.end { hash = (hash ^ (p.text[i] as u32)) * 16777619; }
    return (hash as i64) & 0x7fffffff;
}

fn par_body_mentions_key(p: const Program&, body: i64, keys: const i64[:]) -> bool {
    if body < 0 || keys.len == 0 { return false; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next); }
        if n.kind == N_IMPORT { continue; }
        if (n.kind == N_NAME || n.kind == N_MEMBER) && par_key_in_set(keys, token_ident_key_ro(p, n.token)) { return true; }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
    return false;
}

fn par_prewarm_caches(p: Program&, c: Checker&, from_type: i64) {
    type_index_sync(p);
    let tend = p.types.len;
    if p.type_properties.len < tend * 8 { p.type_properties.resize(tend * 8, 0); }
    var start = from_type;
    if start < 12 { start = 12; }
    for tid in start..tend {
        for prop in 0..7 {
            let key = tid * 8 + prop;
            if p.type_properties[key] == 0 {
                check_type_property(p, tid, prop);
            }
        }
    }
    for tid in start..tend {
        let t: const Type& = p.types[tid];
        if t.kind == TY_ENUM && t.declaration >= 0 && (p.nodes[t.declaration].flags & F_CHECKED) != 0 {
            let reason = check_enum_fixed_reason(p, tid);
            if (t.flags & F_VARIABLE_MODE) != 0 || reason != 0 {
                check_variable_enum_type(p, c, tid);
            }
        }
    }
    type_index_sync(p);
    // Warm any variable-mode enum types created above.
    let tend2 = p.types.len;
    if tend2 > tend {
        if p.type_properties.len < tend2 * 8 { p.type_properties.resize(tend2 * 8, 0); }
        for tid in tend..tend2 {
            for prop in 0..7 {
                if p.type_properties[tid * 8 + prop] == 0 { check_type_property(p, tid, prop); }
            }
        }
    }
}

// Fast open-addressed hash table from token_ident_key -> head index in parallel fn list.
root struct ParNameMap {
    keys: i64[>..] = [],
    heads: i32[>..] = [],
    next_fn: i32[>..] = [],
    fn_nodes: i32[>..] = [],
    mask: i64 = 0,
}

fn par_namemap_build(p: const Program&, top_fns: const i32[:], out: ParNameMap&) {
    var cap: i64 = 64;
    while cap < top_fns.len * 3 { cap <<= 1; }
    out.keys.clear(); out.keys.resize(cap, 0);
    out.heads.clear(); out.heads.resize(cap, -1);
    out.next_fn.clear(); out.fn_nodes.clear();
    out.mask = cap - 1;
    for fn32 in top_fns {
        let fnode = fn32 as i64;
        var key = token_ident_key_ro(p, p.nodes[fnode].token);
        if key == 0 { key = 1; }
        var slot = ((((key as! u64) * 11400714819323198485) >> 32) as i64) & out.mask;
        while out.heads[slot] >= 0 && out.keys[slot] != key { slot = (slot + 1) & out.mask; }
        let entry = out.fn_nodes.len as i32;
        out.fn_nodes.push(fn32);
        out.next_fn.push(out.heads[slot]);
        out.keys[slot] = key;
        out.heads[slot] = entry;
    }
}

fn par_namemap_head(m: const ParNameMap&, key_in: i64) -> i32 {
    if m.heads.len == 0 { return -1; }
    var key = key_in; if key == 0 { key = 1; }
    var slot = ((((key as! u64) * 11400714819323198485) >> 32) as i64) & m.mask;
    while m.heads[slot] >= 0 {
        if m.keys[slot] == key { return m.heads[slot]; }
        slot = (slot + 1) & m.mask;
    }
    return -1;
}

fn par_syntactic_scan_refs(p: const Program&, root: i64, follow_root_next: bool, nm: const ParNameMap&,
                           syn_reach: bool[>..]&, queue: i32[>..]&) {
    if root < 0 { return; }
    var work: i64[>..] = [root];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if (id != root || follow_root_next) && n.next >= 0 { work.push(n.next); }
        if n.kind == N_IMPORT { continue; }
        if n.kind == N_NAME || n.kind == N_MEMBER {
            let key = token_ident_key_ro(p, n.token);
            var at = par_namemap_head(nm, key);
            while at >= 0 {
                let target = nm.fn_nodes[at] as i64;
                if target < syn_reach.len && !syn_reach[target] {
                    syn_reach[target] = true;
                    queue.push(target as i32);
                }
                at = nm.next_fn[at];
            }
        }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
}

// ---------------------------------------------------------------------------
// Worker-local snapshot, restore, reset, and execution
// ---------------------------------------------------------------------------

fn par_collect_fn_snap(p: const Program&, fn_node: i64, base_nodes: i64,
                       ids: i32[>..]&, orig_nodes: Node[>..]&, orig_direct: i32[>..]&,
                       param_syms: i32[>..]&, param_flags: i64[>..]&) {
    ids.clear(); orig_nodes.clear(); orig_direct.clear();
    param_syms.clear(); param_flags.clear();
    let fn_n: const Node& = p.nodes[fn_node];
    ids.push(fn_node as i32);
    orig_nodes.push(fn_n);
    orig_direct.push(if fn_node < p.node_extra_direct.len { p.node_extra_direct[fn_node] } else { 0 });

    var work: i64[>..] = [];
    var pm = fn_n.first as i64;
    while pm >= 0 {
        if pm < base_nodes {
            let pn: const Node& = p.nodes[pm];
            ids.push(pm as i32); orig_nodes.push(pn);
            orig_direct.push(if pm < p.node_extra_direct.len { p.node_extra_direct[pm] } else { 0 });
            if pn.symbol >= 0 {
                param_syms.push(pn.symbol);
                param_flags.push(p.symbols[pn.symbol].flags);
            }
        }
        pm = p.nodes[pm].next as i64;
    }
    var rt = fn_n.left as i64;
    while rt >= 0 {
        if rt < base_nodes {
            let rn: const Node& = p.nodes[rt];
            ids.push(rt as i32); orig_nodes.push(rn);
            orig_direct.push(if rt < p.node_extra_direct.len { p.node_extra_direct[rt] } else { 0 });
        }
        rt = p.nodes[rt].next as i64;
    }
    if fn_n.right >= 0 && (fn_n.right as i64) < base_nodes {
        work.push(fn_n.right as i64);
    }
    while work.len > 0 {
        let id = work.pop();
        if id < 0 || id >= base_nodes { continue; }
        let nd: const Node& = p.nodes[id];
        ids.push(id as i32); orig_nodes.push(nd);
        orig_direct.push(if id < p.node_extra_direct.len { p.node_extra_direct[id] } else { 0 });
        if id != (fn_n.right as i64) && nd.next >= 0 && (nd.next as i64) < base_nodes { work.push(nd.next as i64); }
        if nd.kind == N_IMPORT { continue; }
        if nd.first >= 0 && (nd.first as i64) < base_nodes { work.push(nd.first as i64); }
        if nd.left >= 0 && (nd.left as i64) < base_nodes { work.push(nd.left as i64); }
        if nd.right >= 0 && (nd.right as i64) < base_nodes { work.push(nd.right as i64); }
        if nd.third >= 0 && (nd.third as i64) < base_nodes { work.push(nd.third as i64); }
    }
}

fn par_restore_fn_snap(p: Program&, ids: const i32[:], orig_nodes: const Node[:], orig_direct: const i32[:],
                       param_syms: const i32[:], param_flags: const i64[:]) {
    for i in 0..ids.len {
        let id = ids[i] as i64;
        p.nodes[id] = orig_nodes[i];
        p.node_extra_direct[id] = orig_direct[i];
    }
    for i in 0..param_syms.len {
        p.symbols[param_syms[i]].flags = param_flags[i];
    }
}

fn par_init_worker_checker(wc: Checker&, base_c: const Checker&, total_syms: i64) {
    wc.namespace_aliases.append(base_c.namespace_aliases);
    wc.format_scan_end = base_c.format_scan_end;
    wc.has_format_hooks = base_c.has_format_hooks;
    wc.format_symbol_scan = base_c.format_symbol_scan;
    wc.format_symbols.append(base_c.format_symbols);
    wc.scopes.append(base_c.scopes);
    wc.variables.append(base_c.variables);
    wc.variable_lookup.append(base_c.variable_lookup);
    if wc.variable_lookup.len < total_syms { wc.variable_lookup.resize(total_syms, -1); }
    wc.roots.append(base_c.roots);
    wc.root_symbols.append(base_c.root_symbols);
    wc.effects.append(base_c.effects);
    wc.effect_lists.append(base_c.effect_lists);
    wc.effect_table.resize(CHECK_INITIAL_BUCKETS, 0);
    wc.name_table.append(base_c.name_table);
    wc.link_scopes.append(base_c.link_scopes);
    wc.name_hashes.append(base_c.name_hashes);
    wc.name_next.append(base_c.name_next);
    wc.linked.append(base_c.linked);
    if wc.link_scopes.len < total_syms {
        wc.link_scopes.resize(total_syms, -1);
        wc.name_hashes.resize(total_syms, 0);
        wc.name_next.resize(total_syms, -1);
    }
    wc.environments.append(base_c.environments);
    wc.environment_heads.append(base_c.environment_heads);
    wc.outer_exits.append(base_c.outer_exits);
    wc.outer_flows.append(base_c.outer_flows);
    wc.syntax_nodes.append(base_c.syntax_nodes);
    wc.syntax_lookup.append(base_c.syntax_lookup);
    wc.reparse_body_tok.append(base_c.reparse_body_tok);
    wc.reparse_body_node.append(base_c.reparse_body_node);
    wc.reparse_nodes.append(base_c.reparse_nodes);
    wc.reparse_extra_slots.append(base_c.reparse_extra_slots);
    wc.reparse_extra_direct.append(base_c.reparse_extra_direct);
    wc.reparse_extras.append(base_c.reparse_extras);
    wc.return_roots.append(base_c.return_roots);
    wc.return_root_lists.append(base_c.return_root_lists);
    wc.specializations.append(base_c.specializations);
    wc.specialization_rows.append(base_c.specialization_rows);
    wc.spec_hash_table.append(base_c.spec_hash_table);
    wc.bindings.append(base_c.bindings);
    wc.needs.append(base_c.needs);
    wc.operation_functions.append(base_c.operation_functions);
    wc.component_symbols.append(base_c.component_symbols);
    wc.render_cache.append(base_c.render_cache);
    wc.render_hooks.append(base_c.render_hooks);
    wc.parameter_default_contexts.append(base_c.parameter_default_contexts);
    wc.literal_uses.append(base_c.literal_uses);
    wc.integer_work.append(base_c.integer_work);
    wc.flow_clock = base_c.flow_clock + 1;
    wc.expansion_nodes = base_c.expansion_nodes;
    wc.declarations_count = base_c.declarations_count;
    wc.par_fn_summary_flags.append(base_c.par_fn_summary_flags);
}

fn par_worker_run_range(ctx: const ParWaveCtx&, out: ParWorkerOut&, fn_begin: i64, fn_end: i64) {
    let w = out.worker_id;
    let keep_full_snap = ctx.keep_full_snap;
    let base_nodes = ctx.base_nodes;
    let base_syms = ctx.base_syms;
    let base_types = ctx.base_types;
    let base_extras = ctx.base_extras;
    let base_toks = ctx.base_toks;
    let base_text = ctx.base_text;
    let base_scopes = ctx.base_scopes;
    let node_slab = ctx.node_slab;
    let sym_slab = ctx.sym_slab;
    let type_slab = ctx.type_slab;
    let extra_slab = ctx.extra_slab;
    let tok_slab = ctx.tok_slab;
    let text_slab = ctx.text_slab;
    let total_types = ctx.types.len;
    let total_syms = ctx.symbols.len;

    var my_fns: i32[>..] = [];
    for fi in fn_begin..fn_end { my_fns.push(ctx.wave_fns[fi]); }

    var wc = Checker {};
    par_init_worker_checker(wc, ctx.base_c, total_syms);
    wc.par_active = true;

    let base_vars = wc.variables.len;
    var base_var_lit: i64[>..] = []; base_var_lit.resize(base_vars, -1);
    var base_var_nn: i64[>..] = []; base_var_nn.resize(base_vars, -1);
    var base_var_wr: i64[>..] = []; base_var_wr.resize(base_vars, -1);
    for vi in 0..base_vars {
        base_var_lit[vi] = wc.variables[vi].literal_use;
        base_var_nn[vi] = wc.variables[vi].nonnegative_use;
        base_var_wr[vi] = wc.variables[vi].writable_use;
    }

    var w_diags: Diagnostic[>..] = [];
    var w_warns: Diagnostic[>..] = [];
    var w_msgs: u8[>..] = [];
    var w_inst: InstantiationSite[>..] = [];
    var w_scan: i64[>..] = [];
    w_scan.resize(total_types, 0);
    var w_tcols: TokenColumn[>..] = [];
    var w_ident_table: i32[>..] = [];
    var wp = Program {
        text: ctx.text, messages: w_msgs, sources: ctx.sources, tokens: ctx.tokens,
        nodes: ctx.nodes, types: ctx.types,
        node_extra_slots: ctx.node_extra_slots, node_extra_direct: ctx.node_extra_direct, node_extras: ctx.node_extras,
        node_extra_neg: ctx.node_extra_neg, token_columns: w_tcols,
        symbols: ctx.symbols, diagnostics: w_diags, warnings: w_warns,
        type_properties: ctx.type_properties, builtin_symbols: ctx.builtin_symbols,
        type_buckets: ctx.type_buckets, type_links: ctx.type_links, type_indexed: ctx.type_indexed,
        type_scan_marks: w_scan, type_scan_stamp: 0,
        type_holds: ctx.type_holds, enum_fixed_cache: ctx.enum_fixed_cache,
        entry: ctx.entry, first_decl_source: ctx.first_decl_source,
        initial_pages: ctx.initial_pages, maximum_pages: ctx.maximum_pages,
        optimization: ctx.optimization, jobs: ctx.jobs, debug: ctx.debug,
        pointer_bytes: ctx.pointer_bytes, wide: ctx.wide,
        control_bytes: ctx.control_bytes, control_align: ctx.control_align,
        library: ctx.library, c_host: ctx.c_host, shared: ctx.shared,
        separate_runtime: ctx.separate_runtime, check_only: ctx.check_only,
        reachable_program: ctx.reachable_program, dump_ir: ctx.dump_ir,
        expansion_limit: ctx.expansion_limit, stack_reserve: ctx.stack_reserve,
        inline_sites: ctx.inline_sites, instantiation_stack: w_inst, instantiation_depth: 0,
        region_profile: ctx.region_profile, region_stats: ctx.region_stats,
        bundled_host: ctx.bundled_host, ident_table: w_ident_table,
        cache_probes: ctx.cache_probes, cache_probe_text: ctx.cache_probe_text,
        record_cache_deps: ctx.record_cache_deps,
        par_active: true, par_bailed: false,
        par_base_nodes: base_nodes, par_base_syms: base_syms, par_base_types: base_types,
        par_base_extras: base_extras, par_base_toks: base_toks, par_base_text: base_text,
        par_node_base: base_nodes + w * node_slab, par_node_cur: base_nodes + w * node_slab, par_node_end: base_nodes + w * node_slab + node_slab,
        par_sym_base: base_syms + w * sym_slab, par_sym_cur: base_syms + w * sym_slab, par_sym_end: base_syms + w * sym_slab + sym_slab,
        par_type_base: base_types + w * type_slab, par_type_cur: base_types + w * type_slab, par_type_end: base_types + w * type_slab + type_slab,
        par_extra_base: base_extras + w * extra_slab, par_extra_cur: base_extras + w * extra_slab, par_extra_end: base_extras + w * extra_slab + extra_slab,
        par_tok_base: base_toks + w * tok_slab, par_tok_cur: base_toks + w * tok_slab, par_tok_end: base_toks + w * tok_slab + tok_slab,
        par_text_base: base_text + w * text_slab, par_text_cur: base_text + w * text_slab, par_text_end: base_text + w * text_slab + text_slab,
    };

    let base_linked = wc.linked.len;
    let base_nt_len = wc.name_table.len;
    let base_int_work = wc.integer_work.len;
    let base_effects = wc.effects.len;
    let base_rrs = wc.return_roots.len;
    let base_envs = wc.environments.len;
    let base_oex = wc.outer_exits.len;
    let base_oflows = wc.outer_flows.len;
    let base_needs = wc.needs.len;
    let base_pdc = wc.parameter_default_contexts.len;
    let base_luses = wc.literal_uses.len;
    let base_exp = wc.expansion_nodes;

    var snap_ids: i32[>..] = [];
    var snap_nodes: Node[>..] = [];
    var snap_direct: i32[>..] = [];
    var param_syms: i32[>..] = [];
    var param_flags: i64[>..] = [];

    for fi in 0..my_fns.len {
        let fn_node = my_fns[fi] as i64;
        par_collect_fn_snap(wp, fn_node, base_nodes, snap_ids, snap_nodes, snap_direct, param_syms, param_flags);

        let fn_n0 = wp.par_node_cur;
        let fn_s0 = wp.par_sym_cur;
        let fn_t0 = wp.par_type_cur;
        let fn_e0 = wp.par_extra_cur;
        let fn_k0 = wp.par_tok_cur;
        let fn_b0 = wp.par_text_cur;
        let fn_sc0 = wc.scopes.len;
        let fn_scope_id = wp.nodes[fn_node].scope as i64;
        let saved_fn_scope = if fn_scope_id >= 0 && fn_scope_id < wc.scopes.len { wc.scopes[fn_scope_id] } else { CheckScope { parent: -1, function_node: -1 } };

        wp.par_fn_node_start = fn_n0;
        wp.par_fn_type_start = fn_t0;
        wp.par_bailed = false;
        wp.instantiation_depth = 0;

        wc.par_root_fn = fn_node;
        wc.par_bail_kind = 0;
        wc.par_fn_ret_type = -1;
        wc.par_fn_ret_changed = false;
        wc.par_called_fns.clear();
        wc.par_glob_uses.clear();
        wc.par_init_checks.clear();
        wc.par_builtin_syms.clear();
        wc.par_builtin_reqs.clear();
        wc.par_comp_reqs.clear();
        wc.par_spec_reqs.clear();
        wc.par_spec_bindings.clear();
        wc.par_demands.clear();
        wc.par_demand_types.clear();
        wc.par_demand_params.clear();
        wc.par_demand_lits.clear();
        wc.par_demand_type_pool.clear();
        wc.defers = CheckList {};
        wc.defer_mentions = CheckList {};
        wc.expansion_nodes = base_exp;

        let d0 = wp.diagnostics.len;
        let w0 = wp.warnings.len;
        let tc0 = wp.token_columns.len;

        check_function(wp, wc, fn_node);

        let fn_n1 = wp.par_node_cur;
        let fn_s1 = wp.par_sym_cur;
        let fn_t1 = wp.par_type_cur;
        let fn_e1 = wp.par_extra_cur;
        let fn_k1 = wp.par_tok_cur;
        let fn_b1 = wp.par_text_cur;
        let fn_sc1 = wc.scopes.len;

        // Clean per-function symbol links and worker tables before moving on.
        check_unlink_symbols_since(wp, wc, base_linked, base_nt_len);
        if fn_scope_id >= 0 && fn_scope_id < base_scopes { wc.scopes[fn_scope_id] = saved_fn_scope; }
        for gu in wc.par_glob_uses {
            let vi = gu.var_index as i64;
            if vi >= 0 && vi < base_vars {
                wc.variables[vi].literal_use = base_var_lit[vi];
                wc.variables[vi].nonnegative_use = base_var_nn[vi];
                wc.variables[vi].writable_use = base_var_wr[vi];
            }
        }
        if wc.variables.len > base_vars { wc.variables.resize(base_vars, CheckVariable { symbol: -1 }); }
        for sid in fn_s0..fn_s1 {
            if sid < wc.variable_lookup.len { wc.variable_lookup[sid] = -1; }
            let ridx = sid + 9;
            if ridx < wc.root_symbols.len { wc.root_symbols[ridx] = -1; }
        }
        for nid in fn_n0..fn_n1 {
            if nid < wc.root_nodes.len { wc.root_nodes[nid] = -1; }
            if nid < wc.node_nonnegative.len { wc.node_nonnegative[nid] = -2; }
            if nid < wc.contextual_lookup.len { wc.contextual_lookup[nid] = -1; }
        }
        if fn_node < wc.effect_lists.len { wc.effect_lists[fn_node] = CheckEffectList {}; }
        if fn_node < wc.return_root_lists.len { wc.return_root_lists[fn_node] = CheckEffectList {}; }
        if fn_node < wc.environment_heads.len { wc.environment_heads[fn_node] = -1; }
        if wc.effects.len > base_effects { wc.effects.resize(base_effects, CheckEffect { function_node: -1, root: -1, kind: 0 }); }
        if wc.return_roots.len > base_rrs { wc.return_roots.resize(base_rrs, CheckReturnRoot { function_node: -1, index: 0, root: -1 }); }
        if wc.environments.len > base_envs { wc.environments.resize(base_envs, CheckEnvironment { symbol: -1, assigned: false, maybeassigned: false, narrowed: -1, readonly: false }); }
        if wc.outer_exits.len > base_oex { wc.outer_exits.resize(base_oex, CheckOuterExit { target: -1, flow: CheckSpan {} }); }
        if wc.outer_flows.len > base_oflows { wc.outer_flows.resize(base_oflows, CheckFlow { variable: -1, assigned: false, maybeassigned: false }); }
        if wc.needs.len > base_needs { wc.needs.resize(base_needs, CheckNeed { function_node: -1, target: -1 }); }
        if wc.parameter_default_contexts.len > base_pdc { wc.parameter_default_contexts.resize(base_pdc, CheckDefaultCapture { node: -1, function_node: -1, floor: -1 }); }
        if wc.literal_uses.len > base_luses { wc.literal_uses.resize(base_luses, CheckLiteralUse { symbol: -1, type_id: -1 }); }
        wc.need_frames.clear(); wc.need_edges.clear(); wc.need_path = -1;
        wc.binding_work.clear(); wc.flow_work.clear(); wc.flow_trail.clear(); wc.flow_join.clear();
        wc.exit_work.clear(); wc.interval_work.clear(); wc.choice_args.clear(); wc.contextual_floats.clear();
        wc.logical_kills.clear(); wc.pointees.clear();
        wc.narrowed_count = 0; wc.checking_count = 0; wc.loop_count = 0; wc.defer_bodies = 0;
        wc.type_build_depth = 0; wc.inference_depth = 0; wc.type_indirections = 0;
        wc.eff_fn0 = -1; wc.eff_fn1 = -1; wc.list_first = -1; wc.list_other_first = -1;
        wc.backedges.clear();

        if wp.par_bailed {
            par_restore_fn_snap(wp, snap_ids, snap_nodes, snap_direct, param_syms, param_flags);
            for sid in snap_ids {
                let id = sid as i64;
                if id < wc.root_nodes.len { wc.root_nodes[id] = -1; }
                if id < wc.node_nonnegative.len { wc.node_nonnegative[id] = -2; }
                if id < wc.contextual_lookup.len { wc.contextual_lookup[id] = -1; }
            }
            for ni in fn_n0..fn_n1 {
                if ni < wp.node_extra_direct.len { wp.node_extra_direct[ni] = 0; }
            }
            wp.par_node_cur = fn_n0;
            wp.par_sym_cur = fn_s0;
            wp.par_type_cur = fn_t0;
            wp.par_extra_cur = fn_e0;
            wp.par_tok_cur = fn_k0;
            wp.par_text_cur = fn_b0;
            if wc.scopes.len > fn_sc0 { wc.scopes.resize(fn_sc0, CheckScope { parent: -1, function_node: -1 }); }
            if wc.integer_work.len > base_int_work { wc.integer_work.resize(base_int_work, CheckInteger { value: 0 }); }

            var res = ParFnResult { fn_node: fn_node as i32, status: PAR_STATUS_BAIL_SERIAL };
            if wc.par_bail_kind == 1 && wc.par_demands.len > 0 {
                res.status = PAR_STATUS_BAIL_DEMAND;
                res.dem_start = out.demands.len as i32;
                res.dem_count = wc.par_demands.len as i32;
                let tp_base = out.demand_type_pool.len;
                let dt_base = out.demand_types.len;
                for tp in wc.par_demand_type_pool {
                    var copy = tp;
                    if copy.element <= -10 { copy.element -= tp_base; }
                    if copy.kind == TY_STRUCT && copy.pool <= -10 { copy.pool -= tp_base; }
                    out.demand_type_pool.push(copy);
                }
                for ti in 0..wc.par_demand_types.len {
                    var enc = wc.par_demand_types[ti];
                    if enc <= -10 { enc -= tp_base; }
                    out.demand_types.push(enc);
                    out.demand_params.push(wc.par_demand_params[ti]);
                    out.demand_lits.push(wc.par_demand_lits[ti]);
                }
                for d in wc.par_demands {
                    var dc = d;
                    dc.arg_start = ((dc.arg_start as i64) + dt_base) as i32;
                    if dc.op_left <= -10 { dc.op_left = ((dc.op_left as i64) - tp_base) as i32; }
                    if dc.op_right <= -10 { dc.op_right = ((dc.op_right as i64) - tp_base) as i32; }
                    if dc.op_res <= -10 { dc.op_res = ((dc.op_res as i64) - tp_base) as i32; }
                    out.demands.push(dc);
                }
            }
            out.results.push(res);
            continue;
        }

        // Function succeeded in worker! Export its compact logs into `out`.
        var res = ParFnResult {
            fn_node: fn_node as i32,
            status: PAR_STATUS_OK,
            n0: fn_n0 as i32, n1: fn_n1 as i32,
            s0: fn_s0 as i32, s1: fn_s1 as i32,
            t0: fn_t0 as i32, t1: fn_t1 as i32,
            e0: fn_e0 as i32, e1: fn_e1 as i32,
            k0: fn_k0 as i32, k1: fn_k1 as i32,
            b0: fn_b0 as i32, b1: fn_b1 as i32,
            sc0: fn_sc0 as i32, sc1: fn_sc1 as i32,
            ret_type: wc.par_fn_ret_type as i32,
            ret_changed: wc.par_fn_ret_changed,
            exp_delta: (wc.expansion_nodes - base_exp) as i32,
        };
        res.snap_start = out.snap_ids.len as i32;
        res.snap_count = snap_ids.len as i32;
        for si in 0..snap_ids.len {
            out.snap_ids.push(snap_ids[si]);
            out.snap_orig_scopes.push(snap_nodes[si].scope);
            if keep_full_snap {
                out.snap_nodes.push(snap_nodes[si]);
                out.snap_extra_direct.push(snap_direct[si]);
            }
        }
        res.called_start = out.called_fns.len as i32;
        res.called_count = wc.par_called_fns.len as i32;
        out.called_fns.append(wc.par_called_fns);

        res.guse_start = out.glob_uses.len as i32;
        res.guse_count = wc.par_glob_uses.len as i32;
        out.glob_uses.append(wc.par_glob_uses);

        res.init_start = out.init_checks.len as i32;
        res.init_count = wc.par_init_checks.len as i32;
        out.init_checks.append(wc.par_init_checks);

        res.breq_start = out.builtin_reqs.len as i32;
        res.breq_count = wc.par_builtin_reqs.len as i32;
        out.builtin_reqs.append(wc.par_builtin_reqs);

        res.creq_start = out.comp_reqs.len as i32;
        res.creq_count = wc.par_comp_reqs.len as i32;
        out.comp_reqs.append(wc.par_comp_reqs);

        res.sreq_start = out.spec_reqs.len as i32;
        res.sreq_count = wc.par_spec_reqs.len as i32;
        let sb_base = out.spec_bindings.len;
        out.spec_bindings.append(wc.par_spec_bindings);
        for sr in wc.par_spec_reqs {
            var copy = sr;
            copy.bind_start = ((copy.bind_start as i64) + sb_base) as i32;
            out.spec_reqs.push(copy);
        }

        res.def_start = out.defers.len as i32;
        res.def_count = wc.defers.count as i32;
        var di = wc.defers.first;
        while di >= 0 {
            out.defers.push(wc.integer_work[di].value as i32);
            di = wc.integer_work[di].next;
        }
        res.dmen_start = out.defer_mentions.len as i32;
        res.dmen_count = wc.defer_mentions.count as i32;
        var mi = wc.defer_mentions.first;
        while mi >= 0 {
            out.defer_mentions.push(wc.integer_work[mi].value as i32);
            mi = wc.integer_work[mi].next;
        }
        if wc.integer_work.len > base_int_work { wc.integer_work.resize(base_int_work, CheckInteger { value: 0 }); }

        res.diag_start = out.diags.len as i32;
        res.diag_count = (wp.diagnostics.len - d0) as i32;
        for idx in d0..wp.diagnostics.len {
            let dd = wp.diagnostics[idx];
            let mstart = out.msgs.len as i32;
            out.msgs.append(wp.messages[dd.message_start..dd.message_start + dd.message_len]);
            out.diags.push(ParDiagRecord {
                source: dd.source as i32, start: dd.start as i32, end: dd.end as i32,
                msg_start: mstart, msg_len: dd.message_len as i32, severity: dd.severity as i32,
            });
        }
        res.warn_start = out.warns.len as i32;
        res.warn_count = (wp.warnings.len - w0) as i32;
        for idx in w0..wp.warnings.len {
            let ww = wp.warnings[idx];
            let mstart = out.msgs.len as i32;
            out.msgs.append(wp.messages[ww.message_start..ww.message_start + ww.message_len]);
            out.warns.push(ParDiagRecord {
                source: ww.source as i32, start: ww.start as i32, end: ww.end as i32,
                msg_start: mstart, msg_len: ww.message_len as i32, severity: ww.severity as i32,
            });
        }
        res.tcol_start = out.token_columns.len as i32;
        res.tcol_count = (wp.token_columns.len - tc0) as i32;
        for idx in tc0..wp.token_columns.len { out.token_columns.push(wp.token_columns[idx]); }

        out.results.push(res);
    }

    // Export newly created local scopes [base_scopes..wc.scopes.len).
    if wc.scopes.len > base_scopes {
        out.scopes.append(wc.scopes[base_scopes..wc.scopes.len]);
    }
    out.has_checked_checkfree = wp.has_checked_checkfree;
    out.saw_inline_checkfree = wp.saw_inline_checkfree;
}

// ---------------------------------------------------------------------------
// Phase 2: Canonical Staging, Interning, Rebase, and Demand Materialization
// ---------------------------------------------------------------------------

recursive fn par_materialize_demand_type(p: Program&, pool: const Type[:], enc: i64) -> i64 {
    if enc >= 0 { return enc; }
    if enc > -10 { return -1; }
    let idx = -10 - enc;
    var copy = pool[idx];
    if copy.kind == TY_REF || copy.kind == TY_SLICE || copy.kind == TY_ARRAY {
        copy.element = par_materialize_demand_type(p, pool, copy.element);
    } else if copy.kind == TY_STRUCT && copy.pool < 0 {
        copy.pool = par_materialize_demand_type(p, pool, copy.pool);
    }
    return intern_type(p, copy);
}

fn par_remap_i64(id: i64, base: i64, end: i64, dst: i64) -> i64 {
    if id >= base && id < end { return dst + (id - base); }
    return id;
}

fn par_remap_node_with_map(id: i64, n0: i64, n1: i64, node_map: const i32[:], nmap_base: i64) -> i64 {
    if id >= n0 && id < n1 { return node_map[nmap_base + (id - n0)] as i64; }
    return id;
}

fn par_remap_sym_with_map(id: i64, s0: i64, s1: i64, sym_map: const i32[:], smap_base: i64) -> i64 {
    if id >= s0 && id < s1 { return sym_map[smap_base + (id - s0)] as i64; }
    return id;
}

fn par_remap_type_with_map(id: i64, t0: i64, t1: i64, type_map: const i32[:], tmap_base: i64) -> i64 {
    if id >= t0 && id < t1 { return type_map[tmap_base + (id - t0)] as i64; }
    return id;
}

fn par_rebase_node_fields(nd: Node&, is_snap: bool, orig_scope: i32, is_rec_binding: bool,
                          n0: i64, n1: i64, node_map: const i32[:], nmap_base: i64,
                          s0: i64, s1: i64, sym_map: const i32[:], smap_base: i64,
                          t0: i64, t1: i64, type_map: const i32[:], tmap_base: i64,
                          k0: i64, k1: i64, dk: i64,
                          sc0: i64, sc1: i64, dsc: i64) {
    let kind = nd.kind as i64;
    if nd.token >= 0 { nd.token = par_remap_i64(nd.token as i64, k0, k1, dk) as i32; }
    if nd.first >= 0 { nd.first = par_remap_node_with_map(nd.first as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.last >= 0 { nd.last = par_remap_node_with_map(nd.last as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.next >= 0 { nd.next = par_remap_node_with_map(nd.next as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.left >= 0 { nd.left = par_remap_node_with_map(nd.left as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.right >= 0 { nd.right = par_remap_node_with_map(nd.right as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.third >= 0 { nd.third = par_remap_node_with_map(nd.third as i64, n0, n1, node_map, nmap_base) as i32; }
    if nd.type_id >= 0 { nd.type_id = par_remap_type_with_map(nd.type_id as i64, t0, t1, type_map, tmap_base) as i32; }

    if nd.symbol >= 0 {
        let sym_is_node = kind == N_BREAK || kind == N_CONTINUE || kind == N_MEMBER || kind == N_RECORD ||
                          kind == N_SELF || kind == N_PATTERN || kind == N_TYPE_ARG || is_rec_binding;
        if sym_is_node {
            nd.symbol = par_remap_node_with_map(nd.symbol as i64, n0, n1, node_map, nmap_base) as i32;
        } else {
            nd.symbol = par_remap_sym_with_map(nd.symbol as i64, s0, s1, sym_map, smap_base) as i32;
        }
    }

    if (kind == N_NAME || kind == N_TYPE_NAME) && nd.aux > 1 && nd.integer >= k0 && nd.integer < k1 {
        nd.integer = par_remap_i64(nd.integer, k0, k1, dk);
    }

    if nd.aux >= 0 {
        if kind == N_UNARY || kind == N_BINARY || kind == N_MATCH || kind == N_SELF ||
           kind == N_FUNCTION_VALUE || kind == N_MEMBER || kind == N_BINDING {
            nd.aux = par_remap_type_with_map(nd.aux as i64, t0, t1, type_map, tmap_base) as i32;
        } else if kind == N_FLOAT {
            nd.aux = par_remap_i64(nd.aux as i64, k0, k1, dk) as i32;
        } else if kind == N_CALL && (nd.flags & F_DISPATCH) == 0 {
            nd.aux = par_remap_node_with_map(nd.aux as i64, n0, n1, node_map, nmap_base) as i32;
        }
    }

    if nd.scope >= 0 && (nd.scope as i64) >= sc0 && (nd.scope as i64) < sc1 {
        let is_scope_node = (nd.flags & F_CHECKED) != 0 ||
            kind == N_BLOCK || kind == N_ARM || kind == N_VARIABLE || kind == N_PARAM ||
            kind == N_BINDING || kind == N_FUNCTION || kind == N_FUNCTION_VALUE ||
            kind == N_LOOP || kind == N_FOR || kind == N_MATCH || kind == N_DEFER ||
            kind == N_SELF || kind == N_RESULT;
        if is_scope_node && !(is_snap && nd.scope == orig_scope && (nd.flags & F_CHECKED) == 0) {
            nd.scope = par_remap_i64(nd.scope as i64, sc0, sc1, dsc) as i32;
        }
    }
}

fn par_run_wave(p: Program&, base_c: Checker&, wave_fns: const i32[:],
                keep_full_snap: bool,
                retry_fns: i32[>..]&, next_specs: i32[>..]&, serial_fns: i32[>..]&,
                all_called_from: i32[>..]&, all_called_to: i32[>..]&,
                all_init_checks: ParInitCheck[>..]&,
                held_snaps: ParHeldSnap[>..]&, held_snap_ids: i32[>..]&,
                held_snap_nodes: Node[>..]&, held_snap_direct: i32[>..]&,
                held_diags: ParDiagRecord[>..]&, held_warns: ParDiagRecord[>..]&,
                held_msgs: u8[>..]&) {
    if wave_fns.len == 0 { return; }

    let base_nodes = p.nodes.len;
    let base_syms = p.symbols.len;
    let base_types = p.types.len;
    let base_extras = p.node_extras.len;
    let base_toks = p.tokens.len;
    let base_text = p.text.len;
    let base_scopes = base_c.scopes.len;

    // Batch 3A runs W = 1 through the exact canonical slab/merge pipeline.
    let workers: i64 = 1;
    var node_slab: i64 = wave_fns.len * 64 / workers + 131072;
    if node_slab < 131072 { node_slab = 131072; }
    var sym_slab: i64 = wave_fns.len * 24 / workers + 32768;
    if sym_slab < 32768 { sym_slab = 32768; }
    var type_slab: i64 = wave_fns.len * 6 / workers + 8192;
    if type_slab < 8192 { type_slab = 8192; }
    var extra_slab: i64 = wave_fns.len * 16 / workers + 32768;
    if extra_slab < 32768 { extra_slab = 32768; }
    var tok_slab: i64 = wave_fns.len * 4 / workers + 4096;
    if tok_slab < 4096 { tok_slab = 4096; }
    var text_slab: i64 = wave_fns.len * 24 / workers + 32768;
    if text_slab < 32768 { text_slab = 32768; }

    // Pre-grow disjoint slabs on p.
    gp_grow_nodes(p.nodes, base_nodes + workers * node_slab);
    if p.node_extra_direct.len < p.nodes.len { p.node_extra_direct.resize(p.nodes.len, 0); }
    p.symbols.resize(base_syms + workers * sym_slab, Symbol {});
    p.types.resize(base_types + workers * type_slab, Type {});
    p.node_extras.resize(base_extras + workers * extra_slab, NodeExtra {});
    gp_grow_tokens(p.tokens, base_toks + workers * tok_slab);
    gp_grow_u8(p.text, base_text + workers * text_slab);

    var wout = ParWorkerOut { worker_id: 0 };
    {
        let ctx = ParWaveCtx {
            text: p.text, sources: p.sources, tokens: p.tokens,
            nodes: p.nodes, types: p.types,
            node_extra_slots: p.node_extra_slots, node_extra_direct: p.node_extra_direct, node_extras: p.node_extras,
            symbols: p.symbols, type_properties: p.type_properties, builtin_symbols: p.builtin_symbols,
            type_buckets: p.type_buckets, type_links: p.type_links,
            type_holds: p.type_holds, enum_fixed_cache: p.enum_fixed_cache,
            inline_sites: p.inline_sites, region_profile: p.region_profile,
            cache_probes: p.cache_probes, cache_probe_text: p.cache_probe_text,
            node_extra_neg: p.node_extra_neg, type_indexed: p.type_indexed,
            entry: p.entry, first_decl_source: p.first_decl_source,
            initial_pages: p.initial_pages, maximum_pages: p.maximum_pages,
            optimization: p.optimization, jobs: p.jobs, debug: p.debug,
            pointer_bytes: p.pointer_bytes, wide: p.wide,
            control_bytes: p.control_bytes, control_align: p.control_align,
            library: p.library, c_host: p.c_host, shared: p.shared,
            separate_runtime: p.separate_runtime, check_only: p.check_only,
            reachable_program: p.reachable_program, dump_ir: p.dump_ir,
            expansion_limit: p.expansion_limit, stack_reserve: p.stack_reserve,
            region_stats: p.region_stats, bundled_host: p.bundled_host, record_cache_deps: p.record_cache_deps,
            base_c: base_c, wave_fns: wave_fns, keep_full_snap: keep_full_snap,
            base_nodes: base_nodes, base_syms: base_syms, base_types: base_types,
            base_extras: base_extras, base_toks: base_toks, base_text: base_text,
            base_scopes: base_scopes,
            node_slab: node_slab, sym_slab: sym_slab, type_slab: type_slab,
            extra_slab: extra_slab, tok_slab: tok_slab, text_slab: text_slab,
        };
        par_worker_run_range(ctx, wout, 0, wave_fns.len);
    }

    // -------------------------------------------------------------------
    // Step 2.0: Stage used slab slices of OK functions & truncate p back to base.
    // -------------------------------------------------------------------
    let n_res = wout.results.len;
    var st_nodes: Node[>..] = [];
    var st_syms: Symbol[>..] = [];
    var st_types: Type[>..] = [];
    var st_extras: NodeExtra[>..] = [];
    var st_toks: Token[>..] = [];
    var st_text: u8[>..] = [];

    var st_n_base: i32[>..] = []; st_n_base.resize(n_res, 0);
    var st_s_base: i32[>..] = []; st_s_base.resize(n_res, 0);
    var st_t_base: i32[>..] = []; st_t_base.resize(n_res, 0);
    var st_e_base: i32[>..] = []; st_e_base.resize(n_res, 0);
    var st_k_base: i32[>..] = []; st_k_base.resize(n_res, 0);
    var st_b_base: i32[>..] = []; st_b_base.resize(n_res, 0);

    // Per-slot stub masks (indexed parallel to st_nodes, st_syms, st_types).
    var node_is_stub: bool[>..] = [];
    var sym_is_stub: bool[>..] = [];
    var type_is_stub: bool[>..] = [];

    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let sn0 = st_nodes.len; st_n_base[ri] = sn0 as i32;
        if r.n1 > r.n0 { st_nodes.append(p.nodes[r.n0..r.n1]); }
        node_is_stub.resize(st_nodes.len, false);

        let ss0 = st_syms.len; st_s_base[ri] = ss0 as i32;
        if r.s1 > r.s0 { st_syms.append(p.symbols[r.s0..r.s1]); }
        sym_is_stub.resize(st_syms.len, false);

        let st0 = st_types.len; st_t_base[ri] = st0 as i32;
        if r.t1 > r.t0 { st_types.append(p.types[r.t0..r.t1]); }
        type_is_stub.resize(st_types.len, false);

        let se0 = st_extras.len; st_e_base[ri] = se0 as i32;
        if r.e1 > r.e0 { st_extras.append(p.node_extras[r.e0..r.e1]); }

        let sk0 = st_toks.len; st_k_base[ri] = sk0 as i32;
        if r.k1 > r.k0 { st_toks.append(p.tokens[r.k0..r.k1]); }

        let sb0 = st_text.len; st_b_base[ri] = sb0 as i32;
        if r.b1 > r.b0 { st_text.append(p.text[r.b0..r.b1]); }

        // Mark stub symbols, stub types, and stub nodes so zero ghost entries enter p.
        for bi in (r.breq_start as i64)..(r.breq_start as i64) + (r.breq_count as i64) {
            let br = wout.builtin_reqs[bi];
            let soff = (br.stub_sym as i64) - (r.s0 as i64);
            if soff >= 0 && soff < (r.s1 - r.s0) {
                sym_is_stub[ss0 + soff] = true;
                let stid = st_syms[ss0 + soff].type_id;
                if stid >= (r.t0 as i64) && stid < (r.t1 as i64) { type_is_stub[st0 + (stid - (r.t0 as i64))] = true; }
            }
        }
        for ci in (r.creq_start as i64)..(r.creq_start as i64) + (r.creq_count as i64) {
            let cr = wout.comp_reqs[ci];
            let soff = (cr.stub_sym as i64) - (r.s0 as i64);
            if soff >= 0 && soff < (r.s1 - r.s0) { sym_is_stub[ss0 + soff] = true; }
        }
        for si in (r.sreq_start as i64)..(r.sreq_start as i64) + (r.sreq_count as i64) {
            let sr = wout.spec_reqs[si];
            let soff = (sr.stub_sym as i64) - (r.s0 as i64);
            if soff >= 0 && soff < (r.s1 - r.s0) {
                sym_is_stub[ss0 + soff] = true;
                let stid = st_syms[ss0 + soff].type_id;
                if stid >= (r.t0 as i64) && stid < (r.t1 as i64) { type_is_stub[st0 + (stid - (r.t0 as i64))] = true; }
            }
            let foff = (sr.stub_fn as i64) - (r.n0 as i64);
            if foff >= 0 && foff < (r.n1 - r.n0) {
                node_is_stub[sn0 + foff] = true;
                var pm = st_nodes[sn0 + foff].first as i64;
                while pm >= (r.n0 as i64) && pm < (r.n1 as i64) {
                    node_is_stub[sn0 + (pm - (r.n0 as i64))] = true;
                    pm = st_nodes[sn0 + (pm - (r.n0 as i64))].next as i64;
                }
            }
        }
    }

    // Truncate p cleanly back to its pre-wave watermark!
    p.nodes.resize(base_nodes, Node {});
    p.node_extra_direct.resize(base_nodes, 0);
    p.symbols.resize(base_syms, Symbol {});
    p.types.resize(base_types, Type {});
    p.node_extras.resize(base_extras, NodeExtra {});
    p.tokens.resize(base_toks, Token {});
    p.text.resize(base_text, 0);

    // -------------------------------------------------------------------
    // Step 2.1: Materialize canonical components, tokens/text, and reserve
    // exact prefix-sum bases for nodes, non-stub symbols, extras, scopes.
    // -------------------------------------------------------------------
    var node_map: i32[>..] = []; node_map.resize(st_nodes.len, -1);
    var sym_map: i32[>..] = []; sym_map.resize(st_syms.len, -1);
    var type_map: i32[>..] = []; type_map.resize(st_types.len, -1);

    // 2.1a: Deduplicate named array components into p.symbols / base_c.component_symbols.
    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let ss0 = st_s_base[ri] as i64;
        for ci in (r.creq_start as i64)..(r.creq_start as i64) + (r.creq_count as i64) {
            let cr = wout.comp_reqs[ci];
            let owner = cr.owner as i64;
            let ctok = cr.tok as i64;
            var real_sym: i64 = -1;
            for existing in base_c.component_symbols {
                if p.symbols[existing].component_owner == owner && same_name(p, p.symbols[existing].name_token, ctok) {
                    real_sym = existing; break;
                }
            }
            if real_sym < 0 {
                real_sym = p.symbols.len;
                p.symbols.push(Symbol { name_token: ctok, node: p.symbols[owner].node, flags: S_GLOBAL | (p.symbols[owner].flags & S_MUTABLE), component_owner: owner });
                base_c.component_symbols.push(real_sym);
                check_resolve_component(p, real_sym);
            }
            let soff = (cr.stub_sym as i64) - (r.s0 as i64);
            sym_map[ss0 + soff] = real_sym as i32;
        }
    }

    // 2.1b: Materialize text and tokens in canonical order.
    var dst_tok_base: i32[>..] = []; dst_tok_base.resize(n_res, 0);
    var dst_text_base: i32[>..] = []; dst_text_base.resize(n_res, 0);
    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let db = p.text.len; dst_text_base[ri] = db as i32;
        let sb0 = st_b_base[ri] as i64;
        let blen = (r.b1 - r.b0) as i64;
        if blen > 0 { p.text.append(st_text[sb0..sb0 + blen]); }

        let dk = p.tokens.len; dst_tok_base[ri] = dk as i32;
        let sk0 = st_k_base[ri] as i64;
        let klen = (r.k1 - r.k0) as i64;
        for ki in 0..klen {
            var tok = st_toks[sk0 + ki];
            if (tok.start as i64) >= (r.b0 as i64) && (tok.start as i64) < (r.b1 as i64) {
                let d = db - (r.b0 as i64);
                tok.start = ((tok.start as i64) + d) as i32;
                tok.end = ((tok.end as i64) + d) as i32;
            }
            if (tok.text_start as i64) >= (r.b0 as i64) && (tok.text_start as i64) < (r.b1 as i64) {
                tok.text_start = ((tok.text_start as i64) + (db - (r.b0 as i64))) as i32;
            }
            let new_tid = p.tokens.len;
            p.tokens.push(tok);
            if tok.kind == (T_IDENT as u8) && tok.text_start == 0 {
                intern_ident_token(p, new_tid);
            }
        }
    }

    // 2.1c: Compute exact canonical destination IDs for non-stub nodes, non-stub symbols, extras, scopes.
    var dst_extra_base: i32[>..] = []; dst_extra_base.resize(n_res, 0);
    var dst_scope_base: i32[>..] = []; dst_scope_base.resize(n_res, 0);
    var cur_node = p.nodes.len;
    var cur_sym = p.symbols.len;
    var cur_extra = p.node_extras.len;
    var cur_scope = base_c.scopes.len;

    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let sn0 = st_n_base[ri] as i64;
        let ncnt = (r.n1 - r.n0) as i64;
        for ni in 0..ncnt {
            if !node_is_stub[sn0 + ni] {
                node_map[sn0 + ni] = cur_node as i32;
                cur_node += 1;
            }
        }
        let ss0 = st_s_base[ri] as i64;
        let scnt = (r.s1 - r.s0) as i64;
        for si in 0..scnt {
            if !sym_is_stub[ss0 + si] {
                sym_map[ss0 + si] = cur_sym as i32;
                cur_sym += 1;
            }
        }
        dst_extra_base[ri] = cur_extra as i32;
        cur_extra += (r.e1 - r.e0) as i64;
        dst_scope_base[ri] = cur_scope as i32;
        cur_scope += (r.sc1 - r.sc0) as i64;
    }

    // Pre-reserve slots in p.nodes, p.node_extra_direct, p.symbols, p.node_extras, base_c.scopes!
    gp_grow_nodes(p.nodes, cur_node);
    if p.node_extra_direct.len < cur_node { p.node_extra_direct.resize(cur_node, 0); }
    p.symbols.resize(cur_sym, Symbol {});
    p.node_extras.resize(cur_extra, NodeExtra {});
    base_c.scopes.resize(cur_scope, CheckScope { parent: -1, function_node: -1 });

    // -------------------------------------------------------------------
    // Step 2.2: Intern all non-stub wave types in canonical fn_ord order!
    // -------------------------------------------------------------------
    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let st0 = st_t_base[ri] as i64;
        let sn0 = st_n_base[ri] as i64;
        let ss0 = st_s_base[ri] as i64;
        let tcnt = (r.t1 - r.t0) as i64;
        let dk = dst_tok_base[ri] as i64;
        for ti in 0..tcnt {
            if type_is_stub[st0 + ti] { continue; }
            var ty = st_types[st0 + ti];
            if ty.element >= 0 { ty.element = par_remap_type_with_map(ty.element, r.t0 as i64, r.t1 as i64, type_map, st0); }
            if ty.index_type >= 0 { ty.index_type = par_remap_type_with_map(ty.index_type, r.t0 as i64, r.t1 as i64, type_map, st0); }
            if ty.declaration >= 0 { ty.declaration = par_remap_node_with_map(ty.declaration, r.n0 as i64, r.n1 as i64, node_map, sn0); }
            if ty.first >= 0 { ty.first = par_remap_node_with_map(ty.first, r.n0 as i64, r.n1 as i64, node_map, sn0); }
            if ty.tail >= 0 { ty.tail = par_remap_node_with_map(ty.tail, r.n0 as i64, r.n1 as i64, node_map, sn0); }
            if ty.arguments >= 0 { ty.arguments = par_remap_node_with_map(ty.arguments, r.n0 as i64, r.n1 as i64, node_map, sn0); }
            if ty.name_token >= 0 { ty.name_token = par_remap_i64(ty.name_token, r.k0 as i64, r.k1 as i64, dk); }
            if ty.pool >= 0 {
                if ty.kind == TY_STRUCT {
                    ty.pool = par_remap_type_with_map(ty.pool, r.t0 as i64, r.t1 as i64, type_map, st0);
                } else {
                    ty.pool = par_remap_sym_with_map(ty.pool, r.s0 as i64, r.s1 as i64, sym_map, ss0);
                }
            }
            var real_tid: i64 = -1;
            if ty.kind == TY_TUPLE || ty.kind == TY_FN || (ty.kind == TY_ARRAY && ty.element < 0) {
                real_tid = add_type(p, ty);
            } else {
                real_tid = intern_type(p, ty);
            }
            type_map[st0 + ti] = real_tid as i32;
        }
    }

    // -------------------------------------------------------------------
    // Step 2.3: Materialize builtin_reqs and ParSpecReq shells in canonical order!
    // -------------------------------------------------------------------
    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let ss0 = st_s_base[ri] as i64;
        let st0 = st_t_base[ri] as i64;
        let dk = dst_tok_base[ri] as i64;

        for bi in (r.breq_start as i64)..(r.breq_start as i64) + (r.breq_count as i64) {
            let br = wout.builtin_reqs[bi];
            let rtok = par_remap_i64(br.tok as i64, r.k0 as i64, r.k1 as i64, dk);
            let rty = par_remap_type_with_map(br.res_ty as i64, r.t0 as i64, r.t1 as i64, type_map, st0);
            let real_bsym = check_builtin_symbol(p, rtok, br.builtin as i64, rty);
            let soff = (br.stub_sym as i64) - (r.s0 as i64);
            sym_map[ss0 + soff] = real_bsym as i32;
            let stid = st_syms[ss0 + soff].type_id;
            if stid >= (r.t0 as i64) && stid < (r.t1 as i64) {
                type_map[st0 + (stid - (r.t0 as i64))] = p.symbols[real_bsym].type_id as i32;
            }
        }

        for si in (r.sreq_start as i64)..(r.sreq_start as i64) + (r.sreq_count as i64) {
            let sr = wout.spec_reqs[si];
            let orig = sr.original as i64;
            var bindings = CheckList {};
            for bi in 0..(sr.bind_count as i64) {
                var b = wout.spec_bindings[(sr.bind_start as i64) + bi];
                b.value = par_remap_type_with_map(b.value, r.t0 as i64, r.t1 as i64, type_map, st0);
                check_binding_push(base_c, bindings, b);
            }
            let bh = check_spec_bindings_hash(p, base_c, orig, bindings, true);
            var real_sym: i64 = -1;
            var spec_id = check_spec_hash_head(base_c, bh);
            while spec_id >= 0 {
                let spec: const CheckSpecialization& = base_c.specializations[spec_id]; spec_id = spec.next_hash;
                if spec.original != orig || spec.binding_hash != bh || spec.binding_count != bindings.count { continue; }
                var eq = true; var item = bindings.first;
                for i in 0..bindings.count {
                    let b = base_c.binding_work[item]; item = b.next;
                    let old = base_c.bindings[spec.binding_start + i];
                    if old.parameter != b.parameter || old.literal != b.literal || !check_binding_same(p, old.value, b.value) { eq = false; break; }
                }
                if eq { real_sym = spec.symbol; break; }
            }
            if real_sym < 0 {
                parse_deferred_body(p, orig);
                let saved_syn = base_c.clone_syntax; let saved_rp = base_c.clone_reparse; let saved_srp = base_c.syntax_reparse;
                let saved_sb = base_c.syntax_body; let saved_sf = base_c.syntax_function;
                base_c.clone_syntax = false; base_c.clone_reparse = false; base_c.syntax_function = orig;
                let sbody, sreparse = check_ensure_syntax_body(p, base_c, orig);
                base_c.syntax_body = sbody; base_c.syntax_reparse = sreparse;
                let copy = check_clone(p, base_c, orig, bindings);
                base_c.clone_syntax = saved_syn; base_c.clone_reparse = saved_rp; base_c.syntax_reparse = saved_srp;
                base_c.syntax_body = saved_sb; base_c.syntax_function = saved_sf;
                p.nodes[copy].type_id = -1; p.nodes[copy].third = -1; set_node_origin(p, copy, orig);
                p.nodes[copy].flags &= ~F_GENERIC;
                let old_s = p.symbols[p.nodes[orig].symbol];
                real_sym = p.symbols.len;
                p.symbols.push(Symbol { name_token: old_s.name_token, node: copy, scope: -2, flags: old_s.flags, owner: old_s.owner });
                p.nodes[copy].symbol = real_sym as i32;
                let bstart = base_c.bindings.len; var item = bindings.first;
                for _ in 0..bindings.count {
                    let b = base_c.binding_work[item]; item = b.next;
                    base_c.bindings.push(b);
                }
                check_add_specialization(base_c, CheckSpecialization { original: orig, symbol: real_sym,
                    binding_start: bstart, binding_count: bindings.count, binding_hash: bh });
                let saved_sc = base_c.scope;
                base_c.scope = base_c.scopes[p.nodes[orig].scope].parent;
                check_enter(base_c, copy);
                for bi in 0..bindings.count {
                    let b = check_binding_at(base_c, bindings, bi);
                    if p.nodes[b.parameter].token < 0 { continue; }
                    let tnode = new_node(p, N_TYPE_PARAM, p.nodes[b.parameter].token);
                    p.nodes[tnode].type_id = b.value as i32;
                    check_declare(p, base_c, tnode, base_c.scope);
                }
                p.nodes[copy].scope = base_c.scope as i32;
                check_prepare_function(p, base_c, copy);
                check_mark_literal_parameters(p, base_c, orig, copy, bindings);
                // If orig was guaranteed void and copy has no explicit return, pre-set void for next wave.
                if p.nodes[copy].left < 0 && p.nodes[copy].type_id >= 0 && p.types[p.nodes[copy].type_id].element < 0 &&
                   par_is_guaranteed_void_body(p, p.nodes[copy].right) {
                    p.types[p.nodes[copy].type_id].element = TYPE_VOID;
                    type_reindex(p, p.nodes[copy].type_id);
                }
                check_function_syntax(p, base_c, copy);
                base_c.scope = saved_sc;
                next_specs.push(copy as i32);
            }
            let soff = (sr.stub_sym as i64) - (r.s0 as i64);
            sym_map[ss0 + soff] = real_sym as i32;
            let stid = st_syms[ss0 + soff].type_id;
            if stid >= (r.t0 as i64) && stid < (r.t1 as i64) {
                type_map[st0 + (stid - (r.t0 as i64))] = p.symbols[real_sym].type_id as i32;
            }
            // Record exact call edge to materialized specialization!
            all_called_from.push(r.fn_node);
            all_called_to.push(p.symbols[real_sym].node as i32);
        }
    }

    // -------------------------------------------------------------------
    // Step 2.4: Rebase & install scopes, symbols, nodes, extras for every OK fn!
    // -------------------------------------------------------------------
    var snap_is_rec_bind: bool[>..] = [];
    var synth_is_rec_bind: bool[>..] = [];
    var snap_pos_map: i32[>..] = [];
    var snap_pos_touched: i32[>..] = [];
    snap_pos_map.resize(base_nodes, -1);

    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status != PAR_STATUS_OK { continue; }
        let sn0 = st_n_base[ri] as i64;
        let ss0 = st_s_base[ri] as i64;
        let st0 = st_t_base[ri] as i64;
        let se0 = st_e_base[ri] as i64;
        let dk = dst_tok_base[ri] as i64;
        let de = dst_extra_base[ri] as i64;
        let dsc = dst_scope_base[ri] as i64;
        let n0 = r.n0 as i64; let n1 = r.n1 as i64;
        let s0 = r.s0 as i64; let s1 = r.s1 as i64;
        let t0 = r.t0 as i64; let t1 = r.t1 as i64;
        let k0 = r.k0 as i64; let k1 = r.k1 as i64;
        let sc0 = r.sc0 as i64; let sc1 = r.sc1 as i64;

        // 2.4a: Install scopes.
        let sc_cnt = sc1 - sc0;
        let wsc_off = sc0 - base_scopes;
        for si in 0..sc_cnt {
            var sc = wout.scopes[wsc_off + si];
            sc.parent = par_remap_i64(sc.parent, sc0, sc1, dsc);
            sc.function_node = par_remap_node_with_map(sc.function_node, n0, n1, node_map, sn0);
            if sc.namespace_node >= 0 { sc.namespace_node = par_remap_node_with_map(sc.namespace_node, n0, n1, node_map, sn0); }
            sc.frame_root = par_remap_i64(sc.frame_root, sc0, sc1, dsc);
            sc.first_variable = -1;
            sc.decl_count = 0;
            base_c.scopes[dsc + si] = sc;
        }

        // 2.4b: Install non-stub symbols.
        for si in 0..(s1 - s0) {
            if sym_is_stub[ss0 + si] { continue; }
            let dst_sym = sym_map[ss0 + si] as i64;
            var sy = st_syms[ss0 + si];
            if sy.name_token >= 0 { sy.name_token = par_remap_i64(sy.name_token, k0, k1, dk); }
            if sy.type_id >= 0 { sy.type_id = par_remap_type_with_map(sy.type_id, t0, t1, type_map, st0); }
            if sy.node >= 0 { sy.node = par_remap_node_with_map(sy.node, n0, n1, node_map, sn0); }
            if sy.scope >= 0 { sy.scope = par_remap_i64(sy.scope, sc0, sc1, dsc); }
            if sy.next >= 0 { sy.next = par_remap_sym_with_map(sy.next, s0, s1, sym_map, ss0); }
            if sy.owner >= 0 { sy.owner = par_remap_node_with_map(sy.owner, n0, n1, node_map, sn0); }
            if sy.component_owner >= 0 { sy.component_owner = par_remap_sym_with_map(sy.component_owner, s0, s1, sym_map, ss0); }
            if sy.component >= 0 { sy.component = par_remap_node_with_map(sy.component, n0, n1, node_map, sn0); }
            p.symbols[dst_sym] = sy;
            if sy.slot >= 0 && sy.type_id >= 0 && p.types[sy.type_id].kind == TY_ARRAY && p.types[sy.type_id].element < 0 {
                base_c.variables.push(CheckVariable { symbol: dst_sym });
            }
        }

        // 2.4c: Identify N_RECORD child field bindings (whose .symbol is N_FIELD Node ID, not Symbol ID).
        let snap_cnt = r.snap_count as i64;
        let snap_base = r.snap_start as i64;
        let synth_cnt = n1 - n0;
        snap_is_rec_bind.clear(); snap_is_rec_bind.resize(snap_cnt, false);
        synth_is_rec_bind.clear(); synth_is_rec_bind.resize(synth_cnt, false);
        snap_pos_touched.clear();
        for ki in 0..snap_cnt {
            let sid = wout.snap_ids[snap_base + ki] as i64;
            snap_pos_map[sid] = ki as i32;
            snap_pos_touched.push(sid as i32);
        }
        // Scan snap nodes for N_RECORD.
        for ki in 0..snap_cnt {
            let sid = wout.snap_ids[snap_base + ki] as i64;
            if p.nodes[sid].kind != (N_RECORD as i32) { continue; }
            var ch = p.nodes[sid].first as i64;
            while ch >= 0 {
                if ch >= n0 && ch < n1 {
                    synth_is_rec_bind[ch - n0] = true;
                    ch = st_nodes[sn0 + (ch - n0)].next as i64;
                } else if ch < base_nodes && snap_pos_map[ch] >= 0 {
                    snap_is_rec_bind[snap_pos_map[ch]] = true;
                    ch = p.nodes[ch].next as i64;
                } else { break; }
            }
        }
        // Scan synthetic nodes for N_RECORD.
        for ni in 0..synth_cnt {
            if node_is_stub[sn0 + ni] || st_nodes[sn0 + ni].kind != (N_RECORD as i32) { continue; }
            var ch = st_nodes[sn0 + ni].first as i64;
            while ch >= 0 {
                if ch >= n0 && ch < n1 {
                    synth_is_rec_bind[ch - n0] = true;
                    ch = st_nodes[sn0 + (ch - n0)].next as i64;
                } else if ch < base_nodes && snap_pos_map[ch] >= 0 {
                    snap_is_rec_bind[snap_pos_map[ch]] = true;
                    ch = p.nodes[ch].next as i64;
                } else { break; }
            }
        }
        for sid in snap_pos_touched { snap_pos_map[sid] = -1; }

        // 2.4d: Rebase < base_nodes mutated nodes of fn_node in-place.
        for ki in 0..snap_cnt {
            let sid = wout.snap_ids[snap_base + ki] as i64;
            let osc = wout.snap_orig_scopes[snap_base + ki];
            var nd = p.nodes[sid];
            par_rebase_node_fields(nd, true, osc, snap_is_rec_bind[ki],
                                   n0, n1, node_map, sn0, s0, s1, sym_map, ss0,
                                   t0, t1, type_map, st0, k0, k1, dk, sc0, sc1, dsc);
            p.nodes[sid] = nd;
        }

        // 2.4e: Rebase & install synthetic nodes into p.nodes.
        for ni in 0..synth_cnt {
            if node_is_stub[sn0 + ni] { continue; }
            let dst_id = node_map[sn0 + ni] as i64;
            var nd = st_nodes[sn0 + ni];
            par_rebase_node_fields(nd, false, -1, synth_is_rec_bind[ni],
                                   n0, n1, node_map, sn0, s0, s1, sym_map, ss0,
                                   t0, t1, type_map, st0, k0, k1, dk, sc0, sc1, dsc);
            p.nodes[dst_id] = nd;
        }

        // 2.4f: Rebase & install NodeExtras, updating p.node_extra_direct.
        for ei in 0..((r.e1 - r.e0) as i64) {
            var ex = st_extras[se0 + ei];
            let new_node = par_remap_node_with_map(ex.node as i64, n0, n1, node_map, sn0);
            if new_node < 0 { continue; } // Belonged to a skipped stub node.
            ex.node = new_node as i32;
            if ex.origin >= 0 { ex.origin = par_remap_node_with_map(ex.origin as i64, n0, n1, node_map, sn0) as i32; }
            if ex.captures >= 0 { ex.captures = par_remap_node_with_map(ex.captures as i64, n0, n1, node_map, sn0) as i32; }
            if ex.named_results >= 0 { ex.named_results = par_remap_node_with_map(ex.named_results as i64, n0, n1, node_map, sn0) as i32; }
            if ex.coerced_type >= 0 { ex.coerced_type = par_remap_type_with_map(ex.coerced_type as i64, t0, t1, type_map, st0) as i32; }
            if ex.expansion_binding >= 0 { ex.expansion_binding = par_remap_node_with_map(ex.expansion_binding as i64, n0, n1, node_map, sn0) as i32; }
            let dst_ex = de + ei;
            p.node_extras[dst_ex] = ex;
            p.node_extra_direct[new_node] = (dst_ex + 1) as i32;
        }

        // 2.4g: Commit deferred function return type update.
        let fn_node = r.fn_node as i64;
        if r.ret_changed && r.ret_type >= 0 {
            let new_rt = par_remap_type_with_map(r.ret_type as i64, t0, t1, type_map, st0);
            let fn_ty = p.nodes[fn_node].type_id as i64;
            if fn_ty >= 0 && p.types[fn_ty].element != new_rt {
                p.types[fn_ty].element = new_rt;
                type_reindex(p, fn_ty);
            }
        }
    }

    // -------------------------------------------------------------------
    // Step 2.5: Commit side logs, diagnostics, demands, and bailouts in canonical order!
    // -------------------------------------------------------------------
    if wout.has_checked_checkfree { p.has_checked_checkfree = true; }
    if wout.saw_inline_checkfree { p.saw_inline_checkfree = true; }

    var pending_demands: ParDemand[>..] = [];
    for ri in 0..n_res {
        let r: const ParFnResult& = wout.results[ri];
        if r.status == PAR_STATUS_BAIL_SERIAL {
            serial_fns.push(r.fn_node);
            continue;
        }
        if r.status == PAR_STATUS_BAIL_DEMAND {
            retry_fns.push(r.fn_node);
            for di in (r.dem_start as i64)..(r.dem_start as i64) + (r.dem_count as i64) {
                pending_demands.push(wout.demands[di]);
            }
            continue;
        }
        if r.status != PAR_STATUS_OK { continue; }

        let sn0 = st_n_base[ri] as i64;
        let ss0 = st_s_base[ri] as i64;
        let dk = dst_tok_base[ri] as i64;
        let n0 = r.n0 as i64; let n1 = r.n1 as i64;
        let s0 = r.s0 as i64; let s1 = r.s1 as i64;
        let k0 = r.k0 as i64; let k1 = r.k1 as i64;

        base_c.expansion_nodes += r.exp_delta as i64;

        for ci in (r.called_start as i64)..(r.called_start as i64) + (r.called_count as i64) {
            all_called_from.push(r.fn_node);
            all_called_to.push(wout.called_fns[ci]);
        }
        for gi in (r.guse_start as i64)..(r.guse_start as i64) + (r.guse_count as i64) {
            let gu = wout.glob_uses[gi];
            let vi = gu.var_index as i64;
            let gtok = par_remap_i64(gu.tok as i64, k0, k1, dk);
            if vi >= 0 && vi < base_c.variables.len {
                if gu.kind == 3 {
                    if base_c.variables[vi].nonnegative_use >= 0 { diagnose(p, gtok, "writable reference may invalidate a comparison that relies on a non-negative binding"); }
                    if base_c.variables[vi].literal_use >= 0 { diagnose(p, gtok, "named constant is bound to a writable reference after a use depends on its initializer value"); }
                    if base_c.variables[vi].writable_use < 0 { base_c.variables[vi].writable_use = gtok; }
                } else if gu.kind == 2 {
                    if base_c.variables[vi].writable_use >= 0 { diagnose(p, gtok, "comparison relies on a non-negative binding already exposed through a writable reference"); }
                    if base_c.variables[vi].nonnegative_use < 0 { base_c.variables[vi].nonnegative_use = gtok; }
                } else {
                    if base_c.variables[vi].writable_use >= 0 {
                        if gu.kind == 0 { diagnose(p, gtok, "use as a literal depends on a named constant bound to a writable reference"); }
                        else { diagnose(p, gtok, "compile-time constant depends on a binding taken by writable reference"); }
                    }
                    if base_c.variables[vi].literal_use < 0 { base_c.variables[vi].literal_use = gtok; }
                }
            }
        }
        for ii in (r.init_start as i64)..(r.init_start as i64) + (r.init_count as i64) {
            let ic = wout.init_checks[ii];
            all_init_checks.push(ParInitCheck {
                record: par_remap_node_with_map(ic.record as i64, n0, n1, node_map, sn0) as i32,
                first: ic.first,
                tok: par_remap_i64(ic.tok as i64, k0, k1, dk) as i32,
            });
        }
        var defers = base_c.defers;
        for di in (r.def_start as i64)..(r.def_start as i64) + (r.def_count as i64) {
            let val = par_remap_node_with_map(wout.defers[di] as i64, n0, n1, node_map, sn0);
            check_list_push(base_c, defers, val);
        }
        base_c.defers = defers;
        var dmens = base_c.defer_mentions;
        let mcnt = (r.dmen_count as i64) / 2;
        for mi in 0..mcnt {
            let dnode = par_remap_node_with_map(wout.defer_mentions[(r.dmen_start as i64) + 2 * mi] as i64, n0, n1, node_map, sn0);
            let dsym = par_remap_sym_with_map(wout.defer_mentions[(r.dmen_start as i64) + 2 * mi + 1] as i64, s0, s1, sym_map, ss0);
            check_list_push(base_c, dmens, dnode);
            check_list_push(base_c, dmens, dsym);
        }
        base_c.defer_mentions = dmens;

        for ti in (r.tcol_start as i64)..(r.tcol_start as i64) + (r.tcol_count as i64) {
            let tc = wout.token_columns[ti];
            p.token_columns.push(TokenColumn {
                token: par_remap_i64(tc.token as i64, k0, k1, dk) as i32,
                column: tc.column,
            });
        }

        if keep_full_snap {
            // Hold snapshots & diagnostics until exact reachability BFS confirms this fn is reached.
            let hs_ns = held_snap_ids.len as i32;
            for si in (r.snap_start as i64)..(r.snap_start as i64) + (r.snap_count as i64) {
                held_snap_ids.push(wout.snap_ids[si]);
                held_snap_nodes.push(wout.snap_nodes[si]);
                held_snap_direct.push(wout.snap_extra_direct[si]);
            }
            let hd0 = held_diags.len as i32;
            for di in (r.diag_start as i64)..(r.diag_start as i64) + (r.diag_count as i64) {
                let dd = wout.diags[di];
                let ms = held_msgs.len as i32;
                held_msgs.append(wout.msgs[dd.msg_start..dd.msg_start + dd.msg_len]);
                held_diags.push(ParDiagRecord { source: dd.source, start: dd.start, end: dd.end, msg_start: ms, msg_len: dd.msg_len, severity: dd.severity });
            }
            let hw0 = held_warns.len as i32;
            for wi in (r.warn_start as i64)..(r.warn_start as i64) + (r.warn_count as i64) {
                let ww = wout.warns[wi];
                let ms = held_msgs.len as i32;
                held_msgs.append(wout.msgs[ww.msg_start..ww.msg_start + ww.msg_len]);
                held_warns.push(ParDiagRecord { source: ww.source, start: ww.start, end: ww.end, msg_start: ms, msg_len: ww.msg_len, severity: ww.severity });
            }
            held_snaps.push(ParHeldSnap {
                fn_node: r.fn_node, node_start: hs_ns, node_count: r.snap_count,
                diag_start: hd0, diag_count: r.diag_count,
                warn_start: hw0, warn_count: r.warn_count,
            });
        } else {
            for di in (r.diag_start as i64)..(r.diag_start as i64) + (r.diag_count as i64) {
                let dd = wout.diags[di];
                record_diagnostic(p, p.diagnostics, dd.source as i64, dd.start as i64, dd.end as i64,
                                  wout.msgs[dd.msg_start..dd.msg_start + dd.msg_len], dd.severity as i64);
            }
            for wi in (r.warn_start as i64)..(r.warn_start as i64) + (r.warn_count as i64) {
                let ww = wout.warns[wi];
                record_diagnostic(p, p.warnings, ww.source as i64, ww.start as i64, ww.end as i64,
                                  wout.msgs[ww.msg_start..ww.msg_start + ww.msg_len], ww.severity as i64);
            }
        }
    }

    // Materialize unique BAIL_DEMAND items in canonical order so retry_fns hit 100% cache in the next wave!
    if pending_demands.len > 0 {
        let saved_p1a = base_c.par_phase1a;
        let saved_bn = p.par_base_nodes;
        base_c.par_phase1a = true;
        p.par_base_nodes = base_nodes;
        base_c.par_called_fns.clear();
        for d in pending_demands {
            if d.kind == PAR_DEMAND_NOMINAL {
                var first: i64 = -1; var last: i64 = -1;
                for ai in 0..(d.arg_count as i64) {
                    let ty = par_materialize_demand_type(p, wout.demand_type_pool, wout.demand_types[(d.arg_start as i64) + ai]);
                    let anode = new_node(p, N_TYPE_ARG, d.tok as i64);
                    p.nodes[anode].type_id = ty as i32;
                    if first < 0 { first = anode; } else { p.nodes[last].next = anode as i32; }
                    last = anode;
                }
                let inst_ty = check_nominal_instance(p, base_c, d.decl as i64, first, d.tok as i64);
                if inst_ty >= 0 { check_layout_nominal(p, base_c, inst_ty); }
            } else if d.kind == PAR_DEMAND_SPEC {
                var bindings = CheckList {};
                for ai in 0..(d.arg_count as i64) {
                    let idx = (d.arg_start as i64) + ai;
                    let ty = par_materialize_demand_type(p, wout.demand_type_pool, wout.demand_types[idx]);
                    check_binding_push(base_c, bindings, TypeBinding {
                        parameter: wout.demand_params[idx], value: ty, literal: wout.demand_lits[idx],
                    });
                }
                base_c.par_root_fn = -1;
                check_specialize_function(p, base_c, d.decl as i64, bindings, d.tok as i64);
            } else if d.kind == PAR_DEMAND_OP {
                let lf = par_materialize_demand_type(p, wout.demand_type_pool, d.op_left as i64);
                let rf = if d.op_right >= 0 || d.op_right <= -10 { par_materialize_demand_type(p, wout.demand_type_pool, d.op_right as i64) } else { -1 };
                let rt = par_materialize_demand_type(p, wout.demand_type_pool, d.op_res as i64);
                let op = d.op_kind as i64;
                var found: i64 = -1;
                for cand in base_c.operation_functions {
                    let cn: const Node& = p.nodes[cand];
                    if cn.kind != (N_FUNCTION as i32) || (cn.flags & F_SYNTHETIC) == 0 || (cn.aux as i64) != op || cn.first < 0 { continue; }
                    let p1 = cn.first as i64; let p2 = p.nodes[p1].next as i64;
                    if !check_same_type(p, p.nodes[p1].type_id as i64, lf) { continue; }
                    if rf < 0 && p2 < 0 || rf >= 0 && p2 >= 0 && check_same_type(p, p.nodes[p2].type_id as i64, rf) { found = cand; break; }
                }
                if found < 0 {
                    found = operation_function(p, lf, rf, rt, op, d.tok as i64);
                    base_c.operation_functions.push(found);
                    p.nodes[found].scope = 0;
                    let saved_fn = base_c.function_node; base_c.function_node = -1;
                    check_declare(p, base_c, found, 0);
                    base_c.function_node = saved_fn;
                    base_c.par_root_fn = found;
                    check_function(p, base_c, found);
                }
            }
        }
        base_c.par_phase1a = saved_p1a;
        p.par_base_nodes = saved_bn;
    }

    // Sync type index & warm properties for any types added during Step 2.2 / 2.3 / demands!
    par_prewarm_caches(p, base_c, base_types);
}

// ---------------------------------------------------------------------------
// Post-wave exact reachability BFS, Tarjan F_RECURSIVE check, deferred init checks
// ---------------------------------------------------------------------------

fn par_scan_checked_callees(p: const Program&, root_fn: i64, out: i32[>..]&) {
    let body = p.nodes[root_fn].right as i64;
    if body < 0 { return; }
    var work: i64[>..] = [body];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n: const Node& = p.nodes[id];
        if id != body && n.next >= 0 { work.push(n.next as i64); }
        if n.kind == N_IMPORT || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_PATTERN { continue; }
        if n.kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            var arm = n.third as i64;
            while arm >= 0 {
                let sym = p.nodes[arm].symbol as i64;
                if sym >= 0 && sym < p.symbols.len && (p.symbols[sym].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && p.symbols[sym].node >= 0 {
                    out.push(p.symbols[sym].node as i32);
                }
                arm = p.nodes[arm].next as i64;
            }
        } else if (n.kind == N_CALL || n.kind == N_NAME) && n.symbol >= 0 && (n.symbol as i64) < p.symbols.len {
            let s: const Symbol& = p.symbols[n.symbol];
            if (s.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && s.node >= 0 &&
               (p.nodes[s.node].kind == N_FUNCTION || p.nodes[s.node].kind == N_FUNCTION_VALUE) {
                out.push(s.node as i32);
            }
        }
        if n.first >= 0 { work.push(n.first as i64); }
        if n.left >= 0 { work.push(n.left as i64); }
        if n.right >= 0 { work.push(n.right as i64); }
        if n.third >= 0 { work.push(n.third as i64); }
    }
}

// Combined single-pass forward AST callee & function-ref walk:
// positive entries = direct N_CALL edges (used by BOTH reachability and recursion DFS);
// negative entries (-target - 2) = N_NAME / nested function-ref edges (reachability only).
recursive fn par_collect_edges_forward(p: const Program&, node: i64, is_root: bool, in_nested: bool, out: i32[>..]&) {
    if node < 0 { return; }
    let n: const Node& = p.nodes[node];
    let k = n.kind as i64;
    if k == N_IMPORT || k == N_STRUCT || k == N_ENUM || k == N_ALIAS || k == N_PATTERN {
        if !is_root && n.next >= 0 { par_collect_edges_forward(p, n.next as i64, false, in_nested, out); }
        return;
    }
    if k == N_FUNCTION || k == N_FUNCTION_VALUE {
        // Nested function body: scan for reachability edges only (not direct caller recursion edges).
        par_collect_edges_forward(p, n.right as i64, true, true, out);
        if !is_root && n.next >= 0 { par_collect_edges_forward(p, n.next as i64, false, in_nested, out); }
        return;
    }
    if k == N_CALL {
        par_collect_edges_forward(p, n.first as i64, false, in_nested, out);
        par_collect_edges_forward(p, n.left as i64, false, in_nested, out);
        if (n.flags & F_DISPATCH) != 0 {
            var arm = n.third as i64;
            while arm >= 0 {
                let sym = p.nodes[arm].symbol as i64;
                if sym >= 0 && sym < p.symbols.len && (p.symbols[sym].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && p.symbols[sym].node >= 0 {
                    let tgt = p.symbols[sym].node;
                    out.push(if in_nested { (-tgt - 2) as i32 } else { tgt as i32 });
                }
                arm = p.nodes[arm].next as i64;
            }
        } else {
            if n.symbol >= 0 && (n.symbol as i64) < p.symbols.len && (p.symbols[n.symbol].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && p.symbols[n.symbol].node >= 0 {
                let tgt = p.symbols[n.symbol].node;
                out.push(if in_nested { (-tgt - 2) as i32 } else { tgt as i32 });
            }
            par_collect_edges_forward(p, n.third as i64, false, in_nested, out);
        }
    } else {
        if k == N_NAME && n.symbol >= 0 && (n.symbol as i64) < p.symbols.len {
            let s: const Symbol& = p.symbols[n.symbol];
            if (s.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && s.node >= 0 &&
               (p.nodes[s.node].kind == (N_FUNCTION as i32) || p.nodes[s.node].kind == (N_FUNCTION_VALUE as i32)) {
                out.push((-s.node - 2) as i32);
            }
        }
        par_collect_edges_forward(p, n.first as i64, false, in_nested, out);
        par_collect_edges_forward(p, n.left as i64, false, in_nested, out);
        par_collect_edges_forward(p, n.right as i64, false, in_nested, out);
        par_collect_edges_forward(p, n.third as i64, false, in_nested, out);
    }
    if !is_root && n.next >= 0 { par_collect_edges_forward(p, n.next as i64, false, in_nested, out); }
}

fn par_check_recursion_dfs_cached(p: Program&, roots: const i32[:],
                                  edge_start: const i32[:], edge_end: const i32[:], edges: const i32[:]) {
    let n_nodes = p.nodes.len;
    var visited: bool[>..] = []; visited.resize(n_nodes, false);
    var active: bool[>..] = []; active.resize(n_nodes, false);
    var stack_fn: i32[>..] = [];
    var stack_ei: i32[>..] = [];

    for r32 in roots {
        let r = r32 as i64;
        if r < 0 || r >= n_nodes || visited[r] || r >= edge_start.len || edge_start[r] < 0 { continue; }
        visited[r] = true; active[r] = true;
        stack_fn.push(r32); stack_ei.push(edge_start[r]);

        while stack_fn.len > 0 {
            let top = stack_fn.len - 1;
            let u = stack_fn[top] as i64;
            let ei = stack_ei[top] as i64;
            if ei < (edge_end[u] as i64) {
                stack_ei[top] = (ei + 1) as i32;
                let raw = edges[ei] as i64;
                if raw < 0 { continue; } // Non-call reference edge (reachability only).
                let v = raw;
                if v >= n_nodes { continue; }
                if active[v] {
                    if (p.nodes[v].flags & F_RECURSIVE) == 0 {
                        diagnose(p, p.nodes[v].token as i64, "recursive cycle requires recursive declarations");
                    }
                    continue;
                }
                if visited[v] || v >= edge_start.len || edge_start[v] < 0 { continue; }
                visited[v] = true; active[v] = true;
                stack_fn.push(v as i32); stack_ei.push(edge_start[v]);
            } else {
                active[u] = false;
                stack_fn.pop(); stack_ei.pop();
            }
        }
    }
}

fn par_run_deferred_init_checks(p: Program&, c: Checker&, checks: const ParInitCheck[:]) {
    for ic in checks {
        let node = ic.record as i64;
        let first = ic.first as i64;
        let n_tok = ic.tok as i64;
        let source_order = p.nodes[node].right as i64;
        var a = source_order;
        while a >= 0 {
            var b = p.nodes[a].next as i64;
            while b >= 0 {
                let high = p.nodes[a].integer; let low = p.nodes[b].integer;
                if high > low {
                    var safe = true; var field = first; var ordinal = 0; var low_field = -1;
                    while field >= 0 && ordinal <= high {
                        var test = ordinal == low || ordinal == high;
                        if ordinal > low && ordinal < high {
                            var supplied = false; var source = source_order;
                            while source >= 0 { if p.nodes[source].integer == ordinal { supplied = true; break; } source = p.nodes[source].next as i64; }
                            test = !supplied;
                        }
                        if ordinal == low { low_field = field; }
                        if test && (p.nodes[field].flags & F_PAD) == 0 && !check_init_field_safe(p, c, node, field) { safe = false; }
                        field = p.nodes[field].next as i64; ordinal += 1;
                    }
                    if !safe {
                        let init = check_init_binding(p, node, low_field); var token = n_tok; if init >= 0 { token = p.nodes[init].token as i64; }
                        diagnose(p, token, "field initializers must follow declaration order: reordering may cross a side effect, runtime check, or nonlocal exit");
                    }
                }
                b = p.nodes[b].next as i64;
            }
            a = p.nodes[a].next as i64;
        }
    }
}

// ---------------------------------------------------------------------------
// Top-level Parallel Body Typechecking Orchestrator
// ---------------------------------------------------------------------------

fn check_program_bodies_parallel(p: Program&, c: Checker&, declarations: i64) -> bool {
    var stats_env: u8[>..] = [];
    let print_stats = env("GOOSEW_PAR_STATS", stats_env) && stats_env.len > 0 && stats_env[0] != '0';
    let t_p0 = clock_ns();

    // 1. Jobs-independent eligibility gate.
    if watch_active || c.optional_globals || p.diagnostics.len > 0 {
        if print_stats { write_stderr("[par-tc] skip: watch/opt_glob/diag\n"); }
        return false;
    }
    for t in p.types {
        if t.kind == TY_ARRAY && t.element < 0 {
            if print_stats { write_stderr("[par-tc] skip: pending_global_array\n"); }
            return false;
        }
    }
    var concrete_count: i64 = 0;
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if (s.flags & (S_GLOBAL | S_MUTABLE)) == (S_GLOBAL | S_MUTABLE) && s.type_id >= 0 &&
           (p.types[s.type_id].kind == TY_REF || p.types[s.type_id].kind == TY_SLICE) {
            if print_stats { write_stderr("[par-tc] skip: mut_ref_global\n"); }
            return false;
        }
        if s.node >= 0 && p.nodes[s.node].kind == (N_FUNCTION as i32) {
            let n: const Node& = p.nodes[s.node];
            if n.right >= 0 && (n.flags & (F_GENERIC | F_CHECKED)) == 0 && !library_node(p, s.node) {
                concrete_count += 1;
            }
        }
    }
    if concrete_count < PAR_MIN_CANDIDATES {
        if print_stats { write_stderr("[par-tc] skip: too_few_fns\n"); }
        return false;
    }

    // 2. Collect roots and validate main (mirrors check_program_bodies_serial exactly).
    var glob_init_reached: bool[>..] = [];
    glob_init_reached.resize(p.nodes.len, false);
    for id in 0..p.nodes.len {
        if p.nodes[id].kind == (N_FUNCTION as i32) && (p.nodes[id].flags & F_REACHABLE) != 0 {
            glob_init_reached[id] = true;
        }
    }

    var roots: i32[>..] = [];
    var main_symbol: i64 = -1;
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.node < 0 || p.nodes[s.node].kind != (N_FUNCTION as i32) { continue; }
        let n: const Node& = p.nodes[s.node];
        if s.scope == 0 && token_is(p, s.name_token, "main") {
            if main_symbol >= 0 { diagnose(p, n.token as i64, "main cannot be overloaded"); }
            main_symbol = i;
        }
        if (n.flags & F_EXPORT) != 0 || p.library && !p.reachable_program && (n.flags & F_GENERIC) == 0 {
            roots.push(s.node as i32);
        }
    }
    if main_symbol < 0 {
        var declares_main = false;
        for symbol in p.symbols {
            if (symbol.flags & S_FUNCTION) != 0 && symbol.owner < 0 && token_is(p, symbol.name_token, "main") { declares_main = true; break; }
        }
        if !p.library && !p.c_host && !(p.check_only && !declares_main) { diagnose(p, -1, "program requires fn main()"); }
    } else {
        let main = p.symbols[main_symbol].node;
        if p.nodes[main].first >= 0 || (p.nodes[main].flags & F_GENERIC) != 0 {
            diagnose(p, p.nodes[main].token as i64, "main must be nongeneric and take no parameters");
        }
        roots.push(main as i32);
        p.entry = main;
    }
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.node < 0 { continue; }
        let n: const Node& = p.nodes[s.node];
        if n.kind == (N_FUNCTION as i32) && (n.flags & (F_THREAD | F_GENERIC)) == F_THREAD {
            roots.push(s.node as i32);
        }
    }
    for id in 0..glob_init_reached.len {
        if glob_init_reached[id] { roots.push(id as i32); }
    }

    // 3. Prepare library function signatures so workers never bail calling stdlib!
    let diag0 = p.diagnostics.len;
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.node < 0 { continue; }
        let n: const Node& = p.nodes[s.node];
        if n.kind == (N_FUNCTION as i32) && library_node(p, s.node) && n.type_id < 0 {
            c.scope = s.scope;
            check_prepare_function(p, c, s.node);
        }
    }
    c.scope = 0;
    if p.diagnostics.len > diag0 {
        // Unexpected library signature error: stay serial for exact ordering.
        return false;
    }

    // 4. Pre-warm shared read-only caches (format hooks, components, type index, properties, enum cache).
    check_has_format_hooks(p, c);
    while c.format_symbol_scan < p.symbols.len {
        if token_is(p, p.symbols[c.format_symbol_scan].name_token, "format") {
            c.format_symbols.push(c.format_symbol_scan);
        }
        c.format_symbol_scan += 1;
    }
    for sym in c.component_symbols { check_resolve_component(p, sym); }
    par_prewarm_caches(p, c, 12);

    // 5. Phase 0: Classify all top-level functions (summary producers vs independent bodies).
    let n_nodes0 = p.nodes.len;
    c.par_fn_summary_flags.clear();
    c.par_fn_summary_flags.resize(n_nodes0, 0);

    var top_fns: i32[>..] = [];
    var div_keys: i64[>..] = [];
    var nonloc_keys: i64[>..] = [];
    var empty_keys: i64[0] = [];
    var c_ret_inf: i64 = 0; var c_ret_ref: i64 = 0; var c_div: i64 = 0; var c_nonloc: i64 = 0;

    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.node < 0 || p.nodes[s.node].kind != (N_FUNCTION as i32) { continue; }
        let fn_node = s.node;
        top_fns.push(fn_node as i32);
        let n: const Node& = p.nodes[fn_node];
        if n.right < 0 || (n.flags & F_CHECKED) != 0 { continue; }

        let is_lib = library_node(p, fn_node);
        let is_gen = (n.flags & F_GENERIC) != 0;
        var fl: u8 = 0;

        if !is_lib {
            var has_val_ret = false; var has_direct_ret = false;
            var has_nonloc_ret = false; var has_div_cand = false;
            par_scan_body_props(p, n.right as i64, has_val_ret, has_direct_ret, has_nonloc_ret, has_div_cand);

            if n.type_id < 0 {
                fl |= PAR_FN_SUMMARY;
            } else {
                let ret_ty = p.types[n.type_id].element;
                if n.left < 0 {
                    if !has_val_ret {
                        if !is_gen && ret_ty < 0 {
                            p.types[n.type_id].element = TYPE_VOID;
                            type_reindex(p, n.type_id as i64);
                        }
                    } else {
                        fl |= PAR_FN_SUMMARY;
                        if !is_gen { c_ret_inf += 1; }
                    }
                } else if ret_ty >= 0 && check_contains_refs(p, ret_ty, 0) {
                    fl |= PAR_FN_SUMMARY;
                    if !is_gen { c_ret_ref += 1; }
                }
            }
            if has_nonloc_ret {
                fl |= PAR_FN_SUMMARY | PAR_FN_MAY_NONLOCAL;
                if !is_gen { c_nonloc += 1; }
                let key = token_ident_key_ro(p, n.token as i64);
                if !par_key_in_set(nonloc_keys, key) { nonloc_keys.push(key); }
            }
            if has_div_cand && !has_direct_ret && par_stmt_may_diverge(p, n.right as i64, empty_keys) {
                fl |= PAR_FN_SUMMARY | PAR_FN_MAY_DIVERGE;
                if !is_gen { c_div += 1; }
                let key = token_ident_key_ro(p, n.token as i64);
                if !par_key_in_set(div_keys, key) { div_keys.push(key); }
            }
        } else {
            if n.type_id < 0 || (p.nodes[n.right].flags & F_DEFERRED) != 0 { fl |= PAR_FN_SUMMARY; }
            else {
                let ret_ty = p.types[n.type_id].element;
                if n.left < 0 || (ret_ty >= 0 && check_contains_refs(p, ret_ty, 0)) { fl |= PAR_FN_SUMMARY; }
            }
        }
        c.par_fn_summary_flags[fn_node] = fl;
    }

    // Fixed-point transitive propagation for MAY_DIVERGE / MAY_NONLOCAL.
    var prop_round: i64 = 0;
    while prop_round < 8 && (div_keys.len > 0 || nonloc_keys.len > 0) {
        var changed = false;
        for fn32 in top_fns {
            let fn_node = fn32 as i64;
            let n: const Node& = p.nodes[fn_node];
            if n.right < 0 || library_node(p, fn_node) { continue; }
            var fl = c.par_fn_summary_flags[fn_node];
            if (fl & PAR_FN_MAY_NONLOCAL) == 0 && nonloc_keys.len > 0 && par_body_mentions_key(p, n.right as i64, nonloc_keys) {
                fl |= PAR_FN_SUMMARY | PAR_FN_MAY_NONLOCAL;
                c.par_fn_summary_flags[fn_node] = fl;
                let key = token_ident_key_ro(p, n.token as i64);
                if !par_key_in_set(nonloc_keys, key) { nonloc_keys.push(key); }
                changed = true;
            }
            if (fl & PAR_FN_MAY_DIVERGE) == 0 && div_keys.len > 0 && !par_body_has_direct_return(p, n.right as i64) &&
               par_stmt_may_diverge(p, n.right as i64, div_keys) {
                fl |= PAR_FN_SUMMARY | PAR_FN_MAY_DIVERGE;
                c.par_fn_summary_flags[fn_node] = fl;
                let key = token_ident_key_ro(p, n.token as i64);
                if !par_key_in_set(div_keys, key) { div_keys.push(key); }
                changed = true;
            }
        }
        if !changed { break; }
        prop_round += 1;
    }

    // Syntactic reachability BFS only needed in --reachable-program / c_host modes;
    // in normal mode check_unreached checks every non-library concrete function anyway.
    let need_syn_reach = p.reachable_program || p.c_host;
    var syn_reach: bool[>..] = [];
    syn_reach.resize(n_nodes0, !need_syn_reach);
    if need_syn_reach {
        var nm = ParNameMap {};
        par_namemap_build(p, top_fns, nm);
        var bfs_q: i32[>..] = [];
        for r32 in roots {
            let r = r32 as i64;
            if r >= 0 && r < n_nodes0 && !syn_reach[r] { syn_reach[r] = true; bfs_q.push(r32); }
        }
        if c.has_format_hooks {
            for fsym in c.format_symbols {
                let fnode = p.symbols[fsym].node;
                if fnode >= 0 && fnode < n_nodes0 && !syn_reach[fnode] { syn_reach[fnode] = true; bfs_q.push(fnode as i32); }
            }
        }
        for i in 0..declarations {
            let s: const Symbol& = p.symbols[i];
            if s.node < 0 { continue; }
            let n: const Node& = p.nodes[s.node];
            if n.kind == (N_STRUCT as i32) {
                var fld = n.first as i64;
                while fld >= 0 {
                    if p.nodes[fld].right >= 0 { par_syntactic_scan_refs(p, p.nodes[fld].right as i64, false, nm, syn_reach, bfs_q); }
                    fld = p.nodes[fld].next as i64;
                }
            } else if n.kind == (N_ENUM as i32) {
                var vr = n.first as i64;
                while vr >= 0 {
                    var fld = p.nodes[vr].first as i64;
                    while fld >= 0 {
                        if p.nodes[fld].right >= 0 { par_syntactic_scan_refs(p, p.nodes[fld].right as i64, false, nm, syn_reach, bfs_q); }
                        fld = p.nodes[fld].next as i64;
                    }
                    vr = p.nodes[vr].next as i64;
                }
            }
        }
        var bfs_at: i64 = 0;
        while bfs_at < bfs_q.len {
            let fnode = bfs_q[bfs_at] as i64; bfs_at += 1;
            let fn_n: const Node& = p.nodes[fnode];
            if fn_n.right >= 0 && (p.nodes[fn_n.right].flags & F_DEFERRED) == 0 {
                par_syntactic_scan_refs(p, fn_n.right as i64, false, nm, syn_reach, bfs_q);
            }
            var pm = fn_n.first as i64;
            while pm >= 0 {
                if p.nodes[pm].right >= 0 { par_syntactic_scan_refs(p, p.nodes[pm].right as i64, false, nm, syn_reach, bfs_q); }
                pm = p.nodes[pm].next as i64;
            }
        }
    } else {
        // Guard against unreached top-level functions containing a foreign nonlocal return.
        for fn32 in top_fns {
            let fn_node = fn32 as i64;
            if (c.par_fn_summary_flags[fn_node] & PAR_FN_MAY_NONLOCAL) != 0 && check_foreign_return(p, fn_node) {
                syn_reach[fn_node] = false;
            }
        }
    }

    // Pre-record check_function_syntax for all non-generic non-library concrete fns.
    for fn32 in top_fns {
        let fn_node = fn32 as i64;
        let n: const Node& = p.nodes[fn_node];
        if n.right >= 0 && (n.flags & (F_GENERIC | F_CHECKED)) == 0 && !library_node(p, fn_node) {
            check_function_syntax(p, c, fn_node);
        }
    }

    // 6. Phase 1A: Check syntactically-reachable concrete non-library SUMMARY_PRODUCERS serially
    // with par_phase1a = true so they never recurse into INDEPENDENT_BODIES!
    let t_p1a = clock_ns();
    var p1a_count: i64 = 0;
    var all_called_from: i32[>..] = [];
    var all_called_to: i32[>..] = [];
    c.par_phase1a = true;
    p.par_base_nodes = n_nodes0;
    for fn32 in top_fns {
        let fn_node = fn32 as i64;
        if !syn_reach[fn_node] { continue; }
        let n: const Node& = p.nodes[fn_node];
        if n.right < 0 || (n.flags & (F_GENERIC | F_CHECKED)) != 0 || library_node(p, fn_node) { continue; }
        if (c.par_fn_summary_flags[fn_node] & PAR_FN_SUMMARY) == 0 { continue; }
        // Never check nonlocal-return callers at top level; they must be checked from their target root in Step 9.
        if (c.par_fn_summary_flags[fn_node] & PAR_FN_MAY_NONLOCAL) != 0 { continue; }
        p1a_count += 1;
        c.par_root_fn = fn_node;
        c.par_called_fns.clear();
        check_function(p, c, fn_node);
        for callee32 in c.par_called_fns {
            all_called_from.push(fn32);
            all_called_to.push(callee32);
        }
    }
    c.par_phase1a = false;
    c.par_root_fn = -1;
    // Pre-warm any types created during Phase 1A.
    par_prewarm_caches(p, c, 12);
    let t_p1b = clock_ns();

    // 7. Phase 1B & 1C: Parallel waves over INDEPENDENT_BODIES, retries, and materialized specs!
    let keep_full_snap = p.reachable_program || p.c_host;
    var wave_fns: i32[>..] = [];
    for fn32 in top_fns {
        let fn_node = fn32 as i64;
        if !syn_reach[fn_node] { continue; }
        let n: const Node& = p.nodes[fn_node];
        if n.right < 0 || (n.flags & (F_GENERIC | F_CHECKED)) != 0 || library_node(p, fn_node) { continue; }
        if (c.par_fn_summary_flags[fn_node] & PAR_FN_SUMMARY) != 0 { continue; }
        wave_fns.push(fn32);
    }

    var all_init_checks: ParInitCheck[>..] = [];
    var serial_fns: i32[>..] = [];
    var held_snaps: ParHeldSnap[>..] = [];
    var held_snap_ids: i32[>..] = [];
    var held_snap_nodes: Node[>..] = [];
    var held_snap_direct: i32[>..] = [];
    var held_diags: ParDiagRecord[>..] = [];
    var held_warns: ParDiagRecord[>..] = [];
    var held_msgs: u8[>..] = [];

    var wave: i64 = 0;
    var wave0_len: i64 = wave_fns.len;
    var total_wave_retries: i64 = 0;
    var total_wave_specs: i64 = 0;
    while wave_fns.len >= 16 && wave < PAR_MAX_WAVES {
        // Grow par_fn_summary_flags to cover any new materialized specializations.
        if c.par_fn_summary_flags.len < p.nodes.len { c.par_fn_summary_flags.resize(p.nodes.len, 0); }
        var retry_fns: i32[>..] = [];
        var next_specs: i32[>..] = [];
        let tw0 = clock_ns();
        let wlen = wave_fns.len;
        let ser0 = serial_fns.len;
        par_run_wave(p, c, wave_fns, keep_full_snap,
                     retry_fns, next_specs, serial_fns,
                     all_called_from, all_called_to, all_init_checks,
                     held_snaps, held_snap_ids, held_snap_nodes, held_snap_direct,
                     held_diags, held_warns, held_msgs);
        let tw1 = clock_ns();
        if print_stats {
            var msg: u8[>..] = [];
            msg.append("[par-tc] wave="); msg.format(wave);
            msg.append(" fns="); msg.format(wlen);
            msg.append(" retry="); msg.format(retry_fns.len);
            msg.append(" specs="); msg.format(next_specs.len);
            msg.append(" bail_ser="); msg.format(serial_fns.len - ser0);
            msg.append(" ms="); msg.format((tw1 - tw0) / 1000000);
            msg.push('\n');
            write_stderr(msg);
        }
        total_wave_retries += retry_fns.len;
        total_wave_specs += next_specs.len;
        wave_fns.clear();
        for f in retry_fns {
            if (p.nodes[f].flags & F_CHECKED) == 0 { wave_fns.push(f); }
        }
        for f in next_specs {
            if (p.nodes[f].flags & F_CHECKED) == 0 { wave_fns.push(f); }
        }
        wave += 1;
    }
    for f in wave_fns {
        if (p.nodes[f].flags & F_CHECKED) == 0 { serial_fns.push(f); }
    }

    // 8. Remaining unchecked functions (including bailed/nonlocal/specialized fns) are checked
    // in exact reachability order by Step 9 (exact_vis BFS) and Step 12 (check_unreached).
    let t_ser = clock_ns();
    let ser_total = serial_fns.len;
    let t_post = clock_ns();

    // 9. Exact post-wave reachability BFS from true roots.
    // Clear F_REACHABLE on all non-global-init functions first so F_REACHABLE is 100% exact!
    for id in 0..p.nodes.len {
        if p.nodes[id].kind == (N_FUNCTION as i32) {
            if id >= glob_init_reached.len || !glob_init_reached[id] {
                p.nodes[id].flags &= ~F_REACHABLE;
            }
        }
    }
    var exact_vis: bool[>..] = [];
    exact_vis.resize(p.nodes.len, false);
    var edge_start: i32[>..] = []; edge_start.resize(p.nodes.len, -1);
    var edge_end: i32[>..] = []; edge_end.resize(p.nodes.len, -1);
    var edges: i32[>..] = [];
    var eq: i32[>..] = [];
    for r32 in roots {
        let r = r32 as i64;
        if r >= 0 && r < p.nodes.len && !exact_vis[r] { exact_vis[r] = true; eq.push(r32); }
    }
    var eq_at: i64 = 0;
    while eq_at < eq.len {
        let fnode = eq[eq_at] as i64; eq_at += 1;
        if (p.nodes[fnode].flags & F_GENERIC) != 0 { continue; }
        if (p.nodes[fnode].flags & F_CHECKED) == 0 {
            check_function(p, c, fnode);
            if exact_vis.len < p.nodes.len {
                exact_vis.resize(p.nodes.len, false);
                edge_start.resize(p.nodes.len, -1);
                edge_end.resize(p.nodes.len, -1);
            }
        }
        p.nodes[fnode].flags |= F_REACHABLE;
        let es = edges.len as i32;
        if p.nodes[fnode].right >= 0 {
            par_collect_edges_forward(p, p.nodes[fnode].right as i64, true, false, edges);
        }
        let ee = edges.len as i32;
        edge_start[fnode] = es; edge_end[fnode] = ee;
        for ei in (es as i64)..(ee as i64) {
            let raw = edges[ei] as i64;
            let cn = if raw >= 0 { raw } else { -raw - 2 };
            if cn >= 0 && cn < exact_vis.len && !exact_vis[cn] && (p.nodes[cn].flags & F_GENERIC) == 0 {
                exact_vis[cn] = true;
                eq.push(cn as i32);
            }
        }
    }

    // Commit held diagnostics for truly reached fns, and roll back speculatively-checked unreached fns!
    if keep_full_snap {
        var empty_i32: i32[0] = [];
        var empty_i64: i64[0] = [];
        for hs in held_snaps {
            let fn_node = hs.fn_node as i64;
            if fn_node < exact_vis.len && exact_vis[fn_node] {
                for di in (hs.diag_start as i64)..(hs.diag_start as i64) + (hs.diag_count as i64) {
                    let dd = held_diags[di];
                    record_diagnostic(p, p.diagnostics, dd.source as i64, dd.start as i64, dd.end as i64,
                                      held_msgs[dd.msg_start..dd.msg_start + dd.msg_len], dd.severity as i64);
                }
                for wi in (hs.warn_start as i64)..(hs.warn_start as i64) + (hs.warn_count as i64) {
                    let ww = held_warns[wi];
                    record_diagnostic(p, p.warnings, ww.source as i64, ww.start as i64, ww.end as i64,
                                      held_msgs[ww.msg_start..ww.msg_start + ww.msg_len], ww.severity as i64);
                }
            } else {
                // Speculatively checked unreached fn under --reachable-program / c_host: restore pristine AST.
                let ns = hs.node_start as i64;
                let nc = hs.node_count as i64;
                par_restore_fn_snap(p, held_snap_ids[ns..ns + nc], held_snap_nodes[ns..ns + nc],
                                    held_snap_direct[ns..ns + nc], empty_i32, empty_i64);
            }
        }
    }

    // 10. Exact DFS check from roots for mutual recursion cycles lacking `recursive` (reusing cached edges)!
    par_check_recursion_dfs_cached(p, roots, edge_start, edge_end, edges);

    // 11. Deferred check_init_safe for inverted record literal initializers!
    if all_init_checks.len > 0 {
        par_run_deferred_init_checks(p, c, all_init_checks);
    }

    // 12. Check any truly unreached non-library functions (diagnostic-only, exact serial semantics).
    check_unreached(p, c, declarations);
    if print_stats {
        let t_end = clock_ns();
        var msg: u8[>..] = [];
        msg.append("[par-tc] summary p0_ms="); msg.format((t_p1a - t_p0) / 1000000);
        msg.append(" p1a_fns="); msg.format(p1a_count);
        msg.append(" (inf="); msg.format(c_ret_inf);
        msg.append(",ref="); msg.format(c_ret_ref);
        msg.append(",div="); msg.format(c_div);
        msg.append(",nl="); msg.format(c_nonloc);
        msg.append(") p1a_ms="); msg.format((t_p1b - t_p1a) / 1000000);
        msg.append(" w0_fns="); msg.format(wave0_len);
        msg.append(" waves_ms="); msg.format((t_ser - t_p1b) / 1000000);
        msg.append(" ser_fns="); msg.format(ser_total);
        msg.append(" ser_ms="); msg.format((t_post - t_ser) / 1000000);
        msg.append(" post_ms="); msg.format((t_end - t_post) / 1000000);
        msg.push('\n');
        write_stderr(msg);
    }
    return true;
}

fn check_program_types_into_par(p: Program&, c: Checker&, declarations_only: bool, scope_parents: i64[>..]&, scope_depths: i64[>..]&,
                                scope_functions: i64[>..]&, pool_references: i64[>..]&) -> bool {
    let declarations = check_program_prepare(p, c, declarations_only);
    if declarations < 0 { return false; }
    if !check_program_bodies_parallel(p, c, declarations) {
        check_program_bodies_serial(p, c, declarations);
    }
    check_program_finish(p, c, scope_parents, scope_depths, scope_functions, pool_references);
    return true;
}

fn check_program_par(p: Program&, declarations_only: bool = false) {
    var scope_parents: i64[>..] = []; var scope_depths: i64[>..] = []; var scope_functions: i64[>..] = [];
    var pool_references: i64[>..] = [];
    var c = Checker {};
    if !check_program_types_into_par(p, c, declarations_only, scope_parents, scope_depths, scope_functions, pool_references) { return; }
    let lifetimes_started = clock_ns();
    check_lifetimes(p, scope_parents, scope_depths, scope_functions, pool_references);
    p.lifetime_ns = clock_ns() - lifetimes_started;
    if p.diagnostics.len == 0 { check_validate_thread_globals(p); }
    if watch_active && p.diagnostics.len > 0 {
        if watch_chk_was_priming { watch_chk_clear(); }
        else if watch_chk_was_replaying { watch_chk_rollback_replay(); }
    }
}
