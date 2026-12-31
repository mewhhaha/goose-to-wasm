// gosling: an experimental Goose compiler that turns one function at a time
// from text into Wasm. See README.md.
//   gosling source.goose --stdlib DIR -o out.wasm [--stats]
import link;
import os;

var library: u8[>..] = [];
fn add_source(given: const u8[:], is_library: bool) -> bool {
    var path: u8[>..] = []; path.append(given); normal_path(path);
    for s in sources { if same(strings[s.path_start..s.path_end], path) { return true; } }
    let start = text.len; if !read_file(path, text) { text.resize(start); return false; }
    let at = strings.len; strings.append(path); let end = strings.len;
    sources.push(Source { path_start: at, path_end: end, start: start, end: text.len, library: is_library }); text.append("\0\0\0\0\0\0\0\0"); return true;
}
fn find_import(i: Import) {
    let from = sources[i.from]; var path: u8[>..] = [];
    var folder = from.path_end; while folder > from.path_start && strings[folder - 1] != '/' { folder--; }
    path.append(strings[from.path_start..folder]); path.append(strings[i.start..i.start + i.len]); path.append(".goose");
    if add_source(path, from.library) { return; }
    path.clear(); path.append(library); path.push('/'); path.append(strings[i.start..i.start + i.len]); path.append(".goose");
    if !add_source(path, true) { error_at(from.start, 1, "an import was not found: "); write_stderr(path); write_stderr("\n"); }
}
fn main() {
    let begun = clock_ns(); let given = args(); var source: const u8[:] = ""; var target: const u8[:] = "out.wasm"; var stats = false; var dumping: const u8[:] = ""; var i = 1;
    while i < given.len {
        if given[i] == "-o" { i++; target = given[i]; } else if given[i] == "--stdlib" { i++; library.append(given[i]); } else if given[i] == "--dump" { i++; dumping = given[i]; } else if given[i] == "--stats" { stats = true; } else { source = given[i]; }
        i++;
    }
    lexer_start(); types_start();
    if !add_source(source, false) { write_stderr("cannot read the source\n"); exit(2); }
    let at_prelude = text.len; text.append(embed_file("prelude.goose"));
    sources.push(Source { path_start: strings.len, path_end: strings.len + 7, start: at_prelude, end: text.len, library: true }); strings.append("prelude"); text.append("\0\0\0\0\0\0\0\0");
    var next = 0; var next_import = 0;
    while next < sources.len || next_import < imports.len {
        if next < sources.len { parse_file(next); next++; } else { let one = imports[next_import]; find_import(one); next_import++; }
    }
    let declared = clock_ns();
    R_SAME = intern("rt::same_items") as i32; R_INTEGER = intern("rt::integer") as i32; R_UNSIGNED = intern("rt::unsigned") as i32; R_QUOTED = intern("rt::quoted") as i32; R_IMAGE = intern("rt::image_start") as i32; bits_name = intern("float_text::bits_of") as i32;
    // Function 0 runs first: it gives globals their values and calls main.
    fns.push(Fn { name: intern(" start") as i32, space: -1, flags: 0, line: 0 });
    instances.push(Instance { f: fns.len as i32 - 1, bound: -1, params: find_list([]), results: -1, next: -1, symbol: 0 }); queue.push(0);
    let first = names[W_MAIN].fns; if first < 0 { write_stderr("no main\n"); exit(1); }
    let main_instance = instance_for(first, 0, -1); request(main_instance);
    var at = 1; var op_count = 0; let void_type = signature_of("", 0);
    made.push(Made { start: 0, end: 0, first_hole: 0, last_hole: 0, type_index: 0, locals: 0, locals_end: 0 });
    var emitting = 0;
    while at < queue.len {
        let x = queue[at]; lower_function(x); op_count += ops.len;
        let t = if stats { clock_ns() } else { 0 }; if errors == 0 { emit_function(signature_of_instance(x)); } if stats { emitting += clock_ns() - t; } if dumping.len > 0 && same(dumping, name_text(fns[instances[x].f].name)) { dump(); }
        at++;
    }
    let compiled = clock_ns();
    lower_start(main_instance);
    // Globals can bring functions, and those more globals.
    while at < queue.len {
        while at < queue.len { let x = queue[at]; lower_function(x); op_count += ops.len; if errors == 0 { emit_function(signature_of_instance(x)); } at++; }
        for g in started { if globals[g].kind <= G_CONST { globals[g].root = false; } }
        lower_start(main_instance);
    }
    if errors > 0 { exit(1); }
    emit_function(void_type); made[0] = made[made.len - 1]; made.resize(made.len - 1);
    link(); let linked = clock_ns();
    if !write_file(target, out) { write_stderr("cannot write the module\n"); exit(2); }
    if stats {
        print("declarations ", (declared - begun) / 1000, " us, functions ", (compiled - declared) / 1000, " us (writing ", emitting / 1000, "), start and link ", (linked - compiled) / 1000, " us, file ", (clock_ns() - linked) / 1000, " us");
        print(text.len, " bytes read, ", nodes.len, " nodes, ", made.len, " functions, ", op_count, " operations, ", out.len, " bytes written");
    }
}
