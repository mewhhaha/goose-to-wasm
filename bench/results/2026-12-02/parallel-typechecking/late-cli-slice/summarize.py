#!/usr/bin/env python3
"""Verify output and compare the speculative and ordered CLI checks."""
import argparse
from collections import defaultdict
from difflib import SequenceMatcher
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


check = runpy.run_path(str(Path(__file__).resolve().parent.parent / "shared-first-worker/summarize.py"))


def parse_trace(path):
    results = []
    with gzip.open(path, "rt") as trace:
        for line in trace:
            parts = line.split()
            if not parts:
                continue
            tag, *values = parts
            if tag == "RUN":
                result = {"label": values, "keys": defaultdict(list), "bindings": defaultdict(list), "bodies": {}}
                results.append(result)
            elif tag == "LIVE_CLI_BINDING":
                role, *data = values
                result["bindings"][role].append(list(map(int, data)))
            elif tag == "LIVE_CLI_BODY":
                role, *data = values
                assert role not in result["bodies"], (path, role)
                result["bodies"][role] = list(map(int, data))
            elif tag == "LIVE_CLI_KEY":
                role, slot, kind, token, count, raw_hash = values
                rows = result["keys"][role]
                assert int(slot) == len(rows), (path, role, slot)
                rows.append((int(kind), int(token), int(count), raw_hash))
            elif tag == "LIVE_CLI_UNAVAILABLE":
                result["unavailable"] = values
            elif tag == "LIVE_KEYED_HOLE":
                result["hole"] = list(map(int, values))
            elif tag == "LIVE_CLI_RESULT":
                result["return_symbol"] = int(values[0])
            elif tag == "LIVE_MEMBER_EXIT":
                result["observer_exit"] = list(map(int, values[:2]))
            elif tag == "LIVE_CLI_DEFERRED":
                result["deferred_at"] = int(values[0])
            elif tag == "LIVE_CLI_REAP":
                status, signal, elapsed = map(int, values)
                result["deferred_exit"] = [status, signal]
                result["deferred_wait_ms"] = check["milliseconds"](elapsed)
    return results


def matched(left, right):
    comparison = SequenceMatcher(None, left, right, autojunk=False)
    return sum(row.size for row in comparison.get_matching_blocks())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    output = {}
    ms = check["milliseconds"]
    for path in args.reports:
        rows = check["load_report"](path)
        traces = parse_trace(path.with_suffix(".log.gz"))
        assert len(traces) == len(rows)
        control = {row["round"]: row for row in rows if "-cli-" not in row["arm"]}
        comparisons = defaultdict(list)
        for row, trace in zip(rows, traces, strict=True):
            assert trace["label"] == [str(row[key]) for key in ("arm", "jobs", "kind", "round")]
            p_start, p_end, *growth = trace["bodies"]["P"]
            result = {"wall_ms": ms(row["wall_ns"]), "ordered_ms": ms(p_end - p_start),
                      "ordered_growth": growth, "ordered_bindings": trace["bindings"]["P"]}
            comparisons[row["arm"]].append(result)
            for name in ("unavailable", "hole", "return_symbol", "observer_exit",
                         "deferred_exit", "deferred_wait_ms"):
                if name in trace:
                    result[name] = trace[name]
            if "W" in trace["bodies"]:
                start, end, *growth = trace["bodies"]["W"]
                result.update(worker_ms=ms(end - start), worker_growth=growth,
                              ready_before_demand_ms=ms(p_start - end),
                              worker_bindings=trace["bindings"]["W"])
                assert trace["bindings"]["P"] == trace["bindings"]["W"]
                if trace["keys"]:
                    left, right = trace["keys"]["P"], trace["keys"]["W"]
                    assert len(left) == result["ordered_growth"][0] and len(right) == growth[0]
                    result.update(matched_raw_keys=matched(left, right),
                                  matched_declaration_keys=matched([k[:3] for k in left], [k[:3] for k in right]),
                                  exact_key_order=left == right)
                if "deferred_at" in trace:
                    result["worker_active_after_first_join_ms"] = ms(end - trace["deferred_at"])
            base = control.get(row["round"])
            if base is not None and base is not row:
                result["wall_delta_ms"] = ms(row["wall_ns"] - base["wall_ns"])
                if "pure_check_ns" in row:
                    result["pure_delta_ms"] = ms(row["pure_check_ns"] - base["pure_check_ns"])
        output[path.stem] = {arm: {"runs": data, "medians": {
            key: median(row[key] for row in data if key in row)
            for key in ("ordered_ms", "worker_ms", "ready_before_demand_ms", "wall_delta_ms", "pure_delta_ms")
            if any(key in row for row in data)
        }} for arm, data in comparisons.items()}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
