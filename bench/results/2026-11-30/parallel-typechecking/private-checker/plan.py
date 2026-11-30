"""Select reachable original bodies from the frozen ordinary-checker trace."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--owners", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", type=int, default=512)
    args = parser.parse_args()
    owners = {}
    with args.owners.open() as stream:
        for line in stream:
            if line.startswith("CHECK_OWNER "):
                _, node, origin, kind, lineno, name, path = line.rstrip().split(" ", 6)
                if int(origin) < 0 and int(kind) == 3 and "/compiler-goose/" in path:
                    owners[int(node)] = dict(name=name, file=path, line=int(lineno))
    work = Counter()
    with gzip.open(args.trace, "rt") as stream:
        for line in stream:
            if line.startswith("CHECK_REGION "):
                _, owner, _, _, ns = line.split()
                if int(owner) in owners:
                    work[int(owner)] += int(ns)
    chosen = work.most_common(args.count)
    args.out.write_text("".join(f"{node}\n" for node, _ in chosen))
    args.out.with_suffix(".json").write_text(json.dumps({
        "all_original_body_ns": sum(work.values()),
        "planned_body_ns": sum(ns for _, ns in chosen),
        "planned": [{"node": node, "ns": ns, **owners[node]} for node, ns in chosen],
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
