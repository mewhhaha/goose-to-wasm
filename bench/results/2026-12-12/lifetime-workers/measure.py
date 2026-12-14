"""Rotate fresh compiler processes. Compare the output before accepting any timing."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "goose-workers"))
from run import AOT, NODE, JS, FLAGS, REFERENCE, load

W = Path("build/life-jobs").resolve()
REFERENCE_CASE = ("jobs", 2)
SPLIT_CASE = ("lean", 8)


def trial(engine, guest, jobs, ref):
    output, stats = W / "trial.wasm", W / "trial.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    host = [AOT, "--memory-limit-mib", "262144"] if engine == "aot" else [NODE, JS]
    module = W / (("" if engine == "aot" else "v") + guest + ".wasm")
    cmd = [*host, "--threads", "8", module, "--", "selfhost/main.goose", *FLAGS,
           "--jobs", str(jobs), "--wasm-stats", stats, "-o", output]
    start, busy, pressure = load()
    with subprocess.Popen(cmd, cwd=W / "frozen", stdin=subprocess.DEVNULL) as child:
        _, status, usage = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    end, busy_end, pressure_end = load()
    if child.returncode or output.read_bytes() != ref:
        raise RuntimeError(cmd)
    data = json.loads(stats.read_text())
    workers = min(3, jobs - 2)
    if (not data["worker_used"] or data.get("life_workers", 0) != workers
            or data.get("life_fallbacks", 0) or bool(data.get("life_frames")) != bool(workers)):
        raise ValueError("Unexpected scheduling", cmd)
    cpu = usage.ru_utime + usage.ru_stime
    row = dict(wall=wall, cpu=cpu, rss_kib=usage.ru_maxrss,
               background_cpus=(busy_end - busy - cpu) / (end - start),
               pressure=(pressure_end - pressure) / (end - start))
    row.update({k[:-3]: v / 1e9 for k, v in data.items() if k.endswith("_ns")})
    row.update({k: data[k] for k in ("life_workers", "life_frames", "life_fallbacks") if k in data})
    print(engine, guest, jobs, *(round(row[k], 3) for k in ("wall", "cpu", "lifetime", "background_cpus")),
          flush=True)
    return dict(guest=guest, jobs=jobs, **{k: round(v, 6) for k, v in row.items()})


def main(uncapped):
    os.environ["GOOSEW_DAEMON"] = "0"
    ref = (W / "base.wasm").read_bytes()
    if sha256(ref).hexdigest() != REFERENCE:
        raise ValueError("Unexpected reference compiler")
    files = [AOT, JS, NODE, *(W / (ext + name + ".wasm") for name in ("jobs", "lean") for ext in ("", "v"))]
    report = dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                  node=subprocess.check_output([NODE, "-v"], text=True).strip(),
                  output_sha256=REFERENCE, rounds=[])
    name = "uncapped.json" if uncapped else "results.json"
    # The two builds use identical file names. Verify the selected guest variant.
    archived = json.loads((HERE / "uncapped.json").read_text())
    old_guest = archived["sha256"]["lean.wasm"] == report["sha256"]["lean.wasm"]
    if old_guest != uncapped:
        raise ValueError("Check the --uncapped setting used in prepare.py")
    cases = [REFERENCE_CASE, SPLIT_CASE]
    if uncapped:
        cases = [REFERENCE_CASE, ("lean", 2), ("lean", 3), SPLIT_CASE]
    for i in range(4):
        record = {}
        offset = i % len(cases)
        order = cases[offset:] + cases[:offset]
        for engine in (["aot", "v8"] if i % 2 == 0 else ["v8", "aot"]):
            record[engine] = [trial(engine, name, jobs, ref) for name, jobs in order]
        report["rounds"].append(record)
        (W / name).write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--uncapped", action="store_true", help="measure the earlier scheduling comparison")
    main(cli.parse_args().uncapped)
