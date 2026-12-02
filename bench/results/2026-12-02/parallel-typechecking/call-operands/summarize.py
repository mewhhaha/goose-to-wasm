#!/usr/bin/env python3
"""Compare receiver and argument experiments with matched ordinary runs."""
import argparse
import json
from pathlib import Path
import runpy


HERE = Path(__file__).parent
PAIRED = runpy.run_path(str(HERE / "../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py"))


def summarize(path):
    observed = {}
    hashes = set()
    for row in json.loads(path.read_bytes())["rows"]:
        hashes.add((row["wasm"], row["diagnostics"]))
        if row["round"] > 0:
            observed.setdefault(row["label"], {})[row["round"]] = row
    assert hashes == {("07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa",
                       "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd")}
    ordinary = observed["ordinary"]
    result = {}
    for name, grid in observed.items():
        if name == "ordinary":
            continue
        comparison = {"ordinary": ordinary}
        if name == "parallel":
            comparison["operands"] = observed["operands"]
        metrics = set.intersection(*(set(row) for row in grid.values()))
        assert grid.keys() == ordinary.keys()
        result[name] = {
            control: {key: PAIRED["paired_stats"]([row[key] - base[index][key] for index, row in grid.items()])
                      for key in ("wall_ms", "check_ms", "lifetime_ms", "cpu_ms") if key in metrics}
            for control, base in comparison.items()
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({path.stem: summarize(path) for path in args.reports}, indent=2))


if __name__ == "__main__":
    main()
