//! goose-wasmtime module.wasm [--timing-json path] [--cache path | --no-cache] [-- program arguments]
//!
//! Runs a direct Goose WebAssembly module with Wasmtime, as
//! scripts/run_wasmtime.py does: stdin is the program's input, stdout its
//! output, stderr its error text, and the exit code its own (1 after a trap,
//! an abort or a host error).

use std::ffi::OsString;
use std::io::{Read, Write};
use std::os::unix::ffi::OsStringExt;
use std::path::PathBuf;
use std::process::exit;

use goose_wasmtime::pytext::normalized_path;
use goose_wasmtime::run::{bytes_of, os_error_text, path_of, read_file, run_module_entry_with_hosted_options, Outcome, HOSTED_STACK_BYTES};

const USAGE: &str = "usage: goose-wasmtime module.wasm [--entry name] [--fast-jit] [--threads N] [--timing-json path] [--cache path | --no-cache] [-- program arguments]";

struct Options {
    module: PathBuf,
    entry: Option<String>,
    fast_jit: bool,
    threads: Option<String>,
    timing_json: Option<PathBuf>,
    cache: Option<PathBuf>,
    /// What follows `--`: the program's arguments after its own name.
    arguments: Option<Vec<Vec<u8>>>,
}

fn usage_error(message: &str) -> ! {
    eprintln!("{USAGE}\ngoose-wasmtime: error: {message}");
    exit(2)
}

/// The command line, read as the Python runner's argparse reads it: options
/// anywhere before `--`, `--name value` or `--name=value`, and a path spelled
/// as pathlib spells it.
fn options() -> Options {
    let mut own: Vec<Vec<u8>> = std::env::args_os().skip(1).map(OsString::into_vec).collect();
    let arguments = own.iter().position(|argument| argument == b"--").map(|at| {
        let rest = own.split_off(at + 1);
        own.pop();
        rest
    });
    let (mut module, mut entry, mut threads_opt, mut timing_json, mut cache) = (None, None, None, None, None);
    let mut no_cache = false;
    let mut fast_jit = false;
    let mut unrecognized: Vec<String> = Vec::new();
    let mut own = own.into_iter();
    while let Some(argument) = own.next() {
        if argument.len() < 2 || argument[0] != b'-' {
            if module.is_none() {
                module = Some(argument);
            } else {
                unrecognized.push(String::from_utf8_lossy(&argument).into_owned());
            }
            continue;
        }
        let (name, mut value) = match argument.iter().position(|&byte| byte == b'=') {
            Some(at) if argument.starts_with(b"--") => (&argument[..at], Some(argument[at + 1..].to_vec())),
            _ => (&argument[..], None),
        };
        // A long option may be shortened to any prefix only it has.
        let named = |option: &[u8]| name.len() > 2 && option.starts_with(name);
        if (name == b"-h" || named(b"--help")) && value.is_none() {
            println!("{USAGE}\n\nRun direct Goose WebAssembly with Wasmtime. Stdin is the program's input.\n\n  --entry name        invoke this exported function after _start\n  --fast-jit          use Wasmtime Winch baseline compiler (falls back to Cranelift OptLevel::None + SinglePass)\n  --timing-json path  write engine timings to this file\n  --cache path        keep the compiled module in this file and reuse it for the same module bytes");
            exit(0);
        }
        if name == b"--no-cache" && value.is_none() {
            no_cache = true;
            continue;
        }
        if named(b"--fast-jit") && value.is_none() {
            fast_jit = true;
            continue;
        }
        let slot = if named(b"--entry") {
            &mut entry
        } else if named(b"--threads") {
            &mut threads_opt
        } else if named(b"--timing-json") {
            &mut timing_json
        } else if named(b"--cache") {
            &mut cache
        } else {
            unrecognized.push(String::from_utf8_lossy(&argument).into_owned());
            continue;
        };
        if value.is_none() {
            value = own.next();
        }
        match value {
            Some(value) => *slot = Some(value),
            None => usage_error(&format!("argument {}: expected one argument", String::from_utf8_lossy(name))),
        }
    }
    if no_cache && cache.is_some() {
        usage_error("--cache and --no-cache cannot be used together");
    }
    let Some(module) = module else { usage_error("the following arguments are required: module") };
    if !unrecognized.is_empty() {
        usage_error(&format!("unrecognized arguments: {}", unrecognized.join(" ")));
    }
    let path = |spelling: Vec<u8>| path_of(normalized_path(&spelling));
    let entry = entry.map(|bytes| String::from_utf8_lossy(&bytes).into_owned());
    let threads = threads_opt.map(|bytes| String::from_utf8_lossy(&bytes).into_owned());
    Options { module: path(module), entry, fast_jit, threads, timing_json: timing_json.map(path), cache: cache.map(path), arguments }
}

// What a module imports to read stdin. Reading it here waits for the end of
// the input, so a module that names none of these leaves it alone.
const STDIN_IMPORTS: [&[u8]; 4] = [b"bench_input", b"gs_os_read_line", b"gs_os_read_stdin", b"fd_read"];

fn section_length(data: &[u8], at: &mut usize) -> Option<usize> {
    let (mut value, mut shift) = (0usize, 0);
    loop {
        let byte = *data.get(*at)?;
        *at += 1;
        value |= ((byte & 0x7f) as usize) << shift;
        if byte < 0x80 {
            return Some(value);
        }
        shift += 7;
        if shift > 28 {
            return None;
        }
    }
}

/// The import section of a binary module; the whole of anything else.
fn imports(data: &[u8]) -> &[u8] {
    let mut at = 8;
    while data.starts_with(b"\0asm") && at < data.len() {
        let kind = data[at];
        at += 1;
        let Some(end) = section_length(data, &mut at).and_then(|length| at.checked_add(length)) else { return data };
        if end > data.len() {
            return data;
        }
        if kind == 2 {
            return &data[at..end];
        }
        at = end;
    }
    if data.starts_with(b"\0asm") { &[] } else { data }
}

fn reads_stdin(data: &[u8]) -> bool {
    let imports = imports(data);
    STDIN_IMPORTS.iter().any(|name| imports.windows(name.len()).any(|window| window == *name))
}

fn read_stdin(data: &[u8]) -> Result<Vec<u8>, String> {
    let mut input = Vec::new();
    if !reads_stdin(data) {
        return Ok(input);
    }
    std::io::stdin().lock().read_to_end(&mut input).map_err(|error| error.to_string())?;
    Ok(input)
}

fn module_resource_dir(module: &PathBuf) -> Option<Vec<u8>> {
    let resolved = std::fs::canonicalize(module).ok()?;
    let parent = resolved.parent()?;
    let mut bytes = bytes_of(parent);
    if !bytes.ends_with(b"/") {
        bytes.push(b'/');
    }
    Some(bytes)
}

fn run(options: &Options) -> Result<i64, String> {
    let resource_dir = module_resource_dir(&options.module);
    let outcome = if options.arguments.is_none() && options.entry.is_none() {
        let data = read_file(&options.module)?;
        run_module_entry_with_hosted_options(
            &data,
            read_stdin(&data)?,
            vec![b"program".to_vec()],
            false,
            options.cache.as_deref(),
            None,
            resource_dir,
            options.fast_jit,
        )?
    } else {
        // On a thread whose stack holds the Wasm stack the config allows.
        let hosted = || -> Result<Outcome, String> {
            let data = read_file(&options.module)?;
            let mut program = vec![bytes_of(&options.module)];
            if let Some(arguments) = &options.arguments {
                program.extend(arguments.iter().cloned());
            }
            run_module_entry_with_hosted_options(
                &data,
                read_stdin(&data)?,
                program,
                true,
                options.cache.as_deref(),
                options.entry.as_deref(),
                resource_dir.clone(),
                options.fast_jit,
            )
        };
        std::thread::scope(|scope| {
            std::thread::Builder::new()
                .stack_size(HOSTED_STACK_BYTES + (64 << 20))
                .spawn_scoped(scope, hosted)
                .map_err(|_| "can't start new thread".to_string())?
                .join()
                .unwrap_or_else(|_| Err("the host thread panicked".to_string()))
        })?
    };
    // A reader that has gone away is not this program's failure.
    let mut stdout = std::io::stdout().lock();
    let _ = stdout.write_all(&outcome.stdout).and_then(|()| stdout.flush());
    if !outcome.stderr.is_empty() {
        let _ = std::io::stderr().lock().write_all((outcome.stderr + "\n").as_bytes());
    }
    if let Some(path) = &options.timing_json {
        std::fs::write(path, outcome.timing.json()).map_err(|error| os_error_text(&error, path))?;
    }
    Ok(outcome.exit_code)
}

fn main() {
    let opts = options();
    if let Some(t) = &opts.threads {
        // SAFETY: called at startup before spawning any threads.
        unsafe { std::env::set_var("GOOSE_THREADS", t); }
    }
    let code = run(&opts).unwrap_or_else(|error| {
        eprintln!("direct Wasmtime host: {error}");
        1
    });
    exit(code as i32)
}
