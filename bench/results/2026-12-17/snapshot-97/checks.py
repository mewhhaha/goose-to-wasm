"""Rotate fresh compiler processes to measure instructions independent of load."""

import json
import sys
import tempfile
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "direct-wasm64"))
from baseline import FLAGS, MODULES, SOURCE, digest, measure, prepare

root = Path(sys.argv[1]).resolve()
keys = sys.argv[3:]
tools = {k: root / k for k in keys}
data = {
    "source": SOURCE,
    "flags": FLAGS,
    "wasm_sha256": MODULES["v2026.6-6"],
    "sha256": {k: digest(v) for k, v in tools.items()},
    "rounds": [],
}
with tempfile.TemporaryDirectory() as work:
    prepare(work)
    for i in range(len(keys)):
        order = keys[i:] + keys[:i]
        data["rounds"].append(
            {k: measure(tools[k], data["wasm_sha256"], FLAGS) for k in order}
        )
        (root / sys.argv[2]).write_text(json.dumps(data, indent=1) + "\n")
for k in keys:
    print(k, median(r[k]["instructions"] for r in data["rounds"]))
