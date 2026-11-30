"""Export identity matches and observed row ranges for native cursor planning."""
import argparse
from pathlib import Path
import runpy
import struct
import sys

import numpy as np

cli=argparse.ArgumentParser(description=__doc__)
for name in ("images","layout","trace","sources","prior","planner","out"):
    cli.add_argument("--"+name,type=Path,required=True)
args=cli.parse_args()
sys.path.insert(0,str(args.prior.resolve()))
from images import load_images
import publish
import relocate

plan=runpy.run_path(str(args.planner))
tool=plan["OWNERS"]
names=publish.offsets(args.sources)
f,w,b=[plan["Image"](x,names) for x in load_images(args.images,args.layout,("fork","worker","ordered-in"))]
trees=tool["read_events"](args.trace)
tables=tool["TABLES"]
max_node=len(f["Program.nodes"])
by_key=lambda state,side: tool["by_key"](
    trees[side],tool["instance_keys"](state,f,relocate),
    tool["operation_keys"](state,f,relocate),max_node)
early,prior=by_key(w,"W"),by_key(b,"P")
matches=[(early[k][0],prior[k][0]) for k in sorted(early.keys() & prior.keys())
         if len(early[k])==len(prior[k])==1]
known={}
tool["propose"]((f,w,b,b),trees,relocate,known)
events=([*tool["all_events"](trees["W"])],[*tool["all_events"](trees["P"])])
ids=[{id(value):i for i,value in enumerate(side)} for side in events]
with args.out.open("wb") as out:
    def write(*values):
        out.write(struct.pack("<"+"q"*len(values),*values))
    write(0x474f4f5345435552,len(tables),len(events[0]),len(events[1]),len(matches))
    for name in tables:
        write(len(f[name]),len(w[name]),len(b[name]))
    for side,lookup in zip(events,ids,strict=True):
        sibling={}
        for event in side:
            for a,b_child in zip(event.children,event.children[1:]):
                sibling[id(a)]=lookup[id(b_child)]
        for event in side:
            write(lookup[id(event.children[0])] if event.children else -1,
                  sibling.get(id(event),-1),*event.first,*event.end)
    for left,right in matches:
        write(ids[0][id(left)],ids[1][id(right)])
    for name in tables:
        append=np.full(len(w[name])-len(f[name]),-1,dtype="<i8")
        for local,canonical in known[name].items():
            append[local-len(f[name])]=canonical
        append.tofile(out)
print(len(matches),"body and declaration matches")
