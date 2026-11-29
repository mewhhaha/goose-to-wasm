// Experimental discovery graph. Storage writes dirty the dependent bound
// operations. The current evaluator requests a union at its original read.
let GRAPH_SLOTS: i64 = 32768;
let GRAPH_LIMIT: i64 = 16384;

struct GraphRead {
    places: i32 = -1,
    tree: i32 = 0,
    width: i32 = 0,
    first: i32 = 0,
    size: i32 = 0,
    dirty: u64 = 0,
}
struct GraphInput {
    read: i32,
    leaf: i32,
    root: i32,
    bound: i32,
    next: i32,
}
struct GraphWriter {
    changed_stamp: i64 = -1,
    function_node: i32 = -1,
}
struct GraphEval {
    passn: i64,
    function_node: i64,
    frame: i64,
    cause: i64,
    root: i64,
    writer: i64,
    ns: i64,
    changed: bool,
}

var graph_mode: i64 = 0;
var graph_fingerprints = false;
var graph_limit: i64 = 256;
var graph_slots: i32[>..] = [];
var graph_reads: GraphRead[>..] = [];
var graph_inputs: GraphInput[>..] = [];
var graph_roots: i32[>..] = [];
var graph_values: i32[>..] = [];
var graph_writers: GraphWriter[>..] = [];
var graph_evals: GraphEval[>..] = [];
var graph_counts: i64[18] = [0; 18];
var graph_child_ns: i64 = 0;
var graph_cause: i64 = 0;
var graph_cause_root: i64 = -1;
var graph_cause_writer: i64 = -1;
var graph_typed: i64 = 0;

fn graph_clear() {
    graph_slots.clear(); graph_reads.clear(); graph_inputs.clear();
    graph_roots.clear(); graph_values.clear();
    if graph_mode >= 2 { graph_slots.resize(GRAPH_SLOTS, -1); }
}

fn graph_start() {
    var mode: u8[>..] = []; var env_buf: u8[>..] = [];
    graph_mode = 0;
    if env("GOOSE_DISCOVERY_GRAPH", mode) {
        if same_bytes(mode, "trace") { graph_mode = 1; }
        else if same_bytes(mode, "shadow") { graph_mode = 2; }
        else if same_bytes(mode, "fast") { graph_mode = 3; }
    }
    graph_limit = LIFE_CONCRETE_FRAMES;
    if env("GOOSE_GRAPH_FORCE_CLASSES", env_buf) { graph_limit = 0; }
    graph_fingerprints = env("GOOSE_GRAPH_FP", env_buf);
    graph_clear();
    for i in 0..graph_counts.len { graph_counts[i] = 0; }
    graph_writers.clear(); graph_evals.clear();
    graph_child_ns = 0; graph_cause = 0; graph_cause_root = -1; graph_cause_writer = -1;
    graph_typed = 0;
}

fn graph_store(l: Lifetimes&, root: i64, changed: bool) {
    graph_counts[0] += 1;
    if !changed { graph_counts[1] += 1; return; }
    if graph_mode == 1 {
        if graph_writers.len <= root { graph_writers.resize(root + 1, GraphWriter {}); }
        let node = if l.frame >= 0 { l.frames[l.frame].function_node } else { -1 };
        graph_writers[root] = GraphWriter { changed_stamp: l.contents_stamp + 1, function_node: node as i32 };
    } else if root < graph_roots.len {
        var input = graph_roots[root];
        while input >= 0 {
            let use = graph_inputs[input];
            graph_reads[use.read].dirty |= (1 as u64) << (use.leaf as u64);
            graph_counts[9] += 1;
            input = use.next;
        }
    }
}

fn graph_read_id(l: Lifetimes&, places: i64, size: i64) -> i64 {
    var hash = (places as u64) * 11400714819323198485; hash ^= hash >> 29;
    var slot = (hash & ((GRAPH_SLOTS - 1) as u64)) as i64;
    var id: i32 = -1;
    for probe in 0..8 {
        id = graph_slots[slot];
        if id < 0 || graph_reads[id].places == places { break; }
        slot = (slot + 1) & (GRAPH_SLOTS - 1);
    }
    if id >= 0 { return if graph_reads[id].places == places { id as i64 } else { -1 }; }
    if graph_reads.len >= GRAPH_LIMIT { return -1; }
    if graph_roots.len < l.roots.len { graph_roots.resize(l.roots.len, -1); }
    var width = 2; while width < size { width <<= 1; }
    let tree = graph_values.len;
    graph_values.resize(tree + 2 * width, 0);
    id = graph_reads.len as i32;
    let first = graph_inputs.len as i32;
    let start = l.sets[places].first as i64;
    for i in 0..size {
        let alt = l.alts[start + i];
        let next = graph_roots[alt.root];
        graph_roots[alt.root] = graph_inputs.len as i32;
        graph_inputs.push(GraphInput { read: id, leaf: (width + i) as i32, root: alt.root, bound: alt.bound, next: next });
    }
    let dirty = (((1 as u64) << (size as u64)) - 1) << (width as u64);
    graph_reads.push(GraphRead { places: places as i32, tree: tree as i32, width: width as i32,
        first: first, size: size as i32, dirty: dirty });
    graph_slots[slot] = id;
    graph_counts[5] += 1;
    return id as i64;
}

fn graph_value(l: Lifetimes&, places: i64) -> i64 {
    let size = l.sets[places].count as i64;
    if size > 16 { graph_counts[13] += 1; return -1; }
    let id = graph_read_id(l, places, size);
    if id < 0 { graph_counts[14] += 1; return -1; }
    let row = graph_reads[id];
    if row.dirty == 0 { graph_counts[6] += 1; return graph_values[row.tree + 1] as i64; }
    graph_counts[7] += 1;
    var pending = row.dirty;
    graph_reads[id].dirty = 0;
    let first = row.first as i64;
    let width = row.width as i64;
    let tree = row.tree as i64;
    var leaf = width + size;
    while leaf > width {
        leaf -= 1;
        if (pending & ((1 as u64) << (leaf as u64))) == 0 { continue; }
        let input = graph_inputs[first + leaf - width];
        let value = life_bound(l, l.roots[input.root].contents, input.bound) as i32;
        graph_counts[8] += 1;
        if graph_values[tree + leaf] != value {
            graph_values[tree + leaf] = value;
            pending |= (1 as u64) << ((leaf >> 1) as u64);
        }
    }
    var parent = width;
    while parent > 1 {
        parent -= 1;
        if (pending & ((1 as u64) << (parent as u64))) == 0 { continue; }
        let a = graph_values[tree + 2 * parent] as i64;
        let b = graph_values[tree + 2 * parent + 1] as i64;
        let value = life_join(l, a, b) as i32;
        graph_counts[10] += 1;
        if graph_values[tree + parent] != value {
            graph_values[tree + parent] = value;
            pending |= (1 as u64) << ((parent >> 1) as u64);
        }
    }
    return graph_values[tree + 1] as i64;
}

fn graph_read(l: Lifetimes&, places: i64) -> i64 {
    if graph_mode == 0 || !l.discovery { return -1; }
    graph_counts[2] += 1;
    if graph_typed > 0 { graph_counts[15] += 1; }
    if l.sets[places].count < 2 { return -1; }
    graph_counts[3] += 1;
    if graph_typed > 0 { graph_counts[16] += 1; }
    if graph_mode == 1 { return -1; }
    let result = graph_value(l, places);
    if result >= 0 {
        graph_counts[4] += 1;
        if (l.sets[places].flags & 6) != 0 { graph_counts[17] += 1; }
    }
    return result;
}

// Reason 1: no usable certificate. 2: changed epoch or stored summary.
// 3: typed global projection. 4: root contents. 5: callee summary.
// 6: root stamped again with no new contents. 7: first evaluation.
// 8: validation. Index 0 includes roots entered by another path.
fn graph_reason(cause: i64, root: i64 = -1, stamp: i64 = -1) {
    if graph_mode != 1 { return; }
    graph_cause = cause; graph_cause_root = root; graph_cause_writer = -1;
    if root >= 0 && root < graph_writers.len {
        let writer = graph_writers[root];
        graph_cause_writer = writer.function_node;
        if cause == 4 && writer.changed_stamp <= stamp { graph_cause = 6; }
    }
}

fn graph_emit() {
    if graph_mode == 0 { return; }
    var line: u8[>..] = []; line.append("DISCOVERYGRAPH");
    for count in graph_counts { line.push(32); line.format(count); }
    line.push(10); write_stderr(line);
    if graph_mode != 1 { return; }
    var trace: u8[>..] = [];
    for row in graph_evals {
        for scalar in [row.passn, row.function_node, row.frame, row.cause, row.root, row.writer, row.ns] {
            trace.format(scalar); trace.push(32);
        }
        trace.push(if row.changed { '1' } else { '0' }); trace.push(10);
    }
    write_file("discovery-evals.txt", trace);
}
