"""One primed upstream Goose v2026.6 build with Clang 23, on the same VM as the pairs."""

import json
import os
import platform
import shutil
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "bench/results/2026-12-17/direct-wasm64"))
from baseline import cpu, digest, SOURCE, FLAGS, prepare

goose = Path(sys.argv[1]).resolve(strict=True)
result = Path(sys.argv[2]).resolve()
assert digest(goose) == "cd1e768d7ebc2c3ccac7e636a88f3946912de596240028be25c4637275487ade"
clang = shutil.which("clang")
version = sp.check_output([clang, "--version"], text=True).splitlines()[0]
assert "clang version 23." in version, version
example = sp.check_output(["git", "show", SOURCE + ":examples/squares.goose"])
limit = min(2.0, len(os.sched_getaffinity(0)) / 8)
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    for name in ["src", "goose-home", "tmp"]:
        (root / name).mkdir()
    prepare(root / "src")
    os.environ.update(GOOSE_HOME=str(root / "goose-home"), TMPDIR=str(root / "tmp"))
    Path("examples").mkdir()
    Path("examples/squares.goose").write_bytes(example)

    def build(src, dest):
        return [goose, "build", src, "--cc", "clang", "--stdlib", "stdlib", "-O2", "-o", root / dest]

    sp.run(build("examples/squares.goose", "prime"), check=True)
    end = time.monotonic() + 180
    while True:
        t = time.monotonic()
        b = cpu()[1]
        time.sleep(0.35)
        pre = (cpu()[1] - b) / (time.monotonic() - t)
        if pre <= limit:
            break
        assert t < end, "No quiet preflight for upstream"
    cmd = build(FLAGS[0], "upstream")
    c, b = cpu()
    t = time.monotonic()
    sp.run(cmd, check=True, stdin=sp.DEVNULL)
    elapsed = time.monotonic() - t
    c2, b2 = cpu()
    other = round((b2 - b - (c2 - c)) / elapsed, 2)
    info = dict(
        source=SOURCE,
        command=[str(x) for x in cmd],
        goose_sha256=digest(goose),
        clang=version,
        clang_sha256=digest(Path(clang).resolve()),
        host=platform.platform(),
        cpu=next(
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        affinity=sorted(os.sched_getaffinity(0)),
        preflight=pre,
        other_cpus=other,
        other_cpus_limit=limit,
        wall=elapsed,
        cpu_seconds=c2 - c,
        executable_sha256=digest(root / "upstream"),
        accepted=False,
    )
    result.write_text(json.dumps(info, indent=2) + "\n")
    sp.run([root / "upstream", *FLAGS[:-1], "1", "-o", root / "self.wasm"], check=True)
    info["rebuilt_sha256"] = digest(root / "self.wasm")
    info["accepted"] = (
        other <= limit
        and info["rebuilt_sha256"] == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    )
    result.write_text(json.dumps(info, indent=2) + "\n")
    print(info, flush=True)
    assert info["accepted"]
