import model;
import sources;
import checker_validation;
import checker_operations;
import checker_lifetimes;
import checker_rendering;
import os;

// Stable IDs are the only links held while tables grow. Scope, flow and
// provenance are checker work tables; checked nodes contain backend contracts.
let LS_HELD: i8 = 0;
let LS_CLAIMED: i8 = 1;
let LS_CONSUMED: i8 = 2;
let LS_MIXED: i8 = 3;
let LS_EMPTY: i8 = 4;
let MAX_LINEAR_LEAVES: i64 = 32;

struct CheckScope {
    parent: i64, function_node: i64, depth: i64 = 0, namespace_node: i64 = -1, frame_root: i64 = 0,
    first_variable: i64 = -1, outer_exits: i64 = -1, decl_count: i32 = 0,
    has_fn_or_type: bool = false, has_namespace: bool = false,
    // Negative name filters. Extra bits (including after a watch rollback)
    // can only cost a normal lookup. All declarations use check_link_symbol.
    linked_keys: u64 = 0, inner_keys: u64 = 0,
    small_decls: i32[4] = [-1; 4], small_hashes: i32[4] = [0; 4],
    serial: i64 = 0, var_base: i64 = 0, linear_claims: bool = false,
    has_defer: bool = false, defer_token: i64 = -1,
}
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
    // §5.5 linear obligation tracking (zero-cost when !c.linear_used).
    linear: bool = false, linear_borrow: bool = false, linear_alias: i64 = -1,
    lin_state: i8 = 0, lin_empty: u32 = 0, lin_claim: i64 = 0, lin_at: i64 = -1,
    lin_scope: i64 = -1,
    coro_param: i32 = -1, coro_slot: i32 = -1,
}
struct CheckEnvironment {
    symbol: i64, assigned: bool, maybeassigned: bool, narrowed: i64, readonly: bool,
    lin_state: i8 = 0, lin_empty: u32 = 0, next: i64 = -1,
}
struct CheckLinearEffect {
    variable: i64, param_slot: i64 = -1, state: i8 = 0, old_state: i8 = 0,
    empty: u32 = 0, old_empty: u32 = 0, claim: i64 = 0, at: i64 = -1, next: i64 = -1,
}
struct CheckLinearLeaf { name_token: i64, parent_idx: i64 = -1, type_id: i64 = -1 }
struct CheckRoot { value: i32, root: i32, kind: i32 = 0, next: i32 = -1 }
// Each function's effects are a list in recording order (effect_lists).
struct CheckEffect { function_node: i64, root: i64, kind: i64, next: i64 = -1 }
struct CheckEffectList { first: i64 = -1, last: i64 = -1, count: i32 = 0 }
// Each function's return roots are a list in recording order (return_root_lists).
struct CheckReturnRoot { function_node: i64, index: i64, root: i64, kind: i64 = 0, next: i64 = -1 }
struct CheckNeed { function_node: i64, target: i64 }
struct CheckNeedFrame { function_node: i64, parent: i64 }
struct CheckNeedEdge { function_node: i64, token: i64, path: i64 }
struct CheckSpecialization { original: i64, symbol: i64, binding_start: i64, binding_count: i64, binding_hash: u64 = 0, next_spec: i64 = -1, next_hash: i64 = -1, layout_only: bool = false }
struct CoroPathEntry { node: i32 = -1, idx: i32 = -1, pos: i32 = 0, fn_node: i32 = -1 }
struct CoroGlobalSave { sym: i32 = -1, vi: i32 = -1, type_id: i32 = -1, assigned: bool = false, maybeassigned: bool = false, global_initialized: bool = false, narrowed: i32 = -1 }
struct CheckSpecializationRow { head: i64 = -1, tail: i64 = -1 }
// A type a literal parameter adapted to inside its function (upstream §7.7):
// each call's literal argument must fit it.
struct CheckLiteralUse { symbol: i64, type_id: i64 }
// A variable's flow state now and at a mark (a delta entry).
struct CheckFlow {
    variable: i64, assigned: bool, maybeassigned: bool, narrowed: i64 = -1,
    old_assigned: bool = false, old_maybeassigned: bool = false, old_narrowed: i64 = -1,
    lin_state: i8 = 0, lin_empty: u32 = 0, lin_claim: i64 = 0, lin_at: i64 = -1,
    old_lin_state: i8 = 0, old_lin_empty: u32 = 0, old_lin_claim: i64 = 0, old_lin_at: i64 = -1,
}
// A variable's flow state before a logged write.
struct CheckFlowUndo {
    variable: i64, assigned: bool, maybeassigned: bool, narrowed: i64 = -1,
    lin_state: i8 = 0, lin_empty: u32 = 0, lin_claim: i64 = 0, lin_at: i64 = -1,
}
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
    lin_state: i8 = 0, lin_empty: u32 = 0, lin_claim: i64 = 0, lin_at: i64 = -1,
    base_lin_state: i8 = 0, base_lin_empty: u32 = 0, base_lin_claim: i64 = 0, base_lin_at: i64 = -1,
}
// flow is a delta since the target's mark.
struct CheckExit { target: i64, flow: CheckSpan, backedge: bool = false }
// flow indexes outer_flows: (variable, assigned, maybeassigned) additions.
struct CheckOuterExit { target: i64, flow: CheckSpan, next: i64 = -1 }
struct CheckLoop { node: i64, scope: i64, function_node: i64, result: i64 = -1, values: CheckList = CheckList {}, breaks: bool = false, expected: i64 = -1, returning: bool = false, mark: CheckFlowMark = CheckFlowMark {} }
struct CheckLogicalKill { node: i64, symbol: i64 }

struct CheckDefaultCapture { node: i64, function_node: i64, floor: i64 }
struct CheckNamespaceAlias { source: i64, alias_token: i64, target_token: i64 }

// Exact hits only. Declaration lists are linked once and their member names
// and order are stable during a non-incremental type check.
struct CheckMember {
    first: i32 = -1, ident: i32 = 0, field: i32 = -1, ordinal: i32 = -1, skip_pad: bool = false,
}
root struct Checker {
    members: CheckMember[>..] = [],
    backedges: bool[>..] = [],
    namespace_aliases: CheckNamespaceAlias[>..] = [],
    literal_comparison: bool = false, default_body: bool = false, render_reference: bool = false,
    format_scan_end: i64 = 0, has_format_hooks: bool = false,
    scopes: CheckScope[>..] = [], variables: CheckVariable[>..] = [], variable_lookup: i64[>..] = [],
    roots: CheckRoot[>..] = [], root_nodes: i32[>..] = [], root_symbols: i32[>..] = [], effects: CheckEffect[>..] = [], effect_lists: CheckEffectList[>..] = [], effect_table: u64[>..] = [], effect_table_used: i64 = 0,
    // Scope names (check_link_symbol): buckets, each symbol's link scope and name hash, symbols in link order.
    name_table: i32[>..] = [], link_scopes: i32[>..] = [], name_hashes: i32[>..] = [], linked: i32[>..] = [],
    environments: CheckEnvironment[>..] = [], environment_heads: i64[>..] = [],
    outer_exits: CheckOuterExit[>..] = [],
    syntax_nodes: Node[>..] = [], syntax_lookup: i32[>..] = [], syntax_work: i32[>..] = [],
    reparse_body_tok: i32[>..] = [], reparse_body_node: i32[>..] = [],
    reparse_nodes: Node[>..] = [], reparse_extra_slots: i32[>..] = [], reparse_extra_direct: i32[>..] = [], reparse_extras: NodeExtra[>..] = [],
    node_nonnegative: i64[>..] = [],
    clone_syntax: bool = false, clone_reparse: bool = false, syntax_reparse: bool = false, syntax_body: i64 = -1, syntax_function: i64 = -1, optional_globals: bool = false,
    return_roots: CheckReturnRoot[>..] = [], return_root_lists: CheckEffectList[>..] = [],
    specializations: CheckSpecialization[>..] = [], specialization_rows: CheckSpecializationRow[>..] = [], spec_hash_table: i32[>..] = [], bindings: TypeBinding[>..] = [],
    choice_args: i64[>..] = [],
    needs: CheckNeed[>..] = [], need_frames: CheckNeedFrame[>..] = [], need_edges: CheckNeedEdge[>..] = [], need_path: i64 = -1,
    contextual_floats: CheckContextFloat[>..] = [], contextual_lookup: i64[>..] = [],
    checking: CheckActive[>..] = [], loop_stack: CheckLoop[>..] = [],
    integer_work: CheckInteger[>..] = [], binding_work: TypeBinding[>..] = [], flow_work: CheckFlow[>..] = [], flow_trail: CheckFlowUndo[>..] = [],
    flow_join: CheckFlowJoin[>..] = [], narrowed_variables: i64[>..] = [], outer_flows: CheckFlow[>..] = [],
    format_symbols: i64[>..] = [], operation_functions: i64[>..] = [], component_symbols: i64[>..] = [], exit_work: CheckExit[>..] = [], interval_work: CheckInterval[>..] = [], render_cache: RenderKey[>..] = [], render_hooks: i64[>..] = [],
    scope: i64 = 0, function_node: i64 = -1, result_type: i64 = -1,
    next_slot: i64 = 0, reachable: bool = true, tuple_context: bool = false, returning: bool = false,
    parameter_default_contexts: CheckDefaultCapture[>..] = [],
    logical_kills: CheckLogicalKill[>..] = [],
    literal_uses: CheckLiteralUse[>..] = [],
    implicit_type_scope: i64 = -1, implicit_types: CheckList = CheckList {},
    type_build_depth: i64 = 0, pointees: CheckPointee[>..] = [],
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
    in_const_assert: bool = false,
    // §5.5 linear tracking state.
    linear_used: bool = false, skip_linear_consume: bool = false, scope_serial: i64 = 0,
    linear_fresh: i64[>..] = [],
    linear_effects: CheckLinearEffect[>..] = [], linear_effect_heads: i32[>..] = [],
    lin_alias_stack: i64[>..] = [], lin_weak_stack: CheckLinearEffect[>..] = [],
    lin_defer_states: i8[>..] = [], lin_defer_claimed: i64[>..] = [],
    in_defer_scope_depth: i64 = -1,
    block_node: i64 = -1, block_stmt: i64 = -1, multidest_node: i64 = -1,
    in_unreached: bool = false, unreached_marked: i64[>..] = [],
    eff_fn0: i64 = -1, eff_root0: i64 = -1, eff_kind0: i64 = -1,
    eff_fn1: i64 = -1, eff_root1: i64 = -1, eff_kind1: i64 = -1,
    watch_inplace_target: i64 = -1, watch_inplace_w0_nodes: i64 = 0, watch_inplace_tainted: bool = false,
    declarations_count: i64 = 0,
    // §7.16 coroutine typechecking state (zero overhead when cur_coro < 0).
    cur_coro: i64 = -1, coro_layout_check: bool = false, layout_depth: i64 = 0,
    coro_slot_count: i64 = 0, coro_ret_next: i64 = -1,
    coro_pending: i32[>..] = [],
    coro_path: CoroPathEntry[>..] = [],
    coro_blk_nodes: i32[>..] = [], coro_blk_stmts: i32[>..] = [], coro_blk_scopes: i32[>..] = [],
    coro_checked_yields: i32[>..] = [],
    coro_glob_saves: CoroGlobalSave[>..] = [],
    coro_save_checking: CheckActive[>..] = [],
    coro_save_loops: CheckLoop[>..] = [],
    coro_save_pointees: CheckPointee[>..] = [],
    coro_save_cy: i32[>..] = [],
    coro_save_nar_vi: i64[>..] = [],
    coro_save_nar_ty: i64[>..] = [],
    coro_read_after: i64[>..] = [],
    coro_yield_seq: i64 = 0,
}

fn check_reset(c: Checker&) {
    c.backedges.clear(); c.namespace_aliases.clear();
    c.literal_comparison = false; c.default_body = false; c.render_reference = false;
    c.format_scan_end = 0; c.has_format_hooks = false;
    c.members.clear();
    c.scopes.clear(); c.variables.clear(); c.variable_lookup.clear();
    c.roots.clear(); c.root_nodes.clear(); c.root_symbols.clear();
    c.effects.clear(); c.effect_lists.clear(); c.effect_table.clear(); c.effect_table_used = 0;
    c.name_table.clear(); c.link_scopes.clear(); c.name_hashes.clear(); c.linked.clear();
    c.environments.clear(); c.environment_heads.clear();
    c.outer_exits.clear();
    c.syntax_nodes.clear(); c.syntax_lookup.clear(); c.syntax_work.clear();
    c.reparse_body_tok.clear(); c.reparse_body_node.clear();
    c.reparse_nodes.clear(); c.reparse_extra_slots.clear(); c.reparse_extra_direct.clear(); c.reparse_extras.clear();
    c.node_nonnegative.clear();
    c.clone_syntax = false; c.clone_reparse = false; c.syntax_reparse = false;
    c.syntax_body = -1; c.syntax_function = -1; c.optional_globals = false;
    c.return_roots.clear(); c.return_root_lists.clear();
    c.specializations.clear(); c.specialization_rows.clear(); c.spec_hash_table.clear(); c.bindings.clear();
    c.choice_args.clear();
    c.needs.clear(); c.need_frames.clear(); c.need_edges.clear(); c.need_path = -1;
    c.contextual_floats.clear(); c.contextual_lookup.clear();
    c.checking.clear(); c.loop_stack.clear();
    c.integer_work.clear(); c.binding_work.clear(); c.flow_work.clear(); c.flow_trail.clear();
    c.flow_join.clear(); c.narrowed_variables.clear(); c.outer_flows.clear();
    c.format_symbols.clear(); c.operation_functions.clear(); c.component_symbols.clear();
    c.exit_work.clear(); c.interval_work.clear(); c.render_cache.clear(); c.render_hooks.clear();
    c.scope = 0; c.function_node = -1; c.result_type = -1;
    c.next_slot = 0; c.reachable = true; c.tuple_context = false; c.returning = false;
    c.parameter_default_contexts.clear(); c.logical_kills.clear(); c.literal_uses.clear();
    c.implicit_type_scope = -1; c.implicit_types = CheckList {};
    c.type_build_depth = 0; c.pointees.clear();
    c.parameter_default_function = -1; c.parameter_default_floor = -1;
    c.call_location = -1; c.call_location_function = -1;
    c.flow_clock = 0; c.flow_stamp = -1; c.format_symbol_scan = 0; c.narrowed_count = 0;
    c.path_base = false; c.root_record = -1;
    c.list_first = -1; c.list_index = -1; c.list_item = -1;
    c.list_other_first = -1; c.list_other_index = -1; c.list_other_item = -1;
    c.returns = false; c.initializing_globals = false; c.expanding = false; c.expansion_nodes = 0;
    c.inference_depth = 0; c.type_indirections = 0; c.checking_count = 0; c.loop_count = 0;
    c.default_fields = CheckList {}; c.type_chain = -1;
    c.defer_bodies = 0; c.defers = CheckList {}; c.defer_mentions = CheckList {};
    c.in_const_assert = false;
    c.linear_used = false; c.scope_serial = 0;
    c.linear_fresh.clear(); c.linear_effects.clear(); c.linear_effect_heads.clear();
    c.lin_alias_stack.clear(); c.lin_weak_stack.clear();
    c.lin_defer_states.clear(); c.lin_defer_claimed.clear();
    c.in_defer_scope_depth = -1;
    c.block_node = -1; c.block_stmt = -1; c.multidest_node = -1;
    c.in_unreached = false; c.unreached_marked.clear();
    c.eff_fn0 = -1; c.eff_root0 = -1; c.eff_kind0 = -1;
    c.eff_fn1 = -1; c.eff_root1 = -1; c.eff_kind1 = -1;
    c.watch_inplace_target = -1; c.watch_inplace_w0_nodes = 0; c.watch_inplace_tainted = false;
    c.declarations_count = 0;
    c.cur_coro = -1; c.coro_layout_check = false; c.layout_depth = 0;
    c.coro_slot_count = 0; c.coro_ret_next = -1;
    c.coro_pending.clear(); c.coro_path.clear();
    c.coro_blk_nodes.clear(); c.coro_blk_stmts.clear(); c.coro_blk_scopes.clear();
    c.coro_checked_yields.clear();
    c.coro_glob_saves.clear();
    c.coro_save_checking.clear(); c.coro_save_loops.clear();
    c.coro_save_pointees.clear(); c.coro_save_cy.clear();
    c.coro_save_nar_vi.clear(); c.coro_save_nar_ty.clear();
    c.coro_read_after.clear();
    c.coro_yield_seq = 0;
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
    else if t.kind == TY_NAME {
        h = (h * 1099511628211) ^ check_type_hash(p, t.element);
        if t.declaration >= 0 { h = (h * 1099511628211) ^ (bytes_hash(token_text(p, p.nodes[t.declaration].token)) as! u64); }
    } else if t.kind == TY_ARRAY || t.kind == TY_REF || t.kind == TY_SLICE {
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
    c.scope_serial += 1;
    c.scopes.push(CheckScope { parent: saved, function_node: function_node,
        depth: c.scopes[saved].depth + 1, frame_root: frame_root,
        serial: c.scope_serial, var_base: c.variables.len });
    c.scope = id;
    return saved;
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
    if at.kind == TY_NAME {
        return check_same_type(p, at.element, bt.element) &&
            at.declaration >= 0 && bt.declaration >= 0 &&
            same_name(p, p.nodes[at.declaration].token, p.nodes[bt.declaration].token);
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
fn check_find_type_with_flags(p: Program&, t: const Type&, target_flags: i64) -> i64 {
    var id = type_find(p, t.kind, t.element, t.count, target_flags, t.declaration);
    while id >= 0 {
        let bt: const Type& = p.types[id];
        if bt.kind == t.kind && bt.element == t.element && bt.count == t.count && bt.declaration == t.declaration &&
           bt.first == t.first && bt.flags == target_flags && bt.array_kind == t.array_kind && bt.storage == t.storage &&
           bt.length_storage == t.length_storage && bt.length_explicit == t.length_explicit && bt.pool == t.pool && bt.index_type == t.index_type {
            return id;
        }
        id = p.type_links[id].next;
    }
    return -1;
}
fn check_find_member(p: Program&, c: Checker&, first: i64, tok: i64, skip_pad: bool = false) -> i64, i64 {
    let tok_canon = if tok >= 0 && tok < p.tokens.len && p.tokens[tok].kind == T_IDENT { p.tokens[tok].text_start } else { 0 };
    var slot = -1;
    if tok_canon > 0 && first >= 0 && c.members.len > 0 {
        slot = (first ^ ((tok_canon as i64) * 31337)) & (c.members.len - 1);
        let hit: const CheckMember& = c.members[slot];
        if hit.first == first && hit.ident == tok_canon && hit.skip_pad == skip_pad {
            return hit.field, hit.ordinal;
        }
    }
    var at = first; var ord = 0;
    while at >= 0 {
        let n: const Node& = p.nodes[at];
        if !skip_pad || (n.flags & F_PAD) == 0 {
            let ft = n.token;
            let eq = if tok_canon > 0 { ft >= 0 && p.tokens[ft].text_start == tok_canon && p.tokens[ft].kind == T_IDENT } else { same_name(p, ft, tok) };
            if eq {
                if slot >= 0 {
                    c.members[slot] = CheckMember {
                        first: first as i32, ident: tok_canon, field: at as i32,
                        ordinal: ord as i32, skip_pad: skip_pad
                    };
                }
                return at, ord;
            }
        }
        at = n.next; ord += 1;
    }
    return -1, ord;
}
fn check_type_const(p: Program&, ty: i64, readonly: bool) -> i64 {
    if ty < 0 { return ty; }
    let cur_flags = p.types[ty].flags;
    if readonly && (cur_flags & TF_CONST) != 0 || !readonly && (cur_flags & TF_CONST) == 0 { return ty; }
    let target_flags = if readonly { cur_flags | TF_CONST } else { cur_flags & ~TF_CONST };
    let found = check_find_type_with_flags(p, p.types[ty], target_flags);
    if found >= 0 { return found; }
    var copy = p.types[ty]; copy.flags = target_flags;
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
    let bit = (1 as u64) << (h & 63);
    c.scopes[scope].linked_keys |= bit;
    let frame = c.scopes[scope].frame_root;
    if frame > 0 && frame != scope { c.scopes[frame].inner_keys |= bit; }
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
inline fn check_lookup_small_scope(p: Program&, sc: const CheckScope&, token: i64, h32: i32, role: i64) -> i64 {
    var k = (sc.decl_count as i64) - 1;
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
fn check_lookup_scope_hashed(p: Program&, c: Checker&, token: i64, scope: i64, hash: i64, role: i64 = 0) -> i64 {
    if scope < 0 || scope >= c.scopes.len { return -1; }
    let sc: const CheckScope& = c.scopes[scope];
    let cnt = sc.decl_count as i64;
    if cnt == 0 { return -1; }
    let h32 = hash as! i32;
    if cnt <= 4 { return check_lookup_small_scope(p, sc, token, h32, role); }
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
    let scopes: const CheckScope[:] = c.scopes;
    var current = scope;
    let bit = (1 as u64) << (hash & 63);
    let h32 = hash as! i32;
    while current > 0 && scopes[current].namespace_node < 0 {
        let function_node = scopes[current].function_node;
        let frame = scopes[current].frame_root;
        // The frame mask covers its inner blocks. On a miss only the
        // outermost scope of the function can still bind the name.
        if frame > 0 && function_node >= 0 && (scopes[frame].inner_keys & bit) == 0 {
            if (scopes[frame].linked_keys & bit) == 0 { current = scopes[frame].parent; continue; }
            current = frame;
        }
        var at = current; var parameter = -1; var function_symbol = -1; var type_symbol = -1;
        while at > 0 && scopes[at].namespace_node < 0 && scopes[at].function_node == function_node {
            let sc: const CheckScope& = scopes[at];
            let cnt = sc.decl_count as i64;
            if (sc.linked_keys & bit) != 0 && (role != S_TYPE || sc.has_fn_or_type) {
                let found = if cnt <= 4 { check_lookup_small_scope(p, sc, token, h32, role) } else { check_lookup_scope_hashed(p, c, token, at, hash, role) };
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
        let sc: const CheckScope& = scopes[current];
        let cnt = sc.decl_count as i64;
        if cnt > 0 {
            var found = if cnt <= 4 { check_lookup_small_scope(p, sc, token, h32, role) } else { check_lookup_scope_hashed(p, c, token, current, hash, role) };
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
        let overload = (flags & S_FUNCTION) != 0 && (old.flags & S_FUNCTION) != 0 &&
            ((n_flags & F_CORO) == 0 && !(old.node >= 0 && (p.nodes[old.node].flags & F_CORO) != 0) ||
             (old.node >= 0 && library_node(p, old.node) != library_node(p, node)));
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
        else if property == 5 { if t.length_storage < 0 || t.pool >= 0 || (t.flags & TF_LINEAR) != 0 { r = 1; } }
        else if property == 6 { if t.length_storage >= 0 && t.pool < 0 { r = 1; } }
        while p.type_properties.len <= key { p.type_properties.push(0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_SLICE && property != 0 {
        var r = 0;
        if property == 1 || property == 5 { r = 1; }
        else if property == 2 && t.storage == 1 { r = 1; }
        while p.type_properties.len <= key { p.type_properties.push(0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_INT || t.kind == TY_FLOAT || t.kind == TY_BOOL || t.kind == TY_VOID {
        var r = 0;
        if property == 2 && t.storage == 1 { r = 1; }
        else if property == 5 && (t.flags & TF_LINEAR) != 0 { r = 1; }
        while p.type_properties.len <= key { p.type_properties.push(0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    if t.kind == TY_FN && property != 0 {
        var r = 0;
        if property == 5 { r = 1; }
        else if property == 2 && t.storage == 1 { r = 1; }
        while p.type_properties.len <= key { p.type_properties.push(0); }
        p.type_properties[key] = (r + 1) as i8;
        return r;
    }
    var complete = true; let result = check_type_property_scan(p, ty, property, complete);
    // A found reference, generic or growable array stays found; anything else
    // is final once every part's layout is.
    if complete || result != 0 && (property != 2 || result >= 2) {
        while p.type_properties.len <= key { p.type_properties.push(0); }
        p.type_properties[key] = (result + 1) as i8;
    }
    return result;
}
// complete turns false where the walk meets a type whose parts are still
// being determined: a result that walk did not find may change later.
fn check_type_property_scan(p: Program&, ty: i64, property: i64, complete: bool&) -> i64 {
    // Each type is queued once; a stamp per scan marks the queued ones.
    p.type_scan_stamp += 1; let stamp = p.type_scan_stamp;
    while p.type_scan_marks.len < p.types.len { p.type_scan_marks.push(0); }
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
            if t.coro_inst >= 0 && p.coro.insts[t.coro_inst].layout_state != 2 { complete = false; }
            if t.declaration < 0 { complete = false; }
            else if p.nodes[t.declaration].kind == N_VARIANT { if t.size < 0 { complete = false; } }
            else if (p.nodes[t.declaration].flags & F_CHECKED) == 0 { complete = false; }
        }
        if property == 0 && (t.kind == TY_GENERIC || t.kind == TY_NAME) { return 1; }
        if property == 1 && (t.kind == TY_REF || t.kind == TY_SLICE) { return 1; }
        if property == 3 && t.kind == TY_REF && t.length_storage >= 0 { return 1; }
        if property == 6 && t.kind == TY_REF && t.length_storage >= 0 && t.pool < 0 { return 1; }
        if property == 4 && t.kind == TY_ARRAY && t.array_kind == A_GROWSHRINK { return 1; }
        // A root owner's components own their arrays separately (upstream
        // ContainsGrowShrink); provenance decides which one a view is in.
        if property == 4 && root_struct_type(p, current) { continue; }
        if property == 5 && ((t.flags & TF_LINEAR) != 0 || t.kind == TY_SLICE || t.kind == TY_FN || t.kind == TY_REF && (t.length_storage < 0 || t.pool >= 0)) { return 1; }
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
    if c.layout_depth > 0 { return true; }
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
        var bind_actual = actual;
        if type_is_linear(p, formal) && type_is_linear(p, bind_actual) { bind_actual = type_borrowed_of(p, bind_actual); }
        return check_bind_generic(p, c, f_decl, bind_actual, bindings);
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
        for b_index in 0..bindings.count {
            let b = check_binding_at(c, bindings, b_index);
            if b.parameter == t.declaration {
                var r = b.value;
                if (t.flags & TF_CONST) != 0 { r = check_const_type(p, r); }
                if (t.flags & TF_LINEAR) != 0 {
                    r = type_set_linear(p, r, true);
                    c.linear_used = true;
                    if r >= 0 && p.types[r].kind != TY_GENERIC && p.types[r].kind != TY_NAME {
                        lin_validate_type(p, r, p.nodes[t.declaration].token);
                    }
                }
                return r;
            }
        }
        return ty;
    }
    if t.kind == TY_NAME {
        let outer = check_substitute(p, c, t.element, bindings);
        if outer == t.element && (outer < 0 || p.types[outer].kind != TY_ENUM) { return ty; }
        let n_tok = p.nodes[t.declaration].token;
        if outer < 0 || p.types[outer].kind != TY_ENUM {
            var msg: u8[>..] = []; msg.append("variant type of non-ADT type `");
            if outer >= 0 { diag_append_type(p, outer, msg); }
            msg.push('`');
            diagnose(p, n_tok, msg); return -1;
        }
        if p.types[outer].size == -1 { check_prepare_variants(p, outer); }
        else if c.type_indirections > 0 && c.type_build_depth > 0 { check_prepare_variants(p, outer); }
        else { check_layout_nominal(p, c, outer); }
        let variant, _ = check_find_member(p, c, p.types[outer].first, n_tok);
        if variant < 0 {
            var msg: u8[>..] = []; msg.append("unknown enum variant type: `"); msg.append(token_text(p, n_tok)); msg.push('`');
            msg.append(" on `"); diag_append_type(p, outer, msg); msg.push('`');
            diag_suggest_member(p, p.types[outer].first, token_text(p, n_tok), "variants", msg);
            diagnose(p, n_tok, msg); return -1;
        }
        var resolved: i64 = p.nodes[variant].type_id;
        if c.type_indirections == 0 { check_layout_variant(p, c, resolved); }
        if (t.flags & TF_CONST) != 0 { resolved = check_const_type(p, resolved); }
        if (t.flags & TF_LINEAR) != 0 { resolved = type_set_linear(p, resolved, true); c.linear_used = true; lin_validate_type(p, resolved, n_tok); }
        return resolved;
    }
    if t.kind == TY_ARRAY || t.kind == TY_SLICE || t.kind == TY_REF {
        let element = check_substitute(p, c, t.element, bindings);
        if element == t.element { return ty; }
        if t.kind == TY_ARRAY {
            var copy = t; copy.element = element;
            if element >= 0 && (t.array_kind == A_FIXED || t.array_kind == A_VAR) && type_holds_linear(p, element) {
                let tok = if t.declaration >= 0 { p.nodes[t.declaration].token } else { 0 };
                diagnose(p, tok, "an array of fixed length cannot hold linear values: use a growable array");
            }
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
            copy.flags |= t.flags & (TF_CONST | TF_OPTIONAL | TF_LINEAR);
            if copy.flags == p.types[reference].flags { return reference; }
            return intern_type(p, copy);
        }
        var copy = t; copy.element = element;
        if element >= 0 && type_is_linear(p, element) && p.types[element].kind != TY_REF {
            let tok = if t.declaration >= 0 { p.nodes[t.declaration].token } else { 0 };
            var msg: u8[>..] = []; msg.append("a reference to a linear value borrows it, as its plain type: write ");
            diag_append_type(p, type_borrowed_of(p, element), msg); msg.append("&");
            msg.append(", not ("); diag_append_type(p, element, msg); msg.append(")&");
            diagnose(p, tok, msg);
        }
        return intern_type(p, copy);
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
                if (t.flags & TF_LINEAR) != 0 { result = type_set_linear(p, result, true); c.linear_used = true; }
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
    copy.symbol = -1; copy.scope = -1; copy.flags &= ~(F_CHECKED | F_REACHABLE | F_CAPTURE | F_RETURNS | F_DIVERGES | F_RETURN_MOVE | F_LINEAR_MOVE | F_POOL_CHECK | F_FILLS_LINEAR | F_CORO_SETTLED);
    if copy.kind == N_FOR || copy.kind == N_RETURN { copy.flags &= ~F_CORO; }
    if copy.kind == N_YIELD { copy.aux = -1; }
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
        check_clone_tail(p, c, old_left, p.nodes[id].left, bindings);
    }
    if copy.kind == N_FUNCTION || copy.kind == N_STRUCT || copy.kind == N_ENUM {
        check_clone_tail(p, c, old_third, p.nodes[id].third, bindings);
    }
    if copy.kind == N_VARIABLE {
        check_clone_tail(p, c, old_right, p.nodes[id].right, bindings);
    }
    c.clone_syntax = saved_syntax; return id;
}
recursive fn check_clone_tail(p: Program&, c: Checker&, old_head: i64, new_head: i64, bindings: CheckList&) {
    if old_head < 0 || new_head < 0 { return; }
    var old = check_clone_node(p, c, old_head).next;
    var tail = new_head;
    while old >= 0 {
        let item = check_clone(p, c, old, bindings); if item < 0 { break; }
        p.nodes[tail].next = item as i32; tail = item; old = check_clone_node(p, c, old).next;
    }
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
// Unify two constant integer operands; status: 0 ok, -1 incompatible literals,
// -2 literal doesn't fit target type (target returned), -3 incompatible non-literal types.
fn check_unify_const_int_pair(p: Program&, c: Checker&, n_left: i64, n_right: i64, a: CheckConstant&, b: CheckConstant&, allow_u64_lit: bool) -> i64, i64 {
    if a.type_id == b.type_id { return 0, a.type_id; }
    if allow_u64_lit && a.literal && b.literal {
        if a.type_id == TYPE_I64 && a.value < 0 || b.type_id == TYPE_I64 && b.value < 0 { return -1, TYPE_U64; }
        return 0, TYPE_U64;
    }
    if b.literal {
        let w = check_width_constant(p, c, n_right, a.type_id);
        if w.valid { b.value = w.value; b.type_id = a.type_id; return 0, a.type_id; }
        if check_constant_fits(b, a.type_id) { return 0, a.type_id; }
        if !a.literal { return -2, a.type_id; }
    }
    if a.literal {
        let w = check_width_constant(p, c, n_left, b.type_id);
        if w.valid { a.value = w.value; a.type_id = b.type_id; return 0, b.type_id; }
        if check_constant_fits(a, b.type_id) { return 0, b.type_id; }
        if !b.literal { return -2, b.type_id; }
    }
    let ab = check_integer_bits(a.type_id); let bb = check_integer_bits(b.type_id);
    if ab < bb && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(b.type_id)) { return 0, b.type_id; }
    if bb < ab && (check_unsigned(a.type_id) == check_unsigned(b.type_id) || !check_unsigned(a.type_id)) { return 0, a.type_id; }
    return -3, a.type_id;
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
        var a = check_constant(p, c, n_left, depth + 1, const_only); if !a.valid { return CheckConstant {}; }
        var b = check_constant(p, c, n_right, depth + 1, const_only); if !b.valid { return CheckConstant {}; }
        var type_id = a.type_id;
        if op != T_SHL && op != T_SHR && a.type_id != b.type_id {
            let st, ut = check_unify_const_int_pair(p, c, n_left, n_right, a, b, false);
            if st != 0 { return CheckConstant {}; }
            type_id = ut;
        }
        let x = a.value; let y = b.value;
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
    if (array_kind == A_FIXED || array_kind == A_VAR) && type_holds_linear(p, element) {
        var msg: u8[>..] = []; msg.append("an array of fixed length cannot hold linear values (");
        diag_append_type(p, element, msg); msg.append("): they enter and leave one at a time, by push and pop, so use a growable array");
        diagnose(p, token, msg);
    }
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
            diag_tok_err(p, p.nodes[syntax].token, "const for binding ", p.nodes[syntax].token, " is not a type");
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
            if outer >= 0 && p.types[outer].kind != TY_ENUM && (p.types[outer].kind == TY_GENERIC || check_has_generic(p, outer, 0)) {
                result = check_type(p, TY_NAME, outer, 0, syntax, n_flags & TF_CONST);
            } else if outer >= 0 && p.types[outer].kind == TY_ENUM {
                if p.types[outer].size == -1 { check_prepare_variants(p, outer); }
                else if c.type_indirections > 0 && c.type_build_depth > 0 { check_prepare_variants(p, outer); }
                else { check_layout_nominal(p, c, outer); }
                let variant, _ = check_find_member(p, c, p.types[outer].first, n_tok);
                if variant >= 0 {
                    result = p.nodes[variant].type_id;
                    if c.type_indirections == 0 { check_layout_variant(p, c, result); }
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
        if element >= 0 && p.types[element].kind == TY_REF {
            if type_is_linear(p, element) && (n_flags & TF_OPTIONAL) == 0 {
                var msg: u8[>..] = []; msg.append("a reference to a linear value borrows it, as its plain type: write ");
                diag_append_type(p, type_borrowed_of(p, element), msg);
                msg.append(", not ("); diag_append_type(p, element, msg); msg.append(")&");
                diagnose(p, n_tok, msg);
            }
            var copy = p.types[element]; copy.flags |= flags; result = intern_type(p, copy);
        } else {
            if element >= 0 && type_is_linear(p, element) {
                var msg: u8[>..] = []; msg.append("a reference to a linear value borrows it, as its plain type: write ");
                diag_append_type(p, type_borrowed_of(p, element), msg); msg.append("&");
                msg.append(", not ("); diag_append_type(p, element, msg); msg.append(")&");
                diagnose(p, n_tok, msg);
            }
            result = check_type(p, TY_REF, element, 0, -1, flags);
        }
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
    if result >= 0 && (n_flags & F_LINEAR) != 0 {
        result = type_set_linear(p, result, true);
        c.linear_used = true;
        if p.types[result].kind != TY_GENERIC && p.types[result].kind != TY_NAME {
            lin_validate_type(p, result, n_tok);
        }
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
            if ty >= 0 && type_holds_linear(p, ty) {
                c.linear_used = true;
                if owner >= 0 && p.nodes[owner].kind == N_VARIANT {
                    diagnose(p, n.token, "enum variant payload cannot hold a linear value");
                } else if !type_linear_emptyable(p, ty) {
                    if p.types[ty].kind == TY_ARRAY {
                        if !root { diagnose(p, n.token, "field is an array of linear-holding elements, which only a root struct's field or a variable can be"); }
                    } else {
                        diagnose(p, n.token, "linear field has no empty state: a linear field is read with take(), which leaves it empty, so declare it as an optional reference (linear T?) or a slice (linear T[:])");
                    }
                }
            }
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
    var scan_f = first;
    while scan_f >= 0 {
        if (p.nodes[scan_f].flags & F_PAD) == 0 && p.nodes[scan_f].type_id >= 0 {
            if type_holds_linear(p, p.nodes[scan_f].type_id) { p.types[type_id].holds_linear = true; }
            if coro_holds_frame(p, p.nodes[scan_f].type_id) { p.types[type_id].has_frame = true; }
        }
        scan_f = p.nodes[scan_f].next;
    }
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
    if t.is_coro_state { return; }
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
        if (p.nodes[declaration].flags & F_CORO) != 0 {
            if p.nodes[declaration].third >= 0 {
                // Generic coroutine frame template (used by check_infer_record_type):
                // resolve only parameter field types without settling a concrete instance.
                var fld = p.nodes[declaration].first;
                while fld >= 0 {
                    if (p.nodes[fld].flags & (F_PAD | F_HIDDEN)) == 0 {
                        let fty = check_resolve_type(p, c, p.nodes[fld].left);
                        p.nodes[fld].type_id = fty as i32;
                    }
                    fld = p.nodes[fld].next;
                }
                p.types[type_id].size = 1; p.types[type_id].align = 1; p.types[type_id].first = p.nodes[declaration].first;
                p.types[type_id].has_frame = true;
            } else {
                coro_layout_frame(p, c, type_id, declaration);
            }
        } else {
            var size = check_layout_fields(p, c, p.nodes[declaration].first, declaration);
            // Ordinary structs occupy at least one byte, even with no fields.
            if size == 0 && !root_struct_type(p, type_id) { size = 1; }
            check_finish_record_layout(p, type_id, p.nodes[declaration].first, size);
            if p.types[type_id].holds_linear && !root_struct_type(p, type_id) {
                if check_size_class(p, type_id, 0) != 0 {
                    diagnose(p, p.nodes[declaration].token, "struct holds linear values, so it must be fixed-size: keep its variable-size fields in a struct of their own");
                }
                lin_leaf_mask(p, type_id, p.nodes[declaration].token);
            }
        }
    } else {
        check_prepare_variants(p, type_id);
        var variant = p.nodes[declaration].first; var maximum = 0; var maximum_class = 0;
        while variant >= 0 {
            let payload = p.nodes[variant].type_id; check_layout_variant(p, c, payload);
            if coro_holds_frame(p, payload) { p.types[type_id].has_frame = true; }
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

inline fn check_is_value_cfg(p: const Program&, node: i64, include_breaks: bool) -> bool {
    let k = p.nodes[node].kind;
    return k == N_IF || k == N_MATCH || k == N_BLOCK && (p.nodes[node].flags & F_TAIL) != 0 ||
           include_breaks && (k == N_LOOP || k == N_BLOCK && (p.nodes[node].flags & F_EARLY) != 0);
}
// Collect value-producing leaf nodes of a control-flow construct.
// mode bits: 1 = include_breaks (N_LOOP/F_EARLY), 2 = skip_bottom,
//            4 = divergence_flags (F_DIVERGES), 8 = require_complete.
recursive fn check_collect_value_leaves(p: Program&, c: Checker&, node: i64, out: CheckList&, mode: i64, depth: i64 = 0) -> bool {
    if node < 0 { return (mode & 8) == 0; }
    if depth > 64 { return false; }
    let n: const Node& = p.nodes[node];
    let k = n.kind; let fl = n.flags;
    if (mode & 4) != 0 {
        if (fl & F_DIVERGES) != 0 && k != N_LOOP && !(k == N_BLOCK && (fl & F_EARLY) != 0) { return true; }
    } else if (mode & 2) != 0 && check_bottom(p, node) { return true; }
    if (mode & 1) != 0 && (k == N_LOOP || k == N_BLOCK && (fl & F_EARLY) != 0) {
        var values = CheckList {};
        check_collect_break_values(p, c, node, node, values, (mode & 4) != 0);
        if k == N_BLOCK && (fl & F_TAIL) != 0 {
            let tail_dead = if (mode & 4) != 0 { (p.nodes[n.last].flags & F_DIVERGES) != 0 } else if (mode & 2) != 0 { check_bottom(p, n.last) } else { false };
            if !tail_dead { check_list_push(c, values, n.last); }
        }
        if values.count == 0 { return (mode & 8) == 0; }
        for idx in 0..values.count {
            if !check_collect_value_leaves(p, c, check_list_at(c, values, idx), out, mode, depth + 1) { return false; }
        }
        return true;
    }
    if k == N_BLOCK && (fl & F_TAIL) != 0 { return check_collect_value_leaves(p, c, n.last, out, mode, depth + 1); }
    if k == N_IF {
        if (mode & 8) != 0 && n.third < 0 { return false; }
        return check_collect_value_leaves(p, c, n.right, out, mode, depth + 1) &&
               check_collect_value_leaves(p, c, n.third, out, mode, depth + 1);
    }
    if k == N_MATCH {
        if (mode & 8) != 0 && n.first < 0 { return false; }
        var arm = n.first;
        while arm >= 0 {
            if !check_collect_value_leaves(p, c, p.nodes[arm].right, out, mode, depth + 1) { return false; }
            arm = p.nodes[arm].next;
        }
        return true;
    }
    check_list_push(c, out, node);
    return true;
}

// A branch construct adapts as a constant only when every reachable value does.
fn check_integer_constants(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; }
    if check_bottom(p, node) { return true; }
    if !check_is_value_cfg(p, node, false) { return check_literal_tree(p, node, depth + 1) && check_constant(p, c, node, depth + 1).valid; }
    var leaves = CheckList {};
    if !check_collect_value_leaves(p, c, node, leaves, 10, depth) { return false; }
    for i in 0..leaves.count {
        let lf = check_list_at(c, leaves, i);
        if !check_literal_tree(p, lf, depth + 1) || !check_constant(p, c, lf, depth + 1).valid { return false; }
    }
    return true;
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
fn wchk_note_glob_use(p: Program&, c: Checker&, var_index: i64, sym: i64, kind: u8, tok: i64) {
    if c.watch_inplace_target >= 0 && (p.symbols[c.variables[var_index].symbol].flags & S_GLOBAL) != 0 {
        if kind <= 1 && c.variables[var_index].literal_use < 0 { c.watch_inplace_tainted = true; }
        else if kind == 2 && c.variables[var_index].nonnegative_use < 0 { c.watch_inplace_tainted = true; }
        else if kind == 3 && c.variables[var_index].writable_use < 0 { c.watch_inplace_tainted = true; }
    }
    if watch_chk_rec_active && (p.symbols[c.variables[var_index].symbol].flags & S_GLOBAL) != 0 {
        if watch_chk_rec_frames.len > 0 && sym < watch_chk_decls {
            watch_chk_rec_guses.push(WatchChkRecGlobUse { sym: sym as i32, kind: kind, call_at: watch_chk_rec_calls.len as i32, tok: tok as i32 });
        } else { watch_chk_glob_var_writes += 1; }
    }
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
            wchk_note_glob_use(p, c, index, n.symbol as i64, 0, n.token as i64);
            if c.variables[index].writable_use >= 0 { diagnose(p, n.token, "use as a literal depends on a named constant bound to a writable reference"); }
            if c.variables[index].literal_use < 0 && (c.watch_inplace_target < 0 || (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) == 0) {
                c.variables[index].literal_use = n.token;
            }
        }
        check_rely_named(p, c, p.nodes[declaration].right, depth + 1); return;
    }
    if n.kind == N_FUNCTION || n.kind == N_FUNCTION_VALUE || n.kind == N_CALL || n.kind == N_IMPORT { return; }
    if check_is_value_cfg(p, node, true) {
        var leaves = CheckList {}; check_collect_value_leaves(p, c, node, leaves, 3, depth);
        for index in 0..leaves.count { check_rely_named(p, c, check_list_at(c, leaves, index), depth + 1); }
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
            wchk_note_glob_use(p, c, index, symbol, 1, n.token as i64);
            if c.variables[index].writable_use >= 0 { diagnose(p, n.token, "compile-time constant depends on a binding taken by writable reference"); }
            if c.variables[index].literal_use < 0 && (c.watch_inplace_target < 0 || (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) == 0) {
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
        wchk_note_glob_use(p, c, index, symbol, 2, token);
        if value.writable_use >= 0 { diagnose(p, token, "comparison relies on a non-negative binding already exposed through a writable reference"); }
        if value.nonnegative_use < 0 && (c.watch_inplace_target < 0 || (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) == 0) {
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
    wchk_note_glob_use(p, c, index, root, 3, token);
    if c.variables[index].nonnegative_use >= 0 { diagnose(p, token, "writable reference may invalidate a comparison that relies on a non-negative binding"); }
    if c.variables[index].literal_use >= 0 { diagnose(p, token, "named constant is bound to a writable reference after a use depends on its initializer value"); }
    if c.variables[index].writable_use < 0 && (c.watch_inplace_target < 0 || (p.symbols[c.variables[index].symbol].flags & S_GLOBAL) == 0) {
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
    let src_lin = source_type >= 0 && type_is_linear(p, source_type);
    let dst_lin = type_is_linear(p, destination_type);
    if (src_lin || dst_lin) && expr_kind != N_LOOP && expr_kind != N_BLOCK && expr_kind != N_IF && expr_kind != N_MATCH {
        if !dst_lin {
            return check_conversion(p, c, expression, type_borrowed_of(p, source_type), destination_type);
        }
        if !src_lin && !lin_holds_nothing(p, expression) && !lin_in_trusted(p, c) { return -1; }
        let sb = if src_lin { type_borrowed_of(p, source_type) } else { source_type };
        return check_conversion(p, c, expression, sb, type_borrowed_of(p, destination_type));
    }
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
        var storage = check_storage_type(p, expression); let pointee = p.types[destination].element;
        if storage >= 0 && type_is_linear(p, storage) && p.types[storage].kind != TY_SLICE { storage = type_borrowed_of(p, storage); }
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
        if d_elem >= 0 && type_holds_linear(p, d_elem) && expr_kind != N_ARRAY && expr_kind != N_FILL && !check_empty_tree(p, expression) { return -1; }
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
fn diag_find_best_symbol(p: Program&, c: Checker&, want: const u8[:], scope: i64, role: i64, best_tok: i64&, best_dist: i64&) {
    var cur = scope; var steps: i64 = 0; var has_large = false;
    while cur >= 0 && cur < c.scopes.len && steps < 128 {
        let sc: const CheckScope& = c.scopes[cur];
        let cnt = sc.decl_count as i64;
        if cnt > 0 && cnt <= 4 {
            for k in 0..cnt { diag_consider_symbol(p, sc.small_decls[k] as i64, want, role, best_tok, best_dist); }
        } else if cnt > 4 { has_large = true; }
        cur = sc.parent; steps += 1;
    }
    if has_large {
        for li in 0..c.linked.len {
            let sym_id = c.linked[li] as i64;
            let lsc = c.link_scopes[sym_id] as i64;
            var walk = scope; var wg: i64 = 0;
            while walk >= 0 && walk < c.scopes.len && wg < 128 {
                if walk == lsc { diag_consider_symbol(p, sym_id, want, role, best_tok, best_dist); break; }
                walk = c.scopes[walk].parent; wg += 1;
            }
        }
    }
}
fn diag_append_did_you_mean(out: u8[>..]&, name: const u8[:]) {
    out.append("; did you mean `"); out.append(name); out.append("`?");
}
fn diag_suggest_name(p: Program&, c: Checker&, want: const u8[:], scope: i64, role: i64, out: u8[>..]&) -> bool {
    if want.len < 2 || want.len > 64 { return false; }
    var best_tok: i64 = -1; var best_dist: i64 = 3;
    diag_find_best_symbol(p, c, want, scope, role, best_tok, best_dist);
    if best_tok >= 0 { diag_append_did_you_mean(out, token_text(p, best_tok)); return true; }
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
    diag_find_best_symbol(p, c, want, scope, S_TYPE, best_tok, best_dist);
    if best_tok >= 0 { diag_append_did_you_mean(out, token_text(p, best_tok)); return true; }
    if best_prim.len > 0 { diag_append_did_you_mean(out, best_prim); return true; }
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
    if best_tok >= 0 { diag_append_did_you_mean(out, token_text(p, best_tok)); return; }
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
fn diag_type_err(p: Program&, tok: i64, prefix: const u8[:], ty: i64, suffix: const u8[:] = "`") {
    var msg: u8[>..] = []; msg.append(prefix); diag_append_type(p, ty, msg); msg.append(suffix);
    diagnose(p, tok, msg);
}
fn diag_two_types(p: Program&, tok: i64, prefix: const u8[:], a: i64, sep: const u8[:], b: i64, suffix: const u8[:] = "`", with_help: bool = false) {
    var msg: u8[>..] = []; msg.append(prefix); diag_append_type(p, a, msg);
    msg.append(sep); diag_append_type(p, b, msg); msg.append(suffix);
    if with_help { diag_conversion_help(p, a, b, msg); }
    diagnose(p, tok, msg);
}
fn diag_tok_err(p: Program&, tok: i64, prefix: const u8[:], name_tok: i64, suffix: const u8[:] = "`") {
    var msg: u8[>..] = []; msg.append(prefix); msg.append(token_text(p, name_tok)); msg.append(suffix);
    diagnose(p, tok, msg);
}
fn diag_missing_member(p: Program&, tok: i64, prefix: const u8[:], ty: i64, kind_singular: const u8[:], member_tok: i64, first: i64, label: const u8[:]) {
    var msg: u8[>..] = []; msg.append(prefix); diag_append_type(p, ty, msg);
    msg.append("` has no "); msg.append(kind_singular); msg.append(" `"); msg.append(token_text(p, member_tok)); msg.push('`');
    diag_suggest_member(p, first, token_text(p, member_tok), label, msg);
    diagnose(p, tok, msg);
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
            diag_two_types(p, p.nodes[expression].token, "index or bound storage requires a checked value of the same named array: got `", source, "`, expected `", expected);
            return source;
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
        diag_two_types(p, p.nodes[expression].token, "value cannot implicitly convert to the required type: got `", source, "`, expected `", expected, "`", true);
        return source;
    }
    if source < 0 { return expected; }
    if c.reachable && expected_kind == TY_ARRAY {
        var from = source;
        while from >= 0 && p.types[from].kind == TY_REF { from = p.types[from].element; }
        if from >= 0 && p.types[from].kind == TY_ARRAY {
            let elem = p.types[from].element;
            if p.types[from].array_kind == A_LIMITED && !model_top_const_eq(p, from, expected) && model_links_into(p, elem, elem) {
                diag_two_types(p, p.nodes[expression].token, "receiving a value of type ", from, " as ", expected, " keeps only its live elements, while an element may hold a self-relative link to a slot past its length (§5.3); receive it as a limited array");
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
        check_wrap_borrow(p, c, expression, expected, p.nodes[expression].token);
    } else if p.types[source].kind == TY_REF && expected_kind != TY_REF {
        check_wrap_unary(p, expression, T_MUL, p.types[source].element);
    }
    let kind = p.nodes[expression].kind;
    if kind == N_INTEGER || kind == N_FLOAT || kind == N_ARRAY && expected_kind == TY_ARRAY || kind == N_NULL || kind == N_STRING {
        p.nodes[expression].type_id = expected as i32;
    }
    return expected;
}
fn check_wrap_borrow(p: Program&, c: Checker&, node: i64, ref_ty: i64, writable_tok: i64 = -1) {
    let root = check_place_root(p, node);
    if writable_tok >= 0 && (p.types[ref_ty].flags & TF_CONST) == 0 { check_named_writable(p, c, root, writable_tok); }
    let root_kind = check_reference_kind(p, node);
    check_require_referenceable(p, c, node);
    check_wrap_unary(p, node, T_BITAND, ref_ty);
    check_add_root(c, node, root, root_kind);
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
    check_copy_roots(c, node, inner);
    if c.linear_used || type_holds_linear(p, selected) { lin_note_fresh(p, c, node, selected); }
    return selected;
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
    let linear_val = !c.skip_linear_consume && (c.linear_used || (ty >= 0 && type_is_linear(p, ty))) && ty >= 0 && !lin_holds_nothing(p, node) && type_holds_linear(p, ty);
    var keep_linear = false;
    if linear_val && (expected < 0 || expected == TYPE_VOID) {
        if !lin_is_storage_place(p, c, node) { keep_linear = p.types[ty].kind == TY_REF && p.types[ty].length_storage < 0; }
        else if type_is_linear(p, ty) { ty = type_borrowed_of(p, ty); p.nodes[node].type_id = ty as i32; }
    }
    var via_ref = false;
    if ty >= 0 && p.types[ty].kind == TY_REF && (expected < 0 || p.types[expected].kind != TY_REF) {
        let element = p.types[ty].element;
        if !keep_linear && (expected >= 0 || (p.types[ty].flags & TF_OPTIONAL) == 0 && (check_size_class(p, element, 0) == 0 || p.types[element].storage == 1)) {
            if (p.types[ty].flags & TF_OPTIONAL) != 0 { diagnose(p, p.nodes[node].token, "optional reference must be narrowed before dereferencing"); }
            check_wrap_unary(p, node, T_MUL, element); ty = element; via_ref = true;
        }
    }
    let numeric = check_numeric_value_type(p, ty);
    if numeric != ty && !type_is_linear(p, ty) && (expected < 0 || p.types[expected].kind != TY_REF) {
        // The explicit conversion keeps its destination metadata, including
        // index bounds; consumers can adapt the resulting numeric value.
        if p.nodes[node].kind != N_CAST && p.types[ty].index_type < 0 { p.nodes[node].type_id = numeric as i32; }
        ty = numeric;
    }
    let binds_ref = expected >= 0 && p.types[expected].kind == TY_REF && ty >= 0 && p.types[ty].kind != TY_REF;
    let moved = linear_val && !binds_ref && ty >= 0 && type_holds_linear(p, ty);
    let out = check_expect(p, c, node, ty, expected);
    if moved && c.reachable && expected >= 0 && expected != TYPE_VOID && type_holds_linear(p, expected) {
        lin_consume(p, c, node, via_ref);
    }
    return out;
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

recursive fn check_narrow_condition(p: Program&, c: Checker&, node: i64, sense: bool, linear_only: bool = false) {
    if node < 0 { return; }
    let kind = p.nodes[node].kind;
    if kind == N_UNARY && p.nodes[node].integer == T_NOT { check_narrow_condition(p, c, p.nodes[node].left, !sense, linear_only); return; }
    if kind == N_BINARY {
        let op = p.nodes[node].integer; let n_left = p.nodes[node].left; let n_right = p.nodes[node].right;
        if op == T_ANDAND && sense || op == T_OROR && !sense {
            check_narrow_condition(p, c, n_left, sense, linear_only);
            if !linear_only { check_logical_apply(c, node); }
            check_narrow_condition(p, c, n_right, sense, linear_only); return;
        }
        if op == T_EQ || op == T_NEQ || op == T_DOTEQ || op == T_DOTNEQ {
            var value = -1;
            if p.nodes[n_left].kind == N_NULL { value = n_right; }
            if p.nodes[n_right].kind == N_NULL { value = n_left; }
            if value >= 0 { check_narrow_condition(p, c, value, sense == (op == T_NEQ || op == T_DOTNEQ), linear_only); }
            return;
        }
    }
    if kind != N_NAME { return; }
    let sym = p.nodes[node].symbol;
    if sym < 0 { return; }
    let declared = p.symbols[sym].type_id; let vi = check_variable_index(c, sym);
    if declared < 0 || vi < 0 || p.types[declared].kind != TY_REF { return; }
    if !sense {
        if c.linear_used && c.variables[vi].linear && (p.types[declared].flags & TF_OPTIONAL) != 0 && c.variables[vi].lin_state == LS_HELD {
            lin_set(c, vi, LS_EMPTY, c.variables[vi].lin_empty, 0, node);
        }
        return;
    }
    if linear_only { return; }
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
    if type_is_linear(p, ty) && !type_linear_emptyable(p, ty) {
        var msg: u8[>..] = []; diag_append_type(p, ty, msg);
        msg.append(" is a linear value with no empty state: only what produces one makes one");
        diagnose(p, token, msg); return -1;
    }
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
    var child = n_first; var elem_idx = 0;
    while child >= 0 {
        let cp = coro_path_push(c, node, elem_idx, elem_idx);
        let ty = check_index_value(p, child, check_value(p, c, child, element)); check_slot_value(p, c, child, element, true);
        coro_path_pop(c, cp);
        if element < 0 { element = ty; }
        check_copy_roots(c, node, child); child = p.nodes[child].next; elem_idx += 1;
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
        if element >= 0 && type_holds_linear(p, element) {
            diagnose(p, n_tok, "array repetition copies its element, which cannot hold a linear value");
        }
    }
    if expected >= 0 && p.types[expected].kind == TY_ARRAY {
        check_array_element(p, c, element, p.types[expected].array_kind, n_tok);
        let d: const Type& = p.types[expected];
        if d.array_kind == A_FIXED && (count < 0 || d.count != count) { diagnose(p, n_tok, "array literal length does not match its fixed destination"); }
        if d.array_kind == A_LIMITED && d.count >= 0 && count > d.count { diagnose(p, n_tok, "array literal exceeds its destination capacity"); }
        return expected;
    }
    if n_first < 0 && n_right < 0 && expected >= 0 && p.types[expected].kind == TY_SLICE && type_holds_linear(p, expected) {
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
            while field >= 0 && (p.nodes[field].flags & (F_PAD | F_HIDDEN)) != 0 { field = p.nodes[field].next; }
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
    if p.types[ty].coro_inst >= 0 {
        let ci_id = p.types[ty].coro_inst as i64;
        coro_settle_frame(p, c, ci_id, n_tok);
        let cdecl = p.coro.insts[ci_id].decl as i64;
        if cdecl >= 0 && p.coro.decls[cdecl].deprecated {
            check_warn_deprecated_fn(p, n_tok, p.coro.decls[cdecl].fn_node);
        }
    }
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
            if (b_flags & F_DEFAULT) == 0 { seen_named = true; }
            field, ord = check_find_member(p, c, first, b_tok, true);
            if field >= 0 && (p.nodes[field].flags & F_HIDDEN) != 0 && (b_flags & F_DEFAULT) == 0 {
                diagnose(p, b_tok, "coroutine state field cannot be initialized in a frame literal");
                field = -1;
            }
        } else {
            if (b_flags & F_DEFAULT) == 0 { seen_positional = true; }
            while positional >= 0 && (p.nodes[positional].flags & (F_PAD | F_HIDDEN)) != 0 { positional = p.nodes[positional].next; }
            field = positional; if positional >= 0 { positional = p.nodes[positional].next; }
        }
        if field < 0 {
            if b_tok >= 0 { diag_missing_member(p, b_tok, "record initializer names no field: `", ty, "field", b_tok, first, "fields"); }
            else { diag_type_err(p, b_tok, "record initializer names no field: too many positional initializers for `", ty); }
        }
        else {
            var ui = used.first;
            while ui >= 0 {
                if c.integer_work[ui].value == field {
                    diag_tok_err(p, b_tok, "field initialized more than once: `", p.nodes[field].token);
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
                if (f_flags & F_HIDDEN) != 0 {
                    init = new_node(p, N_BINDING, f_tok); p.nodes[init].symbol = field as i32; p.nodes[init].type_id = f_type_id;
                    p.nodes[init].right = -1; p.nodes[init].flags |= F_DEFAULT | F_HIDDEN;
                } else if f_right < 0 && (n_flags & F_DEFAULT) == 0 && !(f_type_id >= 0 && p.types[f_type_id].kind == TY_REF && (p.types[f_type_id].flags & TF_OPTIONAL) != 0) {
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
    binding = ordered; var rec_idx = 0;
    while binding >= 0 {
        let field = p.nodes[binding].symbol; let value = p.nodes[binding].right;
        let b_tok = p.nodes[binding].token; let b_flags = p.nodes[binding].flags;
        let b_type_id = p.nodes[binding].type_id; let b_next = p.nodes[binding].next;
        if (b_flags & F_HIDDEN) != 0 { binding = b_next; continue; }
        let cp = coro_path_push(c, node, rec_idx, rec_idx);
        if value < 0 { diagnose(p, b_tok, "field initializer is missing"); }
        else if (b_flags & F_DEFAULT) != 0 { let def_val = check_field_default(p, c, field, n_tok, 0, self_type, value); p.nodes[binding].right = def_val as i32; }
        else if !check_self_init(p, c, value, field, self_type) { check_value(p, c, value, b_type_id); check_slot_value(p, c, value, b_type_id, true); }
        coro_path_pop(c, cp);
        check_copy_roots(c, node, p.nodes[binding].right); binding = b_next; rec_idx += 1;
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
        if same_bytes(name, "assert") { return 3; } if same_bytes(name, "abort") { return 4; }
        if same_bytes(name, "append") { return 25; } if same_bytes(name, "alloc_index") { return 30; }
        if same_bytes(name, "alloc_ref") { return 31; } if same_bytes(name, "alloc_slice") { return 33; }
    } else if first == 'b' { if same_bytes(name, "bytes_of") { return 17; } }
    else if first == 'c' {
        if same_bytes(name, "copy") { return 15; } if same_bytes(name, "cap") { return 22; }
        if same_bytes(name, "clear") { return 29; } if same_bytes(name, "check_length") { return 39; }
    } else if first == 'd' { if same_bytes(name, "default") { return 14; } }
    else if first == 'e' {
        if same_bytes(name, "exit") { return 5; } if same_bytes(name, "embed_shader") { return 19; }
        if same_bytes(name, "embed_file") { return 20; }
    } else if first == 'f' {
        if same_bytes(name, "format") { return 2; } if same_bytes(name, "from_bytes") { return 18; }
        if same_bytes(name, "free") { return 32; } if same_bytes(name, "free_slice") { return 35; }
    } else if first == 'h' { if same_bytes(name, "hardware_threads") { return 6; } }
    else if first == 'i' { if same_bytes(name, "index_of") { return 23; } }
    else if first == 'l' { if same_bytes(name, "len") { return 21; } }
    else if first == 'm' { if same_bytes(name, "move_from") { return 40; } }
    else if first == 'p' {
        if same_bytes(name, "print") { return 0; } if same_bytes(name, "push") { return 24; }
        if same_bytes(name, "pop") { return 26; } if same_bytes(name, "pop_n") { return 27; }
    } else if first == 'q' {
        if same_bytes(name, "qput") { return 10; } if same_bytes(name, "qget") { return 11; }
        if same_bytes(name, "qpoll") { return 12; } if same_bytes(name, "qlimit") { return 13; }
    } else if first == 'r' {
        if same_bytes(name, "resize") { return 28; } if same_bytes(name, "realloc_slice") { return 34; }
        if same_bytes(name, "range_index") { return 38; } if same_bytes(name, "replace") { return 42; }
        if same_bytes(name, "resume") { return 43; } if same_bytes(name, "result") { return 44; }
    } else if first == 's' {
        if same_bytes(name, "str") { return 1; } if same_bytes(name, "src_file") { return 36; }
        if same_bytes(name, "src_line") { return 37; }
    } else if first == 't' {
        if same_bytes(name, "thread_spawn") { return 7; } if same_bytes(name, "thread_spawn_contained") { return 8; }
        if same_bytes(name, "thread_wait") { return 9; } if same_bytes(name, "to_bytes") { return 16; }
        if same_bytes(name, "take") { return 41; }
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
    for value in [receiver, -root - 10] {
        var at = check_root_head(c, value);
        while at >= 0 {
            let r = c.roots[at]; at = r.next as i64;
            if r.root >= 0 && r.root as i64 != root { check_note_effect(p, c, r.root as i64, 2); }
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
        let argument = check_list_at(c, args, index); let type_id = type_borrowed_of(p, p.nodes[argument].type_id);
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
recursive fn check_pool_flags(p: Program&, c: Checker&, receiver: i64, expression_roots: bool = false) -> i64 {
    let type_id = p.nodes[receiver].type_id;
    if type_id >= 0 && p.types[type_id].kind == TY_REF && (p.types[type_id].flags & TF_OPTIONAL) != 0 { return 0; }
    if type_id >= 0 && (p.types[type_id].flags & F_REUSABLE) != 0 { return p.types[type_id].flags & (F_REUSABLE | F_REUSABLE_SLICES); }
    let kind = p.nodes[receiver].kind;
    if kind == N_IF || kind == N_MATCH || kind == N_BLOCK || kind == N_LOOP {
        if !check_is_value_cfg(p, receiver, true) { return 0; }
        var values = CheckList {}; check_collect_value_leaves(p, c, receiver, values, 3);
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

recursive fn check_replace_and_recheck(p: Program&, c: Checker&, node: i64, replacement: i64) -> i64 {
    if replacement < 0 { return -1; }
    let next = p.nodes[node].next; let scope = p.nodes[node].scope;
    node_copy(p, node, replacement); p.nodes[node].next = next; p.nodes[node].scope = scope;
    return check_expression(p, c, node, -1);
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
    if builtin == 24 || builtin == 25 || builtin == 27 || builtin == 30 || builtin == 31 ||
       builtin == 32 || builtin == 33 || builtin == 35 { minimum = 2; maximum = 2; }
    if builtin == 23 || builtin == 28 || builtin == 38 || builtin == 39 { minimum = 2; maximum = 3; }
    if builtin == 34 { minimum = 3; maximum = 3; }
    if builtin == 40 { minimum = 2; maximum = 2; }
    if builtin == 41 { minimum = 1; maximum = 1; }
    if builtin == 42 { minimum = 2; maximum = 2; }
    if builtin == 43 { minimum = 1; maximum = 2; }
    if builtin == 44 { minimum = 1; maximum = 1; }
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
        if result >= 0 && type_holds_linear(p, result) { diagnose(p, n.token, "a linear value cannot be copied; pass it on, or borrow it through a reference"); }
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
        if ty >= 0 && (check_contains_refs(p, ty, 0) || type_holds_linear(p, ty) || root_struct_type(p, ty) || p.types[ty].kind == TY_ARRAY && p.types[ty].element < 0 || p.types[ty].kind == TY_VOID || p.types[ty].kind == TY_FN) { diagnose(p, n.token, "queue messages must be flat values with a concrete element type"); }
        result = TYPE_BOOL;
    } else if builtin == 11 || builtin == 12 || builtin == 13 {
        if type_argument < 0 { diagnose(p, n.token, "queue builtin requires an explicit message type"); return -1; }
        if check_contains_refs(p, type_argument, 0) || type_holds_linear(p, type_argument) || root_struct_type(p, type_argument) || p.types[type_argument].kind == TY_VOID || p.types[type_argument].kind == TY_FN { diagnose(p, n.token, "queue message type must be flat"); }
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
            } else if coro_holds_frame(p, element) {
                diagnose(p, n.token, "from_bytes cannot construct a coroutine frame: a suspended frame's state cannot be verified from raw bytes");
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
        return check_replace_and_recheck(p, c, node, replacement);
    } else if builtin == 19 || builtin == 20 {
        watch_chk_glob_var_writes += 1;
        if c.initializing_globals { watch_chk_glob_embeds += 1; }
        for i in 0..args.count { check_value(p, c, check_list_at(c, args, i), TYPE_STRING); }
        let replacement = if builtin == 20 { source_embed_file(p, node, check_list_at(c, args, 0)) } else { source_embed_shader(p, node) };
        return check_replace_and_recheck(p, c, node, replacement);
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
    } else if builtin == 41 || builtin == 42 {
        c.linear_used = true;
        let arg0 = check_list_at(c, args, 0);
        var a0_ty = check_single_expression(p, c, arg0);
        if a0_ty < 0 { return -1; }
        var deref = false;
        var t = a0_ty;
        if !type_holds_linear(p, t) && p.types[t].kind == TY_REF {
            if (p.types[t].flags & TF_OPTIONAL) != 0 {
                diagnose(p, p.nodes[arg0].token, "optional reference must be narrowed before dereferencing");
            }
            deref = true;
            t = p.types[t].element;
        } else if !check_addressable(p, arg0) {
            diagnose(p, p.nodes[arg0].token, if builtin == 41 { "take requires an addressable place holding a linear value" } else { "replace requires an addressable place holding a linear value" });
            return -1;
        }
        let is_var_node = !deref && p.nodes[arg0].kind == N_NAME && p.nodes[arg0].symbol >= 0;
        let lhs_vi = if is_var_node { check_variable_index(c, p.nodes[arg0].symbol) } else { -1 };
        if lhs_vi >= 0 && p.symbols[p.nodes[arg0].symbol].type_id >= 0 { t = p.symbols[p.nodes[arg0].symbol].type_id; }
        if t < 0 || !type_holds_linear(p, t) {
            diagnose(p, n.token, if builtin == 41 { "take moves a linear value out of a place holding one, and this place holds none" } else { "replace exchanges a linear value in a place holding one, and this place holds none" });
            return -1;
        }
        if !type_linear_tracked(p, t) {
            diagnose(p, n.token, if builtin == 41 { "take moves one linear value; an array's elements leave one at a time, by pop" } else { "replace exchanges one linear value; an array's elements enter and leave one at a time, by push and pop" });
            return -1;
        }
        if builtin == 41 && !type_linear_emptyable(p, t) {
            var msg: u8[>..] = []; msg.append("take leaves its place empty, and "); diag_append_type(p, t, msg);
            msg.append(" has no empty value: only an optional reference (linear T?), a slice (linear T[:]) and a struct of those do");
            diagnose(p, n.token, msg); return -1;
        }
        let place_ro = if deref { (p.types[a0_ty].flags & TF_CONST) != 0 } else { check_readonly(p, c, arg0, true) };
        let base_vi, bits, whole, tracked = lin_path(p, c, arg0);
        if tracked && base_vi >= 0 { check_environment_note(p, c, c.variables[base_vi].symbol); }
        let whole_lin_var = tracked && whole && base_vi >= 0 && base_vi == lhs_vi && c.variables[base_vi].linear;
        if builtin == 41 {
            if whole_lin_var {
                lin_use_var(p, c, base_vi, arg0);
                if c.variables[base_vi].lin_state == LS_CLAIMED {
                    var msg: u8[>..] = []; msg.append(token_text(p, p.symbols[c.variables[base_vi].symbol].name_token));
                    msg.append(" is released by the defer"); lin_append_where(p, c.variables[base_vi].lin_at, msg);
                    msg.append(": taking it as well would release it twice");
                    diagnose(p, n.token, msg);
                }
                let full = lin_leaf_mask(p, p.symbols[c.variables[base_vi].symbol].type_id, n.token);
                lin_set(c, base_vi, LS_EMPTY, full, 0, arg0);
            } else if tracked {
                if c.in_defer_scope_depth >= 0 && !lin_scope_is_inside(c, c.variables[base_vi].lin_scope, c.in_defer_scope_depth) {
                    diagnose(p, n.token, "a defer claims a whole linear variable, not a field of one: take the field into a variable of its own, and release that");
                }
                if !c.variables[base_vi].linear && place_ro {
                    diagnose(p, n.token, "cannot take through a non-writable value: take writes the empty value back");
                }
                let bv = c.variables[base_vi];
                lin_set(c, base_vi, bv.lin_state, bv.lin_empty | bits, bv.lin_claim, bv.lin_at);
            } else if place_ro {
                diagnose(p, n.token, "cannot take through a non-writable value: take writes the empty value back");
            }
            result = check_loaded_type(p, t);
            check_copy_roots(c, node, arg0);
        } else {
            let arg1 = check_list_at(c, args, 1);
            if whole_lin_var {
                lin_use_var(p, c, base_vi, arg0);
                if c.variables[base_vi].lin_state == LS_CLAIMED {
                    var msg: u8[>..] = []; msg.append(token_text(p, p.symbols[c.variables[base_vi].symbol].name_token));
                    msg.append(" is released by the defer"); lin_append_where(p, c.variables[base_vi].lin_at, msg);
                    msg.append(": the value replace returns would be released as well");
                    diagnose(p, n.token, msg);
                }
                lin_set(c, base_vi, LS_HELD, 0, 0, -1);
            } else if place_ro && !(lhs_vi >= 0 && c.variables[lhs_vi].linear) {
                diagnose(p, n.token, "cannot replace through a non-writable value");
            }
            check_value(p, c, arg1, t);
            check_slot_value(p, c, arg1, t, true);
            if check_contains_refs(p, t, 0) { check_store_roots(p, c, check_place_root(p, arg0), arg1); }
            let keep = if tracked && base_vi >= 0 { c.variables[base_vi].lin_empty & ~bits } else { 0 as u32 };
            lin_note_fill(p, c);
            if tracked && base_vi >= 0 {
                let bv = c.variables[base_vi];
                let new_empty = if whole_lin_var && type_is_linear(p, t) && type_linear_emptyable(p, t) && lin_holds_nothing(p, arg1) {
                    lin_leaf_mask(p, t, n.token)
                } else if whole_lin_var && !type_is_linear(p, t) {
                    lin_lit_empty_leaves(p, arg1, t)
                } else {
                    keep
                };
                let new_state = if whole_lin_var && type_is_linear(p, t) && type_linear_emptyable(p, t) && lin_holds_nothing(p, arg1) { LS_EMPTY } else { bv.lin_state };
                lin_set(c, base_vi, new_state, new_empty, bv.lin_claim, bv.lin_at);
            }
            result = check_loaded_type(p, t);
            check_copy_roots(c, node, arg0);
        }
    } else if builtin == 43 {
        return coro_check_resume(p, c, node, args);
    } else if builtin == 44 {
        return coro_check_result(p, c, node, args);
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
            if actual >= 0 && type_is_linear(p, actual) { actual = type_borrowed_of(p, actual); }
            if actual >= 0 && p.types[actual].kind != TY_REF && check_addressable(p, argument) && check_same_type(p, check_storage_type(p, argument), element) {
                var flags = 0; if check_readonly(p, c, argument, true) { flags |= TF_CONST; }
                let reference = check_type(p, TY_REF, element, 0, -1, flags);
                actual = check_expect(p, c, argument, actual, reference);
            }
            if actual < 0 || p.types[actual].kind != TY_REF || (p.types[actual].flags & TF_OPTIONAL) != 0 || p.types[actual].length_storage >= 0 || !check_same_type(p, p.types[actual].element, element) {
                diagnose(p, n.token, "index_of requires a reference to an element of its array owner");
            }
            if args.count == 3 {
                let reason = check_list_at(c, args, 2);
                check_value(p, c, reason, TYPE_STRING);
                if p.nodes[reason].kind != N_STRING {
                    diagnose(p, p.nodes[reason].token, ".index_of takes its abort message as a string literal");
                }
            }
        }
        if element >= 0 && type_holds_linear(p, element) {
            c.linear_used = true;
            let copies_lin = builtin == 25 || builtin == 40 || (builtin == 28 && args.count == 3) || (builtin >= 30 && builtin <= 35);
            let drops_lin = builtin == 27 || builtin == 29 || (builtin == 28 && args.count == 2);
            if copies_lin {
                diagnose(p, n.token, "this array operation is not available on elements holding linear values, which enter one at a time by push and are never copied");
            }
            if drops_lin && !lin_in_trusted(p, c) {
                diagnose(p, n.token, "this array operation would drop linear elements without accounting for them: pop each element, or call it inside a trusted fn");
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
                else if element >= 0 && p.types[element].kind == TY_REF {
                    result = check_loaded_type(p, element);
                    if type_is_linear(p, element) { result = type_borrowed_of(p, result); }
                    check_copy_roots(c, node, check_list_at(c, args, 1));
                } else {
                    var flags = 0;
                    if element >= 0 && (p.types[element].storage == 1 || type_is_linear(p, element)) { flags |= TF_CONST; }
                    let pt = if element >= 0 && type_is_linear(p, element) { type_borrowed_of(p, element) } else { element };
                    result = check_type(p, TY_REF, pt, 0, -1, flags); check_add_root(c, node, root, 1);
                }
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
        var message: u8[>..] = []; message.push('.'); message.append(if builtin == 39 { "check_length" } else { "range_index" }); message.append(" needs fixed-size elements: ");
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
            var message: u8[>..] = []; message.push('.'); message.append(if builtin == 39 { "check_length" } else { "range_index" }); message.append(" takes its abort message as a string literal");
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
        if !(ty == TYPE_I64 || ty == TYPE_BOOL || ty == TYPE_F64) {
            ty = check_value_annotation(p, c, p.nodes[param].left, ty);
            if ty >= 0 && p.types[ty].kind == TY_GENERIC { generic = true; }
            if check_has_generic(p, ty, 0) { generic = true; }
        }
        p.nodes[param].type_id = ty as i32;
        let ps = check_declare(p, c, param, c.scope); p.symbols[ps].type_id = ty;
        let vi = check_variable_index(c, ps); check_set_assigned(c, vi, true, true);
        lin_track(p, c, vi);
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
    check_environment_add(p, c, CheckEnvironment { symbol: symbol, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed, readonly: v.readonly, lin_state: v.lin_state, lin_empty: v.lin_empty });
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
           !check_same_type(p, current.narrowed, previous.narrowed) || current.readonly != previous.readonly ||
           (c.linear_used && (current.lin_state != previous.lin_state || current.lin_empty != previous.lin_empty)) { return false; }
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
    let want_layout = c.layout_depth > 0;
    let is_coro_resume = (p.nodes[original].flags & F_CORO_RESUME_FN) != 0;
    if !want_layout && !is_coro_resume && bindings.count == 0 && check_environment_same(p, c, original, token) {
        if (p.nodes[original].flags & F_CHECKED) == 0 && !check_need_active(c, original) { return p.nodes[original].symbol; }
        if check_reuse_needs(p, c, original, token) { return p.nodes[original].symbol; }
    }
    let bh = check_spec_bindings_hash(p, c, original, bindings, true);
    var spec_id = check_spec_hash_head(c, bh);
    while spec_id >= 0 {
        let spec: const CheckSpecialization& = c.specializations[spec_id]; spec_id = spec.next_hash;
        if spec.layout_only != want_layout || spec.original != original || spec.binding_hash != bh || spec.binding_count != bindings.count { continue; }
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
    check_add_specialization(c, CheckSpecialization { original: original, symbol: symbol, binding_start: start, binding_count: bindings.count, binding_hash: bh, layout_only: want_layout });
    if watch_active { wchk_record_spec_bind_hash(p, c, copy, bindings); }
    let saved = c.scope;
    let orig_scope = p.nodes[original].scope;
    c.scope = if orig_scope >= 0 && orig_scope < c.scopes.len && (p.nodes[original].flags & F_CORO_RESUME_FN) == 0 && p.nodes[original].type_id >= 0 { c.scopes[orig_scope].parent } else if orig_scope >= 0 { orig_scope } else { 0 };
    check_enter(c, copy);
    for b_index in 0..bindings.count { let b = check_binding_at(c, bindings, b_index);
        if p.nodes[b.parameter].token < 0 || p.nodes[original].kind == N_FUNCTION_VALUE && b.parameter == original { continue; }
        if is_coro_resume && p.nodes[b.parameter].kind != N_TYPE_PARAM { continue; }
        let binding = new_node(p, N_TYPE_PARAM, p.nodes[b.parameter].token); p.nodes[binding].type_id = b.value as i32;
        check_declare(p, c, binding, c.scope);
    }
    p.nodes[copy].scope = c.scope as i32;
    push_instantiation(p, original, token);
    if is_coro_resume {
        coro_check_resume_copy(p, c, copy, token);
    } else {
        check_prepare_function(p, c, copy); check_mark_literal_parameters(p, c, original, copy, bindings); check_function(p, c, copy);
    }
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
fn check_exact_borrow(p: Program&, c: Checker&, node: i64, expected: i64) -> bool {
    if expected < 0 || p.types[expected].kind != TY_REF || p.types[expected].length_storage >= 0 || (p.types[expected].flags & TF_OPTIONAL) != 0 { return false; }
    if node < 0 || check_bottom(p, node) { return true; }
    if !check_is_value_cfg(p, node, true) {
        return check_addressable(p, node) && check_operation_same(p, check_storage_type(p, node), p.types[expected].element) ||
               p.nodes[node].type_id >= 0 && p.types[p.nodes[node].type_id].kind == TY_REF && check_operation_same(p, p.nodes[node].type_id, expected);
    }
    var leaves = CheckList {};
    if !check_collect_value_leaves(p, c, node, leaves, 11) { return false; }
    for index in 0..leaves.count {
        let lf = check_list_at(c, leaves, index);
        if !(check_addressable(p, lf) && check_operation_same(p, check_storage_type(p, lf), p.types[expected].element) ||
             p.nodes[lf].type_id >= 0 && p.types[p.nodes[lf].type_id].kind == TY_REF && check_operation_same(p, p.nodes[lf].type_id, expected)) { return false; }
    }
    return true;
}

fn check_argument_inference(p: Program&, c: Checker&, node: i64, formal: i64, function_node: i64 = -1, parameter: i64 = -1) -> i64 {
    var actual: i64 = p.nodes[node].type_id;
    if actual >= 0 && function_node >= 0 && p.nodes[function_node].kind == N_FUNCTION_VALUE && parameter >= 0 && p.nodes[parameter].left < 0 {
        let n = p.nodes[node];
        if (n.kind == N_IF || n.kind == N_MATCH || n.kind == N_BLOCK || n.kind == N_LOOP) && p.types[actual].kind == TY_REF && (p.types[actual].flags & (TF_OPTIONAL | TF_LINEAR)) == 0 {
            return p.types[actual].element;
        }
        if p.types[actual].kind == TY_REF && p.types[actual].length_storage >= 0 {
            var loaded = check_loaded_type(p, actual);
            if type_is_linear(p, loaded) { loaded = type_borrowed_of(p, loaded); }
            if p.types[actual].pool < 0 && check_readonly(p, c, node) { return check_const_type(p, loaded); }
            return loaded;
        }
        if type_is_linear(p, actual) { return type_borrowed_of(p, actual); }
        // A non-fixed lvalue or linear-holding struct lvalue binds an untyped block parameter by reference (§4.1, §5.5).
        if p.types[actual].kind != TY_REF && (check_size_class(p, actual, 0) > 0 || type_holds_linear(p, actual)) && check_addressable(p, node) {
            var flags = 0; if check_readonly(p, c, node) { flags |= TF_CONST; }
            return check_type(p, TY_REF, actual, 0, -1, flags);
        }
        return actual;
    }
    if actual < 0 || formal < 0 || p.types[formal].kind != TY_GENERIC { return actual; }
    if type_is_linear(p, actual) && !type_is_linear(p, formal) { actual = type_borrowed_of(p, actual); }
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
    if check_is_value_cfg(p, node, true) {
        var leaves = CheckList {};
        if !check_collect_value_leaves(p, c, node, leaves, 11, depth) { return false; }
        for index in 0..leaves.count { if !check_literal_argument(p, c, check_list_at(c, leaves, index), depth + 1) { return false; } }
        return true;
    }
    let n: const Node& = p.nodes[node];
    if n.kind == N_ARRAY || n.kind == N_FILL {
        var child = n.first;
        while child >= 0 { if !check_literal_argument(p, c, child, depth + 1) { return false; } child = p.nodes[child].next; }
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
    if c.return_root_lists.len <= value.function_node {
        c.return_root_lists.resize(value.function_node + 1, CheckEffectList {});
    }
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
        }
    }
    if (p.nodes[function_node].flags & F_NONLOCAL) != 0 && c.function_node >= 0 { p.nodes[c.function_node].flags |= F_NONLOCAL; }
    if c.linear_used && function_node >= 0 && function_node < c.linear_effect_heads.len {
        var le: i64 = c.linear_effect_heads[function_node];
        while le >= 0 {
            let eff = c.linear_effects[le]; le = eff.next;
            if eff.param_slot < 0 {
                let vi = eff.variable;
                if vi >= 0 && vi < c.variables.len {
                    let at_node = if eff.at >= 0 { eff.at } else { node };
                    lin_set(c, vi, eff.state, eff.empty, eff.claim, at_node);
                }
            } else if eff.empty != 0 && eff.param_slot < args.count {
                var cur = check_list_at(c, args, eff.param_slot);
                while cur >= 0 && p.nodes[cur].kind == N_UNARY { cur = p.nodes[cur].left; }
                if cur >= 0 && p.nodes[cur].kind == N_NAME {
                    var avi = check_variable_index(c, p.nodes[cur].symbol);
                    if avi >= 0 && c.variables[avi].linear_alias >= 0 { avi = c.variables[avi].linear_alias; }
                    if avi >= 0 && (c.variables[avi].linear || c.variables[avi].linear_borrow) {
                        let av: const CheckVariable& = c.variables[avi];
                        let ht = if av.narrowed >= 0 { av.narrowed } else { p.symbols[av.symbol].type_id };
                        if av.linear_borrow || (ht >= 0 && (if p.types[ht].kind == TY_REF && p.types[ht].length_storage < 0 { type_is_linear(p, ht) } else { type_linear_pointee(p, ht) >= 0 })) {
                            lin_set(c, avi, av.lin_state, av.lin_empty | eff.empty, av.lin_claim, av.lin_at);
                        }
                    }
                }
            }
        }
    }
}

// Dispatch borrows every contributing storage branch, retaining its authority.
fn check_dispatch_readonly(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 || check_bottom(p, node) { return false; }
    if !check_is_value_cfg(p, node, true) { return check_borrow_readonly(p, c, node); }
    var leaves = CheckList {}; check_collect_value_leaves(p, c, node, leaves, 3);
    for index in 0..leaves.count { if check_borrow_readonly(p, c, check_list_at(c, leaves, index)) { return true; } }
    return false;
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
    return builtin == 2 || builtin == 16 || builtin == 17 || (builtin >= 23 && builtin <= 40);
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
fn check_funval_copy(p: Program&, c: Checker&, node: i64, expected: i64) {
    if node < 0 || check_bottom(p, node) || expected < 0 || p.types[expected].kind == TY_REF || check_size_class(p, expected, 0) == 0 { return; }
    var leaves = CheckList {};
    if check_is_value_cfg(p, node, true) { check_collect_value_leaves(p, c, node, leaves, 3); }
    else { check_list_push(c, leaves, node); }
    for index in 0..leaves.count {
        let lf = check_list_at(c, leaves, index); let n = p.nodes[lf];
        var source: i64 = n.type_id;
        if source >= 0 && p.types[source].kind == TY_REF && (p.types[source].flags & TF_OPTIONAL) == 0 { source = p.types[source].element; }
        // Within the returned value, a branch may name the function's own local,
        // which the return moves (upstream accepts it there, as for a call's own
        // block argument).
        if source >= 0 && check_size_class(p, source, 0) > 0 && (check_addressable(p, lf) || n.type_id >= 0 && p.types[n.type_id].kind == TY_REF) &&
           !(c.returning && check_own_local(p, c, lf)) {
            diagnose(p, n.token, "non-fixed storage requires explicit copy when passed or stored by value");
        }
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
    if (n_flags & F_SYNTHETIC) == 0 {
        var coro_cand = -1;
        if member { coro_cand = member_symbol; }
        else if callee_kind == N_NAME { coro_cand = check_lookup_name(p, c, callee_node, S_FUNCTION); }
        if coro_cand >= 0 && (p.symbols[coro_cand].flags & S_FUNCTION) != 0 && (p.symbols[coro_cand].flags & S_BUILTIN) == 0 &&
           p.symbols[coro_cand].node >= 0 && (p.nodes[p.symbols[coro_cand].node].flags & F_CORO) != 0 {
            return coro_check_call(p, c, node, callee_node, coro_cand, expected);
        }
    }
    var args = CheckList {}; var argument = n_first; var arg_pos = 0;
    while argument >= 0 {
        let cp = coro_path_push(c, node, arg_pos, arg_pos);
        check_single_expression(p, c, argument);
        coro_path_pop(c, cp);
        check_list_push(c, args, argument); argument = p.nodes[argument].next; arg_pos += 1;
    }
    if n_third >= 0 {
        let cp = coro_path_push(c, node, arg_pos, arg_pos);
        check_expression(p, c, n_third, -1);
        coro_path_pop(c, cp);
        check_list_push(c, args, n_third);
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
        var allow_builtin = builtin >= 0 && (!member || first < 0) && (callee_aux <= 1 || callee_int >= 0 && p.tokens[callee_int].kind == T_COLONCOLON);
        if allow_builtin && (builtin == 41 || builtin == 42) {
            if member { allow_builtin = false; }
            else if candidates.count > 0 {
                var arg0_lin = false;
                if args.count >= 1 {
                    let a0t = p.nodes[check_list_at(c, args, 0)].type_id;
                    arg0_lin = a0t >= 0 && (type_holds_linear(p, a0t) || (p.types[a0t].kind == TY_REF && type_holds_linear(p, p.types[a0t].element)));
                }
                if !arg0_lin { allow_builtin = false; }
            }
        }
        if !allow_builtin && (builtin == 43 || builtin == 44) && args.count >= 1 {
            var a0t: i64 = p.nodes[check_list_at(c, args, 0)].type_id;
            if a0t >= 0 && p.types[a0t].kind == TY_REF && (p.types[a0t].flags & TF_OPTIONAL) == 0 { a0t = p.types[a0t].element; }
            if a0t >= 0 && (p.types[a0t].coro_inst >= 0 || (p.types[a0t].kind == TY_STRUCT && p.types[a0t].declaration >= 0 && (p.nodes[p.types[a0t].declaration].flags & F_CORO) != 0)) {
                allow_builtin = true;
            }
        }
        if allow_builtin {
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
    check_prepare_function(p, c, function_node);
    p.nodes[node].symbol = best as i32; p.nodes[callee_node].symbol = best as i32;
    // Keep the linked argument list appendable when inserting defaults.
    if contextual.written < args.count {
        var written = CheckList {};
        for ordinal in 0..contextual.written { check_list_push(c, written, check_list_at(c, args, ordinal)); }
        args = written;
    }
    var formal = p.nodes[function_node].first; var index = 0; var last = -1; var arg_item = args.first;
    let alias_base = c.lin_alias_stack.len;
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
            let cp_arg = coro_path_push(c, node, index, index);
            if p.nodes[original].kind == N_FUNCTION_VALUE && p.nodes[formal].left < 0 { check_funval_copy(p, c, value, p.nodes[formal].type_id); }
            check_value(p, c, value, p.nodes[formal].type_id);
            // A named function's argument is never the returned value, so a
            // return does not move a local into it (§4.1); upstream keeps that
            // move for a block's argument within the returned expression, and
            // for what the argument itself constructs.
            let returning = c.returning;
            if p.nodes[original].kind != N_FUNCTION_VALUE { c.returning = false; }
            check_slot_value(p, c, value, p.nodes[formal].type_id);
            coro_path_pop(c, cp_arg);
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
    let lib_inst = (p.nodes[function_node].flags & (F_CHECKED | F_GENERIC)) == 0 && library_node(p, function_node);
    if lib_inst { push_instantiation(p, function_node, n_tok); }
    check_function(p, c, function_node);
    if lib_inst { pop_instantiation(p); }
    for ai in alias_base..c.lin_alias_stack.len { c.variables[c.lin_alias_stack[ai]].linear_alias = -1; }
    if c.lin_alias_stack.len > alias_base { c.lin_alias_stack.resize(alias_base, -1); }
    check_literal_arguments(p, c, function_node, args);
    let type_id = p.symbols[best].type_id;
    let result = p.types[type_id].element;
    if c.linear_used {
        var callee_fills = (p.nodes[function_node].flags & F_FILLS_LINEAR) != 0;
        if !callee_fills {
            for ci in 0..c.checking_count {
                if c.checking[ci].function_node == function_node { callee_fills = true; break; }
            }
        }
        if callee_fills { lin_note_fill(p, c); }
    }
    check_apply_call_effects(p, c, node, function_node, args);
    if c.linear_used { lin_call_may_propagate(p, c, node, function_node); }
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
        c.flow_trail.push(CheckFlowUndo { variable: vi, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed,
            lin_state: v.lin_state, lin_empty: v.lin_empty, lin_claim: v.lin_claim, lin_at: v.lin_at });
    }
    if narrowed >= 0 && v.narrowed < 0 { check_narrowed_add(c, vi); }
    c.variables[vi].assigned = assigned; c.variables[vi].maybeassigned = maybeassigned; c.variables[vi].narrowed = narrowed;
}
fn check_flow_set_full(c: Checker&, vi: i64, assigned: bool, maybeassigned: bool, narrowed: i64,
                       lin_state: i8, lin_empty: u32, lin_claim: i64, lin_at: i64) {
    let v: const CheckVariable& = c.variables[vi];
    if v.assigned == assigned && v.maybeassigned == maybeassigned && v.narrowed == narrowed &&
       v.lin_state == lin_state && v.lin_empty == lin_empty && v.lin_claim == lin_claim && v.lin_at == lin_at { return; }
    if v.born < c.flow_stamp {
        c.flow_trail.push(CheckFlowUndo { variable: vi, assigned: v.assigned, maybeassigned: v.maybeassigned, narrowed: v.narrowed,
            lin_state: v.lin_state, lin_empty: v.lin_empty, lin_claim: v.lin_claim, lin_at: v.lin_at });
    }
    if narrowed >= 0 && v.narrowed < 0 { check_narrowed_add(c, vi); }
    c.variables[vi].assigned = assigned; c.variables[vi].maybeassigned = maybeassigned; c.variables[vi].narrowed = narrowed;
    c.variables[vi].lin_state = lin_state; c.variables[vi].lin_empty = lin_empty;
    c.variables[vi].lin_claim = lin_claim; c.variables[vi].lin_at = lin_at;
}
inline fn lin_set(c: Checker&, vi: i64, state: i8, empty: u32, claim: i64, at: i64) {
    let v: const CheckVariable& = c.variables[vi];
    check_flow_set_full(c, vi, v.assigned, v.maybeassigned, v.narrowed, state, empty, claim, at);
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
        c.variables[vi].lin_state = entry.lin_state; c.variables[vi].lin_empty = entry.lin_empty;
        c.variables[vi].lin_claim = entry.lin_claim; c.variables[vi].lin_at = entry.lin_at;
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
                               old_assigned: entry.assigned, old_maybeassigned: entry.maybeassigned, old_narrowed: entry.narrowed,
                               lin_state: v.lin_state, lin_empty: v.lin_empty, lin_claim: v.lin_claim, lin_at: v.lin_at,
                               old_lin_state: entry.lin_state, old_lin_empty: entry.lin_empty, old_lin_claim: entry.lin_claim, old_lin_at: entry.lin_at };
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
fn lin_join_state(a_s: i8, a_e: u32, a_c: i64, a_a: i64, b_s: i8, b_e: u32, b_c: i64, b_a: i64) -> i8, u32, i64, i64 {
    if a_s == b_s && a_c == b_c {
        let at = if a_a >= 0 { a_a } else { b_a };
        return a_s, a_e & b_e, a_c, at;
    }
    if a_s == LS_EMPTY && b_s != LS_MIXED { return b_s, b_e, b_c, b_a; }
    if b_s == LS_EMPTY && a_s != LS_MIXED { return a_s, a_e, a_c, a_a; }
    let at = if a_s != LS_HELD { a_a } else { b_a };
    var claim: i64 = 0;
    if a_s == LS_MIXED { claim = a_c; } else if b_s == LS_MIXED { claim = b_c; }
    return LS_MIXED, 0, claim, at;
}
fn check_flow_merge(p: Program&, c: Checker&, vi: i64, left: CheckFlowUndo, right: CheckFlowUndo, left_reachable: bool, right_reachable: bool) {
    if !left_reachable {
        check_flow_set_full(c, vi, right.assigned, right.maybeassigned, right.narrowed, right.lin_state, right.lin_empty, right.lin_claim, right.lin_at);
        return;
    }
    if !right_reachable {
        check_flow_set_full(c, vi, left.assigned, left.maybeassigned, left.narrowed, left.lin_state, left.lin_empty, left.lin_claim, left.lin_at);
        return;
    }
    var narrowed = -1; if check_same_type(p, left.narrowed, right.narrowed) { narrowed = left.narrowed; }
    if c.linear_used && (c.variables[vi].linear || c.variables[vi].linear_borrow) {
        let ls, le, lc, la = lin_join_state(left.lin_state, left.lin_empty, left.lin_claim, left.lin_at,
                                            right.lin_state, right.lin_empty, right.lin_claim, right.lin_at);
        check_flow_set_full(c, vi, left.assigned && right.assigned, left.maybeassigned || right.maybeassigned, narrowed, ls, le, lc, la);
        return;
    }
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
        var l = CheckFlowUndo { variable: vi, assigned: r.old_assigned, maybeassigned: r.old_maybeassigned, narrowed: r.old_narrowed,
                                lin_state: r.old_lin_state, lin_empty: r.old_lin_empty, lin_claim: r.old_lin_claim, lin_at: r.old_lin_at };
        if c.variables[vi].seen == in_left {
            let f = c.flow_work[c.variables[vi].seen_at];
            l = CheckFlowUndo { variable: vi, assigned: f.assigned, maybeassigned: f.maybeassigned, narrowed: f.narrowed,
                                lin_state: f.lin_state, lin_empty: f.lin_empty, lin_claim: f.lin_claim, lin_at: f.lin_at };
            c.variables[vi].seen = paired;
        }
        let now = CheckFlowUndo { variable: vi, assigned: r.assigned, maybeassigned: r.maybeassigned, narrowed: r.narrowed,
                                  lin_state: r.lin_state, lin_empty: r.lin_empty, lin_claim: r.lin_claim, lin_at: r.lin_at };
        check_flow_merge(p, c, vi, l, now, left_reachable, right_reachable);
    }
    for index in left.first..left.first + left.count {
        let f = c.flow_work[index]; let vi = f.variable;
        if c.variables[vi].seen != in_left { continue; }
        let l = CheckFlowUndo { variable: vi, assigned: f.assigned, maybeassigned: f.maybeassigned, narrowed: f.narrowed,
                                lin_state: f.lin_state, lin_empty: f.lin_empty, lin_claim: f.lin_claim, lin_at: f.lin_at };
        let base = CheckFlowUndo { variable: vi, assigned: f.old_assigned, maybeassigned: f.old_maybeassigned, narrowed: f.old_narrowed,
                                   lin_state: f.old_lin_state, lin_empty: f.old_lin_empty, lin_claim: f.old_lin_claim, lin_at: f.old_lin_at };
        check_flow_merge(p, c, vi, l, base, left_reachable, right_reachable);
    }
}
fn check_join_value(p: Program&, c: Checker&, index: i64, assigned: bool, maybeassigned: bool, narrowed: i64,
                    lin_state: i8 = 0, lin_empty: u32 = 0, lin_claim: i64 = 0, lin_at: i64 = -1) {
    if c.flow_join[index].empty {
        c.flow_join[index].assigned = assigned; c.flow_join[index].maybeassigned = maybeassigned;
        c.flow_join[index].narrowed = narrowed; c.flow_join[index].empty = false;
        c.flow_join[index].lin_state = lin_state; c.flow_join[index].lin_empty = lin_empty;
        c.flow_join[index].lin_claim = lin_claim; c.flow_join[index].lin_at = lin_at;
        return;
    }
    c.flow_join[index].assigned = c.flow_join[index].assigned && assigned;
    c.flow_join[index].maybeassigned = c.flow_join[index].maybeassigned || maybeassigned;
    if !check_same_type(p, c.flow_join[index].narrowed, narrowed) { c.flow_join[index].narrowed = -1; }
    if c.linear_used {
        let j = c.flow_join[index];
        let ls, le, lc, la = lin_join_state(j.lin_state, j.lin_empty, j.lin_claim, j.lin_at,
                                            lin_state, lin_empty, lin_claim, lin_at);
        c.flow_join[index].lin_state = ls; c.flow_join[index].lin_empty = le;
        c.flow_join[index].lin_claim = lc; c.flow_join[index].lin_at = la;
    }
}
// Adds one state, a delta since the join's mark, to the meet started at
// tag; contribute false only registers its variables.
fn check_join_delta(p: Program&, c: Checker&, tag: i64, span: CheckSpan, contribute: bool) {
    for index in span.first..span.first + span.count {
        let d = c.flow_work[index]; let vi = d.variable; var at = c.variables[vi].seen_at;
        if c.variables[vi].seen != tag {
            c.variables[vi].seen = tag; at = c.flow_join.len; c.variables[vi].seen_at = at;
            c.flow_join.push(CheckFlowJoin { variable: vi, base_assigned: d.old_assigned, base_maybeassigned: d.old_maybeassigned, base_narrowed: d.old_narrowed,
                base_lin_state: d.old_lin_state, base_lin_empty: d.old_lin_empty, base_lin_claim: d.old_lin_claim, base_lin_at: d.old_lin_at });
        }
        if contribute {
            c.flow_join[at].count += 1;
            check_join_value(p, c, at, d.assigned, d.maybeassigned, d.narrowed, d.lin_state, d.lin_empty, d.lin_claim, d.lin_at);
        }
    }
}
// Sets each joined variable to its meet; a state that left a variable out
// contributes the variable's state at the mark.
fn check_join_finish(p: Program&, c: Checker&, start: i64, contributors: i64) {
    for index in start..c.flow_join.len {
        if c.flow_join[index].count < contributors {
            let join = c.flow_join[index];
            check_join_value(p, c, index, join.base_assigned, join.base_maybeassigned, join.base_narrowed,
                             join.base_lin_state, join.base_lin_empty, join.base_lin_claim, join.base_lin_at);
        }
        let value = c.flow_join[index];
        if c.linear_used && (c.variables[value.variable].linear || c.variables[value.variable].linear_borrow) {
            check_flow_set_full(c, value.variable, value.assigned, value.maybeassigned, value.narrowed,
                                value.lin_state, value.lin_empty, value.lin_claim, value.lin_at);
        } else {
            check_flow_set(c, value.variable, value.assigned, value.maybeassigned, value.narrowed);
        }
    }
    if c.flow_join.len > start { let extra = c.flow_join.len - start; c.flow_join.pop_n(extra); }
}

// === §5.5 Linear Types & Flow Engine (upstream src/typecheck_linear.h) ===

fn lin_real_fn(p: Program&, c: Checker&) -> i64 {
    var i = c.checking_count - 1;
    while i >= 0 {
        let fn_node = c.checking[i].function_node;
        if fn_node >= 0 && p.nodes[fn_node].kind == N_FUNCTION { return fn_node; }
        i -= 1;
    }
    if c.function_node >= 0 && p.nodes[c.function_node].kind == N_FUNCTION { return c.function_node; }
    return -1;
}
fn lin_in_trusted(p: Program&, c: Checker&) -> bool {
    let rf = lin_real_fn(p, c);
    return rf >= 0 && (p.nodes[rf].flags & F_TRUSTED) != 0;
}
fn lin_validate_type(p: Program&, ty: i64, tok: i64) {
    if ty < 0 { return; }
    let t: const Type& = p.types[ty];
    if t.kind == TY_GENERIC || t.kind == TY_NAME || t.kind == TY_UNKNOWN { return; }
    if t.kind == TY_SLICE { return; }
    if t.kind == TY_STRUCT {
        if root_struct_type(p, ty) {
            diagnose(p, tok, "linear cannot qualify a root struct: a root struct already owns its storage");
        }
        return;
    }
    if t.kind == TY_REF {
        if t.length_storage == 0 {
            diagnose(p, tok, "linear cannot qualify a varint-width relative reference");
        }
        return;
    }
    if t.kind == TY_INT {
        if t.storage != 0 { diagnose(p, tok, "linear cannot qualify a varint integer"); return; }
        if t.index_type >= 0 { diagnose(p, tok, "linear cannot qualify an index type"); return; }
        return;
    }
    diag_type_err(p, tok, "linear cannot qualify type `", ty, "`");
}
recursive fn lin_collect_leaves(p: Program&, struct_ty: i64, prefix: u8[>..]&, path_buf: u8[>..]&, starts: i64[>..]&, lens: i64[>..]&, depth: i64 = 0) {
    if struct_ty < 0 || depth > 64 { return; }
    var field = p.types[struct_ty].first;
    while field >= 0 {
        let f = p.nodes[field];
        if (f.flags & F_PAD) == 0 {
            let ft = f.type_id as i64;
            let base = prefix.len;
            prefix.push('.'); prefix.append(token_text(p, f.token));
            if type_is_linear(p, ft) {
                starts.push(path_buf.len); lens.push(prefix.len);
                path_buf.append(prefix[..]);
            } else if ft >= 0 && p.types[ft].kind == TY_STRUCT && type_linear_pointee(p, ft) >= 0 {
                lin_collect_leaves(p, ft, prefix, path_buf, starts, lens, depth + 1);
            }
            if prefix.len > base { prefix.resize(base); }
        }
        field = f.next;
    }
}
recursive fn lin_leaf_count(p: Program&, struct_ty: i64, depth: i64 = 0) -> i64 {
    if struct_ty < 0 || depth > 64 { return 0; }
    var count: i64 = 0;
    var field = p.types[struct_ty].first;
    while field >= 0 {
        let f = p.nodes[field];
        if (f.flags & F_PAD) == 0 {
            let ft = f.type_id as i64;
            if type_is_linear(p, ft) { count += 1; }
            else if ft >= 0 && p.types[ft].kind == TY_STRUCT && type_linear_pointee(p, ft) >= 0 {
                count += lin_leaf_count(p, ft, depth + 1);
            }
        }
        field = f.next;
    }
    return count;
}
fn lin_leaf_mask(p: Program&, ty: i64, tok: i64) -> u32 {
    let st = type_linear_pointee(p, ty);
    if st < 0 { return 0; }
    let n = lin_leaf_count(p, st);
    if n > MAX_LINEAR_LEAVES {
        diag_type_err(p, tok, "struct `", st, "` has more than 32 linear fields, which the checker does not track");
        return 0;
    }
    if n == 0 { return 0; }
    if n == MAX_LINEAR_LEAVES { return 4294967295; }
    return ((1 as u32) << (n as u32)) - 1;
}
fn lin_holds_nothing(p: Program&, node: i64) -> bool {
    if node < 0 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_NULL { return true; }
    if n.kind == N_ARRAY && n.first < 0 && n.right < 0 && n.third < 0 { return true; }
    if n.kind == N_CALL && n.symbol >= 0 && (p.symbols[n.symbol].flags & S_BUILTIN) != 0 && p.symbols[n.symbol].index == 14 { return true; }
    return false;
}
recursive fn lin_lit_empty_walk(p: Program&, v: i64, st: i64, bit: i64&, mask: u32&) {
    let is_rec = v >= 0 && p.nodes[v].kind == N_RECORD;
    var field = p.types[st].first;
    while field >= 0 {
        let f = p.nodes[field];
        if (f.flags & F_PAD) == 0 {
            let ft = f.type_id as i64;
            var fv: i64 = -1;
            if is_rec {
                var b = p.nodes[v].first;
                while b >= 0 {
                    if p.nodes[b].symbol == field { fv = p.nodes[b].right; break; }
                    b = p.nodes[b].next;
                }
            }
            if type_is_linear(p, ft) {
                if is_rec && (fv < 0 || lin_holds_nothing(p, fv)) {
                    if bit < MAX_LINEAR_LEAVES { mask |= (1 as u32) << (bit as u32); }
                }
                bit += 1;
            } else if ft >= 0 && p.types[ft].kind == TY_STRUCT && type_linear_pointee(p, ft) >= 0 {
                if is_rec && fv >= 0 && p.nodes[fv].kind == N_RECORD {
                    lin_lit_empty_walk(p, fv, ft, bit, mask);
                } else {
                    let sub_n = lin_leaf_count(p, ft);
                    if is_rec && (fv < 0 || lin_holds_nothing(p, fv)) {
                        for k in 0..sub_n {
                            if bit + k < MAX_LINEAR_LEAVES { mask |= (1 as u32) << ((bit + k) as u32); }
                        }
                    }
                    bit += sub_n;
                }
            }
        }
        field = f.next;
    }
}
fn lin_lit_empty_leaves(p: Program&, node: i64, ty: i64) -> u32 {
    if node < 0 || ty < 0 { return 0; }
    let st = type_linear_pointee(p, ty);
    if st < 0 || st != ty || p.nodes[node].kind != N_RECORD { return 0; }
    var bit: i64 = 0; var mask: u32 = 0;
    lin_lit_empty_walk(p, node, st, bit, mask);
    return mask;
}
fn lin_track(p: Program&, c: Checker&, vi: i64) {
    if vi < 0 { return; }
    let sym = c.variables[vi].symbol;
    if sym < 0 { return; }
    let s: const Symbol& = p.symbols[sym];
    if (s.flags & S_GLOBAL) != 0 || s.type_id < 0 { return; }
    if s.node >= 0 && (p.nodes[s.node].flags & F_RESULT_TEMP) != 0 { return; }
    c.variables[vi].lin_scope = s.scope;
    let ty = s.type_id;
    if !type_linear_tracked(p, ty) {
        if p.types[ty].kind == TY_REF && type_linear_pointee(p, ty) >= 0 {
            c.linear_used = true;
            c.variables[vi].linear_borrow = true;
            c.variables[vi].lin_state = LS_HELD; c.variables[vi].lin_empty = 0;
            c.variables[vi].lin_claim = 0; c.variables[vi].lin_at = -1;
        }
        return;
    }
    c.linear_used = true;
    c.variables[vi].linear = true;
    let st = if !c.variables[vi].assigned { LS_CONSUMED } else { LS_HELD };
    c.variables[vi].lin_state = st; c.variables[vi].lin_empty = 0;
    c.variables[vi].lin_claim = 0; c.variables[vi].lin_at = -1;
}
fn lin_append_where(p: Program&, at: i64, out: u8[>..]&) {
    if at >= 0 && p.nodes[at].token >= 0 && p.nodes[at].token < p.tokens.len {
        out.append(" at "); format_token_location(p, p.nodes[at].token, out);
    }
}
fn lin_use_var(p: Program&, c: Checker&, vi: i64, at: i64) {
    if !c.linear_used || !c.reachable || vi < 0 { return; }
    let v: const CheckVariable& = c.variables[vi];
    if !v.linear { return; }
    let name = token_text(p, p.symbols[v.symbol].name_token);
    let tok = if at >= 0 { p.nodes[at].token } else { p.symbols[v.symbol].name_token };
    if v.lin_state == LS_CONSUMED && v.lin_at != at {
        var msg: u8[>..] = []; msg.append(name); msg.append(" was consumed");
        lin_append_where(p, v.lin_at, msg);
        msg.append(" and holds nothing here: a linear value belongs to whatever took it");
        diagnose(p, tok, msg);
    } else if v.lin_state == LS_MIXED {
        var msg: u8[>..] = []; msg.append(name); msg.append(" may have been consumed");
        lin_append_where(p, v.lin_at, msg);
        if v.lin_claim < 0 { msg.append(", in an earlier iteration of the loop around it"); }
        else { msg.append(", on another path to here"); }
        msg.append(": every path must leave a linear value held, or consumed");
        diagnose(p, tok, msg);
    }
}
fn lin_consume_var(p: Program&, c: Checker&, vi: i64, at: i64) {
    if !c.reachable || vi < 0 { return; }
    let v: const CheckVariable& = c.variables[vi];
    if !v.linear { return; }
    let name = token_text(p, p.symbols[v.symbol].name_token);
    let tok = if at >= 0 { p.nodes[at].token } else { p.symbols[v.symbol].name_token };
    if v.lin_state == LS_CONSUMED {
        var msg: u8[>..] = []; msg.append(name); msg.append(" was consumed");
        lin_append_where(p, v.lin_at, msg);
        msg.append(" already: a linear value is consumed once");
        diagnose(p, tok, msg);
    } else if v.lin_state == LS_CLAIMED {
        var msg: u8[>..] = []; msg.append(name); msg.append(" is consumed here and again by the defer");
        lin_append_where(p, v.lin_at, msg);
        msg.append(", which releases it when its block ends: keep one of the two");
        diagnose(p, tok, msg);
    } else if v.lin_state == LS_MIXED {
        lin_use_var(p, c, vi, at);
    }
    lin_set(c, vi, LS_CONSUMED, 0, 0, at);
    if at >= 0 && p.nodes[at].kind == N_NAME {
        let sym = v.symbol;
        let ty = p.symbols[sym].type_id;
        if !type_is_linear(p, ty) {
            let ret_own = c.returning && c.function_node >= 0 && p.nodes[c.function_node].kind == N_FUNCTION && p.symbols[sym].owner == c.function_node;
            if !ret_own { p.nodes[at].flags |= F_LINEAR_MOVE; }
        }
    }
}
fn lin_unwrap_synth(p: Program&, node: i64) -> i64 {
    var cur = node;
    while cur >= 0 && p.nodes[cur].kind == N_UNARY && (p.nodes[cur].flags & F_SYNTHETIC) != 0 {
        cur = p.nodes[cur].left;
    }
    return cur;
}
fn lin_var_named(p: Program&, c: Checker&, node: i64) -> i64 {
    let inner = lin_unwrap_synth(p, node);
    if inner < 0 || p.nodes[inner].kind != N_NAME { return -1; }
    let sym = p.nodes[inner].symbol;
    let vi = check_variable_index(c, sym);
    if vi >= 0 && c.variables[vi].linear { return vi; }
    return -1;
}
fn lin_is_storage_place(p: Program&, c: Checker&, node: i64) -> bool {
    let inner = lin_unwrap_synth(p, node);
    if inner < 0 { return false; }
    let k = p.nodes[inner].kind;
    if k == N_NAME {
        let vi = check_variable_index(c, p.nodes[inner].symbol);
        return vi < 0 || !c.variables[vi].linear;
    }
    return k == N_MEMBER || k == N_INDEX;
}
fn lin_fresh_remove(c: Checker&, node: i64) {
    if node < 0 || c.linear_fresh.len == 0 { return; }
    var write: i64 = 0;
    for i in 0..c.linear_fresh.len {
        if c.linear_fresh[i] != node { c.linear_fresh[write] = c.linear_fresh[i]; write += 1; }
    }
    if c.linear_fresh.len > write { c.linear_fresh.resize(write, -1); }
}
fn lin_consume(p: Program&, c: Checker&, node: i64, pointee: bool = false) {
    if !c.reachable || node < 0 { return; }
    c.linear_used = true;
    let inner = lin_unwrap_synth(p, node);
    if inner >= 0 && p.nodes[inner].kind == N_NAME && !pointee {
        let vi = check_variable_index(c, p.nodes[inner].symbol);
        if vi >= 0 && c.variables[vi].linear {
            lin_consume_var(p, c, vi, inner);
            return;
        }
    }
    if pointee {
        diagnose(p, p.nodes[node].token, "what this reference refers to holds linear values and stays in its storage: a read through a reference only borrows it; move it out with take(r), which leaves it empty");
        return;
    }
    if lin_is_storage_place(p, c, inner) {
        diagnose(p, p.nodes[node].token, "this place holds a linear value in storage, which a plain read only borrows: move it out with take(...), which leaves it empty");
        return;
    }
    lin_fresh_remove(c, node);
    if inner != node { lin_fresh_remove(c, inner); }
    if p.nodes[node].kind == N_RESULT && p.nodes[node].left >= 0 { lin_fresh_remove(c, p.nodes[node].left); }
}
fn lin_note_fresh(p: Program&, c: Checker&, node: i64, ty: i64) {
    if !c.reachable || node < 0 || ty < 0 { return; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_CALL && p.types[ty].kind == TY_TUPLE && node != c.multidest_node {
        var part = p.types[ty].first; var idx: i64 = 1;
        if part >= 0 { part = p.nodes[part].next; idx += 1; }
        while part >= 0 {
            let pt = p.nodes[part].type_id as i64;
            if type_holds_linear(p, pt) {
                var msg: u8[>..] = []; msg.append("result "); msg.format(idx); msg.append(" of this call is a ");
                diag_append_type(p, pt, msg);
                msg.append(", which is dropped here: bind every result (let a, b = ...) and consume it");
                diagnose(p, n.token, msg);
            }
            part = p.nodes[part].next; idx += 1;
        }
    }
    if lin_holds_nothing(p, node) { return; }
    if n.kind == N_NAME || n.kind == N_MEMBER || n.kind == N_INDEX || n.kind == N_UNARY { return; }
    if !type_linear_tracked(p, ty) { return; }
    c.linear_used = true;
    for existing in c.linear_fresh { if existing == node { return; } }
    c.linear_fresh.push(node);
}
fn lin_no_dropped(p: Program&, c: Checker&, base: i64) {
    if c.linear_fresh.len <= base { return; }
    let n = c.linear_fresh[base];
    c.linear_fresh.resize(base, -1);
    if !c.reachable || n < 0 { return; }
    let ty = p.nodes[n].type_id as i64;
    var msg: u8[>..] = []; msg.append("this ");
    if ty >= 0 { diag_append_type(p, ty, msg); } else { msg.append("linear value"); }
    msg.append(" is dropped: a linear value must be bound with let, passed to a linear parameter, stored in a linear field or returned, and whatever takes it consumes it");
    diagnose(p, p.nodes[n].token, msg);
}
fn lin_require_consumed_scope(p: Program&, c: Checker&, scope_idx: i64, tok: i64, exit_desc: const u8[:], ending_fn: i64) {
    if !c.linear_used || !c.reachable || scope_idx < 0 { return; }
    let from_var = c.scopes[scope_idx].var_base;
    var i = c.variables.len - 1;
    while i >= from_var {
        let v: const CheckVariable& = c.variables[i];
        i -= 1;
        if !v.linear || !v.assigned || v.lin_scope != scope_idx { continue; }
        if v.lin_state == LS_CONSUMED || v.lin_state == LS_CLAIMED || v.lin_state == LS_EMPTY { continue; }
        let sym = v.symbol;
        let s: const Symbol& = p.symbols[sym];
        let vty = s.type_id;
        let name = token_text(p, s.name_token);
        let at_tok = if tok >= 0 { tok } else { s.name_token };
        if v.lin_state == LS_MIXED {
            var msg: u8[>..] = []; msg.append(name); msg.append(" is consumed on some paths to ");
            msg.append(exit_desc); msg.append(" and still held on others");
            lin_append_where(p, v.lin_at, msg); msg.append(": every path must consume it");
            diagnose(p, at_tok, msg); continue;
        }
        let mask = lin_leaf_mask(p, vty, at_tok);
        if !type_is_linear(p, vty) && mask != 0 && v.lin_empty == mask { continue; }
        if ending_fn >= 0 && (s.flags & S_PARAMETER) != 0 && type_is_linear(p, vty) && s.owner == ending_fn {
            if p.types[vty].kind == TY_SLICE && type_holds_linear(p, p.types[vty].element) {
                var msg: u8[>..] = []; msg.append("trusted fn "); msg.append(token_text(p, p.nodes[ending_fn].token));
                msg.append(" ends the claim of "); msg.append(name); msg.append(" on a run of ");
                diag_append_type(p, p.types[vty].element, msg);
                msg.append(", whose elements hold linear values: a run of such elements is not supported");
                diagnose(p, at_tok, msg); continue;
            }
            if mask == 0 || v.lin_empty == mask { continue; }
            let pty = type_linear_pointee(p, vty);
            var pfx: u8[>..] = []; var path_buf: u8[>..] = []; var starts: i64[>..] = []; var lens: i64[>..] = [];
            lin_collect_leaves(p, pty, pfx, path_buf, starts, lens);
            var missing: u8[>..] = []; var nmissing: i64 = 0;
            for k in 0..starts.len {
                if k < MAX_LINEAR_LEAVES && (v.lin_empty & ((1 as u32) << (k as u32))) == 0 {
                    if nmissing > 0 { missing.append(", "); }
                    let st = starts[k]; let ln = lens[k];
                    if ln > 1 { missing.append(path_buf[st + 1..st + ln]); }
                    nmissing += 1;
                }
            }
            var msg: u8[>..] = []; msg.append("trusted fn "); msg.append(token_text(p, p.nodes[ending_fn].token));
            msg.append(" ends the claim of "); msg.append(name); msg.append(" on a ");
            diag_append_type(p, pty, msg);
            if nmissing > 1 { msg.append(" whose linear fields "); } else { msg.append(" whose linear field "); }
            msg.append(missing); msg.append(" may still hold a value: take() each one before "); msg.append(exit_desc);
            diagnose(p, at_tok, msg); continue;
        }
        var msg: u8[>..] = []; msg.append(name); msg.append(" ("); diag_append_type(p, vty, msg);
        msg.append(") is still held at "); msg.append(exit_desc);
        if !type_is_linear(p, vty) && mask != 0 {
            msg.append(": take() each linear field of it, or pass "); msg.append(name); msg.append(" on whole");
        } else {
            msg.append(": release it, return it, store it, or claim it with a defer that does");
        }
        diagnose(p, at_tok, msg);
    }
}
fn lin_release_scope_claims(c: Checker&, serial: i64) {
    for vi in 0..c.variables.len {
        let v: const CheckVariable& = c.variables[vi];
        if v.linear && v.lin_state == LS_CLAIMED && v.lin_claim == serial {
            lin_set(c, vi, LS_CONSUMED, 0, 0, v.lin_at);
        }
    }
}
fn lin_scope_end(p: Program&, c: Checker&, scope_idx: i64, tok: i64, ending_fn: i64 = -1) {
    if !c.linear_used || !c.reachable || scope_idx < 0 { return; }
    let sc = c.scopes[scope_idx];
    let desc: const u8[:] = if ending_fn >= 0 { "the end of the function" } else { "the end of its block" };
    let trusted_fn = if ending_fn >= 0 && (p.nodes[ending_fn].flags & F_TRUSTED) != 0 { ending_fn } else { -1 };
    lin_require_consumed_scope(p, c, scope_idx, tok, desc, trusted_fn);
    if sc.linear_claims { lin_release_scope_claims(c, sc.serial); }
}
fn lin_exit_scopes(p: Program&, c: Checker&, from_scope: i64, stop_scope: i64, tok: i64, exit_desc: const u8[:], ending_fn: i64 = -1) {
    if !c.linear_used || !c.reachable { return; }
    var sc = from_scope;
    let trusted_fn = if ending_fn >= 0 && (p.nodes[ending_fn].flags & F_TRUSTED) != 0 { ending_fn } else { -1 };
    while sc >= 0 && sc != stop_scope {
        lin_require_consumed_scope(p, c, sc, tok, exit_desc, trusted_fn);
        if c.scopes[sc].linear_claims { lin_release_scope_claims(c, c.scopes[sc].serial); }
        sc = c.scopes[sc].parent;
    }
}
// Walks scopes from `from_scope` up to (excluding) `stop_scope`, firing any
// defer claims on exited scopes before checking surviving obligations.
fn lin_run_claims_until(c: Checker&, from_scope: i64, stop_scope: i64) {
    if !c.linear_used { return; }
    var sc = from_scope;
    while sc >= 0 && sc != stop_scope {
        if c.scopes[sc].linear_claims { lin_release_scope_claims(c, c.scopes[sc].serial); }
        sc = c.scopes[sc].parent;
    }
}
fn lin_agree(p: Program&, c: Checker&, tok: i64, construct: const u8[:]) {
    if !c.linear_used || !c.reachable { return; }
    for vi in 0..c.variables.len {
        let v: const CheckVariable& = c.variables[vi];
        if !v.linear || v.lin_state != LS_MIXED || v.lin_claim < 0 { continue; }
        if !lin_scope_is_inside(c, c.scope, v.lin_scope) { continue; }
        var msg: u8[>..] = []; msg.append(token_text(p, p.symbols[v.symbol].name_token));
        msg.append(" is consumed on one path through this "); msg.append(construct);
        lin_append_where(p, v.lin_at, msg);
        msg.append(" and still held on another: every path must consume it, or none");
        diagnose(p, tok, msg);
    }
}
fn lin_clear_empties(c: Checker&) {
    if !c.linear_used { return; }
    for vi in 0..c.variables.len {
        let v: const CheckVariable& = c.variables[vi];
        if (v.linear || v.linear_borrow) && v.lin_empty != 0 {
            lin_set(c, vi, v.lin_state, 0, v.lin_claim, v.lin_at);
        }
    }
}
fn lin_note_fill(p: Program&, c: Checker&) {
    if c.function_node >= 0 { p.nodes[c.function_node].flags |= F_FILLS_LINEAR; }
    let rf = lin_real_fn(p, c);
    if rf >= 0 { p.nodes[rf].flags |= F_FILLS_LINEAR; }
    lin_clear_empties(c);
}
fn lin_scope_is_inside(c: Checker&, inner_scope: i64, outer_scope: i64) -> bool {
    var sc = inner_scope;
    while sc >= 0 {
        if sc == outer_scope { return true; }
        sc = c.scopes[sc].parent;
    }
    return false;
}
// Returns (base_vi, bits, whole, ok) for a field path rooted at a tracked variable
// or borrow (mirroring upstream LinearPath).
fn lin_path(p: Program&, c: Checker&, node: i64) -> i64, u32, bool, bool {
    var names: i64[>..] = [];
    var cur = lin_unwrap_synth(p, node);
    while cur >= 0 && p.nodes[cur].kind == N_MEMBER {
        names.push(p.nodes[cur].token);
        cur = lin_unwrap_synth(p, p.nodes[cur].left);
    }
    if cur < 0 || p.nodes[cur].kind != N_NAME { return -1, 0, false, false; }
    var vi = check_variable_index(c, p.nodes[cur].symbol);
    if vi < 0 { return -1, 0, false, false; }
    if c.variables[vi].linear_alias >= 0 { vi = c.variables[vi].linear_alias; }
    let v: const CheckVariable& = c.variables[vi];
    if !v.linear && !v.linear_borrow { return -1, 0, false, false; }
    if !v.linear && c.defer_bodies > 0 && c.in_defer_scope_depth >= 0 &&
       !lin_scope_is_inside(c, v.lin_scope, c.in_defer_scope_depth) {
        return -1, 0, false, false;
    }
    let vty = p.symbols[v.symbol].type_id;
    let whole = names.len == 0;
    if whole { return vi, lin_leaf_mask(p, vty, p.nodes[node].token), true, true; }
    let st = type_linear_pointee(p, vty);
    if st < 0 { return -1, 0, false, false; }
    var path: u8[>..] = [];
    var ni = names.len;
    while ni > 0 { ni -= 1; path.push('.'); path.append(token_text(p, names[ni])); }
    var pfx: u8[>..] = []; var path_buf: u8[>..] = []; var starts: i64[>..] = []; var lens: i64[>..] = [];
    lin_collect_leaves(p, st, pfx, path_buf, starts, lens);
    var bits: u32 = 0;
    for k in 0..starts.len {
        if k >= MAX_LINEAR_LEAVES { break; }
        let lp = path_buf[starts[k]..starts[k] + lens[k]];
        if same_bytes(lp, path[..]) || (lp.len > path.len && same_bytes(lp[0..path.len], path[..]) && lp[path.len] == '.') {
            bits |= (1 as u32) << (k as u32);
        }
    }
    return vi, bits, false, bits != 0;
}
fn lin_assign(p: Program&, c: Checker&, assign_node: i64, target: i64, target_ty: i64, whole_var: bool, lhs_vi: i64) -> bool {
    if !type_holds_linear(p, target_ty) { return false; }
    c.linear_used = true;
    let tok = p.nodes[assign_node].token;
    if p.types[target_ty].kind == TY_ARRAY {
        diagnose(p, tok, "cannot assign an array whose elements hold linear values as a whole");
        return true;
    }
    if whole_var && lhs_vi >= 0 && c.variables[lhs_vi].linear {
        let v: const CheckVariable& = c.variables[lhs_vi];
        let vty = p.symbols[v.symbol].type_id;
        let mask = lin_leaf_mask(p, vty, tok);
        let holds = v.assigned && c.reachable &&
            (v.lin_state == LS_HELD || v.lin_state == LS_CLAIMED || v.lin_state == LS_MIXED) &&
            !(!type_is_linear(p, vty) && mask != 0 && v.lin_state == LS_HELD && v.lin_empty == mask);
        if holds && !lin_in_trusted(p, c) {
            var msg: u8[>..] = []; msg.append(token_text(p, p.symbols[v.symbol].name_token));
            msg.append(" still holds its "); diag_append_type(p, vty, msg);
            if v.lin_state == LS_CLAIMED { msg.append(", which a defer releases when its block ends"); }
            msg.append(": an assignment would drop it; consume it first, or exchange it with replace(...)");
            diagnose(p, tok, msg);
        }
        if holds { lin_note_fill(p, c); }
        return true;
    }
    let base_vi, bits, _, ok = lin_path(p, c, target);
    let emptied = ok && bits != 0 && (c.variables[base_vi].lin_empty & bits) == bits;
    if !emptied && !lin_in_trusted(p, c) {
        var msg: u8[>..] = []; msg.append("assigning to this place would drop the ");
        diag_append_type(p, target_ty, msg);
        msg.append(" it holds: take() it first, or exchange it with replace(..., ...), which returns the old value to consume");
        diagnose(p, tok, msg);
    }
    let keep = if emptied { c.variables[base_vi].lin_empty & ~bits } else { 0 as u32 };
    lin_note_fill(p, c);
    if emptied {
        let bv: const CheckVariable& = c.variables[base_vi];
        lin_set(c, base_vi, bv.lin_state, keep, bv.lin_claim, bv.lin_at);
    }
    return true;
}
fn lin_call_may_propagate(p: Program&, c: Checker&, call_node: i64, callee_fn: i64) {
    if !c.linear_used || !c.reachable || callee_fn < 0 { return; }
    var has_need = false;
    var stop_scope: i64 = -1;
    var min_depth: i64 = 999999;
    for nd in c.needs {
        if nd.function_node != callee_fn { continue; }
        has_need = true;
        var fi = c.checking_count - 1;
        while fi >= 0 {
            let fn_n = c.checking[fi].function_node;
            if fn_n == nd.target && p.nodes[fn_n].scope >= 0 {
                let sc: i64 = p.nodes[fn_n].scope;
                if c.scopes[sc].depth < min_depth { min_depth = c.scopes[sc].depth; stop_scope = c.scopes[sc].parent; }
                break;
            }
            fi -= 1;
        }
    }
    if !has_need { return; }
    let rf = lin_real_fn(p, c);
    if rf >= 0 && p.nodes[rf].scope >= 0 {
        let sc: i64 = p.nodes[rf].scope;
        if c.scopes[sc].depth < min_depth { min_depth = c.scopes[sc].depth; stop_scope = c.scopes[sc].parent; }
    }
    var sc = c.scope;
    while sc >= 0 && sc != stop_scope {
        lin_require_consumed_scope(p, c, sc, p.nodes[call_node].token,
                                   "this call, which may return past here (a `return ... from`, or a block's return)", -1);
        sc = c.scopes[sc].parent;
    }
}
fn lin_note_alias(p: Program&, c: Checker&, dst_vi: i64, init_node: i64) {
    if !c.linear_used || dst_vi < 0 || init_node < 0 { return; }
    let dst_sym = c.variables[dst_vi].symbol;
    if dst_sym < 0 || (p.symbols[dst_sym].flags & (S_MUTABLE | S_GLOBAL)) != 0 { return; }
    let dty = p.symbols[dst_sym].type_id;
    if dty < 0 || p.types[dty].kind != TY_REF || p.types[dty].length_storage >= 0 || type_is_linear(p, dty) { return; }
    var cur = init_node;
    while cur >= 0 && p.nodes[cur].kind == N_UNARY { cur = p.nodes[cur].left; }
    if cur < 0 || p.nodes[cur].kind != N_NAME { return; }
    let src_vi = check_variable_index(c, p.nodes[cur].symbol);
    if src_vi < 0 { return; }
    let src: const CheckVariable& = c.variables[src_vi];
    if src.linear_alias >= 0 { c.variables[dst_vi].linear_alias = src.linear_alias; return; }
    var ht = if src.narrowed >= 0 { src.narrowed } else { p.symbols[src.symbol].type_id };
    if src.linear && ht >= 0 &&
       (if p.types[ht].kind == TY_REF && p.types[ht].length_storage < 0 { type_is_linear(p, ht) } else { type_linear_pointee(p, ht) >= 0 }) {
        c.variables[dst_vi].linear_alias = src_vi;
    }
}
fn lin_guard_arrays(p: Program&, c: Checker&, decl_node: i64, sym: i64) {
    if sym < 0 || (p.symbols[sym].flags & S_GLOBAL) != 0 { return; }
    let ty = p.symbols[sym].type_id;
    if ty < 0 { return; }
    let whole = p.types[ty].kind == TY_ARRAY && type_holds_linear(p, p.types[ty].element);
    var fields: i64[>..] = [];
    if root_struct_type(p, ty) {
        var f = p.types[ty].first;
        while f >= 0 {
            let ft = p.nodes[f].type_id as i64;
            if (p.nodes[f].flags & F_PAD) == 0 && ft >= 0 && p.types[ft].kind == TY_ARRAY && type_holds_linear(p, p.types[ft].element) {
                fields.push(f);
            }
            f = p.nodes[f].next;
        }
    }
    if !whole && fields.len == 0 { return; }
    c.linear_used = true;
    if c.block_node < 0 || c.block_stmt != decl_node {
        diagnose(p, p.nodes[decl_node].token, "an array of linear-holding elements must be declared as a standalone statement with one name");
        return;
    }
    let nxt = p.nodes[decl_node].next;
    if nxt >= 0 && p.nodes[nxt].kind == N_DEFER && (p.nodes[nxt].flags & F_SYNTHETIC) != 0 && p.nodes[nxt].symbol == sym {
        return;
    }
    let tok = p.nodes[decl_node].token;
    let body = new_node(p, N_BLOCK, tok);
    let name_tok = p.symbols[sym].name_token;
    let check_count = if whole { 1 } else { fields.len };
    for ci in 0..check_count {
        var place = operation_ident(p, name_tok);
        var msg_buf: u8[>..] = []; msg_buf.append(token_text(p, name_tok));
        if !whole {
            let ftok = p.nodes[fields[ci]].token;
            let mem = new_node(p, N_MEMBER, ftok); p.nodes[mem].left = place as i32; place = mem;
            msg_buf.push('.'); msg_buf.append(token_text(p, ftok));
        }
        msg_buf.append(" still holds linear values where its scope ends: pop each element, or release them all, before it does");
        let len_tok = operation_name(p, tok, "len", false);
        let len_node = new_node(p, N_MEMBER, len_tok); p.nodes[len_node].left = place as i32;
        let zero = operation_integer(p, 0, tok);
        let cond = operation_binary(p, T_NEQ, len_node, zero, tok);
        let abort_tok = operation_name(p, tok, "abort", false);
        let callee = operation_ident(p, abort_tok);
        var str_tok = p.tokens[tok]; str_tok.kind = T_STRLIT as u8; str_tok.flags = 0;
        str_tok.text_start = p.text.len as i32; str_tok.text_len = msg_buf.len as i32;
        p.text.append(msg_buf[..]);
        let str_tok_id = p.tokens.len; p.tokens.push(str_tok);
        let msg_node = new_node(p, N_STRING, str_tok_id);
        let fail = new_node(p, N_CALL, tok);
        p.nodes[fail].left = callee as i32; p.nodes[fail].flags |= F_SYNTHETIC;
        p.nodes[fail].symbol = check_builtin_symbol(p, abort_tok, 4, TYPE_VOID) as i32;
        append_child(p, fail, msg_node);
        let then_blk = new_node(p, N_BLOCK, tok); append_child(p, then_blk, fail);
        let if_node = new_node(p, N_IF, tok);
        p.nodes[if_node].left = cond as i32; p.nodes[if_node].right = then_blk as i32;
        append_child(p, body, if_node);
    }
    let df = new_node(p, N_DEFER, tok);
    p.nodes[df].right = body as i32;
    p.nodes[df].flags |= F_SYNTHETIC;
    p.nodes[df].symbol = sym as i32;
    p.nodes[df].next = p.nodes[decl_node].next;
    p.nodes[decl_node].next = df as i32;
    if p.nodes[c.block_node].last == decl_node { p.nodes[c.block_node].last = df as i32; }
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
fn check_branch_readonly(p: Program&, c: Checker&, node: i64) -> bool {
    if node < 0 { return false; }
    if !check_is_value_cfg(p, node, true) { return (p.nodes[node].flags & F_DIVERGES) == 0 && check_readonly(p, c, node); }
    var leaves = CheckList {}; check_collect_value_leaves(p, c, node, leaves, 5);
    for index in 0..leaves.count { if check_readonly(p, c, check_list_at(c, leaves, index)) { return true; } }
    return false;
}
fn check_join_type(p: Program&, c: Checker&, left_node: i64, left: i64, right_node: i64, right: i64, token: i64, adapt: bool = true, owner: i64 = -1) -> i64 {
    if left < 0 { return right; }
    if right < 0 { return left; }
    if left == right && left <= TYPE_F64 { return left; }
    if type_is_linear(p, left) != type_is_linear(p, right) {
        let l_empty = left_node >= 0 && lin_holds_nothing(p, left_node);
        let r_empty = right_node >= 0 && lin_holds_nothing(p, right_node);
        if !(type_is_linear(p, left) && r_empty || type_is_linear(p, right) && l_empty) {
            diag_two_types(p, token, "branches disagree: one gives a linear value `", left, "` and another gives `", right);
            return -1;
        }
    }
    var left_value = left; var right_value = right;
    if p.types[left_value].kind == TY_REF && (p.types[left_value].flags & (TF_OPTIONAL | TF_LINEAR)) == 0 { left_value = p.types[left_value].element; }
    if p.types[right_value].kind == TY_REF && (p.types[right_value].flags & (TF_OPTIONAL | TF_LINEAR)) == 0 { right_value = p.types[right_value].element; }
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
                diag_two_types(p, token, "control-flow branches produce incompatible integer types: `", left, "` vs `", right);
                return -1;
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
        if type_is_linear(p, left_value) && type_is_linear(p, right_value) { flags |= TF_LINEAR; }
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
    diag_two_types(p, token, "control-flow branches produce incompatible types: `", left, "` vs `", right);
    return -1;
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
                c.scopes[namespace_scope].namespace_node = node;
                // A namespace ends the local walk even for an absent name.
                c.scopes[c.scopes[namespace_scope].frame_root].inner_keys = ~(0 as u64);
                c.scope = saved;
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
        ty = check_inferred_result(p, c, n.last, target); p.nodes[node].type_id = ty as i32; check_copy_roots(c, node, n.last); lin_fresh_remove(c, node); return ty;
    }
    if n.kind == N_IF && n.third >= 0 {
        let left = check_inferred_result(p, c, n.right, target); let right = check_inferred_result(p, c, n.third, target);
        ty = check_join_type(p, c, n.right, left, n.third, right, n.token); p.nodes[node].type_id = ty as i32;
        check_copy_roots(c, node, n.right); check_copy_roots(c, node, n.third); lin_fresh_remove(c, node); return ty;
    }
    if n.kind == N_MATCH {
        var arm = n.first; var result = -1; var previous = -1;
        while arm >= 0 {
            let body = p.nodes[arm].right; let branch = check_inferred_result(p, c, body, target);
            result = check_join_type(p, c, previous, result, body, branch, n.token); previous = body;
            check_copy_roots(c, node, body); arm = p.nodes[arm].next;
        }
        p.nodes[node].type_id = result as i32; lin_fresh_remove(c, node); return result;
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
    if !c.skip_linear_consume && (c.linear_used || (ty >= 0 && type_is_linear(p, ty))) && ty >= 0 && !lin_holds_nothing(p, node) && type_holds_linear(p, ty) {
        let src_vi = lin_var_named(p, c, node);
        if src_vi >= 0 && target >= 0 && p.nodes[target].kind == N_FUNCTION {
            var msg: u8[>..] = []; msg.append("the result type of this function is inferred, which does not say that the linear value `");
            msg.append(token_text(p, p.symbols[c.variables[src_vi].symbol].name_token));
            msg.append("` moves out: declare the return type explicitly");
            diagnose(p, p.nodes[node].token, msg);
        }
        lin_consume(p, c, node, false);
    }
    return ty;
}
recursive fn check_block(p: Program&, c: Checker&, node: i64, expected: i64) -> i64 {
    let n_flags = p.nodes[node].flags; let n_first = p.nodes[node].first; let n_tok = p.nodes[node].token;
    let saved = check_enter(c, c.function_node); let exit_start = c.exit_work.len;
    let saved_block_node = c.block_node; let saved_block_stmt = c.block_stmt;
    c.block_node = node;
    p.nodes[node].scope = c.scope as i32;
    if expected >= 0 && (p.types[expected].kind == TY_REF || p.types[expected].kind == TY_SLICE) { p.nodes[node].flags |= F_REFERENCE_CONTEXT; }
    var early = false; var mark = CheckFlowMark {};
    if (n_flags & (F_EARLY | F_NONLOCAL)) != 0 {
        mark = check_flow_mark(c);
        check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); early = true;
    }
    check_predeclare(p, c, n_first);
    let coro_blk_depth = c.coro_blk_nodes.len;
    let cp_blk = coro_path_push(c, node, -1, 0);
    if c.cur_coro >= 0 {
        c.coro_blk_nodes.push(node as i32);
        c.coro_blk_stmts.push(-1);
        c.coro_blk_scopes.push(c.scope as i32);
    }
    var child = n_first; var result = TYPE_VOID; var previous_child = -1;
    while child >= 0 {
        if !c.reachable {
            if previous_child < 0 { p.nodes[node].first = -1; } else { p.nodes[previous_child].next = -1; }
            p.nodes[node].last = previous_child as i32; p.nodes[node].flags &= ~F_TAIL; break;
        }
        let item_kind = p.nodes[child].kind; let item_flags = p.nodes[child].flags; let item_next = p.nodes[child].next;
        let fresh_base = c.linear_fresh.len;
        c.block_stmt = child;
        if c.cur_coro >= 0 && coro_blk_depth < c.coro_blk_stmts.len {
            c.coro_blk_stmts[coro_blk_depth] = child as i32;
            c.coro_blk_scopes[coro_blk_depth] = c.scope as i32;
        }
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
            let is_fn_body = c.function_node >= 0 && p.nodes[c.function_node].right == node;
            if tail_expected < 0 && is_fn_body { result = check_inferred_result(p, c, child, c.function_node); }
            else if c.linear_used && tail_expected < 0 && c.reachable && result >= 0 && type_holds_linear(p, result) && !lin_holds_nothing(p, child) {
                lin_consume(p, c, child, false);
            }
            check_copy_roots(c, node, child); c.returning = returning;
            if c.linear_used && tail_expected != -1 { lin_no_dropped(p, c, fresh_base); }
            else if c.linear_used && is_fn_body { lin_no_dropped(p, c, fresh_base); }
        } else {
            check_statement(p, c, child);
            if c.linear_used { lin_no_dropped(p, c, fresh_base); }
        }
        previous_child = child; child = p.nodes[child].next;
    }
    coro_path_pop(c, cp_blk);
    if c.coro_blk_nodes.len > coro_blk_depth {
        c.coro_blk_nodes.resize(coro_blk_depth, -1);
        c.coro_blk_stmts.resize(coro_blk_depth, -1);
        c.coro_blk_scopes.resize(coro_blk_depth, -1);
    }
    if (p.nodes[node].flags & F_TAIL) == 0 && expected >= 0 && expected != TYPE_VOID && c.reachable {
        diagnose(p, n_tok, "value-producing block must end with an expression");
    }
    if c.linear_used && c.reachable {
        lin_exit_scopes(p, c, c.scope, saved, n_tok, "the end of this block", -1);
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
        if c.linear_used && c.reachable { lin_agree(p, c, n_tok, "block"); }
        check_exits_consume(c, exit_start, node); check_flow_close(c, mark);
    }
    c.block_node = saved_block_node; c.block_stmt = saved_block_stmt;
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
    let cp_cond = coro_path_push(c, node, -1, 0);
    check_condition(p, c, n_left);
    coro_path_pop(c, cp_cond);
    var mark = check_flow_mark(c);
    let reachable = c.reachable;
    check_narrow_condition(p, c, n_left, true);
    let cp_then = coro_path_push(c, node, -1, 1);
    let left = check_expression(p, c, n_right, expected); let left_reachable = c.reachable;
    coro_path_pop(c, cp_then);
    if c.linear_used && expected != TYPE_VOID && left_reachable && left >= 0 && type_holds_linear(p, left) && !lin_holds_nothing(p, n_right) {
        lin_consume(p, c, n_right, false);
    }
    var left_flow = CheckSpan {}; check_flow_delta(c, mark, left_flow);
    check_flow_undo(c, mark); c.reachable = reachable;
    check_narrow_condition(p, c, n_left, false);
    var right = TYPE_VOID;
    let cp_else = coro_path_push(c, node, -1, 1);
    if n_third >= 0 { right = check_expression(p, c, n_third, expected); }
    else if expected >= 0 && expected != TYPE_VOID { diagnose(p, n_tok, "if used as a value requires an else branch"); }
    coro_path_pop(c, cp_else);
    let right_reachable = c.reachable;
    if c.linear_used && expected != TYPE_VOID && right_reachable && n_third >= 0 && right >= 0 && type_holds_linear(p, right) && !lin_holds_nothing(p, n_third) {
        lin_consume(p, c, n_third, false);
    }
    var right_flow = CheckSpan {}; check_flow_delta(c, mark, right_flow);
    check_flow_join(p, c, left_flow, right_flow, left_reachable, right_reachable);
    check_flow_close(c, mark);
    c.reachable = left_reachable || right_reachable;
    if c.linear_used && c.reachable { lin_agree(p, c, n_tok, "if"); }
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
                var breaks = LifeBreakValues {};
                let ty = p.nodes[operand].type_id;
                if ty >= 0 && p.types[ty].kind != TY_REF && check_type_property(p, ty, 6) != 0 &&
                   !life_storage_path(p, operand) && !life_fresh(p, breaks, operand, true) {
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
    // Address comparison cannot write through the implicit reference.
    check_wrap_borrow(p, c, node, reference);
    return reference;
}
inline fn check_unwrap_ref(p: Program&, node: i64, ty: i64) -> i64 {
    if ty >= 0 && p.types[ty].kind == TY_REF {
        let element = p.types[ty].element; check_wrap_unary(p, node, T_MUL, element); return element;
    }
    return ty;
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
        if kind == N_NAME && c.linear_used && n_sym >= 0 {
            let lvi = check_variable_index(c, n_sym);
            if lvi >= 0 { lin_use_var(p, c, lvi, node); }
        }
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
            let symbol = if n_sym >= 0 { n_sym } else { check_lookup_name(p, c, node) };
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
                    if (sflags & S_GLOBAL) != 0 && snode >= 0 {
                        if c.layout_depth > 0 {
                            if p.symbols[symbol].type_id < 0 { coro_layout_resolve_global(p, c, symbol, tok); }
                        } else if (p.nodes[snode].flags & F_CHECKED) == 0 {
                            check_variable(p, c, snode);
                        }
                    }
                    result = p.symbols[symbol].type_id;
                    let vi = check_variable_index(c, symbol); check_environment_note(p, c, symbol);
                    if vi >= 0 && c.variables[vi].narrowed >= 0 { result = c.variables[vi].narrowed; }
                    let element_access = path_base && (sflags & S_GLOBAL) == 0 && stype >= 0 && p.types[stype].kind != TY_REF && p.types[stype].kind != TY_SLICE;
                    if vi >= 0 && !c.variables[vi].assigned && !element_access {
                        diag_tok_err(p, tok, "value is read before it is definitely assigned: `", tok);
                    }
                    if vi >= 0 && c.linear_used { lin_use_var(p, c, vi, node); }
                    check_capture(p, c, symbol); check_copy_roots(c, node, -symbol - 10);
                }
            }
        }
    } else if kind == N_UNARY {
        let cp_un = coro_path_push(c, node, 0, 0);
        if integer == T_BITAND {
            let ty = check_single_expression(p, c, left);
            if !check_addressable(p, left) && !(ty >= 0 && p.types[ty].kind == TY_REF) { diagnose(p, tok, "reference requires addressable storage"); }
            check_require_referenceable(p, c, left);
            var rflags = 0; if check_borrow_readonly(p, c, left) { rflags |= TF_CONST; }
            if ty >= 0 && p.types[ty].kind == TY_REF {
                result = check_read_value_type(p, c, left, ty);
                if type_is_linear(p, result) { result = type_borrowed_of(p, result); }
                check_copy_roots(c, node, left);
            } else {
                var base_ty = ty;
                if base_ty >= 0 && type_is_linear(p, base_ty) {
                    if p.types[base_ty].kind == TY_SLICE { diagnose(p, tok, "cannot take a reference to a linear slice"); }
                    else { base_ty = type_borrowed_of(p, base_ty); }
                }
                if base_ty >= 0 && p.types[base_ty].storage == 1 { rflags |= TF_CONST; }
                result = check_type(p, TY_REF, base_ty, 0, -1, rflags);
                if (rflags & TF_CONST) == 0 { check_named_writable(p, c, check_place_root(p, left), tok); }
                check_add_root(c, node, check_place_root(p, left), check_reference_kind(p, left));
            }
        } else if integer == T_MUL {
            let ty = check_expression(p, c, left, -1);
            if ty < 0 || p.types[ty].kind != TY_REF { diag_type_err(p, tok, "dereference requires a reference: got `", ty); }
            else { result = p.types[ty].element; check_copy_roots(c, node, left); }
        } else if integer == T_NOT {
            check_condition(p, c, left); result = TYPE_BOOL;
        } else {
            var ty = check_value(p, c, left, -1);
            if ty >= 0 && type_is_linear(p, ty) { ty = type_borrowed_of(p, ty); }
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
        coro_path_pop(c, cp_un);
    } else if kind == N_BINARY {
        let op = integer;
        if op == T_ANDAND || op == T_OROR {
            let cp_bl = coro_path_push(c, node, 0, 0);
            check_condition(p, c, left);
            coro_path_pop(c, cp_bl);
            var mark = check_flow_mark(c);
            let reachable = c.reachable; check_narrow_condition(p, c, left, op == T_ANDAND);
            var narrowed = CheckList {}; check_logical_capture(c, narrowed);
            let cp_br = coro_path_push(c, node, 1, 1);
            check_condition(p, c, right); check_logical_record(c, node, narrowed);
            coro_path_pop(c, cp_br);
            var after = CheckSpan {}; check_flow_delta(c, mark, after); let right_reachable = c.reachable;
            // The state before the right operand meets the state after it;
            // optional globals keep their state from before the operator.
            for index in after.first..after.first + after.count {
                let d = c.flow_work[index]; let vi = d.variable;
                let before = CheckFlowUndo { variable: vi, assigned: d.old_assigned, maybeassigned: d.old_maybeassigned, narrowed: d.old_narrowed,
                    lin_state: d.old_lin_state, lin_empty: d.old_lin_empty, lin_claim: d.old_lin_claim, lin_at: d.old_lin_at };
                let now = CheckFlowUndo { variable: vi, assigned: d.assigned, maybeassigned: d.maybeassigned, narrowed: d.narrowed,
                    lin_state: d.lin_state, lin_empty: d.lin_empty, lin_claim: d.lin_claim, lin_at: d.lin_at };
                check_flow_merge(p, c, vi, before, now, reachable, right_reachable);
                let symbol: const Symbol& = p.symbols[c.variables[vi].symbol]; let ty = symbol.type_id;
                if (symbol.flags & S_GLOBAL) != 0 && ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) != 0 {
                    check_flow_set(c, vi, d.old_assigned, d.old_maybeassigned, d.old_narrowed);
                }
            }
            check_logical_apply(c, node); c.reachable = reachable; check_flow_close(c, mark);
            if c.linear_used && c.reachable { lin_agree(p, c, tok, "logical operator"); }
            result = TYPE_BOOL;
        } else {
            var lt = -1; var rt = -1;
            let identity = op == T_DOTEQ || op == T_DOTNEQ;
            let null_comparison = (op == T_EQ || op == T_NEQ) && (p.nodes[left].kind == N_NULL || p.nodes[right].kind == N_NULL);
            if identity {
                let cp_l = coro_path_push(c, node, 0, 0); lt = check_identity_operand(p, c, left); coro_path_pop(c, cp_l);
                let cp_r = coro_path_push(c, node, 1, 1); rt = check_identity_operand(p, c, right); coro_path_pop(c, cp_r);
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
                let cp_l = coro_path_push(c, node, 0, 0); lt = check_expression(p, c, left, -1); coro_path_pop(c, cp_l);
                let cp_r = coro_path_push(c, node, 1, 1); rt = check_expression(p, c, right, -1); coro_path_pop(c, cp_r);
            } else {
                let cp_l = coro_path_push(c, node, 0, 0); lt = check_value(p, c, left, -1); coro_path_pop(c, cp_l);
                let cp_r = coro_path_push(c, node, 1, 1); rt = check_value(p, c, right, -1); coro_path_pop(c, cp_r);
            }
            if !identity {
                if lt >= 0 && type_is_linear(p, lt) { lt = type_borrowed_of(p, lt); }
                if rt >= 0 && type_is_linear(p, rt) { rt = type_borrowed_of(p, rt); }
            }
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
                            diag_two_types(p, tok, "numeric operands require compatible types: `", lt, "` and `", rt, "`\n  help: convert one operand explicitly with `as ...`");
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
                            diag_type_err(p, tok, "ordered comparison requires numeric operands: got `", lt);
                        }
                    } else {
                        diag_two_types(p, tok, "operator does not accept these operand types: `", lt, "` and `", rt);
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
            let variant, _ = check_find_member(p, c, p.types[enum_type].first, tok);
            if variant >= 0 {
                if p.nodes[variant].first >= 0 { diagnose(p, tok, "enum variant payload requires a constructor"); }
                p.nodes[node].kind = N_RECORD as i32; p.nodes[node].left = -1; p.nodes[node].symbol = variant as i32;
                result = enum_type;
                if check_enum_fixed_reason(p, enum_type) != 0 {
                    var variable = p.types[enum_type]; variable.flags |= F_VARIABLE_MODE;
                    result = add_type(p, variable); check_layout_nominal(p, c, result);
                }
            } else {
                diag_missing_member(p, tok, "unknown enum variant: `", enum_type, "variant", tok, p.types[enum_type].first, "variants");
            }
        } else {
            let cp_mem = coro_path_push(c, node, 0, 0);
            c.path_base = path_base; let ty = check_unwrap_ref(p, left, check_single_expression(p, c, left));
            coro_path_pop(c, cp_mem);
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
                let field, _ = check_find_member(p, c, p.types[ty].first, tok);
                if field >= 0 { result = p.nodes[field].type_id; p.nodes[node].symbol = field as i32; }
                else { diag_missing_member(p, tok, "struct has no field of this name: `", ty, "field", tok, p.types[ty].first, "fields"); }
                check_copy_roots(c, node, left);
            } else {
                diag_type_err(p, tok, "member access requires an aggregate, array or enum type: got `", ty);
            }
        }
    } else if kind == N_INDEX || kind == N_SLICE {
        let cp_idx0 = coro_path_push(c, node, 0, 0);
        c.path_base = true; let ty = check_unwrap_ref(p, left, check_single_expression(p, c, left));
        coro_path_pop(c, cp_idx0);
        if ty < 0 || p.types[ty].kind != TY_ARRAY && p.types[ty].kind != TY_SLICE {
            diag_type_err(p, tok, "index or slice requires an array or slice: got `", ty);
        } else {
            let arr_elem = p.types[ty].element; let arr_count = p.types[ty].count;
            let arr_kind = p.types[ty].array_kind; let arr_flags = p.types[ty].flags;
            if right >= 0 { let cp_idx1 = coro_path_push(c, node, 1, 1); let it = check_value(p, c, right, -1); coro_path_pop(c, cp_idx1); if c.reachable && !check_integer(it) { diagnose(p, tok, "array index must be an integer"); } }
            if third >= 0 { let cp_idx2 = coro_path_push(c, node, 2, 2); let it = check_value(p, c, third, -1); coro_path_pop(c, cp_idx2); if c.reachable && !check_integer(it) { diagnose(p, tok, "slice bound must be an integer"); } }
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
        let cp_cast = coro_path_push(c, node, 0, 0);
        if (flags & (F_SYNTHETIC | F_UNSIGNED)) == (F_SYNTHETIC | F_UNSIGNED) && destination >= 0 && p.types[destination].kind == TY_REF {
            source = check_expression(p, c, left, -1);
        } else { source = check_value(p, c, left, -1); }
        coro_path_pop(c, cp_cast);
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
            else if type_is_linear(p, destination) && !type_is_linear(p, source) && !lin_in_trusted(p, c) {
                diagnose(p, tok, "cannot cast a non-linear value to a linear type outside a trusted fn");
            }
            else if check_numeric(check_numeric_value_type(p, source)) && check_numeric(check_numeric_value_type(p, destination)) || source == TYPE_BOOL && check_integer(check_numeric_value_type(p, destination)) ||
               check_integer(check_numeric_value_type(p, source)) && destination == TYPE_BOOL || check_conversion(p, c, left, source, destination) >= 0 {
                result = destination;
                if type_is_linear(p, destination) && type_is_linear(p, source) { lin_consume(p, c, left, false); }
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
    } else if kind == N_CONST_FOR || kind == N_CONST_IF || kind == N_CONST_ASSERT { result = check_const_for(p, c, node, expected); }
    else if kind == N_YIELD { result = coro_check_yield(p, c, node); }
    else if kind == N_DEFER { check_defer(p, c, node); result = TYPE_VOID; }
    else if kind == N_EMPTY { result = TYPE_VOID; }
    else if kind == N_EXPR_STMT { check_expression(p, c, left, TYPE_VOID); result = TYPE_VOID; }
    else { diagnose(p, tok, "syntax node is not a valid expression"); }
    if check_addressable(p, node) || kind == N_CALL { result = check_plain_value_type(p, result); }
    p.nodes[node].type_id = result as i32;
    check_nonnegative_result(p, c, node, kind, integer, flags, right, third, result);
    if entry_reachable && !c.reachable { p.nodes[node].flags |= F_DIVERGES; }
    if kind != N_FUNCTION_VALUE {
        p.nodes[node].flags |= F_CHECKED;
        if c.linear_used || (result >= 0 && type_holds_linear(p, result)) { lin_note_fresh(p, c, node, result); }
    }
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
fn check_loop_backedge(p: Program&, c: Checker&, node: i64, edge: CheckSpan, weakened: CheckList&, lw_base: i64) {
    for at in edge.first..edge.first + edge.count {
        let flow = c.flow_work[at]; let vi = flow.variable; let symbol = c.variables[vi].symbol;
        if !flow.old_maybeassigned && flow.maybeassigned && (p.symbols[symbol].flags & S_MUTABLE) == 0 {
            diagnose(p, p.nodes[node].token, "let binding may already be assigned on a loop backedge");
        }
        if flow.old_narrowed >= 0 && !check_same_type(p, flow.old_narrowed, flow.narrowed) {
            check_list_push(c, weakened, symbol);
        }
        if c.linear_used && (c.variables[vi].linear || c.variables[vi].linear_borrow) {
            let js, je, jc0, ja = lin_join_state(flow.old_lin_state, flow.old_lin_empty, flow.old_lin_claim, flow.old_lin_at,
                                                 flow.lin_state, flow.lin_empty, flow.lin_claim, flow.lin_at);
            var jc = jc0;
            if js == LS_MIXED { jc = -1; }
            if js != flow.old_lin_state || je != flow.old_lin_empty || (js == LS_MIXED && jc != flow.old_lin_claim) {
                var found = -1;
                for wi in lw_base..c.lin_weak_stack.len { if c.lin_weak_stack[wi].variable == vi { found = wi; break; } }
                if found < 0 {
                    c.lin_weak_stack.push(CheckLinearEffect { variable: vi, state: js, empty: je, claim: jc, at: ja });
                } else {
                    let prev = c.lin_weak_stack[found];
                    let ms, me, mc0, ma = lin_join_state(prev.state, prev.empty, prev.claim, prev.at, js, je, jc, ja);
                    var mc = mc0; if ms == LS_MIXED { mc = -1; }
                    c.lin_weak_stack[found].state = ms; c.lin_weak_stack[found].empty = me;
                    c.lin_weak_stack[found].claim = mc; c.lin_weak_stack[found].at = ma;
                }
            }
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
fn check_join_literal(p: Program&, c: Checker&, node: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 64 { return false; }
    if check_bottom(p, node) { return true; }
    if !check_is_value_cfg(p, node, true) { return check_integer_constants(p, c, node) || check_float_literal_tree(p, node, 0); }
    var leaves = CheckList {};
    if !check_collect_value_leaves(p, c, node, leaves, 11, depth) { return false; }
    for index in 0..leaves.count {
        let lf = check_list_at(c, leaves, index);
        if !check_integer_constants(p, c, lf) && !check_float_literal_tree(p, lf, 0) { return false; }
    }
    return true;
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
    var pre_left: i64 = -1;
    if n_kind == N_WHILE { check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); }
    if n_kind == N_WHILE {
        if c.linear_used || c.narrowed_count > 0 { var lb = CheckList {}; pre_left = check_clone(p, c, n_left, lb); }
        let cp_wc = coro_path_push(c, node, -1, 0);
        check_condition(p, c, n_left);
        coro_path_pop(c, cp_wc);
    }
    var sequence = false;
    if n_kind == N_FOR {
        let cp_fi = coro_path_push(c, node, 0, 0);
        let source = check_single_expression(p, c, n_left);
        coro_path_pop(c, cp_fi);
        var element = TYPE_I64; var sequence_type = -1;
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
            if index == 0 && sequence && element >= 0 && type_holds_linear(p, element) {
                c.linear_used = true;
                if !type_is_linear(p, element) {
                    if !byref { diagnose(p, p.nodes[binding].token, "elements holding linear values are borrowed by reference in a for loop: write for &x in ..."); }
                } else {
                    if byref && p.types[element].kind != TY_REF {
                        diagnose(p, p.nodes[binding].token, "a linear element is borrowed directly without & in a for loop");
                    }
                    ty = type_borrowed_of(p, ty);
                }
            }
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
            lin_track(p, c, vi);
            // The copied sequence element slot is immutable; range/count loop
            // variables and index bindings are writable local copies.
            c.variables[vi].readonly = sequence && index == 0 && (p.nodes[binding].flags & F_REFERENCE) == 0;
            if (p.nodes[binding].flags & F_REFERENCE) != 0 {
                check_add_root(c, -symbol - 10, check_place_root(p, n_left), 1);
            }
            index += 1; binding = p.nodes[binding].next;
        }
        if c.cur_coro >= 0 { coro_for_vars(p, c, node, sequence, element); }
        mark = check_flow_mark(c);
    }
    if n_kind != N_WHILE { check_push_loop(c, CheckLoop { node: node, scope: c.scope, function_node: c.function_node, expected: expected, returning: c.returning, mark: mark }); }
    var entry = check_flow_mark(c);
    if n_kind == N_WHILE { check_narrow_condition(p, c, n_left, true); }
    var pre_right: i64 = -1;
    if c.linear_used || c.narrowed_count > 0 { var rb = CheckList {}; pre_right = check_clone(p, c, n_right, rb); }
    let returning = c.returning; c.returning = false;
    let cp_lb = coro_path_push(c, node, -1, if n_kind == N_LOOP { 0 } else { 1 });
    check_expression(p, c, n_right, TYPE_VOID);
    coro_path_pop(c, cp_lb);
    c.returning = returning;
    if c.reachable { check_flow_exit(c, node, mark, true); }
    var weakened = CheckList {};
    let lw_base = c.lin_weak_stack.len;
    for index in exit_start..c.exit_work.len {
        let edge = c.exit_work[index];
        if edge.target == node && edge.backedge {
            check_loop_backedge(p, c, node, edge.flow, weakened, lw_base);
        }
    }
    let lw_end = c.lin_weak_stack.len;
    if weakened.count > 0 || lw_end > lw_base {
        check_flow_undo(c, entry); check_flow_close(c, entry);
        for index in 0..weakened.count { let symbol = check_list_at(c, weakened, index); check_set_narrowed(c, check_variable_index(c, symbol), -1); }
        for wi in lw_base..lw_end {
            let lw = c.lin_weak_stack[wi];
            lin_set(c, lw.variable, lw.state, lw.empty, lw.claim, lw.at);
        }
        if c.lin_weak_stack.len > lw_base { c.lin_weak_stack.resize(lw_base); }
        c.reachable = true;
        var bindings = CheckList {};
        if n_kind == N_WHILE {
            let condition = if pre_left >= 0 { pre_left } else { check_clone(p, c, n_left, bindings) };
            p.nodes[node].left = condition as i32;
            let cp_wc2 = coro_path_push(c, node, -1, 0);
            check_condition(p, c, condition);
            coro_path_pop(c, cp_wc2);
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
        let body = if pre_right >= 0 { pre_right } else { check_clone(p, c, n_right, bindings) };
        p.nodes[node].right = body as i32;
        let cp_lb2 = coro_path_push(c, node, -1, if n_kind == N_LOOP { 0 } else { 1 });
        c.returning = false; check_expression(p, c, body, TYPE_VOID); c.returning = returning;
        coro_path_pop(c, cp_lb2);
    }
    let loop_state = c.loop_stack[li]; c.loop_count -= 1;
    check_flow_undo(c, entry); check_flow_close(c, entry);
    var fallthrough = n_kind != N_LOOP;
    if n_kind == N_WHILE { let condition = check_constant(p, c, p.nodes[node].left, 0); if condition.valid && condition.value != 0 { fallthrough = false; } }
    if n_kind == N_WHILE && fallthrough && c.linear_used {
        check_narrow_condition(p, c, p.nodes[node].left, false, true);
    }
    let reach = check_join_control_exits(p, c, node, exit_start, fallthrough, mark); c.reachable = reach;
    if c.linear_used && c.reachable {
        lin_exit_scopes(p, c, c.scope, saved, n_tok, "the end of this loop", -1);
        lin_agree(p, c, n_tok, "loop");
    }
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
            let cp_brk = coro_path_push(c, node, 0, 0);
            ty = check_value(p, c, n.left, expected, c.tuple_context); c.returning = returning;
            coro_path_pop(c, cp_brk);
            if expected < 0 { ty = check_index_value(p, n.left, ty); }
            if c.linear_used && expected < 0 && c.reachable && ty >= 0 && type_holds_linear(p, ty) && !lin_holds_nothing(p, n.left) {
                lin_consume(p, c, n.left, false);
            }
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
            if c.linear_used {
                let stop_sc = if target.scope >= 0 { c.scopes[target.scope].parent } else { -1 };
                lin_exit_scopes(p, c, c.scope, stop_sc, n.token, "this break", -1);
            }
            check_flow_exit(c, target.node, target.mark);
            if n.left >= 0 { check_copy_roots(c, target.node, n.left); }
        }
    } else if c.reachable {
        if c.linear_used {
            lin_exit_scopes(p, c, c.scope, target.scope, n.token, "this continue", -1);
        }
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
    let cp_ms = coro_path_push(c, node, -1, 0);
    var source = check_value(p, c, n.left, -1); c.returning = returning;
    coro_path_pop(c, cp_ms);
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
                let variant, _ = check_find_member(p, c, p.types[source].first, pat.token);
                if variant < 0 {
                    diag_missing_member(p, pat.token, "match pattern names no variant of this enum: `", source, "variant", pat.token, p.types[source].first, "variants");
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
        let cp_ma = coro_path_push(c, node, -1, 1);
        if statement { check_expression(p, c, a.right, TYPE_VOID); }
        else {
            ty = check_value(p, c, a.right, arm_expected, c.tuple_context);
            if !c.reachable && ty < 0 && p.nodes[a.right].type_id >= 0 { ty = p.nodes[a.right].type_id; }
        }
        coro_path_pop(c, cp_ma);
        if c.reachable {
            if c.linear_used && !statement && arm_expected < 0 && ty >= 0 && type_holds_linear(p, ty) && !lin_holds_nothing(p, a.right) {
                lin_consume(p, c, a.right, false);
            }
            if c.linear_used { lin_exit_scopes(p, c, c.scope, saved, a.token, "the end of this match arm", -1); }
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
    var oneof_start: i64 = -1; var oneof_len: i64 = 0;
    if enum_match && !wildcard {
        var scr = n.left;
        while scr >= 0 && p.nodes[scr].kind == N_UNARY && p.nodes[scr].integer == T_MUL { scr = p.nodes[scr].left; }
        if scr >= 0 && p.nodes[scr].kind == N_YIELD && p.nodes[scr].aux >= 0 {
            let cy = p.coro.yields[p.nodes[scr].aux];
            if cy.accepts_len > 1 { oneof_start = cy.accepts_start; oneof_len = cy.accepts_len; }
        } else if scr >= 0 && p.nodes[scr].kind == N_NAME && p.nodes[scr].symbol >= 0 {
            let oi = coro_oneof_find(p, p.nodes[scr].symbol);
            if oi >= 0 { oneof_start = p.coro.oneofs[oi].accepts_start; oneof_len = p.coro.oneofs[oi].accepts_len; }
        }
    }
    if enum_match && oneof_start >= 0 {
        exhaustive = true;
        for ai in 0..oneof_len {
            let want_tag = p.coro.accepts[oneof_start + ai] as i64;
            var covered = false;
            for ti in 0..tags.count {
                if check_list_at(c, tags, ti) == want_tag { covered = true; break; }
            }
            if !covered {
                exhaustive = false;
                var vn: i64 = -1;
                var vcur = p.types[source].first;
                while vcur >= 0 { if p.nodes[vcur].integer == want_tag { vn = vcur; break; } vcur = p.nodes[vcur].next; }
                var omsg: u8[>..] = [];
                omsg.append("match does not cover variant ");
                diag_append_type(p, source, omsg);
                if vn >= 0 { omsg.push('.'); omsg.append(token_text(p, p.nodes[vn].token)); }
                diagnose(p, n.token, omsg);
                break;
            }
        }
    } else if enum_match && tags.count == p.types[source].count { exhaustive = true; }
    // Integer patterns always retain an explicit default arm, including a
    // complete finite-width partition. Enum wildcards may be empty after
    // specialization and remain valid generic code.
    if !exhaustive && oneof_start < 0 {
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
    if c.linear_used && any_reachable { lin_agree(p, c, n.token, "match"); }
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
    if target >= 0 && (p.nodes[target].flags & F_CORO_RESUME_FN) != 0 {
        coro_check_return(p, c, node, target);
        return;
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
    let implicit_ret = (n_flags & F_IMPLICIT_RETURN) != 0;
    let saved_lin_used = c.linear_used;
    let saved_skip_lin = c.skip_linear_consume;
    if implicit_ret { c.linear_used = false; c.skip_linear_consume = true; }
    let single_return = n_first >= 0 && p.nodes[n_first].next < 0;
    if single_return {
        let saved = c.tuple_context; c.tuple_context = expected < 0 || p.types[expected].kind == TY_TUPLE;
        let value_type = check_expression(p, c, n_first, expected); c.tuple_context = saved;
        if !c.reachable { if implicit_ret { c.linear_used = saved_lin_used; c.skip_linear_consume = saved_skip_lin; } return; }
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
        if !c.reachable { if implicit_ret { c.linear_used = saved_lin_used; c.skip_linear_consume = saved_skip_lin; } return; }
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
    if implicit_ret { c.linear_used = saved_lin_used; c.skip_linear_consume = saved_skip_lin; }
    var actual = check_tuple(p, converted_first);
    if forward_tuple && converted_first >= 0 { actual = p.nodes[converted_first].type_id; }
    if expected >= 0 && !check_same_type(p, expected, actual) {
        if n_first < 0 || !single_return || check_conversion(p, c, n_first, actual, expected) < 0 {
            diag_two_types(p, n_tok, "return values do not match the function result signature: got `", actual, "`, expected `", expected, "`", true);
        }
    }
    if (n_flags & F_IMPLICIT_RETURN) == 0 && c.linear_used && c.reachable {
        let t_scope: i64 = p.nodes[target].scope;
        let stop_sc = if t_scope >= 0 { c.scopes[t_scope].parent } else { -1 };
        lin_exit_scopes(p, c, c.scope, stop_sc, n_tok, "this return", target);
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
        let saved_md = c.multidest_node; c.multidest_node = check_list_at(c, values, 0);
        let cp_v = coro_path_push(c, node, 0, 0);
        tuple = check_value(p, c, check_list_at(c, values, 0), -1, true);
        coro_path_pop(c, cp_v);
        c.multidest_node = saved_md;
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
                if ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & (TF_OPTIONAL | TF_LINEAR)) == 0 {
                    let element = p.types[ty].element;
                    if check_size_class(p, element, 0) == 0 || p.types[element].storage == 1 { ty = element; }
                }
                if ty >= 0 && !type_is_linear(p, ty) && p.types[ty].index_type < 0 { ty = check_numeric_value_type(p, ty); }
            } else if ty >= 0 && type_is_linear(p, ty) { ty = type_borrowed_of(p, ty); }
        }
        else if index < values.count {
            init = check_list_at(c, values, index);
            let cp_vi = coro_path_push(c, node, index, index);
            if (n_flags & F_REFERENCE) != 0 && annotation < 0 {
                ty = check_read_value_type(p, c, init, check_single_expression(p, c, init));
                if ty >= 0 && type_is_linear(p, ty) { ty = type_borrowed_of(p, ty); }
                if ty >= 0 && p.types[ty].kind != TY_REF && p.types[ty].kind != TY_SLICE {
                    if !check_addressable(p, init) { diagnose(p, n_tok, ".= initialization requires storage, reference or slice"); }
                    else {
                        var flags = 0;
                        if check_readonly(p, c, init) || p.types[ty].storage == 1 { flags |= TF_CONST; }
                        ty = check_type(p, TY_REF, ty, 0, -1, flags);
                        check_wrap_borrow(p, c, init, ty, n_tok);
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
                if annotation < 0 && ty >= 0 && !lin_holds_nothing(p, init) && type_holds_linear(p, ty) {
                    let src_vi = lin_var_named(p, c, init);
                    if src_vi >= 0 {
                        var msg: u8[>..] = []; msg.append("moving linear variable `");
                        msg.append(token_text(p, p.symbols[c.variables[src_vi].symbol].name_token));
                        msg.append("` requires an explicit type annotation; write `let b: ");
                        diag_append_type(p, ty, msg); msg.append(" = ...` to move, or `.=` to borrow");
                        diagnose(p, n_tok, msg);
                    }
                    lin_consume(p, c, init, false);
                }
                if annotation < 0 && ty >= 0 && check_size_class(p, ty, 0) > 0 && check_addressable(p, init) {
                    var flags = 0;
                    if check_readonly(p, c, init) { flags |= TF_CONST; }
                    ty = check_type(p, TY_REF, ty, 0, -1, flags);
                    check_wrap_borrow(p, c, init, ty);
                }
            }
            if annotation >= 0 { check_slot_value(p, c, init, annotation); ty = annotation; }
            coro_path_pop(c, cp_vi);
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
        if global && ty >= 0 && type_is_linear(p, ty) && !type_linear_emptyable(p, ty) {
            diagnose(p, n_tok, "a global of non-emptyable linear type would hold its obligation for good; keep it in a local or declare a linear T? or linear T[:]");
        }
        if (p.symbols[symbol].flags & S_GLOBAL) != 0 && ty >= 0 && p.types[ty].kind == TY_REF && (p.types[ty].flags & TF_OPTIONAL) != 0 { c.optional_globals = true; }
        if index == 0 { p.nodes[node].symbol = symbol as i32; p.nodes[node].type_id = ty as i32; }
        if (n_flags & (F_SYNTHETIC | F_CORO)) == (F_SYNTHETIC | F_CORO) {
            p.symbols[symbol].flags |= S_CORO_PARAM;
        }
        if !global && names.count == 1 && values.count == 1 && init >= 0 && p.nodes[init].kind == N_YIELD && p.nodes[init].aux >= 0 {
            let cy = p.coro.yields[p.nodes[init].aux];
            if cy.accepts_len > 1 {
                p.coro.oneofs.push(CoroOneOf { sym: symbol as i32, accepts_start: cy.accepts_start, accepts_len: cy.accepts_len });
            }
        }
        let vi = check_variable_index(c, symbol);
        if vi >= 0 {
            if (n_flags & (F_SYNTHETIC | F_CORO)) == (F_SYNTHETIC | F_CORO) {
                c.variables[vi].coro_param = p.nodes[node].aux;
            }
            check_set_assigned(c, vi, init >= 0, init >= 0);
            lin_track(p, c, vi);
            if c.variables[vi].linear && init >= 0 && tuple < 0 {
                if !type_is_linear(p, ty) { c.variables[vi].lin_empty = lin_lit_empty_leaves(p, init, ty); }
                else if type_linear_emptyable(p, ty) && lin_holds_nothing(p, init) { c.variables[vi].lin_state = LS_EMPTY; }
            }
            if c.linear_used && !global && (n_flags & F_VAR) == 0 && ty >= 0 && p.types[ty].kind == TY_REF && !type_is_linear(p, ty) && init >= 0 && tuple < 0 {
                lin_note_alias(p, c, vi, init);
            }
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
        if !global && names.count > 1 && ty >= 0 && (p.types[ty].kind == TY_ARRAY || root_struct_type(p, ty)) && type_holds_linear(p, ty) {
            diagnose(p, n_tok, "an array of linear-holding elements must be declared as a standalone statement with one name");
        }
    }
    if !global && names.count == 1 && p.nodes[node].symbol >= 0 {
        lin_guard_arrays(p, c, node, p.nodes[node].symbol);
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
            if (p.symbols[symbol].flags & S_GLOBAL) != 0 && c.layout_depth > 0 &&
               p.symbols[symbol].node >= 0 && (p.nodes[p.symbols[symbol].node].flags & F_CHECKED) == 0 {
                coro_layout_resolve_global(p, c, symbol, target_tok);
                if p.symbols[symbol].type_id < 0 { return; }
            }
            check_environment_note(p, c, symbol); p.nodes[n_left].symbol = symbol as i32; ty = p.symbols[symbol].type_id; p.nodes[n_left].type_id = ty as i32;
        }
        else { diagnose(p, target_tok, "assignment target is unknown"); }
    } else {
        let cp_al = coro_path_push(c, node, 0, 0);
        c.path_base = true; ty = check_expression(p, c, n_left, -1);
        coro_path_pop(c, cp_al);
    }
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
        let cp_ar = coro_path_push(c, node, 1, 1);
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
        coro_path_pop(c, cp_ar);
        if prior_pool != 0 && prior_pool != check_pool_flags(p, c, n_right, true) {
            diagnose(p, n_tok, "rebinding a pool reference requires another pool of the same kind");
        }
        if n_int == T_ASSIGN || n_int == T_DOTASSIGN { check_slot_value(p, c, n_right, value_type); }
    }
    else if n_int != T_INC && n_int != T_DEC { diagnose(p, n_tok, "assignment has no right operand"); }
    if n_int != T_ASSIGN && n_int != T_DOTASSIGN {
        if type_holds_linear(p, value_type) { diagnose(p, n_tok, "compound assignment cannot modify a linear value"); }
        if p.types[value_type].kind == TY_INT && p.types[value_type].index_type >= 0 { diagnose(p, n_tok, "arithmetic computes a plain integer and cannot update index or bound storage"); }
        if !check_numeric(check_numeric_value_type(p, value_type)) { diagnose(p, n_tok, "compound assignment requires numeric storage"); }
        let symbol = check_place_root(p, n_left); let vi = check_variable_index(c, symbol);
        if vi >= 0 && p.nodes[n_left].kind == N_NAME && !c.variables[vi].assigned { diagnose(p, n_tok, "compound assignment reads uninitialized storage"); }
    }
    let lhs_through_ref = ty >= 0 && p.types[ty].kind == TY_REF && !rebind;
    let lhs_whole_var = target_kind == N_NAME && !lhs_through_ref;
    let lhs_vi = if lhs_whole_var && p.nodes[n_left].symbol >= 0 { check_variable_index(c, p.nodes[n_left].symbol) } else { -1 };
    let lin_stored = lin_assign(p, c, node, n_left, value_type, lhs_whole_var, lhs_vi);
    check_assignment_target(p, c, n_left, n_right, rebind);
    if lin_stored && lhs_whole_var && lhs_vi >= 0 && c.variables[lhs_vi].linear {
        let vty = p.symbols[c.variables[lhs_vi].symbol].type_id;
        if type_is_linear(p, vty) {
            let st = if type_linear_emptyable(p, vty) && n_right >= 0 && lin_holds_nothing(p, n_right) { LS_EMPTY } else { LS_HELD };
            lin_set(c, lhs_vi, st, 0, 0, -1);
        } else {
            let em = if n_right >= 0 { lin_lit_empty_leaves(p, n_right, vty) } else { 0 as u32 };
            lin_set(c, lhs_vi, LS_HELD, em, 0, -1);
        }
    } else if rebind && lhs_whole_var && lhs_vi >= 0 && c.variables[lhs_vi].linear_borrow {
        lin_set(c, lhs_vi, LS_HELD, 0, 0, -1);
        c.variables[lhs_vi].linear_alias = -1;
    }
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
fn gp_grow_check_scope_column(arr: i64[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(0); }
}

struct CheckBatchOut {
    first: i64 = 0, end: i64 = 0, status: i64 = 0,
    checked_checkfree: bool = false, has_export: bool = false,
}
struct CheckBatchCtx {
    program: const Program&, elem_bad: const bool[:], has_optional: bool = false,
}

fn check_validate_range(ctx: const CheckBatchCtx&, out: CheckBatchOut&) {
    var diagnostics: Diagnostic[>..] = [];
    var messages: u8[>..] = [];
    var local = ctx.program;
    local.diagnostics .= diagnostics;
    local.messages .= messages;
    local.has_checked_checkfree = false;
    var has_export = false;
    if !check_validate_nodes_range(local, out.first, out.end, ctx.elem_bad, ctx.has_optional, true, has_export) {
        out.status = 1; return;
    }
    out.checked_checkfree = local.has_checked_checkfree;
    out.has_export = has_export;
}
fn gp_check_range(ctx: const CheckBatchCtx&, out: CheckBatchOut[:], begin: i64, end: i64) {
    for i in begin..end { check_validate_range(ctx, out[i]); }
}
fn gp_check_dispatch(jobs: i64, ctx: const CheckBatchCtx&, out: CheckBatchOut[:]) -> bool {
    gp_check_range(ctx, out, 0, out.len);
    return true;
}
fn check_validate_parallel(p: Program&) -> bool {
    if p.nodes.len < 32768 || p.diagnostics.len != 0 { return false; }
    var elem_bad: bool[>..] = [];
    var has_optional = false;
    var has_index_owners = false;
    check_validate_prepare_types(p, elem_bad, has_optional, has_index_owners);
    var outputs: CheckBatchOut[>..] = [];
    let count = p.nodes.len;
    let chunks = if p.jobs > 1 { p.jobs * 2 } else { 1 };
    for i in 0..chunks {
        outputs.push(CheckBatchOut { first: count * i / chunks, end: count * (i + 1) / chunks });
    }
    let ctx = CheckBatchCtx { program: p, elem_bad: elem_bad[..], has_optional: has_optional };
    if chunks > 1 { gp_check_dispatch(p.jobs, ctx, outputs[..]); }
    else { check_validate_range(ctx, outputs[0]); }
    var checked_checkfree = false;
    var has_export = false;
    for out in outputs {
        if out.status != 0 { return false; }
        checked_checkfree = checked_checkfree || out.checked_checkfree;
        has_export = has_export || out.has_export;
    }
    p.has_checked_checkfree = checked_checkfree;
    check_validate_post_nodes(p, has_index_owners, has_export);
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


// =========================================================================
// Resident --watch checked-body replay for ordinary top-level functions
// =========================================================================
var watch_reused_bodies: i64 = 0;
var watch_reused_chk_bodies: i64 = 0;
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
struct WatchChkGlobUse { sym: i32 = -1, kind: u8 = 0, after_call: i32 = 0, tok_src: i32 = -1, tok_off: i32 = 0 }
struct WatchChkRecGlobUse { sym: i32 = -1, kind: u8 = 0, call_at: i32 = 0, tok: i32 = -1 }
struct WatchChkSumMemo { valid: bool = false, ok: bool = false, flags: i64 = 0, ret_tid: i64 = -1, eff_h: u64 = 0, rr_h: u64 = 0 }
struct WatchChkScope { parent: i32 = -1, rel_depth: i32 = 0 }
struct WatchChkSym {
    flags: i64 = 0, offset: i64 = 0,
    type_id: i32 = -1, index: i32 = -1, slot: i32 = -1, scope: i32 = -1,
    node_ref: i32 = -1, tok_src: i32 = -1, tok_off: i32 = 0,
}
struct WatchChkNode {
    target_ref: i32 = -1,
    integer: i64 = 0, flags: i64 = 0,
    kind: i32 = 0,
    has_tok: u8 = 0, sym_kind: u8 = 0, aux_kind: u8 = 0, int_is_tok: u8 = 0,
    tok_src: i32 = -1, tok_off: i32 = 0,
    int_src: i32 = -1, int_off: i32 = 0,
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
    tok_src: i32 = -1, tok_off: i32 = 0,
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
struct WatchChkBody {
    src_id: i32 = -1, mod_id: i32 = -1,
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
struct WatchChkFn {
    fn_slot: i64 = -1, body_slot: i64 = -1,
    body: WatchChkBody = WatchChkBody {},
    closed: u8 = 0, sig_h: u64 = 0,
}
struct WatchChkParam { flags: i64 = 0, type_id: i32 = -1, sym_flags: i64 = 0, slot: i32 = 0 }
struct WatchChkSpec {
    k0: u64 = 0, k1: u64 = 0,
    orig_sym: i32 = -1,
    bind_first: i32 = 0, bind_count: i32 = 0,
    param_first: i32 = 0, param_count: i32 = 0,
    body: WatchChkBody = WatchChkBody {},
}
struct WatchChkRecFrame {
    fn_node: i64 = -1, call_start: i64 = 0, guse_start: i64 = 0,
    warn0: i64 = 0, diag0: i64 = 0, def0: i64 = 0, env0: i64 = 0, oex0: i64 = 0,
    need0: i64 = 0, rend0: i64 = 0, fmt0: i64 = 0, comp0: i64 = 0,
    luse0: i64 = 0, ptee0: i64 = 0, imp0: i64 = 0,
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
root struct WatchChkRecScratch {
    n_stamp: i32[>..] = [], n_val: i32[>..] = [], n_cur: i32 = 0,
    sc_stamp: i32[>..] = [], sc_val: i32[>..] = [], sc_cur: i32 = 0,
    sy_stamp: i32[>..] = [], sy_val: i32[>..] = [], sy_cur: i32 = 0,
    dt_stamp: i32[>..] = [], dt_val: i32[>..] = [], dt_cur: i32 = 0,
    spec_binds: WatchChkBind[>..] = [], spec_params: WatchChkParam[>..] = [], tparam_syms: i32[>..] = [],
    req_tys: i32[>..] = [], body_nodes: i32[>..] = [], body_mem: u8[>..] = [],
    synth_nodes: i32[>..] = [], synth_mem: u8[>..] = [], work: i32[>..] = [], work_mem: u8[>..] = [],
    local_scs: i32[>..] = [], local_syms: i32[>..] = [], param_syms: i32[>..] = [], sc_chain: i32[>..] = [],
    dtoks: WatchChkDynTok[>..] = [], strs: u8[>..] = [], mdeps: WatchChkModDep[>..] = [],
    seen_csyms: i32[>..] = [], spec_syms: i32[>..] = [], calls: WatchChkCall[>..] = [],
    binds: WatchChkBind[>..] = [], call_prefix: i32[>..] = [], guses: WatchChkGlobUse[>..] = [],
    scopes: WatchChkScope[>..] = [], syms: WatchChkSym[>..] = [], node_stids: i32[>..] = [],
    nodes: WatchChkNode[>..] = [], extras: WatchChkExtra[>..] = [],
    effs: WatchChkEff[>..] = [], rrs: WatchChkRR[>..] = [],
}
var wchk_rec = WatchChkRecScratch {};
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

fn wchk_remap_body(b: WatchChkBody&, old_to_new_mod: const i32[:], extra_ok: bool) -> bool {
    let nm = old_to_new_mod.len;
    let om = b.mod_id as i64;
    var ok = extra_ok && om >= 0 && om < nm && old_to_new_mod[om] >= 0;
    if ok {
        for mdi in b.mdep_first..b.mdep_first + b.mdep_count {
            let dmod = watch_chk_mod_deps[mdi].mod_id as i64;
            if dmod < 0 || dmod >= nm || old_to_new_mod[dmod] < 0 { ok = false; break; }
        }
    }
    if ok {
        for exi in b.extra_first..b.extra_first + b.extra_count {
            if watch_chk_extras[exi].origin_kind == 2 {
                let omod = watch_chk_extras[exi].origin_mod as i64;
                if omod < 0 || omod >= nm || old_to_new_mod[omod] < 0 { ok = false; break; }
            }
        }
    }
    if ok {
        b.mod_id = old_to_new_mod[om];
        for mdi in b.mdep_first..b.mdep_first + b.mdep_count {
            watch_chk_mod_deps[mdi].mod_id = old_to_new_mod[watch_chk_mod_deps[mdi].mod_id as i64];
        }
        for exi in b.extra_first..b.extra_first + b.extra_count {
            if watch_chk_extras[exi].origin_kind == 2 {
                watch_chk_extras[exi].origin_mod = old_to_new_mod[watch_chk_extras[exi].origin_mod as i64];
            }
        }
    } else {
        b.mod_id = -1;
    }
    return ok;
}

fn wchk_compact_body(e: WatchChkBody&, n_scopes: WatchChkScope[>..]&, n_syms: WatchChkSym[>..]&,
                     n_nodes: WatchChkNode[>..]&, n_extras: WatchChkExtra[>..]&, n_calls: WatchChkCall[>..]&,
                     n_effs: WatchChkEff[>..]&, n_rrs: WatchChkRR[>..]&, n_mdeps: WatchChkModDep[>..]&,
                     n_guses: WatchChkGlobUse[>..]&, n_rtys: i32[>..]&) {
    if e.mod_id < 0 {
        e.scope_count = 0; e.sym_count = 0; e.node_count = 0; e.extra_count = 0;
        e.call_count = 0; e.eff_count = 0; e.rr_count = 0; e.mdep_count = 0;
        e.guse_count = 0; e.req_ty_count = 0;
        return;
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

fn watch_chk_remap_modules(old_to_new_mod: const i32[:], old_to_new_node_off: const i64[:]) {
    watch_chk_clear_syn_cache();
    if !watch_chk_env_valid { return; }
    let nm = old_to_new_mod.len;
    var in_fn_slots: u8[>..] = [];
    in_fn_slots.resize(watch_chk_fns.len, 0);
    for eidx in watch_chk_fn_slots {
        if eidx >= 0 && (eidx as i64) < in_fn_slots.len { in_fn_slots[eidx] = 1; }
    }
    for fi in 0..watch_chk_fns.len {
        let entry: WatchChkFn& = watch_chk_fns[fi];
        let om = entry.body.mod_id as i64;
        if wchk_remap_body(entry.body, old_to_new_mod, entry.fn_slot >= 0) {
            let shift = old_to_new_node_off[om];
            entry.fn_slot += shift;
            if entry.body_slot >= 0 { entry.body_slot += shift; }
        } else {
            entry.fn_slot = -1;
            entry.body_slot = -1;
        }
    }
    watch_chk_fn_slots.clear();
    for fi in 0..watch_chk_fns.len {
        if in_fn_slots[fi] == 0 { continue; }
        let fs = watch_chk_fns[fi].fn_slot;
        if fs < 0 || watch_chk_fns[fi].body.mod_id < 0 { continue; }
        if watch_chk_fn_slots.len <= fs { watch_chk_fn_slots.resize(fs + 1, -1); }
        watch_chk_fn_slots[fs] = fi as i32;
    }
    for si in 0..watch_chk_specs.len {
        wchk_remap_body(watch_chk_specs[si].body, old_to_new_mod, true);
    }
    watch_chk_scc_root_slots.clear();
    for scci in 0..watch_chk_sccs.len {
        let scc: WatchChkScc& = watch_chk_sccs[scci];
        var ok = scc.root_slot >= 0 && scc.mem_count > 0;
        if ok {
            for k in 0..(scc.mem_count as i64) {
                let mi = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
                if mi < 0 || mi >= watch_chk_fns.len || watch_chk_fns[mi].body.mod_id < 0 || watch_chk_fns[mi].fn_slot < 0 {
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
        if watch_chk_fns[fi].body.mod_id >= 0 { live_nodes += watch_chk_fns[fi].body.node_count as i64; }
    }
    for si in 0..watch_chk_specs.len {
        if watch_chk_specs[si].body.mod_id >= 0 { live_nodes += watch_chk_specs[si].body.node_count as i64; }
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
            wchk_compact_body(watch_chk_fns[fi].body, n_scopes, n_syms, n_nodes, n_extras, n_calls, n_effs, n_rrs, n_mdeps, n_guses, n_rtys);
        }
        for si in 0..watch_chk_specs.len {
            wchk_compact_body(watch_chk_specs[si].body, n_scopes, n_syms, n_nodes, n_extras, n_calls, n_effs, n_rrs, n_mdeps, n_guses, n_rtys);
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
    wchk_rec.n_stamp.clear(); wchk_rec.n_val.clear(); wchk_rec.n_cur = 0;
    wchk_rec.sc_stamp.clear(); wchk_rec.sc_val.clear(); wchk_rec.sc_cur = 0;
    wchk_rec.sy_stamp.clear(); wchk_rec.sy_val.clear(); wchk_rec.sy_cur = 0;
    wchk_rec.dt_stamp.clear(); wchk_rec.dt_val.clear(); wchk_rec.dt_cur = 0;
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

fn wchk_undo_slots(added: WatchChkFnSlotUndo[>..]&, table: i32[>..]&) {
    var ui = added.len;
    while ui > 0 {
        ui -= 1;
        let u = added[ui];
        if u.slot >= 0 && u.slot < table.len { table[u.slot] = u.prev; }
    }
    added.clear();
}

fn watch_chk_rollback_replay() {
    wchk_undo_slots(watch_chk_added_fn_slots, watch_chk_fn_slots);
    wchk_undo_slots(watch_chk_added_scc_slots, watch_chk_scc_root_slots);
    wchk_undo_slots(watch_chk_added_cg_slots, watch_chk_cg_slots);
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
        // Environment changed or prime build: retain closed primitive-only bodies (immune to outer decl edits) across reset.
        var saved_fns: WatchChkFn[>..] = [];
        var saved_scopes: WatchChkScope[>..] = [];
        var saved_syms: WatchChkSym[>..] = [];
        var saved_nodes: WatchChkNode[>..] = [];
        var saved_dtoks: WatchChkDynTok[>..] = [];
        var saved_strs: u8[>..] = [];
        for fi in 0..watch_chk_fns.len {
            let e = watch_chk_fns[fi];
            if e.closed == 0 || e.fn_slot < 0 || e.fn_slot >= watch_chk_fn_slots.len || watch_chk_fn_slots[e.fn_slot] != (fi as i32) { continue; }
            var ce = e;
            ce.body.scope_first = saved_scopes.len as i32;
            for i in e.body.scope_first..e.body.scope_first + e.body.scope_count { saved_scopes.push(watch_chk_scopes[i]); }
            ce.body.sym_first = saved_syms.len as i32;
            for i in e.body.sym_first..e.body.sym_first + e.body.sym_count { saved_syms.push(watch_chk_syms[i]); }
            ce.body.node_first = saved_nodes.len as i32;
            for i in e.body.node_first..e.body.node_first + e.body.node_count { saved_nodes.push(watch_chk_nodes[i]); }
            ce.body.dtok_first = saved_dtoks.len as i32;
            for i in e.body.dtok_first..e.body.dtok_first + e.body.dtok_count {
                var dt = watch_chk_dtoks[i];
                if dt.str_start >= 0 {
                    let ns = saved_strs.len as i32;
                    saved_strs.append(watch_chk_str_pool[dt.str_start..dt.str_start + dt.str_len]);
                    dt.str_start = ns;
                }
                saved_dtoks.push(dt);
            }
            ce.body.extra_first = 0; ce.body.call_first = 0; ce.body.eff_first = 0; ce.body.rr_first = 0;
            ce.body.mdep_first = 0; ce.body.guse_first = 0; ce.body.req_ty_first = 0;
            saved_fns.push(ce);
        }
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
        if saved_fns.len > 0 {
            watch_chk_scopes.append(saved_scopes);
            watch_chk_syms.append(saved_syms);
            watch_chk_nodes.append(saved_nodes);
            watch_chk_dtoks.append(saved_dtoks);
            watch_chk_str_pool.append(saved_strs);
            for sf in saved_fns {
                let idx = watch_chk_fns.len as i32;
                watch_chk_fns.push(sf);
                if watch_chk_fn_slots.len <= sf.fn_slot { watch_chk_fn_slots.resize(sf.fn_slot + 1, -1); }
                watch_chk_fn_slots[sf.fn_slot] = idx;
            }
            watch_chk_replay_active = true;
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

fn wchk_u64ht_grow(ht_k0: u64[>..]&, ht_k1: u64[>..]&, ht_v: i32[>..]&, init_cap: i64) {
    let ncap = if ht_v.len == 0 { init_cap } else { ht_v.len * 2 };
    var ok0: u64[>..] = []; ok0.append(ht_k0);
    var ok1: u64[>..] = []; ok1.append(ht_k1);
    var ov: i32[>..] = []; ov.append(ht_v);
    ht_k0.clear(); ht_k0.resize(ncap, 0);
    ht_k1.clear(); ht_k1.resize(ncap, 0);
    ht_v.clear(); ht_v.resize(ncap, -1);
    let mask = ncap - 1;
    for i in 0..ov.len {
        if ov[i] < 0 { continue; }
        var sl = (((ok0[i] ^ (ok0[i] >> 29) ^ ok1[i]) as! i64) & mask);
        while ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
        ht_k0[sl] = ok0[i]; ht_k1[sl] = ok1[i]; ht_v[sl] = ov[i];
    }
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
        wchk_u64ht_grow(watch_chk_ty_ht_k0, watch_chk_ty_ht_k1, watch_chk_ty_ht_v, 1024);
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

fn wchk_find_enum_with_flags(p: Program&, t: const Type&, target_flags: i64, match_first: bool) -> i64 {
    var cand = type_find(p, TY_ENUM, t.element, t.count, target_flags, t.declaration);
    while cand >= 0 {
        let bt: const Type& = p.types[cand];
        if bt.kind == TY_ENUM && bt.declaration == t.declaration && bt.flags == target_flags && (!match_first || bt.first == t.first) { return cand; }
        cand = p.type_links[cand].next;
    }
    return -1;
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
        let cand = check_find_type_with_flags(p, t, t.flags & ~TF_CONST);
        if cand >= 0 {
            let base_s = wchk_encode_type(p, cand, depth + 1);
            if base_s >= 0 {
                let k0 = (0x7100000000000001 ^ ((base_s as! u64) * 11400714819323198485)) * 1099511628211;
                let k1 = 0x7100000000000002 ^ ((base_s as! u64) * 14029467366897019727);
                store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec { kind: WCHK_TY_CONST, a: base_s, b: 1 }, watch_chk_empty_i32[..]);
            }
        }
    } else if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 {
        let cand = wchk_find_enum_with_flags(p, t, t.flags & ~F_VARIABLE_MODE, true);
        if cand >= 0 {
            let base_s = wchk_encode_type(p, cand, depth + 1);
            if base_s >= 0 {
                let k0 = (0x8100000000000001 ^ ((base_s as! u64) * 11400714819323198485)) * 1099511628211;
                let k1 = 0x8100000000000002 ^ ((base_s as! u64) * 14029467366897019727);
                store_id = wchk_ty_intern(k0, k1, WatchChkTypeRec { kind: WCHK_TY_VAR_ENUM, a: base_s }, watch_chk_empty_i32[..]);
            }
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
            var found = wchk_find_enum_with_flags(p, bt, vflags, false);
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
        while watch_chk_ty_ready.len <= (stid as i64) { watch_chk_ty_ready.push(0); }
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

inline fn wchk_n_get(id: i64) -> i64 {
    if id < 0 || id >= wchk_rec.n_stamp.len || wchk_rec.n_stamp[id] != wchk_rec.n_cur { return -1; }
    return wchk_rec.n_val[id] as i64;
}
inline fn wchk_sc_get(id: i64) -> i64 {
    if id < 0 || id >= wchk_rec.sc_stamp.len || wchk_rec.sc_stamp[id] != wchk_rec.sc_cur { return -1; }
    return wchk_rec.sc_val[id] as i64;
}
inline fn wchk_sy_get(id: i64) -> i64 {
    if id < 0 || id >= wchk_rec.sy_stamp.len || wchk_rec.sy_stamp[id] != wchk_rec.sy_cur { return -1; }
    return wchk_rec.sy_val[id] as i64;
}

fn wchk_encode_tok(p: Program&, tok: i64) -> bool, i32, i32, i32 {
    if tok < 0 || tok >= p.tokens.len { return true, -1, -1, 0; }
    let t: const Token& = p.tokens[tok];
    let sid = t.source as i64;
    if sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return false, -1, -1, 0; }
    let src: const Source& = p.sources[sid];
    if tok >= src.token_start && tok < src.token_end {
        return true, sid as i32, watch_source_modules[sid], (tok - src.token_start) as i32;
    }
    if tok < wchk_rec.dt_stamp.len && wchk_rec.dt_stamp[tok] == wchk_rec.dt_cur {
        return true, -2, -1, wchk_rec.dt_val[tok];
    }
    if (t.start as i64) < src.text_start || (t.end as i64) < (t.start as i64) || (t.end as i64) > src.text_start + src.text_len {
        return false, -1, -1, 0;
    }
    var str_start: i32 = -1; var str_len: i32 = 0;
    if t.kind == T_STRLIT {
        let ts = t.text_start as i64; let tl = t.text_len as i64;
        if ts < 0 || tl < 0 || ts + tl > p.text.len { return false, -1, -1, 0; }
        str_start = wchk_rec.strs.len as i32; str_len = tl as i32;
        wchk_rec.strs.append(p.text[ts..ts + tl]);
    }
    let idx = wchk_rec.dtoks.len as i32;
    wchk_rec.dtoks.push(WatchChkDynTok {
        integer: t.integer,
        start_rel: ((t.start as i64) - src.text_start) as i32,
        end_rel: ((t.end as i64) - src.text_start) as i32,
        str_start: str_start, str_len: str_len,
        line: t.line, src_id: sid as i32, mod_id: watch_source_modules[sid],
        kind: t.kind, flags: t.flags,
    });
    if wchk_rec.dt_stamp.len <= tok {
        wchk_rec.dt_stamp.resize(p.tokens.len, 0);
        wchk_rec.dt_val.resize(p.tokens.len, -1);
    }
    wchk_rec.dt_stamp[tok] = wchk_rec.dt_cur;
    wchk_rec.dt_val[tok] = idx;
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
        let lit_mix: u64 = if b.literal { 0x9e3779b97f4a7c15 } else { 0 };
        h = (h ^ th ^ (ord * 2654435761) ^ lit_mix) * 1099511628211;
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
    if (t.kind == TY_SLICE && t.declaration < 0 || t.kind == TY_ARRAY && t.element >= 0) &&
       t.pool < 0 && t.index_type < 0 && t.prefix < 0 && t.tail < 0 && t.storage == 0 {
        let ok, a, b = wchk_type_key(p, t.element, depth + 1);
        if !ok { return false, 0, 0; }
        let le: u64 = if t.length_explicit { 1 } else { 0 };
        let tag: u64 = if t.kind == TY_SLICE { 0x4100000000000000 } else { 0x5100000000000000 };
        let h0 = (a ^ (tag | 1) ^ ((t.array_kind as! u64) << 40) ^ ((t.count as! u64) * 2654435761) ^
                  ((t.flags as! u64) * 14029467366897019727) ^ ((t.length_storage as! u64) * 2246822519) ^ (le << 56)) * 1099511628211;
        let h1 = (b ^ (h0 >> 27) ^ (tag | 2)) * 11400714819323198485;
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
        let cand = check_find_type_with_flags(p, t, t.flags & ~TF_CONST);
        if cand >= 0 {
            let ok, a, b = wchk_type_key(p, cand, depth + 1);
            if !ok { return false, 0, 0; }
            return true, (0x7100000000000001 ^ a) * 1099511628211, 0x7100000000000002 ^ b;
        }
    }
    if t.kind == TY_ENUM && (t.flags & F_VARIABLE_MODE) != 0 {
        let cand = wchk_find_enum_with_flags(p, t, t.flags & ~F_VARIABLE_MODE, true);
        if cand >= 0 {
            let ok, a, b = wchk_type_key(p, cand, depth + 1);
            if !ok { return false, 0, 0; }
            return true, (0x8100000000000001 ^ a) * 1099511628211, 0x8100000000000002 ^ b;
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
        wchk_u64ht_grow(watch_chk_spec_ht_k0, watch_chk_spec_ht_k1, watch_chk_spec_ht_v, 1024);
    }
    let mask = watch_chk_spec_ht_v.len - 1;
    var sl = (((k0 ^ (k0 >> 29) ^ k1) as! i64) & mask);
    while watch_chk_spec_ht_v[sl] >= 0 { sl = (sl + 1) & mask; }
    watch_chk_spec_ht_k0[sl] = k0; watch_chk_spec_ht_k1[sl] = k1; watch_chk_spec_ht_v[sl] = val;
}

fn wchk_find_param_ord(p: const Program&, orig: i64, param: i64) -> u8, i32 {
    var at = p.nodes[orig].third as i64; var idx: i32 = 0;
    while at >= 0 { if at == param { return 0, idx; } idx += 1; at = p.nodes[at].next as i64; }
    at = p.nodes[orig].first as i64; idx = 0;
    while at >= 0 { if at == param { return 1, idx; } idx += 1; at = p.nodes[at].next as i64; }
    return 0, -1;
}

var watch_chk_last_recorded_fn: i32 = -1;

fn wchk_prim_code(p: Program&, tid: i64) -> i32 {
    if tid < 0 || tid >= p.types.len { return -1; }
    if tid < TYPE_STRING { return tid as i32; }
    let t: const Type& = p.types[tid];
    if (t.flags & TF_CONST) == 0 || (t.flags & ~(TF_CONST | TF_UNSIGNED)) != 0 || t.index_type >= 0 || t.storage != 0 || t.pool >= 0 { return -1; }
    if t.kind == TY_BOOL { return (TYPE_BOOL + 16) as i32; }
    if t.kind == TY_FLOAT { return ((if t.count == 32 { TYPE_F32 } else { TYPE_F64 }) + 16) as i32; }
    if t.kind == TY_INT {
        let base: i64 = if (t.flags & TF_UNSIGNED) != 0 {
            if t.count == 8 { TYPE_U8 } else if t.count == 16 { TYPE_U16 } else if t.count == 32 { TYPE_U32 } else { TYPE_U64 }
        } else {
            if t.count == 8 { TYPE_I8 } else if t.count == 16 { TYPE_I16 } else if t.count == 32 { TYPE_I32 } else { TYPE_I64 }
        };
        return (base + 16) as i32;
    }
    return -1;
}
fn wchk_prim_decode(p: Program&, code: i32) -> i64 {
    if code < 0 { return -1; }
    if code < 16 { return code as i64; }
    return check_type_const(p, (code - 16) as i64, true);
}
fn wchk_closed_sig_hash(p: Program&, fn_node: i64) -> u64 {
    let fn_n: const Node& = p.nodes[fn_node];
    if fn_n.type_id < 0 || fn_n.type_id >= p.types.len { return 0; }
    let res: i32 = if fn_n.left < 0 { 99 } else { wchk_prim_code(p, p.types[fn_n.type_id].element) };
    if res < 0 { return 0; }
    var h: u64 = 0xc105ed0000000001 ^ (((fn_n.flags & ~(F_CHECKED | F_REACHABLE | F_HAS_EXTRA | F_DIVERGES | F_RETURNS | F_RETURN_MOVE | F_DEFERRED)) as! u64) * 11400714819323198485) ^ ((res as! u64) * 2654435761);
    var pm = fn_n.first as i64;
    while pm >= 0 {
        let pn: const Node& = p.nodes[pm];
        let pt = wchk_prim_code(p, pn.type_id as i64);
        if pn.right >= 0 || pt < 0 || pn.symbol < 0 { return 0; }
        let sfl = p.symbols[pn.symbol].flags;
        h = (h ^ ((pt as! u64) + 1) ^ (((pn.flags & ~F_HAS_EXTRA) as! u64) << 16) ^ ((sfl as! u64) * 14029467366897019727)) * 1099511628211;
        pm = pn.next as i64;
    }
    if h == 0 { h = 1; }
    return h;
}

fn wchk_encode_spec_call(p: Program&, c: Checker&, csym: i64, tok: i64) -> i32 {
    if csym < 0 || csym >= watch_chk_spec_by_sym.len || watch_chk_spec_by_sym[csym] < 0 { return -1; }
    let spec: const CheckSpecialization& = c.specializations[watch_chk_spec_by_sym[csym] as i64];
    let orig = spec.original;
    if orig < 0 || orig >= p.nodes.len || p.nodes[orig].kind != N_FUNCTION { return -1; }
    let orig_sym = p.nodes[orig].symbol as i64;
    if orig_sym < 0 || orig_sym >= watch_chk_decls { return -1; }
    let cnode = p.symbols[csym].node;
    let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, cnode);
    let s_ret = wchk_encode_type(p, sret);
    if !sok || s_ret == -2 { return -1; }
    let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, tok);
    if !tok_ok { return -1; }
    let b_first = wchk_rec.binds.len as i32;
    for bi in 0..spec.binding_count {
        let b: const TypeBinding& = c.bindings[spec.binding_start + bi];
        let s_bv = wchk_encode_type(p, b.value);
        if s_bv == -2 { wchk_rec.binds.resize(b_first as i64); return -1; }
        let pk, pord = wchk_find_param_ord(p, orig, b.parameter);
        if pord < 0 { wchk_rec.binds.resize(b_first as i64); return -1; }
        wchk_rec.binds.push(WatchChkBind { param_kind: pk, literal: if b.literal { 1 } else { 0 }, param_ord: pord, val_tid: s_bv });
    }
    wchk_add_mdep(wchk_rec.mdeps, tsrc, tmod);
    var sslot: i32 = -1;
    for ss, si in wchk_rec.spec_syms { if ss == (csym as i32) { sslot = si as i32; break; } }
    if sslot < 0 { sslot = wchk_rec.spec_syms.len as i32; wchk_rec.spec_syms.push(csym as i32); }
    let sp_ent: i32 = if cnode >= 0 && cnode < watch_fn_replay_key.len && watch_fn_replay_key[cnode] >= 1000000 {
        watch_fn_replay_key[cnode] - 1000000
    } else { -1 };
    wchk_rec.calls.push(WatchChkCall {
        is_spec: 1, spec_slot: sslot, sym: orig_sym as i32, spec_entry: sp_ent,
        bind_first: b_first, bind_count: spec.binding_count as i32,
        tok_src: tsrc, tok_off: toff,
        exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
    });
    return sslot;
}

// Returns (status, enc): status 0 = ok, 1 = skip, -1 = fail.
fn wchk_encode_root_enc(p: const Program&, fn_node: i64, param_syms: const i32[:], root: i64, allow_neg: bool) -> i64, i32 {
    if root < 0 {
        if allow_neg { return 0, (-1000000 + root) as i32; }
        return -1, -1;
    }
    let rs: const Symbol& = p.symbols[root];
    if rs.owner == fn_node && (rs.flags & S_PARAMETER) != 0 {
        for ps, pi in param_syms { if ps == (root as i32) { return 0, (-2 - pi) as i32; } }
        return -1, -1;
    }
    if (rs.flags & S_GLOBAL) != 0 && root < watch_chk_decls { return 0, root as i32; }
    if (rs.flags & (S_GLOBAL | S_PARAMETER)) == 0 && rs.owner >= 0 { return 1, -1; }
    return -1, -1;
}

fn watch_chk_record_fn(p: Program&, c: Checker&, fn_node: i64, frame: const WatchChkRecFrame&, scc_member: bool = false) {
    watch_chk_last_recorded_fn = -1;
    if !watch_chk_rec_active || c.linear_used || c.in_unreached || c.parameter_default_contexts.len != 0 || c.default_body { return; }
    if frame.hit_backedge { return; }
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
    if own_warns != 0 || own_gvw != 0 || own_srcs != 0 || (tot_se - frame.child_se) != 0 { return; }
    let fn_n: const Node& = p.nodes[fn_node];
    let n_sym = fn_n.symbol as i64;
    if fn_n.kind != N_FUNCTION || n_sym < 0 || node_named_results(p, fn_node) >= 0 { return; }
    if (fn_n.flags & (F_GENERIC | F_EXTERN | F_DEFAULT | F_PROPERTY | F_NONLOCAL | F_THREAD | F_LOCATED | F_CAPTURE)) != 0 { return; }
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
    wchk_rec.spec_binds.clear(); wchk_rec.spec_params.clear(); wchk_rec.tparam_syms.clear();
    var wrap_sc: i64 = -1;
    var old_slot_val: i32 = -1;
    if !is_spec_fn {
        if n_sym >= watch_chk_decls || p.symbols[n_sym].owner >= 0 { return; }
        fn_slot = watch_syntax_slot(p, fn_node);
        if fn_slot < 0 { return; }
        if !scc_member && fn_slot < watch_chk_fn_slots.len && watch_chk_fn_slots[fn_slot] >= 0 {
            old_slot_val = watch_chk_fn_slots[fn_slot];
            if (!watch_chk_was_replaying && watch_chk_fns[old_slot_val].closed == 0) || (watch_chk_was_replaying && (old_slot_val as i64) >= watch_chk_mark_fns) { return; }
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
            if b.literal { return; }
            let s_bval = wchk_encode_type(p, b.value);
            if s_bval == -2 { return; }
            let tk_ok, ta, tb = wchk_type_key(p, b.value);
            if !tk_ok { return; }
            let pk, pord = wchk_find_param_ord(p, spec_orig, b.parameter);
            if pord < 0 { return; }
            wchk_rec.spec_binds.push(WatchChkBind { param_kind: pk, literal: 0, param_ord: pord, val_tid: s_bval });
            var tp_sym: i32 = -1;
            if wrap_sc >= 0 && p.nodes[b.parameter].token >= 0 {
                tp_sym = check_lookup_scope(p, c, p.nodes[b.parameter].token, wrap_sc, S_TYPE) as i32;
            }
            wchk_rec.tparam_syms.push(tp_sym);
            spec_k0 = (spec_k0 ^ ta ^ (((pk as u64) << 32) | ((pord as! u64) & 0xffffffff))) * 1099511628211;
            spec_k1 = (spec_k1 ^ tb ^ (spec_k0 >> 29)) * 11400714819323198485;
        }
        var pm_c = fn_n.first as i64; var pm_o = p.nodes[spec_orig].first as i64;
        while pm_c >= 0 && pm_o >= 0 {
            if p.nodes[pm_o].right >= 0 { return; }
            let pn: const Node& = p.nodes[pm_c];
            let ps = pn.symbol as i64;
            let s_pt = wchk_encode_type(p, pn.type_id as i64);
            if ps < 0 || ps >= p.symbols.len || s_pt < 0 { return; }
            wchk_rec.spec_params.push(WatchChkParam {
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
    if s_result_tid < 0 { return; }
    wchk_rec.req_tys.clear();
    wchk_note_req_ty(p, wchk_rec.req_tys, result_tid, s_result_tid, false);
    if is_spec_fn {
        var pm_r = fn_n.first as i64;
        for sp_p in wchk_rec.spec_params {
            if pm_r >= 0 { wchk_note_req_ty(p, wchk_rec.req_tys, p.nodes[pm_r].type_id as i64, sp_p.type_id, false); pm_r = p.nodes[pm_r].next as i64; }
        }
    }
    let fn_scope = fn_n.scope as i64;
    let fn_depth = c.scopes[fn_scope].depth;

    // 1. Walk checked body to collect all body nodes (original in mod_base..mod_end + synthetic),
    //    local scopes, and local symbols.
    if wchk_rec.n_cur >= 2000000000 { wchk_rec.n_stamp.clear(); wchk_rec.n_val.clear(); wchk_rec.n_cur = 0; }
    if wchk_rec.n_stamp.len < p.nodes.len { wchk_rec.n_stamp.resize(p.nodes.len, 0); wchk_rec.n_val.resize(p.nodes.len, -1); }
    wchk_rec.n_cur += 1;
    let nst = wchk_rec.n_cur;
    wchk_rec.body_nodes.clear(); wchk_rec.body_mem.clear();
    wchk_rec.synth_nodes.clear(); wchk_rec.synth_mem.clear();
    wchk_rec.work.clear(); wchk_rec.work_mem.clear();
    wchk_rec.work.push(body_node as i32); wchk_rec.work_mem.push(0);
    while wchk_rec.work.len > 0 {
        let id = wchk_rec.work.pop() as i64;
        let is_mem_hint = wchk_rec.work_mem.pop();
        if id < 0 { continue; }
        if wchk_rec.n_stamp[id] == nst { continue; }
        let nd: const Node& = p.nodes[id];
        let kind = nd.kind as i64;
        if kind == N_FUNCTION || kind == N_FUNCTION_VALUE || kind == N_STRUCT || kind == N_ENUM ||
           kind == N_ALIAS || kind == N_IMPORT || kind == N_NAMESPACE || kind == N_EXTERN || kind == N_DEFER {
            return;
        }
        let is_mem: u8 = if is_mem_hint != 0 || kind == N_MEMBER || kind == N_FIELD || kind == N_RECORD || kind == N_SELF { 1 } else { 0 };
        var ref_code: i32 = 0;
        if id >= mod_base && id < mod_end {
            ref_code = (id - mod_base) as i32;
            wchk_rec.body_nodes.push(id as i32);
            wchk_rec.body_mem.push(is_mem);
        } else {
            // Must be a synthetic node allocated during checking, not another module's parsed node.
            if watch_syntax_slot(p, id) >= 0 { return; }
            ref_code = (-2 - wchk_rec.synth_nodes.len) as i32;
            wchk_rec.synth_nodes.push(id as i32);
            wchk_rec.synth_mem.push(is_mem);
        }
        wchk_rec.n_stamp[id] = nst; wchk_rec.n_val[id] = ref_code;
        var ch = nd.first as i64;
        while ch >= 0 {
            var c_mem: u8 = 0;
            if kind == N_RECORD { c_mem = 1; }
            else if kind == N_PATTERN && p.nodes[ch].type_id >= 0 && (p.nodes[ch].type_id as i64) < p.types.len &&
                    p.types[p.nodes[ch].type_id].kind == TY_ENUM { c_mem = 1; }
            wchk_rec.work.push(ch as i32); wchk_rec.work_mem.push(c_mem);
            ch = p.nodes[ch].next as i64;
        }
        if nd.left >= 0 { wchk_rec.work.push(nd.left); wchk_rec.work_mem.push(0); }
        if kind == N_VARIABLE && nd.first >= 0 && nd.right >= 0 {
            var init = nd.right as i64;
            while init >= 0 { wchk_rec.work.push(init as i32); wchk_rec.work_mem.push(0); init = p.nodes[init].next as i64; }
        } else if nd.right >= 0 { wchk_rec.work.push(nd.right); wchk_rec.work_mem.push(0); }
        if nd.third >= 0 {
            if kind == N_CALL && (nd.flags & F_DISPATCH) != 0 {
                var arm = nd.third as i64;
                while arm >= 0 { wchk_rec.work.push(arm as i32); wchk_rec.work_mem.push(0); arm = p.nodes[arm].next as i64; }
            } else { wchk_rec.work.push(nd.third); wchk_rec.work_mem.push(0); }
        }
        if kind == N_CALL && nd.symbol >= 0 && (nd.symbol as i64) < p.symbols.len && (p.symbols[nd.symbol].flags & S_BUILTIN) != 0 {
            let b = p.symbols[nd.symbol].index;
            if (b == 33 || b == 34) && nd.aux >= 0 { wchk_rec.work.push(nd.aux); wchk_rec.work_mem.push(0); }
        }
    }

    // 2. Collect local scopes & local symbols owned by fn_node.
    if wchk_rec.sc_cur >= 2000000000 { wchk_rec.sc_stamp.clear(); wchk_rec.sc_val.clear(); wchk_rec.sc_cur = 0; }
    if wchk_rec.sc_stamp.len < c.scopes.len { wchk_rec.sc_stamp.resize(c.scopes.len, 0); wchk_rec.sc_val.resize(c.scopes.len, -1); }
    wchk_rec.sc_cur += 1;
    let scst = wchk_rec.sc_cur;
    if wchk_rec.sy_cur >= 2000000000 { wchk_rec.sy_stamp.clear(); wchk_rec.sy_val.clear(); wchk_rec.sy_cur = 0; }
    if wchk_rec.sy_stamp.len < p.symbols.len { wchk_rec.sy_stamp.resize(p.symbols.len, 0); wchk_rec.sy_val.resize(p.symbols.len, -1); }
    wchk_rec.sy_cur += 1;
    let syst = wchk_rec.sy_cur;
    wchk_rec.local_scs.clear(); wchk_rec.local_syms.clear(); wchk_rec.param_syms.clear();
    var pm = fn_n.first as i64;
    while pm >= 0 {
        wchk_rec.param_syms.push(p.nodes[pm].symbol);
        pm = p.nodes[pm].next as i64;
    }

    // Gather scopes and symbols from both original and synthetic body nodes.
    let all_cnt = wchk_rec.body_nodes.len + wchk_rec.synth_nodes.len;
    for ni in 0..all_cnt {
        let id = if ni < wchk_rec.body_nodes.len { wchk_rec.body_nodes[ni] as i64 } else { wchk_rec.synth_nodes[ni - wchk_rec.body_nodes.len] as i64 };
        let nd: const Node& = p.nodes[id];
        let is_orig = ni < wchk_rec.body_nodes.len;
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
                wchk_rec.sc_chain.clear();
                var sc = nd.scope as i64;
                while sc >= 0 && sc != fn_scope && sc >= watch_chk_decl_scopes {
                    if sc >= c.scopes.len || c.scopes[sc].function_node != fn_node { return; }
                    if wchk_rec.sc_stamp[sc] == scst { break; }
                    wchk_rec.sc_chain.push(sc as i32);
                    sc = c.scopes[sc].parent;
                }
                var ci = wchk_rec.sc_chain.len;
                while ci > 0 {
                    ci -= 1;
                    let s_id = wchk_rec.sc_chain[ci] as i64;
                    wchk_rec.sc_stamp[s_id] = scst; wchk_rec.sc_val[s_id] = wchk_rec.local_scs.len as i32;
                    wchk_rec.local_scs.push(s_id as i32);
                }
            }
        }
        let s_id = nd.symbol as i64;
        let is_mem_node = if is_orig { wchk_rec.body_mem[ni] } else { wchk_rec.synth_mem[ni - wchk_rec.body_nodes.len] };
        if is_mem_node == 0 && s_id >= watch_chk_decls && s_id < p.symbols.len && nd.kind != N_BREAK && nd.kind != N_CONTINUE {
            let sym: const Symbol& = p.symbols[s_id];
            if sym.owner == fn_node && (sym.flags & (S_PARAMETER | S_FUNCTION | S_TYPE | S_GLOBAL)) == 0 {
                if wchk_rec.sy_stamp[s_id] != syst {
                    wchk_rec.sy_stamp[s_id] = syst; wchk_rec.sy_val[s_id] = 0;
                    wchk_rec.local_syms.push(s_id as i32);
                }
            }
        }
    }
    // Sort wchk_rec.local_syms in ascending symbol ID so declaration order matches original build!
    if wchk_rec.local_syms.len > 1 { wchk_rec.local_syms[..].sort(); }
    for lsym, li in wchk_rec.local_syms {
        wchk_rec.sy_val[lsym] = li as i32;
        let ssc = p.symbols[lsym].scope;
        if ssc >= 0 && ssc != fn_scope && ssc >= watch_chk_decl_scopes && wchk_sc_get(ssc) < 0 {
            return;
        }
    }

    // 3. Process recorded callee calls (direct + specialization) and map distinct spec symbols.
    if wchk_rec.dt_cur >= 2000000000 { wchk_rec.dt_stamp.clear(); wchk_rec.dt_val.clear(); wchk_rec.dt_cur = 0; }
    wchk_rec.dt_cur += 1;
    wchk_rec.dtoks.clear(); wchk_rec.strs.clear(); wchk_rec.mdeps.clear();
    wchk_rec.seen_csyms.clear(); wchk_rec.spec_syms.clear(); wchk_rec.calls.clear(); wchk_rec.binds.clear();
    let call_end = watch_chk_rec_calls.len;
    wchk_rec.call_prefix.clear(); wchk_rec.call_prefix.push(0);
    for ci in frame.call_start..call_end {
        let rc = watch_chk_rec_calls[ci];
        let csym = rc.sym as i64;
        if csym < 0 || csym >= p.symbols.len { return; }
        var dup = false;
        for sc in wchk_rec.seen_csyms { if sc == rc.sym { dup = true; break; } }
        if dup { wchk_rec.call_prefix.push(wchk_rec.calls.len as i32); continue; }
        wchk_rec.seen_csyms.push(rc.sym);
        let cnode = p.symbols[csym].node;
        if scc_member && csym < watch_chk_decls {
            var active_scc = false;
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { active_scc = true; break; } }
            if active_scc {
                wchk_rec.calls.push(WatchChkCall { is_spec: WCHK_CALL_SCC_INTERNAL, spec_slot: -1, sym: csym as i32 });
                wchk_rec.call_prefix.push(wchk_rec.calls.len as i32);
                continue;
            }
        }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, cnode);
        let s_ret = wchk_encode_type(p, sret);
        if !sok || s_ret == -2 { return; }
        if csym < watch_chk_decls {
            wchk_rec.calls.push(WatchChkCall {
                is_spec: 0, spec_slot: -1, sym: csym as i32,
                exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
            });
        } else if csym < watch_chk_op_by_sym.len && watch_chk_op_by_sym[csym] >= 0 {
            let oprec = watch_chk_op_recs[watch_chk_op_by_sym[csym]];
            let s_lf = wchk_encode_type(p, oprec.left_tid as i64);
            let s_rf = if oprec.right_tid >= 0 { wchk_encode_type(p, oprec.right_tid as i64) } else { -1 };
            let s_rt = wchk_encode_type(p, oprec.res_tid as i64);
            if s_lf < 0 || (oprec.right_tid >= 0 && s_rf < 0) || s_rt < 0 { return; }
            let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, rc.tok as i64);
            if !tok_ok { return; }
            wchk_add_mdep(wchk_rec.mdeps, tsrc, tmod);
            var sslot: i32 = -1;
            for ss, si in wchk_rec.spec_syms { if ss == (csym as i32) { sslot = si as i32; break; } }
            if sslot < 0 { sslot = wchk_rec.spec_syms.len as i32; wchk_rec.spec_syms.push(csym as i32); }
            wchk_rec.calls.push(WatchChkCall {
                is_spec: 2, spec_slot: sslot, sym: oprec.op,
                bind_first: s_lf, bind_count: s_rf, op_res_tid: s_rt,
                tok_src: tsrc, tok_off: toff,
                exp_flags: sfl, exp_ret_tid: s_ret, exp_eff_h: seh, exp_rr_h: srh,
            });
        } else {
            if wchk_encode_spec_call(p, c, csym, rc.tok as i64) < 0 { return; }
        }
        wchk_rec.call_prefix.push(wchk_rec.calls.len as i32);
    }

    // 3b. Encode global named-constant literal/nonnegative/writable touches interleaved with calls.
    wchk_rec.guses.clear();
    for gi in frame.guse_start..watch_chk_rec_guses.len {
        let gu = watch_chk_rec_guses[gi];
        let gbucket: u8 = if gu.kind == 3 { 2 } else if gu.kind == 2 { 1 } else { 0 };
        var gdup = false;
        for prev in wchk_rec.guses {
            let pbucket: u8 = if prev.kind == 3 { 2 } else if prev.kind == 2 { 1 } else { 0 };
            if prev.sym == gu.sym && pbucket == gbucket { gdup = true; break; }
        }
        if gdup { continue; }
        let cidx = (gu.call_at as i64) - frame.call_start;
        if cidx < 0 || cidx >= wchk_rec.call_prefix.len { return; }
        let gok, gsrc, gmod, goff = wchk_encode_tok(p, gu.tok as i64);
        if !gok { return; }
        wchk_add_mdep(wchk_rec.mdeps, gsrc, gmod);
        wchk_rec.guses.push(WatchChkGlobUse {
            sym: gu.sym, kind: gu.kind, after_call: wchk_rec.call_prefix[cidx],
            tok_src: gsrc, tok_off: goff,
        });
    }

    // 4. Encode local scopes.
    wchk_rec.scopes.clear();
    for sc32 in wchk_rec.local_scs {
        let sc = sc32 as i64;
        let par = c.scopes[sc].parent;
        var par_enc: i32 = -1;
        if par == fn_scope { par_enc = -1; }
        else {
            let pi = wchk_sc_get(par);
            if pi < 0 { return; }
            par_enc = pi as i32;
        }
        wchk_rec.scopes.push(WatchChkScope { parent: par_enc, rel_depth: (c.scopes[sc].depth - fn_depth) as i32 });
    }

    // 5. Encode local symbols.
    wchk_rec.syms.clear();
    for lsym32 in wchk_rec.local_syms {
        let lsym = lsym32 as i64;
        let s: const Symbol& = p.symbols[lsym];
        let s_stid = wchk_encode_type(p, s.type_id);
        if s_stid == -2 { return; }
        wchk_note_req_ty(p, wchk_rec.req_tys, s.type_id, s_stid, false);
        let tok_ok, tsrc, tmod, toff = wchk_encode_tok(p, s.name_token);
        if !tok_ok { return; }
        wchk_add_mdep(wchk_rec.mdeps, tsrc, tmod);
        var nref: i32 = -1;
        if s.node >= 0 {
            let nr = wchk_n_get(s.node);
            if nr == -1 { return; }
            nref = nr as i32;
        }
        var sc_enc: i32 = -2;
        if s.scope == fn_scope { sc_enc = -2; }
        else if s.scope >= 0 && s.scope < watch_chk_decl_scopes { sc_enc = s.scope as i32; }
        else {
            let si = wchk_sc_get(s.scope);
            if si < 0 { return; }
            sc_enc = (-3 - si) as i32;
        }
        wchk_rec.syms.push(WatchChkSym {
            flags: s.flags, offset: s.offset,
            type_id: s_stid, index: s.index as i32, slot: s.slot as i32, scope: sc_enc,
            node_ref: nref, tok_src: tsrc, tok_off: toff,
        });
    }

    // Pre-encode all body node types so any post-decl nominal instance members are registered
    // in watch_chk_decl_mem_tid before we encode N_MEMBER/N_FIELD/N_RECORD symbols.
    wchk_rec.node_stids.clear();
    for ni in 0..all_cnt {
        let id = if ni < wchk_rec.body_nodes.len { wchk_rec.body_nodes[ni] as i64 } else { wchk_rec.synth_nodes[ni - wchk_rec.body_nodes.len] as i64 };
        let nd: const Node& = p.nodes[id];
        let s_nt = wchk_encode_type(p, nd.type_id as i64);
        if s_nt == -2 { return; }
        wchk_note_req_ty(p, wchk_rec.req_tys, nd.type_id as i64, s_nt, false);
        wchk_rec.node_stids.push(s_nt);
        if nd.aux >= 0 && (nd.kind == N_UNARY || nd.kind == N_BINARY || nd.kind == N_MATCH || nd.kind == N_SELF) {
            let s_at = wchk_encode_type(p, nd.aux as i64);
            if s_at < 0 { return; }
            wchk_note_req_ty(p, wchk_rec.req_tys, nd.aux as i64, s_at, false);
        }
    }

    // 6. Encode all body nodes (original mutated + synthetic) and their NodeExtras.
    wchk_rec.nodes.clear(); wchk_rec.extras.clear();
    for ni in 0..all_cnt {
        let is_synth = ni >= wchk_rec.body_nodes.len;
        let id = if !is_synth { wchk_rec.body_nodes[ni] as i64 } else { wchk_rec.synth_nodes[ni - wchk_rec.body_nodes.len] as i64 };
        let tref = if !is_synth { (id - mod_base) as i32 } else { (-2 - (ni - wchk_rec.body_nodes.len)) as i32 };
        let nd: const Node& = p.nodes[id];
        let kind = nd.kind as i64;
        let nd_stid = wchk_rec.node_stids[ni];
        var has_tok: u8 = 0; var tsrc: i32 = -1; var tmod: i32 = -1; var toff: i32 = 0;
        var need_tok = false;
        if is_synth {
            if nd.symbol >= 0 && (nd.symbol as i64) < watch_chk_op_by_sym.len && watch_chk_op_by_sym[nd.symbol] >= 0 &&
               nd.token == p.nodes[p.symbols[nd.symbol].node].token {
                has_tok = 2;
            } else { need_tok = true; }
        } else {
            let cur_expected_tok = p.sources[sid].token_start + (watch_nodes[wm.nodes + (id - mod_base)].token - wm.old_token);
            if watch_nodes[wm.nodes + (id - mod_base)].token < 0 || nd.token != (cur_expected_tok as i32) { need_tok = true; }
        }
        if need_tok {
            let tok_ok, s0, m0, o0 = wchk_encode_tok(p, nd.token as i64);
            if !tok_ok { return; }
            wchk_add_mdep(wchk_rec.mdeps, s0, m0);
            has_tok = 1; tsrc = s0; tmod = m0; toff = o0;
        }
        // Encode child pointers (every non-negative child must be in visited_k).
        var c_first: i32 = -1; var c_last: i32 = -1; var c_next: i32 = -1;
        var c_left: i32 = -1; var c_right: i32 = -1; var c_third: i32 = -1;
        if nd.first >= 0 { let r = wchk_n_get(nd.first as i64); if r == -1 { return; } c_first = r as i32; }
        if nd.last >= 0 { let r = wchk_n_get(nd.last as i64); if r == -1 { return; } c_last = r as i32; }
        if nd.next >= 0 {
            let r = wchk_n_get(nd.next as i64);
            if r == -1 { return; }
            c_next = r as i32;
        }
        if nd.left >= 0 { let r = wchk_n_get(nd.left as i64); if r == -1 { return; } c_left = r as i32; }
        if nd.right >= 0 { let r = wchk_n_get(nd.right as i64); if r == -1 { return; } c_right = r as i32; }
        if nd.third >= 0 { let r = wchk_n_get(nd.third as i64); if r == -1 { return; } c_third = r as i32; }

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
                let si = wchk_sc_get(nd.scope as i64);
                if si < 0 { return; }
                sc_enc = (-3 - si) as i32;
            }
        }

        // Encode symbol.
        let is_mem_node = if !is_synth { wchk_rec.body_mem[ni] } else { wchk_rec.synth_mem[ni - wchk_rec.body_nodes.len] };
        var sk: u8 = WCHK_SYM_NONE; var sv: i32 = -1; var sv2: i32 = -1;
        if nd.symbol >= 0 {
            let sym_id = nd.symbol as i64;
            if kind == N_BREAK || kind == N_CONTINUE {
                let r = wchk_n_get(sym_id);
                if r == -1 { return; }
                sk = WCHK_SYM_BODY_NODE; sv = r as i32;
            } else if is_mem_node != 0 {
                if kind == N_RECORD && nd.type_id >= 0 && (nd.type_id as i64) < p.types.len &&
                   sym_id == p.types[nd.type_id].declaration && nd_stid >= 0 {
                    sk = WCHK_SYM_TY_DECL; sv = nd_stid;
                    wchk_note_req_ty(p, wchk_rec.req_tys, nd.type_id as i64, nd_stid, true);
                } else {
                    let mtid, mord = wchk_dmem_get(p, sym_id);
                    if mtid >= 0 {
                        sk = WCHK_SYM_DECL_MEMBER; sv = mtid; sv2 = mord;
                        let m_cur: i64 = if (mtid as i64) < watch_chk_type_map.len && watch_chk_type_map[mtid] >= 0 { watch_chk_type_map[mtid] as i64 } else { mtid as i64 };
                        wchk_note_req_ty(p, wchk_rec.req_tys, m_cur, mtid, true);
                    } else { return; }
                }
            } else if sym_id < p.symbols.len && (p.symbols[sym_id].flags & S_BUILTIN) != 0 {
                sk = WCHK_SYM_BUILTIN; sv = p.symbols[sym_id].index as i32;
            } else if sym_id == n_sym {
                sk = WCHK_SYM_SELF_FN;
            } else if sym_id < watch_chk_decls {
                sk = WCHK_SYM_TOP; sv = sym_id as i32;
            } else if sym_id < p.symbols.len {
                let s: const Symbol& = p.symbols[sym_id];
                if is_spec_fn && wrap_sc >= 0 && s.scope == wrap_sc && (s.flags & S_TYPE) != 0 {
                    var tp_idx: i32 = -1;
                    for tps, ti in wchk_rec.tparam_syms { if tps == nd.symbol { tp_idx = ti as i32; break; } }
                    if tp_idx < 0 { return; }
                    sk = WCHK_SYM_TPARAM; sv = tp_idx;
                } else if s.owner == fn_node && (s.flags & S_PARAMETER) != 0 {
                    var p_idx: i32 = -1;
                    for ps, pi in wchk_rec.param_syms { if ps == nd.symbol { p_idx = pi as i32; break; } }
                    if p_idx < 0 { return; }
                    sk = WCHK_SYM_PARAM; sv = p_idx;
                } else if s.owner == fn_node {
                    let li = wchk_sy_get(sym_id);
                    if li < 0 { return; }
                    sk = WCHK_SYM_LOCAL; sv = li as i32;
                } else if (s.flags & S_FUNCTION) != 0 {
                    var ss_idx: i32 = -1;
                    for ss, si in wchk_rec.spec_syms { if ss == nd.symbol { ss_idx = si as i32; break; } }
                    if ss_idx < 0 {
                        ss_idx = wchk_encode_spec_call(p, c, sym_id, nd.token as i64);
                    }
                    if ss_idx < 0 { return; }
                    sk = WCHK_SYM_SPEC; sv = ss_idx;
                } else { return; }
            } else { return; }
        }

        // Encode qualified name/type_name integer token if needed (only actual T_IDENT namespace tokens, never default 0).
        var int_is_tok: u8 = 0; var isrc: i32 = -1; var ioff: i32 = 0;
        if (kind == N_NAME || kind == N_TYPE_NAME) && nd.aux >= 0 && nd.integer > 0 && nd.integer < p.tokens.len &&
           p.tokens[nd.integer].kind == T_IDENT {
            let iok, s1, m1, o1 = wchk_encode_tok(p, nd.integer);
            if !iok { return; }
            wchk_add_mdep(wchk_rec.mdeps, s1, m1);
            int_is_tok = 1; isrc = s1; ioff = o1;
        }

        // Encode aux.
        var ak: u8 = WCHK_AUX_RAW; var av: i32 = nd.aux;
        if nd.aux >= 0 {
            if kind == N_UNARY || kind == N_BINARY || kind == N_MATCH || kind == N_SELF {
                let s_aux = wchk_encode_type(p, nd.aux as i64);
                if s_aux < 0 { return; }
                ak = WCHK_AUX_TYPE; av = s_aux;
            } else if kind == N_FLOAT {
                let aok, asrc, _, aoff = wchk_encode_tok(p, nd.aux as i64);
                if !aok { return; }
                if asrc == (sid as i32) { ak = WCHK_AUX_BASE_TOK; av = aoff; }
                else if asrc == -2 { ak = WCHK_AUX_DYN_TOK; av = aoff; }
                else { return; }
            } else if kind == N_CALL && nd.symbol >= 0 && (nd.symbol as i64) < p.symbols.len && (p.symbols[nd.symbol].flags & S_BUILTIN) != 0 {
                let b = p.symbols[nd.symbol].index;
                if b == 33 || b == 34 {
                    let r = wchk_n_get(nd.aux as i64);
                    if r == -1 { return; }
                    ak = WCHK_AUX_BODY_NODE; av = r as i32;
                }
            }
        }

        // Encode NodeExtra if present.
        if (nd.flags & F_HAS_EXTRA) != 0 {
            let ex: const NodeExtra& = node_extra_get(p, id);
            if ex.captures >= 0 || ex.named_results >= 0 || ex.expansion_binding >= 0 { return; }
            let s_ctid = wchk_encode_type(p, ex.coerced_type as i64);
            if s_ctid == -2 { return; }
            wchk_note_req_ty(p, wchk_rec.req_tys, ex.coerced_type as i64, s_ctid, false);
            var okind: u8 = 0; var oa: i32 = -1; var ob: i32 = -1; var omod: i32 = -1;
            if ex.origin >= 0 {
                let br = wchk_n_get(ex.origin as i64);
                if br != -1 {
                    okind = 1; oa = br as i32;
                } else if ex.origin < p.nodes.len && p.nodes[ex.origin].token >= 0 {
                    let osid = p.tokens[p.nodes[ex.origin].token].source as i64;
                    if osid >= 0 && osid < watch_source_modules.len && watch_source_modules[osid] >= 0 {
                        let owm: const WatchModule& = watch_modules[watch_source_modules[osid]];
                        let ooff = (ex.origin as i64) - (p.sources[osid].root - owm.root);
                        if ooff >= 0 && ooff < owm.node_count {
                            okind = 2; oa = osid as i32; ob = ooff as i32; omod = watch_source_modules[osid];
                            wchk_add_mdep(wchk_rec.mdeps, oa, omod);
                        } else { return; }
                    } else { return; }
                } else { return; }
            }
            wchk_rec.extras.push(WatchChkExtra {
                target_ref: tref, coerced_tid: s_ctid,
                origin_kind: okind, origin_a: oa, origin_b: ob, origin_mod: omod,
                wide_aux: ex.wide_aux,
            });
        }

        wchk_rec.nodes.push(WatchChkNode {
            target_ref: tref,
            integer: nd.integer, flags: nd.flags & ~F_HAS_EXTRA,
            kind: nd.kind, has_tok: has_tok, sym_kind: sk, aux_kind: ak, int_is_tok: int_is_tok,
            tok_src: tsrc, tok_off: toff,
            int_src: isrc, int_off: ioff,
            first: c_first, last: c_last, next: c_next,
            left: c_left, right: c_right, third: c_third,
            type_id: nd_stid, sym_val: sv, sym_val2: sv2,
            scope: sc_enc, aux: av,
        });
    }
    for dt in wchk_rec.dtoks { wchk_add_mdep(wchk_rec.mdeps, dt.src_id, dt.mod_id); }

    // 7. Encode fn_node's own effects and return_roots.
    wchk_rec.effs.clear();
    if fn_node < c.effect_lists.len {
        var at = c.effect_lists[fn_node].first;
        while at >= 0 {
            let ef: const CheckEffect& = c.effects[at]; at = ef.next;
            let st, renc = wchk_encode_root_enc(p, fn_node, wchk_rec.param_syms[..], ef.root, false);
            if st < 0 { return; }
            if st == 0 { wchk_rec.effs.push(WatchChkEff { root_enc: renc, kind: ef.kind as i32 }); }
        }
    }
    wchk_rec.rrs.clear();
    if fn_node < c.return_root_lists.len {
        var at = c.return_root_lists[fn_node].first;
        while at >= 0 {
            let rr: const CheckReturnRoot& = c.return_roots[at]; at = rr.next;
            let st, renc = wchk_encode_root_enc(p, fn_node, wchk_rec.param_syms[..], rr.root, true);
            if st < 0 { return; }
            if st == 0 { wchk_rec.rrs.push(WatchChkRR { index: rr.index as i32, root_enc: renc, kind: rr.kind as i32 }); }
        }
    }

    // 8. Commit into persistent watch_chk_* arrays!
    let body_root_ref = wchk_n_get(body_node) as i32;
    let sc_first = watch_chk_scopes.len as i32; watch_chk_scopes.append(wchk_rec.scopes);
    let sy_first = watch_chk_syms.len as i32; watch_chk_syms.append(wchk_rec.syms);
    let nd_first = watch_chk_nodes.len as i32; watch_chk_nodes.append(wchk_rec.nodes);
    let ex_first = watch_chk_extras.len as i32; watch_chk_extras.append(wchk_rec.extras);
    let bn_base = watch_chk_binds.len as i32; watch_chk_binds.append(wchk_rec.binds);
    let cl_first = watch_chk_calls.len as i32;
    for cl in wchk_rec.calls {
        var copy = cl;
        if copy.is_spec == 1 { copy.bind_first += bn_base; }
        watch_chk_calls.push(copy);
    }
    let ef_first = watch_chk_effs.len as i32; watch_chk_effs.append(wchk_rec.effs);
    let rr_first = watch_chk_rrs.len as i32; watch_chk_rrs.append(wchk_rec.rrs);
    let str_base = watch_chk_str_pool.len as i32;
    watch_chk_str_pool.append(wchk_rec.strs);
    let dtok_first = watch_chk_dtoks.len as i32;
    for dt in wchk_rec.dtoks {
        var copy = dt;
        if copy.str_start >= 0 { copy.str_start += str_base; }
        watch_chk_dtoks.push(copy);
    }
    let mdep_first = watch_chk_mod_deps.len as i32; watch_chk_mod_deps.append(wchk_rec.mdeps);
    let guse_first = watch_chk_guses.len as i32; watch_chk_guses.append(wchk_rec.guses);
    let rty_first = watch_chk_req_tys.len as i32; watch_chk_req_tys.append(wchk_rec.req_tys);

    var body_rec = WatchChkBody {
        src_id: sid as i32, mod_id: mod_id as i32,
        body_root_ref: body_root_ref, fn_flags: fn_n.flags & (F_DIVERGES | F_RETURNS | F_RETURN_MOVE),
        result_tid: s_result_tid,
        scope_first: sc_first, scope_count: wchk_rec.scopes.len as i32,
        sym_first: sy_first, sym_count: wchk_rec.syms.len as i32,
        node_first: nd_first, node_count: wchk_rec.nodes.len as i32, synth_count: wchk_rec.synth_nodes.len as i32,
        extra_first: ex_first, extra_count: wchk_rec.extras.len as i32,
        call_first: cl_first, call_count: wchk_rec.calls.len as i32, spec_count: wchk_rec.spec_syms.len as i32,
        eff_first: ef_first, eff_count: wchk_rec.effs.len as i32,
        rr_first: rr_first, rr_count: wchk_rec.rrs.len as i32,
        dtok_first: dtok_first, dtok_count: wchk_rec.dtoks.len as i32,
        exp_nodes: own_exp as i32,
        mdep_first: mdep_first, mdep_count: wchk_rec.mdeps.len as i32,
        guse_first: guse_first, guse_count: wchk_rec.guses.len as i32,
        req_ty_first: rty_first, req_ty_count: wchk_rec.req_tys.len as i32,
    };
    var rkey: i32 = -1;
    if !is_spec_fn {
        var closed: u8 = 0; var sig_h: u64 = 0;
        if !scc_member && wchk_rec.calls.len == 0 && wchk_rec.guses.len == 0 && wchk_rec.effs.len == 0 &&
           wchk_rec.rrs.len == 0 && wchk_rec.extras.len == 0 && wchk_rec.req_tys.len == 0 && own_exp == 0 && wchk_rec.mdeps.len <= 1 {
            sig_h = wchk_closed_sig_hash(p, fn_node);
            if sig_h != 0 {
                var ok_closed = wchk_prim_code(p, result_tid) >= 0;
                for dt in wchk_rec.dtoks {
                    if (dt.src_id as i64) != sid || (dt.mod_id as i64) != mod_id { ok_closed = false; break; }
                }
                if ok_closed {
                    for sy in wchk_rec.syms {
                        if sy.scope >= 0 || (sy.tok_src >= 0 && (sy.tok_src as i64) != sid) { ok_closed = false; break; }
                        if sy.type_id >= 0 && wchk_prim_code(p, wchk_mapped_type(sy.type_id)) < 0 { ok_closed = false; break; }
                    }
                }
                if ok_closed {
                    for nd in wchk_rec.nodes {
                        if nd.kind == N_CALL || nd.kind == N_TYPE_NAME || nd.kind == N_RECORD || nd.kind == N_MEMBER || nd.kind == N_FIELD ||
                           nd.scope >= 0 || (nd.int_is_tok != 0 && nd.int_src >= 0 && (nd.int_src as i64) != sid) ||
                           (nd.has_tok != 0 && (nd.has_tok != 1 || (nd.tok_src >= 0 && (nd.tok_src as i64) != sid))) ||
                           (nd.sym_kind != WCHK_SYM_NONE && nd.sym_kind != WCHK_SYM_PARAM && nd.sym_kind != WCHK_SYM_LOCAL && nd.sym_kind != WCHK_SYM_SELF_FN && nd.sym_kind != WCHK_SYM_BODY_NODE) ||
                           (nd.aux_kind != WCHK_AUX_RAW && nd.aux_kind != WCHK_AUX_BASE_TOK && nd.aux_kind != WCHK_AUX_DYN_TOK && nd.aux_kind != WCHK_AUX_TYPE) {
                            ok_closed = false; break;
                        }
                        if nd.type_id >= 0 && wchk_prim_code(p, wchk_mapped_type(nd.type_id)) < 0 { ok_closed = false; break; }
                        if nd.aux_kind == WCHK_AUX_TYPE && wchk_prim_code(p, wchk_mapped_type(nd.aux)) < 0 { ok_closed = false; break; }
                    }
                }
                if ok_closed {
                    closed = 1;
                    body_rec.result_tid = wchk_prim_code(p, result_tid);
                    for i in sy_first..sy_first + (wchk_rec.syms.len as i32) {
                        if watch_chk_syms[i].type_id >= 0 { watch_chk_syms[i].type_id = wchk_prim_code(p, wchk_mapped_type(watch_chk_syms[i].type_id)); }
                    }
                    for i in nd_first..nd_first + (wchk_rec.nodes.len as i32) {
                        if watch_chk_nodes[i].type_id >= 0 { watch_chk_nodes[i].type_id = wchk_prim_code(p, wchk_mapped_type(watch_chk_nodes[i].type_id)); }
                        if watch_chk_nodes[i].aux_kind == WCHK_AUX_TYPE { watch_chk_nodes[i].aux = wchk_prim_code(p, wchk_mapped_type(watch_chk_nodes[i].aux)); }
                    }
                } else { sig_h = 0; }
            }
        }
        let fn_entry = watch_chk_fns.len as i32;
        if !scc_member {
            if watch_chk_fn_slots.len <= fn_slot { watch_chk_fn_slots.resize(fn_slot + 1, -1); }
            if watch_chk_was_replaying { watch_chk_added_fn_slots.push(WatchChkFnSlotUndo { slot: fn_slot, prev: old_slot_val }); }
            watch_chk_fn_slots[fn_slot] = fn_entry;
        }
        watch_chk_fns.push(WatchChkFn { fn_slot: fn_slot, body_slot: body_slot, body: body_rec, closed: closed, sig_h: sig_h });
        rkey = fn_entry;
        watch_chk_last_recorded_fn = fn_entry;
    } else {
        let sb_first = watch_chk_binds.len as i32; watch_chk_binds.append(wchk_rec.spec_binds);
        let pr_first = watch_chk_params.len as i32; watch_chk_params.append(wchk_rec.spec_params);
        let sp_entry = watch_chk_specs.len as i32;
        watch_chk_specs.push(WatchChkSpec {
            k0: spec_k0, k1: spec_k1, orig_sym: spec_orig_sym as i32,
            bind_first: sb_first, bind_count: wchk_rec.spec_binds.len as i32,
            param_first: pr_first, param_count: wchk_rec.spec_params.len as i32,
            body: body_rec,
        });
        wchk_spec_ht_upsert(spec_k0, spec_k1, spec_orig_sym as i32, wchk_rec.spec_binds[..], sp_entry);
        rkey = 1000000 + sp_entry;
    }
    wchk_set_replay_key(fn_node, rkey);
    wchk_set_fn_syms(fn_node, -2, wchk_rec.local_syms.len as i32);
    for lsym, li in wchk_rec.local_syms {
        if watch_fn_local_sym_ord.len <= (lsym as i64) { watch_fn_local_sym_ord.resize((lsym as i64) + 1, -1); }
        watch_fn_local_sym_ord[lsym] = li as i32;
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

fn wchk_materialize_dtoks(p: Program&, b: WatchChkBody, closed_sid: i64) -> i64 {
    let dtok_base = p.tokens.len;
    for dti in b.dtok_first..b.dtok_first + b.dtok_count {
        let dt = watch_chk_dtoks[dti];
        let dt_sid = if closed_sid >= 0 { closed_sid } else { dt.src_id as i64 };
        let base_txt = p.sources[dt_sid].text_start;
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
            line: dt.line, source: dt_sid as u16,
            kind: dt.kind, flags: dt.flags,
        });
    }
    return dtok_base;
}

fn wchk_install_body(p: Program&, c: Checker&, fn_node: i64, b: WatchChkBody, is_spec: bool, closed: bool,
                     replay_key: i32, dtok_base: i64, spec_base: i64, tparam_base: i64,
                     fn_depth: i64, fn_frame_root: i64, res_tid: i64) {
    let fn_n: const Node& = p.nodes[fn_node];
    let sid = if closed { p.tokens[fn_n.token].source as i64 } else { b.src_id as i64 };
    if !is_spec { check_function_syntax(p, c, fn_node); }
    let mod_base = if is_spec { 0 } else { p.sources[sid].root - watch_modules[b.mod_id].root };
    let fn_scope = fn_n.scope as i64;
    let scope_base = c.scopes.len;
    for si in b.scope_first..b.scope_first + b.scope_count {
        let sc = watch_chk_scopes[si];
        let par = if sc.parent < 0 { fn_scope } else { scope_base + (sc.parent as i64) };
        c.scopes.push(CheckScope { parent: par, function_node: fn_node, depth: fn_depth + (sc.rel_depth as i64), frame_root: fn_frame_root });
    }
    let synth_base = p.nodes.len;
    for _ in 0..(b.synth_count as i64) { p.nodes.push(Node {}); }

    var param_syms: i32[>..] = [];
    var pm = fn_n.first as i64;
    while pm >= 0 { param_syms.push(p.nodes[pm].symbol); pm = p.nodes[pm].next as i64; }

    let sym_base = p.symbols.len;
    for si in b.sym_first..b.sym_first + b.sym_count {
        let sy = watch_chk_syms[si];
        let stid = if closed { wchk_prim_decode(p, sy.type_id) } else { wchk_mapped_type(sy.type_id) };
        let tok_src = if closed && sy.tok_src >= 0 { sid as i32 } else { sy.tok_src };
        let tok = wchk_decode_tok(p, tok_src, sy.tok_off, dtok_base);
        let snode = wchk_decode_node(sy.node_ref, mod_base, synth_base) as i64;
        let ssc = wchk_decode_scope(sy.scope, fn_scope, scope_base) as i64;
        p.symbols.push(Symbol {
            name_token: tok, type_id: stid, node: snode, scope: ssc,
            slot: sy.slot as i64, flags: sy.flags, owner: fn_node,
            offset: sy.offset, index: sy.index as i64,
        });
    }

    for ni in b.node_first..b.node_first + b.node_count {
        let wn = watch_chk_nodes[ni];
        let dst_id = wchk_decode_node(wn.target_ref, mod_base, synth_base) as i64;
        var dst_tok: i32 = if wn.has_tok == 1 {
            let n_tsrc = if closed && wn.tok_src >= 0 { sid as i32 } else { wn.tok_src };
            wchk_decode_tok(p, n_tsrc, wn.tok_off, dtok_base) as i32
        } else if is_spec { -1 } else { p.nodes[dst_id].token };
        let dst_tid = if wn.type_id >= 0 { (if closed { wchk_prim_decode(p, wn.type_id) } else { wchk_mapped_type(wn.type_id) }) as i32 } else { -1 };
        var dst_sym: i32 = -1;
        if wn.sym_kind == WCHK_SYM_TOP { dst_sym = wn.sym_val; }
        else if wn.sym_kind == WCHK_SYM_PARAM { dst_sym = param_syms[wn.sym_val]; }
        else if wn.sym_kind == WCHK_SYM_LOCAL { dst_sym = (sym_base + (wn.sym_val as i64)) as i32; }
        else if wn.sym_kind == WCHK_SYM_SELF_FN { dst_sym = fn_n.symbol; }
        else if wn.sym_kind == WCHK_SYM_SPEC { dst_sym = watch_chk_spec_stack[spec_base + (wn.sym_val as i64)]; }
        else if wn.sym_kind == WCHK_SYM_BODY_NODE { dst_sym = wchk_decode_node(wn.sym_val, mod_base, synth_base); }
        else if wn.sym_kind == WCHK_SYM_DECL_MEMBER { dst_sym = watch_chk_decl_mem_nodes[watch_chk_decl_ty_mstart[wn.sym_val] + wn.sym_val2]; }
        else if wn.sym_kind == WCHK_SYM_BUILTIN {
            let b_res: i64 = if dst_tid >= 0 { dst_tid as i64 } else { TYPE_VOID };
            dst_sym = check_builtin_symbol(p, dst_tok as i64, wn.sym_val as i64, b_res) as i32;
        } else if wn.sym_kind == WCHK_SYM_TY_DECL {
            let dty = wchk_mapped_type(wn.sym_val);
            dst_sym = p.types[dty].declaration as i32;
        } else if wn.sym_kind == WCHK_SYM_TPARAM && tparam_base >= 0 {
            dst_sym = watch_chk_tparam_stack[tparam_base + (wn.sym_val as i64)];
        }
        if wn.has_tok == 2 && dst_sym >= 0 { dst_tok = p.nodes[p.symbols[dst_sym].node].token; }
        var dst_aux: i32 = wn.aux;
        if wn.aux_kind == WCHK_AUX_TYPE { dst_aux = (if closed { wchk_prim_decode(p, wn.aux) } else { wchk_mapped_type(wn.aux) }) as i32; }
        else if wn.aux_kind == WCHK_AUX_BODY_NODE { dst_aux = wchk_decode_node(wn.aux, mod_base, synth_base); }
        else if wn.aux_kind == WCHK_AUX_BASE_TOK { dst_aux = (p.sources[sid].token_start + (wn.aux as i64)) as i32; }
        else if wn.aux_kind == WCHK_AUX_DYN_TOK { dst_aux = (dtok_base + (wn.aux as i64)) as i32; }
        else if !is_spec && wn.aux_kind == 3 { dst_aux = p.nodes[dst_id].aux; }
        let dst_int: i64 = if wn.int_is_tok != 0 {
            let n_isrc = if closed && wn.int_src >= 0 { sid as i32 } else { wn.int_src };
            wchk_decode_tok(p, n_isrc, wn.int_off, dtok_base)
        } else { wn.integer };
        let dst_sc: i32 = if wn.scope == -1000000 { if is_spec { -1 } else { p.nodes[dst_id].scope } }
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
    for ei in b.extra_first..b.extra_first + b.extra_count {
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

    p.nodes[fn_node].right = wchk_decode_node(b.body_root_ref, mod_base, synth_base);
    p.nodes[fn_node].flags |= b.fn_flags | F_CHECKED | F_REACHABLE;
    if !is_spec {
        let n_ty = p.nodes[fn_node].type_id as i64;
        if p.types[n_ty].element != res_tid { p.types[n_ty].element = res_tid; type_reindex(p, n_ty); }
    }

    let saved_fn = c.function_node;
    c.function_node = fn_node;
    for efi in b.eff_first..b.eff_first + b.eff_count {
        let ef = watch_chk_effs[efi];
        let root_sym = if ef.root_enc >= 0 { ef.root_enc as i64 } else { param_syms[-ef.root_enc - 2] as i64 };
        check_note_effect(p, c, root_sym, ef.kind as i64);
    }
    for rri in b.rr_first..b.rr_first + b.rr_count {
        let rr = watch_chk_rrs[rri];
        var root_sym: i64 = -1;
        if rr.root_enc >= 0 { root_sym = rr.root_enc as i64; }
        else if rr.root_enc <= -1000000 { root_sym = (rr.root_enc + 1000000) as i64; }
        else { root_sym = param_syms[-rr.root_enc - 2] as i64; }
        check_push_return_root(c, CheckReturnRoot { function_node: fn_node, index: rr.index as i64, root: root_sym, kind: rr.kind as i64 });
    }
    c.expansion_nodes += b.exp_nodes as i64;
    c.function_node = saved_fn;
    wchk_set_replay_key(fn_node, replay_key);
    wchk_set_fn_syms(fn_node, sym_base as i32, b.sym_count);
    watch_reused_bodies += 1;
    watch_reused_chk_bodies += 1;
}

fn wchk_install_fn_body(p: Program&, c: Checker&, fn_node: i64, entry_idx: i64, dtok_base: i64, spec_base: i64) {
    let entry = watch_chk_fns[entry_idx];
    let closed = entry.closed != 0;
    let res_tid = if closed { wchk_prim_decode(p, entry.body.result_tid) } else { wchk_mapped_type(entry.body.result_tid) };
    let fn_scope = p.nodes[fn_node].scope as i64;
    wchk_install_body(p, c, fn_node, entry.body, false, closed, entry_idx as i32, dtok_base, spec_base, -1,
                      c.scopes[fn_scope].depth, c.scopes[fn_scope].frame_root, res_tid);
}

fn wchk_scc_commit(p: Program&, c: Checker&, root_node: i64, wf: const WatchChkRecFrame&, repeat: bool) {
    let pend0 = wf.scc_pend0;
    if repeat || wf.scc_bad || !watch_chk_rec_active {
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
            if oe.body.src_id < 0 || (oe.body.src_id as i64) >= watch_source_modules.len || watch_source_modules[oe.body.src_id] != oe.body.mod_id {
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
        let e: const WatchChkBody& = watch_chk_fns[mem_fns[mi]].body;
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

recursive fn wchk_callee_node_clean(p: Program&, cnode: i64, self_fn_entry: i64) -> bool {
    if cnode < 0 { return false; }
    if (p.nodes[cnode].flags & F_CHECKED) != 0 || p.nodes[cnode].right < 0 { return true; }
    let cslot = watch_syntax_slot(p, cnode);
    if cslot < 0 { return false; }
    if cslot < watch_chk_fn_slots.len && watch_chk_fn_slots[cslot] >= 0 {
        let ce = watch_chk_fn_slots[cslot] as i64;
        if ce == self_fn_entry { return true; }
        return watch_syntax_slot(p, p.nodes[cnode].right as i64) == watch_chk_fns[ce].body_slot && wchk_fn_is_clean(p, ce);
    }
    if cslot < watch_chk_scc_root_slots.len && watch_chk_scc_root_slots[cslot] >= 0 {
        return wchk_scc_is_clean(p, watch_chk_scc_root_slots[cslot] as i64);
    }
    if cslot < watch_chk_cg_slots.len && watch_chk_cg_slots[cslot] >= 0 {
        return wchk_cg_is_clean(p, watch_chk_cg_slots[cslot] as i64);
    }
    return false;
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
            } else if !wchk_callee_node_clean(p, p.symbols[ev].node, -1) {
                ok = false; break;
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
            if !wchk_callee_node_clean(p, p.symbols[cl.sym].node, self_fn_entry) { return false; }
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

fn wchk_body_mdeps_clean(b: WatchChkBody) -> bool {
    let sid = b.src_id as i64;
    if b.mod_id < 0 || sid < 0 || sid >= watch_source_modules.len || watch_source_modules[sid] != b.mod_id { return false; }
    for mdi in b.mdep_first..b.mdep_first + b.mdep_count {
        let md = watch_chk_mod_deps[mdi];
        if md.src_id < 0 || md.src_id >= watch_source_modules.len || watch_source_modules[md.src_id] != md.mod_id { return false; }
    }
    return true;
}

recursive fn wchk_body_is_clean(p: Program&, b: WatchChkBody, self_fn_entry: i64) -> bool {
    return wchk_body_mdeps_clean(b) && wchk_calls_are_clean(p, b.call_first, b.call_count, self_fn_entry);
}

recursive fn wchk_fn_is_clean(p: Program&, entry_idx: i64) -> bool {
    if entry_idx < 0 || entry_idx >= watch_chk_fns.len { return false; }
    if watch_chk_fn_clean.len <= entry_idx { watch_chk_fn_clean.resize(watch_chk_fns.len, 0); }
    let st = watch_chk_fn_clean[entry_idx];
    if st != 0 { return st != 2; }
    watch_chk_fn_clean[entry_idx] = 3;
    let ok = wchk_body_is_clean(p, watch_chk_fns[entry_idx].body, entry_idx);
    watch_chk_fn_clean[entry_idx] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_spec_is_clean(p: Program&, sp_idx: i64) -> bool {
    if sp_idx < 0 || sp_idx >= watch_chk_specs.len { return false; }
    if watch_chk_spec_clean.len <= sp_idx { watch_chk_spec_clean.resize(watch_chk_specs.len, 0); }
    let st = watch_chk_spec_clean[sp_idx];
    if st != 0 { return st != 2; }
    watch_chk_spec_clean[sp_idx] = 3;
    let ok = wchk_body_is_clean(p, watch_chk_specs[sp_idx].body, -1);
    watch_chk_spec_clean[sp_idx] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_scc_is_clean(p: Program&, scc_id: i64) -> bool {
    if scc_id < 0 || scc_id >= watch_chk_sccs.len { return false; }
    if watch_chk_scc_clean.len <= scc_id { watch_chk_scc_clean.resize(watch_chk_sccs.len, 0); }
    let st = watch_chk_scc_clean[scc_id];
    if st != 0 { return st != 2; }
    watch_chk_scc_clean[scc_id] = 3;
    let scc = watch_chk_sccs[scc_id];
    var ok = true;
    for k in 0..(scc.mem_count as i64) {
        let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
        let m_fn = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
        let m_node = p.symbols[m_sym].node;
        let e = watch_chk_fns[m_fn];
        if m_node < 0 || watch_syntax_slot(p, m_node) != e.fn_slot || p.nodes[m_node].right < 0 ||
           watch_syntax_slot(p, p.nodes[m_node].right as i64) != e.body_slot ||
           !wchk_body_is_clean(p, e.body, -1) {
            ok = false; break;
        }
    }
    watch_chk_scc_clean[scc_id] = if ok { 1 } else { 2 };
    return ok;
}

recursive fn wchk_replay_calls(p: Program&, c: Checker&, b: WatchChkBody, dtok_base: i64, spec_base: i64,
                               diag0: i64, scc_id: i64, scc_stack_base: i64) -> bool {
    var guse_pos = b.guse_first;
    let guse_end = b.guse_first + b.guse_count;
    for ci in b.call_first..b.call_first + b.call_count {
        if guse_pos < guse_end {
            if !wchk_replay_guses_step(p, c, guse_end, guse_pos, ci - b.call_first, dtok_base) { return false; }
        }
        let cl = watch_chk_calls[ci];
        if scc_id >= 0 && cl.is_spec == WCHK_CALL_SCC_INTERNAL {
            let scc = watch_chk_sccs[scc_id];
            var target_k: i64 = -1;
            for k in 0..(scc.mem_count as i64) {
                if watch_chk_scc_mem_syms[(scc.mem_first as i64) + k] == cl.sym { target_k = k; break; }
            }
            if target_k < 0 { return false; }
            if watch_chk_scc_visited[scc_stack_base + target_k] == 0 {
                if !wchk_scc_validate_member(p, c, scc_id, target_k, scc_stack_base, diag0) { return false; }
            }
            continue;
        }
        var target_node: i64 = -1;
        if cl.is_spec == 0 {
            let cnode = p.symbols[cl.sym].node;
            for ai in 0..c.checking_count { if c.checking[ai].function_node == cnode { return false; } }
            check_function(p, c, cnode);
            target_node = cnode;
        } else if cl.is_spec == 2 {
            let left_f = wchk_resolve_type(p, c, cl.bind_first as i64);
            let right_f = if cl.bind_count >= 0 { wchk_resolve_type(p, c, cl.bind_count as i64) } else { -1 };
            let res_t = wchk_resolve_type(p, c, cl.op_res_tid as i64);
            if left_f < 0 || (cl.bind_count >= 0 && right_f < 0) || res_t < 0 { return false; }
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
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (b.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = op_sym; }
        } else {
            let orig = p.symbols[cl.sym].node;
            check_prepare_function(p, c, orig);
            var bindings = CheckList {};
            for bi in cl.bind_first..cl.bind_first + cl.bind_count {
                let bnd = watch_chk_binds[bi];
                let vtid = wchk_resolve_type(p, c, bnd.val_tid as i64);
                if vtid < -1 { return false; }
                var pnode = if bnd.param_kind == 0 { p.nodes[orig].third as i64 } else { p.nodes[orig].first as i64 };
                var k: i32 = 0;
                while pnode >= 0 && k < bnd.param_ord { pnode = p.nodes[pnode].next as i64; k += 1; }
                if pnode < 0 { return false; }
                check_binding_push(c, bindings, TypeBinding { parameter: pnode, value: vtid, literal: bnd.literal != 0 });
            }
            let tok = wchk_decode_tok(p, cl.tok_src, cl.tok_off, dtok_base);
            let new_sym = check_specialize_function(p, c, orig, bindings, tok);
            if new_sym < 0 || p.diagnostics.len != diag0 { return false; }
            target_node = p.symbols[new_sym].node;
            check_function(p, c, target_node);
            if cl.spec_slot >= 0 && (cl.spec_slot as i64) < (b.spec_count as i64) { watch_chk_spec_stack[spec_base + (cl.spec_slot as i64)] = new_sym as i32; }
        }
        if p.diagnostics.len != diag0 { return false; }
        let sok, sfl, sret, seh, srh = wchk_fn_summary(p, c, target_node);
        let exp_ret = wchk_resolve_type(p, c, cl.exp_ret_tid as i64);
        if !sok || sfl != cl.exp_flags || !check_same_type(p, sret, exp_ret) || seh != cl.exp_eff_h || srh != cl.exp_rr_h {
            return false;
        }
    }
    if guse_pos < guse_end {
        if !wchk_replay_guses_step(p, c, guse_end, guse_pos, b.call_count, dtok_base) { return false; }
    }
    return true;
}

recursive fn wchk_scc_validate_member(p: Program&, c: Checker&, scc_id: i64, mem_idx: i64, scc_stack_base: i64, diag0: i64) -> bool {
    let scc = watch_chk_sccs[scc_id];
    watch_chk_scc_visited[scc_stack_base + mem_idx] = 1;
    let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + mem_idx];
    let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + mem_idx] as i64;
    let m_node = p.symbols[m_sym].node;
    let b = watch_chk_fns[m_fn_entry].body;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = p.nodes[m_node].scope as i64; c.function_node = m_node;
    let ok = wchk_replay_calls(p, c, b, watch_chk_scc_dtok_bases[scc_stack_base + mem_idx],
                               watch_chk_scc_spec_bases[scc_stack_base + mem_idx], diag0, scc_id, scc_stack_base);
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
        let b = entry.body;
        if !wchk_body_mdeps_clean(b) { return false; }
        if watch_syntax_slot(p, m_node) != entry.fn_slot { return false; }
        check_prepare_function(p, c, m_node);
        let mn: const Node& = p.nodes[m_node];
        if (mn.flags & (F_CHECKED | F_GENERIC)) != 0 || mn.right < 0 { return false; }
        if watch_syntax_slot(p, mn.right as i64) != entry.body_slot { return false; }
        if mn.token < 0 || (p.tokens[mn.token].source as i64) != (b.src_id as i64) { return false; }
        for ai in 0..c.checking_count { if c.checking[ai].function_node == m_node { return false; } }
        total_exp += b.exp_nodes as i64;
    }
    if total_exp > 0 && c.expansion_nodes + total_exp > p.expansion_limit { return false; }
    // When any SCC member has effects or return_roots, verify all transitive external callees are in
    // unchanged, already-recorded replay entries so no edited callee can observe empty partial effects!
    if scc.has_eff_or_rr != 0 && !wchk_scc_is_clean(p, scc_id) {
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
        let b = watch_chk_fns[m_fn_entry].body;
        let dtok_base = wchk_materialize_dtoks(p, b, -1);
        let sb = watch_chk_spec_stack.len;
        if b.spec_count > 0 { watch_chk_spec_stack.resize(sb + (b.spec_count as i64), -1); }
        watch_chk_scc_visited.push(0);
        watch_chk_scc_spec_bases.push(sb);
        watch_chk_scc_dtok_bases.push(dtok_base);
        check_push_function(c, m_node, CheckFlowMark {});
    }

    // 2. Validate all external callees & global touches in exact original DFS order starting from root (member 0).
    var ok = wchk_scc_validate_member(p, c, scc_id, 0, scc_stack_base, diag0);
    c.checking_count -= mcnt;
    if p.diagnostics.len != diag0 { ok = false; }
    if ok && total_exp > 0 && c.expansion_nodes + total_exp > p.expansion_limit { ok = false; }
    if ok {
        for k in 0..mcnt {
            if watch_chk_scc_visited[scc_stack_base + k] == 0 { ok = false; break; }
            let m_sym = watch_chk_scc_mem_syms[(scc.mem_first as i64) + k];
            let m_fn_entry = watch_chk_scc_members[(scc.mem_first as i64) + k] as i64;
            let m_node = p.symbols[m_sym].node;
            if m_node < c.backedges.len && c.backedges[m_node] { ok = false; break; }
            if (p.nodes[m_node].flags & F_CHECKED) != 0 { ok = false; break; }
            let b = watch_chk_fns[m_fn_entry].body;
            if wchk_resolve_type(p, c, b.result_tid as i64) < 0 { ok = false; break; }
            let saved_fn_pr = c.function_node; c.function_node = m_node;
            if !wchk_preresolve_req_types(p, c, b.req_ty_first, b.req_ty_count) { ok = false; }
            c.function_node = saved_fn_pr;
            if !ok { break; }
        }
    }
    if !ok {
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
    let b = entry.body;
    let fn_n: const Node& = p.nodes[fn_node];
    if fn_n.right < 0 || watch_syntax_slot(p, fn_n.right as i64) != entry.body_slot { return false; }
    var closed_sid: i64 = -1;
    if entry.closed != 0 {
        if fn_n.token < 0 { return false; }
        let replay_sid = p.tokens[fn_n.token].source as i64;
        if replay_sid < 0 || replay_sid >= watch_source_modules.len || watch_source_modules[replay_sid] != b.mod_id { return false; }
        if wchk_closed_sig_hash(p, fn_node) != entry.sig_h { return false; }
        closed_sid = replay_sid;
    } else {
        if !watch_chk_was_replaying || !wchk_body_mdeps_clean(b) { return false; }
        if fn_n.token < 0 || (p.tokens[fn_n.token].source as i64) != (b.src_id as i64) { return false; }
    }

    let dtok_base = wchk_materialize_dtoks(p, b, closed_sid);

    // 1. Replay & validate all callees and global named-constant touches in exact original order BEFORE mutating fn_node.
    let child_mark = wchk_child_mark_begin(p, c);
    let spec_base = watch_chk_spec_stack.len;
    if b.spec_count > 0 { watch_chk_spec_stack.resize(spec_base + (b.spec_count as i64), -1); }
    let diag0 = p.diagnostics.len;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = fn_n.scope as i64; c.function_node = fn_node;
    check_push_function(c, fn_node, CheckFlowMark {});
    let undo_base = watch_chk_guse_undo_vi.len;
    var callees_ok = wchk_replay_calls(p, c, b, dtok_base, spec_base, diag0, -1, 0);
    c.checking_count -= 1;
    c.scope = saved_scope; c.function_node = saved_fn;
    if fn_node < c.backedges.len && c.backedges[fn_node] { callees_ok = false; }
    let res_tid = if !callees_ok { -1 } else if entry.closed != 0 { wchk_prim_decode(p, b.result_tid) } else { wchk_resolve_type(p, c, b.result_tid as i64) };
    if res_tid < 0 { callees_ok = false; }
    if callees_ok && b.exp_nodes > 0 && c.expansion_nodes + (b.exp_nodes as i64) > p.expansion_limit { callees_ok = false; }
    if callees_ok {
        let saved_fn_pr = c.function_node; c.function_node = fn_node;
        if !wchk_preresolve_req_types(p, c, b.req_ty_first, b.req_ty_count) { callees_ok = false; }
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
        let pk, pord = wchk_find_param_ord(p, original, b.parameter);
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
    let b = entry.body;
    if !wchk_body_mdeps_clean(b) { return -1; }

    // Pre-validate result and parameter types before pre-order registration.
    let res_tid = wchk_resolve_type(p, c, b.result_tid as i64);
    if res_tid < 0 { return -1; }
    for pi in entry.param_first..entry.param_first + entry.param_count {
        if wchk_resolve_type(p, c, watch_chk_params[pi].type_id as i64) < 0 { return -1; }
    }

    let dtok_base = wchk_materialize_dtoks(p, b, -1);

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
        let bnd = check_binding_at(c, bindings, b_index);
        if p.nodes[bnd.parameter].token < 0 || p.nodes[original].kind == N_FUNCTION_VALUE && bnd.parameter == original {
            watch_chk_tparam_stack.push(-1);
            continue;
        }
        let binding = new_node(p, N_TYPE_PARAM, p.nodes[bnd.parameter].token);
        p.nodes[binding].type_id = bnd.value as i32;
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
    if b.spec_count > 0 { watch_chk_spec_stack.resize(spec_base + (b.spec_count as i64), -1); }
    let diag0 = p.diagnostics.len;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.inference_depth += 1;
    c.scope = fn_scope; c.function_node = copy_node;
    push_instantiation(p, original, token);
    check_push_function(c, copy_node, CheckFlowMark {});
    let undo_base = watch_chk_guse_undo_vi.len;
    var callees_ok = wchk_replay_calls(p, c, b, dtok_base, spec_base, diag0, -1, 0);
    c.checking_count -= 1;
    pop_instantiation(p);
    c.inference_depth -= 1;
    c.scope = saved_scope; c.function_node = saved_fn;
    if copy_node < c.backedges.len && c.backedges[copy_node] { callees_ok = false; }
    if b.exp_nodes > 0 && c.expansion_nodes + (b.exp_nodes as i64) > p.expansion_limit { callees_ok = false; }
    if callees_ok {
        let saved_fn_pr = c.function_node; c.function_node = copy_node;
        if !wchk_preresolve_req_types(p, c, b.req_ty_first, b.req_ty_count) { callees_ok = false; }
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
    // 3. Install local scopes, synthetic nodes, local symbols, checked body, effects & return_roots.
    wchk_install_body(p, c, copy_node, b, true, false, 1000000 + (entry_idx as i32), dtok_base, spec_base, tparam_base,
                      fn_depth, wrap_sc, res_tid);
    p.nodes[original].flags |= p.nodes[copy_node].flags & (F_CAPTURE | F_NONLOCAL);
    watch_chk_tparam_stack.resize(tparam_base);
    watch_chk_spec_stack.resize(spec_base);
    wchk_child_mark_end(p, c, child_mark);
    return copy_sym;
}

fn wchk_mark_scc_backedge(p: const Program&, target_fi: i64) {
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
        if target_fi < watch_chk_rec_frames[top].low_depth { watch_chk_rec_frames[top].low_depth = target_fi; }
        watch_chk_rec_frames[target_fi].has_mutual = true;
    } else {
        for k in target_fi..watch_chk_rec_frames.len {
            watch_chk_rec_frames[k].hit_backedge = true;
            watch_chk_rec_frames[k].scc_bad = true;
        }
    }
}

recursive fn check_function(p: Program&, c: Checker&, function_node: i64) {
    if function_node < 0 { return; }
    check_prepare_function(p, c, function_node);
    var n_flags = p.nodes[function_node].flags; let n_tok = p.nodes[function_node].token;
    let n_ty = p.nodes[function_node].type_id; let n_right = p.nodes[function_node].right;
    let n_kind = p.nodes[function_node].kind; let n_scope = p.nodes[function_node].scope;
    let n_first = p.nodes[function_node].first; let n_sym = p.nodes[function_node].symbol;
    if c.in_unreached && (n_flags & F_REACHABLE) == 0 { c.unreached_marked.push(function_node); }
    if c.watch_inplace_target >= 0 && function_node != c.watch_inplace_target && function_node < c.watch_inplace_w0_nodes {
        if (n_flags & F_REACHABLE) == 0 || (n_flags & F_CHECKED) == 0 {
            c.watch_inplace_tainted = true;
            return;
        }
    }
    if c.layout_depth == 0 { p.nodes[function_node].flags |= F_REACHABLE; }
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
                    if pl < watch_chk_rec_frames.len - 1 && !watch_chk_rec_frames[pl].scc_bad {
                        wchk_mark_scc_backedge(p, pl);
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
                        wchk_mark_scc_backedge(p, target_fi);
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
    let wchk_pushed = watch_chk_rec_active;
    if wchk_pushed {
        let my_depth = watch_chk_rec_frames.len;
        watch_chk_rec_frames.push(WatchChkRecFrame {
            fn_node: function_node, call_start: watch_chk_rec_calls.len, guse_start: watch_chk_rec_guses.len,
            warn0: p.warnings.len, diag0: p.diagnostics.len, def0: c.defers.count,
            env0: c.environments.len, oex0: c.outer_exits.len, need0: c.needs.len,
            rend0: c.render_hooks.len, fmt0: c.format_symbols.len,
            comp0: c.component_symbols.len, luse0: c.literal_uses.len, ptee0: c.pointees.len,
            imp0: c.implicit_types.count,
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
    let saved_cur_coro = c.cur_coro; let saved_coro_yield_seq = c.coro_yield_seq;
    let is_coro_res = (n_flags & F_CORO_RESUME_FN) != 0;
    if !is_coro_res { c.cur_coro = -1; }
    else { c.coro_yield_seq = 0; }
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
    let saved_fresh = c.linear_fresh.len;
    var body_node: i64 = n_right; check_expression(p, c, body_node, c.result_type);
    if c.linear_fresh.len > saved_fresh { c.linear_fresh.resize(saved_fresh, -1); }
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
    if c.linear_used && c.reachable {
        lin_scope_end(p, c, n_scope, n_tok, function_node);
    }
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
    } else if c.reachable && !is_coro_res && c.result_type >= 0 && c.result_type != TYPE_VOID {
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
    if c.linear_used && exits > 0 {
        c.flow_clock += 1; let ltag = c.flow_clock; let ljoin_start = c.flow_join.len;
        for index in exit_start..c.exit_work.len {
            let exit = c.exit_work[index]; if exit.target != function_node || exit.backedge { continue; }
            check_join_delta(p, c, ltag, exit.flow, true);
        }
        while c.linear_effect_heads.len <= function_node { c.linear_effect_heads.push(-1); }
        c.linear_effect_heads[function_node] = -1;
        for ji in ljoin_start..c.flow_join.len {
            let j = c.flow_join[ji]; let vi = j.variable;
            let v: const CheckVariable& = c.variables[vi];
            if v.born >= mark.stamp || (!v.linear && !v.linear_borrow) { continue; }
            var final_s = j.lin_state; var final_e = j.lin_empty; var final_c = j.lin_claim; var final_a = j.lin_at;
            if j.count < exits {
                let js, je, jc, ja = lin_join_state(final_s, final_e, final_c, final_a, j.base_lin_state, j.base_lin_empty, j.base_lin_claim, j.base_lin_at);
                final_s = js; final_e = je; final_c = jc; final_a = ja;
            }
            if final_s != j.base_lin_state || final_e != j.base_lin_empty || final_c != j.base_lin_claim {
                let sym = v.symbol;
                var pslot: i64 = -1;
                if p.nodes[function_node].kind == N_FUNCTION_VALUE && sym >= 0 &&
                   p.symbols[sym].owner == function_node && (p.symbols[sym].flags & S_PARAMETER) != 0 &&
                   (p.symbols[sym].flags & S_MUTABLE) == 0 && v.linear_borrow {
                    pslot = p.symbols[sym].slot;
                }
                if pslot >= 0 || !(sym >= 0 && p.symbols[sym].owner == function_node) {
                    let eid = c.linear_effects.len;
                    c.linear_effects.push(CheckLinearEffect {
                        variable: vi, param_slot: pslot,
                        state: final_s, old_state: j.base_lin_state,
                        empty: final_e, old_empty: j.base_lin_empty,
                        claim: final_c, at: final_a,
                        next: c.linear_effect_heads[function_node],
                    });
                    c.linear_effect_heads[function_node] = eid as i32;
                }
            }
        }
        if c.flow_join.len > ljoin_start { let extra = c.flow_join.len - ljoin_start; c.flow_join.pop_n(extra); }
    }
    if is_coro_res && c.result_type < 0 {
        let ci_id = coro_fn_inst_get(p, function_node);
        if ci_id >= 0 { c.result_type = coro_resume_return_type(p, p.coro.insts[ci_id].yield_type, n_tok); }
        else { c.result_type = TYPE_BOOL; }
    }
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
    c.cur_coro = saved_cur_coro; c.coro_yield_seq = saved_coro_yield_seq;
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
}
recursive fn check_statement(p: Program&, c: Checker&, node: i64) {
    let returning = c.returning; c.returning = false;
    let kind = p.nodes[node].kind;
    if kind == N_VARIABLE { check_variable(p, c, node); }
    else if kind == N_FUNCTION {
        let n_ty = p.nodes[node].type_id; let n_sym = p.nodes[node].symbol;
        if n_ty >= 0 {
            let child = p.nodes[node].scope;
            let frame = c.scopes[child].frame_root;
            if child != frame { c.scopes[frame].inner_keys = ~(0 as u64); }
            c.scopes[child].parent = c.scope;
        }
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
    let pre_vars = c.variables.len;
    let ps_base = c.lin_defer_states.len;
    if c.linear_used {
        for vi in 0..pre_vars { c.lin_defer_states.push(c.variables[vi].lin_state); }
    }
    let ps_end = c.lin_defer_states.len;
    let defer_parent = c.scope;
    c.scopes[defer_parent].has_defer = true;
    if c.scopes[defer_parent].defer_token < 0 { c.scopes[defer_parent].defer_token = n.token; }
    check_enter(c, c.function_node);
    let defer_scope = c.scope;
    let saved_defer_scope = c.in_defer_scope_depth;
    c.in_defer_scope_depth = defer_scope;
    check_push_loop(c, CheckLoop { node: node, scope: defer_parent, function_node: c.function_node, mark: mark });
    c.defer_bodies += 1;
    check_expression(p, c, n.right, TYPE_VOID);
    c.defer_bodies -= 1; c.loop_count -= 1;
    c.in_defer_scope_depth = saved_defer_scope;
    c.scope = defer_parent;
    let cl_base = c.lin_defer_claimed.len;
    if c.linear_used && ps_end > ps_base {
        for vi in 0..pre_vars {
            if c.variables[vi].linear && lin_scope_is_inside(c, defer_parent, c.variables[vi].lin_scope) &&
               ps_base + vi < ps_end && c.lin_defer_states[ps_base + vi] == LS_HELD &&
               c.variables[vi].lin_state == LS_CONSUMED {
                c.lin_defer_claimed.push(vi);
            }
        }
    }
    if c.lin_defer_states.len > ps_base { c.lin_defer_states.resize(ps_base, 0); }
    c.reachable = reachable; c.returning = returning;
    check_flow_undo(c, mark); check_flow_close(c, mark);
    if c.lin_defer_claimed.len > cl_base {
        let serial = c.scopes[c.scope].serial;
        c.scopes[c.scope].linear_claims = true;
        for ci in cl_base..c.lin_defer_claimed.len {
            let vi = c.lin_defer_claimed[ci];
            let v: const CheckVariable& = c.variables[vi];
            lin_set(c, vi, LS_CLAIMED, v.lin_empty, serial, node);
        }
        c.lin_defer_claimed.resize(cl_base, -1);
    }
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
    if condition {
        var message: u8[>..] = []; message.append(check_const_what(c));
        message.append(" requires a scalar or string constant, or supported integer constant expression");
        diagnose(p, n.token, message);
    } else { diagnose(p, n.token, "const for source requires a scalar or string constant or supported integer computation"); }
    return -1;
}
inline fn check_const_what(c: Checker&) -> const u8[:] {
    if c.in_const_assert { return "const assert condition"; }
    return "const if condition";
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
    var message: u8[>..] = []; message.append(check_const_what(c)); message.push(' '); message.append(token_text(p, n.token));
    message.append(" names a "); message.append(kind); message.append(", not a constant");
    diagnose(p, n.token, message); return false;
}
// A same<T1, T2> or holds_linear<T> operand, resolved in this specialization
// and required to be concrete; -1 once diagnosed.
fn check_const_query_type(p: Program&, c: Checker&, query: i64, syntax: i64, what: const u8[:]) -> i64 {
    let errors = p.diagnostics.len; let type_id = check_resolve_type(p, c, syntax);
    if type_id < 0 {
        if p.diagnostics.len == errors {
            var message: u8[>..] = []; message.append(what); message.append(" requires valid types");
            diagnose(p, p.nodes[query].token, message);
        }
        return -1;
    }
    if check_has_generic(p, type_id, 0) {
        var prefix: u8[>..] = []; prefix.append(what); prefix.append(" requires concrete types, got ");
        diag_type_err(p, p.nodes[query].token, prefix, type_id, "");
        return -1;
    }
    return type_id;
}
// A query's value (upstream ConstQueryValue): has_default<A> is whether A's
// field declaration has a written default, which is not evaluated; same<T1,
// T2> compares two types by the checker's type identity; holds_linear<T> is
// whether T carries or contains a linear obligation. 1 true, 0 false, -1 once
// diagnosed.
fn check_const_query(p: Program&, c: Checker&, node: i64, query: i64) -> i64 {
    let argument = p.nodes[node].first; let a = p.nodes[argument];
    if query == 1 {
        if a.kind != N_MEMBER || a.aux < 0 {
            var message: u8[>..] = []; message.append("has_default<"); message.append(token_text(p, a.token));
            message.append("> requires "); message.append(token_text(p, a.token)); message.append(" to be a fields<T> accessor binding in scope");
            diagnose(p, a.token, message); return -1;
        }
        let field, _ = check_find_member(p, c, p.types[a.aux].first, a.token, true);
        if field >= 0 {
            if p.nodes[field].right >= 0 { return 1; }
            return 0;
        }
        diagnose(p, a.token, "internal: has_default of an unknown field"); return -1;
    }
    if query == 3 {
        let target = check_const_query_type(p, c, node, argument, "holds_linear"); if target < 0 { return -1; }
        var cur = target;
        while cur >= 0 && p.types[cur].kind == TY_ARRAY { cur = p.types[cur].element; }
        if cur >= 0 && p.types[cur].kind == TY_STRUCT { check_layout_nominal(p, c, cur); }
        if p.types[target].kind != TY_FN && type_holds_linear(p, target) { return 1; }
        return 0;
    }
    let left = check_const_query_type(p, c, node, argument, "same"); if left < 0 { return -1; }
    let right = check_const_query_type(p, c, node, a.next, "same"); if right < 0 { return -1; }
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
        if !a.valid || !b.valid {
            var message: u8[>..] = []; message.append(check_const_what(c));
            message.append(" requires a scalar or string constant, or supported integer constant expression");
            diagnose(p, n.token, message); return -1;
        }
        let st, type_id = check_unify_const_int_pair(p, c, n.left, n.right, a, b, true);
        if st == -1 {
            diagnose(p, n.token, "constant operands have no common type (one is above i64.max, the other negative)"); return -1;
        } else if st == -2 {
            let constant = if b.literal { b } else { a };
            var message: u8[>..] = []; message.append("constant "); message.format(constant.value); message.append(" does not fit "); render_type_name(p, type_id, message);
            diagnose(p, n.token, message); return -1;
        } else if st == -3 {
            var message: u8[>..] = []; message.append("operands of "); message.append(token_text(p, n.token)); message.append(" have no common type: ");
            render_type_name(p, a.type_id, message); message.append(" and "); render_type_name(p, b.type_id, message);
            message.append(" (convert one with `as`)"); diagnose(p, n.token, message); return -1;
        }
        if check_unsigned(type_id) {
            let x = a.value as! u64; let y = b.value as! u64;
            if x < y { order = -1; } else if x > y { order = 1; }
        } else if a.value < b.value { order = -1; } else if a.value > b.value { order = 1; }
    } else if lk == 2 || rk == 2 {
        if lk > 2 || rk > 2 {
            var other = lk; if lk == 2 { other = rk; }
            var message: u8[>..] = []; message.append(check_const_what(c)); message.append(" compares a float with "); message.append(check_const_kind_name(other));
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
            var message: u8[>..] = []; message.append(check_const_what(c)); message.append(" compares "); message.append(check_const_kind_name(lk));
            message.append(" with "); message.append(check_const_kind_name(rk)); diagnose(p, n.token, message); return -1;
        }
        if op != T_EQ && op != T_NEQ {
            var message: u8[>..] = [];
            if lk == 3 { message.append("bool constants compare with == and != only in a "); }
            else { message.append("string constants compare with == and != only in a "); }
            message.append(check_const_what(c));
            diagnose(p, n.token, message);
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
        var message: u8[>..] = []; message.append(check_const_what(c)); message.append(" requires a bool, not "); message.append(check_const_kind_name(kind)); message.append(": ");
        check_const_condition_text(p, node, message); diagnose(p, n.token, message); return -1;
    }
    var message: u8[>..] = []; message.append(check_const_what(c)); message.append(" requires a constant: "); check_const_condition_text(p, node, message); message.append(" is not one");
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
    if p.nodes[node].kind == N_CONST_ASSERT {
        let was_assert = c.in_const_assert;
        c.in_const_assert = true;
        let value = check_const_condition(p, c, p.nodes[node].left);
        c.in_const_assert = was_assert;
        if value == 0 {
            let msg_node = p.nodes[node].right;
            if msg_node >= 0 && p.nodes[msg_node].kind == N_STRING {
                let tok = p.tokens[p.nodes[msg_node].token];
                diagnose(p, p.nodes[node].token, p.text[tok.text_start..tok.text_start + tok.text_len]);
            } else {
                diagnose(p, p.nodes[node].token, "const assert failed");
            }
        }
        p.nodes[node] = Node { kind: N_BLOCK as i32, token: p.nodes[node].token, next: next };
        if value < 0 { return -1; }
        return check_expression(p, c, node, expected);
    }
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
// =========================================================================
// §7.16 Stackless coroutines (coro fn, yield, resume, result; upstream v2026.6)
// =========================================================================

inline fn coro_path_push(c: Checker&, node: i64, idx: i64, pos: i64) -> i64 {
    if c.cur_coro < 0 { return -1; }
    let saved = c.coro_path.len;
    c.coro_path.push(CoroPathEntry { node: node as i32, idx: idx as i32, pos: pos as i32, fn_node: c.function_node as i32 });
    return saved;
}
inline fn coro_path_pop(c: Checker&, saved: i64) {
    if saved >= 0 && c.coro_path.len > saved { c.coro_path.resize(saved, CoroPathEntry {}); }
}

recursive fn coro_holds_frame_walk(p: Program&, ty: i64, stamp: i64) -> bool {
    if ty < 0 { return false; }
    if p.type_scan_marks[ty] == stamp { return false; }
    p.type_scan_marks[ty] = stamp;
    let kind = p.types[ty].kind;
    if p.types[ty].coro_inst >= 0 || p.types[ty].has_frame { return true; }
    if kind == TY_ARRAY { return coro_holds_frame_walk(p, p.types[ty].element, stamp); }
    if kind == TY_STRUCT || kind == TY_ENUM {
        let decl = p.types[ty].declaration;
        if decl >= 0 && p.nodes[decl].kind == N_STRUCT && (p.nodes[decl].flags & F_CORO) != 0 { return true; }
        var part = p.types[ty].first;
        while part >= 0 {
            if (p.nodes[part].flags & F_PAD) == 0 && coro_holds_frame_walk(p, p.nodes[part].type_id, stamp) { return true; }
            part = p.nodes[part].next;
        }
    }
    return false;
}
fn coro_holds_frame(p: Program&, ty: i64) -> bool {
    if ty < 0 { return false; }
    if p.types[ty].coro_inst >= 0 || p.types[ty].has_frame { return true; }
    let kind = p.types[ty].kind;
    if kind != TY_ARRAY && kind != TY_STRUCT && kind != TY_ENUM { return false; }
    p.type_scan_stamp += 1; let stamp = p.type_scan_stamp;
    if p.type_scan_marks.len < p.types.len { p.type_scan_marks.resize(p.types.len, 0); }
    return coro_holds_frame_walk(p, ty, stamp);
}

fn coro_invalidate_type_props(p: Program&, ty: i64) {
    if ty < 0 { return; }
    let base = ty * 8;
    if base + 8 <= p.type_properties.len {
        for k in 0..8 { p.type_properties[base + k] = 0; }
    }
    p.types[ty].codegen_memo = 0;
}

recursive fn coro_clone_syntax(p: Program&, node: i64) -> i64 {
    if node < 0 { return -1; }
    let orig = p.nodes[node];
    let id = p.nodes.len;
    p.nodes.push(Node {
        integer: orig.integer,
        flags: orig.flags & ~(F_CHECKED | F_REACHABLE | F_HAS_EXTRA | F_CORO_SETTLED),
        kind: orig.kind, token: orig.token,
        type_id: -1, symbol: -1,
        scope: -1, aux: if orig.kind == N_YIELD { -1 } else { orig.aux },
    });
    var ch = orig.first as i64;
    while ch >= 0 {
        append_child(p, id, coro_clone_syntax(p, ch));
        ch = p.nodes[ch].next as i64;
    }
    if orig.left >= 0 {
        let nl = coro_clone_syntax(p, orig.left);
        p.nodes[id].left = nl as i32;
        if orig.kind == N_FUNCTION || orig.kind == N_FUNCTION_VALUE || orig.kind == N_TYPE_FN || orig.kind == N_CONST_FOR {
            var old = p.nodes[orig.left].next as i64; var prev = nl;
            while old >= 0 {
                let cp = coro_clone_syntax(p, old); p.nodes[prev].next = cp as i32; prev = cp;
                old = p.nodes[old].next as i64;
            }
        }
    }
    if orig.right >= 0 {
        let nr = coro_clone_syntax(p, orig.right);
        p.nodes[id].right = nr as i32;
        if orig.kind == N_VARIABLE {
            var old = p.nodes[orig.right].next as i64; var prev = nr;
            while old >= 0 {
                let cp = coro_clone_syntax(p, old); p.nodes[prev].next = cp as i32; prev = cp;
                old = p.nodes[old].next as i64;
            }
        }
    }
    if orig.third >= 0 {
        let nt = coro_clone_syntax(p, orig.third);
        p.nodes[id].third = nt as i32;
        if orig.kind == N_FUNCTION || orig.kind == N_STRUCT || orig.kind == N_ENUM || orig.kind == N_ALIAS {
            var old = p.nodes[orig.third].next as i64; var prev = nt;
            while old >= 0 {
                let cp = coro_clone_syntax(p, old); p.nodes[prev].next = cp as i32; prev = cp;
                old = p.nodes[old].next as i64;
            }
        }
    }
    return id;
}

fn coro_ident(p: Program&, tok: i64, sym: i64) -> i64 {
    let id = new_node(p, N_NAME, tok);
    p.nodes[id].symbol = sym as i32;
    p.nodes[id].aux = 1;
    p.nodes[id].integer = tok;
    return id;
}
fn coro_state_field(p: Program&, tok: i64, frame_sym: i64, field_name: const u8[:]) -> i64 {
    let ftok = p.symbols[frame_sym].name_token;
    let fid = coro_ident(p, ftok, frame_sym);
    let ctok = coro_synth_ident(p, tok, "coro#");
    let m1 = new_node(p, N_MEMBER, ctok); p.nodes[m1].left = fid as i32;
    let stok = coro_synth_ident(p, tok, field_name);
    let m2 = new_node(p, N_MEMBER, stok); p.nodes[m2].left = m1 as i32;
    return m2;
}
fn coro_frame_field(p: Program&, tok: i64, frame_sym: i64, field_tok: i64) -> i64 {
    let ftok = p.symbols[frame_sym].name_token;
    let fid = coro_ident(p, ftok, frame_sym);
    let m = new_node(p, N_MEMBER, field_tok); p.nodes[m].left = fid as i32;
    return m;
}
fn coro_resume_return_type(p: Program&, yield_ty: i64, tok: i64) -> i64 {
    if yield_ty < 0 { return TYPE_BOOL; }
    let a0 = new_node(p, N_TYPE_ARG, tok); p.nodes[a0].type_id = yield_ty as i32;
    let a1 = new_node(p, N_TYPE_ARG, tok); p.nodes[a1].type_id = TYPE_BOOL as i32;
    p.nodes[a0].next = a1 as i32;
    return check_tuple(p, a0);
}

fn coro_add_state_field(p: Program&, inst_id: i64, name: const u8[:], field_ty: i64) -> i64 {
    let state_struct = p.coro.insts[inst_id].state_struct as i64;
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let base_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let ftok = coro_synth_ident(p, base_tok, name);
    let fld = new_node(p, N_FIELD, ftok);
    p.nodes[fld].type_id = field_ty as i32;
    var idx = 0; var cur = p.nodes[state_struct].first;
    while cur >= 0 { idx += 1; cur = p.nodes[cur].next; }
    append_child(p, state_struct, fld);
    let st_ty = p.coro.insts[inst_id].state_type as i64;
    p.types[st_ty].first = p.nodes[state_struct].first;
    return idx;
}

recursive fn coro_layout_resolve_global(p: Program&, c: Checker&, sym: i64, use_tok: i64) {
    let s = p.symbols[sym];
    if s.node < 0 || p.nodes[s.node].kind != N_VARIABLE { return; }
    if s.type_id >= 0 { return; }
    let gnode = s.node;
    if p.nodes[gnode].left < 0 {
        var gmsg: u8[>..] = [];
        gmsg.append("global `"); gmsg.append(token_text(p, use_tok));
        gmsg.append("` has no type annotation yet (which is before the declaration of ");
        gmsg.append(token_text(p, use_tok)); gmsg.append("): give it a type annotation");
        diagnose(p, use_tok, gmsg);
        return;
    }
    let vi = check_variable_index(c, sym);
    var old_a = false; var old_ma = false; var old_gi = false; var old_nar: i64 = -1;
    if vi >= 0 {
        old_a = c.variables[vi].assigned; old_ma = c.variables[vi].maybeassigned;
        old_gi = c.variables[vi].global_initialized; old_nar = c.variables[vi].narrowed;
    }
    c.coro_glob_saves.push(CoroGlobalSave {
        sym: sym as i32, vi: vi as i32, type_id: s.type_id as i32,
        assigned: old_a, maybeassigned: old_ma, global_initialized: old_gi, narrowed: old_nar as i32,
    });
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = s.scope; c.function_node = -1;
    let syn_copy = coro_clone_syntax(p, p.nodes[gnode].left);
    var gty = check_value_annotation(p, c, syn_copy, check_resolve_type(p, c, syn_copy));
    if (p.nodes[gnode].flags & F_CONST) != 0 && gty >= 0 { gty = check_const_type(p, gty); }
    c.scope = saved_scope; c.function_node = saved_fn;
    p.symbols[sym].type_id = gty;
    if vi >= 0 && gty >= 0 {
        c.variables[vi].assigned = true; c.variables[vi].maybeassigned = true;
        c.variables[vi].global_initialized = true; c.variables[vi].narrowed = -1;
    }
}

fn coro_begin_frame_inst(p: Program&, c: Checker&, frame_ty: i64, declaration: i64) -> i64 {
    let existing = p.types[frame_ty].coro_inst as i64;
    if existing >= 0 { return existing; }
    let decl_id = p.nodes[declaration].aux as i64;
    let base_tok = p.nodes[declaration].token as i64;
    var sname: u8[>..] = []; sname.append(token_text(p, base_tok)); sname.append("#state");
    let st_tok = coro_synth_ident(p, base_tok, sname[..]);
    let state_struct = new_node(p, N_STRUCT, st_tok);
    p.nodes[state_struct].scope = p.nodes[declaration].scope;
    let inst_id = p.coro.insts.len;
    let state_ty = add_type(p, Type {
        kind: TY_STRUCT, declaration: state_struct, first: -1,
        name_token: st_tok, size: 1, align: 1,
        coro_inst: inst_id as i32, is_coro_state: true,
    });
    p.nodes[state_struct].type_id = state_ty as i32;
    let st_sym = p.symbols.len;
    p.symbols.push(Symbol { name_token: st_tok, type_id: state_ty, node: state_struct, scope: -2, flags: S_TYPE, owner: -1 });
    p.nodes[state_struct].symbol = st_sym as i32;

    p.coro.insts.push(CoroInst {
        decl: decl_id as i32,
        frame_type: frame_ty as i32,
        state_type: state_ty as i32,
        state_struct: state_struct as i32,
        layout_state: 0,
    });
    p.types[frame_ty].coro_inst = inst_id as i32;
    p.types[frame_ty].has_frame = true;
    coro_add_state_field(p, inst_id, "tag#", TYPE_U8);
    c.coro_pending.push(inst_id as i32);
    return inst_id;
}

fn coro_validate_header_type(p: Program&, fn_tok: i64, ty: i64, what: const u8[:], param_tok: i64 = -1) {
    if ty < 0 { return; }
    let at_tok = if param_tok >= 0 { param_tok } else { fn_tok };
    if p.types[ty].kind == TY_VOID {
        diagnose(p, at_tok, "coroutine signature type cannot be void");
        return;
    }
    if p.types[ty].kind == TY_REF && p.types[ty].length_storage >= 0 && p.types[ty].pool < 0 {
        var msg: u8[>..] = [];
        msg.append("coro fn "); msg.append(token_text(p, fn_tok));
        msg.append("'s "); msg.append(what);
        msg.append(" cannot be a self-relative reference: it is a value, which is never relative (§3.9)");
        diagnose(p, at_tok, msg);
    }
    if check_size_class(p, ty, 0) != 0 {
        var msg: u8[>..] = [];
        if param_tok >= 0 {
            msg.append("parameter "); msg.append(token_text(p, param_tok));
            msg.append(" of coro fn "); msg.append(token_text(p, fn_tok));
            msg.append(" is "); diag_append_type(p, ty, msg);
            msg.append(", which is not fixed-size: a coroutine's frame holds its parameters");
        } else {
            msg.append("coro fn "); msg.append(token_text(p, fn_tok));
            msg.append("'s "); msg.append(what); msg.append(" is "); diag_append_type(p, ty, msg);
            msg.append(", which is not fixed-size: a coroutine hands over and keeps fixed-size values only");
        }
        diagnose(p, at_tok, msg);
    }
    if type_holds_linear(p, ty) {
        var msg: u8[>..] = [];
        if param_tok >= 0 {
            msg.append("parameter "); msg.append(token_text(p, param_tok));
            msg.append(" of coro fn "); msg.append(token_text(p, fn_tok));
            msg.append(" holds a linear value: a coroutine's frame cannot hold an obligation");
        } else {
            msg.append("coro fn "); msg.append(token_text(p, fn_tok));
            msg.append("'s "); msg.append(what); msg.append(" "); diag_append_type(p, ty, msg);
            msg.append(" holds a linear value, which a coroutine does not pass");
        }
        diagnose(p, at_tok, msg);
    }
    if check_type_property(p, ty, 6) != 0 {
        var msg: u8[>..] = [];
        msg.append("coro fn "); msg.append(token_text(p, fn_tok));
        msg.append("'s "); msg.append(what); msg.append(" "); diag_append_type(p, ty, msg);
        msg.append(" holds self-relative references, which a copy does not keep (§3.9)");
        diagnose(p, at_tok, msg);
    }
}

recursive fn coro_signature(p: Program&, c: Checker&, inst_id: i64) {
    if p.coro.insts[inst_id].sig_known { return; }
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let decl = p.coro.decls[decl_id];
    let fn_node = decl.fn_node as i64;
    let fn_tok = p.nodes[fn_node].token as i64;
    let frame_ty = p.coro.insts[inst_id].frame_type as i64;
    let frame_decl = p.types[frame_ty].declaration;
    let saved_scope = c.scope; let saved_fn = c.function_node;
    c.scope = p.nodes[frame_decl].scope; c.function_node = -1;
    if decl.yield_type_node >= 0 {
        let yc = coro_clone_syntax(p, decl.yield_type_node);
        let yty = check_resolve_type(p, c, yc);
        coro_validate_header_type(p, fn_tok, yty, "yield type");
        p.coro.insts[inst_id].yield_type = yty as i32;
    }
    if decl.resume_type_node >= 0 {
        let rc = coro_clone_syntax(p, decl.resume_type_node);
        let rty = check_resolve_type(p, c, rc);
        coro_validate_header_type(p, fn_tok, rty, "resume type");
        p.coro.insts[inst_id].resume_type = rty as i32;
    }
    let rstart = p.coro.results.len;
    var rlen = 0;
    var rt = p.nodes[fn_node].left as i64;
    while rt >= 0 {
        let rtc = coro_clone_syntax(p, rt);
        let rty = check_resolve_type(p, c, rtc);
        coro_validate_header_type(p, fn_tok, rty, "result");
        p.coro.results.push(rty as i32);
        rlen += 1;
        rt = p.nodes[rt].next as i64;
    }
    p.coro.insts[inst_id].results_start = rstart as i32;
    p.coro.insts[inst_id].results_len = rlen as i32;
    p.coro.insts[inst_id].sig_known = true;
    c.scope = saved_scope; c.function_node = saved_fn;
}

recursive fn coro_layout_frame(p: Program&, c: Checker&, type_id: i64, declaration: i64) {
    let inst_id = coro_begin_frame_inst(p, c, type_id, declaration);
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let fn_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let state_ty = p.coro.insts[inst_id].state_type as i64;
    let parent_scope = c.scope;
    var owner_fn = -1;
    if parent_scope >= 0 { owner_fn = c.scopes[parent_scope].function_node; }
    check_enter(c, owner_fn);
    let field_scope = c.scope;
    c.scope = parent_scope;
    var field = p.nodes[declaration].first;
    var size: i64 = 0;
    var index: i64 = 0;
    while field >= 0 {
        let fn_n = p.nodes[field];
        if (fn_n.flags & F_HIDDEN) != 0 {
            p.nodes[field].type_id = state_ty as i32;
            p.nodes[field].integer = size;
            let fsym = check_declare(p, c, field, field_scope);
            p.nodes[field].scope = parent_scope as i32;
            p.symbols[fsym].type_id = state_ty; p.symbols[fsym].owner = declaration;
            p.symbols[fsym].offset = size; p.symbols[fsym].index = index;
            index += 1;
        } else {
            let ty = check_resolve_type(p, c, fn_n.left);
            p.nodes[field].type_id = ty as i32;
            if ty >= 0 && (p.types[ty].kind == TY_STRUCT || p.types[ty].kind == TY_ENUM) {
                check_layout_nominal(p, c, ty);
            }
            if ty >= 0 && p.types[ty].kind == TY_ARRAY && p.types[ty].size < 0 {
                check_layout_deferred_array(p, c, ty, fn_n.token);
            }
            coro_validate_header_type(p, fn_tok, ty, "parameter", fn_n.token);
            p.nodes[field].integer = size;
            let fsym = check_declare(p, c, field, field_scope);
            p.nodes[field].scope = parent_scope as i32;
            p.symbols[fsym].type_id = ty; p.symbols[fsym].owner = declaration;
            p.symbols[fsym].offset = size; p.symbols[fsym].index = index;
            if ty >= 0 && p.types[ty].size > 0 { size += p.types[ty].size; }
            index += 1;
        }
        field = fn_n.next;
    }
    p.types[type_id].first = p.nodes[declaration].first;
    p.types[type_id].size = if size == 0 { 1 } else { size };
    p.types[type_id].align = 1;
    p.types[type_id].has_frame = true;
    // Mark frame struct F_CHECKED before settling so frame#.param and frame#.coro#
    // resolve cleanly during SettleFrame; final frame size is updated once settled.
    p.nodes[declaration].flags |= F_CHECKED;
    coro_settle_frame(p, c, inst_id, fn_tok);
}

fn coro_build_prologue(p: Program&, c: Checker&, resume_copy: i64, inst_id: i64) {
    let body = p.nodes[resume_copy].right as i64;
    if body < 0 { return; }
    let frame_ty = p.coro.insts[inst_id].frame_type as i64;
    let frame_decl = p.types[frame_ty].declaration;
    let base_tok = p.nodes[resume_copy].token as i64;
    let frame_param = p.nodes[resume_copy].first as i64;
    let frame_tok = p.nodes[frame_param].token as i64;
    let orig_first = p.nodes[body].first as i64;
    let orig_last = p.nodes[body].last as i64;
    let orig_tail = (p.nodes[body].flags & F_TAIL) != 0;
    var pfirst: i64 = -1; var plast: i64 = -1;
    var pcount: i64 = 0;
    var fld = p.nodes[frame_decl].first as i64;
    while fld >= 0 {
        let fn_n = p.nodes[fld];
        if (fn_n.flags & (F_PAD | F_HIDDEN)) == 0 {
            let vd = new_node(p, N_VARIABLE, fn_n.token);
            let is_var = (fn_n.flags & F_CONST) == 0;
            p.nodes[vd].flags = F_SYNTHETIC | F_CORO | (if is_var { F_VAR } else { 0 });
            p.nodes[vd].aux = pcount as i32;
            let loaded_ty = check_loaded_type(p, fn_n.type_id);
            if loaded_ty >= 0 { p.nodes[vd].left = operation_type(p, loaded_ty, fn_n.token) as i32; }
            let fref = new_node(p, N_NAME, frame_tok); p.nodes[fref].integer = frame_tok; p.nodes[fref].aux = 1;
            let mem = new_node(p, N_MEMBER, fn_n.token); p.nodes[mem].left = fref as i32;
            p.nodes[vd].right = mem as i32;
            if pfirst < 0 { pfirst = vd; } else { p.nodes[plast].next = vd as i32; }
            plast = vd;
            pcount += 1;
        }
        fld = fn_n.next as i64;
    }
    p.coro.insts[inst_id].prologue_stmts = pcount as i32;
    if pfirst >= 0 {
        p.nodes[plast].next = orig_first as i32;
        p.nodes[body].first = pfirst as i32;
        if orig_last < 0 { p.nodes[body].last = plast as i32; }
    }
    // Convert non-valueless tail expression into explicit return when coroutine declares results.
    if orig_tail && orig_last >= 0 {
        p.nodes[body].flags &= ~F_TAIL;
        p.nodes[orig_last].flags &= ~F_TAIL;
        let lk = p.nodes[orig_last].kind;
        if p.coro.insts[inst_id].results_len > 0 && lk != N_RETURN && lk != N_BREAK && lk != N_CONTINUE && lk != N_FOR && lk != N_WHILE && !(lk == N_IF && p.nodes[orig_last].third < 0) {
            let tail_copy = p.nodes.len;
            var tc = p.nodes[orig_last]; tc.next = -1;
            p.nodes.push(tc);
            node_copy_extra(p, tail_copy, orig_last, tc.flags);
            p.nodes[orig_last] = Node {
                kind: N_RETURN as i32, token: tc.token,
                first: tail_copy as i32, last: tail_copy as i32,
            };
        }
    }
    // Append implicit trailing return so falling off the end finishes the coroutine
    // (or diagnoses missing result when results_len > 0).
    let end_ret = new_node(p, N_RETURN, base_tok);
    p.nodes[end_ret].flags = F_IMPLICIT_RETURN;
    append_child(p, body, end_ret);
}

fn coro_finalize_state_layout(p: Program&, c: Checker&, inst_id: i64) {
    let state_struct = p.coro.insts[inst_id].state_struct as i64;
    let state_ty = p.coro.insts[inst_id].state_type as i64;
    let frame_ty = p.coro.insts[inst_id].frame_type as i64;
    let frame_decl = p.types[frame_ty].declaration;
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let fn_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let ycount = p.coro.insts[inst_id].yield_count as i64;
    if ycount + CORO_TAG_YIELD > 255 {
        let tag_fld = p.nodes[state_struct].first;
        if tag_fld >= 0 { p.nodes[tag_fld].type_id = TYPE_U16 as i32; }
        if ycount + CORO_TAG_YIELD > 65535 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, fn_tok));
            msg.append(" has more yields than its frame's tag counts");
            diagnose(p, fn_tok, msg);
        }
    }
    let saved_scope = c.scope;
    c.scope = p.nodes[frame_decl].scope;
    check_enter(c, -1);
    let field_scope = c.scope;
    c.scope = saved_scope;
    var fld = p.nodes[state_struct].first;
    var offset: i64 = 0; var idx: i64 = 0;
    var has_f = false;
    while fld >= 0 {
        let fty = p.nodes[fld].type_id as i64;
        p.nodes[fld].integer = offset;
        let sym = if p.nodes[fld].symbol >= 0 { p.nodes[fld].symbol as i64 } else { check_declare(p, c, fld, field_scope) };
        p.symbols[sym].type_id = fty; p.symbols[sym].owner = state_struct;
        p.symbols[sym].offset = offset; p.symbols[sym].index = idx;
        if fty >= 0 {
            if coro_holds_frame(p, fty) { has_f = true; }
            if p.types[fty].size > 0 { offset += p.types[fty].size; }
        }
        idx += 1;
        fld = p.nodes[fld].next;
    }
    if offset == 0 { offset = 1; }
    p.types[state_ty].first = p.nodes[state_struct].first;
    p.types[state_ty].size = offset;
    p.types[state_ty].align = 1;
    p.types[state_ty].has_frame = has_f;
    p.nodes[state_struct].flags |= F_CHECKED;
    // Update frame_type total size = param_bytes + state_size.
    var param_bytes: i64 = 0;
    var ff = p.nodes[frame_decl].first;
    while ff >= 0 {
        if (p.nodes[ff].flags & F_HIDDEN) != 0 {
            param_bytes = p.nodes[ff].integer;
            break;
        }
        ff = p.nodes[ff].next;
    }
    var total = param_bytes + offset;
    if total == 0 { total = 1; }
    p.types[frame_ty].size = total;
    p.types[frame_ty].align = 1;
    coro_invalidate_type_props(p, state_ty);
    coro_invalidate_type_props(p, frame_ty);
}

recursive fn coro_settle_frame(p: Program&, c: Checker&, inst_id: i64, at_tok: i64) {
    let st = p.coro.insts[inst_id].layout_state;
    if st == 2 || st == 1 || st == 3 { return; }
    p.coro.insts[inst_id].layout_state = 1;
    if at_tok >= 0 { p.coro.insts[inst_id].need_token = at_tok as i32; }

    // Save LayoutRoot state.
    let saved_scope = c.scope; let saved_fn = c.function_node; let saved_res = c.result_type;
    let saved_slot = c.next_slot; let saved_reach = c.reachable; let saved_rets = c.returns;
    let saved_retg = c.returning; let saved_tup = c.tuple_context; let saved_defb = c.default_body;
    let saved_db = c.defer_bodies; let saved_dsd = c.in_defer_scope_depth;
    let saved_bn = c.block_node; let saved_bs = c.block_stmt; let saved_md = c.multidest_node;
    let saved_rr = c.root_record; let saved_pb = c.path_base; let saved_ig = c.initializing_globals;
    let saved_tbd = c.type_build_depth; let saved_tc = c.type_chain; let saved_ti = c.type_indirections;
    let saved_its = c.implicit_type_scope; let saved_df = c.default_fields;
    let saved_lc = c.literal_comparison; let saved_rref = c.render_reference;
    let saved_cur_coro = c.cur_coro; let saved_clc = c.coro_layout_check;
    let saved_csc = c.coro_slot_count; let saved_crn = c.coro_ret_next;
    let saved_cys = c.coro_yield_seq;
    let saved_cp_len = c.coro_path.len;
    let saved_cb_len = c.coro_blk_nodes.len;
    let saved_gs_len = c.coro_glob_saves.len;
    let saved_fs = c.flow_stamp;
    let saved_checking_count = c.checking_count;
    let sc_base = c.coro_save_checking.len;
    for i in 0..saved_checking_count { c.coro_save_checking.push(c.checking[i]); }
    let saved_loop_count = c.loop_count;
    let sl_base = c.coro_save_loops.len;
    for i in 0..saved_loop_count { c.coro_save_loops.push(c.loop_stack[i]); }
    let sp_base = c.coro_save_pointees.len;
    for pt in c.pointees { c.coro_save_pointees.push(pt); }
    let scy_base = c.coro_save_cy.len;
    for cy in c.coro_checked_yields { c.coro_save_cy.push(cy); }
    // Save narrowed variables and clear them in LayoutRoot so globals aren't prematurely narrowed.
    let sn_base = c.coro_save_nar_vi.len;
    for ni in 0..c.narrowed_count {
        let vi = c.narrowed_variables[ni];
        if c.variables[vi].narrowed >= 0 {
            c.coro_save_nar_vi.push(vi); c.coro_save_nar_ty.push(c.variables[vi].narrowed);
            c.variables[vi].narrowed = -1;
        }
    }
    let saved_nar_cnt = c.narrowed_count;

    c.layout_depth += 1;
    c.function_node = -1; c.result_type = -1; c.next_slot = 0; c.reachable = true; c.returns = false;
    c.returning = false; c.tuple_context = false; c.default_body = false;
    c.defer_bodies = 0; c.in_defer_scope_depth = -1;
    c.block_node = -1; c.block_stmt = -1; c.multidest_node = -1;
    c.root_record = -1; c.path_base = false; c.initializing_globals = false;
    c.type_build_depth = 0; c.type_chain = -1; c.type_indirections = 0;
    c.implicit_type_scope = -1; c.default_fields = CheckList {};
    c.literal_comparison = false; c.render_reference = false;
    c.checking_count = 0; c.loop_count = 0; c.flow_stamp = -1; c.narrowed_count = 0;
    c.pointees.clear(); c.coro_checked_yields.clear(); c.coro_ret_next = -1;

    coro_signature(p, c, inst_id);
    let rstart = p.coro.insts[inst_id].results_start as i64;
    let rlen = p.coro.insts[inst_id].results_len as i64;
    for ri in 0..rlen {
        var rname: u8[>..] = []; rname.append("result#"); rname.format(ri);
        coro_add_state_field(p, inst_id, rname[..], p.coro.results[rstart + ri] as i64);
    }
    p.coro.insts[inst_id].first_slot = (1 + rlen) as i32;

    // Declare initial state fields (tag#, result#i) so frame#.coro#.result#i resolves during layout check.
    let state_struct = p.coro.insts[inst_id].state_struct as i64;
    let frame_ty = p.coro.insts[inst_id].frame_type as i64;
    let frame_decl = p.types[frame_ty].declaration;
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let resume_orig = p.coro.decls[decl_id].resume_fn as i64;
    let fn_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let frame_ref_ty = check_type(p, TY_REF, frame_ty, 0, -1, 0);

    // Clone resume_fn for standalone layout check.
    let copy = coro_clone_syntax(p, resume_orig);
    p.nodes[copy].third = -1;
    p.nodes[copy].flags &= ~F_GENERIC;
    p.nodes[copy].flags |= F_CORO_RESUME_FN;
    set_node_origin(p, copy, resume_orig);
    let rsym = p.symbols.len;
    p.symbols.push(Symbol { name_token: p.nodes[copy].token, node: copy, scope: -2, flags: S_FUNCTION, owner: -1 });
    p.nodes[copy].symbol = rsym as i32;

    // Set concrete parameter types on copy (frame#: F&, optional resumed#: X).
    let fp = p.nodes[copy].first as i64;
    if fp >= 0 {
        p.nodes[fp].type_id = frame_ref_ty as i32;
        let rp = p.nodes[fp].next as i64;
        if rp >= 0 && p.coro.insts[inst_id].resume_type >= 0 {
            p.nodes[rp].type_id = p.coro.insts[inst_id].resume_type;
        }
    }
    // Scope for copy inherits frame_decl's scope (which already has generic T -> concrete bindings!).
    c.scope = p.nodes[frame_decl].scope;
    check_enter(c, copy);
    p.nodes[copy].scope = c.scope as i32;

    coro_fn_inst_set(p, copy, inst_id);
    coro_build_prologue(p, c, copy, inst_id);
    check_prepare_function(p, c, copy);
    if p.coro.insts[inst_id].yield_type >= 0 {
        let rty = coro_resume_return_type(p, p.coro.insts[inst_id].yield_type as i64, fn_tok);
        p.types[p.nodes[copy].type_id].element = rty;
        type_reindex(p, p.nodes[copy].type_id);
    }

    c.cur_coro = inst_id;
    c.coro_layout_check = true;
    c.coro_slot_count = 0;
    c.coro_yield_seq = 0;
    let diag_before = p.diagnostics.len;
    check_function(p, c, copy);
    p.nodes[copy].flags |= F_CORO_SETTLED;
    p.coro.insts[inst_id].resume_node = copy as i32;

    // Restore LayoutRoot state.
    while c.coro_glob_saves.len > saved_gs_len {
        let gs = c.coro_glob_saves.pop();
        p.symbols[gs.sym].type_id = gs.type_id as i64;
        if gs.vi >= 0 {
            c.variables[gs.vi].assigned = gs.assigned;
            c.variables[gs.vi].maybeassigned = gs.maybeassigned;
            c.variables[gs.vi].global_initialized = gs.global_initialized;
            c.variables[gs.vi].narrowed = gs.narrowed as i64;
        }
    }
    c.layout_depth -= 1;
    c.narrowed_count = saved_nar_cnt;
    for i in sn_base..c.coro_save_nar_vi.len { c.variables[c.coro_save_nar_vi[i]].narrowed = c.coro_save_nar_ty[i]; }
    c.coro_save_nar_vi.resize(sn_base); c.coro_save_nar_ty.resize(sn_base);
    c.coro_checked_yields.clear();
    for i in scy_base..c.coro_save_cy.len { c.coro_checked_yields.push(c.coro_save_cy[i]); }
    c.coro_save_cy.resize(scy_base);
    c.pointees.clear();
    for i in sp_base..c.coro_save_pointees.len { c.pointees.push(c.coro_save_pointees[i]); }
    c.coro_save_pointees.resize(sp_base);
    c.checking_count = saved_checking_count;
    for i in 0..saved_checking_count { c.checking[i] = c.coro_save_checking[sc_base + i]; }
    c.coro_save_checking.resize(sc_base);
    c.loop_count = saved_loop_count;
    for i in 0..saved_loop_count { c.loop_stack[i] = c.coro_save_loops[sl_base + i]; }
    c.coro_save_loops.resize(sl_base);
    if c.coro_path.len > saved_cp_len { c.coro_path.resize(saved_cp_len, CoroPathEntry {}); }
    if c.coro_blk_nodes.len > saved_cb_len {
        c.coro_blk_nodes.resize(saved_cb_len, -1);
        c.coro_blk_stmts.resize(saved_cb_len, -1);
        c.coro_blk_scopes.resize(saved_cb_len, -1);
    }
    c.scope = saved_scope; c.function_node = saved_fn; c.result_type = saved_res;
    c.next_slot = saved_slot; c.reachable = saved_reach; c.returns = saved_rets;
    c.returning = saved_retg; c.tuple_context = saved_tup; c.default_body = saved_defb;
    c.defer_bodies = saved_db; c.in_defer_scope_depth = saved_dsd;
    c.block_node = saved_bn; c.block_stmt = saved_bs; c.multidest_node = saved_md;
    c.root_record = saved_rr; c.path_base = saved_pb; c.initializing_globals = saved_ig;
    c.type_build_depth = saved_tbd; c.type_chain = saved_tc; c.type_indirections = saved_ti;
    c.implicit_type_scope = saved_its; c.default_fields = saved_df;
    c.literal_comparison = saved_lc; c.render_reference = saved_rref;
    c.cur_coro = saved_cur_coro; c.coro_layout_check = saved_clc;
    c.coro_slot_count = saved_csc; c.coro_ret_next = saved_crn;
    c.coro_yield_seq = saved_cys; c.flow_stamp = saved_fs;

    coro_finalize_state_layout(p, c, inst_id);
    if p.diagnostics.len > diag_before {
        p.coro.insts[inst_id].layout_state = 3;
    } else {
        p.coro.insts[inst_id].layout_state = 2;
    }
}

fn coro_settle_pending(p: Program&, c: Checker&) {
    while c.coro_pending.len > 0 {
        let inst_id = c.coro_pending.pop() as i64;
        if p.coro.insts[inst_id].layout_state == 0 {
            coro_settle_frame(p, c, inst_id, -1);
        }
    }
}

fn coro_finish_frames(p: Program&, c: Checker&, declarations: i64) {
    coro_settle_pending(p, c);
    // Ensure non-generic user coroutines are checked even if main never instantiates them.
    for di in 0..p.coro.decls.len {
        let decl = p.coro.decls[di];
        let fn_node = decl.fn_node as i64;
        let fst = decl.frame_struct as i64;
        if fn_node < 0 || fst < 0 || library_node(p, fn_node) { continue; }
        if p.nodes[fst].third >= 0 { continue; }
        let fty = p.nodes[fst].type_id as i64;
        if fty >= 0 && (p.nodes[fst].flags & F_CHECKED) == 0 {
            let saved = c.scope; c.scope = p.nodes[fst].scope;
            check_layout_nominal(p, c, fty);
            c.scope = saved;
        }
    }
    for i in 0..p.coro.insts.len {
        if p.coro.insts[i].layout_state == 0 {
            coro_settle_frame(p, c, i, -1);
        }
    }
    // Re-invalidate cached type properties on any aggregate holding a coroutine frame
    // so flatness/refs queries after settling reflect final kept slots.
    for tid in 0..p.types.len {
        if p.types[tid].has_frame || p.types[tid].is_coro_state {
            coro_invalidate_type_props(p, tid);
        }
    }
}

recursive fn coro_check_resume_copy(p: Program&, c: Checker&, copy: i64, token: i64) {
    let fp = p.nodes[copy].first as i64;
    if fp < 0 || p.nodes[fp].type_id < 0 { return; }
    let fref = p.nodes[fp].type_id as i64;
    let fty = if p.types[fref].kind == TY_REF { p.types[fref].element } else { fref };
    let inst_id = p.types[fty].coro_inst as i64;
    if inst_id < 0 { return; }
    coro_fn_inst_set(p, copy, inst_id);
    coro_build_prologue(p, c, copy, inst_id);
    check_prepare_function(p, c, copy);
    let rty = coro_resume_return_type(p, p.coro.insts[inst_id].yield_type as i64, token);
    p.types[p.nodes[copy].type_id].element = rty;
    type_reindex(p, p.nodes[copy].type_id);
    let saved_cc = c.cur_coro; let saved_clc = c.coro_layout_check; let saved_csc = c.coro_slot_count;
    let saved_cys = c.coro_yield_seq;
    c.cur_coro = inst_id; c.coro_layout_check = false; c.coro_slot_count = 0; c.coro_yield_seq = 0;
    check_function(p, c, copy);
    c.cur_coro = saved_cc; c.coro_layout_check = saved_clc; c.coro_slot_count = saved_csc;
    c.coro_yield_seq = saved_cys;
}

fn coro_slot_type(p: Program&, ty: i64) -> i64 {
    if ty < 0 { return ty; }
    let k = p.types[ty].kind;
    if k == TY_REF || k == TY_SLICE { return check_const_type(p, ty); }
    return check_plain_value_type(p, ty);
}

fn coro_alloc_slot(p: Program&, c: Checker&, inst_id: i64, vi: i64, at_tok: i64) -> i64 {
    if c.variables[vi].coro_slot >= 0 { return c.variables[vi].coro_slot as i64; }
    let sym = c.variables[vi].symbol;
    let st = coro_slot_type(p, p.symbols[sym].type_id);
    let k = (p.coro.insts[inst_id].first_slot as i64) + c.coro_slot_count;
    c.coro_slot_count += 1;
    let state_struct = p.coro.insts[inst_id].state_struct as i64;
    if c.coro_layout_check {
        let base_name = token_text(p, p.symbols[sym].name_token);
        var cand: u8[>..] = []; cand.append(base_name);
        var suffix: i64 = 2;
        loop {
            var taken = false;
            var fld = p.nodes[state_struct].first;
            while fld >= 0 {
                if same_bytes(token_text(p, p.nodes[fld].token), cand[..]) { taken = true; break; }
                fld = p.nodes[fld].next;
            }
            if !taken { break; }
            cand.clear(); cand.append(base_name); cand.push('#'); cand.format(suffix);
            suffix += 1;
        }
        let idx = coro_add_state_field(p, inst_id, cand[..], st);
        c.variables[vi].coro_slot = idx as i32;
        return idx;
    }
    var cur = p.nodes[state_struct].first; var idx: i64 = 0;
    while cur >= 0 && idx < k { cur = p.nodes[cur].next; idx += 1; }
    if cur < 0 {
        // If layout check failed earlier, avoid cascading internal errors.
        if p.diagnostics.len == 0 {
            diagnose(p, at_tok, "internal: coroutine frame was laid out without a slot for this kept local");
        }
        return -1;
    }
    c.variables[vi].coro_slot = k as i32;
    return k;
}

fn coro_slot_field_name(p: Program&, inst_id: i64, slot_idx: i64) -> const u8[:] {
    let state_struct = p.coro.insts[inst_id].state_struct as i64;
    var cur = p.nodes[state_struct].first; var idx: i64 = 0;
    while cur >= 0 && idx < slot_idx { cur = p.nodes[cur].next; idx += 1; }
    if cur < 0 { return "tag#"; }
    return token_text(p, p.nodes[cur].token);
}

recursive fn coro_find_temp(p: Program&, node: i64, self_ok: bool = true) -> i64 {
    if node < 0 { return -1; }
    let n: const Node& = p.nodes[node];
    if self_ok && n.type_id >= 0 && p.types[n.type_id].kind != TY_REF &&
       check_size_class(p, n.type_id, 0) > 0 && !check_addressable(p, node) {
        return node;
    }
    if n.kind == N_IF { return coro_find_temp(p, n.left, true); }
    if n.kind == N_MATCH { return coro_find_temp(p, n.left, true); }
    if n.kind == N_BLOCK || n.kind == N_LOOP || n.kind == N_WHILE || n.kind == N_FOR || n.kind == N_FUNCTION_VALUE { return -1; }
    if n.kind == N_BINARY && (n.integer == T_ANDAND || n.integer == T_OROR) { return coro_find_temp(p, n.left, true); }
    var ch = n.first;
    while ch >= 0 {
        let f = coro_find_temp(p, ch, true);
        if f >= 0 { return f; }
        ch = p.nodes[ch].next;
    }
    let fl = coro_find_temp(p, n.left, true); if fl >= 0 { return fl; }
    let fr = coro_find_temp(p, n.right, true); if fr >= 0 { return fr; }
    if n.kind != N_CALL {
        let ft = coro_find_temp(p, n.third, true); if ft >= 0 { return ft; }
    }
    return -1;
}

recursive fn coro_mentions_name(p: Program&, node: i64, name_tok: i64, depth: i64 = 0) -> bool {
    if node < 0 || depth > 96 { return false; }
    let n: const Node& = p.nodes[node];
    if n.kind == N_IMPORT || n.kind == N_STRUCT || n.kind == N_ENUM || n.kind == N_ALIAS { return false; }
    if n.kind == N_NAME && same_name(p, n.token, name_tok) { return true; }
    var ch = n.first;
    while ch >= 0 {
        if coro_mentions_name(p, ch, name_tok, depth + 1) { return true; }
        ch = p.nodes[ch].next;
    }
    if coro_mentions_name(p, n.left, name_tok, depth + 1) { return true; }
    if coro_mentions_name(p, n.right, name_tok, depth + 1) { return true; }
    if n.kind != N_FUNCTION && n.kind != N_STRUCT && n.kind != N_ENUM {
        if coro_mentions_name(p, n.third, name_tok, depth + 1) { return true; }
    }
    return false;
}

fn coro_scope_is_inside(c: Checker&, inner: i64, outer: i64) -> bool {
    var sc = inner;
    while sc >= 0 {
        if sc == outer { return true; }
        sc = c.scopes[sc].parent;
    }
    return false;
}

fn coro_used_after(p: Program&, c: Checker&, sym: i64, fn_node: i64) -> bool {
    let v_scope = p.symbols[sym].scope;
    let name_tok = p.symbols[sym].name_token;
    // 1. Enclosing loops in this coroutine: `for` synthetic ctr/end are always kept,
    // and any variable declared outside/at an enclosing loop used anywhere in the loop is kept.
    var li = c.loop_count - 1;
    while li >= 0 {
        let lp = c.loop_stack[li]; li -= 1;
        if lp.function_node != fn_node { break; }
        if p.nodes[lp.node].kind == N_FOR {
            let fi = coro_for_find(p, lp.node);
            if fi >= 0 {
                let info = p.coro.for_loops[fi];
                if sym == (info.ctr_sym as i64) || sym == (info.end_sym as i64) { return true; }
            }
        }
        if coro_scope_is_inside(c, lp.scope, v_scope) {
            if p.nodes[lp.node].kind == N_FOR {
                let fn_n = p.nodes[lp.node];
                if coro_mentions_name(p, fn_n.left, name_tok) || coro_mentions_name(p, fn_n.right, name_tok) { return true; }
            } else if p.nodes[lp.node].kind == N_WHILE || p.nodes[lp.node].kind == N_LOOP {
                let wn = p.nodes[lp.node];
                if coro_mentions_name(p, wn.left, name_tok) || coro_mentions_name(p, wn.right, name_tok) { return true; }
            }
        }
    }
    // 2. Later operands along the active evaluation path in this coroutine.
    for pi in 0..c.coro_path.len {
        let pe = c.coro_path[pi];
        if (pe.fn_node as i64) != fn_node { continue; }
        let pn = p.nodes[pe.node];
        if pn.kind == N_BINARY && pe.idx == 0 {
            if coro_mentions_name(p, pn.right, name_tok) { return true; }
        } else if pn.kind == N_IF && pe.pos == 0 {
            if coro_mentions_name(p, pn.right, name_tok) || coro_mentions_name(p, pn.third, name_tok) { return true; }
        } else if pn.kind == N_MATCH && pe.pos == 0 {
            var arm = pn.first;
            while arm >= 0 {
                if coro_mentions_name(p, p.nodes[arm].right, name_tok) { return true; }
                arm = p.nodes[arm].next;
            }
        } else if pn.kind == N_WHILE && pe.pos == 0 {
            if coro_mentions_name(p, pn.right, name_tok) { return true; }
        }
    }
    // 3. Remaining return result stores after a yielding return expression (`return yield a, b;`).
    var rn = c.coro_ret_next;
    while rn >= 0 {
        if coro_mentions_name(p, rn, name_tok) { return true; }
        rn = p.nodes[rn].next;
    }
    // 4. Later statements in enclosing blocks of this coroutine whose scope is inside v's scope.
    var bi = c.coro_blk_nodes.len;
    while bi > 0 {
        bi -= 1;
        let bsc = c.coro_blk_scopes[bi] as i64;
        if bsc < 0 || c.scopes[bsc].function_node != fn_node { break; }
        if !coro_scope_is_inside(c, bsc, v_scope) { continue; }
        let cur_stmt = c.coro_blk_stmts[bi] as i64;
        if cur_stmt < 0 { continue; }
        var st = p.nodes[cur_stmt].next as i64;
        while st >= 0 {
            if coro_mentions_name(p, st, name_tok) { return true; }
            st = p.nodes[st].next as i64;
        }
    }
    return false;
}

fn coro_for_vars(p: Program&, c: Checker&, for_node: i64, sequence: bool, elem_ty: i64) {
    let tok = p.nodes[for_node].token as i64;
    let ctr_ty = if !sequence && elem_ty == TYPE_U64 { TYPE_U64 } else { TYPE_I64 };
    let ctok = coro_synth_ident(p, tok, "for#i");
    let cnode = new_node(p, N_BINDING, ctok);
    p.nodes[cnode].flags = F_VAR | F_SYNTHETIC;
    p.nodes[cnode].type_id = ctr_ty as i32;
    let ctr_sym = check_declare(p, c, cnode, c.scope);
    p.symbols[ctr_sym].type_id = ctr_ty;
    let cvi = check_variable_index(c, ctr_sym);
    if cvi >= 0 { check_set_assigned(c, cvi, true, true); }
    var end_sym: i64 = -1;
    if !sequence {
        let etok = coro_synth_ident(p, tok, "for#end");
        let enode = new_node(p, N_BINDING, etok);
        p.nodes[enode].flags = F_VAR | F_SYNTHETIC;
        p.nodes[enode].type_id = ctr_ty as i32;
        end_sym = check_declare(p, c, enode, c.scope);
        p.symbols[end_sym].type_id = ctr_ty;
        let evi = check_variable_index(c, end_sym);
        if evi >= 0 { check_set_assigned(c, evi, true, true); }
    }
    p.coro.for_loops.push(CoroForInfo {
        for_node: for_node as i32, ctr_sym: ctr_sym as i32, end_sym: end_sym as i32,
    });
}

fn coro_for_loop(p: Program&, c: Checker&, fl: i64, y_tok: i64) {
    p.nodes[fl].flags |= F_CORO;
    let iter = p.nodes[fl].left as i64;
    if iter < 0 { return; }
    var seq_ty = p.nodes[iter].type_id as i64;
    while seq_ty >= 0 && p.types[seq_ty].kind == TY_REF { seq_ty = p.types[seq_ty].element; }
    if seq_ty < 0 || (p.types[seq_ty].kind != TY_ARRAY && p.types[seq_ty].kind != TY_SLICE) { return; }
    var path = iter;
    if p.nodes[path].kind == N_UNARY && (p.nodes[path].integer == T_BITAND || p.nodes[path].integer == T_MUL) {
        path = p.nodes[path].left;
    }
    while path >= 0 && p.nodes[path].kind == N_MEMBER {
        path = p.nodes[path].left;
        if path >= 0 && p.nodes[path].kind == N_UNARY && p.nodes[path].integer == T_MUL { path = p.nodes[path].left; }
    }
    if path < 0 || p.nodes[path].kind != N_NAME || p.nodes[path].symbol < 0 {
        var msg: u8[>..] = [];
        msg.append("this yield is in a for loop over ");
        msg.append(token_text(p, p.nodes[iter].token));
        msg.append(", which the loop evaluated once and would have to keep across the suspension (coroutines.md R8): bind the sequence to a `let` before the loop, which then walks it where it lies");
        diagnose(p, y_tok, msg);
    }
    let elem = p.types[seq_ty].element;
    if elem >= 0 && check_size_class(p, elem, 0) != 0 {
        var msg: u8[>..] = [];
        msg.append("this yield is in a for loop over elements that are not fixed-size (");
        diag_append_type(p, elem, msg);
        msg.append("), which the loop walks with a cursor it cannot keep across a suspension (coroutines.md R8)");
        diagnose(p, y_tok, msg);
    }
}

recursive fn coro_check_suspension(p: Program&, c: Checker&, y_node: i64, yi: i64, inst_id: i64) {
    let fn_node = c.function_node;
    let y_tok = p.nodes[y_node].token as i64;
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let coro_name_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let for_call_fn = p.coro.yields[yi].for_call_fn as i64;
    let frame_sym = p.coro.yields[yi].frame_sym as i64;
    let fn_scope = p.nodes[fn_node].scope as i64;

    // R5: no pending defer in any enclosing scope of this coroutine.
    var sc = c.scope;
    while sc >= 0 && c.scopes[sc].function_node == fn_node {
        if c.scopes[sc].has_defer {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            if for_call_fn >= 0 { msg.append(" calls coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token)); msg.append(", which yields,"); }
            else { msg.append(" yields"); }
            msg.append(" while a defer is pending: the block it guards would end in a later resume, or never (coroutines.md R5)");
            diagnose(p, y_tok, msg);
            break;
        }
        if sc == fn_scope { break; }
        sc = c.scopes[sc].parent;
    }

    // R1: no nonfixed local in scope, and no held linear local in scope.
    let vbase = if fn_scope >= 0 { c.scopes[fn_scope].var_base } else { 0 };
    for vi in vbase..c.variables.len {
        let sym = c.variables[vi].symbol;
        if sym < 0 || p.symbols[sym].owner != fn_node { continue; }
        if !coro_scope_is_inside(c, c.scope, p.symbols[sym].scope) { continue; }
        if (p.symbols[sym].flags & S_PARAMETER) != 0 { continue; }
        let vty = p.symbols[sym].type_id;
        if vty < 0 { continue; }
        if check_size_class(p, vty, 0) != 0 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            msg.append(" yields while non-fixed-size local "); msg.append(token_text(p, p.symbols[sym].name_token));
            msg.append(" is in scope: a suspended coroutine keeps no data stack (coroutines.md R1)");
            diagnose(p, y_tok, msg);
        }
        if c.variables[vi].linear && c.variables[vi].lin_state != LS_CONSUMED && c.variables[vi].lin_state != LS_EMPTY {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            if for_call_fn >= 0 { msg.append(" calls coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token)); msg.append(", which yields,"); }
            else { msg.append(" yields"); }
            msg.append(" while "); msg.append(token_text(p, p.symbols[sym].name_token));
            msg.append(" holds a linear value: a suspended coroutine may be dropped or copied, so it cannot hold an obligation (coroutines.md R1)");
            diagnose(p, y_tok, msg);
        }
    }

    // R2 and R8: walk active AST evaluation path in this coroutine.
    let ra_base = c.coro_read_after.len;
    for k in 0..c.coro_path.len {
        let pe = c.coro_path[k];
        if (pe.fn_node as i64) != fn_node { continue; }
        let pn_id = pe.node as i64;
        let pn = p.nodes[pn_id];
        if pn.kind == N_FOR {
            if pe.idx == 0 {
                diagnose(p, y_tok, "a for loop's sequence or bounds cannot yield: bind the value to a `let` before the loop");
                continue;
            }
            coro_for_loop(p, c, pn_id, y_tok);
            continue;
        }
        // R2: nonfixed temporary left live in condition/scrutinee or earlier operands.
        var temp: i64 = -1;
        if pn.kind == N_IF && pe.pos > 0 { temp = coro_find_temp(p, pn.left, true); }
        else if pn.kind == N_MATCH && pe.pos > 0 { temp = coro_find_temp(p, pn.left, true); }
        else if pn.kind == N_WHILE && pe.pos > 0 { temp = coro_find_temp(p, pn.left, true); }
        else if pn.kind == N_BINARY && pe.pos > 0 { temp = coro_find_temp(p, pn.left, true); }
        else if (pn.kind == N_CALL || pn.kind == N_ARRAY || pn.kind == N_RECORD) && pe.pos > 0 {
            var ch = pn.first; var ci_i: i64 = 0;
            while ch >= 0 && ci_i < (pe.pos as i64) && temp < 0 {
                let target = if pn.kind == N_RECORD { p.nodes[ch].right as i64 } else { ch as i64 };
                temp = coro_find_temp(p, target, true);
                ch = p.nodes[ch].next; ci_i += 1;
            }
        }
        if temp >= 0 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            msg.append(" yields while the non-fixed-size temporary ");
            msg.append(token_text(p, p.nodes[temp].token));
            msg.append(" is live: a temporary lives to the end of its statement, on a data stack a suspended coroutine does not keep (coroutines.md R2)");
            diagnose(p, y_tok, msg);
        }
        if pe.idx < 0 { continue; }
        let idx = pe.idx as i64;
        var ok = false;
        if pn.kind == N_VARIABLE {
            ok = pn.first < 0 && (pn.right < 0 || p.nodes[pn.right].next < 0);
        } else if pn.kind == N_ASSIGN {
            let lv = pn.left as i64;
            if idx == 1 && lv >= 0 && p.nodes[lv].kind == N_NAME && p.nodes[lv].symbol >= 0 {
                let lsym = p.nodes[lv].symbol as i64;
                let lty = p.symbols[lsym].type_id;
                ok = (p.symbols[lsym].flags & S_GLOBAL) == 0 && lty >= 0 && p.types[lty].kind != TY_REF;
                if ok && pn.integer != T_ASSIGN {
                    let lvi = check_variable_index(c, lsym);
                    ok = lvi >= 0 && c.variables[lvi].coro_param < 0;
                    c.coro_read_after.push(lsym);
                }
            }
            // Also allow `frame#.coro#.result#i = ...` synthesized by CoroReturn.
            if !ok && idx == 1 && lv >= 0 {
                var base = lv;
                while base >= 0 && (p.nodes[base].kind == N_MEMBER || (p.nodes[base].kind == N_UNARY && p.nodes[base].integer == T_MUL)) {
                    base = p.nodes[base].left;
                }
                if base >= 0 && p.nodes[base].kind == N_NAME && p.nodes[base].symbol == frame_sym { ok = true; }
            }
        } else if pn.kind == N_RETURN {
            ok = pn.first >= 0 && p.nodes[pn.first].next < 0;
        } else if pn.kind == N_BINARY {
            ok = idx == 0 || pn.integer == T_ANDAND || pn.integer == T_OROR;
        } else if pn.kind == N_UNARY {
            ok = pn.integer != T_BITAND;
        } else if pn.kind == N_CAST || pn.kind == N_BREAK || pn.kind == N_MEMBER {
            ok = true;
        }
        if ok { continue; }
        var where: const u8[:] = "an expression";
        if pn.kind == N_CALL { where = "an argument of a call"; }
        else if pn.kind == N_RECORD || pn.kind == N_ARRAY || pn.kind == N_FILL { where = "a literal"; }
        else if pn.kind == N_INDEX || pn.kind == N_SLICE { where = "an index or slice"; }
        else if pn.kind == N_BINARY { where = "the right operand of an operator"; }
        else if pn.kind == N_ASSIGN { where = "an assignment to storage, or a compound one to a parameter"; }
        var msg: u8[>..] = [];
        if for_call_fn >= 0 {
            msg.append("this call of coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token)); msg.append(", which yields,");
        } else {
            msg.append("this yield");
        }
        msg.append(" stands in "); msg.append(where);
        msg.append(", whose evaluation it would interrupt: what a statement has evaluated is not kept across a suspension, only variables are (coroutines.md R8)");
        diagnose(p, y_tok, msg);
    }

    // R3 & R4: keep every live local (and every `var` parameter) in the frame.
    let kept_start = p.coro.kept.len;
    var kept_count: i64 = 0;
    for vi in vbase..c.variables.len {
        let sym = c.variables[vi].symbol;
        if sym < 0 || p.symbols[sym].owner != fn_node { continue; }
        if !coro_scope_is_inside(c, c.scope, p.symbols[sym].scope) { continue; }
        if (p.symbols[sym].flags & S_PARAMETER) != 0 { continue; }
        let vty = p.symbols[sym].type_id;
        if vty < 0 || vty == TYPE_VOID { continue; }
        if c.variables[vi].coro_param >= 0 {
            // A `var` parameter is written back into the frame on every yield.
            if (p.symbols[sym].flags & S_MUTABLE) != 0 {
                let id = coro_ident(p, y_tok, sym);
                let slot = coro_frame_field(p, y_tok, frame_sym, p.symbols[sym].name_token);
                let asn = new_node(p, N_ASSIGN, y_tok);
                p.nodes[asn].integer = if p.types[vty].kind == TY_REF { T_DOTASSIGN } else { T_ASSIGN };
                p.nodes[asn].left = slot as i32; p.nodes[asn].right = id as i32;
                p.coro.kept.push(CoroKept { sym: sym as i32, store_node: asn as i32, load_node: -1 });
                kept_count += 1;
            }
            continue;
        }
        if !c.variables[vi].assigned { continue; }
        var in_ra = false;
        for ri in ra_base..c.coro_read_after.len { if c.coro_read_after[ri] == sym { in_ra = true; break; } }
        if !in_ra && !coro_used_after(p, c, sym, fn_node) { continue; }
        if p.types[vty].kind == TY_VOID { continue; }
        // A frame keeps no variable whose type holds linear values, even if currently empty.
        if type_holds_linear(p, vty) {
            var msg: u8[>..] = [];
            msg.append(token_text(p, p.symbols[sym].name_token));
            msg.append(" is named again after this yield, and a variable of type ");
            diag_append_type(p, vty, msg);
            msg.append(" is not kept across one, whether or not it holds a value now: a suspended coroutine may be dropped or copied (coroutines.md R1)");
            diagnose(p, y_tok, msg);
            continue;
        }
        if (p.types[vty].kind == TY_REF && p.types[vty].length_storage >= 0 && p.types[vty].pool < 0) || check_type_property(p, vty, 6) != 0 {
            var msg: u8[>..] = [];
            msg.append(token_text(p, p.symbols[sym].name_token));
            msg.append(" lives across this yield and holds a self-relative reference, which a frame cannot keep");
            diagnose(p, y_tok, msg);
            continue;
        }
        // R4: reject references/slices/holders rooted in this coroutine's own locals, by-value params, or temps.
        if check_contains_refs(p, vty, 0) {
            var rat = check_root_head(c, -sym - 10);
            while rat >= 0 {
                let r = c.roots[rat]; rat = r.next;
                if r.root == -2 {
                    var msg: u8[>..] = [];
                    msg.append(token_text(p, p.symbols[sym].name_token));
                    msg.append(" lives across this yield and refers to a temporary (coroutines.md R4)");
                    diagnose(p, y_tok, msg);
                    break;
                }
                if r.root >= 0 && p.symbols[r.root].owner == fn_node && (p.symbols[r.root].flags & S_PARAMETER) == 0 {
                    let rvi = check_variable_index(c, r.root);
                    let is_cp = rvi >= 0 && c.variables[rvi].coro_param >= 0;
                    let r_ty = p.symbols[r.root].type_id;
                    let is_indirect_cp = is_cp && r_ty >= 0 && (
                        p.types[r_ty].kind == TY_REF ||
                        (p.types[r_ty].kind == TY_SLICE && !(p.types[vty].kind == TY_REF && check_same_type(p, p.types[vty].element, r_ty)))
                    );
                    if is_indirect_cp { continue; }
                    var msg: u8[>..] = [];
                    msg.append(token_text(p, p.symbols[sym].name_token));
                    msg.append(" lives across this yield and refers to ");
                    msg.append(token_text(p, p.symbols[r.root].name_token));
                    msg.append(", a ");
                    msg.append(if is_cp { "parameter" } else { "local" });
                    msg.append(" of the coroutine: the coroutine's own variables are loaded afresh by each resume, so no reference to one outlasts a yield (coroutines.md R4)");
                    diagnose(p, y_tok, msg);
                    break;
                }
            }
        }
        let slot_idx = coro_alloc_slot(p, c, inst_id, vi, y_tok);
        if slot_idx < 0 { continue; }
        let sname = coro_slot_field_name(p, inst_id, slot_idx);
        let id = coro_ident(p, y_tok, sym);
        let slot_dst = coro_state_field(p, y_tok, frame_sym, sname);
        let asn = new_node(p, N_ASSIGN, y_tok);
        p.nodes[asn].integer = if p.types[vty].kind == TY_REF { T_DOTASSIGN } else { T_ASSIGN };
        p.nodes[asn].left = slot_dst as i32; p.nodes[asn].right = id as i32;
        let load = coro_state_field(p, y_tok, frame_sym, sname);
        p.coro.kept.push(CoroKept { sym: sym as i32, store_node: asn as i32, load_node: load as i32 });
        kept_count += 1;
    }
    c.coro_read_after.resize(ra_base);
    p.coro.yields[yi].kept_start = kept_start as i32;
    p.coro.yields[yi].kept_len = kept_count as i32;

    // Typecheck every synthetic kept store and load cleanly (outside coro_path).
    let saved_cc = c.cur_coro; c.cur_coro = -1;
    for ki in kept_start..kept_start + kept_count {
        let kp = p.coro.kept[ki];
        check_statement(p, c, kp.store_node);
        if kp.load_node >= 0 {
            let vty = p.symbols[kp.sym].type_id;
            check_value(p, c, kp.load_node, coro_slot_type(p, vty));
        }
    }
    c.cur_coro = saved_cc;

    // R6: clear narrowing on parameters and globals (local optional narrowing survives);
    // clear tracked linear empties (external code may refill parked fields while suspended).
    for vi in vbase..c.variables.len {
        if c.variables[vi].coro_param >= 0 && c.variables[vi].narrowed >= 0 {
            check_set_narrowed(c, vi, -1);
        }
    }
    for ni in 0..c.narrowed_count {
        let vi = c.narrowed_variables[ni];
        if c.variables[vi].narrowed >= 0 && (p.symbols[c.variables[vi].symbol].flags & S_GLOBAL) != 0 {
            check_set_narrowed(c, vi, -1);
        }
    }
    if c.linear_used { lin_clear_empties(c); }
}

recursive fn coro_check_yield(p: Program&, c: Checker&, node: i64) -> i64 {
    let n = p.nodes[node];
    let tok = n.token as i64;
    if c.default_body {
        diagnose(p, tok, "a default value cannot yield: it has no frame to suspend (coroutines.md R7)");
        return -1;
    }
    if c.defer_bodies > 0 && check_in_defer_body(p, c) {
        diagnose(p, tok, "a defer body cannot yield: it runs as a block is left (coroutines.md R7)");
        return -1;
    }
    if c.function_node >= 0 && p.nodes[c.function_node].kind == N_FUNCTION_VALUE {
        diagnose(p, tok, "a block cannot yield in this implementation: the function it is passed to would be suspended with it, and its variables are not the frame's (coroutines.md 4.6)");
        return -1;
    }
    if c.cur_coro < 0 || c.function_node < 0 || (p.nodes[c.function_node].flags & F_CORO_RESUME_FN) == 0 {
        diagnose(p, tok, "yield outside the body of a coro fn: a nested function cannot suspend the coroutine it is declared in (coroutines.md R7)");
        return -1;
    }
    let inst_id = c.cur_coro;
    let fn_node = c.function_node;
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let coro_name_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    let frame_param = p.nodes[fn_node].first as i64;
    let frame_sym = p.nodes[frame_param].symbol as i64;
    let resumed_param = p.nodes[frame_param].next as i64;
    let resumed_sym = if resumed_param >= 0 { p.nodes[resumed_param].symbol as i64 } else { -1 };

    var yi = p.nodes[node].aux as i64;
    if yi < 0 {
        yi = p.coro.yields.len;
        p.coro.yields.push(CoroYield {});
        p.nodes[node].aux = yi as i32;
    }
    p.coro.yields[yi].frame_sym = frame_sym as i32;
    p.coro.yields[yi].resumed_sym = resumed_sym as i32;
    p.coro.yields[yi].tag = (CORO_TAG_YIELD + c.coro_yield_seq) as i32;
    c.coro_yield_seq += 1;
    let for_call_fn = p.coro.yields[yi].for_call_fn as i64;
    let for_call_inst = p.coro.yields[yi].for_call_inst as i64;

    // 1. Check yielded value (n.left).
    if n.left >= 0 {
        let cp_yv = coro_path_push(c, node, 0, 0);
        if c.result_type >= 0 && p.coro.insts[inst_id].yield_type < 0 {
            var msg: u8[>..] = [];
            if for_call_fn >= 0 {
                msg.append("coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token));
                msg.append(" yields values, and coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(", which calls it, yields none");
            } else {
                msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(" yields no value here: an earlier yield gave none, and it declares no yield type");
            }
            diagnose(p, tok, msg);
        }
        var yty: i64 = p.coro.insts[inst_id].yield_type as i64;
        if yty < 0 {
            var inferred = check_value(p, c, n.left, -1);
            if p.nodes[n.left].kind == N_NULL { diagnose(p, p.nodes[n.left].token, "null needs a declared yield type"); }
            if inferred >= 0 && p.types[inferred].kind == TY_ARRAY && p.types[inferred].element < 0 {
                diagnose(p, p.nodes[n.left].token, "empty array needs a declared yield type");
            }
            if inferred >= 0 && p.types[inferred].kind == TY_STRUCT && p.types[inferred].pool >= 0 &&
               p.types[p.types[inferred].pool].kind == TY_ENUM {
                inferred = p.types[inferred].pool;
            }
            if inferred == TYPE_VOID || inferred < 0 { diagnose(p, p.nodes[n.left].token, "this yield's value has no type"); }
            else if p.types[inferred].kind == TY_FN { diagnose(p, p.nodes[n.left].token, "a function value cannot be yielded (§7.6)"); }
            else if check_size_class(p, inferred, 0) != 0 || type_holds_linear(p, inferred) || check_type_property(p, inferred, 6) != 0 {
                var msg: u8[>..] = [];
                msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(" cannot yield a "); diag_append_type(p, inferred, msg);
                msg.append(": a yield hands over a fixed-size value that holds no linear value");
                diagnose(p, p.nodes[n.left].token, msg);
            } else {
                yty = check_plain_value_type(p, inferred);
                p.coro.insts[inst_id].yield_type = yty as i32;
                let rty = coro_resume_return_type(p, yty, tok);
                c.result_type = rty;
                p.types[p.nodes[fn_node].type_id].element = rty;
                type_reindex(p, p.nodes[fn_node].type_id);
            }
        }
        if yty >= 0 {
            let actual = check_value(p, c, n.left, yty);
            check_slot_value(p, c, n.left, yty);
            if for_call_fn >= 0 && actual >= 0 && !check_same_type(p, check_plain_value_type(p, actual), yty) {
                var msg: u8[>..] = [];
                msg.append("coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token));
                msg.append(" yields "); diag_append_type(p, actual, msg);
                msg.append(", and coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(", which calls it, yields "); diag_append_type(p, yty, msg);
                diagnose(p, tok, msg);
            }
            // R4: yielded reference/slice/holder may not point into this coroutine's activation.
            if check_contains_refs(p, yty, 0) {
                var rat = check_root_head(c, n.left);
                while rat >= 0 {
                    let r = c.roots[rat]; rat = r.next;
                    if r.root == -2 || (r.root >= 0 && p.symbols[r.root].owner == fn_node && (p.symbols[r.root].flags & S_PARAMETER) == 0) {
                        var is_indirect_cp = false;
                        if r.root >= 0 {
                            let rvi = check_variable_index(c, r.root);
                            let r_ty = p.symbols[r.root].type_id;
                            is_indirect_cp = rvi >= 0 && c.variables[rvi].coro_param >= 0 && r_ty >= 0 && (
                                p.types[r_ty].kind == TY_REF ||
                                (p.types[r_ty].kind == TY_SLICE && !(p.types[yty].kind == TY_REF && check_same_type(p, p.types[yty].element, r_ty)))
                            );
                        }
                        if !is_indirect_cp {
                            diagnose(p, tok, "yielding a reference rooted in the coroutine's own variable or temporary, which suspension does not keep (coroutines.md R4)");
                            break;
                        }
                    }
                    check_push_return_root(c, CheckReturnRoot { function_node: fn_node, index: 0, root: r.root, kind: r.kind });
                }
            }
        }
        coro_path_pop(c, cp_yv);
    } else {
        let yty = p.coro.insts[inst_id].yield_type as i64;
        if yty >= 0 {
            var msg: u8[>..] = [];
            if for_call_fn >= 0 {
                msg.append("coro fn "); msg.append(token_text(p, p.nodes[for_call_fn].token));
                msg.append(" yields no value, and coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(", which calls it, yields "); diag_append_type(p, yty, msg);
            } else {
                msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
                msg.append(" yields a "); diag_append_type(p, yty, msg);
                msg.append(": this yield needs a value");
            }
            diagnose(p, tok, msg);
        }
        if c.result_type < 0 {
            c.result_type = TYPE_BOOL;
            p.types[p.nodes[fn_node].type_id].element = TYPE_BOOL;
            type_reindex(p, p.nodes[fn_node].type_id);
        }
    }

    // 2. Check `as V` / `as (V1, V2)` accepted resume variants.
    let rt = p.coro.insts[inst_id].resume_type as i64;
    let astart = p.coro.accepts.len;
    var alen: i64 = 0;
    let has_as = n.first >= 0;
    p.coro.yields[yi].has_as = has_as;
    if has_as {
        if rt < 0 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            msg.append(" declares no resume type, so its yields have no value to narrow with `as`");
            diagnose(p, tok, msg);
        } else if p.types[rt].kind != TY_ENUM {
            var msg: u8[>..] = [];
            msg.append("`as` names variants of the resume type, and ");
            diag_append_type(p, rt, msg);
            msg.append(" is not an enum");
            diagnose(p, tok, msg);
        } else {
            check_layout_nominal(p, c, rt);
            let vcount = p.types[rt].count;
            var named: bool[>..] = []; named.resize(vcount, false);
            var item = n.first as i64;
            while item >= 0 {
                let itok = p.nodes[item].token as i64;
                let vnode, _ = check_find_member(p, c, p.types[rt].first, itok);
                if vnode < 0 {
                    var msg: u8[>..] = [];
                    msg.append("enum "); diag_append_type(p, rt, msg);
                    msg.append(" has no variant "); msg.append(token_text(p, itok));
                    diagnose(p, itok, msg);
                } else {
                    let tag = p.nodes[vnode].integer;
                    if tag >= 0 && tag < vcount {
                        if named[tag] {
                            var msg: u8[>..] = [];
                            msg.append("variant "); msg.append(token_text(p, itok)); msg.append(" is named twice");
                            diagnose(p, itok, msg);
                        }
                        named[tag] = true;
                    }
                }
                item = p.nodes[item].next as i64;
            }
            for tag in 0..vcount {
                if named[tag] { p.coro.accepts.push(tag as i32); alen += 1; }
            }
        }
    }
    p.coro.yields[yi].accepts_start = astart as i32;
    p.coro.yields[yi].accepts_len = alen as i32;

    if rt >= 0 && p.types[rt].kind == TY_ENUM {
        check_layout_nominal(p, c, rt);
        let vcount = p.types[rt].count;
        if p.coro.insts[inst_id].accepts_len < (vcount as i32) {
            let fstart = p.coro.accepted_flags.len;
            for _ in 0..vcount { p.coro.accepted_flags.push(false); }
            p.coro.insts[inst_id].accepts_start = fstart as i32;
            p.coro.insts[inst_id].accepts_len = vcount as i32;
        }
        let fstart = p.coro.insts[inst_id].accepts_start as i64;
        if for_call_fn >= 0 {
            if for_call_inst < 0 || p.coro.insts[for_call_inst].accepts_all || p.coro.insts[for_call_inst].resume_type < 0 {
                p.coro.insts[inst_id].accepts_all = true;
            } else {
                let sfstart = p.coro.insts[for_call_inst].accepts_start as i64;
                let sflen = p.coro.insts[for_call_inst].accepts_len as i64;
                for vi in 0..vcount {
                    if vi < sflen && p.coro.accepted_flags[sfstart + vi] { p.coro.accepted_flags[fstart + vi] = true; }
                }
            }
        } else if !has_as {
            p.coro.insts[inst_id].accepts_all = true;
        } else {
            for ai in 0..alen {
                let tag = p.coro.accepts[astart + ai] as i64;
                if tag >= 0 && tag < vcount { p.coro.accepted_flags[fstart + tag] = true; }
            }
        }
    }

    // Count distinct yield sites during layout check.
    if c.coro_layout_check {
        var seen = false;
        for cy in c.coro_checked_yields { if (cy as i64) == node { seen = true; break; } }
        if !seen {
            c.coro_checked_yields.push(node as i32);
            p.coro.insts[inst_id].yield_count += 1;
        }
    }

    // 3. Suspension rules (R1..R8), kept slots, and narrowing/linear updates.
    coro_check_suspension(p, c, node, yi, inst_id);

    // 4. Record suspension as a resume-function exit.
    var active = false; let fm = check_function_mark(c, fn_node, active);
    if active { check_flow_exit(c, fn_node, fm); }
    p.nodes[fn_node].flags |= F_RETURNS; p.nodes[fn_node].flags &= ~F_DIVERGES;

    // 5. Return type of the yield expression itself (resumed value).
    if rt < 0 { return TYPE_VOID; }
    if resumed_sym >= 0 { check_copy_roots(c, node, -resumed_sym - 10); }
    if alen == 1 {
        let want_tag = p.coro.accepts[astart] as i64;
        var vcur = p.types[rt].first;
        while vcur >= 0 {
            if p.nodes[vcur].integer == want_tag { return p.nodes[vcur].type_id; }
            vcur = p.nodes[vcur].next;
        }
    }
    return rt;
}

recursive fn coro_check_return(p: Program&, c: Checker&, node: i64, target: i64) {
    let n = p.nodes[node];
    let tok = n.token as i64;
    let inst_id = coro_fn_inst_get(p, target);
    if inst_id < 0 { diagnose(p, tok, "internal: missing coroutine instance on return"); return; }
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let coro_name_tok = p.nodes[p.coro.decls[decl_id].fn_node].token as i64;
    if n.left >= 0 {
        diagnose(p, tok, "`return ... from` a coro fn is not supported yet: a coroutine's return finishes its frame");
        return;
    }
    if target != c.function_node {
        diagnose(p, tok, "a return in a block, which would finish a coro fn from inside the function running the block, is not supported yet");
        return;
    }
    p.nodes[node].symbol = p.nodes[target].symbol;
    let frame_sym = p.nodes[p.nodes[target].first].symbol as i64;
    let rstart = p.coro.insts[inst_id].results_start as i64;
    let rlen = p.coro.insts[inst_id].results_len as i64;

    if (n.flags & F_CORO) == 0 {
        if (n.flags & F_IMPLICIT_RETURN) != 0 && rlen > 0 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, coro_name_tok));
            msg.append(" can finish without its result: its body can end without a return");
            diagnose(p, coro_name_tok, msg);
        }
        var val_count: i64 = 0; var vcur = n.first as i64;
        while vcur >= 0 { val_count += 1; vcur = p.nodes[vcur].next as i64; }
        if (n.flags & F_IMPLICIT_RETURN) == 0 && val_count != rlen {
            var msg: u8[>..] = [];
            msg.append("returning "); msg.format(val_count);
            msg.append(" value(s), coro fn "); msg.append(token_text(p, coro_name_tok));
            msg.append(" has "); msg.format(rlen); msg.append(" result(s)");
            diagnose(p, tok, msg);
        }
        var sfirst: i64 = -1; var slast: i64 = -1;
        vcur = n.first as i64; var ri: i64 = 0;
        while vcur >= 0 && ri < rlen {
            let vnext = p.nodes[vcur].next as i64;
            p.nodes[vcur].next = -1;
            var rname: u8[>..] = []; rname.append("result#"); rname.format(ri);
            let slot = coro_state_field(p, p.nodes[vcur].token, frame_sym, rname[..]);
            let rty = p.coro.results[rstart + ri] as i64;
            let asn = new_node(p, N_ASSIGN, p.nodes[vcur].token);
            p.nodes[asn].integer = if rty >= 0 && p.types[rty].kind == TY_REF { T_DOTASSIGN } else { T_ASSIGN };
            p.nodes[asn].left = slot as i32; p.nodes[asn].right = vcur as i32;
            if sfirst < 0 { sfirst = asn; } else { p.nodes[slast].next = asn as i32; }
            slast = asn;
            vcur = vnext; ri += 1;
        }
        // Write back `var` parameters into the frame so the owner sees their final values.
        let fn_scope = p.nodes[target].scope as i64;
        let vbase = if fn_scope >= 0 { c.scopes[fn_scope].var_base } else { 0 };
        for vi in vbase..c.variables.len {
            let sym = c.variables[vi].symbol;
            if sym < 0 || p.symbols[sym].owner != target { continue; }
            if c.variables[vi].coro_param < 0 || (p.symbols[sym].flags & S_MUTABLE) == 0 { continue; }
            let vty = p.symbols[sym].type_id;
            let id = coro_ident(p, tok, sym);
            let slot = coro_frame_field(p, tok, frame_sym, p.symbols[sym].name_token);
            let asn = new_node(p, N_ASSIGN, tok);
            p.nodes[asn].integer = if vty >= 0 && p.types[vty].kind == TY_REF { T_DOTASSIGN } else { T_ASSIGN };
            p.nodes[asn].left = slot as i32; p.nodes[asn].right = id as i32;
            if sfirst < 0 { sfirst = asn; } else { p.nodes[slast].next = asn as i32; }
            slast = asn;
        }
        p.nodes[node].first = sfirst as i32;
        p.nodes[node].last = slast as i32;
        p.nodes[node].flags |= F_CORO;
    }

    let saved_rn = c.coro_ret_next;
    var st = p.nodes[node].first as i64;
    while st >= 0 {
        c.coro_ret_next = p.nodes[st].next as i64;
        check_statement(p, c, st);
        st = p.nodes[st].next as i64;
    }
    c.coro_ret_next = saved_rn;

    if c.linear_used && c.reachable {
        let t_scope: i64 = p.nodes[target].scope;
        let stop_sc = if t_scope >= 0 { c.scopes[t_scope].parent } else { -1 };
        lin_exit_scopes(p, c, c.scope, stop_sc, tok, "this return", target);
    }
    var target_active = false; let target_mark = check_function_mark(c, target, target_active);
    if target_active { check_flow_exit(c, target, target_mark); }
    p.nodes[target].flags |= F_RETURNS; p.nodes[target].flags &= ~F_DIVERGES;
    c.reachable = false;
}

recursive fn coro_check_resume(p: Program&, c: Checker&, node: i64, args: CheckList&) -> i64 {
    let tok = p.nodes[node].token as i64;
    let arg0 = check_list_at(c, args, 0);
    let a0_ty = check_single_expression(p, c, arg0);
    if a0_ty < 0 { return -1; }
    var ft = a0_ty;
    if p.types[ft].kind == TY_REF && (p.types[ft].flags & TF_OPTIONAL) == 0 { ft = p.types[ft].element; }
    if ft < 0 || p.types[ft].kind != TY_STRUCT || p.types[ft].declaration < 0 || (p.nodes[p.types[ft].declaration].flags & F_CORO) == 0 {
        var msg: u8[>..] = [];
        msg.append("resume takes a coroutine's frame, which a coro fn's literal makes, not a ");
        diag_append_type(p, ft, msg);
        diagnose(p, tok, msg);
        return -1;
    }
    check_layout_nominal(p, c, ft);
    let inst_id = p.types[ft].coro_inst as i64;
    if inst_id < 0 { return -1; }
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let decl = p.coro.decls[decl_id];
    let cname_tok = p.nodes[decl.fn_node].token as i64;
    coro_settle_frame(p, c, inst_id, tok);
    if p.coro.insts[inst_id].layout_state == 1 {
        var msg: u8[>..] = [];
        msg.append("coro fn "); msg.append(token_text(p, cname_tok));
        msg.append(" is resumed from its own body, directly or through what that calls and resumes: a resume is a call of the coroutine, which cannot be recursive");
        diagnose(p, tok, msg);
        return -1;
    }
    if p.coro.insts[inst_id].layout_state == 3 { return -1; }
    if !check_addressable(p, arg0) && p.types[a0_ty].kind != TY_REF {
        var msg: u8[>..] = [];
        msg.append("resume takes a frame in storage (a variable, field or element), which it runs and updates, not a temporary ");
        msg.append(token_text(p, cname_tok));
        diagnose(p, tok, msg);
        return -1;
    }
    let is_ro = if p.types[a0_ty].kind == TY_REF { (p.types[a0_ty].flags & TF_CONST) != 0 } else { check_borrow_readonly(p, c, arg0) };
    if is_ro {
        var msg: u8[>..] = [];
        msg.append("resume runs the frame it is given and stores into it: this ");
        msg.append(token_text(p, cname_tok)); msg.append(" is read-only");
        diagnose(p, tok, msg);
        return -1;
    }
    let rt = p.coro.insts[inst_id].resume_type as i64;
    let want: i64 = if rt >= 0 { 2 } else { 1 };
    if args.count != want {
        var msg: u8[>..] = [];
        if rt >= 0 {
            msg.append("coro fn "); msg.append(token_text(p, cname_tok));
            msg.append(" declares `resume "); diag_append_type(p, rt, msg);
            msg.append("`: resume(frame, value) passes it one");
        } else {
            msg.append("coro fn "); msg.append(token_text(p, cname_tok));
            msg.append(" declares no resume type: resume(frame) takes no value");
        }
        diagnose(p, tok, msg);
        return -1;
    }
    // Reject literal enum variant never accepted by any yield of the coroutine.
    if args.count == 2 && rt >= 0 && p.types[rt].kind == TY_ENUM && !p.coro.insts[inst_id].accepts_all {
        let arg1 = check_list_at(c, args, 1);
        check_single_expression(p, c, arg1);
        var vnode: i64 = -1;
        if p.nodes[arg1].kind == N_RECORD && p.nodes[arg1].symbol >= 0 && p.nodes[p.nodes[arg1].symbol].kind == N_VARIANT {
            vnode = p.nodes[arg1].symbol as i64;
        }
        if vnode >= 0 {
            let vtag = p.nodes[vnode].integer;
            let fstart = p.coro.insts[inst_id].accepts_start as i64;
            let flen = p.coro.insts[inst_id].accepts_len as i64;
            if vtag < 0 || vtag >= flen || !p.coro.accepted_flags[fstart + vtag] {
                var msg: u8[>..] = [];
                msg.append("no yield of coro fn "); msg.append(token_text(p, cname_tok));
                msg.append(" accepts "); diag_append_type(p, rt, msg);
                msg.push('.'); msg.append(token_text(p, p.nodes[vnode].token));
                msg.append(": its yields accept ");
                var any = false; var vcur = p.types[rt].first;
                while vcur >= 0 {
                    let t = p.nodes[vcur].integer;
                    if t >= 0 && t < flen && p.coro.accepted_flags[fstart + t] {
                        if any { msg.append(", "); }
                        msg.append(token_text(p, p.nodes[vcur].token));
                        any = true;
                    }
                    vcur = p.nodes[vcur].next;
                }
                if !any { msg.append("nothing"); }
                diagnose(p, p.nodes[arg1].token, msg);
            }
        }
    }
    // Specialize and call decl.resume_fn.
    let resume_orig = decl.resume_fn as i64;
    let frame_ref_ty = check_type(p, TY_REF, ft, 0, -1, 0);
    var bindings = CheckList {};
    var gp = p.nodes[resume_orig].third as i64;
    var ga = p.types[ft].arguments;
    while gp >= 0 && ga >= 0 {
        check_binding_push(c, bindings, TypeBinding { parameter: gp, value: p.nodes[ga].type_id as i64 });
        gp = p.nodes[gp].next as i64; ga = p.nodes[ga].next as i64;
    }
    let fp = p.nodes[resume_orig].first as i64;
    if fp >= 0 {
        check_binding_push(c, bindings, TypeBinding { parameter: fp, value: frame_ref_ty });
        let rp = p.nodes[fp].next as i64;
        if rp >= 0 && rt >= 0 {
            check_binding_push(c, bindings, TypeBinding { parameter: rp, value: rt });
        }
    }
    let rsym = check_specialize_function(p, c, resume_orig, bindings, tok);
    if rsym < 0 { return -1; }
    let rfn = p.symbols[rsym].node;
    if c.layout_depth == 0 { p.coro.insts[inst_id].resume_sym = rsym as i32; }
    p.nodes[node].symbol = rsym as i32;
    p.nodes[p.nodes[node].left].symbol = rsym as i32;
    check_value(p, c, arg0, frame_ref_ty);
    check_slot_value(p, c, arg0, frame_ref_ty);
    if args.count == 2 {
        let arg1 = check_list_at(c, args, 1);
        check_value(p, c, arg1, rt);
        check_slot_value(p, c, arg1, rt);
    }
    if c.linear_used && (p.nodes[rfn].flags & F_FILLS_LINEAR) != 0 { lin_note_fill(p, c); }
    check_apply_call_effects(p, c, node, rfn, args);
    if c.linear_used { lin_call_may_propagate(p, c, node, rfn); }
    return p.types[p.symbols[rsym].type_id].element;
}

recursive fn coro_check_result(p: Program&, c: Checker&, node: i64, args: CheckList&) -> i64 {
    let tok = p.nodes[node].token as i64;
    let arg0 = check_list_at(c, args, 0);
    let a0_ty = check_single_expression(p, c, arg0);
    if a0_ty < 0 { return -1; }
    var ft = a0_ty;
    if p.types[ft].kind == TY_REF && (p.types[ft].flags & TF_OPTIONAL) == 0 { ft = p.types[ft].element; }
    if ft < 0 || p.types[ft].kind != TY_STRUCT || p.types[ft].declaration < 0 || (p.nodes[p.types[ft].declaration].flags & F_CORO) == 0 {
        var msg: u8[>..] = [];
        msg.append("result takes a coroutine's frame, not a ");
        diag_append_type(p, ft, msg);
        diagnose(p, tok, msg);
        return -1;
    }
    check_layout_nominal(p, c, ft);
    let inst_id = p.types[ft].coro_inst as i64;
    if inst_id < 0 { return -1; }
    let decl_id = p.coro.insts[inst_id].decl as i64;
    let decl = p.coro.decls[decl_id];
    let cname_tok = p.nodes[decl.fn_node].token as i64;
    if decl.result_fn < 0 {
        var msg: u8[>..] = [];
        msg.append("coro fn "); msg.append(token_text(p, cname_tok));
        msg.append(" has no result: it declares none after `->`");
        diagnose(p, tok, msg);
        return -1;
    }
    coro_settle_frame(p, c, inst_id, tok);
    if p.coro.insts[inst_id].layout_state == 3 { return -1; }
    let result_orig = decl.result_fn as i64;
    let is_ro = if p.types[a0_ty].kind == TY_REF { (p.types[a0_ty].flags & TF_CONST) != 0 } else { check_borrow_readonly(p, c, arg0) };
    let frame_ref_ty = check_type(p, TY_REF, ft, 0, -1, if is_ro { TF_CONST } else { 0 });
    var bindings = CheckList {};
    var gp = p.nodes[result_orig].third as i64;
    var ga = p.types[ft].arguments;
    while gp >= 0 && ga >= 0 {
        check_binding_push(c, bindings, TypeBinding { parameter: gp, value: p.nodes[ga].type_id as i64 });
        gp = p.nodes[gp].next as i64; ga = p.nodes[ga].next as i64;
    }
    let fp = p.nodes[result_orig].first as i64;
    if fp >= 0 {
        check_binding_push(c, bindings, TypeBinding { parameter: fp, value: frame_ref_ty });
    }
    let xsym = check_specialize_function(p, c, result_orig, bindings, tok);
    if xsym < 0 { return -1; }
    let xfn = p.symbols[xsym].node;
    if c.layout_depth == 0 { p.coro.insts[inst_id].result_sym = xsym as i32; }
    p.nodes[node].symbol = xsym as i32;
    p.nodes[p.nodes[node].left].symbol = xsym as i32;
    check_value(p, c, arg0, frame_ref_ty);
    check_slot_value(p, c, arg0, frame_ref_ty);
    check_apply_call_effects(p, c, node, xfn, args);
    return p.types[p.symbols[xsym].type_id].element;
}

recursive fn coro_check_call(p: Program&, c: Checker&, node: i64, callee_node: i64, coro_sym: i64, expected: i64) -> i64 {
    let n = p.nodes[node];
    let tok = n.token as i64;
    let sf = p.symbols[coro_sym].node;
    let cname_tok = p.nodes[sf].token as i64;
    if c.cur_coro < 0 {
        var msg: u8[>..] = [];
        msg.append(token_text(p, cname_tok));
        msg.append(" is a coro fn, which only another coro fn's body calls: start one with the literal ");
        msg.append(token_text(p, cname_tok)); msg.append(" { ... } and run it with resume");
        diagnose(p, tok, msg);
        return -1;
    }
    if n.third >= 0 {
        var msg: u8[>..] = [];
        msg.append("coro fn "); msg.append(token_text(p, cname_tok));
        msg.append(" takes no function value");
        diagnose(p, tok, msg);
        return -1;
    }
    let caller_inst = c.cur_coro;
    let caller_decl = p.coro.insts[caller_inst].decl as i64;
    let caller_name_tok = p.nodes[p.coro.decls[caller_decl].fn_node].token as i64;
    let cdecl_id = p.nodes[sf].aux as i64;
    let frame_struct = p.coro.decls[cdecl_id].frame_struct as i64;
    let orig_next = n.next;
    let orig_tail = n.flags & F_TAIL;
    let orig_scope = n.scope;

    // Build `{ var sub# = callee<T...> { args... }; ... }` in-place on `node` (N_BLOCK).
    let tn = new_node(p, N_TYPE_NAME, cname_tok);
    p.nodes[tn].scope = p.nodes[frame_struct].scope;
    p.nodes[tn].integer = cname_tok;
    p.nodes[tn].aux = 1;
    var targ = p.nodes[callee_node].first as i64;
    while targ >= 0 {
        append_child(p, tn, coro_clone_syntax(p, targ));
        targ = p.nodes[targ].next as i64;
    }
    let lit = new_node(p, N_RECORD, tok);
    p.nodes[lit].left = tn as i32;
    var arg = n.first as i64;
    while arg >= 0 {
        let anext = p.nodes[arg].next as i64;
        p.nodes[arg].next = -1;
        let bnd = new_node(p, N_BINDING, -1);
        p.nodes[bnd].right = arg as i32;
        append_child(p, lit, bnd);
        arg = anext;
    }
    let sub_tok = coro_synth_ident(p, tok, "sub#");
    let sub_var = new_node(p, N_VARIABLE, sub_tok);
    p.nodes[sub_var].flags = F_VAR | F_SYNTHETIC;
    p.nodes[sub_var].right = lit as i32;

    // Rewrite `node` into N_BLOCK and check `var sub# = ...` first to discover the concrete frame instance!
    p.nodes[node] = Node {
        flags: orig_tail,
        kind: N_BLOCK as i32, token: tok as i32,
        next: orig_next, scope: orig_scope,
    };
    append_child(p, node, sub_var);

    let saved_scope = check_enter(c, c.function_node);
    let blk_scope = c.scope;
    p.nodes[node].scope = blk_scope as i32;
    let coro_blk_depth = c.coro_blk_nodes.len;
    let cp_blk = coro_path_push(c, node, -1, 0);
    c.coro_blk_nodes.push(node as i32);
    c.coro_blk_stmts.push(sub_var as i32);
    c.coro_blk_scopes.push(blk_scope as i32);

    check_variable(p, c, sub_var);
    let sub_ty = p.nodes[sub_var].type_id as i64;
    var result_ty: i64 = TYPE_VOID;
    if sub_ty >= 0 && p.types[sub_ty].coro_inst >= 0 {
        let sci = p.types[sub_ty].coro_inst as i64;
        coro_settle_frame(p, c, sci, tok);
        if p.coro.insts[sci].layout_state == 1 {
            var msg: u8[>..] = [];
            msg.append("coro fn "); msg.append(token_text(p, cname_tok));
            msg.append(" is called while its own frame is being laid out: a coroutine's frame holds those of the coroutines it calls, so a coroutine cannot call itself, directly or through another");
            diagnose(p, tok, msg);
        } else if p.coro.insts[sci].layout_state == 2 {
            let sub_rt = p.coro.insts[sci].resume_type as i64;
            let cur_rt = p.coro.insts[caller_inst].resume_type as i64;
            if sub_rt >= 0 && (cur_rt < 0 || !check_same_type(p, sub_rt, cur_rt)) {
                var msg: u8[>..] = [];
                msg.append("coro fn "); msg.append(token_text(p, cname_tok));
                msg.append(" is resumed with a "); diag_append_type(p, sub_rt, msg);
                msg.append(", and coro fn "); msg.append(token_text(p, caller_name_tok));
                msg.append(", which calls it, ");
                if cur_rt >= 0 { msg.append("with a "); diag_append_type(p, cur_rt, msg); }
                else { msg.append("with nothing"); }
                diagnose(p, tok, msg);
            }
            if p.coro.insts[sci].results_len > 1 {
                var msg: u8[>..] = [];
                msg.append("coro fn "); msg.append(token_text(p, cname_tok));
                msg.append(" has "); msg.format(p.coro.insts[sci].results_len);
                msg.append(" results, and a call of it gives the first alone in this implementation: start it as a frame and read them with result(frame)");
                diagnose(p, tok, msg);
            }
            // Synthesize: loop { let [y#,] more# = resume(sub#[, resumed#]); if !more# { break; } yield [y#]; }
            let sub_sym = p.nodes[sub_var].symbol as i64;
            let res_tok = coro_synth_ident(p, tok, "resume");
            let res_callee = new_node(p, N_NAME, res_tok);
            p.nodes[res_callee].aux = 1; p.nodes[res_callee].integer = res_tok;
            let res_call = new_node(p, N_CALL, tok);
            p.nodes[res_call].left = res_callee as i32;
            append_child(p, res_call, coro_ident(p, sub_tok, sub_sym));
            if sub_rt >= 0 {
                let rparam = p.nodes[p.nodes[c.function_node].first].next as i64;
                if rparam >= 0 && p.nodes[rparam].symbol >= 0 {
                    append_child(p, res_call, coro_ident(p, p.nodes[rparam].token, p.nodes[rparam].symbol));
                }
            }
            let sub_yt = p.coro.insts[sci].yield_type as i64;
            let y_tok = coro_synth_ident(p, tok, "y#");
            let more_tok = coro_synth_ident(p, tok, "more#");
            let step_var = new_node(p, N_VARIABLE, if sub_yt >= 0 { y_tok } else { more_tok });
            p.nodes[step_var].right = res_call as i32;
            if sub_yt >= 0 {
                p.nodes[step_var].flags = F_MULTI | F_SYNTHETIC;
                append_child(p, step_var, new_node(p, N_BINDING, y_tok));
                append_child(p, step_var, new_node(p, N_BINDING, more_tok));
            } else {
                p.nodes[step_var].flags = F_SYNTHETIC;
            }
            let more_ref = new_node(p, N_NAME, more_tok); p.nodes[more_ref].aux = 1; p.nodes[more_ref].integer = more_tok;
            let not_more = new_node(p, N_UNARY, tok); p.nodes[not_more].integer = T_NOT; p.nodes[not_more].left = more_ref as i32;
            let brk_blk = new_node(p, N_BLOCK, tok); append_child(p, brk_blk, new_node(p, N_BREAK, tok));
            let if_done = new_node(p, N_IF, tok); p.nodes[if_done].left = not_more as i32; p.nodes[if_done].right = brk_blk as i32;

            let y_node = new_node(p, N_YIELD, tok);
            if sub_yt >= 0 {
                let y_ref = new_node(p, N_NAME, y_tok); p.nodes[y_ref].aux = 1; p.nodes[y_ref].integer = y_tok;
                p.nodes[y_node].left = y_ref as i32;
            }
            let yi = p.coro.yields.len;
            p.coro.yields.push(CoroYield { for_call_fn: sf as i32, for_call_inst: sci as i32 });
            p.nodes[y_node].aux = yi as i32;

            let loop_body = new_node(p, N_BLOCK, tok);
            append_child(p, loop_body, step_var);
            append_child(p, loop_body, if_done);
            append_child(p, loop_body, y_node);
            let lp_node = new_node(p, N_LOOP, tok);
            p.nodes[lp_node].right = loop_body as i32;
            append_child(p, node, lp_node);

            var rc_node: i64 = -1;
            if p.coro.insts[sci].results_len > 0 {
                let x_tok = coro_synth_ident(p, tok, "result");
                let x_callee = new_node(p, N_NAME, x_tok);
                p.nodes[x_callee].aux = 1; p.nodes[x_callee].integer = x_tok;
                rc_node = new_node(p, N_CALL, tok);
                p.nodes[rc_node].left = x_callee as i32;
                append_child(p, rc_node, coro_ident(p, sub_tok, sub_sym));
                p.nodes[rc_node].flags |= F_TAIL;
                p.nodes[node].flags |= F_TAIL;
                append_child(p, node, rc_node);
            }

            c.coro_blk_stmts[coro_blk_depth] = lp_node as i32;
            check_statement(p, c, lp_node);
            if rc_node >= 0 && c.reachable {
                c.coro_blk_stmts[coro_blk_depth] = rc_node as i32;
                result_ty = check_value(p, c, rc_node, expected);
                check_copy_roots(c, node, rc_node);
            }
        }
    }
    coro_path_pop(c, cp_blk);
    if c.coro_blk_nodes.len > coro_blk_depth {
        c.coro_blk_nodes.resize(coro_blk_depth, -1);
        c.coro_blk_stmts.resize(coro_blk_depth, -1);
        c.coro_blk_scopes.resize(coro_blk_depth, -1);
    }
    c.scope = saved_scope;
    p.nodes[node].type_id = result_ty as i32;
    p.nodes[node].flags |= F_CHECKED;
    return result_ty;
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
            if n.kind == N_FUNCTION && (n.flags & F_CORO) != 0 {
                var existing = check_lookup_scope(p, c, n.token, scope);
                while existing >= 0 {
                    let old = p.symbols[existing];
                    if (old.flags & S_FUNCTION) != 0 {
                        if old.node < 0 || library_node(p, old.node) == library_node(p, node) {
                            diagnose(p, n.token, "coro fn cannot be overloaded: a coroutine also declares its frame type, which shares its name");
                            break;
                        }
                    }
                    if (old.flags & S_TYPE) != 0 {
                        diagnose(p, n.token, "coro fn shares its name with an existing type");
                        break;
                    }
                    existing = old.next;
                }
                check_declare(p, c, node, scope);
                let decl_id = n.aux as i64;
                if decl_id >= 0 && decl_id < p.coro.decls.len {
                    let fst = p.coro.decls[decl_id].frame_struct as i64;
                    if fst >= 0 {
                        p.nodes[fst].type_id = add_type(p, Type {
                            kind: TY_STRUCT, declaration: fst, first: p.nodes[fst].first,
                            name_token: p.nodes[fst].token, has_frame: true,
                        }) as i32;
                        check_declare(p, c, fst, scope);
                    }
                    let rfn = p.coro.decls[decl_id].resume_fn as i64;
                    if rfn >= 0 {
                        let rsym = p.symbols.len;
                        p.symbols.push(Symbol { name_token: p.nodes[rfn].token, type_id: -1, node: rfn, scope: scope, slot: -1, flags: S_FUNCTION, owner: -1 });
                        p.nodes[rfn].symbol = rsym as i32; p.nodes[rfn].scope = scope as i32;
                        p.coro.decls[decl_id].resume_sym = rsym as i32;
                    }
                    let xfn = p.coro.decls[decl_id].result_fn as i64;
                    if xfn >= 0 {
                        let xsym = p.symbols.len;
                        p.symbols.push(Symbol { name_token: p.nodes[xfn].token, type_id: -1, node: xfn, scope: scope, slot: -1, flags: S_FUNCTION, owner: -1 });
                        p.nodes[xfn].symbol = xsym as i32; p.nodes[xfn].scope = scope as i32;
                        p.coro.decls[decl_id].result_sym = xsym as i32;
                    }
                }
            } else {
                check_declare(p, c, node, scope);
            }
            c.scope = saved;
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
        if kind != N_FUNCTION || right < 0 || (flags & (F_GENERIC | F_THREAD | F_CHECKED | F_CORO | F_CORO_RESUME_FN)) != 0 { continue; }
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
            diag_tok_err(p, token, "unknown type: ", token, "");
        }
    }
    c.in_unreached = false;
    for id in c.unreached_marked { p.nodes[id].flags &= ~F_REACHABLE; }
    c.unreached_marked.clear();
}

fn check_unlink_symbols_since(p: Program&, c: Checker&, w0_linked: i64, w0_name_table_len: i64) {
    if c.linked.len <= w0_linked { return; }
    if c.name_table.len == w0_name_table_len && c.name_table.len > 0 {
        var i = c.linked.len;
        while i > w0_linked {
            i -= 1;
            let sym = c.linked[i];
            let bucket = check_name_bucket(c, c.name_hashes[sym], c.link_scopes[sym]);
            c.name_table[bucket] = p.symbols[sym].name_next as i32;
        }
        c.linked.resize(w0_linked, 0);
        return;
    }
    // Name table grew during the edit: rebuild cleanly from c.linked[0..w0_linked].
    c.linked.resize(w0_linked, 0);
    for slot in 0..c.name_table.len { c.name_table[slot] = -1; }
    for idx in 0..c.linked.len {
        let old = c.linked[idx];
        let bucket = check_name_bucket(c, c.name_hashes[old], c.link_scopes[old]);
        p.symbols[old].name_next = c.name_table[bucket];
        c.name_table[bucket] = old as i32;
    }
}

// Type checking, with its work tables. They are released before lifetime
// analysis runs, which then reuses their storage.
fn check_program_types_into(p: Program&, c: Checker&, declarations_only: bool, scope_parents: i64[>..]&, scope_depths: i64[>..]&,
                            scope_functions: i64[>..]&, pool_references: i64[>..]&) -> bool {
    if p.types.len == 0 { initialize_types(p); }
    // One table per full check. A watch edit can change the member list in place.
    if !watch_active && p.tokens.len >= 8192 { c.members.resize(2048, CheckMember {}); }
    for i in TYPE_I8..TYPE_STRING {
        if p.types[i].size > 0 { p.types[i].align = p.types[i].size; }
    }
    p.types[TYPE_STRING].size = 2 * p.pointer_bytes;
    p.types[TYPE_STRING].align = 2 * p.pointer_bytes;
    c.effect_table.resize(CHECK_INITIAL_BUCKETS, 0);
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
    c.declarations_count = declarations;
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
        if n.kind == N_FUNCTION { if !library_node(p, s.node) && (n.flags & F_CORO) == 0 { check_prepare_function(p, c, s.node); } }
        else if (n.kind == N_STRUCT || n.kind == N_ENUM) && n.third < 0 && (n.flags & F_CORO) == 0 { check_layout_nominal(p, c, s.type_id); }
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
    coro_settle_pending(p, c);
    if watch_active && p.coro.decls.len == 0 { watch_chk_begin_build(p, c, declarations); }
    var main_symbol = -1;
    for i in 0..declarations {
        let s = p.symbols[i];
        if s.node < 0 || p.nodes[s.node].kind != N_FUNCTION { continue; }
        let n = p.nodes[s.node];
        if s.scope == 0 && token_is(p, s.name_token, "main") {
            if main_symbol >= 0 { diagnose(p, n.token, "main cannot be overloaded"); }
            main_symbol = i;
        }
        if ((n.flags & F_EXPORT) != 0 || p.library && !p.reachable_program && (n.flags & F_GENERIC) == 0) && (n.flags & F_CORO) == 0 { check_function(p, c, s.node); }
    }
    if main_symbol < 0 {
        // Checking only, a program that declares no main anywhere is checked on its own.
        var declares_main = false;
        for symbol in p.symbols { if (symbol.flags & S_FUNCTION) != 0 && symbol.owner < 0 && token_is(p, symbol.name_token, "main") { declares_main = true; break; } }
        if !p.library && !p.c_host && !(p.check_only && !declares_main) { diagnose(p, -1, "program requires fn main()"); }
    } else {
        let main = p.symbols[main_symbol].node;
        if (p.nodes[main].flags & F_CORO) != 0 {
            diagnose(p, p.nodes[main].token, "fn main() takes no parameters and returns nothing: main cannot be a coro fn");
        } else {
            if p.nodes[main].first >= 0 || (p.nodes[main].flags & F_GENERIC) != 0 { diagnose(p, p.nodes[main].token, "main must be nongeneric and take no parameters"); }
            check_function(p, c, main); p.entry = main;
        }
    }
    // Workers are independent program roots, including workers not spawned by main.
    for i in 0..declarations {
        let symbol = p.symbols[i]; if symbol.node < 0 { continue; }
        let n = p.nodes[symbol.node];
        if n.kind == N_FUNCTION && (n.flags & (F_THREAD | F_GENERIC)) == F_THREAD { check_function(p, c, symbol.node); }
    }
    coro_finish_frames(p, c, declarations);
    if watch_active {
        if p.diagnostics.len > 0 {
            if watch_chk_was_priming { watch_chk_clear(); }
            else if watch_chk_was_replaying { watch_chk_rollback_replay(); }
        }
        watch_chk_end_build();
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
    if !check_validate_parallel(p) { check_validate_program(p); }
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
fn check_program_types(p: Program&, declarations_only: bool, scope_parents: i64[>..]&, scope_depths: i64[>..]&,
                       scope_functions: i64[>..]&, pool_references: i64[>..]&) -> bool {
    var c = Checker {};
    return check_program_types_into(p, c, declarations_only, scope_parents, scope_depths, scope_functions, pool_references);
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
