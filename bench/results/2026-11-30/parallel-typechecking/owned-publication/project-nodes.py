"""Project worker-owned node rows into ordered slots and audit against serial."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
import sys

import numpy as np

TYPES = "Program.types"
NODES = "Program.nodes"
SYMBOLS = "Program.symbols"
SCOPES = "Checker.scopes"
TOKENS = "Program.tokens"


class NodeProjection:
    def __init__(self, fork, worker, before, matched, model):
        self.fork, self.worker, self.before, self.model = fork, worker, before, model
        self.matched = matched
        self.notes = {}
        self.base = {k: len(fork[k]) for k in matched}
        self.demand = {k: len(before[k]) for k in matched}

    def refine_from_owned_nodes(self):
        links = self.matched[NODES]
        local, prior = np.array(list(links)), np.array(list(links.values()))
        old, w, p = (self.model.typed(state, NODES, self.model.NODE)
                     for state in (self.fork, self.worker, self.before))
        base = slice(0,len(old))
        shared_syntax = ((w["kind"][base] == p["kind"][base]) &
                         (w["token"][base] == p["token"][base]))
        compatible = (w[local]["kind"] == p[prior]["kind"])
        renamed = np.array([self.matched[TOKENS].get(int(t), int(t)) for t in w["token"][local]])
        compatible &= renamed == p["token"][prior]
        for table, field in ((TYPES,"type_id"),(SYMBOLS,"symbol"),(SCOPES,"scope")):
            other = self.matched[table]
            candidates = defaultdict(set)
            reverse = defaultdict(set)
            both = shared_syntax & (w[field][base] != old[field]) & (p[field][base] != old[field])
            sources = np.concatenate((w[field][local[compatible]], w[field][base][both]))
            targets = np.concatenate((p[field][prior[compatible]], p[field][base][both]))
            for x, y in zip(sources, targets, strict=True):
                if self.base[table] <= x < len(self.worker[table]) and self.base[table] <= y < self.demand[table]:
                    candidates[int(x)].add(int(y))
                    reverse[int(y)].add(int(x))
            taken = set(other.values())
            added = {}
            for source, images in candidates.items():
                if source in other or len(images) != 1:
                    continue
                target = next(iter(images))
                if target in taken or reverse[target] != {source}:
                    continue
                added[source] = target
            other.update(added)
            self.notes[table] = dict(anchors=len(candidates), added=added)

    def make_relocations(self):
        self.maps = {}
        for table in (NODES,TYPES,SYMBOLS,SCOPES,TOKENS):
            first = self.base[table]
            next_id = self.demand[table]
            n = len(self.worker[table])
            known = self.matched[table]
            assert len(set(known.values())) == len(known)
            rows = np.arange(n, dtype=np.int64)
            for k in range(first, n):
                if k in known:
                    rows[k] = known[k]
                else:
                    rows[k] = next_id
                    next_id += 1
            self.maps[table] = rows

    def remap(self, rows, field, table):
        values = rows[field]
        valid = (values >= self.base[table]) & (values < len(self.maps[table]))
        values[valid] = self.maps[table][values[valid]]

    def transform(self, rows):
        for field in ("first","last","next","left","right","third"):
            self.remap(rows, field, NODES)
        self.remap(rows, "token", TOKENS)
        self.remap(rows, "type_id", TYPES)
        self.remap(rows, "scope", SCOPES)
        assert len(self.worker[SYMBOLS]) < self.base[NODES]
        self.remap(rows, "symbol", NODES)
        self.remap(rows, "symbol", SYMBOLS)
        has_type_aux = np.isin(rows["kind"], [18,19,30,32,43])
        typed = rows[has_type_aux]
        self.remap(typed, "aux", TYPES)
        rows["aux"][has_type_aux] = typed["aux"]
        self.remap(rows, "aux", NODES)

    def nodes(self):
        typed, expr = self.model.typed, self.model.NODE
        x, y, p = (typed(img, NODES, expr) for img in (self.fork,self.worker,self.before))
        first, keep = self.base[NODES], self.demand[NODES]
        worker_map = self.maps[NODES]
        new_rows = worker_map[first:] >= keep
        output = np.empty(keep + int(np.count_nonzero(new_rows)), dtype=expr)
        output[:keep] = p
        prefix = slice(0,first)
        dirty = np.any(x.view("u1").reshape(first,64) != y[prefix].view("u1").reshape(first,64),axis=1)
        dirty_rows = np.flatnonzero(dirty)
        w = y[dirty_rows].copy()
        self.transform(w)
        conflicts = {}
        for field in expr.names:
            authored = x[field][dirty] != y[field][dirty_rows]
            prior = p[field][dirty_rows]
            clash = authored & (prior != x[field][dirty]) & (prior != w[field])
            good = authored & ~clash
            if np.any(clash):
                conflicts[field] = [int(np.count_nonzero(clash)), dirty_rows[clash][:8].tolist()]
            output[field][dirty_rows[good]] = w[field][good]
        appends = y[first:][new_rows].copy()
        self.transform(appends)
        output[worker_map[first:][new_rows]] = appends
        return output, conflicts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("trace","images","layout","prior_scripts","out"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.prior_scripts.resolve()))
    from images import load_images
    import relocate
    owners = runpy.run_path(str(Path(__file__).with_name("analyze-ownership.py")))
    images = load_images(args.images,args.layout)
    matched = {}
    owners["propose"](images,owners["read_events"](args.trace),relocate,matched)
    copy = NodeProjection(*images[:3],matched,relocate)
    copy.refine_from_owned_nodes()
    copy.make_relocations()
    mapped, conflicts = copy.nodes()
    ordered = relocate.typed(images[3],NODES,relocate.NODE)
    assert len(mapped)==len(ordered), (len(mapped),len(ordered))
    mismatches = {}
    for field in relocate.NODE.names:
        ids = np.flatnonzero(mapped[field] != ordered[field])
        if len(ids):
            mismatches[field] = [len(ids),[[int(i),int(mapped[field][i]),int(ordered[field][i])]
                                            for i in ids[:8]]]
    summary=dict(nodes=len(mapped), equal=int(np.count_nonzero(mapped == ordered)),
                 conflicting_write=conflicts, mismatches=mismatches,
                 alias_evidence=copy.notes,
                 totals={table:len(copy.matched[table]) for table in copy.maps})
    args.out.write_text(json.dumps(summary,indent=2)+"\n")
    print(summary["nodes"],summary["equal"],conflicts,mismatches)


if __name__=="__main__":
    main()
