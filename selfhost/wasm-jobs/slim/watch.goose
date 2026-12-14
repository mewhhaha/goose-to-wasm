import os;
import model;
import parser;

// Wasm-only slim stub replacing selfhost/watch.goose when built with
// `selfhost/wasm-jobs/build.py --slim`. Keeping watch_active as a constant
// `false` lets dead-code elimination drop all watch/daemon paths across the
// checker, lifetime analyzer, optimizer, and Wasm backend.

let watch_active = false;
fn watch_set_active(active: bool) {}
struct WatchProbe { path: i64, length: i64, kind: i64, present: bool, data: i64, size: i64, source_id: i32 = -1 }
var watch_probes: WatchProbe[>..] = [];
var watch_probe_bytes: u8[>..] = [];
var watch_probe_base_bytes: i64 = 0;

fn watch_note(path: const u8[:], kind: i64, present: bool, bytes: const u8[:]) {}
fn watch_set_last_probe_sid(source_id: i64) {}
fn watch_update_probe_bytes(probe_idx: i64, present: bool, bytes: const u8[:]) {}

fn watch_read(path: const u8[:], bytes: u8[>..]&) -> bool {
    return read_file(path, bytes);
}
fn watch_exists(path: const u8[:], directory: bool = false) -> bool {
    if directory { return is_dir(path); }
    return file_exists(path);
}

fn gp_watch_probe_events(paths: const u8[:], setup: bool) -> bool { return false; }
fn gp_watch_daemon_check() -> bool { return false; }
fn gp_watch_output_matches(path: const u8[:]) -> bool { return false; }
fn gp_daemon_client(mode: i64, sock_path: const u8[:], argv_blob: const u8[:]) -> i64 { return -1; }
fn gp_daemon_serve_next(sock_path: const u8[:], idle_secs: i64, out_argv: u8[>..]&, out_cwd: u8[>..]&, out_env: u8[>..]&) -> i64 { return 0; }
fn gp_daemon_serve_finish(exit_code: i64) {}
fn gp_watch_write_spliced(path: const u8[:], base: const u8[:], hdr: const u8[:], patch: const u8[:],
                          seg_kind: const u8[:], seg_off: const i64[:], seg_len: const i64[:], executable: bool) -> bool {
    return false;
}
fn watch_arm_probes(dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) -> bool { return false; }
fn watch_daemon_check_dirty(dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) {}
fn watch_wait_dirty(events: bool, dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) {}

struct WatchModule {
    library: bool, checkfree: bool, expansion: bool,
    text: i64, raw: i64, size: i64, old_text: i64,
    tokens: i64, token_count: i64, old_token: i64, source: i64,
    spellings: i64, spelling_count: i64,
    nodes: i64, node_count: i64, old_node: i64, root: i64,
    last_build: i64 = 0,
}
var watch_build_seq: i64 = 0;
var watch_modules: WatchModule[>..] = [];
var watch_text: u8[>..] = [];
var watch_tokens: Token[>..] = [];
var watch_nodes: Node[>..] = [];
struct WatchSpelling { first: i32, last: i32 }
var watch_spellings: WatchSpelling[>..] = [];
var watch_next_ident: i32[>..] = [];
var watch_spelling_index: i32[>..] = [];
var watch_reused: i64 = 0;
var watch_source_modules: i32[>..] = [];

fn watch_syntax_slot(p: Program&, id: i64) -> i64 { return -1; }
fn watch_parse(p: Program&, sid: i64) -> i64, bool { return parse_source(p, sid), false; }
fn watch_compact_modules(old_to_new_mod: i32[>..]&, old_to_new_node_off: i64[>..]&) -> bool { return false; }
