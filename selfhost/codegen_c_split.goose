import model;
import std;
import cache;
import codegen_c_storage;

// Stable content-addressed split-unit C canonicalization (Batch 4B2).
// Rewrites per-unit C tokens so that editing one function keeps all other
// split units byte-for-byte identical, enabling content-addressed .o caching.

root struct CcSplitTable {
    fn_stable: u64[>..] = [],      // indexed by p.nodes id (0 if not emittable)
    fn_bucket: i32[>..] = [],      // indexed by emittable index
    glob_stable: u64[>..] = [],    // indexed by p.symbols id (0 if not global)
    num_buckets: i64 = 1,
}

root struct CcSplitUnitState {
    // Reused scratch arrays (reset in O(used) per unit).
    type_map: i32[>..] = [],       // raw tid -> local tid (-1 if unseen)
    types: i32[>..] = [],
    need: u16[>..] = [],           // helper bitmask per raw tid
    fn_seen: bool[>..] = [],       // indexed by p.nodes id
    fns: i32[>..] = [],
    glob_seen: bool[>..] = [],     // indexed by p.symbols id
    globs: i32[>..] = [],
    thunk_seen: bool[>..] = [],    // indexed by p.nodes id
    thunks: i32[>..] = [],
    ov_thunk_seen: bool[>..] = [], // indexed by p.nodes id
    ov_thunks: i32[>..] = [],
    po_seen: bool[>..] = [],       // indexed by p.symbols id
    pool_origins: i32[>..] = [],
    ib_seen: bool[>..] = [],       // indexed by p.symbols id
    image_bounds: i32[>..] = [],
    // Per-function local symbol map (reset in O(fn locals)).
    loc_map: i32[>..] = [],        // raw sym -> per-fn local ordinal (-1 if unseen)
    loc_syms: i32[>..] = [],
    // Detected per-unit optional runtime feature flags.
    has_dlopen: bool = false,
    has_relative: bool = false,
    has_pools: bool = false,
    has_slice_pool: bool = false,
    has_images: bool = false,
    has_runs: bool = false,
    has_cpool: bool = false,
    has_editor: bool = false,
    has_sha: bool = false,
    has_watch: bool = false,
    has_daemon: bool = false,
    has_wtime_aot: bool = false,
    has_gloc: bool = false,
}

fn cc_split_hex12(out: u8[>..]&, v: u64) {
    let digits = "0123456789abcdef";
    var sh: u64 = 44;
    for _ in 0..12 {
        out.push(digits[((v >> sh) & 15) as i64]);
        if sh >= 4 { sh -= 4; }
    }
}

inline fn cc_split_word(b: u8) -> bool {
    return b == '_' || b >= '0' && b <= '9' || b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z';
}

inline fn cc_split_match(buf: const u8[:], at: i64, to: i64, pat: const u8[:]) -> bool {
    if at + pat.len > to { return false; }
    for i in 0..pat.len { if buf[at + i] != pat[i] { return false; } }
    return true;
}

inline fn cc_split_digits(buf: const u8[:], at: i64, to: i64, limit: i64, end_out: i64&) -> i64 {
    if at >= to || buf[at] < '0' || buf[at] > '9' { return -1; }
    var v: i64 = 0;
    var i = at;
    while i < to && buf[i] >= '0' && buf[i] <= '9' {
        if v < limit { v = v * 10 + (buf[i] - '0'); }
        i++;
    }
    if v >= limit || (i < to && cc_split_word(buf[i])) { return -1; }
    end_out = i;
    return v;
}

fn cc_split_finish_u48(sp: CacheSponge256&) -> u64 {
    cache_sp_i64(sp, sp.words as! i64);
    sp.v2 ^= 0xff;
    cache_sip_round(sp);
    cache_sip_round(sp);
    cache_sip_round(sp);
    cache_sip_round(sp);
    let h = sp.v0 ^ sp.v1 ^ sp.v2 ^ sp.v3;
    let id = h & 0xffffffffffff;
    return if id == 0 { 1 } else { id };
}

recursive fn cc_split_hash_type(p: Program&, sp: CacheSponge256&, tid: i64, depth: i64) {
    if tid < 0 || tid >= p.types.len || depth > 10 { cache_sp_i64(sp, -1); return; }
    let t: const Type& = p.types[tid];
    cache_sp_i64(sp, t.kind);
    cache_sp_i64(sp, t.flags & (TF_UNSIGNED | TF_CONST | TF_OPTIONAL | F_REUSABLE | F_REUSABLE_SLICES | F_VARIABLE_MODE));
    cache_sp_i64(sp, t.count);
    cache_sp_i64(sp, t.array_kind);
    cache_sp_i64(sp, t.storage);
    cache_sp_i64(sp, t.length_storage);
    if t.kind == TY_ARRAY || t.kind == TY_REF || t.kind == TY_SLICE {
        cc_split_hash_type(p, sp, t.element, depth + 1);
    } else if t.kind == TY_FN {
        cc_split_hash_type(p, sp, t.element, depth + 1);
        var param = t.first;
        while param >= 0 {
            cc_split_hash_type(p, sp, p.nodes[param].type_id, depth + 1);
            param = p.nodes[param].next;
        }
        cache_sp_i64(sp, -2);
    } else if t.kind == TY_TUPLE {
        var field = t.first;
        while field >= 0 {
            cc_split_hash_type(p, sp, p.nodes[field].type_id, depth + 1);
            field = p.nodes[field].next;
        }
        cache_sp_i64(sp, -3);
    } else if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 {
        let dn: const Node& = p.nodes[t.declaration];
        if dn.token >= 0 && dn.token < p.tokens.len {
            let tok: const Token& = p.tokens[dn.token];
            let sid: i64 = tok.source;
            if sid < p.sources.len {
                let s: const Source& = p.sources[tok.source];
                cache_sp_bytes(sp, p.text[s.path_start..s.path_start + s.path_len]);
            }
        }
        if dn.symbol >= 0 && dn.symbol < p.symbols.len {
            let nt = p.symbols[dn.symbol].name_token;
            if nt >= 0 && nt < p.tokens.len { cache_sp_bytes(sp, token_text(p, nt)); }
        }
        var field = dn.first;
        var fcount = 0;
        while field >= 0 {
            let fn_node: const Node& = p.nodes[field];
            if (fn_node.flags & F_PAD) == 0 {
                fcount++;
                if depth < 4 { cc_split_hash_type(p, sp, fn_node.type_id, depth + 1); }
            }
            field = fn_node.next;
        }
        cache_sp_i64(sp, fcount);
    }
}

fn cc_split_source_path(p: Program&, token: i64) -> const u8[:] {
    if token < 0 || token >= p.tokens.len { return ""; }
    let sid = p.tokens[token].source as i64;
    if sid >= p.sources.len { return ""; }
    let s: const Source& = p.sources[sid];
    return p.text[s.path_start..s.path_start + s.path_len];
}

// Open-addressed hash set for 48-bit ID uniqueness checking (power-of-two size).
fn cc_split_claim_unique(used_ids: u64[>..]&, mask: i64, raw_id: u64) -> u64 {
    var id = if raw_id == 0 { 1 } else { raw_id };
    loop {
        var slot = (((id * 11400714819323198485) >> 16) as! i64) & mask;
        var found = false;
        loop {
            let cur = used_ids[slot];
            if cur == 0 { used_ids[slot] = id; return id; }
            if cur == id { found = true; break; }
            slot = (slot + 1) & mask;
        }
        if found {
            id = (id + 1) & 0xffffffffffff;
            if id == 0 { id = 1; }
        }
    }
}

fn cc_split_count_occ(keys: u64[>..]&, counts: i32[>..]&, mask: i64, key: u64) -> i64 {
    let k = if key == 0 { 1 } else { key };
    var slot = (((k * 11400714819323198485) >> 16) as! i64) & mask;
    loop {
        let cur = keys[slot];
        if cur == 0 { keys[slot] = k; counts[slot] = 1; return 0; }
        if cur == k { let ord = counts[slot]; counts[slot] = ord + 1; return ord; }
        slot = (slot + 1) & mask;
    }
}

fn cc_split_build_table(p: Program&, emittable: const i32[:], globals: const i32[:],
                        needs_env: const bool[:], fn_start: const i64[:], fn_end: const i64[:],
                        fn_bytes_total: i64, requested_units: i64, tbl: CcSplitTable&) {
    tbl.fn_stable.resize(p.nodes.len, 0);
    tbl.fn_bucket.resize(emittable.len, 0);
    tbl.glob_stable.resize(p.symbols.len, 0);

    var n_buckets: i64 = 1;
    if requested_units > 0 {
        n_buckets = requested_units;
        if n_buckets > 64 { n_buckets = 64; }
    } else if fn_bytes_total >= 4194304 {
        n_buckets = 64;
    } else if fn_bytes_total >= 1048576 {
        n_buckets = 32;
    } else if fn_bytes_total >= 262144 {
        n_buckets = 8;
    }
    if emittable.len < n_buckets { n_buckets = if emittable.len > 0 { emittable.len } else { 1 }; }
    tbl.num_buckets = n_buckets;

    // 1. Stable 48-bit function IDs & fine-grained bucket assignment.
    var cap: i64 = 64;
    while cap < emittable.len * 4 + 16 { cap *= 2; }
    let mask = cap - 1;
    var occ_keys: u64[>..] = []; occ_keys.resize(cap, 0);
    var occ_counts: i32[>..] = []; occ_counts.resize(cap, 0);
    var uniq: u64[>..] = []; uniq.resize(cap, 0);

    var src_hash: u64[>..] = []; src_hash.resize(p.sources.len, 0);
    // Estimate work from the same raw C slices as the overall unit count.
    // Trailing comments and other un-emitted text cannot move a function.
    var src_span: i64[>..] = []; src_span.resize(p.sources.len, 0);
    for node, idx in emittable {
        let token = p.nodes[node].token;
        if token < 0 || token >= p.tokens.len { continue; }
        let sid = p.tokens[token].source;
        if sid < p.sources.len { src_span[sid] += fn_end[idx] - fn_start[idx]; }
    }
    let bytes_per_unit: i64 = 192 * 1024;
    let max_span = if n_buckets < 24 { n_buckets } else { 24 };
    for s, sid in p.sources {
        var sp = CacheSponge256 {};
        cache_sp_bytes(sp, "SRC");
        cache_sp_bytes(sp, p.text[s.path_start..s.path_start + s.path_len]);
        src_hash[sid] = cc_split_finish_u48(sp);
        var k = (src_span[sid] + bytes_per_unit - 1) / bytes_per_unit;
        if k < 1 { k = 1; }
        if k > max_span { k = max_span; }
        src_span[sid] = k;
    }

    for node, idx in emittable {
        let n: const Node& = p.nodes[node];
        var sp = CacheSponge256 {};
        cache_sp_bytes(sp, "FN");
        var nt: i64 = -1;
        if n.symbol >= 0 && n.symbol < p.symbols.len { nt = p.symbols[n.symbol].name_token; }
        let raw_name: const u8[:] = if nt >= 0 && nt < p.tokens.len { token_text(p, nt) } else { "<anon>" };
        let is_synth_op = raw_name.len >= 17 && cc_split_match(raw_name, 0, raw_name.len, "__goose_operation");
        let is_synth_render = !is_synth_op && raw_name.len >= 14 && cc_split_match(raw_name, 0, raw_name.len, "__goose_render");
        if is_synth_op {
            cache_sp_bytes(sp, "__goose_operation");
            cache_sp_i64(sp, n.aux);
        } else if is_synth_render {
            cache_sp_bytes(sp, "__goose_render");
            cache_sp_i64(sp, n.flags & F_FORMAT_RAW);
            var str_count: i64 = 0;
            var stack: i32[>..] = [];
            if n.right >= 0 { stack.push(n.right); }
            while stack.len > 0 && str_count < 2 {
                let cur = stack.pop();
                if cur < 0 || cur >= p.nodes.len { continue; }
                let cn: const Node& = p.nodes[cur];
                if cn.kind == N_STRING && cn.token >= 0 && cn.token < p.tokens.len {
                    cache_sp_bytes(sp, token_text(p, cn.token));
                    str_count += 1;
                }
                if cn.next >= 0 { stack.push(cn.next); }
                if cn.first >= 0 { stack.push(cn.first); }
                if cn.left >= 0 { stack.push(cn.left); }
                if cn.right >= 0 { stack.push(cn.right); }
            }
        } else {
            let path = cc_split_source_path(p, n.token);
            cache_sp_bytes(sp, path);
            cache_sp_bytes(sp, raw_name);
            if n.symbol >= 0 && n.symbol < p.symbols.len {
                let owner = p.symbols[n.symbol].owner;
                if owner >= 0 && owner < p.nodes.len && p.nodes[owner].symbol >= 0 {
                    let ont = p.symbols[p.nodes[owner].symbol].name_token;
                    if ont >= 0 && ont < p.tokens.len { cache_sp_bytes(sp, token_text(p, ont)); }
                }
            }
        }
        cache_sp_i64(sp, n.kind);
        cache_sp_i64(sp, n.flags & (F_EXPORT | F_EXTERN | F_LOCATED | F_NONLOCAL | F_THREAD));
        cache_sp_i64(sp, if needs_env[node] { 1 } else { 0 });
        // Hash both the function type and concrete N_PARAM node types/flags (distinguishes
        // readonly/mut/pool/generic specializations even when their origin token is shared).
        cc_split_hash_type(p, sp, n.type_id, 0);
        var param = n.first;
        while param >= 0 {
            let pn: const Node& = p.nodes[param];
            cache_sp_i64(sp, pn.flags & (F_CONST | F_VAR | F_REUSABLE | F_REUSABLE_SLICES | F_REFERENCE));
            cc_split_hash_type(p, sp, pn.type_id, 0);
            param = pn.next;
        }
        let base_h = cc_split_finish_u48(sp);
        let ord = cc_split_count_occ(occ_keys, occ_counts, mask, base_h);
        var final_h = base_h;
        if ord > 0 {
            var sp2 = CacheSponge256 {};
            cache_sp_i64(sp2, base_h as! i64);
            cache_sp_i64(sp2, ord);
            final_h = cc_split_finish_u48(sp2);
        }
        let id = cc_split_claim_unique(uniq, mask, final_h);
        tbl.fn_stable[node] = id;

        var b: i64 = 0;
        if n_buckets > 1 {
            var sid: i64 = -1;
            if !is_synth_op && !is_synth_render && n.token >= 0 && n.token < p.tokens.len { sid = p.tokens[n.token].source; }
            if sid >= 0 && sid < p.sources.len {
                let k = src_span[sid] as u64;
                b = ((src_hash[sid] + (id % k)) % (n_buckets as u64)) as i64;
            } else {
                b = (id % (n_buckets as u64)) as i64;
            }
        }
        tbl.fn_bucket[idx] = b as i32;
    }

    // 2. Stable 48-bit global symbol IDs (including component aliases).
    var gcap: i64 = 64;
    while gcap < p.symbols.len / 2 + globals.len * 4 + 64 { gcap *= 2; }
    let gmask = gcap - 1;
    var g_occ_k: u64[>..] = []; g_occ_k.resize(gcap, 0);
    var g_occ_c: i32[>..] = []; g_occ_c.resize(gcap, 0);
    var g_uniq: u64[>..] = []; g_uniq.resize(gcap, 0);

    for s, sym in p.symbols {
        if (s.flags & S_GLOBAL) == 0 { continue; }
        var sp = CacheSponge256 {};
        cache_sp_bytes(sp, if s.component_owner >= 0 { "GCOMP" } else { "GLOB" });
        let tok = if s.name_token >= 0 { s.name_token } else if s.node >= 0 && s.node < p.nodes.len { p.nodes[s.node].token } else { -1 };
        cache_sp_bytes(sp, cc_split_source_path(p, tok));
        if s.name_token >= 0 && s.name_token < p.tokens.len { cache_sp_bytes(sp, token_text(p, s.name_token)); }
        if s.component_owner >= 0 {
            let os = p.symbols[s.component_owner];
            if os.name_token >= 0 && os.name_token < p.tokens.len { cache_sp_bytes(sp, token_text(p, os.name_token)); }
            cache_sp_i64(sp, s.component);
        }
        let base_h = cc_split_finish_u48(sp);
        let ord = cc_split_count_occ(g_occ_k, g_occ_c, gmask, base_h);
        var final_h = base_h;
        if ord > 0 {
            var sp2 = CacheSponge256 {};
            cache_sp_i64(sp2, base_h as! i64);
            cache_sp_i64(sp2, ord);
            final_h = cc_split_finish_u48(sp2);
        }
        tbl.glob_stable[sym] = cc_split_claim_unique(g_uniq, gmask, final_h);
    }
}

// Deterministic bottom-up mergesort of i32 IDs by ascending (keys[id], id).
fn cc_split_sort_by_u64(ids: i32[>..]&, keys: const u64[:], tmp: i32[>..]&) {
    let n = ids.len;
    if n <= 1 { return; }
    tmp.resize(n, 0);
    var width: i64 = 1;
    while width < n {
        var left: i64 = 0;
        while left < n {
            let mid = min(left + width, n);
            let right = min(left + width * 2, n);
            var i = left; var j = mid; var k = left;
            while i < mid && j < right {
                let a = ids[i]; let b = ids[j];
                let ka = keys[a]; let kb = keys[b];
                if ka < kb || (ka == kb && a < b) { tmp[k] = a; i++; }
                else { tmp[k] = b; j++; }
                k++;
            }
            while i < mid { tmp[k] = ids[i]; i++; k++; }
            while j < right { tmp[k] = ids[j]; j++; k++; }
            left += width * 2;
        }
        for i in 0..n { ids[i] = tmp[i]; }
        width *= 2;
    }
}

fn cc_split_unit_init(st: CcSplitUnitState&, node_count: i64, sym_count: i64, type_count: i64) {
    st.type_map.resize(type_count, -1);
    st.need.resize(type_count, 0);
    st.fn_seen.resize(node_count, false);
    st.thunk_seen.resize(node_count, false);
    st.ov_thunk_seen.resize(node_count, false);
    st.glob_seen.resize(sym_count, false);
    st.po_seen.resize(sym_count, false);
    st.ib_seen.resize(sym_count, false);
    st.loc_map.resize(sym_count, -1);
}

fn cc_split_unit_reset(st: CcSplitUnitState&) {
    for tid in st.types { st.type_map[tid] = -1; st.need[tid] = 0; }
    st.types.clear();
    for nid in st.fns { st.fn_seen[nid] = false; }
    st.fns.clear();
    for nid in st.thunks { st.thunk_seen[nid] = false; }
    st.thunks.clear();
    for nid in st.ov_thunks { st.ov_thunk_seen[nid] = false; }
    st.ov_thunks.clear();
    for sid in st.globs { st.glob_seen[sid] = false; }
    st.globs.clear();
    for sid in st.pool_origins { st.po_seen[sid] = false; }
    st.pool_origins.clear();
    for sid in st.image_bounds { st.ib_seen[sid] = false; }
    st.image_bounds.clear();
    for sid in st.loc_syms { st.loc_map[sid] = -1; }
    st.loc_syms.clear();
    st.has_dlopen = false; st.has_relative = false; st.has_pools = false;
    st.has_slice_pool = false; st.has_images = false; st.has_runs = false;
    st.has_cpool = false; st.has_editor = false; st.has_sha = false;
    st.has_watch = false; st.has_daemon = false; st.has_wtime_aot = false; st.has_gloc = false;
}

inline fn cc_split_reset_locals(st: CcSplitUnitState&) {
    for sid in st.loc_syms { st.loc_map[sid] = -1; }
    st.loc_syms.clear();
}

inline fn cc_split_intern_type(st: CcSplitUnitState&, tid: i64) -> i64 {
    let existing = st.type_map[tid];
    if existing >= 0 { return existing; }
    let local_id = st.types.len;
    st.type_map[tid] = local_id as i32;
    st.types.push(tid as i32);
    return local_id;
}

inline fn cc_split_intern_local(st: CcSplitUnitState&, sym: i64) -> i64 {
    let existing = st.loc_map[sym];
    if existing >= 0 { return existing; }
    let ord = st.loc_syms.len;
    st.loc_map[sym] = ord as i32;
    st.loc_syms.push(sym as i32);
    return ord;
}

inline fn cc_split_mark_fn(st: CcSplitUnitState&, nid: i64) {
    if !st.fn_seen[nid] { st.fn_seen[nid] = true; st.fns.push(nid as i32); }
}

inline fn cc_split_mark_glob(p: Program&, st: CcSplitUnitState&, sid: i64) {
    if !st.glob_seen[sid] {
        st.glob_seen[sid] = true;
        st.globs.push(sid as i32);
        let owner = p.symbols[sid].component_owner;
        if owner >= 0 && !st.glob_seen[owner] {
            st.glob_seen[owner] = true;
            st.globs.push(owner as i32);
        }
    }
}

// Rewrites a C fragment into `out`, replacing global AST/Symbol/Type numeric IDs
// with stable 12-hex IDs, per-function local ordinals, and unit-local type ordinals.
// String and character literals are copied verbatim without rewriting.
fn cc_split_rewrite(p: Program&, tbl: const CcSplitTable&, st: CcSplitUnitState&,
                    buf: const u8[:], from: i64, to: i64, out: u8[>..]&, allow_locals: bool) {
    let n_lim = tbl.fn_stable.len;
    let s_lim = tbl.glob_stable.len;
    let t_lim = st.type_map.len;
    var i = from;
    var copy_from_at = from;

    while i < to {
        let c = buf[i];
        if c == '"' || c == 39 {
            let quote = c;
            i++;
            while i < to {
                let q = buf[i];
                if q == '\\' && i + 1 < to { i += 2; continue; }
                i++;
                if q == quote { break; }
            }
            continue;
        }
        if c != 'g' && c != 'G' { i++; continue; }
        if i > from && cc_split_word(buf[i - 1]) { i++; continue; }

        if c == 'G' {
            if cc_split_match(buf, i, to, "G_L") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, i + 3, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("G_FN");
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, i, to, "GLoc") && (i + 4 == to || !cc_split_word(buf[i + 4])) {
                st.has_gloc = true;
            } else if cc_split_match(buf, i, to, "GVarRelative") && (i + 12 == to || !cc_split_word(buf[i + 12])) {
                st.has_relative = true;
            } else if cc_split_match(buf, i, to, "GImage") && (i + 6 == to || !cc_split_word(buf[i + 6])) {
                st.has_images = true; st.has_relative = true;
            } else if cc_split_match(buf, i, to, "GRunRoot") && (i + 8 == to || !cc_split_word(buf[i + 8])) {
                st.has_runs = true; st.has_images = true; st.has_relative = true;
            }
            i++; continue;
        }

        // c == 'g'
        if i + 2 >= to || buf[i + 1] != '_' { i++; continue; }
        let p2 = i + 2;
        let c2 = buf[p2];

        // 1. g_s<sym> (most frequent!)
        if c2 == 's' && p2 + 1 < to && buf[p2 + 1] >= '0' && buf[p2 + 1] <= '9' {
            var end_d: i64 = 0;
            let sym = cc_split_digits(buf, p2 + 1, to, s_lim, end_d);
            if sym >= 0 {
                let gst = tbl.glob_stable[sym];
                if gst != 0 {
                    cc_split_mark_glob(p, st, sym);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_g_"); cc_split_hex12(out, gst);
                    i = end_d; copy_from_at = i; continue;
                } else if allow_locals {
                    let ord = cc_split_intern_local(st, sym);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_l"); out.format(ord);
                    i = end_d; copy_from_at = i; continue;
                }
            }
            i++; continue;
        }

        // 2. g_t<tid> or g_tuple<tid> or g_throw(<nid> / g_throw_through(<nid>
        if c2 == 't' {
            if p2 + 1 < to && buf[p2 + 1] >= '0' && buf[p2 + 1] <= '9' {
                var end_d: i64 = 0;
                let tid = cc_split_digits(buf, p2 + 1, to, t_lim, end_d);
                if tid >= 0 {
                    let ltid = cc_split_intern_type(st, tid);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_t"); out.format(ltid);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "tuple") {
                var end_d: i64 = 0;
                let tid = cc_split_digits(buf, p2 + 5, to, t_lim, end_d);
                if tid >= 0 {
                    let ltid = cc_split_intern_type(st, tid);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_tuple"); out.format(ltid);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "throw_through(") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 14, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_throw_through(0x"); cc_split_hex12(out, tbl.fn_stable[nid]); out.append("LL");
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "throw(") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 6, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_throw(0x"); cc_split_hex12(out, tbl.fn_stable[nid]); out.append("LL");
                    i = end_d; copy_from_at = i; continue;
                }
            }
            i++; continue;
        }

        // 3. g_fn<nid>, g_fixed_g_s<sym>, g_fixed_g_export_result<nid>, g_frame.function=<nid>
        if c2 == 'f' {
            if cc_split_match(buf, p2, to, "fn") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 2, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    cc_split_mark_fn(st, nid);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_fn_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "fixed_g_s") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 9, to, s_lim, end_d);
                if sym >= 0 {
                    let gst = tbl.glob_stable[sym];
                    if gst != 0 {
                        cc_split_mark_glob(p, st, sym);
                        if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                        out.append("g_fixed_g_g_"); cc_split_hex12(out, gst);
                        i = end_d; copy_from_at = i; continue;
                    } else if allow_locals {
                        let ord = cc_split_intern_local(st, sym);
                        if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                        out.append("g_fixed_g_l"); out.format(ord);
                        i = end_d; copy_from_at = i; continue;
                    }
                }
            } else if cc_split_match(buf, p2, to, "fixed_g_export_result") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 21, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_fixed_g_er_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "frame.function=") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 15, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_frame.function=0x"); cc_split_hex12(out, tbl.fn_stable[nid]); out.append("LL");
                    i = end_d; copy_from_at = i; continue;
                }
            }
            i++; continue;
        }

        // 4. g_parameter_<sym>, g_pool_origin_<sym>, g_pool_*, g_print_*, g_publish_*, g_physical_*, g_packed_load_*
        if c2 == 'p' {
            if cc_split_match(buf, p2, to, "parameter_") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 10, to, s_lim, end_d);
                if sym >= 0 && allow_locals {
                    let ord = cc_split_intern_local(st, sym);
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_lp_"); out.format(ord);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "pool_origin_") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 12, to, s_lim, end_d);
                if sym >= 0 && tbl.glob_stable[sym] != 0 {
                    cc_split_mark_glob(p, st, sym);
                    if !st.po_seen[sym] { st.po_seen[sym] = true; st.pool_origins.push(sym as i32); }
                    st.has_relative = true;
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_po_"); cc_split_hex12(out, tbl.glob_stable[sym]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "pool_") {
                st.has_pools = true;
                i++; continue;
            }
        }

        // 5. g_image_owner_<sym>, g_image_bound_<sym>, g_image_*
        if c2 == 'i' {
            if cc_split_match(buf, p2, to, "image_owner_") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 12, to, s_lim, end_d);
                if sym >= 0 && allow_locals {
                    let ord = cc_split_intern_local(st, sym);
                    st.has_images = true; st.has_relative = true;
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_lio_"); out.format(ord);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "image_bound_") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 12, to, s_lim, end_d);
                if sym >= 0 && tbl.glob_stable[sym] != 0 {
                    cc_split_mark_glob(p, st, sym);
                    if !st.ib_seen[sym] { st.ib_seen[sym] = true; st.image_bounds.push(sym as i32); }
                    st.has_images = true; st.has_relative = true;
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_ib_"); cc_split_hex12(out, tbl.glob_stable[sym]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "image_") {
                st.has_images = true; st.has_relative = true;
            }
        }

        // 6. g_run_owner_<sym>, g_run_*, g_relative_*, g_return_destination(<nid>
        if c2 == 'r' {
            if cc_split_match(buf, p2, to, "run_owner_") {
                var end_d: i64 = 0;
                let sym = cc_split_digits(buf, p2 + 10, to, s_lim, end_d);
                if sym >= 0 && allow_locals {
                    let ord = cc_split_intern_local(st, sym);
                    st.has_runs = true; st.has_images = true; st.has_relative = true;
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_lro_"); out.format(ord);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "return_destination(") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 19, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_return_destination(0x"); cc_split_hex12(out, tbl.fn_stable[nid]); out.append("LL");
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "relative_") {
                st.has_relative = true;
                i++; continue;
            } else if cc_split_match(buf, p2, to, "run_") {
                st.has_runs = true; st.has_images = true; st.has_relative = true;
                i++; continue;
            }
        }

        // 7. g_cpool_thunk_<nid>, g_cpool_*, g_external, g_editor_tool, g_export*, g_ext_*, g_sha256_blocks, g_slice_pool_*, g_watch_events, g_wtime_aot_emit
        if c2 == 'c' {
            if cc_split_match(buf, p2, to, "cpool_thunk_") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 12, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    st.has_cpool = true;
                    cc_split_mark_fn(st, nid);
                    if !st.thunk_seen[nid] { st.thunk_seen[nid] = true; st.thunks.push(nid as i32); }
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_cpool_thunk_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "cpool_ov_thunk_") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 15, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    st.has_cpool = true;
                    cc_split_mark_fn(st, nid);
                    if !st.ov_thunk_seen[nid] { st.ov_thunk_seen[nid] = true; st.ov_thunks.push(nid as i32); }
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_cpool_ov_thunk_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "cpool_") {
                st.has_cpool = true;
                i++; continue;
            }
        } else if c2 == 'e' {
            if cc_split_match(buf, p2, to, "external(") {
                st.has_dlopen = true; i++; continue;
            } else if cc_split_match(buf, p2, to, "editor_tool(") {
                st.has_editor = true; i++; continue;
            } else if cc_split_match(buf, p2, to, "export_channels") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 15, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_ec_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "export_result") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 13, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_er_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "export") && p2 + 6 < to && buf[p2 + 6] >= '0' && buf[p2 + 6] <= '9' {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 6, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_export_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            } else if cc_split_match(buf, p2, to, "ext_") {
                var end_d: i64 = 0;
                let nid = cc_split_digits(buf, p2 + 4, to, n_lim, end_d);
                if nid >= 0 && tbl.fn_stable[nid] != 0 {
                    if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                    out.append("g_ext_"); cc_split_hex12(out, tbl.fn_stable[nid]);
                    i = end_d; copy_from_at = i; continue;
                }
            }
        } else if c2 == 'd' {
            if cc_split_match(buf, p2, to, "daemon_client(") || cc_split_match(buf, p2, to, "daemon_serve_next(") || cc_split_match(buf, p2, to, "daemon_serve_finish(") { st.has_daemon = true; st.has_watch = true; i++; continue; }
        } else if c2 == 's' {
            if cc_split_match(buf, p2, to, "sha256_blocks(") { st.has_sha = true; i++; continue; }
            if cc_split_match(buf, p2, to, "slice_pool_") { st.has_slice_pool = true; st.has_gloc = true; i++; continue; }
        } else if c2 == 'w' {
            if cc_split_match(buf, p2, to, "watch_events(") || cc_split_match(buf, p2, to, "watch_write_spliced(") || cc_split_match(buf, p2, to, "watch_daemon_check(") || cc_split_match(buf, p2, to, "watch_output_matches(") { st.has_watch = true; i++; continue; }
            if cc_split_match(buf, p2, to, "wtime_aot_emit(") { st.has_wtime_aot = true; i++; continue; }
        }

        // 8. All 15 demanded type helpers: <prefix><tid>
        var hkind: i64 = -1;
        var plen: i64 = 0;
        if c2 == 'l' {
            if cc_split_match(buf, p2, to, "load_nn_") { hkind = 0; plen = 8; }
            else if cc_split_match(buf, p2, to, "load_") { hkind = 0; plen = 5; }
        } else if c2 == 's' {
            if cc_split_match(buf, p2, to, "store_nn_") { hkind = 1; plen = 9; }
            else if cc_split_match(buf, p2, to, "store_value_") { hkind = 1; plen = 12; }
            else if cc_split_match(buf, p2, to, "store_") { hkind = 1; plen = 6; }
            else if cc_split_match(buf, p2, to, "self_skip_") { hkind = 12; plen = 10; }
            else if cc_split_match(buf, p2, to, "self_end_") { hkind = 12; plen = 9; }
        } else if c2 == 'i' {
            if cc_split_match(buf, p2, to, "init_") { hkind = 2; plen = 5; }
            else if cc_split_match(buf, p2, to, "image_check_") { hkind = 14; plen = 12; }
            else if cc_split_match(buf, p2, to, "image_size_") { hkind = 13; plen = 11; }
            else if cc_split_match(buf, p2, to, "image_skip_") { hkind = 13; plen = 11; }
            else if cc_split_match(buf, p2, to, "image_write_") { hkind = 13; plen = 12; }
            else if cc_split_match(buf, p2, to, "image_unpack_") { hkind = 13; plen = 13; }
            else if cc_split_match(buf, p2, to, "image_read_") { hkind = 13; plen = 11; }
        } else if c2 == 'n' {
            if cc_split_match(buf, p2, to, "native_load_") { hkind = 0; plen = 12; }
            else if cc_split_match(buf, p2, to, "nested_value_") { hkind = 7; plen = 13; }
            else if cc_split_match(buf, p2, to, "nested_") { hkind = 7; plen = 7; }
        } else if c2 == 'p' {
            if cc_split_match(buf, p2, to, "print_value_") { hkind = 6; plen = 12; }
            else if cc_split_match(buf, p2, to, "print_") { hkind = 6; plen = 6; }
            else if cc_split_match(buf, p2, to, "publish_channels_") { hkind = 9; plen = 17; }
            else if cc_split_match(buf, p2, to, "publish_") { hkind = 8; plen = 8; }
            else if cc_split_match(buf, p2, to, "physical_skip_") { hkind = 10; plen = 14; }
            else if cc_split_match(buf, p2, to, "physical_load_") { hkind = 11; plen = 14; }
            else if cc_split_match(buf, p2, to, "packed_load_") { hkind = 0; plen = 12; }
        } else if c2 == 'm' {
            if cc_split_match(buf, p2, to, "map_") { hkind = 3; plen = 4; }
        } else if c2 == 'c' {
            if cc_split_match(buf, p2, to, "clone_value_") { hkind = 4; plen = 12; }
            else if cc_split_match(buf, p2, to, "clone_") { hkind = 4; plen = 6; }
        } else if c2 == 'e' {
            if cc_split_match(buf, p2, to, "equal_value_") { hkind = 5; plen = 12; }
            else if cc_split_match(buf, p2, to, "equal_") { hkind = 5; plen = 6; }
        }
        if hkind >= 0 {
            var end_d: i64 = 0;
            let tid = cc_split_digits(buf, p2 + plen, to, t_lim, end_d);
            if tid >= 0 {
                let ltid = cc_split_intern_type(st, tid);
                st.need[tid] |= (1 << hkind) as u16;
                if hkind == 10 || hkind == 11 || hkind == 12 || hkind == 13 || hkind == 14 {
                    st.has_images = true; st.has_relative = true;
                }
                if i > copy_from_at { out.append(buf[copy_from_at..i]); }
                out.append(buf[i..p2 + plen]);
                out.format(ltid);
                i = end_d; copy_from_at = i; continue;
            }
        }
        i++;
    }
    if copy_from_at < to { out.append(buf[copy_from_at..to]); }
}

// Strip the monolithic "#if G_IN_UNIT(   )\n" header and trailing "#endif\n" from a function buffer.
fn cc_split_strip_guard(buf: const u8[:], start: i64, end: i64, out_start: i64&, out_end: i64&) {
    var s = start;
    var e = end;
    if cc_split_match(buf, s, e, "#if G_IN_UNIT(") {
        while s < e && buf[s] != 10 { s++; }
        if s < e && buf[s] == 10 { s++; }
    }
    if e - s >= 7 && cc_split_match(buf, e - 7, e, "#endif\n") {
        e -= 7;
    }
    out_start = s;
    out_end = e;
}
