"""Count existing fast paths, replay misses and hypothetical holder-cache hits."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

trace = Path(sys.argv[1])
reasons = Counter()
steps = Counter()
misses = defaultdict(Counter)
seen = set()
cache = {n: {} for n in (1, 8, 16, 32, 64, 128, 256, 512, 1024)}
stats = defaultdict(Counter)
all_stats = Counter()
groups = defaultdict(Counter)
aliases = defaultdict(set)
shrink_groups = defaultdict(list)
for line in trace.open():
    assert line.startswith("SH ")
    d = {k: int(v) for k, v in (kv.split("=") for kv in line.split()[1:])}
    why = d["reason"]
    path = d["path"]
    reasons[why] += 1
    steps[path] += 1
    key = d["act"], d["candidate"], d["type"]
    misses[why][path] += 1
    if key in seen:
        all_stats["repeat"] += 1
        if why == 2:
            all_stats["repeat_missing_key"] += 1
    seen.add(key)
    if d["mapped"] != d["candidate"]:
        all_stats["expanded"] += 1
    if d["place"] >= 0 and d["place"] != d["candidate"]:
        all_stats["filtered"] += 1
    if d.get("added"):
        all_stats["added"] += 1
    if d.get("only"):
        all_stats["shrinks_only"] += 1
        shrink_groups[d["replay"]].append(d)
    groups[d["replay"]][why] += 1
    aliases[d["act"], d["signature"], d["effect"]].add(d["mapped"])
    if d["local"] == -1:
        continue
    for size, table in cache.items():
        slot = d["type"] % size
        state = (
            d["act"],
            d["frame"],
            d["growth"],
            d["global"],
            d["stored"],
            d.get("byte", 0),
            d["type"],
        )
        if slot in table and table[slot][0] == state:
            old = table[slot][1]
            stats[size]["hit"] += 1
            if old != d["replay"]:
                stats[size]["cross_replay"] += 1
            if not d["local"]:
                stats[size]["unsafe"] += 1
        elif d["local"]:
            table[slot] = state, d["replay"]
            stats[size]["insert"] += 1

out = {
    "trace_sha256": hashlib.sha256(trace.read_bytes()).hexdigest(),
    "plain": reasons.total(),
    "reasons": dict(reasons),
    "path": dict(steps),
    "breakdown": dict(misses),
    "totals": dict(all_stats),
    "holder_cache": dict(stats),
    "replays": len(groups),
    "all_fast_replays": sum(v.total() == v[7] for v in groups.values()),
    "fast_in_all_fast_replays": sum(v[7] for v in groups.values() if v.total() == v[7]),
    "distinct_mappings": len(aliases),
    "changed_mappings": sum(len(v) > 1 for v in aliases.values()),
}
# A replay can include effects outside this trace. These counts describe
# only the nonempty plain shrinks in each observed shrink-only replay.
sequence = Counter()
observed = set()
stable = set()
for group in shrink_groups.values():
    row = group[0]
    key = (row["act"], row["callee"], row["signature"])
    guarded = (
        *key,
        row["growth"],
        row["global"],
        row["barrier"],
        row["rec"],
        row["held"],
        row["live"],
        row["stored"],
    )
    fast = all(r["reason"] in (4, 6, 7) for r in group)
    if fast:
        sequence["all_fast_groups"] += 1
        sequence["all_fast_effects"] += len(group)
        if key in observed:
            sequence["repeat_signature_groups"] += 1
            sequence["repeat_signature_effects"] += len(group)
        if guarded in stable:
            sequence["same_state_groups"] += 1
            sequence["same_state_effects"] += len(group)
    observed.add(key)
    stable.add(guarded)
out["shrink_only_with_broader_proof"] = dict(sequence)
print(json.dumps(out, indent=2))
