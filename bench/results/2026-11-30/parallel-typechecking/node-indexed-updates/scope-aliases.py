#!/usr/bin/env python3
"""Match validated lexical scope chains along the common syntax prefix."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = 'static bool map_complete[O_COUNT];'
replace(mark, (here / 'scope-aliases.c').read_text() + '\n' + mark)
mark = '    live_declaration_aliases(p, c);'
replace(mark, mark + '\n    live_scope_aliases(p, c);')
args.output.write_text(source)
