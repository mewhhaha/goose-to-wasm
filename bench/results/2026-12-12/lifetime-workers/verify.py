"""Check the compiler itself, a late lifetime error and a contained validator failure."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from prepare import W, compile_guest
from measure import AOT, NODE, JS, FLAGS


def run(cmd, root, jobs, expected_workers=None, failures=0, invalid=False):
    output = root / "out.wasm"
    stats = root / "stats.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    args = [*cmd, "selfhost/main.goose", *FLAGS, "--jobs", str(jobs), "--wasm-stats", stats, "-o", output]
    proc = subprocess.run(args, cwd=root, capture_output=True, timeout=180, stdin=subprocess.DEVNULL)
    if invalid:
        if proc.returncode != 1 or output.exists() or b"array shrink invalidates" not in proc.stderr:
            raise RuntimeError(args, proc.stderr)
    elif proc.returncode or not output.is_file():
        raise RuntimeError(args, proc.stderr)
    if expected_workers is not None:
        data = json.loads(stats.read_text())
        if (not data["worker_used"] or data["life_workers"] != expected_workers
                or data["life_fallbacks"] != failures or bool(data["life_frames"]) != bool(expected_workers + failures)):
            raise ValueError(args, "Unexpected worker path")
    return dict(exit=proc.returncode, stderr=sha256(proc.stderr).hexdigest(),
                wasm=sha256(output.read_bytes()).hexdigest() if output.exists() else None)


def check(native, root):
    hosts = {"aot": ([AOT, "--memory-limit-mib", "262144"], ""),
             "v8": ([NODE, JS], "v")}
    shutil.copytree(W / "lean", root, dirs_exist_ok=True)
    report = {}
    reference = run([native], root, 1)
    if reference["wasm"] != sha256((W / "lean.wasm").read_bytes()).hexdigest():
        raise ValueError("Unexpected compiler digest")
    for engine, (host, prefix) in hosts.items():
        for threads, workers in [(2, 0), (3, 1), (8, 3)]:
            cmd = [*host, "--threads", str(threads), W / (prefix + "lean.wasm"), "--"]
            result = run(cmd, root, 8, workers)
            if result != reference:
                raise ValueError(engine, threads, result, reference)
            report[f"{engine}_self_{threads}"] = result
            print(engine, threads, "self-build OK", flush=True)

    # Invalidate a live view after a real call into the complete compiler.
    main = root / "selfhost/main.goose"
    saved = main.read_text()
    main.write_text(saved.replace("exit(driver_main());", """let status = driver_main();
    var items: i64[>..] = [status];
    let view = &items[0];
    items.clear();
    print(view);"""))
    expected = run([native], root, 1, invalid=True)
    for engine, (host, prefix) in hosts.items():
        cmd = [*host, "--threads", "8", W / (prefix + "lean.wasm"), "--"]
        result = run(cmd, root, 8, invalid=True)
        if result != expected:
            raise ValueError(engine, result, expected)
        report[engine + "_invalid"] = result
        print(engine, "diagnostic OK", flush=True)
    main.write_text(saved)

    # A worker trap must leave its frames for the normal root traversal.
    checker = root / "selfhost/checker_lifetimes.goose"
    saved = checker.read_text()
    entry = "life_par_val_worker(ctx, b);"
    if saved.count(entry) != 1:
        raise ValueError("Ambiguous worker entry point")
    for engine, (host, prefix) in hosts.items():
        checker.write_text(saved.replace(entry, "if h.bucket == 0 { assert(false); } " + entry))
        guest = root / "trap.wasm"
        compile_guest(native, root, guest, bool(prefix))
        checker.write_text(saved)
        cmd = [*host, "--threads", "8", guest, "--"]
        result = run(cmd, root, 8, 2, failures=1)
        if result != reference:
            raise ValueError(engine, result, reference)
        report[engine + "_trap"] = result
        print(engine, "contained failure OK", flush=True)
    return report


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    with TemporaryDirectory(dir=W) as tmp:
        checks = check(Path(sys.argv[1]).resolve(strict=True), Path(tmp))
    (W / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
