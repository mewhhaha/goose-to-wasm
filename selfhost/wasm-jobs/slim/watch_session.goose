import model;
import checker;
import codegen;

// Wasm-only slim stub replacing selfhost/watch_session.goose when built with
// `selfhost/wasm-jobs/build.py --slim`.

struct WatchSession {
    active: bool = false,
}
var ws_scope_parents: i64[>..] = [];
var ws_scope_depths: i64[>..] = [];
var ws_scope_functions: i64[>..] = [];
var ws_pool_references: i64[>..] = [];

fn ws_program_clear(p: Program&) {}
fn ws_reset(ws: WatchSession&, store: CgWsModuleStore&) {}
fn ws_seed_baseline(p: Program&, c: Checker&, ws: WatchSession&,
                    pre_sym_flags: const i64[:], pre_node_flags: const i64[:],
                    scope_count: i64, pool_ref_count: i64, check_only: bool) {}
