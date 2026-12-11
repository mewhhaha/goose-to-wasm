"""Repeat the pinned build and runtime suite with upstream Goose v2026.6."""
from datetime import date
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-07/v2026.5-benchmarks"))
import measure_dev_and_runtime as suite


def rename_keys(data):
    # The original harness uses the December 7 reference version in its keys.
    if isinstance(data, dict):
        return {k.replace("upstream_v2026_5", "upstream_v2026_6"): rename_keys(v)
                for k, v in data.items()}
    return data


def main():
    if not __debug__:
        raise RuntimeError("The benchmark requires Python assertions")
    os.environ["GOOSEW_DAEMON"] = "0"
    suite.GW = Path(sys.argv[1]).resolve()
    upstream = Path(sys.argv[2]).resolve()
    suite.UP_GOOSE = upstream / "goose"
    suite.UP_STDLIB = upstream / "stdlib"
    build = suite.ROOT / "build"
    with tempfile.TemporaryDirectory(dir=build) as temp:
        suite.OUT_DIR = Path(temp)
        suite.WORK = suite.OUT_DIR / "examples"
        suite.WTIME_AOT = suite.OUT_DIR / "wtime-aot"
        shutil.copy2(sys.argv[3], suite.WTIME_AOT)
        suite.main()
        data = rename_keys(json.loads((suite.OUT_DIR / "dev_and_runtime.json").read_text()))
    if "v2026.6" not in data["versions"]["upstream_goose"]:
        raise ValueError(data["versions"])
    data["date"] = date.today().isoformat()
    (build / "examples.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
