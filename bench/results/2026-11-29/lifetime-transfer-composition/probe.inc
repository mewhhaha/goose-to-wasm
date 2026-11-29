let TRANSFER_SLOTS: i64 = 65536;
let TRANSFER_WIDTH: i64 = 4;

struct TransferHop {
    root: i32 = -1,
    reached: i32 = -1,
}
struct TransferStep {
    original: LifeAlt = LifeAlt { root: 0 },
    hop: TransferHop = TransferHop {},
}
struct TransferAtom {
    value: LifeAlt = LifeAlt { root: 0 },
    activation: i64 = -1,
}
var transfer_atoms: TransferAtom[>..] = [];

struct TransferOrigin {
    set: i32 = -1,
    frame: i32 = -1,
    activation: i64 = -1,
    width: i64 = 0,
    kind: i64 = 0,
}

var transfer_mode: i64 = 0;
var transfer_limit: i64 = 256;
var transfer_fingerprints = false;
var transfer_origins: TransferOrigin[>..] = [];
var transfer_steps: TransferStep[>..] = [];
// Counters for all maps, result/store maps, observed chains, direct plans,
// matching composed plans, and the sampled old mapping cost.
var transfer_counts: i64[27] = [0; 27];

fn transfer_start() {
    var mode: u8[>..] = []; var limit: u8[>..] = [];
    transfer_mode = 0; transfer_limit = LIFE_CONCRETE_FRAMES;
    if env("GOOSE_TRANSFER_PROBE", mode) {
        if same_bytes(mode, "shadow") { transfer_mode = 1; }
        if same_bytes(mode, "fast") { transfer_mode = 2; }
        if same_bytes(mode, "timing") { transfer_mode = 3; }
        if same_bytes(mode, "wide") { transfer_mode = 4; }
    }
    if env("GOOSE_TRANSFER_FORCE_CLASSES", limit) { transfer_limit = 0; }
    var fingerprints: u8[>..] = [];
    transfer_fingerprints = env("GOOSE_TRANSFER_FP", fingerprints);
    transfer_origins.clear(); transfer_steps.clear(); transfer_atoms.clear();
    for index in 0..transfer_counts.len { transfer_counts[index] = 0; }
    if transfer_mode == 4 { transfer_atoms.resize(TRANSFER_SLOTS, TransferAtom {}); }
    if transfer_mode == 1 || transfer_mode == 2 {
        transfer_origins.resize(TRANSFER_SLOTS, TransferOrigin {});
        transfer_steps.resize(TRANSFER_SLOTS * TRANSFER_WIDTH, TransferStep {});
    }
}

fn transfer_emit() {
    if transfer_mode == 0 { return; }
    var line: u8[>..] = []; line.append("TRANSFER");
    for count in transfer_counts { line.push(32); line.format(count); }
    line.push(10); write_stderr(line);
}

fn transfer_hop(p: Program&, l: Lifetimes&, x: LifeAlt, m: const LifeMap&, stored: i64) -> TransferHop {
    let k = (x.root as i64) - m.classes;
    if !x.exact || k < 0 || k >= m.base { return TransferHop {}; }
    let entry = l.map_entries[m.sets + k];
    if entry.root <= 0 || entry.root == l.globals_root { return TransferHop {}; }
    if stored != 0 && !x.byteview {
        let root: const LifeRoot& = l.roots[entry.root];
        if root.class_empty ||
           root.class_frame >= 0 && root.class_parent >= 0 && root.class_type >= 0 && !life_tf_holds(p, l, root.class_type) ||
           root.class_frame >= 0 && root.class_parent < 0 && root.class_pointee >= 0 && !life_tf_holds(p, l, root.class_pointee) ||
           root.class_frame < 0 && root.type_id >= 0 && !life_tf_holds(p, l, root.type_id) { return TransferHop {}; }
    }
    return TransferHop { root: entry.root, reached: if stored == 0 { -1 } else { entry.type_id } };
}

fn transfer_apply(x: LifeAlt, hop: TransferHop) -> LifeAlt {
    return LifeAlt { root: hop.root, target_type: if hop.reached >= 0 { hop.reached } else { x.target_type },
        component: x.component, slotread: x.slotread, byteview: x.byteview };
}

fn transfer_record(p: Program&, l: Lifetimes&, slot: i64, set: i64, result: i64,
                   m: const LifeMap&, stored: i64, kind: i64) {
    if result <= 0 || result == set || l.frame <= 0 || l.frame != l.island || m.frame == l.frame { return; }
    let n = l.sets[set].count as i64;
    var row = TransferOrigin { set: result as i32, frame: l.frame as i32,
        activation: l.frames[l.frame].activation, kind: kind };
    if n > 0 && n <= TRANSFER_WIDTH && n == l.sets[result].count && !l.frames[m.frame].recursive_call {
        let start = l.sets[set].first as i64; let output = l.sets[result].first as i64;
        var previous = -1;
        for i in 0..n {
            let x = l.alts[start + i];
            let hop = transfer_hop(p, l, x, m, stored);
            let mapped = transfer_apply(x, hop);
            if hop.root <= previous || hop.root < 0 || l.roots[hop.root].class_frame != l.frame ||
               !life_alt_same(mapped, l.alts[output + i]) { break; }
            transfer_steps[slot * TRANSFER_WIDTH + i] = TransferStep { original: x, hop: hop };
            previous = hop.root;
            if i + 1 == n { row.width = n; }
        }
    }
    transfer_origins[slot] = row;
    if row.width > 0 { transfer_counts[7] += 1; }
}

fn transfer_compose(p: Program&, l: Lifetimes&, row: TransferOrigin, slot: i64, set: i64,
                    m: const LifeMap&, stored: i64) -> i64 {
    if row.width == 0 || row.width != l.sets[set].count || l.frames[m.frame].recursive_call { return -1; }
    let input = l.sets[set].first as i64;
    let start = l.scratch.len;
    var previous = -1;
    for i in 0..row.width {
        let step = transfer_steps[slot * TRANSFER_WIDTH + i];
        let middle = transfer_apply(step.original, step.hop);
        // Set IDs can be reclaimed. Verify the real intermediate value.
        if !life_alt_same(middle, l.alts[input + i]) { l.scratch.resize(start); return -1; }
        let last = transfer_hop(p, l, middle, m, stored);
        if last.root <= previous || last.root < 0 { l.scratch.resize(start); return -1; }
        let composed = TransferHop { root: last.root,
            reached: if last.reached >= 0 { last.reached } else { step.hop.reached } };
        l.scratch.push(transfer_apply(step.original, composed));
        previous = last.root;
    }
    let result = life_list_set(l, start, true);
    l.scratch.resize(start);
    return result;
}

// A wider trace estimates how much work could be reached when a caller
// merges sets before forwarding them. Matching real alternatives in the
// same activation recognizes reuse opportunities, even for equal values
// constructed by separate paths. This is a screen, never an execution gate.
fn transfer_member(l: Lifetimes&, set: i64, m: const LifeMap&) -> bool {
    if m.frame <= 0 { return false; }
    let activation = l.frames[m.frame].activation;
    let base = l.sets[set].first as i64;
    var found = false;
    for i in 0..l.sets[set].count {
        let x: const LifeAlt& = l.alts[base+i];
        if l.roots[x.root].class_frame != m.frame { continue; }
        let row: const TransferAtom& = transfer_atoms[life_atom_hash(x) & (TRANSFER_SLOTS - 1)];
        if row.activation == activation && life_alt_same(row.value, x) {
            transfer_counts[22] += 1; found = true;
        }
    }
    return found;
}
fn transfer_remember_members(l: Lifetimes&, set: i64) {
    if l.frame <= 0 || l.frame != l.island { return; }
    let activation = l.frames[l.frame].activation;
    let base = l.sets[set].first as i64;
    for i in 0..l.sets[set].count {
        let x = l.alts[base+i];
        if l.roots[x.root].class_frame == l.frame {
            transfer_atoms[life_atom_hash(x) & (TRANSFER_SLOTS - 1)] = TransferAtom { value: x, activation: activation };
        }
    }
}
fn life_map_set(p: Program&, l: Lifetimes&, set: i64, m: const LifeMap&, stored: i64 = 0, kind: i64 = 0) -> i64 {
    if transfer_mode == 0 { return life_map_set_reference(p, l, set, m, stored); }
    transfer_counts[0] += 1;
    if set == 0 || m.count == 0 || (l.sets[set].flags & 1) != 0 { return set; }
    transfer_counts[1] += 1;
    if kind != 0 { transfer_counts[2] += 1; }
    var candidate = -1;
    if kind != 0 && (transfer_mode == 1 || transfer_mode == 2) && m.frame > 0 {
        let slot = set & (TRANSFER_SLOTS - 1);
        let row = transfer_origins[slot];
        if row.set == set && row.frame == m.frame && row.activation == l.frames[m.frame].activation {
            transfer_counts[3] += 1;
            candidate = transfer_compose(p, l, row, slot, set, m, stored);
            if candidate >= 0 {
                transfer_counts[4] += 1;
                if kind == 1 { transfer_counts[5] += 1; } else { transfer_counts[6] += 1; }
                if row.kind == 1 { transfer_counts[11] += 1; } else { transfer_counts[12] += 1; }
                if l.discovery { transfer_counts[13] += 1; } else { transfer_counts[14] += 1; }
                if row.width > 1 { transfer_counts[20] += 1; }
            }
        }
    }
    if transfer_mode == 2 && candidate >= 0 {
        // All guard checks and ordered effects continue in the caller.
        return candidate;
    }
    var member = false;
    if transfer_mode == 4 && kind != 0 {
        member = transfer_member(l, set, m);
        if member { transfer_counts[21] += 1; }
    }
    let sample = transfer_mode != 2 && (transfer_counts[1] & 63) == 13;
    var start = 0; if sample { start = clock_ns(); }
    let result = life_map_set_reference(p, l, set, m, stored);
    if sample {
        let elapsed = clock_ns() - start;
        transfer_counts[8] += 1; transfer_counts[9] += elapsed;
        if kind != 0 { transfer_counts[15] += 1; transfer_counts[16] += elapsed; }
        if candidate >= 0 { transfer_counts[17] += 1; transfer_counts[18] += elapsed; }
        if member { transfer_counts[23] += 1; transfer_counts[24] += elapsed; }
    }
    if transfer_mode == 4 && m.frame > 0 && result > 0 && result != set {
        transfer_remember_members(l, result);
        if member { transfer_counts[25] += 1; }
    }
    if result != set && kind != 0 && l.sets[set].count > 1 { transfer_counts[26] += 1; }
    if candidate >= 0 && !life_equal(l, candidate, result) { transfer_counts[10] += 1; }
    if kind != 0 && (transfer_mode == 1 || transfer_mode == 2) && m.frame > 0 {
        if result != set { transfer_counts[19] += 1; }
        transfer_record(p, l, result & (TRANSFER_SLOTS - 1), set, result, m, stored, kind);
    }
    return result;
}
