// Stops for a debugger (docs/WASM_DEBUG_MAP.md): before each statement the
// program calls its host with the number of a stop. A section of the module says
// where that is, and which local has the value of which name there.
import call;
import emit;

let H_STOP: i64 = H_BASE + 18;
struct Stop { instance: i32, at: i64, name: i32, entry: bool, first: i32, count: i32 }
struct Shown { key: i32, name: i32, tag: u8, kind: u8, given: bool, local: i32 = -1 }
var stops: Stop[>..] = []; var rows: i64[>..] = [];      // the stops that are written: some functions are made twice
var shown_vars: Shown[>..] = [];
var stopped_in: i32 = -1;       // the function that had a stop last
struct Kept_local { key: i32, local: i32 }
var kept_locals: Kept_local[>..] = [];      // of the function that is written

fn first_of(node: i64) -> i64 {
    var n = node; if nodes[n].kind == N_FOR { n = nodes[n].a; }
    loop { let k = nodes[n].kind; if !(k >= N_BINARY && k <= N_CAST || k == N_ASSIGN) || nodes[n].a < 0 || nodes[nodes[n].a].at > nodes[n].at { return n; } n = nodes[n].a; }
}
// The block `inside` has this statement. One on the line where its block begins belongs to what is around it.
fn add_stop(node: i64, inside: i64, value: bool) {
    if !with_stops || dead || in_start || filling { return; }
    let n = first_of(node); let at: i64 = nodes[n].at; if at < 0 || sources[source_of(at)].library || instances[maker].f < 0 { return; }
    let outermost = frame == 0 && stopped_in < 0; if value && !outermost && nodes[inside].line == nodes[n].line { return; }
    let first = shown_vars.len; let from = op_args.len;
    for v, i in vars {
        if v.frame != frame || v.open || v.name == W_UNDERSCORE || v.val.type_id < 0 || scope >= 0 && is_hidden(i as i32) { continue; }
        if v.bit > 0 && (given_all >> v.bit - 1 & 1) == 0 { continue; }
        let t = number_type(v.val.type_id); if t < TY_BOOL || t > TY_F64 || t == TY_VARINT || v.val.kind != V_VALUE && v.val.kind != V_SLOTS && v.val.kind != V_MEMORY { continue; }
        let op = leaf(v.val, 0); op_args.push(op); shown_vars.push(Shown { key: v.key, name: v.name, tag: (if t == TY_BOOL { 1 } else { t - 1 }) as! u8, kind: machine(t), given: v.val.kind == V_VALUE && ops[op].code == O_PARAM });
    }
    if stops.len >= 4096 || shown_vars.len - first > 64 { node_error(node, "wasm: debug map exceeds 4096 statements or 64 visible locals"); op_args.resize(from); return; }
    stops.push(Stop { maker, at, fns[frames[frame].f].name, outermost, first as i32, (shown_vars.len - first) as i32 }); stopped_in = maker;
    op_args.push(const32(stops.len - 1)); put_effect(O_CALL, 0, from as i32, (op_args.len - from) as i32, 0, H_STOP);
}
fn write_stop(o: const Op&) {
    let number = op_args[o.a + o.b - 1]; let first: i64 = stops[const_value(number)].first;
    for k in 0..o.b - 1 {
        let s .= shown_vars[first + k]; let id = op_args[o.a + k]; if s.given { s.local = ops[id].imm as! i32; continue; }
        for l in kept_locals { if l.key == s.key { s.local = l.local; } }
        if s.local < 0 { s.local = local_count; local_count++; free_locals.push(-1); local_kinds.push(s.kind); kept_locals.push(Kept_local { s.key, s.local }); }
        write_operand(id); byte(0x21); unsigned(code, s.local);
    }
    byte(0x41); signed(code, rows.len); rows.push(const_value(number));
}
// Up to 240 bytes of the line, as they can be shown anywhere.
fn write_line(to: u8[>..]&, at: i64) {
    let end = sources[source_of(at)].end; var from = at; while from > sources[source_of(at)].start && text[from - 1] != '\n' { from--; }
    var until = from; while until < end && until - from < 240 && text[until] != '\n' && text[until] != '\r' { until++; }
    unsigned(to, until - from); for c in text[from..until] { to.push(if c == '\t' { ' ' } else if c < 32 || c > 126 { '?' } else { c }); }
}
fn line_number(at: i64) -> i64 { let from = sources[source_of(at)].start; var line = 1; for c in text[from..at] { if c == '\n' { line++; } } return line; }
// The section has a row for each stop.
fn stops_section(to: u8[>..]&, first_function: i64) {
    for row in rows {
        let s = stops[row]; let source = sources[source_of(s.at)]; name_bytes(to, strings[source.path_start..source.path_end]); unsigned(to, line_number(s.at));
        unsigned(to, first_function + numbers[instances[s.instance].symbol]); name_bytes(to, if s.name > 0 && name_text(s.name)[0] != ' ' { name_text(s.name) } else { "<anonymous>" }); unsigned(to, if s.entry { 1 } else { 0 }); write_line(to, s.at);
        for v in shown_vars[s.first as i64..(s.first + s.count) as i64] { unsigned(to, v.local + 1); name_bytes(to, name_text(v.name)); unsigned(to, v.tag); unsigned(to, v.key); }
        unsigned(to, 0);
    }
}
