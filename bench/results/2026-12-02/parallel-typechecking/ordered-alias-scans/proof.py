#!/usr/bin/env python3
"""Check the installed output and ordered shadow for join writer modes."""
import argparse
import json
from pathlib import Path
import runpy


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("utility", type=Path)
parser.add_argument("directory", type=Path)
parser.add_argument("modes", choices=("scope", "facts", "writers"), nargs="+")
args = parser.parse_args()
utility = runpy.run_path(str(args.utility))
traces, tagged = utility["traces"], utility["tagged"]
proof = {}

for mode in args.modes:
    outputs = []
    for jobs in (1, 4, 8):
        for kind in ("ir", "wasm"):
            path = args.directory / f"ordered-{mode}-proof-{jobs}-{kind}.json"
            (expected, row, log), = traces(path)
            utility["verify"](expected, row, log)
            assert (row["jobs"], row["kind"]) == (jobs, kind)
            (view,) = tagged(log, "LIVE_PAIR_VIEW")
            assert view[-1] == "4"
            parts = tagged(log, "LIVE_MERGE_PART")
            if mode != "scope":
                fact_rows = [fields for fields in parts if fields[1:3] == ["rows", "55"]]
                assert parts and len(fact_rows) == (4 if jobs == 1 else 0)
            if jobs > 3 and mode != "facts":
                parts_to_first_return = []
                for item in log:
                    if item[:2] == ["LIVE_CHECKPOINT_SPAN", "join"]:
                        break
                    parts_to_first_return.append(item)
                assert len(tagged(parts_to_first_return, "LIVE_SCOPE_WRITER")) == 1
            outputs.append(row)
    (_, shadow, log), = traces(args.directory / f"ordered-{mode}-shadow.json")
    assert shadow["returncode"] == -6 and shadow["audits"] == [[33, 2]]
    assert shadow["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
    assert tagged(log, "LIVE_PREP_SPEC_COUNT") == [["3013", "3327"]]
    assert tagged(log, "LIVE_PREP_NODE_DIFF") == [["0", "-1", "-1", "1607143", "1607143"] + ["0"] * 14]
    assert tagged(log, "LIVE_PREP_SYMBOL_LENGTH") == [["108935", "113751", "113751", "-1"]]
    assert [row[0] for row in tagged(log, "LIVE_STATE_DIFF")] == ["31"]
    assert [row[0] for row in tagged(log, "LIVE_STATE_LENGTH")] == ["47"]
    assert ["47", "0", "0", "0", "1605446", "1605446"] in tagged(log, "LIVE_PREP_INDEX")
    proof[mode] = {"outputs": outputs, "shadow": shadow}
print(json.dumps(proof, indent=2, sort_keys=True))
