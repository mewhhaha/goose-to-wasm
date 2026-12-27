import model;
import parallel;
import lexer;
import parser;
import watch;
import expansion_bind;
import os;

struct SourceRequest { start: i64, length: i64, token: i64 = -1, package: i64 = -1, source: i64 = -1, index: i64 = -1, library: bool = false }
struct SourcePackage {
    name: i64, start: i64, length: i64,
    repo: i64 = -1, repo_len: i64 = 0, revision: i64 = -1, revision_len: i64 = 0,
    main_thread_only: bool = false,
}

fn source_directory(path: const u8[:], out: u8[>..]&) {
    var end = 0;
    for byte, i in path { if byte == '/' || byte == '\\' { end = i + 1; } }
    out.append(path[..end]);
}
fn source_absolute(path: const u8[:]) -> bool {
    if path.len == 0 { return false; }
    if path[0] == '/' || path[0] == '\\' { return true; }
    return path.len > 2 && path[1] == ':';
}
fn source_normalize(path: const u8[:], out: u8[>..]&) {
    var starts: i64[>..] = [];
    var sizes: i64[>..] = [];
    var at = 0;
    let absolute = source_absolute(path);
    let unc = path.len >= 2 && path[0] == '\\' && path[1] == '\\';
    while at < path.len {
        while at < path.len && (path[at] == '/' || path[at] == '\\') { at++; }
        let start = at;
        while at < path.len && path[at] != '/' && path[at] != '\\' { at++; }
        let length = at - start;
        if length == 0 || length == 1 && path[start] == '.' { continue; }
        if length == 2 && path[start] == '.' && path[start + 1] == '.' {
            if starts.len > 0 {
                let last = starts.len - 1;
                if (!unc || last >= 2) &&
                   (last > 0 || sizes[0] != 2 || path[starts[0] + 1] != ':') &&
                   (sizes[last] != 2 || path[starts[last]] != '.' || path[starts[last] + 1] != '.') {
                    starts.pop(); sizes.pop(); continue;
                }
            }
            if absolute { continue; }
        }
        starts.push(start); sizes.push(length);
    }
    let sep: u8 = if unc { '\\' } else { '/' };
    if unc { out.append("\\\\"); }
    else if absolute && (path[0] == '/' || path[0] == '\\') { out.push('/'); }
    for start, i in starts {
        if out.len > 0 && out[out.len - 1] != '/' && out[out.len - 1] != '\\' { out.push(sep); }
        out.append(path[start..start + sizes[i]]);
    }
    if out.len == 0 { out.append("."); }
}
// Keep traversal order in the existing arrays. Both serial requests and the
// parallel closure append one offset per ID into their own path pool.
struct SourcePath { start: i64, length: i64, hash: i64 }
root struct SourcePathIndex {
    paths: SourcePath[>..] = [],
    slots: i32[>..] = [],
}
fn source_path_insert(index: SourcePathIndex&, id: i64) {
    let mask = index.slots.len - 1;
    var slot = index.paths[id].hash & mask;
    while index.slots[slot] >= 0 { slot = (slot + 1) & mask; }
    index.slots[slot] = id as i32;
}
fn source_path_add(index: SourcePathIndex&, start: i64, path: const u8[:]) {
    let entry = SourcePath { start: start, length: path.len, hash: bytes_hash(path) };
    if (index.paths.len + 1) * 2 > index.slots.len {
        let size = if index.slots.len == 0 { 16 } else { index.slots.len * 2 };
        // The parallel parser holds the index through its shared context.
        // Rehash without shrinking storage while that borrow is live.
        for slot in 0..index.slots.len { index.slots[slot] = -1; }
        while index.slots.len < size { index.slots.push(-1); }
        for id in 0..index.paths.len { source_path_insert(index, id); }
    }
    index.paths.push(entry);
    source_path_insert(index, index.paths.len - 1);
}
fn source_path_find(index: const SourcePathIndex&, pool: const u8[:], path: const u8[:]) -> i64 {
    if index.slots.len == 0 { return -1; }
    let mask = index.slots.len - 1;
    let hash = bytes_hash(path);
    var slot = hash & mask;
    while index.slots[slot] >= 0 {
        let id = index.slots[slot];
        let entry = index.paths[id];
        if entry.hash == hash && entry.length == path.len &&
           same_bytes(pool[entry.start..entry.start + entry.length], path) { return id; }
        slot = (slot + 1) & mask;
    }
    return -1;
}

fn source_request(p: Program&, pending: SourceRequest[>..]&, seen: SourceRequest[>..]&, seen_index: SourcePathIndex&,
                  path: const u8[:], token: i64, package: i64 = -1, library: bool = false) {
    var normalized: u8[>..] = [];
    source_normalize(path, normalized);
    source_request_normalized(p, pending, seen, seen_index, normalized, token, package, library);
}
fn source_request_normalized(p: Program&, pending: SourceRequest[>..]&, seen: SourceRequest[>..]&, seen_index: SourcePathIndex&,
                             normalized: const u8[:], token: i64, package: i64, library: bool) {
    if seen.len > 0 {
        // A single-file program never needs either index buffer. Insert the
        // entry on the first import, before looking up a possible cycle.
        if seen_index.paths.len == 0 {
            let entry = seen[0];
            source_path_add(seen_index, entry.start, p.text[entry.start..entry.start + entry.length]);
        }
        let id = source_path_find(seen_index, p.text, normalized);
        if id >= 0 {
            // A queued shared dependency must run before its new importer.
            if seen[id].source == -1 { pending.push(seen[id]); }
            return;
        }
        source_path_add(seen_index, p.text.len, normalized);
    }
    let start = p.text.len;
    p.text.append(normalized);
    let request = SourceRequest { start: start, length: normalized.len, token: token, package: package, index: seen.len, library: library };
    pending.push(request); seen.push(request);
}
fn source_package(p: Program&, packages: SourcePackage[>..]&, name: i64) -> i64 {
    for package, i in packages { if same_name(p, package.name, name) { return i; } }
    return -1;
}
recursive fn source_embed_literal(p: Program&, node: i64, depth: i64 = 0) -> i64 {
    if node < 0 || depth > 128 { return -1; }
    let n = p.nodes[node];
    if n.kind == N_STRING { return n.token; }
    if n.kind == N_CAST || n.kind == N_UNARY && n.integer == T_MUL { return source_embed_literal(p, n.left, depth + 1); }
    if n.kind != N_NAME || n.symbol < 0 { return -1; }
    let symbol = p.symbols[n.symbol];
    if (symbol.flags & S_GLOBAL) == 0 || (symbol.flags & S_MUTABLE) != 0 || symbol.node < 0 { return -1; }
    let declaration = p.nodes[symbol.node];
    if declaration.kind != N_VARIABLE { return -1; }
    return source_embed_literal(p, declaration.right, depth + 1);
}
fn source_embed_file(p: Program&, node: i64, argument: i64) -> i64 {
    let literal = source_embed_literal(p, argument);
    if literal < 0 { diagnose(p, p.nodes[argument].token, "embed_file requires a constant path string"); return -1; }
    let text = p.tokens[literal]; let call = p.tokens[p.nodes[node].token];
    var path: u8[>..] = [];
    let embedded = p.text[text.text_start..text.text_start + text.text_len];
    if !source_absolute(embedded) {
        let source = p.sources[call.source]; source_directory(p.text[source.path_start..source.path_start + source.path_len], path);
    }
    path.append(embedded);
    var normalized: u8[>..] = []; source_normalize(path, normalized);
    var source_id = source_embed_find(p, normalized);
    if source_id < 0 {
        var contents: u8[>..] = [];
        if !watch_read(normalized, contents) { diagnose(p, p.nodes[node].token, "cannot open embedded file"); return -1; }
        source_id = source_embed_find(p, normalized, contents, true);
    }
    let source = p.sources[source_id]; var token = call; token.kind = T_STRLIT as u8;
    token.text_start = source.text_start as i32; token.text_len = source.text_len as i32;
    return new_node(p, N_STRING, add_token(p, token));
}
// Threads that check functions add to the text and the sources under a lock.
// Another one can have added the file since this one looked for it.
fn source_embed_find(p: Program&, path: const u8[:], contents: const u8[:] = "", add: bool = false) -> i64 {
    let shared = types_shared(p); if shared { gp_pool_lock(0); }
    var found = -1;
    for source, i in p.sources {
        if same_bytes(p.text[source.path_start..source.path_start + source.path_len], path) { found = i; break; }
    }
    if found < 0 && add {
        let path_start = p.text.len; p.text.append(path); let text_start = p.text.len; p.text.append(contents);
        found = p.sources.len;
        p.sources.push(Source { path_start: path_start, path_len: path.len, text_start: text_start, text_len: contents.len });
    }
    if shared { gp_pool_unlock(0); }
    return found;
}
fn source_shader_stage(name: const u8[:]) -> bool {
    return same_bytes(name, "vert") || same_bytes(name, "frag") || same_bytes(name, "comp");
}
fn source_embed_shader_blob(p: Program&, call_token: i64, stage: const u8[:], source_bytes: const u8[:]) -> i64 {
    var blob: u8[>..] = [];
    blob.append("GWEB"); blob.push(0); blob.append(stage); blob.push(0); blob.append(source_bytes);
    var token = p.tokens[call_token]; token.kind = T_STRLIT as u8; token.flags &= TOK_LIB;
    return new_node(p, N_STRING, add_text_token(p, token, blob));
}
fn source_embed_shader_file(p: Program&, node: i64, argument: i64) -> i64 {
    let literal = source_embed_literal(p, argument);
    if literal < 0 { diagnose(p, p.nodes[argument].token, "embed_shader requires a constant path string"); return -1; }
    let text = p.tokens[literal]; let call = p.tokens[p.nodes[node].token];
    var path: u8[>..] = [];
    let embedded = p.text[text.text_start..text.text_start + text.text_len];
    if !source_absolute(embedded) {
        let source = p.sources[call.source]; source_directory(p.text[source.path_start..source.path_start + source.path_len], path);
    }
    path.append(embedded);
    var dot = -1;
    for byte, i in path { if byte == '.' { dot = i; } else if byte == '/' || byte == '\\' { dot = -1; } }
    var stage: u8[>..] = [];
    if dot >= 0 && dot + 1 < path.len { stage.append(path[dot + 1..]); }
    if !source_shader_stage(stage) {
        diagnose(p, p.nodes[argument].token, "embed_shader file extension must be .vert, .frag, or .comp"); return -1;
    }
    var normalized: u8[>..] = []; source_normalize(path, normalized);
    var contents: u8[>..] = [];
    if !watch_read(normalized, contents) { diagnose(p, p.nodes[node].token, "cannot open embedded shader file"); return -1; }
    program_note_cache_probe(p, CACHE_PROBE_FILE, normalized, contents);
    return source_embed_shader_blob(p, p.nodes[node].token, stage, contents);
}
fn source_embed_shader(p: Program&, node: i64) -> i64 {
    let first = p.nodes[node].first;
    if first < 0 { return -1; }
    let second = p.nodes[first].next;
    if second < 0 { return source_embed_shader_file(p, node, first); }
    let stage_lit = source_embed_literal(p, first);
    var stage: u8[>..] = [];
    if stage_lit >= 0 {
        let st = p.tokens[stage_lit];
        stage.append(p.text[st.text_start..st.text_start + st.text_len]);
    }
    if stage_lit < 0 || !source_shader_stage(stage) {
        diagnose(p, p.nodes[first].token, "embed_shader stage must be \"vert\", \"frag\", or \"comp\""); return -1;
    }
    var joined: u8[>..] = [];
    var part = second;
    var index = 0;
    while part >= 0 {
        let part_lit = source_embed_literal(p, part);
        if part_lit < 0 {
            diagnose(p, p.nodes[part].token, "embed_shader source parts must be constant strings"); return -1;
        }
        if index > 0 { joined.push('\n'); }
        let pt = p.tokens[part_lit];
        joined.append(p.text[pt.text_start..pt.text_start + pt.text_len]);
        part = p.nodes[part].next;
        index += 1;
    }
    return source_embed_shader_blob(p, p.nodes[node].token, stage, joined);
}
fn source_join(directory: const u8[:], module: const u8[:], out: u8[>..]&) {
    out.append(directory);
    if out.len > 0 && out[out.len - 1] != '/' && out[out.len - 1] != '\\' { out.push('/'); }
    out.append(module); out.append(".goose");
}
// Import path tokens from..to, dots spelled as directory separators.
fn source_import_name(p: Program&, from: i64, to: i64, out: u8[>..]&) {
    for token in from..to + 1 {
        let t = p.tokens[token];
        if t.kind == T_DOT { out.push('/'); } else { out.append(p.text[t.start..t.end]); }
    }
}
// Path sources only; a git source would need retrieval.
fn source_path_spelling(text: const u8[:]) -> bool {
    if source_absolute(text) { return true; }
    if text.len == 0 || text[0] != '.' { return false; }
    if text.len == 1 { return true; }
    if text[1] == '/' || text[1] == '\\' { return true; }
    return text[1] == '.' && (text.len == 2 || text[2] == '/' || text[2] == '\\');
}
// Canonical repository names let a requirement use GitHub shorthand even
// when the root names the full URL. Only a root declaration may fetch.
fn source_repository(source: const u8[:], repo: u8[>..]&) -> i64 {
    var at = -1; var slashes = 0;
    for ch, i in source {
        if ch == '@' { at = i; }
        if ch < 32 || ch == 127 { return -1; }
    }
    if at <= 0 || at + 1 == source.len || source[at + 1] == '-' { return -1; }
    let url = source[..at];
    for ch in url { if ch == '/' { slashes++; } }
    if slashes == 0 || url[0] == '-' { return -1; }
    if !starts_with(url, "https://") && !starts_with(url, "http://") && !starts_with(url, "file:///") &&
       !starts_with(url, "ssh://") && !starts_with(url, "git://") && !starts_with(url, "git@") {
        if slashes == 1 { repo.append("https://github.com/"); }
        else { repo.append("https://"); }
    }
    repo.append(url);
    if ends_with(repo, ".git") && !starts_with(repo, "file://") { repo.resize(repo.len - 4); }
    return at;
}

fn source_fetch(repo: const u8[:], revision: const u8[:], path: u8[>..]&) -> bool {
    if !env("GOOSE_HOME", path) {
        if !env("HOME", path) && !env("USERPROFILE", path) { return false; }
        path.append("/.goose");
    }
    if path.len == 0 || !make_dir(path) { return false; }
    path.append("/pkg");
    if !make_dir(path) { return false; }
    path.push('/');
    cache_sha256_hex(str(repo, "@", revision), path);
    if is_dir(path) { return true; }
    let win = driver_is_windows();
    if win {
        for ch in str(repo, revision, path) { if ch == '"' || ch == '%' || ch == '!' { return false; } }
    }
    // Publish only a completed checkout. A cached ref remains pinned even
    // when the origin moves or the next compilation runs offline.
    let tmp = str(path, ".", time_ns());
    var cmd: u8[>..] = [];
    cmd.append("git clone -q --no-checkout -- "); driver_quote(cmd, repo, win);
    cmd.push(' '); driver_quote(cmd, tmp, win);
    if driver_exec(cmd, win) != 0 { return false; }
    for i in 0..2 {
        cmd.clear(); cmd.append("git -C "); driver_quote(cmd, tmp, win);
        cmd.append(" checkout -q --detach ");
        if i == 0 { driver_quote(cmd, revision, win); }
        else { driver_quote(cmd, str("origin/", revision), win); }
        cmd.append(" --");
        if driver_exec(cmd, win) == 0 {
            cmd.clear(); cmd.append("git -C "); driver_quote(cmd, tmp, win);
            cmd.append(" submodule update -q --init --recursive");
            if driver_exec(cmd, win) != 0 { return false; }
            return rename_file(tmp, path) || is_dir(path);
        }
    }
    return false;
}

// Reuse Goose tokenization so strings and comments in a build file
// cannot introduce a main-thread restriction.
fn source_main_thread_only(p: Program&, entry: const u8[:], token: i64) -> bool {
    if !ends_with(entry, ".goose") { return false; }
    let path = str(entry[..entry.len - 6], ".build");
    var bytes: u8[>..] = [];
    if !watch_read(path, bytes) {
        program_note_cache_probe(p, CACHE_PROBE_ABSENT_FILE, path); return false;
    }
    program_note_cache_probe(p, CACHE_PROBE_FILE, path, bytes);
    let start = p.text.len; let first = p.tokens.len; let sid = p.sources.len;
    if sid >= TOKEN_SOURCE_LIMIT { return false; }
    p.text.append(bytes);
    p.sources.push(Source { text_start: start, text_len: bytes.len });
    let before = p.diagnostics.len;
    lex_source(p, sid, false, false);
    var only = false; var found = false;
    for at in first..p.tokens.len {
        if !token_is(p, at, "main_thread_only") { continue; }
        if found || at+3 >= p.tokens.len || p.tokens[at+1].kind != T_ASSIGN ||
           (p.tokens[at+2].kind != T_TRUE && p.tokens[at+2].kind != T_FALSE) || p.tokens[at+3].kind != T_SEMI {
            diagnose(p, token, "expected one main_thread_only = true or false in the build file"); break;
        }
        only = p.tokens[at+2].kind == T_TRUE; found = true;
    }
    p.tokens.resize(first);
    if p.diagnostics.len == before { p.text.resize(start); p.sources.pop(); }
    return only;
}

// Upstream's blessed table: names a naked import loads from a remote package
// when neither a file of the importing package nor a declared package has them.
fn source_blessed(p: Program&, token: i64) -> bool {
    return token_is(p, token, "physics") || token_is(p, token, "gfx") || token_is(p, token, "audio") || token_is(p, token, "ui");
}
// `import a.b;` resolves from the importing file's package root: the root
// file's directory for the program, the library directory for its modules, a
// declared package's directory for that package's files. A file of that
// package wins; then a module of a package the root declared (`import pkg;`
// its pkg.goose, `import pkg.sub;` its sub.goose); then the standard library.
// `import .a.b;` resolves from the importing file's directory, and
// `import name from "source";` declares a package in the root file and is a
// requirement anywhere else.
fn source_import_path(p: Program&, node: i64, directory: const u8[:], root: const u8[:], stdlib: const u8[:],
                      packages: SourcePackage[>..]&, root_file: bool, current_package: i64,
                      resolved_package: i64&, out: u8[>..]&, library: bool&) -> bool {
    let n = p.nodes[node];
    var name: u8[>..] = [];
    source_import_name(p, n.integer, n.aux, name);
    if n.left >= 0 {
        let t = p.tokens[n.left];
        let source = p.text[t.text_start..t.text_start + t.text_len];
        var repo: u8[>..] = [];
        var normalized: u8[>..] = [];
        var ref_at = -1;
        if source_path_spelling(source) {
            var raw: u8[>..] = [];
            if !source_absolute(source) { raw.append(directory); }
            raw.append(source); source_normalize(raw, normalized);
        } else {
            ref_at = source_repository(source, repo);
            if ref_at < 0 { diagnose(p, n.token, "package source must be a path or a git repository with @ref"); return false; }
        }
        var index = source_package(p, packages, n.token);
        if root_file {
            if index >= 0 { diagnose(p, n.token, "the package is declared twice"); return false; }
            if ref_at >= 0 && !source_fetch(repo, source[ref_at+1..], normalized) {
                diagnose(p, n.token, "cannot fetch package with git at the declared ref"); return false;
            }
            if !watch_exists(normalized, true) { diagnose(p, n.token, "the package source is not a directory"); return false; }
            program_note_cache_probe(p, CACHE_PROBE_DIR, normalized);
            source_join(normalized, name, out);
            if !watch_exists(out) { diagnose(p, n.token, "the package has no entry file named after it"); return false; }
            for package in packages {
                if same_bytes(normalized, p.text[package.start..package.start + package.length]) {
                    diagnose(p, n.token, "two packages have the same root; each package needs a directory of its own"); return false;
                }
            }
            let only = source_main_thread_only(p, out, n.token);
            let start = p.text.len; p.text.append(normalized);
            var decl = SourcePackage { name: n.token, start: start, length: normalized.len, main_thread_only: only };
            if ref_at >= 0 {
                decl.repo = p.text.len; decl.repo_len = repo.len; p.text.append(repo);
                decl.revision = t.text_start + ref_at + 1; decl.revision_len = t.text_len - ref_at - 1;
            }
            index = packages.len; packages.push(decl);
        } else {
            if index < 0 {
                var msg: u8[>..] = [];
                msg.append("a package requirement must be declared by the root file: add import ");
                msg.append(token_text(p, n.token)); msg.append(" from \""); msg.append(source); msg.append("\";");
                diagnose(p, n.token, msg); return false;
            }
            let declared = packages[index];
            if ref_at >= 0 && declared.repo >= 0 && same_bytes(repo, p.text[declared.repo..declared.repo + declared.repo_len]) {
                let chosen = p.text[declared.revision..declared.revision + declared.revision_len];
                if !same_bytes(source[ref_at+1..], chosen) {
                    var msg: u8[>..] = [];
                    msg.append("package requirement uses a different ref: "); msg.append(source[ref_at+1..]);
                    msg.append("; using the root ref "); msg.append(chosen); warn(p, n.token, msg);
                }
            } else if ref_at >= 0 || declared.repo >= 0 || !same_bytes(normalized, p.text[declared.start..declared.start + declared.length]) {
                diagnose(p, n.token, "required package is declared from a different source"); return false;
            }
            source_join(p.text[declared.start..declared.start + declared.length], name, out);
        }
        resolved_package = index; library = false;
        return true;
    }
    if (n.flags & F_REFERENCE) != 0 {
        source_join(directory, name, out);
        if watch_exists(out) { return true; }
        diagnose(p, n.token, "cannot open relative import"); return false;
    }
    source_join(root, name, out);
    let local = watch_exists(out);
    if !local && p.record_cache_deps {
        var norm_absent: u8[>..] = []; source_normalize(out, norm_absent);
        program_note_cache_probe(p, CACHE_PROBE_ABSENT_FILE, norm_absent);
    }
    var package_index = source_package(p, packages, n.integer);
    // A package's own name, from inside it, is its own file.
    if package_index == current_package { package_index = -1; }
    if package_index >= 0 {
        if local { diagnose(p, n.token, "import is both a file of this package and a declared package's module"); return false; }
        var module: u8[>..] = [];
        if n.aux > n.integer { source_import_name(p, n.integer + 2, n.aux, module); }
        else { source_import_name(p, n.integer, n.integer, module); }
        let declared = packages[package_index]; out.clear();
        source_join(p.text[declared.start..declared.start + declared.length], module, out);
        resolved_package = package_index; library = false;
        if watch_exists(out) { return true; }
        diagnose(p, n.token, "cannot open declared package module"); return false;
    }
    if local { return true; }
    var looked: u8[>..] = []; looked.append(out); out.clear();
    if stdlib.len > 0 {
        source_join(stdlib, name, out);
        if watch_exists(out) { library = true; resolved_package = -1; return true; }
    }
    if source_blessed(p, n.integer) {
        diagnose(p, n.token, "blessed packages are not yet supported: remote package retrieval is not implemented"); return false;
    }
    var message: u8[>..] = [];
    message.append("cannot find the module ");
    for byte in name { if byte == '/' { message.push('.'); } else { message.push(byte); } }
    message.append(", looked for "); message.append(looked);
    if stdlib.len > 0 { message.append(" and "); message.append(out); }
    else { message.append("; pass --stdlib or set GOOSE_STDLIB"); }
    diagnose(p, n.token, message);
    return false;
}
let PARSE_SPMD_PENDING: i64 = 0;
let PARSE_SPMD_FALLBACK: i64 = 1;
let PARSE_SPMD_OK: i64 = 2;
let PARSE_PHASE_PARSE: i64 = 0;
let PARSE_PHASE_INSTALL: i64 = 1;
let PARSE_PHASE_ABORT: i64 = 2;
let PARSE_SPMD_MAX_FILES: i64 = 1024;
let PARSE_SPMD_IDENT_CAP: i64 = 8192;
let PARSE_SPMD_IMPORT_CAP: i64 = 128;
let PARSE_SPMD_IMPORT_BYTES: i64 = 8192;

struct ParseUniqueIdent {
    packed: u64 = 0, canonical: u64 = 0,
    rel_start: i32 = 0, rel_end: i32 = 0,
    hash: u32 = 0,
}
struct ParseImportRec {
    path_start: i32 = 0, path_len: i32 = 0, tok_offset: i32 = 0,
    absent_start: i32 = 0, absent_len: i32 = 0,
    library: bool = false,
}
fn gp_grow_parse_idents(arr: ParseUniqueIdent[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(ParseUniqueIdent {}); }
}
fn gp_grow_parse_imports(arr: ParseImportRec[>..]&, new_len: i64) {
    while arr.len < new_len { arr.push(ParseImportRec {}); }
}
struct ParseSpmdFile {
    path_start: i64 = 0, path_len: i64 = 0,
    library: bool = false,
    // Phase 1 worker outputs.
    w_text_start: i64 = 0, w_tok_off: i64 = 0, w_node_off: i64 = 0, raw_len: i64 = 0,
    status: i64 = PARSE_SPMD_PENDING, root: i64 = -1,
    tok_count: i64 = 0, node_count: i64 = 0, str_count: i64 = 0,
    ident_count: i64 = 0, import_count: i64 = 0,
    saw_inline_checkfree: bool = false, has_expansion: bool = false,
    // Midpoint Phase 2 install targets in Program arrays.
    install_ok: bool = false, source_id: i64 = -1,
    p_text_base: i64 = 0,
    p_tok_base: i64 = 0, p_node_base: i64 = 0,
}
struct ParseSpmdCtx {
    p: Program&,
    pending: SourceRequest[>..]&,
    seen: SourceRequest[>..]&,
    seen_index: SourcePathIndex&, file_index: SourcePathIndex&,
    root_dir: const u8[>..]&,
    stdlib_buf: const u8[>..]&,
    path_pool: u8[>..]&,
    files: ParseSpmdFile[>..]&,
    ident_slab: ParseUniqueIdent[>..]&,
    import_slab: ParseImportRec[>..]&,
    import_bytes: u8[>..]&,
    phase: i64&,
    round_start: i64&,
    round_end: i64&,
    last_source: i64&,
    dfs_files: i64[>..]&,
    claim_order: i32[>..]&,
}

fn source_spmd_resolve_import(file_dir: const u8[:], file_library: bool,
                              root_dir: const u8[:], stdlib: const u8[:],
                              name: const u8[:], relative: bool,
                              out: u8[>..]&, out_library: bool&,
                              absent_out: u8[>..]&) -> bool {
    out.clear();
    absent_out.clear();
    out_library = file_library;
    let directory = if relative { file_dir } else if file_library { stdlib } else { root_dir };
    source_join(directory, name, out);
    if file_exists(out) { return true; }
    if !relative && !file_library && stdlib.len > 0 {
        absent_out.append(out);
        out.clear();
        source_join(stdlib, name, out);
        if file_exists(out) { out_library = true; return true; }
    }
    return false;
}

fn source_spmd_add_file(ctx: const ParseSpmdCtx&, path: const u8[:], library: bool) -> bool {
    if ctx.files.len >= PARSE_SPMD_MAX_FILES { return false; }
    let p_start = ctx.path_pool.len;
    ctx.path_pool.append(path);
    source_path_add(ctx.file_index, p_start, path);
    ctx.files.push(ParseSpmdFile { path_start: p_start, path_len: path.len, library: library });
    return true;
}

// Each file owns a disjoint range in the shared metadata buffers.
fn source_spmd_grow_metadata(ctx: const ParseSpmdCtx&) {
    let count = ctx.files.len;
    gp_grow_parse_idents(ctx.ident_slab, count * PARSE_SPMD_IDENT_CAP);
    gp_grow_parse_imports(ctx.import_slab, count * PARSE_SPMD_IMPORT_CAP);
    gp_grow_u8(ctx.import_bytes, count * PARSE_SPMD_IMPORT_BYTES);
}

// Order files in [r0..r1) by descending byte size so the largest translation
// units start immediately at t=0 across all worker counts.
fn source_spmd_order_round(ctx: const ParseSpmdCtx&, r0: i64, r1: i64) {
    let n = r1 - r0;
    var sizes: i64[>..] = [];
    for fi in r0..r1 {
        let f = ctx.files[fi];
        let path = ctx.path_pool[f.path_start..f.path_start + f.path_len];
        sizes.push(gp_file_size(path));
        ctx.claim_order.push(fi as i32);
    }
    if n <= 1 { return; }
    for i in 1..n {
        let key_sz = sizes[i];
        let key_fi = ctx.claim_order[r0 + i];
        var j = i - 1;
        while j >= 0 && sizes[j] < key_sz {
            sizes[j + 1] = sizes[j];
            ctx.claim_order[r0 + j + 1] = ctx.claim_order[r0 + j];
            j -= 1;
        }
        sizes[j + 1] = key_sz;
        ctx.claim_order[r0 + j + 1] = key_fi;
    }
}

// The path of the plain `import a.b;` line that starts at text[at], and the start of
// the next line; or an empty path for a blank or comment line. -1 after the last one.
fn source_import_line(text: const u8[:], at: i64, name: u8[>..]&) -> i64 {
    name.clear();
    var end = at; while end < text.len && text[end] != '\n' { end++; }
    if at >= text.len { return -1; }
    var i = at; while i < end && (text[i] == ' ' || text[i] == '\t' || text[i] == '\r') { i++; }
    if i == end || i + 1 < end && text[i] == '/' && text[i + 1] == '/' { return end + 1; }
    if end - i < 8 || !same_bytes(text[i..i + 7], "import ") { return -1; }
    i += 7;
    while i < end && text[i] != ';' {
        let c = text[i];
        if c == '.' { name.push('/'); }
        else if c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' { name.push(c); }
        else { return -1; }
        i++;
    }
    return if i < end && name.len > 0 && name[0] != '/' { end + 1 } else { -1 };
}
// Adds what the files import in their first lines, which is nearly always all of
// it, so that one round can parse everything, the largest files first. This only
// decides when a file is parsed. source_spmd_midpoint asks for what is missing and
// takes the files that belong to the program.
fn source_spmd_look_ahead(ctx: const ParseSpmdCtx&) {
    var text: u8[>..] = []; var path: u8[>..] = []; var directory: u8[>..] = []; var name: u8[>..] = [];
    var resolved: u8[>..] = []; var normalized: u8[>..] = []; var absent: u8[>..] = [];
    var file = 0;
    while file < ctx.files.len {
        let f = ctx.files[file]; file++;
        path.clear(); path.append(ctx.path_pool[f.path_start..f.path_start + f.path_len]);
        text.clear(); if !read_file(path, text) { return; }
        directory.clear();
        var at = source_import_line(text[..], 0, name);
        while at >= 0 {
            if name.len > 0 {
                var library = f.library;
                if source_spmd_resolve_import(directory, f.library, ctx.root_dir, ctx.stdlib_buf, name, false, resolved, library, absent) {
                    normalized.clear(); source_normalize(resolved, normalized);
                    let seen = source_path_find(ctx.seen_index, ctx.p.text, normalized);
                    if (seen < 0 || ctx.seen[seen].source == -1) && source_path_find(ctx.file_index, ctx.path_pool, normalized) < 0 &&
                       !source_spmd_add_file(ctx, normalized, library) { return; }
                }
            }
            at = source_import_line(text[..], at, name);
        }
    }
}

fn source_spmd_midpoint(ctx: const ParseSpmdCtx&) {
    let r0 = ctx.round_start;
    let r1 = ctx.round_end;
    for fi in r0..r1 {
        if ctx.files[fi].status != PARSE_SPMD_OK {
            ctx.phase = PARSE_PHASE_ABORT;
            return;
        }
    }
    var next_round_added = false;
    for fi in r0..r1 {
        let f = ctx.files[fi];
        for k in 0..f.import_count {
            let rec = ctx.import_slab[fi * PARSE_SPMD_IMPORT_CAP + k];
            let start = fi * PARSE_SPMD_IMPORT_BYTES + rec.path_start;
            let path = ctx.import_bytes[start..start + rec.path_len];
            let seen_i = source_path_find(ctx.seen_index, ctx.p.text, path);
            if seen_i >= 0 && ctx.seen[seen_i].source != -1 { continue; }
            let prior = source_path_find(ctx.file_index, ctx.path_pool, path);
            if prior >= 0 {
                // A path reached with different library modes needs the
                // serial DFS to decide whether to defer its bodies.
                if ctx.files[prior].library != rec.library {
                    ctx.phase = PARSE_PHASE_ABORT;
                    return;
                }
                continue;
            }
            if !source_spmd_add_file(ctx, path, rec.library) {
                ctx.phase = PARSE_PHASE_ABORT;
                return;
            }
            next_round_added = true;
        }
    }
    if next_round_added {
        source_spmd_grow_metadata(ctx);
        source_spmd_order_round(ctx, r1, ctx.files.len);
        ctx.round_start = r1;
        ctx.round_end = ctx.files.len;
        ctx.phase = PARSE_PHASE_PARSE;
        return;
    }

    if ctx.p.sources.len + ctx.files.len > TOKEN_SOURCE_LIMIT {
        ctx.phase = PARSE_PHASE_ABORT;
        return;
    }
    // Complete transitive closure is parsed and verified. Run the exact serial
    // DFS schedule to assign final Source, text, token, and node ranges.
    let p: Program& = ctx.p;
    var work: SourceRequest[>..] = [];
    work.append(ctx.pending);
    var tok_cursor = p.tokens.len;
    var node_cursor = p.nodes.len;
    while work.len > 0 {
        let request = work.pop();
        if request.source >= 0 {
            if ctx.last_source >= 0 { p.sources[ctx.last_source].next_decl = request.source; }
            else { p.first_decl_source = request.source; }
            ctx.last_source = request.source;
            continue;
        }
        if ctx.seen[request.index].source != -1 { continue; }
        let req_path = p.text[request.start..request.start + request.length];
        let fi = source_path_find(ctx.file_index, ctx.path_pool, req_path);
        if fi < 0 {
            // Should never happen because closure is complete; keep defensive guard.
            ctx.phase = PARSE_PHASE_ABORT;
            return;
        }
        let source_id = p.sources.len;
        ctx.seen[request.index].source = source_id;
        let text_base = p.text.len;
        let raw_len = ctx.files[fi].raw_len;
        // Keep the path, source and decoded-string offsets in serial DFS order.
        gp_grow_u8(p.text, text_base + raw_len + ctx.files[fi].str_count);
        let tok_base = tok_cursor;
        let tok_count = ctx.files[fi].tok_count;
        tok_cursor += tok_count;
        let node_base = node_cursor;
        let node_count = ctx.files[fi].node_count;
        node_cursor += node_count;
        let module = node_base + ctx.files[fi].root;
        p.sources.push(Source {
            path_start: request.start, path_len: request.length,
            text_start: text_base, text_len: raw_len,
            token_start: tok_base, token_end: tok_base + tok_count,
            root: module, library: request.library,
        });
        if ctx.files[fi].saw_inline_checkfree { p.saw_inline_checkfree = true; }
        ctx.files[fi].install_ok = true;
        ctx.files[fi].source_id = source_id;
        ctx.files[fi].p_text_base = text_base;
        ctx.files[fi].p_tok_base = tok_base;
        ctx.files[fi].p_node_base = node_base;
        ctx.dfs_files.push(fi);

        work.push(SourceRequest { start: 0, length: 0, source: source_id });
        let imports_start = work.len;
        let f = ctx.files[fi];
        for k in 0..f.import_count {
            let rec = ctx.import_slab[fi * PARSE_SPMD_IMPORT_CAP + k];
            if p.record_cache_deps && rec.absent_len > 0 {
                let astart = fi * PARSE_SPMD_IMPORT_BYTES + rec.absent_start;
                program_note_cache_probe(p, CACHE_PROBE_ABSENT_FILE, ctx.import_bytes[astart..astart + rec.absent_len]);
            }
            let start = fi * PARSE_SPMD_IMPORT_BYTES + rec.path_start;
            let path = ctx.import_bytes[start..start + rec.path_len];
            source_request_normalized(p, work, ctx.seen, ctx.seen_index, path, tok_base + rec.tok_offset, -1, rec.library);
        }
        var left = imports_start; var right = work.len - 1;
        while left < right {
            let swap = work[left]; work[left] = work[right]; work[right] = swap;
            left += 1; right -= 1;
        }
    }

    // Extend the final arrays without initializing their worker-owned ranges.
    gp_grow_tokens(p.tokens, tok_cursor);
    gp_grow_nodes(p.nodes, node_cursor);
    ctx.phase = PARSE_PHASE_INSTALL;
}

fn source_spmd_merge_idents(ctx: const ParseSpmdCtx&) {
    let p = ctx.p;
    for fi in ctx.dfs_files {
        let f = ctx.files[fi];
        let ident_start = fi * PARSE_SPMD_IDENT_CAP;
        for u in ident_start..ident_start + f.ident_count {
            let entry = ctx.ident_slab[u];
            let start = f.p_text_base + entry.rel_start;
            let length = (entry.rel_end - entry.rel_start) as i64;
            let meta = if length > 0 && length <= 8 && entry.packed != 0 { intern_ident_short(p, start, length, entry.packed, entry.hash) }
                       else { intern_ident_long(p, start, length, entry.hash) };
            ctx.ident_slab[u].canonical = meta;
        }
    }
}

fn gp_parse_spmd_dispatch(jobs: i64, ctx: const ParseSpmdCtx&, out: i64[:]) -> bool {
    gp_parse_spmd_range(ctx, out, 0, 1);
    return true;
}

fn gp_parse_spmd_range(ctx: const ParseSpmdCtx&, out: i64[:], worker_id: i64, worker_count: i64) {
    let _keep_out = out.len;
    var w_text: u8[>..] = []; var w_messages: u8[>..] = []; var w_sources: Source[>..] = [];
    var w_tokens: Token[>..] = []; var w_nodes: Node[>..] = []; var w_diagnostics: Diagnostic[>..] = []; var w_warnings: Diagnostic[>..] = [];
    var w_types: Type[>..] = []; var w_symbols: Symbol[>..] = [];
    var w_type_properties: i8[>..] = []; var w_builtin_symbols: i64[>..] = [];
    var w_type_buckets: TypeBucket[>..] = []; var w_type_links: TypeLink[>..] = [];
    var w_type_scan_marks: i64[>..] = []; var w_type_holds: i64[>..] = []; var w_enum_fixed_cache: i8[>..] = [];
    var w_inline_sites: InlineSite[>..] = []; var w_function_order: i64[>..] = []; var w_instantiation_stack: InstantiationSite[>..] = [];
    var w_region_profile: i64[>..] = []; var w_idents = IdentPool {};
    var w_extra_slots: i32[>..] = []; var w_extra_direct: i32[>..] = []; var w_extras: NodeExtra[>..] = [];
    var w_token_columns: TokenColumn[>..] = [];
    var w_cache_probes: CacheProbe[>..] = []; var w_cache_probe_text: u8[>..] = [];
    var w_coro = CoroData {};
    var diag_index = DiagnosticIndex {};
    var local = Program {
        diag_index: diag_index,
        text: w_text, messages: w_messages, sources: w_sources, tokens: w_tokens, nodes: w_nodes,
        node_extra_slots: w_extra_slots, node_extra_direct: w_extra_direct, node_extras: w_extras, token_columns: w_token_columns,
        diagnostics: w_diagnostics, warnings: w_warnings, types: w_types, symbols: w_symbols,
        type_properties: w_type_properties, builtin_symbols: w_builtin_symbols,
        type_buckets: w_type_buckets, type_links: w_type_links,
        type_scan_marks: w_type_scan_marks, type_holds: w_type_holds, enum_fixed_cache: w_enum_fixed_cache,
        inline_sites: w_inline_sites, function_order: w_function_order, instantiation_stack: w_instantiation_stack,
        dump_ir: ctx.p.dump_ir, region_profile: w_region_profile, idents: w_idents,
        cache_probes: w_cache_probes, cache_probe_text: w_cache_probe_text, coro: w_coro,
    };
    var imp_name: u8[>..] = [];
    var file_dir: u8[>..] = [];
    var resolved: u8[>..] = [];
    var normalized: u8[>..] = [];
    var absent_raw: u8[>..] = [];
    var absent_norm: u8[>..] = [];

    // A worker keeps its own parsed arrays across discovery rounds. Claim
    // files dynamically but install each one from the worker that parsed it.
    // The midpoint still assigns final ranges in serial DFS order.
    var owned: i64[>..] = [];
    loop {
        let r0 = ctx.round_start;
        let r1 = ctx.round_end;
        var serial = r0;
        loop {
            var file = serial;
            if worker_count > 1 {
                let slot = gp_spmd_claim(r1 - r0);
                if slot < 0 { break; }
                file = ctx.claim_order[r0 + slot];
            } else {
                if serial >= r1 { break; }
                file = ctx.claim_order[serial];
                serial++;
            }
            owned.push(file);
            let f = ctx.files[file];
            let w_text_start = w_text.len;
            let path = ctx.path_pool[f.path_start..f.path_start + f.path_len];
            if !read_file(path, w_text) {
                ctx.files[file].status = PARSE_SPMD_FALLBACK;
                continue;
            }
            let raw_len = w_text.len - w_text_start;
            let w_src = w_sources.len;
            if w_src >= TOKEN_SOURCE_LIMIT {
                ctx.files[file].status = PARSE_SPMD_FALLBACK;
                continue;
            }
            w_sources.push(Source { text_start: w_text_start, text_len: raw_len, library: f.library });
            let w_tok_off = w_tokens.len;
            let w_node_off = w_nodes.len;
            local.saw_inline_checkfree = false;
            w_idents.entries.clear();
            for si in 0..w_idents.slots.len { w_idents.slots[si] = IdentHashSlot {}; }
            local.ident_count = 0;
            lex_source(local, w_src, f.library, true);
            var ok = w_diagnostics.len == 0;
            var root: i64 = -1; var has_expansion = false;
            if ok {
                root, has_expansion = parse_source(local, w_src, false);
                // Expansion bindings are installed after rebasing. If parsing
                // acquires other extra fields, keep those files on the serial path.
                ok = w_diagnostics.len == 0 && w_extras.len == 0 && local.coro.decls.len == 0;
            }
            if !ok {
                w_diagnostics.clear();
                coro_reset(local.coro);
                ctx.files[file].status = PARSE_SPMD_FALLBACK;
                continue;
            }
            let w_str_off = w_text_start + raw_len;
            let str_count = w_text.len - w_str_off;
            let tok_count = w_tokens.len - w_tok_off;
            let node_count = w_nodes.len - w_node_off;

            // Collect normalized imports in source order for the midpoint.
            file_dir.clear();
            var imp_count: i64 = 0;
            var ib_used: i64 = 0;
            var decl = w_nodes[root].first;
            while decl >= 0 {
                let dn = w_nodes[decl];
                if dn.kind == N_IMPORT {
                    if dn.left >= 0 || imp_count >= PARSE_SPMD_IMPORT_CAP { ok = false; break; }
                    imp_name.clear();
                    source_import_name(local, dn.integer, dn.aux, imp_name);
                    let relative = (dn.flags & F_REFERENCE) != 0;
                    if relative && file_dir.len == 0 { source_directory(path, file_dir); }
                    var library = f.library;
                    if !source_spmd_resolve_import(file_dir, f.library, ctx.root_dir, ctx.stdlib_buf,
                                                   imp_name, relative, resolved, library, absent_raw) {
                        ok = false; break;
                    }
                    normalized.clear();
                    source_normalize(resolved, normalized);
                    if ib_used + normalized.len > PARSE_SPMD_IMPORT_BYTES { ok = false; break; }
                    let start = file * PARSE_SPMD_IMPORT_BYTES + ib_used;
                    let dst: u8[:] = ctx.import_bytes[start..start + normalized.len];
                    dst.move_from(normalized[..]);
                    let p_off = ib_used;
                    ib_used += normalized.len;
                    var a_off: i64 = 0; var a_len: i64 = 0;
                    if ctx.p.record_cache_deps && absent_raw.len > 0 {
                        absent_norm.clear();
                        source_normalize(absent_raw, absent_norm);
                        if ib_used + absent_norm.len > PARSE_SPMD_IMPORT_BYTES { ok = false; break; }
                        let astart = file * PARSE_SPMD_IMPORT_BYTES + ib_used;
                        let adst: u8[:] = ctx.import_bytes[astart..astart + absent_norm.len];
                        adst.move_from(absent_norm[..]);
                        a_off = ib_used; a_len = absent_norm.len;
                        ib_used += absent_norm.len;
                    }
                    ctx.import_slab[file * PARSE_SPMD_IMPORT_CAP + imp_count] = ParseImportRec {
                        path_start: p_off as i32, path_len: normalized.len as i32,
                        tok_offset: (dn.token - w_tok_off) as i32,
                        absent_start: a_off as i32, absent_len: a_len as i32,
                        library: library,
                    };
                    imp_count += 1;
                }
                decl = dn.next;
            }
            if !ok {
                ctx.files[file].status = PARSE_SPMD_FALLBACK;
                continue;
            }

            // Copy this file's already-deduplicated identifiers into its slab slice.
            let u_count = w_idents.entries.len;
            if u_count > PARSE_SPMD_IDENT_CAP {
                ctx.files[file].status = PARSE_SPMD_FALLBACK;
                continue;
            }
            let ident_start = file * PARSE_SPMD_IDENT_CAP;
            let idents: ParseUniqueIdent[:] = ctx.ident_slab[ident_start..ident_start + u_count];
            for u in 0..u_count {
                let ent: const IdentEntry& = w_idents.entries[u];
                let rs = (ent.start - w_text_start) as i32;
                idents[u] = ParseUniqueIdent {
                    packed: ent.packed,
                    rel_start: rs,
                    rel_end: rs + ent.length,
                    hash: ent.hash,
                };
            }
            ctx.files[file].raw_len = raw_len;
            ctx.files[file].w_text_start = w_text_start;
            ctx.files[file].w_tok_off = w_tok_off;
            ctx.files[file].w_node_off = w_node_off;
            ctx.files[file].root = root - w_node_off;
            ctx.files[file].tok_count = tok_count;
            ctx.files[file].node_count = node_count;
            ctx.files[file].str_count = str_count;
            ctx.files[file].ident_count = u_count;
            ctx.files[file].import_count = imp_count;
            ctx.files[file].saw_inline_checkfree = local.saw_inline_checkfree;
            ctx.files[file].has_expansion = has_expansion;
            ctx.files[file].status = PARSE_SPMD_OK;
        }

        gp_barrier();
        if worker_id == 0 { source_spmd_midpoint(ctx); }
        gp_barrier();

        if ctx.phase == PARSE_PHASE_INSTALL {
            for fi in owned {
                let f = ctx.files[fi];
                if !f.install_ok { continue; }
                let count = f.raw_len + f.str_count;
                let dst: u8[:] = ctx.p.text[f.p_text_base..f.p_text_base + count];
                dst.move_from(w_text[f.w_text_start..f.w_text_start + count]);
            }
            // Spellings in the final text are needed for collision checks.
            gp_barrier();
            if worker_id == 0 { source_spmd_merge_idents(ctx); }
            for fi in owned {
                let f = ctx.files[fi];
                if !f.install_ok { continue; }
                source_spmd_install_nodes(ctx.p, f, w_nodes);
            }
            // Token installation uses the canonical IDs produced by the merge.
            gp_barrier();
            for fi in owned {
                let f = ctx.files[fi];
                if !f.install_ok { continue; }
                source_spmd_install_tokens(ctx, f, fi * PARSE_SPMD_IDENT_CAP, w_tokens);
            }
            // A negative grow length records dead native worker storage.
            if worker_id != 0 {
                gp_grow_tokens(w_tokens, -1);
                gp_grow_nodes(w_nodes, -1);
            }
            break;
        }
        if ctx.phase == PARSE_PHASE_ABORT { break; }
    }
}

fn source_spmd_install_nodes(p: Program&, f: const ParseSpmdFile&, nodes: const Node[:]) {
    let delta_tok = f.p_tok_base - f.w_tok_off;
    let delta_node = f.p_node_base - f.w_node_off;
    let dst_nodes: Node[:] = p.nodes[f.p_node_base..f.p_node_base + f.node_count];
    let src_nodes = nodes[f.w_node_off..f.w_node_off + f.node_count];
    for node, ni in src_nodes {
        dst_nodes[ni] = parse_rebase_node(node, delta_tok, delta_node);
    }
}

fn source_spmd_install_tokens(ctx: const ParseSpmdCtx&, f: const ParseSpmdFile&, ident_start: i64, tokens: const Token[:]) {
    let delta_text = f.p_text_base - f.w_text_start;
    let sid = f.source_id;
    let dst_toks: Token[:] = ctx.p.tokens[f.p_tok_base..f.p_tok_base + f.tok_count];
    let src_toks = tokens[f.w_tok_off..f.w_tok_off + f.tok_count];
    let idents: const ParseUniqueIdent[:] = ctx.ident_slab[ident_start..ident_start + f.ident_count];
    for tok, ti in src_toks {
        var dt = tok;
        dt.source = sid as u16;
        dt.start = (dt.start + delta_text) as i32;
        dt.end = (dt.end + delta_text) as i32;
        if dt.kind == T_IDENT {
            let meta = idents[dt.text_start - 1].canonical;
            dt.text_start = (meta & 0xffffffff) as i32;
            dt.flags = ((meta >> 32) as u8) | (dt.flags & TOK_LIB);
        } else if dt.text_start != 0 {
            dt.text_start = (dt.text_start + delta_text) as i32;
        } else if dt.kind == T_LAZY_BODY {
            dt.integer = dt.integer + delta_text;
        }
        dst_toks[ti] = dt;
    }
}

fn source_parse_wave_spmd(p: Program&, pending: SourceRequest[>..]&, seen: SourceRequest[>..]&, seen_index: SourcePathIndex&,
                          root: const u8[:], stdlib: const u8[:], last_source: i64&) -> bool {
    var path_pool: u8[>..] = [];
    var files: ParseSpmdFile[>..] = [];
    var ident_slab: ParseUniqueIdent[>..] = [];
    var import_slab: ParseImportRec[>..] = [];
    var import_bytes: u8[>..] = [];
    var dfs_files: i64[>..] = [];
    var claim_order: i32[>..] = [];
    var phase: i64 = PARSE_PHASE_PARSE;
    var round_start: i64 = 0;
    var round_end: i64 = 0;
    var participants: i64 = p.jobs;
    if participants > 8 { participants = 8; }
    if !gp_native_available() { participants = 1; }
    var root_dir: u8[>..] = []; source_directory(root, root_dir);
    var stdlib_buf: u8[>..] = []; stdlib_buf.append(stdlib);
    var file_index = SourcePathIndex {};
    let ctx = ParseSpmdCtx {
        seen_index: seen_index, file_index: file_index,
        p: p, pending: pending, seen: seen, root_dir: root_dir, stdlib_buf: stdlib_buf,
        path_pool: path_pool, files: files,
        ident_slab: ident_slab, import_slab: import_slab, import_bytes: import_bytes,
        phase: phase, round_start: round_start, round_end: round_end, last_source: last_source,
        dfs_files: dfs_files, claim_order: claim_order,
    };
    var at = pending.len;
    while at > 0 {
        at--;
        let req = pending[at];
        if req.source >= 0 || seen[req.index].source != -1 { continue; }
        let path = p.text[req.start..req.start + req.length];
        if source_path_find(ctx.file_index, ctx.path_pool, path) >= 0 { continue; }
        if !source_spmd_add_file(ctx, path, req.library) { return false; }
    }
    if files.len < 2 { return false; }
    if participants > 1 { source_spmd_look_ahead(ctx); }
    source_spmd_grow_metadata(ctx);
    source_spmd_order_round(ctx, 0, files.len);
    round_end = files.len;
    var worker_slots: i64[>..] = [];
    worker_slots.resize(participants, 0);
    gp_parse_spmd_dispatch(participants, ctx, worker_slots[..]);
    if phase != PARSE_PHASE_INSTALL { return false; }
    pending.clear();
    // The workers leave expansion binding to this serial pass over final IDs.
    for fi in dfs_files {
        if files[fi].has_expansion { bind_expansion_names(p, p.sources[files[fi].source_id].root); }
    }
    // Strip any non-root fn main() declarations after parallel install.
    for fi in dfs_files {
        let sid = files[fi].source_id;
        if sid <= 0 { continue; }
        let module = p.sources[sid].root;
        var decl = p.nodes[module].first;
        var prev = -1;
        while decl >= 0 {
            let next = p.nodes[decl].next;
            let n = p.nodes[decl];
            if n.kind == N_FUNCTION && token_is(p, n.token, "main") {
                if prev < 0 { p.nodes[module].first = next; }
                else { p.nodes[prev].next = next; }
                if p.nodes[module].last == decl { p.nodes[module].last = prev as i32; }
                decl = next;
                continue;
            }
            prev = decl;
            decl = next;
        }
    }
    return true;
}

fn load_sources(p: Program&, root: const u8[:], stdlib: const u8[:], tokens_only: bool = false) {
    var pending: SourceRequest[>..] = [];
    var seen: SourceRequest[>..] = [];
    var seen_index = SourcePathIndex {};
    var packages: SourcePackage[>..] = [];
    let root_only = !tokens_only && source_main_thread_only(p, root, -1);
    var parallel = p.jobs > 1 && !tokens_only && !watch_active && !root_only;
    source_request(p, pending, seen, seen_index, root, -1);
    p.first_decl_source = -1; var last_source = -1;
    while pending.len > 0 {
        let request = pending.pop();
        if request.source >= 0 {
            if last_source >= 0 { p.sources[last_source].next_decl = request.source; }
            else { p.first_decl_source = request.source; }
            last_source = request.source; continue;
        }
        if seen[request.index].source != -1 { continue; }
        var path: u8[>..] = [];
        path.append(p.text[request.start..request.start + request.length]);
        var contents: u8[>..] = [];
        if !watch_read(path, contents) {
            seen[request.index].source = -2;
            diagnose(p, request.token, "cannot open source file"); continue;
        }
        let source_id = p.sources.len;
        if source_id >= TOKEN_SOURCE_LIMIT {
            diagnose(p, request.token, "source file limit exceeded");
            return;
        }
        seen[request.index].source = source_id;
        let start = p.text.len;
        p.text.append(contents);
        p.sources.push(Source { path_start: request.start, path_len: request.length,
                               text_start: start, text_len: contents.len, library: request.library,
                               fetched: request.package >= 0 && packages[request.package].repo >= 0,
                               main_thread_only: if request.package >= 0 { packages[request.package].main_thread_only } else { root_only && !request.library } });
        if watch_active { watch_set_last_probe_sid(source_id); }
        var module: i64 = -1; var has_expansion = false;
        if watch_active && !tokens_only { module, has_expansion = watch_parse(p, source_id); }
        else {
            lex_source(p, source_id, request.library && !tokens_only);
            if tokens_only { continue; }
            module, has_expansion = parse_source(p, source_id);
        }
        pending.push(SourceRequest { start: 0, length: 0, source: source_id });
        let imports_start = pending.len;
        var directory: u8[>..] = [];
        source_directory(path, directory);
        var package_root: u8[>..] = [];
        if request.package >= 0 {
            let package = packages[request.package]; package_root.append(p.text[package.start..package.start + package.length]);
        } else if request.library { package_root.append(stdlib); }
        else { source_directory(root, package_root); }
        var declaration = p.nodes[module].first;
        var previous = -1;
        while declaration >= 0 {
            let next = p.nodes[declaration].next;
            let n = p.nodes[declaration];
            if source_id > 0 && n.kind == N_FUNCTION && token_is(p, n.token, "main") {
                if previous < 0 { p.nodes[module].first = next; }
                else { p.nodes[previous].next = next; }
                if p.nodes[module].last == declaration { p.nodes[module].last = previous as i32; }
                declaration = next; continue;
            }
            if p.nodes[declaration].kind == N_IMPORT {
                var imported: u8[>..] = [];
                var package = request.package; var library = request.library;
                if source_import_path(p, declaration, directory, package_root, stdlib, packages, source_id == 0,
                                      request.package, package, imported, library) {
                    source_request(p, pending, seen, seen_index, imported, p.nodes[declaration].token, package, library);
                }
            }
            previous = declaration;
            declaration = next;
        }
        // The LIFO work list visits imports in written order, then appends
        // this source's postvisit marker to the declaration schedule.
        var left = imports_start; var right = pending.len - 1;
        while left < right {
            let swap = pending[left]; pending[left] = pending[right]; pending[right] = swap;
            left += 1; right -= 1;
        }
        if parallel && packages.len == 0 && p.diagnostics.len == 0 && pending.len - imports_start >= 2 {
            if !source_parse_wave_spmd(p, pending, seen, seen_index, root, stdlib, last_source) { parallel = false; }
        }
    }
}
