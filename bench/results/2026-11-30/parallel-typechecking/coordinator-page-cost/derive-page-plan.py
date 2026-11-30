#!/usr/bin/env python3
"""Derive the ordered prefix's changed-page ranges from independent captures."""
import argparse
import json
from pathlib import Path
import sys

p = argparse.ArgumentParser(description=__doc__)
for name in ('images_reader', 'captures', 'layout', 'output'):
    p.add_argument(name, type=Path)
p.add_argument('--page', type=int, default=4096)
p.add_argument('--max-gap', type=int, default=2)
args = p.parse_args()
sys.path.insert(0, str(args.images_reader.resolve()))

import numpy as np
from images import load_images

before, after = load_images(args.captures, args.layout, ('fork', 'ordered-in'))
found = []
for ordinal, label in enumerate(before.tables):
    left, right = before[label], after[label]
    if not len(left) or len(right) < len(left) or left.shape[1] != right.shape[1]:
        continue
    # Intersect with the logical live prefix before either branch checks.
    b, a = left.ravel(), right[:len(left)].ravel()
    closed = len(b)//args.page
    dirty = np.flatnonzero(np.any(b[:closed*args.page].reshape(-1, args.page) !=
                                 a[:closed*args.page].reshape(-1, args.page), axis=1)).tolist()
    if np.any(b[closed*args.page:] != a[closed*args.page:]):
        dirty.append(closed)
    spans = []
    for i in dirty:
        if spans and i <= spans[-1][1] + args.max_gap:
            spans[-1][1] = i+1
        else:
            spans.append([i, i+1])
    if dirty:
        found.append(dict(ordinal=ordinal, table=label, row_bytes=left.shape[1], live_rows=len(left),
                          changed_pages=len(dirty), advice_pages=sum(end-start for start,end in spans),
                          spans=spans))
args.output.write_text(json.dumps(dict(page=args.page, max_gap=args.max_gap, tables=found), indent=2) + '\n')
