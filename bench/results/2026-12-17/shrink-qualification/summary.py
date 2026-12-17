"""Summarize complete balanced blocks from the frozen Wasm64 comparisons."""
import itertools
import json
import random
from collections import Counter
from pathlib import Path
from statistics import median


def reductions(rows, old, new, metric):
    return [100 * (1 - row[new][metric] / row[old][metric]) for row in rows]


def interval(values, size):
    # Resample whole blocks to retain the counterbalanced order.
    blocks = [values[i:i + size] for i in range(0, len(values), size)]
    rng = random.Random(98)
    medians = sorted(median(itertools.chain.from_iterable(rng.choices(blocks, k=len(blocks))))
                     for _ in range(10000))
    return medians[250], medians[9749]


def summarize(path):
    run = json.loads(path.read_bytes())
    rows = [t["builds"] for t in run["trials"] if t["accepted"]]
    keys = list(run["compiler_sha256"])
    orders = list(itertools.permutations(keys))
    size = len(orders)
    assert len(rows) == run["rounds"]
    assert all(v["other_cpus"] <= run["other_cpus_limit"] for row in rows for v in row.values())
    for i in range(0, len(rows), size):
        assert Counter(map(tuple, rows[i:i + size])) == Counter(orders)
    print(path.name, run["cpu"], len(rows), "of", len(run["trials"]), "accepted")
    for key in keys:
        print(key, f"{median(row[key]['ms'] for row in rows):.3f} ms")
    for old, new in itertools.combinations(keys, 2):
        times = reductions(rows, old, new, "ms")
        cpu = reductions(rows, old, new, "cpu_ms")
        lo, hi = interval(times, size)
        print(f"{old} to {new}   wall {median(times):+.2f}% [{lo:+.2f}, {hi:+.2f}]"
              f"   CPU {median(cpu):+.2f}%   {sum(t > 0 for t in times)}/{len(times)} faster")


if __name__ == "__main__":
    for sample in sorted(Path(__file__).parent.glob("*-[0-9].json")):
        summarize(sample)
