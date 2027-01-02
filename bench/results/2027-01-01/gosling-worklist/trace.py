"""Instrument a disposable Gosling source copy for single-worker comparisons."""
from pathlib import Path
import sys


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one {old!r}")
    return text.replace(old, new)


path = Path(sys.argv[1]) / "life.goose"
source = path.read_text()
assignment = "summaries[x].hash = hash + summaries[x].carries as! i64;"
source = replace(source, assignment, assignment + """
    print("visit ", x, " ", quiet_round, " ", summaries[x].hash, " ", summaries[x].coarse, " ", summaries[x].carries, " ", summaries[x].cuts, " ", would_tell);
    for node in new_nodes { print("n ", node.up, " ", node.kind as i64, " ", node.key, " ", node.type_id); }
    for item in new_items { print("i ", item.kind as i64, " ", item.a, " ", item.b, " ", item.c, " ", item.before); }
""")
bounds = "let group = groups[g]; let first: i64 = group.first; let end: i64 = group.end;"
source = replace(source, bounds, bounds + '''
    print("group ", end - first, " ", g);
    var probes: i64 = 0; var edges: i64 = 0;
''')
source = replace(source, "for round in 0..12 {", 'for round in 0..12 { print("round ", round);')
if "summaries[z].stale" in source:
    source = replace(source, "if !summaries[z].stale", "probes++; if !summaries[z].stale")
    source = replace(source, "if targets[i] == y", "edges++; if targets[i] == y")
else:
    source = replace(source, "callers.push(Caller", "probes++; callers.push(Caller")
    source = replace(source, "schedule(c.slot);", "edges++; schedule(c.slot);")
done = "for y in members[first..end] { summaries[y].state = DONE; }"
source = replace(source, done, done + ' print("work ", probes, " ", edges);')
path.write_text(source)
