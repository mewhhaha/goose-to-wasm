import model;
import watch;
import checker;
import checker_lifetimes;

// Folding deliberately declines an operation that would trap. In particular,
// x * 0 is not a rewrite: evaluating x may call, mutate memory or abort.
fn opt_add_safe(a: i64, b: i64) -> bool {
    if b > 0 { return a <= 9223372036854775807 - b; }
    if b < 0 { return a >= -9223372036854775808 - b; }
    return true;
}
fn opt_sub_safe(a: i64, b: i64) -> bool {
    if b < 0 { return a <= 9223372036854775807 + b; }
    if b > 0 { return a >= -9223372036854775808 + b; }
    return true;
}
fn opt_mul_safe(a: i64, b: i64) -> bool {
    if a == 0 || b == 0 { return true; }
    if a == -1 { return b != -9223372036854775808; }
    if b == -1 { return a != -9223372036854775808; }
    if a > 0 {
        if b > 0 { return a <= 9223372036854775807 / b; }
        return b >= -9223372036854775808 / a;
    }
    if b > 0 { return a >= -9223372036854775808 / b; }
    return a >= 9223372036854775807 / b;
}

fn opt_wrap(value: u64, kind: i64) -> i64 {
    if kind == TYPE_I8 { return value as! i8; }
    if kind == TYPE_U8 { return value as! u8; }
    if kind == TYPE_I16 { return value as! i16; }
    if kind == TYPE_U16 { return value as! u16; }
    if kind == TYPE_I32 { return value as! i32; }
    if kind == TYPE_U32 { return value as! u32; }
    return value as! i64;
}

let OPT_FACT_WRITTEN: u32 = 1;
let OPT_FACT_DIRECT_WRITTEN: u32 = 2;
let OPT_FACT_ADDRESSED: u32 = 4;
let OPT_FACT_INDEX_VAR: u32 = 8;
struct OptFact { flags: u32 = 0, calls: i32 = 0, literal: i32 = -1 }
struct OptBoundGuard { index_sym: i64 = -1, index_field: i64 = -1, arr_sym: i64 = -1, arr_field: i64 = -1, index_is_ref: bool = false, arr_imm_slice: bool = false, pos: bool = false }
struct OptLenAlias { sym: i64, arr_sym: i64, arr_field: i64, delta: i64 = 0, arr_imm_slice: bool = false, le_only: bool = false }
struct OptLenMin { arr_sym: i64, arr_field: i64, min_len: i64 = 0, arr_imm_slice: bool = false }
struct OptLenEq { a_sym: i64, a_field: i64, b_sym: i64, b_field: i64, a_imm: bool = false, b_imm: bool = false, ordered: bool = false, stable: bool = false }
struct OptBoundsFacts {
    facts: const OptFact[:], function_states: const u8[:], variable_elements: const bool[:],
    checkfree_prev: const i32[:],
    nodes: const Node[:], symbols: const Symbol[:], types: const Type[:],
}
struct OptBoundState {
    guards: OptBoundGuard[>..]&,
    nonneg: i64[>..]&,
    aliases: OptLenAlias[>..]&,
    mins: OptLenMin[>..]&,
    eqs: OptLenEq[>..]&,
    snaps: OptBoundSnap[>..]&,
    snap_guards: OptBoundGuard[>..]&,
    snap_nonneg: i64[>..]&,
    snap_aliases: OptLenAlias[>..]&,
    snap_mins: OptLenMin[>..]&,
    snap_eqs: OptLenEq[>..]&,
    mut_syms: i64[>..]&,
    mut_fields: i64[>..]&,
    glen: i64 = 0,
    nlen: i64 = 0,
    alen: i64 = 0,
    mlen: i64 = 0,
    elen: i64 = 0,
    snap_depth: i64 = 0,
    unsaved_snaps: i64 = 0,
    sglen: i64 = 0,
    snlen: i64 = 0,
    salen: i64 = 0,
    smlen: i64 = 0,
    selen: i64 = 0,
    mut_slen: i64 = 0,
    mut_flen: i64 = 0,
    mut_arrays_gen: i64 = 0,
    mut_refs_gen: i64 = 0,
    mut_grow_gen: i64 = 0,
    mut_any_gen: i64 = 0,
    scan_budget: i64 = 0,
    has_break: bool = false,
    checkfree: i64 = -1,
    body: i64 = -1,
    inline_parent: i64 = -1, inline_parent_body: i64 = -1,
    // Scalar scratch outputs for zero-frame path/key matching.
    path_sym: i64 = -1, path_field: i64 = -1, path_imm: bool = false, path_delta: i64 = 0, path_le_only: bool = false,
    key_sym: i64 = -1, key_field: i64 = -1, key_ref: bool = false,
}
struct OptBoundSnap {
    sg0: i64, sn0: i64, sa0: i64, sm0: i64, se0: i64,
    glen: i64, nlen: i64, alen: i64, mlen: i64, elen: i64,
}
struct OptMap { from: i64, to: i64 }
struct OptNodeMap { from: i64, to: i64 }
let OPT_ACTIVE: u8 = 1;
let OPT_DONE: u8 = 2;
let OPT_DEP_KNOWN: u8 = 4;
let OPT_DEP_BAD: u8 = 8;
let OPT_SDEP_BAD: u8 = 32;
let OPT_HAS_INDEX: u8 = 64;
let OPT_HAS_BREAK: u8 = 128;
let OPT_META_SPECIAL: u8 = 1; let OPT_META_HAS_CALL: u8 = 2; let OPT_META_HAS_INDEX: u8 = 4; let OPT_META_LOOP: u8 = 8;
let OPT_META_NEVER_INLINE: u8 = 16;
let OPT_MEMO_RP_KNOWN: u8 = 1; let OPT_MEMO_RP_OK: u8 = 2; let OPT_MEMO_TMPL: u8 = 4; let OPT_MEMO_TMPL_TRIED: u8 = 8;
// No budget goes past this,
let OPT_INLINE_USUAL: i64 = 200;
// unless a small array then needs no memory (opt_splits_array).
// Larger bodies are never inlined.
let OPT_INLINE_MAX: i64 = 480;
// Arrays with up to this many elements become separate variables.
let OPT_SPLIT_MAX: i64 = 16;
struct OptTmpl { n0: i64 = 0, n1: i64 = 0, r0: i64 = 0, r1: i64 = 0, f0: i64 = 0, f1: i64 = 0, nf0: i64 = 0, nf1: i64 = 0, all_lib: bool = false }
struct OptTmplFix { rel: i32, kind: i32, val: i32 }
struct OptBodyResult { first: i64 = 0, end: i64 = 0, needs_serial: bool = true }
// Appends rather than resizes: a resize can shrink, which would invalidate references into the array.
recursive fn opt_grow_fill<T>(dst: T[>..]&, n: i64, val: T) {
    if dst.len >= n { return; }
    let values: T[64] = [val; 64];
    while n - dst.len >= 64 { dst.append(values[..]); }
    while dst.len < n { dst.push(val); }
}
struct Optimizer {
    first_free_slots: const i64[:], inline_calls: bool, track_bounds: bool,
    facts: OptFact[>..]&, function_states: u8[>..]&, fn_inline_cost: i16[>..]&, maps: OptMap[>..]&, node_maps: OptNodeMap[>..]&, dependency_seen: u32[>..]&, proof_old: i64[>..]&, proof_new: i64[>..]&,
    inlined_blocks: i64[>..]&,
    // Declarations of arrays in the function being optimized that opt_split_arrays may replace.
    arrays: i64[>..]&,
    fn_to_idx: i32[>..]&,
    // Per reachable function: the unit it is optimized in, that unit's level, and
    // whether its calls reach a recursive function that uses an outer function's locals.
    fn_unit: i32[>..]&, fn_level: i32[>..]&, fn_outer_recursion: u8[>..]&,
    // fn_meta holds what a finished body looks like, fn_memo what its callers worked out from it.
    fn_meta: u8[>..]&, fn_memo: u8[>..]&, fn_region: u8[>..]&, fn_nodes: i32[>..]&, type_region: u8[>..]&, sym_remap: i32[>..]&, pending_captures: i64[>..]&,
    pending_captures_len: i64 = 0,
    fn_tmpl: OptTmpl[>..]&, tmpl_nodes: Node[>..]&, tmpl_relocs: u32[>..]&, tmpl_fix: OptTmplFix[>..]&, tmpl_nfx: u32[>..]&, tmpl_extras: NodeExtra[>..]&, tmpl_smap: i32[>..]&,
    fn_count: i64 = 0, dependency_epoch: u32 = 0,
    maps_len: i64 = 0, arrays_len: i64 = 0, node_maps_len: i64 = 0, node_maps_base: i64 = 0, proof_len: i64 = 0,
    current_function: i64 = -1, next_slot: i64 = 0, has_index: bool = false, has_break: bool = false,
    loop_depth: i64 = 0, cold_depth: i64 = 0,
    // The place of the function that opt_scan_body goes through.
    scanned: i64 = 0,
    // While a library body is copied into the program's code, the call its
    // library nodes report at (opt_note_site); -1 otherwise.
    site: i64 = -1, has_sites: bool = false, first_site: i64 = 0,
    clone_has_pos_prov: bool = false, clone_has_cap: bool = false, clone_tmpl_ok: bool = false, clone_all_lib: bool = false,
    hit_depth_limit: bool = false,
}
fn opt_mark_special(p: const Program&, o: Optimizer&, fn_node: i64) {
    let fi = opt_fn_index(p, o, fn_node);
    if fi >= 0 { o.fn_meta[fi] |= OPT_META_SPECIAL; }
}
// The function's place in the list of reachable functions.
fn opt_fn_index(p: const Program&, o: const Optimizer&, fn_node: i64) -> i64 {
    if fn_node < 0 { return -1; }
    let sym = p.nodes[fn_node].symbol as i64;
    if sym < 0 || sym >= o.fn_to_idx.len { return -1; }
    let index = o.fn_to_idx[sym] as i64;
    return if index < o.fn_meta.len { index } else { -1 };
}
fn opt_fact(o: Optimizer&, symbol: i64) {
    if o.facts.len <= symbol { var cap = o.facts.len + 1024; if cap <= symbol { cap = symbol + 1024; } opt_grow_fill<OptFact>(o.facts, cap, OptFact {}); }
}
fn opt_mark_break(o: Optimizer&, target: i64) {
    if target < 0 { o.has_break = true; return; }
    if o.function_states.len <= target { var cap = o.function_states.len * 2; if cap <= target { cap = target + 4096; } opt_grow_fill<u8>(o.function_states, cap, 0); }
    o.function_states[target] |= OPT_HAS_BREAK;
}
fn opt_branch_cold(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if (n.flags & F_DIVERGES) != 0 || n.kind == N_RETURN || n.kind == N_BREAK || n.kind == N_CONTINUE { return true; }
    if n.kind == N_BLOCK && n.last >= 0 {
        let last: const Node& = p.nodes[n.last];
        if (last.flags & F_DIVERGES) != 0 || last.kind == N_RETURN || last.kind == N_BREAK || last.kind == N_CONTINUE { return true; }
    }
    return false;
}
fn opt_literal(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let kind = p.nodes[node].kind;
    return kind == N_INTEGER || kind == N_FLOAT || kind == N_BOOL || kind == N_NULL;
}
var opt_ws_recording = false;
var opt_ws_valid = false;
var opt_ws_can_flip = false;
var opt_ws_is_pre = false;
var opt_ws_decls: i64 = 0;
var opt_ws_facts: OptFact[>..] = [];
var opt_ws_glob_is_lit: bool[>..] = [];
var opt_ws_ids: i32[>..] = [];
var opt_ws_pre: Node[>..] = [];
var opt_ws_post: Node[>..] = [];
var opt_ws_extra_ids: i32[>..] = [];
var opt_ws_extra_pre: NodeExtra[>..] = [];
var opt_ws_extra_post: NodeExtra[>..] = [];

fn opt_ws_clear() {
    opt_ws_recording = false; opt_ws_valid = false; opt_ws_can_flip = false; opt_ws_is_pre = false;
    opt_ws_decls = 0;
    opt_ws_facts.clear(); opt_ws_glob_is_lit.clear();
    opt_ws_ids.clear(); opt_ws_pre.clear(); opt_ws_post.clear();
    opt_ws_extra_ids.clear(); opt_ws_extra_pre.clear(); opt_ws_extra_post.clear();
}
fn opt_ws_note_node(p: const Program&, node: i64) {
    if !opt_ws_recording { return; }
    opt_ws_ids.push(node as i32);
    opt_ws_pre.push(p.nodes[node]);
}
fn opt_ws_flip_to_pre(p: Program&) -> bool {
    if !opt_ws_valid || !opt_ws_can_flip { return false; }
    if opt_ws_is_pre { return true; }
    var i = opt_ws_ids.len;
    while i > 0 {
        i -= 1;
        p.nodes[opt_ws_ids[i]] = opt_ws_pre[i];
    }
    var j = opt_ws_extra_ids.len;
    while j > 0 {
        j -= 1;
        node_extra_put(p, opt_ws_extra_ids[j], opt_ws_extra_pre[j]);
    }
    opt_ws_is_pre = true;
    return true;
}
fn opt_ws_flip_to_post(p: Program&) {
    if !opt_ws_valid || !opt_ws_can_flip || !opt_ws_is_pre { return; }
    for i in 0..opt_ws_ids.len {
        p.nodes[opt_ws_ids[i]] = opt_ws_post[i];
    }
    for j in 0..opt_ws_extra_ids.len {
        node_extra_put(p, opt_ws_extra_ids[j], opt_ws_extra_post[j]);
    }
    opt_ws_is_pre = false;
}

recursive fn opt_ws_note_retarget_walk(p: const Program&, node: i64, previous: i64) {
    if node < 0 { return; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NAME || kind == N_EMPTY || kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return; }
    if (kind == N_BREAK || kind == N_CONTINUE) && n.symbol == previous { opt_ws_note_node(p, node); }
    var child = n.first;
    while child >= 0 {
        let ck = p.nodes[child].kind;
        if ck < N_INTEGER || ck > N_NAME { opt_ws_note_retarget_walk(p, child, previous); }
        child = p.nodes[child].next;
    }
    if kind == N_BREAK {
        child = n.left;
        while child >= 0 {
            let ck = p.nodes[child].kind;
            if ck < N_INTEGER || ck > N_NAME { opt_ws_note_retarget_walk(p, child, previous); }
            child = p.nodes[child].next;
        }
    }
    if n.left >= 0 && kind != N_BREAK && kind != N_RECORD && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD {
        let lk = p.nodes[n.left].kind;
        if lk < N_INTEGER || lk > N_NAME { opt_ws_note_retarget_walk(p, n.left, previous); }
    }
    if n.right >= 0 {
        let rk = p.nodes[n.right].kind;
        if rk < N_INTEGER || rk > N_NAME { opt_ws_note_retarget_walk(p, n.right, previous); }
    }
    if n.third >= 0 && kind != N_CALL {
        let tk = p.nodes[n.third].kind;
        if tk < N_INTEGER || tk > N_NAME { opt_ws_note_retarget_walk(p, n.third, previous); }
    }
}

inline fn opt_type_may_need_nr(p: Program&, ty: i64) -> bool {
    if ty < 0 || ty >= p.types.len { return false; }
    let k = p.types[ty].kind;
    return k == TY_ARRAY || k == TY_STRUCT || k == TY_ENUM || k == TY_TUPLE || k == TY_REF && p.types[ty].length_storage >= 0;
}
fn opt_replace(p: Program&, o: Optimizer&, destination: i64, source: i64, preserve_type: bool = false, exits_ready: bool = false) {
    opt_ws_note_node(p, destination);
    let old: const Node& = p.nodes[destination];
    var replacement = p.nodes[source];
    if destination != source && ((replacement.flags | old.flags) & F_HAS_EXTRA) != 0 {
        if opt_ws_recording && (old.flags & F_HAS_EXTRA) != 0 {
            opt_ws_extra_ids.push(destination as i32);
            opt_ws_extra_pre.push(node_extra_get(p, destination));
        }
        let coerced = node_coerced_type(p, destination);
        if (replacement.flags & F_HAS_EXTRA) != 0 {
            var extra = node_extra_get(p, source);
            if coerced >= 0 { extra.coerced_type = coerced; }
            node_extra_put(p, destination, extra);
        } else if coerced >= 0 {
            node_extra_put(p, destination, NodeExtra { coerced_type: coerced });
            replacement.flags |= F_HAS_EXTRA;
        }
    }
    let retarget = !exits_ready && destination != source && (replacement.kind == N_BLOCK && (replacement.flags & F_EARLY) != 0 ||
                   replacement.kind == N_LOOP || replacement.kind == N_FOR || replacement.kind == N_WHILE);
    if opt_ws_recording && retarget { opt_ws_note_retarget_walk(p, source, source); }
    let inlined = replacement.kind == N_BLOCK && (replacement.flags & F_EARLY) != 0 && node_origin(p, source) >= 0;
    let source_type = replacement.type_id;
    replacement.next = old.next; replacement.token = old.token;
    replacement.flags |= old.flags & F_TAIL;
    if old.type_id >= 0 { replacement.type_id = old.type_id; }
    if replacement.kind == N_FLOAT {
        let value = opt_float_value(p, source_type, node_float(replacement));
        set_node_float(replacement, opt_float_value(p, replacement.type_id, value));
    }
    if preserve_type { replacement.type_id = old.type_id; }
    p.nodes[destination] = replacement;
    if inlined && opt_type_may_need_nr(p, replacement.type_id) { o.inlined_blocks.push(destination); }
    if retarget {
        check_retarget_exits(p, destination, source, destination);
        if o.track_bounds && source < o.function_states.len && (o.function_states[source] & OPT_HAS_BREAK) != 0 {
            opt_mark_break(o, destination);
        }
    }
}
fn opt_set_integer(p: Program&, o: Optimizer&, node: i64, value: i64, kind: i64) {
    opt_ws_note_node(p, node);
    let old: const Node& = p.nodes[node];
    p.nodes[node] = Node { integer: value, flags: (old.flags & ~F_HAS_EXTRA) | F_CHECKED, kind: kind as i32, token: old.token, next: old.next,
                           type_id: old.type_id, scope: old.scope };
}
fn opt_float_value(p: Program&, type_id: i64, value: f64) -> f64 {
    if check_numeric_value_type(p, type_id) == TYPE_F32 { return (value as! f32); }
    return value;
}
fn opt_set_float(p: Program&, o: Optimizer&, node: i64, value: f64) {
    opt_ws_note_node(p, node);
    let old: const Node& = p.nodes[node];
    var replacement = Node { flags: (old.flags & ~F_HAS_EXTRA) | F_CHECKED,
                      kind: N_FLOAT, token: old.token, next: old.next, type_id: old.type_id, scope: old.scope };
    set_node_float(replacement, opt_float_value(p, old.type_id, value));
    p.nodes[node] = replacement;
}
fn opt_empty(p: Program&, o: Optimizer&, node: i64) {
    opt_ws_note_node(p, node);
    let old: const Node& = p.nodes[node];
    p.nodes[node] = Node { flags: F_CHECKED, kind: N_EMPTY, token: old.token, next: old.next,
                           type_id: TYPE_VOID as i32, scope: old.scope };
}
fn opt_set_next(p: Program&, o: Optimizer&, node: i64, next: i64) {
    if p.nodes[node].next == next { return; }
    p.nodes[node].next = next as i32;
}
// Bitwise arithmetic makes release wrapping independent of the bootstrap
// compiler's own debug-overflow instrumentation.
fn opt_add_bits(a: u64, b: u64) -> u64 {
    var x = a; var carry = b;
    while carry != 0 { let next = (x & carry) << 1; x = x ^ carry; carry = next; }
    return x;
}
fn opt_mul_bits(a: u64, b: u64) -> u64 {
    var x = a; var y = b; var result: u64 = 0;
    while y != 0 { if (y & 1) != 0 { result = opt_add_bits(result, x); } x = x << 1; y = y >> 1; }
    return result;
}
let OPT_PRE_STRICT_BAD: u8 = 1;
let OPT_PRE_UNKNOWN: u8 = 2;
let OPT_PRE_SELF_LOOP: u8 = 4;
let OPT_PRE_HAS_REGION: u8 = 8;

struct OptFactDelta { symbol: i64 = -1, flags: u32 = 0, calls: i32 = 0 }
fn gp_grow_opt_fact_deltas(arr: OptFactDelta[>..]&, new_len: i64) {
    opt_grow_fill<OptFactDelta>(arr, new_len, OptFactDelta {});
}
fn gp_grow_opt_i32(arr: i32[>..]&, new_len: i64) {
    opt_grow_fill<i32>(arr, new_len, 0);
}
fn gp_grow_opt_u8(arr: u8[>..]&, new_len: i64) {
    opt_grow_fill<u8>(arr, new_len, 0);
}
struct OptCollector {
    track_bounds: bool, count_calls: bool, track_deps: bool = false,
    facts: OptFact[:], nodes: const Node[:], symbols: const Symbol[:],
    entries: OptFactDelta[:], slots: i32[:],
    fn_to_idx: const i32[:], sym_owner_idx: const i32[:], type_region: const u8[:],
    dep_edges: i32[:], dep_edges_vec: i32[>..]&,
    cur_fn: i64 = -1, cur_fn_idx: i64 = -1,
    cur_flags: u8 = 0, last_dep: i32 = -2147483648,
    used: i64 = 0, dep_used: i64 = 0, overflow: bool = false,
}
inline fn opt_collect_dep_val(c: OptCollector&, val: i32) {
    if val == c.last_dep { return; }
    c.last_dep = val;
    if c.slots.len == 0 {
        c.dep_edges_vec.push(val);
        c.dep_used = c.dep_edges_vec.len;
        return;
    }
    if c.dep_used == c.dep_edges.len { c.overflow = true; return; }
    c.dep_edges[c.dep_used] = val;
    c.dep_used++;
}
inline fn opt_collect_name_owner(p: Program&, c: OptCollector&, sym: i64) {
    if sym < 0 || sym >= c.sym_owner_idx.len { return; }
    let oi = c.sym_owner_idx[sym] as i64;
    if oi >= 0 && oi != c.cur_fn_idx { opt_collect_dep_val(c, (-1 - oi) as i32); }
}
fn opt_collect_fact_table(c: OptCollector&, symbol: i64, flags: u32, calls: i32) {
    let mask = c.slots.len - 1;
    var slot = (symbol ^ (symbol >> 11)) & mask;
    while c.slots[slot] >= 0 {
        let index = c.slots[slot];
        if c.entries[index].symbol == symbol {
            c.entries[index].flags |= flags;
            c.entries[index].calls += calls;
            return;
        }
        slot = (slot + 1) & mask;
    }
    if c.used == c.entries.len { c.overflow = true; return; }
    c.slots[slot] = c.used as i32;
    c.entries[c.used] = OptFactDelta { symbol: symbol, flags: flags, calls: calls };
    c.used++;
}
inline fn opt_collect_fact(c: OptCollector&, symbol: i64, flags: u32, calls: i32) {
    if c.slots.len == 0 { c.facts[symbol].flags |= flags; c.facts[symbol].calls += calls; return; }
    opt_collect_fact_table(c, symbol, flags, calls);
}
recursive fn opt_mark_index_vars(c: OptCollector&, node: i64) {
    if node < 0 { return; }
    let n: const Node& = c.nodes[node];
    let k = n.kind;
    if k == N_NAME {
        if n.symbol >= 0 { opt_collect_fact(c, n.symbol, OPT_FACT_INDEX_VAR, 0); }
        return;
    }
    if k == N_CAST || k == N_MEMBER || k == N_UNARY { opt_mark_index_vars(c, n.left); return; }
    if k == N_BINARY { opt_mark_index_vars(c, n.left); opt_mark_index_vars(c, n.right); }
}
recursive fn opt_mark_inline_index_vars(p: Program&, o: Optimizer&, node: i64) {
    if node < 0 { return; }
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k == N_NAME {
        if n.symbol >= 0 { opt_fact(o, n.symbol); o.facts[n.symbol].flags |= OPT_FACT_INDEX_VAR; }
        return;
    }
    if k == N_CAST || k == N_MEMBER || k == N_UNARY { opt_mark_inline_index_vars(p, o, n.left); return; }
    if k == N_BINARY { opt_mark_inline_index_vars(p, o, n.left); opt_mark_inline_index_vars(p, o, n.right); }
}
let OPT_COLLECT_SPECIAL: u64 = (1 as u64) << N_YIELD | (1 as u64) << N_FOR | (1 as u64) << N_RETURN |
    (1 as u64) << N_VARIABLE | (1 as u64) << N_BREAK | (1 as u64) << N_INDEX | (1 as u64) << N_SLICE |
    (1 as u64) << N_BINARY | (1 as u64) << N_ASSIGN | (1 as u64) << N_MULTI_ASSIGN | (1 as u64) << N_UNARY | (1 as u64) << N_CALL |
    (1 as u64) << N_ARRAY | (1 as u64) << N_FILL | (1 as u64) << N_RECORD;
inline fn opt_collect_name(p: Program&, c: OptCollector&, node: i64, deps_only: bool) {
    let n: const Node& = c.nodes[node];
    let sym = n.symbol;
    if c.track_deps || deps_only { opt_collect_name_owner(p, c, sym); }
    if !deps_only && (n.flags & F_LINEAR_MOVE) != 0 && sym >= 0 {
        opt_collect_fact(c, sym, OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN, 0);
    }
}
fn opt_collect_callee(c: OptCollector&, symbol: i64) {
    let ci: i64 = if symbol >= 0 && symbol < c.fn_to_idx.len { c.fn_to_idx[symbol] } else { -1 };
    if ci < 0 { c.cur_flags |= OPT_PRE_STRICT_BAD | OPT_PRE_UNKNOWN; }
    else if ci == c.cur_fn_idx { c.cur_flags |= OPT_PRE_SELF_LOOP; }
    else { opt_collect_dep_val(c, ci as i32); }
}
recursive fn opt_collect(p: Program&, c: OptCollector&, start_node: i64, deps_only: bool = false) {
    var node = start_node;
    loop {
    if node < 0 { return; }
    let n: const Node& = c.nodes[node];
    let kind = n.kind;
    if kind == N_NAME {
        opt_collect_name(p, c, node, deps_only);
        return;
    }
    if kind >= N_INTEGER && kind <= N_NULL || kind == N_EMPTY || kind == N_CONTINUE ||
       kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return; }
    if kind == N_MEMBER || kind == N_EXPR_STMT { node = n.left; continue; }
    if kind == N_UNARY && n.integer != T_BITAND { node = n.left; continue; }
    if kind == N_BINARY {
        let op = n.integer;
        if !deps_only && c.track_bounds {
            if (op == T_DIV || op == T_MOD) && n.right >= 0 && c.nodes[n.right].kind == N_INTEGER && c.nodes[n.right].integer > 0 {
                opt_mark_index_vars(c, n.left);
            } else if op >= T_LT && op <= T_GTEQ {
                if n.right >= 0 && c.nodes[n.right].kind == N_CALL && c.nodes[n.right].symbol >= 0 &&
                   (c.symbols[c.nodes[n.right].symbol].flags & S_BUILTIN) != 0 && c.symbols[c.nodes[n.right].symbol].index == 21 {
                    opt_mark_index_vars(c, n.left);
                } else if n.left >= 0 && c.nodes[n.left].kind == N_CALL && c.nodes[n.left].symbol >= 0 &&
                          (c.symbols[c.nodes[n.left].symbol].flags & S_BUILTIN) != 0 && c.symbols[c.nodes[n.left].symbol].index == 21 {
                    opt_mark_index_vars(c, n.right);
                }
            }
        }
        let nl = n.left; let nr = n.right;
        let lk = if nl >= 0 { c.nodes[nl].kind } else { -1 };
        let rk = if nr >= 0 { c.nodes[nr].kind } else { -1 };
        let l_skip = lk < 0 || (lk >= N_INTEGER && lk <= N_NULL);
        let r_skip = rk < 0 || (rk >= N_INTEGER && rk <= N_NULL);
        if l_skip && r_skip { return; }
        if l_skip { node = nr; continue; }
        if r_skip { node = nl; continue; }
        if lk == N_NAME { opt_collect_name(p, c, nl, deps_only); }
        else { opt_collect(p, c, nl, deps_only); }
        node = nr; continue;
    }
    if kind == N_BLOCK {
        var child = n.first;
        while child >= 0 {
            if c.nodes[child].kind == N_NAME { opt_collect_name(p, c, child, deps_only); } else { opt_collect(p, c, child, deps_only); }
            child = c.nodes[child].next;
        }
        return;
    }
    if ((OPT_COLLECT_SPECIAL >> (kind as u64)) & 1) != 0 {
        if kind == N_YIELD {
            if c.track_deps || deps_only { c.cur_flags |= OPT_PRE_STRICT_BAD; }
            if n.left >= 0 { opt_collect(p, c, n.left, deps_only); }
            if !deps_only && n.aux >= 0 && n.aux < p.coro.yields.len {
                let cy = p.coro.yields[n.aux];
                for ki in (cy.kept_start as i64)..(cy.kept_start as i64) + (cy.kept_len) {
                    let kp = p.coro.kept[ki];
                    if kp.sym >= 0 { opt_collect_fact(c, kp.sym, OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN, 0); }
                    if kp.store_node >= 0 { opt_collect(p, c, kp.store_node, false); }
                    if kp.load_node >= 0 { opt_collect(p, c, kp.load_node, false); }
                }
            }
            return;
        }
        if kind == N_FOR && (n.flags & F_CORO) != 0 && !deps_only {
            let fi = coro_for_find(p, node);
            if fi >= 0 {
                let info = p.coro.for_loops[fi];
                if info.ctr_sym >= 0 { opt_collect_fact(c, info.ctr_sym, OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN, 0); }
                if info.end_sym >= 0 { opt_collect_fact(c, info.end_sym, OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN, 0); }
            }
        }
        if c.track_deps || deps_only {
            if (c.cur_flags & OPT_PRE_HAS_REGION) == 0 && (kind == N_VARIABLE || kind == N_CALL || kind == N_ARRAY || kind == N_FILL || kind == N_RECORD) {
                if n.type_id >= 13 && n.type_id < c.type_region.len && c.type_region[n.type_id] == 2 {
                    c.cur_flags |= OPT_PRE_HAS_REGION;
                } else if kind == N_VARIABLE && n.first >= 0 {
                    var b = n.first;
                    while b >= 0 {
                        let bt = c.nodes[b].type_id;
                        if bt >= 13 && bt < c.type_region.len && c.type_region[bt] == 2 { c.cur_flags |= OPT_PRE_HAS_REGION; break; }
                        b = c.nodes[b].next;
                    }
                }
            }
            if kind == N_RETURN {
                if n.symbol >= 0 && n.symbol < c.symbols.len {
                    let ret_fn = c.symbols[n.symbol].node;
                    if ret_fn >= 0 && ret_fn != c.cur_fn {
                        let rsym: i64 = c.nodes[ret_fn].symbol;
                        if rsym >= 0 && rsym < c.fn_to_idx.len {
                            let oi = c.fn_to_idx[rsym];
                            if oi >= 0 { opt_collect_dep_val(c, -1 - oi); }
                        }
                    }
                }
            } else if !deps_only && kind == N_VARIABLE {
                if n.right >= 0 && c.nodes[n.right].next >= 0 { c.cur_flags |= OPT_PRE_STRICT_BAD; }
            } else if !deps_only && kind == N_BREAK {
                if n.left >= 0 && c.nodes[n.left].next >= 0 { c.cur_flags |= OPT_PRE_STRICT_BAD; }
            }
        }
        if !deps_only {
            if c.track_bounds && kind == N_INDEX {
                opt_mark_index_vars(c, n.right);
            } else if c.track_bounds && kind == N_SLICE {
                opt_mark_index_vars(c, n.right);
                opt_mark_index_vars(c, n.third);
            } else if c.track_bounds && kind == N_FOR && n.left >= 0 && c.nodes[n.left].kind == N_RANGE {
                opt_mark_index_vars(c, c.nodes[n.left].left);
            } else if kind == N_ASSIGN || kind == N_MULTI_ASSIGN {
                var target = n.left; if kind == N_MULTI_ASSIGN { target = n.first; }
                while target >= 0 {
                    let direct = c.nodes[target].kind == N_NAME;
                    let symbol = if direct { c.nodes[target].symbol } else { check_place_root(p, target) };
                    if symbol >= 0 {
                        opt_collect_fact(c, symbol, if direct { OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN } else { OPT_FACT_WRITTEN }, 0);
                    }
                    if kind != N_MULTI_ASSIGN { break; }
                    target = c.nodes[target].next;
                }
            } else if kind == N_UNARY && n.integer == T_BITAND {
                let symbol = check_place_root(p, n.left);
                if symbol >= 0 { opt_collect_fact(c, symbol, OPT_FACT_ADDRESSED, 0); }
            } else if kind == N_CALL && n.symbol >= 0 {
                if c.count_calls { opt_collect_fact(c, n.symbol, 0, 1); }
                let s: const Symbol& = c.symbols[n.symbol];
                if (s.flags & S_BUILTIN) != 0 && (s.index == 2 || s.index >= 24) && n.first >= 0 {
                    let root = check_place_root(p, n.first);
                    if root >= 0 { opt_collect_fact(c, root, OPT_FACT_WRITTEN, 0); }
                }
            }
        }
        if kind == N_CALL && (c.track_deps || deps_only) {
            if (n.flags & F_DISPATCH) != 0 {
                c.cur_flags |= OPT_PRE_STRICT_BAD;
                var arm = n.third;
                while arm >= 0 {
                    let to = c.nodes[arm].symbol; let target = if to >= 0 { c.symbols[to].node } else { -1 };
                    opt_collect_callee(c, if target >= 0 { c.nodes[target].symbol } else { -1 });
                    arm = c.nodes[arm].next;
                }
            } else if n.symbol < 0 || n.symbol >= c.symbols.len {
                c.cur_flags |= OPT_PRE_STRICT_BAD;
            } else {
                let cs: const Symbol& = c.symbols[n.symbol];
                if (cs.flags & S_BUILTIN) != 0 {
                    if cs.index < 0 || cs.index > 35 || cs.index == 7 || cs.index == 8 || cs.index == 33 || cs.index == 34 {
                        c.cur_flags |= OPT_PRE_STRICT_BAD;
                        if n.aux >= 0 && (cs.index == 33 || cs.index == 34) { opt_collect(p, c, n.aux, true); }
                    }
                } else if (cs.flags & S_EXTERN) != 0 {
                    if !opt_is_bit_extern(p, n.symbol) { c.cur_flags |= OPT_PRE_STRICT_BAD; }
                } else {
                    let callee = cs.node;
                    if callee < 0 || callee >= c.nodes.len || (cs.flags & S_FUNCTION) == 0 ||
                       (c.nodes[callee].kind != N_FUNCTION && c.nodes[callee].kind != N_FUNCTION_VALUE) ||
                       c.nodes[callee].right < 0 {
                        c.cur_flags |= OPT_PRE_STRICT_BAD;
                        if callee >= 0 { c.cur_flags |= OPT_PRE_UNKNOWN; }
                    } else {
                        opt_collect_callee(c, c.nodes[callee].symbol);
                    }
                }
            }
            if !deps_only && n.third >= 0 {
                var arm = n.third;
                while arm >= 0 { opt_collect(p, c, arm, true); arm = c.nodes[arm].next; }
            }
        }
    }
    var child = n.first;
    while child >= 0 {
        let ck = c.nodes[child].kind;
        if ck == N_NAME { opt_collect_name(p, c, child, deps_only); }
        else if ck < N_INTEGER || ck > N_NAME { opt_collect(p, c, child, deps_only); }
        child = c.nodes[child].next;
    }
    if n.left >= 0 && kind != N_RECORD && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD {
        let lk = c.nodes[n.left].kind;
        if lk == N_NAME { opt_collect_name(p, c, n.left, deps_only); }
        else if lk < N_INTEGER || lk > N_NAME { opt_collect(p, c, n.left, deps_only); }
    }
    if n.right >= 0 {
        let rk = c.nodes[n.right].kind;
        if rk == N_NAME { opt_collect_name(p, c, n.right, deps_only); }
        else if rk < N_INTEGER || rk > N_NAME { opt_collect(p, c, n.right, deps_only); }
    }
    if n.third >= 0 && (deps_only || kind != N_CALL) {
        let tk = c.nodes[n.third].kind;
        if tk == N_NAME { opt_collect_name(p, c, n.third, deps_only); }
        else if tk < N_INTEGER || tk > N_NAME { opt_collect(p, c, n.third, deps_only); }
    }
    return;
    }
}
fn opt_collect_fn_range(p: Program&, c: OptCollector&, functions: const i64[:], first: i64, stop: i64,
                        edge_first: i32[:], edge_count: i32[:], fn_flags: u8[:], base: i64) {
    for i in first..stop {
        let fn_node = functions[i];
        if c.track_deps {
            c.cur_fn = fn_node; c.cur_fn_idx = i;
            c.cur_flags = 0; c.last_dep = -2147483648;
            let e0 = if c.slots.len == 0 { c.dep_edges_vec.len } else { c.dep_used };
            opt_collect(p, c, c.nodes[fn_node].right);
            if c.overflow { break; }
            let e1 = if c.slots.len == 0 { c.dep_edges_vec.len } else { c.dep_used };
            let li = i - base;
            edge_first[li] = e0 as i32; edge_count[li] = (e1 - e0) as i32; fn_flags[li] = c.cur_flags;
        } else {
            opt_collect(p, c, c.nodes[fn_node].right);
            if c.overflow { break; }
        }
    }
}
struct OptCollectCtx {
    program: Program&, functions: const i64[:], track_bounds: bool, count_calls: bool,
    track_deps: bool = false, fn_to_idx: const i32[:], sym_owner_idx: const i32[:], type_region: const u8[:],
    uses: OptUseTable&? = null, copy: OptCopy&? = null, leaves: bool = false,
}
struct OptUseTable { symbols: const u8[:] }
// The arrays that the overlapped back end copies, and their sources.
struct OptCopy {
    nodes: const Node[:], types: const Type[:], symbols: const Symbol[:], extra_slots: const i32[:], extra_direct: const i32[:], extras: const NodeExtra[:],
}
struct OptCollectOut {
    entries: OptFactDelta[:], dep_edges: i32[:], edge_first: i32[:], edge_count: i32[:], fn_flags: u8[:],
    used: i64 = 0, dep_used: i64 = 0, overflow: bool = false,
}

fn opt_copy_part<T>(dst: T[:], src: const T[:], part: i64, parts: i64) {
    let first = part * src.len / parts; let stop = (part + 1) * src.len / parts;
    copy_from(dst[first..stop], src[first..stop]);
}
fn opt_copy_parts(p: Program&, from: OptCopy&, part: i64, parts: i64) {
    opt_copy_part<Node>(p.nodes[..], from.nodes, part, parts);
    opt_copy_part<Type>(p.types[..], from.types, part, parts);
    opt_copy_part<Symbol>(p.symbols[..], from.symbols, part, parts);
    opt_copy_part<i32>(p.node_extra_slots[..], from.extra_slots, part, parts);
    opt_copy_part<i32>(p.node_extra_direct[..], from.extra_direct, part, parts);
    opt_copy_part<NodeExtra>(p.node_extras[..], from.extras, part, parts);
}
// Kinds whose symbol field isn't a use: an inlined body's block keeps the
// function it copies, and the others hold a field, variant or loop node.
let OPT_USE_FOREIGN: u64 = (1 << (N_BLOCK as u64)) | (1 << (N_BREAK as u64)) | (1 << (N_CONTINUE as u64)) | (1 << (N_MEMBER as u64)) |
    (1 << (N_RECORD as u64)) | (1 << (N_BINDING as u64)) | (1 << (N_SELF as u64)) | (1 << (N_PATTERN as u64)) | (1 << (N_TYPE_NAME as u64));
struct OptUses { symbols: const u8[:], stamps: i32[>..]&, out: i32[:], used: i64 = 0, current: i32 = 0, overflow: bool = false }
fn opt_note_use(u: OptUses&, symbol: i64) {
    if u.symbols[symbol] == 0 || u.stamps[symbol] == u.current { return; }
    u.stamps[symbol] = u.current;
    if u.used >= u.out.len { u.overflow = true; return; }
    u.out[u.used] = symbol as i32; u.used++;
}
// Every function and global that one node chain names, once.
recursive fn opt_collect_uses(p: Program&, nodes: const Node[:], u: OptUses&, start: i64) {
    var id = start;
    while id >= 0 {
        let n: const Node& = nodes[id];
        let kind = n.kind;
        let next: i64 = n.next;
        if kind >= N_INTEGER && kind <= N_NULL { id = next; continue; }
        // A nested declaration is live only through its uses.
        if kind == N_FUNCTION || kind == N_STRUCT || kind == N_ENUM || kind == N_ALIAS || kind == N_IMPORT { id = next; continue; }
        if n.symbol >= 0 && n.symbol < u.symbols.len && ((OPT_USE_FOREIGN >> (kind as u64)) & 1) == 0 { opt_note_use(u, n.symbol); }
        if kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            // Each arm is a pattern node that holds its case function.
            var arm = n.third;
            while arm >= 0 {
                if nodes[arm].symbol >= 0 { opt_note_use(u, nodes[arm].symbol); }
                arm = nodes[arm].next;
            }
        } else if kind == N_CALL && n.aux >= 0 && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 {
            // alloc_slice and realloc_slice keep the default of new elements here.
            let builtin = p.symbols[n.symbol].index;
            if builtin == 33 || builtin == 34 { opt_collect_uses(p, nodes, u, n.aux); }
        }
        if n.first >= 0 { opt_collect_uses(p, nodes, u, n.first); }
        if n.third >= 0 { opt_collect_uses(p, nodes, u, n.third); }
        // Continue in place down the last child of a node that ends its chain.
        if next < 0 {
            if n.right >= 0 {
                if n.left >= 0 { opt_collect_uses(p, nodes, u, n.left); }
                id = n.right;
            } else { id = n.left; }
            continue;
        }
        if n.left >= 0 { opt_collect_uses(p, nodes, u, n.left); }
        if n.right >= 0 { opt_collect_uses(p, nodes, u, n.right); }
        id = next;
    }
}
// A negative count says that the list did not fit.
fn opt_use_range(ctx: const OptCollectCtx&, symbols: const u8[:], out: OptCollectOut[:], begin: i64, end: i64) {
    let p: Program& = ctx.program;
    let nodes = p.nodes[..];
    var stamps: i32[>..] = []; stamps.resize(symbols.len, 0);
    var u = OptUses { symbols: symbols, stamps: stamps, out: out[begin].dep_edges };
    for bucket in begin..end {
        u.out = out[bucket].dep_edges; u.used = 0;
        let first = bucket * ctx.functions.len / out.len;
        let stop = (bucket + 1) * ctx.functions.len / out.len;
        for i in first..stop {
            u.current++; u.overflow = false;
            let start = u.used;
            let n: const Node& = nodes[ctx.functions[i]];
            opt_collect_uses(p, nodes, u, n.first);
            opt_collect_uses(p, nodes, u, n.right);
            out[bucket].edge_first[i - first] = start as i32;
            out[bucket].edge_count[i - first] = if u.overflow { -1 } else { (u.used - start) as i32 };
        }
    }
}
fn gp_opt_collect_range(ctx: const OptCollectCtx&, out: OptCollectOut[:], begin: i64, end: i64) {
    if begin >= end { return; }
    let copy = ctx.copy;
    if copy != null { for part in begin..end { opt_copy_parts(ctx.program, copy, part, out.len); } return; }
    if ctx.leaves { opt_leaves_range(ctx, out, begin, end); return; }
    let uses = ctx.uses;
    if uses != null { opt_use_range(ctx, uses.symbols, out, begin, end); return; }
    let capacity = out[begin].entries.len;
    var slots: i32[>..] = [];
    var slot_count = 1;
    while slot_count < 2 * capacity { slot_count *= 2; }
    slots.resize(slot_count, -1);
    var empty_facts: OptFact[0] = [];
    var empty_dep_vec: i32[>..] = [];
    let nodes = ctx.program.nodes[..];
    for bucket in begin..end {
        if bucket > begin { for slot in 0..slots.len { slots[slot] = -1; } }
        var c = OptCollector { track_bounds: ctx.track_bounds, count_calls: ctx.count_calls, track_deps: ctx.track_deps,
                               facts: empty_facts[..], nodes: nodes, symbols: ctx.program.symbols[..], entries: out[bucket].entries, slots: slots[..],
                               fn_to_idx: ctx.fn_to_idx, sym_owner_idx: ctx.sym_owner_idx, type_region: ctx.type_region, dep_edges: out[bucket].dep_edges, dep_edges_vec: empty_dep_vec };
        let first = bucket * ctx.functions.len / out.len;
        let stop = (bucket + 1) * ctx.functions.len / out.len;
        opt_collect_fn_range(ctx.program, c, ctx.functions, first, stop, out[bucket].edge_first, out[bucket].edge_count, out[bucket].fn_flags, first);
        out[bucket].overflow = c.overflow;
        if !c.overflow { out[bucket].used = c.used; out[bucket].dep_used = c.dep_used; }
    }
}
fn gp_opt_collect_dispatch(jobs: i64, ctx: const OptCollectCtx&, out: OptCollectOut[:]) -> bool {
    gp_opt_collect_range(ctx, out, 0, out.len);
    return true;
}

let OPT_LEAVES: u8 = 1; // a body that holds a return to another function
let OPT_CALLS_VALUE: u8 = 2; // one that calls a function-typed value
// Adds the functions that a body calls to a list, until it finds a return to another function.
fn opt_walk_leaves(p: const Program&, function: i64, work: i64[>..]&, callees: i32[>..]&) -> u8 {
    var found: u8 = 0; let root = p.nodes[function].right;
    work.clear(); if root >= 0 { work.push(root); }
    while work.len > 0 {
        let id = work.pop();
        let n: const Node& = p.nodes[id];
        if id != root && n.next >= 0 { work.push(n.next); }
        let kind = n.kind;
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_IMPORT || kind == N_STRUCT || kind == N_ENUM || kind == N_ALIAS || kind == N_PATTERN { continue; }
        if kind == N_RETURN && n.symbol >= 0 && n.symbol < p.symbols.len && p.symbols[n.symbol].node != function { return OPT_LEAVES; }
        if kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            var arm = n.third;
            while arm >= 0 {
                let symbol = p.nodes[arm].symbol;
                if symbol >= 0 && p.symbols[symbol].node >= 0 { callees.push(p.symbols[symbol].node); }
                arm = p.nodes[arm].next;
            }
        } else if kind == N_CALL && n.symbol >= 0 {
            let callee: const Symbol& = p.symbols[n.symbol];
            if (callee.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && callee.node >= 0 { callees.push(callee.node); }
        } else if kind == N_CALL { found = OPT_CALLS_VALUE; }
        if n.first >= 0 { work.push(n.first); }
        if n.left >= 0 { work.push(n.left); }
        if n.right >= 0 { work.push(n.right); }
        if n.third >= 0 { work.push(n.third); }
    }
    return found;
}
// A negative count says that the list did not fit.
fn opt_leaves_range(ctx: const OptCollectCtx&, out: OptCollectOut[:], begin: i64, end: i64) {
    var work: i64[>..] = []; var callees: i32[>..] = [];
    for bucket in begin..end {
        let b: OptCollectOut& = out[bucket]; var used = 0;
        let first = bucket * ctx.functions.len / out.len;
        let stop = (bucket + 1) * ctx.functions.len / out.len;
        for i in first..stop {
            callees.clear();
            b.fn_flags[i - first] = opt_walk_leaves(ctx.program, ctx.functions[i], work, callees);
            let fits = callees.len <= b.dep_edges.len - used;
            b.edge_first[i - first] = used as i32; b.edge_count[i - first] = if fits { callees.len as i32 } else { -1 };
            if fits { copy_from(b.dep_edges[used..used + callees.len], callees[..]); used += callees.len; }
        }
    }
}
fn opt_collect_leaves(p: Program&, functions: const i64[:], callees: i32[>..]&, starts: i32[>..]&, counts: i32[>..]&, leaves: u8[>..]&) -> bool {
    let buckets = min(functions.len, p.jobs * 8);
    let capacity = max(2048, functions.len / buckets * 256);
    gp_grow_opt_i32(callees, buckets * capacity);
    var no_entries: OptFactDelta[0] = []; var no_flags: u8[0] = []; var none: i32[0] = [];
    var out: OptCollectOut[>..] = [];
    for b in 0..buckets {
        let first = b * functions.len / buckets; let stop = (b + 1) * functions.len / buckets;
        out.push(OptCollectOut { entries: no_entries[..], dep_edges: callees[b * capacity..(b + 1) * capacity],
                                 edge_first: starts[first..stop], edge_count: counts[first..stop], fn_flags: leaves[first..stop] });
    }
    let ctx = OptCollectCtx { program: p, functions: functions, track_bounds: false, count_calls: false,
                              fn_to_idx: none[..], sym_owner_idx: none[..], type_region: no_flags[..], leaves: true };
    if !gp_opt_collect_dispatch(p.jobs, ctx, out[..]) { return false; }
    for b in 0..buckets {
        for i in b * functions.len / buckets..(b + 1) * functions.len / buckets { starts[i] += (b * capacity) as i32; }
    }
    return true;
}
// Whether a function may be left by a return through it (§7.9): it holds a
// return to another function, or calls a function that may be, directly,
// through dispatch or through a function-typed value. Returns whether any
// emitted function holds a `defer` (§6.6) and any may be left so: only then
// do defer bodies run on the propagation path of such a return. With
// `without_defers`, marks the functions even where no `defer` is held and
// returns whether any may be left.
fn mark_unwinding_functions(p: Program&, without_defers: bool = false) -> bool {
    var functions: i64[>..] = [];
    for id in 0..p.nodes.len {
        let n: const Node& = p.nodes[id];
        if n.kind != N_FUNCTION && n.kind != N_FUNCTION_VALUE { continue; }
        p.nodes[id].flags &= ~F_UNWINDS;
        if (n.flags & (F_CHECKED | F_GENERIC)) == F_CHECKED && n.right >= 0 { functions.push(id); }
    }
    return mark_unwinding_among(p, functions[..], without_defers);
}
// The same for a known list of functions, which holds every function that
// will be emitted and none that is generic.
fn mark_unwinding_among(p: Program&, functions: const i64[:], without_defers: bool = false) -> bool {
    var defers = false;
    for function in functions { p.nodes[function].flags &= ~F_UNWINDS; }
    for n in p.nodes {
        if (n.flags & F_CHECKED) != 0 && (n.kind == N_DEFER || n.kind == N_ASSIGN && n.integer == T_ASSIGN) { defers = true; break; }
    }
    if !defers && !without_defers { return false; }
    // One walk of each body notes the functions it calls, on every thread. Marking
    // then follows those lists until nothing changes, without walking a body again.
    var callees: i32[>..] = []; var starts: i32[>..] = []; var counts: i32[>..] = []; var leaves: u8[>..] = [];
    gp_grow_opt_i32(starts, functions.len); gp_grow_opt_i32(counts, functions.len); gp_grow_opt_u8(leaves, functions.len);
    let walked = p.jobs > 1 && functions.len >= 64 && p.nodes.len >= 32768 && opt_collect_leaves(p, functions, callees, starts, counts, leaves);
    var work: i64[>..] = []; var sites = false;
    for function, i in functions {
        if !walked || counts[i] < 0 {
            starts[i] = callees.len as i32;
            leaves[i] = opt_walk_leaves(p, function, work, callees);
            counts[i] = (callees.len - starts[i]) as i32;
        }
        if leaves[i] == OPT_LEAVES { p.nodes[function].flags |= F_UNWINDS; sites = true; }
    }
    if !sites { return false; }
    // A function-typed value may be any function, so one that may be left is enough.
    for function, i in functions { if leaves[i] == OPT_CALLS_VALUE { p.nodes[function].flags |= F_UNWINDS; } }
    var changed = true;
    while changed {
        changed = false;
        for function, i in functions {
            if (p.nodes[function].flags & F_UNWINDS) != 0 { continue; }
            for callee in callees[starts[i]..starts[i] + counts[i]] {
                if (p.nodes[callee].flags & F_UNWINDS) != 0 { p.nodes[function].flags |= F_UNWINDS; changed = true; break; }
            }
        }
    }
    return sites;
}

// These push rather than resize: a resize can shrink, which would invalidate the tables copied from.
fn gp_grow_opt_types(arr: Type[>..]&, new_len: i64) { while arr.len < new_len { arr.push(Type {}); } }
fn gp_grow_opt_symbols(arr: Symbol[>..]&, new_len: i64) { while arr.len < new_len { arr.push(Symbol {}); } }
fn gp_grow_opt_extras(arr: NodeExtra[>..]&, new_len: i64) { while arr.len < new_len { arr.push(NodeExtra {}); } }
fn gp_grow_opt_slots(arr: i32[>..]&, new_len: i64) { while arr.len < new_len { arr.push(0); } }
// Fill a program's empty tables from another's. A large program's tables take tens of megabytes.
fn opt_copy_program(p: Program&, from: OptCopy&) {
    gp_grow_nodes(p.nodes, from.nodes.len); gp_grow_opt_types(p.types, from.types.len); gp_grow_opt_symbols(p.symbols, from.symbols.len);
    gp_grow_opt_slots(p.node_extra_slots, from.extra_slots.len); gp_grow_opt_slots(p.node_extra_direct, from.extra_direct.len);
    gp_grow_opt_extras(p.node_extras, from.extras.len);
    var no_functions: i64[0] = []; var no_entries: OptFactDelta[0] = []; var no_flags: u8[0] = []; var none: i32[0] = [];
    var out: OptCollectOut[>..] = [];
    out.resize(p.jobs * 4, OptCollectOut { entries: no_entries[..], dep_edges: none[..], edge_first: none[..], edge_count: none[..], fn_flags: no_flags[..] });
    let ctx = OptCollectCtx { program: p, functions: no_functions[..], track_bounds: false, count_calls: false,
                              fn_to_idx: none[..], sym_owner_idx: none[..], type_region: no_flags[..], copy: from };
    if !gp_opt_collect_dispatch(p.jobs, ctx, out[..]) { opt_copy_parts(p, from, 0, 1); }
}

fn opt_collect_parallel(p: Program&, c: OptCollector&, functions: const i64[:],
                        edge_first: i32[>..]&, edge_count: i32[>..]&, fn_flags: u8[>..]&) -> i64 {
    let buckets = min(functions.len, p.jobs * 8);
    let capacity = min(4096, max(128, (functions.len + buckets - 1) / buckets * 64));
    let dep_cap = if c.track_deps { max(2048, (functions.len + buckets - 1) / buckets * 64) } else { 0 };
    var slab: OptFactDelta[>..] = [];
    var dep_slab: i32[>..] = [];
    var ef_slab: i32[>..] = [];
    var ec_slab: i32[>..] = [];
    var fl_slab: u8[>..] = [];
    var results: OptCollectOut[>..] = [];
    // Workers initialize each delta before putting it in the hash table.
    gp_grow_opt_fact_deltas(slab, buckets * capacity);
    if c.track_deps {
        gp_grow_opt_i32(dep_slab, buckets * dep_cap);
        gp_grow_opt_i32(ef_slab, functions.len);
        gp_grow_opt_i32(ec_slab, functions.len);
        gp_grow_opt_u8(fl_slab, functions.len);
    }
    results.resize(buckets, OptCollectOut { entries: slab[..0], dep_edges: dep_slab[..0],
                                            edge_first: ef_slab[..0], edge_count: ec_slab[..0], fn_flags: fl_slab[..0] });
    for b in 0..buckets {
        let first = b * functions.len / buckets;
        let stop = (b + 1) * functions.len / buckets;
        results[b].entries = slab[b * capacity..(b + 1) * capacity];
        if c.track_deps {
            results[b].dep_edges = dep_slab[b * dep_cap..(b + 1) * dep_cap];
            results[b].edge_first = ef_slab[first..stop];
            results[b].edge_count = ec_slab[first..stop];
            results[b].fn_flags = fl_slab[first..stop];
        }
    }
    let ctx = OptCollectCtx { program: p, functions: functions, track_bounds: c.track_bounds, count_calls: c.count_calls,
                              track_deps: c.track_deps, fn_to_idx: c.fn_to_idx, sym_owner_idx: c.sym_owner_idx, type_region: c.type_region };
    let dispatched = gp_opt_collect_dispatch(p.jobs, ctx, results[..]);
    var fallbacks = 0;
    for b in 0..buckets {
        let first = b * functions.len / buckets;
        let stop = (b + 1) * functions.len / buckets;
        if !dispatched || results[b].overflow {
            fallbacks++;
            opt_collect_fn_range(p, c, functions, first, stop, edge_first[..], edge_count[..], fn_flags[..], 0);
        } else {
            for i in 0..results[b].used {
                let entry: const OptFactDelta& = results[b].entries[i];
                opt_collect_fact(c, entry.symbol, entry.flags, entry.calls);
            }
            if c.track_deps {
                let base = c.dep_edges_vec.len as i32;
                if results[b].dep_used > 0 {
                    c.dep_edges_vec.append(results[b].dep_edges[..results[b].dep_used]);
                }
                for i in first..stop {
                    let li = i - first;
                    edge_first[i] = base + results[b].edge_first[li];
                    edge_count[i] = results[b].edge_count[li];
                    fn_flags[i] = results[b].fn_flags[li];
                }
            }
        }
    }
    return fallbacks;
}

// Decide from the call graph which functions no caller may inline: those that
// can reach themselves. A function whose locals other functions use is left to
// opt_finish_function, because inlining those functions can settle it.
fn opt_precompute_inline_deps(p: Program&, o: Optimizer&, reachable: const i64[:],
                              dep_edges: const i32[:], edge_first: const i32[:], edge_count: const i32[:],
                              fn_flags: const u8[:], ext_owner: u8[>..]&) {
    let n = reachable.len;
    if n == 0 { return; }
    for e in dep_edges { if e < 0 { ext_owner[-1 - e] = 1; } }
    var ids: i32[>..] = []; var order: i32[>..] = []; var starts: i32[>..] = []; var self_loop: u8[>..] = [];
    var no_map: i32[0] = [];
    let count = life_tarjan_scc(n, edge_first, edge_count, dep_edges, no_map[..], ids, order, starts, self_loop);
    // By component: a callee is unknown, a call that strict callers refuse, a use
    // of an outer function's locals, and such a use below a recursive function.
    var unknown: u8[>..] = []; unknown.resize(count, 0);
    var strict_bad: u8[>..] = []; strict_bad.resize(count, 0);
    var outer: u8[>..] = []; outer.resize(count, 0);
    var outer_recursion: u8[>..] = []; outer_recursion.resize(count, 0);
    for c in 0..count {
        let first = starts[c] as i64; let stop = starts[c + 1] as i64;
        var in_cycle = stop - first > 1; var recursion = false;
        for at in first..stop {
            let w = order[at] as i64; let flags = fn_flags[w];
            if (flags & OPT_PRE_SELF_LOOP) != 0 { in_cycle = true; }
            if (flags & OPT_PRE_UNKNOWN) != 0 { unknown[c] = 1; }
            if (flags & OPT_PRE_STRICT_BAD) != 0 { strict_bad[c] = 1; }
            if (p.nodes[reachable[w]].flags & F_RECURSIVE) != 0 { recursion = true; }
            for e in (edge_first[w] as i64)..(edge_first[w] as i64) + (edge_count[w]) {
                if dep_edges[e] < 0 { outer[c] = 1; continue; }
                let callee = ids[dep_edges[e]] as i64;
                if callee == c { continue; }
                unknown[c] |= unknown[callee]; strict_bad[c] |= strict_bad[callee];
                outer[c] |= outer[callee]; outer_recursion[c] |= outer_recursion[callee];
            }
        }
        if recursion && outer[c] != 0 { outer_recursion[c] = 1; }
        for at in first..stop {
            let w = order[at] as i64;
            o.fn_outer_recursion[w] = outer_recursion[c];
            var bits: u8 = 0;
            if in_cycle || unknown[c] != 0 { bits = OPT_DEP_KNOWN | OPT_DEP_BAD | OPT_SDEP_BAD; }
            else if ext_owner[w] == 0 { bits = OPT_DEP_KNOWN; }
            if strict_bad[c] != 0 { bits |= OPT_SDEP_BAD; }
            o.function_states[reachable[w]] |= bits;
        }
    }
}

// The order to optimize functions in. A unit is a function together with those
// it can't be told apart from here: functions nested in it, and callees that call
// back into one of these. A unit's level is above those of the functions that it
// calls and may inline. So the units of a level don't depend on each other, and
// the result doesn't depend on how many threads work on them.
root struct OptUnits {
    members: i32[>..] = [], first: i32[>..] = [],
    // The units of each level, the largest first.
    order: i32[>..] = [], level_first: i32[>..] = [],
}
fn opt_plan_units(p: Program&, o: Optimizer&, reachable: const i64[:], dep_edges: const i32[:],
                  edge_first: const i32[:], edge_count: const i32[:], units: OptUnits&) {
    let n = reachable.len;
    var from: i32[>..] = []; var to: i32[>..] = [];
    for i in 0..n {
        if opt_fn_index(p, o, reachable[i]) != i { continue; }
        let owner = opt_fn_index(p, o, p.symbols[p.nodes[reachable[i]].symbol].owner);
        if owner >= 0 && owner != i { from.push(i as i32); to.push(owner as i32); from.push(owner as i32); to.push(i as i32); }
        for e in (edge_first[i] as i64)..(edge_first[i] as i64) + (edge_count[i]) {
            let target = dep_edges[e];
            if target < 0 { from.push(i as i32); to.push(-1 - target); from.push(-1 - target); to.push(i as i32); }
            else if (p.nodes[reachable[target]].flags & F_RECURSIVE) == 0 { from.push(i as i32); to.push(target); }
        }
    }
    var first: i32[>..] = []; first.resize(n + 1, 0);
    var counts: i32[>..] = []; counts.resize(n, 0);
    var targets: i32[>..] = []; targets.resize(to.len, 0);
    for f in from { counts[f] += 1; }
    for i in 0..n { first[i + 1] = first[i] + counts[i]; counts[i] = 0; }
    for f, e in from { targets[first[f] + counts[f]] = to[e]; counts[f] += 1; }
    var self_loop: u8[>..] = []; var no_map: i32[0] = [];
    let count = life_tarjan_scc(n, first[..n], counts[..], targets[..], no_map[..], o.fn_unit, units.members, units.first, self_loop);
    var levels: i64 = 0;
    var weights: i64[>..] = []; weights.resize(count, 0);
    var unit_level: i32[>..] = []; unit_level.resize(count, 0);
    for u in 0..count {
        var level: i32 = 0;
        let begin = units.first[u] as i64; let end = units.first[u + 1] as i64;
        // Members in the order of the program.
        for at in begin + 1..end {
            let member = units.members[at]; var slot = at;
            while slot > begin && units.members[slot - 1] > member { units.members[slot] = units.members[slot - 1]; slot--; }
            units.members[slot] = member;
        }
        for at in begin..end {
            let w = units.members[at] as i64;
            weights[u] += 1 + (edge_count[w]);
            for e in (first[w] as i64)..(first[w + 1] as i64) {
                let callee = o.fn_unit[targets[e]] as i64;
                if callee != u && unit_level[callee] >= level { level = unit_level[callee] + 1; }
            }
        }
        unit_level[u] = level;
        if level >= levels { levels = (level as i64) + 1; }
        for at in begin..end { o.fn_level[units.members[at]] = level; }
    }
    units.level_first.resize(levels + 1, 0);
    for u in 0..count { units.level_first[(unit_level[u] as i64) + 1] += 1; }
    for l in 0..levels { units.level_first[l + 1] += units.level_first[l]; }
    var next: i32[>..] = []; next.append(units.level_first[..levels]);
    units.order.resize(count, 0);
    for u in 0..count { let l = unit_level[u] as i64; units.order[next[l]] = u as i32; next[l] += 1; }
    for l in 0..levels {
        sort(units.order[units.level_first[l]..units.level_first[l + 1]]) { a, b => weights[a] > weights[b] || weights[a] == weights[b] && a < b }
    }
}
fn opt_run_unit(p: Program&, o: Optimizer&, reachable: const i64[:], units: const OptUnits&, unit: i64) {
    for at in (units.first[unit] as i64)..(units.first[unit + 1] as i64) {
        let i = units.members[at] as i64;
        // A function listed twice belongs to its last place.
        if opt_fn_index(p, o, reachable[i]) == i { opt_function(p, o, reachable[i]); }
    }
}
inline fn opt_leaf_cost(p: Program&, id: i64) -> bool {
    let n: const Node& = p.nodes[id]; let k = n.kind;
    return k >= N_INTEGER && k <= N_NULL || k == N_NAME && n.first < 0 && n.left < 0 && n.right < 0 && n.third < 0;
}
// Callers only need the exact cost up to their remaining inlining budget.
recursive fn opt_inline_cost(p: Program&, node: i64, budget: i64, exact: bool) -> i64 {
    if node < 0 { return 0; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NULL || kind == N_NAME && n.first < 0 && n.left < 0 && n.right < 0 && n.third < 0 { return 1; }
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return 0; }
    var cost = 1;
    if !exact && (kind == N_EXPR_STMT || kind == N_EMPTY || kind == N_BLOCK || kind == N_BINDING) { cost = 0; }
    var child = n.first;
    while child >= 0 && cost <= budget {
        if opt_leaf_cost(p, child) { cost += 1; }
        else { cost += opt_inline_cost(p, child, budget - cost, exact); }
        child = p.nodes[child].next;
    }
    if cost <= budget && n.left >= 0 && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD && kind != N_RECORD {
        if opt_leaf_cost(p, n.left) { cost += 1; }
        else { cost += opt_inline_cost(p, n.left, budget - cost, exact); }
    }
    if cost <= budget && n.right >= 0 {
        if opt_leaf_cost(p, n.right) { cost += 1; }
        else { cost += opt_inline_cost(p, n.right, budget - cost, exact); }
    }
    if cost <= budget && n.third >= 0 && (kind != N_CALL || (n.flags & F_DISPATCH) != 0) {
        if opt_leaf_cost(p, n.third) { cost += 1; }
        else { cost += opt_inline_cost(p, n.third, budget - cost, exact); }
    }
    return cost;
}
fn opt_inline_cost_of(p: Program&, o: Optimizer&, fn_node: i64, fi: i64) -> i64 {
    let cached = o.fn_inline_cost[fi] as i64;
    if cached != 0 { return if cached > 0 { cached - 1 } else { -cached }; }
    let probe = OPT_INLINE_MAX + 1;
    let cost = opt_inline_cost(p, p.nodes[fn_node].right, probe, (p.nodes[fn_node].flags & F_INLINE) != 0);
    if cost <= probe { o.fn_inline_cost[fi] = (cost + 1) as i16; }
    else if cost < 32767 { o.fn_inline_cost[fi] = -(cost as i16); }
    return cost;
}
inline fn opt_call_default(p: Program&, n: const Node&) -> i64 {
    if n.kind == N_CALL && n.aux >= 0 && n.symbol >= 0 && n.symbol < p.symbols.len &&
       (p.symbols[n.symbol].flags & S_BUILTIN) != 0 &&
       (p.symbols[n.symbol].index == 33 || p.symbols[n.symbol].index == 34) {
        return n.aux;
    }
    return -1;
}
// Whether the calls below a node lead back to `owner` or to a function that
// uses its locals. Only functions of the same unit can do that, except through
// recursive ones, which may be changing on another thread and count as doing it.
recursive fn opt_tree_uses_owner(p: Program&, o: Optimizer&, node: i64, function_node: i64, owner: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind == N_NAME {
        if n.symbol < 0 || n.symbol >= p.symbols.len { return false; }
        // A function as a value takes what it captures along.
        if (p.symbols[n.symbol].flags & S_FUNCTION) != 0 { return opt_call_uses_owner(p, o, n.symbol, owner); }
        return function_node != owner && p.symbols[n.symbol].owner == owner;
    }
    if kind >= N_INTEGER && kind <= N_STRING || kind == N_EMPTY || kind == N_CONTINUE || kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return false; }
    if function_node != owner && kind == N_RETURN && n.symbol == p.nodes[owner].symbol { return true; }
    if kind == N_CALL {
        if (n.flags & F_DISPATCH) != 0 {
            var arm = n.third;
            while arm >= 0 { if opt_call_uses_owner(p, o, p.nodes[arm].symbol, owner) { return true; } arm = p.nodes[arm].next; }
        } else if opt_call_uses_owner(p, o, n.symbol, owner) { return true; }
        let def_node = opt_call_default(p, n);
        if def_node >= 0 && opt_tree_uses_owner(p, o, def_node, function_node, owner) { return true; }
    }
    var child = n.first; if kind == N_PATTERN { child = -1; }
    while child >= 0 {
        if opt_tree_uses_owner(p, o, child, function_node, owner) { return true; }
        child = p.nodes[child].next;
    }
    if n.left >= 0 && kind != N_RECORD && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD &&
       opt_tree_uses_owner(p, o, n.left, function_node, owner) { return true; }
    // These also own linked expression lists outside their first list.
    var extra = -1;
    if kind == N_VARIABLE && n.right >= 0 { extra = p.nodes[n.right].next; }
    if kind == N_BREAK && n.left >= 0 { extra = p.nodes[n.left].next; }
    while extra >= 0 {
        if opt_tree_uses_owner(p, o, extra, function_node, owner) { return true; }
        extra = p.nodes[extra].next;
    }
    return opt_tree_uses_owner(p, o, n.right, function_node, owner) || opt_tree_uses_owner(p, o, n.third, function_node, owner);
}
recursive fn opt_call_uses_owner(p: Program&, o: Optimizer&, symbol: i64, owner: i64) -> bool {
    if symbol < 0 { return false; }
    let called: const Symbol& = p.symbols[symbol];
    if (called.flags & (S_BUILTIN | S_EXTERN)) != 0 || called.node < 0 { return false; }
    let function_node = called.node as i64;
    if function_node == owner { return true; }
    let fi = opt_fn_index(p, o, function_node);
    if fi < 0 { return true; }
    if o.fn_unit[fi] != o.fn_unit[opt_fn_index(p, o, owner)] { return o.fn_outer_recursion[fi] != 0; }
    if o.dependency_seen.len < o.fn_count { opt_grow_fill<u32>(o.dependency_seen, o.fn_count, 0); }
    if o.dependency_seen[fi] == o.dependency_epoch { return false; }
    o.dependency_seen[fi] = o.dependency_epoch;
    return opt_tree_uses_owner(p, o, p.nodes[function_node].right, function_node, owner);
}
// What a caller needs to know of a body, once it no longer changes.
recursive fn opt_scan_body(p: Program&, o: Optimizer&, node: i64, meta: u8&, nodes: i64&) {
    if node < 0 { return; }
    nodes++;
    let n: const Node& = p.nodes[node]; let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NULL || kind == N_NAME && n.first < 0 && n.left < 0 && n.right < 0 && n.third < 0 { return; }
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE { meta |= OPT_META_SPECIAL; return; }
    if kind == N_FOR || kind == N_WHILE || kind == N_LOOP { meta |= OPT_META_LOOP; }
    else if kind == N_INDEX || kind == N_SLICE ||
       kind == N_BINARY && (n.integer == T_DIV || n.integer == T_MOD) && n.right >= 0 && p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer > 0 {
        meta |= OPT_META_HAS_INDEX;
    } else if kind == N_CALL && opt_call_may_hot_inline(p, o, n) { meta |= OPT_META_HAS_CALL; }
    var child = n.first;
    while child >= 0 { opt_scan_body(p, o, child, meta, nodes); child = p.nodes[child].next; }
    if kind != N_RECORD { opt_scan_body(p, o, n.right, meta, nodes); }
    opt_scan_body(p, o, n.left, meta, nodes);
    if kind == N_VARIABLE && n.right >= 0 {
        child = p.nodes[n.right].next;
        while child >= 0 { opt_scan_body(p, o, child, meta, nodes); child = p.nodes[child].next; }
    } else if kind == N_BREAK && n.left >= 0 {
        child = p.nodes[n.left].next;
        while child >= 0 { opt_scan_body(p, o, child, meta, nodes); child = p.nodes[child].next; }
    }
    if kind == N_CALL { opt_scan_body(p, o, opt_call_default(p, n), meta, nodes); }
    if n.third >= 0 && (kind != N_CALL || (n.flags & F_DISPATCH) != 0) { opt_scan_body(p, o, n.third, meta, nodes); }
}
fn opt_finish_function(p: Program&, o: Optimizer&, node: i64) {
    let fi = opt_fn_index(p, o, node);
    if fi < 0 { return; }
    let n: const Node& = p.nodes[node];
    if (n.flags & (F_RECURSIVE | F_CORO_RESUME_FN)) != 0 || n.right < 0 || opt_inline_cost_of(p, o, node, fi) > OPT_INLINE_MAX ||
       opt_is_parallel_hook(p, n.symbol) {
        o.fn_meta[fi] |= OPT_META_NEVER_INLINE;
        return;
    }
    if (o.function_states[node] & OPT_DEP_KNOWN) == 0 {
        o.dependency_epoch++;
        var bits: u8 = OPT_DEP_KNOWN;
        if opt_tree_uses_owner(p, o, n.right, node, node) { bits |= OPT_DEP_BAD | OPT_SDEP_BAD; }
        o.function_states[node] |= bits;
    }
    var meta: u8 = 0; var nodes = 0; o.scanned = fi; opt_scan_body(p, o, n.right, meta, nodes);
    o.fn_meta[fi] |= meta; o.fn_nodes[fi] = nodes as i32;
}
// A copy fails where its original does (location_token): a library node an
// inline from the library into the program's code copies reports that call,
// o.site, and a copy of a node so re-anchored keeps its place. Copies are
// made in ascending node order, which keeps p.inline_sites sorted.
fn opt_note_sites(p: Program&, first: i64, end: i64, site: i64) {
    let share = p.share;
    if share != null { for id in first..end { share.sites[id] = (site + 1) as i32; } return; }
    let last = p.inline_sites.len - 1;
    if last >= 0 && p.inline_sites[last].end == first && p.inline_sites[last].site == site { p.inline_sites[last].end = end; }
    else { p.inline_sites.push(InlineSite { first: first, end: end, site: site }); }
}
fn opt_note_site(p: Program&, o: Optimizer&, original: i64, copy: i64) {
    let token = location_token(p, original); var site = -1;
    if library_token(p, token) { site = o.site; }
    else if token != p.nodes[original].token { site = token; }
    if site >= 0 { opt_note_sites(p, copy, copy + 1, site); }
}
inline fn opt_push_map(o: Optimizer&, from: i64, to: i64) {
    let at = o.maps_len;
    if at < o.maps.len { o.maps[at] = OptMap { from: from, to: to }; }
    else { o.maps.push(OptMap { from: from, to: to }); }
    o.maps_len = at + 1;
    if from >= 0 {
        if from >= o.sym_remap.len {
            var cap = o.sym_remap.len * 2; if cap <= from { cap = from + 4096; }
            opt_grow_fill<i32>(o.sym_remap, cap, -1);
        }
        o.sym_remap[from] = to as i32;
    }
}
inline fn opt_push_node_map(o: Optimizer&, from: i64, to: i64) {
    let at = o.node_maps_len;
    if at < o.node_maps.len { o.node_maps[at] = OptNodeMap { from: from, to: to }; }
    else { o.node_maps.push(OptNodeMap { from: from, to: to }); }
    o.node_maps_len = at + 1;
}
inline fn opt_copy_fact(o: Optimizer&, from: i64, to: i64) {
    if from >= o.facts.len { opt_fact(o, from); }
    if to >= o.facts.len { opt_fact(o, to); }
    o.facts[to] = o.facts[from]; o.facts[to].literal = -1;
}
// The caller's own variable when an argument is one that neither the caller
// nor the callee ever changes. The inlined body then reads that variable
// instead of a copy. Returns -1 when the parameter needs its own.
fn opt_same_argument(p: const Program&, o: Optimizer&, formal: i64, ty: i64, argument: i64, looping: bool) -> i64 {
    let n: const Node& = p.nodes[argument];
    if n.kind != N_NAME || n.symbol < 0 || n.type_id != ty || (n.flags & F_HAS_EXTRA) != 0 { return -1; }
    // A function passed by name stays that function: calls of the parameter are
    // calls of it already.
    if (p.symbols[n.symbol].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION {
        return if formal < o.facts.len && (o.facts[formal].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) != 0 { -1 } else { n.symbol };
    }
    if looping { return -1; }
    let kind = p.types[ty].kind;
    if (ty <= TYPE_VOID || ty > TYPE_F64) && kind != TY_REF && kind != TY_SLICE { return -1; }
    let s: const Symbol& = p.symbols[n.symbol];
    if s.type_id != ty || s.owner != o.current_function || s.node < 0 || (s.flags & (S_GLOBAL | S_FUNCTION | S_CAPTURE)) != 0 { return -1; }
    let declared = p.nodes[s.node].kind; if declared != N_VARIABLE && declared != N_PARAM { return -1; }
    if n.symbol >= o.facts.len { opt_fact(o, n.symbol); }
    if formal >= o.facts.len { opt_fact(o, formal); }
    let changed = OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED;
    if ((o.facts[n.symbol].flags | o.facts[formal].flags) & changed) != 0 { return -1; }
    return n.symbol;
}
fn opt_call_may_hot_inline(p: Program&, o: Optimizer&, n: const Node&) -> bool {
    if p.optimization <= 0 || (n.flags & F_DISPATCH) != 0 || n.symbol < 0 || n.symbol >= p.symbols.len { return false; }
    let s: const Symbol& = p.symbols[n.symbol];
    if (s.flags & (S_BUILTIN | S_EXTERN)) != 0 || s.node < 0 || p.nodes[s.node].right < 0 ||
       (p.nodes[s.node].flags & (F_INLINE | F_RECURSIVE | F_CORO_RESUME_FN)) != 0 || opt_is_parallel_hook(p, n.symbol) { return false; }
    let threshold = if p.optimization >= 2 { 16 } else { 8 }; let ut = if p.optimization >= 2 { 96 } else { 48 };
    var uses: i64 = if n.symbol < o.facts.len && o.facts[n.symbol].calls > 0 { o.facts[n.symbol].calls } else { 1 };
    var base_b = threshold; if ut / uses > base_b { base_b = ut / uses; } if uses == 1 && base_b < 200 { base_b = 200; }
    var hot_b = threshold; if (ut * 4) / uses > hot_b { hot_b = (ut * 4) / uses; } if uses == 1 && hot_b < 200 { hot_b = 200; }
    if hot_b <= base_b { return false; }
    let csym = p.nodes[s.node].symbol as i64;
    if csym >= 0 && csym < o.fn_to_idx.len {
        let gi = o.fn_to_idx[csym] as i64;
        // Another thread may be working on a function of the same or a higher level.
        if gi >= 0 && gi < o.fn_inline_cost.len &&
           (o.fn_unit[gi] == o.fn_unit[o.scanned] || o.fn_level[gi] < o.fn_level[o.scanned]) {
            let c = o.fn_inline_cost[gi] as i64;
            if c > 0 && c - 1 > hot_b || c < 0 && -c > hot_b { return false; }
        }
    }
    return true;
}
fn opt_clone_local_sym(p: Program&, o: Optimizer&, result: i64, original: i64) -> i64 {
    var symbol = p.symbols[original];
    if symbol.provenance >= 0 { o.clone_has_pos_prov = true; }
    symbol.node = result as i32; symbol.owner = o.current_function as i32; symbol.scope = -2;
    symbol.slot = o.next_slot as i32; o.next_slot++; symbol.next = -1; symbol.flags &= ~(S_PARAMETER | S_GLOBAL | S_CAPTURE);
    let id = add_symbol(p, symbol); p.nodes[result].symbol = id as i32;
    opt_copy_fact(o, original, id);
    return id;
}
recursive fn opt_clone(p: Program&, o: Optimizer&, node: i64, callee: i64, target: i64, in_fix: bool) -> i64 {
    if node < 0 { return -1; }
    var n = p.nodes[node];
    let kind = n.kind;
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE {
        o.clone_has_cap = true; o.clone_tmpl_ok = false;
        let empty = opt_new_node(p, N_EMPTY, n.token); p.nodes[empty].flags = F_CHECKED; p.nodes[empty].type_id = TYPE_VOID as i32; return empty;
    }
    let first = n.first; let left = n.left; let right = n.right; let third = n.third;
    n.first = -1; n.last = -1; n.left = -1; n.right = -1; n.third = -1; n.next = -1;
    let is_ret_callee = in_fix && kind == N_RETURN && n.symbol == callee;
    if kind == N_NAME && in_fix {
        let sym = n.symbol as i64;
        if sym >= 0 && sym < o.sym_remap.len && o.sym_remap[sym] >= 0 {
            n.symbol = o.sym_remap[sym];
        } else if sym >= 0 && sym < p.symbols.len {
            let s: const Symbol& = p.symbols[sym];
            if s.owner >= 0 && (s.flags & (S_FUNCTION | S_TYPE | S_GLOBAL)) == 0 {
                if s.owner != o.current_function {
                    let at = o.pending_captures_len;
                    if at < o.pending_captures.len { o.pending_captures[at] = sym; }
                    else { o.pending_captures.push(sym); }
                    o.pending_captures_len = at + 1;
                }
                o.clone_has_cap = true;
            }
        }
    } else if is_ret_callee {
        n.kind = N_BREAK; n.symbol = target as i32; n.flags &= ~F_NONLOCAL;
        if o.track_bounds { opt_mark_break(o, target); }
    } else if in_fix && kind == N_RETURN && o.current_function >= 0 && n.symbol == p.nodes[o.current_function].symbol {
        n.flags &= ~F_NONLOCAL;
    } else if in_fix && (kind == N_BREAK || kind == N_CONTINUE) {
        let cur_sym = n.symbol as i64;
        var ni = o.node_maps_len;
        while ni > o.node_maps_base {
            ni -= 1;
            if o.node_maps[ni].from == cur_sym { n.symbol = o.node_maps[ni].to as i32; break; }
        }
        if kind == N_BREAK && o.track_bounds { opt_mark_break(o, n.symbol); }
    }
    let result = add_node(p, n);
    if (n.flags & F_HAS_EXTRA) != 0 { node_copy_extra(p, result, node, n.flags); }
    let need_lt = o.clone_tmpl_ok || (o.has_sites && (o.site >= 0 || node >= o.first_site));
    if need_lt {
        let is_lt = library_token(p, n.token);
        if o.has_sites && (o.site >= 0 || node >= o.first_site) && is_lt {
            opt_note_site(p, o, node, result);
        }
        if o.clone_tmpl_ok {
            if o.clone_all_lib {
                if !is_lt || location_token(p, node) != n.token { o.clone_tmpl_ok = false; }
            } else if is_lt { o.clone_tmpl_ok = false; }
        }
    }
    if kind >= N_INTEGER && kind <= N_NULL || kind == N_NAME && first < 0 && left < 0 && right < 0 && third < 0 { return result; }
    if kind == N_BLOCK || kind == N_LOOP || kind == N_WHILE || kind == N_FOR {
        opt_push_node_map(o, node, result);
        if kind == N_BLOCK && (n.flags & F_EARLY) != 0 && (n.flags & F_HAS_EXTRA) != 0 && node_origin(p, node) >= 0 &&
           opt_type_may_need_nr(p, n.type_id) {
            o.inlined_blocks.push(result);
        }
    } else if (kind == N_BINDING || kind == N_VARIABLE) && n.symbol >= 0 && n.symbol < p.symbols.len {
        if p.symbols[n.symbol].node == node {
            opt_push_map(o, n.symbol, opt_clone_local_sym(p, o, result, n.symbol));
        } else if in_fix && kind == N_VARIABLE {
            let sym = n.symbol as i64;
            if sym < o.sym_remap.len && o.sym_remap[sym] >= 0 { p.nodes[result].symbol = o.sym_remap[sym]; }
        }
    }
    let child_fix = in_fix && kind != N_NAME && kind != N_EMPTY;
    if first >= 0 {
        let first_fix = child_fix && kind != N_PATTERN;
        var child = first; var head: i32 = -1; var previous: i64 = -1;
        while child >= 0 {
            let copy = opt_clone(p, o, child, callee, target, first_fix);
            if previous < 0 { head = copy as i32; } else { p.nodes[previous].next = copy as i32; }
            previous = copy;
            child = p.nodes[child].next;
        }
        if is_ret_callee { p.nodes[result].left = head; }
        else { p.nodes[result].first = head; p.nodes[result].last = previous as i32; }
    }
    if left >= 0 {
        if is_ret_callee {
            o.clone_tmpl_ok = false; opt_clone(p, o, left, callee, target, false);
        } else {
            let left_fix = child_fix && kind != N_RECORD && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD;
            p.nodes[result].left = opt_clone(p, o, left, callee, target, left_fix) as i32;
            if kind == N_BREAK {
                var previous: i64 = p.nodes[result].left; var old = p.nodes[left].next;
                while old >= 0 { let copy = opt_clone(p, o, old, callee, target, left_fix); p.nodes[previous].next = copy as i32; previous = copy; old = p.nodes[old].next; }
            }
        }
    }
    if kind == N_RECORD { p.nodes[result].right = right; }
    else if right >= 0 {
        p.nodes[result].right = opt_clone(p, o, right, callee, target, child_fix) as i32;
        if kind == N_VARIABLE {
            var previous: i64 = p.nodes[result].right; var old = p.nodes[right].next;
            while old >= 0 { let copy = opt_clone(p, o, old, callee, target, child_fix); p.nodes[previous].next = copy as i32; previous = copy; old = p.nodes[old].next; }
        }
    }
    if third >= 0 && (kind != N_CALL || (n.flags & F_DISPATCH) != 0) {
        p.nodes[result].third = opt_clone(p, o, third, callee, target, child_fix) as i32;
        if kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            var previous: i64 = p.nodes[result].third; var old = p.nodes[third].next;
            while old >= 0 { let copy = opt_clone(p, o, old, callee, target, child_fix); p.nodes[previous].next = copy as i32; previous = copy; old = p.nodes[old].next; }
        }
    }
    if kind == N_CALL && n.aux >= 0 {
        let def_node = opt_call_default(p, n);
        if def_node >= 0 { o.clone_tmpl_ok = false; p.nodes[result].aux = opt_clone(p, o, def_node, callee, target, child_fix) as i32; }
    }
    return result;
}
fn opt_tmpl_snapshot(p: Program&, o: Optimizer&, fi: i64, body: i64, end: i64, target: i64, map_start: i64, nformals: i64, sym_start: i64) {
    let total_maps = o.maps_len - map_start;
    if total_maps > 32 || end <= body || end - body > 65535 { return; }
    let n0 = o.tmpl_nodes.len; let r0 = o.tmpl_relocs.len; let f0 = o.tmpl_fix.len;
    let nf0 = o.tmpl_nfx.len;
    let b32 = body as i32; let e32 = end as i32; var ok = true; var lcheck = nformals;
    for ri in 0..(end - body) {
        let cur = body + ri; var cn = p.nodes[cur]; var m: u32 = 0;
        if cn.first >= b32 && cn.first < e32 { cn.first -= b32; m |= 1; }   if cn.last >= b32 && cn.last < e32 { cn.last -= b32; m |= 2; }
        if cn.next >= b32 && cn.next < e32 { cn.next -= b32; m |= 4; }     if cn.left >= b32 && cn.left < e32 { cn.left -= b32; m |= 8; }
        if cn.right >= b32 && cn.right < e32 { cn.right -= b32; m |= 16; }  if cn.third >= b32 && cn.third < e32 { cn.third -= b32; m |= 32; }
        o.tmpl_nodes.push(cn);
        if m != 0 { o.tmpl_relocs.push(((ri as u32) << 6) | m); }
        if (cn.flags & F_HAS_EXTRA) != 0 {
            let ex_idx = o.tmpl_extras.len as i32; o.tmpl_extras.push(node_extra_get(p, cur));
            let is_nr = cn.kind == N_BLOCK && (cn.flags & F_EARLY) != 0 && node_origin(p, cur) >= 0 && opt_type_may_need_nr(p, cn.type_id);
            o.tmpl_fix.push(OptTmplFix { rel: ri as i32, kind: if is_nr { 4 } else { 3 }, val: ex_idx });
        }
        let ck = cn.kind; let csym = cn.symbol as i64;
        if ck == N_NAME {
            if csym >= sym_start {
                var found = -1;
                for s in 0..total_maps { if o.maps[map_start + s].to == csym { found = s; break; } }
                if found < 0 { ok = false; break; }
                o.tmpl_nfx.push(((ri as u32) << 5) | (found as u32));
            }
        } else if (ck == N_BINDING || ck == N_VARIABLE) && csym >= sym_start {
            if csym < p.symbols.len && p.symbols[csym].node == cur && lcheck < total_maps && o.maps[map_start + lcheck].to == csym {
                o.tmpl_fix.push(OptTmplFix { rel: ri as i32, kind: 5, val: o.maps[map_start + lcheck].from as i32 }); lcheck++;
            } else { ok = false; break; }
        } else if ck == N_BREAK || ck == N_CONTINUE {
            if csym == target { o.tmpl_fix.push(OptTmplFix { rel: ri as i32, kind: 1, val: 0 }); }
            else if cn.symbol >= b32 && cn.symbol < e32 { o.tmpl_fix.push(OptTmplFix { rel: ri as i32, kind: 2, val: cn.symbol - b32 }); }
            else { ok = false; break; }
        } else if ck == N_RETURN { ok = false; break; }
    }
    if ok && lcheck == total_maps {
        if o.fn_tmpl.len < o.fn_count { opt_grow_fill<OptTmpl>(o.fn_tmpl, o.fn_count, OptTmpl {}); }
        o.fn_tmpl[fi] = OptTmpl { n0: n0, n1: o.tmpl_nodes.len, r0: r0, r1: o.tmpl_relocs.len, f0: f0, f1: o.tmpl_fix.len, nf0: nf0, nf1: o.tmpl_nfx.len, all_lib: o.clone_all_lib };
        o.fn_memo[fi] |= OPT_MEMO_TMPL;
    }
}
fn opt_tmpl_apply(p: Program&, o: Optimizer&, fi: i64, target: i64, nformals: i64) -> i64 {
    let t = o.fn_tmpl[fi];
    let base = node_end(p); let b32 = base as i32; let ncount = t.n1 - t.n0;
    let share = p.share;
    if share != null {
        copy_from(p.nodes[base..base + ncount], o.tmpl_nodes[t.n0..t.n1]);
        share.nodes.at += ncount;
    } else { p.nodes.append(o.tmpl_nodes[t.n0..t.n1]); }
    if t.all_lib && o.site >= 0 { opt_note_sites(p, base, base + ncount, o.site); }
    for r in o.tmpl_relocs[t.r0..t.r1] {
        let m = r & 63; let d: Node& = p.nodes[base + ((r >> 6) as i64)];
        if m == 4 { d.next += b32; continue; }
        if (m & 1) != 0 { d.first += b32; }   if (m & 2) != 0 { d.last += b32; }
        if (m & 4) != 0 { d.next += b32; }    if (m & 8) != 0 { d.left += b32; }
        if (m & 16) != 0 { d.right += b32; }  if (m & 32) != 0 { d.third += b32; }
    }
    var lslot = nformals;
    for fi2 in t.f0..t.f1 {
        let fx = o.tmpl_fix[fi2]; let dst = base + (fx.rel); let fk = fx.kind;
        if fk == 5 { o.tmpl_smap[lslot] = opt_clone_local_sym(p, o, dst, fx.val) as i32; lslot++; }
        else if fk == 1 { p.nodes[dst].symbol = target as i32; if o.track_bounds { opt_mark_break(o, target); } }
        else if fk == 2 {
            let tgt = base + (fx.val); p.nodes[dst].symbol = tgt as i32;
            if p.nodes[dst].kind == N_BREAK && o.track_bounds { opt_mark_break(o, tgt); }
        } else {
            node_extra_put(p, dst, o.tmpl_extras[fx.val]);
            if fk == 4 { o.inlined_blocks.push(dst); }
        }
    }
    for nf in o.tmpl_nfx[t.nf0..t.nf1] {
        p.nodes[base + ((nf >> 5) as i64)].symbol = o.tmpl_smap[(nf & 31) as i64];
    }
    return base;
}
fn opt_capture(p: Program&, o: Optimizer&, function_node: i64, symbol: i64) {
    if function_node < 0 || symbol < 0 || symbol >= p.symbols.len { return; }
    let owner = p.symbols[symbol].owner; let flags = p.symbols[symbol].flags;
    if owner < 0 || owner == function_node || (flags & (S_FUNCTION | S_TYPE | S_GLOBAL)) != 0 { return; }
    var binding = node_captures(p, function_node); var last = -1;
    while binding >= 0 { if p.nodes[binding].symbol == symbol { return; } last = binding; binding = p.nodes[binding].next; }
    let name_token = p.symbols[symbol].name_token; let type_id = p.symbols[symbol].type_id;
    let capture = opt_new_node(p, N_BINDING, name_token); p.nodes[capture].symbol = symbol as i32; p.nodes[capture].type_id = type_id;
    if last < 0 { set_node_captures(p, function_node, capture); }
    else { p.nodes[last].next = capture as i32; }
    p.nodes[function_node].flags |= F_CAPTURE; p.symbols[symbol].flags |= S_CAPTURE;
}

fn opt_new_node(p: Program&, kind: i64, token: i64) -> i64 {
    return add_node(p, Node { kind: kind as i32, token: token as i32 });
}
fn opt_temporary(p: Program&, o: Optimizer&, owner: i64, scope: i64, token: i64, ty: i64, value: i64) -> i64 {
    let node = opt_new_node(p, N_VARIABLE, token);
    let slot = o.next_slot; o.next_slot++;
    let symbol = add_symbol(p, Symbol { name_token: token as i32, type_id: ty as i32, node: node as i32, scope: -2, slot: slot as i32, owner: owner as i32 });
    opt_fact(o, symbol); o.facts[symbol] = OptFact {};
    p.nodes[node].symbol = symbol as i32; p.nodes[node].type_id = ty as i32; p.nodes[node].right = value as i32;
    p.nodes[node].scope = scope as i32; p.nodes[node].flags = F_CHECKED;
    return node;
}
fn opt_is_parallel_hook(p: Program&, symbol: i64) -> bool {
    let tok = p.symbols[symbol].name_token;
    if tok < 0 || tok >= p.tokens.len { return false; }
    let t: const Token& = p.tokens[tok];
    let len = t.end - t.start;
    if len < 10 || p.text[t.start] != 'g' || p.text[t.start + 1] != 'p' || p.text[t.start + 2] != '_' { return false; }
    let name = p.text[t.start..t.end];
    if len > 8 && same_bytes(name[..8], "gp_grow_") { return true; }
    if len > 9 && (same_bytes(name[..9], "gp_ahead_") || same_bytes(name[..8], "gp_pool_")) { return true; }
    if len > 11 && same_bytes(name[..11], "gp_overlap_") { return true; }
    return same_bytes(name, "gp_native_available") || same_bytes(name, "gp_default_jobs") ||
           same_bytes(name, "gp_barrier") || same_bytes(name, "gp_spmd_claim") ||
           same_bytes(name, "gp_editor_tool") || same_bytes(name, "gp_sha256_blocks") ||
           same_bytes(name, "gp_watch_probe_events") || same_bytes(name, "gp_watch_write_spliced") ||
           same_bytes(name, "gp_watch_daemon_check") || same_bytes(name, "gp_watch_output_matches") ||
           same_bytes(name, "gp_daemon_client") || same_bytes(name, "gp_daemon_serve_next") || same_bytes(name, "gp_daemon_serve_finish") ||
           same_bytes(name, "gp_publish_island_cache") ||
           same_bytes(name, "gp_parse_dispatch") || same_bytes(name, "gp_parse_spmd_dispatch") ||
           same_bytes(name, "gp_wasm_dispatch") || same_bytes(name, "gp_cgen_dispatch") ||
           same_bytes(name, "gp_opt_collect_dispatch") || same_bytes(name, "gp_opt_body_dispatch") ||
           same_bytes(name, "gp_opt_spmd_dispatch") || same_bytes(name, "gp_body_spmd_dispatch") ||
           same_bytes(name, "gp_check_dispatch") ||
           same_bytes(name, "gp_life_dispatch") || same_bytes(name, "gp_life_val_dispatch");
}
fn opt_is_rec_pure_type(p: Program&, tid: i64) -> bool {
    if tid < 0 || tid >= p.types.len { return false; }
    let t: const Type& = p.types[tid];
    if t.kind == TY_VOID || t.kind == TY_BOOL || t.kind == TY_FLOAT || t.kind == TY_REF || t.kind == TY_SLICE { return true; }
    if t.kind == TY_INT && t.storage == 0 { return true; }
    return false;
}
// Whether an extern function is one of the runtime's bit operations, which
// become an instruction or two.
fn opt_is_bit_extern(p: Program&, symbol: i64) -> bool {
    let node = p.symbols[symbol].node as i64;
    if node < 0 || p.nodes[node].kind != N_FUNCTION { return false; }
    let at = p.nodes[node].integer;
    if at < 0 || at >= p.tokens.len || p.tokens[at].kind != T_STRLIT { return false; }
    let t: const Token& = p.tokens[at];
    let name = p.text[t.text_start..t.text_start + t.text_len];
    if name.len < 6 || !same_bytes(name[..3], "gs_") { return false; }
    let tail = name[3..];
    return same_bytes(tail, "rotl32") || same_bytes(tail, "rotl64") || same_bytes(tail, "rotr32") || same_bytes(tail, "rotr64") ||
           same_bytes(tail, "byte_swap32") || same_bytes(tail, "byte_swap64") || same_bytes(tail, "clz") || same_bytes(tail, "ctz") ||
           same_bytes(tail, "popcount") || same_bytes(tail, "mul_hi");
}
recursive fn opt_tree_rec_pure(p: Program&, node: i64, owner_sym: i64) -> bool {
    if node < 0 { return true; }
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k >= N_INTEGER && k <= N_NULL || k == N_EMPTY || k == N_CONTINUE { return true; }
    if k == N_NAME { return (n.flags & F_LINEAR_MOVE) == 0; }
    if k == N_DEFER || k == N_FUNCTION || k == N_FUNCTION_VALUE || k == N_ARRAY || k == N_RECORD || k == N_STRING || k == N_MATCH { return false; }
    if k == N_RETURN && n.symbol != owner_sym { return false; }
    if k == N_VARIABLE || k == N_PARAM || k == N_CALL || k == N_IF || k == N_BLOCK || k == N_CAST {
        if n.type_id >= 0 && !opt_is_rec_pure_type(p, n.type_id) { return false; }
    }
    if k == N_CALL {
        if (n.flags & F_DISPATCH) != 0 || n.symbol < 0 || n.symbol >= p.symbols.len { return false; }
        let sf = p.symbols[n.symbol].flags;
        if (sf & S_EXTERN) != 0 && !opt_is_bit_extern(p, n.symbol) { return false; }
        if (sf & S_BUILTIN) != 0 {
            let bi = p.symbols[n.symbol].index;
            if bi != 4 && bi != 5 && bi != 21 { return false; }
        }
    }
    var ch = n.first;
    while ch >= 0 { if !opt_tree_rec_pure(p, ch, owner_sym) { return false; } ch = p.nodes[ch].next; }
    if n.left >= 0 && k != N_VARIABLE && k != N_PARAM && k != N_FIELD { if !opt_tree_rec_pure(p, n.left, owner_sym) { return false; } }
    if n.right >= 0 { if !opt_tree_rec_pure(p, n.right, owner_sym) { return false; } }
    if n.third >= 0 && k != N_CALL { if !opt_tree_rec_pure(p, n.third, owner_sym) { return false; } }
    return true;
}
fn opt_callee_rec_pure(p: Program&, fn_node: i64) -> bool {
    let fn_n: const Node& = p.nodes[fn_node];
    if (fn_n.flags & (F_RECURSIVE | F_EXPORT | F_THREAD | F_NONLOCAL | F_UNWINDS)) != 0 { return false; }
    var param = fn_n.first;
    while param >= 0 {
        if !opt_is_rec_pure_type(p, p.nodes[param].type_id) { return false; }
        param = p.nodes[param].next;
    }
    return opt_tree_rec_pure(p, fn_n.right, fn_n.symbol);
}
recursive fn opt_type_has_region_buf(p: Program&, type_region: u8[>..]&, tid: i64) -> bool {
    if tid < 13 || tid >= p.types.len { return false; }
    let cached = type_region[tid];
    if cached != 0 { return cached == 2; }
    type_region[tid] = 1;
    let t: const Type& = p.types[tid];
    let k = t.kind;
    if k == TY_ARRAY {
        if t.array_kind != A_FIXED && !(t.array_kind == A_LIMITED && t.count >= 0) || opt_type_has_region_buf(p, type_region, t.element) {
            type_region[tid] = 2; return true;
        }
        return false;
    }
    if k == TY_STRUCT || k == TY_ENUM || k == TY_TUPLE {
        var f = t.first;
        while f >= 0 {
            if opt_type_has_region_buf(p, type_region, p.nodes[f].type_id) { type_region[tid] = 2; return true; }
            f = p.nodes[f].next;
        }
    }
    return false;
}
recursive fn opt_type_has_region(p: Program&, o: Optimizer&, tid: i64) -> bool {
    if tid < 13 || tid >= p.types.len { return false; }
    if tid >= o.type_region.len { opt_grow_fill<u8>(o.type_region, p.types.len, 0); }
    return opt_type_has_region_buf(p, o.type_region, tid);
}
recursive fn opt_tree_has_region(p: Program&, o: Optimizer&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k >= N_INTEGER && k <= N_NAME || k == N_EMPTY || k == N_CONTINUE || k == N_FUNCTION || k == N_FUNCTION_VALUE { return false; }
    if k == N_VARIABLE || k == N_ARRAY || k == N_FILL || k == N_RECORD || k == N_CALL {
        if n.type_id >= 13 && opt_type_has_region(p, o, n.type_id) { return true; }
        if k == N_VARIABLE && n.first >= 0 {
            var b = n.first;
            while b >= 0 {
                if p.nodes[b].type_id >= 13 && opt_type_has_region(p, o, p.nodes[b].type_id) { return true; }
                b = p.nodes[b].next;
            }
        }
    }
    var ch = n.first;
    while ch >= 0 { if opt_tree_has_region(p, o, ch) { return true; } ch = p.nodes[ch].next; }
    if n.left >= 0 && k != N_VARIABLE && k != N_PARAM && k != N_FIELD && k != N_RECORD {
        if opt_tree_has_region(p, o, n.left) { return true; }
    }
    if n.right >= 0 && opt_tree_has_region(p, o, n.right) { return true; }
    if n.third >= 0 && k != N_CALL && opt_tree_has_region(p, o, n.third) { return true; }
    return false;
}
fn opt_fn_has_region(p: Program&, o: Optimizer&, fn_node: i64, fi: i64) -> bool {
    if fi < 0 { return false; }
    let cached = o.fn_region[fi];
    if cached != 0 { return cached == 2; }
    let has = opt_tree_has_region(p, o, p.nodes[fn_node].right);
    o.fn_region[fi] = if has { 2 } else { 1 };
    return has;
}
fn opt_share_has_room(share: const TableShare&) -> bool {
    return share_has_room(share.nodes, share.workers) && share_has_room(share.symbols, share.workers) && share_has_room(share.extras, share.workers);
}
recursive fn opt_try_inline(p: Program&, o: Optimizer&, node: i64) -> bool {
    if o.current_function < 0 { return false; }
    let strict = (p.nodes[o.current_function].flags & F_RECURSIVE) != 0;
    let call_flags = p.nodes[node].flags;
    let call_symbol = p.nodes[node].symbol;
    if (call_flags & F_DISPATCH) != 0 || call_symbol < 0 || call_symbol >= p.symbols.len { return false; }
    let sym_flags = p.symbols[call_symbol].flags;
    let callee_node = p.symbols[call_symbol].node;
    if (sym_flags & (S_BUILTIN | S_EXTERN)) != 0 || callee_node < 0 { return false; }
    let callee_flags = p.nodes[callee_node].flags;
    let callee_right = p.nodes[callee_node].right;
    if (callee_flags & (F_CORO_RESUME_FN | F_RECURSIVE)) != 0 || callee_right < 0 { return false; }
    let fi = opt_fn_index(p, o, callee_node); let cur_fi = opt_fn_index(p, o, o.current_function);
    if fi < 0 || cur_fi < 0 || (o.fn_meta[fi] & OPT_META_NEVER_INLINE) != 0 { return false; }
    // Only a callee whose optimized body is certain to be ready, however many threads there are.
    let same_unit = o.fn_unit[fi] == o.fn_unit[cur_fi];
    if !same_unit && o.fn_level[fi] >= o.fn_level[cur_fi] { return false; }
    if p.nodes[callee_node].symbol != call_symbol && opt_is_parallel_hook(p, call_symbol) { return false; }
    // Inlining small or explicitly inline helpers lets the same bounds analysis
    // use the caller's length facts at every optimization level when checkfree runs.
    if p.optimization <= 0 {
        if !p.has_checked_checkfree { return false; }
        if (p.nodes[callee_node].flags & F_INLINE) == 0 && validation_checkfree(p, callee_node) { return false; }
    }
    if (o.function_states[callee_node] & OPT_ACTIVE) != 0 { opt_mark_special(p, o, o.current_function); return false; }
    let rec_pure_only = strict && (callee_flags & F_INLINE) == 0;
    if rec_pure_only && p.optimization < 2 { return false; }
    if same_unit {
        opt_function(p, o, callee_node);
        if (o.fn_meta[fi] & OPT_META_NEVER_INLINE) != 0 { return false; }
    }
    var budget = OPT_INLINE_USUAL;
    let callee_has_reg = opt_fn_has_region(p, o, callee_node, fi);
    if (callee_flags & F_INLINE) == 0 {
        if p.optimization <= 0 {
            budget = 16;
        } else {
            let cf_caller = p.has_checked_checkfree && validation_checkfree(p, o.current_function);
            let special_callee = p.nodes[callee_node].kind != N_FUNCTION ||
                p.symbols[call_symbol].owner >= 0 ||
                (callee_flags & (F_CAPTURE | F_NONLOCAL)) != 0 ||
                node_captures(p, callee_node) >= 0 ||
                node_origin(p, callee_node) >= 0;
            if !cf_caller && !special_callee {
                if !strict && o.cold_depth > 0 { return false; }
                if callee_has_reg && !opt_fn_has_region(p, o, o.current_function, cur_fi) { return false; }
            }
            var threshold = 8; var use_threshold = 48;
            if p.optimization >= 2 {
                if o.loop_depth > 0 || cf_caller || special_callee { threshold = 16; use_threshold = 96; }
                else { threshold = 6; use_threshold = 32; }
            }
            if o.loop_depth > 0 && o.cold_depth == 0 { use_threshold *= 4; }
            if call_symbol >= o.facts.len { opt_fact(o, call_symbol); }
            var uses: i64 = o.facts[call_symbol].calls; if uses < 1 { uses = 1; }
            budget = threshold;
            if use_threshold / uses > budget { budget = use_threshold / uses; }
            if uses == 1 && (o.cold_depth == 0 || cf_caller || special_callee) {
                let single_b = if o.loop_depth > 0 || cf_caller || special_callee { 200 } else { 24 };
                if budget < single_b { budget = single_b; }
            }
            if rec_pure_only && budget > 96 { budget = 96; }
            if budget > OPT_INLINE_USUAL { budget = OPT_INLINE_USUAL; }
        }
    }
    let cost = opt_inline_cost_of(p, o, callee_node, fi);
    if cost > budget && (rec_pure_only || same_unit || cost > OPT_INLINE_MAX || !opt_splits_array(p, o, node, callee_node, fi)) { return false; }
    let callee_first = p.nodes[callee_node].first;
    let call_first = p.nodes[node].first;
    if check_list_count(p, callee_first) != check_list_count(p, call_first) { return false; }
    if rec_pure_only {
        if (o.fn_memo[fi] & OPT_MEMO_RP_KNOWN) == 0 {
            o.fn_memo[fi] |= OPT_MEMO_RP_KNOWN | (if opt_callee_rec_pure(p, callee_node) { OPT_MEMO_RP_OK } else { 0 });
        }
        if (o.fn_memo[fi] & OPT_MEMO_RP_OK) == 0 { return false; }
    }
    if (o.function_states[callee_node] & (if strict { OPT_SDEP_BAD } else { OPT_DEP_BAD })) != 0 { opt_mark_special(p, o, o.current_function); return false; }
    let share = p.share;
    if share != null {
        // The body's copy has to be in one piece.
        let need = o.fn_nodes[fi] + check_list_count(p, callee_first) + 1;
        if need > SHARE_NODES || !opt_share_has_room(share) { share.full = true; return false; }
        share_reserve_nodes(p, share, need);
    }
    if callee_has_reg { o.fn_region[cur_fi] = 2; }
    let call_tok = p.nodes[node].token; let call_ty = p.nodes[node].type_id; let call_scope = p.nodes[node].scope; let call_next = p.nodes[node].next;
    let map_start = o.maps_len; let node_start = o.node_maps_len;
    // A library body copied into the program's code, but into a checkfree
    // function, has its library nodes report at the call (upstream AtCallSite).
    let outer_site = o.site; o.site = -1;
    let callee_is_lib = library_node(p, callee_node);
    if callee_is_lib && (p.nodes[o.current_function].flags & F_CHECKFREE) == 0 {
        let site = location_token(p, node);
        if !library_token(p, site) { o.site = site; }
    }
    o.has_sites = o.site >= 0 || share != null || p.inline_sites.len > 0;
    o.first_site = if share != null { share.nodes.start } else if p.inline_sites.len > 0 { p.inline_sites[0].first } else { p.nodes.len };
    o.clone_has_pos_prov = false; o.clone_has_cap = false;
    let use_tmpl = (o.fn_memo[fi] & OPT_MEMO_TMPL) != 0;
    o.clone_all_lib = callee_is_lib;
    o.clone_tmpl_ok = (o.fn_memo[fi] & OPT_MEMO_TMPL_TRIED) == 0 && (call_symbol < o.facts.len && o.facts[call_symbol].calls > 1 || (callee_flags & F_INLINE) != 0);
    o.fn_memo[fi] |= OPT_MEMO_TMPL_TRIED;
    let share_symbols = share;
    let sym_start = if share_symbols != null { share_symbols.symbols.at } else { p.symbols.len };
    var any_lit_arg = false;
    var f_head: i32 = -1; var f_tail: i64 = -1; var nformals: i64 = 0;
    var same_from: i32[8] = [-1; 8]; var same_to: i32[8] = [-1; 8]; var same_count = 0;
    // A body that loops keeps its own copies: they end with it, so an engine
    // can hold them in registers through the loop.
    let looping = (o.fn_meta[fi] & OPT_META_LOOP) != 0;
    var formal = callee_first; var argument = call_first;
    while formal >= 0 {
        let next = p.nodes[argument].next;
        p.nodes[argument].next = -1;
        let f_tok = p.nodes[formal].token; let f_ty = p.nodes[formal].type_id; let f_sym = p.nodes[formal].symbol as i64;
        let f_prov = p.symbols[f_sym].provenance;
        if f_prov >= 0 { o.clone_has_pos_prov = true; }
        let same = if f_prov < 0 && same_count < 8 { opt_same_argument(p, o, f_sym, f_ty, argument, looping) } else { -1 };
        if same >= 0 {
            if same < o.facts.len && f_sym < o.facts.len { o.facts[same].flags |= o.facts[f_sym].flags; }
            if use_tmpl { o.tmpl_smap[nformals] = same as i32; }
            else if !o.clone_tmpl_ok { opt_push_map(o, f_sym, same); }
            else {
                // A template tells its parameters apart by their symbols, so
                // the names change to the caller's variable after it is made.
                let stand_in = add_symbol(p, Symbol { name_token: f_tok, type_id: f_ty, node: -1, scope: -2, owner: -1 });
                opt_push_map(o, f_sym, stand_in); opt_copy_fact(o, f_sym, stand_in);
                same_from[same_count] = stand_in as i32; same_to[same_count] = same as i32; same_count++;
            }
            nformals++; formal = p.nodes[formal].next; argument = next; continue;
        }
        let slot = o.next_slot; o.next_slot++;
        let local = add_node(p, Node { flags: F_CHECKED | F_INLINED_PARAM, kind: N_VARIABLE, token: f_tok, right: argument, type_id: f_ty, scope: call_scope });
        let lsym = add_symbol(p, Symbol { name_token: f_tok, type_id: f_ty, node: local as i32, scope: -2, slot: slot as i32, owner: o.current_function as i32, provenance: f_prov });
        p.nodes[local].symbol = lsym as i32;
        if o.has_sites && library_token(p, f_tok) { opt_note_site(p, o, formal, local); }
        if f_tail < 0 { f_head = local as i32; } else { p.nodes[f_tail].next = local as i32; }
        f_tail = local;
        if use_tmpl { o.tmpl_smap[nformals] = lsym as i32; } else { opt_push_map(o, f_sym, lsym); }
        nformals++;
        opt_copy_fact(o, f_sym, lsym);
        if (o.facts[lsym].flags & (OPT_FACT_WRITTEN | OPT_FACT_ADDRESSED)) == 0 && opt_literal(p, argument) {
            o.facts[lsym].literal = argument; any_lit_arg = true;
        }
        if o.track_bounds && (o.facts[f_sym].flags & OPT_FACT_INDEX_VAR) != 0 {
            opt_mark_inline_index_vars(p, o, argument);
        }
        formal = p.nodes[formal].next; argument = next;
    }
    var body: i64 = -1;
    if use_tmpl {
        body = opt_tmpl_apply(p, o, fi, node, nformals);
    } else {
        let saved_nbase = o.node_maps_base; o.node_maps_base = node_start;
        body = opt_clone(p, o, callee_right, call_symbol, node, true);
        o.node_maps_base = saved_nbase;
        let clone_end = node_end(p);
        if o.clone_tmpl_ok && !o.clone_has_cap && !o.clone_has_pos_prov {
            opt_tmpl_snapshot(p, o, fi, body, clone_end, node, map_start, nformals, sym_start);
        }
        if same_count > 0 {
            for id in body..clone_end {
                let symbol = p.nodes[id].symbol;
                // A member's symbol is its field's node, so only names count.
                if symbol < sym_start || p.nodes[id].kind != N_NAME { continue; }
                for i in 0..same_count { if same_from[i] == symbol { p.nodes[id].symbol = same_to[i]; break; } }
            }
        }
        if o.pending_captures_len > 0 {
            for pci in 0..o.pending_captures_len { opt_capture(p, o, o.current_function, o.pending_captures[pci]); }
            o.pending_captures_len = 0;
        }
        if o.clone_has_pos_prov {
            let proof_start = o.proof_len;
            for index in map_start..o.maps_len {
                let at = o.proof_len;
                if at < o.proof_old.len { o.proof_old[at] = o.maps[index].from; o.proof_new[at] = o.maps[index].to; }
                else { o.proof_old.push(o.maps[index].from); o.proof_new.push(o.maps[index].to); }
                o.proof_len = at + 1;
            }
            life_clone_provenance(p, o.proof_old[proof_start..o.proof_len], o.proof_new[proof_start..o.proof_len]);
            o.proof_len = proof_start;
        }
        for index in map_start..o.maps_len { let f = o.maps[index].from; if f >= 0 { o.sym_remap[f] = -1; } }
        o.maps_len = map_start; o.node_maps_len = node_start;
    }
    o.site = outer_site;
    let b_first = p.nodes[body].first;
    if b_first >= 0 {
        if f_tail >= 0 { p.nodes[f_tail].next = b_first; f_tail = p.nodes[body].last; }
        else { f_head = b_first; f_tail = p.nodes[body].last; }
    }
    if opt_ws_recording {
        opt_ws_note_node(p, node);
        if (call_flags & F_HAS_EXTRA) != 0 { opt_ws_extra_ids.push(node as i32); opt_ws_extra_pre.push(node_extra_get(p, node)); }
    }
    let coerced = if (call_flags & F_HAS_EXTRA) != 0 { node_coerced_type(p, node) } else { -1 };
    p.nodes[node] = Node {
        flags: F_CHECKED | F_EARLY | F_HAS_EXTRA | (call_flags & (F_DIVERGES | F_TAIL)), kind: N_BLOCK,
        token: call_tok, first: f_head, last: f_tail as i32, next: call_next,
        type_id: call_ty, symbol: call_symbol, scope: call_scope,
    };
    node_extra_put(p, node, NodeExtra { origin: callee_node, coerced_type: coerced });
    if opt_type_may_need_nr(p, call_ty) { o.inlined_blocks.push(node); }
    let meta = o.fn_meta[fi];
    let needs_reopt = any_lit_arg || o.clone_has_cap || (meta & OPT_META_SPECIAL) != 0 || o.hit_depth_limit ||
                      (meta & OPT_META_HAS_CALL) != 0 && o.loop_depth > 0 && o.cold_depth == 0;
    if !needs_reopt {
        if p.optimization > 0 && (meta & OPT_META_HAS_INDEX) != 0 { o.has_index = true; }
    } else if !o.hit_depth_limit {
        var stmt: i64 = b_first;
        while stmt >= 0 { let snext = p.nodes[stmt].next as i64; if opt_descend(p, o, stmt, 2) { opt_node(p, o, stmt, 2); } stmt = snext; }
        opt_clean_block(p, o, node);
    } else { opt_node(p, o, node, 1); }
    return true;
}

// Whether an operation on two constants is one on u64. Either of them can still
// have its own type, as in `1 + 2 < big`. Of smaller unsigned types every value
// is correct as an i64 too, which the other constant may have made them.
fn opt_wide_unsigned(p: Program&, left: i64, right: i64) -> bool {
    return check_numeric_value_type(p, p.nodes[left].type_id) == TYPE_U64 || check_numeric_value_type(p, p.nodes[right].type_id) == TYPE_U64;
}
fn opt_fold_binary(p: Program&, o: Optimizer&, node: i64, n: const Node&) {
    let left: const Node& = p.nodes[n.left];
    if left.kind != N_INTEGER && left.kind != N_BOOL && left.kind != N_FLOAT { return; }
    let right: const Node& = p.nodes[n.right];
    let op = n.integer;
    if left.kind == N_INTEGER && right.kind == N_INTEGER {
        let a = left.integer; let b = right.integer; var result = 0; var folded = true; var comparison = false;
        let unsigned = if op == T_SHL || op == T_SHR { check_unsigned(left.type_id) } else { opt_wide_unsigned(p, n.left, n.right) };
        if op == T_PLUS {
            if p.debug && !opt_add_safe(a, b) { return; }
            if p.debug && !check_unsigned(n.type_id) && check_integer(n.type_id) &&
               (a + b < check_min(n.type_id) || a + b > check_max(n.type_id)) { return; }
            result = opt_wrap(opt_add_bits(a as! u64, b as! u64), n.type_id);
        } else if op == T_MINUS {
            if p.debug && !opt_sub_safe(a, b) { return; }
            if p.debug && !check_unsigned(n.type_id) && check_integer(n.type_id) &&
               (a - b < check_min(n.type_id) || a - b > check_max(n.type_id)) { return; }
            result = opt_wrap(opt_add_bits(opt_add_bits(a as! u64, ~(b as! u64)), 1), n.type_id);
        } else if op == T_MUL {
            if p.debug && !opt_mul_safe(a, b) { return; }
            if p.debug && !check_unsigned(n.type_id) && check_integer(n.type_id) &&
               (a * b < check_min(n.type_id) || a * b > check_max(n.type_id)) { return; }
            result = opt_wrap(opt_mul_bits(a as! u64, b as! u64), n.type_id);
        } else if op == T_DIV || op == T_MOD {
            if b == 0 || !unsigned && a == -9223372036854775808 && b == -1 { return; }
            if unsigned {
                if op == T_DIV { result = ((a as! u64) / (b as! u64)) as! i64; }
                else { result = ((a as! u64) % (b as! u64)) as! i64; }
            } else {
                if op == T_DIV {
                    if p.debug && a == check_min(n.type_id) && b == -1 { return; }
                    result = opt_wrap((a / b) as! u64, n.type_id);
                } else { result = a % b; }
            }
        } else if op == T_BITAND { result = a & b; }
        else if op == T_BITOR { result = a | b; }
        else if op == T_XOR { result = a ^ b; }
        else if op == T_SHL || op == T_SHR {
            if b < 0 || b >= check_integer_bits(left.type_id) { return; }
            if op == T_SHL { result = opt_wrap((a as! u64) << b, n.type_id); }
            else if unsigned { result = ((a as! u64) >> b) as! i64; }
            else { result = a >> b; }
        } else {
            var truth = false; comparison = true;
            if op == T_EQ { truth = a == b; }
            else if op == T_NEQ { truth = a != b; }
            else if op == T_LT { if unsigned { truth = (a as! u64) < (b as! u64); } else { truth = a < b; } }
            else if op == T_LTEQ { if unsigned { truth = (a as! u64) <= (b as! u64); } else { truth = a <= b; } }
            else if op == T_GT { if unsigned { truth = (a as! u64) > (b as! u64); } else { truth = a > b; } }
            else if op == T_GTEQ { if unsigned { truth = (a as! u64) >= (b as! u64); } else { truth = a >= b; } }
            else { folded = false; }
            if truth { result = 1; }
        }
        if folded {
            if p.debug && !comparison && check_integer(n.type_id) && !check_unsigned(n.type_id) &&
               (result < check_min(n.type_id) || result > check_max(n.type_id)) { return; }
            opt_set_integer(p, o, node, result, if comparison { N_BOOL } else { N_INTEGER });
        }
    } else if left.kind == N_BOOL && right.kind == N_BOOL {
        var result = false; var valid = true;
        if op == T_EQ { result = left.integer == right.integer; }
        else if op == T_NEQ { result = left.integer != right.integer; }
        else if op == T_ANDAND { result = left.integer != 0 && right.integer != 0; }
        else if op == T_OROR { result = left.integer != 0 || right.integer != 0; }
        else { valid = false; }
        if valid { opt_set_integer(p, o, node, if result { 1 } else { 0 }, N_BOOL); }
    } else if left.kind == N_FLOAT && right.kind == N_FLOAT {
        var a = node_float(left); var b = node_float(right); var value = 0.0; var valid = true;
        if n.type_id == TYPE_F32 || n.aux == TYPE_F32 { a = (a as! f32); b = (b as! f32); }
        if op == T_PLUS { value = a + b; } else if op == T_MINUS { value = a - b; }
        else if op == T_MUL { value = a * b; } else if op == T_DIV && b != 0.0 { value = a / b; }
        else { valid = false; }
        if valid && value == value && value > -1.0e308 && value < 1.0e308 { opt_set_float(p, o, node, value); }
    }
}

let OPT_NODE_SKIP: u64 = (1 as u64) << N_INTEGER | (1 as u64) << N_STRING | (1 as u64) << N_BOOL | (1 as u64) << N_NULL |
    (1 as u64) << N_EMPTY | (1 as u64) << N_CONTINUE | (1 as u64) << N_FUNCTION | (1 as u64) << N_FUNCTION_VALUE |
    (1 as u64) << N_STRUCT | (1 as u64) << N_ENUM | (1 as u64) << N_ALIAS | (1 as u64) << N_PATTERN;
inline fn opt_name(p: Program&, o: Optimizer&, node: i64, sym: i64) {
    if sym >= 0 && sym < o.facts.len {
        let literal = o.facts[sym].literal as i64;
        if literal >= 0 && (o.facts[sym].flags & (OPT_FACT_WRITTEN | OPT_FACT_ADDRESSED)) == 0 { opt_replace(p, o, node, literal, true); }
    }
}
// Names can be folded immediately, before setting up recursion for
// non-leaves. Apply the same depth limit as opt_node.
inline fn opt_descend(p: Program&, o: Optimizer&, node: i64, depth: i64) -> bool {
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k == N_NAME {
        if depth <= 512 { opt_name(p, o, node, n.symbol); } else { o.hit_depth_limit = true; }
        return false;
    }
    return ((OPT_NODE_SKIP >> (k as u64)) & 1) == 0;
}
fn opt_clean_block(p: Program&, o: Optimizer&, node: i64) {
    var first = p.nodes[node].first; var last = -1; var current = first; var leaves = false;
    while current >= 0 {
        let statement: const Node& = p.nodes[current];
        let next = statement.next;
        if leaves {
            if last >= 0 { opt_set_next(p, o, last, -1); }
            break;
        }
        if statement.kind == N_EMPTY {
            if last < 0 { first = next; } else { opt_set_next(p, o, last, next); }
        } else {
            last = current;
            let sk = statement.kind;
            leaves = sk == N_RETURN || sk == N_BREAK || sk == N_CONTINUE;
            if sk == N_CALL && statement.symbol >= 0 {
                let s: const Symbol& = p.symbols[statement.symbol];
                leaves = (s.flags & S_BUILTIN) != 0 && (s.index == 4 || s.index == 5);
            }
        }
        current = next;
    }
    if p.nodes[node].first != first || p.nodes[node].last != last {
        p.nodes[node].first = first; p.nodes[node].last = last as i32;
    }
}
recursive fn opt_node(p: Program&, o: Optimizer&, start_node: i64, start_depth: i64) {
    var node = start_node;
    var depth = start_depth;
    loop {
    if node < 0 { return; }
    if depth > 512 { o.hit_depth_limit = true; return; }
    let entry: const Node& = p.nodes[node];
    let kind = entry.kind;
    if kind == N_NAME { opt_name(p, o, node, entry.symbol); return; }
    // Checked float literals keep their value when propagation widens their type.
    if ((OPT_NODE_SKIP >> (kind as u64)) & 1) != 0 { return; }
    if kind == N_MEMBER || kind == N_EXPR_STMT || (kind == N_UNARY && entry.integer == T_MUL) || kind == N_YIELD {
        let left = entry.left;
        if left < 0 || !opt_descend(p, o, left, depth + 1) { return; }
        node = left; depth += 1; continue;
    }
    if kind == N_BINARY && entry.integer != T_ANDAND && entry.integer != T_OROR {
        let left = entry.left; let right = entry.right; let op = entry.integer;
        if left >= 0 && opt_descend(p, o, left, depth + 1) { opt_node(p, o, left, depth + 1); }
        if right >= 0 && opt_descend(p, o, right, depth + 1) { opt_node(p, o, right, depth + 1); }
        if (op == T_DIV || op == T_MOD) && right >= 0 && p.optimization > 0 &&
           (p.nodes[node].flags & F_BOUNDS_PROVEN) == 0 &&
           p.nodes[right].kind == N_INTEGER && p.nodes[right].integer > 0 {
            let btid = p.nodes[node].type_id as i64;
            if btid >= 0 && p.types[btid].kind == TY_INT && (p.types[btid].flags & TF_UNSIGNED) == 0 {
                o.has_index = true;
            }
        }
        let lk = p.nodes[left].kind;
        if (lk == N_INTEGER || lk == N_BOOL || lk == N_FLOAT) && lk == p.nodes[right].kind {
            opt_fold_binary(p, o, node, p.nodes[node]);
        }
        return;
    }
    if kind == N_BLOCK {
        var child = entry.first; var prev: i64 = -1; var leaves = false; var dirty = false;
        while child >= 0 {
            let next = p.nodes[child].next;
            if opt_descend(p, o, child, depth + 1) { opt_node(p, o, child, depth + 1); }
            let sn: const Node& = p.nodes[child]; let sk = sn.kind;
            if leaves || sk == N_EMPTY { dirty = true; }
            else {
                prev = child;
                leaves = sk == N_RETURN || sk == N_BREAK || sk == N_CONTINUE ||
                         sk == N_CALL && sn.symbol >= 0 && (p.symbols[sn.symbol].flags & S_BUILTIN) != 0 &&
                         (p.symbols[sn.symbol].index == 4 || p.symbols[sn.symbol].index == 5);
            }
            child = next;
        }
        if dirty || prev != p.nodes[node].last { opt_clean_block(p, o, node); }
        return;
    }
    if kind == N_INDEX {
        let left = entry.left; let right = entry.right;
        if left >= 0 && opt_descend(p, o, left, depth + 1) { opt_node(p, o, left, depth + 1); }
        if right >= 0 && opt_descend(p, o, right, depth + 1) { opt_node(p, o, right, depth + 1); }
        if right >= 0 {
            let index: const Node& = p.nodes[right]; let source: const Node& = p.nodes[left];
            var proven = (p.nodes[node].flags & F_BOUNDS_PROVEN) != 0;
            if !proven && index.kind == N_INTEGER && index.integer >= 0 && source.type_id >= 0 &&
               p.types[source.type_id].kind == TY_ARRAY && p.types[source.type_id].array_kind == A_FIXED &&
               index.integer < p.types[source.type_id].count {
                p.nodes[node].flags |= F_BOUNDS_PROVEN;
                proven = true;
            }
            if !proven && p.optimization > 0 { o.has_index = true; }
        }
        return;
    }
    if kind == N_ASSIGN {
        let left = entry.left; let right = entry.right;
        var target_id = left;
        while target_id >= 0 && p.nodes[target_id].kind == N_MEMBER { target_id = p.nodes[target_id].left; }
        if target_id >= 0 && p.nodes[target_id].kind == N_INDEX {
            let idx_r = p.nodes[target_id].right;
            if idx_r >= 0 && opt_descend(p, o, idx_r, depth + 1) { opt_node(p, o, idx_r, depth + 1); }
            if p.optimization > 0 && (p.nodes[target_id].flags & F_BOUNDS_PROVEN) == 0 {
                var proven = false;
                if idx_r >= 0 && p.nodes[idx_r].kind == N_INTEGER && p.nodes[idx_r].integer >= 0 {
                    let src_l = p.nodes[target_id].left;
                    let src_tid = if src_l >= 0 { p.nodes[src_l].type_id as i64 } else { -1 };
                    if src_tid >= 0 && p.types[src_tid].kind == TY_ARRAY && p.types[src_tid].array_kind == A_FIXED &&
                       p.nodes[idx_r].integer < p.types[src_tid].count {
                        p.nodes[target_id].flags |= F_BOUNDS_PROVEN;
                        proven = true;
                    }
                }
                if !proven { o.has_index = true; }
            }
        }
        if right >= 0 && opt_descend(p, o, right, depth + 1) { node = right; depth += 1; continue; }
        return;
    }
    if kind == N_CALL && entry.third < 0 {
        var child = entry.first;
        while child >= 0 {
            let next = p.nodes[child].next;
            if opt_descend(p, o, child, depth + 1) { opt_node(p, o, child, depth + 1); }
            child = next;
        }
        let left = entry.left;
        if left >= 0 && p.nodes[left].kind != N_NAME && opt_descend(p, o, left, depth + 1) {
            opt_node(p, o, left, depth + 1);
        }
        let n: const Node& = p.nodes[node];
        if n.symbol >= 0 {
            let symbol: const Symbol& = p.symbols[n.symbol];
            if (symbol.flags & S_BUILTIN) != 0 && symbol.index == 21 && n.first >= 0 {
                let receiver: const Node& = p.nodes[n.first]; var length = -1;
                if receiver.kind == N_ARRAY && receiver.right < 0 {
                    length = 0; var item = receiver.first;
                    while item >= 0 { length++; item = p.nodes[item].next; }
                }
                if receiver.kind == N_STRING { length = p.tokens[receiver.token].text_len; }
                if receiver.type_id >= 0 && p.types[receiver.type_id].kind == TY_ARRAY && p.types[receiver.type_id].array_kind == A_FIXED &&
                   receiver.kind == N_NAME { length = p.types[receiver.type_id].count; }
                if receiver.kind == N_ARRAY {
                    var item = receiver.first;
                    while item >= 0 { if !opt_literal(p, item) { length = -1; } item = p.nodes[item].next; }
                }
                if length >= 0 { opt_set_integer(p, o, node, length, N_INTEGER); }
            } else if o.inline_calls && (n.flags & F_DISPATCH) == 0 && (symbol.flags & (S_BUILTIN | S_EXTERN)) == 0 && symbol.node >= 0 {
                opt_try_inline(p, o, node);
            }
        }
        return;
    }
    if kind == N_FLOAT {
        opt_ws_note_node(p, node);
        set_node_float(p.nodes[node], opt_float_value(p, entry.type_id, node_float(entry)));
        return;
    }
    // Inlining can grow the node array. Keep just the traversal fields across child visits.
    let left = entry.left; let right = entry.right;
    let third = entry.third; let first = entry.first;
    let op = entry.integer;
    var left_done = false;
    if kind == N_IF {
        left_done = true;
        if left >= 0 { opt_node(p, o, left, depth + 1); }
        let condition: const Node& = p.nodes[left];
        if condition.kind == N_BOOL {
            let chosen = if condition.integer != 0 { right } else { third };
            if chosen >= 0 { opt_node(p, o, chosen, depth + 1); opt_replace(p, o, node, chosen); }
            else { opt_empty(p, o, node); }
            return;
        }
    } else if kind == N_BINARY && (op == T_ANDAND || op == T_OROR) {
        left_done = true;
        if left >= 0 { opt_node(p, o, left, depth + 1); }
        let value: const Node& = p.nodes[left];
        if value.kind == N_BOOL {
            if op == T_ANDAND && value.integer == 0 || op == T_OROR && value.integer != 0 {
                opt_replace(p, o, node, left); return;
            }
            opt_node(p, o, right, depth + 1); opt_replace(p, o, node, right); return;
        }
    }
    var child = first;
    while child >= 0 {
        let current: const Node& = p.nodes[child];
        let next = current.next;
        if opt_descend(p, o, child, depth + 1) {
            opt_node(p, o, child, depth + 1);
        }
        child = next;
    }
    if kind == N_BREAK && o.track_bounds { opt_mark_break(o, p.nodes[node].symbol); }
    if !left_done && left >= 0 && kind != N_VARIABLE && kind != N_PARAM && kind != N_FIELD && kind != N_RECORD &&
       kind != N_ASSIGN && kind != N_MULTI_ASSIGN {
        if opt_descend(p, o, left, depth + 1) {
            opt_node(p, o, left, depth + 1);
        }
    } else if kind == N_ASSIGN {
        var target_id = left;
        while target_id >= 0 && p.nodes[target_id].kind == N_MEMBER { target_id = p.nodes[target_id].left; }
        if target_id >= 0 && p.nodes[target_id].kind == N_INDEX {
            let idx_r = p.nodes[target_id].right;
            if idx_r >= 0 && opt_descend(p, o, idx_r, depth + 1) { opt_node(p, o, idx_r, depth + 1); }
            if p.optimization > 0 && (p.nodes[target_id].flags & F_BOUNDS_PROVEN) == 0 {
                var proven = false;
                if idx_r >= 0 && p.nodes[idx_r].kind == N_INTEGER && p.nodes[idx_r].integer >= 0 {
                    let src_l = p.nodes[target_id].left;
                    let src_tid = if src_l >= 0 { p.nodes[src_l].type_id as i64 } else { -1 };
                    if src_tid >= 0 && p.types[src_tid].kind == TY_ARRAY && p.types[src_tid].array_kind == A_FIXED &&
                       p.nodes[idx_r].integer < p.types[src_tid].count {
                        p.nodes[target_id].flags |= F_BOUNDS_PROVEN;
                        proven = true;
                    }
                }
                if !proven { o.has_index = true; }
            }
        }
    }
    let in_loop = kind == N_FOR || kind == N_WHILE || kind == N_LOOP;
    var right_cold = false; var third_cold = false;
    if kind == N_IF && o.inline_calls {
        let rc = opt_branch_cold(p, right);
        let tc = third >= 0 && opt_branch_cold(p, third);
        right_cold = rc && !tc;
        third_cold = tc && !rc;
    }
    if right >= 0 {
        if opt_descend(p, o, right, depth + 1) {
            if in_loop { o.loop_depth += 1; }
            if right_cold { o.cold_depth += 1; }
            opt_node(p, o, right, depth + 1);
            if right_cold { o.cold_depth -= 1; }
            if in_loop { o.loop_depth -= 1; }
        }
    }
    if third >= 0 && kind != N_CALL {
        if opt_descend(p, o, third, depth + 1) {
            if third_cold { o.cold_depth += 1; }
            opt_node(p, o, third, depth + 1);
            if third_cold { o.cold_depth -= 1; }
        }
    }
    if kind == N_MEMBER || kind == N_ASSIGN || kind == N_EXPR_STMT || kind == N_RETURN || kind == N_IF { return; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_VARIABLE && n.symbol >= 0 && n.first < 0 {
        opt_fact(o, n.symbol);
        if (o.facts[n.symbol].flags & (OPT_FACT_WRITTEN | OPT_FACT_ADDRESSED)) == 0 && opt_literal(p, n.right) {
            o.facts[n.symbol].literal = n.right;
        }
        if n.type_id >= 13 && o.inline_calls && opt_may_split(p, node) {
            if o.arrays_len < o.arrays.len { o.arrays[o.arrays_len] = node; } else { o.arrays.push(node); }
            o.arrays_len++;
        }
    } else if n.kind == N_BINARY {
        let lk = p.nodes[n.left].kind;
        if (lk == N_INTEGER || lk == N_BOOL || lk == N_FLOAT) && lk == p.nodes[n.right].kind { opt_fold_binary(p, o, node, n); }
    }
    else if n.kind == N_UNARY && n.left >= 0 {
        let value: const Node& = p.nodes[n.left];
        if value.kind == N_INTEGER {
            if n.integer == T_MINUS && (!p.debug || value.integer != check_min(n.type_id)) {
                let bits = opt_add_bits(~(value.integer as! u64), 1);
                opt_set_integer(p, o, node, opt_wrap(bits, n.type_id), N_INTEGER);
            } else if n.integer == T_BITNOT {
                opt_set_integer(p, o, node, opt_wrap(~(value.integer as! u64), n.type_id), N_INTEGER);
            }
        } else if value.kind == N_BOOL && n.integer == T_NOT {
            opt_set_integer(p, o, node, if value.integer == 0 { 1 } else { 0 }, N_BOOL);
        } else if value.kind == N_FLOAT && n.integer == T_MINUS {
            opt_set_float(p, o, node, -node_float(value));
        }
    } else if n.kind == N_CAST && n.left >= 0 {
        let source: const Node& = p.nodes[n.left]; let destination = n.type_id;
        if source.type_id == destination && destination >= 0 && destination < p.types.len &&
           (p.types[destination].kind == TY_INT && p.types[destination].index_type < 0 && p.types[destination].storage == 0 ||
            p.types[destination].kind == TY_FLOAT || p.types[destination].kind == TY_BOOL) {
            opt_replace(p, o, node, n.left);
        } else if source.kind == N_INTEGER && check_integer(destination) {
            if (n.flags & F_UNSIGNED) != 0 || source.integer >= check_min(destination) && source.integer <= check_max(destination) &&
               !(check_unsigned(source.type_id) && source.integer < 0 && destination != TYPE_U64) {
                opt_set_integer(p, o, node, opt_wrap(source.integer as! u64, destination), N_INTEGER);
            }
        } else if source.kind == N_FLOAT && check_float(destination) {
            opt_set_float(p, o, node, node_float(source));
        } else if source.kind == N_INTEGER && check_float(destination) {
            var value = source.integer as f64;
            let unsigned = check_unsigned(check_numeric_value_type(p, source.type_id));
            if unsigned { value = (source.integer as! u64); }
            if destination == TYPE_F32 {
                value = (source.integer as f32);
                if unsigned { value = ((source.integer as! u64) as f32); }
            }
            opt_set_float(p, o, node, value);
        }
    } else if n.kind == N_CALL && n.symbol >= 0 {
        let symbol: const Symbol& = p.symbols[n.symbol];
        if (symbol.flags & S_BUILTIN) != 0 && symbol.index == 21 && n.first >= 0 {
            let receiver: const Node& = p.nodes[n.first]; var length = -1;
            if receiver.kind == N_ARRAY && receiver.right < 0 {
                length = 0; var item = receiver.first;
                while item >= 0 { length++; item = p.nodes[item].next; }
            }
            if receiver.kind == N_STRING { length = p.tokens[receiver.token].text_len; }
            if receiver.type_id >= 0 && p.types[receiver.type_id].kind == TY_ARRAY && p.types[receiver.type_id].array_kind == A_FIXED &&
               receiver.kind == N_NAME { length = p.types[receiver.type_id].count; }
            // Array element expressions still have to execute, even for .len.
            if receiver.kind == N_ARRAY {
                var item = receiver.first;
                while item >= 0 { if !opt_literal(p, item) { length = -1; } item = p.nodes[item].next; }
            }
            if length >= 0 { opt_set_integer(p, o, node, length, N_INTEGER); }
        } else if o.inline_calls && (n.flags & F_DISPATCH) == 0 && (symbol.flags & (S_BUILTIN | S_EXTERN)) == 0 && symbol.node >= 0 {
            opt_try_inline(p, o, node);
        }
    } else if n.kind == N_WHILE && n.left >= 0 && p.nodes[n.left].kind == N_BOOL && p.nodes[n.left].integer == 0 {
        opt_empty(p, o, node);
    } else if n.kind == N_FOR && n.left >= 0 && p.nodes[n.left].kind == N_RANGE {
        let range: const Node& = p.nodes[n.left];
        if p.nodes[range.left].kind == N_INTEGER && p.nodes[range.right].kind == N_INTEGER &&
           (range.flags & F_INCLUSIVE) == 0 {
            let lo = p.nodes[range.left].integer; let hi = p.nodes[range.right].integer;
            let empty = if opt_wide_unsigned(p, range.left, range.right) {
                (lo as! u64) >= (hi as! u64)
            } else { lo >= hi };
            if empty { opt_empty(p, o, node); }
        }
    } else if n.kind == N_INDEX && n.right >= 0 {
        let index: const Node& = p.nodes[n.right]; let source: const Node& = p.nodes[n.left];
        var proven = (n.flags & F_BOUNDS_PROVEN) != 0;
        if !proven && index.kind == N_INTEGER && index.integer >= 0 && source.type_id >= 0 &&
           p.types[source.type_id].kind == TY_ARRAY && p.types[source.type_id].array_kind == A_FIXED &&
           index.integer < p.types[source.type_id].count {
            p.nodes[node].flags |= F_BOUNDS_PROVEN;
            proven = true;
        }
        if !proven && p.optimization > 0 { o.has_index = true; }
    } else if n.kind == N_SLICE {
        if p.optimization > 0 { o.has_index = true; }
    }
    return;
    }
}
recursive fn opt_tail_rewrite(p: Program&, o: Optimizer&, node: i64, function_symbol: i64, loop_node: i64) -> i64 {
    if node < 0 { return 0; }
    let kind = p.nodes[node].kind;
    if kind == N_NAME || kind == N_INTEGER || kind == N_FLOAT || kind == N_BOOL || kind == N_NULL || kind == N_STRING ||
       kind == N_EMPTY || kind == N_CONTINUE || kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return 0; }
    let n_first = p.nodes[node].first; let n_left = p.nodes[node].left;
    let n_right = p.nodes[node].right; let n_third = p.nodes[node].third;
    var changed = 0;
    if kind == N_RETURN && p.nodes[node].symbol == function_symbol && n_first >= 0 && p.nodes[n_first].next < 0 {
        if p.nodes[n_first].kind == N_CALL && p.nodes[n_first].symbol == function_symbol && (p.nodes[n_first].flags & F_DISPATCH) == 0 {
            let n_tok = p.nodes[node].token; let n_scope = p.nodes[node].scope;
            let call_first = p.nodes[n_first].first;
            let function_node = p.symbols[function_symbol].node;
            let inline_body = opt_new_node(p, N_BLOCK, n_tok); p.nodes[inline_body].type_id = TYPE_VOID as i32;
            p.nodes[inline_body].flags = F_CHECKED; p.nodes[inline_body].scope = n_scope;
            var temp_count = 0; var formal = p.nodes[function_node].first; var argument = call_first;
            while formal >= 0 && argument >= 0 {
                let next = p.nodes[argument].next;
                p.nodes[argument].next = -1;
                let temp = opt_temporary(p, o, function_node, n_scope, p.nodes[formal].token, p.nodes[formal].type_id, argument);
                p.nodes[temp].flags |= F_INLINED_PARAM;
                append_child(p, inline_body, temp); temp_count += 1;
                formal = p.nodes[formal].next; argument = next;
            }
            formal = p.nodes[function_node].first;
            var temp = p.nodes[inline_body].first;
            for temp_index in 0..temp_count {
                let next_temp = p.nodes[temp].next;
                let left = opt_new_node(p, N_NAME, p.nodes[formal].token);
                p.nodes[left].symbol = p.nodes[formal].symbol; p.nodes[left].type_id = p.nodes[formal].type_id;
                let right = opt_new_node(p, N_NAME, p.nodes[temp].token);
                p.nodes[right].symbol = p.nodes[temp].symbol; p.nodes[right].type_id = p.nodes[temp].type_id;
                let assign = opt_new_node(p, N_ASSIGN, n_tok);
                p.nodes[assign].left = left as i32; p.nodes[assign].right = right as i32; p.nodes[assign].integer = T_ASSIGN;
                p.nodes[assign].type_id = TYPE_VOID as i32; p.nodes[assign].flags = F_CHECKED;
                append_child(p, inline_body, assign); formal = p.nodes[formal].next; temp = next_temp;
            }
            let jump = opt_new_node(p, N_CONTINUE, n_tok); p.nodes[jump].symbol = loop_node as i32;
            p.nodes[jump].type_id = TYPE_VOID as i32; p.nodes[jump].flags = F_CHECKED;
            append_child(p, inline_body, jump); opt_replace(p, o, node, inline_body); return 1;
        }
    }
    var child = n_first;
    while child >= 0 { changed += opt_tail_rewrite(p, o, child, function_symbol, loop_node); child = p.nodes[child].next; }
    if n_left >= 0 { changed += opt_tail_rewrite(p, o, n_left, function_symbol, loop_node); }
    if n_right >= 0 { changed += opt_tail_rewrite(p, o, n_right, function_symbol, loop_node); }
    if n_third >= 0 { changed += opt_tail_rewrite(p, o, n_third, function_symbol, loop_node); }
    return changed;
}
// Whether the tree holds a `defer` (§6.6, upstream HasDefer). Its body runs
// once the call returns, after the self-call a tail loop would replace.
recursive fn opt_has_defer(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k == N_DEFER { return true; }
    if k >= N_INTEGER && k <= N_NAME || k == N_EMPTY || k == N_CONTINUE || k == N_FUNCTION || k == N_FUNCTION_VALUE { return false; }
    var child = n.first;
    while child >= 0 { if opt_has_defer(p, child) { return true; } child = p.nodes[child].next; }
    return (n.left >= 0 && opt_has_defer(p, n.left)) || (n.right >= 0 && opt_has_defer(p, n.right)) || (n.third >= 0 && opt_has_defer(p, n.third));
}
fn opt_tail_function(p: Program&, o: Optimizer&, node: i64) {
    let n_flags = p.nodes[node].flags; let n_right = p.nodes[node].right;
    if p.optimization < 1 || (n_flags & (F_CAPTURE | F_NONLOCAL | F_CORO_RESUME_FN)) != 0 || n_right < 0 { return; }
    var formal = p.nodes[node].first;
    while formal >= 0 {
        let ty = p.nodes[formal].type_id;
        if ty < 0 || !check_numeric(ty) && ty != TYPE_BOOL { return; }
        formal = p.nodes[formal].next;
    }
    if opt_has_defer(p, n_right) { return; }
    let share = p.share;
    if share != null && !opt_share_has_room(share) { share.full = true; return; }
    let n_tok = p.nodes[node].token; let n_scope = p.nodes[node].scope; let n_sym = p.nodes[node].symbol;
    let loop_node = opt_new_node(p, N_LOOP, n_tok); p.nodes[loop_node].type_id = TYPE_VOID as i32;
    p.nodes[loop_node].flags = F_CHECKED; p.nodes[loop_node].right = n_right; p.nodes[loop_node].scope = n_scope;
    let changed = opt_tail_rewrite(p, o, n_right, n_sym, loop_node);
    if changed == 0 { return; }
    opt_mark_special(p, o, node);
    let body = opt_new_node(p, N_BLOCK, n_tok); p.nodes[body].type_id = TYPE_VOID as i32;
    p.nodes[body].flags = F_CHECKED; p.nodes[body].scope = n_scope; append_child(p, body, loop_node);
    p.nodes[node].right = body as i32;
}
// Intra-procedural bounds proof: marks N_INDEX nodes with F_BOUNDS_PROVEN
// using forward evaluation-order fact propagation over blocks, conditions,
// early-exit guards, loops, length aliases, constant bounds, bitmasks,
// unsigned modulo, and repeated verified accesses.

inline fn opt_unwrap_deref(p: Program&, node: i64) -> i64 {
    var cur = node;
    while cur >= 0 && p.nodes[cur].kind == N_UNARY && p.nodes[cur].integer == T_MUL {
        cur = p.nodes[cur].left;
    }
    return cur;
}

fn opt_array_path_into(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    let cur = opt_unwrap_deref(p, node);
    if cur < 0 { bs.path_sym = -1; return false; }
    let kind = p.nodes[cur].kind;
    let sym = p.nodes[cur].symbol;
    if kind == N_NAME && sym >= 0 {
        let sflags = p.symbols[sym].flags;
        let sty = p.symbols[sym].type_id;
        bs.path_sym = sym;
        bs.path_field = -1;
        bs.path_imm = (sflags & (S_MUTABLE | S_GLOBAL)) == 0 &&
            sty >= 0 && p.types[sty].kind == TY_SLICE &&
            sym < o.facts.len && (o.facts[sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0;
        return true;
    }
    if kind == N_MEMBER && sym >= 0 && p.nodes[cur].left >= 0 {
        let base = opt_unwrap_deref(p, p.nodes[cur].left);
        if base >= 0 && p.nodes[base].kind == N_NAME && p.nodes[base].symbol >= 0 {
            let base_sym = p.nodes[base].symbol;
            if base_sym < o.facts.len && (o.facts[base_sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0 &&
               (p.symbols[base_sym].flags & S_GLOBAL) == 0 && p.symbols[base_sym].type_id >= 0 {
                bs.path_sym = base_sym;
                bs.path_field = sym;
                bs.path_imm = false;
                return true;
            }
        }
    }
    bs.path_sym = -1;
    return false;
}

fn opt_len_target_into(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    if node < 0 { bs.path_sym = -1; return false; }
    let kind = p.nodes[node].kind;
    let sym = p.nodes[node].symbol;
    if kind == N_CALL && sym >= 0 && (p.symbols[sym].flags & S_BUILTIN) != 0 &&
       p.symbols[sym].index == 21 && p.nodes[node].first >= 0 && p.nodes[p.nodes[node].first].next < 0 {
        return opt_array_path_into(p, o, bs, p.nodes[node].first);
    }
    if kind == N_MEMBER && sym < 0 && token_is(p, p.nodes[node].token, "len") {
        return opt_array_path_into(p, o, bs, p.nodes[node].left);
    }
    bs.path_sym = -1;
    return false;
}

inline fn opt_index_safe(p: Program&, o: const OptBoundsFacts&, sym: i64) -> bool {
    if sym < 0 || sym >= p.symbols.len { return false; }
    if (p.symbols[sym].flags & (S_GLOBAL | S_CAPTURE)) != 0 { return false; }
    return sym < o.facts.len && (o.facts[sym].flags & OPT_FACT_ADDRESSED) == 0;
}

inline fn opt_unwrap_wide_cast(p: Program&, node: i64) -> i64 {
    var cur = node;
    while cur >= 0 && p.nodes[cur].kind == N_CAST && p.nodes[cur].left >= 0 {
        let dst = p.nodes[cur].type_id;
        let src = p.nodes[p.nodes[cur].left].type_id;
        if dst < 0 || src < 0 || p.types[dst].kind != TY_INT || p.types[src].kind != TY_INT { break; }
        let su = (p.types[src].flags & TF_UNSIGNED) != 0;
        let du = (p.types[dst].flags & TF_UNSIGNED) != 0;
        let sb = p.types[src].count;
        let db = p.types[dst].count;
        if (su == du && db >= sb) || (su && !du && db > sb) { cur = p.nodes[cur].left; }
        else { break; }
    }
    return cur;
}

fn opt_index_key_into(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    let cur = opt_unwrap_wide_cast(p, node);
    if cur < 0 { bs.key_sym = -1; return false; }
    let kind = p.nodes[cur].kind;
    let sym = p.nodes[cur].symbol;
    if kind == N_NAME && sym >= 0 && opt_index_safe(p, o, sym) {
        let sty = p.symbols[sym].type_id;
        bs.key_sym = sym; bs.key_field = -1; bs.key_ref = sty >= 0 && p.types[sty].kind == TY_REF;
        return true;
    }
    if kind == N_MEMBER && sym >= 0 && p.nodes[cur].left >= 0 {
        let base = opt_unwrap_deref(p, p.nodes[cur].left);
        if base >= 0 && p.nodes[base].kind == N_NAME && p.nodes[base].symbol >= 0 {
            let bsym = p.nodes[base].symbol;
            if opt_index_safe(p, o, bsym) && (o.facts[bsym].flags & OPT_FACT_DIRECT_WRITTEN) == 0 {
                let bty = p.symbols[bsym].type_id;
                bs.key_sym = bsym; bs.key_field = sym;
                bs.key_ref = bty >= 0 && p.types[bty].kind == TY_REF;
                return true;
            }
        }
    }
    bs.key_sym = -1;
    return false;
}

fn opt_may_contain_array(p: Program&, ty: i64) -> bool {
    if ty < 0 || ty >= p.types.len { return true; }
    let k = p.types[ty].kind;
    return k == TY_ARRAY || k == TY_SLICE || k == TY_STRUCT || k == TY_REF || k == TY_ENUM;
}

inline fn opt_type_unsigned(p: Program&, ty: i64) -> bool {
    return ty >= 0 && ty < p.types.len && p.types[ty].kind == TY_INT && (p.types[ty].flags & TF_UNSIGNED) != 0;
}

inline fn opt_key_unsigned_raw(p: Program&, ksym: i64, kfield: i64) -> bool {
    if ksym < 0 { return false; }
    if kfield < 0 { return opt_type_unsigned(p, p.symbols[ksym].type_id); }
    if kfield < p.nodes.len { return opt_type_unsigned(p, p.nodes[kfield].type_id); }
    return false;
}

inline fn opt_has_nonneg(bs: OptBoundState&, sym: i64) -> bool {
    var i = bs.nlen - 1;
    while i >= 0 {
        if bs.nonneg[i] == sym { return true; }
        i--;
    }
    return false;
}

inline fn opt_vec_put<T>(arr: T[>..]&, len: i64&, item: T) {
    if len >= 0 && len < arr.len { arr[len] = item; } else { arr.push(item); }
    len++;
}
fn opt_add_nonneg(bs: OptBoundState&, sym: i64) {
    if sym < 0 || bs.nlen >= 32 || opt_has_nonneg(bs, sym) { return; }
    opt_vec_put(bs.nonneg, bs.nlen, sym);
}

fn opt_add_guard_raw(bs: OptBoundState&, ksym: i64, kfield: i64, kref: bool, asym: i64, afield: i64, aimm: bool) {
    if ksym < 0 || asym < 0 && asym != -2 || bs.glen >= 32 { return; }
    for i in 0..bs.glen {
        let e: const OptBoundGuard& = bs.guards[i];
        if e.index_sym == ksym && e.index_field == kfield && e.arr_sym == asym && e.arr_field == afield { return; }
    }
    opt_vec_put(bs.guards, bs.glen, OptBoundGuard { index_sym: ksym, index_field: kfield, arr_sym: asym, arr_field: afield, index_is_ref: kref, arr_imm_slice: aimm, pos: false });
}

fn opt_mark_guard_pos(bs: OptBoundState&, sym: i64) {
    if sym < 0 || bs.glen == 0 { return; }
    for i in 0..bs.glen {
        if bs.guards[i].index_sym == sym && bs.guards[i].index_field < 0 && !bs.guards[i].pos {
            opt_snap_cow(bs); bs.guards[i].pos = true;
        }
    }
}

fn opt_add_alias_raw(bs: OptBoundState&, sym: i64, asym: i64, afield: i64, aimm: bool, delta: i64, le_only: bool = false) {
    if sym < 0 || asym < 0 || bs.alen >= 16 { return; }
    let alias = OptLenAlias { sym: sym, arr_sym: asym, arr_field: afield, delta: delta, arr_imm_slice: aimm, le_only: le_only };
    for i in 0..bs.alen {
        if bs.aliases[i].sym == sym { opt_snap_cow(bs); bs.aliases[i] = alias; return; }
    }
    opt_vec_put(bs.aliases, bs.alen, alias);
}

fn opt_add_len_min_raw(bs: OptBoundState&, asym: i64, afield: i64, aimm: bool, min_len: i64) {
    if asym < 0 || min_len <= 0 { return; }
    for i in 0..bs.mlen {
        if bs.mins[i].arr_sym == asym && bs.mins[i].arr_field == afield {
            if min_len > bs.mins[i].min_len { opt_snap_cow(bs); bs.mins[i].min_len = min_len; }
            return;
        }
    }
    if bs.mlen >= 32 { return; }
    opt_vec_put(bs.mins, bs.mlen, OptLenMin { arr_sym: asym, arr_field: afield, min_len: min_len, arr_imm_slice: aimm });
}

// Length relations are stored from the shorter array to the longer one.
fn opt_add_len_eq_raw(bs: OptBoundState&, a_sym: i64, a_field: i64, a_imm: bool, b_sym: i64, b_field: i64, b_imm: bool,
                      ordered: bool = false, stable: bool = false) {
    if a_sym < 0 || b_sym < 0 || a_sym == b_sym && a_field == b_field { return; }
    for i in 0..bs.elen {
        let e: const OptLenEq& = bs.eqs[i];
        if e.ordered != ordered || e.stable != stable { continue; }
        if e.a_sym == a_sym && e.a_field == a_field && e.b_sym == b_sym && e.b_field == b_field ||
           !ordered && e.a_sym == b_sym && e.a_field == b_field && e.b_sym == a_sym && e.b_field == a_field { return; }
    }
    if bs.elen >= 8 { return; }
    opt_vec_put(bs.eqs, bs.elen, OptLenEq { a_sym: a_sym, a_field: a_field, b_sym: b_sym, b_field: b_field,
                                            a_imm: a_imm, b_imm: b_imm, ordered: ordered, stable: stable });
}

recursive fn opt_length_le(bs: OptBoundState&, a_sym: i64, a_field: i64, b_sym: i64, b_field: i64, seen: i64 = 0) -> bool {
    if a_sym == b_sym && a_field == b_field { return true; }
    for i in 0..bs.elen {
        let bit = 1 << i;
        if (seen & bit) != 0 { continue; }
        let e: const OptLenEq& = bs.eqs[i];
        if e.a_sym == a_sym && e.a_field == a_field && opt_length_le(bs, e.b_sym, e.b_field, b_sym, b_field, seen | bit) { return true; }
        if !e.ordered && e.b_sym == a_sym && e.b_field == a_field && opt_length_le(bs, e.a_sym, e.a_field, b_sym, b_field, seen | bit) { return true; }
    }
    return false;
}

inline fn opt_snap_save<T>(src: const T[:], count: i64, dst: T[>..]&, dst_len: i64&) {
    for i in 0..count { opt_vec_put(dst, dst_len, src[i]); }
}
inline fn opt_snap_load<T>(dst: T[>..]&, dst_len: i64&, src: const T[:], start: i64, count: i64) {
    dst_len = count;
    for i in 0..count { dst[i] = src[start + i]; }
}
fn opt_snap_materialize(bs: OptBoundState&) {
    for si in (bs.snap_depth - bs.unsaved_snaps)..bs.snap_depth {
        var s = bs.snaps[si];
        s.sg0 = bs.sglen; s.sn0 = bs.snlen; s.sa0 = bs.salen; s.sm0 = bs.smlen; s.se0 = bs.selen;
        opt_snap_save(bs.guards[..], s.glen, bs.snap_guards, bs.sglen);
        opt_snap_save(bs.nonneg[..], s.nlen, bs.snap_nonneg, bs.snlen);
        opt_snap_save(bs.aliases[..], s.alen, bs.snap_aliases, bs.salen);
        opt_snap_save(bs.mins[..], s.mlen, bs.snap_mins, bs.smlen);
        opt_snap_save(bs.eqs[..], s.elen, bs.snap_eqs, bs.selen);
        bs.snaps[si] = s;
    }
    bs.unsaved_snaps = 0;
}
inline fn opt_snap_cow(bs: OptBoundState&) { if bs.unsaved_snaps > 0 { opt_snap_materialize(bs); } }
fn opt_snap_push(bs: OptBoundState&) -> i64 {
    if bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 { return -1; }
    let idx = bs.snap_depth;
    opt_vec_put(bs.snaps, bs.snap_depth, OptBoundSnap { sg0: -1, sn0: 0, sa0: 0, sm0: 0, se0: 0, glen: bs.glen, nlen: bs.nlen, alen: bs.alen, mlen: bs.mlen, elen: bs.elen });
    bs.unsaved_snaps++; return idx;
}
fn opt_snap_restore(bs: OptBoundState&, snap_id: i64) {
    if snap_id < 0 { opt_snap_cow(bs); bs.glen = 0; bs.nlen = 0; bs.alen = 0; bs.mlen = 0; bs.elen = 0; return; }
    let s = bs.snaps[snap_id];
    if s.sg0 < 0 { bs.glen = s.glen; bs.nlen = s.nlen; bs.alen = s.alen; bs.mlen = s.mlen; bs.elen = s.elen; return; }
    opt_snap_load(bs.guards, bs.glen, bs.snap_guards[..], s.sg0, s.glen);
    opt_snap_load(bs.nonneg, bs.nlen, bs.snap_nonneg[..], s.sn0, s.nlen);
    opt_snap_load(bs.aliases, bs.alen, bs.snap_aliases[..], s.sa0, s.alen);
    opt_snap_load(bs.mins, bs.mlen, bs.snap_mins[..], s.sm0, s.mlen);
    opt_snap_load(bs.eqs, bs.elen, bs.snap_eqs[..], s.se0, s.elen);
}

fn opt_snap_discard(bs: OptBoundState&, snap_id: i64) {
    if snap_id < 0 { return; }
    let s = bs.snaps[snap_id];
    bs.snap_depth--;
    if s.sg0 < 0 { bs.unsaved_snaps--; }
    else { bs.sglen = s.sg0; bs.snlen = s.sn0; bs.salen = s.sa0; bs.smlen = s.sm0; bs.selen = s.se0; }
    if bs.snap_depth == 0 { bs.mut_slen = 0; bs.mut_flen = 0; }
}

fn opt_snap_pop(bs: OptBoundState&, snap_id: i64) {
    opt_snap_restore(bs, snap_id);
    opt_snap_discard(bs, snap_id);
}

fn opt_has_len_min_raw(bs: OptBoundState&, asym: i64, afield: i64, needed: i64) -> bool {
    if asym < 0 || needed <= 0 { return false; }
    for i in 0..bs.mlen {
        let m: const OptLenMin& = bs.mins[i];
        if m.min_len >= needed &&
           (m.arr_sym == asym && m.arr_field == afield ||
            bs.elen > 0 && opt_length_le(bs, m.arr_sym, m.arr_field, asym, afield)) {
            return true;
        }
    }
    return false;
}

fn opt_sym_has_guard(bs: OptBoundState&, sym: i64) -> bool {
    if sym < 0 { return false; }
    for i in 0..bs.glen {
        let g: const OptBoundGuard& = bs.guards[i];
        if g.index_sym == sym && g.index_field < 0 { return true; }
    }
    return false;
}

fn opt_sym_const_ub(bs: OptBoundState&, sym: i64) -> i64 {
    if sym < 0 || bs.glen == 0 { return -1; }
    var best: i64 = -1;
    for i in 0..bs.glen {
        let g: const OptBoundGuard& = bs.guards[i];
        if g.index_sym == sym && g.index_field < 0 && g.arr_sym == -2 && g.arr_field > 0 {
            let ub = g.arr_field - 1;
            if best < 0 || ub < best { best = ub; }
        }
    }
    return best;
}

// The largest value an index or bound type of a fixed-size array holds, or -1.
fn opt_fixed_index_upper(p: Program&, ty: i64) -> i64 {
    let length = type_index_length(p, ty);
    if length < 0 { return -1; }
    if (p.types[ty].flags & F_BOUND_TYPE) != 0 { return length; }
    return length - 1;
}
recursive fn opt_upper_bound_const_bs(p: Program&, bs: OptBoundState&, node: i64, use_bs: bool = true) -> i64 {
    if node < 0 { return -1; }
    let cur = opt_unwrap_wide_cast(p, node);
    let n: const Node& = p.nodes[cur];
    if n.kind == N_INTEGER && n.integer >= 0 { return n.integer; }
    if use_bs && n.kind == N_NAME && n.symbol >= 0 {
        let sub = opt_sym_const_ub(bs, n.symbol);
        if sub >= 0 { return sub; }
    }
    if use_bs && n.kind == N_BLOCK && n.first >= 0 {
        let n1: const Node& = p.nodes[n.first];
        if n1.next < 0 && n1.kind == N_BREAK && n1.left >= 0 {
            return opt_upper_bound_const_bs(p, bs, n1.left);
        }
        if n1.kind == N_VARIABLE && n1.first < 0 && n1.symbol >= 0 && n1.right >= 0 && n1.next >= 0 {
            let n2: const Node& = p.nodes[n1.next];
            if n2.next < 0 && n2.kind == N_BREAK && n2.left >= 0 && !opt_sym_has_guard(bs, n1.symbol) {
                let arg_ub = opt_upper_bound_const_bs(p, bs, n1.right);
                if arg_ub >= 0 && arg_ub <= 1048576 {
                    let saved_glen = bs.glen;
                    opt_add_guard_raw(bs, n1.symbol, -1, false, -2, arg_ub + 1, true);
                    let res = opt_upper_bound_const_bs(p, bs, n2.left);
                    bs.glen = saved_glen;
                    return res;
                }
            }
        }
    }
    if n.type_id == TYPE_U8 { return 255; }
    if n.type_id == TYPE_U16 { return 65535; }
    let indexed = opt_fixed_index_upper(p, p.nodes[node].type_id);
    if indexed >= 0 { return indexed; }
    if cur != node {
        let inner = opt_fixed_index_upper(p, n.type_id);
        if inner >= 0 { return inner; }
    }
    if n.kind == N_BINARY && n.left >= 0 && n.right >= 0 {
        let ty = n.type_id;
        let ok_ty = ty == TYPE_I64 || ty == TYPE_U64 || ty == TYPE_U32 || ty == TYPE_U16 || ty == TYPE_U8 || ty == TYPE_I32;
        if !ok_ty { return -1; }
        if n.integer == T_BITAND {
            var mask: i64 = -1;
            if p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer >= 0 { mask = p.nodes[n.right].integer; }
            else if p.nodes[n.left].kind == N_INTEGER && p.nodes[n.left].integer >= 0 { mask = p.nodes[n.left].integer; }
            if mask >= 0 && (ty != TYPE_I32 || mask <= 2147483647) { return mask; }
        } else if n.integer == T_MOD && p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer > 0 {
            let c = p.nodes[n.right].integer;
            if ty != TYPE_I32 || c <= 2147483647 { return c - 1; }
        } else if n.integer == T_DIV && p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer > 0 {
            let lub = opt_upper_bound_const_bs(p, bs, n.left, use_bs);
            if lub >= 0 { return lub / p.nodes[n.right].integer; }
        } else if n.integer == T_SHR && p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer >= 0 && p.nodes[n.right].integer < 63 {
            let lub = opt_upper_bound_const_bs(p, bs, n.left, use_bs);
            if lub >= 0 { return lub >> p.nodes[n.right].integer; }
        } else if use_bs && (n.integer == T_PLUS || n.integer == T_MUL) && (ty == TYPE_I64 || ty == TYPE_U64) {
            let lub = opt_upper_bound_const_bs(p, bs, n.left);
            if lub >= 0 && lub <= 1048576 {
                let rub = opt_upper_bound_const_bs(p, bs, n.right);
                if rub >= 0 && rub <= 1048576 {
                    if n.integer == T_PLUS { return lub + rub; }
                    let prod = lub * rub;
                    if prod <= 1048576 { return prod; }
                }
            }
        }
    }
    return -1;
}

recursive fn opt_is_nonneg(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    let nodes = o.nodes;
    if node < 0 { return false; }
    let cur = opt_unwrap_wide_cast(p, node);
    let kind = nodes[cur].kind;
    if kind == N_INTEGER && nodes[cur].integer >= 0 { return true; }
    if opt_type_unsigned(p, nodes[cur].type_id) { return true; }
    if kind == N_NAME && nodes[cur].symbol >= 0 {
        let sym = nodes[cur].symbol;
        if opt_has_nonneg(bs, sym) { return true; }
        for ai in 0..bs.alen {
            if bs.aliases[ai].sym == sym && bs.aliases[ai].delta == 0 { return true; }
        }
        return false;
    }
    if (kind == N_CALL || kind == N_MEMBER) && opt_len_target_into(p, o, bs, cur) { return true; }
    if kind == N_BINARY {
        let op = nodes[cur].integer; let l = nodes[cur].left; let r = nodes[cur].right;
        let ty = nodes[cur].type_id;
        if op == T_BITAND && opt_upper_bound_const_bs(p, bs, cur, false) >= 0 { return true; }
        if ty >= 0 && p.types[ty].kind == TY_INT {
            if op == T_MOD && r >= 0 && nodes[r].kind == N_INTEGER && nodes[r].integer > 0 { return true; }
            if op == T_DIV && l >= 0 && r >= 0 && nodes[r].kind == N_INTEGER && nodes[r].integer > 0 && opt_is_nonneg(p, o, bs, l) { return true; }
            if op == T_SHR && l >= 0 && opt_is_nonneg(p, o, bs, l) { return true; }
            if (op == T_MUL || op == T_PLUS) && ty == TYPE_I64 && l >= 0 && r >= 0 {
                let lub = opt_upper_bound_const_bs(p, bs, l);
                if lub >= 0 && lub <= 1048576 {
                    let rub = opt_upper_bound_const_bs(p, bs, r);
                    if rub >= 0 && rub <= 1048576 && opt_is_nonneg(p, o, bs, l) && opt_is_nonneg(p, o, bs, r) { return true; }
                }
            }
        }
    }
    return false;
}

inline fn opt_maybe_len_expr(p: Program&, bs: OptBoundState&, node: i64) -> bool {
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k == N_MEMBER { return n.symbol < 0; }
    if k == N_NAME { return bs.alen > 0; }
    if k == N_CALL { return n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 && p.symbols[n.symbol].index == 21; }
    return k == N_CAST || k == N_BINARY && n.integer == T_MINUS;
}
recursive fn opt_len_expr_into(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    let nodes = o.nodes;
    if node < 0 { bs.path_sym = -1; bs.path_le_only = false; return false; }
    let kind = nodes[node].kind;
    if kind == N_CALL || kind == N_MEMBER {
        if opt_len_target_into(p, o, bs, node) { bs.path_delta = 0; bs.path_le_only = false; return true; }
        return false;
    }
    if kind == N_CAST && nodes[node].left >= 0 {
        let dst = nodes[node].type_id;
        let src = nodes[nodes[node].left].type_id;
        if (dst == TYPE_I64 || dst == TYPE_U64) && (src == TYPE_I64 || src == TYPE_U64) {
            return opt_len_expr_into(p, o, bs, nodes[node].left);
        }
        bs.path_sym = -1; bs.path_le_only = false; return false;
    }
    if kind == N_NAME && nodes[node].symbol >= 0 && bs.alen > 0 {
        let sym = nodes[node].symbol;
        for i in 0..bs.alen {
            let a: const OptLenAlias& = bs.aliases[i];
            if a.sym == sym {
                bs.path_sym = a.arr_sym; bs.path_field = a.arr_field; bs.path_imm = a.arr_imm_slice; bs.path_delta = a.delta; bs.path_le_only = a.le_only;
                return true;
            }
        }
        bs.path_sym = -1; bs.path_le_only = false; return false;
    }
    if kind == N_BINARY && nodes[node].integer == T_MINUS && nodes[node].left >= 0 && nodes[node].right >= 0 &&
       nodes[nodes[node].right].kind == N_INTEGER && nodes[nodes[node].right].integer >= 0 && nodes[nodes[node].right].integer <= 1048576 {
        let sub_k = nodes[nodes[node].right].integer;
        if opt_len_expr_into(p, o, bs, nodes[node].left) && bs.path_delta >= -1048576 {
            bs.path_delta -= sub_k;
            return true;
        }
    }
    bs.path_sym = -1; bs.path_le_only = false; return false;
}

fn opt_match_inbounds_into(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) -> bool {
    if node < 0 { bs.path_sym = -1; return false; }
    var cur = node;
    if p.nodes[cur].kind == N_CAST && p.nodes[cur].left >= 0 &&
       (p.nodes[cur].type_id == TYPE_I64 || p.nodes[cur].type_id == TYPE_U64) &&
       (p.nodes[p.nodes[cur].left].type_id == TYPE_I64 || p.nodes[p.nodes[cur].left].type_id == TYPE_U64) {
        cur = p.nodes[cur].left;
    }
    let kind = p.nodes[cur].kind;
    let op = p.nodes[cur].integer;
    let ty = p.nodes[cur].type_id;
    let left = p.nodes[cur].left;
    let right = p.nodes[cur].right;
    if kind != N_BINARY || left < 0 || right < 0 { bs.path_sym = -1; return false; }
    if op == T_BITAND && (ty == TYPE_I64 || ty == TYPE_U64) && bs.mlen > 0 {
        if opt_len_expr_into(p, o, bs, right) && !bs.path_le_only && bs.path_delta == -1 && opt_has_len_min_raw(bs, bs.path_sym, bs.path_field, 1) { return true; }
        if opt_len_expr_into(p, o, bs, left) && !bs.path_le_only && bs.path_delta == -1 && opt_has_len_min_raw(bs, bs.path_sym, bs.path_field, 1) { return true; }
    } else if op == T_MOD && opt_type_unsigned(p, ty) {
        if opt_len_expr_into(p, o, bs, right) && !bs.path_le_only && bs.path_delta == 0 { return true; }
    }
    bs.path_sym = -1; return false;
}

fn opt_kill_sym_only(bs: OptBoundState&, sym: i64) {
    if sym < 0 { return; }
    var gi = 0;
    while gi < bs.glen {
        if bs.guards[gi].index_sym == sym || bs.guards[gi].arr_sym == sym {
            opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
        } else { gi++; }
    }
    var ni = 0;
    while ni < bs.nlen {
        if bs.nonneg[ni] == sym {
            opt_snap_cow(bs); bs.nlen--; bs.nonneg[ni] = bs.nonneg[bs.nlen];
        } else { ni++; }
    }
    var ai = 0;
    while ai < bs.alen {
        if bs.aliases[ai].sym == sym || bs.aliases[ai].arr_sym == sym {
            opt_snap_cow(bs); bs.alen--; bs.aliases[ai] = bs.aliases[bs.alen];
        } else { ai++; }
    }
    var mi = 0;
    while mi < bs.mlen {
        if bs.mins[mi].arr_sym == sym {
            opt_snap_cow(bs); bs.mlen--; bs.mins[mi] = bs.mins[bs.mlen];
        } else { mi++; }
    }
    var ei = 0;
    while ei < bs.elen {
        if bs.eqs[ei].a_sym == sym || bs.eqs[ei].b_sym == sym {
            opt_snap_cow(bs); bs.elen--; bs.eqs[ei] = bs.eqs[bs.elen];
        } else { ei++; }
    }
}

fn opt_kill_sym(bs: OptBoundState&, sym: i64) {
    if sym < 0 { return; }
    bs.mut_any_gen++;
    if bs.snap_depth > 0 {
        if bs.mut_slen < bs.mut_syms.len { bs.mut_syms[bs.mut_slen] = sym; } else { bs.mut_syms.push(sym); }
        bs.mut_slen++;
    }
    if bs.glen != 0 || bs.nlen != 0 || bs.alen != 0 || bs.mlen != 0 || bs.elen != 0 { opt_kill_sym_only(bs, sym); }
}

fn opt_kill_eq_mutable_only(bs: OptBoundState&) {
    var ei = 0;
    while ei < bs.elen {
        if !bs.eqs[ei].stable && (!bs.eqs[ei].a_imm || !bs.eqs[ei].b_imm) {
            opt_snap_cow(bs); bs.elen--; bs.eqs[ei] = bs.eqs[bs.elen];
        } else { ei++; }
    }
}

fn opt_kill_mutable_arrays_only(bs: OptBoundState&) {
    var gi = 0;
    while gi < bs.glen {
        if !bs.guards[gi].arr_imm_slice || bs.guards[gi].index_is_ref {
            opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
        } else { gi++; }
    }
    var ai = 0;
    while ai < bs.alen {
        if !bs.aliases[ai].arr_imm_slice {
            opt_snap_cow(bs); bs.alen--; bs.aliases[ai] = bs.aliases[bs.alen];
        } else { ai++; }
    }
    var mi = 0;
    while mi < bs.mlen {
        if !bs.mins[mi].arr_imm_slice {
            opt_snap_cow(bs); bs.mlen--; bs.mins[mi] = bs.mins[bs.mlen];
        } else { mi++; }
    }
    opt_kill_eq_mutable_only(bs);
}

fn opt_kill_mutable_arrays(bs: OptBoundState&) {
    bs.mut_any_gen++; bs.mut_arrays_gen++; bs.mut_refs_gen++; bs.mut_grow_gen++;
    if bs.glen != 0 || bs.alen != 0 || bs.mlen != 0 || bs.elen != 0 { opt_kill_mutable_arrays_only(bs); }
}

fn opt_kill_field_only(bs: OptBoundState&, field_sym: i64) {
    if field_sym < 0 { return; }
    var gi = 0;
    while gi < bs.glen {
        if bs.guards[gi].index_field == field_sym || !bs.guards[gi].arr_imm_slice && bs.guards[gi].arr_field == field_sym {
            opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
        } else { gi++; }
    }
    var ai = 0;
    while ai < bs.alen {
        if !bs.aliases[ai].arr_imm_slice && bs.aliases[ai].arr_field == field_sym {
            opt_snap_cow(bs); bs.alen--; bs.aliases[ai] = bs.aliases[bs.alen];
        } else { ai++; }
    }
    var mi = 0;
    while mi < bs.mlen {
        if !bs.mins[mi].arr_imm_slice && bs.mins[mi].arr_field == field_sym {
            opt_snap_cow(bs); bs.mlen--; bs.mins[mi] = bs.mins[bs.mlen];
        } else { mi++; }
    }
    var ei = 0;
    while ei < bs.elen {
        if !bs.eqs[ei].a_imm && bs.eqs[ei].a_field == field_sym || !bs.eqs[ei].b_imm && bs.eqs[ei].b_field == field_sym {
            opt_snap_cow(bs); bs.elen--; bs.eqs[ei] = bs.eqs[bs.elen];
        } else { ei++; }
    }
}

fn opt_kill_field(bs: OptBoundState&, field_sym: i64) {
    if field_sym < 0 { return; }
    bs.mut_any_gen++;
    if bs.snap_depth > 0 {
        if bs.mut_flen < bs.mut_fields.len { bs.mut_fields[bs.mut_flen] = field_sym; } else { bs.mut_fields.push(field_sym); }
        bs.mut_flen++;
    }
    if bs.glen != 0 || bs.alen != 0 || bs.mlen != 0 || bs.elen != 0 { opt_kill_field_only(bs, field_sym); }
}

fn opt_kill_ref_indices_only(bs: OptBoundState&) {
    var gi = 0;
    while gi < bs.glen {
        if bs.guards[gi].index_is_ref {
            opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
        } else { gi++; }
    }
}

fn opt_kill_ref_indices(bs: OptBoundState&) {
    bs.mut_any_gen++; bs.mut_refs_gen++;
    if bs.glen != 0 { opt_kill_ref_indices_only(bs); }
}

// Conservative fallback when a loop body exceeds the bounded scan budget:
// preserves only function-wide immutable locals and immutable-slice guards.
inline fn opt_sym_immutable(o: const OptBoundsFacts&, sym: i64) -> bool {
    return sym >= 0 && sym < o.facts.len && (o.facts[sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0;
}

fn opt_kill_mutable_all(o: const OptBoundsFacts&, bs: OptBoundState&) {
    opt_kill_mutable_arrays(bs);
    var gi = 0;
    while gi < bs.glen {
        let g: const OptBoundGuard& = bs.guards[gi];
        if g.index_field >= 0 || !opt_sym_immutable(o, g.index_sym) {
            opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
        } else { gi++; }
    }
    var ni = 0;
    while ni < bs.nlen {
        if !opt_sym_immutable(o, bs.nonneg[ni]) {
            opt_snap_cow(bs); bs.nlen--; bs.nonneg[ni] = bs.nonneg[bs.nlen];
        } else { ni++; }
    }
    var ai = 0;
    while ai < bs.alen {
        if !opt_sym_immutable(o, bs.aliases[ai].sym) {
            opt_snap_cow(bs); bs.alen--; bs.aliases[ai] = bs.aliases[bs.alen];
        } else { ai++; }
    }
    var mi = 0;
    while mi < bs.mlen {
        let asym = bs.mins[mi].arr_sym;
        if bs.mins[mi].arr_field >= 0 || asym < 0 || asym >= o.facts.len ||
           (o.facts[asym].flags & (OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) != 0 {
            opt_snap_cow(bs); bs.mlen--; bs.mins[mi] = bs.mins[bs.mlen];
        } else { mi++; }
    }
}

struct OptMutMark { s0: i64 = 0, f0: i64 = 0, a0: i64 = 0, r0: i64 = 0, g0: i64 = 0, any0: i64 = 0 }
struct OptMutDelta { s0: i64 = 0, s1: i64 = 0, f0: i64 = 0, f1: i64 = 0, ad: bool = false, rd: bool = false, gd: bool = false, anyd: bool = false }
inline fn opt_mut_mark(bs: OptBoundState&) -> OptMutMark {
    return OptMutMark { s0: bs.mut_slen, f0: bs.mut_flen, a0: bs.mut_arrays_gen, r0: bs.mut_refs_gen, g0: bs.mut_grow_gen, any0: bs.mut_any_gen };
}
inline fn opt_mut_finish(bs: OptBoundState&, m: OptMutMark) -> OptMutDelta {
    return OptMutDelta { s0: m.s0, s1: bs.mut_slen, f0: m.f0, f1: bs.mut_flen, ad: bs.mut_arrays_gen != m.a0, rd: bs.mut_refs_gen != m.r0, gd: bs.mut_grow_gen != m.g0, anyd: bs.mut_any_gen != m.any0 };
}
fn opt_replay_delta(bs: OptBoundState&, d: OptMutDelta) {
    if bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 { return; }
    if d.ad { opt_kill_mutable_arrays_only(bs); }
    else {
        if d.rd { opt_kill_ref_indices_only(bs); }
        if d.gd { opt_kill_eq_mutable_only(bs); }
    }
    for i in d.s0..d.s1 { opt_kill_sym_only(bs, bs.mut_syms[i]); }
    for i in d.f0..d.f1 { opt_kill_field_only(bs, bs.mut_fields[i]); }
}
fn opt_snap_pop_replay(bs: OptBoundState&, snap: i64, m: OptMutMark) {
    let d = opt_mut_finish(bs, m);
    opt_snap_pop(bs, snap);
    if snap >= 0 && d.anyd { opt_replay_delta(bs, d); }
}

inline fn opt_is_index_var(o: const OptBoundsFacts&, sym: i64) -> bool {
    return sym >= 0 && sym < o.facts.len && (o.facts[sym].flags & OPT_FACT_INDEX_VAR) != 0;
}

// Whether a value of this type holds an array whose length can change, or
// something that leads to one. Looks one level into structs and fixed arrays.
fn opt_value_holds_array(p: Program&, ty: i64) -> bool {
    if !opt_may_contain_array(p, ty) { return false; }
    if ty < 0 || ty >= p.types.len { return true; }
    if p.types[ty].kind == TY_ARRAY { return p.types[ty].array_kind != A_FIXED || opt_may_contain_array(p, p.types[ty].element); }
    if p.types[ty].kind != TY_STRUCT { return true; }
    var field = p.types[ty].first;
    while field >= 0 {
        if opt_may_contain_array(p, p.nodes[field].type_id) { return true; }
        field = p.nodes[field].next;
    }
    return false;
}
// Whether assigning to a variable can change an array that a fact reaches
// through a reference to the variable or to a part of it. Slicing a variable
// and looping over its elements by reference do not mark it as addressed.
fn opt_name_reaches_array(p: Program&, o: const OptBoundsFacts&, sym: i64) -> bool {
    if sym < 0 || p.symbols[sym].type_id < 0 { return false; }
    let ty: i64 = p.symbols[sym].type_id;
    if !opt_value_holds_array(p, ty) { return false; }
    return p.types[ty].kind != TY_SLICE || (p.symbols[sym].flags & (S_GLOBAL | S_CAPTURE)) != 0 ||
        sym >= o.facts.len || (o.facts[sym].flags & OPT_FACT_ADDRESSED) != 0;
}

// A literal is built in the storage that receives it, one part after another,
// and that storage can still hold the value an earlier fact was about. A
// reference can keep reading it: §4.4 gives every field of a replaced value
// its old or its new contents until the assignment is over.
fn opt_invalidate_built(p: Program&, bs: OptBoundState&, field: i64, ty: i64) {
    opt_kill_field(bs, field);
    if opt_may_contain_array(p, ty) { opt_kill_mutable_arrays(bs); }
}
// Building starts by clearing the storage or by writing a tag or a length.
fn opt_invalidate_build_start(p: Program&, bs: OptBoundState&, node: i64) {
    let ty = p.nodes[node].type_id;
    if ty < 0 || ty >= p.types.len { opt_kill_mutable_arrays(bs); return; }
    let kind = p.types[ty].kind;
    if kind == TY_STRUCT {
        var field = p.types[ty].first;
        while field >= 0 { opt_invalidate_built(p, bs, field, p.nodes[field].type_id); field = p.nodes[field].next; }
    } else if kind != TY_ARRAY || p.types[ty].array_kind != A_FIXED {
        opt_kill_mutable_arrays(bs);
    }
}
fn opt_invalidate_built_part(p: Program&, bs: OptBoundState&, node: i64, part: i64) {
    if p.nodes[node].kind == N_RECORD {
        let field = p.nodes[part].symbol;
        if field >= 0 && field < p.nodes.len { opt_invalidate_built(p, bs, field, p.nodes[field].type_id); return; }
    } else {
        let ty = p.nodes[node].type_id;
        if ty >= 0 && ty < p.types.len && !opt_may_contain_array(p, p.types[ty].element) { return; }
    }
    opt_kill_mutable_arrays(bs);
}
// Whether the storage a literal fills can hold the array or its field.
fn opt_literal_may_replace(p: Program&, node: i64, arr_field: i64) -> bool {
    let ty = p.nodes[node].type_id;
    if ty < 0 || ty >= p.types.len { return true; }
    if p.types[ty].kind == TY_ARRAY { return opt_may_contain_array(p, p.types[ty].element); }
    if p.types[ty].kind != TY_STRUCT { return true; }
    var field = p.types[ty].first;
    while field >= 0 {
        if field == arr_field || opt_may_contain_array(p, p.nodes[field].type_id) { return true; }
        field = p.nodes[field].next;
    }
    return false;
}
inline fn opt_builds_parts(kind: i64) -> bool { return kind == N_RECORD || kind == N_ARRAY || kind == N_FILL; }

fn opt_invalidate_assign_target(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, target: i64) {
    if target < 0 { return; }
    let tn: const Node& = p.nodes[target];
    let tkind = tn.kind;
    let tsym = tn.symbol;
    let tint = tn.integer;
    let tty = tn.type_id;
    if tkind == N_NAME {
        opt_kill_sym(bs, tsym);
        if opt_name_reaches_array(p, o, tsym) { opt_kill_mutable_arrays(bs); }
        else if tsym >= 0 && opt_may_contain_array(p, p.symbols[tsym].type_id) { opt_kill_ref_indices(bs); }
        return;
    }
    if tkind == N_UNARY && (tint == T_MUL || tint == T_XOR) {
        opt_kill_mutable_arrays(bs);
        return;
    }
    if tkind == N_MEMBER {
        opt_kill_field(bs, tsym);
        if bs.glen > 0 || bs.alen > 0 || bs.mlen > 0 {
            let root = check_place_root(p, target);
            if root >= 0 {
                var gi = 0;
                while gi < bs.glen {
                    if !bs.guards[gi].arr_imm_slice && bs.guards[gi].arr_field < 0 && bs.guards[gi].arr_sym == root {
                        opt_snap_cow(bs); bs.glen--; bs.guards[gi] = bs.guards[bs.glen];
                    } else { gi++; }
                }
                var ai = 0;
                while ai < bs.alen {
                    if !bs.aliases[ai].arr_imm_slice && bs.aliases[ai].arr_field < 0 && bs.aliases[ai].arr_sym == root {
                        opt_snap_cow(bs); bs.alen--; bs.aliases[ai] = bs.aliases[bs.alen];
                    } else { ai++; }
                }
                var mi = 0;
                while mi < bs.mlen {
                    if !bs.mins[mi].arr_imm_slice && bs.mins[mi].arr_field < 0 && bs.mins[mi].arr_sym == root {
                        opt_snap_cow(bs); bs.mlen--; bs.mins[mi] = bs.mins[bs.mlen];
                    } else { mi++; }
                }
            }
        }
        if opt_may_contain_array(p, tty) { opt_kill_mutable_arrays(bs); }
        return;
    }
    if tkind == N_INDEX {
        if opt_may_contain_array(p, tty) { opt_kill_mutable_arrays(bs); }
        else { opt_kill_ref_indices(bs); }
        return;
    }
    opt_kill_mutable_arrays(bs);
}

fn opt_print_arg_pure(p: Program&, tid: i64) -> bool {
    var t_id = tid;
    if t_id >= 0 && t_id < p.types.len && p.types[t_id].kind == TY_REF { t_id = p.types[t_id].element; }
    if t_id < 0 || t_id >= p.types.len { return false; }
    let t: const Type& = p.types[t_id];
    if t.kind == TY_INT || t.kind == TY_FLOAT || t.kind == TY_BOOL { return true; }
    if t.kind == TY_SLICE || t.kind == TY_ARRAY {
        let el = t.element;
        if el >= 0 && el < p.types.len {
            let ek = p.types[el].kind;
            return ek == TY_INT || ek == TY_FLOAT || ek == TY_BOOL;
        }
    }
    return false;
}
fn opt_invalidate_call(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64) {
    let sym = p.nodes[node].symbol;
    if sym >= 0 && (p.symbols[sym].flags & S_BUILTIN) != 0 {
        let b = p.symbols[sym].index;
        if b == 3 || b == 4 || b == 5 || b == 6 || b == 21 || b == 22 || b == 38 || b == 39 { return; }
        if b == 0 {
            var arg = p.nodes[node].first; var all_pure = true;
            while arg >= 0 {
                if !opt_print_arg_pure(p, p.nodes[arg].type_id) { all_pure = false; break; }
                arg = p.nodes[arg].next;
            }
            if all_pure { return; }
        }
        if b == 24 || b == 25 {
            bs.mut_any_gen++; bs.mut_grow_gen++;
            opt_kill_eq_mutable_only(bs);
            return;
        }
        opt_kill_mutable_arrays(bs);
        if p.nodes[node].first >= 0 {
            if b == 41 || b == 42 { opt_invalidate_assign_target(p, o, bs, p.nodes[node].first); }
            let root = check_place_root(p, p.nodes[node].first);
            if root >= 0 { opt_kill_sym(bs, root); }
        }
        return;
    }
    opt_kill_mutable_arrays(bs);
    if bs.snap_depth == 0 && bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 { return; }
    var arg = p.nodes[node].first;
    while arg >= 0 {
        let an: const Node& = p.nodes[arg];
        if (an.flags & F_REFERENCE_CONTEXT) != 0 {
            var root: i64 = -1;
            if an.kind == N_NAME { root = an.symbol; } else { root = check_place_root(p, arg); }
            if root >= 0 && p.symbols[root].type_id >= 0 && p.types[p.symbols[root].type_id].kind != TY_REF &&
               !(p.types[p.symbols[root].type_id].kind == TY_SLICE && (p.symbols[root].flags & (S_MUTABLE | S_GLOBAL)) == 0) {
                opt_kill_sym(bs, root);
            }
        }
        arg = an.next;
    }
}

let OPT_BOUNDS_LEAF: u64 = (1 as u64) << N_INTEGER | (1 as u64) << N_FLOAT | (1 as u64) << N_STRING | (1 as u64) << N_BOOL |
    (1 as u64) << N_NULL | (1 as u64) << N_EMPTY | (1 as u64) << N_CONTINUE | (1 as u64) << N_FUNCTION | (1 as u64) << N_FUNCTION_VALUE;

recursive fn opt_invalidate_subtree(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, start_node: i64) {
    var node = start_node;
    loop {
    if node < 0 || bs.snap_depth == 0 && bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 { return; }
    if bs.scan_budget <= 0 { opt_kill_mutable_all(o, bs); return; }
    bs.scan_budget--;
    let nodes: const Node[:] = p.nodes;
    let n: const Node& = nodes[node];
    let kind = n.kind;
    if kind == N_NAME {
        if (n.flags & F_LINEAR_MOVE) != 0 && n.symbol >= 0 {
            opt_kill_sym(bs, n.symbol);
            opt_kill_mutable_arrays(bs);
        }
        return;
    }
    if ((OPT_BOUNDS_LEAF >> (kind as u64)) & 1) != 0 { return; }
    if kind == N_MEMBER || kind == N_EXPR_STMT || kind == N_CAST || (kind == N_UNARY && n.integer != T_BITAND) {
        let l = n.left;
        if l < 0 { return; }
        let lk = nodes[l].kind;
        if lk >= N_INTEGER && lk <= N_NAME { return; }
        node = l; continue;
    }
    if kind == N_BINARY || kind == N_INDEX {
        let l = n.left; let r = n.right;
        let l_go = l >= 0 && (nodes[l].kind < N_INTEGER || nodes[l].kind > N_NAME);
        let r_go = r >= 0 && (nodes[r].kind < N_INTEGER || nodes[r].kind > N_NAME);
        if l_go && r_go {
            opt_invalidate_subtree(p, o, bs, l);
            // The scan starts by giving up when the budget is used.
            node = r; continue;
        }
        if l_go { node = l; continue; }
        if r_go { node = r; continue; }
        return;
    }
    if kind == N_BLOCK {
        var child = n.first;
        while child >= 0 && bs.scan_budget > 0 {
            let ck = nodes[child].kind;
            if ck < N_INTEGER || ck > N_NAME || (ck == N_NAME && (nodes[child].flags & F_LINEAR_MOVE) != 0) {
                opt_invalidate_subtree(p, o, bs, child);
                if bs.snap_depth == 0 && bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 { return; }
            }
            child = nodes[child].next;
        }
        if child >= 0 { opt_kill_mutable_all(o, bs); }
        return;
    }
    let first = n.first; let left = n.left;
    let right = n.right; let third = n.third;
    let tint = n.integer;
    if kind == N_ASSIGN {
        opt_invalidate_assign_target(p, o, bs, left);
    } else if kind == N_MULTI_ASSIGN {
        var target = first;
        while target >= 0 { opt_invalidate_assign_target(p, o, bs, target); target = p.nodes[target].next; }
    } else if kind == N_UNARY && tint == T_BITAND {
        let root = check_place_root(p, left);
        if root >= 0 { opt_kill_sym(bs, root); }
    } else if kind == N_CALL {
        opt_invalidate_call(p, o, bs, node);
    } else if kind == N_YIELD {
        opt_kill_mutable_all(o, bs);
    } else if opt_builds_parts(kind) {
        opt_invalidate_build_start(p, bs, node);
    }
    var child = first;
    while child >= 0 && bs.scan_budget > 0 {
        let ck = p.nodes[child].kind;
        if ck < N_INTEGER || ck > N_NAME { opt_invalidate_subtree(p, o, bs, child); }
        if opt_builds_parts(kind) { opt_invalidate_built_part(p, bs, node, child); }
        child = p.nodes[child].next;
    }
    if kind == N_VARIABLE && right >= 0 {
        var extra = p.nodes[right].next;
        while extra >= 0 && bs.scan_budget > 0 { opt_invalidate_subtree(p, o, bs, extra); extra = p.nodes[extra].next; }
    } else if kind == N_BREAK && left >= 0 {
        var extra = p.nodes[left].next;
        while extra >= 0 && bs.scan_budget > 0 { opt_invalidate_subtree(p, o, bs, extra); extra = p.nodes[extra].next; }
    }
    if left >= 0 && kind != N_RECORD && kind != N_VARIABLE && bs.scan_budget > 0 {
        let lk = p.nodes[left].kind;
        if lk < N_INTEGER || lk > N_NAME { opt_invalidate_subtree(p, o, bs, left); }
    }
    if right >= 0 && bs.scan_budget > 0 {
        let rk = p.nodes[right].kind;
        if rk < N_INTEGER || rk > N_NAME { opt_invalidate_subtree(p, o, bs, right); }
    }
    if third >= 0 && bs.scan_budget > 0 {
        let tk = p.nodes[third].kind;
        if tk < N_INTEGER || tk > N_NAME { opt_invalidate_subtree(p, o, bs, third); }
    }
    if bs.scan_budget <= 0 && (bs.glen > 0 || bs.nlen > 0 || bs.alen > 0 || bs.mlen > 0 || bs.elen > 0) {
        opt_kill_mutable_all(o, bs);
    }
    return;
    }
}

recursive fn opt_subtree_modifies_sym(p: Program&, bs: OptBoundState&, node: i64, sym: i64) -> bool {
    if node < 0 { return false; }
    if bs.scan_budget <= 0 { return true; }
    bs.scan_budget--;
    let kind = p.nodes[node].kind;
    if ((OPT_BOUNDS_LEAF >> (kind as u64)) & 1) != 0 { return false; }
    if kind == N_NAME {
        return p.nodes[node].symbol == sym && (p.nodes[node].flags & F_REFERENCE_CONTEXT) != 0;
    }
    let first = p.nodes[node].first; let left = p.nodes[node].left;
    let right = p.nodes[node].right; let third = p.nodes[node].third;
    let tint = p.nodes[node].integer;
    if kind == N_ASSIGN {
        if check_place_root(p, left) == sym { return true; }
    } else if kind == N_MULTI_ASSIGN {
        var target = first;
        while target >= 0 {
            if check_place_root(p, target) == sym { return true; }
            target = p.nodes[target].next;
        }
    } else if kind == N_UNARY && tint == T_BITAND {
        if check_place_root(p, left) == sym { return true; }
    }
    var child = first;
    while child >= 0 {
        let ck = p.nodes[child].kind;
        if (ck < N_INTEGER || ck > N_STRING) && opt_subtree_modifies_sym(p, bs, child, sym) { return true; }
        child = p.nodes[child].next;
    }
    if kind == N_VARIABLE && right >= 0 {
        var extra = p.nodes[right].next;
        while extra >= 0 { if opt_subtree_modifies_sym(p, bs, extra, sym) { return true; } extra = p.nodes[extra].next; }
    }
    if left >= 0 && kind != N_RECORD && kind != N_VARIABLE {
        let lk = p.nodes[left].kind;
        if (lk < N_INTEGER || lk > N_STRING) && opt_subtree_modifies_sym(p, bs, left, sym) { return true; }
    }
    if right >= 0 {
        let rk = p.nodes[right].kind;
        if (rk < N_INTEGER || rk > N_STRING) && opt_subtree_modifies_sym(p, bs, right, sym) { return true; }
    }
    if third >= 0 {
        let tk = p.nodes[third].kind;
        if (tk < N_INTEGER || tk > N_STRING) && opt_subtree_modifies_sym(p, bs, third, sym) { return true; }
    }
    return false;
}

recursive fn opt_subtree_may_shrink_arr(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64, arr_sym: i64, arr_field: i64, arr_imm: bool) -> bool {
    if node < 0 || arr_imm { return false; }
    if bs.scan_budget <= 0 { return true; }
    bs.scan_budget--;
    let kind = p.nodes[node].kind;
    if kind == N_NAME || ((OPT_BOUNDS_LEAF >> (kind as u64)) & 1) != 0 { return false; }
    if opt_builds_parts(kind) && opt_literal_may_replace(p, node, arr_field) { return true; }
    let first = p.nodes[node].first; let left = p.nodes[node].left;
    let right = p.nodes[node].right; let third = p.nodes[node].third;
    let tint = p.nodes[node].integer;
    if kind == N_ASSIGN || kind == N_MULTI_ASSIGN {
        var target = left; if kind == N_MULTI_ASSIGN { target = first; }
        while target >= 0 {
            let tk = p.nodes[target].kind; let ts = p.nodes[target].symbol; let tty = p.nodes[target].type_id;
            if tk == N_UNARY && (p.nodes[target].integer == T_MUL || p.nodes[target].integer == T_XOR) { return true; }
            if tk == N_NAME && (ts == arr_sym || opt_name_reaches_array(p, o, ts)) { return true; }
            if tk == N_MEMBER {
                if arr_field < 0 && check_place_root(p, target) == arr_sym { return true; }
                if arr_field >= 0 && ts == arr_field { return true; }
                if opt_may_contain_array(p, tty) { return true; }
            }
            if tk == N_INDEX && opt_may_contain_array(p, tty) { return true; }
            if kind != N_MULTI_ASSIGN { break; }
            target = p.nodes[target].next;
        }
    } else if kind == N_UNARY && tint == T_BITAND {
        if check_place_root(p, left) == arr_sym { return true; }
    } else if kind == N_CALL {
        let sym = p.nodes[node].symbol;
        if sym < 0 || (p.symbols[sym].flags & S_BUILTIN) == 0 { return true; }
        let b = p.symbols[sym].index;
        if b != 21 && b != 22 && b != 24 && b != 25 && b != 3 && b != 4 && b != 5 && b != 6 && b != 38 && b != 39 {
            return true;
        }
    }
    var child = first;
    while child >= 0 {
        let ck = p.nodes[child].kind;
        if (ck < N_INTEGER || ck > N_NAME) && opt_subtree_may_shrink_arr(p, o, bs, child, arr_sym, arr_field, arr_imm) { return true; }
        child = p.nodes[child].next;
    }
    if kind == N_VARIABLE && right >= 0 {
        var extra = p.nodes[right].next;
        while extra >= 0 { if opt_subtree_may_shrink_arr(p, o, bs, extra, arr_sym, arr_field, arr_imm) { return true; } extra = p.nodes[extra].next; }
    }
    if left >= 0 && kind != N_RECORD && kind != N_VARIABLE {
        let lk = p.nodes[left].kind;
        if (lk < N_INTEGER || lk > N_NAME) && opt_subtree_may_shrink_arr(p, o, bs, left, arr_sym, arr_field, arr_imm) { return true; }
    }
    if right >= 0 {
        let rk = p.nodes[right].kind;
        if (rk < N_INTEGER || rk > N_NAME) && opt_subtree_may_shrink_arr(p, o, bs, right, arr_sym, arr_field, arr_imm) { return true; }
    }
    if third >= 0 {
        let tk = p.nodes[third].kind;
        if (tk < N_INTEGER || tk > N_NAME) && opt_subtree_may_shrink_arr(p, o, bs, third, arr_sym, arr_field, arr_imm) { return true; }
    }
    return false;
}

recursive fn opt_diverges(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let kind = p.nodes[node].kind;
    let flags = p.nodes[node].flags;
    if (flags & F_DIVERGES) != 0 && kind != N_FUNCTION && kind != N_FUNCTION_VALUE { return true; }
    if kind == N_RETURN || kind == N_BREAK || kind == N_CONTINUE { return true; }
    if kind == N_CALL && p.nodes[node].symbol >= 0 {
        let s: const Symbol& = p.symbols[p.nodes[node].symbol];
        return (s.flags & S_BUILTIN) != 0 && (s.index == 4 || s.index == 5);
    }
    if kind == N_BLOCK && (flags & F_EARLY) == 0 && p.nodes[node].last >= 0 {
        return opt_diverges(p, p.nodes[node].last);
    }
    if kind == N_IF && p.nodes[node].third >= 0 {
        return opt_diverges(p, p.nodes[node].right) && opt_diverges(p, p.nodes[node].third);
    }
    return false;
}

// Counts the maximum number of unit increments (dec=false: `sym++`/`sym += 1`
// or bounded positive step when `allow_step` is true) or decrements (dec=true:
// `sym--`/`sym -= 1`) on any path through `node`; returns -1 if `sym` is
// modified in any other way or taken by reference.
recursive fn opt_count_unit_steps(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64, sym: i64, dec: bool = false, allow_step: bool = false, loop_body: i64 = -1) -> i64 {
    if node < 0 { return 0; }
    if bs.scan_budget <= 0 { return -1; }
    bs.scan_budget--;
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if ((OPT_BOUNDS_LEAF >> (kind as u64)) & 1) != 0 { return 0; }
    if kind == N_NAME {
        if n.symbol == sym && (n.flags & F_REFERENCE_CONTEXT) != 0 { return -1; }
        return 0;
    }
    let first = n.first; let left = n.left; let right = n.right; let third = n.third; let op = n.integer;
    if kind == N_ASSIGN {
        if check_place_root(p, left) == sym {
            if p.nodes[left].kind != N_NAME || p.nodes[left].symbol != sym { return -1; }
            if dec {
                if op == T_DEC || op == T_MINUSEQ && right >= 0 && p.nodes[right].kind == N_INTEGER && p.nodes[right].integer == 1 { return 1; }
                return -1;
            }
            if op == T_INC { return 1; }
            if op == T_PLUSEQ && right >= 0 {
                if p.nodes[right].kind == N_INTEGER {
                    let rv = p.nodes[right].integer;
                    if rv == 1 || allow_step && rv >= 0 && rv <= 1048576 { return 1; }
                } else if allow_step && p.nodes[right].kind == N_NAME && p.nodes[right].symbol >= 0 &&
                          p.nodes[right].symbol != sym && opt_has_nonneg(bs, p.nodes[right].symbol) {
                    let ssym = p.nodes[right].symbol;
                    let sub = opt_sym_const_ub(bs, ssym);
                    if sub >= 0 && sub <= 1048576 {
                        if opt_sym_immutable(o, ssym) { return 1; }
                        let saved_budget = bs.scan_budget; bs.scan_budget = 64;
                        let step_mod = opt_subtree_modifies_sym(p, bs, loop_body, ssym);
                        bs.scan_budget = saved_budget;
                        if !step_mod { return 1; }
                    }
                }
            }
            if op == T_ASSIGN && right >= 0 && p.nodes[right].kind == N_INTEGER && p.nodes[right].integer >= 0 { return 0; }
            return -1;
        }
        return opt_count_unit_steps(p, o, bs, right, sym, dec, allow_step, loop_body);
    }
    if kind == N_MULTI_ASSIGN {
        var target = first;
        while target >= 0 { if check_place_root(p, target) == sym { return -1; } target = p.nodes[target].next; }
    }
    if kind == N_UNARY && op == T_BITAND && check_place_root(p, left) == sym { return -1; }
    if kind == N_IF {
        let c = opt_count_unit_steps(p, o, bs, left, sym, dec, allow_step, loop_body); if c < 0 { return -1; }
        let a = opt_count_unit_steps(p, o, bs, right, sym, dec, allow_step, loop_body); if a < 0 { return -1; }
        let b = opt_count_unit_steps(p, o, bs, third, sym, dec, allow_step, loop_body); if b < 0 { return -1; }
        return c + (if b > a { b } else { a });
    }
    if kind == N_WHILE || kind == N_FOR || kind == N_LOOP {
        if opt_subtree_modifies_sym(p, bs, node, sym) { return -1; }
        return 0;
    }
    var total: i64 = 0;
    var child = first;
    while child >= 0 {
        let ck = p.nodes[child].kind;
        if ck < N_INTEGER || ck > N_STRING {
            let c = opt_count_unit_steps(p, o, bs, child, sym, dec, allow_step, loop_body); if c < 0 { return -1; }
            total += c;
        }
        child = p.nodes[child].next;
    }
    if left >= 0 && kind != N_RECORD && kind != N_VARIABLE {
        let lk = p.nodes[left].kind;
        if lk < N_INTEGER || lk > N_STRING {
            let c = opt_count_unit_steps(p, o, bs, left, sym, dec, allow_step, loop_body); if c < 0 { return -1; }
            total += c;
        }
    }
    if right >= 0 {
        let rk = p.nodes[right].kind;
        if rk < N_INTEGER || rk > N_STRING {
            let c = opt_count_unit_steps(p, o, bs, right, sym, dec, allow_step, loop_body); if c < 0 { return -1; }
            total += c;
        }
    }
    if third >= 0 {
        let tk = p.nodes[third].kind;
        if tk < N_INTEGER || tk > N_STRING {
            let c = opt_count_unit_steps(p, o, bs, third, sym, dec, allow_step, loop_body); if c < 0 { return -1; }
            total += c;
        }
    }
    return total;
}

fn opt_flip_cmp(op: i64) -> i64 {
    if op == T_LT { return T_GT; }
    if op == T_LTEQ { return T_GTEQ; }
    if op == T_GT { return T_LT; }
    if op == T_GTEQ { return T_LTEQ; }
    return op;
}

// Checks whether a `while` condition guarantees `sym >= 1` (`sym > 0`, `sym >= 1`, `0 < sym`, `1 <= sym`).
recursive fn opt_cond_requires_pos(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, cond: i64, sym: i64) -> bool {
    if cond < 0 { return false; }
    let cn: const Node& = p.nodes[cond];
    if cn.kind != N_BINARY || cn.left < 0 || cn.right < 0 { return false; }
    let op = cn.integer;
    if op == T_ANDAND {
        return opt_cond_requires_pos(p, o, bs, cn.left, sym) || opt_cond_requires_pos(p, o, bs, cn.right, sym);
    }
    var expr = cn.left; var cop = op; var val: i64 = -1;
    if p.nodes[cn.right].kind == N_INTEGER { val = p.nodes[cn.right].integer; }
    else if p.nodes[cn.left].kind == N_INTEGER { expr = cn.right; cop = opt_flip_cmp(op); val = p.nodes[cn.left].integer; }
    else { return false; }
    return (cop == T_GT && val >= 0 || cop == T_GTEQ && val >= 1) && opt_index_key_into(p, o, bs, expr) && bs.key_sym == sym && bs.key_field < 0;
}

// Returns 1 if `cond` bounds `sym < K` or `sym <= K` (0 <= K <= 1048576),
// 2 if `cond` bounds `sym * sym <= K` or `sym * sym < K` (0 <= K <= 1048576),
// 0 otherwise.
recursive fn opt_cond_const_bound(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, cond: i64, sym: i64) -> i64 {
    if cond < 0 { return 0; }
    let kind = p.nodes[cond].kind;
    let op = p.nodes[cond].integer;
    let left = p.nodes[cond].left;
    let right = p.nodes[cond].right;
    if kind != N_BINARY || left < 0 || right < 0 { return 0; }
    if op == T_ANDAND {
        let a = opt_cond_const_bound(p, o, bs, left, sym);
        if a == 1 { return 1; }
        let b = opt_cond_const_bound(p, o, bs, right, sym);
        if b > a { return b; }
        return a;
    }
    var expr = -1; var lim: i64 = -1;
    if (op == T_LT || op == T_LTEQ) && p.nodes[right].kind == N_INTEGER {
        expr = left; lim = p.nodes[right].integer + (if op == T_LTEQ { 1 } else { 0 });
    } else if (op == T_GT || op == T_GTEQ) && p.nodes[left].kind == N_INTEGER {
        expr = right; lim = p.nodes[left].integer + (if op == T_GTEQ { 1 } else { 0 });
    }
    if expr < 0 || lim <= 0 || lim > 1048577 { return 0; }
    if opt_index_key_into(p, o, bs, expr) && bs.key_sym == sym && bs.key_field < 0 { return 1; }
    let en: const Node& = p.nodes[expr];
    if en.kind == N_BINARY && en.integer == T_MUL && en.type_id == TYPE_I64 && en.left >= 0 && en.right >= 0 &&
       p.nodes[en.left].kind == N_NAME && p.nodes[en.right].kind == N_NAME &&
       p.nodes[en.left].symbol == sym && p.nodes[en.right].symbol == sym {
        return 2;
    }
    return 0;
}

fn opt_isqrt_lt(ub: i64) -> i64 {
    // Largest integer `s >= 0` with `s * s < ub` (for `1 <= ub <= 1048577`).
    var lo: i64 = 0; var hi: i64 = 1025;
    while lo < hi {
        let mid = (lo + hi + 1) >> 1;
        if mid * mid < ub { lo = mid; } else { hi = mid - 1; }
    }
    return lo;
}

// Checks whether a `while` condition bounds `sym < some_arr.len` (or `<= some_arr.len - 1`).
recursive fn opt_cond_bounds_sym(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, cond: i64, sym: i64) -> bool {
    if cond < 0 { return false; }
    let kind = p.nodes[cond].kind;
    let op = p.nodes[cond].integer;
    let left = p.nodes[cond].left;
    let right = p.nodes[cond].right;
    if kind != N_BINARY || left < 0 || right < 0 { return false; }
    if op == T_ANDAND {
        return opt_cond_bounds_sym(p, o, bs, left, sym) || opt_cond_bounds_sym(p, o, bs, right, sym);
    }
    if op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ {
        let lhs = if op == T_LT || op == T_LTEQ { left } else { right };
        let rhs = if op == T_LT || op == T_LTEQ { right } else { left };
        let strict = op == T_LT || op == T_GT;
        if opt_maybe_len_expr(p, bs, rhs) && opt_len_expr_into(p, o, bs, rhs) && (strict && bs.path_delta <= 0 || !strict && bs.path_delta <= -1) &&
           opt_index_key_into(p, o, bs, lhs) && bs.key_sym == sym && bs.key_field < 0 { return true; }
    }
    return false;
}

// Pass 1 of condition harvesting: nonneg and LenMin facts.
// Pass 2 of condition harvesting: upper-bound guards (relying on nonneg from pass 1).
fn opt_array_element(p: Program&, storage: i64) -> i64 {
    let ty = if storage >= 0 && p.types[storage].kind == TY_REF { p.types[storage].element } else { storage };
    if ty >= 0 && p.types[ty].kind == TY_ARRAY { return p.types[ty].element; }
    return -1;
}

fn opt_length_write(p: Program&, o: const OptBoundsFacts&, target: i64, element: i64) -> bool {
    if target < 0 { return true; }
    let storage = p.nodes[target].type_id;
    let ty = if storage >= 0 && p.types[storage].kind == TY_REF { p.types[storage].element } else { storage };
    if ty < 0 { return true; }
    if p.types[ty].kind == TY_ARRAY { return check_same_type(p, p.types[ty].element, element) || o.variable_elements[ty]; }
    return p.types[ty].kind == TY_STRUCT || p.types[ty].kind == TY_ENUM || p.types[ty].kind == TY_TUPLE;
}

recursive fn opt_length_stable(p: Program&, o: const OptBoundsFacts&, node: i64, element: i64, budget: i64&) -> bool {
    if node < 0 { return true; }
    if budget <= 0 { return false; }
    budget--;
    let n: const Node& = p.nodes[node];
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind >= N_INTEGER && n.kind <= N_NAME { return true; }
    if n.kind == N_ASSIGN && opt_length_write(p, o, n.left, element) { return false; }
    if n.kind == N_MULTI_ASSIGN {
        var target = n.first;
        while target >= 0 {
            if opt_length_write(p, o, target, element) { return false; }
            target = p.nodes[target].next;
        }
    }
    if n.kind == N_CALL {
        if n.symbol < 0 || (p.symbols[n.symbol].flags & S_BUILTIN) == 0 { return false; }
        let b = p.symbols[n.symbol].index;
        if b == 24 || b == 25 || b == 26 || b == 27 || b == 28 || b == 29 || b == 30 || b == 31 || b == 33 || b == 34 || b == 35 {
            if opt_length_write(p, o, n.first, element) { return false; }
        } else if b != 3 && b != 4 && b != 5 && b != 6 && b != 21 && b != 22 { return false; }
    }
    var child = n.first;
    while child >= 0 {
        if !opt_length_stable(p, o, child, element, budget) { return false; }
        child = p.nodes[child].next;
    }
    if n.kind != N_VARIABLE && n.kind != N_RECORD && n.kind != N_PARAM && n.kind != N_FIELD &&
       !opt_length_stable(p, o, n.left, element, budget) { return false; }
    return opt_length_stable(p, o, n.right, element, budget) &&
        (n.kind == N_CALL || opt_length_stable(p, o, n.third, element, budget));
}

fn opt_path_stable(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, symbol: i64, field: i64, immutable: bool) -> bool {
    if immutable { return true; }
    let ty = if field < 0 { p.symbols[symbol].type_id } else { p.nodes[field].type_id };
    let element = opt_array_element(p, ty);
    if element < 0 || bs.body < 0 { return false; }
    var budget = 512;
    return opt_length_stable(p, o, bs.body, element, budget);
}

fn opt_note_len_order(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, shorter: i64, longer: i64) {
    if !opt_len_expr_into(p, o, bs, shorter) || bs.path_le_only || bs.path_delta != 0 { return; }
    let a = bs.path_sym; let af = bs.path_field; let ai = bs.path_imm;
    if !opt_len_expr_into(p, o, bs, longer) || bs.path_le_only || bs.path_delta != 0 { return; }
    let b = bs.path_sym; let bf = bs.path_field; let bi = bs.path_imm;
    let stable = opt_path_stable(p, o, bs, a, af, ai) && opt_path_stable(p, o, bs, b, bf, bi);
    opt_add_len_eq_raw(bs, a, af, ai, b, bf, bi, true, stable);
}

recursive fn opt_harvest_cond_pass(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, cond: i64, truthy: bool, pass: i64, cond_mutated: bool, need_p1: bool&) {
    if cond < 0 { return; }
    let kind = p.nodes[cond].kind;
    let op = p.nodes[cond].integer;
    let left = p.nodes[cond].left;
    let right = p.nodes[cond].right;
    if kind == N_UNARY && op == T_NOT {
        opt_harvest_cond_pass(p, o, bs, left, !truthy, pass, cond_mutated, need_p1);
        return;
    }
    if kind != N_BINARY || left < 0 || right < 0 { return; }
    if truthy && op == T_ANDAND || !truthy && op == T_OROR {
        opt_harvest_cond_pass(p, o, bs, left, truthy, pass, cond_mutated, need_p1);
        if cond_mutated { need_p1 = true; bs.scan_budget = 64; opt_invalidate_subtree(p, o, bs, right); }
        opt_harvest_cond_pass(p, o, bs, right, truthy, pass, cond_mutated, need_p1);
        return;
    }
    var cmp = op;
    if !truthy {
        if op == T_LT { cmp = T_GTEQ; }
        else if op == T_LTEQ { cmp = T_GT; }
        else if op == T_GT { cmp = T_LTEQ; }
        else if op == T_GTEQ { cmp = T_LT; }
        else if op == T_EQ { cmp = T_NEQ; }
        else if op == T_NEQ { cmp = T_EQ; }
        else { return; }
    }
    if bs.checkfree >= 0 && pass == 1 {
        if cmp == T_LT || cmp == T_LTEQ { opt_note_len_order(p, o, bs, left, right); }
        if cmp == T_GT || cmp == T_GTEQ { opt_note_len_order(p, o, bs, right, left); }
    }
    if pass == 0 {
        let lk = p.nodes[left].kind; let rk = p.nodes[right].kind;
        if bs.checkfree >= 0 { need_p1 = true; }
        if rk == N_INTEGER || lk == N_INTEGER {
            if !need_p1 && ((cmp == T_LT || cmp == T_LTEQ) && rk == N_INTEGER || (cmp == T_GT || cmp == T_GTEQ) && lk == N_INTEGER) { need_p1 = true; }
            let expr = if rk == N_INTEGER { left } else { right };
            let ek = if rk == N_INTEGER { lk } else { rk };
            let ncmp = if rk == N_INTEGER { cmp } else { opt_flip_cmp(cmp) };
            let val = p.nodes[if rk == N_INTEGER { right } else { left }].integer;
            if (ncmp == T_GTEQ && val >= 0 || ncmp == T_GT && val >= -1) &&
               (ek == N_NAME && opt_is_index_var(o, p.nodes[expr].symbol) || ek == N_CAST) &&
               opt_index_key_into(p, o, bs, expr) && bs.key_field < 0 && opt_is_index_var(o, bs.key_sym) {
                opt_add_nonneg(bs, bs.key_sym);
                if ncmp == T_GT && val >= 0 || ncmp == T_GTEQ && val >= 1 { opt_mark_guard_pos(bs, bs.key_sym); }
            }
            if (ncmp == T_GT && val >= 0 && val < 1048576 || (ncmp == T_GTEQ || ncmp == T_EQ) && val >= 1 && val <= 1048576 || ncmp == T_NEQ && val == 0) &&
               opt_maybe_len_expr(p, bs, expr) && opt_len_expr_into(p, o, bs, expr) && bs.path_delta == 0 {
                let mn = if ncmp == T_GT { val + 1 } else if ncmp == T_NEQ { 1 } else { val };
                opt_add_len_min_raw(bs, bs.path_sym, bs.path_field, bs.path_imm, mn);
            }
            return;
        }
        if cmp == T_EQ && opt_maybe_len_expr(p, bs, left) && opt_maybe_len_expr(p, bs, right) &&
           opt_len_expr_into(p, o, bs, left) && !bs.path_le_only && bs.path_delta == 0 {
            let a_sym = bs.path_sym; let a_field = bs.path_field; let a_imm = bs.path_imm;
            if opt_len_expr_into(p, o, bs, right) && !bs.path_le_only && bs.path_delta == 0 {
                opt_add_len_eq_raw(bs, a_sym, a_field, a_imm, bs.path_sym, bs.path_field, bs.path_imm);
            }
        } else if !need_p1 && (cmp == T_LT || cmp == T_LTEQ || cmp == T_GT || cmp == T_GTEQ) &&
                  opt_maybe_len_expr(p, bs, if cmp == T_LT || cmp == T_LTEQ { right } else { left }) {
            need_p1 = true;
        }
        return;
    }
    if cmp != T_LT && cmp != T_LTEQ && cmp != T_GT && cmp != T_GTEQ { return; }
    // Constant upper-bound guards: `sym < K`, `sym <= K`, or `sym * sym <= K` (with prior safe bound).
    var c_expr = -1; var c_ub: i64 = -1;
    if (cmp == T_LT || cmp == T_LTEQ) && p.nodes[right].kind == N_INTEGER {
        c_expr = left; c_ub = p.nodes[right].integer + (if cmp == T_LTEQ { 1 } else { 0 });
    } else if (cmp == T_GT || cmp == T_GTEQ) && p.nodes[left].kind == N_INTEGER {
        c_expr = right; c_ub = p.nodes[left].integer + (if cmp == T_GTEQ { 1 } else { 0 });
    }
    if c_expr >= 0 && c_ub > 0 && c_ub <= 1048577 {
        let cn: const Node& = p.nodes[c_expr];
        if cn.kind == N_NAME && bs.nlen == 0 && cn.symbol >= 0 && !opt_type_unsigned(p, p.symbols[cn.symbol].type_id) { return; }
        if opt_index_key_into(p, o, bs, c_expr) {
            let nonneg = opt_key_unsigned_raw(p, bs.key_sym, bs.key_field) || (bs.key_field < 0 && opt_has_nonneg(bs, bs.key_sym));
            if nonneg { opt_add_guard_raw(bs, bs.key_sym, bs.key_field, bs.key_ref, -2, c_ub, true); }
        } else if cn.kind == N_BINARY && cn.integer == T_MUL && cn.type_id == TYPE_I64 && cn.left >= 0 && cn.right >= 0 &&
                  p.nodes[cn.left].kind == N_NAME && p.nodes[cn.right].kind == N_NAME &&
                  p.nodes[cn.left].symbol >= 0 && p.nodes[cn.left].symbol == p.nodes[cn.right].symbol {
            let msym = p.nodes[cn.left].symbol;
            let pre_ub = opt_sym_const_ub(bs, msym);
            if opt_has_nonneg(bs, msym) && pre_ub >= 0 && pre_ub <= 1048577 {
                opt_add_guard_raw(bs, msym, -1, false, -2, opt_isqrt_lt(c_ub) + 1, true);
            }
        }
        return;
    }
    let lhs = if cmp == T_LT || cmp == T_LTEQ { left } else { right };
    let rhs = if cmp == T_LT || cmp == T_LTEQ { right } else { left };
    let strict = cmp == T_LT || cmp == T_GT;
    if opt_maybe_len_expr(p, bs, rhs) && opt_len_expr_into(p, o, bs, rhs) && opt_index_key_into(p, o, bs, lhs) {
        if strict && bs.path_delta <= 0 || !strict && bs.path_delta <= -1 {
            if opt_key_unsigned_raw(p, bs.key_sym, bs.key_field) || (bs.key_field < 0 && opt_has_nonneg(bs, bs.key_sym)) {
                opt_add_guard_raw(bs, bs.key_sym, bs.key_field, bs.key_ref, bs.path_sym, bs.path_field, bs.path_imm);
                opt_add_len_min_raw(bs, bs.path_sym, bs.path_field, bs.path_imm, 1);
            }
        } else if !strict && bs.path_delta == 0 && bs.key_field < 0 && bs.key_sym >= 0 {
            opt_add_alias_raw(bs, bs.key_sym, bs.path_sym, bs.path_field, bs.path_imm, 0, true);
        }
    }
}

fn opt_harvest_cond(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, cond: i64, truthy_in: bool, cond_mutated: bool) {
    var cur = cond; var truthy = truthy_in;
    while cur >= 0 && p.nodes[cur].kind == N_UNARY && p.nodes[cur].integer == T_NOT {
        cur = p.nodes[cur].left; truthy = !truthy;
    }
    if cur < 0 { return; }
    let cn: const Node& = p.nodes[cur];
    if cn.kind != N_BINARY || cn.left < 0 || cn.right < 0 { return; }
    let cop = cn.integer;
    var need_p1 = false;
    if cop == T_ANDAND || cop == T_OROR {
        if cop == T_ANDAND && !truthy || cop == T_OROR && truthy { return; }
        opt_harvest_cond_pass(p, o, bs, cur, truthy, 0, cond_mutated, need_p1);
        if need_p1 { opt_harvest_cond_pass(p, o, bs, cur, truthy, 1, cond_mutated, need_p1); }
        return;
    }
    let lk = p.nodes[cn.left].kind;
    let rk = p.nodes[cn.right].kind;
    if lk == N_INTEGER || rk == N_INTEGER {
        opt_harvest_cond_pass(p, o, bs, cur, truthy, 0, cond_mutated, need_p1);
        if need_p1 { opt_harvest_cond_pass(p, o, bs, cur, truthy, 1, cond_mutated, need_p1); }
        return;
    }
    if cop == T_EQ || cop == T_NEQ {
        if (truthy && cop == T_EQ || !truthy && cop == T_NEQ) &&
           opt_maybe_len_expr(p, bs, cn.left) && opt_maybe_len_expr(p, bs, cn.right) {
            opt_harvest_cond_pass(p, o, bs, cur, truthy, 0, cond_mutated, need_p1);
        }
        return;
    }
    if cop != T_LT && cop != T_LTEQ && cop != T_GT && cop != T_GTEQ { return; }
    if bs.checkfree < 0 {
        let is_lt = if truthy { cop == T_LT || cop == T_LTEQ } else { cop == T_GT || cop == T_GTEQ };
        if !opt_maybe_len_expr(p, bs, if is_lt { cn.right } else { cn.left }) { return; }
    }
    opt_harvest_cond_pass(p, o, bs, cur, truthy, 1, cond_mutated, need_p1);
}

recursive fn opt_bound_expr(p: Program&, node: i64, out: u8[>..]&) {
    let n: const Node& = p.nodes[node];
    if n.kind == N_MEMBER || n.kind == N_INDEX {
        opt_bound_expr(p, n.left, out);
        if n.kind == N_INDEX {
            out.push('['); opt_bound_expr(p, n.right, out); out.push(']');
        } else {
            out.push('.'); out.append(token_text(p, n.token));
        }
    } else { out.append(token_text(p, n.token)); }
}

fn opt_checkfree_message(p: Program&, o: const OptBoundsFacts&, function: i64, out: u8[>..]&) {
    var chain: i64[>..] = [];
    var cur = function;
    var depth = 0;
    while cur >= 0 && depth < 32 {
        let cn: const Node& = p.nodes[cur];
        if cn.kind == N_FUNCTION && (cn.flags & F_SYNTHETIC) == 0 && cn.symbol >= 0 {
            chain.push(cur);
        }
        if cur >= o.checkfree_prev.len { break; }
        let prev = o.checkfree_prev[cur] as i64;
        if prev < 0 || prev == cur { break; }
        cur = prev; depth += 1;
    }
    var i = 0; var j = chain.len - 1;
    while i < j { let t = chain[i]; chain[i] = chain[j]; chain[j] = t; i += 1; j -= 1; }
    out.append("checkfree fn ");
    if chain.len > 0 {
        for fn_node, ci in chain {
            if ci == 1 { out.append(" calls "); }
            else if ci > 1 { out.append(", which calls "); }
            let sym = p.nodes[fn_node].symbol;
            if sym >= 0 { out.append(token_text(p, p.symbols[sym].name_token)); }
        }
        if chain.len > 1 { out.append(", which"); }
    } else if function >= 0 && p.nodes[function].symbol >= 0 {
        out.append(token_text(p, p.symbols[p.nodes[function].symbol].name_token));
    }
    out.append(" keeps a bounds check");
    if function >= 0 && p.nodes[function].kind == N_FUNCTION_VALUE && p.nodes[function].symbol >= 0 {
        let owner = p.symbols[p.nodes[function].symbol].owner;
        if owner < 0 {
            out.append(" in code written in a global initializer");
        } else if (chain.len == 0 || owner != chain[chain.len - 1]) && p.nodes[owner].symbol >= 0 {
            out.append(" in code written in fn ");
            out.append(token_text(p, p.symbols[p.nodes[owner].symbol].name_token));
        }
    }
    out.append(": ");
}

fn opt_checkfree_diagnose(p: Program&, node: i64, msg: const u8[:]) {
    let token = p.nodes[node].token;
    let t = p.tokens[token];
    for d in p.diagnostics {
        if d.source == t.source && d.line == t.line &&
           same_bytes(p.messages[d.message_start..d.message_start + d.message_len], msg) { return; }
    }
    diagnose(p, token, msg);
}

fn opt_checkfree_index(p: Program&, o: const OptBoundsFacts&, function: i64, node: i64, left: i64, right: i64) {
    var msg: u8[>..] = [];
    opt_checkfree_message(p, o, function, msg);
    let n: const Node& = p.nodes[right];
    let ty = check_index_value(p, right, -1);
    let index_type = ty >= 0;
    if !index_type && (n.kind == N_INDEX || n.kind == N_MEMBER || n.kind == N_CALL) {
        opt_bound_expr(p, right, msg);
        msg.append(" is read out of an element, a field or a call result, whose value the analysis does not know; an index type (`u32 in a`) for what is stored there carries it (§3.11)");
    } else {
        msg.append("nothing shows "); opt_bound_expr(p, right, msg);
        msg.append(" < "); opt_bound_expr(p, left, msg); msg.append(".len");
        if index_type && p.types[ty].pool >= 0 {
            msg.append("; "); opt_bound_expr(p, right, msg); msg.append(" is a ");
            diag_append_type(p, ty, msg);
            msg.append(", so `assert("); opt_bound_expr(p, left, msg);
            msg.append(".len >= "); msg.append(token_text(p, p.symbols[p.types[ty].pool].name_token));
            msg.append(".len)` where neither changes after it would settle it");
        }
    }
    opt_checkfree_diagnose(p, node, msg);
}

fn opt_index_pool_path(p: Program&, bs: OptBoundState&, expr: i64, inclusive: bool) -> bool {
    let ty = check_index_value(p, expr, -1);
    if ty < 0 || p.types[ty].pool < 0 || inclusive && (p.types[ty].flags & F_BOUND_TYPE) != 0 { return false; }
    opt_pool_path(p, bs, p.types[ty].pool);
    return true;
}

fn opt_pool_path(p: Program&, bs: OptBoundState&, symbol: i64) {
    let owner = p.symbols[symbol].component_owner;
    bs.path_sym = if owner < 0 { symbol } else { owner };
    bs.path_field = if owner < 0 { -1 } else { p.symbols[symbol].component };
    bs.path_imm = false;
}

struct OptBoundsSink { proofs: i64[:], used: i64 = 0, serial: bool = true, needs_serial: bool = false }

fn opt_bound_proven(p: Program&, sink: OptBoundsSink&, node: i64) {
    if sink.serial { p.nodes[node].flags |= F_BOUNDS_PROVEN; return; }
    if sink.used >= sink.proofs.len { sink.needs_serial = true; return; }
    sink.proofs[sink.used] = node;
    sink.used++;
}
fn opt_bound_diagnose(p: Program&, o: const OptBoundsFacts&, sink: OptBoundsSink&, bs: OptBoundState&, node: i64, pool: i64, bound: bool) {
    if !sink.serial { sink.needs_serial = true; return; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_INDEX { opt_checkfree_index(p, o, bs.checkfree, node, n.left, n.right); return; }
    var msg: u8[>..] = [];
    opt_checkfree_message(p, o, bs.checkfree, msg);
    if n.kind == N_SLICE {
        msg.append("slice of "); opt_bound_expr(p, n.left, msg);
        msg.append(": the analysis cannot relate the slice's bounds to the length");
    } else {
        msg.append("nothing shows "); opt_bound_expr(p, n.left, msg);
        if bound { msg.append(" <= "); } else { msg.append(" < "); }
        msg.append(token_text(p, p.symbols[pool].name_token)); msg.append(".len");
    }
    opt_checkfree_diagnose(p, node, msg);
}
inline fn opt_bound_stopped(sink: const OptBoundsSink&) -> bool { return sink.needs_serial; }

fn opt_check_index_cast(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let n: const Node& = p.nodes[node];
    let ty = if n.right >= 0 { p.nodes[n.right].type_id } else { n.type_id };
    if ty < 0 || p.types[ty].kind != TY_INT || p.types[ty].index_type < 0 || p.types[ty].pool < 0 { return; }
    let pool = p.types[ty].pool;
    opt_pool_path(p, bs, pool);
    let symbol = bs.path_sym; let field = bs.path_field;
    let bound = (p.types[ty].flags & F_BOUND_TYPE) != 0;
    let upper = opt_upper_bound_const_bs(p, bs, n.left, false);
    var proven = bound && upper == 0;
    let fixed = opt_fixed_index_upper(p, ty);
    if upper >= 0 && upper <= fixed || (p.nodes[node].flags & F_BOUNDS_PROVEN) != 0 { proven = true; }
    if upper >= 0 && upper < 9223372036854775807 && opt_has_len_min_raw(bs, symbol, field, upper + (if bound { 0 } else { 1 })) {
        proven = true;
    }
    if opt_index_pool_path(p, bs, n.left, !bound) &&
       opt_length_le(bs, bs.path_sym, bs.path_field, symbol, field) { proven = true; }
    if !proven && opt_index_key_into(p, o, bs, n.left) {
        for i in 0..bs.glen {
            let g = bs.guards[i];
            if g.index_sym == bs.key_sym && g.index_field == bs.key_field &&
               opt_length_le(bs, g.arr_sym, g.arr_field, symbol, field) { proven = true; break; }
        }
    }
    if proven { opt_bound_proven(p, sink, node); }
    else { opt_bound_diagnose(p, o, sink, bs, node, pool, bound); }
}

fn opt_bound_le_len(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, expr: i64, len_min: i64, has_path: bool, symbol: i64, field: i64) -> bool {
    if !opt_is_nonneg(p, o, bs, expr) { return false; }
    if has_path && opt_index_pool_path(p, bs, expr, false) && opt_length_le(bs, bs.path_sym, bs.path_field, symbol, field) { return true; }
    if !opt_index_key_into(p, o, bs, expr) { return false; }
    let ksym = bs.key_sym; let kfield = bs.key_field;
    for gi in 0..bs.glen {
        let g: const OptBoundGuard& = bs.guards[gi];
        if g.index_sym == ksym && g.index_field == kfield {
            if g.arr_sym == -2 {
                if g.arr_field - 1 <= len_min || has_path && opt_has_len_min_raw(bs, symbol, field, g.arr_field - 1) { return true; }
            } else if has_path && opt_length_le(bs, g.arr_sym, g.arr_field, symbol, field) { return true; }
        }
    }
    if has_path && kfield < 0 {
        for ai in 0..bs.alen {
            let a: const OptLenAlias& = bs.aliases[ai];
            if a.sym == ksym && a.delta <= 0 && opt_length_le(bs, a.arr_sym, a.arr_field, symbol, field) { return true; }
        }
    }
    return false;
}

fn opt_check_slice(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let n: const Node& = p.nodes[node];
    let lo = if n.right < 0 { 0 } else if p.nodes[n.right].kind == N_INTEGER { p.nodes[n.right].integer } else { -1 };
    let hi = if n.third < 0 { -1 } else { opt_upper_bound_const_bs(p, bs, n.third, false) };
    var len_min = 0;
    var ty: i64 = p.nodes[n.left].type_id;
    if ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
    if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].array_kind == A_FIXED { len_min = p.types[ty].count; }
    let has_path = opt_array_path_into(p, o, bs, n.left);
    let symbol = bs.path_sym; let field = bs.path_field;
    var proven = false;
    if (n.flags & (F_FROM_END | F_TO_END)) == 0 {
        if n.third < 0 {
            if lo >= 0 {
                proven = lo <= len_min || has_path && opt_has_len_min_raw(bs, symbol, field, lo);
            } else if n.right >= 0 {
                proven = opt_bound_le_len(p, o, bs, n.right, len_min, has_path, symbol, field);
            }
        } else if lo >= 0 && opt_is_nonneg(p, o, bs, n.third) {
            let ordered = lo == 0 || p.nodes[n.third].kind == N_INTEGER && lo <= hi;
            if ordered {
                proven = hi >= 0 && (hi <= len_min || has_path && opt_has_len_min_raw(bs, symbol, field, hi)) ||
                         opt_bound_le_len(p, o, bs, n.third, len_min, has_path, symbol, field);
            }
        }
    }
    if proven { opt_bound_proven(p, sink, node); }
    else if bs.checkfree >= 0 { opt_bound_diagnose(p, o, sink, bs, node, -1, false); }
}

fn opt_check_index(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let flags = nodes[node].flags;
    let left = nodes[node].left;
    let right = nodes[node].right;
    if right < 0 { return; }
    let rk = nodes[right].kind;
    let rty = nodes[right].type_id;
    let has_path = opt_array_path_into(p, o, bs, left);
    let psym = bs.path_sym; let pfield = bs.path_field; let pimm = bs.path_imm;
    var fixed_count: i64 = -1;
    var fty: i64 = nodes[left].type_id;
    if fty >= 0 && p.types[fty].kind == TY_REF { fty = p.types[fty].element; }
    if fty >= 0 && p.types[fty].kind == TY_ARRAY && p.types[fty].array_kind == A_FIXED {
        fixed_count = p.types[fty].count;
    }
    var has_key = false;
    var ksym: i64 = -1; var kfield: i64 = -1; var kref = false;
    if (has_path || fixed_count > 0) && (rk == N_NAME || rk == N_MEMBER || rk == N_CAST) {
        has_key = opt_index_key_into(p, o, bs, right);
        ksym = bs.key_sym; kfield = bs.key_field; kref = bs.key_ref;
    }
    var proven = (flags & F_BOUNDS_PROVEN) != 0;
    if !proven {
        // Testing the proof uses only scratch outputs. Insert the guard below
        // in either case, so buffered proof bits can be reduced by OR.
        // 1. Active guard `(key, path)` or constant upper bound `arr_sym == -2` (commonest case — check first!).
        if has_key && bs.glen > 0 {
            for gi in 0..bs.glen {
                let g: const OptBoundGuard& = bs.guards[gi];
                if g.index_sym == ksym && g.index_field == kfield {
                    if g.arr_sym == -2 {
                        if fixed_count > 0 && g.arr_field <= fixed_count ||
                           has_path && bs.mlen > 0 && opt_has_len_min_raw(bs, psym, pfield, g.arr_field) {
                            proven = true; break;
                        }
                    } else if has_path &&
                              (g.arr_sym == psym && g.arr_field == pfield ||
                               bs.elen > 0 && opt_length_le(bs, g.arr_sym, g.arr_field, psym, pfield)) {
                        proven = true; break;
                    }
                }
            }
        }
        // 1b. `arr[idx - 1]` when `idx` has a positive active guard (`1 <= idx < arr.len`).
        if !proven && has_path && bs.glen > 0 && rk == N_BINARY && nodes[right].integer == T_MINUS {
            let sub_r = nodes[right].right;
            if sub_r >= 0 && nodes[sub_r].kind == N_INTEGER && nodes[sub_r].integer == 1 &&
               opt_index_key_into(p, o, bs, nodes[right].left) && bs.key_field < 0 {
                let dsym = bs.key_sym;
                for gi in 0..bs.glen {
                    let g: const OptBoundGuard& = bs.guards[gi];
                    if g.index_sym == dsym && g.index_field < 0 && g.pos &&
                       (g.arr_sym == psym && g.arr_field == pfield ||
                        bs.elen > 0 && opt_length_le(bs, g.arr_sym, g.arr_field, psym, pfield)) {
                        proven = true; break;
                    }
                }
            }
        }
        // 2. Constant / u8 / u16 / constant-bitmask / div-mod-shift / bounded-arithmetic upper bound against fixed array or LenMin.
        if !proven && (fixed_count > 0 || has_path && bs.mlen > 0) &&
           (rk == N_INTEGER || rk == N_BINARY || rk == N_CAST || rk == N_BLOCK || rty == TYPE_U8 || rty == TYPE_U16 || opt_fixed_index_upper(p, rty) >= 0) {
            let ub = opt_upper_bound_const_bs(p, bs, right);
            if ub >= 0 && (fixed_count > 0 && ub < fixed_count || has_path && bs.mlen > 0 && opt_has_len_min_raw(bs, psym, pfield, ub + 1)) {
                proven = true;
            }
        }
        // 3. `arr[arr.len - k]` when `arr.len >= k`.
        if !proven && has_path && bs.mlen > 0 && rk == N_BINARY && nodes[right].integer == T_MINUS {
            if opt_len_expr_into(p, o, bs, right) && !bs.path_le_only && bs.path_sym == psym && bs.path_field == pfield &&
               bs.path_delta < 0 && opt_has_len_min_raw(bs, psym, pfield, -bs.path_delta) {
                proven = true;
            }
        }
        // 4. Bitmask `arr[x & (arr.len - 1)]` (with arr.len >= 1) or unsigned `arr[u % arr.len]`.
        if !proven && has_path && (rk == N_BINARY && (nodes[right].integer == T_BITAND || nodes[right].integer == T_MOD) || rk == N_CAST) {
            if opt_match_inbounds_into(p, o, bs, right) && bs.path_sym == psym && bs.path_field == pfield {
                proven = true;
            }
        }
        if !proven && has_path && bs.elen > 0 && opt_index_pool_path(p, bs, right, true) {
            proven = opt_length_le(bs, bs.path_sym, bs.path_field, psym, pfield);
        }
        if proven { opt_bound_proven(p, sink, node); }
    }
    if bs.checkfree >= 0 && !proven { opt_bound_diagnose(p, o, sink, bs, node, -1, false); }
    if has_key {
        if has_path { opt_add_guard_raw(bs, ksym, kfield, kref, psym, pfield, pimm); }
        if fixed_count > 0 && kfield < 0 { opt_add_guard_raw(bs, ksym, -1, false, -2, fixed_count, true); }
        if kfield < 0 { opt_add_nonneg(bs, ksym); }
    }
}

recursive fn opt_prove_if(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let left = n.left; let right = n.right; let third = n.third;
    if third >= 0 && nodes[third].kind == N_IF {
        var cur = node; var outer_snap: i64 = -2; var chain_mark = OptMutMark {};
        while cur >= 0 && nodes[cur].kind == N_IF && nodes[cur].left >= 0 {
            let cn: const Node& = nodes[cur];
            let cl = cn.left; let cr = cn.right; let ct = cn.third;
            let cany0 = bs.mut_any_gen;
            let clk = nodes[cl].kind;
            if clk < N_INTEGER || clk > N_NAME { opt_prove_bounds(p, o, bs, sink, cl); }
            let cond_mut = bs.mut_any_gen != cany0;
            let s = opt_snap_push(bs);
            let tmark = opt_mut_mark(bs);
            opt_harvest_cond(p, o, bs, cl, true, cond_mut);
            if cr >= 0 { opt_prove_bounds(p, o, bs, sink, cr); }
            if outer_snap == -2 && !opt_diverges(p, cr) {
                outer_snap = s; chain_mark = tmark;
                opt_snap_restore(bs, outer_snap);
            } else {
                opt_snap_pop(bs, s);
            }
            opt_harvest_cond(p, o, bs, cl, false, cond_mut);
            cur = ct;
        }
        if cur >= 0 { opt_prove_bounds(p, o, bs, sink, cur); }
        if outer_snap != -2 { opt_snap_pop_replay(bs, outer_snap, chain_mark); }
        return;
    }
    let cany0 = bs.mut_any_gen;
    let lk = nodes[left].kind;
    if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); }
    let cond_mut = bs.mut_any_gen != cany0;
    let snap = opt_snap_push(bs);
    let tmark = opt_mut_mark(bs);
    opt_harvest_cond(p, o, bs, left, true, cond_mut);
    if right >= 0 { opt_prove_bounds(p, o, bs, sink, right); }
    let td = opt_mut_finish(bs, tmark);
    let then_div = opt_diverges(p, right);
    if third >= 0 {
        let else_div = opt_diverges(p, third);
        opt_snap_restore(bs, snap);
        let emark = opt_mut_mark(bs);
        opt_harvest_cond(p, o, bs, left, false, cond_mut);
        opt_prove_bounds(p, o, bs, sink, third);
        if then_div && !else_div { opt_snap_discard(bs, snap); return; }
        let ed = opt_mut_finish(bs, emark);
        opt_snap_pop(bs, snap);
        if else_div && !then_div {
            if snap >= 0 { opt_harvest_cond(p, o, bs, left, true, cond_mut); opt_replay_delta(bs, td); }
            else if !td.anyd { opt_harvest_cond(p, o, bs, left, true, cond_mut); }
        } else if !then_div && !else_div && snap >= 0 {
            opt_replay_delta(bs, td); opt_replay_delta(bs, ed);
        }
    } else {
        opt_snap_pop(bs, snap);
        if then_div { opt_harvest_cond(p, o, bs, left, false, cond_mut); }
        else if snap >= 0 { opt_replay_delta(bs, td); }
    }
}

recursive fn opt_for_body_clean_for_push(p: Program&, node: i64, arr_sym: i64, inner: i64[16]&, inner_len: i64, loop_depth: i64, budget: i64&) -> bool {
    if node < 0 { return true; }
    if budget <= 0 { return false; }
    budget--;
    let n: const Node& = p.nodes[node];
    let k = n.kind;
    if k >= N_INTEGER && k <= N_NAME || k == N_EMPTY || k == N_FUNCTION || k == N_FUNCTION_VALUE { return true; }
    if k == N_RETURN { return false; }
    if k == N_BREAK || k == N_CONTINUE {
        if n.symbol < 0 { if loop_depth <= 0 { return false; } }
        else {
            var found = false;
            for i in 0..inner_len { if inner[i] == n.symbol { found = true; break; } }
            if !found { return false; }
        }
    }
    if k == N_ASSIGN || k == N_MULTI_ASSIGN {
        var target = n.left; if k == N_MULTI_ASSIGN { target = n.first; }
        while target >= 0 {
            if p.nodes[target].kind == N_NAME && p.nodes[target].symbol == arr_sym { return false; }
            if k != N_MULTI_ASSIGN { break; }
            target = p.nodes[target].next;
        }
    } else if k == N_CALL {
        if (n.flags & F_DISPATCH) != 0 { return false; }
        if n.symbol >= 0 && n.symbol < p.symbols.len {
            let s: const Symbol& = p.symbols[n.symbol];
            if (s.flags & S_BUILTIN) != 0 {
                let bi = s.index;
                if bi != 24 && bi != 25 && bi != 3 && bi != 4 && bi != 5 && bi != 6 && bi != 21 && bi != 22 && bi != 38 && bi != 39 {
                    if n.first >= 0 && check_place_root(p, n.first) == arr_sym { return false; }
                }
            } else if (s.flags & S_EXTERN) != 0 { return false; }
            else {
                if s.node >= 0 && (p.nodes[s.node].flags & F_UNWINDS) != 0 { return false; }
                var arg = n.first;
                while arg >= 0 {
                    if (p.nodes[arg].flags & F_REFERENCE_CONTEXT) != 0 && check_place_root(p, arg) == arr_sym { return false; }
                    arg = p.nodes[arg].next;
                }
            }
        } else { return false; }
    }
    var next_inner = inner_len;
    var next_ld = loop_depth;
    let is_inner_loop = k == N_FOR || k == N_WHILE || k == N_LOOP;
    if is_inner_loop || k == N_BLOCK && (n.flags & F_EARLY) != 0 {
        if next_inner < 16 { inner[next_inner] = node; next_inner++; }
        if is_inner_loop { next_ld++; }
    }
    var ch = n.first;
    while ch >= 0 { if !opt_for_body_clean_for_push(p, ch, arr_sym, inner, next_inner, next_ld, budget) { return false; } ch = p.nodes[ch].next; }
    if n.left >= 0 && k != N_RECORD && k != N_VARIABLE && k != N_PARAM && k != N_FIELD {
        if !opt_for_body_clean_for_push(p, n.left, arr_sym, inner, next_inner, next_ld, budget) { return false; }
    }
    if n.right >= 0 { if !opt_for_body_clean_for_push(p, n.right, arr_sym, inner, next_inner, next_ld, budget) { return false; } }
    if n.third >= 0 && k != N_CALL { if !opt_for_body_clean_for_push(p, n.third, arr_sym, inner, next_inner, next_ld, budget) { return false; } }
    return true;
}
fn opt_local_array_sym(p: Program&, o: const OptBoundsFacts&, sym: i64) -> bool {
    return sym >= 0 && sym < o.facts.len &&
        (p.symbols[sym].flags & (S_GLOBAL | S_CAPTURE)) == 0 &&
        (o.facts[sym].flags & OPT_FACT_ADDRESSED) == 0 &&
        p.symbols[sym].type_id >= 0 && p.types[p.symbols[sym].type_id].kind == TY_ARRAY;
}
fn opt_for_unconditional_push_sym(p: Program&, o: const OptBoundsFacts&, body: i64, loop_node: i64) -> i64 {
    if body < 0 || p.nodes[body].kind != N_BLOCK { return -1; }
    var st = p.nodes[body].first;
    while st >= 0 {
        var call = st;
        if p.nodes[call].kind == N_EXPR_STMT { call = p.nodes[call].left; }
        if call >= 0 && p.nodes[call].kind == N_CALL && p.nodes[call].symbol >= 0 &&
           (p.symbols[p.nodes[call].symbol].flags & S_BUILTIN) != 0 &&
           p.symbols[p.nodes[call].symbol].index == 24 && p.nodes[call].first >= 0 {
            let recv = opt_unwrap_deref(p, p.nodes[call].first);
            if recv >= 0 && p.nodes[recv].kind == N_NAME && opt_local_array_sym(p, o, p.nodes[recv].symbol) {
                var inner: i64[16] = [0; 16]; var budget = 512;
                if opt_for_body_clean_for_push(p, body, p.nodes[recv].symbol, inner, 0, 0, budget) { return p.nodes[recv].symbol; }
            }
        }
        st = p.nodes[st].next;
    }
    return -1;
}
recursive fn opt_prove_for(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let first = n.first; let left = n.left; let right = n.right;
    if (n.flags & F_CORO) != 0 {
        if left >= 0 { opt_prove_bounds(p, o, bs, sink, left); }
        opt_kill_mutable_all(o, bs);
        if right >= 0 { opt_prove_bounds(p, o, bs, sink, right); }
        opt_kill_mutable_all(o, bs);
        return;
    }
    let lk = nodes[left].kind;
    if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); }
    let snap = opt_snap_push(bs);
    var bind_sym: i64 = -1;
    var bind_nonneg = false;
    var bind_pos = false;
    var bind_asym: i64 = -1; var bind_afield: i64 = -1; var bind_aimm = false;
    if lk == N_RANGE && first >= 0 {
        let rlo = nodes[left].left;
        let rhi = nodes[left].right;
        let inclusive = (nodes[left].flags & F_INCLUSIVE) != 0;
        let idx_sym = nodes[first].symbol;
        if idx_sym >= 0 && opt_index_safe(p, o, idx_sym) {
            bind_sym = idx_sym;
            bind_nonneg = opt_is_nonneg(p, o, bs, rlo);
            bind_pos = rlo >= 0 && nodes[rlo].kind == N_INTEGER && nodes[rlo].integer >= 1;
            if bind_nonneg &&
               (rhi >= 0 && opt_maybe_len_expr(p, bs, rhi) && opt_len_expr_into(p, o, bs, rhi) && (!inclusive && bs.path_delta <= 0 || inclusive && bs.path_delta <= -1) ||
                opt_index_pool_path(p, bs, rhi, inclusive)) {
                bind_asym = bs.path_sym; bind_afield = bs.path_field; bind_aimm = bs.path_imm;
            } else if bind_nonneg && rhi >= 0 && nodes[rhi].kind == N_INTEGER {
                let ub = nodes[rhi].integer + (if inclusive { 1 } else { 0 });
                if ub > 0 { bind_asym = -2; bind_afield = ub; bind_aimm = true; }
            }
        }
    } else if first >= 0 {
        var lt: i64 = nodes[left].type_id;
        while lt >= 0 && p.types[lt].kind == TY_REF { lt = p.types[lt].element; }
        if lt >= 0 && (p.types[lt].kind == TY_ARRAY || p.types[lt].kind == TY_SLICE) {
            let second = nodes[first].next;
            if second >= 0 && nodes[second].symbol >= 0 && opt_index_safe(p, o, nodes[second].symbol) {
                bind_sym = nodes[second].symbol;
                bind_nonneg = true;
                if opt_array_path_into(p, o, bs, left) {
                    bind_asym = bs.path_sym; bind_afield = bs.path_field; bind_aimm = bs.path_imm;
                }
            }
        } else if nodes[first].symbol >= 0 && opt_index_safe(p, o, nodes[first].symbol) {
            bind_sym = nodes[first].symbol;
            bind_nonneg = true;
            if opt_maybe_len_expr(p, bs, left) && opt_len_expr_into(p, o, bs, left) && bs.path_delta <= 0 {
                bind_asym = bs.path_sym; bind_afield = bs.path_field; bind_aimm = bs.path_imm;
            } else if lk == N_INTEGER && nodes[left].integer > 0 {
                bind_asym = -2; bind_afield = nodes[left].integer; bind_aimm = true;
            }
        }
    }
    var ks: i64[4] = [-1; 4];
    var keep_count: i64 = 0;
    if bs.nlen > 0 && bs.glen > 0 && (bind_asym >= 0 || bind_asym == -2) {
        var seq_bounded = bind_aimm;
        if !seq_bounded && lk != N_RANGE {
            var lt2: i64 = nodes[left].type_id;
            while lt2 >= 0 && p.types[lt2].kind == TY_REF { lt2 = p.types[lt2].element; }
            if lt2 >= 0 && (p.types[lt2].kind == TY_SLICE || p.types[lt2].kind == TY_ARRAY) { seq_bounded = true; }
        }
        if seq_bounded {
            for ni in 0..bs.nlen {
                let nsym = bs.nonneg[ni];
                if keep_count < 4 && nsym >= 0 && p.symbols[nsym].type_id == TYPE_I64 {
                    let pre_ub = opt_sym_const_ub(bs, nsym);
                    if pre_ub >= 0 && pre_ub <= 1048576 {
                        var ok = opt_sym_immutable(o, nsym);
                        if !ok {
                            bs.scan_budget = 128;
                            let incs = opt_count_unit_steps(p, o, bs, right, nsym, false, false, right);
                            ok = incs >= 0 && incs <= 1;
                        }
                        if ok { ks[keep_count] = nsym; keep_count++; }
                    }
                }
            }
        }
    }
    let bmark = opt_mut_mark(bs);
    if snap >= 0 { bs.scan_budget = 512; opt_invalidate_subtree(p, o, bs, right); }
    for ki in 0..keep_count { opt_add_nonneg(bs, ks[ki]); }
    let bind_imm = bind_sym >= 0 && (p.symbols[bind_sym].flags & S_MUTABLE) == 0 && opt_sym_immutable(o, bind_sym);
    var bind_ok = false;
    if bind_sym >= 0 {
        if bind_imm { bind_ok = true; }
        else { bs.scan_budget = 128; bind_ok = !opt_subtree_modifies_sym(p, bs, right, bind_sym); }
    }
    if bind_ok && opt_is_index_var(o, bind_sym) {
        if bind_nonneg { opt_add_nonneg(bs, bind_sym); }
        if bind_asym >= 0 || bind_asym == -2 {
            var arr_ok = bind_aimm;
            if !arr_ok { bs.scan_budget = 128; arr_ok = !opt_subtree_may_shrink_arr(p, o, bs, right, bind_asym, bind_afield, bind_aimm); }
            if arr_ok {
                opt_add_guard_raw(bs, bind_sym, -1, false, bind_asym, bind_afield, bind_aimm);
                if bind_pos { opt_mark_guard_pos(bs, bind_sym); }
            }
        }
    }
    if right >= 0 { opt_prove_bounds(p, o, bs, sink, right); }
    opt_snap_pop_replay(bs, snap, bmark);
    for ki in 0..keep_count { opt_add_nonneg(bs, ks[ki]); }
    var trip_count: i64 = 0;
    if lk == N_INTEGER && nodes[left].integer > 0 && nodes[left].integer <= 1048576 {
        trip_count = nodes[left].integer;
    } else if lk == N_RANGE && nodes[left].left >= 0 && nodes[left].right >= 0 &&
              nodes[nodes[left].left].kind == N_INTEGER && nodes[nodes[left].right].kind == N_INTEGER {
        let lo = nodes[nodes[left].left].integer;
        let hi = nodes[nodes[left].right].integer;
        let inc = if (nodes[left].flags & F_INCLUSIVE) != 0 { 1 } else { 0 };
        if lo >= 0 && hi >= lo && hi <= 1048576 && hi - lo + inc > 0 && hi - lo + inc <= 1048576 { trip_count = hi - lo + inc; }
    }
    if trip_count > 0 && right >= 0 {
        let push_sym = opt_for_unconditional_push_sym(p, o, right, node);
        if push_sym >= 0 { opt_add_len_min_raw(bs, push_sym, -1, true, trip_count); }
    }
}

fn opt_restore_loop_keeps(bs: OptBoundState&, ks: const i64[:], ksq: const bool[:], keep_count: i64, dg: const OptBoundGuard[:], dg_count: i64) {
    for ki in 0..keep_count {
        opt_add_nonneg(bs, ks[ki]);
        if ksq[ki] { opt_add_guard_raw(bs, ks[ki], -1, false, -2, 1048578, true); }
    }
    for di in 0..dg_count {
        opt_add_guard_raw(bs, dg[di].index_sym, -1, false, dg[di].arr_sym, dg[di].arr_field, dg[di].arr_imm_slice);
        opt_add_nonneg(bs, dg[di].index_sym);
    }
}
recursive fn opt_prove_while(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let left = n.left; let right = n.right;
    let snap = opt_snap_push(bs);
    // Ascending induction: `var i = 0; while i < arr.len { ... i++; }`,
    // `while j <= K { ... j += step; }`, or `while i * i <= K { ... i++; }`.
    var ks: i64[4] = [-1; 4]; var ksq: bool[4] = [false; 4];
    var keep_count: i64 = 0;
    var dg: OptBoundGuard[2] = [OptBoundGuard {}; 2];
    var dg_count: i64 = 0;
    if left >= 0 && nodes[left].kind == N_BINARY {
        let lop = nodes[left].integer;
        if lop == T_ANDAND || lop == T_LT || lop == T_LTEQ || lop == T_GT || lop == T_GTEQ {
        for ni in 0..bs.nlen {
            let nsym = bs.nonneg[ni];
            if keep_count < 4 && nsym >= 0 && p.symbols[nsym].type_id == TYPE_I64 {
                let cbound = opt_cond_const_bound(p, o, bs, left, nsym);
                let pre_ub = if cbound == 2 { opt_sym_const_ub(bs, nsym) } else { -1 };
                let bounded = opt_cond_bounds_sym(p, o, bs, left, nsym) || cbound == 1 || cbound == 2 && pre_ub >= 0 && pre_ub <= 1048576;
                if bounded {
                    var ok = opt_sym_immutable(o, nsym);
                    if !ok {
                        bs.scan_budget = 64;
                        if !opt_subtree_modifies_sym(p, bs, left, nsym) {
                            bs.scan_budget = 128;
                            let incs = opt_count_unit_steps(p, o, bs, right, nsym, false, cbound == 1, right);
                            ok = incs >= 0 && incs <= 1;
                        }
                    }
                    if ok { ks[keep_count] = nsym; ksq[keep_count] = cbound == 2; keep_count++; }
                }
            }
        }
        // Descending unit-step induction: `var j = i; while j > 0 && ... { ... j--; }`
        for gi in 0..bs.glen {
            if dg_count >= 2 { break; }
            let g: const OptBoundGuard& = bs.guards[gi];
            if g.index_field < 0 && g.index_sym >= 0 && p.symbols[g.index_sym].type_id == TYPE_I64 &&
               opt_cond_requires_pos(p, o, bs, left, g.index_sym) {
                bs.scan_budget = 64;
                if !opt_subtree_modifies_sym(p, bs, left, g.index_sym) {
                    bs.scan_budget = 128;
                    let decs = opt_count_unit_steps(p, o, bs, right, g.index_sym, true);
                    if decs >= 0 && decs <= 1 {
                        var arr_ok = g.arr_imm_slice;
                        if !arr_ok {
                            bs.scan_budget = 64;
                            arr_ok = !opt_subtree_may_shrink_arr(p, o, bs, left, g.arr_sym, g.arr_field, g.arr_imm_slice);
                            if arr_ok {
                                bs.scan_budget = 128;
                                arr_ok = !opt_subtree_may_shrink_arr(p, o, bs, right, g.arr_sym, g.arr_field, g.arr_imm_slice);
                            }
                        }
                        if arr_ok { dg[dg_count] = g; dg_count++; }
                    }
                }
            }
        }
        }
    }
    let lmark = opt_mut_mark(bs);
    if snap >= 0 {
        bs.scan_budget = 64; opt_invalidate_subtree(p, o, bs, left);
        bs.scan_budget = 128; opt_invalidate_subtree(p, o, bs, right);
    }
    opt_restore_loop_keeps(bs, ks[..], ksq[..], keep_count, dg[..], dg_count);
    let cany0 = bs.mut_any_gen;
    let lk = nodes[left].kind;
    if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); }
    let cond_mut = bs.mut_any_gen != cany0;
    opt_harvest_cond(p, o, bs, left, true, cond_mut);
    if right >= 0 { opt_prove_bounds(p, o, bs, sink, right); }
    opt_snap_pop_replay(bs, snap, lmark);
    opt_restore_loop_keeps(bs, ks[..], ksq[..], keep_count, dg[..], dg_count);
    if !bs.has_break && (node >= o.function_states.len || (o.function_states[node] & OPT_HAS_BREAK) == 0) {
        opt_harvest_cond(p, o, bs, left, false, cond_mut);
    }
}

recursive fn opt_prove_assign(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let left = n.left; let right = n.right; let op = n.integer;
    if left >= 0 {
        let lk = nodes[left].kind;
        if lk != N_NAME && (lk < N_INTEGER || lk > N_NAME) { opt_prove_bounds(p, o, bs, sink, left); }
    }
    if right >= 0 {
        let rk = nodes[right].kind;
        if rk < N_INTEGER || rk > N_NAME { opt_prove_bounds(p, o, bs, sink, right); }
    }
    var dst_sym: i64 = -1;
    var was_guarded = false;
    var rhs_nonneg = false;
    var rhs_asym: i64 = -1; var rhs_afield: i64 = -1; var rhs_aimm = false;
    if left >= 0 && nodes[left].kind == N_NAME && nodes[left].symbol >= 0 && opt_is_index_var(o, nodes[left].symbol) && opt_index_safe(p, o, nodes[left].symbol) {
        dst_sym = nodes[left].symbol;
        was_guarded = bs.glen > 0 && opt_sym_has_guard(bs, dst_sym);
        if op == T_ASSIGN && right >= 0 {
            let rk = nodes[right].kind;
            rhs_nonneg = opt_is_nonneg(p, o, bs, right);
            if (rk == N_BINARY && (nodes[right].integer == T_BITAND || nodes[right].integer == T_MOD) || rk == N_CAST) &&
               opt_match_inbounds_into(p, o, bs, right) {
                rhs_asym = bs.path_sym; rhs_afield = bs.path_field; rhs_aimm = bs.path_imm;
            }
        }
    }
    if bs.snap_depth > 0 || bs.glen > 0 || bs.nlen > 0 || bs.alen > 0 || bs.mlen > 0 || bs.elen > 0 {
        opt_invalidate_assign_target(p, o, bs, left);
    }
    if dst_sym >= 0 {
        if rhs_asym >= 0 {
            opt_add_guard_raw(bs, dst_sym, -1, false, rhs_asym, rhs_afield, rhs_aimm);
            opt_add_nonneg(bs, dst_sym);
        } else if rhs_nonneg {
            opt_add_nonneg(bs, dst_sym);
        } else if was_guarded && p.symbols[dst_sym].type_id == TYPE_I64 &&
                  (op == T_INC || op == T_PLUSEQ && right >= 0 && nodes[right].kind == N_INTEGER && nodes[right].integer == 1) {
            opt_add_nonneg(bs, dst_sym);
        }
    }
}

recursive fn opt_prove_var(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let first = n.first; let right = n.right; let sym = n.symbol;
    let is_inlined_p = (n.flags & F_INLINED_PARAM) != 0; let has_extra = (n.flags & F_HAS_EXTRA) != 0;
    let saved = bs.checkfree; let saved_body = bs.body;
    if bs.inline_parent_body >= 0 && (is_inlined_p || has_extra) {
        if is_inlined_p {
            // Arguments to an inlined call still execute as the caller's text.
            bs.checkfree = bs.inline_parent; bs.body = bs.inline_parent_body;
        } else {
            let origin = node_origin(p, node);
            if origin >= 0 && nodes[origin].kind == N_PARAM {
                bs.checkfree = bs.inline_parent; bs.body = bs.inline_parent_body;
            }
        }
    }
    if right >= 0 {
        let rk0 = nodes[right].kind;
        if rk0 < N_INTEGER || rk0 > N_NAME { opt_prove_bounds(p, o, bs, sink, right); }
        var extra = nodes[right].next;
        while extra >= 0 {
            let ek = nodes[extra].kind;
            if ek < N_INTEGER || ek > N_NAME { opt_prove_bounds(p, o, bs, sink, extra); }
            extra = nodes[extra].next;
        }
    }
    bs.checkfree = saved; bs.body = saved_body;
    if sym < 0 || first >= 0 || right < 0 { return; }
    let rk = nodes[right].kind; let is_idx = opt_is_index_var(o, sym);
    if !is_idx && !is_inlined_p && !has_extra && (rk == N_INTEGER || rk == N_BOOL || rk == N_FLOAT || rk == N_NULL || rk == N_NAME && bs.alen == 0) { return; }
    if !opt_index_safe(p, o, sym) { return; }
    if opt_maybe_len_expr(p, bs, right) && opt_len_expr_into(p, o, bs, right) && bs.path_delta <= 0 {
        opt_add_alias_raw(bs, sym, bs.path_sym, bs.path_field, bs.path_imm, bs.path_delta, bs.path_le_only);
        if bs.path_delta == 0 && is_idx { opt_add_nonneg(bs, sym); }
    } else if rk == N_BINARY && nodes[right].integer == T_DIV && nodes[right].left >= 0 && nodes[right].right >= 0 &&
              nodes[nodes[right].right].kind == N_INTEGER && nodes[nodes[right].right].integer >= 1 &&
              opt_len_expr_into(p, o, bs, nodes[right].left) && bs.path_delta == 0 {
        opt_add_alias_raw(bs, sym, bs.path_sym, bs.path_field, bs.path_imm, 0, true);
        if is_idx { opt_add_nonneg(bs, sym); }
    }
    if is_idx {
        if (rk == N_BINARY && (nodes[right].integer == T_BITAND || nodes[right].integer == T_MOD) || rk == N_CAST) &&
           opt_match_inbounds_into(p, o, bs, right) {
            opt_add_guard_raw(bs, sym, -1, false, bs.path_sym, bs.path_field, bs.path_imm);
            opt_add_nonneg(bs, sym);
        } else if rk == N_NAME && bs.glen > 0 && nodes[right].symbol >= 0 {
            let rsym = nodes[right].symbol;
            let gcount = bs.glen;
            for gi in 0..gcount {
                if bs.guards[gi].index_sym == rsym && bs.guards[gi].index_field < 0 {
                    let was_pos = bs.guards[gi].pos;
                    opt_add_guard_raw(bs, sym, -1, false, bs.guards[gi].arr_sym, bs.guards[gi].arr_field, bs.guards[gi].arr_imm_slice);
                    if was_pos { opt_mark_guard_pos(bs, sym); }
                }
            }
            if opt_is_nonneg(p, o, bs, right) { opt_add_nonneg(bs, sym); }
        } else if rk == N_INTEGER && nodes[right].integer >= 0 {
            opt_add_guard_raw(bs, sym, -1, false, -2, nodes[right].integer + 1, true);
            opt_add_nonneg(bs, sym);
        } else {
            let ub = opt_upper_bound_const_bs(p, bs, right);
            if ub >= 0 && ub <= 1048576 {
                opt_add_guard_raw(bs, sym, -1, false, -2, ub + 1, true);
                opt_add_nonneg(bs, sym);
            } else if opt_is_nonneg(p, o, bs, right) {
                opt_add_nonneg(bs, sym);
            }
        }
    }
    if rk == N_ARRAY || rk == N_FILL {
        let rn: const Node& = nodes[right];
        if rn.third < 0 {
            var count: i64 = 0;
            if rn.right >= 0 {
                if nodes[rn.right].kind == N_INTEGER && nodes[rn.right].integer > 0 {
                    count = nodes[rn.right].integer;
                }
            } else {
                count = check_list_count(p, rn.first);
            }
            if count > 0 {
                let raw_sty = p.symbols[sym].type_id;
                let unaliased_local = (p.symbols[sym].flags & (S_GLOBAL | S_CAPTURE)) == 0 &&
                    (o.facts[sym].flags & OPT_FACT_ADDRESSED) == 0 &&
                    raw_sty >= 0 && (p.types[raw_sty].kind == TY_ARRAY ||
                        p.types[raw_sty].kind == TY_SLICE && (p.symbols[sym].flags & S_MUTABLE) == 0 &&
                        (o.facts[sym].flags & OPT_FACT_DIRECT_WRITTEN) == 0);
                opt_add_len_min_raw(bs, sym, -1, unaliased_local, count);
            }
        }
    } else if rk == N_STRING {
        let slen = p.tokens[nodes[right].token].text_len;
        if slen > 0 {
            let sym_imm = (p.symbols[sym].flags & (S_MUTABLE | S_GLOBAL)) == 0 &&
                (o.facts[sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0;
            opt_add_len_min_raw(bs, sym, -1, sym_imm, slen);
        }
    } else if rk == N_CALL && nodes[right].symbol >= 0 &&
              (p.symbols[nodes[right].symbol].flags & S_BUILTIN) != 0 &&
              p.symbols[nodes[right].symbol].index == 17 && nodes[right].first >= 0 {
        var aty: i64 = nodes[nodes[right].first].type_id;
        while aty >= 0 && p.types[aty].kind == TY_REF { aty = p.types[aty].element; }
        var bcount: i64 = 0;
        if aty >= 0 && p.types[aty].kind == TY_ARRAY && p.types[aty].array_kind == A_FIXED {
            let el = p.types[aty].element;
            if el >= 0 && (p.types[el].kind == TY_INT || p.types[el].kind == TY_FLOAT || p.types[el].kind == TY_BOOL) && p.types[el].size > 0 {
                bcount = p.types[aty].count * p.types[el].size;
            }
        }
        if bcount > 0 {
            let sym_imm = (p.symbols[sym].flags & (S_MUTABLE | S_GLOBAL)) == 0 &&
                (o.facts[sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0;
            opt_add_len_min_raw(bs, sym, -1, sym_imm, bcount);
        }
    }
    if (is_inlined_p || has_extra) && (bs.glen > 0 || bs.mlen > 0 || bs.elen > 0) &&
       (rk == N_NAME || rk == N_MEMBER || rk == N_UNARY && nodes[right].integer == T_MUL) && (is_inlined_p || node_origin(p, node) >= 0) {
        let raw_sty = p.symbols[sym].type_id;
        var inner_sty: i64 = raw_sty;
        if inner_sty >= 0 && p.types[inner_sty].kind == TY_REF { inner_sty = p.types[inner_sty].element; }
        if inner_sty >= 0 && (p.types[inner_sty].kind == TY_ARRAY || p.types[inner_sty].kind == TY_SLICE) &&
           opt_array_path_into(p, o, bs, right) {
            let sym_imm = (p.symbols[sym].flags & (S_MUTABLE | S_GLOBAL)) == 0 &&
                raw_sty >= 0 && p.types[raw_sty].kind == TY_SLICE &&
                (o.facts[sym].flags & (OPT_FACT_DIRECT_WRITTEN | OPT_FACT_ADDRESSED)) == 0;
            opt_add_len_eq_raw(bs, sym, -1, sym_imm, bs.path_sym, bs.path_field, bs.path_imm);
        }
    }
}

fn opt_receiver_stable(p: Program&, o: const OptBoundsFacts&, sym: i64, field: i64, args_pure: bool) -> bool {
    return args_pure || field < 0 && opt_local_array_sym(p, o, sym);
}

fn opt_prove_call_post(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, node: i64, sym: i64, first: i64, args_pure: bool) {
    let nodes = o.nodes;
    if sym >= 0 && (p.symbols[sym].flags & S_BUILTIN) != 0 {
        let b = p.symbols[sym].index;
        if b == 4 || b == 5 || b == 6 || b == 21 || b == 22 || b == 38 || b == 39 { return; }
        if b == 3 && first >= 0 {
            opt_harvest_cond(p, o, bs, first, true, false);
            return;
        }
        if b == 24 && first >= 0 {
            bs.mut_any_gen++; bs.mut_grow_gen++;
            if bs.elen > 0 { opt_kill_eq_mutable_only(bs); }
            if opt_array_path_into(p, o, bs, first) && opt_receiver_stable(p, o, bs.path_sym, bs.path_field, args_pure) {
                opt_add_len_min_raw(bs, bs.path_sym, bs.path_field, bs.path_imm, 1);
            }
            return;
        }
        if b == 28 && first >= 0 {
            let has_rarr = opt_array_path_into(p, o, bs, first) && opt_receiver_stable(p, o, bs.path_sym, bs.path_field, args_pure);
            let r_sym = bs.path_sym; let r_field = bs.path_field; let r_imm = bs.path_imm;
            let second = nodes[first].next;
            var r_const: i64 = -1;
            var r_idx: i64 = -1;
            if second >= 0 {
                if nodes[second].kind == N_INTEGER && nodes[second].integer >= 1 && nodes[second].integer <= 1048576 {
                    r_const = nodes[second].integer;
                } else if nodes[second].kind == N_BINARY && nodes[second].integer == T_PLUS &&
                          nodes[second].left >= 0 && nodes[second].right >= 0 {
                    var candidate: i64 = -1;
                    if nodes[nodes[second].right].kind == N_INTEGER && nodes[nodes[second].right].integer >= 1 {
                        candidate = nodes[second].left;
                    } else if nodes[nodes[second].left].kind == N_INTEGER && nodes[nodes[second].left].integer >= 1 {
                        candidate = nodes[second].right;
                    }
                    if candidate >= 0 && opt_index_key_into(p, o, bs, candidate) && bs.key_field < 0 &&
                       (opt_key_unsigned_raw(p, bs.key_sym, -1) || opt_has_nonneg(bs, bs.key_sym)) {
                        r_idx = bs.key_sym;
                    }
                }
            }
            opt_invalidate_call(p, o, bs, node);
            if has_rarr {
                let r_min_imm = r_imm || r_field < 0 && opt_local_array_sym(p, o, r_sym);
                if r_const >= 1 { opt_add_len_min_raw(bs, r_sym, r_field, r_min_imm, r_const); }
                if r_idx >= 0 {
                    opt_add_guard_raw(bs, r_idx, -1, false, r_sym, r_field, r_imm);
                    opt_add_len_min_raw(bs, r_sym, r_field, r_min_imm, 1);
                }
            }
            return;
        }
    }
    if bs.snap_depth > 0 || bs.glen > 0 || bs.nlen > 0 || bs.alen > 0 || bs.mlen > 0 || bs.elen > 0 {
        opt_invalidate_call(p, o, bs, node);
    } else {
        bs.mut_any_gen++;
    }
}

recursive fn opt_prove_defer(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    if bs.checkfree >= 0 {
        let snap = opt_snap_push(bs);
        opt_snap_cow(bs);
        bs.glen = 0; bs.nlen = 0; bs.alen = 0; bs.mlen = 0; bs.elen = 0;
        opt_prove_bounds(p, o, bs, sink, node);
        opt_snap_pop(bs, snap);
    }
    bs.scan_budget = 128;
    opt_invalidate_subtree(p, o, bs, node);
}

recursive fn opt_prove_block(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, node: i64) {
    let nodes = o.nodes;
    let n: const Node& = nodes[node];
    let first = n.first;
    let rollback = (n.flags & F_EARLY) != 0 || n.type_id != TYPE_VOID || bs.has_break ||
        (node < o.function_states.len && (o.function_states[node] & OPT_HAS_BREAK) != 0);
    let empty_reset = rollback && bs.snap_depth == 0 && bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0;
    var mark = OptMutMark {}; var snap: i64 = -2;
    if rollback && !empty_reset { mark = opt_mut_mark(bs); snap = opt_snap_push(bs); }
    var has_defer = false;
    var stmt = first;
    while stmt >= 0 {
        let sk = nodes[stmt].kind;
        if sk == N_DEFER { has_defer = true; }
        else if sk < N_INTEGER || sk > N_NAME { opt_prove_bounds(p, o, bs, sink, stmt); }
        stmt = nodes[stmt].next;
    }
    if has_defer {
        stmt = first;
        while stmt >= 0 {
            if nodes[stmt].kind == N_DEFER { opt_prove_defer(p, o, bs, sink, nodes[stmt].right); }
            stmt = nodes[stmt].next;
        }
    }
    if empty_reset { bs.glen = 0; bs.nlen = 0; bs.alen = 0; bs.mlen = 0; bs.elen = 0; }
    else if rollback { opt_snap_pop_replay(bs, snap, mark); }
}

recursive fn opt_prove_bounds(p: Program&, o: const OptBoundsFacts&, bs: OptBoundState&, sink: OptBoundsSink&, start_node: i64) {
    if opt_bound_stopped(sink) { return; }
    let nodes = o.nodes;
    var node = start_node;
    loop {
    if node < 0 { return; }
    let n: const Node& = nodes[node];
    let kind = n.kind;
    if kind == N_NAME || ((OPT_BOUNDS_LEAF >> (kind as u64)) & 1) != 0 { return; }
    if kind == N_MEMBER || kind == N_EXPR_STMT || (kind == N_CAST && bs.checkfree < 0) || (kind == N_UNARY && n.integer != T_BITAND) {
        let left = n.left;
        if left < 0 { return; }
        let lk = nodes[left].kind;
        if lk >= N_INTEGER && lk <= N_NAME { return; }
        node = left; continue;
    }
    if kind == N_CAST {
        let left = n.left;
        if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
        opt_check_index_cast(p, o, bs, sink, node);
        return;
    }
    if kind == N_BINARY {
        let op = n.integer; let left = n.left; let right = n.right;
        if op != T_ANDAND && op != T_OROR {
            let need_div = (op == T_DIV || op == T_MOD) && (n.flags & F_BOUNDS_PROVEN) == 0;
            if !need_div {
                let l_rec = left >= 0 && (nodes[left].kind < N_INTEGER || nodes[left].kind > N_NAME);
                let r_rec = right >= 0 && (nodes[right].kind < N_INTEGER || nodes[right].kind > N_NAME);
                if !l_rec && !r_rec { return; }
                if l_rec && !r_rec { node = left; continue; }
                if !l_rec && r_rec { node = right; continue; }
                opt_prove_bounds(p, o, bs, sink, left);
                node = right; continue;
            }
            if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
            if right >= 0 { let rk = nodes[right].kind; if rk < N_INTEGER || rk > N_NAME { opt_prove_bounds(p, o, bs, sink, right); } }
            if left >= 0 && right >= 0 &&
               n.type_id >= 0 && o.types[n.type_id].kind == TY_INT && !opt_type_unsigned(p, n.type_id) &&
               nodes[right].kind == N_INTEGER && nodes[right].integer > 0 &&
               opt_is_nonneg(p, o, bs, left) {
                opt_bound_proven(p, sink, node);
            }
            return;
        }
        if left >= 0 && right >= 0 {
            let cany0 = bs.mut_any_gen;
            let lk = nodes[left].kind;
            if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); }
            let rn: const Node& = nodes[right];
            let rk = rn.kind;
            if rk >= N_INTEGER && rk <= N_NAME { return; }
            if rk == N_UNARY && rn.integer != T_BITAND && rn.left >= 0 && nodes[rn.left].kind >= N_INTEGER && nodes[rn.left].kind <= N_NAME { return; }
            if rk == N_BINARY && rn.integer != T_ANDAND && rn.integer != T_OROR && rn.left >= 0 && rn.right >= 0 {
                let rlk = nodes[rn.left].kind; let rrk = nodes[rn.right].kind;
                if rlk >= N_INTEGER && rlk <= N_NAME && rrk >= N_INTEGER && rrk <= N_NAME { return; }
            }
            let cond_mut = bs.mut_any_gen != cany0;
            let snap = opt_snap_push(bs);
            let rmark = opt_mut_mark(bs);
            opt_harvest_cond(p, o, bs, left, op == T_ANDAND, cond_mut);
            opt_prove_bounds(p, o, bs, sink, right);
            opt_snap_pop_replay(bs, snap, rmark);
        }
        return;
    }
    if kind == N_CALL {
        let first = n.first; let left = n.left; let sym = n.symbol;
        var arg = first; var receiver_mut_gen: i64 = bs.mut_any_gen; var first_done = false;
        while arg >= 0 {
            let ak = nodes[arg].kind;
            if ak < N_INTEGER || ak > N_NAME { opt_prove_bounds(p, o, bs, sink, arg); }
            if !first_done { receiver_mut_gen = bs.mut_any_gen; first_done = true; }
            arg = nodes[arg].next;
        }
        if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
        if bs.snap_depth == 0 && bs.glen == 0 && bs.nlen == 0 && bs.alen == 0 && bs.mlen == 0 && bs.elen == 0 {
            if sym < 0 || (o.symbols[sym].flags & S_BUILTIN) == 0 { bs.mut_any_gen++; return; }
            let bi = o.symbols[sym].index;
            if bi != 3 && bi != 24 && bi != 28 { bs.mut_any_gen++; return; }
        }
        opt_prove_call_post(p, o, bs, node, sym, first, bs.mut_any_gen == receiver_mut_gen);
        return;
    }
    if kind == N_RETURN {
        var child = n.first;
        while child >= 0 {
            let ck = nodes[child].kind; if ck < N_INTEGER || ck > N_NAME { opt_prove_bounds(p, o, bs, sink, child); }
            let following = nodes[child].next;
            // An earlier result can already be in the caller's variable.
            if following >= 0 && opt_may_contain_array(p, nodes[child].type_id) { opt_kill_mutable_arrays(bs); }
            child = following;
        }
        return;
    }
    if kind == N_BLOCK {
        if (n.flags & (F_EARLY | F_HAS_EXTRA)) == (F_EARLY | F_HAS_EXTRA) && (bs.checkfree >= 0 || p.has_checked_checkfree || p.saw_inline_checkfree) {
            let saved = bs.checkfree; let saved_body = bs.body; let parent = bs.inline_parent; let parent_body = bs.inline_parent_body;
            let origin = node_origin(p, node);
            if origin >= 0 && (validation_checkfree(p, origin) || saved >= 0) {
                bs.inline_parent = saved; bs.inline_parent_body = saved_body; bs.checkfree = origin; bs.body = node;
            }
            opt_prove_block(p, o, bs, sink, node);
            bs.checkfree = saved; bs.body = saved_body; bs.inline_parent = parent; bs.inline_parent_body = parent_body;
        } else { opt_prove_block(p, o, bs, sink, node); }
        return;
    }
    if kind == N_IF && n.left >= 0 { opt_prove_if(p, o, bs, sink, node); return; }
    if kind == N_VARIABLE { opt_prove_var(p, o, bs, sink, node); return; }
    if kind == N_ASSIGN { opt_prove_assign(p, o, bs, sink, node); return; }
    if kind == N_INDEX {
        let left = n.left; let right = n.right;
        if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
        if right >= 0 { let rk = nodes[right].kind; if rk < N_INTEGER || rk > N_NAME { opt_prove_bounds(p, o, bs, sink, right); } }
        opt_check_index(p, o, bs, sink, node);
        return;
    }
    if kind == N_UNARY {
        let left = n.left; let op = n.integer;
        if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
        if op == T_BITAND { let root = check_place_root(p, left); if root >= 0 { opt_kill_sym(bs, root); } }
        return;
    }
    if kind == N_FOR && n.left >= 0 { opt_prove_for(p, o, bs, sink, node); return; }
    if kind == N_WHILE && n.left >= 0 { opt_prove_while(p, o, bs, sink, node); return; }
    if kind == N_SLICE {
        opt_prove_bounds(p, o, bs, sink, n.left); opt_prove_bounds(p, o, bs, sink, n.right);
        opt_prove_bounds(p, o, bs, sink, n.third); opt_check_slice(p, o, bs, sink, node);
        return;
    }
    if kind == N_YIELD {
        if n.left >= 0 { opt_prove_bounds(p, o, bs, sink, n.left); }
        opt_kill_mutable_all(o, bs);
        return;
    }
    let first = n.first; let left = n.left; let right = n.right; let third = n.third;
    if kind == N_LOOP {
        let snap = opt_snap_push(bs);
        let lmark = opt_mut_mark(bs);
        if snap >= 0 { bs.scan_budget = 128; opt_invalidate_subtree(p, o, bs, right); }
        if right >= 0 { opt_prove_bounds(p, o, bs, sink, right); }
        opt_snap_pop_replay(bs, snap, lmark);
        return;
    }
    if kind == N_MATCH {
        if left >= 0 { let lk = nodes[left].kind; if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); } }
        let snap = opt_snap_push(bs);
        let mmark = opt_mut_mark(bs);
        var arm = first;
        while arm >= 0 {
            opt_snap_restore(bs, snap);
            if nodes[arm].third >= 0 { opt_prove_bounds(p, o, bs, sink, nodes[arm].third); }
            if nodes[arm].right >= 0 { opt_prove_bounds(p, o, bs, sink, nodes[arm].right); }
            arm = nodes[arm].next;
        }
        opt_snap_pop_replay(bs, snap, mmark);
        return;
    }
    if kind == N_MULTI_ASSIGN {
        var target = first;
        while target >= 0 { opt_invalidate_assign_target(p, o, bs, target); target = nodes[target].next; }
        target = first;
        while target >= 0 {
            if nodes[target].kind != N_NAME { opt_prove_bounds(p, o, bs, sink, target); }
            target = nodes[target].next;
        }
        var expr = right;
        while expr >= 0 { opt_prove_bounds(p, o, bs, sink, expr); expr = nodes[expr].next; }
        target = first;
        while target >= 0 { opt_invalidate_assign_target(p, o, bs, target); target = nodes[target].next; }
        return;
    }
    let builds = opt_builds_parts(kind);
    var again: i64 = -1; let amark = opt_mut_mark(bs);
    if builds {
        opt_invalidate_build_start(p, bs, node);
        // A default fill evaluates its element once for every slot.
        if kind == N_FILL && (n.flags & F_DEFAULT) != 0 {
            again = opt_snap_push(bs); bs.scan_budget = 128; opt_invalidate_subtree(p, o, bs, first);
        }
    }
    var child = first;
    while child >= 0 {
        let ck = nodes[child].kind;
        if ck < N_INTEGER || ck > N_NAME { opt_prove_bounds(p, o, bs, sink, child); }
        if builds { opt_invalidate_built_part(p, bs, node, child); }
        child = nodes[child].next;
    }
    if again >= 0 { opt_snap_pop_replay(bs, again, amark); }
    if left >= 0 && kind != N_RECORD && kind != N_VARIABLE {
        let lk = nodes[left].kind;
        if lk < N_INTEGER || lk > N_NAME { opt_prove_bounds(p, o, bs, sink, left); }
    }
    if right >= 0 {
        let rk = nodes[right].kind;
        if rk < N_INTEGER || rk > N_NAME { opt_prove_bounds(p, o, bs, sink, right); }
    }
    if third >= 0 {
        let tk = nodes[third].kind;
        if tk < N_INTEGER || tk > N_NAME { opt_prove_bounds(p, o, bs, sink, third); }
    }
    return;
    }
}

// The original body of an explicitly inline helper can be dead after
// rewriting; only the copies that will execute must keep their promise.
fn opt_remove_inlined_checkfree(p: Program&, count: i64) {
    var used: bool[>..] = []; used.resize(count, false);
    var inlined: bool[>..] = []; inlined.resize(count, false);
    for n, id in p.nodes {
        if n.symbol < 0 || n.symbol >= count { continue; }
        if n.kind == N_CALL || n.kind == N_NAME && n.type_id >= 0 || n.kind == N_ARM { used[n.symbol] = true; }
        if n.kind == N_BLOCK && node_origin(p, id) >= 0 && (n.flags & F_EARLY) != 0 { inlined[n.symbol] = true; }
    }
    for i in 0..count {
        let fn_node = p.symbols[i].node;
        if !inlined[i] || used[i] || fn_node < 0 || fn_node == p.entry || p.nodes[fn_node].kind != N_FUNCTION { continue; }
        let flags = p.nodes[fn_node].flags;
        if (flags & (F_EXPORT | F_THREAD)) == 0 {
            p.nodes[fn_node].flags &= ~F_REACHABLE;
        }
    }
}

// A negative task encodes a function that must satisfy checkfree.
fn opt_run_bounds(p: Program&, o: const OptBoundsFacts&, tasks: const i64[:],
                  results: OptBodyResult[:], proofs: i64[:], collect: bool) -> i64 {
    var optimizer_bound_guards: OptBoundGuard[>..] = [];
    var optimizer_bound_nonneg: i64[>..] = [];
    var optimizer_bound_aliases: OptLenAlias[>..] = [];
    var optimizer_bound_mins: OptLenMin[>..] = [];
    var optimizer_bound_eqs: OptLenEq[>..] = [];
    var optimizer_bound_snaps: OptBoundSnap[>..] = [];
    var optimizer_snap_guards: OptBoundGuard[>..] = [];
    var optimizer_snap_nonneg: i64[>..] = [];
    var optimizer_snap_aliases: OptLenAlias[>..] = [];
    var optimizer_snap_mins: OptLenMin[>..] = [];
    var optimizer_snap_eqs: OptLenEq[>..] = [];
    var optimizer_mut_syms: i64[>..] = [];
    var optimizer_mut_fields: i64[>..] = [];
    var bs = OptBoundState {
        guards: optimizer_bound_guards, nonneg: optimizer_bound_nonneg, aliases: optimizer_bound_aliases,
        mins: optimizer_bound_mins, eqs: optimizer_bound_eqs, snaps: optimizer_bound_snaps,
        snap_guards: optimizer_snap_guards, snap_nonneg: optimizer_snap_nonneg, snap_aliases: optimizer_snap_aliases,
        snap_mins: optimizer_snap_mins, snap_eqs: optimizer_snap_eqs,
        mut_syms: optimizer_mut_syms, mut_fields: optimizer_mut_fields,
    };
    var sink = OptBoundsSink { proofs: proofs, serial: !collect };
    var used = 0;
    var fallbacks = 0;
    for i in 0..tasks.len {
        if !collect && results.len > 0 {
            let result: const OptBodyResult& = results[i];
            if !result.needs_serial {
                for j in result.first..result.end { p.nodes[proofs[j]].flags |= F_BOUNDS_PROVEN; }
                continue;
            }
            fallbacks++;
        }
        let task = tasks[i];
        let function = if task < 0 { -task - 1 } else { task };
        bs.glen = 0; bs.nlen = 0; bs.alen = 0; bs.mlen = 0; bs.elen = 0;
        bs.snap_depth = 0; bs.unsaved_snaps = 0; bs.sglen = 0; bs.snlen = 0; bs.salen = 0; bs.smlen = 0; bs.selen = 0;
        bs.mut_slen = 0; bs.mut_flen = 0;
        bs.checkfree = if task < 0 { function } else { -1 };
        bs.body = p.nodes[function].right;
        bs.has_break = (o.function_states[function] & OPT_HAS_BREAK) != 0;
        sink.used = used; sink.needs_serial = false;
        opt_prove_bounds(p, o, bs, sink, bs.body);
        if collect {
            let end = sink.used; let retry = sink.needs_serial;
            results[i] = OptBodyResult { first: used, end: end, needs_serial: retry };
            if !retry { used = end; }
        }
    }
    return fallbacks;
}

fn opt_checkfree_reach(p: Program&, sym: i64, caller: i64, cf_prev: i32[>..]&, todo: i64[>..]&) {
    if sym < 0 || sym >= p.symbols.len || (p.symbols[sym].flags & (S_FUNCTION | S_BUILTIN)) != S_FUNCTION { return; }
    let callee = p.symbols[sym].node;
    if callee < 0 || callee >= cf_prev.len || (p.nodes[callee].flags & (F_EXTERN | F_THREAD)) != 0 { return; }
    if p.nodes[callee].right < 0 || cf_prev[callee] >= 0 { return; }
    cf_prev[callee] = caller as i32;
    todo.push(callee);
}

recursive fn opt_scan_checkfree_calls(p: Program&, node: i64, active_cf: i64, owner_fn: i64,
                                      cf_prev: i32[>..]&, has_inlined_cf: bool[>..]&, todo: i64[>..]&) {
    if node < 0 || node >= p.nodes.len { return; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_STRUCT ||
       kind == N_ENUM || kind == N_ALIAS || kind == N_IMPORT { return; }
    if kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        let origin = node_origin(p, node);
        if origin >= 0 && origin < cf_prev.len {
            let enters = validation_checkfree(p, origin);
            var inner_cf = active_cf;
            if enters {
                if owner_fn >= 0 && owner_fn < has_inlined_cf.len { has_inlined_cf[owner_fn] = true; }
                if cf_prev[origin] < 0 { cf_prev[origin] = origin; }
                inner_cf = origin;
            } else if active_cf >= 0 {
                if cf_prev[origin] < 0 { cf_prev[origin] = active_cf as i32; }
                inner_cf = origin;
            }
            var child = n.first;
            while child >= 0 {
                let is_arg = p.nodes[child].kind == N_VARIABLE && ((p.nodes[child].flags & F_INLINED_PARAM) != 0 || (node_origin(p, child) >= 0 && p.nodes[node_origin(p, child)].kind == N_PARAM));
                opt_scan_checkfree_calls(p, child, if is_arg { active_cf } else { inner_cf }, owner_fn, cf_prev, has_inlined_cf, todo);
                child = p.nodes[child].next;
            }
            return;
        }
    }
    if kind == N_CALL && active_cf >= 0 {
        opt_checkfree_reach(p, n.symbol, active_cf, cf_prev, todo);
        if (n.flags & F_DISPATCH) != 0 {
            var arm = n.third;
            while arm >= 0 {
                opt_checkfree_reach(p, p.nodes[arm].symbol, active_cf, cf_prev, todo);
                arm = p.nodes[arm].next;
            }
        }
    }
    var child = n.first;
    while child >= 0 {
        opt_scan_checkfree_calls(p, child, active_cf, owner_fn, cf_prev, has_inlined_cf, todo);
        child = p.nodes[child].next;
    }
    if n.left >= 0 { opt_scan_checkfree_calls(p, n.left, active_cf, owner_fn, cf_prev, has_inlined_cf, todo); }
    if n.right >= 0 { opt_scan_checkfree_calls(p, n.right, active_cf, owner_fn, cf_prev, has_inlined_cf, todo); }
    if kind != N_CALL && n.third >= 0 { opt_scan_checkfree_calls(p, n.third, active_cf, owner_fn, cf_prev, has_inlined_cf, todo); }
}

fn opt_prove_bounds_program(p: Program&, o: Optimizer&, count: i64) -> i64 {
    if o.facts.len < p.symbols.len { opt_grow_fill<OptFact>(o.facts, p.symbols.len, OptFact {}); }
    var cf_prev: i32[>..] = [];
    var has_inlined_cf: bool[>..] = [];
    if p.has_checked_checkfree {
        opt_grow_fill<i32>(cf_prev, p.nodes.len, -1);
        opt_grow_fill<bool>(has_inlined_cf, p.nodes.len, false);
        var todo: i64[>..] = [];
        for i in 0..count {
            let s: const Symbol& = p.symbols[i];
            if s.node < 0 || (s.flags & (S_FUNCTION | S_BUILTIN)) != S_FUNCTION { continue; }
            let flags = p.nodes[s.node].flags;
            if (flags & (F_CHECKED | F_REACHABLE)) == (F_CHECKED | F_REACHABLE) &&
               p.nodes[s.node].right >= 0 && validation_checkfree(p, s.node) {
                cf_prev[s.node] = s.node;
                todo.push(s.node);
            }
        }
        // Also discover calls from inlined checkfree copies inside non-checkfree functions and globals.
        for i in 0..count {
            let s: const Symbol& = p.symbols[i];
            if s.node < 0 { continue; }
            if (s.flags & S_GLOBAL) != 0 && s.component_owner < 0 {
                opt_scan_checkfree_calls(p, p.nodes[s.node].right, -1, -1, cf_prev, has_inlined_cf, todo);
            }
            if (s.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION &&
               (p.nodes[s.node].flags & (F_CHECKED | F_REACHABLE)) == (F_CHECKED | F_REACHABLE) &&
               cf_prev[s.node] < 0 && p.nodes[s.node].right >= 0 {
                opt_scan_checkfree_calls(p, p.nodes[s.node].right, -1, s.node, cf_prev, has_inlined_cf, todo);
            }
        }
        var qi = 0;
        while qi < todo.len {
            let cur = todo[qi]; qi += 1;
            opt_scan_checkfree_calls(p, p.nodes[cur].right, cur, cur, cf_prev, has_inlined_cf, todo);
        }
    }
    var tasks: i64[>..] = [];
    for i in 0..count {
        let s: const Symbol& = p.symbols[i];
        if s.node < 0 || (s.flags & (S_FUNCTION | S_BUILTIN)) != S_FUNCTION { continue; }
        let flags = p.nodes[s.node].flags;
        let checkfree = p.has_checked_checkfree && (flags & (F_CHECKED | F_REACHABLE)) == (F_CHECKED | F_REACHABLE) &&
                        s.node < cf_prev.len && cf_prev[s.node] >= 0;
        let inlined_cf = p.has_checked_checkfree && (flags & F_REACHABLE) != 0 && s.node < has_inlined_cf.len && has_inlined_cf[s.node];
        let optimize = p.optimization >= 2 && (flags & F_REACHABLE) != 0 &&
                       s.node < o.function_states.len && (o.function_states[s.node] & OPT_HAS_INDEX) != 0;
        if (checkfree || inlined_cf || optimize) && p.nodes[s.node].right >= 0 {
            tasks.push(if checkfree { -s.node - 1 } else { s.node });
        }
    }
    if tasks.len == 0 { return 0; }
    // Size-class queries can fill the checker's type cache. Precompute the
    // ones used by checkfree length stability before publishing the snapshot.
    var variable_elements: bool[>..] = [];
    variable_elements.resize(p.types.len, false);
    for ty in 0..p.types.len {
        if p.types[ty].kind == TY_ARRAY {
            variable_elements[ty] = check_size_class(p, p.types[ty].element, 0) > 0;
        }
    }
    let facts = OptBoundsFacts { facts: o.facts[..], function_states: o.function_states[..],
                                 variable_elements: variable_elements[..], checkfree_prev: cf_prev[..],
                                 nodes: p.nodes[..], symbols: p.symbols[..], types: p.types[..] };
    if p.jobs > 1 && tasks.len >= 64 && p.nodes.len >= 32768 { return opt_bounds_parallel(p, facts, tasks[..]); }
    var empty_results: OptBodyResult[0] = [];
    var empty_proofs: i64[0] = [];
    opt_run_bounds(p, facts, tasks[..], empty_results[..], empty_proofs[..], false);
    return 0;
}

// Small arrays of numbers that are only read and written at constant places
// become one variable per element. This runs once a function is otherwise
// optimized: inlining is what shows most of these arrays.
struct OptSplit { symbol: i64, node: i64, array: i64, count: i64, good: bool = true, listed: bool = false }
struct OptSplitUse { node: i64, item: i64 }
struct OptSplits { items: OptSplit[>..]&, uses: OptSplitUse[>..]&, callee: i64 = -1 }
fn opt_split_type(p: const Program&, id: i64) -> bool {
    if id < 13 { return false; }
    let t: const Type& = p.types[id];
    return t.kind == TY_ARRAY && t.array_kind == A_FIXED && t.count >= 2 && t.count <= OPT_SPLIT_MAX && (check_numeric(t.element) || t.element == TYPE_BOOL);
}
fn opt_may_split(p: Program&, node: i64) -> bool {
    let n: const Node& = p.nodes[node];
    if p.optimization < 2 || p.debug || n.right < 0 || !opt_split_type(p, n.type_id) || (n.flags & (F_REUSABLE | F_ROOT)) != 0 { return false; }
    let value: const Node& = p.nodes[n.right];
    if value.next >= 0 || value.type_id != n.type_id || value.third >= 0 || (value.flags & F_ARRAY_JOIN) != 0 { return false; }
    let count = p.types[n.type_id].count;
    if value.kind == N_FILL || value.kind == N_ARRAY && value.right >= 0 {
        return value.first >= 0 && opt_literal(p, value.first) && value.right >= 0 && p.nodes[value.right].kind == N_INTEGER && p.nodes[value.right].integer == count;
    }
    if value.kind != N_ARRAY { return false; }
    var seen = 0; var item = value.first;
    while item >= 0 {
        let ty = p.nodes[item].type_id;
        if !check_numeric(ty) && ty != TYPE_BOOL { return false; }
        seen++; item = p.nodes[item].next;
    }
    return seen == count;
}
fn opt_split_find(s: const OptSplits&, symbol: i64) -> i64 {
    if symbol < 0 { return -1; }
    for item, i in s.items { if item.symbol == symbol { return i; } }
    return -1;
}
// The symbol of a variable, or of a reference to all of it, or -1.
fn opt_split_name(p: const Program&, node: i64) -> i64 {
    var at = node; if p.nodes[at].kind == N_UNARY && p.nodes[at].integer == T_BITAND { at = p.nodes[at].left; }
    return if at >= 0 && p.nodes[at].kind == N_NAME { p.nodes[at].symbol } else { -1 };
}
fn opt_split_spoil(s: OptSplits&, item: i64) { if item >= 0 { s.items[s.items[item].array].good = false; } }
// Finds every use of the arrays and spoils those that need their address.
recursive fn opt_split_scan(p: const Program&, s: OptSplits&, node: i64, nested: bool) {
    if node < 0 { return; }
    let n: const Node& = p.nodes[node]; let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NULL { return; }
    if kind == N_NAME { opt_split_spoil(s, opt_split_find(s, n.symbol)); }
    else if kind == N_SELF { for i in s.items.len { s.items[i].good = false; } }
    else if kind == N_INDEX && !nested && n.left >= 0 {
        var base: i64 = n.left;
        if p.nodes[base].kind == N_UNARY && p.nodes[base].integer == T_MUL { base = p.nodes[base].left; }
        let item = if p.nodes[base].kind == N_NAME { opt_split_find(s, p.nodes[base].symbol) } else { -1 };
        if item >= 0 && n.right >= 0 && p.nodes[n.right].kind == N_INTEGER && p.nodes[n.right].integer >= 0 && p.nodes[n.right].integer < s.items[item].count &&
           (n.flags & (F_REFERENCE_CONTEXT | F_FROM_END)) == 0 && (check_numeric(n.type_id) || n.type_id == TYPE_BOOL) && node_coerced_type(p, node) < 13 {
            s.uses.push(OptSplitUse { node: node, item: item }); return;
        }
    }
    else if kind == N_UNARY && n.integer == T_BITAND { opt_split_spoil(s, opt_split_find(s, check_place_root(p, n.left))); }
    else if kind == N_VARIABLE && !nested && n.first < 0 && n.right >= 0 && n.symbol >= 0 && n.type_id >= 13 &&
            p.types[n.type_id].kind == TY_REF && p.nodes[n.right].next < 0 && (p.symbols[n.symbol].flags & (S_MUTABLE | S_CAPTURE)) == 0 {
        // Another name of the array, such as a parameter of an inlined function.
        let item = opt_split_find(s, opt_split_name(p, n.right));
        if item >= 0 {
            let array = s.items[item].array;
            if p.types[n.type_id].element == p.symbols[s.items[array].symbol].type_id {
                s.items.push(OptSplit { symbol: n.symbol, node: node, array: array, count: s.items[array].count, listed: true }); return;
            }
        }
    }
    let inner = nested || kind == N_FUNCTION || kind == N_FUNCTION_VALUE;
    if kind == N_BLOCK && !inner {
        var child = n.first;
        while child >= 0 {
            if p.nodes[child].kind == N_VARIABLE && p.nodes[child].next >= 0 {
                for i in s.items.len { if s.items[i].node == child { s.items[i].listed = true; } }
            }
            child = p.nodes[child].next;
        }
    }
    let passes = kind == N_CALL && n.symbol == s.callee && s.callee >= 0;
    var child = n.first;
    while child >= 0 {
        if !passes || opt_split_name(p, child) < 0 { opt_split_scan(p, s, child, inner); }
        child = p.nodes[child].next;
    }
    opt_split_scan(p, s, n.right, inner); opt_split_scan(p, s, n.left, inner); opt_split_scan(p, s, n.third, inner);
    if kind == N_VARIABLE && n.right >= 0 { child = p.nodes[n.right].next; }
    else if kind == N_BREAK && n.left >= 0 { child = p.nodes[n.left].next; }
    while child >= 0 { opt_split_scan(p, s, child, inner); child = p.nodes[child].next; }
    // The aux of these calls of builtins is an expression (opt_collect).
    if kind == N_CALL && n.aux >= 0 && (n.symbol < 0 || (p.symbols[n.symbol].flags & S_BUILTIN) != 0) { for i in s.items.len { s.items[i].good = false; } }
}
fn opt_split_add(p: const Program&, s: OptSplits&, node: i64) {
    let n: const Node& = p.nodes[node];
    if n.kind != N_VARIABLE || n.symbol < 0 || !opt_split_type(p, n.type_id) || (p.symbols[n.symbol].flags & S_CAPTURE) != 0 { return; }
    s.items.push(OptSplit { symbol: n.symbol, node: node, array: s.items.len, count: p.types[n.type_id].count });
}
fn opt_split_arrays(p: Program&, o: Optimizer&, function: i64, start: i64) {
    let end = o.arrays_len; o.arrays_len = start;
    if end == start { return; }
    let share = p.share;
    if (p.nodes[function].flags & F_CORO_RESUME_FN) != 0 || share != null && !opt_share_has_room(share) {
        if share != null && !opt_share_has_room(share) { share.full = true; }
        return;
    }
    var items: OptSplit[>..] = []; var uses: OptSplitUse[>..] = [];
    var s = OptSplits { items: items, uses: uses };
    for i in start..end { opt_split_add(p, s, o.arrays[i]); }
    if s.items.len == 0 { return; }
    let arrays = s.items.len;
    opt_split_scan(p, s, p.nodes[function].right, false);
    var parts: i64[>..] = [];
    for i in arrays {
        let node = s.items[i].node; let first = parts.len;
        for _ in s.items[i].count { parts.push(-1); }
        if !s.items[i].good || !s.items[i].listed { s.items[i].good = false; }
        else {
            let n = p.nodes[node]; let value = p.nodes[n.right]; let array: const Symbol = p.symbols[n.symbol];
            let element = p.types[n.type_id].element; let mutable = (array.flags & S_MUTABLE) != 0;
            var item: i64 = value.first; var last = -1;
            for k in s.items[i].count {
                var initial = item;
                if value.right >= 0 { if k > 0 { initial = opt_new_node(p, N_EMPTY, n.token); opt_replace(p, o, initial, item); } }
                else { item = p.nodes[item].next; }
                p.nodes[initial].next = -1;
                let part = opt_temporary(p, o, function, n.scope, n.token, element, initial);
                p.nodes[part].flags = n.flags & (F_CHECKED | F_VAR);
                let symbol: i64 = p.nodes[part].symbol;
                p.symbols[symbol].flags = array.flags & S_MUTABLE;
                if mutable { o.facts[symbol].flags = OPT_FACT_WRITTEN | OPT_FACT_DIRECT_WRITTEN; }
                parts[first + k] = symbol;
                // The first part takes the place of the array's declaration.
                if last < 0 { p.nodes[node] = p.nodes[part]; p.symbols[symbol].node = node as i32; last = node; }
                else { p.nodes[last].next = part as i32; last = part; }
            }
            p.nodes[last].next = n.next;
        }
        s.items[i].node = first;
    }
    for i in arrays..s.items.len {
        if !s.items[s.items[i].array].good { continue; }
        let node = s.items[i].node; let next = p.nodes[node].next;
        p.nodes[node] = Node { flags: F_CHECKED, kind: N_EMPTY, token: p.nodes[node].token, next: next, type_id: TYPE_VOID as i32 };
    }
    for use in s.uses {
        let node = use.node; let array = s.items[use.item].array;
        if !s.items[array].good { continue; }
        let old = p.nodes[node]; let symbol = parts[s.items[array].node + p.nodes[old.right].integer];
        p.nodes[node] = Node { flags: old.flags & (F_CHECKED | F_HAS_EXTRA), kind: N_NAME, token: old.token, next: old.next, type_id: old.type_id, symbol: symbol as i32, scope: old.scope };
        if (p.symbols[symbol].flags & S_MUTABLE) == 0 {
            let value: i64 = p.nodes[p.symbols[symbol].node].right;
            if opt_literal(p, value) { opt_replace(p, o, node, value, true); }
        }
    }
}
// Whether inlining a call leaves an array that is passed to it without a use
// that needs memory, neither in the function called nor around the call.
fn opt_splits_array(p: Program&, o: Optimizer&, node: i64, callee_node: i64, fi: i64) -> bool {
    if p.optimization < 2 || o.arrays_len == 0 || o.cold_depth > 0 || (o.fn_meta[fi] & (OPT_META_LOOP | OPT_META_SPECIAL)) != 0 { return false; }
    let call: const Node& = p.nodes[node];
    if call.symbol >= o.facts.len || o.facts[call.symbol].calls > 8 { return false; }
    // Other bodies may have been inlined into the function since its cost was taken.
    if opt_inline_cost(p, p.nodes[callee_node].right, OPT_INLINE_MAX + 1, false) > OPT_INLINE_MAX { return false; }
    var argument: i64 = call.first; var formal: i64 = p.nodes[callee_node].first;
    while argument >= 0 && formal >= 0 {
        let array = opt_split_name(p, argument);
        if array >= 0 && p.symbols[array].owner == o.current_function {
            let declared: i64 = p.symbols[array].node; let ty = p.nodes[formal].type_id;
            var known = false; for node in o.arrays[..o.arrays_len] { if node == declared { known = true; } }
            if known && ty >= 13 && p.types[ty].kind == TY_REF && p.types[ty].element == p.symbols[array].type_id {
                var outer: OptSplit[>..] = []; var inner: OptSplit[>..] = []; var uses: OptSplitUse[>..] = [];
                var outside = OptSplits { items: outer, uses: uses, callee: call.symbol };
                opt_split_add(p, outside, declared);
                var inside = OptSplits { items: inner, uses: uses };
                inside.items.push(OptSplit { symbol: p.nodes[formal].symbol, node: -1, array: 0, count: p.types[p.types[ty].element].count });
                if outside.items.len == 1 {
                    opt_split_scan(p, outside, p.nodes[o.current_function].right, false);
                    if outside.items[0].good && outside.items[0].listed {
                        let outside_uses = uses.len;
                        opt_split_scan(p, inside, p.nodes[callee_node].right, false);
                        if inside.items[0].good && inside.uses.len > outside_uses { return true; }
                    }
                }
            }
        }
        argument = p.nodes[argument].next; formal = p.nodes[formal].next;
    }
    return false;
}
recursive fn opt_function(p: Program&, o: Optimizer&, node: i64) {
    if node < 0 { return; }
    if (o.function_states[node] & (OPT_ACTIVE | OPT_DONE)) != 0 { return; }
    o.function_states[node] |= OPT_ACTIVE;
    var done_bits: u8 = OPT_DONE;
    let body = p.nodes[node].right;
    if body >= 0 {
        let saved = o.current_function; let saved_slot = o.next_slot; let saved_index = o.has_index; let saved_break = o.has_break;
        let saved_loop = o.loop_depth; let saved_cold = o.cold_depth;
        o.current_function = node; o.next_slot = 0; o.has_index = false; o.has_break = false;
        o.loop_depth = 0; o.cold_depth = 0;
        let fsym = p.nodes[node].symbol as i64;
        if fsym >= 0 && fsym < o.fn_to_idx.len {
            let fi = o.fn_to_idx[fsym] as i64;
            if fi >= 0 && fi < o.first_free_slots.len { o.next_slot = o.first_free_slots[fi]; }
        }
        let arrays = o.arrays_len;
        opt_node(p, o, body, 0); opt_split_arrays(p, o, node, arrays); opt_tail_function(p, o, node);
        if o.has_index { done_bits |= OPT_HAS_INDEX; }
        if o.has_break { done_bits |= OPT_HAS_BREAK; }
        o.current_function = saved; o.next_slot = saved_slot; o.has_index = saved_index; o.has_break = saved_break;
        o.loop_depth = saved_loop; o.cold_depth = saved_cold;
    }
    if o.inline_calls { opt_finish_function(p, o, node); }
    o.function_states[node] = (o.function_states[node] & ~OPT_ACTIVE) | done_bits;
}
struct OptBodyCtx { program: Program&, facts: OptBoundsFacts, functions: const i64[:] }
struct OptBodyOut { functions: OptBodyResult[:], proofs: i64[:] }

fn gp_grow_opt_body_results(arr: OptBodyResult[>..]&, new_len: i64) {
    opt_grow_fill<OptBodyResult>(arr, new_len, OptBodyResult {});
}
fn gp_grow_opt_proofs(arr: i64[>..]&, new_len: i64) {
    opt_grow_fill<i64>(arr, new_len, 0);
}

fn gp_opt_body_range(ctx: const OptBodyCtx&, out: OptBodyOut[:], begin: i64, end: i64) {
    let facts = ctx.facts;
    let tasks = ctx.functions;
    let program: Program& = ctx.program;
    for bucket in begin..end {
        let first = bucket * tasks.len / out.len;
        let stop = (bucket + 1) * tasks.len / out.len;
        opt_run_bounds(program, facts, tasks[first..stop], out[bucket].functions, out[bucket].proofs, true);
    }
}
fn gp_opt_body_dispatch(jobs: i64, ctx: const OptBodyCtx&, out: OptBodyOut[:]) -> bool {
    gp_opt_body_range(ctx, out, 0, out.len);
    return true;
}

fn opt_bounds_parallel(p: Program&, facts: const OptBoundsFacts&, tasks: const i64[:]) -> i64 {
    let buckets = min(tasks.len, p.jobs * 8);
    let capacity = min(4096, max(128, (tasks.len + buckets - 1) / buckets * 32));
    var proofs: i64[>..] = [];
    var records: OptBodyResult[>..] = [];
    var results: OptBodyOut[>..] = [];
    gp_grow_opt_proofs(proofs, buckets * capacity);
    gp_grow_opt_body_results(records, tasks.len);
    results.resize(buckets, OptBodyOut { functions: records[..0], proofs: proofs[..0] });
    for b in 0..buckets {
        results[b].functions = records[b * tasks.len / buckets..(b + 1) * tasks.len / buckets];
        results[b].proofs = proofs[b * capacity..(b + 1) * capacity];
    }
    let ctx = OptBodyCtx { program: p, facts: facts, functions: tasks };
    let dispatched = gp_opt_body_dispatch(p.jobs, ctx, results[..]);
    var fallbacks = 0;
    for b in 0..buckets {
        let first = b * tasks.len / buckets; let stop = (b + 1) * tasks.len / buckets;
        if !dispatched {
            for i in 0..results[b].functions.len { results[b].functions[i].needs_serial = true; }
        }
        fallbacks += opt_run_bounds(p, facts, tasks[first..stop], results[b].functions, results[b].proofs, false);
    }
    return fallbacks;
}

struct OptSpmdCtx {
    program: Program&, base: Optimizer&, reachable: const i64[:], units: const OptUnits&,
    // Where each unit's inlined blocks go, in the units' order: first their number, then their end.
    block_ends: i64[:], blocks: i64[>..]&,
    nodes: ShareCursor, symbols: ShareCursor, extras: ShareCursor, sites: i32[>..]&,
}
struct OptSpmdOut { nodes: i64 = 0, symbols: i64 = 0, extras: i64 = 0, full: bool = false }
fn gp_grow_opt_facts(arr: OptFact[>..]&, new_len: i64) { opt_grow_fill<OptFact>(arr, new_len, OptFact {}); }

fn gp_opt_spmd_range(ctx: const OptSpmdCtx&, out: OptSpmdOut[:], worker_id: i64, worker_count: i64) {
    let units = ctx.units;
    var share = TableShare { worker: worker_id, workers: out.len, nodes: ctx.nodes, symbols: ctx.symbols, extras: ctx.extras,
                             sites: ctx.sites, states: ctx.base.function_states };
    var p: Program = ctx.program; p.share .= share;
    var o: Optimizer = ctx.base;
    var maps: OptMap[>..] = []; var node_maps: OptNodeMap[>..] = []; var seen: u32[>..] = [];
    var proof_old: i64[>..] = []; var proof_new: i64[>..] = []; var blocks: i64[>..] = [];
    var sym_remap: i32[>..] = []; var captures: i64[>..] = []; var memo: u8[>..] = []; var arrays: i64[>..] = [];
    var templates: OptTmpl[>..] = []; var tmpl_nodes: Node[>..] = []; var tmpl_relocs: u32[>..] = [];
    var tmpl_fix: OptTmplFix[>..] = []; var tmpl_nfx: u32[>..] = []; var tmpl_extras: NodeExtra[>..] = []; var tmpl_smap: i32[>..] = [];
    memo.resize(ctx.reachable.len, 0); tmpl_smap.resize(32, -1);
    // The lists are new, so what the first thread left in its own ones doesn't count here.
    o.arrays_len = 0; o.maps_len = 0; o.node_maps_len = 0; o.node_maps_base = 0; o.proof_len = 0; o.pending_captures_len = 0;
    o.maps .= maps; o.node_maps .= node_maps; o.dependency_seen .= seen; o.proof_old .= proof_old; o.proof_new .= proof_new;
    o.inlined_blocks .= blocks; o.arrays .= arrays; o.sym_remap .= sym_remap; o.pending_captures .= captures; o.fn_memo .= memo;
    o.fn_tmpl .= templates; o.tmpl_nodes .= tmpl_nodes; o.tmpl_relocs .= tmpl_relocs; o.tmpl_fix .= tmpl_fix;
    o.tmpl_nfx .= tmpl_nfx; o.tmpl_extras .= tmpl_extras; o.tmpl_smap .= tmpl_smap;
    var mine: i32[>..] = [];
    for level in 0..units.level_first.len - 1 {
        let first = units.level_first[level] as i64; let count = units.level_first[level + 1] - first;
        var serial = 0;
        loop {
            var at = serial;
            if worker_count > 1 { at = gp_spmd_claim(count); }
            else if serial == count { at = -1; }
            if at < 0 { break; }
            serial++; at += first;
            let before = blocks.len;
            opt_run_unit(p, o, ctx.reachable, units, units.order[at]);
            ctx.block_ends[at] = blocks.len - before;
            if blocks.len > before { mine.push(at as i32); }
        }
        gp_barrier();
    }
    share_blank_nodes(p, share, share.nodes.at, share.nodes.stop);
    while share.symbols.at < share.symbols.stop { add_symbol(p, Symbol {}); }
    while share.extras.at < share.extras.stop { add_extra(p, NodeExtra {}); }
    out[worker_id] = OptSpmdOut { nodes: share.nodes.blocks, symbols: share.symbols.blocks, extras: share.extras.blocks, full: share.full };
    if worker_id == 0 {
        var total = 0;
        for i in 0..ctx.block_ends.len { total += ctx.block_ends[i]; ctx.block_ends[i] = total; }
        gp_grow_opt_proofs(ctx.blocks, total);
    }
    gp_barrier();
    var from = 0;
    for at in mine {
        let first = if at == 0 { 0 } else { ctx.block_ends[at - 1] };
        for slot in first..ctx.block_ends[at] { ctx.blocks[slot] = blocks[from]; from++; }
    }
}
fn gp_opt_spmd_dispatch(jobs: i64, ctx: const OptSpmdCtx&, out: OptSpmdOut[:]) -> bool {
    gp_opt_spmd_range(ctx, out, 0, 1);
    return true;
}
fn opt_share_end(c: const ShareCursor&, blocks: i64, workers: i64) -> i64 { return c.start + blocks * workers * c.size; }

// Optimize the units on several threads. The numbers of new nodes and symbols
// then depend on the timing, but their order within a function doesn't, and
// nothing that is generated depends on more than that.
fn opt_run_units_shared(p: Program&, o: Optimizer&, reachable: const i64[:], units: const OptUnits&) -> bool {
    let workers = min(p.jobs, 8);
    let nodes = p.nodes.len; let symbols = p.symbols.len; let extras = p.node_extras.len;
    let margin = 8 * workers;
    let ctx_nodes = ShareCursor { start: nodes, limit: nodes * 3 + margin * SHARE_NODES, size: SHARE_NODES };
    let ctx_symbols = ShareCursor { start: symbols, limit: symbols + nodes / 2 + margin * SHARE_SYMBOLS, size: SHARE_SYMBOLS };
    let ctx_extras = ShareCursor { start: extras, limit: extras + nodes / 2 + margin * SHARE_EXTRAS, size: SHARE_EXTRAS };
    var sites: i32[>..] = []; var block_ends: i64[>..] = []; block_ends.resize(units.order.len, 0);
    var out: OptSpmdOut[>..] = []; out.resize(workers, OptSpmdOut {});
    opt_grow_fill<i32>(p.node_extra_direct, nodes, 0);
    gp_grow_nodes(p.nodes, ctx_nodes.limit); gp_grow_opt_slots(p.node_extra_direct, ctx_nodes.limit);
    gp_grow_opt_i32(sites, ctx_nodes.limit); gp_grow_opt_u8(o.function_states, ctx_nodes.limit);
    gp_grow_opt_symbols(p.symbols, ctx_symbols.limit); gp_grow_opt_facts(o.facts, ctx_symbols.limit);
    gp_grow_opt_extras(p.node_extras, ctx_extras.limit);
    let ctx = OptSpmdCtx { program: p, base: o, reachable: reachable, units: units, block_ends: block_ends[..], blocks: o.inlined_blocks,
                           nodes: ctx_nodes, symbols: ctx_symbols, extras: ctx_extras, sites: sites };
    gp_opt_spmd_dispatch(workers, ctx, out[..]);
    var most = OptSpmdOut {};
    for w in out {
        most.nodes = max(most.nodes, w.nodes); most.symbols = max(most.symbols, w.symbols); most.extras = max(most.extras, w.extras);
        if w.full { p.emission_needs_proof = true; }
    }
    for w, worker in out {
        for round in w.nodes..most.nodes {
            let first = nodes + (round * workers + worker) * SHARE_NODES;
            for id in first..first + SHARE_NODES { p.nodes[id] = Node {}; p.node_extra_direct[id] = 0; sites[id] = 0; o.function_states[id] = 0; }
        }
        for round in w.symbols..most.symbols {
            let first = symbols + (round * workers + worker) * SHARE_SYMBOLS;
            for id in first..first + SHARE_SYMBOLS { p.symbols[id] = Symbol {}; o.facts[id] = OptFact {}; }
        }
        for round in w.extras..most.extras {
            let first = extras + (round * workers + worker) * SHARE_EXTRAS;
            for id in first..first + SHARE_EXTRAS { p.node_extras[id] = NodeExtra {}; }
        }
    }
    let node_stop = opt_share_end(ctx_nodes, most.nodes, workers); let symbol_stop = opt_share_end(ctx_symbols, most.symbols, workers);
    for id in nodes..node_stop { if sites[id] != 0 { opt_note_sites(p, id, id + 1, sites[id] - 1); } }
    p.nodes.resize(node_stop); p.node_extra_direct.resize(node_stop); o.function_states.resize(node_stop);
    p.symbols.resize(symbol_stop); o.facts.resize(symbol_stop);
    p.node_extras.resize(opt_share_end(ctx_extras, most.extras, workers));
    return true;
}

fn optimize_program(p: Program&) {
    if p.diagnostics.len > 0 { return; }
    var optimizer_facts: OptFact[>..] = []; opt_grow_fill<OptFact>(optimizer_facts, p.symbols.len, OptFact {});
    var function_states: u8[>..] = []; opt_grow_fill<u8>(function_states, p.nodes.len, 0);
    var optimizer_maps: OptMap[>..] = []; var optimizer_node_maps: OptNodeMap[>..] = [];
    var optimizer_dependencies: u32[>..] = []; var optimizer_proof_old: i64[>..] = []; var optimizer_proof_new: i64[>..] = [];
    var optimizer_inlined_blocks: i64[>..] = []; var optimizer_arrays: i64[>..] = [];
    // Each function is optimized once. Inlining and tail calls allocate their
    // temporaries from next_slot while that function is active.
    let inline_calls = p.optimization > 0 || p.saw_inline_checkfree || p.has_checked_checkfree;
    let count = p.symbols.len;
    var reachable: i64[>..] = [];
    var globals: i64[>..] = [];
    var in_order = count; if p.function_order.len > 0 { in_order = p.function_order[0]; }
    for at in 0..in_order + max(0, p.function_order.len - 2) {
        var i = at;
        if at >= in_order { let made = p.function_order[at - in_order + 2]; if (made & 3) >= ORDER_ENTERED { continue; } i = made >> 2; }
        let s: const Symbol& = p.symbols[i]; if s.node < 0 { continue; }
        if (s.flags & S_GLOBAL) != 0 && s.component_owner < 0 { globals.push(s.node); }
        if (s.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && (p.nodes[s.node].flags & F_REACHABLE) != 0 {
            reachable.push(s.node);
        }
    }
    var fn_to_idx: i32[>..] = []; var sym_owner_idx: i32[>..] = [];
    var edge_first: i32[>..] = []; var edge_count: i32[>..] = []; var fn_flags: u8[>..] = [];
    var ext_owner: u8[>..] = [];
    var slots: i64[>..] = []; var extra_slot_syms: i64[>..] = []; var fn_count = reachable.len;
    let track_deps = inline_calls && reachable.len > 0;
    if inline_calls {
        opt_grow_fill<i32>(fn_to_idx, p.symbols.len, -1);
        for i in 0..reachable.len {
            let fsym = p.nodes[reachable[i]].symbol as i64;
            if fsym >= 0 && fsym < fn_to_idx.len { fn_to_idx[fsym] = i as i32; }
        }
        slots.resize(fn_count, 0);
        if track_deps {
            edge_first.resize(reachable.len, 0); edge_count.resize(reachable.len, 0);
            fn_flags.resize(reachable.len, 0); ext_owner.resize(reachable.len, 0);
        }
        var max_ext_sym: i64 = -1;
        for s_id in 0..count {
            let symbol: const Symbol& = p.symbols[s_id];
            if symbol.owner < 0 { continue; }
            let osym = p.nodes[symbol.owner].symbol as i64;
            let fi = if osym >= 0 && osym < fn_to_idx.len { fn_to_idx[osym] as i64 } else { -1 };
            if fi >= 0 {
                if track_deps && (symbol.flags & (S_CAPTURE | S_FUNCTION | S_TYPE)) != 0 {
                    if s_id > max_ext_sym { max_ext_sym = s_id; }
                    if (symbol.flags & S_CAPTURE) != 0 { ext_owner[fi] = 1; }
                }
                if symbol.slot >= slots[fi] { slots[fi] = symbol.slot + 1; }
            } else if symbol.slot >= 0 { extra_slot_syms.push(s_id); }
        }
        if track_deps && max_ext_sym >= 0 {
            opt_grow_fill<i32>(sym_owner_idx, max_ext_sym + 1, -1);
            for s_id in 0..max_ext_sym + 1 {
                let symbol: const Symbol& = p.symbols[s_id];
                if symbol.owner >= 0 && (symbol.flags & (S_CAPTURE | S_FUNCTION | S_TYPE)) != 0 {
                    let osym = p.nodes[symbol.owner].symbol as i64;
                    let fi = if osym >= 0 && osym < fn_to_idx.len { fn_to_idx[osym] as i64 } else { -1 };
                    if fi >= 0 { sym_owner_idx[s_id] = fi as i32; }
                }
            }
        }
    }
    var type_region: u8[>..] = [];
    if track_deps {
        type_region.resize(p.types.len, 0);
        for tid in 13..p.types.len { opt_type_has_region_buf(p, type_region, tid); }
    }
    var dep_edges_vec: i32[>..] = [];
    {
        var empty_entries: OptFactDelta[0] = []; var empty_slots: i32[0] = [];
        var empty_i32: i32[0] = [];
        var collector = OptCollector { track_bounds: p.optimization > 0 || p.has_checked_checkfree, count_calls: p.optimization > 0, track_deps: false,
                                       facts: optimizer_facts[..], nodes: p.nodes[..], symbols: p.symbols[..], entries: empty_entries[..], slots: empty_slots[..],
                                       fn_to_idx: fn_to_idx[..], sym_owner_idx: sym_owner_idx[..], type_region: type_region[..], dep_edges: empty_i32[..], dep_edges_vec: dep_edges_vec };
        // Collection only ORs flags and adds counts, so globals can be
        // collected first without changing the facts used by optimization.
        for node in globals { opt_collect(p, collector, node); }
        collector.track_deps = track_deps;
        if p.jobs > 1 && reachable.len >= 64 && p.nodes.len >= 32768 { opt_collect_parallel(p, collector, reachable[..], edge_first, edge_count, fn_flags); }
        else { opt_collect_fn_range(p, collector, reachable[..], 0, reachable.len, edge_first[..], edge_count[..], fn_flags[..], 0); }
    }
    for s_id in extra_slot_syms {
        let symbol: const Symbol& = p.symbols[s_id];
        let osym = p.nodes[symbol.owner].symbol as i64;
        if osym < 0 { continue; }
        if osym >= fn_to_idx.len { opt_grow_fill<i32>(fn_to_idx, osym + 1024, -1); }
        var fi = fn_to_idx[osym] as i64;
        if fi < 0 { fi = fn_count; fn_count += 1; fn_to_idx[osym] = fi as i32; slots.push(0); }
        if symbol.slot >= slots[fi] { slots[fi] = symbol.slot + 1; }
    }
    var fn_meta: u8[>..] = []; var fn_memo: u8[>..] = []; var fn_region: u8[>..] = [];
    var fn_unit: i32[>..] = []; var fn_level: i32[>..] = []; var fn_outer_recursion: u8[>..] = [];
    var fn_inline_cost: i16[>..] = []; var fn_nodes: i32[>..] = [];
    if track_deps {
        fn_region.resize(reachable.len, 0); fn_meta.resize(reachable.len, 0); fn_memo.resize(reachable.len, 0);
        fn_unit.resize(reachable.len, 0); fn_level.resize(reachable.len, 0); fn_outer_recursion.resize(reachable.len, 0);
        fn_inline_cost.resize(reachable.len, 0); fn_nodes.resize(reachable.len, 0);
        for i in 0..reachable.len { fn_region[i] = if (fn_flags[i] & OPT_PRE_HAS_REGION) != 0 { 2 } else { 1 }; }
    }
    var sym_remap: i32[>..] = []; var pending_captures: i64[>..] = [];
    var fn_tmpl: OptTmpl[>..] = []; var tmpl_nodes: Node[>..] = []; var tmpl_relocs: u32[>..] = []; var tmpl_fix: OptTmplFix[>..] = []; var tmpl_nfx: u32[>..] = []; var tmpl_extras: NodeExtra[>..] = [];
    var tmpl_smap: i32[>..] = []; tmpl_smap.resize(32, -1);
    var o = Optimizer {
        first_free_slots: slots[..], inline_calls: inline_calls,
        track_bounds: p.optimization > 0 || p.has_checked_checkfree,
        facts: optimizer_facts, function_states: function_states, fn_inline_cost: fn_inline_cost, maps: optimizer_maps,
        node_maps: optimizer_node_maps, dependency_seen: optimizer_dependencies, proof_old: optimizer_proof_old,
        proof_new: optimizer_proof_new, inlined_blocks: optimizer_inlined_blocks, arrays: optimizer_arrays,
        fn_to_idx: fn_to_idx, fn_unit: fn_unit, fn_level: fn_level, fn_outer_recursion: fn_outer_recursion,
        fn_meta: fn_meta, fn_memo: fn_memo, fn_nodes: fn_nodes, fn_region: fn_region, type_region: type_region, sym_remap: sym_remap, pending_captures: pending_captures,
        fn_tmpl: fn_tmpl, tmpl_nodes: tmpl_nodes, tmpl_relocs: tmpl_relocs, tmpl_fix: tmpl_fix, tmpl_nfx: tmpl_nfx, tmpl_extras: tmpl_extras, tmpl_smap: tmpl_smap,
        fn_count: reachable.len,
    };
    if track_deps {
        opt_precompute_inline_deps(p, o, reachable[..], dep_edges_vec[..], edge_first[..], edge_count[..], fn_flags[..], ext_owner);
    }
    let record_ws = watch_active && p.optimization == 0 && !inline_calls && !o.track_bounds;
    if record_ws {
        opt_ws_clear();
        opt_ws_recording = true;
        opt_ws_can_flip = true;
    }
    for node in globals { opt_node(p, o, node, 0); }
    if track_deps {
        var units = OptUnits {};
        opt_plan_units(p, o, reachable[..], dep_edges_vec[..], edge_first[..], edge_count[..], units);
        if !(p.optimize_shared && p.jobs > 1 && p.nodes.len >= 32768 && p.inline_sites.len == 0 &&
             opt_run_units_shared(p, o, reachable[..], units)) {
            for unit in units.order { opt_run_unit(p, o, reachable[..], units, unit); }
        }
    } else { for node in reachable { opt_function(p, o, node); } }
    if record_ws {
        opt_ws_recording = false;
        opt_ws_valid = true;
        opt_ws_is_pre = false;
        opt_ws_decls = count;
        opt_ws_facts.append(o.facts);
        opt_ws_glob_is_lit.resize(count, false);
        for gnode in globals {
            let gn: const Node& = p.nodes[gnode];
            if gn.kind == N_VARIABLE && gn.symbol >= 0 && gn.symbol < count && gn.first < 0 && opt_literal(p, gn.right) {
                opt_ws_glob_is_lit[gn.symbol] = true;
            }
        }
        opt_ws_post.resize(opt_ws_ids.len, Node {});
        for i in 0..opt_ws_ids.len { opt_ws_post[i] = p.nodes[opt_ws_ids[i]]; }
        opt_ws_extra_post.resize(opt_ws_extra_ids.len, NodeExtra {});
        for j in 0..opt_ws_extra_ids.len { opt_ws_extra_post[j] = node_extra_get(p, opt_ws_extra_ids[j]); }
    }
    if p.emission_needs_proof && p.optimize_shared { return; }
    if p.has_checked_checkfree && inline_calls { opt_remove_inlined_checkfree(p, count); }
    if p.optimization >= 2 || p.has_checked_checkfree { opt_prove_bounds_program(p, o, count); }
    life_refresh_named_results_for(p, o.inlined_blocks[..]);
}

fn opt_ws_collect_tree_sparse(p: Program&, root: i64, entries: OptFactDelta[>..]&, used: i64&) -> bool {
    entries.resize(1024, OptFactDelta {});
    var slots: i32[>..] = []; slots.resize(2048, -1);
    var empty_facts: OptFact[0] = [];
    var empty_i32: i32[0] = [];
    var empty_u8: u8[0] = [];
    var dep_vec: i32[>..] = [];
    var c = OptCollector { track_bounds: false, count_calls: false, track_deps: false,
                           facts: empty_facts[..], nodes: p.nodes[..], symbols: p.symbols[..],
                           entries: entries[..], slots: slots[..],
                           fn_to_idx: empty_i32[..], sym_owner_idx: empty_i32[..], type_region: empty_u8[..], dep_edges: empty_i32[..], dep_edges_vec: dep_vec };
    opt_collect(p, c, root);
    if c.overflow { return false; }
    used = c.used;
    return true;
}

fn opt_ws_try_single_fn(p: Program&, fn_node: i64, old_body: i64, new_body: i64, w0_nodes: i64, w0_syms: i64) -> bool {
    if !opt_ws_valid || p.optimization != 0 || p.saw_inline_checkfree || p.has_checked_checkfree { return false; }
    var old_entries: OptFactDelta[>..] = []; var old_used: i64 = 0;
    if !opt_ws_collect_tree_sparse(p, old_body, old_entries, old_used) { return false; }
    // Also collect any nested reachable functions in old_body (if any existed, guard conservatively).
    var new_entries: OptFactDelta[>..] = []; var new_used: i64 = 0;
    if !opt_ws_collect_tree_sparse(p, new_body, new_entries, new_used) { return false; }
    // Collect any nested functions newly created inside [w0_nodes..p.nodes.len).
    var nested_fns: i64[>..] = [];
    for nid in w0_nodes..p.nodes.len {
        let nn: const Node& = p.nodes[nid];
        if (nn.kind == N_FUNCTION || nn.kind == N_FUNCTION_VALUE) && (nn.flags & F_REACHABLE) != 0 && nn.right >= 0 {
            nested_fns.push(nid);
            var ne: OptFactDelta[>..] = []; var nu: i64 = 0;
            if !opt_ws_collect_tree_sparse(p, nn.right, ne, nu) { return false; }
            for i in 0..nu {
                if new_used >= new_entries.len { return false; }
                new_entries[new_used] = ne[i]; new_used += 1;
            }
        }
    }
    let mask = OPT_FACT_WRITTEN | OPT_FACT_ADDRESSED;
    for i in 0..new_used {
        let e = new_entries[i];
        if (e.flags & mask) != 0 && e.symbol >= 0 && e.symbol < opt_ws_decls && opt_ws_glob_is_lit[e.symbol] {
            if (opt_ws_facts[e.symbol].flags & mask) == 0 { return false; }
        }
    }
    for i in 0..old_used {
        let e = old_entries[i];
        if (e.flags & mask) != 0 && e.symbol >= 0 && e.symbol < opt_ws_decls && opt_ws_glob_is_lit[e.symbol] {
            var still = false;
            for j in 0..new_used {
                if new_entries[j].symbol == e.symbol && (new_entries[j].flags & mask) != 0 { still = true; break; }
            }
            if !still { return false; }
        }
    }
    // Prepare opt_ws_facts for the newly created local symbols [w0_syms..p.symbols.len).
    if opt_ws_facts.len > w0_syms { opt_ws_facts.resize(w0_syms, OptFact {}); }
    opt_ws_facts.resize(p.symbols.len, OptFact {});
    for i in 0..new_used {
        let e = new_entries[i];
        if e.symbol >= w0_syms && e.symbol < opt_ws_facts.len {
            opt_ws_facts[e.symbol].flags |= e.flags;
        }
    }
    var empty_slots: i64[0] = [];
    var empty_states: u8[>..] = [];
    var empty_cost: i16[>..] = [];
    var empty_maps: OptMap[>..] = []; var empty_nmaps: OptNodeMap[>..] = [];
    var empty_deps: u32[>..] = []; var empty_po: i64[>..] = []; var empty_pn: i64[>..] = [];
    var empty_inl: i64[>..] = []; var empty_arrays: i64[>..] = [];
    var empty_f2i: i32[>..] = []; var empty_unit: i32[>..] = []; var empty_level: i32[>..] = [];
    var empty_u1: u8[>..] = []; var empty_u2: u8[>..] = []; var empty_fm: u8[>..] = []; var empty_fr: u8[>..] = []; var empty_tr_r: u8[>..] = [];
    var empty_sr: i32[>..] = []; var empty_pc: i64[>..] = [];
    var empty_ft: OptTmpl[>..] = []; var empty_tn: Node[>..] = []; var empty_tr: u32[>..] = []; var empty_tf: OptTmplFix[>..] = []; var empty_tnf: u32[>..] = []; var empty_te: NodeExtra[>..] = []; var empty_tsm: i32[>..] = [];
    var o = Optimizer {
        first_free_slots: empty_slots[..], inline_calls: false, track_bounds: false,
        facts: opt_ws_facts, function_states: empty_states, fn_inline_cost: empty_cost, maps: empty_maps,
        node_maps: empty_nmaps, dependency_seen: empty_deps, proof_old: empty_po, proof_new: empty_pn,
        inlined_blocks: empty_inl, arrays: empty_arrays, fn_to_idx: empty_f2i, fn_unit: empty_unit, fn_level: empty_level, fn_outer_recursion: empty_u1,
        fn_meta: empty_fm, fn_memo: empty_u2, fn_nodes: empty_level, fn_region: empty_fr, type_region: empty_tr_r, sym_remap: empty_sr, pending_captures: empty_pc,
        fn_tmpl: empty_ft, tmpl_nodes: empty_tn, tmpl_relocs: empty_tr, tmpl_fix: empty_tf, tmpl_nfx: empty_tnf, tmpl_extras: empty_te, tmpl_smap: empty_tsm,
    };
    let rec_start = opt_ws_ids.len;
    let extra_start = opt_ws_extra_ids.len;
    opt_ws_recording = true;
    o.current_function = fn_node;
    opt_node(p, o, new_body, 0);
    for nf in nested_fns {
        o.current_function = nf;
        opt_node(p, o, p.nodes[nf].right, 0);
    }
    opt_ws_recording = false;
    opt_ws_post.resize(opt_ws_ids.len, Node {});
    for i in rec_start..opt_ws_ids.len { opt_ws_post[i] = p.nodes[opt_ws_ids[i]]; }
    opt_ws_extra_post.resize(opt_ws_extra_ids.len, NodeExtra {});
    for j in extra_start..opt_ws_extra_ids.len { opt_ws_extra_post[j] = node_extra_get(p, opt_ws_extra_ids[j]); }
    return true;
}
