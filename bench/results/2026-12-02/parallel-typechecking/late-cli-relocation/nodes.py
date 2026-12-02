"""Audit typed node rows after applying the proposed ID projection."""
from collections import Counter

from capture import NODE, changed_rows


NAMES = ("integer", "flags", "kind", "token", "first", "last", "next", "left", "right",
         "third", "type", "symbol", "scope", "aux")
REFERENCE = (None, None, None, "tokens", "nodes", "nodes", "nodes", "nodes", "nodes",
             "nodes", "types", "symbols", "scopes", "nodes")


def domains(capture, row):
    integer, flags, kind, _, _, _, _, _, right, _, type_id, symbol, scope, aux = row
    refs = list(REFERENCE)
    if kind in (17, 38) and aux >= 0:
        refs[0] = "tokens"
    if kind == 17 and aux == 1 and not flags and type_id < 0 and scope >= 0:
        refs[12] = "tokens"
    if kind in (18, 19, 30, 32, 43):
        refs[13] = "types"
    if kind in (34, 35):
        refs[11] = "nodes"
    elif 0 <= symbol < capture.after[capture.tables["nodes"]].length and kind in (17, 21, 26, 48, 57):
        target = capture.row("nodes", NODE, symbol)
        if target[2] == 6 and (kind in (21, 57) or (kind == 48 and scope < 0 and right >= 0)):
            refs[11] = "nodes"
        if target[2] == 8 and (kind == 26 or (
            kind == 17 and flags & 256 and integer == target[0] and type_id >= 0
            and int.from_bytes(capture.after[capture.tables["types"]].row(type_id)[:8], "little") == 9
        )):
            refs[11] = "nodes"
    return refs


def compare_nodes(worker, ordered, mappings):
    start = ordered.count("nodes")
    end = ordered.after[ordered.tables["nodes"]].length
    paired, exact = set(), set()
    lost, drift = Counter(), Counter()
    samples = []
    for src, dst in mappings["nodes"].items():
        if dst is None or not start <= dst < end:
            continue
        paired.add(dst)
        wrow = worker.row("nodes", NODE, src)
        prow = ordered.row("nodes", NODE, dst)
        different = []
        refs = domains(worker, wrow)
        for i, (domain, old, target) in enumerate(zip(refs, wrow, prow, strict=True)):
            if domain and old >= worker.shared[domain]:
                value = mappings[domain].get(old)
                if value is None:
                    lost[(NAMES[i], domain)] += 1
                    different.append({"field": NAMES[i], "domain": domain, "worker": old,
                                      "ordered": target, "reason": "unmapped"})
                    continue
            else:
                value = old
            if value != target:
                drift[NAMES[i]] += 1
                different.append({"field": NAMES[i], "domain": domain, "worker": old,
                                  "ordered": target, "projected": value, "reason": "different"})
        if not different:
            exact.add(dst)
        elif len(samples) < 12:
            samples.append({"worker_node": src, "ordered_node": dst, "differences": different})
    return {"paired": len(paired), "exact_after_translation": len(exact), "ordered_appended": end - start,
            "unresolved": {f"{field}.{domain}": n for (field, domain), n in lost.most_common()},
            "different_fields": dict(drift.most_common()), "samples": samples}


def translate_row(capture, row, mappings):
    return tuple(
        mappings[domain].get(value) if domain and value >= capture.shared[domain] else value
        for domain, value in zip(domains(capture, row), row, strict=True)
    )


def compare_inherited(worker, ordered, mappings, skipped):
    wn = worker.tables["nodes"]
    pn = ordered.tables["nodes"]
    ordered_changes = {
        index for index, _, _ in changed_rows(ordered.before[pn], ordered.after[pn])
    }
    projected_changes, exact = set(), set()
    outcomes = Counter()
    skip_reasons = Counter()
    examples = []
    unmatched_ordered = []
    for src, a, b in changed_rows(worker.before[wn], worker.after[wn]):
        dst = src if src < worker.shared["nodes"] else mappings["nodes"].get(src)
        if dst is None or dst >= ordered.before[pn].length:
            outcomes["unmapped_row"] += 1
            continue
        if dst in projected_changes:
            outcomes["repeated_target"] += 1
            continue
        projected_changes.add(dst)
        w_before, w_after = NODE.unpack(a), NODE.unpack(b)
        owner = skipped["scopes"].get(w_after[12])
        if owner is None and w_before[11] != w_after[11] and domains(worker, w_after)[11] == "symbols":
            owner = skipped["symbols"].get(w_after[11])
        projected_before = translate_row(worker, w_before, mappings)
        projected_after = translate_row(worker, w_after, mappings)
        p_before, p_after = ordered.before[pn].read(NODE, dst), ordered.after[pn].read(NODE, dst)
        result = list(p_before)
        failures = set()
        for index, (old, new) in enumerate(zip(w_before, w_after, strict=True)):
            if old == new:
                continue
            expected = projected_before[index]
            # The parser stores a namespace token in the scope slot until
            # checking. A value outside both scope arrays and inside the
            # common token range can be guarded as an unchanged token.
            if (index == 12 and old == p_before[index]
                and max(worker.count("scopes"), ordered.count("scopes")) <= old < worker.shared["tokens"]):
                expected = old
            if projected_after[index] is None or (expected is None and projected_after[index] != p_before[index]):
                failures.add("unresolved")
            elif projected_after[index] != p_before[index] and expected != p_before[index]:
                failures.add("entry_mismatch")
            result[index] = projected_after[index]
        if owner is not None and "unresolved" in failures:
            # These writes refer to a private allocation of a matched
            # predecessor body. Keep the receiver's inherited row.
            skip_reasons[owner] += 1
            if p_before != p_after:
                outcomes["skipped_ordered_patch"] += 1
            continue
        if tuple(result) != p_after:
            failures.add("exit_mismatch")
        if failures:
            sample = unmatched_ordered if dst in ordered_changes else examples
            context = "changed" if dst in ordered_changes else "unchanged"
            outcomes.update(f"{context}:{failure}" for failure in failures)
            if len(sample) < 10:
                sample.append({"worker": src, "ordered": dst, "failures": sorted(failures),
                                 "changed_fields": [name for name, old, new in zip(NAMES, w_before, w_after)
                                                    if old != new],
                                 "different_fields": [name for name, actual, expected in zip(NAMES, result, p_after)
                                                      if actual != expected]})
        elif dst in ordered_changes:
            exact.add(dst)
        else:
            outcomes["redundant"] += 1
    return {"ordered_changed": len(ordered_changes), "exact_patches": len(exact),
            "ordered_rows_without_worker_patch": len(ordered_changes - projected_changes),
            "other_outcomes": dict(outcomes), "excluded_by_event": dict(skip_reasons),
            "worker_only_samples": examples,
            "unmatched_ordered_samples": unmatched_ordered}
