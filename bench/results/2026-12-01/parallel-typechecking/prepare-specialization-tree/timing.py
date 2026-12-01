#!/usr/bin/env python3
"""Print coordinator body intervals alongside the early prepare worker tape."""
import sys
from pathlib import Path


source, output = map(Path, sys.argv[1:])
text = source.read_text()
anchor = '''            report_overlap_tape(prior, "complete", owned->base[O_NODES], p, c);'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '''
            report_overlap_tape(&owned->side[PREDECESSOR], "prepare-predecessor",
                                owned->base[O_NODES], p, c);''')
output.write_text(text)
