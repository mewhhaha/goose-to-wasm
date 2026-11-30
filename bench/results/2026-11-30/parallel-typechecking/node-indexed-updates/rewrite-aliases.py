#!/usr/bin/env python3
"""Resolve equivalent checked child rewrites on a shared syntax anchor."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent

marker = 'static bool map_complete[O_COUNT];'
assert source.count(marker) == 1
source = source.replace(marker, (here / 'rewrite-aliases.c').read_text() + '\n' + marker, 1)
marker = '    live_scope_aliases(p, c);'
assert source.count(marker) == 1
source = source.replace(marker, marker + '\n    live_rewrite_aliases(p, c);', 1)
args.output.write_text(source)
