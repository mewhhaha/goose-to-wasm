#!/usr/bin/env python3
"""Replay CLI name and dependency state from the ordered caller."""
import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import json
from pathlib import Path
import struct
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "late-cli-relocation"))
from capture import NODE, SYMBOL, accepted_imports, load
from indexes import project_indexes, replay_effect_indexes, replay_extra_indexes, replay_type_indexes
from payload import compare_appends, compare_prefix_mutations, table_changes
from project import F_CHECKED, summary


I32 = struct.Struct("<i")
EDGE = struct.Struct("<3q")
FRAME = struct.Struct("<2q")
MASK64 = (1 << 64) - 1
N_TYPE_PARAM = 42


def resolve(projection, domain, value):
    if value < projection.worker.shared[domain]:
        return value
    return projection.maps[domain].get(value)


def appended_pairs(projection, domain):
    start = projection.ordered.count(domain)
    pairs = ((s, t) for s, t in projection.maps[domain].items() if t is not None and t >= start)
    return sorted(pairs, key=lambda pair: pair[1])


def name_bucket(key, scope, cap):
    code = ((key * 11400714819323198485) ^ (scope * 14029467366897019727)) & MASK64
    return (code ^ (code >> 31)) & (cap - 1)


def vector(table):
    assert table.width == I32.size
    return [table.read(I32, i)[0] for i in range(table.length)]


def replay_names(projection):
    w, p = projection.worker, projection.ordered
    buckets = vector(p.before[39])
    scopes = vector(p.before[40])
    keys = vector(p.before[41])
    linked = vector(p.before[42])
    prior = p.before[10]
    link_next = {}
    seen = set(linked)
    used = Counter()
    for i in range(w.before[42].length, w.after[42].length):
        source, = w.after[42].read(I32, i)
        dest = resolve(projection, "symbols", source)
        if dest is None or dest in seen:
            used["omitted"] += 1
            continue
        scope = resolve(projection, "scopes", w.after[40].read(I32, source)[0])
        key, = w.after[41].read(I32, source)
        assert scope is not None and scope >= 0
        if len(scopes) <= dest:
            scopes.extend([-1] * (dest + 1 - len(scopes)))
            keys.extend([0] * (dest + 1 - len(keys)))
        scopes[dest], keys[dest] = scope, key
        if len(buckets) <= len(linked) + 1:
            cap = 64
            while cap <= len(linked) + 1:
                cap *= 2
            buckets = [-1] * cap
            for old in linked:
                b = name_bucket(keys[old], scopes[old], cap)
                link_next[old], buckets[b] = buckets[b], old
        b = name_bucket(key, scope, len(buckets))
        link_next[dest], buckets[b] = buckets[b], dest
        linked.append(dest)
        seen.add(dest)
    names = {"buckets": (39, buckets), "scopes": (40, scopes), "hashes": (41, keys), "linked": (42, linked)}
    index = {name: {"length": len(values), "ordered": p.after[table].length,
                    "exact": values == vector(p.after[table])}
             for name, (table, values) in names.items()}
    offsets = {0: "tokens", 1: "types", 2: "nodes", 3: "scopes", 6: "symbols",
               7: "nodes", 10: "symbols", 12: "symbols", 13: "nodes"}
    entry_owner = w.context.get("entry", {}).get("owner")
    exact, different = 0, []
    for source, dest in appended_pairs(projection, "symbols"):
        row = list(w.after[10].read(SYMBOL, source))
        old_owner = row[7]
        for field, dom in offsets.items():
            row[field] = resolve(projection, dom, row[field])
        if (p.context and old_owner == entry_owner and row[3] == p.count("scopes")
            and w.row("nodes", NODE, w.after[10].read(SYMBOL, source)[2])[2] == N_TYPE_PARAM):
            row[7] = p.context["entry"]["owner"]
        row[11] = link_next.get(dest, row[11])
        want = p.after[10].read(SYMBOL, dest)
        if tuple(row) == want:
            exact += 1
        else:
            different.append([source, dest, [[i, a, b] for i, (a, b) in enumerate(zip(row, want, strict=True))
                                              if a != b]])
    return {"entry_scope": p.context.get("entry", {}).get("scope"),
            "index": index, "nodes_with_name_links": len(link_next),
            "inherited_links_exact": all(
                p.after[10].read(SYMBOL, i)[11] == link_next.get(i, prior.read(SYMBOL, i)[11])
                for i in range(prior.length)),
            "appended_exact": exact, "symbol_differences": different[:15], "omitted_links": used["omitted"]}


def replay_frames(projection):
    w, p = projection.worker, projection.ordered
    wstart, pstart = w.count("frames"), p.count("frames")
    source = w.after[w.tables["frames"]]
    target = p.after[p.tables["frames"]]
    distinct = Counter()
    for i, j in appended_pairs(projection, "frames"):
        function, parent = source.read(FRAME, i)
        if i == wstart and j == pstart:
            assert function == w.events[0].exit and parent == w.context["entry"]["path"]
            parent = p.context["entry"]["path"]
        else:
            parent = resolve(projection, "frames", parent)
        actual = resolve(projection, "nodes", function), parent
        distinct["exact" if actual == target.read(FRAME, j) else "different"] += 1
    return {"ordered_appended": target.length - pstart, **distinct}


def context_changes(projection):
    w, p = projection.worker, projection.ordered
    return {
        label: {**side.context, "flow_delta": side.context["exit"]["flow"] - side.context["entry"]["flow"],
                "expansion_delta": side.context["exit"]["expansion"] - side.context["entry"]["expansion"]}
        for label, side in (("ordered", p), ("worker", w))
    }


def replay_edges(projection):
    w, p = projection.worker, projection.ordered
    wstart, pstart = w.count("edges"), p.count("edges")
    pfirst = p.count("frames")
    prior = p.before[p.tables["nodes"]]
    source = w.after[w.tables["edges"]]
    insert = defaultdict(list)

    def keep(frame):
        return frame is not None and frame >= pfirst

    for _, _, target, token, frame, begin, end, _ in w.calls:
        mapped_frame = resolve(projection, "frames", frame)
        if not keep(mapped_frame):
            continue
        fn = resolve(projection, "nodes", target)
        if fn is None or not 0 <= fn < prior.length or not prior.read(NODE, fn)[1] & F_CHECKED:
            continue
        assert wstart <= begin <= end <= source.length
        if any(source.read(EDGE, i) == (target, token, frame) for i in range(begin, end)):
            continue
        insert[begin].append((fn, resolve(projection, "tokens", token), mapped_frame))

    projected = []
    omitted = 0
    for i in range(wstart, source.length + 1):
        projected.extend(insert[i])
        if i == source.length:
            break
        fn, key, frame = source.read(EDGE, i)
        resolved = resolve(projection, "frames", frame)
        if not keep(resolved):
            omitted += 1
            continue
        projected.append((resolve(projection, "nodes", fn), resolve(projection, "tokens", key), resolved))

    target = p.after[p.tables["edges"]]
    expected = [target.read(EDGE, i) for i in range(pstart, target.length)]
    changes = SequenceMatcher(None, projected, expected, autojunk=False).get_opcodes()
    different = [{"worker": [a, b], "ordered": [c, d], "kind": tag,
                  "projected_preview": projected[a:min(b, a + 3)],
                  "ordinary_preview": expected[c:min(d, c + 3)]}
                 for tag, a, b, c, d in changes if tag != "equal"]
    return {"projected": len(projected), "ordered": len(expected), "inserted": sum(map(len, insert.values())),
            "omitted": omitted, "exact_in_order": sum(b-a for tag, a, b, _, _ in changes if tag == "equal"),
            "different_intervals": len(different), "examples": different[:25]}


def compare_token_columns(projection):
    w, p = projection.worker, projection.ordered
    record = struct.Struct("<ii")
    prediction = []
    for i in range(w.before[9].length, w.after[9].length):
        token, column = w.after[9].read(record, i)
        prediction.append((resolve(projection, "tokens", token), column))
    expected = [p.after[9].read(record, i) for i in range(p.before[9].length, p.after[9].length)]
    return {"rows": len(prediction), "ordered_rows": len(expected), "exact": prediction == expected}


def compare_reparsed(projection):
    """The detached parser builds a separate namespace for its cached rows."""
    w, p = projection.worker, projection.ordered
    result = {}
    for table, name in ((50, "body_index"), (51, "syntax_nodes")):
        a, b = w.after[table], p.after[table]
        assert w.before[table].length == p.before[table].length == 0
        length = a.width * a.length
        exact = (a.width, a.length) == (b.width, b.length) and (
            a.data[a.offset:a.offset + length] == b.data[b.offset:b.offset + length]
        )
        result[name] = {"rows": a.length, "ordered_rows": b.length, "exact": exact}
    return result


def audit(projection, source_text):
    result = {"context": context_changes(projection), "names": replay_names(projection),
              "need_frames": replay_frames(projection), "need_edges": replay_edges(projection)}
    if source_text is not None:
        result["appends"] = compare_appends(projection)
        updated = {}
        result["mutations"] = compare_prefix_mutations(projection, updated)
        result["extra_indexes"] = replay_extra_indexes(projection)
        result["type_indexes"] = replay_type_indexes(projection, updated["types"])
        result["indexes"] = project_indexes(projection)
        result["effect_indexes"] = replay_effect_indexes(projection)
        result["table_changes"] = table_changes(projection, source_text)
        result["reparsed"] = compare_reparsed(projection)
        result["token_columns"] = compare_token_columns(projection)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    w, p = load(args.prefix, "W"), load(args.prefix, "P")
    imports = accepted_imports(args.prefix.with_suffix(".P.imports"))
    source = args.source.read_text() if args.source else None
    result = summary(w, p, imports, lambda projection: audit(projection, source))
    print(json.dumps(result, indent=2))
