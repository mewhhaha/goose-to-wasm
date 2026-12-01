"""Bind every selected launch window to its measured native allocation slot."""
import argparse
import gzip
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('slots', type=Path)
parser.add_argument('plan', type=Path)
parser.add_argument('destination', type=Path)
parser.add_argument('--scratch-plan', type=Path, required=True)
parser.add_argument('--fallback-plan', type=Path, required=True)
args = parser.parse_args()

slots = {}
with gzip.open(args.slots, 'rt') as trace:
    for line in trace:
        if line.startswith('LIVE_ARENA_SLOT '):
            _, table, slot, rows, width, usable, _ = line.split()
            row = tuple(map(int, (slot, rows, width, usable)))
            assert slots.setdefault(int(table), row) == row

selected = {}
scratch = []
fallback = []
for line in args.plan.read_text().splitlines(keepends=True):
    tag, a, b = line.split()
    if tag == 'T':
        table, pages = int(a), int(b)
        slot, rows, width, usable = slots[table]
        assert 0 < (pages - 1) * 4096 < rows * width <= pages * 4096 <= usable
        selected[table] = slot
    if table >= 30:
        scratch.append(line)
    if table != 4:
        fallback.append(line)
assert len(set(selected.values())) == len(selected)
args.scratch_plan.write_text(''.join(scratch))
args.fallback_plan.write_text(''.join(fallback))
source = args.source.read_text()
begin = 'static ArenaPlan arena_plan[] = {\n'
a, tail = source.split(begin)
_, z = tail.split('\n};', 1)
entries = '\n'.join(f'    {{.table = {table}, .slot = {slot}}},' for table, slot in sorted(selected.items()))
args.destination.write_text(a + begin + entries + '\n};' + z)
