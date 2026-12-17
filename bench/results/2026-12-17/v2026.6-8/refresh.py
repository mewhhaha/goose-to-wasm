"""Use the Snapshot 95 workloads with the next pair of released drivers."""

import os
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "v2026.6-6"))
import measure_release as suite

suite.HERE = here
os.environ["GOOSEW_DAEMON"] = "0"
before, after, upstream, aot, lib = (Path(s).resolve() for s in sys.argv[1:6])
drivers = {"before": before, "after": after}
for task in sys.argv[6:]:
    print(task, flush=True)
    with tempfile.TemporaryDirectory(dir=suite.ROOT / "build") as name:
        work = Path(name)
        if task == "checks":
            suite.checks(drivers, work)
        elif task == "examples":
            suite.examples(Namespace(upstream=upstream, aot=aot), drivers, work)
        elif task == "clang":
            suite.clang(after, work)
        elif task == "frozen":
            suite.frozen(drivers, lib, work)
            (here / "front.json").rename(here / "front-first.json")
            suite.frozen(drivers, lib, work)
        else:
            raise ValueError(task)
