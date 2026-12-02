"""Audit the remaining appended rows with the existing installer's field layout."""
from collections import Counter
import struct


SPECS = {
    # The retained row domains and reference offsets follow state_relocate in
    # the generated checkpoint installer. Index rows are rebuilt separately.
    "types": ((8, "types"), (24, "nodes"), (32, "nodes"), (48, "tokens"),
              (112, "types"), (128, "nodes"), (136, "nodes")),
    "symbols": ((0, "tokens"), (8, "types"), (16, "nodes"), (24, "scopes"),
                (48, "symbols"), (56, "nodes"), (80, "symbols"), (88, "symbols"),
                (96, "symbols"), (104, "nodes")),
    "specializations": ((0, "nodes"), (8, "symbols"), (16, "bindings"),
                        (40, "specializations"), (48, "specializations")),
    "bindings": ((0, "nodes"), (8, "types"), (16, "binding_work")),
    "frames": ((0, "nodes"), (8, "frames")),
    "edges": ((0, "nodes"), (8, "tokens"), (16, "frames")),
    "effects": ((0, "nodes"), (8, "symbols"), (24, "effects")),
    "returns": ((0, "nodes"), (16, "symbols"), (32, "returns")),
    "variables": ((0, "symbols"), (12, "types"), (20, "variables"), (28, "tokens"),
                  (36, "tokens"), (44, "symbols"), (52, "tokens"), (60, "flow"), (68, "flow")),
}


def compare_tables(worker, ordered, mappings):
    result = {}
    qword = struct.Struct("<q")
    for d, fields in SPECS.items():
        wtable = worker.after[worker.tables[d]]
        ptable = ordered.after[ordered.tables[d]]
        start = ordered.count(d)
        paired, exact = set(), set()
        missing, different = Counter(), Counter()
        samples = []
        for source, target in mappings[d].items():
            if target is None or not start <= target < ptable.length:
                continue
            paired.add(target)
            original = wtable.row(source)
            translated = bytearray(original)
            wanted = ptable.row(target)
            refs = fields
            if d == "types":
                kind, = qword.unpack_from(original)
                refs += ((104, "types" if kind in (8, 9) else "symbols"),)
            lost = []
            for offset, domain in refs:
                prior, = qword.unpack_from(original, offset)
                if prior < worker.shared[domain]:
                    continue
                value = mappings[domain].get(prior)
                if value is None:
                    missing[(offset, domain)] += 1
                    lost.append((offset, domain, prior, qword.unpack_from(wanted, offset)[0]))
                else:
                    qword.pack_into(translated, offset, value)
            if not lost and translated == wanted:
                exact.add(target)
                continue
            differing = [i for i, (a, b) in enumerate(zip(translated, wanted, strict=True)) if a != b]
            different.update(differing)
            if len(samples) < 3:
                samples.append({"worker": source, "ordered": target,
                                "unresolved": lost, "different_bytes": differing})
        result[d] = {"paired": len(paired), "exact_after_translation": len(exact),
                     "ordered_appended": ptable.length - start, "unresolved": {
                         f"{off}.{domain}": n for (off, domain), n in missing.most_common()},
                     "frequent_different_bytes": different.most_common(10), "samples": samples}
    return result


def rebuild_specializations(worker, ordered, mappings):
    """Append projected rows through the ordered specialization index rules."""
    record = struct.Struct("<qqqQQqq")
    head_and_tail = struct.Struct("<qq")
    index = struct.Struct("<i")
    table = ordered.tables["specializations"]
    wtable = worker.after[table]
    ptable = ordered.before[table]
    rows = [list(ptable.read(record, i)) for i in range(ptable.length)]
    heads = ordered.before[59]
    hash_before = ordered.before[60]
    buckets = [hash_before.read(index, i)[0] for i in range(hash_before.length)]
    projected = {}
    for source, target in mappings["specializations"].items():
        if target is None or target < ptable.length:
            continue
        row = list(wtable.read(record, source))
        for i, d in enumerate(("nodes", "symbols", "bindings")):
            if row[i] >= worker.shared[d]:
                row[i] = mappings[d][row[i]]
        assert target not in projected and not any(value is None for value in row)
        projected[target] = row
    if not projected or sorted(projected) != list(range(ptable.length, ptable.length + len(projected))):
        return {"error": "non-contiguous projected specialization order"}
    updates = {}
    for i, row in sorted(projected.items()):
        original = row[0]
        if original not in updates:
            first, tail = heads.read(head_and_tail, original) if original < heads.length else (-1, -1)
        else:
            first, tail = updates[original]
        if tail < 0:
            first = i
        else:
            rows[tail][5] = i
        updates[original] = first, i
        row[5] = -1
        rows.append(row)
        if len(buckets) <= len(rows) * 2:
            capacity = 1024
            while capacity <= len(rows) * 2:
                capacity *= 2
            buckets = [-1] * capacity
            for j, new in enumerate(rows):
                b = new[4] & (capacity - 1)
                new[6] = buckets[b]
                buckets[b] = j
        else:
            b = row[4] & (len(buckets) - 1)
            row[6] = buckets[b]
            buckets[b] = i

    after_rows = ordered.after[table]
    after_heads = ordered.after[59]
    after_hash = ordered.after[60]
    ordered_heads_size = max(heads.length, max(updates) + 1)

    # Check untouched inherited declaration rows in runs, then compare the
    # updates individually, including any newly allocated blank rows.
    first = 0
    exact_heads = after_heads.length == ordered_heads_size
    for original, value in sorted(updates.items()):
        at = min(original, heads.length)
        if at > first:
            early = heads.offset + first * heads.width
            late = after_heads.offset + first * after_heads.width
            size = (at - first) * heads.width
            exact_heads &= heads.data[early:early + size] == after_heads.data[late:late + size]
        if original >= heads.length:
            for i in range(max(first, heads.length), original):
                exact_heads &= after_heads.read(head_and_tail, i) == (-1, -1)
        exact_heads &= after_heads.read(head_and_tail, original) == value
        first = original + 1
    if first < heads.length:
        early = heads.offset + first * heads.width
        late = after_heads.offset + first * after_heads.width
        size = (heads.length - first) * heads.width
        exact_heads &= heads.data[early:early + size] == after_heads.data[late:late + size]

    return {"appended": len(projected), "rows": len(rows),
            "all_specializations_exact": after_rows.length == len(rows) and all(
                after_rows.read(record, i) == tuple(row) for i, row in enumerate(rows)),
            "all_declaration_heads_exact": exact_heads,
            "all_hash_buckets_exact": after_hash.length == len(buckets) and all(
                after_hash.read(index, i)[0] == value for i, value in enumerate(buckets))}
