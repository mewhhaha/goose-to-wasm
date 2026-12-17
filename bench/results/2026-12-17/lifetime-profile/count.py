"""Analyze evaluator visits, discovery iterations and plain-shrink replay."""

import json
import os
import re
import struct
import subprocess as sp
import sys
from collections import Counter, defaultdict, namedtuple
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[2]))
from compile_lab import EXPECTED, FLAGS, digest

root = Path(sys.argv[1]).resolve()
work = root / "fixture"


def count(name):
    binary = root / name
    out = work / "counts.wasm"
    out.unlink(missing_ok=True)
    stats = work / "counts.json"
    stats.unlink(missing_ok=True)
    outputs = {
        "visits": ["frames.bin", "hits.bin"],
        "shrink": ["offers.bin"],
        "shadow": ["decisions.bin"],
        "settle": ["bodies.bin"],
    }
    for path in outputs[name]:
        (work / path).unlink(missing_ok=True)
    sp.run(
        [binary, *FLAGS, "auto", "--wasm-stats", stats, "-o", out],
        cwd=work,
        env=dict(os.environ, GOOSEW_DAEMON="0"),
        check=True,
    )
    if digest(out) != EXPECTED:
        raise ValueError("Output mismatch")
    return {f["id"]: f["name"] for f in json.loads(stats.read_text())["function_names"]}


def visits():
    names = count("visits")
    kinds = {
        int(v): k
        for k, v in re.findall(
            r"let (N_\w+): i\d+ = (\d+);", (work / "selfhost/model.goose").read_text()
        )
    }
    frames = defaultdict(list)
    for stage, fn, frame, cost in struct.iter_unpack(
        "iii4xQ", (work / "frames.bin").read_bytes()
    ):
        frames[stage].append((fn, frame, cost))
    counts = defaultdict(Counter)
    sites = defaultdict(set)
    per_frame = defaultdict(set)
    for stage, mode, frame, node, kind in struct.iter_unpack(
        "5i", (work / "hits.bin").read_bytes()
    ):
        key = stage, mode
        counts[key][(names if mode == 2 else kinds).get(kind, str(kind))] += 1
        sites[key].add(node)
        per_frame[key].add((frame, node))
    result = {"compiler": digest(root / "visits")}
    for stage in sorted({k[0] for k in counts}):
        info = {}
        for i, k in enumerate(["void", "value", "class_calls"]):
            key = stage, i
            info[k] = {
                "total": counts[key].total(),
                "nodes": len(sites[key]),
                "frame_nodes": len(per_frame[key]),
                "top": counts[key].most_common(10),
            }
        events = frames[stage]
        weights = Counter()
        freq = Counter()
        for f, _, cost in events:
            weights[f] += cost
            freq[f] += 1
        info["frame_runs"] = len(events)
        info["distinct_frames"] = len({t for f, t, cost in events})
        info["distinct_bodies"] = len(freq)
        info["frame_instructions"] = weights.total()
        info["top_bodies"] = [
            (names.get(f, f), freq[f], w) for f, w in weights.most_common(12)
        ]
        result[stage] = info
    return result


Offer = namedtuple(
    "Offer",
    "frame callee call site effect type places holds reason step before mapped end",
)


def shrink():
    count("shrink")
    rows = [
        Offer(*r)
        for r in struct.iter_unpack("10i3Q", (work / "offers.bin").read_bytes())
    ]
    assert all(r.before <= r.mapped <= r.end for r in rows)

    def summary(items):
        return {
            "total": len(items),
            "mapping_instructions": sum(r.mapped - r.before for r in items),
            "shrink_instructions": sum(r.end - r.mapped for r in items),
        }

    def groups(key):
        buckets = defaultdict(list)
        for r in rows:
            buckets[key(r)].append(r)
        return {k: summary(v) for k, v in sorted(buckets.items())}

    result = {
        "compiler": digest(root / "shrink"),
        "all": summary(rows),
        "holds": groups(lambda r: min(r.holds, 4)),
        "reason": groups(lambda r: r.reason),
        "step": groups(lambda r: r.step),
    }
    for name, key in [
        ("within_call", lambda r: (r.frame, r.call, r.type, r.places)),
        ("within_frame", lambda r: (r.frame, r.type, r.places)),
        ("same_effect", lambda r: (r.frame, r.callee, r.effect, r.type, r.places)),
    ]:
        seen = set()
        repeats = []
        for r in rows:
            if not r.places:
                continue
            if key(r) in seen:
                repeats.append(r)
            seen.add(key(r))
        result[name] = {
            "distinct": len(seen),
            "repeats": summary(repeats),
            "repeated_hits": summary([r for r in repeats if r.reason == 7]),
            "repeated_holds": summary([r for r in repeats if r.holds]),
        }
    # Offline reuse experiment. One potential lookup for a repeated type.
    # No proof is applied. Other effects can invalidate an apparent match.
    for step, group in [(3, "disjoint"), (4, "deep_walk")]:
        seen = set()
        repeated = []
        consecutive = []
        previous = None
        last_type = None
        for r in rows:
            key = r.frame, r.callee, r.call
            if key != previous:
                seen.clear()
                last_type = None
                previous = key
            if r.step == step:
                if r.type in seen:
                    repeated.append(r)
                if r.type == last_type:
                    consecutive.append(r)
                seen.add(r.type)
                last_type = r.type
        result[group] = {
            "repeat_type": summary(repeated),
            "last_type": summary(consecutive),
        }
    result["miss_then_disjoint"] = summary(
        [r for r in rows if r.reason == 2 and r.step == 3]
    )
    # Record frame IDs rather than assuming frame numbering agrees across executables.
    callers = groups(lambda r: r.frame)
    result["top_caller_frames"] = dict(
        sorted(callers.items(), key=lambda item: -item[1]["shrink_instructions"])[:12]
    )
    return result


def shadow():
    count("shadow")
    seen = {}
    groups = defaultdict(Counter)
    last = None
    for replay, ty, before, after, base, answer in struct.iter_unpack(
        "5Qi4x", (work / "decisions.bin").read_bytes()
    ):
        if not ty:
            continue
        key = (replay, ty)
        labels = ["all", "true" if answer else "false"]
        if key in seen:
            labels.append("repeated_type")
            if seen[key] != answer:
                labels.append("changed_answer")
            if seen[key]:
                labels.append("previous_true")
            if key == last:
                labels.append("last_type")
        seen[key] = answer
        last = key
        for label in labels:
            groups[label].update(
                checks=1, instructions=after - before, read_overhead=base
            )
    return {"compiler": digest(root / "shadow"), "counts": dict(groups)}


def settle():
    names = count("settle")
    # Match the two independent traces using the outer block of each class frame.
    frames = {
        (s, f): fn
        for s, fn, f, _ in struct.iter_unpack(
            "iii4xQ", (work / "frames.bin").read_bytes()
        )
    }
    roots = {}
    by_stage = defaultdict(Counter)
    for s, mode, f, node, kind in struct.iter_unpack(
        "5i", (work / "hits.bin").read_bytes()
    ):
        key = s, f
        if (
            key in frames
            and mode == 1
            and kind == 11
            and roots.setdefault(key, node) == node
        ):
            by_stage[s][frames[key], f] += 1
    Body = namedtuple(
        "Body",
        "fn frame iteration redo dirty store_ok recursive own_change child_change certified scc scc_change own",
    )
    events = list(
        map(Body._make, struct.iter_unpack("12iQ", (work / "bodies.bin").read_bytes()))
    )
    assert set(by_stage) == {11, 9}
    n = by_stage[11].total()
    for stage, records in [(11, events[:n]), (9, events[n:])]:
        assert by_stage[stage] == Counter((r.fn, r.frame) for r in records)
    assert not any(r.redo for r in events[n:])
    groups = defaultdict(Counter)
    costs = Counter()
    last = {}
    changed = []
    for r in events[:n]:
        prev = last.get(r.frame)
        last[r.frame] = r
        if prev is None:
            labels = ["first"]
        else:
            assert r.iteration == (prev.iteration + 1 if prev.redo else 0)
            reason = ["reentered", "local", "scc"][prev.redo]
            labels = ["repeat", reason]
            costs[r.fn] += r.own
            if prev.dirty:
                labels.append(reason + "_after_dirty")
            if prev.own_change:
                labels.append(reason + "_after_change")
            if not prev.store_ok:
                labels.append(reason + "_after_store_change")
            if prev.recursive:
                labels.extend([reason + "_after_recursive", "after_recursive"])
                if not r.own_change and not r.scc_change:
                    labels.append("after_recursive_unchanged")
            if prev.child_change:
                labels.append(reason + "_after_child_change")
            if not (r.own_change or r.scc_change):
                labels.append("repeat_unchanged")
            else:
                changed.append(
                    dict(name=names.get(r.fn, r.fn), reason=reason, **r._asdict())
                )
            if r.certified:
                labels.append("repeat_certified")
            if prev.redo == 1 and not prev.recursive:
                labels.append("local_nonrecursive")
        for label in labels:
            groups[label].update(
                bodies=1,
                instructions=r.own,
                own_changed=r.own_change,
                child_changed=r.child_change,
                certified=r.certified,
            )
    assert not any(r.redo for r in last.values())
    return {
        "compiler": digest(root / "settle"),
        "discovery": n,
        "validation": len(events) - n,
        "passes_per_frame": dict(sorted(Counter(by_stage[11].values()).items())),
        "groups": dict(groups),
        "changed_repeats": changed,
        "top_repeat_bodies": [
            (names.get(f, f), cost) for f, cost in costs.most_common(10)
        ],
    }


for name, fn in [
    ("visits", visits),
    ("shrink", shrink),
    ("shadow", shadow),
    ("settle", settle),
]:
    if name in sys.argv[2:]:
        (root / (name + ".json")).write_text(json.dumps(fn(), indent=1) + "\n")
