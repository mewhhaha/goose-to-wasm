"""Alternate old and new native compilers on the same frozen inputs."""

import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2026-12-12/stage-speed"))
from measure import trial, digest, busy


def run(folder, before, after, rounds):
    os.environ["GOOSEW_DAEMON"] = "0"
    tools = {"before": before, "after": after}
    reference = folder / "check.wasm"
    expected = "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    if digest(reference) != expected:
        raise ValueError("unexpected reference")
    report = {"sha256": {k: digest(v) for k, v in tools.items()}, "reference": expected,
              "source": "aeb051c4d6aace8fea3663910425b069433c6cba", "runs": []}
    for i in range(rounds):
        for jobs in ((8, 1) if i % 2 else (1, 8)):
            for name in reversed(tools) if i % 2 else tools:
                for _ in range(10):
                    start, base = time.monotonic(), busy()
                    time.sleep(.5)
                    if (busy() - base) / (time.monotonic() - start) <= 3:
                        break
                row = trial([tools[name]], jobs, False, folder, folder / "frozen",
                            reference.read_bytes())
                row.update(mode=name, round=i+1, jobs=jobs)
                report["runs"].append(row)
                print(i+1, jobs, name, round(row["wall"], 3), round(row["other_cpus"], 2), flush=True)
                (folder / "native.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:4]), int(sys.argv[4]))
