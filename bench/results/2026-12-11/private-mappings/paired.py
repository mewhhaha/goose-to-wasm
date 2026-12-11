"""Closer cold pairs to control for changing load within the longer seven-way rounds."""
import hashlib
import json
import os

from measure import RUNNERS, trial
from guest import WORK

if __name__ == "__main__":
    report = {"hosts": {k: hashlib.sha256(path.read_bytes()).hexdigest() for k, path in RUNNERS.items()},
              "rounds": []}
    reference = (WORK / "base.wasm").read_bytes()
    for i in range(8):
        order = ["stock", "lean8"]
        if i % 2:
            order.reverse()
        row = dict(load=os.getloadavg()[0])
        for case in order:
            row[case] = trial(case, reference)
        report["rounds"].append(row)
        (WORK / "paired.json").write_text(json.dumps(report, indent=2) + "\n")
