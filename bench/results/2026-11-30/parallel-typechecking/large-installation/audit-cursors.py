"""Compare extended allocation traces with the captured branch states."""
import argparse
import json
from pathlib import Path
import runpy
import sys

p=argparse.ArgumentParser(description=__doc__)
for name in ("images","layout","trace","prior","sources","planner","analyzer","out"):
    p.add_argument("--"+name,type=Path,required=True)
a=p.parse_args()
sys.path.insert(0,str(a.prior.resolve()))
from images import load_images
import publish
import relocate

names=publish.offsets(a.sources)
image=runpy.run_path(str(a.planner))["Image"]
states=[image(x,names) for x in load_images(a.images,a.layout)]
tool=runpy.run_path(str(a.analyzer))
stats=tool["propose"](states,tool["read_events"](a.trace),relocate)
a.out.write_text(json.dumps(stats,indent=2)+"\n")
