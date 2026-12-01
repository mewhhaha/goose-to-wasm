#!/usr/bin/env python3
"""Compare large-page coverage and cold costs after the prepare checkpoint."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()


def data(name):
    zipped = args.runs / f"{name}.json.gz"
    path = args.runs / f"{name}.json"
    return json.loads(gzip.decompress(zipped.read_bytes()) if zipped.exists() else path.read_bytes())


def summaries(name):
    run = data(name)
    rows = defaultdict(dict)
    for row in run["rows"]:
        assert row["success"]
        rows[row["arm"]][row["round"]] = row

    pages = defaultdict(list)
    restore = []
    current = {}
    arm = None
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        for line in trace:
            if line.startswith("RUN "):
                for key, value in current.items():
                    pages[f"{arm}/{key}"].append(value)
                _, arm, jobs, kind, _ = line.split()
                assert int(jobs) == 8 and kind == "wasm"
                current = {}
            elif line.startswith(("LIVE_DATA_PAGES serial-after ", "LIVE_DATA_PAGES parallel-after ")):
                _, phase, table, total, rss, huge = line.split()
                current[int(table)] = int(huge) / 1024
            elif line.startswith("LIVE_HUGE_RESTORE "):
                _, phase, success, rejected, elapsed = line.split()
                assert phase == "all"
                restore.append(dict(windows=int(success), rejected=int(rejected),
                                    ms=int(elapsed) / 1e6))
    for key, value in current.items():
        pages[f"{arm}/{key}"].append(value)

    timings = {}
    fields = ("wall_ns", "pure_check_ns", "lifetime_ns")
    for mode, samples in rows.items():
        if mode == "ordinary":
            continue
        reference = "install" if mode == "install-dual-huge" else "ordinary"
        control = rows[reference]
        assert control.keys() == samples.keys()
        timings[f"{mode} minus {reference}"] = {
            field.removesuffix("_ns"): median((r[field] - control[i][field]) / 1e6
                                              for i, r in samples.items())
            for field in fields
        }
    return dict(pairs=len(rows["ordinary"]), huge_mib={key: median(rows) for key, rows in pages.items()},
                paired_ms=timings, restore=restore)


result = {"initial": summaries("pages")}
if any((args.runs / f"pages-restore.{suffix}").exists() for suffix in ("json", "json.gz")):
    result["restoration"] = summaries("pages-restore")
args.output.write_text(json.dumps(result, indent=2) + "\n")
