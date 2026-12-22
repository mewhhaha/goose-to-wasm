//! Running one module: the engine configuration, the compiled-module cache,
//! instantiation, `_start`, and what the run left behind. Follows `run_module`
//! in scripts/run_wasmtime.py step for step, so that the timing covers the
//! same work and a failure at any step reads the same.

use std::ffi::OsString;
use std::fs;
use std::io;
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use sha2::{Digest, Sha256};
use wasmtime::{Config, Engine, Error, Extern, Func, Instance, Linker, Module, OptLevel, RegallocAlgorithm, Result, Store, Strategy, Val};

use crate::host::{define_imports, failure, threads, Host, HostFailure, ProgramExit};
use crate::pytext::{normalized_path, repr_str};

/// A program given arguments (the compiler compiled to Wasm among them) may
/// recurse deeply and may hold a 64-bit memory far larger than what it
/// touches: it gets this much stack, and this much address space reserved up
/// front so that growing the memory never moves it.
pub const HOSTED_STACK_BYTES: usize = 512 << 20;
pub const HOSTED_RESERVATION_BYTES: u64 = 1 << 40;
#[cfg(target_pointer_width = "64")]
pub const DEFAULT_SPARSE_RESERVATION_BYTES: u64 = 256 << 30;
#[cfg(target_pointer_width = "64")]
pub const POOLED_MAX_PER_MEMORY_RESERVATION_BYTES: u64 = 4 << 30;
#[cfg(target_pointer_width = "64")]
pub const POOLED_TOTAL_RESERVATION_BUDGET_BYTES: u64 = 64 << 30;
#[cfg(target_pointer_width = "64")]
pub const HOSTED_POOLED_TOTAL_RESERVATION_BUDGET_BYTES: u64 = 256 << 30;

fn read_uleb(bytes: &[u8], pos: &mut usize) -> Option<u64> {
    let mut result: u64 = 0;
    let mut shift: u32 = 0;
    while *pos < bytes.len() {
        let byte = bytes[*pos];
        *pos += 1;
        if shift >= 64 || (shift == 63 && (byte & 0x7e) != 0) {
            return None;
        }
        result |= u64::from(byte & 0x7f) << shift;
        if (byte & 0x80) == 0 {
            return Some(result);
        }
        shift += 7;
    }
    None
}

fn skip_limits(bytes: &[u8], pos: &mut usize) -> Option<()> {
    let flags = *bytes.get(*pos)?;
    *pos += 1;
    let _min = read_uleb(bytes, pos)?;
    if (flags & 0x01) != 0 {
        let _max = read_uleb(bytes, pos)?;
    }
    if (flags & 0x08) != 0 {
        let _page_size_log2 = read_uleb(bytes, pos)?;
    }
    Some(())
}

/// Counts imported and defined memories in a Wasm binary so multi-memory
/// modules do not multiply a 256 GiB / 1 TiB single-memory sparse reservation
/// across every pooled bank.
pub fn wasm_memory_count(data: &[u8]) -> usize {
    if data.len() < 8 || &data[..8] != b"\0asm\x01\0\0\0" {
        return 1;
    }
    let mut pos = 8;
    let mut count = 0usize;
    while pos < data.len() {
        let id = data[pos];
        pos += 1;
        let Some(size) = read_uleb(data, &mut pos).and_then(|v| usize::try_from(v).ok()) else {
            break;
        };
        let Some(end) = pos.checked_add(size) else {
            break;
        };
        if end > data.len() {
            break;
        }
        let section = &data[pos..end];
        pos = end;
        if id == 2 {
            let mut sp = 0;
            if let Some(n) = read_uleb(section, &mut sp) {
                for _ in 0..n {
                    let Some(mlen) = read_uleb(section, &mut sp).and_then(|v| usize::try_from(v).ok()) else { break; };
                    sp = sp.saturating_add(mlen);
                    let Some(nlen) = read_uleb(section, &mut sp).and_then(|v| usize::try_from(v).ok()) else { break; };
                    sp = sp.saturating_add(nlen);
                    let Some(&kind) = section.get(sp) else { break; };
                    sp += 1;
                    match kind {
                        0x00 => { if read_uleb(section, &mut sp).is_none() { break; } }
                        0x01 => {
                            sp = sp.saturating_add(1);
                            if skip_limits(section, &mut sp).is_none() { break; }
                        }
                        0x02 => {
                            count = count.saturating_add(1);
                            if skip_limits(section, &mut sp).is_none() { break; }
                        }
                        0x03 => { sp = sp.saturating_add(2); }
                        0x04 => {
                            sp = sp.saturating_add(1);
                            if read_uleb(section, &mut sp).is_none() { break; }
                        }
                        _ => break,
                    }
                }
            }
        } else if id == 5 {
            let mut sp = 0;
            if let Some(n) = read_uleb(section, &mut sp).and_then(|v| usize::try_from(v).ok()) {
                count = count.saturating_add(n);
            }
            break;
        } else if id > 5 {
            break;
        }
    }
    count.max(1)
}

pub fn module_reservation_bytes(data: &[u8], hosted: bool) -> u64 {
    #[cfg(target_pointer_width = "64")]
    {
        let memories = wasm_memory_count(data);
        if memories > 1 {
            let budget = if hosted {
                HOSTED_POOLED_TOTAL_RESERVATION_BUDGET_BYTES
            } else {
                POOLED_TOTAL_RESERVATION_BUDGET_BYTES
            };
            let per_memory = (budget / (memories as u64)).min(POOLED_MAX_PER_MEMORY_RESERVATION_BYTES);
            return per_memory & !0xffff;
        }
        if hosted { HOSTED_RESERVATION_BYTES } else { DEFAULT_SPARSE_RESERVATION_BYTES }
    }
    #[cfg(not(target_pointer_width = "64"))]
    {
        if hosted { HOSTED_RESERVATION_BYTES } else { 0 }
    }
}

/// The Wasmtime this host is built with, read from Cargo.lock by build.rs.
pub const WASMTIME_VERSION: &str = env!("GOOSE_WASMTIME_VERSION");

pub fn create_config(hosted: bool) -> Config {
    create_config_with_options(hosted, false)
}

pub fn create_config_with_options(hosted: bool, fast_jit: bool) -> Config {
    #[cfg(target_pointer_width = "64")]
    let reservation = if hosted { HOSTED_RESERVATION_BYTES } else { DEFAULT_SPARSE_RESERVATION_BYTES };
    #[cfg(not(target_pointer_width = "64"))]
    let reservation = if hosted { HOSTED_RESERVATION_BYTES } else { 0 };
    create_config_with_reservation(hosted, fast_jit, reservation)
}

pub fn create_config_with_reservation(hosted: bool, fast_jit: bool, reservation: u64) -> Config {
    let mut config = Config::new();
    if fast_jit {
        config.cranelift_opt_level(OptLevel::None);
        config.cranelift_regalloc_algorithm(RegallocAlgorithm::SinglePass);
    } else {
        config.cranelift_opt_level(OptLevel::Speed);
    }
    config.wasm_memory64(true);
    config.wasm_multi_memory(true);
    config.wasm_custom_page_sizes(true);
    config.wasm_tail_call(true);
    config.wasm_exceptions(true);
    config.wasm_simd(true);
    config.wasm_bulk_memory(true);
    config.wasm_multi_value(true);
    // Threads are off, as the Python runner sets them: this build of the
    // crate leaves the `threads` feature out, which removes the proposal.
    config.wasm_relaxed_simd(false);
    if hosted {
        // Wasmtime refuses a Wasm stack larger than its fiber stack size.
        config.async_stack_size(HOSTED_STACK_BYTES + (1 << 20));
        config.max_wasm_stack(HOSTED_STACK_BYTES);
    }
    if reservation > 0 {
        config.memory_reservation(reservation);
    }
    config
}

pub fn create_winch_config(hosted: bool) -> Config {
    #[cfg(target_pointer_width = "64")]
    let reservation = if hosted { HOSTED_RESERVATION_BYTES } else { DEFAULT_SPARSE_RESERVATION_BYTES };
    #[cfg(not(target_pointer_width = "64"))]
    let reservation = if hosted { HOSTED_RESERVATION_BYTES } else { 0 };
    create_winch_config_with_reservation(hosted, reservation)
}

pub fn create_winch_config_with_reservation(hosted: bool, reservation: u64) -> Config {
    let mut config = Config::new();
    config.strategy(Strategy::Winch);
    config.wasm_memory64(true);
    config.wasm_simd(true);
    config.wasm_bulk_memory(true);
    config.wasm_multi_value(true);
    // Proposals not yet supported by Wasmtime's Winch baseline compiler.
    // Modules that use them fail fast during validation and fall back to
    // Cranelift OptLevel::None + SinglePass.
    config.wasm_tail_call(false);
    config.wasm_custom_page_sizes(false);
    config.wasm_exceptions(false);
    config.wasm_function_references(false);
    config.wasm_gc(false);
    config.wasm_relaxed_simd(false);
    if hosted {
        config.async_stack_size(HOSTED_STACK_BYTES + (1 << 20));
        config.max_wasm_stack(HOSTED_STACK_BYTES);
    }
    if reservation > 0 {
        config.memory_reservation(reservation);
    }
    config
}

pub struct Timing {
    pub optimization: &'static str,
    pub compile_instantiate_ns: u128,
    pub start_function_ns: u128,
    pub engine_total_ns: u128,
}

impl Timing {
    /// The JSON the Python runner writes, key for key.
    pub fn json(&self) -> String {
        format!(
            "{{\n  \"engine\": \"Wasmtime\",\n  \"wasmtime\": \"{WASMTIME_VERSION}\",\n  \"optimization\": \"{}\",\n  \
             \"compile_instantiate_ns\": {},\n  \"start_function_ns\": {},\n  \"engine_total_ns\": {}\n}}\n",
            self.optimization, self.compile_instantiate_ns, self.start_function_ns, self.engine_total_ns
        )
    }
}

pub struct Outcome {
    pub stdout: Vec<u8>,
    /// What the program wrote to stderr, then the error if the run failed.
    pub stderr: String,
    pub exit_code: i64,
    pub timing: Timing,
}

/// Runs a module on `stdin`. `arguments` are what the program's os.arg sees,
/// the program first. `cache` is a file this host keeps the compiled module
/// in, beside the SHA-256 of the module it was compiled from.
///
/// An `Err` is a failure of the host itself after the run, which the Python
/// runner does not survive either: the region profile could not be written.
pub fn run_module(
    data: &[u8],
    stdin: Vec<u8>,
    arguments: Vec<Vec<u8>>,
    config: &Config,
    cache: Option<&Path>,
) -> std::result::Result<Outcome, String> {
    run_module_entry(data, stdin, arguments, config, cache, None)
}

pub fn run_module_entry(
    data: &[u8],
    stdin: Vec<u8>,
    arguments: Vec<Vec<u8>>,
    config: &Config,
    cache: Option<&Path>,
    entry: Option<&str>,
) -> std::result::Result<Outcome, String> {
    run_module_entry_with_resource_dir(data, stdin, arguments, config, cache, entry, None)
}

pub fn run_module_entry_with_resource_dir(
    data: &[u8],
    stdin: Vec<u8>,
    arguments: Vec<Vec<u8>>,
    config: &Config,
    cache: Option<&Path>,
    entry: Option<&str>,
    resource_dir: Option<Vec<u8>>,
) -> std::result::Result<Outcome, String> {
    run_module_entry_with_options(data, stdin, arguments, config, cache, entry, resource_dir, false)
}

pub fn run_module_entry_with_options(
    data: &[u8],
    stdin: Vec<u8>,
    arguments: Vec<Vec<u8>>,
    config: &Config,
    cache: Option<&Path>,
    entry: Option<&str>,
    resource_dir: Option<Vec<u8>>,
    fast_jit: bool,
) -> std::result::Result<Outcome, String> {
    let winch_config = fast_jit.then(|| create_winch_config(false));
    #[cfg(target_pointer_width = "64")]
    let reservation_cap = DEFAULT_SPARSE_RESERVATION_BYTES;
    #[cfg(not(target_pointer_width = "64"))]
    let reservation_cap = 0u64;
    run_module_entry_inner(data, Some(stdin), arguments, config, winch_config.as_ref(), cache, entry, resource_dir, fast_jit, reservation_cap)
}

/// With no supplied input, read process stdin on the first guest request.
pub fn run_module_entry_with_hosted_options(
    data: &[u8],
    stdin: impl Into<Option<Vec<u8>>>,
    arguments: Vec<Vec<u8>>,
    hosted: bool,
    cache: Option<&Path>,
    entry: Option<&str>,
    resource_dir: Option<Vec<u8>>,
    fast_jit: bool,
) -> std::result::Result<Outcome, String> {
    let reservation_cap = module_reservation_bytes(data, hosted);
    let config = create_config_with_reservation(hosted, fast_jit, reservation_cap);
    let winch_config = fast_jit.then(|| create_winch_config_with_reservation(hosted, reservation_cap));
    run_module_entry_inner(data, stdin.into(), arguments, &config, winch_config.as_ref(), cache, entry, resource_dir, fast_jit, reservation_cap)
}

#[cfg(target_os = "linux")]
fn advise_sparse_nohugepage(store: &mut Store<Host>, instance: Instance, reservation_cap: u64) {
    if instance.get_export(&mut *store, "goose.region_meta").is_none() {
        return;
    }
    let Some(mem) = instance.get_memory(&mut *store, "memory") else {
        return;
    };
    let ty = mem.ty(&*store);
    let page_bytes = ty.page_size();
    let cur_bytes = mem.data_size(&*store);
    let cap_bytes = if reservation_cap > 0 { reservation_cap } else { cur_bytes as u64 };
    let max_bytes = ty
        .maximum()
        .and_then(|pages| pages.checked_mul(page_bytes))
        .map(|bytes| usize::try_from(bytes.min(cap_bytes)).unwrap_or(cur_bytes))
        .unwrap_or(cur_bytes);
    let span = max_bytes.max(cur_bytes);
    let base = mem.data_ptr(&*store);
    if !base.is_null() && span > 0 {
        unsafe {
            let _ = libc::madvise(base.cast::<libc::c_void>(), span, libc::MADV_NOHUGEPAGE);
        }
    }
}

#[cfg(not(target_os = "linux"))]
fn advise_sparse_nohugepage(_store: &mut Store<Host>, _instance: Instance, _reservation_cap: u64) {}

fn run_module_entry_inner(
    data: &[u8],
    stdin: Option<Vec<u8>>,
    arguments: Vec<Vec<u8>>,
    config: &Config,
    winch_config: Option<&Config>,
    cache: Option<&Path>,
    entry: Option<&str>,
    resource_dir: Option<Vec<u8>>,
    fast_jit: bool,
    reservation_cap: u64,
) -> std::result::Result<Outcome, String> {
    let mut initial = Host::with_input(stdin, arguments.clone());
    initial.resource_dir = resource_dir.clone();
    let mut host = Some(initial);
    let mut store: Option<Store<Host>> = None;
    let mut instance: Option<Instance> = None;
    let mut thread_rt: Option<Arc<threads::ThreadRuntime>> = None;
    let mut shared_out: Option<Arc<Mutex<Vec<u8>>>> = None;
    let mut shared_err: Option<Arc<Mutex<Vec<u8>>>> = None;
    let shared_region_peaks: Arc<Mutex<Vec<(i128, i128)>>> = Arc::new(Mutex::new(Vec::new()));
    let want_region_stats = region_stats_requested();
    let started = Instant::now();
    let mut instantiated = started;
    let mut return_code: i64 = 0;
    let mut optimization: &'static str = if fast_jit { "cranelift fast-jit" } else { "cranelift speed" };
    let result = (|| -> Result<()> {
        let (engine, module, selected_opt) = load_engine_and_module(config, winch_config, data, cache, fast_jit)?;
        optimization = selected_opt;
        let mut h = host.take().expect("the host state is unused");
        if module.get_export("goose.worker").is_some() {
            let rt = threads::ThreadRuntime::new(None);
            let s_out = Arc::new(Mutex::new(Vec::new()));
            let s_err = Arc::new(Mutex::new(Vec::new()));
            let eng_c = engine.clone();
            let mod_c = module.clone();
            let rt_c = Arc::clone(&rt);
            let out_c = Arc::clone(&s_out);
            let err_c = Arc::clone(&s_err);
            let args_c = arguments.clone();
            let rdir_c = resource_dir.clone();
            let peaks_c = want_region_stats.then(|| Arc::clone(&shared_region_peaks));
            rt.set_runner(Arc::new(move |run_id, worker_id, packet, contained| {
                run_worker_wasmtime(
                    &eng_c,
                    &mod_c,
                    Arc::clone(&rt_c),
                    Arc::clone(&out_c),
                    Arc::clone(&err_c),
                    peaks_c.clone(),
                    args_c.clone(),
                    rdir_c.clone(),
                    run_id,
                    worker_id,
                    packet,
                    contained,
                    reservation_cap,
                )
            }));
            h.threads = Some(Arc::clone(&rt));
            h.shared_out = Some(Arc::clone(&s_out));
            h.shared_err = Some(Arc::clone(&s_err));
            thread_rt = Some(rt);
            shared_out = Some(s_out);
            shared_err = Some(s_err);
        }
        let store = store.insert(Store::new(&engine, h));
        let mut linker = Linker::new(&engine);
        define_imports(&mut linker, &module)?;
        let instance = *instance.insert(linker.instantiate(&mut *store, &module)?);
        advise_sparse_nohugepage(store, instance, reservation_cap);
        let export = |store: &mut Store<Host>, name: &str| match instance.get_export(&mut *store, name) {
            Some(Extern::Func(function)) => Ok(function),
            // What Python makes of calling another kind of export, and of a
            // missing one.
            Some(Extern::Global(_)) => Err(failure("'Global' object is not callable")),
            Some(Extern::Memory(_)) => Err(failure("'Memory' object is not callable")),
            Some(Extern::Table(_)) => Err(failure("'Table' object is not callable")),
            _ => Err(failure(format!("'{name}'"))),
        };
        if instance.get_export(&mut *store, "__set_stack_limits").is_some() {
            let initialize = export(store, "emscripten_stack_init")?;
            call(store, initialize, &[])?;
            let (set, base, end) = (
                export(store, "__set_stack_limits")?,
                export(store, "emscripten_stack_get_base")?,
                export(store, "emscripten_stack_get_end")?,
            );
            let limits = [call(store, base, &[])?, call(store, end, &[])?].concat();
            call(store, set, &limits)?;
        }
        instantiated = Instant::now();
        if let Some(entry_name) = entry {
            if let Some(Extern::Func(start)) = instance.get_export(&mut *store, "_start") {
                call(store, start, &[])?;
            }
            let func = export(store, entry_name)?;
            let values = call(store, func, &[])?;
            return_code = match values.first() {
                Some(Val::I32(code)) => i64::from(*code),
                Some(Val::I64(code)) => *code,
                _ => 0,
            };
        } else {
            let start = export(store, "_start")?;
            call(store, start, &[])?;
        }
        if let Some(rt) = &thread_rt {
            if let Some(fatal) = rt.join_all() {
                match fatal {
                    threads::WorkerOutcome::Ok => {}
                    threads::WorkerOutcome::Exit(code) => return Err(Error::new(ProgramExit(i64::from(code)))),
                    threads::WorkerOutcome::Abort(msg) => return Err(failure(msg)),
                }
            }
        }
        Ok(())
    })();
    if let Some(rt) = &thread_rt {
        if let Err(err) = &result {
            let (code, text) = describe(err);
            if err.is::<ProgramExit>() {
                rt.shutdown_fatal(threads::WorkerOutcome::Exit(code as i32));
            } else {
                rt.shutdown_fatal(threads::WorkerOutcome::Abort(text));
            }
        }
        let _ = rt.join_all();
    }
    let ended = Instant::now();
    let (exit_code, error) = match result {
        Ok(()) => (return_code, String::new()),
        Err(error) => describe(&error),
    };
    let (mut stdout, mut errors) = (Vec::new(), Vec::new());
    if let Some(store) = &mut store {
        if let Some(instance) = instance {
            let worker_peaks = shared_region_peaks.lock().unwrap_or_else(|e| e.into_inner()).clone();
            if let Some(line) = region_stats(store, instance, &worker_peaks)? {
                store.data_mut().write_err(line.as_bytes());
            }
        }
        stdout = std::mem::take(&mut store.data_mut().out);
        errors = std::mem::take(&mut store.data_mut().err);
    }
    if let Some(s_out) = shared_out {
        stdout.extend_from_slice(&s_out.lock().unwrap());
    }
    if let Some(s_err) = shared_err {
        errors.extend_from_slice(&s_err.lock().unwrap());
    }
    Ok(Outcome {
        stdout,
        stderr: String::from_utf8_lossy(&errors).into_owned() + &error,
        exit_code,
        timing: Timing {
            optimization,
            compile_instantiate_ns: (instantiated - started).as_nanos(),
            start_function_ns: (ended - instantiated).as_nanos(),
            engine_total_ns: (ended - started).as_nanos(),
        },
    })
}

/// The exit code and error text of a failed run: the program's own exit, a
/// host failure by its words, anything else as Wasmtime describes it (the
/// text its C interface gives the Python runner).
fn describe(error: &Error) -> (i64, String) {
    if let Some(ProgramExit(code)) = error.downcast_ref() {
        (*code, String::new())
    } else if let Some(HostFailure(text)) = error.downcast_ref() {
        (1, text.clone())
    } else {
        (1, format!("{error:?}"))
    }
}

fn call(store: &mut Store<Host>, function: Func, arguments: &[Val]) -> Result<Vec<Val>> {
    let mut results: Vec<Val> = function.ty(&*store).results().map(|_| Val::I32(0)).collect();
    function.call(&mut *store, arguments, &mut results)?;
    Ok(results)
}

#[allow(clippy::too_many_arguments)]
fn run_worker_wasmtime(
    engine: &Engine,
    module: &Module,
    rt: Arc<threads::ThreadRuntime>,
    shared_out: Arc<Mutex<Vec<u8>>>,
    shared_err: Arc<Mutex<Vec<u8>>>,
    shared_region_peaks: Option<Arc<Mutex<Vec<(i128, i128)>>>>,
    arguments: Vec<Vec<u8>>,
    resource_dir: Option<Vec<u8>>,
    run_id: i64,
    worker_id: i32,
    threads::WorkerPacket { bytes: packet, arrays }: threads::WorkerPacket,
    contained: bool,
    reservation_cap: u64,
) -> threads::WorkerOutcome {
    let outcome = (|| -> Result<()> {
        let mut h = Host::new(Vec::new(), arguments);
        h.resource_dir = resource_dir;
        h.threads = Some(rt);
        h.self_thread_id = Some(run_id);
        h.worker_arrays = arrays;
        h.shared_out = Some(shared_out);
        h.shared_err = Some(shared_err);
        h.contained = contained;
        let mut store = Store::new(engine, h);
        let mut linker = Linker::new(engine);
        define_imports(&mut linker, module)?;
        let instance = linker.instantiate(&mut store, module)?;
        advise_sparse_nohugepage(&mut store, instance, reservation_cap);
        let Some(Extern::Memory(mem)) = instance.get_export(&mut store, "memory") else {
            return Err(failure("worker module missing memory export"));
        };
        let is_64 = mem.ty(&store).is_64();
        let ptr_val = if packet.is_empty() {
            if is_64 { Val::I64(0) } else { Val::I32(0) }
        } else {
            let Some(Extern::Func(alloc_fn)) = instance.get_export(&mut store, "goose.packet_alloc") else {
                return Err(failure("worker module missing goose.packet_alloc export"));
            };
            let len_i32 = i32::try_from(packet.len()).map_err(|_| failure("worker packet exceeds 2 GiB"))?;
            let res = call(&mut store, alloc_fn, &[Val::I32(len_i32)])?;
            let ptr_usize = match res.first() {
                Some(Val::I32(p)) => (*p as u32) as usize,
                Some(Val::I64(p)) => usize::try_from(*p).map_err(|_| failure("invalid packet address"))?,
                _ => return Err(failure("goose.packet_alloc did not return address")),
            };
            let data = mem.data_mut(&mut store);
            let end = ptr_usize.checked_add(packet.len()).ok_or_else(|| failure("packet overflows memory"))?;
            if end > data.len() {
                return Err(failure("packet overflows worker memory"));
            }
            data[ptr_usize..end].copy_from_slice(&packet);
            res[0]
        };
        let Some(Extern::Func(worker_fn)) = instance.get_export(&mut store, "goose.worker") else {
            return Err(failure("worker module missing goose.worker export"));
        };
        let plen_i32 = i32::try_from(packet.len()).map_err(|_| failure("worker packet exceeds 2 GiB"))?;
        let call_res = call(&mut store, worker_fn, &[Val::I32(worker_id), ptr_val, Val::I32(plen_i32)]);
        if let Some(peaks_arc) = shared_region_peaks {
            if let Some((count, _, used)) = read_region_usage(&mut store, instance) {
                let mut guard = peaks_arc.lock().unwrap_or_else(|e| e.into_inner());
                let need = usize::try_from(count).unwrap_or(0);
                if guard.len() < need {
                    guard.resize(need, (0, 0));
                }
                for (held, region, room) in used {
                    if let Ok(idx) = usize::try_from(region) {
                        if idx < guard.len() && held > guard[idx].0 {
                            guard[idx] = (held, room);
                        }
                    }
                }
            }
        }
        call_res?;
        Ok(())
    })();
    match outcome {
        Ok(()) => threads::WorkerOutcome::Ok,
        Err(error) => {
            if let Some(ProgramExit(code)) = error.downcast_ref() {
                threads::WorkerOutcome::Exit(*code as i32)
            } else if let Some(HostFailure(text)) = error.downcast_ref() {
                threads::WorkerOutcome::Abort(text.clone())
            } else {
                let text = format!("{error:?}");
                if text.contains("integer divide by zero") || text.contains("integer overflow") {
                    threads::WorkerOutcome::Abort("division by zero (line 0)".to_string())
                } else {
                    threads::WorkerOutcome::Abort(format!("{text} (line 0)"))
                }
            }
        }
    }
}

fn cache_stamp_path(cache: &Path) -> PathBuf {
    let mut stamp = cache.as_os_str().to_owned();
    stamp.push(".sha256");
    PathBuf::from(stamp)
}

fn save_cached_module(cache: &Path, stamp: &Path, expected: &str, module: &Module) -> Result<()> {
    replace_file(cache, &module.serialize()?)?;
    replace_file(stamp, format!("{expected}\n").as_bytes())?;
    Ok(())
}

fn load_engine_and_module(
    config: &Config,
    winch_config: Option<&Config>,
    data: &[u8],
    cache: Option<&Path>,
    fast_jit: bool,
) -> Result<(Engine, Module, &'static str)> {
    if !fast_jit {
        let engine = Engine::new(config)?;
        let module = load_module(&engine, data, cache, None)?;
        return Ok((engine, module, "cranelift speed"));
    }

    let cached_info = cache.map(|path| {
        let digest: String = Sha256::digest(data).iter().map(|byte| format!("{byte:02x}")).collect();
        let stamp_path = cache_stamp_path(path);
        let existing = if path.is_file() && stamp_path.is_file() {
            fs::read_to_string(&stamp_path).ok().map(|text| text.trim().to_owned())
        } else {
            None
        };
        (path, stamp_path, digest, existing)
    });

    if let Some(wcfg) = winch_config {
        if let Some((path, _, digest, existing)) = &cached_info {
            let winch_stamp = format!("winch-fast-jit:{digest}");
            let cranelift_stamp = format!("cranelift-fast-jit:{digest}");
            if existing.as_deref() == Some(winch_stamp.as_str()) {
                if let Ok(engine) = Engine::new(wcfg) {
                    // SAFETY: the file is this host's own output for these module bytes and stamp.
                    if let Ok(module) = unsafe { Module::deserialize_file(&engine, path) } {
                        return Ok((engine, module, "winch fast-jit"));
                    }
                }
            } else if existing.as_deref() == Some(cranelift_stamp.as_str()) {
                let engine = Engine::new(config)?;
                // SAFETY: the file is this host's own output for these module bytes and stamp.
                if let Ok(module) = unsafe { Module::deserialize_file(&engine, path) } {
                    return Ok((engine, module, "cranelift fast-jit"));
                }
            }
        }
        if let Ok(engine) = Engine::new(wcfg) {
            if let Ok(module) = Module::from_binary(&engine, data) {
                if let Some((path, stamp_path, digest, _)) = &cached_info {
                    save_cached_module(path, stamp_path, &format!("winch-fast-jit:{digest}"), &module)?;
                }
                return Ok((engine, module, "winch fast-jit"));
            }
        }
    }

    let engine = Engine::new(config)?;
    let module = if let Some((path, stamp_path, digest, existing)) = &cached_info {
        let expected = format!("cranelift-fast-jit:{digest}");
        if existing.as_deref() == Some(expected.as_str()) {
            // SAFETY: the file is this host's own output for these module bytes and stamp.
            if let Ok(module) = unsafe { Module::deserialize_file(&engine, path) } {
                return Ok((engine, module, "cranelift fast-jit"));
            }
        }
        let module = Module::from_binary(&engine, data)?;
        save_cached_module(path, stamp_path, &expected, &module)?;
        module
    } else {
        Module::from_binary(&engine, data)?
    };
    Ok((engine, module, "cranelift fast-jit"))
}

fn load_module(engine: &Engine, data: &[u8], cache: Option<&Path>, prefix: Option<&str>) -> Result<Module> {
    let Some(cache) = cache else {
        return Module::from_binary(engine, data);
    };
    let digest: String = Sha256::digest(data).iter().map(|byte| format!("{byte:02x}")).collect();
    let expected = match prefix {
        Some(tag) => format!("{tag}:{digest}"),
        None => digest,
    };
    let stamp = cache_stamp_path(cache);
    if cache.is_file() && stamp.is_file() && fs::read_to_string(&stamp).is_ok_and(|text| text.trim() == expected) {
        // SAFETY: the file is this host's own output for these module bytes,
        // as the stamp beside it says; Wasmtime refuses one that another
        // build or configuration wrote, and it is then compiled again.
        if let Ok(module) = unsafe { Module::deserialize_file(engine, cache) } {
            return Ok(module);
        }
    }
    let module = Module::from_binary(engine, data)?;
    save_cached_module(cache, &stamp, &expected, &module)?;
    Ok(module)
}

/// Writes a file whole or not at all: beside it, then renamed over it, so a
/// host that is reading the old one keeps it and none sees half of the new.
fn replace_file(path: &Path, contents: &[u8]) -> Result<()> {
    let mut beside = path.as_os_str().to_owned();
    beside.push(format!(".{}.tmp", std::process::id()));
    let beside = PathBuf::from(beside);
    fs::write(&beside, contents).and_then(|()| fs::rename(&beside, path)).map_err(|error| {
        let _ = fs::remove_file(&beside);
        failure(os_error_text(&error, path))
    })
}

/// An operating system error on a path as Python words it.
pub fn os_error_text(error: &io::Error, path: &Path) -> String {
    let path = repr_str(&path.to_string_lossy());
    match error.raw_os_error() {
        Some(code) => {
            let text = error.to_string();
            let reason = text.strip_suffix(&format!(" (os error {code})")).unwrap_or(&text);
            format!("[Errno {code}] {reason}: {path}")
        }
        None => format!("{error}: {path}"),
    }
}

fn region_stats_requested() -> bool {
    let set = |name: &str| std::env::var_os(name).filter(|value| !value.is_empty()).is_some();
    set("GOOSE_REGION_STATS") || set("GOOSE_REGION_PROFILE")
}

fn read_region_usage(store: &mut Store<Host>, instance: Instance) -> Option<(i64, i128, Vec<(i128, i64, i128)>)> {
    let mut global = |name: &str| instance.get_global(&mut *store, name).map(|global| global.get(&mut *store));
    let count: i64 = match global("goose.region_count") {
        Some(Val::I32(count)) => count.into(),
        Some(Val::I64(count)) => count,
        _ => return None,
    };
    if let Some(Val::I64(meta)) = global("goose.region_meta") {
        let meta = i128::from(meta as u64);
        let memory = instance.get_memory(&mut *store, "memory")?;
        let data = memory.data(&*store);
        let length = data.len() as i128;
        let read64 = |at: i128| -> Option<i128> {
            if at + 8 > length {
                return Some(0);
            }
            let at = usize::try_from(at).ok()?;
            let mut word = [0u8; 8];
            word.copy_from_slice(&data[at..at + 8]);
            Some(u64::from_le_bytes(word).into())
        };
        let mut used = Vec::new();
        for region in 0..count {
            let slot = meta + i128::from(region) * 32;
            let limit = read64(slot + 8)?;
            let base = read64(slot + 16)?;
            let peak = read64(slot + 24)?;
            if peak > base {
                used.push((peak - base, region, limit.saturating_sub(base)));
            }
        }
        return Some((count, length, used));
    }
    // The table is count + 1 words, each as wide as an address: where each
    // region starts, and after the last where memory ends.
    let (table, size): (i128, i128) = match global("goose.region_table") {
        Some(Val::I64(table)) => ((table as u64).into(), 8),
        Some(Val::I32(table)) => ((table as u32).into(), 4),
        _ => return None,
    };
    let memory = instance.get_memory(&mut *store, "memory")?;
    let data = memory.data(&*store);
    let length = data.len() as i128;
    let read = |at: i128| -> Option<i128> {
        if at + size > length {
            return Some(0);
        }
        let at = usize::try_from(at).ok()?;
        let mut word = [0u8; 8];
        word[..size as usize].copy_from_slice(&data[at..at + size as usize]);
        Some(u64::from_le_bytes(word).into())
    };
    let mut used = Vec::new();
    for region in 0..count {
        // A region ends in its cursor, its start and its high-water mark.
        let end = read(table + (i128::from(region) + 1) * size)?;
        let (base, peak) = (read(end - 2 * size)?, read(end - size)?);
        if peak > base {
            used.push((peak - base, region, end - read(table + i128::from(region) * size)?));
        }
    }
    Some((count, length, used))
}

/// A module built with --wasm-region-stats exports its region table and
/// keeps each region's high-water mark. GOOSE_REGION_STATS=1 gives a line
/// about the largest; GOOSE_REGION_PROFILE=path writes them all as
/// "index bytes" lines, what --wasm-region-profile reads. Nothing for a
/// module without the exports.
fn region_stats(
    store: &mut Store<Host>,
    instance: Instance,
    worker_peaks: &[(i128, i128)],
) -> std::result::Result<Option<String>, String> {
    let set = |name: &str| std::env::var_os(name).filter(|value| !value.is_empty());
    let (stats, profile) = (set("GOOSE_REGION_STATS").is_some(), set("GOOSE_REGION_PROFILE"));
    if !stats && profile.is_none() {
        return Ok(None);
    }
    let Some((count, length, main_used)) = read_region_usage(store, instance) else {
        return Ok(None);
    };
    let mut merged: Vec<(i128, i128)> = vec![(0, 0); usize::try_from(count).unwrap_or(0)];
    for (held, region, room) in main_used {
        if let Ok(idx) = usize::try_from(region) {
            if idx < merged.len() {
                merged[idx] = (held, room);
            }
        }
    }
    for (idx, &(held, room)) in worker_peaks.iter().enumerate() {
        if idx < merged.len() && held > merged[idx].0 {
            merged[idx] = (held, room);
        }
    }
    let mut used: Vec<(i128, i64, i128)> = merged
        .into_iter()
        .enumerate()
        .filter_map(|(idx, (held, room))| (held > 0).then_some((held, idx as i64, room)))
        .collect();
    if let Some(profile) = profile {
        let lines: String = used.iter().map(|(held, region, _)| format!("{region} {held}\n")).collect();
        let path = path_of(normalized_path(profile.as_bytes()));
        fs::write(&path, lines).map_err(|error| os_error_text(&error, &path))?;
    }
    used.sort_by(|a, b| b.cmp(a));
    let most: Vec<String> = used.iter().take(12).map(|(held, region, room)| format!("#{region}:{held}/{room}")).collect();
    Ok(stats.then(|| format!("regions: {count}, memory {length}; most used {}\n", most.join(" "))))
}

/// Reads a whole file, or says why not as Python words it.
pub fn read_file(path: &Path) -> std::result::Result<Vec<u8>, String> {
    fs::read(path).map_err(|error| os_error_text(&error, path))
}

pub fn path_of(bytes: Vec<u8>) -> PathBuf {
    PathBuf::from(OsString::from_vec(bytes))
}

pub fn bytes_of(path: &Path) -> Vec<u8> {
    path.as_os_str().as_bytes().to_vec()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fast_jit_runs_and_separates_cache_stamp() {
        // Minimal valid Wasm module exporting _start () -> ()
        let wasm: &[u8] = &[
            0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00,
            0x01, 0x04, 0x01, 0x60, 0x00, 0x00,
            0x03, 0x02, 0x01, 0x00,
            0x07, 0x0a, 0x01, 0x06, b'_', b's', b't', b'a', b'r', b't', 0x00, 0x00,
            0x0a, 0x04, 0x01, 0x02, 0x00, 0x0b,
        ];
        let dir = std::env::temp_dir().join(format!("goose_wasmtime_fastjit_{}", std::process::id()));
        let _ = fs::create_dir_all(&dir);
        let cache = dir.join("mod.cwasm");
        let stamp = dir.join("mod.cwasm.sha256");

        let fast = run_module_entry_with_hosted_options(
            wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            Some(&cache),
            None,
            None,
            true,
        )
        .expect("fast-jit run");
        assert_eq!(fast.exit_code, 0);
        assert!(fast.timing.json().contains("\"winch fast-jit\""));
        assert!(fs::read_to_string(&stamp).unwrap().starts_with("winch-fast-jit:"));

        // Warm reload from the Winch cache.
        let fast_warm = run_module_entry_with_hosted_options(
            wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            Some(&cache),
            None,
            None,
            true,
        )
        .expect("warm fast-jit run");
        assert_eq!(fast_warm.exit_code, 0);
        assert!(fast_warm.timing.json().contains("\"winch fast-jit\""));

        let speed = run_module_entry_with_hosted_options(
            wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            Some(&cache),
            None,
            None,
            false,
        )
        .expect("speed run over fast-jit cache");
        assert_eq!(speed.exit_code, 0);
        assert!(speed.timing.json().contains("\"cranelift speed\""));
        let speed_stamp = fs::read_to_string(&stamp).unwrap();
        assert!(!speed_stamp.starts_with("winch-fast-jit:"));
        assert!(!speed_stamp.starts_with("cranelift-fast-jit:"));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn fast_jit_falls_back_to_cranelift_for_tail_calls() {
        // Minimal valid Wasm module using return_call (0x12), which Winch does
        // not support: _start tail-calls helper () -> ().
        let wasm: &[u8] = &[
            0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00,
            0x01, 0x04, 0x01, 0x60, 0x00, 0x00,
            0x03, 0x03, 0x02, 0x00, 0x00,
            0x07, 0x0a, 0x01, 0x06, b'_', b's', b't', b'a', b'r', b't', 0x00, 0x00,
            0x0a, 0x09, 0x02,
            0x04, 0x00, 0x12, 0x01, 0x0b,
            0x02, 0x00, 0x0b,
        ];
        let dir = std::env::temp_dir().join(format!("goose_wasmtime_fallback_{}", std::process::id()));
        let _ = fs::create_dir_all(&dir);
        let cache = dir.join("tail.cwasm");
        let stamp = dir.join("tail.cwasm.sha256");

        let cold = run_module_entry_with_hosted_options(
            wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            Some(&cache),
            None,
            None,
            true,
        )
        .expect("tail-call fallback cold run");
        assert_eq!(cold.exit_code, 0);
        assert!(cold.timing.json().contains("\"cranelift fast-jit\""));
        assert!(fs::read_to_string(&stamp).unwrap().starts_with("cranelift-fast-jit:"));

        let warm = run_module_entry_with_hosted_options(
            wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            Some(&cache),
            None,
            None,
            true,
        )
        .expect("tail-call fallback warm run");
        assert_eq!(warm.exit_code, 0);
        assert!(warm.timing.json().contains("\"cranelift fast-jit\""));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn pooled_multi_memory_bounds_per_memory_reservation() {
        // 8 Wasm64 memories (matching pooled portable modules such as differential controls/1):
        // Section 5: count=8, each memory flags=0x05 (memory64 + max), min=1, max=256 (0x80 0x02).
        let mut wasm: Vec<u8> = vec![0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00];
        wasm.extend_from_slice(&[0x01, 0x04, 0x01, 0x60, 0x00, 0x00]); // type () -> ()
        wasm.extend_from_slice(&[0x03, 0x02, 0x01, 0x00]); // func 0
        let mut mem_sec = vec![8u8];
        for _ in 0..8 {
            mem_sec.extend_from_slice(&[0x05, 0x01, 0x80, 0x02]);
        }
        wasm.push(0x05);
        wasm.push(mem_sec.len() as u8);
        wasm.extend_from_slice(&mem_sec);
        wasm.extend_from_slice(&[0x07, 0x0a, 0x01, 0x06, b'_', b's', b't', b'a', b'r', b't', 0x00, 0x00]);
        wasm.extend_from_slice(&[0x0a, 0x04, 0x01, 0x02, 0x00, 0x0b]);

        assert_eq!(wasm_memory_count(&wasm), 8);
        #[cfg(target_pointer_width = "64")]
        {
            let non_hosted = module_reservation_bytes(&wasm, false);
            assert!(non_hosted <= POOLED_MAX_PER_MEMORY_RESERVATION_BYTES);
            assert!(non_hosted * 8 <= POOLED_TOTAL_RESERVATION_BUDGET_BYTES);
            let hosted = module_reservation_bytes(&wasm, true);
            assert!(hosted <= POOLED_MAX_PER_MEMORY_RESERVATION_BYTES);
            assert!(hosted * 8 <= HOSTED_POOLED_TOTAL_RESERVATION_BUDGET_BYTES);
        }
        let outcome = run_module_entry_with_hosted_options(
            &wasm,
            Vec::new(),
            vec![b"program".to_vec()],
            false,
            None,
            None,
            None,
            false,
        )
        .expect("8-memory Wasm64 module runs cleanly");
        assert_eq!(outcome.exit_code, 0);
    }
}
