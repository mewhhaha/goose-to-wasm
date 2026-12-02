// The record covers argument evaluation and class selection. The ordinary
// class-call suffix consumes this map, checks assumptions and performs all
// binding, body and effect operations in the usual order.
struct PreparedRegion {
    sig: i64 = -1,
    place: i64 = 0,
    map_first: i64 = 0,
    map_count: i64 = 0,
    depth_first: i64 = 0,
    depth_count: i64 = 0,
}

var prepared_regions = false;
var prepared_node: i64 = -1;
var prepared_frame: i64 = -1;
var prepared_attempt = RegionAttempt {};
var prepared_maps: LifeMapEntry[>..] = [];
var prepared_depths: i64[>..] = [];
var prepared_slots: PreparedRegion[>..] = [];
var prepared_origin: i64 = -1;
var prepared_site: i64 = -1;
var call_region_slots: i64 = 2048;
var call_region_read_limit: i64 = 262144;
var prepared_map_limit: i64 = 524288;
var prepared_depth_limit: i64 = 262144;
// Recorded maps; skipped prefixes; assumption, body, effect executions.
// Then map/depth arena rejects, retained map entries, retained read records.
var prepared_counts: i64[8] = [0; 8];

fn prepared_start(units: const u8[:]) {
    prepared_regions = same_bytes(units, "prepared");
    call_region_slots = region_integer("GOOSE_REGION_PLAN_ENTRIES", 2048);
    if call_region_slots < 2048 || call_region_slots > 131072 || (call_region_slots & (call_region_slots - 1)) != 0 {
        call_region_slots = 2048;
    }
    let scale = min(call_region_slots / 2048, 16);
    call_region_read_limit = 262144 * scale;
    prepared_map_limit = 524288 * scale;
    prepared_depth_limit = 262144 * scale;
    prepared_maps.clear(); prepared_depths.clear(); prepared_slots.clear();
    prepared_node = -1; prepared_origin = -1; prepared_site = -1;
    for i in 0..prepared_counts.len { prepared_counts[i] = 0; }
}

fn prepared_emit() {
    if !prepared_regions || region_mode == 0 { return; }
    var out: u8[>..] = [];
    prepared_counts[6] = prepared_maps.len;
    prepared_counts[7] = region_reads.len;
    out.append("CALLPREP");
    for c in prepared_counts { out.push(' '); dbg_num(out, c); }
    out.push('\n'); write_stderr(out);
}

fn prepared_ready(l: Lifetimes&, slot: i64) -> bool {
    if slot >= prepared_slots.len { return false; }
    let sig = prepared_slots[slot].sig;
    if sig < 0 { return false; }
    let f: const LifeFrame& = l.frames[l.call_sigs[sig].frame];
    let newest = l.function_frames[f.function_node];
    return !f.active && newest >= 0 && !l.frames[newest].has_concrete &&
           life_class_active(l, f.function_node, f.selected_result) < 0;
}

fn prepared_same(l: Lifetimes&, old: const PreparedRegion&, sig: i64, place: i64, c: const LifeClasses&) -> bool {
    if old.sig != sig || old.place != place || old.map_count != c.count || old.depth_count != c.depth_count { return false; }
    for i in 0..c.count {
        let a = prepared_maps[old.map_first + i]; let b = l.map_entries[c.sets + i];
        if a.set != b.set || a.root != b.root || a.type_id != b.type_id { return false; }
    }
    for i in 0..c.depth_count {
        if prepared_depths[old.depth_first + i] != l.map_depths[c.depths + i] { return false; }
    }
    return true;
}

fn prepared_capture(l: Lifetimes&, site: i64, sig: i64, place: i64, selected: i64, c: const LifeClasses&, unstable: bool) {
    if !prepared_regions || !region_recording || prepared_node < 0 { return; }
    if site != prepared_node || l.frame != prepared_frame { region_invalid = true; return; }
    let a = prepared_attempt;
    prepared_node = -1;
    if unstable { region_invalid = true; }
    if a.failed != 0 && (prepared_maps.len + c.count > prepared_map_limit ||
       prepared_depths.len + c.depth_count > prepared_depth_limit) {
        region_invalid = true;
        prepared_counts[5] += 1;
    }
    if prepared_slots.len == 0 { prepared_slots.resize(region_plans.len, PreparedRegion {}); }
    let previous = prepared_slots[a.slot];
    if a.failed == 0 && !prepared_same(l, previous, sig, place, c) { region_invalid = true; }
    region_finish(l, a, 4, site, selected, LIFE_EMPTY_VALUE);
    if region_invalid || a.failed == 0 || region_plans[a.slot].kind != 4 { return; }
    let map_first = prepared_maps.len; let depth_first = prepared_depths.len;
    prepared_maps.append(l.map_entries[c.sets..c.sets+c.count]);
    prepared_depths.append(l.map_depths[c.depths..c.depths+c.depth_count]);
    prepared_slots[a.slot] = PreparedRegion { sig: sig, place: place, map_first: map_first, map_count: c.count,
        depth_first: depth_first, depth_count: c.depth_count };
    prepared_counts[0] += 1;
}

recursive fn prepared_invoke(p: Program&, l: Lifetimes&, slot: i64, node: i64, n: const Node&, selected: i64) -> LifeValue {
    let plan = prepared_slots[slot];
    let target = l.call_sigs[plan.sig].frame as i64;
    let function_node = l.frames[target].function_node;
    l.classify_serial += 1;
    let c = LifeClasses { sets: l.map_entries.len, count: plan.map_count, depths: l.map_depths.len,
                          depth_count: plan.depth_count, serial: l.classify_serial };
    l.map_entries.append(prepared_maps[plan.map_first..plan.map_first+plan.map_count]);
    l.map_entries.resize(l.map_entries.len + 4 * plan.map_count, LifeMapEntry {});
    l.map_depths.append(prepared_depths[plan.depth_first..plan.depth_first+plan.depth_count]);
    let saved_origin = prepared_origin; let saved_site = prepared_site;
    prepared_origin = l.frame; prepared_site = node;
    prepared_counts[1] += 1;
    let holds = l.hold_count;
    let result = life_class_enter(p, l, function_node, node, plan.place, selected,
                                  c, target, c.depth_count, false, false, false, plan.sig);
    prepared_origin = saved_origin; prepared_site = saved_site;
    return call_region_return(p, l, node, n, plan.place, holds, result);
}
