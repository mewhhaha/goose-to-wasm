"""Resolve independently interned type rows and shared symbol declarations."""
from collections import defaultdict


def refine(node):
    model = node.model
    types, symbols = "Program.types","Program.symbols"

    def map_fields(table, fields, ignore=()):
        dtype = model.TYPE if table == types else model.SYMBOL
        local, prior = (model.typed(i,table,dtype) for i in (node.worker,node.before))
        matched = node.matched[table]
        used = set(matched.values())
        index = defaultdict(list)

        def key(row,i,convert):
            refs = fields(row)
            parts = []
            for name in dtype.names:
                if name in ignore:
                    continue
                v = int(row[name])
                domain = refs.get(name)
                if convert and domain and v >= node.base[domain]:
                    v = node.matched[domain].get(v)
                    if v is None:
                        return None
                parts.append(v)
            return tuple(parts)

        for i in range(node.base[table],len(prior)):
            if i not in used:
                index[key(prior[i],i,False)].append(i)
        found = {}
        for i in range(node.base[table],len(local)):
            if i in matched:
                continue
            k = key(local[i],i,True)
            if k is None:
                continue
            fits = index[k]
            if len(fits)==1 and fits[0] not in used:
                found[i]=fits[0]
                used.add(fits[0])
        matched.update(found)
        node.notes[table].setdefault("stored_rows",{}).update(found)
        return bool(found)

    def type_fields(row):
        nd = "Program.nodes"
        return dict(element=types,declaration=nd,first=nd,name_token="Program.tokens",
                    tail=nd,arguments=nd,index_type=types,
                    pool=types if row["kind"] in (8,9) else symbols)

    def symbol_fields(row):
        nd = "Program.nodes"
        return dict(name_token="Program.tokens",type_id=types,node=nd,owner=nd,scope="Checker.scopes",
                    next=symbols,provenance=symbols,component_owner=symbols,component=nd)

    # Builtins are created on first use and keyed by their fixed slot.
    # A preceding branch can already own both the symbol and its type.
    def alias_builtins():
        table = "Program.builtin_symbols"
        early, earlier = (x[table].view("<i8").ravel() for x in (node.worker,node.before))
        sym_w, sym_p = (model.typed(x,symbols,model.SYMBOL) for x in (node.worker,node.before))
        ty_w, ty_p = (model.typed(x,types,model.TYPE) for x in (node.worker,node.before))
        for slot,(w,p) in enumerate(zip(early,earlier,strict=True)):
            if w<node.base[symbols] or p<node.base[symbols]:
                continue
            w,p=int(w),int(p)
            sw,sp = sym_w[w],sym_p[p]
            assert sw["index"] == sp["index"] == slot
            tw,tp = int(sw["type_id"]),int(sp["type_id"])
            saved = sw.copy()
            saved["type_id"] = tp
            saved["name_token"] = sp["name_token"]
            assert saved == sp and ty_w[tw]==ty_p[tp]
            for domain,local,ordered in ((symbols,w,p),(types,tw,tp)):
                old = node.matched[domain].get(local)
                if old is None:
                    node.matched[domain][local] = ordered
                else:
                    assert old==ordered
                node.notes[domain].setdefault("builtin_rows",{})[local]=ordered

    alias_builtins()
    while True:
        facts = map_fields(types,type_fields)
        other = map_fields(symbols,symbol_fields,("name_next",))
        if not facts and not other:
            return
