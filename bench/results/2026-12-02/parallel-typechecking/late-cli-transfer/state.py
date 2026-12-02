#!/usr/bin/env python3
"""Identify the changed scalar state that has to accompany a CLI packet."""
import argparse
import json
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "late-cli-relocation"))
from capture import accepted_imports, load
from project import summary


def read(prefix, side, stage):
    rows = prefix.with_suffix(f".{side}.{stage}").read_text().splitlines()
    result = {}
    for value in rows:
        key, number = value.split()
        assert key not in result
        result[key] = int(number)
    return result


def differences(before, after):
    assert before.keys() == after.keys()
    return {name: [before[name], new] for name, new in after.items() if new != before[name]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    wp, wa = (read(args.prefix, "W", phase) for phase in ("entry", "exit"))
    pp, pa = (read(args.prefix, "P", phase) for phase in ("entry", "exit"))
    w, p = load(args.prefix, "W"), load(args.prefix, "P")
    imports = accepted_imports(args.prefix.with_suffix(".P.imports"))

    def predict(projection):
        flow = projection.maps["flow"].get(wa["c.flow_clock"])
        indexed = max((ordered for worker, ordered in projection.maps["types"].items()
                       if worker < wa["p.type_indexed"] and ordered is not None),
                      default=pp["p.type_indexed"] - 1) + 1
        extras = w.after[8]
        new_extras = sum(int.from_bytes(extras.row(worker)[:4], "little", signed=True) < 0
                         for worker, ordered in projection.maps["extras"].items()
                         if ordered is not None and ordered >= p.before[8].length)
        return flow, indexed, pp["p.node_extra_neg"] + new_extras

    mapped_flow, indexed, negative_extras = summary(w, p, imports, predict)
    result = {
        "ordered": differences(pp, pa),
        "worker": differences(wp, wa),
        "candidate_updates": {
            "p.type_indexed": {"value": indexed, "source": "type-link extent"},
            "p.node_extra_neg": {"value": negative_extras, "source": "count negative extra keys"},
            "p.ident_count": {"value": pp["p.ident_count"] + wa["p.ident_count"] - wp["p.ident_count"],
                             "source": "add newly interned names"},
            "c.expansion_nodes": {"value": pp["c.expansion_nodes"] + wa["c.expansion_nodes"] - wp["c.expansion_nodes"],
                                  "source": "charge worker expansion delta"},
            "c.flow_clock": {"value": mapped_flow, "source": "translate final worker flow coordinate"},
        },
    }
    for name, recipe in result["candidate_updates"].items():
        recipe["matches"] = recipe["value"] == pa[name]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
