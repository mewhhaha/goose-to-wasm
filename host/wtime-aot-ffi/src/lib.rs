//! Tiny C-FFI `cdylib` wrapping `wtime_aot::WtimeAotSession` for in-process,
//! zero-subprocess standalone ELF64 emission from `goosew`.

use std::ffi::c_void;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::slice;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::OnceLock;
use wtime_aot::aarch64::A64CompileOptions;
use wtime_aot::x64::{self, X64CompileError, X64CompileOptions};
use wtime_aot::WtimeAotSession;

static NEXT_OUT_SEQ: AtomicU64 = AtomicU64::new(0);
static FFI_FINGERPRINT: OnceLock<[u8; 32]> = OnceLock::new();

fn ffi_fingerprint() -> [u8; 32] {
    *FFI_FINGERPRINT.get_or_init(|| {
        wtime_aot::sha256::digest(
            concat!(
                "goose-wtime-aot-ffi-v1:",
                env!("CARGO_PKG_VERSION"),
                ":d318013ea4863676addffbe58f77108d2a53c314"
            )
            .as_bytes(),
        )
    })
}

fn write_err(err_buf: *mut u8, err_cap: usize, msg: &str) {
    if err_buf.is_null() || err_cap == 0 {
        return;
    }
    let bytes = msg.as_bytes();
    let n = bytes.len().min(err_cap - 1);
    unsafe {
        std::ptr::copy_nonoverlapping(bytes.as_ptr(), err_buf, n);
        *err_buf.add(n) = 0;
    }
}

fn write_output_atomic(out: &Path, bytes: &[u8]) -> Result<(), String> {
    let parent = match out.parent() {
        Some(p) if !p.as_os_str().is_empty() => p,
        _ => Path::new("."),
    };
    let fname = out
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("output.bin");
    let seq = NEXT_OUT_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".{fname}.{}.{seq}.tmp", std::process::id()));
    let mut opts = fs::OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut opts, 0o600);
    let write_res = opts
        .open(&tmp)
        .and_then(|mut f| f.write_all(bytes))
        .map_err(|e| format!("{}: {e}", tmp.display()));
    let publish_res = write_res.and_then(|()| {
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&tmp, fs::Permissions::from_mode(0o755))
                .map_err(|e| format!("{}: {e}", tmp.display()))?;
        }
        fs::rename(&tmp, out).map_err(|e| format!("{}: {e}", out.display()))
    });
    if let Err(e) = publish_res {
        let _ = fs::remove_file(&tmp);
        return Err(e);
    }
    Ok(())
}

#[unsafe(no_mangle)]
pub extern "C" fn goose_wtime_session_new() -> *mut c_void {
    Box::into_raw(Box::new(WtimeAotSession::new())) as *mut c_void
}

#[unsafe(no_mangle)]
pub extern "C" fn goose_wtime_session_free(session: *mut c_void) {
    if !session.is_null() {
        unsafe {
            drop(Box::from_raw(session as *mut WtimeAotSession));
        }
    }
}

/// Compile in-memory Wasm bytes into a standalone Linux x86-64 or AArch64 ELF64 executable
/// and atomically write it to `out_path` (mode 0755).
///
/// - `arch`: 0 = x86-64, 1 = aarch64
/// - `opt_level`: 0 = fast unoptimized (`opt=false`), 1 = size (`optimize_for_size=true`), 2 = speed (`opt=true`)
/// - `jobs`: 0 = auto, >0 = explicit thread count
/// - Returns 0 on success, 1 on compile/IO failure, 2 on admission rejection.
#[unsafe(no_mangle)]
pub extern "C" fn goose_wtime_emit_elf(
    session: *mut c_void,
    arch: i32,
    opt_level: i32,
    jobs: i32,
    inc_cache_ptr: *const u8,
    inc_cache_len: usize,
    wasm_ptr: *const u8,
    wasm_len: usize,
    out_ptr: *const u8,
    out_len: usize,
    err_buf: *mut u8,
    err_cap: usize,
) -> i32 {
    if session.is_null() || wasm_ptr.is_null() || wasm_len == 0 || out_ptr.is_null() || out_len == 0 {
        write_err(err_buf, err_cap, "invalid arguments to goose_wtime_emit_elf");
        return 1;
    }
    let sess = unsafe { &*(session as *const WtimeAotSession) };
    let wasm = unsafe { slice::from_raw_parts(wasm_ptr, wasm_len) };
    let out_bytes = unsafe { slice::from_raw_parts(out_ptr, out_len) };
    let out_str = match std::str::from_utf8(out_bytes) {
        Ok(s) => s,
        Err(_) => {
            write_err(err_buf, err_cap, "output path is not valid UTF-8");
            return 1;
        }
    };
    let compiled = compile_elf(
        sess,
        arch,
        opt_level,
        jobs,
        inc_cache_ptr,
        inc_cache_len,
        wasm,
    );

    let elf_bytes = match compiled {
        Ok(img) => img,
        Err(X64CompileError::AdmissionRejected(msg)) => {
            write_err(err_buf, err_cap, &msg);
            return 2;
        }
        Err(X64CompileError::Failed(msg)) => {
            write_err(err_buf, err_cap, &msg);
            return 1;
        }
    };

    if let Err(msg) = write_output_atomic(Path::new(out_str), &elf_bytes) {
        write_err(err_buf, err_cap, &msg);
        return 1;
    }
    0
}

fn compile_elf(
    sess: &WtimeAotSession,
    arch: i32,
    opt_level: i32,
    jobs: i32,
    inc_cache_ptr: *const u8,
    inc_cache_len: usize,
    wasm: &[u8],
) -> Result<Vec<u8>, X64CompileError> {
    let inc_root = if !inc_cache_ptr.is_null() && inc_cache_len > 0 {
        let dir_bytes = unsafe { slice::from_raw_parts(inc_cache_ptr, inc_cache_len) };
        match std::str::from_utf8(dir_bytes) {
            Ok(s) if !s.is_empty() => Some(PathBuf::from(s)),
            _ => None,
        }
    } else {
        None
    };

    let jobs_usize = if jobs > 0 { jobs as usize } else { 0 };
    let opt = opt_level > 0;
    let opt_size = opt_level == 1;
    let fp = ffi_fingerprint();

    if arch == 1 {
        let inc_dir = inc_root.map(|root| {
            let sub = root.join("wtime-aot").join("a64-inc");
            let _ = fs::create_dir_all(&sub);
            sub
        });
        let opts = A64CompileOptions {
            target: x64::module::X64Target::StandaloneExec,
            optimize: opt,
            optimize_for_size: opt_size,
            verify: false,
            jobs: jobs_usize,
            inc_cache_dir: inc_dir,
            gen_fingerprint: fp,
            ..Default::default()
        };
        sess.compile_aarch64(wasm, &opts)
    } else {
        let inc_dir = inc_root.map(|root| {
            let sub = root.join("wtime-aot").join("x64-inc");
            let _ = fs::create_dir_all(&sub);
            sub
        });
        let mut opts = x64_options(jobs_usize, opt_level);
        opts.inc_cache_dir = inc_dir;
        opts.cache_key_salt = Some(fp);
        sess.compile_x64(wasm, &opts)
    }
}

fn x64_options(jobs: usize, level: i32) -> X64CompileOptions {
    let isa = x64::resolve_x64_isa("native")
        .map(|(_, isa)| isa)
        .unwrap_or_else(|_| X64CompileOptions::default().isa);
    X64CompileOptions {
        target: x64::module::X64Target::StandaloneExec,
        isa,
        opt: level > 0,
        optimize_for_size: level == 1,
        verify: false,
        jobs,
        ..Default::default()
    }
}

// One speculative build per session. The worker compiles to an in-memory ELF
// image via WtimeAotSession (reusing its cached rayon pool & optional x64/a64
// incremental cache) without touching the output path; the parent publishes or
// drops it only after semantic and lifetime checks succeed.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn goose_wtime_prepare_opt(
    session: *mut c_void,
    arch: i32,
    opt_level: i32,
    jobs: i32,
    inc_cache_ptr: *const u8,
    inc_cache_len: usize,
    wasm: *const u8,
    len: usize,
) -> *mut c_void {
    if session.is_null() || wasm.is_null() || len == 0 {
        return std::ptr::null_mut();
    }
    let sess = unsafe { &*(session as *const WtimeAotSession) };
    let bytes = unsafe { slice::from_raw_parts(wasm, len) };
    match compile_elf(sess, arch, opt_level, jobs, inc_cache_ptr, inc_cache_len, bytes) {
        Ok(img) => Box::into_raw(Box::new(img)).cast(),
        Err(_) => std::ptr::null_mut(),
    }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn goose_wtime_prepare_x64_opt(
    session: *mut c_void,
    opt_level: i32,
    jobs: i32,
    wasm: *const u8,
    len: usize,
) -> *mut c_void {
    unsafe { goose_wtime_prepare_opt(session, 0, opt_level, jobs, std::ptr::null(), 0, wasm, len) }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn goose_wtime_finish_x64(
    image: *mut c_void,
    output: *const u8,
    len: usize,
) -> i32 {
    if image.is_null() {
        return 1;
    }
    let bytes = unsafe { Box::from_raw(image.cast::<Vec<u8>>()) };
    if output.is_null() || len == 0 {
        return 0;
    }
    let Ok(path) = std::str::from_utf8(unsafe { slice::from_raw_parts(output, len) }) else {
        return 1;
    };
    i32::from(write_output_atomic(Path::new(path), &bytes).is_err())
}
