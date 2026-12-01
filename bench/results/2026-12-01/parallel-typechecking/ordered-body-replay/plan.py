#!/usr/bin/env python3
"""Build a replay plan for a coordinator-produced checker result."""
from pathlib import Path
import runpy
import sys


planner = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(planner.parent))
module = runpy.run_path(str(planner))
model = module["build"].__globals__

model["CORE"].update({0, 3})
model["REBUILT_OR_SCRATCH"].update({23, 39})
model["DOMAIN_TABLE"].update({26: 0, 40: 2, 41: 2, 81: 16})
model["TABLES"].update({
    26: (0, True),   # backedges by function node
    40: (2, True),   # name link scopes by symbol
    41: (2, True),   # name link hashes by symbol
    42: (-1, False), # symbol IDs in link order
    81: (-1, False), # interval scratch
})

fields = model["references"].__globals__["FIELDS"]
fields.update({40: [(0, 4, 3)], 42: [(0, 4, 2)],
               81: [(16, 8, 16), (24, 8, 4), (32, 8, 4)]})
module["main"]()
