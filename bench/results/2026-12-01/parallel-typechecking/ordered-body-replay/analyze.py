#!/usr/bin/env python3
"""Compare checked and replayed allBindings in the same cold rounds."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import median
import sys


def summary(deltas):
    rng = random.Random(127)
    medians = sorted(median(rng.choices(deltas, k=len(deltas))) for _ in range(10_000))
    return {
        "paired_median_ms": round(median(deltas), 3),
        "paired_interval_ms": [round(medians[index], 3) for index in (250, 9749)],
        "wins": sum(value < 0 for value in deltas),
    }


root = Path(__file__).parent
stem = sys.argv[1] if len(sys.argv) > 1 else "all-bindings-cold"
rows = json.loads((root / f"{stem}.json").read_text())["rows"]
assert all(row["success"] for row in rows)
by = {(row["arm"], row["round"]): row for row in rows}
runs = {}
with gzip.open(root / f"{stem}.log.gz", "rt") as log:
    for line in log:
        fields = line.split()
        if not fields:
            continue
        tag, *items = fields
        if tag == "RUN":
            run = runs.setdefault((items[0], int(items[3])), defaultdict(list))
        elif tag == "LIVE_REPLAY_CHECKED":
            run["check"].append(int(items[0]))
        elif tag == "LIVE_REPLAY_INSTALLED":
            assert items[0] in {"539876", "524690", "549756"}
            run["apply"].append(int(items[1]))
        elif tag == "LIVE_REVERSE_NODE_PREDICT":
            run["predict"].append(int(items[-1]))
        elif tag == "LIVE_REVERSE_NODE_ENTRY":
            run["send_enter"].append(int(items[1]))
        elif tag == "LIVE_REVERSE_TYPED_SEND" and items[0] == "0":
            run["send"].append(int(items[2]) - int(items[1]))

rounds = sorted(key for arm, key in by if arm == "ordinary")
plain, replay, ordinary = "install", "install-ordered-replay", "ordinary"

def wall(arm, control):
    return summary([(by[arm, key]["wall_ns"] - by[control, key]["wall_ns"]) / 1e6
                    for key in rounds])


control_cost = [sum(runs[plain, key]["check"]) / 1e6 for key in rounds]
replay_cost = [sum(runs[replay, key]["apply"] + runs[replay, key]["predict"]) / 1e6
               for key in rounds]
publish_cost = [sum(runs[replay, key]["send"] + runs[replay, key]["send_enter"]) / 1e6
                for key in rounds]
packet_delay = [(by[replay, key]["packets"][2][-1] - by[plain, key]["packets"][2][-1]) / 1e6
                for key in rounds]
print(json.dumps({
    "rounds": len(rounds),
    "wall_ms": {arm: round(median(by[arm, key]["wall_ns"] for key in rounds) / 1e6, 3)
                for arm in (ordinary, plain, replay)},
    "wall_with_replay_vs_same_launch": wall(replay, plain),
    "wall_with_replay_vs_ordinary": wall(replay, ordinary),
    "wall_same_launch_vs_ordinary": wall(plain, ordinary),
    "worker_check_median_ms": round(median(control_cost), 3),
    "worker_replay_median_ms": round(median(replay_cost), 3),
    "worker_cost_delta": summary([after - before for after, before in
                                  zip(replay_cost, control_cost, strict=True)]),
    "measured_sender_node_entry_and_publish_median_ms": round(median(publish_cost), 3),
    "prepare_packet_delay_delta": summary(packet_delay),
}, indent=2))
