#!/usr/bin/env python3
"""Join private registrations to ordered registrations by structural key."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
import gzip
import json
from pathlib import Path


@dataclass(frozen=True)
class Spec:
    slot: int
    ns: int
    caller: int
    target: int
    original: int
    token: int
    bindings: int
    key: tuple


def parse(path, root):
    rows = defaultdict(list)
    roots = {}
    cuts = {}
    launch = None
    with gzip.open(path, "rt") as source:
        for line in source:
            event, *fields = line.split()
            if event == "LOWER_SPEC":
                side, *fields = fields
                slot, ns, caller, target, original, token, bindings, valid, size = map(int, fields[:9])
                key = tuple(fields[9:])
                assert size == len(key)
                rows[side].append(Spec(slot, ns, caller, target, original, token, bindings,
                                       (original, key) if valid else ()))
            elif event == "LOWER_BODY" and int(fields[1]) == root:
                side, _, start, finish, frames, specs, *_ = fields
                roots[side] = dict(start=int(start), finish=int(finish), frames=int(frames), specs=int(specs))
            elif event == "LOWER_FORK":
                launch = int(fields[1])
            elif event == "LOWER_CUT" and fields[0] == "P":
                function, cut, count = map(int, fields[1:])
                cuts[function] = dict(ns=cut, slots=count)
    return dict(rows=rows, roots=roots, cuts=cuts, launch=launch)


def describe(row, names):
    return dict(slot=row.slot, original=row.original, token=row.token, bindings=row.bindings,
                caller=dict(id=row.caller, name=names.get(row.caller)),
                target=dict(id=row.target, name=names.get(row.target, names.get(row.original))))


def report(path, names, root):
    info = parse(path, root)
    ordered, worker = info["roots"]["P"], info["roots"]["W"]
    delta_p = [r for r in info["rows"]["P"] if r.ns < ordered["start"]]
    delta_w = [r for r in info["rows"]["W"] if worker["start"] <= r.ns <= worker["finish"]]
    planned = [r for r in info["rows"]["P"] if ordered["start"] <= r.ns <= ordered["finish"]]
    assert len(delta_w) == worker["specs"] and len(planned) == ordered["specs"]
    by_key = defaultdict(list)
    for r in delta_p + planned:
        if r.key:
            by_key[r.key].append(r)
    matched, unkeyed, unmatched = [], [], []
    for row in delta_w:
        if not row.key:
            unkeyed.append(describe(row, names))
            continue
        candidates = by_key[row.key]
        if len(candidates) != 1:
            unmatched.append(dict(**describe(row, names), matches=len(candidates)))
            continue
        source = candidates[0]
        if source.ns >= ordered["start"]:
            continue
        matched.append(dict(worker=describe(row, names), producer=describe(source, names),
                            producer_registration_before_demand_ms=(ordered["start"] - source.ns) / 1e6,
                            registration_after_worker_request_ms=(source.ns - row.ns) / 1e6,
                            already_at_launch=source.ns < info["launch"]))
    timings = {fn: dict(name=names.get(fn), ms_before_demand=(ordered["start"] - cut["ns"]) / 1e6,
                        ordered_specs=cut["slots"]) for fn, cut in info["cuts"].items()
               if cut["ns"] < ordered["start"]}
    ordered_keys = [row.key for row in planned if row.key]
    worker_keys = [row.key for row in delta_w if row.key]
    return dict(trace=path.name, launch_ordered_lead_ms=(ordered["start"] - info["launch"]) / 1e6,
                ready_ms=(worker["finish"] - ordered["start"]) / 1e6,
                ordered_frame_count=ordered["frames"], worker_frame_count=worker["frames"],
                ordered_specializations=ordered["specs"], worker_specializations=worker["specs"],
                ordered_keyed=len(ordered_keys), worker_keyed=len(worker_keys),
                keyed_sequences_equal=ordered_keys == worker_keys,
                observed_cuts=timings, prior_matches=matched, worker_unkeyed=unkeyed,
                worker_ambiguous_or_unmatched=unmatched)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("names", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("traces", type=Path, nargs="+")
    p.add_argument("--root", type=int, default=546908)
    args = p.parse_args()
    names = {row["id"]: row["name"] for row in json.loads(args.names.read_bytes())["function_names"]}
    args.out.write_text(json.dumps([report(trace, names, args.root) for trace in args.traces], indent=2) + "\n")


if __name__ == "__main__":
    main()
