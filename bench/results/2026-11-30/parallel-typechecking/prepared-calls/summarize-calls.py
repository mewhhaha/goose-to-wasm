"""Join recorded call shapes with exclusive ordinary checker time."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--wasm", required=True, type=Path)
    args = parser.parse_args()
    calls = {}
    intervals = defaultdict(Counter)
    diagnostics = []
    with gzip.open(args.trace, "rt") as stream:
        for line in stream:
            cols = line.split()
            if cols[0] == "CHECK_REGION":
                owner, node, phase, ns = map(int, cols[1:])
                if phase:
                    intervals[(owner, node)][phase] += ns
            elif cols[0] == "CHECK_CALL":
                owner, node, target, _, flags, target_flags, result, kind, choices, _, _, exact, shaped = map(int, cols[1:])
                calls[(owner, node)] = dict(target=target, checked=bool(flags & 2),
                                            top_level=bool(flags & 32), extern=bool(target_flags & 8),
                                            result=result, kind=kind, choices=choices,
                                            exact=bool(exact), shaped=bool(shaped))
            else:
                diagnostics.append(line)
    assert len(diagnostics) == 4 and all("warning:" in line for line in diagnostics)
    def prepared(call):
        return call["top_level"] and call["result"] >= 0 and call["shaped"]

    def unique(call):
        return prepared(call) and call["exact"] and call["choices"] == 1

    cohorts = {
        "all_successful_choices": lambda call: True,
        "prepared_top_level": prepared,
        "unique_exact_prepared": unique,
        "unique_exact_already_checked": lambda call: unique(call) and call["checked"],
        "unique_exact_already_checked_scalar_result": lambda call: unique(call) and call["checked"] and call["result"] in (0, 1, 5, 11),
        "unique_exact_extern": lambda call: unique(call) and call["extern"],
        "prepared_member_calls": lambda call: prepared(call) and call["kind"] == 21,
    }
    result = {}
    for label, include in cohorts.items():
        keys = [key for key, call in calls.items() if include(call)]
        result[label] = dict(
            calls=len(keys), targets=len({calls[key]["target"] for key in keys}),
            args_ns=sum(intervals[key][1] for key in keys),
            selection_ns=sum(intervals[key][2] for key in keys),
            conversion_effects_ns=sum(intervals[key][3] for key in keys),
        )
    output = dict(wasm=sha256(args.wasm.read_bytes()).hexdigest(),
                  compiler=sha256(args.compiler.read_bytes()).hexdigest(),
                  diagnostics=diagnostics,
                  distinct_traced_call_sites=len(intervals), cohorts=result)
    args.output.write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
