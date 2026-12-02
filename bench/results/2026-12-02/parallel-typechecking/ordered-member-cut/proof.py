#!/usr/bin/env python3
"""Verify the frozen Wasm and checked IR matrix at both cuts."""
import argparse
import itertools
import json
from pathlib import Path
import runpy


check = runpy.run_path(str(Path(__file__).resolve().parent.parent / "shared-first-worker/summarize.py"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    args = parser.parse_args()
    proof = []
    for jobs, kind, cut in itertools.product((1, 4, 8), ("ir", "wasm"), ("headers", "infer")):
        path = args.reports / f"ordered-member-cut-proof-{jobs}-{kind}-{cut}.json"
        row, = check["load_report"](path)
        observation, = check["parse_trace"](path.with_suffix(".log.gz"))
        assert row["jobs"] == jobs and row["kind"] == kind
        assert observation["status"] == 0 and observation["signal"] == 0
        assert observation["added_diagnostics"] == observation["added_warnings"] == 0
        assert observation["mode"] == (4 if cut == "headers" else 5)
        proof.append(dict(cut=cut, verify=row, observer=observation))
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
