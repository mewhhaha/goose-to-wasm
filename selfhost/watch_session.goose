// In-place persistent watch session: keeps Program, Checker, validation caches,
// and -O0 optimizer facts resident across --watch / --daemon builds so body-only
// edits parse, typecheck, validate, and -O0 optimize in O(edited-fn) time while
// preserving 100% SHA-256 bit-exact output and instant watermark rollback.
import model;
import lexer;
import parser;
import sources;
import watch;
import checker;
import checker_validation;
import checker_lifetimes;
import optimizer;
import codegen;
import cache;
import os;

fn ws_program_clear(p: Program&) {
    p.text.clear(); p.messages.clear(); p.sources.clear();
    p.tokens.clear(); p.nodes.clear(); p.types.clear();
    p.node_extra_slots.clear(); p.node_extra_direct.clear(); p.node_extras.clear();
    p.node_extra_neg = 0;
    p.token_columns.clear(); p.symbols.clear();
    diagnostic_index_reset(p.diag_index);
    p.diagnostics.clear(); p.warnings.clear();
    p.type_properties.clear(); p.builtin_symbols.clear();
    p.type_buckets.clear(); p.type_links.clear(); p.type_indexed = 0;
    p.type_scan_marks.clear(); p.type_scan_stamp = 0; p.type_holds.clear(); p.enum_fixed_cache.clear();
    p.inline_sites.clear(); p.instantiation_stack.clear(); p.instantiation_depth = 0;
    p.region_profile.clear(); ident_pool_reset(p.idents); p.ident_count = 0;
    p.cache_probes.clear(); p.cache_probe_text.clear();
    p.entry = -1; p.first_decl_source = -1;
    p.saw_inline_checkfree = false; p.has_checked_checkfree = false; p.any_linear_type = false;
    p.lifetime_ns = 0; p.unwinding = false; p.leaving_marked = false;
    p.record_cache_deps = false;
    p.cache_dir_start = 0; p.cache_dir_len = 0;
    p.cache_compiler_start = 0; p.cache_compiler_len = 0;
    p.life_cache_hit = false; p.life_isl_hits = 0;
    p.life_cert_hex_start = 0; p.life_cert_hex_len = 0; p.life_cert_data_start = 0; p.life_cert_data_len = 0;
    p.life_isl_hex_start = 0; p.life_isl_hex_len = 0; p.life_isl_data_start = 0; p.life_isl_data_len = 0;
    coro_reset(p.coro);
}

struct WsSkelFn {
    fn_node: i32,
    tok_idx: i32,     // index in file's skeleton tokens of the T_LAZY_BODY token
    body_open: i32,   // byte offset of '{' relative to file raw start
    body_close: i32,  // byte offset of '}' relative to file raw start
    open_line: i32,   // line number of '{'
    has_src_line: bool,
    can_fast: bool,
}

struct WsNodeUndo { id: i32, node: Node, named_results: i32 = -1 }
struct WsSymUndo { id: i32, sym: Symbol }
struct WsTokUndo { id: i32, start: i32, end: i32, line: i32, text_start: i32, integer: i64 }
struct WsVarUndo { vi: i32, lit_use: i64, nonneg_use: i64, write_use: i64 }
struct WsReparseUndo { fn_node: i32, tok: i32, node: i32 }

var ws_scope_parents: i64[>..] = [];
var ws_scope_depths: i64[>..] = [];
var ws_scope_functions: i64[>..] = [];
var ws_pool_references: i64[>..] = [];

root struct WatchSession {
    active: bool = false,
    has_patch: bool = false,
    patch_sid: i64 = -1,
    initial_nodes: i64 = 0,
    declarations: i64 = 0,
    total_checked_fns: i64 = 0,
    // Saved Program scalar fields across Program view recreations.
    prog_entry: i64 = -1,
    prog_first_decl_source: i64 = -1,
    prog_unwinding: bool = false,
    prog_leaving_marked: bool = false,
    prog_ident_count: i64 = 0,
    prog_type_indexed: i64 = 0,
    prog_type_scan_stamp: i64 = 0,
    prog_node_extra_neg: i64 = 0,
    prog_record_cache_deps: bool = false,
    prog_cache_dir_start: i64 = 0,
    prog_cache_dir_len: i64 = 0,
    prog_cache_compiler_start: i64 = 0,
    prog_cache_compiler_len: i64 = 0,
    // Watermarks (W0).
    w0_text: i64 = 0,
    w0_messages: i64 = 0,
    w0_tokens: i64 = 0,
    w0_nodes: i64 = 0,
    w0_types: i64 = 0,
    w0_node_extras: i64 = 0,
    w0_token_columns: i64 = 0,
    w0_symbols: i64 = 0,
    w0_type_props: i64 = 0,
    w0_type_holds: i64 = 0,
    w0_ident_count: i64 = 0,
    w0_ident_slots: IdentHashSlot[>..] = [],
    w0_scopes: i64 = 0,
    w0_vars: i64 = 0,
    w0_var_lookup: i64 = 0,
    w0_roots: i64 = 0,
    w0_root_nodes: i64 = 0,
    w0_root_syms: i64 = 0,
    w0_effects: i64 = 0,
    w0_eff_lists: i64 = 0,
    w0_return_roots: i64 = 0,
    w0_rr_lists: i64 = 0,
    w0_backedges: i64 = 0,
    w0_env_heads: i64 = 0,
    w0_node_nonneg: i64 = 0,
    w0_ctx_floats: i64 = 0,
    w0_ctx_lookup: i64 = 0,
    w0_logical_kills: i64 = 0,
    w0_pdc: i64 = 0,
    w0_linked: i64 = 0,
    w0_name_table_len: i64 = 0,
    w0_specs: i64 = 0,
    w0_ops: i64 = 0,
    w0_sources: i64 = 0,
    w0_defers: i64 = 0,
    w0_needs: i64 = 0,
    w0_envs: i64 = 0,
    w0_outer_exits: i64 = 0,
    w0_lit_uses: i64 = 0,
    w0_pointees: i64 = 0,
    w0_implicit_types: i64 = 0,
    w0_comp_syms: i64 = 0,
    w0_fmt_syms: i64 = 0,
    w0_render_hooks: i64 = 0,
    w0_scope_parents: i64 = 0,
    w0_pool_refs: i64 = 0,
    w0_opt_facts: i64 = 0,
    w0_opt_ids: i64 = 0,
    w0_opt_extra_ids: i64 = 0,
    w0_warnings: i64 = 0,
    w0_expansion_nodes: i64 = 0,
    edit_rk_seq: i32 = -2,
    // Sparse diff of pre/post-codegen symbol/node flags mutated by generate_wasm.
    cg_sym_ids: i32[>..] = [],
    cg_sym_pre: i64[>..] = [],
    cg_sym_post: i64[>..] = [],
    cg_node_ids: i32[>..] = [],
    cg_node_pre: i64[>..] = [],
    cg_node_post: i64[>..] = [],
    cg_fallback_used: bool = false,
    last_any_line_shift: bool = false,
    undo_cg_fb_sym_ids: i32[>..] = [],
    undo_cg_fb_sym_pre: i64[>..] = [],
    undo_cg_fb_sym_post: i64[>..] = [],
    undo_cg_fb_node_ids: i32[>..] = [],
    undo_cg_fb_node_pre: i64[>..] = [],
    undo_cg_fb_node_post: i64[>..] = [],
    // Validation caches.
    val_elem_bad: bool[>..] = [],
    val_has_optional: bool = false,
    val_has_index_owners: bool = false,
    val_has_export: bool = false,
    // Lazy per-file skeleton cache (indexed on first edit of sid).
    file_indexed: bool[>..] = [],
    file_has_global_var: bool[>..] = [],
    file_first_global_line: i32[>..] = [],
    file_last_global_line: i32[>..] = [],
    file_ns_tok: i32[>..] = [],
    file_tok_start: i32[>..] = [],
    file_tok_count: i32[>..] = [],
    file_raw_start: i64[>..] = [],
    file_raw_len: i64[>..] = [],
    file_fn_start: i32[>..] = [],
    file_fn_count: i32[>..] = [],
    skel_text: u8[>..] = [],
    skel_tokens: Token[>..] = [],
    skel_fns: WsSkelFn[>..] = [],
    // Active patch undo journal.
    undo_sid: i64 = -1,
    undo_src: Source = Source {},
    undo_src_mod: i32 = -1,
    undo_toks: WsTokUndo[>..] = [],
    undo_nodes: WsNodeUndo[>..] = [],
    undo_syms: WsSymUndo[>..] = [],
    undo_vars: WsVarUndo[>..] = [],
    undo_reparses: WsReparseUndo[>..] = [],
    undo_eff_fns: i32[>..] = [],
    undo_eff_lists: CheckEffectList[>..] = [],
    undo_rr_lists: CheckEffectList[>..] = [],
    undo_backedges: bool[>..] = [],
    undo_scope_decls: i32[>..] = [],
    undo_scope_ids: i32[>..] = [],
    undo_rk_fns: i32[>..] = [],
    undo_rk_vals: i32[>..] = [],
    undo_probe_idx: i64 = -1,
    undo_probe_data: i64 = 0,
    undo_probe_size: i64 = 0,
    undo_probe_present: bool = false,
    // Pending edit info for commit if rotating files.
    pending_fn_indices: i32[>..] = [],
    pending_fn_nodes: i32[>..] = [],
    pending_old_bodies: i32[>..] = [],
    pending_new_bodies: i32[>..] = [],
    pending_w0_nodes_fn: i64[>..] = [],
    pending_w0_syms_fn: i64[>..] = [],
}

fn ws_reset(ws: WatchSession&, cg_store: CgWsModuleStore&) {
    ws.active = false; ws.has_patch = false; ws.patch_sid = -1;
    ws.initial_nodes = 0; ws.declarations = 0; ws.total_checked_fns = 0;
    ws.w0_ident_slots.clear();
    ws.w0_warnings = 0;
    ws.cg_sym_ids.clear(); ws.cg_sym_pre.clear(); ws.cg_sym_post.clear();
    ws.cg_node_ids.clear(); ws.cg_node_pre.clear(); ws.cg_node_post.clear();
    ws.cg_fallback_used = false; ws.last_any_line_shift = false;
    ws.undo_cg_fb_sym_ids.clear(); ws.undo_cg_fb_sym_pre.clear(); ws.undo_cg_fb_sym_post.clear();
    ws.undo_cg_fb_node_ids.clear(); ws.undo_cg_fb_node_pre.clear(); ws.undo_cg_fb_node_post.clear();
    ws.val_elem_bad.clear(); ws.val_has_optional = false; ws.val_has_index_owners = false; ws.val_has_export = false;
    ws.file_indexed.clear(); ws.file_has_global_var.clear(); ws.file_first_global_line.clear(); ws.file_last_global_line.clear();
    ws.file_ns_tok.clear(); ws.file_tok_start.clear(); ws.file_tok_count.clear();
    ws.file_raw_start.clear(); ws.file_raw_len.clear();
    ws.file_fn_start.clear(); ws.file_fn_count.clear();
    ws.skel_text.clear(); ws.skel_tokens.clear(); ws.skel_fns.clear();
    ws.undo_sid = -1;
    ws.undo_toks.clear(); ws.undo_nodes.clear(); ws.undo_syms.clear(); ws.undo_vars.clear(); ws.undo_reparses.clear();
    ws.undo_eff_fns.clear(); ws.undo_eff_lists.clear(); ws.undo_rr_lists.clear(); ws.undo_backedges.clear();
    ws.undo_scope_decls.clear(); ws.undo_scope_ids.clear();
    ws.undo_rk_fns.clear(); ws.undo_rk_vals.clear();
    ws.pending_fn_indices.clear(); ws.pending_fn_nodes.clear();
    ws.pending_old_bodies.clear(); ws.pending_new_bodies.clear();
    ws.pending_w0_nodes_fn.clear(); ws.pending_w0_syms_fn.clear();
    opt_ws_clear();
    ws_life_clear();
    cg_ws_clear(cg_store);
}

fn ws_save_prog_scalars(p: const Program&, ws: WatchSession&) {
    ws.prog_entry = p.entry;
    ws.prog_first_decl_source = p.first_decl_source;
    ws.prog_unwinding = p.unwinding;
    ws.prog_leaving_marked = p.leaving_marked;
    ws.prog_ident_count = p.ident_count;
    ws.prog_type_indexed = p.type_indexed;
    ws.prog_type_scan_stamp = p.type_scan_stamp;
    ws.prog_node_extra_neg = p.node_extra_neg;
    ws.prog_record_cache_deps = p.record_cache_deps;
    ws.prog_cache_dir_start = p.cache_dir_start;
    ws.prog_cache_dir_len = p.cache_dir_len;
    ws.prog_cache_compiler_start = p.cache_compiler_start;
    ws.prog_cache_compiler_len = p.cache_compiler_len;
}

fn ws_restore_prog_scalars(p: Program&, ws: const WatchSession&) {
    p.entry = ws.prog_entry;
    p.first_decl_source = ws.prog_first_decl_source;
    p.unwinding = ws.prog_unwinding;
    p.leaving_marked = ws.prog_leaving_marked;
    p.ident_count = ws.prog_ident_count;
    p.type_scan_stamp = ws.prog_type_scan_stamp;
    p.node_extra_neg = ws.prog_node_extra_neg;
    p.record_cache_deps = ws.prog_record_cache_deps;
    p.cache_dir_start = ws.prog_cache_dir_start;
    p.cache_dir_len = ws.prog_cache_dir_len;
    p.cache_compiler_start = ws.prog_cache_compiler_start;
    p.cache_compiler_len = ws.prog_cache_compiler_len;
}

fn ws_record_watermark(p: const Program&, c: const Checker&, ws: WatchSession&,
                       scope_parents_len: i64, pool_refs_len: i64) {
    ws_save_prog_scalars(p, ws);
    ws.w0_text = p.text.len;
    ws.w0_messages = p.messages.len;
    ws.w0_tokens = p.tokens.len;
    ws.w0_nodes = p.nodes.len;
    ws.w0_types = p.types.len;
    ws.w0_node_extras = p.node_extras.len;
    ws.w0_token_columns = p.token_columns.len;
    ws.w0_symbols = p.symbols.len;
    ws.w0_type_props = p.type_properties.len;
    ws.w0_type_holds = p.type_holds.len;
    ws.w0_ident_count = p.ident_count;
    ws.w0_ident_slots.clear();
    ws.w0_ident_slots.append(p.idents.slots);
    ws.w0_scopes = c.scopes.len;
    ws.w0_vars = c.variables.len;
    ws.w0_var_lookup = if c.variable_lookup.len < p.symbols.len { c.variable_lookup.len } else { p.symbols.len };
    ws.w0_roots = c.roots.len;
    ws.w0_root_nodes = if c.root_nodes.len < p.nodes.len { c.root_nodes.len } else { p.nodes.len };
    ws.w0_root_syms = if c.root_symbols.len < p.symbols.len { c.root_symbols.len } else { p.symbols.len };
    ws.w0_effects = c.effects.len;
    ws.w0_eff_lists = if c.effect_lists.len < p.nodes.len { c.effect_lists.len } else { p.nodes.len };
    ws.w0_return_roots = c.return_roots.len;
    ws.w0_rr_lists = if c.return_root_lists.len < p.nodes.len { c.return_root_lists.len } else { p.nodes.len };
    ws.w0_backedges = if c.backedges.len < p.nodes.len { c.backedges.len } else { p.nodes.len };
    ws.w0_env_heads = if c.environment_heads.len < p.nodes.len { c.environment_heads.len } else { p.nodes.len };
    ws.w0_node_nonneg = if c.node_nonnegative.len < p.nodes.len { c.node_nonnegative.len } else { p.nodes.len };
    ws.w0_ctx_floats = c.contextual_floats.len;
    ws.w0_ctx_lookup = if c.contextual_lookup.len < p.nodes.len { c.contextual_lookup.len } else { p.nodes.len };
    ws.w0_logical_kills = c.logical_kills.len;
    ws.w0_pdc = c.parameter_default_contexts.len;
    ws.w0_linked = c.linked.len;
    ws.w0_name_table_len = c.name_table.len;
    ws.w0_specs = c.specializations.len;
    ws.w0_ops = c.operation_functions.len;
    ws.w0_sources = p.sources.len;
    ws.w0_defers = c.defers.count;
    ws.w0_needs = c.needs.len;
    ws.w0_envs = c.environments.len;
    ws.w0_outer_exits = c.outer_exits.len;
    ws.w0_lit_uses = c.literal_uses.len;
    ws.w0_pointees = c.pointees.len;
    ws.w0_implicit_types = c.implicit_types.count;
    ws.w0_comp_syms = c.component_symbols.len;
    ws.w0_fmt_syms = c.format_symbols.len;
    ws.w0_render_hooks = c.render_hooks.len;
    ws.w0_scope_parents = scope_parents_len;
    ws.w0_pool_refs = pool_refs_len;
    ws.w0_opt_facts = opt_ws_facts.len;
    ws.w0_opt_ids = opt_ws_ids.len;
    ws.w0_opt_extra_ids = opt_ws_extra_ids.len;
    ws.w0_warnings = p.warnings.len;
    ws.w0_expansion_nodes = c.expansion_nodes;
}

fn ws_restore_pre_cg_flags(p: Program&, ws: const WatchSession&) {
    for i in 0..ws.cg_sym_ids.len {
        let sid = ws.cg_sym_ids[i];
        if sid < p.symbols.len { p.symbols[sid].flags = ws.cg_sym_pre[i]; }
    }
    for i in 0..ws.cg_node_ids.len {
        let nid = ws.cg_node_ids[i];
        if nid < p.nodes.len { p.nodes[nid].flags = ws.cg_node_pre[i]; }
    }
}

fn ws_apply_post_cg_flags(p: Program&, ws: const WatchSession&) {
    for i in 0..ws.cg_sym_ids.len {
        let sid = ws.cg_sym_ids[i];
        if sid < p.symbols.len { p.symbols[sid].flags = ws.cg_sym_post[i]; }
    }
    for i in 0..ws.cg_node_ids.len {
        let nid = ws.cg_node_ids[i];
        if nid < p.nodes.len { p.nodes[nid].flags = ws.cg_node_post[i]; }
    }
}

fn ws_seed_baseline(p: Program&, c: Checker&, ws: WatchSession&,
                    pre_sym_flags: const i64[:], pre_node_flags: const i64[:],
                    scope_parents_len: i64, pool_refs_len: i64, check_only: bool) {
    ws.active = false; ws.has_patch = false; ws.patch_sid = -1;
    if p.diagnostics.len > 0 { return; }
    if p.saw_inline_checkfree || p.has_checked_checkfree { return; }
    if p.optimization > 0 && p.coro.decls.len > 0 { return; }
    if p.dump_ir { return; }
    if !check_only && p.optimization == 0 && (!opt_ws_valid || !opt_ws_can_flip) { return; }
    ws.cg_sym_ids.clear(); ws.cg_sym_pre.clear(); ws.cg_sym_post.clear();
    ws.cg_fallback_used = false; ws.last_any_line_shift = false;
    ws.undo_cg_fb_sym_ids.clear(); ws.undo_cg_fb_sym_pre.clear(); ws.undo_cg_fb_sym_post.clear();
    ws.undo_cg_fb_node_ids.clear(); ws.undo_cg_fb_node_pre.clear(); ws.undo_cg_fb_node_post.clear();
    let sc = if pre_sym_flags.len < p.symbols.len { pre_sym_flags.len } else { p.symbols.len };
    for i in 0..sc {
        if p.symbols[i].flags != pre_sym_flags[i] {
            ws.cg_sym_ids.push(i as i32);
            ws.cg_sym_pre.push(pre_sym_flags[i]);
            ws.cg_sym_post.push(p.symbols[i].flags);
        }
    }
    ws.cg_node_ids.clear(); ws.cg_node_pre.clear(); ws.cg_node_post.clear();
    let nc = if pre_node_flags.len < p.nodes.len { pre_node_flags.len } else { p.nodes.len };
    for i in 0..nc {
        if p.nodes[i].flags != pre_node_flags[i] {
            ws.cg_node_ids.push(i as i32);
            ws.cg_node_pre.push(pre_node_flags[i]);
            ws.cg_node_post.push(p.nodes[i].flags);
        }
    }
    ws.initial_nodes = p.nodes.len;
    ws.declarations = c.declarations_count;
    var cfns: i64 = 0;
    for nid in 0..p.nodes.len {
        let fn_n: const Node& = p.nodes[nid];
        if fn_n.kind == N_FUNCTION && fn_n.right >= 0 &&
           (fn_n.flags & (F_CHECKED | F_GENERIC | F_EXTERN)) == F_CHECKED {
            cfns += 1;
        }
    }
    ws.total_checked_fns = cfns;
    ws.val_elem_bad.clear(); ws.val_has_optional = false; ws.val_has_index_owners = false; ws.val_has_export = false;
    check_validate_prepare_types_range(p, 0, ws.val_elem_bad, ws.val_has_optional, ws.val_has_index_owners);
    for i in 0..ws.declarations {
        let s: const Symbol& = p.symbols[i];
        if s.node >= 0 && p.nodes[s.node].kind == N_FUNCTION && (p.nodes[s.node].flags & F_EXPORT) != 0 {
            ws.val_has_export = true; break;
        }
    }
    ws.file_indexed.clear(); ws.file_indexed.resize(p.sources.len, false);
    ws.file_has_global_var.clear(); ws.file_has_global_var.resize(p.sources.len, false);
    ws.file_first_global_line.clear(); ws.file_first_global_line.resize(p.sources.len, 0);
    ws.file_last_global_line.clear(); ws.file_last_global_line.resize(p.sources.len, 0);
    ws.file_ns_tok.clear(); ws.file_ns_tok.resize(p.sources.len, -1);
    ws.file_tok_start.clear(); ws.file_tok_start.resize(p.sources.len, 0);
    ws.file_tok_count.clear(); ws.file_tok_count.resize(p.sources.len, 0);
    ws.file_raw_start.clear(); ws.file_raw_start.resize(p.sources.len, 0);
    ws.file_raw_len.clear(); ws.file_raw_len.resize(p.sources.len, 0);
    ws.file_fn_start.clear(); ws.file_fn_start.resize(p.sources.len, 0);
    ws.file_fn_count.clear(); ws.file_fn_count.resize(p.sources.len, 0);
    ws.skel_text.clear(); ws.skel_tokens.clear(); ws.skel_fns.clear();
    ws_record_watermark(p, c, ws, scope_parents_len, pool_refs_len);
    ws_life_sync_w0(p, ws.w0_types, ws.w0_nodes, ws.w0_symbols, ws.w0_scope_parents);
    watch_probe_base_bytes = watch_probe_bytes.len;
    ws.active = true;
}

fn ws_rollback(p: Program&, c: Checker&, ws: WatchSession&, cg_store: CgWsModuleStore&, restore_probe: bool) {
    if !ws.has_patch { return; }
    // Ensure baseline opt nodes are back in post-opt state before rewinding.
    if opt_ws_valid && opt_ws_is_pre { opt_ws_flip_to_post(p); }
    // Remove newly added effects for edited functions and restore old effects.
    for i in 0..ws.undo_eff_fns.len {
        let fn_node = ws.undo_eff_fns[i];
        if fn_node < c.effect_lists.len {
            var at = c.effect_lists[fn_node].first;
            while at >= 0 {
                let ef = c.effects[at]; at = ef.next;
                check_effect_remove(c, fn_node, ef.root, ef.kind);
            }
            c.effect_lists[fn_node] = ws.undo_eff_lists[i];
            var old_at = c.effect_lists[fn_node].first;
            while old_at >= 0 {
                let ef = c.effects[old_at]; old_at = ef.next;
                check_effect_insert(p, c, check_effect_key(fn_node, ef.root, ef.kind));
            }
        }
        if fn_node < c.return_root_lists.len { c.return_root_lists[fn_node] = ws.undo_rr_lists[i]; }
        if fn_node < c.backedges.len { c.backedges[fn_node] = ws.undo_backedges[i]; }
        if fn_node < watch_chk_sum_memo.len { watch_chk_sum_memo[fn_node].valid = false; }
    }
    ws.undo_eff_fns.clear(); ws.undo_eff_lists.clear(); ws.undo_rr_lists.clear(); ws.undo_backedges.clear();

    // Restore Checker name_table before truncating symbols.
    check_unlink_symbols_since(p, c, ws.w0_linked, ws.w0_name_table_len);

    // Restore mutated pre-W0 symbols, nodes, tokens, vars, reparses, scopes, source.
    var si = ws.undo_syms.len;
    while si > 0 { si -= 1; p.symbols[ws.undo_syms[si].id] = ws.undo_syms[si].sym; }
    ws.undo_syms.clear();

    var ni = ws.undo_nodes.len;
    while ni > 0 {
        ni -= 1;
        let u = ws.undo_nodes[ni];
        p.nodes[u.id] = u.node;
        if u.named_results >= 0 { set_node_named_results(p, u.id, u.named_results); }
    }
    ws.undo_nodes.clear();

    var ti = ws.undo_toks.len;
    while ti > 0 {
        ti -= 1;
        let u = ws.undo_toks[ti];
        p.tokens[u.id].start = u.start;
        p.tokens[u.id].end = u.end;
        p.tokens[u.id].line = u.line;
        p.tokens[u.id].text_start = u.text_start;
        p.tokens[u.id].integer = u.integer;
    }
    ws.undo_toks.clear();

    for u in ws.undo_vars {
        c.variables[u.vi].literal_use = u.lit_use;
        c.variables[u.vi].nonnegative_use = u.nonneg_use;
        c.variables[u.vi].writable_use = u.write_use;
    }
    ws.undo_vars.clear();

    for u in ws.undo_reparses {
        if u.fn_node < c.reparse_body_tok.len { c.reparse_body_tok[u.fn_node] = u.tok; }
        if u.fn_node < c.reparse_body_node.len { c.reparse_body_node[u.fn_node] = u.node; }
    }
    ws.undo_reparses.clear();

    for i in 0..ws.undo_scope_ids.len {
        c.scopes[ws.undo_scope_ids[i]].decl_count = ws.undo_scope_decls[i];
    }
    ws.undo_scope_ids.clear(); ws.undo_scope_decls.clear();

    for i in 0..ws.undo_rk_fns.len {
        let fn_n = ws.undo_rk_fns[i];
        if fn_n >= 0 && fn_n < watch_fn_replay_key.len { watch_fn_replay_key[fn_n] = ws.undo_rk_vals[i]; }
    }
    ws.undo_rk_fns.clear(); ws.undo_rk_vals.clear();

    if ws.undo_sid >= 0 && ws.undo_sid < p.sources.len {
        p.sources[ws.undo_sid] = ws.undo_src;
        if ws.undo_sid < watch_source_modules.len { watch_source_modules[ws.undo_sid] = ws.undo_src_mod; }
    }
    if restore_probe && ws.undo_probe_idx >= 0 && ws.undo_probe_idx < watch_probes.len {
        watch_probes[ws.undo_probe_idx].data = ws.undo_probe_data;
        watch_probes[ws.undo_probe_idx].size = ws.undo_probe_size;
        watch_probes[ws.undo_probe_idx].present = ws.undo_probe_present;
    }
    ws.undo_sid = -1; ws.undo_src_mod = -1; ws.undo_probe_idx = -1;

    // Truncate append-only Program and Checker tables back to W0.
    p.text.resize(ws.w0_text, 0);
    p.messages.resize(ws.w0_messages, 0);
    p.tokens.resize(ws.w0_tokens, Token {});
    p.nodes.resize(ws.w0_nodes, Node {});
    p.symbols.resize(ws.w0_symbols, Symbol {});
    diagnostic_index_reset(p.diag_index);
    p.diagnostics.clear();
    while p.warnings.len > ws.w0_warnings { p.warnings.pop(); }
    if p.types.len != ws.w0_types {
        p.types.resize(ws.w0_types, Type {});
        p.type_buckets.clear(); p.type_links.clear(); p.type_indexed = 0;
        type_index_sync(p);
        ws.val_elem_bad.resize(ws.w0_types, false);
    }
    if p.node_extras.len != ws.w0_node_extras {
        p.node_extras.resize(ws.w0_node_extras, NodeExtra {});
        if p.node_extra_slots.len > ws.w0_nodes { p.node_extra_slots.resize(ws.w0_nodes, -1); }
        if p.node_extra_direct.len > ws.w0_nodes { p.node_extra_direct.resize(ws.w0_nodes, -1); }
    }
    while p.token_columns.len > ws.w0_token_columns { p.token_columns.pop(); }
    p.type_properties.resize(ws.w0_type_props, 0);
    p.type_holds.resize(ws.w0_type_holds, 0);
    if p.ident_count != ws.w0_ident_count {
        p.idents.slots.clear(); p.idents.slots.append(ws.w0_ident_slots);
        p.idents.entries.resize(ws.w0_ident_count, IdentEntry {});
        p.ident_count = ws.w0_ident_count;
    }
    while c.scopes.len > ws.w0_scopes { c.scopes.pop(); }
    while c.variables.len > ws.w0_vars { c.variables.pop(); }
    if c.variable_lookup.len > ws.w0_var_lookup { c.variable_lookup.resize(ws.w0_var_lookup, -1); }
    while c.roots.len > ws.w0_roots { c.roots.pop(); }
    if c.root_nodes.len > ws.w0_root_nodes { c.root_nodes.resize(ws.w0_root_nodes, -1); }
    if c.root_symbols.len > ws.w0_root_syms { c.root_symbols.resize(ws.w0_root_syms, -1); }
    while c.effects.len > ws.w0_effects { c.effects.pop(); }
    while c.effect_lists.len > ws.w0_eff_lists { c.effect_lists.pop(); }
    while c.return_roots.len > ws.w0_return_roots { c.return_roots.pop(); }
    while c.return_root_lists.len > ws.w0_rr_lists { c.return_root_lists.pop(); }
    if c.backedges.len > ws.w0_backedges { c.backedges.resize(ws.w0_backedges, false); }
    if c.environment_heads.len > ws.w0_env_heads { c.environment_heads.resize(ws.w0_env_heads, -1); }
    if c.node_nonnegative.len > ws.w0_node_nonneg { c.node_nonnegative.resize(ws.w0_node_nonneg, -2); }
    while c.contextual_floats.len > ws.w0_ctx_floats { c.contextual_floats.pop(); }
    if c.contextual_lookup.len > ws.w0_ctx_lookup { c.contextual_lookup.resize(ws.w0_ctx_lookup, -1); }
    while c.logical_kills.len > ws.w0_logical_kills { c.logical_kills.pop(); }
    while c.parameter_default_contexts.len > ws.w0_pdc { c.parameter_default_contexts.pop(); }
    if c.reparse_body_tok.len > ws.w0_nodes { c.reparse_body_tok.resize(ws.w0_nodes, -1); }
    if c.reparse_body_node.len > ws.w0_nodes { c.reparse_body_node.resize(ws.w0_nodes, -1); }
    if c.syntax_lookup.len > ws.w0_nodes { c.syntax_lookup.resize(ws.w0_nodes, -1); }
    if c.link_scopes.len > ws.w0_symbols { c.link_scopes.resize(ws.w0_symbols, -1); }
    if c.name_hashes.len > ws.w0_symbols { c.name_hashes.resize(ws.w0_symbols, 0); }
    ws_scope_parents.resize(ws.w0_scope_parents, -1);
    ws_scope_depths.resize(ws.w0_scope_parents, 0);
    ws_scope_functions.resize(ws.w0_scope_parents, -1);
    ws_pool_references.resize(ws.w0_pool_refs, 0);
    if opt_ws_facts.len > ws.w0_opt_facts { opt_ws_facts.resize(ws.w0_opt_facts, OptFact {}); }
    if opt_ws_ids.len > ws.w0_opt_ids {
        opt_ws_ids.resize(ws.w0_opt_ids, 0);
        opt_ws_pre.resize(ws.w0_opt_ids, Node {});
        opt_ws_post.resize(ws.w0_opt_ids, Node {});
    }
    if opt_ws_extra_ids.len > ws.w0_opt_extra_ids {
        opt_ws_extra_ids.resize(ws.w0_opt_extra_ids, 0);
        opt_ws_extra_pre.resize(ws.w0_opt_extra_ids, NodeExtra {});
        opt_ws_extra_post.resize(ws.w0_opt_extra_ids, NodeExtra {});
    }
    c.watch_inplace_target = -1;
    c.watch_inplace_tainted = false;
    c.in_unreached = false;
    c.unreached_marked.clear();
    ws.pending_fn_indices.clear(); ws.pending_fn_nodes.clear();
    ws.pending_old_bodies.clear(); ws.pending_new_bodies.clear();
    ws.pending_w0_nodes_fn.clear(); ws.pending_w0_syms_fn.clear();
    ws_restore_prog_scalars(p, ws);
    c.expansion_nodes = ws.w0_expansion_nodes;
    for i in 0..ws.undo_cg_fb_sym_ids.len {
        let sid = ws.undo_cg_fb_sym_ids[i];
        if sid < p.symbols.len { p.symbols[sid].flags = ws.undo_cg_fb_sym_pre[i]; }
    }
    ws.undo_cg_fb_sym_ids.clear(); ws.undo_cg_fb_sym_pre.clear(); ws.undo_cg_fb_sym_post.clear();
    for i in 0..ws.undo_cg_fb_node_ids.len {
        let nid = ws.undo_cg_fb_node_ids[i];
        if nid < p.nodes.len { p.nodes[nid].flags = ws.undo_cg_fb_node_pre[i]; }
    }
    ws.undo_cg_fb_node_ids.clear(); ws.undo_cg_fb_node_pre.clear(); ws.undo_cg_fb_node_post.clear();
    ws_life_rollback(p, ws.w0_types, ws.w0_nodes, ws.w0_symbols, ws.w0_scope_parents);
    if ws.cg_fallback_used { cg_ws_clear(cg_store); }
    else { cg_ws_rollback(p, cg_store, ws.w0_types, ws.w0_nodes, ws.w0_symbols); }
    ws.cg_fallback_used = false;
    ws.last_any_line_shift = false;
    ws.has_patch = false;
    ws.patch_sid = -1;
}

fn ws_bytes_contain(hay: const u8[:], needle: const u8[:]) -> bool {
    if needle.len == 0 || hay.len < needle.len { return false; }
    let limit = hay.len - needle.len + 1;
    let first = needle[0];
    for i in 0..limit {
        if hay[i] == first && same_bytes(hay[i..i + needle.len], needle) { return true; }
    }
    return false;
}

fn ws_parse_skeleton(raw: const u8[:], out_tokens: Token[>..]&, out_lazy_idx: i32[>..]&,
                     out_decl_is_main: bool[>..]&, out_decl_kind: i32[>..]&, out_decl_line: i32[>..]&) -> bool {
    out_tokens.clear(); out_lazy_idx.clear(); out_decl_is_main.clear(); out_decl_kind.clear(); out_decl_line.clear();
    var text: u8[>..] = []; var messages: u8[>..] = []; var sources: Source[>..] = [];
    var tokens: Token[>..] = []; var nodes: Node[>..] = []; var types: Type[>..] = [];
    var node_extra_slots: i32[>..] = []; var node_extra_direct: i32[>..] = []; var node_extras: NodeExtra[>..] = [];
    var token_columns: TokenColumn[>..] = []; var symbols: Symbol[>..] = [];
    var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var type_properties: i8[>..] = []; var builtin_symbols: i64[>..] = [];
    var type_buckets: TypeBucket[>..] = []; var type_links: TypeLink[>..] = [];
    var type_scan_marks: i64[>..] = []; var type_holds: i64[>..] = []; var enum_fixed_cache: i8[>..] = [];
    var inline_sites: InlineSite[>..] = []; var instantiation_stack: InstantiationSite[>..] = [];
    var region_profile: i64[>..] = []; var idents = IdentPool {};
    var cache_probes: CacheProbe[>..] = []; var cache_probe_text: u8[>..] = [];
    var coro_data = CoroData {};
    text.append(raw);
    sources.push(Source { path_start: 0, path_len: 0, text_start: 0, text_len: raw.len, library: true });
    var diag_index = DiagnosticIndex {};
    var sp = Program {
        diag_index: diag_index,
        text: text, messages: messages, sources: sources, tokens: tokens, nodes: nodes, types: types,
        node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct, node_extras: node_extras,
        token_columns: token_columns, symbols: symbols, diagnostics: diagnostics, warnings: warnings,
        type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks,
        type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, instantiation_stack: instantiation_stack,
        region_profile: region_profile, idents: idents,
        cache_probes: cache_probes, cache_probe_text: cache_probe_text, coro: coro_data,
    };
    lex_source(sp, 0, true, false);
    if sp.diagnostics.len > 0 || sp.warnings.len > 0 || sp.saw_inline_checkfree { return false; }
    let root, has_exp = parse_source(sp, 0, false);
    if sp.diagnostics.len > 0 || sp.warnings.len > 0 || has_exp || root < 0 || sp.coro.decls.len > 0 { return false; }
    var d = sp.nodes[root].first;
    while d >= 0 {
        let dn: const Node& = sp.nodes[d];
        out_decl_kind.push(dn.kind);
        let dline = if dn.token >= 0 && dn.token < sp.tokens.len { sp.tokens[dn.token].line } else { 0 };
        out_decl_line.push(dline);
        let is_main = dn.kind == N_FUNCTION && dn.token >= 0 && dn.token < sp.tokens.len &&
                      same_bytes(sp.text[sp.tokens[dn.token].start..sp.tokens[dn.token].end], "main");
        out_decl_is_main.push(is_main);
        var lidx: i32 = -1;
        if dn.kind == N_FUNCTION && dn.right >= 0 {
            let btok = sp.nodes[dn.right].token;
            if btok >= 0 && btok < sp.tokens.len && sp.tokens[btok].kind == T_LAZY_BODY {
                lidx = btok;
            } else {
                // Non-deferred function body (e.g. unbalanced or macro syntax): decline fast path.
                return false;
            }
        }
        out_lazy_idx.push(lidx);
        d = dn.next;
    }
    out_tokens.append(sp.tokens);
    return true;
}

fn ws_fn_is_eligible(p: const Program&, c: const Checker&, fn_node: i64) -> bool {
    if fn_node < 0 || fn_node >= p.nodes.len { return false; }
    let n: const Node& = p.nodes[fn_node];
    if n.kind != N_FUNCTION || n.right < 0 || n.symbol < 0 { return false; }
    let bad_flags = F_GENERIC | F_DEFAULT | F_PROPERTY | F_FORMAT_RAW | F_THREAD | F_EXTERN | F_CHECKFREE | F_SYNTHETIC;
    if (n.flags & bad_flags) != 0 { return false; }
    let sym: const Symbol& = p.symbols[n.symbol];
    if sym.owner >= 0 || library_node(p, fn_node) { return false; }
    if node_origin(p, fn_node) >= 0 { return false; }
    // Ensure no generic/default specialization was instantiated from this function.
    for sp in c.specializations {
        if sp.original == fn_node { return false; }
    }
    return true;
}

fn ws_index_file(p: const Program&, c: const Checker&, ws: WatchSession&, sid: i64) -> bool {
    if sid < 0 || sid >= ws.file_indexed.len { return false; }
    if ws.file_indexed[sid] { return true; }
    let s = p.sources[sid];
    if s.library || s.root < 0 { return false; }
    let raw = p.text[s.text_start..s.text_start + s.text_len];
    var toks: Token[>..] = [];
    var lazy_idx: i32[>..] = [];
    var is_main: bool[>..] = [];
    var dkind: i32[>..] = [];
    var dline: i32[>..] = [];
    if !ws_parse_skeleton(raw, toks, lazy_idx, is_main, dkind, dline) { return false; }

    let raw_start = ws.skel_text.len;
    ws.skel_text.append(raw);
    let tok_start = ws.skel_tokens.len;
    ws.skel_tokens.append(toks);
    let fn_start = ws.skel_fns.len;

    var has_gvar = false;
    var first_gl: i32 = 2147483647;
    var last_gl: i32 = -1;
    var ns_tok: i32 = -1;
    var live_d = p.nodes[s.root].first;
    for i in 0..dkind.len {
        if sid > 0 && is_main[i] { continue; }
        if live_d < 0 { return false; }
        let ln: const Node& = p.nodes[live_d];
        if ln.kind != dkind[i] { return false; }
        if ln.kind == N_NAMESPACE { ns_tok = ln.token; }
        if ln.kind == N_VARIABLE && !(ln.right >= 0 && (opt_literal(p, ln.right) || p.nodes[ln.right].kind == N_STRING)) {
            has_gvar = true;
            if dline[i] < first_gl { first_gl = dline[i]; }
            if dline[i] > last_gl { last_gl = dline[i]; }
        }
        if lazy_idx[i] >= 0 {
            let lt = toks[lazy_idx[i]];
            let bo = lt.start;
            let bc = lt.integer as i32;
            let body_bytes = raw[bo..bc + 1];
            let has_sl = ws_bytes_contain(body_bytes, "src_line");
            let elig = ws_fn_is_eligible(p, c, live_d);
            ws.skel_fns.push(WsSkelFn {
                fn_node: live_d,
                tok_idx: lazy_idx[i],
                body_open: bo,
                body_close: bc,
                open_line: lt.line,
                has_src_line: has_sl,
                can_fast: elig,
            });
        }
        live_d = ln.next;
    }
    if live_d >= 0 { return false; }

    ws.file_has_global_var[sid] = has_gvar;
    ws.file_first_global_line[sid] = first_gl;
    ws.file_last_global_line[sid] = last_gl;
    ws.file_ns_tok[sid] = ns_tok;
    ws.file_raw_start[sid] = raw_start;
    ws.file_raw_len[sid] = raw.len;
    ws.file_tok_start[sid] = tok_start as i32;
    ws.file_tok_count[sid] = toks.len as i32;
    ws.file_fn_start[sid] = fn_start as i32;
    ws.file_fn_count[sid] = (ws.skel_fns.len - fn_start) as i32;
    ws.file_indexed[sid] = true;
    return true;
}

fn ws_push_unique_i32(arr: i32[>..]&, v: i32) {
    for x in arr { if x == v { return; } }
    arr.push(v);
}

// Walk a checked function body to collect local symbols (to tombstone), pre-W0
// callees (for reachability guard), specialization call order, and detect nested functions/closures.
fn ws_scan_old_body(p: const Program&, fn_node: i64, w0_nodes: i64, root: i64,
                    local_syms: i32[>..]&, callees: i32[>..]&, spec_order: i32[>..]&, has_nested_fn: bool&) {
    var stack: i32[>..] = [];
    if root >= 0 { stack.push(root as i32); }
    while stack.len > 0 {
        let nid = stack.pop();
        if nid < 0 || nid >= p.nodes.len { continue; }
        let n: const Node& = p.nodes[nid];
        let k = n.kind;
        if k == N_FUNCTION || k == N_FUNCTION_VALUE {
            has_nested_fn = true;
            continue;
        }
        if n.symbol >= 0 && n.symbol < p.symbols.len {
            let sym: const Symbol& = p.symbols[n.symbol];
            if sym.owner == fn_node && (sym.flags & S_PARAMETER) == 0 &&
               (k == N_VARIABLE || k == N_FOR || k == N_PATTERN || k == N_ARM || k == N_PARAM) {
                local_syms.push(n.symbol);
            }
            if (k == N_CALL || k == N_NAME) && (sym.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION &&
               sym.node >= 0 && sym.node < w0_nodes && sym.node != fn_node {
                callees.push(n.symbol);
                if node_origin(p, sym.node) >= 0 { ws_push_unique_i32(spec_order, sym.node as i32); }
            }
        }
        // Push in reverse of AST pre-order so stack pops in canonical left-to-right source order!
        if n.next >= 0 && nid != root { stack.push(n.next); }
        if n.third >= 0 { stack.push(n.third); }
        if n.right >= 0 { stack.push(n.right); }
        if n.left >= 0 { stack.push(n.left); }
        if n.first >= 0 { stack.push(n.first); }
    }
}

fn ws_scan_new_callees(p: const Program&, fn_node: i64, w0_nodes: i64, root: i64,
                       callees: i32[>..]&, spec_order: i32[>..]&, has_nested_fn: bool&) {
    var stack: i32[>..] = [];
    if root >= 0 { stack.push(root as i32); }
    while stack.len > 0 {
        let nid = stack.pop();
        if nid < 0 || nid >= p.nodes.len { continue; }
        let n: const Node& = p.nodes[nid];
        let k = n.kind;
        if k == N_FUNCTION || k == N_FUNCTION_VALUE { has_nested_fn = true; continue; }
        if (k == N_CALL || k == N_NAME) && n.symbol >= 0 && n.symbol < p.symbols.len {
            let sym: const Symbol& = p.symbols[n.symbol];
            if (sym.flags & (S_FUNCTION | S_BUILTIN)) == S_FUNCTION &&
               sym.node >= 0 && sym.node < w0_nodes && sym.node != fn_node {
                callees.push(n.symbol);
                if node_origin(p, sym.node) >= 0 { ws_push_unique_i32(spec_order, sym.node as i32); }
            }
        }
        if n.next >= 0 && nid != root { stack.push(n.next); }
        if n.third >= 0 { stack.push(n.third); }
        if n.right >= 0 { stack.push(n.right); }
        if n.left >= 0 { stack.push(n.left); }
        if n.first >= 0 { stack.push(n.first); }
    }
}

fn ws_specs_same_order(a: const i32[:], b: const i32[:]) -> bool {
    if a.len != b.len { return false; }
    for i in 0..a.len { if a[i] != b[i] { return false; } }
    return true;
}

// Error-path helper: check whether `target_sym` is referenced inside any generic specialization body.
fn ws_fn_referenced_by_spec(p: const Program&, c: const Checker&, fn_node: i64) -> bool {
    if fn_node < 0 || fn_node >= p.nodes.len { return false; }
    let target_sym = p.nodes[fn_node].symbol;
    if target_sym < 0 { return false; }
    var stack: i32[>..] = [];
    for sp in c.specializations {
        if sp.symbol < 0 || sp.symbol >= p.symbols.len { continue; }
        let snode = p.symbols[sp.symbol].node;
        if snode < 0 || snode >= p.nodes.len { continue; }
        let body = p.nodes[snode].right;
        if body < 0 { continue; }
        stack.clear();
        stack.push(body);
        while stack.len > 0 {
            let nid = stack.pop();
            if nid < 0 || nid >= p.nodes.len { continue; }
            let n: const Node& = p.nodes[nid];
            if n.symbol == target_sym { return true; }
            if n.next >= 0 && nid != body { stack.push(n.next); }
            if n.first >= 0 { stack.push(n.first); }
            if n.left >= 0 { stack.push(n.left); }
            if n.right >= 0 { stack.push(n.right); }
            if n.third >= 0 { stack.push(n.third); }
        }
    }
    return false;
}

fn ws_callees_subset(old_c: const i32[:], new_c: const i32[:]) -> bool {
    for sym in old_c {
        var found = false;
        for ns in new_c { if ns == sym { found = true; break; } }
        if !found { return false; }
    }
    return true;
}

// Try to apply an in-place edit for a single changed source file `sid`.
// Returns:
//   1 = fast-path parse + typecheck + validation succeeded cleanly (ready for lifetime + opt + codegen)
//   0 = edited function(s) produced diagnostics (already emitted on p.diagnostics; caller prints & calls ws_rollback)
//  -1 = not eligible for in-place fast path (already rolled back; caller falls back to full watch rebuild)
fn ws_try_apply_edit(p: Program&, c: Checker&, ws: WatchSession&, cg_store: CgWsModuleStore&,
                     probe_idx: i64, sid: i64, new_raw_in: const u8[>..]&, new_raw_start: i64, new_raw_len: i64,
                     parsed_ns: i64&, checked_ns: i64&) -> i64 {
    if !ws.active || sid < 0 || sid >= p.sources.len { return -1; }
    // Decline fast path if editing a file that holds baseline warnings (keeps warning line numbers exact).
    for w in p.warnings {
        if w.source == sid { return -1; }
    }
    var new_raw_buf: u8[>..] = [];
    new_raw_buf.append(new_raw_in[new_raw_start..new_raw_start + new_raw_len]);
    let new_raw: const u8[:] = new_raw_buf[..];
    // If a patch is currently live on a DIFFERENT file, commit it if within tail budget, else fallback.
    var reverted_same_sid = false;
    if ws.has_patch {
        if ws.patch_sid == sid {
            ws_rollback(p, c, ws, cg_store, false);
            reverted_same_sid = true;
        } else {
            if p.nodes.len > ws.initial_nodes * 6 / 5 + 65536 || p.tokens.len > ws.w0_tokens + 262144 {
                ws_rollback(p, c, ws, cg_store, true);
                return -1;
            }
            // Commit previous patch on patch_sid: invalidate its skeleton cache so it re-indexes if edited again.
            ws_life_commit_patch(p);
            if ws.cg_fallback_used {
                ws.cg_sym_ids.clear(); ws.cg_sym_ids.append(ws.undo_cg_fb_sym_ids);
                ws.cg_sym_pre.clear(); ws.cg_sym_pre.append(ws.undo_cg_fb_sym_pre);
                ws.cg_sym_post.clear(); ws.cg_sym_post.append(ws.undo_cg_fb_sym_post);
                ws.cg_node_ids.clear(); ws.cg_node_ids.append(ws.undo_cg_fb_node_ids);
                ws.cg_node_pre.clear(); ws.cg_node_pre.append(ws.undo_cg_fb_node_pre);
                ws.cg_node_post.clear(); ws.cg_node_post.append(ws.undo_cg_fb_node_post);
                ws.undo_cg_fb_sym_ids.clear(); ws.undo_cg_fb_sym_pre.clear(); ws.undo_cg_fb_sym_post.clear();
                ws.undo_cg_fb_node_ids.clear(); ws.undo_cg_fb_node_pre.clear(); ws.undo_cg_fb_node_post.clear();
                ws.cg_fallback_used = false;
            } else {
                cg_ws_commit_patch(p, cg_store, ws.cg_sym_ids, ws.cg_sym_pre, ws.cg_sym_post, ws.cg_node_ids, ws.cg_node_pre, ws.cg_node_post);
            }
            ws.file_indexed[ws.patch_sid] = false;
            ws.undo_toks.clear(); ws.undo_nodes.clear(); ws.undo_syms.clear();
            ws.undo_vars.clear(); ws.undo_reparses.clear();
            ws.undo_eff_fns.clear(); ws.undo_eff_lists.clear(); ws.undo_rr_lists.clear(); ws.undo_backedges.clear();
            ws.undo_scope_ids.clear(); ws.undo_scope_decls.clear();
            ws.undo_rk_fns.clear(); ws.undo_rk_vals.clear();
            ws.pending_fn_indices.clear(); ws.pending_fn_nodes.clear();
            ws.pending_old_bodies.clear(); ws.pending_new_bodies.clear();
            ws.pending_w0_nodes_fn.clear(); ws.pending_w0_syms_fn.clear();
            ws.undo_sid = -1; ws.undo_probe_idx = -1;
            ws.has_patch = false; ws.patch_sid = -1;
            ws_record_watermark(p, c, ws, ws_scope_parents.len, ws_pool_references.len);
            ws_life_sync_w0(p, ws.w0_types, ws.w0_nodes, ws.w0_symbols, ws.w0_scope_parents);
        }
    }

    let t0 = clock_ns();
    if !ws_index_file(p, c, ws, sid) { return -1; }
    let old_raw_start0 = ws.file_raw_start[sid];
    let old_raw0 = ws.skel_text[old_raw_start0..old_raw_start0 + ws.file_raw_len[sid]];
    if reverted_same_sid && same_bytes(new_raw, old_raw0) {
        if probe_idx >= 0 && probe_idx < watch_probes.len {
            watch_update_probe_bytes(probe_idx, true, new_raw);
        }
        parsed_ns = clock_ns() - t0;
        checked_ns = 0;
        return 2;
    }

    var new_toks: Token[>..] = [];
    var new_lazy: i32[>..] = [];
    var new_main: bool[>..] = [];
    var new_kind: i32[>..] = [];
    var new_line: i32[>..] = [];
    if !ws_parse_skeleton(new_raw, new_toks, new_lazy, new_main, new_kind, new_line) { return -1; }

    let old_tok_start = ws.file_tok_start[sid];
    let old_tok_count = ws.file_tok_count[sid];
    if new_toks.len != old_tok_count { return -1; }

    let old_raw_start = ws.file_raw_start[sid];
    let old_raw = ws.skel_text[old_raw_start..old_raw_start + ws.file_raw_len[sid]];
    let fn_start = ws.file_fn_start[sid];
    let fn_count = ws.file_fn_count[sid];

    // Map each skeleton token index to its WsSkelFn index (or -1) and diff token-by-token!
    var edited_fi: i32[>..] = [];
    var edited_new_open: i32[>..] = [];
    var edited_new_close: i32[>..] = [];
    var edited_new_line: i32[>..] = [];
    var fn_cursor: i64 = 0;
    var any_line_shift = false;
    var first_shift_old_line: i32 = 2147483647;
    var cum_line_delta: i32 = 0;

    for ti in 0..old_tok_count {
        let ot = ws.skel_tokens[old_tok_start + ti];
        let nt = new_toks[ti];
        if ot.kind != nt.kind { return -1; }
        if ot.kind == T_LAZY_BODY {
            // Find corresponding WsSkelFn entry (skipped sid > 0 main won't be in skel_fns).
            var matched_fi: i64 = -1;
            if fn_cursor < fn_count && ws.skel_fns[fn_start + fn_cursor].tok_idx == ti {
                matched_fi = fn_start + fn_cursor;
                fn_cursor += 1;
            }
            let ob = old_raw[ot.start..ot.integer + 1];
            let nb = new_raw[nt.start..nt.integer + 1];
            if !same_bytes(ob, nb) {
                if matched_fi < 0 { return -1; }
                let sf = ws.skel_fns[matched_fi];
                if !sf.can_fast { return -1; }
                edited_fi.push(matched_fi as i32);
                edited_new_open.push(nt.start);
                edited_new_close.push(nt.integer as i32);
                edited_new_line.push(nt.line);
            } else if matched_fi >= 0 {
                if nt.line - ot.line != cum_line_delta { return -1; }
                if nt.line != ot.line && ws.skel_fns[matched_fi].has_src_line { return -1; }
            }
            // Check if line delta changed across this body.
            let next_ti = ti + 1;
            if next_ti < old_tok_count {
                let ld = new_toks[next_ti].line - ws.skel_tokens[old_tok_start + next_ti].line;
                if ld != cum_line_delta {
                    if !any_line_shift { first_shift_old_line = ot.line; }
                    any_line_shift = true;
                    cum_line_delta = ld;
                }
            }
        } else {
            if nt.line - ot.line != cum_line_delta { return -1; }
            if !same_bytes(old_raw[ot.start..ot.end], new_raw[nt.start..nt.end]) { return -1; }
        }
    }
    if fn_cursor != fn_count { return -1; }
    // If a global variable in this file sits after a line shift, fall back so global-init line numbers stay exact.
    if any_line_shift && ws.file_has_global_var[sid] && ws.file_last_global_line[sid] >= first_shift_old_line {
        return -1;
    }
    // Cap fast path at <= 8 edited functions in one save (otherwise full rebuild is better).
    if edited_fi.len == 0 || edited_fi.len > 8 { return -1; }
    ws.last_any_line_shift = any_line_shift;

    // Flip baseline -O0 nodes and codegen-mutated flags to exact pre-opt/pre-codegen state.
    if opt_ws_valid && !opt_ws_flip_to_pre(p) { return -1; }
    ws_restore_pre_cg_flags(p, ws);

    // Begin patching! Record source + probe undo state.
    ws.has_patch = true;
    ws.patch_sid = sid;
    ws.undo_sid = sid;
    ws.undo_src = p.sources[sid];
    ws.undo_src_mod = if sid < watch_source_modules.len { watch_source_modules[sid] } else { -1 };
    if sid < watch_source_modules.len { watch_source_modules[sid] = -1; }
    ws.undo_probe_idx = probe_idx;
    if probe_idx >= 0 && probe_idx < watch_probes.len {
        ws.undo_probe_data = watch_probes[probe_idx].data;
        ws.undo_probe_size = watch_probes[probe_idx].size;
        ws.undo_probe_present = watch_probes[probe_idx].present;
        watch_update_probe_bytes(probe_idx, true, new_raw);
    }

    // Append new_raw to p.text and update p.sources[sid].
    let old_text_start = ws.undo_src.text_start;
    let old_text_end = old_text_start + ws.undo_src.text_len;
    let new_text_start = p.text.len;
    p.text.append(new_raw);
    p.sources[sid].text_start = new_text_start;
    p.sources[sid].text_len = new_raw.len;

    // Shift tokens in sid so offsets/lines match new_raw (journaled in ws.undo_toks).
    let base_dt = new_text_start - old_text_start;
    let tok_end = ws.undo_src.token_end;
    var ef_pos: i64 = 0;
    var cur_byte_delta: i64 = 0;
    var cur_line_delta: i64 = 0;
    for tid in ws.undo_src.token_start..tok_end {
        let t = p.tokens[tid];
        // Skip old bodies. Their text stays in place for long identifier comparisons.
        if t.start < old_text_start || t.start >= old_text_end { continue; }
        let rel_start = t.start - old_text_start;
        while ef_pos < edited_fi.len && rel_start > ws.skel_fns[edited_fi[ef_pos]].body_close {
            let sf = ws.skel_fns[edited_fi[ef_pos]];
            let old_len = sf.body_close - sf.body_open;
            let new_len = edited_new_close[ef_pos] - edited_new_open[ef_pos];
            cur_byte_delta += new_len - old_len;
            // Compute line delta from skeleton token immediately after this body.
            let next_sk = sf.tok_idx + 1;
            if next_sk < old_tok_count {
                cur_line_delta = new_toks[next_sk].line - ws.skel_tokens[old_tok_start + next_sk].line;
            }
            ef_pos += 1;
        }
        // Skip tokens strictly inside an edited function's OLD body (its AST is replaced).
        if ef_pos < edited_fi.len {
            let sf = ws.skel_fns[edited_fi[ef_pos]];
            if rel_start >= sf.body_open && rel_start <= sf.body_close { continue; }
        }
        let dt = base_dt + cur_byte_delta;
        if dt != 0 || cur_line_delta != 0 {
            ws.undo_toks.push(WsTokUndo { id: tid as i32, start: t.start, end: t.end, line: t.line, text_start: t.text_start, integer: t.integer });
            p.tokens[tid].start = (t.start + dt) as i32;
            p.tokens[tid].end = (t.end + dt) as i32;
            p.tokens[tid].line = (t.line + cur_line_delta) as i32;
            if t.kind == T_LAZY_BODY { p.tokens[tid].integer = t.integer + dt; }
            if t.kind != T_IDENT && t.text_start >= old_text_start && t.text_start < old_text_end {
                p.tokens[tid].text_start = (t.text_start + dt) as i32;
            }
        }
    }

    // Parse each edited function's new body directly into p.tokens / p.nodes above W0.
    let ns_tok = ws.file_ns_tok[sid];
    ws.pending_fn_indices.clear(); ws.pending_fn_nodes.clear();
    ws.pending_old_bodies.clear(); ws.pending_new_bodies.clear();
    ws.pending_w0_nodes_fn.clear(); ws.pending_w0_syms_fn.clear();

    for ei in 0..edited_fi.len {
        let fi = edited_fi[ei];
        let fn_node = ws.skel_fns[fi].fn_node;
        let open_tok = p.tokens.len;
        p.tokens.push(Token {
            integer: new_text_start + edited_new_close[ei],
            start: (new_text_start + edited_new_open[ei]) as i32,
            end: (new_text_start + edited_new_open[ei] + 1) as i32,
            line: edited_new_line[ei],
            source: sid as u16,
            kind: T_LAZY_BODY as u8,
        });
        let diag0 = p.diagnostics.len;
        let warn0 = p.warnings.len;
        let new_body = parse_node(p, N_BLOCK, open_tok);
        let old_node_saved = p.nodes[fn_node];
        ws.undo_nodes.push(WsNodeUndo { id: fn_node, node: old_node_saved, named_results: node_named_results(p, fn_node) });
        parse_lex_block_body(p, open_tok, open_tok + 1, ns_tok, fn_node, new_body);
        if p.saw_inline_checkfree {
            ws_rollback(p, c, ws, cg_store, true);
            return -1;
        }
        if p.diagnostics.len > diag0 {
            parsed_ns = clock_ns() - t0;
            checked_ns = 0;
            return 0;
        }
        if p.warnings.len > warn0 {
            ws_rollback(p, c, ws, cg_store, true);
            return -1;
        }
        ws.pending_fn_indices.push(fi);
        ws.pending_fn_nodes.push(fn_node);
        ws.pending_old_bodies.push(old_node_saved.right);
        ws.pending_new_bodies.push(new_body as i32);
    }
    let t_parsed = clock_ns();
    parsed_ns = t_parsed - t0;

    // Flip baseline -O0 nodes to pre-opt before typechecking/lifetimes (if needed).
    // Note: checking F reads only signatures of unchanged callees, not their bodies,
    // and Batch 1A calls check_lifetimes on pre-opt Program right after this function.
    // Stage 2: O(edited-fn) in-place typecheck + validation.
    let val_types0 = p.types.len;
    let val_nodes0 = ws.w0_nodes;
    for ei in 0..ws.pending_fn_nodes.len {
        let fn_node = ws.pending_fn_nodes[ei];
        let old_body = ws.pending_old_bodies[ei];
        let new_body = ws.pending_new_bodies[ei];
        let was_reachable = (p.nodes[fn_node].flags & F_REACHABLE) != 0;

        if !was_reachable && (p.reachable_program || p.c_host) {
            // Unreached function under --reachable-program or --header: not checked or emitted!
            p.nodes[fn_node].right = new_body;
            ws.pending_w0_nodes_fn.push(p.nodes.len);
            ws.pending_w0_syms_fn.push(p.symbols.len);
            continue;
        }

        // Snapshot baseline summary & scan old body for local symbols + callees.
        let old_ok, old_flags, old_ret_tid, old_eff_h, old_rr_h = wchk_fn_summary(p, c, fn_node);
        if !old_ok { ws_rollback(p, c, ws, cg_store, true); return -1; }

        var old_locals: i32[>..] = [];
        var old_callees: i32[>..] = [];
        var old_specs: i32[>..] = [];
        var old_nested = false;
        ws_scan_old_body(p, fn_node, ws.w0_nodes, old_body, old_locals, old_callees, old_specs, old_nested);
        if old_nested { ws_rollback(p, c, ws, cg_store, true); return -1; }

        // Tombstone old local symbols (saved in undo_syms).
        for ls in old_locals {
            ws.undo_syms.push(WsSymUndo { id: ls, sym: p.symbols[ls] });
            p.symbols[ls].owner = -2;
            p.symbols[ls].node = -1;
            p.symbols[ls].flags = 0;
            p.symbols[ls].type_id = -1;
        }

        // Save & reset parameter Checker variable use sites.
        var pm = p.nodes[fn_node].first;
        while pm >= 0 {
            let psym = p.nodes[pm].symbol;
            if psym >= 0 {
                let pvi = check_variable_index(c, psym);
                if pvi >= 0 {
                    ws.undo_vars.push(WsVarUndo {
                        vi: pvi as i32,
                        lit_use: c.variables[pvi].literal_use,
                        nonneg_use: c.variables[pvi].nonnegative_use,
                        write_use: c.variables[pvi].writable_use,
                    });
                    c.variables[pvi].literal_use = -1;
                    c.variables[pvi].nonnegative_use = -1;
                    c.variables[pvi].writable_use = -1;
                }
            }
            pm = p.nodes[pm].next;
        }

        // Save & clear effects, return_roots, backedges, reparse caches, scope decl_count.
        let old_eff = if fn_node < c.effect_lists.len { c.effect_lists[fn_node] } else { CheckEffectList {} };
        let old_rr = if fn_node < c.return_root_lists.len { c.return_root_lists[fn_node] } else { CheckEffectList {} };
        let old_be = if fn_node < c.backedges.len { c.backedges[fn_node] } else { false };
        ws.undo_eff_fns.push(fn_node);
        ws.undo_eff_lists.push(old_eff);
        ws.undo_rr_lists.push(old_rr);
        ws.undo_backedges.push(old_be);
        if fn_node < c.effect_lists.len {
            var at = old_eff.first;
            while at >= 0 {
                let ef = c.effects[at]; at = ef.next;
                check_effect_remove(c, fn_node, ef.root, ef.kind);
            }
            c.effect_lists[fn_node] = CheckEffectList {};
        }
        if fn_node < c.return_root_lists.len { c.return_root_lists[fn_node] = CheckEffectList {}; }
        if fn_node < c.backedges.len { c.backedges[fn_node] = false; }
        if fn_node < watch_chk_sum_memo.len { watch_chk_sum_memo[fn_node].valid = false; }
        if fn_node < watch_fn_replay_key.len {
            ws.undo_rk_fns.push(fn_node);
            ws.undo_rk_vals.push(watch_fn_replay_key[fn_node]);
            watch_fn_replay_key[fn_node] = ws.edit_rk_seq;
            ws.edit_rk_seq -= 1;
        }

        let old_rtok = if fn_node < c.reparse_body_tok.len { c.reparse_body_tok[fn_node] } else { -1 };
        let old_rnode = if fn_node < c.reparse_body_node.len { c.reparse_body_node[fn_node] } else { -1 };
        ws.undo_reparses.push(WsReparseUndo { fn_node: fn_node, tok: old_rtok, node: old_rnode });
        if fn_node < c.reparse_body_tok.len { c.reparse_body_tok[fn_node] = -1; }
        if fn_node < c.reparse_body_node.len { c.reparse_body_node[fn_node] = -1; }

        let fn_scope = p.nodes[fn_node].scope;
        let old_sdecl = c.scopes[fn_scope].decl_count;
        ws.undo_scope_ids.push(fn_scope);
        ws.undo_scope_decls.push(old_sdecl);

        let clear_flags = F_CHECKED | F_DIVERGES | F_RETURNS | F_CAPTURE | F_NONLOCAL | F_BROKEN;
        p.nodes[fn_node].flags &= ~clear_flags;
        p.nodes[fn_node].right = new_body;

        let fn_nodes0 = p.nodes.len;
        let fn_syms0 = p.symbols.len;
        ws.pending_w0_nodes_fn.push(new_body);
        ws.pending_w0_syms_fn.push(fn_syms0);

        let diag0 = p.diagnostics.len;
        let warn0 = p.warnings.len;
        watch_chk_replay_active = false;
        watch_chk_rec_active = false;
        c.watch_inplace_target = fn_node;
        c.watch_inplace_w0_nodes = ws.w0_nodes;
        c.watch_inplace_tainted = false;
        c.in_unreached = !was_reachable;
        c.unreached_marked.clear();

        check_function(p, c, fn_node);

        if !was_reachable {
            for um in c.unreached_marked { p.nodes[um].flags &= ~F_REACHABLE; }
            c.unreached_marked.clear();
            c.in_unreached = false;
        }
        let tainted = c.watch_inplace_tainted;
        c.watch_inplace_target = -1;
        c.watch_inplace_tainted = false;

        // Check side-effect guards!
        let side_changed = tainted ||
            c.specializations.len != ws.w0_specs ||
            c.operation_functions.len != ws.w0_ops ||
            p.sources.len != ws.w0_sources ||
            c.defers.count != ws.w0_defers ||
            c.needs.len != ws.w0_needs ||
            c.environments.len != ws.w0_envs ||
            c.outer_exits.len != ws.w0_outer_exits ||
            c.literal_uses.len != ws.w0_lit_uses ||
            c.pointees.len != ws.w0_pointees ||
            c.implicit_types.count != ws.w0_implicit_types ||
            c.component_symbols.len != ws.w0_comp_syms ||
            c.format_symbols.len != ws.w0_fmt_syms ||
            c.render_hooks.len != ws.w0_render_hooks ||
            c.scopes[fn_scope].decl_count != old_sdecl ||
            c.expansion_nodes != ws.w0_expansion_nodes ||
            p.warnings.len != warn0;

        if p.diagnostics.len > diag0 {
            if side_changed || ws_fn_referenced_by_spec(p, c, fn_node) { ws_rollback(p, c, ws, cg_store, true); return -1; }
            checked_ns = clock_ns() - t_parsed;
            return 0;
        }
        if side_changed { ws_rollback(p, c, ws, cg_store, true); return -1; }

        // Reachability & specialization-order exactness guard.
        var new_callees: i32[>..] = [];
        var new_specs: i32[>..] = [];
        var new_nested = false;
        ws_scan_new_callees(p, fn_node, ws.w0_nodes, new_body, new_callees, new_specs, new_nested);
        if new_nested || !ws_callees_subset(old_callees[..], new_callees[..]) || !ws_specs_same_order(old_specs[..], new_specs[..]) {
            ws_rollback(p, c, ws, cg_store, true);
            return -1;
        }

        // Summary invariance guard!
        if fn_node < watch_chk_sum_memo.len { watch_chk_sum_memo[fn_node].valid = false; }
        let new_ok, new_flags, new_ret_tid, new_eff_h, new_rr_h = wchk_fn_summary(p, c, fn_node);
        if !new_ok || new_flags != old_flags || !check_same_type(p, new_ret_tid, old_ret_tid) ||
           new_eff_h != old_eff_h || new_rr_h != old_rr_h {
            ws_rollback(p, c, ws, cg_store, true);
            return -1;
        }
    }

    // Incremental validation over ONLY newly created types and nodes!
    let prev_has_opt = ws.val_has_optional;
    let prev_has_idx = ws.val_has_index_owners;
    if p.types.len > val_types0 {
        check_validate_prepare_types_range(p, val_types0, ws.val_elem_bad, ws.val_has_optional, ws.val_has_index_owners);
        if ws.val_has_optional != prev_has_opt || ws.val_has_index_owners != prev_has_idx {
            ws_rollback(p, c, ws, cg_store, true);
            return -1;
        }
        // Check no unresolved empty array types among new types.
        for tid in val_types0..p.types.len {
            let t: const Type& = p.types[tid];
            if t.kind == TY_ARRAY && t.element < 0 { ws_rollback(p, c, ws, cg_store, true); return -1; }
            if t.kind == TY_REF && t.length_storage >= 0 && t.pool >= 0 { ws_rollback(p, c, ws, cg_store, true); return -1; }
        }
    }
    var has_exp = ws.val_has_export;
    check_validate_nodes_range(p, val_nodes0, p.nodes.len, ws.val_elem_bad[..], ws.val_has_optional, false, has_exp);
    if p.has_checked_checkfree || has_exp != ws.val_has_export {
        ws_rollback(p, c, ws, cg_store, true);
        return -1;
    }
    if p.diagnostics.len > 0 {
        checked_ns = clock_ns() - t_parsed;
        return 0;
    }

    // Extend ws_scope_parents / ws_scope_depths / ws_scope_functions for newly added local scopes.
    let sc_end = c.scopes.len;
    if sc_end > ws_scope_parents.len {
        let sc0 = ws_scope_parents.len;
        ws_scope_parents.resize(sc_end, -1);
        ws_scope_depths.resize(sc_end, 0);
        ws_scope_functions.resize(sc_end, -1);
        for si in sc0..sc_end {
            let sc: const CheckScope& = c.scopes[si];
            ws_scope_parents[si] = sc.parent;
            ws_scope_depths[si] = sc.depth;
            ws_scope_functions[si] = sc.function_node;
        }
    }

    watch_reused = if p.sources.len > 0 { p.sources.len - 1 } else { 0 };
    let reused_fns = ws.total_checked_fns - ws.pending_fn_nodes.len;
    watch_reused_bodies = if reused_fns > 0 { reused_fns } else { 0 };
    watch_reused_chk_bodies = watch_reused_bodies;

    checked_ns = clock_ns() - t_parsed;
    return 1;
}
