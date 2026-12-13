"""Alternate two native compilers under the same load on the frozen sources."""

import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

before, after, cli, here, output = (Path(arg).resolve() for arg in sys.argv[1:6])

spec = spec_from_file_location("measure", here)
measure = module_from_spec(spec)
spec.loader.exec_module(measure)

root = Path.cwd().parent
directory = root / "bin"
directory.mkdir(exist_ok=True)
os.environ.update(GOOSEW_DAEMON="0", WTIME_AOT_BIN=str(cli), U=str(root))
os.environ["PATH"] = str(directory) + os.pathsep + os.environ["PATH"]
tool = directory / "goosew"
rows = []
outputs = {}
tools = {"before": before, "after": after, "cli": cli}
for i in range(12):
    for mode in (("direct", "aot") if (i // 2) % 2 == 0 else ("aot", "direct")):
        for variant in (("before", "after") if i % 2 == 0 else ("after", "before")):
            shutil.copyfile(tools[variant], tool)
            tool.chmod(0o755)
            start = time.monotonic()
            while True:
                busy = measure.busy()
                time.sleep(0.5)
                if (measure.busy() - busy) / 0.5 <= 3.45 or time.monotonic() - start > 20:
                    break
            subprocess.run([sys.executable, "-B", here, mode, str(i + 1)], check=True)
            data = json.loads((root / f"{mode}-{i+1}.json").read_text())
            assert outputs.setdefault(mode, data["sha256"]) == data["sha256"]
            rows.append(dict(data, variant=variant))
output.write_text(json.dumps({
    "tools": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in tools.items()},
    "runs": rows,
}, indent=2) + "\n")
for mode in ("direct", "aot"):
    timings = [[row["wall"] for row in rows if row["mode"] == mode and row["variant"] == v]
               for v in ("before", "after")]
    print(mode, *[statistics.median(v) for v in timings],
          statistics.median((n / o - 1) * 100 for o, n in zip(*timings)))
