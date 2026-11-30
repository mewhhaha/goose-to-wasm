"""Summarize measured value-name lookup costs in the ordinary checker."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--wasm", required=True, type=Path)
    args = parser.parse_args()
    measured, diagnostics = [], []
    with gzip.open(args.trace, "rt") as stream:
        for line in stream:
            if line.startswith("CHECK_NAME "):
                measured.append(tuple(map(int, line.split()[1:])))
            else:
                diagnostics.append(line)
    assert len(diagnostics) == 4 and all("warning:" in line for line in diagnostics)
    cohorts = {
        "all": lambda flags: True,
        "simple_local": lambda flags: flags & 3 == 3,
        "simple_local_in_original_body": lambda flags: flags & 19 == 3,
        "simple_parameter_in_original_body": lambda flags: flags & 23 == 7,
    }
    result = {}
    for label, include in cohorts.items():
        rows = [row for row in measured if include(row[3])]
        durations = [row[4] for row in rows]
        result[label] = dict(lookups=len(rows), owners=len({row[0] for row in rows}),
                             measured_ns=sum(durations), median_ns=median(durations))
    args.output.write_text(json.dumps(dict(
        compiler=sha256(args.compiler.read_bytes()).hexdigest(),
        wasm=sha256(args.wasm.read_bytes()).hexdigest(),
        diagnostics=diagnostics, cohorts=result), indent=2) + "\n")


if __name__ == "__main__":
    main()
