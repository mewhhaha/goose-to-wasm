"""Verify matching inputs, compiler identities, load gates and balanced launch orders."""

import json
import sys
from itertools import permutations
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "direct-wasm64"))
from baseline import FLAGS, MODULES, SOURCE


def read(name):
    return json.loads((HERE / name).read_bytes())


def summary(name):
    data = read(name + ".json")
    hosted = name.startswith(("archive-", "source-"))
    ref = read(
        name + "-upstream.json" if hosted else "../compiler-pages/ryzen-upstream.json"
    )
    assert ref["accepted"] and ref["source"] == SOURCE
    assert (
        ref["goose_sha256"]
        == "cd1e768d7ebc2c3ccac7e636a88f3946912de596240028be25c4637275487ade"
    )
    assert (
        ref["rebuilt_sha256"]
        == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    )
    for key in ("source", "host", "cpu", "affinity", "other_cpus_limit"):
        assert data[key] == ref[key], key
    assert data["flags"] == FLAGS and data["wasm_sha256"] == MODULES["v2026.6-6"]
    limit = data["other_cpus_limit"]
    assert limit == min(2, len(data["affinity"]) / 8)
    assert max(ref["preflight"], ref["other_cpus"]) <= limit
    compilers = data["compiler_sha256"]
    if name == "fresh":
        assert compilers["s97"] == read("base-boot.json")["executable_sha256"]
    if "base" in compilers:
        assert compilers["base"] == read("base-boot.json")["executable_sha256"]
    if "nodes" in compilers:
        assert compilers["nodes"] == read("nodes-boot.json")["executable_sha256"]
    if name.startswith("source-"):
        assert compilers == read("first.json")["compiler_sha256"]
    if name.startswith("archive-"):
        assert (
            compilers["s96"]
            == "f65bef201727a379a95eb439c334cb3e4b6fa7a75500a83fc0231bc13ffa9262"
        )
    if name.startswith("archive-") or name == "package":
        k = "packaged" if name == "package" else "s97"
        assert (
            compilers[k]
            == "9b616e895815bbc798beecb98764c501e5975e30a213f13d6e9097c60e2a7ce1"
        )
    orders = set(permutations(compilers))
    rows = []
    for trial in data["trials"]:
        builds = trial["builds"]
        assert set(builds) == set(compilers)
        assert trial["accepted"] == all(
            b["other_cpus"] <= limit for b in builds.values()
        )
        if trial["accepted"]:
            rows.append(builds)
    n = len(rows)
    out = {
        "cpu": data["cpu"],
        "accepted": n,
        "attempts": len(data["trials"]),
        "planned": data["rounds"],
    }
    if n != data["rounds"]:
        return out
    for i in range(0, n, len(orders)):
        assert {tuple(row) for row in rows[i : i + len(orders)]} == orders
    control = next(iter(compilers))
    out["upstream_seconds"] = ref["wall"]
    for k in compilers:
        stats = {field: median(r[k][field] for r in rows) for field in rows[0][k]}
        stats["speedup"] = 1000 * ref["wall"] / stats["ms"]
        stats["at_target"] = sum(r[k]["ms"] <= ref["wall"] for r in rows)
        stats["rss_mib"] = stats.pop("rss_kib") / 1024
        if k != control:
            saved = sorted(100 * (1 - r[k]["ms"] / r[control]["ms"]) for r in rows)
            stats.update(saved_percent=median(saved), wins=sum(x > 0 for x in saved))
            if n in (12, 30):
                idx = {12: 2, 30: 9}[n]
                stats["interval_percent"] = [saved[idx], saved[-1 - idx]]
        out[k] = stats
    return out


if __name__ == "__main__":
    print(json.dumps({name: summary(name) for name in sys.argv[1:]}, indent=2))
