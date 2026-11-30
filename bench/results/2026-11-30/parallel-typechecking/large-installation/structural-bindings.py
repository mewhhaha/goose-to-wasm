"""Compare pre-fork and newly allocated binding types by checker type identity."""
from pathlib import Path

path = Path("analyze-ownership.py")
source = path.read_text()
at = source.index("def instance_keys(")
source = source[:at] + '''def binding_type_key(state, fork, model):
    nodes = model.typed(state, "Program.nodes", model.NODE)
    types = model.typed(state, "Program.types", model.TYPE)
    stable_nodes = len(fork["Program.nodes"])
    stable_types = len(fork["Program.types"])
    stable_symbols = len(fork["Program.symbols"])

    def identity(type_id, seen=()):
        if type_id < 0:
            return ("absent",)
        if type_id in seen or len(seen) == 16:
            return None
        row = types[type_id]
        kind, flags, storage, length, pool, index = (int(row[key]) for key in
            ("kind", "flags", "storage", "length_storage", "pool", "index_type"))
        if pool >= min(stable_symbols,stable_types) or index >= stable_types:
            return None
        part = (kind,flags,storage,length,pool,index)
        if kind in (3,4):
            return part + (int(row["count"]),)
        if kind in (8,9,11):
            decl = int(row["declaration"])
            return part + (decl,) if 0 <= decl < stable_nodes else None
        if kind in (5,6,7,10,13):
            element = identity(int(row["element"]),seen+(type_id,))
            if element is None:
                return None
            if kind in (5,6,7):
                return part + (int(row["count"]),int(row["array_kind"]),element)
            args = []
            formal = int(row["first"])
            while formal >= 0:
                arg = identity(int(nodes[formal]["type_id"]),seen+(type_id,))
                if arg is None:
                    return None
                args.append(arg)
                formal = int(nodes[formal]["next"])
            # Binding equality gives function types the declaration ID in
            # addition to the structural call signature.
            decl = int(row["declaration"]) if kind == 10 else -1
            if decl >= stable_nodes:
                return None
            return part + (decl,element,tuple(args))
        return part if kind in (1,2) else None

    return identity


''' + source[at:]
old = '''    max_type = len(fork["Program.types"])
    result = {}'''
assert source.count(old) == 1
source = source.replace(old,'''    identity = binding_type_key(state,fork,model)
    result = {}''')
old = '''        triples = tuple((int(b["parameter"]), int(b["value"]), bool(b["literal"]))
                        for b in bindings[start:start+length])
        if not all(p < max_node and 0 <= t < max_type for p, t, _ in triples):
            continue'''
assert source.count(old) == 1
source = source.replace(old,'''        triples = tuple((int(b["parameter"]), identity(int(b["value"])), bool(b["literal"]))
                        for b in bindings[start:start+length])
        if not all(0 <= p < max_node and t is not None for p,t,_ in triples):
            continue''')
path.write_text(source)
