// gosling: an experimental Goose compiler that turns one function at a time
// from text into Wasm. See README.md.
//   gosling source.goose --stdlib DIR -o out.wasm [--library] [--max-pages N [--grow]] [--stack-reserve BYTES] [--names] [--stats]
import c;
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
fn add_source(given: const u8[:], is_library: bool, root: const u8[:]) -> bool {
    var path: u8[>..] = []; path.append(given); normal_path(path);
    for s, i in sources { if same(strings[s.path_start..s.path_end], path) { found_source = i; return true; } } found_source = sources.len;
    let start = text.len; if !read_file(path, text) { text.resize(start); return false; }
    let at = strings.len; strings.append(path); let end = strings.len; strings.append(root);
    sources.push(Source { path_start: at, path_end: end, start: start, end: text.len, library: is_library, root_start: end, root_end: strings.len }); text.append("\0\0\0\0\0\0\0\0"); return true;
}
// A program for which starting helpers takes longer than they save.
fn reads_little(source: const u8[:]) -> bool { var own: u8[>..] = []; return read_file(source, own) && own.len < 8192 && find(own[..], "import") < 0; }
struct Package { name: i64, folder: i64, folder_len: i64 }
var packages: Package[>..] = [];
fn folder_of(path: const u8[:]) -> const u8[:] { var end = path.len; while end > 0 && path[end - 1] != '/' { end--; } return path[..end]; }
fn find_import(i: Import) {
    let from = sources[i.from]; let name = strings[i.start..i.start + i.len]; let root = strings[from.root_start..from.root_end]; let folder = folder_of(strings[from.path_start..from.path_end]);
    var path: u8[>..] = []; var package: u8[>..] = [];
    if i.how == 2 {
        package.append(folder); package.append(strings[i.folder..i.folder + i.folder_len]); package.push('/'); normal_path(package);
        packages.push(Package { name: intern(name), folder: strings.len, folder_len: package.len }); strings.append(package);
        path.append(package); path.append(name); path.append(".goose"); if add_source(path, from.library, package) { return; }
    } else {
        path.append(if i.how == 1 { folder } else { root }); path.append(name); path.append(".goose"); if add_source(path, from.library, root) { return; }
        var first = 0; while first < name.len && name[first] != '/' { first++; } let id = intern(name[..first]);
        for p in packages { if p.name == id {
            package.clear(); package.append(strings[p.folder..p.folder + p.folder_len]); path.clear(); path.append(package); path.append(if first < name.len { name[first + 1..] } else { name }); path.append(".goose");
            if add_source(path, from.library, package) { return; }
        } }
        package.clear(); package.append(library); package.push('/'); path.clear(); path.append(package); path.append(name); path.append(".goose"); if add_source(path, true, package) { return; }
    }
    var s: u8[>..] = []; s.append("cannot find the module "); s.append(name); s.append(", looked for "); s.append(path); error_at(i.at, s);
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
// Functions that the host can call take and return plain numbers.
fn give_export(f: i64) {
    if fns[f].generics >= 0 || fns[f].body < 0 && fns[f].body_len == 0 { return; } let x = instance_for(f, 0, -1);
    if !to_c { for i in 0..fns[f].param_count { let t = type_lists[instances[x].params + 1 + i]; if t <= TY_VOID || t > TY_F64 { return; } }
    let r = instances[x].results; if r >= 0 { for i in 0..type_lists[r] { if type_lists[r + 1 + i] > TY_F64 { return; } } } }
    let whole = name_text(fns[f].name); var at = whole.len; while at > 0 && whole[at - 1] != ':' { at--; }
    request(x); exported.push(Exported { if fns[f].symbol >= 0 { fns[f].symbol } else { intern(whole[at..]) as i32 }, x });
}
// Functions that nothing uses are compiled too, for their errors, but behind the
// rest, and only as far as needed for that.
var at_rest: bool = false;
var only_checks: bool = false;
fn is_checked(f: i64) -> bool { return (fns[f].flags & (FN_EXTERN | FN_CORO | FN_RESUME | FN_LIBRARY | FN_LATE | FN_GENERIC | FN_BLOCKS)) == 0 && fns[f].generics < 0 && !is_open(fns[f].params) && fns[f].name >= W_MAIN && (fns[f].body >= 0 || fns[f].body_len > 0); }
fn show_warnings(is_library: bool) {
    var list: Warned[>..] = []; list.append(first_warnings); list.append(all.warned); if list.len == 0 { return; } quiet = false; sort(list[..]) { a, b => a.at < b.at || a.at == b.at && a.kind < b.kind }; var last = Warned { -1, 0 };
    for w in list {
        if w.at == last.at && w.kind == last.kind || w.kind == WARN_SENT { continue; } last = w; if w.kind == WARN_QUEUE { var sent = is_library; for o in list { if o.kind == WARN_SENT && o.a == number_type(w.a) { sent = true; } } if sent { continue; } } var s: u8[>..] = []; let kind = w.kind;
        if kind == WARN_SYMBOL { let name = text[w.at as i64..word_end(w.at)]; format(s, "deprecated extern symbol placement: write = ", name, " after the signature"); }
        else if kind == WARN_OLD { format(s, text[name_near(w.at)..word_end(name_near(w.at))], " is deprecated"); if w.b > 0 { format(s, ": ", strings[w.a as i64..w.a + w.b]); } }
        else if kind == WARN_SAME || kind == WARN_WIDER {
            let t = w.b & 0xffffff; s.append(if w.b != t { "redundant `as! " } else { "redundant `as " }); type_text(t, s); s.append("`: "); if w.a >= 0 { s.append(text[w.a as i64..word_end(w.a)]); } else { s.append("the operand"); }
            s.append(if kind == WARN_SAME { " is already " } else { " converts implicitly to " }); type_text(t, s);
        } else if kind == WARN_ALWAYS {
            let bits = bits_of_type(w.a) - is_signed(w.a) as i64; format(s, "comparison is always ", w.b == 1, ": "); type_text(w.a, s); s.append(" values are "); if w.a == TY_U64 { s.append("0 or more"); } else if w.a == TY_I64 { s.append("-9223372036854775808 to 9223372036854775807"); } else { format(s, if is_signed(w.a) { -(1 << bits) } else { 0 }, " to ", (1 << bits) - 1); }
        } else if kind == WARN_LINK { s.append("redundant &: the field binds by reference without it (§4.1)"); }
        else { s.append("no qput sends "); type_text(w.a, s); s.append(", so this queue receives nothing"); }
        say("warning", "1;33", w.at, s);
    }
    if shown > 0 { messages_end(); }
}
fn compile_rest(declared: i64) {
    let near = all.near; let queues = all.queues; let imported = host_imports.len; at_rest = true; let first = made.len;
    for g in globals.len { if globals[g].generics < 0 && globals[g].kind >= G_STRUCT && globals[g].kind <= G_ALIAS && !source_library(globals[g].at) { loop { global_type(g, -1); if !settle_frames() { break; } } } } for f in declared { if is_checked(f) { var x = instance_for(f, 0, -1); while settle_frames() { x = instance_for(f, 0, -1); } request(x); } }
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
        if given[i] == "-o" { i++; target = given[i]; } else if given[i] == "--final" { i++; final = given[i]; } else if given[i] == "--program" { i++; program = given[i]; } else if given[i] == "--stdlib" { i++; library.append(given[i]); } else if given[i] == "--dump" { i++; dumping = given[i]; } else if given[i] == "--stats" { stats = true; } else if given[i] == "--library" { is_library = true; } else if given[i] == "--check" { only_checks = true; } else if given[i] == "--names" { with_names = true; } else if given[i] == "--c" { to_c = true; } else if given[i] == "--host" { for_host = true; } else if given[i] == "--own-runtime" { own_runtime = true; } else if given[i] == "--emit-runtime" { i++; runtime_path = given[i]; } else if given[i] == "--header" { i++; header_path = given[i]; }
        else if given[i] == "--grow" { growing = true; } else if given[i] == "--json" { as_json = true; } else if given[i] == "--color" { in_color = true; } else if given[i] == "--quiet" { quiet = true; to_goosew = true; } else if given[i] == "--wasm-stats" { i++; numbers = given[i]; } else if given[i] == "--wasm-deps" { i++; manifest = given[i]; } else if given[i] == "--debug" { debugging = true; } else if given[i] == "--memory32" { small = true; } else if given[i] == "--jobs" { i++; jobs = number(given[i]); }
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
    if small { growing = false; limit_memory(if max_pages > 0 { min(max_pages, 65536) } else { 65536 }); }
    if jobs == 0 { jobs = processors(); }
    if jobs > 1 && reads_little(source) { jobs = 1; }
    if jobs > 1 {
        let worker = wt_fork(); if worker > 0 { let code = wt_fork_wait(worker); if code == 0 || code == 2 { exit(code as i32); } if code == TOLD { exit(1); } }
        if worker == 0 { failure = TOLD; if wt_memory_share(all, 1, TABLES_SIZE) != 1 { exit(AGAIN_ALONE); } } else { jobs = 1; }
    }
    lexer_start(); types_start();
    if !add_source(source, false, folder_of(source)) { write_stderr("cannot read the source\n"); exit(2); }
    let at_prelude = text.len; text.append(embed_file("prelude.goose"));
    prelude_source = sources.len; sources.push(Source { path_start: strings.len, path_end: strings.len + 7, start: at_prelude, end: text.len, library: true }); strings.append("prelude"); text.append("\0\0\0\0\0\0\0\0");
    var next = 0; var next_import = 0;
    while next < sources.len || next_import < imports.len {
        if next < sources.len { visits.push(Visit { fns.len }); parse_file(next); next++; } else { let one = imports[next_import]; found_source = -1; find_import(one); imports[next_import].to = found_source; next_import++; }
    }
    if errors > 0 { stop_here(); } for s in sources.len { if s != prelude_source { keep_input(path_of(s)); } }
    // One process then reads every function, so it knows all files.
    if manifest.len > 0 && find(text[..], "embed_") >= 0 { jobs = 1; }
    visit_source(0); ranks.resize(sources.len, -1); for s in ranks.len { rank_source(s); } undeclared_types(); for f in fns { bodies.push(Body { f.body, f.first_event, f.last_event }); } for f in fns.len { here = fns[f].space; memory_params(f); if fns[f].loose_param >= 0 { for n in far_names { if is_named(f, n) { far_everywhere = true; } } } } here = -1; let declared = clock_ns();
    R_SAME = intern("rt::same_items") as i32; R_INTEGER = intern("rt::integer") as i32; R_UNSIGNED = intern("rt::unsigned") as i32; R_QUOTED = intern("rt::quoted") as i32; R_IMAGE = intern("rt::image_start") as i32; bits_name = intern("float_text::bits_of") as i32;
    // Function 0 runs first: it gives globals their values and calls main.
    let written = fns.len; fns.push(Fn { name: intern(" start") as i32, space: -1, flags: 0, line: 0 });
    intern(" block"); intern(" print"); intern(" globals"); instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list([]), results: -1, next: -1, symbol: 0 }); made.push(Made { instance: 0 });
    prelude_space = fns[names[intern("rt::wrapped")].fns].space; var main_instance: i32 = -1; wrapped = instance_for(names[intern("rt::wrapped")].fns, 0, -1);
    if coroutines { for g in globals.len { if globals[g].coro >= 0 && globals[g].generics < 0 { loop { global_type(g, -1); if !settle_frames() { break; } } } } if errors > 0 { stop_here(); } }
    if !((is_library || for_host) && names[W_MAIN].fns < 0) { let first = names[W_MAIN].fns; if first < 0 { error_at(sources[0].start, "the program has no `main`"); stop_here(); } main_instance = instance_for(first, 0, -1); request(main_instance); }
    for f in fns.len { if (fns[f].flags & FN_EXPORT) != 0 { give_export(f); } }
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
    check_start(); let made_all = clock_ns(); arrange_all(); let in_program = order.len; compile_rest(written); if all.varies && all.varied_bytes > 0 { error_at(all.varied_bytes - 1, "varints and enums like `E..` can't be bytes here, and this program has some"); } if asks.len > 0 || errors > 0 { answer_asks(); if errors > 0 { stop_here(); } }
    let rest_made = clock_ns(); order_checks(); let ordered = clock_ns(); let again = divide(); check_all(); if errors > 0 { stop_here(); } unite(again); if far_names.len > 0 && errors == 0 { var given: i32[>..] = []; for e in exported { given.push(e.instance); } check_leaves(given[..]); if errors > 0 { stop_here(); } } order.resize(in_program); let checked = clock_ns();
    show_warnings(is_library); if only_checks { return; } if max_pages > 0 { fit_stacks(); } if all.near && !stride_given && max_pages <= 262144 { STACK_STRIDE = min(STACK_STRIDE, NEAR_STRIDE); WIDE_STRIDE = min(WIDE_STRIDE, NEAR_STRIDE); }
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
