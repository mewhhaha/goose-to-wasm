#!/usr/bin/env python3
"""Verify four worker installs and compare coordinator alias work."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


def collect(path, utility, paired, census):
    results = defaultdict(dict)
    for expected, row, log in utility["traces"](path):
        utility["verify"](expected, row, log)
        arm = row["arm"]
        metrics = {"wall_ms": row["wall_ns"] / 1e6}
        for phase in ("pure_check", "lifetime", "backend"):
            key = phase + "_ns"
            if key in row:
                metrics[phase + "_ms"] = row[key] / 1e6
        series = defaultdict(list)
        for stage, name, ns in utility["tagged"](log, "LIVE_MAP_PART"):
            series[(stage, name)].append(int(ns) / 1e6)
        if census and arm != "ordinary":
            assert len(series) == 16 and {stage for stage, _ in series} == {"early", "later"}, series
            for (stage, name), values in series.items():
                joins = ("compile",) if stage == "early" else ("open", "complete", "prepare")
                assert len(values) == len(joins)
                for join, ms in zip(joins, values, strict=True):
                    metrics[join + "_" + name + "_ms"] = ms
            metrics["alias_passes_ms"] = sum(sum(values) for (_, name), values in series.items()
                                              if name in ("declarations", "scopes", "links"))
            metrics["all_map_steps_ms"] = sum(map(sum, series.values()))
        else:
            assert not series, series
        if arm != "ordinary":
            (prepared,) = utility["tagged"](log, "LIVE_PAIR_VIEW")
            assert prepared[-1] == "4", prepared
            metrics["prepare_lead_ms"] = -row["packets"][-1][8] / 1e6
            joins = [int(fields[1]) / 1e6 for fields in utility["tagged"](log, "LIVE_CHECKPOINT_SPAN")
                     if fields[0] in ("join", "first-join")]
            assert len(joins) == 3, joins
            metrics["compile_join_ms"] = joins[0]
            metrics["timed_joins_ms"] = sum(joins)
            segments = utility["tagged"](log, "LIVE_MERGE_PART")
            if segments:
                node = [int(fields[-1]) / 1e6 for fields in segments if fields[1] == "node_apply"]
                assert len(node) == 4, node
                metrics["node_preparation_ms"] = sum(node)
                scopes = [int(fields[-1]) / 1e6 for fields in segments if fields[1:3] == ["rows", "30"]]
                metrics["compile_scope_rows_ms"] = scopes[0]
                facts = [int(fields[-1]) / 1e6 for fields in segments if fields[1:3] == ["rows", "55"]]
                assert len(facts) == (0 if arm.endswith(("-facts", "-writers", "-all")) else 4)
                metrics["coordinator_fact_rows_ms"] = sum(facts)
        index = row["round"]
        assert index not in results[arm]
        results[arm][index] = metrics

    summary = {}
    for arm, runs in results.items():
        fields = next(iter(runs.values()))
        summary[arm] = {
            "rounds": len(runs),
            "medians": {key: round(median(row[key] for row in runs.values()), 3) for key in fields},
        }
        for reference in ("ordinary", "install-explain-prefix-private-huge"):
            if arm == reference or reference not in results:
                continue
            assert runs.keys() == results[reference].keys()
            summary[arm]["vs_" + reference] = {
                key: paired([row[key] - results[reference][i][key] for i, row in runs.items()])
                for key in fields if key in next(iter(results[reference].values()))
            }
    return summary


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("paired", type=Path)
parser.add_argument("utility", type=Path)
parser.add_argument("reports", type=Path, nargs="+")
args = parser.parse_args()
paired = runpy.run_path(str(args.paired))["paired_stats"]
utility = runpy.run_path(str(args.utility))
print(json.dumps({path.stem: collect(path, utility, paired, path.stem.endswith("-census"))
                  for path in args.reports}, indent=2, sort_keys=True))
