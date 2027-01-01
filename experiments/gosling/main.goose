// gosling: an experimental Goose compiler that turns one function at a time
// from text into Wasm. See README.md.
//   gosling source.goose --stdlib DIR -o out.wasm [--library] [--max-pages N [--grow]] [--stack-reserve BYTES] [--names] [--stats]
import link;
import life;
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
    var s: u8[>..] = []; s.append("cannot find the module "); s.append(name); s.append(", looked for "); s.append(path); error_at(i.at, i.line, s);
}
// Leaves a place for a function that is made at the end.
fn is_late(x: i32) -> bool {
    if (fns[instances[x].f].flags & FN_LATE) == 0 { return false; }
    made.push(Made { start: 0, end: 0, first_hole: 0, last_hole: 0, type_index: 0, locals: 0, locals_end: 0 }); return true;
}
// Functions that the host can call take and return plain numbers.
fn give_export(f: i64) {
    if fns[f].generics >= 0 || fns[f].body < 0 && fns[f].body_len == 0 { return; } let x = instance_for(f, 0, -1);
    for i in 0..fns[f].param_count { let t = type_lists[instances[x].params + 1 + i]; if t <= TY_VOID || t > TY_F64 { return; } }
    let r = instances[x].results; if r >= 0 { for i in 0..type_lists[r] { if type_lists[r + 1 + i] > TY_F64 { return; } } }
    let whole = name_text(fns[f].name); var at = whole.len; while at > 0 && whole[at - 1] != ':' { at--; }
    request(x); exported.push(Exported { if fns[f].symbol >= 0 { fns[f].symbol } else { intern(whole[at..]) as i32 }, x });
}
fn number(s: const u8[:]) -> i64 { var n = 0; for c in s { n = n * 10 + (c - '0') as i64; } return n; }
fn main() {
    let begun = clock_ns(); let given = args(); var source: const u8[:] = ""; var target: const u8[:] = "out.wasm"; var stats = false; var is_library = false; var dumping: const u8[:] = ""; var i = 1;
    while i < given.len {
        if given[i] == "-o" { i++; target = given[i]; } else if given[i] == "--stdlib" { i++; library.append(given[i]); } else if given[i] == "--dump" { i++; dumping = given[i]; } else if given[i] == "--stats" { stats = true; } else if given[i] == "--library" { is_library = true; } else if given[i] == "--names" { with_names = true; }
        else if given[i] == "--grow" { growing = true; }
        else if given[i] == "--max-pages" {
            i++; limit_memory(number(given[i]));
        } else if given[i] == "--stack-reserve" {
            i++; STACK_STRIDE = number(given[i]) + 65535 & -65536;
        } else { source = given[i]; }
        i++;
    }
    lexer_start(); types_start();
    if !add_source(source, false, folder_of(source)) { write_stderr("cannot read the source\n"); exit(2); }
    let at_prelude = text.len; text.append(embed_file("prelude.goose"));
    sources.push(Source { path_start: strings.len, path_end: strings.len + 7, start: at_prelude, end: text.len, library: true }); strings.append("prelude"); text.append("\0\0\0\0\0\0\0\0");
    var next = 0; var next_import = 0;
    while next < sources.len || next_import < imports.len {
        if next < sources.len { visits.push(Visit { fns.len }); parse_file(next); next++; } else { let one = imports[next_import]; found_source = -1; find_import(one); imports[next_import].to = found_source; next_import++; }
    }
    visit_source(0); ranks.resize(sources.len, -1); for s in ranks.len { rank_source(s); } undeclared_types(); let declared = clock_ns();
    R_SAME = intern("rt::same_items") as i32; R_INTEGER = intern("rt::integer") as i32; R_UNSIGNED = intern("rt::unsigned") as i32; R_QUOTED = intern("rt::quoted") as i32; R_IMAGE = intern("rt::image_start") as i32; bits_name = intern("float_text::bits_of") as i32;
    // Function 0 runs first: it gives globals their values and calls main.
    fns.push(Fn { name: intern(" start") as i32, space: -1, flags: 0, line: 0 });
    instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list([]), results: -1, next: -1, symbol: 0 }); queue.push(0);
    var main_instance: i32 = -1; wrapped = instance_for(names[intern("rt::wrapped")].fns, 0, -1);
    if !is_library { let first = names[W_MAIN].fns; if first < 0 { write_stderr("no main\n"); exit(1); } main_instance = instance_for(first, 0, -1); request(main_instance); }
    for f in fns.len { if (fns[f].flags & FN_EXPORT) != 0 { give_export(f); } }
    var at = 1; var op_count = 0; let void_type = signature_of("", 0);
    made.push(Made { start: 0, end: 0, first_hole: 0, last_hole: 0, type_index: 0, locals: 0, locals_end: 0 });
    var emitting = 0;
    while at < queue.len {
        let x = queue[at]; if is_late(x) { at++; continue; } lower_ready(x); op_count += ops.len;
        let t = if stats { clock_ns() } else { 0 }; if errors == 0 { emit_function(signature_of_instance(x)); } if stats { emitting += clock_ns() - t; } if dumping.len > 0 && same(dumping, name_text(fns[instances[x].f].name)) { dump(); }
        at++;
    }
    let compiled = clock_ns();
    lower_start(main_instance);
    // Globals can bring functions, and those more globals.
    while at < queue.len {
        while at < queue.len { let x = queue[at]; if is_late(x) { at++; continue; } lower_ready(x); op_count += ops.len; if errors == 0 { emit_function(signature_of_instance(x)); } at++; }
        for g in started { if globals[g].kind <= G_CONST { globals[g].root = false; } }
        lower_start(main_instance);
    }
    if errors > 0 { exit(1); }
    emit_function(void_type); made[0] = made[made.len - 1]; made.resize(made.len - 1);
    if queues {
        fns.push(Fn { name: intern(" worker") as i32, space: -1, flags: FN_LATE, line: 0, param_count: 3 }); let list: i32[3] = [TY_I32, TY_I64, TY_I32];
        instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list(list), results: -1, next: -1 }); worker_entry = instances.len as i32 - 1; request(worker_entry); is_late(worker_entry);
        for x, i in queue { if (fns[instances[x].f].flags & FN_LATE) != 0 { lower_late(x); emit_function(signature_of_instance(x)); made[i] = made[made.len - 1]; made.resize(made.len - 1); } }
        if errors > 0 { exit(1); }
    }
    let made_all = clock_ns(); check_lifetimes(); if errors > 0 { exit(1); } let checked = clock_ns();
    if fitted { fit_stacks(); }
    link(); let linked = clock_ns();
    if !write_file(target, out) { write_stderr("cannot write the module\n"); exit(2); }
    if stats {
        print("declarations ", (declared - begun) / 1000, " us, functions ", (compiled - declared) / 1000, " us (writing ", emitting / 1000, "), start and link ", (linked - compiled) / 1000, " us, file ", (clock_ns() - linked) / 1000, " us");
        print(text.len, " bytes read, ", nodes.len, " nodes, ", made.len, " functions, ", op_count, " operations, ", out.len, " bytes written, room for ", STACK_STRIDE / 1048576, " MiB in each array that grows");
        print("lifetimes ", (checked - made_all) / 1000, " us, ", trace.len, " facts");
    }
}
