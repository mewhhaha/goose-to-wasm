"""Measure one published release against upstream Goose, all on this machine.

Takes the folder that fetch.py filled and writes goosew.json. The workflow
.github/workflows/benchmarks.yml runs it. bench/README.md has the steps.
"""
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
RESULTS = HERE.parent / "results"
sys.path[:0] = [str(RESULTS / "2026-12-17/direct-wasm64"), str(RESULTS / "2026-12-16/native-c")]
from baseline import FLAGS, ROOT, SOURCE, cpu, digest, prepare
from driver import native
from selfbuild import EXPECTED, run as clang_build

ROUNDS = 12
JOBS = [1, 2, 3, 4]
EXAMPLES = "squares sieve sudoku vm life tour maze sorting".split()
AOT_FLAGS = ["--wasm-stack-reserve", "256M"]

tools = Path(sys.argv[1]).resolve(strict=True)
upstream = Path(sys.argv[2]).resolve(strict=True)
output = Path(sys.argv[3]).resolve()
compiler, wtime_aot = tools / "goosew/bin/goosew", tools / "wtime-aot"
os.environ.update(GOOSEW_DAEMON="0", WTIME_AOT_BIN=str(wtime_aot))
os.environ.pop("GOOSEW_WTIME_AOT_LIB", None)
affinity = sorted(os.sched_getaffinity(0))
limit = min(2, len(affinity) / 8)
data = dict(
    releases=json.loads((tools / "releases.json").read_text()),
    source=SOURCE,
    flags=FLAGS,
    aot_extra_flags=AOT_FLAGS,
    cpu=next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
             if line.startswith("model name")),
    host=platform.platform(),
    affinity=affinity,
    other_cpus_limit=limit,
    compiler=digest(compiler),
    wtime_aot=digest(wtime_aot),
    clang=digest(Path(shutil.which("clang"))),
    lld=digest(Path(shutil.which("ld.lld"))),
    topology=json.loads(sp.check_output(["lscpu", "--json"])),
    trials=[],
    earlier=[],
    at_once={},
    clang_builds=[],
    examples={},
)


def save():
    output.write_text(json.dumps(data, indent=1) + "\n")


def quiet():
    for _ in range(500):
        start, busy = time.monotonic(), cpu()[1]
        time.sleep(0.35)
        if (cpu()[1] - busy) / (time.monotonic() - start) <= limit:
            return
    raise RuntimeError("No quiet window")


def timed(command, dest):
    dest = Path(dest)
    dest.unlink(missing_ok=True)
    before, busy = cpu()
    start = time.monotonic()
    sp.run([*command, "-o", dest], stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL, check=True)
    wall = time.monotonic() - start
    after, total = cpu()
    return dict(wall=wall, other_cpus=(total - busy - (after - before)) / wall,
                sha256=digest(dest), size=dest.stat().st_size)


def self_build(kind):
    """Builds the frozen compiler: `aot`, or Direct Wasm with that many jobs, `auto` for the default."""
    target, extra, jobs = ("aot-x64", AOT_FLAGS, "auto") if kind == "aot" else ("wasm-direct", [], str(kind))
    return dict(kind=kind, **timed([compiler, *FLAGS[:-3], target, *extra, "--jobs", jobs], f"build-{kind}"))


def self_builds():
    kinds = ["auto", "aot", *JOBS]
    hashes = {kind: self_build(kind)["sha256"] for kind in kinds}
    direct = {hashes[k] for k in kinds if k != "aot"}
    assert len(direct) == 1, "The number of jobs changed the module"
    for i in range(ROUNDS):
        order = kinds[i % len(kinds):] + kinds[:i % len(kinds)]
        for _ in range(12):
            quiet()
            rows = [self_build(k) for k in order]
            assert all(r["sha256"] == hashes[r["kind"]] for r in rows)
            accepted = all(r["other_cpus"] <= limit for r in rows)
            data["trials"].append(dict(accepted=accepted, builds=rows))
            save()
            if accepted:
                break
        else:
            raise RuntimeError("Could not complete a quiet round")
    # Both outputs are compilers. Each must build the reference module.
    for mode, command in [("direct", [sys.executable, ROOT / "scripts/run_wasmtime.py", "build-auto"]),
                          ("aot", ["./build-aot", "--allow-files", "."])]:
        check = Path("check.wasm")
        check.unlink(missing_ok=True)
        sp.run([*command, "--", *FLAGS[:-3], "wasm-direct", "--jobs", "1", "-o", check], check=True)
        data[mode + "_rebuilt"] = digest(check)
        assert digest(check) == EXPECTED


def earlier_releases():
    """The same build by earlier releases and by this one, in turns on this machine."""
    compilers = {tag["tag"]: tools / "earlier" / tag["tag"] / "bin/goosew" for tag in data["releases"]["earlier"]}
    compilers[data["releases"]["goosew"]["tag"]] = compiler
    kinds = [(tag, jobs) for tag in compilers for jobs in (1, 4)]
    for i in range(ROUNDS):
        quiet()
        for tag, jobs in kinds[i % len(kinds):] + kinds[:i % len(kinds)]:
            row = timed([compilers[tag], *FLAGS[:-3], "wasm-direct", "--jobs", str(jobs)], "earlier")
            data["earlier"].append(dict(tag=tag, jobs=jobs, **row))
    save()


def builds_at_once():
    """Separate one-job builds that run at the same time: what the machine's cores give without any waiting."""
    for count in JOBS:
        rounds = []
        for _ in range(6):
            quiet()
            start = time.monotonic()
            running = [sp.Popen([compiler, *FLAGS[:-3], "wasm-direct", "--jobs", "1", "-o", f"at-once-{i}"],
                                stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL) for i in range(count)]
            assert not any(p.wait() for p in running)
            rounds.append(round(time.monotonic() - start, 4))
        data["at_once"][count] = rounds
    save()


def clang_builds(work):
    for _ in range(6):
        quiet()
        with tempfile.TemporaryDirectory(dir=work) as temp:
            path = Path(temp)
            clang_build(compiler, path, path / "trial.json", "-O2")
            os.chdir(ROOT)
            os.environ.pop("TMPDIR", None)
            trial = json.loads((path / "trial.json").read_bytes())
        assert trial["source"] == SOURCE and trial["tools"]["clang"] == data["clang"]
        trial["accepted"] = trial["trials"][0]["other_cpus"] <= limit
        data["clang_builds"].append(trial)
        save()
        if sum(t["accepted"] for t in data["clang_builds"]) == 3:
            return
    raise RuntimeError("Could not complete three quiet Clang builds")


def examples(work):
    """Fresh builds of the small examples. Only the C runtime's object is cached for Clang."""
    paths = ["wasm", "aot", "clang", "upstream"]
    for path in paths:
        (work / path).mkdir()
    os.environ["GOOSE_HOME"] = str(work / "home")
    data["examples"] = {name: {path: [] for path in paths} for name in EXAMPLES}
    for i in range(-1, 6):
        for name in (["squares"] if i < 0 else EXAMPLES[i:] + EXAMPLES[:i]):
            source = ROOT / f"examples/{name}.goose"
            expected = (ROOT / f"examples/expected/{name}.out").read_bytes()
            for path in paths[i % 4:] + paths[:i % 4]:
                folder = work / path
                out = folder / "program"
                os.environ["TMPDIR"] = str(folder)
                quiet()
                if path == "clang":
                    cache = folder / "goosew-c-obj"
                    elapsed, status, printed, errors = native(
                        [compiler, source, "-O2", "--target", "c", "--run", "--cc", "clang", "-o", out], out)
                    assert status == 0, errors[-2000:]
                    seconds = elapsed / 1e6
                    for unit in cache.glob("*.o"):
                        names = sp.check_output(["nm", "-a", unit], text=True)
                        if " a runtime.c" not in names:
                            unit.unlink()
                else:
                    command = [upstream, "build", source, "--cc", "clang", "-O2"] if path == "upstream" else [
                        compiler, source, "-O2", "--target", "aot-x64" if path == "aot" else "wasm-direct"]
                    seconds = timed(command, out)["wall"]
                    if path == "upstream":
                        shutil.rmtree(work / "home/build/prog")
                    printed = sp.check_output(["node", ROOT / "scripts/run_wasm.mjs", out] if path == "wasm" else [out])
                assert printed == expected, (name, path)
                if i >= 0:
                    data["examples"][name][path].append(round(seconds * 1000, 3))
                    if path == "wasm":
                        data["examples"][name]["bytes"] = out.stat().st_size
        save()
    os.environ.pop("TMPDIR", None)


with tempfile.TemporaryDirectory() as temp:
    prepare(temp)
    self_builds()
    earlier_releases()
    builds_at_once()
    os.chdir(ROOT)
    save()
(ROOT / "build").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT / "build") as temp:
    examples(Path(temp))
    clang_builds(Path(temp))
