// A watch session keeps successful per-file parse results. Nodes are copied
// before checking because the checker mutates them in place.
import model;
import lexer;
import parser;
import expansion_bind;
import os;

var watch_active = false;
struct WatchProbe { path: i64, length: i64, kind: i64, present: bool, data: i64, size: i64 }
var watch_probes: WatchProbe[>..] = [];
var watch_probe_bytes: u8[>..] = [];

fn watch_note(path: const u8[:], kind: i64, present: bool, bytes: const u8[:]) {
    let start = watch_probe_bytes.len;
    watch_probe_bytes.append(path);
    let data = watch_probe_bytes.len;
    watch_probe_bytes.append(bytes);
    watch_probes.push(WatchProbe { path: start, length: path.len, kind: kind, present: present, data: data, size: bytes.len });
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
fn watch_wait() {
    var buf: u8[>..] = [];
    loop {
        for probe in watch_probes {
            let path = watch_probe_bytes[probe.path..probe.path + probe.length];
            if probe.kind == 0 {
                buf.clear();
                let present = read_file(path, buf);
                if present != probe.present || !same_bytes(buf, watch_probe_bytes[probe.data..probe.data + probe.size]) { return; }
            } else {
                let present = if probe.kind == 2 { is_dir(path) } else { file_exists(path) };
                if present != probe.present { return; }
            }
        }
        sleep_ms(100);
    }
}

struct WatchModule {
    library: bool, checkfree: bool, expansion: bool,
    text: i64, raw: i64, size: i64, old_text: i64,
    tokens: i64, token_count: i64, old_token: i64,
    nodes: i64, node_count: i64, old_node: i64, root: i64,
}
var watch_modules: WatchModule[>..] = [];
var watch_text: u8[>..] = [];
var watch_tokens: Token[>..] = [];
var watch_nodes: Node[>..] = [];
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
        // Canonical identifier IDs are local to one Program. Re-intern each
        // distinct spelling and reuse its new ID for subsequent tokens here.
        var old_ids: i32[1024] = [0; 1024];
        var new_ids: i32[1024] = [0; 1024];
        p.tokens.append(watch_tokens[m.tokens..m.tokens + m.token_count]);
        for id in tb..p.tokens.len {
            let t: Token& = p.tokens[id];
            let old_id = t.text_start;
            t.start += dt as i32; t.end += dt as i32; t.source = sid as u16;
            if t.kind != T_IDENT {
                if t.text_start != 0 { t.text_start += dt as i32; }
                else if t.kind == T_LAZY_BODY { t.integer += dt; }
            }
            if t.kind == T_IDENT {
                let slot = old_id & 1023;
                if old_id > 0 && old_ids[slot] == old_id {
                    p.tokens[id].text_start = new_ids[slot];
                } else {
                    intern_ident(p, id, t.integer as u32);
                    old_ids[slot] = old_id; new_ids[slot] = p.tokens[id].text_start;
                }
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
        watch_modules.push(WatchModule {
            library: s.library, checkfree: p.saw_inline_checkfree, expansion: expansion,
            text: watch_text.len, raw: s.text_len, size: size, old_text: s.text_start,
            tokens: watch_tokens.len, token_count: p.tokens.len - tb, old_token: tb,
            nodes: watch_nodes.len, node_count: p.nodes.len - nb, old_node: nb, root: root - nb,
        });
        watch_text.append(p.text[s.text_start..]); watch_tokens.append(p.tokens[tb..]); watch_nodes.append(p.nodes[nb..]);
    }
    p.saw_inline_checkfree = p.saw_inline_checkfree || had_checkfree;
    if expansion { bind_expansion_names(p, root); }
    return root, expansion;
}
