import model;
import sources;
import checker_validation;
import checker_operations;
import checker_lifetimes;
import checker_rendering;
import os;

// Stable IDs are the only links held while tables grow. Scope, flow and
// provenance are checker work tables; checked nodes contain backend contracts.
struct CheckScope { parent: i64, function_node: i64, depth: i64 = 0, namespace_node: i64 = -1, frame_root: i64 = 0, first_variable: i64 = -1, outer_exits: i64 = -1, decl_count: i32 = 0, has_fn_or_type: bool = false, has_namespace: bool = false, small_decls: i32[4] = [-1; 4], small_hashes: i32[4] = [0; 4] }
struct CheckPointee { type_id: i64, token: i64, chain: i64 }
struct TypeBinding { parameter: i64, value: i64, next: i64 = -1, literal: bool = false }
struct CheckList { first: i64 = -1, last: i64 = -1, count: i64 = 0 }
struct CheckSpan { first: i64 = 0, count: i64 = 0 }
struct CheckInteger { value: i64, next: i64 = -1 }
struct CheckContextFloat { node: i64, original: i64, bindings: CheckList }
struct CheckChoice { symbol: i64 = -1, bindings: CheckList, ambiguous: bool = false, hof: bool = false, converting: bool = false, written: i64 = 0 }
struct CheckVariable {
    symbol: i64, assigned: bool = false, maybeassigned: bool = false, global_initialized: bool = false,
    readonly: bool = false, narrowed: i64 = -1, next_frame: i64 = -1, literal_use: i64 = -1, writable_use: i64 = -1,
    nonnegative: i64 = -2, nonnegative_use: i64 = -1,
    // The flow clock when declared, and scratch tags for one delta or join.
    born: i64 = 0, seen: i64 = -1, seen_at: i64 = -1,
}
struct CheckEnvironment {
    symbol: i64, assigned: bool, maybeassigned: bool, narrowed: i64, readonly: bool, next: i64 = -1,
}
struct CheckRoot { value: i32, root: i32, kind: i32 = 0, next: i32 = -1 }
// Each function's effects are a list in recording order (effect_lists).
struct CheckEffect { function_node: i64, root: i64, kind: i64, next: i64 = -1 }
struct CheckEffectList { first: i64 = -1, last: i64 = -1, count: i32 = 0 }
// Each function's return roots are a list in recording order (return_root_lists).
struct CheckReturnRoot { function_node: i64, index: i64, root: i64, kind: i64 = 0, next: i64 = -1 }
struct CheckNeed { function_node: i64, target: i64 }
struct CheckNeedFrame { function_node: i64, parent: i64 }
struct CheckNeedEdge { function_node: i64, token: i64, path: i64 }
struct CheckSpecialization { original: i64, symbol: i64, binding_start: i64, binding_count: i64, binding_hash: u64 = 0, next_spec: i64 = -1, next_hash: i64 = -1 }
struct CheckSpecializationRow { head: i64 = -1, tail: i64 = -1 }
// A type a literal parameter adapted to inside its function (upstream §7.7):
// each call's literal argument must fit it.
struct CheckLiteralUse { symbol: i64, type_id: i64 }
// A variable's flow state now and at a mark (a delta entry).
struct CheckFlow {
    variable: i64, assigned: bool, maybeassigned: bool, narrowed: i64 = -1,
    old_assigned: bool = false, old_maybeassigned: bool = false, old_narrowed: i64 = -1,
}
// A variable's flow state before a logged write.
struct CheckFlowUndo { variable: i64, assigned: bool, maybeassigned: bool, narrowed: i64 = -1 }
// Where a construct's branches start: the log length, the flow clock (variables
// declared later are local to the construct), the enclosing mark's clock and
// the delta and exit table lengths.
struct CheckFlowMark { trail: i64 = 0, stamp: i64 = -1, outer: i64 = -1, work: i64 = 0, exits: i64 = 0, narrowed: i64 = 0 }
// A function being checked, and the mark its exits are recorded against.
struct CheckActive { function_node: i64, mark: CheckFlowMark }
// One variable's meet over several states.
struct CheckFlowJoin {
    variable: i64, assigned: bool = true, maybeassigned: bool = false, narrowed: i64 = -1, count: i64 = 0, empty: bool = true,
    base_assigned: bool = false, base_maybeassigned: bool = false, base_narrowed: i64 = -1,
}
// flow is a delta since the target's mark.
struct CheckExit { target: i64, flow: CheckSpan, backedge: bool = false }
// flow indexes outer_flows: (variable, assigned, maybeassigned) additions.
struct CheckOuterExit { target: i64, flow: CheckSpan, next: i64 = -1 }
struct CheckLoop { node: i64, scope: i64, function_node: i64, result: i64 = -1, values: CheckList = CheckList {}, breaks: bool = false, expected: i64 = -1, returning: bool = false, mark: CheckFlowMark = CheckFlowMark {} }
struct CheckLogicalKill { node: i64, symbol: i64 }

struct CheckDefaultCapture { node: i64, function_node: i64, floor: i64 }
struct CheckNamespaceAlias { source: i64, alias_token: i64, target_token: i64 }

struct Checker {
    backedges: bool[>..]&,
    namespace_aliases: CheckNamespaceAlias[>..]&,
    literal_comparison: bool = false, default_body: bool = false, render_reference: bool = false,
    format_scan_end: i64 = 0, has_format_hooks: bool = false,
    scopes: CheckScope[>..]&, variables: CheckVariable[>..]&, variable_lookup: i64[>..]&,
    roots: CheckRoot[>..]&, root_nodes: i32[>..]&, root_symbols: i32[>..]&, effects: CheckEffect[>..]&, effect_lists: CheckEffectList[>..]&, effect_table: u64[>..]&, effect_table_used: i64 = 0,
    // Scope names (check_link_symbol): buckets, each symbol's link scope and name hash, symbols in link order.
    name_table: i32[>..]&, link_scopes: i32[>..]&, name_hashes: i32[>..]&, linked: i32[>..]&,
    environments: CheckEnvironment[>..]&, environment_heads: i64[>..]&,
    outer_exits: CheckOuterExit[>..]&,
    syntax_nodes: Node[>..]&, syntax_lookup: i32[>..]&, syntax_work: i32[>..]&,
    reparse_body_tok: i32[>..]&, reparse_body_node: i32[>..]&,
    reparse_nodes: Node[>..]&, reparse_extra_slots: i32[>..]&, reparse_extra_direct: i32[>..]&, reparse_extras: NodeExtra[>..]&,
    node_nonnegative: i64[>..]&,
    clone_syntax: bool = false, clone_reparse: bool = false, syntax_reparse: bool = false, syntax_body: i64 = -1, syntax_function: i64 = -1, optional_globals: bool = false,
    return_roots: CheckReturnRoot[>..]&, return_root_lists: CheckEffectList[>..]&,
    specializations: CheckSpecialization[>..]&, specialization_rows: CheckSpecializationRow[>..]&, spec_hash_table: i32[>..]&, bindings: TypeBinding[>..]&,
    choice_args: i64[>..]&,
    needs: CheckNeed[>..]&, need_frames: CheckNeedFrame[>..]&, need_edges: CheckNeedEdge[>..]&, need_path: i64 = -1,
    contextual_floats: CheckContextFloat[>..]&, contextual_lookup: i64[>..]&,
    checking: CheckActive[>..]&, loop_stack: CheckLoop[>..]&,
    integer_work: CheckInteger[>..]&, binding_work: TypeBinding[>..]&, flow_work: CheckFlow[>..]&, flow_trail: CheckFlowUndo[>..]&,
    flow_join: CheckFlowJoin[>..]&, narrowed_variables: i64[>..]&, outer_flows: CheckFlow[>..]&,
    format_symbols: i64[>..]&, operation_functions: i64[>..]&, component_symbols: i64[>..]&, exit_work: CheckExit[>..]&, interval_work: CheckInterval[>..]&, render_cache: RenderKey[>..]&, render_hooks: i64[>..]&,
    scope: i64 = 0, function_node: i64 = -1, result_type: i64 = -1,
    next_slot: i64 = 0, reachable: bool = true, tuple_context: bool = false, returning: bool = false,
    parameter_default_contexts: CheckDefaultCapture[>..]&,
    logical_kills: CheckLogicalKill[>..]&,
    literal_uses: CheckLiteralUse[>..]&,
    implicit_type_scope: i64 = -1, implicit_types: CheckList = CheckList {},
    type_build_depth: i64 = 0, pointees: CheckPointee[>..]&,
    parameter_default_function: i64 = -1, parameter_default_floor: i64 = -1,
    // The call that left out the parameter default being checked, and the
    // function that call is in: src_file() and src_line() written in the
    // default report that call (upstream a5579b1).
    call_location: i64 = -1, call_location_function: i64 = -1,
    // flow_stamp is the innermost open mark's clock; format_symbol_scan the
    // symbols already searched for format overloads.
    flow_clock: i64 = 0, flow_stamp: i64 = -1, format_symbol_scan: i64 = 0, narrowed_count: i64 = 0,
    // The next expression checked is the base of an index or slice, or of a
    // member path being written: a local array or struct there need not be
    // assigned as a whole (upstream LValueBase, typecheck_exprs.h).
    path_base: bool = false,
    // The record literal a declaration initializes directly: the only place
    // a root owner is constructed (upstream rootinit).
    root_record: i64 = -1,
    // check_list_at's position: the list it walked, the index and the item.
    list_first: i64 = -1, list_index: i64 = -1, list_item: i64 = -1,
    list_other_first: i64 = -1, list_other_index: i64 = -1, list_other_item: i64 = -1,
    returns: bool = false, initializing_globals: bool = false, expanding: bool = false, expansion_nodes: i64 = 0, inference_depth: i64 = 0, type_indirections: i64 = 0, checking_count: i64 = 0, loop_count: i64 = 0, default_fields: CheckList = CheckList {}, type_chain: i64 = -1,
    // `defer` (§6.6): the bodies being checked (their N_DEFER entries on
    // loop_stack), every checked statement with its function, and the locals
    // of that function each body names (pairs), for check_defers.
    defer_bodies: i64 = 0, defers: CheckList = CheckList {}, defer_mentions: CheckList = CheckList {},
    in_unreached: bool = false, unreached_marked: i64[>..]&,
    batch_out: CheckBodyBatch[>..]&, batch_index: i32[>..]&,
    batch_relocs: CheckBodyReloc[>..]&, batch_events: CheckBodyEvent[>..]&,
    batch_pending_apply: i32[>..]&,
    batch_deferred: i64 = 0, batch_committed: i64 = 0,
    eff_fn0: i64 = -1, eff_root0: i64 = -1, eff_kind0: i64 = -1,
    eff_fn1: i64 = -1, eff_root1: i64 = -1, eff_kind1: i64 = -1,
}

fn check_push_loop(c: Checker&, value: CheckLoop) {
    if c.loop_count == c.loop_stack.len { c.loop_stack.push(value); } else { c.loop_stack[c.loop_count] = value; }
    c.loop_count += 1;
}
fn check_push_function(c: Checker&, value: i64, mark: CheckFlowMark) {
    let active = CheckActive { function_node: value, mark: mark };
    if c.checking_count == c.checking.len { c.checking.push(active); } else { c.checking[c.checking_count] = active; }
    c.checking_count += 1;
}

fn check_list_push(c: Checker&, list: CheckList&, value: i64) {
    let id = c.integer_work.len; c.integer_work.push(CheckInteger { value: value });
    if list.last < 0 { list.first = id; } else { c.integer_work[list.last].next = id; }
    list.last = id; list.count += 1;
}
inline fn check_list_at(c: Checker&, list: CheckList&, index: i64) -> i64 {
    if index == 0 {
        if list.first < 0 { return -1; }
        return c.integer_work[list.first].value;
    }
    if index == 1 {
        if list.first < 0 { return -1; }
        let nxt = c.integer_work[list.first].next;
        if nxt < 0 { return -1; }
        return c.integer_work[nxt].value;
    }
    // Lists are read in order, often two in alternation (candidates and
    // arguments): resume from the last position read in the same list. The
    // work array only grows and links only on append, so a position stays valid.
    var item = list.first; var at = 0;
    if list.first >= 0 && c.list_first != list.first && c.list_other_first == list.first {
        let first = c.list_first; let position = c.list_index; let found = c.list_item;
        c.list_first = c.list_other_first; c.list_index = c.list_other_index; c.list_item = c.list_other_item;
        c.list_other_first = first; c.list_other_index = position; c.list_other_item = found;
    }
    if list.first >= 0 && c.list_first == list.first && c.list_index >= 0 && c.list_index <= index { item = c.list_item; at = c.list_index; }
    while item >= 0 && at < index { item = c.integer_work[item].next; at += 1; }
    if item < 0 { return -1; }
    if c.list_first != list.first {
        c.list_other_first = c.list_first; c.list_other_index = c.list_index; c.list_other_item = c.list_item;
    }
    c.list_first = list.first; c.list_index = index; c.list_item = item;
    return c.integer_work[item].value;
}
fn check_binding_push(c: Checker&, list: CheckList&, value: TypeBinding) {
    let id = c.binding_work.len; c.binding_work.push(value); c.binding_work[id].next = -1;
    if list.last < 0 { list.first = id; } else { c.binding_work[list.last].next = id; }
    list.last = id; list.count += 1;
}
fn check_binding_at(c: Checker&, list: CheckList&, index: i64) -> TypeBinding {
    var item = list.first; var at = 0;
    while item >= 0 && at < index { item = c.binding_work[item].next; at += 1; }
    return c.binding_work[item];
}
recursive fn check_type_hash(p: Program&, ty: i64) -> u64 {
    if ty < 0 { return 0x9e3779b97f4a7c15; }
    let t: const Type& = p.types[ty];
    var h: u64 = ((t.kind as! u64) * 11400714819323198485) ^ ((t.flags as! u64) * 14029467366897019727);
    h = (h ^ (t.storage as! u64) ^ ((t.pool as! u64) << 16) ^ ((t.index_type as! u64) << 24)) * 1099511628211;
    if t.kind == TY_INT || t.kind == TY_FLOAT { h ^= (t.count as! u64) * 2654435761; }
    else if t.kind == TY_STRUCT || t.kind == TY_ENUM || t.kind == TY_GENERIC || t.kind == TY_FN { h ^= (t.declaration as! u64) * 2654435761; }
    else if t.kind == TY_ARRAY || t.kind == TY_REF || t.kind == TY_SLICE {
        h ^= (t.count as! u64) ^ ((t.array_kind as! u64) << 32) ^ ((t.length_storage as! u64) << 8);
        h = (h * 1099511628211) ^ check_type_hash(p, t.element);
    }
    return h ^ (h >> 29);
}
fn check_spec_bindings_hash(p: Program&, c: Checker&, original: i64, bindings: CheckList&, include_param: bool) -> u64 {
    var h: u64 = ((original as! u64) * 11400714819323198485) ^ ((bindings.count as! u64) * 14029467366897019727);
    var item = bindings.first;
    for _ in 0..bindings.count {
        let b: const TypeBinding& = c.binding_work[item];
        item = b.next;
        if include_param {
            h = (h ^ ((b.parameter as! u64) * 2654435761) ^ (if b.literal { 1 as u64 } else { 0 as u64 })) * 1099511628211;
        }
        h = (h ^ check_type_hash(p, b.value)) * 1099511628211;
    }
    return h ^ (h >> 31);
}
inline fn check_specialization_head(c: Checker&, original: i64) -> i64 {
    if original < 0 || original >= c.specialization_rows.len { return -1; }
    return c.specialization_rows[original].head;
}
inline fn check_spec_hash_head(c: Checker&, binding_hash: u64) -> i64 {
    if c.spec_hash_table.len == 0 { return -1; }
    let bucket = (binding_hash & ((c.spec_hash_table.len - 1) as! u64)) as i64;
    return c.spec_hash_table[bucket] as i64;
}
fn check_add_specialization(c: Checker&, spec: CheckSpecialization) {
    let id = c.specializations.len;
    c.specializations.push(spec);
    if watch_chk_rec_active && spec.symbol >= 0 {
        if watch_chk_spec_by_sym.len <= spec.symbol { watch_chk_spec_by_sym.resize(spec.symbol + 1, -1); }
        watch_chk_spec_by_sym[spec.symbol] = id as i32;
    }
    let original = spec.original;
    if original >= c.specialization_rows.len { c.specialization_rows.resize(original + 1, CheckSpecializationRow {}); }
    let tail = c.specialization_rows[original].tail;
    if tail < 0 { c.specialization_rows[original].head = id; }
    else { c.specializations[tail].next_spec = id; }
    c.specialization_rows[original].tail = id;
    if c.spec_hash_table.len <= c.specializations.len * 2 {
        var cap: i64 = 1024;
        while cap <= c.specializations.len * 2 { cap <<= 1; }
        c.spec_hash_table.clear(); c.spec_hash_table.resize(cap, -1);
        let mask = (cap - 1) as! u64;
        for si in 0..c.specializations.len {
            let b = (c.specializations[si].binding_hash & mask) as i64;
            c.specializations[si].next_hash = c.spec_hash_table[b] as i64;
            c.spec_hash_table[b] = si as i32;
        }
    } else {
        let mask = (c.spec_hash_table.len - 1) as! u64;
        let b = (spec.binding_hash & mask) as i64;
        c.specializations[id].next_hash = c.spec_hash_table[b] as i64;
        c.spec_hash_table[b] = id as i32;
    }
}
fn check_interval_push(c: Checker&, list: CheckList&, value: CheckInterval) {
    let id = c.interval_work.len; c.interval_work.push(value); c.interval_work[id].next = -1;
    if list.last < 0 { list.first = id; } else { c.interval_work[list.last].next = id; }
    list.last = id; list.count += 1;
}
fn check_interval_at(c: Checker&, list: CheckList&, index: i64) -> CheckInterval {
    var item = list.first; var at = 0;
    while item >= 0 && at < index { item = c.interval_work[item].next; at += 1; }
    return c.interval_work[item];
}

fn check_enter(c: Checker&, function_node: i64) -> i64 {
    let saved = c.scope;
    let id = c.scopes.len; var frame_root = id;
    if c.scopes[saved].function_node == function_node { frame_root = c.scopes[saved].frame_root; }
    c.scopes.push(CheckScope { parent: saved, function_node: function_node,
        depth: c.scopes[saved].depth + 1, frame_root: frame_root });
    c.scope = id;
    return saved;
}
fn check_visible(c: Checker&, scope: i64, current_scope: i64) -> bool {
    if scope < 0 || current_scope < 0 { return false; }
    let owner = c.scopes[scope].function_node; var current = current_scope;
    // A scope from an unrelated function cannot be an ancestor. Jump
    // directly between lexical function frames before walking local scopes.
    while current >= 0 && c.scopes[current].function_node != owner {
        current = c.scopes[c.scopes[current].frame_root].parent;
    }
    while current >= 0 && c.scopes[current].function_node == owner {
        if current == scope { return true; }
        current = c.scopes[current].parent;
    }
    return false;
}
inline fn check_integer_bits(type_id: i64) -> i64 {
    if type_id == TYPE_I8 || type_id == TYPE_U8 { return 8; }
    if type_id == TYPE_I16 || type_id == TYPE_U16 { return 16; }
    if type_id == TYPE_I32 || type_id == TYPE_U32 { return 32; }
    return 64;
}
inline fn check_unsigned(type_id: i64) -> bool {
    return type_id == TYPE_U8 || type_id == TYPE_U16 || type_id == TYPE_U32 || type_id == TYPE_U64;
}
inline fn check_integer(type_id: i64) -> bool { return type_id >= TYPE_I8 && type_id <= TYPE_U64; }
inline fn check_float(type_id: i64) -> bool { return type_id == TYPE_F32 || type_id == TYPE_F64; }
inline fn check_numeric(type_id: i64) -> bool { return check_integer(type_id) || check_float(type_id); }
inline fn check_min(type_id: i64) -> i64 {
    if check_unsigned(type_id) { return 0; }
    if type_id == TYPE_I8 { return -128; }
    if type_id == TYPE_I16 { return -32768; }
    if type_id == TYPE_I32 { return -2147483648; }
    return -9223372036854775808;
}
inline fn check_max(type_id: i64) -> i64 {
    if type_id == TYPE_I8 { return 127; }
    if type_id == TYPE_U8 { return 255; }
    if type_id == TYPE_I16 { return 32767; }
    if type_id == TYPE_U16 { return 65535; }
    if type_id == TYPE_I32 { return 2147483647; }
    if type_id == TYPE_U32 { return 4294967295; }
    return 9223372036854775807;
}
fn check_align(value: i64, align: i64) -> i64 {
    if align <= 1 { return value; }
    return (value + align - 1) / align * align;
}
fn check_list_count(p: Program&, first: i64) -> i64 {
    var n = first; var result = 0;
    while n >= 0 { result += 1; n = p.nodes[n].next; }
    return result;
}
recursive fn check_same_type(p: Program&, a: i64, b: i64) -> bool {
    if a == b { return true; }
    if a < 0 || b < 0 { return false; }
    let at: const Type& = p.types[a]; let bt: const Type& = p.types[b];
    if at.kind != bt.kind || at.flags != bt.flags || at.storage != bt.storage || at.length_storage != bt.length_storage || at.pool != bt.pool || at.index_type != bt.index_type { return false; }
    if at.kind == TY_INT || at.kind == TY_FLOAT { return at.count == bt.count; }
    if at.kind == TY_STRUCT || at.kind == TY_ENUM || at.kind == TY_GENERIC {
        return at.declaration == bt.declaration;
    }
    if at.kind == TY_ARRAY || at.kind == TY_REF || at.kind == TY_SLICE {
        return at.count == bt.count && at.array_kind == bt.array_kind &&
            check_same_type(p, at.element, bt.element);
    }
    if at.kind == TY_FN || at.kind == TY_TUPLE {
        if at.element < 0 && bt.element >= 0 || at.element >= 0 && bt.element < 0 { return false; }
        if !check_same_type(p, at.element, bt.element) { return false; }
        var ap = at.first; var bp = bt.first;
        while ap >= 0 && bp >= 0 {
            if !check_same_type(p, p.nodes[ap].type_id, p.nodes[bp].type_id) { return false; }
            ap = p.nodes[ap].next; bp = p.nodes[bp].next;
        }
        return ap < 0 && bp < 0;
    }
    return true;
}
fn check_type(p: Program&, kind: i64, element: i64, count: i64, declaration: i64, flags: i64) -> i64 {
    var id = type_find(p, kind, element, count, flags, declaration);
    while id >= 0 {
        let t: const Type& = p.types[id];
        if t.kind == kind && t.element == element && t.count == count &&
           t.declaration == declaration && t.flags == flags &&
           (kind != TY_REF || t.length_storage < 0 && t.pool < 0) { return id; }
        id = p.type_links[id].next;
    }
    var ty = Type { kind: kind, element: element, count: count, declaration: declaration, flags: flags };
    if kind == TY_REF || kind == TY_FN { ty.size = p.pointer_bytes; ty.align = p.pointer_bytes; }
    if kind == TY_SLICE { ty.size = 2 * p.pointer_bytes; ty.align = 2 * p.pointer_bytes; ty.array_kind = A_SLICE; }
    return add_type(p, ty);
}
fn check_array_type(p: Program&, element: i64, count: i64, array_kind: i64, flags: i64) -> i64 {
    var default_length = -1; if array_kind == A_VAR { default_length = 4; }
    if array_kind == A_LIMITED && count >= 0 {
        default_length = 1; if count > 255 { default_length = 2; } if count > 65535 { default_length = 4; } if count > 4294967295 { default_length = 8; }
    }
    var id = type_find(p, TY_ARRAY, element, count, flags, -1);
    while id >= 0 {
        let t: const Type& = p.types[id];
        if t.kind == TY_ARRAY && !t.length_explicit && t.length_storage == default_length && t.element == element && t.count == count &&
           t.array_kind == array_kind && t.flags == flags { return id; }
        id = p.type_links[id].next;
    }
    var size = p.control_bytes; var align = p.control_align;
    if array_kind == A_FIXED && element >= 0 {
        align = p.types[element].align;
        if count >= 0 && p.types[element].size <= 2147483647 / (count + 1) {
            size = count * p.types[element].size; if size == 0 { size = 1; }
        } else { size = 0; }
    }
    var length_storage = default_length;
    if array_kind == A_LIMITED && count >= 0 && element >= 0 {
        var slots = count; if slots == 0 { slots = 1; }
        size = length_storage + slots * p.types[element].size; align = 1;
    }
    return add_type(p, Type { kind: TY_ARRAY, element: element, count: count, flags: flags, size: size, align: align, array_kind: array_kind, length_storage: length_storage });
}
fn check_type_const(p: Program&, ty: i64, readonly: bool) -> i64 {
    if ty < 0 { return ty; }
    let cur_flags = p.types[ty].flags;
    if readonly && (cur_flags & TF_CONST) != 0 || !readonly && (cur_flags & TF_CONST) == 0 { return ty; }
    var copy = p.types[ty];
    if readonly { copy.flags |= TF_CONST; } else { copy.flags &= ~TF_CONST; }
    var id = type_find(p, copy.kind, copy.element, copy.count, copy.flags, copy.declaration);
    while id >= 0 {
        let candidate: const Type& = p.types[id];
        if candidate.kind == copy.kind && candidate.element == copy.element && candidate.count == copy.count && candidate.declaration == copy.declaration && candidate.first == copy.first && candidate.flags == copy.flags && candidate.array_kind == copy.array_kind && candidate.storage == copy.storage && candidate.length_storage == copy.length_storage && candidate.length_explicit == copy.length_explicit && candidate.pool == copy.pool && candidate.index_type == copy.index_type { return id; }
        id = p.type_links[id].next;
    }
    return add_type(p, copy);
}
inline fn check_const_type(p: Program&, ty: i64) -> i64 {
    if ty < 0 || (p.types[ty].flags & TF_CONST) != 0 { return ty; }
    return check_type_const(p, ty, true);
}
inline fn check_plain_value_type(p: Program&, ty: i64) -> i64 {
    if ty < 0 || (p.types[ty].flags & TF_CONST) == 0 || p.types[ty].kind == TY_REF || p.types[ty].kind == TY_SLICE { return ty; }
    return check_type_const(p, ty, false);
}
let CHECK_INITIAL_BUCKETS: i64 = 64;

// Every scope's names share one table, bucketed by scope and name. A chain
// holds a scope's same-named symbols in reverse link order, as a lookup expects.
inline fn check_name_bucket(c: Checker&, hash: i64, scope: i64) -> i64 {
    var h = (hash as! u64) * 11400714819323198485 ^ (scope as! u64) * 14029467366897019727;
    h ^= h >> 31; return (h & ((c.name_table.len - 1) as! u64)) as i64;
}
fn check_link_table(p: Program&, c: Checker&, symbol: i64, scope: i64, h: i64) {
    if c.link_scopes.len < p.symbols.len {
        c.link_scopes.resize(p.symbols.len, -1);
        c.name_hashes.resize(p.symbols.len, 0);
    }
    c.link_scopes[symbol] = scope as i32; c.name_hashes[symbol] = h as! i32;
    // One name per bucket at most, on average; rebuilt in link order.
    if c.name_table.len <= c.linked.len + 1 {
        var count = CHECK_INITIAL_BUCKETS; while count <= c.linked.len + 1 { count <<= 1; }
        for slot in 0..c.name_table.len { c.name_table[slot] = -1; }
        if c.name_table.len < count { c.name_table.resize(count, -1); }
        for index in 0..c.linked.len {
            let old = c.linked[index] as i64;
            let bucket = check_name_bucket(c, c.name_hashes[old] as i64, c.link_scopes[old] as i64);
            p.symbols[old].name_next = c.name_table[bucket] as i64; c.name_table[bucket] = old as i32;
        }
    }
    c.linked.push(symbol as i32);
    let bucket = check_name_bucket(c, h, scope);
    p.symbols[symbol].name_next = c.name_table[bucket] as i64;
    c.name_table[bucket] = symbol as i32;
}
fn check_link_symbol(p: Program&, c: Checker&, symbol: i64, scope: i64) {
    if scope < 0 { return; }
    let h = token_ident_key(p, p.symbols[symbol].name_token);
    let cnt = c.scopes[scope].decl_count as i64;
    if cnt < 4 {
        c.scopes[scope].small_decls[cnt] = symbol as i32;
        c.scopes[scope].small_hashes[cnt] = h as! i32;
        c.scopes[scope].decl_count = (cnt + 1) as i32;
        return;
    }
    if cnt == 4 {
        for i in 0..4 {
            let prev = c.scopes[scope].small_decls[i] as i64;
            let ph = c.scopes[scope].small_hashes[i] as i64;
            check_link_table(p, c, prev, scope, ph);
        }
    }
    c.scopes[scope].decl_count = (cnt + 1) as i32;
    check_link_table(p, c, symbol, scope, h);
}
inline fn check_lookup_scope(p: Program&, c: Checker&, token: i64, scope: i64, role: i64 = 0) -> i64 {
    return check_lookup_scope_hashed(p, c, token, scope, token_ident_key(p, token), role);
}
fn check_lookup_scope_hashed(p: Program&, c: Checker&, token: i64, scope: i64, hash: i64, role: i64 = 0) -> i64 {
    if scope < 0 || scope >= c.scopes.len { return -1; }
    let sc: const CheckScope& = c.scopes[scope];
    let cnt = sc.decl_count as i64;
    if cnt == 0 { return -1; }
    let h32 = hash as! i32;
    if cnt <= 4 {
        var k = cnt - 1;
        while k >= 0 {
            if sc.small_hashes[k] == h32 {
                let id = sc.small_decls[k] as i64;
                let symbol: const Symbol& = p.symbols[id];
                if h32 < 0 || same_name(p, symbol.name_token, token) {
                    if role == 0 || (symbol.flags & role) != 0 { return id; }
                    if role == S_FUNCTION && symbol.node >= 0 {
                        let kind = p.nodes[symbol.node].kind;
                        if (symbol.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) == 0 && kind != N_NAMESPACE || kind == N_TYPE_PARAM { return id; }
                    }
                }
            }
            k -= 1;
        }
        return -1;
    }
    if c.name_table.len == 0 { return -1; }
    let bucket = check_name_bucket(c, hash, scope);
    let scope32 = scope as i32;
    var id = c.name_table[bucket] as i64;
    while id >= 0 {
        let symbol: const Symbol& = p.symbols[id];
        if c.link_scopes[id] == scope32 && c.name_hashes[id] == h32 && (h32 < 0 || same_name(p, symbol.name_token, token)) {
            if role == 0 || (symbol.flags & role) != 0 { return id; }
            if role == S_FUNCTION && symbol.node >= 0 {
                let kind = p.nodes[symbol.node].kind;
                if (symbol.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) == 0 && kind != N_NAMESPACE || kind == N_TYPE_PARAM { return id; }
            }
        }
        id = symbol.name_next;
    }
    return -1;
}

fn check_global_value(p: Program&, symbol: i64) -> i64 {
    var current = symbol; var function_symbol = -1;
    while current >= 0 {
        let flags = p.symbols[current].flags;
        if (flags & S_GLOBAL) != 0 { return current; }
        if function_symbol < 0 && (flags & S_FUNCTION) != 0 { function_symbol = current; }
        current = p.symbols[current].next;
    }
    if function_symbol >= 0 { return function_symbol; }
    return symbol;
}

inline fn check_lookup(p: Program&, c: Checker&, token: i64, scope: i64, role: i64 = 0) -> i64 {
    return check_lookup_hashed(p, c, token, scope, token_ident_key(p, token), role);
}
fn check_lookup_hashed(p: Program&, c: Checker&, token: i64, scope: i64, hash: i64, role: i64) -> i64 {
    var current = scope;
    let h32 = hash as! i32;
    while current > 0 && c.scopes[current].namespace_node < 0 {
        let function_node = c.scopes[current].function_node;
        var at = current; var parameter = -1; var function_symbol = -1; var type_symbol = -1;
        while at > 0 && c.scopes[at].namespace_node < 0 && c.scopes[at].function_node == function_node {
            let sc: const CheckScope& = c.scopes[at];
            let cnt = sc.decl_count as i64;
            if cnt > 0 && (role != S_TYPE || sc.has_fn_or_type) {
                var found = -1;
                if cnt <= 4 {
                    var k = cnt - 1;
                    while k >= 0 {
                        if sc.small_hashes[k] == h32 {
                            let id = sc.small_decls[k] as i64;
                            let symbol: const Symbol& = p.symbols[id];
                            if h32 < 0 || same_name(p, symbol.name_token, token) {
                                if role == 0 || (symbol.flags & role) != 0 { found = id; break; }
                                if role == S_FUNCTION && symbol.node >= 0 {
                                    let kind = p.nodes[symbol.node].kind;
                                    if (symbol.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) == 0 && kind != N_NAMESPACE || kind == N_TYPE_PARAM { found = id; break; }
                                }
                            }
                        }
                        k -= 1;
                    }
                } else {
                    found = check_lookup_scope_hashed(p, c, token, at, hash, role);
                }
                if found >= 0 {
                    let symbol: const Symbol& = p.symbols[found];
                    if (symbol.flags & S_FUNCTION) != 0 { if function_symbol < 0 { function_symbol = found; } }
                    else if (symbol.flags & S_TYPE) != 0 {
                        if symbol.node >= 0 && p.nodes[symbol.node].kind == N_TYPE_PARAM { if parameter < 0 { parameter = found; } }
                        else if type_symbol < 0 { type_symbol = found; }
                    } else { return found; }
                }
            }
            at = sc.parent;
        }
        if parameter >= 0 { return parameter; }
        if function_symbol >= 0 { return function_symbol; }
        if type_symbol >= 0 { return type_symbol; }
        current = at;
    }
    loop {
        let sc: const CheckScope& = c.scopes[current];
        let cnt = sc.decl_count as i64;
        if cnt > 0 {
            var found = -1;
            if cnt <= 4 {
                var k = cnt - 1;
                while k >= 0 {
                    if sc.small_hashes[k] == h32 {
                        let id = sc.small_decls[k] as i64;
                        let symbol: const Symbol& = p.symbols[id];
                        if h32 < 0 || same_name(p, symbol.name_token, token) {
                            if role == 0 || (symbol.flags & role) != 0 { found = id; break; }
                            if role == S_FUNCTION && symbol.node >= 0 {
                                let kind = p.nodes[symbol.node].kind;
                                if (symbol.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) == 0 && kind != N_NAMESPACE || kind == N_TYPE_PARAM { found = id; break; }
                            }
                        }
                    }
                    k -= 1;
                }
            } else {
                found = check_lookup_scope_hashed(p, c, token, current, hash, role);
            }
            if found >= 0 {
                if role == 0 { found = check_global_value(p, found); }
                if found >= 0 { return found; }
            }
        }
        if current <= 0 { return -1; }
        current = sc.parent;
    }
}
// The namespace among the declarations of one name in one scope. A
// namespace's name is no declaration of the scope it is in, so a function,
// type or global of that name stands beside it (upstream §11.1).
fn check_namespace_in(p: Program&, symbol: i64) -> i64 {
    var current = symbol;
    while current >= 0 {
        let declaration = p.symbols[current].node;
        if declaration >= 0 && p.nodes[declaration].kind == N_NAMESPACE { return current; }
        current = p.symbols[current].next;
    }
    return -1;
}
// A qualifier `ns::` names a namespace, which no variable hides.
fn check_lookup_namespace(p: Program&, c: Checker&, token: i64, scope: i64) -> i64 {
    if c.namespace_aliases.len > 0 && token >= 0 && token < p.tokens.len {
        let src = p.tokens[token].source;
        for alias in c.namespace_aliases {
            if alias.source == src && same_name(p, alias.alias_token, token) {
                let target_hash = token_ident_key(p, alias.target_token);
                return check_namespace_in(p, check_lookup_scope_hashed(p, c, alias.target_token, 0, target_hash));
            }
        }
    }
    let hash = token_ident_key(p, token); var current = scope;
    loop {
        if current >= 0 && current < c.scopes.len && c.scopes[current].has_namespace {
            let found = check_namespace_in(p, check_lookup_scope_hashed(p, c, token, current, hash));
            if found >= 0 { return found; }
        }
        if current <= 0 || current >= c.scopes.len { return -1; }
        current = c.scopes[current].parent;
    }
}
fn check_lookup_name(p: Program&, c: Checker&, node: i64, role: i64 = 0) -> i64 {
    let n: const Node& = p.nodes[node];
    if n.aux <= 1 || n.integer < 0 || n.integer >= p.tokens.len {
        return check_lookup(p, c, n.token, c.scope, role);
    }
    var at = n.integer; var scope = c.scope;
    if p.tokens[at].kind == T_COLONCOLON { scope = 0; at += 1; }
    var symbol = -1;
    if at < n.token { symbol = check_lookup_namespace(p, c, at, scope); }
    else { symbol = check_lookup(p, c, at, scope, role); }
    at += 1;
    while at < n.token {
        if p.tokens[at].kind == T_COLONCOLON { at += 1; }
        if symbol < 0 { return -1; }
        let declaration = p.symbols[symbol].node;
        if declaration < 0 || p.nodes[declaration].kind != N_NAMESPACE { return -1; }
        let member_scope = p.nodes[declaration].scope;
        if at < n.token { symbol = check_namespace_in(p, check_lookup_scope(p, c, at, member_scope)); }
        else {
            symbol = check_lookup_scope(p, c, at, member_scope, role);
            if role == 0 { symbol = check_global_value(p, symbol); }
        }
        at += 1;
    }
    return symbol;
}
inline fn check_variable_index(c: Checker&, symbol: i64) -> i64 {
    if symbol < 0 || symbol >= c.variable_lookup.len { return -1; }
    return c.variable_lookup[symbol];
}
fn check_lookup_global_name(p: Program&, c: Checker&, node: i64) -> i64 {
    let saved = c.scope;
    while c.scope > 0 && c.scopes[c.scope].namespace_node < 0 { c.scope = c.scopes[c.scope].parent; }
    let symbol = check_lookup_name(p, c, node); c.scope = saved;
    if symbol >= 0 && (p.symbols[symbol].flags & S_GLOBAL) != 0 { return symbol; }
    return -1;
}

// The storage an index or relative reference type names: a global, or a
// direct field of a global root owner written `owner.field`, which stands
// for that field's storage as a synthetic global symbol.
fn check_storage_name(p: Program&, c: Checker&, node: i64) -> i64 {
    if node < 0 || p.nodes[node].kind != N_MEMBER { return check_lookup_global_name(p, c, node); }
    var base = p.nodes[node].left;
    while p.nodes[base].kind == N_MEMBER { base = p.nodes[base].left; }
    let owner = check_lookup_global_name(p, c, base);
    if owner < 0 { return -1; }
    if p.nodes[p.nodes[node].left].kind == N_MEMBER {
        diagnose(p, p.nodes[node].token, "a named array component must be a direct field of a global root owner"); return -1;
    }
    for symbol in c.component_symbols {
        if p.symbols[symbol].component_owner == owner && same_name(p, p.symbols[symbol].name_token, p.nodes[node].token) { return symbol; }
    }
    let id = p.symbols.len;
    p.symbols.push(Symbol { name_token: p.nodes[node].token, node: p.symbols[owner].node, flags: S_GLOBAL | (p.symbols[owner].flags & S_MUTABLE), component_owner: owner });
    c.component_symbols.push(id); check_resolve_component(p, id);
    return id;
}
// A named component's field and type, once its owner's type is known.
fn check_resolve_component(p: Program&, symbol: i64) -> bool {
    let s: const Symbol& = p.symbols[symbol];
    if s.component_owner < 0 || s.component >= 0 { return true; }
    let owner_type = p.symbols[s.component_owner].type_id;
    if !root_struct_type(p, owner_type) || p.types[owner_type].size < 0 { return false; }
    var field = p.nodes[p.types[owner_type].declaration].first;
    while field >= 0 { if (p.nodes[field].flags & F_PAD) == 0 && same_name(p, p.nodes[field].token, s.name_token) { break; } field = p.nodes[field].next; }
    if field < 0 || p.nodes[field].type_id < 0 { return false; }
    p.symbols[symbol].component = field; p.symbols[symbol].type_id = p.nodes[field].type_id;
    if (p.nodes[field].flags & F_CONST) != 0 || (p.types[owner_type].flags & TF_CONST) != 0 { p.symbols[symbol].flags &= ~S_MUTABLE; }
    return true;
}
fn check_finish_components(p: Program&, c: Checker&) {
    for symbol in c.component_symbols {
        if check_resolve_component(p, symbol) { continue; }
        let s: const Symbol& = p.symbols[symbol]; let owner_type = p.symbols[s.component_owner].type_id;
        var message: u8[>..] = []; message.append("in "); message.append(token_text(p, p.symbols[s.component_owner].name_token)); message.push('.'); message.append(token_text(p, s.name_token));
        if root_struct_type(p, owner_type) { message.append(": root struct "); render_type_name(p, owner_type, message); message.append(" has no field "); message.append(token_text(p, s.name_token)); }
        else { message.append(": a named array component must be a direct field of a global root owner"); }
        diagnose(p, s.name_token, message);
    }
}
// Whether an array expression is the storage a pool or index type names.
fn check_names_storage(p: Program&, pool: i64, node: i64) -> bool {
    if pool < 0 || node < 0 { return false; }
    if p.symbols[pool].component_owner < 0 { return pool == check_place_root(p, node); }
    if !check_resolve_component(p, pool) || p.nodes[node].kind != N_MEMBER || p.nodes[node].symbol != p.symbols[pool].component { return false; }
    let base = p.nodes[node].left;
    return p.nodes[base].kind == N_NAME && p.nodes[base].symbol == p.symbols[pool].component_owner;
}
fn check_declare(p: Program&, c: Checker&, node: i64, scope: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if n.symbol >= 0 { return n.symbol; }
    let n_kind = n.kind; let n_token = n.token; let n_flags = n.flags; let n_type_id = n.type_id;
    var previous = check_lookup_scope(p, c, n_token, scope);
    if n_kind == N_FUNCTION_VALUE { previous = -1; }
    var flags = 0; var slot = -1;
    if n_kind == N_FUNCTION || n_kind == N_FUNCTION_VALUE { flags |= S_FUNCTION; }
    if n_kind == N_STRUCT || n_kind == N_ENUM || n_kind == N_ALIAS || n_kind == N_TYPE_PARAM { flags |= S_TYPE; }
    if n_kind == N_PARAM { flags |= S_PARAMETER; }
    if (n_flags & F_VAR) != 0 { flags |= S_MUTABLE; }
    if (n_flags & F_EXTERN) != 0 { flags |= S_EXTERN; }
    if c.function_node < 0 && (scope == 0 || scope >= 0 && c.scopes[scope].namespace_node >= 0) && (flags & (S_FUNCTION | S_TYPE)) == 0 && n_kind != N_NAMESPACE && n_kind != N_FIELD && n_kind != N_VARIANT { flags |= S_GLOBAL; }
    var collision = previous;
    while collision >= 0 {
        let old: const Symbol& = p.symbols[collision];
        let old_namespace = old.node >= 0 && p.nodes[old.node].kind == N_NAMESPACE;
        let namespace_merge = n_kind == N_NAMESPACE && old_namespace;
        // A namespace and a declaration of its name do not collide (§11.1).
        let namespace_apart = (n_kind == N_NAMESPACE) != old_namespace;
        let overload = (flags & S_FUNCTION) != 0 && (old.flags & S_FUNCTION) != 0;
        let separate_global_roles = (scope == 0 || scope >= 0 && c.scopes[scope].namespace_node >= 0) &&
            (flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) != 0 && (old.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) != 0 &&
            (flags & (S_FUNCTION | S_TYPE)) != (old.flags & (S_FUNCTION | S_TYPE));
        let discard = n_kind == N_BINDING && token_is(p, n_token, "_");
        if !discard && !namespace_merge && !namespace_apart && !overload && !separate_global_roles {
            let prev_tok = old.name_token;
            var msg: u8[>..] = [];
            msg.append("duplicate declaration in this scope: `"); msg.append(token_text(p, n_token)); msg.push('`');
            if prev_tok >= 0 && prev_tok < p.tokens.len {
                msg.append("\n  note: previously declared at ");
                format_token_location(p, prev_tok, msg);
            }
            diagnose(p, n_token, msg); break;
        }
        collision = old.next;
    }
    if (flags & (S_FUNCTION | S_TYPE)) == 0 && n_kind != N_NAMESPACE && n_kind != N_FIELD && n_kind != N_VARIANT {
        slot = c.next_slot; c.next_slot += 1;
    }
    let id = p.symbols.len;
    var owner = c.function_node;
    if c.default_body && (n_kind == N_FUNCTION || n_kind == N_FUNCTION_VALUE) { owner = -1; }
    p.symbols.push(Symbol { name_token: n_token, type_id: n_type_id, node: node,
        scope: scope, slot: slot, flags: flags, next: previous, owner: owner });
    if scope >= 0 && (flags & (S_FUNCTION | S_TYPE)) != 0 { c.scopes[scope].has_fn_or_type = true; }
    if scope >= 0 && n_kind == N_NAMESPACE { c.scopes[scope].has_namespace = true; }
    check_link_symbol(p, c, id, scope);
    p.nodes[node].symbol = id as i32;
    p.nodes[node].scope = scope as i32;
    if (n_kind == N_FUNCTION || n_kind == N_FUNCTION_VALUE) && c.default_fields.count > 0 { p.nodes[node].flags |= F_DEFAULT; }
    if (n_kind == N_FUNCTION || n_kind == N_FUNCTION_VALUE) && (n_flags & F_SYNTHETIC) == 0 && c.parameter_default_function >= 0 {
        c.parameter_default_contexts.push(CheckDefaultCapture { node: node, function_node: c.parameter_default_function, floor: c.parameter_default_floor });
    }
    if slot >= 0 {
        while c.variable_lookup.len <= id { c.variable_lookup.push(-1); }
        c.variable_lookup[id] = c.variables.len; var next_frame = -1;
        if scope >= 0 {
            let frame = c.scopes[scope].frame_root; next_frame = c.scopes[frame].first_variable;
            c.scopes[frame].first_variable = c.variables.len;
        }
        c.flow_clock += 1;
        c.variables.push(CheckVariable { symbol: id, next_frame: next_frame, born: c.flow_clock });
    }
    return id;
}
fn check_root_head(c: Checker&, value: i64) -> i64 {
    if value >= 0 { if value >= c.root_nodes.len { return -1; } return c.root_nodes[value] as i64; }
    let index = -value - 1; if index >= c.root_symbols.len { return -1; } return c.root_symbols[index] as i64;
}
fn check_root_index(c: Checker&, value: i64, root: i64) {
    if value >= 0 {
        if c.root_nodes.len <= value { c.root_nodes.resize(value + 1, -1); }
        c.root_nodes[value] = root as i32;
    } else {
        let index = -value - 1;
        if c.root_symbols.len <= index { c.root_symbols.resize(index + 1, -1); }
        c.root_symbols[index] = root as i32;
    }
}
fn check_add_root(c: Checker&, value: i64, root: i64, kind: i64 = 0) {
    let first = check_root_head(c, value); var at = first;
    let r32 = root as i32; let k32 = kind as i32;
    while at >= 0 { let old: const CheckRoot& = c.roots[at]; if old.root == r32 && old.kind == k32 { return; } at = old.next as i64; }
    let id = c.roots.len; c.roots.push(CheckRoot { value: value as i32, root: r32, kind: k32, next: first as i32 }); check_root_index(c, value, id);
}
fn check_copy_roots(c: Checker&, destination: i64, source: i64) {
    let src_head = check_root_head(c, source);
    if src_head < 0 { return; }
    let dst_head = check_root_head(c, destination);
    if dst_head == src_head { return; }
    // c.roots lists are immutable persistent cons-lists; share head in O(1) when destination is empty.
    if dst_head < 0 { check_root_index(c, destination, src_head); return; }
    var at = src_head;
    while at >= 0 && at != dst_head {
        let r = c.roots[at].root as i64; let k = c.roots[at].kind as i64;
        at = c.roots[at].next as i64;
        check_add_root(c, destination, r, k);
    }
}

fn check_place_root(p: Program&, node: i64) -> i64 {
    var current = node;
    while current >= 0 {
        let n: const Node& = p.nodes[current];
        if n.kind == N_NAME { return n.symbol; }
        if n.kind == N_MEMBER || n.kind == N_INDEX || n.kind == N_SLICE || n.kind == N_UNARY {
            current = n.left;
        } else { return -2; }
    }
    return -2;
}
fn check_reference_kind(p: Program&, node: i64) -> i64 {
    var current = node;
    while current >= 0 {
        let n: const Node& = p.nodes[current];
        if n.kind == N_INDEX || n.kind == N_SLICE { return 1; }
        if n.kind == N_MEMBER || n.kind == N_UNARY || n.kind == N_CAST { current = n.left; }
        else { return 0; }
    }
    return 0;
}

fn check_type_property(p: Program&, ty: i64, property: i64) -> i64 {
    if ty < 12 { return 0; }
    let key = ty * 8 + property;
    if key < p.type_properties.len && p.type_properties[key] != 0 { return (p.type_properties[key] as i64) - 1; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_REF && property != 0 {
        var r = 0;
        if property == 1 { r = 1; }
        else if property == 2 { if t.storage == 1 || t.length_storage == 0 { r = 1; } }
        else if property == 3 { if t.length_storage >= 0 { r = 1; } }
        else if property == 5 { if t.length_storage < 0 || t.pool >= 0 { r = 1; } }
        else if property == 6 { if t.length_storage >= 0 && t.pool < 0 { r = 1; } }
        if p.type_properties.len <= key { p.type_properties.resize(key + 1, 0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_SLICE && property != 0 {
        var r = 0;
        if property == 1 || property == 5 { r = 1; }
        else if property == 2 && t.storage == 1 { r = 1; }
        if p.type_properties.len <= key { p.type_properties.resize(key + 1, 0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_INT || t.kind == TY_FLOAT || t.kind == TY_BOOL || t.kind == TY_VOID {
        var r = 0;
        if property == 2 && t.storage == 1 { r = 1; }
        if p.type_properties.len <= key { p.type_properties.resize(key + 1, 0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_FN && property != 0 {
        var r = 0;
        if property == 5 { r = 1; }
        else if property == 2 && t.storage == 1 { r = 1; }
        if p.type_properties.len <= key { p.type_properties.resize(key + 1, 0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    var complete = true; let result = check_type_property_scan(p, ty, property, complete);
    // A found reference, generic or growable array stays found; anything else
    // is final once every part's layout is.
    if complete || result != 0 && (property != 2 || result >= 2) {
        if p.type_properties.len <= key { p.type_properties.resize(key + 1, 0); }
        p.type_properties[key] = (result + 1) as i8;
    }
    return result;
}
// complete turns false where the walk meets a type whose parts are still
// being determined: a result that walk did not find may change later.
fn check_type_property_scan(p: Program&, ty: i64, property: i64, complete: bool&) -> i64 {
    // Each type is queued once; a stamp per scan marks the queued ones.
    p.type_scan_stamp += 1; let stamp = p.type_scan_stamp;
    if p.type_scan_marks.len < p.types.len { p.type_scan_marks.resize(p.types.len, 0); }
    var work: i64[>..] = [ty]; p.type_scan_marks[ty] = stamp; var scanned = 0; var result = 0;
    while scanned < work.len {
        let current = work[scanned]; scanned += 1;
        if current != ty {
            let ck = current * 8 + property;
            if ck < p.type_properties.len && p.type_properties[ck] != 0 {
                let cv = (p.type_properties[ck] as i64) - 1;
                if property == 2 {
                    if cv <= 2 {
                        if cv == 2 { return 2; }
                        if cv > result { result = cv; }
                        continue;
                    }
                } else {
                    if cv != 0 { return 1; }
                    continue;
                }
            }
        }
        let t: const Type& = p.types[current];
        if property == 0 && t.kind == TY_FN { complete = false; }
        if (t.kind == TY_ARRAY || t.kind == TY_REF || t.kind == TY_SLICE) && t.element < 0 { complete = false; }
        if t.kind == TY_STRUCT || t.kind == TY_ENUM {
            if t.declaration < 0 { complete = false; }
            else if p.nodes[t.declaration].kind == N_VARIANT { if t.size < 0 { complete = false; } }
            else if (p.nodes[t.declaration].flags & F_CHECKED) == 0 { complete = false; }
        }
        if property == 0 && t.kind == TY_GENERIC { return 1; }
        if property == 1 && (t.kind == TY_REF || t.kind == TY_SLICE) { return 1; }
        if property == 3 && t.kind == TY_REF && t.length_storage >= 0 { return 1; }
        if property == 6 && t.kind == TY_REF && t.length_storage >= 0 && t.pool < 0 { return 1; }
        if property == 4 && t.kind == TY_ARRAY && t.array_kind == A_GROWSHRINK { return 1; }
        // A root owner's components own their arrays separately (upstream
        // ContainsGrowShrink); provenance decides which one a view is in.
        if property == 4 && root_struct_type(p, current) { continue; }
        if property == 5 && (t.kind == TY_SLICE || t.kind == TY_FN || t.kind == TY_REF && (t.length_storage < 0 || t.pool >= 0)) { return 1; }
        if property == 2 {
            // A root owner is its own class: its fields are stored apart,
            // and it is never a fixed-size value (upstream SC_ROOT).
            if current == ty && root_struct_type(p, current) { return 3; }
            if t.kind == TY_ENUM {
                if (t.flags & F_VARIABLE_MODE) == 0 { continue; }
                if result < 1 { result = 1; }
            }
            if t.storage == 1 || t.kind == TY_REF && t.length_storage == 0 { result = 1; continue; }
            if t.kind == TY_ARRAY {
                if t.array_kind == A_GROW || t.array_kind == A_GROWSHRINK { return 2; }
                if t.array_kind == A_VAR || t.array_kind == A_LIMITED && t.count < 0 { result = 1; continue; }
            }
        }
        var traverse_element = t.kind == TY_ARRAY;
        var traverse_fields = t.kind == TY_STRUCT || t.kind == TY_ENUM;
        if property == 0 { traverse_element = traverse_element || t.kind == TY_REF || t.kind == TY_SLICE || t.kind == TY_FN || t.kind == TY_TUPLE; traverse_fields = traverse_fields || t.kind == TY_FN || t.kind == TY_TUPLE; }
        if property == 1 || property == 3 || property == 4 || property == 5 || property == 6 { traverse_fields = traverse_fields || t.kind == TY_TUPLE; }
        if traverse_element && t.element >= 0 && p.type_scan_marks[t.element] != stamp { p.type_scan_marks[t.element] = stamp; work.push(t.element); }
        if traverse_fields {
            var part = t.first;
            while part >= 0 {
                let child = p.nodes[part].type_id;
                if child < 0 && (p.nodes[part].flags & F_PAD) == 0 { complete = false; }
                if child >= 0 && p.type_scan_marks[child] != stamp { p.type_scan_marks[child] = stamp; work.push(child); }
                part = p.nodes[part].next;
            }
        }
    }
    return result;
}
// The image verifier can prove element starts and the tag of an ADT variant.
recursive fn check_image_links(p: Program&, type_id: i64, element: i64) -> bool {
    if type_id < 0 || check_type_property(p, type_id, 6) == 0 { return true; }
    let t: const Type& = p.types[type_id];
    if t.kind == TY_REF {
        if t.element < 0 { return false; }
        if check_same_type(p, t.element, element) { return true; }
        let pointee: const Type& = p.types[t.element];
        let root: const Type& = p.types[element];
        return pointee.kind == TY_STRUCT && pointee.pool >= 0 && root.kind == TY_ENUM &&
            p.types[pointee.pool].declaration == root.declaration;
    }
    if t.kind == TY_ARRAY { return check_image_links(p, t.element, element); }
    var field = t.first;
    while field >= 0 {
        if !check_image_links(p, p.nodes[field].type_id, element) { return false; }
        field = p.nodes[field].next;
    }
    return true;
}
inline fn check_contains_refs(p: Program&, ty: i64, depth: i64) -> bool {
    if ty < 12 { return false; }
    return check_type_property(p, ty, 1) != 0;
}
// 0 fixed, 1 variable, 2 resizable, 3 a root owner (upstream SizeClass).
inline fn check_size_class(p: Program&, ty: i64, depth: i64) -> i64 {
    if ty < 13 { return 0; }
    return check_type_property(p, ty, 2);
}
fn check_store_roots(p: Program&, c: Checker&, destination: i64, expression: i64) {
    if destination < 0 { return; }
    let stored_type = p.nodes[expression].type_id;
    if stored_type >= 0 && !check_contains_refs(p, stored_type, 0) { return; }
    var at = check_root_head(c, expression);
    while at >= 0 { let root = c.roots[at]; at = root.next; if root.root >= 0 { check_add_root(c, -destination - 10, root.root, root.kind); } }
}

inline fn check_effect_key(function_node: i64, root: i64, kind: i64) -> u64 {
    return ((function_node as u64) << 34) | ((root as u64) << 4) | ((kind + 1) as u64);
}
inline fn check_effect_slot(key: u64, mask: u64) -> i64 {
    var h = key * 11400714819323198485;
    h ^= h >> 31;
    return (h & mask) as i64;
}
fn check_effect_rehash(p: Program&, c: Checker&, new_cap: i64) {
    var old: u64[>..] = [];
    for slot in 0..c.effect_table.len {
        let v = c.effect_table[slot];
        if v == 0 || v == 15 { continue; }
        // Only functions not yet finished checking can ever record or remove effects again.
        let fn_id = (v >> 34) as i64;
        if fn_id >= 0 && fn_id < p.nodes.len && (p.nodes[fn_id].flags & F_CHECKED) == 0 { old.push(v); }
    }
    var target_cap = new_cap;
    if old.len * 4 < c.effect_table.len && c.effect_table.len >= 16384 {
        target_cap = c.effect_table.len;
    } else {
        target_cap = CHECK_INITIAL_BUCKETS;
        while target_cap <= (old.len + 1) * 2 { target_cap <<= 1; }
        if target_cap < c.effect_table.len { target_cap = c.effect_table.len; }
    }
    for slot in 0..c.effect_table.len { c.effect_table[slot] = 0; }
    if c.effect_table.len < target_cap { c.effect_table.resize(target_cap, 0); }
    let mask = (c.effect_table.len - 1) as u64;
    c.effect_table_used = 0;
    for v in old {
        var idx = check_effect_slot(v, mask);
        while c.effect_table[idx] != 0 { idx = ((idx as u64 + 1) & mask) as i64; }
        c.effect_table[idx] = v; c.effect_table_used += 1;
    }
}
fn check_effect_insert(p: Program&, c: Checker&, key: u64) -> bool {
    if (c.effect_table_used + 1) * 2 >= c.effect_table.len {
        var count = CHECK_INITIAL_BUCKETS;
        while count <= (c.effect_table_used + 1) * 2 { count <<= 1; }
        check_effect_rehash(p, c, count);
    }
    let mask = (c.effect_table.len - 1) as u64;
    var idx = check_effect_slot(key, mask);
    var first_tomb = -1;
    loop {
        let v = c.effect_table[idx];
        if v == key { return false; }
        if v == 0 {
            let target = if first_tomb >= 0 { first_tomb } else { idx };
            c.effect_table[target] = key;
            if first_tomb < 0 { c.effect_table_used += 1; }
            return true;
        }
        if v == 15 && first_tomb < 0 { first_tomb = idx; }
        idx = ((idx as u64 + 1) & mask) as i64;
    }
}
fn check_effect_remove(c: Checker&, function_node: i64, root: i64, kind: i64) {
    let key = check_effect_key(function_node, root, kind);
    let mask = (c.effect_table.len - 1) as u64;
    var idx = check_effect_slot(key, mask);
    loop {
        let v = c.effect_table[idx];
        if v == 0 { return; }
        if v == key {
            c.effect_table[idx] = 15;
            c.eff_fn0 = -1; c.eff_fn1 = -1;
            return;
        }
        idx = ((idx as u64 + 1) & mask) as i64;
    }
}
fn check_note_effect(p: Program&, c: Checker&, root: i64, kind: i64) {
    let function_node = c.function_node;
    if function_node < 0 || root < 0 { return; }
    // Effects on a function's own non-parameter locals are never read by callers,
    // recursive rebind checks, or exit joins (which skip variables born inside the body).
    let rs: const Symbol& = p.symbols[root];
    if rs.owner == function_node && (rs.flags & S_PARAMETER) == 0 { return; }
    if c.eff_fn0 == function_node && c.eff_root0 == root && c.eff_kind0 == kind { return; }
    if c.eff_fn1 == function_node && c.eff_root1 == root && c.eff_kind1 == kind { return; }
    if c.effect_lists.len <= function_node { c.effect_lists.resize(function_node + 1, CheckEffectList {}); }
    let cnt = c.effect_lists[function_node].count as i64;
    if cnt <= 16 {
        var at = c.effect_lists[function_node].first;
        while at >= 0 {
            let ef: const CheckEffect& = c.effects[at];
            if ef.root == root && ef.kind == kind {
                c.eff_fn1 = c.eff_fn0; c.eff_root1 = c.eff_root0; c.eff_kind1 = c.eff_kind0;
                c.eff_fn0 = function_node; c.eff_root0 = root; c.eff_kind0 = kind;
                return;
            }
            at = ef.next;
        }
        if cnt == 16 {
            var promote = c.effect_lists[function_node].first;
            while promote >= 0 {
                let ef: const CheckEffect& = c.effects[promote];
                check_effect_insert(p, c, check_effect_key(function_node, ef.root, ef.kind));
                promote = ef.next;
            }
            check_effect_insert(p, c, check_effect_key(function_node, root, kind));
        }
    } else if !check_effect_insert(p, c, check_effect_key(function_node, root, kind)) {
        c.eff_fn1 = c.eff_fn0; c.eff_root1 = c.eff_root0; c.eff_kind1 = c.eff_kind0;
        c.eff_fn0 = function_node; c.eff_root0 = root; c.eff_kind0 = kind;
        return;
    }
    let id = c.effects.len;
    c.effects.push(CheckEffect { function_node: function_node, root: root, kind: kind });
    let last = c.effect_lists[function_node].last;
    if last < 0 { c.effect_lists[function_node].first = id; } else { c.effects[last].next = id; }
    c.effect_lists[function_node].last = id;
    c.effect_lists[function_node].count = (cnt + 1) as i32;
    c.eff_fn1 = c.eff_fn0; c.eff_root1 = c.eff_root0; c.eff_kind1 = c.eff_kind0;
    c.eff_fn0 = function_node; c.eff_root0 = root; c.eff_kind0 = kind;
}
fn check_global_use(p: Program&, c: Checker&, symbol: i64, token: i64) -> bool {
    if symbol < 0 || (p.symbols[symbol].flags & S_GLOBAL) == 0 { return true; }
    let vi = check_variable_index(c, symbol);
    if vi >= 0 && c.variables[vi].global_initialized { return true; }
    // Only pending globals need a cached use obligation: initialization is
    // monotone, unlike a function's flow-assignment snapshots.
    check_note_effect(p, c, symbol, 7);
    if !c.initializing_globals { return true; }
    diagnose(p, token, "global value is used before its initialization"); return false;
}
// from_bytes verifies every index and bound type anywhere inside its element
// type against that type's named array length (§3.11), which reads the global
// holding the array.
fn check_from_bytes_indices(p: Program&, c: Checker&, ty: i64, token: i64) {
    if ty < 0 { return; }
    p.type_scan_stamp += 1; let stamp = p.type_scan_stamp;
    if p.type_scan_marks.len < p.types.len { p.type_scan_marks.resize(p.types.len, 0); }
    var work: i64[>..] = [ty]; p.type_scan_marks[ty] = stamp; var scanned = 0;
    while scanned < work.len {
        let current = work[scanned]; scanned += 1;
        let t: const Type& = p.types[current];
        if t.kind == TY_INT && t.index_type >= 0 && t.pool >= 0 {
            var named = t.pool;
            if p.symbols[named].component_owner >= 0 { named = p.symbols[named].component_owner; }
            check_global_use(p, c, named, token);
        }
        if (t.kind == TY_ARRAY || t.kind == TY_SLICE || t.kind == TY_REF) && t.element >= 0 && p.type_scan_marks[t.element] != stamp {
            p.type_scan_marks[t.element] = stamp; work.push(t.element);
        }
        if t.kind == TY_STRUCT || t.kind == TY_ENUM || t.kind == TY_TUPLE {
            var part = t.first;
            while part >= 0 {
                let child = p.nodes[part].type_id;
                if child >= 0 && (p.nodes[part].flags & F_PAD) == 0 && p.type_scan_marks[child] != stamp {
                    p.type_scan_marks[child] = stamp; work.push(child);
                }
                part = p.nodes[part].next;
            }
        }
    }
}

fn check_primitive_token(kind: i64) -> i64 {
    if kind == T_TBOOL { return TYPE_BOOL; }
    if kind == T_TI8 { return TYPE_I8; }
    if kind == T_TI16 { return TYPE_I16; }
    if kind == T_TI32 { return TYPE_I32; }
    if kind == T_TI64 || kind == T_TVARINT { return TYPE_I64; }
    if kind == T_TU8 { return TYPE_U8; }
    if kind == T_TU16 { return TYPE_U16; }
    if kind == T_TU32 { return TYPE_U32; }
    if kind == T_TU64 { return TYPE_U64; }
    if kind == T_TF32 { return TYPE_F32; }
    if kind == T_TF64 { return TYPE_F64; }
    return -1;
}
// A literal parameter named as a value (upstream §7.7).
fn check_literal_parameter(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    return n.kind == N_NAME && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_LITERAL) != 0;
}
fn check_note_literal_use(c: Checker&, symbol: i64, type_id: i64) {
    for entry in c.literal_uses { if entry.symbol == symbol && entry.type_id == type_id { return; } }
    c.literal_uses.push(CheckLiteralUse { symbol: symbol, type_id: type_id });
}
fn check_binding_same(p: Program&, a: i64, b: i64) -> bool {
    if a >= 0 && b >= 0 && p.types[a].kind == TY_FN && p.types[b].kind == TY_FN && p.types[a].declaration != p.types[b].declaration { return false; }
    return check_same_type(p, a, b);
}
fn check_find_binding(c: Checker&, bindings: CheckList&, parameter: i64) -> i64 {
    var item = bindings.first;
    for index in 0..bindings.count {
        let binding = c.binding_work[item];
        if binding.parameter == parameter { return item; }
        item = binding.next;
    }
    return -1;
}
fn check_bind_generic(p: Program&, c: Checker&, parameter: i64, value: i64, bindings: CheckList&) -> bool {
    let item = check_find_binding(c, bindings, parameter);
    if item >= 0 { return check_binding_same(p, c.binding_work[item].value, value); }
    check_binding_push(c, bindings, TypeBinding { parameter: parameter, value: value }); return true;
}
recursive fn check_unify(p: Program&, c: Checker&, formal: i64, actual: i64, bindings: CheckList&) -> bool {
    if formal < 0 || actual < 0 { return true; }
    if formal == actual && !check_has_generic(p, formal, 0) { return true; }
    let fk = p.types[formal].kind; let ak = p.types[actual].kind;
    // Concrete copying destinations use argument conversion. A slice cannot
    // infer an unbound array element type or construct a fixed array.
    if fk == TY_ARRAY && p.types[formal].array_kind != A_FIXED && ak == TY_SLICE {
        let concrete = check_substitute(p, c, formal, bindings);
        if !check_has_generic(p, concrete, 0) { return true; }
    }
    let a_elem = p.types[actual].element;
    if ak == TY_ARRAY && a_elem < 0 || ak == TY_REF && a_elem == TYPE_VOID { return true; }
    if fk == TY_GENERIC {
        let f_decl = p.types[formal].declaration;
        if check_find_binding(c, bindings, f_decl) >= 0 { return true; }
        return check_bind_generic(p, c, f_decl, actual, bindings);
    }
    if ak == TY_REF && fk != TY_REF { return check_unify(p, c, formal, a_elem, bindings); }
    let f_elem = p.types[formal].element;
    if fk == TY_REF && ak != TY_REF { return check_unify(p, c, f_elem, actual, bindings); }
    if fk == TY_ARRAY || fk == TY_SLICE || fk == TY_REF {
        if fk != ak && !(fk == TY_SLICE && ak == TY_ARRAY) { return false; }
        if fk == TY_ARRAY && p.types[formal].array_kind == A_FIXED && p.types[formal].count != p.types[actual].count { return false; }
        return check_unify(p, c, f_elem, a_elem, bindings);
    }
    if (fk == TY_STRUCT || fk == TY_ENUM) && (ak == TY_STRUCT || ak == TY_ENUM) {
        var fp = formal; var ap = actual;
        if fk == TY_STRUCT && p.types[formal].pool >= 0 { fp = p.types[formal].pool; }
        if ak == TY_STRUCT && p.types[actual].pool >= 0 { ap = p.types[actual].pool; }
        var fd = p.types[fp].declaration; var ad = p.types[ap].declaration;
        if fd >= 0 && node_origin(p, fd) >= 0 { fd = node_origin(p, fd); }
        if ad >= 0 && node_origin(p, ad) >= 0 { ad = node_origin(p, ad); }
        if fd != ad { return false; }
        var argument = p.types[fp].arguments; var other = p.types[ap].arguments;
        while argument >= 0 && other >= 0 {
            if !check_unify(p, c, p.nodes[argument].type_id, p.nodes[other].type_id, bindings) { return false; }
            argument = p.nodes[argument].next; other = p.nodes[other].next;
        }
        return argument < 0 && other < 0;
    }
    if fk == TY_FN && ak == TY_FN {
        var fp = p.types[formal].first; var ap = p.types[actual].first;
        while fp >= 0 && ap >= 0 {
            if !check_unify(p, c, p.nodes[fp].type_id, p.nodes[ap].type_id, bindings) { return false; }
            fp = p.nodes[fp].next; ap = p.nodes[ap].next;
        }
        return fp < 0 && ap < 0 && check_unify(p, c, f_elem, a_elem, bindings);
    }
    return true;
}
recursive fn check_substitute(p: Program&, c: Checker&, ty: i64, bindings: CheckList&) -> i64 {
    if ty < 0 || bindings.count == 0 { return ty; }
    let t = p.types[ty];
    if t.kind == TY_GENERIC {
        for b_index in 0..bindings.count { let b = check_binding_at(c, bindings, b_index); if b.parameter == t.declaration { return b.value; } }
        return ty;
    }
    if t.kind == TY_ARRAY || t.kind == TY_SLICE || t.kind == TY_REF {
        let element = check_substitute(p, c, t.element, bindings);
        if element == t.element { return ty; }
        if t.kind == TY_ARRAY {
            var copy = t; copy.element = element;
            if t.array_kind == A_FIXED && t.count >= 0 { copy.size = t.count * p.types[element].size; if copy.size == 0 { copy.size = 1; } copy.align = p.types[element].align; }
            if t.array_kind == A_LIMITED && t.count >= 0 { var slots = t.count; if slots == 0 { slots = 1; } copy.size = t.length_storage + slots * p.types[element].size; }
            if element >= 0 { return intern_type(p, copy); }
            return add_type(p, copy);
        }
        // A slice is interned like a written one, so a substituted const u8[:]
        // is the string type itself.
        if t.kind == TY_SLICE { return check_type(p, TY_SLICE, element, t.count, t.declaration, t.flags); }
        // T? makes a reference type nullable while preserving its storage
        // form. T& exposes the loaded reference held in T (§3.8).
        if t.length_storage < 0 && p.types[element].kind == TY_REF {
            var reference = element;
            if (t.flags & TF_OPTIONAL) == 0 { reference = check_loaded_type(p, reference); }
            var copy = p.types[reference];
            copy.flags |= t.flags & (TF_CONST | TF_OPTIONAL);
            if copy.flags == p.types[reference].flags { return reference; }
            return intern_type(p, copy);
        }
        var copy = t; copy.element = element; return intern_type(p, copy);
    }
    if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        var nominal = ty;
        if t.kind == TY_STRUCT && t.pool >= 0 { nominal = t.pool; }
        let instance = p.types[nominal];
        if instance.arguments >= 0 {
            var argument = instance.arguments; var first = -1; var last = -1; var changed = false;
            while argument >= 0 {
                let old = p.nodes[argument]; let value = check_substitute(p, c, old.type_id, bindings);
                if value != old.type_id { changed = true; }
                let copy = new_node(p, N_TYPE_ARG, old.token); p.nodes[copy].type_id = value as i32;
                if first < 0 { first = copy; } else { p.nodes[last].next = copy as i32; }
                last = copy; argument = old.next;
            }
            if changed {
                let declaration = node_origin(p, instance.declaration);
                if declaration < 0 { return ty; }
                var result = check_nominal_instance(p, c, declaration, first, p.nodes[instance.declaration].token);
                if result < 0 { return result; }
                if nominal != ty {
                    var variant = p.types[result].first;
                    while variant >= 0 { if same_name(p, p.nodes[variant].token, p.nodes[t.declaration].token) { result = p.nodes[variant].type_id; break; } variant = p.nodes[variant].next; }
                } else if (t.flags & F_VARIABLE_MODE) != 0 { result = check_variable_enum_type(p, c, result); }
                if (t.flags & TF_CONST) != 0 { result = check_const_type(p, result); }
                return result;
            }
        }
    }
    if t.kind == TY_FN {
        for b_index in 0..bindings.count { let b = check_binding_at(c, bindings, b_index); if b.parameter == t.declaration { return b.value; } }
    }
    if t.kind == TY_TUPLE {
        var first = -1; var last = -1; var part = t.first;
        while part >= 0 {
            let id = new_node(p, N_TYPE_ARG, p.nodes[part].token);
            let sty = check_substitute(p, c, p.nodes[part].type_id, bindings); p.nodes[id].type_id = sty as i32;
            if first < 0 { first = id; } else { p.nodes[last].next = id as i32; }
            last = id; part = p.nodes[part].next;
        }
        return add_type(p, Type { kind: TY_TUPLE, count: t.count, first: first, size: t.size, align: t.align });
    }
    return ty;
}
fn check_clone_node(p: Program&, c: Checker&, node: i64) -> Node {
    if c.clone_reparse { return c.reparse_nodes[node]; }
    if c.clone_syntax && node < c.syntax_lookup.len && c.syntax_lookup[node] >= 0 { return c.syntax_nodes[c.syntax_lookup[node] as i64]; }
    return p.nodes[node];
}
fn check_function_syntax(p: Program&, c: Checker&, function_node: i64) {
    if function_node < c.syntax_lookup.len && c.syntax_lookup[function_node] >= 0 { return; }
    let n: const Node& = p.nodes[function_node]; var preserve = c.optional_globals;
    var original = function_node;
    while original >= 0 && !preserve {
        let f: const Node& = p.nodes[original]; let symbol = f.symbol;
        if f.kind == N_FUNCTION_VALUE { preserve = true; }
        if symbol >= 0 {
            let s: const Symbol& = p.symbols[symbol];
            if s.owner >= 0 || s.scope > 0 && c.scopes[s.scope].namespace_node < 0 { preserve = true; }
        }
        original = node_origin(p, original);
    }
    var parameter = n.first;
    while parameter >= 0 && !preserve {
        let ty = p.nodes[parameter].type_id;
        if ty >= 0 && (p.types[ty].kind == TY_FN ||
            (p.types[ty].kind == TY_SLICE || p.types[ty].kind == TY_REF) && (p.types[ty].flags & TF_CONST) == 0) {
            preserve = true;
        }
        parameter = p.nodes[parameter].next;
    }
    if !preserve || n.right < 0 { return; }
    // For clean top-level `{ ... }` functions, record the opening brace token instead of
    // eagerly snapshotting the entire AST; re-parse on demand only if actually specialized.
    if p.diagnostics.len == 0 && n.kind == N_FUNCTION && node_origin(p, function_node) < 0 &&
       (n.flags & (F_SYNTHETIC | F_DEFAULT | F_BROKEN)) == 0 && !library_node(p, function_node) {
        let sym = n.symbol as i64;
        if sym >= 0 && p.symbols[sym].owner < 0 {
            let sc = p.symbols[sym].scope;
            if sc == 0 || (sc > 0 && c.scopes[sc].namespace_node >= 0) {
                let body = n.right as i64;
                let bn: const Node& = p.nodes[body];
                if bn.kind == N_BLOCK && (bn.flags & F_BROKEN) == 0 &&
                   bn.token >= 0 && bn.token < p.tokens.len &&
                   (p.tokens[bn.token].kind == T_LCURLY || p.tokens[bn.token].kind == T_LAZY_BODY) {
                    let src = p.tokens[bn.token].source as i64;
                    if src < p.sources.len && bn.token >= p.sources[src].token_start && bn.token + 1 < p.sources[src].token_end {
                        if c.reparse_body_tok.len <= function_node { c.reparse_body_tok.resize(p.nodes.len, -1); }
                        c.reparse_body_tok[function_node] = bn.token;
                        return;
                    }
                }
            }
        }
    }
    if c.syntax_lookup.len < p.nodes.len { c.syntax_lookup.resize(p.nodes.len, -1); }
    let fn_copy = p.nodes[function_node];
    c.syntax_lookup[function_node] = c.syntax_nodes.len as i32; c.syntax_nodes.push(fn_copy);
    if (fn_copy.flags & F_HAS_EXTRA) != 0 { node_copy_extra(p, -2 - function_node, function_node, fn_copy.flags); }
    let original_body = fn_copy.right;
    c.syntax_work.clear();
    c.syntax_work.push(original_body);
    while c.syntax_work.len > 0 {
        let node = c.syntax_work.pop() as i64; if node < 0 { continue; }
        if c.syntax_lookup.len <= node { c.syntax_lookup.resize(p.nodes.len, -1); }
        if c.syntax_lookup[node] >= 0 { continue; }
        let value = p.nodes[node]; c.syntax_lookup[node] = c.syntax_nodes.len as i32; c.syntax_nodes.push(value);
        if (value.flags & F_HAS_EXTRA) != 0 { node_copy_extra(p, -2 - node, node, value.flags); }
        if value.kind == N_IMPORT { continue; }
        if value.first >= 0 { c.syntax_work.push(value.first); }
        if value.left >= 0 { c.syntax_work.push(value.left); }
        if value.right >= 0 { c.syntax_work.push(value.right); }
        if value.third >= 0 { c.syntax_work.push(value.third); }
        if value.next >= 0 { c.syntax_work.push(value.next); }
    }
}
fn check_ensure_syntax_body(p: Program&, c: Checker&, original: i64) -> i64, bool {
    if original < c.syntax_lookup.len && c.syntax_lookup[original] >= 0 {
        return c.syntax_nodes[c.syntax_lookup[original] as i64].right as i64, false;
    }
    if original < c.reparse_body_tok.len && c.reparse_body_tok[original] >= 0 {
        if original < c.reparse_body_node.len && c.reparse_body_node[original] >= 0 {
            return c.reparse_body_node[original] as i64, true;
        }
        let open = c.reparse_body_tok[original] as i64;
        var ns_tok: i64 = -1;
        let sym = p.nodes[original].symbol as i64;
        if sym >= 0 {
            let sc = p.symbols[sym].scope;
            if sc > 0 && c.scopes[sc].namespace_node >= 0 {
                ns_tok = p.nodes[c.scopes[sc].namespace_node].token as i64;
            }
        }
        var rp = p;
        rp.nodes .= c.reparse_nodes;
        rp.node_extra_slots .= c.reparse_extra_slots;
        rp.node_extra_direct .= c.reparse_extra_direct;
        rp.node_extras .= c.reparse_extras;
        rp.node_extra_neg = 0;
        let reparsed = parse_reparse_function_body(rp, open, ns_tok);
        if c.reparse_body_node.len <= original { c.reparse_body_node.resize(original + 1, -1); }
        c.reparse_body_node[original] = reparsed as i32;
        return reparsed, true;
    }
    return p.nodes[original].right as i64, false;
}
recursive fn check_clone(p: Program&, c: Checker&, node: i64, bindings: CheckList&) -> i64 {
    if node < 0 { return -1; }
    if c.expanding {
        c.expansion_nodes += 1;
        if c.expansion_nodes > p.expansion_limit {
            if c.expansion_nodes == p.expansion_limit + 1 {
                var message: u8[>..] = []; message.append("const for expansion exceeds "); message.format(p.expansion_limit); message.append(" generated nodes");
                diagnose(p, check_clone_node(p, c, node).token, message);
            }
            return -1;
        }
    }
    let saved_syntax = c.clone_syntax;
    let is_syntax_fn = !c.clone_reparse && node == c.syntax_function;
    if !c.clone_reparse && !c.syntax_reparse && node == c.syntax_body { c.clone_syntax = true; }
    var copy = check_clone_node(p, c, node);
    if is_syntax_fn { copy.right = c.syntax_body as i32; }
    if copy.type_id >= 12 && bindings.count > 0 && copy.kind != N_FUNCTION && copy.kind != N_FUNCTION_VALUE {
        copy.type_id = check_substitute(p, c, copy.type_id, bindings) as i32;
    }
    var extra = NodeExtra {};
    if (copy.flags & F_HAS_EXTRA) != 0 {
        if c.clone_reparse {
            extra = c.reparse_extras[c.reparse_extra_direct[node] - 1];
        } else {
            let saved = c.clone_syntax && node < c.syntax_lookup.len && c.syntax_lookup[node] >= 0;
            extra = node_extra_get(p, if saved { -2 - node } else { node });
        }
        if extra.coerced_type >= 12 && bindings.count > 0 { extra.coerced_type = check_substitute(p, c, extra.coerced_type, bindings) as i32; }
        extra.captures = -1;
    }
    if copy.kind == N_PARAM && bindings.count > 0 {
        var bi = bindings.first;
        while bi >= 0 {
            let binding: const TypeBinding& = c.binding_work[bi];
            if binding.parameter == node { copy.type_id = binding.value as i32; }
            bi = binding.next;
        }
    }
    let resolved_symbol = copy.symbol;
    copy.symbol = -1; copy.scope = -1; copy.flags &= ~(F_CHECKED | F_REACHABLE | F_CAPTURE | F_RETURNS | F_DIVERGES | F_RETURN_MOVE);
    if copy.kind == N_FUNCTION || copy.kind == N_FUNCTION_VALUE { copy.type_id = -1; }
    if copy.kind == N_RECORD && resolved_symbol >= 0 && resolved_symbol < p.nodes.len && p.nodes[resolved_symbol].kind == N_VARIANT { copy.symbol = resolved_symbol; }
    if copy.kind == N_CALL && resolved_symbol >= 0 && ((copy.flags & F_SYNTHETIC) != 0 || (p.symbols[resolved_symbol].flags & S_BUILTIN) != 0) { copy.symbol = resolved_symbol; copy.flags |= F_SYNTHETIC; }
    let old_first = copy.first; let old_left = copy.left; let old_right = copy.right; var old_third = copy.third;
    if copy.kind == N_CALL && (copy.flags & F_DISPATCH) != 0 { old_third = -1; copy.flags &= ~F_DISPATCH; copy.aux = -1; }
    copy.first = -1; copy.last = -1; copy.left = -1; copy.right = -1; copy.third = -1; copy.next = -1;
    let id = p.nodes.len; p.nodes.push(copy);
    if (copy.flags & F_HAS_EXTRA) != 0 { node_extra_put(p, id, extra); }
    var child = old_first;
    while child >= 0 { append_child(p, id, check_clone(p, c, child, bindings)); child = check_clone_node(p, c, child).next; }
    if old_left >= 0 { let cl_left = check_clone(p, c, old_left, bindings); p.nodes[id].left = cl_left as i32; }
    if copy.kind == N_RECORD { p.nodes[id].right = old_right; }
    else if old_right >= 0 {
        let saved_rp = c.clone_reparse;
        if is_syntax_fn && c.syntax_reparse { c.clone_reparse = true; }
        let cl_right = check_clone(p, c, old_right, bindings);
        c.clone_reparse = saved_rp;
        p.nodes[id].right = cl_right as i32;
    }
    if old_third >= 0 { let cl_third = check_clone(p, c, old_third, bindings); p.nodes[id].third = cl_third as i32; }
    if c.expanding && c.expansion_nodes > p.expansion_limit { c.clone_syntax = saved_syntax; return id; }
    // left and third may own lists (function results and generic parameters).
    if copy.kind == N_FUNCTION || copy.kind == N_FUNCTION_VALUE || copy.kind == N_TYPE_FN || copy.kind == N_CONST_FOR {
        var old = old_left; var tail: i64 = p.nodes[id].left;
        if old >= 0 { old = check_clone_node(p, c, old).next; }
        while old >= 0 {
            let item = check_clone(p, c, old, bindings); if item < 0 || tail < 0 { break; }
            p.nodes[tail].next = item as i32; tail = item; old = check_clone_node(p, c, old).next;
        }
    }
    if copy.kind == N_FUNCTION || copy.kind == N_STRUCT || copy.kind == N_ENUM {
        var old = old_third; var tail: i64 = p.nodes[id].third;
        if old >= 0 { old = check_clone_node(p, c, old).next; }
        while old >= 0 {
            let item = check_clone(p, c, old, bindings); if item < 0 || tail < 0 { break; }
            p.nodes[tail].next = item as i32; tail = item; old = check_clone_node(p, c, old).next;
        }
    }
    if copy.kind == N_VARIABLE {
        var old = old_right; var tail: i64 = p.nodes[id].right;
        if old >= 0 { old = check_clone_node(p, c, old).next; }
        while old >= 0 {
            let item = check_clone(p, c, old, bindings); if item < 0 || tail < 0 { break; }
            p.nodes[tail].next = item as i32; tail = item; old = check_clone_node(p, c, old).next;
        }
    }
    c.clone_syntax = saved_syntax; return id;
}

struct CheckConstant {
    valid: bool = false, value: i64 = 0, type_id: i64 = TYPE_I64,
    literal: bool = false, extent_fixed: bool = false,
}
fn check_constant_wrap(value: i64, type_id: i64) -> i64 {
    let bits = check_integer_bits(type_id);
    if bits >= 64 { return value; }
    let mask = (1 << bits) - 1; let wrapped = value & mask;
    if !check_unsigned(type_id) && (wrapped & (1 << (bits - 1))) != 0 { return wrapped | ~mask; }
    return wrapped;
}
fn check_constant_above_i64(p: Program&, c: Checker&, node: i64) -> bool {
    let constant = check_constant(p, c, node, 0);
    return constant.valid && constant.type_id == TYPE_U64 && constant.value < 0;
}
fn check_constant_negative(p: Program&, c: Checker&, node: i64) -> bool {
    let constant = check_constant(p, c, node, 0);
    if constant.valid { return constant.type_id != TYPE_U64 && constant.value < 0; }
    let flex = check_flex_integer(p, c, node);
    return flex.valid && flex.minimum < 0;
}
fn check_constant_fits(value: CheckConstant, type_id: i64) -> bool {
    if value.type_id == TYPE_U64 && value.value < 0 { return type_id == TYPE_U64; }
    return value.value >= check_min(type_id) && (type_id == TYPE_U64 || value.value <= check_max(type_id));
}
recursive fn check_constant_extent(p: Program&, c: Checker&, node: i64, capacity: bool, depth: i64) -> CheckConstant {
    if node < 0 || depth > 64 || p.nodes[node].kind != N_NAME { return CheckConstant {}; }
    let n = p.nodes[node]; var symbol: i64 = n.symbol; if symbol < 0 { symbol = check_lookup_name(p, c, node); }
    if symbol < 0 || (p.symbols[symbol].flags & S_GLOBAL) == 0 { return CheckConstant {}; }
    let declaration = p.symbols[symbol].node;
    if declaration < 0 { return CheckConstant {}; }
    let d = p.nodes[declaration];
    if d.kind != N_VARIABLE || (d.flags & (F_REFERENCE | F_REUSABLE)) != 0 || check_list_count(p, d.first) > 1 { return CheckConstant {}; }
    if d.left >= 0 {
        let syntax = p.nodes[d.left];
        if syntax.kind == N_TYPE_ARRAY && syntax.right >= 0 && (capacity && syntax.integer == A_LIMITED || !capacity && syntax.integer == A_FIXED) {
            var extent = check_constant(p, c, syntax.right, depth + 1); extent.type_id = TYPE_I64; extent.literal = false; extent.extent_fixed = true; return extent;
        }
        return CheckConstant {};
    }
    if d.right < 0 { return CheckConstant {}; }
    let init = p.nodes[d.right];
    if init.kind == N_NAME {
        let extent = check_constant_extent(p, c, d.right, capacity, depth + 1);
        if (d.flags & F_VAR) != 0 && !extent.extent_fixed { return CheckConstant {}; }
        return extent;
    }
    if capacity { return CheckConstant {}; }
    if init.kind == N_STRING {
        if (d.flags & F_VAR) != 0 { return CheckConstant {}; }
        return CheckConstant { valid: true, value: p.tokens[init.token].text_len };
    }
    if init.kind == N_ARRAY || init.kind == N_FILL {
        if init.third >= 0 { return CheckConstant {}; }
        var fixed = false;
        if init.type_id >= 0 { fixed = p.types[init.type_id].kind == TY_ARRAY && p.types[init.type_id].array_kind == A_FIXED; }
        else if init.first < 0 { fixed = true; }
        else { let element = p.nodes[init.first]; fixed = element.kind == N_INTEGER || element.kind == N_BOOL || element.kind == N_FLOAT || element.kind == N_STRING; }
        if (d.flags & F_VAR) != 0 && !fixed { return CheckConstant {}; }
        if init.right >= 0 { var extent = check_constant(p, c, init.right, depth + 1); extent.type_id = TYPE_I64; extent.literal = false; extent.extent_fixed = fixed; return extent; }
        return CheckConstant { valid: true, value: check_list_count(p, init.first), extent_fixed: fixed };
    }
    return CheckConstant {};
}
recursive fn check_constant(p: Program&, c: Checker&, node: i64, depth: i64, const_only: bool = false) -> CheckConstant {
    if node < 0 || depth > 64 { return CheckConstant {}; }
    let kind = p.nodes[node].kind;
    if kind == N_INTEGER || kind == N_BOOL {
        let flags = p.nodes[node].flags; let n_ty = p.nodes[node].type_id;
        var type_id = TYPE_I64; if (flags & F_UNSIGNED) != 0 { type_id = TYPE_U64; }
        if n_ty >= 0 {
            let num = check_numeric_value_type(p, n_ty);
            if check_integer(num) { type_id = num; }
        }
        return CheckConstant { valid: true, value: p.nodes[node].integer, type_id: type_id, literal: true };
    }
    if kind == N_NAME {
        var symbol: i64 = p.nodes[node].symbol; if symbol < 0 { symbol = check_lookup_name(p, c, node); }
        if symbol >= 0 && (p.symbols[symbol].flags & S_MUTABLE) == 0 {
            let declaration = p.symbols[symbol].node;
            if declaration >= 0 && p.nodes[declaration].kind == N_VARIABLE && (!const_only || (p.nodes[declaration].flags & F_CONST) != 0) {
                var value = check_constant(p, c, p.nodes[declaration].right, depth + 1, const_only);
                let annotation = p.nodes[declaration].left;
                if value.valid && annotation >= 0 {
                    let type_id = check_numeric_value_type(p, check_resolve_type(p, c, annotation));
                    if !check_integer(type_id) { return CheckConstant {}; }
                    let complement = check_complement_input(p, c, p.nodes[declaration].right);
                    if complement.valid && complement.value <= check_max(type_id) { value.value = check_constant_wrap(~complement.value, type_id); value.type_id = type_id; }
                    if !check_constant_fits(value, type_id) { return CheckConstant {}; }
                    value.type_id = type_id;
                }
                value.literal = false; return value;
            }
        }
        return CheckConstant {};
    }
    if kind == N_CAST && (p.nodes[node].flags & F_SYNTHETIC) != 0 {
        let n_left = p.nodes[node].left;
        let destination = check_numeric_value_type(p, check_resolve_type(p, c, p.nodes[node].right));
        if check_integer(destination) {
            var value = check_constant(p, c, n_left, depth + 1, const_only);
            let complement = check_complement_input(p, c, n_left);
            if complement.valid && complement.value <= check_max(destination) { value = CheckConstant { valid: true, value: check_constant_wrap(~complement.value, destination), type_id: destination }; }
            if value.valid && check_constant_fits(value, destination) { value.type_id = destination; value.literal = false; return value; }
        }
        return CheckConstant {};
    }
    if kind == N_MEMBER {
        if const_only { return CheckConstant {}; }
        let tok = p.nodes[node].token;
        if token_is(p, tok, "len") || token_is(p, tok, "cap") { return check_constant_extent(p, c, p.nodes[node].left, token_is(p, tok, "cap"), depth + 1); }
        return CheckConstant {};
    }
    if kind == N_CALL {
        if const_only { return CheckConstant {}; }
        let sym = p.nodes[node].symbol;
        if sym >= 0 && (p.symbols[sym].flags & S_BUILTIN) != 0 {
            let builtin = p.symbols[sym].index;
            if builtin == 21 || builtin == 22 { return check_constant_extent(p, c, p.nodes[node].first, builtin == 22, depth + 1); }
        }
        return CheckConstant {};
    }
    if kind == N_UNARY {
        let op = p.nodes[node].integer;
        let a = check_constant(p, c, p.nodes[node].left, depth + 1, const_only); if !a.valid { return a; }
        if op == T_MINUS {
            if a.type_id == TYPE_U64 && a.value == -9223372036854775808 && a.literal { return CheckConstant { valid: true, value: a.value, type_id: TYPE_I64, literal: true }; }
            if check_unsigned(a.type_id) || a.value == -9223372036854775808 { return CheckConstant {}; }
            let value = -a.value;
            if value < check_min(a.type_id) || value > check_max(a.type_id) { return CheckConstant {}; }
            return CheckConstant { valid: true, value: value, type_id: a.type_id, literal: a.literal };
        }
        if op == T_BITNOT { return CheckConstant { valid: true, value: check_constant_wrap(~a.value, a.type_id), type_id: a.type_id, literal: a.literal }; }
        if op == T_NOT { var value = 0; if a.value == 0 { value = 1; } return CheckConstant { valid: true, value: value }; }
        return CheckConstant {};
    }
    if kind == N_BINARY {
        let n_left = p.nodes[node].left; let n_right = p.nodes[node].right; let op = p.nodes[node].integer;
        let a = check_constant(p, c, n_left, depth + 1, const_only); if !a.valid { return CheckConstant {}; }
        let b = check_constant(p, c, n_right, depth + 1, const_only); if !b.valid { return CheckConstant {}; }
        var x = a.value; var y = b.value; var type_id = a.type_id;
        if op != T_SHL && op != T_SHR && a.type_id != b.type_id {
            var adapted = false;
            if b.literal {
                let w = check_width_constant(p, c, n_right, a.type_id);
                if w.valid { type_id = a.type_id; y = w.value; adapted = true; }
                else if check_constant_fits(b, a.type_id) { type_id = a.type_id; adapted = true; }
            }
            if !adapted && a.literal {
                let w = check_width_constant(p, c, n_left, b.type_id);
                if w.valid { type_id = b.type_id; x = w.value; adapted = true; }
                else if check_constant_fits(a, b.type_id) { type_id = b.type_id; adapted = true; }
            }
            if !adapted {
                let ab = check_integer_bits(a.type_id); let bb = check_integer_bits(b.type_id);
                if ab < bb && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(b.type_id)) { type_id = b.type_id; }
                else if bb < ab && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(a.type_id)) { type_id = a.type_id; }
                else { return CheckConstant {}; }
            }
        }
        var value = 0;
        if op == T_PLUS || op == T_MINUS || op == T_MUL {
            if !check_unsigned(type_id) {
                if op == T_PLUS && (y > 0 && x > 9223372036854775807 - y || y < 0 && x < -9223372036854775808 - y) { return CheckConstant {}; }
                if op == T_MINUS && (y < 0 && x > 9223372036854775807 + y || y > 0 && x < -9223372036854775808 + y) { return CheckConstant {}; }
                if op == T_MUL && x != 0 && y != 0 {
                    if x == -1 && y == -9223372036854775808 || y == -1 && x == -9223372036854775808 { return CheckConstant {}; }
                    if x > 0 && y > 0 && x > 9223372036854775807 / y || x > 0 && y < 0 && y < -9223372036854775808 / x || x < 0 && y > 0 && x < -9223372036854775808 / y || x < 0 && y < 0 && x < 9223372036854775807 / y { return CheckConstant {}; }
                }
            }
            if op == T_PLUS { value = ((x as! u64) + (y as! u64)) as! i64; }
            else if op == T_MINUS { value = ((x as! u64) - (y as! u64)) as! i64; }
            else { value = ((x as! u64) * (y as! u64)) as! i64; }
            if check_unsigned(type_id) { value = check_constant_wrap(value, type_id); }
            else if value < check_min(type_id) || value > check_max(type_id) { return CheckConstant {}; }
        } else if op == T_DIV || op == T_MOD {
            if y == 0 { return CheckConstant {}; }
            if check_unsigned(type_id) {
                if op == T_DIV { value = ((x as! u64) / (y as! u64)) as! i64; } else { value = ((x as! u64) % (y as! u64)) as! i64; }
            } else if x == -9223372036854775808 && y == -1 {
                if op == T_DIV { return CheckConstant {}; } value = 0;
            } else { if op == T_DIV { value = x / y; } else { value = x % y; } }
        } else if op == T_BITAND { value = x & y; }
        else if op == T_BITOR { value = x | y; }
        else if op == T_XOR { value = x ^ y; }
        else if op == T_SHL || op == T_SHR {
            let count = y & (check_integer_bits(type_id) - 1);
            if op == T_SHL { value = ((x as! u64) << count) as! i64; }
            else if check_unsigned(type_id) { value = ((x as! u64) >> count) as! i64; } else { value = x >> count; }
            value = check_constant_wrap(value, type_id);
        } else {
            var truth = false;
            if op == T_EQ { truth = x == y; }
            else if op == T_NEQ { truth = x != y; }
            else if op == T_LT { if check_unsigned(type_id) { truth = (x as! u64) < (y as! u64); } else { truth = x < y; } }
            else if op == T_LTEQ { if check_unsigned(type_id) { truth = (x as! u64) <= (y as! u64); } else { truth = x <= y; } }
            else if op == T_GT { if check_unsigned(type_id) { truth = (x as! u64) > (y as! u64); } else { truth = x > y; } }
            else if op == T_GTEQ { if check_unsigned(type_id) { truth = (x as! u64) >= (y as! u64); } else { truth = x >= y; } }
            else if op == T_ANDAND { truth = x != 0 && y != 0; }
            else if op == T_OROR { truth = x != 0 || y != 0; }
            else { return CheckConstant {}; }
            if truth { value = 1; } type_id = TYPE_I64;
        }
        return CheckConstant { valid: true, value: value, type_id: type_id, literal: a.literal && b.literal };
    }
    return CheckConstant {};
}

fn check_tuple(p: Program&, first: i64) -> i64 {
    if first < 0 { return TYPE_VOID; }
    if p.nodes[first].next < 0 { return p.nodes[first].type_id; }
    var size = 0; var align = 1; var count = 0; var part = first;
    while part >= 0 {
        let ty = p.nodes[part].type_id;
        if ty >= 0 { size += p.types[ty].size; if p.types[ty].align > align { align = p.types[ty].align; } }
        count += 1; part = p.nodes[part].next;
    }
    return add_type(p, Type { kind: TY_TUPLE, count: count, first: first, size: size, align: align });
}
fn check_ensure_generics(p: Program&, c: Checker&, declaration: i64) {
    var param = p.nodes[declaration].third;
    while param >= 0 {
        if p.nodes[param].type_id < 0 { let ty = check_type(p, TY_GENERIC, -1, 0, param, 0); p.nodes[param].type_id = ty as i32; }
        let existing = check_lookup_scope(p, c, p.nodes[param].token, c.scope);
        if existing < 0 {
            if p.nodes[param].symbol < 0 { check_declare(p, c, param, c.scope); }
            else {
                // Each lexical layout scope binds the declaration's same
                // generic identity, even after an earlier instantiation.
                let binding = new_node(p, N_TYPE_PARAM, p.nodes[param].token);
                p.nodes[binding].type_id = p.nodes[param].type_id; check_declare(p, c, binding, c.scope);
            }
        } else if !check_same_type(p, p.symbols[existing].type_id, p.nodes[param].type_id) { diagnose(p, p.nodes[param].token, "duplicate generic parameter in this scope"); }
        param = p.nodes[param].next;
    }
}
fn check_push_type_chain(c: Checker&, declaration: i64) {
    // A queued pointee retains the ancestry of the field that named it.
    c.integer_work.push(CheckInteger { value: declaration, next: c.type_chain });
    c.type_chain = c.integer_work.len - 1;
}

fn check_defer_pointee(p: Program&, c: Checker&, type_id: i64, token: i64) {
    if type_id < 0 || c.type_build_depth == 0 { return; }
    let kind = p.types[type_id].kind;
    if kind == TY_STRUCT || kind == TY_ENUM || kind == TY_ARRAY {
        c.pointees.push(CheckPointee { type_id: type_id, token: token, chain: c.type_chain });
    }
}

recursive fn check_array_element(p: Program&, c: Checker&, element: i64, array_kind: i64, token: i64) {
    if element < 0 || check_has_generic(p, element, 0) { return; }
    // Validation reports a root owner's placement.
    if root_struct_type(p, element) { return; }
    if p.types[element].kind == TY_STRUCT || p.types[element].kind == TY_ENUM { check_layout_nominal(p, c, element); }
    if p.types[element].kind == TY_ARRAY && p.types[element].size < 0 { check_layout_deferred_array(p, c, element, token); }
    if check_has_generic(p, element, 0) { return; }
    let size_class = check_size_class(p, element, 0);
    if array_kind == A_FIXED || array_kind == A_LIMITED || array_kind == A_GROWSHRINK {
        if size_class != 0 { diagnose(p, token, "this array kind requires fixed-size elements"); }
    } else if array_kind == A_VAR || array_kind == A_GROW {
        if size_class == 2 { diagnose(p, token, "array elements cannot be resizable values"); }
    }
    if p.types[element].kind == TY_VOID || p.types[element].size == 0 && size_class == 0 || p.types[element].kind == TY_ARRAY && p.types[element].array_kind == A_FIXED && p.types[element].count == 0 {
        diagnose(p, token, "array elements require nonzero size");
    }
}

recursive fn check_resolve_type(p: Program&, c: Checker&, syntax: i64) -> i64 {
    if syntax < 0 { return -1; }
    if node_expansion_binding(p, syntax) == -3 {
        if p.nodes[syntax].first < 0 && (p.nodes[syntax].flags & F_VARIABLE_MODE) == 0 {
            var message: u8[>..] = []; message.append("const for binding "); message.append(token_text(p, p.nodes[syntax].token)); message.append(" is not a type");
            diagnose(p, p.nodes[syntax].token, message);
        } else { diagnose(p, p.nodes[syntax].token, "const for binding is not a type or cannot take type arguments"); }
        return -1;
    }
    if p.nodes[syntax].type_id >= 0 { return p.nodes[syntax].type_id; }
    let n_kind = p.nodes[syntax].kind; let n_left = p.nodes[syntax].left;
    let n_right = p.nodes[syntax].right; let n_third = p.nodes[syntax].third;
    let n_first = p.nodes[syntax].first; let n_tok = p.nodes[syntax].token;
    let n_flags = p.nodes[syntax].flags; let n_int = p.nodes[syntax].integer;
    var result = -1;
    if n_kind == N_TYPE_NAME || n_kind == N_NAME {
        if n_left >= 0 {
            let outer = check_resolve_type(p, c, n_left);
            if outer >= 0 && p.types[outer].kind == TY_ENUM {
                if p.types[outer].size == -1 { check_prepare_variants(p, outer); }
                else if c.type_indirections > 0 && c.type_build_depth > 0 { check_prepare_variants(p, outer); }
                else { check_layout_nominal(p, c, outer); }
                var variant = p.types[outer].first;
                while variant >= 0 {
                    if same_name(p, p.nodes[variant].token, n_tok) {
                        result = p.nodes[variant].type_id;
                        if c.type_indirections == 0 { check_layout_variant(p, c, result); }
                        break;
                    }
                    variant = p.nodes[variant].next;
                }
            }
            if result < 0 {
                var msg: u8[>..] = []; msg.append("unknown enum variant type: `"); msg.append(token_text(p, n_tok)); msg.push('`');
                if outer >= 0 && p.types[outer].kind == TY_ENUM {
                    msg.append(" on `"); diag_append_type(p, outer, msg); msg.push('`');
                    diag_suggest_member(p, p.types[outer].first, token_text(p, n_tok), "variants", msg);
                }
                diagnose(p, n_tok, msg);
            }
        } else {
            let tok_kind = p.tokens[n_tok].kind;
            result = check_primitive_token(tok_kind);
            if tok_kind == T_TVARINT {
                var ty = p.types[TYPE_I64]; ty.storage = 1; ty.size = 0; result = intern_type(p, ty);
            }
            if result < 0 && token_is(p, n_tok, "void") { result = TYPE_VOID; }
            if result < 0 {
                let symbol = check_lookup_name(p, c, syntax, S_TYPE);
                if symbol >= 0 && (p.symbols[symbol].flags & S_TYPE) != 0 {
                    let declaration = p.symbols[symbol].node;
                    p.nodes[syntax].symbol = symbol as i32;
                    if declaration >= 0 && p.nodes[declaration].kind == N_ALIAS {
                        if (p.nodes[declaration].flags & F_CHECKED) != 0 { diagnose(p, n_tok, "cyclic type alias"); }
                        else {
                            p.nodes[declaration].flags |= F_CHECKED;
                            let saved = c.scope; c.scope = p.symbols[symbol].scope;
                            result = check_resolve_type(p, c, p.nodes[declaration].left);
                            c.scope = saved; p.nodes[declaration].flags &= ~F_CHECKED;
                            p.symbols[symbol].type_id = result;
                        }
                    } else {
                        result = p.symbols[symbol].type_id;
                        if declaration >= 0 && p.nodes[declaration].third >= 0 {
                            result = check_nominal_instance(p, c, declaration, n_first, n_tok);
                        } else if n_first >= 0 { diagnose(p, n_tok, "type does not take generic arguments"); }
                    }
                } else if c.scope == c.implicit_type_scope && n_first < 0 && p.nodes[syntax].aux == 1 && tok_kind == T_IDENT {
                    // Upstream BindTypes can infer a name from the written
                    // parameter even when it has no explicit type parameter.
                    let parameter = new_node(p, N_TYPE_PARAM, n_tok);
                    p.nodes[parameter].flags |= F_SYNTHETIC;
                    result = check_type(p, TY_GENERIC, -1, 0, parameter, 0);
                    p.nodes[parameter].type_id = result as i32;
                    let symbol = check_declare(p, c, parameter, c.scope);
                    p.nodes[syntax].symbol = symbol as i32;
                    check_list_push(c, c.implicit_types, parameter);
                } else {
                    var message: u8[>..] = []; message.append("unknown type: "); message.append(token_text(p, n_tok));
                    diag_suggest_type(p, c, token_text(p, n_tok), c.scope, message);
                    diagnose(p, n_tok, message);
                }
            }
        }
    } else if n_kind == N_TYPE_REF {
        c.type_indirections += 1; let element = check_resolve_type(p, c, n_left); c.type_indirections -= 1;
        check_defer_pointee(p, c, element, n_tok);
        let flags = n_flags & (TF_CONST | TF_OPTIONAL);
        if element >= 0 && p.types[element].kind == TY_REF { var copy = p.types[element]; copy.flags |= flags; result = intern_type(p, copy); }
        else { result = check_type(p, TY_REF, element, 0, -1, flags); }
        if n_right >= 0 && root_struct_type(p, element) { diagnose(p, n_tok, "root struct references must be plain references, not relative references"); }
        if n_right >= 0 {
            let storage = check_resolve_type(p, c, n_right);
            var copy = p.types[result];
            if storage >= 0 && p.types[storage].storage == 1 { copy.length_storage = 0; }
            else if check_integer(storage) && check_unsigned(storage) { copy.length_storage = p.types[storage].size; }
            else { diagnose(p, n_tok, "relative reference offset must use an unsigned integer storage"); }
            if n_third >= 0 {
                let pool = check_storage_name(p, c, n_third);
                if pool < 0 { diagnose(p, n_tok, "unknown reference pool"); }
                copy.pool = pool;
            }
            if copy.length_storage > 0 { copy.size = copy.length_storage; }
            if copy.length_storage == 0 { copy.size = 0; }
            copy.align = 1; result = intern_type(p, copy);
        }
    } else if n_kind == N_TYPE_ARRAY {
        if n_int == A_SLICE { c.type_indirections += 1; }
        let element = check_resolve_type(p, c, n_left);
        if n_int == A_SLICE { c.type_indirections -= 1; }
        let deferred = c.type_build_depth > 0 && c.type_indirections > 0;
        if n_int == A_SLICE { check_defer_pointee(p, c, element, n_tok); }
        else if !deferred { check_array_element(p, c, element, n_int, n_tok); }
        var count = -1;
        if n_right >= 0 {
            check_constant_names(p, c, n_right);
            let constant = check_constant(p, c, n_right, 0);
            if constant.valid { count = constant.value; }
            else if n_int == A_FIXED || n_int == A_LIMITED { diagnose(p, n_tok, "array size or capacity must be a constant integer"); }
        }
        if count < 0 && n_right >= 0 && (n_int == A_FIXED || n_int == A_LIMITED) { diagnose(p, n_tok, "array size or capacity must be nonnegative"); }
        if n_int == A_SLICE { result = check_type(p, TY_SLICE, element, -1, -1, n_flags & TF_CONST); }
        else { result = check_array_type(p, element, count, n_int, n_flags & TF_CONST); }
        if n_third >= 0 {
            let length = check_resolve_type(p, c, n_third);
            var copy = p.types[result]; copy.length_explicit = true;
            if length >= 0 && p.types[length].storage == 1 { copy.length_storage = 0; }
            else if check_integer(length) && check_unsigned(length) { copy.length_storage = p.types[length].size; }
            else { diagnose(p, n_tok, "array length storage must be an unsigned integer"); }
            result = intern_type(p, copy);
        }
        if n_int == A_LIMITED && count >= 0 && element >= 0 {
            var copy = p.types[result];
            var bytes = 1;
            if count > 255 { bytes = 2; }
            if count > 65535 { bytes = 4; }
            if count > 4294967295 { bytes = 8; }
            copy.length_storage = bytes;
            var slots = count; if slots == 0 { slots = 1; }
            copy.size = bytes + slots * p.types[element].size;
            copy.align = 1;
            if deferred && (p.types[element].size < 0 || (p.types[element].kind == TY_STRUCT || p.types[element].kind == TY_ENUM) &&
               (p.nodes[p.types[element].declaration].flags & F_CHECKED) == 0) {
                copy.size = -1;
                result = add_type(p, copy);
            } else {
                result = intern_type(p, copy);
            }
        }
        if element >= 0 && p.types[element].kind == TY_VOID { diagnose(p, n_tok, "array element cannot be void"); }
        if deferred && count >= 0 && (n_int == A_FIXED || n_int == A_LIMITED) && element >= 0 &&
           (p.types[element].size < 0 || (p.types[element].kind == TY_STRUCT || p.types[element].kind == TY_ENUM) &&
            (p.nodes[p.types[element].declaration].flags & F_CHECKED) == 0) {
            p.types[result].size = -1;
        }
        if !deferred && n_int == A_FIXED && element >= 0 && !check_has_generic(p, element, 0) && p.types[element].size == 0 && count > 0 {
            diagnose(p, n_tok, "fixed array elements require a fixed physical size");
        }
    } else if n_kind == N_TYPE_PARAM {
        result = check_type(p, TY_GENERIC, -1, 0, syntax, 0);
    } else if n_kind == N_TYPE_FN {
        var param = n_first;
        while param >= 0 { check_resolve_type(p, c, param); param = p.nodes[param].next; }
        var ret = n_left;
        while ret >= 0 { let rty = check_value_annotation(p, c, ret, check_resolve_type(p, c, ret)); p.nodes[ret].type_id = rty as i32; ret = p.nodes[ret].next; }
        result = add_type(p, Type { kind: TY_FN, element: check_tuple(p, n_left), declaration: syntax, first: n_first, size: p.pointer_bytes, align: p.pointer_bytes });
    } else if n_kind == N_TYPEOF {
        result = check_loaded_type(p, check_single_expression(p, c, n_left));
    } else if n_kind == N_TYPE_DEDUCED {
        result = check_type(p, TY_GENERIC, -1, 0, syntax, 0);
    } else { diagnose(p, n_tok, "invalid type syntax"); }
    if result >= 0 && (n_flags & F_VARIABLE_MODE) != 0 {
        if p.types[result].kind != TY_ENUM { diagnose(p, n_tok, "variable mode applies only to an enum type"); }
        else { result = check_variable_enum_type(p, c, result); }
    }
    if result >= 0 && (n_flags & F_INDEX_TYPE) != 0 && n_third >= 0 {
        let pool = check_storage_name(p, c, n_third);
        if pool < 0 { diagnose(p, n_tok, "index type names an unknown owner"); }
        var copy = p.types[result]; copy.pool = pool; copy.index_type = result;
        if (n_flags & F_BOUND_TYPE) != 0 { copy.flags |= F_BOUND_TYPE; }
        result = intern_type(p, copy);
    }
    if result >= 0 && (n_flags & TF_CONST) != 0 && n_kind != N_TYPE_REF && n_kind != N_TYPE_ARRAY {
        result = check_const_type(p, result);
    }
    p.nodes[syntax].type_id = result as i32;
    return result;
}
recursive fn check_layout_fields(p: Program&, c: Checker&, first: i64, owner: i64) -> i64 {
    var field = first; var size = 0; var index = 0; var variable = false;
    let root = owner >= 0 && p.nodes[owner].kind == N_STRUCT && (p.nodes[owner].flags & F_ROOT) != 0;
    let parent_scope = c.scope;
    var owner_fn = -1;
    if parent_scope >= 0 { owner_fn = c.scopes[parent_scope].function_node; }
    check_enter(c, owner_fn);
    let field_scope = c.scope;
    c.scope = parent_scope;
    while field >= 0 {
        let n = p.nodes[field];
        if root && (n.flags & F_PAD) != 0 {
            diagnose(p, p.nodes[owner].token, "root structs have no packed byte layout; padding belongs inside a component");
        }
        if (n.flags & F_PAD) != 0 {
            var bytes = n.integer;
            if n.right >= 0 {
                check_constant_names(p, c, n.right);
                let constant = check_constant(p, c, n.right, 0);
                if constant.valid { bytes = constant.value; }
                else { diagnose(p, n.token, "padding size must be a constant integer"); }
            }
            if (n.flags & F_DEFAULT) != 0 && !variable {
                var following = n.next;
                while following >= 0 && (p.nodes[following].flags & F_PAD) != 0 { following = p.nodes[following].next; }
                if following >= 0 {
                    let next_type = check_resolve_type(p, c, p.nodes[following].left);
                    if next_type >= 0 {
                        let t: const Type& = p.types[next_type];
                        var alignment = 1;
                        if (t.kind == TY_INT || t.kind == TY_FLOAT) && t.storage == 0 { alignment = t.size; }
                        else if t.kind == TY_REF && t.length_storage > 0 { alignment = t.length_storage; }
                        else if t.kind == TY_SLICE || t.kind == TY_REF && t.length_storage < 0 { alignment = p.pointer_bytes; }
                        bytes = check_align(size, alignment) - size;
                    }
                }
            }
            if bytes < 0 { diagnose(p, n.token, "padding size must be nonnegative"); bytes = 0; }
            p.nodes[field].integer = size; set_node_layout_aux(p, field, bytes); size += bytes;
        } else {
            let ty = check_resolve_type(p, c, n.left);
            p.nodes[field].type_id = ty as i32;
            if ty >= 0 && (p.types[ty].kind == TY_STRUCT || p.types[ty].kind == TY_ENUM) {
                check_layout_nominal(p, c, ty);
            }
            if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].size < 0 {
                check_layout_deferred_array(p, c, ty, n.token);
            }
            p.nodes[field].integer = size;
            if variable { p.nodes[field].integer = -1; }
            let symbol = check_declare(p, c, field, field_scope);
            p.nodes[field].scope = parent_scope as i32;
            // Field ownership is the only change to an indexed hook predicate.
            if symbol >= 0 && symbol < c.format_scan_end && (p.symbols[symbol].owner < 0) != (owner < 0) {
                c.format_scan_end = 0; c.has_format_hooks = false;
            }
            p.symbols[symbol].type_id = ty; p.symbols[symbol].owner = owner;
            p.symbols[symbol].offset = size; p.symbols[symbol].index = index;
            if root {
                // A root's record holds one plain reference per field, to
                // that field's own storage (upstream codegen_types.h).
                if ty >= 0 && p.types[ty].kind == TY_VOID { diagnose(p, n.token, "field cannot have void type"); }
                size += p.pointer_bytes;
            } else if ty >= 0 {
                if p.types[ty].kind == TY_VOID { diagnose(p, n.token, "field cannot have void type"); }
                if check_size_class(p, ty, 0) == 2 && n.next >= 0 {
                    diagnose(p, n.token, "a resizable field must be the final field; use root struct for independently stored fields");
                }
                if p.types[ty].storage == 1 || p.types[ty].kind == TY_REF && p.types[ty].length_storage == 0 { variable = true; }
                if !variable { size += p.types[ty].size; }
            }
            index += 1;
        }
        var layout_limit = p.maximum_pages * 65536;
        if p.pointer_bytes == 8 && !p.wide { layout_limit = 281474976710656; }
        if size > layout_limit { diagnose(p, n.token, "aggregate layout exceeds configured memory"); }
        field = n.next;
    }
    if variable { p.nodes[owner].flags |= F_VARIABLE_MODE; }
    return size;
}
fn check_prepare_variants(p: Program&, enum_type: i64) {
    let declaration = p.types[enum_type].declaration; var variant = p.nodes[declaration].first; var tag = 0;
    while variant >= 0 {
        let existing = p.nodes[variant].type_id;
        if existing < 0 || p.types[existing].declaration != variant {
            p.nodes[variant].type_id = add_type(p, Type { kind: TY_STRUCT, declaration: variant, first: p.nodes[variant].first, size: -2, align: 1, pool: enum_type }) as i32;
        }
        p.nodes[variant].integer = tag; tag += 1; variant = p.nodes[variant].next;
    }
    p.types[enum_type].first = p.nodes[declaration].first; p.types[enum_type].count = tag; type_reindex(p, enum_type);
}
recursive fn check_finish_record_layout(p: Program&, type_id: i64, first: i64, size: i64) {
    p.types[type_id].size = size; p.types[type_id].align = 1; p.types[type_id].first = first;
    if root_struct_type(p, type_id) { if size > 0 { p.types[type_id].align = p.pointer_bytes; } return; }
    var field = first; var last = -1; var byte_record = false;
    while field >= 0 {
        let ft = p.nodes[field].type_id;
        if ft >= 0 && (p.types[ft].storage == 1 || p.types[ft].kind == TY_REF && p.types[ft].length_storage == 0) {
            if !byte_record { p.types[type_id].prefix = p.nodes[field].integer; }
            byte_record = true;
        }
        last = field; field = p.nodes[field].next;
    }
    if byte_record { p.types[type_id].size = p.control_bytes; p.types[type_id].align = p.control_align; p.types[type_id].tail = last; }
    else if last >= 0 && p.nodes[last].type_id >= 0 && check_size_class(p, p.nodes[last].type_id, 0) > 0 {
        p.types[type_id].prefix = p.nodes[last].integer; p.types[type_id].tail = last; p.types[type_id].align = p.control_align;
    }
}
recursive fn check_layout_variant(p: Program&, c: Checker&, type_id: i64) {
    if type_id < 0 { return; }
    let t = p.types[type_id]; let variant = t.declaration;
    if t.size >= 0 { return; }
    if t.size == -1 { diagnose(p, p.nodes[variant].token, "variant contains itself by value"); return; }
    p.types[type_id].size = -1;
    c.type_build_depth += 1;
    let saved = c.scope;
    if t.pool >= 0 { c.scope = p.nodes[p.types[t.pool].declaration].scope; }
    var owner_fn = -1;
    if c.scope >= 0 { owner_fn = c.scopes[c.scope].function_node; }
    check_enter(c, owner_fn);
    let size = check_layout_fields(p, c, p.nodes[variant].first, variant);
    check_finish_record_layout(p, type_id, p.nodes[variant].first, size);
    p.nodes[variant].flags |= F_CHECKED; c.scope = saved;
    check_finish_type_build(p, c);
}
recursive fn check_variable_enum_type(p: Program&, c: Checker&, base: i64) -> i64 {
    let t = p.types[base]; var result = -1; var declaration_type = base;
    if (t.flags & F_VARIABLE_MODE) != 0 {
        for candidate, id in p.types { if candidate.kind == TY_ENUM && candidate.declaration == t.declaration && (candidate.flags & F_VARIABLE_MODE) == 0 { declaration_type = id; break; } }
    }
    let declaration_layout = p.types[declaration_type];
    for candidate, id in p.types {
        if candidate.kind == TY_ENUM && candidate.declaration == t.declaration && candidate.flags == (t.flags | F_VARIABLE_MODE) { result = id; break; }
    }
    if result < 0 { var copy = t; copy.flags |= F_VARIABLE_MODE; copy.size = p.control_bytes; copy.align = p.control_align; result = add_type(p, copy); }
    if p.types[base].size == -1 || (p.nodes[t.declaration].flags & F_CHECKED) == 0 { return result; }
    var size = p.control_bytes; var align = p.control_align; var variant = declaration_layout.first;
    while variant >= 0 {
        let payload = p.nodes[variant].type_id;
        if check_size_class(p, payload, 0) == 0 { p.nodes[variant].aux = 0; }
        else {
            var alignment = p.types[payload].align; if alignment < p.control_align { alignment = p.control_align; }
            if alignment > align { align = alignment; }
            size = check_align(size, alignment); set_node_layout_aux(p, variant, size); size += p.types[payload].size;
        }
        variant = p.nodes[variant].next;
    }
    p.types[result].first = declaration_layout.first; p.types[result].count = declaration_layout.count; type_reindex(p, result);
    p.types[result].length_storage = declaration_layout.length_storage; p.types[result].size = check_align(size, align); p.types[result].align = align;
    return result;
}
recursive fn check_layout_nominal(p: Program&, c: Checker&, type_id: i64) {
    if type_id < 0 { return; }
    let t = p.types[type_id]; let declaration = t.declaration;
    if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 {
        var plain = -1;
        for candidate, id in p.types { if candidate.kind == TY_ENUM && candidate.declaration == declaration && (candidate.flags & F_VARIABLE_MODE) == 0 { plain = id; break; } }
        if plain >= 0 { check_layout_nominal(p, c, plain); check_variable_enum_type(p, c, type_id); }
        return;
    }
    if t.kind == TY_STRUCT && declaration >= 0 && p.nodes[declaration].kind == N_VARIANT { check_layout_variant(p, c, type_id); return; }
    if declaration < 0 || (p.nodes[declaration].flags & F_CHECKED) != 0 { return; }
    if t.size < 0 { diagnose(p, p.nodes[declaration].token, "aggregate contains itself by value"); return; }
    p.types[type_id].size = -1;
    c.type_build_depth += 1;
    let saved_chain = c.type_chain;
    if node_origin(p, declaration) >= 0 { check_push_type_chain(c, node_origin(p, declaration)); }
    let saved = c.scope;
    if p.nodes[declaration].scope >= 0 { c.scope = p.nodes[declaration].scope; }
    var owner_fn = -1;
    if c.scope >= 0 { owner_fn = c.scopes[c.scope].function_node; }
    check_enter(c, owner_fn); p.nodes[declaration].scope = c.scope as i32;
    check_ensure_generics(p, c, declaration);
    if t.kind == TY_STRUCT {
        var size = check_layout_fields(p, c, p.nodes[declaration].first, declaration);
        // Ordinary structs occupy at least one byte, even with no fields.
        if size == 0 && !root_struct_type(p, type_id) { size = 1; }
        check_finish_record_layout(p, type_id, p.nodes[declaration].first, size);
    } else {
        check_prepare_variants(p, type_id);
        var variant = p.nodes[declaration].first; var maximum = 0; var maximum_class = 0;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id; check_layout_variant(p, c, payload);
            if p.types[payload].size > maximum { maximum = p.types[payload].size; }
            let payload_class = check_size_class(p, payload, 0); if payload_class > maximum_class { maximum_class = payload_class; }
            variant = p.nodes[variant].next;
        }
        if maximum_class == 2 {
            variant = p.nodes[declaration].first;
            while variant >= 0 {
                let payload = p.nodes[variant].type_id;
                if check_size_class(p, payload, 0) < 2 && check_type_property(p, payload, 6) != 0 { diagnose(p, p.nodes[declaration].token, "a resizable enum cannot have a non-resizable payload containing self-relative references: its payloads bind only by value"); }
                variant = p.nodes[variant].next;
            }
        }
        var tag_bytes = 1; if p.types[type_id].count > 256 { tag_bytes = 2; }
        if p.types[type_id].count > 65536 { diagnose(p, p.nodes[declaration].token, "enum has too many variants"); }
        p.types[type_id].size = tag_bytes + maximum; p.types[type_id].align = 1; p.types[type_id].length_storage = tag_bytes;
    }
    p.nodes[declaration].flags |= F_CHECKED; c.scope = saved;
    if t.kind == TY_ENUM {
        let end = p.types.len;
        for id in 0..end { if p.types[id].kind == TY_ENUM && p.types[id].declaration == declaration && (p.types[id].flags & F_VARIABLE_MODE) != 0 { check_variable_enum_type(p, c, id); } }
    }
    c.type_chain = saved_chain;
    check_finish_type_build(p, c);
}

recursive fn check_layout_deferred_array(p: Program&, c: Checker&, type_id: i64, token: i64) {
    let t = p.types[type_id];
    check_array_element(p, c, t.element, t.array_kind, token);
    if t.element < 0 || t.size >= 0 { return; }
    let element = p.types[t.element];
    if t.array_kind == A_FIXED {
        var size = 0;
        if t.count >= 0 && element.size >= 0 && element.size <= 2147483647 / (t.count + 1) {
            size = t.count * element.size;
            if size == 0 { size = 1; }
        }
        p.types[type_id].size = size;
        p.types[type_id].align = element.align;
    } else {
        var slots = t.count;
        if slots == 0 { slots = 1; }
        p.types[type_id].size = t.length_storage + slots * element.size;
    }
}

recursive fn check_finish_type_build(p: Program&, c: Checker&) {
    // As in upstream EndTypeBuild, finish the outermost by-value layout
    // before following its reference and slice edges. Keep the worklist
    // open so pointees discovered while draining it also wait their turn.
    if c.type_build_depth == 1 {
        let saved_chain = c.type_chain;
        var index = 0;
        while index < c.pointees.len {
            let entry = c.pointees[index]; index += 1;
            c.type_chain = entry.chain;
            let kind = p.types[entry.type_id].kind;
            if kind == TY_ARRAY { check_layout_deferred_array(p, c, entry.type_id, entry.token); }
            else { check_layout_nominal(p, c, entry.type_id); }
        }
        c.pointees.clear();
        c.type_chain = saved_chain;
    }
    c.type_build_depth -= 1;
}
fn check_enum_fixed_reason(p: Program&, type_id: i64) -> i64 {
    let t = p.types[type_id];
    if t.kind != TY_ENUM || (t.flags & F_VARIABLE_MODE) != 0 || t.first < 0 { return 0; }
    let head = t.first as i64;
    if head < p.enum_fixed_cache.len && p.enum_fixed_cache[head] != 0 {
        return (p.enum_fixed_cache[head] as i64) - 1;
    }
    var reason = 0; var variant = t.first;
    var complete = t.declaration >= 0 && (p.nodes[t.declaration].flags & F_CHECKED) != 0;
    while variant >= 0 {
        let payload = p.nodes[variant].type_id;
        if payload >= 0 {
            if !check_has_generic(p, payload, 0) {
                if check_size_class(p, payload, 0) > 0 { reason = 1; break; }
                let skey = payload * 8 + 2;
                if skey >= p.type_properties.len || p.type_properties[skey] == 0 { complete = false; }
                if check_type_property(p, payload, 6) != 0 { reason = 2; }
                else {
                    let rkey = payload * 8 + 6;
                    if rkey >= p.type_properties.len || p.type_properties[rkey] == 0 { complete = false; }
                }
            }
        } else {
            complete = false;
        }
        variant = p.nodes[variant].next;
    }
    if complete || reason == 1 {
        while p.enum_fixed_cache.len <= head { p.enum_fixed_cache.push(0); }
        p.enum_fixed_cache[head] = (reason + 1) as i8;
    }
    return reason;
}
struct CheckTypeUse { type_id: i64, token: i64 }
inline fn check_enqueue_type_use(pending: CheckTypeUse[>..]&, seen: bool[:], type_id: i64, token: i64) {
    if type_id < 0 || seen[type_id] { return; }
    seen[type_id] = true;
    pending.push(CheckTypeUse { type_id: type_id, token: token });
}
fn check_validate_type_uses(p: Program&) {
    var pending: CheckTypeUse[>..] = []; var seen: bool[>..] = [];
    seen.resize(p.types.len, false);
    for n in p.nodes {
        if (n.flags & F_CHECKED) == 0 { continue; }
        if n.kind == N_VARIABLE || n.kind == N_ARRAY || n.kind == N_FILL || n.kind == N_CAST {
            check_enqueue_type_use(pending, seen, n.type_id, n.token);
        }
        if n.kind == N_VARIABLE || n.kind == N_FOR {
            var binding = n.first;
            while binding >= 0 {
                check_enqueue_type_use(pending, seen, p.nodes[binding].type_id, p.nodes[binding].token);
                binding = p.nodes[binding].next;
            }
        }
        if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE {
            check_enqueue_type_use(pending, seen, n.type_id, n.token);
        }
    }
    for t in p.types {
        if t.kind != TY_STRUCT { continue; }
        var field = t.first;
        while field >= 0 {
            check_enqueue_type_use(pending, seen, p.nodes[field].type_id, p.nodes[field].token);
            field = p.nodes[field].next;
        }
    }
    var at = 0;
    while at < pending.len {
        let use = pending[at]; at += 1;
        let t = p.types[use.type_id];
        if t.kind == TY_ENUM {
            let reason = check_enum_fixed_reason(p, use.type_id);
            if reason == 1 { diagnose(p, use.token, "fixed-mode enum requires fixed-size payloads; use variable mode (E..)"); }
            if reason == 2 { diagnose(p, use.token, "fixed-mode enum payloads cannot hold self-relative references; use variable mode (E..)"); }
        }
        if t.kind == TY_ARRAY || t.kind == TY_SLICE || t.kind == TY_REF || t.kind == TY_FN {
            check_enqueue_type_use(pending, seen, t.element, use.token);
        }
        if t.kind == TY_STRUCT || t.kind == TY_ENUM || t.kind == TY_FN || t.kind == TY_TUPLE {
            var field = t.first;
            while field >= 0 {
                check_enqueue_type_use(pending, seen, p.nodes[field].type_id, use.token);
                field = p.nodes[field].next;
            }
        }
    }
}
recursive fn check_nominal_instance(p: Program&, c: Checker&, declaration: i64, arguments: i64, token: i64) -> i64 {
    let saved_scope = c.scope;
    let outer_scope = p.nodes[declaration].scope;
    if outer_scope >= 0 { c.scope = outer_scope; }
    check_enter(c, c.function_node);
    check_ensure_generics(p, c, declaration);
    c.scope = saved_scope;
    var bindings = CheckList {};
    var param = p.nodes[declaration].third; var arg = arguments;
    while param >= 0 && arg >= 0 {
        let value = check_resolve_type(p, c, arg);
        check_binding_push(c, bindings, TypeBinding { parameter: param, value: value });
        param = p.nodes[param].next; arg = p.nodes[arg].next;
    }
    if param >= 0 || arg >= 0 { diagnose(p, token, "generic type argument count does not match its declaration"); return -1; }
    let bh = check_spec_bindings_hash(p, c, declaration, bindings, false);
    var spec_id = check_spec_hash_head(c, bh);
    while spec_id >= 0 {
        let spec: const CheckSpecialization& = c.specializations[spec_id]; spec_id = spec.next_hash;
        if spec.original != declaration || spec.binding_hash != bh || spec.binding_count != bindings.count { continue; }
        var equal = true; var item = bindings.first;
        for i in 0..bindings.count {
            let b = c.binding_work[item]; item = b.next;
            if !check_binding_same(p, b.value, c.bindings[spec.binding_start + i].value) { equal = false; break; }
        }
        if equal { return p.symbols[spec.symbol].type_id; }
    }
    var same_declaration = 0; var type_chain = c.type_chain;
    while type_chain >= 0 {
        let entry = c.integer_work[type_chain];
        if entry.value == declaration { same_declaration += 1; }
        type_chain = entry.next;
    }
    if same_declaration >= 16 || c.inference_depth >= 64 { diagnose(p, token, "generic type instantiation does not reach a finite set"); return -1; }
    let saved_chain = c.type_chain; check_push_type_chain(c, declaration);
    c.inference_depth += 1;
    let copy = check_clone(p, c, declaration, bindings);
    p.nodes[copy].third = -1; set_node_origin(p, copy, declaration); p.nodes[copy].scope = outer_scope;
    var kind = TY_STRUCT; if p.nodes[declaration].kind == N_ENUM { kind = TY_ENUM; }
    let ty = add_type(p, Type { kind: kind, declaration: copy, first: p.nodes[copy].first,
        name_token: p.nodes[copy].token });
    p.nodes[copy].type_id = ty as i32;
    var argument_first = -1; var argument_last = -1;
    for binding_index in 0..bindings.count {
        let binding = check_binding_at(c, bindings, binding_index); let argument = new_node(p, N_TYPE_ARG, p.nodes[copy].token);
        p.nodes[argument].type_id = binding.value as i32;
        if argument_first < 0 { argument_first = argument; } else { p.nodes[argument_last].next = argument as i32; }
        argument_last = argument;
    }
    p.types[ty].arguments = argument_first;
    let symbol = p.symbols.len;
    p.symbols.push(Symbol { name_token: p.nodes[copy].token, type_id: ty, node: copy, scope: -2, flags: S_TYPE, owner: c.function_node });
    p.nodes[copy].symbol = symbol as i32;
    let start = c.bindings.len; var item = bindings.first;
    for index in 0..bindings.count {
        let binding = c.binding_work[item]; item = binding.next;
        c.bindings.push(binding);
    }
    check_add_specialization(c, CheckSpecialization { original: declaration, symbol: symbol,
        binding_start: start, binding_count: bindings.count, binding_hash: bh });
    // Resolve generic names through their concrete bindings while laying out.
    let saved = c.scope;
    if outer_scope >= 0 { c.scope = outer_scope; }
    check_enter(c, c.function_node);
    for b_index in 0..bindings.count { let b = check_binding_at(c, bindings, b_index);
        let original = p.nodes[b.parameter];
        let binding = new_node(p, N_TYPE_PARAM, original.token);
        p.nodes[binding].type_id = b.value as i32; check_declare(p, c, binding, c.scope);
    }
    p.nodes[copy].scope = c.scope as i32;
    c.type_chain = saved_chain;
    if c.type_indirections == 0 || c.type_build_depth == 0 {
        push_instantiation(p, declaration, token);
        check_layout_nominal(p, c, ty);
        pop_instantiation(p);
    }
    c.scope = saved; c.inference_depth -= 1;
    return ty;
}

fn check_addressable(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    return n.kind == N_NAME || n.kind == N_INDEX || n.kind == N_MEMBER ||
        n.kind == N_UNARY && n.integer == T_MUL;
}
fn check_frame_object(p: Program&, type_id: i64) -> bool {
    var current = type_id;
    loop {
        if current < 0 || p.types[current].kind != TY_STRUCT || check_size_class(p, current, 0) != 2 { return false; }
        let t: const Type& = p.types[current];
        if t.declaration < 0 || p.nodes[t.declaration].kind != N_STRUCT { return false; }
        let tail = t.tail;
        if tail < 0 || (p.nodes[tail].flags & F_PAD) != 0 { return false; }
        var field = t.first;
        while field >= 0 && field != tail {
            let n: const Node& = p.nodes[field];
            if (n.flags & F_PAD) == 0 && (check_size_class(p, n.type_id, 0) != 0 || check_type_property(p, n.type_id, 3) != 0) { return false; }
            field = n.next;
        }
        current = p.nodes[tail].type_id;
        if current >= 0 && p.types[current].kind == TY_ARRAY { return true; }
    }
}
fn check_referenceable(p: Program&, node: i64) -> bool {
    let n: const Node& = p.nodes[node];
    if n.type_id < 0 || check_size_class(p, n.type_id, 0) != 2 || n.kind == N_NAME { return true; }
    var member = node;
    loop {
        if p.nodes[member].kind != N_MEMBER { return false; }
        let owner = p.nodes[member].left; var ty: i64 = p.nodes[owner].type_id;
        if ty < 0 { return false; }
        let reference = p.types[ty].kind == TY_REF;
        if reference { ty = p.types[ty].element; }
        // A root's field is an independently stored component (upstream
        // FieldsInFrame).
        if root_struct_type(p, ty) { return true; }
        if !check_frame_object(p, ty) { return false; }
        if reference || p.nodes[owner].kind != N_MEMBER { return true; }
        member = owner;
    }
}
fn check_require_referenceable(p: Program&, c: Checker&, node: i64) {
    if !check_addressable(p, node) { return; }
    // Raw rendering call conversion borrows an already-checked place.
    if c.render_reference { return; }
    if !check_referenceable(p, node) { diagnose(p, p.nodes[node].token, "cannot reference a resizable value nested in a variable-size prefix or an ADT payload; reference the owning variable instead"); }
}
fn check_readonly(p: Program&, c: Checker&, node: i64, slot: bool = false) -> bool {
    var current = node; var place = slot;
    while current >= 0 {
        let n: const Node& = p.nodes[current]; var view = false;
        let storage = check_storage_type(p, current);
        if storage >= 0 && p.types[storage].kind != TY_REF && p.types[storage].kind != TY_SLICE && (p.types[storage].flags & TF_CONST) != 0 && !(place && (n.kind == N_MEMBER || n.kind == N_INDEX)) { return true; }
        if storage >= 0 && (p.types[storage].storage == 1 || place && p.types[storage].kind == TY_REF && p.types[storage].length_storage == 0) { return true; }
        if n.type_id >= 0 { view = p.types[n.type_id].kind == TY_REF || p.types[n.type_id].kind == TY_SLICE; }
        if n.kind == N_STRING { return true; }
        if n.kind == N_MEMBER && n.symbol >= 0 && p.nodes[n.symbol].kind == N_FIELD && (p.nodes[n.symbol].flags & F_CONST) != 0 && !(view && !place) { return true; }
        if n.type_id >= 0 && (p.types[n.type_id].flags & TF_CONST) != 0 && !(place && (n.kind == N_MEMBER || n.kind == N_INDEX)) { return true; }
        if view && !place {
            let t: const Type& = p.types[n.type_id];
            if t.kind == TY_SLICE && n.kind == N_UNARY && n.integer == T_MUL { current = n.left; continue; }
            if t.kind != TY_REF || t.length_storage < 0 || t.pool >= 0 { return false; }
        }
        var root_at = check_root_head(c, current);
        while root_at >= 0 { let root: const CheckRoot& = c.roots[root_at]; if root.root == -1 { return true; } root_at = root.next; }
        if n.kind == N_NAME { let vi = check_variable_index(c, n.symbol); return vi >= 0 && c.variables[vi].readonly; }
        if n.kind == N_CALL || n.kind == N_FILL { return true; }
        if n.kind == N_MEMBER || n.kind == N_INDEX || n.kind == N_SLICE || n.kind == N_UNARY { current = n.left; place = false; }
        else { return false; }
    }
    return false;
}
fn check_borrow_readonly(p: Program&, c: Checker&, node: i64) -> bool {
    if check_readonly(p, c, node, true) { return true; }
    let actual = p.nodes[node].type_id;
    return actual >= 0 && p.types[actual].kind != TY_REF && p.types[actual].kind != TY_SLICE && check_readonly(p, c, node);
}
fn check_argument_readonly(p: Program&, c: Checker&, node: i64, expected: i64) -> bool {
    let actual = p.nodes[node].type_id;
    if actual < 0 || expected < 0 { return false; }
    if p.types[expected].kind == TY_SLICE && p.types[actual].kind == TY_REF && p.types[p.types[actual].element].kind == TY_SLICE { return (p.types[actual].flags & TF_CONST) != 0 || (p.types[p.types[actual].element].flags & TF_CONST) != 0; }
    if p.types[expected].kind == TY_REF && p.types[actual].kind != TY_REF {
        let storage = check_storage_type(p, node);
        if storage >= 0 && p.types[storage].storage == 1 { return true; }
        return check_borrow_readonly(p, c, node);
    }
    if p.types[expected].kind == TY_SLICE { return check_branch_readonly(p, c, node); }
    return check_readonly(p, c, node);
}
fn check_own_local(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 || c.function_node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind != N_NAME || n.symbol < 0 { return false; }
    let symbol: const Symbol& = p.symbols[n.symbol];
    return symbol.owner == c.function_node && (symbol.flags & S_GLOBAL) == 0 &&
        symbol.type_id >= 0 && p.types[symbol.type_id].kind != TY_REF;
}
fn check_slot_value(p: Program&, c: Checker&, value: i64, expected: i64, aggregate_slot: bool = false) {
    if value < 0 || expected < 0 { return; }
    let t: const Type& = p.types[expected];
    if aggregate_slot && check_contains_refs(p, expected, 0) {
        var root_at = check_root_head(c, value);
        while root_at >= 0 {
            let root: const CheckRoot& = c.roots[root_at]; root_at = root.next;
            if root.root >= 0 && root.kind == 1 && check_type_property(p, p.symbols[root.root].type_id, 4) != 0 {
                diagnose(p, p.nodes[value].token, "a reference into grow-shrink storage cannot be stored in an aggregate slot");
            }
        }
    }
    if c.reachable && check_size_class(p, expected, 0) > 0 && t.kind != TY_REF && check_addressable(p, value) && check_size_class(p, p.nodes[value].type_id, 0) > 0 && !(c.returning && check_own_local(p, c, value)) {
        if root_struct_type(p, expected) { diagnose(p, p.nodes[value].token, "root owners cannot be copied; bind a reference instead"); }
        else { diagnose(p, p.nodes[value].token, "non-fixed storage requires explicit copy when passed or stored by value"); }
    }
    if (t.kind == TY_REF || t.kind == TY_SLICE) && (t.flags & TF_CONST) == 0 && check_readonly(p, c, value) {
        diagnose(p, p.nodes[value].token, "storing a read-only reference or slice requires a const slot\n  help: mark the target field or variable `const` (e.g. `const u8[:]`)");
    }
}
recursive fn check_bottom(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if (n.flags & F_DIVERGES) != 0 && n.kind != N_FUNCTION && n.kind != N_FUNCTION_VALUE || n.kind == N_RETURN || n.kind == N_BREAK || n.kind == N_CONTINUE { return true; }
    if n.kind == N_BLOCK && (n.flags & F_EARLY) == 0 && n.last >= 0 { return check_bottom(p, n.last); }
    if n.kind == N_IF { return n.third >= 0 && check_bottom(p, n.right) && check_bottom(p, n.third); }
    if n.kind == N_CALL && n.symbol >= 0 {
        let s: const Symbol& = p.symbols[n.symbol]; return (s.flags & S_BUILTIN) != 0 && (s.index == 4 || s.index == 5);
    }
    return false;
}

fn check_loaded_type(p: Program&, ty: i64) -> i64 {
    if ty >= 0 && p.types[ty].kind == TY_INT && p.types[ty].storage == 1 { return TYPE_I64; }
    if ty >= 0 && p.types[ty].kind == TY_REF && p.types[ty].length_storage >= 0 {
        let t = p.types[ty];
        return check_type(p, TY_REF, t.element, t.count, t.declaration, t.flags);
    }
    return check_plain_value_type(p, ty);
}
fn check_read_value_type(p: Program&, c: Checker&, node: i64, ty: i64) -> i64 {
    // Varint storage can still bind a reference to its encoded cell.
    // Numeric decay follows that decision in check_value.
    var value = check_plain_value_type(p, ty);
    if ty >= 0 && p.types[ty].kind == TY_REF { value = check_loaded_type(p, ty); }
    if ty >= 0 && p.types[ty].kind == TY_REF && p.types[ty].length_storage >= 0 && p.types[ty].pool < 0 && check_readonly(p, c, node) { value = check_const_type(p, value); }
    if value != ty && node >= 0 { p.nodes[node].type_id = value as i32; }
    return value;
}

fn check_value_annotation(p: Program&, c: Checker&, syntax: i64, ty: i64) -> i64 {
    if syntax < 0 || p.nodes[syntax].kind != N_TYPE_NAME { return ty; }
    let symbol = check_lookup_name(p, c, syntax, S_TYPE);
    if symbol >= 0 && p.symbols[symbol].node >= 0 && p.nodes[p.symbols[symbol].node].kind == N_TYPE_PARAM { return check_loaded_type(p, ty); }
    return ty;
}

fn check_index_value(p: Program&, node: i64, fallback: i64) -> i64 {
    if node >= 0 {
        let ty = p.nodes[node].type_id;
        if ty >= 0 && p.types[ty].kind == TY_INT && p.types[ty].index_type >= 0 { return ty; }
    }
    return fallback;
}

fn check_numeric_value_type(p: Program&, ty: i64) -> i64 {
    if ty < 0 { return ty; }
    if ty <= TYPE_F64 { return ty; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_FLOAT { if t.count == 32 { return TYPE_F32; } return TYPE_F64; }
    if t.kind != TY_INT { return ty; }
    if t.storage == 1 { return TYPE_I64; }
    var first = TYPE_I8; if (t.flags & TF_UNSIGNED) != 0 { first = TYPE_U8; }
    for id in first..first + 4 { if p.types[id].count == t.count { return id; } }
    return ty;
}
recursive fn check_literal_tree(p: Program&, node: i64, depth: i64) -> bool {
    if node < 0 || depth > 64 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_INTEGER { return true; }
    if n.kind == N_UNARY && (n.integer == T_MINUS || n.integer == T_BITNOT) { return check_literal_tree(p, n.left, depth + 1); }
    if n.kind == N_BINARY { return check_literal_tree(p, n.left, depth + 1) && check_literal_tree(p, n.right, depth + 1); }
    if n.kind == N_NAME && n.symbol >= 0 {
        let s: const Symbol& = p.symbols[n.symbol];
        if (s.flags & S_GLOBAL) != 0 && (s.flags & S_MUTABLE) == 0 && s.node >= 0 && p.nodes[s.node].left < 0 {
            return check_literal_tree(p, p.nodes[s.node].right, depth + 1);
        }
    }
    return false;
}

// A branch construct adapts as a constant only when every reachable value does.
recursive fn check_integer_constants(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; }
    if check_bottom(p, node) { return true; }
    let kind = p.nodes[node].kind;
    if kind == N_BLOCK && (p.nodes[node].flags & F_TAIL) != 0 { return check_integer_constants(p, c, p.nodes[node].last, depth + 1); }
    if kind == N_IF && p.nodes[node].third >= 0 {
        return check_integer_constants(p, c, p.nodes[node].right, depth + 1) && check_integer_constants(p, c, p.nodes[node].third, depth + 1);
    }
    if kind == N_MATCH && p.nodes[node].first >= 0 {
        var arm = p.nodes[node].first;
        while arm >= 0 {
            if !check_integer_constants(p, c, p.nodes[arm].right, depth + 1) { return false; }
            arm = p.nodes[arm].next;
        }
        return true;
    }
    return check_literal_tree(p, node, depth + 1) && check_constant(p, c, node, depth + 1).valid;
}

// construct: an if or match whose values are all integer constants, which
// starts an adapting operation as a shift of a constant does (upstream
// 71e5ade1, §6.1).
struct CheckFlex { valid: bool = false, flexible: bool = false, minimum: i64 = 0, maximum: i64 = 0, construct: bool = false }
recursive fn check_flex_integer(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> CheckFlex {
    if node < 0 || depth > 64 { return CheckFlex {}; }
    if check_bottom(p, node) { return CheckFlex { valid: true }; }
    let kind = p.nodes[node].kind; let n_int = p.nodes[node].integer;
    if kind == N_UNARY && n_int == T_BITNOT {
        var child = check_flex_integer(p, c, p.nodes[node].left, depth + 1);
        if child.valid && (child.flexible || child.minimum >= 0) { child.flexible = true; return child; }
    }
    let constant = check_constant(p, c, node, 0);
    if constant.valid && check_integer_constants(p, c, node, depth + 1) && !(check_unsigned(check_numeric_value_type(p, constant.type_id)) && constant.value < 0) {
        return CheckFlex { valid: true, minimum: constant.value, maximum: constant.value };
    }
    if kind == N_BLOCK && (p.nodes[node].flags & F_TAIL) != 0 { return check_flex_integer(p, c, p.nodes[node].last, depth + 1); }
    if kind == N_IF && p.nodes[node].third >= 0 {
        let a = check_flex_integer(p, c, p.nodes[node].right, depth + 1); let b = check_flex_integer(p, c, p.nodes[node].third, depth + 1);
        if !a.valid || !b.valid { return CheckFlex {}; }
        var out = a; out.flexible = a.flexible || b.flexible; out.construct = true;
        if b.minimum < out.minimum { out.minimum = b.minimum; } if b.maximum > out.maximum { out.maximum = b.maximum; } return out;
    }
    if kind == N_MATCH && p.nodes[node].first >= 0 {
        var out = CheckFlex { valid: true }; var first = true; var arm = p.nodes[node].first;
        while arm >= 0 {
            let value = check_flex_integer(p, c, p.nodes[arm].right, depth + 1); if !value.valid { return CheckFlex {}; }
            if first { out = value; first = false; }
            else { if value.minimum < out.minimum { out.minimum = value.minimum; } if value.maximum > out.maximum { out.maximum = value.maximum; } out.flexible = out.flexible || value.flexible; }
            arm = p.nodes[arm].next;
        }
        out.construct = true; return out;
    }
    if kind == N_BINARY {
        let left = check_flex_integer(p, c, p.nodes[node].left, depth + 1); if !left.valid { return CheckFlex {}; }
        let n_right = p.nodes[node].right;
        if n_int == T_SHL || n_int == T_SHR {
            if !check_integer(check_numeric_value_type(p, p.nodes[n_right].type_id)) { return CheckFlex {}; }
            var out = left; out.flexible = true; return out;
        }
        if n_int == T_PLUS || n_int == T_MINUS || n_int == T_MUL || n_int == T_DIV || n_int == T_MOD || n_int == T_BITAND || n_int == T_BITOR || n_int == T_XOR {
            let right = check_flex_integer(p, c, n_right, depth + 1);
            if !right.valid || !left.flexible && !right.flexible && !left.construct && !right.construct { return CheckFlex {}; }
            var out = left; out.flexible = true; out.construct = false;
            if right.minimum < out.minimum { out.minimum = right.minimum; } if right.maximum > out.maximum { out.maximum = right.maximum; } return out;
        }
    }
    return CheckFlex {};
}
fn check_flex_fits(p: Program&, c: Checker&, node: i64, destination: i64) -> bool {
    let value = check_flex_integer(p, c, node);
    return value.valid && value.flexible && value.minimum >= check_min(destination) && value.maximum <= check_max(destination);
}
recursive fn check_retype_integer(p: Program&, c: Checker&, node: i64, type_id: i64) {
    if node < 0 { return; } let n = p.nodes[node];
    if !check_flex_integer(p, c, node).flexible { check_expect(p, c, node, n.type_id, type_id); return; }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_retype_integer(p, c, n.last, type_id); p.nodes[node].type_id = type_id as i32; return; }
    if n.kind == N_IF {
        check_retype_integer(p, c, n.right, type_id); check_retype_integer(p, c, n.third, type_id); p.nodes[node].type_id = type_id as i32; return;
    }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { check_retype_integer(p, c, p.nodes[arm].right, type_id); arm = p.nodes[arm].next; }
        p.nodes[node].type_id = type_id as i32; return;
    }
    if n.kind == N_BINARY {
        check_retype_integer(p, c, n.left, type_id);
        if n.integer != T_SHL && n.integer != T_SHR { check_retype_integer(p, c, n.right, type_id); }
        p.nodes[node].type_id = type_id as i32; p.nodes[node].aux = type_id as i32; return;
    }
    if n.kind == N_UNARY && n.integer == T_BITNOT { check_retype_integer(p, c, n.left, type_id); p.nodes[node].type_id = type_id as i32; return; }
    check_expect(p, c, node, n.type_id, type_id);
}

recursive fn check_float_literal_tree(p: Program&, node: i64, depth: i64) -> bool {
    if node < 0 || depth > 64 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_FLOAT || n.kind == N_INTEGER { return true; }
    if n.kind == N_NAME && n.symbol >= 0 && check_float(check_numeric_value_type(p, n.type_id)) {
        let symbol: const Symbol& = p.symbols[n.symbol]; let declaration = symbol.node;
        if declaration >= 0 && (symbol.flags & S_MUTABLE) == 0 && p.nodes[declaration].kind == N_VARIABLE && p.nodes[declaration].left < 0 {
            return check_float_literal_tree(p, p.nodes[declaration].right, depth + 1);
        }
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_float_literal_tree(p, n.last, depth + 1); }
    if n.kind == N_IF && n.third >= 0 { return check_float_literal_tree(p, n.right, depth + 1) && check_float_literal_tree(p, n.third, depth + 1); }
    if n.kind == N_UNARY && n.integer == T_MINUS { return check_float_literal_tree(p, n.left, depth + 1); }
    if n.kind == N_BINARY && (n.integer == T_PLUS || n.integer == T_MINUS || n.integer == T_MUL || n.integer == T_DIV || n.integer == T_MOD) {
        let left = p.nodes[n.left].type_id; let right = p.nodes[n.right].type_id;
        if !check_float(check_numeric_value_type(p, n.type_id)) { return check_literal_tree(p, node, depth + 1); }
        return (check_integer(check_numeric_value_type(p, left)) || check_float_literal_tree(p, n.left, depth + 1)) &&
               (check_integer(check_numeric_value_type(p, right)) || check_float_literal_tree(p, n.right, depth + 1));
    }
    return false;
}
recursive fn check_float_constant_tree(p: Program&, node: i64, depth: i64) -> bool {
    if node < 0 || depth > 64 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_FLOAT || n.kind == N_INTEGER { return true; }
    if n.kind == N_NAME && n.symbol >= 0 {
        let symbol: const Symbol& = p.symbols[n.symbol]; let declaration = symbol.node;
        if declaration >= 0 && (symbol.flags & S_MUTABLE) == 0 && p.nodes[declaration].kind == N_VARIABLE && p.nodes[declaration].left < 0 &&
           ((symbol.flags & S_GLOBAL) != 0 || check_float(check_numeric_value_type(p, n.type_id))) {
            return check_float_constant_tree(p, p.nodes[declaration].right, depth + 1);
        }
    }
    if n.kind == N_UNARY && n.integer == T_MINUS { return check_float_constant_tree(p, n.left, depth + 1); }
    if n.kind == N_BINARY { return check_float_constant_tree(p, n.left, depth + 1) && check_float_constant_tree(p, n.right, depth + 1); }
    return false;
}
recursive fn check_rely_named(p: Program&, c: Checker&, node: i64, depth: i64 = 0) {
    if node < 0 || depth > 64 || check_bottom(p, node) { return; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_NAME && n.symbol >= 0 {
        let symbol: const Symbol& = p.symbols[n.symbol]; let declaration = symbol.node;
        if declaration < 0 || (symbol.flags & S_MUTABLE) != 0 || p.nodes[declaration].kind != N_VARIABLE || p.nodes[declaration].left >= 0 { return; }
        if !((symbol.flags & S_GLOBAL) != 0 && check_literal_tree(p, node, 0) || check_float(check_numeric_value_type(p, n.type_id)) && check_float_literal_tree(p, node, 0)) { return; }
        let index = check_variable_index(c, n.symbol);
        if index >= 0 {
            if watch_chk_rec_active && (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) != 0 {
                if watch_chk_rec_frames.len > 0 && n.symbol < watch_chk_decls {
                    watch_chk_rec_guses.push(WatchChkRecGlobUse { sym: n.symbol as i32, kind: 0, call_at: watch_chk_rec_calls.len as i32, tok: n.token });
                } else { watch_chk_glob_var_writes += 1; }
            }
            if c.variables[index].writable_use >= 0 { diagnose(p, n.token, "use as a literal depends on a named constant bound to a writable reference"); }
            if c.variables[index].literal_use < 0 {
                c.variables[index].literal_use = n.token;
            }
        }
        check_rely_named(p, c, p.nodes[declaration].right, depth + 1); return;
    }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_CALL || n.kind == N_IMPORT { return; }
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        for index in 0..values.count { check_rely_named(p, c, check_list_at(c, values, index), depth + 1); }
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_rely_named(p, c, n.last, depth + 1); }
        return;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_rely_named(p, c, n.last, depth + 1); return; }
    if n.kind == N_IF {
        check_rely_named(p, c, n.right, depth + 1);
        check_rely_named(p, c, n.third, depth + 1); return;
    }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { check_rely_named(p, c, p.nodes[arm].right, depth + 1); arm = p.nodes[arm].next; }
        return;
    }
    check_rely_named(p, c, n.left, depth + 1); check_rely_named(p, c, n.right, depth + 1); check_rely_named(p, c, n.third, depth + 1);
}
recursive fn check_constant_names(p: Program&, c: Checker&, node: i64, depth: i64 = 0, depend: bool = true) {
    if node < 0 || depth > 64 { return; }
    let n = p.nodes[node];
    if n.kind == N_NAME {
        check_parameter_default_name(p, c, node, false);
        var symbol: i64 = n.symbol; if symbol < 0 { symbol = check_lookup_name(p, c, node); } if symbol < 0 { return; }
        let binding = p.symbols[symbol];
        if (binding.flags & S_GLOBAL) == 0 {
            diagnose(p, n.token, "compile-time constant names a local binding or type parameter"); return;
        }
        if !depend || (binding.flags & S_MUTABLE) != 0 || binding.node < 0 || p.nodes[binding.node].kind != N_VARIABLE { return; }
        let index = check_variable_index(c, symbol);
        if index >= 0 {
            if watch_chk_rec_active && (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) != 0 {
                if watch_chk_rec_frames.len > 0 && symbol < watch_chk_decls {
                    watch_chk_rec_guses.push(WatchChkRecGlobUse { sym: symbol as i32, kind: 1, call_at: watch_chk_rec_calls.len as i32, tok: n.token });
                } else { watch_chk_glob_var_writes += 1; }
            }
            if c.variables[index].writable_use >= 0 { diagnose(p, n.token, "compile-time constant depends on a binding taken by writable reference"); }
            if c.variables[index].literal_use < 0 {
                c.variables[index].literal_use = n.token;
            }
        }
        check_constant_names(p, c, p.nodes[binding.node].right, depth + 1); return;
    }
    if n.kind == N_MEMBER && (token_is(p, n.token, "len") || token_is(p, n.token, "cap")) {
        let extent = check_constant_extent(p, c, n.left, token_is(p, n.token, "cap"), 0);
        check_constant_names(p, c, n.left, depth + 1, depend && !extent.extent_fixed); return;
    }
    if n.kind == N_ARRAY || n.kind == N_FILL { check_constant_names(p, c, n.right, depth + 1); return; }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT { return; }
    if n.kind == N_CALL {
        if n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 {
            let builtin = p.symbols[n.symbol].index;
            if builtin == 21 || builtin == 22 {
                let extent = check_constant_extent(p, c, n.first, builtin == 22, 0);
                check_constant_names(p, c, n.first, depth + 1, depend && !extent.extent_fixed);
            }
        }
        return;
    }
    check_constant_names(p, c, n.left, depth + 1, depend); check_constant_names(p, c, n.right, depth + 1, depend);
    check_constant_names(p, c, n.third, depth + 1, depend);
}
fn check_nonnegative_get(c: Checker&, node: i64) -> i64 {
    if node < 0 || node >= c.node_nonnegative.len { return -2; }
    return c.node_nonnegative[node];
}
fn check_nonnegative_set(c: Checker&, node: i64, proof: i64) {
    if node >= c.node_nonnegative.len {
        if proof == -2 { return; }
        c.node_nonnegative.resize(node + 1, -2);
    }
    c.node_nonnegative[node] = proof;
}
fn check_nonnegative_rely(p: Program&, c: Checker&, proof: i64, token: i64) {
    var symbol = proof;
    while symbol >= 0 {
        let index = check_variable_index(c, symbol); if index < 0 { return; }
        let value = c.variables[index];
        if watch_chk_rec_active && (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) != 0 {
            if watch_chk_rec_frames.len > 0 && symbol < watch_chk_decls {
                watch_chk_rec_guses.push(WatchChkRecGlobUse { sym: symbol as i32, kind: 2, call_at: watch_chk_rec_calls.len as i32, tok: token as i32 });
            } else { watch_chk_glob_var_writes += 1; }
        }
        if value.writable_use >= 0 { diagnose(p, token, "comparison relies on a non-negative binding already exposed through a writable reference"); }
        if value.nonnegative_use < 0 {
            c.variables[index].nonnegative_use = token;
        }
        symbol = value.nonnegative;
    }
}
fn check_nonnegative_result(p: Program&, c: Checker&, node: i64, orig_kind: i64, orig_integer: i64, orig_flags: i64, orig_right: i64, orig_third: i64, result: i64) {
    var proof = -2;
    if result >= 0 && p.types[result].kind == TY_INT {
        let n: const Node& = p.nodes[node];
        if orig_kind == N_INTEGER && (orig_integer >= 0 || (orig_flags & F_UNSIGNED) != 0) { proof = -1; }
        else if orig_kind == N_NAME && n.symbol >= 0 {
            let index = check_variable_index(c, n.symbol);
            if index >= 0 && c.variables[index].nonnegative >= -1 { proof = n.symbol; }
        } else if n.kind == N_CALL && (n.flags & F_PROPERTY) != 0 && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 {
            let builtin = p.symbols[n.symbol].index;
            if builtin == 21 || builtin == 22 { proof = -1; }
        } else if orig_kind == N_BLOCK && (n.flags & F_TAIL) != 0 && (n.flags & F_EARLY) == 0 {
            proof = check_nonnegative_get(c, n.last);
        } else if orig_kind == N_IF && orig_third >= 0 {
            if check_bottom(p, orig_right) { proof = check_nonnegative_get(c, orig_third); }
            else if check_bottom(p, orig_third) { proof = check_nonnegative_get(c, orig_right); }
            else if check_integer_constants(p, c, node) {
                let constants = check_flex_integer(p, c, node);
                if constants.valid && !constants.flexible && constants.minimum >= 0 { check_rely_named(p, c, node); proof = -1; }
            }
        } else if orig_kind == N_MATCH && check_integer_constants(p, c, node) {
            let constants = check_flex_integer(p, c, node);
            if constants.valid && !constants.flexible && constants.minimum >= 0 { check_rely_named(p, c, node); proof = -1; }
        }
    }
    check_nonnegative_set(c, node, proof);
}
fn check_named_writable(p: Program&, c: Checker&, root: i64, token: i64) {
    let index = check_variable_index(c, root); if index < 0 { return; }
    if watch_chk_rec_active && (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) != 0 {
        if watch_chk_rec_frames.len > 0 && root < watch_chk_decls {
            watch_chk_rec_guses.push(WatchChkRecGlobUse { sym: root as i32, kind: 3, call_at: watch_chk_rec_calls.len as i32, tok: token as i32 });
        } else { watch_chk_glob_var_writes += 1; }
    }
    if c.variables[index].nonnegative_use >= 0 { diagnose(p, token, "writable reference may invalidate a comparison that relies on a non-negative binding"); }
    if c.variables[index].literal_use >= 0 { diagnose(p, token, "named constant is bound to a writable reference after a use depends on its initializer value"); }
    if c.variables[index].writable_use < 0 {
        c.variables[index].writable_use = token;
    }
}
fn check_wrap_numeric_cast(p: Program&, node: i64, type_id: i64) {
    let original = p.nodes[node]; var inner = original; inner.next = -1; inner.flags &= ~F_TAIL;
    let left = p.nodes.len; p.nodes.push(inner); node_copy_extra(p, left, node, inner.flags);
    let syntax = operation_type(p, type_id, original.token);
    p.nodes[node] = Node { flags: F_CHECKED | F_SYNTHETIC | (original.flags & F_TAIL), kind: N_CAST as i32,
                    token: original.token, next: original.next, left: left as i32, right: syntax as i32,
                    type_id: type_id as i32, scope: original.scope };
}
recursive fn check_retype_float(p: Program&, c: Checker&, node: i64, type_id: i64) {
    if node < 0 || p.nodes[node].type_id == type_id { return; }
    let n = p.nodes[node];
    if check_integer(check_numeric_value_type(p, n.type_id)) { check_wrap_numeric_cast(p, node, type_id); return; }
    if n.kind == N_FLOAT { p.nodes[node].type_id = type_id as i32; return; }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_retype_float(p, c, n.last, type_id); p.nodes[node].type_id = type_id as i32; return; }
    if n.kind == N_IF {
        check_retype_float(p, c, n.right, type_id); check_retype_float(p, c, n.third, type_id); p.nodes[node].type_id = type_id as i32; return;
    }
    if n.kind == N_BINARY && !check_float_constant_tree(p, node, 0) {
        check_retype_float(p, c, n.left, type_id); check_retype_float(p, c, n.right, type_id);
        p.nodes[node].type_id = type_id as i32; p.nodes[node].aux = type_id as i32; return;
    }
    if n.kind == N_UNARY && n.integer == T_MINUS && !check_float_constant_tree(p, node, 0) {
        check_retype_float(p, c, n.left, type_id); p.nodes[node].type_id = type_id as i32; return;
    }
    // Named literal-like floats keep their stored f64 value. Their use
    // rounds that value; only an unfixed computation changes its operations.
    check_wrap_numeric_cast(p, node, type_id);
}

recursive fn check_complement_input(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> CheckConstant {
    if node < 0 || depth > 64 { return CheckConstant {}; }
    let kind = p.nodes[node].kind;
    if kind == N_UNARY && p.nodes[node].integer == T_BITNOT {
        let n_left = p.nodes[node].left;
        let value = check_constant(p, c, n_left, 0);
        if value.valid && value.value >= 0 && check_literal_tree(p, n_left, 0) { return value; }
    }
    if kind == N_NAME {
        var symbol: i64 = p.nodes[node].symbol; if symbol < 0 { symbol = check_lookup_name(p, c, node); }
        if symbol >= 0 && (p.symbols[symbol].flags & (S_GLOBAL | S_MUTABLE)) == S_GLOBAL {
            let declaration = p.symbols[symbol].node;
            if declaration >= 0 && p.nodes[declaration].kind == N_VARIABLE && p.nodes[declaration].left < 0 { return check_complement_input(p, c, p.nodes[declaration].right, depth + 1); }
        }
    }
    return CheckConstant {};
}
fn check_width_constant(p: Program&, c: Checker&, node: i64, expected: i64) -> CheckConstant {
    let destination = check_numeric_value_type(p, expected);
    if !check_integer(destination) { return CheckConstant {}; }
    let input = check_complement_input(p, c, node);
    if !input.valid || input.value > check_max(destination) { return CheckConstant {}; }
    var value = ~input.value;
    if check_unsigned(destination) && check_integer_bits(destination) < 64 { value = value & ((1 << check_integer_bits(destination)) - 1); }
    return CheckConstant { valid: true, value: value };
}
recursive fn check_empty_tree(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    // default<T[:]>() is a typed empty slice, not an untyped [] literal.
    if n.kind == N_ARRAY { return n.first < 0 && n.right < 0 && !((n.flags & F_DEFAULT) != 0 && n.type_id >= 0 && p.types[n.type_id].kind == TY_SLICE); }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_empty_tree(p, n.last); }
    if n.kind == N_IF { return n.third >= 0 && check_empty_tree(p, n.right) && check_empty_tree(p, n.third); }
    if n.kind == N_MATCH {
        if n.first < 0 { return false; }
        var arm = n.first;
        while arm >= 0 { if !check_empty_tree(p, p.nodes[arm].right) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    return false;
}
recursive fn check_branch_array_literal(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    // default<T[:]>() is an empty slice of no storage, not a temporary.
    if n.kind == N_ARRAY && n.first < 0 && (n.flags & F_DEFAULT) != 0 && n.type_id >= 0 && p.types[n.type_id].kind == TY_SLICE { return false; }
    if n.kind == N_ARRAY || n.kind == N_FILL { return true; }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_branch_array_literal(p, n.last); }
    if n.kind == N_IF { return check_branch_array_literal(p, n.right) || check_branch_array_literal(p, n.third); }
    if n.kind == N_MATCH { var arm = n.first; while arm >= 0 { if check_branch_array_literal(p, p.nodes[arm].right) { return true; } arm = p.nodes[arm].next; } }
    return false;
}
fn check_storage_type(p: Program&, node: i64) -> i64 {
    let n: const Node& = p.nodes[node];
    if n.kind == N_NAME && n.symbol >= 0 && n.symbol < p.symbols.len { return p.symbols[n.symbol].type_id; }
    if n.kind == N_MEMBER && n.symbol >= 0 { return p.nodes[n.symbol].type_id; }
    if n.kind == N_INDEX {
        var array: i64 = p.nodes[n.left].type_id;
        while array >= 0 && p.types[array].kind == TY_REF { array = p.types[array].element; }
        if array >= 0 && (p.types[array].kind == TY_ARRAY || p.types[array].kind == TY_SLICE) { return p.types[array].element; }
    }
    if n.kind == N_UNARY && n.integer == T_MUL {
        let reference = p.nodes[n.left].type_id;
        if reference >= 0 && p.types[reference].kind == TY_REF { return p.types[reference].element; }
    }
    return n.type_id;
}
recursive fn check_exit_conversion(p: Program&, c: Checker&, node: i64, target: i64, expected: i64) -> i64 {
    if node < 0 { return 0; }
    let kind = p.nodes[node].kind;
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_IMPORT { return 0; }
    let n_left = p.nodes[node].left;
    if kind == N_BREAK && p.nodes[node].symbol == target {
        if n_left < 0 { if expected == TYPE_VOID { return 0; } return -1; }
        return check_conversion(p, c, n_left, p.nodes[n_left].type_id, expected);
    }
    let n_right = p.nodes[node].right; let n_third = p.nodes[node].third;
    var score = 0; var child = p.nodes[node].first;
    while child >= 0 { let value = check_exit_conversion(p, c, child, target, expected); if value < 0 { return -1; } if value > score { score = value; } child = p.nodes[child].next; }
    let left = check_exit_conversion(p, c, n_left, target, expected); if left < 0 { return -1; } if left > score { score = left; }
    let right = check_exit_conversion(p, c, n_right, target, expected); if right < 0 { return -1; } if right > score { score = right; }
    if kind != N_CALL { let third = check_exit_conversion(p, c, n_third, target, expected); if third < 0 { return -1; } if third > score { score = third; } }
    return score;
}
recursive fn check_exit_expect(p: Program&, c: Checker&, node: i64, target: i64, expected: i64) {
    if node < 0 { return; }
    let kind = p.nodes[node].kind;
    if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_IMPORT { return; }
    let n_left = p.nodes[node].left;
    if kind == N_BREAK && p.nodes[node].symbol == target {
        if n_left >= 0 {
            check_value(p, c, n_left, expected);
            check_copy_roots(c, target, n_left);
        }
        return;
    }
    let n_right = p.nodes[node].right; let n_third = p.nodes[node].third;
    var child = p.nodes[node].first;
    while child >= 0 { check_exit_expect(p, c, child, target, expected); child = p.nodes[child].next; }
    check_exit_expect(p, c, n_left, target, expected); check_exit_expect(p, c, n_right, target, expected);
    if kind != N_CALL { check_exit_expect(p, c, n_third, target, expected); }
}
// default<T>() of a fixed array is a value, not a literal: converting it to a
// static capacity it exceeds aborts at run time like any stored array (§4.2,
// §9.3). It keeps its own type, and the conversion checks its length.
fn check_default_overflow(p: Program&, node: i64, source: i64, destination: i64) -> bool {
    if node < 0 || source < 0 || destination < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind != N_ARRAY && n.kind != N_FILL || (n.flags & F_DEFAULT) == 0 { return false; }
    let s: const Type& = p.types[source]; let d: const Type& = p.types[destination];
    return s.kind == TY_ARRAY && s.array_kind == A_FIXED && d.kind == TY_ARRAY && d.array_kind == A_LIMITED &&
        d.count >= 0 && s.count > d.count && check_same_type(p, s.element, d.element);
}
recursive fn check_conversion(p: Program&, c: Checker&, expression: i64, source_type: i64, destination_type: i64) -> i64 {
    if destination_type < 0 { return 0; }
    let expr_kind = p.nodes[expression].kind;
    let dst_kind = p.types[destination_type].kind;
    if source_type == destination_type && p.types[destination_type].index_type < 0 &&
       expr_kind != N_ARRAY && expr_kind != N_FILL && expr_kind != N_LOOP &&
       expr_kind != N_BLOCK && expr_kind != N_IF && expr_kind != N_MATCH &&
       !(expr_kind == N_UNARY && dst_kind == TY_REF) {
        return 0;
    }
    if check_bottom(p, expression) { return 0; }
    if dst_kind == TY_INT && p.types[destination_type].index_type >= 0 {
        let actual = check_index_value(p, expression, source_type);
        if actual < 0 || p.types[actual].kind != TY_INT || p.types[actual].index_type < 0 { return -1; }
        let a: const Type& = p.types[actual]; let d: const Type& = p.types[destination_type];
        if a.pool != d.pool || (a.flags & F_BOUND_TYPE) != 0 && (d.flags & F_BOUND_TYPE) == 0 || a.count > d.count { return -1; }
        if check_same_type(p, actual, destination_type) { return 0; } return 2;
    }
    var source = check_numeric_value_type(p, source_type); let destination = check_numeric_value_type(p, destination_type);
    if destination >= 0 && p.types[destination].kind == TY_REF {
        source = source_type;
        if expr_kind == N_UNARY && p.nodes[expression].integer == T_MUL && (p.nodes[expression].flags & F_SYNTHETIC) != 0 {
            let nl = p.nodes[expression].left;
            return check_conversion(p, c, nl, p.nodes[nl].type_id, destination);
        }
        // Binding storage by reference never adds const to the referenced
        // type: a reference to a const slice could rebind a mutable one to a
        // read-only view (upstream UnifyArgRaw: the pointee must be TypeEq).
        let storage = check_storage_type(p, expression); let pointee = p.types[destination].element;
        if check_addressable(p, expression) && check_operation_same(p, storage, pointee) &&
           !((p.types[pointee].flags & TF_CONST) != 0 && (p.types[storage].flags & TF_CONST) == 0) { source = pointee; }
    }
    if destination < 0 || check_bottom(p, expression) { return 0; }
    if source < 0 { return -1; }
    let b_flags = p.nodes[expression].flags;
    if !c.literal_comparison && (expr_kind == N_ARRAY || expr_kind == N_FILL) && p.nodes[expression].first >= 0 &&
       (p.types[destination].kind == TY_SLICE || p.types[destination].kind == TY_REF) && check_size_class(p, source, 0) > 0 { return -1; }
    if expr_kind == N_LOOP { return check_exit_conversion(p, c, p.nodes[expression].right, expression, destination); }
    if expr_kind == N_BLOCK && (b_flags & F_EARLY) != 0 {
        let exits = check_exit_conversion(p, c, expression, expression, destination);
        if exits < 0 { return -1; }
        let blast = p.nodes[expression].last;
        if (b_flags & F_TAIL) == 0 || blast < 0 || check_bottom(p, blast) {
            if source == TYPE_VOID && destination != TYPE_VOID { return -1; }
            return exits;
        }
    }
    if expr_kind == N_BLOCK && (b_flags & F_TAIL) != 0 && p.nodes[expression].last >= 0 {
        let blast = p.nodes[expression].last;
        return check_conversion(p, c, blast, p.nodes[blast].type_id, destination);
    }
    if expr_kind == N_IF {
        let bthird = p.nodes[expression].third;
        if bthird < 0 { return -1; }
        let bright = p.nodes[expression].right;
        let a = check_conversion(p, c, bright, p.nodes[bright].type_id, destination);
        let b = check_conversion(p, c, bthird, p.nodes[bthird].type_id, destination);
        if a < 0 || b < 0 { return -1; }
        if a > b { return a; } return b;
    }
    if expr_kind == N_MATCH {
        var arm = p.nodes[expression].first; var score = 0;
        while arm >= 0 {
            let body = p.nodes[arm].right; let conversion = check_conversion(p, c, body, p.nodes[body].type_id, destination);
            if conversion < 0 { return -1; }
            if conversion > score { score = conversion; } arm = p.nodes[arm].next;
        }
        return score;
    }
    if check_same_type(p, source, destination) { return 0; }
    if check_integer(destination) && check_flex_fits(p, c, expression, destination) { return 1; }
    if check_literal_parameter(p, expression) && (check_integer(source) || check_float(source)) &&
       (check_float(destination) || check_integer(source) && check_integer(destination)) { return 1; }
    if check_width_constant(p, c, expression, destination).valid { return 1; }
    let sk = p.types[source].kind; let dk = p.types[destination].kind;
    if sk == TY_GENERIC || dk == TY_GENERIC { return 1; }
    if sk == TY_BOOL && dk == TY_BOOL { return 1; }
    if expr_kind == N_INTEGER && check_integer(destination) {
        if (b_flags & F_UNSIGNED) != 0 { if destination == TYPE_U64 { return 1; } return -1; }
        let n_int = p.nodes[expression].integer;
        if n_int >= check_min(destination) && n_int <= check_max(destination) { return 1; }
        return -1;
    }
    if check_integer(destination) && check_literal_tree(p, expression, 0) {
        let constant = check_constant(p, c, expression, 0);
        // A u64 constant above i64.max is held as a negative value; it fits only u64.
        if constant.valid && check_constant_fits(constant, destination) { return 1; }
    }
    if check_float(destination) && check_float_literal_tree(p, expression, 0) { return 1; }
    if check_integer(source) && check_float(destination) { return 4; }
    if source == TYPE_F32 && destination == TYPE_F64 { return 2; }
    if check_integer(source) && check_integer(destination) {
        let sb = check_integer_bits(source); let db = check_integer_bits(destination);
        if check_unsigned(source) == check_unsigned(destination) && sb < db { return 2; }
        if check_unsigned(source) && !check_unsigned(destination) && sb < db { return 2; }
    }
    let s_elem = p.types[source].element; let d_elem = p.types[destination].element;
    let s_flags = p.types[source].flags; let d_flags = p.types[destination].flags;
    if sk == TY_REF && dk != TY_REF {
        if dk == TY_SLICE && (s_flags & TF_CONST) != 0 && (d_flags & TF_CONST) == 0 && s_elem >= 0 &&
           (p.types[s_elem].kind == TY_ARRAY || p.types[s_elem].kind == TY_SLICE) { return -1; }
        return check_conversion(p, c, expression, s_elem, destination);
    }
    if dk == TY_REF {
        if expr_kind == N_NULL && (d_flags & TF_OPTIONAL) != 0 { return 1; }
        if sk == TY_REF && check_operation_same(p, s_elem, d_elem) {
            if (s_flags & TF_CONST) != 0 && (d_flags & TF_CONST) == 0 { return -1; }
            if (s_flags & TF_OPTIONAL) != 0 && (d_flags & TF_OPTIONAL) == 0 { return -1; }
            // Relative widths describe stored offsets. Loaded references
            // convert as pointers; the lifetime pass proves each relative store.
            return 1;
        }
        if check_same_type(p, source, d_elem) && check_addressable(p, expression) { return 2; }
    }
    if (expr_kind == N_ARRAY || expr_kind == N_FILL) && sk == TY_ARRAY && (dk == TY_ARRAY || dk == TY_SLICE) {
        if dk == TY_ARRAY && p.types[destination].array_kind == A_FIXED && p.types[source].count != p.types[destination].count { return -1; }
        if check_default_overflow(p, expression, source, destination) { return 3; }
        if dk == TY_ARRAY && p.types[destination].array_kind == A_LIMITED && p.types[destination].count >= 0 && p.types[source].count > p.types[destination].count { return -1; }
        var element = p.nodes[expression].first;
        while element >= 0 {
            if check_conversion(p, c, element, p.nodes[element].type_id, d_elem) < 0 { return -1; }
            element = p.nodes[element].next;
        }
        return 2;
    }
    if sk == TY_ARRAY && s_elem < 0 && check_empty_tree(p, expression) && (dk == TY_ARRAY || dk == TY_SLICE) { return 2; }
    if dk == TY_SLICE && (sk == TY_ARRAY || sk == TY_SLICE) &&
       check_same_type(p, s_elem, d_elem) {
        let actual = p.nodes[expression].type_id;
        let whole = actual >= 0 && (p.types[actual].kind == TY_ARRAY || p.types[actual].kind == TY_SLICE);
        if (d_flags & TF_CONST) == 0 && expr_kind != N_STRING && ((s_flags & TF_CONST) != 0 || whole && check_readonly(p, c, expression)) { return -1; }
        return 2;
    }
    if dk == TY_ARRAY && (sk == TY_ARRAY || sk == TY_SLICE) && check_same_type(p, s_elem, d_elem) {
        if p.types[destination].array_kind == A_FIXED && p.types[source].count >= 0 && p.types[destination].count != p.types[source].count { return -1; }
        // Only a literal must fit a static capacity when compiled (§4.2);
        // a stored array's length is checked against it at run time (§9.3).
        return 3;
    }
    if expr_kind == N_STRING && dk == TY_ARRAY && d_elem == TYPE_U8 { return 2; }
    if dk == TY_ENUM && sk == TY_STRUCT && p.types[source].pool >= 0 && p.types[p.types[source].pool].declaration == p.types[destination].declaration { return 1; }
    if sk == TY_ENUM && dk == TY_ENUM && p.types[source].declaration == p.types[destination].declaration { return 2; }
    if sk == TY_STRUCT && dk == TY_STRUCT && p.types[source].declaration == p.types[destination].declaration && (s_flags & ~TF_CONST) == (d_flags & ~TF_CONST) { return 1; }
    if sk == TY_TUPLE && dk == TY_TUPLE && p.types[source].count == p.types[destination].count {
        var sp = p.types[source].first; var dp = p.types[destination].first; var score = 0;
        while sp >= 0 && dp >= 0 {
            let conversion = check_conversion(p, c, expression, p.nodes[sp].type_id, p.nodes[dp].type_id);
            if conversion < 0 { return -1; } if conversion > score { score = conversion; }
            sp = p.nodes[sp].next; dp = p.nodes[dp].next;
        }
        return score;
    }
    return -1;
}
inline fn check_retarget_exits(p: Program&, node: i64, previous: i64, replacement: i64) {
    if node < 0 { return; }
    let rk = p.nodes[replacement].kind;
    if rk != N_BLOCK && rk != N_WHILE && rk != N_FOR && rk != N_LOOP { return; }
    check_retarget_exits_walk(p, node, previous, replacement);
}
recursive fn check_retarget_exits_walk(p: Program&, node: i64, previous: i64, replacement: i64) {
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    if kind >= N_INTEGER && kind <= N_NAME || kind == N_EMPTY || kind == N_FUNCTION || kind == N_FUNCTION_VALUE { return; }
    if (kind == N_BREAK || kind == N_CONTINUE) && n.symbol == previous { p.nodes[node].symbol = replacement as i32; }
    var child = n.first;
    while child >= 0 {
        let ck = p.nodes[child].kind;
        if ck < N_INTEGER || ck > N_NAME { check_retarget_exits_walk(p, child, previous, replacement); }
        child = p.nodes[child].next;
    }
    // A break's values are the list at its left; a later one may hold an exit.
    if kind == N_BREAK {
        child = n.left;
        while child >= 0 {
            let ck = p.nodes[child].kind;
            if ck < N_INTEGER || ck > N_NAME { check_retarget_exits_walk(p, child, previous, replacement); }
            child = p.nodes[child].next;
        }
    } else if n.left >= 0 {
        let lk = p.nodes[n.left].kind;
        if lk < N_INTEGER || lk > N_NAME { check_retarget_exits_walk(p, n.left, previous, replacement); }
    }
    if n.right >= 0 {
        let rk = p.nodes[n.right].kind;
        if rk < N_INTEGER || rk > N_NAME { check_retarget_exits_walk(p, n.right, previous, replacement); }
    }
    if n.third >= 0 {
        let tk = p.nodes[n.third].kind;
        if tk < N_INTEGER || tk > N_NAME { check_retarget_exits_walk(p, n.third, previous, replacement); }
    }
}

fn check_wrap_unary(p: Program&, node: i64, op: i64, ty: i64) {
    var original = p.nodes[node]; let next = original.next; original.next = -1;
    let inner = p.nodes.len; p.nodes.push(original); node_copy_extra(p, inner, node, original.flags);
    check_retarget_exits(p, inner, node, inner);
    p.nodes[node] = Node { integer: op, flags: F_CHECKED | F_SYNTHETIC | (original.flags & F_TAIL), kind: N_UNARY as i32,
                    token: original.token, next: next, left: inner as i32, type_id: ty as i32, scope: original.scope };
    set_node_coerced_type(p, node, node_coerced_type(p, inner));
    if op == T_MUL { p.nodes[node].aux = ty as i32; }
}
fn check_mark_coercion(p: Program&, expression: i64, expected: i64) {
    var node = expression;
    while node >= 0 {
        set_node_coerced_type(p, node, expected); let n = p.nodes[node];
        if n.kind != N_UNARY || n.integer != T_MUL || (n.flags & F_SYNTHETIC) == 0 { break; }
        node = n.left;
    }
}
// Rich error-only diagnostic helpers (never called on valid programs).
inline fn diag_lower_byte(b: u8) -> u8 {
    if b >= 'A' && b <= 'Z' { return b + 32; }
    return b;
}
fn diag_edit_distance(a: const u8[:], b: const u8[:], limit: i64) -> i64 {
    let m = a.len; let n = b.len;
    if m == 0 || n == 0 || m > 64 || n > 64 { return limit + 1; }
    var diff = m - n; if diff < 0 { diff = -diff; }
    if diff > limit { return limit + 1; }
    var prev2: i64[65] = [0; 65];
    var prev: i64[65] = [0; 65];
    var curr: i64[65] = [0; 65];
    for j in 0..n + 1 { prev[j] = j; prev2[j] = j; }
    for i in 1..m + 1 {
        curr[0] = i;
        var row_min = i;
        let ca = diag_lower_byte(a[i - 1]);
        var ca_prev: u8 = 0; if i > 1 { ca_prev = diag_lower_byte(a[i - 2]); }
        for j in 1..n + 1 {
            let cb = diag_lower_byte(b[j - 1]);
            var cost: i64 = 1;
            if ca == cb { cost = 0; }
            var best = prev[j] + 1;
            if curr[j - 1] + 1 < best { best = curr[j - 1] + 1; }
            if prev[j - 1] + cost < best { best = prev[j - 1] + cost; }
            if i > 1 && j > 1 && ca == diag_lower_byte(b[j - 2]) && ca_prev == cb {
                if prev2[j - 2] + 1 < best { best = prev2[j - 2] + 1; }
            }
            curr[j] = best;
            if best < row_min { row_min = best; }
        }
        if row_min > limit { return limit + 1; }
        for j in 0..n + 1 { prev2[j] = prev[j]; prev[j] = curr[j]; }
    }
    return prev[n];
}
fn diag_consider_symbol(p: Program&, sym_id: i64, want: const u8[:], role: i64, best_tok: i64&, best_dist: i64&) {
    if sym_id < 0 || sym_id >= p.symbols.len { return; }
    let s: const Symbol& = p.symbols[sym_id];
    if s.name_token < 0 || s.name_token >= p.tokens.len { return; }
    if (s.flags & S_BUILTIN) != 0 { return; }
    if role == S_TYPE && (s.flags & S_TYPE) == 0 { return; }
    if role == S_FUNCTION && (s.flags & S_FUNCTION) == 0 { return; }
    if role == 0 && (s.flags & S_TYPE) != 0 { return; }
    let cand = token_text(p, s.name_token);
    if cand.len == 0 || (cand.len >= 2 && cand[0] == '_' && cand[1] == '_') { return; }
    if same_bytes(cand, want) { return; }
    var lim = 2; if want.len <= 3 { lim = 1; }
    let d = diag_edit_distance(want, cand, lim);
    if d < best_dist { best_dist = d; best_tok = s.name_token; }
}
fn diag_suggest_name(p: Program&, c: Checker&, want: const u8[:], scope: i64, role: i64, out: u8[>..]&) -> bool {
    if want.len < 2 || want.len > 64 { return false; }
    var best_tok: i64 = -1;
    var best_dist: i64 = 3;
    var cur = scope;
    var steps: i64 = 0;
    var has_large = false;
    while cur >= 0 && cur < c.scopes.len && steps < 128 {
        let sc: const CheckScope& = c.scopes[cur];
        let cnt = sc.decl_count as i64;
        if cnt > 0 && cnt <= 4 {
            for k in 0..cnt {
                diag_consider_symbol(p, sc.small_decls[k] as i64, want, role, best_tok, best_dist);
            }
        } else if cnt > 4 { has_large = true; }
        cur = sc.parent; steps += 1;
    }
    if has_large {
        for li in 0..c.linked.len {
            let sym_id = c.linked[li] as i64;
            let lsc = c.link_scopes[sym_id] as i64;
            var vis = false;
            var walk = scope; var wg: i64 = 0;
            while walk >= 0 && walk < c.scopes.len && wg < 128 {
                if walk == lsc { vis = true; break; }
                walk = c.scopes[walk].parent; wg += 1;
            }
            if vis { diag_consider_symbol(p, sym_id, want, role, best_tok, best_dist); }
        }
    }
    if best_tok >= 0 {
        out.append("; did you mean `"); out.append(token_text(p, best_tok)); out.append("`?");
        return true;
    }
    return false;
}
fn diag_suggest_type(p: Program&, c: Checker&, want: const u8[:], scope: i64, out: u8[>..]&) -> bool {
    if want.len < 2 || want.len > 64 { return false; }
    var lim = 2; if want.len <= 3 { lim = 1; }
    var best_prim: const u8[:] = ""; var prim_dist: i64 = 3;
    for prim in ["i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "f32", "f64", "bool", "void", "varint"] {
        let d = diag_edit_distance(want, prim, lim);
        if d < prim_dist { prim_dist = d; best_prim = prim; }
    }
    var best_tok: i64 = -1; var best_dist = prim_dist;
    var cur = scope; var steps: i64 = 0; var has_large = false;
    while cur >= 0 && cur < c.scopes.len && steps < 128 {
        let sc: const CheckScope& = c.scopes[cur];
        let cnt = sc.decl_count as i64;
        if cnt > 0 && cnt <= 4 {
            for k in 0..cnt { diag_consider_symbol(p, sc.small_decls[k] as i64, want, S_TYPE, best_tok, best_dist); }
        } else if cnt > 4 { has_large = true; }
        cur = sc.parent; steps += 1;
    }
    if has_large {
        for li in 0..c.linked.len {
            let sym_id = c.linked[li] as i64;
            let lsc = c.link_scopes[sym_id] as i64;
            var vis = false; var walk = scope; var wg: i64 = 0;
            while walk >= 0 && walk < c.scopes.len && wg < 128 {
                if walk == lsc { vis = true; break; }
                walk = c.scopes[walk].parent; wg += 1;
            }
            if vis { diag_consider_symbol(p, sym_id, want, S_TYPE, best_tok, best_dist); }
        }
    }
    if best_tok >= 0 {
        out.append("; did you mean `"); out.append(token_text(p, best_tok)); out.append("`?");
        return true;
    }
    if best_prim.len > 0 {
        out.append("; did you mean `"); out.append(best_prim); out.append("`?");
        return true;
    }
    return false;
}
fn diag_suggest_member(p: Program&, first: i64, want: const u8[:], label: const u8[:], out: u8[>..]&) {
    var best_tok: i64 = -1; var best_dist: i64 = 3;
    var lim = 2; if want.len <= 3 { lim = 1; }
    var at = first; var count: i64 = 0;
    while at >= 0 {
        let n: const Node& = p.nodes[at];
        if (n.flags & F_PAD) == 0 && n.token >= 0 {
            count += 1;
            let name = token_text(p, n.token);
            let d = diag_edit_distance(want, name, lim);
            if d < best_dist { best_dist = d; best_tok = n.token; }
        }
        at = n.next;
    }
    if best_tok >= 0 {
        out.append("; did you mean `"); out.append(token_text(p, best_tok)); out.append("`?");
        return;
    }
    if count > 0 {
        out.append("\n  note: available "); out.append(label); out.append(": ");
        at = first; var shown: i64 = 0;
        while at >= 0 && shown < 8 {
            let n: const Node& = p.nodes[at];
            if (n.flags & F_PAD) == 0 && n.token >= 0 {
                if shown > 0 { out.append(", "); }
                out.push('`'); out.append(token_text(p, n.token)); out.push('`');
                shown += 1;
            }
            at = n.next;
        }
        if count > 8 { out.append(", ..."); }
    }
}
fn diag_append_type(p: Program&, ty: i64, out: u8[>..]&) {
    if ty < 0 || ty >= p.types.len { out.append("<unknown>"); return; }
    render_type_name(p, ty, out);
}
fn diag_append_fn_sig(p: Program&, fn_node: i64, out: u8[>..]&) {
    let n: const Node& = p.nodes[fn_node];
    out.append("fn ");
    if n.token >= 0 { out.append(token_text(p, n.token)); }
    if n.third >= 0 {
        out.push('<'); var gp = n.third; var gi: i64 = 0;
        while gp >= 0 {
            if gi > 0 { out.append(", "); }
            out.append(token_text(p, p.nodes[gp].token));
            gp = p.nodes[gp].next; gi += 1;
        }
        out.push('>');
    }
    out.push('(');
    var param = n.first; var pi: i64 = 0;
    while param >= 0 {
        if pi > 0 { out.append(", "); }
        let pn: const Node& = p.nodes[param];
        if pn.token >= 0 { out.append(token_text(p, pn.token)); out.append(": "); }
        diag_append_type(p, pn.type_id, out);
        if pn.right >= 0 { out.append(" = ..."); }
        param = pn.next; pi += 1;
    }
    out.push(')');
    if n.type_id >= 0 && p.types[n.type_id].kind == TY_FN {
        let ret = p.types[n.type_id].element;
        if ret >= 0 && ret != TYPE_VOID { out.append(" -> "); diag_append_type(p, ret, out); }
    }
}
fn diag_conversion_help(p: Program&, src: i64, dst: i64, out: u8[>..]&) {
    if src < 0 || dst < 0 || src >= p.types.len || dst >= p.types.len { return; }
    let st: const Type& = p.types[src]; let dt: const Type& = p.types[dst];
    if (st.kind == TY_REF || st.kind == TY_SLICE) && st.kind == dt.kind &&
       (st.flags & TF_CONST) != 0 && (dt.flags & TF_CONST) == 0 {
        out.append("\n  help: cannot drop `const` when converting to a mutable reference/slice; accept `const` or copy the value");
        return;
    }
    if st.kind == TY_REF && (st.flags & TF_OPTIONAL) != 0 && dt.kind == TY_REF && (dt.flags & TF_OPTIONAL) == 0 {
        out.append("\n  help: narrow the optional reference first (e.g. `if x != null { ... }`)");
        return;
    }
    if check_numeric(src) && check_numeric(dst) {
        out.append("\n  help: convert explicitly with `as "); diag_append_type(p, dst, out);
        out.append("` (or `as! "); diag_append_type(p, dst, out); out.append("` for wrapping/bit cast)");
        return;
    }
    if st.kind == TY_ARRAY && dt.kind == TY_SLICE && (st.flags & TF_CONST) != 0 && (dt.flags & TF_CONST) == 0 {
        out.append("\n  help: source array is read-only; target slice must be `const`");
        return;
    }
    if st.kind == TY_SLICE && dt.kind == TY_ARRAY {
        out.append("\n  help: slices do not implicitly convert to owned arrays; copy elements or accept a slice");
        return;
    }
}
fn diag_call_mismatch(p: Program&, c: Checker&, tok: i64, callee_node: i64, args: CheckList&, candidates: CheckList&, ambiguous: bool) {
    // Precompute the first incompatible argument per candidate before opening any growable buffer (§7.8).
    var bad_idx: i64[5] = [-1; 5];
    var bad_formal: i64[5] = [-1; 5];
    var bad_arg: i64[5] = [-1; 5];
    var limit = candidates.count; if limit > 5 { limit = 5; }
    if !ambiguous {
        for ci in 0..limit {
            let sym_id = check_list_at(c, candidates, ci);
            let fn_node = p.symbols[sym_id].node;
            if fn_node < 0 { continue; }
            var min_args: i64 = 0; var max_args: i64 = 0;
            var f0 = p.nodes[fn_node].first;
            while f0 >= 0 {
                if p.nodes[f0].right < 0 { min_args += 1; }
                max_args += 1; f0 = p.nodes[f0].next;
            }
            if args.count >= min_args && args.count <= max_args {
                var formal = p.nodes[fn_node].first; var idx: i64 = 0;
                while formal >= 0 && idx < args.count {
                    let an = check_list_at(c, args, idx);
                    let ft = p.nodes[formal].type_id; let at = p.nodes[an].type_id;
                    if ft >= 0 && at >= 0 && !check_has_generic(p, ft, 0) && check_conversion(p, c, an, at, ft) < 0 {
                        bad_idx[ci] = idx; bad_formal[ci] = formal; bad_arg[ci] = an;
                        break;
                    }
                    formal = p.nodes[formal].next; idx += 1;
                }
            }
        }
    }
    var msg: u8[>..] = [];
    if ambiguous { msg.append("ambiguous call: equally specific overloads match"); }
    else { msg.append("no overload matches this call's argument types and count"); }
    let cname = token_text(p, p.nodes[callee_node].token);
    if cname.len > 0 {
        msg.append(": `"); msg.append(cname); msg.push('(');
        for ai in 0..args.count {
            if ai > 0 { msg.append(", "); }
            let an = check_list_at(c, args, ai);
            diag_append_type(p, p.nodes[an].type_id, msg);
        }
        msg.append(")`");
    }
    if candidates.count == 0 {
        if cname.len > 0 {
            msg.append("\n  note: no function named `"); msg.append(cname); msg.append("` is in scope");
            diag_suggest_name(p, c, cname, c.scope, S_FUNCTION, msg);
        }
        diagnose(p, tok, msg); return;
    }
    for ci in 0..limit {
        let sym_id = check_list_at(c, candidates, ci);
        let fn_node = p.symbols[sym_id].node;
        if fn_node < 0 { continue; }
        msg.append("\n  note: candidate `"); diag_append_fn_sig(p, fn_node, msg); msg.append("` at ");
        format_token_location(p, p.nodes[fn_node].token, msg);
        if !ambiguous {
            var min_args: i64 = 0; var max_args: i64 = 0;
            var formal = p.nodes[fn_node].first;
            while formal >= 0 {
                if p.nodes[formal].right < 0 { min_args += 1; }
                max_args += 1; formal = p.nodes[formal].next;
            }
            if args.count < min_args || args.count > max_args {
                msg.append(" (expects ");
                if min_args == max_args { msg.format(min_args); }
                else { msg.format(min_args); msg.append(".."); msg.format(max_args); }
                msg.append(" args, got "); msg.format(args.count); msg.push(')');
            } else if bad_idx[ci] >= 0 {
                let bf = bad_formal[ci]; let ba = bad_arg[ci];
                msg.append(" (argument "); msg.format(bad_idx[ci] + 1);
                if p.nodes[bf].token >= 0 { msg.append(" `"); msg.append(token_text(p, p.nodes[bf].token)); msg.push('`'); }
                msg.append(": got `"); diag_append_type(p, p.nodes[ba].type_id, msg);
                msg.append("`, expected `"); diag_append_type(p, p.nodes[bf].type_id, msg); msg.append("`)");
            }
        }
    }
    if candidates.count > 5 {
        msg.append("\n  note: ... and "); msg.format(candidates.count - 5); msg.append(" more candidate(s)");
    }
    diagnose(p, tok, msg);
}

recursive fn check_expect(p: Program&, c: Checker&, expression: i64, source: i64, expected: i64) -> i64 {
    if expected < 0 || expected == TYPE_VOID { return source; }
    let expected_kind = p.types[expected].kind;
    if expected_kind == TY_REF || expected_kind == TY_SLICE { p.nodes[expression].flags |= F_REFERENCE_CONTEXT; }
    if check_bottom(p, expression) { return expected; }
    if expected_kind == TY_INT && p.types[expected].index_type >= 0 {
        if check_conversion(p, c, expression, source, expected) < 0 {
            var msg: u8[>..] = [];
            msg.append("index or bound storage requires a checked value of the same named array: got `");
            diag_append_type(p, source, msg); msg.append("`, expected `"); diag_append_type(p, expected, msg); msg.push('`');
            diagnose(p, p.nodes[expression].token, msg); return source;
        }
        return expected;
    }
    let constant = check_width_constant(p, c, expression, expected);
    if constant.valid {
        check_rely_named(p, c, expression);
        let original = p.nodes[expression]; var flags = original.flags & F_TAIL;
        if check_unsigned(check_numeric_value_type(p, expected)) { flags |= F_UNSIGNED; }
        p.nodes[expression] = Node { integer: constant.value, flags: flags | F_CHECKED | F_SYNTHETIC, kind: N_INTEGER as i32,
                              token: original.token, next: original.next, type_id: expected as i32, scope: original.scope };
        return expected;
    }
    if source == TYPE_F64 && expected == TYPE_F32 && check_narrow_context_float(p, c, expression) { return expected; }
    if check_conversion(p, c, expression, source, expected) < 0 {
        var msg: u8[>..] = [];
        msg.append("value cannot implicitly convert to the required type: got `");
        diag_append_type(p, source, msg); msg.append("`, expected `"); diag_append_type(p, expected, msg); msg.push('`');
        diag_conversion_help(p, source, expected, msg);
        diagnose(p, p.nodes[expression].token, msg); return source;
    }
    if source < 0 { return expected; }
    if c.reachable && expected_kind == TY_ARRAY {
        var from = source;
        while from >= 0 && p.types[from].kind == TY_REF { from = p.types[from].element; }
        if from >= 0 && p.types[from].kind == TY_ARRAY {
            let elem = p.types[from].element;
            if p.types[from].array_kind == A_LIMITED && !model_top_const_eq(p, from, expected) && model_links_into(p, elem, elem) {
                var msg: u8[>..] = [];
                msg.append("receiving a value of type "); diag_append_type(p, from, msg);
                msg.append(" as "); diag_append_type(p, expected, msg);
                msg.append(" keeps only its live elements, while an element may hold a self-relative link to a slot past its length (§5.3); receive it as a limited array");
                diagnose(p, p.nodes[expression].token, msg);
            } else if p.types[expected].array_kind == A_GROWSHRINK && p.types[from].array_kind != A_GROWSHRINK &&
                      p.nodes[expression].kind != N_ARRAY && p.nodes[expression].kind != N_FILL &&
                      model_links_into(p, elem, elem) {
                var msg: u8[>..] = [];
                msg.append("receiving a value of type "); diag_append_type(p, from, msg);
                msg.append(" as "); diag_append_type(p, expected, msg);
                msg.append(" cannot hold self-relative links: a grow-shrink array may move or free elements they still name (§5.2)");
                diagnose(p, p.nodes[expression].token, msg);
            }
        }
    }
    if expected_kind == TY_SLICE { p.nodes[expression].flags &= ~F_ARRAY_JOIN; }
    if check_literal_parameter(p, expression) {
        let from = check_numeric_value_type(p, source); let to = check_numeric_value_type(p, expected);
        if from != to && (check_integer(to) || check_float(to)) {
            check_note_literal_use(c, p.nodes[expression].symbol, to); check_wrap_numeric_cast(p, expression, expected); return expected;
        }
    }
    if source == TYPE_F32 && expected == TYPE_F64 { return expected; }
    let bk = p.nodes[expression].kind; let bflags = p.nodes[expression].flags;
    if bk == N_LOOP || bk == N_BLOCK && (bflags & F_EARLY) != 0 {
        check_exit_expect(p, c, expression, expression, expected);
        if bk == N_LOOP || (bflags & F_TAIL) == 0 { p.nodes[expression].type_id = expected as i32; return expected; }
    }
    if check_integer(expected) && check_flex_integer(p, c, expression).flexible {
        check_rely_named(p, c, expression); check_retype_integer(p, c, expression, expected); return expected;
    }
    if c.reachable && expected_kind == TY_ENUM { check_mark_coercion(p, expression, expected); }
    if source != expected && (check_integer(expected) && check_literal_tree(p, expression, 0) || check_float(expected) && check_float_literal_tree(p, expression, 0)) {
        check_rely_named(p, c, expression);
        if check_float(expected) && check_float(source) { check_retype_float(p, c, expression, expected); return expected; }
    }
    if bk == N_BLOCK && (bflags & F_SYNTHETIC) != 0 && p.types[source].kind == TY_ARRAY && p.types[source].array_kind == A_GROW && expected_kind == TY_SLICE {
        // A lowered builder call still produces its natural owning result.
        // Its receiving slice views that completed value outside the body.
        check_wrap_numeric_cast(p, expression, expected); return expected;
    }
    if expected_kind == TY_REF && bk == N_UNARY && p.nodes[expression].integer == T_MUL && (bflags & F_SYNTHETIC) != 0 {
        let bnext = p.nodes[expression].next;
        let inner = p.nodes[expression].left; var reference = p.nodes[inner];
        node_copy_extra(p, expression, inner, reference.flags);
        reference.next = bnext; reference.flags |= bflags & F_TAIL; reference.type_id = expected as i32; p.nodes[expression] = reference; return expected;
    }
    if expected_kind == TY_SLICE && (bk == N_BLOCK || bk == N_IF || bk == N_MATCH) && check_branch_array_literal(p, expression) {
        diagnose(p, p.nodes[expression].token, "control-flow slice result refers to a branch temporary");
    }
    if (bk == N_ARRAY || bk == N_FILL) && (expected_kind == TY_ARRAY || expected_kind == TY_SLICE) &&
       !check_default_overflow(p, expression, source, expected) {
        let aty = check_array(p, c, expression, expected); p.nodes[expression].type_id = aty as i32; return expected;
    }
    if bk == N_BLOCK && (bflags & F_TAIL) != 0 && p.nodes[expression].last >= 0 {
        let blast = p.nodes[expression].last;
        check_expect(p, c, blast, p.nodes[blast].type_id, expected); check_copy_roots(c, expression, blast); p.nodes[expression].type_id = expected as i32; return expected;
    }
    if bk == N_IF {
        let bright = p.nodes[expression].right; let bthird = p.nodes[expression].third;
        check_expect(p, c, bright, p.nodes[bright].type_id, expected);
        check_copy_roots(c, expression, bright);
        if bthird >= 0 { check_expect(p, c, bthird, p.nodes[bthird].type_id, expected); check_copy_roots(c, expression, bthird); }
        p.nodes[expression].type_id = expected as i32; return expected;
    }
    if bk == N_MATCH {
        var arm = p.nodes[expression].first;
        while arm >= 0 { let body = p.nodes[arm].right; check_expect(p, c, body, p.nodes[body].type_id, expected); check_copy_roots(c, expression, body); arm = p.nodes[arm].next; }
        p.nodes[expression].type_id = expected as i32; return expected;
    }
    if expected_kind == TY_REF && p.types[source].kind != TY_REF && p.nodes[expression].kind != N_NULL {
        if (p.types[expected].flags & TF_CONST) == 0 && check_borrow_readonly(p, c, expression) {
            diagnose(p, p.nodes[expression].token, "writable reference cannot bind read-only storage");
        }
        let root = check_place_root(p, expression);
        if (p.types[expected].flags & TF_CONST) == 0 { check_named_writable(p, c, root, p.nodes[expression].token); }
        let root_kind = check_reference_kind(p, expression);
        check_require_referenceable(p, c, expression);
        check_wrap_unary(p, expression, T_BITAND, expected); check_add_root(c, expression, root, root_kind);
    } else if p.types[source].kind == TY_REF && expected_kind != TY_REF {
        check_wrap_unary(p, expression, T_MUL, p.types[source].element);
    }
    let kind = p.nodes[expression].kind;
    if kind == N_INTEGER || kind == N_FLOAT || kind == N_ARRAY && expected_kind == TY_ARRAY || kind == N_NULL || kind == N_STRING {
        p.nodes[expression].type_id = expected as i32;
    }
    return expected;
}
fn check_project_result(p: Program&, c: Checker&, node: i64, type_id: i64) -> i64 {
    if type_id < 0 || p.types[type_id].kind != TY_TUPLE { return type_id; }
    let first = p.types[type_id].first;
    if first < 0 { diagnose(p, p.nodes[node].token, "a scalar context requires at least one result"); return -1; }
    let selected = check_loaded_type(p, p.nodes[first].type_id);
    var producer = p.nodes[node]; let next = producer.next; producer.next = -1;
    let inner = p.nodes.len; p.nodes.push(producer); node_copy_extra(p, inner, node, producer.flags);
    check_retarget_exits(p, inner, node, inner);
    p.nodes[node] = Node { integer: 0, flags: F_CHECKED | F_SYNTHETIC | (producer.flags & (F_TAIL | F_REACHABLE | F_DIVERGES)),
                    kind: N_RESULT as i32, token: producer.token, next: next, left: inner as i32,
                    type_id: selected as i32, scope: producer.scope };
    check_copy_roots(c, node, inner); return selected;
}
recursive fn check_single_expression(p: Program&, c: Checker&, node: i64, expected: i64 = -1) -> i64 {
    let saved = c.tuple_context; c.tuple_context = false;
    let ty = check_expression(p, c, node, expected); c.tuple_context = saved;
    return check_project_result(p, c, node, ty);
}
recursive fn check_value(p: Program&, c: Checker&, node: i64, expected: i64, keep_tuple: bool = false) -> i64 {
    let tuple_result = keep_tuple || expected >= 0 && p.types[expected].kind == TY_TUPLE;
    let saved = c.tuple_context; c.tuple_context = tuple_result;
    var ty = check_expression(p, c, node, expected); c.tuple_context = saved;
    if !tuple_result && c.reachable { ty = check_project_result(p, c, node, ty); }
    if !c.reachable { return -1; }
    ty = check_read_value_type(p, c, node, ty);
    if c.returning && ty >= 0 && p.types[ty].kind != TY_REF && check_size_class(p, ty, 0) > 0 && check_own_local(p, c, node) &&
       (expected < 0 || p.types[expected].kind != TY_REF && p.types[expected].kind != TY_SLICE && expected != TYPE_VOID) {
        p.nodes[node].flags |= F_RETURN_MOVE;
    }
    if ty >= 0 && p.types[ty].kind == TY_REF && (expected < 0 || p.types[expected].kind != TY_REF) {
        let element = p.types[ty].element;
        if expected >= 0 || (p.types[ty].flags & TF_OPTIONAL) == 0 && (check_size_class(p, element, 0) == 0 || p.types[element].storage == 1) {
            if (p.types[ty].flags & TF_OPTIONAL) != 0 { diagnose(p, p.nodes[node].token, "optional reference must be narrowed before dereferencing"); }
            check_wrap_unary(p, node, T_MUL, element); ty = element;
        }
    }
    let numeric = check_numeric_value_type(p, ty);
    if numeric != ty && (expected < 0 || p.types[expected].kind != TY_REF) {
        // The explicit conversion keeps its destination metadata, including
        // index bounds; consumers can adapt the resulting numeric value.
        if p.nodes[node].kind != N_CAST && p.types[ty].index_type < 0 { p.nodes[node].type_id = numeric as i32; }
        ty = numeric;
    }
    return check_expect(p, c, node, ty, expected);
}
recursive fn check_proven_nonnull(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_NULL { return false; }
    if n.kind == N_UNARY && n.integer == T_BITAND && n.left >= 0 {
        let child = p.nodes[n.left].type_id;
        if child >= 0 && p.types[child].kind != TY_REF { return true; }
        return check_proven_nonnull(p, n.left);
    }
    if n.type_id >= 0 && p.types[n.type_id].kind == TY_REF && (p.types[n.type_id].flags & TF_OPTIONAL) == 0 { return true; }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_proven_nonnull(p, n.last); }
    if n.kind == N_IF { return n.third >= 0 && check_proven_nonnull(p, n.right) && check_proven_nonnull(p, n.third); }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { if !check_proven_nonnull(p, p.nodes[arm].right) { return false; } arm = p.nodes[arm].next; }
        return n.first >= 0;
    }
    return false;
}
fn check_assign_narrowing(p: Program&, c: Checker&, symbol: i64, value: i64) {
    let vi = check_variable_index(c, symbol); if vi < 0 { return; }
    let type_id = p.symbols[symbol].type_id;
    var narrowed_type = -1;
    if type_id >= 0 && p.types[type_id].kind == TY_REF && (p.types[type_id].flags & TF_OPTIONAL) != 0 && check_proven_nonnull(p, value) {
        var narrowed = p.types[type_id]; narrowed.flags &= ~TF_OPTIONAL;
        narrowed_type = intern_type(p, narrowed);
    }
    check_set_narrowed(c, vi, narrowed_type);
}
fn check_logical_apply(c: Checker&, node: i64) {
    for kill in c.logical_kills {
        if kill.node != node { continue; }
        let vi = check_variable_index(c, kill.symbol); if vi >= 0 { check_set_narrowed(c, vi, -1); }
    }
}
// narrowed_variables is a stack of narrowed_count entries; shrinking it would
// invalidate the checker's own references, so its tail is reused instead.
fn check_narrowed_add(c: Checker&, vi: i64) {
    if c.narrowed_count == c.narrowed_variables.len { c.narrowed_variables.push(vi); } else { c.narrowed_variables[c.narrowed_count] = vi; }
    c.narrowed_count += 1;
}
// The variables narrowed now, whose narrowing the right operand may end.
fn check_logical_capture(c: Checker&, narrowed: CheckList&) {
    c.flow_clock += 1; let tag = c.flow_clock; var write = 0;
    for index in 0..c.narrowed_count {
        let vi = c.narrowed_variables[index];
        if c.variables[vi].narrowed < 0 || c.variables[vi].seen == tag { continue; }
        c.variables[vi].seen = tag; c.narrowed_variables[write] = vi; write += 1;
        check_list_push(c, narrowed, c.variables[vi].symbol);
    }
    c.narrowed_count = write;
}
fn check_logical_record(c: Checker&, node: i64, narrowed: CheckList&) {
    for kill, index in c.logical_kills { if kill.node == node { c.logical_kills[index].node = -1; } }
    for index in 0..narrowed.count {
        let symbol = check_list_at(c, narrowed, index); let vi = check_variable_index(c, symbol);
        if vi >= 0 && c.variables[vi].narrowed < 0 { c.logical_kills.push(CheckLogicalKill { node: node, symbol: symbol }); }
    }
}

recursive fn check_narrow_condition(p: Program&, c: Checker&, node: i64, sense: bool) {
    if node < 0 { return; }
    let kind = p.nodes[node].kind;
    if kind == N_UNARY && p.nodes[node].integer == T_NOT { check_narrow_condition(p, c, p.nodes[node].left, !sense); return; }
    if kind == N_BINARY {
        let op = p.nodes[node].integer; let n_left = p.nodes[node].left; let n_right = p.nodes[node].right;
        if op == T_ANDAND && sense || op == T_OROR && !sense {
            check_narrow_condition(p, c, n_left, sense); check_logical_apply(c, node);
            check_narrow_condition(p, c, n_right, sense); return;
        }
        if op == T_EQ || op == T_NEQ || op == T_DOTEQ || op == T_DOTNEQ {
            var value = -1;
            if p.nodes[n_left].kind == N_NULL { value = n_right; }
            if p.nodes[n_right].kind == N_NULL { value = n_left; }
            if value >= 0 { check_narrow_condition(p, c, value, sense == (op == T_NEQ || op == T_DOTNEQ)); }
            return;
        }
    }
    if kind != N_NAME || !sense { return; }
    let sym = p.nodes[node].symbol;
    if sym < 0 { return; }
    let declared = p.symbols[sym].type_id; let vi = check_variable_index(c, sym);
    if declared < 0 || vi < 0 || p.types[declared].kind != TY_REF { return; }
    let loaded = check_loaded_type(p, declared);
    if (p.types[loaded].flags & TF_OPTIONAL) == 0 { check_set_narrowed(c, vi, loaded); return; }
    var copy = p.types[loaded]; copy.flags &= ~TF_OPTIONAL;
    check_set_narrowed(c, vi, intern_type(p, copy));
}

recursive fn check_condition(p: Program&, c: Checker&, node: i64) {
    let returning = c.returning; c.returning = false;
    check_condition_value(p, c, node); c.returning = returning;
}
recursive fn check_condition_value(p: Program&, c: Checker&, node: i64) {
    let ty = check_read_value_type(p, c, node, check_single_expression(p, c, node));
    if !c.reachable || ty == TYPE_BOOL { return; }
    if ty >= 0 && p.types[ty].kind == TY_REF {
        if (p.types[ty].flags & TF_OPTIONAL) != 0 { return; }
        if p.nodes[node].kind == N_NAME && p.nodes[node].symbol >= 0 {
            let declared = p.symbols[p.nodes[node].symbol].type_id;
            if declared >= 0 && p.types[declared].kind == TY_REF && (p.types[declared].flags & TF_OPTIONAL) != 0 { let lty = check_loaded_type(p, declared); p.nodes[node].type_id = lty as i32; return; }
        }
        let element = p.types[ty].element;
        if element >= 0 && p.types[element].kind == TY_BOOL { check_wrap_unary(p, node, T_MUL, TYPE_BOOL); p.nodes[node].aux = element as i32; return; }
    }
    diagnose(p, p.nodes[node].token, "condition requires bool or an optional reference");
}
fn check_capture(p: Program&, c: Checker&, symbol: i64) {
    if c.defer_bodies > 0 { check_defer_mention(p, c, symbol); }
    if c.function_node < 0 || symbol < 0 { return; }
    let s_owner = p.symbols[symbol].owner; let s_flags = p.symbols[symbol].flags;
    if s_owner < 0 || s_owner == c.function_node || (s_flags & (S_FUNCTION | S_TYPE)) != 0 { return; }
    p.symbols[symbol].flags |= S_CAPTURE;
    p.nodes[c.function_node].flags |= F_CAPTURE;
    var capture = node_captures(p, c.function_node); var last = -1;
    while capture >= 0 {
        if p.nodes[capture].symbol == symbol { return; }
        last = capture; capture = p.nodes[capture].next;
    }
    let id = new_node(p, N_BINDING, p.symbols[symbol].name_token); p.nodes[id].symbol = symbol as i32; p.nodes[id].type_id = p.symbols[symbol].type_id as i32;
    if last < 0 { set_node_captures(p, c.function_node, id); } else { p.nodes[last].next = id as i32; }
}
fn check_parameter_default_name(p: Program&, c: Checker&, node: i64, functions_only: bool) {
    let function_node = c.parameter_default_function;
    if function_node < 0 || node < 0 { return; }
    let n: const Node& = p.nodes[node];
    if n.aux > 1 || n.integer >= 0 && n.integer < p.tokens.len && p.tokens[n.integer].kind == T_COLONCOLON { return; }
    let actual = check_lookup_name(p, c, node);
    if actual >= 0 && p.symbols[actual].node >= c.parameter_default_floor && (p.symbols[actual].flags & S_GLOBAL) == 0 { return; }
    let saved = c.scope; c.scope = p.nodes[function_node].scope;
    let symbol = check_lookup_name(p, c, node); c.scope = saved;
    if symbol < 0 { return; } let binding: const Symbol& = p.symbols[symbol];
    if (binding.flags & S_TYPE) != 0 {
        if binding.type_id >= 0 && p.types[binding.type_id].kind == TY_FN { diagnose(p, n.token, "a parameter default cannot name a function-value type parameter"); }
        return;
    }
    if functions_only && (binding.flags & S_FUNCTION) == 0 { return; }
    if (binding.flags & S_PARAMETER) != 0 || binding.owner >= 0 {
        diagnose(p, n.token, "a parameter default cannot name a parameter, enclosing local, or nested function");
    }
}

recursive fn check_parameter_default(p: Program&, c: Checker&, function_node: i64, parameter: i64, token: i64) -> i64 {
    var defaults = c.default_fields;
    for index in 0..defaults.count {
        if check_list_at(c, defaults, index) == p.nodes[parameter].token { diagnose(p, token, "parameter default construction is cyclic"); return -1; }
    }
    let saved_defaults = c.default_fields; let saved_scope = c.scope;
    let saved_default_body = c.default_body; c.default_body = true;
    let saved_parameter_function = c.parameter_default_function; let saved_parameter_floor = c.parameter_default_floor;
    c.parameter_default_function = function_node; c.parameter_default_floor = p.nodes.len;
    let saved_location = c.call_location; let saved_location_function = c.call_location_function;
    c.call_location = token; c.call_location_function = c.function_node;
    check_list_push(c, c.default_fields, p.nodes[parameter].token);
    if p.nodes[function_node].scope >= 0 { c.scope = c.scopes[p.nodes[function_node].scope].parent; }
    var bindings = CheckList {};
    let value = check_clone(p, c, p.nodes[parameter].right, bindings);
    let saved_render_reference = c.render_reference; c.render_reference = false;
    check_value(p, c, value, p.nodes[parameter].type_id);
    c.render_reference = saved_render_reference;
    c.default_fields = saved_defaults; c.scope = saved_scope; c.default_body = saved_default_body;
    c.parameter_default_function = saved_parameter_function; c.parameter_default_floor = saved_parameter_floor;
    c.call_location = saved_location; c.call_location_function = saved_location_function;
    return value;
}

fn check_self_init(p: Program&, c: Checker&, value: i64, field: i64, owner: i64) -> bool {
    if value < 0 { return false; }
    let n = p.nodes[value];
    if n.kind != N_SELF && !(n.kind == N_NAME && p.tokens[n.token].kind == T_SELF) { return false; }
    let reference = p.nodes[field].type_id;
    if reference < 0 || p.types[reference].kind != TY_REF || p.types[reference].length_storage < 0 {
        diagnose(p, n.token, "self initializes only a relative-reference field"); return true;
    }
    if (p.types[reference].flags & TF_OPTIONAL) != 0 { diagnose(p, n.token, "self cannot initialize an optional relative reference: zero is null"); }
    if !check_operation_same(p, p.types[reference].element, owner) { diagnose(p, n.token, "self pointee must match the literal's constructed type"); }
    if check_size_class(p, owner, 0) == 2 { diagnose(p, n.token, "self cannot refer to a resizable value through a relative offset"); }
    p.nodes[value].kind = N_SELF as i32; p.nodes[value].type_id = reference; p.nodes[value].symbol = field as i32;
    p.nodes[value].aux = owner as i32; p.nodes[value].scope = c.scope as i32; p.nodes[value].flags |= F_CHECKED;
    return true;
}
recursive fn check_field_default(p: Program&, c: Checker&, field: i64, token: i64, depth: i64, owner: i64, existing: i64 = -1) -> i64 {
    let f = p.nodes[field]; let saved = c.default_fields; let saved_scope = c.scope;
    let saved_default_body = c.default_body; c.default_body = true;
    let saved_parameter_function = c.parameter_default_function; let saved_parameter_floor = c.parameter_default_floor;
    c.parameter_default_function = -1; c.parameter_default_floor = -1;
    if f.right >= 0 {
        var fields = c.default_fields;
        for index in 0..fields.count { if check_list_at(c, fields, index) == f.token { diagnose(p, token, "field default construction is cyclic"); c.default_body = saved_default_body; return -1; } }
        check_list_push(c, c.default_fields, f.token);
    }
    if f.scope >= 0 { c.scope = f.scope; }
    let saved_render_reference = c.render_reference; c.render_reference = false;
    var value = existing;
    if value < 0 {
        if f.right >= 0 { var bindings = CheckList {}; value = check_clone(p, c, f.right, bindings); }
        else { value = check_default_syntax(p, c, f.type_id, token, depth + 1); }
    }
    if value >= 0 && !check_self_init(p, c, value, field, owner) { check_value(p, c, value, f.type_id); check_slot_value(p, c, value, f.type_id, true); }
    c.render_reference = saved_render_reference;
    c.default_fields = saved; c.scope = saved_scope; c.default_body = saved_default_body;
    c.parameter_default_function = saved_parameter_function; c.parameter_default_floor = saved_parameter_floor;
    return value;
}

recursive fn check_default_syntax(p: Program&, c: Checker&, ty: i64, token: i64, depth: i64) -> i64 {
    if ty < 0 || depth > 64 { diagnose(p, token, "type has no finite default value"); return -1; }
    let t = p.types[ty]; var kind = N_INTEGER;
    if t.kind == TY_INT && t.index_type >= 0 { diagnose(p, token, "an index or bound type has no default value while its named array may be empty"); return -1; }
    if t.kind == TY_BOOL { kind = N_BOOL; }
    else if t.kind == TY_FLOAT { kind = N_FLOAT; }
    else if t.kind == TY_REF {
        if (t.flags & TF_OPTIONAL) == 0 { diagnose(p, token, "non-optional reference has no default value"); return -1; }
        kind = N_NULL;
    } else if t.kind == TY_ARRAY || t.kind == TY_SLICE { kind = N_ARRAY; }
    else if t.kind == TY_STRUCT || t.kind == TY_ENUM { kind = N_RECORD; }
    else if t.kind != TY_INT { diagnose(p, token, "type has no default value"); return -1; }
    let id = new_node(p, kind, token); p.nodes[id].type_id = ty as i32; p.nodes[id].flags |= F_DEFAULT;
    if kind == N_RECORD {
        check_layout_nominal(p, c, ty);
        if t.kind == TY_ENUM { p.nodes[id].symbol = p.types[ty].first as i32; }
    } else if kind == N_ARRAY && t.kind == TY_ARRAY && t.array_kind == A_FIXED && t.count > 0 {
        p.nodes[id].kind = N_FILL as i32;
        let element = check_default_syntax(p, c, t.element, token, depth + 1);
        let count = new_node(p, N_INTEGER, token); p.nodes[count].integer = t.count; p.nodes[count].type_id = TYPE_I64 as i32; p.nodes[count].flags |= F_CHECKED;
        p.nodes[id].first = element as i32; p.nodes[id].last = element as i32; p.nodes[id].right = count as i32;
    } else if kind != N_ARRAY || t.kind == TY_SLICE { p.nodes[id].flags |= F_CHECKED; }
    return id;
}
recursive fn check_default(p: Program&, c: Checker&, ty: i64, token: i64, depth: i64) -> i64 {
    let value = check_default_syntax(p, c, ty, token, depth);
    if value >= 0 { check_expression(p, c, value, ty); }
    return value;
}

recursive fn check_array(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_kind = p.nodes[node].kind; let n_first = p.nodes[node].first; let n_flags = p.nodes[node].flags;
    let n_ty = p.nodes[node].type_id; let n_third = p.nodes[node].third; let n_right = p.nodes[node].right;
    let n_tok = p.nodes[node].token;
    var element = -1; var count = check_list_count(p, n_first);
    if n_kind == N_ARRAY && n_first < 0 && (n_flags & F_DEFAULT) != 0 && n_ty >= 0 && p.types[n_ty].kind == TY_SLICE &&
       (expected < 0 || p.types[expected].kind == TY_SLICE) { return n_ty; }
    if n_third >= 0 { check_value(p, c, n_third, TYPE_I64); }
    if expected >= 0 && (p.types[expected].kind == TY_ARRAY || p.types[expected].kind == TY_SLICE) {
        element = p.types[expected].element;
    }
    if !c.literal_comparison && expected >= 0 && p.types[expected].kind == TY_SLICE && element >= 0 && check_size_class(p, element, 0) > 0 && (n_first >= 0 || p.types[element].storage != 1) {
        diagnose(p, n_tok, "variable-size array elements require a construction context before viewing");
    }
    var child = n_first;
    while child >= 0 {
        let ty = check_index_value(p, child, check_value(p, c, child, element)); check_slot_value(p, c, child, element, true);
        if element < 0 { element = ty; }
        check_copy_roots(c, node, child); child = p.nodes[child].next;
    }
    if n_right >= 0 {
        check_constant_names(p, c, n_right);
        check_value(p, c, n_right, TYPE_I64);
        let constant = check_constant(p, c, n_right, 0);
        if constant.valid {
            if constant.value < 0 { diagnose(p, n_tok, "array repetition count must be nonnegative"); }
            count = constant.value;
            if p.nodes[n_right].kind != N_INTEGER {
                let literal = operation_integer(p, count, p.nodes[n_right].token);
                p.nodes[literal].type_id = TYPE_I64 as i32;
                p.nodes[literal].flags |= F_CHECKED;
                p.nodes[node].right = literal as i32;
            }
        } else { count = -1; diagnose(p, n_tok, "array repetition count must be a compile-time integer constant"); }
        if check_list_count(p, n_first) != 1 { diagnose(p, n_tok, "array repetition requires one element"); }
    }
    if expected >= 0 && p.types[expected].kind == TY_ARRAY {
        check_array_element(p, c, element, p.types[expected].array_kind, n_tok);
        let d: const Type& = p.types[expected];
        if d.array_kind == A_FIXED && (count < 0 || d.count != count) { diagnose(p, n_tok, "array literal length does not match its fixed destination"); }
        if d.array_kind == A_LIMITED && d.count >= 0 && count > d.count { diagnose(p, n_tok, "array literal exceeds its destination capacity"); }
        return expected;
    }
    if element < 0 { return check_array_type(p, -1, 0, A_GROW, 0); }
    var array_kind = A_FIXED; if count < 0 || check_size_class(p, element, 0) == 1 { array_kind = A_VAR; }
    check_array_element(p, c, element, array_kind, n_tok);
    return check_array_type(p, element, count, array_kind, 0);
}
recursive fn check_infer_record_type(p: Program&, c: Checker&, declaration: i64, record: i64, expected: i64) -> i64 {
    var context = expected;
    while context >= 0 && p.types[context].kind == TY_REF { context = p.types[context].element; }
    if context >= 0 && p.types[context].kind == TY_STRUCT {
        let actual = p.types[context].declaration;
        if actual == declaration || actual >= 0 && node_origin(p, actual) == declaration { return context; }
    }
    check_layout_nominal(p, c, p.nodes[declaration].type_id);
    var bindings = CheckList {}; var positional = p.nodes[declaration].first; var init = p.nodes[record].first;
    while init >= 0 {
        let binding = p.nodes[init]; var field = positional;
        if binding.token >= 0 {
            field = p.nodes[declaration].first;
            while field >= 0 { if same_name(p, p.nodes[field].token, binding.token) { break; } field = p.nodes[field].next; }
        } else {
            while field >= 0 && (p.nodes[field].flags & F_PAD) != 0 { field = p.nodes[field].next; }
            if field >= 0 { positional = p.nodes[field].next; }
        }
        if field >= 0 && binding.right >= 0 {
            let actual = check_expression(p, c, binding.right, -1);
            if !check_unify(p, c, p.nodes[field].type_id, actual, bindings) && !check_literal_tree(p, binding.right, 0) {
                diagnose(p, binding.token, "generic record fields infer inconsistent type arguments");
            }
        }
        init = binding.next;
    }
    var first = -1; var last = -1; var param = p.nodes[declaration].third;
    while param >= 0 {
        var type_id = -1;
        for i in 0..bindings.count { let binding = check_binding_at(c, bindings, i); if binding.parameter == param { type_id = binding.value; } }
        if type_id < 0 { diagnose(p, p.nodes[record].token, "record constructor cannot infer every generic argument"); return -1; }
        let argument = new_node(p, N_TYPE_ARG, p.nodes[param].token); p.nodes[argument].type_id = type_id as i32;
        if first < 0 { first = argument; } else { p.nodes[last].next = argument as i32; }
        last = argument; param = p.nodes[param].next;
    }
    return check_nominal_instance(p, c, declaration, first, p.nodes[record].token);
}

recursive fn check_init_store_safe(p: Program&, c: Checker&, node: i64, destination: i64) -> bool {
    if node < 0 || destination < 0 || destination == TYPE_VOID { return true; }
    let n = p.nodes[node];
    if check_type_property(p, destination, 3) != 0 { return n.kind == N_NULL; }
    if n.kind == N_BLOCK {
        if (n.flags & F_TAIL) == 0 { return true; }
        return check_init_store_safe(p, c, n.last, destination);
    }
    if n.kind == N_RETURN && (n.flags & F_IMPLICIT_RETURN) != 0 && n.first >= 0 && p.nodes[n.first].next < 0 { return check_init_store_safe(p, c, n.first, destination); }
    if n.kind == N_IF { return check_init_store_safe(p, c, n.right, destination) && check_init_store_safe(p, c, n.third, destination); }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { if !check_init_store_safe(p, c, p.nodes[arm].right, destination) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    if p.types[destination].kind != TY_ARRAY { return true; }
    var source = -1;
    if n.kind == N_STRING || n.kind == N_ARRAY || n.kind == N_FILL { source = n.type_id; }
    else if n.kind == N_NAME && n.symbol >= 0 { source = p.symbols[n.symbol].type_id; }
    else if n.kind == N_CALL && n.symbol >= 0 && (p.symbols[n.symbol].flags & (S_BUILTIN | S_EXTERN)) == 0 {
        let ty = p.symbols[n.symbol].type_id; if ty >= 0 && p.types[ty].kind == TY_FN { source = p.types[ty].element; }
    } else if n.kind == N_UNARY && n.integer == T_BITAND { return check_init_store_safe(p, c, n.left, destination); }
    if source >= 0 && p.types[source].kind == TY_REF { source = p.types[source].element; }
    if source >= 0 && (p.types[source].flags & TF_CONST) != 0 && p.types[source].kind != TY_REF && p.types[source].kind != TY_SLICE {
        source = check_type_const(p, source, false);
    }
    return source >= 0 && check_same_type(p, source, destination);
}
recursive fn check_init_safe(p: Program&, c: Checker&, node: i64, visiting: CheckList&, callee: i64 = -1) -> bool {
    if node < 0 { return true; } let n = p.nodes[node];
    if n.kind == N_INTEGER || n.kind == N_FLOAT || n.kind == N_BOOL || n.kind == N_STRING || n.kind == N_NULL || n.kind == N_SELF || n.kind == N_NAME { return true; }
    if n.kind == N_MEMBER { return check_init_safe(p, c, n.left, visiting, callee); }
    if n.kind == N_UNARY {
        if n.integer == T_MINUS {
            let ty = check_numeric_value_type(p, p.nodes[n.left].type_id);
            if !check_numeric(ty) || check_integer(ty) && !check_unsigned(ty) { return false; }
        }
        return check_init_safe(p, c, n.left, visiting, callee);
    }
    if n.kind == N_BINARY {
        let op = n.integer; let ty = check_numeric_value_type(p, p.nodes[n.left].type_id);
        if op != T_ANDAND && op != T_OROR && op != T_EQ && op != T_NEQ && op != T_DOTEQ && op != T_DOTNEQ {
            if !check_numeric(ty) && ty != TYPE_BOOL { return false; }
            if check_integer(ty) && (op == T_DIV || op == T_MOD || !check_unsigned(ty) && (op == T_PLUS || op == T_MINUS || op == T_MUL)) { return false; }
        }
        return check_init_safe(p, c, n.left, visiting, callee) && check_init_safe(p, c, n.right, visiting, callee);
    }
    if n.kind == N_CAST {
        let from = check_numeric_value_type(p, p.nodes[n.left].type_id); let to = check_numeric_value_type(p, n.type_id);
        if n.type_id >= 0 && p.types[n.type_id].index_type >= 0 { return false; }
        var lossless = false;
        if check_integer(from) && check_integer(to) {
            lossless = check_unsigned(from) == check_unsigned(to) && check_integer_bits(to) >= check_integer_bits(from) || check_unsigned(from) && !check_unsigned(to) && check_integer_bits(to) > check_integer_bits(from);
        }
        return ((n.flags & (F_UNSIGNED | F_SYNTHETIC)) != 0 || check_float(to) || lossless) && check_init_safe(p, c, n.left, visiting, callee);
    }
    if n.kind == N_CALL {
        if (n.flags & F_PROPERTY) != 0 { return check_init_safe(p, c, n.first, visiting, callee); }
        if n.symbol < 0 || (p.symbols[n.symbol].flags & (S_BUILTIN | S_EXTERN)) != 0 || (n.flags & F_DISPATCH) != 0 { return false; }
        let function = p.symbols[n.symbol].node;
        if function < 0 || p.nodes[function].right < 0 { return false; }
        for i in 0..visiting.count { if check_list_at(c, visiting, i) == function { return false; } }
        // Scalar equality came from a binary even when aggregates lower to
        // a shared helper. Keep the original equality proof over its operands.
        if (p.nodes[function].flags & F_SYNTHETIC) != 0 && p.nodes[function].aux >= 0 {
            if p.nodes[function].aux != T_EQ { return false; }
            var argument = n.first;
            while argument >= 0 { if !check_init_safe(p, c, argument, visiting, callee) { return false; } argument = p.nodes[argument].next; }
            return true;
        }
        let type_id = p.symbols[n.symbol].type_id; if type_id < 0 { return false; }
        let result = p.types[type_id].element;
        if result >= 0 && p.types[result].kind == TY_TUPLE { return false; }
        var path = visiting; check_list_push(c, path, function);
        var formal = p.nodes[function].first; var argument = n.first;
        while formal >= 0 && argument >= 0 {
            if !check_init_store_safe(p, c, argument, p.nodes[formal].type_id) || !check_init_safe(p, c, argument, path, callee) { return false; }
            formal = p.nodes[formal].next; argument = p.nodes[argument].next;
        }
        return formal < 0 && argument < 0 && check_init_store_safe(p, c, p.nodes[function].right, result) && check_init_safe(p, c, p.nodes[function].right, path, function);
    }
    if n.kind == N_RETURN {
        if callee < 0 || n.symbol != p.nodes[callee].symbol { return false; }
        let result = p.types[p.nodes[callee].type_id].element;
        var count = 0; var value = n.first;
        while value >= 0 {
            if !check_init_store_safe(p, c, value, result) || !check_init_safe(p, c, value, visiting, callee) { return false; }
            count += 1; value = p.nodes[value].next;
        }
        if result == TYPE_VOID { return count == 0 || count == 1 && p.nodes[n.first].type_id == TYPE_VOID; }
        return count == 1;
    }
    if n.kind == N_VARIABLE {
        if callee < 0 { return false; }
        if n.right < 0 { return true; }
        var value = n.right; var binding: i64 = n.first; if binding < 0 { binding = node; }
        while value >= 0 && binding >= 0 {
            if !check_init_store_safe(p, c, value, p.nodes[binding].type_id) || !check_init_safe(p, c, value, visiting, callee) { return false; }
            value = p.nodes[value].next;
            if n.first < 0 { binding = -1; } else { binding = p.nodes[binding].next; }
        }
        return value < 0 && binding < 0;
    }
    if n.kind == N_ARRAY || n.kind == N_FILL {
        if n.third >= 0 || n.right >= 0 && p.nodes[n.right].kind != N_INTEGER { return false; }
        let element = p.types[n.type_id].element; var child = n.first;
        while child >= 0 {
            if !check_init_store_safe(p, c, child, element) || !check_init_safe(p, c, child, visiting, callee) { return false; }
            child = p.nodes[child].next;
        }
        return true;
    }
    if n.kind == N_RECORD {
        var binding = n.first;
        while binding >= 0 {
            let b = p.nodes[binding];
            if !check_init_store_safe(p, c, b.right, b.type_id) || !check_init_safe(p, c, b.right, visiting, callee) { return false; }
            binding = b.next;
        }
        return true;
    }
    if n.kind == N_BLOCK {
        var child = n.first;
        while child >= 0 { if !check_init_safe(p, c, child, visiting, callee) { return false; } child = p.nodes[child].next; }
        return true;
    }
    if n.kind == N_IF { return check_init_safe(p, c, n.left, visiting, callee) && check_init_safe(p, c, n.right, visiting, callee) && check_init_safe(p, c, n.third, visiting, callee); }
    if n.kind == N_MATCH {
        if !check_init_safe(p, c, n.left, visiting, callee) { return false; }
        var arm = n.first;
        while arm >= 0 {
            if !check_init_safe(p, c, p.nodes[arm].third, visiting, callee) || !check_init_safe(p, c, p.nodes[arm].right, visiting, callee) { return false; }
            arm = p.nodes[arm].next;
        }
        return true;
    }
    if n.kind == N_EXPR_STMT { return check_init_safe(p, c, n.left, visiting, callee); }
    if n.kind == N_EMPTY { return true; }
    return false;
}
fn check_init_binding(p: Program&, record: i64, field: i64) -> i64 {
    var binding = p.nodes[record].first;
    while binding >= 0 { if p.nodes[binding].symbol == field { return binding; } binding = p.nodes[binding].next; }
    return -1;
}
fn check_init_field_safe(p: Program&, c: Checker&, record: i64, field: i64) -> bool {
    let binding = check_init_binding(p, record, field); if binding < 0 { return true; }
    check_body_flush(p, c);
    var visiting = CheckList {}; let value = p.nodes[binding].right;
    return check_init_store_safe(p, c, value, p.nodes[field].type_id) && check_init_safe(p, c, value, visiting);
}

recursive fn check_record(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    check_expand_children(p, c, node);
    let n_left = p.nodes[node].left; let n_type_id = p.nodes[node].type_id;
    let n_tok = p.nodes[node].token; let n_sym = p.nodes[node].symbol;
    let n_first = p.nodes[node].first; let n_right = p.nodes[node].right; let n_flags = p.nodes[node].flags;
    var ty = expected;
    if n_left < 0 && n_type_id >= 0 { ty = n_type_id; }
    if n_left >= 0 {
        let name_kind = p.nodes[n_left].kind; let name_left = p.nodes[n_left].left;
        let name_tok = p.nodes[n_left].token; let name_first = p.nodes[n_left].first;
        if name_kind == N_MEMBER {
            let outer = check_resolve_type(p, c, name_left);
            if outer >= 0 && p.types[outer].kind == TY_ENUM {
                check_layout_nominal(p, c, outer);
                var v = p.types[outer].first;
                while v >= 0 {
                    if same_name(p, p.nodes[v].token, name_tok) { ty = p.nodes[v].type_id; p.nodes[node].symbol = v as i32; break; }
                    v = p.nodes[v].next;
                }
            }
        } else if name_left < 0 {
            let symbol = check_lookup_name(p, c, n_left, S_TYPE);
            var declaration = -1; if symbol >= 0 { declaration = p.symbols[symbol].node; }
            if declaration >= 0 && p.nodes[declaration].kind == N_STRUCT && p.nodes[declaration].third >= 0 && name_first < 0 {
                ty = check_infer_record_type(p, c, declaration, node, expected);
            } else { ty = check_resolve_type(p, c, n_left); }
        } else {
            ty = check_resolve_type(p, c, n_left);
        }
    }
    if ty < 0 || p.types[ty].kind != TY_STRUCT && p.types[ty].kind != TY_ENUM {
        diagnose(p, n_tok, "record literal requires a struct or enum variant type"); return -1;
    }
    check_layout_nominal(p, c, ty); let result_type = ty;
    if root_struct_type(p, ty) && node != c.root_record { diagnose(p, n_tok, "a root owner must be constructed directly at its declaration"); }
    if p.types[ty].kind == TY_ENUM {
        let cur_sym = p.nodes[node].symbol;
        if cur_sym >= 0 && p.nodes[cur_sym].kind == N_VARIANT { ty = p.nodes[cur_sym].type_id; }
        else if n_sym >= 0 && p.nodes[n_sym].kind == N_VARIANT { ty = p.nodes[n_sym].type_id; }
        else { diagnose(p, n_tok, "enum construction requires a named variant"); return -1; }
    }
    let first = p.types[ty].first; var self_type = ty;
    if p.types[ty].pool >= 0 {
        p.nodes[node].symbol = p.types[ty].declaration as i32;
        if expected >= 0 && p.types[expected].kind == TY_ENUM && p.types[expected].declaration == p.types[p.types[ty].pool].declaration { self_type = expected; }
    }
    var binding: i64 = n_first; var positional = first; var seen_named = false; var seen_positional = false;
    var used = CheckList {}; var supplied_bindings = CheckList {}; var source_order: i64 = n_right;
    var prev_ordinal = -1; var inversion = false;
    while binding >= 0 {
        let b_aux = p.nodes[binding].aux; let b_tok = p.nodes[binding].token;
        let b_kind = p.nodes[binding].kind; let b_flags = p.nodes[binding].flags;
        let b_left = p.nodes[binding].left; let b_right = p.nodes[binding].right;
        let b_next = p.nodes[binding].next;
        var field = -1; var ord = 0;
        if b_aux >= 0 && !check_operation_same(p, ty, b_aux) { diagnose(p, b_tok, "const for field accessor belongs to a different aggregate type"); }
        if b_kind == N_EMPTY { binding = b_next; continue; }
        if b_tok >= 0 {
            if (b_flags & F_DEFAULT) == 0 { seen_named = true; } field = first;
            let b_canon = if b_tok < p.tokens.len && p.tokens[b_tok].kind == T_IDENT { p.tokens[b_tok].text_start } else { 0 };
            while field >= 0 {
                let ft = p.nodes[field].token;
                let eq = if b_canon > 0 { ft >= 0 && p.tokens[ft].text_start == b_canon && p.tokens[ft].kind == T_IDENT } else { same_name(p, ft, b_tok) };
                if eq && (p.nodes[field].flags & F_PAD) == 0 { break; }
                field = p.nodes[field].next; ord += 1;
            }
        } else {
            if (b_flags & F_DEFAULT) == 0 { seen_positional = true; }
            while positional >= 0 && (p.nodes[positional].flags & F_PAD) != 0 { positional = p.nodes[positional].next; }
            field = positional; if positional >= 0 { positional = p.nodes[positional].next; }
        }
        if field < 0 {
            var msg: u8[>..] = []; msg.append("record initializer names no field");
            if b_tok >= 0 {
                msg.append(": `"); diag_append_type(p, ty, msg); msg.append("` has no field `"); msg.append(token_text(p, b_tok)); msg.push('`');
                diag_suggest_member(p, first, token_text(p, b_tok), "fields", msg);
            } else {
                msg.append(": too many positional initializers for `"); diag_append_type(p, ty, msg); msg.push('`');
            }
            diagnose(p, b_tok, msg);
        }
        else {
            var ui = used.first;
            while ui >= 0 {
                if c.integer_work[ui].value == field {
                    var msg: u8[>..] = [];
                    msg.append("field initialized more than once: `"); msg.append(token_text(p, p.nodes[field].token)); msg.push('`');
                    diagnose(p, b_tok, msg);
                }
                ui = c.integer_work[ui].next;
            }
            if (b_flags & F_DEFAULT) == 0 {
                check_list_push(c, used, field);
                if b_tok >= 0 {
                    if ord < prev_ordinal { inversion = true; }
                    prev_ordinal = ord;
                }
            }
            p.nodes[binding].symbol = field as i32; p.nodes[binding].type_id = p.nodes[field].type_id;
            check_list_push(c, supplied_bindings, binding);
            if b_right < 0 { p.nodes[binding].right = b_left; p.nodes[binding].left = -1; }
        }
        binding = b_next;
    }
    if seen_named && seen_positional { diagnose(p, n_tok, "record literal mixes named and positional initializers"); }
    // Preserve the immutable source ordinals only when a supplied pair inverts.
    if source_order < 0 && seen_named && inversion {
        var last = -1;
        var ui = used.first;
        while ui >= 0 {
            let field = c.integer_work[ui].value; ui = c.integer_work[ui].next;
            var at = first; var ordinal = 0;
            while at >= 0 && at != field { ordinal += 1; at = p.nodes[at].next; }
            let entry = new_node(p, N_TYPE_ARG, p.nodes[field].token); p.nodes[entry].integer = ordinal;
            if source_order < 0 { source_order = entry; } else { p.nodes[last].next = entry as i32; } last = entry;
        }
    }
    p.nodes[node].right = source_order as i32;
    // Put every supplied or omitted initializer in place before checking any.
    var ordered = -1; var last = -1; var field = first;
    var missing_count: i64 = 0; var missing_toks: i64[8] = [-1; 8];
    while field >= 0 {
        let f_flags = p.nodes[field].flags; let f_right = p.nodes[field].right;
        let f_type_id = p.nodes[field].type_id; let f_tok = p.nodes[field].token; let f_next = p.nodes[field].next;
        var init = -1;
        var si = supplied_bindings.first;
        while si >= 0 {
            let candidate = c.integer_work[si].value;
            if p.nodes[candidate].symbol == field { init = candidate; break; }
            si = c.integer_work[si].next;
        }
        if (f_flags & F_PAD) == 0 {
            if init < 0 {
                if f_right < 0 && (n_flags & F_DEFAULT) == 0 && !(f_type_id >= 0 && p.types[f_type_id].kind == TY_REF && (p.types[f_type_id].flags & TF_OPTIONAL) != 0) {
                    if missing_count < 8 { missing_toks[missing_count] = f_tok; }
                    missing_count += 1;
                } else {
                    var value = -1;
                    if f_right >= 0 { var bindings = CheckList {}; value = check_clone(p, c, f_right, bindings); }
                    else { value = check_default_syntax(p, c, f_type_id, n_tok, 1); }
                    init = new_node(p, N_BINDING, f_tok); p.nodes[init].symbol = field as i32; p.nodes[init].type_id = f_type_id;
                    p.nodes[init].right = value as i32; p.nodes[init].flags |= F_DEFAULT;
                }
            }
            if init >= 0 {
                if ordered < 0 { ordered = init; } else { p.nodes[last].next = init as i32; } last = init;
            }
        }
        field = f_next;
    }
    if missing_count > 0 {
        var missing_msg: u8[>..] = [];
        missing_msg.append("record literal leaves a field without an initializer: `");
        diag_append_type(p, ty, missing_msg);
        missing_msg.append("` is missing ");
        var shown = missing_count; if shown > 8 { shown = 8; }
        for mi in 0..shown {
            if mi > 0 { missing_msg.append(", "); }
            missing_msg.push('`'); missing_msg.append(token_text(p, missing_toks[mi])); missing_msg.push('`');
        }
        if missing_count > 8 {
            missing_msg.append(", ... ("); missing_msg.format(missing_count - 8); missing_msg.append(" more)");
        }
        missing_msg.append("\n  help: provide initializers for the missing field(s) or add default values");
        diagnose(p, n_tok, missing_msg);
    }
    if last >= 0 { p.nodes[last].next = -1; }
    p.nodes[node].first = ordered as i32; p.nodes[node].last = last as i32;
    binding = ordered;
    while binding >= 0 {
        let field = p.nodes[binding].symbol; let value = p.nodes[binding].right;
        let b_tok = p.nodes[binding].token; let b_flags = p.nodes[binding].flags;
        let b_type_id = p.nodes[binding].type_id; let b_next = p.nodes[binding].next;
        if value < 0 { diagnose(p, b_tok, "field initializer is missing"); }
        else if (b_flags & F_DEFAULT) != 0 { let def_val = check_field_default(p, c, field, n_tok, 0, self_type, value); p.nodes[binding].right = def_val as i32; }
        else if !check_self_init(p, c, value, field, self_type) { check_value(p, c, value, b_type_id); check_slot_value(p, c, value, b_type_id, true); }
        check_copy_roots(c, node, p.nodes[binding].right); binding = b_next;
    }
    // Every inverted supplied pair also crosses omitted declaration-position
    // defaults between it. An unrelated effect outside these spans is allowed.
    var a = source_order;
    while a >= 0 {
        var b = p.nodes[a].next;
        while b >= 0 {
            let high = p.nodes[a].integer; let low = p.nodes[b].integer;
            if high > low {
                var safe = true; var field = first; var ordinal = 0; var low_field = -1;
                while field >= 0 && ordinal <= high {
                    var test = ordinal == low || ordinal == high;
                    if ordinal > low && ordinal < high {
                        var supplied = false; var source = source_order;
                        while source >= 0 { if p.nodes[source].integer == ordinal { supplied = true; break; } source = p.nodes[source].next; }
                        test = !supplied;
                    }
                    if ordinal == low { low_field = field; }
                    if test && (p.nodes[field].flags & F_PAD) == 0 && !check_init_field_safe(p, c, node, field) { safe = false; }
                    field = p.nodes[field].next; ordinal += 1;
                }
                if !safe {
                    let init = check_init_binding(p, node, low_field); var token = n_tok; if init >= 0 { token = p.nodes[init].token; }
                    diagnose(p, token, "field initializers must follow declaration order: reordering may cross a side effect, runtime check, or nonlocal exit");
                }
            }
            b = p.nodes[b].next;
        }
        a = p.nodes[a].next;
    }
    return result_type;
}

fn check_builtin_kind(p: Program&, token: i64) -> i64 {
    let name = token_text(p, token);
    if name.len < 3 || name.len > 22 { return -1; }
    let first = name[0];
    if first == 'a' {
        if same_bytes(name, "assert") { return 3; }
        if same_bytes(name, "abort") { return 4; }
        if same_bytes(name, "append") { return 25; }
        if same_bytes(name, "alloc_index") { return 30; }
        if same_bytes(name, "alloc_ref") { return 31; }
        if same_bytes(name, "alloc_slice") { return 33; }
        return -1;
    }
    if first == 'b' {
        if same_bytes(name, "bytes_of") { return 17; }
        return -1;
    }
    if first == 'c' {
        if same_bytes(name, "copy") { return 15; }
        if same_bytes(name, "cap") { return 22; }
        if same_bytes(name, "clear") { return 29; }
        if same_bytes(name, "check_length") { return 39; }
        return -1;
    }
    if first == 'd' {
        if same_bytes(name, "default") { return 14; }
        return -1;
    }
    if first == 'e' {
        if same_bytes(name, "exit") { return 5; }
        if same_bytes(name, "embed_shader") { return 19; }
        if same_bytes(name, "embed_file") { return 20; }
        return -1;
    }
    if first == 'f' {
        if same_bytes(name, "format") { return 2; }
        if same_bytes(name, "from_bytes") { return 18; }
        if same_bytes(name, "free") { return 32; }
        if same_bytes(name, "free_slice") { return 35; }
        return -1;
    }
    if first == 'h' {
        if same_bytes(name, "hardware_threads") { return 6; }
        return -1;
    }
    if first == 'i' {
        if same_bytes(name, "index_of") { return 23; }
        return -1;
    }
    if first == 'l' {
        if same_bytes(name, "len") { return 21; }
        return -1;
    }
    if first == 'm' {
        if same_bytes(name, "move_from") { return 40; }
        return -1;
    }
    if first == 'p' {
        if same_bytes(name, "print") { return 0; }
        if same_bytes(name, "push") { return 24; }
        if same_bytes(name, "pop") { return 26; }
        if same_bytes(name, "pop_n") { return 27; }
        return -1;
    }
    if first == 'q' {
        if same_bytes(name, "qput") { return 10; }
        if same_bytes(name, "qget") { return 11; }
        if same_bytes(name, "qpoll") { return 12; }
        if same_bytes(name, "qlimit") { return 13; }
        return -1;
    }
    if first == 'r' {
        if same_bytes(name, "resize") { return 28; }
        if same_bytes(name, "realloc_slice") { return 34; }
        if same_bytes(name, "range_index") { return 38; }
        return -1;
    }
    if first == 's' {
        if same_bytes(name, "str") { return 1; }
        if same_bytes(name, "src_file") { return 36; }
        if same_bytes(name, "src_line") { return 37; }
        return -1;
    }
    if first == 't' {
        if same_bytes(name, "thread_spawn") { return 7; }
        if same_bytes(name, "thread_spawn_contained") { return 8; }
        if same_bytes(name, "thread_wait") { return 9; }
        if same_bytes(name, "to_bytes") { return 16; }
        return -1;
    }
    return -1;
}
fn check_builtin_symbol(p: Program&, token: i64, builtin: i64, result: i64) -> i64 {
    // Builtin symbols are created only here, one per builtin ID.
    if builtin < p.builtin_symbols.len && p.builtin_symbols[builtin] >= 0 { return p.builtin_symbols[builtin]; }
    let type_id = add_type(p, Type { kind: TY_FN, element: result, size: p.pointer_bytes, align: p.pointer_bytes });
    let id = p.symbols.len;
    p.symbols.push(Symbol { name_token: token, type_id: type_id, scope: -2,
        flags: S_FUNCTION | S_BUILTIN, index: builtin });
    while p.builtin_symbols.len <= builtin { p.builtin_symbols.push(-1); }
    p.builtin_symbols[builtin] = id;
    return id;
}
recursive fn check_array_receiver(p: Program&, c: Checker&, node: i64, write: bool) -> i64 {
    var ty = check_single_expression(p, c, node);
    while ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
    if ty < 0 || p.types[ty].kind != TY_ARRAY && p.types[ty].kind != TY_SLICE {
        diagnose(p, p.nodes[node].token, "array builtin requires an array or slice receiver"); return -1;
    }
    if write && check_readonly(p, c, node) { diagnose(p, p.nodes[node].token, "array mutation requires writable storage"); }
    return ty;
}
fn check_live_views(p: Program&, c: Checker&, root: i64, token: i64) { }

fn check_mutation_views(p: Program&, c: Checker&, receiver: i64, shrink: bool) {
    let root = check_place_root(p, receiver);
    if root < 0 { return; }
    check_note_effect(p, c, root, 0);
    var array_type: i64 = p.nodes[receiver].type_id;
    while array_type >= 0 && p.types[array_type].kind == TY_REF { array_type = p.types[array_type].element; }
    // Growth keeps storage live. A limited array's pop/clear changes its
    // logical length while its fixed-capacity slots remain allocated.
    if !shrink || array_type >= 0 && p.types[array_type].kind == TY_ARRAY && p.types[array_type].array_kind == A_LIMITED { return; }
    check_note_effect(p, c, root, 2);
    check_live_views(p, c, root, p.nodes[receiver].token);
    for value in [receiver, -root - 10] {
        var at = check_root_head(c, value);
        while at >= 0 {
            let r = c.roots[at]; at = r.next as i64;
            if r.root >= 0 && r.root as i64 != root { check_live_views(p, c, r.root as i64, p.nodes[receiver].token); check_note_effect(p, c, r.root as i64, 2); }
        }
    }
}
recursive fn check_type_is_generic(p: Program&, ty: i64, depth: i64 = 0) -> bool {
    if ty < 0 || depth > 32 { return false; }
    if check_has_generic(p, ty, 0) { return true; }
    let t = p.types[ty];
    if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE {
        return check_type_is_generic(p, t.element, depth + 1);
    }
    if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        var arg = t.arguments;
        while arg >= 0 {
            if check_type_is_generic(p, p.nodes[arg].type_id, depth + 1) { return true; }
            arg = p.nodes[arg].next;
        }
    }
    return false;
}
recursive fn check_render_hook(p: Program&, c: Checker&, type_id: i64, token: i64) -> i64 {
    if type_id < 0 || check_type_is_generic(p, type_id) { return -1; }
    let t = p.types[type_id]; var namespace_scope = 0;
    if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.declaration >= 0 {
        var scope: i64 = p.nodes[t.declaration].scope;
        if t.kind == TY_STRUCT && t.pool >= 0 { scope = p.nodes[p.types[t.pool].declaration].scope; }
        while scope > 0 { if c.scopes[scope].namespace_node >= 0 { namespace_scope = scope; break; } scope = c.scopes[scope].parent; }
    }
    var round = 0;
    while round < 2 {
        var scope = namespace_scope; if round == 1 { scope = 0; }
        // Only symbols named format can qualify; they are indexed once, in order.
        while c.format_symbol_scan < p.symbols.len {
            if token_is(p, p.symbols[c.format_symbol_scan].name_token, "format") { c.format_symbols.push(c.format_symbol_scan); }
            c.format_symbol_scan += 1;
        }
        let count = c.format_symbols.len;
        // Pass 0 checks non-generic format overloads; pass 1 checks generic
        // struct/enum patterns (such as Box<T> or const Opt<T>&), excluding
        // bare type variables, arrays/slices of T, non-generic types, and
        // optional references.
        var pass = 0;
        while pass < 2 {
            if pass == 1 && t.kind != TY_STRUCT && t.kind != TY_ENUM { break; }
            for candidate in 0..count {
                let index = c.format_symbols[candidate]; let symbol = p.symbols[index];
                if symbol.scope != scope || symbol.owner >= 0 || (symbol.flags & (S_FUNCTION | S_BUILTIN)) != S_FUNCTION || symbol.node < 0 || !token_is(p, symbol.name_token, "format") { continue; }
                let n = p.nodes[symbol.node];
                if n.kind != N_FUNCTION || node_origin(p, symbol.node) >= 0 || n.first < 0 { continue; }
                if pass == 0 && n.third >= 0 { continue; }
                if pass == 1 && n.third < 0 { continue; }
                let first = n.first; let second = p.nodes[first].next;
                if second < 0 || p.nodes[second].next >= 0 || p.nodes[first].left < 0 || p.nodes[second].left < 0 { continue; }
                check_prepare_function(p, c, symbol.node);
                let output = p.nodes[first].type_id;
                if output < 0 || p.types[output].kind != TY_REF || (p.types[output].flags & TF_OPTIONAL) != 0 { continue; }
                let array = p.types[output].element;
                if array < 0 || p.types[array].kind != TY_ARRAY || p.types[array].array_kind != A_GROW || p.types[array].element != TYPE_U8 { continue; }
                var value: i64 = p.nodes[second].type_id;
                if value >= 0 && p.types[value].kind == TY_REF && (p.types[value].flags & TF_OPTIONAL) == 0 && p.types[value].length_storage < 0 { value = p.types[value].element; }
                if value < 0 { continue; }
                if pass == 0 {
                    if (p.nodes[symbol.node].flags & F_GENERIC) != 0 { continue; }
                    if t.kind == TY_SLICE && (p.types[value].flags & TF_CONST) != (t.flags & TF_CONST) { continue; }
                    if check_operation_same(p, value, type_id) { return index; }
                } else {
                    if (p.types[value].kind != TY_STRUCT && p.types[value].kind != TY_ENUM) || p.types[value].kind != t.kind { continue; }
                    if !check_type_is_generic(p, value) { continue; }
                    var bindings = CheckList {};
                    if !check_unify(p, c, value, type_id, bindings) { continue; }
                    var all_bound = true;
                    var gp = p.nodes[symbol.node].third;
                    while gp >= 0 {
                        var found = false;
                        for bi in 0..bindings.count {
                            if check_binding_at(c, bindings, bi).parameter == gp { found = true; break; }
                        }
                        if !found { all_bound = false; break; }
                        gp = p.nodes[gp].next;
                    }
                    if !all_bound { continue; }
                    let substituted = check_substitute(p, c, value, bindings);
                    if substituted < 0 || !check_operation_same(p, substituted, type_id) { continue; }
                    let spec = check_specialize_function(p, c, symbol.node, bindings, token);
                    if spec >= 0 { return spec; }
                }
            }
            pass += 1;
        }
        if namespace_scope == 0 { break; } round += 1;
    }
    return -1;
}
recursive fn check_populate_render_hooks(p: Program&, c: Checker&, type_id: i64, token: i64, depth: i64 = 0) {
    if type_id < 0 || depth > 64 { return; }
    while c.render_hooks.len <= type_id { c.render_hooks.push(-2); }
    if c.render_hooks[type_id] != -2 { return; }
    c.render_hooks[type_id] = -1;
    let hook = check_render_hook(p, c, type_id, token);
    c.render_hooks[type_id] = hook;
    let t = p.types[type_id];
    if hook >= 0 && !(t.kind == TY_STRUCT && t.pool >= 0) { return; }
    if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE {
        check_populate_render_hooks(p, c, t.element, token, depth + 1);
    } else if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        var field = t.first;
        while field >= 0 {
            if t.kind == TY_ENUM {
                var part = p.nodes[field].first;
                while part >= 0 {
                    check_populate_render_hooks(p, c, p.nodes[part].type_id, token, depth + 1);
                    part = p.nodes[part].next;
                }
            } else if (p.nodes[field].flags & F_PAD) == 0 {
                check_populate_render_hooks(p, c, p.nodes[field].type_id, token, depth + 1);
            }
            field = p.nodes[field].next;
        }
    }
}
fn check_render_has_hook(p: Program&, hooks: const i64[:], type_id: i64) -> bool {
    if type_id < 0 { return false; }
    var work: i64[>..] = [type_id]; var cursor = 0;
    while cursor < work.len {
        let current = work[cursor]; cursor += 1;
        if current < hooks.len && hooks[current] >= 0 { return true; }
        let t = p.types[current]; var child = -1;
        if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE { child = t.element; }
        if child >= 0 { var found = false; for old in work { if old == child { found = true; } } if !found { work.push(child); } }
        if t.kind == TY_STRUCT || t.kind == TY_ENUM {
            var field = t.first;
            while field >= 0 {
                if t.kind == TY_ENUM {
                    var part = p.nodes[field].first;
                    while part >= 0 { let ty = p.nodes[part].type_id; if ty >= 0 { var found = false; for old in work { if old == ty { found = true; } } if !found { work.push(ty); } } part = p.nodes[part].next; }
                } else if (p.nodes[field].flags & F_PAD) == 0 {
                    let ty = p.nodes[field].type_id;
                    if ty >= 0 { var found = false; for old in work { if old == ty { found = true; } } if !found { work.push(ty); } }
                }
                field = p.nodes[field].next;
            }
        }
    }
    return false;
}
fn check_render_parameter(p: Program&, c: Checker&, node: i64, type_id: i64) -> i64 {
    if p.types[type_id].kind == TY_REF { return type_id; }
    // A helper for a by-value hook takes its own copy. A const-reference
    // hook needs only a read-only borrow of the original argument.
    var hook = -1;
    if type_id >= 0 && type_id < c.render_hooks.len { hook = c.render_hooks[type_id]; }
    var flags = 0;
    if hook >= 0 {
        let formal = p.nodes[p.nodes[p.symbols[hook].node].first].next;
        let parameter = p.nodes[formal].type_id;
        if p.types[parameter].kind != TY_REF && p.types[parameter].kind != TY_SLICE { return parameter; }
        flags = p.types[parameter].flags & TF_CONST;
    } else if p.types[type_id].kind == TY_INT || p.types[type_id].kind == TY_FLOAT || p.types[type_id].kind == TY_BOOL {
        return type_id;
    }
    if check_addressable(p, node) && check_operation_same(p, check_storage_type(p, node), type_id) {
        if check_borrow_readonly(p, c, node) { flags |= TF_CONST; }
        return render_reference(p, type_id, flags);
    }
    return check_const_type(p, type_id);
}
fn check_render_layout(p: Program&, c: Checker&, type_id: i64, token: i64) -> bool {
    if type_id < 0 && p.diagnostics.len > 0 { return false; }
    var work = CheckList {}; var visited = CheckList {}; check_list_push(c, work, type_id); var at = 0;
    while at < work.count {
        let ty = check_list_at(c, work, at); at += 1;
        if ty < 0 { diagnose(p, token, "empty array element type was never determined"); return false; }
        var seen = false; for index in 0..visited.count { if check_list_at(c, visited, index) == ty { seen = true; break; } }
        if seen { continue; } check_list_push(c, visited, ty);
        let t = p.types[ty];
        if t.kind == TY_STRUCT || t.kind == TY_ENUM {
            check_layout_nominal(p, c, ty);
            var field = p.types[ty].first;
            while field >= 0 { if (p.nodes[field].flags & F_PAD) == 0 { check_list_push(c, work, p.nodes[field].type_id); } field = p.nodes[field].next; }
        } else if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE { check_list_push(c, work, t.element); }
    }
    return true;
}
recursive fn check_render_recurring(p: Program&, c: Checker&, ty: i64, path: CheckList&, recurring: CheckList&, variant: bool = false) {
    if ty < 0 { return; }
    let t = p.types[ty];
    for index in 0..path.count {
        if !check_same_type(p, check_list_at(c, path, index), ty) { continue; }
        var base = ty;
        while p.types[base].kind == TY_REF || p.types[base].kind == TY_ARRAY || p.types[base].kind == TY_SLICE { base = p.types[base].element; if base < 0 { return; } }
        for old in 0..recurring.count { if check_same_type(p, check_list_at(c, recurring, old), base) { return; } }
        check_list_push(c, recurring, base); return;
    }
    if !variant && ty < c.render_hooks.len && c.render_hooks[ty] >= 0 { return; }
    let saved = path; check_list_push(c, path, ty);
    if t.kind == TY_REF || t.kind == TY_ARRAY || t.kind == TY_SLICE { check_render_recurring(p, c, t.element, path, recurring); }
    else if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        var field = t.first;
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 { check_render_recurring(p, c, p.nodes[field].type_id, path, recurring, t.kind == TY_ENUM); }
            field = p.nodes[field].next;
        }
    }
    path = saved;
}
fn check_has_format_hooks(p: Program&, c: Checker&) -> bool {
    while !c.has_format_hooks && c.format_scan_end < p.symbols.len {
        let index = c.format_scan_end; c.format_scan_end += 1;
        let symbol: const Symbol& = p.symbols[index];
        if symbol.node >= 0 && symbol.owner < 0 && token_is(p, symbol.name_token, "format") && (symbol.flags & S_BUILTIN) == 0 {
            c.has_format_hooks = true;
        }
    }
    return c.has_format_hooks;
}
recursive fn check_lower_rendering(p: Program&, c: Checker&, node: i64, builtin: i64, args: CheckList&) -> i64 {
    let hooks_exist = check_has_format_hooks(p, c);
    let wasm_default = (p.pointer_bytes == 4 || p.wide) && builtin >= 0 && builtin <= 2;
    if !hooks_exist && !wasm_default { return -2; }
    var first = 0; if builtin == 2 { first = 1; }
    for index in first..args.count { let argument = check_list_at(c, args, index); if !check_render_layout(p, c, p.nodes[argument].type_id, p.nodes[argument].token) { return -1; } }
    if check_has_format_hooks(p, c) {
        for index in first..args.count {
            check_populate_render_hooks(p, c, p.nodes[check_list_at(c, args, index)].type_id, p.nodes[node].token);
        }
    }
    for index in first..args.count {
        let argument = check_list_at(c, args, index); var path = CheckList {}; var recurring = CheckList {};
        check_render_recurring(p, c, p.nodes[argument].type_id, path, recurring);
        for at in 0..recurring.count {
            if check_render_has_hook(p, c.render_hooks, check_list_at(c, recurring, at)) {
                diagnose(p, p.nodes[argument].token, "a recursively referenced rendered type needs its own format overload to use a part's format overload"); return -1;
            }
        }
    }
    var needed = false;
    for index in first..args.count {
        let argument = check_list_at(c, args, index); var ty: i64 = p.nodes[argument].type_id;
        if check_render_has_hook(p, c.render_hooks, ty) { needed = true; }
        if wasm_default && ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) != 0 { needed = true; }
        while ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
        if wasm_default && ty >= 0 {
            let t = p.types[ty];
            if t.kind == TY_STRUCT || t.kind == TY_ENUM || (t.kind == TY_ARRAY || t.kind == TY_SLICE) && t.element != TYPE_U8 { needed = true; }
        }
    }
    if !needed { return -2; }
    let output_type = render_output_type(p); let array_type = p.types[output_type].element;
    let original = p.nodes[node]; let out = operation_name(p, original.token, "__goose_render_builder");
    let body = new_node(p, N_BLOCK, original.token); p.nodes[body].flags = F_SYNTHETIC;
    let builder = new_node(p, N_VARIABLE, out); p.nodes[builder].flags = F_VAR;
    var limited = false;
    if builtin == 2 {
        let receiver = check_list_at(c, args, 0); let receiver_type = check_array_receiver(p, c, receiver, true);
        if receiver_type < 0 { return -1; }
        let receiver_kind = p.types[receiver_type].array_kind;
        if receiver_kind != A_GROW && receiver_kind != A_GROWSHRINK && receiver_kind != A_LIMITED { diagnose(p, original.token, "formatting requires a growable byte builder"); return -1; }
        var receiver_reference = output_type;
        if receiver_kind == A_LIMITED || receiver_kind == A_GROWSHRINK { limited = true; receiver_reference = render_reference(p, receiver_type); }
        p.nodes[builder].left = operation_type(p, receiver_reference, original.token) as i32;
        p.nodes[receiver].next = -1;
        p.nodes[builder].right = receiver as i32;
    } else {
        p.nodes[builder].left = operation_type(p, array_type, original.token) as i32; p.nodes[builder].right = new_node(p, N_ARRAY, original.token) as i32;
    }
    append_child(p, body, builder);
    for index in first..args.count {
        let argument = check_list_at(c, args, index); let type_id = p.nodes[argument].type_id;
        if type_id < 0 || p.types[type_id].kind == TY_FN { continue; }
        let parameter = check_render_parameter(p, c, argument, type_id);
        let helper = render_function(p, c.render_cache, c.render_hooks, type_id, parameter);
        var argument_output = out;
        if limited {
            argument_output = operation_name(p, original.token, "__goose_render_argument");
            let temporary = new_node(p, N_VARIABLE, argument_output); p.nodes[temporary].flags = F_VAR;
            p.nodes[temporary].left = operation_type(p, array_type, original.token) as i32; p.nodes[temporary].right = new_node(p, N_ARRAY, original.token) as i32; append_child(p, body, temporary);
        }
        p.nodes[argument].next = -1; render_call(p, body, p.nodes[helper].token, argument_output, argument);
        if limited {
            let append_name = operation_name(p, original.token, "append", false);
            let append_symbol = check_builtin_symbol(p, append_name, 25, TYPE_VOID);
            render_call(p, body, append_name, out, operation_ident(p, argument_output), false, append_symbol);
        }
    }
    for key in c.render_cache {
        if p.nodes[key.helper].symbol < 0 {
            let saved_function = c.function_node; c.function_node = -1;
            p.nodes[key.helper].scope = 0; check_declare(p, c, key.helper, 0); c.function_node = saved_function;
        }
    }
    if builtin == 0 {
        let name = operation_name(p, original.token, "print", false); let print_call = new_node(p, N_CALL, original.token); p.nodes[print_call].left = operation_ident(p, name) as i32; p.nodes[print_call].flags = F_FORMAT_RAW | F_SYNTHETIC; append_child(p, print_call, operation_ident(p, out)); append_child(p, body, print_call);
    } else if builtin == 1 { let value = operation_ident(p, out); p.nodes[value].flags |= F_TAIL; p.nodes[body].flags |= F_TAIL; append_child(p, body, value); }
    var result = TYPE_VOID; if builtin == 1 { result = array_type; }
    var lowered = p.nodes[body]; lowered.next = original.next; lowered.flags |= original.flags & F_TAIL; lowered.scope = original.scope;
    node_copy_extra(p, node, body, lowered.flags);
    p.nodes[node] = lowered;
    return check_expression(p, c, node, result);
}

fn check_builtin_pair(p: Program&, first_type: i64, token: i64) -> i64 {
    let first = new_node(p, N_TYPE_ARG, token); p.nodes[first].type_id = first_type as i32;
    let second = new_node(p, N_TYPE_ARG, token); p.nodes[second].type_id = TYPE_BOOL as i32; p.nodes[first].next = second as i32;
    return check_tuple(p, first);
}
// A branch can carry a pool capability only if every value-producing
// path selects a pool of the same kind.
recursive fn check_pool_branch_flags(p: Program&, c: Checker&, receiver: i64) -> i64 {
    let n: const Node& = p.nodes[receiver];
    var values = CheckList {};
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        check_collect_break_values(p, c, receiver, receiver, values);
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 && !check_bottom(p, n.last) {
        check_list_push(c, values, n.last);
    }
    if n.kind == N_IF {
        if n.right >= 0 && !check_bottom(p, n.right) { check_list_push(c, values, n.right); }
        if n.third >= 0 && !check_bottom(p, n.third) { check_list_push(c, values, n.third); }
    }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 {
            let body = p.nodes[arm].right;
            if !check_bottom(p, body) { check_list_push(c, values, body); }
            arm = p.nodes[arm].next;
        }
    }
    var flags = 0;
    for index in 0..values.count {
        let value = check_list_at(c, values, index);
        if value < 0 { return 0; }
        let other = check_pool_flags(p, c, value, true);
        if other == 0 || flags != 0 && other != flags { return 0; }
        flags = other;
    }
    return flags;
}
recursive fn check_pool_flags(p: Program&, c: Checker&, receiver: i64, expression_roots: bool = false) -> i64 {
    let type_id = p.nodes[receiver].type_id;
    if type_id >= 0 && p.types[type_id].kind == TY_REF && (p.types[type_id].flags & TF_OPTIONAL) != 0 { return 0; }
    if type_id >= 0 && (p.types[type_id].flags & F_REUSABLE) != 0 { return p.types[type_id].flags & (F_REUSABLE | F_REUSABLE_SLICES); }
    let kind = p.nodes[receiver].kind;
    if kind == N_IF || kind == N_MATCH || kind == N_BLOCK || kind == N_LOOP {
        return check_pool_branch_flags(p, c, receiver);
    }
    let root = check_place_root(p, receiver); var work: i64[>..] = [];
    if root >= 0 { work.push(root); }
    else if expression_roots {
        var edge_at = check_root_head(c, receiver);
        while edge_at >= 0 {
            let edge = c.roots[edge_at]; edge_at = edge.next;
            if edge.kind != 0 || edge.root < 0 { return 0; }
            work.push(edge.root);
        }
    }
    if work.len == 0 { return 0; }
    var cursor = 0; var found = 0;
    while cursor < work.len {
        let symbol = p.symbols[work[cursor]]; cursor += 1; var flags = 0;
        if symbol.type_id >= 0 && p.types[symbol.type_id].kind == TY_REF && (p.types[symbol.type_id].flags & TF_OPTIONAL) != 0 { return 0; }
        if symbol.node >= 0 { flags = p.nodes[symbol.node].flags & (F_REUSABLE | F_REUSABLE_SLICES); }
        if symbol.type_id >= 0 { flags |= p.types[symbol.type_id].flags & (F_REUSABLE | F_REUSABLE_SLICES); }
        if flags != 0 { if found != 0 && found != flags { return 0; } found = flags; continue; }
        var held = false;
        var edge_at = check_root_head(c, -work[cursor - 1] - 10);
        while edge_at >= 0 {
            let edge = c.roots[edge_at]; edge_at = edge.next;
            if edge.kind != 0 { continue; }
            if edge.root < 0 { return 0; }
            held = true; var seen = false; for old in work { if old == edge.root { seen = true; break; } }
            if !seen { work.push(edge.root); }
        }
        if !held { return 0; }
    }
    return found;
}
recursive fn check_byte_output(p: Program&, c: Checker&, node: i64) {
    let ty = check_array_receiver(p, c, node, true);
    if ty < 0 { return; } let array = p.types[ty]; var byte = false;
    if array.element >= 0 {
        let element = p.types[array.element];
        byte = element.kind == TY_INT && element.count == 8 && element.storage == 0 && element.index_type < 0 && (element.flags & TF_UNSIGNED) != 0;
    }
    if !byte || array.kind != TY_ARRAY || array.array_kind != A_GROW && array.array_kind != A_GROWSHRINK && array.array_kind != A_LIMITED {
        diagnose(p, p.nodes[node].token, "byte output appends only to a writable growable u8 array");
    }
    check_mutation_views(p, c, node, false);
}

// Every route that completes a pending array validates its resolved element.
recursive fn check_complete_pending(p: Program&, c: Checker&, receiver: i64, array: i64, element: i64, token: i64) {
    if element < 0 || p.types[element].kind == TY_VOID || p.types[element].kind == TY_FN ||
       p.types[element].kind == TY_ARRAY && p.types[element].element < 0 ||
       p.types[element].kind == TY_REF && p.types[element].element == TYPE_VOID {
        diagnose(p, token, "cannot infer the element type of this array from this value"); return;
    }
    p.types[array].element = element; type_reindex(p, array);
    check_array_element(p, c, element, p.types[array].array_kind, token);
    if check_pool_flags(p, c, receiver) != 0 && check_size_class(p, element, 0) != 0 {
        diagnose(p, token, "reusable pools require fixed-size elements");
    }
}

// A pending element keeps a string literal's construction form through a
// block tail or a sole returning branch. Names, real joins and breaks do not.
recursive fn check_pending_string(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 || check_bottom(p, node) { return false; }
    let n = p.nodes[node];
    if n.kind == N_STRING { return true; }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 {
        if (n.flags & F_EARLY) != 0 {
            var breaks = CheckList {}; check_collect_break_values(p, c, node, node, breaks);
            if breaks.count != 0 { return false; }
        }
        return check_pending_string(p, c, n.last);
    }
    if n.kind == N_IF && n.third >= 0 {
        if check_bottom(p, n.right) { return check_pending_string(p, c, n.third); }
        if check_bottom(p, n.third) { return check_pending_string(p, c, n.right); }
    }
    if n.kind == N_MATCH {
        var selected = -1; var arm = n.first;
        while arm >= 0 {
            let body = p.nodes[arm].right;
            if !check_bottom(p, body) { if selected >= 0 { return false; } selected = body; }
            arm = p.nodes[arm].next;
        }
        return check_pending_string(p, c, selected);
    }
    return false;
}

recursive fn check_builtin(p: Program&, c: Checker&, node: i64, builtin: i64) -> i64 {
    let n = p.nodes[node]; var args = CheckList {};
    var argument = n.first;
    while argument >= 0 { check_list_push(c, args, argument); argument = p.nodes[argument].next; }
    var minimum = 1; var maximum = 1;
    if builtin == 0 || builtin == 1 { minimum = 0; maximum = 99; }
    if builtin == 2 { minimum = 1; maximum = 99; }
    if builtin == 6 || builtin == 12 || builtin == 14 || builtin == 36 || builtin == 37 { minimum = 0; maximum = 0; }
    if builtin == 11 { minimum = 0; maximum = 1; }
    if builtin == 7 || builtin == 8 || builtin == 19 { minimum = 1; maximum = 99; }
    if builtin == 9 || builtin == 16 { maximum = 2; }
    if builtin == 23 || builtin == 24 || builtin == 25 || builtin == 27 || builtin == 30 || builtin == 31 ||
       builtin == 32 || builtin == 33 || builtin == 35 { minimum = 2; maximum = 2; }
    if builtin == 28 || builtin == 38 || builtin == 39 { minimum = 2; maximum = 3; }
    if builtin == 34 { minimum = 3; maximum = 3; }
    if builtin == 40 { minimum = 2; maximum = 2; }
    if args.count < minimum || args.count > maximum {
        diagnose(p, n.token, "builtin argument count does not match its signature"); return -1;
    }
    if n.third >= 0 { diagnose(p, n.token, "builtin does not accept a trailing function value"); }
    let callee = p.nodes[n.left];
    var type_argument = -1;
    if callee.first >= 0 {
        type_argument = check_resolve_type(p, c, callee.first);
        if p.nodes[callee.first].next >= 0 { diagnose(p, n.token, "builtin accepts one explicit type argument"); }
        if builtin != 11 && builtin != 12 && builtin != 13 && builtin != 14 && builtin != 18 {
            diagnose(p, n.token, "builtin does not accept explicit type arguments");
        }
    }
    var result = TYPE_VOID;
    if builtin == 0 || builtin == 1 || builtin == 2 {
        var start = 0;
        if builtin == 2 {
            let receiver = check_array_receiver(p, c, check_list_at(c, args, 0), true);
            if receiver >= 0 && p.types[receiver].element < 0 { check_complete_pending(p, c, check_list_at(c, args, 0), receiver, TYPE_U8, n.token); }
            if receiver >= 0 && p.types[receiver].element != TYPE_U8 { diagnose(p, n.token, "format receiver must be a byte array"); }
            check_mutation_views(p, c, check_list_at(c, args, 0), false); start = 1;
        }
        for i in start..args.count {
            let ty = check_value(p, c, check_list_at(c, args, i), -1);
            if ty >= 0 && p.types[ty].kind == TY_FN { diagnose(p, n.token, "a function value cannot be formatted"); }
        }
        if builtin == 1 { result = check_array_type(p, TYPE_U8, -1, A_GROW, 0); }
        if (n.flags & F_FORMAT_RAW) == 0 && c.reachable {
            let lowered = check_lower_rendering(p, c, node, builtin, args); if lowered != -2 { return lowered; }
        }
    } else if builtin == 3 { check_condition(p, c, check_list_at(c, args, 0)); check_narrow_condition(p, c, check_list_at(c, args, 0), true); }
    else if builtin == 4 { check_value(p, c, check_list_at(c, args, 0), TYPE_STRING); c.reachable = false; }
    else if builtin == 5 { check_value(p, c, check_list_at(c, args, 0), TYPE_I64); c.reachable = false; }
    else if builtin == 6 { result = TYPE_I64; }
    else if builtin == 14 {
        if type_argument < 0 { diagnose(p, n.token, "default requires an explicit type argument"); return -1; }
        let replacement = check_default(p, c, type_argument, n.token, 0);
        if replacement >= 0 { let next = n.next; node_copy(p, node, replacement); p.nodes[node].next = next; }
        return type_argument;
    } else if builtin == 15 {
        let argument = check_list_at(c, args, 0); let source = check_expression(p, c, argument, -1);
        if source >= 0 && p.types[source].kind == TY_REF { result = check_value(p, c, argument, p.types[source].element); }
        else { result = check_value(p, c, argument, -1); }
        if root_struct_type(p, result) { diagnose(p, n.token, "root owners cannot be copied; bind a reference instead"); }
        if result >= 0 && p.types[result].kind == TY_SLICE { diagnose(p, n.token, "copy takes a stored value or reference, not a slice"); }
        if !check_addressable(p, argument) && !(source >= 0 && p.types[source].kind == TY_REF) { diagnose(p, n.token, "copy of a temporary is unnecessary: its value is already fresh"); }
        if check_type_property(p, result, 6) != 0 { diagnose(p, n.token, "copying values containing self-relative references is unsupported"); }
        if result >= 0 && check_size_class(p, result, 0) == 2 && (p.types[result].kind == TY_ENUM || p.types[result].kind == TY_STRUCT && p.types[result].pool >= 0) { diagnose(p, n.token, "copying a resizable enum or variant is unsupported"); }
        check_copy_roots(c, node, argument);
    } else if builtin == 7 || builtin == 8 {
        let argument = check_list_at(c, args, 0); check_expression(p, c, argument, -1);
        let worker = validation_resolve_thread(p, argument);
        if worker >= 0 { p.nodes[argument].symbol = worker as i32; p.nodes[argument].type_id = p.symbols[worker].type_id as i32; }
        if worker < 0 || p.symbols[worker].node < 0 || (p.nodes[p.symbols[worker].node].flags & F_THREAD) == 0 {
            diagnose(p, n.token, "thread_spawn requires a thread_fn declaration");
        } else {
            let fnnode = p.symbols[worker].node;
            var active = false;
            for index in 0..c.checking_count { if c.checking[index].function_node == fnnode { active = true; break; } }
            if !active { check_function(p, c, fnnode); }
            var formal = p.nodes[fnnode].first; var i = 1;
            while formal >= 0 && i < args.count {
                check_value(p, c, check_list_at(c, args, i), p.nodes[formal].type_id); formal = p.nodes[formal].next; i += 1;
            }
            if formal >= 0 || i != args.count { diagnose(p, n.token, "thread worker argument count does not match"); }
        }
        result = TYPE_I64;
    } else if builtin == 9 {
        check_value(p, c, check_list_at(c, args, 0), TYPE_I64); result = TYPE_BOOL;
        if args.count == 2 { check_byte_output(p, c, check_list_at(c, args, 1)); }
    }
    else if builtin == 10 {
        let argument = check_list_at(c, args, 0);
        validation_thread_transfer(p, argument, check_expression(p, c, argument, -1));
        let ty = check_value(p, c, argument, -1);
        // A root owner has no single image, even with flat fields.
        if ty >= 0 && (check_contains_refs(p, ty, 0) || root_struct_type(p, ty) || p.types[ty].kind == TY_ARRAY && p.types[ty].element < 0 || p.types[ty].kind == TY_VOID || p.types[ty].kind == TY_FN) { diagnose(p, n.token, "queue messages must be flat values with a concrete element type"); }
        result = TYPE_BOOL;
    } else if builtin == 11 || builtin == 12 || builtin == 13 {
        if type_argument < 0 { diagnose(p, n.token, "queue builtin requires an explicit message type"); return -1; }
        if check_contains_refs(p, type_argument, 0) || root_struct_type(p, type_argument) || p.types[type_argument].kind == TY_VOID || p.types[type_argument].kind == TY_FN { diagnose(p, n.token, "queue message type must be flat"); }
        if builtin == 11 || builtin == 12 {
            result = type_argument;
            if builtin == 12 || args.count > 0 { result = check_builtin_pair(p, type_argument, n.token); }
        }
        if args.count > 0 { check_value(p, c, check_list_at(c, args, 0), TYPE_I64); }
    } else if builtin == 18 {
        if type_argument < 0 { diagnose(p, n.token, "from_bytes requires an explicit result type"); return -1; }
        let bytes = check_array_receiver(p, c, check_list_at(c, args, 0), false);
        if bytes >= 0 && p.types[bytes].element != TYPE_U8 { diagnose(p, n.token, "from_bytes requires bytes"); }
        let destination = p.types[type_argument];
        if destination.kind != TY_ARRAY || destination.array_kind != A_GROW && destination.array_kind != A_GROWSHRINK && destination.array_kind != A_VAR {
            diagnose(p, n.token, "from_bytes constructs only a resizable or variable array");
        } else {
            let element = destination.element;
            if check_type_property(p, element, 5) != 0 || root_struct_type(p, element) || check_size_class(p, element, 0) >= 2 {
                diagnose(p, n.token, "from_bytes requires a contiguous image without external references");
            } else if !check_image_links(p, element, element) {
                diagnose(p, n.token, "from_bytes requires relative references to point at an element of the array or one of its variants");
            } else if destination.array_kind == A_GROWSHRINK && check_type_property(p, element, 3) != 0 {
                diagnose(p, n.token, "from_bytes grow-shrink array cannot hold relative references: a shrink would free what they still name");
            }
            check_from_bytes_indices(p, c, element, n.token);
        }
        result = check_builtin_pair(p, type_argument, n.token); check_add_root(c, node, -2);
    } else if builtin == 36 || builtin == 37 {
        // The call's base file name and 1-based line; written in a parameter
        // default, those of the call that left the argument out.
        var at: i64 = n.token;
        if c.call_location >= 0 && c.call_location_function == c.function_node { at = c.call_location; }
        let location = p.tokens[at];
        var replacement = -1;
        if builtin == 37 { replacement = new_node(p, N_INTEGER, at); p.nodes[replacement].integer = location.line; }
        else {
            let source = p.sources[location.source];
            var name: u8[>..] = [];
            name.append(p.text[source.path_start..source.path_start + source.path_len]);
            var base = 0;
            for byte, i in name { if byte == '/' || byte == '\\' { base = i + 1; } }
            var token = location; token.kind = T_STRLIT as u8; token.flags = 0;
            token.text_start = p.text.len as i32; token.text_len = (name.len - base) as i32; p.text.append(name[base..]);
            let token_id = p.tokens.len; p.tokens.push(token);
            replacement = new_node(p, N_STRING, token_id);
        }
        let next = n.next; let scope = n.scope;
        node_copy(p, node, replacement); p.nodes[node].next = next; p.nodes[node].scope = scope;
        return check_expression(p, c, node, -1);
    } else if builtin == 20 {
        watch_chk_glob_var_writes += 1;
        if c.initializing_globals { watch_chk_glob_embeds += 1; }
        let argument = check_list_at(c, args, 0); check_value(p, c, argument, TYPE_STRING);
        let replacement = source_embed_file(p, node, argument);
        if replacement < 0 { return -1; }
        let next = n.next; let scope = n.scope;
        node_copy(p, node, replacement); p.nodes[node].next = next; p.nodes[node].scope = scope;
        return check_expression(p, c, node, -1);
    } else if builtin == 19 {
        watch_chk_glob_var_writes += 1;
        if c.initializing_globals { watch_chk_glob_embeds += 1; }
        for i in 0..args.count { check_value(p, c, check_list_at(c, args, i), TYPE_STRING); }
        let replacement = source_embed_shader(p, node);
        if replacement < 0 { return -1; }
        let next = n.next; let scope = n.scope;
        node_copy(p, node, replacement); p.nodes[node].next = next; p.nodes[node].scope = scope;
        return check_expression(p, c, node, -1);
    } else if builtin == 16 || builtin == 17 {
        let source = check_list_at(c, args, 0); let storage = check_array_receiver(p, c, source, false);
        if storage < 0 { return -1; }
        let element = p.types[storage].element;
        if element < 0 { diagnose(p, n.token, "a byte image requires a concrete source type"); }
        if check_type_property(p, element, 5) != 0 { diagnose(p, n.token, "byte images cannot contain slices, plain references, pool-relative references or function values"); }
        if builtin == 16 {
            if args.count == 2 { check_byte_output(p, c, check_list_at(c, args, 1)); }
            else { result = check_array_type(p, TYPE_U8, -1, A_GROW, 0); check_add_root(c, node, -2); }
        } else {
            result = check_type(p, TY_SLICE, TYPE_U8, -1, -1, TF_CONST);
            check_copy_roots(c, node, source); check_add_root(c, node, check_place_root(p, source), 1);
        }
    } else {
        let write = builtin == 2 || builtin >= 24 && builtin <= 37;
        let receiver = check_array_receiver(p, c, check_list_at(c, args, 0), write);
        if receiver < 0 { return -1; }
        var element = p.types[receiver].element; let array_kind = p.types[receiver].array_kind;
        if builtin >= 38 { result = check_range_builtin(p, c, node, builtin, args, receiver); }
        if builtin == 21 || builtin == 22 || builtin == 23 { result = TYPE_I64; }
        if builtin == 22 && array_kind != A_LIMITED { diagnose(p, n.token, "cap is available only on limited arrays"); }
        if builtin == 23 {
            if array_kind == A_VAR || array_kind == A_SLICE { diagnose(p, n.token, "index_of requires a fixed-stride array owner"); }
            let argument = check_list_at(c, args, 1);
            var actual = check_single_expression(p, c, argument);
            actual = check_read_value_type(p, c, argument, actual);
            if actual >= 0 && p.types[actual].kind != TY_REF && check_addressable(p, argument) && check_same_type(p, check_storage_type(p, argument), element) {
                var flags = 0; if check_readonly(p, c, argument, true) { flags |= TF_CONST; }
                let reference = check_type(p, TY_REF, element, 0, -1, flags);
                actual = check_expect(p, c, argument, actual, reference);
            }
            if actual < 0 || p.types[actual].kind != TY_REF || (p.types[actual].flags & TF_OPTIONAL) != 0 || p.types[actual].length_storage >= 0 || !check_same_type(p, p.types[actual].element, element) {
                diagnose(p, n.token, "index_of requires a reference to an element of its array owner");
            }
        }
        if builtin >= 24 && builtin <= 37 {
            if p.types[receiver].kind != TY_ARRAY || array_kind == A_FIXED || array_kind == A_VAR {
                diagnose(p, n.token, "array operation requires a resizable or limited owner");
            }
            let shrink = builtin == 26 || builtin == 27 || builtin == 28 || builtin == 29 || builtin == 32 || builtin == 34 || builtin == 35;
            check_mutation_views(p, c, check_list_at(c, args, 0), shrink);
            // A verified image may contain links to elements in the removed suffix.
            if array_kind == A_GROWSHRINK && shrink && builtin != 29 && check_type_property(p, element, 6) != 0 {
                diagnose(p, n.token, "cannot partially shrink an array whose elements contain self-relative references");
            }
            if builtin == 24 || builtin == 30 || builtin == 31 {
                if element < 0 {
                    let value = check_list_at(c, args, 1);
                    element = check_value(p, c, value, -1);
                    if check_pending_string(p, c, value) {
                        element = check_array_type(p, TYPE_U8, -1, A_VAR, 0);
                        check_expect(p, c, value, p.nodes[value].type_id, element);
                    }
                    check_complete_pending(p, c, check_list_at(c, args, 0), receiver, element, n.token);
                } else { check_value(p, c, check_list_at(c, args, 1), element); }
                let root = check_place_root(p, check_list_at(c, args, 0));
                if check_contains_refs(p, element, 0) { check_store_roots(p, c, root, check_list_at(c, args, 1)); }
                if builtin == 30 { result = TYPE_I64; }
                else if element >= 0 && p.types[element].kind == TY_REF { result = check_loaded_type(p, element); check_copy_roots(c, node, check_list_at(c, args, 1)); }
                else { var flags = 0; if element >= 0 && p.types[element].storage == 1 { flags |= TF_CONST; } result = check_type(p, TY_REF, element, 0, -1, flags); check_add_root(c, node, root, 1); }
            } else if builtin == 25 {
                let source_node = check_list_at(c, args, 1);
                if element >= 0 && (p.nodes[source_node].kind == N_ARRAY || p.nodes[source_node].kind == N_FILL) {
                    var expected_run = check_type(p, TY_SLICE, element, -1, -1, 0);
                    if check_size_class(p, element, 0) == 1 { expected_run = check_array_type(p, element, -1, A_VAR, 0); }
                    check_expression(p, c, source_node, expected_run);
                }
                let source = check_array_receiver(p, c, source_node, false);
                if source >= 0 {
                    if element < 0 { element = p.types[source].element; check_complete_pending(p, c, check_list_at(c, args, 0), receiver, element, n.token); }
                    else if !check_same_type(p, element, p.types[source].element) { diagnose(p, n.token, "append requires the same element type"); }
                    if check_contains_refs(p, element, 0) { check_store_roots(p, c, check_place_root(p, check_list_at(c, args, 0)), check_list_at(c, args, 1)); }
                }
            } else if builtin == 26 { result = check_loaded_type(p, element); check_copy_roots(c, node, check_list_at(c, args, 0)); }
            else if builtin == 27 || builtin == 28 || builtin == 32 {
                if builtin == 32 {
                    let index = check_list_at(c, args, 1);
                    let ty = check_numeric_value_type(p, check_value(p, c, index, -1));
                    if c.reachable && !check_integer(ty) { diagnose(p, p.nodes[index].token, "free requires an integer index"); }
                } else { check_value(p, c, check_list_at(c, args, 1), TYPE_I64); }
                if builtin == 28 && args.count == 3 { check_value(p, c, check_list_at(c, args, 2), element); }
            } else if builtin == 33 || builtin == 34 || builtin == 35 {
                let view = check_type(p, TY_SLICE, element, -1, -1, 0);
                if builtin != 33 { check_value(p, c, check_list_at(c, args, 1), check_const_type(p, view)); }
                if builtin != 35 {
                    var count_index = 1; if builtin == 34 { count_index = 2; }
                    let count_arg = check_list_at(c, args, count_index);
                    check_value(p, c, count_arg, TYPE_I64);
                    var always_runs = false;
                    if builtin == 33 {
                        let k = check_constant(p, c, count_arg, 0, true);
                        always_runs = k.valid && k.value > 0;
                    }
                    let default_mark = check_flow_mark(c); let default_reachable = c.reachable;
                    let default_value = check_default(p, c, element, n.token, 0);
                    if !always_runs {
                        check_flow_undo(c, default_mark);
                        c.reachable = default_reachable;
                    }
                    check_flow_close(c, default_mark);
                    p.nodes[node].aux = default_value as i32;
                    if builtin == 34 && check_type_property(p, element, 6) != 0 { diagnose(p, n.token, "realloc_slice cannot move elements containing self-relative references"); }
                    result = view; check_add_root(c, node, check_place_root(p, check_list_at(c, args, 0)), 1);
                }
            }
            if builtin >= 30 {
                let flags = check_pool_flags(p, c, check_list_at(c, args, 0));
                var required = F_REUSABLE; if builtin >= 33 { required |= F_REUSABLE_SLICES; }
                if array_kind != A_GROW || flags != required { diagnose(p, n.token, "allocation builtin requires the corresponding reusable slot or slice pool"); }
                if element < 0 || check_size_class(p, element, 0) != 0 { diagnose(p, n.token, "reusable pools require fixed-size elements"); }
            }
        }
    }
    if p.nodes[node].kind == N_CALL {
        p.nodes[node].symbol = check_builtin_symbol(p, callee.token, builtin, result) as i32;
        p.nodes[n.left].symbol = p.nodes[node].symbol;
    }
    return result;
}
// range_index, check_length and move_from (upstream §3.3), on arrays and
// slices of fixed-size elements: the checked start of a slice inside the
// receiver, a count validated against a data stack, and an equal-length copy
// that is safe for overlapping slices. A failed check aborts in every build,
// with the runtime's message or the string literal given in its place.
recursive fn check_range_builtin(p: Program&, c: Checker&, node: i64, builtin: i64, args: CheckList&, receiver: i64) -> i64 {
    let n = p.nodes[node]; let element = p.types[receiver].element; let array_kind = p.types[receiver].array_kind;
    let target = check_list_at(c, args, 0); let argument = check_list_at(c, args, 1);
    var name = "range_index"; if builtin == 39 { name = "check_length"; } else if builtin == 40 { name = "move_from"; }
    let fixed = element >= 0 && check_size_class(p, element, 0) == 0;
    if builtin == 40 {
        if p.types[receiver].kind != TY_SLICE { diagnose(p, n.token, ".move_from requires a slice receiver"); }
        else if check_readonly(p, c, target) { diagnose(p, n.token, "cannot .move_from through a non-writable value"); }
        if element >= 0 && !fixed { diagnose(p, n.token, ".move_from requires fixed-size elements"); }
        if element >= 0 { check_value(p, c, argument, check_const_type(p, check_type(p, TY_SLICE, element, -1, -1, 0))); }
        else { check_value(p, c, argument, -1); }
        if element >= 0 && check_type_property(p, element, 6) != 0 { diagnose(p, n.token, ".move_from cannot copy elements containing self-relative references"); }
        if element >= 0 && check_contains_refs(p, element, 0) { check_store_roots(p, c, check_place_root(p, target), argument); }
        return TYPE_VOID;
    }
    if element >= 0 && !fixed {
        var message: u8[>..] = []; message.push('.'); message.append(name); message.append(" needs fixed-size elements: ");
        render_type_name(p, receiver, message); message.append(" is sequential (§3.3)");
        diagnose(p, n.token, message);
    }
    if builtin == 38 {
        if p.types[receiver].kind != TY_ARRAY || array_kind == A_VAR { diagnose(p, n.token, ".range_index requires a fixed-stride array owner"); }
        if element >= 0 { check_value(p, c, argument, check_const_type(p, check_type(p, TY_SLICE, element, -1, -1, 0))); }
        else { check_value(p, c, argument, -1); }
    } else {
        if p.types[receiver].kind != TY_ARRAY || array_kind != A_GROW && array_kind != A_GROWSHRINK { diagnose(p, n.token, ".check_length requires a resizable array owner"); }
        let count = check_numeric_value_type(p, check_value(p, c, argument, -1));
        if c.reachable && !check_integer(count) { diagnose(p, p.nodes[argument].token, ".check_length requires an integer count"); }
    }
    if args.count == 3 {
        let reason = check_list_at(c, args, 2); check_value(p, c, reason, TYPE_STRING);
        if p.nodes[reason].kind != N_STRING {
            var message: u8[>..] = []; message.push('.'); message.append(name); message.append(" takes its abort message as a string literal");
            diagnose(p, p.nodes[reason].token, message);
        }
    }
    return TYPE_I64;
}
recursive fn check_obvious_void_body(p: Program&, body: i64) -> bool {
    if body < 0 { return true; }
    let n = p.nodes[body];
    if n.kind == N_BLOCK {
        if (n.flags & F_TAIL) == 0 || n.last < 0 { return true; }
        return check_obvious_void_body(p, n.last);
    }
    if n.kind == N_IF { return check_obvious_void_body(p, n.right) && (n.third < 0 || check_obvious_void_body(p, n.third)); }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { if !check_obvious_void_body(p, p.nodes[arm].right) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    return n.kind == N_WHILE || n.kind == N_FOR || n.kind == N_CONST_FOR ||
        n.kind == N_ASSIGN || n.kind == N_MULTI_ASSIGN || n.kind == N_VARIABLE ||
        n.kind == N_EMPTY || n.kind == N_RETURN && n.first < 0;
}

recursive fn check_prepare_function(p: Program&, c: Checker&, function_node: i64) {
    if p.nodes[function_node].type_id >= 0 { return; }
    // Result inference below reads the body of a recursive function without a declared result.
    if (p.nodes[function_node].flags & F_RECURSIVE) != 0 && p.nodes[function_node].left < 0 { parse_deferred_body(p, function_node); }
    let n = p.nodes[function_node];
    let saved_scope = c.scope; let saved_function = c.function_node; let saved_slot = c.next_slot;
    let symbol = n.symbol;
    if n.scope >= 0 { c.scope = n.scope; }
    else if symbol >= 0 && p.symbols[symbol].scope >= 0 { c.scope = p.symbols[symbol].scope; }
    c.function_node = function_node; c.next_slot = 0;
    check_enter(c, function_node); p.nodes[function_node].scope = c.scope as i32;
    check_ensure_generics(p, c, function_node);
    let saved_implicit_scope = c.implicit_type_scope;
    let origin = node_origin(p, function_node);
    if n.kind == N_FUNCTION && origin < 0 { c.implicit_type_scope = c.scope; }
    var generic = n.third >= 0; var param = n.first;
    while param >= 0 {
        var ty: i64 = p.nodes[param].type_id;
        if ty < 0 {
            if p.nodes[param].left >= 0 { ty = check_resolve_type(p, c, p.nodes[param].left); }
            else { ty = check_type(p, TY_GENERIC, -1, 0, param, 0); }
        }
        // These primitive value types need neither annotation loading nor
        // a generic type walk.
        if !check_body_scalar(ty) {
            ty = check_value_annotation(p, c, p.nodes[param].left, ty);
            if ty >= 0 && p.types[ty].kind == TY_GENERIC { generic = true; }
            if check_has_generic(p, ty, 0) { generic = true; }
        }
        p.nodes[param].type_id = ty as i32;
        let ps = check_declare(p, c, param, c.scope); p.symbols[ps].type_id = ty;
        let vi = check_variable_index(c, ps); check_set_assigned(c, vi, true, true);
        if ty >= 0 && check_contains_refs(p, ty, 0) {
            var root_kind = 0; if p.types[ty].kind == TY_SLICE { root_kind = 1; }
            check_add_root(c, -ps - 10, ps, root_kind);
        }
        param = p.nodes[param].next;
    }
    c.implicit_type_scope = saved_implicit_scope;
    var ret = n.left; var written = -1;
    if origin >= 0 { written = p.nodes[origin].left; }
    while ret >= 0 {
        let result_type = check_resolve_type(p, c, ret);
        // A relative result introduced by substitution leaves as a value.
        // A result explicitly written with relative storage is an error.
        if result_type >= 0 && p.types[result_type].kind == TY_REF && p.types[result_type].length_storage >= 0 {
            var value_type = result_type;
            if written >= 0 {
                let written_type = p.nodes[written].type_id;
                if check_has_generic(p, written_type, 0) && (p.types[written_type].kind != TY_REF || p.types[written_type].length_storage < 0) {
                    value_type = check_loaded_type(p, result_type);
                }
            }
            let loaded = check_value_annotation(p, c, ret, value_type);
            p.nodes[ret].type_id = loaded as i32;
        }
        if written >= 0 { written = p.nodes[written].next; }
        ret = p.nodes[ret].next;
    }
    var result = -1; if n.left >= 0 { result = check_tuple(p, n.left); }
    if result < 0 && (n.flags & F_RECURSIVE) != 0 && n.right >= 0 && check_obvious_void_body(p, n.right) { result = TYPE_VOID; }
    if n.kind == N_FUNCTION_VALUE && n.left < 0 && n.aux >= 0 { result = n.aux; }
    if n.right < 0 && result < 0 { result = TYPE_VOID; }
    let type_id = add_type(p, Type { kind: TY_FN, element: result, declaration: function_node, first: n.first, size: p.pointer_bytes, align: p.pointer_bytes });
    p.nodes[function_node].type_id = type_id as i32;
    if symbol >= 0 { p.symbols[symbol].type_id = type_id; }
    if generic { p.nodes[function_node].flags |= F_GENERIC; }
    c.scope = saved_scope; c.function_node = saved_function; c.next_slot = saved_slot;
}
fn check_has_generic(p: Program&, ty: i64, depth: i64) -> bool { return check_type_property(p, ty, 0) != 0; }
fn check_environment_head(c: Checker&, function_node: i64) -> i64 {
    if function_node < 0 || function_node >= c.environment_heads.len { return -1; }
    return c.environment_heads[function_node];
}
fn check_environment_add(p: Program&, c: Checker&, value: CheckEnvironment) {
    let function_node = c.function_node;
    if function_node < 0 || value.symbol < 0 { return; }
    let symbol = p.symbols[value.symbol];
    if symbol.owner == function_node || (symbol.flags & (S_TYPE | S_FUNCTION)) != 0 { return; }
    if (symbol.flags & S_GLOBAL) != 0 && (symbol.type_id < 0 || p.types[symbol.type_id].kind != TY_REF || (p.types[symbol.type_id].flags & TF_OPTIONAL) == 0) { return; }
    let head = check_environment_head(c, function_node); var at = head;
    while at >= 0 { let old = c.environments[at]; if old.symbol == value.symbol { return; } at = old.next; }
    while c.environment_heads.len <= function_node { c.environment_heads.push(-1); }
    var entry = value; entry.next = head;
    let id = c.environments.len; c.environments.push(entry); c.environment_heads[function_node] = id;
}
inline fn check_environment_note(p: Program&, c: Checker&, symbol: i64) {
    if symbol < 0 || c.function_node < 0 { return; }
    let s: const Symbol& = p.symbols[symbol];
    if s.owner == c.function_node || (s.flags & (S_TYPE | S_FUNCTION)) != 0 { return; }
    if (s.flags & S_GLOBAL) != 0 && !c.optional_globals { return; }
    let vi = check_variable_index(c, symbol); if vi < 0 { return; }
    let v: const CheckVariable& = c.variables[vi];
    check_environment_add(p, c, CheckEnvironment { symbol: symbol, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed, readonly: v.readonly });
}
fn check_environment_callee(p: Program&, c: Checker&, function_node: i64) {
    if function_node == c.function_node { return; }
    var at = check_environment_head(c, function_node);
    while at >= 0 { let value = c.environments[at]; at = value.next; check_environment_add(p, c, value); }
}
fn check_environment_same(p: Program&, c: Checker&, function_node: i64, token: i64) -> bool {
    var active = false;
    for index in 0..c.checking_count { if c.checking[index].function_node == function_node { active = true; } }
    var at = check_environment_head(c, function_node);
    while at >= 0 {
        let previous = c.environments[at]; at = previous.next;
        let vi = check_variable_index(c, previous.symbol); if vi < 0 { return false; }
        let current = c.variables[vi];
        if active {
            if previous.narrowed >= 0 && !check_same_type(p, previous.narrowed, current.narrowed) {
                diagnose(p, token, "recursive call requires a captured optional to remain narrowed");
            }
        } else if current.assigned != previous.assigned ||
           (p.symbols[previous.symbol].flags & S_MUTABLE) == 0 && current.maybeassigned != previous.maybeassigned ||
           !check_same_type(p, current.narrowed, previous.narrowed) || current.readonly != previous.readonly { return false; }
    }
    return true;
}
fn check_function_reached(p: Program&, c: Checker&, function_node: i64, token: i64) -> bool {
    var declaration = function_node; var depth = 0;
    while declaration >= 0 && p.nodes[declaration].kind == N_FUNCTION && depth < 64 {
        let symbol = p.nodes[declaration].symbol;
        if symbol >= 0 && p.symbols[symbol].scope >= 0 {
            let scope = p.symbols[symbol].scope;
            if scope > 0 && c.scopes[scope].namespace_node < 0 && p.symbols[symbol].index < 0 {
                diagnose(p, token, "a nested function is called before its declaration is reached"); return false;
            }
            return true;
        }
        declaration = node_origin(p, declaration); depth += 1;
    }
    return true;
}

fn check_need_active(c: Checker&, function_node: i64) -> bool {
    for index in 0..c.checking_count { if c.checking[index].function_node == function_node { return true; } }
    return false;
}
fn check_need_target(p: Program&, c: Checker&, target: i64, path: i64) -> i64 {
    let declaration = check_function_declaration(p, target); var cursor = path;
    while cursor >= 0 {
        let frame = c.need_frames[cursor];
        if p.nodes[frame.function_node].kind == N_FUNCTION && check_function_declaration(p, frame.function_node) == declaration { return cursor; }
        cursor = frame.parent;
    }
    return -1;
}
fn check_need_context(p: Program&, c: Checker&, function_node: i64) -> bool {
    for need in c.needs {
        if need.function_node != function_node { continue; }
        let found = check_need_target(p, c, need.target, c.need_path);
        if found >= 0 && c.need_frames[found].function_node != need.target { return false; }
    }
    return true;
}
fn check_need_error(p: Program&, c: Checker&, function_node: i64, target: i64, token: i64, path: i64, found: i64) {
    var message: u8[>..] = [];
    if found < 0 { message.format("call requires an enclosing nonlocal return target"); }
    else { message.format("recursive call changes the enclosing specialization of a long-distance return"); }
    message.format(" [callee#", function_node, " target#", target, " innermost#", found, " path");
    var cursor = path;
    while cursor >= 0 { let frame = c.need_frames[cursor]; message.format(" ", frame.function_node); cursor = frame.parent; }
    message.format("]"); diagnose(p, token, message);
}
recursive fn check_need_on_path(p: Program&, c: Checker&, function_node: i64, target: i64, token: i64, path: i64) {
    let found = check_need_target(p, c, target, path);
    if found < 0 { check_need_error(p, c, function_node, target, token, path, -1); return; }
    if c.need_frames[found].function_node != target { check_need_error(p, c, function_node, target, token, path, c.need_frames[found].function_node); return; }
    var cursor = path;
    while cursor != found {
        let frame = c.need_frames[cursor]; check_add_need(p, c, frame.function_node, target); cursor = frame.parent;
    }
}
recursive fn check_add_need(p: Program&, c: Checker&, function_node: i64, target: i64) {
    if function_node < 0 || function_node == target { return; }
    for need in c.needs { if need.function_node == function_node && need.target == target { return; } }
    c.needs.push(CheckNeed { function_node: function_node, target: target });
    let end = c.need_edges.len;
    for index in 0..end {
        let edge = c.need_edges[index];
        if edge.function_node == function_node { check_need_on_path(p, c, function_node, target, edge.token, edge.path); }
    }
}
fn check_reuse_needs(p: Program&, c: Checker&, function_node: i64, token: i64) -> bool {
    if !check_need_context(p, c, function_node) && !check_need_active(c, function_node) { return false; }
    c.need_edges.push(CheckNeedEdge { function_node: function_node, token: token, path: c.need_path });
    let end = c.needs.len;
    for index in 0..end {
        let need = c.needs[index];
        if need.function_node == function_node { check_need_on_path(p, c, function_node, need.target, token, c.need_path); }
    }
    return true;
}

// The parameters of an instance whose bare type variable literal arguments
// alone bound: each reads as a constant of unknown value that adapts where
// it is used (upstream §7.7).
fn check_mark_literal_parameters(p: Program&, c: Checker&, original: i64, copy: i64, bindings: CheckList&) {
    var formal = p.nodes[original].first; var param = p.nodes[copy].first;
    while formal >= 0 && param >= 0 {
        let ty = p.nodes[formal].type_id; let symbol = p.nodes[param].symbol;
        if ty >= 0 && p.types[ty].kind == TY_GENERIC && symbol >= 0 && (p.nodes[formal].flags & F_VAR) == 0 {
            for index in 0..bindings.count {
                let b = check_binding_at(c, bindings, index);
                if b.parameter == p.types[ty].declaration && b.literal { p.symbols[symbol].flags |= S_LITERAL; }
            }
        }
        formal = p.nodes[formal].next; param = p.nodes[param].next;
    }
}
// A scalar argument that makes a literal parameter: a numeric constant or a
// literal parameter passed on. A construct of constants, a shift of one or
// a float computed from typed integers binds its default type as a typed
// value would (upstream 71e5ade1, §7.7).
fn check_literal_scalar(p: Program&, node: i64) -> bool {
    if check_literal_parameter(p, node) { return true; }
    let ty = check_numeric_value_type(p, p.nodes[node].type_id);
    return check_integer(ty) && check_literal_tree(p, node, 0) || check_float(ty) && check_float_constant_tree(p, node, 0);
}
// Marks the binding of `parameter` as made by literals alone, unless one of
// the first `typed` bindings (explicit and typed arguments) is its.
fn check_mark_literal_binding(c: Checker&, bindings: CheckList&, parameter: i64, typed: i64) {
    var item = bindings.first; var at = 0;
    while item >= 0 {
        if c.binding_work[item].parameter == parameter {
            if at >= typed { c.binding_work[item].literal = true; }
            return;
        }
        item = c.binding_work[item].next; at += 1;
    }
}
recursive fn check_specialize_function(p: Program&, c: Checker&, original: i64, bindings: CheckList&, token: i64) -> i64 {
    if !check_function_reached(p, c, original, token) { return -1; }
    if bindings.count == 0 && check_environment_same(p, c, original, token) {
        if (p.nodes[original].flags & F_CHECKED) == 0 && !check_need_active(c, original) { return p.nodes[original].symbol; }
        if check_reuse_needs(p, c, original, token) { return p.nodes[original].symbol; }
    }
    let bh = check_spec_bindings_hash(p, c, original, bindings, true);
    var spec_id = check_spec_hash_head(c, bh);
    while spec_id >= 0 {
        let spec: const CheckSpecialization& = c.specializations[spec_id]; spec_id = spec.next_hash;
        if spec.original != original || spec.binding_hash != bh || spec.binding_count != bindings.count { continue; }
        var equal = true; var item = bindings.first;
        for i in 0..bindings.count {
            let b = c.binding_work[item]; item = b.next;
            let old = c.bindings[spec.binding_start + i];
            if old.parameter != b.parameter || old.literal != b.literal || !check_binding_same(p, old.value, b.value) { equal = false; break; }
        }
        if equal && check_environment_same(p, c, p.symbols[spec.symbol].node, token) && check_reuse_needs(p, c, p.symbols[spec.symbol].node, token) {
            if watch_chk_rec_active && watch_chk_rec_frames.len > 0 && spec.symbol >= watch_chk_decls {
                watch_chk_note_call(spec.symbol, token);
            }
            return spec.symbol;
        }
    }
    var same_declaration = 0;
    for active_index in 0..c.checking_count { let active = c.checking[active_index].function_node; if active == original || node_origin(p, active) == original { same_declaration += 1; } }
    if same_declaration >= 16 || c.inference_depth >= 64 { diagnose(p, token, "function specialization does not reach a finite set"); return -1; }
    if watch_chk_replay_active {
        let replayed_sym = watch_chk_try_replay_spec(p, c, original, bindings, bh, token);
        if replayed_sym >= 0 {
            if watch_chk_rec_active && watch_chk_rec_frames.len > 0 && replayed_sym >= watch_chk_decls {
                watch_chk_note_call(replayed_sym, token);
            }
            return replayed_sym;
        }
    }
    parse_deferred_body(p, original);
    c.inference_depth += 1;
    let saved_syntax = c.clone_syntax; let saved_reparse = c.clone_reparse; let saved_syn_rp = c.syntax_reparse;
    let saved_body = c.syntax_body; let saved_function = c.syntax_function;
    c.clone_syntax = false; c.clone_reparse = false; c.syntax_function = original;
    let sbody, sreparse = check_ensure_syntax_body(p, c, original);
    c.syntax_body = sbody; c.syntax_reparse = sreparse;
    check_body_flush(p, c);
    check_body_discard_function(p, c, original);
    let copy = check_clone(p, c, original, bindings);
    c.clone_syntax = saved_syntax; c.clone_reparse = saved_reparse; c.syntax_reparse = saved_syn_rp;
    c.syntax_body = saved_body; c.syntax_function = saved_function;
    p.nodes[copy].type_id = -1; p.nodes[copy].third = -1; set_node_origin(p, copy, original);
    p.nodes[copy].flags &= ~F_GENERIC;
    if p.nodes[original].kind == N_FUNCTION_VALUE {
        for binding_index in 0..bindings.count { let binding = check_binding_at(c, bindings, binding_index); if binding.parameter == original { p.nodes[copy].aux = binding.value as i32; } }
    }
    let old = p.symbols[p.nodes[original].symbol];
    let symbol = p.symbols.len;
    p.symbols.push(Symbol { name_token: old.name_token, node: copy, scope: -2, flags: old.flags, owner: old.owner });
    p.nodes[copy].symbol = symbol as i32;
    let start = c.bindings.len; var item = bindings.first;
    for index in 0..bindings.count {
        let binding = c.binding_work[item]; item = binding.next;
        c.bindings.push(binding);
    }
    check_add_specialization(c, CheckSpecialization { original: original, symbol: symbol, binding_start: start, binding_count: bindings.count, binding_hash: bh });
    if watch_active { wchk_record_spec_bind_hash(p, c, copy, bindings); }
    let saved = c.scope; c.scope = c.scopes[p.nodes[original].scope].parent;
    check_enter(c, copy);
    for b_index in 0..bindings.count { let b = check_binding_at(c, bindings, b_index);
        if p.nodes[b.parameter].token < 0 || p.nodes[original].kind == N_FUNCTION_VALUE && b.parameter == original { continue; }
        let binding = new_node(p, N_TYPE_PARAM, p.nodes[b.parameter].token); p.nodes[binding].type_id = b.value as i32;
        check_declare(p, c, binding, c.scope);
    }
    p.nodes[copy].scope = c.scope as i32;
    push_instantiation(p, original, token);
    check_prepare_function(p, c, copy); check_mark_literal_parameters(p, c, original, copy, bindings); check_function(p, c, copy);
    pop_instantiation(p);
    p.nodes[original].flags |= p.nodes[copy].flags & (F_CAPTURE | F_NONLOCAL);
    if node_captures(p, original) < 0 { set_node_captures(p, original, node_captures(p, copy)); }
    c.scope = saved; c.inference_depth -= 1;
    if watch_chk_rec_active && watch_chk_rec_frames.len > 0 && symbol >= watch_chk_decls {
        watch_chk_note_call(symbol, token);
    }
    return symbol;
}

recursive fn check_find_it(p: Program&, node: i64) -> i64 {
    if node < 0 { return -1; }
    let n = p.nodes[node];
    if n.kind == N_NAME && token_is(p, n.token, "it") { return n.token; }
    if n.kind == N_FUNCTION_VALUE { return -1; }
    if n.kind == N_FUNCTION {
        var parameter = n.first;
        while parameter >= 0 { if token_is(p, p.nodes[parameter].token, "it") { return -1; } parameter = p.nodes[parameter].next; }
        return check_find_it(p, n.right);
    }
    var child = n.first;
    while child >= 0 { let found = check_find_it(p, child); if found >= 0 { return found; } child = p.nodes[child].next; }
    let left = check_find_it(p, n.left); if left >= 0 { return left; }
    let right = check_find_it(p, n.right); if right >= 0 { return right; }
    return check_find_it(p, n.third);
}
recursive fn check_implicit_function_parameter(p: Program&, c: Checker&, node: i64, count: i64) {
    let n = p.nodes[node];
    if n.kind != N_FUNCTION_VALUE || (n.flags & F_EXPLICIT_PARAMS) != 0 || n.first >= 0 || count != 1 { return; }
    var token = check_find_it(p, n.right);
    if token < 0 { token = operation_name(p, n.token, "__goose_unused_parameter"); }
    let parameter = new_node(p, N_PARAM, token);
    p.nodes[node].first = parameter as i32; p.nodes[node].last = parameter as i32; p.nodes[node].type_id = -1;
    p.nodes[node].flags &= ~F_CHECKED;
    if n.symbol >= 0 { p.symbols[n.symbol].type_id = -1; }
    let saved = c.scope; c.scope = n.scope;
    check_prepare_function(p, c, node); c.scope = saved;
}

recursive fn check_same_signature(p: Program&, c: Checker&, a: i64, b: i64) -> bool {
    check_prepare_function(p, c, a); check_prepare_function(p, c, b);
    var ap = p.nodes[a].first; var bp = p.nodes[b].first;
    while ap >= 0 && bp >= 0 {
        if !check_same_type(p, p.nodes[ap].type_id, p.nodes[bp].type_id) { return false; }
        ap = p.nodes[ap].next; bp = p.nodes[bp].next;
    }
    return ap < 0 && bp < 0;
}
fn check_function_cutoff(p: Program&, c: Checker&, owner: i64, token: i64) -> i64 {
    var function_node = c.function_node;
    while function_node >= 0 {
        let symbol = p.nodes[function_node].symbol;
        if symbol < 0 { break; }
        let parent = p.symbols[symbol].owner;
        if parent == owner { return p.nodes[function_node].token; }
        function_node = parent;
    }
    return token;
}
recursive fn check_function_shadowed(p: Program&, c: Checker&, candidate: i64, candidates: CheckList&, token: i64) -> bool {
    let s = p.symbols[candidate];
    if s.owner < 0 || p.nodes[s.node].kind != N_FUNCTION { return false; }
    if s.owner == c.function_node && s.index < 0 { return true; }
    if candidates.count == 1 { return false; }
    var cutoff = token;
    if s.owner != c.function_node { cutoff = check_function_cutoff(p, c, s.owner, token); }
    let position = p.nodes[s.node].token;
    var item = candidates.first;
    for index in 0..candidates.count {
        let other = c.integer_work[item].value; item = c.integer_work[item].next;
        let o = p.symbols[other];
        if other == candidate || o.owner != s.owner || o.scope != s.scope || p.nodes[o.node].kind != N_FUNCTION { continue; }
        let at = p.nodes[o.node].token;
        if s.owner == c.function_node && o.index < 0 { continue; }
        if (at <= cutoff && (position > cutoff || at > position) || position > cutoff && at > cutoff && at < position) && check_same_signature(p, c, s.node, o.node) { return true; }
    }
    return false;
}

fn check_function_declaration(p: Program&, function_node: i64) -> i64 {
    var declaration = function_node;
    while declaration >= 0 && node_origin(p, declaration) >= 0 { declaration = node_origin(p, declaration); }
    return declaration;
}

// Borrowing matching storage is an exact call match. Conversion and AST
// adaptation still use check_conversion/check_expect after selection.
recursive fn check_exact_borrow(p: Program&, c: Checker&, node: i64, expected: i64) -> bool {
    if expected < 0 || p.types[expected].kind != TY_REF || p.types[expected].length_storage >= 0 || (p.types[expected].flags & TF_OPTIONAL) != 0 { return false; }
    if node < 0 || check_bottom(p, node) { return true; }
    let n = p.nodes[node];
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 && !check_bottom(p, n.last) { check_list_push(c, values, n.last); }
        if values.count == 0 { return false; }
        for index in 0..values.count { if !check_exact_borrow(p, c, check_list_at(c, values, index), expected) { return false; } }
        return true;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_exact_borrow(p, c, n.last, expected); }
    if n.kind == N_IF { return n.third >= 0 && check_exact_borrow(p, c, n.right, expected) && check_exact_borrow(p, c, n.third, expected); }
    if n.kind == N_MATCH {
        var arm = n.first;
        if arm < 0 { return false; }
        while arm >= 0 { if !check_exact_borrow(p, c, p.nodes[arm].right, expected) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    if check_addressable(p, node) && check_operation_same(p, check_storage_type(p, node), p.types[expected].element) { return true; }
    return n.type_id >= 0 && p.types[n.type_id].kind == TY_REF && check_operation_same(p, n.type_id, expected);
}

fn check_argument_inference(p: Program&, c: Checker&, node: i64, formal: i64, function_node: i64 = -1, parameter: i64 = -1) -> i64 {
    var actual: i64 = p.nodes[node].type_id;
    if actual >= 0 && function_node >= 0 && p.nodes[function_node].kind == N_FUNCTION_VALUE && parameter >= 0 && p.nodes[parameter].left < 0 {
        let n = p.nodes[node];
        if (n.kind == N_IF || n.kind == N_MATCH || n.kind == N_BLOCK || n.kind == N_LOOP) && p.types[actual].kind == TY_REF && (p.types[actual].flags & TF_OPTIONAL) == 0 {
            return p.types[actual].element;
        }
        if p.types[actual].kind == TY_REF && p.types[actual].length_storage >= 0 {
            let loaded = check_loaded_type(p, actual);
            if p.types[actual].pool < 0 && check_readonly(p, c, node) { return check_const_type(p, loaded); }
            return loaded;
        }
        // A non-fixed lvalue binds an untyped block parameter by reference (§4.1).
        if p.types[actual].kind != TY_REF && check_size_class(p, actual, 0) > 0 && check_addressable(p, node) {
            var flags = 0; if check_readonly(p, c, node) { flags |= TF_CONST; }
            return check_type(p, TY_REF, actual, 0, -1, flags);
        }
        return actual;
    }
    if actual < 0 || formal < 0 || p.types[formal].kind != TY_GENERIC { return actual; }
    if p.types[actual].kind == TY_INT { return check_index_value(p, node, check_numeric_value_type(p, actual)); }
    if p.types[actual].kind == TY_REF {
        return check_loaded_type(p, actual);
    }
    if check_size_class(p, actual, 0) > 0 && check_addressable(p, node) {
        var flags = 0; if check_readonly(p, c, node) { flags |= TF_CONST; }
        actual = check_type(p, TY_REF, actual, 0, -1, flags);
    }
    return actual;
}

// Literals constrain generics after typed inputs, as their scalar leaves do.
recursive fn check_literal_argument(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; }
    if check_bottom(p, node) { return true; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_ARRAY || n.kind == N_FILL {
        var child = n.first;
        while child >= 0 { if !check_literal_argument(p, c, child, depth + 1) { return false; } child = p.nodes[child].next; }
        return true;
    }
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 && !check_bottom(p, n.last) { check_list_push(c, values, n.last); }
        if values.count == 0 { return false; }
        for index in 0..values.count { if !check_literal_argument(p, c, check_list_at(c, values, index), depth + 1) { return false; } }
        return true;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_literal_argument(p, c, n.last, depth + 1); }
    if n.kind == N_IF { return n.third >= 0 && check_literal_argument(p, c, n.right, depth + 1) && check_literal_argument(p, c, n.third, depth + 1); }
    if n.kind == N_MATCH {
        var arm = n.first;
        if arm < 0 { return false; }
        while arm >= 0 { if !check_literal_argument(p, c, p.nodes[arm].right, depth + 1) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    return n.kind == N_NULL || check_literal_tree(p, node, 0) || check_float_literal_tree(p, node, 0) || check_flex_integer(p, c, node).flexible;
}
fn check_float_argument(p: Program&, c: Checker&, node: i64) -> bool {
    var leaf: i64 = p.nodes[node].type_id;
    while leaf >= 0 && p.types[leaf].kind == TY_ARRAY { leaf = p.types[leaf].element; }
    return check_float(check_numeric_value_type(p, leaf)) && check_literal_argument(p, c, node);
}

recursive fn check_choose_call(p: Program&, c: Checker&, callee_node: i64, args: CheckList&, candidates: CheckList&, no_defaults: bool) -> CheckChoice {
    var best = -1; var best_score = 9223372036854775807; var ambiguous = false; var best_hof = false; var best_converting = true;
    var best_bindings = CheckList {}; var best_written = 0; var typeless_known = false; var typeless = false;
    var arg_masks_known = false; var arg_lit_mask: u64 = 0; var arg_flt_mask: u64 = 0;
    let callee_tok = p.nodes[callee_node].token; let callee_first = p.nodes[callee_node].first;
    // Keep only node IDs across inference. Nested selections append their own suffix.
    let args_base = c.choice_args.len;
    var arg_item = args.first;
    for index in 0..args.count {
        c.choice_args.push(c.integer_work[arg_item].value);
        arg_item = c.integer_work[arg_item].next;
    }
    var candidate_item = candidates.first;
    for candidate_index in 0..candidates.count {
        let candidate = c.integer_work[candidate_item].value; candidate_item = c.integer_work[candidate_item].next;
        let fnnode = p.symbols[candidate].node;
        if (p.symbols[candidate].owner >= 0) && check_function_shadowed(p, c, candidate, candidates, callee_tok) { continue; }
        check_prepare_function(p, c, fnnode);
        let fn_third = p.nodes[fnnode].third;
        let has_generic = fn_third >= 0 || (p.nodes[fnnode].flags & F_GENERIC) != 0;
        // Trailing function values bind leftover generics. They may follow
        // the written prefix even when ordinary parameters take defaults.
        var parameter_count = 0; var required = 0; var parameter = p.nodes[fnnode].first;
        while parameter >= 0 {
            parameter_count += 1;
            if no_defaults || p.nodes[parameter].right < 0 { required = parameter_count; }
            parameter = p.nodes[parameter].next;
        }
        var written = min(args.count, parameter_count);
        while written > 0 && p.nodes[c.choice_args[args_base + written - 1]].kind == N_FUNCTION_VALUE { written -= 1; }
        while written > required {
            let actual = p.nodes[c.choice_args[args_base + written - 1]].type_id;
            if actual < 0 || p.types[actual].kind != TY_FN { break; }
            written -= 1;
        }
        if written < required || (written < args.count && fn_third < 0) { continue; }
        if candidates.count > 1 && callee_first < 0 {
            // Quick concrete nominal mismatch reject before allocating bindings.
            var qf = p.nodes[fnnode].first; var qi = 0; var qok = true;
            while qf >= 0 && qi < written {
                let ft = p.nodes[qf].type_id;
                let an = c.choice_args[args_base + qi];
                let at = p.nodes[an].type_id;
                if ft >= 0 && at >= 0 && ft != at && p.nodes[an].kind != N_NULL {
                    var fk = p.types[ft].kind; var ak = p.types[at].kind;
                    var fbase: i64 = ft; var abase: i64 = at;
                    if fk == TY_REF { fbase = p.types[ft].element; if fbase >= 0 { fk = p.types[fbase].kind; } }
                    if ak == TY_REF { abase = p.types[at].element; if abase >= 0 { ak = p.types[abase].kind; } }
                    if fk == TY_STRUCT && ak == TY_STRUCT && fbase != abase {
                        let ft_s: const Type& = p.types[fbase]; let at_s: const Type& = p.types[abase];
                        if ft_s.pool < 0 && at_s.pool < 0 && (!has_generic || (ft_s.arguments < 0 && at_s.arguments < 0)) &&
                           ft_s.declaration >= 0 && at_s.declaration >= 0 && ft_s.declaration != at_s.declaration &&
                           !check_bottom(p, an) {
                            qok = false; break;
                        }
                    } else if fk == TY_ENUM && ak == TY_STRUCT {
                        let at_s: const Type& = p.types[abase];
                        if at_s.pool < 0 && !check_bottom(p, an) { qok = false; break; }
                    } else if fk == TY_STRUCT && ak == TY_ENUM {
                        let ft_s: const Type& = p.types[fbase];
                        if ft_s.pool < 0 && !check_bottom(p, an) { qok = false; break; }
                    } else if (fk == TY_STRUCT || fk == TY_ENUM) && (ak == TY_INT || ak == TY_FLOAT || ak == TY_BOOL || ak == TY_SLICE || ak == TY_ARRAY) {
                        if !check_bottom(p, an) { qok = false; break; }
                    } else if (ak == TY_STRUCT || ak == TY_ENUM) && (fk == TY_INT || fk == TY_FLOAT || fk == TY_BOOL || fk == TY_SLICE || fk == TY_ARRAY) {
                        if !check_bottom(p, an) { qok = false; break; }
                    } else if fk == TY_SLICE && (ak == TY_INT || ak == TY_FLOAT || ak == TY_BOOL) {
                        if !check_bottom(p, an) { qok = false; break; }
                    } else if ak == TY_SLICE && (fk == TY_INT || fk == TY_FLOAT || fk == TY_BOOL) {
                        if !check_bottom(p, an) { qok = false; break; }
                    }
                }
                qf = p.nodes[qf].next; qi += 1;
            }
            if !qok { continue; }
        }
        var bindings = CheckList {};
        var generic = fn_third; var explicit_arg = callee_first; var matches = true;
        while generic >= 0 && explicit_arg >= 0 {
            let ty = check_resolve_type(p, c, explicit_arg);
            if !check_bind_generic(p, c, generic, ty, bindings) { matches = false; }
            generic = p.nodes[generic].next; explicit_arg = p.nodes[explicit_arg].next;
        }
        if explicit_arg >= 0 || !matches { continue; }
        var typed_bindings = 0;
        if has_generic {
            if !typeless_known {
                typeless_known = true;
                for arg_index in 0..args.count {
                    let arg = c.choice_args[args_base + arg_index]; let ty = p.nodes[arg].type_id;
                    if check_empty_tree(p, arg) || ty >= 0 && p.types[ty].kind == TY_REF && p.types[ty].element == TYPE_VOID { typeless = true; break; }
                }
            }
            if !arg_masks_known && args.count <= 64 {
                arg_masks_known = true;
                for arg_index in 0..args.count {
                    let arg = c.choice_args[args_base + arg_index];
                    let is_lit = check_literal_argument(p, c, arg);
                    if is_lit || check_literal_parameter(p, arg) { arg_lit_mask |= (1 as u64) << (arg_index as u64); }
                    if is_lit {
                        var leaf: i64 = p.nodes[arg].type_id;
                        while leaf >= 0 && p.types[leaf].kind == TY_ARRAY { leaf = p.types[leaf].element; }
                        if check_float(check_numeric_value_type(p, leaf)) { arg_flt_mask |= (1 as u64) << (arg_index as u64); }
                    }
                }
            }
            var infer_formal = p.nodes[fnnode].first; var infer_index = 0;
            while infer_formal >= 0 && infer_index < written {
                let argument = c.choice_args[args_base + infer_index];
                let skip_lit = if arg_masks_known { (arg_lit_mask & ((1 as u64) << (infer_index as u64))) != 0 }
                    else { check_literal_argument(p, c, argument) || check_literal_parameter(p, argument) };
                if !skip_lit &&
                   !check_unify(p, c, p.nodes[infer_formal].type_id, check_argument_inference(p, c, argument, p.nodes[infer_formal].type_id, fnnode, infer_formal), bindings) { matches = false; break; }
                infer_formal = p.nodes[infer_formal].next; infer_index += 1;
            }
            if !matches { continue; }
            typed_bindings = bindings.count;
            // A floating literal-like argument binds before integer literals;
            // typed arguments have already anchored their generic parameters.
            if !arg_masks_known || arg_flt_mask != 0 {
                infer_formal = p.nodes[fnnode].first; infer_index = 0;
                while infer_formal >= 0 && infer_index < written {
                    let is_flt = if arg_masks_known { (arg_flt_mask & ((1 as u64) << (infer_index as u64))) != 0 }
                        else { check_float_argument(p, c, c.choice_args[args_base + infer_index]) };
                    if is_flt {
                        let argument = c.choice_args[args_base + infer_index];
                        check_unify(p, c, p.nodes[infer_formal].type_id, p.nodes[argument].type_id, bindings);
                    }
                    infer_formal = p.nodes[infer_formal].next; infer_index += 1;
                }
            }
        }
        var formal = p.nodes[fnnode].first; var index = 0; var score = 0; var converting = false;
        while formal >= 0 && index < written {
            let arg_node = c.choice_args[args_base + index];
            let ft = p.nodes[formal].type_id; let at = p.nodes[arg_node].type_id;
            if (p.nodes[arg_node].flags & F_ARRAY_JOIN) != 0 && (ft < 0 || p.types[ft].kind != TY_SLICE) { matches = false; break; }
            if !has_generic && ft == at && ft >= 0 {
                let fk = p.types[ft].kind;
                let ak = p.nodes[arg_node].kind;
                if fk != TY_REF && fk != TY_SLICE && fk != TY_FN && p.types[ft].index_type < 0 {
                    if ak != N_ARRAY && ak != N_FILL && ak != N_LOOP && ak != N_BLOCK && ak != N_IF && ak != N_MATCH {
                        formal = p.nodes[formal].next; index += 1; continue;
                    }
                } else if fk == TY_REF && ak == N_NAME && p.types[ft].length_storage < 0 {
                    let elem = p.types[ft].element;
                    let ek = if elem >= 0 { p.types[elem].kind } else { -1 };
                    if ek != TY_ARRAY && ek != TY_SLICE {
                        let sym = p.nodes[arg_node].symbol;
                        if (p.types[ft].flags & TF_CONST) != 0 || (sym >= 0 && p.symbols[sym].type_id == ft) {
                            formal = p.nodes[formal].next; index += 1; continue;
                        }
                    }
                } else if fk == TY_SLICE && ak == N_NAME && (p.types[ft].flags & TF_CONST) != 0 {
                    formal = p.nodes[formal].next; index += 1; continue;
                }
            }
            if ft >= 0 && at >= 0 && p.types[ft].kind == TY_FN && p.types[at].kind == TY_FN {
                if !check_bind_generic(p, c, p.types[ft].declaration, at, bindings) { matches = false; break; }
            } else if (has_generic || ft != at) && !check_unify(p, c, ft, check_argument_inference(p, c, arg_node, ft, fnnode, formal), bindings) && !check_literal_tree(p, arg_node, 0) && !check_float_literal_tree(p, arg_node, 0) { matches = false; break; }
            var concrete = if bindings.count == 0 { ft } else { check_substitute(p, c, ft, bindings) };
            if concrete >= 0 && p.types[concrete].kind == TY_REF && (p.types[concrete].flags & TF_OPTIONAL) == 0 && p.types[concrete].element >= 0 && p.types[p.types[concrete].element].kind == TY_ARRAY {
                let flags = check_pool_flags(p, c, arg_node);
                if flags != 0 && (p.types[concrete].flags & (F_REUSABLE | F_REUSABLE_SLICES)) != flags {
                    var qualified = p.types[concrete]; qualified.flags |= flags; concrete = intern_type(p, qualified);
                    if !check_bind_generic(p, c, formal, concrete, bindings) { matches = false; break; }
                }
            }
            if concrete >= 0 && (p.types[concrete].kind == TY_SLICE || p.types[concrete].kind == TY_REF) &&
               (p.types[concrete].flags & TF_CONST) == 0 && check_argument_readonly(p, c, arg_node, concrete) {
                if (p.nodes[fnnode].flags & F_EXTERN) != 0 { matches = false; break; }
                concrete = check_const_type(p, concrete);
                if !check_bind_generic(p, c, formal, concrete, bindings) { matches = false; break; }
            }
            var conversion = check_conversion(p, c, arg_node, at, concrete);
            if conversion > 0 && check_exact_borrow(p, c, arg_node, concrete) { conversion = 0; }
            // An optional reference converts to no value: only a reference
            // parameter takes it (upstream UnifyArg retries only a plain
            // reference as its pointee).
            if at >= 0 && concrete >= 0 && p.types[at].kind == TY_REF && (p.types[at].flags & TF_OPTIONAL) != 0 && p.types[concrete].kind != TY_REF { conversion = -1; matches = false; break; }
            // A value parameter takes its argument's type exactly but for the
            // constness of the type itself (upstream TopConstEq, tier 0/1).
            if conversion > 0 && at >= 0 && concrete >= 0 && p.types[at].kind != TY_REF && p.types[concrete].kind != TY_REF && check_top_const_same(p, at, concrete) { conversion = 0; }
            // A const slice bound through a reference to a mutable one only by
            // read-only instantiation ranks below a reference to a const slice.
            if conversion == 0 && concrete >= 0 && p.types[concrete].kind == TY_REF {
                let pointee = p.types[concrete].element; let storage = check_storage_type(p, arg_node);
                if pointee >= 0 && storage >= 0 && p.types[pointee].kind == TY_SLICE && p.types[storage].kind == TY_SLICE &&
                   (p.types[pointee].flags & TF_CONST) == 0 && (p.types[storage].flags & TF_CONST) != 0 { conversion = 2; }
            }
            if conversion < 0 { matches = false; break; } else if conversion > 0 && score < 2 { score = 2; }
            var value_type: i64 = at;
            if value_type >= 0 && p.types[value_type].kind == TY_REF { value_type = p.types[value_type].element; }
            if check_integer(check_numeric_value_type(p, value_type)) && check_float(check_numeric_value_type(p, concrete)) { converting = true; }
            if has_generic && !typeless && check_has_generic(p, ft, 0) && score < 1 { score = 1; }
            formal = p.nodes[formal].next; index += 1;
        }
        if !matches { continue; }
        // A default string literal is read-only, as an argument would be, so
        // its slice parameter instantiates read-only (upstream read-only
        // instantiation, §9.5).
        var default_formal = formal;
        while default_formal >= 0 && index >= written {
            let value = p.nodes[default_formal].right;
            if value >= 0 && (p.nodes[value].kind == N_STRING || p.nodes[value].kind == N_CALL && p.nodes[value].first < 0 &&
                              p.nodes[p.nodes[value].left].kind == N_NAME && token_is(p, p.nodes[p.nodes[value].left].token, "src_file")) {
                var concrete = check_substitute(p, c, p.nodes[default_formal].type_id, bindings);
                if concrete >= 0 && p.types[concrete].kind == TY_SLICE && (p.types[concrete].flags & TF_CONST) == 0 {
                    if (p.nodes[fnnode].flags & F_EXTERN) != 0 { matches = false; break; }
                    concrete = check_const_type(p, concrete);
                    if !check_bind_generic(p, c, default_formal, concrete, bindings) { matches = false; break; }
                }
            }
            default_formal = p.nodes[default_formal].next;
        }
        if !matches { continue; }
        var hof = false;
        while index < args.count {
            let extra = c.choice_args[args_base + index]; let extra_type = p.nodes[extra].type_id;
            if extra_type < 0 || p.types[extra_type].kind != TY_FN { break; }
            var unbound = -1; var candidate_generic = fn_third;
            while candidate_generic >= 0 {
                if check_find_binding(c, bindings, candidate_generic) < 0 { unbound = candidate_generic; break; }
                candidate_generic = p.nodes[candidate_generic].next;
            }
            if unbound < 0 || !check_bind_generic(p, c, unbound, extra_type, bindings) { break; }
            hof = true; index += 1;
        }
        if index != args.count { continue; }
        while formal >= 0 {
            if no_defaults || p.nodes[formal].right < 0 { matches = false; break; }
            formal = p.nodes[formal].next;
        }
        if !matches { continue; }
        generic = fn_third;
        while generic >= 0 {
            if check_find_binding(c, bindings, generic) < 0 { matches = false; break; }
            generic = p.nodes[generic].next;
        }
        if !matches { continue; }
        // A literal argument to a bare type variable that no typed argument
        // binds stays a literal inside the instance (upstream §7.7).
        if has_generic && (p.nodes[fnnode].flags & F_EXTERN) == 0 {
            var literal_formal = p.nodes[fnnode].first; var literal_index = 0;
            while literal_formal >= 0 && literal_index < written {
                let ft = p.nodes[literal_formal].type_id;
                if ft >= 0 && p.types[ft].kind == TY_GENERIC && (p.nodes[literal_formal].flags & F_VAR) == 0 && check_literal_scalar(p, c.choice_args[args_base + literal_index]) {
                    let parameter = p.types[ft].declaration;
                    // Names inferred from an annotation have a concrete
                    // argument type. Only declared and untyped parameters
                    // can read as literals (upstream TryMatch).
                    if (p.nodes[parameter].flags & F_SYNTHETIC) == 0 {
                        check_mark_literal_binding(c, bindings, parameter, typed_bindings);
                    }
                }
                literal_formal = p.nodes[literal_formal].next; literal_index += 1;
            }
        }
        if best < 0 || !converting && best_converting || converting == best_converting && !converting && score < best_score {
            best = candidate; best_score = score; ambiguous = false; best_hof = hof; best_converting = converting;
            best_bindings = bindings; best_written = written;
        } else if converting == best_converting && (converting || score == best_score) { ambiguous = true; }
    }
    c.choice_args.resize(args_base);
    return CheckChoice { symbol: best, bindings: best_bindings, ambiguous: ambiguous, hof: best_hof, converting: best_converting, written: best_written };
}

fn check_context_float(c: Checker&, node: i64) -> i64 {
    if node < 0 || node >= c.contextual_lookup.len { return -1; }
    return c.contextual_lookup[node];
}
fn check_names_generic(p: Program&, c: Checker&, type_id: i64, generic: i64) -> bool {
    var work = CheckList {}; var visited = CheckList {}; check_list_push(c, work, type_id);
    var work_index = 0;
    while work_index < work.count {
        let ty = check_list_at(c, work, work_index); work_index += 1;
        if ty < 0 { continue; }
        var seen = false;
        for index in 0..visited.count { if check_list_at(c, visited, index) == ty { seen = true; break; } }
        if seen { continue; } check_list_push(c, visited, ty);
        let t = p.types[ty];
        if t.kind == TY_GENERIC && t.declaration == generic { return true; }
        if t.kind == TY_REF || t.kind == TY_SLICE || t.kind == TY_ARRAY || t.kind == TY_FN { check_list_push(c, work, t.element); }
        if t.kind == TY_FN || t.kind == TY_TUPLE {
            var part = t.first;
            while part >= 0 { check_list_push(c, work, p.nodes[part].type_id); part = p.nodes[part].next; }
        }
        if t.kind == TY_STRUCT || t.kind == TY_ENUM {
            var nominal = ty; if t.kind == TY_STRUCT && t.pool >= 0 { nominal = t.pool; }
            var argument = p.types[nominal].arguments;
            while argument >= 0 { check_list_push(c, work, p.nodes[argument].type_id); argument = p.nodes[argument].next; }
        }
    }
    return false;
}
fn check_same_bindings(p: Program&, c: Checker&, left: CheckList&, right: CheckList&) -> bool {
    if left.count != right.count { return false; }
    for index in 0..left.count {
        let binding = check_binding_at(c, left, index); var found = false;
        for other in 0..right.count {
            let candidate = check_binding_at(c, right, other);
            if candidate.parameter == binding.parameter && check_binding_same(p, candidate.value, binding.value) { found = true; break; }
        }
        if !found { return false; }
    }
    return true;
}
recursive fn check_context_float_choice(p: Program&, c: Checker&, node: i64, callee_node: i64, args: CheckList&, candidates: CheckList&, natural: CheckChoice, expected: i64) -> CheckChoice {
    if natural.symbol < 0 || natural.ambiguous { return natural; }
    let original = p.symbols[natural.symbol].node;
    let fn_left = p.nodes[original].left;
    if p.nodes[original].kind != N_FUNCTION || (p.nodes[original].flags & F_EXTERN) != 0 || fn_left < 0 || p.nodes[fn_left].next >= 0 { return natural; }
    let result = p.nodes[fn_left].type_id;
    if result < 0 || p.types[result].kind != TY_GENERIC { return natural; }
    let generic = p.types[result].declaration;
    var own = false; var parameter = p.nodes[original].third; var ordinal = 0;
    while parameter >= 0 {
        if parameter == generic {
            if ordinal < check_list_count(p, p.nodes[callee_node].first) { return natural; }
            own = true; break;
        }
        parameter = p.nodes[parameter].next; ordinal += 1;
    }
    if !own { return natural; }
    var narrowed = CheckList {}; var floating = false;
    var original_bindings = natural.bindings;
    for index in 0..original_bindings.count {
        var binding = check_binding_at(c, original_bindings, index);
        if binding.parameter == generic {
            if binding.value != TYPE_F64 { return natural; }
            binding.value = TYPE_F32; floating = true;
        }
        check_binding_push(c, narrowed, binding);
    }
    if !floating { return natural; }
    var trial_args = CheckList {}; var formal = p.nodes[original].first; var index = 0; var changed = false;
    while formal >= 0 {
        let ft = p.nodes[formal].type_id;
        let mentions = check_names_generic(p, c, ft, generic);
        if mentions && (ft < 0 || p.types[ft].kind != TY_GENERIC || index >= args.count) { return natural; }
        if index < args.count {
            let argument = check_list_at(c, args, index); var trial = argument;
            if mentions {
                let at = check_numeric_value_type(p, p.nodes[argument].type_id);
                let integer = check_integer(at) && (check_literal_tree(p, argument, 0) || check_constant(p, c, argument, 0).valid);
                if !check_float_literal_tree(p, argument, 0) && !integer && check_context_float(c, argument) < 0 { return natural; }
                trial = new_node(p, N_NAME, p.nodes[argument].token);
                p.nodes[trial].type_id = TYPE_F32 as i32; p.nodes[trial].flags = F_CHECKED | (p.nodes[trial].flags & F_HAS_EXTRA);
                changed = true;
            }
            check_list_push(c, trial_args, trial);
        }
        index += 1; formal = p.nodes[formal].next;
    }
    while index < args.count { check_list_push(c, trial_args, check_list_at(c, args, index)); index += 1; }
    if !changed { return natural; }
    let trial = check_choose_call(p, c, callee_node, trial_args, candidates, false); var trial_bindings = trial.bindings;
    if trial.symbol != natural.symbol || trial.ambiguous || !check_same_bindings(p, c, narrowed, trial_bindings) { return natural; }
    while c.contextual_lookup.len <= node { c.contextual_lookup.push(-1); }
    let key = c.contextual_floats.len;
    c.contextual_floats.push(CheckContextFloat { node: node, original: original, bindings: narrowed }); c.contextual_lookup[node] = key;
    if expected == TYPE_F32 { return trial; }
    return natural;
}
recursive fn check_narrow_context_float(p: Program&, c: Checker&, node: i64) -> bool {
    let key = check_context_float(c, node);
    if key < 0 || p.nodes[node].kind != N_CALL { return false; }
    let context = c.contextual_floats[key]; var bindings = context.bindings;
    let symbol = check_specialize_function(p, c, context.original, bindings, p.nodes[node].token);
    if symbol < 0 { return false; }
    let function_node = p.symbols[symbol].node;
    p.nodes[node].symbol = symbol as i32; p.nodes[p.nodes[node].left].symbol = symbol as i32;
    var parameter = p.nodes[function_node].first; var argument = p.nodes[node].first;
    // Only a named function narrows here; its arguments are not returned (§4.1).
    let returning = c.returning;
    while parameter >= 0 && argument >= 0 {
        check_value(p, c, argument, p.nodes[parameter].type_id);
        c.returning = false; check_slot_value(p, c, argument, p.nodes[parameter].type_id); c.returning = returning;
        parameter = p.nodes[parameter].next; argument = p.nodes[argument].next;
    }
    p.nodes[node].type_id = p.types[p.symbols[symbol].type_id].element as i32;
    return p.nodes[node].type_id == TYPE_F32;
}

// A nonlocal exit from function_node to an enclosing active function: the
// variables unassigned when function_node was entered that the exit assigns,
// met over the exits, for replay where function_node is called. entry is the
// delta since function_node's own mark, whose state now is at that mark for
// variables it leaves out.
fn check_flow_base(c: Checker&, tag: i64, vi: i64, assigned: bool&, maybeassigned: bool&) {
    if c.variables[vi].seen == tag {
        let flow = c.flow_work[c.variables[vi].seen_at]; assigned = flow.old_assigned; maybeassigned = flow.old_maybeassigned; return;
    }
    assigned = c.variables[vi].assigned; maybeassigned = c.variables[vi].maybeassigned;
}
fn check_record_outer_exits(p: Program&, c: Checker&, function_node: i64, mark: CheckFlowMark&, entry_tag: i64, exit_start: i64) {
    if (p.nodes[function_node].flags & F_NONLOCAL) == 0 { return; }
    let scope = p.nodes[function_node].scope; let exit_end = c.exit_work.len;
    for exit_index in exit_start..exit_end {
        let exit = c.exit_work[exit_index]; if exit.backedge || exit.target == function_node { continue; }
        var active = false;
        for index in 0..c.checking_count - 1 { if c.checking[index].function_node == exit.target { active = true; break; } }
        if !active { continue; }
        var summary = c.scopes[scope].outer_exits;
        while summary >= 0 && c.outer_exits[summary].target != exit.target { summary = c.outer_exits[summary].next; }
        let first = summary < 0;
        // A new summary span replaces the previous one each time.
        let start = c.outer_flows.len;
        for at in exit.flow.first..exit.flow.first + exit.flow.count {
            let value = c.flow_work[at]; let vi = value.variable;
            if c.variables[vi].born >= mark.stamp { continue; }
            var base_assigned = false; var base_maybeassigned = false; check_flow_base(c, entry_tag, vi, base_assigned, base_maybeassigned);
            if base_assigned { continue; }
            var assigned = value.assigned; var maybeassigned = value.maybeassigned && !base_maybeassigned;
            if !first {
                // A variable the previous summary leaves out was unassigned there.
                assigned = false; var previous = c.outer_exits[summary].flow;
                for old_index in previous.first..previous.first + previous.count {
                    let old = c.outer_flows[old_index]; if old.variable != vi { continue; }
                    assigned = old.assigned && value.assigned; maybeassigned = old.maybeassigned || maybeassigned; break;
                }
            }
            if !assigned && !maybeassigned { continue; }
            c.outer_flows.push(CheckFlow { variable: vi, assigned: assigned, maybeassigned: maybeassigned });
        }
        if !first {
            let added_end = c.outer_flows.len; var previous = c.outer_exits[summary].flow;
            for old_index in previous.first..previous.first + previous.count {
                let old = c.outer_flows[old_index]; if !old.maybeassigned { continue; }
                var present = false;
                for added in start..added_end { if c.outer_flows[added].variable == old.variable { present = true; break; } }
                // Absent from this exit, so unassigned on it.
                if !present { c.outer_flows.push(CheckFlow { variable: old.variable, assigned: false, maybeassigned: true }); }
            }
        }
        if first {
            summary = c.outer_exits.len;
            c.outer_exits.push(CheckOuterExit { target: exit.target, flow: CheckSpan { first: start, count: c.outer_flows.len - start }, next: c.scopes[scope].outer_exits });
            c.scopes[scope].outer_exits = summary;
        } else { c.outer_exits[summary].flow = CheckSpan { first: start, count: c.outer_flows.len - start }; }
    }
}
fn check_replay_outer_exits(p: Program&, c: Checker&, function_node: i64) {
    let scope = p.nodes[function_node].scope; if scope < 0 { return; }
    var at = c.scopes[scope].outer_exits;
    while at >= 0 {
        let summary = c.outer_exits[at]; at = summary.next;
        var found = false; let mark = check_function_mark(c, summary.target, found);
        if !found { continue; }
        var flow = CheckSpan {}; check_flow_delta(c, mark, flow);
        c.flow_clock += 1; let tag = c.flow_clock;
        for index in flow.first..flow.first + flow.count { let vi = c.flow_work[index].variable; c.variables[vi].seen = tag; c.variables[vi].seen_at = index; }
        for added_index in summary.flow.first..summary.flow.first + summary.flow.count {
            let added = c.outer_flows[added_index]; let vi = added.variable;
            if c.variables[vi].born >= mark.stamp { continue; }
            if c.variables[vi].seen == tag {
                let index = c.variables[vi].seen_at;
                c.flow_work[index].assigned = c.flow_work[index].assigned || added.assigned;
                c.flow_work[index].maybeassigned = c.flow_work[index].maybeassigned || added.maybeassigned;
            } else {
                let v: const CheckVariable& = c.variables[vi];
                let value = CheckFlow { variable: vi, assigned: v.assigned || added.assigned, maybeassigned: v.maybeassigned || added.maybeassigned,
                    narrowed: v.narrowed, old_assigned: v.assigned, old_maybeassigned: v.maybeassigned, old_narrowed: v.narrowed };
                c.flow_work.push(value); flow.count += 1;
                c.variables[vi].seen = tag; c.variables[vi].seen_at = c.flow_work.len - 1;
            }
        }
        c.exit_work.push(CheckExit { target: summary.target, flow: flow });
        p.nodes[summary.target].flags |= F_RETURNS; p.nodes[summary.target].flags &= ~F_DIVERGES;
    }
}

fn check_push_return_root(c: Checker&, value: CheckReturnRoot) {
    let id = c.return_roots.len; c.return_roots.push(value);
    if value.function_node < 0 { return; }
    while c.return_root_lists.len <= value.function_node { c.return_root_lists.push(CheckEffectList {}); }
    let last = c.return_root_lists[value.function_node].last;
    if last < 0 { c.return_root_lists[value.function_node].first = id; } else { c.return_roots[last].next = id; }
    c.return_root_lists[value.function_node].last = id;
}
fn check_apply_call_effects(p: Program&, c: Checker&, node: i64, function_node: i64, args: CheckList&) {
    check_environment_callee(p, c, function_node);
    check_replay_outer_exits(p, c, function_node);
    let roots_end = c.return_roots.len; var next_root = -1;
    if function_node < c.return_root_lists.len { next_root = c.return_root_lists[function_node].first; }
    while next_root >= 0 && next_root < roots_end {
        let rr = c.return_roots[next_root]; next_root = rr.next;
        if rr.root < 0 { check_add_root(c, node, rr.root, rr.kind); continue; }
        let root_symbol = p.symbols[rr.root];
        if root_symbol.owner == function_node && (root_symbol.flags & S_PARAMETER) != 0 {
            let slot = root_symbol.slot;
            if slot >= 0 && slot < args.count {
                check_copy_roots(c, node, check_list_at(c, args, slot));
                if check_addressable(p, check_list_at(c, args, slot)) { check_add_root(c, node, check_place_root(p, check_list_at(c, args, slot)), rr.kind); }
            }
        } else { check_add_root(c, node, rr.root, rr.kind); }
    }
    // Effects recorded from here on belong to this call's own checking.
    let effects_end = c.effects.len; var next_effect = -1;
    if function_node < c.effect_lists.len { next_effect = c.effect_lists[function_node].first; }
    while next_effect >= 0 && next_effect < effects_end {
        let effect = c.effects[next_effect]; next_effect = effect.next;
        let root: const Symbol& = p.symbols[effect.root];
        let is_global = (root.flags & S_GLOBAL) != 0;
        if effect.kind == 7 { if is_global { check_global_use(p, c, effect.root, p.nodes[node].token); } continue; }
        if is_global && !check_global_use(p, c, effect.root, p.nodes[node].token) { continue; }
        if root.owner == function_node && (root.flags & S_PARAMETER) == 0 { continue; }
        if root.owner == function_node && (root.flags & S_PARAMETER) != 0 && root.slot >= 0 && root.slot < args.count {
            if effect.kind == 1 || effect.kind == 2 { check_mutation_views(p, c, check_list_at(c, args, root.slot), effect.kind == 2); }
            else if effect.kind != 6 { check_note_effect(p, c, check_place_root(p, check_list_at(c, args, root.slot)), effect.kind); }
        } else {
            check_note_effect(p, c, effect.root, effect.kind);
            if effect.kind >= 4 && effect.kind <= 6 {
                let vi = check_variable_index(c, effect.root);
                if vi >= 0 && effect.kind == 6 {
                    if (root.flags & S_MUTABLE) == 0 && c.variables[vi].maybeassigned { diagnose(p, p.nodes[node].token, "call may assign a let binding that may already be assigned"); }
                    check_set_assigned(c, vi, c.variables[vi].assigned, true);
                }
                if vi >= 0 && effect.kind == 4 { check_set_assigned(c, vi, true, true); }
                if vi >= 0 && effect.kind == 5 { check_set_narrowed(c, vi, -1); }
            }
            if effect.kind == 2 { check_live_views(p, c, effect.root, p.nodes[node].token); }
        }
    }
    if (p.nodes[function_node].flags & F_NONLOCAL) != 0 && c.function_node >= 0 { p.nodes[c.function_node].flags |= F_NONLOCAL; }
}

// Dispatch borrows every contributing storage branch, retaining its authority.
recursive fn check_dispatch_readonly(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 || check_bottom(p, node) { return false; }
    let n = p.nodes[node];
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 && !check_bottom(p, n.last) { check_list_push(c, values, n.last); }
        for index in 0..values.count { if check_dispatch_readonly(p, c, check_list_at(c, values, index)) { return true; } }
        return false;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_dispatch_readonly(p, c, n.last); }
    if n.kind == N_IF { return check_dispatch_readonly(p, c, n.right) || check_dispatch_readonly(p, c, n.third); }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { if check_dispatch_readonly(p, c, p.nodes[arm].right) { return true; } arm = p.nodes[arm].next; }
        return false;
    }
    return check_borrow_readonly(p, c, node);
}

recursive fn check_try_dispatch(p: Program&, c: Checker&, node: i64, expected: i64, args: CheckList&, candidates: CheckList&) -> i64 {
    let call_tok = p.nodes[node].token; let callee_node = p.nodes[node].left;
    var position = -1; var selected_arms = -1; var selected_hof = false; var selected_byref = false;
    for index in 0..args.count {
        let argument = check_list_at(c, args, index); var enum_type: i64 = p.nodes[argument].type_id; var through_ref = false;
        if enum_type >= 0 && p.types[enum_type].kind == TY_REF { through_ref = true; enum_type = p.types[enum_type].element; }
        if enum_type < 0 || p.types[enum_type].kind != TY_ENUM { continue; }
        check_layout_nominal(p, c, enum_type);
        let reference = check_type(p, TY_REF, enum_type, 0, -1, 0);
        let byref = (p.types[enum_type].flags & F_VARIABLE_MODE) != 0 &&
            (through_ref || check_size_class(p, enum_type, 0) != 0 && check_exact_borrow(p, c, argument, reference));
        let alternatives = new_node(p, N_EMPTY, call_tok); var variant = p.types[enum_type].first;
        if variant < 0 { continue; }
        var complete = true; var all_hof = false;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id; var trial_type: i64 = payload;
            if byref { var flags = 0; if check_dispatch_readonly(p, c, argument) { flags |= TF_CONST; } trial_type = check_type(p, TY_REF, payload, 0, -1, flags); }
            var trial_args = CheckList {};
            for at in 0..args.count {
                let source = check_list_at(c, args, at);
                if at == index {
                    // Rank the payload, not the enum construct's source branches.
                    let trial = new_node(p, N_EMPTY, p.nodes[source].token);
                    p.nodes[trial].type_id = trial_type as i32; p.nodes[trial].flags = F_CHECKED | (p.nodes[trial].flags & F_HAS_EXTRA);
                    p.nodes[trial].scope = p.nodes[source].scope; check_copy_roots(c, trial, source);
                    check_list_push(c, trial_args, trial);
                } else { check_list_push(c, trial_args, source); }
            }
            let choice = check_choose_call(p, c, callee_node, trial_args, candidates, true);
            if choice.symbol < 0 || choice.ambiguous { complete = false; break; }
            let chosen_node = p.symbols[choice.symbol].node;
            if chosen_node >= 0 {
                var formal = p.nodes[chosen_node].first; var fi = 0;
                while formal >= 0 && fi < index { formal = p.nodes[formal].next; fi += 1; }
                if formal >= 0 {
                    var fty: i64 = p.nodes[formal].type_id;
                    if fty >= 0 && p.types[fty].kind == TY_REF { fty = p.types[fty].element; }
                    if fty >= 0 && p.types[fty].kind == TY_ENUM && p.types[fty].declaration == p.types[enum_type].declaration {
                        complete = false; break;
                    }
                }
            }
            if variant == p.types[enum_type].first { all_hof = choice.hof; }
            else if all_hof != choice.hof { complete = false; break; }
            let arm = new_node(p, N_BINDING, p.nodes[variant].token);
            p.nodes[arm].type_id = payload; p.nodes[arm].symbol = choice.symbol as i32; p.nodes[arm].integer = p.nodes[variant].integer;
            for b in 0..choice.bindings.count {
                var bindings = choice.bindings; let value = check_binding_at(c, bindings, b);
                let binding = new_node(p, N_TYPE_ARG, p.nodes[value.parameter].token);
                p.nodes[binding].type_id = value.value as i32; p.nodes[binding].symbol = value.parameter as i32; append_child(p, arm, binding);
            }
            append_child(p, alternatives, arm); variant = p.nodes[variant].next;
        }
        if !complete { continue; }
        if position >= 0 { diagnose(p, call_tok, "case dispatch can select only one enum argument"); return -1; }
        position = index; selected_arms = p.nodes[alternatives].first; selected_hof = all_hof; selected_byref = byref;
    }
    if position < 0 { return -1; }
    var first_symbol = -1; var result = -1; var arm = selected_arms; var any_reference = false; var expected_parameters = -1; var may_return = false;
    let entry = check_flow_mark(c); let entry_reachable = c.reachable; var branches = CheckList {};
    while arm >= 0 {
        check_flow_undo(c, entry); c.reachable = entry_reachable;
        var bindings = CheckList {}; var binding = p.nodes[arm].first;
        while binding >= 0 {
            check_binding_push(c, bindings, TypeBinding { parameter: p.nodes[binding].symbol, value: p.nodes[binding].type_id });
            binding = p.nodes[binding].next;
        }
        let original = p.symbols[p.nodes[arm].symbol].node;
        let symbol = check_specialize_function(p, c, original, bindings, call_tok);
        if symbol < 0 { check_flow_undo(c, entry); check_flow_close(c, entry); c.reachable = entry_reachable; return -1; }
        let function_node = p.symbols[symbol].node; check_function(p, c, function_node);
        let fn_type = p.symbols[symbol].type_id;
        if first_symbol < 0 { first_symbol = symbol; result = p.types[fn_type].element; expected_parameters = p.types[fn_type].first; }
        else if !check_same_type(p, result, p.types[fn_type].element) { diagnose(p, call_tok, "case functions must agree on their result types"); }
        var parameter = p.types[fn_type].first; var first_parameter = expected_parameters; var index = 0;
        while parameter >= 0 && first_parameter >= 0 {
            let ty = p.nodes[parameter].type_id;
            if index == position {
                if p.types[ty].kind == TY_REF { any_reference = true; p.nodes[arm].flags |= F_REFERENCE; }
            } else if !check_same_type(p, ty, p.nodes[first_parameter].type_id) {
                diagnose(p, call_tok, "case functions must agree on non-dispatch parameter types");
            }
            parameter = p.nodes[parameter].next; first_parameter = p.nodes[first_parameter].next; index += 1;
        }
        p.nodes[arm].symbol = symbol as i32; p.nodes[arm].first = -1; p.nodes[arm].last = -1; p.nodes[arm].flags |= F_CHECKED;
        check_apply_call_effects(p, c, node, function_node, args);
        if (p.nodes[function_node].flags & F_DIVERGES) == 0 {
            may_return = true;
            var branch = CheckSpan {}; check_flow_delta(c, entry, branch);
            check_list_push(c, branches, branch.first); check_list_push(c, branches, branch.count);
        }
        arm = p.nodes[arm].next;
    }
    check_flow_undo(c, entry);
    if branches.count > 0 {
        c.flow_clock += 1; let tag = c.flow_clock; let join_start = c.flow_join.len;
        for bi in 0..branches.count / 2 {
            let branch = CheckSpan { first: check_list_at(c, branches, 2 * bi), count: check_list_at(c, branches, 2 * bi + 1) };
            check_join_delta(p, c, tag, branch, true);
        }
        check_join_finish(p, c, join_start, branches.count / 2);
    }
    check_flow_close(c, entry); c.reachable = entry_reachable;
    let dispatched = check_list_at(c, args, position); var enum_type: i64 = p.nodes[dispatched].type_id;
    if enum_type >= 0 && p.types[enum_type].kind == TY_REF { enum_type = p.types[enum_type].element; }
    if any_reference && (p.types[enum_type].flags & F_VARIABLE_MODE) == 0 { diagnose(p, call_tok, "fixed-mode enum payloads pass to cases by value"); }
    if check_size_class(p, enum_type, 0) == 2 { diagnose(p, call_tok, "case dispatch cannot bind a resizable enum payload"); }
    var parameter = expected_parameters; var index = 0; var last = -1;
    while parameter >= 0 && index < args.count {
        let argument = check_list_at(c, args, index);
        if index != position { check_value(p, c, argument, p.nodes[parameter].type_id); }
        else if selected_byref && p.types[p.nodes[argument].type_id].kind != TY_REF {
            var flags = 0; if check_dispatch_readonly(p, c, argument) { flags |= TF_CONST; }
            let reference = check_type(p, TY_REF, enum_type, 0, -1, flags); check_expect(p, c, argument, p.nodes[argument].type_id, reference);
        }
        if last < 0 { p.nodes[node].first = argument as i32; } else { p.nodes[last].next = argument as i32; }
        last = argument; parameter = p.nodes[parameter].next; index += 1;
    }
    if last >= 0 { p.nodes[last].next = -1; }
    p.nodes[node].last = last as i32; p.nodes[node].third = selected_arms as i32; p.nodes[node].aux = position as i32;
    p.nodes[node].symbol = first_symbol as i32; p.nodes[node].type_id = result as i32; p.nodes[node].flags |= F_DISPATCH;
    if any_reference { p.nodes[node].flags |= F_REFERENCE; }
    if !may_return { p.nodes[node].flags |= F_DIVERGES; c.reachable = false; }
    return result;
}

// A literal argument must fit every type its literal parameter adapts to in
// the callee; a literal parameter passed on takes those types on for its own
// callers to check (upstream VerifyLiterals, §7.7).
fn check_literal_arguments(p: Program&, c: Checker&, function_node: i64, args: CheckList&) {
    if c.literal_uses.len == 0 { return; }
    var formal = p.nodes[function_node].first; var index = 0; var arg_item = args.first;
    while formal >= 0 && arg_item >= 0 {
        let symbol = p.nodes[formal].symbol; let value = c.integer_work[arg_item].value;
        if symbol >= 0 && (p.symbols[symbol].flags & S_LITERAL) != 0 {
            let count = c.literal_uses.len;
            for use_index in 0..count {
                let entry = c.literal_uses[use_index];
                if entry.symbol != symbol { continue; }
                if check_literal_parameter(p, value) { check_note_literal_use(c, p.nodes[value].symbol, entry.type_id); continue; }
                if check_conversion(p, c, value, p.nodes[value].type_id, entry.type_id) >= 0 { continue; }
                let constant = check_constant(p, c, value, 0);
                var message: u8[>..] = []; message.append("argument "); message.format(index + 1); message.append(" of ");
                message.append(token_text(p, p.nodes[function_node].token)); message.append(": constant ");
                if constant.valid { message.format(constant.value); message.append(" "); }
                message.append("does not fit "); render_type_name(p, entry.type_id, message);
                message.append(", which parameter "); message.append(token_text(p, p.nodes[formal].token)); message.append(" takes");
                diagnose(p, p.nodes[value].token, message); break;
            }
        }
        formal = p.nodes[formal].next; arg_item = c.integer_work[arg_item].next; index += 1;
    }
}
fn check_array_member_builtin(builtin: i64) -> bool {
    return builtin == 2 || builtin == 16 || builtin == 17 || builtin >= 23;
}

recursive fn check_member_function(p: Program&, c: Checker&, token: i64, receiver: i64) -> i64 {
    var ty = receiver;
    while ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
    let tok_canon = if token >= 0 && token < p.tokens.len && p.tokens[token].kind == T_IDENT { p.tokens[token].text_start } else { 0 };
    if ty >= 0 && p.types[ty].kind == TY_STRUCT {
        check_layout_nominal(p, c, ty); var field = p.types[ty].first;
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 {
                let ft = p.nodes[field].token;
                let eq = if tok_canon > 0 { ft >= 0 && p.tokens[ft].text_start == tok_canon && p.tokens[ft].kind == T_IDENT } else { same_name(p, ft, token) };
                if eq { diagnose(p, token, "a field is not callable"); return -2; }
            }
            field = p.nodes[field].next;
        }
    }
    // Member syntax passes variables. Type parameters hide every function
    // set; local functions then precede the receiver and caller namespaces.
    let hash = token_ident_key(p, token); var scope = c.scope; var local = -1;
    while scope > 0 && c.scopes[scope].namespace_node < 0 {
        let sc: const CheckScope& = c.scopes[scope];
        if sc.has_fn_or_type {
            let parameter = check_lookup_scope_hashed(p, c, token, scope, hash, S_TYPE);
            if parameter >= 0 && p.nodes[p.symbols[parameter].node].kind == N_TYPE_PARAM {
                diagnose(p, token, "a type parameter cannot be called as a member"); return -2;
            }
            if local < 0 { local = check_lookup_scope_hashed(p, c, token, scope, hash, S_FUNCTION | S_BUILTIN); }
        }
        scope = sc.parent;
    }
    if local >= 0 { return local; }
    if ty >= 0 && p.types[ty].kind == TY_STRUCT && p.types[ty].pool >= 0 { ty = p.types[ty].pool; }
    if ty >= 0 && (p.types[ty].kind == TY_STRUCT || p.types[ty].kind == TY_ENUM) {
        var nominal_scope: i64 = p.nodes[p.types[ty].declaration].scope;
        while nominal_scope > 0 && c.scopes[nominal_scope].namespace_node < 0 { nominal_scope = c.scopes[nominal_scope].parent; }
        if nominal_scope > 0 {
            let nominal = check_lookup_scope_hashed(p, c, token, nominal_scope, hash, S_FUNCTION | S_BUILTIN);
            if nominal >= 0 { return nominal; }
        }
    }
    return check_lookup_hashed(p, c, token, scope, hash, S_FUNCTION);
}

// An untyped block parameter receives the construct's copied value. A
// non-fixed lvalue binds it by reference instead (check_argument_inference),
// as reference arguments and explicitly typed reference parameters do.
recursive fn check_funval_copy(p: Program&, c: Checker&, node: i64, expected: i64) {
    if node < 0 || check_bottom(p, node) || expected < 0 || p.types[expected].kind == TY_REF || check_size_class(p, expected, 0) == 0 { return; }
    let n = p.nodes[node];
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 && !check_bottom(p, n.last) { check_list_push(c, values, n.last); }
        for index in 0..values.count { check_funval_copy(p, c, check_list_at(c, values, index), expected); }
        return;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_funval_copy(p, c, n.last, expected); return; }
    if n.kind == N_IF { check_funval_copy(p, c, n.right, expected); check_funval_copy(p, c, n.third, expected); return; }
    if n.kind == N_MATCH { var arm = n.first; while arm >= 0 { check_funval_copy(p, c, p.nodes[arm].right, expected); arm = p.nodes[arm].next; } return; }
    var source: i64 = n.type_id;
    if source >= 0 && p.types[source].kind == TY_REF && (p.types[source].flags & TF_OPTIONAL) == 0 { source = p.types[source].element; }
    // Within the returned value, a branch may name the function's own local,
    // which the return moves (upstream accepts it there, as for a call's own
    // block argument).
    if source >= 0 && check_size_class(p, source, 0) > 0 && (check_addressable(p, node) || n.type_id >= 0 && p.types[n.type_id].kind == TY_REF) &&
       !(c.returning && check_own_local(p, c, node)) {
        diagnose(p, n.token, "non-fixed storage requires explicit copy when passed or stored by value");
    }
}

// A `deprecated` function (§7.15). Repeats the declaration's string when present.
fn check_warn_deprecated_fn(p: Program&, at_tok: i64, fn_node: i64) {
    if fn_node < 0 || (p.nodes[fn_node].flags & F_DEPRECATED) == 0 { return; }
    if at_tok < 0 || library_token(p, at_tok) { return; }
    var orig = fn_node;
    while node_origin(p, orig) >= 0 { orig = node_origin(p, orig); }
    let ntok = p.nodes[orig].token;
    if ntok < 0 || ntok >= p.tokens.len { return; }
    var msg: u8[>..] = [];
    msg.append(token_text(p, ntok));
    msg.append(" is deprecated");
    let src = p.tokens[ntok].source;
    var t = ntok - 1;
    while t >= 0 && p.tokens[t].source == src {
        let tk = p.tokens[t].kind;
        if tk == T_SEMI || tk == T_LCURLY || tk == T_RCURLY || tk == T_RPAREN || tk == T_COMMA || tk == T_EOF { break; }
        if tk == T_IDENT && token_is(p, t, "deprecated") {
            if t + 1 < p.tokens.len && p.tokens[t + 1].kind == T_STRLIT && p.tokens[t + 1].source == src {
                let st = p.tokens[t + 1];
                if st.text_len > 0 {
                    msg.append(": ");
                    msg.append(p.text[st.text_start..st.text_start + st.text_len]);
                }
            }
            break;
        }
        t -= 1;
    }
    warn(p, at_tok, msg);
}

fn check_in_generic(p: Program&, c: Checker&) -> bool {
    var cur = c.function_node;
    var depth = 0;
    while cur >= 0 && depth < 32 {
        var decl = cur;
        while node_origin(p, decl) >= 0 { decl = node_origin(p, decl); }
        if (p.nodes[decl].flags & F_GENERIC) != 0 || p.nodes[decl].third >= 0 { return true; }
        let sym = p.nodes[decl].symbol;
        if sym < 0 || sym >= p.symbols.len { break; }
        cur = p.symbols[sym].owner;
        depth += 1;
    }
    return false;
}

// An ordering comparison of an integer with a constant that the integer's
// type alone decides (upstream TypeCheck::DecidedComparison).
fn check_decided_comparison(p: Program&, c: Checker&, tok: i64, op: i64, left: i64, right: i64, orig_lt: i64, orig_rt: i64) {
    if op != T_LT && op != T_LTEQ && op != T_GT && op != T_GTEQ { return; }
    if tok < 0 || library_token(p, tok) || check_in_generic(p, c) { return; }
    let lv = check_constant(p, c, left, 0);
    let rv = check_constant(p, c, right, 0);
    let lk = lv.valid && check_integer(lv.type_id) && !(lv.type_id == TYPE_U64 && lv.value < 0);
    let rk = rv.valid && check_integer(rv.type_id) && !(rv.type_id == TYPE_U64 && rv.value < 0);
    if lk == rk { return; }
    var cmp_op = op;
    var xt = orig_lt;
    var k = rv.value;
    if lk {
        if op == T_LT { cmp_op = T_GT; }
        else if op == T_GT { cmp_op = T_LT; }
        else if op == T_LTEQ { cmp_op = T_GTEQ; }
        else { cmp_op = T_LTEQ; }
        xt = orig_rt;
        k = lv.value;
    }
    let base = check_numeric_value_type(p, xt);
    if !check_integer(base) { return; }
    var lo: i64 = 0; var hi: i64 = 0; var hiknown = true;
    var tname: const u8[:] = ""; var rtext: const u8[:] = "";
    if base == TYPE_I8 { lo = -128; hi = 127; tname = "i8"; rtext = "-128 to 127"; }
    else if base == TYPE_I16 { lo = -32768; hi = 32767; tname = "i16"; rtext = "-32768 to 32767"; }
    else if base == TYPE_I32 { lo = -2147483648; hi = 2147483647; tname = "i32"; rtext = "-2147483648 to 2147483647"; }
    else if base == TYPE_I64 { lo = -9223372036854775807 - 1; hi = 9223372036854775807; tname = "i64"; rtext = "-9223372036854775808 to 9223372036854775807"; }
    else if base == TYPE_U8 { lo = 0; hi = 255; tname = "u8"; rtext = "0 to 255"; }
    else if base == TYPE_U16 { lo = 0; hi = 65535; tname = "u16"; rtext = "0 to 65535"; }
    else if base == TYPE_U32 { lo = 0; hi = 4294967295; tname = "u32"; rtext = "0 to 4294967295"; }
    else if base == TYPE_U64 { lo = 0; hiknown = false; tname = "u64"; rtext = "0 or more"; }
    else { return; }
    var r: i64 = -1;
    if cmp_op == T_LT { if lo >= k { r = 0; } else if hiknown && hi < k { r = 1; } }
    else if cmp_op == T_LTEQ { if lo > k { r = 0; } else if hiknown && hi <= k { r = 1; } }
    else if cmp_op == T_GT { if lo > k { r = 1; } else if hiknown && hi <= k { r = 0; } }
    else if cmp_op == T_GTEQ { if lo >= k { r = 1; } else if hiknown && hi < k { r = 0; } }
    if r < 0 { return; }
    var msg: u8[>..] = [];
    msg.append("comparison is always ");
    if r == 1 { msg.append("true"); } else { msg.append("false"); }
    msg.append(": ");
    msg.append(tname);
    msg.append(" values are ");
    msg.append(rtext);
    warn(p, tok, msg);
}

recursive fn check_call(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_tok = p.nodes[node].token; let n_flags = p.nodes[node].flags;
    let n_sym = p.nodes[node].symbol; let n_third = p.nodes[node].third;
    var n_first = p.nodes[node].first; var callee_node: i64 = p.nodes[node].left;
    var member = false; var member_symbol = -1; var builtin = -2;
    if p.nodes[callee_node].kind == N_MEMBER {
        let orig_tok = p.nodes[callee_node].token;
        if p.nodes[callee_node].aux >= 0 { diagnose(p, orig_tok, "const for field accessor is not callable"); return -1; }
        let orig_scope = p.nodes[callee_node].scope; let orig_first = p.nodes[callee_node].first;
        member = true;
        let receiver = p.nodes[callee_node].left;
        var ty = check_single_expression(p, c, receiver);
        while ty >= 0 && p.types[ty].kind == TY_REF { ty = p.types[ty].element; }
        var is_array_builtin = false;
        if ty >= 0 && (p.types[ty].kind == TY_ARRAY || p.types[ty].kind == TY_SLICE) {
            builtin = check_builtin_kind(p, orig_tok);
            is_array_builtin = check_array_member_builtin(builtin);
        }
        if !is_array_builtin {
            member_symbol = check_member_function(p, c, orig_tok, ty);
            if member_symbol == -2 { return -1; }
        }
        let name = new_node(p, N_NAME, orig_tok);
        p.nodes[name].scope = orig_scope; p.nodes[name].aux = 1; p.nodes[name].first = orig_first;
        p.nodes[receiver].next = n_first;
        p.nodes[node].first = receiver; p.nodes[node].left = name as i32;
        n_first = receiver; callee_node = name;
    }
    let callee_kind = p.nodes[callee_node].kind; let callee_tok = p.nodes[callee_node].token;
    if callee_kind == N_NAME { check_parameter_default_name(p, c, callee_node, member); }
    if node_expansion_binding(p, callee_node) == -2 { diagnose(p, callee_tok, "const for binding is not a callable function"); return -1; }
    if callee_kind == N_FUNCTION_VALUE { check_expression(p, c, callee_node, -1); }
    if callee_kind != N_NAME && callee_kind != N_FUNCTION_VALUE {
        diagnose(p, n_tok, "call target must name a function or function value"); return -1;
    }
    if (n_flags & F_SYNTHETIC) != 0 && n_sym >= 0 && (p.symbols[n_sym].flags & S_BUILTIN) != 0 { return check_builtin(p, c, node, p.symbols[n_sym].index); }
    if (n_flags & F_FORMAT_RAW) != 0 {
        if builtin == -2 { builtin = check_builtin_kind(p, callee_tok); }
        if builtin >= 0 && builtin <= 2 { return check_builtin(p, c, node, builtin); }
    }
    if member && builtin >= 0 && check_array_member_builtin(builtin) && n_first >= 0 {
        var receiver = check_single_expression(p, c, n_first);
        let optional = receiver >= 0 && p.types[receiver].kind == TY_REF && (p.types[receiver].flags & TF_OPTIONAL) != 0;
        while receiver >= 0 && p.types[receiver].kind == TY_REF { receiver = p.types[receiver].element; }
        if receiver >= 0 && (p.types[receiver].kind == TY_ARRAY || p.types[receiver].kind == TY_SLICE) {
            if optional { diagnose(p, callee_tok, "optional receiver must be narrowed before a builtin member call"); return -1; }
            return check_builtin(p, c, node, builtin);
        }
    }
    var args = CheckList {}; var argument = n_first;
    while argument >= 0 {
        check_single_expression(p, c, argument); check_list_push(c, args, argument); argument = p.nodes[argument].next;
    }
    if n_third >= 0 {
        check_expression(p, c, n_third, -1); check_list_push(c, args, n_third);
    }
    var first = -1; var bound_function = false; var via_value = false;
    if (n_flags & F_SYNTHETIC) != 0 && n_sym >= 0 { first = n_sym; bound_function = true; }
    else if member { first = member_symbol; }
    else if callee_kind == N_NAME { first = check_lookup_name(p, c, callee_node, S_FUNCTION); }
    else { first = p.nodes[callee_node].symbol; }
    if first >= 0 && (p.symbols[first].flags & S_FUNCTION) == 0 {
        let ty = p.symbols[first].type_id;
        if ty >= 0 && p.types[ty].kind == TY_FN && p.types[ty].declaration >= 0 {
            let target = p.types[ty].declaration;
            if p.nodes[target].kind == N_FUNCTION || p.nodes[target].kind == N_FUNCTION_VALUE {
                check_implicit_function_parameter(p, c, target, args.count);
                first = p.nodes[target].symbol; bound_function = p.nodes[target].kind == N_FUNCTION_VALUE || node_origin(p, target) >= 0;
                via_value = true;
            }
            else { diagnose(p, n_tok, "function parameter has no bound function value"); return -1; }
        } else if (p.symbols[first].flags & S_GLOBAL) == 0 {
            diagnose(p, n_tok, "local value hides this function name and cannot be called"); return -1;
        } else { first = -1; }
    }
    var candidates = CheckList {};
    var current = first;
    while current >= 0 {
        let s: const Symbol& = p.symbols[current];
        if (s.flags & S_FUNCTION) != 0 && (s.flags & S_BUILTIN) == 0 && s.node >= 0 &&
           (bound_function || node_origin(p, s.node) < 0) { check_list_push(c, candidates, current); }
        if bound_function { break; }
        current = s.next;
    }
    let choice = check_choose_call(p, c, callee_node, args, candidates, false);
    var best = choice.symbol; var best_bindings = choice.bindings; let ambiguous = choice.ambiguous;
    if best < 0 || choice.converting {
        let dispatched = check_try_dispatch(p, c, node, expected, args, candidates);
        if dispatched >= 0 || (p.nodes[node].flags & F_DISPATCH) != 0 { return dispatched; }
        let callee_aux = p.nodes[callee_node].aux; let callee_int = p.nodes[callee_node].integer;
        if builtin == -2 { builtin = check_builtin_kind(p, callee_tok); }
        if builtin >= 0 && (!member || first < 0) && (callee_aux <= 1 || callee_int >= 0 && p.tokens[callee_int].kind == T_COLONCOLON) {
            if member && (builtin == 21 || builtin == 22) { diagnose(p, callee_tok, "a property is not callable"); return -1; }
            return check_builtin(p, c, node, builtin);
        }
        if best < 0 { diag_call_mismatch(p, c, n_tok, callee_node, args, candidates, false); return -1; }
    }
    if ambiguous { diag_call_mismatch(p, c, n_tok, callee_node, args, candidates, true); return -1; }
    let contextual = check_context_float_choice(p, c, node, callee_node, args, candidates, choice, expected);
    best = contextual.symbol; best_bindings = contextual.bindings;
    let original = p.symbols[best].node;
    if (member || callee_kind == N_NAME && !via_value) && (n_flags & F_SYNTHETIC) == 0 {
        check_warn_deprecated_fn(p, n_tok, original);
    }
    // A block call produces its own temporary value. Only numeric literal
    // widths adapt here; a destination never turns its slice or owner tail
    // into a reference, nor supplies an empty array's element type.
    if p.nodes[original].kind == N_FUNCTION_VALUE && p.nodes[original].left < 0 && check_numeric(expected) {
        check_bind_generic(p, c, original, expected, best_bindings);
    }
    best = check_specialize_function(p, c, original, best_bindings, n_tok);
    if best < 0 { return -1; }
    let function_node = p.symbols[best].node;
    p.nodes[node].symbol = best as i32; p.nodes[callee_node].symbol = best as i32;
    let lib_inst = (p.nodes[function_node].flags & (F_CHECKED | F_GENERIC)) == 0 && library_node(p, function_node);
    if lib_inst { push_instantiation(p, function_node, n_tok); }
    check_function(p, c, function_node);
    if lib_inst { pop_instantiation(p); }
    // Keep the linked argument list appendable when inserting defaults.
    if contextual.written < args.count {
        var written = CheckList {};
        for ordinal in 0..contextual.written { check_list_push(c, written, check_list_at(c, args, ordinal)); }
        args = written;
    }
    var formal = p.nodes[function_node].first; var index = 0; var last = -1; var arg_item = args.first;
    while formal >= 0 {
        var value = -1;
        if arg_item >= 0 { value = c.integer_work[arg_item].value; arg_item = c.integer_work[arg_item].next; }
        else if p.nodes[formal].right >= 0 {
            value = check_parameter_default(p, c, function_node, formal, n_tok);
            if value >= 0 {
                if last < 0 { p.nodes[node].first = value as i32; } else { p.nodes[last].next = value as i32; }
                check_list_push(c, args, value);
            }
        }
        if value >= 0 {
            let saved_render_reference = c.render_reference;
            c.render_reference = (p.nodes[function_node].flags & F_FORMAT_RAW) != 0;
            if p.nodes[original].kind == N_FUNCTION_VALUE && p.nodes[formal].left < 0 { check_funval_copy(p, c, value, p.nodes[formal].type_id); }
            check_value(p, c, value, p.nodes[formal].type_id);
            // A named function's argument is never the returned value, so a
            // return does not move a local into it (§4.1); upstream keeps that
            // move for a block's argument within the returned expression, and
            // for what the argument itself constructs.
            let returning = c.returning;
            if p.nodes[original].kind != N_FUNCTION_VALUE { c.returning = false; }
            check_slot_value(p, c, value, p.nodes[formal].type_id);
            c.returning = returning; c.render_reference = saved_render_reference;
            if value == n_third {
                if last < 0 { p.nodes[node].first = value as i32; } else { p.nodes[last].next = value as i32; }
                p.nodes[node].third = -1;
            }
            last = value;
        }
        formal = p.nodes[formal].next; index += 1;
    }
    if contextual.hof {
        if last >= 0 { p.nodes[last].next = -1; } else { p.nodes[node].first = -1; }
        p.nodes[node].third = -1;
    }
    p.nodes[node].last = last as i32;
    check_literal_arguments(p, c, function_node, args);
    let type_id = p.symbols[best].type_id;
    let result = p.types[type_id].element;
    check_apply_call_effects(p, c, node, function_node, args);
    if (p.nodes[function_node].flags & F_DIVERGES) != 0 { p.nodes[node].flags |= F_DIVERGES; c.reachable = false; }
    return result;
}

// Flow facts (definite assignment and optional narrowing) change through
// check_flow_set, which logs a variable's previous state when it was declared
// before the innermost open mark. A construct opens a mark where its branches
// start. Undoing to the mark pops the log; a delta lists each variable
// changed since the mark with its state then and now. Variables declared
// after a mark are local to its construct, which neither undoes nor reports
// them, so the log and the deltas follow live nesting, not program size.
fn check_flow_set(c: Checker&, vi: i64, assigned: bool, maybeassigned: bool, narrowed: i64) {
    let v: const CheckVariable& = c.variables[vi];
    if v.assigned == assigned && v.maybeassigned == maybeassigned && v.narrowed == narrowed { return; }
    if v.born < c.flow_stamp {
        c.flow_trail.push(CheckFlowUndo { variable: vi, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed });
    }
    if narrowed >= 0 && v.narrowed < 0 { check_narrowed_add(c, vi); }
    c.variables[vi].assigned = assigned; c.variables[vi].maybeassigned = maybeassigned; c.variables[vi].narrowed = narrowed;
}
fn check_set_assigned(c: Checker&, vi: i64, assigned: bool, maybeassigned: bool) {
    check_flow_set(c, vi, assigned, maybeassigned, c.variables[vi].narrowed);
}
fn check_set_narrowed(c: Checker&, vi: i64, narrowed: i64) {
    check_flow_set(c, vi, c.variables[vi].assigned, c.variables[vi].maybeassigned, narrowed);
}
fn check_flow_mark(c: Checker&) -> CheckFlowMark {
    c.flow_clock += 1;
    let mark = CheckFlowMark { trail: c.flow_trail.len, stamp: c.flow_clock, outer: c.flow_stamp,
                               work: c.flow_work.len, exits: c.exit_work.len, narrowed: c.narrowed_count };
    c.flow_stamp = mark.stamp; return mark;
}
fn check_flow_undo(c: Checker&, mark: CheckFlowMark&) {
    while c.flow_trail.len > mark.trail {
        let entry = c.flow_trail.pop(); let vi = entry.variable;
        c.variables[vi].assigned = entry.assigned; c.variables[vi].maybeassigned = entry.maybeassigned;
        c.variables[vi].narrowed = entry.narrowed;
        if entry.narrowed >= 0 { check_narrowed_add(c, vi); }
    }
}
// Appends each variable declared before the mark and changed since, with its
// state at the mark (its first log entry since) and now.
fn check_flow_delta(c: Checker&, mark: CheckFlowMark&, out: CheckSpan&) {
    c.flow_clock += 1; let tag = c.flow_clock;
    out.first = c.flow_work.len; out.count = 0;
    for index in mark.trail..c.flow_trail.len {
        let entry = c.flow_trail[index]; let vi = entry.variable;
        if c.variables[vi].born >= mark.stamp || c.variables[vi].seen == tag { continue; }
        c.variables[vi].seen = tag;
        let v: const CheckVariable& = c.variables[vi];
        let flow = CheckFlow { variable: vi, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed,
                               old_assigned: entry.assigned, old_maybeassigned: entry.maybeassigned, old_narrowed: entry.narrowed };
        c.flow_work.push(flow); out.count += 1;
    }
}
// Closes the innermost mark: drops deltas no pending exit holds, then keeps
// only the first log entry of each variable the enclosing mark still needs.
fn check_flow_close(c: Checker&, mark: CheckFlowMark&) {
    var write = mark.work;
    for index in mark.exits..c.exit_work.len {
        let flow = c.exit_work[index].flow;
        if flow.first < mark.work { continue; }
        for at in 0..flow.count { c.flow_work[write + at] = c.flow_work[flow.first + at]; }
        c.exit_work[index].flow.first = write; write += flow.count;
    }
    if c.flow_work.len > write { let extra = c.flow_work.len - write; c.flow_work.pop_n(extra); }
    c.flow_stamp = mark.outer;
    c.flow_clock += 1; let tag = c.flow_clock; var kept = mark.trail;
    for index in mark.trail..c.flow_trail.len {
        let entry = c.flow_trail[index]; let vi = entry.variable;
        if c.variables[vi].born >= c.flow_stamp || c.variables[vi].seen == tag { continue; }
        c.variables[vi].seen = tag; c.flow_trail[kept] = entry; kept += 1;
    }
    if c.flow_trail.len > kept { let extra = c.flow_trail.len - kept; c.flow_trail.pop_n(extra); }
    // Narrowed variables declared inside the construct are out of scope.
    var narrowed = mark.narrowed;
    for index in mark.narrowed..c.narrowed_count {
        let vi = c.narrowed_variables[index];
        if c.variables[vi].narrowed < 0 || c.variables[vi].born >= mark.stamp { continue; }
        c.narrowed_variables[narrowed] = vi; narrowed += 1;
    }
    c.narrowed_count = narrowed;
}
// Removes the exits a finished construct consumed.
fn check_exits_consume(c: Checker&, start: i64, target: i64) {
    var write = start;
    for index in start..c.exit_work.len {
        let exit = c.exit_work[index];
        if exit.target == target { continue; }
        c.exit_work[write] = exit; write += 1;
    }
    if c.exit_work.len > write { let extra = c.exit_work.len - write; c.exit_work.pop_n(extra); }
}
fn check_flow_merge(p: Program&, c: Checker&, vi: i64, left: CheckFlowUndo, right: CheckFlowUndo, left_reachable: bool, right_reachable: bool) {
    if !left_reachable { check_flow_set(c, vi, right.assigned, right.maybeassigned, right.narrowed); return; }
    if !right_reachable { check_flow_set(c, vi, left.assigned, left.maybeassigned, left.narrowed); return; }
    var narrowed = -1; if check_same_type(p, left.narrowed, right.narrowed) { narrowed = left.narrowed; }
    check_flow_set(c, vi, left.assigned && right.assigned, left.maybeassigned || right.maybeassigned, narrowed);
}
// Joins two deltas since one mark; the current state is the right one.
fn check_flow_join(p: Program&, c: Checker&, left: CheckSpan&, right: CheckSpan&, left_reachable: bool, right_reachable: bool) {
    c.flow_clock += 1; let in_left = c.flow_clock; c.flow_clock += 1; let paired = c.flow_clock;
    for index in left.first..left.first + left.count {
        let vi = c.flow_work[index].variable; c.variables[vi].seen = in_left; c.variables[vi].seen_at = index;
    }
    for index in right.first..right.first + right.count {
        let r = c.flow_work[index]; let vi = r.variable;
        var l = CheckFlowUndo { variable: vi, assigned: r.old_assigned, maybeassigned: r.old_maybeassigned, narrowed: r.old_narrowed };
        if c.variables[vi].seen == in_left {
            let f = c.flow_work[c.variables[vi].seen_at];
            l = CheckFlowUndo { variable: vi, assigned: f.assigned, maybeassigned: f.maybeassigned, narrowed: f.narrowed };
            c.variables[vi].seen = paired;
        }
        let now = CheckFlowUndo { variable: vi, assigned: r.assigned, maybeassigned: r.maybeassigned, narrowed: r.narrowed };
        check_flow_merge(p, c, vi, l, now, left_reachable, right_reachable);
    }
    for index in left.first..left.first + left.count {
        let f = c.flow_work[index]; let vi = f.variable;
        if c.variables[vi].seen != in_left { continue; }
        let l = CheckFlowUndo { variable: vi, assigned: f.assigned, maybeassigned: f.maybeassigned, narrowed: f.narrowed };
        let base = CheckFlowUndo { variable: vi, assigned: f.old_assigned, maybeassigned: f.old_maybeassigned, narrowed: f.old_narrowed };
        check_flow_merge(p, c, vi, l, base, left_reachable, right_reachable);
    }
}
fn check_join_value(p: Program&, c: Checker&, index: i64, assigned: bool, maybeassigned: bool, narrowed: i64) {
    if c.flow_join[index].empty {
        c.flow_join[index].assigned = assigned; c.flow_join[index].maybeassigned = maybeassigned;
        c.flow_join[index].narrowed = narrowed; c.flow_join[index].empty = false; return;
    }
    c.flow_join[index].assigned = c.flow_join[index].assigned && assigned;
    c.flow_join[index].maybeassigned = c.flow_join[index].maybeassigned || maybeassigned;
    if !check_same_type(p, c.flow_join[index].narrowed, narrowed) { c.flow_join[index].narrowed = -1; }
}
// Adds one state, a delta since the join's mark, to the meet started at
// tag; contribute false only registers its variables.
fn check_join_delta(p: Program&, c: Checker&, tag: i64, span: CheckSpan, contribute: bool) {
    for index in span.first..span.first + span.count {
        let d = c.flow_work[index]; let vi = d.variable; var at = c.variables[vi].seen_at;
        if c.variables[vi].seen != tag {
            c.variables[vi].seen = tag; at = c.flow_join.len; c.variables[vi].seen_at = at;
            c.flow_join.push(CheckFlowJoin { variable: vi, base_assigned: d.old_assigned, base_maybeassigned: d.old_maybeassigned, base_narrowed: d.old_narrowed });
        }
        if contribute { c.flow_join[at].count += 1; check_join_value(p, c, at, d.assigned, d.maybeassigned, d.narrowed); }
    }
}
// Sets each joined variable to its meet; a state that left a variable out
// contributes the variable's state at the mark.
fn check_join_finish(p: Program&, c: Checker&, start: i64, contributors: i64) {
    for index in start..c.flow_join.len {
        if c.flow_join[index].count < contributors {
            let join = c.flow_join[index];
            check_join_value(p, c, index, join.base_assigned, join.base_maybeassigned, join.base_narrowed);
        }
        let value = c.flow_join[index];
        check_flow_set(c, value.variable, value.assigned, value.maybeassigned, value.narrowed);
    }
    if c.flow_join.len > start { let extra = c.flow_join.len - start; c.flow_join.pop_n(extra); }
}
// Meets the fallthrough's current state with the exits to target recorded
// since start, all deltas since mark.
fn check_join_control_exits(p: Program&, c: Checker&, target: i64, start: i64, fallthrough: bool, mark: CheckFlowMark&) -> bool {
    var exits = 0;
    for index in start..c.exit_work.len { let exit = c.exit_work[index]; if exit.target == target && !exit.backedge { exits += 1; } }
    if exits == 0 { return fallthrough; }
    c.flow_clock += 1; let tag = c.flow_clock; let join_start = c.flow_join.len;
    var current = CheckSpan {}; check_flow_delta(c, mark, current);
    check_join_delta(p, c, tag, current, fallthrough);
    for index in start..c.exit_work.len {
        let exit = c.exit_work[index]; if exit.target != target || exit.backedge { continue; }
        check_join_delta(p, c, tag, exit.flow, true);
    }
    var contributors = exits; if fallthrough { contributors += 1; }
    check_join_finish(p, c, join_start, contributors);
    if current.count > 0 { let extra = current.count; c.flow_work.pop_n(extra); }
    return true;
}
// The mark of an active function, the target of an exit from inside it.
fn check_function_mark(c: Checker&, function_node: i64, found: bool&) -> CheckFlowMark {
    var index = c.checking_count;
    while index > 0 { index -= 1; if c.checking[index].function_node == function_node { found = true; return c.checking[index].mark; } }
    found = false; return CheckFlowMark {};
}
// Records an exit to target, an active function or loop whose mark is given.
fn check_flow_exit(c: Checker&, target: i64, mark: CheckFlowMark&, backedge: bool = false) {
    var flow = CheckSpan {}; check_flow_delta(c, mark, flow);
    c.exit_work.push(CheckExit { target: target, flow: flow, backedge: backedge });
}
recursive fn check_branch_readonly(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 { return false; }
    let n_kind = p.nodes[node].kind; let n_flags = p.nodes[node].flags;
    let n_last = p.nodes[node].last; let n_right = p.nodes[node].right;
    let n_third = p.nodes[node].third; let n_first = p.nodes[node].first;
    if n_kind == N_LOOP || n_kind == N_BLOCK && (n_flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values, true);
        if n_kind == N_BLOCK && (n_flags & F_TAIL) != 0 && (p.nodes[n_last].flags & F_DIVERGES) == 0 { check_list_push(c, values, n_last); }
        for index in 0..values.count { if check_branch_readonly(p, c, check_list_at(c, values, index)) { return true; } }
        return false;
    }
    if (n_flags & F_DIVERGES) != 0 { return false; }
    if n_kind == N_BLOCK && (n_flags & F_TAIL) != 0 { return check_branch_readonly(p, c, n_last); }
    if n_kind == N_IF { return check_branch_readonly(p, c, n_right) || check_branch_readonly(p, c, n_third); }
    if n_kind == N_MATCH {
        var arm = n_first;
        while arm >= 0 { if check_branch_readonly(p, c, p.nodes[arm].right) { return true; } arm = p.nodes[arm].next; }
        return false;
    }
    return check_readonly(p, c, node);
}
fn check_join_type(p: Program&, c: Checker&, left_node: i64, left: i64, right_node: i64, right: i64, token: i64, adapt: bool = true, owner: i64 = -1) -> i64 {
    if left < 0 { return right; }
    if right < 0 { return left; }
    if left == right && left <= TYPE_F64 { return left; }
    var left_value = left; var right_value = right;
    if p.types[left_value].kind == TY_REF && (p.types[left_value].flags & TF_OPTIONAL) == 0 { left_value = p.types[left_value].element; }
    if p.types[right_value].kind == TY_REF && (p.types[right_value].flags & TF_OPTIONAL) == 0 { right_value = p.types[right_value].element; }
    let a_kind = p.types[left_value].kind; let b_kind = p.types[right_value].kind;
    let a_idx = p.types[left_value].index_type; let b_idx = p.types[right_value].index_type;
    if a_kind == TY_INT && b_kind == TY_INT && (a_idx >= 0 || b_idx >= 0) {
        var common = -1;
        if a_idx >= 0 && b_idx >= 0 && p.types[left_value].pool == p.types[right_value].pool {
            var widest = left_value; if p.types[right_value].count > p.types[left_value].count { widest = right_value; }
            var joined = p.types[widest]; joined.flags |= (p.types[left_value].flags | p.types[right_value].flags) & F_BOUND_TYPE;
            common = intern_type(p, joined);
        } else {
            let l = check_numeric_value_type(p, left_value); let r = check_numeric_value_type(p, right_value);
            if left_node >= 0 && check_conversion(p, c, left_node, left, r) >= 0 { common = r; }
            else if right_node >= 0 && check_conversion(p, c, right_node, right, l) >= 0 { common = l; }
            else {
                var msg: u8[>..] = []; msg.append("control-flow branches produce incompatible integer types: `");
                diag_append_type(p, left, msg); msg.append("` vs `"); diag_append_type(p, right, msg); msg.push('`');
                diagnose(p, token, msg); return -1;
            }
        }
        if adapt && left_node >= 0 { check_expect(p, c, left_node, left, common); }
        if adapt && right_node >= 0 { check_expect(p, c, right_node, right, common); }
        return common;
    }
    // A join of two distinct array types is provisional until a branch
    // contributes a slice or the destination is explicitly a slice.
    let left_pending = left_node >= 0 && (p.nodes[left_node].flags & F_ARRAY_JOIN) != 0 ||
        owner >= 0 && a_kind == TY_SLICE && (p.nodes[owner].flags & F_ARRAY_JOIN) != 0;
    let right_pending = right_node >= 0 && (p.nodes[right_node].flags & F_ARRAY_JOIN) != 0;
    if (a_kind == TY_SLICE || b_kind == TY_SLICE || owner >= 0 && !check_same_type(p, left_value, right_value)) &&
       (a_kind == TY_ARRAY || a_kind == TY_SLICE) && (b_kind == TY_ARRAY || b_kind == TY_SLICE) &&
       check_same_type(p, p.types[left_value].element, p.types[right_value].element) {
        var flags = (p.types[left_value].flags | p.types[right_value].flags) & TF_CONST;
        if check_branch_readonly(p, c, left_node) || check_branch_readonly(p, c, right_node) { flags |= TF_CONST; }
        let view = check_type(p, TY_SLICE, p.types[left_value].element, -1, -1, flags);
        if (left_node < 0 || check_conversion(p, c, left_node, left, view) >= 0) && (right_node < 0 || check_conversion(p, c, right_node, right, view) >= 0) {
            let pending = (a_kind == TY_ARRAY || left_pending) && (b_kind == TY_ARRAY || right_pending);
            if owner >= 0 {
                if pending { p.nodes[owner].flags |= F_ARRAY_JOIN; }
                else { p.nodes[owner].flags &= ~F_ARRAY_JOIN; }
            }
            if adapt && !pending && left_node >= 0 { check_expect(p, c, left_node, left, view); }
            if adapt && !pending && right_node >= 0 { check_expect(p, c, right_node, right, view); }
            return view;
        }
    }
    if check_same_type(p, left, right) { return left; }
    if p.types[left].kind == TY_ARRAY && p.types[right].kind == TY_ARRAY && (p.types[left].element < 0) != (p.types[right].element < 0) {
        diagnose(p, token, "an empty array branch cannot infer its element type from another branch"); return -1;
    }
    if right_node >= 0 && (check_join_literal(p, c, right_node) || check_literal_parameter(p, right_node)) && !check_join_literal(p, c, left_node) && !check_literal_parameter(p, left_node) && check_conversion(p, c, right_node, right, left) >= 0 {
        if adapt { check_expect(p, c, right_node, right, left); } return left;
    }
    if left_node >= 0 && check_conversion(p, c, left_node, left, right) >= 0 {
        if adapt { check_expect(p, c, left_node, left, right); } return right;
    }
    if right_node >= 0 && check_conversion(p, c, right_node, right, left) >= 0 {
        if adapt { check_expect(p, c, right_node, right, left); } return left;
    }
    var msg: u8[>..] = []; msg.append("control-flow branches produce incompatible types: `");
    diag_append_type(p, left, msg); msg.append("` vs `"); diag_append_type(p, right, msg); msg.push('`');
    diagnose(p, token, msg); return -1;
}
recursive fn check_predeclare(p: Program&, c: Checker&, first: i64) {
    var node = first;
    while node >= 0 {
        let n = p.nodes[node];
        if n.kind == N_NAMESPACE && (n.flags & F_REFERENCE) == 0 {
            let previous = check_namespace_in(p, check_lookup_scope(p, c, n.token, c.scope));
            var namespace_scope = -1;
            if previous >= 0 {
                namespace_scope = p.nodes[p.symbols[previous].node].scope; p.nodes[node].symbol = previous as i32;
            } else {
                check_declare(p, c, node, c.scope);
                let saved = check_enter(c, c.function_node); namespace_scope = c.scope;
                c.scopes[namespace_scope].namespace_node = node; c.scope = saved;
            }
            p.nodes[node].scope = namespace_scope as i32;
            let saved = c.scope; c.scope = namespace_scope;
            check_predeclare(p, c, n.first); c.scope = saved;
        } else if n.kind == N_EXTERN { check_predeclare(p, c, n.first); }
        else if n.kind == N_FUNCTION || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS {
            if n.kind == N_STRUCT || n.kind == N_ENUM {
                var kind = TY_STRUCT; if n.kind == N_ENUM { kind = TY_ENUM; }
                let ty = add_type(p, Type { kind: kind, declaration: node, first: n.first, name_token: n.token });
                p.nodes[node].type_id = ty as i32;
            }
            check_declare(p, c, node, c.scope);
        }
        node = n.next;
    }
}
recursive fn check_inferred_result(p: Program&, c: Checker&, node: i64, target: i64) -> i64 {
    if node < 0 { return TYPE_VOID; }
    let n = p.nodes[node]; var ty = check_read_value_type(p, c, node, n.type_id);
    if ty < 0 || ty == TYPE_VOID { return ty; }
    if n.kind == N_BLOCK && (n.flags & F_EARLY) == 0 && (n.flags & F_TAIL) != 0 && n.last >= 0 {
        ty = check_inferred_result(p, c, n.last, target); p.nodes[node].type_id = ty as i32; check_copy_roots(c, node, n.last); return ty;
    }
    if n.kind == N_IF && n.third >= 0 {
        let left = check_inferred_result(p, c, n.right, target); let right = check_inferred_result(p, c, n.third, target);
        ty = check_join_type(p, c, n.right, left, n.third, right, n.token); p.nodes[node].type_id = ty as i32;
        check_copy_roots(c, node, n.right); check_copy_roots(c, node, n.third); return ty;
    }
    if n.kind == N_MATCH {
        var arm = n.first; var result = -1; var previous = -1;
        while arm >= 0 {
            let body = p.nodes[arm].right; let branch = check_inferred_result(p, c, body, target);
            result = check_join_type(p, c, previous, result, body, branch, n.token); previous = body;
            check_copy_roots(c, node, body); arm = p.nodes[arm].next;
        }
        p.nodes[node].type_id = result as i32; return result;
    }
    // Explicit address-taking is a reference result even for fixed-size
    // pointees. An implicit scalar read inserted before inference is undone.
    if n.kind == N_UNARY && n.integer == T_MUL && (n.flags & F_SYNTHETIC) != 0 && n.left >= 0 {
        var address = p.nodes[n.left];
        if address.kind == N_UNARY && address.integer == T_BITAND && (address.flags & F_SYNTHETIC) == 0 {
            node_copy_extra(p, node, n.left, address.flags);
            address.next = n.next; address.flags |= n.flags & F_TAIL; p.nodes[node] = address; return address.type_id;
        }
    }
    if target >= 0 && p.nodes[target].kind == N_FUNCTION && p.types[ty].kind != TY_REF && check_size_class(p, ty, 0) > 0 && check_addressable(p, node) {
        let root = check_place_root(p, node); var borrowed = false;
        if root >= 0 {
            let symbol = p.symbols[root];
            borrowed = n.kind != N_NAME || symbol.owner != target || (symbol.flags & S_GLOBAL) != 0;
            if symbol.type_id >= 0 && p.types[symbol.type_id].kind == TY_REF { borrowed = true; }
        }
        if borrowed {
            var flags = 0; if check_readonly(p, c, node) { flags |= TF_CONST; }
            let reference = check_type(p, TY_REF, ty, 0, -1, flags);
            check_require_referenceable(p, c, node);
            check_add_root(c, node, root, check_reference_kind(p, node)); check_wrap_unary(p, node, T_BITAND, reference); return reference;
        }
    }
    return ty;
}
recursive fn check_block(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_flags = p.nodes[node].flags; let n_first = p.nodes[node].first; let n_tok = p.nodes[node].token;
    let saved = check_enter(c, c.function_node); let exit_start = c.exit_work.len;
    p.nodes[node].scope = c.scope as i32;
    if expected >= 0 && (p.types[expected].kind == TY_REF || p.types[expected].kind == TY_SLICE) { p.nodes[node].flags |= F_REFERENCE_CONTEXT; }
    var early = false; var mark = CheckFlowMark {};
    if (n_flags & (F_EARLY | F_NONLOCAL)) != 0 {
        mark = check_flow_mark(c);
        check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); early = true;
    }
    check_predeclare(p, c, n_first);
    var child = n_first; var result = TYPE_VOID; var previous_child = -1;
    while child >= 0 {
        if !c.reachable {
            if previous_child < 0 { p.nodes[node].first = -1; } else { p.nodes[previous_child].next = -1; }
            p.nodes[node].last = previous_child as i32; p.nodes[node].flags &= ~F_TAIL; break;
        }
        let item_kind = p.nodes[child].kind; let item_flags = p.nodes[child].flags; let item_next = p.nodes[child].next;
        if item_kind == N_VARIABLE {
            let previous = c.scope; check_enter(c, c.function_node);
            c.scopes[c.scope].depth = c.scopes[previous].depth;
        }
        // F_TAIL on a block also means it has a tail value; only the last
        // child is this block's tail.
        if (item_flags & F_TAIL) != 0 && item_next < 0 {
            let returning = c.returning;
            if c.function_node >= 0 && p.nodes[c.function_node].right == node { c.returning = true; }
            var tail_expected = expected;
            if c.function_node >= 0 && p.nodes[c.function_node].right == node && expected >= 0 &&
               (p.types[expected].kind == TY_REF || p.types[expected].kind == TY_SLICE) &&
               (item_kind == N_NAME || item_kind == N_CALL || item_kind == N_SLICE || item_kind == N_MEMBER || item_kind == N_INDEX) {
                check_expression(p, c, child, -1);
                if check_readonly(p, c, child) {
                    tail_expected = check_const_type(p, expected); c.result_type = tail_expected;
                    p.types[p.nodes[c.function_node].type_id].element = tail_expected; type_reindex(p, p.nodes[c.function_node].type_id);
                }
            }
            let keep_tuple = c.tuple_context || tail_expected < 0 && c.function_node >= 0 && check_tail_contains(p, p.nodes[c.function_node].right, node);
            result = check_value(p, c, child, tail_expected, keep_tuple);
            if !c.reachable && result < 0 && p.nodes[child].type_id >= 0 { result = p.nodes[child].type_id; }
            p.nodes[node].flags |= p.nodes[child].flags & F_ARRAY_JOIN;
            if tail_expected < 0 { result = check_index_value(p, child, result); }
            if tail_expected < 0 && c.function_node >= 0 && p.nodes[c.function_node].right == node { result = check_inferred_result(p, c, child, c.function_node); }
            check_copy_roots(c, node, child); c.returning = returning;
        } else { check_statement(p, c, child); }
        previous_child = child; child = item_next;
    }
    if (p.nodes[node].flags & F_TAIL) == 0 && expected >= 0 && expected != TYPE_VOID && c.reachable {
        diagnose(p, n_tok, "value-producing block must end with an expression");
    }
    if early {
        let li = c.loop_count - 1; let loop_state = c.loop_stack[li]; let body_reachable = c.reachable;
        if loop_state.breaks {
            var tail = -1; if body_reachable && (p.nodes[node].flags & F_TAIL) != 0 { tail = p.nodes[node].last; }
            var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
            result = check_join_break_values(p, c, node, values, tail, body_reachable, result, expected);
            c.reachable = true;
        }
        c.loop_count -= 1;
        let reach = check_join_control_exits(p, c, node, exit_start, body_reachable, mark); c.reachable = reach;
        check_exits_consume(c, exit_start, node); check_flow_close(c, mark);
    }
    c.scope = saved;
    if !c.reachable {
        if expected != TYPE_VOID && (p.nodes[node].flags & F_TAIL) != 0 && result >= 0 &&
           (c.function_node < 0 || p.nodes[c.function_node].right != node) { return result; }
        return -1;
    }
    if expected == TYPE_VOID { return TYPE_VOID; }
    return result;
}
recursive fn check_if(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_left = p.nodes[node].left; let n_right = p.nodes[node].right; let n_third = p.nodes[node].third; let n_tok = p.nodes[node].token;
    check_condition(p, c, n_left);
    var mark = check_flow_mark(c);
    let reachable = c.reachable;
    check_narrow_condition(p, c, n_left, true);
    let left = check_expression(p, c, n_right, expected); let left_reachable = c.reachable;
    var left_flow = CheckSpan {}; check_flow_delta(c, mark, left_flow);
    check_flow_undo(c, mark); c.reachable = reachable;
    check_narrow_condition(p, c, n_left, false);
    var right = TYPE_VOID;
    if n_third >= 0 { right = check_expression(p, c, n_third, expected); }
    else if expected >= 0 && expected != TYPE_VOID { diagnose(p, n_tok, "if used as a value requires an else branch"); }
    let right_reachable = c.reachable;
    var right_flow = CheckSpan {}; check_flow_delta(c, mark, right_flow);
    check_flow_join(p, c, left_flow, right_flow, left_reachable, right_reachable);
    check_flow_close(c, mark);
    c.reachable = left_reachable || right_reachable;
    check_copy_roots(c, node, n_right); if n_third >= 0 { check_copy_roots(c, node, n_third); }
    if expected == TYPE_VOID { return TYPE_VOID; }
    if !left_reachable && !right_reachable {
        if left >= 0 && right >= 0 && left != TYPE_VOID && right != TYPE_VOID {
            return check_join_type(p, c, n_right, left, n_third, right, n_tok, false, node);
        }
        if right >= 0 && right != TYPE_VOID { return right; }
        if left >= 0 && left != TYPE_VOID { return left; }
        return -1;
    }
    if !left_reachable {
        if n_third >= 0 { p.nodes[node].flags |= p.nodes[n_third].flags & F_ARRAY_JOIN; }
        return right;
    }
    if !right_reachable { p.nodes[node].flags |= p.nodes[n_right].flags & F_ARRAY_JOIN; return left; }
    return check_join_type(p, c, n_right, left, n_third, right, n_tok, true, node);
}

fn check_operation_same(p: Program&, a: i64, b: i64) -> bool {
    if a < 0 || b < 0 { return false; }
    if check_same_type(p, a, b) { return true; }
    let at: const Type& = p.types[a]; let bt: const Type& = p.types[b];
    return at.kind == bt.kind && at.element == bt.element && at.count == bt.count && at.array_kind == bt.array_kind && at.storage == bt.storage && at.length_storage == bt.length_storage && at.pool == bt.pool && at.index_type == bt.index_type && at.declaration == bt.declaration && (at.flags & ~TF_CONST) == (bt.flags & ~TF_CONST);
}
// Equal but for the constness of the type itself; slices compare by element,
// whatever array_kind their interned type happens to record.
fn check_top_const_same(p: Program&, a: i64, b: i64) -> bool {
    if a < 0 || b < 0 { return false; }
    let at: const Type& = p.types[a]; let bt: const Type& = p.types[b];
    if at.kind == TY_SLICE && bt.kind == TY_SLICE { return at.element == bt.element && at.count == bt.count && (at.flags & ~TF_CONST) == (bt.flags & ~TF_CONST); }
    return check_operation_same(p, a, b);
}
fn check_operation_parameter(p: Program&, c: Checker&, node: i64, type_id: i64, comparison: bool) -> i64 {
    if p.types[type_id].kind == TY_REF { return type_id; }
    let borrow = comparison && check_type_property(p, type_id, 6) != 0;
    if (borrow || check_size_class(p, type_id, 0) > 0) && check_addressable(p, node) {
        let flags = if borrow || check_readonly(p, c, node) { TF_CONST } else { 0 };
        return check_type(p, TY_REF, type_id, 0, -1, flags);
    }
    return type_id;
}
recursive fn check_lower_operation(p: Program&, c: Checker&, node: i64, left_type: i64, right_type: i64, result_type: i64, op: i64) -> i64 {
    let original = p.nodes[node]; var left_formal = check_operation_parameter(p, c, original.left, left_type, op == T_EQ); var right_formal = -1;
    if right_type >= 0 { right_formal = check_operation_parameter(p, c, original.right, right_type, op == T_EQ); }
    if op == T_EQ && right_type >= 0 {
        let left = operation_value_type(p, left_type); let right = operation_value_type(p, right_type);
        let a = p.types[left]; let b = p.types[right];
        if (a.kind == TY_ARRAY || a.kind == TY_SLICE) && (b.kind == TY_ARRAY || b.kind == TY_SLICE) &&
           (!check_same_type(p, left, right) || check_type_property(p, left, 6) != 0 &&
            (!check_addressable(p, original.left) || !check_addressable(p, original.right))) {
            var left_flags = a.flags & TF_CONST; var right_flags = b.flags & TF_CONST;
            if check_readonly(p, c, original.left) { left_flags |= TF_CONST; }
            if check_readonly(p, c, original.right) { right_flags |= TF_CONST; }
            left_formal = check_type(p, TY_SLICE, a.element, -1, -1, left_flags);
            right_formal = check_type(p, TY_SLICE, b.element, -1, -1, right_flags);
        }
    }
    // Synthetic operation functions are created only below, in node order.
    var function_node = -1; let count = c.operation_functions.len;
    for operation in 0..count {
        let candidate = c.operation_functions[operation]; let n = p.nodes[candidate];
        if n.kind != N_FUNCTION || (n.flags & F_SYNTHETIC) == 0 || n.aux != op || n.first < 0 { continue; }
        let first = n.first; let second = p.nodes[first].next;
        if !check_same_type(p, p.nodes[first].type_id, left_formal) { continue; }
        if right_formal < 0 && second < 0 || right_formal >= 0 && second >= 0 && check_same_type(p, p.nodes[second].type_id, right_formal) { function_node = candidate; break; }
    }
    if function_node < 0 {
        function_node = operation_function(p, left_formal, right_formal, result_type, op, original.token);
        c.operation_functions.push(function_node);
        p.nodes[function_node].scope = 0;
        let saved_function = c.function_node; c.function_node = -1; check_declare(p, c, function_node, 0); c.function_node = saved_function;
        if watch_chk_rec_active {
            let op_sym = p.nodes[function_node].symbol as i64;
            if op_sym >= 0 {
                if watch_chk_op_by_sym.len <= op_sym { watch_chk_op_by_sym.resize(op_sym + 1, -1); }
                watch_chk_op_by_sym[op_sym] = watch_chk_op_recs.len as i32;
                watch_chk_op_recs.push(WatchChkOpRec { op: op as i32, left_tid: left_formal as i32, right_tid: right_formal as i32, res_tid: result_type as i32 });
            }
        }
    }
    if watch_chk_rec_active && watch_chk_rec_frames.len > 0 {
        watch_chk_note_call(p.nodes[function_node].symbol as i64, original.token as i64);
    }
    let callee = operation_ident(p, p.nodes[function_node].token); var last = original.left;
    p.nodes[original.left].next = -1;
    if right_type >= 0 { p.nodes[original.left].next = original.right; p.nodes[original.right].next = -1; last = original.right; }
    p.nodes[node] = Node { flags: original.flags & F_TAIL, kind: N_CALL as i32, token: original.token, first: original.left,
                    last: last, next: original.next, left: callee as i32, scope: original.scope };
    let comparison = c.literal_comparison; c.literal_comparison = op == T_EQ;
    let result = check_call(p, c, node, -1); p.nodes[node].type_id = result as i32;
    c.literal_comparison = comparison;
    if original.integer == T_NEQ { check_wrap_unary(p, node, T_NOT, TYPE_BOOL); }
    return result;
}
recursive fn check_aggregate_operation(p: Program&, c: Checker&, node: i64, left: i64, right: i64) -> i64 {
    let op = p.nodes[node].integer;
    if p.types[left].kind == TY_REF && (p.types[left].flags & TF_OPTIONAL) != 0 || p.types[right].kind == TY_REF && (p.types[right].flags & TF_OPTIONAL) != 0 { return -2; }
    let lt = operation_value_type(p, left); let rt = operation_value_type(p, right);
    if root_struct_type(p, lt) || root_struct_type(p, rt) {
        diagnose(p, p.nodes[node].token, "root owners do not support value operators; operate on their fields instead"); return -1;
    }
    let a = p.types[lt]; let b = p.types[rt];
    if op == T_EQ || op == T_NEQ {
        var comparable = false; var op_result = lt;
        if (a.kind == TY_ARRAY || a.kind == TY_SLICE) && (b.kind == TY_ARRAY || b.kind == TY_SLICE) && a.element >= 0 && b.element >= 0 { comparable = check_operation_same(p, a.element, b.element); }
        else if a.kind == b.kind && (a.kind == TY_STRUCT || a.kind == TY_ENUM) { comparable = a.declaration == b.declaration; }
        else if a.kind == TY_ENUM && b.kind == TY_STRUCT && b.pool >= 0 && p.types[b.pool].kind == TY_ENUM && p.types[b.pool].declaration == a.declaration { comparable = true; op_result = lt; }
        else if b.kind == TY_ENUM && a.kind == TY_STRUCT && a.pool >= 0 && p.types[a.pool].kind == TY_ENUM && p.types[a.pool].declaration == b.declaration { comparable = true; op_result = rt; }
        if comparable {
            // Check the original operand before adapting arrays to slices.
            for operand in [p.nodes[node].left, p.nodes[node].right] {
                let ty = p.nodes[operand].type_id;
                if ty >= 0 && p.types[ty].kind != TY_REF && check_type_property(p, ty, 6) != 0 &&
                   !life_storage_path(p, operand) && !life_fresh(p, operand, true) {
                    diagnose(p, p.nodes[operand].token, "copying a value containing self-relative references is unsupported; construct it in its destination");
                    return -1;
                }
            }
            return check_lower_operation(p, c, node, left, right, op_result, T_EQ);
        }
    }
    if op == T_PLUS || op == T_MINUS || op == T_MUL || op == T_DIV || op == T_MOD {
        if (a.kind == TY_ARRAY || a.kind == TY_STRUCT) && check_operation_same(p, lt, rt) && operation_numeric_class(p, lt) > 0 { return check_lower_operation(p, c, node, left, right, lt, op); }
        if op == T_MUL || op == T_DIV {
            var aggregate = lt; var scalar = p.nodes[node].right;
            if check_numeric(lt) { aggregate = rt; scalar = p.nodes[node].left; }
            if operation_numeric_class(p, aggregate) > 0 && (p.types[aggregate].kind == TY_ARRAY || p.types[aggregate].kind == TY_STRUCT) && (check_numeric(lt) || check_numeric(rt)) {
                let leaf = operation_uniform_leaf(p, aggregate);
                if leaf >= 0 && check_conversion(p, c, scalar, p.nodes[scalar].type_id, leaf) >= 0 {
                    check_value(p, c, scalar, leaf);
                    if check_numeric(lt) { return check_lower_operation(p, c, node, leaf, right, aggregate, op); }
                    return check_lower_operation(p, c, node, left, leaf, aggregate, op);
                }
            }
        }
    }
    return -2;
}

recursive fn check_identity_operand(p: Program&, c: Checker&, node: i64) -> i64 {
    let ty = check_expression(p, c, node, -1);
    if ty < 0 || check_bottom(p, node) { return ty; }
    let kind = p.types[ty].kind;
    if kind == TY_REF { return ty; }
    if kind == TY_SLICE || kind == TY_FN || !check_addressable(p, node) {
        diagnose(p, p.nodes[node].token, "reference identity requires a reference, null, or addressable storage"); return ty;
    }
    var storage = check_storage_type(p, node); if storage < 0 { storage = ty; }
    var flags = 0;
    if check_readonly(p, c, node, true) || p.types[storage].storage == 1 { flags |= TF_CONST; }
    if (p.types[storage].flags & TF_CONST) != 0 {
        storage = check_type_const(p, storage, false);
    }
    let reference = check_type(p, TY_REF, storage, 0, -1, flags);
    let root = check_place_root(p, node); let root_kind = check_reference_kind(p, node);
    // Address comparison cannot write through the implicit reference.
    check_require_referenceable(p, c, node);
    check_wrap_unary(p, node, T_BITAND, reference); check_add_root(c, node, root, root_kind);
    return reference;
}

recursive fn check_expression(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let path_base = c.path_base; c.path_base = false;
    if node < 0 { return TYPE_VOID; }
    let n: const Node& = p.nodes[node];
    let kind = n.kind;
    let flags = n.flags;
    let tok = n.token;
    let n_sym = n.symbol;
    let tid = n.type_id;
    if kind == N_NAME && n_sym >= 0 && !check_global_use(p, c, n_sym, tok) { return -1; }
    if (flags & F_CHECKED) != 0 && tid >= 0 {
        if kind == N_CALL && expected > TYPE_VOID && n_sym >= 0 && p.symbols[n_sym].node >= 0 &&
           p.nodes[p.symbols[n_sym].node].kind == N_FUNCTION_VALUE && check_conversion(p, c, node, tid, expected) < 0 {
            return check_call(p, c, node, expected);
        }
        if (kind == N_ARRAY || kind == N_FILL) && expected >= 0 { return check_array(p, c, node, expected); }
        if check_addressable(p, node) || kind == N_CALL { let loaded = check_plain_value_type(p, tid); p.nodes[node].type_id = loaded as i32; return loaded; }
        return tid;
    }
    let left = n.left;
    let right = n.right;
    let third = n.third;
    let integer = n.integer;
    let entry_reachable = c.reachable;
    p.nodes[node].scope = c.scope as i32;
    if c.reachable && kind != N_FUNCTION_VALUE { p.nodes[node].flags |= F_REACHABLE; }
    var result = -1;
    if kind == N_INTEGER { result = TYPE_I64; if (flags & F_UNSIGNED) != 0 { result = TYPE_U64; } }
    else if kind == N_FLOAT { result = TYPE_F64; }
    else if kind == N_BOOL { result = TYPE_BOOL; }
    else if kind == N_STRING {
        result = TYPE_STRING;
        if expected >= 0 && p.types[expected].kind == TY_ARRAY && p.types[expected].element == TYPE_U8 {
            let length = p.tokens[tok].text_len;
            if p.types[expected].array_kind == A_FIXED && p.types[expected].count != length {
                diagnose(p, tok, "string literal length does not match the fixed array");
            }
            if p.types[expected].array_kind == A_LIMITED && p.types[expected].count >= 0 && p.types[expected].count < length {
                diagnose(p, tok, "string literal exceeds the limited array capacity");
            }
            result = expected;
        }
        check_add_root(c, node, -1);
    } else if kind == N_NULL {
        if expected >= 0 && p.types[expected].kind == TY_REF && (p.types[expected].flags & TF_OPTIONAL) != 0 { result = expected; }
        else { result = check_type(p, TY_REF, TYPE_VOID, 0, -1, TF_OPTIONAL); }
    } else if kind == N_NAME {
        check_parameter_default_name(p, c, node, false);
        if node_expansion_binding(p, node) == -2 { diagnose(p, tok, "const for binding is not a value or callable function"); }
        else if p.tokens[tok].kind == T_SELF { diagnose(p, tok, "self requires a relative reference field initializer"); }
        else {
            let symbol = check_lookup_name(p, c, node);
            if symbol < 0 {
                var msg: u8[>..] = []; msg.append("unknown name `"); msg.append(token_text(p, tok)); msg.push('`');
                diag_suggest_name(p, c, token_text(p, tok), c.scope, 0, msg);
                diagnose(p, tok, msg);
            }
            else {
                p.nodes[node].symbol = symbol as i32;
                let sflags = p.symbols[symbol].flags;
                let stype = p.symbols[symbol].type_id;
                let snode = p.symbols[symbol].node;
                if (sflags & S_TYPE) != 0 {
                    if stype >= 0 && p.types[stype].kind == TY_FN { result = stype; }
                    else { diagnose(p, tok, "type name is not a runtime value"); }
                }
                else if (sflags & S_FUNCTION) != 0 {
                    if snode >= 0 {
                        check_prepare_function(p, c, snode);
                        result = p.nodes[snode].type_id;
                        // Naming a function as a value warns only when every overload is deprecated.
                        var cur_fn = symbol;
                        var fn_count: i64 = 0;
                        var all_dep = true;
                        var first_fn: i64 = -1;
                        while cur_fn >= 0 {
                            let fs: const Symbol& = p.symbols[cur_fn];
                            if (fs.flags & S_FUNCTION) != 0 && (fs.flags & S_BUILTIN) == 0 && fs.node >= 0 && node_origin(p, fs.node) < 0 {
                                fn_count += 1;
                                if first_fn < 0 { first_fn = fs.node; }
                                if (p.nodes[fs.node].flags & F_DEPRECATED) == 0 { all_dep = false; break; }
                            }
                            cur_fn = fs.next;
                        }
                        if fn_count > 0 && all_dep { check_warn_deprecated_fn(p, tok, first_fn); }
                    }
                } else {
                    if !check_global_use(p, c, symbol, tok) { return -1; }
                    if (sflags & S_GLOBAL) != 0 && snode >= 0 && (p.nodes[snode].flags & F_CHECKED) == 0 { check_variable(p, c, snode); }
                    result = p.symbols[symbol].type_id;
                    let vi = check_variable_index(c, symbol); check_environment_note(p, c, symbol);
                    if vi >= 0 && c.variables[vi].narrowed >= 0 { result = c.variables[vi].narrowed; }
                    let element_access = path_base && (sflags & S_GLOBAL) == 0 && stype >= 0 && p.types[stype].kind != TY_REF && p.types[stype].kind != TY_SLICE;
                    if vi >= 0 && !c.variables[vi].assigned && !element_access {
                        var msg: u8[>..] = []; msg.append("value is read before it is definitely assigned: `");
                        msg.append(token_text(p, tok)); msg.push('`');
                        diagnose(p, tok, msg);
                    }
                    check_capture(p, c, symbol); check_copy_roots(c, node, -symbol - 10);
                }
            }
        }
    } else if kind == N_UNARY {
        if integer == T_BITAND {
            let ty = check_single_expression(p, c, left);
            if !check_addressable(p, left) && !(ty >= 0 && p.types[ty].kind == TY_REF) { diagnose(p, tok, "reference requires addressable storage"); }
            check_require_referenceable(p, c, left);
            var rflags = 0; if check_borrow_readonly(p, c, left) { rflags |= TF_CONST; }
            if ty >= 0 && p.types[ty].kind == TY_REF {
                result = check_read_value_type(p, c, left, ty); check_copy_roots(c, node, left);
            } else {
                if ty >= 0 && p.types[ty].storage == 1 { rflags |= TF_CONST; }
                result = check_type(p, TY_REF, ty, 0, -1, rflags);
                if (rflags & TF_CONST) == 0 { check_named_writable(p, c, check_place_root(p, left), tok); }
                check_add_root(c, node, check_place_root(p, left), check_reference_kind(p, left));
            }
        } else if integer == T_MUL {
            let ty = check_expression(p, c, left, -1);
            if ty < 0 || p.types[ty].kind != TY_REF {
                var msg: u8[>..] = []; msg.append("dereference requires a reference: got `"); diag_append_type(p, ty, msg); msg.push('`');
                diagnose(p, tok, msg);
            }
            else { result = p.types[ty].element; check_copy_roots(c, node, left); }
        } else if integer == T_NOT {
            check_condition(p, c, left); result = TYPE_BOOL;
        } else {
            let ty = check_value(p, c, left, -1);
            if ty >= 0 && integer == T_MINUS && (p.types[ty].kind == TY_STRUCT || p.types[ty].kind == TY_ARRAY) && operation_numeric_class(p, ty) > 0 && !operation_unsigned_leaf(p, ty) {
                result = check_lower_operation(p, c, node, ty, -1, ty, T_MINUS); p.nodes[node].type_id = result as i32; return result;
            }
            if !check_numeric(ty) { diagnose(p, tok, "numeric unary operator requires a number"); }
            if integer == T_BITNOT && !check_integer(ty) { diagnose(p, tok, "bitwise complement requires an integer"); }
            if integer != T_MINUS && integer != T_BITNOT { diagnose(p, tok, "invalid unary operator"); }
            result = ty;
            if integer == T_MINUS && check_unsigned(ty) {
                let constant = check_constant(p, c, left, 0);
                if !constant.valid || !check_integer_constants(p, c, left) { diagnose(p, tok, "cannot negate an unsigned value: convert it with as first"); }
                else if constant.type_id == TYPE_U64 && constant.value < 0 && constant.value != -9223372036854775808 {
                    diagnose(p, tok, "negated constant is too large for i64");
                } else {
                    check_rely_named(p, c, left);
                    p.nodes[node].kind = N_INTEGER as i32; p.nodes[node].left = -1;
                    p.nodes[node].integer = constant.value;
                    if constant.value != -9223372036854775808 { p.nodes[node].integer = -constant.value; }
                    result = TYPE_I64;
                }
            }
        }
    } else if kind == N_BINARY {
        let op = integer;
        if op == T_ANDAND || op == T_OROR {
            check_condition(p, c, left);
            var mark = check_flow_mark(c);
            let reachable = c.reachable; check_narrow_condition(p, c, left, op == T_ANDAND);
            var narrowed = CheckList {}; check_logical_capture(c, narrowed);
            check_condition(p, c, right); check_logical_record(c, node, narrowed);
            var after = CheckSpan {}; check_flow_delta(c, mark, after); let right_reachable = c.reachable;
            // The state before the right operand meets the state after it;
            // optional globals keep their state from before the operator.
            for index in after.first..after.first + after.count {
                let d = c.flow_work[index]; let vi = d.variable;
                let before = CheckFlowUndo { variable: vi, assigned: d.old_assigned, maybeassigned: d.old_maybeassigned, narrowed: d.old_narrowed };
                let now = CheckFlowUndo { variable: vi, assigned: d.assigned, maybeassigned: d.maybeassigned, narrowed: d.narrowed };
                check_flow_merge(p, c, vi, before, now, reachable, right_reachable);
                let symbol: const Symbol& = p.symbols[c.variables[vi].symbol]; let ty = symbol.type_id;
                if (symbol.flags & S_GLOBAL) != 0 && ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) != 0 {
                    check_flow_set(c, vi, d.old_assigned, d.old_maybeassigned, d.old_narrowed);
                }
            }
            check_logical_apply(c, node); c.reachable = reachable; check_flow_close(c, mark);
            result = TYPE_BOOL;
        } else {
            var lt = -1; var rt = -1;
            let identity = op == T_DOTEQ || op == T_DOTNEQ;
            let null_comparison = (op == T_EQ || op == T_NEQ) && (p.nodes[left].kind == N_NULL || p.nodes[right].kind == N_NULL);
            if identity {
                lt = check_identity_operand(p, c, left); rt = check_identity_operand(p, c, right);
                result = TYPE_BOOL; p.nodes[node].aux = -1;
                if lt >= 0 && rt >= 0 && !check_bottom(p, left) && !check_bottom(p, right) {
                    if p.types[lt].kind != TY_REF || p.types[rt].kind != TY_REF {
                        diagnose(p, tok, "reference identity compares addresses of references or storage");
                    } else if p.nodes[left].kind != N_NULL && p.nodes[right].kind != N_NULL &&
                              !check_same_type(p, p.types[lt].element, p.types[rt].element) {
                        diagnose(p, tok, "reference identity requires the same pointee type");
                    }
                }
            } else if null_comparison {
                lt = check_expression(p, c, left, -1); rt = check_expression(p, c, right, -1);
            } else { lt = check_value(p, c, left, -1); rt = check_value(p, c, right, -1); }
            if !identity && lt >= 0 && rt >= 0 {
                let comparison = op == T_EQ || op == T_NEQ || op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ || op == T_DOTEQ || op == T_DOTNEQ;
                if check_numeric(lt) && check_numeric(rt) {
                    let orig_lt = lt; let orig_rt = rt; let diag_before = p.diagnostics.len;
                    if !check_same_type(p, lt, rt) && op != T_SHL && op != T_SHR {
                        let lr = check_conversion(p, c, left, lt, rt); let rl = check_conversion(p, c, right, rt, lt);
                        var lc = false; var rc = false;
                        if check_integer(lt) && check_integer(rt) {
                            lc = check_integer_constants(p, c, left) || check_flex_integer(p, c, left).flexible;
                            rc = check_integer_constants(p, c, right) || check_flex_integer(p, c, right).flexible;
                        }
                        // Two constants, one above i64.max: the operation is u64, unless the
                        // other is negative (upstream UnifyNumeric).
                        let left_above = lc && rc && check_constant_above_i64(p, c, left) && check_numeric_value_type(p, lt) == TYPE_U64;
                        let right_above = lc && rc && !left_above && check_constant_above_i64(p, c, right) && check_numeric_value_type(p, rt) == TYPE_U64;
                        if left_above || right_above {
                            if check_constant_negative(p, c, left) || check_constant_negative(p, c, right) {
                                diagnose(p, tok, "constant operands have no common type (one is above i64.max, the other negative)");
                            } else if left_above { check_expect(p, c, right, rt, lt); rt = lt; }
                            else { check_expect(p, c, left, lt, rt); lt = rt; }
                        } else if lc && !rc {
                            if lr < 0 { diagnose(p, tok, "integer constants do not all fit the other operand's type"); }
                            else { check_expect(p, c, left, lt, rt); lt = rt; }
                        } else if rc && !lc {
                            if rl < 0 { diagnose(p, tok, "integer constants do not all fit the other operand's type"); }
                            else { check_expect(p, c, right, rt, lt); rt = lt; }
                        } else if lr >= 0 && (rl < 0 || lr <= rl) { check_expect(p, c, left, lt, rt); lt = rt; }
                        else if rl >= 0 { check_expect(p, c, right, rt, lt); rt = lt; }
                        else if !identity && comparison && check_integer(lt) && check_integer(rt) &&
                            (check_numeric_value_type(p, lt) == TYPE_U64 && !check_unsigned(check_numeric_value_type(p, rt)) ||
                             check_numeric_value_type(p, rt) == TYPE_U64 && !check_unsigned(check_numeric_value_type(p, lt))) {
                            var signed = left;
                            if check_numeric_value_type(p, lt) == TYPE_U64 { signed = right; }
                            let proof = check_nonnegative_get(c, signed);
                            if proof < -1 { diagnose(p, tok, "comparison with u64 requires the signed side to be known non-negative"); }
                            else { check_nonnegative_rely(p, c, proof, tok); lt = TYPE_U64; rt = TYPE_U64; }
                        } else {
                            var msg: u8[>..] = []; msg.append("numeric operands require compatible types: `");
                            diag_append_type(p, lt, msg); msg.append("` and `"); diag_append_type(p, rt, msg);
                            msg.append("`\n  help: convert one operand explicitly with `as ...`");
                            diagnose(p, tok, msg);
                        }
                    }
                    if p.diagnostics.len == diag_before && (op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ) &&
                       check_integer(lt) && check_integer(rt) {
                        check_decided_comparison(p, c, tok, op, left, right, orig_lt, orig_rt);
                    }
                    if (op == T_BITAND || op == T_BITOR || op == T_XOR || op == T_SHL || op == T_SHR) &&
                       (!check_integer(lt) || !check_integer(rt)) { diagnose(p, tok, "integer operator requires integer operands"); }
                    p.nodes[node].aux = lt as i32;
                    result = lt;
                } else {
                    var aggregate = -2;
                    if !identity && !null_comparison { aggregate = check_aggregate_operation(p, c, node, lt, rt); }
                    if aggregate != -2 { result = aggregate; }
                    else if comparison && (check_same_type(p, lt, rt) || identity && p.types[lt].kind == TY_REF && p.types[rt].kind == TY_REF && check_same_type(p, p.types[lt].element, p.types[rt].element) || p.nodes[left].kind == N_NULL || p.nodes[right].kind == N_NULL) {
                        if (op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ) && lt != TYPE_BOOL {
                            var msg: u8[>..] = []; msg.append("ordered comparison requires numeric operands: got `");
                            diag_append_type(p, lt, msg); msg.push('`');
                            diagnose(p, tok, msg);
                        }
                    } else {
                        var msg: u8[>..] = []; msg.append("operator does not accept these operand types: `");
                        diag_append_type(p, lt, msg); msg.append("` and `"); diag_append_type(p, rt, msg); msg.push('`');
                        diagnose(p, tok, msg);
                    }
                }
                if comparison { result = TYPE_BOOL; }
            }
        }
    } else if kind == N_CALL { result = check_call(p, c, node, expected); }
    else if kind == N_MEMBER {
        var enum_type = -1;
        if p.nodes[left].kind == N_TYPE_NAME {
            // Name<T>.Variant names its enum type with type arguments.
            enum_type = check_resolve_type(p, c, left);
            if enum_type >= 0 && p.types[enum_type].kind != TY_ENUM { diagnose(p, tok, "only an enum type names a variant constant"); return -1; }
            if enum_type < 0 { return -1; }
        } else if p.nodes[left].kind == N_NAME {
            let symbol = check_lookup_name(p, c, left);
            if symbol >= 0 && (p.symbols[symbol].flags & S_TYPE) != 0 {
                if p.symbols[symbol].node >= 0 && p.nodes[p.symbols[symbol].node].kind == N_TYPE_PARAM { diagnose(p, tok, "type parameter names a type, not a runtime enum value"); return -1; }
                enum_type = p.symbols[symbol].type_id;
            }
        }
        if enum_type >= 0 && p.types[enum_type].kind == TY_ENUM {
            check_layout_nominal(p, c, enum_type);
            let tok_canon = if tok >= 0 && tok < p.tokens.len && p.tokens[tok].kind == T_IDENT { p.tokens[tok].text_start } else { 0 };
            var variant = p.types[enum_type].first;
            while variant >= 0 {
                let vt = p.nodes[variant].token;
                let eq = if tok_canon > 0 { vt >= 0 && p.tokens[vt].text_start == tok_canon && p.tokens[vt].kind == T_IDENT } else { same_name(p, vt, tok) };
                if eq {
                    if p.nodes[variant].first >= 0 { diagnose(p, tok, "enum variant payload requires a constructor"); }
                    p.nodes[node].kind = N_RECORD as i32; p.nodes[node].left = -1; p.nodes[node].symbol = variant as i32;
                    result = enum_type;
                    if check_enum_fixed_reason(p, enum_type) != 0 {
                        var variable = p.types[enum_type]; variable.flags |= F_VARIABLE_MODE;
                        result = add_type(p, variable); check_layout_nominal(p, c, result);
                    }
                    break;
                }
                variant = p.nodes[variant].next;
            }
            if result < 0 {
                var msg: u8[>..] = []; msg.append("unknown enum variant: `"); diag_append_type(p, enum_type, msg);
                msg.append("` has no variant `"); msg.append(token_text(p, tok)); msg.push('`');
                diag_suggest_member(p, p.types[enum_type].first, token_text(p, tok), "variants", msg);
                diagnose(p, tok, msg);
            }
        } else {
            c.path_base = path_base; var ty = check_single_expression(p, c, left);
            if ty >= 0 && p.types[ty].kind == TY_REF {
                let element = p.types[ty].element; check_wrap_unary(p, left, T_MUL, element); ty = element;
            }
            let n_aux = p.nodes[node].aux;
            if n_aux >= 0 && !check_operation_same(p, ty, n_aux) { diagnose(p, tok, "const for field accessor belongs to a different aggregate type"); }
            var builtin = -1;
            if ty >= 0 && (p.types[ty].kind == TY_ARRAY || p.types[ty].kind == TY_SLICE) { builtin = check_builtin_kind(p, tok); }
            if builtin == 21 || builtin == 22 {
                let name = new_node(p, N_NAME, tok);
                p.nodes[node].kind = N_CALL as i32; p.nodes[node].first = left; p.nodes[node].last = left;
                p.nodes[node].left = name as i32; p.nodes[node].right = -1; p.nodes[node].flags |= F_PROPERTY;
                result = check_builtin(p, c, node, builtin);
            } else if ty >= 0 && p.types[ty].kind == TY_STRUCT {
                check_layout_nominal(p, c, ty);
                let tok_canon = if tok >= 0 && tok < p.tokens.len && p.tokens[tok].kind == T_IDENT { p.tokens[tok].text_start } else { 0 };
                var field = p.types[ty].first;
                while field >= 0 {
                    let ft = p.nodes[field].token;
                    let eq = if tok_canon > 0 { ft >= 0 && p.tokens[ft].text_start == tok_canon && p.tokens[ft].kind == T_IDENT } else { same_name(p, ft, tok) };
                    if eq { result = p.nodes[field].type_id; p.nodes[node].symbol = field as i32; break; }
                    field = p.nodes[field].next;
                }
                if result < 0 {
                    var msg: u8[>..] = []; msg.append("struct has no field of this name: `"); diag_append_type(p, ty, msg);
                    msg.append("` has no field `"); msg.append(token_text(p, tok)); msg.push('`');
                    diag_suggest_member(p, p.types[ty].first, token_text(p, tok), "fields", msg);
                    diagnose(p, tok, msg);
                }
                check_copy_roots(c, node, left);
            } else {
                var msg: u8[>..] = []; msg.append("member access requires an aggregate, array or enum type: got `");
                diag_append_type(p, ty, msg); msg.push('`');
                diagnose(p, tok, msg);
            }
        }
    } else if kind == N_INDEX || kind == N_SLICE {
        c.path_base = true; var ty = check_single_expression(p, c, left);
        if ty >= 0 && p.types[ty].kind == TY_REF {
            let element = p.types[ty].element; check_wrap_unary(p, left, T_MUL, element); ty = element;
        }
        if ty < 0 || p.types[ty].kind != TY_ARRAY && p.types[ty].kind != TY_SLICE {
            var msg: u8[>..] = []; msg.append("index or slice requires an array or slice: got `");
            diag_append_type(p, ty, msg); msg.push('`');
            diagnose(p, tok, msg);
        } else {
            let arr_elem = p.types[ty].element; let arr_count = p.types[ty].count;
            let arr_kind = p.types[ty].array_kind; let arr_flags = p.types[ty].flags;
            if right >= 0 { let it = check_value(p, c, right, -1); if c.reachable && !check_integer(it) { diagnose(p, tok, "array index must be an integer"); } }
            if third >= 0 { let it = check_value(p, c, third, -1); if c.reachable && !check_integer(it) { diagnose(p, tok, "slice bound must be an integer"); } }
            let start = check_constant(p, c, right, 0); let end = check_constant(p, c, third, 0);
            if start.valid && start.value < 0 { diagnose(p, tok, "array index must be nonnegative"); }
            if kind == N_INDEX {
                result = arr_elem;
                let index_type = check_index_value(p, right, -1);
                if index_type >= 0 && (p.types[index_type].flags & F_BOUND_TYPE) == 0 && check_names_storage(p, p.types[index_type].pool, left) { p.nodes[node].flags |= F_BOUNDS_PROVEN; }
                if start.valid && arr_count >= 0 && arr_kind == A_FIXED {
                    if start.value >= arr_count { diagnose(p, tok, "constant index is outside the fixed array"); }
                    else if start.value >= 0 { p.nodes[node].flags |= F_BOUNDS_PROVEN; }
                }
            } else {
                var sflags = arr_flags & TF_CONST; if check_readonly(p, c, left) { sflags |= TF_CONST; }
                result = check_type(p, TY_SLICE, arr_elem, -1, -1, sflags);
                if arr_elem >= 0 && check_size_class(p, arr_elem, 0) == 1 && (right >= 0 || (flags & F_FROM_END) != 0) {
                    check_cursor_bound(p, c, node, ty);
                }
                if (flags & (F_FROM_END | F_TO_END)) == 0 && start.valid && end.valid && start.value > end.value { diagnose(p, tok, "slice start exceeds its end"); }
                if end.valid && end.value < 0 || end.valid && arr_kind == A_FIXED && arr_count >= 0 && end.value > arr_count {
                    diagnose(p, tok, "slice bound is outside the fixed array");
                }
                check_add_root(c, node, check_place_root(p, left), 1);
            }
            check_copy_roots(c, node, left);
        }
    } else if kind == N_ARRAY || kind == N_FILL { result = check_array(p, c, node, expected); }
    else if kind == N_RECORD { result = check_record(p, c, node, expected); }
    else if kind == N_CAST {
        let destination = check_resolve_type(p, c, right); var source = -1;
        if (flags & (F_SYNTHETIC | F_UNSIGNED)) == (F_SYNTHETIC | F_UNSIGNED) && destination >= 0 && p.types[destination].kind == TY_REF {
            source = check_expression(p, c, left, -1);
        } else { source = check_value(p, c, left, -1); }
        if source >= 0 && destination >= 0 {
            let sk = p.types[source].kind; let dk = p.types[destination].kind;
            if p.types[destination].index_type >= 0 && p.types[destination].pool >= 0 {
                var named = p.types[destination].pool;
                if p.symbols[named].component_owner >= 0 { named = p.symbols[named].component_owner; }
                let owner_node = p.symbols[named].node;
                let vi = check_variable_index(c, named);
                if c.initializing_globals && (owner_node < 0 || (p.nodes[owner_node].flags & F_CHECKED) == 0 || vi >= 0 && !c.variables[vi].assigned) {
                    diagnose(p, tok, "index conversion reads its named array before global initialization");
                }
            }
            if p.types[destination].index_type >= 0 && (flags & F_UNSIGNED) != 0 { diagnose(p, tok, "an index or bound cast always checks its named array; as! is not allowed"); }
            if p.types[destination].index_type >= 0 && !check_integer(check_numeric_value_type(p, source)) { diagnose(p, tok, "only an integer converts to an index or bound type"); }
            else if check_numeric(check_numeric_value_type(p, source)) && check_numeric(check_numeric_value_type(p, destination)) || source == TYPE_BOOL && check_integer(check_numeric_value_type(p, destination)) ||
               check_integer(check_numeric_value_type(p, source)) && destination == TYPE_BOOL || check_conversion(p, c, left, source, destination) >= 0 {
                result = destination;
            } else if (flags & F_UNSIGNED) != 0 && sk == TY_REF && dk == TY_REF { result = destination; }
            else { diagnose(p, tok, "explicit cast is not defined for these types"); }
            check_copy_roots(c, node, left);
        }
    } else if kind == N_IF { result = check_if(p, c, node, expected); }
    else if kind == N_BLOCK { result = check_block(p, c, node, expected); }
    else if kind == N_MATCH { result = check_match(p, c, node, expected); }
    else if kind == N_LOOP || kind == N_FOR || kind == N_WHILE {
        let returning = c.returning;
        if kind != N_LOOP { c.returning = false; }
        result = check_loop(p, c, node, expected); c.returning = returning;
    }
    else if kind == N_FUNCTION_VALUE {
        if p.nodes[node].symbol < 0 { check_declare(p, c, node, -2); }
        check_prepare_function(p, c, node); result = p.nodes[node].type_id;
        if expected >= 0 && p.types[expected].kind == TY_FN && p.types[expected].first >= 0 {
            var formal = p.nodes[node].first; var context = p.types[expected].first;
            while formal >= 0 && context >= 0 {
                if p.nodes[formal].left < 0 { p.nodes[formal].type_id = p.nodes[context].type_id; }
                formal = p.nodes[formal].next; context = p.nodes[context].next;
            }
            if formal >= 0 || context >= 0 { diagnose(p, tok, "function value parameter count does not match context"); }
        }
    } else if kind == N_RETURN { check_return(p, c, node); result = TYPE_VOID; }
    else if kind == N_BREAK || kind == N_CONTINUE { check_jump(p, c, node); result = TYPE_VOID; }
    else if kind == N_ASSIGN || kind == N_MULTI_ASSIGN { check_assignment(p, c, node); result = TYPE_VOID; }
    else if kind == N_RANGE {
        let l_ty = check_value(p, c, left, -1); let r_ty = check_value(p, c, right, -1);
        if !check_integer(l_ty) || !check_integer(r_ty) { diagnose(p, tok, "range bounds must be integers"); }
        result = check_join_type(p, c, left, check_index_value(p, left, l_ty), right, check_index_value(p, right, r_ty), tok);
    } else if kind == N_RESULT {
        let tuple = check_expression(p, c, left, -1);
        if tuple < 0 || p.types[tuple].kind != TY_TUPLE { diagnose(p, tok, "result projection requires a multi-result producer"); }
        else {
            var part = p.types[tuple].first; var ordinal = 0;
            while part >= 0 && ordinal < integer { part = p.nodes[part].next; ordinal += 1; }
            if part < 0 { diagnose(p, tok, "result projection ordinal is outside the producer's results"); }
            else { result = check_loaded_type(p, p.nodes[part].type_id); check_copy_roots(c, node, left); }
        }
    } else if kind == N_TUPLE {
        let n_first = p.nodes[node].first;
        var child = n_first;
        while child >= 0 { check_value(p, c, child, -1); child = p.nodes[child].next; }
        result = check_tuple(p, n_first);
    } else if kind == N_CONST_FOR || kind == N_CONST_IF { result = check_const_for(p, c, node, expected); }
    else if kind == N_DEFER { check_defer(p, c, node); result = TYPE_VOID; }
    else if kind == N_EMPTY { result = TYPE_VOID; }
    else if kind == N_EXPR_STMT { check_expression(p, c, left, TYPE_VOID); result = TYPE_VOID; }
    else { diagnose(p, tok, "syntax node is not a valid expression"); }
    if check_addressable(p, node) || kind == N_CALL { result = check_plain_value_type(p, result); }
    p.nodes[node].type_id = result as i32;
    check_nonnegative_result(p, c, node, kind, integer, flags, right, third, result);
    if entry_reachable && !c.reachable { p.nodes[node].flags |= F_DIVERGES; }
    if kind != N_FUNCTION_VALUE { p.nodes[node].flags |= F_CHECKED; }
    return result;
}

// Whether two checked paths name the same storage whenever both run under one
// binding of the variable they start from (§3.10, upstream TypeCheck::SamePath).
recursive fn check_same_path(p: Program&, a: i64, b: i64) -> bool {
    var x = a; var y = b;
    while x >= 0 && p.nodes[x].kind == N_UNARY && p.nodes[x].integer == T_MUL { x = p.nodes[x].left; }
    while y >= 0 && p.nodes[y].kind == N_UNARY && p.nodes[y].integer == T_MUL { y = p.nodes[y].left; }
    if x < 0 || y < 0 { return false; }
    let nx: const Node& = p.nodes[x]; let ny: const Node& = p.nodes[y];
    if nx.kind == N_MEMBER || ny.kind == N_MEMBER {
        if nx.kind != N_MEMBER || ny.kind != N_MEMBER { return false; }
        if nx.symbol < 0 || nx.symbol != ny.symbol { return false; }
        let ft = p.nodes[nx.symbol].type_id;
        if ft < 0 || p.types[ft].kind == TY_REF || p.types[ft].kind == TY_SLICE { return false; }
        return check_same_path(p, nx.left, ny.left);
    }
    if nx.kind != N_NAME || ny.kind != N_NAME { return false; }
    if nx.symbol < 0 || nx.symbol != ny.symbol { return false; }
    let s: const Symbol& = p.symbols[nx.symbol];
    if s.type_id < 0 { return false; }
    let sk = p.types[s.type_id].kind;
    return !((s.flags & S_MUTABLE) != 0 && (sk == TY_REF || sk == TY_SLICE));
}
// Lower bound on a sequential array or slice (§3.10, upstream CheckCursorBound).
fn check_cursor_bound(p: Program&, c: Checker&, node: i64, seq_type: i64) {
    let n: const Node& = p.nodes[node];
    let left = n.left; let right = n.right; let flags = n.flags; let tok = n.token;
    let what = if p.types[seq_type].kind == TY_SLICE { "a slice" } else { "an array" };
    if right >= 0 && (flags & F_FROM_END) == 0 && p.nodes[right].kind == N_INTEGER && p.nodes[right].integer == 0 { return; }
    if right >= 0 && (flags & F_FROM_END) == 0 && p.nodes[right].kind == N_NAME && p.nodes[right].symbol >= 0 {
        let idx_sym = p.nodes[right].symbol;
        var li = c.loop_count - 1;
        while li >= 0 {
            let entry = c.loop_stack[li]; li -= 1;
            if entry.function_node != c.function_node { break; }
            if p.nodes[entry.node].kind != N_FOR { continue; }
            let fl: const Node& = p.nodes[entry.node];
            let first_bind = fl.first;
            let idx_bind = if first_bind >= 0 { p.nodes[first_bind].next } else { -1 };
            if idx_bind < 0 || p.nodes[idx_bind].symbol != idx_sym { continue; }
            var iter_ty: i64 = if fl.left >= 0 { p.nodes[fl.left].type_id } else { -1 };
            while iter_ty >= 0 && p.types[iter_ty].kind == TY_REF { iter_ty = p.types[iter_ty].element; }
            if iter_ty < 0 || (p.types[iter_ty].kind != TY_ARRAY && p.types[iter_ty].kind != TY_SLICE) { break; }
            if check_same_path(p, fl.left, left) { return; }
            var msg: u8[>..] = [];
            msg.append(token_text(p, p.nodes[right].token));
            msg.append(" is the index of a loop over another sequence, or over one named through a `var` slice or reference, a slice or reference field or an element, which the loop's body could re-point: ");
            msg.append(what);
            msg.append(" of variable-size elements is sliced from an index only by its own loop, through a path of variables and fields that stay put (§3.10)");
            diagnose(p, tok, msg); return;
        }
    }
    var msg: u8[>..] = [];
    msg.append(what);
    msg.append(" of variable-size elements is sliced from an index other than 0 only at the index of a `for` over it, in that loop's own body, where the loop's cursor is the element; any other lower bound walks every element before it (§3.10)");
    diagnose(p, tok, msg);
}
// edge is a delta since the loop's mark: its old state is the loop entry's.
fn check_loop_backedge(p: Program&, c: Checker&, node: i64, edge: CheckSpan, weakened: CheckList&) {
    for at in edge.first..edge.first + edge.count {
        let flow = c.flow_work[at]; let symbol = c.variables[flow.variable].symbol;
        if !flow.old_maybeassigned && flow.maybeassigned && (p.symbols[symbol].flags & S_MUTABLE) == 0 {
            diagnose(p, p.nodes[node].token, "let binding may already be assigned on a loop backedge");
        }
        if flow.old_narrowed >= 0 && !check_same_type(p, flow.old_narrowed, flow.narrowed) {
            check_list_push(c, weakened, symbol);
        }
    }
}
recursive fn check_collect_break_values(p: Program&, c: Checker&, node: i64, target: i64, values: CheckList&, divergence_flags: bool = false) {
    if node < 0 { return; } let n = p.nodes[node];
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT { return; }
    if n.kind == N_BREAK && n.symbol == target {
        if n.left >= 0 {
            if divergence_flags && (p.nodes[n.left].flags & F_DIVERGES) != 0 { return; }
            if !divergence_flags && check_bottom(p, n.left) { return; }
        }
        check_list_push(c, values, n.left); return;
    }
    var child = n.first;
    while child >= 0 { check_collect_break_values(p, c, child, target, values, divergence_flags); child = p.nodes[child].next; }
    check_collect_break_values(p, c, n.left, target, values, divergence_flags);
    check_collect_break_values(p, c, n.right, target, values, divergence_flags);
    if n.kind != N_CALL { check_collect_break_values(p, c, n.third, target, values, divergence_flags); }
}
recursive fn check_join_literal(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; } let n = p.nodes[node];
    if check_bottom(p, node) { return true; }
    if n.kind == N_LOOP || n.kind == N_BLOCK && (n.flags & F_EARLY) != 0 {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { check_list_push(c, values, n.last); }
        if values.count == 0 { return false; }
        for index in 0..values.count { if !check_join_literal(p, c, check_list_at(c, values, index), depth + 1) { return false; } }
        return true;
    }
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_join_literal(p, c, n.last, depth + 1); }
    if n.kind == N_IF && n.third >= 0 { return check_join_literal(p, c, n.right, depth + 1) && check_join_literal(p, c, n.third, depth + 1); }
    if n.kind == N_MATCH && n.first >= 0 {
        var arm = n.first;
        while arm >= 0 { if !check_join_literal(p, c, p.nodes[arm].right, depth + 1) { return false; } arm = p.nodes[arm].next; }
        return true;
    }
    return check_integer_constants(p, c, node) || check_float_literal_tree(p, node, 0);
}
fn check_join_break_values(p: Program&, c: Checker&, node: i64, inputs: CheckList, tail: i64, tail_reachable: bool, tail_type: i64, expected: i64, adapt: bool = true) -> i64 {
    if expected == TYPE_VOID { return TYPE_VOID; }
    var values = inputs;
    if tail_reachable { check_list_push(c, values, tail); }
    var result = -1; var anchor = -1; var literal = true; var integer_constants = true;
    p.nodes[node].flags &= ~F_ARRAY_JOIN;
    for index in 0..values.count {
        let value = check_list_at(c, values, index); var ty = TYPE_VOID;
        if value >= 0 { ty = p.nodes[value].type_id; }
        else if tail_reachable && index == values.count - 1 { ty = tail_type; }
        let adaptable = check_join_literal(p, c, value);
        let integer_constant = adaptable && check_integer(check_numeric_value_type(p, ty)) && check_conversion(p, c, value, ty, TYPE_I64) >= 0;
        let previous = result;
        if index == 0 {
            result = ty; anchor = value;
            if value >= 0 { p.nodes[node].flags |= p.nodes[value].flags & F_ARRAY_JOIN; }
        }
        else if integer_constants && integer_constant {
            if !check_same_type(p, result, ty) { result = TYPE_I64; }
        }
        else if !literal && adaptable && (p.nodes[node].flags & F_ARRAY_JOIN) == 0 { result = check_join_type(p, c, value, ty, anchor, result, p.nodes[node].token, false, node); }
        else { result = check_join_type(p, c, anchor, result, value, ty, p.nodes[node].token, false, node); }
        if index > 0 && result >= 0 && result != previous {
            var fits = true;
            for prior in 0..index + 1 {
                let earlier = check_list_at(c, values, prior);
                if earlier < 0 || check_conversion(p, c, earlier, p.nodes[earlier].type_id, result) < 0 { fits = false; break; }
            }
            if !fits {
                result = previous;
                if result < 0 || value < 0 || check_conversion(p, c, value, ty, result) < 0 {
                    diagnose(p, p.nodes[node].token, "control-flow branches produce incompatible types"); return -1;
                }
            }
        }
        if !adaptable { anchor = value; }
        else if literal && (result == ty || anchor < 0) { anchor = value; }
        literal = literal && adaptable;
        integer_constants = integer_constants && integer_constant;
    }
    // A merged constant no longer retains one named initializer chain.
    if adapt && values.count > 1 && integer_constants {
        for index in 0..values.count { check_rely_named(p, c, check_list_at(c, values, index)); }
    }
    if expected >= 0 && expected != TYPE_VOID { result = expected; }
    if expected >= 0 && p.types[expected].kind == TY_SLICE { p.nodes[node].flags &= ~F_ARRAY_JOIN; }
    if adapt && result >= 0 && result != TYPE_VOID && (p.nodes[node].flags & F_ARRAY_JOIN) == 0 {
        if p.types[result].kind == TY_SLICE || p.types[result].kind == TY_REF { p.nodes[node].flags |= F_REFERENCE_CONTEXT; }
        for index in 0..values.count {
            let value = check_list_at(c, values, index);
            if value < 0 { diagnose(p, p.nodes[node].token, "value-producing construct has a valueless exit"); }
            else { check_expect(p, c, value, p.nodes[value].type_id, result); check_copy_roots(c, node, value); }
        }
    }
    return result;
}
recursive fn check_loop(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_kind = p.nodes[node].kind; let n_left = p.nodes[node].left; let n_right = p.nodes[node].right;
    let n_first = p.nodes[node].first; let n_tok = p.nodes[node].token;
    let saved = check_enter(c, c.function_node); let exit_start = c.exit_work.len;
    p.nodes[node].scope = c.scope as i32;
    var mark = check_flow_mark(c);
    let li = c.loop_count;
    if n_kind == N_WHILE { check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); }
    if n_kind == N_WHILE { check_condition(p, c, n_left); }
    var sequence = false;
    if n_kind == N_FOR {
        let source = check_single_expression(p, c, n_left); var element = TYPE_I64; var sequence_type = -1;
        if source >= 0 {
            var ty = source;
            while ty >= 0 && p.types[ty].kind == TY_REF {
                if (p.types[ty].flags & TF_OPTIONAL) != 0 { diagnose(p, n_tok, "optional count must be narrowed before iteration"); }
                ty = p.types[ty].element;
            }
            if p.nodes[n_left].kind == N_RANGE || check_integer(check_numeric_value_type(p, ty)) {
                element = check_numeric_value_type(p, ty);
                if p.types[ty].kind == TY_INT && p.types[ty].index_type >= 0 {
                    var index_type = p.types[ty]; index_type.flags &= ~F_BOUND_TYPE; element = intern_type(p, index_type);
                }
            }
            else if p.types[ty].kind == TY_ARRAY || p.types[ty].kind == TY_SLICE { element = p.types[ty].element; sequence = true; sequence_type = ty; }
            else { diagnose(p, n_tok, "for source must be a range, integer count, array or slice"); element = -1; }
        }
        var binding = n_first; var index = 0;
        while binding >= 0 {
            var ty = element;
            if index > 0 { ty = TYPE_I64; }
            let annotation = check_resolve_type(p, c, p.nodes[binding].left);
            if annotation >= 0 {
                if !check_integer(check_numeric_value_type(p, annotation)) { diagnose(p, p.nodes[binding].token, "for binding annotation requires an integer type"); }
                if index == 0 && sequence { diagnose(p, p.nodes[binding].token, "array elements bind at their element type"); }
                else if index > 0 && !sequence { diagnose(p, p.nodes[binding].token, "range and count indexes always bind as i64"); }
                else {
                    ty = annotation;
                    if index == 0 {
                        var bound = n_left;
                        if p.nodes[n_left].kind == N_RANGE { check_value(p, c, p.nodes[n_left].left, annotation); bound = p.nodes[n_left].right; }
                        let end = check_constant(p, c, bound, 0);
                        let canonical = check_numeric_value_type(p, annotation);
                        let past_end = end.valid && check_integer_bits(canonical) < 64 && end.value == check_max(canonical) + 1;
                        if !past_end { check_value(p, c, bound, annotation); }
                    } else {
                        var maximum_index = 281474976710655;
                        if sequence_type >= 0 && p.types[sequence_type].kind == TY_ARRAY && p.types[sequence_type].count >= 0 {
                            maximum_index = p.types[sequence_type].count - 1;
                        }
                        if maximum_index > check_max(check_numeric_value_type(p, annotation)) { diagnose(p, p.nodes[binding].token, "index binding type cannot hold every sequence index"); }
                    }
                }
            }
            var byref = (p.nodes[binding].flags & F_REFERENCE) != 0;
            if index == 0 && sequence && check_size_class(p, element, 0) != 0 { byref = true; p.nodes[binding].flags |= F_REFERENCE; }
            if byref {
                if index > 0 || !sequence { diagnose(p, p.nodes[binding].token, "reference iteration requires array or slice elements"); }
                if ty >= 0 && p.types[ty].kind != TY_REF {
                    var flags = 0;
                    if check_argument_readonly(p, c, n_left, sequence_type) || p.types[ty].storage == 1 { flags |= TF_CONST; }
                    ty = check_type(p, TY_REF, ty, 0, -1, flags);
                }
            }
            if ty >= 0 && p.types[ty].kind == TY_REF && p.types[ty].length_storage >= 0 && p.types[ty].pool < 0 && check_readonly(p, c, n_left) { ty = check_const_type(p, ty); }
            ty = check_loaded_type(p, ty);
            p.nodes[binding].type_id = ty as i32;
            let symbol = check_declare(p, c, binding, c.scope); p.symbols[symbol].type_id = ty;
            let vi = check_variable_index(c, symbol); check_set_assigned(c, vi, true, true);
            // The copied sequence element slot is immutable; range/count loop
            // variables and index bindings are writable local copies.
            c.variables[vi].readonly = sequence && index == 0 && (p.nodes[binding].flags & F_REFERENCE) == 0;
            if (p.nodes[binding].flags & F_REFERENCE) != 0 {
                check_add_root(c, -symbol - 10, check_place_root(p, n_left), 1);
            }
            index += 1; binding = p.nodes[binding].next;
        }
        mark = check_flow_mark(c);
    }
    if n_kind != N_WHILE { check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); }
    var entry = check_flow_mark(c);
    if n_kind == N_WHILE { check_narrow_condition(p, c, n_left, true); }
    let returning = c.returning; c.returning = false;
    check_expression(p, c, n_right, TYPE_VOID); c.returning = returning;
    if c.reachable { check_flow_exit(c, node, mark, true); }
    var weakened = CheckList {};
    for index in exit_start..c.exit_work.len {
        let edge = c.exit_work[index];
        if edge.target == node && edge.backedge { check_loop_backedge(p, c, node, edge.flow, weakened); }
    }
    if weakened.count > 0 {
        check_flow_undo(c, entry); check_flow_close(c, entry);
        for index in 0..weakened.count { let symbol = check_list_at(c, weakened, index); check_set_narrowed(c, check_variable_index(c, symbol), -1); }
        c.reachable = true;
        var bindings = CheckList {};
        if n_kind == N_WHILE {
            let condition = check_clone(p, c, n_left, bindings); p.nodes[node].left = condition as i32;
            check_condition(p, c, condition);
        } else if n_kind == N_FOR && sequence {
            var base = n_left;
            while base >= 0 && (p.nodes[base].kind == N_UNARY || p.nodes[base].kind == N_MEMBER || p.nodes[base].kind == N_INDEX || p.nodes[base].kind == N_SLICE || p.nodes[base].kind == N_CAST) {
                base = p.nodes[base].left;
            }
            if base >= 0 && p.nodes[base].kind == N_NAME && p.nodes[base].symbol >= 0 {
                let bsym = p.nodes[base].symbol;
                for wi in 0..weakened.count {
                    if check_list_at(c, weakened, wi) == bsym {
                        diagnose(p, p.nodes[n_left].token, "optional value must be narrowed (if/guard/assert) before use");
                        break;
                    }
                }
            }
        }
        entry = check_flow_mark(c);
        if n_kind == N_WHILE { check_narrow_condition(p, c, p.nodes[node].left, true); }
        let body = check_clone(p, c, n_right, bindings); p.nodes[node].right = body as i32;
        c.returning = false; check_expression(p, c, body, TYPE_VOID); c.returning = returning;
    }
    let loop_state = c.loop_stack[li]; c.loop_count -= 1;
    check_flow_undo(c, entry); check_flow_close(c, entry);
    var fallthrough = n_kind != N_LOOP;
    if n_kind == N_WHILE { let condition = check_constant(p, c, n_left, 0); if condition.valid && condition.value != 0 { fallthrough = false; } }
    let reach = check_join_control_exits(p, c, node, exit_start, fallthrough, mark); c.reachable = reach;
    check_exits_consume(c, exit_start, node); check_flow_close(c, mark);
    c.scope = saved;
    if n_kind == N_LOOP && loop_state.breaks {
        var values = CheckList {}; check_collect_break_values(p, c, node, node, values);
        return check_join_break_values(p, c, node, values, -1, false, -1, expected);
    }
    return TYPE_VOID;
}
recursive fn check_jump(p: Program&, c: Checker&, node: i64) {
    let n = p.nodes[node]; var li = c.loop_count - 1;
    while li >= 0 {
        let target = c.loop_stack[li];
        if target.function_node == c.function_node && (p.nodes[target.node].flags & F_NONLOCAL) != 0 &&
           p.nodes[target.node].kind == N_BLOCK {
            if n.kind == N_CONTINUE { diagnose(p, n.token, "continue cannot cross a const for expansion boundary"); }
            else { diagnose(p, n.token, "break cannot cross a const for expansion boundary"); }
            return;
        }
        // A defer body runs at its block's exits; it cannot exit anything itself.
        if target.function_node == c.function_node && p.nodes[target.node].kind == N_DEFER {
            if n.kind == N_BREAK { diagnose(p, n.token, "break cannot leave a defer body (§6.6)"); }
            else { diagnose(p, n.token, "continue cannot leave a defer body (§6.6)"); }
            return;
        }
        if target.function_node == c.function_node &&
           (n.kind != N_CONTINUE || (p.nodes[target.node].flags & F_EARLY) == 0) { break; }
        li -= 1;
    }
    if li < 0 { diagnose(p, n.token, "break or continue has no enclosing target in this function"); return; }
    let target = c.loop_stack[li]; p.nodes[node].symbol = target.node as i32;
    if n.kind == N_BREAK {
        var ty = TYPE_VOID;
        if n.left >= 0 {
            // A prior exit's array or slice does not decide whether later
            // exits copy a value or borrow storage. Join them after discovery.
            var expected = target.expected;
            if expected < 0 && target.result >= 0 &&
               p.types[target.result].kind != TY_ARRAY && p.types[target.result].kind != TY_SLICE { expected = target.result; }
            let returning = c.returning; c.returning = target.returning;
            ty = check_value(p, c, n.left, expected, c.tuple_context); c.returning = returning;
            if expected < 0 { ty = check_index_value(p, n.left, ty); }
        }
        if p.nodes[target.node].kind != N_LOOP && (p.nodes[target.node].flags & F_EARLY) == 0 && n.left >= 0 {
            diagnose(p, n.token, "only loop expressions and early blocks accept a break value");
        }
        if c.reachable {
            var values = c.loop_stack[li].values; check_list_push(c, values, n.left); c.loop_stack[li].values = values;
            if target.result >= 0 || !check_join_literal(p, c, n.left) {
                let jres = check_join_break_values(p, c, target.node, values, -1, false, -1, target.expected, false);
                c.loop_stack[li].result = jres;
            }
            c.loop_stack[li].breaks = true;
            check_flow_exit(c, target.node, target.mark);
            if n.left >= 0 { check_copy_roots(c, target.node, n.left); }
        }
    } else if c.reachable {
        check_flow_exit(c, target.node, target.mark, true);
    }
    c.reachable = false;
}
struct CheckInterval {
    low: i64, high: i64, next: i64 = -1,
    token_first: i64 = -1, token_last: i64 = -1, literal: bool = false,
}
fn check_interval_covered(c: Checker&, intervals: CheckList&, low: i64, high: i64) -> bool {
    var reached = low; var started = false; var progress = true;
    while progress {
        progress = false;
        for index in 0..intervals.count {
            let interval = check_interval_at(c, intervals, index);
            if !started {
                if interval.low <= low && interval.high >= low { reached = interval.high; started = true; progress = true; }
            } else if reached < high && interval.low <= reached + 1 && interval.high > reached {
                reached = interval.high; progress = true;
            }
            if started && reached >= high { return true; }
        }
    }
    return false;
}
recursive fn check_pattern_literal(p: Program&, node: i64) -> bool {
    let n = p.nodes[node];
    if n.kind == N_INTEGER { return true; }
    if n.kind == N_UNARY && n.integer == T_MINUS { return p.nodes[n.left].kind == N_INTEGER; }
    if n.kind == N_RANGE { return check_pattern_literal(p, n.left) && check_pattern_literal(p, n.right); }
    return false;
}
recursive fn check_pattern_first(p: Program&, node: i64) -> i64 {
    let n = p.nodes[node];
    if n.kind == N_RANGE { return check_pattern_first(p, n.left); }
    if n.kind == N_NAME && n.aux > 1 { return n.integer; }
    return n.token;
}
recursive fn check_pattern_last(p: Program&, node: i64) -> i64 {
    let n = p.nodes[node];
    if n.kind == N_RANGE { return check_pattern_last(p, n.right); }
    if n.kind == N_UNARY { return check_pattern_last(p, n.left); }
    return n.token;
}
fn check_pattern_spelling(p: Program&, first: i64, last: i64, previous: CheckInterval) -> bool {
    if last - first != previous.token_last - previous.token_first { return false; }
    for offset in 0..last - first + 1 { if !same_name(p, first + offset, previous.token_first + offset) { return false; } }
    return true;
}
recursive fn check_tail_contains(p: Program&, node: i64, target: i64) -> bool {
    if node < 0 { return false; }
    if node == target { return true; }
    let n = p.nodes[node];
    if n.kind == N_BLOCK && (n.flags & F_TAIL) != 0 { return check_tail_contains(p, n.last, target); }
    if n.kind == N_IF { return check_tail_contains(p, n.right, target) || check_tail_contains(p, n.third, target); }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 { if p.nodes[arm].kind == N_ARM && check_tail_contains(p, p.nodes[arm].right, target) { return true; } arm = p.nodes[arm].next; }
    }
    return false;
}
recursive fn check_valueless_tail(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n = p.nodes[node];
    if n.kind == N_FOR || n.kind == N_WHILE { return true; }
    if n.kind == N_IF { return n.third < 0 || check_valueless_tail(p, n.right) || check_valueless_tail(p, n.third); }
    if n.kind == N_BLOCK {
        if (n.flags & F_TAIL) == 0 { return true; }
        return check_valueless_tail(p, n.last);
    }
    if n.kind == N_MATCH {
        var arm = n.first;
        while arm >= 0 {
            if p.nodes[arm].kind == N_ARM && check_valueless_tail(p, p.nodes[arm].right) || p.nodes[arm].kind == N_CONST_IF && check_valueless_tail(p, arm) { return true; }
            arm = p.nodes[arm].next;
        }
    }
    // Conditions are not evaluated here: every branch's arms count, as a
    // runtime if's branches do.
    if n.kind == N_CONST_IF { return check_valueless_tail(p, n.right) || check_valueless_tail(p, n.third); }
    return false;
}
recursive fn check_match(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n = p.nodes[node]; let returning = c.returning; c.returning = false;
    var source = check_value(p, c, n.left, -1); c.returning = returning;
    if source >= 0 && p.types[source].kind == TY_REF && (p.types[source].flags & TF_OPTIONAL) != 0 { diagnose(p, n.token, "optional reference must be narrowed before matching"); }
    while source >= 0 && p.types[source].kind == TY_REF { source = p.types[source].element; }
    p.nodes[node].aux = source as i32;
    if source < 0 { return -1; }
    let enum_match = p.types[source].kind == TY_ENUM;
    if !enum_match && !check_integer(source) && source != TYPE_BOOL { diagnose(p, n.token, "match requires an integer, bool or enum"); }
    if enum_match { check_layout_nominal(p, c, source); }
    check_expand_children(p, c, node);
    if p.nodes[node].first < 0 { diagnose(p, n.token, "match has no arms: its const for generated none"); }
    var arm_expected = expected; var statement = expected == TYPE_VOID;
    if expected < 0 && c.function_node >= 0 && check_tail_contains(p, p.nodes[c.function_node].right, node) {
        var arm = p.nodes[node].first;
        while arm >= 0 { if p.nodes[arm].kind == N_ARM && check_valueless_tail(p, p.nodes[arm].right) { statement = true; } arm = p.nodes[arm].next; }
        if statement { arm_expected = TYPE_VOID; }
    }
    let mark = check_flow_mark(c);
    var branches = CheckList {}; var any_reachable = false;
    var result = -1; var result_node = -1; var div_result = -1; var div_node = -1; var wildcard = false;
    var intervals = CheckList {}; var tags = CheckList {};
    var arm = p.nodes[node].first;
    while arm >= 0 {
        let a = p.nodes[arm];
        if a.kind != N_ARM { diagnose(p, a.token, "match expansion did not produce an arm"); arm = a.next; continue; }
        check_flow_undo(c, mark); c.reachable = true;
        let saved = check_enter(c, c.function_node);
        p.nodes[arm].scope = c.scope as i32;
        let pattern = p.nodes[a.left];
        if wildcard { diagnose(p, a.token, "match arm is unreachable after the wildcard"); }
        if (pattern.flags & F_DEFAULT) != 0 && a.third < 0 { wildcard = true; }
        var arm_intervals = CheckList {}; var arm_tags = CheckList {};
        var item = pattern.first; var payload = -1;
        while item >= 0 {
            let pat = p.nodes[item];
            if node_expansion_binding(p, item) == -2 { diagnose(p, pat.token, "const for binding is not a variant pattern"); }
            if !enum_match && pat.type_id >= 0 && p.types[pat.type_id].kind == TY_STRUCT && p.types[pat.type_id].pool >= 0 { diagnose(p, pat.token, "const for variant pattern requires its enum as the scrutinee"); }
            if enum_match {
                if pat.type_id >= 0 && p.types[pat.type_id].kind == TY_STRUCT && p.types[pat.type_id].pool >= 0 && p.types[p.types[pat.type_id].pool].declaration != p.types[source].declaration { diagnose(p, pat.token, "const for variant pattern belongs to a different enum type"); }
                var variant = p.types[source].first;
                while variant >= 0 { if same_name(p, p.nodes[variant].token, pat.token) { break; } variant = p.nodes[variant].next; }
                if variant < 0 {
                    var msg: u8[>..] = [];
                    msg.append("match pattern names no variant of this enum: `");
                    diag_append_type(p, source, msg);
                    msg.append("` has no variant `"); msg.append(token_text(p, pat.token)); msg.push('`');
                    diag_suggest_member(p, p.types[source].first, token_text(p, pat.token), "variants", msg);
                    diagnose(p, pat.token, msg);
                }
                else {
                    let tag = p.nodes[variant].integer;
                    for previous_index in 0..tags.count { let previous = check_list_at(c, tags, previous_index); if previous == tag { diagnose(p, pat.token, "duplicate enum match pattern"); } }
                    for previous_index in 0..arm_tags.count { if check_list_at(c, arm_tags, previous_index) == tag { diagnose(p, pat.token, "enum variant is listed twice in one arm"); } }
                    check_list_push(c, arm_tags, tag); p.nodes[item].symbol = variant as i32; p.nodes[item].integer = tag;
                    p.nodes[item].type_id = source as i32; p.nodes[item].flags |= F_CHECKED;
                    payload = p.nodes[variant].type_id;
                }
            } else {
                check_constant_names(p, c, item);
                var low = check_width_constant(p, c, item, source); if !low.valid { low = check_constant(p, c, item, 0); } var high = low;
                if pat.kind == N_RANGE {
                    low = check_width_constant(p, c, pat.left, source); if !low.valid { low = check_constant(p, c, pat.left, 0); }
                    high = check_width_constant(p, c, pat.right, source); if !high.valid { high = check_constant(p, c, pat.right, 0); }
                }
                if !low.valid || !high.valid { diagnose(p, pat.token, "match pattern must be a constant integer or range"); }
                else {
                    let emitted_low = low.value; let emitted_high = high.value;
                    let token_first = check_pattern_first(p, item); let token_last = check_pattern_last(p, item);
                    let literal = check_pattern_literal(p, item);
                    if source == TYPE_U64 { low.value = low.value ^ -9223372036854775808; high.value = high.value ^ -9223372036854775808; }
                    if check_integer(source) && source != TYPE_U64 && (low.value < check_min(source) || high.value > check_max(source)) {
                        diagnose(p, pat.token, "match pattern is outside the scrutinee type");
                    }
                    var valid = low.value <= high.value;
                    if pat.kind == N_RANGE && (pat.flags & F_INCLUSIVE) == 0 {
                        valid = low.value < high.value;
                        if valid { high.value -= 1; }
                    }
                    if !valid { diagnose(p, pat.token, "empty range in match pattern"); }
                    else {
                        if check_interval_covered(c, intervals, low.value, high.value) { diagnose(p, pat.token, "match pattern never matches: earlier arms cover all of its values"); }
                        for previous_index in 0..arm_intervals.count {
                            let previous = check_interval_at(c, arm_intervals, previous_index);
                            if low.value <= previous.high && previous.low <= high.value {
                                if check_pattern_spelling(p, token_first, token_last, previous) { diagnose(p, pat.token, "match pattern is listed twice in one arm"); }
                                else if literal && previous.literal { diagnose(p, pat.token, "literal match patterns overlap within one arm"); }
                            }
                        }
                        check_interval_push(c, arm_intervals, CheckInterval { low: low.value, high: high.value,
                            token_first: token_first, token_last: token_last, literal: literal });
                    }
                    if pat.kind == N_RANGE {
                        p.nodes[pat.left].kind = N_INTEGER as i32; p.nodes[pat.left].integer = emitted_low; p.nodes[pat.left].type_id = source as i32;
                        p.nodes[pat.right].kind = N_INTEGER as i32; p.nodes[pat.right].integer = emitted_high; p.nodes[pat.right].type_id = source as i32;
                    } else { p.nodes[item].kind = N_INTEGER as i32; p.nodes[item].integer = emitted_low; }
                    p.nodes[item].type_id = source as i32; p.nodes[item].flags |= F_CHECKED;
                }
            }
            item = pat.next;
        }
        if a.third < 0 {
            for index in 0..arm_intervals.count { check_interval_push(c, intervals, check_interval_at(c, arm_intervals, index)); }
            for index in 0..arm_tags.count { check_list_push(c, tags, check_list_at(c, arm_tags, index)); }
        }
        if pattern.left >= 0 {
            let binder = pattern.left;
            if !enum_match || payload < 0 { diagnose(p, pattern.token, "payload binding requires one enum variant pattern"); }
            else {
                var ty = payload;
                let intrinsic = (p.nodes[binder].flags & (F_REFERENCE | F_SYNTHETIC)) == (F_REFERENCE | F_SYNTHETIC) && c.function_node >= 0 && (p.nodes[c.function_node].flags & (F_SYNTHETIC | F_FORMAT_RAW)) == (F_SYNTHETIC | F_FORMAT_RAW);
                if check_size_class(p, payload, 0) == 2 && !intrinsic { diagnose(p, pattern.token, "binding a resizable enum payload is unsupported"); }
                if (p.nodes[binder].flags & F_REFERENCE) != 0 {
                    if (p.types[source].flags & F_VARIABLE_MODE) == 0 { diagnose(p, pattern.token, "fixed-mode enum payloads cannot bind by reference"); }
                    if check_size_class(p, source, 0) == 2 && !intrinsic { diagnose(p, pattern.token, "resizable enum payloads cannot bind by reference"); }
                    ty = check_type(p, TY_REF, payload, 0, -1, 0);
                }
                p.nodes[binder].type_id = ty as i32;
                let symbol = check_declare(p, c, binder, c.scope); p.symbols[symbol].type_id = ty;
                let vi = check_variable_index(c, symbol); check_set_assigned(c, vi, true, true);
                c.variables[vi].readonly = (p.nodes[binder].flags & F_REFERENCE) == 0;
                if (p.nodes[binder].flags & F_REFERENCE) != 0 { check_add_root(c, -symbol - 10, check_place_root(p, n.left), 1); }
            }
        }
        if a.third >= 0 { check_condition(p, c, a.third); }
        var ty = TYPE_VOID;
        if statement { check_expression(p, c, a.right, TYPE_VOID); }
        else {
            ty = check_value(p, c, a.right, arm_expected, c.tuple_context);
            if !c.reachable && ty < 0 && p.nodes[a.right].type_id >= 0 { ty = p.nodes[a.right].type_id; }
        }
        if c.reachable {
            if result_node < 0 { p.nodes[node].flags |= p.nodes[a.right].flags & F_ARRAY_JOIN; }
            result = check_join_type(p, c, result_node, result, a.right, ty, n.token, true, node); result_node = a.right;
            var branch = CheckSpan {}; check_flow_delta(c, mark, branch);
            check_list_push(c, branches, branch.first); check_list_push(c, branches, branch.count);
            any_reachable = true;
        } else if !statement && ty >= 0 && ty != TYPE_VOID {
            div_result = check_join_type(p, c, div_node, div_result, a.right, ty, n.token, false, node); div_node = a.right;
        }
        check_copy_roots(c, node, a.right);
        c.scope = saved; arm = a.next;
    }
    var exhaustive = wildcard;
    if enum_match && tags.count == p.types[source].count { exhaustive = true; }
    // Integer patterns always retain an explicit default arm, including a
    // complete finite-width partition. Enum wildcards may be empty after
    // specialization and remain valid generic code.
    if !exhaustive {
        var msg: u8[>..] = [];
        msg.append("match does not cover every possible value");
        if enum_match {
            var v = p.types[source].first; var missing: i64 = 0;
            while v >= 0 {
                let tag = p.nodes[v].integer;
                var covered = false;
                for ti in 0..tags.count {
                    if check_list_at(c, tags, ti) == tag { covered = true; break; }
                }
                if !covered {
                    if missing == 0 { msg.append(": missing variant(s): "); }
                    else if missing < 8 { msg.append(", "); }
                    if missing < 8 {
                        msg.push('`'); msg.append(token_text(p, p.nodes[v].token)); msg.push('`');
                    }
                    missing += 1;
                }
                v = p.nodes[v].next;
            }
            if missing > 8 {
                msg.append(", ... ("); msg.format(missing - 8); msg.append(" more)");
            }
            msg.append("\n  help: add the missing arm(s) or a wildcard `_ => ...`");
        } else {
            msg.append("\n  help: integer match requires a wildcard arm `_ => ...`");
        }
        diagnose(p, n.token, msg);
    }
    if any_reachable {
        // Meet the reachable arms' states from the state before the match.
        check_flow_undo(c, mark);
        c.flow_clock += 1; let tag = c.flow_clock; let join_start = c.flow_join.len;
        for index in 0..branches.count / 2 {
            let branch = CheckSpan { first: check_list_at(c, branches, 2 * index), count: check_list_at(c, branches, 2 * index + 1) };
            check_join_delta(p, c, tag, branch, true);
        }
        check_join_finish(p, c, join_start, branches.count / 2);
    }
    check_flow_close(c, mark); c.reachable = any_reachable;
    if statement { return TYPE_VOID; }
    if !any_reachable && result < 0 && div_result >= 0 { result = div_result; }
    if result >= 0 && p.types[result].kind == TY_SLICE && (p.nodes[node].flags & F_ARRAY_JOIN) == 0 {
        p.nodes[node].flags |= F_REFERENCE_CONTEXT;
        var expanded_arm = p.nodes[node].first;
        while expanded_arm >= 0 {
            let body = p.nodes[expanded_arm].right;
            check_expect(p, c, body, p.nodes[body].type_id, result);
            check_copy_roots(c, node, body);
            expanded_arm = p.nodes[expanded_arm].next;
        }
    }
    return result;
}
recursive fn check_return(p: Program&, c: Checker&, node: i64) {
    let returning = c.returning; c.returning = true;
    check_return_value(p, c, node); c.returning = returning;
}
recursive fn check_return_value(p: Program&, c: Checker&, node: i64) {
    let n_tok = p.nodes[node].token; let n_flags = p.nodes[node].flags;
    let n_left = p.nodes[node].left; let n_first = p.nodes[node].first;
    var target = c.function_node;
    if c.default_body { diagnose(p, n_tok, "return is only valid inside a function"); return; }
    // A return written in a defer body, or in a function value written in
    // one, would leave the body (a function value's own tail is no exit).
    if c.defer_bodies > 0 && (n_flags & F_IMPLICIT_RETURN) == 0 && check_in_defer_body(p, c) {
        diagnose(p, n_tok, "return cannot leave a defer body (§6.6)"); return;
    }
    if target >= 0 && p.nodes[target].kind == N_FUNCTION_VALUE && (n_flags & F_IMPLICIT_RETURN) == 0 && n_left < 0 {
        let function_symbol = p.nodes[target].symbol;
        target = -1;
        if function_symbol >= 0 { target = p.symbols[function_symbol].owner; }
        while target >= 0 && p.nodes[target].kind == N_FUNCTION_VALUE {
            let owner_symbol = p.nodes[target].symbol;
            if owner_symbol < 0 { break; }
            target = p.symbols[owner_symbol].owner;
        }
        if target != c.function_node { p.nodes[c.function_node].flags |= F_NONLOCAL; }
    }
    if target < 0 { diagnose(p, n_tok, "return is only valid inside a function"); return; }
    if n_left >= 0 {
        target = -1;
        let functions = check_lookup_name(p, c, n_left, S_FUNCTION | S_BUILTIN);
        var i = c.checking_count - 1;
        while i >= 0 && target < 0 {
            let fnnode = c.checking[i].function_node; var candidate = functions;
            while candidate >= 0 {
                let symbol: const Symbol& = p.symbols[candidate];
                if (symbol.flags & S_FUNCTION) != 0 && p.nodes[fnnode].kind == N_FUNCTION &&
                   check_function_declaration(p, fnnode) == check_function_declaration(p, symbol.node) { target = fnnode; break; }
                candidate = symbol.next;
            }
            i -= 1;
        }
        if target < 0 { diagnose(p, n_tok, "nonlocal return does not name an active enclosing function"); return; }
        if target != c.function_node { p.nodes[c.function_node].flags |= F_NONLOCAL; }
    }
    let symbol = p.nodes[target].symbol; p.nodes[node].symbol = symbol;
    if target != c.function_node {
        p.nodes[node].flags |= F_NONLOCAL;
        var index = c.checking_count - 1;
        while index >= 0 && c.checking[index].function_node != target { check_add_need(p, c, c.checking[index].function_node, target); index -= 1; }
    }
    var expected = c.result_type;
    if target != c.function_node { expected = p.types[p.nodes[target].type_id].element; }
    var expected_part = -1;
    if expected >= 0 && p.types[expected].kind == TY_TUPLE { expected_part = p.types[expected].first; }
    var forward_tuple = false;
    let single_return = n_first >= 0 && p.nodes[n_first].next < 0;
    if single_return {
        let saved = c.tuple_context; c.tuple_context = expected < 0 || p.types[expected].kind == TY_TUPLE;
        let value_type = check_expression(p, c, n_first, expected); c.tuple_context = saved;
        if !c.reachable { return; }
        if value_type >= 0 && p.types[value_type].kind == TY_TUPLE && (expected < 0 || p.types[expected].kind == TY_TUPLE) { forward_tuple = true; expected_part = -1; }
    }
    var converted_first = -1; var converted_last = -1;
    var value = n_first; var index = 0;
    while value >= 0 {
        var destination = expected;
        if expected_part >= 0 { destination = p.nodes[expected_part].type_id; }
        if expected >= 0 && p.types[expected].kind == TY_TUPLE && expected_part < 0 && !forward_tuple { destination = -1; }
        // Result annotations fix shape; read-only provenance remains part of
        // this specialization's actual result and follows it to callers.
        if destination >= 0 && (p.types[destination].kind == TY_REF || p.types[destination].kind == TY_SLICE) {
            check_expression(p, c, value, -1);
            if check_readonly(p, c, value) {
                destination = check_const_type(p, destination);
                if expected_part >= 0 { p.nodes[expected_part].type_id = destination as i32; }
                else {
                    expected = destination;
                    p.types[p.nodes[target].type_id].element = destination; type_reindex(p, p.nodes[target].type_id);
                    if target == c.function_node { c.result_type = destination; }
                }
            }
        }
        var ty = check_value(p, c, value, destination, forward_tuple);
        if !c.reachable { return; }
        if destination < 0 { ty = check_inferred_result(p, c, value, target); }
        let converted = new_node(p, N_TYPE_ARG, p.nodes[value].token); p.nodes[converted].type_id = ty as i32;
        if converted_first < 0 { converted_first = converted; } else { p.nodes[converted_last].next = converted as i32; }
        converted_last = converted;
        if expected_part >= 0 { expected_part = p.nodes[expected_part].next; }
        if ty >= 0 && check_contains_refs(p, ty, 0) {
            var root_at = check_root_head(c, value);
            while root_at >= 0 {
                let r = c.roots[root_at]; root_at = r.next;
                check_push_return_root(c, CheckReturnRoot { function_node: target, index: index, root: r.root, kind: r.kind });
            }
        }
        index += 1; value = p.nodes[value].next;
    }
    var actual = check_tuple(p, converted_first);
    if forward_tuple && converted_first >= 0 { actual = p.nodes[converted_first].type_id; }
    if expected >= 0 && !check_same_type(p, expected, actual) {
        if n_first < 0 || !single_return || check_conversion(p, c, n_first, actual, expected) < 0 {
            var msg: u8[>..] = [];
            msg.append("return values do not match the function result signature: got `");
            diag_append_type(p, actual, msg);
            msg.append("`, expected `");
            diag_append_type(p, expected, msg);
            msg.push('`');
            diag_conversion_help(p, actual, expected, msg);
            diagnose(p, n_tok, msg);
        }
    }
    // An exit only reaches a target being checked: its join is that check's end.
    var target_active = false; let target_mark = check_function_mark(c, target, target_active);
    if target_active { check_flow_exit(c, target, target_mark); }
    p.nodes[target].flags |= F_RETURNS; p.nodes[target].flags &= ~F_DIVERGES;
    if target == c.function_node {
        if c.result_type < 0 { c.result_type = actual; p.types[p.nodes[target].type_id].element = actual; type_reindex(p, p.nodes[target].type_id); }
        else if expected < 0 { let joined = check_join_type(p, c, -1, c.result_type, n_first, actual, n_tok); c.result_type = joined; }
        c.returns = true;
    } else if expected < 0 { p.types[p.nodes[target].type_id].element = actual; type_reindex(p, p.nodes[target].type_id); }
    c.reachable = false;
}

recursive fn check_variable(p: Program&, c: Checker&, node: i64) {
    if (p.nodes[node].flags & F_CHECKED) != 0 { return; }
    let n_flags = p.nodes[node].flags; let n_tok = p.nodes[node].token;
    let n_left = p.nodes[node].left; let n_first = p.nodes[node].first; let n_right = p.nodes[node].right;
    let original_symbol = p.nodes[node].symbol;
    p.nodes[node].flags |= F_CHECKED;
    var declaration_scope = c.scope; var function_node = c.function_node;
    let global = original_symbol >= 0 && (p.symbols[original_symbol].flags & S_GLOBAL) != 0;
    if global {
        declaration_scope = p.symbols[original_symbol].scope; function_node = -1;
    }
    let saved_scope = c.scope; let saved_function = c.function_node;
    c.scope = declaration_scope; c.function_node = function_node;
    var annotation = check_value_annotation(p, c, n_left, check_resolve_type(p, c, n_left));
    if (n_flags & F_CONST) != 0 && annotation >= 0 { annotation = check_const_type(p, annotation); }
    var names = CheckList {};
    if n_first >= 0 {
        var binding = n_first;
        while binding >= 0 {
            p.nodes[binding].flags |= n_flags & (F_VAR | F_CONST | F_REUSABLE | F_REUSABLE_SLICES);
            check_list_push(c, names, binding); binding = p.nodes[binding].next;
        }
    } else { check_list_push(c, names, node); }
    var values = CheckList {}; var value = n_right;
    while value >= 0 { check_list_push(c, values, value); value = p.nodes[value].next; }
    if values.count == 0 && global && annotation >= 0 {
        // A global's default value is its declaration's own initializer.
        let init = check_default_syntax(p, c, annotation, n_tok, 0);
        if init >= 0 { let saved_root = c.root_record; c.root_record = init; check_expression(p, c, init, annotation); c.root_record = saved_root; }
        p.nodes[node].right = init as i32;
        if init >= 0 { check_list_push(c, values, init); }
    }
    var tuple = -1;
    if values.count == 1 && names.count > 1 {
        tuple = check_value(p, c, check_list_at(c, values, 0), -1, true);
        if tuple < 0 && !c.reachable { tuple = p.nodes[check_list_at(c, values, 0)].type_id; }
        if tuple < 0 || p.types[tuple].kind != TY_TUPLE || p.types[tuple].count != names.count {
            diagnose(p, n_tok, "multiple binding requires the same number of call results"); tuple = -1;
        }
        if annotation >= 0 { diagnose(p, n_tok, "multiple-value binding cannot have one type annotation"); }
    } else if values.count > 0 && values.count != names.count { diagnose(p, n_tok, "binding name and initializer counts differ"); }
    var component = -1; if tuple >= 0 { component = p.types[tuple].first; }
    for index in 0..names.count { let binding = check_list_at(c, names, index);
        var ty = annotation; var init = -1;
        if tuple >= 0 && component >= 0 {
            ty = check_loaded_type(p, p.nodes[component].type_id); init = check_list_at(c, values, 0); component = p.nodes[component].next;
            if (n_flags & F_REFERENCE) == 0 {
                if ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) == 0 {
                    let element = p.types[ty].element;
                    if check_size_class(p, element, 0) == 0 || p.types[element].storage == 1 { ty = element; }
                }
                if ty < 0 || p.types[ty].index_type < 0 { ty = check_numeric_value_type(p, ty); }
            }
        }
        else if index < values.count {
            init = check_list_at(c, values, index);
            if (n_flags & F_REFERENCE) != 0 && annotation < 0 {
                ty = check_read_value_type(p, c, init, check_single_expression(p, c, init));
                if ty >= 0 && p.types[ty].kind != TY_REF && p.types[ty].kind != TY_SLICE {
                    if !check_addressable(p, init) { diagnose(p, n_tok, ".= initialization requires storage, reference or slice"); }
                    else {
                        let root = check_place_root(p, init); var flags = 0;
                        if check_readonly(p, c, init) || p.types[ty].storage == 1 { flags |= TF_CONST; }
                        ty = check_type(p, TY_REF, ty, 0, -1, flags);
                        let root_kind = check_reference_kind(p, init);
                        if (flags & TF_CONST) == 0 { check_named_writable(p, c, root, n_tok); }
                        check_require_referenceable(p, c, init);
                        check_wrap_unary(p, init, T_BITAND, ty); check_add_root(c, init, root, root_kind);
                    }
                }
            } else {
                if annotation < 0 && p.nodes[init].kind == N_UNARY && p.nodes[init].integer == T_BITAND {
                    ty = check_read_value_type(p, c, init, check_expression(p, c, init, -1));
                } else {
                    let saved_root = c.root_record; c.root_record = init;
                    ty = check_value(p, c, init, annotation);
                    c.root_record = saved_root;
                    if annotation < 0 { ty = check_index_value(p, init, ty); }
                }
                if annotation < 0 && ty >= 0 && check_size_class(p, ty, 0) > 0 && check_addressable(p, init) {
                    let root = check_place_root(p, init); var flags = 0;
                    if check_readonly(p, c, init) { flags |= TF_CONST; }
                    ty = check_type(p, TY_REF, ty, 0, -1, flags);
                    let root_kind = check_reference_kind(p, init);
                        check_require_referenceable(p, c, init);
                        check_wrap_unary(p, init, T_BITAND, ty); check_add_root(c, init, root, root_kind);
                }
            }
            if annotation >= 0 { check_slot_value(p, c, init, annotation); ty = annotation; }
            if p.nodes[init].kind == N_NULL && annotation < 0 { diagnose(p, n_tok, "null binding requires an optional type annotation"); }
            if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].element < 0 {
                if (n_flags & F_VAR) == 0 || p.nodes[init].kind != N_ARRAY {
                    diagnose(p, n_tok, "empty array element inference requires a var initialized directly with []");
                }
                ty = add_type(p, Type { kind: TY_ARRAY, element: -1, count: -1, size: p.control_bytes, align: p.control_align, array_kind: A_GROW, length_storage: -1 });
                p.nodes[init].type_id = ty as i32;
            }
        } else if annotation < 0 { diagnose(p, n_tok, "binding requires a type or initializer"); }
        if init >= 0 && ty < 0 && annotation < 0 {
            if p.nodes[init].type_id < 0 { diagnose(p, n_tok, "initializer has no value from which to infer its type"); }
            else if !c.reachable { ty = p.nodes[init].type_id; }
        }
        if ty == TYPE_VOID { diagnose(p, n_tok, "binding initializer produces no value"); }
        if ty >= 0 && p.types[ty].kind == TY_FN { diagnose(p, n_tok, "function values are compile-time arguments and cannot be stored"); }
        if ty >= 0 && (n_flags & F_CONST) != 0 { ty = check_const_type(p, ty); }
        p.nodes[binding].type_id = ty as i32;
        let symbol = check_declare(p, c, binding, c.scope); p.symbols[symbol].type_id = ty;
        if (p.symbols[symbol].flags & S_GLOBAL) != 0 && ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) != 0 { c.optional_globals = true; }
        if index == 0 { p.nodes[node].symbol = symbol as i32; p.nodes[node].type_id = ty as i32; }
        let vi = check_variable_index(c, symbol);
        if vi >= 0 {
            check_set_assigned(c, vi, init >= 0, init >= 0);
            c.variables[vi].readonly = (n_flags & F_CONST) != 0;
            if init >= 0 && tuple < 0 && ty >= 0 && p.types[ty].kind == TY_INT && (n_flags & F_VAR) == 0 {
                c.variables[vi].nonnegative = check_nonnegative_get(c, init);
            }
            if init >= 0 && ty >= 0 && (p.types[ty].kind == TY_REF || p.types[ty].kind == TY_SLICE) && check_readonly(p, c, init) { c.variables[vi].readonly = true; }
        }
        if init >= 0 && ty >= 0 && check_contains_refs(p, ty, 0) { check_store_roots(p, c, symbol, init); }
        if (n_flags & F_REUSABLE) != 0 {
            if (n_flags & F_VAR) == 0 || ty < 0 || p.types[ty].kind != TY_ARRAY || p.types[ty].array_kind != A_GROW {
                diagnose(p, n_tok, "reusable applies to a var grow-only array pool");
            } else if p.types[ty].element >= 0 && check_size_class(p, p.types[ty].element, 0) != 0 {
                diagnose(p, n_tok, "reusable pool elements require fixed size");
            }
        }
        if init < 0 && ty >= 0 && check_size_class(p, ty, 0) != 0 {
            diagnose(p, n_tok, "nonfixed values must be constructed at declaration");
        }
    }
    c.scope = saved_scope; c.function_node = saved_function;
}
recursive fn check_compound_aggregate(p: Program&, c: Checker&, node: i64, type_id: i64) {
    let n = p.nodes[node];
    if check_bottom(p, n.left) {
        p.nodes[node] = Node { flags: F_CHECKED | F_DIVERGES | F_REACHABLE, kind: N_EXPR_STMT as i32, token: n.token,
                        next: n.next, left: n.left, type_id: TYPE_VOID as i32, scope: n.scope }; return;
    }
    // Only a whole variable is read as such; an element or field path is not.
    let root = check_place_root(p, n.left); let vi = check_variable_index(c, root);
    if vi >= 0 && p.nodes[n.left].kind == N_NAME && !c.variables[vi].assigned { diagnose(p, n.token, "compound assignment reads uninitialized storage"); }
    check_assignment_target(p, c, n.left, n.right, false);
    // Preserve the evaluated location and its old value before the RHS.
    // The final assignment uses ordinary aggregate arithmetic in both backends.
    var value_type = type_id;
    if (p.types[value_type].flags & TF_CONST) != 0 { value_type = check_type_const(p, value_type, false); }
    let reference_type = check_type(p, TY_REF, value_type, 0, -1, 0);
    let target_name = operation_name(p, n.token, "__goose_update_target");
    let old_name = operation_name(p, n.token, "__goose_update_old");
    let target = new_node(p, N_VARIABLE, target_name); p.nodes[target].left = operation_type(p, reference_type, n.token) as i32;
    var address: i64 = n.left;
    if p.types[p.nodes[n.left].type_id].kind != TY_REF {
        address = new_node(p, N_UNARY, n.token); p.nodes[address].integer = T_BITAND; p.nodes[address].left = n.left;
        p.nodes[address].type_id = reference_type as i32; p.nodes[address].flags = F_CHECKED | F_SYNTHETIC;
        check_copy_roots(c, address, n.left); check_add_root(c, address, root, check_reference_kind(p, n.left));
    }
    p.nodes[target].right = address as i32;
    let old = new_node(p, N_VARIABLE, old_name); p.nodes[old].left = operation_type(p, value_type, n.token) as i32;
    p.nodes[old].right = operation_ident(p, target_name) as i32;
    var op = T_PLUS;
    if n.integer == T_MINUSEQ { op = T_MINUS; } else if n.integer == T_MULEQ { op = T_MUL; }
    else if n.integer == T_DIVEQ { op = T_DIV; } else if n.integer == T_MODEQ { op = T_MOD; }
    let binary = operation_binary(p, op, operation_ident(p, old_name), n.right, n.token);
    let assign = new_node(p, N_ASSIGN, n.token); p.nodes[assign].integer = T_ASSIGN;
    p.nodes[assign].left = operation_ident(p, target_name) as i32; p.nodes[assign].right = binary as i32;
    p.nodes[node] = Node { flags: F_SYNTHETIC | (n.flags & (F_REACHABLE | F_TAIL)), kind: N_BLOCK as i32, token: n.token,
                    next: n.next, scope: n.scope };
    append_child(p, node, target); append_child(p, node, old); append_child(p, node, assign);
    check_block(p, c, node, TYPE_VOID);
    if check_bottom(p, n.right) {
        p.nodes[assign] = Node { flags: F_CHECKED | F_DIVERGES | F_REACHABLE, kind: N_EXPR_STMT as i32, token: n.token,
                          left: n.right, type_id: TYPE_VOID as i32, scope: p.nodes[assign].scope };
    }
}

// A multi-assignment is one result binding followed by ordinary stores.
recursive fn check_multi_assignment(p: Program&, c: Checker&, node: i64) {
    let n = p.nodes[node];
    let binding = new_node(p, N_VARIABLE, n.token); p.nodes[binding].flags = F_MULTI | F_SYNTHETIC; p.nodes[binding].right = n.right;
    var stores = CheckList {}; var target = n.first;
    while target >= 0 {
        let next = p.nodes[target].next; p.nodes[target].next = -1;
        let name = operation_name(p, n.token, "__goose_result");
        let result = new_node(p, N_BINDING, name); p.nodes[result].flags = F_RESULT_TEMP; append_child(p, binding, result);
        let assign = new_node(p, N_ASSIGN, n.token); p.nodes[assign].integer = T_ASSIGN;
        p.nodes[assign].left = target; p.nodes[assign].right = operation_ident(p, name) as i32; check_list_push(c, stores, assign);
        target = next;
    }
    p.nodes[node] = Node { flags: F_SYNTHETIC | (n.flags & (F_REACHABLE | F_TAIL)), kind: N_BLOCK as i32, token: n.token,
                    next: n.next, scope: n.scope };
    append_child(p, node, binding);
    for index in 0..stores.count { append_child(p, node, check_list_at(c, stores, index)); }
    check_block(p, c, node, TYPE_VOID);
}

recursive fn check_assignment(p: Program&, c: Checker&, node: i64) {
    let n_kind = p.nodes[node].kind;
    if n_kind == N_MULTI_ASSIGN { check_multi_assignment(p, c, node); return; }
    let n_left = p.nodes[node].left; let n_tok = p.nodes[node].token; let n_int = p.nodes[node].integer;
    var n_right: i64 = p.nodes[node].right;
    if n_right >= 0 && p.nodes[n_right].kind == N_NAME {
        let symbol = check_lookup_name(p, c, n_right);
        if symbol >= 0 && p.symbols[symbol].node >= 0 && (p.nodes[p.symbols[symbol].node].flags & F_RESULT_TEMP) != 0 {
            let ty = p.symbols[symbol].type_id;
            if ty >= 0 && p.types[ty].kind != TY_REF && p.types[ty].kind != TY_SLICE && check_size_class(p, ty, 0) > 0 {
                let name = operation_name(p, n_tok, "copy", false); let copy = new_node(p, N_CALL, n_tok);
                p.nodes[copy].left = operation_ident(p, name) as i32; p.nodes[copy].flags = F_SYNTHETIC | (p.nodes[copy].flags & F_HAS_EXTRA);
                p.nodes[copy].symbol = check_builtin_symbol(p, name, 15, ty) as i32; append_child(p, copy, n_right);
                p.nodes[node].right = copy as i32; n_right = copy;
            }
        }
    }
    // A bare unassigned name is a legal assignment target, without reading it.
    let target_kind = p.nodes[n_left].kind; let target_tok = p.nodes[n_left].token; var ty = -1;
    if target_kind == N_NAME {
        let symbol = check_lookup_name(p, c, n_left);
        if symbol >= 0 {
            if !check_global_use(p, c, symbol, target_tok) { return; }
            check_environment_note(p, c, symbol); p.nodes[n_left].symbol = symbol as i32; ty = p.symbols[symbol].type_id; p.nodes[n_left].type_id = ty as i32;
        }
        else { diagnose(p, target_tok, "assignment target is unknown"); }
    } else { c.path_base = true; ty = check_expression(p, c, n_left, -1); }
    if ty < 0 { return; }
    let rebind = n_int == T_DOTASSIGN;
    // The binding keeps the kind it carried before evaluating the RHS.
    var prior_pool = 0;
    if rebind && target_kind == N_NAME && p.types[ty].kind == TY_REF { prior_pool = check_pool_flags(p, c, n_left); }
    if p.types[ty].kind == TY_REF && !rebind {
        // Writing through a reference reads the binding before its RHS runs.
        if target_kind == N_NAME { ty = check_expression(p, c, n_left, -1); }
        if ty >= 0 && (p.types[ty].flags & TF_OPTIONAL) != 0 { diagnose(p, n_tok, "optional reference must be narrowed before writing through it"); }
    }
    if ty < 0 { return; }
    var value_type = ty;
    if p.types[ty].kind == TY_REF && !rebind { value_type = p.types[ty].element; }
    // Upstream AssignableClassCheck: its fields are assigned instead.
    if root_struct_type(p, value_type) && n_int == T_ASSIGN { diagnose(p, n_tok, "a root owner cannot be assigned as a whole; assign its fields instead"); }
    if rebind && p.types[ty].kind != TY_REF && p.types[ty].kind != TY_SLICE && target_kind != N_INDEX && target_kind != N_MEMBER {
        diagnose(p, n_tok, ".= requires a reference or slice binding");
    }
    if n_right >= 0 && (n_int == T_PLUSEQ || n_int == T_MINUSEQ || n_int == T_MULEQ || n_int == T_DIVEQ || n_int == T_MODEQ) &&
       (p.types[value_type].kind == TY_ARRAY || p.types[value_type].kind == TY_STRUCT) && operation_numeric_class(p, value_type) > 0 {
        check_compound_aggregate(p, c, node, value_type); return;
    }
    if n_right >= 0 {
        if n_int == T_ASSIGN && p.types[value_type].kind == TY_ARRAY && p.types[value_type].element < 0 {
            let source = check_array_receiver(p, c, n_right, false);
            if source >= 0 { check_complete_pending(p, c, n_left, value_type, p.types[source].element, n_tok); }
        }
        if n_int == T_SHLEQ || n_int == T_SHREQ {
            let count_type = check_numeric_value_type(p, check_value(p, c, n_right, -1));
            if count_type < 0 || p.types[count_type].kind != TY_INT { diagnose(p, n_tok, "shift count must be an integer"); }
        } else {
            var context = value_type;
            if prior_pool != 0 && (p.types[context].flags & F_REUSABLE) != 0 {
                // Expected types guide literals and generic results, but do not
                // supply the source pool proof for a rebinding.
                var unqualified = p.types[context]; unqualified.flags &= ~(F_REUSABLE | F_REUSABLE_SLICES);
                context = intern_type(p, unqualified);
            }
            check_value(p, c, n_right, context);
        }
        if prior_pool != 0 && prior_pool != check_pool_flags(p, c, n_right, true) {
            diagnose(p, n_tok, "rebinding a pool reference requires another pool of the same kind");
        }
        if n_int == T_ASSIGN || n_int == T_DOTASSIGN { check_slot_value(p, c, n_right, value_type); }
    }
    else if n_int != T_INC && n_int != T_DEC { diagnose(p, n_tok, "assignment has no right operand"); }
    if n_int != T_ASSIGN && n_int != T_DOTASSIGN {
        if p.types[value_type].kind == TY_INT && p.types[value_type].index_type >= 0 { diagnose(p, n_tok, "arithmetic computes a plain integer and cannot update index or bound storage"); }
        if !check_numeric(check_numeric_value_type(p, value_type)) { diagnose(p, n_tok, "compound assignment requires numeric storage"); }
        let symbol = check_place_root(p, n_left); let vi = check_variable_index(c, symbol);
        if vi >= 0 && p.nodes[n_left].kind == N_NAME && !c.variables[vi].assigned { diagnose(p, n_tok, "compound assignment reads uninitialized storage"); }
    }
    check_assignment_target(p, c, n_left, n_right, rebind);
    if n_right >= 0 && check_contains_refs(p, value_type, 0) {
        check_store_roots(p, c, check_place_root(p, n_left), n_right);
    }
}
fn check_assignment_target(p: Program&, c: Checker&, target: i64, value: i64, rebind: bool) {
    if !check_addressable(p, target) { diagnose(p, p.nodes[target].token, "assignment requires addressable storage"); return; }
    let n_kind = p.nodes[target].kind; let n_ty = p.nodes[target].type_id;
    let n_tok = p.nodes[target].token; let n_sym = p.nodes[target].symbol;
    let root = check_place_root(p, target);
    let through_ref = n_ty >= 0 && p.types[n_ty].kind == TY_REF && !rebind;
    let binding_update = n_kind == N_NAME && n_ty >= 0 && (rebind || p.types[n_ty].kind == TY_SLICE);
    let whole_binding = n_kind == N_NAME && !through_ref;
    if !binding_update && !whole_binding && check_readonly(p, c, target, !through_ref) { diagnose(p, n_tok, "assignment cannot change read-only storage"); }
    if binding_update && root >= 0 && p.symbols[root].node >= 0 && (p.nodes[p.symbols[root].node].flags & F_CONST) != 0 {
        diagnose(p, n_tok, "assignment cannot change a const binding");
    }
    if n_kind == N_NAME && root >= 0 && !through_ref {
        let s_flags = p.symbols[root].flags; let s_ty = p.symbols[root].type_id; let vi = check_variable_index(c, root);
        if (s_flags & S_MUTABLE) == 0 && (vi < 0 || c.variables[vi].maybeassigned) {
            var msg: u8[>..] = [];
            msg.append("let binding cannot be assigned again: `"); msg.append(token_text(p, n_tok)); msg.push('`');
            let decl_tok = p.symbols[root].name_token;
            if decl_tok >= 0 && decl_tok < p.tokens.len {
                msg.append("\n  note: `"); msg.append(token_text(p, decl_tok)); msg.append("` declared at ");
                format_token_location(p, decl_tok, msg);
            }
            msg.append("\n  help: declare `"); msg.append(token_text(p, n_tok)); msg.append("` with `var` to allow reassignment");
            diagnose(p, n_tok, msg);
        }
        check_note_effect(p, c, root, 6);
        if vi >= 0 {
            check_set_assigned(c, vi, true, true);
            if rebind { check_assign_narrowing(p, c, root, value); check_note_effect(p, c, root, 5); }
        }
        if value >= 0 && s_ty >= 0 && check_contains_refs(p, s_ty, 0) { check_store_roots(p, c, root, value); }
    }
    if n_kind == N_MEMBER && n_sym >= 0 && n_sym < p.nodes.len && (p.nodes[n_sym].flags & F_CONST) != 0 && !through_ref {
        diagnose(p, n_tok, "let field cannot be assigned as a whole");
    }
    if root >= 0 {
        check_capture(p, c, root); check_note_effect(p, c, root, 0);
        let ty = p.symbols[root].type_id;
        if ty >= 0 && check_size_class(p, ty, 0) == 2 && n_kind == N_NAME && !through_ref {
            check_mutation_views(p, c, target, true);
        }
    }
}
// Workers check fixed, reference-free bodies in disjoint AST windows. Calls
// are dependencies. The main thread validates the graph before publishing
// scope, symbol and local proof IDs, or restores syntax before serial checking.
let CHECK_BODY_FOR_SOURCE: i64 = -3;
let CHECK_BODY_FALLBACK: i64 = 0;
let CHECK_BODY_PENDING: i64 = 1;
let CHECK_BODY_VISITING: i64 = 2;
let CHECK_BODY_READY: i64 = 3;
let CHECK_BODY_COMMITTED: i64 = 4;
let CHECK_BODY_SCOPE: i64 = 1;
let CHECK_BODY_LOCAL: i64 = 2;
let CHECK_BODY_CALL: i64 = 3;
let CHECK_BODY_RETURN: i64 = 4;
let CHECK_BODY_FLAG_MASK: i64 = F_REACHABLE | F_CHECKED | F_BOUNDS_PROVEN | F_DIVERGES;
let CHECK_BODY_NONCONSTANT: i64 = 1 << 30;
let CHECK_BODY_WINDOW: i64 = 1024;
let CHECK_BODY_OFFSET_MASK: i64 = CHECK_BODY_WINDOW - 1;
let CHECK_BODY_EVENT_MASK: i64 = 255;
let CHECK_BODY_SYMBOL_SHIFT: i64 = 10;
let CHECK_BODY_SCOPE_SHIFT: i64 = 18;
let CHECK_BODY_RELOC_MASK: i64 = (1 << 26) - CHECK_BODY_WINDOW;
let CHECK_BODY_AUX_WRITTEN: i64 = 1 << 26;
let CHECK_BODY_LAST_WRITTEN: i64 = 1 << 27;
let CHECK_BODY_PROOF_SHIFT: i64 = 28;

// The node offset takes 10 bits and the two event indices take 8 each
// (the largest event slice is 1024 / 5 + 8). The next two bits identify
// overwritten syntax fields for rollback.
struct CheckBodyReloc { bits: i32 = 0 }
struct CheckBodyUpdate {
    flags: i64 = 0, type_id: i32 = -1, scope: i32 = -1, symbol: i32 = -1,
    aux: i32 = -1, last: i32 = -1, proof: i32 = -2,
}
struct CheckBodyEvent {
    kind: i32, node: i32, scope: i32, value: i32 = -1, mapped: i32 = -1,
}
fn gp_grow_check_relocs(arr: CheckBodyReloc[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(CheckBodyReloc {}); }
}
fn gp_grow_check_events(arr: CheckBodyEvent[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(CheckBodyEvent { kind: 0, node: 0, scope: -1 }); }
}

// A frame's slots are contiguous only when it declares them all before
// calling another function. Return nodes still follow the DFS event order.
struct CheckBodyInstall {
    function_node: i64 = -1, root_scope: i64 = -1, root_depth: i64 = 0,
    scope_base: i64 = 0, symbol_base: i64 = 0, variable_base: i64 = 0,
    flow_base: i64 = 0, first_slot: i64 = 0, previous: i64 = -1,
}
struct CheckBodySlots { scope: i64, symbol: i64, variable: i64, flow: i64, node: i64 }
struct CheckInstallTables {
    scopes: CheckScope[:], symbols: Symbol[:], variables: CheckVariable[:], variable_lookup: i64[:],
}
fn gp_grow_check_scopes(arr: CheckScope[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(CheckScope { parent: -1, function_node: -1 }); }
}
fn gp_grow_check_symbols(arr: Symbol[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(Symbol {}); }
}
fn gp_grow_check_variables(arr: CheckVariable[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(CheckVariable { symbol: -1 }); }
}
fn gp_grow_check_variable_lookup(arr: i64[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(-1); }
}

fn gp_grow_check_scope_column(arr: i64[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(0); }
}

struct CheckBatchOut {
    function_node: i64 = -1, base: i64 = 0,
    relocs: CheckBodyReloc[:], events: CheckBodyEvent[:], scratch: i32[:],
    apply_nodes: Node[:],
    reloc_count: i64 = 0, event_count: i64 = 0,
    first_step: i64 = -1, last_step: i64 = -1, seen_call: bool = false,
    scope_count: i64 = 0, local_count: i64 = 0, installable: bool = true,
    status: i64 = 0, returns: bool = false,
    validation_end: i64 = 0, checked_checkfree: bool = false,
    tables: CheckInstallTables, batches: CheckBodyBatch[:],
}
struct CheckBodyBatch {
    base: i64, reloc_at: i64, event_at: i64,
    function_node: i64, node_cap: i64, event_cap: i64,
    reloc_count: i64 = 0, event_count: i64 = 0,
    first_step: i64 = -1, scope_count: i64 = 0, local_count: i64 = 0, installable: bool = false,
    status: i64 = 0, returns: bool = false, install: CheckBodyInstall = CheckBodyInstall {},
}
struct CheckBatchCtx {
    program: const Program&, mode: i64 = 0, elem_bad: const bool[:], has_optional: bool = false,
    nodes: const Node[:], types: const Type[:], symbols: const Symbol[:],
    tokens: const Token[:], text: const u8[:],
    scopes: const CheckScope[:], names: const i32[:],
    link_scopes: const i32[:], hashes: const i32[:],
    functions: const i32[:], fixed_arrays: const i32[:], value_types: const bool[:],
    install_batches: const CheckBodyBatch[:], install_pending: const i32[:],
}
struct CheckBodyState {
    scope: i64 = -1, local_count: i64 = 0,
    local_names: i64[64] = [0; 64], locals: i32[64] = [0; 64],
    depth: i64 = 0, reachable: bool = true, returns: bool = false,
}

inline fn check_body_scalar(ty: i64) -> bool {
    return ty == TYPE_I64 || ty == TYPE_BOOL || ty == TYPE_F64;
}
inline fn check_body_patchable(out: const CheckBatchOut&, node: i64) -> bool {
    return node >= out.base && node - out.base < out.apply_nodes.len;
}
inline fn check_body_local_symbol(bits: i64) -> i64 {
    return (bits >> CHECK_BODY_SYMBOL_SHIFT) & CHECK_BODY_EVENT_MASK;
}
inline fn check_body_proof(out: const CheckBatchOut&, node: i64) -> i32 {
    let bits = out.scratch[node - out.base] as i64;
    let proof = (bits >> CHECK_BODY_PROOF_SHIFT) & 3;
    if proof == 2 { return (-check_body_local_symbol(bits) - 9) as i32; }
    return (proof - 2) as i32;
}
inline fn check_body_nonconstant(out: const CheckBatchOut&, node: i64) -> i64 {
    return (out.scratch[node - out.base] as i64) & CHECK_BODY_NONCONSTANT;
}
// Leave parser scopes in place until commit. All overwritten fields must
// have their initial values so the relocation log can also undo the writes.
inline fn check_body_pristine(n: const Node&) -> bool {
    return n.type_id == -1 && n.symbol == -1 && (n.flags & CHECK_BODY_FLAG_MASK) == 0;
}
inline fn check_body_write(out: CheckBatchOut&, n: Node&, index: i64, patch: CheckBodyUpdate) -> bool {
    let at = out.reloc_count;
    if at >= out.relocs.len { return false; }
    var bits = index | ((patch.scope as i64 + 1) << CHECK_BODY_SCOPE_SHIFT);
    if patch.symbol <= -10 { bits |= (-patch.symbol as i64 - 9) << CHECK_BODY_SYMBOL_SHIFT; }
    else if patch.symbol >= 0 { n.symbol = patch.symbol; }
    if patch.aux >= 0 { n.aux = patch.aux; bits |= CHECK_BODY_AUX_WRITTEN; }
    if patch.last >= 0 { n.last = patch.last; bits |= CHECK_BODY_LAST_WRITTEN; }
    n.flags |= patch.flags & CHECK_BODY_FLAG_MASK;
    n.type_id = patch.type_id;
    out.relocs[at].bits = bits as i32;
    out.reloc_count = at + 1;
    // Expression proofs are used only within this body. A local's proof
    // escapes in its declaration event, where it is mapped with its symbol.
    if patch.proof == -1 { bits |= 1 << CHECK_BODY_PROOF_SHIFT; }
    else if patch.proof <= -10 { bits |= 2 << CHECK_BODY_PROOF_SHIFT; }
    out.scratch[index] = (bits | (patch.flags & CHECK_BODY_NONCONSTANT)) as i32;
    return true;
}

inline fn check_body_patch(out: CheckBatchOut&, node: i64, patch: CheckBodyUpdate) -> bool {
    let index = node - out.base;
    let n: Node& = out.apply_nodes[index];
    return check_body_pristine(n) && check_body_write(out, n, index, patch);
}

fn check_body_rollback(nodes: Node[:], relocs: const CheckBodyReloc[:]) {
    for reloc in relocs {
        let bits = reloc.bits as i64;
        let n: Node& = nodes[bits & CHECK_BODY_OFFSET_MASK];
        n.flags &= ~CHECK_BODY_FLAG_MASK;
        n.type_id = -1; n.symbol = -1;
        if (bits & CHECK_BODY_AUX_WRITTEN) != 0 { n.aux = -1; }
        if (bits & CHECK_BODY_LAST_WRITTEN) != 0 { n.last = -1; }
    }
}

fn check_body_event(out: CheckBatchOut&, kind: i64, node: i64, scope: i64, value: i64 = -1) -> i64 {
    let at = out.event_count;
    if at >= out.events.len { return -1; }
    out.events[at] = CheckBodyEvent { kind: kind as i32, node: node as i32, scope: scope as i32, value: value as i32 };
    if kind == CHECK_BODY_CALL || kind == CHECK_BODY_RETURN {
        if out.last_step < 0 { out.first_step = at; }
        else { out.events[out.last_step].mapped = at as i32; }
        out.last_step = at;
        if kind == CHECK_BODY_CALL { out.seen_call = true; }
    } else {
        if out.seen_call { out.installable = false; }
        if kind == CHECK_BODY_SCOPE { out.scope_count += 1; }
        else { out.local_count += 1; }
    }
    out.event_count = at + 1;
    return at;
}
inline fn check_body_same(ctx: const CheckBatchCtx&, a: i64, b: i64) -> bool {
    if a == b { return true; }
    let x: const Token& = ctx.tokens[a]; let y: const Token& = ctx.tokens[b];
    if x.kind == T_IDENT && y.kind == T_IDENT && x.text_start > 0 && y.text_start > 0 {
        return x.text_start == y.text_start;
    }
    if x.end - x.start != y.end - y.start { return false; }
    for i in 0..x.end - x.start { if ctx.text[x.start + i] != ctx.text[y.start + i] { return false; } }
    return true;
}
// The supported names are unqualified interned identifiers. Locals have
// their own declaration scopes, so each entry shadows the previous one.
fn check_body_name(ctx: const CheckBatchCtx&, out: const CheckBatchOut&, state: const CheckBodyState&, token: i64, role: i64) -> i64 {
    let t: const Token& = ctx.tokens[token];
    if t.kind != T_IDENT || t.text_start <= 0 { return -1; }
    if role != S_TYPE {
        var i = state.local_count;
        while i > 0 {
            i -= 1;
            if state.local_names[i] == t.text_start { return -(state.locals[i] as i64) - 10; }
        }
    }
    let hash = -(t.text_start as i64); let h32 = hash as! i32;
    var scope: i64 = ctx.nodes[out.function_node].scope;
    while scope >= 0 {
        let row: const CheckScope& = ctx.scopes[scope];
        let count = row.decl_count as i64;
        if count <= 4 {
            var i = count;
            while i > 0 {
                i -= 1;
                if row.small_hashes[i] != h32 { continue; }
                let id = row.small_decls[i] as i64;
                let s: const Symbol& = ctx.symbols[id];
                if role == 0 || (s.flags & role) != 0 ||
                    role == S_FUNCTION && (s.flags & S_PARAMETER) != 0 { return id; }
            }
        } else {
            var h = (hash as! u64) * 11400714819323198485 ^ (scope as! u64) * 14029467366897019727;
            h ^= h >> 31;
            let bucket = (h & ((ctx.names.len - 1) as! u64)) as i64;
            var id = ctx.names[bucket] as i64;
            while id >= 0 {
                let s: const Symbol& = ctx.symbols[id];
                if ctx.link_scopes[id] as i64 == scope && ctx.hashes[id] == h32 &&
                    (role == 0 || (s.flags & role) != 0 ||
                    role == S_FUNCTION && (s.flags & S_PARAMETER) != 0) { return id; }
                id = s.name_next;
            }
        }
        scope = row.parent;
    }
    return -1;
}
inline fn check_body_simple_name(n: const Node&) -> bool {
    return n.aux == 1 && n.left < 0 && n.first < 0 && (n.flags & F_HAS_EXTRA) == 0 && n.symbol < 0;
}
recursive fn check_body_type(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: const CheckBodyState&, id: i64) -> i64 {
    if !check_body_patchable(out, id) { return -1; }
    let n: const Node& = ctx.nodes[id];
    if n.flags != 0 || n.type_id >= 0 { return -1; }
    var ty = -1; var symbol = -1;
    if n.kind == N_TYPE_NAME && n.left < 0 && n.first < 0 && n.third < 0 && n.aux <= 1 {
        let kind = ctx.tokens[n.token].kind;
        if kind == T_TVARINT { return -1; }
        ty = check_primitive_token(kind);
        if ty < 0 && check_body_simple_name(n) {
            symbol = check_body_name(ctx, out, state, n.token, S_TYPE);
            if symbol < 0 { return -1; }
            let s: const Symbol& = ctx.symbols[symbol];
            if s.node < 0 || ctx.nodes[s.node].kind != N_STRUCT || ctx.nodes[s.node].third >= 0 { return -1; }
            ty = s.type_id;
        }
    } else if n.kind == N_TYPE_ARRAY && n.integer == A_FIXED && n.third < 0 && n.right >= 0 {
        // The bound is resolved as a constant without checking it as an expression.
        if !check_body_patchable(out, n.right) { return -1; }
        let size: const Node& = ctx.nodes[n.right];
        if size.kind != N_INTEGER || (size.flags & F_UNSIGNED) != 0 || size.integer < 0 { return -1; }
        let element = check_body_type(ctx, out, state, n.left);
        if element < 0 { return -1; }
        for candidate in ctx.fixed_arrays {
            let t: const Type& = ctx.types[candidate as i64];
            if t.element == element && t.count == size.integer { ty = candidate as i64; break; }
        }
    }
    if ty < 0 || !ctx.value_types[ty] { return -1; }
    if !check_body_patch(out, id, CheckBodyUpdate { type_id: ty as i32, symbol: symbol as i32 }) { return -1; }
    return ty;
}
fn check_body_local(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, id: i64, ty: i64, proof: i32, flags: i64) -> bool {
    if state.local_count == state.locals.len || !check_body_patchable(out, id) { return false; }
    let t: const Token& = ctx.tokens[ctx.nodes[id].token];
    if t.kind != T_IDENT || t.text_start <= 0 { return false; }
    let event = check_body_event(out, CHECK_BODY_LOCAL, id, state.scope, proof as i64);
    if event < 0 { return false; }
    state.local_names[state.local_count] = t.text_start;
    state.locals[state.local_count] = event as i32;
    state.local_count += 1;
    return check_body_patch(out, id, CheckBodyUpdate { flags: flags, type_id: ty as i32, symbol: (-event - 10) as i32 });
}
fn check_body_binding(ctx: const CheckBatchCtx&, out: const CheckBatchOut&, symbol: i64, patch: CheckBodyUpdate&) -> bool {
    patch.symbol = symbol as i32;
    patch.flags |= CHECK_BODY_NONCONSTANT;
    if symbol <= -10 {
        let event: const CheckBodyEvent& = out.events[-symbol - 10];
        let decl = event.node as i64;
        let n: const Node& = ctx.nodes[decl];
        patch.type_id = n.type_id;
        if event.value >= -1 || event.value <= -10 { patch.proof = symbol as i32; }
        if n.kind == N_VARIABLE && (n.flags & F_VAR) == 0 { patch.flags &= ~CHECK_BODY_NONCONSTANT; patch.flags |= check_body_nonconstant(out, n.right); }
        return true;
    }
    if symbol < 0 { return false; }
    let s: const Symbol& = ctx.symbols[symbol];
    if s.owner != out.function_node || (s.flags & (S_PARAMETER | S_LITERAL)) != S_PARAMETER ||
        s.type_id < 0 || !ctx.value_types[s.type_id] { return false; }
    patch.type_id = s.type_id as i32;
    return true;
}
fn check_body_write_root(ctx: const CheckBatchCtx&, out: const CheckBatchOut&, id: i64) -> i64 {
    var at = id;
    loop {
        if !check_body_patchable(out, at) { return -1; }
        let n: const Node& = ctx.nodes[at];
        if n.kind == N_NAME {
            let symbol = check_body_local_symbol(out.scratch[at - out.base] as i64);
            if symbol == 0 { return -1; }
            let decl = out.events[symbol - 1].node as i64;
            if (ctx.nodes[decl].flags & F_VAR) == 0 { return -1; }
            return -symbol - 9;
        }
        if n.kind != N_MEMBER && n.kind != N_INDEX { return -1; }
        at = n.left;
    }
}
inline fn check_body_comparison(op: i64) -> bool {
    return op == T_EQ || op == T_NEQ || op == T_LT || op == T_LTEQ || op == T_GT || op == T_GTEQ;
}
recursive fn check_body_block(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, node: i64, expected: i64, patch: CheckBodyUpdate&) -> i64 {
    let n: const Node& = ctx.nodes[node];
    if (n.flags & F_TAIL) != 0 { return -1; }
    let saved = state.scope; let locals = state.local_count;
    state.scope = check_body_event(out, CHECK_BODY_SCOPE, node, saved);
    if state.scope < 0 { return -1; }
    patch.scope = state.scope as i32;
    var child = n.first;
    while child >= 0 {
        if !state.reachable || !check_body_patchable(out, child) { return -1; }
        let item: const Node& = ctx.nodes[child];
        if item.kind == N_VARIABLE {
            if (item.flags & ~F_VAR) != 0 || item.first >= 0 ||
                !check_body_patchable(out, item.right) || ctx.nodes[item.right].next >= 0 { return -1; }
            state.scope = check_body_event(out, CHECK_BODY_SCOPE, child, state.scope, 1);
            if state.scope < 0 { return -1; }
            var annotation = -1;
            if item.left >= 0 {
                annotation = check_body_type(ctx, out, state, item.left);
                if annotation < 0 { return -1; }
            }
            let ty = check_body_expr(ctx, out, state, item.right, annotation);
            if ty <= TYPE_VOID { return -1; }
            var proof: i32 = -2;
            if ty == TYPE_I64 && (item.flags & F_VAR) == 0 { proof = check_body_proof(out, item.right); }
            if !check_body_local(ctx, out, state, child, ty, proof, F_CHECKED) { return -1; }
        } else {
            if check_body_expr(ctx, out, state, child, TYPE_VOID) < 0 { return -1; }
        }
        child = item.next;
    }
    state.scope = saved; state.local_count = locals;
    if state.reachable && expected > TYPE_VOID { return -1; }
    return TYPE_VOID;
}
recursive fn check_body_call(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, n: const Node&, patch: CheckBodyUpdate&) -> i64 {
    if n.third >= 0 || n.last != -1 || !check_body_patchable(out, n.left) { return -1; }
    let name: const Node& = ctx.nodes[n.left];
    if name.kind != N_NAME || !check_body_simple_name(name) { return -1; }
    let symbol = check_body_name(ctx, out, state, name.token, S_FUNCTION);
    if symbol < 0 { return -1; }
    let s: const Symbol& = ctx.symbols[symbol];
    if (s.flags & S_FUNCTION) == 0 || s.next >= 0 || s.node < 0 || ctx.functions[symbol] == -1 { return -1; }
    var formal = ctx.nodes[s.node].first; var actual = n.first; var last = -1;
    while actual >= 0 && formal >= 0 {
        let ty = check_body_expr(ctx, out, state, actual, -1);
        if !check_body_scalar(ty) || ty != ctx.nodes[formal].type_id { return -1; }
        last = actual; actual = ctx.nodes[actual].next; formal = ctx.nodes[formal].next;
    }
    if formal >= 0 || actual >= 0 || check_body_event(out, CHECK_BODY_CALL, s.node, symbol, n.token) < 0 { return -1; }
    if !check_body_patch(out, n.left, CheckBodyUpdate { symbol: symbol as i32 }) { return -1; }
    patch.symbol = symbol as i32; patch.last = last as i32; patch.flags |= CHECK_BODY_NONCONSTANT;
    return ctx.types[s.type_id].element;
}
recursive fn check_body_match(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, n: const Node&, expected: i64, patch: CheckBodyUpdate&) -> i64 {
    if n.aux != -1 || expected != TYPE_I64 || check_body_expr(ctx, out, state, n.left, TYPE_I64) != TYPE_I64 { return -1; }
    var patterns: i64[32] = [0; 32]; var count = 0; var wildcard = false; var nonconstant = false;
    let saved = state.scope;
    var arm = n.first;
    while arm >= 0 {
        if wildcard || !check_body_patchable(out, arm) { return -1; }
        let a: const Node& = ctx.nodes[arm];
        if a.kind != N_ARM || a.third >= 0 || !check_body_patchable(out, a.left) { return -1; }
        let pattern: const Node& = ctx.nodes[a.left];
        if pattern.left >= 0 { return -1; }
        wildcard = (pattern.flags & F_DEFAULT) != 0;
        if !wildcard {
            let item = pattern.first;
            if count == patterns.len || !check_body_patchable(out, item) { return -1; }
            let literal: const Node& = ctx.nodes[item];
            if literal.kind != N_INTEGER || literal.next >= 0 || (literal.flags & F_UNSIGNED) != 0 { return -1; }
            for i in 0..count { if patterns[i] == literal.integer { return -1; } }
            patterns[count] = literal.integer; count += 1;
            if !check_body_patch(out, item, CheckBodyUpdate { flags: F_CHECKED, type_id: TYPE_I64 as i32 }) { return -1; }
        }
        state.scope = check_body_event(out, CHECK_BODY_SCOPE, arm, saved);
        if state.scope < 0 { return -1; }
        if !check_body_patch(out, arm, CheckBodyUpdate { scope: state.scope as i32 }) { return -1; }
        if check_body_expr(ctx, out, state, a.right, TYPE_I64) != TYPE_I64 || !state.reachable { return -1; }
        nonconstant = nonconstant || (check_body_nonconstant(out, a.right)) != 0;
        arm = a.next;
    }
    state.scope = saved;
    // The integer-constant match path also computes a width and a proof.
    if !wildcard || !nonconstant { return -1; }
    patch.aux = TYPE_I64 as i32; patch.flags |= CHECK_BODY_NONCONSTANT;
    return TYPE_I64;
}
recursive fn check_body_aggregate(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, n: const Node&, expected: i64) -> i64 {
    var item = n.first;
    if n.kind == N_RECORD {
        if n.right >= 0 || (n.flags & F_DEFAULT) != 0 { return -1; }
        let ty = check_body_type(ctx, out, state, n.left);
        if ty < 0 || ctx.types[ty].kind != TY_STRUCT { return -1; }
        var field = ctx.types[ty].first; var count = 0;
        while field >= 0 && item >= 0 {
            if !check_body_patchable(out, item) { return -1; }
            let init: const Node& = ctx.nodes[item]; let f: const Node& = ctx.nodes[field];
            if init.kind != N_BINDING || init.left >= 0 || init.aux >= 0 || init.flags != 0 ||
                init.token >= 0 && !check_body_same(ctx, init.token, f.token) { return -1; }
            if check_body_expr(ctx, out, state, init.right, f.type_id) != f.type_id { return -1; }
            if !check_body_patch(out, item, CheckBodyUpdate { type_id: f.type_id, symbol: field as i32 }) { return -1; }
            field = f.next; item = init.next; count += 1;
        }
        if count == 0 || field >= 0 || item >= 0 { return -1; }
        return ty;
    }
    if expected < 0 || ctx.types[expected].kind != TY_ARRAY || n.right >= 0 || n.third >= 0 { return -1; }
    let t: const Type& = ctx.types[expected];
    var count = 0;
    while item >= 0 {
        if check_body_expr(ctx, out, state, item, t.element) != t.element { return -1; }
        item = ctx.nodes[item].next; count += 1;
    }
    if count != t.count { return -1; }
    return expected;
}
recursive fn check_body_expr(ctx: const CheckBatchCtx&, out: CheckBatchOut&, state: CheckBodyState&, id: i64, expected: i64) -> i64 {
    let offset = id - out.base;
    if state.depth >= 128 || offset < 0 || offset >= out.apply_nodes.len { return -1; }
    // An error aborts the entire body, so only success restores the depth.
    state.depth += 1;
    let n: Node& = out.apply_nodes[offset]; let kind = n.kind;
    if !check_body_pristine(n) || (n.flags & (F_TAIL | F_EARLY | F_SYNTHETIC | F_UNSIGNED | F_NONLOCAL)) != 0 { return -1; }
    var patch = CheckBodyUpdate { flags: F_REACHABLE | F_CHECKED, scope: state.scope as i32 };
    var ty = -1;
    if kind == N_INTEGER { ty = TYPE_I64; if n.integer >= 0 { patch.proof = -1; } }
    else if kind == N_BOOL { ty = TYPE_BOOL; }
    else if kind == N_FLOAT { ty = TYPE_F64; }
    else if kind == N_NAME {
        if !check_body_simple_name(n) { return -1; }
        let symbol = check_body_name(ctx, out, state, n.token, 0);
        if !check_body_binding(ctx, out, symbol, patch) { return -1; }
        ty = patch.type_id as i64;
    } else if kind == N_BINARY {
        if n.aux != -1 { return -1; }
        let l = check_body_expr(ctx, out, state, n.left, -1);
        if !check_body_scalar(l) || check_body_expr(ctx, out, state, n.right, -1) != l { return -1; }
        let op = n.integer; let comparison = check_body_comparison(op);
        if l == TYPE_BOOL {
            if op != T_ANDAND && op != T_OROR { return -1; }
            ty = TYPE_BOOL;
        } else {
            if !comparison && op != T_PLUS && op != T_MINUS && op != T_MUL && op != T_DIV && op != T_MOD &&
                !(l == TYPE_I64 && (op == T_BITAND || op == T_BITOR || op == T_XOR)) { return -1; }
            patch.aux = l as i32; ty = l;
            if comparison { ty = TYPE_BOOL; }
        }
        patch.flags |= check_body_nonconstant(out, n.left) | check_body_nonconstant(out, n.right);
    } else if kind == N_UNARY {
        ty = check_body_expr(ctx, out, state, n.left, -1);
        if !(n.integer == T_MINUS && (ty == TYPE_I64 || ty == TYPE_F64) || n.integer == T_NOT && ty == TYPE_BOOL) { return -1; }
        patch.flags |= check_body_nonconstant(out, n.left);
    } else if kind == N_MEMBER {
        if n.aux >= 0 { return -1; }
        let source = check_body_expr(ctx, out, state, n.left, -1);
        if source < 0 || ctx.types[source].kind != TY_STRUCT { return -1; }
        var field = ctx.types[source].first;
        while field >= 0 && !check_body_same(ctx, ctx.nodes[field].token, n.token) { field = ctx.nodes[field].next; }
        if field < 0 || ctx.nodes[field].type_id < 0 { return -1; }
        ty = ctx.nodes[field].type_id; patch.symbol = field as i32;
        // Constant evaluation treats .len and .cap specially.
        patch.flags |= CHECK_BODY_NONCONSTANT;
        let token: const Token& = ctx.tokens[n.token];
        if token.end - token.start == 3 { patch.flags &= ~CHECK_BODY_NONCONSTANT; }
    } else if kind == N_INDEX {
        let source = check_body_expr(ctx, out, state, n.left, -1);
        if source < 0 || ctx.types[source].kind != TY_ARRAY || check_body_expr(ctx, out, state, n.right, TYPE_I64) != TYPE_I64 { return -1; }
        let index: const Node& = ctx.nodes[n.right];
        if index.kind == N_INTEGER {
            if index.integer < 0 || index.integer >= ctx.types[source].count { return -1; }
            patch.flags |= F_BOUNDS_PROVEN;
        } else if (check_body_nonconstant(out, n.right)) == 0 { return -1; }
        ty = ctx.types[source].element; patch.flags |= CHECK_BODY_NONCONSTANT;
    } else if kind == N_ARRAY || kind == N_RECORD {
        ty = check_body_aggregate(ctx, out, state, n, expected);
    } else if kind == N_CALL {
        ty = check_body_call(ctx, out, state, n, patch);
    } else if kind == N_MATCH {
        ty = check_body_match(ctx, out, state, n, expected, patch);
    } else if kind == N_BLOCK {
        ty = check_body_block(ctx, out, state, id, expected, patch);
    } else if kind == N_IF && expected == TYPE_VOID {
        if check_body_expr(ctx, out, state, n.left, TYPE_BOOL) != TYPE_BOOL ||
            check_body_expr(ctx, out, state, n.right, TYPE_VOID) < 0 { return -1; }
        let then_reaches = state.reachable;
        state.reachable = true;
        if n.third >= 0 && check_body_expr(ctx, out, state, n.third, TYPE_VOID) < 0 { return -1; }
        state.reachable = state.reachable || then_reaches; ty = TYPE_VOID;
    } else if (kind == N_WHILE || kind == N_FOR) && expected == TYPE_VOID {
        let saved = state.scope; let locals = state.local_count;
        state.scope = check_body_event(out, CHECK_BODY_SCOPE, id, saved);
        if state.scope < 0 { return -1; }
        patch.scope = state.scope as i32;
        if kind == N_WHILE {
            if check_body_expr(ctx, out, state, n.left, TYPE_BOOL) != TYPE_BOOL ||
                (check_body_nonconstant(out, n.left)) == 0 { return -1; }
        } else {
            if check_body_expr(ctx, out, state, n.left, CHECK_BODY_FOR_SOURCE) != TYPE_I64 || !check_body_patchable(out, n.first) { return -1; }
            let binding: const Node& = ctx.nodes[n.first];
            if binding.kind != N_BINDING || binding.flags != 0 || binding.left >= 0 || binding.next >= 0 ||
                !check_body_local(ctx, out, state, n.first, TYPE_I64, -2, 0) { return -1; }
        }
        if check_body_expr(ctx, out, state, n.right, TYPE_VOID) < 0 { return -1; }
        state.scope = saved; state.local_count = locals; state.reachable = true; ty = TYPE_VOID;
    } else if kind == N_RANGE && expected == CHECK_BODY_FOR_SOURCE {
        if check_body_expr(ctx, out, state, n.left, TYPE_I64) != TYPE_I64 ||
            check_body_expr(ctx, out, state, n.right, TYPE_I64) != TYPE_I64 { return -1; }
        ty = TYPE_I64;
    } else if kind == N_CAST {
        let target = check_body_type(ctx, out, state, n.right);
        let source = check_body_expr(ctx, out, state, n.left, -1);
        if !check_body_scalar(target) || !check_body_scalar(source) ||
            target == TYPE_BOOL && source == TYPE_F64 || target == TYPE_F64 && source == TYPE_BOOL { return -1; }
        ty = target; patch.flags |= CHECK_BODY_NONCONSTANT;
    } else if kind == N_ASSIGN && n.integer == T_ASSIGN {
        if !check_body_patchable(out, n.left) { return -1; }
        let lhs: const Node& = ctx.nodes[n.left];
        var dest = -1;
        if lhs.kind == N_NAME {
            if !check_body_simple_name(lhs) { return -1; }
            var place = CheckBodyUpdate {};
            if !check_body_binding(ctx, out, check_body_name(ctx, out, state, lhs.token, 0), place) { return -1; }
            dest = place.type_id as i64; place.proof = -2;
            if !check_body_patch(out, n.left, place) { return -1; }
        } else { dest = check_body_expr(ctx, out, state, n.left, -1); }
        if !check_body_scalar(dest) { return -1; }
        let symbol = check_body_write_root(ctx, out, n.left);
        if symbol > -10 || check_body_expr(ctx, out, state, n.right, dest) != dest { return -1; }
        // These writes touch initialized locals owned by this function.
        // They do not contribute to any caller's flow or effect summary.
        ty = TYPE_VOID;
    } else if kind == N_RETURN {
        if n.left >= 0 { return -1; }
        let result = ctx.types[ctx.nodes[out.function_node].type_id].element;
        if n.first >= 0 {
            if result == TYPE_VOID || check_body_expr(ctx, out, state, n.first, result) != result || ctx.nodes[n.first].next >= 0 ||
                check_body_event(out, CHECK_BODY_RETURN, n.first, state.scope, result) < 0 { return -1; }
        } else if result != TYPE_VOID { return -1; }
        patch.symbol = ctx.nodes[out.function_node].symbol;
        state.returns = true; state.reachable = false; ty = TYPE_VOID;
    } else if kind == N_EMPTY { ty = TYPE_VOID; }
    if ty == -1 || expected > TYPE_VOID && ty != expected { return -1; }
    state.depth -= 1;
    if !state.reachable { patch.flags |= F_DIVERGES; }
    // A terminal block has no raw type in the serial checker.
    if kind != N_BLOCK || state.reachable { patch.type_id = ty as i32; }
    if !check_body_write(out, n, offset, patch) { return -1; }
    return ty;
}

// Mirror the node order of check_validate_program and reuse its validators.
// The worker's Program shares input tables but owns its diagnostic sink.
// Extern normalization is the only AST write in these validators.
fn check_validate_program_nodes(p: Program&, first: i64, end: i64, elem_bad: const bool[:], has_optional: bool) -> bool {
    for node in first..end {
        if p.diagnostics.len != 0 { return false; }
        let n: const Node& = p.nodes[node];
        let kind = n.kind;
        let flags = n.flags;
        let tid = n.type_id;
        let tok = n.token;
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_TYPE_FN {
            if kind == N_FUNCTION && (flags & F_THREAD) != 0 { validation_thread_signature(p, node); }
            if (flags & F_EXTERN) != 0 && n.integer >= 0 && p.tokens[n.integer].text_len == 0 { return false; }
            validation_function(p, node);
            if kind != N_TYPE_FN && (flags & F_CHECKED) != 0 {
                if (flags & F_CHECKFREE) != 0 { p.has_checked_checkfree = true; }
            }
        }
        if kind == N_TYPE_ARRAY && tid >= 0 && tid < elem_bad.len && elem_bad[tid] { validation_element_layout(p, tid, tok); }
        if (flags & F_CHECKED) == 0 || tid < 0 { continue; }
        if (flags & F_ARRAY_JOIN) != 0 {
            diagnose(p, tok, "control-flow branches produce incompatible array types without a slice destination");
        }
        if tid < elem_bad.len && elem_bad[tid] { validation_element_layout(p, tid, tok); }
        if (kind == N_BLOCK || kind == N_IF || kind == N_LOOP || kind == N_MATCH) &&
           p.types[tid].kind == TY_FN {
            diagnose(p, tok, "a function value must be a function name or block literal");
        }
        if kind == N_INDEX || kind == N_CALL { validation_array_operation(p, node); }
        else if kind == N_ASSIGN { validation_assignment(p, node); }
        if kind == N_CALL {
            validation_thread_call(p, node);
            if validation_builtin(p, node, 23) { validation_index_of(p, node); }
        } else if kind == N_VARIABLE {
            validation_value_type(p, tid, tok);
            var binding = n.first;
            while binding >= 0 {
                validation_value_type(p, p.nodes[binding].type_id, p.nodes[binding].token);
                binding = p.nodes[binding].next;
            }
            if p.types[tid].kind == TY_FN { diagnose(p, tok, "function values cannot be stored"); }
        } else if kind == N_FIELD {
            if p.types[tid].kind == TY_FN { diagnose(p, tok, "function values cannot be stored"); }
        } else if kind == N_FOR {
            var binding = n.first;
            while binding >= 0 {
                let annotation = p.nodes[binding].left;
                if annotation >= 0 { validation_value_type(p, p.nodes[annotation].type_id, p.nodes[binding].token); }
                binding = p.nodes[binding].next;
            }
        } else if kind == N_CAST && n.right >= 0 && validation_varint(p, p.nodes[n.right].type_id) {
            diagnose(p, tok, "cannot cast to varint (varints are written at construction only)");
        } else if kind == N_BINARY && has_optional {
            var inspect = true;
            if n.integer == T_DOTEQ || n.integer == T_DOTNEQ || n.integer == T_ANDAND || n.integer == T_OROR { inspect = false; }
            if (n.integer == T_EQ || n.integer == T_NEQ) && n.left >= 0 && n.right >= 0 &&
               (p.nodes[n.left].kind == N_NULL || p.nodes[n.right].kind == N_NULL) { inspect = false; }
            if inspect && (validation_optional(p, n.left) || validation_optional(p, n.right)) {
                diagnose(p, tok, "optional reference must be narrowed before a value operation");
            }
        } else if kind == N_UNARY && has_optional {
            if (n.integer == T_MUL || n.integer == T_MINUS || n.integer == T_BITNOT ||
                n.integer == T_INC || n.integer == T_DEC) && validation_optional(p, n.left) {
                diagnose(p, tok, "optional reference must be narrowed before dereferencing");
            }
        } else if has_optional && (kind == N_MEMBER || kind == N_INDEX || kind == N_SLICE) {
            if validation_optional(p, n.left) { diagnose(p, tok, "optional reference must be narrowed before access"); }
        } else if kind == N_BLOCK {
            if n.last >= 0 && (p.nodes[n.last].flags & F_TAIL) != 0 && p.nodes[n.last].kind != N_RETURN {
                validation_control_value(p, n.last, node);
            }
        } else if kind == N_MATCH {
            var arm = n.first;
            while arm >= 0 { validation_control_value(p, p.nodes[arm].right, node); arm = p.nodes[arm].next; }
        } else if kind == N_BREAK {
            if n.symbol >= 0 { validation_control_value(p, n.left, n.symbol); }
        } else if kind == N_RETURN {
            var value = n.first;
            while value >= 0 {
                let type_id = p.nodes[value].type_id;
                if type_id >= 0 && p.types[type_id].kind == TY_FN { diagnose(p, tok, "function values cannot be returned"); }
                value = p.nodes[value].next;
            }
        } else if kind == N_ARRAY || kind == N_FILL {
            if p.types[tid].kind == TY_ARRAY && p.types[tid].element < 0 {
                diagnose(p, tok, "empty array element type was never determined");
            }
            validation_array_length(p, node);
        }
    }
    return p.diagnostics.len == 0;
}
fn check_validate_range(ctx: const CheckBatchCtx&, out: CheckBatchOut&) {
    var diagnostics: Diagnostic[>..] = [];
    var messages: u8[>..] = [];
    var local = ctx.program;
    local.diagnostics .= diagnostics;
    local.messages .= messages;
    local.has_checked_checkfree = false;
    if !check_validate_program_nodes(local, out.base, out.validation_end, ctx.elem_bad, ctx.has_optional) {
        out.status = 1; return;
    }
    out.checked_checkfree = local.has_checked_checkfree;
}
fn check_validate_parallel(p: Program&, c: Checker&) -> bool {
    if p.nodes.len < 32768 || p.diagnostics.len != 0 { return false; }

    let type_count = p.types.len;
    var elem_bad: bool[>..] = []; elem_bad.resize(type_count, false);
    var has_optional = false;
    var has_index_owners = false;
    for tid in 0..type_count {
        let t: const Type& = p.types[tid];
        if t.kind == TY_REF && (t.flags & TF_OPTIONAL) != 0 { has_optional = true; }
        if t.kind == TY_INT && t.index_type >= 0 && t.pool >= 0 { has_index_owners = true; }
        if t.kind == TY_ARRAY || t.kind == TY_SLICE {
            let elem = t.element;
            if root_struct_type(p, elem) || validation_zero_layout(p, elem) || (elem >= 0 && p.types[elem].kind == TY_FN) {
                elem_bad[tid] = true;
            }
        }
    }
    var relocs: CheckBodyReloc[>..] = [];
    var events: CheckBodyEvent[>..] = [];
    var outputs: CheckBatchOut[>..] = [];
    let count = p.nodes.len;
    let chunks = if p.jobs > 1 { p.jobs * 2 } else { 1 };
    for i in 0..chunks {
        let first = count * i / chunks;
        let end = count * (i + 1) / chunks;
        outputs.push(CheckBatchOut { base: first, relocs: relocs[..], events: events[..], scratch: c.batch_index[..0],
            apply_nodes: p.nodes[..0], validation_end: end,
            tables: CheckInstallTables { scopes: c.scopes[..0], symbols: p.symbols[..0],
                variables: c.variables[..0], variable_lookup: c.variable_lookup[..0] }, batches: c.batch_out[..0] });
    }
    let ctx = CheckBatchCtx { program: p, mode: 1, elem_bad: elem_bad[..], has_optional: has_optional,
        nodes: p.nodes[..], types: p.types[..], symbols: p.symbols[..], tokens: p.tokens[..], text: p.text[..],
        scopes: c.scopes[..], names: c.name_table[..], link_scopes: c.link_scopes[..], hashes: c.name_hashes[..],
        functions: c.batch_index[..], fixed_arrays: c.batch_index[..0], value_types: elem_bad[..0],
        install_batches: c.batch_out[..0], install_pending: c.batch_pending_apply[..0] };
    if chunks > 1 { gp_check_dispatch(p.jobs, ctx, outputs[..]); }
    else { check_validate_range(ctx, outputs[0]); }
    var checked_checkfree = false;
    for out in outputs {
        if out.status != 0 { return false; }
        checked_checkfree = checked_checkfree || out.checked_checkfree;
    }
    p.has_checked_checkfree = checked_checkfree;
    if has_index_owners { validation_index_owners(p); }
    for tid in 0..p.types.len {
        let t: const Type& = p.types[tid];
        if t.kind != TY_STRUCT { continue; }
        var field = t.first;
        while field >= 0 {
            let type_id = p.nodes[field].type_id;
            if type_id >= 0 && p.types[type_id].kind == TY_FN {
                diagnose(p, p.nodes[field].token, "function values cannot be stored in fields");
            }
            if validation_zero_layout(p, type_id) {
                diagnose(p, p.nodes[field].token, "field cannot use a zero-length array or an empty variant type");
            }
            validation_root_placement(p, type_id, p.nodes[field].token, "nested");
            field = p.nodes[field].next;
        }
    }
    return true;
}

// The serial BFS reports each reachable enum at its first use. If every enum
// is admissible, the BFS cannot emit a diagnostic, regardless of its seeds.
fn check_validate_types(p: Program&) {
    if p.nodes.len >= 32768 && p.diagnostics.len == 0 {
        var admissible = true;
        for tid in 0..p.types.len {
            if p.types[tid].kind == TY_ENUM && check_enum_fixed_reason(p, tid) != 0 {
                admissible = false; break;
            }
        }
        if admissible { return; }
    }
    check_validate_type_uses(p);
}

// Only cache closed scalar bodies. Every name must bind to a parameter
// of this function. Verify each used parameter type and the result before
// installing anything. Scope and symbol numbers belong to the new program.
struct WatchBodyPatch { bits: i32, type_id: i32, param: i32, aux: i32, flags: i64 }
struct WatchBodyRow {
    body_slot: i64, patch: i64, count: i64, event: i64, events: i64, result: i64,
    first_step: i64, scopes: i64, returns: bool,
}
var watch_body_slots: i32[>..] = [];
var watch_body_rows: WatchBodyRow[>..] = [];
var watch_body_patches: WatchBodyPatch[>..] = [];
var watch_body_events: CheckBodyEvent[>..] = [];
var watch_reused_bodies: i64 = 0;
var watch_reused_chk_bodies: i64 = 0;
var watch_reused_batch_bodies: i64 = 0;

fn watch_body_syntax(p: Program&, node: i64, slot: i64) -> bool {
    if slot < 0 || watch_syntax_slot(p, node) != slot { return false; }
    let n = p.nodes[node];
    let s = p.sources[p.tokens[n.token].source];
    let m = watch_modules[watch_source_modules[p.tokens[n.token].source]];
    let orig = parse_rebase_node(watch_nodes[slot], s.token_start - m.old_token, s.root - m.root - m.old_node);
    return n.kind == orig.kind && n.token == orig.token && n.integer == orig.integer &&
        n.left == orig.left && n.right == orig.right && n.third == orig.third && n.first == orig.first &&
        n.last == orig.last && n.next == orig.next && (n.flags & ~CHECK_BODY_FLAG_MASK) == (orig.flags & ~CHECK_BODY_FLAG_MASK);
}

fn watch_save_typed(p: Program&, c: Checker&, b: const CheckBodyBatch&) {
    if b.status != CHECK_BODY_PENDING || !b.installable || b.local_count > 0 || b.reloc_count == 0 { return; }
    let slot = watch_syntax_slot(p, b.function_node);
    if slot < 0 || slot < watch_body_slots.len && watch_body_slots[slot] >= 0 { return; }
    let f = p.nodes[b.function_node];
    let body_slot = watch_syntax_slot(p, b.base);
    if body_slot < 0 { return; }
    let start = watch_body_patches.len;
    for r in c.batch_relocs[b.reloc_at..b.reloc_at + b.reloc_count] {
        let offset = (r.bits as i64) & CHECK_BODY_OFFSET_MASK;
        if !watch_body_syntax(p, b.base + offset, body_slot + offset) { watch_body_patches.resize(start); return; }
        let n: const Node& = p.nodes[b.base + offset];
        var param: i32 = -1;
        if n.kind == N_NAME {
            var at = f.first; var pos = 0;
            while at >= 0 && p.nodes[at].symbol != n.symbol { at = p.nodes[at].next; pos++; }
            if at < 0 { watch_body_patches.resize(start); return; }
            param = pos as i32;
        } else if n.kind == N_RETURN { param = -2; }
        else if n.kind != N_BLOCK && n.kind != N_INTEGER && n.kind != N_FLOAT && n.kind != N_BOOL &&
                n.kind != N_UNARY && n.kind != N_BINARY && n.kind != N_EMPTY {
            watch_body_patches.resize(start); return;
        }
        watch_body_patches.push(WatchBodyPatch { bits: r.bits, type_id: n.type_id, param: param,
            aux: n.aux, flags: n.flags & CHECK_BODY_FLAG_MASK });
    }
    let event = watch_body_events.len;
    for e in c.batch_events[b.event_at..b.event_at + b.event_count] {
        var saved = e; saved.node -= b.base as i32; watch_body_events.push(saved);
    }
    if watch_body_slots.len <= slot { watch_body_slots.resize(slot + 1, -1); }
    watch_body_slots[slot] = watch_body_rows.len as i32;
    watch_body_rows.push(WatchBodyRow { body_slot: body_slot, patch: start, count: b.reloc_count, event: event, events: b.event_count,
        result: p.types[f.type_id].element, first_step: b.first_step, scopes: b.scope_count, returns: b.returns });
}

fn watch_restore_typed(p: Program&, c: Checker&, b: CheckBodyBatch&) {
    let slot = watch_syntax_slot(p, b.function_node);
    if slot < 0 || slot >= watch_body_slots.len || watch_body_slots[slot] < 0 { return; }
    let row = watch_body_rows[watch_body_slots[slot]];
    let f = p.nodes[b.function_node];
    if row.result != p.types[f.type_id].element || row.count > b.node_cap || row.events > b.event_cap ||
       watch_syntax_slot(p, b.base) != row.body_slot { return; }
    let patches = watch_body_patches[row.patch..row.patch + row.count];
    for patch in patches {
        let offset = (patch.bits as i64) & CHECK_BODY_OFFSET_MASK;
        if offset >= b.node_cap || !check_body_pristine(p.nodes[b.base + offset]) ||
           !watch_body_syntax(p, b.base + offset, row.body_slot + offset) { return; }
        if patch.param >= 0 {
            var at = f.first;
            for i in 0..patch.param { if at < 0 { return; } at = p.nodes[at].next; }
            if at < 0 || p.nodes[at].type_id != patch.type_id { return; }
        }
    }
    for patch, i in patches {
        let offset = (patch.bits as i64) & CHECK_BODY_OFFSET_MASK;
        let n: Node& = p.nodes[b.base + offset];
        n.type_id = patch.type_id; n.flags |= patch.flags;
        if (patch.bits & CHECK_BODY_AUX_WRITTEN) != 0 { n.aux = patch.aux; }
        if patch.param == -2 { n.symbol = f.symbol; }
        else if patch.param >= 0 {
            var at = f.first;
            for j in 0..patch.param { at = p.nodes[at].next; }
            n.symbol = p.nodes[at].symbol;
        }
        c.batch_relocs[b.reloc_at + i].bits = patch.bits;
    }
    for e, i in watch_body_events[row.event..row.event + row.events] {
        var copy = e; copy.node += b.base as i32; c.batch_events[b.event_at + i] = copy;
    }
    b.reloc_count = row.count; b.event_count = row.events; b.first_step = row.first_step;
    b.scope_count = row.scopes; b.installable = true; b.returns = row.returns;
    b.status = CHECK_BODY_PENDING; watch_reused_bodies++; watch_reused_batch_bodies++;
}

fn check_body_precheck_range(ctx: const CheckBatchCtx&, bucket: CheckBatchOut&) {
    // Readers only look up a local or a child after its successful visit.
    var scratch: i32[1024] = [0; 1024];
    for i in bucket.base..bucket.validation_end {
        let item: CheckBodyBatch& = bucket.batches[i];
        if item.status == CHECK_BODY_PENDING { continue; }
        var work = CheckBatchOut { function_node: item.function_node, base: item.base,
            relocs: bucket.relocs[item.reloc_at..item.reloc_at + item.node_cap],
            events: bucket.events[item.event_at..item.event_at + item.event_cap], scratch: scratch[..],
            apply_nodes: bucket.apply_nodes[item.base..item.base + item.node_cap],
            tables: bucket.tables, batches: bucket.batches[..0] };
        var state = CheckBodyState {};
        let result = ctx.types[ctx.nodes[item.function_node].type_id].element;
        if check_body_expr(ctx, work, state, item.base, TYPE_VOID) < 0 || state.reachable && result != TYPE_VOID {
            check_body_rollback(work.apply_nodes, work.relocs[..work.reloc_count]);
            continue;
        }
        item.reloc_count = work.reloc_count;
        item.event_count = work.event_count; item.first_step = work.first_step;
        item.scope_count = work.scope_count; item.local_count = work.local_count;
        item.installable = work.installable; item.returns = state.returns;
        item.status = CHECK_BODY_PENDING;
    }
}

fn gp_check_range(ctx: const CheckBatchCtx&, out: CheckBatchOut[:], begin: i64, end: i64) {
    if ctx.mode == 1 {
        for i in begin..end { check_validate_range(ctx, out[i]); }
        return;
    }
    if ctx.mode == 2 {
        for i in begin..end {
            check_body_install_range(ctx, out[i]);
        }
        return;
    }
    for i in begin..end { check_body_precheck_range(ctx, out[i]); }
}
fn gp_check_dispatch(jobs: i64, ctx: const CheckBatchCtx&, out: CheckBatchOut[:]) -> bool {
    gp_check_range(ctx, out, 0, out.len);
    return true;
}

fn check_body_candidate(p: Program&, id: i64) -> bool {
    let n: const Node& = p.nodes[id];
    return n.kind == N_FUNCTION && node_origin(p, id) < 0 && n.right >= 0 && n.left >= 0 && n.type_id >= 0 &&
        p.types[n.type_id].element >= 0 &&
        (n.flags & (F_GENERIC | F_RECURSIVE | F_EXTERN | F_DEFERRED | F_DEFAULT | F_PROPERTY | F_NONLOCAL | F_THREAD | F_LOCATED)) == 0 &&
        !library_node(p, id);
}
fn check_body_signature(p: Program&, id: i64) -> bool {
    let n: const Node& = p.nodes[id];
    let result = p.types[n.type_id].element;
    if node_named_results(p, id) >= 0 || result != TYPE_VOID && !check_body_scalar(result) { return false; }
    var param = n.first;
    while param >= 0 {
        let v: const Node& = p.nodes[param];
        if v.right >= 0 || !check_body_scalar(v.type_id) || (p.symbols[v.symbol].flags & S_LITERAL) != 0 { return false; }
        param = v.next;
    }
    return true;
}
fn check_body_checked_leaf(p: Program&, c: Checker&, id: i64) -> bool {
    // A body already checked serially can be a dependency if its summary
    // cannot change any caller's flow, result, roots or specialization.
    if (p.nodes[id].flags & F_DIVERGES) != 0 || check_environment_head(c, id) >= 0 ||
        c.scopes[p.nodes[id].scope].outer_exits >= 0 || check_specialization_head(c, id) >= 0 { return false; }
    if id < c.return_root_lists.len && c.return_root_lists[id].first >= 0 { return false; }
    for need in c.needs { if need.function_node == id { return false; } }
    if id < c.effect_lists.len {
        var at = c.effect_lists[id].first;
        while at >= 0 {
            let effect: const CheckEffect& = c.effects[at];
            let root: const Symbol& = p.symbols[effect.root];
            if root.owner != id || (root.flags & S_PARAMETER) != 0 || (effect.kind != 0 && effect.kind != 6) { return false; }
            at = effect.next;
        }
    }
    return true;
}
fn check_body_batch_start(p: Program&, c: Checker&, declarations: i64, wait_for_first_body: bool) {
    c.batch_deferred = 0;
    // Optional globals can force syntax-preserving clones of checked bodies.
    if p.jobs <= 1 || p.diagnostics.len != 0 || c.optional_globals ||
        p.nodes.len >= 2147483647 || p.symbols.len >= 2147483647 || p.types.len >= 2147483647 { return; }
    var candidates: i64[>..] = [];
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.owner >= 0 || s.node < 0 || s.scope < 0 || s.scope > 0 && c.scopes[s.scope].namespace_node < 0 ||
            !check_body_candidate(p, s.node) || !check_body_signature(p, s.node) { continue; }
        if (p.nodes[s.node].flags & F_CHECKED) == 0 && !check_need_active(c, s.node) {
            if watch_chk_replay_active {
                let wsl = watch_syntax_slot(p, s.node);
                if wsl >= 0 && wsl < watch_chk_fn_slots.len && watch_chk_fn_slots[wsl] >= 0 { continue; }
            }
            candidates.push(((p.nodes[s.node].right as i64) << 32) | s.node);
        }
    }
    if candidates.len < 64 { return; }

    var arrays: i32[>..] = [];
    var values: bool[>..] = []; values.resize(p.types.len, false);
    for id in 0..p.types.len {
        let t: const Type& = p.types[id];
        if check_body_scalar(id) { values[id] = true; }
        else if t.kind == TY_ARRAY && t.array_kind == A_FIXED && t.flags == 0 && t.size > 0 && t.count >= 0 &&
            t.length_storage < 0 && !t.length_explicit && check_body_scalar(t.element) {
            arrays.push(id as i32); values[id] = true;
        } else if t.kind == TY_STRUCT && t.flags == 0 && t.size > 0 && t.pool < 0 && t.declaration >= 0 {
            let decl: const Node& = p.nodes[t.declaration];
            if decl.kind != N_STRUCT || (decl.flags & (F_ROOT | F_CHECKED)) != F_CHECKED || decl.third >= 0 { continue; }
            var field = t.first; var valid = true;
            while field >= 0 {
                let f: const Node& = p.nodes[field];
                if f.kind != N_FIELD || (f.flags & (F_CONST | F_PAD)) != 0 || !check_body_scalar(f.type_id) { valid = false; break; }
                field = f.next;
            }
            values[id] = valid;
        }
    }
    if arrays.len == 0 && wait_for_first_body {
        // A local fixed-array annotation can be the first use of its type.
        // Let the first serial body intern its types in the normal DFS order.
        c.batch_deferred = declarations;
        return;
    }
    // -1 means no result, -2 means a serially checked dependency with
    // no caller-visible effects. Nonnegative entries index the output rows.
    c.batch_index.resize(p.symbols.len, -1);
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        if s.owner < 0 && s.node >= 0 && (p.nodes[s.node].flags & F_CHECKED) != 0 &&
            check_body_candidate(p, s.node) && check_body_signature(p, s.node) && check_body_checked_leaf(p, c, s.node) { c.batch_index[i] = -2; }
    }
    // The high half sorts by body base. Fence every speculative window at
    // the next base. Body traversal checks the fence before reading syntax.
    // Top-level signatures and nominal layout metadata are read-only.
    candidates[..].sort();
    var reloc_total = 0; var event_total = 0;
    for candidate, i in candidates {
        let body = candidate >> 32;
        let node = candidate & 4294967295;
        var cap = p.nodes[body].last - body + 32;
        if cap < 32 { cap = 32; } else if cap > CHECK_BODY_WINDOW { cap = CHECK_BODY_WINDOW; }
        var limit = p.nodes.len;
        if i + 1 < candidates.len { limit = candidates[i + 1] >> 32; }
        if cap > limit - body { cap = limit - body; }
        if i > 0 && (candidates[i - 1] >> 32) == body { cap = 0; }
        let events = cap / 5 + 8;
        c.batch_index[p.nodes[node].symbol] = i as i32;
        c.batch_out.push(CheckBodyBatch { base: body, reloc_at: reloc_total, event_at: event_total,
            function_node: node, node_cap: cap, event_cap: events });
        reloc_total += cap; event_total += events;
    }
    // Main reserves the backing arrays before workers receive their views.
    gp_grow_check_relocs(c.batch_relocs, reloc_total);
    gp_grow_check_events(c.batch_events, event_total);
    var outputs: CheckBatchOut[>..] = [];
    let buckets = p.jobs * 4;
    for i in 0..buckets {
        outputs.push(CheckBatchOut { base: candidates.len * i / buckets,
            relocs: c.batch_relocs[..], events: c.batch_events[..], scratch: c.batch_index[..0],
            apply_nodes: p.nodes[..],
            validation_end: candidates.len * (i + 1) / buckets,
            tables: CheckInstallTables { scopes: c.scopes[..0], symbols: p.symbols[..0],
                variables: c.variables[..0], variable_lookup: c.variable_lookup[..0] },
            batches: c.batch_out[..] });
    }
    let ctx = CheckBatchCtx { program: p, elem_bad: values[..0], nodes: p.nodes[..], types: p.types[..], symbols: p.symbols[..], tokens: p.tokens[..], text: p.text[..],
        scopes: c.scopes[..], names: c.name_table[..], link_scopes: c.link_scopes[..], hashes: c.name_hashes[..],
        functions: c.batch_index[..], fixed_arrays: arrays[..], value_types: values[..],
        install_batches: c.batch_out[..0], install_pending: c.batch_pending_apply[..0] };
    if watch_active {
        for i in 0..c.batch_out.len { watch_restore_typed(p, c, c.batch_out[i]); }
    }
    gp_check_dispatch(p.jobs, ctx, outputs[..]);
    if watch_active {
        for row in c.batch_out { watch_save_typed(p, c, row); }
    }
}

fn check_body_discard(p: Program&, c: Checker&, index: i64, invalidate_ready: bool = false) {
    let out: CheckBodyBatch& = c.batch_out[index];
    if out.status != CHECK_BODY_FALLBACK && out.status != CHECK_BODY_COMMITTED {
        check_body_rollback(p.nodes[out.base..out.base + out.node_cap],
            c.batch_relocs[out.reloc_at..out.reloc_at + out.reloc_count]);
        out.status = CHECK_BODY_FALLBACK;
        if invalidate_ready {
            // An earlier dependency walk can have cached readiness for an
            // uncommitted caller before another branch of its graph failed.
            for i in 0..c.batch_out.len {
                if c.batch_out[i].status == CHECK_BODY_READY { c.batch_out[i].status = CHECK_BODY_PENDING; }
            }
        }
    }
}

fn check_body_discard_function(p: Program&, c: Checker&, id: i64) {
    let symbol = p.nodes[id].symbol;
    if symbol < 0 || symbol >= c.batch_index.len { return; }
    let index = c.batch_index[symbol] as i64;
    if index >= 0 { check_body_discard(p, c, index, true); }
}

recursive fn check_body_batch_ready(p: Program&, c: Checker&, index: i64) -> bool {
    let status = c.batch_out[index].status;
    if status != CHECK_BODY_PENDING { return status == CHECK_BODY_READY || status == CHECK_BODY_COMMITTED; }
    c.batch_out[index].status = CHECK_BODY_VISITING;
    let base = c.batch_out[index].event_at;
    var at = c.batch_out[index].first_step;
    while at >= 0 {
        let e = c.batch_events[base + at];
        at = e.mapped as i64;
        if e.kind as i64 != CHECK_BODY_CALL { continue; }
        let target = c.batch_index[e.scope as i64] as i64;
        if target == -2 { continue; }
        if target < 0 || !check_body_batch_ready(p, c, target) {
            check_body_discard(p, c, index); return false;
        }
        if !c.batch_out[target].installable { c.batch_out[index].installable = false; }
    }
    c.batch_out[index].status = CHECK_BODY_READY;
    return true;
}
inline fn check_body_relocate(c: Checker&, base: i64, id: i64) -> i64 {
    if id <= -10 { return c.batch_events[base - id - 10].mapped as i64; }
    return id;
}
fn check_body_apply(nodes: Node[:], relocs: const CheckBodyReloc[:], events: const CheckBodyEvent[:]) {
    for reloc in relocs {
        let bits = reloc.bits as i64;
        if (bits & CHECK_BODY_RELOC_MASK) == 0 { continue; }
        let scope = (bits >> CHECK_BODY_SCOPE_SHIFT) & CHECK_BODY_EVENT_MASK;
        let local = check_body_local_symbol(bits);
        let n: Node& = nodes[bits & CHECK_BODY_OFFSET_MASK];
        if scope > 0 { n.scope = events[scope - 1].mapped; }
        if local > 0 { n.symbol = events[local - 1].mapped; }
    }
}
// Each replayed local is the sole declaration in a fresh scope. Retain
// its small-scope entry, using the identifier hash established by parsing.
fn check_declare_committed_local(p: Program&, c: Checker&, node: i64, scope: i64, owner: i64,
                                 slot: i64, ty: i64, proof: i64, previous: i64) -> i64 {
    let n: Node& = p.nodes[node];
    let token = n.token; let id = p.symbols.len;
    var symbol_flags = 0;
    if (n.flags & F_VAR) != 0 { symbol_flags = S_MUTABLE; }
    p.symbols.push(Symbol { name_token: token, type_id: ty, node: node, scope: scope,
        slot: slot, flags: symbol_flags, owner: owner });
    n.scope = scope as i32;
    let row: CheckScope& = c.scopes[scope];
    row.decl_count = 1;
    row.small_decls[0] = id as i32;
    row.small_hashes[0] = p.tokens[token].integer as! i32;
    let vi = c.variables.len;
    if c.variable_lookup.len == id { c.variable_lookup.push(vi); }
    else {
        c.variable_lookup.resize(id + 1, -1);
        c.variable_lookup[id] = vi;
    }
    c.flow_clock += 1;
    c.variables.push(CheckVariable { symbol: id, assigned: true, maybeassigned: true,
        readonly: n.kind == N_BINDING, next_frame: previous, nonnegative: proof, born: c.flow_clock });
    return id;
}
recursive fn check_body_commit(p: Program&, c: Checker&, id: i64, index: i64) {
    let out = c.batch_out[index];
    let path = c.need_path; let root_scope = p.nodes[id].scope;
    var previous_variable = c.scopes[root_scope].first_variable;
    var slot = check_list_count(p, p.nodes[id].first);
    c.need_path = c.need_frames.len;
    c.need_frames.push(CheckNeedFrame { function_node: id, parent: path });
    // A ready dependency graph is acyclic and contains no unchecked serial
    // callers. Its calls can resume replay without another active-stack scan.
    p.nodes[id].flags |= F_REACHABLE;
    for i in 0..out.event_count {
        let e = c.batch_events[out.event_at + i];
        let kind = e.kind as i64; let node = e.node as i64;
        if kind == CHECK_BODY_SCOPE {
            var parent: i64 = root_scope;
            if e.scope >= 0 { parent = c.batch_events[out.event_at + e.scope as i64].mapped as i64; }
            var depth = c.scopes[parent].depth;
            if e.value != 1 { depth += 1; }
            let scope = c.scopes.len;
            c.scopes.push(CheckScope { parent: parent, function_node: id, depth: depth, frame_root: root_scope });
            c.batch_events[out.event_at + i].mapped = scope as i32;
        } else if kind == CHECK_BODY_LOCAL {
            let scope = c.batch_events[out.event_at + e.scope as i64].mapped as i64;
            let proof = check_body_relocate(c, out.event_at, e.value as i64);
            let vi = c.variables.len;
            let symbol = check_declare_committed_local(p, c, node, scope, id, slot, p.nodes[node].type_id as i64, proof, previous_variable);
            previous_variable = vi; slot += 1;
            c.batch_events[out.event_at + i].mapped = symbol as i32;
        } else if kind == CHECK_BODY_CALL {
            if (p.nodes[node].flags & F_CHECKED) != 0 {
                p.nodes[node].flags |= F_REACHABLE;
                if c.needs.len == 0 {
                    c.need_edges.push(CheckNeedEdge { function_node: node, token: e.value as i64, path: c.need_path });
                } else { check_reuse_needs(p, c, node, e.value as i64); }
            } else { check_body_commit(p, c, node, c.batch_index[e.scope as i64] as i64); }
        } else if kind == CHECK_BODY_RETURN {
            let result = new_node(p, N_TYPE_ARG, p.nodes[node].token);
            p.nodes[result].type_id = e.value;
        }
    }
    c.scopes[root_scope].first_variable = previous_variable;
    c.batch_out[index].status = CHECK_BODY_COMMITTED;
    c.batch_pending_apply.push(index as i32);
    p.nodes[id].flags |= F_CHECKED;
    if out.returns { p.nodes[id].flags |= F_RETURNS; }
    c.need_path = path;
    c.batch_committed += 1;
}
// Only call and return events affect allocation order across frames. The
// planner runs a closed, ready graph while the serial checker is suspended.
recursive fn check_body_plan(p: Program&, c: Checker&, id: i64, index: i64, slots: CheckBodySlots&) {
    let out = c.batch_out[index];
    let root = p.nodes[id].scope;
    let prior = c.scopes[root].first_variable;
    c.batch_out[index].install = CheckBodyInstall { function_node: id, root_scope: root,
        root_depth: c.scopes[root].depth, scope_base: slots.scope, symbol_base: slots.symbol,
        variable_base: slots.variable, flow_base: slots.flow, first_slot: check_list_count(p, p.nodes[id].first), previous: prior };
    slots.scope += out.scope_count;
    slots.symbol += out.local_count;
    slots.variable += out.local_count;
    slots.flow += out.local_count;
    if out.local_count > 0 { c.scopes[root].first_variable = slots.variable - 1; }
    let path = c.need_path;
    c.need_path = c.need_frames.len;
    c.need_frames.push(CheckNeedFrame { function_node: id, parent: path });
    p.nodes[id].flags |= F_REACHABLE;
    var at = out.first_step;
    while at >= 0 {
        let e: CheckBodyEvent& = c.batch_events[out.event_at + at];
        at = e.mapped as i64;
        let node = e.node as i64;
        if e.kind as i64 == CHECK_BODY_RETURN {
            e.scope = slots.node as i32;
            slots.node += 1;
        } else if (p.nodes[node].flags & F_CHECKED) != 0 {
            p.nodes[node].flags |= F_REACHABLE;
            c.need_edges.push(CheckNeedEdge { function_node: node, token: e.value as i64, path: c.need_path });
        } else { check_body_plan(p, c, node, c.batch_index[e.scope as i64] as i64, slots); }
    }
    c.need_path = path;
    p.nodes[id].flags |= F_CHECKED;
    if out.returns { p.nodes[id].flags |= F_RETURNS; }
    c.batch_out[index].status = CHECK_BODY_COMMITTED;
    c.batch_pending_apply.push(index as i32);
    c.batch_committed += 1;
}

fn check_body_install(tokens: const Token[:], row: CheckBatchOut&, out: const CheckBodyBatch&) {
    let events = row.events[out.event_at..out.event_at + out.event_count];
    let relocs = row.relocs[out.reloc_at..out.reloc_at + out.reloc_count];
    let nodes = row.apply_nodes[out.base..out.base + out.node_cap];
    let install = out.install;
    if install.function_node >= 0 {
        let scopes = row.tables.scopes[install.scope_base..install.scope_base + out.scope_count];
        let symbols = row.tables.symbols[install.symbol_base..install.symbol_base + out.local_count];
        let variables = row.tables.variables[install.variable_base..install.variable_base + out.local_count];
        let lookup = row.tables.variable_lookup[install.symbol_base..install.symbol_base + out.local_count];
        var scope_count = 0; var local_count = 0;
        var previous = install.previous;
        for e, i in events {
            if e.kind as i64 == CHECK_BODY_SCOPE {
                var parent = install.root_scope;
                var depth = install.root_depth;
                if e.scope >= 0 {
                    parent = events[e.scope].mapped as i64;
                    depth = scopes[parent - install.scope_base].depth;
                }
                if e.value != 1 { depth += 1; }
                scopes[scope_count] = CheckScope { parent: parent, function_node: install.function_node, depth: depth, frame_root: install.root_scope };
                events[i].mapped = (install.scope_base + scope_count) as i32;
                scope_count += 1;
            } else if e.kind as i64 == CHECK_BODY_LOCAL {
                let local_node = e.node as i64 - out.base;
                let n: Node& = nodes[local_node];
                let token = n.token as i64;
                let scope = events[e.scope].mapped;
                let symbol = install.symbol_base + local_count;
                let variable = install.variable_base + local_count;
                var flags = 0;
                if (n.flags & F_VAR) != 0 { flags = S_MUTABLE; }
                symbols[local_count] = Symbol { name_token: token, type_id: n.type_id as i64,
                    node: e.node as i64, scope: scope as i64, slot: install.first_slot + local_count,
                    flags: flags, owner: install.function_node };
                n.scope = scope;
                let local: CheckScope& = scopes[(scope as i64) - install.scope_base];
                local.decl_count = 1; local.small_decls[0] = symbol as i32;
                local.small_hashes[0] = tokens[token].integer as! i32;
                var proof = e.value as i64;
                if proof <= -10 { proof = events[-proof - 10].mapped as i64; }
                variables[local_count] = CheckVariable { symbol: symbol, assigned: true, maybeassigned: true,
                    readonly: n.kind == N_BINDING, next_frame: previous, nonnegative: proof, born: install.flow_base + local_count + 1 };
                lookup[local_count] = variable;
                events[i].mapped = symbol as i32;
                previous = variable; local_count += 1;
            } else if e.kind as i64 == CHECK_BODY_RETURN {
                row.apply_nodes[e.scope] = Node { kind: N_TYPE_ARG as i32,
                    token: nodes[(e.node as i64) - out.base].token, type_id: e.value };
            }
        }
    }
    check_body_apply(nodes, relocs, events);
}

fn check_body_install_range(ctx: const CheckBatchCtx&, row: CheckBatchOut&) {
    for at in row.base..row.validation_end {
        check_body_install(ctx.tokens, row, ctx.install_batches[ctx.install_pending[at] as i64]);
    }
}

// Publish before cloning or inspecting checked bodies. The full installer
// also uses this barrier before returning from a closed replay to DFS.
fn check_body_flush(p: Program&, c: Checker&) {
    let count = c.batch_pending_apply.len;
    if count == 0 { return; }
    var row = CheckBatchOut { relocs: c.batch_relocs[..], events: c.batch_events[..], scratch: c.batch_index[..0],
        apply_nodes: p.nodes[..],
        tables: CheckInstallTables { scopes: c.scopes[..], symbols: p.symbols[..],
            variables: c.variables[..], variable_lookup: c.variable_lookup[..] }, batches: c.batch_out[..0] };
    let tokens = p.tokens[..];
    if count < 32 || p.jobs <= 1 {
        for index in c.batch_pending_apply {
            check_body_install(tokens, row, c.batch_out[index]);
        }
    } else {
        var outputs: CheckBatchOut[>..] = [];
        var buckets = p.jobs * 2;
        if buckets > count { buckets = count; }
        // Each index occurs once. Body windows were fenced at precheck, and
        // the planner gave each install its own symbol, scope and flow rows.
        for i in 0..buckets {
            row.base = count * i / buckets;
            row.validation_end = count * (i + 1) / buckets;
            outputs.push(row);
        }
        var empty: bool[>..] = [];
        let ctx = CheckBatchCtx { program: p, mode: 2, elem_bad: empty[..],
            nodes: p.nodes[..0], types: p.types[..0], symbols: p.symbols[..0], tokens: tokens, text: p.text[..0],
            scopes: c.scopes[..0], names: c.name_table[..0], link_scopes: c.link_scopes[..0], hashes: c.name_hashes[..0],
            functions: c.batch_index[..0], fixed_arrays: c.batch_index[..0], value_types: empty[..],
            install_batches: c.batch_out[..], install_pending: c.batch_pending_apply[..] };
        gp_check_dispatch(p.jobs, ctx, outputs[..]);
    }
    c.batch_pending_apply.clear();
}

fn check_body_commit_root(p: Program&, c: Checker&, id: i64, index: i64) {
    let out: const CheckBodyBatch& = c.batch_out[index];
    var at = out.first_step;
    if out.installable && !c.optional_globals && c.needs.len == 0 {
        while at >= 0 {
            let e: const CheckBodyEvent& = c.batch_events[out.event_at + at];
            at = e.mapped as i64;
            if e.kind as i64 != CHECK_BODY_CALL || (p.nodes[e.node].flags & F_CHECKED) != 0 { continue; }
            let start_symbol = p.symbols.len;
            var slots = CheckBodySlots { scope: c.scopes.len, symbol: start_symbol,
                variable: c.variables.len, flow: c.flow_clock, node: p.nodes.len };
            check_body_plan(p, c, id, index, slots);
            if c.variable_lookup.len < start_symbol { c.variable_lookup.resize(start_symbol, -1); }
            gp_grow_nodes(p.nodes, slots.node);
            gp_grow_check_scopes(c.scopes, slots.scope);
            gp_grow_check_symbols(p.symbols, slots.symbol);
            gp_grow_check_variables(c.variables, slots.variable);
            gp_grow_check_variable_lookup(c.variable_lookup, slots.symbol);
            c.flow_clock = slots.flow;
            check_body_flush(p, c);
            return;
        }
    }
    check_body_commit(p, c, id, index);
}

fn check_body_batch_stats(p: Program&, c: Checker&) {
    var setting: u8[>..] = [];
    if !env("GOOSE_CHECK_BATCH_STATS", setting) { return; }
    var ready = 0;
    for index in 0..c.batch_out.len { if check_body_batch_ready(p, c, index) { ready += 1; } }
    var line: u8[>..] = [];
    line.append("body precheck jobs="); line.format(p.jobs);
    line.append(" prechecked="); line.format(ready);
    line.append(" fallback="); line.format(c.batch_out.len - ready);
    line.append(" committed="); line.format(c.batch_committed);
    line.push(10); write_stderr(line);
}

// =========================================================================
// Resident --watch checked-body replay for ordinary top-level functions
// =========================================================================
let WCHK_TY_INVALID: u8 = 0;
let WCHK_TY_IDENT: u8 = 1;
let WCHK_TY_REF: u8 = 2;
let WCHK_TY_SLICE: u8 = 3;
let WCHK_TY_ARRAY: u8 = 4;
let WCHK_TY_CONST: u8 = 5;
let WCHK_TY_TUPLE: u8 = 6;
let WCHK_TY_VAR_ENUM: u8 = 7;
let WCHK_TY_NOMINAL: u8 = 8;
let WCHK_TY_VARIANT_PAYLOAD: u8 = 9;

let WCHK_SYM_NONE: u8 = 0;
let WCHK_SYM_TOP: u8 = 1;
let WCHK_SYM_PARAM: u8 = 2;
let WCHK_SYM_LOCAL: u8 = 3;
let WCHK_SYM_SPEC: u8 = 4;
let WCHK_SYM_BODY_NODE: u8 = 5;
let WCHK_SYM_DECL_MEMBER: u8 = 6;
let WCHK_SYM_BUILTIN: u8 = 7;
let WCHK_SYM_TY_DECL: u8 = 8;
let WCHK_SYM_SELF_FN: u8 = 9;
let WCHK_SYM_TPARAM: u8 = 10;

let WCHK_AUX_RAW: u8 = 0;
let WCHK_AUX_TYPE: u8 = 1;
let WCHK_AUX_BODY_NODE: u8 = 2;
let WCHK_AUX_BASE_TOK: u8 = 4;
let WCHK_AUX_DYN_TOK: u8 = 5;

struct WatchChkDynTok {
    integer: i64 = 0,
    start_rel: i32 = 0, end_rel: i32 = 0,
    str_start: i32 = -1, str_len: i32 = 0,
    line: i32 = 1, src_id: i32 = -1, mod_id: i32 = -1,
    kind: u8 = 0, flags: u8 = 0,
}

struct WatchChkTypeRec { kind: u8 = 0, a: i32 = -1, b: i32 = -1, c: i64 = 0, d: i64 = 0, e: i32 = -1, first: i32 = 0, count: i32 = 0 }
struct WatchChkModDep { src_id: i32 = -1, mod_id: i32 = -1 }
struct WatchChkGlobUse { sym: i32 = -1, kind: u8 = 0, after_call: i32 = 0, tok_src: i32 = -1, tok_mod: i32 = -1, tok_off: i32 = 0 }
struct WatchChkRecGlobUse { sym: i32 = -1, kind: u8 = 0, call_at: i32 = 0, tok: i32 = -1 }
struct WatchChkSumMemo { valid: bool = false, ok: bool = false, flags: i64 = 0, ret_tid: i64 = -1, eff_h: u64 = 0, rr_h: u64 = 0 }
struct WatchChkScope { parent: i32 = -1, rel_depth: i32 = 0 }
struct WatchChkSym {
    flags: i64 = 0, offset: i64 = 0,
    type_id: i32 = -1, index: i32 = -1, slot: i32 = -1, scope: i32 = -1,
    node_ref: i32 = -1, tok_src: i32 = -1, tok_mod: i32 = -1, tok_off: i32 = 0,
}
struct WatchChkNode {
    target_ref: i32 = -1,
    integer: i64 = 0, flags: i64 = 0,
    kind: i32 = 0,
    has_tok: u8 = 0, sym_kind: u8 = 0, aux_kind: u8 = 0, int_is_tok: u8 = 0,
    tok_src: i32 = -1, tok_mod: i32 = -1, tok_off: i32 = 0,
    int_src: i32 = -1, int_mod: i32 = -1, int_off: i32 = 0,
    first: i32 = -1, last: i32 = -1, next: i32 = -1,
    left: i32 = -1, right: i32 = -1, third: i32 = -1,
    type_id: i32 = -1, sym_val: i32 = -1, sym_val2: i32 = -1,
    scope: i32 = -1, aux: i32 = -1,
}
struct WatchChkExtra {
    target_ref: i32 = -1, coerced_tid: i32 = -1,
    origin_kind: u8 = 0, origin_a: i32 = -1, origin_b: i32 = -1, origin_mod: i32 = -1,
    wide_aux: i64 = -1,
}
struct WatchChkBind { param_kind: u8 = 0, literal: u8 = 0, param_ord: i32 = 0, val_tid: i32 = -1 }
let WCHK_CALL_SCC_INTERNAL: u8 = 3;

struct WatchChkCall {
    is_spec: u8 = 0, spec_slot: i32 = -1,
    sym: i32 = -1, spec_entry: i32 = -1,
    bind_first: i32 = 0, bind_count: i32 = 0, op_res_tid: i32 = -1,
    tok_src: i32 = -1, tok_mod: i32 = -1, tok_off: i32 = 0,
    exp_flags: i64 = 0, exp_ret_tid: i32 = -1, exp_eff_h: u64 = 0, exp_rr_h: u64 = 0,
}
struct WatchChkScc {
    root_slot: i64 = -1,
    mem_first: i32 = 0, mem_count: i32 = 0,
    has_eff_or_rr: u8 = 0,
}
struct WatchChkCg {
    fn_slot: i64 = -1,
    src_id: i32 = -1, mod_id: i32 = -1,
    edge_first: i32 = 0, edge_count: i32 = 0,
    closed: u8 = 0, refused: u8 = 0,
}
struct WatchChkOpRec { op: i32 = 0, left_tid: i32 = -1, right_tid: i32 = -1, res_tid: i32 = -1 }
struct WatchChkEff { root_enc: i32 = -1, kind: i32 = 0 }
struct WatchChkRR { index: i32 = 0, root_enc: i32 = -1, kind: i32 = 0 }
struct WatchChkFn {
    fn_slot: i64 = -1, body_slot: i64 = -1, mod_id: i32 = -1, src_id: i32 = -1,
    body_root_ref: i32 = -1, fn_flags: i64 = 0, result_tid: i32 = -1,
    scope_first: i32 = 0, scope_count: i32 = 0,
    sym_first: i32 = 0, sym_count: i32 = 0,
    node_first: i32 = 0, node_count: i32 = 0, synth_count: i32 = 0,
    extra_first: i32 = 0, extra_count: i32 = 0,
    call_first: i32 = 0, call_count: i32 = 0, spec_count: i32 = 0,
    eff_first: i32 = 0, eff_count: i32 = 0,
    rr_first: i32 = 0, rr_count: i32 = 0,
    dtok_first: i32 = 0, dtok_count: i32 = 0,
    exp_nodes: i32 = 0,
    mdep_first: i32 = 0, mdep_count: i32 = 0,
    guse_first: i32 = 0, guse_count: i32 = 0,
    req_ty_first: i32 = 0, req_ty_count: i32 = 0,
}
struct WatchChkParam { flags: i64 = 0, type_id: i32 = -1, sym_flags: i64 = 0, slot: i32 = 0 }
struct WatchChkSpec {
    k0: u64 = 0, k1: u64 = 0,
    orig_sym: i32 = -1, src_id: i32 = -1, mod_id: i32 = -1,
    bind_first: i32 = 0, bind_count: i32 = 0,
    param_first: i32 = 0, param_count: i32 = 0,
    body_root_ref: i32 = -1, fn_flags: i64 = 0, result_tid: i32 = -1,
    scope_first: i32 = 0, scope_count: i32 = 0,
    sym_first: i32 = 0, sym_count: i32 = 0,
    node_first: i32 = 0, node_count: i32 = 0, synth_count: i32 = 0,
    extra_first: i32 = 0, extra_count: i32 = 0,
    call_first: i32 = 0, call_count: i32 = 0, spec_count: i32 = 0,
    eff_first: i32 = 0, eff_count: i32 = 0,
    rr_first: i32 = 0, rr_count: i32 = 0,
    dtok_first: i32 = 0, dtok_count: i32 = 0,
    exp_nodes: i32 = 0,
    mdep_first: i32 = 0, mdep_count: i32 = 0,
    guse_first: i32 = 0, guse_count: i32 = 0,
    req_ty_first: i32 = 0, req_ty_count: i32 = 0,
}
struct WatchChkRecFrame {
    fn_node: i64 = -1, call_start: i64 = 0, guse_start: i64 = 0,
    warn0: i64 = 0, diag0: i64 = 0, def0: i64 = 0, env0: i64 = 0, oex0: i64 = 0,
    need0: i64 = 0, op0: i64 = 0, rend0: i64 = 0, fmt0: i64 = 0, comp0: i64 = 0,
    luse0: i64 = 0, ptee0: i64 = 0, cflt0: i64 = 0, lkill0: i64 = 0, imp0: i64 = 0,
    gvw0: i64 = 0, src0: i64 = 0, exp0: i64 = 0,
    child_warns: i64 = 0, child_gvw: i64 = 0, child_se: i64 = 0, child_srcs: i64 = 0, child_exp: i64 = 0,
    low_depth: i64 = 0, scc_pend0: i64 = 0,
    hit_backedge: bool = false, has_mutual: bool = false, scc_bad: bool = false,
}
struct WatchChkRecCall { sym: i32 = -1, tok: i32 = -1 }

// Persistent across watch rebuilds:
var watch_chk_env_h0: u64 = 0;
var watch_chk_env_h1: u64 = 0;
var watch_chk_decl_scopes: i64 = 0;
var watch_chk_miss_nonce: i64 = 0;
var watch_chk_types: WatchChkTypeRec[>..] = [];
var watch_chk_ty_ht_k0: u64[>..] = [];
var watch_chk_ty_ht_k1: u64[>..] = [];
var watch_chk_ty_ht_v: i32[>..] = [];
var watch_chk_tuple_elems: i32[>..] = [];
var watch_chk_fn_slots: i32[>..] = [];
var watch_chk_fns: WatchChkFn[>..] = [];
var watch_chk_scopes: WatchChkScope[>..] = [];
var watch_chk_syms: WatchChkSym[>..] = [];
var watch_chk_nodes: WatchChkNode[>..] = [];
var watch_chk_extras: WatchChkExtra[>..] = [];
var watch_chk_binds: WatchChkBind[>..] = [];
var watch_chk_calls: WatchChkCall[>..] = [];
var watch_chk_effs: WatchChkEff[>..] = [];
var watch_chk_rrs: WatchChkRR[>..] = [];
var watch_chk_dtoks: WatchChkDynTok[>..] = [];
var watch_chk_str_pool: u8[>..] = [];
var watch_chk_params: WatchChkParam[>..] = [];
var watch_chk_specs: WatchChkSpec[>..] = [];
var watch_chk_spec_ht_k0: u64[>..] = [];
var watch_chk_spec_ht_k1: u64[>..] = [];
var watch_chk_spec_ht_v: i32[>..] = [];
var watch_chk_mod_deps: WatchChkModDep[>..] = [];
var watch_chk_guses: WatchChkGlobUse[>..] = [];
var watch_chk_sccs: WatchChkScc[>..] = [];
var watch_chk_scc_members: i32[>..] = [];
var watch_chk_scc_mem_syms: i32[>..] = [];
var watch_chk_scc_root_slots: i32[>..] = [];
var watch_chk_cgs: WatchChkCg[>..] = [];
var watch_chk_cg_edges: i32[>..] = [];
var watch_chk_cg_slots: i32[>..] = [];
var watch_chk_req_tys: i32[>..] = [];
// Syntax-hash cache keyed by watch_syntax_slot (cleared only when watch_nodes is cleared).
var watch_syn_h_valid: u8[>..] = [];
var watch_syn_h0: u64[>..] = [];
var watch_syn_h1: u64[>..] = [];

// Per-build flags exposed to downstream passes (bridge globals live in cache.goose):
var watch_fn_spec_bind_h: u64[>..] = [];

// Per-build ephemeral state (cleared at begin/end of check_program_types):
var watch_chk_rec_active: bool = false;
var watch_chk_replay_active: bool = false;
var watch_chk_glob_var_writes: i64 = 0;
var watch_chk_glob_embeds: i64 = 0;
var watch_chk_spec_by_sym: i32[>..] = [];
var watch_chk_op_by_sym: i32[>..] = [];
var watch_chk_op_recs: WatchChkOpRec[>..] = [];
var watch_chk_rev_type_map: i32[>..] = [];
var watch_chk_decl_unlaid: u8[>..] = [];
var watch_chk_ty_ready: u8[>..] = [];
var watch_chk_dmem_k: i32[>..] = [];
var watch_chk_dmem_tid: i32[>..] = [];
var watch_chk_dmem_ord: i32[>..] = [];
var watch_chk_dmem_cnt: i64 = 0;
var watch_chk_dmem_built: bool = false;
var watch_chk_decl_ty_mstart: i32[>..] = [];
var watch_chk_decl_mem_nodes: i32[>..] = [];
var watch_chk_rec_frames: WatchChkRecFrame[>..] = [];
var watch_chk_rec_calls: WatchChkRecCall[>..] = [];
var watch_chk_rec_guses: WatchChkRecGlobUse[>..] = [];
var watch_chk_spec_stack: i32[>..] = [];
var watch_chk_tparam_stack: i32[>..] = [];
var watch_chk_ty_scratch: i32[>..] = [];
var watch_chk_empty_i32: i32[>..] = [];
var watch_chk_guse_undo_vi: i32[>..] = [];
var watch_chk_guse_undo_lit: i64[>..] = [];
var watch_chk_guse_undo_nn: i64[>..] = [];
var watch_chk_guse_undo_wr: i64[>..] = [];
var watch_chk_scc_pend_fns: i32[>..] = [];
var watch_chk_scc_pend_syms: i32[>..] = [];
var watch_chk_scc_pend_low: i64[>..] = [];
var watch_chk_fn_clean: u8[>..] = [];
var watch_chk_spec_clean: u8[>..] = [];
var watch_chk_scc_clean: u8[>..] = [];
var watch_chk_cg_clean: u8[>..] = [];
var watch_chk_scc_visited: u8[>..] = [];
var watch_chk_scc_spec_bases: i64[>..] = [];
var watch_chk_scc_dtok_bases: i64[>..] = [];
var watch_chk_skip_scc_slot: u8[>..] = [];
var watch_chk_sum_memo: WatchChkSumMemo[>..] = [];
var watch_chk_op_ht_k0: u64[>..] = [];
var watch_chk_op_ht_k1: u64[>..] = [];
var watch_chk_op_ht_v: i32[>..] = [];
var watch_chk_op_ht_synced: i64 = 0;
var watch_chk_ref_stats: i64[32] = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
var watch_chk_stats_enabled: bool = false;
struct WatchChkFnSlotUndo { slot: i64 = -1, prev: i32 = -1 }
// Replay-build admission rollback watermarks (used only if a replay build fails with diagnostics).
var watch_chk_added_fn_slots: WatchChkFnSlotUndo[>..] = [];
var watch_chk_added_scc_slots: WatchChkFnSlotUndo[>..] = [];
var watch_chk_added_cg_slots: WatchChkFnSlotUndo[>..] = [];
var watch_chk_mark_types: i64 = 0;
var watch_chk_mark_tuples: i64 = 0;
var watch_chk_mark_fns: i64 = 0;
var watch_chk_mark_scopes: i64 = 0;
var watch_chk_mark_syms: i64 = 0;
var watch_chk_mark_nodes: i64 = 0;
var watch_chk_mark_extras: i64 = 0;
var watch_chk_mark_binds: i64 = 0;
var watch_chk_mark_calls: i64 = 0;
var watch_chk_mark_effs: i64 = 0;
var watch_chk_mark_rrs: i64 = 0;
var watch_chk_mark_dtoks: i64 = 0;
var watch_chk_mark_strs: i64 = 0;
var watch_chk_mark_params: i64 = 0;
var watch_chk_mark_specs: i64 = 0;
var watch_chk_mark_mdeps: i64 = 0;
var watch_chk_mark_guses: i64 = 0;
var watch_chk_mark_sccs: i64 = 0;
var watch_chk_mark_scc_mems: i64 = 0;
var watch_chk_mark_cgs: i64 = 0;
var watch_chk_mark_cg_edges: i64 = 0;
var watch_chk_mark_req_tys: i64 = 0;

fn watch_chk_clear_syn_cache() {
    watch_syn_h_valid.clear(); watch_syn_h0.clear(); watch_syn_h1.clear();
}

fn watch_chk_remap_modules(old_to_new_mod: const i32[:], old_to_new_node_off: const i64[:]) {
    watch_chk_clear_syn_cache();
    watch_body_slots.clear(); watch_body_rows.clear(); watch_body_patches.clear(); watch_body_events.clear();
    if !watch_chk_env_valid { return; }
    let nm = old_to_new_mod.len;
    var in_fn_slots: u8[>..] = [];
    in_fn_slots.resize(watch_chk_fns.len, 0);
    for eidx in watch_chk_fn_slots {
        if eidx >= 0 && (eidx as i64) < in_fn_slots.len { in_fn_slots[eidx] = 1; }
    }
    for fi in 0..watch_chk_fns.len {
        let entry: WatchChkFn& = watch_chk_fns[fi];
        let om = entry.mod_id as i64;
        var ok = om >= 0 && om < nm && old_to_new_mod[om] >= 0 && entry.fn_slot >= 0;
        if ok {
            for mdi in entry.mdep_first..entry.mdep_first + entry.mdep_count {
                let dmod = watch_chk_mod_deps[mdi].mod_id as i64;
                if dmod < 0 || dmod >= nm || old_to_new_mod[dmod] < 0 { ok = false; break; }
            }
        }
        if ok {
            for exi in entry.extra_first..entry.extra_first + entry.extra_count {
                if watch_chk_extras[exi].origin_kind == 2 {
                    let omod = watch_chk_extras[exi].origin_mod as i64;
                    if omod < 0 || omod >= nm || old_to_new_mod[omod] < 0 { ok = false; break; }
                }
            }
        }
        if ok {
            let shift = old_to_new_node_off[om];
            entry.mod_id = old_to_new_mod[om];
            entry.fn_slot += shift;
            if entry.body_slot >= 0 { entry.body_slot += shift; }
            for mdi in entry.mdep_first..entry.mdep_first + entry.mdep_count {
                let dmod = watch_chk_mod_deps[mdi].mod_id as i64;
                watch_chk_mod_deps[mdi].mod_id = old_to_new_mod[dmod];
            }
            for exi in entry.extra_first..entry.extra_first + entry.extra_count {
                if watch_chk_extras[exi].origin_kind == 2 {
                    let omod = watch_chk_extras[exi].origin_mod as i64;
                    watch_chk_extras[exi].origin_mod = old_to_new_mod[omod];
                }
            }
        } else {
            entry.mod_id = -1;
            entry.fn_slot = -1;
            entry.body_slot = -1;
        }
    }
    watch_chk_fn_slots.clear();
    for fi in 0..watch_chk_fns.len {
        if in_fn_slots[fi] == 0 { continue; }
        let fs = watch_chk_fns[fi].fn_slot;
        if fs < 0 || watch_chk_fns[fi].mod_id < 0 { continue; }
        if watch_chk_fn_slots.len <= fs { watch_chk_fn_slots.resize(fs + 1, -1); }
        watch_chk_fn_slots[fs] = fi as i32;
    }
    for si in 0..watch_chk_specs.len {
        let sp: WatchChkSpec& = watch_chk_specs[si];
        let om = sp.mod_id as i64;
        var ok = om >= 0 && om < nm && old_to_new_mod[om] >= 0;
        if ok {
            for mdi in sp.mdep_first..sp.mdep_first + sp.mdep_count {
                let dmod = watch_chk_mod_deps[mdi].mod_id as i64;
                if dmod < 0 || dmod >= nm || old_to_new_mod[dmod] < 0 { ok = false; break; }
            }
        }
        if ok {
            for exi in sp.extra_first..sp.extra_first + sp.extra_count {
                if watch_chk_extras[exi].origin_kind == 2 {
                    let omod = watch_chk_extras[exi].origin_mod as i64;
                    if omod < 0 || omod >= nm || old_to_new_mod[omod] < 0 { ok = false; break; }
                }
            }
        }
        if ok {
            sp.mod_id = old_to_new_mod[om];
            for mdi in sp.mdep_first..sp.mdep_first + sp.mdep_count {
                let dmod = watch_chk_mod_deps[mdi].mod_id as i64;
                watch_chk_mod_deps[mdi].mod_id = old_to_new_mod[dmod];
            }
            for exi in sp.extra_first..sp.extra_first + sp.extra_count {
                if watch_chk_extras[exi].origin_kind == 2 {
                    let omod = watch_chk_extras[exi].origin_mod as i64;
                    watch_chk_extras[exi].origin_mod = old_to_new_mod[omod];
                }
            }
        } else {
            sp.mod_id = -1;
        }
    }
    watch_chk_scc_root_slots.clear();
    for scci in 0..watch_chk_sccs.len {
        let scc: WatchChkScc& = watch_chk_sccs[scci];
        var ok = scc.root_slot >= 0 && scc.mem_count > 0;
        if ok {
            for k in 0..(scc.mem_count as i64) {
                let mi = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
                if mi < 0 || mi >= watch_chk_fns.len || watch_chk_fns[mi].mod_id < 0 || watch_chk_fns[mi].fn_slot < 0 {
                    ok = false; break;
                }
            }
        }
        if ok {
            let root_mi = watch_chk_scc_members[scc.mem_first] as i64;
            let rs = watch_chk_fns[root_mi].fn_slot;
            scc.root_slot = rs;
            if watch_chk_scc_root_slots.len <= rs { watch_chk_scc_root_slots.resize(rs + 1, -1); }
            watch_chk_scc_root_slots[rs] = scci as i32;
        } else {
            scc.root_slot = -1;
        }
    }
    watch_chk_cg_slots.clear();
    for cgi in 0..watch_chk_cgs.len {
        let cg: WatchChkCg& = watch_chk_cgs[cgi];
        let om = cg.mod_id as i64;
        if om >= 0 && om < nm && old_to_new_mod[om] >= 0 && cg.fn_slot >= 0 {
            cg.mod_id = old_to_new_mod[om];
            cg.fn_slot += old_to_new_node_off[om];
            let fs = cg.fn_slot;
            if watch_chk_cg_slots.len <= fs { watch_chk_cg_slots.resize(fs + 1, -1); }
            watch_chk_cg_slots[fs] = cgi as i32;
        } else {
            cg.mod_id = -1;
            cg.fn_slot = -1;
        }
    }
    // Compact dead superseded slices out of the disjoint checker replay arenas
    // without changing WatchChkFn / WatchChkSpec indices (preserving replay_key!).
    var live_nodes: i64 = 0;
    for fi in 0..watch_chk_fns.len {
        if watch_chk_fns[fi].mod_id >= 0 { live_nodes += watch_chk_fns[fi].node_count as i64; }
    }
    for si in 0..watch_chk_specs.len {
        if watch_chk_specs[si].mod_id >= 0 { live_nodes += watch_chk_specs[si].node_count as i64; }
    }
    if watch_chk_nodes.len > live_nodes + 65536 {
        var n_scopes: WatchChkScope[>..] = [];
        var n_syms: WatchChkSym[>..] = [];
        var n_nodes: WatchChkNode[>..] = [];
        var n_extras: WatchChkExtra[>..] = [];
        var n_calls: WatchChkCall[>..] = [];
        var n_effs: WatchChkEff[>..] = [];
        var n_rrs: WatchChkRR[>..] = [];
        var n_mdeps: WatchChkModDep[>..] = [];
        var n_guses: WatchChkGlobUse[>..] = [];
        var n_rtys: i32[>..] = [];
        for fi in 0..watch_chk_fns.len {
            let e: WatchChkFn& = watch_chk_fns[fi];
            if e.mod_id < 0 {
                e.scope_count = 0; e.sym_count = 0; e.node_count = 0; e.extra_count = 0;
                e.call_count = 0; e.eff_count = 0; e.rr_count = 0; e.mdep_count = 0;
                e.guse_count = 0; e.req_ty_count = 0;
                continue;
            }
            let sc0 = n_scopes.len as i32; if e.scope_count > 0 { n_scopes.append(watch_chk_scopes[e.scope_first..e.scope_first + e.scope_count]); } e.scope_first = sc0;
            let sy0 = n_syms.len as i32; if e.sym_count > 0 { n_syms.append(watch_chk_syms[e.sym_first..e.sym_first + e.sym_count]); } e.sym_first = sy0;
            let nd0 = n_nodes.len as i32; if e.node_count > 0 { n_nodes.append(watch_chk_nodes[e.node_first..e.node_first + e.node_count]); } e.node_first = nd0;
            let ex0 = n_extras.len as i32; if e.extra_count > 0 { n_extras.append(watch_chk_extras[e.extra_first..e.extra_first + e.extra_count]); } e.extra_first = ex0;
            let cl0 = n_calls.len as i32; if e.call_count > 0 { n_calls.append(watch_chk_calls[e.call_first..e.call_first + e.call_count]); } e.call_first = cl0;
            let ef0 = n_effs.len as i32; if e.eff_count > 0 { n_effs.append(watch_chk_effs[e.eff_first..e.eff_first + e.eff_count]); } e.eff_first = ef0;
            let rr0 = n_rrs.len as i32; if e.rr_count > 0 { n_rrs.append(watch_chk_rrs[e.rr_first..e.rr_first + e.rr_count]); } e.rr_first = rr0;
            let md0 = n_mdeps.len as i32; if e.mdep_count > 0 { n_mdeps.append(watch_chk_mod_deps[e.mdep_first..e.mdep_first + e.mdep_count]); } e.mdep_first = md0;
            let gu0 = n_guses.len as i32; if e.guse_count > 0 { n_guses.append(watch_chk_guses[e.guse_first..e.guse_first + e.guse_count]); } e.guse_first = gu0;
            let rt0 = n_rtys.len as i32; if e.req_ty_count > 0 { n_rtys.append(watch_chk_req_tys[e.req_ty_first..e.req_ty_first + e.req_ty_count]); } e.req_ty_first = rt0;
        }
        for si in 0..watch_chk_specs.len {
            let e: WatchChkSpec& = watch_chk_specs[si];
            if e.mod_id < 0 {
                e.scope_count = 0; e.sym_count = 0; e.node_count = 0; e.extra_count = 0;
                e.call_count = 0; e.eff_count = 0; e.rr_count = 0; e.mdep_count = 0;
                e.guse_count = 0; e.req_ty_count = 0;
                continue;
            }
            let sc0 = n_scopes.len as i32; if e.scope_count > 0 { n_scopes.append(watch_chk_scopes[e.scope_first..e.scope_first + e.scope_count]); } e.scope_first = sc0;
            let sy0 = n_syms.len as i32; if e.sym_count > 0 { n_syms.append(watch_chk_syms[e.sym_first..e.sym_first + e.sym_count]); } e.sym_first = sy0;
            let nd0 = n_nodes.len as i32; if e.node_count > 0 { n_nodes.append(watch_chk_nodes[e.node_first..e.node_first + e.node_count]); } e.node_first = nd0;
            let ex0 = n_extras.len as i32; if e.extra_count > 0 { n_extras.append(watch_chk_extras[e.extra_first..e.extra_first + e.extra_count]); } e.extra_first = ex0;
            let cl0 = n_calls.len as i32; if e.call_count > 0 { n_calls.append(watch_chk_calls[e.call_first..e.call_first + e.call_count]); } e.call_first = cl0;
            let ef0 = n_effs.len as i32; if e.eff_count > 0 { n_effs.append(watch_chk_effs[e.eff_first..e.eff_first + e.eff_count]); } e.eff_first = ef0;
            let rr0 = n_rrs.len as i32; if e.rr_count > 0 { n_rrs.append(watch_chk_rrs[e.rr_first..e.rr_first + e.rr_count]); } e.rr_first = rr0;
            let md0 = n_mdeps.len as i32; if e.mdep_count > 0 { n_mdeps.append(watch_chk_mod_deps[e.mdep_first..e.mdep_first + e.mdep_count]); } e.mdep_first = md0;
            let gu0 = n_guses.len as i32; if e.guse_count > 0 { n_guses.append(watch_chk_guses[e.guse_first..e.guse_first + e.guse_count]); } e.guse_first = gu0;
            let rt0 = n_rtys.len as i32; if e.req_ty_count > 0 { n_rtys.append(watch_chk_req_tys[e.req_ty_first..e.req_ty_first + e.req_ty_count]); } e.req_ty_first = rt0;
        }
        watch_chk_scopes.clear(); watch_chk_scopes.append(n_scopes);
        watch_chk_syms.clear(); watch_chk_syms.append(n_syms);
        watch_chk_nodes.clear(); watch_chk_nodes.append(n_nodes);
        watch_chk_extras.clear(); watch_chk_extras.append(n_extras);
        watch_chk_calls.clear(); watch_chk_calls.append(n_calls);
        watch_chk_effs.clear(); watch_chk_effs.append(n_effs);
        watch_chk_rrs.clear(); watch_chk_rrs.append(n_rrs);
        watch_chk_mod_deps.clear(); watch_chk_mod_deps.append(n_mdeps);
        watch_chk_guses.clear(); watch_chk_guses.append(n_guses);
        watch_chk_req_tys.clear(); watch_chk_req_tys.append(n_rtys);
    }
}

fn watch_chk_clear() {
    watch_chk_gen += 1;
    watch_chk_env_valid = false;
    watch_chk_env_h0 = 0; watch_chk_env_h1 = 0;
    watch_chk_decls = 0; watch_chk_decl_types = 0; watch_chk_decl_scopes = 0;
    watch_chk_types.clear(); watch_chk_ty_ht_k0.clear(); watch_chk_ty_ht_k1.clear(); watch_chk_ty_ht_v.clear();
    watch_chk_tuple_elems.clear();
    watch_chk_fn_slots.clear(); watch_chk_fns.clear();
    watch_chk_scopes.clear(); watch_chk_syms.clear();
    watch_chk_nodes.clear(); watch_chk_extras.clear();
    watch_chk_binds.clear(); watch_chk_calls.clear();
    watch_chk_effs.clear(); watch_chk_rrs.clear();
    watch_chk_dtoks.clear(); watch_chk_str_pool.clear();
    watch_chk_params.clear(); watch_chk_specs.clear();
    watch_chk_spec_ht_k0.clear(); watch_chk_spec_ht_k1.clear(); watch_chk_spec_ht_v.clear();
    watch_chk_mod_deps.clear(); watch_chk_guses.clear();
    watch_chk_sccs.clear(); watch_chk_scc_members.clear(); watch_chk_scc_mem_syms.clear(); watch_chk_scc_root_slots.clear();
    watch_chk_cgs.clear(); watch_chk_cg_edges.clear(); watch_chk_cg_slots.clear();
    watch_chk_req_tys.clear();
    watch_chk_was_replaying = false; watch_chk_was_priming = false;
    watch_fn_replay_key.clear(); watch_fn_spec_bind_h.clear();
    watch_fn_sym_base.clear(); watch_fn_sym_count.clear(); watch_fn_local_sym_ord.clear();
    watch_chk_added_fn_slots.clear(); watch_chk_added_scc_slots.clear(); watch_chk_added_cg_slots.clear();
}

fn watch_chk_end_build() {
    watch_chk_rec_active = false;
    watch_chk_replay_active = false;
    watch_chk_spec_by_sym.clear();
    watch_chk_op_by_sym.clear(); watch_chk_op_recs.clear();
    watch_chk_type_map.clear(); watch_chk_rev_type_map.clear();
    watch_chk_decl_unlaid.clear(); watch_chk_ty_ready.clear();
    watch_chk_dmem_k.clear(); watch_chk_dmem_tid.clear(); watch_chk_dmem_ord.clear();
    watch_chk_dmem_cnt = 0; watch_chk_dmem_built = false;
    watch_chk_decl_ty_mstart.clear(); watch_chk_decl_mem_nodes.clear();
    watch_chk_rec_frames.clear(); watch_chk_rec_calls.clear(); watch_chk_rec_guses.clear();
    watch_chk_spec_stack.clear();
    watch_chk_tparam_stack.clear();
    watch_chk_ty_scratch.clear();
    watch_chk_guse_undo_vi.clear(); watch_chk_guse_undo_lit.clear(); watch_chk_guse_undo_nn.clear(); watch_chk_guse_undo_wr.clear();
    watch_chk_scc_pend_fns.clear(); watch_chk_scc_pend_syms.clear(); watch_chk_scc_pend_low.clear();
    watch_chk_fn_clean.clear(); watch_chk_spec_clean.clear(); watch_chk_scc_clean.clear(); watch_chk_cg_clean.clear();
    watch_chk_scc_visited.clear(); watch_chk_scc_spec_bases.clear(); watch_chk_scc_dtok_bases.clear();
    watch_chk_skip_scc_slot.clear();
    watch_chk_sum_memo.clear();
    watch_chk_op_ht_k0.clear(); watch_chk_op_ht_k1.clear(); watch_chk_op_ht_v.clear();
    watch_chk_op_ht_synced = 0;
    if watch_chk_stats_enabled {
        var line: u8[>..] = [];
        line.append("wchk_stats: fns="); line.format(watch_chk_fns.len);
        line.append(" specs="); line.format(watch_chk_specs.len);
        line.append(" sccs="); line.format(watch_chk_sccs.len);
        line.append(" scc_mems="); line.format(watch_chk_ref_stats[17]);
        line.append(" scc_replayed="); line.format(watch_chk_ref_stats[18]);
        line.append(" | ref: back="); line.format(watch_chk_ref_stats[0]);
        line.append(" se="); line.format(watch_chk_ref_stats[1]);
        line.append(" fl="); line.format(watch_chk_ref_stats[2]);
        line.append(" nontop="); line.format(watch_chk_ref_stats[3]);
        line.append(" spmeta="); line.format(watch_chk_ref_stats[4]);
        line.append(" sptype="); line.format(watch_chk_ref_stats[5]);
        line.append(" bkind="); line.format(watch_chk_ref_stats[6]);
        line.append(" bpar="); line.format(watch_chk_ref_stats[7]);
        line.append(" callee="); line.format(watch_chk_ref_stats[8]);
        line.append(" ntype="); line.format(watch_chk_ref_stats[9]);
        line.append(" mem="); line.format(watch_chk_ref_stats[10]);
        line.append(" sym="); line.format(watch_chk_ref_stats[11]);
        line.append(" extra="); line.format(watch_chk_ref_stats[12]);
        line.append(" scc_bad="); line.format(watch_chk_ref_stats[13]);
        line.append(" scc_root="); line.format(watch_chk_ref_stats[14]);
        line.append(" scc_dirty="); line.format(watch_chk_ref_stats[15]);
        line.append(" scc_fail="); line.format(watch_chk_ref_stats[16]);
        line.append(" rep="); line.format(watch_chk_ref_stats[19]);
        line.append(" | se_sub: w="); line.format(watch_chk_ref_stats[20]);
        line.append(" gvw="); line.format(watch_chk_ref_stats[21]);
        line.append(" src="); line.format(watch_chk_ref_stats[22]);
        line.append(" def="); line.format(watch_chk_ref_stats[23]);
        line.append(" env="); line.format(watch_chk_ref_stats[24]);
        line.append(" oex="); line.format(watch_chk_ref_stats[25]);
        line.append(" luse="); line.format(watch_chk_ref_stats[26]);
        line.append(" fmt_rnd="); line.format(watch_chk_ref_stats[27]);
        line.append(" | sccf: val="); line.format(watch_chk_ref_stats[28]);
        line.append(" vis="); line.format(watch_chk_ref_stats[29]);
        line.append(" be="); line.format(watch_chk_ref_stats[30]);
        line.append(" chk="); line.format(watch_chk_ref_stats[31]);
        line.push(10); write_stderr(line);
    }
}

fn watch_chk_save_replay_marks() {
    watch_chk_added_fn_slots.clear();
    watch_chk_added_scc_slots.clear();
    watch_chk_added_cg_slots.clear();
    watch_chk_mark_types = watch_chk_types.len;
    watch_chk_mark_tuples = watch_chk_tuple_elems.len;
    watch_chk_mark_fns = watch_chk_fns.len;
    watch_chk_mark_scopes = watch_chk_scopes.len;
    watch_chk_mark_syms = watch_chk_syms.len;
    watch_chk_mark_nodes = watch_chk_nodes.len;
    watch_chk_mark_extras = watch_chk_extras.len;
    watch_chk_mark_binds = watch_chk_binds.len;
    watch_chk_mark_calls = watch_chk_calls.len;
    watch_chk_mark_effs = watch_chk_effs.len;
    watch_chk_mark_rrs = watch_chk_rrs.len;
    watch_chk_mark_dtoks = watch_chk_dtoks.len;
    watch_chk_mark_strs = watch_chk_str_pool.len;
    watch_chk_mark_params = watch_chk_params.len;
    watch_chk_mark_specs = watch_chk_specs.len;
    watch_chk_mark_mdeps = watch_chk_mod_deps.len;
    watch_chk_mark_guses = watch_chk_guses.len;
    watch_chk_mark_sccs = watch_chk_sccs.len;
    watch_chk_mark_scc_mems = watch_chk_scc_members.len;
    watch_chk_mark_cgs = watch_chk_cgs.len;
    watch_chk_mark_cg_edges = watch_chk_cg_edges.len;
    watch_chk_mark_req_tys = watch_chk_req_tys.len;
}

fn watch_chk_rollback_replay() {
    var ui = watch_chk_added_fn_slots.len;
    while ui > 0 {
        ui -= 1;
        let u = watch_chk_added_fn_slots[ui];
        if u.slot >= 0 && u.slot < watch_chk_fn_slots.len { watch_chk_fn_slots[u.slot] = u.prev; }
    }
    watch_chk_added_fn_slots.clear();
    var sui = watch_chk_added_scc_slots.len;
    while sui > 0 {
        sui -= 1;
        let u = watch_chk_added_scc_slots[sui];
        if u.slot >= 0 && u.slot < watch_chk_scc_root_slots.len { watch_chk_scc_root_slots[u.slot] = u.prev; }
    }
    watch_chk_added_scc_slots.clear();
    var cui = watch_chk_added_cg_slots.len;
    while cui > 0 {
        cui -= 1;
        let u = watch_chk_added_cg_slots[cui];
        if u.slot >= 0 && u.slot < watch_chk_cg_slots.len { watch_chk_cg_slots[u.slot] = u.prev; }
    }
    watch_chk_added_cg_slots.clear();
    let specs_shrunk = watch_chk_specs.len > watch_chk_mark_specs;
    let types_shrunk = watch_chk_types.len > watch_chk_mark_types;
    if watch_chk_types.len > watch_chk_mark_types { watch_chk_types.resize(watch_chk_mark_types); }
    if watch_chk_tuple_elems.len > watch_chk_mark_tuples { watch_chk_tuple_elems.resize(watch_chk_mark_tuples); }
    if watch_chk_fns.len > watch_chk_mark_fns { watch_chk_fns.resize(watch_chk_mark_fns); }
    if watch_chk_scopes.len > watch_chk_mark_scopes { watch_chk_scopes.resize(watch_chk_mark_scopes); }
    if watch_chk_syms.len > watch_chk_mark_syms { watch_chk_syms.resize(watch_chk_mark_syms); }
    if watch_chk_nodes.len > watch_chk_mark_nodes { watch_chk_nodes.resize(watch_chk_mark_nodes); }
    if watch_chk_extras.len > watch_chk_mark_extras { watch_chk_extras.resize(watch_chk_mark_extras); }
    if watch_chk_binds.len > watch_chk_mark_binds { watch_chk_binds.resize(watch_chk_mark_binds); }
    if watch_chk_calls.len > watch_chk_mark_calls { watch_chk_calls.resize(watch_chk_mark_calls); }
    if watch_chk_effs.len > watch_chk_mark_effs { watch_chk_effs.resize(watch_chk_mark_effs); }
    if watch_chk_rrs.len > watch_chk_mark_rrs { watch_chk_rrs.resize(watch_chk_mark_rrs); }
    if watch_chk_dtoks.len > watch_chk_mark_dtoks { watch_chk_dtoks.resize(watch_chk_mark_dtoks); }
    if watch_chk_str_pool.len > watch_chk_mark_strs { watch_chk_str_pool.resize(watch_chk_mark_strs); }
    if watch_chk_params.len > watch_chk_mark_params { watch_chk_params.resize(watch_chk_mark_params); }
    if watch_chk_specs.len > watch_chk_mark_specs { watch_chk_specs.resize(watch_chk_mark_specs); }
    if watch_chk_mod_deps.len > watch_chk_mark_mdeps { watch_chk_mod_deps.resize(watch_chk_mark_mdeps); }
    if watch_chk_guses.len > watch_chk_mark_guses { watch_chk_guses.resize(watch_chk_mark_guses); }
    if watch_chk_sccs.len > watch_chk_mark_sccs { watch_chk_sccs.resize(watch_chk_mark_sccs); }
    if watch_chk_scc_members.len > watch_chk_mark_scc_mems {
        watch_chk_scc_members.resize(watch_chk_mark_scc_mems);
        watch_chk_scc_mem_syms.resize(watch_chk_mark_scc_mems);
    }
    if watch_chk_cgs.len > watch_chk_mark_cgs { watch_chk_cgs.resize(watch_chk_mark_cgs); }
    if watch_chk_cg_edges.len > watch_chk_mark_cg_edges { watch_chk_cg_edges.resize(watch_chk_mark_cg_edges); }
    if watch_chk_req_tys.len > watch_chk_mark_req_tys { watch_chk_req_tys.resize(watch_chk_mark_req_tys); }
    if specs_shrunk {
        watch_chk_spec_ht_k0.clear(); watch_chk_spec_ht_k1.clear(); watch_chk_spec_ht_v.clear();
        for sp, i in watch_chk_specs {
            wchk_spec_ht_upsert(sp.k0, sp.k1, sp.orig_sym, watch_chk_binds[sp.bind_first..sp.bind_first + sp.bind_count], i as i32);
        }
    }
    if types_shrunk {
        // Rebuild type dedup table cleanly by dropping any slots pointing >= watch_chk_types.len.
        var ok0: u64[>..] = []; ok0.append(watch_chk_ty_ht_k0);
        var ok1: u64[>..] = []; ok1.append(watch_chk_ty_ht_k1);
        var ov: i32[>..] = []; ov.append(watch_chk_ty_ht_v);
        watch_chk_ty_ht_k0.clear(); watch_chk_ty_ht_k1.clear(); watch_chk_ty_ht_v.clear();
        if ov.len > 0 {
            watch_chk_ty_ht_k0.resize(ov.len, 0); watch_chk_ty_ht_k1.resize(ov.len, 0); watch_chk_ty_ht_v.resize(ov.len, -1);
            let mask = ov.len - 1;
            for i in 0..ov.len {
                if ov[i] < 0 || (ov[i] as i64) >= watch_chk_types.len { continue; }
                var sl = (((ok0[i] ^ (ok0[i] >> 29) ^ ok1[i]) as! i64) & mask);
                while watch_chk_ty_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
                watch_chk_ty_ht_k0[sl] = ok0[i]; watch_chk_ty_ht_k1[sl] = ok1[i]; watch_chk_ty_ht_v[sl] = ov[i];
            }
        }
    }
}

inline fn wchk_sp_finish(sp: CacheSponge256&) -> u64, u64 {
    cache_sp_i64(sp, sp.words as! i64);
    sp.v2 ^= 0xff;
    cache_sip_round(sp); cache_sip_round(sp);
    return sp.v0 ^ sp.v2, sp.v1 ^ sp.v3;
}

fn wchk_hash_syntax_expr(p: Program&, sp: CacheSponge256&, root: i64) {
    if root < 0 || root >= p.nodes.len { cache_sp_i64(sp, -1); return; }
    var work: i64[>..] = [root];
    while work.len > 0 {
        let node = work.pop();
        if node < 0 { cache_sp_i64(sp, node); continue; }
        if node >= p.nodes.len { cache_sp_i64(sp, -1); continue; }
        let n: const Node& = p.nodes[node];
        let k = n.kind as i64;
        cache_sp_i64(sp, (k << 48) | ((n.flags & ~(F_CHECKED | F_REACHABLE | F_HAS_EXTRA)) & 0xffffffffffff));
        if k == N_BLOCK && (n.flags & F_DEFERRED) != 0 {
            cache_sp_i64(sp, 0xdefe0001);
            if n.left >= 0 && (n.left as i64) < p.tokens.len { cache_sp_bytes(sp, token_text(p, n.left)); }
            cache_sp_u8(sp, 0);
            if n.token >= 0 && (n.token as i64) < p.tokens.len {
                let open: const Token& = p.tokens[n.token];
                if open.kind == T_LAZY_BODY {
                    let s0 = open.end; let e0 = open.integer + 1;
                    if s0 >= 0 && e0 >= s0 && e0 <= p.text.len { cache_sp_bytes(sp, p.text[s0..e0]); }
                } else {
                    let src = open.source as i64;
                    let tend = if src >= 0 && src < p.sources.len { p.sources[src].token_end } else { p.tokens.len };
                    var at = n.integer; var depth = 1;
                    while at >= 0 && at < tend && depth > 0 {
                        let tk: const Token& = p.tokens[at];
                        if tk.kind == T_LCURLY || tk.kind == T_LAZY_BODY { depth += 1; }
                        else if tk.kind == T_RCURLY { depth -= 1; if depth == 0 { break; } }
                        cache_sp_i64(sp, tk.kind as i64);
                        if tk.kind == T_LAZY_BODY {
                            if tk.end >= 0 && tk.integer + 1 >= tk.end && tk.integer + 1 <= p.text.len {
                                cache_sp_bytes(sp, p.text[tk.end..tk.integer + 1]);
                            }
                        } else if tk.kind == T_STRLIT { cache_sp_bytes(sp, p.text[tk.text_start..tk.text_start + tk.text_len]); }
                        else { cache_sp_bytes(sp, p.text[tk.start..tk.end]); }
                        cache_sp_u8(sp, 0);
                        at += 1;
                    }
                }
            }
            cache_sp_u8(sp, 0);
            continue;
        }
        let int_tok = ((k == N_NAME || k == N_TYPE_NAME) && n.aux >= 0) || (k == N_FUNCTION && n.integer >= 0);
        if int_tok && n.integer >= 0 && n.integer < p.tokens.len {
            let itok: const Token& = p.tokens[n.integer];
            cache_sp_i64(sp, itok.kind as i64);
            cache_sp_bytes(sp, p.text[itok.start..itok.end]);
            cache_sp_u8(sp, 0);
        } else if !(k == N_BLOCK && (n.flags & F_DEFERRED) != 0) && k != N_IMPORT {
            cache_sp_i64(sp, n.integer);
        }
        if n.token >= 0 && (n.token as i64) < p.tokens.len {
            let tok: const Token& = p.tokens[n.token];
            cache_sp_i64(sp, tok.kind as i64);
            if tok.kind == T_STRLIT { cache_sp_bytes(sp, p.text[tok.text_start..tok.text_start + tok.text_len]); }
            else { cache_sp_bytes(sp, p.text[tok.start..tok.end]); }
            cache_sp_u8(sp, 0);
        }
        if n.third >= 0 && !(k == N_CALL && (n.flags & F_DISPATCH) != 0) { work.push(-4); work.push(n.third as i64); }
        if n.right >= 0 { work.push(-3); work.push(n.right as i64); }
        if n.left >= 0 && !(k == N_BLOCK && (n.flags & F_DEFERRED) != 0) && k != N_IMPORT { work.push(-2); work.push(n.left as i64); }
        let mark = work.len;
        var ch = n.first as i64;
        var cnt = 0;
        while ch >= 0 { work.push(ch); cnt += 1; ch = p.nodes[ch].next as i64; }
        var lo = mark; var hi = work.len - 1;
        while lo < hi { let t = work[lo]; work[lo] = work[hi]; work[hi] = t; lo += 1; hi -= 1; }
        cache_sp_i64(sp, cnt);
    }
}

fn wchk_hash_syntax_cached(p: Program&, sp: CacheSponge256&, root: i64, allow_slot_cache: bool) {
    if root < 0 || root >= p.nodes.len { cache_sp_i64(sp, -1); return; }
    if allow_slot_cache {
        let sl = watch_syntax_slot(p, root);
        if sl >= 0 {
            if sl < watch_syn_h_valid.len && watch_syn_h_valid[sl] != 0 {
                cache_sp_i64(sp, watch_syn_h0[sl] as! i64);
                cache_sp_i64(sp, watch_syn_h1[sl] as! i64);
                return;
            }
            var sub = CacheSponge256 {};
            wchk_hash_syntax_expr(p, sub, root);
            let a, b = wchk_sp_finish(sub);
            if watch_syn_h_valid.len <= sl {
                watch_syn_h_valid.resize(sl + 1, 0);
                watch_syn_h0.resize(sl + 1, 0);
                watch_syn_h1.resize(sl + 1, 0);
            }
            watch_syn_h_valid[sl] = 1; watch_syn_h0[sl] = a; watch_syn_h1[sl] = b;
            cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64);
            return;
        }
    }
    var sub = CacheSponge256 {};
    wchk_hash_syntax_expr(p, sub, root);
    let a, b = wchk_sp_finish(sub);
    cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64);
}

recursive fn wchk_prehash_type(p: Program&, ty_state: u8[>..]&, ty_gen: i32[>..]&, ty_local: i32[>..]&,
                               ty_h0: u64[>..]&, ty_h1: u64[>..]&, gen: i32, next_local: i64&, tid: i64) -> u64, u64, bool {
    if tid < 0 || tid >= p.types.len { return 0x7a00000000000000, 0, false; }
    if ty_state[tid] == 2 { return ty_h0[tid], ty_h1[tid], false; }
    if ty_gen[tid] == gen {
        let lid = ty_local[tid] as i64 as! u64;
        return 0x5c00000000000000 | lid, 0x9e3779b97f4a7c15 ^ lid, true;
    }
    ty_gen[tid] = gen;
    let my_lid = next_local; next_local += 1;
    ty_local[tid] = my_lid as i32;
    let t: const Type& = p.types[tid];
    var sp = CacheSponge256 {};
    cache_sp_i64(sp, (t.kind << 48) | ((t.array_kind & 255) << 40) | ((t.storage & 255) << 32) | (if t.length_explicit { 1 } else { 0 }));
    cache_sp_i64(sp, t.flags); cache_sp_i64(sp, t.size); cache_sp_i64(sp, t.align);
    cache_sp_i64(sp, t.padding); cache_sp_i64(sp, t.count); cache_sp_i64(sp, t.length_storage);
    cache_sp_i64(sp, t.pool);
    if t.declaration >= 0 && t.declaration < p.nodes.len {
        let dn: const Node& = p.nodes[t.declaration];
        cache_sp_i64(sp, ((dn.kind as i64) << 48) | (dn.flags & ~F_HAS_EXTRA));
        if dn.token >= 0 && (dn.token as i64) < p.tokens.len {
            let tok: const Token& = p.tokens[dn.token];
            cache_sp_i64(sp, tok.source as i64);
            cache_sp_bytes(sp, token_text(p, dn.token));
        }
        cache_sp_u8(sp, 0);
    } else { cache_sp_i64(sp, -1); }
    if t.name_token >= 0 && t.name_token < p.tokens.len { cache_sp_bytes(sp, token_text(p, t.name_token)); }
    cache_sp_u8(sp, 0);
    var saw_cycle = false;
    if t.index_type >= 0 {
        let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, t.index_type);
        cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
    } else { cache_sp_i64(sp, 0); }
    if t.prefix >= 0 {
        let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, t.prefix);
        cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
    } else { cache_sp_i64(sp, 0); }
    if t.tail >= 0 {
        let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, t.tail);
        cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
    } else { cache_sp_i64(sp, 0); }
    if t.element >= 0 {
        let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, t.element);
        cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
    } else { cache_sp_i64(sp, 0); }
    if t.kind == TY_TUPLE {
        var f = t.first; var ord = 0;
        while f >= 0 {
            let fn_n: const Node& = p.nodes[f];
            let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, fn_n.type_id as i64);
            cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
            ord += 1; f = fn_n.next as i64;
        }
        cache_sp_i64(sp, ord);
    } else if t.kind == TY_STRUCT || t.kind == TY_ENUM || t.kind == TY_FN {
        var f = t.first; var ord = 0;
        while f >= 0 {
            let fn_n: const Node& = p.nodes[f];
            cache_sp_i64(sp, ((fn_n.kind as i64) << 48) | (fn_n.flags & ~F_HAS_EXTRA));
            cache_sp_i64(sp, fn_n.integer); cache_sp_i64(sp, fn_n.aux as i64);
            if fn_n.token >= 0 && (fn_n.token as i64) < p.tokens.len { cache_sp_bytes(sp, token_text(p, fn_n.token)); }
            cache_sp_u8(sp, 0);
            let a, b, cyc = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, gen, next_local, fn_n.type_id as i64);
            cache_sp_i64(sp, a as! i64); cache_sp_i64(sp, b as! i64); if cyc { saw_cycle = true; }
            if fn_n.right >= 0 && (fn_n.kind == N_FIELD || fn_n.kind == N_PARAM) {
                wchk_hash_syntax_cached(p, sp, fn_n.right as i64, true);
            } else { cache_sp_i64(sp, 0); }
            ord += 1; f = fn_n.next as i64;
        }
        cache_sp_i64(sp, ord);
    }
    let h0, h1 = wchk_sp_finish(sp);
    if !saw_cycle { ty_h0[tid] = h0; ty_h1[tid] = h1; ty_state[tid] = 2; }
    return h0, h1, saw_cycle;
}

fn watch_chk_begin_build(p: Program&, c: Checker&, declarations: i64) {
    watch_chk_end_build();
    for ri in 0..32 { watch_chk_ref_stats[ri] = 0; }
    var wchk_env: u8[>..] = [];
    watch_chk_stats_enabled = env("GOOSE_WCHK_STATS", wchk_env);
    watch_chk_was_replaying = false;
    watch_chk_was_priming = false;
    watch_fn_replay_key.clear();
    watch_fn_spec_bind_h.clear();
    watch_fn_sym_base.clear();
    watch_fn_sym_count.clear();
    watch_fn_local_sym_ord.clear();
    watch_chk_glob_var_writes = 0;
    if !watch_active || p.diagnostics.len > 0 || p.warnings.len > 0 || c.optional_globals || c.has_format_hooks {
        return;
    }
    let tc = p.types.len;
    var ty_state: u8[>..] = []; ty_state.resize(tc, 0);
    var ty_gen: i32[>..] = []; ty_gen.resize(tc, 0);
    var ty_local: i32[>..] = []; ty_local.resize(tc, 0);
    var ty_h0: u64[>..] = []; ty_h0.resize(tc, 0);
    var ty_h1: u64[>..] = []; ty_h1.resize(tc, 0);
    var cur_gen: i32 = 0;
    for pass in 0..2 {
        for tid in 0..tc {
            if ty_state[tid] != 0 { continue; }
            let tk = p.types[tid].kind;
            if pass == 0 && tk != TY_STRUCT && tk != TY_ENUM { continue; }
            cur_gen += 1; var next_local: i64 = 0;
            let a, b, _ = wchk_prehash_type(p, ty_state, ty_gen, ty_local, ty_h0, ty_h1, cur_gen, next_local, tid);
            ty_h0[tid] = a; ty_h1[tid] = b; ty_state[tid] = 2;
        }
    }
    var sp = CacheSponge256 {};
    cache_sp_bytes(sp, "GOOSEW_WATCH_CHK_V1");
    cache_sp_i64(sp, p.pointer_bytes);
    cache_sp_i64(sp, (if p.library { 1 } else { 0 }) | (if p.reachable_program { 2 } else { 0 }) |
                     (if p.c_host { 4 } else { 0 }) | (if p.check_only { 8 } else { 0 }));
    cache_sp_i64(sp, p.expansion_limit);
    cache_sp_i64(sp, declarations);
    cache_sp_i64(sp, tc);
    cache_sp_i64(sp, c.scopes.len);
    cache_sp_i64(sp, c.variables.len);
    cache_sp_i64(sp, p.sources.len);
    cache_sp_i64(sp, p.first_decl_source);
    for s in p.sources {
        cache_sp_i64(sp, (if s.library { 1 } else { 0 }) | (s.next_decl << 2));
        cache_sp_bytes(sp, p.text[s.path_start..s.path_start + s.path_len]);
        cache_sp_u8(sp, 0);
    }
    for sc in c.scopes {
        cache_sp_i64(sp, sc.parent); cache_sp_i64(sp, sc.depth);
        cache_sp_i64(sp, sc.decl_count as i64);
        cache_sp_i64(sp, (if sc.has_fn_or_type { 1 } else { 0 }) | (if sc.has_namespace { 2 } else { 0 }));
        if sc.namespace_node >= 0 && sc.namespace_node < p.nodes.len && p.nodes[sc.namespace_node].token >= 0 {
            cache_sp_bytes(sp, token_text(p, p.nodes[sc.namespace_node].token));
        }
        cache_sp_u8(sp, 0);
    }
    for tid in 0..tc {
        cache_sp_i64(sp, ty_h0[tid] as! i64); cache_sp_i64(sp, ty_h1[tid] as! i64);
    }
    for i in 0..declarations {
        let s: const Symbol& = p.symbols[i];
        cache_sp_i64(sp, s.scope); cache_sp_i64(sp, s.flags);
        cache_sp_i64(sp, s.owner); cache_sp_i64(sp, s.index);
        cache_sp_i64(sp, s.component_owner);
        if s.component >= 0 && s.component < p.nodes.len { cache_sp_i64(sp, p.nodes[s.component].integer); }
        else { cache_sp_i64(sp, -1); }
        if s.name_token >= 0 && s.name_token < p.tokens.len { cache_sp_bytes(sp, token_text(p, s.name_token)); }
        cache_sp_u8(sp, 0);
        if s.type_id >= 0 && s.type_id < tc {
            cache_sp_i64(sp, ty_h0[s.type_id] as! i64); cache_sp_i64(sp, ty_h1[s.type_id] as! i64);
        } else { cache_sp_i64(sp, -1); }
        if s.node >= 0 && s.node < p.nodes.len {
            let n: const Node& = p.nodes[s.node];
            cache_sp_i64(sp, ((n.kind as i64) << 48) | (n.flags & ~(F_CHECKED | F_REACHABLE | F_HAS_EXTRA)));
            if n.kind == N_FUNCTION {
                var nr: i64 = node_named_results(p, s.node) as i64;
                var ncnt = 0;
                while nr >= 0 {
                    let nn: const Node& = p.nodes[nr];
                    cache_sp_i64(sp, nn.flags & ~F_HAS_EXTRA);
                    if nn.token >= 0 && (nn.token as i64) < p.tokens.len { cache_sp_bytes(sp, token_text(p, nn.token)); }
                    cache_sp_u8(sp, 0);
                    if nn.type_id >= 0 && (nn.type_id as i64) < tc {
                        cache_sp_i64(sp, ty_h0[nn.type_id] as! i64); cache_sp_i64(sp, ty_h1[nn.type_id] as! i64);
                    }
                    ncnt += 1; nr = nn.next as i64;
                }
                cache_sp_i64(sp, ncnt);
                var pm = n.first as i64; var pcnt = 0;
                while pm >= 0 {
                    let pn: const Node& = p.nodes[pm];
                    cache_sp_i64(sp, pn.flags & ~F_HAS_EXTRA);
                    if pn.token >= 0 && (pn.token as i64) < p.tokens.len { cache_sp_bytes(sp, token_text(p, pn.token)); }
                    cache_sp_u8(sp, 0);
                    if pn.type_id >= 0 && (pn.type_id as i64) < tc {
                        cache_sp_i64(sp, ty_h0[pn.type_id] as! i64); cache_sp_i64(sp, ty_h1[pn.type_id] as! i64);
                    }
                    if pn.right >= 0 { wchk_hash_syntax_cached(p, sp, pn.right as i64, true); }
                    else { cache_sp_i64(sp, 0); }
                    pcnt += 1; pm = pn.next as i64;
                }
                cache_sp_i64(sp, pcnt);
                if library_node(p, s.node) || (n.flags & (F_GENERIC | F_DEFAULT | F_PROPERTY | F_EXTERN | F_FORMAT_RAW)) != 0 {
                    wchk_hash_syntax_cached(p, sp, s.node, true);
                }
            } else if n.kind == N_VARIABLE && (s.flags & S_GLOBAL) != 0 {
                let gsl = if watch_chk_glob_embeds == 0 { watch_syntax_slot(p, n.right as i64) } else { -1 };
                let g_ok = gsl >= 0 && n.right >= 0 && p.nodes[n.right].kind == watch_nodes[gsl].kind;
                wchk_hash_syntax_cached(p, sp, n.right as i64, g_ok);
                let vi = check_variable_index(c, i);
                if vi >= 0 {
                    let v: const CheckVariable& = c.variables[vi];
                    cache_sp_i64(sp, (if v.assigned { 1 } else { 0 }) | (if v.maybeassigned { 2 } else { 0 }) |
                                     (if v.readonly { 4 } else { 0 }) | (if v.global_initialized { 8 } else { 0 }) |
                                     (if v.literal_use >= 0 { 16 } else { 0 }) | (if v.writable_use >= 0 { 32 } else { 0 }) |
                                     (if v.nonnegative_use >= 0 { 64 } else { 0 }) | ((v.nonnegative + 2) << 8));
                }
            }
        } else { cache_sp_i64(sp, -1); }
    }
    let h0, h1 = wchk_sp_finish(sp);
    watch_chk_decl_unlaid.resize(tc, 0);
    for tid in 0..tc {
        if wchk_type_is_unlaid(p, tid) { watch_chk_decl_unlaid[tid] = 1; }
    }
    if watch_chk_env_valid && watch_chk_env_h0 == h0 && watch_chk_env_h1 == h1 &&
       watch_chk_decls == declarations && watch_chk_decl_types == tc && watch_chk_decl_scopes == c.scopes.len {
        // Match! Build O(1) decl member decoder & bidirectional type maps; build member
        // encoder lazily only if a newly-checked body actually needs it.
        watch_chk_save_replay_marks();
        watch_chk_type_map.resize(watch_chk_types.len, -1);
        watch_chk_rev_type_map.resize(tc, -1);
        watch_chk_ty_ready.resize(watch_chk_types.len, 0);
        for tid in 0..tc {
            if tid < watch_chk_type_map.len { watch_chk_type_map[tid] = tid as i32; }
            watch_chk_rev_type_map[tid] = tid as i32;
            if tid < watch_chk_ty_ready.len && watch_chk_decl_unlaid[tid] == 0 { watch_chk_ty_ready[tid] = 2; }
        }
        watch_chk_decl_ty_mstart.resize(watch_chk_types.len, -1);
        for tid in 0..tc {
            let t: const Type& = p.types[tid];
            if t.kind != TY_STRUCT && t.kind != TY_ENUM { continue; }
            watch_chk_decl_ty_mstart[tid] = watch_chk_decl_mem_nodes.len as i32;
            var f = t.first;
            while f >= 0 {
                watch_chk_decl_mem_nodes.push(f as i32);
                f = p.nodes[f].next as i64;
            }
        }
        for sid_idx in 0..c.specializations.len {
            let sp_sym = c.specializations[sid_idx].symbol;
            if sp_sym >= 0 {
                if watch_chk_spec_by_sym.len <= sp_sym { watch_chk_spec_by_sym.resize(sp_sym + 1, -1); }
                watch_chk_spec_by_sym[sp_sym] = sid_idx as i32;
            }
        }
        for op_fn in c.operation_functions {
            let on: const Node& = p.nodes[op_fn];
            let op_sym = on.symbol as i64;
            if op_sym >= 0 && on.first >= 0 && on.type_id >= 0 {
                let lf = p.nodes[on.first].type_id as i64;
                let sn = p.nodes[on.first].next as i64;
                let rf = if sn >= 0 { p.nodes[sn].type_id as i64 } else { -1 };
                let rt = if (on.aux as i64) == T_EQ { operation_value_type(p, lf) } else { p.types[on.type_id].element };
                if watch_chk_op_by_sym.len <= op_sym { watch_chk_op_by_sym.resize(op_sym + 1, -1); }
                watch_chk_op_by_sym[op_sym] = watch_chk_op_recs.len as i32;
                watch_chk_op_recs.push(WatchChkOpRec { op: on.aux, left_tid: lf as i32, right_tid: rf as i32, res_tid: rt as i32 });
            }
        }
        watch_chk_replay_active = true;
        watch_chk_rec_active = true;
        watch_chk_was_replaying = true;
    } else {
        // Environment changed or prime build: reset store and record clean bodies.
        watch_chk_clear();
        watch_chk_env_h0 = h0; watch_chk_env_h1 = h1;
        watch_chk_decls = declarations; watch_chk_decl_types = tc; watch_chk_decl_scopes = c.scopes.len;
        watch_chk_types.resize(tc, WatchChkTypeRec { kind: WCHK_TY_IDENT });
        watch_chk_type_map.resize(tc, -1);
        watch_chk_rev_type_map.resize(tc, -1);
        for tid in 0..tc {
            watch_chk_type_map[tid] = tid as i32;
            watch_chk_rev_type_map[tid] = tid as i32;
        }
        for sid_idx in 0..c.specializations.len {
            let sp_sym = c.specializations[sid_idx].symbol;
            if sp_sym >= 0 {
                if watch_chk_spec_by_sym.len <= sp_sym { watch_chk_spec_by_sym.resize(sp_sym + 1, -1); }
                watch_chk_spec_by_sym[sp_sym] = sid_idx as i32;
            }
        }
        for op_fn in c.operation_functions {
            let on: const Node& = p.nodes[op_fn];
            let op_sym = on.symbol as i64;
            if op_sym >= 0 && on.first >= 0 && on.type_id >= 0 {
                let lf = p.nodes[on.first].type_id as i64;
                let sn = p.nodes[on.first].next as i64;
                let rf = if sn >= 0 { p.nodes[sn].type_id as i64 } else { -1 };
                let rt = if (on.aux as i64) == T_EQ { operation_value_type(p, lf) } else { p.types[on.type_id].element };
                if watch_chk_op_by_sym.len <= op_sym { watch_chk_op_by_sym.resize(op_sym + 1, -1); }
                watch_chk_op_by_sym[op_sym] = watch_chk_op_recs.len as i32;
                watch_chk_op_recs.push(WatchChkOpRec { op: on.aux, left_tid: lf as i32, right_tid: rf as i32, res_tid: rt as i32 });
            }
        }
        watch_chk_env_valid = true;
        watch_chk_rec_active = true;
        watch_chk_was_priming = true;
    }
}

fn watch_chk_note_call(sym: i64, tok: i64) {
    if !watch_chk_rec_active || watch_chk_rec_frames.len == 0 || sym < 0 { return; }
    watch_chk_rec_calls.push(WatchChkRecCall { sym: sym as i32, tok: tok as i32 });
}

fn wchk_ty_rec_eq(a: const WatchChkTypeRec&, b: const WatchChkTypeRec&, extra: const i32[:]) -> bool {
    if a.kind != b.kind || a.a != b.a || a.b != b.b || a.c != b.c || a.d != b.d || a.e != b.e { return false; }
    if a.kind == WCHK_TY_TUPLE || a.kind == WCHK_TY_NOMINAL {
        if a.count != b.count || extra.len != (a.count as i64) { return false; }
        for i in 0..(a.count as i64) {
            if watch_chk_tuple_elems[(a.first as i64) + i] != extra[i] { return false; }
        }
        return true;
    }
    return a.first == b.first && a.count == b.count;
}

fn wchk_ty_intern(k0: u64, k1: u64, rec: WatchChkTypeRec, extra: const i32[:]) -> i32 {
    if watch_chk_ty_ht_v.len > 0 {
        let mask = watch_chk_ty_ht_v.len - 1;
        var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
        loop {
            let cand = watch_chk_ty_ht_v[sl];
            if cand < 0 { break; }
            if watch_chk_ty_ht_k0[sl] == k0 && watch_chk_ty_ht_k1[sl] == k1 &&
               wchk_ty_rec_eq(watch_chk_types[cand], rec, extra) {
                return cand;
            }
            sl = (sl + 1) & mask;
        }
    }
    if watch_chk_ty_ht_v.len == 0 || (watch_chk_types.len - watch_chk_decl_types) * 2 + 16 >= watch_chk_ty_ht_v.len {
        let ncap = if watch_chk_ty_ht_v.len == 0 { 1024 } else { watch_chk_ty_ht_v.len * 2 };
        var ok0: u64[>..] = []; ok0.append(watch_chk_ty_ht_k0);
        var ok1: u64[>..] = []; ok1.append(watch_chk_ty_ht_k1);
        var ov: i32[>..] = []; ov.append(watch_chk_ty_ht_v);
        watch_chk_ty_ht_k0.clear(); watch_chk_ty_ht_k0.resize(ncap, 0);
        watch_chk_ty_ht_k1.clear(); watch_chk_ty_ht_k1.resize(ncap, 0);
        watch_chk_ty_ht_v.clear(); watch_chk_ty_ht_v.resize(ncap, -1);
        let mask = ncap - 1;
        for i in 0..ov.len {
            if ov[i] < 0 { continue; }
            var sl = (((ok0[i] ^ (ok0[i] >> 29) ^ ok1[i]) as! i64) & mask);
            while watch_chk_ty_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
            watch_chk_ty_ht_k0[sl] = ok0[i]; watch_chk_ty_ht_k1[sl] = ok1[i]; watch_chk_ty_ht_v[sl] = ov[i];
        }
    }
    var r = rec;
    if r.kind == WCHK_TY_TUPLE || r.kind == WCHK_TY_NOMINAL {
        r.first = watch_chk_tuple_elems.len as i32;
        r.count = extra.len as i32;
        watch_chk_tuple_elems.append(extra);
    }
    let store_id = watch_chk_types.len as i32;
    watch_chk_types.push(r);
    let mask = watch_chk_ty_ht_v.len - 1;
    var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
    while watch_chk_ty_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
    watch_chk_ty_ht_k0[sl] = k0; watch_chk_ty_ht_k1[sl] = k1; watch_chk_ty_ht_v[sl] = store_id;
    return store_id;
}

fn wchk_type_is_unlaid(p: Program&, tid: i64) -> bool {
    if tid < 0 || tid >= p.types.len { return false; }
    let t: const Type& = p.types[tid];
    if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        return t.declaration >= 0 && (p.nodes[t.declaration].flags & F_CHECKED) == 0 && p.nodes[t.declaration].third < 0;
    }
    if t.kind == TY_ARRAY && t.size < 0 { return true; }
    if (t.kind == TY_REF || t.kind == TY_SLICE || t.kind == TY_ARRAY) && t.element >= 0 && t.element < p.types.len {
        let et: const Type& = p.types[t.element];
        if (et.kind == TY_STRUCT || et.kind == TY_ENUM) && et.declaration >= 0 &&
           (p.nodes[et.declaration].flags & F_CHECKED) == 0 && p.nodes[et.declaration].third < 0 { return true; }
        if et.kind == TY_ARRAY && et.size < 0 { return true; }
    }
    return false;
}

fn wchk_note_req_ty(p: Program&, req_tys: i32[>..]&, cur_tid: i64, stid: i32, force_layout: bool) {
    if stid < 0 || cur_tid < 0 || cur_tid >= p.types.len { return; }
    var enc: i32 = -1;
    if (stid as i64) >= watch_chk_decl_types {
        let need_l = force_layout || !wchk_type_is_unlaid(p, cur_tid);
        enc = if need_l { stid | 0x40000000 } else { stid };
    } else if (stid as i64) < watch_chk_decl_unlaid.len && watch_chk_decl_unlaid[stid] != 0 {
        if force_layout || !wchk_type_is_unlaid(p, cur_tid) { enc = stid | 0x40000000; }
    }
    if enc < 0 { return; }
    for ri in 0..req_tys.len {
        let cur = req_tys[ri];
        if (cur & 0x3fffffff) == stid {
            if (enc & 0x40000000) != 0 { req_tys[ri] = enc; }
            return;
        }
    }
    req_tys.push(enc);
}

fn wchk_dmem_put(node_id: i64, store_tid: i32, ord: i32) {
    if node_id < 0 { return; }
    if watch_chk_dmem_k.len == 0 || (watch_chk_dmem_cnt + 1) * 2 >= watch_chk_dmem_k.len {
        let ncap = if watch_chk_dmem_k.len == 0 { 32768 } else { watch_chk_dmem_k.len * 2 };
        var ok: i32[>..] = []; ok.append(watch_chk_dmem_k);
        var ot: i32[>..] = []; ot.append(watch_chk_dmem_tid);
        var oo: i32[>..] = []; oo.append(watch_chk_dmem_ord);
        watch_chk_dmem_k.clear(); watch_chk_dmem_k.resize(ncap, -1);
        watch_chk_dmem_tid.clear(); watch_chk_dmem_tid.resize(ncap, -1);
        watch_chk_dmem_ord.clear(); watch_chk_dmem_ord.resize(ncap, -1);
        let mask = ncap - 1;
        for i in 0..ok.len {
            if ok[i] < 0 { continue; }
            var sl = (((ok[i] as i64) * 2654435761) >> 1) & mask;
            while watch_chk_dmem_k[sl] >= 0 { sl = (sl + 1) & mask; }
            watch_chk_dmem_k[sl] = ok[i]; watch_chk_dmem_tid[sl] = ot[i]; watch_chk_dmem_ord[sl] = oo[i];
        }
    }
    let mask = watch_chk_dmem_k.len - 1;
    let key32 = node_id as i32;
    var sl = ((node_id * 2654435761) >> 1) & mask;
    loop {
        let cur = watch_chk_dmem_k[sl];
        if cur == key32 { return; }
        if cur < 0 {
            watch_chk_dmem_k[sl] = key32;
            watch_chk_dmem_tid[sl] = store_tid;
            watch_chk_dmem_ord[sl] = ord;
            watch_chk_dmem_cnt += 1;
            return;
        }
        sl = (sl + 1) & mask;
    }
}

fn wchk_dmem_ensure(p: Program&) {
    if watch_chk_dmem_built { return; }
    watch_chk_dmem_built = true;
    for tid in 0..watch_chk_decl_types {
        let t: const Type& = p.types[tid];
        if t.kind != TY_STRUCT && t.kind != TY_ENUM { continue; }
        var f = t.first; var ord: i32 = 0;
        while f >= 0 {
            wchk_dmem_put(f, tid as i32, ord);
            ord += 1; f = p.nodes[f].next as i64;
        }
    }
}

fn wchk_dmem_get(p: Program&, node_id: i64) -> i32, i32 {
    wchk_dmem_ensure(p);
    if node_id < 0 || watch_chk_dmem_k.len == 0 { return -1, -1; }
    let mask = watch_chk_dmem_k.len - 1;
    let key32 = node_id as i32;
    var sl = ((node_id * 2654435761) >> 1) & mask;
    loop {
        let cur = watch_chk_dmem_k[sl];
        if cur < 0 { return -1, -1; }
        if cur == key32 { return watch_chk_dmem_tid[sl], watch_chk_dmem_ord[sl]; }
        sl = (sl + 1) & mask;
    }
}

fn wchk_register_nominal_members_enc(p: Program&, cur_tid: i64, store_tid: i32) {
    let t: const Type& = p.types[cur_tid];
    if t.kind != TY_STRUCT && t.kind != TY_ENUM { return; }
    var f = t.first; var ord: i32 = 0;
    while f >= 0 {
        wchk_dmem_put(f, store_tid, ord);
        ord += 1; f = p.nodes[f].next as i64;
    }
}

fn wchk_register_nominal_members_dec(p: Program&, cur_tid: i64, store_tid: i64) {
    let t: const Type& = p.types[cur_tid];
    if t.kind != TY_STRUCT && t.kind != TY_ENUM { return; }
    if watch_chk_decl_ty_mstart.len <= store_tid { watch_chk_decl_ty_mstart.resize(store_tid + 1, -1); }
    if watch_chk_decl_ty_mstart[store_tid] >= 0 { return; }
    watch_chk_decl_ty_mstart[store_tid] = watch_chk_decl_mem_nodes.len as i32;
    var f = t.first;
    while f >= 0 {
        watch_chk_decl_mem_nodes.push(f as i32);
        f = p.nodes[f].next as i64;
    }
}

recursive fn wchk_encode_type(p: Program&, tid: i64, depth: i64 = 0) -> i32 {
    if tid < 0 { return -1; }
    if tid < watch_chk_decl_types { return tid as i32; }
    if tid >= p.types.len || depth > 32 { return -2; }
    if tid < watch_chk_rev_type_map.len {
        let prev = watch_chk_rev_type_map[tid];
        if prev != -1 { return prev; }
    }
    let t: const Type& = p.types[tid];
    var store_id: i32 = -2;
    if t.kind == TY_REF && t.declaration < 0 && t.index_type < 0 && t.prefix < 0 && t.tail < 0 && t.storage == 0 &&
       (t.pool < 0 || t.pool < watch_chk_decls) {
        let el = wchk_encode_type(p, t.element, depth + 1);
        if el != -2 {
            let k0 = (0x3100000000000001 ^ ((el as! u64) * 11400714819323198485) ^ ((t.count as! u64) * 2654435761) ^
                      ((t.flags as! u64) * 14029467366897019727) ^ ((t.length_storage as! u64) * 2246822519) ^ ((t.pool as! u64) * 3266489917)) * 1099511628211;
            let k1 = (0x3100000000000002 ^ (k0 >> 27) ^ ((el as! u64) * 14029467366897019727)) * 11400714819323198485;
            store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec {
                kind: WCHK_TY_REF, a: el, b: t.pool as i32, c: t.count, d: t.flags, e: t.length_storage as i32,
            }, watch_chk_empty_i32[..]);
        }
    } else if t.kind == TY_SLICE && t.declaration < 0 && t.pool < 0 &&
              t.index_type < 0 && t.prefix < 0 && t.tail < 0 && t.storage == 0 {
        let el = wchk_encode_type(p, t.element, depth + 1);
        if el != -2 {
            let le: i32 = if t.length_explicit { 1 } else { 0 };
            let k0 = (0x4100000000000001 ^ ((el as! u64) * 11400714819323198485) ^ ((t.count as! u64) * 2654435761) ^
                      ((t.flags as! u64) * 14029467366897019727) ^ ((t.length_storage as! u64) * 2246822519) ^ ((le as! u64) << 56)) * 1099511628211;
            let k1 = (0x4100000000000002 ^ (k0 >> 27) ^ ((el as! u64) * 14029467366897019727)) * 11400714819323198485;
            store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec {
                kind: WCHK_TY_SLICE, a: el, c: t.count, d: t.flags, e: t.length_storage as i32, first: le,
            }, watch_chk_empty_i32[..]);
        }
    } else if t.kind == TY_ARRAY && t.pool < 0 && t.index_type < 0 &&
              t.prefix < 0 && t.tail < 0 && t.storage == 0 && t.element >= 0 {
        let el = wchk_encode_type(p, t.element, depth + 1);
        if el >= 0 {
            let le: i32 = if t.length_explicit { 1 } else { 0 };
            let k0 = (0x5100000000000001 ^ ((el as! u64) * 11400714819323198485) ^ ((t.array_kind as! u64) << 40) ^
                      ((t.count as! u64) * 2654435761) ^ ((t.flags as! u64) * 14029467366897019727) ^
                      ((t.length_storage as! u64) * 2246822519) ^ ((le as! u64) << 56)) * 1099511628211;
            let k1 = (0x5100000000000002 ^ (k0 >> 27) ^ ((el as! u64) * 14029467366897019727)) * 11400714819323198485;
            store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec {
                kind: WCHK_TY_ARRAY, a: el, b: t.array_kind as i32, c: t.count, d: t.flags, e: t.length_storage as i32, first: le,
            }, watch_chk_empty_i32[..]);
        }
    } else if t.kind == TY_TUPLE && t.first >= 0 && t.count > 0 && t.flags == 0 {
        let base = watch_chk_ty_scratch.len;
        var ok = true; var part = t.first;
        var k0: u64 = 0x6100000000000001 ^ ((t.count as! u64) * 11400714819323198485);
        var k1: u64 = 0x6100000000000002;
        while part >= 0 {
            let et = wchk_encode_type(p, p.nodes[part].type_id as i64, depth + 1);
            if et == -2 { ok = false; break; }
            let idx = watch_chk_ty_scratch.len - base;
            k0 = (k0 ^ ((et as! u64) * 14029467366897019727) ^ ((idx as! u64) * 2654435761)) * 1099511628211;
            k1 = (k1 ^ (k0 >> 29) ^ ((et as! u64) * 11400714819323198485)) * 14029467366897019727;
            watch_chk_ty_scratch.push(et);
            part = p.nodes[part].next as i64;
        }
        let cnt = watch_chk_ty_scratch.len - base;
        if ok && cnt == t.count {
            store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec { kind: WCHK_TY_TUPLE, count: cnt as i32 }, watch_chk_ty_scratch[base..base + cnt]);
        }
        watch_chk_ty_scratch.resize(base);
    } else if (t.flags & TF_CONST) != 0 {
        let base_flags = t.flags & ~TF_CONST;
        var cand = type_find(p, t.kind, t.element, t.count, base_flags, t.declaration);
        while cand >= 0 {
            let bt: const Type& = p.types[cand];
            if bt.kind == t.kind && bt.element == t.element && bt.count == t.count && bt.declaration == t.declaration &&
               bt.first == t.first && bt.flags == base_flags && bt.array_kind == t.array_kind && bt.storage == t.storage &&
               bt.length_storage == t.length_storage && bt.length_explicit == t.length_explicit && bt.pool == t.pool && bt.index_type == t.index_type {
                let base_s = wchk_encode_type(p, cand, depth + 1);
                if base_s >= 0 {
                    let k0 = (0x7100000000000001 ^ ((base_s as! u64) * 11400714819323198485)) * 1099511628211;
                    let k1 = 0x7100000000000002 ^ ((base_s as! u64) * 14029467366897019727);
                    store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec { kind: WCHK_TY_CONST, a: base_s, b: 1 }, watch_chk_empty_i32[..]);
                }
                break;
            }
            cand = p.type_links[cand].next;
        }
    } else if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 {
        let base_flags = t.flags & ~F_VARIABLE_MODE;
        var cand = type_find(p, t.kind, t.element, t.count, base_flags, t.declaration);
        while cand >= 0 {
            let bt: const Type& = p.types[cand];
            if bt.kind == TY_ENUM && bt.declaration == t.declaration && bt.first == t.first && bt.flags == base_flags {
                let base_s = wchk_encode_type(p, cand, depth + 1);
                if base_s >= 0 {
                    let k0 = (0x8100000000000001 ^ ((base_s as! u64) * 11400714819323198485)) * 1099511628211;
                    let k1 = 0x8100000000000002 ^ ((base_s as! u64) * 14029467366897019727);
                    store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec { kind: WCHK_TY_VAR_ENUM, a: base_s }, watch_chk_empty_i32[..]);
                }
                break;
            }
            cand = p.type_links[cand].next;
        }
    } else if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.flags == 0 && t.declaration >= 0 && t.arguments >= 0 &&
              t.pool < 0 && t.index_type < 0 {
        let orig = node_origin(p, t.declaration);
        if orig >= 0 && orig < p.nodes.len {
            let orig_sym = p.nodes[orig].symbol as i64;
            if orig_sym >= 0 && orig_sym < watch_chk_decls {
                let base = watch_chk_ty_scratch.len;
                var ok = true; var at = t.arguments;
                var k0: u64 = 0x9100000000000001 ^ ((orig_sym as! u64) * 11400714819323198485);
                var k1: u64 = 0x9100000000000002 ^ ((orig_sym as! u64) * 14029467366897019727);
                while at >= 0 {
                    let a_s = wchk_encode_type(p, p.nodes[at].type_id as i64, depth + 1);
                    if a_s < 0 { ok = false; break; }
                    let idx = watch_chk_ty_scratch.len - base;
                    k0 = (k0 ^ ((a_s as! u64) * 14029467366897019727) ^ ((idx as! u64) * 2654435761)) * 1099511628211;
                    k1 = (k1 ^ (k0 >> 29) ^ ((a_s as! u64) * 11400714819323198485)) * 14029467366897019727;
                    watch_chk_ty_scratch.push(a_s);
                    at = p.nodes[at].next as i64;
                }
                let cnt = watch_chk_ty_scratch.len - base;
                if ok && cnt > 0 {
                    store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec {
                        kind: WCHK_TY_NOMINAL, a: orig_sym as i32, count: cnt as i32,
                    }, watch_chk_ty_scratch[base..base + cnt]);
                    wchk_register_nominal_members_enc(p, tid, store_id);
                    if t.kind == TY_ENUM {
                        var vf = t.first; var vord: i32 = 0;
                        while vf >= 0 {
                            let pty = p.nodes[vf].type_id as i64;
                            if pty >= watch_chk_decl_types && pty < p.types.len {
                                let pk0 = (0xa100000000000001 ^ ((store_id as! u64) * 11400714819323198485) ^ ((vord as! u64) * 2654435761)) * 1099511628211;
                                let pk1 = (0xa100000000000002 ^ (pk0 >> 29) ^ ((vord as! u64) * 14029467366897019727)) * 11400714819323198485;
                                let p_sid = wchk_ty_intern(pk0, pk1, WatchChkTypeRec {
                                    kind: WCHK_TY_VARIANT_PAYLOAD, a: store_id, b: vord,
                                }, watch_chk_empty_i32[..]);
                                if watch_chk_rev_type_map.len <= pty { watch_chk_rev_type_map.resize(pty + 1, -1); }
                                watch_chk_rev_type_map[pty] = p_sid;
                                if watch_chk_type_map.len <= (p_sid as i64) { watch_chk_type_map.resize((p_sid as i64) + 1, -1); }
                                watch_chk_type_map[p_sid] = pty as i32;
                                wchk_register_nominal_members_enc(p, pty, p_sid);
                                wchk_register_nominal_members_dec(p, pty, p_sid as i64);
                            }
                            vord += 1; vf = p.nodes[vf].next as i64;
                        }
                    }
                }
                watch_chk_ty_scratch.resize(base);
            }
        }
    }
    if watch_chk_rev_type_map.len <= tid { watch_chk_rev_type_map.resize(tid + 1, -1); }
    watch_chk_rev_type_map[tid] = store_id;
    if store_id >= 0 {
        if watch_chk_type_map.len <= (store_id as i64) { watch_chk_type_map.resize((store_id as i64) + 1, -1); }
        watch_chk_type_map[store_id] = tid as i32;
        if watch_chk_types[store_id].kind == WCHK_TY_NOMINAL {
            wchk_register_nominal_members_dec(p, tid, store_id as i64);
        }
    }
    return store_id;
}

recursive fn wchk_ensure_laid_out(p: Program&, c: Checker&, tid: i64, depth: i64 = 0) {
    if tid < 0 || tid >= p.types.len || depth > 16 { return; }
    let t: const Type& = p.types[tid];
    if t.kind == TY_STRUCT || t.kind == TY_ENUM {
        if t.declaration >= 0 && (p.nodes[t.declaration].flags & F_CHECKED) == 0 && p.nodes[t.declaration].third < 0 {
            let base = if (t.flags & TF_CONST) != 0 { check_type_const(p, tid, false) } else { tid };
            check_layout_nominal(p, c, base);
            if base != tid {
                let bt: const Type& = p.types[base];
                p.types[tid].size = bt.size; p.types[tid].align = bt.align;
                p.types[tid].first = bt.first; p.types[tid].count = bt.count;
                p.types[tid].prefix = bt.prefix; p.types[tid].tail = bt.tail;
                p.types[tid].length_storage = bt.length_storage;
            }
        }
    } else if t.kind == TY_ARRAY && t.size < 0 {
        check_layout_deferred_array(p, c, tid, 0);
    } else if t.kind == TY_REF || t.kind == TY_SLICE || t.kind == TY_ARRAY {
        let el = t.element;
        if el >= 0 && el < p.types.len {
            let et: const Type& = p.types[el];
            if (et.kind == TY_STRUCT || et.kind == TY_ENUM) && et.declaration >= 0 &&
               (p.nodes[et.declaration].flags & F_CHECKED) == 0 && p.nodes[et.declaration].third < 0 ||
               et.kind == TY_ARRAY && et.size < 0 {
                wchk_ensure_laid_out(p, c, el, depth + 1);
            }
        }
    }
}

recursive fn wchk_resolve_type(p: Program&, c: Checker&, store_tid: i64) -> i64 {
    if store_tid < 0 { return -1; }
    if store_tid >= watch_chk_types.len { return -2; }
    if store_tid < watch_chk_type_map.len && watch_chk_type_map[store_tid] >= 0 {
        return watch_chk_type_map[store_tid] as i64;
    }
    let rec: const WatchChkTypeRec& = watch_chk_types[store_tid];
    var res: i64 = -2;
    if rec.kind == WCHK_TY_REF {
        let el = wchk_resolve_type(p, c, rec.a as i64);
        if el >= -1 {
            res = check_type(p, TY_REF, el, rec.c, -1, rec.d);
            if rec.e >= 0 {
                var copy = p.types[res];
                copy.length_storage = rec.e as i64;
                copy.pool = rec.b as i64;
                copy.size = rec.e as i64;
                copy.align = 1;
                res = intern_type(p, copy);
            }
        }
    } else if rec.kind == WCHK_TY_SLICE {
        let el = wchk_resolve_type(p, c, rec.a as i64);
        if el >= -1 {
            res = check_type(p, TY_SLICE, el, rec.c, -1, rec.d & ~TF_CONST);
            if (rec.d & TF_CONST) != 0 { res = check_type_const(p, res, true); }
            if rec.first != 0 {
                var copy = p.types[res];
                copy.length_explicit = true;
                copy.length_storage = rec.e as i64;
                res = intern_type(p, copy);
            }
        }
    } else if rec.kind == WCHK_TY_ARRAY {
        let el = wchk_resolve_type(p, c, rec.a as i64);
        if el >= 0 {
            res = check_array_type(p, el, rec.c, rec.b as i64, rec.d);
            if rec.first != 0 {
                var copy = p.types[res];
                copy.length_explicit = true;
                copy.length_storage = rec.e as i64;
                res = intern_type(p, copy);
            }
        }
    } else if rec.kind == WCHK_TY_CONST {
        let base = wchk_resolve_type(p, c, rec.a as i64);
        if base >= 0 { res = check_type_const(p, base, rec.b != 0); }
    } else if rec.kind == WCHK_TY_VAR_ENUM {
        let base = wchk_resolve_type(p, c, rec.a as i64);
        if base >= 0 {
            let bt: const Type& = p.types[base];
            let vflags = bt.flags | F_VARIABLE_MODE;
            var found: i64 = -1;
            var cand = type_find(p, TY_ENUM, bt.element, bt.count, vflags, bt.declaration);
            while cand >= 0 {
                if p.types[cand].kind == TY_ENUM && p.types[cand].declaration == bt.declaration && p.types[cand].flags == vflags { found = cand; break; }
                cand = p.type_links[cand].next;
            }
            if found < 0 {
                var copy = bt; copy.flags = vflags; copy.size = p.control_bytes; copy.align = p.control_align;
                found = add_type(p, copy);
            }
            res = found;
        }
    } else if rec.kind == WCHK_TY_TUPLE {
        var first: i64 = -1; var prev: i64 = -1;
        var ok = true;
        for i in 0..(rec.count as i64) {
            let et = wchk_resolve_type(p, c, watch_chk_tuple_elems[(rec.first as i64) + i] as i64);
            if et < -1 { ok = false; break; }
            let nid = p.nodes.len;
            p.nodes.push(Node { kind: N_TYPE_NAME as i32, type_id: et as i32 });
            if prev < 0 { first = nid; } else { p.nodes[prev].next = nid as i32; }
            prev = nid;
        }
        if ok && first >= 0 { res = check_tuple(p, first); }
    } else if rec.kind == WCHK_TY_NOMINAL {
        let orig_decl = p.symbols[rec.a].node;
        if orig_decl >= 0 && orig_decl < p.nodes.len {
            let dtok = p.nodes[orig_decl].token;
            var first: i64 = -1; var prev: i64 = -1;
            var ok = true;
            for i in 0..(rec.count as i64) {
                let at = wchk_resolve_type(p, c, watch_chk_tuple_elems[(rec.first as i64) + i] as i64);
                if at < 0 { ok = false; break; }
                let nid = p.nodes.len;
                p.nodes.push(Node { kind: N_TYPE_NAME as i32, token: dtok, type_id: at as i32 });
                if prev < 0 { first = nid; } else { p.nodes[prev].next = nid as i32; }
                prev = nid;
            }
            if ok && first >= 0 {
                let d0 = p.diagnostics.len;
                let inst = check_nominal_instance(p, c, orig_decl, first, dtok as i64);
                if inst >= 0 && p.diagnostics.len == d0 {
                    res = inst;
                    wchk_register_nominal_members_dec(p, res, store_tid);
                    if watch_chk_rec_active { wchk_register_nominal_members_enc(p, res, store_tid as i32); }
                }
            }
        }
    } else if rec.kind == WCHK_TY_VARIANT_PAYLOAD {
        let ety = wchk_resolve_type(p, c, rec.a as i64);
        if ety >= 0 && ety < p.types.len && p.types[ety].kind == TY_ENUM {
            wchk_ensure_laid_out(p, c, ety);
            var vf = p.types[ety].first; var k: i32 = 0;
            while vf >= 0 && k < rec.b { vf = p.nodes[vf].next as i64; k += 1; }
            if vf >= 0 && p.nodes[vf].type_id >= 0 {
                res = p.nodes[vf].type_id as i64;
                wchk_register_nominal_members_dec(p, res, store_tid);
                if watch_chk_rec_active { wchk_register_nominal_members_enc(p, res, store_tid as i32); }
            }
        }
    }
    if res >= 0 {
        if watch_chk_type_map.len <= store_tid { watch_chk_type_map.resize(store_tid + 1, -1); }
        watch_chk_type_map[store_tid] = res as i32;
        if watch_chk_rev_type_map.len <= res { watch_chk_rev_type_map.resize(res + 1, -1); }
        watch_chk_rev_type_map[res] = store_tid as i32;
    }
    return res;
}

inline fn wchk_mapped_type(store_tid: i32) -> i64 {
    if store_tid < 0 { return -1; }
    return watch_chk_type_map[store_tid] as i64;
}

fn wchk_preresolve_req_types(p: Program&, c: Checker&, req_first: i32, req_count: i32) -> bool {
    for ri in req_first..req_first + req_count {
        let enc = watch_chk_req_tys[ri];
        let need_layout = (enc & 0x40000000) != 0;
        let stid = enc & 0x3fffffff;
        let want: u8 = if need_layout { 2 } else { 1 };
        if (stid as i64) < watch_chk_ty_ready.len && watch_chk_ty_ready[stid] >= want { continue; }
        let cur = wchk_resolve_type(p, c, stid as i64);
        if cur < 0 { return false; }
        if need_layout {
            wchk_ensure_laid_out(p, c, cur);
            if p.types[cur].kind == TY_STRUCT || p.types[cur].kind == TY_ENUM {
                wchk_register_nominal_members_dec(p, cur, stid as i64);
            }
        }
        if watch_chk_ty_ready.len <= (stid as i64) { watch_chk_ty_ready.resize((stid as i64) + 1, 0); }
        if watch_chk_ty_ready[stid] < want { watch_chk_ty_ready[stid] = want; }
    }
    return true;
}

fn wchk_note_op_fn(op_sym: i64, op: i64, lf: i64, rf: i64, rt: i64) {
    if !watch_chk_rec_active || op_sym < 0 { return; }
    if watch_chk_op_by_sym.len <= op_sym { watch_chk_op_by_sym.resize(op_sym + 1, -1); }
    if watch_chk_op_by_sym[op_sym] >= 0 { return; }
    watch_chk_op_by_sym[op_sym] = watch_chk_op_recs.len as i32;
    watch_chk_op_recs.push(WatchChkOpRec { op: op as i32, left_tid: lf as i32, right_tid: rf as i32, res_tid: rt as i32 });
}

fn wchk_fn_summary(p: Program&, c: Checker&, fn_node: i64) -> bool, i64, i64, u64, u64 {
    if fn_node < 0 || fn_node >= p.nodes.len { return false, 0, -1, 0, 0; }
    let n: const Node& = p.nodes[fn_node];
    let can_memo = (n.flags & F_CHECKED) != 0 && c.needs.len == 0 && c.literal_uses.len == 0;
    if can_memo && fn_node < watch_chk_sum_memo.len && watch_chk_sum_memo[fn_node].valid {
        let m: const WatchChkSumMemo& = watch_chk_sum_memo[fn_node];
        return m.ok, m.flags, m.ret_tid, m.eff_h, m.rr_h;
    }
    if n.type_id < 0 { return false, 0, -1, 0, 0; }
    if check_environment_head(c, fn_node) >= 0 { return false, 0, -1, 0, 0; }
    if n.scope >= 0 && n.scope < c.scopes.len && c.scopes[n.scope].outer_exits >= 0 { return false, 0, -1, 0, 0; }
    if c.needs.len > 0 {
        for nd in c.needs { if nd.function_node == fn_node { return false, 0, -1, 0, 0; } }
    }
    if c.literal_uses.len > 0 {
        var pm = n.first as i64;
        while pm >= 0 {
            let ps = p.nodes[pm].symbol as i64;
            for lu in c.literal_uses { if lu.symbol == ps { return false, 0, -1, 0, 0; } }
            pm = p.nodes[pm].next as i64;
        }
    }
    let flags = n.flags & (F_DIVERGES | F_RETURNS | F_CAPTURE | F_NONLOCAL);
    let ret_tid = p.types[n.type_id].element;
    var eh: u64 = 1469598103934665603;
    if fn_node < c.effect_lists.len {
        var at = c.effect_lists[fn_node].first;
        while at >= 0 {
            let ef: const CheckEffect& = c.effects[at]; at = ef.next;
            let rs: const Symbol& = p.symbols[ef.root];
            if rs.owner == fn_node && (rs.flags & S_PARAMETER) == 0 { continue; }
            var key: i64 = 0;
            if rs.owner == fn_node && (rs.flags & S_PARAMETER) != 0 { key = -2 - rs.slot; }
            else if (rs.flags & S_GLOBAL) != 0 && ef.root < watch_chk_decls { key = ef.root; }
            else if (rs.flags & (S_GLOBAL | S_PARAMETER)) == 0 && rs.owner >= 0 && rs.owner != fn_node { continue; }
            else {
                if can_memo {
                    if watch_chk_sum_memo.len <= fn_node { watch_chk_sum_memo.resize(fn_node + 1, WatchChkSumMemo {}); }
                    watch_chk_sum_memo[fn_node] = WatchChkSumMemo { valid: true, ok: false };
                }
                return false, 0, -1, 0, 0;
            }
            eh = (eh ^ ((key as! u64) * 11400714819323198485) ^ ((ef.kind as! u64) * 14029467366897019727)) * 1099511628211;
        }
    }
    var rh: u64 = 1469598103934665603;
    if fn_node < c.return_root_lists.len {
        var at = c.return_root_lists[fn_node].first;
        while at >= 0 {
            let rr: const CheckReturnRoot& = c.return_roots[at]; at = rr.next;
            var key: i64 = 0;
            if rr.root < 0 { key = rr.root - 1000000; }
            else {
                let rs: const Symbol& = p.symbols[rr.root];
                if rs.owner == fn_node && (rs.flags & S_PARAMETER) != 0 { key = -2 - rs.slot; }
                else if (rs.flags & S_GLOBAL) != 0 && rr.root < watch_chk_decls { key = rr.root; }
                else if (rs.flags & (S_GLOBAL | S_PARAMETER)) == 0 && rs.owner >= 0 { continue; }
                else {
                    if can_memo {
                        if watch_chk_sum_memo.len <= fn_node { watch_chk_sum_memo.resize(fn_node + 1, WatchChkSumMemo {}); }
                        watch_chk_sum_memo[fn_node] = WatchChkSumMemo { valid: true, ok: false };
                    }
                    return false, 0, -1, 0, 0;
                }
            }
            rh = (rh ^ ((rr.index as! u64) * 2654435761) ^ ((key as! u64) * 11400714819323198485) ^ ((rr.kind as! u64) * 14029467366897019727)) * 1099511628211;
        }
    }
    if can_memo {
        if watch_chk_sum_memo.len <= fn_node { watch_chk_sum_memo.resize(fn_node + 1, WatchChkSumMemo {}); }
        watch_chk_sum_memo[fn_node] = WatchChkSumMemo { valid: true, ok: true, flags: flags, ret_tid: ret_tid, eff_h: eh, rr_h: rh };
    }
    return true, flags, ret_tid, eh, rh;
}

inline fn wchk_op_bucket_key(p: Program&, op: i64, left_f: i64, right_f: i64) -> u64, u64 {
    let lk: i64 = if left_f >= 0 && left_f < p.types.len { p.types[left_f].kind } else { -1 };
    let ld: i64 = if left_f >= 0 && left_f < p.types.len { p.types[left_f].declaration } else { -1 };
    let rk: i64 = if right_f >= 0 && right_f < p.types.len { p.types[right_f].kind } else { -1 };
    let rd: i64 = if right_f >= 0 && right_f < p.types.len { p.types[right_f].declaration } else { -1 };
    let k0 = (((op as! u64) * 11400714819323198485) ^ ((lk as! u64) * 2654435761) ^ ((ld as! u64) * 14029467366897019727)) * 1099511628211;
    let k1 = (((rk as! u64) * 2246822519) ^ ((rd as! u64) * 3266489917) ^ (k0 >> 29)) * 11400714819323198485;
    return k0, k1;
}

fn wchk_op_ht_sync(p: Program&, c: Checker&) {
    if watch_chk_op_ht_synced == c.operation_functions.len { return; }
    if watch_chk_op_ht_v.len == 0 || c.operation_functions.len * 2 + 8 >= watch_chk_op_ht_v.len {
        var ncap = if watch_chk_op_ht_v.len == 0 { 256 } else { watch_chk_op_ht_v.len * 2 };
        while c.operation_functions.len * 2 + 8 >= ncap { ncap *= 2; }
        watch_chk_op_ht_k0.clear(); watch_chk_op_ht_k0.resize(ncap, 0);
        watch_chk_op_ht_k1.clear(); watch_chk_op_ht_k1.resize(ncap, 0);
        watch_chk_op_ht_v.clear(); watch_chk_op_ht_v.resize(ncap, -1);
        watch_chk_op_ht_synced = 0;
    }
    let mask = watch_chk_op_ht_v.len - 1;
    while watch_chk_op_ht_synced < c.operation_functions.len {
        let cand = c.operation_functions[watch_chk_op_ht_synced];
        watch_chk_op_ht_synced += 1;
        let cn: const Node& = p.nodes[cand];
        if cn.kind != N_FUNCTION || (cn.flags & F_SYNTHETIC) == 0 || cn.first < 0 { continue; }
        let f1 = cn.first as i64; let f2 = p.nodes[f1].next as i64;
        let lf = p.nodes[f1].type_id as i64;
        let rf = if f2 >= 0 { p.nodes[f2].type_id as i64 } else { -1 };
        let k0, k1 = wchk_op_bucket_key(p, cn.aux as i64, lf, rf);
        var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
        while watch_chk_op_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
        watch_chk_op_ht_k0[sl] = k0; watch_chk_op_ht_k1[sl] = k1; watch_chk_op_ht_v[sl] = cand as i32;
    }
}

fn wchk_op_find(p: Program&, c: Checker&, op: i64, left_f: i64, right_f: i64) -> i64 {
    wchk_op_ht_sync(p, c);
    if watch_chk_op_ht_v.len == 0 { return -1; }
    let k0, k1 = wchk_op_bucket_key(p, op, left_f, right_f);
    let mask = watch_chk_op_ht_v.len - 1;
    var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
    loop {
        let cand = watch_chk_op_ht_v[sl] as i64;
        if cand < 0 { return -1; }
        if watch_chk_op_ht_k0[sl] == k0 && watch_chk_op_ht_k1[sl] == k1 {
            let cn: const Node& = p.nodes[cand];
            if (cn.aux as i64) == op && cn.first >= 0 {
                let f1 = cn.first as i64; let f2 = p.nodes[f1].next as i64;
                if check_same_type(p, p.nodes[f1].type_id as i64, left_f) &&
                   (right_f < 0 && f2 < 0 || right_f >= 0 && f2 >= 0 && check_same_type(p, p.nodes[f2].type_id as i64, right_f)) {
                    return cand;
                }
            }
        }
        sl = (sl + 1) & mask;
    }
}

inline fn wchk_add_mdep(mdeps: WatchChkModDep[>..]&, src: i32, mod_id: i32) {
    if src < 0 || mod_id < 0 { return; }
    for md in mdeps { if md.src_id == src && md.mod_id == mod_id { return; } }
    mdeps.push(WatchChkModDep { src_id: src, mod_id: mod_id });
}

inline fn wchk_map_put(keys: i32[>..]&, vals: i32[>..]&, key: i64, val: i32) {
    let mask = keys.len - 1;
    let h = (key as! u64) * 11400714819323198485;
    var sl = ((h ^ (h >> 29)) as! i64) & mask;
    let k32 = key as i32;
    loop {
        let cur = keys[sl];
        if cur < 0 { keys[sl] = k32; vals[sl] = val; return; }
        if cur == k32 { return; }
        sl = (sl + 1) & mask;
    }
}
inline fn wchk_map_get(keys: const i32[:], vals: const i32[:], key: i64) -> i64 {
    let mask = keys.len - 1;
    let h = (key as! u64) * 11400714819323198485;
    var sl = ((h ^ (h >> 29)) as! i64) & mask;
    let k32 = key as i32;
    loop {
        let cur = keys[sl];
        if cur < 0 { return -1; }
        if cur == k32 { return vals[sl] as i64; }
        sl = (sl + 1) & mask;
    }
}

fn wchk_encode_tok(p: Program&, tok: i64, dtok_k: i32[>..]&, dtok_v: i32[>..]&,
                   dtoks: WatchChkDynTok[>..]&, strs: u8[>..]&) -> bool, i32, i32, i32 {
    if tok < 0 || tok >= p.tokens.len { return true, -1, -1, 0; }
    let t: const Token& = p.tokens[tok];
    let sid = t.source as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return false, -1, -1, 0; }
    let src: const Source& = p.sources[sid];
    if tok >= src.token_start && tok < src.token_end {
        return true, sid as i32, watch_source_modules[sid], (tok - src.token_start) as i32;
    }
    let prev = wchk_map_get(dtok_k[..], dtok_v[..], tok);
    if prev >= 0 { return true, -2, -1, prev as i32; }
    if (t.start as i64) < src.text_start || (t.end as i64) < (t.start as i64) || (t.end as i64) > src.text_start + src.text_len {
        return false, -1, -1, 0;
    }
    var str_start: i32 = -1; var str_len: i32 = 0;
    if t.kind == T_STRLIT {
        let ts = t.text_start as i64; let tl = t.text_len as i64;
        if ts < 0 || tl < 0 || ts + tl > p.text.len { return false, -1, -1, 0; }
        str_start = strs.len as i32; str_len = tl as i32;
        strs.append(p.text[ts..ts + tl]);
    }
    if dtoks.len * 2 + 4 >= dtok_k.len {
        let ncap = dtok_k.len * 2;
        var ok: i32[>..] = []; ok.append(dtok_k);
        var ov: i32[>..] = []; ov.append(dtok_v);
        dtok_k.clear(); dtok_k.resize(ncap, -1); dtok_v.clear(); dtok_v.resize(ncap, -1);
        for ki in 0..ok.len { if ok[ki] >= 0 { wchk_map_put(dtok_k, dtok_v, ok[ki] as i64, ov[ki]); } }
    }
    let idx = dtoks.len as i32;
    dtoks.push(WatchChkDynTok {
        integer: t.integer,
        start_rel: ((t.start as i64) - src.text_start) as i32,
        end_rel: ((t.end as i64) - src.text_start) as i32,
        str_start: str_start, str_len: str_len,
        line: t.line, src_id: sid as i32, mod_id: watch_source_modules[sid],
        kind: t.kind, flags: t.flags,
    });
    wchk_map_put(dtok_k, dtok_v, tok, idx);
    return true, -2, -1, idx;
}

inline fn wchk_set_replay_key(fn_node: i64, key: i32) {
    if fn_node < 0 { return; }
    if watch_fn_replay_key.len <= fn_node { watch_fn_replay_key.resize(fn_node + 1, -1); }
    watch_fn_replay_key[fn_node] = key;
}

inline fn wchk_set_fn_syms(fn_node: i64, base: i32, count: i32) {
    if fn_node < 0 { return; }
    if watch_fn_sym_base.len <= fn_node { watch_fn_sym_base.resize(fn_node + 1, -1); }
    if watch_fn_sym_count.len <= fn_node { watch_fn_sym_count.resize(fn_node + 1, 0); }
    watch_fn_sym_base[fn_node] = base;
    watch_fn_sym_count[fn_node] = count;
}

recursive fn wchk_hash_type_any(p: Program&, tid: i64, depth: i64) -> u64 {
    if tid < 0 || tid >= p.types.len || depth > 64 { return 0x5748540000000001; }
    let ok, a, b = wchk_type_key(p, tid);
    if ok { return a ^ (b * 1099511628211); }
    let t: const Type& = p.types[tid];
    var h: u64 = (0x5748540000000002 ^ ((t.kind as! u64) * 11400714819323198485) ^
                  ((t.array_kind as! u64) << 40) ^ ((t.storage as! u64) << 48) ^
                  ((t.count as! u64) * 2654435761) ^ ((t.flags as! u64) * 14029467366897019727)) * 1099511628211;
    if t.declaration >= 0 && t.declaration < p.nodes.len {
        let dsym = p.nodes[t.declaration].symbol as i64;
        if dsym >= 0 && dsym < watch_chk_decls { h = (h ^ ((dsym as! u64) * 11400714819323198485)) * 1099511628211; }
        else {
            let dorig = node_origin(p, t.declaration);
            if dorig >= 0 && dorig < p.nodes.len { h = (h ^ ((p.nodes[dorig].symbol as! u64) * 14029467366897019727)) * 1099511628211; }
        }
    }
    if t.element >= 0 { h = (h ^ wchk_hash_type_any(p, t.element, depth + 1)) * 1099511628211; }
    if t.index_type >= 0 { h = (h ^ wchk_hash_type_any(p, t.index_type, depth + 1) ^ 0x494e4458) * 1099511628211; }
    if t.length_storage >= 0 { h = (h ^ ((t.length_storage as! u64) * 2246822519) ^ 0x4c454e53) * 1099511628211; }
    if t.pool >= 0 { h = (h ^ ((t.pool as! u64) * 2246822519) ^ 0x504f4f4c) * 1099511628211; }
    if t.prefix >= 0 { h = (h ^ wchk_hash_type_any(p, t.prefix, depth + 1) ^ 0x50524546) * 1099511628211; }
    if t.tail >= 0 { h = (h ^ ((t.tail as! u64) * 3266489917) ^ 0x5441494c) * 1099511628211; }
    if t.kind == TY_TUPLE || t.kind == TY_FN {
        var part = t.first as i64;
        while part >= 0 && part < p.nodes.len {
            h = (h ^ wchk_hash_type_any(p, p.nodes[part].type_id as i64, depth + 1)) * 1099511628211;
            part = p.nodes[part].next as i64;
        }
    }
    return h;
}

fn wchk_record_spec_bind_hash(p: Program&, c: Checker&, copy_node: i64, bindings: const CheckList&) {
    if copy_node < 0 { return; }
    var h: u64 = 0x5350424800000001 ^ ((bindings.count as! u64) * 11400714819323198485);
    var item = bindings.first;
    var ord: u64 = 0;
    for _ in 0..bindings.count {
        let b = c.binding_work[item]; item = b.next;
        let th = wchk_hash_type_any(p, b.value, 0);
        h = (h ^ th ^ (ord * 2654435761) ^ (if b.literal { 0x9e3779b97f4a7c15 } else { 0 })) * 1099511628211;
        ord += 1;
    }
    if watch_fn_spec_bind_h.len <= copy_node { watch_fn_spec_bind_h.resize(copy_node + 1, 0); }
    watch_fn_spec_bind_h[copy_node] = h;
}

recursive fn wchk_type_key(p: Program&, tid: i64, depth: i64 = 0) -> bool, u64, u64 {
    if tid < 0 { return true, 0x1000000000000001, 0x517cc1b727220a95; }
    if tid < watch_chk_decl_types {
        let u = tid as! u64;
        return true, 0x2000000000000000 ^ (u * 11400714819323198485), 0x9e3779b97f4a7c15 ^ (u * 14029467366897019727);
    }
    if tid >= p.types.len || depth > 32 { return false, 0, 0; }
    let t: const Type& = p.types[tid];
    if t.kind == TY_REF && t.declaration < 0 && t.index_type < 0 && t.prefix < 0 && t.tail < 0 && t.storage == 0 &&
       (t.pool < 0 || t.pool < watch_chk_decls) {
        let ok, a, b = wchk_type_key(p, t.element, depth + 1);
        if !ok { return false, 0, 0; }
        let h0 = (a ^ 0x3100000000000001 ^ ((t.count as! u64) * 2654435761) ^ ((t.flags as! u64) * 14029467366897019727) ^
                  ((t.length_storage as! u64) * 2246822519) ^ ((t.pool as! u64) * 3266489917)) * 1099511628211;
        let h1 = (b ^ (h0 >> 27) ^ 0x3100000000000002) * 11400714819323198485;
        return true, h0, h1;
    }
    if t.kind == TY_SLICE && t.declaration < 0 && t.pool < 0 &&
       t.index_type < 0 && t.prefix < 0 && t.tail < 0 && t.storage == 0 {
        let ok, a, b = wchk_type_key(p, t.element, depth + 1);
        if !ok { return false, 0, 0; }
        let le: u64 = if t.length_explicit { 1 } else { 0 };
        let h0 = (a ^ 0x4100000000000001 ^ ((t.array_kind as! u64) << 40) ^ ((t.count as! u64) * 2654435761) ^
                  ((t.flags as! u64) * 14029467366897019727) ^ ((t.length_storage as! u64) * 2246822519) ^ (le << 56)) * 1099511628211;
        let h1 = (b ^ (h0 >> 27) ^ 0x4100000000000002) * 11400714819323198485;
        return true, h0, h1;
    }
    if t.kind == TY_ARRAY && t.pool < 0 && t.index_type < 0 &&
       t.prefix < 0 && t.tail < 0 && t.storage == 0 && t.element >= 0 {
        let ok, a, b = wchk_type_key(p, t.element, depth + 1);
        if !ok { return false, 0, 0; }
        let le: u64 = if t.length_explicit { 1 } else { 0 };
        let h0 = (a ^ 0x5100000000000001 ^ ((t.array_kind as! u64) << 40) ^ ((t.count as! u64) * 2654435761) ^
                  ((t.flags as! u64) * 14029467366897019727) ^ ((t.length_storage as! u64) * 2246822519) ^ (le << 56)) * 1099511628211;
        let h1 = (b ^ (h0 >> 27) ^ 0x5100000000000002) * 11400714819323198485;
        return true, h0, h1;
    }
    if t.kind == TY_TUPLE && t.first >= 0 && t.count > 0 && t.flags == 0 {
        var h0: u64 = 0x6100000000000001 ^ ((t.count as! u64) * 11400714819323198485);
        var h1: u64 = 0x6100000000000002;
        var part = t.first; var cnt = 0;
        while part >= 0 {
            let ok, a, b = wchk_type_key(p, p.nodes[part].type_id as i64, depth + 1);
            if !ok { return false, 0, 0; }
            h0 = (h0 ^ a ^ ((cnt as! u64) * 2654435761)) * 1099511628211;
            h1 = (h1 ^ b ^ (h0 >> 29)) * 11400714819323198485;
            cnt += 1; part = p.nodes[part].next as i64;
        }
        if cnt != t.count { return false, 0, 0; }
        return true, h0, h1;
    }
    if (t.flags & TF_CONST) != 0 {
        let base_flags = t.flags & ~TF_CONST;
        var cand = type_find(p, t.kind, t.element, t.count, base_flags, t.declaration);
        while cand >= 0 {
            let bt: const Type& = p.types[cand];
            if bt.kind == t.kind && bt.element == t.element && bt.count == t.count && bt.declaration == t.declaration &&
               bt.first == t.first && bt.flags == base_flags && bt.array_kind == t.array_kind && bt.storage == t.storage &&
               bt.length_storage == t.length_storage && bt.length_explicit == t.length_explicit && bt.pool == t.pool && bt.index_type == t.index_type {
                let ok, a, b = wchk_type_key(p, cand, depth + 1);
                if !ok { return false, 0, 0; }
                return true, (0x7100000000000001 ^ a) * 1099511628211, 0x7100000000000002 ^ b;
            }
            cand = p.type_links[cand].next;
        }
    }
    if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 {
        let base_flags = t.flags & ~F_VARIABLE_MODE;
        var cand = type_find(p, t.kind, t.element, t.count, base_flags, t.declaration);
        while cand >= 0 {
            let bt: const Type& = p.types[cand];
            if bt.kind == TY_ENUM && bt.declaration == t.declaration && bt.first == t.first && bt.flags == base_flags {
                let ok, a, b = wchk_type_key(p, cand, depth + 1);
                if !ok { return false, 0, 0; }
                return true, (0x8100000000000001 ^ a) * 1099511628211, 0x8100000000000002 ^ b;
            }
            cand = p.type_links[cand].next;
        }
    }
    if (t.kind == TY_STRUCT || t.kind == TY_ENUM) && t.flags == 0 && t.declaration >= 0 && t.arguments >= 0 &&
       t.pool < 0 && t.index_type < 0 {
        let orig = node_origin(p, t.declaration);
        if orig >= 0 && orig < p.nodes.len {
            let orig_sym = p.nodes[orig].symbol as i64;
            if orig_sym >= 0 && orig_sym < watch_chk_decls {
                var h0: u64 = 0x9100000000000001 ^ ((orig_sym as! u64) * 11400714819323198485);
                var h1: u64 = 0x9100000000000002 ^ ((orig_sym as! u64) * 14029467366897019727);
                var at = t.arguments; var cnt = 0;
                while at >= 0 {
                    let ok, a, b = wchk_type_key(p, p.nodes[at].type_id as i64, depth + 1);
                    if !ok { return false, 0, 0; }
                    h0 = (h0 ^ a ^ ((cnt as! u64) * 2654435761)) * 1099511628211;
                    h1 = (h1 ^ b ^ (h0 >> 29)) * 11400714819323198485;
                    cnt += 1; at = p.nodes[at].next as i64;
                }
                if cnt > 0 { return true, h0, h1; }
            }
        }
    }
    return false, 0, 0;
}

fn wchk_spec_ht_upsert(k0: u64, k1: u64, orig_sym: i32, binds: const WatchChkBind[:], val: i32) {
    if watch_chk_spec_ht_v.len > 0 {
        let mask = watch_chk_spec_ht_v.len - 1;
        var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
        loop {
            let cand = watch_chk_spec_ht_v[sl];
            if cand < 0 { break; }
            if watch_chk_spec_ht_k0[sl] == k0 && watch_chk_spec_ht_k1[sl] == k1 {
                let e: const WatchChkSpec& = watch_chk_specs[cand];
                if e.orig_sym == orig_sym && (e.bind_count as i64) == binds.len {
                    var eq = true;
                    for bi in 0..binds.len {
                        let eb = watch_chk_binds[(e.bind_first as i64) + bi];
                        let nb = binds[bi];
                        if eb.param_kind != nb.param_kind || eb.literal != nb.literal ||
                           eb.param_ord != nb.param_ord || eb.val_tid != nb.val_tid { eq = false; break; }
                    }
                    if eq { watch_chk_spec_ht_v[sl] = val; return; }
                }
            }
            sl = (sl + 1) & mask;
        }
    }
    if watch_chk_spec_ht_v.len == 0 || watch_chk_specs.len * 2 + 4 >= watch_chk_spec_ht_v.len {
        let ncap = if watch_chk_spec_ht_v.len == 0 { 1024 } else { watch_chk_spec_ht_v.len * 2 };
        var ok0: u64[>..] = []; ok0.append(watch_chk_spec_ht_k0);
        var ok1: u64[>..] = []; ok1.append(watch_chk_spec_ht_k1);
        var ov: i32[>..] = []; ov.append(watch_chk_spec_ht_v);
        watch_chk_spec_ht_k0.clear(); watch_chk_spec_ht_k0.resize(ncap, 0);
        watch_chk_spec_ht_k1.clear(); watch_chk_spec_ht_k1.resize(ncap, 0);
        watch_chk_spec_ht_v.clear(); watch_chk_spec_ht_v.resize(ncap, -1);
        let mask = ncap - 1;
        for i in 0..ov.len {
            if ov[i] < 0 { continue; }
            var sl = (((ok0[i] ^ (ok0[i] >> 29) ^ ok1[i]) as! i64) & mask);
            while watch_chk_spec_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
            watch_chk_spec_ht_k0[sl] = ok0[i]; watch_chk_spec_ht_k1[sl] = ok1[i]; watch_chk_spec_ht_v[sl] = ov[i];
        }
    }
    let mask = watch_chk_spec_ht_v.len - 1;
    var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
    while watch_chk_spec_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
    watch_chk_spec_ht_k0[sl] = k0; watch_chk_spec_ht_k1[sl] = k1; watch_chk_spec_ht_v[sl] = val;
}

var watch_chk_last_recorded_fn: i32 = -1;

fn watch_chk_record_fn(p: Program&, c: Checker&, fn_node: i64, frame: const WatchChkRecFrame&, scc_member: bool = false) {
    watch_chk_last_recorded_fn = -1;
    if !watch_chk_rec_active || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body { return; }
    if frame.hit_backedge { watch_chk_ref_stats[0] += 1; return; }
    if p.diagnostics.len != frame.diag0 { return; }
    let own_warns = (p.warnings.len - frame.warn0) - frame.child_warns;
    let own_gvw = (watch_chk_glob_var_writes - frame.gvw0) - frame.child_gvw;
    let own_srcs = (p.sources.len - frame.src0) - frame.child_srcs;
    let own_exp = (c.expansion_nodes - frame.exp0) - frame.child_exp;
    let tot_se = (c.defers.count - frame.def0) + (c.environments.len - frame.env0) +
                 (c.outer_exits.len - frame.oex0) + (c.needs.len - frame.need0) +
                 (c.render_hooks.len - frame.rend0) +
                 (c.format_symbols.len - frame.fmt0) + (c.component_symbols.len - frame.comp0) +
                 (c.literal_uses.len - frame.luse0) + (c.pointees.len - frame.ptee0) +
                 (c.implicit_types.count - frame.imp0);
    if own_warns != 0 || own_gvw != 0 || own_srcs != 0 || (tot_se - frame.child_se) != 0 {
        watch_chk_ref_stats[1] += 1;
        if own_warns != 0 { watch_chk_ref_stats[20] += 1; }
        else if own_gvw != 0 { watch_chk_ref_stats[21] += 1; }
        else if own_srcs != 0 { watch_chk_ref_stats[22] += 1; }
        else if c.defers.count != frame.def0 { watch_chk_ref_stats[23] += 1; }
        else if c.environments.len != frame.env0 { watch_chk_ref_stats[24] += 1; }
        else if c.outer_exits.len != frame.oex0 || c.needs.len != frame.need0 { watch_chk_ref_stats[25] += 1; }
        else if c.literal_uses.len != frame.luse0 { watch_chk_ref_stats[26] += 1; }
        else { watch_chk_ref_stats[27] += 1; }
        return;
    }
    let fn_n: const Node& = p.nodes[fn_node];
    let n_sym = fn_n.symbol as i64;
    if fn_n.kind != N_FUNCTION || n_sym < 0 || node_named_results(p, fn_node) >= 0 { watch_chk_ref_stats[2] += 1; return; }
    if (fn_n.flags & (F_GENERIC | F_EXTERN | F_DEFAULT | F_PROPERTY | F_NONLOCAL | F_THREAD | F_LOCATED | F_CAPTURE)) != 0 { watch_chk_ref_stats[2] += 1; return; }
    let is_spec_fn = node_origin(p, fn_node) >= 0;
    if scc_member && is_spec_fn { return; }
    var fn_slot: i64 = -1;
    var body_slot: i64 = -1;
    var sid: i64 = -1;
    var mod_id: i64 = -1;
    var mod_base: i64 = -1;
    var mod_end: i64 = -1;
    var spec_orig: i64 = -1;
    var spec_orig_sym: i64 = -1;
    var spec_k0: u64 = 0; var spec_k1: u64 = 0;
    var spec_binds_tmp: WatchChkBind[>..] = [];
    var spec_params_tmp: WatchChkParam[>..] = [];
    var tparam_syms: i32[>..] = [];
    var wrap_sc: i64 = -1;
    var old_slot_val: i32 = -1;
    if !is_spec_fn {
        if n_sym >= watch_chk_decls || p.symbols[n_sym].owner >= 0 { watch_chk_ref_stats[3] += 1; return; }
        fn_slot = watch_syntax_slot(p, fn_node);
        if fn_slot < 0 { return; }
        if !scc_member && fn_slot < watch_chk_fn_slots.len && watch_chk_fn_slots[fn_slot] >= 0 {
            old_slot_val = watch_chk_fn_slots[fn_slot];
            if !watch_chk_was_replaying || (old_slot_val as i64) >= watch_chk_mark_fns { return; }
        }
        let fn_tok = fn_n.token as i64;
        if fn_tok < 0 { return; }
        sid = p.tokens[fn_tok].source as i64;
        if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return; }
        mod_id = watch_source_modules[sid] as i64;
        if watch_chk_was_replaying && old_slot_val < 0 {
            if scc_member && fn_slot < watch_chk_skip_scc_slot.len && watch_chk_skip_scc_slot[fn_slot] != 0 { return; }
            if fn_slot < watch_chk_cg_slots.len && watch_chk_cg_slots[fn_slot] >= 0 {
                let prev_cg = watch_chk_cgs[watch_chk_cg_slots[fn_slot]];
                if (prev_cg.mod_id as i64) == mod_id && prev_cg.refused != 0 { return; }
            }
        }
        let wm0: const WatchModule& = watch_modules[mod_id];
        mod_base = p.sources[sid].root - wm0.root;
        mod_end = mod_base + wm0.node_count;
    } else {
        if n_sym < watch_chk_decls || n_sym >= watch_chk_spec_by_sym.len || watch_chk_spec_by_sym[n_sym] < 0 { return; }
        let sp_id = watch_chk_spec_by_sym[n_sym] as i64;
        let sp: const CheckSpecialization& = c.specializations[sp_id];
        if sp.binding_count <= 0 { return; }
        spec_orig = sp.original;
        if spec_orig < 0 || spec_orig >= p.nodes.len || p.nodes[spec_orig].kind != N_FUNCTION { return; }
        spec_orig_sym = p.nodes[spec_orig].symbol as i64;
        if spec_orig_sym < 0 || spec_orig_sym >= watch_chk_decls || p.symbols[spec_orig_sym].owner >= 0 { return; }
        let otok = p.nodes[spec_orig].token as i64;
        if otok < 0 || otok >= p.tokens.len { return; }
        sid = p.tokens[otok].source as i64;
        if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return; }
        mod_id = watch_source_modules[sid] as i64;
        wrap_sc = c.scopes[fn_n.scope].parent;
        spec_k0 = 0x50ec000000000001 ^ ((spec_orig_sym as! u64) * 11400714819323198485) ^ ((sp.binding_count as! u64) * 2654435761);
        spec_k1 = 0x50ec000000000002 ^ ((spec_orig_sym as! u64) * 14029467366897019727);
        for bi in 0..sp.binding_count {
            let b: const TypeBinding& = c.bindings[sp.binding_start + bi];
            if b.literal { watch_chk_ref_stats[4] += 1; return; }
            let s_bval = wchk_encode_type(p, b.value);
            if s_bval == -2 { watch_chk_ref_stats[5] += 1; return; }
            let tk_ok, ta, tb = wchk_type_key(p, b.value);
            if !tk_ok { watch_chk_ref_stats[5] += 1; return; }
            var pk: u8 = 0; var pord: i32 = -1;
            var at = p.nodes[spec_orig].third as i64; var idx: i32 = 0;
            while at >= 0 { if at == b.parameter { pk = 0; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
            if pord < 0 {
                at = p.nodes[spec_orig].first as i64; idx = 0;
                while at >= 0 { if at == b.parameter { pk = 1; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
            }
            if pord < 0 { return; }
            spec_binds_tmp.push(WatchChkBind { param_kind: pk, literal: 0, param_ord: pord, val_tid: s_bval });
            var tp_sym: i32 = -1;
            if wrap_sc >= 0 && p.nodes[b.parameter].token >= 0 {
                tp_sym = check_lookup_scope(p, c, p.nodes[b.parameter].token, wrap_sc, S_TYPE) as i32;
            }
            tparam_syms.push(tp_sym);
            spec_k0 = (spec_k0 ^ ta ^ (((pk as u64) << 32) | ((pord as! u64) & 0xffffffff))) * 1099511628211;
            spec_k1 = (spec_k1 ^ tb ^ (spec_k0 >> 29)) * 11400714819323198485;
        }
        var pm_c = fn_n.first as i64; var pm_o = p.nodes[spec_orig].first as i64;
        while pm_c >= 0 && pm_o >= 0 {
            if p.nodes[pm_o].right >= 0 { watch_chk_ref_stats[4] += 1; return; }
            let pn: const Node& = p.nodes[pm_c];
            let ps = pn.symbol as i64;
            let s_pt = wchk_encode_type(p, pn.type_id as i64);
            if ps < 0 || ps >= p.symbols.len || s_pt < 0 { watch_chk_ref_stats[5] += 1; return; }
            spec_params_tmp.push(WatchChkParam {
                flags: pn.flags & ~F_HAS_EXTRA, type_id: s_pt,
                sym_flags: p.symbols[ps].flags, slot: p.symbols[ps].slot as i32,
            });
            pm_c = pn.next as i64; pm_o = p.nodes[pm_o].next as i64;
        }
        if pm_c >= 0 || pm_o >= 0 { return; }
    }
    let wm: const WatchModule& = watch_modules[mod_id];
    let body_node = fn_n.right as i64;
    if body_node < 0 { return; }
    if !is_spec_fn {
        body_slot = watch_syntax_slot(p, body_node);
        if body_slot < 0 { return; }
    }
    let result_tid = p.types[fn_n.type_id].element;
    let s_result_tid = wchk_encode_type(p, result_tid);
    if s_result_tid < 0 { watch_chk_ref_stats[5] += 1; return; }
    var req_tys_tmp: i32[>..] = [];
    wchk_note_req_ty(p, req_tys_tmp, result_tid, s_result_tid, false);
    if is_spec_fn {
        var pm_r = fn_n.first as i64;
        for sp_p in spec_params_tmp {
            if pm_r >= 0 { wchk_note_req_ty(p, req_tys_tmp, p.nodes[pm_r].type_id as i64, sp_p.type_id, false); pm_r = p.nodes[pm_r].next as i64; }
        }
    }
    let fn_scope = fn_n.scope as i64;
    let fn_depth = c.scopes[fn_scope].depth;

    // 1. Walk checked body to collect all body nodes (original in mod_base..mod_end + synthetic),
    //    local scopes, and local symbols.
    var visited_k: i32[>..] = []; visited_k.resize(256, -1);
    var visited_v: i32[>..] = []; visited_v.resize(256, -1);
    var body_nodes: i32[>..] = [];
    var body_mem: u8[>..] = [];
    var synth_nodes: i32[>..] = [];
    var synth_mem: u8[>..] = [];
    var work: i32[>..] = [body_node as i32];
    var work_mem: u8[>..] = [0];
    while work.len > 0 {
        let id = work.pop() as i64;
        let is_mem_hint = work_mem.pop();
        if id < 0 { continue; }
        if (body_nodes.len + synth_nodes.len) * 2 + 8 >= visited_k.len {
            let ncap = visited_k.len * 2;
            var ok: i32[>..] = []; ok.append(visited_k);
            var ov: i32[>..] = []; ov.append(visited_v);
            visited_k.clear(); visited_k.resize(ncap, -1);
            visited_v.clear(); visited_v.resize(ncap, -1);
            for ki in 0..ok.len { if ok[ki] >= 0 { wchk_map_put(visited_k, visited_v, ok[ki] as i64, ov[ki]); } }
        }
        if wchk_map_get(visited_k[..], visited_v[..], id) != -1 { continue; }
        let nd: const Node& = p.nodes[id];
        let kind = nd.kind as i64;
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_STRUCT || kind == N_ENUM ||
           kind == N_ALIAS || kind == N_IMPORT || kind == N_NAMESPACE || kind == N_EXTERN || kind == N_DEFER {
            watch_chk_ref_stats[6] += 1; return;
        }
        let is_mem: u8 = if is_mem_hint != 0 || kind == N_MEMBER || kind == N_FIELD || kind == N_RECORD || kind == N_SELF { 1 } else { 0 };
        var ref_code: i32 = 0;
        if id >= mod_base && id < mod_end {
            ref_code = (id - mod_base) as i32;
            body_nodes.push(id as i32);
            body_mem.push(is_mem);
        } else {
            // Must be a synthetic node allocated during checking, not another module's parsed node.
            if watch_syntax_slot(p, id) >= 0 { watch_chk_ref_stats[7] += 1; return; }
            ref_code = (-2 - synth_nodes.len) as i32;
            synth_nodes.push(id as i32);
            synth_mem.push(is_mem);
        }
        wchk_map_put(visited_k, visited_v, id, ref_code);
        var ch = nd.first as i64;
        while ch >= 0 {
            var c_mem: u8 = 0;
            if kind == N_RECORD { c_mem = 1; }
            else if kind == N_PATTERN && p.nodes[ch].type_id >= 0 && (p.nodes[ch].type_id as i64) < p.types.len &&
                    p.types[p.nodes[ch].type_id].kind == TY_ENUM { c_mem = 1; }
            work.push(ch as i32); work_mem.push(c_mem);
            ch = p.nodes[ch].next as i64;
        }
        if nd.left >= 0 { work.push(nd.left); work_mem.push(0); }
        if kind == N_VARIABLE && nd.first >= 0 && nd.right >= 0 {
            var init = nd.right as i64;
            while init >= 0 { work.push(init as i32); work_mem.push(0); init = p.nodes[init].next as i64; }
        } else if nd.right >= 0 { work.push(nd.right); work_mem.push(0); }
        if nd.third >= 0 {
            if kind == N_CALL && (nd.flags & F_DISPATCH) != 0 {
                var arm = nd.third as i64;
                while arm >= 0 { work.push(arm as i32); work_mem.push(0); arm = p.nodes[arm].next as i64; }
            } else { work.push(nd.third); work_mem.push(0); }
        }
        if kind == N_CALL && nd.symbol >= 0 && (nd.symbol as i64) < p.symbols.len && (p.symbols[nd.symbol].flags & S_BUILTIN) != 0 {
            let b = p.symbols[nd.symbol].index;
            if (b == 33 || b == 34) && nd.aux >= 0 { work.push(nd.aux); work_mem.push(0); }
        }
    }

    // 2. Collect local scopes & local symbols owned by fn_node.
    var sc_k: i32[>..] = []; sc_k.resize(64, -1);
    var sc_v: i32[>..] = []; sc_v.resize(64, -1);
    var local_scs: i32[>..] = [];
    var sy_k: i32[>..] = []; sy_k.resize(64, -1);
    var sy_v: i32[>..] = []; sy_v.resize(64, -1);
    var local_syms: i32[>..] = [];
    // Map fn_node's own params -> param index 0..nparams-1.
    var param_syms: i32[>..] = [];
    var pm = fn_n.first as i64;
    while pm >= 0 {
        param_syms.push(p.nodes[pm].symbol);
        pm = p.nodes[pm].next as i64;
    }

    // Gather scopes and symbols from both original and synthetic body nodes.
    let all_cnt = body_nodes.len + synth_nodes.len;
    for ni in 0..all_cnt {
        let id = if ni < body_nodes.len { body_nodes[ni] as i64 } else { synth_nodes[ni - body_nodes.len] as i64 };
        let nd: const Node& = p.nodes[id];
        let is_orig = ni < body_nodes.len;
        let orig_parsed_sc: i32 = if is_orig {
            let rsc = watch_nodes[wm.nodes + (id - mod_base)].scope;
            if rsc < 0 { -1 } else { (p.sources[sid].token_start + ((rsc as i64) - wm.old_token)) as i32 }
        } else { -2 };
        if nd.scope >= 0 && (!is_orig || nd.scope != orig_parsed_sc) {
            if (nd.scope as i64) >= c.scopes.len {
                // Synthetic copy of a parsed node still carrying a parser namespace_token.
                if (nd.scope as i64) >= p.tokens.len { return; }
            } else if nd.scope != fn_scope && nd.scope >= watch_chk_decl_scopes {
                // Walk scope parent chain up to fn_scope to collect all intermediate scopes.
                var chain: i32[>..] = [];
                var sc = nd.scope as i64;
                while sc >= 0 && sc != fn_scope && sc >= watch_chk_decl_scopes {
                    if sc >= c.scopes.len || c.scopes[sc].function_node != fn_node { return; }
                    if wchk_map_get(sc_k[..], sc_v[..], sc) >= 0 { break; }
                    chain.push(sc as i32);
                    sc = c.scopes[sc].parent;
                }
                var ci = chain.len;
                while ci > 0 {
                    ci -= 1;
                    let s_id = chain[ci] as i64;
                    if local_scs.len * 2 + 4 >= sc_k.len {
                        let ncap = sc_k.len * 2;
                        var ok: i32[>..] = []; ok.append(sc_k);
                        var ov: i32[>..] = []; ov.append(sc_v);
                        sc_k.clear(); sc_k.resize(ncap, -1); sc_v.clear(); sc_v.resize(ncap, -1);
                        for ki in 0..ok.len { if ok[ki] >= 0 { wchk_map_put(sc_k, sc_v, ok[ki] as i64, ov[ki]); } }
                    }
                    wchk_map_put(sc_k, sc_v, s_id, local_scs.len as i32);
                    local_scs.push(s_id as i32);
                }
            }
        }
        let s_id = nd.symbol as i64;
        let is_mem_node = if is_orig { body_mem[ni] } else { synth_mem[ni - body_nodes.len] };
        if is_mem_node == 0 && s_id >= watch_chk_decls && s_id < p.symbols.len && nd.kind != N_BREAK && nd.kind != N_CONTINUE {
            let sym: const Symbol& = p.symbols[s_id];
            if sym.owner == fn_node && (sym.flags & (S_PARAMETER | S_FUNCTION | S_TYPE | S_GLOBAL)) == 0 {
                if wchk_map_get(sy_k[..], sy_v[..], s_id) < 0 {
                    if local_syms.len * 2 + 4 >= sy_k.len {
                        let ncap = sy_k.len * 2;
                        var ok: i32[>..] = []; ok.append(sy_k);
                        var ov: i32[>..] = []; ov.append(sy_v);
                        sy_k.clear(); sy_k.resize(ncap, -1); sy_v.clear(); sy_v.resize(ncap, -1);
                        for ki in 0..ok.len { if ok[ki] >= 0 { wchk_map_put(sy_k, sy_v, ok[ki] as i64, ov[ki]); } }
                    }
                    wchk_map_put(sy_k, sy_v, s_id, 0);
                    local_syms.push(s_id as i32);
                }
            }
        }
    }
    // Sort local_syms in ascending symbol ID so declaration order matches original build!
    if local_syms.len > 1 { local_syms[..].sort(); }
    let sy_cap = max(64, sy_k.len);
    sy_k.clear(); sy_k.resize(sy_cap, -1);
    sy_v.clear(); sy_v.resize(sy_cap, -1);
    for lsym, li in local_syms {
        wchk_map_put(sy_k, sy_v, lsym as i64, li as i32);
        // Ensure symbol's scope is also in local_scs if needed.
        let ssc = p.symbols[lsym].scope;
        if ssc >= 0 && ssc != fn_scope && ssc >= watch_chk_decl_scopes && wchk_map_get(sc_k[..], sc_v[..], ssc) < 0 {
            return;
        }
    }

    // 3. Process recorded callee calls (direct + specialization) and map distinct spec symbols.
    var dtok_k: i32[>..] = []; dtok_k.resize(128, -1);
    var dtok_v: i32[>..] = []; dtok_v.resize(128, -1);
    var dtoks_tmp: WatchChkDynTok[>..] = [];
    var strs_tmp: u8[>..] = [];
    var mdeps_tmp: WatchChkModDep[>..] = [];
    var seen_csyms: i32[>..] = [];
    var spec_syms: i32[>..] = [];
    var calls_tmp: WatchChkCall[>..] = [];
    var binds_tmp: WatchChkBind[>..] = [];
    let call_end = watch_chk_rec_calls.len;
    var call_prefix: i32[>..] = [];
    call_prefix.push(0);
    for ci in frame.call_start..call_end {
        let rc = watch_chk_rec_calls[ci];
        let csym = rc.sym as i64;
        if csym < 0 || csym >= p.symbols.len { return; }
        var dup = false;
        for sc in seen_csyms { if sc == rc.sym { dup = true; break; } }
        if dup { call_prefix.push(calls_tmp.len as i32); continue; }
        seen_csyms.push(rc.sym);
        let cnode = p.symbols[csym].node;
        if scc_member && csym < watch_chk_decls {
            var active_scc = false;
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { active_scc = true; break; } }
            if active_scc {
                calls_tmp.push(WatchChkCall { is_spec: WCHK_CALL_SCC_INTERNAL, spec_slot: -1, sym: csym as i32 });
                call_prefix.push(calls_tmp.len as i32);
                continue;
            }
        }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, cnode);
        let s_ret = wchk_encode_type(p, sret);
        if !sok || s_ret == -2 { watch_chk_ref_stats[8] += 1; return; }
        if csym < watch_chk_decls {
            calls_tmp.push(WatchChkCall {
                is_spec: 0, spec_slot: -1, sym: csym as i32,
                exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
            });
        } else if csym < watch_chk_op_by_sym.len && watch_chk_op_by_sym[csym] >= 0 {
            let oprec = watch_chk_op_recs[watch_chk_op_by_sym[csym]];
            let s_lf = wchk_encode_type(p, oprec.left_tid as i64);
            let s_rf = if oprec.right_tid >= 0 { wchk_encode_type(p, oprec.right_tid as i64) } else { -1 };
            let s_rt = wchk_encode_type(p, oprec.res_tid as i64);
            if s_lf < 0 || (oprec.right_tid >= 0 && s_rf < 0) || s_rt < 0 { return; }
            let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, rc.tok as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
            if !tok_ok { return; }
            wchk_add_mdep(mdeps_tmp, tsrc, tmod);
            var sslot: i32 = -1;
            for ss, si in spec_syms { if ss == (csym as i32) { sslot = si as i32; break; } }
            if sslot < 0 { sslot = spec_syms.len as i32; spec_syms.push(csym as i32); }
            calls_tmp.push(WatchChkCall {
                is_spec: 2, spec_slot: sslot, sym: oprec.op,
                bind_first: s_lf, bind_count: s_rf, op_res_tid: s_rt,
                tok_src: tsrc, tok_mod: tmod, tok_off: toff,
                exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
            });
        } else {
            if csym >= watch_chk_spec_by_sym.len || watch_chk_spec_by_sym[csym] < 0 { return; }
            let spec_id = watch_chk_spec_by_sym[csym] as i64;
            let spec: const CheckSpecialization& = c.specializations[spec_id];
            let orig = spec.original;
            if orig < 0 || orig >= p.nodes.len || p.nodes[orig].kind != N_FUNCTION { return; }
            let orig_sym = p.nodes[orig].symbol as i64;
            if orig_sym < 0 || orig_sym >= watch_chk_decls { return; }
            let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, rc.tok as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
            if !tok_ok { return; }
            wchk_add_mdep(mdeps_tmp, tsrc, tmod);
            let b_first = binds_tmp.len as i32;
            for bi in 0..spec.binding_count {
                let b: const TypeBinding& = c.bindings[spec.binding_start + bi];
                let s_bv = wchk_encode_type(p, b.value);
                if s_bv == -2 { return; }
                var pk: u8 = 0; var pord: i32 = -1;
                var at = p.nodes[orig].third as i64; var idx: i32 = 0;
                while at >= 0 { if at == b.parameter { pk = 0; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
                if pord < 0 {
                    at = p.nodes[orig].first as i64; idx = 0;
                    while at >= 0 { if at == b.parameter { pk = 1; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
                }
                if pord < 0 { return; }
                binds_tmp.push(WatchChkBind { param_kind: pk, literal: if b.literal { 1 } else { 0 }, param_ord: pord, val_tid: s_bv });
            }
            var sslot: i32 = -1;
            for ss, si in spec_syms { if ss == (csym as i32) { sslot = si as i32; break; } }
            if sslot < 0 { sslot = spec_syms.len as i32; spec_syms.push(csym as i32); }
            let sp_ent: i32 = if cnode >= 0 && cnode < watch_fn_replay_key.len && watch_fn_replay_key[cnode] >= 1000000 {
                watch_fn_replay_key[cnode] - 1000000
            } else { -1 };
            calls_tmp.push(WatchChkCall {
                is_spec: 1, spec_slot: sslot, sym: orig_sym as i32, spec_entry: sp_ent,
                bind_first: b_first, bind_count: spec.binding_count as i32,
                tok_src: tsrc, tok_mod: tmod, tok_off: toff,
                exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
            });
        }
        call_prefix.push(calls_tmp.len as i32);
    }

    // 3b. Encode global named-constant literal/nonnegative/writable touches interleaved with calls.
    var guses_tmp: WatchChkGlobUse[>..] = [];
    for gi in frame.guse_start..watch_chk_rec_guses.len {
        let gu = watch_chk_rec_guses[gi];
        let gbucket: u8 = if gu.kind == 3 { 2 } else if gu.kind == 2 { 1 } else { 0 };
        var gdup = false;
        for prev in guses_tmp {
            let pbucket: u8 = if prev.kind == 3 { 2 } else if prev.kind == 2 { 1 } else { 0 };
            if prev.sym == gu.sym && pbucket == gbucket { gdup = true; break; }
        }
        if gdup { continue; }
        let cidx = (gu.call_at as i64) - frame.call_start;
        if cidx < 0 || cidx >= call_prefix.len { return; }
        let gok, gsrc, gmod, goff = wchk_encode_tok(p, gu.tok as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
        if !gok { return; }
        wchk_add_mdep(mdeps_tmp, gsrc, gmod);
        guses_tmp.push(WatchChkGlobUse {
            sym: gu.sym, kind: gu.kind, after_call: call_prefix[cidx],
            tok_src: gsrc, tok_mod: gmod, tok_off: goff,
        });
    }

    // 4. Encode local scopes.
    var scopes_tmp: WatchChkScope[>..] = [];
    for sc32 in local_scs {
        let sc = sc32 as i64;
        let par = c.scopes[sc].parent;
        var par_enc: i32 = -1;
        if par == fn_scope { par_enc = -1; }
        else {
            let pi = wchk_map_get(sc_k[..], sc_v[..], par);
            if pi < 0 { return; }
            par_enc = pi as i32;
        }
        scopes_tmp.push(WatchChkScope { parent: par_enc, rel_depth: (c.scopes[sc].depth - fn_depth) as i32 });
    }

    // 5. Encode local symbols.
    var syms_tmp: WatchChkSym[>..] = [];
    for lsym32 in local_syms {
        let lsym = lsym32 as i64;
        let s: const Symbol& = p.symbols[lsym];
        let s_stid = wchk_encode_type(p, s.type_id);
        if s_stid == -2 { return; }
        wchk_note_req_ty(p, req_tys_tmp, s.type_id, s_stid, false);
        let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, s.name_token, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
        if !tok_ok { return; }
        wchk_add_mdep(mdeps_tmp, tsrc, tmod);
        var nref: i32 = -1;
        if s.node >= 0 {
            let nr = wchk_map_get(visited_k[..], visited_v[..], s.node);
            if nr == -1 { return; }
            nref = nr as i32;
        }
        var sc_enc: i32 = -2;
        if s.scope == fn_scope { sc_enc = -2; }
        else if s.scope >= 0 && s.scope < watch_chk_decl_scopes { sc_enc = s.scope as i32; }
        else {
            let si = wchk_map_get(sc_k[..], sc_v[..], s.scope);
            if si < 0 { return; }
            sc_enc = (-3 - si) as i32;
        }
        syms_tmp.push(WatchChkSym {
            flags: s.flags, offset: s.offset,
            type_id: s_stid, index: s.index as i32, slot: s.slot as i32, scope: sc_enc,
            node_ref: nref, tok_src: tsrc, tok_mod: tmod, tok_off: toff,
        });
    }

    // Pre-encode all body node types so any post-decl nominal instance members are registered
    // in watch_chk_decl_mem_tid before we encode N_MEMBER/N_FIELD/N_RECORD symbols.
    var node_stids: i32[>..] = [];
    for ni in 0..all_cnt {
        let id = if ni < body_nodes.len { body_nodes[ni] as i64 } else { synth_nodes[ni - body_nodes.len] as i64 };
        let nd: const Node& = p.nodes[id];
        let s_nt = wchk_encode_type(p, nd.type_id as i64);
        if s_nt == -2 { watch_chk_ref_stats[9] += 1; return; }
        wchk_note_req_ty(p, req_tys_tmp, nd.type_id as i64, s_nt, false);
        node_stids.push(s_nt);
        if nd.aux >= 0 && (nd.kind == N_UNARY || nd.kind == N_BINARY || nd.kind == N_MATCH || nd.kind == N_SELF) {
            let s_at = wchk_encode_type(p, nd.aux as i64);
            if s_at < 0 { watch_chk_ref_stats[9] += 1; return; }
            wchk_note_req_ty(p, req_tys_tmp, nd.aux as i64, s_at, false);
        }
    }

    // 6. Encode all body nodes (original mutated + synthetic) and their NodeExtras.
    var nodes_tmp: WatchChkNode[>..] = [];
    var extras_tmp: WatchChkExtra[>..] = [];
    for ni in 0..all_cnt {
        let is_synth = ni >= body_nodes.len;
        let id = if !is_synth { body_nodes[ni] as i64 } else { synth_nodes[ni - body_nodes.len] as i64 };
        let tref = if !is_synth { (id - mod_base) as i32 } else { (-2 - (ni - body_nodes.len)) as i32 };
        let nd: const Node& = p.nodes[id];
        let kind = nd.kind as i64;
        let nd_stid = node_stids[ni];
        var has_tok: u8 = 0; var tsrc: i32 = -1; var tmod: i32 = -1; var toff: i32 = 0;
        if is_synth {
            if nd.symbol >= 0 && (nd.symbol as i64) < watch_chk_op_by_sym.len && watch_chk_op_by_sym[nd.symbol] >= 0 &&
               nd.token == p.nodes[p.symbols[nd.symbol].node].token {
                has_tok = 2;
            } else {
                let tok_ok, s0, m0, o0 = wchk_encode_tok(p, nd.token as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
                if !tok_ok { return; }
                wchk_add_mdep(mdeps_tmp, s0, m0);
                has_tok = 1; tsrc = s0; tmod = m0; toff = o0;
            }
        } else {
            let cur_expected_tok = p.sources[sid].token_start + (watch_nodes[wm.nodes + (id - mod_base)].token - wm.old_token);
            if watch_nodes[wm.nodes + (id - mod_base)].token < 0 || nd.token != (cur_expected_tok as i32) {
                let tok_ok, s0, m0, o0 = wchk_encode_tok(p, nd.token as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
                if !tok_ok { return; }
                wchk_add_mdep(mdeps_tmp, s0, m0);
                has_tok = 1; tsrc = s0; tmod = m0; toff = o0;
            }
        }
        // Encode child pointers (every non-negative child must be in visited_k).
        var c_first: i32 = -1; var c_last: i32 = -1; var c_next: i32 = -1;
        var c_left: i32 = -1; var c_right: i32 = -1; var c_third: i32 = -1;
        if nd.first >= 0 { let r = wchk_map_get(visited_k[..], visited_v[..], nd.first as i64); if r == -1 { return; } c_first = r as i32; }
        if nd.last >= 0 { let r = wchk_map_get(visited_k[..], visited_v[..], nd.last as i64); if r == -1 { return; } c_last = r as i32; }
        if nd.next >= 0 {
            let r = wchk_map_get(visited_k[..], visited_v[..], nd.next as i64);
            if r == -1 { return; }
            c_next = r as i32;
        }
        if nd.left >= 0 { let r = wchk_map_get(visited_k[..], visited_v[..], nd.left as i64); if r == -1 { return; } c_left = r as i32; }
        if nd.right >= 0 { let r = wchk_map_get(visited_k[..], visited_v[..], nd.right as i64); if r == -1 { return; } c_right = r as i32; }
        if nd.third >= 0 { let r = wchk_map_get(visited_k[..], visited_v[..], nd.third as i64); if r == -1 { return; } c_third = r as i32; }

        // Encode scope (-1000000 = keep untouched parser namespace_token, -1000001 = clear stale synthetic namespace_token).
        var sc_enc: i32 = -1;
        if nd.scope >= 0 {
            let parser_ns_kind = kind != N_BLOCK && kind != N_FUNCTION && kind != N_FUNCTION_VALUE &&
                                 kind != N_LOOP && kind != N_FOR && kind != N_MATCH && kind != N_ARM &&
                                 kind != N_VARIABLE && kind != N_PARAM && kind != N_BINDING;
            let orig_parsed_sc2: i32 = if !is_synth && parser_ns_kind {
                let rsc = watch_nodes[wm.nodes + (id - mod_base)].scope;
                if rsc < 0 { -1 } else { (p.sources[sid].token_start + ((rsc as i64) - wm.old_token)) as i32 }
            } else { -2 };
            if !is_synth && parser_ns_kind && nd.scope == orig_parsed_sc2 { sc_enc = -1000000; }
            else if (nd.scope as i64) >= c.scopes.len { sc_enc = -1000001; }
            else if nd.scope == fn_scope { sc_enc = -2; }
            else if nd.scope < watch_chk_decl_scopes { sc_enc = nd.scope; }
            else {
                let si = wchk_map_get(sc_k[..], sc_v[..], nd.scope as i64);
                if si < 0 { return; }
                sc_enc = (-3 - si) as i32;
            }
        }

        // Encode symbol.
        let is_mem_node = if !is_synth { body_mem[ni] } else { synth_mem[ni - body_nodes.len] };
        var sk: u8 = WCHK_SYM_NONE; var sv: i32 = -1; var sv2: i32 = -1;
        if nd.symbol >= 0 {
            let sym_id = nd.symbol as i64;
            if kind == N_BREAK || kind == N_CONTINUE {
                let r = wchk_map_get(visited_k[..], visited_v[..], sym_id);
                if r == -1 { return; }
                sk = WCHK_SYM_BODY_NODE; sv = r as i32;
            } else if is_mem_node != 0 {
                if kind == N_RECORD && nd.type_id >= 0 && (nd.type_id as i64) < p.types.len &&
                   sym_id == p.types[nd.type_id].declaration && nd_stid >= 0 {
                    sk = WCHK_SYM_TY_DECL; sv = nd_stid;
                    wchk_note_req_ty(p, req_tys_tmp, nd.type_id as i64, nd_stid, true);
                } else {
                    let mtid, mord = wchk_dmem_get(p, sym_id);
                    if mtid >= 0 {
                        sk = WCHK_SYM_DECL_MEMBER; sv = mtid; sv2 = mord;
                        let m_cur: i64 = if (mtid as i64) < watch_chk_type_map.len && watch_chk_type_map[mtid] >= 0 { watch_chk_type_map[mtid] as i64 } else { mtid as i64 };
                        wchk_note_req_ty(p, req_tys_tmp, m_cur, mtid, true);
                    } else { watch_chk_ref_stats[10] += 1; return; }
                }
            } else if sym_id < p.symbols.len && (p.symbols[sym_id].flags & S_BUILTIN) != 0 {
                sk = WCHK_SYM_BUILTIN; sv = p.symbols[sym_id].index as i32;
            } else if is_spec_fn && sym_id == n_sym {
                sk = WCHK_SYM_SELF_FN;
            } else if sym_id < watch_chk_decls {
                sk = WCHK_SYM_TOP; sv = sym_id as i32;
            } else if sym_id < p.symbols.len {
                let s: const Symbol& = p.symbols[sym_id];
                if is_spec_fn && wrap_sc >= 0 && s.scope == wrap_sc && (s.flags & S_TYPE) != 0 {
                    var tp_idx: i32 = -1;
                    for tps, ti in tparam_syms { if tps == nd.symbol { tp_idx = ti as i32; break; } }
                    if tp_idx < 0 { return; }
                    sk = WCHK_SYM_TPARAM; sv = tp_idx;
                } else if s.owner == fn_node && (s.flags & S_PARAMETER) != 0 {
                    var p_idx: i32 = -1;
                    for ps, pi in param_syms { if ps == nd.symbol { p_idx = pi as i32; break; } }
                    if p_idx < 0 { return; }
                    sk = WCHK_SYM_PARAM; sv = p_idx;
                } else if s.owner == fn_node {
                    let li = wchk_map_get(sy_k[..], sy_v[..], sym_id);
                    if li < 0 { return; }
                    sk = WCHK_SYM_LOCAL; sv = li as i32;
                } else if (s.flags & S_FUNCTION) != 0 {
                    var ss_idx: i32 = -1;
                    for ss, si in spec_syms { if ss == nd.symbol { ss_idx = si as i32; break; } }
                    if ss_idx < 0 && sym_id < watch_chk_spec_by_sym.len && watch_chk_spec_by_sym[sym_id] >= 0 {
                        let spec_id = watch_chk_spec_by_sym[sym_id] as i64;
                        let spec: const CheckSpecialization& = c.specializations[spec_id];
                        let orig = spec.original;
                        if orig >= 0 && orig < p.nodes.len && p.nodes[orig].kind == N_FUNCTION {
                            let orig_sym = p.nodes[orig].symbol as i64;
                            let cnode = s.node;
                            let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, cnode);
                            let s_sret = wchk_encode_type(p, sret);
                            let tok_ok, tsrc2, tmod2, toff2 = wchk_encode_tok(p, nd.token as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
                            if orig_sym >= 0 && orig_sym < watch_chk_decls && sok && s_sret != -2 && tok_ok {
                                wchk_add_mdep(mdeps_tmp, tsrc2, tmod2);
                                let b_first = binds_tmp.len as i32;
                                var bok = true;
                                for bi in 0..spec.binding_count {
                                    let b: const TypeBinding& = c.bindings[spec.binding_start + bi];
                                    let s_bv2 = wchk_encode_type(p, b.value);
                                    if s_bv2 == -2 { bok = false; break; }
                                    var pk: u8 = 0; var pord: i32 = -1;
                                    var at = p.nodes[orig].third as i64; var idx: i32 = 0;
                                    while at >= 0 { if at == b.parameter { pk = 0; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
                                    if pord < 0 {
                                        at = p.nodes[orig].first as i64; idx = 0;
                                        while at >= 0 { if at == b.parameter { pk = 1; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
                                    }
                                    if pord < 0 { bok = false; break; }
                                    binds_tmp.push(WatchChkBind { param_kind: pk, literal: if b.literal { 1 } else { 0 }, param_ord: pord, val_tid: s_bv2 });
                                }
                                if bok {
                                    ss_idx = spec_syms.len as i32;
                                    spec_syms.push(nd.symbol);
                                    let sp_ent2: i32 = if cnode >= 0 && cnode < watch_fn_replay_key.len && watch_fn_replay_key[cnode] >= 1000000 {
                                        watch_fn_replay_key[cnode] - 1000000
                                    } else { -1 };
                                    calls_tmp.push(WatchChkCall {
                                        is_spec: 1, spec_slot: ss_idx, sym: orig_sym as i32, spec_entry: sp_ent2,
                                        bind_first: b_first, bind_count: spec.binding_count as i32,
                                        tok_src: tsrc2, tok_mod: tmod2, tok_off: toff2,
                                        exp_flags: sfl, exp_ret_tid: s_sret, exp_eff_h: seh, exp_rr_h: srh,
                                    });
                                } else { binds_tmp.resize(b_first as i64); }
                            }
                        }
                    }
                    if ss_idx < 0 { watch_chk_ref_stats[11] += 1; return; }
                    sk = WCHK_SYM_SPEC; sv = ss_idx;
                } else { watch_chk_ref_stats[11] += 1; return; }
            } else { watch_chk_ref_stats[11] += 1; return; }
        }

        // Encode qualified name/type_name integer token if needed (only actual T_IDENT namespace tokens, never default 0).
        var int_is_tok: u8 = 0; var isrc: i32 = -1; var imod: i32 = -1; var ioff: i32 = 0;
        if (kind == N_NAME || kind == N_TYPE_NAME) && nd.aux >= 0 && nd.integer > 0 && nd.integer < p.tokens.len &&
           p.tokens[nd.integer].kind == T_IDENT {
            let iok, s1, m1, o1 = wchk_encode_tok(p, nd.integer, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
            if !iok { return; }
            wchk_add_mdep(mdeps_tmp, s1, m1);
            int_is_tok = 1; isrc = s1; imod = m1; ioff = o1;
        }

        // Encode aux.
        var ak: u8 = WCHK_AUX_RAW; var av: i32 = nd.aux;
        if nd.aux >= 0 {
            if kind == N_UNARY || kind == N_BINARY || kind == N_MATCH || kind == N_SELF {
                let s_aux = wchk_encode_type(p, nd.aux as i64);
                if s_aux < 0 { return; }
                ak = WCHK_AUX_TYPE; av = s_aux;
            } else if kind == N_FLOAT {
                let aok, asrc, _, aoff = wchk_encode_tok(p, nd.aux as i64, dtok_k, dtok_v, dtoks_tmp, strs_tmp);
                if !aok { return; }
                if asrc == (sid as i32) { ak = WCHK_AUX_BASE_TOK; av = aoff; }
                else if asrc == -2 { ak = WCHK_AUX_DYN_TOK; av = aoff; }
                else { return; }
            } else if kind == N_CALL && nd.symbol >= 0 && (nd.symbol as i64) < p.symbols.len && (p.symbols[nd.symbol].flags & S_BUILTIN) != 0 {
                let b = p.symbols[nd.symbol].index;
                if b == 33 || b == 34 {
                    let r = wchk_map_get(visited_k[..], visited_v[..], nd.aux as i64);
                    if r == -1 { return; }
                    ak = WCHK_AUX_BODY_NODE; av = r as i32;
                }
            }
        }

        // Encode NodeExtra if present.
        if (nd.flags & F_HAS_EXTRA) != 0 {
            let ex: const NodeExtra& = node_extra_get(p, id);
            if ex.captures >= 0 || ex.named_results >= 0 || ex.expansion_binding >= 0 { watch_chk_ref_stats[12] += 1; return; }
            let s_ctid = wchk_encode_type(p, ex.coerced_type as i64);
            if s_ctid == -2 { watch_chk_ref_stats[12] += 1; return; }
            wchk_note_req_ty(p, req_tys_tmp, ex.coerced_type as i64, s_ctid, false);
            var okind: u8 = 0; var oa: i32 = -1; var ob: i32 = -1; var omod: i32 = -1;
            if ex.origin >= 0 {
                let br = wchk_map_get(visited_k[..], visited_v[..], ex.origin as i64);
                if br != -1 {
                    okind = 1; oa = br as i32;
                } else if ex.origin < p.nodes.len && p.nodes[ex.origin].token >= 0 {
                    let osid = p.tokens[p.nodes[ex.origin].token].source as i64;
                    if osid >= 0 && osid < watch_source_modules.len && watch_source_modules[osid] >= 0 {
                        let owm: const WatchModule& = watch_modules[watch_source_modules[osid]];
                        let ooff = (ex.origin as i64) - (p.sources[osid].root - owm.root);
                        if ooff >= 0 && ooff < owm.node_count {
                            okind = 2; oa = osid as i32; ob = ooff as i32; omod = watch_source_modules[osid];
                            wchk_add_mdep(mdeps_tmp, oa, omod);
                        } else { return; }
                    } else { return; }
                } else { return; }
            }
            extras_tmp.push(WatchChkExtra {
                target_ref: tref, coerced_tid: s_ctid,
                origin_kind: okind, origin_a: oa, origin_b: ob, origin_mod: omod,
                wide_aux: ex.wide_aux,
            });
        }

        nodes_tmp.push(WatchChkNode {
            target_ref: tref,
            integer: nd.integer, flags: nd.flags & ~F_HAS_EXTRA,
            kind: nd.kind, has_tok: has_tok, sym_kind: sk, aux_kind: ak, int_is_tok: int_is_tok,
            tok_src: tsrc, tok_mod: tmod, tok_off: toff,
            int_src: isrc, int_mod: imod, int_off: ioff,
            first: c_first, last: c_last, next: c_next,
            left: c_left, right: c_right, third: c_third,
            type_id: nd_stid, sym_val: sv, sym_val2: sv2,
            scope: sc_enc, aux: av,
        });
    }
    for dt in dtoks_tmp { wchk_add_mdep(mdeps_tmp, dt.src_id, dt.mod_id); }

    // 7. Encode fn_node's own effects and return_roots.
    var effs_tmp: WatchChkEff[>..] = [];
    if fn_node < c.effect_lists.len {
        var at = c.effect_lists[fn_node].first;
        while at >= 0 {
            let ef: const CheckEffect& = c.effects[at]; at = ef.next;
            let rs: const Symbol& = p.symbols[ef.root];
            if rs.owner == fn_node && (rs.flags & S_PARAMETER) == 0 { continue; }
            var renc: i32 = -1;
            if rs.owner == fn_node && (rs.flags & S_PARAMETER) != 0 {
                var p_idx: i32 = -1;
                for ps, pi in param_syms { if ps == (ef.root as i32) { p_idx = pi as i32; break; } }
                if p_idx < 0 { return; }
                renc = -2 - p_idx;
            } else if (rs.flags & S_GLOBAL) != 0 && ef.root < watch_chk_decls {
                renc = ef.root as i32;
            } else if (rs.flags & (S_GLOBAL | S_PARAMETER)) == 0 && rs.owner >= 0 && rs.owner != fn_node {
                continue;
            } else { return; }
            effs_tmp.push(WatchChkEff { root_enc: renc, kind: ef.kind as i32 });
        }
    }
    var rrs_tmp: WatchChkRR[>..] = [];
    if fn_node < c.return_root_lists.len {
        var at = c.return_root_lists[fn_node].first;
        while at >= 0 {
            let rr: const CheckReturnRoot& = c.return_roots[at]; at = rr.next;
            var renc: i32 = -1;
            if rr.root < 0 {
                // Preserve negative sentinel root directly via <= -1000000 encoding.
                renc = (-1000000 + rr.root) as i32;
            } else {
                let rs: const Symbol& = p.symbols[rr.root];
                if rs.owner == fn_node && (rs.flags & S_PARAMETER) != 0 {
                    var p_idx: i32 = -1;
                    for ps, pi in param_syms { if ps == (rr.root as i32) { p_idx = pi as i32; break; } }
                    if p_idx < 0 { return; }
                    renc = -2 - p_idx;
                } else if (rs.flags & S_GLOBAL) != 0 && rr.root < watch_chk_decls {
                    renc = rr.root as i32;
                } else if (rs.flags & (S_GLOBAL | S_PARAMETER)) == 0 && rs.owner >= 0 {
                    continue;
                } else { return; }
            }
            rrs_tmp.push(WatchChkRR { index: rr.index as i32, root_enc: renc, kind: rr.kind as i32 });
        }
    }

    // 8. Commit into persistent watch_chk_* arrays!
    let body_root_ref = wchk_map_get(visited_k[..], visited_v[..], body_node) as i32;
    let sc_first = watch_chk_scopes.len as i32; watch_chk_scopes.append(scopes_tmp);
    let sy_first = watch_chk_syms.len as i32; watch_chk_syms.append(syms_tmp);
    let nd_first = watch_chk_nodes.len as i32; watch_chk_nodes.append(nodes_tmp);
    let ex_first = watch_chk_extras.len as i32; watch_chk_extras.append(extras_tmp);
    let bn_base = watch_chk_binds.len as i32; watch_chk_binds.append(binds_tmp);
    let cl_first = watch_chk_calls.len as i32;
    for cl in calls_tmp {
        var copy = cl;
        if copy.is_spec == 1 { copy.bind_first += bn_base; }
        watch_chk_calls.push(copy);
    }
    let ef_first = watch_chk_effs.len as i32; watch_chk_effs.append(effs_tmp);
    let rr_first = watch_chk_rrs.len as i32; watch_chk_rrs.append(rrs_tmp);
    let str_base = watch_chk_str_pool.len as i32;
    watch_chk_str_pool.append(strs_tmp);
    let dtok_first = watch_chk_dtoks.len as i32;
    for dt in dtoks_tmp {
        var copy = dt;
        if copy.str_start >= 0 { copy.str_start += str_base; }
        watch_chk_dtoks.push(copy);
    }
    let mdep_first = watch_chk_mod_deps.len as i32; watch_chk_mod_deps.append(mdeps_tmp);
    let guse_first = watch_chk_guses.len as i32; watch_chk_guses.append(guses_tmp);
    let rty_first = watch_chk_req_tys.len as i32; watch_chk_req_tys.append(req_tys_tmp);

    if !is_spec_fn {
        let fn_entry = watch_chk_fns.len as i32;
        if !scc_member {
            if watch_chk_fn_slots.len <= fn_slot { watch_chk_fn_slots.resize(fn_slot + 1, -1); }
            if watch_chk_was_replaying { watch_chk_added_fn_slots.push(WatchChkFnSlotUndo { slot: fn_slot, prev: old_slot_val }); }
            watch_chk_fn_slots[fn_slot] = fn_entry;
        }
        watch_chk_fns.push(WatchChkFn {
            fn_slot: fn_slot, body_slot: body_slot, mod_id: mod_id as i32, src_id: sid as i32,
            body_root_ref: body_root_ref, fn_flags: fn_n.flags & (F_DIVERGES | F_RETURNS | F_RETURN_MOVE),
            result_tid: s_result_tid,
            scope_first: sc_first, scope_count: scopes_tmp.len as i32,
            sym_first: sy_first, sym_count: syms_tmp.len as i32,
            node_first: nd_first, node_count: nodes_tmp.len as i32, synth_count: synth_nodes.len as i32,
            extra_first: ex_first, extra_count: extras_tmp.len as i32,
            call_first: cl_first, call_count: calls_tmp.len as i32, spec_count: spec_syms.len as i32,
            eff_first: ef_first, eff_count: effs_tmp.len as i32,
            rr_first: rr_first, rr_count: rrs_tmp.len as i32,
            dtok_first: dtok_first, dtok_count: dtoks_tmp.len as i32,
            exp_nodes: own_exp as i32,
            mdep_first: mdep_first, mdep_count: mdeps_tmp.len as i32,
            guse_first: guse_first, guse_count: guses_tmp.len as i32,
            req_ty_first: rty_first, req_ty_count: req_tys_tmp.len as i32,
        });
        wchk_set_replay_key(fn_node, fn_entry);
        wchk_set_fn_syms(fn_node, -2, local_syms.len as i32);
        for lsym, li in local_syms {
            if watch_fn_local_sym_ord.len <= (lsym as i64) { watch_fn_local_sym_ord.resize((lsym as i64) + 1, -1); }
            watch_fn_local_sym_ord[lsym] = li as i32;
        }
        watch_chk_last_recorded_fn = fn_entry;
    } else {
        let sb_first = watch_chk_binds.len as i32; watch_chk_binds.append(spec_binds_tmp);
        let pr_first = watch_chk_params.len as i32; watch_chk_params.append(spec_params_tmp);
        let sp_entry = watch_chk_specs.len as i32;
        watch_chk_specs.push(WatchChkSpec {
            k0: spec_k0, k1: spec_k1,
            orig_sym: spec_orig_sym as i32, src_id: sid as i32, mod_id: mod_id as i32,
            bind_first: sb_first, bind_count: spec_binds_tmp.len as i32,
            param_first: pr_first, param_count: spec_params_tmp.len as i32,
            body_root_ref: body_root_ref, fn_flags: fn_n.flags & (F_DIVERGES | F_RETURNS | F_RETURN_MOVE),
            result_tid: s_result_tid,
            scope_first: sc_first, scope_count: scopes_tmp.len as i32,
            sym_first: sy_first, sym_count: syms_tmp.len as i32,
            node_first: nd_first, node_count: nodes_tmp.len as i32, synth_count: synth_nodes.len as i32,
            extra_first: ex_first, extra_count: extras_tmp.len as i32,
            call_first: cl_first, call_count: calls_tmp.len as i32, spec_count: spec_syms.len as i32,
            eff_first: ef_first, eff_count: effs_tmp.len as i32,
            rr_first: rr_first, rr_count: rrs_tmp.len as i32,
            dtok_first: dtok_first, dtok_count: dtoks_tmp.len as i32,
            exp_nodes: own_exp as i32,
            mdep_first: mdep_first, mdep_count: mdeps_tmp.len as i32,
            guse_first: guse_first, guse_count: guses_tmp.len as i32,
            req_ty_first: rty_first, req_ty_count: req_tys_tmp.len as i32,
        });
        wchk_spec_ht_upsert(spec_k0, spec_k1, spec_orig_sym as i32, spec_binds_tmp[..], sp_entry);
        wchk_set_replay_key(fn_node, 1000000 + sp_entry);
        wchk_set_fn_syms(fn_node, -2, local_syms.len as i32);
        for lsym, li in local_syms {
            if watch_fn_local_sym_ord.len <= (lsym as i64) { watch_fn_local_sym_ord.resize((lsym as i64) + 1, -1); }
            watch_fn_local_sym_ord[lsym] = li as i32;
        }
    }
}

inline fn wchk_decode_tok(p: Program&, src: i32, off: i32, dtok_base: i64) -> i64 {
    if src == -2 { return dtok_base + (off as i64); }
    if src >= 0 { return p.sources[src].token_start + (off as i64); }
    return -1;
}

inline fn wchk_decode_node(ref_code: i32, mod_base: i64, synth_base: i64) -> i32 {
    if ref_code == -1 { return -1; }
    if ref_code >= 0 { return (mod_base + (ref_code as i64)) as i32; }
    return (synth_base + ((-ref_code - 2) as i64)) as i32;
}
inline fn wchk_decode_scope(sc_enc: i32, fn_scope: i64, scope_base: i64) -> i32 {
    if sc_enc == -1 { return -1; }
    if sc_enc == -2 { return fn_scope as i32; }
    if sc_enc >= 0 { return sc_enc; }
    return (scope_base + ((-sc_enc - 3) as i64)) as i32;
}

fn wchk_replay_guses_step(p: Program&, c: Checker&, g_end: i32, g_pos: i32&, after_call: i32, dtok_base: i64) -> bool {
    while g_pos < g_end && watch_chk_guses[g_pos].after_call == after_call {
        let gu = watch_chk_guses[g_pos];
        g_pos += 1;
        let vi = check_variable_index(c, gu.sym as i64);
        if vi < 0 { return false; }
        let tok = wchk_decode_tok(p, gu.tok_src, gu.tok_off, dtok_base);
        if gu.kind == 3 {
            if c.variables[vi].nonnegative_use >= 0 || c.variables[vi].literal_use >= 0 { return false; }
            if c.variables[vi].writable_use < 0 {
                watch_chk_guse_undo_vi.push(vi as i32);
                watch_chk_guse_undo_lit.push(c.variables[vi].literal_use);
                watch_chk_guse_undo_nn.push(c.variables[vi].nonnegative_use);
                watch_chk_guse_undo_wr.push(c.variables[vi].writable_use);
                c.variables[vi].writable_use = tok;
            }
        } else {
            if c.variables[vi].writable_use >= 0 { return false; }
            if gu.kind == 2 {
                if c.variables[vi].nonnegative_use < 0 {
                    watch_chk_guse_undo_vi.push(vi as i32);
                    watch_chk_guse_undo_lit.push(c.variables[vi].literal_use);
                    watch_chk_guse_undo_nn.push(c.variables[vi].nonnegative_use);
                    watch_chk_guse_undo_wr.push(c.variables[vi].writable_use);
                    c.variables[vi].nonnegative_use = tok;
                }
            } else {
                if c.variables[vi].literal_use < 0 {
                    watch_chk_guse_undo_vi.push(vi as i32);
                    watch_chk_guse_undo_lit.push(c.variables[vi].literal_use);
                    watch_chk_guse_undo_nn.push(c.variables[vi].nonnegative_use);
                    watch_chk_guse_undo_wr.push(c.variables[vi].writable_use);
                    c.variables[vi].literal_use = tok;
                }
            }
        }
    }
    return true;
}

fn wchk_undo_guses(c: Checker&, undo_base: i64) {
    var i = watch_chk_guse_undo_vi.len;
    while i > undo_base {
        i -= 1;
        let vi = watch_chk_guse_undo_vi[i] as i64;
        c.variables[vi].literal_use = watch_chk_guse_undo_lit[i];
        c.variables[vi].nonnegative_use = watch_chk_guse_undo_nn[i];
        c.variables[vi].writable_use = watch_chk_guse_undo_wr[i];
    }
    watch_chk_guse_undo_vi.resize(undo_base);
    watch_chk_guse_undo_lit.resize(undo_base);
    watch_chk_guse_undo_nn.resize(undo_base);
    watch_chk_guse_undo_wr.resize(undo_base);
}

inline fn wchk_commit_guses(undo_base: i64) {
    watch_chk_guse_undo_vi.resize(undo_base);
    watch_chk_guse_undo_lit.resize(undo_base);
    watch_chk_guse_undo_nn.resize(undo_base);
    watch_chk_guse_undo_wr.resize(undo_base);
}

struct WatchChkChildMark {
    active: bool = false,
    call_len: i64 = 0, guse_len: i64 = 0,
    warn0: i64 = 0, gvw0: i64 = 0, src0: i64 = 0, exp0: i64 = 0, se0: i64 = 0,
}

inline fn wchk_cur_se(c: Checker&) -> i64 {
    return c.defers.count + c.environments.len + c.outer_exits.len + c.needs.len +
           c.render_hooks.len + c.format_symbols.len + c.component_symbols.len +
           c.literal_uses.len + c.pointees.len + c.implicit_types.count;
}

inline fn wchk_child_mark_begin(p: Program&, c: Checker&) -> WatchChkChildMark {
    if !watch_chk_rec_active || watch_chk_rec_frames.len == 0 { return WatchChkChildMark {}; }
    return WatchChkChildMark {
        active: true,
        call_len: watch_chk_rec_calls.len, guse_len: watch_chk_rec_guses.len,
        warn0: p.warnings.len, gvw0: watch_chk_glob_var_writes, src0: p.sources.len,
        exp0: c.expansion_nodes, se0: wchk_cur_se(c),
    };
}

inline fn wchk_child_mark_end(p: Program&, c: Checker&, m: WatchChkChildMark) {
    if !m.active { return; }
    watch_chk_rec_calls.resize(m.call_len);
    watch_chk_rec_guses.resize(m.guse_len);
    if watch_chk_rec_frames.len > 0 {
        let par: WatchChkRecFrame& = watch_chk_rec_frames[watch_chk_rec_frames.len - 1];
        par.child_warns += p.warnings.len - m.warn0;
        par.child_gvw += watch_chk_glob_var_writes - m.gvw0;
        par.child_srcs += p.sources.len - m.src0;
        par.child_exp += c.expansion_nodes - m.exp0;
        par.child_se += wchk_cur_se(c) - m.se0;
    }
}

fn wchk_install_fn_body(p: Program&, c: Checker&, fn_node: i64, entry_idx: i64, dtok_base: i64, spec_base: i64) {
    let entry = watch_chk_fns[entry_idx];
    let fn_n: const Node& = p.nodes[fn_node];
    let sid = entry.src_id as i64;
    let res_tid = wchk_mapped_type(entry.result_tid);
    let fn_sym_b = fn_n.symbol as i64;
    if fn_sym_b >= 0 && fn_sym_b < c.batch_index.len && c.batch_index[fn_sym_b] >= 0 {
        check_body_discard(p, c, c.batch_index[fn_sym_b] as i64, true);
    }
    check_function_syntax(p, c, fn_node);
    let wm: const WatchModule& = watch_modules[entry.mod_id];
    let mod_base = p.sources[sid].root - wm.root;
    let fn_scope = fn_n.scope as i64;
    let fn_depth = c.scopes[fn_scope].depth;
    let fn_frame_root = c.scopes[fn_scope].frame_root;
    let scope_base = c.scopes.len;
    for si in entry.scope_first..entry.scope_first + entry.scope_count {
        let sc = watch_chk_scopes[si];
        let par = if sc.parent < 0 { fn_scope } else { scope_base + (sc.parent as i64) };
        c.scopes.push(CheckScope { parent: par, function_node: fn_node, depth: fn_depth + (sc.rel_depth as i64), frame_root: fn_frame_root });
    }
    let synth_base = p.nodes.len;
    for _ in 0..(entry.synth_count as i64) { p.nodes.push(Node {}); }

    var param_syms: i32[>..] = [];
    var pm = fn_n.first as i64;
    while pm >= 0 { param_syms.push(p.nodes[pm].symbol); pm = p.nodes[pm].next as i64; }

    let sym_base = p.symbols.len;
    for si in entry.sym_first..entry.sym_first + entry.sym_count {
        let sy = watch_chk_syms[si];
        let stid = wchk_mapped_type(sy.type_id);
        let tok = wchk_decode_tok(p, sy.tok_src, sy.tok_off, dtok_base);
        let snode = wchk_decode_node(sy.node_ref, mod_base, synth_base) as i64;
        let ssc = wchk_decode_scope(sy.scope, fn_scope, scope_base) as i64;
        p.symbols.push(Symbol {
            name_token: tok, type_id: stid, node: snode, scope: ssc,
            slot: sy.slot as i64, flags: sy.flags, owner: fn_node,
            offset: sy.offset, index: sy.index as i64,
        });
    }

    for ni in entry.node_first..entry.node_first + entry.node_count {
        let wn = watch_chk_nodes[ni];
        let dst_id = wchk_decode_node(wn.target_ref, mod_base, synth_base) as i64;
        var dst_tok: i32 = if wn.has_tok == 1 {
            wchk_decode_tok(p, wn.tok_src, wn.tok_off, dtok_base) as i32
        } else { p.nodes[dst_id].token };
        let dst_tid = if wn.type_id >= 0 { wchk_mapped_type(wn.type_id) as i32 } else { -1 };
        var dst_sym: i32 = -1;
        if wn.sym_kind == WCHK_SYM_TOP { dst_sym = wn.sym_val; }
        else if wn.sym_kind == WCHK_SYM_PARAM { dst_sym = param_syms[wn.sym_val]; }
        else if wn.sym_kind == WCHK_SYM_LOCAL { dst_sym = (sym_base + (wn.sym_val as i64)) as i32; }
        else if wn.sym_kind == WCHK_SYM_SPEC { dst_sym = watch_chk_spec_stack[spec_base + (wn.sym_val as i64)]; }
        else if wn.sym_kind == WCHK_SYM_BODY_NODE { dst_sym = wchk_decode_node(wn.sym_val, mod_base, synth_base); }
        else if wn.sym_kind == WCHK_SYM_DECL_MEMBER { dst_sym = watch_chk_decl_mem_nodes[watch_chk_decl_ty_mstart[wn.sym_val] + wn.sym_val2]; }
        else if wn.sym_kind == WCHK_SYM_BUILTIN {
            let b_res: i64 = if dst_tid >= 0 { dst_tid as i64 } else { TYPE_VOID };
            dst_sym = check_builtin_symbol(p, dst_tok as i64, wn.sym_val as i64, b_res) as i32;
        } else if wn.sym_kind == WCHK_SYM_TY_DECL {
            let dty = wchk_mapped_type(wn.sym_val);
            dst_sym = p.types[dty].declaration as i32;
        }
        if wn.has_tok == 2 && dst_sym >= 0 { dst_tok = p.nodes[p.symbols[dst_sym].node].token; }
        var dst_aux: i32 = wn.aux;
        if wn.aux_kind == WCHK_AUX_TYPE { dst_aux = wchk_mapped_type(wn.aux) as i32; }
        else if wn.aux_kind == WCHK_AUX_BODY_NODE { dst_aux = wchk_decode_node(wn.aux, mod_base, synth_base); }
        else if wn.aux_kind == WCHK_AUX_BASE_TOK { dst_aux = (p.sources[sid].token_start + (wn.aux as i64)) as i32; }
        else if wn.aux_kind == WCHK_AUX_DYN_TOK { dst_aux = (dtok_base + (wn.aux as i64)) as i32; }
        else if wn.aux_kind == 3 { dst_aux = p.nodes[dst_id].aux; }
        let dst_int: i64 = if wn.int_is_tok != 0 { wchk_decode_tok(p, wn.int_src, wn.int_off, dtok_base) } else { wn.integer };
        let dst_sc: i32 = if wn.scope == -1000000 { p.nodes[dst_id].scope }
                          else if wn.scope == -1000001 { -1 }
                          else { wchk_decode_scope(wn.scope, fn_scope, scope_base) };
        p.nodes[dst_id] = Node {
            integer: dst_int, flags: wn.flags, kind: wn.kind, token: dst_tok,
            first: wchk_decode_node(wn.first, mod_base, synth_base),
            last: wchk_decode_node(wn.last, mod_base, synth_base),
            next: wchk_decode_node(wn.next, mod_base, synth_base),
            left: wchk_decode_node(wn.left, mod_base, synth_base),
            right: wchk_decode_node(wn.right, mod_base, synth_base),
            third: wchk_decode_node(wn.third, mod_base, synth_base),
            type_id: dst_tid, symbol: dst_sym,
            scope: dst_sc,
            aux: dst_aux,
        };
    }
    for ei in entry.extra_first..entry.extra_first + entry.extra_count {
        let ex = watch_chk_extras[ei];
        let dst_id = wchk_decode_node(ex.target_ref, mod_base, synth_base) as i64;
        var orig: i32 = -1;
        if ex.origin_kind == 1 { orig = wchk_decode_node(ex.origin_a, mod_base, synth_base); }
        else if ex.origin_kind == 2 {
            let owm: const WatchModule& = watch_modules[ex.origin_mod];
            orig = (p.sources[ex.origin_a].root - owm.root + (ex.origin_b as i64)) as i32;
        }
        let ctid = if ex.coerced_tid >= 0 { wchk_mapped_type(ex.coerced_tid) as i32 } else { -1 };
        node_extra_put(p, dst_id, NodeExtra { node: dst_id as i32, origin: orig, coerced_type: ctid, wide_aux: ex.wide_aux });
        p.nodes[dst_id].flags |= F_HAS_EXTRA;
    }

    p.nodes[fn_node].right = wchk_decode_node(entry.body_root_ref, mod_base, synth_base);
    p.nodes[fn_node].flags |= entry.fn_flags | F_CHECKED | F_REACHABLE;
    let n_ty = p.nodes[fn_node].type_id as i64;
    if p.types[n_ty].element != res_tid { p.types[n_ty].element = res_tid; type_reindex(p, n_ty); }

    let saved_fn = c.function_node;
    c.function_node = fn_node;
    for efi in entry.eff_first..entry.eff_first + entry.eff_count {
        let ef = watch_chk_effs[efi];
        let root_sym = if ef.root_enc >= 0 { ef.root_enc as i64 } else { param_syms[-ef.root_enc - 2] as i64 };
        check_note_effect(p, c, root_sym, ef.kind as i64);
    }
    for rri in entry.rr_first..entry.rr_first + entry.rr_count {
        let rr = watch_chk_rrs[rri];
        var root_sym: i64 = -1;
        if rr.root_enc >= 0 { root_sym = rr.root_enc as i64; }
        else if rr.root_enc <= -1000000 { root_sym = (rr.root_enc + 1000000) as i64; }
        else { root_sym = param_syms[-rr.root_enc - 2] as i64; }
        check_push_return_root(c, CheckReturnRoot { function_node: fn_node, index: rr.index as i64, root: root_sym, kind: rr.kind as i64 });
    }
    c.expansion_nodes += entry.exp_nodes as i64;
    c.function_node = saved_fn;
    wchk_set_replay_key(fn_node, entry_idx as i32);
    wchk_set_fn_syms(fn_node, sym_base as i32, entry.sym_count);
    watch_reused_bodies += 1;
    watch_reused_chk_bodies += 1;
}

fn wchk_scc_commit(p: Program&, c: Checker&, root_node: i64, wf: const WatchChkRecFrame&, repeat: bool) {
    let pend0 = wf.scc_pend0;
    if repeat || wf.scc_bad || !watch_chk_rec_active {
        watch_chk_ref_stats[13] += (watch_chk_scc_pend_fns.len - pend0) + 1;
        for pi in pend0..watch_chk_scc_pend_fns.len {
            let ms = watch_chk_fns[watch_chk_scc_pend_fns[pi]].fn_slot;
            if ms >= 0 && ms < watch_chk_cg_slots.len && watch_chk_cg_slots[ms] >= 0 {
                watch_chk_cgs[watch_chk_cg_slots[ms]].refused = 1;
            }
        }
        watch_chk_scc_pend_fns.resize(pend0);
        watch_chk_scc_pend_syms.resize(pend0);
        watch_chk_scc_pend_low.resize(pend0);
        return;
    }
    let root_slot_pre = watch_syntax_slot(p, root_node);
    if watch_chk_was_replaying && root_slot_pre >= 0 && root_slot_pre < watch_chk_scc_root_slots.len && watch_chk_scc_root_slots[root_slot_pre] >= 0 {
        let old_scc = watch_chk_sccs[watch_chk_scc_root_slots[root_slot_pre]];
        var all_same = true;
        for k in 0..(old_scc.mem_count as i64) {
            let oe = watch_chk_fns[watch_chk_scc_members[(old_scc.mem_first as i64) + k]];
            if oe.src_id < 0 || (oe.src_id as i64) >= watch_source_modules.len || watch_source_modules[oe.src_id] != oe.mod_id {
                all_same = false; break;
            }
        }
        if all_same {
            watch_chk_scc_pend_fns.resize(pend0);
            watch_chk_scc_pend_syms.resize(pend0);
            watch_chk_scc_pend_low.resize(pend0);
            return;
        }
    }
    watch_chk_record_fn(p, c, root_node, wf, true);
    let root_entry = watch_chk_last_recorded_fn;
    if root_entry < 0 || watch_chk_scc_pend_fns.len <= pend0 {
        watch_chk_ref_stats[14] += (watch_chk_scc_pend_fns.len - pend0) + 1;
        watch_chk_scc_pend_fns.resize(pend0);
        watch_chk_scc_pend_syms.resize(pend0);
        watch_chk_scc_pend_low.resize(pend0);
        return;
    }
    let root_sym = p.nodes[root_node].symbol;
    let root_slot = watch_chk_fns[root_entry].fn_slot;
    var mem_fns: i32[>..] = [root_entry];
    var mem_syms: i32[>..] = [root_sym];
    for i in pend0..watch_chk_scc_pend_fns.len {
        mem_fns.push(watch_chk_scc_pend_fns[i]);
        mem_syms.push(watch_chk_scc_pend_syms[i]);
    }
    watch_chk_scc_pend_fns.resize(pend0);
    watch_chk_scc_pend_syms.resize(pend0);
    watch_chk_scc_pend_low.resize(pend0);

    var has_eff_or_rr: u8 = 0;
    for mi in 0..mem_fns.len {
        let e: const WatchChkFn& = watch_chk_fns[mem_fns[mi]];
        if e.eff_count > 0 || e.rr_count > 0 { has_eff_or_rr = 1; }
        for ci in e.call_first..e.call_first + e.call_count {
            let cl = watch_chk_calls[ci];
            if cl.is_spec == WCHK_CALL_SCC_INTERNAL {
                var in_scc = false;
                for ms in mem_syms { if ms == cl.sym { in_scc = true; break; } }
                if !in_scc { return; }
            } else if cl.is_spec == 0 {
                var in_scc = false;
                for ms in mem_syms { if ms == cl.sym { in_scc = true; break; } }
                if in_scc {
                    watch_chk_calls[ci].is_spec = WCHK_CALL_SCC_INTERNAL;
                }
            }
        }
    }
    let mem_first = watch_chk_scc_members.len as i32;
    watch_chk_scc_members.append(mem_fns);
    watch_chk_scc_mem_syms.append(mem_syms);
    let scc_id = watch_chk_sccs.len as i32;
    watch_chk_sccs.push(WatchChkScc {
        root_slot: root_slot,
        mem_first: mem_first, mem_count: mem_fns.len as i32,
        has_eff_or_rr: has_eff_or_rr,
    });
    if watch_chk_scc_root_slots.len <= root_slot { watch_chk_scc_root_slots.resize(root_slot + 1, -1); }
    if watch_chk_was_replaying {
        watch_chk_added_scc_slots.push(WatchChkFnSlotUndo { slot: root_slot, prev: watch_chk_scc_root_slots[root_slot] });
    }
    watch_chk_scc_root_slots[root_slot] = scc_id;
    watch_chk_ref_stats[17] += mem_fns.len;
}

fn wchk_record_cg(p: Program&, c: Checker&, fn_node: i64, frame: const WatchChkRecFrame&, refused: u8 = 0) {
    if !watch_chk_rec_active || p.diagnostics.len != frame.diag0 || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body { return; }
    let fn_n: const Node& = p.nodes[fn_node];
    let n_sym = fn_n.symbol as i64;
    if fn_n.kind != N_FUNCTION || node_origin(p, fn_node) >= 0 || n_sym < 0 || n_sym >= watch_chk_decls || p.symbols[n_sym].owner >= 0 { return; }
    let fn_slot = watch_syntax_slot(p, fn_node);
    if fn_slot < 0 || fn_n.token < 0 { return; }
    let sid = p.tokens[fn_n.token].source as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return; }
    let mod_id = watch_source_modules[sid];
    if watch_chk_was_replaying && fn_slot < watch_chk_cg_slots.len && watch_chk_cg_slots[fn_slot] >= 0 &&
       watch_chk_cgs[watch_chk_cg_slots[fn_slot]].mod_id == mod_id {
        if refused != 0 { watch_chk_cgs[watch_chk_cg_slots[fn_slot]].refused = 1; }
        return;
    }
    var edges: i32[>..] = [];
    var closed: u8 = 1;
    for ci in frame.call_start..watch_chk_rec_calls.len {
        let cs = watch_chk_rec_calls[ci].sym as i64;
        if cs < 0 || cs >= p.symbols.len { closed = 0; break; }
        if cs < watch_chk_decls {
            var dup = false;
            for e in edges { if e == (cs as i32) { dup = true; break; } }
            if !dup { edges.push(cs as i32); }
        } else if cs < watch_chk_op_by_sym.len && watch_chk_op_by_sym[cs] >= 0 {
            // Compiler-synthesized op fn never calls user code.
        } else if cs < watch_chk_spec_by_sym.len && watch_chk_spec_by_sym[cs] >= 0 {
            let sp_node = p.symbols[cs].node;
            if sp_node >= 0 && sp_node < watch_fn_replay_key.len && watch_fn_replay_key[sp_node] >= 1000000 {
                // Encode recorded spec entry as negative (-1000 - sp_entry).
                let enc = (-1000 - (watch_fn_replay_key[sp_node] - 1000000)) as i32;
                var dup = false;
                for e in edges { if e == enc { dup = true; break; } }
                if !dup { edges.push(enc); }
            } else {
                let orig = c.specializations[watch_chk_spec_by_sym[cs]].original;
                if orig < 0 || !library_node(p, orig) { closed = 0; break; }
            }
        } else {
            closed = 0; break;
        }
    }
    let ef = watch_chk_cg_edges.len as i32;
    watch_chk_cg_edges.append(edges);
    let cg_id = watch_chk_cgs.len as i32;
    watch_chk_cgs.push(WatchChkCg { fn_slot: fn_slot, src_id: sid as i32, mod_id: mod_id, edge_first: ef, edge_count: edges.len as i32, closed: closed, refused: refused });
    if watch_chk_cg_slots.len <= fn_slot { watch_chk_cg_slots.resize(fn_slot + 1, -1); }
    if watch_chk_was_replaying {
        watch_chk_added_cg_slots.push(WatchChkFnSlotUndo { slot: fn_slot, prev: watch_chk_cg_slots[fn_slot] });
    }
    watch_chk_cg_slots[fn_slot] = cg_id;
}

recursive fn wchk_cg_is_clean(p: Program&, cg_id: i64) -> bool {
    if cg_id < 0 || cg_id >= watch_chk_cgs.len { return false; }
    if watch_chk_cg_clean.len <= cg_id { watch_chk_cg_clean.resize(watch_chk_cgs.len, 0); }
    let st = watch_chk_cg_clean[cg_id];
    if st == 1 || st == 3 { return true; }
    if st == 2 { return false; }
    watch_chk_cg_clean[cg_id] = 3;
    let cg = watch_chk_cgs[cg_id];
    var ok = cg.closed != 0 && cg.mod_id >= 0 && cg.src_id >= 0 && cg.src_id < watch_source_modules.len && watch_source_modules[cg.src_id] == cg.mod_id;
    if ok {
        for ei in cg.edge_first..cg.edge_first + cg.edge_count {
            let ev = watch_chk_cg_edges[ei];
            if ev <= -1000 {
                if !wchk_spec_is_clean(p, (-ev - 1000) as i64) { ok = false; break; }
            } else {
                let cnode = p.symbols[ev].node;
                if cnode < 0 { ok = false; break; }
                if (p.nodes[cnode].flags & F_CHECKED) != 0 || p.nodes[cnode].right < 0 { continue; }
                let cslot = watch_syntax_slot(p, cnode);
                if cslot < 0 { ok = false; break; }
                if cslot < watch_chk_fn_slots.len && watch_chk_fn_slots[cslot] >= 0 {
                    let ce = watch_chk_fn_slots[cslot] as i64;
                    if watch_syntax_slot(p, p.nodes[cnode].right as i64) != watch_chk_fns[ce].body_slot || !wchk_fn_is_clean(p, ce) { ok = false; break; }
                } else if cslot < watch_chk_scc_root_slots.len && watch_chk_scc_root_slots[cslot] >= 0 {
                    if !wchk_scc_is_clean(p, watch_chk_scc_root_slots[cslot] as i64) { ok = false; break; }
                } else if cslot < watch_chk_cg_slots.len && watch_chk_cg_slots[cslot] >= 0 {
                    if !wchk_cg_is_clean(p, watch_chk_cg_slots[cslot] as i64) { ok = false; break; }
                } else { ok = false; break; }
            }
        }
    }
    watch_chk_cg_clean[cg_id] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_calls_are_clean(p: Program&, call_first: i32, call_count: i32, self_fn_entry: i64) -> bool {
    for ci in call_first..call_first + call_count {
        let cl = watch_chk_calls[ci];
        if cl.is_spec == 0 {
            let cnode = p.symbols[cl.sym].node;
            if cnode < 0 { return false; }
            if (p.nodes[cnode].flags & F_CHECKED) != 0 || p.nodes[cnode].right < 0 { continue; }
            let cslot = watch_syntax_slot(p, cnode);
            if cslot < 0 { return false; }
            if cslot < watch_chk_fn_slots.len && watch_chk_fn_slots[cslot] >= 0 {
                let ce = watch_chk_fn_slots[cslot] as i64;
                if ce == self_fn_entry { continue; }
                if watch_syntax_slot(p, p.nodes[cnode].right as i64) != watch_chk_fns[ce].body_slot || !wchk_fn_is_clean(p, ce) {
                    return false;
                }
            } else if cslot < watch_chk_scc_root_slots.len && watch_chk_scc_root_slots[cslot] >= 0 {
                if !wchk_scc_is_clean(p, watch_chk_scc_root_slots[cslot] as i64) { return false; }
            } else if cslot < watch_chk_cg_slots.len && watch_chk_cg_slots[cslot] >= 0 {
                if !wchk_cg_is_clean(p, watch_chk_cg_slots[cslot] as i64) { return false; }
            } else {
                return false;
            }
        } else if cl.is_spec == 1 {
            if cl.spec_entry >= 0 {
                if !wchk_spec_is_clean(p, cl.spec_entry as i64) { return false; }
            } else {
                let orig = p.symbols[cl.sym].node;
                if orig < 0 || !library_node(p, orig) { return false; }
            }
        }
    }
    return true;
}

recursive fn wchk_fn_is_clean(p: Program&, entry_idx: i64) -> bool {
    if entry_idx < 0 || entry_idx >= watch_chk_fns.len { return false; }
    if watch_chk_fn_clean.len <= entry_idx { watch_chk_fn_clean.resize(watch_chk_fns.len, 0); }
    let st = watch_chk_fn_clean[entry_idx];
    if st == 1 { return true; }
    if st == 2 { return false; }
    if st == 3 { return true; }
    watch_chk_fn_clean[entry_idx] = 3;
    let e = watch_chk_fns[entry_idx];
    var ok = true;
    let sid = e.src_id as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != e.mod_id { ok = false; }
    if ok {
        for mdi in e.mdep_first..e.mdep_first + e.mdep_count {
            let md = watch_chk_mod_deps[mdi];
            if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { ok = false; break; }
        }
    }
    if ok { ok = wchk_calls_are_clean(p, e.call_first, e.call_count, entry_idx); }
    watch_chk_fn_clean[entry_idx] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_spec_is_clean(p: Program&, sp_idx: i64) -> bool {
    if sp_idx < 0 || sp_idx >= watch_chk_specs.len { return false; }
    if watch_chk_spec_clean.len <= sp_idx { watch_chk_spec_clean.resize(watch_chk_specs.len, 0); }
    let st = watch_chk_spec_clean[sp_idx];
    if st == 1 { return true; }
    if st == 2 { return false; }
    if st == 3 { return true; }
    watch_chk_spec_clean[sp_idx] = 3;
    let e = watch_chk_specs[sp_idx];
    var ok = true;
    let sid = e.src_id as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != e.mod_id { ok = false; }
    if ok {
        for mdi in e.mdep_first..e.mdep_first + e.mdep_count {
            let md = watch_chk_mod_deps[mdi];
            if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { ok = false; break; }
        }
    }
    if ok { ok = wchk_calls_are_clean(p, e.call_first, e.call_count, -1); }
    watch_chk_spec_clean[sp_idx] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_scc_is_clean(p: Program&, scc_id: i64) -> bool {
    if scc_id < 0 || scc_id >= watch_chk_sccs.len { return false; }
    if watch_chk_scc_clean.len <= scc_id { watch_chk_scc_clean.resize(watch_chk_sccs.len, 0); }
    let st = watch_chk_scc_clean[scc_id];
    if st == 1 { return true; }
    if st == 2 { return false; }
    if st == 3 { return true; }
    watch_chk_scc_clean[scc_id] = 3;
    let scc = watch_chk_sccs[scc_id];
    var ok = true;
    for k in 0..(scc.mem_count as i64) {
        let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
        let m_fn = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
        let m_node = p.symbols[m_sym].node;
        let e = watch_chk_fns[m_fn];
        if m_node < 0 || watch_syntax_slot(p, m_node) != e.fn_slot || p.nodes[m_node].right < 0 ||
           watch_syntax_slot(p, p.nodes[m_node].right as i64) != e.body_slot {
            ok = false; break;
        }
        let sid = e.src_id as i64;
        if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != e.mod_id { ok = false; break; }
        for mdi in e.mdep_first..e.mdep_first + e.mdep_count {
            let md = watch_chk_mod_deps[mdi];
            if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { ok = false; break; }
        }
        if !ok { break; }
        if !wchk_calls_are_clean(p, e.call_first, e.call_count, -1) { ok = false; break; }
    }
    watch_chk_scc_clean[scc_id] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_scc_validate_member(p: Program&, c: Checker&, scc_id: i64, mem_idx: i64, scc_stack_base: i64, diag0: i64) -> bool {
    let scc = watch_chk_sccs[scc_id];
    watch_chk_scc_visited[scc_stack_base + mem_idx] = 1;
    let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + mem_idx];
    let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + mem_idx] as i64;
    let m_node = p.symbols[m_sym].node;
    let entry = watch_chk_fns[m_fn_entry];
    let dtok_base = watch_chk_scc_dtok_bases[scc_stack_base + mem_idx];
    let spec_base = watch_chk_scc_spec_bases[scc_stack_base + mem_idx];

    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = p.nodes[m_node].scope as i64; c.function_node = m_node;
    var guse_pos = entry.guse_first;
    let guse_end = entry.guse_first + entry.guse_count;
    var ok = true;
    for ci in entry.call_first..entry.call_first + entry.call_count {
        if guse_pos < guse_end {
            if !wchk_replay_guses_step(p, c, guse_end, guse_pos, ci - entry.call_first, dtok_base) {
                ok = false; break;
            }
        }
        let cl = watch_chk_calls[ci];
        if cl.is_spec == WCHK_CALL_SCC_INTERNAL {
            var target_k: i64 = -1;
            for k in 0..(scc.mem_count as i64) {
                if watch_chk_scc_mem_syms[(scc.mem_first as i64) + k] == cl.sym { target_k = k; break; }
            }
            if target_k < 0 { ok = false; break; }
            if watch_chk_scc_visited[scc_stack_base + target_k] == 0 {
                if !wchk_scc_validate_member(p, c, scc_id, target_k, scc_stack_base, diag0) { ok = false; break; }
            }
            continue;
        }
        var target_node: i64 = -1;
        if cl.is_spec == 0 {
            let cnode = p.symbols[cl.sym].node;
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { ok = false; break; } }
            if !ok { break; }
            check_function(p, c, cnode);
            target_node = cnode;
        } else if cl.is_spec == 2 {
            let left_f = wchk_resolve_type(p, c, cl.bind_first as i64);
            let right_f = if cl.bind_count >= 0 { wchk_resolve_type(p, c, cl.bind_count as i64) } else { -1 };
            let res_t = wchk_resolve_type(p, c, cl.op_res_tid as i64);
            if left_f < 0 || (cl.bind_count >= 0 && right_f < 0) || res_t < 0 { ok = false; break; }
            let op = cl.sym as i64;
            var op_fn = wchk_op_find(p, c, op, left_f, right_f);
            if op_fn < 0 {
                let otok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
                op_fn = operation_function(p, left_f, right_f, res_t, op, otok);
                c.operation_functions.push(op_fn);
                p.nodes[op_fn].scope = 0;
                let sf2 = c.function_node; c.function_node = -1; check_declare(p, c, op_fn, 0); c.function_node = sf2;
                wchk_note_op_fn(p.nodes[op_fn].symbol as i64, op, left_f, right_f, res_t);
            }
            check_function(p, c, op_fn);
            target_node = op_fn;
            let op_sym = p.nodes[op_fn].symbol;
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = op_sym; }
        } else {
            let orig = p.symbols[cl.sym].node;
            check_prepare_function(p, c, orig);
            var bindings = CheckList {};
            var b_ok = true;
            for bi in cl.bind_first..cl.bind_first + cl.bind_count {
                let b = watch_chk_binds[bi];
                let vtid = wchk_resolve_type(p, c, b.val_tid as i64);
                if vtid < -1 { b_ok = false; break; }
                var pnode = if b.param_kind == 0 { p.nodes[orig].third as i64 } else { p.nodes[orig].first as i64 };
                var k: i32 = 0;
                while pnode >= 0 && k < b.param_ord { pnode = p.nodes[pnode].next as i64; k += 1; }
                if pnode < 0 { b_ok = false; break; }
                check_binding_push(c, bindings, TypeBinding { parameter: pnode, value: vtid, literal: b.literal != 0 });
            }
            if !b_ok { ok = false; break; }
            let tok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
            let new_sym = check_specialize_function(p, c, orig, bindings, tok);
            if new_sym < 0 || p.diagnostics.len != diag0 { ok = false; break; }
            target_node = p.symbols[new_sym].node;
            check_function(p, c, target_node);
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = new_sym as i32; }
        }
        if p.diagnostics.len != diag0 { ok = false; break; }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, target_node);
        let exp_ret = wchk_resolve_type(p, c, cl.exp_ret_tid as i64);
        if !sok || sfl != cl.exp_flags || !check_same_type(p, sret, exp_ret) || seh != cl.exp_eff_h || srh != cl.exp_rr_h {
            ok = false; break;
        }
    }
    if ok && guse_pos < guse_end {
        if !wchk_replay_guses_step(p, c, guse_end, guse_pos, entry.call_count, dtok_base) { ok = false; }
    }
    c.scope = saved_scope; c.function_node = saved_fn;
    return ok;
}

recursive fn watch_chk_try_replay_scc(p: Program&, c: Checker&, root_node: i64) -> bool {
    if !watch_chk_replay_active || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body { return false; }
    let root_slot = watch_syntax_slot(p, root_node);
    if root_slot < 0 || root_slot >= watch_chk_scc_root_slots.len || watch_chk_scc_root_slots[root_slot] < 0 { return false; }
    let scc_id = watch_chk_scc_root_slots[root_slot] as i64;
    let scc = watch_chk_sccs[scc_id];
    let mcnt = scc.mem_count as i64;
    if mcnt < 2 { return false; }

    // 0. Validate every SCC member's syntax slot, body slot, module version, mdeps, and unchecked status.
    var total_exp: i64 = 0;
    for k in 0..mcnt {
        let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
        let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
        let m_node = p.symbols[m_sym].node;
        if m_node < 0 { return false; }
        let entry = watch_chk_fns[m_fn_entry];
        let sid = entry.src_id as i64;
        if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != entry.mod_id { return false; }
        if watch_syntax_slot(p, m_node) != entry.fn_slot { return false; }
        check_prepare_function(p, c, m_node);
        let mn: const Node& = p.nodes[m_node];
        if (mn.flags & (F_CHECKED | F_GENERIC)) != 0 || mn.right < 0 { return false; }
        if watch_syntax_slot(p, mn.right as i64) != entry.body_slot { return false; }
        if mn.token < 0 || (p.tokens[mn.token].source as i64) != sid { return false; }
        for ai in 0..c.checking_count { if c.checking[ai].function_node == m_node { return false; } }
        for mdi in entry.mdep_first..entry.mdep_first + entry.mdep_count {
            let md = watch_chk_mod_deps[mdi];
            if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { return false; }
        }
        total_exp += entry.exp_nodes as i64;
    }
    if total_exp > 0 && c.expansion_nodes + total_exp > p.expansion_limit { return false; }
    // When any SCC member has effects or return_roots, verify all transitive external callees are in
    // unchanged, already-recorded replay entries so no edited callee can observe empty partial effects!
    if scc.has_eff_or_rr != 0 && !wchk_scc_is_clean(p, scc_id) {
        watch_chk_ref_stats[15] += mcnt;
        for k in 0..mcnt {
            let ms = watch_chk_fns[watch_chk_scc_members[(scc.mem_first as i64) + k]].fn_slot;
            if ms >= 0 {
                if watch_chk_skip_scc_slot.len <= ms { watch_chk_skip_scc_slot.resize(ms + 1, 0); }
                watch_chk_skip_scc_slot[ms] = 1;
            }
        }
        return false;
    }

    // 1. Materialize dynamic tokens & reserve spec slots for all members, push all members on c.checking.
    let child_mark = wchk_child_mark_begin(p, c);
    let scc_stack_base = watch_chk_scc_visited.len;
    let spec_stack_base = watch_chk_spec_stack.len;
    let undo_base = watch_chk_guse_undo_vi.len;
    let diag0 = p.diagnostics.len;
    for k in 0..mcnt {
        let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
        let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
        let m_node = p.symbols[m_sym].node;
        let entry = watch_chk_fns[m_fn_entry];
        let dtok_base = p.tokens.len;
        for dti in entry.dtok_first..entry.dtok_first + entry.dtok_count {
            let dt = watch_chk_dtoks[dti];
            let base_txt = p.sources[dt.src_id].text_start;
            var t_start: i32 = 0; var t_len: i32 = 0;
            if dt.str_start >= 0 {
                t_start = p.text.len as i32; t_len = dt.str_len;
                p.text.append(watch_chk_str_pool[dt.str_start..dt.str_start + dt.str_len]);
            }
            p.tokens.push(Token {
                integer: dt.integer,
                start: (base_txt + (dt.start_rel as i64)) as i32,
                end: (base_txt + (dt.end_rel as i64)) as i32,
                text_start: t_start, text_len: t_len,
                line: dt.line, source: dt.src_id as u16,
                kind: dt.kind, flags: dt.flags,
            });
        }
        let sb = watch_chk_spec_stack.len;
        if entry.spec_count > 0 { watch_chk_spec_stack.resize(sb + (entry.spec_count as i64), -1); }
        watch_chk_scc_visited.push(0);
        watch_chk_scc_spec_bases.push(sb);
        watch_chk_scc_dtok_bases.push(dtok_base);
        check_push_function(c, m_node, CheckFlowMark {});
    }

    // 2. Validate all external callees & global touches in exact original DFS order starting from root (member 0).
    var ok = wchk_scc_validate_member(p, c, scc_id, 0, scc_stack_base, diag0);
    if !ok { watch_chk_ref_stats[28] += mcnt; }
    c.checking_count -= mcnt;
    if p.diagnostics.len != diag0 { ok = false; }
    if ok && total_exp > 0 && c.expansion_nodes + total_exp > p.expansion_limit { ok = false; }
    if ok {
        for k in 0..mcnt {
            if watch_chk_scc_visited[scc_stack_base + k] == 0 { watch_chk_ref_stats[29] += mcnt; ok = false; break; }
            let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
            let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
            let m_node = p.symbols[m_sym].node;
            if m_node < c.backedges.len && c.backedges[m_node] { watch_chk_ref_stats[30] += mcnt; ok = false; break; }
            if (p.nodes[m_node].flags & F_CHECKED) != 0 { watch_chk_ref_stats[31] += mcnt; ok = false; break; }
            let entry = watch_chk_fns[m_fn_entry];
            if wchk_resolve_type(p, c, entry.result_tid as i64) < 0 { ok = false; break; }
            let saved_fn_pr = c.function_node; c.function_node = m_node;
            if !wchk_preresolve_req_types(p, c, entry.req_ty_first, entry.req_ty_count) {
                ok = false;
            }
            c.function_node = saved_fn_pr;
            if !ok { break; }
        }
    }
    if !ok {
        watch_chk_ref_stats[16] += mcnt;
        wchk_undo_guses(c, undo_base);
        watch_chk_spec_stack.resize(spec_stack_base);
        watch_chk_scc_visited.resize(scc_stack_base);
        watch_chk_scc_spec_bases.resize(scc_stack_base);
        watch_chk_scc_dtok_bases.resize(scc_stack_base);
        wchk_child_mark_end(p, c, child_mark);
        return false;
    }
    wchk_commit_guses(undo_base);

    // 3. Atomically install all SCC members!
    for k in 0..mcnt {
        let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
        let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
        let m_node = p.symbols[m_sym].node;
        wchk_install_fn_body(p, c, m_node, m_fn_entry, watch_chk_scc_dtok_bases[scc_stack_base + k], watch_chk_scc_spec_bases[scc_stack_base + k]);
    }
    watch_chk_ref_stats[18] += mcnt;
    watch_chk_spec_stack.resize(spec_stack_base);
    watch_chk_scc_visited.resize(scc_stack_base);
    watch_chk_scc_spec_bases.resize(scc_stack_base);
    watch_chk_scc_dtok_bases.resize(scc_stack_base);
    wchk_child_mark_end(p, c, child_mark);
    return true;
}

recursive fn watch_chk_try_replay(p: Program&, c: Checker&, fn_node: i64) -> bool {
    if !watch_chk_replay_active || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body { return false; }
    let fn_slot = watch_syntax_slot(p, fn_node);
    if fn_slot < 0 || fn_slot >= watch_chk_fn_slots.len || watch_chk_fn_slots[fn_slot] < 0 { return false; }
    let entry_idx = watch_chk_fn_slots[fn_slot] as i64;
    let entry = watch_chk_fns[entry_idx];
    let fn_n: const Node& = p.nodes[fn_node];
    if fn_n.right < 0 || watch_syntax_slot(p, fn_n.right as i64) != entry.body_slot { return false; }
    let sid = entry.src_id as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != entry.mod_id { return false; }
    if fn_n.token < 0 || (p.tokens[fn_n.token].source as i64) != sid { return false; }

    // Validate all cross-module token/origin/dtok/guse dependencies in O(|mdeps|) BEFORE touching any state.
    for mdi in entry.mdep_first..entry.mdep_first + entry.mdep_count {
        let md = watch_chk_mod_deps[mdi];
        if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { return false; }
    }

    // Materialize dynamic tokens for this function (replaces lazy-body lexing!).
    let dtok_base = p.tokens.len;
    for dti in entry.dtok_first..entry.dtok_first + entry.dtok_count {
        let dt = watch_chk_dtoks[dti];
        let base_txt = p.sources[dt.src_id].text_start;
        var t_start: i32 = 0; var t_len: i32 = 0;
        if dt.str_start >= 0 {
            t_start = p.text.len as i32;
            t_len = dt.str_len;
            p.text.append(watch_chk_str_pool[dt.str_start..dt.str_start + dt.str_len]);
        }
        p.tokens.push(Token {
            integer: dt.integer,
            start: (base_txt + (dt.start_rel as i64)) as i32,
            end: (base_txt + (dt.end_rel as i64)) as i32,
            text_start: t_start, text_len: t_len,
            line: dt.line, source: dt.src_id as u16,
            kind: dt.kind, flags: dt.flags,
        });
    }

    // 1. Replay & validate all callees and global named-constant touches in exact original order BEFORE mutating fn_node.
    let child_mark = wchk_child_mark_begin(p, c);
    let spec_base = watch_chk_spec_stack.len;
    if entry.spec_count > 0 { watch_chk_spec_stack.resize(spec_base + (entry.spec_count as i64), -1); }
    let diag0 = p.diagnostics.len;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = fn_n.scope as i64; c.function_node = fn_node;
    check_push_function(c, fn_node, CheckFlowMark {});
    var guse_pos = entry.guse_first;
    let guse_end = entry.guse_first + entry.guse_count;
    let undo_base = watch_chk_guse_undo_vi.len;
    var callees_ok = true;
    for ci in entry.call_first..entry.call_first + entry.call_count {
        if guse_pos < guse_end {
            if !wchk_replay_guses_step(p, c, guse_end, guse_pos, ci - entry.call_first, dtok_base) {
                callees_ok = false; break;
            }
        }
        let cl = watch_chk_calls[ci];
        var target_node: i64 = -1;
        if cl.is_spec == 0 {
            let cnode = p.symbols[cl.sym].node;
            // Guard against newly-introduced recursive cycle back to an active ancestor.
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { callees_ok = false; break; } }
            if !callees_ok { break; }
            check_function(p, c, cnode);
            target_node = cnode;
        } else if cl.is_spec == 2 {
            let left_f = wchk_resolve_type(p, c, cl.bind_first as i64);
            let right_f = if cl.bind_count >= 0 { wchk_resolve_type(p, c, cl.bind_count as i64) } else { -1 };
            let res_t = wchk_resolve_type(p, c, cl.op_res_tid as i64);
            if left_f < 0 || (cl.bind_count >= 0 && right_f < 0) || res_t < 0 { callees_ok = false; break; }
            let op = cl.sym as i64;
            var op_fn = wchk_op_find(p, c, op, left_f, right_f);
            if op_fn < 0 {
                let otok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
                op_fn = operation_function(p, left_f, right_f, res_t, op, otok);
                c.operation_functions.push(op_fn);
                p.nodes[op_fn].scope = 0;
                let sf2 = c.function_node; c.function_node = -1; check_declare(p, c, op_fn, 0); c.function_node = sf2;
                wchk_note_op_fn(p.nodes[op_fn].symbol as i64, op, left_f, right_f, res_t);
            }
            check_function(p, c, op_fn);
            target_node = op_fn;
            let op_sym = p.nodes[op_fn].symbol;
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = op_sym; }
        } else {
            let orig = p.symbols[cl.sym].node;
            check_prepare_function(p, c, orig);
            var bindings = CheckList {};
            var b_ok = true;
            for bi in cl.bind_first..cl.bind_first + cl.bind_count {
                let b = watch_chk_binds[bi];
                let vtid = wchk_resolve_type(p, c, b.val_tid as i64);
                if vtid < -1 { b_ok = false; break; }
                var pnode = if b.param_kind == 0 { p.nodes[orig].third as i64 } else { p.nodes[orig].first as i64 };
                var k: i32 = 0;
                while pnode >= 0 && k < b.param_ord { pnode = p.nodes[pnode].next as i64; k += 1; }
                if pnode < 0 { b_ok = false; break; }
                check_binding_push(c, bindings, TypeBinding { parameter: pnode, value: vtid, literal: b.literal != 0 });
            }
            if !b_ok { callees_ok = false; break; }
            let tok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
            let new_sym = check_specialize_function(p, c, orig, bindings, tok);
            if new_sym < 0 || p.diagnostics.len != diag0 { callees_ok = false; break; }
            target_node = p.symbols[new_sym].node;
            check_function(p, c, target_node);
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = new_sym as i32; }
        }
        if p.diagnostics.len != diag0 { callees_ok = false; break; }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, target_node);
        let exp_ret = wchk_resolve_type(p, c, cl.exp_ret_tid as i64);
        if !sok || sfl != cl.exp_flags || !check_same_type(p, sret, exp_ret) || seh != cl.exp_eff_h || srh != cl.exp_rr_h {
            callees_ok = false; break;
        }
    }
    if callees_ok && guse_pos < guse_end {
        if !wchk_replay_guses_step(p, c, guse_end, guse_pos, entry.call_count, dtok_base) {
            callees_ok = false;
        }
    }
    c.checking_count -= 1;
    c.scope = saved_scope; c.function_node = saved_fn;
    if fn_node < c.backedges.len && c.backedges[fn_node] { callees_ok = false; }
    let res_tid = if callees_ok { wchk_resolve_type(p, c, entry.result_tid as i64) } else { -1 };
    if res_tid < 0 { callees_ok = false; }
    if callees_ok && entry.exp_nodes > 0 && c.expansion_nodes + (entry.exp_nodes as i64) > p.expansion_limit { callees_ok = false; }
    if callees_ok {
        let saved_fn_pr = c.function_node; c.function_node = fn_node;
        if !wchk_preresolve_req_types(p, c, entry.req_ty_first, entry.req_ty_count) {
            callees_ok = false;
        }
        c.function_node = saved_fn_pr;
    }
    if !callees_ok {
        wchk_undo_guses(c, undo_base);
        watch_chk_spec_stack.resize(spec_base);
        wchk_child_mark_end(p, c, child_mark);
        return false;
    }
    wchk_commit_guses(undo_base);
    wchk_install_fn_body(p, c, fn_node, entry_idx, dtok_base, spec_base);
    watch_chk_spec_stack.resize(spec_base);
    wchk_child_mark_end(p, c, child_mark);
    return true;
}

recursive fn watch_chk_try_replay_spec(p: Program&, c: Checker&, original: i64, bindings: CheckList&, bh: u64, token: i64) -> i64 {
    if !watch_chk_replay_active || watch_chk_spec_ht_v.len == 0 || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body || bindings.count <= 0 {
        return -1;
    }
    let orig_n: const Node& = p.nodes[original];
    let orig_sym = orig_n.symbol as i64;
    if orig_n.kind != N_FUNCTION || orig_sym < 0 || orig_sym >= watch_chk_decls || p.symbols[orig_sym].owner >= 0 { return -1; }
    // Compute 128-bit lookup key for (orig_sym, bindings).
    var k0: u64 = 0x50ec000000000001 ^ ((orig_sym as! u64) * 11400714819323198485) ^ ((bindings.count as! u64) * 2654435761);
    var k1: u64 = 0x50ec000000000002 ^ ((orig_sym as! u64) * 14029467366897019727);
    var item = bindings.first;
    for _ in 0..bindings.count {
        let b = c.binding_work[item]; item = b.next;
        if b.literal { return -1; }
        let tk_ok, ta, tb = wchk_type_key(p, b.value);
        if !tk_ok { return -1; }
        var pk: u8 = 0; var pord: i32 = -1;
        var at = orig_n.third as i64; var idx: i32 = 0;
        while at >= 0 { if at == b.parameter { pk = 0; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
        if pord < 0 {
            at = orig_n.first as i64; idx = 0;
            while at >= 0 { if at == b.parameter { pk = 1; pord = idx; break; } idx += 1; at = p.nodes[at].next as i64; }
        }
        if pord < 0 { return -1; }
        k0 = (k0 ^ ta ^ (((pk as u64) << 32) | ((pord as! u64) & 0xffffffff))) * 1099511628211;
        k1 = (k1 ^ tb ^ (k0 >> 29)) * 11400714819323198485;
    }
    let mask = watch_chk_spec_ht_v.len - 1;
    var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
    var entry_idx: i64 = -1;
    loop {
        let cand = watch_chk_spec_ht_v[sl] as i64;
        if cand < 0 { return -1; }
        if watch_chk_spec_ht_k0[sl] == k0 && watch_chk_spec_ht_k1[sl] == k1 {
            let e: const WatchChkSpec& = watch_chk_specs[cand];
            if (e.orig_sym as i64) == orig_sym && (e.bind_count as i64) == bindings.count {
                var exact = true; var bi_item = bindings.first;
                for bi in 0..bindings.count {
                    let b = c.binding_work[bi_item]; bi_item = b.next;
                    let eb = watch_chk_binds[(e.bind_first as i64) + bi];
                    var pnode = if eb.param_kind == 0 { orig_n.third as i64 } else { orig_n.first as i64 };
                    var k: i32 = 0;
                    while pnode >= 0 && k < eb.param_ord { pnode = p.nodes[pnode].next as i64; k += 1; }
                    if pnode != b.parameter { exact = false; break; }
                    let rtid = wchk_resolve_type(p, c, eb.val_tid as i64);
                    if rtid < -1 || !check_binding_same(p, rtid, b.value) { exact = false; break; }
                }
                if exact { entry_idx = cand; break; }
            }
        }
        sl = (sl + 1) & mask;
    }
    let entry = watch_chk_specs[entry_idx];
    let sid = entry.src_id as i64;
    if entry.mod_id < 0 || sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != entry.mod_id { return -1; }

    // 0. Validate all cross-module token/origin/dtok/guse dependencies in O(|mdeps|) BEFORE touching any state.
    for mdi in entry.mdep_first..entry.mdep_first + entry.mdep_count {
        let md = watch_chk_mod_deps[mdi];
        if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { return -1; }
    }

    // Pre-validate result and parameter types before pre-order registration.
    let res_tid = wchk_resolve_type(p, c, entry.result_tid as i64);
    if res_tid < 0 { return -1; }
    for pi in entry.param_first..entry.param_first + entry.param_count {
        if wchk_resolve_type(p, c, watch_chk_params[pi].type_id as i64) < 0 { return -1; }
    }

    // Materialize dynamic tokens.
    let dtok_base = p.tokens.len;
    for dti in entry.dtok_first..entry.dtok_first + entry.dtok_count {
        let dt = watch_chk_dtoks[dti];
        let base_txt = p.sources[dt.src_id].text_start;
        var t_start: i32 = 0; var t_len: i32 = 0;
        if dt.str_start >= 0 {
            t_start = p.text.len as i32; t_len = dt.str_len;
            p.text.append(watch_chk_str_pool[dt.str_start..dt.str_start + dt.str_len]);
        }
        p.tokens.push(Token {
            integer: dt.integer,
            start: (base_txt + (dt.start_rel as i64)) as i32,
            end: (base_txt + (dt.end_rel as i64)) as i32,
            text_start: t_start, text_len: t_len,
            line: dt.line, source: dt.src_id as u16,
            kind: dt.kind, flags: dt.flags,
        });
    }

    // 1. Pre-order specialization registration (matches check_specialize_function symbol order).
    let copy_node = p.nodes.len;
    let copy_base_flags = (orig_n.flags & ~(F_GENERIC | F_CHECKED | F_REACHABLE | F_HAS_EXTRA)) | F_REACHABLE;
    p.nodes.push(Node { flags: copy_base_flags, kind: N_FUNCTION as i32, token: orig_n.token });
    set_node_origin(p, copy_node, original);

    let parent_sc = c.scopes[orig_n.scope].parent;
    let wrap_sc = c.scopes.len;
    c.scopes.push(CheckScope { parent: parent_sc, function_node: copy_node, depth: c.scopes[parent_sc].depth + 1, frame_root: wrap_sc });
    let tparam_base = watch_chk_tparam_stack.len;
    for b_index in 0..bindings.count {
        let b = check_binding_at(c, bindings, b_index);
        if p.nodes[b.parameter].token < 0 || p.nodes[original].kind == N_FUNCTION_VALUE && b.parameter == original {
            watch_chk_tparam_stack.push(-1);
            continue;
        }
        let binding = new_node(p, N_TYPE_PARAM, p.nodes[b.parameter].token);
        p.nodes[binding].type_id = b.value as i32;
        watch_chk_tparam_stack.push(check_declare(p, c, binding, wrap_sc) as i32);
    }
    let fn_scope = c.scopes.len;
    let fn_depth = c.scopes[wrap_sc].depth + 1;
    c.scopes.push(CheckScope { parent: wrap_sc, function_node: copy_node, depth: fn_depth, frame_root: wrap_sc });
    p.nodes[copy_node].scope = fn_scope as i32;

    let orig_s: const Symbol& = p.symbols[orig_sym];
    let copy_sym = p.symbols.len;
    p.symbols.push(Symbol { name_token: orig_s.name_token, node: copy_node, scope: -2, flags: orig_s.flags, owner: orig_s.owner });
    p.nodes[copy_node].symbol = copy_sym as i32;

    let b_start = c.bindings.len;
    var b_item = bindings.first;
    for _ in 0..bindings.count {
        let binding = c.binding_work[b_item]; b_item = binding.next;
        c.bindings.push(binding);
    }
    let my_spec_id = c.specializations.len;
    check_add_specialization(c, CheckSpecialization { original: original, symbol: copy_sym, binding_start: b_start, binding_count: bindings.count, binding_hash: bh });
    wchk_record_spec_bind_hash(p, c, copy_node, bindings);

    var first_param: i32 = -1; var last_param: i32 = -1;
    var orig_pm = orig_n.first as i64;
    for pi in 0..(entry.param_count as i64) {
        let pr = watch_chk_params[(entry.param_first as i64) + pi];
        let ptid = wchk_mapped_type(pr.type_id);
        let ptok = p.nodes[orig_pm].token;
        let pnode = p.nodes.len;
        let psym = p.symbols.len;
        p.symbols.push(Symbol {
            name_token: ptok as i64, type_id: ptid, node: pnode, scope: fn_scope,
            slot: pr.slot as i64, flags: pr.sym_flags, owner: copy_node,
        });
        p.nodes.push(Node { flags: pr.flags, kind: N_PARAM as i32, token: ptok, type_id: ptid as i32, symbol: psym as i32 });
        if first_param < 0 { first_param = pnode as i32; } else { p.nodes[last_param].next = pnode as i32; }
        last_param = pnode as i32;
        orig_pm = p.nodes[orig_pm].next as i64;
    }
    p.nodes[copy_node].first = first_param;
    p.nodes[copy_node].last = last_param;

    let fn_ty = add_type(p, Type { kind: TY_FN, element: res_tid, declaration: copy_node, first: first_param as i64, size: p.pointer_bytes, align: p.pointer_bytes });
    p.nodes[copy_node].type_id = fn_ty as i32;
    p.symbols[copy_sym].type_id = fn_ty;

    // 2. Replay & validate all callees and global named-constant touches in exact original order.
    let child_mark = wchk_child_mark_begin(p, c);
    let spec_base = watch_chk_spec_stack.len;
    if entry.spec_count > 0 { watch_chk_spec_stack.resize(spec_base + (entry.spec_count as i64), -1); }
    let diag0 = p.diagnostics.len;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.inference_depth += 1;
    c.scope = fn_scope; c.function_node = copy_node;
    push_instantiation(p, original, token);
    check_push_function(c, copy_node, CheckFlowMark {});
    var guse_pos = entry.guse_first;
    let guse_end = entry.guse_first + entry.guse_count;
    let undo_base = watch_chk_guse_undo_vi.len;
    var callees_ok = true;
    for ci in entry.call_first..entry.call_first + entry.call_count {
        if guse_pos < guse_end {
            if !wchk_replay_guses_step(p, c, guse_end, guse_pos, ci - entry.call_first, dtok_base) {
                callees_ok = false; break;
            }
        }
        let cl = watch_chk_calls[ci];
        var target_node: i64 = -1;
        if cl.is_spec == 0 {
            let cnode = p.symbols[cl.sym].node;
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { callees_ok = false; break; } }
            if !callees_ok { break; }
            check_function(p, c, cnode);
            target_node = cnode;
        } else if cl.is_spec == 2 {
            let left_f = wchk_resolve_type(p, c, cl.bind_first as i64);
            let right_f = if cl.bind_count >= 0 { wchk_resolve_type(p, c, cl.bind_count as i64) } else { -1 };
            let res_t = wchk_resolve_type(p, c, cl.op_res_tid as i64);
            if left_f < 0 || (cl.bind_count >= 0 && right_f < 0) || res_t < 0 { callees_ok = false; break; }
            let op = cl.sym as i64;
            var op_fn = wchk_op_find(p, c, op, left_f, right_f);
            if op_fn < 0 {
                let otok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
                op_fn = operation_function(p, left_f, right_f, res_t, op, otok);
                c.operation_functions.push(op_fn);
                p.nodes[op_fn].scope = 0;
                let sf2 = c.function_node; c.function_node = -1; check_declare(p, c, op_fn, 0); c.function_node = sf2;
                wchk_note_op_fn(p.nodes[op_fn].symbol as i64, op, left_f, right_f, res_t);
            }
            check_function(p, c, op_fn);
            target_node = op_fn;
            let op_sym = p.nodes[op_fn].symbol;
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = op_sym; }
        } else {
            let corig = p.symbols[cl.sym].node;
            check_prepare_function(p, c, corig);
            var cbindings = CheckList {};
            var b_ok = true;
            for bi in cl.bind_first..cl.bind_first + cl.bind_count {
                let b = watch_chk_binds[bi];
                let vtid = wchk_resolve_type(p, c, b.val_tid as i64);
                if vtid < -1 { b_ok = false; break; }
                var pnode = if b.param_kind == 0 { p.nodes[corig].third as i64 } else { p.nodes[corig].first as i64 };
                var k: i32 = 0;
                while pnode >= 0 && k < b.param_ord { pnode = p.nodes[pnode].next as i64; k += 1; }
                if pnode < 0 { b_ok = false; break; }
                check_binding_push(c, cbindings, TypeBinding { parameter: pnode, value: vtid, literal: b.literal != 0 });
            }
            if !b_ok { callees_ok = false; break; }
            let tok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
            let new_sym = check_specialize_function(p, c, corig, cbindings, tok);
            if new_sym < 0 || p.diagnostics.len != diag0 { callees_ok = false; break; }
            target_node = p.symbols[new_sym].node;
            check_function(p, c, target_node);
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (entry.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = new_sym as i32; }
        }
        if p.diagnostics.len != diag0 { callees_ok = false; break; }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, target_node);
        let exp_ret = wchk_resolve_type(p, c, cl.exp_ret_tid as i64);
        if !sok || sfl != cl.exp_flags || !check_same_type(p, sret, exp_ret) || seh != cl.exp_eff_h || srh != cl.exp_rr_h {
            callees_ok = false; break;
        }
    }
    if callees_ok && guse_pos < guse_end {
        if !wchk_replay_guses_step(p, c, guse_end, guse_pos, entry.call_count, dtok_base) {
            callees_ok = false;
        }
    }
    c.checking_count -= 1;
    pop_instantiation(p);
    c.inference_depth -= 1;
    c.scope = saved_scope; c.function_node = saved_fn;
    if copy_node < c.backedges.len && c.backedges[copy_node] { callees_ok = false; }
    if entry.exp_nodes > 0 && c.expansion_nodes + (entry.exp_nodes as i64) > p.expansion_limit { callees_ok = false; }
    if callees_ok {
        let saved_fn_pr = c.function_node; c.function_node = copy_node;
        if !wchk_preresolve_req_types(p, c, entry.req_ty_first, entry.req_ty_count) {
            callees_ok = false;
        }
        c.function_node = saved_fn_pr;
    }
    if !callees_ok {
        wchk_undo_guses(c, undo_base);
        watch_chk_tparam_stack.resize(tparam_base);
        watch_chk_spec_stack.resize(spec_base);
        // Clear provisional parameter symbols so codegen only sees the fresh checked ones.
        var old_pm = first_param as i64;
        while old_pm >= 0 {
            let ps = p.nodes[old_pm].symbol as i64;
            if ps >= 0 && ps < p.symbols.len {
                p.symbols[ps].owner = -2; p.symbols[ps].node = -1; p.symbols[ps].flags = 0; p.symbols[ps].type_id = -1;
            }
            old_pm = p.nodes[old_pm].next as i64;
        }
        // Complete copy_node freshly in-place so copy_sym & my_spec_id remain valid even if a
        // freshly checked recursive callee already bound to copy_sym!
        parse_deferred_body(p, original);
        c.inference_depth += 1;
        let saved_syntax = c.clone_syntax; let saved_reparse = c.clone_reparse; let saved_syn_rp = c.syntax_reparse;
        let saved_body = c.syntax_body; let saved_function = c.syntax_function;
        c.clone_syntax = false; c.clone_reparse = false; c.syntax_function = original;
        let sbody, sreparse = check_ensure_syntax_body(p, c, original);
        c.syntax_body = sbody; c.syntax_reparse = sreparse;
        check_body_flush(p, c);
        check_body_discard_function(p, c, original);
        let fresh_copy = check_clone(p, c, original, bindings);
        c.clone_syntax = saved_syntax; c.clone_reparse = saved_reparse; c.syntax_reparse = saved_syn_rp;
        c.syntax_body = saved_body; c.syntax_function = saved_function;
        let fc = p.nodes[fresh_copy];
        p.nodes[copy_node] = Node {
            integer: fc.integer, flags: (fc.flags & ~(F_GENERIC | F_CHECKED | F_REACHABLE | F_HAS_EXTRA)) | F_REACHABLE,
            kind: fc.kind, token: fc.token,
            first: fc.first, last: fc.last, next: -1, left: fc.left, right: fc.right, third: -1,
            type_id: -1, symbol: copy_sym as i32, scope: wrap_sc as i32, aux: fc.aux,
        };
        set_node_origin(p, copy_node, original);
        p.symbols[copy_sym].type_id = -1;
        let saved_sc2 = c.scope; c.scope = wrap_sc;
        push_instantiation(p, original, token);
        check_prepare_function(p, c, copy_node); check_mark_literal_parameters(p, c, original, copy_node, bindings); check_function(p, c, copy_node);
        pop_instantiation(p);
        p.nodes[original].flags |= p.nodes[copy_node].flags & (F_CAPTURE | F_NONLOCAL);
        if node_captures(p, original) < 0 { set_node_captures(p, original, node_captures(p, copy_node)); }
        c.scope = saved_sc2; c.inference_depth -= 1;
        wchk_child_mark_end(p, c, child_mark);
        return copy_sym;
    }

    wchk_commit_guses(undo_base);
    // 3. Install local scopes, synthetic nodes, local symbols, and checked body!
    p.nodes[copy_node].flags |= entry.fn_flags | F_CHECKED | F_REACHABLE;
    var param_syms: i32[>..] = [];
    var pm_walk = first_param as i64;
    while pm_walk >= 0 { param_syms.push(p.nodes[pm_walk].symbol); pm_walk = p.nodes[pm_walk].next as i64; }

    let scope_base = c.scopes.len;
    for si in entry.scope_first..entry.scope_first + entry.scope_count {
        let sc = watch_chk_scopes[si];
        let par = if sc.parent < 0 { fn_scope } else { scope_base + (sc.parent as i64) };
        c.scopes.push(CheckScope { parent: par, function_node: copy_node, depth: fn_depth + (sc.rel_depth as i64), frame_root: wrap_sc });
    }
    let synth_base = p.nodes.len;
    for _ in 0..(entry.synth_count as i64) { p.nodes.push(Node {}); }

    let sym_base = p.symbols.len;
    for si in entry.sym_first..entry.sym_first + entry.sym_count {
        let sy = watch_chk_syms[si];
        let stid = wchk_mapped_type(sy.type_id);
        let tok = wchk_decode_tok(p, sy.tok_src, sy.tok_off, dtok_base);
        let snode = wchk_decode_node(sy.node_ref, 0, synth_base) as i64;
        let ssc = wchk_decode_scope(sy.scope, fn_scope, scope_base) as i64;
        p.symbols.push(Symbol {
            name_token: tok, type_id: stid, node: snode, scope: ssc,
            slot: sy.slot as i64, flags: sy.flags, owner: copy_node,
            offset: sy.offset, index: sy.index as i64,
        });
    }

    for ni in entry.node_first..entry.node_first + entry.node_count {
        let wn = watch_chk_nodes[ni];
        let dst_id = wchk_decode_node(wn.target_ref, 0, synth_base) as i64;
        var dst_tok: i32 = if wn.has_tok == 1 { wchk_decode_tok(p, wn.tok_src, wn.tok_off, dtok_base) as i32 } else { -1 };
        let dst_tid = if wn.type_id >= 0 { wchk_mapped_type(wn.type_id) as i32 } else { -1 };
        var dst_sym: i32 = -1;
        if wn.sym_kind == WCHK_SYM_TOP { dst_sym = wn.sym_val; }
        else if wn.sym_kind == WCHK_SYM_PARAM { dst_sym = param_syms[wn.sym_val]; }
        else if wn.sym_kind == WCHK_SYM_LOCAL { dst_sym = (sym_base + (wn.sym_val as i64)) as i32; }
        else if wn.sym_kind == WCHK_SYM_SPEC { dst_sym = watch_chk_spec_stack[spec_base + (wn.sym_val as i64)]; }
        else if wn.sym_kind == WCHK_SYM_BODY_NODE { dst_sym = wchk_decode_node(wn.sym_val, 0, synth_base); }
        else if wn.sym_kind == WCHK_SYM_DECL_MEMBER { dst_sym = watch_chk_decl_mem_nodes[watch_chk_decl_ty_mstart[wn.sym_val] + wn.sym_val2]; }
        else if wn.sym_kind == WCHK_SYM_BUILTIN {
            let b_res: i64 = if dst_tid >= 0 { dst_tid as i64 } else { TYPE_VOID };
            dst_sym = check_builtin_symbol(p, dst_tok as i64, wn.sym_val as i64, b_res) as i32;
        } else if wn.sym_kind == WCHK_SYM_TY_DECL {
            let dty = wchk_mapped_type(wn.sym_val);
            dst_sym = p.types[dty].declaration as i32;
        } else if wn.sym_kind == WCHK_SYM_SELF_FN {
            dst_sym = copy_sym as i32;
        } else if wn.sym_kind == WCHK_SYM_TPARAM {
            dst_sym = watch_chk_tparam_stack[tparam_base + (wn.sym_val as i64)];
        }
        if wn.has_tok == 2 && dst_sym >= 0 { dst_tok = p.nodes[p.symbols[dst_sym].node].token; }
        var dst_aux: i32 = wn.aux;
        if wn.aux_kind == WCHK_AUX_TYPE { dst_aux = wchk_mapped_type(wn.aux) as i32; }
        else if wn.aux_kind == WCHK_AUX_BODY_NODE { dst_aux = wchk_decode_node(wn.aux, 0, synth_base); }
        else if wn.aux_kind == WCHK_AUX_BASE_TOK { dst_aux = (p.sources[sid].token_start + (wn.aux as i64)) as i32; }
        else if wn.aux_kind == WCHK_AUX_DYN_TOK { dst_aux = (dtok_base + (wn.aux as i64)) as i32; }
        let dst_int: i64 = if wn.int_is_tok != 0 { wchk_decode_tok(p, wn.int_src, wn.int_off, dtok_base) } else { wn.integer };
        let dst_sc: i32 = if wn.scope == -1000000 || wn.scope == -1000001 { -1 }
                          else { wchk_decode_scope(wn.scope, fn_scope, scope_base) };
        p.nodes[dst_id] = Node {
            integer: dst_int, flags: wn.flags, kind: wn.kind, token: dst_tok,
            first: wchk_decode_node(wn.first, 0, synth_base),
            last: wchk_decode_node(wn.last, 0, synth_base),
            next: wchk_decode_node(wn.next, 0, synth_base),
            left: wchk_decode_node(wn.left, 0, synth_base),
            right: wchk_decode_node(wn.right, 0, synth_base),
            third: wchk_decode_node(wn.third, 0, synth_base),
            type_id: dst_tid, symbol: dst_sym,
            scope: dst_sc,
            aux: dst_aux,
        };
    }
    for ei in entry.extra_first..entry.extra_first + entry.extra_count {
        let ex = watch_chk_extras[ei];
        let dst_id = wchk_decode_node(ex.target_ref, 0, synth_base) as i64;
        var orig: i32 = -1;
        if ex.origin_kind == 1 { orig = wchk_decode_node(ex.origin_a, 0, synth_base); }
        else if ex.origin_kind == 2 {
            let owm: const WatchModule& = watch_modules[ex.origin_mod];
            orig = (p.sources[ex.origin_a].root - owm.root + (ex.origin_b as i64)) as i32;
        }
        let ctid = if ex.coerced_tid >= 0 { wchk_mapped_type(ex.coerced_tid) as i32 } else { -1 };
        node_extra_put(p, dst_id, NodeExtra { node: dst_id as i32, origin: orig, coerced_type: ctid, wide_aux: ex.wide_aux });
        p.nodes[dst_id].flags |= F_HAS_EXTRA;
    }

    p.nodes[copy_node].right = wchk_decode_node(entry.body_root_ref, 0, synth_base);

    // 3. Replay effects & return_roots.
    c.function_node = copy_node;
    for efi in entry.eff_first..entry.eff_first + entry.eff_count {
        let ef = watch_chk_effs[efi];
        let root_sym = if ef.root_enc >= 0 { ef.root_enc as i64 } else { param_syms[-ef.root_enc - 2] as i64 };
        check_note_effect(p, c, root_sym, ef.kind as i64);
    }
    for rri in entry.rr_first..entry.rr_first + entry.rr_count {
        let rr = watch_chk_rrs[rri];
        var root_sym: i64 = -1;
        if rr.root_enc >= 0 { root_sym = rr.root_enc as i64; }
        else if rr.root_enc <= -1000000 { root_sym = (rr.root_enc + 1000000) as i64; }
        else { root_sym = param_syms[-rr.root_enc - 2] as i64; }
        check_push_return_root(c, CheckReturnRoot { function_node: copy_node, index: rr.index as i64, root: root_sym, kind: rr.kind as i64 });
    }
    c.expansion_nodes += entry.exp_nodes as i64;
    p.nodes[original].flags |= p.nodes[copy_node].flags & (F_CAPTURE | F_NONLOCAL);
    c.function_node = saved_fn;
    watch_chk_tparam_stack.resize(tparam_base);
    watch_chk_spec_stack.resize(spec_base);
    wchk_child_mark_end(p, c, child_mark);
    wchk_set_replay_key(copy_node, 1000000 + (entry_idx as i32));
    wchk_set_fn_syms(copy_node, sym_base as i32, entry.sym_count);
    watch_reused_bodies += 1;
    watch_reused_chk_bodies += 1;
    return copy_sym;
}

recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {
    if function_node < 0 { return; }
    check_prepare_function(p, c, function_node);
    var n_flags = p.nodes[function_node].flags; let n_tok = p.nodes[function_node].token;
    let n_ty = p.nodes[function_node].type_id; let n_right = p.nodes[function_node].right;
    let n_kind = p.nodes[function_node].kind; let n_scope = p.nodes[function_node].scope;
    let n_first = p.nodes[function_node].first; let n_sym = p.nodes[function_node].symbol;
    if c.in_unreached && (n_flags & F_REACHABLE) == 0 { c.unreached_marked.push(function_node); }
    p.nodes[function_node].flags |= F_REACHABLE;
    if watch_chk_rec_active && watch_chk_rec_frames.len > 0 && n_sym >= 0 && n_sym < watch_chk_decls &&
       watch_chk_rec_frames[watch_chk_rec_frames.len - 1].fn_node != function_node {
        watch_chk_note_call(n_sym, -1);
    }
    if (n_flags & F_CHECKED) != 0 || (n_flags & F_GENERIC) != 0 {
        if (n_flags & F_CHECKED) != 0 && watch_chk_rec_active && watch_chk_rec_frames.len > 0 &&
           watch_chk_scc_pend_syms.len > 0 && n_sym >= 0 {
            for pi in 0..watch_chk_scc_pend_syms.len {
                if watch_chk_scc_pend_syms[pi] == n_sym {
                    let pl = watch_chk_scc_pend_low[pi];
                    let top = watch_chk_rec_frames.len - 1;
                    if pl < top && !watch_chk_rec_frames[pl].scc_bad {
                        var ok_scc = true;
                        for k in pl..watch_chk_rec_frames.len {
                            let kf = watch_chk_rec_frames[k].fn_node;
                            if node_origin(p, kf) >= 0 || p.nodes[kf].symbol < 0 ||
                               (p.nodes[kf].symbol as i64) >= watch_chk_decls || p.symbols[p.nodes[kf].symbol].owner >= 0 {
                                ok_scc = false; break;
                            }
                        }
                        if ok_scc {
                            if pl < watch_chk_rec_frames[top].low_depth { watch_chk_rec_frames[top].low_depth = pl; }
                            watch_chk_rec_frames[pl].has_mutual = true;
                        } else {
                            for k in pl..watch_chk_rec_frames.len {
                                watch_chk_rec_frames[k].hit_backedge = true;
                                watch_chk_rec_frames[k].scc_bad = true;
                            }
                        }
                    }
                    break;
                }
            }
        }
        return;
    }
    for active_index in 0..c.checking_count { let active = c.checking[active_index].function_node;
        if active == function_node {
            if watch_chk_rec_active && watch_chk_rec_frames.len > 0 {
                // Direct self-recursion (top frame == function_node) is replay-safe for top-level fns;
                // mutual top-level cycles are tracked by Tarjan lowlink for atomic SCC recording/replay.
                if watch_chk_rec_frames[watch_chk_rec_frames.len - 1].fn_node != function_node || node_origin(p, function_node) >= 0 {
                    var target_fi: i64 = -1;
                    var fi = watch_chk_rec_frames.len;
                    while fi > 0 {
                        fi -= 1;
                        if watch_chk_rec_frames[fi].fn_node == function_node { target_fi = fi; break; }
                    }
                    if target_fi >= 0 && node_origin(p, function_node) < 0 {
                        var ok_scc = true;
                        for k in target_fi..watch_chk_rec_frames.len {
                            let kf = watch_chk_rec_frames[k].fn_node;
                            if node_origin(p, kf) >= 0 || p.nodes[kf].symbol < 0 ||
                               (p.nodes[kf].symbol as i64) >= watch_chk_decls || p.symbols[p.nodes[kf].symbol].owner >= 0 {
                                ok_scc = false; break;
                            }
                        }
                        if ok_scc {
                            let top = watch_chk_rec_frames.len - 1;
                            if target_fi < watch_chk_rec_frames[top].low_depth {
                                watch_chk_rec_frames[top].low_depth = target_fi;
                            }
                            watch_chk_rec_frames[target_fi].has_mutual = true;
                        } else {
                            for k in target_fi..watch_chk_rec_frames.len {
                                watch_chk_rec_frames[k].hit_backedge = true;
                                watch_chk_rec_frames[k].scc_bad = true;
                            }
                        }
                    } else {
                        var fi2 = watch_chk_rec_frames.len;
                        while fi2 > 0 {
                            fi2 -= 1;
                            watch_chk_rec_frames[fi2].hit_backedge = true;
                            watch_chk_rec_frames[fi2].scc_bad = true;
                            if watch_chk_rec_frames[fi2].fn_node == function_node { break; }
                        }
                    }
                }
            }
            if function_node >= c.backedges.len { c.backedges.resize(function_node + 1, false); }
            c.backedges[function_node] = true;
            if (n_flags & F_RECURSIVE) == 0 { diagnose(p, n_tok, "recursive cycle requires recursive declarations"); }
            if p.types[n_ty].element < 0 { p.types[n_ty].element = TYPE_VOID; }
            return;
        }
    }
    if n_right < 0 { p.nodes[function_node].flags |= F_CHECKED; return; }
    if watch_chk_replay_active {
        if watch_chk_try_replay(p, c, function_node) { return; }
        if watch_chk_try_replay_scc(p, c, function_node) { return; }
    }
    parse_deferred_body(p, function_node);
    n_flags = p.nodes[function_node].flags;
    if n_sym >= 0 && n_sym < c.batch_index.len {
        let batch = c.batch_index[n_sym] as i64;
        if batch >= 0 {
            if !c.in_unreached && c.parameter_default_contexts.len == 0 && check_body_batch_ready(p, c, batch) {
                check_body_commit_root(p, c, function_node, batch); return;
            }
            check_body_discard(p, c, batch, true);
        }
    }
    check_body_flush(p, c);
    let wchk_pushed = watch_chk_rec_active;
    if wchk_pushed {
        let my_depth = watch_chk_rec_frames.len;
        watch_chk_rec_frames.push(WatchChkRecFrame {
            fn_node: function_node, call_start: watch_chk_rec_calls.len, guse_start: watch_chk_rec_guses.len,
            warn0: p.warnings.len, diag0: p.diagnostics.len, def0: c.defers.count,
            env0: c.environments.len, oex0: c.outer_exits.len, need0: c.needs.len,
            op0: c.operation_functions.len, rend0: c.render_hooks.len, fmt0: c.format_symbols.len,
            comp0: c.component_symbols.len, luse0: c.literal_uses.len, ptee0: c.pointees.len,
            cflt0: c.contextual_floats.len, lkill0: c.logical_kills.len, imp0: c.implicit_types.count,
            gvw0: watch_chk_glob_var_writes, src0: p.sources.len, exp0: c.expansion_nodes,
            low_depth: my_depth, scc_pend0: watch_chk_scc_pend_fns.len,
        });
    }
    check_function_syntax(p, c, function_node);
    let mark = check_flow_mark(c); let exit_start = c.exit_work.len; let previous_effect = if function_node < c.effect_lists.len { c.effect_lists[function_node].last } else { -1 };
    let saved_scope = c.scope; let saved_function = c.function_node; let saved_result = c.result_type;
    let saved_slot = c.next_slot; let saved_reachable = c.reachable; let saved_returns = c.returns; let saved_defaults = c.default_fields;
    let saved_returning = c.returning; c.returning = false;
    let saved_comparison = c.literal_comparison; c.literal_comparison = false;
    let saved_default_body = c.default_body; c.default_body = false;
    let saved_render_reference = c.render_reference; c.render_reference = false;
    let saved_parameter_function = c.parameter_default_function; let saved_parameter_floor = c.parameter_default_floor;
    c.parameter_default_function = -1; c.parameter_default_floor = -1;
    if c.parameter_default_contexts.len > 0 {
        var context_node = function_node; var context_found = false;
        while context_node >= 0 && !context_found {
            for context in c.parameter_default_contexts {
                if context.node == context_node {
                    c.parameter_default_function = context.function_node; c.parameter_default_floor = context.floor; context_found = true; break;
                }
            }
            context_node = node_origin(p, context_node);
        }
    }
    if n_kind == N_FUNCTION && (n_flags & F_DEFAULT) == 0 { c.default_fields = CheckList {}; }
    c.scope = n_scope; c.function_node = function_node; c.result_type = p.types[n_ty].element;
    c.next_slot = check_list_count(p, n_first); c.reachable = true; c.returns = false;
    let saved_need_path = c.need_path; c.need_path = c.need_frames.len;
    c.need_frames.push(CheckNeedFrame { function_node: function_node, parent: saved_need_path });
    check_push_function(c, function_node, mark);
    var body_node: i64 = n_right; check_expression(p, c, body_node, c.result_type);
    var first_effect = -1;
    if function_node < c.effect_lists.len {
        first_effect = if previous_effect >= 0 { c.effects[previous_effect].next } else { c.effect_lists[function_node].first };
    }
    let recursive_path = function_node < c.backedges.len && c.backedges[function_node];
    var repeat = false;
    if recursive_path {
        var index = first_effect;
        while index >= 0 {
            let effect: const CheckEffect& = c.effects[index];
            index = effect.next;
            if effect.kind == 5 && p.symbols[effect.root].owner != function_node { repeat = true; break; }
        }
    }
    if repeat {
        // The first round discovers transitive rebinds, including defaults
        // and format hooks. The second applies them at recursive backedges.
        var bindings = CheckList {}; body_node = check_clone(p, c, n_right, bindings);
        p.nodes[function_node].right = body_node as i32; check_flow_undo(c, mark);
        c.scope = n_scope; c.reachable = true; check_expression(p, c, body_node, c.result_type);
    }
    if !c.reachable && (p.nodes[function_node].flags & F_RETURNS) == 0 { p.nodes[function_node].flags |= F_DIVERGES; }
    let body_flags = p.nodes[body_node].flags; let body_last = p.nodes[body_node].last;
    if c.reachable && (body_flags & F_TAIL) != 0 && body_last >= 0 {
        let tail = body_last;
        if p.nodes[tail].kind != N_RETURN && p.nodes[tail].kind != N_BREAK && p.nodes[tail].kind != N_CONTINUE {
            var original = p.nodes[tail]; original.next = -1; original.flags &= ~F_TAIL;
            let value = p.nodes.len; p.nodes.push(original); node_copy_extra(p, value, tail, original.flags);
            check_retarget_exits(p, value, tail, value);
            p.nodes[tail] = Node { flags: F_IMPLICIT_RETURN | F_TAIL, kind: N_RETURN as i32, token: original.token,
                            first: value as i32, last: value as i32, symbol: n_sym, scope: original.scope };
            check_copy_roots(c, value, tail);
            check_return(p, c, tail); p.nodes[tail].type_id = TYPE_VOID as i32; p.nodes[tail].flags |= F_CHECKED;
        }
    } else if c.reachable && c.result_type >= 0 && c.result_type != TYPE_VOID {
        diagnose(p, n_tok, "function can reach its end without returning every result");
    }
    if c.reachable { check_flow_exit(c, function_node, mark); }
    // entry: what changed since the function's mark, for each variable's state there.
    var entry = CheckSpan {}; check_flow_delta(c, mark, entry); let entry_tag = c.flow_clock;
    for index in entry.first..entry.first + entry.count { let vi = c.flow_work[index].variable; c.variables[vi].seen_at = index; }
    check_record_outer_exits(p, c, function_node, mark, entry_tag, exit_start);
    // A variable unassigned at entry that every exit assigns is assigned by a
    // call; one some exit assigns may be. Only a variable an exit changed, or a
    // root this function assigns, can qualify.
    var exits = 0;
    for index in exit_start..c.exit_work.len { let exit = c.exit_work[index]; if exit.target == function_node && !exit.backedge { exits += 1; } }
    c.flow_clock += 1; let tag = c.flow_clock; let join_start = c.flow_join.len;
    for index in exit_start..c.exit_work.len {
        let exit = c.exit_work[index]; if exit.target != function_node || exit.backedge { continue; }
        for at in exit.flow.first..exit.flow.first + exit.flow.count {
            let flow = c.flow_work[at]; let vi = flow.variable;
            if flow.old_assigned { continue; }
            var join_at = c.variables[vi].seen_at;
            if c.variables[vi].seen != tag {
                c.variables[vi].seen = tag; join_at = c.flow_join.len; c.variables[vi].seen_at = join_at;
                c.flow_join.push(CheckFlowJoin { variable: vi, maybeassigned: flow.old_maybeassigned, empty: false,
                    base_assigned: flow.old_assigned, base_maybeassigned: flow.old_maybeassigned });
            }
            c.flow_join[join_at].count += 1;
            c.flow_join[join_at].assigned = c.flow_join[join_at].assigned && flow.assigned;
            c.flow_join[join_at].maybeassigned = c.flow_join[join_at].maybeassigned || flow.maybeassigned;
        }
    }
    let changed_end = c.flow_join.len;
    // A recursive repeat or an implicit return can record the first effect.
    if function_node < c.effect_lists.len {
        first_effect = if previous_effect >= 0 { c.effects[previous_effect].next } else { c.effect_lists[function_node].first };
    }
    var pending_effect = first_effect;
    while pending_effect >= 0 {
        let effect = c.effects[pending_effect]; pending_effect = effect.next;
        if effect.kind != 6 { continue; }
        let vi = check_variable_index(c, effect.root);
        if vi < 0 || c.variables[vi].born >= mark.stamp || c.variables[vi].seen == tag { continue; }
        var base_assigned = false; var base_maybeassigned = false; check_flow_base(c, entry_tag, vi, base_assigned, base_maybeassigned);
        if base_assigned { continue; }
        c.variables[vi].seen = tag;
        c.flow_join.push(CheckFlowJoin { variable: vi, assigned: false, maybeassigned: base_maybeassigned, empty: false,
            base_maybeassigned: base_maybeassigned });
    }
    for join_index in join_start..c.flow_join.len {
        let join = c.flow_join[join_index]; let symbol = c.variables[join.variable].symbol;
        // An exit that leaves the variable out leaves it unassigned.
        let assigned = join.assigned && join_index < changed_end && join.count == exits; let maybeassigned = join.maybeassigned;
        // Assignments on nonlocal exits belong to their target's join.
        if !maybeassigned {
            var current = first_effect;
            while current >= 0 {
                let effect_index = current; let effect = c.effects[effect_index]; current = effect.next;
                if effect.root == symbol && effect.kind == 6 {
                    c.effects[effect_index].kind = 0;
                    c.eff_fn0 = -1; c.eff_fn1 = -1;
                    if function_node < c.effect_lists.len && c.effect_lists[function_node].count > 16 {
                        check_effect_remove(c, function_node, symbol, 6);
                        check_effect_insert(p, c, check_effect_key(function_node, symbol, 0));
                    }
                }
            }
        }
        if exits > 0 {
            if maybeassigned && !join.base_maybeassigned { check_note_effect(p, c, symbol, 6); }
            check_set_assigned(c, join.variable, assigned, maybeassigned);
            if assigned { check_note_effect(p, c, symbol, 4); }
        }
    }
    if c.flow_join.len > join_start { let extra = c.flow_join.len - join_start; c.flow_join.pop_n(extra); }
    if c.result_type < 0 && p.types[n_ty].element >= 0 { c.result_type = p.types[n_ty].element; }
    if c.result_type < 0 { c.result_type = TYPE_VOID; }
    if c.result_type >= 0 && p.types[c.result_type].kind == TY_ARRAY && p.types[c.result_type].element < 0 { diagnose(p, n_tok, "cannot infer a result element type from an empty array"); }
    p.types[n_ty].element = c.result_type; type_reindex(p, n_ty);
    p.nodes[function_node].flags |= F_CHECKED;
    c.checking_count -= 1; c.need_path = saved_need_path;
    check_flow_undo(c, mark); check_exits_consume(c, exit_start, function_node); check_flow_close(c, mark);
    c.scope = saved_scope; c.function_node = saved_function; c.result_type = saved_result;
    c.next_slot = saved_slot; c.reachable = saved_reachable; c.returns = saved_returns; c.default_fields = saved_defaults; c.returning = saved_returning;
    c.parameter_default_function = saved_parameter_function; c.parameter_default_floor = saved_parameter_floor;
    c.render_reference = saved_render_reference;
    c.literal_comparison = saved_comparison; c.default_body = saved_default_body;
    if wchk_pushed {
        let my_depth = watch_chk_rec_frames.len - 1;
        let wf = watch_chk_rec_frames.pop();
        if wf.low_depth < my_depth {
            // Non-root member of an active mutual-recursion SCC: record without publishing fn_slot yet.
            for pi in wf.scc_pend0..watch_chk_scc_pend_low.len {
                if wf.low_depth < watch_chk_scc_pend_low[pi] { watch_chk_scc_pend_low[pi] = wf.low_depth; }
            }
            var mem_ref: u8 = 0;
            if watch_chk_rec_frames.len > 0 {
                let par: WatchChkRecFrame& = watch_chk_rec_frames[watch_chk_rec_frames.len - 1];
                if wf.low_depth < par.low_depth { par.low_depth = wf.low_depth; }
                par.has_mutual = true;
                if repeat || wf.scc_bad { par.scc_bad = true; mem_ref = 1; }
                else {
                    watch_chk_record_fn(p, c, function_node, wf, true);
                    if watch_chk_last_recorded_fn >= 0 {
                        watch_chk_scc_pend_fns.push(watch_chk_last_recorded_fn);
                        watch_chk_scc_pend_syms.push(p.nodes[function_node].symbol);
                        watch_chk_scc_pend_low.push(wf.low_depth);
                    } else { par.scc_bad = true; mem_ref = 1; }
                }
            }
            wchk_record_cg(p, c, function_node, wf, mem_ref);
        } else if wf.has_mutual {
            // Root of a closed mutual-recursion SCC!
            let scc_before = watch_chk_sccs.len;
            wchk_scc_commit(p, c, function_node, wf, repeat);
            let root_ref: u8 = if repeat || wf.scc_bad { 1 } else if watch_chk_sccs.len == scc_before && !watch_chk_was_replaying { 1 } else { 0 };
            wchk_record_cg(p, c, function_node, wf, root_ref);
        } else {
            if !repeat {
                watch_chk_record_fn(p, c, function_node, wf, false);
                if watch_chk_last_recorded_fn < 0 { wchk_record_cg(p, c, function_node, wf, 1); }
            } else {
                watch_chk_ref_stats[19] += 1;
                wchk_record_cg(p, c, function_node, wf, 1);
            }
        }
        watch_chk_rec_calls.resize(wf.call_start);
        watch_chk_rec_guses.resize(wf.guse_start);
        if watch_chk_rec_frames.len > 0 {
            let par: WatchChkRecFrame& = watch_chk_rec_frames[watch_chk_rec_frames.len - 1];
            par.child_warns += p.warnings.len - wf.warn0;
            par.child_gvw += watch_chk_glob_var_writes - wf.gvw0;
            par.child_srcs += p.sources.len - wf.src0;
            par.child_exp += c.expansion_nodes - wf.exp0;
            par.child_se += (c.defers.count - wf.def0) + (c.environments.len - wf.env0) +
                            (c.outer_exits.len - wf.oex0) + (c.needs.len - wf.need0) +
                            (c.render_hooks.len - wf.rend0) +
                            (c.format_symbols.len - wf.fmt0) + (c.component_symbols.len - wf.comp0) +
                            (c.literal_uses.len - wf.luse0) + (c.pointees.len - wf.ptee0) +
                            (c.implicit_types.count - wf.imp0);
        }
    }
    if c.batch_deferred > 0 { check_body_batch_start(p, c, c.batch_deferred, false); }
}
recursive fn check_statement(p: Program&, c: Checker&, node: i64) {
    let returning = c.returning; c.returning = false;
    let kind = p.nodes[node].kind;
    if kind == N_VARIABLE { check_variable(p, c, node); }
    else if kind == N_FUNCTION {
        let n_ty = p.nodes[node].type_id; let n_sym = p.nodes[node].symbol;
        if n_ty >= 0 { c.scopes[p.nodes[node].scope].parent = c.scope; }
        else { p.nodes[node].scope = c.scope as i32; }
        if n_sym >= 0 { p.symbols[n_sym].index = 1; }
        check_prepare_function(p, c, node);
    }
    else if kind == N_STRUCT || kind == N_ENUM {
        if p.nodes[node].third < 0 { check_layout_nominal(p, c, p.nodes[node].type_id); }
    } else if kind == N_ALIAS { check_resolve_type(p, c, p.nodes[node].left); }
    else if kind == N_IMPORT || kind == N_NAMESPACE || kind == N_EXTERN || kind == N_EMPTY { }
    else if kind == N_DEFER { check_defer(p, c, node); }
    else { check_expression(p, c, node, TYPE_VOID); }
    c.returning = returning;
}

// `defer` (§6.6, upstream e1d95ed TypeCheck::CheckDefer). The body is checked
// where it is written, as a block in a marker on loop_stack that jumps and
// returns may not leave (check_jump, check_return_value). It names what is
// declared before it; definite assignment and a let's narrowing hold at every
// exit too, but a var's narrowing may have been undone before an exit, so the
// body is checked without it. The body runs at the exits, after the last
// read in the block: the flow after the statement is the flow before it,
// whether or not the body can complete. What it may call and whether it names
// the function's named result are checked once every function is
// (check_defers).
recursive fn check_defer(p: Program&, c: Checker&, node: i64) {
    let n = p.nodes[node];
    if c.function_node < 0 || c.default_body {
        diagnose(p, n.token, "defer outside of a function: a global initializer has no scope exit (§6.6)"); return;
    }
    var defers = c.defers; check_list_push(c, defers, node); check_list_push(c, defers, c.function_node); c.defers = defers;
    let mark = check_flow_mark(c);
    for index in 0..c.narrowed_count {
        let vi = c.narrowed_variables[index];
        if c.variables[vi].narrowed >= 0 && (p.symbols[c.variables[vi].symbol].flags & S_MUTABLE) != 0 { check_set_narrowed(c, vi, -1); }
    }
    let reachable = c.reachable; let returning = c.returning; c.returning = false;
    check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, mark: mark });
    c.defer_bodies += 1;
    check_expression(p, c, n.right, TYPE_VOID);
    c.defer_bodies -= 1; c.loop_count -= 1;
    c.reachable = reachable; c.returning = returning;
    check_flow_undo(c, mark); check_flow_close(c, mark);
    p.nodes[node].type_id = TYPE_VOID as i32; p.nodes[node].flags |= F_CHECKED;
}
// Whether the code being checked is written in a defer body: a marker of its
// function, or of the function a function value it is in is written in
// (upstream InDeferBody). A nested named function's returns are its own.
fn check_in_defer_body(p: Program&, c: Checker&) -> bool {
    var li = c.loop_count - 1;
    while li >= 0 {
        let entry = c.loop_stack[li]; li -= 1;
        if p.nodes[entry.node].kind != N_DEFER { continue; }
        var function_node = c.function_node;
        while function_node >= 0 {
            if entry.function_node == function_node { return true; }
            if p.nodes[function_node].kind != N_FUNCTION_VALUE || p.nodes[function_node].symbol < 0 { break; }
            function_node = p.symbols[p.nodes[function_node].symbol].owner;
        }
    }
    return false;
}
// A use of a local in a defer body, in a function value or a nested
// function written there included: one of what the body names
// (upstream NoteDeferMention), recorded for each body of the local's
// function the use is lexically in.
fn check_defer_mention(p: Program&, c: Checker&, symbol: i64) {
    if symbol < 0 || c.function_node < 0 { return; }
    let s = p.symbols[symbol];
    if s.owner < 0 || (s.flags & (S_GLOBAL | S_FUNCTION | S_TYPE)) != 0 { return; }
    var lexical = false; var function_node = c.function_node;
    while function_node >= 0 && p.nodes[function_node].symbol >= 0 {
        if function_node == s.owner { lexical = true; break; }
        function_node = p.symbols[p.nodes[function_node].symbol].owner;
    }
    if !lexical { return; }
    var li = c.loop_count - 1;
    while li >= 0 {
        let entry = c.loop_stack[li]; li -= 1;
        if p.nodes[entry.node].kind != N_DEFER || entry.function_node != s.owner { continue; }
        var mentions = c.defer_mentions; var seen = false;
        for index in 0..mentions.count / 2 {
            if check_list_at(c, mentions, 2 * index) == entry.node && check_list_at(c, mentions, 2 * index + 1) == symbol { seen = true; break; }
        }
        if !seen { check_list_push(c, mentions, entry.node); check_list_push(c, mentions, symbol); c.defer_mentions = mentions; }
    }
}
// The functions a checked body calls, nested declarations aside: direct
// calls and dispatch targets.
fn check_body_callees(p: Program&, root: i64, out: i64[>..]&) {
    var work: i64[>..] = [root];
    while work.len > 0 {
        let id = work.pop(); if id < 0 { continue; }
        let n = p.nodes[id];
        if id != root && n.next >= 0 { work.push(n.next); }
        if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_PATTERN { continue; }
        if n.kind == N_CALL && (n.flags & F_DISPATCH) != 0 {
            var arm = n.third;
            while arm >= 0 {
                let symbol = p.nodes[arm].symbol;
                if symbol >= 0 && (p.symbols[symbol].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && p.symbols[symbol].node >= 0 { out.push(p.symbols[symbol].node); }
                arm = p.nodes[arm].next;
            }
        } else if n.kind == N_CALL && n.symbol >= 0 && (p.symbols[n.symbol].flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION && p.symbols[n.symbol].node >= 0 {
            out.push(p.symbols[n.symbol].node);
        }
        for child in [n.first, n.left, n.right, n.third] { if child >= 0 { work.push(child); } }
    }
}
// Checked once every function is (upstream TypeCheck::CheckDefers): what a
// defer body calls, and what it names of its function's result.
//
// A body runs on the propagation path of a `return ... from`, in the
// epilogue of a frame the return passes through, while the return is in
// flight (§7.9). Long-distance return machinery running then would disturb
// it: a site, a frame one passes through (c.needs) or a catch (which calls
// one of those), or a function calling any of them, transitively. A site
// written in the body itself was rejected as it was checked.
//
// A local the function returns by name in a nonfixed result position is
// built at its result destination (§7.3): after `return x` its bytes are the
// caller's value and its count is recorded. The body may not name it at all,
// reads included: what it names itself, function values and nested
// functions written in it included (check_defer_mention), or what a
// function it calls names of the variables outside it (captures).
fn check_defers(p: Program&, c: Checker&) {
    if c.defers.count == 0 { return; }
    let count = p.nodes.len;
    var via: i64[>..] = []; via.resize(count, -1);
    var functions: i64[>..] = []; var edge_start: i64[>..] = []; var edges: i64[>..] = [];
    for n, id in p.nodes {
        if n.kind != N_FUNCTION && n.kind != N_FUNCTION_VALUE || (n.flags & (F_CHECKED | F_GENERIC)) != F_CHECKED || n.right < 0 { continue; }
        functions.push(id); edge_start.push(edges.len); check_body_callees(p, n.right, edges);
    }
    edge_start.push(edges.len);
    for need in c.needs { if need.function_node >= 0 && need.function_node < count { via[need.function_node] = need.function_node; } }
    var changed = true;
    while changed {
        changed = false;
        for function_node, index in functions {
            if via[function_node] >= 0 { continue; }
            for at in edge_start[index]..edge_start[index + 1] {
                if via[edges[at]] >= 0 { via[function_node] = edges[at]; changed = true; break; }
            }
        }
    }
    var defers = c.defers; var mentions = c.defer_mentions; var done: i64[>..] = [];
    for pair in 0..defers.count / 2 {
        let function_node = check_list_at(c, defers, 2 * pair + 1);
        var repeated = false; for old in done { if old == function_node { repeated = true; break; } }
        if repeated || p.nodes[function_node].right < 0 { continue; }
        done.push(function_node);
        // The locals returned by name in nonfixed result positions.
        var named: i64[>..] = [];
        if p.nodes[function_node].kind == N_FUNCTION && p.nodes[function_node].type_id >= 0 {
            var symbols: i64[>..] = []; var ordinals: i64[>..] = [];
            life_named_results_of(p, function_node, false, symbols, ordinals);
            let result_type = p.types[p.nodes[function_node].type_id].element;
            for symbol, index in symbols {
                var ty = result_type;
                if ty >= 0 && p.types[ty].kind == TY_TUPLE {
                    ty = -1; var field = p.types[result_type].first;
                    for skip in 0..ordinals[index] { if field >= 0 { field = p.nodes[field].next; } }
                    if field >= 0 { ty = p.nodes[field].type_id; }
                }
                if ty >= 0 && check_size_class(p, ty, 0) != 0 { named.push(symbol); }
            }
        }
        // Each defer statement of the body as it now stands.
        var work: i64[>..] = [p.nodes[function_node].right]; let root = p.nodes[function_node].right;
        while work.len > 0 {
            let id = work.pop(); if id < 0 { continue; }
            let n = p.nodes[id];
            if id != root && n.next >= 0 { work.push(n.next); }
            if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_IMPORT || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS || n.kind == N_PATTERN { continue; }
            for child in [n.first, n.left, n.right, n.third] { if child >= 0 { work.push(child); } }
            if n.kind != N_DEFER { continue; }
            var callees: i64[>..] = []; check_body_callees(p, n.right, callees);
            var message: u8[>..] = [];
            for callee in callees {
                if via[callee] < 0 { continue; }
                message.append("defer body calls "); render_nominal_name(p, callee, message); message.append(", which");
                var step = callee;
                while via[step] != step { message.append(" calls "); render_nominal_name(p, via[step], message); message.append(", which"); step = via[step]; }
                message.append(" uses a long-distance return (a `return ... from` site, a frame one passes through, or a catch, §7.9): a defer body runs while such a return may be in flight (§6.6)");
                break;
            }
            if message.len == 0 && named.len > 0 {
                for index in 0..mentions.count / 2 {
                    if check_list_at(c, mentions, 2 * index) != id { continue; }
                    let symbol = check_list_at(c, mentions, 2 * index + 1);
                    for local in named {
                        if local != symbol { continue; }
                        message.append("defer body names "); message.append(token_text(p, p.symbols[local].name_token)); message.append(", which ");
                        render_nominal_name(p, function_node, message);
                        message.append(" returns by name and so builds at its destination (§7.3): a defer runs after the value is complete (§6.6)");
                        break;
                    }
                    if message.len > 0 { break; }
                }
            }
            if message.len == 0 && named.len > 0 {
                for callee in callees {
                    // The variables outside its activation the callee names,
                    // through what it calls in turn.
                    var reached: i64[>..] = [callee]; var at = 0; var found = -1;
                    while at < reached.len && found < 0 {
                        let current = reached[at]; at += 1;
                        var capture = node_captures(p, current);
                        while capture >= 0 && found < 0 {
                            for local in named { if p.nodes[capture].symbol == local { found = local; } }
                            capture = p.nodes[capture].next;
                        }
                        if p.nodes[current].right < 0 { continue; }
                        var next: i64[>..] = []; check_body_callees(p, p.nodes[current].right, next);
                        for item in next {
                            var seen = false; for old in reached { if old == item { seen = true; break; } }
                            if !seen { reached.push(item); }
                        }
                    }
                    if found < 0 { continue; }
                    message.append("defer body calls "); render_nominal_name(p, callee, message); message.append(", which names ");
                    message.append(token_text(p, p.symbols[found].name_token)); message.append(", which ");
                    render_nominal_name(p, function_node, message);
                    message.append(" returns by name and so builds at its destination (§7.3): a defer runs after the value is complete (§6.6)");
                    break;
                }
            }
            if message.len > 0 { diagnose(p, n.token, message); }
        }
    }
}

fn check_name_literal(p: Program&, token: i64) -> i64 {
    var text = p.tokens[token]; text.kind = T_STRLIT as u8; text.text_start = text.start; text.text_len = text.end - text.start;
    let tid = p.tokens.len; p.tokens.push(text);
    let id = new_node(p, N_STRING, tid); p.nodes[id].type_id = TYPE_STRING as i32;
    return id;
}
fn check_expansion_type(p: Program&, node: i64, type_id: i64) {
    let n = p.nodes[node];
    if type_id < 0 || n.first >= 0 || (n.flags & F_VARIABLE_MODE) != 0 && p.types[type_id].kind != TY_ENUM {
        p.nodes[node].type_id = -1; set_node_expansion_binding(p, node, -3); return;
    }
    var result = type_id;
    if (n.flags & TF_CONST) != 0 { result = check_const_type(p, result); }
    if (n.flags & F_VARIABLE_MODE) != 0 { var qualified = p.types[result]; qualified.flags |= F_VARIABLE_MODE; result = add_type(p, qualified); }
    p.nodes[node].type_id = result as i32; set_node_expansion_binding(p, node, -1);
}
recursive fn check_expand_replace(p: Program&, node: i64, binding: i64, value: i64, accessor: i64, actual: i64, type_id: i64, owner: i64, pattern: bool = false) {
    if node < 0 { return; }
    let n = p.nodes[node];
    if accessor >= 0 && n.first >= 0 && node_expansion_binding(p, n.first) == accessor && expansion_query(p, node) == 1 {
        // has_default<A> keeps the field A stands for, as an accessor member does.
        p.nodes[n.first] = Node { kind: N_MEMBER as i32, token: actual as i32, next: p.nodes[n.first].next, aux: owner as i32 };
        return;
    }
    let bound = node_expansion_binding(p, node);
    if bound == binding && binding >= 0 {
        if n.kind == N_NAME {
            if value >= 0 { let next = n.next; node_copy(p, node, value); p.nodes[node].next = next; return; }
            set_node_expansion_binding(p, node, -2);
        } else if n.kind == N_TYPE_NAME && accessor < 0 { check_expansion_type(p, node, type_id); }
    }
    if bound == accessor && accessor >= 0 {
        if type_id < 0 {
            if n.kind == N_MEMBER || n.kind == N_BINDING { p.nodes[node].token = actual as i32; p.nodes[node].aux = owner as i32; set_node_expansion_binding(p, node, -1); }
            else if n.kind == N_TYPE_NAME { p.nodes[node].type_id = -1; set_node_expansion_binding(p, node, -3); }
            else if n.kind == N_NAME { set_node_expansion_binding(p, node, -2); }
        } else if n.kind == N_TYPE_NAME { check_expansion_type(p, node, type_id); }
        else if n.kind == N_NAME {
            if pattern { p.nodes[node].token = actual as i32; p.nodes[node].type_id = type_id as i32; set_node_expansion_binding(p, node, -1); }
            else if p.types[type_id].declaration >= 0 && p.nodes[p.types[type_id].declaration].kind == N_VARIANT && p.nodes[p.types[type_id].declaration].first < 0 {
                p.nodes[node] = Node { flags: F_CHECKED, kind: N_RECORD as i32, token: n.token, next: n.next,
                                type_id: type_id as i32, symbol: p.types[type_id].declaration as i32 };
            } else { set_node_expansion_binding(p, node, -2); }
        }
    }
    if n.kind == N_IMPORT { return; }
    var child = n.first;
    while child >= 0 { let next = p.nodes[child].next; check_expand_replace(p, child, binding, value, accessor, actual, type_id, owner, n.kind == N_PATTERN); child = next; }
    for first in [n.left, n.right, n.third] {
        var part = first;
        while part >= 0 { let next = p.nodes[part].next; check_expand_replace(p, part, binding, value, accessor, actual, type_id, owner); part = next; }
    }
}
fn check_expansion_integer(p: Program&, c: Checker&, node: i64) -> bool {
    var work = CheckList {}; var visited = CheckList {}; check_list_push(c, work, node); var work_index = 0;
    while work_index < work.count {
        let id = check_list_at(c, work, work_index); work_index += 1;
        if id < 0 { return false; }
        var seen = false; for index in 0..visited.count { if check_list_at(c, visited, index) == id { seen = true; break; } }
        if seen { continue; } check_list_push(c, visited, id);
        let n = p.nodes[id];
        if n.kind == N_INTEGER { continue; }
        if n.kind == N_NAME {
            var symbol: i64 = n.symbol; if symbol < 0 { symbol = check_lookup_name(p, c, id); }
            if symbol < 0 || (p.symbols[symbol].flags & (S_GLOBAL | S_MUTABLE)) != S_GLOBAL { return false; }
            let declaration = p.symbols[symbol].node;
            if declaration < 0 || p.nodes[declaration].kind != N_VARIABLE { return false; }
            let annotation = p.nodes[declaration].left;
            if annotation >= 0 && !check_integer(check_numeric_value_type(p, check_resolve_type(p, c, annotation))) { return false; }
            check_list_push(c, work, p.nodes[declaration].right); continue;
        }
        if n.kind == N_UNARY && (n.integer == T_MINUS || n.integer == T_BITNOT) { check_list_push(c, work, n.left); continue; }
        if n.kind == N_BINARY && (n.integer == T_PLUS || n.integer == T_MINUS || n.integer == T_MUL || n.integer == T_DIV || n.integer == T_MOD || n.integer == T_BITAND || n.integer == T_BITOR || n.integer == T_XOR || n.integer == T_SHL || n.integer == T_SHR) {
            check_list_push(c, work, n.left); check_list_push(c, work, n.right); continue;
        }
        if n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 && check_integer(check_numeric_value_type(p, check_resolve_type(p, c, n.right))) { check_list_push(c, work, n.left); continue; }
        if n.kind == N_MEMBER && (token_is(p, n.token, "len") || token_is(p, n.token, "cap")) { continue; }
        if n.kind == N_CALL && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 && (p.symbols[n.symbol].index == 21 || p.symbols[n.symbol].index == 22) { continue; }
        return false;
    }
    return true;
}
fn check_expansion_fixed(p: Program&, value: i64, type_id: i64, token: i64) -> i64 {
    let result = new_node(p, N_CAST, token); p.nodes[result].left = value as i32;
    p.nodes[result].right = operation_type(p, type_id, token) as i32; p.nodes[result].flags = F_SYNTHETIC;
    return result;
}
// The constant a const for source entry or, with condition, a const if
// operand is, as a literal node: an adaptable or typed integer, a float, a
// bool or a string.
recursive fn check_expansion_constant(p: Program&, c: Checker&, node: i64, visiting: CheckList&, condition: bool = false) -> i64 {
    if node < 0 { return -1; }
    let n = p.nodes[node]; var bindings = CheckList {};
    if n.kind == N_NAME {
        var symbol: i64 = n.symbol; if symbol < 0 { symbol = check_lookup_name(p, c, node); }
        if symbol >= 0 && (p.symbols[symbol].flags & (S_GLOBAL | S_MUTABLE)) == S_GLOBAL {
            let declaration = p.symbols[symbol].node;
            if declaration >= 0 && p.nodes[declaration].kind == N_VARIABLE && check_list_count(p, p.nodes[declaration].right) == 1 {
                for index in 0..visiting.count {
                    if check_list_at(c, visiting, index) == symbol {
                        if condition { diagnose(p, n.token, "cycle in const if condition constant initializer"); }
                        else { diagnose(p, n.token, "cycle in const for constant initializer"); }
                        return -1;
                    }
                }
                check_list_push(c, visiting, symbol);
                let value = check_expansion_constant(p, c, p.nodes[declaration].right, visiting, condition); if value < 0 { return -1; }
                let written = p.nodes[declaration].left;
                if written < 0 { return value; }
                let ty = check_numeric_value_type(p, check_resolve_type(p, c, written));
                let v = p.nodes[value];
                if check_float(ty) && (v.kind == N_INTEGER || v.kind == N_FLOAT) {
                    let f = new_node(p, N_FLOAT, n.token); var number = 0.0;
                    if v.kind == N_FLOAT { number = node_float(v); }
                    if v.kind == N_INTEGER { if (v.flags & F_UNSIGNED) != 0 { number = (v.integer as! u64) as f64; } else { number = v.integer as f64; } }
                    if ty == TYPE_F32 {
                        if v.kind == N_INTEGER { if (v.flags & F_UNSIGNED) != 0 { number = ((v.integer as! u64) as f32) as f64; } else { number = (v.integer as f32) as f64; } }
                        else { number = (number as! f32) as f64; }
                    }
                    set_node_float(p.nodes[f], number); return check_expansion_fixed(p, f, ty, n.token);
                }
                if check_integer(ty) && v.kind == N_INTEGER { return check_expansion_fixed(p, value, ty, n.token); }
                return value;
            }
        }
    }
    if n.kind == N_BOOL || n.kind == N_FLOAT || n.kind == N_STRING { return check_clone(p, c, node, bindings); }
    if n.kind == N_UNARY && n.integer == T_MINUS && p.nodes[n.left].kind == N_FLOAT {
        let value = new_node(p, N_FLOAT, n.token); set_node_float(p.nodes[value], -node_float(p.nodes[n.left])); return value;
    }
    if n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 {
        let value = check_expansion_constant(p, c, n.left, visiting, condition);
        let ty = check_resolve_type(p, c, n.right);
        if value >= 0 && ty >= 0 { return check_expansion_fixed(p, value, ty, n.token); }
    }
    var constant = CheckConstant {};
    if check_expansion_integer(p, c, node) { constant = check_constant(p, c, node, 0); }
    if constant.valid {
        let complement = check_complement_input(p, c, node);
        if complement.valid {
            let input = new_node(p, N_INTEGER, n.token); p.nodes[input].integer = complement.value;
            let value = new_node(p, N_UNARY, n.token); p.nodes[value].integer = T_BITNOT; p.nodes[value].left = input as i32; return value;
        }
        let value = new_node(p, N_INTEGER, n.token); p.nodes[value].integer = constant.value;
        if constant.type_id == TYPE_U64 && constant.value < 0 { p.nodes[value].flags |= F_UNSIGNED; }
        if !constant.literal { return check_expansion_fixed(p, value, constant.type_id, n.token); }
        return value;
    }
    if condition { diagnose(p, n.token, "const if condition requires a scalar or string constant, or supported integer constant expression"); }
    else { diagnose(p, n.token, "const for source requires a scalar or string constant or supported integer computation"); }
    return -1;
}
// The kind of a constant check_expansion_constant gives: 1 an integer, 2 a
// float, 3 a bool, 4 a string.
fn check_const_kind(p: Program&, value: i64) -> i64 {
    var n = p.nodes[value];
    if n.kind == N_CAST { n = p.nodes[n.left]; }
    if n.kind == N_FLOAT { return 2; }
    if n.kind == N_BOOL { return 3; }
    if n.kind == N_STRING { return 4; }
    return 1;
}
fn check_const_kind_name(kind: i64) -> u8[:] {
    if kind == 2 { return "a float"; }
    if kind == 3 { return "a bool"; }
    if kind == 4 { return "a string"; }
    return "an integer";
}
// A const if condition as written, for diagnostics; substituted bindings
// show their constants (upstream ExprStr).
recursive fn check_const_condition_text(p: Program&, node: i64, out: u8[>..]&, depth: i64 = 0) {
    if node < 0 || depth > 32 { return; }
    let n = p.nodes[node];
    if n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 { check_const_condition_text(p, n.left, out, depth + 1); }
    else if n.kind == N_INTEGER { out.format(n.integer); }
    else if n.kind == N_STRING {
        let t = p.tokens[n.token];
        out.push('"'); out.append(p.text[t.text_start..t.text_start + t.text_len]); out.push('"');
    } else if n.kind == N_UNARY { out.append(token_text(p, n.token)); check_const_condition_text(p, n.left, out, depth + 1); }
    else if n.kind == N_BINARY {
        check_const_condition_text(p, n.left, out, depth + 1); out.push(' '); out.append(token_text(p, n.token)); out.push(' ');
        check_const_condition_text(p, n.right, out, depth + 1);
    } else if n.kind == N_MEMBER { check_const_condition_text(p, n.left, out, depth + 1); out.push('.'); out.append(token_text(p, n.token)); }
    else if n.kind == N_CALL { check_const_condition_text(p, n.left, out, depth + 1); out.append("()"); }
    else { out.append(token_text(p, n.token)); }
}
// The names a const if condition reads, checked where it is written: a
// local, a type parameter or a nested function of the name is no constant
// (upstream ConstName). Operands are walked as constant arithmetic takes them.
recursive fn check_const_condition_names(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return true; }
    let n = p.nodes[node];
    if n.kind == N_UNARY { return check_const_condition_names(p, c, n.left, depth + 1); }
    if n.kind == N_BINARY { return check_const_condition_names(p, c, n.left, depth + 1) && check_const_condition_names(p, c, n.right, depth + 1); }
    if n.kind == N_MEMBER && n.left >= 0 && p.nodes[n.left].kind == N_NAME { return check_const_condition_names(p, c, n.left, depth + 1); }
    if n.kind != N_NAME || expansion_query(p, node) != 0 { return true; }
    if node_expansion_binding(p, node) == -2 { diagnose(p, n.token, "const for binding is not a value or callable function"); return false; }
    let symbol = check_lookup_name(p, c, node); if symbol < 0 { return true; }
    let s = p.symbols[symbol]; var kind: const u8[:] = "";
    if (s.flags & S_TYPE) != 0 {
        if s.node >= 0 && p.nodes[s.node].kind == N_TYPE_PARAM { kind = "type parameter"; }
    } else if (s.flags & S_FUNCTION) != 0 {
        if s.scope > 0 && c.scopes[s.scope].namespace_node < 0 { kind = "nested function"; }
    } else if (s.flags & S_GLOBAL) == 0 && s.node >= 0 &&
              (p.nodes[s.node].kind == N_VARIABLE || p.nodes[s.node].kind == N_PARAM || p.nodes[s.node].kind == N_BINDING) {
        kind = "local variable";
    }
    if kind.len == 0 { return true; }
    var message: u8[>..] = []; message.append("const if condition "); message.append(token_text(p, n.token));
    message.append(" names a "); message.append(kind); message.append(", not a constant");
    diagnose(p, n.token, message); return false;
}
// A same<T1, T2> operand, resolved in this specialization and required to be
// concrete; -1 once diagnosed.
fn check_const_query_type(p: Program&, c: Checker&, query: i64, syntax: i64) -> i64 {
    let errors = p.diagnostics.len; let type_id = check_resolve_type(p, c, syntax);
    if type_id < 0 {
        if p.diagnostics.len == errors { diagnose(p, p.nodes[query].token, "same requires two valid types"); }
        return -1;
    }
    if check_has_generic(p, type_id, 0) {
        var message: u8[>..] = []; message.append("same requires concrete types, got "); render_type_name(p, type_id, message);
        diagnose(p, p.nodes[query].token, message); return -1;
    }
    return type_id;
}
// A query's value (upstream ConstQueryValue): has_default<A> is whether A's
// field declaration has a written default, which is not evaluated; same<T1,
// T2> compares two types by the checker's type identity. 1 true, 0 false,
// -1 once diagnosed.
fn check_const_query(p: Program&, c: Checker&, node: i64, query: i64) -> i64 {
    let argument = p.nodes[node].first; let a = p.nodes[argument];
    if query == 1 {
        if a.kind != N_MEMBER || a.aux < 0 {
            var message: u8[>..] = []; message.append("has_default<"); message.append(token_text(p, a.token));
            message.append("> requires "); message.append(token_text(p, a.token)); message.append(" to be a fields<T> accessor binding in scope");
            diagnose(p, a.token, message); return -1;
        }
        var field = p.types[a.aux].first;
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 && same_name(p, p.nodes[field].token, a.token) {
                if p.nodes[field].right >= 0 { return 1; }
                return 0;
            }
            field = p.nodes[field].next;
        }
        diagnose(p, a.token, "internal: has_default of an unknown field"); return -1;
    }
    let left = check_const_query_type(p, c, node, argument); if left < 0 { return -1; }
    let right = check_const_query_type(p, c, node, a.next); if right < 0 { return -1; }
    if check_same_type(p, left, right) { return 1; }
    return 0;
}
// A const if operand's constant: a query's bool, or the literal node
// check_expansion_constant gives; -1 once diagnosed.
fn check_const_operand(p: Program&, c: Checker&, node: i64) -> i64 {
    let query = expansion_query(p, node);
    if query != 0 {
        let value = check_const_query(p, c, node, query); if value < 0 { return -1; }
        return operation_bool(p, value == 1, p.nodes[node].token);
    }
    if !check_const_condition_names(p, c, node) { return -1; }
    var visiting = CheckList {}; let value = check_expansion_constant(p, c, node, visiting, true);
    // A named constant relies on keeping its initializer's value.
    if value >= 0 { check_constant_names(p, c, node); }
    return value;
}
fn check_const_float_type(p: Program&, c: Checker&, value: i64) -> i64 {
    let n = p.nodes[value];
    if n.kind == N_CAST { return check_numeric_value_type(p, check_resolve_type(p, c, n.right)); }
    return -1;
}
recursive fn check_const_float(p: Program&, c: Checker&, value: i64) -> f64 {
    let n = p.nodes[value];
    if n.kind == N_CAST {
        let ty = check_numeric_value_type(p, check_resolve_type(p, c, n.right));
        let v = check_const_float(p, c, n.left);
        if ty == TYPE_F32 { return (v as f32) as f64; }
        return v;
    }
    if n.kind == N_FLOAT { return node_float(n); }
    let constant = check_constant(p, c, value, 0);
    if constant.type_id == TYPE_U64 { return (constant.value as! u64) as f64; }
    return constant.value as f64;
}
// A comparison in a const if condition: two constants of one kind (upstream
// ConstComparison). Integers unify as constant arithmetic unifies them:
// equal types stay, a literal adapts to the other's type and must fit it,
// and the comparison is signed or unsigned per that type. An integer beside
// a float converts; bools and strings take == and != only.
fn check_const_comparison(p: Program&, c: Checker&, node: i64) -> i64 {
    let n = p.nodes[node]; let op = n.integer;
    if !check_const_condition_names(p, c, n.left) || !check_const_condition_names(p, c, n.right) { return -1; }
    let left = check_const_operand(p, c, n.left); if left < 0 { return -1; }
    let right = check_const_operand(p, c, n.right); if right < 0 { return -1; }
    let lk = check_const_kind(p, left); let rk = check_const_kind(p, right);
    var order = 0;
    if lk == 1 && rk == 1 {
        var a = check_constant(p, c, left, 0); var b = check_constant(p, c, right, 0);
        if !a.valid || !b.valid { diagnose(p, n.token, "const if condition requires a scalar or string constant, or supported integer constant expression"); return -1; }
        var type_id = a.type_id;
        if a.type_id != b.type_id {
            if a.literal && b.literal {
                if a.type_id == TYPE_I64 && a.value < 0 || b.type_id == TYPE_I64 && b.value < 0 {
                    diagnose(p, n.token, "constant operands have no common type (one is above i64.max, the other negative)"); return -1;
                }
                type_id = TYPE_U64;
            } else if a.literal || b.literal {
                var adapted = false;
                if b.literal {
                    type_id = a.type_id;
                    let w = check_width_constant(p, c, n.right, type_id);
                    if w.valid { b.value = w.value; b.type_id = type_id; adapted = true; }
                    else if check_constant_fits(b, type_id) { adapted = true; }
                } else {
                    type_id = b.type_id;
                    let w = check_width_constant(p, c, n.left, type_id);
                    if w.valid { a.value = w.value; a.type_id = type_id; adapted = true; }
                    else if check_constant_fits(a, type_id) { adapted = true; }
                }
                if !adapted {
                    var constant = a; if b.literal { constant = b; }
                    var message: u8[>..] = []; message.append("constant "); message.format(constant.value); message.append(" does not fit "); render_type_name(p, type_id, message);
                    diagnose(p, n.token, message); return -1;
                }
            } else {
                let ab = check_integer_bits(a.type_id); let bb = check_integer_bits(b.type_id);
                if ab < bb && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(b.type_id)) { type_id = b.type_id; }
                else if bb < ab && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(a.type_id)) { type_id = a.type_id; }
                else {
                    var message: u8[>..] = []; message.append("operands of "); message.append(token_text(p, n.token)); message.append(" have no common type: ");
                    render_type_name(p, a.type_id, message); message.append(" and "); render_type_name(p, b.type_id, message);
                    message.append(" (convert one with `as`)"); diagnose(p, n.token, message); return -1;
                }
            }
        }
        if check_unsigned(type_id) {
            let x = a.value as! u64; let y = b.value as! u64;
            if x < y { order = -1; } else if x > y { order = 1; }
        } else if a.value < b.value { order = -1; } else if a.value > b.value { order = 1; }
    } else if lk == 2 || rk == 2 {
        if lk > 2 || rk > 2 {
            var other = lk; if lk == 2 { other = rk; }
            var message: u8[>..] = []; message.append("const if condition compares a float with "); message.append(check_const_kind_name(other));
            diagnose(p, n.token, message); return -1;
        }
        var x = check_const_float(p, c, left); var y = check_const_float(p, c, right);
        let lt = check_const_float_type(p, c, left); let rt = check_const_float_type(p, c, right);
        if lt == TYPE_F32 && (rt == TYPE_F32 || rt < 0) || rt == TYPE_F32 && (lt == TYPE_F32 || lt < 0) {
            x = (x as f32) as f64; y = (y as f32) as f64;
        }
        if x < y { order = -1; } else if x > y { order = 1; }
    } else {
        if lk != rk {
            var message: u8[>..] = []; message.append("const if condition compares "); message.append(check_const_kind_name(lk));
            message.append(" with "); message.append(check_const_kind_name(rk)); diagnose(p, n.token, message); return -1;
        }
        if op != T_EQ && op != T_NEQ {
            if lk == 3 { diagnose(p, n.token, "bool constants compare with == and != only in a const if condition"); }
            else { diagnose(p, n.token, "string constants compare with == and != only in a const if condition"); }
            return -1;
        }
        var equal = false;
        if lk == 3 { equal = (p.nodes[left].integer != 0) == (p.nodes[right].integer != 0); }
        else {
            let x = p.tokens[p.nodes[left].token]; let y = p.tokens[p.nodes[right].token];
            equal = same_bytes(p.text[x.text_start..x.text_start + x.text_len], p.text[y.text_start..y.text_start + y.text_len]);
        }
        if !equal { order = 1; }
    }
    var truth = false;
    if op == T_EQ { truth = order == 0; }
    else if op == T_NEQ { truth = order != 0; }
    else if op == T_LT { truth = order < 0; }
    else if op == T_LTEQ { truth = order <= 0; }
    else if op == T_GT { truth = order > 0; }
    else { truth = order >= 0; }
    if truth { return 1; }
    return 0;
}
// A const if condition's value in this specialization (upstream
// ConstCondition): bool constants and queries, `!`, `&&` and `||` over
// conditions, both operands validated, and comparisons of constants.
// Anything else is an error, never a runtime branch. 1 true, 0 false, -1
// once diagnosed.
recursive fn check_const_condition(p: Program&, c: Checker&, node: i64) -> i64 {
    if node < 0 { return -1; }
    let n = p.nodes[node];
    if n.kind == N_BOOL {
        if n.integer != 0 { return 1; }
        return 0;
    }
    let query = expansion_query(p, node);
    if query != 0 { return check_const_query(p, c, node, query); }
    if n.kind == N_UNARY && n.integer == T_NOT {
        let value = check_const_condition(p, c, n.left); if value < 0 { return -1; }
        return 1 - value;
    }
    if n.kind == N_BINARY && (n.integer == T_ANDAND || n.integer == T_OROR) {
        let left = check_const_condition(p, c, n.left); if left < 0 { return -1; }
        let right = check_const_condition(p, c, n.right); if right < 0 { return -1; }
        if n.integer == T_ANDAND { return left & right; }
        return left | right;
    }
    if n.kind == N_BINARY && (n.integer == T_EQ || n.integer == T_NEQ || n.integer == T_LT || n.integer == T_LTEQ || n.integer == T_GT || n.integer == T_GTEQ) {
        return check_const_comparison(p, c, node);
    }
    if n.kind == N_NAME || n.kind == N_INTEGER || n.kind == N_FLOAT || n.kind == N_STRING || n.kind == N_UNARY || n.kind == N_BINARY || n.kind == N_CAST && (n.flags & F_SYNTHETIC) != 0 {
        let value = check_const_operand(p, c, node); if value < 0 { return -1; }
        let kind = check_const_kind(p, value);
        if kind == 3 {
            if p.nodes[value].integer != 0 { return 1; }
            return 0;
        }
        var message: u8[>..] = []; message.append("const if condition requires a bool, not "); message.append(check_const_kind_name(kind)); message.append(": ");
        check_const_condition_text(p, node, message); diagnose(p, n.token, message); return -1;
    }
    var message: u8[>..] = []; message.append("const if condition requires a constant: "); check_const_condition_text(p, node, message); message.append(" is not one");
    diagnose(p, n.token, message); return -1;
}
// The fragments a const if supplies in this specialization (upstream
// SelectBranch): the first branch whose condition holds, else the final
// else's, else -1 for none; -2 once a condition is diagnosed. A branch not
// chosen is never checked.
fn check_const_select(p: Program&, c: Checker&, node: i64) -> i64 {
    var at = node;
    while at >= 0 && p.nodes[at].kind == N_CONST_IF {
        let value = check_const_condition(p, c, p.nodes[at].left);
        if value < 0 { return -2; }
        if value == 1 { return p.nodes[at].right; }
        at = p.nodes[at].third;
    }
    return at;
}
recursive fn check_expand_const_for(p: Program&, c: Checker&, node: i64) -> i64 {
    let n = p.nodes[node]; let body = p.nodes[n.right];
    let result = new_node(p, body.kind, n.token);
    p.nodes[result].flags = body.flags & ~F_HAS_EXTRA;
    let first_binding = n.first; var second_binding = -1;
    if first_binding >= 0 { second_binding = p.nodes[first_binding].next; }
    if first_binding < 0 { diagnose(p, n.token, "const for has no binding"); return result; }
    var entries = CheckList {}; var owner = -1;
    if n.integer == 0 || n.integer == 2 {
        var entry = n.left;
        while entry >= 0 { check_list_push(c, entries, entry); entry = p.nodes[entry].next; }
    } else {
        let type_id = check_resolve_type(p, c, n.left);
        if type_id < 0 { return result; }
        owner = type_id;
        check_layout_nominal(p, c, type_id);
        if n.integer == 1 && p.types[type_id].kind != TY_STRUCT || n.integer == 3 && p.types[type_id].kind != TY_ENUM {
            diagnose(p, n.token, "reflection source has the wrong nominal type"); return result;
        }
        var field = p.types[type_id].first;
        while field >= 0 {
            if (p.nodes[field].flags & F_PAD) == 0 { check_list_push(c, entries, field); }
            field = p.nodes[field].next;
        }
    }
    if c.expansion_nodes > p.expansion_limit { return result; }
    for entry_index in 0..entries.count { let entry = check_list_at(c, entries, entry_index);
        var bindings = CheckList {}; var value = -1; var accessor = -1; var actual = -1; var ty = -1;
        if n.integer == 0 {
            check_constant_names(p, c, entry);
            var visiting = CheckList {}; value = check_expansion_constant(p, c, entry, visiting);
            if value < 0 { continue; }
        } else if n.integer == 2 { ty = check_resolve_type(p, c, entry); }
        else {
            value = check_name_literal(p, p.nodes[entry].token); actual = p.nodes[entry].token;
            if second_binding < 0 { diagnose(p, n.token, "reflection expansion requires name and accessor bindings"); continue; }
            accessor = node_expansion_binding(p, second_binding);
            if n.integer == 3 { ty = p.nodes[entry].type_id; }
        }
        let was_expanding = c.expanding; c.expanding = true;
        let copy = check_clone(p, c, n.right, bindings); c.expanding = was_expanding;
        if copy < 0 || c.expansion_nodes > p.expansion_limit { break; }
        check_expand_replace(p, copy, node_expansion_binding(p, first_binding), value, accessor, actual, ty, owner);
        if body.kind == N_BLOCK {
            // A marker prevents a jump from crossing an expansion boundary.
            p.nodes[copy].flags |= F_NONLOCAL;
            append_child(p, result, copy);
        } else {
            var child = p.nodes[copy].first;
            while child >= 0 { let next = p.nodes[child].next; p.nodes[child].next = -1; append_child(p, result, child); child = next; }
        }
    }
    return result;
}
recursive fn check_expand_children(p: Program&, c: Checker&, node: i64) {
    var first = -1; var last = -1; var child = p.nodes[node].first;
    while child >= 0 {
        let next = p.nodes[child].next; var expansion = -1;
        if p.nodes[child].kind == N_CONST_IF {
            // The chosen branch's entries or arms join the list in place.
            expansion = check_const_select(p, c, child);
            if expansion >= 0 { check_expand_children(p, c, expansion); }
        } else if p.nodes[child].kind == N_CONST_FOR {
            expansion = check_expand_const_for(p, c, child);
            if p.nodes[expansion].kind != N_BLOCK { check_expand_children(p, c, expansion); }
        } else {
            p.nodes[child].next = -1;
            if first < 0 { first = child; } else { p.nodes[last].next = child; }
            last = child;
        }
        if expansion >= 0 {
            var item = p.nodes[expansion].first;
            while item >= 0 {
                let after = p.nodes[item].next; p.nodes[item].next = -1;
                if first < 0 { first = item; } else { p.nodes[last].next = item; }
                last = item; item = after;
            }
        }
        child = next;
    }
    p.nodes[node].first = first as i32; p.nodes[node].last = last as i32;
}
// A const for or const if in a statement list: its instances, or the chosen
// branch's block, in place. That block is a plain nested scope, not an
// expansion boundary: break, continue and return in it mean what they mean
// in an if's branch. With no branch chosen nothing is supplied.
recursive fn check_const_for(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let next = p.nodes[node].next;
    if p.nodes[node].kind == N_CONST_IF {
        let branch = check_const_select(p, c, node);
        if branch < 0 { p.nodes[node] = Node { kind: N_BLOCK as i32, token: p.nodes[node].token, next: next }; }
        else { node_copy(p, node, branch); p.nodes[node].next = next; }
        if branch == -2 { return -1; }
        return check_expression(p, c, node, expected);
    }
    let expanded = check_expand_const_for(p, c, node);
    node_copy(p, node, expanded); p.nodes[node].next = next;
    return check_expression(p, c, node, expected);
}
fn check_namespace_scope(p: Program&, c: Checker&, token: i64) -> i64 {
    if token < 0 { return 0; }
    let existing = check_namespace_in(p, check_lookup_scope(p, c, token, 0));
    if existing >= 0 && p.symbols[existing].node >= 0 {
        return p.nodes[p.symbols[existing].node].scope as i64;
    }
    let saved_scope = c.scope; let saved_function = c.function_node;
    c.scope = 0; c.function_node = -1;
    let namespace_node = new_node(p, N_NAMESPACE, token); check_declare(p, c, namespace_node, 0);
    check_enter(c, -1); let result = c.scope;
    c.scopes[result].namespace_node = namespace_node; p.nodes[namespace_node].scope = result as i32;
    c.scope = saved_scope; c.function_node = saved_function;
    return result;
}
recursive fn check_top_declarations(p: Program&, c: Checker&, first: i64) {
    var node = first;
    while node >= 0 {
        let n = p.nodes[node];
        if n.kind == N_NAMESPACE {
            if (n.flags & F_REFERENCE) != 0 {
                c.namespace_aliases.push(CheckNamespaceAlias {
                    source: p.tokens[n.token].source, alias_token: n.token, target_token: n.scope,
                });
            } else {
                let scope = check_namespace_scope(p, c, n.token); p.nodes[node].scope = scope as i32;
                if n.first >= 0 {
                    let saved = c.scope; c.scope = scope; check_top_declarations(p, c, n.first); c.scope = saved;
                }
            }
        } else if n.kind == N_EXTERN { check_top_declarations(p, c, n.first); }
        else if n.kind != N_IMPORT && n.kind != N_EMPTY {
            let saved = c.scope; var scope = c.scope;
            if n.scope >= 0 { scope = check_namespace_scope(p, c, n.scope); }
            c.scope = scope;
            if n.kind == N_STRUCT || n.kind == N_ENUM {
                var kind = TY_STRUCT; if n.kind == N_ENUM { kind = TY_ENUM; }
                p.nodes[node].type_id = add_type(p, Type { kind: kind, declaration: node,
                    first: n.first, name_token: n.token }) as i32;
            }
            check_declare(p, c, node, scope); c.scope = saved;
        }
        node = n.next;
    }
}
recursive fn check_alias_names(p: Program&, c: Checker&, node: i64) {
    if node < 0 { return; }
    let n = p.nodes[node];
    if n.kind == N_TYPE_NAME && n.left < 0 && check_primitive_token(p.tokens[n.token].kind) < 0 {
        let symbol = check_lookup_name(p, c, node, S_TYPE);
        if symbol < 0 { diagnose(p, n.token, "unknown type name in alias"); }
        else if p.symbols[symbol].node >= 0 && p.nodes[p.symbols[symbol].node].kind == N_ALIAS { check_alias_declaration(p, c, p.symbols[symbol].node); }
    }
    check_alias_names(p, c, n.first); check_alias_names(p, c, n.left);
    check_alias_names(p, c, n.right); check_alias_names(p, c, n.third); check_alias_names(p, c, n.next);
}
recursive fn check_alias_declaration(p: Program&, c: Checker&, node: i64) {
    let n = p.nodes[node];
    if (n.flags & F_CHECKED) != 0 { diagnose(p, n.token, "cyclic type alias"); return; }
    if (n.flags & F_REACHABLE) != 0 { return; }
    p.nodes[node].flags |= F_CHECKED;
    let saved = c.scope; c.scope = p.symbols[n.symbol].scope;
    check_alias_names(p, c, n.left); c.scope = saved;
    p.nodes[node].flags &= ~F_CHECKED; p.nodes[node].flags |= F_REACHABLE;
}
recursive fn check_qualified_body_types(p: Program&, c: Checker&, node: i64) {
    if node < 0 { return; }
    let n = p.nodes[node]; let saved = c.scope;
    // Only a declared node's scope is a scope ID; a nested function's still
    // holds its namespace token and keeps its enclosing function's scope.
    if (n.kind == N_NAMESPACE && (n.flags & F_REFERENCE) == 0 || (n.kind == N_FUNCTION || n.kind == N_STRUCT || n.kind == N_ENUM) && n.symbol >= 0) && n.scope >= 0 { c.scope = n.scope; }
    if n.kind == N_TYPE_NAME && n.left < 0 {
        let symbol = check_lookup_name(p, c, node, S_TYPE);
        if n.aux > 1 && symbol < 0 { diagnose(p, n.token, "unknown qualified type name"); }
        if symbol >= 0 && p.symbols[symbol].node >= 0 && p.nodes[p.symbols[symbol].node].kind == N_STRUCT && (n.flags & F_VARIABLE_MODE) != 0 {
            diagnose(p, n.token, "variable mode applies only to an enum type");
        }
    }
    if n.kind != N_IMPORT {
        check_qualified_body_types(p, c, n.first); check_qualified_body_types(p, c, n.left);
        check_qualified_body_types(p, c, n.right); check_qualified_body_types(p, c, n.third);
    }
    c.scope = saved; check_qualified_body_types(p, c, n.next);
}

fn check_foreign_return(p: Program&, function_node: i64) -> bool {
    var names: i64[>..] = [p.nodes[function_node].token]; var work: i64[>..] = [p.nodes[function_node].right];
    var at = 0;
    while at < work.len {
        let id = work[at]; at += 1; if id < 0 { continue; }
        let n = p.nodes[id];
        if n.kind == N_FUNCTION { names.push(n.token); }
        if n.kind == N_IMPORT { continue; }
        for child in [n.first, n.left, n.right, n.third, n.next] { if child >= 0 { work.push(child); } }
    }
    for id in work {
        if id < 0 { continue; } let n = p.nodes[id];
        if n.kind != N_RETURN || n.left < 0 { continue; }
        var local = false;
        for name in names { if same_name(p, name, p.nodes[n.left].token) { local = true; break; } }
        if !local { return true; }
    }
    return false;
}

fn check_unreached(p: Program&, c: Checker&, declarations: i64) {
    // A diagnostic-only root is checked with the declared parameter types.
    // Calls discovered here must not make emitted program roots reachable.
    c.in_unreached = true;
    c.unreached_marked.clear();
    for i in 0..declarations {
        let s_node = p.symbols[i].node; if s_node < 0 || p.symbols[i].owner >= 0 { continue; }
        let kind = p.nodes[s_node].kind; let right = p.nodes[s_node].right; let flags = p.nodes[s_node].flags;
        if kind != N_FUNCTION || right < 0 || (flags & (F_GENERIC | F_THREAD | F_CHECKED)) != 0 { continue; }
        if library_node(p, s_node) { continue; }
        if (p.reachable_program || p.c_host) && (flags & F_EXPORT) == 0 { continue; }
        if check_specialization_head(c, s_node) >= 0 { continue; }
        // Signatures were prepared with the declarations; only bodies remain.
        if !check_foreign_return(p, s_node) { check_function(p, c, s_node); }
    }
    // A signature name inferred by a call has no binding in an otherwise
    // uninstantiated function (upstream CheckUnreached).
    for index in 0..c.implicit_types.count {
        let parameter = check_list_at(c, c.implicit_types, index);
        let owner = p.symbols[p.nodes[parameter].symbol].owner;
        if p.nodes[owner].third >= 0 { continue; }
        var argument = p.nodes[owner].first;
        while argument >= 0 && p.nodes[argument].left >= 0 { argument = p.nodes[argument].next; }
        if argument >= 0 { continue; }
        if check_specialization_head(c, owner) < 0 {
            let token = p.nodes[parameter].token;
            var message: u8[>..] = [];
            message.append("unknown type: "); message.append(token_text(p, token));
            diagnose(p, token, message);
        }
    }
    c.in_unreached = false;
    for id in c.unreached_marked { p.nodes[id].flags &= ~F_REACHABLE; }
    c.unreached_marked.clear();
}

// Type checking, with its work tables. They are released before lifetime
// analysis runs, which then reuses their storage.
fn check_program_types(p: Program&, declarations_only: bool, scope_parents: i64[>..]&, scope_depths: i64[>..]&,
                       scope_functions: i64[>..]&, pool_references: i64[>..]&) -> bool {
    if p.types.len == 0 { initialize_types(p); }
    for i in TYPE_I8..TYPE_STRING {
        if p.types[i].size > 0 { p.types[i].align = p.types[i].size; }
    }
    p.types[TYPE_STRING].size = 2 * p.pointer_bytes;
    p.types[TYPE_STRING].align = 2 * p.pointer_bytes;
    var checker_scopes: CheckScope[>..] = [];
    var checker_variables: CheckVariable[>..] = [];
    var checker_variable_lookup: i64[>..] = [];
    var checker_roots: CheckRoot[>..] = []; var checker_root_nodes: i32[>..] = []; var checker_root_symbols: i32[>..] = [];
    var checker_environments: CheckEnvironment[>..] = []; var checker_environment_heads: i64[>..] = [];
    var checker_outer_exits: CheckOuterExit[>..] = [];
    var checker_node_nonnegative: i64[>..] = [];
    var checker_syntax_nodes: Node[>..] = []; var checker_syntax_lookup: i32[>..] = []; var checker_syntax_work: i32[>..] = [];
    var checker_reparse_body_tok: i32[>..] = []; var checker_reparse_body_node: i32[>..] = [];
    var checker_reparse_nodes: Node[>..] = []; var checker_reparse_extra_slots: i32[>..] = []; var checker_reparse_extra_direct: i32[>..] = []; var checker_reparse_extras: NodeExtra[>..] = [];
    var checker_effects: CheckEffect[>..] = []; var checker_effect_lists: CheckEffectList[>..] = [];
    var checker_name_table: i32[>..] = []; var checker_link_scopes: i32[>..] = []; var checker_name_hashes: i32[>..] = []; var checker_linked: i32[>..] = [];
    var checker_effect_table: u64[>..] = []; checker_effect_table.resize(CHECK_INITIAL_BUCKETS, 0);
    var checker_return_roots: CheckReturnRoot[>..] = []; var checker_return_root_lists: CheckEffectList[>..] = [];
    var checker_specializations: CheckSpecialization[>..] = [];
    var checker_specialization_rows: CheckSpecializationRow[>..] = [];
    var checker_spec_hash_table: i32[>..] = [];
    var checker_choice_args: i64[>..] = [];
    var checker_needs: CheckNeed[>..] = []; var checker_need_frames: CheckNeedFrame[>..] = []; var checker_need_edges: CheckNeedEdge[>..] = [];
    var checker_contextual_floats: CheckContextFloat[>..] = []; var checker_contextual_lookup: i64[>..] = [];
    var checker_bindings: TypeBinding[>..] = [];
    var checker_checking: CheckActive[>..] = [];
    var checker_loop_stack: CheckLoop[>..] = [];
    var checker_integer_work: CheckInteger[>..] = [];
    var checker_binding_work: TypeBinding[>..] = [];
    var checker_flow_work: CheckFlow[>..] = []; var checker_flow_trail: CheckFlowUndo[>..] = [];
    var checker_flow_join: CheckFlowJoin[>..] = []; var checker_narrowed_variables: i64[>..] = []; var checker_outer_flows: CheckFlow[>..] = [];
    var checker_format_symbols: i64[>..] = []; var checker_operation_functions: i64[>..] = []; var checker_component_symbols: i64[>..] = [];
    var checker_exit_work: CheckExit[>..] = [];
    var checker_interval_work: CheckInterval[>..] = [];
    var checker_render_cache: RenderKey[>..] = []; var checker_render_hooks: i64[>..] = [];
    var parameter_default_contexts: CheckDefaultCapture[>..] = [];
    var logical_kills: CheckLogicalKill[>..] = [];
    var literal_uses: CheckLiteralUse[>..] = [];
    var unreached_marked: i64[>..] = [];
    var pointees: CheckPointee[>..] = [];
    var batch_out: CheckBodyBatch[>..] = []; var batch_index: i32[>..] = [];
    var batch_relocs: CheckBodyReloc[>..] = []; var batch_events: CheckBodyEvent[>..] = [];
    var batch_pending_apply: i32[>..] = [];
    var backedges: bool[>..] = [];
    var namespace_aliases: CheckNamespaceAlias[>..] = [];
    var c = Checker { backedges: backedges, namespace_aliases: namespace_aliases, scopes: checker_scopes, variables: checker_variables, variable_lookup: checker_variable_lookup, roots: checker_roots, root_nodes: checker_root_nodes, root_symbols: checker_root_symbols, effects: checker_effects, effect_lists: checker_effect_lists, effect_table: checker_effect_table, name_table: checker_name_table, link_scopes: checker_link_scopes, name_hashes: checker_name_hashes, linked: checker_linked, environments: checker_environments, environment_heads: checker_environment_heads, outer_exits: checker_outer_exits, syntax_nodes: checker_syntax_nodes, syntax_lookup: checker_syntax_lookup, syntax_work: checker_syntax_work, reparse_body_tok: checker_reparse_body_tok, reparse_body_node: checker_reparse_body_node, reparse_nodes: checker_reparse_nodes, reparse_extra_slots: checker_reparse_extra_slots, reparse_extra_direct: checker_reparse_extra_direct, reparse_extras: checker_reparse_extras, node_nonnegative: checker_node_nonnegative, return_roots: checker_return_roots, return_root_lists: checker_return_root_lists, specializations: checker_specializations, specialization_rows: checker_specialization_rows, spec_hash_table: checker_spec_hash_table, bindings: checker_bindings, choice_args: checker_choice_args, needs: checker_needs, need_frames: checker_need_frames, need_edges: checker_need_edges, contextual_floats: checker_contextual_floats, contextual_lookup: checker_contextual_lookup, checking: checker_checking, loop_stack: checker_loop_stack, integer_work: checker_integer_work, binding_work: checker_binding_work, flow_work: checker_flow_work, flow_trail: checker_flow_trail, flow_join: checker_flow_join, narrowed_variables: checker_narrowed_variables, outer_flows: checker_outer_flows, format_symbols: checker_format_symbols, operation_functions: checker_operation_functions, component_symbols: checker_component_symbols, exit_work: checker_exit_work, interval_work: checker_interval_work, render_cache: checker_render_cache, render_hooks: checker_render_hooks, parameter_default_contexts: parameter_default_contexts, logical_kills: logical_kills, literal_uses: literal_uses, pointees: pointees, unreached_marked: unreached_marked, batch_out: batch_out, batch_index: batch_index, batch_relocs: batch_relocs, batch_events: batch_events, batch_pending_apply: batch_pending_apply };
    c.scopes.push(CheckScope { parent: -1, function_node: -1 });
    var source_id = p.first_decl_source;
    while source_id >= 0 {
        let source = p.sources[source_id];
        if source.root >= 0 { check_top_declarations(p, c, p.nodes[source.root].first); }
        source_id = source.next_decl;
    }
    for alias in c.namespace_aliases {
        let target_hash = token_ident_key(p, alias.target_token);
        if check_namespace_in(p, check_lookup_scope_hashed(p, c, alias.target_token, 0, target_hash)) < 0 {
            var msg: u8[>..] = [];
            msg.append("unknown namespace "); msg.append(token_text(p, alias.target_token));
            msg.append(" in namespace alias "); msg.append(token_text(p, alias.alias_token));
            diagnose(p, alias.target_token, msg);
        }
    }
    let declarations = p.symbols.len;
    if declarations_only {
        let parsed_nodes = p.nodes.len;
        for i in 0..parsed_nodes { if p.nodes[i].kind == N_FUNCTION { parse_deferred_body(p, i); } }
        for i in 0..declarations { let symbol = p.symbols[i]; if symbol.node >= 0 && p.nodes[symbol.node].kind == N_ALIAS { check_alias_declaration(p, c, symbol.node); } }
        for source in p.sources { if source.root >= 0 { check_qualified_body_types(p, c, source.root); } }
        return false;
    }
    for i in 0..declarations {
        let s = p.symbols[i]; if s.node < 0 { continue; }
        let n = p.nodes[s.node]; c.scope = s.scope;
        // Library signatures are prepared when a lookup or call first reaches them.
        if n.kind == N_FUNCTION { if !library_node(p, s.node) { check_prepare_function(p, c, s.node); } }
        else if (n.kind == N_STRUCT || n.kind == N_ENUM) && n.third < 0 { check_layout_nominal(p, c, s.type_id); }
        else if n.kind == N_ALIAS { let aty = check_resolve_type(p, c, n.left); p.symbols[i].type_id = aty; }
    }
    c.scope = 0; c.initializing_globals = true; watch_chk_glob_embeds = 0;
    for i in 0..declarations {
        let s = p.symbols[i];
        if (s.flags & S_GLOBAL) != 0 && s.node >= 0 && p.nodes[s.node].kind == N_VARIABLE {
            check_variable(p, c, s.node);
            let vi = check_variable_index(c, i);
            if vi >= 0 { c.variables[vi].global_initialized = true; check_set_assigned(c, vi, true, true); }
        }
    }
    c.initializing_globals = false;
    if watch_active { watch_chk_begin_build(p, c, declarations); }
    check_body_batch_start(p, c, declarations, true);
    var main_symbol = -1;
    for i in 0..declarations {
        let s = p.symbols[i];
        if s.node < 0 || p.nodes[s.node].kind != N_FUNCTION { continue; }
        let n = p.nodes[s.node];
        if s.scope == 0 && token_is(p, s.name_token, "main") {
            if main_symbol >= 0 { diagnose(p, n.token, "main cannot be overloaded"); }
            main_symbol = i;
        }
        if (n.flags & F_EXPORT) != 0 || p.library && !p.reachable_program && (n.flags & F_GENERIC) == 0 { check_function(p, c, s.node); }
    }
    if main_symbol < 0 {
        // Checking only, a program that declares no main anywhere is checked on its own.
        var declares_main = false;
        for symbol in p.symbols { if (symbol.flags & S_FUNCTION) != 0 && symbol.owner < 0 && token_is(p, symbol.name_token, "main") { declares_main = true; break; } }
        if !p.library && !p.c_host && !(p.check_only && !declares_main) { diagnose(p, -1, "program requires fn main()"); }
    } else {
        let main = p.symbols[main_symbol].node;
        if p.nodes[main].first >= 0 || (p.nodes[main].flags & F_GENERIC) != 0 { diagnose(p, p.nodes[main].token, "main must be nongeneric and take no parameters"); }
        check_function(p, c, main); p.entry = main;
    }
    // Workers are independent program roots, including workers not spawned by main.
    for i in 0..declarations {
        let symbol = p.symbols[i]; if symbol.node < 0 { continue; }
        let n = p.nodes[symbol.node];
        if n.kind == N_FUNCTION && (n.flags & (F_THREAD | F_GENERIC)) == F_THREAD { check_function(p, c, symbol.node); }
    }
    check_body_flush(p, c);
    check_body_batch_stats(p, c);
    for index in 0..c.batch_out.len { check_body_discard(p, c, index); }
    c.batch_deferred = 0;
    if watch_active {
        if p.diagnostics.len > 0 {
            if watch_chk_was_priming { watch_chk_clear(); }
            else if watch_chk_was_replaying { watch_chk_rollback_replay(); }
        }
        watch_chk_end_build();
    for ri in 0..32 { watch_chk_ref_stats[ri] = 0; }
    var wchk_env: u8[>..] = [];
    watch_chk_stats_enabled = env("GOOSE_WCHK_STATS", wchk_env);
    }
    check_unreached(p, c, declarations);
    check_defers(p, c);
    var pending_arrays = false;
    for t in p.types {
        if t.kind == TY_ARRAY && t.element < 0 { pending_arrays = true; break; }
    }
    if pending_arrays {
        for variable in c.variables {
            let s = p.symbols[variable.symbol]; let ty = s.type_id;
            if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].element < 0 {
                diagnose(p, s.name_token, "empty array element type was never determined");
            }
        }
    }
    check_finish_components(p, c);
    check_validate_types(p);
    if !check_validate_parallel(p, c) { check_validate_program(p); }
    let scope_count = c.scopes.len;
    gp_grow_check_scope_column(scope_parents, scope_count);
    gp_grow_check_scope_column(scope_depths, scope_count);
    gp_grow_check_scope_column(scope_functions, scope_count);
    for i in 0..scope_count {
        let scope: const CheckScope& = c.scopes[i];
        scope_parents[i] = scope.parent; scope_depths[i] = scope.depth; scope_functions[i] = scope.function_node;
    }
    var has_pool_ref = false;
    for tid in 0..p.types.len {
        let t: const Type& = p.types[tid];
        if t.kind == TY_REF && t.length_storage >= 0 && t.pool >= 0 { has_pool_ref = true; break; }
    }
    if has_pool_ref {
        var pool_types: bool[>..] = []; pool_types.resize(p.types.len, false);
        for id in 0..p.nodes.len {
            let ty = p.nodes[id].type_id;
            if ty < 0 || pool_types[ty] { continue; }
            let t: const Type& = p.types[ty];
            if t.kind != TY_REF || t.length_storage < 0 || t.pool < 0 || check_has_generic(p, t.element, 0) { continue; }
            pool_types[ty] = true; pool_references.push(id);
        }
    }
    return true;
}
fn check_program(p: Program&, declarations_only: bool = false) {
    var scope_parents: i64[>..] = []; var scope_depths: i64[>..] = []; var scope_functions: i64[>..] = [];
    var pool_references: i64[>..] = [];
    if !check_program_types(p, declarations_only, scope_parents, scope_depths, scope_functions, pool_references) { return; }
    let lifetimes_started = clock_ns();
    check_lifetimes(p, scope_parents, scope_depths, scope_functions, pool_references);
    p.lifetime_ns = clock_ns() - lifetimes_started;
    if p.diagnostics.len == 0 { check_validate_thread_globals(p); }
    if watch_active && p.diagnostics.len > 0 {
        if watch_chk_was_priming { watch_chk_clear(); }
        else if watch_chk_was_replaying { watch_chk_rollback_replay(); }
    }
}
