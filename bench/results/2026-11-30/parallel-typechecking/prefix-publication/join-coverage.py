"""Join real Blot2 body coverage to the previously measured serial regions."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--wasm", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path, help="Prior region cost metadata")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    expected = json.loads(args.reference.read_bytes())
    assert sha256(args.wasm.read_bytes()).hexdigest() == expected["wasm"]
    body_cost = Counter()
    complete_cost = Counter()
    with gzip.open(args.trace, "rt") as t:
        for line in t:
            node, _, phase, ns = map(int, line.split())
            complete_cost[node] += ns
            if phase in (0, 1):
                body_cost[node] += ns

    batches = {}
    owners = {}
    diagnostics = []
    with args.log.open("rb") as source:
        for line in source:
            if line.startswith(b"PREFIX_OWNER "):
                node, count, published = map(int, line.split()[1:])
                batches[node] = dict(nodes=count, published=bool(published))
            elif line.startswith(b"CHECK_OWNER "):
                node, origin, kind, lineno, name, path = line.decode().rstrip().split(" ", 6)[1:]
                owners[int(node)] = dict(origin=int(origin), kind=int(kind), line=int(lineno),
                                         name=name, file=path)
            elif not line.startswith((b"widened body ", b"body precheck ", b"body prefixes ")):
                diagnostics.append(line)
    assert sha256(b"".join(diagnostics)).hexdigest() == expected["stderr"]
    assert len(batches) == 3632 and sum(row["published"] for row in batches.values()) == 107
    assert len(complete_cost.keys() - owners.keys()) == 0
    cohorts = {
        "all": set(complete_cost),
        "candidate": set(batches),
        "captured": {k for k, v in batches.items() if v["nodes"]},
        "published": {k for k, v in batches.items() if v["published"]},
        "specialization": {k for k, v in owners.items() if v["origin"] >= 0},
    }
    summary = {}
    for name, body_set in cohorts.items():
        measured = body_set & complete_cost.keys()
        summary[name] = dict(
            owners=len(body_set), matched=len(measured),
            body_and_arguments_ms=sum(body_cost[node] for node in measured) / 1e6,
            all_regions_ms=sum(complete_cost[node] for node in measured) / 1e6,
            heaviest=[
                dict(node=node, body_and_arguments_ms=cost / 1e6, **owners[node])
                for node, cost in Counter({node: body_cost[node] for node in measured}).most_common(12)
            ],
        )
    args.out.write_text(json.dumps(dict(wasm=expected["wasm"], stderr=expected["stderr"],
                                        summary=summary), indent=2) + "\n")
    print({name: (row["matched"], round(row["body_and_arguments_ms"], 3)) for name,row in summary.items()})


if __name__ == "__main__":
    main()
