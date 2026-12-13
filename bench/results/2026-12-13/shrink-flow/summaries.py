"""Compare lifetime summaries from two instrumented self-builds."""

from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys


def read(path):
    frames, roots, entries = {}, {}, []
    for line in path.read_text().splitlines():
        if line[:2] not in ("F ", "R ", "S ", "X "):
            continue
        row = tuple(map(int, line.split()[1:]))
        if line[0] == "F":
            frames[row[0]] = row[1:]
        elif line[0] == "R":
            roots[row[0]] = row[1:]
        elif line[0] == "S":
            entries.append((row[:-1], row[-1], []))
        elif line[0] == "X":
            entries[-1][-1].append(row)

    @lru_cache(maxsize=None)
    def root(index):
        if index < 0:
            return (-1,)
        r = roots[index]
        # Descendant classes receive their index in order of discovery.
        # Identify them by the parent and the full path of fields instead.
        return (*r[:7], -2 if r[8] >= 0 else r[7], root(r[8]), *r[9:])

    def canonical(v):
        return (v[0], root(v[1]), root(v[2]), *v[3:])

    def redundant(v, values):
        group, r, origin, exact, byte, slot, target, component, bound = v
        if group > 1 or r[0] < 0 or r[1] or r[5] >= 0 or origin != (-1,):
            return False
        if not exact or component != -1 or bound:
            return False
        # A matching any-global place already includes this named global.
        return any(
            t == group and g[0] < 0 and not g[1] and g[5] < 0 and src == origin
            and not precise and rest == list(v[4:])
            for t, g, src, precise, *rest in values
        )

    records, sites = Counter(), defaultdict(list)
    plain = Counter()
    for key, site, raw in entries:
        values = tuple(sorted(canonical(v) for v in raw))
        plain[key, values] += 1
        record = key, tuple(v for v in values if not redundant(v, values))
        records[record] += 1
        sites[record].append(site)
    stats = dict(
        frames=len(frames), roots=len(roots), effects=len(entries),
        kinds=Counter(k[1] for k, _, _ in entries),
        alternatives=Counter(v[0] for _, _, row in entries for v in row),
        sha256=hashlib.sha256(repr(sorted(records.items())).encode()).hexdigest(),
    )
    return stats, frames, plain, records, sites


def compare(before, after):
    left, a, u, b, c = read(before)
    right, x, v, y, z = read(after)
    return dict(
        before=left, after=right,
        frames_changed=sum(a.get(k) != x.get(k) for k in a.keys() | x.keys()),
        raw_only_before=sum((u - v).values()), raw_only_after=sum((v - u).values()),
        only_before=sum((b - y).values()), only_after=sum((y - b).values()),
        site_changes=sum(sorted(c[k]) != sorted(z[k]) for k in c if k in z),
    )


if __name__ == "__main__":
    result = compare(*map(Path, sys.argv[1:]))
    print(json.dumps(result, indent=2))
    assert not any(result[k] for k in ("frames_changed", "only_before", "only_after"))
