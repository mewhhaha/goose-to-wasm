"""Find emitted aggregate-operation tokens that need rebasing at the join."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path


def operations(tokens, origins):
    by_site = defaultdict(list)
    for token, origin in zip(tokens, origins, strict=True):
        site, op = origin.split(":")
        if op != "-1" and token != int(site):
            by_site[origin].append(token)
    return by_site


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = []
    with gzip.open(args.log, "rt") as stream:
        for line in stream:
            fields = line.split()
            if not fields:
                continue
            if fields[0] in ("1", "8") and len(fields) == 3:
                jobs, pair, exchange = fields
                tokens, keys = {}, {}
            if fields[0] == "LOOK_BODIES":
                tokens[fields[1]] = list(map(int, fields[2:]))
            if fields[0] == "LOOK_ORIGINS":
                keys[fields[1]] = fields[2:]
                if fields[1] != "SERIAL":
                    continue
                worker = operations(tokens["EARLY"], keys["EARLY"])
                ordered = operations(tokens["SERIAL"], keys["SERIAL"])
                assert set(ordered) <= worker.keys()
                distinct = [(site, ts[0], worker[site][0])
                            for site, ts in ordered.items() if len(ts) == len(worker[site]) == 1]
                cases.append(dict(jobs=int(jobs), pair=pair, exchange=exchange,
                                  ordered_sites=len(ordered), unambiguous=len(distinct),
                                  aliases=[dict(origin=site, ordered=serial, worker=early,
                                                delta=serial - early)
                                           for site, serial, early in distinct if serial != early]))
    args.out.write_text(json.dumps(cases, indent=2)+"\n")


if __name__ == "__main__":
    main()
