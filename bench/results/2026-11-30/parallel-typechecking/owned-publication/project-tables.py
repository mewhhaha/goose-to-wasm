"""Rebase late-worker tables using ownership and proven node anchors."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np

P_NODES = "Program.nodes"
P_TEXT = "Program.text"
P_TOKENS = "Program.tokens"
P_TYPES = "Program.types"
P_SYMBOLS = "Program.symbols"
C_SCOPES = "Checker.scopes"
C_VARIABLES = "Checker.variables"

SYNTHETIC_PREFIXES = tuple(prefix.encode() for prefix in (
    "__goose_operation", "__goose_a", "__goose_b", "__goose_index", "__goose_result",
    "__goose_left_payload", "__goose_right_payload", "__goose_render_builder",
    "__goose_render_argument", "__goose_unused_parameter", "__goose_update_target", "__goose_update_old",
))


class TableProjection:
    def __init__(self, node_projection, model, publish):
        self.node = node_projection
        self.model, self.publish = model, publish

    def apply(self, table, values):
        if table not in self.node.maps:
            # This report records discrepancies in tables that depend on rows
            # outside the current projection.
            return
        m = self.node.maps[table]
        active = (values >= self.node.base[table]) & (values < len(m))
        values[active] = m[values[active]]

    def plan_variable_aliases(self):
        lookup = "Checker.variable_lookup"
        worker, before, fork = self.node.worker, self.node.before, self.node.fork
        wl, pl = (image[lookup].view("<i8").ravel() for image in (worker, before))
        cut = len(fork[C_VARIABLES])
        mapping = {}
        for w, p in self.node.matched[P_SYMBOLS].items():
            if w < len(wl) and p < len(pl) and wl[w] >= cut and pl[p] >= cut:
                mapping[int(wl[w])] = int(pl[p])
        self.node.matched[C_VARIABLES] = mapping
        self.node.base[C_VARIABLES] = cut
        self.node.demand[C_VARIABLES] = len(before[C_VARIABLES])

    def indexed_map(self, table):
        n = len(self.node.worker[table])
        m = np.arange(n, dtype=np.int64)
        new = self.node.demand[table]
        for i in range(self.node.base[table], n):
            prior = self.node.matched[table].get(i)
            if prior is None:
                prior = new
                new += 1
            m[i] = prior
        self.node.maps[table] = m

    def rows(self, table, dtype, adjust):
        fork, worker, before = self.node.fork, self.node.worker, self.node.before
        old, w, p = (self.model.typed(img, table, dtype) for img in (fork, worker, before))
        first, keep = self.node.base[table], self.node.demand[table]
        slots = self.node.maps[table]
        appended = slots[first:] >= keep
        pending = w[first:][appended].copy()
        adjust(pending)
        output = np.empty(keep + len(pending),dtype=dtype)
        output[:keep] = p
        output[slots[first:][appended]] = pending
        changed = np.flatnonzero(old != w[:first])
        worker_rows = w[changed].copy()
        adjust(worker_rows)
        clashes = {}
        for field in dtype.names or ():
            wrote = w[field][changed] != old[field][changed]
            prior = p[field][changed]
            safe = (prior == old[field][changed]) | (prior == worker_rows[field])
            conflicts = wrote & ~safe
            if np.any(conflicts):
                clashes[field] = int(np.count_nonzero(conflicts))
            dst = output[field][changed]
            np.copyto(dst, worker_rows[field], where=wrote & safe)
            output[field][changed] = dst
        return output, clashes

    def variables(self, rows):
        self.apply(P_SYMBOLS, rows["symbol"])
        self.apply(P_TYPES, rows["narrowed"])
        self.apply(C_VARIABLES, rows["next_frame"])
        # Flow-clock relocation is unresolved for the full window.

    def tokens(self, rows):
        self.apply(P_TEXT, rows["start"])
        end = rows["end"].copy()
        positive = end > 0
        end[positive] -= 1
        self.apply(P_TEXT, end)
        end[positive] += 1
        rows["end"] = end
        ident = (rows["kind"] == 1) & (rows["text_start"] > 0)
        canonical = rows["text_start"][ident] - 1
        self.apply(P_TOKENS, canonical)
        rows["text_start"][ident] = canonical + 1
        span = rows["text_start"][~ident]
        self.apply(P_TEXT, span)
        rows["text_start"][~ident] = span

    def rebuild_spec_links(self, rows):
        tail = {}
        rows["next_spec"] = -1
        for i, key in enumerate(rows["original"]):
            previous = tail.get(int(key))
            if previous is not None:
                rows["next_spec"][previous] = i
            tail[int(key)] = i

    def intern_names(self, tokens, text):
        start = self.node.demand[P_TOKENS]
        for row in tokens[start:]:
            if row["kind"] == 1 and row["text_start"] > 0:
                h = 2166136261
                for byte in text[row["start"]:row["end"]]:
                    h = ((h ^ int(byte)) * 16777619) & 0xffffffff
                row["integer"] = h

    def scopes(self, scopes):
        hashes = scopes["small_hashes"]
        decls = scopes["small_decls"]
        linked = decls >= 0
        source = self.worker_symbols["name_token"][decls[linked]]
        assert np.all(source >= 0)
        prior = self.worker_tokens[source]
        new = self.output_tokens[self.node.maps[P_TOKENS][source]]
        values = hashes[linked]
        interned = (prior["kind"] == 1) & (prior["text_start"] > 0)
        dense = interned & (values == prior["integer"].astype("<i4"))
        key = interned & (values == -prior["text_start"])
        values[dense] = new["integer"][dense].astype("<i4")
        values[key] = -new["text_start"][key]
        hashes[linked] = values
        self.model.Maps.scopes(self,scopes)

    def scope_count(self, scopes):
        model = self.model
        f,w,p = (model.typed(s,C_SCOPES,model.SCOPE)[0]
                 for s in (self.node.fork,self.node.worker,self.node.before))
        symbols = model.typed(self.node.worker,P_SYMBOLS,model.SYMBOL)
        added = np.flatnonzero(symbols["scope"][self.node.base[P_SYMBOLS]:] == 0)
        added += self.node.base[P_SYMBOLS]
        if len(added) == int(w["decl_count"] - f["decl_count"]):
            count = sum(int(i) not in self.node.matched[P_SYMBOLS] for i in added)
            scopes["decl_count"][0] = p["decl_count"] + count
            return True
        return False

    def rebuild_names(self, symbols, tokens):
        table = "Checker.linked"
        p,w = (img[table].view("<i4").ravel() for img in (self.node.before,self.node.worker))
        old = len(self.node.fork[table])
        added = w[old:].copy()
        self.apply(P_SYMBOLS,added)
        seen = set(map(int,p))
        added = [int(symbol) for symbol in added if int(symbol) not in seen]
        linked = np.concatenate((p, np.asarray(added,dtype="<i4")))
        cap = len(self.node.before["Checker.name_table"])
        while cap <= len(linked):
            cap *= 2
        buckets = np.full(cap,-1,dtype="<i4")
        u64 = (1 << 64) - 1
        for idx in linked:
            s = symbols[idx]
            token = tokens[s["name_token"]]
            assert token["kind"] == 1 and token["text_start"] > 0
            name = -int(token["text_start"])
            scope = int(s["scope"])
            h = (((name & u64) * 11400714819323198485) ^
                 ((scope & u64) * 14029467366897019727)) & u64
            h ^= h >> 31
            slot = h & (cap - 1)
            s["name_next"] = buckets[slot]
            buckets[slot] = idx
        return buckets

    def generated_text(self, raw, token_type, encode_suffix):
        slot = self.node.maps[P_TEXT]
        cut, keep = self.node.base[P_TEXT], self.node.demand[P_TEXT]
        appended = slot[cut:] >= keep
        output = np.empty(keep + int(np.count_nonzero(appended)),dtype="u1")
        output[:keep] = self.node.before[P_TEXT].ravel()
        output[slot[cut:][appended]] = raw[cut:][appended]
        info = dict(changed_names=0, unknown_prefixes={})
        w = self.model.typed(self.node.worker, P_TOKENS, token_type)
        for tok in range(self.node.base[P_TOKENS], len(w)):
            if tok in self.node.matched[P_TOKENS]:
                continue
            start, end = int(w[tok]["start"]), int(w[tok]["end"])
            if start < cut or end <= start:
                continue
            name = raw[start:end].tobytes()
            prefix = next((p for p in SYNTHETIC_PREFIXES if name.startswith(p)), None)
            if prefix is None:
                if name.startswith(b"__goose_"):
                    info["unknown_prefixes"][name.decode()] = tok
                continue
            suffix = name[len(prefix):]
            if not suffix or not all(97 <= x <= 122 for x in suffix):
                continue
            node = sum((x-97)*26**i for i,x in enumerate(suffix))
            if not self.node.base[P_NODES] <= node < len(self.node.maps[P_NODES]):
                continue
            label = prefix + encode_suffix(int(self.node.maps[P_NODES][node]))
            assert len(label) == len(name)
            where = slot[start:end]
            assert np.all(where >= keep)
            changed = label != name
            if changed:
                output[where] = np.frombuffer(label,dtype="u1")
                info["changed_names"] += 1
        return output, info


def compare(copied, expected):
    if len(copied) != len(expected):
        return dict(projected=len(copied), ordered=len(expected))
    details = {}
    for name in copied.dtype.names or ():
        different = copied[name] != expected[name]
        if np.any(different):
            if different.ndim > 1:
                different = np.any(different,axis=1)
            rows = np.flatnonzero(different)
            details[name] = [len(rows),rows[:8].tolist()]
    return dict(rows=len(copied), equal=int(np.count_nonzero(copied == expected)), differences=details)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("images","trace","layout","prior_scripts","out"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.prior_scripts.resolve()))
    from images import load_images
    import relocate
    import publish
    folder = Path(__file__).parent
    owners = runpy.run_path(str(folder/"analyze-ownership.py"))
    nodes = runpy.run_path(str(folder/"project-nodes.py"))
    names = runpy.run_path(str(folder/"capture-rows.py"))
    inputs=load_images(args.images,args.layout)
    matched={}
    owners["propose"](inputs,owners["read_events"](args.trace),relocate,matched)
    prepared=nodes["NodeProjection"](*inputs[:3],matched,relocate)
    prepared.refine_from_owned_nodes()
    prepared.make_relocations()
    projection=TableProjection(prepared,relocate,publish)
    projection.plan_variable_aliases()
    projection.worker_tokens=relocate.typed(inputs[1],P_TOKENS,names["TOKEN"])
    projection.worker_symbols=relocate.typed(inputs[1],P_SYMBOLS,relocate.SYMBOL)
    for name in (P_TEXT,C_VARIABLES,"Checker.specializations","Checker.bindings"):
        projection.indexed_map(name)
    report={}
    cases = (
        (P_TYPES,relocate.TYPE,lambda a: relocate.Maps.relocated_types(projection,a)),
        (P_TOKENS,names["TOKEN"],projection.tokens),
        (P_SYMBOLS,relocate.SYMBOL,lambda a: relocate.Maps.symbols(projection,a)),
        (C_SCOPES,relocate.SCOPE,projection.scopes),
        (C_VARIABLES,publish.VARIABLE,projection.variables),
        ("Checker.specializations",relocate.SPEC,lambda a: relocate.Maps.specs(projection,a)),
        ("Checker.bindings",relocate.BINDING,lambda a: relocate.Maps.bindings(projection,a)),
    )
    text, text_info=projection.generated_text(inputs[1][P_TEXT].ravel(),names["TOKEN"],names["encode_suffix"])
    report[P_TEXT]=dict(**compare(text,inputs[-1][P_TEXT].ravel()),**text_info)
    for name,dtype,adjust in cases:
        merged,clashes=projection.rows(name,dtype,adjust)
        if name==P_TOKENS:
            projection.intern_names(merged,text)
            projection.output_tokens = merged
        elif name==P_SYMBOLS:
            indexed = projection.rebuild_names(merged,projection.output_tokens)
            ordered = inputs[-1]["Checker.name_table"].view("<i4").ravel()
            report["Checker.name_table"] = compare(indexed,ordered)
        elif name=="Checker.specializations":
            projection.rebuild_spec_links(merged)
            clashes.pop("next_spec",None)
        elif name==C_SCOPES and projection.scope_count(merged):
            clashes.pop("decl_count",None)
        info=compare(merged,relocate.typed(inputs[-1],name,dtype))
        report[name]=dict(**info,conflicts=clashes)
        print(name,report[name],flush=True)
    print(P_TEXT,report[P_TEXT])
    args.out.write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
