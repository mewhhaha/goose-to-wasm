#!/usr/bin/env python3
"""Find disjoint duplicated bodies and bound savings from ready producers."""
import argparse
from bisect import bisect_right
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("report", type=Path)
args = parser.parse_args()


def select(rows, value):
    ranked = sorted(rows, key=lambda x: (x["consumer"]["end"], x["consumer"]["start"]))
    ends = [row["consumer"]["end"] for row in ranked]
    best = [(0, [])]
    for i, row in enumerate(ranked):
        compatible = bisect_right(ends, row["consumer"]["start"], hi=i)
        score, chosen = best[compatible]
        candidate = score + value(row)
        best.append((candidate, chosen + [row]) if candidate > best[-1][0] else best[-1])
    score, chosen = best[-1]
    return {"upper_ns": score, "chosen": chosen, "eligible": len(rows)}


def duration(row):
    return row["consumer"]["end"] - row["consumer"]["start"]


def savings(row):
    return row["consumer"]["end"] - max(row["producer"]["end"], row["consumer"]["start"])


def report(tapes, pairs, order):
    first, second = tapes["first"], tapes["second"]
    assert order == [0, 1], order
    assert first and second and pairs
    matched = [{"producer": first[a], "consumer": second[b]} for a, b in pairs]
    ready = [row for row in matched if row["producer"]["end"] <= row["consumer"]["start"]]
    with_wait = [row for row in matched if row["producer"]["end"] < row["consumer"]["end"]]
    return {
        "matching_bodies": len(matched),
        "matching_specializations": sum(row["consumer"]["new_instance"] for row in matched),
        "any": select(matched, duration),
        "ready": select(ready, duration),
        "ready_new_instances": select([row for row in ready if row["consumer"]["new_instance"]], duration),
        "including_wait": select(with_wait, savings),
    }


samples = []
tapes, pairs, order = {}, [], []
with gzip.open(args.trace, "rt") as lines:
    for line in lines:
        tag = line.split(" ", 1)[0].strip()
        if tag == "RUN":
            if tapes:
                samples.append(report(tapes, pairs, order))
            tapes, pairs, order = {}, [], []
        elif tag == "LIVE_STREAM_ACCEPT":
            _, stage, _, installed = line.split()
            assert installed == "1"
            order.append(int(stage))
        elif tag == "LIVE_OVERLAP_BODY":
            fields, path, name = line.rstrip("\n").split("\t")
            _, role, slot, fn, start, end, new, token, line_number = fields.split()
            row = {
                "function": int(fn), "start": int(start), "end": int(end),
                "new_instance": bool(int(new)), "token": int(token),
                "location": f"{path}:{line_number}", "name": name,
            }
            assert row["end"] >= row["start"]
            bodies = tapes.setdefault(role, {})
            assert int(slot) not in bodies
            bodies[int(slot)] = row
        elif tag == "LIVE_OVERLAP_MATCH":
            pairs.append(tuple(map(int, line.split()[1:])))
if tapes:
    samples.append(report(tapes, pairs, order))
assert samples and all(x["matching_bodies"] > 0 for x in samples)

totals = {}
for variant in ("any", "ready", "ready_new_instances", "including_wait"):
    one = [sample[variant] for sample in samples]
    totals[variant] = {
        "median_upper_ms": median(row["upper_ns"] for row in one) / 1e6,
        "eligible": [row["eligible"] for row in one],
        "chosen_tokens": Counter(
            str(pair["consumer"]["token"]) for row in one for pair in row["chosen"]
        ).most_common(10),
    }
args.report.write_text(json.dumps({"summary": totals, "samples": samples}, indent=2) + "\n")
