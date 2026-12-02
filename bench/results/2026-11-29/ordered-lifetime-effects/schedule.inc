var schedule_active = false;
var schedule_trace = false;
var schedule_limit: i64 = 0;
var schedule_first: i64 = 4;
var schedule_text: u8[>..] = [];

fn schedule_integer(name: const u8[:], default_value: i64) -> i64 {
    var buf: u8[>..] = [];
    if !env(name, buf) || buf.len == 0 || buf.len > 3 { return default_value; }
    var value: i64 = 0;
    for digit in buf {
        if digit < '0' || digit > '9' { return default_value; }
        value = 10 * value + (digit as i64) - ('0' as i64);
    }
    return value;
}
fn schedule_start() {
    var buf: u8[>..] = [];
    schedule_active = env("GOOSE_SCHEDULE", buf);
    schedule_trace = schedule_active && same_bytes(buf, "trace");
    schedule_limit = schedule_integer("GOOSE_SCHEDULE_LIMIT", 0);
    schedule_first = schedule_integer("GOOSE_SCHEDULE_FIRST", 4);
    schedule_text.clear();
}
fn schedule_emit() {
    if schedule_active { write_stderr(schedule_text); }
}
fn schedule_begin(l: Lifetimes&) {
    if l.pass < schedule_first { return; }
    schedule_text.append("SCHEDULESTART");
    dbg_kv(schedule_text, "pass", l.pass);
    dbg_kv(schedule_text, "roots", l.roots.len);
    dbg_kv(schedule_text, "cells", l.cells.len);
    dbg_kv(schedule_text, "frames", l.frames.len);
    dbg_kv(schedule_text, "sets", l.sets.len);
    schedule_text.push('\n');
}
fn schedule_revision(l: Lifetimes&, line: i64, name: const u8[:], id: i64, value: i64) {
    if !l.discovery || l.pass < schedule_first { return; }
    schedule_text.append("SCHEDULEREV ");
    schedule_text.append(name);
    dbg_kv(schedule_text, "pass", l.pass);
    dbg_kv(schedule_text, "line", line);
    dbg_kv(schedule_text, "frame", l.frame);
    dbg_kv(schedule_text, "island", l.island);
    dbg_kv(schedule_text, "function", l.frames[l.frame].function_node);
    dbg_kv(schedule_text, "id", id);
    dbg_kv(schedule_text, "value", value);
    dbg_kv(schedule_text, "revision", l.revision);
    schedule_text.push('\n');
}
fn schedule_pass(l: Lifetimes&, changes: i64, elapsed: i64) {
    schedule_text.append("SCHEDULEPASS");
    dbg_kv(schedule_text, "pass", l.pass);
    dbg_kv(schedule_text, "revisions", changes);
    dbg_kv(schedule_text, "elapsed_ns", elapsed);
    schedule_text.push('\n');
}
fn schedule_boundary(l: Lifetimes&, old: const LifeRound&) {
    if l.pass < schedule_first { return; }
    var caller_changes = 0; var result_changes = 0;
    var cell_changes = 0; var root_changes = 0;
    for i in 0..min(l.frames.len, old.frames.len) {
        let f: const LifeFrame& = l.frames[i]; let was: const LifeRoundFrame& = old.frames[i];
        if f.parent != was.parent || f.destination != was.destination || f.context != was.context { caller_changes += 1; }
        if !life_round_value(l, f.result, was.result) { result_changes += 1; }
    }
    for i in 0..min(l.cells.len, old.cells.len) {
        let c = life_round_cell(l.cells[i]); let was: const LifeRoundCell& = old.cells[i];
        if c.initial != was.initial || c.live_refs != was.live_refs || c.live != was.live ||
           c.initialized != was.initialized || c.committed != was.committed || c.depth != was.depth ||
           c.growshrink != was.growshrink { cell_changes += 1; }
    }
    for i in 0..min(l.roots.len, old.roots.len) {
        let r: const LifeRoot& = l.roots[i]; let was: const LifeRoundRoot& = old.roots[i];
        if r.live_contents != was.live_contents || r.first_kill != was.first_kill { root_changes += 1; }
    }
    schedule_text.append("SCHEDULEEND");
    dbg_kv(schedule_text, "pass", l.pass);
    dbg_kv(schedule_text, "caller_changes", caller_changes);
    dbg_kv(schedule_text, "result_changes", result_changes);
    dbg_kv(schedule_text, "cell_changes", cell_changes);
    dbg_kv(schedule_text, "root_changes", root_changes);
    dbg_kv(schedule_text, "sets", l.sets.len);
    dbg_kv(schedule_text, "round_stable", if life_round_stable(l, old) { 1 } else { 0 });
    schedule_text.push('\n');
}
