"""Locate earlier-window nominal instances that lack an ordered binding match."""
from collections import Counter
from pathlib import Path
import argparse
import json
import runpy
import sys

import numpy as np


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("images","layout","trace","prior","out"):
        cli.add_argument("--"+name,type=Path,required=True)
    args=cli.parse_args()
    sys.path.insert(0,str(args.prior.resolve()))
    import relocate
    from images import load_images
    x=runpy.run_path(str(Path(__file__).with_name("analyze-ownership.py")))
    f,w,b,s=load_images(args.images,args.layout)
    wm,bm=[x["instance_keys"](image,f,relocate) for image in (w,b)]
    by_key = {key:node for node,key in bm.items()}
    domains=("Checker.specializations","Checker.bindings","Program.types","Program.nodes","Program.symbols","Checker.scopes")
    specs,bindings,types,nodes,symbols,scopes=[
        relocate.typed(w,key,dtype) for key,dtype in zip(domains,(
            relocate.SPEC,relocate.BINDING,relocate.TYPE,relocate.NODE,relocate.SYMBOL,relocate.SCOPE))]
    first=len(f[domains[0]])
    ledger={}
    trees=x["read_events"](args.trace)
    x["propose"]((f,w,b,s),trees,relocate,ledger)
    owners=list(x["all_events"](trees["W"]))
    slot=x["TABLES"].index(domains[0])
    data=[]
    for i in range(first,len(specs)):
        q=specs[i]
        symbol=symbols[q["symbol"]]
        decl=int(symbol["node"])
        if decl not in wm or i in ledger[domains[0]]:
            continue
        at,count=int(q["binding_start"]),int(q["binding_count"])
        bound=types[bindings["value"][at:at+count]]
        declared_type=int(symbol["type_id"])
        if not len(bound) or not np.all(bound["kind"]==11) or types[declared_type]["kind"] not in (8,9):
            continue
        scope=nodes["scope"][nodes["type_id"]==declared_type]
        users=scopes["function_node"][scope[scope>=0]]
        region=next((r for r in reversed(owners) if r.first[slot]<=i<r.end[slot]),None)
        data.append(dict(spec=i,origin=int(q["original"]),declaration=decl,type=declared_type,
                         generic_declarations=bound["declaration"].tolist(),
                         earlier_declaration=by_key.get(wm[decl]),
                         allocation_owner=None if region is None else [region.category,region.function],
                         node_references=int(np.count_nonzero(nodes["type_id"]==declared_type)),
                         by_function=dict(Counter(map(int,users)))))
    result=dict(instances=data)
    args.out.write_text(json.dumps(result,indent=2)+"\n")
    print("Nominal instantiations outside the recorded clone ranges:",len(data))
    print("Original declarations:",Counter(r["origin"] for r in data))
    print("Owners:",Counter(tuple(r["allocation_owner"] or ()) for r in data))


if __name__=="__main__":
    main()
