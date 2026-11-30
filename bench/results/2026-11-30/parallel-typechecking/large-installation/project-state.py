"""Construct and validate the larger sibling's publication image."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
OWNERS = runpy.run_path(str(HERE / "analyze-ownership.py"))
NODES = runpy.run_path(str(HERE / "project-nodes.py"))
TABLES = runpy.run_path(str(HERE / "project-tables.py"))
NAMES = runpy.run_path(str(HERE / "capture-rows.py"))
Projection = TABLES["TableProjection"]
P_NODES = "Program.nodes"
P_TYPES = "Program.types"
P_TOKENS = "Program.tokens"
P_SYMBOLS = "Program.symbols"
P_TEXT = "Program.text"
P_EXTRAS = "Program.node_extras"
C_SCOPES = "Checker.scopes"
C_VARS = "Checker.variables"
C_SYNTAX = "Checker.syntax_nodes"
C_FRAMES = "Checker.need_frames"
C_EDGES = "Checker.need_edges"
C_ROOTS = "Checker.roots"
C_RETURNS = "Checker.return_roots"
C_EFFECTS = "Checker.effects"
C_ENVS = "Checker.environments"
C_BINDINGS = "Checker.bindings"
C_SPECS = "Checker.specializations"
C_FLOW = "Checker.flow_clock"
C_OPS = "Checker.operation_functions"
ENV = np.dtype([("symbol","<i8"),("assigned","u1"),("maybeassigned","u1"),
                ("narrowed","<i8"),("readonly","u1"),("next","<i8")])
INACTIVE = {
    "Checker.checking", "Checker.loop_stack", "Checker.integer_work", "Checker.binding_work",
    "Checker.interval_work", "Checker.narrowed_variables", "Program.instantiation_stack",
    "Program.type_properties", "Program.type_scan_marks", "Program.enum_fixed_cache", "Checker.effect_table",
}
U64 = (1 << 64) - 1


class Image:
    def __init__(self, image, fields):
        self.image, self.fields = image, fields

    def __getattr__(self, name):
        return getattr(self.image, name)

    def get(self, group, name):
        at, size = self.fields[group][1][name]
        raw = getattr(self.image, group.lower())
        return int.from_bytes(raw[at:at+size],"little",signed=size>1)

    def __getitem__(self, table):
        if table == C_FLOW:
            return np.empty((self.get("Checker","flow_clock")+1,0),dtype="u1")
        return self.image[table]


class Publication(Projection):
    def __init__(self, fork, worker, before, trace, model, publish):
        self.fork, self.worker, self.before = fork, worker, before
        self.facts = OWNERS["read_events"](trace)
        matched = {}
        OWNERS["propose"]((fork,worker,before,before),self.facts,model,matched)
        state = NODES["NodeProjection"](fork,worker,before,matched,model)
        state.refine_from_owned_nodes()
        state.make_relocations()
        super().__init__(state,model,publish)
        self.plan_variable_aliases()
        for name in matched:
            self.indexed_map(name)
        self.tables = {}
        self.conflicts = {}
        self.aliases = {}
        self.scalars = {"Program":before.program.copy(),"Checker":before.checker.copy()}
        self.trace = trace

    def set(self, group, key, value):
        at, size = self.before.fields[group][1][key]
        self.scalars[group][at:at+size] = np.frombuffer(
            int(value).to_bytes(size,"little",signed=size>1),dtype="u1")

    def columns(self, rows, **fields):
        for name, table in fields.items():
            self.apply(table,rows[name])

    def read(self, image, name, dtype):
        return self.model.typed(image,name,dtype)

    def projection(self, name, dtype, convert):
        rows, conflict = self.rows(name,dtype,convert)
        self.tables[name] = rows
        self.conflicts.update({f"{name}.{column}": count for column,count in conflict.items()})
        return rows

    def roots(self, rows):
        value = rows["value"]
        is_symbol = value <= -10
        symbols = -10 - value[is_symbol]
        self.apply(P_SYMBOLS,symbols)
        value[is_symbol] = -10 - symbols
        self.columns(rows,value=P_NODES,root=P_SYMBOLS,next=C_ROOTS)

    def variables(self, rows):
        super().variables(rows)
        self.columns(rows,nonnegative=P_SYMBOLS,literal_use=P_TOKENS,
                     writable_use=P_TOKENS,nonnegative_use=P_TOKENS,born=C_FLOW,seen=C_FLOW)

    def extra(self, rows):
        node = rows["node"]
        syntax = node <= -2
        syntax_ids = -2 - node[syntax]
        # Saved syntax is keyed by the original program node, encoded below -1.
        self.apply(P_NODES,syntax_ids)
        node[syntax] = -2 - syntax_ids
        self.columns(rows,node=P_NODES,origin=P_NODES,captures=P_NODES,named_results=P_NODES,
                     expansion_binding=P_NODES,coerced_type=P_TYPES)

    def indexed(self, table, index_space, dtype, default, remap):
        old,w,p = (self.read(snapshot,table,dtype) for snapshot in (self.fork,self.worker,self.before))
        address = np.arange(len(w),dtype=np.int64)
        if table == "Checker.root_symbols":
            # check_root_head maps -symbol-10 to slot symbol+9.
            address -= 9
            self.apply(index_space,address)
            address += 9
        else:
            self.apply(index_space,address)
        # Growth beyond the last concrete indexed row retains the range
        # implied by the key map, including sentinel entries.
        size = max(len(p),int(address.max())+1) if len(address) else len(p)
        init = np.array(default,dtype=dtype)
        out = np.full(size,init,dtype=dtype)
        out[:len(p)] = p
        w_old = np.full(len(w),init,dtype=dtype)
        w_old[:min(len(old),len(w))] = old[:len(w)]
        delta = np.flatnonzero(w != w_old)
        if len(delta):
            target = address[delta]
            rows = w[delta].copy()
            remap(rows)
            bias = 9 if table == "Checker.root_symbols" else 0
            retained = ((delta < self.node.base[index_space]+bias) |
                        (target >= self.node.demand[index_space]+bias))
            out[target[retained]] = rows[retained]
        self.tables[table] = out

    def identifier_index(self, tokens):
        table = self.read(self.before,"Program.ident_table",np.dtype("<i4")).copy()
        mask = len(table) - 1
        count = self.before.get("Program","ident_count")
        for i in range(self.node.demand[P_TOKENS],len(tokens)):
            t = tokens[i]
            if t["kind"] == 1 and t["text_start"] == i+1:
                assert (count+1)*2 <= len(table)
                slot = int(t["integer"]) & mask
                while table[slot]:
                    slot = (slot+1) & mask
                table[slot] = i+1
                count += 1
        self.tables["Program.ident_table"] = table
        self.set("Program","ident_count",count)

    def node_extra_indexes(self, rows):
        key = rows["node"]
        cap = len(self.before["Program.node_extra_slots"])
        pos = np.flatnonzero(key >= 0)
        neg = np.flatnonzero(key < 0)
        direct = np.zeros(max(len(self.before["Program.node_extra_direct"]),
                              int(key[pos].max())+1),dtype="<i4")
        assert len(set(map(int,key[pos]))) == len(pos)
        direct[key[pos]] = pos + 1
        slots = np.zeros(cap,dtype="<i4")
        for i in neg:
            h = (int(key[i]) * 11400714819323198485) & U64
            slot = (h ^ (h >> 32)) & (cap - 1)
            while slots[slot]:
                slot = (slot + 1) & (cap - 1)
            slots[slot] = i+1
        self.set("Program","node_extra_neg",len(neg))
        self.tables["Program.node_extra_direct"] = direct
        self.tables["Program.node_extra_slots"] = slots

    def type_indexes(self, types):
        count = len(types)
        cap = len(self.before["Program.type_buckets"])
        while count > cap:
            cap *= 2
        buckets = np.full((cap,2),-1,dtype="<i8")
        links = np.full((count,2),-1,dtype="<i8")
        for i,t in enumerate(types):
            h = 1469598103934665603
            decl = -1 if t["kind"] == 5 else int(t["declaration"])
            for part in (t["kind"],t["element"],t["count"],t["flags"],decl):
                h = ((h ^ (int(part)&U64))*1099511628211)&U64
                h ^= h >> 29
            h >>= 1
            slot = h & (cap-1)
            links[i,1] = h
            tail = buckets[slot,1]
            if tail >= 0:
                links[tail,0] = i
            else:
                buckets[slot,0] = i
            buckets[slot,1] = i
        self.tables["Program.type_buckets"] = buckets
        self.tables["Program.type_links"] = links
        self.set("Program","type_indexed",count)

    def spec_indexes(self, specs):
        self.rebuild_spec_links(specs)
        self.conflicts.pop(f"{C_SPECS}.next_spec",None)
        self.conflicts.pop(f"{C_SPECS}.next_hash",None)
        cap = len(self.before["Checker.spec_hash_table"])
        while cap <= len(specs)*2:
            cap *= 2
        indexes = np.full(cap,-1,dtype="<i4")
        size = max(len(self.before["Checker.specialization_rows"]),int(specs["original"].max())+1)
        owners = np.full((size,2),-1,dtype="<i8")
        for i,row in enumerate(specs):
            b = int(row["binding_hash"]) & (cap-1)
            row["next_hash"] = indexes[b]
            indexes[b] = i
            start = row["original"]
            if owners[start,0] == -1:
                owners[start,0] = i
            owners[start,1] = i
        self.tables["Checker.spec_hash_table"] = indexes
        self.tables["Checker.specialization_rows"] = owners

    def name_indexes(self, symbols, tokens):
        names = self.rebuild_names(symbols,tokens)
        append = self.read(self.worker,"Checker.linked",np.dtype("<i4"))[len(self.fork["Checker.linked"]):].copy()
        self.apply(P_SYMBOLS,append)
        old = self.read(self.before,"Checker.linked",np.dtype("<i4"))
        retained = append[~np.isin(append,old)]
        linked = np.concatenate((old,retained))
        last = max(len(self.before["Checker.link_scopes"]), int(linked.max())+1)
        scopes = np.full(last,-1,dtype="<i4")
        hashes = np.zeros(last,dtype="<i4")
        scopes[linked] = symbols["scope"][linked]
        hashes[linked] = -tokens["text_start"][symbols["name_token"][linked]]
        self.tables["Checker.linked"] = linked
        self.tables["Checker.link_scopes"] = scopes
        self.tables["Checker.name_hashes"] = hashes
        self.tables["Checker.name_table"] = names

    def restore_need_edges(self):
        old_length = len(self.fork[C_EDGES])
        p_length = len(self.before[C_EDGES])
        original = self.read(self.worker,C_EDGES,self.publish.EDGE)
        before_nodes = self.read(self.before,P_NODES,self.model.NODE)
        removed_frames = self.node.matched[C_FRAMES]
        retained = np.flatnonzero(~np.isin(original["path"][old_length:],list(removed_frames))) + old_length
        pending = original[retained]
        self.columns(pending,function_node=P_NODES,token=P_TOKENS,path=C_FRAMES)
        prior = self.read(self.before,C_EDGES,self.publish.EDGE)
        self.tables[C_EDGES] = np.concatenate((prior,pending))
        mapped_nodes = self.node.maps[P_NODES]
        inserts = defaultdict(list)
        assert all(not len(s["Checker.needs"]) for s in (self.fork,self.worker,self.before))
        for raw in self.trace.read_text().splitlines():
            if not raw.startswith("SITE W "):
                continue
            _,_, call, orig, target, token, frame, start, end, checked = raw.split()
            target, token, frame, start, end = map(int,(target,token,frame,start,end))
            if frame in removed_frames:
                continue
            mapped = mapped_nodes[target]
            if mapped >= len(before_nodes) or not (before_nodes[mapped]["flags"] & 256):
                continue
            edges = original[start:end]
            if np.any((edges["function_node"]==target) & (edges["token"]==token) & (edges["path"]==frame)):
                continue
            index = int(np.searchsorted(retained,start))
            inserts[index].append((target,token,frame))
        if inserts:
            groups = [self.tables[C_EDGES][:p_length]]
            existing = self.tables[C_EDGES]
            cur = p_length
            for i,bucket in sorted(inserts.items()):
                j = p_length+i
                rows = np.asarray(bucket,dtype=self.publish.EDGE)
                self.columns(rows,function_node=P_NODES,token=P_TOKENS,path=C_FRAMES)
                groups.extend((existing[cur:j],rows))
                cur = j
            groups.append(existing[cur:])
            self.tables[C_EDGES] = np.concatenate(groups)
        self.aliases["reused_edges"] = sum(map(len,inserts.values()))

    def active_effect_index(self):
        tables = self.tables
        keys = set()
        lists = tables["Checker.effect_lists"]
        complete = (tables[P_NODES]["flags"][:len(lists)] & 256) != 0
        for fn in np.flatnonzero((lists["count"]>16)&~complete):
            at = int(lists[fn]["first"])
            while at >= 0:
                effect = tables[C_EFFECTS][at]
                keys.add((int(fn)<<34) | (int(effect["root"])<<4) | (int(effect["kind"])+1))
                at = int(effect["next"])
        cap = len(self.before["Checker.effect_table"])
        while cap <= (len(keys)+1)*2:
            cap *= 2
        out = np.zeros(cap,dtype="<u8")
        for key in sorted(keys):
            h = (key*11400714819323198485)&U64
            i = (h^(h>>31))&(cap-1)
            while out[i]:
                i = (i+1)&(cap-1)
            out[i] = key
        self.tables["Checker.effect_table"] = out
        self.set("Checker","effect_table_used",len(keys))

    def token_columns(self):
        dtype = self.publish.record("token column","<i4")
        cut = len(self.fork["Program.token_columns"])
        p,w = (self.read(s,"Program.token_columns",dtype) for s in (self.before,self.worker))
        added = w[cut:].copy()
        self.columns(added,token=P_TOKENS)
        rows = np.concatenate((p,added[added["token"]>=self.node.demand[P_TOKENS]]))
        assert np.all(rows["token"][1:] > rows["token"][:-1])
        self.tables["Program.token_columns"] = rows

    def validate_replaced_state(self):
        replaced_scalars = {
            "Program":{"node_extra_neg","type_indexed","type_scan_stamp","ident_count"},
            "Checker":{"effect_table_used","flow_clock","expansion_nodes"},
        }
        transient = ("list_first","list_item","list_index","list_other_first","list_other_item",
                     "list_other_index","eff_fn0","eff_fn1","eff_root0","eff_root1","eff_kind0","eff_kind1")
        for group, (_, fields) in self.fork.fields.items():
            prior = getattr(self.fork,group.lower())
            after = getattr(self.worker,group.lower())
            for field,(at,width) in fields.items():
                if field not in replaced_scalars[group] and not (group=="Checker" and field in transient):
                    assert np.array_equal(prior[at:at+width],after[at:at+width]), (group,field)
        for table in self.fork.tables:
            if table not in self.tables and table not in INACTIVE:
                assert np.array_equal(self.fork[table],self.worker[table]), table
        for table, group, field in (
            ("Program.instantiation_stack","Program","instantiation_depth"),
            ("Checker.checking","Checker","checking_count"),
            ("Checker.loop_stack","Checker","loop_count"),
            ("Checker.narrowed_variables","Checker","narrowed_count"),
        ):
            count = self.fork.get(group,field)
            assert self.worker.get(group,field)==count
            assert np.array_equal(self.fork[table][:count],self.worker[table][:count]), table
        for table in ("Checker.integer_work","Checker.binding_work","Checker.interval_work"):
            n = len(self.fork[table])
            assert np.array_equal(self.fork[table],self.worker[table][:n]), table
        new = self.tables[C_VARS]["born"][len(self.before[C_VARS]):]
        if len(new):
            assert new.min() > self.before.get("Checker","flow_clock")
            assert np.all(new[1:] >= new[:-1])

    def scalar_state(self):
        self.set("Checker","flow_clock",int(self.node.maps[C_FLOW][-1]))
        delta = self.worker.get("Checker","expansion_nodes")-self.fork.get("Checker","expansion_nodes")
        self.set("Checker","expansion_nodes",self.before.get("Checker","expansion_nodes")+delta)
        self.set("Program","type_scan_stamp",0)
        for name in ("list_first","list_other_first","eff_fn0","eff_fn1"):
            self.set("Checker",name,-1)
        for table in ("Program.type_scan_marks","Program.type_properties","Program.enum_fixed_cache"):
            self.tables[table] = np.empty((0,self.before[table].shape[1]),dtype="u1")

    def merge(self):
        model,pub = self.model,self.publish
        self.tables[P_NODES], clash = self.node.nodes()
        assert not clash, clash
        tokens = self.projection(P_TOKENS,NAMES["TOKEN"],self.tokens)
        text,_ = self.generated_text(self.worker[P_TEXT].ravel(),NAMES["TOKEN"],NAMES["encode_suffix"])
        self.tables[P_TEXT] = text
        self.intern_names(tokens,text)
        self.identifier_index(tokens)
        self.token_columns()
        self.worker_tokens = self.read(self.worker,P_TOKENS,NAMES["TOKEN"])
        self.worker_symbols = self.read(self.worker,P_SYMBOLS,model.SYMBOL)
        self.output_tokens = tokens
        types = self.projection(P_TYPES,model.TYPE,lambda r: model.Maps.relocated_types(self,r))
        self.type_indexes(types)
        symbols = self.projection(P_SYMBOLS,model.SYMBOL,lambda r: model.Maps.symbols(self,r))
        self.name_indexes(symbols,tokens)
        scopes = self.projection(C_SCOPES,model.SCOPE,self.scopes)
        if self.scope_count(scopes):
            self.conflicts.pop(f"{C_SCOPES}.decl_count",None)
        extras = self.projection(P_EXTRAS,model.EXTRA,self.extra)
        self.node_extra_indexes(extras)
        self.projection(C_SYNTAX,model.NODE,self.node.transform)
        self.projection(C_VARS,pub.VARIABLE,self.variables)
        self.projection(C_ROOTS,pub.ROOT,self.roots)
        self.projection(C_RETURNS,pub.RETURN,lambda r:self.columns(r,function_node=P_NODES,root=P_SYMBOLS,next=C_RETURNS))
        self.projection(C_EFFECTS,pub.EFFECT,lambda r:self.columns(r,function_node=P_NODES,root=P_SYMBOLS,next=C_EFFECTS))
        self.projection(C_ENVS,ENV,lambda r:self.columns(r,symbol=P_SYMBOLS,narrowed=P_TYPES,next=C_ENVS))
        self.projection(C_FRAMES,pub.FRAME,lambda r:self.columns(r,function_node=P_NODES,parent=C_FRAMES))
        self.projection(C_OPS,np.dtype("<i8"),lambda r:self.apply(P_NODES,r))
        specs = self.projection(C_SPECS,model.SPEC,lambda r:model.Maps.specs(self,r))
        self.spec_indexes(specs)
        self.projection(C_BINDINGS,model.BINDING,lambda r:model.Maps.bindings(self,r))
        for table,index,kind,val,default in (
            ("Checker.variable_lookup",P_SYMBOLS,"<i8",C_VARS,-1),
            ("Checker.root_nodes",P_NODES,"<i4",C_ROOTS,-1),
            ("Checker.root_symbols",P_SYMBOLS,"<i4",C_ROOTS,-1),
            ("Checker.syntax_lookup",P_NODES,"<i4",C_SYNTAX,-1),
            ("Checker.reparse_body_tok",P_NODES,"<i4",P_TOKENS,-1),
            ("Checker.node_nonnegative",P_NODES,"<i8",P_SYMBOLS,-2),
            ("Checker.environment_heads",P_NODES,"<i8",C_ENVS,-1),
            ("Checker.backedges",P_NODES,"u1",None,0),
        ):
            self.indexed(table,index,np.dtype(kind),default,
                         lambda rows,space=val:self.apply(space,rows))
        for table,domain in (("Checker.effect_lists",C_EFFECTS),("Checker.return_root_lists",C_RETURNS)):
            self.indexed(table,P_NODES,pub.EFFECT_LIST,(-1,-1,0),
                         lambda rows,space=domain:self.columns(rows,first=space,last=space))
        self.restore_need_edges()
        self.active_effect_index()
        self.scalar_state()
        self.validate_replaced_state()
        return self

    def compare(self, expected):
        out = {}
        for name, original in expected.tables.items():
            rows = self.tables.get(name)
            if rows is None:
                rows = self.before[name]
            width = original.shape[1]
            if len(rows) != len(original):
                out[name] = dict(projected=len(rows),ordered=len(original))
                continue
            raw = rows.view("u1").reshape(len(rows),width)
            diff = np.any(raw != original,axis=1)
            different = int(np.count_nonzero(diff))
            if different and rows.dtype.names:
                want = self.read(expected,name,rows.dtype)
                fields = {k:int(np.count_nonzero(rows[k]!=want[k])) for k in rows.dtype.names
                          if np.any(rows[k]!=want[k])}
            else:
                fields = {}
            out[name] = dict(rows=len(rows),different=different,fields=fields,
                             first=np.flatnonzero(diff)[:5].tolist())
        return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("images","trace","layout","prior_scripts","sources","out"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    parser.add_argument("--patch",type=Path)
    args = parser.parse_args()
    sys.path.insert(0,str(args.prior_scripts.resolve()))
    from images import load_images
    import publish
    import relocate
    fields = publish.offsets(args.sources)
    stages = ("fork","worker","ordered-in")
    inputs = [Image(x,fields) for x in load_images(args.images,args.layout,stages)]
    projection = Publication(*inputs,args.trace,relocate,publish).merge()
    report = dict(conflicts=projection.conflicts,
                  aliases={k:len(m) for k,m in projection.node.matched.items()},
                  **projection.aliases)
    if args.patch:
        assert not projection.conflicts, projection.conflicts
        projection.input = projection.before
        report["patch_tables"] = publish.Merge.write_patch(projection,args.patch)
        report["patch_bytes"] = args.patch.stat().st_size
    else:
        target, = load_images(args.images,args.layout,("ordered-out",))
        report["state"] = projection.compare(target)
        for name,result in report["state"].items():
            if result.get("different",0) or "projected" in result:
                print(name,result)
        print("Conflicts",report["conflicts"])
    args.out.write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
