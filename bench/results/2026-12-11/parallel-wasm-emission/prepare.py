"""Build the isolated, version-pinned Linux x64 experiment."""
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REV = "531b1a26a47e98f61d08b20aa75145921a8c2e20"
WORK = Path("build/parallel-emission").resolve()
D = Path("build/emit")
ARGS = ["--stdlib", "stdlib", "--wasm-memory64", "--wasm-max-pages", "4194304", "-O2"]
EXPECTED = {
    "base": "bb54592cd8eab5ae1cc0bdd5833dfc126f1510a1352330b17b64304f9008fb74",
    "parallel": "678733f38677ff075129c815ce89dff1054521639afefc71160717fc4f59e653",
    "slow": "cba8fe545370a5742d340127d266dbbc604c54307fcb5ea8ebb49cbc4e701a66",
}


def u(n):
    return bytes([n]) if n < 128 else bytes([128 + (n & 127)]) + u(n >> 7)


def read(data, i):
    v = shift = 0
    while True:
        b = data[i]
        i += 1
        v |= (b & 127) << shift
        if b < 128:
            return v, i
        shift += 7


def block(b):
    return u(len(b)) + b


def link(data):
    # This experiment needs the compiler's internal reference and SIMD slice ABI.
    # Preserve the public Goose FFI rules. Link only this benchmark's Wasm image.
    sections = {}
    i = 8
    while i < len(data):
        tag = data[i]
        n, i = read(data, i + 1)
        if tag in sections:
            raise ValueError("unexpected duplicate section")
        sections[tag] = data[i:i+n]
        i += n

    code = sections[10]
    count, i = read(code, 0)
    bodies = []
    for _ in range(count):
        n, i = read(code, i)
        bodies.append(code[i:i+n])
        i += n
    # gp_wasm_dispatch takes jobs, ctx, and a v128 with two i64 lanes.
    # Replace the three placeholders by ctx, out.ptr and out.len.
    needle = b"".join(b"\x42" + u(n) for n in range(21001122, 21001125))
    dispatch, = [j for j, body in enumerate(bodies) if needle in body]
    bodies[dispatch] = bodies[dispatch].replace(needle, bytes.fromhex("20 01 20 02 fd 1d 00 20 02 fd 1d 01"))
    sections[10] = u(count) + b"".join(map(block, bodies))
    # wasm_batch immediately follows dispatch in the frozen build.
    worker = read(sections[2], 0)[0] + dispatch + 1
    ng = read(sections[6], 0)[0]
    ne, i = read(sections[7], 0)
    exports = block(b"wasm_batch") + b"\0" + u(worker)
    for j in range(ng):
        exports += block(f"batch_g{j}".encode()) + b"\x03" + u(j)
    sections[7] = u(ne + ng + 1) + sections[7][i:] + exports
    return data[:8] + b"".join(bytes([t]) + block(b) for t, b in sections.items())


def make_guest(cc, name):
    source = "selfhost/main.goose"
    if name != "base":
        source = str(D / "src/main.goose")
        body = Path("selfhost/codegen.goose").read_text()
        a, b = body.index("fn gp_wasm_dispatch("), body.index("fn gp_wasm_range(")
        body = body[:a] + (HERE / "dispatch.goose.in").read_text() + body[b:]
        helper = Path("selfhost/parallel.goose").read_text()
        if name == "parallel":
            body = re.sub(r"while arr.len < new_len \{ arr.push\((.*)\); \}",
                          r"if arr.len < new_len { arr.resize(new_len, \1); }", body)
            helper = helper.replace("while arr.len < new_len { arr.push(0); }",
                                    "if arr.len < new_len { arr.resize(new_len, 0); }")
        (D / "src/codegen.goose").write_text(body)
        (D / "src/parallel.goose").write_text(helper)
        driver = Path("selfhost/driver.goose").read_text()
        call = "generate_wasm(p, output, cg_store);"
        (D / "src/driver.goose").write_text(driver.replace(
            call, "if o.jobs > 1 { p.jobs = min(o.jobs, 8); } " + call))
    module = D / f"{name}.wasm"
    subprocess.run([cc, source, *ARGS, "-o", module], check=True)
    if name != "base":
        module.write_bytes(link(module.read_bytes()))
    digest = sha256(module.read_bytes()).hexdigest()
    if digest != EXPECTED[name]:
        raise ValueError(f"Unexpected {name} module {digest}. Use the pinned sources and compiler.")


def make_host():
    path = D / "host/wtime-aot/src/main.rs"
    s = path.read_text().replace("struct HostState {", """struct HostState {
    batch: Option<(Engine, Module, usize)>,
    replies: Vec<(u64, Vec<u8>)>,""")
    s = s.replace("            memory: None,", "            memory: None, batch: None, replies: vec![],")
    s = s.replace("    host_state.threads = thread_rt.clone();", """    host_state.threads = thread_rt.clone();
    host_state.batch = Some((engine.clone(), module.clone(), memory_limit));""")
    s = s.replace("        // --- goose.* core host ---", """        ("env", "batch_return") => {
            let ptr = arg_u64(args, 0)?;
            let bytes = read_mem(caller, ptr, arg_u64(args, 1)? as usize)?;
            caller.data_mut().replies.push((ptr, bytes));
            Ok(Out::Void)
        }
        ("env", "batch_run") => batch_run(caller, args),""")
    # Keep the experimental imports private to the three pinned modules.
    s = s.replace("    let module = if let Some(cache_path)", """    if bytes != include_bytes!("../../../base.wasm").as_slice()
        && bytes != include_bytes!("../../../parallel.wasm").as_slice()
        && bytes != include_bytes!("../../../slow.wasm").as_slice() {
        return Err("This runner only accepts its pinned benchmark modules".into());
    }
    let module = if let Some(cache_path)""")
    path.write_text(s + "\n" + (HERE / "batch.rs").read_text())


def main():
    cc = Path(sys.argv[1]).resolve()
    WORK.mkdir(parents=True, exist_ok=True)
    archive = WORK / "sources.tar"
    subprocess.run(["git", "archive", "-o", archive, REV, "selfhost/*.goose", "stdlib",
                    "native", "host/threads.rs", "host/file_range.rs", "host/wtime/src/float.rs",
                    "host/wtime-aot"], check=True)
    os.chdir(WORK)
    subprocess.run(["tar", "-xf", archive], check=True)
    archive.unlink()
    D.mkdir(parents=True, exist_ok=True)
    if not (D / "native").exists():
        (D / "native").symlink_to("../../native")
    shutil.copytree("selfhost", D / "src", dirs_exist_ok=True)
    shutil.copytree("host", D / "host", dirs_exist_ok=True)
    os.environ["GOOSEW_DAEMON"] = "0"
    for name in ("base", "slow", "parallel"):
        make_guest(cc, name)
    make_host()
    subprocess.run(["cargo", "+1.99.1", "build", "--release", "--locked", "--manifest-path",
                    D / "host/wtime-aot/Cargo.toml"], check=True)


if __name__ == "__main__":
    main()
