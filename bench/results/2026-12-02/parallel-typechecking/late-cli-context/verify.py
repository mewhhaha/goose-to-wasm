#!/usr/bin/env python3
"""Verify the shadow metadata at one, four, and eight jobs and the actual outputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent / "shared-first-worker/summarize.py"
    load_report = runpy.run_path(str(base))["load_report"]
    results = []
    for jobs, kind in ((1, "ir"), (4, "wasm"), (8, "wasm")):
        path = args.reports / f"cli-context-j{jobs}.json"
        run, = load_report(path)
        assert (run["jobs"], run["kind"]) == (jobs, kind), path
        audit_path = args.reports / f"cli-context-j{jobs}-shadow.json"
        report = json.loads(audit_path.read_text())
        names = report["names"]
        assert names["appended_exact"] == 2356 and names["inherited_links_exact"]
        assert not names["symbol_differences"] and all(item["exact"] for item in names["index"].values())
        frames, edges = report["need_frames"], report["need_edges"]
        assert frames["exact"] == frames["ordered_appended"] == 321
        assert edges["exact_in_order"] == edges["projected"] == edges["ordered"] == 2772
        for test in ("indexes", "extra_indexes", "reparsed"):
            assert all(item["exact"] for item in report[test].values())
        for test in ("text", "tokens", "scopes", "roots", "extras", "syntax"):
            item = report["appends"][test]
            assert item["exact"] == item["ordered"]
        for item in report["mutations"].values():
            assert item["projected"] == item["exact"] == item["ordered"]
        assert report["type_indexes"]["links_exact"] and report["type_indexes"]["buckets_exact"]
        assert report["appends"]["interned_tokens"]["index_exact"] and report["token_columns"]["exact"]
        effects = report["effect_indexes"]
        assert effects["effects"]["exact"] and effects["returns"]["exact"]
        assert effects["hash"]["active_keys_exact"] and effects["hash"]["matching_required"] == 1227
        results.append({"jobs": jobs, "kind": kind, "output": run["output"], "warnings": run["warnings"],
                        "summary_sha256": sha256(audit_path.read_bytes()).hexdigest()})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
