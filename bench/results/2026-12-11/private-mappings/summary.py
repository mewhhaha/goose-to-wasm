"""Summarize paired rounds. Use the same input directory as measure.py."""
import json
from statistics import median
from pathlib import Path
import sys
from guest import HERE


def summarize(path):
    rounds = json.loads(path.read_text())["rounds"]
    print("case        wall   engine lifetime emit    cpu    RSS MiB  speedup  wins")
    for case in rounds[0]:
        if case == "load":
            continue
        def mid(k):
            return median(row[case][k] for row in rounds)
        ratio = [row["stock"]["wall"] / row[case]["wall"] for row in rounds]
        print(f"{case:10s}", *(f"{mid(k):6.3f}" for k in ("wall", "engine", "lifetime", "backend", "cpu")),
              f"{mid('rss_kib')/1024:8.1f} {median(ratio):7.3f} {sum(v>1 for v in ratio):5d}")
    if "map4" in rounds[0]:
        ready = median(row["map4"]["waves"][-1]["ready_us"] for row in rounds) / 1000
        copied = median(row["copy4"]["ready_ms"] for row in rounds)
        print(f"Four workers ready in {ready:.3f} ms vs {copied:.1f} ms with copying")
    print("Load averages", [round(r["load"], 1) for r in rounds])


if __name__ == "__main__":
    summarize(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results.json")
