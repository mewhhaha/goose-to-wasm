"""One verified rebuild per fresh process. Run after goose-workers/prepare.py."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "goose-workers"))
# Reuse the earlier experiment's controls, source arguments and load counters.
from run import AOT, FLAGS, JS, NODE, REFERENCE, W, load

MODES = ("original", "duplicate", "typed", "serial")
TABLE = {"aot": ["base", "split", "jobs", "jobs"],
         "v8": ["vbase.tier", "vsplit.tier", "vjobs", "vjobs"]}


def measure(native, engine, case, ref, jobs):
    output = W / "rebuilt.wasm"
    stats = W / "stats.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    if engine == "native":
        cmd = [native]
    else:
        host = [AOT, "--memory-limit-mib", "262144"] if engine == "aot" else [NODE, JS]
        module = W / (TABLE[engine][MODES.index(case)] + ".wasm")
        cmd = [*host, "--threads", "8", module, "--"]
    cmd.extend(["selfhost/main.goose", *FLAGS, "--jobs", jobs, "--wasm-stats", stats, "-o", output])
    start, busy, pressure = load()
    with subprocess.Popen(cmd, cwd=W/"frozen", stdin=subprocess.DEVNULL) as child:
        _, status, usage = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    end, busy_end, pressure_end = load()
    if child.returncode or output.read_bytes() != ref:
        raise RuntimeError(cmd)
    data = json.loads(stats.read_text())
    if data.get("worker_used", False) != (case == "typed"):
        raise ValueError("Unexpected emission path")
    if (data.get("worker_lifetime_ns", 0) > 0) != (case == "duplicate"):
        raise ValueError("Unexpected lifetime path")
    cpu = usage.ru_utime + usage.ru_stime
    row = dict(wall=wall, cpu=cpu, rss_kib=usage.ru_maxrss,
               background_cpus=(busy_end - busy - cpu)/(end-start),
               pressure=(pressure_end - pressure)/(end-start))
    row.update({k[:-3]: v / 1e9 for k, v in data.items() if k.endswith("_ns")})
    print(engine, case, jobs, round(wall, 3), round(row["background_cpus"], 2), flush=True)
    return dict(jobs=jobs, **{k: round(v, 6) for k, v in row.items()})


def main(native):
    os.environ["GOOSEW_DAEMON"] = "0"
    ref = (W / "base.wasm").read_bytes()
    if sha256(ref).hexdigest() != REFERENCE:
        raise ValueError("Unexpected reference")
    files = [AOT, NODE, JS, native, *(W / (n+".wasm") for group in TABLE.values() for n in group[:3])]
    report = dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                  node=subprocess.check_output([NODE, "-v"], text=True).strip(),
                  output_bytes=len(ref), rounds=[])
    for i in range(4):
        order = MODES[i:] + MODES[:i]
        jobs = dict(original="1", duplicate="2", typed="auto" if i%2 == 0 else "8", serial="1")
        row = {}
        for engine in (["aot", "v8"] if i%2 == 0 else ["v8", "aot"]):
            row[engine] = {m: measure(native, engine, m, ref, jobs[m]) for m in order}
        row["native"] = {n: measure(native, "native", n, ref, n) for n in
                         (["1", "8"] if i%2 == 0 else ["8", "1"])}
        report["rounds"].append(row)
        (W / "typed-results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
