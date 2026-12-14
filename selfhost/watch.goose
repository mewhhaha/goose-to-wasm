// A watch session keeps successful per-file parse results. Nodes are copied
// before checking because the checker mutates them in place.
import model;
import lexer;
import parser;
import expansion_bind;
import os;

var watch_active = false;
fn watch_set_active(active: bool) { watch_active = active; }
struct WatchProbe { path: i64, length: i64, kind: i64, present: bool, data: i64, size: i64, source_id: i32 = -1 }
var watch_probes: WatchProbe[>..] = [];
var watch_probe_bytes: u8[>..] = [];
var watch_probe_base_bytes: i64 = 0;

fn watch_note(path: const u8[:], kind: i64, present: bool, bytes: const u8[:]) {
    let start = watch_probe_bytes.len;
    watch_probe_bytes.append(path);
    let data = watch_probe_bytes.len;
    watch_probe_bytes.append(bytes);
    watch_probes.push(WatchProbe { path: start, length: path.len, kind: kind, present: present, data: data, size: bytes.len, source_id: -1 });
}
fn watch_set_last_probe_sid(source_id: i64) {
    if watch_probes.len > 0 { watch_probes[watch_probes.len - 1].source_id = source_id as i32; }
}
fn watch_update_probe_bytes(probe_idx: i64, present: bool, bytes: const u8[:]) {
    if probe_idx < 0 || probe_idx >= watch_probes.len { return; }
    watch_probes[probe_idx].present = present;
    let data = watch_probe_bytes.len;
    watch_probe_bytes.append(bytes);
    watch_probes[probe_idx].data = data;
    watch_probes[probe_idx].size = bytes.len;
    if watch_probe_bytes.len > watch_probe_base_bytes * 2 + 1048576 {
        var next_bytes: u8[>..] = [];
        for i in 0..watch_probes.len {
            let pr = watch_probes[i];
            let np = next_bytes.len;
            next_bytes.append(watch_probe_bytes[pr.path..pr.path + pr.length]);
            let nd = next_bytes.len;
            next_bytes.append(watch_probe_bytes[pr.data..pr.data + pr.size]);
            watch_probes[i].path = np;
            watch_probes[i].data = nd;
        }
        watch_probe_bytes.clear();
        watch_probe_bytes.append(next_bytes);
        watch_probe_base_bytes = watch_probe_bytes.len;
    }
}
fn watch_read(path: const u8[:], bytes: u8[>..]&) -> bool {
    let start = bytes.len;
    let ok = read_file(path, bytes);
    if watch_active { watch_note(path, 0, ok, bytes[start..]); }
    return ok;
}
fn watch_exists(path: const u8[:], directory: bool = false) -> bool {
    let ok = if directory { is_dir(path) } else { file_exists(path) };
    if watch_active { watch_note(path, if directory { 2 } else { 1 }, ok, ""); }
    return ok;
}
fn gp_watch_probe_events(paths: const u8[:], setup: bool) -> bool { return false; }
fn gp_watch_daemon_check() -> bool { return false; }
fn gp_watch_output_matches(path: const u8[:]) -> bool { return false; }
fn gp_daemon_client(mode: i64, sock_path: const u8[:], argv_blob: const u8[:]) -> i64 { return -1; }
fn gp_daemon_serve_next(sock_path: const u8[:], idle_secs: i64, out_argv: u8[>..]&, out_cwd: u8[>..]&, out_env: u8[>..]&) -> i64 { return 0; }
fn gp_daemon_serve_finish(exit_code: i64) {}
fn gp_watch_write_spliced(path: const u8[:], base: const u8[:], hdr: const u8[:], patch: const u8[:],
                          kinds: const u8[:], offs: const i64[:], lens: const i64[:], pwrite_ok: bool) -> bool {
    var buf: u8[>..] = [];
    for i in 0..kinds.len {
        let k = kinds[i];
        let o = offs[i];
        let l = lens[i];
        if l <= 0 { continue; }
        if k == 0 { buf.append(base[o..o + l]); }
        else if k == 1 { buf.append(hdr[o..o + l]); }
        else { buf.append(patch[o..o + l]); }
    }
    return write_file(path, buf);
}
fn watch_scan_probes(events: bool, dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) {
    var buf: u8[>..] = [];
    for probe, idx in watch_probes {
        let path = watch_probe_bytes[probe.path..probe.path + probe.length];
        if events && !gp_watch_probe_events(path, false) { continue; }
        if probe.kind == 0 {
            buf.clear();
            let present = read_file(path, buf);
            if present != probe.present || !same_bytes(buf, watch_probe_bytes[probe.data..probe.data + probe.size]) {
                dirty_probes.push(idx as i32);
                dirty_starts.push(dirty_bytes.len);
                if present { dirty_bytes.append(buf); dirty_lens.push(buf.len); }
                else { dirty_lens.push(-1); }
            }
        } else {
            let present = if probe.kind == 2 { is_dir(path) } else { file_exists(path) };
            if present != probe.present {
                dirty_probes.push(idx as i32);
                dirty_starts.push(dirty_bytes.len);
                dirty_lens.push(if present { 0 } else { -1 });
            }
        }
    }
}
fn watch_arm_probes(dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) -> bool {
    dirty_probes.clear(); dirty_bytes.clear(); dirty_starts.clear(); dirty_lens.clear();
    var paths: u8[>..] = [];
    var valid_paths = true;
    for probe in watch_probes {
        let path = watch_probe_bytes[probe.path..probe.path + probe.length];
        var valid = true;
        for b in path { if b == 0 { valid = false; break; } }
        if valid && path.len > 0 { paths.append(path); paths.push(0); } else { valid_paths = false; }
    }
    // Subscribe before comparing bytes so a save during setup or build is visible.
    let events = valid_paths && paths.len > 0 && gp_watch_probe_events(paths, true);
    watch_scan_probes(events, dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
    return events;
}
fn watch_daemon_check_dirty(dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) {
    dirty_probes.clear(); dirty_bytes.clear(); dirty_starts.clear(); dirty_lens.clear();
    let fast = gp_watch_daemon_check();
    watch_scan_probes(fast, dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
}
fn watch_wait_dirty(events: bool, dirty_probes: i32[>..]&, dirty_bytes: u8[>..]&, dirty_starts: i64[>..]&, dirty_lens: i64[>..]& ) {
    // Without notifications, respond quickly to a burst of edits. Budget
    // about ten sleep ticks per tick spent scanning, then resume idle polling.
    var delay: i64 = 2;
    var waited: i64 = 0;
    while dirty_probes.len == 0 {
        if events {
            if !gp_watch_probe_events("", false) { sleep_ms(100); }
        } else {
            sleep_ms(delay);
        }
        let start = if !events && delay < 100 { clock_ns() } else { 0 };
        watch_scan_probes(events, dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
        if !events && delay < 100 {
            waited += delay;
            let scan_delay = (clock_ns() - start) / 100000;
            delay = min(100, max(scan_delay, if waited >= 250 { delay * 2 } else { delay }));
        }
    }
}
fn watch_wait() {
    var dp: i32[>..] = []; var db: u8[>..] = []; var ds: i64[>..] = []; var dl: i64[>..] = [];
    let events = watch_arm_probes(dp, db, ds, dl);
    watch_wait_dirty(events, dp, db, ds, dl);
}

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
// Store one representative per distinct spelling, in first-use order. A
// changed canonical ID only requires patching occurrences of that spelling.
struct WatchSpelling { first: i32, last: i32 }
var watch_spellings: WatchSpelling[>..] = [];
var watch_next_ident: i32[>..] = [];
var watch_spelling_index: i32[>..] = [];

fn watch_index_spellings(p: Program&, start: i64) {
    let begin = watch_spellings.len;
    let links = watch_next_ident.len;
    let target_links = links + p.tokens.len - start;
    while watch_next_ident.len < target_links { watch_next_ident.push(-1); }
    for i in start..p.tokens.len {
        let t = p.tokens[i];
        if t.kind != T_IDENT { continue; }
        let key = t.text_start;
        while watch_spelling_index.len <= (key as i64) { watch_spelling_index.push(-1); }
        let offset = (i - start) as i32;
        if key <= 0 || watch_spelling_index[key] < begin {
            if key > 0 { watch_spelling_index[key] = watch_spellings.len as i32; }
            watch_spellings.push(WatchSpelling { first: offset, last: offset });
        } else {
            let spelling: WatchSpelling& = watch_spellings[watch_spelling_index[key]];
            watch_next_ident[links + spelling.last] = offset;
            spelling.last = offset;
        }
    }
}
var watch_reused: i64 = 0;
// A syntax slot identifies a node in an exact, unmodified module image.
var watch_source_modules: i32[>..] = [];
fn watch_syntax_slot(p: Program&, id: i64) -> i64 {
    if id < 0 || p.nodes[id].token < 0 { return -1; }
    let sid = p.tokens[p.nodes[id].token].source as i64;
    if sid >= watch_source_modules.len || watch_source_modules[sid] < 0 { return -1; }
    let m: const WatchModule& = watch_modules[watch_source_modules[sid]];
    let offset = id - (p.sources[sid].root - m.root);
    if offset < 0 || offset >= m.node_count { return -1; }
    return m.nodes + offset;
}

fn watch_parse(p: Program&, sid: i64) -> i64, bool {
    let s = p.sources[sid];
    let raw = p.text[s.text_start..s.text_start + s.text_len];
    let nb = p.nodes.len; let tb = p.tokens.len;
    watch_source_modules.resize(sid + 1, -1);
    for m, index in watch_modules {
        if m.library != s.library || m.raw != raw.len || !same_bytes(raw, watch_text[m.text..m.text + m.raw]) { continue; }
        p.text.append(watch_text[m.text + m.raw..m.text + m.size]);
        let dt = s.text_start - m.old_text;
        p.tokens.append(watch_tokens[m.tokens..m.tokens + m.token_count]);
        if dt != 0 || sid != m.source {
            for id in tb..p.tokens.len {
                let t: Token& = p.tokens[id];
                t.start += dt as i32; t.end += dt as i32; t.source = sid as u16;
                if t.kind != T_IDENT {
                    if t.text_start != 0 { t.text_start += dt as i32; }
                    else if t.kind == T_LAZY_BODY { t.integer += dt; }
                }
            }
        }
        for spelling in watch_spellings[m.spellings..m.spellings + m.spelling_count] {
            let id = tb + spelling.first;
            let old = p.tokens[id].text_start;
            intern_ident_token(p, id);
            let canonical = p.tokens[id].text_start;
            if canonical == old { continue; }
            var next = watch_next_ident[m.tokens + spelling.first];
            while next >= 0 {
                p.tokens[tb + next].text_start = canonical;
                next = watch_next_ident[m.tokens + next];
            }
        }
        p.nodes.append(watch_nodes[m.nodes..m.nodes + m.node_count]);
        if tb != m.old_token || nb != m.old_node {
            for i in nb..p.nodes.len {
                p.nodes[i] = parse_rebase_node(p.nodes[i], tb - m.old_token, nb - m.old_node);
            }
        }
        let root = nb + m.root;
        p.sources[sid].token_start = tb; p.sources[sid].token_end = p.tokens.len; p.sources[sid].root = root;
        if m.checkfree { p.saw_inline_checkfree = true; }
        if m.expansion { bind_expansion_names(p, root); }
        watch_modules[index].last_build = watch_build_seq;
        watch_source_modules[sid] = index as i32;
        watch_reused++;
        return root, m.expansion;
    }
    let extras = p.node_extras.len;
    let columns = p.token_columns.len;
    let had_checkfree = p.saw_inline_checkfree;
    p.saw_inline_checkfree = false;
    lex_source(p, sid, s.library);
    let root, expansion = parse_source(p, sid, false);
    if p.diagnostics.len == 0 && p.warnings.len == 0 && extras == p.node_extras.len && columns == p.token_columns.len {
        let size = p.text.len - s.text_start;
        watch_source_modules[sid] = watch_modules.len as i32;
        let spellings = watch_spellings.len; watch_index_spellings(p, tb);
        watch_modules.push(WatchModule {
            library: s.library, checkfree: p.saw_inline_checkfree, expansion: expansion,
            text: watch_text.len, raw: s.text_len, size: size, old_text: s.text_start,
            tokens: watch_tokens.len, token_count: p.tokens.len - tb, old_token: tb, source: sid,
            spellings: spellings, spelling_count: watch_spellings.len - spellings,
            nodes: watch_nodes.len, node_count: p.nodes.len - nb, old_node: nb, root: root - nb,
            last_build: watch_build_seq,
        });
        watch_text.append(p.text[s.text_start..]); watch_tokens.append(p.tokens[tb..]); watch_nodes.append(p.nodes[nb..]);
    }
    p.saw_inline_checkfree = p.saw_inline_checkfree || had_checkfree;
    if expansion { bind_expansion_names(p, root); }
    return root, expansion;
}

fn watch_compact_modules(old_to_new_mod: i32[>..]&, old_to_new_node_off: i64[>..]&) -> bool {
    var dead_count: i64 = 0;
    for m in watch_modules {
        if m.last_build != watch_build_seq { dead_count += 1; }
    }
    if dead_count == 0 { return false; }
    old_to_new_mod.clear(); old_to_new_mod.resize(watch_modules.len, -1);
    old_to_new_node_off.clear(); old_to_new_node_off.resize(watch_modules.len, 0);
    var n_mods: WatchModule[>..] = [];
    var n_text: u8[>..] = [];
    var n_tokens: Token[>..] = [];
    var n_nodes: Node[>..] = [];
    var n_spellings: WatchSpelling[>..] = [];
    var n_next_ident: i32[>..] = [];
    for m, idx in watch_modules {
        if m.last_build != watch_build_seq { continue; }
        let new_idx = n_mods.len as i32;
        let nt = n_text.len;
        let nk = n_tokens.len;
        let nn = n_nodes.len;
        let ns = n_spellings.len;
        n_text.append(watch_text[m.text..m.text + m.size]);
        n_tokens.append(watch_tokens[m.tokens..m.tokens + m.token_count]);
        n_next_ident.append(watch_next_ident[m.tokens..m.tokens + m.token_count]);
        n_nodes.append(watch_nodes[m.nodes..m.nodes + m.node_count]);
        n_spellings.append(watch_spellings[m.spellings..m.spellings + m.spelling_count]);
        var nm = m;
        nm.text = nt; nm.tokens = nk; nm.nodes = nn; nm.spellings = ns;
        old_to_new_mod[idx] = new_idx;
        old_to_new_node_off[idx] = nn - m.nodes;
        n_mods.push(nm);
    }
    watch_modules.clear(); watch_modules.append(n_mods);
    watch_text.clear(); watch_text.append(n_text);
    watch_tokens.clear(); watch_tokens.append(n_tokens);
    watch_nodes.clear(); watch_nodes.append(n_nodes);
    watch_spellings.clear(); watch_spellings.append(n_spellings);
    watch_next_ident.clear(); watch_next_ident.append(n_next_ident);
    watch_spelling_index.clear();
    return true;
}
