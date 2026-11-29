"""Price the recorded type-checking task graph and record member-access coverage."""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path

from analyze import components


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    weights, edges, members, alias, batch = Counter(), set(), [], None, None
    with args.trace.open() as source:
        for line in source:
            if line.startswith("CHECKBODY "):
                node, ns = map(int, line.split()[1:])
                weights[node] += ns
            elif line.startswith("CHECKEDGE "):
                edges.add(tuple(map(int, line.split()[1:])))
            elif line.startswith("MEMBER "):
                fields = line.rstrip().split(maxsplit=5)[1:]
                ty, uses, exact, guarded = map(int, fields[:4])
                members.append(dict(type=ty, name=fields[4] if len(fields)>4 else "",
                                    uses=uses, single_exact=exact, root_struct=guarded))
            elif line.startswith("ALIAS "):
                names = ["total", "same_root", "both_exact", "any_component", "different_exact_components",
                         "any_source_root"]
                alias = dict(zip(names, map(int, line.split()[1:]), strict=True))
            elif line.startswith("body precheck "):
                batch = line.rstrip()
    typed_edges = {(a, b) for a, b in edges if a in weights and b in weights and a != b}
    groups = components(typed_edges)
    flattened = {n: min(group) for group in groups for n in group}
    costs = Counter()
    for node, value in weights.items():
        costs[flattened.get(node, node)] += value
    graph, incoming, end = defaultdict(set), Counter(), defaultdict(int)
    for a, b in sorted(typed_edges):
        a, b = flattened.get(a, a), flattened.get(b, b)
        if a != b and b not in graph[a]:
            graph[a].add(b)
            incoming[b] += 1
    ready = deque(k for k in costs if incoming[k] == 0)
    while ready:
        u = ready.popleft()
        end[u] += costs[u]
        for v in graph[u]:
            end[v] = max(end[v], end[u])
            incoming[v] -= 1
            if incoming[v] == 0:
                ready.append(v)
    assert sum(incoming.values()) == 0, "condensed dependency graph must be acyclic"
    work = sum(costs.values())
    critical = max(end.values(), default=0)
    out = dict(bodies=len(weights), edges=len(typed_edges), recursive_components=len(groups),
               weighted_serial_ms=work/1e6, critical_path_ms=critical/1e6,
               ideal_savings_upper_ms=(work-max(critical,work/8))/1e6, batch=batch,
               alias=alias, members=sorted(members,key=lambda x:-x["uses"]))
    args.output.write_text(json.dumps(out,indent=2)+"\n")
    print({k:v for k,v in out.items() if k!="members"})


if __name__ == "__main__":
    main()
