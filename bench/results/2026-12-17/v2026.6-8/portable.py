"""Measure the optional parallel Wasm64 compiler on the frozen input."""

import json
import os
import subprocess as sp
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "v2026.6-6"))
import measure_release as suite

native, runner, node = (Path(s).resolve() for s in sys.argv[1:])
builder = suite.ROOT / "selfhost/wasm-jobs/build.py"
host = suite.ROOT / "scripts/run_wasm.mjs"
os.environ["GOOSEW_DAEMON"] = "0"
with tempfile.TemporaryDirectory() as name:
    work = Path(name)
    bundle = sp.check_output(
        ["git", "archive", suite.SOURCE, "selfhost/*.goose", "native", "stdlib"]
    )
    sp.run(["tar", "xf", "-"], input=bundle, cwd=work, check=True)
    wt = work / "wt.wasm"
    v8 = work / "v8.wasm"
    for module, opts in [(wt, []), (v8, ["--v8"])]:
        sp.run(
            [
                sys.executable,
                builder,
                "--compiler",
                native,
                "--pipeline",
                "--bundled-host",
                "--worker-arrays",
                "--slim",
                *opts,
                "-o",
                module,
            ],
            check=True,
        )
    files = {
        "native": native,
        "wtime": runner,
        "node": node,
        "host": host,
        "wt": wt,
        "v8": v8,
    }
    data = {
        "source": suite.SOURCE,
        "tools": {k: suite.digest(v) for k, v in files.items()},
        "node": sp.check_output([node, "-v"], text=True).strip(),
        "module_bytes": wt.stat().st_size,
        "trials": [],
    }
    timing = work / "timing.json"
    shared = [
        runner,
        "--memory-limit-mib",
        "262144",
        "--timing-json",
        timing,
        "--threads",
        "8",
    ]
    commands = {
        "native 1": [native],
        "native 4": [native],
        "native auto": [native],
        "FastCompile": [*shared, "--fast", wt, "--"],
        "wtime-aot": [*shared, wt, "--"],
        "cached": [*shared, "--cache", work / "cache", wt, "--"],
        "Node": [node, host, "--threads", "8", v8, "--"],
    }
    os.chdir(work)
    out = work / "out.wasm"
    expected = "5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f"
    for i in range(7):
        order = list(commands)
        for key in order[i:] + order[:i]:
            out.unlink(missing_ok=True)
            timing.unlink(missing_ok=True)
            jobs = key.split()[-1] if key.startswith("native") else "auto"
            row = suite.build(
                [*commands[key], *suite.FLAGS, "--jobs", jobs, "-o", out.name]
            )
            sha = suite.digest(out)
            if sha != expected:
                raise ValueError((key, sha))
            if timing.exists():
                row.update(engine=json.loads(timing.read_text()))
            data["trials"].append(dict(round=i, mode=key, sha256=sha, **row))
            print(i, key, row["ms"], flush=True)
            (here / "portable.json").write_text(json.dumps(data, indent=1) + "\n")
