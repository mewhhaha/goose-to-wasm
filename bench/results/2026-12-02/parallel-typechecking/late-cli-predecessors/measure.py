#!/usr/bin/env python3
"""Verify ordered outputs and pair the predecessor and readiness measurements."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def ms(value):
    return round(int(value) / 1e6, 6)


def trace(path):
    runs = []
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            tag, *parts = words
            if tag == "RUN":
                runs.append({"tag": parts, "joins": [], "receipt_tokens": []})
            elif tag == "LIVE_CHECKPOINT_SPAN" and parts[0] == "join":
                runs[-1]["joins"].append(ms(parts[1]))
            elif tag == "LIVE_EFFECT_RECEIPT_APPLY":
                runs[-1]["receipt_tokens"].append(int(parts[0]))
            elif tag == "LIVE_CLI_VARIANT":
                side, variant = parts
                assert side in ("W", "P"), parts
                key = "variant" if side == "W" else "coordinator_variant"
                runs[-1][key] = int(variant)
            elif tag == "LIVE_CLI_RESULT":
                runs[-1]["worker_symbol"] = int(parts[0])
            elif tag == "LIVE_CLI_INSTALL_COMMIT":
                assert int(parts[0]) == 115015 and int(parts[2]) == 38156
                runs[-1]["commit_ms"] = ms(parts[1])
            elif tag == "LIVE_CLI_BODY" and parts[0] == "P":
                assert list(map(int, parts[3:])) == [83, 321, 29085, 0, 4], parts
                runs[-1]["ordinary_cli_ms"] = ms(int(parts[2]) - int(parts[1]))
            elif tag == "LIVE_TERMINAL_PREPARE_FALLBACK":
                runs[-1]["cancel_ms"] = ms(parts[0])
            elif tag == "LIVE_TERMINAL_PREPARE_REAP":
                status = list(map(int, parts))
                assert status in ([-1, 9], [0, 0]), status
                runs[-1]["reaped"] = status
    return runs


def load(path):
    report = json.loads(path.read_text())
    expected = report["expected"]
    result = []
    for row, record in zip(report["rows"], trace(path), strict=True):
        arm, jobs, kind, i = record.pop("tag")
        assert (arm, int(jobs), kind, int(i)) == (row["arm"], row["jobs"], row["kind"], row["round"])
        assert row["success"] and row["returncode"] == 0, (path, row)
        assert row["output"] == expected[kind] and row["warnings"] == expected["warnings"], (path, row)
        installed = arm != "ordinary"
        skipped = "cancel_ms" in record
        if skipped and path.stem.startswith("cli-final-"):
            assert "reaped" in record, path
        previous = [(0, 1028193, 1), (1, 1037136, 1)] if installed else []
        current = [(2, 1028544, 1)] if installed and not skipped else []
        assert [tuple(x) for x in row["checkpoints"]] == previous + current
        assert row["compile_installed"] == installed
        assert len(row["packets"]) == len(previous + current) + int(installed)
        row_data = {"arm": arm, "round": int(i), "jobs": int(jobs), "kind": kind,
                    "wall_ms": ms(row["wall_ns"]), "prepare_installed": bool(current),
                    "cli_installed": "commit_ms" in record, "sha256": row["output"],
                    "warnings_sha256": row["warnings"]} | record
        if "pure_check_ns" in row:
            row_data["pure_ms"] = ms(row["pure_check_ns"])
        if current:
            work, pack, late = row["packets"][-1][-3:]
            row_data.update(prepare_worker_ms=ms(work), prepare_pack_ms=ms(pack),
                            prepare_late_ms=ms(late), prepare_join_ms=record["joins"][-1])
        if row_data["cli_installed"]:
            assert current and "ordinary_cli_ms" not in record, (path, row_data)
            if path.stem.startswith("cli-final-"):
                assert record["variant"] == record["coordinator_variant"], (path, row_data)
        result.append(row_data)
    return result


def paired(left, right, key):
    values = [r[key] - right[r["round"]][key] for r in left if key in r and key in right[r["round"]]]
    if not values:
        return None
    return {"median_ms": round(median(values), 6), "faster": sum(x < 0 for x in values),
            "range_ms": [round(min(values), 6), round(max(values), 6)]}


def summarize(rows):
    arms = defaultdict(list)
    for r in rows:
        arms[r["arm"]].append(r)
    medians = {}
    metrics = ("wall_ms", "pure_ms", "prepare_worker_ms", "prepare_pack_ms", "prepare_late_ms", "prepare_join_ms",
               "cancel_ms", "commit_ms", "ordinary_cli_ms")
    for arm, runs in arms.items():
        available = {k: [r[k] for r in runs if k in r] for k in metrics}
        comparison = {reference: {k: paired(runs, {r["round"]: r for r in arms[reference]}, k)
                                  for k in ("wall_ms", "pure_ms", "prepare_late_ms", "prepare_join_ms")}
                      for reference in ("ordinary", "install") if reference in arms and reference != arm}
        medians[arm] = {"rounds": len(runs), "prepare_installs": sum(r["prepare_installed"] for r in runs),
                        "cli_installs": sum(r["cli_installed"] for r in runs),
                        "worker_symbols": dict(Counter(r["worker_symbol"] for r in runs if "worker_symbol" in r)),
                        "variants": dict(Counter(r["variant"] for r in runs if "variant" in r)),
                        "median": {k: median(v) for k, v in available.items() if v}, "paired": comparison}
    return {"arms": medians, "runs": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({path.stem: summarize(load(path)) for path in args.reports}, indent=2))


if __name__ == "__main__":
    main()
