#!/usr/bin/env python3
"""Verify catalog coverage, ordered keys, checked IR, Wasm, and warnings."""
import argparse
from difflib import SequenceMatcher
import gzip
from itertools import product
import json
from pathlib import Path
import runpy
from statistics import median


summarize = runpy.run_path(str(Path(__file__).resolve().parent.parent / "late-cli-slice/summarize.py"))
load_report = summarize["check"]["load_report"]
parse_trace = summarize["parse_trace"]
ms = summarize["check"]["milliseconds"]
targets = {"load", "validate", "schema"}


def catalog_trace(path):
    runs = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as trace:
        for line in trace:
            words = line.split()
            if not words:
                continue
            tag = words[0]
            if tag == "RUN":
                runs.append({"send": {}, "apply": {}, "compile": []})
            elif tag in ("LIVE_INITOPEN_RECEIPT_SEND", "LIVE_INITOPEN_RECEIPT_APPLY"):
                name, *values = words[1:]
                records = runs[-1]["send" if tag.endswith("_SEND") else "apply"]
                assert name not in records, (path, name, records)
                records[name] = list(map(int, values))
            elif tag == "LIVE_CLI_RECEIPT_APPLY":
                runs[-1]["compile"].append(int(words[1]))
    return runs


def assert_receipts(catalog, path):
    assert catalog["compile"] == [0], (path, catalog)
    assert set(catalog["send"]) == set(catalog["apply"]) == targets, (path, catalog)
    assert all(record[0] == 0 for phase in ("send", "apply")
               for record in catalog[phase].values()), (path, catalog)


def verify_matrix(directory):
    matrix = []
    for jobs, kind in product((1, 4, 8), ("ir", "wasm")):
        path = directory / f"initopen-proof-{jobs}-{kind}.json"
        row, = load_report(path)
        trace, = parse_trace(path.with_suffix(".log.gz"))
        catalog, = catalog_trace(path)
        assert_receipts(catalog, path)
        assert (row["jobs"], row["kind"]) == (jobs, kind)
        assert trace["deferred_exit"] == [0, 0] and trace["return_symbol"] >= 0
        assert trace["bindings"]["W"] == trace["bindings"]["P"]
        assert trace["bodies"]["W"][-2:] == trace["bodies"]["P"][-2:] == [0, 4]
        ordered, worker = (trace["keys"][role] for role in ("P", "W"))
        assert (len(ordered), len(worker)) == (trace["bodies"]["P"][2], trace["bodies"]["W"][2])
        extras = []
        for tag, a, b, c, d in SequenceMatcher(None, ordered, worker, autojunk=False).get_opcodes():
            assert tag in ("equal", "insert"), (path, tag, ordered[a:b], worker[c:d])
            if tag == "insert":
                extras.append({"ordered_offset": a, "worker_keys": worker[c:d]})
        matrix.append({"jobs": jobs, "kind": kind, "output": row["output"], "warnings": row["warnings"],
                       "receipt": catalog, "ordered_keys": len(ordered), "worker_keys": len(worker),
                       "extra_keys": extras})
    return matrix


def compare(path):
    rows = load_report(path)
    rounds = {}
    received = good = 0
    for row, trace, catalog in zip(rows, parse_trace(path.with_suffix(".log.gz")),
                                   catalog_trace(path), strict=True):
        arm = row["arm"].rsplit("-cli-", 1)[-1]
        if "-cli-" not in row["arm"]:
            arm = "four"
        assert arm not in rounds.setdefault(row["round"], {})
        rounds[row["round"]][arm] = {"wall_ms": ms(row["wall_ns"]),
                                      "pure_ms": ms(row["pure_check_ns"]),
                                      "ordered_ms": ms(trace["bodies"]["P"][1] - trace["bodies"]["P"][0])}
        data = rounds[row["round"]][arm]
        if arm == "initopen":
            received += 1
            if (set(catalog["send"]) == set(catalog["apply"]) == targets
                and all(row[0] == 0 for phase in ("send", "apply") for row in catalog[phase].values())):
                assert_receipts(catalog, path)
                good += 1
            data["catalog"] = catalog
        if arm != "four":
            begin, end, keys, frames, nodes, _, _ = trace["bodies"]["W"]
            data.update(worker_ms=ms(end - begin), lead_ms=ms(trace["bodies"]["P"][0] - end),
                        keys=keys, frames=frames, nodes=nodes)
    medians = {}
    for arm in ("four", "receipt", "initopen"):
        entries = [arms[arm] for arms in rounds.values()]
        medians[arm] = {key: median(entry[key] for entry in entries) for key in entries[0] if key != "catalog"}
        if arm != "four":
            medians[arm]["finished_before_demand"] = sum(entry["lead_ms"] >= 0 for entry in entries)
            for reference in ("four", "receipt"):
                if arm == reference:
                    continue
                medians[arm][f"paired_against_{reference}"] = {
                    key: median(arms[arm][key] - arms[reference][key] for arms in rounds.values())
                    for key in arms_keys(rounds, arm, reference)
                }
    return {"medians": medians, "catalog_complete_rounds": [good, received], "rounds": rounds}


def arms_keys(rounds, arm, reference):
    first = next(iter(rounds.values()))
    return [key for key in first[arm] if key in first[reference]]


def census(path):
    row, = load_report(path)
    assert row["kind"] == "wasm"
    catalog, = catalog_trace(path)
    assert_receipts(catalog, path)
    result = {}
    with gzip.open(path.with_suffix(".log.gz"), "rt") as trace:
        for line in trace:
            words = line.split()
            if not words or words[0] != "LIVE_CLI_CENSUS":
                continue
            _, role, table, name, policy, width, before, after, changed = words
            item = result.setdefault(table, {"name": name, "policy": int(policy), "width": int(width)})
            assert item["name"] == name and item["width"] == int(width) and role not in item
            item[role] = {"before": int(before), "after": int(after),
                          "growth": int(after) - int(before), "changed": int(changed)}
    assert result and all({"P", "W"} <= set(next(row for row in result.values() if row["name"] == name))
                          for name in ("P_nodes", "P_symbols", "C_specializations"))
    return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--timings", type=Path)
parser.add_argument("--census", type=Path)
args = parser.parse_args()
result = {"output_matrix": verify_matrix(args.directory)}
if args.timings:
    result["timing"] = compare(args.timings)
if args.census:
    result["census"] = census(args.census)
print(json.dumps(result, indent=2))
