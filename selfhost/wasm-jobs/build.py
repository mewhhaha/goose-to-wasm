"""Build the optional parallel Direct Wasm compiler in an isolated source tree."""
import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def v8_layout(path):
    """Redistribute fixed regions within V8's 16 GiB ceiling without profiling."""
    dump = subprocess.check_output(["wasm-objdump", "-x", path])
    values = {int(i): int(v) for i, v in re.findall(rb"global\[(\d+)\].*init i\d+=(\d+)", dump)}
    start, globals_count, count = values[1], values[3], values[8]
    limit = 1 << 34
    step = ((limit - start) // count) & -8
    fmt = f"<{count + 1}Q"
    old = struct.pack(fmt, *(start + i * step for i in range(count)), limit)
    data = path.read_bytes()
    if data.count(old) != 1:
        raise ValueError("Expected one equal-share region table")
    # Same static rule for all V8 compilers in the comparison.
    weights = []
    for i in range(count):
        depth = i - globals_count
        weights.append(40 if 0 <= depth < 16 else 8 if 16 <= depth < 384 else 1)
    unit = ((limit - start) // sum(weights)) & -8
    offsets = []
    for weight in weights:
        offsets.append(start)
        start += unit * weight
    path.write_bytes(data.replace(old, struct.pack(fmt, *offsets, limit)))


def stage_sources(root, source=ROOT, pipeline=False, slim=False, v8=False):
    stage = root / "selfhost"
    stage.mkdir()
    for path in (source / "selfhost").glob("*.goose"):
        shutil.copyfile(path, stage / path.name)
    for directory in ("native", "stdlib"):
        shutil.copytree(source / directory, root / directory)
    if slim:
        for stub in ("codegen_c.goose", "guide.goose", "watch.goose", "watch_session.goose"):
            shutil.copyfile(HERE / "slim" / stub, stage / stub)
        for unused in ("codegen_c_split.goose", "codegen_c_storage.goose",
                       "codegen_c_images.goose", "codegen_c_threads.goose"):
            (stage / unused).unlink(missing_ok=True)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "driver.patch"],
                   cwd=root, check=True)
    with (stage / "driver.goose").open("a") as driver:
        driver.write("\n" + (HERE / "emission.goose").read_text())
    if pipeline:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "pipeline.patch"],
                       cwd=root, check=True)
        with (stage / "codegen.goose").open("a") as codegen:
            codegen.write((HERE / "finalize.goose").read_text())
        if v8:
            # Node/V8 worker_threads create a separate V8 isolate per streaming worker,
            # so keep --jobs auto on Emit-0 only (explicit --jobs >= 3 still fans out).
            drv = stage / "driver.goose"
            src = drv.read_text()
            old = "let eff_jobs = if o.jobs == 0 && p.nodes.len >= 32768 { min(hw, 6) } else { o.jobs };"
            if old not in src:
                raise ValueError("Expected pipeline auto-jobs hook in driver.goose")
            drv.write_text(src.replace(old, "let eff_jobs = o.jobs;", 1))
    if slim:
        _slim_driver(stage / "driver.goose")


def _slim_driver(path):
    """Strip watch/daemon session and native overlap hooks in slim Wasm builds."""
    src = path.read_text()
    # 1. Reject --watch/--daemon cleanly and avoid mutating constant watch_active.
    src = src.replace("        watch_active = true;\n        return driver_run_session(arguments, o, true, arguments[o.daemon_serve_arg]);",
                      '        driver_error("slim Wasm-only build does not include --daemon"); return 2;')
    src = src.replace("    watch_active = o.watch;\n    return driver_run_session(arguments, o);",
                      '    if o.watch { driver_error("slim Wasm-only build does not include --watch"); return 2; }\n    return driver_run_session(arguments, o);')
    # 2. Collapse driver_run_session's resident watch/daemon loop so ws_*/watch_*/daemon* become unreachable.
    start_marker = "    var ws_chk = Checker {};"
    end_marker = "        if !ran_fast {\n            if !force_full || session_mode {"
    i = src.index(start_marker)
    j = src.index(end_marker)
    replacement = (
        "    var cg_store = CgWsModuleStore {};\n"
        "    var daemon_last_out_bytes: i64 = 0;\n"
        "    for _slim_once in 0..1 {\n"
        "        let arguments = arguments_in;\n"
        "        let o = o_in;\n"
        "        let session_mode = false;\n"
        "        let seed_ws = false;\n"
        "        var code: i64 = 0;\n"
        "        if true {\n"
        "            if false {"
    )
    src = src[:i] + replacement + src[j + len(end_marker):]
    src = src.replace("            force_full = false;\n            let seed_ws = can_ws;", "")
    src = src.replace("                ws_program_clear(p);\n                check_reset(ws_chk);\n                ws_reset(ws, cg_store);", "")
    src = src.replace("                if seed_ws {\n                    if check_program_types_into(p, ws_chk,",
                      "                if false {\n                    if false {")
    # Remove the unreachable seed_ws body lines referencing ws_chk / ws.
    s_i = src.index("                if false {\n                    if false {")
    s_j = src.index("                } else if native_overlap_allowed(", s_i)
    src = src[:s_i] + "                if false {\n" + src[s_j:]
    src = src.replace("if seed_ws {\n                        var empty_i64: i64[0] = [];\n                        ws_seed_baseline(p, ws_chk, ws, empty_i64[..], empty_i64[..], ws_scope_parents.len, ws_pool_references.len, true);\n                    }", "")
    src = src.replace("if seed_ws { ws_seed_baseline(p, ws_chk, ws, pre_sym_flags[..], pre_node_flags[..], ws_scope_parents.len, ws_pool_references.len, false); }", "")
    src = src.replace("let use_cloned_opt = seed_ws && p.optimization > 0 && p.coro.decls.len == 0 && !p.saw_inline_checkfree && !p.has_checked_checkfree;",
                      "let use_cloned_opt = false;")
    # 3. Terminate driver_run_session immediately after the single-shot pass.
    tail_marker = "            if session_mode {\n                // Compact superseded module versions"
    t_i = src.index(tail_marker)
    t_j = src.index("struct NativeOverlapCtx {", t_i)
    src = src[:t_i] + "        }\n        return code;\n    }\n    return 0;\n}\n\n" + src[t_j:]
    # 4. Drop native-only gp_overlap_worker from Wasm codegen.
    src = src.replace("fn gp_overlap_start(ctx: const NativeOverlapCtx&, out: NativeOverlapOut&) -> bool {\n"
                      "    if out.wasm_len == -999999 { gp_overlap_worker(ctx, out); }\n"
                      "    return false;\n"
                      "}",
                      "fn gp_overlap_start(ctx: const NativeOverlapCtx&, out: NativeOverlapOut&) -> bool { return false; }")
    path.write_text(src)


def build(native, output, v8, source=ROOT, pipeline=False, outline=False, bundled_host=False, worker_arrays=False, slim=False):
    output = output.resolve()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        stage_sources(root, source, pipeline, slim=slim, v8=v8)
        guest = root / "compiler.wasm"
        subprocess.run([native.resolve(strict=True), "selfhost/main.goose", "--stdlib", "stdlib",
                        "--wasm-memory64", "--wasm-max-pages", "262144" if v8 else "4194304",
                        *(["--wasm-fixed-regions"] if v8 else []),
                        "-O2", *(["--wasm-outline"] if outline else []),
                        *(["--wasm-bundled-host"] if bundled_host else []),
                        *(["--wasm-worker-arrays"] if worker_arrays else []), "-o", guest],
                       cwd=root, env=dict(os.environ, GOOSEW_DAEMON="0"), check=True)
        if v8:
            v8_layout(guest)
        guest.replace(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler", type=Path, default=ROOT / "build/bin/goosew")
    cli.add_argument("--v8", action="store_true", help="use the experimental 16 GiB V8 layout")
    cli.add_argument("--pipeline", action="store_true", help="enable a body finalizer for explicit --jobs >= 3")
    cli.add_argument("--bundled-host", action="store_true", help="use the bundled host contract for the compiler")
    cli.add_argument("--worker-arrays", action="store_true", help="copy flat arrays directly into each worker's regions")
    cli.add_argument("--outline", action="store_true", help="share region setup, byte append and memory growth code in the compiler")
    cli.add_argument("--slim", action="store_true", help="omit the C backend and embedded guide docs for a smaller Wasm-only image")
    cli.add_argument("-o", type=Path, required=True)
    args = cli.parse_args()
    build(args.compiler, args.o, args.v8, pipeline=args.pipeline, outline=args.outline,
          bundled_host=args.bundled_host, worker_arrays=args.worker_arrays, slim=args.slim)
