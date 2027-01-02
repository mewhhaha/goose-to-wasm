// What the processes that compile together have in common. Each is a copy of the
// first one, so what is not in here is its own. They add to the tables one at a
// time, with the lock. What is there stays as it is, so finding something needs
// no lock: whoever adds it writes all of it, then `fence()`, then what leads to
// it (a head, a count of what is ready, never an array's length, which goes up
// first), and whoever reads that has a `fence()` before looking at the rest.
import types;

extern fn wt_fork() -> i64;
extern fn wt_fork_wait(handle: i64) -> i64;
extern fn wt_fork_poll(milliseconds: i64) -> i64;
extern fn wt_memory_share(at: Tables&, count: i64, size: i64) -> i32;
extern fn wt_word_cas(word: i32[:], old: i64, next: i64) -> i64;
extern fn wt_fence();

// Only what is used of it takes memory.
struct Tables {
    edge: u8[32768],
    locked: i32[2], trace_ends: i32[64], next_job: i64, busy: i64, types_ready: i32, signatures_ready: i64, imports_ready: i64, alias_count: i32, pools_open: i64, leaving_at: i64, queues: bool, trims: bool, near: bool, bytes_viewed: bool, operations: i64, next_group: i64, cut_sets: i64,
    type_heads: i32[1024], list_heads: i32[256], text_heads: i32[1024],
    types: Type[..250000], fields: Field[..1000000], leaves: Leaf[..1000000], type_lists: i32[..2500000], list_next: i32[..2500000], variants: Variant[..200000], pools: Pool[..10000],
    fns: Fn[..250000], globals: Global[..200000], started: i32[..200000], instances: Instance[..250000], queue: i32[..250000], host_imports: HostImport[..20000],
    statics: Static[..250000], inners: Inner[..1000000], texts: Text[..250000], image: u8[..128000000],
    closures: Closure[..200000], captured: Captured[..250000], exits: Exit[..200000], far_rooms: FarRoom[..10000], shared_places: SharedPlace[..250000], shared_last: i32[..250000],
    workers: Worker[..10000], asks: Asked[..250000], relays: Relay[..250000], reaches: Reach[..2000000],
    made: Made[..250000], signatures: Signature[..50000], signature_bytes: u8[..1000000], codes: u8[..80000000], holes: Hole[..5000000], heads_code: u8[..20000000],
    traced: Traced[250000], trace: Fact[TRACE_ROOM], trace_args: i32[TRACE_ROOM],
    summaries: Summary[250000], sum_nodes: Node2[..2000000], sum_items: Item[..3000000], all_cuts: u64[..2500000],
    warned: Warned[..50000],
    far_edge: u8[32768],
}
let TRACE_ROOM: i64 = 8000000;
let TABLES_SIZE: i64 = 1000000000;     // more than it has, and less than the room of an array
var table_room: Tables[>..] = [];
var above: u8[>..] = [];      // so that memory reaches beyond the tables
// The bytes of the program's name make it longer without writing all of it.
extern fn lengthen(which: i64, out: Tables[>..]&) = "gs_os_arg";
fn open_tables() -> Tables& { above.push(0); lengthen(0, table_room); return table_room[0]; }
let all: Tables& = open_tables();
let types: Type[..250000]& = all.types; let fields: Field[..1000000]& = all.fields; let leaves: Leaf[..1000000]& = all.leaves; let type_lists: i32[..2500000]& = all.type_lists; let list_next: i32[..2500000]& = all.list_next;
let variants: Variant[..200000]& = all.variants; let pools: Pool[..10000]& = all.pools; let fns: Fn[..250000]& = all.fns; let globals: Global[..200000]& = all.globals; let started: i32[..200000]& = all.started;
let instances: Instance[..250000]& = all.instances; let queue: i32[..250000]& = all.queue; let host_imports: HostImport[..20000]& = all.host_imports; let statics: Static[..250000]& = all.statics; let inners: Inner[..1000000]& = all.inners;
let texts: Text[..250000]& = all.texts; let image: u8[..128000000]& = all.image; let closures: Closure[..200000]& = all.closures; let captured: Captured[..250000]& = all.captured; let exits: Exit[..200000]& = all.exits;
let far_rooms: FarRoom[..10000]& = all.far_rooms; let shared_places: SharedPlace[..250000]& = all.shared_places; let shared_last: i32[..250000]& = all.shared_last; let workers: Worker[..10000]& = all.workers; let asks: Asked[..250000]& = all.asks; let relays: Relay[..250000]& = all.relays; let reaches: Reach[..2000000]& = all.reaches;
let made: Made[..250000]& = all.made; let signatures: Signature[..50000]& = all.signatures; let signature_bytes: u8[..1000000]& = all.signature_bytes; let codes: u8[..80000000]& = all.codes; let holes: Hole[..5000000]& = all.holes; let heads_code: u8[..20000000]& = all.heads_code;
let summaries: Summary[250000]& = all.summaries; let sum_nodes: Node2[..2000000]& = all.sum_nodes; let sum_items: Item[..3000000]& = all.sum_items; let all_cuts: u64[..2500000]& = all.all_cuts;
let traced: Traced[250000]& = all.traced; let trace: Fact[TRACE_ROOM]& = all.trace; let trace_args: i32[TRACE_ROOM]& = all.trace_args;

var jobs: i64 = 1;
var together: bool = false;        // others are at work
var lock_depth: i64 = 0;
// The processes that this one has made. They end when it ends.
var helpers: i64[>..] = []; var waits: i64 = 0;
// The others could wait without end for what one should have done that ended early.
fn see_helpers(time: i64) {
    let ended = wt_fork_poll(time); if ended <= 0 { return; } if wt_fork_wait(ended) != 0 { exit(AGAIN_ALONE); }
    for h, i in helpers { if h == ended { helpers[i] = helpers[helpers.len - 1]; helpers.pop(); break; } }
}
fn wait_a_little() { var x: i32[1] = [0]; for i in 0..20 { wt_word_cas(x[..], 0, 0); } waits++; if waits & 255 == 0 { see_helpers(0); } }
fn lock() { if together { if lock_depth == 0 { while wt_word_cas(all.locked[..], 0, 1) != 0 { wait_a_little(); } } lock_depth++; } }
fn unlock() { if together { lock_depth--; if lock_depth == 0 { all.types_ready = types.len as i32; wt_word_cas(all.locked[..], 1, 0); } } }
inline fn fence() { if together { wt_fence(); } }
// Something went wrong, or a table is full: one process does it all once more, and tells what it is.
let AGAIN_ALONE: i32 = 9;
// `let K = 3;` is the number 3 wherever it is used, until a reference to K is
// written to. As much is made by then, it all starts again with --lets-move,
// where each `let` that a function gets by reference or that has `&` in front is a variable.
let LETS_MOVE: i32 = 11;
var lets_move: bool = false; var let_lent: bool = false;
fn find_moving_lets() {
    for f in fns.len { if bodies[f].node < 0 && fns[f].body_len > 0 { here = fns[f].space; let first_node = nodes.len; let first_events = events.len; parse_body(f); see_lent(first_node); nodes.resize(first_node); drop_locals(first_node); events.resize(first_events); bodies[f].node = -1; } } here = -1; see_lent(0);
}
fn see_lent(from: i64) {
    for k in from..nodes.len { let n = nodes[k];
        var first: i32 = -1; var name: i32 = -1; var at = 0; if n.kind == N_CALL { first = n.b; name = nodes[n.a].name; if nodes[n.a].kind == N_MEMBER { if may_write(name, 0) { moves(nodes[n.a].a); } at = 1; } else if nodes[n.a].kind != N_NAME { name = -1; } } else if n.kind == N_UNARY && n.op == T_AND { moves(n.a); } else if n.kind == N_VAR && n.c >= 0 { moves(n.a); } else if n.kind == N_ASSIGN && n.op == T_BIND { moves(n.b); }
        while first >= 0 { if n.kind != N_CALL || may_write(name, at) { moves(first); } first = nodes[first].next; at++; }
    }
}
fn may_write(name: i32, at: i64) -> bool { return if name >= 0 && find_functions(name) < 0 { at == 0 && name >= W_PUSH && name <= W_LAST_BUILTIN || hook_writes && name >= W_PRINT && name <= W_FORMAT } else { by_reference(Event { name: -1, callee: name, position: at as! i32 }) }; }
fn moves(node: i64) { if node < 0 || nodes[node].kind != N_NAME { return; } for g in globals.len { if globals[g].kind == G_CONST && globals[g].name == nodes[node].name && (globals[g].flags & F_CONST) == 0 { globals[g].moves = true; } } }
// The errors are told.
let TOLD: i32 = 10;
var failure: i32 = 1;
// What was read or looked for, each with a sum of its bytes, for who waits for it to change.
var inputs_path: const u8[:] = ""; var looked_at: u8[>..] = [];
fn looked(path: const u8[:], there: bool, bytes: const u8[:]) {
    if inputs_path.len == 0 { return; } var sum: u64 = 1; if there { for b in bytes { sum = (sum ^ b as u64) * 1099511628211; } } else { sum = 0; }
    looked_at.append(path); looked_at.push(0); looked_at.format(sum); looked_at.push(0);
}
fn write_inputs() { if inputs_path.len == 0 { return; } for e in embedded { looked(strings[e.end..e.path_end], true, strings[e.start..e.end]); } write_file(inputs_path, looked_at); }
fn stop_here() { messages_end(); write_inputs(); exit(failure); }
