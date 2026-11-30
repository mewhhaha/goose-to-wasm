"""Partition the frozen root plan by file or estimated remaining dependencies."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path


def pack(groups, target):
    result = []
    for index in range(max(map(len, groups))):
        result.extend(group[index] if index < len(group) else -1 for group in groups)
    target.write_text("".join(f"{node}\n" for node in result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--owners", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    items = json.loads(args.plan.read_text())["planned"]
    by_file = defaultdict(list)
    for row in items:
        by_file[row["file"]].append(row)
    groups = [[] for _ in range(8)]
    load = [0] * len(groups)
    for _, rows in sorted(by_file.items(), key=lambda pair: -sum(x["ns"] for x in pair[1])):
        slot = min(range(len(groups)), key=load.__getitem__)
        groups[slot].extend(row["node"] for row in rows)
        load[slot] += sum(row["ns"] for row in rows)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pack(groups, args.out_dir / "files.txt")

    origins = {}
    with args.owners.open() as stream:
        for line in stream:
            if line.startswith("CHECK_OWNER "):
                _, node, origin, *_ = line.split()
                if int(origin) >= 0:
                    origins[int(node)] = int(origin)
    edges = defaultdict(set)
    weights = Counter()
    with gzip.open(args.trace, "rt") as stream:
        for line in stream:
            if line.startswith("CHECK_CALL "):
                _, owner, _, target, _, flags, _, result, _, _, _, _, _, shaped = line.split()
                if not (int(shaped) and int(flags) & 32 and int(result) >= 0):
                    owner = int(owner)
                    edges[origins.get(owner, owner)].add(int(target))
            elif line.startswith("CHECK_REGION "):
                _, owner, _, _, ns = line.split()
                owner = int(owner)
                weights[origins.get(owner, owner)] += int(ns)

    def closure(node):
        reached = {node}
        stack = [node]
        while stack:
            body = stack.pop()
            for dep in edges[body]:
                if dep not in reached:
                    reached.add(dep)
                    stack.append(dep)
        return reached

    groups = [[] for _ in range(8)]
    seen = [set() for _ in groups]
    cost = [0] * len(groups)
    base_load = [0] * len(groups)
    schedule = [(row, closure(row["node"])) for row in items]
    schedule.sort(key=lambda pair: -sum(weights[n] for n in pair[1]))
    average = sum(row["ns"] for row in items) // len(groups)
    for row, reachable in schedule:
        eligible = [i for i in range(len(groups))
                    if base_load[i] + row["ns"] <= average * 6 // 5]
        if not eligible:
            eligible = list(range(len(groups)))
        charges = [sum(weights[dep] for dep in reachable - accepted) for accepted in seen]
        slot = min(eligible, key=lambda i: (cost[i] + charges[i], base_load[i]))
        groups[slot].append(row["node"])
        seen[slot].update(reachable)
        cost[slot] += charges[slot]
        base_load[slot] += row["ns"]
    pack(groups, args.out_dir / "closure.txt")
    (args.out_dir / "partition.json").write_text(json.dumps(dict(
        original_plan_count=len(items), file_recorded_work_ns=load,
        closure_recorded_work_ns=base_load, closure_estimated_work_ns=cost,
        closure_sizes=[len(items) for items in seen],
    ), indent=2) + "\n")


if __name__ == "__main__":
    main()
