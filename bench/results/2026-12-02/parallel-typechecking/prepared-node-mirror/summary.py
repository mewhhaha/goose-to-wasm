#!/usr/bin/env python3
"""Verify ordered output and summarize later node mirror staging."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def traces(path):
    report = json.loads(path.read_bytes())
    logs = {}
    with gzip.open(path.with_suffix(".log.gz"), "rt") as source:
        for line in source:
            words = line.split()
            if words and words[0] == "RUN":
                _, arm, jobs, kind, index = words
                key = arm, int(jobs), kind, int(index)
                assert key not in logs, key
                logs[key] = []
            elif words:
                logs[key].append(words)
    for row in report["rows"]:
        key = row["arm"], row["jobs"], row["kind"], row["round"]
        yield report["expected"], row, logs.pop(key)
    assert not logs


def tagged(log, tag):
    return [words[1:] for words in log if words[0] == tag]


def verify(expected, row, log):
    assert row["success"] and row["returncode"] == 0, row
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"], row
    if row["arm"] == "ordinary":
        assert not row["compile_installed"] and not row["packets"] and not row["checkpoints"]
        return
    assert row["compile_installed"] and len(row["packets"]) == 4, row
    assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]], row
    assert tagged(log, "LIVE_PREP_SPEC_COUNT") == [["3013", "3327"]]
    assert not tagged(log, "LIVE_KEYED_HOLE")


def collect(path, paired):
    arms = defaultdict(dict)
    for expected, row, log in traces(path):
        verify(expected, row, log)
        arm, index = row["arm"], row["round"]
        measures = {"wall_ms": row["wall_ns"] / 1e6}
        for phase in ("pure_check", "lifetime", "backend"):
            key = phase + "_ns"
            if key in row:
                measures[phase + "_ms"] = row[key] / 1e6
        if arm != "ordinary":
            _, copy = tagged(log, "LIVE_MIRROR_COPY")
            _, stage = tagged(log, "LIVE_INHERIT_HOLES")
            measures["copy_ms"] = int(copy[-1]) / 1e6
            measures["stage_ms"] = int(stage[-1]) / 1e6
            measures["prepare_lead_ms"] = -row["packets"][-1][8] / 1e6
        suffix = arm.removeprefix("install-explain-prefix-private-")
        prepared = tagged(log, "LIVE_PAIR_PREPARED")
        used = tagged(log, "LIVE_PAIR_IMAGE_USED")
        view = tagged(log, "LIVE_PAIR_VIEW")
        if suffix in ("touch", "retain", "huge"):
            (ready,), (adopted,) = prepared, used
            assert ready[:3] == ["1", "18919", "18919"] and adopted[0] == "1"
            measures["prefault_ms"] = int(ready[-1]) / 1e6
            measures["prefault_wait_ms"] = int(adopted[-1]) / 1e6
            if suffix in ("retain", "huge"):
                (retained,) = view
                assert int(retained[0]) > 0 and int(retained[1]) > 0
                assert retained[2] == ("3" if suffix == "retain" else "4")
        else:
            assert not prepared and not used
        assert suffix in ("retain", "huge") or not view
        assert index not in arms[arm]
        arms[arm][index] = measures

    results = {}
    for arm, runs in arms.items():
        fields = next(iter(runs.values()))
        results[arm] = {
            "rounds": len(runs),
            "medians": {key: round(median(row[key] for row in runs.values()), 3) for key in fields},
        }
        for reference in ("ordinary", "install-explain-prefix-private"):
            if arm == reference or reference not in arms:
                continue
            assert runs.keys() == arms[reference].keys()
            results[arm]["vs_" + reference] = {
                key: paired([row[key] - arms[reference][i][key] for i, row in runs.items()])
                for key in fields if key in next(iter(arms[reference].values()))
            }
    return results


def proof(directory):
    results = []
    for jobs in (1, 4, 8):
        for kind in ("ir", "wasm"):
            (expected, row, log), = traces(directory / f"prepared-view-proof-{jobs}-{kind}.json")
            verify(expected, row, log)
            assert (row["jobs"], row["kind"]) == (jobs, kind)
            (view,) = tagged(log, "LIVE_PAIR_VIEW")
            assert int(view[1]) > 0 and view[2] == "4"
            results.append(row)
    (_, shadow, log), = traces(directory / "prepared-view-shadow.json")
    assert shadow["returncode"] == -6 and shadow["audits"] == [[33, 2]]
    assert shadow["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
    (view,) = tagged(log, "LIVE_PAIR_VIEW")
    assert view[2] == "4"
    assert tagged(log, "LIVE_PREP_SPEC_COUNT") == [["3013", "3327"]]
    assert tagged(log, "LIVE_PREP_NODE_DIFF") == [["0", "-1", "-1", "1607143", "1607143"] + ["0"] * 14]
    assert tagged(log, "LIVE_PREP_SYMBOL_LENGTH") == [["108935", "113751", "113751", "-1"]]
    assert [row[0] for row in tagged(log, "LIVE_STATE_DIFF")] == ["31"]
    assert [row[0] for row in tagged(log, "LIVE_STATE_LENGTH")] == ["47"]
    assert ["47", "0", "0", "0", "1605446", "1605446"] in tagged(log, "LIVE_PREP_INDEX")
    return {"outputs": results, "shadow": shadow}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof-directory", type=Path)
    parser.add_argument("helper", type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    paired = runpy.run_path(str(args.helper))["paired_stats"]
    summary = {path.stem: collect(path, paired) for path in args.reports}
    if args.proof_directory:
        summary["proof"] = proof(args.proof_directory)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
