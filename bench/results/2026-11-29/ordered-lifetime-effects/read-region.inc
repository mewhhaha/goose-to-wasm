// An executable read region is a chain of member/index/slice operations
// ending in an owned name. Calls and writes stay in the ordinary evaluator.
// On a hit, execute the previously lowered read marks in their original
// order and deliver the cached LifeValue to the next ordinary operation.
struct RegionRead {
    kind: i32,
    id: i32,
    first: i64 = 0,
    second: i64 = 0,
}
struct RegionPlan {
    kind: i32 = -1,
    key: i32 = -1,
    type_id: i32 = -1,
    frame: i32 = -1,
    first: i32 = 0,
    count: i32 = 0,
    steps: i32 = 0,
    epoch: i64 = -1,
    unknown_stores: bool = false,
    recursive_call: bool = false,
    typed_pressure: bool = false,
    result: LifeValue = LifeValue {},
}

var region_mode: i64 = 0;
var region_function: i64 = -1;
var region_frame: i64 = -1;
var region_watch_root: i64 = -1;
var region_active = false;
var region_loads = false;
var region_recording = false;
var region_invalid = false;
var region_reads: RegionRead[>..] = [];
var region_current: RegionRead[>..] = [];
var region_plans: RegionPlan[>..] = [];
// Per pass: lookups, hits, skipped AST nodes, value checks, mismatches,
// rejected regions, root changes, alias changes, cell changes, other guards,
// watched-root misses, watched-root hits, watched-root cold uses.
var region_counts: i64[104] = [0; 104];
// Watched reads at the operation boundary, rejected there, or recorded.
var region_sites: i64[6] = [0; 6];

fn region_integer(name: const u8[:], fallback: i64) -> i64 {
    var option: u8[>..] = [];
    if !env(name, option) || option.len == 0 || option.len > 9 { return fallback; }
    var n = 0;
    for digit in option {
        if digit < '0' || digit > '9' { return fallback; }
        n = n * 10 + (digit as i64) - ('0' as i64);
    }
    return n;
}
fn region_start() {
    var option: u8[>..] = [];
    region_mode = 0;
    if env("GOOSE_REGION", option) {
        if same_bytes(option, "shadow") { region_mode = 1; }
        else if same_bytes(option, "fast") { region_mode = 2; }
    }
    region_function = region_integer("GOOSE_REGION_FUNCTION", -1);
    region_frame = region_integer("GOOSE_REGION_FRAME", -1);
    region_watch_root = region_integer("GOOSE_REGION_ROOT", -1);
    option.clear();
    region_loads = env("GOOSE_REGION_UNITS", option) && same_bytes(option, "loads");
    region_active = false; region_recording = false;
    region_reads.clear(); region_current.clear(); region_plans.clear();
    for i in 0..region_counts.len { region_counts[i] = 0; }
    for i in 0..region_sites.len { region_sites[i] = 0; }
}
fn region_emit() {
    if region_mode == 0 { return; }
    var out: u8[>..] = [];
    for p in 0..8 {
        let at = p * 13;
        if region_counts[at] == 0 { continue; }
        out.append("READREGION"); dbg_kv(out, "pass", p + 1);
        for i in at..at+13 { out.push(' '); dbg_num(out, region_counts[i]); }
        out.push('\n');
    }
    if region_watch_root >= 0 && region_loads {
        out.append("REGIONSITES");
        for count in region_sites { out.push(' '); dbg_num(out, count); }
        out.push('\n');
    }
    if out.len > 0 { write_stderr(out); }
}
inline fn region_add(kind: i64, id: i64, a: i64 = 0, b: i64 = 0) {
    if region_current.len == 64 { region_invalid = true; return; }
    region_current.push(RegionRead { kind: kind as i32, id: id as i32, first: a, second: b });
}
fn region_root(l: Lifetimes&, root: i64) {
    if root < 0 { return; }
    if root > 0 && (l.roots[root].param_frame >= 0 ||
       l.roots[root].frame != l.frame && l.roots[root].class_frame != l.frame) {
        region_invalid = true;
        return;
    }
    region_add(5, root, l.roots[root].contents, l.roots[root].live_contents);
}
fn region_places(l: Lifetimes&, places: i64) {
    var at = l.sets[places].first;
    while at >= 0 && !region_invalid {
        let a: const LifeAlt& = l.alts[at];
        region_root(l, a.root as i64);
        at = a.next;
    }
}
fn region_result_sources(l: Lifetimes&, set: i64) {
    // The type filter can inspect the active status of these referents.
    var at = l.sets[set].first;
    while at >= 0 && !region_invalid {
        let root = l.alts[at].root;
        let r: const LifeRoot& = l.roots[root];
        if r.param_frame >= 0 || r.class_frame >= 0 && r.class_frame != l.frame ||
           root != 0 && r.frame == 0 && r.class_frame < 0 { region_invalid = true; }
        at = l.alts[at].next;
    }
}
fn region_shape(p: Program&, l: Lifetimes&, node: i64) -> i64 {
    var at = node; var steps = 0;
    while at >= 0 && steps < 12 {
        let n: const Node& = p.nodes[at];
        steps += 1;
        if n.kind == N_NAME {
            if n.symbol < 0 || p.symbols[n.symbol].owner != l.frames[l.frame].function_node ||
               (p.symbols[n.symbol].flags & (S_GLOBAL | S_FUNCTION | S_TYPE | S_BUILTIN | S_CAPTURE)) != 0 {
                return 0;
            }
            return steps;
        }
        if n.kind != N_MEMBER && n.kind != N_INDEX && n.kind != N_SLICE { return 0; }
        if n.kind != N_MEMBER &&
           (n.right >= 0 && (l.node_flags[n.right] & NF_INERT) == 0 ||
            n.third >= 0 && (l.node_flags[n.third] & NF_INERT) == 0) { return 0; }
        at = n.left;
    }
    return 0;
}
fn region_guard(l: Lifetimes&, plan: const RegionPlan&) -> i64 {
    if plan.epoch != l.global_epoch || plan.unknown_stores != l.unknown_stores ||
       plan.recursive_call != l.frames[l.frame].recursive_call ||
       plan.typed_pressure != (l.alts.len > LIFE_TYPED_PRESSURE) { return 9; }
    for i in plan.first..(plan.first + plan.count) {
        let read: const RegionRead& = region_reads[i];
        if read.kind == 1 {
            let c: const LifeCell& = l.cells[read.id];
            let readonly = if c.readonly { 1 } else { 0 };
            if (c.refs as i64) != read.first || readonly != read.second { return 8; }
        } else if read.kind == 4 {
            let owner = l.roots[read.id].class_frame;
            if !l.frames[owner].active || l.frames[owner].stored_version != read.first { return 7; }
        } else if read.kind == 5 {
            let r: const LifeRoot& = l.roots[read.id];
            if r.contents != read.first || r.live_contents != read.second { return 6; }
        }
    }
    return 0;
}
fn region_watched(plan: const RegionPlan&) -> bool {
    if region_watch_root < 0 { return false; }
    for i in plan.first..(plan.first + plan.count) {
        let read: const RegionRead& = region_reads[i];
        if read.kind == 5 && read.id == region_watch_root { return true; }
    }
    return false;
}
fn region_run_marks(l: Lifetimes&, plan: const RegionPlan&) {
    for i in plan.first..(plan.first + plan.count) {
        let read = region_reads[i]; let id = read.id as i64;
        if read.kind == 1 { life_mark_cell_read(l, id); }
        else if read.kind == 2 { life_mark_root_read(l, id); }
        else if read.kind == 3 { life_note_places_read(l, id); }
        else if read.kind == 4 { life_note_class_storage_read(l, l.roots[id].class_frame, id); }
    }
}
fn region_matches(l: Lifetimes&, plan: const RegionPlan&, value: LifeValue) -> bool {
    if plan.count != region_current.len || !life_value_same(l, plan.result, value) { return false; }
    for i in 0..region_current.len {
        let a = region_reads[(plan.first as i64) + i]; let b = region_current[i];
        if a.kind != b.kind || a.id != b.id || a.first != b.first || a.second != b.second { return false; }
    }
    return true;
}
struct RegionAttempt {
    slot: i64 = -1,
    skip: bool = false,
    known: bool = false,
    watch: bool = false,
    steps: i64 = 0,
    failed: i64 = -1,
    count_base: i64 = 0,
    revision: i64 = 0,
    roots: i64 = 0,
    cells: i64 = 0,
    callees: i64 = 0,
    global_deps: i64 = 0,
    external_deps: i64 = 0,
    epoch: i64 = 0,
    typed_pressure: bool = false,
    offers: i64 = 0,
    holds: i64 = 0,
    failures: i64 = 0,
}

// A region only runs a dependency guard here. Its caller runs the original
// evaluator on a miss. Keeping these dispatches separate preserves the
// ordinary lifetime checker's recursion structure.
fn region_begin(p: Program&, l: Lifetimes&, kind: i64, key: i64, type_id: i64, out: LifeValue&) -> RegionAttempt {
    var watch = false;
    if kind != 0 && region_watch_root >= 0 {
        watch = life_find(l, key, region_watch_root) >= 0;
        if watch { region_sites[(kind - 1) * 3] += 1; }
    }
    if !region_active || region_recording || !l.discovery || l.frame != l.island ||
       kind == 0 && l.sequence_path >= 0 || l.cls_act == 0 || !l.types_frozen || l.chk_dep_recording {
        if watch { region_sites[(kind - 1) * 3 + 1] += 1; }
        return RegionAttempt {};
    }
    if region_plans.len == 0 { region_plans.resize(2048, RegionPlan {}); }
    let slot = life_frame_hash(key, l.frame + 1009 * kind + 8191 * type_id, region_plans.len - 1);
    let plan = region_plans[slot];
    let known = plan.kind == kind && plan.key == key && plan.type_id == type_id && plan.frame == l.frame;
    let steps = if known { plan.steps as i64 } else if kind == 0 { region_shape(p, l, key) } else { 1 };
    if steps == 0 { return RegionAttempt {}; }
    let count_base = (min(l.pass, 8) - 1) * 13;
    region_counts[count_base] += 1;
    let failed = if known { region_guard(l, plan) } else { -1 };
    if known && failed != 0 {
        region_counts[count_base + failed] += 1;
        if region_watched(plan) { region_counts[count_base + 10] += 1; }
    }
    if failed == 0 {
        region_counts[count_base + 1] += 1;
        if region_watched(plan) { region_counts[count_base + 11] += 1; }
        if region_mode == 2 {
            region_counts[count_base + 2] += steps;
            region_run_marks(l, plan);
            out = plan.result;
            return RegionAttempt { skip: true };
        }
    }
    region_recording = true; region_invalid = false; region_current.clear();
    return RegionAttempt { slot: slot, known: known, watch: watch, steps: steps, failed: failed,
        count_base: count_base, revision: l.revision, roots: l.roots.len, cells: l.cells.len,
        callees: l.dep_callee_stack.len, global_deps: l.dep_groot_ty_stack.len, external_deps: l.dep_root_stack.len,
        epoch: l.global_epoch, typed_pressure: l.alts.len > LIFE_TYPED_PRESSURE,
        offers: l.offer_count, holds: l.hold_count, failures: l.failures.len };
}

fn region_finish(l: Lifetimes&, a: const RegionAttempt&, kind: i64, key: i64, type_id: i64, out: LifeValue) {
    if a.slot < 0 { return; }
    region_recording = false;
    let admissible = !region_invalid && l.revision == a.revision && l.roots.len == a.roots &&
        l.cells.len == a.cells && l.dep_callee_stack.len == a.callees && l.dep_groot_ty_stack.len == a.global_deps &&
        l.dep_root_stack.len == a.external_deps && l.global_epoch == a.epoch && l.offer_count == a.offers &&
        l.hold_count == a.holds && l.failures.len == a.failures && a.typed_pressure == (l.alts.len > LIFE_TYPED_PRESSURE);
    if a.failed == 0 {
        region_counts[a.count_base + 3] += 1;
        if !admissible || !region_matches(l, region_plans[a.slot], out) { region_counts[a.count_base + 4] += 1; }
        return;
    }
    if !admissible || region_reads.len >= 262144 {
        region_plans[a.slot] = RegionPlan {};
        region_counts[a.count_base + 5] += 1;
        return;
    }
    if a.watch { region_sites[(kind - 1) * 3 + 2] += 1; }
    let first = region_reads.len;
    region_reads.append(region_current);
    let next = RegionPlan { kind: kind as i32, key: key as i32, type_id: type_id as i32, frame: l.frame as i32, first: first as i32,
        count: region_current.len as i32, steps: a.steps as i32, epoch: a.epoch, unknown_stores: l.unknown_stores,
        recursive_call: l.frames[l.frame].recursive_call, typed_pressure: a.typed_pressure, result: out };
    region_plans[a.slot] = next;
    if !a.known && region_watched(next) { region_counts[a.count_base + 12] += 1; }
}
