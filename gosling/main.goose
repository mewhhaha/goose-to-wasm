// gosling: an experimental Goose compiler that turns one function at a time
// from text into Wasm. See README.md.
//   gosling source.goose --stdlib DIR -o out.wasm [--library] [--max-pages N [--grow]] [--stack-reserve BYTES] [--names] [--stats]
import c;
import messages;
import life;
import share;
import coroutine;
import os;
import std;

var library: u8[>..] = []; var found_source: i64 = -1;
// The order in which files give their globals values: imports come first.
recursive fn rank_source(s: i64) {
    if ranks[s] >= 0 { return; } ranks[s] = 1 << 30; for k in 0..imports.len { if imports[k].from == s && imports[k].to >= 0 { rank_source(imports[k].to); } } ranks[s] = ranked; ranked++;
}
// The order in which their functions of the host are listed: files before what they import.
recursive fn visit_source(s: i64) {
    if visits[s].order >= 0 { return; } visits[s].order = visited; visited++; for k in 0..imports.len { if imports[k].from == s && imports[k].to >= 0 { visit_source(imports[k].to); } }
}
fn add_source(given: const u8[:], is_library: bool, root: const u8[:], package: i64 = -1) -> bool {
    var path: u8[>..] = []; path.append(given); normal_path(path);
    for s, i in sources { if same(strings[s.path_start..s.path_end], path) { found_source = i; return true; } } found_source = sources.len;
    let start = text.len; let there = read_file(path, text); looked(path, there, text[start..]); if !there { text.resize(start); return false; }
    let at = strings.len; strings.append(path); let end = strings.len; strings.append(root);
    sources.push(Source { path_start: at, path_end: end, start: start, end: text.len, library: is_library, root_start: end, root_end: strings.len, package: package }); text.append("\0\0\0\0\0\0\0\0"); return true;
}
// A program for which starting helpers takes longer than they save.
fn reads_little(source: const u8[:]) -> bool { var own: u8[>..] = []; return read_file(source, own) && own.len < 8192 && find(own[..], "import") < 0; }
fn folder_of(path: const u8[:]) -> const u8[:] { var end = path.len; while end > 0 && path[end - 1] != '/' { end--; } return path[..end]; }
// On Windows a path may come with the other slash.
fn with_slashes(path: const u8[:]) -> u8[>..] {
    var to: u8[>..] = []; to.append(path); var name: u8[>..] = [];
    if env("OS", name) && same(name, "Windows_NT") { for i in 0..to.len { if to[i] == '\\' { to[i] = '/'; } } } return to;
}
fn is_whole(path: const u8[:]) -> bool { return path.len > 0 && (path[0] == '/' || path[0] == '\\' || path.len > 2 && path[1] == ':'); }
// A source is a folder, or a git repository and what to take of it. This gives
// where that starts, and writes the repository's address.
fn repository_of(source: const u8[:], out: u8[>..]&) -> i64 {
    var at = -1; for c, i in source { if c == '@' { at = i; } if c < 32 || c == 127 { return -1; } }
    if at <= 0 || at + 1 == source.len || source[at + 1] == '-' || source[0] == '-' { return -1; } let url = source[..at]; var slashes = 0; for c in url { if c == '/' { slashes++; } } if slashes == 0 { return -1; }
    if find(url, "://") < 0 && !starts_with(url, "git@") { out.append(if slashes == 1 { "https://github.com/" } else { "https://" }); }
    out.append(url); if ends_with(out, ".git") && !starts_with(out, "file://") { out.resize(out.len - 4); } return at + 1;
}
extern fn run_command(command: const u8&) -> i32 = "system";
fn run_git(words: const u8[:][:]) -> bool {
    var line: u8[>..] = "git"; for w in words { for c in w { if find("\"$`%!", [c]) >= 0 { return false; } } line.append(" \""); line.append(w); line.push('"'); } line.push(0); return run_command(line[0]) == 0;
}
// A commit is taken once and then stays as it is, also where the name for it
// moves on. Its folder has the address as its name, or what of it fits: git
// puts files with long names into it, and Windows wants short paths.
fn fetch(url: const u8[:], version: const u8[:], path: u8[>..]&) -> bool {
    if find(url, "\\") >= 0 || find(version, "\\") >= 0 { return false; } path.clear();
    if !env("GOOSE_HOME", path) { if !env("HOME", path) && !env("USERPROFILE", path) { return false; } path.append("/.goose"); } if path.len == 0 || !make_dir(path) { return false; } path.append("/pkg"); if !make_dir(path) { return false; } path.push('/');
    let start = path.len; for c in str(url, "@", version) { if c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '.' || c == '-' { path.push(c); } else { format(path, "=", c as i64); } }
    if path.len > start + 80 { var sum: u64 = 0xcbf29ce484222325; for c in path[start..] { sum = (sum ^ c) * 0x100000001b3; } path.resize(start + 60); format(path, "-", sum); } if is_dir(path) { return true; }
    let new = str(path[..start], ".", time_ns()); if !run_git(["clone", "-q", "--no-checkout", "--", url, new]) { return false; }
    if !run_git(["-C", new, "checkout", "-q", "--detach", version, "--"]) && !run_git(["-C", new, "checkout", "-q", "--detach", str("origin/", version), "--"]) { return false; }
    return run_git(["-C", new, "submodule", "update", "-q", "--init", "--recursive"]) && (rename_file(new, path) || is_dir(path));
}
// Only the main file says where packages are. Others say what they need.
fn find_package(i: Import) -> i64 {
    let from = sources[i.from]; let name = strings[i.start..i.start + i.len]; let source = strings[i.folder..i.folder + i.folder_len]; var place: u8[>..] = []; var url: u8[>..] = []; var version: const u8[:] = "";
    if is_whole(source) || source.len > 0 && source[0] == '.' { if !is_whole(source) { place.append(folder_of(strings[from.path_start..from.path_end])); } place.append(source); if source[source.len - 1] != '/' { place.push('/'); } normal_path(place); }
    else { let at = repository_of(source, url); if at < 0 { error_at(i.at, "a package comes from a path or from a git repository with @ and a version"); return -1; } version = source[at..]; }
    if find(name, "/") >= 0 { error_at(i.at, "a package has a name without dots"); return -1; }
    let id = intern(name); var known = -1; for p, k in packages { if p.name == id { known = k; } }
    if i.from > 0 {
        if known < 0 { error_at(i.at, str("the main file has to declare this package: `import ", name, " from \"", source, "\";`")); return -1; }
        let p = packages[known]; let has = strings[p.url..p.url + p.url_len]; if !same(has, url) || url.len == 0 && !same(place, strings[p.folder..p.folder + p.folder_len]) { error_at(i.at, "the main file takes this package from a different source"); return -1; }
        let taken = strings[p.version..p.version + p.version_len]; if !same(taken, version) { let at = strings.len; format(strings, "this package requires a different ref: ", version, ", the main file takes ", taken); first_warnings.push(Warned { i.at as i32, WARN_TEXT, at as i32, (strings.len - at) as i32 }); }
        return known;
    }
    if known >= 0 { error_at(i.at, "the package is declared twice"); return -1; }
    if url.len > 0 { if !fetch(url, version, place) { error_at(i.at, "git can't get this version of the package"); return -1; } place.push('/'); }
    if !is_dir(place[..place.len - 1]) { error_at(i.at, str("the package's folder does not exist: ", place)); return -1; }
    for p in packages { if same(place, strings[p.folder..p.folder + p.folder_len]) { error_at(i.at, "two packages have the same folder"); return -1; } }
    var p = Package { name: id, folder: strings.len, folder_len: place.len, url: 0, url_len: url.len, version: 0, version_len: version.len }; strings.append(place); p.url = strings.len; strings.append(url); p.version = strings.len; strings.append(version);
    var settings: u8[>..] = []; if read_file(str(place, name, ".build"), settings) { p.main_thread = says_main_thread(settings); }
    packages.push(p); return packages.len - 1;
}
// The settings for building a package can say that its functions from outside
// are only for the main thread.
fn says_main_thread(settings: const u8[:]) -> bool {
    var s: u8[>..] = []; var i = 0;
    while i < settings.len {
        if settings[i] == '/' && i + 1 < settings.len && settings[i + 1] == '/' { while i < settings.len && settings[i] != '\n' { i++; } }
        else if settings[i] == '/' && i + 1 < settings.len && settings[i + 1] == '*' { i += 2; while i + 1 < settings.len && (settings[i] != '*' || settings[i + 1] != '/') { i++; } i += 2; }
        else if settings[i] == '"' { i++; while i < settings.len && settings[i] != '"' { if settings[i] == '\\' { i++; } i++; } i++; } else { if settings[i] > 32 { s.push(settings[i]); } i++; }
    }
    return find(s[..], "main_thread_only=true;") >= 0;
}
fn find_import(i: Import) {
    let from = sources[i.from]; let name = strings[i.start..i.start + i.len]; let root = strings[from.root_start..from.root_end]; var path: u8[>..] = [];
    if i.how == 2 {
        let k = find_package(i); if k < 0 { return; } let folder = strings[packages[k].folder..packages[k].folder + packages[k].folder_len];
        path.append(folder); path.append(name); path.append(".goose"); if !add_source(path, false, folder, k) { error_at(i.at, str("the package has no file with its name: ", path)); } return;
    }
    path.append(if i.how == 1 { folder_of(strings[from.path_start..from.path_end]) } else { root }); path.append(name); path.append(".goose"); let here = add_source(path, from.library, root, from.package);
    if i.how == 0 && !from.library {
        var first = 0; while first < name.len && name[first] != '/' { first++; } let id = intern(name[..first]);
        for p, k in packages { if p.name == id && k != from.package {
            if here { error_at(i.at, "this is both a file here and part of a package"); return; }
            let folder = strings[p.folder..p.folder + p.folder_len]; path.clear(); path.append(folder); path.append(if first < name.len { name[first + 1..] } else { name }); path.append(".goose");
            if !add_source(path, false, folder, k) { error_at(i.at, str("the package has no such file: ", path)); } return;
        } }
    }
    if here { return; }
    if i.how == 0 { path.clear(); path.append(library); path.push('/'); let folder = path.len; path.append(name); path.append(".goose"); if add_source(path, true, path[..folder]) { return; } }
    error_at(i.at, str("cannot find the module ", name, ", looked for ", path));
}
fn is_late(x: i32) -> bool { return (fns[instances[x].f].flags & FN_LATE) != 0; }
fn make_all() {
    loop { let x = next_function(); if x < 0 { return; } if is_late(x) { continue; } lower_ready(x); own_operations += ops.len; if errors == 0 && !at_rest { make_function(x); } if dumping.len > 0 && same(dumping, name_text(fns[instances[x].f].name)) { dump(); } }
}
var own_operations: i64 = 0; var prelude_source: i64 = 0; var dumping: const u8[:] = "";
fn make_function(x: i32) { if to_c { c_function(x); } else { emit_function(x); } }
// Makes `jobs` processes of this one, each with a part of the trace for itself.
// Returns which one this is, from 0 on.
fn divide() -> i64 {
    var me = 0; if jobs > 1 && (text.len < 200000 || coroutines) { jobs = 1; } all.busy = jobs; if jobs > 1 { all.types_ready = types.len as i32; }
    for i in 1..jobs { if me == 0 { let h = wt_fork(); if h < 0 { exit(AGAIN_ALONE); } if h > 0 { helpers.push(h); } else { me = i; helpers.clear(); trace_len = max((i * (TRACE_ROOM / jobs)) as i32 + 1, all.trace_ends[i]); args_len = trace_len; } } }
    trace_end = (me + 1) * (TRACE_ROOM / jobs); together = jobs > 1; if me == 1 { all.far_edge[8191] = 1; } return me;
}
fn unite(me: i64) {
    if me > 0 { all.trace_ends[me] = max(trace_len, args_len); exit(0); } while helpers.len > 0 { see_helpers(-1); } if jobs > 1 && all.far_edge[8191] != 1 { exit(AGAIN_ALONE); } together = false; all.types_ready = 0x7fffffff;
}
fn processors() -> i64 { var s: u8[>..] = []; if !read_file("/sys/devices/system/cpu/online", s) { return 1; } var n = 0; for c in s { n = if c >= '0' && c <= '9' { n * 10 + (c - '0') as i64 } else if c == '\n' { n } else { 0 }; } return min(n + 1, 8); }
// What C can't give or take (§7.11), or nothing.
recursive fn bars_value(t: i32) -> const u8[:] {
    let c = types[t].class; if c == C_REF || c == C_SLICE { return "nested references and slices do not cross"; } if c == C_GROW || types[t].owner { return "only fixed-size values cross by value"; }
    if c == C_FIXED || c == C_LIMITED { return bars_value(types[t].a); } if c == C_STRUCT { for i in types[t].fields..types[t].fields + types[t].field_count { let why = bars_value(fields[i].type_id); if why.len > 0 && types[fields[i].type_id].class != C_REF { return why; } } } return "";
}
fn bars_parameter(t: i32) -> const u8[:] {
    if t < 0 { return "a function does not cross"; } let c = types[t].class; if c != C_REF && c != C_SLICE { return bars_value(t); } if types[t].optional && c == C_REF { return "only plain references cross"; } let to = types[t].a;
    return if c == C_REF && types[to].class == C_GROW { "builders and reusable pools cannot cross an export" } else { bars_value(to) };
}
fn check_crossing(f: i64) -> bool {
    let start = str("export fn ", own_text(fns[f].name), ": "); let at = function_place(f); let before = errors; if fns[f].generics >= 0 || (fns[f].flags & FN_GENERIC) != 0 { error_at(at, str(start, "cannot be generic")); return false; }
    if fns[f].results < 0 && (fns[f].flags & FN_VALUE) != 0 { error_at(at, str(start, "a returned value needs an explicit result type")); return false; }
    let x = instance_for(f, 0, -1); var p = fns[f].params; var i: i64 = 0; while p >= 0 { let why = if nodes[p].b >= 0 { "cannot have a default" } else { bars_parameter(type_lists[instances[x].params + 1 + i]) }; if why.len > 0 { error_at(at, str(start, "parameter ", name_text(nodes[p].name), ": ", why)); return false; } p = nodes[p].next; i++; }
    let r = instances[x].results; if r >= 0 && type_lists[r] > 1 { error_at(at, str(start, "returns at most one value")); } else if r >= 0 && type_lists[r] == 1 {
        let t = type_lists[r + 1]; let why: const u8[:] = if types[t].class == C_SLICE { if types[t].a == TY_U8 && types[t].fixed { "" } else { "only a read-only byte slice may be returned to C" } } else { bars_value(t) }; if why.len > 0 { error_at(at, str(start, why)); }
    } return errors == before;
}
// Functions that the host can call take and return plain numbers.
fn give_export(f: i64) {
    if fns[f].body < 0 && fns[f].body_len == 0 || to_c && !check_crossing(f) || fns[f].generics >= 0 { return; } let x = instance_for(f, 0, -1);
    if !to_c { for i in 0..fns[f].param_count { let t = type_lists[instances[x].params + 1 + i]; if t <= TY_VOID || t > TY_F64 { return; } }
    let r = instances[x].results; if r >= 0 { for i in 0..type_lists[r] { if type_lists[r + 1 + i] > TY_F64 { return; } } } }
    let whole = name_text(fns[f].name); var at = whole.len; while at > 0 && whole[at - 1] != ':' { at--; }
    request(x); let name = if fns[f].symbol >= 0 { fns[f].symbol } else { intern(whole[at..]) as i32 };
    for e in exported { if e.name == name { error_at(function_place(f), str("two exports are called ", name_text(name))); return; } } exported.push(Exported { name, x });
}
// What only the host may call has to come from outside.
fn check_own_symbols() {
    for f in fns.len { if (fns[f].flags & FN_EXTERN) != 0 { for e in exported { if e.name == fns[f].symbol {
        let own = own_text(fns[instances[e.instance].f].name); error_at(function_place(f), str("extern fn ", own_text(fns[f].name), " is the C symbol of export fn ", own, ": call ", own, " directly; only a C host may call an export (§7.11)"));
    } } } }
}
// Functions that nothing uses are compiled too, for their errors, but behind the
// rest, and only as far as needed for that.
var at_rest: bool = false;
var only_checks: bool = false;
fn is_checked(f: i64) -> bool { return (fns[f].flags & (FN_EXTERN | FN_CORO | FN_RESUME | FN_LIBRARY | FN_LATE | FN_GENERIC | FN_BLOCKS)) == 0 && fns[f].generics < 0 && !is_open(fns[f].params) && fns[f].name >= W_MAIN && (fns[f].body >= 0 || fns[f].body_len > 0); }
fn show_warnings(is_library: bool) {
    var list: Warned[>..] = []; list.append(first_warnings); list.append(all.warned); if list.len == 0 { return; } quiet = false; sort(list[..]) { a, b => a.at < b.at || a.at == b.at && a.kind < b.kind }; var last = Warned { -1, 0 };
    for w in list {
        if w.at == last.at && w.kind == last.kind || w.kind == WARN_SENT { continue; } last = w; if w.kind == WARN_QUEUE { var sent = is_library; for o in list { if o.kind == WARN_SENT && o.a == number_type(w.a) { sent = true; } } if sent { continue; } } var s: u8[>..] = []; let kind = w.kind; var place: i64 = w.at;
        if kind == WARN_TEXT { s.append(strings[w.a as i64..w.a + w.b]); }
        else if kind == WARN_SYMBOL { let name = text[w.at as i64..word_end(w.at)]; format(s, "deprecated extern symbol placement: write = ", name, " after the signature"); }
        else if kind == WARN_OLD { var at = name_near(w.at); while text[word_end(at)] == ':' && text[word_end(at) + 1] == ':' && is_word(text[word_end(at) + 2]) { at = word_end(at) + 2; } place = at; format(s, text[at..word_end(at)], " is deprecated"); if w.b > 0 { format(s, ": ", strings[w.a as i64..w.a + w.b]); } }
        else if kind == WARN_SAME || kind == WARN_WIDER {
            let t = w.b & 0xffffff; s.append(if w.b != t { "redundant `as! " } else { "redundant `as " }); type_text(t, s); s.append("`: "); if w.a >= 0 { s.append(text[w.a as i64..word_end(w.a)]); } else { s.append("the operand"); }
            s.append(if kind == WARN_SAME { " is already " } else { " converts implicitly to " }); type_text(t, s);
        } else if kind == WARN_ALWAYS {
            let bits = bits_of_type(w.a) - is_signed(w.a) as i64; format(s, "comparison is always ", w.b == 1, ": "); type_text(w.a, s); s.append(" values are "); if w.a == TY_U64 { s.append("0 or more"); } else if w.a == TY_I64 { s.append("-9223372036854775808 to 9223372036854775807"); } else { format(s, if is_signed(w.a) { -(1 << bits) } else { 0 }, " to ", (1 << bits) - 1); }
        } else if kind == WARN_LINK { s.append("redundant &: the field binds by reference without it (§4.1)"); }
        else { s.append("no qput sends "); type_text(w.a, s); s.append(", so this queue receives nothing"); }
        say("warning", "1;33", place, s);
    }
    if shown > 0 { messages_end(); }
}
fn compile_rest(declared: i64) {
    let near = all.near; let queues = all.queues; let imported = host_imports.len; at_rest = true; let first = made.len; dead = false;
    for g in globals.len { if globals[g].generics < 0 && globals[g].kind >= G_STRUCT && globals[g].kind <= G_ALIAS && !source_library(globals[g].at) && !(globals[g].kind == G_ALIAS && nodes[globals[g].type_node].kind == N_TFN) { loop { global_type(g, -1); if !settle_frames() { break; } } } } for f in declared { if is_checked(f) { var x = instance_for(f, 0, -1); while settle_frames() { x = instance_for(f, 0, -1); } request(x); } }
    if all.next_job < queue.len { let me = divide(); make_all(); if errors > 0 { stop_here(); } unite(me); } for i in first..made.len { order.push(i as i32); } host_imports.resize(imported); all.near = near; all.queues = queues;
}
fn path_of(s: i64) -> const u8[:] { return strings[sources[s].path_start..sources[s].path_end]; }
// Every file with its text, for tools that want to know what a module is made of.
fn write_sources(path: const u8[:]) -> bool {
    var o: u8[>..] = []; for s, i in sources { if i != prelude_source { o.append(if o.len == 0 { "[{\"path\":" } else { ",{\"path\":" }); json(o, path_of(i)); o.append(",\"text\":"); json(o, text[s.start..s.end]); o.push('}'); } }
    for e in embedded { o.append(",{\"path\":"); json(o, strings[e.end..e.path_end]); o.append(",\"text\":"); json(o, strings[e.start..e.end]); o.push('}'); }
    o.append(",{\"kind\":\"build\",\"path\":\"\",\"exists\":false,\"complete\":false}]\n"); return write_file(path, o);
}
fn write_numbers(path: const u8[:], begun: i64, declared: i64, compiled: i64, checking: i64) -> bool {
    var o: u8[>..] = []; let end = clock_ns();
    format(o, "{\"implementation\":\"gosling\",\"backend\":\"direct\",\"functions\":", made.len, ",\"module_bytes\":", out.len, ",\"source_files\":", sources.len - 1, ",\"nodes\":", nodes.len, ",\"types\":", types.len,
        ",\"parse_ns\":", declared - begun, ",\"typecheck_ns\":", compiled - declared, ",\"lifetime_ns\":", checking, ",\"optimize_ns\":0,\"backend_ns\":", end - compiled - checking, ",\"function_info\":[],\"function_names\":[");
    for m, i in made {
        let f = fns[instances[m.instance].f]; if i > 0 { o.push(','); }
        o.append("{\"id\":"); format(o, i, ",\"name\":"); json(o, name_text(f.name)); o.append(",\"source\":"); json(o, if f.body_at > 0 { path_of(source_of(f.body_at)) } else { "" }); format(o, ",\"line\":", f.line, "}");
    }
    o.append("],\"cache_complete\":false,\"life_cache_hit\":false,\"life_isl_hits\":0,\"life_isl_total\":0}\n"); return write_file(path, o);
}
fn number(s: const u8[:]) -> i64 { var n = 0; for c in s { n = n * 10 + (c - '0') as i64; } return n; }
fn main() {
    let begun = clock_ns(); var header_path: const u8[:] = ""; var runtime_path: const u8[:] = ""; var numbers: const u8[:] = ""; var manifest: const u8[:] = ""; let given = args(); var source: const u8[:] = ""; var target: const u8[:] = "out.wasm"; var final: const u8[:] = ""; var program: const u8[:] = ""; var stats = false; var is_library = false; var i = 1; jobs = 0;
    while i < given.len {
        if given[i] == "-o" { i++; target = given[i]; } else if given[i] == "--final" { i++; final = given[i]; } else if given[i] == "--program" { i++; program = given[i]; } else if given[i] == "--stdlib" { i++; library.append(given[i]); } else if given[i] == "--dump" { i++; dumping = given[i]; } else if given[i] == "--stats" { stats = true; } else if given[i] == "--library" { is_library = true; } else if given[i] == "--check" { only_checks = true; } else if given[i] == "--inputs" { i++; inputs_path = given[i]; } else if given[i] == "--names" { with_names = true; } else if given[i] == "--c" { to_c = true; } else if given[i] == "--host" { for_host = true; } else if given[i] == "--own-runtime" { own_runtime = true; } else if given[i] == "--emit-runtime" { i++; runtime_path = given[i]; } else if given[i] == "--header" { i++; header_path = given[i]; }
        else if given[i] == "--grow" { growing = true; } else if given[i] == "--stops" { with_stops = true; } else if given[i] == "--lets-move" { lets_move = true; } else if given[i] == "--json" { as_json = true; } else if given[i] == "--color" { in_color = true; } else if given[i] == "--quiet" { quiet = true; to_goosew = true; } else if given[i] == "--wasm-stats" { i++; numbers = given[i]; } else if given[i] == "--wasm-deps" { i++; manifest = given[i]; } else if given[i] == "--debug" { debugging = true; } else if given[i] == "--memory32" { small = true; } else if given[i] == "--jobs" { i++; jobs = number(given[i]); }
        else if given[i] == "--max-pages" {
            i++; limit_memory(number(given[i]));
        } else if given[i] == "--stack-reserve" {
            i++; STACK_STRIDE = number(given[i]); stride_given = true;
        } else { source = given[i]; }
        i++;
    }
    if source.len == 0 { if runtime_path.len == 0 { write_stderr("gosling needs a source\n"); exit(2); } only_runtime(); if !write_file(runtime_path, out) { write_stderr("cannot write the runtime\n"); exit(2); } return; }
    see_output(final, "output"); see_output(if final.len > 0 { "" } else { target }, "output"); see_output(runtime_path, "runtime output"); see_output(header_path, "header"); see_output(if final.len > 0 { target } else { "" }, if to_c { "temporary C output" } else { "temporary Wasm output" }); see_output(program, "temporary executable"); see_output(numbers, "statistics"); see_output(manifest, "dependency manifest");
    // A share for an array is a whole number of pages.
    if stride_given { STACK_STRIDE = if to_c { max(STACK_STRIDE & -4096, 4096) } else { STACK_STRIDE + 65535 & -65536 }; }
    // One process watches another, which does the work with its helpers. If that
    // fails, this one does it alone.
    if with_stops { jobs = 1; if max_pages == 0 { max_pages = 1024; } }
    if small { growing = false; limit_memory(if max_pages > 0 { min(max_pages, 65536) } else { 65536 }); }
    if jobs == 0 { jobs = processors(); }
    if jobs > 1 && reads_little(source) { jobs = 1; }
    if jobs > 1 {
        let worker = wt_fork(); if worker > 0 { let code = wt_fork_wait(worker); if code == 0 || code == 2 || code == LETS_MOVE { exit(code as i32); } if code == TOLD { exit(1); } }
        if worker == 0 { failure = TOLD; if wt_memory_share(all, 1, TABLES_SIZE) != 1 { exit(AGAIN_ALONE); } } else { jobs = 1; }
    }
    lexer_start(); types_start();
    let path = with_slashes(source);
    if !add_source(path, false, folder_of(path)) { write_stderr("cannot read the source\n"); exit(2); }
    let at_prelude = text.len; text.append(embed_file("prelude.goose"));
    prelude_source = sources.len; sources.push(Source { path_start: strings.len, path_end: strings.len + 7, start: at_prelude, end: text.len, library: true }); strings.append("prelude"); text.append("\0\0\0\0\0\0\0\0");
    var next = 0; var next_import = 0;
    while next < sources.len || next_import < imports.len {
        if next < sources.len { visits.push(Visit { fns.len }); parse_file(next); next++; if next == 1 { for i in 0..imports.len { if imports[i].how == 2 { found_source = -1; find_import(imports[i]); imports[i].to = found_source; } } } } else if imports[next_import].from == 0 && imports[next_import].how == 2 { next_import++; } else { let one = imports[next_import]; found_source = -1; find_import(one); imports[next_import].to = found_source; next_import++; }
    }
    if errors > 0 { stop_here(); } for s in sources.len { if s != prelude_source { keep_input(path_of(s)); } }
    // One process then reads every function, so it knows all files.
    if manifest.len > 0 && find(text[..], "embed_") >= 0 { jobs = 1; }
    visit_source(0); ranks.resize(sources.len, -1); for s in ranks.len { rank_source(s); } undeclared_types(); for f in fns { bodies.push(Body { f.body, f.first_event, f.last_event }); } if lets_move { find_moving_lets(); } for f in fns.len { here = fns[f].space; memory_params(f); if fns[f].loose_param >= 0 { for n in far_names { if is_named(f, n) { far_everywhere = true; } } } } here = -1; let declared = clock_ns();
    R_SAME = intern("rt::same_items") as i32; R_INTEGER = intern("rt::integer") as i32; R_UNSIGNED = intern("rt::unsigned") as i32; R_QUOTED = intern("rt::quoted") as i32; R_IMAGE = intern("rt::image_start") as i32; bits_name = intern("float_text::bits_of") as i32;
    // Function 0 runs first: it gives globals their values and calls main.
    let written = fns.len; fns.push(Fn { name: intern(" start") as i32, space: -1, flags: 0, line: 0 });
    intern(" block"); intern(" print"); intern(" globals"); instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list([]), results: -1, next: -1, symbol: 0 }); made.push(Made { instance: 0 });
    prelude_space = fns[names[intern("rt::wrapped")].fns].space; var main_instance: i32 = -1; wrapped = instance_for(names[intern("rt::wrapped")].fns, 0, -1);
    if coroutines { for g in globals.len { if globals[g].coro >= 0 && globals[g].generics < 0 { loop { global_type(g, -1); if !settle_frames() { break; } } } } if errors > 0 { stop_here(); } }
    if !((is_library || for_host || only_checks) && names[W_MAIN].fns < 0) { let first = names[W_MAIN].fns; if first < 0 { error_at(sources[0].start, "the program has no `main`"); stop_here(); } if fns[first].generics >= 0 || fns[first].param_count > 0 { error_at(function_place(first), "main must be nongeneric and take no parameters"); stop_here(); } main_instance = instance_for(first, 0, -1); request(main_instance); }
    for f in fns.len { if (fns[f].flags & FN_EXPORT) != 0 { give_export(f); } } if exported.len > 0 { check_own_symbols(); }
    let me = divide(); make_all(); if errors > 0 { stop_here(); } lock(); all.operations += own_operations; unlock(); unite(me); let compiled = clock_ns();
    lower_start(main_instance);
    // Globals can bring functions, and those more globals.
    while start_again || all.next_job < queue.len || own_next < own_queue.len {
        all.busy = 1; make_all(); for g in started { if globals[g].kind <= G_CONST { globals[g].root = false; } } lower_start(main_instance);
    }
    if errors > 0 { stop_here(); }
    make_function(0);
    if all.queues {
        fns.push(Fn { name: intern(" worker") as i32, space: -1, flags: FN_LATE, line: 0, param_count: 3 }); let list: i32[3] = [TY_I32, if small { TY_I32 } else { TY_I64 }, TY_I32];
        instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list(list), results: -1, next: -1 }); worker_entry = instances.len as i32 - 1; request(worker_entry);
        find_order(); sort(workers[..]) { a, b => place_of_worker(a) < place_of_worker(b) };
        var at = 0; while at < made.len { let x = made[at].instance; if is_late(x) { lower_late(x); make_function(x); } at++; }
        if errors > 0 { stop_here(); }
    }
    check_start(); let made_all = clock_ns(); arrange_all(); let in_program = order.len; compile_rest(written); if asks.len > 0 || errors > 0 { answer_asks(); if errors > 0 { stop_here(); } }
    let rest_made = clock_ns(); order_checks(); let ordered = clock_ns(); let again = divide(); check_all(); if errors > 0 { stop_here(); } unite(again); if far_names.len > 0 && errors == 0 { var given: i32[>..] = []; for e in exported { given.push(e.instance); } check_leaves(given[..]); if errors > 0 { stop_here(); } } order.resize(in_program); let checked = clock_ns();
    show_warnings(is_library); write_inputs(); if only_checks { return; } fit_statics(); if max_pages > 0 { fit_stacks(); } if all.near && !stride_given && max_pages <= 262144 { STACK_STRIDE = min(STACK_STRIDE, NEAR_STRIDE); WIDE_STRIDE = min(WIDE_STRIDE, NEAR_STRIDE); }
    if to_c { link_c(); } else { link(); } let linked = clock_ns();
    if runtime_path.len > 0 { let made = out.len; only_runtime(); if !write_file(runtime_path, out[made..]) { write_stderr("cannot write the runtime\n"); exit(2); } out.resize(made); }
    if header_path.len > 0 && !write_file(header_path, header) { write_stderr("cannot write the header\n"); exit(2); } if !write_file(target, out) { write_stderr("cannot write the module\n"); exit(2); }
    if numbers.len > 0 && !write_numbers(numbers, begun, declared, compiled, checked - rest_made) || manifest.len > 0 && !write_sources(manifest) { write_stderr("cannot write the numbers\n"); exit(2); }
    if stats {
        print("declarations ", (declared - begun) / 1000, " us, functions ", (compiled - declared) / 1000, " us by ", jobs, ", start and link ", (linked - compiled) / 1000, " us, file ", (clock_ns() - linked) / 1000, " us");
        print(text.len, " bytes read, ", nodes.len, " nodes, ", made.len, " functions, ", all.operations, " operations, ", out.len, " bytes written, room for ", STACK_STRIDE / 1048576, " MiB in each array that grows (", shares[0], " global, ", shares[1], " in the deepest calls, ", shares[2], " for functions that call themselves)");
        print("functions that nothing uses ", (rest_made - made_all) / 1000, " us, lifetimes ", (ordered - rest_made) / 1000, " + ", (checked - ordered) / 1000, " us, ", trace_len, " facts");
    }
    // Giving the arrays back one by one would take longer than a small program.
    exit(0);
}
