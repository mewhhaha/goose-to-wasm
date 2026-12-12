"""Measure one verified cold self-build at a time on Linux."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
W = Path("build/goose-workers").resolve()
AOT = Path("host/wtime-aot/target/release/goose-wtime-aot").resolve()
NODE = Path(shutil.which("node"))
JS = Path("scripts/run_wasm.mjs").resolve()
FLAGS = ["--stdlib", "stdlib", "--wasm-memory64", "--wasm-max-pages", "4194304", "-O2"]
GUESTS = {"aot": ["base", "split"], "v8": ["vbase.tier", "vsplit.tier"]}
MODES = ["stock", "one", "two"]
REFERENCE = "1f45aab3362310512cc628721e4c14bee0eb7e39e53bbdac0902d2302abe3115"


def load():
    cpu = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    busy = (sum(cpu) - cpu[3] - cpu[4]) / os.sysconf("SC_CLK_TCK")
    pressure = int(Path("/proc/pressure/cpu").read_text().splitlines()[0].split("total=")[1])
    return time.monotonic(), busy, pressure / 1e6


def trial(engine, mode, reference):
    output = W / "rebuilt.wasm"
    stats = W / "stats.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    guest = W / (GUESTS[engine][int(mode != "stock")] + ".wasm")
    host = [AOT, "--memory-limit-mib", "262144"] if engine == "aot" else [NODE, JS]
    cmd = [*host, "--threads", "2", guest, "--", "selfhost/main.goose", *FLAGS,
           "--jobs", "2" if mode == "two" else "1", "--wasm-stats", stats, "-o", output]
    start, busy, pressure = load()
    with subprocess.Popen(cmd, cwd=W/"frozen", stdin=subprocess.DEVNULL) as child:
        _, status, usage = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    end, busy_end, pressure_end = load()
    if child.returncode or output.read_bytes() != reference:
        raise RuntimeError(cmd)
    data = json.loads(stats.read_text())
    if (data.get("worker_lifetime_ns", 0) > 0) != (mode == "two"):
        raise ValueError("Unexpected validation path")
    cpu = usage.ru_utime + usage.ru_stime
    row = dict(wall=wall, cpu=cpu, rss_kib=usage.ru_maxrss,
               background_cpus=(busy_end - busy - cpu)/(end-start),
               pressure=(pressure_end - pressure)/(end-start))
    row.update({k[:-3]: v / 1e9 for k, v in data.items() if k.endswith("_ns")})
    print(engine, mode, round(wall, 3), round(row["background_cpus"], 2), flush=True)
    return {k: round(v, 6) for k, v in row.items()}


def main():
    os.environ["GOOSEW_DAEMON"] = "0"
    reference = (W / "base.wasm").read_bytes()
    if sha256(reference).hexdigest() != REFERENCE:
        raise ValueError("Unexpected reference")
    files = [AOT, NODE, JS, Path(sys.argv[1]), *(W / (n+".wasm") for pair in GUESTS.values() for n in pair)]
    report = dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                  node=subprocess.check_output([NODE, "-v"], text=True).strip(),
                  output_bytes=len(reference), rounds=[])
    for i in range(6):
        order = MODES[i//2:] + MODES[:i//2]
        row = {}
        for engine in (["aot", "v8"] if i%2 == 0 else ["v8", "aot"]):
            row[engine] = {m: trial(engine, m, reference) for m in (order if i%2 == 0 else order[::-1])}
        report["rounds"].append(row)
        (W / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
