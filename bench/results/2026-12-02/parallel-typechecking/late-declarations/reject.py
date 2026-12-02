#!/usr/bin/env python3
"""Change a declaration's expected type at the join to exercise rejection."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
anchor = "    frontier_detach(detached, key);\n"
assert value.count(anchor) == 1
output.write_text(value.replace(anchor, anchor +
    "    live_set_word(detached, 8, key->type + 1);\n"))
