#!/usr/bin/env python3
"""Find the first divergent checked declaration at each observed body."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path


BODY_IDS = {
    294074: "lambdaExpression",
    244625: "providerBlock",
    286275: "inferScheduledGlobal",
}


def load_frames(path):
    observed = defaultdict(list)
    with gzip.open(path, "rt") as trace:
        for line in trace:
            if not line.startswith("LIVE_MEMBER_FRAME "):
                continue
            _, role, owner, start, slot, node, token, parent = line.split()
            body = int(owner)
            if body not in BODY_IDS:
                continue
            rows = observed[(role, body)]
            assert len(rows) == int(slot), (path, role, owner, start, slot)
            rows.append((int(node), int(token), int(parent)))
    return observed


def original_frontier(path, names):
    frames, spans, tokens = [], defaultdict(list), defaultdict(set)
    with gzip.open(path, "rt") as trace:
        for line in trace:
            stamp, tag, node, token, _, specs = map(int, line.split())
            if tag == 1:
                frames.append((stamp, node, token, specs))
                if node in names:
                    tokens[token].add(names[node])
            elif tag == 2:
                began, entered, opened, prior_specs = frames.pop()
                assert (entered, opened) == (node, token)
                if specs > prior_specs and (node in BODY_IDS or node == 229338):
                    spans[node].append((began, stamp, prior_specs, specs))
    assert not frames and all(len(spans[node]) == 1 for node in (*BODY_IDS, 229338))
    result = {}
    for launch, targets in ((229338, BODY_IDS), (294074, (244625, 286275))):
        _, end, _, specs = spans[launch][0]
        result[launch] = {}
        for target in targets:
            demand, _, prefix, _ = spans[target][0]
            assert demand >= end and prefix >= specs
            result[launch][BODY_IDS[target]] = {
                "lead_ms": round((demand - end) / 1e6, 3),
                "specializations_between": prefix - specs,
            }
    return result, tokens


def compare(trace, aliases):
    frames = load_frames(trace)
    results = {}
    for body, name in BODY_IDS.items():
        ordered = frames["P", body]
        speculative = frames["W", body]
        if not speculative:
            continue
        prefix = 0
        for left, right in zip(ordered, speculative):
            if left[1:] != right[1:]:
                break
            prefix += 1
        results[name] = {
            "ordered_count": len(ordered),
            "worker_count": len(speculative),
            "common_prefix": prefix,
        }
        for role, rows in (("ordered", ordered), ("worker", speculative)):
            if prefix < len(rows):
                node, token, parent = rows[prefix]
                results[name][f"first_{role}_difference"] = {
                    "node": node, "token": token, "parent": parent,
                    "names_at_token": sorted(aliases[token]),
                }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stats", required=True, type=Path)
    parser.add_argument("--ordinary", required=True, nargs="+", type=Path)
    parser.add_argument("samples", nargs="+", type=Path)
    args = parser.parse_args()
    names = {row["id"]: row["name"] for row in json.loads(args.stats.read_text())["function_names"]}
    intervals, aliases = {}, defaultdict(set)
    for trace in args.ordinary:
        intervals[trace.name], tokens = original_frontier(trace, names)
        for token, candidates in tokens.items():
            aliases[token].update(candidates)
    results = {trace.name: compare(trace, aliases) for trace in args.samples}
    print(json.dumps({"ordinary_intervals": intervals, "frames": results}, indent=2))


if __name__ == "__main__":
    main()
