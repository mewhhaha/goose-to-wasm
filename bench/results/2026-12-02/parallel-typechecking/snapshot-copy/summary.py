#!/usr/bin/env python3
"""Verify the four-checkpoint output and compare the two snapshot stages."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


HERE = Path(__file__).parent
VERIFY = runpy.run_path(str(HERE / "../prepared-node-mirror/summary.py"))
PAIRED = runpy.run_path(str(HERE / "../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py"))


def load(path):
    observed = defaultdict(dict)
    tagged = VERIFY["tagged"]
    for expected, row, log in VERIFY["traces"](path):
        arm, index = row["arm"], row["round"]
        ordered = arm in {"ordinary", "ordinary-copy-control"}
        VERIFY["verify"](expected, row | {"arm": "ordinary"} if ordered else row, log)
        measures = {key + "_ms": row[key + "_ns"] / 1e6 for key in ("wall", "parse", "pure_check", "lifetime", "backend")
                    if key + "_ns" in row}
        if "parse_ms" in measures and "pure_check_ms" in measures:
            measures["front_end_ms"] = measures["parse_ms"] + measures["pure_check_ms"]
        end = "serial-after" if ordered else "prepare-restored"
        pages = {table: int(huge) for phase, table, _, _, huge in tagged(log, "LIVE_DATA_PAGES")
                 if phase == end}
        for kind, table in (("nodes", "4"), ("effect_heads", "37"), ("return_root_heads", "57")):
            if table in pages:
                measures[kind + "_huge_mib"] = pages[table] / 1024
        if not ordered:
            copies = tagged(log, "LIVE_MIRROR_COPY")
            stages = tagged(log, "LIVE_INHERIT_HOLES")
            policies = tagged(log, "LIVE_SNAPSHOT_COPY")
            if policies:
                assert [p[0] for p in policies] == ["first", "later"]
                measures.update(first_stream=int(policies[0][1]), later_stream=int(policies[1][1]),
                                first_workers=int(policies[0][2]), later_workers=int(policies[1][2]))
            assert len(copies) == len(stages) == 2, (path, arm, index)
            for side, copy, stage in zip(("first", "later"), copies, stages, strict=True):
                measures[side + "_copy_ms"] = int(copy[-1]) / 1e6
                measures[side + "_stage_ms"] = int(stage[-1]) / 1e6
            measures["copy_total_ms"] = measures["first_copy_ms"] + measures["later_copy_ms"]
            measures["stage_total_ms"] = measures["first_stage_ms"] + measures["later_stage_ms"]
            used = tagged(log, "LIVE_FIRST_IMAGE_USE")
            if used:
                [(accepted, bytes_needed, bytes_reserved, elapsed)] = used
                measures.update(reservation=int(accepted), bytes_needed=int(bytes_needed),
                                bytes_reserved=int(bytes_reserved), reservation_ms=int(elapsed) / 1e6)
            ready = tagged(log, "LIVE_FIRST_IMAGE_READY")
            if ready:
                [(allocated, _, elapsed)] = ready
                measures.update(reserve_allocated=int(allocated), reserve_prepare_ms=int(elapsed) / 1e6)
            hints = tagged(log, "LIVE_FIRST_IMAGE_HINT")
            if hints:
                [(accepted, ranges, pages)] = hints
                measures.update(hint_accepted=int(accepted), hint_ranges=int(ranges), hint_pages=int(pages))
            (view,) = tagged(log, "LIVE_PAIR_VIEW")
            assert view[2] == "4"
        assert index not in observed[arm], (path, arm, index)
        observed[arm][index] = measures
    return observed


def summarize(path):
    arms = load(path)
    out = {}
    paired = PAIRED["paired_stats"]
    for arm, rows in arms.items():
        keys = set.intersection(*(set(row) for row in rows.values()))
        out[arm] = {"rounds": len(rows),
                    "medians": {key: round(median(row[key] for row in rows.values()), 4)
                                for key in sorted(keys)}}
        for control in ("ordinary", "install-explain-prefix-private-huge",
                        "install-explain-prefix-private-huge-copy-stream-image"):
            if control not in arms or arm == control:
                continue
            assert arms[control].keys() == rows.keys(), (path, arm)
            compare = keys.intersection(*(set(row) for row in arms[control].values()))
            out[arm]["vs_" + control] = {
                key: paired([v[key] - arms[control][i][key] for i, v in rows.items()])
                for key in sorted(compare) if key.endswith("_ms")
            }
    return out


def shadow(path):
    (_, row, log), = VERIFY["traces"](path)
    tagged = VERIFY["tagged"]
    assert row["returncode"] == -6 and row["audits"] in ([[33, 2]], [[34, 3]])
    assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
    assert tagged(log, "LIVE_PREP_SPEC_COUNT") == [["3013", "3327"]]
    assert tagged(log, "LIVE_PREP_NODE_DIFF") == [["0", "-1", "-1", "1607143", "1607143"] + ["0"] * 14]
    assert tagged(log, "LIVE_PREP_SYMBOL_LENGTH") == [["108935", "113751", "113751", "-1"]]
    assert [r[0] for r in tagged(log, "LIVE_STATE_DIFF")] == ["31"]
    lengths = [r[0] for r in tagged(log, "LIVE_STATE_LENGTH")]
    indexes = tagged(log, "LIVE_PREP_INDEX")
    assert lengths == (["44", "47"] if row["audits"] == [[34, 3]] else ["47"])
    assert ["47", "0", "0", "0", "1605446", "1605446"] in indexes
    if "44" in lengths:
        assert ["44", "0", "0", "0", "1491297", "1491297"] in indexes
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shadow", type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    out = {path.stem: summarize(path) for path in args.reports}
    if args.shadow:
        out["shadow"] = shadow(args.shadow)
    print(json.dumps(out, indent=2))
