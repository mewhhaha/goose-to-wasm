#!/usr/bin/env python3
"""Check the transfer traces and pair whole-build measurements."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def trace_rows(path):
    runs = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as trace:
        for line in trace:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                runs.append({})
            elif words[0] == "LIVE_CLI_BODY":
                runs[-1][f"body_{words[1]}"] = list(map(int, words[2:]))
            elif words[0].startswith("LIVE_CLI_TRANSFER_"):
                tag = words[0].removeprefix("LIVE_CLI_TRANSFER_").lower()
                assert tag not in runs[-1], (tag, path)
                runs[-1][tag] = list(map(int, words[1:]))
    return runs


def milliseconds(ns):
    return round(ns / 1e6, 6)


def measure(path):
    previous = Path(__file__).resolve().parent.parent / "shared-first-worker/summarize.py"
    rows = runpy.run_path(str(previous))["load_report"](path)
    traces = trace_rows(path)
    samples = []
    for row, trace in zip(rows, traces, strict=True):
        arm = row["arm"].split("-cli-", 1)[-1] if "-cli-" in row["arm"] else "checkpoints"
        sample = {"arm": arm, "round": row["round"], "jobs": row["jobs"], "kind": row["kind"],
                  "wall_ms": milliseconds(row["wall_ns"])}
        if "pure_check_ns" in row:
            sample["pure_ms"] = milliseconds(row["pure_check_ns"])
        if "body_W" in trace:
            begin, end, *_ = trace["body_W"]
            sample["worker_check_ms"] = milliseconds(end - begin)
            sample["body_lead_ms"] = milliseconds(trace["body_P"][0] - end)
        if "layout" in trace:
            setup, packet = trace["layout"]
            sample.update(setup_ms=milliseconds(setup), packet_bytes=packet)
            sample["status"] = "missing"
            if "published" in trace:
                sample["publish_ms"] = milliseconds(trace["published"][0])
            if "capture" in trace:
                sample["capture_ms"] = milliseconds(trace["capture"][0])
            if "late" in trace:
                sample["status"] = "late"
            if "reject" in trace:
                sample.update(status="rejected", rejection=trace["reject"])
            if "staged" in trace:
                late, duration, changed, appended = trace["staged"]
                sample.update(status="staged", lead_ms=milliseconds(-late), stage_ms=milliseconds(duration),
                              changed=changed, appended=appended)
            if "audit" in trace:
                size, prefix_bad, appends_bad, duration = trace["audit"]
                assert sample["status"] == "staged" and size == 1649445
                assert not prefix_bad and not appends_bad, (path, trace)
                sample.update(status="exact", audit_ms=milliseconds(duration))
        samples.append(sample)

    summary = {}
    groups = defaultdict(list)
    for row in samples:
        groups[row["arm"]].append(row)
    for arm, vals in groups.items():
        stats = {"statuses": dict(Counter(row["status"] for row in vals if "status" in row))}
        for key in ("wall_ms", "pure_ms", "worker_check_ms", "body_lead_ms", "setup_ms",
                    "capture_ms", "publish_ms", "lead_ms", "stage_ms"):
            series = [row[key] for row in vals if key in row]
            if series:
                stats[key] = median(series)
        summary[arm] = stats
    if "transfer" in groups:
        for reference in ("checkpoints", "initopen"):
            if reference not in groups:
                continue
            lookup = {row["round"]: row for row in groups[reference]}
            for metric in ("wall_ms", "pure_ms", "body_lead_ms"):
                gaps = [row[metric] - lookup[row["round"]][metric]
                        for row in groups["transfer"] if metric in row and metric in lookup[row["round"]]]
                if gaps:
                    summary["transfer"][f"paired_{metric}_vs_{reference}"] = round(median(gaps), 6)
    return {"medians": summary, "runs": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({path.stem: measure(path) for path in args.reports}, indent=2))


if __name__ == "__main__":
    main()
