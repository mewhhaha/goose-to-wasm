"""Verify the frozen inputs and matched design, then summarize admitted rounds."""

from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "direct-wasm64"))
from baseline import FLAGS, MODULES, SOURCE


def read(name):
    return json.loads((HERE / name).read_bytes())


def summarize(name):
    d = read(name)
    assert d["source"] == SOURCE and d["flags"] == FLAGS
    assert d["wasm_sha256"] == MODULES["v2026.6-6"]
    assert d["compiler_sha256"] == read("epyc-1.json")["compiler_sha256"]
    assert d["compiler_sha256"]["production"] == read("bootstrap.json")["executable_sha256"]
    limit = min(2, len(d["affinity"]) / 8)
    assert d["other_cpus_limit"] == limit
    rows = []
    for trial in d["trials"]:
        builds = trial["builds"]
        assert set(builds) == {"marks", "stable", "production"}
        assert trial["accepted"] == all(r["other_cpus"] <= limit for r in builds.values())
        if trial["accepted"]:
            rows.append(builds)
    orders = Counter(tuple(r) for r in rows)
    n = len(rows)
    out = dict(cpu=d["cpu"], attempted=len(d["trials"]), accepted=n, planned=d["rounds"])
    if n == 0:
        return out
    for i in range(0, n - n % 6, 6):
        assert len({tuple(r) for r in rows[i : i + 6]}) == 6
    if n == d["rounds"]:
        assert len(orders) == 6 and set(orders.values()) == {n // 6}
    out["max_other"] = max(m["other_cpus"] for r in rows for m in r.values())
    for k in ("stable", "marks", "production"):
        stats = {metric: median(r[k][metric] for r in rows) for metric in rows[0][k]}
        stats["peak_mib"] = stats.pop("rss_kib") / 1024
        if k != "production":
            paired = sorted(100 * (1 - r["production"]["ms"] / r[k]["ms"]) for r in rows)
            stats.update(paired_saved_pct=median(paired), wins=sum(x > 0 for x in paired))
            if n == d["rounds"] and n in (30, 12):
                index = {30: 9, 12: 2}[n]
                stats["interval"] = [paired[index], paired[-1 - index]]
        out[k] = stats
    return out


if __name__ == "__main__":
    print(json.dumps({name: summarize(name) for name in sys.argv[1:]}, indent=2))
