"""Rebase checker indexes onto the coordinator's entry state."""
from collections import Counter
import struct

from capture import changed_rows
from payload import I32, QWORD, map_id, translate, translate_prefix_record


LIST = struct.Struct("<qqi")
EFFECT = struct.Struct("<4q")
RETURN = struct.Struct("<5q")
UWORD = struct.Struct("<Q")


def verify_sparse(before, after, record, updates, default, size):
    """Compare sparse changes as well as the expected initialized tail."""
    exact = 0
    wrong = []
    actual = {index: record.unpack(row) for index, _, row in changed_rows(before, after)}
    actual.update((index, record.unpack(after.row(index))) for index in range(before.length, after.length)
                  if after.row(index) != record.pack(*default))
    projected = {i: row for i, row in updates.items()
                 if row != (before.read(record, i) if i < before.length else default)}
    for index in set(actual) | set(projected):
        old = before.read(record, index) if index < before.length else default
        predicted, expected = projected.get(index, old), actual.get(index, old)
        if expected == predicted:
            exact += 1
        elif len(wrong) < 8:
            wrong.append([index, predicted, expected])
    return {"size": size, "ordered_size": after.length, "predicted_updates": len(projected),
            "ordered_updates": len(actual), "matching_updates": exact,
            "exact": size == after.length and projected == actual, "samples": sorted(wrong)}


def changed_or_new(before, after, record, default):
    yield from ((index, record.unpack(row)) for index, _, row in changed_rows(before, after))
    for index in range(before.length, after.length):
        value = after.read(record, index)
        if value != default:
            yield index, value


def project_indexes(projection):
    w, p = projection.worker, projection.ordered
    report = {}
    definitions = (
        ("variable_lookup", 32, QWORD, "symbols", 0, "variables", -1),
        ("root_nodes", 34, I32, "nodes", 0, "roots", -1),
        ("root_symbols", 35, I32, "symbols", 9, "roots", -1),
        ("syntax_lookup", 47, I32, "nodes", 0, "syntax", -1),
        ("reparse_body_tokens", 49, I32, "nodes", 0, "tokens", -1),
        ("node_nonnegative", 55, QWORD, "nodes", 0, "symbols", -2),
    )
    for name, table, record, key_domain, bias, value_domain, initial in definitions:
        wb, wa = w.before[table], w.after[table]
        pb, pa = p.before[table], p.after[table]
        updates, missing = {}, Counter()
        for source, (value,) in changed_or_new(wb, wa, record, (initial,)):
            dst = map_id(projection, key_domain, source - bias)
            canonical = map_id(projection, value_domain, value)
            if dst is None or canonical is None:
                missing["key" if dst is None else "value"] += 1
                continue
            updates[dst + bias] = (canonical,)
        size = max(pb.length, max(updates, default=-1) + 1)
        if name == "syntax_lookup" and wa.length > wb.length:
            # Records are indexed by node ID, and syntax capture grows the
            # index to the node count even if the last slots are empty.
            last = map_id(projection, "nodes", wa.length - 1)
            if last is not None:
                size = max(size, last + 1)
        report[name] = verify_sparse(pb, pa, record, updates, (initial,), size) | {"unmapped": dict(missing)}
    return report


def projected_effect_rows(projection, domain, record, field, root):
    w, p = projection.worker, projection.ordered
    start = p.count(domain)
    data = []
    for src, dst in projection.maps[domain].items():
        if dst is None or dst < start:
            continue
        row = list(w.row(domain, record, src))
        row[0] = map_id(projection, "nodes", row[0])
        row[root] = map_id(projection, "symbols", row[root])
        row[field] = map_id(projection, domain, row[field])
        assert all(value is not None for value in row)
        data.append((dst, row))
    data.sort(key=lambda pair: pair[0])
    assert [i for i, _ in data] == list(range(start, start + len(data)))
    return {i: row for i, row in data}


def replay_effect_indexes(projection):
    p = projection.ordered
    report = {}
    for domain, table, record, next_slot, root in (
        ("effects", 37, EFFECT, 3, 1),
        ("returns", 57, RETURN, 4, 2),
    ):
        default = (-1, -1, 0)
        before, after = p.before[table], p.after[table]
        rows = projected_effect_rows(projection, domain, record, next_slot, root)
        lists = {}
        for i, row in rows.items():
            owner = row[0]
            current = lists.get(owner)
            if current is None:
                current = before.read(LIST, owner) if owner < before.length else default
            head, tail, count = current
            lists[owner] = i if head < 0 else head, i, count + (domain == "effects")
        size = max(before.length, max(lists, default=-1) + 1)
        report[domain] = verify_sparse(before, after, LIST, lists, default, size)
        if domain != "effects":
            continue
        report["hash"] = live_effect_keys(p, lists, rows)
    return report


def live_effect_keys(ordered, lists, effects):
    """Match the meaningful keys of the earlier installer's active-only rehash."""
    p = ordered
    frames = p.before[p.tables["frames"]]
    active = set()
    path = p.context["entry"]["path"]
    while path >= 0:
        owner, parent = frames.read(struct.Struct("<qq"), path)
        assert parent < path
        active.add(owner)
        path = parent

    def key(owner, root, kind):
        return (owner << 34) | (root << 4) | (kind + 1)

    before_lists = p.before[37]
    before_effects = p.before[p.tables["effects"]]
    projected = set()
    for owner in active:
        entries = lists.get(owner)
        if entries is None and owner < before_lists.length:
            entries = before_lists.read(LIST, owner)
        if entries is None or entries[2] <= 16:
            continue
        row, _, count = entries
        for _ in range(count):
            item = effects[row] if row in effects else before_effects.read(EFFECT, row)
            function, root, kind, row = item
            assert function == owner
            projected.add(key(function, root, kind))
        assert row == -1

    table = p.after[38]
    serial = {entry for i in range(table.length) if (entry := table.read(UWORD, i)[0]) > 15}
    need = {entry for entry in serial if entry >> 34 in active}
    return {"entry_active_functions": sorted(active), "ordered_retained_keys": len(serial),
            "projected_required": len(projected), "ordered_required": len(need),
            "matching_required": len(projected & need), "active_keys_exact": projected == need}


def replay_extra_indexes(projection):
    """Reuse the inherited lookup arrays and index the relocated extra rows."""
    w, p = projection.worker, projection.ordered
    wb = w.after[w.tables["extras"]]
    direct, hashed = p.before[7], p.before[6]
    size = hashed.length
    assert size > 0 and not size & (size - 1)
    direct_edits, hashed_edits = {}, {}
    tail = sorted((j, i) for i, j in projection.maps["extras"].items()
                  if j is not None and j >= p.count("extras"))
    for j, i in tail:
        row, missing = translate(projection, "extras", wb.row(i))
        assert not missing
        node, = I32.unpack_from(row)
        if node >= 0:
            previous = direct.read(I32, node)[0] if node < direct.length else 0
            assert not previous and node not in direct_edits
            direct_edits[node] = (j + 1,)
            continue
        key = (node * 11400714819323198485) & ((1 << 64) - 1)
        slot = (key ^ (key >> 32)) & (size - 1)
        for _ in range(size):
            if slot not in hashed_edits and hashed.read(I32, slot)[0] == 0:
                hashed_edits[slot] = (j + 1,)
                break
            slot = (slot + 1) & (size - 1)
        else:
            raise ValueError("Extra index no longer fits the inherited capacity")
    return {"direct": verify_sparse(direct, p.after[7], I32, direct_edits, (0,),
                                    max(direct.length, max(direct_edits, default=-1) + 1)),
            "hashed": verify_sparse(hashed, p.after[6], I32, hashed_edits, (0,), size)}


def replay_type_indexes(projection, updated):
    """Rebuild the ascending type-ID chains from projected type rows."""
    w, p = projection.worker, projection.ordered
    link = struct.Struct("<qq")
    size = p.before[15].length
    partial = p.before[16].length
    assert size > 0 and not size & (size - 1)
    wtypes, ptypes = w.after[w.tables["types"]], p.before[p.tables["types"]]
    new = {}
    for i, j in projection.maps["types"].items():
        if j is None or j < ptypes.length or i >= w.after[16].length:
            continue
        row, missing = translate_prefix_record(projection, "types", wtypes.row(i))
        assert not missing and j not in new
        new[j] = row
    count = max(partial, max(new, default=partial - 1) + 1)
    buckets = [[-1, -1] for _ in range(size)]
    links = []
    for i in range(count):
        raw = new[i] if i >= ptypes.length else updated.get(i, ptypes.row(i))
        kind, element, length, decl, _, flags = struct.unpack_from("<6q", raw)
        digest = 1469598103934665603
        for key in (kind, element, length, flags, -1 if kind == 5 else decl):
            digest = ((digest ^ key) * 1099511628211) & ((1 << 64) - 1)
            digest ^= digest >> 29
        digest >>= 1
        bucket = buckets[digest & (size - 1)]
        if bucket[1] >= 0:
            links[bucket[1]][0] = i
        else:
            bucket[0] = i
        bucket[1] = i
        links.append([-1, digest])

    persisted = p.after[16]
    ordered_buckets = p.after[15]
    return {"links": count, "links_exact": count == persisted.length and all(
                persisted.read(link, i) == tuple(row) for i, row in enumerate(links)),
            "buckets": size, "buckets_exact": size == ordered_buckets.length and all(
                ordered_buckets.read(link, i) == tuple(row) for i, row in enumerate(buckets))}
