"""Generate an isolated runner for three exact compiler images."""
from guest import HERE, WORK
import shutil
import subprocess

def build():
    host = WORK / 'opt/host'
    shutil.copytree(WORK / "frozen/host", host, ignore=shutil.ignore_patterns("target"))
    manifest = host / "wtime-aot/Cargo.toml"
    manifest.write_text(manifest.read_text().split("wtime-aot-host =")[0] +
                        'wtime-aot-host = {path="../../../trial/tools/wtime-aot/host"}\n')
    path = host / "wtime-aot/src/main.rs"
    s = path.read_text().replace("struct HostState {", """struct HostState {
    batch: Option<(Engine, Module, usize)>,
    replies: Vec<(u64, Vec<u8>)>,
    sizes: Vec<i64>,""")
    s = s.replace("            memory: None,", "            memory: None, batch: None, replies: vec![], sizes: vec![],")
    s = s.replace("    host_state.threads = thread_rt.clone();", """    host_state.threads = thread_rt.clone();
    host_state.batch = Some((engine.clone(), module.clone(), memory_limit));""")
    s = s.replace("        // --- goose.* core host ---", """        ("env", "batch_return" | "val_return") => {
            let ptr = arg_u64(args, 0)?;
            let bytes = read_mem(caller, ptr, arg_u64(args, 1)? as usize)?;
            caller.data_mut().replies.push((ptr, bytes));
            Ok(Out::Void)
        }
        ("env", "val_sizes") => {
            let ptr = arg_u64(args, 0)?;
            let bytes = read_mem(caller, ptr, arg_u64(args, 1)? as usize)?;
            assert_eq!(bytes.len(), 72);
            caller.data_mut().sizes.extend(bytes.chunks_exact(8).map(|w| i64::from_le_bytes(w.try_into().unwrap())));
            Ok(Out::Void)
        }
        ("env", "val_size") => Ok(Out::Int(caller.data().sizes[arg_u64(args,0)? as usize])),
        ("env", "batch_run") => dispatch_wave(caller, args, "wasm_batch"),
        ("env", "val_run") => dispatch_wave(caller, args, "val_batch"),""")
    s = s.replace("    let module = if let Some(cache_path)", """    if ![include_bytes!("../../../../base.wasm").as_slice(),
          include_bytes!("../../../../bodies.wasm").as_slice(),
          include_bytes!("../../../../waves.wasm").as_slice()].contains(&bytes.as_slice())
        || !matches!(&opts.input, Input::Single(_)) || opts.cache.is_some() || opts.inc_cache.is_some() {
        return Err("only pinned cold benchmark modules allowed".into());
    }
    let module = if let Some(cache_path)""")
    path.write_text(s + "\n" + (HERE / "worker.rs").read_text())
    subprocess.run(["cargo", "+1.99.1", "build", "--release", "--offline",
                    "--manifest-path", manifest], check=True)

if __name__ == "__main__":
    build()
