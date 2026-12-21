//! The imports of a direct Goose module, as scripts/run_wasmtime.py has them.
//!
//! Each is defined with the type the module declares for it, so one handler
//! serves both kinds of module: an address is an i32 in a 32-bit memory and an
//! i64 in a 64-bit one, and a slice is one packed i64 or two i64 (`Arguments`).
//! A handler reads integers as the signed numbers the Python runner sees and
//! refuses what it refuses, with the same words.

#[path = "../../file_range.rs"]
mod file_range;
#[path = "../../threads.rs"]
pub mod threads;

use std::collections::HashSet;
use std::ffi::OsStr;
use std::fs;
use std::io::{Read, Write};
use std::ops::Range;
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use wasmtime::{Caller, Error, Extern, ExternType, Func, Linker, Memory, Module, Result, Val, ValType};

use crate::float::{f32_text, f64_text};
use crate::pytext::{normalized_path, parse_float, parse_int};

/// What a run keeps outside the module: its input, its output so far, and its
/// program arguments.
pub struct Host {
    input: Option<Vec<u8>>,
    /// Where the next whitespace-separated token of `input` starts.
    token_at: usize,
    /// Where `fd_read` continues.
    input_position: usize,
    pub out: Vec<u8>,
    pub err: Vec<u8>,
    pub(crate) shared_out: Option<Arc<Mutex<Vec<u8>>>>,
    pub(crate) shared_err: Option<Arc<Mutex<Vec<u8>>>>,
    pub(crate) threads: Option<Arc<threads::ThreadRuntime>>,
    pub(crate) worker_arrays: threads::WorkerArrays,
    pub(crate) self_thread_id: Option<i64>,
    pub(crate) contained: bool,
    pub(crate) arguments: Vec<Vec<u8>>,
    pub(crate) resource_dir: Option<Vec<u8>>,
    memory: Option<Memory>,
    /// The module's exported `goose.reserve`, once looked for.
    reserve: Option<Option<Func>>,
    /// The module's exported `goose.packet_alloc`, once looked for.
    packet_alloc: Option<Option<Func>>,
    pub(crate) squid: crate::squid::SquidState,
}

impl Host {
    pub fn new(input: Vec<u8>, arguments: Vec<Vec<u8>>) -> Host {
        Self::with_input(Some(input), arguments)
    }

    pub(crate) fn with_input(input: Option<Vec<u8>>, arguments: Vec<Vec<u8>>) -> Host {
        Host {
            input,
            token_at: 0,
            input_position: 0,
            out: Vec::new(),
            err: Vec::new(),
            shared_out: None,
            shared_err: None,
            threads: None,
            worker_arrays: threads::WorkerArrays::default(),
            self_thread_id: None,
            contained: false,
            arguments,
            resource_dir: None,
            memory: None,
            reserve: None,
            packet_alloc: None,
            squid: crate::squid::SquidState::new(),
        }
    }

    pub(crate) fn write_out(&mut self, bytes: &[u8]) {
        if let Some(shared) = &self.shared_out {
            shared.lock().unwrap().extend_from_slice(bytes);
        } else {
            self.out.extend_from_slice(bytes);
        }
    }

    pub(crate) fn write_err(&mut self, bytes: &[u8]) {
        if let Some(shared) = &self.shared_err {
            shared.lock().unwrap().extend_from_slice(bytes);
        } else {
            self.err.extend_from_slice(bytes);
        }
    }

    fn read_input(&mut self) -> Result<&[u8]> {
        if self.input.is_none() {
            let mut input = Vec::new();
            std::io::stdin().lock().read_to_end(&mut input).map_err(|e| failure(e.to_string()))?;
            self.input = Some(input);
        }
        Ok(self.input.as_deref().unwrap())
    }

    /// The next token of the input, split on ASCII whitespace.
    fn token(&mut self) -> Result<&[u8]> {
        let space = |byte: &u8| matches!(byte, b' ' | b'\t' | b'\n' | b'\r' | 0x0b | 0x0c);
        let offset = self.token_at;
        let rest = &self.read_input()?[offset..];
        let Some(start) = rest.iter().position(|byte| !space(byte)) else {
            self.token_at = offset + rest.len();
            // What Python makes of the exhausted token generator.
            return Err(failure("generator raised StopIteration"));
        };
        let end = rest[start..].iter().position(space).map_or(rest.len(), |length| start + length) + offset;
        self.token_at = end;
        Ok(&self.read_input()?[offset + start..end])
    }
}

/// The program ended itself with this code.
#[derive(Debug)]
pub struct ProgramExit(pub i64);

impl std::fmt::Display for ProgramExit {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "program exit {}", self.0)
    }
}

impl std::error::Error for ProgramExit {}

/// A failure of the host's own, reported by its text alone (the Python
/// runner's exceptions), unlike a trap, which Wasmtime describes.
#[derive(Debug)]
pub struct HostFailure(pub String);

impl std::fmt::Display for HostFailure {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl std::error::Error for HostFailure {}

pub fn failure(text: impl Into<String>) -> Error {
    Error::new(HostFailure(text.into()))
}

/// What an import gives back, before the type the module declared for it.
pub(crate) enum Out {
    Nothing,
    Integer(i64),
    Float(f64),
    Float32(f32),
}

pub(crate) type Handler = for<'a, 'b> fn(&'a mut Caller<'b, Host>, &[Val]) -> Result<Out>;

/// Defines every import of `module`, each with the type declared for it.
pub fn define_imports(linker: &mut Linker<Host>, module: &Module) -> Result<()> {
    let mut defined = HashSet::new();
    for import in module.imports() {
        let key = (import.module(), import.name());
        if defined.contains(&key) {
            continue;
        }
        let (Some(handler), ExternType::Func(ty)) = (handler_for(import.module(), import.name()), import.ty()) else {
            return Err(failure(format!("unsupported direct host import: {}.{}", import.module(), import.name())));
        };
        let declared: Vec<ValType> = ty.results().collect();
        linker.func_new(import.module(), import.name(), ty, move |mut caller, values, results| {
            let out = handler(&mut caller, values)?;
            match (out, declared.as_slice()) {
                (Out::Nothing, []) => {}
                (_, []) => return Err(failure("callback produced results when it shouldn't")),
                (Out::Integer(value), [ValType::I32]) => results[0] = Val::I32(value as i32),
                (Out::Integer(value), [ValType::I64]) => results[0] = Val::I64(value),
                (Out::Float(value), [ValType::F64]) => results[0] = Val::F64(value.to_bits()),
                (Out::Float(value), [ValType::F32]) => results[0] = Val::F32((value as f32).to_bits()),
                (Out::Float32(value), [ValType::F32]) => results[0] = Val::F32(value.to_bits()),
                (Out::Float32(value), [ValType::F64]) => results[0] = Val::F64(f64::from(value).to_bits()),
                _ => return Err(failure("host import result does not fit its declared type")),
            }
            Ok(())
        })?;
        defined.insert(key);
    }
    Ok(())
}

fn handler_for(module: &str, name: &str) -> Option<Handler> {
    let handler: Handler = match (module, name) {
        ("goose", "write") => goose_write,
        ("goose", "print_i64") => |caller, values| print(caller, integer(values, 0)?.to_string().as_bytes()),
        ("goose", "print_u64") => |caller, values| print(caller, (integer(values, 0)? as u64).to_string().as_bytes()),
        ("goose", "print_f64") => |caller, values| print(caller, f64_text(float(values, 0)?).as_bytes()),
        ("goose", "print_f32") => |caller, values| print(caller, f32_text(float(values, 0)? as f32).as_bytes()),
        ("goose", "format_f64") => |caller, values| format_float(caller, values, f64_text(float(values, 1)?)),
        ("goose", "format_f32") => |caller, values| format_float(caller, values, f32_text(float(values, 1)? as f32)),
        ("goose", "print_bool") => |caller, values| print(caller, if truth(values, 0)? { b"true" } else { b"false" }),
        ("goose", "newline") => |caller, _| print(caller, b"\n"),
        ("goose", "abort") => goose_abort,
        ("goose", "exit") | ("wasi_snapshot_preview1", "proc_exit") => |_, values| Err(Error::new(ProgramExit(integer(values, 0)?))),
        ("goose", "hardware_threads") => goose_hardware_threads,
        ("goose", "thread_spawn") => goose_thread_spawn,
        ("goose", "thread_spawnv") => goose_thread_spawnv,
        ("goose", "thread_array") => goose_thread_array,
        ("goose", "thread_wait") => goose_thread_wait,
        ("goose", "qput") => goose_qput,
        ("goose", "qget") => goose_qget,
        ("goose", "qpoll") => goose_qpoll,
        ("goose", "qlimit") => goose_qlimit,
        ("env", "bench_input") => |caller, _| {
            let token = caller.data_mut().token()?;
            parse_int(token).map(Out::Integer).map_err(failure)
        },
        ("env", "bench_input_f64") => |caller, _| {
            let token = caller.data_mut().token()?;
            parse_float(token).map(Out::Float).map_err(failure)
        },
        ("env", "bench_clock") | ("env", "gs_os_clock_ns") => |_, _| Ok(Out::Integer(monotonic_ns())),
        ("env", "bench_barrier") => |_, values| match values.first() {
            Some(Val::F32(_) | Val::F64(_)) => Ok(Out::Float(float(values, 0)?)),
            _ => Ok(Out::Integer(integer(values, 0)?)),
        },
        ("env", "bench_sink") | ("env", "emscripten_notify_memory_growth") | ("env", "gs_os_flush_stdout") => {
            |_, _| Ok(Out::Nothing)
        }
        // The stdlib's `os` externs, for a program that reads and writes
        // files (the compiler itself among them).
        ("env", "gs_os_read_file_range") => os_read_file_range,
        ("env", "gs_os_read_file") => os_read_file,
        ("env", "gs_os_write_file") => |caller, values| os_write_file(caller, values, false),
        ("env", "gs_os_write_file_atomic") => os_write_file_atomic,
        ("env", "gs_os_append_file") => |caller, values| os_write_file(caller, values, true),
        ("env", "gs_os_file_exists") => |caller, values| os_stat(caller, values, |kind| kind.is_file()),
        ("env", "gs_os_remove_file") => os_remove_file,
        ("env", "gs_os_rename_file") => os_rename_file,
        ("env", "gs_os_realpath") => os_realpath,
        ("env", "gs_os_make_dir") => os_make_dir,
        ("env", "gs_os_is_dir") => |caller, values| os_stat(caller, values, |kind| kind.is_dir()),
        ("env", "gs_os_remove_dir") => os_remove_dir,
        ("env", "gs_os_list_dir") => os_list_dir,
        ("env", "gs_os_read_line") => os_read_line,
        ("env", "gs_os_read_stdin") => os_read_stdin,
        ("env", "gs_os_read_stdin_max") => os_read_stdin_max,
        ("env", "gs_os_write_stdout") => |caller, values| os_write(caller, values, false),
        ("env", "gs_os_write_stderr") => |caller, values| os_write(caller, values, true),
        ("env", "gs_os_arg_count") => |caller, _| Ok(Out::Integer(caller.data().arguments.len() as i64)),
        ("env", "gs_os_arg") => os_arg,
        ("env", "gs_os_getenv") => os_getenv,
        ("env", "gs_os_resource_dir") => os_resource_dir,
        ("env", "gs_os_time_ns") => |_, _| Ok(Out::Integer(wall_ns())),
        ("env", "gs_os_sleep_ms") => |_, values| {
            let ms = integer(values, 0)?;
            if ms > 0 {
                std::thread::sleep(Duration::from_millis(ms as u64));
            }
            Ok(Out::Nothing)
        },
        ("env", "gs_os_random_u64") => |_, _| Ok(Out::Integer(random_u64() as i64)),
        ("env", "gs_os_random_bytes") => os_random_bytes,
        ("env", "gs_f64_digits") => f64_digits,
        ("env", "gs_find_any") => find_any,
        ("env", "gs_find_pair") => find_pair,
        ("env", "gs_trim_memory") => os_trim_memory,
        // No process can be started from here: libc's system fails.
        ("env", "system") => |_, _| Ok(Out::Integer(-1)),
        ("wasi_snapshot_preview1", "args_sizes_get") => |caller, values| {
            write64(caller, integer(values, 0)?, 1)?;
            write64(caller, integer(values, 1)?, 8)?;
            Ok(Out::Integer(0))
        },
        ("wasi_snapshot_preview1", "args_get") => |caller, values| {
            let (argv, buffer) = (integer(values, 0)?, integer(values, 1)?);
            write64(caller, argv, buffer.into())?;
            write_bytes(caller, buffer.into(), b"program\0")?;
            Ok(Out::Integer(0))
        },
        ("wasi_snapshot_preview1", "environ_sizes_get") => |caller, values| {
            write64(caller, integer(values, 0)?, 0)?;
            write64(caller, integer(values, 1)?, 0)?;
            Ok(Out::Integer(0))
        },
        ("wasi_snapshot_preview1", "environ_get") => |_, _| Ok(Out::Integer(0)),
        ("wasi_snapshot_preview1", "clock_time_get") => |caller, values| {
            let value = match integer(values, 0)? {
                0 => wall_ns(),
                1 => monotonic_ns(),
                _ => return Ok(Out::Integer(28)),
            };
            write64(caller, integer(values, 2)?, value.into())?;
            Ok(Out::Integer(0))
        },
        ("wasi_snapshot_preview1", "fd_write") => fd_write,
        ("wasi_snapshot_preview1", "fd_read") => fd_read,
        ("wasi_snapshot_preview1", "fd_close") => {
            |_, values| Ok(Out::Integer(if (0..=2).contains(&integer(values, 0)?) { 0 } else { 8 }))
        }
        ("wasi_snapshot_preview1", "fd_seek") => {
            |_, values| Ok(Out::Integer(if (0..=2).contains(&integer(values, 0)?) { 70 } else { 8 }))
        }
        _ => return crate::squid::handler_for(module, name),
    };
    Some(handler)
}

// Arguments.

fn value(values: &[Val], index: usize) -> Result<&Val> {
    values.get(index).ok_or_else(|| failure("host import declared with too few parameters"))
}

/// An integer argument as a signed number, an i32 widened.
pub(crate) fn integer(values: &[Val], index: usize) -> Result<i64> {
    match value(values, index)? {
        Val::I32(value) => Ok(i64::from(*value)),
        Val::I64(value) => Ok(*value),
        _ => Err(failure("host import declared with a parameter that is not an integer")),
    }
}

pub(crate) fn float(values: &[Val], index: usize) -> Result<f64> {
    match value(values, index)? {
        Val::F32(bits) => Ok(f64::from(f32::from_bits(*bits))),
        Val::F64(bits) => Ok(f64::from_bits(*bits)),
        _ => Err(failure("host import declared with a parameter that is not a float")),
    }
}

fn truth(values: &[Val], index: usize) -> Result<bool> {
    match value(values, index)? {
        Val::F32(_) | Val::F64(_) => Ok(float(values, index)? != 0.0),
        _ => Ok(integer(values, index)? != 0),
    }
}

/// The arguments of an import that takes slices. A 32-bit module passes a
/// slice as one i64 of pointer (low 32 bits) and element count; a 64-bit one
/// passes the pointer and the count as two i64. Which it is shows in how many
/// parameters there are for the `kinds` the import takes.
struct Arguments<'a> {
    values: &'a [Val],
    at: usize,
    wide: bool,
}

impl<'a> Arguments<'a> {
    fn new(values: &'a [Val], kinds: usize) -> Arguments<'a> {
        Arguments { values, at: 0, wide: values.len() > kinds }
    }

    fn integer(&mut self) -> Result<i64> {
        self.at += 1;
        integer(self.values, self.at - 1)
    }

    /// The pointer and count of a slice, not yet held to the memory.
    fn slice(&mut self) -> Result<(i128, i128)> {
        if self.wide {
            Ok((self.integer()?.into(), self.integer()?.into()))
        } else {
            let packed = self.integer()? as u64;
            Ok(((packed & 0xffff_ffff).into(), (packed >> 32).into()))
        }
    }
}

/// An address that may be an i32 above 2 GiB, which arrives negative; an i64
/// of a 64-bit memory keeps all its bits.
fn address(value: i64) -> i128 {
    if value < 0 {
        (value & 0xffff_ffff).into()
    } else {
        value.into()
    }
}

// Memory.

pub(crate) fn memory(caller: &mut Caller<'_, Host>) -> Result<Memory> {
    if let Some(memory) = caller.data().memory {
        return Ok(memory);
    }
    match caller.get_export("memory") {
        Some(Extern::Memory(memory)) => {
            caller.data_mut().memory = Some(memory);
            Ok(memory)
        }
        _ => Err(failure("module does not export memory")),
    }
}

/// The bytes of a memory of `size` bytes that `length` bytes at `pointer` are.
pub(crate) fn span(size: usize, pointer: i128, length: i128) -> Result<Range<usize>> {
    if pointer < 0 || length < 0 {
        return Err(failure("negative host address"));
    }
    if pointer + length > size as i128 {
        return Err(failure("host write is outside exported memory"));
    }
    Ok(pointer as usize..(pointer + length) as usize)
}

fn resolve_pointer(mem: &Memory, caller: &Caller<'_, Host>, size: usize, pointer: i128) -> i128 {
    if pointer < 0 && !mem.ty(caller).is_64() && size > 0x8000_0000 {
        i128::from((pointer as i32) as u32)
    } else {
        pointer
    }
}

pub(crate) fn read_bytes(caller: &mut Caller<'_, Host>, pointer: i128, length: i128) -> Result<Vec<u8>> {
    let mem = memory(caller)?;
    let data = mem.data(&*caller);
    let ptr = resolve_pointer(&mem, &*caller, data.len(), pointer);
    Ok(data[span(data.len(), ptr, length)?].to_vec())
}

pub(crate) fn write_bytes(caller: &mut Caller<'_, Host>, pointer: i128, bytes: &[u8]) -> Result<()> {
    let mem = memory(caller)?;
    let is_64 = mem.ty(&*caller).is_64();
    let data = mem.data_mut(&mut *caller);
    let ptr = if pointer < 0 && !is_64 && data.len() > 0x8000_0000 {
        i128::from((pointer as i32) as u32)
    } else {
        pointer
    };
    let range = span(data.len(), ptr, bytes.len() as i128)?;
    data[range].copy_from_slice(bytes);
    Ok(())
}

fn write64(caller: &mut Caller<'_, Host>, pointer: i64, value: i128) -> Result<()> {
    // An unsigned 64-bit word, as Python's struct packs it or refuses to.
    let value = u64::try_from(value).map_err(|_| failure("'Q' format requires 0 <= number <= 18446744073709551615"))?;
    write_bytes(caller, pointer.into(), &value.to_le_bytes())
}

// The goose module.

fn print(caller: &mut Caller<'_, Host>, text: &[u8]) -> Result<Out> {
    caller.data_mut().write_out(text);
    Ok(Out::Nothing)
}

fn goose_write(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (pointer, length) = (integer(values, 0)?, integer(values, 1)?);
    let mem = memory(caller)?;
    let is_64 = mem.ty(&*caller).is_64();
    let (data, host) = mem.data_and_store_mut(&mut *caller);
    let ptr = if pointer < 0 && !is_64 && data.len() > 0x8000_0000 {
        i128::from((pointer as i32) as u32)
    } else {
        pointer.into()
    };
    let slice = &data[span(data.len(), ptr, length.into())?];
    if let Some(shared) = &host.shared_out {
        shared.lock().unwrap().extend_from_slice(slice);
    } else {
        host.out.extend_from_slice(slice);
    }
    Ok(Out::Nothing)
}

fn format_float(caller: &mut Caller<'_, Host>, values: &[Val], text: String) -> Result<Out> {
    if text.len() > 32 {
        return Err(failure("formatted float exceeds host buffer"));
    }
    let pointer = address(integer(values, 0)?);
    let data = memory(caller)?.data_mut(&mut *caller);
    let buffer = span(data.len(), pointer, 32)?;
    data[buffer.start..buffer.start + text.len()].copy_from_slice(text.as_bytes());
    Ok(Out::Integer(text.len() as i64))
}

fn goose_abort(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (pointer, length, line) = (integer(values, 0)?, integer(values, 1)?, integer(values, 2)?);
    let message = read_bytes(caller, pointer.into(), length.into())?;
    let text = String::from_utf8_lossy(&message);
    if caller.data().contained {
        Err(failure(format!("{text} (line {line})")))
    } else {
        Err(failure(format!("goose runtime error: {text} (line {line})")))
    }
}

fn write_packet_meta(caller: &mut Caller<'_, Host>, meta_ptr: i64, bytes: &[u8]) -> Result<()> {
    let mem = memory(caller)?;
    let is_64 = mem.ty(&*caller).is_64();
    let dst_ptr: i64 = if bytes.is_empty() {
        0
    } else {
        let alloc = match caller.data().packet_alloc {
            Some(found) => found,
            None => {
                let found = match caller.get_export("goose.packet_alloc") {
                    Some(Extern::Func(function)) => Some(function),
                    _ => None,
                };
                caller.data_mut().packet_alloc = Some(found);
                found
            }
        };
        let Some(alloc) = alloc else {
            return Err(failure("module does not export goose.packet_alloc"));
        };
        let len_i32 = i32::try_from(bytes.len()).map_err(|_| failure("packet exceeds 2 GiB"))?;
        let mut results = [Val::I64(0)];
        alloc.call(&mut *caller, &[Val::I32(len_i32)], &mut results)?;
        let ptr = match results[0] {
            Val::I32(p) => i64::from(p as u32),
            Val::I64(p) => p,
            _ => return Err(failure("goose.packet_alloc did not return an address")),
        };
        write_bytes(caller, address(ptr), bytes)?;
        ptr
    };
    let meta = address(meta_ptr);
    let len_bytes = (bytes.len() as u32).to_le_bytes();
    if is_64 {
        write_bytes(caller, meta, &(dst_ptr as u64).to_le_bytes())?;
        write_bytes(caller, meta + 8, &len_bytes)?;
    } else {
        write_bytes(caller, meta, &(dst_ptr as u32).to_le_bytes())?;
        write_bytes(caller, meta + 4, &len_bytes)?;
    }
    Ok(())
}

fn thread_rt(caller: &Caller<'_, Host>) -> Result<Arc<threads::ThreadRuntime>> {
    caller
        .data()
        .threads
        .clone()
        .ok_or_else(|| failure("thread runtime is not initialized"))
}

fn goose_hardware_threads(caller: &mut Caller<'_, Host>, _values: &[Val]) -> Result<Out> {
    let count = caller.data().threads.as_ref().map_or(1, |rt| rt.hardware_threads());
    Ok(Out::Integer(count))
}

fn goose_thread_spawn(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let worker_id = integer(values, 0)? as i32;
    let ptr = integer(values, 1)?;
    let len = integer(values, 2)?;
    let contained = integer(values, 3)? != 0;
    let packet = if len > 0 { read_bytes(caller, address(ptr), i128::from(len))? } else { Vec::new() };
    let rt = thread_rt(caller)?;
    let id = rt.spawn(worker_id, threads::WorkerPacket::packed(packet), contained).map_err(failure)?;
    Ok(Out::Integer(id))
}

fn goose_thread_spawnv(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let worker_id = integer(values, 0)? as i32;
    let ptr = integer(values, 1)?;
    let len = integer(values, 2)?;
    let contained = integer(values, 3)? != 0;
    let count = integer(values, 4)? as usize;
    let packet = read_bytes(caller, i128::from(ptr), i128::from(len))?;
    let packet = threads::WorkerPacket::gather(packet, count, |start, size| {
        read_bytes(caller, i128::from(start), size as i128).map_err(|e| e.to_string())
    }).map_err(failure)?;
    let id = thread_rt(caller)?.spawn(worker_id, packet, contained).map_err(failure)?;
    Ok(Out::Integer(id))
}

fn goose_thread_array(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let ptr = integer(values, 0)?;
    let len = integer(values, 1)? as usize;
    let data = caller.data_mut().worker_arrays.take(len).map_err(failure)?;
    if !data.is_empty() { write_bytes(caller, i128::from(ptr), &data)?; }
    Ok(Out::Nothing)
}

fn goose_thread_wait(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let id = integer(values, 0)?;
    let want_err = integer(values, 1)? != 0;
    let meta_ptr = integer(values, 2)?;
    let rt = thread_rt(caller)?;
    let self_id = caller.data().self_thread_id;
    match rt.wait(self_id, id, want_err) {
        threads::WaitOutcome::Ok => Ok(Out::Integer(1)),
        threads::WaitOutcome::InvalidHandle => Ok(Out::Integer(-1)),
        threads::WaitOutcome::ContainedAbort(msg) => {
            if let Some(text) = msg {
                write_packet_meta(caller, meta_ptr, text.as_bytes())?;
            }
            Ok(Out::Integer(0))
        }
    }
}

fn goose_qput(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let qkey = integer(values, 0)? as i32;
    let ptr = integer(values, 1)?;
    let len = integer(values, 2)?;
    let bytes = if len > 0 { read_bytes(caller, address(ptr), i128::from(len))? } else { Vec::new() };
    let rt = thread_rt(caller)?;
    Ok(Out::Integer(i64::from(rt.qput(qkey, bytes))))
}

fn goose_qget(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let qkey = integer(values, 0)? as i32;
    let has_timeout = integer(values, 1)? != 0;
    let timeout_ms = integer(values, 2)?;
    let meta_ptr = integer(values, 3)?;
    let rt = thread_rt(caller)?;
    let timeout = if has_timeout { Some(timeout_ms) } else { None };
    match rt.qget(qkey, timeout) {
        Ok(Some(bytes)) => {
            write_packet_meta(caller, meta_ptr, &bytes)?;
            Ok(Out::Integer(1))
        }
        Ok(None) => Ok(Out::Integer(0)),
        Err(threads::WorkerOutcome::Exit(code)) => Err(Error::new(ProgramExit(i64::from(code)))),
        Err(threads::WorkerOutcome::Abort(msg)) => Err(failure(msg)),
        Err(threads::WorkerOutcome::Ok) => Ok(Out::Integer(0)),
    }
}

fn goose_qpoll(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let qkey = integer(values, 0)? as i32;
    let meta_ptr = integer(values, 1)?;
    let rt = thread_rt(caller)?;
    match rt.qpoll(qkey) {
        Some(bytes) => {
            write_packet_meta(caller, meta_ptr, &bytes)?;
            Ok(Out::Integer(1))
        }
        None => Ok(Out::Integer(0)),
    }
}

fn goose_qlimit(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let qkey = integer(values, 0)? as i32;
    let limit = integer(values, 1)?;
    let rt = thread_rt(caller)?;
    Ok(Out::Integer(i64::from(rt.qlimit(qkey, limit))))
}

// The stdlib's os externs.

fn os_read_file_range(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut args = Arguments::new(values, 4);
    let (pointer, length) = args.slice()?;
    let offset = args.integer()?;
    let limit = args.integer()?;
    let control = args.integer()?;
    let path = read_bytes(caller, pointer, length)?;
    let path = PathBuf::from(OsStr::from_bytes(&normalized_path(&path)));
    let Some(data) = file_range::read(&path, offset, limit) else { return Ok(Out::Integer(-1)); };
    append_bytes(caller, control, &data)?;
    Ok(Out::Integer(data.len() as i64))
}

fn os_read_file(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (pointer, length) = arguments.slice()?;
    let control = arguments.integer()?;
    let path = read_bytes(caller, pointer, length)?;
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    match fs::read(OsStr::from_bytes(&normalized_path(&path))) {
        Ok(contents) => {
            append_bytes(caller, control, &contents)?;
            Ok(Out::Integer(1))
        }
        Err(_) => Ok(Out::Integer(0)),
    }
}

fn os_write_file(caller: &mut Caller<'_, Host>, values: &[Val], append: bool) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (path_pointer, path_length) = arguments.slice()?;
    let (pointer, length) = arguments.slice()?;
    let data = memory(caller)?.data(&*caller);
    let path = &data[span(data.len(), path_pointer, path_length)?];
    let contents = &data[span(data.len(), pointer, length)?];
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    let mut options = fs::OpenOptions::new();
    if append {
        options.append(true).create(true);
    } else {
        options.write(true).create(true).truncate(true);
    }
    let written = options.open(OsStr::from_bytes(path)).and_then(|mut file| file.write_all(contents));
    Ok(Out::Integer(written.is_ok().into()))
}

fn os_stat(caller: &mut Caller<'_, Host>, values: &[Val], is: fn(&fs::Metadata) -> bool) -> Result<Out> {
    let (pointer, length) = Arguments::new(values, 1).slice()?;
    let data = memory(caller)?.data(&*caller);
    let path = &data[span(data.len(), pointer, length)?];
    Ok(Out::Integer(fs::metadata(OsStr::from_bytes(path)).is_ok_and(|kind| is(&kind)).into()))
}

fn os_write(caller: &mut Caller<'_, Host>, values: &[Val], error: bool) -> Result<Out> {
    let (pointer, length) = Arguments::new(values, 1).slice()?;
    let (data, host) = memory(caller)?.data_and_store_mut(&mut *caller);
    let text = &data[span(data.len(), pointer, length)?];
    if error {
        if let Some(shared) = &host.shared_err { shared.lock().unwrap().extend_from_slice(text); } else { host.err.extend_from_slice(text); }
    } else {
        if let Some(shared) = &host.shared_out { shared.lock().unwrap().extend_from_slice(text); } else { host.out.extend_from_slice(text); }
    }
    Ok(Out::Nothing)
}

fn os_arg(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (index, control) = (integer(values, 0)?, integer(values, 1)?);
    let argument = usize::try_from(index).ok().and_then(|index| caller.data().arguments.get(index).cloned());
    if let Some(argument) = argument {
        append_bytes(caller, control, &argument)?;
    }
    Ok(Out::Nothing)
}

fn os_getenv(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (pointer, length) = arguments.slice()?;
    let control = arguments.integer()?;
    let name = read_bytes(caller, pointer, length)?;
    match std::env::var_os(OsStr::from_bytes(&name)) {
        Some(value) => {
            append_bytes(caller, control, &value.into_vec())?;
            Ok(Out::Integer(1))
        }
        None => Ok(Out::Integer(0)),
    }
}

fn os_write_file_atomic(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    static NEXT_TMP: AtomicU64 = AtomicU64::new(1);
    let mut arguments = Arguments::new(values, 2);
    let (path_pointer, path_length) = arguments.slice()?;
    let (pointer, length) = arguments.slice()?;
    let data = memory(caller)?.data(&*caller);
    let path = &data[span(data.len(), path_pointer, path_length)?];
    let contents = &data[span(data.len(), pointer, length)?];
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    let target = PathBuf::from(OsStr::from_bytes(path));
    let mut tmp = target.as_os_str().to_os_string();
    tmp.push(format!(".tmp-{}-{}", std::process::id(), NEXT_TMP.fetch_add(1, Ordering::Relaxed)));
    let tmp_path = PathBuf::from(tmp);
    let ok = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp_path)
        .and_then(|mut file| {
            file.write_all(contents)?;
            file.sync_all()
        })
        .and_then(|()| fs::rename(&tmp_path, &target))
        .is_ok();
    if !ok {
        let _ = fs::remove_file(&tmp_path);
    }
    Ok(Out::Integer(ok.into()))
}

fn os_remove_file(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (pointer, length) = Arguments::new(values, 1).slice()?;
    let path = read_bytes(caller, pointer, length)?;
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    Ok(Out::Integer(fs::remove_file(OsStr::from_bytes(&path)).is_ok().into()))
}

fn os_rename_file(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (a_ptr, a_len) = arguments.slice()?;
    let (b_ptr, b_len) = arguments.slice()?;
    let src = read_bytes(caller, a_ptr, a_len)?;
    let dst = read_bytes(caller, b_ptr, b_len)?;
    if src.contains(&0) || dst.contains(&0) {
        return Ok(Out::Integer(0));
    }
    Ok(Out::Integer(fs::rename(OsStr::from_bytes(&src), OsStr::from_bytes(&dst)).is_ok().into()))
}

fn os_realpath(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (pointer, length) = arguments.slice()?;
    let (out, capacity) = arguments.slice()?;
    let path = read_bytes(caller, pointer, length)?;
    if path.contains(&0) {
        return Ok(Out::Integer(-1));
    }
    let Ok(canonical) = fs::canonicalize(OsStr::from_bytes(&path)) else {
        return Ok(Out::Integer(-1));
    };
    let bytes = canonical.into_os_string().into_vec();
    if bytes.len() as i128 >= capacity {
        return Ok(Out::Integer(-1));
    }
    write_bytes(caller, out, &bytes)?;
    Ok(Out::Integer(bytes.len() as i64))
}

fn os_make_dir(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (pointer, length) = Arguments::new(values, 1).slice()?;
    let path_bytes = read_bytes(caller, pointer, length)?;
    if path_bytes.contains(&0) {
        return Ok(Out::Integer(0));
    }
    let path = OsStr::from_bytes(&path_bytes);
    let ok = match fs::create_dir(path) {
        Ok(()) => true,
        Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => fs::metadata(path).is_ok_and(|m| m.is_dir()),
        Err(_) => false,
    };
    Ok(Out::Integer(ok.into()))
}

fn os_remove_dir(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (pointer, length) = Arguments::new(values, 1).slice()?;
    let path = read_bytes(caller, pointer, length)?;
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    Ok(Out::Integer(fs::remove_dir(OsStr::from_bytes(&path)).is_ok().into()))
}

fn os_list_dir(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (pointer, length) = arguments.slice()?;
    let control = arguments.integer()?;
    let path = read_bytes(caller, pointer, length)?;
    if path.contains(&0) {
        return Ok(Out::Integer(0));
    }
    match fs::read_dir(OsStr::from_bytes(&path)) {
        Ok(entries) => {
            let mut names: Vec<Vec<u8>> = Vec::new();
            for item in entries {
                let Ok(entry) = item else { continue };
                let name = entry.file_name().into_vec();
                if !name.contains(&b'\n') {
                    names.push(name);
                }
            }
            names.sort();
            let mut out = Vec::new();
            for name in names {
                out.extend_from_slice(&name);
                out.push(b'\n');
            }
            append_bytes(caller, control, &out)?;
            Ok(Out::Integer(1))
        }
        Err(_) => Ok(Out::Integer(0)),
    }
}

fn os_read_line(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let control = integer(values, 0)?;
    let line = {
        let host = caller.data_mut();
        let position = host.input_position;
        let input = host.read_input()?;
        if position >= input.len() {
            return Ok(Out::Integer(0));
        }
        let rest = &input[position..];
        let (mut slice, consumed) = match rest.iter().position(|&b| b == b'\n') {
            Some(at) => (&rest[..at], at + 1),
            None => (rest, rest.len()),
        };
        if slice.ends_with(b"\r") {
            slice = &slice[..slice.len() - 1];
        }
        let owned = slice.to_vec();
        host.input_position += consumed;
        owned
    };
    append_bytes(caller, control, &line)?;
    Ok(Out::Integer(1))
}

fn os_read_stdin(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let control = integer(values, 0)?;
    let rest = {
        let host = caller.data_mut();
        let position = host.input_position;
        let input = host.read_input()?;
        if position >= input.len() {
            return Ok(Out::Nothing);
        }
        let owned = input[position..].to_vec();
        host.input_position = input.len();
        owned
    };
    append_bytes(caller, control, &rest)?;
    Ok(Out::Nothing)
}

fn os_read_stdin_max(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let control = integer(values, 0)?;
    let limit = integer(values, 1)?;
    if limit <= 0 {
        return Ok(Out::Integer(0));
    }
    let chunk = {
        let host = caller.data_mut();
        let position = host.input_position;
        let input = host.read_input()?;
        if position >= input.len() {
            return Ok(Out::Integer(0));
        }
        let end = input.len().min(position.saturating_add(limit as usize));
        let owned = input[position..end].to_vec();
        host.input_position = end;
        owned
    };
    append_bytes(caller, control, &chunk)?;
    Ok(Out::Integer(1))
}

fn os_random_bytes(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 1);
    let (pointer, length) = arguments.slice()?;
    if length > 0 {
        let len = usize::try_from(length).map_err(|_| failure("invalid random_bytes length"))?;
        let mut buf = vec![0u8; len];
        let mut filled = false;
        if let Ok(mut f) = fs::File::open("/dev/urandom") {
            filled = f.read_exact(&mut buf).is_ok();
        }
        if !filled {
            for chunk in buf.chunks_mut(8) {
                let r = random_u64().to_le_bytes();
                chunk.copy_from_slice(&r[..chunk.len()]);
            }
        }
        write_bytes(caller, pointer, &buf)?;
    }
    Ok(Out::Integer(1))
}

fn f64_digits(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let x = float(values, 0)?;
    let wide = values.len() > 3;
    let (ptr, len, point_ptr) = if wide {
        (integer(values, 1)?.into(), integer(values, 2)?.into(), address(integer(values, 3)?))
    } else {
        let packed = integer(values, 1)? as u64;
        (((packed & 0xffff_ffff) as i128), ((packed >> 32) as i128), address(integer(values, 2)?))
    };
    if !x.is_finite() || x == 0.0 {
        return Ok(Out::Integer(0));
    }
    let (digits_num, exp) = crate::float::f64_shortest(x.abs());
    let digits_str = digits_num.to_string();
    let trimmed = digits_str.trim_end_matches('0').as_bytes();
    let point = i64::from(exp) + 1;
    let n = trimmed.len().min(usize::try_from(len.max(0)).unwrap_or(0));
    if n > 0 {
        write_bytes(caller, ptr, &trimmed[..n])?;
    }
    write_bytes(caller, point_ptr, &point.to_le_bytes())?;
    Ok(Out::Integer(n as i64))
}

fn os_resource_dir(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let control = integer(values, 0)?;
    let Some(dir) = caller.data().resource_dir.clone() else {
        return Ok(Out::Integer(0));
    };
    append_bytes(caller, control, &dir)?;
    Ok(Out::Integer(1))
}

fn random_u64() -> u64 {
    let mut buf = [0u8; 8];
    if let Ok(mut f) = fs::File::open("/dev/urandom") {
        if f.read_exact(&mut buf).is_ok() {
            return u64::from_le_bytes(buf);
        }
    }
    wall_ns() as u64 ^ (u64::from(std::process::id()) << 32)
}

/// Appends to the growable byte array whose control is at `control`: the
/// module's exported `goose.reserve(control, count) -> address` makes the
/// room, as a push in the program would (it grows memory, moves the array's
/// length and its region's cursor, and aborts if there is no room), and says
/// where the bytes go (docs/TARGET.md). An address is an i32 in a 32-bit
/// memory and an i64 in a 64-bit one.
fn append_bytes(caller: &mut Caller<'_, Host>, control: i64, bytes: &[u8]) -> Result<()> {
    let reserve = match caller.data().reserve {
        Some(found) => found,
        None => {
            let found = match caller.get_export("goose.reserve") {
                Some(Extern::Func(function)) => Some(function),
                _ => None,
            };
            caller.data_mut().reserve = Some(found);
            found
        }
    };
    let Some(reserve) = reserve else {
        return Err(failure("module does not export goose.reserve"));
    };
    let ty = reserve.ty(&*caller);
    let fitted = |kind: ValType, value: i64| match kind {
        ValType::I32 => Ok(Val::I32(value as i32)),
        ValType::I64 => Ok(Val::I64(value)),
        _ => Err(failure("goose.reserve is not (address, address) -> address")),
    };
    let mut kinds = ty.params();
    let arguments = match (kinds.next(), kinds.next(), kinds.next(), ty.results().len()) {
        (Some(first), Some(second), None, 1) => [fitted(first, control)?, fitted(second, bytes.len() as i64)?],
        _ => return Err(failure("goose.reserve is not (address, address) -> address")),
    };
    let mut destination = [Val::I64(0)];
    // A trap in there is reported as that call's own, as the Python runner
    // reports it, not as one more cause under this import's.
    reserve.call(&mut *caller, &arguments, &mut destination).map_err(|error| {
        if error.is::<ProgramExit>() || error.is::<HostFailure>() {
            error
        } else {
            failure(format!("{error:?}"))
        }
    })?;
    let destination = match destination[0] {
        Val::I32(destination) => address(destination.into()),
        Val::I64(destination) => address(destination),
        _ => return Err(failure("goose.reserve is not (address, address) -> address")),
    };
    write_bytes(caller, destination, bytes)
}

// std's byte-set searches: a set's members are its first 256 bytes.

fn find_any(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 2);
    let (pointer, length) = arguments.slice()?;
    let members = address(arguments.integer()?);
    let data = memory(caller)?.data(&*caller);
    let text = &data[span(data.len(), pointer, length)?];
    let members = &data[span(data.len(), members, 256)?];
    let found = text.iter().position(|&byte| members[usize::from(byte)] != 0);
    Ok(Out::Integer(found.map_or(-1, |index| index as i64)))
}

fn find_pair(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let mut arguments = Arguments::new(values, 4);
    let (pointer, length) = arguments.slice()?;
    let (first, distance, second) = (address(arguments.integer()?), arguments.integer()?, address(arguments.integer()?));
    let data = memory(caller)?.data(&*caller);
    let text = &data[span(data.len(), pointer, length)?];
    let first = &data[span(data.len(), first, 256)?];
    let second = &data[span(data.len(), second, 256)?];
    let Ok(distance) = usize::try_from(distance) else {
        return Ok(Out::Integer(-1));
    };
    if distance >= text.len() {
        return Ok(Out::Integer(-1));
    }
    let found = (0..text.len() - distance)
        .find(|&index| first[usize::from(text[index])] != 0 && second[usize::from(text[index + distance])] != 0);
    Ok(Out::Integer(found.map_or(-1, |index| index as i64)))
}

// The WASI subset of the C oracle's standalone profile: 64-bit pointers and
// sizes, 16-byte iovecs.

fn iovecs(caller: &mut Caller<'_, Host>, pointer: i64, count: i64) -> Result<Vec<(u64, u64)>> {
    let data = read_bytes(caller, pointer.into(), i128::from(count) * 16)?;
    let word = |bytes: &[u8]| u64::from_le_bytes(bytes.try_into().expect("eight bytes"));
    Ok(data.chunks_exact(16).map(|pair| (word(&pair[..8]), word(&pair[8..]))).collect())
}

fn fd_write(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (fd, pointer, count, written) = (integer(values, 0)?, integer(values, 1)?, integer(values, 2)?, integer(values, 3)?);
    if fd != 1 && fd != 2 {
        return Ok(Out::Integer(8));
    }
    let mut total: i128 = 0;
    for (start, size) in iovecs(caller, pointer, count)? {
        let (data, host) = memory(caller)?.data_and_store_mut(&mut *caller);
        let text = &data[span(data.len(), start.into(), size.into())?];
        if fd == 1 { &mut host.out } else { &mut host.err }.extend_from_slice(text);
        total += i128::from(size);
    }
    write64(caller, written, total)?;
    Ok(Out::Integer(0))
}

fn fd_read(caller: &mut Caller<'_, Host>, values: &[Val]) -> Result<Out> {
    let (fd, pointer, count, read) = (integer(values, 0)?, integer(values, 1)?, integer(values, 2)?, integer(values, 3)?);
    if fd != 0 {
        return Ok(Out::Integer(8));
    }
    let mut total = 0;
    for (start, size) in iovecs(caller, pointer, count)? {
        let (data, host) = memory(caller)?.data_and_store_mut(&mut *caller);
        let position = host.input_position;
        let input = host.read_input()?;
        let rest = &input[position..];
        let taken = rest.len().min(usize::try_from(size).unwrap_or(usize::MAX));
        let range = span(data.len(), start.into(), taken as i128)?;
        data[range].copy_from_slice(&rest[..taken]);
        host.input_position += taken;
        total += taken;
        if (taken as u64) < size {
            break;
        }
    }
    write64(caller, read, total as i128)?;
    Ok(Out::Integer(0))
}

// Clocks, as Python's time.perf_counter_ns and time.time_ns read them.

fn monotonic_ns() -> i64 {
    let mut time = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    // SAFETY: clock_gettime fills the timespec it is given.
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut time) };
    // The fields are narrower than 64 bits on some targets.
    #[allow(clippy::unnecessary_cast)]
    let (seconds, nanoseconds) = (time.tv_sec as i64, time.tv_nsec as i64);
    seconds * 1_000_000_000 + nanoseconds
}

fn wall_ns() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |since| since.as_nanos() as i64)
}

fn os_trim_memory(caller: &mut Caller<'_, Host>, _values: &[Val]) -> Result<Out> {
    let meta_addr: u64 = match caller.get_export("goose.region_meta") {
        Some(Extern::Global(g)) => match g.get(&mut *caller) {
            Val::I64(v) => v as u64,
            Val::I32(v) => u64::from(v as u32),
            _ => return Ok(Out::Integer(0)),
        },
        _ => return Ok(Out::Integer(0)),
    };
    let count: usize = match caller.get_export("goose.region_count") {
        Some(Extern::Global(g)) => match g.get(&mut *caller) {
            Val::I32(v) if v >= 0 => v as usize,
            Val::I64(v) if v >= 0 => usize::try_from(v).unwrap_or(0),
            _ => return Ok(Out::Integer(0)),
        },
        _ => return Ok(Out::Integer(0)),
    };
    let active: usize = match caller.get_export("goose.region_active") {
        Some(Extern::Global(g)) => match g.get(&mut *caller) {
            Val::I32(v) if v >= 0 => (v as usize).min(count),
            Val::I64(v) if v >= 0 => usize::try_from(v).unwrap_or(count).min(count),
            _ => count,
        },
        _ => count,
    };
    let mem = memory(caller)?;
    let data = mem.data_mut(&mut *caller);
    let mem_len = data.len();
    let Ok(meta_base) = usize::try_from(meta_addr) else {
        return Ok(Out::Integer(0));
    };
    let Some(meta_end) = count.checked_mul(32).and_then(|n| meta_base.checked_add(n)) else {
        return Ok(Out::Integer(0));
    };
    if meta_end > mem_len {
        return Ok(Out::Integer(0));
    }
    #[cfg(unix)]
    let page_size = {
        let ps = unsafe { libc::sysconf(libc::_SC_PAGESIZE) };
        if ps > 0 { ps as usize } else { 4096 }
    };
    #[cfg(not(unix))]
    let page_size: usize = 4096;
    let host_base = data.as_mut_ptr() as usize;
    let read_u64 = |buf: &[u8], at: usize| -> usize {
        let mut bytes = [0u8; 8];
        bytes.copy_from_slice(&buf[at..at + 8]);
        usize::try_from(u64::from_le_bytes(bytes)).unwrap_or(usize::MAX)
    };
    for i in 0..count {
        let off = meta_base + i * 32;
        let cursor = read_u64(data, off);
        let limit = read_u64(data, off + 8);
        let base = read_u64(data, off + 16);
        let high_water = read_u64(data, off + 24);
        if base == 0 || limit < base || high_water <= base {
            continue;
        }
        let live_top = if i < active { cursor.max(base).min(limit) } else { base };
        let host_lo = (host_base.saturating_add(live_top).saturating_add(page_size - 1)) & !(page_size - 1);
        let hi_bound = host_base.saturating_add(limit.min(mem_len)) & !(page_size - 1);
        let hi_hw = (host_base.saturating_add(high_water.min(mem_len)).saturating_add(page_size - 1)) & !(page_size - 1);
        let host_hi = hi_hw.min(hi_bound);
        if host_hi > host_lo {
            let lo = host_lo - host_base;
            let len = host_hi - host_lo;
            #[cfg(unix)]
            let rc = unsafe { libc::madvise(host_lo as *mut libc::c_void, len, libc::MADV_DONTNEED) };
            #[cfg(not(unix))]
            let rc: i32 = -1;
            if rc == 0 {
                data[off + 24..off + 32].copy_from_slice(&(lo as u64).to_le_bytes());
                if i >= active {
                    data[off..off + 8].copy_from_slice(&(base as u64).to_le_bytes());
                }
            }
        }
    }
    Ok(Out::Integer(1))
}
