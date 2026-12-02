#!/usr/bin/env python3
"""Verify the frozen CLI shadow projections and unmodified compiler outputs."""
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
        path = args.reports / f"cli-relocation-j{jobs}.json"
        row, = load_report(path)
        assert (row["jobs"], row["kind"]) == (jobs, kind), path
        audit_path = args.reports / f"cli-relocation-j{jobs}-summary.json"
        audit = json.loads(audit_path.read_text())
        nodes, patches = audit["node_audit"], audit["inherited_audit"]
        assert nodes["exact_after_translation"] == nodes["ordered_appended"] == 29085, path
        assert patches["exact_patches"] == patches["ordered_changed"] == 22050, path
        assert patches["other_outcomes"] == {"redundant": 147}, path
        assert sum(patches["excluded_by_event"].values()) == 587, path
        assert all(event["checked_at_entry"] for event in audit["worker_only_events"]), path
        aliases = audit["matching_specializations"]
        assert len(aliases) == 90 and sum(row["already_ordered"] for row in aliases) == 7, path
        assert not audit["ambiguous_specializations"] and not audit["missing_specializations"], path
        for domain in ("types", "bindings", "effects", "returns", "variables"):
            checked = audit["table_audit"][domain]
            assert checked["exact_after_translation"] == checked["ordered_appended"], (path, domain)
        index = audit["ordered_specialization_index"]
        assert index["appended"] == 83 and all(
            exact for key, exact in index.items() if key.endswith("_exact")
        ), path
        assert all(d["equal"] for d in audit["diagnostics"]), path
        results.append({"jobs": jobs, "kind": kind, "output": row["output"], "warnings": row["warnings"],
                        "summary_sha256": sha256(audit_path.read_bytes()).hexdigest()})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
