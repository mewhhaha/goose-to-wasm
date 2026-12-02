// Same-input scheduler counterfactual. At the end of a stable leaf body
// there are no child activations to resume. Replay its ordered operations
// and dependency marks while using the original class prologue and epilogue.
struct ScheduleOp { kind: i64, id: i64, value: i64, extra: i64 = 0 }
struct ScheduleBody {
    id: i64 = -1,
    frame: i64 = -1,
    revision: i64 = 0,
    sets: i64 = 0,
    roots: i64 = 0,
    cells: i64 = 0,
    frames: i64 = 0,
    exits: i64 = 0,
    failures: i64 = 0,
    held: i64 = 0,
    global_epoch: i64 = 0,
    roots_first: i64 = 0,
    callees_first: i64 = 0,
    globals_first: i64 = 0,
    result: LifeValue = LifeValue {},
}

var tape_mode: i64 = 0;
var tape_pass: i64 = 4;
var tape_file: u8[>..] = [];
var tape_rows: u8[>..] = [];
var tape_words: i64[>..] = [];
var tape_ops: ScheduleOp[>..] = [];
var tape_index: i64 = 0;
var tape_at: i64 = 0;
var tape_frame: i64 = -1;
var tape_blocked = false;
// Observed bodies, recorded bodies, skipped bodies, replayed operations,
// rejected checkpoints.
var tape_counts: i64[5] = [0; 5];

fn tape_init(mode: const u8[:]) {
    tape_mode = if same_bytes(mode, "record") { 1 } else if same_bytes(mode, "tape") { 2 } else { 0 };
    tape_pass = schedule_integer("GOOSE_SCHEDULE_TAPE_PASS", 4);
    tape_file.clear(); tape_rows.clear(); tape_words.clear(); tape_ops.clear();
    tape_index = 0; tape_at = 0; tape_frame = -1;
    for i in 0..tape_counts.len { tape_counts[i] = 0; }
    if tape_mode == 0 { return; }
    if !env("GOOSE_SCHEDULE_TAPE", tape_file) { tape_mode = 0; return; }
    if tape_mode == 1 { return; }
    var raw: u8[>..] = [];
    if !read_file(tape_file, raw) { tape_mode = 0; return; }
    var value = 0; var negative = false; var number = false;
    for byte in raw {
        if byte >= '0' && byte <= '9' {
            value = 10 * value + (byte as i64) - ('0' as i64); number = true;
        } else if byte == '-' { negative = true; }
        else if byte == ' ' || byte == '\n' {
            if number { tape_words.push(if negative { -value } else { value }); }
            value = 0; negative = false; number = false;
        } else { tape_mode = 0; return; }
    }
    if number { tape_mode = 0; }
}
fn tape_emit() {
    if tape_mode == 0 { return; }
    if tape_mode == 1 { write_file(tape_file, tape_rows); }
    schedule_text.append("SCHEDULETAPE");
    for count in tape_counts { schedule_text.push(' '); dbg_num(schedule_text, count); }
    schedule_text.push('\n');
}
fn tape_put(value: i64) {
    if tape_rows.len > 0 { tape_rows.push(' '); }
    dbg_num(tape_rows, value);
}
fn tape_op(l: Lifetimes&, kind: i64, id: i64, value: i64, extra: i64 = 0) {
    if tape_frame < 0 || tape_blocked { return; }
    if l.frame != tape_frame || tape_ops.len >= 65536 { tape_blocked = true; return; }
    tape_ops.push(ScheduleOp { kind: kind, id: id, value: value, extra: extra });
}
fn tape_start_body(l: Lifetimes&, target: i64) -> ScheduleBody {
    if tape_mode == 0 || !l.discovery || l.pass != tape_pass { return ScheduleBody {}; }
    let id = tape_index; tape_index += 1;
    tape_counts[0] += 1;
    if tape_mode == 1 {
        tape_frame = target; tape_blocked = false; tape_ops.clear();
    }
    return ScheduleBody { id: id, frame: target, revision: l.revision, sets: l.sets.len, roots: l.roots.len,
        cells: l.cells.len, frames: l.frames.len, exits: l.exits.len, failures: l.failures.len,
        held: l.held_epoch, global_epoch: l.global_epoch, roots_first: l.dep_root_stack.len,
        callees_first: l.dep_callee_stack.len, globals_first: l.dep_groot_ty_stack.len, result: l.frames[target].result };
}

fn tape_bits(l: Lifetimes&) -> i64 {
    var bits = 0;
    if l.cls_dep_tainted { bits |= 1; }
    if l.cls_self_dirty { bits |= 2; }
    if l.chk_saw_unsealed { bits |= 4; }
    if l.cls_other_sver { bits |= 8; }
    if l.cls_read_nonone { bits |= 16; }
    if l.offer_recursive { bits |= 32; }
    return bits;
}
fn tape_record(l: Lifetimes&, b: const ScheduleBody&) {
    if tape_mode != 1 || b.id < 0 || tape_blocked || tape_frame != b.frame ||
       l.revision != b.revision || l.sets.len != b.sets || l.roots.len != b.roots ||
       l.cells.len != b.cells || l.frames.len != b.frames || l.exits.len != b.exits ||
       l.failures.len != b.failures || l.held_epoch != b.held || l.global_epoch != b.global_epoch ||
       !life_value_same(l, b.result, l.frames[b.frame].result) { return; }
    tape_counts[1] += 1;
    let root_count = l.dep_root_stack.len - b.roots_first;
    let callee_count = l.dep_callee_stack.len - b.callees_first;
    let global_count = l.dep_groot_ty_stack.len - b.globals_first;
    let words = 12 + 4 * tape_ops.len + root_count + 2 * callee_count + global_count;
    tape_put(words);
    tape_put(b.id); tape_put(b.frame); tape_put(b.revision); tape_put(b.sets); tape_put(tape_bits(l));
    tape_put(l.cls_min_back); tape_put(l.cls_read_cls_first); tape_put(l.offer_count);
    tape_put(tape_ops.len); tape_put(root_count); tape_put(callee_count); tape_put(global_count);
    for op in tape_ops { tape_put(op.kind); tape_put(op.id); tape_put(op.value); tape_put(op.extra); }
    for i in b.roots_first..l.dep_root_stack.len { tape_put(l.dep_root_stack[i]); }
    for i in b.callees_first..l.dep_callee_stack.len { tape_put(l.dep_callee_stack[i]); tape_put(l.dep_callee_stamp_stack[i]); }
    for i in b.globals_first..l.dep_groot_ty_stack.len { tape_put(l.dep_groot_ty_stack[i]); }
    tape_rows.push('\n');
}
fn tape_execute(l: Lifetimes&, b: const ScheduleBody&) -> bool {
    if tape_mode != 2 || b.id < 0 { return false; }
    while tape_at < tape_words.len && tape_words[tape_at + 1] < b.id {
        tape_at += 1 + tape_words[tape_at];
    }
    if tape_at >= tape_words.len || tape_words[tape_at + 1] != b.id { return false; }
    let end = tape_at + 1 + tape_words[tape_at];
    let start = tape_at + 1;
    tape_at = end;
    if end > tape_words.len || end < start + 12 || tape_words[start + 1] != b.frame ||
       tape_words[start + 2] != b.revision || tape_words[start + 3] != b.sets {
        tape_counts[4] += 1; return false;
    }
    let op_count = tape_words[start + 8]; let roots = tape_words[start + 9];
    let callees = tape_words[start + 10]; let globals = tape_words[start + 11];
    let extra = start + 12 + 4 * op_count;
    if extra + roots + 2 * callees + globals != end { tape_counts[4] += 1; return false; }
    var at = start + 12;
    while at < extra {
        let kind = tape_words[at]; let id = tape_words[at + 1]; let value = tape_words[at + 2]; let x = tape_words[at + 3];
        if kind == 1 { life_set_live(l, id, value != 0); }
        else if kind == 2 { l.roots[id].live_contents = value; }
        else if kind == 3 { l.frames[id].checked_revision = l.pass; }
        else if kind == 4 { l.cells[id].initialized = true; }
        else if kind == 5 {
            l.cells[id].committed = value >= 0;
            if value >= 0 { l.cells[id].depth = value as i32; }
            l.cells[id].initial = x as i32;
        }
        at += 4;
    }
    for i in 0..roots { l.dep_root_stack.push(tape_words[at+i]); }
    at += roots;
    for i in 0..callees {
        l.dep_callee_stack.push(tape_words[at]); l.dep_callee_stamp_stack.push(tape_words[at+1]); at += 2;
    }
    for i in 0..globals { l.dep_groot_ty_stack.push(tape_words[at+i] as i32); }
    let bits = tape_words[start + 4];
    l.cls_dep_tainted = (bits & 1) != 0; l.cls_self_dirty = (bits & 2) != 0; l.chk_saw_unsealed = (bits & 4) != 0;
    l.cls_other_sver = (bits & 8) != 0; l.cls_read_nonone = (bits & 16) != 0; l.offer_recursive = (bits & 32) != 0;
    l.cls_min_back = tape_words[start + 5]; l.cls_read_cls_first = tape_words[start + 6]; l.offer_count = tape_words[start + 7];
    tape_counts[2] += 1; tape_counts[3] += op_count;
    return true;
}
