#!/usr/bin/env python3
"""Verify the existing installs and summarize the private observer traces."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


BODY_NAMES = {
    226773: "validateMemberRequirements",
    265678: "annotationBody",
    229338: "effectHeaders",
    294074: "inferScheduledGlobal",
    244625: "lambdaExpression",
    286275: "providerBlock",
}


def milliseconds(ns):
    return round(ns / 1e6, 3)


def parse_trace(path):
    bodies, keys, holes = {}, defaultdict(list), []
    details = {}
    with gzip.open(path, "rt") as trace:
        for line in trace:
            parts = line.split()
            if not parts:
                continue
            tag, *values = parts
            if tag == "LIVE_MEMBER_BODY":
                role, fn, start, end, frames, specs, diagnostics = values
                entry = int(fn), role
                assert entry not in bodies, (path, entry)
                bodies[entry] = tuple(map(int, (start, end, frames, specs, diagnostics)))
            elif tag == "LIVE_MEMBER_KEY":
                role, fn, start, slot, kind, token, count, binding_hash = values
                sequence = keys[(int(fn), role, int(start))]
                assert len(sequence) == int(slot), (path, fn, slot)
                sequence.append((int(kind), int(token), int(count), binding_hash))
            elif tag == "LIVE_MEMBER_FORK":
                ok, start, end = map(int, values)
                assert ok == 1, path
                details = {"fork_ms": milliseconds(end - start)}
            elif tag == "LIVE_MEMBER_RESULT":
                mode, start, end, diagnostics, warnings = map(int, values)
                details.update(
                    mode=mode, total_ms=milliseconds(end - start),
                    added_diagnostics=diagnostics, added_warnings=warnings,
                )
            elif tag == "LIVE_KEYED_HOLE":
                holes.append(list(map(int, values)))
            elif tag == "LIVE_MEMBER_EXIT":
                status, signal, wait = map(int, values)
                pairs = {}
                for fn, name in BODY_NAMES.items():
                    ordered = bodies.get((fn, "P"))
                    worker = bodies.get((fn, "W"))
                    if ordered is None:
                        continue
                    p_start, p_end, *p_growth = ordered
                    probe = pairs[name] = {
                        "ordered_ms": milliseconds(p_end - p_start),
                        "ordered_growth": p_growth,
                    }
                    if worker is None:
                        continue
                    w_start, w_end, *w_growth = worker
                    probe.update(worker_ms=milliseconds(w_end - w_start),
                                 ready_before_demand_ms=milliseconds(p_start - w_end),
                                 worker_growth=w_growth)
                    p_keys = keys.get((fn, "P", p_start))
                    w_keys = keys.get((fn, "W", w_start))
                    if p_keys is not None and w_keys is not None:
                        assert len(p_keys) == p_growth[1] and len(w_keys) == w_growth[1]
                        probe.update(same_ordered_raw_keys=(p_keys == w_keys),
                                     same_ordered_declaration_keys=(
                                         [k[:3] for k in p_keys] == [k[:3] for k in w_keys]
                                     ))
                yield dict(details, status=status, signal=signal,
                           reap_wait_ms=milliseconds(wait), holes=holes, bodies=pairs)
                bodies, keys, holes, details = {}, defaultdict(list), [], {}
    assert not bodies and not keys and not holes and not details, path


def load_report(path):
    report = json.loads(path.read_text())
    rows = report["rows"]
    assert rows and all(row["success"] and row["compile_installed"] for row in rows), path
    assert all(len(row["packets"]) == 4 for row in rows), path
    expected = report["expected"]
    assert all(row["output"] == expected[row["kind"]] and
               row["warnings"] == expected["warnings"] for row in rows), path
    return rows


def first_mirrors(path):
    observed = {}
    with gzip.open(path, "rt") as trace:
        for line in trace:
            if line.startswith("RUN "):
                _, arm, jobs, kind, round_id = line.split()
                run = observed[arm, int(jobs), kind, int(round_id)] = {}
            elif line.startswith("LIVE_INHERIT_HOLES "):
                run.setdefault("stage_ns", int(line.split()[-1]))
            elif line.startswith("LIVE_HYBRID_COPIED "):
                run.setdefault("copied_pages", int(line.split()[-1]))
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    output = {}
    for path in args.reports:
        rows = load_report(path)
        probes = list(parse_trace(path.with_suffix(".log.gz")))
        if len(rows) == 1:
            assert len(probes) == 1, path
            output[path.stem] = probes[0]
            continue
        comparisons = defaultdict(list)
        mirrors = first_mirrors(path.with_suffix(".log.gz"))
        control = {}
        for row in rows:
            if "-member-" not in row["arm"]:
                control[row["round"]] = row
        for row in rows:
            if "-member-" not in row["arm"]:
                continue
            mode = row["arm"].split("-member-", 1)[1]
            probe = probes.pop(0)
            reference = control[row["round"]]
            probe.update(wall_delta_ms=milliseconds(row["wall_ns"] - reference["wall_ns"]),
                         compile_ready_ms=milliseconds(-row["packets"][0][8]),
                         compile_lead_delta_ms=milliseconds(
                             reference["packets"][0][8] - row["packets"][0][8]
                         ))
            if "pure_check_ns" in row:
                probe["pure_check_delta_ms"] = milliseconds(
                    row["pure_check_ns"] - reference["pure_check_ns"]
                )
            arm = mirrors[mode_key(row)]
            base = mirrors[mode_key(reference)]
            if {"copied_pages", "stage_ns"} <= arm.keys() & base.keys():
                probe.update(
                    extra_mirror_pages=arm["copied_pages"] - base["copied_pages"],
                    mirror_stage_delta_ms=milliseconds(arm["stage_ns"] - base["stage_ns"]),
                )
            comparisons[mode].append(probe)
        assert not probes, path
        output[path.stem] = {
            mode: dict(rounds=group, median_wall_delta_ms=median(r["wall_delta_ms"] for r in group),
                       median_fork_ms=median(r["fork_ms"] for r in group))
            for mode, group in comparisons.items()
        }
    print(json.dumps(output, indent=2))


def mode_key(row):
    return tuple(row[key] for key in ("arm", "jobs", "kind", "round"))


if __name__ == "__main__":
    main()
