struct ScreenActivation {
    caller: i64 = -1, frame: i64, function_node: i64,
    pass: i64, validation: bool, was_discovered: bool,
    start: i64, child_ns: i64 = 0, ns: i64 = 0,
    calls: i64 = 0, active_calls: i64 = 0,
    reads: i64 = 0, field_reads: i64 = 0, effects: i64 = 0, stores: i64 = 0, changed_stores: i64 = 0,
    local_stores: i64 = 0, field_stores: i64 = 0, same_activation_stores: i64 = 0,
    shrinks: i64 = 0, assumes: i64 = 0, visits: i64 = 0, voids: i64 = 0,
    loops: i64 = 0, defers: i64 = 0, accesses: i64 = 0, maps: i64 = 0,
    map_items: i64 = 0, map_samples: i64 = 0, map_ns: i64 = 0, map_same: i64 = 0,
    revision: i64 = 0, summary: i64 = 0, state_changes: i64 = 0, stamp_changed: bool = false,
    incoming: i64 = 0, changed_calls: i64 = 0, returned_refs: bool = false,
    shape: u64 = 1469598103934665603,
}
struct ScreenEdge { from_node: i32, to_node: i32, frame: i32, sign: i32, activation: i32, phase: i32 }
var screen_activations: ScreenActivation[>..] = [];
var screen_edges: ScreenEdge[>..] = [];
var screen_current: i64 = -1;
var screen_map_counter: i64 = 0;
var screen_maps_blank: i64 = 0;
var screen_maps_inert: i64 = 0;
var screen_map_time: i64 = 0;
var screen_map_samples: i64 = 0;
var screen_map_results_same: i64 = 0;
var screen_map_same_time: i64 = 0;
var screen_disp: i64[256] = [0; 256];
var screen_shrink_time: i64[2] = [0; 2];
var screen_shrink_count: i64[2] = [0; 2];
var screen_map_hist: i64[12] = [0; 12];
var screen_serial: i64 = 0;

fn screen_begin(l: Lifetimes&, frame: i64, f: i64) -> i64 {
    let parent = screen_current;
    screen_current = screen_activations.len;
    screen_activations.push(ScreenActivation { caller: parent, frame: frame, function_node: f,
        pass: l.pass, validation: !l.discovery, was_discovered: l.frames[frame].discovered, start: clock_ns() });
    return screen_current;
}
fn screen_end(l: Lifetimes&, row: i64, rev: i64, summary: i64, stamp: i64) {
    let parent = screen_activations[row].caller;
    let elapsed = clock_ns() - screen_activations[row].start;
    screen_activations[row].ns = elapsed - screen_activations[row].child_ns;
    if parent >= 0 { screen_activations[parent].child_ns += elapsed; }
    screen_activations[row].revision = rev;
    screen_activations[row].summary = summary;
    screen_activations[row].stamp_changed = stamp != 0;
    if parent >= 0 && (summary != 0 || stamp != 0) { screen_activations[parent].changed_calls += 1; }
    screen_current = parent;
}
fn screen_call(l: Lifetimes&, target: i64, f: i64, sig: i64, active: bool) {
    if l.frame <= 0 { return; }
    screen_edges.push(ScreenEdge { from_node: l.frames[l.frame].function_node as i32, to_node: f as i32,
        frame: target as i32, sign: sig as i32, activation: screen_current as i32,
        phase: (if l.discovery { l.pass } else { 0 }) as i32 });
    if screen_current < 0 { return; }
    var row: ScreenActivation& = screen_activations[screen_current];
    row.calls += 1; if active { row.active_calls += 1; }
    row.shape = (row.shape ^ (f as! u64)) * 1099511628211;
}
fn screen_effect(l: Lifetimes&, effect: const LifeEffect&) {
    if screen_current < 0 { return; }
    var row: ScreenActivation& = screen_activations[screen_current];
    row.effects += 1;
    let count = l.sets[effect.places].count;
    var component: i64 = -1;
    if count == 1 {
        let alt: const LifeAlt& = l.alts[l.sets[effect.places].first];
        if alt.exact { component = alt.component; }
    }
    row.shape = (row.shape ^ (effect.kind as! u64) ^ ((count as! u64) << 8) ^
        ((component as! u64) << 24)) * 1099511628211;
    if effect.kind == 3 {
        row.reads += 1; if component >= 0 { row.field_reads += 1; }
    } else if effect.kind == 4 || effect.kind >= 5 {
        if component >= 0 { row.field_stores += 1; }
    }
}
inline fn screen_store(l: Lifetimes&, root: i64, contents: i64) {
    if screen_current < 0 { return; }
    var row: ScreenActivation& = screen_activations[screen_current];
    row.stores += 1;
    if l.roots[root].frame == l.frame { row.local_stores += 1; }
    if l.roots[root].contents != contents {
        row.changed_stores += 1;
        if l.cls_act > 0 && root < l.root_read_act.len && l.root_read_act[root] == l.cls_act {
            row.same_activation_stores += 1;
        }
    }
}
inline fn screen_node(p: Program&, node: i64, isvoid: bool) {
    if node < 0 || screen_current < 0 { return; }
    let kind = p.nodes[node].kind;
    if kind >= 0 && kind < screen_disp.len { screen_disp[kind] += 1; }
    var row: ScreenActivation& = screen_activations[screen_current];
    if isvoid { row.voids += 1; } else { row.visits += 1; }
    if kind == N_DEFER { row.defers += 1; }
    if kind == N_LOOP || kind == N_FOR || kind == N_WHILE { row.loops += 1; }
    if kind == N_MEMBER || kind == N_INDEX || kind == N_SLICE { row.accesses += 1; }
}
fn screen_emit(p: Program&, l: Lifetimes&) {
    var out: u8[>..] = [];
    out.append("TOTAL"); for value in [screen_maps_blank, screen_maps_inert, screen_map_time,
         screen_map_samples, screen_map_results_same, screen_map_same_time, l.roots.len, l.cells.len,
         screen_shrink_time[0], screen_shrink_time[1], screen_shrink_count[0], screen_shrink_count[1]] {
        out.push(32); out.format(value);
    }
    out.push(10);
    for value, kind in screen_disp { if value > 0 { out.append("OP "); out.format(kind); out.push(32); out.format(value); out.push(10); } }
    for value, kind in screen_map_hist { out.append("MAP "); out.format(kind); out.push(32); out.format(value); out.push(10); }
    for row in screen_activations {
        out.append("BODY");
        for value in [row.caller, row.frame, row.function_node, row.pass, if row.validation { 1 } else { 0 },
            if row.was_discovered { 1 } else { 0 }, row.ns, row.calls, row.active_calls, row.reads,
            row.field_reads, row.effects, row.stores, row.changed_stores, row.local_stores, row.field_stores,
            row.same_activation_stores, row.shrinks, row.assumes, row.visits, row.voids, row.loops, row.defers,
            row.accesses, row.maps, row.map_items, row.map_samples, row.map_ns, row.map_same, row.revision,
            row.summary, row.state_changes, if row.stamp_changed { 1 } else { 0 }, row.incoming, row.changed_calls,
            if row.returned_refs { 1 } else { 0 }, (row.shape >> 1) as! i64] {
            out.push(32); out.format(value);
        }
        out.push(10);
    }
    for edge in screen_edges {
        out.append("EDGE"); for value in [edge.from_node, edge.to_node, edge.frame, edge.sign, edge.activation, edge.phase] {
            out.push(32); out.format(value);
        }
        out.push(10);
    }
    for id in 0..p.nodes.len {
        let node: const Node& = p.nodes[id];
        if node.kind != N_FUNCTION || node.right < 0 || node.token < 0 { continue; }
        out.append("NAME "); out.format(id); out.push(32); out.append(token_text(p, node.token)); out.push(10);
    }
    write_stderr(out);
}
