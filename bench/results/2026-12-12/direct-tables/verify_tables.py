"""Check outputs, diagnostic parity and the optional compiler's serial fallbacks."""
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from prepare_tables import WORK
from check import CASES, WIDE, compile_case


def verify(native, tmp):
    shutil.copytree(WORK / "frozen", tmp, dirs_exist_ok=True)
    (tmp / "message.txt").write_text("worker input\n")
    host = [WORK / "runner", "--memory-limit-mib", "262144", "--threads", "8"]
    guest = [*host, WORK / "jobs-tables.wasm", "--"]
    report = {}
    for name, (source, error) in CASES.items():
        path = name + ".goose"
        (tmp / path).write_text(source)
        flags = ["-O0"] if name == "sorting" else ["-O2"]
        if name not in ("proof", "sorting"):
            flags.extend(WIDE)
        ref = compile_case(tmp, [native], path, flags, error, "1", None)
        expected = None if name == "coro" else name != "proof"
        candidate = compile_case(tmp, guest, path, flags, error, "2", expected)
        if candidate != ref:
            raise ValueError(name, candidate, ref)
        report[name] = candidate
        print(name, "OK", flush=True)

    # Invalidate a view after compiling the full program. The speculative
    # emitter may run, but only the parent can decide to publish output.
    path = "selfhost/main.goose"
    main = tmp / path
    main.write_text(main.read_text().replace("exit(driver_main());", """let status = driver_main();
    var items: i64[>..] = [status];
    let view = &items[0];
    items.clear();
    print(view);"""))
    flags = [*WIDE, "-O2"]
    error = "array shrink invalidates"
    ref = compile_case(tmp, [native], path, flags, error, "1", None)
    for name, jobs in [("jobs", "2"), ("lean", "8")]:
        cmd = [*host, WORK / f"{name}-tables.wasm", "--"]
        candidate = compile_case(tmp, cmd, path, flags, error, jobs, None)
        if candidate != ref:
            raise ValueError(name, candidate, ref)
        report[name + "_invalid"] = candidate
        print(name, "diagnostic OK", flush=True)
    return report


if __name__ == "__main__":
    os.environ.update(GOOSEW_DAEMON="0", TABLE_DIRECT="1")
    for key in ["TABLE_STATS", "TABLE_COPY", "TABLE_HUGE"]:
        os.environ.pop(key, None)
    with TemporaryDirectory(dir=WORK) as tmp:
        result = verify(Path(sys.argv[1]).resolve(strict=True), Path(tmp))
        (WORK / "checks.json").write_text(json.dumps(result, indent=2) + "\n")
