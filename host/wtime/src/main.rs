#![forbid(unsafe_code)]
//! Thin safe-Rust `wtime` host wrapper for Direct Goose Wasm32/Wasm64 modules,
//! including `squid-lang` compiled directly to Wasm64 (`env.squid_*`).
//!
//! Usage:
//!   goose-wtime module.wasm [--entry NAME] [--execution decoded|compact|register]
//!               [--max-instructions N] [--max-memory-mb N] [--timing-json PATH]
//!               [-- program arguments...]

#[path = "../../file_range.rs"]
mod file_range;
#[path = "../../threads.rs"]
mod threads;
mod float;
mod worker;

use std::collections::{HashMap, HashSet};
use std::ffi::OsStr;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::os::unix::fs::{FileExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicI32, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use wtime_runtime::{
    Caller, Config, Engine, ExecutionPolicy, External, Func, Linker, Memory, Module, RunOutcome, Store,
    Value,
};
use wtime_types::{Error, ErrorKind, FeatureSet, ResourceLimits, ValType};

const USAGE: &str = "\
usage: goose-wtime module.wasm [--entry NAME] [--execution decoded|compact|register]
                   [--max-instructions N] [--max-memory-mb N] [--timing-json PATH]
                   [--worker | -- program arguments...]";

const SENTINEL_EXIT_PREFIX: &str = "__goose_wtime_exit__:";

struct Options {
    module: PathBuf,
    entry: Option<String>,
    policy: ExecutionPolicy,
    threads: Option<i64>,
    max_instructions: usize,
    max_memory_mb: u64,
    timing_json: Option<PathBuf>,
    program_args: Vec<Vec<u8>>,
    worker: bool,
}

struct DirCursor {
    entries: Vec<Vec<u8>>,
    index: usize,
}

struct HostState {
    memory: Option<Memory>,
    reserve_fn: Option<Func>,
    packet_alloc_fn: Option<Func>,
    threads: Option<Arc<threads::ThreadRuntime>>,
    worker_arrays: threads::WorkerArrays,
    self_thread_id: Option<i64>,
    contained: bool,
    args: Vec<Vec<u8>>,
    resource_dir: Option<Vec<u8>>,
    start_instant: Instant,
    next_owner: AtomicU64,
    next_fd: i32,
    files: HashMap<i32, File>,
    next_dir: i64,
    dirs: HashMap<i64, DirCursor>,
    last_errno: AtomicI32,
    exit_code: Option<i32>,
    abort_message: Option<String>,
    captured: Option<Arc<Mutex<CapturedOutput>>>,
}

#[derive(Default)]
struct CapturedOutput {
    stdout: Vec<u8>,
    stderr: Vec<u8>,
}

impl HostState {
    fn new(args: Vec<Vec<u8>>, resource_dir: Option<Vec<u8>>) -> Self {
        Self {
            memory: None,
            reserve_fn: None,
            packet_alloc_fn: None,
            threads: None,
            worker_arrays: threads::WorkerArrays::default(),
            self_thread_id: None,
            contained: false,
            args,
            resource_dir,
            start_instant: Instant::now(),
            next_owner: AtomicU64::new(1),
            next_fd: 3,
            files: HashMap::new(),
            next_dir: 1,
            dirs: HashMap::new(),
            last_errno: AtomicI32::new(0),
            exit_code: None,
            abort_message: None,
            captured: None,
        }
    }

    fn output(&mut self, stderr: bool, data: &[u8]) -> io::Result<usize> {
        match (&self.captured, stderr) {
            (Some(output), false) => output.lock().unwrap().stdout.write(data),
            (Some(output), true) => output.lock().unwrap().stderr.write(data),
            (None, false) => io::stdout().write(data),
            (None, true) => io::stderr().write(data),
        }
    }

    fn output_all(&mut self, stderr: bool, data: &[u8]) {
        if self.captured.is_some() {
            let _ = self.output(stderr, data);
        } else if stderr {
            let _ = io::stderr().write_all(data);
        } else {
            let _ = io::stdout().write_all(data);
        }
    }

    fn alloc_fd(&mut self, file: File) -> i32 {
        let fd = self.next_fd;
        self.next_fd = self.next_fd.saturating_add(1);
        self.files.insert(fd, file);
        fd
    }

    fn set_errno(&self, err: &io::Error) -> i32 {
        let code = err.raw_os_error().unwrap_or(22); // EINVAL
        self.last_errno.store(code, Ordering::Relaxed);
        -code
    }
}

fn host_err(msg: impl Into<String>) -> Error {
    Error::new(ErrorKind::Host, msg)
}

fn exit_err(code: i32) -> Error {
    Error::new(ErrorKind::Host, format!("{SENTINEL_EXIT_PREFIX}{code}"))
}

fn arg_i64(vals: &[Value], idx: usize) -> Result<i64, Error> {
    match vals.get(idx) {
        Some(Value::I32(v)) => Ok(i64::from(*v)),
        Some(Value::I64(v)) => Ok(*v),
        _ => Err(host_err("expected integer argument")),
    }
}

fn arg_u64(vals: &[Value], idx: usize) -> Result<u64, Error> {
    match vals.get(idx) {
        Some(Value::I32(v)) => Ok(u64::from(*v as u32)),
        Some(Value::I64(v)) => Ok(*v as u64),
        _ => Err(host_err("expected unsigned integer argument")),
    }
}

fn arg_f64(vals: &[Value], idx: usize) -> Result<f64, Error> {
    match vals.get(idx) {
        Some(Value::F32(bits)) => Ok(f64::from(f32::from_bits(*bits))),
        Some(Value::F64(bits)) => Ok(f64::from_bits(*bits)),
        _ => Err(host_err("expected float argument")),
    }
}

fn arg_f32(vals: &[Value], idx: usize) -> Result<f32, Error> {
    match vals.get(idx) {
        Some(Value::F32(bits)) => Ok(f32::from_bits(*bits)),
        Some(Value::F64(bits)) => Ok(f64::from_bits(*bits) as f32),
        _ => Err(host_err("expected f32 argument")),
    }
}

fn read_slice_arg(vals: &[Value], idx: usize, wide: bool) -> Result<(u64, usize), Error> {
    if wide {
        let ptr = arg_u64(vals, idx)?;
        let len = arg_u64(vals, idx + 1)? as usize;
        Ok((ptr, len))
    } else {
        let packed = arg_u64(vals, idx)?;
        Ok((packed & 0xffff_ffff, (packed >> 32) as usize))
    }
}

fn mem_of(state: &Arc<Mutex<HostState>>) -> Result<Memory, Error> {
    state
        .lock()
        .unwrap()
        .memory
        .ok_or_else(|| host_err("module does not export memory"))
}

fn read_cstr(caller: &mut Caller<'_>, mem: Memory, ptr: u64) -> Result<Vec<u8>, Error> {
    let mut out = Vec::new();
    let mut off = ptr;
    loop {
        let chunk = caller.store().read_memory(mem, off, 1)?;
        let b = chunk[0];
        if b == 0 {
            return Ok(out);
        }
        out.push(b);
        off += 1;
        if out.len() > 65536 {
            return Err(host_err("C string exceeds 64 KiB"));
        }
    }
}

fn path_from_bytes(bytes: &[u8]) -> PathBuf {
    PathBuf::from(OsStr::from_bytes(bytes))
}

fn pure_frexp(x: f64) -> (f64, i32) {
    if x == 0.0 || !x.is_finite() {
        return (x, 0);
    }
    let mut bits = x.to_bits();
    let mut exp = ((bits >> 52) & 0x7ff) as i32;
    let mut adjust = 0i32;
    if exp == 0 {
        // Subnormal: scale by 2^54.
        let scaled = x * f64::from_bits(0x4350_0000_0000_0000);
        bits = scaled.to_bits();
        exp = ((bits >> 52) & 0x7ff) as i32;
        adjust = -54;
    }
    let e = exp - 1022 + adjust;
    let mant = f64::from_bits((bits & 0x800f_ffff_ffff_ffff) | (1022u64 << 52));
    (mant, e)
}

fn pure_ldexp(mut x: f64, mut exp: i32) -> f64 {
    if x == 0.0 || !x.is_finite() || exp == 0 {
        return x;
    }
    while exp > 1023 {
        x *= f64::from_bits(0x7fe0_0000_0000_0000);
        exp -= 1023;
        if !x.is_finite() {
            return x;
        }
    }
    while exp < -1022 {
        x *= f64::from_bits(0x0010_0000_0000_0000);
        exp += 1022;
        if x == 0.0 {
            return x;
        }
    }
    let factor = f64::from_bits(((exp + 1023) as u64) << 52);
    x * factor
}

fn reserve_and_append(
    caller: &mut Caller<'_>,
    state: &Arc<Mutex<HostState>>,
    header: u64,
    bytes: &[u8],
    wide: bool,
) -> Result<(), Error> {
    if bytes.is_empty() {
        return Ok(());
    }
    let (mem, reserve) = {
        let guard = state.lock().unwrap();
        (
            guard.memory.ok_or_else(|| host_err("missing memory"))?,
            guard
                .reserve_fn
                .ok_or_else(|| host_err("module does not export goose.reserve"))?,
        )
    };
    let args = if wide {
        vec![Value::I64(header as i64), Value::I64(bytes.len() as i64)]
    } else {
        vec![Value::I32(header as i32), Value::I32(bytes.len() as i32)]
    };
    let dst = match caller.invoke(reserve, &args)? {
        RunOutcome::Returned(vals) => arg_u64(&vals, 0)?,
        _ => return Err(host_err("goose.reserve did not return normally")),
    };
    caller.store().write_memory(mem, dst, bytes)
}

fn write_packet_meta(
    caller: &mut Caller<'_>,
    state: &Arc<Mutex<HostState>>,
    meta_ptr: u64,
    bytes: &[u8],
    wide: bool,
) -> Result<(), Error> {
    let mem = mem_of(state)?;
    let dst_ptr: u64 = if bytes.is_empty() {
        0
    } else {
        let alloc = state
            .lock()
            .unwrap()
            .packet_alloc_fn
            .ok_or_else(|| host_err("module does not export goose.packet_alloc"))?;
        let len_i32 = i32::try_from(bytes.len()).map_err(|_| host_err("packet exceeds 2 GiB"))?;
        let dst = match caller.invoke(alloc, &[Value::I32(len_i32)])? {
            RunOutcome::Returned(vals) => arg_u64(&vals, 0)?,
            _ => return Err(host_err("goose.packet_alloc did not return normally")),
        };
        caller.store().write_memory(mem, dst, bytes)?;
        dst
    };
    let len_bytes = (bytes.len() as u32).to_le_bytes();
    if wide {
        caller.store().write_memory(mem, meta_ptr, &dst_ptr.to_le_bytes())?;
        caller.store().write_memory(mem, meta_ptr + 8, &len_bytes)?;
    } else {
        caller.store().write_memory(mem, meta_ptr, &(dst_ptr as u32).to_le_bytes())?;
        caller.store().write_memory(mem, meta_ptr + 4, &len_bytes)?;
    }
    Ok(())
}

fn box_result(results: &[ValType], out: Out) -> Result<Vec<Value>, Error> {
    match (out, results) {
        (Out::Void, []) => Ok(vec![]),
        (Out::Int(v), [ValType::I32]) => Ok(vec![Value::I32(v as i32)]),
        (Out::Int(v), [ValType::I64]) => Ok(vec![Value::I64(v)]),
        (Out::F32(v), [ValType::F32]) => Ok(vec![Value::F32(v.to_bits())]),
        (Out::F64(v), [ValType::F64]) => Ok(vec![Value::F64(v.to_bits())]),
        (Out::F64(v), [ValType::F32]) => Ok(vec![Value::F32((v as f32).to_bits())]),
        _ => Err(host_err(format!("result type mismatch: expected {results:?}"))),
    }
}

enum Out {
    Void,
    Int(i64),
    F32(f32),
    F64(f64),
}

fn dispatch_import(
    module: &str,
    name: &str,
    caller: &mut Caller<'_>,
    args: &[Value],
    state: &Arc<Mutex<HostState>>,
    params: &[ValType],
) -> Result<Out, Error> {
    let header_wide = params.last() == Some(&ValType::I64);
    match (module, name) {
        // --- goose.* core host ---
        ("goose", "write") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let len = arg_u64(args, 1)? as usize;
            let data = caller.store().read_memory(mem, ptr, len)?;
            state.lock().unwrap().output_all(false, &data);
            Ok(Out::Void)
        }
        ("goose", "print_i64") => {
            state.lock().unwrap().output_all(false, arg_i64(args, 0)?.to_string().as_bytes());
            Ok(Out::Void)
        }
        ("goose", "print_u64") => {
            state.lock().unwrap().output_all(false, arg_u64(args, 0)?.to_string().as_bytes());
            Ok(Out::Void)
        }
        ("goose", "print_f64") => {
            state.lock().unwrap().output_all(false, float::f64_text(arg_f64(args, 0)?).as_bytes());
            Ok(Out::Void)
        }
        ("goose", "print_f32") => {
            state.lock().unwrap().output_all(false, float::f32_text(arg_f32(args, 0)?).as_bytes());
            Ok(Out::Void)
        }
        ("goose", "print_bool") => {
            state.lock().unwrap().output_all(false, if arg_i64(args, 0)? != 0 {
                b"true"
            } else {
                b"false"
            });
            Ok(Out::Void)
        }
        ("goose", "newline") => {
            state.lock().unwrap().output_all(false, b"\n");
            Ok(Out::Void)
        }
        ("goose", "format_f64") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let text = float::f64_text(arg_f64(args, 1)?);
            let bytes = text.as_bytes();
            if bytes.len() > 32 {
                return Err(host_err("formatted float exceeds host buffer"));
            }
            caller.store().write_memory(mem, ptr, bytes)?;
            Ok(Out::Int(bytes.len() as i64))
        }
        ("goose", "format_f32") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let text = float::f32_text(arg_f32(args, 1)?);
            let bytes = text.as_bytes();
            if bytes.len() > 32 {
                return Err(host_err("formatted float exceeds host buffer"));
            }
            caller.store().write_memory(mem, ptr, bytes)?;
            Ok(Out::Int(bytes.len() as i64))
        }
        ("goose", "abort") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let len = arg_u64(args, 1)? as usize;
            let line = arg_i64(args, 2)?;
            let msg = caller.store().read_memory(mem, ptr, len)?;
            let raw = String::from_utf8_lossy(&msg);
            let mut guard = state.lock().unwrap();
            let text = if guard.contained {
                format!("{raw} (line {line})")
            } else {
                format!("goose runtime error: {raw} (line {line})")
            };
            guard.abort_message = Some(text.clone());
            Err(host_err(text))
        }
        ("goose", "exit") => {
            let code = arg_i64(args, 0)? as i32;
            state.lock().unwrap().exit_code = Some(code);
            Err(exit_err(code))
        }
        ("goose", "hardware_threads") => {
            let count = state
                .lock()
                .unwrap()
                .threads
                .as_ref()
                .map_or(1, |rt| rt.hardware_threads());
            Ok(Out::Int(count))
        }
        ("goose", "thread_array") => {
            let ptr = arg_u64(args, 0)?;
            let len = arg_u64(args, 1)? as usize;
            let mem = mem_of(state)?;
            let data = state.lock().unwrap().worker_arrays.take(len).map_err(host_err)?;
            if !data.is_empty() { caller.store().write_memory(mem, ptr, &data)?; }
            Ok(Out::Void)
        }
        ("goose", "thread_spawn" | "thread_spawnv") => {
            let mem = mem_of(state)?;
            let worker_id = arg_i64(args, 0)? as i32;
            let ptr = arg_u64(args, 1)?;
            let len = arg_u64(args, 2)? as usize;
            let contained = arg_i64(args, 3)? != 0;
            if len > i32::MAX as usize { return Err(host_err("thread packet exceeds 2 GiB")); }
            let packet = if len > 0 { caller.store().read_memory(mem, ptr, len)? } else { Vec::new() };
            let packet = if name == "thread_spawnv" {
                let count = arg_u64(args, 4)? as usize;
                threads::WorkerPacket::gather(packet, count, |start, size| {
                    caller.store().read_memory(mem, start, size).map_err(|e| e.to_string())
                }).map_err(host_err)?
            } else {
                threads::WorkerPacket::packed(packet)
            };
            let rt = state
                .lock()
                .unwrap()
                .threads
                .clone()
                .ok_or_else(|| host_err("thread runtime not initialized"))?;
            let id = rt.spawn(worker_id, packet, contained).map_err(host_err)?;
            Ok(Out::Int(id))
        }
        ("goose", "thread_wait") => {
            let id = arg_i64(args, 0)?;
            let want_err = arg_i64(args, 1)? != 0;
            let meta_ptr = arg_u64(args, 2)?;
            let (rt, self_id) = {
                let guard = state.lock().unwrap();
                (
                    guard.threads.clone().ok_or_else(|| host_err("thread runtime not initialized"))?,
                    guard.self_thread_id,
                )
            };
            match rt.wait(self_id, id, want_err) {
                threads::WaitOutcome::Ok => Ok(Out::Int(1)),
                threads::WaitOutcome::InvalidHandle => Ok(Out::Int(-1)),
                threads::WaitOutcome::ContainedAbort(msg) => {
                    if let Some(text) = msg {
                        write_packet_meta(caller, state, meta_ptr, text.as_bytes(), header_wide)?;
                    }
                    Ok(Out::Int(0))
                }
            }
        }
        ("goose", "qput") => {
            let mem = mem_of(state)?;
            let qkey = arg_i64(args, 0)? as i32;
            let ptr = arg_u64(args, 1)?;
            let len = arg_u64(args, 2)? as usize;
            let bytes = if len > 0 { caller.store().read_memory(mem, ptr, len)? } else { Vec::new() };
            let rt = state
                .lock()
                .unwrap()
                .threads
                .clone()
                .ok_or_else(|| host_err("thread runtime not initialized"))?;
            Ok(Out::Int(i64::from(rt.qput(qkey, bytes))))
        }
        ("goose", "qget") => {
            let qkey = arg_i64(args, 0)? as i32;
            let has_timeout = arg_i64(args, 1)? != 0;
            let timeout_ms = arg_i64(args, 2)?;
            let meta_ptr = arg_u64(args, 3)?;
            let rt = state
                .lock()
                .unwrap()
                .threads
                .clone()
                .ok_or_else(|| host_err("thread runtime not initialized"))?;
            let timeout = if has_timeout { Some(timeout_ms) } else { None };
            match rt.qget(qkey, timeout) {
                Ok(Some(bytes)) => {
                    write_packet_meta(caller, state, meta_ptr, &bytes, header_wide)?;
                    Ok(Out::Int(1))
                }
                Ok(None) => Ok(Out::Int(0)),
                Err(threads::WorkerOutcome::Exit(code)) => {
                    state.lock().unwrap().exit_code = Some(code);
                    Err(exit_err(code))
                }
                Err(threads::WorkerOutcome::Abort(msg)) => {
                    state.lock().unwrap().abort_message = Some(msg.clone());
                    Err(host_err(msg))
                }
                Err(threads::WorkerOutcome::Ok) => Ok(Out::Int(0)),
            }
        }
        ("goose", "qpoll") => {
            let qkey = arg_i64(args, 0)? as i32;
            let meta_ptr = arg_u64(args, 1)?;
            let rt = state
                .lock()
                .unwrap()
                .threads
                .clone()
                .ok_or_else(|| host_err("thread runtime not initialized"))?;
            match rt.qpoll(qkey) {
                Some(bytes) => {
                    write_packet_meta(caller, state, meta_ptr, &bytes, header_wide)?;
                    Ok(Out::Int(1))
                }
                None => Ok(Out::Int(0)),
            }
        }
        ("goose", "qlimit") => {
            let qkey = arg_i64(args, 0)? as i32;
            let limit = arg_i64(args, 1)?;
            let rt = state
                .lock()
                .unwrap()
                .threads
                .clone()
                .ok_or_else(|| host_err("thread runtime not initialized"))?;
            Ok(Out::Int(i64::from(rt.qlimit(qkey, limit))))
        }

        // --- Math imports ---
        ("env", "frexp") => {
            let mem = mem_of(state)?;
            let (mant, exp) = pure_frexp(arg_f64(args, 0)?);
            let ptr = arg_u64(args, 1)?;
            caller.store().write_memory(mem, ptr, &exp.to_le_bytes())?;
            Ok(Out::F64(mant))
        }
        ("env", "ldexp") => Ok(Out::F64(pure_ldexp(
            arg_f64(args, 0)?,
            arg_i64(args, 1)? as i32,
        ))),
        ("env", "acosh" | "gs_acosh") => Ok(Out::F64(arg_f64(args, 0)?.acosh())),
        ("env", "asinh" | "gs_asinh") => Ok(Out::F64(arg_f64(args, 0)?.asinh())),
        ("env", "atanh" | "gs_atanh") => Ok(Out::F64(arg_f64(args, 0)?.atanh())),
        ("env", "sinh" | "gs_sinh") => Ok(Out::F64(arg_f64(args, 0)?.sinh())),
        ("env", "gs_sinhf") => Ok(Out::F32(arg_f32(args, 0)?.sinh())),
        ("env", "cosh" | "gs_cosh") => Ok(Out::F64(arg_f64(args, 0)?.cosh())),
        ("env", "gs_coshf") => Ok(Out::F32(arg_f32(args, 0)?.cosh())),
        ("env", "tanh" | "gs_tanh") => Ok(Out::F64(arg_f64(args, 0)?.tanh())),
        ("env", "gs_tanhf") => Ok(Out::F32(arg_f32(args, 0)?.tanh())),
        ("env", "exp2" | "gs_exp2") => Ok(Out::F64(arg_f64(args, 0)?.exp2())),
        ("env", "gs_exp2f") => Ok(Out::F32(arg_f32(args, 0)?.exp2())),
        ("env", "sin" | "gs_sin") => Ok(Out::F64(arg_f64(args, 0)?.sin())),
        ("env", "gs_sinf") => Ok(Out::F32(arg_f32(args, 0)?.sin())),
        ("env", "cos" | "gs_cos") => Ok(Out::F64(arg_f64(args, 0)?.cos())),
        ("env", "gs_cosf") => Ok(Out::F32(arg_f32(args, 0)?.cos())),
        ("env", "tan" | "gs_tan") => Ok(Out::F64(arg_f64(args, 0)?.tan())),
        ("env", "gs_tanf") => Ok(Out::F32(arg_f32(args, 0)?.tan())),
        ("env", "asin" | "gs_asin") => Ok(Out::F64(arg_f64(args, 0)?.asin())),
        ("env", "gs_asinf") => Ok(Out::F32(arg_f32(args, 0)?.asin())),
        ("env", "acos" | "gs_acos") => Ok(Out::F64(arg_f64(args, 0)?.acos())),
        ("env", "gs_acosf") => Ok(Out::F32(arg_f32(args, 0)?.acos())),
        ("env", "atan" | "gs_atan") => Ok(Out::F64(arg_f64(args, 0)?.atan())),
        ("env", "gs_atanf") => Ok(Out::F32(arg_f32(args, 0)?.atan())),
        ("env", "atan2" | "gs_atan2") => Ok(Out::F64(arg_f64(args, 0)?.atan2(arg_f64(args, 1)?))),
        ("env", "gs_atan2f") => Ok(Out::F32(arg_f32(args, 0)?.atan2(arg_f32(args, 1)?))),
        ("env", "exp" | "gs_exp") => Ok(Out::F64(arg_f64(args, 0)?.exp())),
        ("env", "gs_expf") => Ok(Out::F32(arg_f32(args, 0)?.exp())),
        ("env", "log" | "gs_log") => Ok(Out::F64(arg_f64(args, 0)?.ln())),
        ("env", "gs_logf") => Ok(Out::F32(arg_f32(args, 0)?.ln())),
        ("env", "log2" | "gs_log2") => Ok(Out::F64(arg_f64(args, 0)?.log2())),
        ("env", "gs_log2f") => Ok(Out::F32(arg_f32(args, 0)?.log2())),
        ("env", "log10" | "gs_log10") => Ok(Out::F64(arg_f64(args, 0)?.log10())),
        ("env", "gs_log10f") => Ok(Out::F32(arg_f32(args, 0)?.log10())),
        ("env", "pow" | "gs_pow") => Ok(Out::F64(arg_f64(args, 0)?.powf(arg_f64(args, 1)?))),
        ("env", "gs_powf") => Ok(Out::F32(arg_f32(args, 0)?.powf(arg_f32(args, 1)?))),
        ("env", "gs_mul_add") => Ok(Out::F64(
            arg_f64(args, 0)?.mul_add(arg_f64(args, 1)?, arg_f64(args, 2)?),
        )),
        ("env", "gs_mul_addf") => Ok(Out::F32(
            arg_f32(args, 0)?.mul_add(arg_f32(args, 1)?, arg_f32(args, 2)?),
        )),
        ("env", "round" | "gs_round") => Ok(Out::F64(arg_f64(args, 0)?.round())),
        ("env", "roundf" | "gs_roundf") => Ok(Out::F32(arg_f32(args, 0)?.round())),
        ("env", "hypot" | "gs_hypot") => Ok(Out::F64(arg_f64(args, 0)?.hypot(arg_f64(args, 1)?))),
        ("env", "gs_hypotf") => Ok(Out::F32(arg_f32(args, 0)?.hypot(arg_f32(args, 1)?))),
        ("env", "cbrt" | "gs_cbrt") => Ok(Out::F64(arg_f64(args, 0)?.cbrt())),
        ("env", "gs_cbrtf") => Ok(Out::F32(arg_f32(args, 0)?.cbrt())),
        ("env", "expm1" | "gs_expm1") => Ok(Out::F64(arg_f64(args, 0)?.exp_m1())),
        ("env", "gs_expm1f") => Ok(Out::F32(arg_f32(args, 0)?.exp_m1())),
        ("env", "log1p" | "gs_log1p") => Ok(Out::F64(arg_f64(args, 0)?.ln_1p())),
        ("env", "gs_log1pf") => Ok(Out::F32(arg_f32(args, 0)?.ln_1p())),
        ("env", "fmod" | "gs_fmod") => Ok(Out::F64(arg_f64(args, 0)? % arg_f64(args, 1)?)),
        ("env", "fmodf" | "gs_fmodf") => Ok(Out::F32(arg_f32(args, 0)? % arg_f32(args, 1)?)),
        ("env", "gs_trim_memory") => Ok(Out::Int(0)),

        // --- Standard Goose OS externs ---
        ("env", "gs_os_write_stdout") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let data = caller.store().read_memory(mem, ptr, len)?;
            state.lock().unwrap().output_all(false, &data);
            Ok(Out::Void)
        }
        ("env", "gs_os_write_stderr") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let data = caller.store().read_memory(mem, ptr, len)?;
            state.lock().unwrap().output_all(true, &data);
            Ok(Out::Void)
        }
        ("env", "gs_os_flush_stdout" | "bench_sink" | "emscripten_notify_memory_growth") => {
            if state.lock().unwrap().captured.is_none() {
                let _ = io::stdout().flush();
            }
            Ok(Out::Void)
        }
        ("env", "gs_os_arg_count") => Ok(Out::Int(state.lock().unwrap().args.len() as i64)),
        ("env", "gs_os_arg") => {
            let idx = arg_i64(args, 0)? as usize;
            let header = arg_u64(args, 1)?;
            let data = state
                .lock()
                .unwrap()
                .args
                .get(idx)
                .cloned()
                .unwrap_or_default();
            reserve_and_append(caller, state, header, &data, header_wide)?;
            Ok(Out::Void)
        }
        ("env", "getcwd") => {
            let pointer = arg_u64(args, 0)?;
            let capacity = arg_u64(args, 1)?;
            let Ok(path) = std::env::current_dir() else {
                return Ok(Out::Int(0));
            };
            let mut bytes = path.into_os_string().into_vec();
            bytes.push(0);
            if pointer == 0 || bytes.len() as u64 > capacity {
                return Ok(Out::Int(0));
            }
            caller.store().write_memory(mem_of(state)?, pointer, &bytes)?;
            Ok(Out::Int(pointer as i64))
        }
        ("env", "gs_os_read_file_range") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 4;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let at = if is_wide { 2 } else { 1 };
            let offset = arg_i64(args, at)?;
            let limit = arg_i64(args, at + 1)?;
            let header = arg_u64(args, at + 2)?;
            let path_bytes = caller.store().read_memory(mem, ptr, len)?;
            let Some(data) = file_range::read(&path_from_bytes(&path_bytes), offset, limit) else {
                return Ok(Out::Int(-1));
            };
            reserve_and_append(caller, state, header, &data, header_wide)?;
            Ok(Out::Int(data.len() as i64))
        }
        ("env", "gs_os_read_file") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let header = arg_u64(args, if is_wide { 2 } else { 1 })?;
            let path_bytes = caller.store().read_memory(mem, ptr, len)?;
            match fs::read(path_from_bytes(&path_bytes)) {
                Ok(data) => {
                    reserve_and_append(caller, state, header, &data, header_wide)?;
                    Ok(Out::Int(1))
                }
                Err(_) => Ok(Out::Int(0)),
            }
        }
        ("env", "gs_os_write_file" | "gs_os_append_file") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (p_ptr, p_len) = read_slice_arg(args, 0, is_wide)?;
            let (d_ptr, d_len) = read_slice_arg(args, if is_wide { 2 } else { 1 }, is_wide)?;
            let path_bytes = caller.store().read_memory(mem, p_ptr, p_len)?;
            let data = caller.store().read_memory(mem, d_ptr, d_len)?;
            let mut opts = OpenOptions::new();
            opts.write(true).create(true);
            if name == "gs_os_append_file" {
                opts.append(true);
            } else {
                opts.truncate(true);
            }
            let ok = opts
                .open(path_from_bytes(&path_bytes))
                .and_then(|mut f| f.write_all(&data))
                .is_ok();
            Ok(Out::Int(if ok { 1 } else { 0 }))
        }
        ("env", "gs_os_write_file_atomic") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (p_ptr, p_len) = read_slice_arg(args, 0, is_wide)?;
            let (d_ptr, d_len) = read_slice_arg(args, if is_wide { 2 } else { 1 }, is_wide)?;
            let path_bytes = caller.store().read_memory(mem, p_ptr, p_len)?;
            let data = caller.store().read_memory(mem, d_ptr, d_len)?;
            let target = path_from_bytes(&path_bytes);
            let seq = state.lock().unwrap().next_owner.fetch_add(1, Ordering::Relaxed);
            let mut tmp = target.as_os_str().to_os_string();
            tmp.push(format!(".tmp-{}-{seq}", std::process::id()));
            let tmp_path = PathBuf::from(tmp);
            let ok = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&tmp_path)
                .and_then(|mut f| {
                    f.write_all(&data)?;
                    f.sync_all()
                })
                .and_then(|()| fs::rename(&tmp_path, &target))
                .is_ok();
            if !ok {
                let _ = fs::remove_file(&tmp_path);
            }
            Ok(Out::Int(if ok { 1 } else { 0 }))
        }
        ("env", "gs_os_file_exists") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            Ok(Out::Int(if path.is_file() { 1 } else { 0 }))
        }
        ("env", "gs_os_remove_file") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            Ok(Out::Int(if fs::remove_file(&path).is_ok() { 1 } else { 0 }))
        }
        ("env", "gs_os_rename_file") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (a_ptr, a_len) = read_slice_arg(args, 0, is_wide)?;
            let (b_ptr, b_len) = read_slice_arg(args, if is_wide { 2 } else { 1 }, is_wide)?;
            let src = path_from_bytes(&caller.store().read_memory(mem, a_ptr, a_len)?);
            let dst = path_from_bytes(&caller.store().read_memory(mem, b_ptr, b_len)?);
            Ok(Out::Int(if fs::rename(&src, &dst).is_ok() { 1 } else { 0 }))
        }
        ("env", "gs_os_realpath") => {
            let mem = mem_of(state)?;
            let wide = args.len() > 2;
            let (ptr, len) = read_slice_arg(args, 0, wide)?;
            let (out, capacity) = read_slice_arg(args, if wide { 2 } else { 1 }, wide)?;
            let path_bytes = caller.store().read_memory(mem, ptr, len)?;
            if path_bytes.contains(&0) {
                return Ok(Out::Int(-1));
            }
            let path = path_from_bytes(&path_bytes);
            let Ok(canonical) = fs::canonicalize(path) else {
                return Ok(Out::Int(-1));
            };
            let bytes = canonical.into_os_string().into_vec();
            if bytes.len() >= capacity {
                return Ok(Out::Int(-1));
            }
            caller.store().write_memory(mem, out, &bytes)?;
            Ok(Out::Int(bytes.len() as i64))
        }
        ("env", "gs_os_make_dir") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            let ok = match fs::create_dir(&path) {
                Ok(()) => true,
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => path.is_dir(),
                Err(_) => false,
            };
            Ok(Out::Int(if ok { 1 } else { 0 }))
        }
        ("env", "gs_os_is_dir") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            Ok(Out::Int(if path.is_dir() { 1 } else { 0 }))
        }
        ("env", "gs_os_remove_dir") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            Ok(Out::Int(if fs::remove_dir(&path).is_ok() { 1 } else { 0 }))
        }
        ("env", "gs_os_list_dir") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let header = arg_u64(args, if is_wide { 2 } else { 1 })?;
            let path = path_from_bytes(&caller.store().read_memory(mem, ptr, len)?);
            match fs::read_dir(&path) {
                Ok(rd) => {
                    let mut names: Vec<Vec<u8>> = Vec::new();
                    for item in rd {
                        let Ok(entry) = item else { continue };
                        let b = entry.file_name().into_vec();
                        if !b.contains(&b'\n') {
                            names.push(b);
                        }
                    }
                    names.sort();
                    let mut out = Vec::new();
                    for name in names {
                        out.extend_from_slice(&name);
                        out.push(b'\n');
                    }
                    reserve_and_append(caller, state, header, &out, header_wide)?;
                    Ok(Out::Int(1))
                }
                Err(_) => Ok(Out::Int(0)),
            }
        }
        ("env", "gs_os_read_line") => {
            if state.lock().unwrap().captured.is_some() {
                return Ok(Out::Int(0));
            }
            let header = arg_u64(args, 0)?;
            let mut stdin = io::stdin().lock();
            let mut line = Vec::new();
            let mut byte = [0u8; 1];
            let mut got_any = false;
            loop {
                match stdin.read(&mut byte) {
                    Ok(0) => break,
                    Ok(_) => {
                        got_any = true;
                        if byte[0] == b'\n' {
                            break;
                        }
                        line.push(byte[0]);
                    }
                    Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                    Err(_) => break,
                }
            }
            if !got_any {
                return Ok(Out::Int(0));
            }
            if line.last() == Some(&b'\r') {
                line.pop();
            }
            reserve_and_append(caller, state, header, &line, header_wide)?;
            Ok(Out::Int(1))
        }
        ("env", "gs_os_read_stdin") => {
            let header = arg_u64(args, 0)?;
            let mut data = Vec::new();
            if state.lock().unwrap().captured.is_none() {
                let _ = io::stdin().lock().read_to_end(&mut data);
            }
            reserve_and_append(caller, state, header, &data, header_wide)?;
            Ok(Out::Void)
        }
        ("env", "gs_os_read_stdin_max") => {
            let header = arg_u64(args, 0)?;
            let limit = arg_i64(args, 1)?;
            if limit <= 0 || state.lock().unwrap().captured.is_some() {
                return Ok(Out::Int(0));
            }
            let max_bytes = usize::try_from(limit).unwrap_or(usize::MAX);
            let mut data = Vec::new();
            let mut stdin = io::stdin().lock().take(max_bytes as u64);
            let _ = stdin.read_to_end(&mut data);
            if data.is_empty() {
                return Ok(Out::Int(0));
            }
            let ctrl_wide = params.first() == Some(&ValType::I64);
            reserve_and_append(caller, state, header, &data, ctrl_wide)?;
            Ok(Out::Int(1))
        }
        ("env", "gs_os_getenv") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let header = arg_u64(args, if is_wide { 2 } else { 1 })?;
            let key = caller.store().read_memory(mem, ptr, len)?;
            match std::env::var_os(OsStr::from_bytes(&key)) {
                Some(val) => {
                    reserve_and_append(caller, state, header, val.as_bytes(), header_wide)?;
                    Ok(Out::Int(1))
                }
                None => Ok(Out::Int(0)),
            }
        }
        ("env", "gs_os_resource_dir") => {
            let header = arg_u64(args, 0)?;
            let dir = state.lock().unwrap().resource_dir.clone();
            if let Some(bytes) = dir {
                reserve_and_append(caller, state, header, &bytes, header_wide)?;
                Ok(Out::Int(1))
            } else {
                Ok(Out::Int(0))
            }
        }
        ("env", "gs_find_any") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 2;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let set_ptr = arg_u64(args, if is_wide { 2 } else { 1 })?;
            let data = caller.store().read_memory(mem, ptr, len)?;
            let table = caller.store().read_memory(mem, set_ptr, 256)?;
            let found = data.iter().position(|&b| table[usize::from(b)] != 0);
            Ok(Out::Int(found.map_or(-1, |i| i as i64)))
        }
        ("env", "gs_find_pair") => {
            let mem = mem_of(state)?;
            let is_wide = args.len() > 4;
            let (ptr, len) = read_slice_arg(args, 0, is_wide)?;
            let base = if is_wide { 2 } else { 1 };
            let first_ptr = arg_u64(args, base)?;
            let distance = arg_i64(args, base + 1)?;
            let second_ptr = arg_u64(args, base + 2)?;
            if distance < 0 || (distance as usize) >= len {
                return Ok(Out::Int(-1));
            }
            let d = distance as usize;
            let data = caller.store().read_memory(mem, ptr, len)?;
            let first = caller.store().read_memory(mem, first_ptr, 256)?;
            let second = caller.store().read_memory(mem, second_ptr, 256)?;
            let found = (0..data.len() - d)
                .find(|&i| first[usize::from(data[i])] != 0 && second[usize::from(data[i + d])] != 0);
            Ok(Out::Int(found.map_or(-1, |i| i as i64)))
        }
        ("env", "gs_os_clock_ns" | "bench_clock" | "squid_clock_ns" | "squid_thread_cpu_ns") => {
            let elapsed = state.lock().unwrap().start_instant.elapsed().as_nanos() as i64;
            Ok(Out::Int(elapsed))
        }
        ("env", "gs_os_time_ns") => {
            let ns = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos() as i64;
            Ok(Out::Int(ns))
        }
        ("env", "gs_os_sleep_ms" | "squid_sleep_ms") => {
            let ms = arg_i64(args, 0)?;
            if ms > 0 {
                std::thread::sleep(Duration::from_millis(ms as u64));
            }
            Ok(Out::Void)
        }
        ("env", "gs_os_random_u64" | "squid_random_u64") => {
            let mut buf = [0u8; 8];
            if let Ok(mut f) = File::open("/dev/urandom") {
                if f.read_exact(&mut buf).is_ok() {
                    return Ok(Out::Int(u64::from_le_bytes(buf) as i64));
                }
            }
            let guard = state.lock().unwrap();
            let mix = guard.start_instant.elapsed().as_nanos() as u64
                ^ (u64::from(std::process::id()) << 32)
                ^ guard.next_owner.fetch_add(1, Ordering::Relaxed);
            Ok(Out::Int(mix as i64))
        }
        ("env", "gs_os_random_bytes") => {
            let mem = mem_of(state)?;
            let (ptr, len) = read_slice_arg(args, 0, args.len() > 1)?;
            if len > 0 {
                let mut buf = vec![0u8; len];
                let mut filled = false;
                if let Ok(mut f) = File::open("/dev/urandom") {
                    filled = f.read_exact(&mut buf).is_ok();
                }
                if !filled {
                    let guard = state.lock().unwrap();
                    for chunk in buf.chunks_mut(8) {
                        let mix = guard.start_instant.elapsed().as_nanos() as u64
                            ^ (u64::from(std::process::id()) << 32)
                            ^ guard.next_owner.fetch_add(1, Ordering::Relaxed);
                        let raw = mix.to_le_bytes();
                        chunk.copy_from_slice(&raw[..chunk.len()]);
                    }
                }
                caller.store().write_memory(mem, ptr, &buf)?;
            }
            Ok(Out::Int(1))
        }
        ("env", "gs_f64_digits") => {
            let mem = mem_of(state)?;
            let x = arg_f64(args, 0)?;
            let is_wide = args.len() > 3;
            let (ptr, len) = read_slice_arg(args, 1, is_wide)?;
            let point_ptr = arg_u64(args, if is_wide { 3 } else { 2 })?;
            if !x.is_finite() || x == 0.0 {
                return Ok(Out::Int(0));
            }
            let (digits_num, exp) = float::f64_shortest(x.abs());
            let digits_str = digits_num.to_string();
            let trimmed = digits_str.trim_end_matches('0').as_bytes();
            let point = i64::from(exp) + 1;
            let n = trimmed.len().min(len);
            if n > 0 {
                caller.store().write_memory(mem, ptr, &trimmed[..n])?;
            }
            caller.store().write_memory(mem, point_ptr, &point.to_le_bytes())?;
            Ok(Out::Int(n as i64))
        }

        // --- squid-lang host imports (env.squid_*) ---
        ("env", "squid_owner_id") => {
            let id = state
                .lock()
                .unwrap()
                .next_owner
                .fetch_add(1, Ordering::Relaxed);
            Ok(Out::Int(id as i64))
        }
        ("env", "squid_f32_bits") => Ok(Out::Int(i64::from(arg_f32(args, 0)?.to_bits() as i32))),
        ("env", "squid_f32_from_bits") => {
            Ok(Out::F32(f32::from_bits(arg_u64(args, 0)? as u32)))
        }
        ("env", "squid_f64_bits") => Ok(Out::Int(arg_f64(args, 0)?.to_bits() as i64)),
        ("env", "squid_f64_from_bits") => Ok(Out::F64(f64::from_bits(arg_u64(args, 0)?))),
        ("env", "squid_i32_bits" | "squid_i32_from_bits") => Ok(Out::Int(arg_i64(args, 0)?)),
        ("env", "squid_f32_mul_add") => Ok(Out::F32(
            arg_f32(args, 0)?.mul_add(arg_f32(args, 1)?, arg_f32(args, 2)?),
        )),
        ("env", "squid_copy_u32") => {
            let mem = mem_of(state)?;
            let dst = arg_u64(args, 0)?;
            let src = arg_u64(args, 1)?;
            let count = arg_u64(args, 2)? as usize;
            if count > 0 {
                let bytes = count
                    .checked_mul(4)
                    .ok_or_else(|| host_err("squid_copy_u32 size overflow"))?;
                let data = caller.store().read_memory(mem, src, bytes)?;
                caller.store().write_memory(mem, dst, &data)?;
            }
            Ok(Out::Void)
        }
        ("env", "squid_copy_u8" | "squid_copy_flat") => {
            let mem = mem_of(state)?;
            let dst = arg_u64(args, 0)?;
            let src = arg_u64(args, 1)?;
            let count = arg_u64(args, 2)? as usize;
            if count > 0 {
                let data = caller.store().read_memory(mem, src, count)?;
                caller.store().write_memory(mem, dst, &data)?;
            }
            Ok(Out::Void)
        }
        ("env", "squid_platform_is_linux") => Ok(Out::Int(if cfg!(target_os = "linux") { 1 } else { 0 })),
        ("env", "squid_process_id") => Ok(Out::Int(i64::from(std::process::id()))),
        ("env", "squid_thread_id") => Ok(Out::Int(i64::from(std::process::id()))),
        ("env", "squid_peak_rss_kib") => {
            let kib = fs::read_to_string("/proc/self/status")
                .ok()
                .and_then(|s| {
                    s.lines().find_map(|line| {
                        let rest = line.strip_prefix("VmHWM:")?;
                        rest.split_whitespace().next()?.parse::<i64>().ok()
                    })
                })
                .unwrap_or(0);
            Ok(Out::Int(kib))
        }
        ("env", "squid_debug_write") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let count = arg_u64(args, 1)? as usize;
            let data = caller.store().read_memory(mem, ptr, count)?;
            state.lock().unwrap().output_all(true, &data);
            Ok(Out::Void)
        }
        ("env", "squid_atomic_load") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let bytes = caller.store().read_memory(mem, ptr, 8)?;
            Ok(Out::Int(u64::from_le_bytes(bytes.try_into().unwrap()) as i64))
        }
        ("env", "squid_atomic_store") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let next = arg_u64(args, 1)?;
            caller.store().write_memory(mem, ptr, &next.to_le_bytes())?;
            Ok(Out::Void)
        }
        ("env", "squid_atomic_add") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let amount = arg_u64(args, 1)?;
            let bytes = caller.store().read_memory(mem, ptr, 8)?;
            let before = u64::from_le_bytes(bytes.try_into().unwrap());
            caller
                .store()
                .write_memory(mem, ptr, &before.wrapping_add(amount).to_le_bytes())?;
            Ok(Out::Int(before as i64))
        }
        ("env", "squid_atomic_sub") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let amount = arg_u64(args, 1)?;
            let bytes = caller.store().read_memory(mem, ptr, 8)?;
            let before = u64::from_le_bytes(bytes.try_into().unwrap());
            caller
                .store()
                .write_memory(mem, ptr, &before.wrapping_sub(amount).to_le_bytes())?;
            Ok(Out::Int(before as i64))
        }
        ("env", "squid_atomic_max") => {
            let mem = mem_of(state)?;
            let ptr = arg_u64(args, 0)?;
            let candidate = arg_u64(args, 1)?;
            let bytes = caller.store().read_memory(mem, ptr, 8)?;
            let before = u64::from_le_bytes(bytes.try_into().unwrap());
            if candidate > before {
                caller
                    .store()
                    .write_memory(mem, ptr, &candidate.to_le_bytes())?;
            }
            Ok(Out::Int(before as i64))
        }
        ("env", "squid_argument_count") => Ok(Out::Int(state.lock().unwrap().args.len() as i64)),
        ("env", "squid_argument_size") => {
            let idx = arg_i64(args, 0)?;
            let guard = state.lock().unwrap();
            if idx < 0 || (idx as usize) >= guard.args.len() {
                return Ok(Out::Int(-22)); // -EINVAL
            }
            Ok(Out::Int(guard.args[idx as usize].len() as i64))
        }
        ("env", "squid_argument_copy") => {
            let mem = mem_of(state)?;
            let idx = arg_i64(args, 0)?;
            let out = arg_u64(args, 1)?;
            let cap = arg_u64(args, 2)? as usize;
            let bytes = {
                let guard = state.lock().unwrap();
                if idx < 0 || (idx as usize) >= guard.args.len() {
                    return Ok(Out::Int(-22)); // -EINVAL
                }
                guard.args[idx as usize].clone()
            };
            if bytes.len() > cap {
                return Ok(Out::Int(-36)); // -ENAMETOOLONG
            }
            caller.store().write_memory(mem, out, &bytes)?;
            Ok(Out::Int(bytes.len() as i64))
        }
        ("env", "squid_environment_size") => {
            let mem = mem_of(state)?;
            let key = read_cstr(caller, mem, arg_u64(args, 0)?)?;
            match std::env::var_os(OsStr::from_bytes(&key)) {
                Some(val) => Ok(Out::Int(val.as_bytes().len() as i64)),
                None => Ok(Out::Int(-2)), // -ENOENT
            }
        }
        ("env", "squid_environment_copy") => {
            let mem = mem_of(state)?;
            let key = read_cstr(caller, mem, arg_u64(args, 0)?)?;
            let out = arg_u64(args, 1)?;
            let cap = arg_u64(args, 2)? as usize;
            match std::env::var_os(OsStr::from_bytes(&key)) {
                Some(val) => {
                    let bytes = val.as_bytes();
                    if bytes.len() > cap {
                        return Ok(Out::Int(-36)); // -ENAMETOOLONG
                    }
                    caller.store().write_memory(mem, out, bytes)?;
                    Ok(Out::Int(bytes.len() as i64))
                }
                None => Ok(Out::Int(-2)), // -ENOENT
            }
        }
        ("env", "squid_open_read") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let mut guard = state.lock().unwrap();
            match File::open(&path) {
                Ok(f) => Ok(Out::Int(i64::from(guard.alloc_fd(f)))),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_open_regular" | "squid_open_regular_sized" | "squid_open_regular_nofollow_sized") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let maximum = arg_u64(args, 1)?;
            let nofollow = name == "squid_open_regular_nofollow_sized";
            let size_ptr = if name == "squid_open_regular" { None } else { Some(arg_u64(args, 2)?) };
            let mut opts = OpenOptions::new();
            opts.read(true);
            #[cfg(target_os = "linux")]
            if nofollow {
                opts.custom_flags(0o400000); // O_NOFOLLOW
            }
            #[cfg(not(target_os = "linux"))]
            if nofollow {
                match fs::symlink_metadata(&path) {
                    Ok(m) if m.file_type().is_symlink() => return Ok(Out::Int(-40)), // -ELOOP
                    Ok(_) => {}
                    Err(e) => return Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
                }
            }
            let opened = match opts.open(&path) {
                Ok(f) => f,
                Err(e) => return Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            };
            let len = match opened.metadata() {
                Ok(meta) if meta.is_file() && meta.len() <= maximum => meta.len() as i64,
                _ => return Ok(Out::Int(-22)), // -EINVAL
            };
            if let Some(ptr) = size_ptr {
                caller.store().write_memory(mem, ptr, &len.to_le_bytes())?;
            }
            let fd = state.lock().unwrap().alloc_fd(opened);
            Ok(Out::Int(i64::from(fd)))
        }
        ("env", "squid_open_write") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let exclusive = arg_i64(args, 1)? != 0;
            let mut opts = OpenOptions::new();
            opts.write(true);
            if exclusive {
                opts.create_new(true);
            } else {
                opts.create(true).truncate(true);
            }
            let mut guard = state.lock().unwrap();
            match opts.open(&path) {
                Ok(f) => Ok(Out::Int(i64::from(guard.alloc_fd(f)))),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_read") => {
            let mem = mem_of(state)?;
            let fd = arg_i64(args, 0)? as i32;
            let out = arg_u64(args, 1)?;
            let count = arg_u64(args, 2)? as usize;
            let mut buf = vec![0u8; count];
            let res = if fd == 0 {
                if state.lock().unwrap().captured.is_some() {
                    Ok(0)
                } else {
                    io::stdin().read(&mut buf)
                }
            } else {
                let mut guard = state.lock().unwrap();
                match guard.files.get_mut(&fd) {
                    Some(f) => f.read(&mut buf),
                    None => return Ok(Out::Int(-9)), // -EBADF
                }
            };
            match res {
                Ok(n) => {
                    caller.store().write_memory(mem, out, &buf[..n])?;
                    Ok(Out::Int(n as i64))
                }
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_write") => {
            let mem = mem_of(state)?;
            let fd = arg_i64(args, 0)? as i32;
            let ptr = arg_u64(args, 1)?;
            let count = arg_u64(args, 2)? as usize;
            let data = caller.store().read_memory(mem, ptr, count)?;
            let res = if fd == 1 || fd == 2 {
                state.lock().unwrap().output(fd == 2, &data)
            } else {
                let mut guard = state.lock().unwrap();
                match guard.files.get_mut(&fd) {
                    Some(f) => f.write(&data),
                    None => return Ok(Out::Int(-9)), // -EBADF
                }
            };
            match res {
                Ok(n) => Ok(Out::Int(n as i64)),
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_pwrite") => {
            let mem = mem_of(state)?;
            let fd = arg_i64(args, 0)? as i32;
            let ptr = arg_u64(args, 1)?;
            let count = arg_u64(args, 2)? as usize;
            let offset = arg_u64(args, 3)?;
            let data = caller.store().read_memory(mem, ptr, count)?;
            let guard = state.lock().unwrap();
            let Some(f) = guard.files.get(&fd) else {
                return Ok(Out::Int(-9));
            };
            match f.write_at(&data, offset) {
                Ok(n) => Ok(Out::Int(n as i64)),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_close") => {
            let fd = arg_i64(args, 0)? as i32;
            if fd <= 2 {
                return Ok(Out::Int(0));
            }
            let mut guard = state.lock().unwrap();
            if guard.files.remove(&fd).is_some() {
                Ok(Out::Int(0))
            } else {
                Ok(Out::Int(-9))
            }
        }
        ("env", "squid_sync") => {
            let fd = arg_i64(args, 0)? as i32;
            let guard = state.lock().unwrap();
            let Some(f) = guard.files.get(&fd) else {
                return Ok(Out::Int(-9));
            };
            match f.sync_all() {
                Ok(()) => Ok(Out::Int(0)),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_file_size") => {
            let fd = arg_i64(args, 0)? as i32;
            let mut guard = state.lock().unwrap();
            let Some(f) = guard.files.get_mut(&fd) else {
                return Ok(Out::Int(-9));
            };
            match f.metadata() {
                Ok(m) => Ok(Out::Int(m.len() as i64)),
                Err(_) => match f.seek(SeekFrom::End(0)) {
                    Ok(sz) => Ok(Out::Int(sz as i64)),
                    Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
                },
            }
        }
        ("env", "squid_truncate") => {
            let fd = arg_i64(args, 0)? as i32;
            let len = arg_u64(args, 1)?;
            let guard = state.lock().unwrap();
            let Some(f) = guard.files.get(&fd) else {
                return Ok(Out::Int(-9));
            };
            match f.set_len(len) {
                Ok(()) => Ok(Out::Int(0)),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_rename") => {
            let mem = mem_of(state)?;
            let before = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let after = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 1)?)?);
            match fs::rename(&before, &after) {
                Ok(()) => Ok(Out::Int(0)),
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_remove") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            match fs::remove_file(&path) {
                Ok(()) => Ok(Out::Int(0)),
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_mkdir") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            match fs::create_dir(&path) {
                Ok(()) => Ok(Out::Int(0)),
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_real_path") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let out = arg_u64(args, 1)?;
            let cap = arg_u64(args, 2)? as usize;
            match fs::canonicalize(&path) {
                Ok(resolved) => {
                    let bytes = resolved.into_os_string().into_vec();
                    if bytes.len() < cap {
                        let mut nul_bytes = bytes.clone();
                        nul_bytes.push(0);
                        caller.store().write_memory(mem, out, &nul_bytes)?;
                    }
                    Ok(Out::Int(bytes.len() as i64))
                }
                Err(e) => Ok(Out::Int(i64::from(state.lock().unwrap().set_errno(&e)))),
            }
        }
        ("env", "squid_path_kind") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            match fs::metadata(&path) {
                Ok(m) if m.is_file() => Ok(Out::Int(1)),
                Ok(m) if m.is_dir() => Ok(Out::Int(2)),
                Ok(_) => Ok(Out::Int(-1)),
                Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Out::Int(0)),
                Err(e) => {
                    let _ = state.lock().unwrap().set_errno(&e);
                    Ok(Out::Int(-1))
                }
            }
        }
        ("env", "squid_lstat_kind") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            match fs::symlink_metadata(&path) {
                Ok(m) if m.file_type().is_symlink() => Ok(Out::Int(3)),
                Ok(m) if m.is_file() => Ok(Out::Int(1)),
                Ok(m) if m.is_dir() => Ok(Out::Int(2)),
                Ok(_) => Ok(Out::Int(3)),
                Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Out::Int(0)),
                Err(e) => {
                    let _ = state.lock().unwrap().set_errno(&e);
                    Ok(Out::Int(-1))
                }
            }
        }
        ("env", "squid_directory_open") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let read_dir = match fs::read_dir(&path) {
                Ok(rd) => rd,
                Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(Out::Int(0)),
                Err(e) => {
                    let _ = state.lock().unwrap().set_errno(&e);
                    return Ok(Out::Int(-1));
                }
            };
            let mut entries = Vec::new();
            for item in read_dir {
                let Ok(entry) = item else { continue };
                if let Ok(meta) = fs::symlink_metadata(entry.path()) {
                    if meta.is_file() {
                        entries.push(entry.file_name().into_vec());
                    }
                }
            }
            let mut guard = state.lock().unwrap();
            let handle = guard.next_dir;
            guard.next_dir += 1;
            guard.dirs.insert(handle, DirCursor { entries, index: 0 });
            Ok(Out::Int(handle))
        }
        ("env", "squid_directory_next") => {
            let mem = mem_of(state)?;
            let handle = arg_i64(args, 0)?;
            let out = arg_u64(args, 1)?;
            let cap = arg_u64(args, 2)? as usize;
            let entry = {
                let mut guard = state.lock().unwrap();
                let Some(cursor) = guard.dirs.get_mut(&handle) else {
                    return Ok(Out::Int(-1));
                };
                if cursor.index >= cursor.entries.len() {
                    return Ok(Out::Int(0));
                }
                let name = cursor.entries[cursor.index].clone();
                if name.len() > cap {
                    return Ok(Out::Int(name.len() as i64));
                }
                cursor.index += 1;
                name
            };
            if !entry.is_empty() {
                caller.store().write_memory(mem, out, &entry)?;
            }
            Ok(Out::Int(entry.len() as i64))
        }
        ("env", "squid_directory_close") => {
            let handle = arg_i64(args, 0)?;
            let mut guard = state.lock().unwrap();
            Ok(Out::Int(if guard.dirs.remove(&handle).is_some() { 0 } else { -1 }))
        }
        ("env", "squid_last_errno") => {
            Ok(Out::Int(i64::from(state.lock().unwrap().last_errno.load(Ordering::Relaxed))))
        }
        ("env", "squid_lock_open") => {
            let mem = mem_of(state)?;
            let path = path_from_bytes(&read_cstr(caller, mem, arg_u64(args, 0)?)?);
            let mut guard = state.lock().unwrap();
            match OpenOptions::new().read(true).write(true).create(true).open(&path) {
                Ok(f) => Ok(Out::Int(i64::from(guard.alloc_fd(f)))),
                Err(e) => Ok(Out::Int(i64::from(guard.set_errno(&e)))),
            }
        }
        ("env", "squid_try_lock" | "squid_unlock") => Ok(Out::Int(0)),
        ("env", "squid_available_workers") => Ok(Out::Int(1)),
        ("env", "squid_runtime_observation") => Ok(Out::Int(0)),
        ("env", "squid_runtime_memory_mark") => Ok(Out::Void),

        // Multi-process / daemon transport stubs (single-process Wasm execution).
        ("env", "squid_fork" | "squid_worker_spawn") => Ok(Out::Int(-38)), // -ENOSYS
        ("env", "squid_persist_open" | "squid_check_reply_open" | "squid_emit_pool_open") => Ok(Out::Int(0)),
        ("env", "squid_persist_node" | "squid_persist_edge" | "squid_persist_publish" | "squid_persist_read" | "squid_persist_read_at" | "squid_persist_consumers" | "squid_emit_pool_begin_wave" | "squid_emit_pool_wait_wave" | "squid_emit_pool_sync_len" | "squid_emit_pool_sync_read" | "squid_emit_pool_read_job" | "squid_check_reply_append" | "squid_wait_success") => {
            Ok(Out::Int(0))
        }
        ("env", "squid_persist_claim") => Ok(Out::Int(-95)), // -ENOTSUP
        ("env", "squid_persist_size" | "squid_persist_wait_core" | "squid_emit_pool_worker_wait" | "squid_emit_pool_claim_job" | "squid_emit_pool_wait_job" | "squid_check_reply_size" | "squid_check_reply_copy" | "squid_worker_descriptor" | "squid_worker_stop" | "squid_detach_session") => {
            Ok(Out::Int(-1))
        }
        ("env", "squid_persist_kill_child" | "squid_persist_fail" | "squid_persist_close" | "squid_emit_pool_close" | "squid_emit_pool_stop" | "squid_emit_pool_publish_job" | "squid_emit_pool_worker_done" | "squid_check_reply_close" | "squid_worker_detach" | "squid_null_standard_io" | "squid_request_fail_oom" | "squid_request_fail") => {
            Ok(Out::Void)
        }
        ("env", "squid_job_exit") => {
            let code = arg_i64(args, 0)? as i32;
            state.lock().unwrap().exit_code = Some(code);
            Err(exit_err(code))
        }
        ("env", "squid_request_start" | "squid_request_begin" | "squid_request_input_fd" | "squid_request_transport_reply_open" | "squid_request_transport_finish" | "squid_request_transport_run") => {
            Ok(Out::Int(-38))
        }
        ("env", "squid_request_token") => Ok(Out::Int(0)),
        ("env", "system") => Ok(Out::Int(-1)),
        _ => Err(host_err(format!("unsupported wtime host import: {module}.{name}"))),
    }
}

fn parse_args() -> Result<Options, String> {
    let raw: Vec<Vec<u8>> = std::env::args_os()
        .skip(1)
        .map(std::ffi::OsString::into_vec)
        .collect();
    let mut own = raw;
    let mut program_tail = Vec::new();
    if let Some(pos) = own.iter().position(|a| a == b"--") {
        program_tail = own.split_off(pos + 1);
        own.pop();
    }
    let mut module: Option<PathBuf> = None;
    let mut entry: Option<String> = None;
    let mut policy = ExecutionPolicy::Decoded;
    let mut threads_opt: Option<i64> = None;
    let mut max_instructions: usize = 100_000_000;
    let mut max_memory_mb: u64 = 16_384;
    let mut timing_json: Option<PathBuf> = None;
    let mut worker = false;

    let mut i = 0;
    while i < own.len() {
        let arg = String::from_utf8_lossy(&own[i]).into_owned();
        if arg == "-h" || arg == "--help" {
            println!("{USAGE}");
            std::process::exit(0);
        } else if arg == "--worker" {
            worker = true;
        } else if arg == "--entry" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --entry".into());
            };
            entry = Some(String::from_utf8_lossy(v).into_owned());
        } else if arg == "--threads" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --threads".into());
            };
            let n: i64 = String::from_utf8_lossy(v)
                .parse()
                .map_err(|_| "invalid --threads value".to_string())?;
            threads_opt = Some(n);
        } else if arg == "--execution" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --execution".into());
            };
            policy = match String::from_utf8_lossy(v).as_ref() {
                "decoded" => ExecutionPolicy::Decoded,
                "compact" => ExecutionPolicy::Compact,
                "register" => ExecutionPolicy::Register,
                other => return Err(format!("unknown --execution tier: {other}")),
            };
        } else if arg == "--max-instructions" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --max-instructions".into());
            };
            max_instructions = String::from_utf8_lossy(v)
                .parse()
                .map_err(|_| "invalid --max-instructions".to_string())?;
        } else if arg == "--max-memory-mb" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --max-memory-mb".into());
            };
            max_memory_mb = String::from_utf8_lossy(v)
                .parse()
                .map_err(|_| "invalid --max-memory-mb".to_string())?;
        } else if arg == "--timing-json" {
            i += 1;
            let Some(v) = own.get(i) else {
                return Err("missing value for --timing-json".into());
            };
            timing_json = Some(path_from_bytes(v));
        } else if arg.starts_with('-') {
            return Err(format!("unknown option: {arg}"));
        } else if module.is_none() {
            module = Some(path_from_bytes(&own[i]));
        } else {
            return Err(format!("unexpected positional argument: {arg}"));
        }
        i += 1;
    }

    if worker && (timing_json.is_some() || !program_tail.is_empty()) {
        return Err("--worker takes arguments from stdin and does not support --timing-json".into());
    }
    let module = module.ok_or_else(|| "missing module.wasm argument".to_string())?;
    let mut program_args = Vec::with_capacity(1 + program_tail.len());
    program_args.push(module.as_os_str().as_bytes().to_vec());
    program_args.extend(program_tail);
    Ok(Options {
        module,
        entry,
        policy,
        threads: threads_opt,
        max_instructions,
        max_memory_mb,
        timing_json,
        program_args,
        worker,
    })
}

struct LoadedModule {
    engine: Engine,
    module: Module,
    resource_dir: Option<Vec<u8>>,
    compile_ns: u64,
    threads: Option<i64>,
}

fn load_module(opts: &Options) -> Result<LoadedModule, String> {
    let bytes = fs::read(&opts.module)
        .map_err(|e| format!("failed to read {}: {e}", opts.module.display()))?;
    let max_bytes = opts.max_memory_mb.saturating_mul(1024 * 1024);
    let mut limits = ResourceLimits::default();
    limits.max_module_bytes = bytes.len().saturating_add(1024).max(256 * 1024 * 1024);
    limits.max_types = 500_000;
    limits.max_functions = 500_000;
    limits.max_globals = 500_000;
    limits.max_locals = 200_000;
    limits.max_total_locals = 10_000_000;
    limits.max_stack_height = 500_000;
    limits.max_call_depth = 50_000;
    limits.max_memory_pages = max_bytes / 65_536;
    limits.max_memory_bytes = max_bytes;
    limits.max_store_memory_bytes = max_bytes;
    limits.max_store_objects = 2_000_000;
    limits.max_elements = 500_000;
    limits.max_data_segments = 500_000;
    limits.max_instructions = opts.max_instructions;

    let config = Config {
        features: FeatureSet::all_phase3_core(),
        limits,
    };
    let engine = Engine::with_execution_policy(config, opts.policy)
        .map_err(|e| format!("wtime engine error: {e}"))?;

    let t0 = Instant::now();
    let module = engine
        .compile(&bytes)
        .map_err(|e| format!("wtime compile error: {e}"))?;
    let compile_ns = t0.elapsed().as_nanos() as u64;

    let resource_dir = fs::canonicalize(&opts.module)
        .ok()
        .and_then(|p| {
            p.parent().map(|d| {
                let mut bytes = d.as_os_str().as_bytes().to_vec();
                if !bytes.ends_with(b"/") {
                    bytes.push(b'/');
                }
                bytes
            })
        });
    Ok(LoadedModule {
        engine,
        module,
        resource_dir,
        compile_ns,
        threads: opts.threads,
    })
}

fn instantiate_module(
    loaded: &LoadedModule,
    state: &Arc<Mutex<HostState>>,
) -> Result<(Store, wtime_runtime::Instance, u64), String> {
    let mut store = Store::new(&loaded.engine);
    let mut linker = Linker::new(&loaded.engine);

    let mut defined: HashSet<(String, String)> = HashSet::new();
    for (imp_mod, imp_name, _ty_idx, func_ty) in loaded.module.function_imports() {
        let mod_str = imp_mod.to_string();
        let name_str = imp_name.to_string();
        if !defined.insert((mod_str.clone(), name_str.clone())) {
            continue;
        }
        let params = func_ty.params.clone();
        let results = func_ty.results.clone();
        let st = Arc::clone(state);
        let f = store
            .create_host_func_with_caller(func_ty.clone(), move |caller, args| {
                let out = dispatch_import(&mod_str, &name_str, caller, args, &st, &params)?;
                box_result(&results, out)
            })
            .map_err(|e| format!("failed to create host import {imp_mod}.{imp_name}: {e}"))?;
        linker
            .define(imp_mod, imp_name, External::Func(f))
            .map_err(|e| format!("failed to define {imp_mod}.{imp_name}: {e}"))?;
    }

    let t1 = Instant::now();
    let instance = linker
        .instantiate(&mut store, &loaded.module)
        .map_err(|e| format!("wtime instantiate error: {e}"))?;
    let instantiate_ns = t1.elapsed().as_nanos() as u64;

    if let Ok(External::Memory(mem)) = instance.export(&store, "memory") {
        state.lock().unwrap().memory = Some(mem);
    }
    if let Ok(External::Func(res_fn)) = instance.export(&store, "goose.reserve") {
        state.lock().unwrap().reserve_fn = Some(res_fn);
    }
    if let Ok(External::Func(alloc_fn)) = instance.export(&store, "goose.packet_alloc") {
        state.lock().unwrap().packet_alloc_fn = Some(alloc_fn);
    }
    Ok((store, instance, instantiate_ns))
}

#[allow(clippy::too_many_arguments)]
fn run_worker_wtime(
    loaded: &Arc<LoadedModule>,
    rt: Arc<threads::ThreadRuntime>,
    args: Vec<Vec<u8>>,
    captured: Option<Arc<Mutex<CapturedOutput>>>,
    run_id: i64,
    worker_id: i32,
    threads::WorkerPacket { bytes: packet, arrays }: threads::WorkerPacket,
    contained: bool,
) -> threads::WorkerOutcome {
    let mut host = HostState::new(args, loaded.resource_dir.clone());
    host.threads = Some(rt);
    host.self_thread_id = Some(run_id);
    host.worker_arrays = arrays;
    host.contained = contained;
    host.captured = captured;
    let state = Arc::new(Mutex::new(host));
    let (mut store, instance, _) = match instantiate_module(loaded, &state) {
        Ok(x) => x,
        Err(e) => return threads::WorkerOutcome::Abort(format!("{e} (line 0)")),
    };
    let mem = match state.lock().unwrap().memory {
        Some(m) => m,
        None => return threads::WorkerOutcome::Abort("worker module missing memory export (line 0)".into()),
    };
    let Ok(External::Func(worker_fn)) = instance.export(&store, "goose.worker") else {
        return threads::WorkerOutcome::Abort("worker module missing goose.worker export (line 0)".into());
    };
    let is_64 = loaded.module.function_imports().into_iter().any(|(m, n, _, ft)| {
        m == "goose"
            && (((n == "thread_spawn" || n == "thread_spawnv") && ft.params.get(1) == Some(&ValType::I64))
                || (n == "write" && ft.params.first() == Some(&ValType::I64)))
    });
    let ptr_val = if packet.is_empty() {
        if is_64 { Value::I64(0) } else { Value::I32(0) }
    } else {
        let Some(alloc_fn) = state.lock().unwrap().packet_alloc_fn else {
            return threads::WorkerOutcome::Abort("worker module missing goose.packet_alloc export (line 0)".into());
        };
        let len_i32 = packet.len() as i32;
        let ptr_val = match store.invoke(alloc_fn, &[Value::I32(len_i32)]) {
            Ok(RunOutcome::Returned(vals)) if !vals.is_empty() => vals[0].clone(),
            Ok(_) => return threads::WorkerOutcome::Abort("goose.packet_alloc did not return address (line 0)".into()),
            Err(e) => return threads::WorkerOutcome::Abort(format!("{e} (line 0)")),
        };
        let ptr_u64 = match &ptr_val {
            Value::I32(p) => u64::from(*p as u32),
            Value::I64(p) => *p as u64,
            _ => return threads::WorkerOutcome::Abort("goose.packet_alloc did not return address (line 0)".into()),
        };
        if let Err(e) = store.write_memory(mem, ptr_u64, &packet) {
            return threads::WorkerOutcome::Abort(format!("{e} (line 0)"));
        }
        ptr_val
    };
    match store.invoke(worker_fn, &[Value::I32(worker_id), ptr_val, Value::I32(packet.len() as i32)]) {
        Ok(RunOutcome::Returned(_)) => threads::WorkerOutcome::Ok,
        Ok(other) => threads::WorkerOutcome::Abort(format!("unexpected worker outcome: {other:?} (line 0)")),
        Err(err) => {
            if let Some(code) = state.lock().unwrap().exit_code {
                threads::WorkerOutcome::Exit(code)
            } else if let Some(msg) = state.lock().unwrap().abort_message.clone() {
                threads::WorkerOutcome::Abort(msg)
            } else {
                let text = format!("{err}");
                if text.contains("divide by zero") || text.contains("division by zero") || text.contains("integer overflow") {
                    threads::WorkerOutcome::Abort("division by zero (line 0)".to_string())
                } else {
                    threads::WorkerOutcome::Abort(format!("{text} (line 0)"))
                }
            }
        }
    }
}

fn execute_module(
    loaded: &Arc<LoadedModule>,
    entry: Option<&str>,
    state: &Arc<Mutex<HostState>>,
) -> Result<(i32, u64, u64), String> {
    let (mut store, instance, instantiate_ns) = instantiate_module(loaded, state)?;
    let thread_rt = if instance.export(&store, "goose.worker").is_ok() {
        let rt = threads::ThreadRuntime::new(loaded.threads);
        let loaded_c = Arc::clone(loaded);
        let rt_c = Arc::clone(&rt);
        let (args_c, cap_c) = {
            let guard = state.lock().unwrap();
            (guard.args.clone(), guard.captured.clone())
        };
        rt.set_runner(Arc::new(move |run_id, worker_id, packet, contained| {
            run_worker_wtime(&loaded_c, Arc::clone(&rt_c), args_c.clone(), cap_c.clone(), run_id, worker_id, packet, contained)
        }));
        state.lock().unwrap().threads = Some(Arc::clone(&rt));
        Some(rt)
    } else {
        None
    };

    let t2 = Instant::now();
    let mut exit_code: i32 = 0;

    let invoke_export = |store: &mut Store, export_name: &str| -> Result<Option<i32>, String> {
        let External::Func(func) = instance
            .export(store, export_name)
            .map_err(|e| format!("missing export {export_name}: {e}"))?
        else {
            return Err(format!("export {export_name} is not a function"));
        };
        match store.invoke(func, &[]) {
            Ok(RunOutcome::Returned(vals)) => match vals.first() {
                Some(Value::I32(code)) => Ok(Some(*code)),
                Some(Value::I64(code)) => Ok(Some(*code as i32)),
                _ => Ok(None),
            },
            Ok(other) => Err(format!("unexpected outcome from {export_name}: {other:?}")),
            Err(err) => {
                if let Some(code) = state.lock().unwrap().exit_code {
                    return Ok(Some(code));
                }
                let mut guard = state.lock().unwrap();
                if let Some(msg) = &guard.abort_message {
                    let message = format!("{msg}\n");
                    guard.output_all(true, message.as_bytes());
                    return Ok(Some(1));
                }
                Err(format!("wtime runtime error in {export_name}: {err}"))
            }
        }
    };

    let mut run_err: Option<String> = None;
    if instance.export(&store, "_start").is_ok() {
        match invoke_export(&mut store, "_start") {
            Ok(Some(code)) => exit_code = code,
            Ok(None) => {}
            Err(e) => run_err = Some(e),
        }
    }
    if run_err.is_none()
        && state.lock().unwrap().exit_code.is_none()
        && state.lock().unwrap().abort_message.is_none()
        && let Some(entry_name) = entry
    {
        match invoke_export(&mut store, entry_name) {
            Ok(Some(code)) => exit_code = code,
            Ok(None) => {}
            Err(e) => run_err = Some(e),
        }
    }
    if let Some(rt) = &thread_rt {
        {
            let guard = state.lock().unwrap();
            if let Some(code) = guard.exit_code {
                rt.shutdown_fatal(threads::WorkerOutcome::Exit(code));
            } else if let Some(msg) = guard.abort_message.clone() {
                rt.shutdown_fatal(threads::WorkerOutcome::Abort(msg));
            } else if let Some(msg) = &run_err {
                rt.shutdown_fatal(threads::WorkerOutcome::Abort(msg.clone()));
            }
        }
        if let Some(fatal) = rt.join_all() {
            match fatal {
                threads::WorkerOutcome::Ok => {}
                threads::WorkerOutcome::Exit(code) => exit_code = code,
                threads::WorkerOutcome::Abort(msg) => {
                    if run_err.is_none() {
                        let message = format!("{msg}\n");
                        state.lock().unwrap().output_all(true, message.as_bytes());
                        exit_code = 1;
                    }
                }
            }
        }
    }
    if let Some(err) = run_err {
        return Err(err);
    }
    let run_ns = t2.elapsed().as_nanos() as u64;
    Ok((exit_code, instantiate_ns, run_ns))
}

fn run_module(opts: &Options) -> Result<i32, String> {
    let loaded = Arc::new(load_module(opts)?);
    if opts.worker {
        return worker::serve(opts, &loaded)
            .map(|()| 0)
            .map_err(|err| err.to_string());
    }
    let state = Arc::new(Mutex::new(HostState::new(
        opts.program_args.clone(),
        loaded.resource_dir.clone(),
    )));
    let (exit_code, instantiate_ns, run_ns) = execute_module(&loaded, opts.entry.as_deref(), &state)?;
    let compile_ns = loaded.compile_ns;

    let _ = io::stdout().flush();
    let _ = io::stderr().flush();

    if let Some(path) = &opts.timing_json {
        let json = format!(
            "{{\"engine\":\"wtime\",\"compile_ns\":{compile_ns},\"instantiate_ns\":{instantiate_ns},\"run_ns\":{run_ns}}}\n"
        );
        if let Some(parent) = path.parent() {
            if !parent.as_os_str().is_empty() && parent != Path::new("") {
                let _ = fs::create_dir_all(parent);
            }
        }
        fs::write(path, json).map_err(|e| format!("failed to write {}: {e}", path.display()))?;
    }
    Ok(exit_code)
}

fn main() -> ExitCode {
    let opts = match parse_args() {
        Ok(o) => o,
        Err(msg) => {
            eprintln!("{USAGE}\ngoose-wtime: error: {msg}");
            return ExitCode::from(2);
        }
    };
    let result = std::thread::Builder::new()
        .stack_size(64 * 1024 * 1024)
        .spawn(move || run_module(&opts))
        .expect("spawn wtime host thread")
        .join()
        .unwrap_or_else(|_| Err("wtime host thread panicked".into()));
    match result {
        Ok(code) => ExitCode::from((code & 0xff) as u8),
        Err(msg) => {
            eprintln!("goose-wtime: {msg}");
            ExitCode::from(1)
        }
    }
}
