"""Measure the three goosew paths on the same guest as compiler-pages/reference.py."""
import json
import os
import platform
import shutil
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "direct-wasm64"))
from baseline import FLAGS, MODULES, ROOT, SOURCE, cpu, digest, prepare
from selfbuild import EXPECTED, run as clang_build

compiler, library, output = (Path(s).resolve() for s in sys.argv[1:])
assert digest(compiler) == "97457e1740010e38f3e2c37c19b05dd0d9b68896de344002e572b5c6bb25eb5f"
os.environ.update(GOOSEW_DAEMON="0", GOOSEW_WTIME_AOT_LIB=str(library))
os.environ.pop("WTIME_AOT_BIN", None)
affinity = sorted(os.sched_getaffinity(0))
limit = min(2, len(affinity) / 8)
data = dict(source=SOURCE, flags=FLAGS, cpu=next(line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")),
            host=platform.platform(), affinity=affinity, other_cpus_limit=limit,
            compiler=digest(compiler), library=digest(library), clang=digest(shutil.which("clang")),
            lld=digest(shutil.which("ld.lld")), trials=[], clang_builds=[])


def save():
    output.write_text(json.dumps(data, indent=2) + "\n")


def quiet():
    for _ in range(500):
        start, busy = time.monotonic(), cpu()[1]
        time.sleep(0.35)
        if (cpu()[1] - busy) / (time.monotonic() - start) <= limit:
            return
    raise RuntimeError("No quiet window")


def build(target):
    dest = Path(target)
    dest.unlink(missing_ok=True)
    flags = [*FLAGS[:-3], target, *FLAGS[-2:]]
    before, busy = cpu()
    start = time.monotonic()
    sp.run([compiler, *flags, "-o", dest], stdin=sp.DEVNULL, check=True)
    wall = time.monotonic() - start
    after, total = cpu()
    return dict(target=target, wall=wall, other_cpus=(total - busy - (after - before)) / wall,
                sha256=digest(dest), size=dest.stat().st_size)


with tempfile.TemporaryDirectory() as work:
    prepare(work)
    targets = ["wasm-direct", "aot-x64"]
    hashes = {key: build(key)["sha256"] for key in targets}
    assert hashes["wasm-direct"] == MODULES["v2026.6-6"]
    for i in range(12):
        for _ in range(12):
            quiet()
            rows = [build(k) for k in (targets if i % 2 == 0 else targets[::-1])]
            assert all(t["sha256"] == hashes[t["target"]] for t in rows)
            accepted = all(t["other_cpus"] <= limit for t in rows)
            data["trials"].append(dict(accepted=accepted, builds=rows))
            save()
            if accepted:
                break
        else:
            raise RuntimeError("Could not complete a quiet pair")
    for mode, cmd in [("direct", [sys.executable, ROOT / "scripts/run_wasmtime.py", "wasm-direct"]),
                      ("aot", ["./aot-x64", "--allow-files", "."])]:
        check = Path("check.wasm")
        check.unlink(missing_ok=True)
        sp.run([*cmd, "--", *FLAGS[:-3], "wasm-direct", "--jobs", "1", "-o", check], check=True)
        data[mode + "_rebuilt"] = digest(check)
        assert digest(check) == EXPECTED
    os.chdir(ROOT)
    save()

(ROOT / "build").mkdir(exist_ok=True)
for _ in range(6):
    quiet()
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as temp:
        path = Path(temp)
        report = path / "trial.json"
        clang_build(compiler, path, report, "-O2")
        os.chdir(ROOT)
        os.environ.pop("TMPDIR", None)
        trial = json.loads(report.read_bytes())
        assert trial["source"] == SOURCE and trial["tools"]["clang"] == data["clang"]
        fresh, repeat = trial["trials"]
        assert fresh["mode"] == "runtime" and repeat["mode"] == "repeat"
        trial["accepted"] = fresh["other_cpus"] <= limit
        data["clang_builds"].append(trial)
        save()
    if sum(t["accepted"] for t in data["clang_builds"]) == 3:
        break
else:
    raise RuntimeError("Could not complete three quiet Clang builds")
