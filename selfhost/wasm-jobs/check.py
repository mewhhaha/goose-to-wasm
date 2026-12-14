"""Compare the worker path and fallbacks with the native compiler on both hosts."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build import ROOT, stage_sources

WIDE = ["--wasm-memory64", "--wasm-max-pages", "4194304"]
CASES = {
    "lifetime": ("fn bad() -> i64& { var n: i64 = 23; return n; }\nfn main() { print(bad()); }\n",
                 "returned reference points into"),
    "type": ("fn main() { print(unknown_name); }\n", "unknown name"),
    "parse": ("fn main( {\n", "error:"),
    "embed": ('let data = embed_file("message.txt");\nfn main() { print(data); }\n', ""),
    "workers": ((ROOT / "docs/WASM_EXAMPLES.md").read_text().split("```goose\n")[1].split("```")[0], ""),
    "proof": ("""fn choose(left: bool) -> i64[>..] {
    var a: i64[>..] = [1,2];
    var b: i64[>..] = [3,4];
    let view: const i64[>..]& = b;
    if left { return a; }
    return copy(view);
}
fn main() { print(choose(true)[0], choose(false)[1]); }
""", ""),
    "coro": ("""coro fn once(x: i64) yield i64 { yield x; }
fn main() { var c = once { 4 }; let v, more = resume(c); print(v, more); }
""", ""),
    "slot_borrow": ("""struct Holder { s: const u8[:] }
fn main() {
    var gs: u8[>..<] = [];
    gs.push(65);
    var h = Holder { s: gs[..] };
    print(h.s);
}
""", "a reference into grow-shrink storage cannot be stored in an aggregate slot"),
    "linear_slot": ("""import slot_pool;

struct Item { val: i64 }
struct Holder { slot: linear Item? }

fn main() {
    var pool: slot_pool<Item> = slot_pool<Item> {};
    var h = Holder { slot: pool.take(Item { val: 42 }) };
    let first: linear Item? = take(h.slot);
    if first { print(first.val); pool.release(first); }
    let again: linear Item? = take(h.slot);
    if again { pool.release(again); }
}
""", ""),
    "sorting": ((ROOT / "examples/sorting.goose").read_text(), ""),
}


def compile_case(cwd, cmd, source, flags, error, jobs, worker):
    out = cwd / "trial.wasm"
    stats = cwd / "trial.json"
    out.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    args = [*cmd, source, "--stdlib", "stdlib", *flags, "--jobs", jobs, "--wasm-stats", stats, "-o", out]
    p = subprocess.run(args, cwd=cwd, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    if error:
        if p.returncode != 1 or out.exists() or error.encode() not in p.stderr:
            raise RuntimeError(source, p.returncode, p.stderr)
    elif p.returncode or not out.exists():
        raise RuntimeError(source, p.returncode, p.stderr)
    elif json.loads(stats.read_text()).get("worker_used") != worker:
        raise RuntimeError(source, "Wrong execution path", stats.read_text()[:420])
    return dict(exit=p.returncode, stderr=sha256(p.stderr).hexdigest(),
                wasm=sha256(out.read_bytes()).hexdigest() if out.exists() else None)


def check(native, aot_guest, v8_guest, tmp, pipeline=False, outline=False,
          runner=None, cache=True, bundled_host=False, worker_arrays=False):
    stage_sources(tmp, pipeline=pipeline)
    (tmp / "message.txt").write_text("worker input\n")
    aot = [runner or ROOT / "host/wtime-aot/target/release/goose-wtime-aot",
           "--memory-limit-mib", "262144"]
    if cache:
        aot.extend(["--cache", tmp / "test.cache"])
    hosts = {"aot": (aot, aot_guest),
             "v8": (["node", ROOT / "scripts/run_wasm.mjs"], v8_guest)}
    report = {}
    for name, (source, error) in CASES.items():
        path = name + ".goose"
        (tmp / path).write_text(source)
        flags = ["-O0"] if name == "sorting" else ["-O2"]
        if name != "proof" and name != "sorting":
            flags.extend(WIDE)
        if worker_arrays:
            flags.append("--wasm-worker-arrays")
        result = compile_case(tmp, [native], path, flags, error, "1", None)
        report[name] = result
        expected = None if name == "coro" else name != "proof"
        cases = [("8", "3" if pipeline else "2", expected)]
        if name == "workers":
            cases += [("1", "8", None), ("8", "1", None), ("8", "auto", None)]
        for engine, (host, guest) in hosts.items():
            for threads, jobs, used in cases:
                cmd = [*host, "--threads", threads, guest, "--"]
                observed = compile_case(tmp, cmd, path, flags, error, jobs, used)
                if observed != result:
                    raise ValueError(engine, name, result, observed)
        print(name, "ok", flush=True)

    if pipeline:
        # These sources cross the large-input threshold before type checking.
        # All three decisions use the same parent-side diagnostics and output
        # as a serial compiler, including the empty extern name rewrite.
        padding = "".join(f"fn unused_{i}(x: i64) -> i64 {{ return x + {i}; }}\n" for i in range(4096))
        delayed = {
            "invalid_symbol": ('extern fn value() -> i64 = "while";', "C symbol is a C keyword", False),
            "empty_symbol": ('extern fn value() -> i64 = "";', "", False),
            "checkfree": ("checkfree fn value() -> i64 { return 7; }", "", False),
            "approved": ("fn value() -> i64 { return 7; }", "", True),
        }
        for name, (decl, error, used) in delayed.items():
            source = name + ".goose"
            (tmp / source).write_text(padding + decl + "\nfn main() { print(value()); }\n")
            ref = compile_case(tmp, [native], source, ["-O2"], error, "1", None)
            for engine, (host, guest) in hosts.items():
                cmd = [*host, "--threads", "8", guest, "--"]
                observed = compile_case(tmp, cmd, source, ["-O2"], error, "auto", used)
                if observed != ref:
                    raise ValueError(engine, name, ref, observed)
            report[name] = ref
            print(name, "ok", flush=True)

        # Exercise several batches and a partial tail in a wasm32 program.
        funcs = [f"fn plus_{i}(x: i64) -> i64 {{ return x + {i}; }}" for i in range(517)]
        calls = [f"    x = plus_{i}(x);" for i in range(517)]
        (tmp / "many.goose").write_text("\n".join(
            funcs + ["fn main() { var x: i64 = 0;"] + calls + ["    print(x); }"]))
        ref = compile_case(tmp, [native], "many.goose", ["-O0"], "", "1", None)
        for engine, (host, guest) in hosts.items():
            for threads, jobs, active in [("2", "3", False), ("8", "2", False), ("8", "3", True)]:
                cmd = [*host, "--threads", threads, guest, "--"]
                observed = compile_case(tmp, cmd, "many.goose", ["-O0"], "", jobs, True)
                count = json.loads((tmp / "trial.json").read_text())["worker_finalized"]
                if observed != ref or (count < 518 if active else count != 0):
                    raise ValueError(engine, threads, jobs, count, observed, ref)
                report[f"{engine}_threads{threads}_jobs{jobs}"] = dict(observed, finalized=count)

    # Rebuild the worker-enabled compiler itself, including its thread_fn.
    # Both engines must reproduce the input AOT guest with the same codegen options.
    build_flags = [*WIDE, "-O2"]
    if outline:
        build_flags.append("--wasm-outline")
    if bundled_host:
        build_flags.append("--wasm-bundled-host")
    if worker_arrays:
        build_flags.append("--wasm-worker-arrays")
    for engine, (host, guest) in hosts.items():
        cmd = [*host, "--threads", "8", guest, "--"]
        result = compile_case(tmp, cmd, "selfhost/main.goose", build_flags, "", "3" if pipeline else "auto", True)
        if result["wasm"] != sha256(aot_guest.read_bytes()).hexdigest():
            raise ValueError(engine, "Self-build mismatch", result)
        if pipeline:
            count = json.loads((tmp / "trial.json").read_text())["worker_finalized"]
            if count < 512:
                raise ValueError(engine, "Self-build did not use the finalizer")
            result["finalized"] = count
        report[engine + "_self"] = result
        print(engine, "self-build ok", flush=True)
    return report


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pipeline", action="store_true", help="check guests built with --pipeline")
    cli.add_argument("--bundled-host", action="store_true", help="use the bundled host contract for the compiler")
    cli.add_argument("--worker-arrays", action="store_true", help="check guests built with --worker-arrays")
    cli.add_argument("--outline", action="store_true", help="check guests built with --outline")
    cli.add_argument("--runner", type=Path, help="path to a different goose-wtime-aot executable")
    cli.add_argument("--no-cache", action="store_true", help="translate the compiler on every invocation")
    cli.add_argument("paths", type=Path, nargs=4, metavar="PATH")
    args = cli.parse_args()
    native, aot, v8, out = [path.resolve() for path in args.paths]
    with TemporaryDirectory(dir=aot.parent) as temp:
        data = check(native, aot, v8, Path(temp), args.pipeline, args.outline,
                     args.runner.resolve() if args.runner else None, not args.no_cache, args.bundled_host, args.worker_arrays)
    out.write_text(json.dumps(data, indent=2) + "\n")
