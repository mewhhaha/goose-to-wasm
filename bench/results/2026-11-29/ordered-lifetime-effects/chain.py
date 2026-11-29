"""Replay one observed class root's contents and alias state in event order."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path


def replay(events, root):
    # Reads get their contents either from the activation's entry or the
    # immediately preceding contents write. Alias state advances separately.
    points = [(index, event) for index, event in events if event[3] == root]
    contents = aliases = live = None
    writes = []
    entry_reads = downstream_reads = 0
    checks = Counter()
    for index, (kind, _, _, _, before, after) in points:
        checks[kind] += 1
        if kind == "R":
            if contents is None:
                contents = before
            assert contents == before, (index, contents, before)
            live = after
            if writes:
                downstream_reads += 1
            else:
                entry_reads += 1
        elif kind == "A":
            if aliases is None:
                aliases = before
            assert aliases == before, (index, aliases, before)
        elif kind in ("W", "S"):
            if kind == "W":
                assert contents == before, (index, contents, before)
                contents = after
            else:
                assert aliases == before, (index, aliases, before)
                aliases = after
            writes.append([index, kind, before, after])
    return {"entry_reads": entry_reads, "downstream_reads": downstream_reads, "writes": writes,
            "reads": checks["R"], "alias_reads": checks["A"], "transfers": checks["T"],
            "end_contents": contents, "last_observed_live_contents": live, "end_aliases": aliases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    opener = gzip.open if args.trace.suffix == ".gz" else open
    with opener(args.trace, "rt") as stream:
        trace = json.load(stream)
    events = list(enumerate(trace["events"]))
    executions = [event for _, event in events if event[0] == "B"]
    second = executions[1]
    pass_two = [(i, event) for i, event in events if event[1:3] == second[1:3]]
    read = set()
    root = None
    for _, event in pass_two:
        if event[0] == "R":
            read.add(event[3])
        if event[0] == "W" and event[3] in read:
            root = event[3]
            break
    assert root is not None
    rows = []
    for begin in executions[1:]:
        passn, activation = begin[1:3]
        body = [(i, event) for i, event in events if event[1:3] == [passn, activation]]
        rows.append(dict(passn=passn, activation=activation, **replay(body, root)))

    trace.pop("events")
    # Timings are collected separately. These rows exist to compare state.
    for row in trace["rows"]:
        for key in ("wall_ms", "cpu_ms", "lifetime_ms"):
            del row[key]
    trace.update(function_node=second[4], root=root, summary=rows)
    args.output.write_text(json.dumps(trace, indent=2) + "\n")


if __name__ == "__main__":
    main()
