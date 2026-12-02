#!/usr/bin/env python3
"""Pair specialization instances and project matched allocation spans."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from difflib import SequenceMatcher
import json
from pathlib import Path
import struct

from capture import DOMAINS, NODE, SPEC, SYMBOL, accepted_imports, load
from nodes import compare_inherited, compare_nodes
from tables import compare_tables, rebuild_specializations


F_CHECKED = 1 << 8


def spec_index(capture):
    by_key, by_fn = defaultdict(list), {}
    nodes = capture.shared["nodes"]
    table = capture.after[capture.tables["specializations"]]
    for i in range(table.length):
        original, symbol, _, count, digest, _, _ = table.read(SPEC, i)
        if not 0 <= original < nodes:
            continue
        fn = capture.row("symbols", SYMBOL, symbol)[2]
        token = capture.row("nodes", NODE, original)[3]
        key = original, count, digest
        by_key[key].append((i, fn, token))
        assert fn not in by_fn or by_fn[fn] == key
        by_fn[fn] = key
    return by_key, by_fn


def specialization_pairs(worker, ordered, wkeys, pkeys):
    wstart, pstart = (side.count("specializations") for side in (worker, ordered))
    aliases, ambiguous, missing = [], [], []
    for key, sources in wkeys.items():
        new = [item for item in sources if item[0] >= wstart]
        if not new:
            continue
        candidates = pkeys[key]
        for src in new:
            item = {"worker_specialization": src[0], "worker_function": src[1], "token": src[2],
                    "original": key[0], "binding_count": key[1], "hash": f"{key[2]:016x}"}
            if len(candidates) == 1:
                spec, fn, token = candidates[0]
                assert token == src[2]
                aliases.append(item | {"ordered_specialization": spec, "ordered_function": fn,
                                       "already_ordered": spec < pstart})
            elif candidates:
                ambiguous.append(item | {"candidates": candidates})
            else:
                missing.append(item)
    return sorted(aliases, key=lambda a: a["worker_specialization"]), ambiguous, missing


def shared_node_key(capture, function, keys):
    if function in keys:
        return ("specialization", *keys[function])
    if function < 0:
        return ("sentinel", function)
    if function < capture.shared["nodes"]:
        return ("prefix", function)
    # This is intentionally only a structural discriminator for event alignment.
    row = capture.row("nodes", NODE, function)
    return ("token", row[2], row[3])


def event_signature(capture, event, keys):
    return event.tag, shared_node_key(capture, event.exit, keys)


def align_children(worker, ordered, ws, ps, wkeys, pkeys):
    return SequenceMatcher(None, [event_signature(worker, e, wkeys) for e in ws],
                           [event_signature(ordered, e, pkeys) for e in ps],
                           autojunk=False).get_opcodes()


class Projection:
    def __init__(self, worker, ordered, wkeys, pkeys):
        self.worker, self.ordered, self.wkeys, self.pkeys = worker, ordered, wkeys, pkeys
        self.maps = {d: {} for d in DOMAINS}
        self.conflicts = Counter()
        self.gaps = Counter()
        self.events = Counter()
        self.first_differences = []
        self.worker_only = []
        self.omitted_effects = Counter()

    def pair(self, domain, source, target):
        old = self.maps[domain].setdefault(source, target)
        if old != target:
            self.conflicts[domain] += 1
            self.maps[domain][source] = None

    def inherited_effects(self, rows):
        effect = struct.Struct("<4q")
        nodes = self.ordered.before[self.ordered.tables["nodes"]]
        for i in rows:
            function, _, _, _ = self.worker.row("effects", effect, i)
            if 0 <= function < self.worker.shared["nodes"] and nodes.read(NODE, function)[1] & F_CHECKED:
                yield i, function

    def gap(self, category, wparts, pparts):
        for i, d in enumerate(DOMAINS):
            left = [(start[i], end[i]) for start, end in wparts]
            right = [(start[i], end[i]) for start, end in pparts]
            if any(lo > hi for lo, hi in left + right):
                continue
            worker = [n for lo, hi in left for n in range(lo, hi)]
            ordered = [n for lo, hi in right for n in range(lo, hi)]
            if d == "effects" and len(worker) > len(ordered):
                inherited = dict(self.inherited_effects(worker))
                if len(worker) - len(inherited) == len(ordered):
                    worker = [n for n in worker if n not in inherited]
                    self.omitted_effects.update(inherited.values())
            if len(worker) != len(ordered):
                self.gaps[d] += 1
                if len(self.first_differences) < 20:
                    self.first_differences.append({"category": category, "table": d,
                                                   "worker": left, "ordered": right})
                continue
            for source, target in zip(worker, ordered, strict=True):
                self.pair(d, source, target)

    def visit(self, ws, ps, wbegin, wend, pbegin, pend, category):
        """Keep allocations between aligned children, excluding unmatched subtrees."""
        wb, pb = wbegin, pbegin
        wparts, pparts = [], []
        for tag, a, b, c, d in align_children(self.worker, self.ordered, ws, ps, self.wkeys, self.pkeys):
            if tag != "equal":
                self.events["skipped_worker"] += b - a
                self.events["skipped_ordered"] += d - c
                for event in ws[a:b]:
                    self.worker_only.append(event)
                    wparts.append((wb, event.begin))
                    wb = event.end
                for event in ps[c:d]:
                    pparts.append((pb, event.begin))
                    pb = event.end
                continue
            for we, pe in zip(ws[a:b], ps[c:d], strict=True):
                self.events["paired"] += 1
                self.gap(category, wparts + [(wb, we.begin)], pparts + [(pb, pe.begin)])
                wparts, pparts = [], []
                self.visit(we.children, pe.children, we.begin, we.end, pe.begin, pe.end, we.tag)
                wb, pb = we.end, pe.end
        self.gap(category, wparts + [(wb, wend)], pparts + [(pb, pend)])


def diagnostic_payload(capture, table):
    messages = capture.after[1]
    diagnostic = struct.Struct("<8q")
    rows = []
    for i in range(capture.before[table].length, capture.after[table].length):
        source, start, end, line, col, at, size, severity = capture.after[table].read(diagnostic, i)
        assert 0 <= at <= at + size <= messages.length
        text = messages.data[messages.offset + at:messages.offset + at + size]
        rows.append((source, start, end, line, col, severity, text.decode()))
    return rows


def compare_tuple_items(projection, p, wnode, pnode):
    w = projection.worker
    seen = set()
    while wnode >= 0 and pnode >= 0 and (wnode, pnode) not in seen:
        seen.add((wnode, pnode))
        a, b = w.row("nodes", NODE, wnode), p.row("nodes", NODE, pnode)
        if a[2:4] != b[2:4] or a[13] != b[13] or not 0 <= a[3] < w.shared["tokens"]:
            return False
        t = a[10] if a[10] < w.shared["types"] else projection.maps["types"].get(a[10])
        if t != b[10]:
            return False
        wnode, pnode = a[6], b[6]
    return wnode == pnode == -1


def return_type_imports(projection, aliases):
    """Use shared tuple argument types in a matched specialization's return."""
    w, p = projection.worker, replace(projection.ordered, after=projection.ordered.before)
    hints = []
    for alias in aliases:
        if not alias["already_ordered"]:
            continue
        wf = w.row("nodes", NODE, alias["worker_function"])
        pf = p.row("nodes", NODE, alias["ordered_function"])
        if wf[10] < 0 or pf[10] < 0:
            continue
        wtype = w.after[w.tables["types"]]
        ptype = p.after[p.tables["types"]]
        ws, ps = wtype.row(wf[10]), ptype.row(pf[10])
        wk, wid = struct.unpack_from("<2q", ws)
        pk, pid = struct.unpack_from("<2q", ps)
        if wk != pk or wk != 10 or wid < w.shared["types"] or wid in projection.maps["types"]:
            continue
        if pid < 0 or ws[16:24] != ps[16:24] or ws[40:] != ps[40:]:
            continue
        wt, pt = wtype.row(wid), ptype.row(pid)
        if struct.unpack_from("<q", wt)[0] != 13 or wt[:32] != pt[:32] or wt[40:] != pt[40:]:
            continue
        left, = struct.unpack_from("<q", wt, 32)
        right, = struct.unpack_from("<q", pt, 32)
        if not compare_tuple_items(projection, p, left, right):
            continue
        projection.pair("types", wid, pid)
        hints.append({"worker": wid, "ordered": pid, "original": alias["original"]})
    return hints


def summary(worker, ordered, imports, audit=None):
    assert worker.tables == ordered.tables and worker.shared == ordered.shared
    (wkeys, wby_fn), (pkeys, pby_fn) = spec_index(worker), spec_index(ordered)
    aliases, ambiguous, missing = specialization_pairs(worker, ordered, wkeys, pkeys)
    projection = Projection(worker, ordered, wby_fn, pby_fn)

    wfirst, pfirst = worker.events[0], ordered.events[0]
    wlast, plast = worker.events[-1], ordered.events[-1]
    projection.visit(worker.events, ordered.events, wfirst.begin, wlast.end, pfirst.begin, plast.end, 0)
    for alias in aliases:
        projection.pair("specializations", alias["worker_specialization"], alias["ordered_specialization"])
        projection.pair("nodes", alias["worker_function"], alias["ordered_function"])
        source = worker.row("nodes", NODE, alias["worker_function"])
        target = ordered.row("nodes", NODE, alias["ordered_function"])
        if source[11] >= 0 and target[11] >= 0:
            projection.pair("symbols", source[11], target[11])

    imported = {}
    shared_at_launch = worker.shared.copy()
    for domain, start, end, values in imports:
        if not values:
            continue
        assert end <= ordered.count(domain) or domain == "flow"
        # This is the common prefix of the accepted prepare packet.
        worker.shared[domain] = max(worker.shared[domain], start)
        used = 0
        for i, target in enumerate(values, start):
            if target < 0:
                continue
            assert domain == "flow" or target < ordered.count(domain)
            projection.pair(domain, i, target)
            used += 1
        imported[domain] = {"first": start, "span": len(values), "mapped": used}
    type_imports = return_type_imports(projection, aliases)
    if audit is not None:
        return audit(projection)
    mapped = {}
    for domain, mapping in projection.maps.items():
        if worker.tables[domain] < 0:
            continue
        dst = set(mapping.values()) - {None}
        start = ordered.count(domain)
        end = ordered.after[ordered.tables[domain]].length
        mapped[domain] = {"mapped": sum(start <= i < end for i in dst), "ordered_appended": end - start,
                          "conflicts": projection.conflicts[domain], "different_spans": projection.gaps[domain]}
    skipped = {"scopes": {}, "symbols": {}}
    omitted = []
    prior_instances = {row["worker_function"]: row["ordered_function"] for row in aliases
                       if row["already_ordered"]}
    entry_nodes = ordered.before[ordered.tables["nodes"]]
    for event in projection.worker_only:
        identity = shared_node_key(worker, event.exit, wby_fn)
        label = f"{event.tag}:{event.entry}:{event.exit}"
        mate = event.exit if identity[0] == "prefix" else prior_instances.get(event.exit, -1)
        checked = 0 <= mate < entry_nodes.length and bool(entry_nodes.read(NODE, mate)[1] & F_CHECKED)
        spans = {}
        for domain, rows in skipped.items():
            index = DOMAINS.index(domain)
            lo, hi = event.begin[index], event.end[index]
            if checked:
                for row in range(lo, hi):
                    assert row not in rows
                    rows[row] = label
            spans[domain] = [lo, hi]
        omitted.append({"label": label, "identity": identity, "ordered_function": mate,
                        "checked_at_entry": checked, **spans})
    return {"shared_at_launch": shared_at_launch, "matching_specializations": aliases,
            "ambiguous_specializations": ambiguous, "missing_specializations": missing,
            "events": projection.events, "worker_only_events": omitted,
            "raw_span_coverage": mapped, "accepted_imports": imported, "tuple_type_imports": type_imports,
            "first_span_differences": projection.first_differences,
            "effects_for_previously_checked_functions": dict(projection.omitted_effects),
            "node_audit": compare_nodes(worker, ordered, projection.maps),
            "inherited_audit": compare_inherited(worker, ordered, projection.maps, skipped),
            "table_audit": compare_tables(worker, ordered, projection.maps),
            "ordered_specialization_index": rebuild_specializations(worker, ordered, projection.maps),
            "diagnostics": [
                {"kind": kind, "worker": diagnostic_payload(worker, table),
                 "ordered": diagnostic_payload(ordered, table),
                 "equal": diagnostic_payload(worker, table) == diagnostic_payload(ordered, table)}
                for kind, table in (("errors", 11), ("warnings", 12))
            ]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    imports_path = args.prefix.with_suffix(".P.imports")
    imports = accepted_imports(imports_path) if imports_path.is_file() else ()
    print(json.dumps(summary(load(args.prefix, "W"), load(args.prefix, "P"), imports), indent=2))
