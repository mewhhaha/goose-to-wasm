import driver;
import os;
import std;

// Pure-Goose multithreaded self-hosting compiler driver.
// Compiles `count` full copies of a Goose program (e.g. selfhost/main.goose ->
// Wasm64 -O2) across `workers` threads inside one process using plain upstream
// Goose `thread_fn`, `thread_spawn`, `thread_wait`, `qput`, and `qget`.
//
// Uses plain growable arrays (`u8[>..]`, `i8[>..]`) rather than frame-owner
// structs so Direct Wasm keeps full ordinary-owner codegen speed.

fn push_arg(bytes: u8[>..]&, starts: i64[>..]&, ends: i64[>..]&, text: const u8[:]) {
    starts.push(bytes.len);
    bytes.append(text);
    ends.push(bytes.len);
}

fn run_one_compile(source_path: const u8[:], stdlib_path: const u8[:], out_prefix: const u8[:], id: i64) -> i64 {
    var out_path: u8[>..] = [];
    out_path.append(out_prefix);
    out_path.push('_');
    out_path.format(id);
    out_path.append(".wasm");

    var arg_bytes: u8[>..] = [];
    var arg_starts: i64[>..] = [];
    var arg_ends: i64[>..] = [];
    push_arg(arg_bytes, arg_starts, arg_ends, "goosew");
    push_arg(arg_bytes, arg_starts, arg_ends, source_path);
    push_arg(arg_bytes, arg_starts, arg_ends, "--stdlib");
    push_arg(arg_bytes, arg_starts, arg_ends, stdlib_path);
    push_arg(arg_bytes, arg_starts, arg_ends, "--wasm-memory64");
    push_arg(arg_bytes, arg_starts, arg_ends, "-O2");
    push_arg(arg_bytes, arg_starts, arg_ends, "--jobs");
    push_arg(arg_bytes, arg_starts, arg_ends, "1");
    push_arg(arg_bytes, arg_starts, arg_ends, "-o");
    push_arg(arg_bytes, arg_starts, arg_ends, out_path);

    var arg_list: u8[:][>..] = [];
    for i in 0..arg_starts.len {
        arg_list.push(arg_bytes[arg_starts[i]..arg_ends[i]]);
    }
    var o = DriverOptions {};
    driver_options(o, arg_list);
    if o.bad { return 2; }
    return driver_run_session(arg_list, o, false, "");
}

fn pack_job(out: i8[>..]&, id: i64) {
    out.clear();
    let u = id as! u64;
    for i in 0..8 { out.push((((u >> (i * 8)) & 255) as u8) as! i8); }
}

fn unpack_job(job: const i8[:]) -> i64 {
    var u: u64 = 0;
    for i in 0..8 { u |= ((job[i] as! u8) as u64) << (i * 8); }
    return u as! i64;
}

thread_fn compile_worker(source_path: u8[>..], stdlib_path: u8[>..], out_prefix: u8[>..]) {
    loop {
        let job = qget<i8[>..]>();
        let id = unpack_job(job);
        if id < 0 { break; }
        let rc = run_one_compile(source_path, stdlib_path, out_prefix, id);
        qput(rc);
    }
}

fn main() {
    let raw_args = args();
    var workers: i64 = hardware_threads();
    var count: i64 = 8;
    var source_path: u8[>..] = [];
    var stdlib_path: u8[>..] = [];
    var out_prefix: u8[>..] = [];
    if raw_args.len > 1 { let v, ok = parse_int(raw_args[1]); if ok && v > 0 { workers = v; } }
    if raw_args.len > 2 { let v, ok = parse_int(raw_args[2]); if ok && v > 0 { count = v; } }
    if raw_args.len > 3 { source_path.append(raw_args[3]); } else { source_path.append("selfhost/main.goose"); }
    if raw_args.len > 4 { stdlib_path.append(raw_args[4]); } else { stdlib_path.append("stdlib"); }
    if raw_args.len > 5 { out_prefix.append(raw_args[5]); } else { out_prefix.append("/tmp/selfhost_mt"); }
    if workers > count { workers = count; }

    let t0 = clock_ns();
    var failures: i64 = 0;
    if workers <= 1 {
        for id in 0..count {
            let rc = run_one_compile(source_path, stdlib_path, out_prefix, id);
            if rc != 0 { failures += 1; }
        }
    } else {
        var tids: i64[>..] = [];
        for _ in 0..workers {
            tids.push(thread_spawn(compile_worker, copy(source_path), copy(stdlib_path), copy(out_prefix)));
        }
        var job: i8[>..] = [];
        for id in 0..count {
            pack_job(job, id);
            qput(job);
        }
        pack_job(job, -1);
        for _ in 0..workers { qput(job); }
        for _ in 0..count {
            let rc = qget<i64>();
            if rc != 0 { failures += 1; }
        }
        for tid in tids { thread_wait(tid); }
    }
    let t1 = clock_ns();
    let elapsed_ms = (t1 - t0) as f64 / 1000000.0;
    var line: u8[>..] = [];
    line.append("workers="); line.format(workers);
    line.append(" count="); line.format(count);
    line.append(" failures="); line.format(failures);
    line.append(" ms="); line.format(elapsed_ms);
    line.push('\n');
    write_stdout(line);
    if failures != 0 { exit(1); }
}
