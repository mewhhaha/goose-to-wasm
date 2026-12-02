#!/usr/bin/env python3
"""Attribute redundant specialization declarations to the ordered timeline."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import runpy


summarize = runpy.run_path(str(Path(__file__).with_name("summarize.py")))


def intervals(path):
    with gzip.open(path, "rt") as trace:
        rows = [tuple(map(int, line.split())) for line in trace]
    launch, = (r[0] for r in rows if r[1] == 101 and r[4] == 9603)
    compile_return, = (r[0] for r in rows if r[1:3] == (2, 660668))
    prepare_return, = (r[0] for r in rows if r[1:3] == (2, 1028544))
    demand, = (r[0] for r in rows if r[1:3] == (3, 898613))
    ranges = ((0, launch), (launch, compile_return), (compile_return, prepare_return),
              (prepare_return, demand))
    return {
        stage: Counter(r[3] for r in rows if first <= r[0] < end and r[1] == 3)
        for stage, (first, end) in zip(("before_launch", "through_compile", "through_prepare",
                                      "before_cli"), ranges, strict=True)
    }


def extra_tokens(path):
    row, = summarize["parse_trace"](path)
    ord_keys, worker_keys = row["keys"]["P"], row["keys"]["W"]
    ord_counts, worker_counts = Counter(ord_keys), Counter(worker_keys)
    overlap = ord_counts & worker_counts
    excess = worker_counts - overlap
    tokens = Counter()
    for (_, token, _, _), quantity in excess.items():
        tokens[token] += quantity
    return dict(raw_keys_in_common=overlap.total(), excess_rows=excess.total()), tokens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ordinary", type=Path, nargs="+", required=True)
    parser.add_argument("key_traces", type=Path, nargs="+")
    args = parser.parse_args()
    counts = {trace.name: intervals(trace) for trace in args.ordinary}
    report = {}
    for sample in args.key_traces:
        totals, worker = extra_tokens(sample)
        first_observed = {}
        for trace_name, stages in counts.items():
            remaining = worker.copy()
            matches = {}
            for stage, available in stages.items():
                found = remaining & available
                matches[stage] = found.total()
                remaining -= found
            matches["unmatched_before_demand"] = remaining.total()
            first_observed[trace_name] = matches
        report[sample.name] = {**totals, "declaration_token_overlap": first_observed}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
