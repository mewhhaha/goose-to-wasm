#!/usr/bin/env python3
"""Find repeated, inherited function bodies in the earlier prepare trace."""
from collections import defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys


def events(path):
    tapes = defaultdict(dict)
    with gzip.open(path, "rt") as log:
        for line in log:
            if not line.startswith("LIVE_PREP_EVENT "):
                continue
            _, role, *items = line.split()
            row = tuple(map(int, items))
            tapes[role][row[0]] = row
    return tapes


def children(tape):
    result = defaultdict(list)
    for event in tape.values():
        result[event[1]].append(event[0])
    return result


def signatures(tape):
    descendants = children(tape)

    @lru_cache(maxsize=None)
    def signature(event_id):
        row = tape[event_id]
        # Counts and child order are necessary compatibility checks for this
        # scan. Before adoption the compiler must verify identities and reads.
        return (row[2], *(row[index + 1] - row[index] for index in (4, 6, 8, 10)),
                tuple(signature(i) for i in descendants[event_id]))

    return signature


def body_times(path, role):
    # The trace prints the same predecessor work when composing both joins.
    # The last "second" tape is prepare's, printed just before "complete".
    roles = defaultdict(dict)
    with gzip.open(path, "rt") as log:
        for line in log:
            if not line.startswith(f"LIVE_OVERLAP_BODY {role} "):
                continue
            _, _, index, function, begin, end, *_ = line.split()
            roles[int(index)][int(function)] = (int(begin), int(end), line.rstrip().split("\t")[-1])
    return roles


root = Path(sys.argv[1])
tapes = events(root / "cohort-audit.log.gz")
work, prior = tapes["B"], tapes["P"]
w_signature, p_signature = signatures(work), signatures(prior)
# Frozen launch keeps all nodes below this ID shared.
launch_nodes = 1_256_254
p_bodies = defaultdict(list)
for row in prior.values():
    if row[2] == 1 and 0 <= row[3] < launch_nodes:
        p_bodies[row[3]].append(row)
times = body_times(root / "profile-9721.log.gz", "second")
eligible = {}
for row in work.values():
    index, _, category, function = row[:4]
    if category != 1 or function not in p_bodies or function not in times[index]:
        continue
    matches = [
        candidate
        for candidate in p_bodies[function]
        if w_signature(index) == p_signature(candidate[0])
    ]
    if len(matches) == 1:
        begin, end, name = times[index][function]
        eligible[index] = (end - begin, name, begin, end, function, matches[0][0])

disjoint = []
for event, data in eligible.items():
    parent = work[event][1]
    while parent >= 0 and parent not in eligible:
        parent = work[parent][1]
    if parent < 0:
        disjoint.append(data)
disjoint.sort(reverse=True)
availability = {}
for path in sorted(root.glob("timing-*.log.gz")):
    worker = body_times(path, "second")
    predecessor = body_times(path, "prepare-predecessor")
    window = []
    for index, (_, label, _, _, function, prior_index) in eligible.items():
        parent = work[index][1]
        while parent >= 0 and parent not in eligible:
            parent = work[parent][1]
        if parent >= 0 or function not in worker[index] or function not in predecessor[prior_index]:
            continue
        begin, end, _ = worker[index][function]
        prior_end = predecessor[prior_index][function][1]
        window.append((begin, end, prior_end, label, function))
    ready = [entry for entry in window if entry[2] <= entry[0]]
    saved = 0
    for begin, end, prior_end, _, _ in sorted(window):
        if prior_end <= begin - saved:
            saved += end - begin
    availability[path.stem.removesuffix(".log")] = {
        "disjoint_bodies_with_both_times": len(window),
        "ready_at_original_demand": len(ready),
        "ready_gross_ms": round(sum(end - begin for begin, end, _, _, _ in ready) / 1e6, 3),
        "zero_cost_sequential_model_ms": round(saved / 1e6, 3),
        "largest_ready": [
            {"function": f, "name": label, "worker_ms": round((end - begin) / 1e6, 3),
             "ready_margin_ms": round((begin - prior_end) / 1e6, 3)}
            for begin, end, prior_end, label, f in
            sorted(ready, key=lambda span: span[1] - span[0], reverse=True)[:5]
        ],
    }
print(json.dumps({
    "launch_nodes": launch_nodes,
    "eligible_repeated_bodies": len(eligible),
    "disjoint_bodies": len(disjoint),
    "disjoint_gross_ms": round(sum(row[0] for row in disjoint) / 1e6, 3),
    "availability": availability,
    "largest": [
        {"function": f, "name": label, "worker_ms": round(elapsed / 1e6, 3), "prior_event": p}
        for elapsed, label, _, _, f, p in disjoint[:15]
    ],
}, indent=2))
