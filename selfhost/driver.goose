import model;
import std;
import diagnostic_widths;
import lexer;
import parallel;
import sources;
import checker;
import optimizer;
import codegen;
import codegen_c;
import cache;
import guide;
import watch;
import watch_session;
import checker_lifetimes;
import os;

// Process execution is an OS service; compiler stages run in this program.
extern fn driver_system(command: const u8&) -> i32 = "system";

struct DriverOptions {
    source_arg: i64 = -1, output_arg: i64 = -1, stdlib_arg: i64 = -1,
    stats_arg: i64 = -1, dependencies_arg: i64 = -1, cc_arg: i64 = -1, profile_arg: i64 = -1,
    emit_runtime_arg: i64 = -1, header_arg: i64 = -1,
    c_split_dir_arg: i64 = -1, c_units: i64 = 0,
    cache_dir_arg: i64 = -1, cache_dir_eq: bool = false,
    region_stats: bool = false, bundled_host: bool = false, unchecked_indices: bool = false, wasm_names: bool = false, wasm_debug_map: bool = false, wasm_word_views: bool = false, wasm_outline: bool = false, worker_arrays: bool = false,
    wasm_sparse_stacks: bool = false, wasm_stack_reserve: i64 = 0, wasm_word_reserve: i64 = 0,
    wasm_multi_memory: bool = false, wasm_flat_pool: bool = false, wasm_multi_memory_count: i64 = 96, wasm_custom_page_sizes: bool = false,
    wasm_portable_opt: bool = false, wasm_sparse_opt: bool = false, wasm_fixed_regions: bool = false, wasm_mm_count_set: bool = false,
    target: i64 = 0, target_set: bool = false, runner: i64 = 0, optimization: i64 = 0, jobs: i64 = 0, initial_pages: i64 = 16, maximum_pages: i64 = 256, memory64: bool = false,
    check: bool = false, parse: bool = false, tokens: bool = false,
    dump: bool = false, dump_ir: bool = false, run: bool = false, debug: bool = false, library: bool = false, shared: bool = false, standalone: bool = false, reachable_program: bool = false, expansion_limit: i64 = 100000, stack_reserve: i64 = 0,
    error_format: i64 = 0, color: i64 = 0,
    watch: bool = false, help: bool = false, version: bool = false, bad: bool = false,
    daemon: bool = false, no_daemon: bool = false, daemon_status: bool = false, daemon_stop: bool = false,
    compiler: i64 = 0, maximum_set: bool = false,
    daemon_serve_arg: i64 = -1, daemon_sock_arg: i64 = -1, daemon_sock_eq: bool = false,
}
fn driver_json(out: u8[>..]&, text: const u8[:]) {
    out.push('"');
    var i = 0;
    while i < text.len {
        let byte = text[i];
        if byte == '"' || byte == '\\' { out.push('\\'); out.push(byte); i++; }
        else if byte == 10 { out.append("\\n"); i++; }
        else if byte == 13 { out.append("\\r"); i++; }
        else if byte == 9 { out.append("\\t"); i++; }
        else if byte < 32 {
            out.append("\\u00"); out.push("0123456789abcdef"[byte >> 4]); out.push("0123456789abcdef"[byte & 15]); i++;
        } else if byte < 128 {
            out.push(byte); i++;
        } else if byte >= 0xc2 && byte <= 0xdf && i + 1 < text.len && (text[i + 1] & 0xc0) == 0x80 {
            out.push(byte); out.push(text[i + 1]); i += 2;
        } else if byte >= 0xe0 && byte <= 0xef && i + 2 < text.len &&
                  (text[i + 1] & 0xc0) == 0x80 && (text[i + 2] & 0xc0) == 0x80 &&
                  (byte != 0xe0 || text[i + 1] >= 0xa0) && (byte != 0xed || text[i + 1] <= 0x9f) {
            out.push(byte); out.push(text[i + 1]); out.push(text[i + 2]); i += 3;
        } else if byte >= 0xf0 && byte <= 0xf4 && i + 3 < text.len &&
                  (text[i + 1] & 0xc0) == 0x80 && (text[i + 2] & 0xc0) == 0x80 && (text[i + 3] & 0xc0) == 0x80 &&
                  (byte != 0xf0 || text[i + 1] >= 0x90) && (byte != 0xf4 || text[i + 1] <= 0x8f) {
            out.push(byte); out.push(text[i + 1]); out.push(text[i + 2]); out.push(text[i + 3]); i += 4;
        } else {
            out.append("\\u00"); out.push("0123456789abcdef"[byte >> 4]); out.push("0123456789abcdef"[byte & 15]); i++;
        }
    }
    out.push('"');
}
fn driver_string_literal(out: u8[>..]&, text: const u8[:]) {
    out.push('"');
    for byte in text {
        if byte == '"' || byte == '\\' || byte == 39 { out.push('\\'); out.push(byte); }
        else if byte == 0 { out.append("\\0"); }
        else if byte == 10 { out.append("\\n"); }
        else if byte == 13 { out.append("\\r"); }
        else if byte == 9 { out.append("\\t"); }
        else if byte < 32 || byte == 127 {
            out.append("\\x"); out.push("0123456789abcdef"[byte >> 4]); out.push("0123456789abcdef"[byte & 15]);
        } else { out.push(byte); }
    }
    out.push('"');
}
fn driver_tokens(p: Program&) {
    var out: u8[>..] = [];
    for token in p.tokens {
        if token.kind == T_EOF { continue; }
        let spelling = p.text[token.start..token.end];
        if token.kind == T_IDENT { out.append("identifier "); out.append(spelling); }
        else if token.kind == T_INTLIT {
            out.append("integer literal "); out.format(token.integer);
            out.append(" ("); out.append(spelling); out.push(')');
        } else if token.kind == T_FLTLIT { out.append("float literal "); out.format(token_float(token)); }
        else if token.kind == T_STRLIT {
            out.append("string literal "); driver_string_literal(out, p.text[token.text_start..token.text_start + token.text_len]);
        } else { out.append(spelling); }
        out.push('\n');
    }
    write_stdout(out);
}
fn driver_number(text: const u8[:]) -> i64, bool {
    var pos: i64 = 0;
    let n, ok = cache_parse_uint(text, pos);
    return n, ok && pos == text.len;
}
// A size with an optional K, M, G or T suffix and an optional B after it, as
// upstream's --stack-reserve reads one.
fn driver_size(text: const u8[:]) -> i64, bool {
    var end = text.len;
    if end > 0 && (text[end - 1] == 'B' || text[end - 1] == 'b') { end -= 1; }
    if end == 0 { return 0, false; }
    var shift: i64 = 0; let suffix = text[end - 1];
    if suffix == 'K' || suffix == 'k' { shift = 10; } else if suffix == 'M' || suffix == 'm' { shift = 20; }
    else if suffix == 'G' || suffix == 'g' { shift = 30; } else if suffix == 'T' || suffix == 't' { shift = 40; }
    if shift != 0 { end -= 1; }
    if end == 0 || end > 18 { return 0, false; }
    let n, ok = driver_number(text[..end]);
    if !ok || n > (9223372036854775807 >> shift) { return 0, false; }
    return n << shift, true;
}
fn driver_error(message: const u8[:]) { write_stderr("goosew: "); write_stderr(message); write_stderr("\n"); }
fn driver_source_path(p: Program&, path: const u8[:]) -> bool {
    for source in p.sources {
        if cache_same_norm_path(path, p.text[source.path_start..source.path_start + source.path_len]) { return true; }
    }
    return false;
}
// Refuses an output that would replace a source, an embedded file or another
// output, before anything is written.
fn driver_outputs_distinct(p: Program&, output: const u8[:], stats: const u8[:], dependencies: const u8[:], header: const u8[:] = "", runtime: const u8[:] = "", shared_tmp: const u8[:] = "", run_binary: const u8[:] = "", aot_tmp: const u8[:] = "") -> bool {
    let paths: const u8[:][8] = [output, runtime, header, shared_tmp, aot_tmp, run_binary, stats, dependencies];
    let msgs: const u8[:][8] = [
        "output would overwrite a source file",
        "runtime output would overwrite a source file or the output",
        "header would overwrite a source file or another output",
        "temporary C output would overwrite a source file or another output",
        "temporary Wasm output would overwrite a source file or another output",
        "temporary executable would overwrite a source file or another output",
        "statistics would overwrite a source file or another output",
        "dependency manifest would overwrite a source file or another output",
    ];
    for i in 0..8 {
        if paths[i].len == 0 { continue; }
        var conflict = driver_source_path(p, paths[i]);
        for j in 0..i {
            if conflict { break; }
            if paths[j].len > 0 && cache_same_norm_path(paths[i], paths[j]) { conflict = true; }
        }
        if conflict { driver_error(msgs[i]); return false; }
    }
    return true;
}
fn driver_word_reserve(o: DriverOptions&, v: const u8[:]) {
    let size, ok = driver_size(v);
    if !ok || size < 268435456 || size > 281474976710656 {
        driver_error("--wasm-word-reserve takes a size from 256 MB to 256 TB, with an optional K, M, G or T suffix"); o.bad = true;
    } else { o.wasm_word_reserve = size; }
}
fn driver_set_error_format(o: DriverOptions&, v: const u8[:]) {
    if same_bytes(v, "text") { o.error_format = 0; }
    else if same_bytes(v, "json") { o.error_format = 1; }
    else { driver_error("--error-format must be text or json"); o.bad = true; }
}
fn driver_set_color(o: DriverOptions&, v: const u8[:]) {
    if same_bytes(v, "auto") { o.color = 0; }
    else if same_bytes(v, "always") { o.color = 1; }
    else if same_bytes(v, "never") { o.color = 2; }
    else { driver_error("--color must be auto, always or never"); o.bad = true; }
}
fn driver_set_jobs(o: DriverOptions&, v: const u8[:]) {
    if same_bytes(v, "auto") { o.jobs = 0; return; }
    let n, ok = driver_number(v);
    if !ok || n < 1 || n > 64 { driver_error("--jobs must be auto or a number from 1 to 64"); o.bad = true; return; }
    o.jobs = n;
}
fn driver_set_target(o: DriverOptions&, v: const u8[:]) {
    o.target_set = true;
    if same_bytes(v, "wasm-direct") { o.target = 0; }
    else if same_bytes(v, "native") || same_bytes(v, "c") { o.target = 1; }
    else if same_bytes(v, "aot") || same_bytes(v, "aot-x64") || same_bytes(v, "wtime-aot") || same_bytes(v, "wtime-aot-x64") { o.target = 2; }
    else if same_bytes(v, "aot-aarch64") || same_bytes(v, "wtime-aot-aarch64") { o.target = 3; }
    else { driver_error("target must be wasm-direct, native, c, aot-x64 or aot-aarch64"); o.bad = true; }
}
// Which compiler makes the Wasm.
let COMPILER_CLASSIC: i64 = 1;      // this one
let COMPILER_GOSLING: i64 = 2;      // gosling, and this one for what gosling can't compile
let COMPILER_GOSLING_ONLY: i64 = 3; // gosling, with its own errors
let COMPILER_DEFAULT: i64 = COMPILER_GOSLING;
fn driver_set_compiler(o: DriverOptions&, v: const u8[:], origin: const u8[:]) {
    if same_bytes(v, "classic") { o.compiler = COMPILER_CLASSIC; }
    else if same_bytes(v, "gosling") { o.compiler = COMPILER_GOSLING; }
    else if same_bytes(v, "gosling-only") { o.compiler = COMPILER_GOSLING_ONLY; }
    else { write_stderr("goosew: "); write_stderr(origin); write_stderr(" must be classic, gosling or gosling-only\n"); o.bad = true; }
}
fn driver_set_runner(o: DriverOptions&, v: const u8[:]) {
    if same_bytes(v, "auto") { o.runner = 0; }
    else if same_bytes(v, "wasmtime") { o.runner = 1; }
    else if same_bytes(v, "winch") { o.runner = 2; }
    else if same_bytes(v, "wtime-aot") { o.runner = 3; }
    else if same_bytes(v, "wtime-aot-fast") { o.runner = 4; }
    else if same_bytes(v, "wtime") { o.runner = 5; }
    else if same_bytes(v, "node") { o.runner = 6; }
    else { driver_error("--runner must be auto, wasmtime, winch, wtime-aot, wtime-aot-fast, wtime or node"); o.bad = true; }
}
fn driver_options(o: DriverOptions&, arguments: u8[:][:]) {
    var at = 1;
    while at < arguments.len {
        let a = arguments[at]; at++;
        if same_bytes(a, "--help") || same_bytes(a, "-h") { o.help = true; }
        else if same_bytes(a, "--version") { o.version = true; }
        else if same_bytes(a, "--watch") { o.watch = true; }
        else if same_bytes(a, "--daemon") { o.daemon = true; o.no_daemon = false; }
        else if same_bytes(a, "--no-daemon") { o.no_daemon = true; o.daemon = false; }
        else if same_bytes(a, "--daemon-status") { o.daemon_status = true; }
        else if same_bytes(a, "--daemon-stop") { o.daemon_stop = true; }
        else if same_bytes(a, "--check") { o.check = true; }
        else if same_bytes(a, "--parse") { o.parse = true; }
        else if same_bytes(a, "--tokens") { o.tokens = true; }
        else if same_bytes(a, "--dump") { o.dump = true; }
        else if same_bytes(a, "--dump-ir") { o.dump_ir = true; }
        else if same_bytes(a, "--run") { o.run = true; }
        else if same_bytes(a, "--debug") { o.debug = true; }
        else if same_bytes(a, "--library") { o.library = true; }
        else if same_bytes(a, "--shared") { o.shared = true; }
        else if same_bytes(a, "--wasm-outline") { o.wasm_outline = true; }
        else if same_bytes(a, "--wasm-memory64") { o.memory64 = true; }
        else if same_bytes(a, "--wasm-multi-memory") || same_bytes(a, "--portable") || same_bytes(a, "--wasm-portable") { o.wasm_portable_opt = true; }
        else if same_bytes(a, "--wasm-fixed-regions") { o.wasm_fixed_regions = true; }
        else if same_bytes(a, "--wasm-custom-page-sizes") { o.wasm_custom_page_sizes = true; }
        else if same_bytes(a, "--wasm-bundled-host") { o.bundled_host = true; }
        else if same_bytes(a, "--unsafe-no-index-checks") { o.unchecked_indices = true; }
        else if same_bytes(a, "--wasm-debug-map") { o.wasm_debug_map = true; }
        else if same_bytes(a, "--wasm-names") { o.wasm_names = true; }
        else if same_bytes(a, "--wasm-word-views") { o.wasm_word_views = true; }
        else if same_bytes(a, "--wasm-worker-arrays") { o.worker_arrays = true; }
        else if same_bytes(a, "--wasm-sparse-stacks") { o.wasm_sparse_opt = true; }
        else if same_bytes(a, "--wasm-region-stats") { o.region_stats = true; }
        else if same_bytes(a, "--reachable-program") { o.reachable_program = true; }
        else if same_bytes(a, "--standalone") { o.standalone = true; }
        else if same_bytes(a, "-O0") { o.optimization = 0; }
        else if same_bytes(a, "-O1") { o.optimization = 1; }
        else if same_bytes(a, "-O2") { o.optimization = 2; }
        else if a.len > 0 && a[0] == '-' {
            var eq = -1;
            for i in 0..a.len { if a[i] == '=' { eq = i; break; } }
            let opt = if eq >= 0 { a[..eq] } else { a };
            var kind = -1;
            if eq >= 0 {
                if same_bytes(opt, "--error-format") { driver_set_error_format(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--color") { driver_set_color(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--jobs") || same_bytes(opt, "-j") { driver_set_jobs(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--target") { driver_set_target(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--runner") { driver_set_runner(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--compiler") { driver_set_compiler(o, a[eq + 1..], "--compiler"); continue; }
                else if same_bytes(opt, "--wasm-word-reserve") { driver_word_reserve(o, a[eq + 1..]); continue; }
                else if same_bytes(opt, "--wasm-stack-reserve") {
                    let size, ok = driver_size(a[eq + 1..]);
                    if !ok || size < 65536 || size > 281474976710656 {
                        driver_error("--wasm-stack-reserve takes a size from 64 KB to 256 TB, with an optional K, M, G or T suffix"); o.bad = true;
                    } else { o.wasm_stack_reserve = size; }
                    continue;
                }
                else if same_bytes(opt, "--cache-dir") {
                    if eq + 1 >= a.len { driver_error("missing option value"); o.bad = true; break; }
                    o.cache_dir_arg = at - 1; o.cache_dir_eq = true; continue;
                }
                else if same_bytes(opt, "--daemon-sock") {
                    if eq + 1 >= a.len { driver_error("missing option value"); o.bad = true; break; }
                    o.daemon_sock_arg = at - 1; o.daemon_sock_eq = true; continue;
                }
                else if same_bytes(opt, "--wasm-multi-memory-count") {
                    let number, ok = driver_number(a[eq + 1..]);
                    if !ok || number < 1 || number > 4096 { driver_error("--wasm-multi-memory-count must be between 1 and 4096"); o.bad = true; }
                    else { o.wasm_multi_memory_count = number; o.wasm_mm_count_set = true; }
                    continue;
                }
            } else {
                let val_opts: const u8[:][27] = [
                    "-o", "--stdlib", "--wasm-stats", "--wasm-region-profile", "--wasm-deps", "--cc",
                    "--emit-runtime", "--header", "--cache-dir", "--error-format", "--color", "--jobs",
                    "-j", "--target", "--runner", "--stack-reserve", "--expansion-node-limit",
                    "--wasm-initial-pages", "--wasm-max-pages", "--c-split-dir", "--c-units",
                    "--daemon-serve", "--daemon-sock", "--wasm-stack-reserve", "--wasm-multi-memory-count",
                    "--wasm-word-reserve", "--compiler",
                ];
                for vi in 0..val_opts.len { if same_bytes(a, val_opts[vi]) { kind = vi; break; } }
            }
            if kind < 0 { driver_error("unknown compiler option"); write_stderr(a); write_stderr("\n"); o.bad = true; continue; }
            if at >= arguments.len { driver_error("missing option value"); o.bad = true; break; }
            let v = arguments[at]; at++;
            if kind == 0 { o.output_arg = at - 1; }
            else if kind == 1 { o.stdlib_arg = at - 1; }
            else if kind == 2 { o.stats_arg = at - 1; }
            else if kind == 3 { o.profile_arg = at - 1; }
            else if kind == 4 { o.dependencies_arg = at - 1; }
            else if kind == 5 { o.cc_arg = at - 1; }
            else if kind == 6 { o.emit_runtime_arg = at - 1; }
            else if kind == 7 { o.header_arg = at - 1; }
            else if kind == 8 { o.cache_dir_arg = at - 1; o.cache_dir_eq = false; }
            else if kind == 9 { driver_set_error_format(o, v); }
            else if kind == 10 { driver_set_color(o, v); }
            else if kind == 11 || kind == 12 { driver_set_jobs(o, v); }
            else if kind == 13 { driver_set_target(o, v); }
            else if kind == 14 { driver_set_runner(o, v); }
            else if kind == 19 { o.c_split_dir_arg = at - 1; }
            else if kind == 21 { o.daemon_serve_arg = at - 1; }
            else if kind == 22 { o.daemon_sock_arg = at - 1; o.daemon_sock_eq = false; }
            else if kind == 23 {
                let size, ok = driver_size(v);
                if !ok || size < 65536 || size > 281474976710656 {
                    driver_error("--wasm-stack-reserve takes a size from 64 KB to 256 TB, with an optional K, M, G or T suffix"); o.bad = true;
                } else { o.wasm_stack_reserve = size; }
            }
            else if kind == 24 {
                let number, ok = driver_number(v);
                if !ok || number < 1 || number > 4096 { driver_error("--wasm-multi-memory-count must be between 1 and 4096"); o.bad = true; }
                else { o.wasm_multi_memory_count = number; o.wasm_mm_count_set = true; }
            }
            else if kind == 25 { driver_word_reserve(o, v); }
            else if kind == 26 { driver_set_compiler(o, v, "--compiler"); }
            else if kind == 20 {
                let number, ok = driver_number(v);
                if !ok || number < 1 || number > 64 { driver_error("--c-units must be between 1 and 64"); o.bad = true; }
                else { o.c_units = number; }
            } else if kind == 15 {
                let size, ok = driver_size(v);
                if !ok || size < 65536 || size > 281474976710656 {
                    driver_error("--stack-reserve takes a size from 64 KB to 256 TB (2^48, goose_spec.md 10.4), with an optional K, M, G or T suffix"); o.bad = true;
                } else { o.stack_reserve = size; }
            } else {
                let number, ok = driver_number(v);
                if !ok {
                    driver_error(if kind == 16 { "invalid expansion node limit" } else { "invalid page count" }); o.bad = true;
                } else if kind == 16 { o.expansion_limit = number; }
                else if kind == 17 { o.initial_pages = number; }
                else { o.maximum_pages = number; o.maximum_set = true; }
            }
        } else if o.source_arg < 0 { o.source_arg = at - 1; }
        else { driver_error("only one root source is accepted"); o.bad = true; }
    }
    if o.compiler == 0 {
        var chosen: u8[>..] = [];
        if env("GOOSEW_COMPILER", chosen) && chosen.len > 0 { driver_set_compiler(o, chosen, "GOOSEW_COMPILER"); } else { o.compiler = COMPILER_DEFAULT; }
    }
    // A check never produces a runnable artifact, including on daemon and watch hits.
    if o.check { o.run = false; }
    // --header and --shared target native C by default (upstream C-host interface).
    if o.header_arg >= 0 || o.shared {
        if !o.target_set { o.target = 1; }
        else if o.target != 1 { driver_error("--header and --shared require the native target"); o.bad = true; }
    }
    let dynamic = o.wasm_portable_opt || o.wasm_sparse_opt;
    if (o.wasm_portable_opt && o.wasm_sparse_opt) || (dynamic && o.wasm_fixed_regions) {
        driver_error("--portable, --wasm-sparse-stacks and --wasm-fixed-regions cannot be combined"); o.bad = true;
    }
    if o.target == 1 && (dynamic || o.wasm_fixed_regions) {
        driver_error("Wasm stack selection is only supported for Wasm targets"); o.bad = true;
    }
    if dynamic && (o.profile_arg >= 0 || o.worker_arrays) {
        driver_error("--wasm-region-profile and --wasm-worker-arrays require fixed regions"); o.bad = true;
    }
    if o.wasm_portable_opt && o.region_stats {
        driver_error("--wasm-region-stats is unavailable with --portable"); o.bad = true;
    }
    // Profiling and worker arrays use the fixed region table. Very small
    // budgets cannot afford an additional standard page for each bank.
    let fixed = o.wasm_fixed_regions || o.profile_arg >= 0 || o.worker_arrays || o.region_stats ||
                (o.maximum_pages < 4 && !o.wasm_custom_page_sizes);
    if dynamic {
        o.wasm_sparse_stacks = o.wasm_sparse_opt;
        o.wasm_multi_memory = o.wasm_portable_opt;
    } else if o.target != 1 && !fixed {
        o.wasm_sparse_stacks = o.target >= 2 && o.memory64 && !o.wasm_mm_count_set && !o.wasm_custom_page_sizes;
        o.wasm_multi_memory = !o.wasm_sparse_stacks;
        // The default pool lives in one memory when its banks fit there.
        o.wasm_flat_pool = o.wasm_multi_memory && !o.wasm_mm_count_set && !o.wasm_custom_page_sizes;
    }
    if o.wasm_debug_map && (o.target != 0 || o.optimization != 0 || o.watch || o.run || o.unchecked_indices) {
        driver_error("--wasm-debug-map requires a checked -O0 wasm-direct build without --run or --watch"); o.bad = true;
    }
    if o.wasm_sparse_stacks { o.memory64 = true; }
    if o.wasm_stack_reserve > 0 && !o.wasm_sparse_stacks {
        driver_error("--wasm-stack-reserve requires --wasm-sparse-stacks"); o.bad = true;
    }
    if o.wasm_sparse_stacks && o.wasm_stack_reserve == 0 {
        o.wasm_stack_reserve = 67108864;
    }
    if o.wasm_word_reserve > 0 && (!o.wasm_word_views || o.wasm_word_reserve < o.wasm_stack_reserve) {
        driver_error("--wasm-word-reserve requires --wasm-word-views and a size at least --wasm-stack-reserve"); o.bad = true;
    }
    // A 64-bit memory may declare up to 2^32 pages (2^48 bytes); an engine
    // has its own cap, V8's being 262,144 pages.
    var page_limit = 65536; if o.memory64 && o.target != 1 { page_limit = 4294967296; }
    if o.initial_pages < 1 || o.maximum_pages < o.initial_pages || o.maximum_pages > page_limit {
        driver_error("invalid memory page limits"); o.bad = true;
    }
    if o.wasm_custom_page_sizes && !o.wasm_multi_memory {
        driver_error("--wasm-custom-page-sizes requires --wasm-multi-memory"); o.bad = true;
    }
    if o.wasm_mm_count_set && !o.wasm_multi_memory {
        driver_error("--wasm-multi-memory-count requires --wasm-multi-memory"); o.bad = true;
    }
}
fn driver_ansi(out: u8[>..]&, color: bool, code: const u8[:]) {
    if !color { return; }
    out.push(27); out.push('['); out.append(code); out.push('m');
}
fn driver_use_color(o: const DriverOptions&) -> bool {
    if o.color == 1 { return true; }
    if o.color == 2 { return false; }
    var buf: u8[>..] = [];
    if env("NO_COLOR", buf) { return false; }
    buf.clear();
    if env("CLICOLOR_FORCE", buf) && buf.len > 0 && !same_bytes(buf, "0") { return true; }
    return false;
}
// Terminal cells are separate from the byte offsets in JSON. As in the
// printed source line, each tab expands to four spaces.
fn driver_diag_cells(bytes: u8[:]) -> i64 {
    var cells = 0;
    each_utf8(bytes) {
        if it < 128 { cells += if it == 9 { 4 } else { 1 }; }
        else {
            var lo = 0; var hi = diagnostic_widths.len;
            while lo + 1 < hi {
                let mid = (lo + hi) / 2;
                if (diagnostic_widths[mid] >> 2) <= it { lo = mid; } else { hi = mid; }
            }
            cells += diagnostic_widths[lo] & 3;
        }
    };
    return cells;
}
fn driver_diag_snippet(p: Program&, d: const Diagnostic&, out: u8[>..]&, color: bool) {
    if d.source < 0 || d.source >= p.sources.len { return; }
    let s: const Source& = p.sources[d.source];
    let text_start = s.text_start; let text_end = s.text_start + s.text_len;
    if text_end <= text_start || d.start < text_start || d.start > text_end { return; }
    if d.start == d.end && d.start == text_start && d.line == 1 && d.column == 1 { return; }
    var line_start = d.start;
    if line_start == text_end && line_start > text_start { line_start -= 1; }
    while line_start > text_start && p.text[line_start - 1] != 10 { line_start -= 1; }
    var line_end = d.start;
    if line_end > text_end { line_end = text_end; }
    while line_end < text_end && p.text[line_end] != 10 { line_end += 1; }
    if line_end > line_start && p.text[line_end - 1] == 13 { line_end -= 1; }
    if line_end <= line_start || line_end - line_start > 240 { return; }
    var num_buf: u8[>..] = []; num_buf.format(d.line);
    var gutter = num_buf.len; if gutter < 3 { gutter = 3; }
    driver_ansi(out, color, "1;34");
    out.push(' ');
    for pi in num_buf.len..gutter { out.push(' '); }
    out.append(num_buf); out.append(" | ");
    driver_ansi(out, color, "0");
    var caret_col: i64 = 0; var span_cols: i64 = 0;
    var span_end = d.end;
    if span_end <= d.start { span_end = d.start + 1; }
    if span_end > line_end { span_end = line_end; }
    var non_ascii = false;
    for i in line_start..line_end {
        let ch = p.text[i];
        if ch >= 128 { non_ascii = true; }
        var width: i64 = 1;
        if ch == 9 { out.append("    "); width = 4; } else { out.push(ch); }
        if i < d.start { caret_col += width; }
        else if i < span_end { span_cols += width; }
    }
    if non_ascii {
        var at = d.start;
        if at > line_end { at = line_end; }
        caret_col = driver_diag_cells(p.text[line_start..at]);
        span_cols = driver_diag_cells(p.text[at..span_end]);
    }
    out.push('\n');
    driver_ansi(out, color, "1;34");
    out.push(' ');
    for pi in 0..gutter { out.push(' '); }
    out.append(" | ");
    driver_ansi(out, color, "0");
    for ci in 0..caret_col { out.push(' '); }
    driver_ansi(out, color, "1;31");
    out.push('^');
    if span_cols > 1 {
        for si in 1..span_cols { out.push('~'); }
    }
    driver_ansi(out, color, "0");
    out.push('\n');
}
fn driver_diag_notes(out: u8[>..]&, tail: const u8[:], color: bool) {
    if !color { out.append(tail); out.push('\n'); return; }
    var pos: i64 = 0;
    while pos <= tail.len {
        var nl = pos;
        while nl < tail.len && tail[nl] != 10 { nl += 1; }
        let seg = tail[pos..nl];
        if starts_with(seg, "  note:") {
            out.append("  "); driver_ansi(out, true, "1;36"); out.append("note:"); driver_ansi(out, true, "0");
            out.append(seg[7..]);
        } else if starts_with(seg, "  help:") {
            out.append("  "); driver_ansi(out, true, "1;32"); out.append("help:"); driver_ansi(out, true, "0");
            out.append(seg[7..]);
        } else {
            out.append(seg);
        }
        out.push('\n');
        pos = nl + 1;
    }
}
fn driver_emit_diag_json(p: Program&, out: u8[>..]&, d: const Diagnostic&) {
    out.append("{\"severity\":");
    if d.severity == 0 { driver_json(out, "warning"); }
    else if d.severity == 2 { driver_json(out, "note"); }
    else { driver_json(out, "error"); }
    out.append(",\"file\":");
    var base: i64 = 0;
    if d.source >= 0 && d.source < p.sources.len {
        let s: const Source& = p.sources[d.source];
        driver_json(out, p.text[s.path_start..s.path_start + s.path_len]);
        base = s.text_start;
    } else { driver_json(out, "<source>"); }
    var rel_start = d.start - base; if rel_start < 0 { rel_start = 0; }
    var rel_end = d.end - base; if rel_end < rel_start { rel_end = rel_start; }
    out.append(",\"line\":"); out.format(d.line);
    out.append(",\"column\":"); out.format(d.column);
    out.append(",\"start\":"); out.format(rel_start);
    out.append(",\"end\":"); out.format(rel_end);
    let msg = p.messages[d.message_start..d.message_start + d.message_len];
    var split: i64 = -1;
    for i in 0..msg.len { if msg[i] == 10 { split = i; break; } }
    out.append(",\"message\":");
    if split >= 0 { driver_json(out, msg[0..split]); } else { driver_json(out, msg); }
    out.append(",\"notes\":[");
    if split >= 0 {
        var pos = split + 1;
        var ncount: i64 = 0;
        while pos <= msg.len {
            var nl = pos;
            while nl < msg.len && msg[nl] != 10 { nl += 1; }
            var line_start = pos;
            if line_start + 2 <= nl && msg[line_start] == ' ' && msg[line_start + 1] == ' ' { line_start += 2; }
            if nl > line_start {
                if ncount > 0 { out.push(','); }
                driver_json(out, msg[line_start..nl]);
                ncount += 1;
            }
            pos = nl + 1;
        }
    }
    out.append("]}");
}
fn driver_diagnostics_json(p: Program&, out: u8[>..]&) {
    out.push('[');
    var emitted: i64 = 0;
    for d in p.warnings {
        if emitted > 0 { out.push(','); }
        driver_emit_diag_json(p, out, d);
        emitted += 1;
    }
    for d in p.diagnostics {
        if emitted > 0 { out.push(','); }
        driver_emit_diag_json(p, out, d);
        emitted += 1;
    }
    out.append("]\n");
}
fn driver_emit_diag_text(p: Program&, d: const Diagnostic&, color: bool, line: u8[>..]&) {
    driver_ansi(line, color, "1");
    if d.source >= 0 && d.source < p.sources.len {
        let s: const Source& = p.sources[d.source]; line.append(p.text[s.path_start..s.path_start + s.path_len]);
    } else if d.severity == 0 { line.append("goosew"); }  // about the build, not a place in it
    else { line.append("<source>"); }
    if d.source >= 0 || d.severity != 0 { line.push(':'); line.format(d.line); line.push(':'); line.format(d.column); }
    line.append(": ");
    if d.severity == 0 {
        driver_ansi(line, color, "1;33");
        line.append("warning:");
    } else if d.severity == 2 {
        driver_ansi(line, color, "1;36");
        line.append("note:");
    } else {
        driver_ansi(line, color, "1;31");
        line.append("error:");
    }
    driver_ansi(line, color, "0");
    line.push(' ');
    let msg = p.messages[d.message_start..d.message_start + d.message_len];
    var split: i64 = -1;
    for i in 0..msg.len { if msg[i] == 10 { split = i; break; } }
    if split >= 0 {
        driver_ansi(line, color, "1");
        line.append(msg[0..split]);
        driver_ansi(line, color, "0");
        line.push('\n');
        driver_diag_snippet(p, d, line, color);
        driver_diag_notes(line, msg[split + 1..], color);
    } else {
        driver_ansi(line, color, "1");
        line.append(msg);
        driver_ansi(line, color, "0");
        line.push('\n');
        driver_diag_snippet(p, d, line, color);
    }
}

// Use the same renderer when publishing a manifest and reporting a fresh build.
fn driver_render_diagnostics(p: Program&, o: const DriverOptions&, out: u8[>..]&) {
    if o.error_format == 1 { driver_diagnostics_json(p, out); return; }
    let color = driver_use_color(o);
    for d in p.warnings { driver_emit_diag_text(p, d, color, out); }
    for d in p.diagnostics { driver_emit_diag_text(p, d, color, out); }
}
fn driver_diagnostics(p: Program&, o: const DriverOptions&) {
    var out: u8[>..] = [];
    driver_render_diagnostics(p, o, out);
    write_stderr(out);
}
fn driver_store_entry(p: Program&, o: const DriverOptions&, dir: const u8[:], key: const u8[:], mode: i64, output: const u8[:]) -> bool {
    if o.watch { return false; }
    var warnings: u8[>..] = [];
    if p.warnings.len > 0 { driver_render_diagnostics(p, o, warnings); }
    return cache_store_entry(p, dir, key, mode, output, warnings);
}
fn driver_publish_life(cdir: const u8[:], write_cert: bool, cert_hex: const u8[:], cert_data: const u8[:],
                       write_isl: bool, isl_hex: const u8[:], isl_data: const u8[:], win: bool) {
    if !is_dir(cdir) && !file_exists(cdir) {
        var mkcmd: u8[>..] = [];
        mkcmd.append(if win { "mkdir " } else { "mkdir -p " });
        driver_quote(mkcmd, cdir, win);
        driver_exec(mkcmd, win);
    }
    if write_cert { cache_write_life_cert(cdir, cert_hex, cert_data); }
    if write_isl { cache_write_life_isl(cdir, isl_hex, isl_data); }
}
fn driver_dependencies(p: Program&, path: const u8[:]) -> bool {
    var out: u8[>..] = []; out.push('[');
    for s, i in p.sources {
        if i > 0 { out.push(','); }
        out.append("{\"path\":"); driver_json(out, p.text[s.path_start..s.path_start + s.path_len]);
        out.append(",\"text\":"); driver_json(out, p.text[s.text_start..s.text_start + s.text_len]); out.push('}');
    }
    // Package probes and embedded resources are not yet a reusable cache proof.
    out.append(",{\"kind\":\"build\",\"path\":\"\",\"exists\":false,\"complete\":false}]\n");
    return write_file(path, out);
}
// Check-only invocations publish the same side files on a fresh check, an
// in-place edit, a revert and a daemon replay. Validate both before writing.
fn driver_check_outputs(p: Program&, o: const DriverOptions&, stats: const u8[:], deps: const u8[:],
                        parsing: i64, checking: i64, stored: bool, reuse: bool) -> bool {
    if !driver_outputs_distinct(p, "", stats, deps) { return false; }
    if stats.len > 0 && !driver_stats(p, stats, 0, parsing, checking, 0, 0, stored, false, reuse) {
        driver_error("cannot write statistics"); return false;
    }
    if deps.len > 0 && !driver_dependencies(p, deps) {
        driver_error("cannot write dependency manifest"); return false;
    }
    if p.warnings.len > 0 { driver_diagnostics(p, o); }
    return true;
}
fn driver_ir_field(out: u8[>..]&, name: const u8[:], value: i64) {
    out.push(','); driver_json(out, name); out.push(':'); out.format(value);
}
fn driver_ir(p: Program&) {
    var out: u8[>..] = [];
    out.append("{\"pointer_bytes\":"); out.format(p.pointer_bytes);
    out.append(",\"sources\":[");
    for s, i in p.sources {
        if i > 0 { out.push(','); }
        driver_json(out, p.text[s.path_start..s.path_start + s.path_len]);
    }
    out.append("],\"tokens\":[");
    for t, i in p.tokens {
        if i > 0 { out.push(','); }
        out.append("{\"id\":"); out.format(i);
        driver_ir_field(out, "kind", if t.kind == T_INVALID { -1 } else { t.kind }); driver_ir_field(out, "source", t.source);
        driver_ir_field(out, "line", t.line); driver_ir_field(out, "column", token_column(p, i));
        out.append(",\"text\":"); driver_json(out, p.text[t.start..t.end]); out.push('}');
    }
    out.append("],\"nodes\":[");
    for n, i in p.nodes {
        if i > 0 { out.push(','); }
        out.append("{\"id\":"); out.format(i);
        driver_ir_field(out, "kind", n.kind); driver_ir_field(out, "token", n.token);
        driver_ir_field(out, "type_id", n.type_id); driver_ir_field(out, "symbol", n.symbol);
        driver_ir_field(out, "coerced_type", node_coerced_type(p, i));
        driver_ir_field(out, "left", n.left); driver_ir_field(out, "right", n.right);
        driver_ir_field(out, "third", n.third); driver_ir_field(out, "first", n.first);
        driver_ir_field(out, "next", n.next);
        driver_ir_field(out, "aux", if n.kind == N_FLOAT { -1 } else { node_layout_aux(p, i, n.aux) });
        var integer = n.integer;
        if n.kind == N_FLOAT {
            integer = 0;
            if n.aux >= 0 { integer = lex_float_integer(token_text(p, n.aux)); }
        }
        var dflags = n.flags & ~F_HAS_EXTRA;
        if n.kind == N_VARIABLE { dflags &= ~F_INLINED_PARAM; }
        driver_ir_field(out, "integer", integer); driver_ir_field(out, "flags", dflags);
        driver_ir_field(out, "origin", node_origin(p, i)); driver_ir_field(out, "scope", n.scope);
        driver_ir_field(out, "captures", node_captures(p, i)); out.push('}');
    }
    out.append("],\"types\":[");
    for t, i in p.types {
        if i > 0 { out.push(','); }
        out.append("{\"id\":"); out.format(i);
        driver_ir_field(out, "kind", if t.kind == T_INVALID { -1 } else { t.kind as i64 }); driver_ir_field(out, "element", t.element);
        driver_ir_field(out, "count", t.count); driver_ir_field(out, "array_kind", t.array_kind);
        driver_ir_field(out, "storage", t.storage); driver_ir_field(out, "size", t.size);
        driver_ir_field(out, "declaration", t.declaration); driver_ir_field(out, "first", t.first);
        driver_ir_field(out, "flags", t.flags); driver_ir_field(out, "pool", t.pool);
        driver_ir_field(out, "prefix", t.prefix); driver_ir_field(out, "tail", t.tail);
        driver_ir_field(out, "length_storage", t.length_storage); driver_ir_field(out, "padding", 0);
        driver_ir_field(out, "arguments", t.arguments); out.push('}');
    }
    out.append("],\"symbols\":[");
    for s, i in p.symbols {
        if i > 0 { out.push(','); }
        out.append("{\"id\":"); out.format(i);
        driver_ir_field(out, "node", s.node); driver_ir_field(out, "type_id", s.type_id);
        driver_ir_field(out, "owner", s.owner); driver_ir_field(out, "name_token", s.name_token);
        driver_ir_field(out, "scope", s.scope); driver_ir_field(out, "flags", s.flags); out.push('}');
    }
    out.append("]}\n"); write_stdout(out);
}
struct WsStatsFn { sym_id: i32, base_line: i32, line_off: i32, line_len: u8 }
var ws_stats_valid: bool = false;
var ws_stats_functions: i64 = 0;
var ws_stats_fn_json: u8[>..] = [];
var ws_stats_entries: WsStatsFn[>..] = [];

fn driver_stats_clear() {
    ws_stats_valid = false;
    ws_stats_functions = 0;
    ws_stats_fn_json.clear();
    ws_stats_entries.clear();
}

fn driver_stats(p: Program&, path: const u8[:], bytes: i64, parsing: i64, checking: i64, optimizing: i64, backend: i64,
                cache_complete: bool = false, cache_hit: bool = false, use_ws_cache: bool = false) -> bool {
    var out: u8[>..] = []; var functions = 0;
    let hit_cache = use_ws_cache && ws_stats_valid;
    if hit_cache {
        functions = ws_stats_functions;
    } else {
        for symbol in p.symbols {
            if (symbol.flags & S_FUNCTION) != 0 && symbol.node >= 0 && (p.nodes[symbol.node].flags & F_REACHABLE) != 0 { functions++; }
        }
    }
    out.append("{\"implementation\":\"goose\",\"backend\":");
    if p.pointer_bytes == 8 && !p.wide { driver_json(out, "native"); } else { driver_json(out, "direct"); }
    out.append(",\"functions\":"); out.format(functions);
    out.append(",\"module_bytes\":"); out.format(bytes);
    out.append(",\"source_files\":"); out.format(p.sources.len);
    out.append(",\"nodes\":"); out.format(p.nodes.len);
    out.append(",\"types\":"); out.format(p.types.len);
    if watch_active { out.append(",\"reused_parse_modules\":"); out.format(watch_reused);
        out.append(",\"reused_typed_bodies\":"); out.format(watch_reused_bodies);
        out.append(",\"reused_chk_bodies\":"); out.format(watch_reused_chk_bodies);
        out.append(",\"reused_batch_bodies\":0");
        out.append(",\"reused_wasm_bodies\":"); out.format(watch_reused_wasm_bodies); }
    out.append(",\"parse_ns\":"); out.format(parsing);
    out.append(",\"typecheck_ns\":"); out.format(checking);
    out.append(",\"lifetime_ns\":"); out.format(p.lifetime_ns);
    out.append(",\"optimize_ns\":"); out.format(optimizing);
    out.append(",\"backend_ns\":"); out.format(backend);
    // Each reached function's node ID (the N of native g_fnN), name and
    // declaration site, so a profile of emitted code can be read by name.
    out.append(",\"function_info\":[],\"function_names\":[");
    if hit_cache {
        var cur: i64 = 0;
        for e in ws_stats_entries {
            let cur_line = p.tokens[p.symbols[e.sym_id].name_token].line;
            if cur_line != e.base_line {
                let lo = e.line_off as i64;
                if lo > cur { out.append(ws_stats_fn_json[cur..lo]); }
                out.format(cur_line);
                cur = lo + e.line_len;
            }
        }
        if cur < ws_stats_fn_json.len { out.append(ws_stats_fn_json[cur..ws_stats_fn_json.len]); }
    } else {
        let capture_cache = watch_active;
        if capture_cache {
            ws_stats_fn_json.clear();
            ws_stats_entries.clear();
            ws_stats_functions = functions;
        }
        let fn_start = out.len;
        var first = true;
        for symbol, sym_i in p.symbols {
            if (symbol.flags & S_FUNCTION) == 0 || symbol.node < 0 || (p.nodes[symbol.node].flags & F_REACHABLE) == 0 || symbol.name_token < 0 { continue; }
            let t = p.tokens[symbol.name_token]; let s = p.sources[t.source];
            if !first { out.push(','); } first = false;
            out.append("{\"id\":"); out.format(symbol.node);
            out.append(",\"name\":"); driver_json(out, p.text[t.start..t.end]);
            out.append(",\"source\":"); driver_json(out, p.text[s.path_start..s.path_start + s.path_len]);
            out.append(",\"line\":");
            let lo = out.len - fn_start;
            out.format(t.line);
            let ll = (out.len - fn_start) - lo;
            if capture_cache {
                ws_stats_entries.push(WsStatsFn { sym_id: sym_i as i32, base_line: t.line, line_off: lo as i32, line_len: ll as u8 });
            }
            out.push('}');
        }
        if capture_cache {
            ws_stats_fn_json.append(out[fn_start..out.len]);
            ws_stats_valid = true;
        }
    }
    if cache_complete {
        out.append("],\"cache_complete\":true,\"cache_hit\":");
        if cache_hit { out.append("true"); } else { out.append("false"); }
        out.append(",\"life_cache_hit\":");
        if p.life_cache_hit { out.append("true"); } else { out.append("false"); }
    } else {
        out.append("],\"cache_complete\":false,\"life_cache_hit\":");
        if p.life_cache_hit { out.append("true"); } else { out.append("false"); }
    }
    out.append(",\"life_isl_hits\":"); out.format(p.life_isl_hits);
    out.append(",\"life_isl_total\":"); out.format(p.life_isl_total);
    out.append("}\n");
    return write_file(path, out);
}
fn driver_is_windows() -> bool {
    var dir: u8[>..] = [];
    if resource_dir(dir) {
        if dir.len >= 2 && dir[1] == ':' { return true; }
        for ch in dir { if ch == '\\' { return true; } }
    }
    var os_name: u8[>..] = [];
    return env("OS", os_name) && same_bytes(os_name, "Windows_NT");
}
fn driver_is_macos(win: bool) -> bool {
    return !win && is_dir("/System/Library");
}
fn driver_link_flags(out: u8[>..]&, win: bool, mac: bool) {
    if win { out.append(" -lm"); }
    else if mac { out.append(" -lm -lpthread"); }
    else { out.append(" -lm -ldl -pthread"); }
}
fn driver_quote(out: u8[>..]&, value: const u8[:], win: bool = false) {
    if win {
        out.push('"');
        for byte in value {
            if byte == '"' { out.append("\\\""); } else { out.push(byte); }
        }
        out.push('"');
        return;
    }
    out.push(39);
    for byte in value {
        if byte == 39 { out.append("'\\''"); } else { out.push(byte); }
    }
    out.push(39);
}
fn driver_opt_flag(out: u8[>..]&, opt: i64) {
    if opt == 0 { out.append(" -O0"); }
    else if opt == 1 { out.append(" -O1"); }
    else { out.append(" -O2"); }
}
fn driver_use_lld(cc: const u8[:], win: bool, mac: bool) -> bool {
    if win || mac || ends_with(cc, "tcc") { return false; }
    var lld: u8[>..] = [];
    return driver_find_in_path(lld, "ld.lld", false);
}
fn driver_find_runtime_end(output: const u8[:]) -> i64 {
    let mark = "\n#else /* program units */\n";
    var at = 0;
    while at + mark.len <= output.len {
        if same_bytes(output[at..at + mark.len], mark) { return at; }
        at++;
    }
    return -1;
}
// --run splits native C of this many bytes of program functions into a unit
// each (native/units.h), at most one per hardware thread; less stays whole.
let DRIVER_UNIT_BYTES: i64 = 2097152;
fn driver_units(output: const u8[:]) -> i64 {
    let mark = "\n#if G_IN_";
    var at = 0;
    while at + mark.len <= output.len && !same_bytes(output[at..at + mark.len], mark) { at++; }
    var units = (output.len - at) / DRIVER_UNIT_BYTES;
    let threads = hardware_threads();
    if units > threads { units = threads; }
    return units;
}
// Build a native C executable for --run, caching G_RUNTIME_UNIT across runs
// and compiling program units concurrently with lld when available.
fn driver_split_build(command: u8[>..]&, cc: const u8[:], source: const u8[:], binary: const u8[:],
                      output: const u8[:], runtime_end: i64, units: i64, opt: i64,
                      cache_dir: const u8[:], mac: bool, use_lld: bool) {
    var cc_resolved: u8[>..] = [];
    var has_sep = false;
    for ch in cc { if ch == '/' { has_sep = true; break; } }
    if has_sep || !driver_find_in_path(cc_resolved, cc, false) { cc_resolved.append(cc); }
    var rt_src: u8[>..] = [];
    rt_src.append(output[..runtime_end + 1]);
    rt_src.append("#endif\n");
    var rt_key_raw: u8[>..] = [];
    rt_key_raw.append("GOOSEW_RT_OBJ_V1\n");
    rt_key_raw.append(cc_resolved); rt_key_raw.push('\n');
    rt_key_raw.format(opt); rt_key_raw.push('\n');
    rt_key_raw.append(rt_src);
    var rt_hex: u8[>..] = [];
    cache_sha256_hex(rt_key_raw, rt_hex);
    var rt_cache_dir: u8[>..] = [];
    if cache_dir.len > 0 {
        make_dir(cache_dir);
        rt_cache_dir.append(cache_dir);
        if rt_cache_dir[rt_cache_dir.len - 1] != '/' { rt_cache_dir.push('/'); }
        rt_cache_dir.append("native-runtime");
    } else {
        var tmp_env: u8[>..] = [];
        if env("TMPDIR", tmp_env) && tmp_env.len > 0 {
            rt_cache_dir.append(tmp_env);
            if rt_cache_dir[rt_cache_dir.len - 1] != '/' { rt_cache_dir.push('/'); }
            rt_cache_dir.append("goosew-rt-cache");
        } else {
            rt_cache_dir.append("/tmp/goosew-rt-cache");
        }
    }
    var cached_rt: u8[>..] = [];
    cached_rt.append(rt_cache_dir); cached_rt.push('/'); cached_rt.append(rt_hex); cached_rt.append(".o");
    let rt_hit = driver_has_file(cached_rt);
    var rt_c_path: u8[>..] = [];
    var rt_obj_path: u8[>..] = [];
    var can_store_rt = false;
    if !rt_hit {
        can_store_rt = make_dir(rt_cache_dir);
        rt_c_path.append(binary); rt_c_path.append(".unit-runtime.c");
        rt_obj_path.append(binary); rt_obj_path.append(".unit-runtime.o");
        if !write_file(rt_c_path, rt_src) { rt_c_path.clear(); rt_c_path.append(source); }
    }
    var link_objects: u8[>..] = [];
    var temp_files: u8[>..] = [];
    var pids: i64 = 0;
    if rt_hit {
        link_objects.push(' '); driver_quote(link_objects, cached_rt);
    } else {
        driver_quote(command, cc); command.append(" -std=gnu11"); driver_opt_flag(command, opt);
        command.append(" -fno-strict-aliasing -ffp-contract=off -DG_RUNTIME_UNIT -c -x c ");
        driver_quote(command, rt_c_path); command.append(" -x none -o "); driver_quote(command, rt_obj_path);
        link_objects.push(' '); driver_quote(link_objects, rt_obj_path);
        temp_files.push(' '); driver_quote(temp_files, rt_obj_path);
        if !same_bytes(rt_c_path, source) { temp_files.push(' '); driver_quote(temp_files, rt_c_path); }
        command.append(" & p"); command.format(pids); command.append("=$!; ");
        pids += 1;
    }
    for unit in 0..units {
        driver_quote(command, cc); command.append(" -std=gnu11"); driver_opt_flag(command, opt);
        command.append(" -fno-strict-aliasing -ffp-contract=off -DG_UNITS="); command.format(units);
        command.append(" -DG_UNIT="); command.format(unit);
        command.append(" -c -x c "); driver_quote(command, source); command.append(" -x none -o ");
        var object: u8[>..] = []; object.append(binary); object.append(".unit"); object.format(unit); object.append(".o");
        driver_quote(command, object);
        link_objects.push(' '); driver_quote(link_objects, object);
        temp_files.push(' '); driver_quote(temp_files, object);
        command.append(" & p"); command.format(pids); command.append("=$!; ");
        pids += 1;
    }
    command.append("s=0; for p in");
    for pi in 0..pids { command.append(" $p"); command.format(pi); }
    command.append("; do wait $p || s=1; done; ");
    if !rt_hit && can_store_rt {
        command.append("[ $s = 0 ] && { cp -f "); driver_quote(command, rt_obj_path);
        command.push(' '); driver_quote(command, cached_rt); command.append(".tmp.$$ && mv -f ");
        driver_quote(command, cached_rt); command.append(".tmp.$$ "); driver_quote(command, cached_rt);
        command.append(" 2>/dev/null || rm -f "); driver_quote(command, cached_rt); command.append(".tmp.$$; }; ");
    }
    command.append("[ $s = 0 ] && "); driver_quote(command, cc);
    command.append(" -std=gnu11"); driver_opt_flag(command, opt);
    if use_lld { command.append(" -fuse-ld=lld"); }
    command.append(link_objects); driver_link_flags(command, false, mac);
    command.append(" -o "); driver_quote(command, binary);
    command.append("; s=$?; rm -f"); command.append(temp_files); command.append("; exit $s");
}
struct DriverCompileTask {
    start: i64, end: i64, bytes: i64, worker: i64 = 0,
}

// The manifest fixes link order, not compile order. Put large misses first
// and give each to the least loaded worker. Each shell advances independently
// so a slow file cannot hold up an entire batch of unrelated compilations.
fn driver_compile_tasks(command: u8[>..]&, commands: const u8[:], tasks: DriverCompileTask[:], jobs: i64) {
    if tasks.len == 0 { return; }
    let workers = min(tasks.len, jobs);
    if workers < tasks.len {
        // At most 64 program units plus the runtime and entry.
        var load: i64[>..] = []; load.resize(workers, 0);
        for i in 0..tasks.len {
            var next = i;
            for k in i + 1..tasks.len { if tasks[k].bytes > tasks[next].bytes { next = k; } }
            let task = tasks[next]; tasks[next] = tasks[i]; tasks[i] = task;
            var worker = 0;
            for k in 1..workers { if load[k] < load[worker] { worker = k; } }
            tasks[i].worker = worker;
            load[worker] += task.bytes;
        }
    }
    for w in 0..workers {
        if workers == tasks.len {
            command.append(commands[tasks[w].start..tasks[w].end]);
        } else {
            command.append("( ");
            var first = true;
            for task in tasks {
                if task.worker != w { continue; }
                if !first { command.append(" && "); }
                command.append(commands[task.start..task.end]);
                first = false;
            }
            command.append(" )");
        }
        command.append(" & p"); command.format(w); command.append("=$!; ");
    }
    command.append("for p in");
    for w in 0..workers { command.append(" $p"); command.format(w); }
    command.append("; do wait $p || s=1; done; ");
}
// Compile content-addressed split C units from `split_dir` with a persistent c-obj/ .o cache.
fn driver_split_dir_build(command: u8[>..]&, cc: const u8[:], split_dir: const u8[:], binary: const u8[:],
                          opt: i64, max_jobs: i64, cache_dir: const u8[:], mac: bool, use_lld: bool) -> bool {
    var mpath: u8[>..] = [];
    mpath.append(split_dir); mpath.append("/manifest.txt");
    var manifest: u8[>..] = [];
    if !read_file(mpath, manifest) || manifest.len == 0 { return false; }

    var cc_resolved: u8[>..] = [];
    var has_sep = false;
    for ch in cc { if ch == '/' { has_sep = true; break; } }
    if has_sep || !driver_find_in_path(cc_resolved, cc, false) { cc_resolved.append(cc); }

    var obj_dir: u8[>..] = [];
    if cache_dir.len > 0 {
        make_dir(cache_dir);
        obj_dir.append(cache_dir);
        if obj_dir[obj_dir.len - 1] != '/' { obj_dir.push('/'); }
        obj_dir.append("c-obj");
    } else {
        var tmp_env: u8[>..] = [];
        if env("TMPDIR", tmp_env) && tmp_env.len > 0 {
            obj_dir.append(tmp_env);
            if obj_dir[obj_dir.len - 1] != '/' { obj_dir.push('/'); }
            obj_dir.append("goosew-c-obj");
        } else {
            obj_dir.append("/tmp/goosew-c-obj");
        }
    }
    let can_store = make_dir(obj_dir);
    let jobs = if max_jobs > 0 { max_jobs } else { hardware_threads() };
    let batch_lim = if jobs < 1 { 1 } else if jobs > 32 { 32 } else { jobs };

    var link_objects: u8[>..] = [];
    var store_cmds: u8[>..] = [];
    var ubytes: u8[>..] = [];
    var key_raw: u8[>..] = [];
    var key_hex: u8[>..] = [];
    var upath: u8[>..] = [];
    var opath: u8[>..] = [];
    var cpath: u8[>..] = [];

    command.append("s=0; ");
    var commands: u8[>..] = []; var tasks: DriverCompileTask[>..] = [];
    var pos: i64 = 0;
    while pos < manifest.len {
        var end = pos;
        while end < manifest.len && manifest[end] != 10 { end++; }
        if end > pos {
            let uname = manifest[pos..end];
            upath.clear(); upath.append(split_dir); upath.push('/'); upath.append(uname);
            ubytes.clear();
            if !read_file(upath, ubytes) { return false; }
            key_raw.clear();
            key_raw.append("GOOSEW_COBJ_V1\n");
            key_raw.append(cc_resolved); key_raw.push('\n');
            key_raw.format(opt); key_raw.push('\n');
            key_raw.append(ubytes);
            key_hex.clear();
            cache_sha256_hex(key_raw, key_hex);
            cpath.clear(); cpath.append(obj_dir); cpath.push('/'); cpath.append(key_hex); cpath.append(".o");
            if driver_has_file(cpath) {
                link_objects.push(' '); driver_quote(link_objects, cpath);
            } else {
                opath.clear(); opath.append(upath); opath.append(".o");
                link_objects.push(' '); driver_quote(link_objects, opath);
                let start = commands.len;
                driver_quote(commands, cc); commands.append(" -std=gnu11"); driver_opt_flag(commands, opt);
                commands.append(" -fno-strict-aliasing -ffp-contract=off -c ");
                driver_quote(commands, upath); commands.append(" -o "); driver_quote(commands, opath);
                tasks.push(DriverCompileTask { start: start, end: commands.len, bytes: ubytes.len });
                if can_store {
                    store_cmds.append("cp -f "); driver_quote(store_cmds, opath);
                    store_cmds.push(' '); driver_quote(store_cmds, cpath); store_cmds.append(".tmp.$$ && mv -f ");
                    driver_quote(store_cmds, cpath); store_cmds.append(".tmp.$$ "); driver_quote(store_cmds, cpath);
                    store_cmds.append(" 2>/dev/null || rm -f "); driver_quote(store_cmds, cpath); store_cmds.append(".tmp.$$; ");
                }
            }
        }
        pos = end + 1;
    }
    driver_compile_tasks(command, commands, tasks, batch_lim);
    if store_cmds.len > 0 {
        command.append("[ $s = 0 ] && { "); command.append(store_cmds); command.append("}; ");
    }
    command.append("[ $s = 0 ] && "); driver_quote(command, cc);
    command.append(" -std=gnu11"); driver_opt_flag(command, opt);
    if use_lld { command.append(" -fuse-ld=lld"); }
    command.append(link_objects); driver_link_flags(command, false, mac);
    command.append(" -o "); driver_quote(command, binary);
    command.append("; s=$?; rm -rf "); driver_quote(command, split_dir); command.append("; exit $s");
    return true;
}
fn driver_exec(command: u8[>..]&, win: bool = false) -> i64 {
    if win {
        // cmd.exe /c strips one leading and one trailing quote when the command starts with '"'.
        var wrapped: u8[>..] = []; wrapped.push('"'); wrapped.append(command); wrapped.push('"'); wrapped.push(0);
        let code = driver_system(wrapped[0]) as i64;
        if code < 0 { return 1; }
        return code;
    }
    command.push(0); let code = driver_system(command[0]) as i64;
    if code < 0 { return 1; }
    if (code & 127) != 0 { return 128 + (code & 127); }
    return (code >> 8) & 255;
}
fn driver_has_file(path: const u8[:]) -> bool {
    return file_exists(path) && !is_dir(path);
}
fn driver_find_in_path(out: u8[>..]&, name: const u8[:], win: bool) -> bool {
    var path_env: u8[>..] = [];
    if !env("PATH", path_env) || path_env.len == 0 { return false; }
    let sep: u8 = if win { ';' } else { ':' };
    let slash: u8 = if win { '\\' } else { '/' };
    var pos: i64 = 0;
    var cand: u8[>..] = [];
    while pos <= path_env.len {
        var end = pos;
        while end < path_env.len && path_env[end] != sep { end += 1; }
        if end > pos {
            cand.clear();
            cand.append(path_env[pos..end]);
            if cand[cand.len - 1] != '/' && cand[cand.len - 1] != '\\' { cand.push(slash); }
            cand.append(name);
            if driver_has_file(cand) { out.append(cand); return true; }
        }
        pos = end + 1;
    }
    return false;
}
fn driver_try_rel(out: u8[>..]&, base: const u8[:], rel: const u8[:]) -> bool {
    if rel.len == 0 { return false; }
    var cand: u8[>..] = [];
    cand.append(base);
    cand.append(rel);
    if driver_has_file(cand) { out.append(cand); return true; }
    return false;
}
fn driver_find_tool(out: u8[>..]&, env_var: const u8[:], name: const u8[:], repo_rel: const u8[:], win: bool) -> bool {
    if env_var.len > 0 && env(env_var, out) && out.len > 0 { return true; }
    out.clear();
    var rdir: u8[>..] = [];
    let has_rdir = resource_dir(rdir);
    if has_rdir {
        if driver_try_rel(out, rdir, name) { return true; }
        if repo_rel.len > 0 {
            var p2: u8[>..] = []; p2.append(rdir); p2.append("../../");
            if driver_try_rel(out, p2, repo_rel) { return true; }
            var p3: u8[>..] = []; p3.append(rdir); p3.append("../../../");
            if driver_try_rel(out, p3, repo_rel) { return true; }
            var p4: u8[>..] = []; p4.append(rdir); p4.append("../../../../");
            if driver_try_rel(out, p4, repo_rel) { return true; }
        }
    }
    var bbin: u8[>..] = []; bbin.append("build/bin/"); bbin.append(name);
    if driver_has_file(bbin) { out.append(bbin); return true; }
    if repo_rel.len > 0 && driver_has_file(repo_rel) { out.append(repo_rel); return true; }
    if driver_find_in_path(out, name, win) { return true; }
    return false;
}
fn driver_quote_exec(command: u8[>..]&, binary: const u8[:], win: bool) {
    if win {
        driver_quote(command, binary, true);
        return;
    }
    var has_sep = false;
    for ch in binary { if ch == '/' { has_sep = true; break; } }
    if !has_sep {
        var exec_path: u8[>..] = []; exec_path.append("./"); exec_path.append(binary);
        driver_quote(command, exec_path);
    } else {
        driver_quote(command, binary);
    }
}
fn driver_find_wtime_aot(out: u8[>..]&, win: bool) -> bool {
    let name: const u8[:] = if win { "wtime-aot.exe" } else { "wtime-aot" };
    let rel: const u8[:] = if win { "../wtime/build/wtime-aot.exe" } else { "../wtime/build/wtime-aot" };
    return driver_find_tool(out, "WTIME_AOT_BIN", name, rel, win);
}
fn driver_find_wtime_goose(out: u8[>..]&, win: bool) -> bool {
    let name: const u8[:] = if win { "wtime-goose.exe" } else { "wtime-goose" };
    let rel: const u8[:] = if win { "../wtime/build/wtime-goose.exe" } else { "../wtime/build/wtime-goose.host.elf" };
    if driver_find_tool(out, "WTIME_GOOSE_BIN", name, rel, win) { return true; }
    if !win && driver_find_tool(out, "", "wtime-goose.elf", "../wtime/build/wtime-goose.elf", false) { return true; }
    return false;
}
fn driver_aot_append_flags(command: u8[>..]&, target: i64, optimization: i64, jobs: i64) {
    if target == 3 { command.append(" --backend aarch64 "); } else { command.append(" --backend x64 "); }
    if optimization == 0 && target == 2 { command.append("--baseline "); }
    else if optimization == 1 { command.append("--opt-size "); }
    if jobs > 0 { command.append("--jobs "); command.format(jobs); command.push(' '); }
}
fn driver_try_runner(command: u8[>..]&, kind: i64, wasm_out: const u8[:], win: bool) -> bool {
    var tool: u8[>..] = [];
    if kind == 1 || kind == 2 {
        if !driver_find_tool(tool, "", "goose-wasmtime", "host/rust/target/release/goose-wasmtime", win) { return false; }
        driver_quote(command, tool, win);
        if kind == 2 { command.append(" --fast-jit"); }
    } else if kind == 5 {
        if !driver_find_wtime_goose(tool, win) { return false; }
        driver_quote(command, tool, win);
    } else {
        if !driver_find_tool(tool, "", "run_wasm.mjs", "scripts/run_wasm.mjs", win) { return false; }
        driver_quote(command, "node", win); command.push(' '); driver_quote(command, tool, win);
    }
    command.push(' '); driver_quote(command, wasm_out, win);
    return true;
}
fn driver_run_wasm_aot(o: const DriverOptions&, wasm_out: const u8[:], cache_dir: const u8[:], fast: bool, win: bool) -> i64 {
    var aot_bin: u8[>..] = [];
    if !driver_find_wtime_aot(aot_bin, win) { return -1; }
    var tmp_elf: u8[>..] = [];
    tmp_elf.append(wasm_out);
    tmp_elf.append(if win { ".aot.exe" } else { ".aot.bin" });
    var aot_cache_dir: u8[>..] = [];
    var cached_elf: u8[>..] = [];
    var can_cache = false;
    if cache_dir.len > 0 {
        var wasm_bytes: u8[>..] = [];
        var bin_bytes: u8[>..] = [];
        if read_file(wasm_out, wasm_bytes) && wasm_bytes.len > 0 {
            var bin_ok = read_file(aot_bin, bin_bytes) && bin_bytes.len > 0;
            if !bin_ok {
                var resolved_bin: u8[>..] = [];
                if driver_find_in_path(resolved_bin, aot_bin, win) {
                    bin_bytes.clear();
                    bin_ok = read_file(resolved_bin, bin_bytes) && bin_bytes.len > 0;
                }
            }
            if bin_ok {
                var bin_hex: u8[>..] = []; cache_sponge_hex(bin_bytes, bin_hex);
                let opt_tag: i64 = if fast { 0 } else { 2 };
                driver_aot_cache_path(cache_dir, bin_hex, opt_tag, 20, wasm_bytes, win, aot_cache_dir, cached_elf);
                can_cache = true;
                if driver_has_file(cached_elf) && driver_aot_cache_copy(cached_elf, tmp_elf, true, win) {
                    let rc = driver_run_aot(o, tmp_elf, win);
                    delete_file(tmp_elf);
                    return rc;
                }
            }
        }
    }
    var cmd: u8[>..] = [];
    driver_quote(cmd, aot_bin, win);
    if fast { cmd.append(" --baseline "); } else { cmd.push(' '); }
    if o.jobs > 0 { cmd.append("--jobs "); cmd.format(o.jobs); cmd.push(' '); }
    driver_quote(cmd, wasm_out, win);
    cmd.append(" -o ");
    driver_quote(cmd, tmp_elf, win);
    let bcode = driver_exec(cmd, win);
    if bcode != 0 { delete_file(tmp_elf); return bcode; }
    if can_cache {
        make_dir(cache_dir);
        if make_dir(aot_cache_dir) { driver_aot_cache_copy(tmp_elf, cached_elf, false, win); }
    }
    let rcode = driver_run_aot(o, tmp_elf, win);
    delete_file(tmp_elf);
    return rcode;
}
fn driver_run_wasm(o: const DriverOptions&, wasm_out: const u8[:], cache_dir: const u8[:], win: bool) -> i64 {
    var command: u8[>..] = [];
    if o.runner == 3 || o.runner == 4 {
        let rc = driver_run_wasm_aot(o, wasm_out, cache_dir, o.runner == 4, win);
        if rc >= 0 { return rc; }
        driver_error("wtime-aot not found for --runner wtime-aot|wtime-aot-fast; install wtime-aot, set WTIME_AOT_BIN, or place it on PATH");
        return 1;
    }
    if o.runner > 0 {
        if !driver_try_runner(command, o.runner, wasm_out, win) {
            if o.runner <= 2 { driver_error("goose-wasmtime not found for --runner wasmtime|winch; build host/rust or place goose-wasmtime on PATH"); }
            else if o.runner == 5 { driver_error("wtime-goose not found for --runner wtime; install wtime-goose, set WTIME_GOOSE_BIN, or place it on PATH"); }
            else { driver_error("scripts/run_wasm.mjs not found for --runner node"); }
            return 1;
        }
    } else {
        var host: u8[>..] = [];
        if env("GOOSE_WASM_HOST", host) && host.len > 0 {
            driver_quote(command, host, win); command.push(' '); driver_quote(command, wasm_out, win);
        } else {
            var found = false;
            for kind in [1, 3, 5, 6] {
                if kind == 3 {
                    let rc = driver_run_wasm_aot(o, wasm_out, cache_dir, false, win);
                    if rc >= 0 { return rc; }
                    continue;
                }
                if driver_try_runner(command, kind, wasm_out, win) { found = true; break; }
            }
            if !found {
                driver_error("no Wasm runner found for --run; set GOOSE_WASM_HOST, pass --runner, or pass --target c --run");
                return 1;
            }
        }
    }
    return driver_exec(command, win);
}
fn driver_aot_cache_copy(src: const u8[:], dst: const u8[:], make_exec: bool, win: bool) -> bool {
    if win {
        var bytes: u8[>..] = [];
        return read_file(src, bytes) && bytes.len > 0 && write_file_atomic(dst, bytes);
    }
    var cmd: u8[>..] = [];
    cmd.append("cp -f "); driver_quote(cmd, src);
    cmd.push(' '); driver_quote(cmd, dst); cmd.append(".tmp.$$ && ");
    if make_exec { cmd.append("chmod +x "); driver_quote(cmd, dst); cmd.append(".tmp.$$ && "); }
    cmd.append("mv -f "); driver_quote(cmd, dst); cmd.append(".tmp.$$ "); driver_quote(cmd, dst);
    cmd.append(" || { s=$?; rm -f "); driver_quote(cmd, dst); cmd.append(".tmp.$$; exit $s; }");
    return driver_exec(cmd, false) == 0;
}
fn driver_aot_cache_path(cache_dir: const u8[:], tag: const u8[:], opt: i64, target: i64, wasm_bytes: const u8[:], win: bool, aot_cache_dir: u8[>..]&, cached_elf: u8[>..]&) {
    var wasm_hex: u8[>..] = []; cache_sponge_hex(wasm_bytes, wasm_hex);
    var key_raw: u8[>..] = [];
    key_raw.append("GOOSEW_AOT_ELF_V2\n");
    key_raw.append(tag); key_raw.push('\n');
    key_raw.format(opt); key_raw.push('\n');
    key_raw.format(target); key_raw.push('\n');
    key_raw.append(wasm_hex);
    var elf_hex: u8[>..] = []; cache_sha256_hex(key_raw, elf_hex);
    aot_cache_dir.clear();
    aot_cache_dir.append(cache_dir);
    if aot_cache_dir[aot_cache_dir.len - 1] != '/' && (!win || aot_cache_dir[aot_cache_dir.len - 1] != '\\') {
        aot_cache_dir.push('/');
    }
    aot_cache_dir.append("aot-elf");
    cached_elf.clear();
    cached_elf.append(aot_cache_dir); cached_elf.push('/'); cached_elf.append(elf_hex);
    if win { cached_elf.append(".exe"); } else { cached_elf.append(".bin"); }
}
fn driver_aot_build(o: const DriverOptions&, wasm_bytes_in: const u8[:], aot_wasm_path: const u8[:], output_path: const u8[:], cache_dir: const u8[:], win: bool) -> i64 {
    var loaded_wasm: u8[>..] = [];
    if wasm_bytes_in.len == 0 && aot_wasm_path.len > 0 {
        read_file(aot_wasm_path, loaded_wasm);
    }
    let wasm_bytes: const u8[:] = if wasm_bytes_in.len > 0 { wasm_bytes_in } else { loaded_wasm[..] };
    var aot_bin: u8[>..] = [];
    if !driver_find_wtime_aot(aot_bin, win) {
        if wasm_bytes_in.len == 0 && aot_wasm_path.len > 0 { delete_file(aot_wasm_path); }
        driver_error("wtime-aot not found; install wtime-aot, set WTIME_AOT_BIN, or place it beside goosew");
        return 1;
    }
    var aot_cache_dir: u8[>..] = [];
    var cached_elf: u8[>..] = [];
    var can_cache_elf = false;
    if cache_dir.len > 0 && wasm_bytes.len > 0 {
        var bin_bytes: u8[>..] = [];
        var bin_ok = read_file(aot_bin, bin_bytes) && bin_bytes.len > 0;
        if !bin_ok {
            var resolved_bin: u8[>..] = [];
            if driver_find_in_path(resolved_bin, aot_bin, win) {
                bin_bytes.clear();
                bin_ok = read_file(resolved_bin, bin_bytes) && bin_bytes.len > 0;
            }
        }
        if bin_ok {
            var bin_hex: u8[>..] = []; cache_sponge_hex(bin_bytes, bin_hex);
            driver_aot_cache_path(cache_dir, bin_hex, o.optimization, o.target, wasm_bytes, win, aot_cache_dir, cached_elf);
            can_cache_elf = true;
            if driver_has_file(cached_elf) && driver_aot_cache_copy(cached_elf, output_path, true, win) {
                if wasm_bytes_in.len == 0 && aot_wasm_path.len > 0 { delete_file(aot_wasm_path); }
                return 0;
            }
        }
    }
    if wasm_bytes_in.len > 0 && !write_file(aot_wasm_path, wasm_bytes_in) {
        driver_error("cannot write temporary Wasm output");
        return 1;
    }
    var aot_cmd: u8[>..] = [];
    driver_quote(aot_cmd, aot_bin, win);
    driver_aot_append_flags(aot_cmd, o.target, o.optimization, o.jobs);
    driver_quote(aot_cmd, aot_wasm_path, win);
    aot_cmd.append(" -o ");
    driver_quote(aot_cmd, output_path, win);
    let code = driver_exec(aot_cmd, win);
    delete_file(aot_wasm_path);
    if code == 0 && can_cache_elf {
        make_dir(cache_dir);
        if make_dir(aot_cache_dir) { driver_aot_cache_copy(output_path, cached_elf, false, win); }
    }
    return code;
}
fn driver_run_aot(o: const DriverOptions&, output_path: const u8[:], win: bool) -> i64 {
    var command: u8[>..] = [];
    driver_quote_exec(command, output_path, win);
    command.append(" --allow-files .");
    if o.memory64 && o.maximum_pages > 65536 {
        command.append(" --memory-limit-pages ");
        command.format(o.maximum_pages);
    }
    return driver_exec(command, win);
}
// The command that makes a program to run of the C in `source`, whose text is `output`.
fn driver_run_build(command: u8[>..]&, o: const DriverOptions&, cc: const u8[:], source: const u8[:], binary: const u8[:], output: const u8[:], cache: const u8[:], win: bool, mac: bool) {
    let use_lld = driver_use_lld(cc, win, mac);
    let runtime_end = if win { -1 } else { driver_find_runtime_end(output) };
    if runtime_end >= 0 {
        var units = driver_units(output);
        if units < 1 { units = 1; }
        driver_split_build(command, cc, source, binary, output, runtime_end, units, o.optimization, cache, mac, use_lld);
        return;
    }
    driver_quote(command, cc, win);
    command.append(" -std=gnu11"); driver_opt_flag(command, o.optimization);
    command.append(" -fno-strict-aliasing -ffp-contract=off");
    if use_lld { command.append(" -fuse-ld=lld"); }
    command.append(" -x c ");
    driver_quote(command, source, win);
    command.append(" -x none");
    driver_link_flags(command, win, mac); command.append(" -o "); driver_quote(command, binary, win);
}
// Makes a shared library of the C in `source` and deletes that.
fn driver_shared_build(o: const DriverOptions&, cc: const u8[:], source: const u8[:], output: const u8[:], win: bool, mac: bool) -> i64 {
    var command: u8[>..] = []; driver_quote(command, cc, win);
    command.append(" -std=gnu11"); driver_opt_flag(command, o.optimization);
    command.append(" -fno-strict-aliasing -ffp-contract=off -shared ");
    if driver_use_lld(cc, win, mac) { command.append("-fuse-ld=lld "); }
    if !win { command.append("-fPIC "); }
    if mac {
        var base_start = 0; for byte, i in output { if byte == '/' { base_start = i + 1; } }
        var install_arg: u8[>..] = []; install_arg.append("-Wl,-install_name,@rpath/"); install_arg.append(output[base_start..]);
        driver_quote(command, install_arg, win); command.push(' ');
    }
    command.append("-x c "); driver_quote(command, source, win); command.append(" -x none");
    driver_link_flags(command, win, mac); command.append(" -o "); driver_quote(command, output, win);
    let code = driver_exec(command, win); delete_file(source); return code;
}
fn driver_output(out: u8[>..]&, arguments: u8[:][:], o: const DriverOptions&) {
    if o.output_arg >= 0 { out.append(arguments[o.output_arg]); }
    if out.len == 0 { out.append(if o.target == 0 { "out.wasm" } else if o.target == 1 { "out.c" } else { "out" }); }
}
fn driver_cache_dir(out: u8[>..]&, arguments: u8[:][:], o: const DriverOptions&) {
    if o.cache_dir_arg < 0 { return; } let given = arguments[o.cache_dir_arg];
    out.append(if o.cache_dir_eq { given[12..] } else { given });
}
fn driver_run_output(arguments: u8[:][:], o: const DriverOptions&, output: const u8[:], win: bool) -> i64 {
    if o.target == 2 || o.target == 3 { return driver_run_aot(o, output, win); }
    var cache: u8[>..] = []; driver_cache_dir(cache, arguments, o);
    return driver_run_wasm(o, output, cache, win);
}
// What gosling does: whole programs to C, or to Wasm with one memory.
fn driver_gosling_fits(arguments: u8[:][:], o: const DriverOptions&) -> bool {
    if o.compiler < COMPILER_GOSLING || o.source_arg < 0 || o.parse || o.tokens || o.dump || o.dump_ir { return false; }
    if o.wasm_word_views || o.unchecked_indices || o.region_stats || o.profile_arg >= 0 || o.worker_arrays || o.wasm_portable_opt || o.wasm_mm_count_set || o.wasm_custom_page_sizes { return false; }
    if o.c_split_dir_arg >= 0 { return false; }
    return true;
}
fn driver_gosling_memory(c: u8[>..]&, o: const DriverOptions&) {
    // A limit of at most 4 GiB says little about sparse stacks, which go beyond it.
    // gosling divides the memory among the arrays, so it takes 16 GiB where 4 are allowed.
    // More than 16 GiB is never for V8, so there it takes four times as much, up to the
    // 512 GiB that wtime-aot gives a program.
    if !o.memory64 { c.append(" --memory32"); }
    // wtime-aot gives an ARM64 program at most 64 GiB.
    if o.target == 3 && o.memory64 && (!o.maximum_set || o.maximum_pages > 262144) { c.append(" --max-pages 1048576"); }
    else if o.maximum_set && (o.maximum_pages > 65536 || !o.wasm_sparse_stacks && (o.maximum_pages < 65536 || !o.memory64)) {
        c.append(" --max-pages "); c.format(if o.maximum_pages > 262144 { max(o.maximum_pages, min(o.maximum_pages * 4, 1 << 23)) } else { o.maximum_pages });
        // Without a limit of V8 to keep, the size that each array is to have holds.
        if o.maximum_pages > 262144 && o.wasm_sparse_stacks && o.wasm_stack_reserve != 67108864 { c.append(" --stack-reserve "); c.format(o.wasm_stack_reserve); }
    }
    else {
        let reserved = o.wasm_sparse_stacks && o.wasm_stack_reserve != 67108864;
        if reserved { c.append(" --stack-reserve "); c.format(o.wasm_stack_reserve); }
        // The most that V8 takes, which has room for 32 arrays of 256 MiB. Who allows
        // 4 GiB gets a module for it too, and not one of 64 GiB that V8 refuses.
        if o.target == 0 && o.memory64 && (o.maximum_set || !o.bundled_host && (!reserved || o.wasm_stack_reserve <= 268435456)) { c.append(" --max-pages 262144"); }
    }
    if o.target == 0 && o.memory64 && !o.bundled_host { c.append(" --grow"); }
}
fn driver_gosling_c(c: u8[>..]&, arguments: u8[:][:], o: const DriverOptions&, library: bool, win: bool) {
    c.append(" --c"); if o.stack_reserve > 0 { c.append(" --stack-reserve "); c.format(o.stack_reserve); }
    if o.shared || o.library || o.header_arg >= 0 { c.append(" --host"); }
    if o.header_arg >= 0 { c.append(" --header "); driver_quote(c, arguments[o.header_arg], win); if !o.standalone && !library { c.append(" --own-runtime"); } }
    if o.emit_runtime_arg >= 0 { c.append(" --emit-runtime "); driver_quote(c, arguments[o.emit_runtime_arg], win); }
}
fn driver_binary(out: u8[>..]&, source: const u8[:], win: bool) { out.append(source); out.append(if win { ".exe" } else { ".bin" }); }
// What is left to do once there is C: a shared library, or a run.
fn driver_gosling_native(arguments: u8[:][:], o: const DriverOptions&, source: const u8[:], output: const u8[:], library: bool, win: bool) -> i64 {
    let mac = driver_is_macos(win); var cc: u8[>..] = [];
    if o.cc_arg >= 0 { cc.append(arguments[o.cc_arg]); } else { env("CC", cc); } if cc.len == 0 { cc.append(if win { "clang" } else { "cc" }); }
    if library { return driver_shared_build(o, cc, source, output, win, mac); }
    if !o.run || o.shared { return 0; }
    var text: u8[>..] = []; if !read_file(source, text) { driver_error("cannot read the C output"); return 1; }
    var binary: u8[>..] = []; driver_binary(binary, source, win);
    var cache: u8[>..] = []; driver_cache_dir(cache, arguments, o);
    var command: u8[>..] = []; driver_run_build(command, o, cc, source, binary, text, cache, win, mac);
    let built = driver_exec(command, win); if built != 0 { return built; }
    command.clear(); driver_quote_exec(command, binary, win); return driver_exec(command, win);
}
// Compiles with gosling in a process of its own. gosling is linked into this
// program, which is gosling when its first argument is --gosling: see
// gosling/native.c. Returns -1 if this compiler has to do it. It writes the
// names of all files that it looked at to `inputs`.
fn driver_gosling(arguments: u8[:][:], o: const DriverOptions&, inputs: const u8[:] = "") -> i64 {
    let win = driver_is_windows(); let only = o.compiler == COMPILER_GOSLING_ONLY;
    var tool: u8[>..] = [];
    if !(env("GOOSEW_GOSLING", tool) && tool.len > 0) {
        if only { driver_error("this goosew was built without gosling"); return 1; }
        return -1;
    }
    var output: u8[>..] = []; driver_output(output, arguments, o); let is_aot = o.target == 2 || o.target == 3;
    let library_of_c = o.target == 1 && o.shared && !ends_with(output, ".c");
    var module: u8[>..] = []; module.append(output); if is_aot { module.append(".goose.wasm"); } else if library_of_c { module.append(".goose.c"); }
    var library: u8[>..] = [];
    if o.stdlib_arg >= 0 { library.append(arguments[o.stdlib_arg]); } else if !env("GOOSE_STDLIB", library) { resource_dir(library); library.append("stdlib"); }
    var c: u8[>..] = []; driver_quote(c, tool, win); c.append(" --gosling "); driver_quote(c, arguments[o.source_arg], win);
    c.append(" --stdlib "); driver_quote(c, library, win); c.append(" -o "); driver_quote(c, module, win);
    c.append(" --jobs "); c.format(if o.jobs > 0 { o.jobs } else { min(gp_effective_jobs(0), 8) });
    // What is made from the module later must not replace anything that is read either.
    if module.len > output.len { c.append(" --final "); driver_quote(c, output, win); }
    if o.target == 1 && o.run && !library_of_c { var binary: u8[>..] = []; driver_binary(binary, module, win); c.append(" --program "); driver_quote(c, binary, win); }
    if o.library { c.append(" --library"); }
    if o.check { c.append(" --check"); }
    if o.debug { c.append(" --debug"); }
    if o.wasm_names { c.append(" --names"); }
    if o.target == 1 { driver_gosling_c(c, arguments, o, library_of_c, win); } else { driver_gosling_memory(c, o); }
    if o.stats_arg >= 0 { c.append(" --wasm-stats "); driver_quote(c, arguments[o.stats_arg], win); }
    if o.dependencies_arg >= 0 { c.append(" --wasm-deps "); driver_quote(c, arguments[o.dependencies_arg], win); }
    if o.wasm_debug_map { c.append(" --stops"); }
    if o.error_format == 1 { c.append(" --json"); }
    if driver_use_color(o) { c.append(" --color"); }
    if inputs.len > 0 { c.append(" --inputs "); driver_quote(c, inputs, win); }
    var code = driver_exec(c, win);
    // A `let` is written through a reference: once more with each of them a variable (gosling/share.goose).
    if code == 11 { if !win { c.pop(); } c.append(" --lets-move"); code = driver_exec(c, win); }
    // A program with errors gives 1. Otherwise gosling itself has one, and this compiler can help.
    if code != 0 { if only || code == 1 || code == 2 { return code; } write_stderr("goosew: gosling stopped, so the older compiler does this\n"); return -1; }
    if o.check { return 0; }
    if o.target == 1 { return driver_gosling_native(arguments, o, module, output, library_of_c, win); }
    if is_aot {
        var cache: u8[>..] = []; driver_cache_dir(cache, arguments, o);
        let built = driver_aot_build(o, "", module, output, cache, win); if built != 0 { return built; }
    }
    if !o.run { return 0; }
    return driver_run_output(arguments, o, output, win);
}
fn driver_until_zero(text: const u8[:], from: i64) -> i64 { var at = from; while text[at] != 0 { at++; } return at; }
// The sum of a file's bytes as gosling writes it (gosling/share.goose), 0 for none.
fn driver_sum(there: bool, bytes: const u8[:]) -> u64 {
    if !there { return 0; } var sum: u64 = 1; for b in bytes { sum = (sum ^ b) * 1099511628211; } return sum;
}
// Builds again each time a file changes that the build read or looked for.
fn driver_gosling_watch(arguments: u8[:][:], o: const DriverOptions&) -> i64 {
    var inputs: u8[>..] = []; driver_output(inputs, arguments, o); inputs.append(".inputs"); var paths: u8[>..] = [];
    var probes: i32[>..] = []; var bytes: u8[>..] = []; var starts: i64[>..] = []; var lengths: i64[>..] = [];
    loop {
        let code = driver_gosling(arguments, o, inputs); paths.clear(); let known = read_file(inputs, paths); delete_file(inputs);
        if code < 0 || !known { return if code < 0 { 1 } else { code }; }
        watch_probes.clear(); watch_probe_bytes.clear(); var at = 0; var changed = false; var text: u8[>..] = []; var sum: u8[>..] = [];
        while at < paths.len {
            let end = driver_until_zero(paths, at); let last = driver_until_zero(paths, end + 1); text.clear(); let there = read_file(paths[at..end], text);
            // It can have changed already, while the build ran.
            sum.clear(); sum.format(driver_sum(there, text)); if !same_bytes(sum, paths[end + 1..last]) { changed = true; }
            watch_note(paths[at..end], 0, there, text); at = last + 1;
        }
        let events = watch_arm_probes(probes, bytes, starts, lengths); if changed || probes.len > 0 { continue; }
        write_stderr("goosew: watching for changes\n"); watch_wait_dirty(events, probes, bytes, starts, lengths);
    }
}
let GOOSE_TO_WASM_VERSION = "v2026.6-40";
fn driver_help() {
    write_stdout("goose-to-wasm "); write_stdout(GOOSE_TO_WASM_VERSION); write_stdout(" — fast Goose compiler (direct WebAssembly, wtime-aot & native C)\nUsage: goosew source.goose [--target wasm-direct|aot-x64|aot-aarch64|native|c] -o output [-O0|-O1|-O2]\n       goosew fmt|lsp [arguments...]  Use the upstream formatter or language server.\n       goosew guide [topic|--cheatsheet|--list]\n  --check --parse --tokens --dump --debug --stdlib DIR --wasm-stats FILE --wasm-deps FILE\n  --watch                   Rebuild after a source, import or embedded file changes.\n  --daemon, --no-daemon     Use/auto-start or bypass the local resident daemon (GOOSEW_DAEMON=1|0).\n  --daemon-status           Print status of the local resident daemon.\n  --daemon-stop             Stop the local resident daemon.\n  --cache-dir DIR           Content-addressed incremental build cache directory.\n  --jobs N|auto, -j N       Worker thread count for parallel compilation (default auto).\n  --error-format text|json  Diagnostic output format (default text).\n  --color auto|always|never Colorize text diagnostics (default auto; respects NO_COLOR).\n  --emit-runtime FILE  Write the standalone native C runtime unit and exit.\n  --c-split-dir DIR    Emit content-addressed split C units into DIR (with --c-units N).\n  --header FILE        Emit a C host header (goose_init, goose_exit, exports) and separate-runtime C.\n  --shared             Build or emit a C shared library with exported symbols.\n  --standalone         Embed the native C runtime even when emitting with --header.\n  --wasm-memory64      Target WebAssembly memory64.\n  --portable, --wasm-portable, --wasm-multi-memory\n                       Keep pooled data stacks in separate memories. The default is one\n                       memory. It also needs separate ones, which are slower, when\n                       --wasm-max-pages leaves too little room for every stack.\n  --wasm-multi-memory-count N  Cap pooled data-stack banks (1..4096, default 96).\n  --wasm-custom-page-sizes     Use 1-byte pages (pagesize 1) for data-stack banks (Wasmtime 50).\n  --wasm-sparse-stacks Give each Wasm64 data stack its own sparse stride, static region metadata, and OS trim_memory() (implies --wasm-memory64; default for aot-x64/aot-aarch64 --wasm-memory64).\n  --wasm-stack-reserve SIZE  Virtual stride per sparse Wasm64 data stack (default 64M; requires --wasm-sparse-stacks).\n  --wasm-word-reserve SIZE   Larger stride for the first array with --wasm-word-views.\n  --wasm-fixed-regions Use legacy fixed-partition single linear memory.\n  --wasm-outline       Share Wasm helpers for region setup and memory growth.\n  --wasm-bundled-host  Target the bundled host implementations for recognized imports.\n  --wasm-word-views         A global array named X_in_Y, where Y is a global u32[>..] array, holds no data:\n                            X_in_Y[i] is the value that starts at word i of Y. Needs sparse stacks of at\n                            least 256M (128M with --wasm-word-reserve) and -O2.\n  --wasm-debug-map          Emit wtime debugger probes and a source map (-O0 wasm-direct).\n  --wasm-names              Name functions in a Wasm name section, for profilers.\n  --unsafe-no-index-checks     Wasm: drop array and slice index checks. A bad index reads or overwrites other data.\n  --reachable-program  Check only functions a root reaches, and the signatures of the rest.\n  --expansion-node-limit N  Total const for expansion size (default 100000).\n  --stack-reserve SIZE  Address space reserved per data stack in a native program, from 64K to 256T\n                        with a K, M, G or T suffix (default 2G).\n  --runner MODE        Wasm runner for --run: auto, wasmtime, winch, wtime-aot, wtime-aot-fast, wtime, node.\n  --compiler classic|gosling|gosling-only\n                       What makes the Wasm (default gosling; also GOOSEW_COMPILER): gosling, and the\n                       older compiler for what gosling can't compile, or only one of them.\n  --run                Build & run native C, run wtime-aot executable, or execute Wasm with --runner.\n  guide [topic]        Print Goose language & goosew CLI cheatsheet (--cheatsheet, --list).\n  --version            Print compiler version.\n");
}
fn gp_editor_tool() -> i64 { driver_error("editor tools require the native compiler"); return 2; }
fn driver_daemon_sock(arguments: u8[:][:], o: const DriverOptions&) -> const u8[:] {
    if o.daemon_sock_arg < 0 { return ""; }
    let raw = arguments[o.daemon_sock_arg];
    if o.daemon_sock_eq { return raw[14..]; }
    return raw;
}
fn driver_sig_arg(out: u8[>..]&, arguments: u8[:][:], idx: i64, strip_prefix: i64 = 0) {
    if idx >= 0 && idx < arguments.len {
        let a = arguments[idx];
        if strip_prefix > 0 && strip_prefix <= a.len { out.append(a[strip_prefix..]); }
        else { out.append(a); }
    }
    out.push(0);
}
fn driver_build_session_sig(out: u8[>..]&, arguments: u8[:][:], o: const DriverOptions&,
                            cwd: const u8[:], env_blob: const u8[:]) {
    out.clear();
    out.append(cwd); out.push(0);
    out.format(env_blob.len); out.push(':'); out.append(env_blob); out.push(0);
    out.format(o.target); out.push(','); out.format(o.optimization); out.push(',');
    out.format(o.jobs); out.push(','); out.format(o.initial_pages); out.push(',');
    out.format(o.maximum_pages); out.push(','); out.format(o.expansion_limit); out.push(',');
    out.format(o.stack_reserve); out.push(','); out.format(o.error_format); out.push(',');
    out.format(o.color); out.push(','); out.format(o.c_units); out.push(',');
    out.push(if o.memory64 { '1' } else { '0' });
    out.push(if o.check { '1' } else { '0' });
    out.push(if o.parse { '1' } else { '0' });
    out.push(if o.tokens { '1' } else { '0' });
    out.push(if o.dump { '1' } else { '0' });
    out.push(if o.dump_ir { '1' } else { '0' });
    out.push(if o.debug { '1' } else { '0' });
    out.push(if o.library { '1' } else { '0' });
    out.push(if o.shared { '1' } else { '0' });
    out.push(if o.standalone { '1' } else { '0' });
    out.push(if o.reachable_program { '1' } else { '0' });
    out.push(if o.wasm_outline { '1' } else { '0' });
    out.push(if o.region_stats { '1' } else { '0' });
    out.push(if o.bundled_host { '1' } else { '0' });
    out.push(if o.unchecked_indices { '1' } else { '0' });
    out.push(if o.wasm_debug_map { '1' } else { '0' });
    out.push(if o.wasm_names { '1' } else { '0' });
    out.push(if o.wasm_word_views { '1' } else { '0' });
    out.push(if o.worker_arrays { '1' } else { '0' });
    out.push(if o.wasm_sparse_stacks { '1' } else { '0' });
    if o.wasm_sparse_stacks { out.push(','); out.format(o.wasm_stack_reserve); }
    if o.wasm_word_reserve > 0 { out.push(','); out.format(o.wasm_word_reserve); }
    out.push(if o.wasm_multi_memory { '1' } else { '0' });
    out.push(if o.wasm_flat_pool { '1' } else { '0' });
    out.push(if o.wasm_custom_page_sizes { '1' } else { '0' });
    out.format(o.wasm_multi_memory_count);
    out.push(0);
    driver_sig_arg(out, arguments, o.source_arg);
    driver_sig_arg(out, arguments, o.output_arg);
    driver_sig_arg(out, arguments, o.stdlib_arg);
    driver_sig_arg(out, arguments, o.stats_arg);
    driver_sig_arg(out, arguments, o.dependencies_arg);
    driver_sig_arg(out, arguments, o.cc_arg);
    driver_sig_arg(out, arguments, o.profile_arg);
    driver_sig_arg(out, arguments, o.emit_runtime_arg);
    driver_sig_arg(out, arguments, o.header_arg);
    driver_sig_arg(out, arguments, o.c_split_dir_arg);
    driver_sig_arg(out, arguments, o.cache_dir_arg, if o.cache_dir_eq { 12 } else { 0 });
}
fn driver_main() -> i64 {
    // Copy argv out of stdlib's global argv_text buffer so driver_build cannot invalidate it.
    var arg_bytes: u8[>..] = [];
    var arg_starts: i64[>..] = [];
    var arg_ends: i64[>..] = [];
    {
        let raw_args = args();
        for a in raw_args {
            arg_starts.push(arg_bytes.len);
            arg_bytes.append(a);
            arg_ends.push(arg_bytes.len);
        }
    }
    var arg_list: u8[:][>..] = [];
    for i in 0..arg_starts.len {
        arg_list.push(arg_bytes[arg_starts[i]..arg_ends[i]]);
    }
    let arguments: u8[:][:] = arg_list;
    if arguments.len >= 2 && (same_bytes(arguments[1], "fmt") || same_bytes(arguments[1], "format") || same_bytes(arguments[1], "lsp")) { return gp_editor_tool(); }
    if arguments.len >= 2 && same_bytes(arguments[1], "guide") {
        return driver_guide(GOOSE_TO_WASM_VERSION, arguments);
    }
    var o = DriverOptions {}; driver_options(o, arguments);
    if o.help { driver_help(); return 0; }
    if o.version { write_stdout("goose-to-wasm "); write_stdout(GOOSE_TO_WASM_VERSION); write_stdout(" (Goose v2026.6)\n"); return 0; }
    if o.bad { return 2; }
    if o.daemon_status {
        let rc = gp_daemon_client(1, driver_daemon_sock(arguments, o), "");
        if rc < 0 { driver_error("daemon requires the native Linux compiler"); return 2; }
        return rc;
    }
    if o.daemon_stop {
        let rc = gp_daemon_client(2, driver_daemon_sock(arguments, o), "");
        if rc < 0 { return 0; }
        return rc;
    }
    if o.daemon_serve_arg >= 0 {
        watch_active = true;
        return driver_run_session(arguments, o, true, arguments[o.daemon_serve_arg]);
    }
    if o.emit_runtime_arg >= 0 && o.source_arg < 0 {
        var runtime_out: u8[>..] = [];
        generate_c_runtime(runtime_out);
        if !write_file(arguments[o.emit_runtime_arg], runtime_out) { driver_error("cannot write runtime output"); return 1; }
        return 0;
    }
    if o.source_arg < 0 { driver_help(); return 2; }
    var use_daemon = o.daemon;
    if !use_daemon && !o.no_daemon {
        var dm_env: u8[>..] = [];
        if env("GOOSEW_DAEMON", dm_env) && (same_bytes(dm_env, "1") || same_bytes(dm_env, "true")) {
            use_daemon = true;
        }
    }
    // gosling has nothing to remember between builds, so it needs no daemon.
    if driver_gosling_fits(arguments, o) {
        let code = if o.watch { driver_gosling_watch(arguments, o) } else { driver_gosling(arguments, o) }; if code >= 0 { return code; }
    } else if o.compiler == COMPILER_GOSLING_ONLY { driver_error("gosling doesn't have one of these options"); return 2; }
    if use_daemon && !o.watch && !(o.target == 1 && o.run) {
        var argv_blob: u8[>..] = [];
        var ai: i64 = 0;
        while ai < arguments.len {
            let a = arguments[ai];
            if ai > 0 {
                if same_bytes(a, "--daemon") || same_bytes(a, "--no-daemon") || same_bytes(a, "--run") { ai += 1; continue; }
                if same_bytes(a, "--daemon-sock") { ai += 2; continue; }
                if starts_with(a, "--daemon-sock=") { ai += 1; continue; }
            }
            argv_blob.append(a);
            argv_blob.push(0);
            ai += 1;
        }
        let drc = gp_daemon_client(0, driver_daemon_sock(arguments, o), argv_blob[..]);
        if drc >= 0 {
            if drc == 0 && o.run {
                var out_path: u8[>..] = []; driver_output(out_path, arguments, o);
                return driver_run_output(arguments, o, out_path, driver_is_windows());
            }
            return drc;
        }
    }
    watch_active = o.watch;
    return driver_run_session(arguments, o);
}
// The options that decide what optimization and code generation make. Every
// copy of the program that a worker compiles needs the same ones.
fn driver_code_options(p: Program&, o: const DriverOptions&) {
    p.optimization = o.optimization; p.debug = o.debug; p.library = o.library;
    p.reachable_program = o.reachable_program; p.expansion_limit = o.expansion_limit; p.stack_reserve = o.stack_reserve;
    if o.target == 1 { p.pointer_bytes = 8; }
    else if o.memory64 { p.pointer_bytes = 8; p.wide = true; p.control_bytes = 48; p.control_align = 8; }
    p.initial_pages = o.initial_pages; p.maximum_pages = o.maximum_pages;
    p.region_stats = o.region_stats; p.bundled_host = o.bundled_host;
    p.unchecked_indices = o.unchecked_indices; p.wasm_names = o.wasm_names; p.wasm_debug_map = o.wasm_debug_map; p.wasm_word_views = o.wasm_word_views;
    p.wasm_outline = o.wasm_outline; p.worker_arrays = o.worker_arrays;
    p.wasm_sparse_stacks = o.wasm_sparse_stacks; p.wasm_stack_reserve = o.wasm_stack_reserve;
    p.wasm_word_reserve = o.wasm_word_reserve;
    p.wasm_multi_memory = o.wasm_multi_memory; p.wasm_flat_pool = o.wasm_flat_pool;
    p.wasm_multi_memory_count = o.wasm_multi_memory_count; p.wasm_custom_page_sizes = o.wasm_custom_page_sizes;
}
fn driver_run_session(arguments_in: u8[:][:], o_in: const DriverOptions&, daemon_serve: bool = false, daemon_sock: const u8[:] = "") -> i64 {
    var text: u8[>..] = []; var messages: u8[>..] = []; var sources: Source[>..] = [];
    var tokens: Token[>..] = []; var nodes: Node[>..] = []; var types: Type[>..] = [];
    var symbols: Symbol[>..] = []; var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var type_properties: i8[>..] = []; var builtin_symbols: i64[>..] = [];
    var type_buckets: TypeBucket[>..] = []; var type_links: TypeLink[>..] = []; var type_scan_marks: i64[>..] = []; var type_holds: i64[>..] = []; var enum_fixed_cache: i8[>..] = [];
    var inline_sites: InlineSite[>..] = []; var function_order: i64[>..] = []; var instantiation_stack: InstantiationSite[>..] = []; var region_profile: i64[>..] = [];
    var idents = IdentPool {};
    var node_extra_slots: i32[>..] = []; var node_extra_direct: i32[>..] = []; var node_extras: NodeExtra[>..] = [];
    var token_columns: TokenColumn[>..] = [];
    var cache_probes: CacheProbe[>..] = []; var cache_probe_text: u8[>..] = [];
    var coro_data = CoroData {};
    var diag_index = DiagnosticIndex {};
    var p = Program {
        diag_index: diag_index,
        text: text, messages: messages, sources: sources, tokens: tokens,
        nodes: nodes, types: types, node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct, node_extras: node_extras,
        token_columns: token_columns, symbols: symbols, diagnostics: diagnostics, warnings: warnings,
        type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks, type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, function_order: function_order, instantiation_stack: instantiation_stack, region_profile: region_profile, idents: idents,
        cache_probes: cache_probes, cache_probe_text: cache_probe_text, coro: coro_data,
    };
    var tables = CheckTables {}; var records = CheckReplay {};
    var ws_chk = Checker {
        records: records,
        scopes: tables.scopes, variable_lookup: tables.variable_lookup, roots: tables.roots, root_nodes: tables.root_nodes,
        root_symbols: tables.root_symbols, link_scopes: tables.link_scopes, name_hashes: tables.name_hashes,
        effects: tables.effects, fn_lists: tables.fn_lists, return_roots: tables.return_roots,
        specializations: tables.specializations, spec_originals: tables.spec_originals, spec_hash_table: tables.spec_hash_table,
        bindings: tables.bindings, operation_functions: tables.operation_functions, syntax_nodes: tables.syntax_nodes,
        syntax_lookup: tables.syntax_lookup, reparse_body_tok: tables.reparse_body_tok, reparse_body_node: tables.reparse_body_node,
        reparse_nodes: tables.reparse_nodes, reparse_extra_slots: tables.reparse_extra_slots,
        reparse_extra_direct: tables.reparse_extra_direct, reparse_extras: tables.reparse_extras, global_table: tables.global_table,
        format_symbols: tables.format_symbols, namespace_aliases: tables.namespace_aliases,
        parameter_default_contexts: tables.parameter_default_contexts,
        render_cache: tables.render_cache, render_uses: tables.render_uses, render_hooks: tables.render_hooks, literal_uses: tables.literal_uses,
    };
    var ws = WatchSession {};
    var cg_store = CgWsModuleStore {};
    var dirty_probes: i32[>..] = [];
    var dirty_bytes: u8[>..] = [];
    var dirty_starts: i64[>..] = [];
    var dirty_lens: i64[>..] = [];
    var req_argv: u8[>..] = [];
    var req_cwd: u8[>..] = [];
    var req_env: u8[>..] = [];
    var last_sig: u8[>..] = [];
    var cur_sig: u8[>..] = [];
    var daemon_stale_probes = false;
    var daemon_last_failed = false;
    var daemon_last_out_bytes: i64 = 0;
    var force_full = true;
    loop {
        var req_arg_list: u8[:][>..] = [];
        var cur_o = o_in;
        if daemon_serve {
            req_argv.clear(); req_cwd.clear(); req_env.clear();
            let srv = gp_daemon_serve_next(daemon_sock, 600, req_argv, req_cwd, req_env);
            if srv <= 0 { return 0; }
            var ap: i64 = 0;
            while ap < req_argv.len {
                var ae = ap;
                while ae < req_argv.len && req_argv[ae] != 0 { ae += 1; }
                req_arg_list.push(req_argv[ap..ae]);
                ap = ae + 1;
            }
            cur_o = DriverOptions {};
            driver_options(cur_o, req_arg_list[..]);
            if cur_o.bad || cur_o.source_arg < 0 {
                if !cur_o.bad { driver_help(); }
                gp_daemon_serve_finish(2);
                continue;
            }
        }
        let arguments: u8[:][:] = if daemon_serve { req_arg_list[..] } else { arguments_in };
        let o: const DriverOptions& = cur_o;
        let session_mode = o.watch || daemon_serve;
        watch_active = session_mode;
        let can_ws = !o.wasm_debug_map && session_mode && o.optimization >= 0 && !o.tokens && !o.parse && !o.dump && !o.dump_ir &&
                     o.c_split_dir_arg < 0 && !o.shared && o.header_arg < 0 && o.emit_runtime_arg < 0 &&
                     (o.target == 0 || o.target == 2 || o.target == 3 || o.check);
        if daemon_serve {
            driver_build_session_sig(cur_sig, arguments, o, req_cwd[..], req_env[..]);
            if !force_full && same_bytes(cur_sig, last_sig) && can_ws && ws.active && watch_probes.len > 0 && !daemon_stale_probes {
                if daemon_last_failed {
                    dirty_probes.clear(); dirty_bytes.clear(); dirty_starts.clear(); dirty_lens.clear();
                    watch_scan_probes(false, dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
                } else {
                    watch_daemon_check_dirty(dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
                }
                if dirty_probes.len == 0 {
                    var out_ok = false;
                    var out_p: u8[>..] = [];
                    if o.output_arg >= 0 { out_p.append(arguments[o.output_arg]); }
                    else if o.target == 0 { out_p.append("out.wasm"); }
                    else if o.target == 1 { out_p.append("out.c"); }
                    else { out_p.append("out"); }
                    if o.check { out_ok = true; }
                    else if o.target == 0 && gp_watch_output_matches(out_p[..]) { out_ok = true; }
                    if out_ok {
                        var zcode: i64 = 0;
                        if o.check {
                            let stats: const u8[:] = if o.stats_arg >= 0 { arguments[o.stats_arg] } else { "" };
                            let deps: const u8[:] = if o.dependencies_arg >= 0 { arguments[o.dependencies_arg] } else { "" };
                            if !driver_check_outputs(p, o, stats, deps, 0, 0, false, true) { zcode = 1; }
                            daemon_last_failed = zcode != 0;
                            gp_daemon_serve_finish(zcode);
                            continue;
                        }
                        if o.stats_arg >= 0 {
                            if !driver_stats(p, arguments[o.stats_arg], daemon_last_out_bytes, 0, 0, 0, 0, false, false, true) {
                                driver_error("cannot write statistics"); zcode = 1;
                            }
                        }
                        if zcode == 0 && o.dependencies_arg >= 0 {
                            if !driver_dependencies(p, arguments[o.dependencies_arg]) {
                                driver_error("cannot write dependency manifest"); zcode = 1;
                            }
                        }
                        if zcode == 0 && p.warnings.len > 0 { driver_diagnostics(p, o); }
                        daemon_last_failed = zcode != 0;
                        gp_daemon_serve_finish(zcode);
                        continue;
                    }
                    force_full = true;
                }
            } else {
                last_sig.clear(); last_sig.append(cur_sig);
                force_full = true;
                dirty_probes.clear();
                daemon_stale_probes = false;
                daemon_last_failed = false;
            }
        }
        if session_mode {
            watch_build_seq += 1;
            watch_reused = 0; watch_reused_bodies = 0; watch_reused_chk_bodies = 0; watch_reused_wasm_bodies = 0;
        }
        var code: i64 = 0;
        var ran_fast = false;
        if session_mode && !force_full && can_ws && ws.active && dirty_probes.len == 1 {
            let pi = dirty_probes[0];
            if pi >= 0 && pi < watch_probes.len {
                let pr = watch_probes[pi];
                let nlen = dirty_lens[0];
                if pr.kind == 0 && pr.source_id >= 0 && nlen >= 0 &&
                   pr.source_id < p.sources.len && !p.sources[pr.source_id].library {
                    let ns = dirty_starts[0];
                    let sid = pr.source_id;
                    for _fast_once in 0..1 {
                        var paths: u8[>..] = [];
                        let output_start = paths.len;
                        if o.output_arg >= 0 { paths.append(arguments[o.output_arg]); }
                        if paths.len == output_start {
                            if o.target == 0 { paths.append("out.wasm"); }
                            else if o.target == 1 { paths.append("out.c"); }
                            else { paths.append("out"); }
                        }
                        let output_end = paths.len;
                        let stats_start = paths.len; if o.stats_arg >= 0 { paths.append(arguments[o.stats_arg]); } let stats_end = paths.len;
                        let dependency_start = paths.len; if o.dependencies_arg >= 0 { paths.append(arguments[o.dependencies_arg]); } let dependency_end = paths.len;
                        let cache_start = paths.len;
                        if o.cache_dir_arg >= 0 {
                            let raw_cd = arguments[o.cache_dir_arg];
                            if o.cache_dir_eq { paths.append(raw_cd[12..]); } else { paths.append(raw_cd); }
                        }
                        if o.watch && gp_native_available() && paths.len == cache_start { paths.append(".goosew-cache"); }
                        let cache_end = paths.len;
                        let win = driver_is_windows();
                        let is_aot = o.target == 2 || o.target == 3;
                        var aot_wasm_path: u8[>..] = [];
                        if is_aot { aot_wasm_path.append(paths[output_start..output_end]); aot_wasm_path.append(".goose.wasm"); }

                        p.life_cache_hit = false; p.life_isl_hits = 0; p.lifetime_ns = 0;
                        p.life_cert_hex_start = 0; p.life_cert_hex_len = 0; p.life_cert_data_start = 0; p.life_cert_data_len = 0;
                        p.life_isl_hex_start = 0; p.life_isl_hex_len = 0; p.life_isl_data_start = 0; p.life_isl_data_len = 0;

                        var parse_ns: i64 = 0;
                        var tc_ns: i64 = 0;
                        let status = ws_try_apply_edit(p, ws_chk, ws, cg_store, pi, sid, dirty_bytes, ns, nlen, parse_ns, tc_ns);
                        if status < 0 { break; }
                        if status == 2 {
                            if o.check {
                                ran_fast = true;
                                code = if driver_check_outputs(p, o, paths[stats_start..stats_end], paths[dependency_start..dependency_end],
                                                              parse_ns, 0, false, true) { 0 } else { 1 };
                                break;
                            }
                            var rev_bytes: i64 = 0;
                            var rev_opt_ns: i64 = 0;
                            var rev_gen_ns: i64 = 0;
                            let rev_t0 = clock_ns();
                            var rev_out: u8[>..] = [];
                            if o.optimization > 0 {
                                driver_emit_cloned_opt(p, o, rev_out, rev_opt_ns, rev_gen_ns);
                                if p.diagnostics.len > 0 {
                                    driver_diagnostics(p, o); ran_fast = true; code = 1; break;
                                }
                                rev_bytes = rev_out.len;
                                if is_aot {
                                    let acode = driver_aot_build(o, rev_out, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                    if acode != 0 { ran_fast = true; code = acode; break; }
                                } else {
                                    var empty_b: u8[0] = [];
                                    var k1: u8[1] = [0]; var o1: i64[1] = [0]; var l1: i64[1] = [rev_out.len];
                                    if !gp_watch_write_spliced(paths[output_start..output_end], rev_out[..], empty_b[..], empty_b[..], k1[..], o1[..], l1[..], false) {
                                        driver_error("cannot write output"); ran_fast = true; code = 1; break;
                                    }
                                }
                            } else {
                                let rres = cg_ws_restore_base(paths[output_start..output_end], is_aot, rev_out);
                                if rres == -1 { break; }
                                if rres == -3 { driver_error("cannot write output"); ran_fast = true; code = 1; break; }
                                rev_bytes = rres;
                                if is_aot {
                                    let acode = driver_aot_build(o, rev_out, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                    if acode != 0 { ran_fast = true; code = acode; break; }
                                }
                                rev_gen_ns = clock_ns() - rev_t0;
                            }
                            if stats_end > stats_start && !driver_stats(p, paths[stats_start..stats_end], rev_bytes, parse_ns, 0, rev_opt_ns, rev_gen_ns, false, false, true) {
                                driver_error("cannot write statistics"); ran_fast = true; code = 1; break;
                            }
                            if dependency_end > dependency_start && !driver_dependencies(p, paths[dependency_start..dependency_end]) {
                                driver_error("cannot write dependency manifest"); ran_fast = true; code = 1; break;
                            }
                            if p.warnings.len > 0 { driver_diagnostics(p, o); }
                            daemon_last_out_bytes = rev_bytes;
                            ran_fast = true;
                            if !o.run { code = 0; break; }
                            if is_aot { code = driver_run_aot(o, paths[output_start..output_end], win); break; }
                            code = driver_run_wasm(o, paths[output_start..output_end], paths[cache_start..cache_end], win);
                            break;
                        }
                        if status == 0 {
                            driver_diagnostics(p, o);
                            ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                            ran_fast = true; code = 1; break;
                        }

                        let cpt0 = p.cache_probe_text.len;
                        let life_t0 = clock_ns();
                        var sp_local: i64[>..] = []; sp_local.append(ws_scope_parents);
                        var sd_local: i64[>..] = []; sd_local.append(ws_scope_depths);
                        var sf_local: i64[>..] = []; sf_local.append(ws_scope_functions);
                        var pr_local: i64[>..] = []; pr_local.append(ws_pool_references);
                        let fast_life = ws_life_try_fast(p, sp_local, sd_local, sf_local, ws.pending_fn_nodes[..],
                                                         ws.w0_types, ws.w0_nodes, ws.w0_symbols, ws.w0_scope_parents);
                        if fast_life < 0 {
                            check_lifetimes(p, sp_local, sd_local, sf_local, pr_local);
                            ws_life_dirty_base_prov = true;
                            if p.diagnostics.len == 0 { ws_life_maybe_admit_pending(p, ws.w0_symbols); }
                        }
                        p.lifetime_ns = clock_ns() - life_t0;
                        if p.diagnostics.len > 0 {
                            p.cache_probe_text.resize(cpt0, 0);
                            driver_diagnostics(p, o);
                            ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                            ran_fast = true; code = 1; break;
                        }
                        check_validate_thread_globals(p);
                        if p.diagnostics.len > 0 {
                            p.cache_probe_text.resize(cpt0, 0);
                            driver_diagnostics(p, o);
                            ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                            ran_fast = true; code = 1; break;
                        }
                        let total_tc_ns = tc_ns + p.lifetime_ns;
                        if cache_end > cache_start && p.record_cache_deps {
                            let cdir = paths[cache_start..cache_end];
                            driver_publish_life(cdir, !p.life_cache_hit && p.life_cert_hex_len == 64 && p.life_cert_data_len > 0,
                                                p.cache_probe_text[p.life_cert_hex_start..p.life_cert_hex_start + p.life_cert_hex_len],
                                                p.cache_probe_text[p.life_cert_data_start..p.life_cert_data_start + p.life_cert_data_len],
                                                !p.life_cache_hit && p.life_isl_hex_len == 64 && p.life_isl_data_len > 0,
                                                p.cache_probe_text[p.life_isl_hex_start..p.life_isl_hex_start + p.life_isl_hex_len],
                                                p.cache_probe_text[p.life_isl_data_start..p.life_isl_data_start + p.life_isl_data_len], win);
                        }
                        p.cache_probe_text.resize(cpt0, 0);
                        if o.check {
                            if !driver_check_outputs(p, o, paths[stats_start..stats_end], paths[dependency_start..dependency_end],
                                                     parse_ns, total_tc_ns, false, true) {
                                ws_rollback(p, ws_chk, ws, cg_store, false);
                                ran_fast = true; code = 1; break;
                            }
                            ran_fast = true; code = 0; break;
                        }

                        var opt_ns: i64 = 0;
                        var gen_ns: i64 = 0;
                        var output: u8[>..] = [];
                        var out_bytes: i64 = 0;
                        if o.optimization > 0 {
                            driver_emit_cloned_opt(p, o, output, opt_ns, gen_ns, true);
                            if p.diagnostics.len > 0 {
                                driver_diagnostics(p, o);
                                ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                                ran_fast = true; code = 1; break;
                            }
                            out_bytes = output.len;
                            ws.cg_fallback_used = false;
                            if is_aot {
                                let acode = driver_aot_build(o, output, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                if acode != 0 { ran_fast = true; code = acode; break; }
                            } else {
                                var empty_b: u8[0] = [];
                                var k1: u8[1] = [0]; var o1: i64[1] = [0]; var l1: i64[1] = [output.len];
                                if !gp_watch_write_spliced(paths[output_start..output_end], output[..], empty_b[..], empty_b[..], k1[..], o1[..], l1[..], false) {
                                    driver_error("cannot write output");
                                    ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                                    ran_fast = true; code = 1; break;
                                }
                            }
                        } else {
                        let opt_t0 = clock_ns();
                        var opt_ok = true;
                        for ei in 0..ws.pending_fn_nodes.len {
                            let fn_node = ws.pending_fn_nodes[ei];
                            if (p.nodes[fn_node].flags & F_REACHABLE) == 0 { continue; }
                            if !opt_ws_try_single_fn(p, fn_node, ws.pending_old_bodies[ei], ws.pending_new_bodies[ei],
                                                     ws.pending_w0_nodes_fn[ei], ws.pending_w0_syms_fn[ei]) {
                                ws_rollback(p, ws_chk, ws, cg_store, true);
                                opt_ok = false; break;
                            }
                        }
                        if !opt_ok { break; }
                        opt_ws_flip_to_post(p);
                        // Refresh named-result NRVO bindings for edited functions (mirrors optimizer.goose:4421).
                        for ei in 0..ws.pending_fn_nodes.len {
                            let fn_node = ws.pending_fn_nodes[ei];
                            if (p.nodes[fn_node].flags & F_REACHABLE) == 0 { continue; }
                            if node_named_results(p, fn_node) >= 0 {
                                var nr_syms: i64[>..] = []; var nr_ords: i64[>..] = [];
                                life_named_results_of(p, fn_node, false, nr_syms, nr_ords);
                                set_node_named_results(p, fn_node, -1);
                                var ni = nr_syms.len;
                                while ni > 0 {
                                    ni -= 1;
                                    let binding = p.nodes.len;
                                    p.nodes.push(Node { integer: nr_ords[ni], kind: N_BINDING, next: node_named_results(p, fn_node),
                                                        symbol: nr_syms[ni] as i32 });
                                    set_node_named_results(p, fn_node, binding);
                                }
                            }
                        }
                        opt_ns = clock_ns() - opt_t0;

                        let gen_t0 = clock_ns();
                        ws_apply_post_cg_flags(p, ws);
                        let sp_res = cg_ws_try_splice(p, cg_store, ws.pending_fn_nodes[..], sid, ws.last_any_line_shift,
                                                      ws.w0_types, ws.w0_nodes, ws.w0_symbols,
                                                      paths[output_start..output_end], is_aot, output);
                        if sp_res == -2 {
                            gen_ns = clock_ns() - gen_t0;
                            driver_diagnostics(p, o);
                            ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                            ran_fast = true; code = 1; break;
                        } else if sp_res == -3 {
                            gen_ns = clock_ns() - gen_t0;
                            driver_error("cannot write output");
                            ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                            ran_fast = true; code = 1; break;
                        } else if sp_res >= 0 {
                            gen_ns = clock_ns() - gen_t0;
                            out_bytes = sp_res;
                            ws.cg_fallback_used = false;
                            if is_aot {
                                let acode = driver_aot_build(o, output, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                if acode != 0 { ran_fast = true; code = acode; break; }
                            }
                        } else {
                            ws_restore_pre_cg_flags(p, ws);
                            var pre_fb_syms: i64[>..] = []; pre_fb_syms.resize(p.symbols.len, 0);
                            for i in 0..p.symbols.len { pre_fb_syms[i] = p.symbols[i].flags; }
                            var pre_fb_nodes: i64[>..] = []; pre_fb_nodes.resize(p.nodes.len, 0);
                            for i in 0..p.nodes.len { pre_fb_nodes[i] = p.nodes[i].flags; }
                            let prev_replaying = watch_chk_was_replaying;
                            watch_chk_was_replaying = true;
                            cg_ws_want_capture = true;
                            generate_wasm(p, output, cg_store);
                            cg_ws_want_capture = false;
                            watch_chk_was_replaying = prev_replaying;
                            ws.undo_cg_fb_sym_ids.clear(); ws.undo_cg_fb_sym_pre.clear(); ws.undo_cg_fb_sym_post.clear();
                            for i in 0..pre_fb_syms.len {
                                if p.symbols[i].flags != pre_fb_syms[i] {
                                    ws.undo_cg_fb_sym_ids.push(i as i32);
                                    ws.undo_cg_fb_sym_pre.push(pre_fb_syms[i]);
                                    ws.undo_cg_fb_sym_post.push(p.symbols[i].flags);
                                }
                            }
                            ws.undo_cg_fb_node_ids.clear(); ws.undo_cg_fb_node_pre.clear(); ws.undo_cg_fb_node_post.clear();
                            for i in 0..pre_fb_nodes.len {
                                if p.nodes[i].flags != pre_fb_nodes[i] {
                                    ws.undo_cg_fb_node_ids.push(i as i32);
                                    ws.undo_cg_fb_node_pre.push(pre_fb_nodes[i]);
                                    ws.undo_cg_fb_node_post.push(p.nodes[i].flags);
                                }
                            }
                            ws.cg_fallback_used = true;
                            gen_ns = clock_ns() - gen_t0;
                            if p.diagnostics.len > 0 {
                                driver_diagnostics(p, o);
                                ws_rollback(p, ws_chk, ws, cg_store, daemon_serve);
                                ran_fast = true; code = 1; break;
                            }
                            out_bytes = output.len;
                            if is_aot {
                                let acode = driver_aot_build(o, output, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                if acode != 0 { ran_fast = true; code = acode; break; }
                            } else {
                                cg_ws_disk_base_layout = true;
                                cg_ws_last_spliced_idxs.clear();
                                var empty_b: u8[0] = [];
                                var k1: u8[1] = [0]; var o1: i64[1] = [0]; var l1: i64[1] = [output.len];
                                if !gp_watch_write_spliced(paths[output_start..output_end], output[..], empty_b[..], empty_b[..], k1[..], o1[..], l1[..], false) {
                                    driver_error("cannot write output");
                                    ran_fast = true; code = 1; break;
                                }
                            }
                        }
                        }
                        if stats_end > stats_start && !driver_stats(p, paths[stats_start..stats_end], out_bytes, parse_ns, total_tc_ns, opt_ns, gen_ns, false, false, true) {
                            driver_error("cannot write statistics");
                            ran_fast = true; code = 1; break;
                        }
                        if dependency_end > dependency_start && !driver_dependencies(p, paths[dependency_start..dependency_end]) {
                            driver_error("cannot write dependency manifest");
                            ran_fast = true; code = 1; break;
                        }
                        if p.warnings.len > 0 { driver_diagnostics(p, o); }
                        daemon_last_out_bytes = out_bytes;
                        ran_fast = true;
                        if !o.run { code = 0; break; }
                        if is_aot { code = driver_run_aot(o, paths[output_start..output_end], win); break; }
                        code = driver_run_wasm(o, paths[output_start..output_end], paths[cache_start..cache_end], win);
                    }
                }
            }
        }
        if !ran_fast {
            if !force_full || session_mode {
                watch_probes.clear(); watch_probe_bytes.clear(); watch_source_modules.clear();
                ws_program_clear(p);
                check_reset(ws_chk);
                ws_reset(ws, cg_store);
                driver_stats_clear();
                ws_scope_parents.clear(); ws_scope_depths.clear(); ws_scope_functions.clear(); ws_pool_references.clear();
            }
            force_full = false;
            let seed_ws = can_ws;
            for _full_once in 0..1 {
                var paths: u8[>..] = [];
                let source_start = paths.len; paths.append(arguments[o.source_arg]); let source_end = paths.len;
                let output_start = paths.len;
                if o.output_arg >= 0 { paths.append(arguments[o.output_arg]); }
                if paths.len == output_start {
                    if o.target == 0 { paths.append("out.wasm"); }
                    else if o.target == 1 { paths.append("out.c"); }
                    else { paths.append("out"); }
                }
                let output_end = paths.len;
                let header_start = paths.len; if o.header_arg >= 0 { paths.append(arguments[o.header_arg]); } let header_end = paths.len;
                let runtime_start = paths.len; if o.emit_runtime_arg >= 0 { paths.append(arguments[o.emit_runtime_arg]); } let runtime_end = paths.len;
                let stats_start = paths.len; if o.stats_arg >= 0 { paths.append(arguments[o.stats_arg]); } let stats_end = paths.len;
                let dependency_start = paths.len; if o.dependencies_arg >= 0 { paths.append(arguments[o.dependencies_arg]); } let dependency_end = paths.len;
                let cache_start = paths.len;
                if o.cache_dir_arg >= 0 {
                    let raw_cd = arguments[o.cache_dir_arg];
                    if o.cache_dir_eq { paths.append(raw_cd[12..]); } else { paths.append(raw_cd); }
                }
                // Hosted watch sessions reuse in-memory state. An implicit disk
                // cache would read /proc/self/exe (the host, potentially huge).
                if o.watch && gp_native_available() && paths.len == cache_start { paths.append(".goosew-cache"); }
                let cache_end = paths.len;
                let stdlib_start = paths.len;
                if o.stdlib_arg >= 0 { paths.append(arguments[o.stdlib_arg]); }
                else if !env("GOOSE_STDLIB", paths) {
                    resource_dir(paths); paths.append("stdlib");
                }
                let stdlib_end = paths.len;
                let win = driver_is_windows();
                let mac = driver_is_macos(win);
                let cc_start = paths.len;
                if o.cc_arg >= 0 { paths.append(arguments[o.cc_arg]); }
                else { env("CC", paths); }
                if paths.len == cc_start {
                    if win { paths.append("clang"); } else { paths.append("cc"); }
                }
                let cc_end = paths.len;
                var profile_hex: u8[>..] = [];
                // A region profile is lines of "index bytes", as a host writes them
                // (GOOSE_REGION_PROFILE): what each data region was seen to need.
                if o.profile_arg >= 0 {
                    var profile_text: u8[>..] = [];
                    if !watch_read(arguments[o.profile_arg], profile_text) { driver_error("cannot read the region profile"); code = 1; break; }
                    if cache_end > cache_start { cache_sha256_hex(profile_text, profile_hex); }
                    var at = 0; var index: i64 = -1;
                    var prof_bad = false;
                    while at < profile_text.len {
                        while at < profile_text.len && (profile_text[at] < '0' || profile_text[at] > '9') { at++; }
                        let start = at; while at < profile_text.len && profile_text[at] >= '0' && profile_text[at] <= '9' { at++; }
                        if at == start { break; }
                        let number, ok = driver_number(profile_text[start..at]);
                        if !ok || number > 281474976710656 { driver_error("the region profile holds a number out of range"); prof_bad = true; break; }
                        if index < 0 { index = number; continue; }
                        if index > 1048576 { driver_error("the region profile holds a region index out of range"); prof_bad = true; break; }
                        while p.region_profile.len <= index { p.region_profile.push(0); }
                        p.region_profile[index] = number; index = -1;
                    }
                    if prof_bad { code = 1; break; }
                }
                let is_aot = o.target == 2 || o.target == 3;
                var aot_wasm_path: u8[>..] = [];
                if is_aot {
                    aot_wasm_path.append(paths[output_start..output_end]); aot_wasm_path.append(".goose.wasm");
                }
                var cache_active = false;
                var cache_mode: i64 = if o.check { 2 } else if is_aot { 0 } else { o.target };
                let cache_target: i64 = if is_aot { 0 } else { o.target };
                var cache_key: u8[>..] = [];
                var compiler_hex: u8[>..] = [];
                if !o.wasm_debug_map && cache_end > cache_start && o.target <= 3 && !o.tokens && !o.parse && !o.dump && !o.dump_ir &&
                   (!o.run || o.target == 0 || is_aot) && o.c_split_dir_arg < 0 &&
                   !o.shared && o.header_arg < 0 && o.emit_runtime_arg < 0 && dependency_end == dependency_start {
                    let argv0: const u8[:] = if arguments.len > 0 { arguments[0] } else { "" };
                    if cache_compiler_identity(argv0, win, compiler_hex) {
                        let prof_slice: const u8[:] = if profile_hex.len > 0 { profile_hex } else { "NONE" };
                        cache_build_key(compiler_hex, cache_mode, cache_target, o.optimization, o.debug, o.library, o.memory64,
                                        o.bundled_host, o.region_stats, o.wasm_outline, o.worker_arrays, o.reachable_program,
                                        o.initial_pages, o.maximum_pages, o.expansion_limit, o.stack_reserve,
                                        paths[source_start..source_end], paths[stdlib_start..stdlib_end], prof_slice,
                                        o.error_format, driver_use_color(o), cache_key, o.wasm_sparse_stacks, o.wasm_stack_reserve,
                                        o.wasm_multi_memory, o.wasm_multi_memory_count, o.wasm_custom_page_sizes, o.wasm_flat_pool, o.unchecked_indices, o.wasm_names, o.wasm_word_views, o.wasm_word_reserve);
                        cache_active = true;
                        let hit_out: const u8[:] = if cache_mode == 2 { "" } else if is_aot { aot_wasm_path[..] } else { paths[output_start..output_end] };
                        var hit: i64 = 0;
                        if !o.watch && (!is_aot || !same_bytes(aot_wasm_path, paths[stats_start..stats_end])) {
                            hit = cache_try_hit(paths[cache_start..cache_end], cache_key, cache_mode, cache_target,
                                                hit_out, paths[stats_start..stats_end]);
                        }
                        if hit == 1 {
                            if o.check { code = 0; break; }
                            if is_aot {
                                let acode = driver_aot_build(o, "", aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                if acode != 0 { code = acode; break; }
                                if o.run { code = driver_run_aot(o, paths[output_start..output_end], win); break; }
                                code = 0; break;
                            }
                            if o.run && o.target == 0 {
                                code = driver_run_wasm(o, paths[output_start..output_end], paths[cache_start..cache_end], win);
                                break;
                            }
                            code = 0; break;
                        }
                        if hit < 0 { code = 1; break; }
                    }
                }
                p.record_cache_deps = cache_active;
                if cache_active {
                    p.cache_dir_start = p.cache_probe_text.len;
                    p.cache_probe_text.append(paths[cache_start..cache_end]);
                    p.cache_dir_len = p.cache_probe_text.len - p.cache_dir_start;
                    p.cache_compiler_start = p.cache_probe_text.len;
                    p.cache_probe_text.append(compiler_hex);
                    p.cache_compiler_len = p.cache_probe_text.len - p.cache_compiler_start;
                }
                let link_shared = o.shared && !ends_with(paths[output_start..output_end], ".c");
                p.dump_ir = o.dump_ir; p.jobs = gp_effective_jobs(o.jobs); p.check_only = o.check || o.parse;
                p.c_target = o.target == 1; p.c_host = o.header_arg >= 0 || o.shared; p.shared = o.shared;
                p.separate_runtime = o.header_arg >= 0 && !o.standalone && !link_shared;
                driver_code_options(p, o);
                initialize_types(p);
                let started = clock_ns(); load_sources(p, paths[source_start..source_end], paths[stdlib_start..stdlib_end], o.tokens); let parsed = clock_ns();
                if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                if o.tokens {
                    driver_tokens(p);
                    code = 0; break;
                }
                if o.dump { let s = p.sources[0]; write_stdout(p.text[s.text_start..s.text_start + s.text_len]); code = 0; break; }
                if o.parse {
                    check_program(p, true);
                    if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                    code = 0; break;
                }
                var native_ov_used = false;
                var native_ov_aot = false;
                var native_ov_out = NativeOverlapOut {};
                var aot_ov_out: u8[>..] = [];
                if seed_ws {
                    if check_program_types_into(p, ws_chk, false, ws_scope_parents, ws_scope_depths, ws_scope_functions, ws_pool_references) {
                        let lifetimes_started = clock_ns();
                        var sp_local: i64[>..] = []; sp_local.append(ws_scope_parents);
                        var sd_local: i64[>..] = []; sd_local.append(ws_scope_depths);
                        var sf_local: i64[>..] = []; sf_local.append(ws_scope_functions);
                        var pr_local: i64[>..] = []; pr_local.append(ws_pool_references);
                        ws_life_want_capture = true;
                        check_lifetimes(p, sp_local, sd_local, sf_local, pr_local);
                        ws_life_want_capture = false;
                        p.lifetime_ns = clock_ns() - lifetimes_started;
                        if p.diagnostics.len == 0 { check_validate_thread_globals(p); }
                        if watch_active && p.diagnostics.len > 0 {
                            if watch_chk_was_priming { watch_chk_clear(); }
                            else if watch_chk_was_replaying { watch_chk_rollback_replay(); }
                        }
                    }
                } else if native_overlap_allowed(p, o, daemon_serve, session_mode) {
                    var sp: i64[>..] = []; var sd: i64[>..] = [];
                    var sf: i64[>..] = []; var pr: i64[>..] = [];
                    var typed = check_program_types(p, false, sp, sd, sf, pr, true);
                    if p.check_restart {
                        driver_restart_check(p, paths[source_start..source_end], paths[stdlib_start..stdlib_end]);
                        typed = check_program_types(p, false, sp, sd, sf, pr, true);
                    }
                    if typed && p.diagnostics.len == 0 {
                        let pure = p.coro.decls.len == 0 && life_try_pure_fast_path(p, pr);
                        var ov_started = false;
                        let orig_jobs = p.jobs;
                        var front_jobs = orig_jobs;
                        if !pure && p.coro.decls.len == 0 && !p.saw_inline_checkfree {
                            var aot_ov_bin: u8[>..] = [];
                            var aot_ov_wasm: u8[>..] = [];
                            let can_aot_prepare = is_aot && !cache_active && !win && driver_find_wtime_aot(aot_ov_bin, win);
                            if can_aot_prepare {
                                aot_ov_wasm.append(paths[output_start..output_end]); aot_ov_wasm.append(".goose.ov.wasm");
                                aot_ov_out.append(paths[output_start..output_end]); aot_ov_out.append(".goose.ov.tmp");
                            }
                            var back_jobs: i64 = 1;
                            if is_aot {
                                back_jobs = if orig_jobs <= 2 { 1 } else { orig_jobs - 1 };
                            } else {
                                // The checks are about done when emission starts, so it gets a thread for every job.
                                back_jobs = orig_jobs;
                            }
                            front_jobs = if is_aot { orig_jobs - back_jobs } else { max(1, (orig_jobs + 1) / 3) };
                            if front_jobs < 1 { front_jobs = 1; }
                            let aot_jobs = if o.jobs > 0 { o.jobs } else { orig_jobs };
                            {
                                let ov_ctx = NativeOverlapCtx {
                                    o: o, jobs: back_jobs, aot_jobs: aot_jobs, do_aot: can_aot_prepare,
                                    aot_bin: aot_ov_bin[..], aot_wasm_path: aot_ov_wasm[..], aot_tmp_out: aot_ov_out[..],
                                    entry: p.entry, first_source: p.first_decl_source, node_extra_neg: p.node_extra_neg,
                                    any_linear_type: p.any_linear_type,
                                    has_optional_operand: p.has_optional_operand,
                                    has_unsafe_ref_cast: p.has_unsafe_ref_cast,
                                    text: text, sources: sources, tokens: tokens,
                                    nodes: nodes[..], types: types[..], symbols: symbols[..],
                                    type_properties: type_properties[..], builtin_symbols: builtin_symbols[..],
                                    node_extra_slots: node_extra_slots[..], node_extra_direct: node_extra_direct[..],
                                    node_extras: node_extras[..], inline_sites: inline_sites[..], function_order: function_order[..],
                                };
                                ov_started = gp_overlap_start(ov_ctx, native_ov_out);
                            }
                        }
                        if !ov_started {
                            if !check_validate_parallel(p) { check_validate_program(p); }
                        }
                        if p.diagnostics.len == 0 {
                            let msg0 = p.messages.len;
                            if ov_started { p.jobs = front_jobs; }
                            if !pure {
                                let lt_start = clock_ns();
                                check_lifetimes_full(p, sp, sd, sf, pr);
                                p.lifetime_ns = clock_ns() - lt_start;
                            }
                            p.jobs = orig_jobs;
                            if ov_started {
                                let ov_ok = gp_overlap_wait();
                                if !ov_ok || !native_ov_out.validated {
                                    if ov_ok && native_ov_out.aot_prepared { delete_file(aot_ov_out); }
                                    else { gp_overlap_drop_stashed(); }
                                    // Preserve exact serial diagnostic order: validate before reporting lifetime errors.
                                    p.diagnostics.clear(); p.messages.resize(msg0);
                                    if !check_validate_parallel(p) { check_validate_program(p); }
                                    if p.diagnostics.len == 0 && !pure {
                                        let lt_start2 = clock_ns();
                                        check_lifetimes_full(p, sp, sd, sf, pr);
                                        p.lifetime_ns = clock_ns() - lt_start2;
                                    }
                                    if p.diagnostics.len == 0 { check_validate_thread_globals(p); }
                                } else {
                                    if p.diagnostics.len == 0 { check_validate_thread_globals(p); }
                                    let static_ok = o.target != 1 || !native_ov_out.assumed_static_globs || cc_verify_static_globals(p);
                                    native_ov_used = native_ov_out.valid && p.diagnostics.len == 0 && static_ok;
                                    native_ov_aot = native_ov_used && native_ov_out.aot_prepared;
                                    if !native_ov_used {
                                        if native_ov_out.aot_prepared { delete_file(aot_ov_out); }
                                        else { gp_overlap_drop_stashed(); }
                                    }
                                }
                            } else if p.diagnostics.len == 0 {
                                check_validate_thread_globals(p);
                            }
                        }
                    }
                } else {
                    check_program(p);
                    if p.check_restart {
                        driver_restart_check(p, paths[source_start..source_end], paths[stdlib_start..stdlib_end]);
                        check_program(p);
                    }
                }
                if p.diagnostics.len > 0 && p.function_order.len > 0 {
                    // One thread reports errors in the program's order.
                    p.check_restart = true;
                    driver_restart_check(p, paths[source_start..source_end], paths[stdlib_start..stdlib_end]);
                    check_program(p);
                }
                let checked = clock_ns();
                if o.dump_ir {
                    driver_ir(p);
                    if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                    if p.warnings.len > 0 { driver_diagnostics(p, o); }
                    code = 0; break;
                }
                if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                // Checkfree promises are checked after bounds analysis, including in check mode.
                if o.check {
                    if p.has_checked_checkfree { optimize_program(p); }
                    if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                    var stored_check = false;
                    if cache_active {
                        let cdir = paths[cache_start..cache_end];
                        driver_publish_life(cdir, !p.life_cache_hit && p.life_cert_hex_len == 64 && p.life_cert_data_len > 0,
                                            p.cache_probe_text[p.life_cert_hex_start..p.life_cert_hex_start + p.life_cert_hex_len],
                                            p.cache_probe_text[p.life_cert_data_start..p.life_cert_data_start + p.life_cert_data_len],
                                            !p.life_cache_hit && p.life_isl_hex_len == 64 && p.life_isl_data_len > 0,
                                            p.cache_probe_text[p.life_isl_hex_start..p.life_isl_hex_start + p.life_isl_hex_len],
                                            p.cache_probe_text[p.life_isl_data_start..p.life_isl_data_start + p.life_isl_data_len], win);
                        stored_check = driver_store_entry(p, o, cdir, cache_key, 2, "");
                    }
                    if !driver_check_outputs(p, o, paths[stats_start..stats_end], paths[dependency_start..dependency_end],
                                             parsed - started, checked - parsed, stored_check, false) { code = 1; break; }
                    if seed_ws {
                        var empty_i64: i64[0] = [];
                        ws_seed_baseline(p, ws_chk, ws, empty_i64[..], empty_i64[..], ws_scope_parents.len, ws_pool_references.len, true);
                    }
                    code = 0; break;
                }
                let use_cloned_opt = seed_ws && p.optimization > 0 && p.coro.decls.len == 0 && !p.saw_inline_checkfree && !p.has_checked_checkfree;
                var cloned_opt_ns: i64 = 0;
                var cloned_gen_ns: i64 = 0;
                if !native_ov_used && !use_cloned_opt { optimize_program(p); }
                let optimized = clock_ns();
                if p.diagnostics.len > 0 { driver_diagnostics(p, o); code = 1; break; }
                var pre_sym_flags: i64[>..] = [];
                var pre_node_flags: i64[>..] = [];
                if seed_ws && p.optimization == 0 && !p.saw_inline_checkfree && !p.has_checked_checkfree {
                    pre_sym_flags.resize(p.symbols.len, 0);
                    for i in 0..p.symbols.len { pre_sym_flags[i] = p.symbols[i].flags; }
                    pre_node_flags.resize(p.nodes.len, 0);
                    for i in 0..p.nodes.len { pre_node_flags[i] = p.nodes[i].flags; }
                }
                var run_binary: u8[>..] = [];
                if o.run && !link_shared && o.target == 1 {
                    run_binary.append(paths[output_start..output_end]);
                    if win { run_binary.append(".exe"); } else { run_binary.append(".bin"); }
                }
                var run_split_dir: u8[>..] = [];
                let use_run_split = o.target == 1 && o.run && !link_shared && !win && !o.standalone && o.header_arg < 0 &&
                                    o.c_split_dir_arg < 0 && (o.output_arg < 0 || cache_end > cache_start || !ends_with(paths[output_start..output_end], ".c"));
                if use_run_split {
                    run_split_dir.append(run_binary); run_split_dir.append(".units");
                }
                var output: u8[>..] = [];
                var did_c_split = false;
                if o.target == 1 {
                    if native_ov_used {
                        if cache_active {
                            if !gp_overlap_take_stashed(output) {
                                native_ov_used = false;
                                optimize_program(p);
                                if p.diagnostics.len == 0 { generate_c(p, output); }
                            }
                        }
                    } else if o.c_split_dir_arg >= 0 {
                        did_c_split = generate_c_split(p, output, arguments[o.c_split_dir_arg], o.c_units);
                    } else if use_run_split {
                        did_c_split = generate_c_split(p, output, run_split_dir, o.c_units);
                    } else {
                        generate_c(p, output);
                    }
                } else if native_ov_used {
                    if cache_active || (is_aot && !native_ov_aot) {
                        if !gp_overlap_take_stashed(output) {
                            native_ov_used = false;
                            optimize_program(p);
                            if p.diagnostics.len == 0 { generate_wasm(p, output, cg_store); }
                        }
                    }
                } else if use_cloned_opt {
                    driver_emit_cloned_opt(p, o, output, cloned_opt_ns, cloned_gen_ns);
                } else {
                    if seed_ws && p.optimization == 0 && !p.saw_inline_checkfree && !p.has_checked_checkfree {
                        cg_ws_want_capture = true;
                    }
                    generate_wasm(p, output, cg_store);
                    cg_ws_want_capture = false;
                }
                if native_ov_used && native_ov_out.separate_stacks > 0 { cg_warn_separate(p, native_ov_out.separate_stacks); }
                let generated = clock_ns();
                if p.diagnostics.len > 0 {
                    if native_ov_aot { delete_file(aot_ov_out); }
                    else if native_ov_used { gp_overlap_drop_stashed(); }
                    driver_diagnostics(p, o); code = 1; break;
                }
                var c_path: u8[>..] = [];
                if link_shared { c_path.append(paths[output_start..output_end]); c_path.append(".goose.c"); }
                if !driver_outputs_distinct(p, paths[output_start..output_end], paths[stats_start..stats_end], paths[dependency_start..dependency_end], paths[header_start..header_end], paths[runtime_start..runtime_end], c_path, run_binary, aot_wasm_path) {
                    if native_ov_aot { delete_file(aot_ov_out); }
                    else if native_ov_used { gp_overlap_drop_stashed(); }
                    code = 1; break;
                }
                if runtime_end > runtime_start {
                    var runtime_out: u8[>..] = [];
                    generate_c_runtime(runtime_out);
                    if !write_file(paths[runtime_start..runtime_end], runtime_out) { driver_error("cannot write runtime output"); code = 1; break; }
                }
                if header_end > header_start {
                    var header_out: u8[>..] = [];
                    generate_c_header(p, header_out);
                    if !write_file(paths[header_start..header_end], header_out) { driver_error("cannot write header output"); code = 1; break; }
                }
                if link_shared {
                    if !write_file(c_path, output) { driver_error("cannot write temporary C output"); code = 1; break; }
                    let scode = driver_shared_build(o, paths[cc_start..cc_end], c_path, paths[output_start..output_end], win, mac);
                    if scode != 0 { code = scode; break; }
                } else if is_aot {
                    if native_ov_aot {
                        if !rename_file(aot_ov_out, paths[output_start..output_end]) {
                            delete_file(aot_ov_out);
                            driver_error("cannot write output"); code = 1; break;
                        }
                    } else {
                        let acode = driver_aot_build(o, output, aot_wasm_path, paths[output_start..output_end], paths[cache_start..cache_end], win);
                        if acode != 0 { code = acode; break; }
                    }
                } else if !did_c_split {
                    if native_ov_used && !cache_active {
                        if !gp_overlap_write_stashed(paths[output_start..output_end]) { driver_error("cannot write output"); code = 1; break; }
                    } else if seed_ws && o.target == 0 && output.len > 0 {
                        var empty_b: u8[0] = [];
                        var k1: u8[1] = [0]; var o1: i64[1] = [0]; var l1: i64[1] = [output.len];
                        if !gp_watch_write_spliced(paths[output_start..output_end], output[..], empty_b[..], empty_b[..], k1[..], o1[..], l1[..], false) {
                            driver_error("cannot write output"); code = 1; break;
                        }
                    } else {
                        if !write_file(paths[output_start..output_end], output) { driver_error("cannot write output"); code = 1; break; }
                    }
                }
                var stored_artifact = false;
                if cache_active {
                    let cdir = paths[cache_start..cache_end];
                    driver_publish_life(cdir, !p.life_cache_hit && p.life_cert_hex_len == 64 && p.life_cert_data_len > 0,
                                        p.cache_probe_text[p.life_cert_hex_start..p.life_cert_hex_start + p.life_cert_hex_len],
                                        p.cache_probe_text[p.life_cert_data_start..p.life_cert_data_start + p.life_cert_data_len],
                                        !p.life_cache_hit && p.life_isl_hex_len == 64 && p.life_isl_data_len > 0,
                                        p.cache_probe_text[p.life_isl_hex_start..p.life_isl_hex_start + p.life_isl_hex_len],
                                        p.cache_probe_text[p.life_isl_data_start..p.life_isl_data_start + p.life_isl_data_len], win);
                    stored_artifact = driver_store_entry(p, o, cdir, cache_key, cache_mode, output);
                }
                let final_bytes = if native_ov_used { native_ov_out.wasm_len } else { output.len };
                let final_opt_ns = if native_ov_used { native_ov_out.optimize_ns } else if use_cloned_opt { cloned_opt_ns } else { optimized - checked };
                let final_bck_ns = if native_ov_used { native_ov_out.backend_ns } else if use_cloned_opt { cloned_gen_ns } else { generated - optimized };
                if stats_end > stats_start && !driver_stats(p, paths[stats_start..stats_end], final_bytes, parsed - started, checked - parsed, final_opt_ns, final_bck_ns, stored_artifact, false) {
                    driver_error("cannot write statistics"); code = 1; break;
                }
                if dependency_end > dependency_start && !driver_dependencies(p, paths[dependency_start..dependency_end]) { driver_error("cannot write dependency manifest"); code = 1; break; }
                if p.warnings.len > 0 { driver_diagnostics(p, o); }
                daemon_last_out_bytes = final_bytes;
                if seed_ws { ws_seed_baseline(p, ws_chk, ws, pre_sym_flags[..], pre_node_flags[..], ws_scope_parents.len, ws_pool_references.len, false); }
                if !o.run || link_shared { code = 0; break; }
                var command: u8[>..] = [];
                if o.target == 1 {
                    let use_lld = driver_use_lld(paths[cc_start..cc_end], win, mac);
                    if did_c_split && use_run_split {
                        if !driver_split_dir_build(command, paths[cc_start..cc_end], run_split_dir, run_binary,
                                                   o.optimization, p.jobs, paths[cache_start..cache_end], mac, use_lld) {
                            driver_error("cannot build split C units"); code = 1; break;
                        }
                    } else {
                        driver_run_build(command, o, paths[cc_start..cc_end], paths[output_start..output_end], run_binary, output, paths[cache_start..cache_end], win, mac);
                    }
                    let ccode = driver_exec(command, win); if ccode != 0 { code = ccode; break; }
                    command.clear();
                    driver_quote_exec(command, run_binary, win);
                    code = driver_exec(command, win);
                } else if is_aot {
                    code = driver_run_aot(o, paths[output_start..output_end], win);
                } else {
                    code = driver_run_wasm(o, paths[output_start..output_end], paths[cache_start..cache_end], win);
                }
            }
            if session_mode {
                // Compact superseded module versions in-place without wiping live checker/Wasm/ISL caches.
                if code == 0 && (watch_text.len > watch_probe_bytes.len * 3 / 2 + 524288 || watch_modules.len > watch_source_modules.len + 4) {
                    var old_to_new_mod: i32[>..] = [];
                    var old_to_new_node_off: i64[>..] = [];
                    if watch_compact_modules(old_to_new_mod, old_to_new_node_off) {
                        watch_chk_remap_modules(old_to_new_mod[..], old_to_new_node_off[..]);
                    }
                }
                if watch_text.len > watch_probe_bytes.len * 6 + 4194304 || watch_chk_nodes.len > 30000000 {
                    watch_modules.clear(); watch_tokens.clear(); watch_nodes.clear(); watch_text.clear();
                    watch_spellings.clear(); watch_spelling_index.clear(); watch_next_ident.clear();
                    watch_chk_clear();
                    watch_chk_clear_syn_cache();
                    cg_watch_wasm_clear();
                    life_isl_watch_clear();
                }
            }
        }
        if daemon_serve {
            daemon_last_failed = code != 0;
            if code == 0 && can_ws && ws.active && watch_probes.len > 0 {
                var arm_dp: i32[>..] = []; var arm_db: u8[>..] = []; var arm_ds: i64[>..] = []; var arm_dl: i64[>..] = [];
                watch_arm_probes(arm_dp, arm_db, arm_ds, arm_dl);
                daemon_stale_probes = arm_dp.len > 0;
            } else if code != 0 && !ran_fast {
                last_sig.clear();
                force_full = true;
            }
            gp_daemon_serve_finish(code);
            continue;
        }
        if !o.watch || watch_probes.len == 0 { return code; }
        let events = watch_arm_probes(dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
        if dirty_probes.len == 0 {
            write_stderr("goosew: watching for changes\n");
            watch_wait_dirty(events, dirty_probes, dirty_bytes, dirty_starts, dirty_lens);
        }
    }
}

struct NativeOverlapCtx {
    o: DriverOptions,
    jobs: i64,
    aot_jobs: i64,
    do_aot: bool,
    aot_bin: const u8[:],
    aot_wasm_path: const u8[:],
    aot_tmp_out: const u8[:],
    entry: i64, first_source: i64, node_extra_neg: i64,
    any_linear_type: bool,
    has_optional_operand: bool,
    has_unsafe_ref_cast: bool,
    // Read-only after typechecking: borrowed directly by gp_overlap_worker until gp_overlap_wait().
    text: u8[>..]&, sources: Source[>..]&, tokens: Token[>..]&,
    nodes: const Node[:], types: const Type[:], symbols: const Symbol[:],
    type_properties: const i8[:], builtin_symbols: const i64[:],
    node_extra_slots: const i32[:], node_extra_direct: const i32[:],
    node_extras: const NodeExtra[:], inline_sites: const InlineSite[:], function_order: const i64[:],
}
struct NativeOverlapOut {
    valid: bool = false,
    validated: bool = false,
    aot_prepared: bool = false,
    assumed_static_globs: bool = false,
    optimize_ns: i64 = 0,
    backend_ns: i64 = 0,
    wasm_len: i64 = 0,
    separate_stacks: i64 = 0,  // for the main thread to warn about
}
// Several threads met an error, or something that they can't check. Start
// again with the sources: one thread checks them, and reports what is wrong.
fn driver_restart_check(p: Program&, source: const u8[:], stdlib: const u8[:]) {
    var profile: i64[>..] = []; profile.append(p.region_profile);
    ws_program_clear(p); initialize_types(p);
    p.region_profile.append(profile); load_sources(p, source, stdlib, false);
}

fn native_overlap_allowed(p: const Program&, o: const DriverOptions&, daemon_serve: bool, session_mode: bool) -> bool {
    return gp_native_available() && p.jobs >= 2 && p.nodes.len >= 32768 &&
           !daemon_serve && !session_mode && !o.watch && !o.check && !o.dump_ir &&
           !o.shared && !o.library && !o.debug && !o.region_stats &&
           o.profile_arg < 0 && o.header_arg < 0 && o.emit_runtime_arg < 0 &&
           o.c_split_dir_arg < 0 && (o.target == 0 || (o.target == 1 && !o.run) || o.target == 2 || o.target == 3);
}

fn gp_overlap_copied() {}
fn gp_overlap_wait() -> bool { return false; }
fn gp_overlap_stash_bytes(bytes: const u8[:]) -> bool { return false; }
fn gp_overlap_write_stashed(path: const u8[:]) -> bool { return false; }
fn gp_overlap_take_stashed(dst: u8[>..]&) -> bool { return false; }
fn gp_overlap_drop_stashed() {}

fn gp_overlap_worker(ctx: const NativeOverlapCtx&, out: NativeOverlapOut&) {
    let o = ctx.o;
    let jobs = ctx.jobs;
    let aot_jobs = ctx.aot_jobs;
    let do_aot = ctx.do_aot;
    let h_entry = ctx.entry;
    let h_first_source = ctx.first_source;
    let h_node_extra_neg = ctx.node_extra_neg;
    let h_any_linear_type = ctx.any_linear_type;
    let h_has_optional_operand = ctx.has_optional_operand;
    let h_has_unsafe_ref_cast = ctx.has_unsafe_ref_cast;
    var aot_bin: u8[>..] = []; aot_bin.append(ctx.aot_bin);
    var aot_wasm_path: u8[>..] = []; aot_wasm_path.append(ctx.aot_wasm_path);
    var aot_tmp_out: u8[>..] = []; aot_tmp_out.append(ctx.aot_tmp_out);
    var nodes: Node[>..] = [];
    var types: Type[>..] = [];
    var symbols: Symbol[>..] = [];
    var type_properties: i8[>..] = []; type_properties.append(ctx.type_properties);
    var builtin_symbols: i64[>..] = []; builtin_symbols.append(ctx.builtin_symbols);
    var node_extra_slots: i32[>..] = [];
    var node_extra_direct: i32[>..] = [];
    var node_extras: NodeExtra[>..] = [];
    var function_order: i64[>..] = []; if ctx.function_order.len > 0 { function_order.append(ctx.function_order); }
    var inline_sites: InlineSite[>..] = []; if ctx.inline_sites.len > 0 { inline_sites.append(ctx.inline_sites); }
    var messages: u8[>..] = [];
    var type_buckets: TypeBucket[>..] = []; var type_links: TypeLink[>..] = [];
    var type_scan_marks: i64[>..] = []; var type_holds: i64[>..] = [];
    var enum_fixed_cache: i8[>..] = []; var token_columns: TokenColumn[>..] = [];
    var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var instantiation_stack: InstantiationSite[>..] = []; var region_profile: i64[>..] = [];
    var idents = IdentPool {};
    var cache_probes: CacheProbe[>..] = []; var cache_probe_text: u8[>..] = [];
    var coro_data = CoroData {};
    var diag_index = DiagnosticIndex {};
    var wp = Program {
        diag_index: diag_index,
        text: ctx.text, messages: messages, sources: ctx.sources, tokens: ctx.tokens,
        nodes: nodes, types: types, node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct,
        node_extras: node_extras, token_columns: token_columns, symbols: symbols,
        diagnostics: diagnostics, warnings: warnings, type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks,
        type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, function_order: function_order, instantiation_stack: instantiation_stack, region_profile: region_profile,
        idents: idents, cache_probes: cache_probes, cache_probe_text: cache_probe_text, coro: coro_data,
    };
    wp.jobs = jobs;
    // The C output names symbols by number, and growing tables is slow on Windows.
    wp.optimize_shared = o.target != 1 && !driver_is_windows();
    var tables = OptCopy { nodes: ctx.nodes, types: ctx.types, symbols: ctx.symbols, extra_slots: ctx.node_extra_slots,
                           extra_direct: ctx.node_extra_direct, extras: ctx.node_extras };
    opt_copy_program(wp, tables);
    gp_overlap_copied();
    wp.entry = h_entry; wp.first_decl_source = h_first_source;
    wp.node_extra_neg = h_node_extra_neg; wp.type_indexed = 0;
    wp.type_scan_stamp = 0; wp.any_linear_type = h_any_linear_type;
    wp.has_optional_operand = h_has_optional_operand; wp.has_unsafe_ref_cast = h_has_unsafe_ref_cast;
    driver_code_options(wp, o);
    wp.emission_needs_proof = false;

    let val_clean = check_validate_parallel(wp);
    out.validated = val_clean && wp.diagnostics.len == 0 && !wp.has_checked_checkfree;
    if !out.validated { out.valid = false; return; }

    var bytes: u8[>..] = [];
    let t0 = clock_ns();
    optimize_program(wp);
    let t1 = clock_ns();
    var assumed_static = false;
    if wp.diagnostics.len == 0 && !wp.emission_needs_proof {
        if o.target == 1 {
            assumed_static = cc_speculate_static_globals(wp);
            generate_c(wp, bytes);
        } else {
            generate_wasm(wp, bytes);
        }
    }
    let t2 = clock_ns();
    // The main thread repeats this one warning. Any other makes it generate the output again.
    let repeated: i64 = if wp.separate_stacks > 0 { 1 } else { 0 };
    let ok = !wp.emission_needs_proof && wp.diagnostics.len == 0 && wp.warnings.len == repeated && bytes.len > 0;
    out.separate_stacks = wp.separate_stacks;
    out.assumed_static_globs = assumed_static;
    out.optimize_ns = t1 - t0;
    out.backend_ns = t2 - t1;
    out.wasm_len = bytes.len;
    if ok && do_aot {
        var prepared = false;
        if write_file(aot_wasm_path, bytes) {
            var aot_cmd: u8[>..] = [];
            driver_quote(aot_cmd, aot_bin);
            driver_aot_append_flags(aot_cmd, o.target, o.optimization, aot_jobs);
            driver_quote(aot_cmd, aot_wasm_path);
            aot_cmd.append(" -o ");
            driver_quote(aot_cmd, aot_tmp_out);
            aot_cmd.append(" >/dev/null 2>&1");
            let rc = driver_exec(aot_cmd, false);
            delete_file(aot_wasm_path);
            if rc == 0 {
                prepared = true;
            } else {
                delete_file(aot_tmp_out);
            }
        }
        out.aot_prepared = prepared;
        out.valid = if prepared { true } else { gp_overlap_stash_bytes(bytes[..]) };
    } else if ok {
        out.aot_prepared = false;
        out.valid = gp_overlap_stash_bytes(bytes[..]);
    }
}

fn gp_overlap_start(ctx: const NativeOverlapCtx&, out: NativeOverlapOut&) -> bool {
    if out.wasm_len == -999999 { gp_overlap_worker(ctx, out); }
    return false;
}

// Run -O1/-O2 optimize_program + generate_wasm on a cloned Program snapshot so the
// resident watch/daemon session keeps p in clean pre-optimization state across edits.
fn driver_emit_cloned_opt(p: Program&, o: const DriverOptions&, output: u8[>..]&, opt_ns: i64&, gen_ns: i64&, patched: bool = false) {
    var text: u8[>..] = []; text.append(p.text);
    var messages: u8[>..] = []; messages.append(p.messages);
    var sources: Source[>..] = []; sources.append(p.sources);
    var tokens: Token[>..] = []; tokens.append(p.tokens);
    var nodes: Node[>..] = []; nodes.append(p.nodes);
    var types: Type[>..] = []; types.append(p.types);
    var symbols: Symbol[>..] = []; symbols.append(p.symbols);
    var type_properties: i8[>..] = []; type_properties.append(p.type_properties);
    var builtin_symbols: i64[>..] = []; builtin_symbols.append(p.builtin_symbols);
    var type_buckets: TypeBucket[>..] = []; type_buckets.append(p.type_buckets);
    var type_links: TypeLink[>..] = []; type_links.append(p.type_links);
    var type_scan_marks: i64[>..] = []; type_scan_marks.append(p.type_scan_marks);
    var type_holds: i64[>..] = []; type_holds.append(p.type_holds);
    var enum_fixed_cache: i8[>..] = []; enum_fixed_cache.append(p.enum_fixed_cache);
    var node_extra_slots: i32[>..] = []; node_extra_slots.append(p.node_extra_slots);
    var node_extra_direct: i32[>..] = []; node_extra_direct.append(p.node_extra_direct);
    var node_extras: NodeExtra[>..] = []; node_extras.append(p.node_extras);
    var token_columns: TokenColumn[>..] = []; token_columns.append(p.token_columns);
    var inline_sites: InlineSite[>..] = []; inline_sites.append(p.inline_sites);
    var function_order: i64[>..] = []; function_order.append(p.function_order);
    var region_profile: i64[>..] = []; region_profile.append(p.region_profile);
    var diagnostics: Diagnostic[>..] = []; var warnings: Diagnostic[>..] = [];
    var instantiation_stack: InstantiationSite[>..] = [];
    var idents = IdentPool {};
    var cache_probes: CacheProbe[>..] = []; var cache_probe_text: u8[>..] = [];
    var coro_data = CoroData {};
    var diag_index = DiagnosticIndex {};
    var wp = Program {
        diag_index: diag_index,
        text: text, messages: messages, sources: sources, tokens: tokens,
        nodes: nodes, types: types, node_extra_slots: node_extra_slots, node_extra_direct: node_extra_direct,
        node_extras: node_extras, token_columns: token_columns, symbols: symbols,
        diagnostics: diagnostics, warnings: warnings, type_properties: type_properties, builtin_symbols: builtin_symbols,
        type_buckets: type_buckets, type_links: type_links, type_scan_marks: type_scan_marks,
        type_holds: type_holds, enum_fixed_cache: enum_fixed_cache,
        inline_sites: inline_sites, function_order: function_order, instantiation_stack: instantiation_stack, region_profile: region_profile,
        idents: idents, cache_probes: cache_probes, cache_probe_text: cache_probe_text, coro: coro_data,
    };
    wp.entry = p.entry; wp.first_decl_source = p.first_decl_source;
    wp.node_extra_neg = p.node_extra_neg; wp.type_indexed = p.type_indexed;
    wp.type_scan_stamp = p.type_scan_stamp; wp.any_linear_type = p.any_linear_type;
    wp.saw_inline_checkfree = p.saw_inline_checkfree; wp.has_checked_checkfree = p.has_checked_checkfree;
    wp.unwinding = p.unwinding; wp.leaving_marked = p.leaving_marked;
    wp.has_optional_operand = p.has_optional_operand;
    wp.has_unsafe_ref_cast = p.has_unsafe_ref_cast;
    wp.unsafe_ref_cast_exact = !patched;
    wp.jobs = p.jobs; wp.check_only = p.check_only; driver_code_options(wp, o);
    wp.c_target = p.c_target; wp.c_host = p.c_host; wp.shared = p.shared; wp.separate_runtime = p.separate_runtime;
    let prev_watch = watch_active;
    watch_set_active(false);
    let t0 = clock_ns();
    optimize_program(wp);
    let t1 = clock_ns();
    if wp.diagnostics.len == 0 { generate_wasm(wp, output); }
    let t2 = clock_ns();
    watch_set_active(prev_watch);
    opt_ns = t1 - t0;
    gen_ns = t2 - t1;
    let base_msgs = p.messages.len;
    if wp.messages.len > base_msgs { p.messages.append(wp.messages[base_msgs..]); }
    if wp.diagnostics.len > 0 { p.diagnostics.append(wp.diagnostics); }
    if wp.warnings.len > 0 { p.warnings.append(wp.warnings); }
}
