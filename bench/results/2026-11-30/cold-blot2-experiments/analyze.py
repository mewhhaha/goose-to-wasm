"""Derive bounded experiment screens from dynamic lifetime data and checked IR."""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import statistics


COLUMNS = """caller frame function pass validation was_discovered ns calls active_calls reads
field_reads effects stores changed_stores local_stores field_stores self_stores shrinks assumes visits voids
loops defers accesses maps map_items map_samples map_ns map_same revision summary state_changes
stamp_changed incoming changed_calls returned_refs shape""".split()
TOTAL = """blank_maps inert_maps map_sample_ns map_samples map_sample_unchanged
map_unchanged_ns roots cells shrink_discovery_ns shrink_validation_ns shrink_discovery shrink_validation""".split()


def load(events):
    records, edges, totals, names, ops, maps = [], [], None, {}, {}, {}
    with events.open() as stream:
        for line in stream:
            kind, _, data = line.rstrip("\n").partition(" ")
            if kind == "BODY":
                records.append(dict(zip(COLUMNS, map(int, data.split()), strict=True)))
            elif kind == "EDGE":
                edges.append(tuple(map(int, data.split())))
            elif kind == "TOTAL":
                assert totals is None
                totals = dict(zip(TOTAL, map(int, data.split()), strict=True))
            elif kind == "NAME":
                idx, _, name = data.partition(" ")
                names[int(idx)] = name
            elif kind in {"OP", "MAP"}:
                key, value = map(int, data.split())
                (ops if kind == "OP" else maps)[key] = value
    assert totals is not None
    return records, edges, totals, names, ops, maps


def components(edges):
    forward, back = defaultdict(set), defaultdict(set)
    for source, target, *_ in edges:
        if source < 0:
            continue
        forward[source].add(target)
        back[target].add(source)
    vertices = set(forward) | set(back)
    settled, order = set(), []
    for root in sorted(vertices):
        if root in settled:
            continue
        todo = [(root, False)]
        while todo:
            current, visiting = todo.pop()
            if visiting:
                order.append(current)
            elif current not in settled:
                settled.add(current)
                todo.append((current, True))
                todo.extend((child, False) for child in sorted(forward[current]) if child not in settled)
    settled.clear()
    result = []
    for root in reversed(order):
        if root in settled:
            continue
        settled.add(root)
        component, todo = set(), [root]
        while todo:
            current = todo.pop()
            component.add(current)
            for child in back[current] - settled:
                todo.append(child)
                settled.add(child)
        if len(component) > 1 or root in forward[root]:
            result.append(component)
    return result


def ns_summary(rows):
    rows = list(rows)
    return {"count": len(rows), "exclusive_ms": round(sum(row["ns"] for row in rows) / 1e6, 3)}


def analyze(events, origins):
    rows, edges, totals, names, ops, maps = load(events)
    used = defaultdict(set)
    for _, _, frame, sig, activation, phase in edges:
        if activation >= 0:
            used[activation].add((frame, sig))

    direct_recorded_observable = {
        i for i, row in enumerate(rows)
        if row["returned_refs"] or row["effects"] or row["shrinks"] or row["assumes"]
        or row["stores"] != row["local_stores"]
    }
    # This is a dynamic reachability screen. Declared provenance and
    # dependencies not represented as class-call edges remain unpriced.
    callers = set(direct_recorded_observable)
    work = deque(callers)
    while work:
        parent = rows[work.popleft()]["caller"]
        if parent >= 0 and parent not in callers:
            callers.add(parent)
            work.append(parent)

    exact_callee_signatures = []
    previous = {}
    for i, row in enumerate(rows):
        key = row["frame"], row["validation"]
        if key in previous and used[i] == used[previous[key]] and not row["stamp_changed"]:
            exact_callee_signatures.append(row)
        previous[key] = i

    groups = components(edges)
    largest = max(groups, key=len)
    recursive = set().union(*groups)
    by_origin_shape = defaultdict(dict)
    for row in rows:
        f = row["function"]
        if f in origins:
            key = origins[f], row["shape"], row["incoming"]
            bound = by_origin_shape[key]
            bound[f] = bound.get(f, 0) + row["ns"]
    # Observed opcode/shape repetition ignores unobserved operands and paths.
    duplicate_shapes = [group for group in by_origin_shape.values() if len(group) > 1]

    elapsed = defaultdict(int)
    for row in rows:
        elapsed[row["function"]] += row["ns"]
    top = []
    for f, ns in sorted(elapsed.items(), key=lambda x: -x[1])[:20]:
        top.append(dict(node=f, name=names.get(f), exclusive_ms=round(ns / 1e6, 3)))

    cohorts = {
        "index": ns_summary(rows),
        "repeat_matching_callee_signatures_unchanged_stamp": ns_summary(exact_callee_signatures),
        "first_discovery": ns_summary(r for r in rows if not r["validation"] and not r["was_discovered"]),
        "repeat_discovery": ns_summary(r for r in rows if not r["validation"] and r["was_discovered"]),
        "repeat_unchanged_stamp": ns_summary(r for r in rows if not r["validation"] and r["was_discovered"]
                                             and not r["stamp_changed"]),
        "repeat_unchanged_stamp_no_changed_child": ns_summary(
            r for r in rows if not r["validation"] and r["was_discovered"]
            and not (r["stamp_changed"] or r["changed_calls"])),
        "no_recorded_observable_or_observable_nested_call": ns_summary(
            row for i, row in enumerate(rows) if i not in callers),
        "first_without_recorded_external_work_or_nested_call": ns_summary(
            row for i, row in enumerate(rows)
            if i not in callers and not row["calls"] and not row["was_discovered"] and not row["validation"]),
        "no_call_or_other_recorded_observable": ns_summary(
            row for i, row in enumerate(rows) if i not in callers and not row["calls"]),
        "same_activation_root_write_after_read": ns_summary(r for r in rows if r["self_stores"]),
        "discovery_local_writes_only": ns_summary(r for r in rows if not r["validation"]
                                                   and r["stores"] and r["stores"] == r["local_stores"]),
        "exact_component_read_sites": ns_summary(r for r in rows if r["field_reads"]),
        "any_exact_component_effects": ns_summary(r for r in rows if r["field_reads"] or r["field_stores"]),
        "validation": ns_summary(r for r in rows if r["validation"]),
        "validation_with_shrink_call": ns_summary(r for r in rows if r["validation"] and r["shrinks"]),
        "pure_discovery_no_loop_or_defer": ns_summary(r for r in rows if not r["validation"] and not r["loops"]
                                                       and not r["defers"] and not r["calls"]),
        "dynamic_scc": ns_summary(r for r in rows if r["function"] in recursive),
        "largest_scc": ns_summary(r for r in rows if r["function"] in largest),
        "largest_scc_unchanged_discovery_stamp": ns_summary(r for r in rows if r["function"] in largest
            and not r["validation"] and r["was_discovered"] and not r["stamp_changed"]),
    }
    union = {
        "slicing_no_observed_result": {i for i in range(len(rows)) if i not in callers},
        "repeat_unchanged_stamp": {
            i for i, r in enumerate(rows) if not r["validation"] and r["was_discovered"] and not r["stamp_changed"]
        },
        "qualified_component_traffic": {i for i, r in enumerate(rows) if r["field_reads"] or r["field_stores"]},
        "validation_shrink": {i for i, r in enumerate(rows) if r["validation"] and r["shrinks"]},
    }
    overlaps = {
        a + "+" + b: ns_summary(rows[i] for i in first & second)
        for a, first in union.items() for b, second in union.items() if a < b
    }
    return {
        "totals": totals, "cohorts": cohorts, "intersections": overlaps, "operations": ops,
        "map_widths_11_plus": maps,
        "map_samples_estimated_ms": totals["map_sample_ns"] * 64 / 1e6,
        "sampled_unchanged_map_estimated_ms": totals["map_unchanged_ns"] * 64 / 1e6,
        "sampled_shrink_validation_ms": totals["shrink_validation_ns"] * 16 / 1e6,
        "counts": {field: sum(row[field] for row in rows)
                   for field in ("calls", "active_calls", "reads", "field_reads", "stores", "field_stores",
                                 "local_stores", "changed_stores", "self_stores", "assumes", "visits", "voids",
                                 "loops", "defers")},
        "edges": len(edges), "distinct_function_edges": len({edge[:2] for edge in edges}),
        "dynamic_scc_count": len(groups), "largest_scc_size": len(largest),
        "largest_scc_top": [entry for entry in top if entry["node"] in largest],
        "same_generic_origin_and_observed_shape_groups": len(duplicate_shapes),
        "same_generic_opcodes_duplicate_ms": sum(sum(g.values()) - max(g.values()) for g in duplicate_shapes) / 1e6,
        "most_expensive": top,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("event", type=Path, nargs="+")
    args = parser.parse_args()
    data = json.loads(args.ir.read_text())
    print(list(data), flush=True)
    nodes = data["nodes"]
    origins = {
        i: node["origin"] for i, node in enumerate(nodes)
        if node["kind"] == 3 and node["origin"] >= 0
    }
    # Derive the exact N_FUNCTION kind from the model when using a new pin.
    sequences = [analyze(path, origins) for path in args.event]
    medians = {}
    for cohort, sample in sequences[0]["cohorts"].items():
        medians[cohort] = {k: statistics.median(row["cohorts"][cohort][k] for row in sequences) for k in sample}
    args.out.write_text(json.dumps(dict(median_cohorts=medians, source_specializations=len(origins),
                                       runs=sequences), indent=2) + "\n")


if __name__ == "__main__":
    main()
