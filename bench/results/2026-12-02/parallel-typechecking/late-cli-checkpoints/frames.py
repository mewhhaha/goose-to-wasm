#!/usr/bin/env python3
"""Compare checked declaration time inside the speculative CLI branches."""
import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import gzip
import json
from pathlib import Path


@dataclass
class Frame:
    node: int
    token: int
    start: int
    end: int
    frames: int
    specs: int
    children: list = field(default_factory=list)

    @property
    def elapsed(self):
        return self.end - self.start

    @property
    def exclusive(self):
        return self.elapsed - sum(child.elapsed for child in self.children)


def original(path, names):
    seen = defaultdict(set)
    with gzip.open(path, "rt") as trace:
        for line in trace:
            _, tag, node, token, _, _ = map(int, line.split())
            if tag == 3 and node == 898613:
                return seen
            if tag == 2:
                seen[token].update(names.get(node, ()))
    raise ValueError(f"{path}: missing process specialization")


def frames_by_role(path):
    result = defaultdict(list)
    with gzip.open(path, "rt") as trace:
        for line in trace:
            if line.startswith("LIVE_CLI_FRAME "):
                _, role, *args = line.split()
                result[role].append(Frame(*map(int, args)))
    assert set(result) == {"P", "W"}, path
    for role, records in result.items():
        records.sort(key=lambda f: (f.start, -f.end))
        stack = []
        for frame in records:
            while stack and frame.start >= stack[-1].end:
                stack.pop()
            if stack:
                assert frame.end <= stack[-1].end, (path, role, frame.token)
                stack[-1].children.append(frame)
            stack.append(frame)
        assert all(frame.exclusive >= 0 for frame in records)
    return result


def describe(frame, aliases):
    return dict(token=frame.token, node=frame.node, names=sorted(aliases.get(frame.token, ())),
                elapsed_ms=round(frame.elapsed / 1e6, 3), exclusive_ms=round(frame.exclusive / 1e6, 3),
                frames=frame.frames, specializations=frame.specs)


def summarize(path, before, names):
    samples = frames_by_role(path)
    ordered = samples["P"]
    worker = samples["W"]
    direct = {frame.token for frame in ordered}
    aliases = defaultdict(set, before)
    for frame in ordered:
        aliases[frame.token].update(names.get(frame.node, ()))
    repeated = [frame for frame in worker if frame.token in before and frame.token not in direct]
    largest = sorted(repeated, key=lambda frame: frame.elapsed, reverse=True)
    disjoint = []
    for frame in largest:
        if all(frame.end <= other.start or frame.start >= other.end for other in disjoint):
            disjoint.append(frame)
    return dict(
        ordered_frame_records=len(ordered),
        worker_frame_records=len(worker),
        prior_declaration_records=len(repeated),
        worker_recorded_exclusive_ms=round(sum(frame.exclusive for frame in worker) / 1e6, 3),
        prior_declaration_exclusive_ms=round(sum(frame.exclusive for frame in repeated) / 1e6, 3),
        largest_prior_declaration_regions=[describe(frame, aliases) for frame in disjoint[:12]],
        largest_prior_declaration_exclusive=[describe(frame, aliases)
            for frame in sorted(repeated, key=lambda frame: frame.exclusive, reverse=True)[:12]],
        root=describe(worker[0], aliases),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stats", required=True, type=Path)
    parser.add_argument("--ordinary", required=True, type=Path)
    parser.add_argument("samples", type=Path, nargs="+")
    args = parser.parse_args()
    names = {row["id"]: {row["name"]} for row in json.loads(args.stats.read_text())["function_names"]}
    before = original(args.ordinary, names)
    print(json.dumps({path.name: summarize(path, before, names) for path in args.samples}, indent=2))


if __name__ == "__main__":
    main()
