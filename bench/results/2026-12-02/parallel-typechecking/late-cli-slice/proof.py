#!/usr/bin/env python3
"""Verify the sealed first packet with a live or declined continuation."""
import argparse
import itertools
import json
from pathlib import Path
import runpy


summarize = runpy.run_path(str(Path(__file__).with_name("summarize.py")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    args = parser.parse_args()
    matrix = []
    for jobs, kind in itertools.product((1, 4, 8), ("ir", "wasm")):
        path = args.reports / f"late-cli-proof-{jobs}-{kind}.json"
        row, = summarize["check"]["load_report"](path)
        observation, = summarize["parse_trace"](path.with_suffix(".log.gz"))
        assert row["jobs"] == jobs and row["kind"] == kind
        assert observation["deferred_exit"] == [0, 0]
        assert observation["deferred_at"] < observation["bodies"]["W"][1]
        assert observation["return_symbol"] >= 0
        assert observation["bindings"]["W"] == observation["bindings"]["P"]
        assert observation["bodies"]["W"][-2:] == observation["bodies"]["P"][-2:] == [0, 4]
        matrix.append({"output": row, "binding": observation["bindings"]["P"],
                       "deferred_exit": observation["deferred_exit"],
                       "worker_check_ns": observation["bodies"]["W"][1] - observation["bodies"]["W"][0]})
    path = args.reports / "late-cli-reject.json"
    fallback, = summarize["check"]["load_report"](path)
    decline, = summarize["parse_trace"](path.with_suffix(".log.gz"))
    assert decline["unavailable"] == ["type"] and "W" not in decline["bodies"]
    assert decline["deferred_exit"] == [0, 0]
    print(json.dumps({"matrix": matrix, "guard_reject": fallback}, indent=2))


if __name__ == "__main__":
    main()
