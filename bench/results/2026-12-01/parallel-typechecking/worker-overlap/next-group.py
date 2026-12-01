#!/usr/bin/env python3
"""Replay recorded readiness after the two current ordered installations."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

FIRST = 1028193
SECOND = 1037136
BUILD = 1034809

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("join_costs", type=Path, help="ownership.json from the ownership-first comparison")
parser.add_argument("output", type=Path)
args = parser.parse_args()
joins = json.loads(args.join_costs.read_text())["arms"]["install-early-ownership"]
fixed_cost = {fn: round(joins[name]["join_ms"] * 1e6)
              for fn, name in ((FIRST, "initOpen"), (SECOND, "complete"))}


def replay(worker, ordered, handoff_ns, wait):
    children = defaultdict(list)
    required = set()
    for i, row in enumerate(ordered):
        children[row[3]].append(i)
        if row[0] in fixed_cost:
            while i >= 0 and i not in required:
                required.add(i)
                i = ordered[i][3]
    assert sum(row[0] in fixed_cost for row in ordered) == 2

    def visit(i, demand):
        function, start, end, _, published, site = ordered[i]
        if function in fixed_cost:
            return demand + fixed_cost[function], [], []
        completion = None
        if published:
            peer, _, completion, *_ = worker[published - 1]
            assert peer == function and completion <= start
        build = []
        if function == BUILD:
            build = [{"call": site, "body_ms": (end - start) / 1e6,
                      "ready_at_demand_ms": (completion - demand) / 1e6
                      if completion is not None else None}]
        selected = i not in required and completion is not None and handoff_ns is not None
        if selected and not wait and completion + 100_000 <= demand and end - start > handoff_ns:
            return demand + handoff_ns, [function], build
        wall, cursor = demand, start
        adopted = []
        for child in children[i]:
            following, finish = ordered[child][1:3]
            wall, chosen, build_notes = visit(child, wall + following - cursor)
            adopted.extend(chosen)
            build.extend(build_notes)
            cursor = finish
        wall += end - cursor
        if selected and wait:
            finish = max(demand, completion + 100_000) + handoff_ns
            if finish < wall:
                return finish, [function], build
        return wall, adopted, build

    time_saved = 0
    chosen, build = [], []
    for root in children[-1]:
        _, start, end, *_ = ordered[root]
        wall, found, comments = visit(root, start - time_saved)
        time_saved = end - wall
        chosen.extend(found)
        build.extend(comments)
    return time_saved, chosen, build


samples = []


def finish(header, worker, ordered):
    if not worker or not ordered or not all(any(row[0] == fn for row in ordered) for fn in fixed_cost):
        return
    base, _, build = replay(worker, ordered, None, False)
    options = []
    for cost in (1, 5):
        for wait in (False, True):
            total, chosen, _ = replay(worker, ordered, cost * 1_000_000, wait)
            options.append(dict(extra_handoff_ms=cost, wait=wait, function_ids=chosen,
                                extra_saving_ms=(total - base) / 1e6))
    samples.append(dict(window=header, two_install_saving_ms=base / 1e6, build=build,
                        next_options=options))


header, worker, ordered = "", [], []
with gzip.open(args.trace, "rt") as lines:
    for line in lines:
        if line.startswith("RUN "):
            finish(header, worker, ordered)
            header, worker, ordered = line.strip(), [], []
        elif line.startswith("READY_BODY "):
            side, index, function, start, end, parent, published, site, *_ = map(int, line.split()[1:])
            if side in (0, 2):
                out = worker if side == 0 else ordered
                assert len(out) == index and parent < index
                out.append((function, start, end, parent, published, site))
finish(header, worker, ordered)
assert samples, "need a trace covering both current installations"
result = {"assumed_cost_ms": {str(fn): ns / 1e6 for fn, ns in fixed_cost.items()},
          "summary_ms": {f"{opt['extra_handoff_ms']}ms_{'wait' if opt['wait'] else 'ready'}":
                         median(s["next_options"][i]["extra_saving_ms"] for s in samples)
                         for i, opt in enumerate(samples[0]["next_options"])},
          "samples": samples}
args.output.write_text(json.dumps(result, indent=2) + "\n")
