// A recorded call instruction stands for an already settled class call.
// Its ticket checks the callee and original assumption/replay certificates.
// The executable region still emits each ordered read and call dependency.
var call_regions = false;
var call_region_trace = false;
var call_region_used_held = false;
var call_region_callees: i64 = 0;
var call_region_order: u8[>..] = [];
// Captured class edges; rejected entry, assumptions, or effects;
// skipped class edges including those that have a store summary.
var call_region_counts: i64[6] = [0; 6];

fn call_regions_start(units: const u8[:]) {
    call_regions = same_bytes(units, "calls");
    var option: u8[>..] = [];
    call_region_trace = call_regions && env("GOOSE_REGION_CALL_TRACE", option);
    call_region_order.clear();
    for i in 0..call_region_counts.len { call_region_counts[i] = 0; }
}

fn call_regions_emit() {
    if call_region_trace && call_region_order.len > 0 { write_stderr(call_region_order); }
    if !call_regions || region_mode == 0 { return; }
    var out: u8[>..] = [];
    out.append("CALLREGION");
    for c in call_region_counts { out.push(' '); dbg_num(out, c); }
    out.push('\n'); write_stderr(out);
}

recursive fn call_region_tree(p: Program&, l: Lifetimes&, at: i64, budget: i64&) -> bool {
    if at < 0 { return true; }
    if budget == 0 || at >= l.node_flags.len { return false; }
    budget -= 1;
    if (l.node_flags[at] & NF_INERT) != 0 { return true; }
    let n: const Node& = p.nodes[at];
    if n.kind == N_NAME {
        if n.symbol < 0 { return false; }
        let sym: const Symbol& = p.symbols[n.symbol];
        return sym.owner == l.frames[l.frame].function_node &&
            (sym.flags & (S_GLOBAL | S_FUNCTION | S_TYPE | S_BUILTIN | S_CAPTURE)) == 0;
    }
    if n.kind == N_MEMBER || n.kind == N_UNARY || n.kind == N_CAST || n.kind == N_RESULT {
        return call_region_tree(p, l, n.left, budget);
    }
    if n.kind == N_INDEX || n.kind == N_SLICE {
        return (n.right < 0 || (l.node_flags[n.right] & NF_INERT) != 0) &&
            (n.third < 0 || (l.node_flags[n.third] & NF_INERT) != 0) &&
            call_region_tree(p, l, n.left, budget);
    }
    if n.kind == N_CALL && n.symbol >= 0 && (n.flags & F_DISPATCH) == 0 {
        let sym: const Symbol& = p.symbols[n.symbol];
        if sym.node < 0 || sym.owner >= 0 || (sym.flags & S_BUILTIN) != 0 { return false; }
        var child = n.first;
        while child >= 0 {
            if !call_region_tree(p, l, child, budget) { return false; }
            child = p.nodes[child].next;
        }
        return true;
    }
    return n.kind == N_INTEGER || n.kind == N_BOOL || n.kind == N_NULL || n.kind == N_FLOAT ||
           n.kind == N_EMPTY || n.kind == N_STRING;
}

fn call_region_shape(p: Program&, l: Lifetimes&, node: i64) -> i64 {
    var budget: i64 = 48;
    return if call_region_tree(p, l, node, budget) { 48 - budget } else { 0 };
}

fn call_region_cycle_stable(l: Lifetimes&, target: i64) -> bool {
    // A settled recursive call is safe here only when it would neither
    // reenter that cycle nor link an additional caller into it.
    if !l.frames[target].recursive_call { return true; }
    let head = life_cycle_head(l, target);
    var at = l.frame;
    while at > 0 {
        if life_cycle_head(l, at) == head { return false; }
        at = l.frames[at].parent;
    }
    return true;
}

// This uses the ordinary assumption and replay certificates. The region's
// own recorded inputs establish that the call still has this signature.
fn call_region_ready(l: Lifetimes&, sig: i64, stamp: i64, summary: i64, reading: bool) -> bool {
    let cs: const LifeCallSig& = l.call_sigs[sig];
    let target = cs.frame as i64;
    let tf: const LifeFrame& = l.frames[target];
    if tf.active || tf.checked_revision != l.pass || tf.dep_change_stamp != stamp ||
       tf.summary_version != summary || !call_region_cycle_stable(l, target) { return false; }
    let newest = l.function_frames[tf.function_node] as i64;
    if newest < 0 || l.frames[newest].has_concrete ||
       life_class_active(l, tf.function_node, tf.selected_result) >= 0 { return false; }
    let activation = l.frames[l.frame].activation;
    if tf.assumptions >= 0 {
        let island_stored = if tf.has_gs_assume || l.unknown_stores { l.frames[l.island].stored_version }
                            else { -1 - l.frames[l.island].alias_ver };
        if !cs.checked_discovery || cs.checked_assumes != tf.noncautious_ver ||
           cs.checked_island_act != -2 && cs.checked_island_act != activation ||
           cs.checked_island_stored != island_stored { return false; }
        if cs.checked_roots_count < 0 {
            if cs.checked_epoch != l.held_epoch { return false; }
        } else if (tf.has_gs_assume || tf.has_deep_assume) && cs.checked_epoch != l.held_epoch {
            let first = cs.checked_roots_first as i64;
            for i in first..first + cs.checked_roots_count {
                let root = l.chk_dep_roots[i] as i64;
                if root < l.root_stamps.len && l.root_stamps[root] > cs.checked_stamp { return false; }
            }
        }
    }
    if tf.first_summary < 0 && tf.first_read < 0 { return true; }
    if l.frames[l.frame].recursive_call || l.activations >= 1073741824 ||
       tf.disc_shallow_ver != summary || !tf.disc_stores_shallow { return false; }
    return cs.replayed_caller == l.frame && cs.replayed_sum_ver == summary &&
           cs.replayed_glob == l.global_epoch &&
           cs.replayed_cells == l.frames[l.frame].parameter_version &&
           cs.replayed_rec == l.recursion_epoch &&
           cs.replayed_rp == reading && cs.replayed_epoch == -2;
}

fn call_region_state(l: Lifetimes&, target: i64, site: i64) {
    if !call_region_trace || !l.discovery || region_frame < 0 || l.frame != region_frame { return; }
    let frame: const LifeFrame& = l.frames[target];
    var h: u64 = 0;
    var cell = frame.first_cell;
    while cell >= 0 {
        let c: const LifeCell& = l.cells[cell];
        h = dbg_mix(h, cell); h = dbg_set(l, h, c.refs); h = dbg_set(l, h, c.live_refs);
        if c.live { h = dbg_mix(h, 1); }
        cell = c.next_frame;
    }
    call_region_order.append("CALLORDER");
    dbg_kv(call_region_order, "pass", l.pass);
    dbg_kv(call_region_order, "site", site);
    dbg_kv(call_region_order, "target", target);
    dbg_kv(call_region_order, "parent", frame.parent);
    dbg_kv(call_region_order, "destination", frame.destination);
    dbg_kv(call_region_order, "bindings", (h >> 1) as! i64);
    dbg_kv(call_region_order, "summary", frame.summary_version);
    dbg_kv(call_region_order, "revision", l.revision);
    call_region_order.push('\n');
}

fn call_region_reject(index: i64) {
    if !call_regions || !region_recording || region_invalid { return; }
    region_invalid = true;
    call_region_counts[index] += 1;
}

fn call_region_record(l: Lifetimes&, sig: i64, site: i64) {
    if !call_regions || !region_recording || region_invalid { return; }
    let target = l.call_sigs[sig].frame as i64;
    let f: const LifeFrame& = l.frames[target];
    if !call_region_ready(l, sig, f.dep_change_stamp, f.summary_version, l.reading_place > 0) {
        call_region_reject(3);
        return;
    }
    // Store the read context of each fully lowered call separately. A
    // nested call may be in the base of an access even if its region is not.
    region_add(6, sig, f.dep_change_stamp, f.summary_version);
    region_add(8, site, if l.reading_place > 0 { 1 } else { 0 });
    call_region_callees += 1;
    call_region_counts[0] += 1;
}

fn call_region_fast_marks(l: Lifetimes&, read: const RegionRead&, site: i64) {
    let target = l.call_sigs[read.id].frame as i64;
    call_region_state(l, target, site);
    l.dep_callee_stack.push(target);
    l.dep_callee_stamp_stack.push(read.first);
    call_region_counts[4] += 1;
    if l.frames[target].first_summary >= 0 { call_region_counts[5] += 1; }
}

recursive fn call_region_shallow(l: Lifetimes&, value: LifeValue, frame: i64) -> bool {
    if !life_set_is_shallow_for(l, frame, value.place) || !life_set_is_shallow_for(l, frame, value.refs) ||
       !life_set_is_shallow_for(l, frame, value.contents) || value.self_pools != 0 || value.relative_roots != 0 {
        return false;
    }
    var item = value.tuple;
    while item >= 0 {
        if !call_region_shallow(l, l.items[item].value, frame) { return false; }
        item = l.items[item].next;
    }
    return true;
}
