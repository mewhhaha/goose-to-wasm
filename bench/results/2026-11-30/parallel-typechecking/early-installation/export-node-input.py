"""Export independently planned relocation maps for the native node benchmark."""
import argparse
from pathlib import Path
import runpy
import struct
import sys

import numpy as np

cli = argparse.ArgumentParser(description=__doc__)
for name in ("images","trace","layout","sources","prior","planner","out","reference"):
    cli.add_argument("--"+name,type=Path,required=True)
args=cli.parse_args()
sys.path.insert(0,str(args.prior.resolve()))
from images import load_images
import publish
import relocate

tool=runpy.run_path(str(args.planner))
fields=publish.offsets(args.sources)
stages=("fork","worker","ordered-in")
f,w,p=[tool["Image"](i,fields) for i in load_images(args.images,args.layout,stages)]
plan=tool["Publication"](f,w,p,args.trace,relocate,publish)
state=plan.node
tables=("Program.nodes","Program.tokens","Program.types","Program.symbols","Checker.scopes")
first=len(f[tables[0]])
local=w[tables[0]][:first]
modified=np.flatnonzero(np.any(f[tables[0]]!=local,axis=1)).astype("<u4")
assert len(modified)>0 and len(f[tables[0]]) < 2**32
type_kinds=relocate.typed(w,tables[2],relocate.TYPE)["kind"].astype("u1")
with args.out.open("wb") as out:
    out.write(struct.pack("<QQQQQ",0x676f6f73656e6f64,first,len(w[tables[0]]),
                         len(p[tables[0]]),len(modified)))
    for table in tables:
        values=state.maps[table]
        out.write(struct.pack("<QQ",state.base[table],len(values)))
        values.astype("<i8",copy=False).tofile(out)
    type_kinds.tofile(out)
    out.write(b"\0"*((-out.tell())&7))
    modified.tofile(out)
    out.write(b"\0"*((-out.tell())&7))
    for i in (f,w,p):
        i[tables[0]].tofile(out)
# This file is consumed only by the independent comparison after each
# timed merge. Constructing the candidate above never reads it.
ref,=load_images(args.images,args.layout,("ordered-out",))
ref[tables[0]].tofile(args.reference)
print("Changed rows",len(modified),"input bytes",args.out.stat().st_size)
