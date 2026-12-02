#!/usr/bin/env python3
"""Verify the later post-publication continuations at 1, 4 and 8 jobs."""
import argparse
import gzip
import itertools
import json
from pathlib import Path
import runpy


summarize = runpy.run_path(str(Path(__file__).resolve().parent.parent / "late-cli-slice/summarize.py"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    parser.add_argument("--receipt", action="store_true")
    args = parser.parse_args()
    matrix = []
    modes = ("receipt",) if args.receipt else ("complete", "prepare")
    for jobs, kind, mode in itertools.product((1, 4, 8), ("ir", "wasm"), modes):
        path = args.reports / f"late-checkpoint-proof-{jobs}-{kind}-{mode}.json"
        cut = "prepare" if mode == "receipt" else mode
        row, = summarize["check"]["load_report"](path)
        log = path.with_suffix(".log.gz")
        observation, = summarize["parse_trace"](log)
        with gzip.open(log, "rt") as trace:
            cuts, receipts = [], []
            for line in trace:
                if line.startswith("LIVE_CLI_FROM "):
                    cuts.append(line.split()[1])
                if line.startswith("LIVE_CLI_RECEIPT_APPLY "):
                    receipts.append(int(line.split()[1]))
        assert cuts == [cut] and (row["jobs"], row["kind"]) == (jobs, kind)
        assert observation["deferred_exit"] == [0, 0]
        assert observation["return_symbol"] >= 0
        assert observation["bindings"]["W"] == observation["bindings"]["P"]
        assert observation["bodies"]["W"][-2:] == observation["bodies"]["P"][-2:] == [0, 4]
        assert observation["deferred_at"] < observation["bodies"]["W"][1]
        assert receipts == ([0] if args.receipt else [])
        if args.receipt:
            ordered, worker = observation["keys"]["P"], observation["keys"]["W"]
            assert len(ordered) == observation["bodies"]["P"][2]
            assert summarize["matched"](ordered, worker) == len(ordered)
        matrix.append({"cut": cut, "output": row, "binding": observation["bindings"]["P"],
                       "receipt": receipts,
                       "deferred_exit": observation["deferred_exit"],
                       "worker_check_ns": observation["bodies"]["W"][1] - observation["bodies"]["W"][0]})
    print(json.dumps(matrix, indent=2))


if __name__ == "__main__":
    main()
