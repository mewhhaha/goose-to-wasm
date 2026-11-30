"""Verify an ordered type ID map from the rendered allocation audit."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    source = json.loads(args.audit.read_text())
    row, = source["rows"]
    early, ordered, predecessor = (row["types"][str(role)] for role in (3, 4, 5))
    prefix_types = row["phases"]["predecessor"]["before"]["types"]
    shared = defaultdict(list)
    for index, *shape in predecessor:
        shared[tuple(shape)].append(index)
    deduplicated = Counter(tuple(x) for x in row["only_early_types"])
    types = []
    take = iter(ordered)
    local, reused = 0, 0
    for index, *shape in early:
        key = tuple(shape)
        if deduplicated[key]:
            kind, flags, _, _, _ = shape
            assert kind == 6 and flags == 4 and len(shared[key]) == 1
            canonical, = shared[key]
            assert prefix_types <= canonical < ordered[0][0]
            deduplicated[key] -= 1
            reused += 1
            category = "predecessor"
        else:
            canonical, *expected = next(take)
            assert shape == expected, (shape, expected)
            local += 1
            category = "ordered"
        types.append({"worker": index, "canonical": canonical, "category": category, "shape": shape})
    assert next(take, None) is None and not +deduplicated
    assert len({item["canonical"] for item in types}) == len(types)
    assert row["rendered_specialization_order_equal"]
    output = dict(binary=source["binary"], local=local, reused=reused, types=types,
                  matching_specialization_descriptors=len(row["specs"]["3"]))
    args.out.write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
