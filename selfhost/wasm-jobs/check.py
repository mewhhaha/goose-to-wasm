"""Compare the worker path and fallbacks with the native compiler on both hosts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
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


def check(native, aot_guest, v8_guest, tmp):
    stage_sources(tmp)
    (tmp / "message.txt").write_text("worker input\n")
    hosts = {"aot": ([ROOT / "host/wtime-aot/target/release/goose-wtime-aot",
                      "--memory-limit-mib", "262144", "--cache", tmp / "test.cache"], aot_guest),
             "v8": (["node", ROOT / "scripts/run_wasm.mjs"], v8_guest)}
    report = {}
    for name, (source, error) in CASES.items():
        path = name + ".goose"
        (tmp / path).write_text(source)
        flags = ["-O0"] if name == "sorting" else ["-O2"]
        if name != "proof" and name != "sorting":
            flags.extend(WIDE)
        result = compile_case(tmp, [native], path, flags, error, "1", None)
        report[name] = result
        expected = None if name == "coro" else name != "proof"
        cases = [("8", "2", expected)]
        if name == "workers":
            cases += [("1", "8", None), ("8", "1", None), ("8", "auto", None)]
        for engine, (host, guest) in hosts.items():
            for threads, jobs, used in cases:
                cmd = [*host, "--threads", threads, guest, "--"]
                observed = compile_case(tmp, cmd, path, flags, error, jobs, used)
                if observed != result:
                    raise ValueError(engine, name, result, observed)
        print(name, "ok", flush=True)

    # Rebuild the worker-enabled compiler itself, including its thread_fn.
    # Both engines emit the ordinary sparse wtime-aot guest.
    for engine, (host, guest) in hosts.items():
        cmd = [*host, "--threads", "8", guest, "--"]
        result = compile_case(tmp, cmd, "selfhost/main.goose", [*WIDE, "-O2"], "", "auto", True)
        if result["wasm"] != sha256(aot_guest.read_bytes()).hexdigest():
            raise ValueError(engine, "Self-build mismatch", result)
        report[engine + "_self"] = result
        print(engine, "self-build ok", flush=True)
    return report


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    native, aot, v8, out = [Path(arg).resolve() for arg in sys.argv[1:]]
    with TemporaryDirectory(dir=aot.parent) as temp:
        data = check(native, aot, v8, Path(temp))
    out.write_text(json.dumps(data, indent=2) + "\n")
