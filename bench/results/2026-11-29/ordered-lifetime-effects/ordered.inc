// This probe specializes the value computation at an ordered store. The
// caller still publishes its contents change before offering its effects,
// then updates live contents and alias stores in their original order.
struct OrderedStore {
    root: i32 = -1,
    incoming: i32 = -1,
    before: i32 = -1,
    remaining: i32 = 0,
    own: i32 = 0,
    after: i32 = 0,
    exact: bool = false,
}

var ordered_mode: i64 = 0;
var ordered_cache: OrderedStore[>..] = [];
var ordered_counts: i64[7] = [0; 7];
var ordered_trace: u8[>..] = [];
var ordered_trace_frame: i64 = -1;
var ordered_limit: i64 = 0;
var ordered_fingerprints = false;

fn ordered_start() {
    var option: u8[>..] = [];
    ordered_mode = 0;
    if env("GOOSE_ORDERED_STORE", option) {
        if same_bytes(option, "shadow") { ordered_mode = 1; }
        else if same_bytes(option, "fast") { ordered_mode = 2; }
    }
    ordered_trace_frame = -1;
    option.clear();
    if env("GOOSE_ORDERED_FRAME", option) && option.len > 0 && option.len <= 8 {
        var frame = 0;
        for digit in option {
            if digit < '0' || digit > '9' { frame = -1; break; }
            frame = frame * 10 + (digit as i64) - ('0' as i64);
        }
        ordered_trace_frame = frame;
    }
    ordered_limit = if env("GOOSE_ORDERED_FORCE_CLASSES", option) { 0 } else { LIFE_CONCRETE_FRAMES };
    ordered_fingerprints = env("GOOSE_ORDERED_FP", option);
    ordered_cache.clear(); ordered_trace.clear();
    for i in 0..ordered_counts.len { ordered_counts[i] = 0; }
}

fn ordered_emit() {
    if ordered_mode != 0 {
        var out: u8[>..] = [];
        out.append("ORDEREDSTORE");
        for count in ordered_counts { out.append(" "); dbg_num(out, count); }
        out.append("\n"); write_stderr(out);
    }
    if ordered_trace.len > 0 { write_stderr(ordered_trace); }
}

fn ordered_event(l: Lifetimes&, kind: u8, root: i64, a: i64, b: i64) {
    if !l.discovery || ordered_trace_frame < 0 || l.island != ordered_trace_frame { return; }
    ordered_trace.append("ORDEREVENT "); ordered_trace.push(kind);
    ordered_trace.append(" "); dbg_num(ordered_trace, l.pass);
    ordered_trace.append(" "); dbg_num(ordered_trace, l.cls_act);
    ordered_trace.append(" "); dbg_num(ordered_trace, root);
    ordered_trace.append(" "); dbg_num(ordered_trace, a);
    ordered_trace.append(" "); dbg_num(ordered_trace, b);
    ordered_trace.append("\n");
}

// Class ownership, parent, index and base of an existing root are fixed.
// Set IDs are immutable until reclamation, which clears this table. Exact
// stores can separate references read from the destination from the other
// stored references. Preserve both channels even when the join is a no-op.
fn ordered_store(l: Lifetimes&, root: i64, storing: i64, exact: bool) -> OrderedStore {
    if ordered_cache.len == 0 { ordered_cache.resize(8192, OrderedStore {}); }
    let before = l.roots[root].contents;
    let hash = (root as u64) * 11400714819323198485 ^ (storing as u64) * 14029467366897019727;
    let slot = ((hash ^ (hash >> 29)) & ((ordered_cache.len - 1) as u64)) as i64;
    let previous = ordered_cache[slot];
    let same_partition = previous.root == root && previous.incoming == storing && previous.exact == exact;
    let same_transfer = same_partition && previous.before == before;

    ordered_counts[0] += 1;
    if same_partition { ordered_counts[1] += 1; }
    if same_transfer { ordered_counts[2] += 1; }
    if exact && l.roots[root].class_frame >= 0 { ordered_counts[3] += 1; }

    if ordered_mode == 2 && same_transfer { return previous; }
    var current = OrderedStore { root: root as i32, incoming: storing as i32, before: before as i32,
        remaining: storing as i32, exact: exact };
    if ordered_mode == 2 && same_partition {
        current.remaining = previous.remaining;
        current.own = previous.own;
    } else if exact {
        let owned = life_own_reads(l, root, storing, true);
        current.own = owned as i32;
        if owned != 0 { current.remaining = life_own_reads(l, root, storing, false) as i32; }
    }
    current.after = life_join(l, before, storing) as i32;
    if ordered_mode == 1 && same_partition {
        ordered_counts[4] += 1;
        if previous.remaining != current.remaining || previous.own != current.own ||
           (same_transfer && previous.after != current.after) {
            ordered_counts[5] += 1;
        }
    }
    if current.own != 0 { ordered_counts[6] += 1; }
    ordered_cache[slot] = current;
    return current;
}
